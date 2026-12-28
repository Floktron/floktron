# -*- coding: utf-8 -*-
"""One odd letter from outside never stops the others: odd task numbers in a subject, characters a cell cannot hold, XML in another
character set (scripts/collect_replies.py, scripts/safe_xlsx.py, scripts/safe_xml.py). TEST · FICTIONAL, no network."""
import datetime
import os
import subprocess
import sys

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")
sys.path.insert(0, S)
import collect_replies as CR  # noqa: E402
import einvoice  # noqa: E402
import gateways  # noqa: E402
import mail_watch  # noqa: E402
import news_slice  # noqa: E402
import safe_xlsx  # noqa: E402
import safe_xml  # noqa: E402

A = "worker@firm.example"
TODAY = datetime.date.today()
LID = f"{TODAY:%Y%m%d}-L1"
OK = "Authentication-Results: mx.host.example; dmarc=pass header.from=firm.example\n"


def letter(subject, mid, sender=A, body="done"):
    return (f"{OK if sender == A else ''}From: {sender}\nSubject: {subject}\nMessage-ID: {mid}\n"
            f"Date: {TODAY:%d %b %Y} 09:00:00 +0200\n\n{body}\n").encode("utf-8")


ODD = [letter(f"FLOKTRON#{LID} T:{t} +", f"<odd-{i}@evil.example>", who) for i, (t, who) in enumerate(
           (t, who) for t in ("a/b", "../../../zz", "x" * 300, "c:\\zz", "\x01") for who in ("stranger@evil.example", A))]
ODD += [letter(f"FLOKTRON#{LID} T:T9 +", "<bad\x01\x0bid@evil.example>", "stranger@evil.example"),
        letter(f"FLOKTRON#{LID} T:T9 +", '=HYPERLINK("http://x.example")', "stranger@evil.example"),
        letter(f"FLOKTRON#{LID}", "<ctl@firm.example>", body="T999 + a\x02b"),
        letter(f"FLOKTRON#{LID} T:T9 +", "<raw@evil.example>", "stranger@evil.example").replace(b"<raw@", b"<raw\xff\xfe@"),
        b"\xff\xfe\x00 not a letter", b""]


def run(*args, data):
    env = dict(os.environ, PYTHONUTF8="1")
    p = subprocess.run([sys.executable, "-B", *args], capture_output=True, text=True, encoding="utf-8", env=env, cwd=data)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


def test_odd_letters_do_not_stop_the_good_one(tmp_path):
    cfg, out, box = tmp_path / "config.yaml", tmp_path / "base.xlsx", tmp_path / "box"
    cfg.write_text('company: {name: "Test SIA"}\nmail: {provider: smtp, user: me@t.example, reply_to: me@t.example}\n', encoding="utf-8")
    run(os.path.join(S, "base_create.py"), "--config", str(cfg), "--out", str(out), data=tmp_path)
    wb = openpyxl.load_workbook(out)
    wb["Rays"].cell(2, 4, A)
    wb["Tasks"].append(["T002", TODAY.isoformat(), "L1", "Call", "test", TODAY.isoformat(), "Sent", "", "", LID, ""])
    wb.save(out)
    box.mkdir()
    for i, raw in enumerate(ODD):
        (box / f"{i:02}.eml").write_bytes(raw)
    (box / "99.eml").write_bytes(letter(f"FLOKTRON#{LID} T:T002 +", "<good@firm.example>"))
    args = (os.path.join(S, "collect_replies.py"), "--config", str(cfg), "--base", str(out), "--from-dir", str(box), "--no-escalation", "--no-route")
    before = {os.path.join(d, f) for d, _, fs in os.walk(ROOT) for f in fs if f.endswith(".eml")}
    first = run(*args, data=tmp_path)
    try:
        assert "could not be handled" not in first
        t = next(r for r in openpyxl.load_workbook(out)["Tasks"].iter_rows(min_row=2, values_only=True) if r[0] == "T002")
        assert t[6] == "Done"
        assert "new replies: 0" in run(*args, data=tmp_path)               # the odd ones are known too: not taken again and again
        new = {os.path.join(d, f) for d, _, fs in os.walk(ROOT) for f in fs if f.endswith(".eml")} - before
        home = os.path.join(ROOT, "data", "replies")
        assert all(os.path.dirname(os.path.dirname(p)) == home and len(os.path.basename(p)) < 120 for p in new)
    finally:
        for p in {os.path.join(d, f) for d, _, fs in os.walk(ROOT) for f in fs if f.endswith(".eml")} - before:
            os.remove(p)




