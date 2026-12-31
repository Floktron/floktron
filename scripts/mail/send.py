# -*- coding: utf-8 -*-
"""FLOKTRON · mail/send.py — one way to send mail for every provider.

Providers (config.yaml → mail.provider):
    proton_bridge  Proton Mail Bridge on this computer, 127.0.0.1:1025 — Bridge comes only with a PAID Proton plan;
                   a free Proton account cannot be used (take Gmail instead)
    gmail          smtp.gmail.com:587 — needs an app password (Google account → Security)
    outlook        smtp.office365.com:587 — Outlook.com / Microsoft 365, through the Microsoft sign-in (OAuth2, XOAUTH2):
                   no password; see mail/microsoft.py and docs/OUTLOOK.md
    smtp           any other server: set smtp_host and smtp_port yourself

The password is NEVER stored in config.yaml. It is read from:
    1) the environment variable named in mail.password_env (default FLOKTRON_MAIL_PASSWORD), or
    2) the system store, name in mail.keychain_service: macOS Keychain, Windows Credential Manager, Linux Secret
       Service (the last two need the package keyring). Save it, typed hidden: python3 scripts/secret_store.py set <name>

Certificates. Every server's certificate is checked, with one narrow exception: Proton Mail Bridge runs on THIS computer
and uses its own self-signed certificate. For Bridge the check is relaxed only when the address is this computer
(127.0.0.1, ::1, localhost) — then the connection never leaves the machine. Better still, export Bridge's certificate
(Bridge → Settings → Advanced → Export TLS certificates) and set mail.tls_cert: "path/to/cert.pem": then exactly that
certificate is accepted and nothing else. A Bridge address on another computer without mail.tls_cert is refused.

One gate for every letter (0.66). Every script sends through Sender.send, and Sender.send looks at EVERY recipient
(To, Cc, Bcc) before the letter leaves:
    known address   → the letter goes out. Known = every address the person typed into config.yaml, the addresses
                      in the «Rays» sheet of the base (ray and team lead), and addresses a person approved for this
                      very letter (send(msg, approved=[…]) — an offer reminder the manager said OK to, a --test address).
    unknown address → the letter does NOT go out (RecipientRefused); the manager gets one short line a day about it.
Text from a letter, a web page or a table cell never becomes a known address. mail.recipients_check: strict (default)
| warn (send, but write it down and tell the manager) | off. Every send is one line in data/mail_out.jsonl:
time, script, recipients, result — never the subject or the text.
"""
import datetime
import hashlib
import ipaddress
import json
import os
import re
import smtplib
import ssl
import sys

PRESETS = {
    "proton_bridge": {"host": "127.0.0.1", "port": 1025, "self_signed": True},
    "gmail": {"host": "smtp.gmail.com", "port": 587, "self_signed": False},
    "outlook": {"host": "smtp.office365.com", "port": 587, "self_signed": False},
    "smtp": {"host": "", "port": 587, "self_signed": False},
}


class MailError(Exception):
    pass


class RecipientRefused(MailError):
    """A recipient that nobody in the company entered or approved — the letter was not sent."""


class LetterRefused(MailError):
    """This letter did not go out, sending it again is safe. final: the server said «never» (5xx), waiting changes nothing."""
    final = False


class SendUnclear(MailError):
    """The connection broke while the letter was on its way: it may have been delivered. Never sent again by itself."""


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ADDR_RX = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
LOG_MAX = 2 * 1024 * 1024          # the journal keeps its newer half when it grows past this
MODES = ("strict", "warn", "off")
MAX_RCPT = 20                      # recipients in one letter (mail.max_recipients)
MAX_HOUR = 300                     # letters in 60 minutes (mail.max_per_hour) — a runaway loop stops here


class MailLimit(MailError):
    """Too many recipients in one letter, or too many letters in an hour — not sent."""


def _scripts_on_path():
    d = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if d not in sys.path:
        sys.path.insert(0, d)


def norm(addr):
    return str(addr or "").strip().strip("<>").lower()


