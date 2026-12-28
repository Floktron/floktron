# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — «👥 Team» as cards: the last one added on top, two buttons, one «New link» in the profile."""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import channels  # noqa: E402
import team  # noqa: E402
import worktime  # noqa: E402
from test_team_nodes import cfg_for  # noqa: E402


def add(cfg, name, **kw):
    st, r = team.op(cfg, dict({"op": "add", "lang": "ru", "name": name, "role": "worker"}, **kw))
    assert st == 200, r
    return r["id"]


def order(cfg):
    return [p["id"] for p in sorted(team.view(cfg)["people"], key=lambda p: -p["ord"]) if p["ord"]]


def invites(cfg):
    return worktime._read_json(worktime.invites_path(team.wt_log(cfg)))


def join(cfg, pid, chat):
    assert worktime.join_check(team.wt_log(cfg), {}, team.load(cfg)[pid]["invite"], chat)[1] == "ok"


def test_the_last_one_added_or_brought_back_is_first(tmp_path):
    cfg = cfg_for(tmp_path)
    a, b, c = add(cfg, "Anna Paraugs TEST"), add(cfg, "Boris Paraugs TEST"), add(cfg, "Clara Paraugs TEST")
    assert order(cfg) == [c, b, a]
    assert team.op(cfg, {"op": "edit", "id": a, "name": "Anna Paraugs TEST", "note": "Tester"})[0] == 200
    assert order(cfg) == [c, b, a]                                       # a change does not move the card
    assert team.op(cfg, {"op": "archive", "id": b})[0] == 200 and team.op(cfg, {"op": "restore", "id": b})[0] == 200
    assert order(cfg) == [b, c, a]
    assert all(p["ord"] == 0 for p in team.view(cfg)["people"] if not p["desk"])


def test_one_new_link_is_the_page_and_the_bot(tmp_path):
    cfg = cfg_for(tmp_path)
    pid = add(cfg, "Anna Paraugs TEST")
    key, inv = channels.people(cfg)[pid]["key"], team.load(cfg)[pid]["invite"]
    st, r = team.op(cfg, {"op": "link", "id": pid, "lang": "ru"})
    key2, inv2 = channels.people(cfg)[pid]["key"], team.load(cfg)[pid]["invite"]
    assert st == 200 and key2 != key and inv2 != inv
    assert key2 in r["message"] and inv2 in r["message"] and key not in r["message"] and inv not in r["message"]
    assert re.fullmatch(r"\d\d\.\d\d \d\d:\d\d", r["until"])
    assert inv not in invites(cfg) and inv2 in invites(cfg)              # the previous bot invite is dead as well
    assert worktime.join_check(team.wt_log(cfg), {}, inv, "900000009")[1] == "unknown"


def test_new_link_leaves_a_connected_bot_alone(tmp_path):
    cfg = cfg_for(tmp_path)
    pid = add(cfg, "Anna Paraugs TEST")
    join(cfg, pid, "900000001")
    team.view(cfg)
    inv = team.load(cfg)[pid].get("invite")
    st, r = team.op(cfg, {"op": "link", "id": pid})
    assert st == 200 and "t.me/" not in r["message"] and team.load(cfg)[pid].get("invite") == inv
    assert team.load(cfg)[pid]["worktime_who"] == "900000001"


def test_new_link_without_pages_without_bot_and_for_the_manager(tmp_path):
    cfg = cfg_for(tmp_path)
    pid, only = add(cfg, "Anna Paraugs TEST"), add(cfg, "Boris Paraugs TEST", chat_only=True)
    r = team.op(cfg, {"op": "link", "id": only})[1]
    assert r["ok"] and "t.me/" not in r["message"] and "invite" not in team.load(cfg)[only]
    key = channels.people(cfg)["manager"]["key"]
    assert team.op(cfg, {"op": "link", "id": "manager"})[0] == 400 and channels.people(cfg)["manager"]["key"] == key
    assert team.op(cfg, {"op": "link", "id": "nobody"})[0] == 404
    cfg["channels"]["enabled"] = False
    if not channels.enabled(cfg):
        st, r = team.op(cfg, {"op": "link", "id": pid})
        assert st == 200 and team.load(cfg)[pid]["invite"] in r["message"] and r["until"]
        assert team.op(cfg, {"op": "link", "id": only})[1]["error"] == "pages_off"


def test_a_crew_leader_cannot_make_links(tmp_path):
    cfg = cfg_for(tmp_path)
    lead = add(cfg, "Anna Paraugs TEST", role="lead")
    pid = add(cfg, "Boris Paraugs TEST", reports_to=lead)
    key = channels.people(cfg)[pid]["key"]
    assert team.lead_op(cfg, lead, {"op": "link", "id": pid})[0] == 403 and channels.people(cfg)[pid]["key"] == key


