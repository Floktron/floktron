# -*- coding: utf-8 -*-
"""0.99.66: «👁 Seen» on a task given in the team chat — pressed by the person it is given to.
TEST · FICTIONAL — fictional people, no network."""
import os
import sqlite3
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg, team_id  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def mine(cfg, pid, cid):
    con = TC._db(cfg)
    try:
        return TC.task_mine(cfg, con, cid, pid)
    finally:
        con.close()


def test_seen_button_only_for_the_person_and_shown_to_the_giver(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "Grout the corner TEST today")
    TC.make_task(cfg, "lead1", mid, "w1", "today")
    st = lambda: TC.messages(cfg, "lead1", tid)[0]["task"]
    assert "⏳ not opened" in st()
    assert mid in mine(cfg, "w1", tid)
    assert mid not in mine(cfg, "lead1", tid) and mid not in mine(cfg, "w2", tid)
    assert TC.task_seen(cfg, "w2", mid)                 # someone else — refused
    assert TC.task_seen(cfg, "lead1", mid)              # the giver cannot press it for them
    assert TC.task_seen(cfg, "w1", mid) == ""
    assert TC.task_seen(cfg, "w1", mid)                 # a second time — refused, no harm
    assert "👁 seen " in st()
    assert mid not in mine(cfg, "w1", tid)
    assert TC.not_opened(cfg, now=time.time() + 7 * 86400)["n"] == 0


def test_closed_task_has_no_button(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "Buy grout TEST")
    k, _ = TC.make_task(cfg, "lead1", mid, "w1", "")
    C.record(cfg, "chat", k, "y", "web", "w1")
    assert mid not in mine(cfg, "w1", tid)
    assert "✅ done" in TC.messages(cfg, "lead1", tid)[0]["task"]


def test_seen_keeps_no_text(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "TEST-SECRET-4417")
    TC.make_task(cfg, "lead1", mid, "w1", "")
    TC.task_seen(cfg, "w1", mid)
    con = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db"))
    assert [r[1] for r in con.execute("PRAGMA table_info(taskseen)")] == ["key", "uid", "ts"]
    assert "TEST-SECRET-4417" not in repr(con.execute("SELECT * FROM taskseen").fetchall())


def test_page_has_the_button_and_the_path():
    src = open(os.path.join(ROOT, "scripts", "team_chat.py"), encoding="utf-8").read()
    assert "tkSeen(t,k)" in src and '"/m/chat/task_seen"' in src and '"tm": tm' in src
    for lang in ("en", "lv", "ru"):
        assert TC.TEXT[lang]["js"]["tk_btn"].startswith("👁") and TC.TEXT[lang]["st_seen"]


# ---------------------------------------------------------------- 0.99.78: the button on the card in «Tasks»
def test_seen_on_the_task_card(cfg, monkeypatch):
    from test_team_chat import serve
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "Seal the joints TEST")
    key, _ = TC.make_task(cfg, "lead1", mid, "w1", "today")
    srv, req = serve(cfg, monkeypatch)
    try:
        html = req("GET", "/m")[1].decode()
        assert 'data-uv="1"' in html and "👁 Seen" in html
        assert req("POST", "/m/chat/task_seen", who="w2", body={"k": "chat:" + key})[0] == 400       # not theirs
        assert req("POST", "/m/chat/task_seen", body={"k": "chat:" + key}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/chat/task_seen", body={"k": "chat:" + key})[0] == 200
        assert req("POST", "/m/chat/task_seen", body={"k": "chat:" + key})[0] == 400                 # once
        html = req("GET", "/m")[1].decode()
        assert 'data-uv="1"' not in html and "👁 seen " in html
        assert "👁 seen " in TC.messages(cfg, "lead1", tid)[0]["task"]
    finally:
        srv.shutdown()