def addresses_in(obj):
    """Every e-mail address typed anywhere in a settings tree (dict / list / text) → set of lower-case addresses."""
    out = set()
    if isinstance(obj, dict):
        for v in obj.values():
            out |= addresses_in(v)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            out |= addresses_in(v)
    elif isinstance(obj, str):
        out |= {m.lower() for m in ADDR_RX.findall(obj)}
    return out


def rays_addresses(base):
    """Addresses in the «Rays» sheet of the base workbook (ray and team lead) — typed there by the company."""
    if not base or not os.path.exists(base):
        return set()
    try:
        import openpyxl
        _scripts_on_path()
        import safe_xlsx  # noqa: F401 — the rule of every script that opens a workbook (here: read only)
        wb = openpyxl.load_workbook(base, read_only=True, data_only=True)
        try:
            if "Rays" not in wb.sheetnames:
                return set()
            return addresses_in([c for row in wb["Rays"].iter_rows(min_row=2, values_only=True) for c in row
                                 if isinstance(c, str)])
        finally:
            wb.close()
    except Exception:  # noqa: BLE001 — an unreadable base adds no addresses; the gate then stays closed for them
        return set()


def known_addresses(mail_cfg, cfg=None, base=None):
    """Who FLOKTRON may write to without asking: config.yaml (all of it) + the «Rays» sheet."""
    return addresses_in(mail_cfg or {}) | addresses_in(cfg or {}) | rays_addresses(base)


def recipients(msg):
    """Every address the letter would go to: To, Cc, Bcc and their Resent- twins."""
    from email.utils import getaddresses
    heads = []
    for h in ("To", "Cc", "Bcc", "Resent-To", "Resent-Cc", "Resent-Bcc"):
        heads += [str(x) for x in (msg.get_all(h) or [])]
    return [norm(a) for _, a in getaddresses(heads) if norm(a)]


def script_name():
    return os.path.basename(sys.argv[0] or "") or "?"


def valid(addr):
    """A plain address only: ASCII, no spaces or control characters, at most 254 characters. A look-alike written
    with letters of another alphabet, or a kilometre-long line, is not an address for the gate."""
    return bool(addr) and len(addr) <= 254 and addr.isascii() and ADDR_RX.fullmatch(addr) is not None


def _line_hash(prev, rec):
    body = json.dumps(rec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev + "\n" + body).encode("utf-8")).hexdigest()


def _last_hash(path):
    """Fingerprint of the last line of the journal ("" for a new one). Reads only the end of the file."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 8192))
            tail = f.read().decode("utf-8", "replace").strip().splitlines()
        return json.loads(tail[-1]).get("h", "") if tail else ""
    except (OSError, ValueError, IndexError):
        return ""


def journal(path, **row):
    """One line per send in data/mail_out.jsonl. Never the subject or the text. Each line carries the fingerprint of
    the line before (prev) and its own (h): a line removed, changed or put in between is found by verify_journal.
    A full journal is moved to mail_out.1.jsonl (one older file is kept) and the new one continues the chain.
    A journal that cannot be written never stops the mail."""
    if not path:
        return
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        prev = _last_hash(path)
        if os.path.exists(path) and os.path.getsize(path) > LOG_MAX:
            _scripts_on_path()
            import durable
            durable.replace(path, path[:-len(".jsonl")] + ".1.jsonl" if path.endswith(".jsonl") else path + ".1")
        rec = dict(at=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), **row, prev=prev)
        rec["h"] = _line_hash(prev, rec)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_journal(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        out.append({"broken": True})
    except OSError:
        pass
    return out


def verify_journal(path):
    """→ (ok, message). The chain starts from the first line's own «prev» (the older file ends there)."""
    lines = read_journal(path)
    if not lines:
        return True, "journal is empty"
    prev = lines[0].get("prev", "")
    for i, rec in enumerate(lines, 1):
        if rec.get("broken") or rec.get("prev") != prev:
            return False, f"line {i}: the chain is broken here — a line was removed, changed or put in between"
        if rec.get("h") != _line_hash(prev, {k: v for k, v in rec.items() if k != "h"}):
            return False, f"line {i}: this line was changed after it was written"
        prev = rec["h"]
    return True, f"{len(lines)} lines, the chain is whole"


