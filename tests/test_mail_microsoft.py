# -*- coding: utf-8 -*-
"""Outlook / Microsoft 365: the mailbox opens with the Microsoft sign-in (OAuth2 device code, XOAUTH2), never a password.
No network: Microsoft's answers are played by a fake `post`."""
import base64
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mail import microsoft as ms  # noqa: E402
from mail import read as mread  # noqa: E402
from mail.send import Sender  # noqa: E402

CID = "11111111-2222-3333-4444-555555555555"
CFG = {"provider": "outlook", "user": "Test@Example.com", "microsoft_client_id": CID}


def _idtok(email, tid=ms.CONSUMER_TID):
    body = base64.urlsafe_b64encode(json.dumps({"email": email, "tid": tid}).encode()).decode().rstrip("=")
    return "h." + body + ".s"


def _flow(answers):
    calls = []

    def post(url, data):
        calls.append((url, dict(data)))
        return answers.pop(0)
    return post, calls


@pytest.fixture(autouse=True)
def _clean():
    ms._CACHE.clear()
    yield
    ms._CACHE.clear()


def test_client_id_is_floktrons_unless_the_company_sets_its_own(monkeypatch):
    monkeypatch.delenv("FLOKTRON_MS_CLIENT_ID", raising=False)
    assert ms.client_id({"provider": "outlook"}) == ms.DEFAULT_CLIENT_ID and len(ms.DEFAULT_CLIENT_ID) == 36   # FLOKTRON's own
    assert ms.client_id(CFG) == CID                                # a company's own registration wins
    with pytest.raises(ms.MicrosoftError) as e:
        ms.client_id({"microsoft_client_id": "not-an-id"})
    assert "microsoft_client_id" in str(e.value)


def test_login_waits_then_stores_the_key_and_never_prints_it():
    post, calls = _flow([
        {"user_code": "ABCD-1234", "device_code": "dev", "verification_uri": "https://microsoft.com/devicelogin", "interval": 1, "expires_in": 60},
        {"error": "authorization_pending"},
        {"error": "slow_down"},
        {"access_token": "AT", "refresh_token": "RT-secret", "id_token": _idtok("test@example.com")}])
    said, kept, slept = [], {}, []
    r = ms.login(CFG, say=said.append, post=post, sleep=slept.append, store=kept.__setitem__)
    assert r == {"address": "test@example.com", "kind": "personal"}
    assert kept == {"test@example.com": "RT-secret"}
    assert "ABCD-1234" in " ".join(said) and "RT-secret" not in " ".join(said) and "AT" not in " ".join(said).split()
    assert slept == [1, 1, 6]                                  # slow_down → wait 5 s longer
    assert calls[0][0].endswith("/devicecode") and "IMAP.AccessAsUser.All" in calls[0][1]["scope"]
    assert "Mail.ReadWrite" not in calls[0][1]["scope"] and "Files" not in calls[0][1]["scope"]   # mail over IMAP/SMTP only


def test_login_refuses_another_mailbox_and_a_work_account_is_named():
    post, _ = _flow([{"user_code": "X", "device_code": "d", "verification_uri": "u", "interval": 1},
                     {"access_token": "AT", "refresh_token": "RT", "id_token": _idtok("other@example.com")}])
    kept = {}
    with pytest.raises(ms.MicrosoftError) as e:
        ms.login(CFG, say=lambda s: None, post=post, sleep=lambda s: None, store=kept.__setitem__)
    assert "other@example.com" in str(e.value) and not kept
    post, _ = _flow([{"user_code": "X", "device_code": "d", "verification_uri": "u", "interval": 1},
                     {"access_token": "AT", "refresh_token": "RT", "id_token": _idtok("test@example.com", "some-tenant")}])
    assert ms.login(CFG, say=lambda s: None, post=post, sleep=lambda s: None, store=kept.__setitem__)["kind"] == "work"


def test_login_errors_are_one_plain_sentence_without_trace_ids():
    post, _ = _flow([{"user_code": "X", "device_code": "d", "verification_uri": "u", "interval": 1},
                     {"error": "access_denied", "error_description": "The user declined. Trace ID: 1234 Correlation ID: 5678"}])
    with pytest.raises(ms.MicrosoftError) as e:
        ms.login(CFG, say=lambda s: None, post=post, sleep=lambda s: None, store=lambda a, b: None)
    assert "declined" in str(e.value) and "Trace" not in str(e.value) and "1234" not in str(e.value)
    post, _ = _flow([{"error": "unauthorized_client", "error_description": "bad app"}])
    with pytest.raises(ms.MicrosoftError):
        ms.login(CFG, say=lambda s: None, post=post)


