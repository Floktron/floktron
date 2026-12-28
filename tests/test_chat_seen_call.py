# -*- coding: utf-8 -*-
"""0.57: «opened / seen» in the team chat and «Call in Telegram» by the person's own choice.
TEST · FICTIONAL — fictional people, no network: Telegram is a list in memory."""
import os
import sqlite3
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg, team_id  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    c["channels"]["people"]["w1"]["tg_chat"] = "5550001"
    TC.sync(c)
    return c


@pytest.fixture
def tg(monkeypatch):
    sent = []
    monkeypatch.setattr(TC, "TG_SEND", lambda cfg, chat, text: sent.append((chat, text)) or "")
    monkeypatch.setattr(TC, "_TGC", {})
    return sent


def page(cfg, pid):
    return CW.page(cfg, C.people(cfg)[pid])


# ---------------------------------------------------------------- opened
def test_task_not_opened_then_opened_then_done(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "Buy grout TEST, keep the receipt")
    k, _ = TC.make_task(cfg, "lead1", mid, "w1", "today")
    st = lambda: TC.messages(cfg, "lead1", tid)[0]["task"]
    assert "⏳ not opened" in st()
    page(cfg, "w2")                                             # someone else's page marks nothing
    assert "⏳ not opened" in st()
    page(cfg, "w1")
    assert "👁 opened" in st()
    first = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db")).execute("SELECT ts FROM opened").fetchone()[0]
    time.sleep(1.05)
    page(cfg, "w1")
    assert sqlite3.connect(os.path.join(TC.home(cfg), "chat.db")).execute("SELECT ts FROM opened").fetchone()[0] == first
    C.record(cfg, "chat", k, "y", "web", "w1")
    assert "✅ done" in st()


def test_opened_keeps_no_text_and_ages_out(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "TEST-SECRET-9911")
    TC.make_task(cfg, "lead1", mid, "w1", "")
    page(cfg, "w1")
    con = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db"))
    assert [r[1] for r in con.execute("PRAGMA table_info(opened)")] == ["k", "uid", "ts"]
    assert "TEST-SECRET" not in " ".join(str(x) for r in con.execute("SELECT * FROM opened") for x in r)
    con.execute("UPDATE opened SET ts=?", (time.time() - 91 * 86400,))
    con.commit()
    TC.mark_opened(cfg, "w2", [])
    TC.mark_opened(cfg, "w2", [{"buttons": [["✅", "fk:zad:X1:y"]]}])
    assert con.execute("SELECT COUNT(*) FROM opened WHERE ts<?", (time.time() - 90 * 86400,)).fetchone()[0] == 0


def test_not_opened_reaches_the_dashboard_after_working_time(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "Second task TEST")
    TC.make_task(cfg, "lead1", mid, "w1", "")
    assert TC.not_opened(cfg)["n"] == 0
    late = TC.not_opened(cfg, now=time.time() + 7 * 86400)
    assert late["n"] == 1 and late["who"] == ["Pēteris"]
    page(cfg, "w1")
    assert TC.not_opened(cfg, now=time.time() + 7 * 86400)["n"] == 0


def test_not_opened_leaves_out_a_person_no_longer_in_the_team(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "Task for someone who leaves TEST")
    TC.make_task(cfg, "lead1", mid, "w1", "")
    assert TC.not_opened(cfg, now=time.time() + 7 * 86400)["n"] == 1
    del cfg["channels"]["people"]["w1"]                          # removed from the team (or a test person taken out)
    assert TC.not_opened(cfg, now=time.time() + 7 * 86400) == {"n": 0, "who": []}


# ---------------------------------------------------------------- seen
def test_seen_in_a_work_conversation(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, "Receipt sent to the accountant TEST")
    assert str(mid) not in TC.seen_state(cfg, "lead1", tid)
    TC.messages(cfg, "w1", tid)
    assert TC.seen_state(cfg, "lead1", tid)[str(mid)].endswith("Pēteris")
    for p in TC.members(cfg, TC.conv(cfg, tid)):
        TC.messages(cfg, p, tid)
    assert TC.seen_state(cfg, "lead1", tid)[str(mid)] == "👁 seen by all"
    assert TC.seen_state(cfg, "w1", tid)[str(mid)] == "👁 seen by all"     # every member of a work conversation sees it
    assert TC.seen_state(cfg, "w2", tid) == {}                              # not a member — nothing


def test_never_in_a_private_conversation(cfg):
    dm = TC.open_dm(cfg, "w1", "lead1")
    assert dm and TC.seen_state(cfg, "w1", dm["id"]) == {}


# ---------------------------------------------------------------- call in Telegram
def test_call_is_off_by_default(cfg, tg):
    TC.post(cfg, "lead1", team_id(cfg), "Hello TEST")
    assert tg == []


def test_call_needs_the_bot_to_know_the_person(cfg):
    assert "Start" in TC.set_prefs(cfg, "w2", {"tg": True})
    assert TC.set_prefs(cfg, "w1", {"tg": True}) == "" and TC.prefs(cfg, "w1").get("tg")


def test_call_carries_no_text_names_or_links(cfg, tg):
    TC.set_prefs(cfg, "w1", {"tg": True})
    TC.post(cfg, "lead1", team_id(cfg), "TEST-SECRET 1234 EUR for Pēteris")
    assert len(tg) == 1 and tg[0][0] == "5550001"
    assert not any(x in tg[0][1] for x in ("1234", "SECRET", "Jānis", "Pēteris", "http"))
    TC.post(cfg, "lead1", team_id(cfg), "Another TEST")
    assert len(tg) == 1                                         # not more often than once in 90 s


def test_call_for_a_task_quiet_and_off(cfg, tg):
    TC.set_prefs(cfg, "w1", {"tg": True})
    mid, _ = TC.post(cfg, "lead1", team_id(cfg), "Task TEST")
    TC._TGC.clear()
    TC.make_task(cfg, "lead1", mid, "w1", "today")
    assert any("task" in t for _, t in tg)
    TC._TGC.clear()
    TC.set_prefs(cfg, "w1", {"sil": "on"})
    n = len(tg)
    TC.post(cfg, "lead1", team_id(cfg), "In the quiet TEST")
    assert len(tg) == n
    TC.set_prefs(cfg, "w1", {"sil": "off"})
    TC.set_prefs(cfg, "w1", {"tg": False})
    TC._TGC.clear()
    TC.post(cfg, "lead1", team_id(cfg), "After off TEST")
    assert len(tg) == n


def test_prefs_page_shows_the_switch_only_to_a_known_person(cfg):
    sh = lambda *a, **k: " ".join(str(x) for x in list(a) + list(k.values()))
    html = lambda pid: str(TC.page_prefs(cfg, C.people(cfg)[pid], sh))
    assert 'id="tgz"' in html("w1") and 'id="tgz"' not in html("w2") and "Telegram is not connected" in html("w2")
