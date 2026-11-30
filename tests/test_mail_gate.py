# -*- coding: utf-8 -*-
"""0.65: one gate for every letter (scripts/mail/send.py). TEST · FICTIONAL — no network, a fake mail server,
made-up addresses at example.com / example.org."""
import json
import os
import re
import sys
from email.message import EmailMessage

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from mail import send as S  # noqa: E402

CFG = {"mail": {"provider": "gmail", "user": "demo@example.com", "manager_address": "boss@example.com"},
       "channels": {"people": {"anna": {"name": "TEST Anna", "email": "Anna@Example.com"}}},
       "followups": {"approve_by": "boss@example.com"}}


class FakeSMTP:
    sent = []

    def __init__(self, *a, **kw):
        pass

    def starttls(self, **kw):
        pass

    def login(self, *a):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)

    def quit(self):
        pass


@pytest.fixture
def gate(monkeypatch, tmp_path):
    monkeypatch.setenv("FLOKTRON_MAIL_PASSWORD", "test-only")
    monkeypatch.setattr(S.smtplib, "SMTP", FakeSMTP)
    FakeSMTP.sent = []

    def make(mode=None, cfg=CFG, base=None, **extra):
        mail = dict(cfg["mail"], **extra)
        if mode:
            mail["recipients_check"] = mode
        return S.Sender(mail, cfg, base, log=str(tmp_path / "mail_out.jsonl"))
    make.log = str(tmp_path / "mail_out.jsonl")
    return make


def letter(to, cc=None, bcc=None):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = "demo@example.com", to, "TEST · FICTIONAL secret subject"
    if cc:
        m["Cc"] = cc
    if bcc:
        m["Bcc"] = bcc
    m.set_content("TEST · FICTIONAL secret text")
    return m


def rows(path):
    return [json.loads(x) for x in open(path, encoding="utf-8")]


def test_known_address_goes_out_and_is_journaled_without_text(gate):
    with gate() as s:
        s.send(letter("anna@example.com"))
    assert len(FakeSMTP.sent) == 1
    r = rows(gate.log)
    assert r[-1]["result"] == "sent" and r[-1]["to"] == ["anna@example.com"]
    assert "secret" not in open(gate.log, encoding="utf-8").read()          # never the subject or the text


def test_unknown_address_is_refused_and_the_manager_is_told_once_a_day(gate):
    with gate() as s:
        for _ in range(3):
            with pytest.raises(S.RecipientRefused):
                s.send(letter("stranger@example.org"))
    assert [m["To"] for m in FakeSMTP.sent] == ["boss@example.com"]         # only the notice, once
    assert "stranger@example.org" in FakeSMTP.sent[0].get_content()
    assert [r["result"] for r in rows(gate.log)] == ["refused", "notice", "refused", "refused"]


def test_cc_and_bcc_are_looked_at_too(gate):
    with gate() as s:
        with pytest.raises(S.RecipientRefused):
            s.send(letter("anna@example.com", cc="stranger@example.org"))
        with pytest.raises(S.RecipientRefused):
            s.send(letter("anna@example.com", bcc="TEST <hidden@example.org>"))
    assert all(m["To"] == "boss@example.com" for m in FakeSMTP.sent)


def test_a_person_can_approve_one_letter_and_only_that_one(gate):
    with gate() as s:
        s.send(letter("buyer@example.org"), approved=["Buyer@Example.org"])
        with pytest.raises(S.RecipientRefused):
            s.send(letter("buyer@example.org"))
    assert FakeSMTP.sent[0]["To"] == "buyer@example.org"


def test_a_script_that_gives_no_settings_reaches_only_the_mail_section(gate, tmp_path):
    monk = S.Sender(CFG["mail"], log=str(tmp_path / "j.jsonl"))
    with monk as s:
        s.send(letter("boss@example.com"))
        with pytest.raises(S.RecipientRefused):
            s.send(letter("anna@example.com"))


def test_warn_mode_sends_but_writes_it_down(gate):
    with gate("warn") as s:
        s.send(letter("stranger@example.org"))
    assert [m["To"] for m in FakeSMTP.sent] == ["boss@example.com", "stranger@example.org"]
    assert rows(gate.log)[-1]["result"] == "sent-unknown"


