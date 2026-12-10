# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — server test build «🧩 Nodes» in «👥 Team» (scripts/team.py): a node made in 3 steps from people already
accepted, one person on several nodes, no new invite, the manager takes a person off, the person leaves themselves,
the node's conversation in the team chat appears at once, no mail on the installation is not a failed letter."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import channels  # noqa: E402
import team  # noqa: E402
import team_chat  # noqa: E402


def cfg_for(tmp):
    return {"_path": str(tmp / "config.yaml"), "telegram": {"data_dir": str(tmp), "bot_username": "FictionalTestBot"},
            "channels": {"enabled": True, "web": {"public_url": "https://tasks.fictional.example"}, "chat": {"enabled": True},
                         "people": {"manager": {"name": "Vadītājs TEST", "manager": True, "chat": True, "role": "boss"},
                                    "site1": {"name": "Jānis TEST", "chat": True, "role": "lead", "reports_to": "manager", "team": "Crew TEST"}}}}


def two(cfg):
    for n in ("Anna Paraugs TEST", "Boris Paraugs TEST"):
        assert team.op(cfg, {"op": "add", "lang": "ru", "name": n, "role": "worker", "email": "x@fictional.example"})[0] == 200
    return team.load(cfg)


def test_node_add_three_steps_no_invite(tmp_path):
    cfg = cfg_for(tmp_path)
    two(cfg)
    inv = {k: v.get("invite") for k, v in team.load(cfg).items()}
    st, r = team.op(cfg, {"op": "node_add", "name": "Brīvības 12 TEST", "kind": "site", "head": "anna",
                          "people": [{"id": "anna", "pos": "старший"}, {"id": "boris"}, {"id": "manager"}]})
    assert st == 200 and r["n"] == 2
    m = team.load(cfg)
    assert m["anna"]["team"] == "Brīvības 12 TEST" and m["boris"]["team"] == "Brīvības 12 TEST"
    assert {k: v.get("invite") for k, v in m.items()} == inv               # no new invite
    n = [x for x in team.view(cfg)["nodes"] if x["name"] == "Brīvības 12 TEST"][0]
    assert n["kind"] == "site" and n["head"] == "anna" and {x["id"] for x in n["members"]} == {"anna", "boris"}
    assert [x["pos"] for x in n["members"] if x["id"] == "anna"] == ["старший"]
    assert team.op(cfg, {"op": "node_add", "name": "brīvības 12 test", "kind": "site"})[1]["error"] == "node_same"
    assert team.op(cfg, {"op": "node_add", "name": "x", "kind": "site"})[1]["error"] == "node_name"


def test_empty_node_has_its_conversation_at_once(tmp_path):
    cfg = cfg_for(tmp_path)
    assert team.op(cfg, {"op": "node_add", "name": "Office TEST", "kind": "office", "people": []})[0] == 200
    team_chat.sync(cfg)
    titles = [x["title"] for x in team_chat.list_for(cfg, "manager")]
    assert any("Office TEST" in t for t in titles)


def test_one_person_several_nodes_sees_both_conversations(tmp_path):
    cfg = cfg_for(tmp_path)
    two(cfg)
    team.op(cfg, {"op": "node_add", "name": "Site A TEST", "kind": "site", "people": [{"id": "anna"}]})
    team.op(cfg, {"op": "node_add", "name": "Site B TEST", "kind": "site", "people": [{"id": "boris"}]})
    st, r = team.op(cfg, {"op": "node_join", "name": "Site B TEST", "people": [{"id": "anna", "pos": "мастер"}]})
    assert st == 200 and r["n"] == 1
    m = team.load(cfg)
    assert m["anna"]["team"] == "Site A TEST" and m["anna"]["also"] == ["Site B TEST"]
    assert team_chat.people(cfg)["anna"]["also"] == ["Site B TEST"]
    channels._REQ.memo = None
    titles = " ".join(x["title"] for x in team_chat.list_for(cfg, "anna"))
    assert "Site A TEST" in titles and "Site B TEST" in titles
    titles_b = " ".join(x["title"] for x in team_chat.list_for(cfg, "boris"))
    assert "Site B TEST" in titles_b and "Site A TEST" not in titles_b
    assert team_chat.near(cfg, "anna", "boris")                       # the same node — a task may be given
    # the config person is not changed by the desk
    assert team.op(cfg, {"op": "node_join", "name": "Site B TEST", "people": [{"id": "site1"}]})[1]["skip"] == ["site1"]


