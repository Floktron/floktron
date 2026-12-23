# -*- coding: utf-8 -*-
"""FLOKTRON · partner_mail.py — letters between partner companies: invited, signed, kept on your own computer.

TEST FEATURE (0.76), off by default: config.yaml → partner_mail.enabled: true.

Two companies that both use FLOKTRON (a general contractor and a tile supplier, say) write business letters to each
other — a request, an offer, an order, a confirmation — and each keeps a proof of what was sent and received.

How it works — there is NO FLOKTRON server and no catalogue of companies:
  * The letters travel as ORDINARY E-MAIL, from each company's own address, through each company's own mail service,
    with its own logo and signature. FLOKTRON delivers nothing itself.
  * Partners find each other by INVITATION, never by search. Company A makes a one-time code (valid 24 hours) and gives
    it to B any way it likes (e-mail, Telegram, paper). Inside the code: A's address, A's PUBLIC key for this pair, a
    fingerprint of a random number A keeps to itself for now, and a one-time word that shows B holds the code. Nothing
    in it lets its reader sign a letter. B accepts (or ignores it: after 24 hours the code is dead).
  * Each company has ITS OWN key for the pair (Ed25519). The private half never leaves its computer: it is not in the
    code, not in a letter, and the partner does not have it either.
  * Accepting sends one signed «hello» letter with B's public key to A. A's FLOKTRON keeps that key and answers with
    the random number. B checks it against the fingerprint in the code. Now both computers show the same 6 digits,
    made from both public keys and that number: the two people compare them by PHONE and confirm. Only then the pair is
    active. If someone changed the code on the way or accepted it in B's place, the keys differ and so do the digits;
    because B's key arrives before the number is told, nobody can choose a key that gives the right digits.
  * Every partner letter carries a signature (Ed25519 over the sender, the receiver, the time it was signed, the
    subject, the kind, a running number and the content of every part of the letter, attachments too) made with the
    sender's own key. It travels twice: in a header X-FLOKTRON-Partner and in a small attachment
    «floktron-partner.sig», because some mail services (Proton, 01.12.2026 test) drop unknown headers and rewrite the
    Date header and the text encoding on the way. What is signed is what survives that: the decoded text, not its
    encoding; the signing time inside the signature, not the Date header. The receiving FLOKTRON checks it: changed,
    forged, replayed or from another address → refused and logged. A signed letter is never «more true» than it says:
    it proves it came unchanged from the partner's FLOKTRON, not that the order is wise.
  * Each company keeps its own copy (.eml), its SHA-256 and a journal with a chain of fingerprints
    (data/partner_mail/) — the two archives match line by line. Nothing goes to SIA KOAGU ELEMENT or anyone else.
  * Per partner: accept letters into the journal yes / no, which kinds (request, offer, order, confirm, other),
    pause, off. Off = the partner's letters are ordinary mail again.
Pairs made before 1.1.17 used one common key made from the code: they are not accepted any more, link the partner again.
Honest limit: the signature shows which FLOKTRON signed the letter; who the company is, the two people settle by phone.
Whether this is enough for the tax office or a court is a question to the lawyer (questions 44–47) — until the answer it
is a test.

Usage:
    python3 scripts/partner_mail.py invite --email info@partner.lv              # the code lives 24 hours (0.99.89)
    python3 scripts/partner_mail.py accept FLK2-… --name "Partner SIA" [--apply]   # sends the signed hello
    python3 scripts/partner_mail.py read [--folder DIR] [--apply]                   # reads the mailbox (or .eml files), answers a hello
    python3 scripts/partner_mail.py confirm PM-0001 123456                          # after the phone call, on both sides
    python3 scripts/partner_mail.py send PM-0001 --kind order --subject "…" --body-file order.txt [--attach f.pdf] [--apply]
    python3 scripts/partner_mail.py set PM-0001 [--accept yes|no] [--kinds order,confirm] [--pause|--resume|--off]
    python3 scripts/partner_mail.py list
    python3 scripts/partner_mail.py verify                                           # journal and archive whole?
    python3 scripts/partner_mail.py demo                                             # two FICTIONAL companies, no mail
Without --apply nothing is sent: the letter is written as .eml to data/partner_mail/outbox/ (a dry run, and the way
the demo and the tests pass letters from one company to the other).
"""
import argparse
import base64
import datetime as dt
import email
import email.policy
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import durable  # noqa: E402
from mail import letter  # noqa: E402

DATA = os.path.join(ROOT, "data")
HEADER = "X-FLOKTRON-Partner"
SIG_FILE = "floktron-partner.sig"
KINDS = ("request", "offer", "order", "confirm", "other")
CODE_PREFIX = "FLK2-"
OLD_PREFIX = "FLK1-"              # before 1.1.17: the code held the common key of the pair
MAX_RAW = 25 * 1024 * 1024          # a partner letter bigger than this is not read
ADDR_RX = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,24}$")


class PartnerError(Exception):
    pass


RELINK = ("was linked before 1.1.17, when both sides shared one key made from the invitation code. Such a link is not used "
          "any more: update FLOKTRON on both sides, make a new invitation and compare the new digits by phone")


# ---------------------------------------------------------------- files

def paths(data=DATA):
    base = os.path.join(data, "partner_mail")
    return dict(dir=base, partners=os.path.join(base, "partners.json"), journal=os.path.join(base, "journal.jsonl"),
                archive=os.path.join(base, "archive"), outbox=os.path.join(base, "outbox"),
                keys=os.path.join(base, "keys.json"))


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, type(default)) else default
    except (OSError, ValueError):
        return default


def _save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
    durable.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load(data=DATA):
    return _load_json(paths(data)["partners"], {})


def save(partners, data=DATA):
    _save_json(paths(data)["partners"], partners)


