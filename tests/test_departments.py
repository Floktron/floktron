# -*- coding: utf-8 -*-
"""0.99.58 — departments in the bot: who may send, which department a note names, what kind of file is taken, the
department's own numbers and the clean-up. Fictional people and files only (TEST · FICTIONAL)."""
import datetime
import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import departments as D  # noqa: E402

CFG = {"departments": {"enabled": True, "items": [
    {"id": "marketing", "name": "Mārketings", "tags": ["маркетинг", "#mkt"], "people": ["101", "102"], "lead": "100"},
    {"id": "legal", "name": "Juristi", "tags": ["юристы"], "people": ["102", "103", "104", "105", "106", "107"], "max": 5},
    {"id": "Bad Id", "name": "x"}, {"id": "noname"}, {"id": "marketing", "name": "twice"}]}}


def _zip(names):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n in names:
            z.writestr(n, "x")
    return b.getvalue()


def test_who_may_send_and_which_department():
    depts = D.items(CFG)
    assert [d["id"] for d in depts] == ["marketing", "legal"]          # a bad id, no name, a repeated id — left out
    assert [d["id"] for d in D.of("101", depts)] == ["marketing"]
    assert [d["id"] for d in D.of("102", depts)] == ["marketing", "legal"]
    assert [d["id"] for d in D.of("100", depts)] == ["marketing"]      # the lead
    assert D.of("107", depts) == [] and D.of("999", depts) == []       # the sixth person is over the department's limit
    one, two = D.of("101", depts), D.of("102", depts)
    assert D.pick("a new poster", one)[0]["id"] == "marketing"         # one department — no mark needed
    assert D.pick("a contract", two) == (None, "a contract")           # two departments, no mark — the bot will ask
    d, rest = D.pick("contract for review #ЮРИСТЫ", two)
    assert d["id"] == "legal" and rest == "contract for review"
    d, rest = D.pick("Маркетинг: афиша к выставке", two)
    assert d["id"] == "marketing" and rest == "афиша к выставке"
    assert D.pick("#marketings poster", two)[0]["id"] == "marketing"   # the name itself is a mark, accents do not matter
    assert D.pick("#mkt x", two)[0]["id"] == "marketing"
    assert D.pick("#marketingplan x", two)[0] is None                  # a longer word is not the mark
    assert D.marked("#mkt x", one) and not D.marked("just a text", one)


def test_what_kind_of_file_is_taken():
    assert D.sniff(b"\xff\xd8\xff\xe0rest") == "image/jpeg"
    assert D.sniff(b"\x89PNG\r\n\x1a\nrest") == "image/png"
    assert D.sniff(b"%PDF-1.7 plain") == "application/pdf"
    assert D.sniff(b"%PDF-1.7 /JavaScript (app.alert)") == ""          # a PDF that runs something
    assert D.sniff("Смета, TEST · FICTIONAL\n1;2;3\n".encode("utf-8")) == "text/plain"
    assert D.sniff(b"#!/bin/sh\nrm -rf /") == "" and D.sniff(b"<script>alert(1)</script>") == ""
    assert D.sniff(b"MZ\x90\x00\x03\x00\x00\x00") == ""                # a program
    assert D.sniff(_zip(["[Content_Types].xml", "word/document.xml"])) == "office/docx"
    assert D.sniff(_zip(["[Content_Types].xml", "xl/workbook.xml"])) == "office/xlsx"
    assert D.sniff(_zip(["[Content_Types].xml", "word/document.xml", "word/vbaProject.bin"])) == ""   # macros
    assert D.sniff(_zip(["a.txt", "b.exe"])) == ""                     # an archive
    assert D.sniff(b"\x89PNG\r\n\x1a\n", name="invoice.pdf") == "image/png"   # the name says nothing


