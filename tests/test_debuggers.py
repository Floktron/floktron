# -*- coding: utf-8 -*-
"""0.83 «Trusted debuggers» + the manager's own «/» menu. The white list belongs to the manager; a debugger may send a
picture with a note and read the journal — nothing else. All names and chats are TEST · FICTIONAL."""
import datetime
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg, press  # noqa: E402
import debuggers as dg  # noqa: E402

PHOTO = {"photo": [{"file_id": "big", "file_size": 900}], "caption": "the button is cut off"}
ON = {"debuggers": {"enabled": True}, "debug_shots": {"enabled": True}, "bot_username": "demo_company_bot",
      "team_chat_ids": [777], "restart_ok": True, "desk_restart_ok": True}
T0 = datetime.datetime(2026, 12, 2, 12, 0, 0)


def bot(tmp_path, **cfg):
    b, api = make(tmp_path, **{**ON, **cfg})

    def download(file_id, dest):
        with open(dest, "wb") as f:
            f.write(b"\xff\xd8\xff\xd9IMG")
        return dest
    api.download = download
    return b, api


def invite(b, api, text="/debugger add Dana Debugger (TEST)"):
    b.handle(msg(999, text))
    m = re.search(r"start=(dbg-[A-Za-z0-9_-]+)", api.to(999)[-1]["text"])
    return m.group(1)


# ---------------------------------------------------------------- the list itself
def test_add_keeps_only_a_fingerprint_of_the_code(tmp_path):
    st, p, code = dg.add(str(tmp_path), "Dana (TEST)", 2, 14, now=T0)
    assert st == "ok" and p["level"] == 2 and p["until"] == "2026-12-16"
    raw = (tmp_path / dg.FILE).read_text(encoding="utf-8")
    assert code not in raw and dg.sha(code) in raw


def test_list_is_limited_and_names_are_unique(tmp_path):
    d = str(tmp_path)
    for i in range(5):
        assert dg.add(d, f"Person {i} (TEST)", now=T0)[0] == "ok"
    assert dg.add(d, "One more (TEST)", now=T0)[0] == "full"
    assert dg.add(d, "person 0 (test)", now=T0)[0] == "exists"
    assert dg.add(d, "X (TEST)", level=4, now=T0)[0] == "bad_level"
    dg.turn_off(d, "1", now=T0)
    assert dg.add(d, "One more (TEST)", now=T0)[0] == "ok"            # a place is free again


def test_link_works_once_and_only_in_time(tmp_path):
    d = str(tmp_path)
    _, _, code = dg.add(d, "Dana (TEST)", now=T0)
    assert dg.join(d, "wrong-code-123", 555, now=T0)[0] == "unknown"
    assert dg.join(d, code, 555, now=T0)[0] == "ok"
    assert dg.join(d, code, 556, now=T0)[0] == "unknown"              # used
    assert dg.who(d, 555, now=T0)["name"] == "Dana (TEST)" and dg.who(d, 556, now=T0) is None
    _, _, late = dg.add(d, "Late (TEST)", now=T0)
    assert dg.join(d, late, 557, now=T0 + datetime.timedelta(hours=49))[0] == "unknown"   # the link expired


def test_end_date_and_turning_off_end_the_access(tmp_path):
    d = str(tmp_path)
    _, _, code = dg.add(d, "Dana (TEST)", days=3, now=T0)
    dg.join(d, code, 555, now=T0)
    assert dg.who(d, 555, now=T0 + datetime.timedelta(days=3))
    assert dg.who(d, 555, now=T0 + datetime.timedelta(days=4)) is None
    _, _, code2 = dg.add(d, "Evan (TEST)", now=T0)
    dg.join(d, code2, 556, now=T0)
    assert dg.turn_off(d, "Evan (TEST)", now=T0) and dg.who(d, 556, now=T0) is None


