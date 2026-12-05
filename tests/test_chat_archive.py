# -*- coding: utf-8 -*-
"""0.99.45 — the team chat's archive of conversations (scripts/team_chat.py, docs/TEAM_CHAT.md): a person who left the team,
the manager's «🗄 To the archive», «↩ Bring back», «✖ Delete», the devices of the people who left, fresh names on the desk.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import os
import sqlite3
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg, team_id, key  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def db(c):
    return sqlite3.connect(os.path.join(TC.home(c), "chat.db"))


def put(c, cid, uid, text="TEST message"):
    with db(c) as con:
        con.execute("INSERT INTO msg(conv, uid, ts, text, kind) VALUES(?,?,?,?, 'text')", (cid, uid, time.time(), text))


def leave(c, pid):
    c["channels"]["people"].pop(pid)


def shell(c, t, i, s_=None):
    return i


def test_private_conversation_of_a_person_who_left_is_closed_and_archived(cfg):
    dm = TC.open_dm(cfg, "w1", "w2")
    put(cfg, dm["id"], "w1")
    assert TC.can_see(cfg, "w1", dm) and any(x["id"] == dm["id"] for x in TC.list_for(cfg, "w1"))
    assert any(x["a"] == "Pēteris" for x in TC.team_dms(cfg, "boss"))
    leave(cfg, "w2")
    dm = TC.conv(cfg, dm["id"])
    assert TC.gone(dm, TC.people(cfg)) and not TC.can_see(cfg, "w1", dm)            # closed for the one who stayed too
    assert all(x["id"] != dm["id"] for x in TC.list_for(cfg, "w1"))
    assert TC.messages(cfg, "w1", dm["id"]) is None and TC.team_dms(cfg, "boss") == []
    arx = TC.arch_list(cfg, "boss")
    assert [x["id"] for x in arx] == [dm["id"]] and arx[0]["gone"] and not arx[0]["arch"] and arx[0]["n"] == 1
    assert arx[0]["title"] == "👤 Pēteris ↔ w2" and "TEST message" not in str(arx)    # names, never the text
    assert TC.arch_list(cfg, "w1") == [] and TC.arch_list(cfg, "head") == []          # only the manager


def test_manager_puts_away_and_brings_back(cfg):
    cv = TC.open_task(cfg, "w1", "mail:T-9", "Invoice TEST 9")
    put(cfg, cv["id"], "w1")
    tid = team_id(cfg)
    assert TC.arch_set(cfg, "w1", cv["id"], True) == "no access"                     # not the manager
    assert TC.arch_set(cfg, "boss", "all", True) == "no access"                       # «Whole team» — never
    live = TC.open_dm(cfg, "w1", "lead1")
    assert TC.arch_set(cfg, "boss", live["id"], True) == "no access"                  # someone else's private talk — no
    assert TC.arch_purge(cfg, "boss", cv["id"]) == "put the conversation into the archive first"
    assert TC.arch_set(cfg, "boss", cv["id"], True) == ""
    assert not TC.can_see(cfg, "w1", TC.conv(cfg, cv["id"])) and not TC.can_see(cfg, "boss", TC.conv(cfg, cv["id"]))
    x = TC.arch_list(cfg, "boss")[0]
    assert x["arch"] and not x["gone"] and x["why"].startswith("in the archive since")
    again = TC.open_task(cfg, "w1", "mail:T-9", "Invoice TEST 9")                     # «Write about this task» — back by itself
    assert again["id"] == cv["id"] and not again["arch"] and TC.can_see(cfg, "w1", TC.conv(cfg, cv["id"]))
    assert TC.arch_set(cfg, "boss", tid, True) == "" and TC.arch_set(cfg, "boss", tid, False) == ""
    assert TC.can_see(cfg, "w1", TC.conv(cfg, tid)) and TC.arch_list(cfg, "boss") == []


def test_delete_for_good(cfg):
    dm = TC.open_dm(cfg, "w1", "w2")
    put(cfg, dm["id"], "w2", "TEST secret-free text")
    leave(cfg, "w2")
    assert TC.arch_purge(cfg, "w1", dm["id"]) == "no access"
    assert TC.arch_purge(cfg, "boss", dm["id"]) == ""
    assert TC.conv(cfg, dm["id"]) is None
    with db(cfg) as con:
        assert con.execute("SELECT COUNT(*) FROM msg WHERE conv=?", (dm["id"],)).fetchone()[0] == 0
        assert con.execute("SELECT why FROM dellog ORDER BY ts DESC").fetchone()[0] == "archive"


def test_forget_the_devices_of_a_person_who_left(cfg):
    key(cfg, "w2")
    with db(cfg) as con:
        con.execute("INSERT INTO push VALUES('https://push.fictional.example/1','w2','p','a',?)", (time.time(),))
    dm = TC.open_dm(cfg, "w1", "w2")
    put(cfg, dm["id"], "w1")
    assert TC.forget(cfg, "w2") == 0                                                  # still in the team — never touched
    leave(cfg, "w2")
    assert TC.forget(cfg, "w2") == 2
    with db(cfg) as con:
        assert con.execute("SELECT COUNT(*) FROM dkey WHERE uid='w2'").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM push WHERE uid='w2'").fetchone()[0] == 0
    assert TC.conv(cfg, dm["id"])                                                     # the conversation waits in the archive
    TC.forget(cfg, "w2", wipe=True)                                                    # «Delete for good»
    assert TC.conv(cfg, dm["id"]) is None


def test_hourly_tidy(cfg):
    key(cfg, "w2")
    dm = TC.open_dm(cfg, "w2", "w1")
    put(cfg, dm["id"], "w2")
    leave(cfg, "w2")
    TC.purge(cfg, force=True)
    with db(cfg) as con:
        assert con.execute("SELECT COUNT(*) FROM dkey WHERE uid='w2'").fetchone()[0] == 0
    assert TC.conv(cfg, dm["id"])                                                     # one of the two is still here
    leave(cfg, "w1")
    TC.purge(cfg, force=True)
    assert TC.conv(cfg, dm["id"]) is None                                            # both left — deleted


def test_tidy_waits_without_a_manager(cfg):
    key(cfg, "w1")
    cfg["channels"]["people"]["boss"]["manager"] = False
    TC.purge(cfg, force=True)
    with db(cfg) as con:
        assert con.execute("SELECT COUNT(*) FROM dkey").fetchone()[0] == 1


def test_pages(cfg):
    cv = TC.open_task(cfg, "w1", "mail:T-3", "Invoice TEST 3")
    put(cfg, cv["id"], "w1")
    h, _ = TC.page_conv(cfg, {"id": "boss", "key": "k" * 20}, TC.conv(cfg, cv["id"]), shell)
    assert 'id="arc"' in h and "🗄 To the archive" in h
    h, _ = TC.page_conv(cfg, {"id": "boss", "key": "k" * 20}, TC.conv(cfg, "all"), shell)
    assert 'id="arc"' not in h
    h, _ = TC.page_conv(cfg, {"id": "w1", "key": "k" * 20}, TC.conv(cfg, cv["id"]), shell)
    assert 'id="arc"' not in h
    TC.arch_set(cfg, "boss", cv["id"], True)
    h, _ = TC.page_list(cfg, {"id": "boss", "key": "k" * 20}, shell)
    assert 'id="arx"' in h and f'data-arx="{cv["id"]}"' in h and f'data-arb="{cv["id"]}"' in h
    h, _ = TC.page_list(cfg, {"id": "w1", "key": "k" * 20}, shell)
    assert 'id="arx"' not in h


def test_fresh_names_on_the_desk(cfg):
    tid = team_id(cfg)
    h = f'<li><span data-cv="{tid}">old name</span></li><li><span data-cv="d-000000000000">👤 Gone</span></li>'
    out = TC.fresh_titles(cfg, h)
    assert f'<span data-cv="{tid}">🛠 Site TEST</span>' in out and "🗄 in the archive" in out and "Gone" not in out


def test_new_person_never_gets_an_id_with_old_conversations(cfg):
    dm = TC.open_dm(cfg, "w1", "w2")
    put(cfg, dm["id"], "w1")
    assert {"w1", "w2"} <= TC.used_ids(cfg)
