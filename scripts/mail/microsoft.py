# -*- coding: utf-8 -*-
"""FLOKTRON · mail/microsoft.py — sign in to Outlook.com / Microsoft 365 the way Microsoft requires: OAuth2, no password.

Microsoft no longer accepts a password from outside programs (Outlook.com since 16.09.2024). The mailbox is opened with
a short-lived access token instead (IMAP and SMTP, mechanism XOAUTH2).

How it works
    1. `python scripts/mail/microsoft.py login` — FLOKTRON shows a one-time code and Microsoft's own sign-in page.
       You type the code there, sign in with your mailbox and allow reading and sending mail. FLOKTRON never sees
       the password.
    2. Microsoft gives a renewal key (refresh token). It is kept in the system store (macOS Keychain, Windows
       Credential Manager, Linux Secret Service — scripts/secret_store.py), never in a file, never in the journal.
    3. Each run asks Microsoft for a fresh access token (about one hour) and opens the mailbox with it.

Config (config.yaml → mail)
    provider: outlook
    user: you@outlook.com
    # optional — your own app registration instead of FLOKTRON's (or env FLOKTRON_MS_CLIENT_ID):
    # microsoft_client_id: "<Application (client) ID>"

Commands
    login     sign in (device code)                 check     open INBOX read-only and say how many letters
    logout    remove the renewal key from the system store
Permissions asked: IMAP.AccessAsUser.All, SMTP.Send, offline_access — mail only; no contacts, no files, no calendar.
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

AUTH = "https://login.microsoftonline.com/common/oauth2/v2.0"
SCOPE = ("openid email offline_access https://outlook.office.com/IMAP.AccessAsUser.All "
         "https://outlook.office.com/SMTP.Send")
CONSUMER_TID = "9188040d-6c67-4c5b-b112-36a304b66dad"      # personal Microsoft accounts (outlook.com, hotmail.com)
IMAP_HOST = "outlook.office365.com"
SMTP_HOSTS = {"personal": "smtp-mail.outlook.com", "work": "smtp.office365.com"}
KEYCHAIN = "floktron-microsoft"
DEFAULT_CLIENT_ID = "4e6448d3-9a20-462e-93db-a7d78e2f1ed5"   # the FLOKTRON app registered by SIA KOAGU ELEMENT; a public client ID, not a secret
_CACHE = {}                                                 # address → (access token, good until)


class MicrosoftError(Exception):
    """Sign-in to Microsoft failed; the text is one plain sentence for the person. Never contains a token."""


def client_id(mail_cfg=None):
    cid = str((mail_cfg or {}).get("microsoft_client_id") or os.environ.get("FLOKTRON_MS_CLIENT_ID") or DEFAULT_CLIENT_ID).strip()
    if len(cid) != 36 or cid.count("-") != 4:
        raise MicrosoftError("No Microsoft application ID: set mail.microsoft_client_id (36 characters, "
                             "«Application (client) ID» of the app registration) — docs/OUTLOOK.md.")
    return cid


def _post(url, data):
    """One HTTPS form POST to Microsoft; certificates are checked. Returns the JSON answer (also for an error answer)."""
    if not url.startswith(AUTH + "/"):
        raise MicrosoftError("The sign-in address is not Microsoft's.")
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # nosec B310 - fixed https:// address, checked above
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b"{}")
        except ValueError:
            return {"error": f"http_{e.code}"}
    except (urllib.error.URLError, OSError) as e:
        raise MicrosoftError(f"No connection to Microsoft: {str(getattr(e, 'reason', e))[:120]}") from e


def _store():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)
    import secret_store                                      # FLOKTRON's one place for secrets: Keychain / keyring / Secret Service
    return secret_store


def _service(addr):
    return KEYCHAIN + ":" + addr


def _kc_get(addr):
    return _store().get(_service(addr), account=addr, env="FLOKTRON_MS_REFRESH_TOKEN")


def _kc_put(addr, secret):
    """Store the renewal key in the system store (never a file). secret_store passes it through standard input."""
    err = _store().put(_service(addr), secret, account=addr)
    if err:
        raise MicrosoftError("The Microsoft key could not be saved in the system store: " + err)


def _kc_del(addr):
    return _store().forget(_service(addr), account=addr)


def _claims(id_token):
    try:
        p = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))
    except Exception:
        return {}


def short(desc):
    """Microsoft's error text cut to its first sentence: no trace ids, no correlation ids in what the person reads."""
    return str(desc or "").split("Trace ID")[0].split("\r")[0].split("\n")[0].strip()[:200]