def now_iso():
    return dt.datetime.now().replace(microsecond=0).isoformat()


def clean_addr(a):
    a = parseaddr(str(a or ""))[1].strip().lower()
    return a if ADDR_RX.match(a) else ""


# ---------------------------------------------------------------- our key for the pair: system store, never config

def _ed():
    """→ the Ed25519 module of `cryptography`, or a plain refusal: without it nothing is signed and nothing is believed."""
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
        return ed25519
    except ImportError:
        raise PartnerError("partner letters need the Python package `cryptography` (requirements.txt). There is no ready "
                           "package for a Mac with an Intel processor — there partner letters do not work") from None


def new_key():
    """→ (private 32 bytes, public 32 bytes)"""
    k = _ed().Ed25519PrivateKey.generate()
    return k.private_bytes_raw(), k.public_key().public_bytes_raw()


def public_of(private):
    return _ed().Ed25519PrivateKey.from_private_bytes(private).public_key().public_bytes_raw()


NO_KEY = bytes(32)


def pack(private, peer, number, word):
    """What is kept for one pair: our private key, the partner's public key, the inviter's number (or, at the accepter,
    its fingerprint from the code) and the one-time word of the code. The partner's key is here and not in
    partners.json, so that a change in that file cannot replace it."""
    return (bytes([3]) + private + peer + number + word).hex()


def unpack(text):
    """→ dict(private, peer, number, word), or None: nothing kept, or kept by a version before 1.1.17."""
    try:
        b = bytes.fromhex(text or "")
    except ValueError:
        return None
    if len(b) != 1 + 32 + 32 + 32 + 16 or b[0] != 3:
        return None
    return dict(private=b[1:33], peer=b[33:65], number=b[65:97], word=b[97:])


class Keys:
    """The keys of the pairs. store='system' → the system store (Keychain, Credential Manager, Secret Service) via
    secret_store.py; store='file' → data/partner_mail/keys.json, 0600 — ONLY for tests and the demo."""

    def __init__(self, data=DATA, store="system"):
        self.data, self.store = data, store

    def _svc(self, pid):
        return "FLOKTRON_PARTNER_" + pid

    def put(self, pid, secret_hex):
        if self.store == "file":
            p = paths(self.data)["keys"]
            d = _load_json(p, {})
            d[pid] = secret_hex
            _save_json(p, d)
            return
        import secret_store
        err = secret_store.put(self._svc(pid), secret_hex)
        if err:
            raise PartnerError(f"the key of the pair could not be kept in the system store: {err}")

    def get(self, pid):
        if self.store == "file":
            return _load_json(paths(self.data)["keys"], {}).get(pid, "")
        import secret_store
        return secret_store.get(self._svc(pid))

    def drop(self, pid):
        if self.store == "file":
            p = paths(self.data)["keys"]
            d = _load_json(p, {})
            if d.pop(pid, None) is not None:
                _save_json(p, d)
        # the system store keeps it; «off» makes the pair unusable anyway (status checked before every use)


# ---------------------------------------------------------------- the journal: a chain of fingerprints

def _line_hash(prev, entry):
    body = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev + "\n" + body).encode("utf-8")).hexdigest()