def test_manager_takes_off_and_the_next_node_becomes_own(tmp_path):
    cfg = cfg_for(tmp_path)
    two(cfg)
    team.op(cfg, {"op": "node_add", "name": "Site A TEST", "kind": "site", "head": "anna", "people": [{"id": "anna"}]})
    team.op(cfg, {"op": "node_add", "name": "Site B TEST", "kind": "crew", "people": [{"id": "anna"}]})
    assert team.op(cfg, {"op": "node_leave", "name": "Site A TEST", "id": "anna"})[0] == 200
    m = team.load(cfg)["anna"]
    assert m["team"] == "Site B TEST" and "also" not in m
    assert [x for x in team.view(cfg)["nodes"] if x["name"] == "Site A TEST"][0]["head"] == ""
    assert team.op(cfg, {"op": "node_leave", "name": "Site A TEST", "id": "anna"})[1]["error"] == "no_crew"


def test_person_leaves_themselves_and_can_be_added_back(tmp_path):
    cfg = cfg_for(tmp_path)
    two(cfg)
    team.op(cfg, {"op": "node_add", "name": "Site A TEST", "kind": "site", "people": [{"id": "anna"}, {"id": "boris"}]})
    channels._REQ.memo = None
    team_chat.sync(cfg)                                   # the node's conversation appears when the chat is next opened
    cv = team_chat.conv(cfg, "t-" + team_chat._h("team|Site A TEST"))
    assert team_chat.can_leave(cfg, "anna", cv) and not team_chat.can_leave(cfg, "manager", cv)
    assert team_chat.can_leave(cfg, "site1", team_chat.conv(cfg, "t-" + team_chat._h("team|Crew TEST"))) is False   # config.yaml person
    assert team.leave_self(cfg, "anna", "Site A TEST")[0] == 200
    assert "team" not in team.load(cfg)["anna"]
    channels._REQ.memo = None
    assert not team_chat.can_see(cfg, "anna", cv)
    assert team.leave_self(cfg, "anna", "Site A TEST")[0] == 404
    assert team.op(cfg, {"op": "node_join", "name": "Site A TEST", "people": [{"id": "anna"}]})[1]["n"] == 1   # back, no invite


def test_close_node_keeps_other_nodes_and_comes_back(tmp_path):
    cfg = cfg_for(tmp_path)
    two(cfg)
    team.op(cfg, {"op": "node_add", "name": "Site A TEST", "kind": "site", "head": "anna", "people": [{"id": "anna"}]})
    team.op(cfg, {"op": "node_add", "name": "Site B TEST", "kind": "dept", "people": [{"id": "anna"}, {"id": "boris"}]})
    assert team.op(cfg, {"op": "crew_archive", "team": "Site B TEST"})[0] == 200
    m = team.load(cfg)
    assert m["anna"]["team"] == "Site A TEST" and "also" not in m["anna"] and "team" not in m["boris"]
    assert "Site B TEST" not in {x["name"] for x in team.view(cfg)["nodes"]}
    assert team.op(cfg, {"op": "crew_restore", "team": "Site B TEST"})[1]["back"] == 2
    m = team.load(cfg)
    assert m["anna"]["also"] == ["Site B TEST"] and m["boris"]["team"] == "Site B TEST"
    n = [x for x in team.view(cfg)["nodes"] if x["name"] == "Site B TEST"][0]
    assert n["kind"] == "dept"                                          # the node record came back too
    # an empty node is closed straight away
    team.op(cfg, {"op": "node_add", "name": "Empty TEST", "kind": "office", "people": []})
    assert team.op(cfg, {"op": "crew_archive", "team": "Empty TEST"})[0] == 200


def test_no_mail_is_not_a_failed_letter(tmp_path):
    cfg = cfg_for(tmp_path)
    team.OUTBOX = None
    try:
        st, r = team.op(cfg, {"op": "add", "lang": "ru", "name": "Clara Paraugs TEST", "role": "worker", "email": "c@fictional.example"})
        assert st == 200 and "mail" not in r                               # no letter tried
        assert not (team.load(cfg)["clara"].get("email_chk") or {})
        p = [x for x in team.view(cfg)["people"] if x["id"] == "clara"][0]
        assert p["mail_st"] == "off"
        assert team.op(cfg, {"op": "confirm_mail", "id": "clara"})[1]["error"] == "no_mail"
    finally:
        team.OUTBOX = None