def test_login_code_expires():
    post, _ = _flow([{"user_code": "X", "device_code": "d", "verification_uri": "u", "interval": 1, "expires_in": 2}] + [{"error": "authorization_pending"}] * 5)
    clock = iter(range(100))
    with pytest.raises(ms.MicrosoftError) as e:
        ms.login(CFG, say=lambda s: None, post=post, sleep=lambda s: None, store=lambda a, b: None, now=lambda: next(clock))
    assert "expired" in str(e.value)


def test_access_token_is_cached_and_the_new_key_is_kept():
    post, calls = _flow([{"access_token": "AT1", "refresh_token": "RT2", "expires_in": 3600}])
    kept = {}
    t = [1000.0]
    get = lambda: ms.access_token(CFG, post=post, load=lambda a: "RT1", store=kept.__setitem__, now=lambda: t[0])
    assert get() == "AT1" and kept == {"test@example.com": "RT2"}
    t[0] += 1800
    assert get() == "AT1" and len(calls) == 1                   # still good — Microsoft is not asked again
    assert calls[0][1]["grant_type"] == "refresh_token" and calls[0][1]["refresh_token"] == "RT1"


def test_access_token_says_what_to_do():
    with pytest.raises(ms.MicrosoftError) as e:
        ms.access_token(CFG, load=lambda a: "")
    assert "microsoft.py login" in str(e.value)
    post, _ = _flow([{"error": "invalid_grant", "error_description": "AADSTS70000: blocked. Trace ID: abc"}])
    with pytest.raises(ms.MicrosoftError) as e:
        ms.access_token(CFG, post=post, load=lambda a: "RT")
    assert "sign in again" in str(e.value) and "Trace" not in str(e.value) and "RT" not in str(e.value).split()


def test_xoauth2_string():
    assert ms.xoauth2("a@b.c", "TOK") == "user=a@b.c\x01auth=Bearer TOK\x01\x01"


def test_imap_and_smtp_use_the_token_not_a_password(monkeypatch):
    monkeypatch.delenv("FLOKTRON_MAIL_PASSWORD", raising=False)
    monkeypatch.setattr(ms, "access_token", lambda cfg, **k: "TOK")

    class FakeImap:
        def __init__(self, *a, **k): self.auth = None; self.logged = False
        def authenticate(self, mech, cb): self.auth = (mech, cb(b""))
        def login(self, *a): self.logged = True
    made = []
    monkeypatch.setattr(mread.imaplib, "IMAP4_SSL", lambda *a, **k: made.append(FakeImap()) or made[-1])
    M = mread._open(CFG, mread.PRESETS["outlook"], "outlook.office365.com", 993)
    assert M.auth == ("XOAUTH2", b"user=test@example.com\x01auth=Bearer TOK\x01\x01") and not M.logged

    class FakeSmtp:
        def __init__(self, *a, **k): self.cmds = []; self.logged = False
        def starttls(self, **k): pass
        def ehlo(self): pass
        def login(self, *a): self.logged = True
        def docmd(self, c, arg): self.cmds.append((c, arg)); return 235, b"ok"
        def quit(self): pass
    import mail.send as msend
    sm = []
    monkeypatch.setattr(msend.smtplib, "SMTP", lambda *a, **k: sm.append(FakeSmtp()) or sm[-1])
    with Sender(dict(CFG, smtp_host="smtp.office365.com")):          # no password anywhere — must not raise
        pass
    c, arg = sm[0].cmds[0]
    assert c == "AUTH" and arg.startswith("XOAUTH2 ") and not sm[0].logged
    assert base64.b64decode(arg.split()[1]) == b"user=test@example.com\x01auth=Bearer TOK\x01\x01"


def test_other_providers_still_use_the_password(monkeypatch):
    monkeypatch.setenv("FLOKTRON_MAIL_PASSWORD", "pw")

    class FakeImap:
        def __init__(self, *a, **k): self.logged = None
        def login(self, u, p): self.logged = (u, p)
        def authenticate(self, *a): raise AssertionError("no XOAUTH2 for Gmail")
    monkeypatch.setattr(mread.imaplib, "IMAP4_SSL", lambda *a, **k: FakeImap())
    M = mread._open({"provider": "gmail", "user": "u@gmail.com"}, mread.PRESETS["gmail"], "imap.gmail.com", 993)
    assert M.logged == ("u@gmail.com", "pw")