def read_journal(data=DATA):
    out = []
    try:
        with open(paths(data)["journal"], encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        out.append({"_bad": n})
    except OSError:
        pass
    return out


def journal(data, **entry):
    p = paths(data)
    os.makedirs(p["dir"], exist_ok=True)
    lines = read_journal(data)
    prev = lines[-1].get("h", "") if lines else ""
    rec = {"ts": entry.pop("ts", None) or now_iso(), **entry, "prev": prev}
    rec["h"] = _line_hash(prev, {k: v for k, v in rec.items() if k != "h"})
    with open(p["journal"], "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return rec


def verify(data=DATA):
    """→ (ok, message): the journal chain is whole and every archived letter still has its fingerprint."""
    lines, prev = read_journal(data), ""
    for n, rec in enumerate(lines, 1):
        if "_bad" in rec:
            return False, f"journal line {n}: not readable"
        if rec.get("prev") != prev:
            return False, f"journal line {n}: the line before it is not the one it was written after (removed or changed?)"
        if rec.get("h") != _line_hash(prev, {k: v for k, v in rec.items() if k != "h"}):
            return False, f"journal line {n}: changed after it was written"
        prev = rec["h"]
        f = rec.get("file")
        if f:
            fp = os.path.join(paths(data)["dir"], f)
            try:
                with open(fp, "rb") as fh:
                    if hashlib.sha256(fh.read()).hexdigest() != rec.get("sha256"):
                        return False, f"journal line {n}: the archived letter {f} was changed"
            except OSError:
                return False, f"journal line {n}: the archived letter {f} is missing"
    return True, f"{len(lines)} lines, the chain is whole, every archived letter matches"


# ---------------------------------------------------------------- the invitation code

def _b32(b):
    return base64.b32encode(b).decode("ascii").rstrip("=")


def _unb32(s):
    s = re.sub(r"[\s\-]", "", s.upper())
    return base64.b32decode(s + "=" * (-len(s) % 8))


def make_code(pid_bytes, public, commitment, word, expires_day, inviter):
    """FLK2-… : version 2 | pair id (6 bytes) | the inviter's PUBLIC key (32) | SHA-256 of the inviter's number (32) |
    one-time word (16) | expiry (days since 1970, 4) | inviter address | check 4."""
    days = (expires_day - dt.date(1970, 1, 1)).days
    body = bytes([2]) + pid_bytes + public + commitment + word + days.to_bytes(4, "big") + inviter.encode("ascii")
    return CODE_PREFIX + _b32(body + hashlib.sha256(body).digest()[:4])


def read_code(code, today=None):
    """→ dict(pid, public, commitment, word, expires, inviter). PartnerError for a mistyped, foreign, old or expired code."""
    code = (code or "").strip()
    if code.upper().startswith(OLD_PREFIX):
        raise PartnerError("this code was made by FLOKTRON before 1.1.17 and is not accepted any more — ask the partner to "
                           "update FLOKTRON and to make a new invitation")
    if not code.upper().startswith(CODE_PREFIX):
        raise PartnerError(f"this is not a FLOKTRON partner code (it starts with {CODE_PREFIX})")
    try:
        raw = _unb32(code[len(CODE_PREFIX):])
    except (ValueError, base64.binascii.Error):
        raise PartnerError("the code is damaged — copy it again, whole") from None
    if len(raw) < 1 + 6 + 32 + 32 + 16 + 4 + 6 + 4 or raw[0] != 2:
        raise PartnerError("the code is damaged — copy it again, whole")
    body, chk = raw[:-4], raw[-4:]
    if not hmac.compare_digest(hashlib.sha256(body).digest()[:4], chk):
        raise PartnerError("the code is damaged — copy it again, whole")
    expires = dt.date(1970, 1, 1) + dt.timedelta(days=int.from_bytes(body[87:91], "big"))
    inviter = clean_addr(body[91:].decode("ascii", "replace"))
    if not inviter:
        raise PartnerError("the code is damaged — copy it again, whole")
    if (today or dt.date.today()) > expires:
        raise PartnerError(f"the code expired on {expires.isoformat()} — ask for a new one")
    return dict(pid="PM-" + body[1:7].hex().upper(), public=body[7:39], commitment=body[39:71], word=body[71:87],
                expires=expires, inviter=inviter)


def check_digits(inviter_public, accepter_public, number, word, pid, inviter, accepter):
    """The 6 digits both people read to each other by phone: made from BOTH public keys and the inviter's number."""
    h = hashlib.sha256(b"floktron-partner-digits-v3")
    for x in (inviter_public, accepter_public, number, word, pid.encode(), inviter.encode(), accepter.encode()):
        h.update(len(x).to_bytes(4, "big") + x)
    return f"{int.from_bytes(h.digest()[:8], 'big') % 1000000:06d}"


def code_proof(word, pid, public):
    """Shows that the hello comes from someone who holds the code. It keeps strangers from using up an invitation; WHO
    holds the code is settled only by the digits on the phone."""
    return _b64(hmac.new(word, b"floktron-partner-hello-v3" + pid.encode() + public, hashlib.sha256).digest())


def _b64(b):
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _unb64(s, size):
    """→ bytes of exactly `size`, or None"""
    try:
        b = base64.urlsafe_b64decode(str(s) + "=" * (-len(str(s)) % 4))
    except (ValueError, base64.binascii.Error):
        return None
    return b if len(b) == size else None


# ---------------------------------------------------------------- the signature of one letter

def _is_sig(part):
    return (part.get_filename() or "") == SIG_FILE


def _parts_digest(msg):
    h = hashlib.sha256()
    for part in msg.walk():
        if part.is_multipart() or _is_sig(part):
            continue
        payload = part.get_payload(decode=True) or b""
        if part.get_content_maintype() == "text":   # mail servers and files may store CRLF or LF: the same letter
            payload = payload.replace(b"\r\n", b"\n").rstrip(b"\n")
        h.update(str(part.get_content_type()).encode() + b"\0" + hashlib.sha256(payload).digest())
    return h.hexdigest()


EXTRAS = ("key", "proof", "num")      # hello: the accepter's public key and the proof of the code; answer: the number


def canonical(msg, pid, kind, seq, t, extra=None):
    """What is signed. The signing time t (unix seconds) and not the Date header, because a mail service may rewrite Date
    on the way (Proton did: another time zone, 4 seconds later). A JSON list, so that no field can run into the next."""
    extra = extra or {}
    return b"floktron-partner-letter-v3\n" + json.dumps(
        [pid, kind, int(seq), str(t), clean_addr(msg.get("From")), clean_addr(msg.get("To")),
         str(msg.get("Message-ID") or ""), str(msg.get("Subject") or ""), _parts_digest(msg),
         [[k, str(extra[k])] for k in EXTRAS if extra.get(k)]], ensure_ascii=True).encode("ascii")


def _sig_text(value):
    return (f"{HEADER}: {value}\n\n"
            "FLOKTRON partner letters: the signature of this letter for the partner's FLOKTRON. Nothing secret inside.\n")


def sign(msg, pid, private, kind, seq, t=None, extra=None):
    """Sign the letter with our own key and carry the signature twice: in the header and in floktron-partner.sig."""
    t = int(t if t is not None else dt.datetime.now(dt.timezone.utc).timestamp())
    msg.add_attachment(_sig_text("pending").encode(), maintype="application", subtype="octet-stream", filename=SIG_FILE)
    # signed as the receiver will read it: the letter as it goes on the wire, parsed back
    wire = email.message_from_bytes(msg.as_bytes(policy=email.policy.SMTP), policy=email.policy.default)
    sig = _b64(_ed().Ed25519PrivateKey.from_private_bytes(private).sign(canonical(wire, pid, kind, seq, t, extra)))
    more = "".join(f"{k}={extra[k]}; " for k in EXTRAS if (extra or {}).get(k))
    # the signature in two halves: a word longer than a header line would be re-encoded on the way
    value = f"v=3; p={pid}; k={kind}; n={seq}; t={t}; {more}s1={sig[:43]}; s2={sig[43:]}"
    msg[HEADER] = value
    for part in msg.iter_attachments():
        if _is_sig(part):
            part.set_content(_sig_text(value).encode(), maintype="application", subtype="octet-stream",
                             filename=SIG_FILE)


def parse_header(v):
    d = {}
    for kv in str(v or "").split(";"):
        if "=" in kv:
            k, val = kv.split("=", 1)
            d[k.strip()] = val.strip()
    return d


def find_sig(msg):
    """The signature line: from the header, or — when a mail service dropped the header — from floktron-partner.sig."""
    if msg.get(HEADER):
        return str(msg.get(HEADER))
    for part in msg.walk():
        if not part.is_multipart() and _is_sig(part):
            body = (part.get_payload(decode=True) or b"")[:2000].decode("utf-8", "replace")
            for line in body.splitlines():
                if line.startswith(HEADER + ":"):
                    return line.split(":", 1)[1].strip()
    return ""


def _sig_part_clean(msg, value):
    """floktron-partner.sig is the one part the signature leaves out, so it may hold the signature and nothing else."""
    parts = [p for p in msg.walk() if not p.is_multipart() and _is_sig(p)]
    return len(parts) <= 1 and all((p.get_payload(decode=True) or b"").split() == _sig_text(value).encode().split()
                                   for p in parts)


def check(msg, public):
    """→ (ok, signature dict): signed by the holder of the private half of `public`, and unchanged."""
    line = find_sig(msg)
    h = parse_header(line)
    if h.get("v") != "3" or not h.get("p") or h.get("k") not in KINDS + ("hello", "answer") \
            or not re.fullmatch(r"[0-9]{1,12}", h.get("n", "")) or not re.fullmatch(r"[0-9]{1,12}", h.get("t", "")):
        return False, h
    sig = _unb64(h.get("s1", "") + h.get("s2", ""), 64)
    if not public or public == NO_KEY or not sig or not _sig_part_clean(msg, line):
        return False, h
    from cryptography.exceptions import InvalidSignature
    try:
        _ed().Ed25519PublicKey.from_public_bytes(public).verify(sig, canonical(msg, h["p"], h["k"], h["n"], h["t"], h))
    except (InvalidSignature, ValueError):
        return False, h
    return True, h


# ---------------------------------------------------------------- sending (or writing .eml for a dry run)

def _cfg(path):
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except (OSError, ImportError):
        return {}


def our_address(cfg):
    m = (cfg or {}).get("mail") or {}
    return clean_addr(m.get("from") or m.get("user"))


def deliver(msg, data, cfg, apply):
    """--apply: through the company's own mailbox (mail/send.py). Without: data/partner_mail/outbox/<n>.eml."""
    if apply:
        from mail.send import Sender
        # through the mail gate (0.66): the partner's address was typed by the manager (invite --email) or came in the
        # code the manager pasted (accept) — a person approved it; never an address taken from an incoming letter
        with Sender((cfg or {}).get("mail") or {}, cfg) as s:
            s.send(msg, approved=[clean_addr(msg.get("To"))])
        return "sent"
    out = paths(data)["outbox"]
    os.makedirs(out, exist_ok=True)
    n = len([x for x in os.listdir(out) if x.endswith(".eml")]) + 1
    p = os.path.join(out, f"{n:04d}.eml")
    with open(p, "wb") as f:
        f.write(msg.as_bytes(policy=email.policy.SMTP))
    return p


def invite_file(data, pid, code):
    """The invitation code is for one partner: it goes to a file only the owner can read, never to a log."""
    d = os.path.join(paths(data)["dir"], "invites")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, pid + ".txt")
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(code + "\n")
    return p


def drop_invite_file(data, pid):
    try:
        os.remove(os.path.join(paths(data)["dir"], "invites", pid + ".txt"))
    except OSError:
        pass


def archive(data, pid, direction, raw):
    sha = hashlib.sha256(raw).hexdigest()
    rel = os.path.join("archive", pid, f"{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}-{direction}-{sha[:12]}.eml")
    p = os.path.join(paths(data)["dir"], rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "wb") as f:
        f.write(raw)
    durable.replace(p + ".tmp", p)
    return rel.replace(os.sep, "/"), sha


def new_letter(fr, to, subject, body, attach=()):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = fr, to, subject
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=fr.split("@")[-1])
    m.set_content(body)
    for a in attach:
        with open(a, "rb") as f:
            m.add_attachment(f.read(), maintype="application", subtype="octet-stream", filename=os.path.basename(a))
    return m