def test_numbers_files_visibility_and_cleanup(tmp_path):
    depts = D.items(CFG)
    mk, lg = depts
    t = datetime.datetime(2026, 12, 3, 10, 0, 0)
    a = D.store(str(tmp_path), mk, "101", "Anna TEST", "note", "poster idea", now=t)
    b = D.store(str(tmp_path), mk, "102", "Boris TEST", "file", "the poster", data=b"\x89PNG\r\n\x1a\nxx", mime="image/png", now=t)
    c = D.store(str(tmp_path), lg, "102", "Boris TEST", "note", "contract", now=t)
    assert (a["n"], b["n"], c["n"]) == (1, 2, 1)                       # every department counts its own
    f = tmp_path / "departments" / "marketing" / "files" / b["file"]
    assert f.read_bytes().startswith(b"\x89PNG") and len(b["sha256"]) == 64
    if os.name != "nt":
        assert (os.stat(f).st_mode & 0o777) == 0o600
    assert D.today_count(str(tmp_path), depts, "102", now=t) == 2 and D.today_count(str(tmp_path), depts, "101", now=t) == 1
    assert [r["n"] for r in D.visible(str(tmp_path), mk, "101", now=t)] == [1]          # a person — only their own
    assert [r["n"] for r in D.visible(str(tmp_path), mk, "100", now=t)] == [1, 2]       # the lead — the department
    assert [r["n"] for r in D.visible(str(tmp_path), mk, "7", managers=["7"], now=t)] == [1, 2]
    assert D.visible(str(tmp_path), lg, "101", now=t) == []            # not their department's lines
    late = t + datetime.timedelta(days=45)
    d = D.store(str(tmp_path), mk, "101", "Anna TEST", "file", "", data=b"%PDF-1.7 x", mime="application/pdf", now=late)
    assert d["n"] == 3
    assert D.purge(str(tmp_path), depts, keep_days=30, now=late) == 1  # the old picture goes, the new file stays
    assert not f.exists() and (tmp_path / "departments" / "marketing" / "files" / d["file"]).exists()
    e = D.store(str(tmp_path), mk, "101", "Anna TEST", "note", "after the clean-up", now=late)
    assert e["n"] == 4                                                 # the numbers go on, never given twice


def test_departments_file_of_the_desk_wins(tmp_path):
    (tmp_path / "departments.json").write_text('{"items": [{"id": "design", "name": "Design", "people": ["5"]}]}', encoding="utf-8")
    assert [d["id"] for d in D.items(CFG, str(tmp_path))] == ["design"]
    (tmp_path / "departments.json").write_text("{broken", encoding="utf-8")
    assert [d["id"] for d in D.items(CFG, str(tmp_path))] == ["marketing", "legal"]     # a broken file — the settings


# ---------------------------------------------------------------- the bot
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_bot_security import make, msg, press  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
FILES = {"png": PNG, "pdf": b"%PDF-1.7 TEST", "exe": b"MZ\x90\x00\x03\x00", "sh": b"#!/bin/sh\necho TEST"}


def dbot(tmp_path, **more):
    b, api = make(tmp_path, departments={**CFG["departments"], **more})
    api.download = lambda file_id, dest: open(dest, "wb").write(FILES[file_id]) and dest
    return b, api, str(tmp_path)


def test_a_picture_a_file_and_a_note_go_into_the_department(tmp_path):
    b, api, d = dbot(tmp_path)
    b.handle(msg(101, "", photo=[{"file_id": "png", "file_size": 900}], caption="poster (TEST)"))
    b.handle(msg(101, "", document={"file_id": "pdf", "file_size": 900, "file_name": "x.pdf"}))
    b.handle(msg(101, "an idea for the fair (TEST)"))
    assert [m["text"] for m in api.to(101)] == ["✅ Taken into Mārketings, №1", "✅ Taken into Mārketings, №2",
                                                "✅ Taken into Mārketings, №3"]
    r = D.rows(d, D.items(CFG)[0])
    assert [(x["kind"], x["text"]) for x in r] == [("photo", "poster (TEST)"), ("file", ""), ("note", "an idea for the fair (TEST)")]
    assert not api.to(999)                                             # nothing is pushed to the manager
    assert not os.listdir(os.path.join(d, "departments", "_in"))       # no half-downloaded file is left


