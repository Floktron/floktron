# -*- coding: utf-8 -*-
"""The review of the work (0.99.16, scripts/team_chat.py, docs/TEAM_CHAT.md): «✅ Accepted» / «↩ Redo» after «done»,
the redo count in the task's status, the week of the crews for the manager.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import datetime
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg, team_id  # noqa: E402


def mk(tmp_path, **review):
    c = make_cfg(tmp_path, review=dict({"enabled": True}, **review))
    TC.sync(c)
    return c


def asks(cfg, pid):
    return [i for i in C.feed(cfg, pid) if i["text"].startswith("✔ Check")]


def give(cfg, text="Tiles in the bathroom TEST, floor 2"):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, text)
    key, err = TC.make_task(cfg, "lead1", mid, "w1", "today")
    assert key and not err
    return tid, key


def test_off_by_default(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    _, key = give(c)
    C.record(c, "chat", key, "y", "web", "w1")
    assert TC.rtick(c) == 0 and not asks(c, "lead1")


def test_old_tasks_are_not_reviewed(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    _, old = give(c)
    C.record(c, "chat", old, "y", "web", "w1")
    # week: False — on a Monday after 08:00 the week of the crews is also a step; this test is about old tasks only
    c["channels"]["chat"]["review"] = {"enabled": True, "week": False}
    assert TC.rtick(c, time.time() + 5) == 0 and not asks(c, "lead1")


def test_accept_redo_and_count(tmp_path):
    c = mk(tmp_path)
    TC.rtick(c, time.time() - 60)                       # switched on a minute ago
    tid, key = give(c)
    assert TC.rtick(c) == 0                              # not done yet — nothing to check
    C.record(c, "chat", key, "y", "web", "w1", comment="done, photo in the chat")
    assert TC.rtick(c) == 1
    a = asks(c, "lead1")
    assert len(a) == 1 and "Pēteris" in a[0]["text"] and "Tiles in the bathroom" in a[0]["text"] and "photo in the chat" in a[0]["text"]
    assert [b[0] for b in a[0]["buttons"]] == ["✅ Accepted", "↩ Redo"]
    assert C.parse(a[0]["buttons"][0][1]) == ("chat", TC.rv_key(key, 1), "y")
    assert C.own_press(c, "lead1", "chat", TC.rv_key(key, 1)) and not C.own_press(c, "w1", "chat", TC.rv_key(key, 1))
    assert TC.rtick(c) == 0 and len(asks(c, "lead1")) == 1          # asked once
    assert "⏳ to check" in TC.messages(c, "lead1", tid)[0]["task"]

    C.record(c, "chat", TC.rv_key(key, 1), "n", "telegram", "lead1", comment="the joints are uneven")
    assert TC.rtick(c) == 1
    assert ("chat", key) not in C.answered(c)                          # the task is open again
    it = [i for i in C.feed(c, "w1") if i.get("buttons") and C.parse(i["buttons"][0][1])[:2] == ("chat", key)]
    assert len(it) == 1 and it[0]["closed"] is None and it[0]["text"].startswith("↩ Redo — Jānis") and "the joints are uneven" in it[0]["text"]
    assert "↩ redone: 1" in TC.messages(c, "lead1", tid)[0]["task"]

    C.record(c, "chat", key, "y", "web", "w1")
    TC.rtick(c)
    a = asks(c, "lead1")
    assert len(a) == 2 and "after redo 1" in a[0]["text"] and C.parse(a[0]["buttons"][0][1])[1] == TC.rv_key(key, 2)
    C.record(c, "chat", TC.rv_key(key, 2), "y", "web", "lead1")
    TC.rtick(c)
    assert any(i["text"].startswith("✔ Accepted — Jānis") and not i.get("buttons") for i in C.feed(c, "w1"))
    st = TC.messages(c, "lead1", tid)[0]["task"]
    assert "✔ accepted" in st and "↩ redone: 1" in st
    assert TC.rtick(c) == 0


def test_own_task_and_not_needed_are_not_reviewed(tmp_path):
    c = mk(tmp_path)
    TC.rtick(c, time.time() - 60)
    tid = team_id(c)
    m1, _ = TC.post(c, "lead1", tid, "My own TEST task")
    m2, _ = TC.post(c, "lead1", tid, "Not needed TEST")
    k1, _ = TC.make_task(c, "lead1", m1, "lead1", "")
    k2, _ = TC.make_task(c, "lead1", m2, "w1", "")
    C.record(c, "chat", k1, "y", "web", "lead1")
    C.record(c, "chat", k2, "n", "web", "w1")
    assert TC.rtick(c) == 0


def test_week_of_the_crews(tmp_path):
    c = mk(tmp_path)
    TC.rtick(c, time.time() - 60)
    _, k1 = give(c, "TEST one")
    _, k2 = give(c, "TEST two")
    _, k3 = give(c, "TEST three")
    C.record(c, "chat", k1, "y", "web", "w1")
    TC.rtick(c)
    C.record(c, "chat", TC.rv_key(k1, 1), "n", "web", "lead1")
    TC.rtick(c)
    C.record(c, "chat", k1, "y", "web", "w1")
    TC.rtick(c)
    C.record(c, "chat", TC.rv_key(k1, 2), "y", "web", "lead1")
    C.record(c, "chat", k2, "n", "web", "w1")
    TC.rtick(c)
    d = datetime.date.today()
    mon = datetime.datetime.combine(d + datetime.timedelta(days=7 - d.weekday()), datetime.time(8, 5)).timestamp()
    con = TC._db(c)
    con.execute("UPDATE task SET created=?", (mon - 2 * 86400,))
    con.close()
    TC.rtick(c, mon - 3600)                                             # 07:05 — not yet
    assert not [i for i in C.feed(c, "boss") if i["text"].startswith("📊")]
    TC.rtick(c, mon)
    w = [i for i in C.feed(c, "boss") if i["text"].startswith("📊")]
    assert len(w) == 1 and "given · done · accepted · redone · open" in w[0]["text"]
    assert "🛠 Site TEST: 3 · 1 · 1 · 1 · 1" in w[0]["text"], w[0]["text"]
    assert not [i for i in C.feed(c, "lead1") + C.feed(c, "w1") if i["text"].startswith("📊")]
    TC.rtick(c, mon + 600)
    assert len([i for i in C.feed(c, "boss") if i["text"].startswith("📊")]) == 1


def test_russian_words(tmp_path):
    c = mk(tmp_path)
    c["company"]["language"] = "ru"
    TC.rtick(c, time.time() - 60)
    _, key = give(c)
    C.record(c, "chat", key, "y", "web", "w1")
    TC.rtick(c)
    a = [i for i in C.feed(c, "lead1") if i["text"].startswith("✔ Проверить")]
    assert a and [b[0] for b in a[0]["buttons"]] == ["✅ Принято", "↩ Переделать"] and "Написать по делу" not in a[0]["text"]
