# -*- coding: utf-8 -*-
"""One damaged letter must not stop the reading of the others (scripts/mail/letter.py). Fictional letters, no network."""
import email.policy
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import collect_replies  # noqa: E402
import connections  # noqa: E402
import followups  # noqa: E402
import gateways  # noqa: E402
import mail_watch  # noqa: E402
import meeting_links  # noqa: E402
import partner_mail  # noqa: E402
from mail import letter  # noqa: E402

GOOD = (b"From: Anna TEST <anna@buyer.example>\r\nTo: office@firm.example\r\nSubject: Order TEST\r\n"
        b"Message-ID: <good@buyer.example>\r\nDate: Tue, 22 Dec 2026 10:00:00 +0200\r\n\r\nPlease send 20 bags.\r\n")


def deep(n=3000, subject="Deep TEST"):
    b = "".join(f"Content-Type: multipart/mixed; boundary=b{i}\r\n\r\n--b{i}\r\n" for i in range(n))
    return (f"From: Bad TEST <bad@stranger.example>\r\nTo: office@firm.example\r\nSubject: {subject}\r\n"
            f"Message-ID: <deep@stranger.example>\r\nDate: Tue, 22 Dec 2026 09:00:00 +0200\r\nMIME-Version: 1.0\r\n{b}"
            "Content-Type: text/plain\r\n\r\nhi\r\n").encode()


@pytest.mark.parametrize("n", [60, 400, 1500, 6000])
@pytest.mark.parametrize("policy", [email.policy.compat32, email.policy.default])
def test_a_deep_letter_keeps_its_header(n, policy):
    m = letter.parse(deep(n), policy)
    assert letter.is_bare(m) and str(m["Subject"]) == "Deep TEST" and [p.get_content_type() for p in m.walk()] == ["text/plain"]
    assert m.get_payload(decode=True).decode() == letter.NOTE


def test_an_ordinary_letter_is_not_touched():
    raw = deep(8)
    assert not letter.is_bare(letter.parse(raw)) and letter.parse(raw).as_bytes() == email.message_from_bytes(raw).as_bytes()


def test_every_reader_goes_on(tmp_path, capsys):
    for i, raw in enumerate((deep(), GOOD)):
        (tmp_path / f"{i}.eml").write_bytes(raw)
    got = list(followups.mail_from_folder(str(tmp_path)))
    assert [x["frm"] for x in got] == ["bad@stranger.example", "anna@buyer.example"] and "20 bags" in got[1]["body"]
    assert meeting_links.parse_mail(deep())["addr"] == "bad@stranger.example"
    items = meeting_links.scan_mail([dict(mid="", raw=deep()), dict(mid="", raw=GOOD)], {}, None)
    assert isinstance(items, list)
    assert gateways.mail_from_folder(str(tmp_path), None, None) == []
    cfg = {"mail": {"from": "office@firm.example"}}
    data = tmp_path / "data"
    data.mkdir()
    assert partner_mail.ingest([deep(), GOOD], str(data), cfg, partner_mail.Keys(str(data), "file")) == []


def test_mail_watch_shows_the_damaged_letter_and_reads_the_next(tmp_path):
    ctx = mail_watch.context({"mail": {"from": "office@firm.example"}}, __import__("datetime").datetime(2026, 12, 22, 12).astimezone())
    bad, good = mail_watch.analyse(deep(), ctx), mail_watch.analyse(GOOD, ctx)
    assert bad["addr"] == "bad@stranger.example" and "could not be read whole" in bad["odd"] and "FLOKTRON" in bad["snippet"]
    assert good["odd"] == [] and "20 bags" in good["snippet"]


def test_a_damaged_reply_is_a_question_never_an_acceptance():
    r = collect_replies.parse(deep(subject="Re: FLOKTRON#20261222-L1"), set())
    assert r["code"] == "Q" and "Open it in the mailbox" in r["answer"]
    odd = GOOD.replace(b"Subject: Order TEST", b"Subject: Re: FLOKTRON#20261222-L1\r\nContent-Type: text/plain; charset=x-nobody")
    assert collect_replies.parse(odd, set())["answer"].startswith("Please send")


def test_each_names_the_letter_it_skipped():
    said = []

    def read(raw):
        if b"Deep" in raw:
            raise IndexError("x")
        return len(raw)
    assert list(letter.each([deep(3), GOOD], read, "here", said.append)) == [len(GOOD)]
    assert len(said) == 1 and "bad@stranger.example" in said[0] and "IndexError" in said[0]


def test_a_nested_answer_file_is_refused(tmp_path):
    f = tmp_path / "a.json"
    f.write_text("[" * 300000, encoding="utf-8")
    with pytest.raises(ValueError, match="nested"):
        connections._read_answer(str(f))


def test_the_whole_mail_watch_run_goes_on(tmp_path, capsys):
    import openpyxl
    box = tmp_path / "mail"
    box.mkdir()
    (box / "1.eml").write_bytes(deep())
    (box / "2.eml").write_bytes(GOOD)
    base, cfg = tmp_path / "base.xlsx", tmp_path / "c.yaml"
    openpyxl.Workbook().save(base)
    cfg.write_text("company: {name: TEST, timezone: Europe/Riga}\nmail: {from: office@firm.example}\nmail_watch: {enabled: true}\n", encoding="utf-8")
    assert mail_watch.main(["--config", str(cfg), "--base", str(base), "--mail-folder", str(tmp_path / "mail"), "--test", "--no-notify",
                            "--outbox", str(tmp_path / "out"), "--now", "2026-12-22 12:00"]) == 0
    rows = {r[5]: r for r in openpyxl.load_workbook(base)["Mail"].iter_rows(min_row=2, values_only=True)}
    assert {"Deep TEST", "Order TEST"} <= set(rows) and "could not be read whole" in str(rows["Deep TEST"][-1])