# ---------------------------------------------------------------- commands

INVITE_HOURS = 24          # 0.99.89: an invitation code lives 24 hours (was 7 days, 14 at most)


def invite(email_to, days, data, cfg, keys, today=None):
    """`days` is kept for old callers and is not used: the code names the day on which its 24 hours run out, and the
    inviter refuses an acceptance that arrives later than `expires_at` (the exact moment)."""
    me = our_address(cfg)
    to = clean_addr(email_to)
    if not me:
        raise PartnerError("set mail.from (or mail.user) in config.yaml — the invitation carries your address")
    if not to:
        raise PartnerError("give the partner's e-mail address: --email info@partner.lv")
    pid_b, number, word = secrets.token_bytes(6), secrets.token_bytes(32), secrets.token_bytes(16)
    private, public = new_key()
    pid = "PM-" + pid_b.hex().upper()
    live = today is None or today == dt.date.today()          # a test or --today gives its own day: whole days then
    at = dt.datetime.now() + dt.timedelta(hours=INVITE_HOURS)
    exp = at.date() if live else today + dt.timedelta(days=1)
    keys.put(pid, pack(private, NO_KEY, number, word))
    ps = load(data)
    ps[pid] = dict(v=3, role="inviter", partner=to, name="", status="invited", expires=exp.isoformat(), accept=True,
                   kinds=list(KINDS), seq_out=0, seq_in=0, created=now_iso())
    if live:
        ps[pid]["expires_at"] = at.strftime("%Y-%m-%d %H:%M")
    save(ps, data)
    journal(data, pid=pid, what="invite", partner=to, expires=exp.isoformat())
    return pid, make_code(pid_b, public, hashlib.sha256(number).digest(), word, exp, me), exp