def test_the_card_has_only_the_name_the_position_and_the_chief():
    card = re.search(r"function card\(p\)\{.*?\n  if\(b\.firstChild\)", team.JS, re.S).group(0)
    assert "X.boss_w" in card and "X.edit" in card and "X.arch" in card
    for gone in ("p.phone", "p.email", "p.lang", "stw(", "p.time", "X.roles", "X.key"):
        assert gone not in card
    for old in ("op:'message'", "op:'invite'", "'newkey'"):
        assert old not in team.JS


@pytest.mark.parametrize("lang", ["en", "ru", "lv"])
def test_every_word_of_the_page_exists(lang):
    t = team.TX[lang]
    assert not [k for k in set(re.findall(r"\bX\.(\w+)", team.JS)) if k not in t]
    assert not [k for k in set(re.findall(r"\bN\.(\w+)", team.JS)) if k not in t["nd"]]
    assert "{n}" in t["boss_w"] and "{d}" in t["until"] and json.dumps(t)


@pytest.mark.parametrize("then", ["link", "archive", "remove", "chat_only", "rename"])
def test_every_earlier_invite_is_dead(tmp_path, then):
    """Several invites were handed out within a day: none of the earlier ones lets anybody in afterwards."""
    cfg = cfg_for(tmp_path)
    pid = add(cfg, "Anna Paraugs TEST")
    other = add(cfg, "Boris Paraugs TEST")
    codes = [team.load(cfg)[pid]["invite"]]
    codes.append(worktime.new_invite(team.wt_log(cfg), "Anna Paraugs TEST")[0])          # as the version before this one left them
    if then in ("chat_only", "rename"):
        d = {"op": "edit", "id": pid, "name": "Anna Paraugs TEST" if then == "chat_only" else "Anna Jauna TEST", "role": "worker", "chat_only": then == "chat_only"}
        assert team.op(cfg, d)[0] == 200
        if then == "rename":
            assert codes[0] in invites(cfg) and team.op(cfg, {"op": "link", "id": pid})[0] == 200      # the last one works until a new link
    else:
        assert team.op(cfg, {"op": then, "id": pid})[0] == 200
    for c in codes:
        assert worktime.join_check(team.wt_log(cfg), {}, c, "900000009")[1] == "unknown"
    assert team.load(cfg)[other]["invite"] in invites(cfg)                                # the others are not touched


def test_a_new_invite_replaces_the_previous_one(tmp_path):
    cfg = cfg_for(tmp_path)
    pid = add(cfg, "Anna Paraugs TEST")
    a = team.load(cfg)[pid]["invite"]
    assert team.op(cfg, {"op": "invite", "id": pid})[0] == 200 and a not in invites(cfg)
    join(cfg, pid, "900000001")
    team.view(cfg)
    assert team.op(cfg, {"op": "edit", "id": pid, "name": "Anna Jauna TEST", "role": "worker"})[0] == 200
    assert team.load(cfg)[pid]["worktime_who"] == "900000001"


def test_a_link_changed_by_the_guard_closes_the_invite_too(tmp_path):
    """«Not me», a lost phone, «Sign out everywhere»: the invite lies in the same message as the link."""
    import page_guard
    cfg = cfg_for(tmp_path)
    pid, inbot = add(cfg, "Anna Paraugs TEST"), add(cfg, "Boris Paraugs TEST")
    code, code2 = team.load(cfg)[pid]["invite"], worktime.new_invite(team.wt_log(cfg), "Anna Paraugs TEST")[0]
    join(cfg, inbot, "900000001")
    team.view(cfg)
    g = page_guard.Guard(cfg)
    key = channels.people(cfg)[pid]["key"]
    assert g.rotate(pid, False)["key"] != key and g.rotate(inbot, True)
    assert not {code, code2} & set(invites(cfg)) and "invite" not in team.load(cfg)[pid]
    assert team.load(cfg)[inbot]["worktime_who"] == "900000001"           # who is in the bot stays there
    r = team.op(cfg, {"op": "link", "id": pid, "lang": "ru"})[1]
    assert team.load(cfg)[pid]["invite"] in r["message"]


def test_a_freed_name_does_not_close_somebody_elses_invite(tmp_path):
    cfg = cfg_for(tmp_path)
    a = add(cfg, "Anna Paraugs TEST")
    code = team.load(cfg)[a]["invite"]
    assert team.op(cfg, {"op": "edit", "id": a, "name": "Anna Jauna TEST", "role": "worker"})[0] == 200
    b = add(cfg, "Anna Paraugs TEST")
    assert team.op(cfg, {"op": "link", "id": b})[0] == 200
    assert invites(cfg)[code]["name"] == "Anna Jauna TEST"
    assert worktime.join_check(team.wt_log(cfg), {}, code, "900000001") == ("Anna Jauna TEST", "ok")


