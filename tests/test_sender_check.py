# -*- coding: utf-8 -*-
"""1.1.34 (scripts/mail/sender_check.py): a reply counts only when our own mail server confirmed who sent it.
Fictional addresses; the header lines have the form Gmail, Microsoft 365 and Proton write."""
import datetime
import email
import os
import sys

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "scripts"), os.path.join(ROOT, "tests")]
from mail.sender_check import verdict  # noqa: E402
from test_floktron import run  # noqa: E402

A = "anna@firm.example"
GMAIL = ("mx.google.com; dkim=pass header.i=@firm.example header.s=s1 header.b=AbC; spf=pass (google.com: domain of anna@firm.example "
         "designates 192.0.2.1 as permitted sender) smtp.mailfrom=anna@firm.example; dmarc=pass (p=NONE sp=NONE) header.from=firm.example")
MS = ("spf=pass (sender IP is 192.0.2.1) smtp.mailfrom=firm.example; dkim=pass (signature was verified) header.d=firm.example;"
      "dmarc=pass action=none header.from=firm.example;compauth=pass reason=100")
PROTON = ["mail.protonmail.ch; dmarc=pass (p=quarantine dis=none) header.from=firm.example",
          "mail.protonmail.ch; spf=pass smtp.mailfrom=firm.example", "mail.protonmail.ch; dkim=pass (2048-bit key) header.d=firm.example"]


def msg(*auth, extra=""):
    return email.message_from_string("".join(f"Authentication-Results: {a}\n" for a in auth) + extra + f"From: Anna <{A}>\nSubject: x\n\nx\n")


@pytest.mark.parametrize("auth", [
    [GMAIL], [MS], PROTON, PROTON[::-1],
    ["mx.host.example; dkim=pass header.d=firm.example; spf=none"],                              # no DMARC record, own signature
    ["mx.host.example; dkim=none; spf=pass smtp.mailfrom=anna@mail.firm.example; dmarc=none header.from=firm.example"],
])
def test_confirmed(auth):
    assert verdict(msg(*auth), A) == "pass"


@pytest.mark.parametrize("auth", [
    [],                                                                                          # a server that checks nothing
    ["mx.host.example; dkim=none; spf=none; dmarc=none header.from=firm.example"],
    ["mx.host.example; dkim=pass header.d=evil.example; spf=pass smtp.mailfrom=x@evil.example; dmarc=none"],   # a pass of another domain
    ["mx.host.example; dmarc=pass header.from=evil.example"],
    ["mx.host.example; dmarc=pass"],                                                             # names no domain
    ["mx.host.example; dkim=none; spf=none", GMAIL],                                             # a line that came with the letter
    ["mx.google.com; dkim=none; spf=none smtp.mailfrom=x@evil.example", GMAIL],                  # … in the name of our server
    ["mx.host.example; none", GMAIL],
    ['mx.host.example; spf=pass smtp.mailfrom="a smtp.mailfrom=firm.example"@evil.example; dkim=none'],
    ["mx.host.example; spf=pass (smtp.mailfrom=firm.example) smtp.mailfrom=evil.example; dkim=none"],
    ["mx.host.example; spf=pass smtp.mailfrom=firm.example smtp.mailfrom=evil.example; dkim=none"],
    ["mx.host.example; dkim=pass header.d=notfirm.example; spf=none"], ["mx.host.example; dkim=pass header.d=example; spf=none"],
])
def test_not_confirmed(auth):
    assert verdict(msg(*auth), A) == "none"


def test_forged_empty_and_inside_microsoft():
    assert verdict(msg("mx.host.example; dkim=pass header.d=firm.example; spf=softfail; dmarc=none"), A) == "fail"
    assert verdict(msg(GMAIL), "") == "none"
    inside = msg("dkim=none (message not signed) header.d=none;dmarc=none action=none header.from=firm.example;",
                 extra="X-MS-Exchange-Organization-AuthAs: Internal\n")
    assert verdict(inside, A, "outlook") == "pass" and verdict(inside, A, "smtp") == "none"
    assert verdict(msg(extra="X-MS-Exchange-Organization-AuthAs: Anonymous\n"), A, "outlook") == "none"


@pytest.mark.parametrize("auth,switch,done", [(GMAIL, "", True), ("", "", False), ("", ", unchecked_sender: accept", True),
                                              ("mx.host.example; dmarc=fail header.from=firm.example", ", unchecked_sender: accept", False)])
def test_the_collector(tmp_path, auth, switch, done):
    today = datetime.date.today()
    cfg, out, box = tmp_path / "config.yaml", tmp_path / "base.xlsx", tmp_path / "box"
    cfg.write_text('company: {name: "Test SIA"}\nmail: {provider: smtp, user: me@t.example, reply_to: me@t.example'
                   f'{switch}}}\n', encoding="utf-8")
    S = os.path.join(ROOT, "scripts")
    run(os.path.join(S, "base_create.py"), "--config", str(cfg), "--out", str(out))
    wb = openpyxl.load_workbook(out)
    wb["Rays"].cell(2, 4, A)
    lid = f"{today:%Y%m%d}-L1"
    wb["Tasks"].append(["T002", today.isoformat(), "L1", "Call", "test", today.isoformat(), "Sent", "", "", lid, ""])
    wb.save(out)
    box.mkdir()
    (box / "1.eml").write_text((f"Authentication-Results: {auth}\n" if auth else "") + f"From: {A}\nSubject: Re: FLOKTRON#{lid}\n"
                               f"Message-ID: <TEST-1@firm.example>\nDate: {today:%d %b %Y} 09:00:00 +0200\n\nT002 + done\n", encoding="utf-8")
    outp = run(os.path.join(S, "collect_replies.py"), "--config", str(cfg), "--base", str(out), "--from-dir", str(box),
               "--no-escalation", "--no-route")
    wb = openpyxl.load_workbook(out)
    t = next(r for r in wb["Tasks"].iter_rows(min_row=2, values_only=True) if r[0] == "T002")
    assert t[6] == ("Done" if done else "Sent")
    if not done and not auth:
        assert "did not confirm the sender" in outp and "escalations: 1" in outp           # the manager hears about it
        assert any("not counted" in str(r[3]) for r in wb["Receipts"].iter_rows(min_row=2, values_only=True))