def accept(code, name, data, cfg, keys, apply=False, today=None):
    """→ (pair id, where the hello letter went). The digits come later, with the partner's answer (`read`)."""
    c = read_code(code, today)
    me = our_address(cfg)
    if not me:
        raise PartnerError("set mail.from (or mail.user) in config.yaml first")
    if c["inviter"] == me:
        raise PartnerError("this is your own invitation — give it to the partner")
    ps = load(data)
    if c["pid"] in ps:
        raise PartnerError(f"this invitation was already used ({c['pid']})")
    private, public = new_key()
    keys.put(c["pid"], pack(private, c["public"], c["commitment"], c["word"]))
    ps[c["pid"]] = dict(v=3, role="accepter", partner=c["inviter"], name=name or "", status="waiting", accept=True,
                        kinds=list(KINDS), seq_out=1, seq_in=0, created=now_iso())
    save(ps, data)
    m = new_letter(me, c["inviter"], "FLOKTRON partner letters — invitation accepted",
                   f"{name or me} accepted your FLOKTRON partner invitation ({c['pid']}).\n\n"
                   "Your FLOKTRON answers this letter by itself (`read --apply`) and shows 6 digits. When the answer "
                   "arrives, the partner's FLOKTRON shows them too. Call the partner and compare the digits on both "
                   "screens. The digits are never in a letter.\n")
    sign(m, c["pid"], private, "hello", 1, extra=dict(key=_b64(public), proof=code_proof(c["word"], c["pid"], public)))
    raw = m.as_bytes(policy=email.policy.SMTP)
    rel, sha = archive(data, c["pid"], "out", raw)
    where = deliver(m, data, cfg, apply)
    journal(data, pid=c["pid"], what="accept", partner=c["inviter"], file=rel, sha256=sha)
    return c["pid"], where


def send_answer(pid, p, data, cfg, apply):
    """The inviter's answer to a hello, already signed and archived. Sent once; an answer that did not leave (no --apply,
    a mail error) is sent by the next `read --apply`. → a line for the person"""
    state = p.get("answer")
    if state == "sent" or (state == "outbox" and not apply) or not p.get("answer_file"):
        return ""
    try:
        with open(os.path.join(paths(data)["dir"], p["answer_file"]), "rb") as f:
            m = email.message_from_bytes(f.read(), policy=email.policy.default)
        where = deliver(m, data, cfg, apply)
    except Exception as e:  # noqa: BLE001 — whatever the mail service says, the pair stays whole and the answer waits
        return f"⚠ {pid}: the answer to {p['partner']} was not sent ({type(e).__name__}) — run `read --apply` again"
    p["answer"] = "sent" if where == "sent" else "outbox"
    return f"{pid}: the answer to {p['partner']}: {where}" + ("" if apply else " (not sent: run `read --apply`)")


def confirm(pid, digits, data):
    ps = load(data)
    p = ps.get(pid)
    if not p:
        raise PartnerError(f"no partner {pid}")
    if p.get("v") != 3:
        raise PartnerError(f"{pid} {RELINK}")
    if p.get("status") != "check":
        raise PartnerError(f"{pid} is {p.get('status')}: nothing to confirm" + {
            "invited": " — wait for the partner's acceptance letter, then `read --apply`",
            "waiting": " — wait for the partner's answer, then `read`"}.get(p.get("status"), ""))
    if not hmac.compare_digest(str(digits).strip(), p.get("digits", "")):
        journal(data, pid=pid, what="confirm-wrong")
        raise PartnerError("the digits do not match — do NOT confirm; make a new invitation (the code may have been changed or used by someone else)")
    p["status"], p["confirmed"] = "active", now_iso()
    save(ps, data)
    journal(data, pid=pid, what="confirm", partner=p["partner"])
    return p


def send(pid, kind, subject, body, attach, data, cfg, keys, apply=False):
    ps = load(data)
    p = ps.get(pid)
    if not p or p.get("status") != "active":
        raise PartnerError(f"{pid}: not an active partner (status {p.get('status') if p else 'unknown'})")
    if kind not in KINDS:
        raise PartnerError(f"kind must be one of: {', '.join(KINDS)}")
    if p.get("v") != 3:
        raise PartnerError(f"{pid} {RELINK}")
    k = unpack(keys.get(pid))
    if not k:
        raise PartnerError(f"{pid}: the key of the pair is not in the store on this computer")
    me = our_address(cfg)
    p["seq_out"] = int(p.get("seq_out", 0)) + 1
    m = new_letter(me, p["partner"], subject, body, attach)
    sign(m, pid, k["private"], kind, p["seq_out"])
    raw = m.as_bytes(policy=email.policy.SMTP)
    rel, sha = archive(data, pid, "out", raw)
    where = deliver(m, data, cfg, apply)
    save(ps, data)
    journal(data, pid=pid, what="out", kind=kind, n=p["seq_out"], partner=p["partner"], subject=subject[:120],
            file=rel, sha256=sha)
    return rel, sha, where