def test_page_has_the_nodes_tab_and_texts():
    js = team.JS
    for k in ("op:'node_add'", "op:'node_join'", "op:'node_leave'", "op:'node_pos'", "function wizard(", "function nodesView("):
        assert k in js
    for lang in ("ru", "lv", "en"):
        t = team.TX[lang]
        assert t["nd"]["new_node"] and t["err"]["node_same"] and t["err"]["no_mail"] and t["mst"]["off"]


def lead_setup(cfg):
    assert team.op(cfg, {"op": "add", "lang": "ru", "name": "Lauris Brigadieris TEST", "role": "lead", "reports_to": "manager"})[0] == 200
    lid = [k for k, v in team.load(cfg).items() if v["name"].startswith("Lauris")][0]
    for n, boss in (("Anna Paraugs TEST", lid), ("Boris Paraugs TEST", "manager")):
        assert team.op(cfg, {"op": "add", "lang": "ru", "name": n, "role": "worker", "reports_to": boss})[0] == 200
    return lid


def test_lead_makes_a_node_only_with_own_people(tmp_path):
    cfg = cfg_for(tmp_path)
    lid = lead_setup(cfg)
    assert team.is_lead(team._all_people(cfg)[lid]) and not team.is_lead({"manager": True, "role": "head"})
    v = team.lead_view(cfg, lid)
    assert {p["id"] for p in v["people"]} == {lid, "anna"} and v["nodes"] == []          # Boris is not theirs
    st, r = team.lead_op(cfg, lid, {"op": "node_add", "name": "Lauris site TEST", "kind": "site",
                                     "people": [{"id": "anna"}, {"id": "boris"}, {"id": "manager"}]})
    assert st == 200 and r["n"] == 2                                                     # the lead + Anna, Boris left out
    m = team.load(cfg)
    assert m["anna"]["team"] == "Lauris site TEST" and m["boris"].get("team") != "Lauris site TEST"
    n = team.lead_view(cfg, lid)["nodes"][0]
    assert n["head"] == lid and n["by"] == lid and {x["id"] for x in n["members"]} == {lid, "anna"}
    # their own node: take Anna out and back; Boris — no
    assert team.lead_op(cfg, lid, {"op": "node_leave", "name": "Lauris site TEST", "id": "anna"})[0] == 200
    assert team.lead_op(cfg, lid, {"op": "node_join", "name": "Lauris site TEST", "people": [{"id": "anna"}]})[1]["n"] == 1
    assert team.lead_op(cfg, lid, {"op": "node_pos", "name": "Lauris site TEST", "id": "boris", "pos": "x"})[1]["error"] == "rights"
    assert team.lead_op(cfg, lid, {"op": "node_set", "name": "Lauris site TEST", "head": "boris"})[1]["error"] == "rights"


def test_lead_cannot_touch_other_nodes_or_people_ops(tmp_path):
    cfg = cfg_for(tmp_path)
    lid = lead_setup(cfg)
    team.op(cfg, {"op": "node_add", "name": "Manager node TEST", "kind": "office", "people": [{"id": "anna"}]})
    for d in ({"op": "node_leave", "name": "Manager node TEST", "id": "anna"},
              {"op": "node_join", "name": "Manager node TEST", "people": [{"id": lid}]},
              {"op": "crew_archive", "team": "Manager node TEST"}, {"op": "add", "name": "X TEST"}, {"op": "archive", "id": "anna"}):
        st, r = team.lead_op(cfg, lid, d)
        assert st == 403 and r["error"] == "rights", d
    assert team.load(cfg)["anna"]["team"] == "Manager node TEST"
    assert team.lead_op(cfg, "anna", {"op": "node_add", "name": "Worker node TEST", "kind": "crew"})[1]["error"] == "rights"
    assert team.lead_http(cfg, "anna", "GET")[0] == 403