def test_journal_is_append_only_and_levels_limit_the_view(tmp_path):
    d = str(tmp_path)
    dg.log(d, "manager", 3, "shot", "core note", now=T0)
    dg.log(d, "Dana (TEST)", 1, "note", "the page", now=T0)
    dg.log(d, "Evan (TEST)", 2, "note", "the invoices module", now=T0)
    assert [r["n"] for r in dg.rows(d)] == [1, 2, 3]
    assert [r["n"] for r in dg.visible(d, "Dana (TEST)", 1)] == [2]
    assert [r["n"] for r in dg.visible(d, "Evan (TEST)", 2)] == [2, 3]
    assert [r["n"] for r in dg.visible(d, "Core (TEST)", 3)] == [1, 2, 3]


# ---------------------------------------------------------------- the bot
def test_only_a_manager_manages_the_list(tmp_path):
    b, api = bot(tmp_path)
    b.handle(msg(777, "/debugger add Mallory (TEST)"))               # a team member
    b.handle(msg(555, "/debugger add Mallory (TEST)"))               # a stranger
    assert not dg.load(str(tmp_path))["people"] and not api.to(555)
    code = invite(b, api)
    assert "t.me/demo_company_bot?start=" + code in api.to(999)[-1]["text"]
    assert dg.load(str(tmp_path))["people"][0]["name"] == "Dana Debugger (TEST)"


def test_off_by_default(tmp_path):
    b, api = bot(tmp_path, debuggers={})
    b.handle(msg(999, "/debugger add Dana (TEST)"))
    assert "off" in api.to(999)[-1]["text"] and not os.path.exists(tmp_path / dg.FILE)
    b.handle(msg(555, "/start dbg-abcdefgh12345678"))
    assert not api.to(555)