def _hello(raw, msg, h, pid, p, k, data, cfg, keys, today):
    """The inviter reads an acceptance: keep the partner's public key, make the digits, prepare the answer."""
    me, fr = our_address(cfg), clean_addr(msg.get("From"))
    public = _unb64(h.get("key", ""), 32)
    if p.get("role") != "inviter" or not public or public == NO_KEY or not check(msg, public)[0] \
            or not hmac.compare_digest(code_proof(k["word"], pid, public).encode(), h.get("proof", "").encode("utf-8", "replace")):
        journal(data, pid=pid, what="refused", why="hello", sender=fr)
        return "refused", pid, f"⚠ {pid}: an acceptance letter that does not fit the invitation — refused"
    if p.get("status") != "invited":
        if hmac.compare_digest(public, k["peer"]):
            return "seen", pid, f"{pid}: acceptance already handled"
        journal(data, pid=pid, what="refused", why="second-acceptance", sender=fr)
        return "refused", pid, (f"⚠ {pid}: a SECOND acceptance of the same invitation with another key — someone else has the "
                                f"code. Call the partner; do not confirm, turn the pair off (`set {pid} --off`) and make a "
                                "new invitation")
    late = p.get("expires_at") and (today is None or today == dt.date.today()) \
        and dt.datetime.now().strftime("%Y-%m-%d %H:%M") > p["expires_at"]
    if late or (today and dt.date.fromisoformat(p["expires"]) < today):
        journal(data, pid=pid, what="refused", why="expired", sender=fr)
        return "refused", pid, f"{pid}: the acceptance came after the invitation expired — make a new one"
    a = new_letter(me, p["partner"], "FLOKTRON partner letters — answer to your acceptance",
                   f"The invitation {pid} is accepted on both sides.\n\nYour FLOKTRON shows 6 digits when it reads this "
                   "letter. Call the partner and compare the digits on both screens. The digits are never in a letter.\n")
    sign(a, pid, k["private"], "answer", 1, extra=dict(num=_b64(k["number"])))
    keys.put(pid, pack(k["private"], public, k["number"], k["word"]))      # the partner's key first: only then the answer
    p["digits"] = check_digits(public_of(k["private"]), public, k["number"], k["word"], pid, me, fr)
    p["status"], p["seq_in"], p["seq_out"] = "check", 1, 1
    rel, sha = archive(data, pid, "in", raw)
    journal(data, pid=pid, what="accepted", partner=fr, file=rel, sha256=sha)
    rel, sha = archive(data, pid, "out", a.as_bytes(policy=email.policy.SMTP))
    journal(data, pid=pid, what="answer", partner=fr, file=rel, sha256=sha)
    p["answer"], p["answer_file"] = "due", rel
    drop_invite_file(data, pid)
    return "hello", pid, (f"{fr} accepted. When the partner has read the answer, call them and compare: {p['digits']} → "
                          f"python3 scripts/partner_mail.py confirm {pid} {p['digits']}")


def _answer(raw, msg, h, pid, p, k, data, cfg):
    """The accepter reads the inviter's answer: the number must be the one whose fingerprint was in the code."""
    me, fr = our_address(cfg), clean_addr(msg.get("From"))
    if p.get("role") != "accepter" or p.get("status") != "waiting":
        return "seen", pid, f"{pid}: the answer was already handled"
    number = _unb64(h.get("num", ""), 32)
    if not number or not hmac.compare_digest(hashlib.sha256(number).digest(), k["number"]):
        journal(data, pid=pid, what="refused", why="answer", sender=fr)
        return "refused", pid, f"⚠ {pid}: the answer does not fit the invitation code — refused; ask for a new invitation"
    p["digits"] = check_digits(k["peer"], public_of(k["private"]), number, k["word"], pid, fr, me)
    p["status"], p["seq_in"] = "check", int(h["n"])
    rel, sha = archive(data, pid, "in", raw)
    journal(data, pid=pid, what="answered", partner=fr, file=rel, sha256=sha)
    return "answer", pid, (f"{fr} answered. Call them and compare: {p['digits']} → "
                           f"python3 scripts/partner_mail.py confirm {pid} {p['digits']}")


def ingest(raws, data, cfg, keys, today=None, apply=False):
    """`apply`: the answer to an acceptance is sent through the mailbox; without it — written to the outbox.
    Read letters; only those with a FLOKTRON signature (header or floktron-partner.sig) are looked at. → list of (result, pid, text)."""
    me = our_address(cfg)
    ps, out, plain = load(data), [], {}
    for raw in raws:
        if not raw or len(raw) > MAX_RAW:
            continue
        try:
            msg = letter.parse(raw, email.policy.default)
            fr = clean_addr(msg.get("From"))
            line = find_sig(msg)
        except Exception as e:  # noqa: BLE001 — a damaged letter must not stop the partner's next one
            letter.skipped("partner_mail", raw, e)
            continue
        if me and fr == me:
            continue    # our own sent copy («All Mail», «Sent»): already archived when it was sent
        if not line:
            # ordinary mail — but never skipped silently when it is from a partner: a mail service may have
            # dropped the signature on the way, and the person must be able to see that something came
            for q, x in ps.items():
                if x.get("partner") == fr and x.get("status") in ("waiting", "check", "active"):
                    plain[q] = plain.get(q, 0) + 1
                    break
            continue
        h = parse_header(line)
        pid = h.get("p", "")
        p = ps.get(pid)
        if not p:
            out.append(("unknown", pid, f"a partner letter for an unknown pair {pid[:20]} from {fr} — ignored"))
            continue
        if fr != p["partner"] or (me and clean_addr(msg.get("To")) != me):
            journal(data, pid=pid, what="refused", why="address", sender=fr)
            out.append(("refused", pid, f"⚠ {pid}: the letter is from {fr}, not from the partner {p['partner']} — refused"))
            continue
        if p.get("v") != 3:
            out.append(("relink", pid, f"⚠ {pid} {RELINK}. The letter is not taken"))
            continue
        k = unpack(keys.get(pid))
        if k and h.get("k") == "hello":
            try:
                out.append(_hello(raw, msg, h, pid, p, k, data, cfg, keys, today))
            except PartnerError as e:
                out.append(("refused", pid, f"⚠ {pid}: {e}"))
            continue
        ok, h = check(msg, k["peer"]) if k else (False, h)
        if not ok:
            journal(data, pid=pid, what="refused", why="signature", sender=fr)
            out.append(("refused", pid, f"⚠ {pid}: the signature does not match (changed or forged) — refused, check by phone"))
            continue
        n = int(h["n"])
        if n <= int(p.get("seq_in", 0)):
            out.append(("seen", pid, f"{pid}: letter n={n} was already read"))
            continue
        if h["k"] == "answer":
            out.append(_answer(raw, msg, h, pid, p, k, data, cfg))
            continue
        if p.get("status") != "active":
            out.append(("held", pid, f"{pid}: a letter came, but the pair is {p.get('status')} — not taken"))
            continue
        if not p.get("accept", True) or h["k"] not in (p.get("kinds") or KINDS):
            p["seq_in"] = n
            journal(data, pid=pid, what="skipped", kind=h["k"], n=n)
            out.append(("skipped", pid, f"{pid}: a {h['k']} letter — you chose not to keep this kind; it stays ordinary mail"))
            continue
        p["seq_in"] = n
        rel, sha = archive(data, pid, "in", raw)
        journal(data, pid=pid, what="in", kind=h["k"], n=n, partner=fr, subject=str(msg.get("Subject") or "")[:120],
                file=rel, sha256=sha)
        out.append(("in", pid, f"✓ {pid} {h['k']} n={n}: «{str(msg.get('Subject') or '')[:80]}» — signature ok, kept"))
    for q, n in plain.items():
        out.append(("plain", q, f"{q}: {n} letter(s) from {ps[q]['partner']} without a FLOKTRON signature — ordinary "
                                "mail, not kept here. If one of them was sent from FLOKTRON, its signature was lost on "
                                "the way: ask the partner to send it again."))
    save(ps, data)              # before anything leaves: the digits and the partner's key are kept even if the mail fails
    for pid, p in ps.items():
        if p.get("status") in ("check", "active"):
            line = send_answer(pid, p, data, cfg, apply)
            if line:
                out.append(("sent" if p.get("answer") == "sent" else "due", pid, line))
    save(ps, data)
    return out