def test_chat_only_person_and_full_name_rule(tmp_path):
    """«Team chat only»: no bot invite, no hours, a nickname passes; with hours on — a name and a surname."""
    cfg = cfg_for(tmp_path)
    st, r = team.op(cfg, {"op": "add", "name": "nick77", "chat_only": True, "time": True}, "en")
    assert st == 200, r
    m = team.load(cfg)[r["id"]]
    assert m.get("chat_only") is True and not m.get("time") and "invite" not in m
    assert "t.me/" not in r["message"] and "tasks.fictional.example" in r["message"]
    st, r2 = team.op(cfg, {"op": "add", "name": "solo", "time": True}, "en")
    assert st == 400 and r2["error"] == "full_name"
    st, r3 = team.op(cfg, {"op": "add", "name": "Janis Berzins", "time": True}, "en")
    assert st == 200 and team.load(cfg)[r3["id"]].get("invite") and "t.me/FictionalTestBot" in r3["message"]
    st, r4 = team.op(cfg, {"op": "edit", "id": r["id"], "name": "nick77", "time": True}, "en")       # hours on a nickname: refused
    assert st == 400 and r4["error"] == "full_name"
    st, r5 = team.op(cfg, {"op": "edit", "id": r["id"], "name": "Nick Seven", "time": True}, "en")
    assert st == 200 and "chat_only" not in team.load(cfg)[r["id"]]


def test_node_rename_keeps_people_head_and_conversation(tmp_path):
    import sqlite3
    import team_chat as TC
    cfg = cfg_for(tmp_path)
    ids = sorted(k for k in two(cfg))
    a, b = ids[0], ids[1]
    assert team.op(cfg, {"op": "node_add", "name": "Old TEST", "kind": "crew", "head": a, "people": [{"id": a, "pos": "x"}, {"id": b}]})[0] == 200
    assert team.op(cfg, {"op": "node_add", "name": "Other TEST", "kind": "site", "people": [{"id": b}]})[0] == 200
    TC.sync(cfg)
    old, new = "t-" + TC._h("team|Old TEST"), "t-" + TC._h("team|New TEST")
    con = TC._db(cfg)
    con.execute("INSERT INTO msg(conv, uid, ts, text) VALUES(?,?,?,?)", (old, a, 1.0, "hello TEST"))
    con.commit()
    con.close()
    assert team.op(cfg, {"op": "node_set", "name": "Old TEST", "new": "Other TEST"})[1]["error"] == "node_same"
    st, r = team.op(cfg, {"op": "node_set", "name": "Old TEST", "new": "New TEST"})
    assert st == 200 and r["name"] == "New TEST", r
    nodes, mine = team.nodes_load(cfg), team.load(cfg)
    assert "Old TEST" not in nodes and nodes["New TEST"]["head"] == a and nodes["New TEST"]["pos"] == {a: "x"}
    assert team.memberships(mine[a]) == ["New TEST"] and set(team.memberships(mine[b])) == {"New TEST", "Other TEST"}
    TC.sync(cfg)
    con = TC._db(cfg)
    assert con.execute("SELECT count(*) FROM msg WHERE conv=?", (new,)).fetchone()[0] == 1
    assert not con.execute("SELECT 1 FROM conv WHERE id=?", (old,)).fetchone()
    assert con.execute("SELECT title FROM conv WHERE id=?", (new,)).fetchone()[0] == "New TEST"
    con.close()
    assert team.op(cfg, {"op": "node_set", "name": "New TEST", "head": b})[0] == 200          # the lead: anyone of the node
    assert team.nodes_load(cfg)["New TEST"]["head"] == b


def test_added_person_gets_a_starting_point_in_the_team_chat(tmp_path):
    import os
    import sqlite3
    import time
    cfg = cfg_for(tmp_path)
    team_chat.sync(cfg)
    con = sqlite3.connect(os.path.join(team_chat.home(cfg), "chat.db"))
    for _ in range(3):
        con.execute("INSERT INTO msg(conv,uid,ts,text) VALUES(?,?,?,?)", ("all", "manager", time.time(), "TEST"))
    con.commit()
    two(cfg)
    un = {x["id"]: x["unread"] for x in team_chat.list_for(cfg, "anna")}
    assert un["all"] == 0 and {x["id"]: x["unread"] for x in team_chat.list_for(cfg, "site1")}["all"] == 3