def login(mail_cfg=None, say=print, post=None, sleep=time.sleep, store=None, now=time.time, opener=None):
    """Device-code sign-in. Returns {"address", "kind"}; the renewal key is stored, never returned or printed."""
    post = post or _post
    store = store or _kc_put
    cid = client_id(mail_cfg)
    d = post(AUTH + "/devicecode", {"client_id": cid, "scope": SCOPE})
    if "user_code" not in d:
        raise MicrosoftError("Microsoft did not give a sign-in code: " + short(d.get("error_description") or d.get("error")))
    say(f"1. Open  {d['verification_uri']}")
    say(f"2. Type the code  {d['user_code']}")
    say("3. Sign in with the mailbox and allow FLOKTRON to read and send mail. Keep this window open.")
    if opener:
        try:
            opener(d["verification_uri"])                     # Microsoft's own page, in the person's browser
        except Exception:
            pass
    end = now() + int(d.get("expires_in", 900))
    wait = int(d.get("interval", 5))
    while now() < end:
        sleep(wait)
        t = post(AUTH + "/token", {"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                   "client_id": cid, "device_code": d["device_code"]})
        err = t.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            wait += 5
            continue
        if err:
            raise MicrosoftError("Sign-in was not completed: " + short(t.get("error_description") or err))
        c = _claims(t.get("id_token", ""))
        addr = str(c.get("email") or c.get("preferred_username") or "").strip().lower()
        if not addr or not t.get("refresh_token"):
            raise MicrosoftError("Sign-in passed, but Microsoft did not return the mailbox address or the renewal key.")
        want = str((mail_cfg or {}).get("user") or "").strip().lower()
        if want and want != addr:
            raise MicrosoftError(f"You signed in as {addr}, but mail.user is {want}. Sign in with the mailbox from the config.")
        store(addr, t["refresh_token"])
        return {"address": addr, "kind": "personal" if c.get("tid") == CONSUMER_TID else "work"}
    raise MicrosoftError("The code expired (15 minutes). Run the sign-in again.")


def access_token(mail_cfg, post=None, load=None, store=None, now=time.time):
    """A fresh access token for mail.user. Asks Microsoft at most once in ~50 minutes per run; keeps the newest renewal key."""
    addr = str((mail_cfg or {}).get("user") or "").strip().lower()
    if not addr:
        raise MicrosoftError("mail.user is empty — put the Outlook address there.")
    tok, until = _CACHE.get(addr, ("", 0))
    if tok and now() < until:
        return tok
    rt = (load or _kc_get)(addr)
    if not rt:
        raise MicrosoftError("Not signed in to Microsoft yet: run  python scripts/mail/microsoft.py login")
    t = (post or _post)(AUTH + "/token", {"grant_type": "refresh_token", "client_id": client_id(mail_cfg),
                                          "refresh_token": rt, "scope": SCOPE})
    if "access_token" not in t:
        raise MicrosoftError("Microsoft did not accept the stored key (" + short(t.get("error_description") or t.get("error"))
                             + ") — sign in again:  python scripts/mail/microsoft.py login")
    if t.get("refresh_token") and t["refresh_token"] != rt:
        try:
            (store or _kc_put)(addr, t["refresh_token"])
        except Exception:
            pass                                             # the old key keeps working until Microsoft retires it
    _CACHE[addr] = (t["access_token"], now() + max(60, int(t.get("expires_in", 3600)) - 600))
    return t["access_token"]


def xoauth2(addr, token):
    """The SASL XOAUTH2 string (RFC 7628 form used by Microsoft and Google)."""
    return f"user={addr}\x01auth=Bearer {token}\x01\x01"


def imap_auth(M, mail_cfg, token=None):
    """Authenticate an open imaplib connection."""
    addr = str(mail_cfg.get("user") or "").strip().lower()
    tok = token or access_token(mail_cfg)
    M.authenticate("XOAUTH2", lambda _: xoauth2(addr, tok).encode())


def smtp_auth(s, mail_cfg, token=None):
    """Authenticate an smtplib connection after STARTTLS."""
    addr = str(mail_cfg.get("user") or "").strip().lower()
    tok = token or access_token(mail_cfg)
    s.ehlo()
    code, resp = s.docmd("AUTH", "XOAUTH2 " + base64.b64encode(xoauth2(addr, tok).encode()).decode())
    if code != 235:
        raise MicrosoftError(f"Outlook refused the sign-in for sending ({code}).")


def _cfg():
    """The mail section of config/config.yaml (or the file named in FLOKTRON_CONFIG)."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.environ.get("FLOKTRON_CONFIG") or os.path.join(root, "config", "config.yaml")
    if not os.path.exists(path):
        raise MicrosoftError(f"Config not found: {path}")
    import yaml
    with open(path, encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("mail") or {}


def main(argv=None):
    a = (argv or sys.argv[1:] or ["help"])[0]
    try:
        if a == "login":
            import webbrowser
            r = login(_cfg(), say=lambda line: print(line, flush=True), opener=webbrowser.open)   # shown at once, also through a pipe
            print(f"✓ Signed in: {r['address']} ({r['kind']} account). The key is in the system store, not in a file.")
        elif a == "check":
            import imaplib
            import ssl
            cfg = _cfg()
            M = imaplib.IMAP4_SSL(IMAP_HOST, 993, ssl_context=ssl.create_default_context())
            imap_auth(M, cfg)
            typ, data = M.select("INBOX", readonly=True)
            print(f"✓ Outlook opened read-only: {cfg.get('user')}, letters in INBOX: {int(data[0]) if typ == 'OK' else 0}")
            M.logout()
        elif a == "logout":
            cfg = _cfg()
            _kc_del(str(cfg.get("user") or "").strip().lower())
            print("✓ The key is removed from the system store. To take the permission back on Microsoft's side as well: "
                  "account.microsoft.com → Privacy → Apps and services.")
        else:
            print(__doc__)
    except MicrosoftError as e:
        print("✗", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