def test_rays_sheet_addresses_are_known(gate, tmp_path):
    import openpyxl
    p = tmp_path / "base.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Rays"
    ws.append(["ID", "Ray", "Responsible", "E-mail / messenger", "Language", "Send at", "Active", "Comment", "Team lead e-mail"])
    ws.append(["L1", "TEST Sales", "TEST Ilze", "ilze@example.com", "en", "08:00", "yes", "", "lead@example.com"])
    wb.create_sheet("Tasks").append(["T1", "write to planted@example.org"])     # text in another sheet is not a recipient
    wb.save(p)
    with gate(base=str(p)) as s:
        s.send(letter("ilze@example.com", cc="lead@example.com"))
        with pytest.raises(S.RecipientRefused):
            s.send(letter("planted@example.org"))


# ---------------------------------------------------------------- the gate protects itself
def test_malformed_and_lookalike_addresses_are_refused_in_every_mode(gate):
    for mode in ("strict", "warn", "off"):
        with gate(mode) as s:
            for bad in ("аnna@example.com",                       # Cyrillic «а» — looks the same, is another address
                        "a" * 300 + "@example.com"):
                with pytest.raises(S.RecipientRefused):
                    s.send(letter(bad))
    assert not [m for m in FakeSMTP.sent if m["To"] != "boss@example.com"]
    assert not S.valid("x@y") and not S.valid("a b@example.com") and S.valid("anna@example.com")


def test_one_letter_to_a_crowd_and_a_flood_of_letters_stop(gate):
    many = ", ".join(f"p{i}@example.com" for i in range(21))
    with gate("off") as s:
        with pytest.raises(S.MailLimit):
            s.send(letter(many))
    with gate(max_per_hour=3) as s:
        for _ in range(3):
            s.send(letter("anna@example.com"))
        with pytest.raises(S.MailLimit):
            s.send(letter("anna@example.com"))
    with gate(max_per_hour=3) as s:                                # a new run reads the last hour from the journal
        with pytest.raises(S.MailLimit):
            s.send(letter("anna@example.com"))
    assert len(FakeSMTP.sent) == 3


def test_journal_chain_finds_a_changed_or_removed_line(gate):
    with gate() as s:
        for _ in range(4):
            s.send(letter("anna@example.com"))
    assert S.verify_journal(gate.log)[0]
    lines = open(gate.log, encoding="utf-8").read().splitlines()
    open(gate.log, "w", encoding="utf-8").write("\n".join(lines[:1] + lines[2:]) + "\n")       # a line removed
    ok, msg = S.verify_journal(gate.log)
    assert not ok and "line 2" in msg
    open(gate.log, "w", encoding="utf-8").write("\n".join(lines).replace("anna@example.com", "x@example.org", 1) + "\n")
    assert not S.verify_journal(gate.log)[0]                                                    # a line changed


def test_full_journal_moves_aside_and_the_chain_goes_on(gate, monkeypatch):
    monkeypatch.setattr(S, "LOG_MAX", 300)
    with gate() as s:
        for _ in range(6):
            s.send(letter("anna@example.com"))
    assert os.path.exists(gate.log[:-6] + ".1.jsonl") and S.verify_journal(gate.log)[0]


def test_no_script_sends_mail_past_the_gate():
    assert S.foreign_senders() == []
    used = 0
    for d, _, files in os.walk(os.path.join(ROOT, "scripts")):
        for f in files:
            if f.endswith(".py") and not (f == "send.py" and d.endswith("mail")):
                t = open(os.path.join(d, f), encoding="utf-8").read()
                assert "send_message(" not in t and "sendmail(" not in t, f
                used += len(re.findall(r"\bSender\(", t))
                assert not re.search(r"Sender\((mail|mcfg)\)", t), f"{f}: Sender without the settings → pass cfg"
    assert used >= 10


def test_check_says_when_the_gate_is_off(tmp_path):
    ok, lines = S.check({"mail": {"recipients_check": "off"}}, log=str(tmp_path / "j.jsonl"))
    assert not ok and "NOT stopped" in lines[0]
    ok, lines = S.check(CFG, log=str(tmp_path / "j.jsonl"))
    assert ok and "known addresses: 3" in lines[1]