def test_any_character_can_be_written_and_the_base_opens_again(tmp_path):
    wb = openpyxl.Workbook()
    bad = "a" + "".join(map(chr, range(32))) + "\ud800\udfff\ufffe\uffff" + "b ✅"
    wb.active.append([bad, safe_xlsx.ident(bad), safe_xlsx.ident('=X("1")'), safe_xlsx.ident(None)])
    wb.save(tmp_path / "x.xlsx")
    r = [c.value for c in openpyxl.load_workbook(tmp_path / "x.xlsx").active[1]]
    assert r[0].startswith("a") and r[0].endswith("b ✅") and r[2] == safe_xlsx.ident('=X("1")') == "'=X(\"1\")"


@pytest.mark.parametrize("mod", [mail_watch, gateways])
def test_the_mail_checks_take_a_clean_id(mod):
    assert mod.safe_xlsx.ident(" <a\x01b@x.example> ") == "<ab@x.example>"
    assert 'mid=safe_xlsx.ident(msg.get("Message-ID"))' in open(mod.__file__, encoding="utf-8").read()


BOMB = '<?xml version="1.0"{e}?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title><link>https://x.example/</link></item></channel></rss>'


@pytest.mark.parametrize("raw", [BOMB.format(e="").encode(), BOMB.format(e="").encode("utf-16"), BOMB.format(e="").encode("utf-16-le"),
                                 BOMB.format(e=' encoding="utf-16"').encode("utf-16-be"), b'<?xml version="1.0" encoding="cp037"?>' + BOMB.split("?>", 1)[1].encode("cp037"),
                                 b'<?xml version="1.0" encoding="utf-7"?>+ADwAIQ-DOCTYPE r><r/>', b'<?xml version="1.0" encoding="nobody-knows"?><r/>'])
def test_xml_with_its_own_entities_is_refused_in_any_character_set(tmp_path, raw):
    with pytest.raises(ValueError):
        news_slice.parse_feed(raw)
    (tmp_path / "i.xml").write_bytes(raw)
    with pytest.raises(einvoice.Refused):
        einvoice.safe_parse(str(tmp_path / "i.xml"))


@pytest.mark.parametrize("enc,word", [("utf-8", "Tērauds"), ("windows-1257", "Tērauds"), ("windows-1251", "Сталь"), ("ISO-8859-1", "Stahl für")])
def test_xml_in_the_usual_character_sets_is_read(tmp_path, enc, word):
    x = f'<?xml version="1.0" encoding="{enc}"?>\n<rss><channel><item><title>{word}</title><link>https://x.example/a</link></item></channel></rss>'.encode(enc)
    assert news_slice.parse_feed(x)[0][1] == word
    (tmp_path / "i.xml").write_bytes(b"\xef\xbb\xbf" + x if enc == "utf-8" else x)
    assert word in "".join(einvoice.safe_parse(str(tmp_path / "i.xml")).itertext())
    assert safe_xml.text(b"<r/>") == "<r/>"


@pytest.mark.parametrize("text", ["renews on Feb 31, 2027", "31 июня 2027", "31.02.2027", "Jan 1, 0000"])
def test_a_day_that_does_not_exist_is_no_date(text):
    import subscriptions
    assert subscriptions.date_in(text) is None


def test_days_that_exist_are_read_as_before():
    import post_link
    import subscriptions
    assert subscriptions.date_in("renews on Feb 27, 2027") == subscriptions.date_in("27 февраля 2027") == datetime.date(2027, 2, 27)
    assert post_link.date_in_text("2026-02-31", 2026) is None and post_link.date_in_text("2026-02-28", 2026) == datetime.date(2026, 2, 28)