def sent_last_hour(path, now=None):
    """How many letters went out in the last 60 minutes (journal lines «sent…»)."""
    since = ((now or datetime.datetime.now()) - datetime.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    return sum(1 for r in read_journal(path) if str(r.get("result", "")).startswith("sent") and str(r.get("at", "")) >= since)


def told_today(path, script, addr):
    """Was the manager already told today that this script wanted this address? (one line a day, not a flood)"""
    today = datetime.date.today().isoformat()
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if today in line and '"notice"' in line:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("result") == "notice" and r.get("script") == script and addr in (r.get("about") or []):
                        return True
    except OSError:
        pass
    return False



HINTS = {
    "outlook": "Outlook / Microsoft 365: the mailbox opens with the Microsoft sign-in, not a password — run "
               "`python scripts/mail/microsoft.py login` once and set mail.microsoft_client_id (docs/OUTLOOK.md).",
    "proton_bridge": "Proton: is Proton Mail Bridge open on this computer? Bridge comes only with a paid Proton plan "
                     "(for example Mail Plus); a free Proton account cannot be used — take a separate Gmail mailbox instead.",
    "gmail": "Gmail: use an app password (2-Step Verification must be on), not the normal password — docs/GMAIL_TEST.md.",
}


def hint(mail_cfg):
    """One plain sentence for the person when the mailbox refuses the connection."""
    return HINTS.get((mail_cfg or {}).get("provider") or "", "")


def with_hint(message, mail_cfg):
    h = hint(mail_cfg)
    try:                                   # 0.64: a certificate refused → most often an antivirus mail / HTTPS shield
        import neighbour
        t = neighbour.tls_hint(message)
    except ImportError:
        t = ""
    h = " ".join(x for x in (h, t) if x)
    return f"{message}. {h}" if h else message


def read_secret(env, service):
    """A secret (password, private calendar link) from an environment variable or the system store: macOS Keychain,
    Windows Credential Manager, Linux Secret Service (scripts/secret_store.py) — never from files."""
    if env and os.environ.get(env):
        return os.environ[env]
    if not service:
        return ""
    import secret_store
    return secret_store.get(service)


def _password(mail_cfg):
    env = mail_cfg.get("password_env") or "FLOKTRON_MAIL_PASSWORD"
    service = mail_cfg.get("keychain_service")
    pwd = read_secret(env, service)
    if pwd:
        return pwd
    raise MailError(f"No mail password: set environment variable {env}"
                    + (f" or save it in the system store: python3 scripts/secret_store.py set {service}" if service else ""))


LOCAL_NAMES = {"localhost", "localhost.localdomain"}


def is_local(host):
    """True only for this computer: a loopback IP or the name localhost. No DNS lookup — a name never counts."""
    h = str(host or "").strip().strip("[]").lower()
    if h in LOCAL_NAMES:
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def tls_context(host, self_signed, mail_cfg):
    """The TLS context for one mail server connection.
    Normal servers: full certificate and host-name check. Proton Bridge (self_signed): only the exported Bridge
    certificate in mail.tls_cert, or — without it — no check, but only for an address on this computer."""
    ctx = ssl.create_default_context()
    if not self_signed:
        return ctx
    cert = (mail_cfg or {}).get("tls_cert") or ""
    if cert:
        if not os.path.isfile(cert):
            raise MailError(f"mail.tls_cert not found: {cert}")
        ctx = ssl.create_default_context(cafile=cert)   # only this certificate is trusted ...
        ctx.check_hostname = False                       # ... Bridge's certificate is not issued for a host name
        return ctx
    if not is_local(host):
        raise MailError(f"Refused: certificate check can be off only for Proton Bridge on this computer (127.0.0.1), "
                        f"not for {host}. Export Bridge's certificate and set mail.tls_cert, or use the local address.")
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE   # local self-signed Bridge; traffic stays on this computer
    return ctx


def _int(v, default, lo, hi):
    try:
        return min(hi, max(lo, int(v)))
    except (TypeError, ValueError):
        return default


class Sender:
    """Open once, send many messages, close. Use as: with Sender(cfg) as s: s.send(msg)"""

    def __init__(self, mail_cfg, cfg=None, base=None, log=None):
        """cfg — the whole config.yaml, base — the base workbook: where the known addresses come from. A script that
        passes neither may write only to the addresses in the mail: section (the manager, support)."""
        self._cfg = mail_cfg
        mode = str(mail_cfg.get("recipients_check") or "strict").lower()
        self.mode = mode if mode in MODES else "strict"
        self.known = known_addresses(mail_cfg, cfg, base) if self.mode != "off" else set()
        self.log = log if log is not None else os.path.join(ROOT, "data", "mail_out.jsonl")
        self.max_rcpt = _int(mail_cfg.get("max_recipients"), MAX_RCPT, 1, 100)
        self.max_hour = _int(mail_cfg.get("max_per_hour"), MAX_HOUR, 1, 5000)
        self._hour = None            # letters of the last hour: read from the journal once, then counted here
        provider = mail_cfg.get("provider", "smtp")
        if provider not in PRESETS:
            raise MailError(f"Unknown mail.provider '{provider}'. Use one of: {', '.join(PRESETS)}")
        p = PRESETS[provider]
        self.provider = provider
        self.host = mail_cfg.get("smtp_host") or p["host"]
        self.port = int(mail_cfg.get("smtp_port") or p["port"])
        self.self_signed = p["self_signed"]
        self.user = mail_cfg.get("user") or ""
        self.fallback_from = mail_cfg.get("fallback_from") or self.user
        if not self.host or not self.user:
            raise MailError("mail.smtp_host and mail.user must be set in config.yaml")
        self._pwd = "" if self.provider == "outlook" else _password(mail_cfg)   # Outlook: Microsoft sign-in, no password
        self._s = None
        self._lost = False           # the connection broke: nothing more goes through it, open a new Sender
        self._began = None           # see _watch

    def __enter__(self):
        ctx = tls_context(self.host, self.self_signed, self._cfg)   # Bridge: local only, or its exported certificate
        try:
            self._s = smtplib.SMTP(self.host, self.port, timeout=60)
            self._s.starttls(context=ctx)
            if self.provider == "outlook":
                from mail import microsoft
                microsoft.smtp_auth(self._s, self._cfg)
            else:
                self._s.login(self.user, self._pwd)
        except Exception as e:
            raise MailError(with_hint(f"Cannot connect to {self.host}:{self.port} — {e}", self._cfg)) from e
        return self

    def unknown(self, msg, approved=()):
        ok = self.known | {norm(a) for a in (approved or ()) if norm(a)}
        return [a for a in recipients(msg) if a not in ok]

    def _notice(self, bad, sent):
        """One short letter to the manager: which script wanted which address. Once a day per script and address."""
        to, script = norm(self._cfg.get("manager_address")), script_name()
        bad = [a for a in bad if not told_today(self.log, script, a)]
        if not to or not bad:
            return
        from email.message import EmailMessage
        m = EmailMessage()
        m["From"], m["To"] = self._cfg.get("from") or self.user, to
        m["Subject"] = "FLOKTRON: " + ("a letter went to an address nobody entered" if sent
                                        else "a letter was NOT sent — unknown address")
        twins = []
        try:                                                    # 0.68: «anna@firrna…» next to the known «anna@firma…»
            _scripts_on_path()
            import lookalike
            twins = [f"{a} LOOKS LIKE the known {t}, but it is another address"
                     for a in bad for t in [lookalike.looks_like(a, self.known)] if t]
        except ImportError:
            pass
        m.set_content(f"{script} wanted to write to: {', '.join(bad)}\n\n"
                      + ("".join("⚠ " + t + "\n" for t in twins) + "\n" if twins else "")
                      + ("It was sent (mail.recipients_check: warn)." if sent else "It was not sent.")
                      + "\nFLOKTRON writes only to addresses typed into config.yaml or the Rays sheet, or approved by"
                        " a person for that letter. If the address is right, add it there. If you do not know it,"
                        " look at what changed: data/mail_out.jsonl, data/run.log.\n")
        try:
            self._s.send_message(m)
            journal(self.log, script=script, to=[to], about=bad, result="notice")
        except Exception:  # noqa: BLE001 — the notice is a courtesy; the refusal itself already happened
            pass

    def _limits(self, to):
        """The gate's own protection — it works in every mode, also «off»: a malformed address, a letter to a crowd
        and a flood of letters are refused before anything else is looked at."""
        script = script_name()
        odd = [a[:80] for a in to if not valid(a)]
        if odd:
            journal(self.log, script=script, to=[a[:80] for a in to][:self.max_rcpt], unknown=odd, result="refused-malformed")
            raise RecipientRefused(f"not sent: this is not a plain e-mail address: {', '.join(odd)[:200]}")
        if not to:
            raise RecipientRefused("not sent: the letter has no recipient")
        if len(to) > self.max_rcpt:
            journal(self.log, script=script, to=to[:self.max_rcpt], count=len(to), result="refused-too-many")
            raise MailLimit(f"not sent: {len(to)} recipients in one letter, the limit is {self.max_rcpt} (mail.max_recipients)")
        if self._hour is None:
            self._hour = sent_last_hour(self.log)
        if self._hour >= self.max_hour:
            if not told_today(self.log, script, "limit"):
                journal(self.log, script=script, to=[], about=["limit"], result="notice")
                journal(self.log, script=script, to=to, result="refused-hour-limit")
            raise MailLimit(f"not sent: {self._hour} letters went out in the last hour, the limit is {self.max_hour} "
                            f"(mail.max_per_hour) — look at data/mail_out.jsonl")

    def send(self, msg, approved=()):
        """approved — addresses a PERSON approved for this very letter (never taken from incoming text)."""
        if self._lost:               # nothing was handed over: the caller may send this letter in a new connection
            raise MailError("not sent: the connection to the mail server was lost")
        to = recipients(msg)
        self._limits(to)
        self._hour += 1
        if self.mode != "off":
            bad = self.unknown(msg, approved)
            if bad and self.mode == "strict":
                journal(self.log, script=script_name(), to=to, unknown=bad, result="refused")
                self._notice(bad, sent=False)
                raise RecipientRefused(f"not sent: {', '.join(bad)} is not an address from config.yaml or the Rays "
                                       f"sheet and nobody approved it (mail.recipients_check, docs/MAIL_GATE.md)")
            if bad:
                self._notice(bad, sent=True)
            self._send(msg)
            journal(self.log, script=script_name(), to=to, result="sent-unknown" if bad else "sent",
                    **({"unknown": bad} if bad else {}))
            return
        self._send(msg)
        journal(self.log, script=script_name(), to=to, result="sent")

    def _watch(self):
        """→ a list that gets an entry once the text of a letter starts to go to the server. A connection that broke
        before that delivered nothing; after that nobody can tell."""
        began, data = [], getattr(self._s, "data", None)
        if data is None:                                        # cannot be told apart: treated as «maybe delivered»
            return [True]

        def go(text):
            began.append(True)
            return data(text)
        self._s.data = go
        return began

    def _send(self, msg):
        if self._began is None:
            self._began = self._watch()
        elif hasattr(self._s, "data"):
            self._began.clear()
        try:
            try:
                self._s.send_message(msg)
            except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError):
                # some servers refuse a From address that is only an alias — retry from the login address
                if msg["From"] == self.fallback_from:
                    raise
                del msg["From"]
                msg["From"] = self.fallback_from
                if hasattr(self._s, "data"):     # refused for sure: a connection that breaks now delivered nothing yet
                    self._began.clear()
                self._s.send_message(msg)
        except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused, smtplib.SMTPNotSupportedError) as e:
            journal(self.log, script=script_name(), to=recipients(msg), result="refused-by-server")
            err = LetterRefused(f"not sent: the mail server refused the letter ({type(e).__name__})")
            codes = [c for c, _ in e.recipients.values()] if isinstance(e, smtplib.SMTPRecipientsRefused) else [
                getattr(e, "smtp_code", 500)]
            err.final = all(c >= 500 for c in codes)
            raise err from e
        except (OSError, smtplib.SMTPServerDisconnected) as e:
            self._lost = True
            if not self._began:
                journal(self.log, script=script_name(), to=recipients(msg), result="not-sent")
                raise LetterRefused("not sent: the connection to the mail server broke before the letter went out "
                                    f"({type(e).__name__})") from e
            journal(self.log, script=script_name(), to=recipients(msg), result="unclear")
            raise SendUnclear(f"the connection broke while sending ({type(e).__name__}): it is not known whether the "
                              "letter was delivered, it is not sent again") from e

    def __exit__(self, *exc):
        try:
            self._s.quit()
        except Exception:
            pass