def test_debugger_joins_sends_a_picture_and_reads_the_journal(tmp_path):
    b, api = bot(tmp_path)
    code = invite(b, api, "/debugger add Dana Debugger (TEST) 2 14")
    b.handle(msg(555, "/start " + code))
    assert "Dana Debugger (TEST)" in api.to(555)[-1]["text"] and "level 2" in api.to(555)[-1]["text"]
    b.handle(msg(555, **PHOTO))
    d = tmp_path / "debug_shots"
    row = json.loads((d / "shots.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert row["from"] == "Dana Debugger (TEST)" and row["level"] == 2 and os.path.exists(d / row["file"])
    j = dg.rows(str(tmp_path))[-1]
    assert j["kind"] == "shot" and j["file"] == row["file"] and len(j["sha256"]) == 64
    assert any("Dana Debugger (TEST)" in p["text"] and row["file"] in p["text"] for p in api.to(999))   # the manager is told
    b.handle(msg(555, "the total is cut off on a small screen"))
    assert dg.rows(str(tmp_path))[-1]["kind"] == "note"
    b.handle(msg(555, "/journal"))
    assert "the button is cut off" in api.to(555)[-1]["text"]


def test_debugger_gets_nothing_else(tmp_path):
    b, api = bot(tmp_path)
    b.handle(msg(555, "/start " + invite(b, api)))
    n = len(api.sent)
    for text in ("/restart", "/desk", "/pulse", "/leads", "/backup", "/debugger add Friend (TEST)", "/hours", "/menu", "/version"):
        b.handle(msg(555, text))
        assert api.to(555)[-1]["text"] == b.dbg_text("hint")
    b.handle(press(555, "dk:y"))
    b.handle(press(555, "fk:mail:abc:y"))
    assert not os.path.exists(tmp_path / "desk_restart.request")
    assert len(dg.load(str(tmp_path))["people"]) == 1
    assert all(m in ("sendMessage", "answerCallbackQuery") for m, _ in api.sent[n:])
    assert str(555) not in b.team


def test_turned_off_debugger_is_a_stranger_again_without_a_restart(tmp_path):
    b, api = bot(tmp_path)
    b.handle(msg(555, "/start " + invite(b, api)))
    b.handle(msg(999, "/debugger off 1"))
    n = len(api.to(555))
    b.handle(msg(555, **PHOTO))
    b.handle(msg(555, "/journal"))
    assert len(api.to(555)) == n and not os.path.exists(tmp_path / "debug_shots")


def test_wrong_or_used_code_gets_no_answer(tmp_path):
    b, api = bot(tmp_path)
    code = invite(b, api)
    b.handle(msg(556, "/start dbg-not-the-right-code"))
    b.handle(msg(555, "/start " + code))
    b.handle(msg(556, "/start " + code))
    assert not api.to(556)


def test_manager_changes_level_and_sees_the_list(tmp_path):
    b, api = bot(tmp_path)
    invite(b, api)
    b.handle(msg(999, "/debugger level 1 3"))
    assert "level 3" in api.to(999)[-1]["text"]
    b.handle(msg(999, "/debuggers"))
    assert "Dana Debugger (TEST) · level 3" in api.to(999)[-1]["text"]
    b.handle(msg(999, "/journal"))
    assert "grant" in api.to(999)[-1]["text"] and "level" in api.to(999)[-1]["text"]
    b.handle(msg(999, "/debugger level 9 2"))
    assert api.to(999)[-1]["text"] == b.dbg_text("not_found")


def test_manager_shot_goes_to_the_shared_journal(tmp_path):
    b, api = bot(tmp_path)
    b.handle(msg(999, **PHOTO))
    assert dg.rows(str(tmp_path))[-1]["who"] == "manager"


# ---------------------------------------------------------------- the manager's «/» menu
def test_manager_menu_is_set_only_for_the_manager_chat(tmp_path):
    b, api = bot(tmp_path)
    api.call_orig = api.call

    def call(method, **p):
        api.sent.append((method, p))
        return [{"command": "start", "description": "Start"}, {"command": "privacy", "description": "Privacy"}] \
            if method == "getMyCommands" else {}
    api.call = call
    cmds = b.manager_menu()
    sets = [p for m, p in api.sent if m == "setMyCommands"]
    assert len(sets) == 1 and sets[0]["scope"] == {"type": "chat", "chat_id": 999}
    assert [c["command"] for c in cmds] == ["restart", "desk", "debuggers", "journal", "start", "privacy"]


def test_manager_menu_follows_the_settings(tmp_path):
    b, api = bot(tmp_path, restart_ok=False, desk_restart_ok=False, debuggers={})
    assert b.manager_menu() == [] and not [m for m, _ in api.sent if m == "setMyCommands"]
    b, api = bot(tmp_path, manager_menu=False)
    assert b.manager_menu() == []
    b, api = bot(tmp_path, debuggers={}, menu_texts={"desk": "Перезапустить пульт"})
    assert [(c["command"], c["description"]) for c in b.manager_menu()] == [("restart", "Restart the bot"), ("desk", "Перезапустить пульт")]


def test_team_member_can_be_a_debugger_too(tmp_path):
    """0.89.7: a worker's own phone is the test phone — the link works in the work chat, a picture goes to troubleshooting,
    everything else stays the work chat."""
    b, api = bot(tmp_path)
    b.handle(msg(777, "/start dbg-abcdefgh12345678"))                # a wrong code: nothing joins
    assert dg.who(str(tmp_path), 777) is None
    b.handle(msg(777, **PHOTO))
    assert not os.path.exists(tmp_path / "debug_shots" / "shots.jsonl")   # not listed yet — a picture is not saved
    b.handle(msg(777, "/start " + invite(b, api, "/debugger add Tess Tester (TEST) 1 30")))
    assert "Tess Tester (TEST)" in api.to(777)[-1]["text"] and dg.who(str(tmp_path), 777)["name"] == "Tess Tester (TEST)"
    b.handle(msg(777, **PHOTO))
    row = json.loads((tmp_path / "debug_shots" / "shots.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert row["from"] == "Tess Tester (TEST)" and dg.rows(str(tmp_path))[-1]["kind"] == "shot"
    b.handle(msg(777, "/journal"))
    assert "the button is cut off" in api.to(777)[-1]["text"]
    n = len(dg.rows(str(tmp_path)))
    b.handle(msg(777, "a plain message in the work chat"))
    assert len(dg.rows(str(tmp_path))) == n and api.to(777)[-1]["text"] != b.dbg_text("hint")   # not a debugger's note, no hint
    assert str(777) in b.team
    b.handle(msg(999, "/debugger off 1"))
    b.handle(msg(777, **PHOTO))
    assert len(dg.rows(str(tmp_path))) == n + 1                      # only the «off» line — the picture is not saved any more
