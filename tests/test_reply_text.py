# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — a plain reply is read by the person's own words, never by the words of our letter around them."""
import datetime
import os
import re
import subprocess
import sys
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")
sys.path.insert(0, S)

import collect_replies as cr  # noqa: E402
import reply_text  # noqa: E402
from send_morning import build_message  # noqa: E402

DAY = datetime.date(2026, 12, 21)
LID = "20261221-L1"
TASKS = ["Call client Alfa", "Vai nesanāks saņemt kravu ātrāk?", "Не получится ли забрать груз раньше?"]
ANSWERS = {
    "en": [("+", "OK"), ("accepted", "OK"), ("not today, no car", "NO"), ("no", "NO"), ("No, I am ill", "NO"), ("-", "NO"), ("- ill", "NO"), ("question about the key", "Q"), ("1 + agreed\n2 - no answer", "R")],
    "lv": [("+", "OK"), ("pieņemu", "OK"), ("nesanāks, esmu slims", "NO"), ("nē", "NO"), ("Nē. Esmu slims", "NO"), ("-", "NO"), ("- slims", "NO"), ("jautājums par adresi", "Q"), ("1 + norunājām\n2 - nesazvanīju", "R")],
    "ru": [("+", "OK"), ("принимаю", "OK"), ("не получится, нет машины", "NO"), ("нет", "NO"), ("Нет, болею", "NO"), ("-", "NO"), ("- болею", "NO"), ("вопрос по адресу", "Q"), ("1 + договорились\n2 - не дозвонился", "R")],
}
HEAD = {"en": "On Mon, Dec 21, 2026 at 7:40 AM Test SIA <floktron@t.lv> wrote:",
        "lv": "pirmd., 2026. g. 21. dec., plkst. 07:40, Test SIA <floktron@t.lv> rakstīja:",
        "ru": "пн, 21 дек. 2026 г. в 07:40, Test SIA <floktron@t.lv>:"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(cr, "ROOT", str(tmp_path))
    return tmp_path


def letter(root, lang, keep=True):
    rows = [{"id": f"T{i}", "task": t, "due": DAY} for i, t in enumerate(TASKS)]
    _, body, plain = build_message("Test SIA", "Sales", "Anna", lang, LID, rows, "floktron@t.lv", DAY)
    if keep:
        d = root / "data" / "letters" / DAY.isoformat()
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{LID}.html").write_text(body, encoding="utf-8")
    return reply_text.html_text(body), plain, body


def read(text, html=""):
    m = EmailMessage()
    m["From"], m["Subject"], m["Date"] = "Anna Test <a@b.lv>", f"Re: tasks · FLOKTRON#{LID}", formatdate()
    if html:
        m.set_content(html, subtype="html")
    else:
        m.set_content(text)
    r = cr.parse(bytes(m), [])
    return r["code"], r


def quote(t):
    return "\n".join("> " + x for x in t.split("\n"))


@pytest.mark.parametrize("lang", ["en", "lv", "ru"])
@pytest.mark.parametrize("sign", ["", "\n\nSent from my iPhone", "\n-- \nAnna"])
def test_answer_above_and_below_the_letter(root, lang, sign):
    for sent in letter(root, lang)[:2]:
        for a, code in ANSWERS[lang]:
            a += sign
            for t in (a, f"{a}\n\n{sent}", f"{sent}\n\n{a}", f"{a}\n\n{HEAD[lang]}\n{quote(sent)}", f"{HEAD[lang]}\n{quote(sent)}\n\n{a}",
                      f"{a}\n\n{HEAD[lang]}\n\n{sent}", f"{HEAD[lang]}\n\n{sent}\n\n{a}"):
                got, r = read(t)
                assert got == code, (t[:60], got)
                if code == "R":
                    assert [x[:2] for x in r["lines"]] == [("1", "+"), ("2", "-")]


@pytest.mark.parametrize("lang", ["en", "lv", "ru"])
def test_nothing_is_guessed(root, lang):
    sent, plain, _ = letter(root, lang)
    for t in ("", sent, plain, f"{HEAD[lang]}\n{quote(sent)}", sent + "\n\nSent from my iPhone",
              "+\n\n" + "\n".join(sent.split("\n")[9:]), sent.replace("Alfa", "Beta and others").replace("Sales", "Shop") + "\n+"):
        assert read(t)[0] == "N", t[:60]


def test_no_copy_of_the_letter(tmp_path, monkeypatch):
    monkeypatch.setattr(cr, "ROOT", str(tmp_path))
    sent = letter(tmp_path, "ru", keep=False)[0]
    assert read("+\n\n" + sent)[0] == "N" and read(sent + "\n+")[0] == "N"
    assert read("+\n\n" + HEAD["ru"] + "\n\n" + sent)[0] == "OK" and read(quote(sent) + "\n+")[0] == "OK"


def test_html_reply(root):
    body = letter(root, "lv")[2]
    assert read("", f"<div>+</div><br>{body}")[0] == "OK"
    assert read("", f"{body}<p>nesanāks</p>")[0] == "NO"


def test_ordinary_words(root):
    letter(root, "ru")
    for t, code in (("В пятницу он написал, что придёт", "N"), ("Тема: другое. Принимаю", "N"), ("👍", "OK"), ("1 + Call client Alfa, done", "R"),
                    ("Добрый день! Принимаю, спасибо.", "OK"), ("+\nAnna", "OK"), ("+\nЗавтра", "N"), ("Ok, thank you", "OK"), ("Labi, paldies!", "OK")):
        assert read(t)[0] == code, t


@pytest.mark.parametrize("text,code", [
    ("нет вопросов, принимаю", "OK"), ("Нет проблем", "OK"), ("no questions, accepted", "OK"), ("no problem", "OK"), ("jautājumu nav, pieņemu", "OK"),
    ("no rīta izdarīšu", "N"), ("нет, принимаю", "N"), ("- принимаю", "N"), ("нет времени", "N"), ("no time", "N"), ("принимаю, но 2 не успею", "N"),
    ("нет?", "Q"), ("НЕТ!", "NO"), ("Nē\n\nAnna", "NO"), ("нет\nАнна", "NO"), ("+\n-- \nAnna", "OK"), ("+\n\n- Анна", "N"),
    ("нетто 5 т, везу", "N"), ("Nevis šodien", "N"), ("да", "OK"), ("+-", "N"), ("+ 👎", "N"), ("👎", "NO"), ("", "N"),
    ("не принимаю", "NO"), ("отказываюсь", "NO"), ("не успею", "NO"), ("Не смог", "NO"), ("❌", "NO"), ("не сделано", "NO"),
    ("nepieņemu", "NO"), ("atsakos", "NO"), ("nepaspēšu", "NO"), ("nevarēju", "NO"), ("I can't", "NO"), ("I refuse", "NO"), ("not done", "NO"),
    ("I am out of office", "N"), ("Я в отпуске", "N"), ("Esmu atvaļinājumā", "N"), ("2 +371 20000000", "N"),
    ("не получится\n-- \n1 +371 2000000", "NO"), ("Anna:\n1 нет", "N")])
def test_no_and_minus(root, text, code):
    letter(root, "ru")
    assert read(text)[0] == code


@pytest.mark.parametrize("line,sign", [
    ("1 +", "+"), ("1. + договорились на пятницу", "+"), ("1 ✅ norunājām", "+"), ("T5 + agreed", "+"), ("1+", "+"), ("1 -", "-"), ("1 − не вышло", "-"),
    ("1 – не вышло", "-"), ("1 - busy", "-"), ("1 ❌", "-"), ("1 +371 20000000", "?"), ("1 +2 дня нужно", "?"), ("2 + 1 человек не хватает", "?"),
    ("1+ клиентов отказались", "?"), ("1 + не дозвонился", "?"), ("1 + nesazvanīju", "?"), ("1 + could not reach them", "?"), ("1 + нет, не сделал", "?"),
    ("1 + будет завтра", "?"), ("1 + rīt", "?"), ("1 + tomorrow", "?"), ("1 +?", "?"), ("1 ✅❌", "?"), ("2 ✅ или ❌?", "?"), ("1 - 5, Brīvības iela", "?"),
    ("1 - сделал", "?"), ("1 - done", "?"), ("1 +\nне дозвонился", "?"), ("1 +\n1 -", "?")])
def test_report_lines(root, line, sign):
    code, r = read(line)
    assert {x[1] for x in r["lines"]} - ({""} if "\n" in line else set()) in ({sign}, {"?"} if sign == "?" else {sign})
    assert code == ("N" if sign == "?" else "R")


def test_clear_and_unclear_lines_together(root):
    code, r = read("1 + agreed\n2 + could not reach them\n3 - busy")
    assert code == "R" and [x[:2] for x in r["lines"]] == [("1", "+"), ("2", "?"), ("3", "-")]
    assert read("не могу\nIvan:\n1 + done")[0] == "N"


def test_tables_and_hidden_parts(root):
    tab = "<table><tr><td>1</td><td>Alfa</td><td>%s</td><td>%s</td></tr></table>"
    for sign, com, want in (("+", "ok", "+"), ("*", "nav ieinteresēti", "+"), ("-", "busy", "-"), ("+", "не дозвонился", "?")):
        code, r = read("", tab % (sign, com))
        assert [x[:2] for x in r["lines"]] == [("1", want)] and code == ("N" if want == "?" else "R")
    assert read("", tab % ("+371 2000", ""))[1]["lines"] == [] or read("", tab % ("+371 2000", ""))[0] == "N"
    for hide in ('style="display:none"', "hidden", 'style="font-size:0"', 'style="mso-hide:all"'):
        assert read("", f"<div {hide}>1 + ok<br><b>2 + ok</b></div><p>не получится</p>")[0] == "NO"
        assert read("", f"<div {hide}>{tab % ('+', 'ok')}</div><p>+</p>")[0] == "OK"
    assert read("", "<!-- 1 + --><p>вопрос</p>")[0] == "Q"
    assert read("", "<p>вопрос?</p><blockquote>1 + ok<br>2 + ok</blockquote>")[0] == "Q"


def test_what_was_written_earlier_is_not_the_answer(root):
    sent = letter(root, "ru")[0]
    old = "1 + сделал\n2 + сделал\n\n" + sent
    for top in ("From: Test <a@b.lv>\nSent: 21.12.2026 7:40\nSubject: x\n\n", HEAD["ru"] + "\n"):
        assert read("вопрос?\n\n" + top + old)[0] == "Q"
    assert read("вопрос?\n\n" + HEAD["ru"] + "\n" + quote(old))[0] == "Q"
    assert read(sent.replace("Alfa", "Alfa +"))[0] == "N" and read(quote("задача 1") + "\n+\n" + quote("задача 2"))[0] == "N"


@pytest.mark.parametrize("head", [("Auto-Submitted", "auto-replied"), ("Precedence", "auto_reply"), ("X-Autoreply", "yes")])
def test_automatic_reply_is_not_an_answer(root, head):
    m = EmailMessage()
    m["From"], m["Subject"], m[head[0]] = "a@b.lv", f"Re: FLOKTRON#{LID}", head[1]
    m.set_content("+")
    assert cr.parse(bytes(m), [])["auto"] is True
    del m[head[0]]
    assert cr.parse(bytes(m), [])["auto"] is False


def test_not_clear_leaves_the_tasks(tmp_path):
    cfg, out, rep = tmp_path / "config.yaml", tmp_path / "base.xlsx", tmp_path / "rep"
    cfg.write_text('company: {name: "Test SIA"}\nmail: {provider: smtp, user: me@t.lv, manager_address: boss@t.lv}\n', encoding="utf-8")

    def run(*a):
        r = subprocess.run([sys.executable, *map(str, a)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout
    run(os.path.join(S, "base_create.py"), "--config", cfg, "--out", out)
    wb = openpyxl.load_workbook(out)
    wb["Rays"].cell(2, 4, "sales@t.lv")
    wb["Tasks"].append(["T002", DAY.isoformat(), "L1", "Call client Alfa", "test", DAY.isoformat(), "Sent", "", "", LID, ""])
    wb.save(out)
    rep.mkdir()
    m = EmailMessage()
    m["From"], m["Subject"], m["Date"], m["Message-ID"] = "sales@t.lv", f"FLOKTRON#{LID}", formatdate(localtime=True), make_msgid()
    m["Authentication-Results"] = "mx.t.lv; dmarc=pass header.from=t.lv"
    m.set_content("+\n\n" + letter(tmp_path, "ru", keep=False)[0])
    (rep / "1.eml").write_bytes(bytes(m))
    said = run(os.path.join(S, "collect_replies.py"), "--config", cfg, "--base", out, "--from-dir", rep, "--no-escalation", "--no-route")
    wb = openpyxl.load_workbook(out)
    t = {r[0]: r for r in wb["Tasks"].iter_rows(min_row=2, values_only=True)}
    assert t["T002"][6] == "Sent" and "Not clear" in said and re.search(r"escalations: 1\b", said)
    assert [r[3] for r in wb["Receipts"].iter_rows(min_row=2, values_only=True)][-1] == "Not clear"


@pytest.mark.parametrize("lang", ["en", "lv", "ru"])
@pytest.mark.parametrize("said", ["+-", "+ -"])
def test_a_plus_with_a_minus_is_never_accepted(root, lang, said):
    """1.1.36: above, below or around the letter that came back without «>» signs."""
    text, _, _ = letter(root, lang)
    for t in (said, said + "\n\n" + text, text + "\n\n" + said, said + "\n\n" + HEAD[lang] + "\n\n" + text):
        assert read(t)[0] != "OK", t[:40]
        assert read(t.replace(said, "+"))[0] == "OK", t[:40]


def test_one_very_long_line_is_read_fast(root):
    text, _, _ = letter(root, "en")
    for part in ("a@", "1:00 2026 ", "from:x ", "<div>"):
        t = time.process_time()
        reply_text.read_reply(part * 9000, letters=[text])
        assert time.process_time() - t < 5, part