def foreign_senders(scripts_dir=None):
    """Program files that could send mail past the gate: any script besides this one that uses smtplib."""
    base = scripts_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    me, out = os.path.abspath(__file__), []
    for d, dirs, files in os.walk(base):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            p = os.path.join(d, f)
            if f.endswith(".py") and os.path.abspath(p) != me:
                try:
                    with open(p, encoding="utf-8", errors="replace") as fh:
                        if re.search(r"^\s*(import|from)\s+smtplib\b", fh.read(), re.M):
                            out.append(os.path.relpath(p, base))
                except OSError:
                    pass
    return sorted(out)


def lookalike_lines(known):
    """0.68: among the addresses a person entered — one in the technical form xn--…, or two that differ only by
    look-alike characters (0/O, 1/l, rn/m). A warning to read them once more; nothing is refused because of it."""
    try:
        _scripts_on_path()
        import lookalike
    except ImportError:
        return []
    out, known = [], sorted(known)
    for a in known:
        w = lookalike.address_warning(a, [k for k in known if k != a])
        if w:
            out.append(f"⚠️ entered address {a}: {w} — read it letter by letter")
    return out


def check(cfg=None, base=None, log=None):
    """Is the gate in place? → (ok, [lines]). Read only: the mode, how many addresses are known, whether the journal
    chain is whole, whether another script could send past the gate, and the fingerprint of this file (compare it
    with the release: `python3 scripts/update_check.py --verify`)."""
    mail = (cfg or {}).get("mail") or {}
    mode = str(mail.get("recipients_check") or "strict").lower()
    mode = mode if mode in MODES else "strict"
    log = log if log is not None else os.path.join(ROOT, "data", "mail_out.jsonl")
    jok, jmsg = verify_journal(log)
    others = foreign_senders()
    with open(os.path.abspath(__file__), "rb") as f:
        fp = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    lines = [("✅" if mode == "strict" else "⚠️") + f" recipients check: {mode}"
             + ("" if mode == "strict" else " — letters to unknown addresses are NOT stopped"),
             f"ℹ️ known addresses: {len(known_addresses(mail, cfg, base))} (config.yaml + Rays sheet)",
             *lookalike_lines(known_addresses(mail, cfg, base)),
             ("✅" if jok else "❌") + f" journal data/mail_out.jsonl: {jmsg}",
             ("✅ no other script sends mail by itself" if not others
              else "❌ these scripts can send mail past the gate: " + ", ".join(others)),
             f"ℹ️ fingerprint of the gate (scripts/mail/send.py): {fp[:16]}…"]
    return mode == "strict" and jok and not others, lines


if __name__ == "__main__":
    import argparse
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    ap = argparse.ArgumentParser(description="FLOKTRON · the mail gate: is it in place? (reads only)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--base", default=os.path.join(ROOT, "data", "floktron_base.xlsx"))
    a = ap.parse_args()
    conf = {}
    if os.path.exists(a.config):
        import yaml
        with open(a.config, encoding="utf-8") as fh:
            conf = yaml.safe_load(fh) or {}
    good, out = check(conf, a.base)
    print("\n".join(out))
    sys.exit(0 if good else 1)