def set_partner(pid, data, accept_=None, kinds=None, state=None):
    ps = load(data)
    p = ps.get(pid)
    if not p:
        raise PartnerError(f"no partner {pid}")
    if accept_ is not None:
        p["accept"] = accept_
    if kinds is not None:
        bad = [k for k in kinds if k not in KINDS]
        if bad:
            raise PartnerError(f"unknown kind {bad[0]}; kinds: {', '.join(KINDS)}")
        p["kinds"] = kinds
    if state == "pause" and p.get("status") == "active":
        p["status"] = "paused"
    elif state == "resume" and p.get("status") == "paused":
        p["status"] = "active"
    elif state == "off":
        p["status"] = "off"
    save(ps, data)
    journal(data, pid=pid, what="set", accept=p.get("accept"), kinds=",".join(p.get("kinds") or []), status=p["status"])
    return p


# ---------------------------------------------------------------- the demo: two FICTIONAL companies, no mail at all

def _read(path):
    with open(path, "rb") as f:
        return f.read()


def demo(log=print):
    root = tempfile.mkdtemp(prefix="floktron_partner_demo_")
    try:
        a, b = os.path.join(root, "A"), os.path.join(root, "B")
        ca = {"mail": {"from": "birojs@test-buvnieks.example"}}
        cb = {"mail": {"from": "info@test-flizes.example"}}
        ka, kb = Keys(a, "file"), Keys(b, "file")
        log("TEST · FICTIONAL — two companies on this computer, letters passed as files, nothing is sent.\n")
        pid, code, exp = invite("info@test-flizes.example", 7, a, ca, ka)
        log(f"A (contractor) invites B: code valid until {exp} (FLK2-…, {len(code)} characters; never shown in a log)\n")
        _, hello = accept(code, "TEST Flīzes SIA", b, cb, kb)
        log("B accepts. No digits yet: B waits for A's answer")
        for r in ingest([_read(hello)], a, ca, ka):
            log(f"A reads B's mail: {r[2]}")
        digits_a = load(a)[pid]["digits"]
        for r in ingest([_read(os.path.join(paths(a)["outbox"], "0001.eml"))], b, cb, kb):
            log(f"B reads A's answer: {r[2]}")
        digits_b = load(b)[pid]["digits"]
        log(f"Phone call: A reads {digits_a}, B reads {digits_b} — {'same ✓' if digits_a == digits_b else 'DIFFERENT ✘'}")
        confirm(pid, digits_a, a)
        confirm(pid, digits_b, b)
        log("Both confirmed. The pair is active.\n")
        _, _, order = send(pid, "order", "Pasūtījums: flīzes 1000 m²", "Lūdzam piegādāt 1000 m² flīžu, objekts TEST.",
                           (), a, ca, ka)
        for r in ingest([_read(order)], b, cb, kb):
            log(f"B: {r[2]}")
        _, _, conf = send(pid, "confirm", "Apstiprinām: 1000 m², piegāde 10.12", "Apstiprinām pasūtījumu.", (), b, cb, kb)
        for r in ingest([_read(conf)], a, ca, ka):
            log(f"A: {r[2]}")
        forged = _read(order).replace("1000 m²".encode(), "9000 m²".encode())
        for r in ingest([forged.replace(b"n=2;", b"n=5;")], b, cb, kb):
            log(f"B, a changed copy of the order: {r[2]}")
        thief = new_letter("birojs@test-buvnieks.example", "info@test-flizes.example", "Pasūtījums", "9000 m²")
        sign(thief, pid, new_key()[0], "order", 9)          # someone who read the code and writes from A's address
        for r in ingest([thief.as_bytes(policy=email.policy.SMTP)], b, cb, kb):
            log(f"B, a letter from someone who saw the code: {r[2]}")
        for side, d in (("A", a), ("B", b)):
            ok, msg = verify(d)
            log(f"{side} journal: {'✓' if ok else '✘'} {msg}")
        log("\nEach side keeps its own copies under data/partner_mail/ — nothing went anywhere else.")
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------- command line