def test_the_old_button_changes_the_invite_as_well(tmp_path):
    cfg = cfg_for(tmp_path)
    pid = add(cfg, "Anna Paraugs TEST")
    code = team.load(cfg)[pid]["invite"]
    r = team.op(cfg, {"op": "newkey", "id": pid, "lang": "ru"})[1]
    assert code not in invites(cfg) and team.load(cfg)[pid]["invite"] in r["message"]


def test_a_link_is_one_qr_code_and_never_an_address_from_inside():
    pytest.importorskip("reportlab")                                   # optional: without it the message has no code
    msg = "1) https://t.me/fictional_test_bot?start=AbC123 (24 h)\n2) https://tasks.fictional.example/m?k=FICTIONAL-KEY-xxxxxxxx\n"
    q = team.qr_links({}, msg)
    assert [x["t"] for x in q] == ["page"] and q[0]["u"].startswith("https://tasks.fictional.example/m?k=")
    n = len(q[0]["m"])
    assert n >= 21 and all(len(r) == n and set(r) <= {"0", "1"} for r in q[0]["m"]) and q[0]["m"][0][:7] == "1111111"
    assert [x["t"] for x in team.qr_links({}, "https://t.me/fictional_test_bot?start=AbC123")] == ["tg"]
    assert team.qr_links({}, "http://127.0.0.1:8765/m?k=abc") == [] and team.qr_links({}, "") == []


def chat_cfg(tmp_path):
    """The chat's base of these tests lives in the test's own folder."""
    cfg = cfg_for(tmp_path)
    cfg["channels"]["chat"]["dir"] = str(tmp_path / "chat_home")
    import team_chat
    assert team_chat.home(cfg) == str(tmp_path / "chat_home")
    return cfg


def signals(cfg, pid):
    import team_chat
    return team_chat.push_count(cfg, pid)


def subscribe(cfg, pid):
    import time
    import team_chat
    con = team_chat._db(cfg)
    try:
        con.execute("INSERT OR REPLACE INTO push(ep,uid,p,a,ts) VALUES(?,?,?,?,?)", (f"https://push.example/{pid}", pid, "p", "a", time.time()))
    finally:
        con.close()
    assert signals(cfg, pid) == 1


@pytest.mark.parametrize("way", ["link", "newkey", "guard", "off", "close", "gone"])
def test_a_lost_phone_gets_no_more_notifications(tmp_path, way):
    import page_guard
    import passkey
    cfg = chat_cfg(tmp_path)
    pid, other = add(cfg, "Anna Paraugs TEST"), add(cfg, "Boris Paraugs TEST")
    subscribe(cfg, pid)
    subscribe(cfg, other)
    topic = {p: channels.people(cfg)[p]["topic"] for p in (pid, other)}
    pk = passkey.Passkeys(cfg)
    if way in ("link", "newkey"):
        assert team.op(cfg, {"op": way, "id": pid, "lang": "en"})[0] == 200
    elif way == "guard":
        assert page_guard.Guard(cfg).rotate(pid, True)
    elif way == "off":                                   # «the old device is off» — the manager's signed answer
        with pk.lock:
            st = pk.load()
            st["creds"][pid] = [{"id": "x", "dev": "TEST"}]
            st.setdefault("offs", {})[pid] = {"id": "abcd1234", "at": 0, "devs": []}
            pk.save(st)
        assert pk.off_decide("abcd1234", True) and pid not in pk.load()["creds"]
    else:
        getattr(pk, way)(pid)
    assert signals(cfg, pid) == 0 and signals(cfg, other) == 1
    now = {p: channels.people(cfg)[p]["topic"] for p in (pid, other)}
    assert now[pid] != topic[pid] and now[other] == topic[other]           # the ntfy app of the old phone hears nothing either


def test_the_planned_change_of_the_key_keeps_notifications(tmp_path):
    import page_guard
    cfg = chat_cfg(tmp_path)
    pid = add(cfg, "Anna Paraugs TEST")
    subscribe(cfg, pid)
    assert page_guard.Guard(cfg).rotate(pid, False)
    assert signals(cfg, pid) == 1


def test_no_chat_no_base_is_made(tmp_path):
    import team_chat
    cfg = chat_cfg(tmp_path)
    assert team_chat.push_drop(cfg, "nobody") == 0 and not os.path.exists(os.path.join(team_chat.home(cfg), "chat.db"))