def test_programs_scripts_and_wrong_names_are_not_kept(tmp_path):
    b, api, d = dbot(tmp_path)
    b.handle(msg(101, "", document={"file_id": "exe", "file_size": 900, "file_name": "report.pdf"}))
    b.handle(msg(101, "", document={"file_id": "sh", "file_size": 900, "file_name": "notes.txt"}))
    b.handle(msg(101, "", document={"file_id": "pdf", "file_size": 30_000_000}))
    assert [m["text"][:12] for m in api.to(101)] == ["⚠️ Not taken", "⚠️ Not taken", "⚠️ This file"]
    assert D.rows(d, D.items(CFG)[0]) == []


def test_two_departments_the_bot_asks_where(tmp_path):
    b, api, d = dbot(tmp_path)
    b.handle(msg(102, "", photo=[{"file_id": "png", "file_size": 900}], caption="a contract (TEST)", media_group_id="7"))
    b.handle(msg(102, "", photo=[{"file_id": "png", "file_size": 900}], media_group_id="7"))
    ask = api.to(102)
    assert len(ask) == 1 and ask[0]["text"] == "Where does this go?"   # one question for the whole album
    assert [k[0]["callback_data"] for k in ask[0]["reply_markup"]["inline_keyboard"]] == ["dp:marketing", "dp:legal"]
    b.handle(press(102, "dp:legal"))
    mk, lg = D.items(CFG)
    assert [x["n"] for x in D.rows(d, lg)] == [1, 2] and D.rows(d, mk) == []
    b.handle(press(102, "dp:legal"))                                   # the same button again — nothing is doubled
    assert len(D.rows(d, lg)) == 2 and api.to(102)[-1]["text"].startswith("This question is no longer open")
    b.handle(msg(102, "#юристы one more note (TEST)"))                 # a mark — no question
    assert D.rows(d, lg)[-1]["text"] == "one more note (TEST)"


def test_strangers_and_other_departments_get_nothing(tmp_path):
    b, api, d = dbot(tmp_path)
    b.handle(msg(555, "", photo=[{"file_id": "png", "file_size": 900}], caption="#marketing let me in"))
    b.handle(msg(555, "#marketing let me in"))
    b.handle(press(555, "dp:marketing"))
    assert not api.to(555) and not os.path.exists(os.path.join(d, "departments", "marketing"))
    b.handle(msg(101, "#юристы not my department (TEST)"))             # 101 is in marketing only: the mark of another
    assert D.rows(d, D.items(CFG)[1]) == []                            # department does not open it
    assert D.rows(d, D.items(CFG)[0])[-1]["text"] == "#юристы not my department (TEST)"


def test_the_day_limit_and_the_switch(tmp_path):
    b, api, d = dbot(tmp_path, per_day=2)
    for i in range(3):
        b.handle(msg(101, f"note {i} (TEST)"))
    assert api.to(101)[-1]["text"].startswith("⚠️ That is 2 items today")
    assert len(D.rows(d, D.items(CFG)[0])) == 2
    b2, api2 = make(tmp_path / "off", departments={**CFG["departments"], "enabled": False})
    b2.handle(msg(101, "note (TEST)"))
    assert not api2.to(101)                                            # switched off: the person is a stranger again


def test_a_team_members_plain_words_stay_the_work_chat(tmp_path):
    b, api, d = dbot(tmp_path, items=[{"id": "office", "name": "Office", "people": ["999001"]}])
    b.team.add("999001")
    b.handle(msg(999001, "hello"))                                     # no mark — not a department's note
    assert D.rows(d, D.items({"departments": {"items": [{"id": "office", "name": "Office"}]}})[0]) == []
    b.handle(msg(999001, "#office the printer is out of paper (TEST)"))
    assert api.to(999001)[-1]["text"] == "✅ Taken into Office, №1"