def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON partner letters (test feature, off by default)")
    ap.add_argument("--config", default=os.path.join(ROOT, "config.yaml"))
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--today", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("invite"); s.add_argument("--email", required=True); s.add_argument("--days", type=int, default=1, help="old option, not used: the code lives 24 hours")
    s = sub.add_parser("accept"); s.add_argument("code"); s.add_argument("--name", default=""); s.add_argument("--apply", action="store_true")
    s = sub.add_parser("read"); s.add_argument("--folder"); s.add_argument("--days", type=int, default=14); s.add_argument("--apply", action="store_true")
    s = sub.add_parser("confirm"); s.add_argument("pid"); s.add_argument("digits")
    s = sub.add_parser("send"); s.add_argument("pid"); s.add_argument("--kind", required=True, choices=KINDS)
    s.add_argument("--subject", required=True); s.add_argument("--body-file", required=True); s.add_argument("--attach", action="append", default=[])
    s.add_argument("--apply", action="store_true")
    s = sub.add_parser("set"); s.add_argument("pid"); s.add_argument("--accept", choices=("yes", "no"))
    s.add_argument("--kinds"); g = s.add_mutually_exclusive_group()
    g.add_argument("--pause", action="store_true"); g.add_argument("--resume", action="store_true"); g.add_argument("--off", action="store_true")
    sub.add_parser("list"); sub.add_parser("verify"); sub.add_parser("demo")
    a = ap.parse_args(argv)
    if a.cmd == "demo":
        try:
            return demo()
        except PartnerError as e:
            print(f"✘ {e}")
            return 1
    cfg = _cfg(a.config)
    pm = cfg.get("partner_mail") or {}
    if a.cmd not in ("list", "verify") and not pm.get("enabled"):
        print("Partner letters are a TEST feature and are off. Turn on: config.yaml → partner_mail: {enabled: true}. "
              "Try first without mail: python3 scripts/partner_mail.py demo")
        return 2
    keys = Keys(a.data, pm.get("key_store") or "system")
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()
    try:
        if a.cmd == "invite":
            pid, code, exp = invite(a.email, a.days, a.data, cfg, keys, today)
            f = invite_file(a.data, pid, code)
            until = load(a.data).get(pid, {}).get("expires_at") or exp
            print(f"{pid}: the code for {clean_addr(a.email)} (valid 24 hours, until {until}) is in the file\n  {f}\n"
                  "Open it, copy the code and give it to the partner any way (e-mail, Telegram, paper). It is not printed "
                  "here, so it does not stay in the terminal history or a log. The file is removed when the partner accepts.\n"
                  "When the acceptance has come, run `read --apply`: it answers the partner. Then you both see 6 digits, "
                  "compare them by phone and confirm.")
        elif a.cmd == "accept":
            pid, where = accept(a.code, a.name, a.data, cfg, keys, a.apply, today)
            print(f"{pid}: accepted. The acceptance letter: {where}.\nThe partner's FLOKTRON answers it. When the answer has "
                  "come, run `python3 scripts/partner_mail.py read`: it shows the 6 digits to compare by phone.")
        elif a.cmd == "read":
            if a.folder:
                raws = []
                for n in sorted(os.listdir(a.folder)):
                    if n.lower().endswith(".eml"):
                        with open(os.path.join(a.folder, n), "rb") as f:
                            raws.append(f.read())
            else:
                from mail.read import PRESETS, all_messages
                mc = cfg.get("mail") or {}
                folders = mc.get("imap_folders") or PRESETS.get(mc.get("provider", "smtp"), PRESETS["smtp"])["folders"]
                raws = list(all_messages(mc, folders, days=a.days))
            res = ingest(raws, a.data, cfg, keys, today, a.apply)
            for r in res:
                print(r[2])
            if not res:
                print("No partner letters.")
        elif a.cmd == "confirm":
            p = confirm(a.pid, a.digits, a.data)
            print(f"{a.pid}: confirmed — partner letters with {p['partner']} are on.")
        elif a.cmd == "send":
            with open(a.body_file, encoding="utf-8") as f:
                body = f.read()
            rel, sha, where = send(a.pid, a.kind, a.subject, body, a.attach, a.data, cfg, keys, a.apply)
            print(f"{a.pid}: {a.kind} signed and kept ({rel}, SHA-256 {sha[:16]}…) → {where}")
        elif a.cmd == "set":
            st = "pause" if a.pause else "resume" if a.resume else "off" if a.off else None
            p = set_partner(a.pid, a.data, None if a.accept is None else a.accept == "yes",
                            [k.strip() for k in a.kinds.split(",") if k.strip()] if a.kinds else None, st)
            print(f"{a.pid}: status {p['status']}, keep letters {'yes' if p['accept'] else 'no'}, kinds {', '.join(p['kinds'])}")
        elif a.cmd == "list":
            ps = load(a.data)
            if not ps:
                print("No partners yet.")
            for pid, p in sorted(ps.items()):
                print(f"{pid}  {p.get('status') if p.get('v') == 3 else 'link again':10}  {p.get('partner')}  {p.get('name') or ''}  "
                      f"keep: {'yes' if p.get('accept', True) else 'no'}  kinds: {','.join(p.get('kinds') or [])}")
        elif a.cmd == "verify":
            ok, msg = verify(a.data)
            print(("✓ " if ok else "✘ ") + msg)
            return 0 if ok else 1
    except PartnerError as e:
        print(f"✘ {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
