# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — a site is a node of the team (0.99.90): sites are shown among the nodes of «👥 Team», a node of the
kind «site» gets its passport at once, the sites page and the page of one site are laid out in tiles. No network."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import sites as ST  # noqa: E402
import team  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import make_cfg  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def nodes(cfg):
    return {n["name"]: n for n in team.view(cfg)["nodes"]}


def test_a_site_without_a_node_is_shown_as_a_node(cfg):
    sid, err = ST.create(cfg, "boss", "House on Park 12 TEST", "")
    vid, _ = ST.create(cfg, "boss", "Van TEST", "", "vehicle", "T-1", "Fictional 100")
    assert sid and vid
    N = nodes(cfg)
    n = N["House on Park 12 TEST"]
    assert n["kind"] == "site" and n["site"] == sid and n["sname"] == "House on Park 12 TEST" and n["members"] == [] and not n["made"]
    assert "Van TEST" not in N                                           # a vehicle is not a node
    assert "site" not in N["Site TEST"]                                  # a crew without a site keeps its look
    assert not os.path.exists(team.path(cfg)) or "House on Park" not in open(team.path(cfg), encoding="utf-8").read()   # shown, not written


def test_a_site_whose_conversation_has_another_name(cfg):
    sid, _ = ST.create(cfg, "boss", "Export TEST", "Site TEST")
    n = nodes(cfg)["Site TEST"]
    assert n["site"] == sid and n["sname"] == "Export TEST" and {m["id"] for m in n["members"]} == {"lead1", "w1"}


def test_people_join_a_site_node_and_it_can_be_closed(cfg):
    sid, _ = ST.create(cfg, "boss", "House TEST", "")
    assert team.op(cfg, {"op": "add", "lang": "en", "name": "Boris Paraugs TEST", "role": "worker"})[0] == 200
    st, r = team.op(cfg, {"op": "node_join", "name": "House TEST", "people": [{"id": "boris"}]})
    assert st == 200 and r["n"] == 1
    n = nodes(cfg)["House TEST"]
    assert n["made"] and n["kind"] == "site" and [m["id"] for m in n["members"]] == ["boris"]
    C._REQ.memo = None
    assert ST.can_view(cfg, "boris", ST.site(cfg, sid))
    sid2, _ = ST.create(cfg, "boss", "Empty TEST", "")
    assert team.op(cfg, {"op": "crew_archive", "team": "Empty TEST"})[0] == 200
    assert "Empty TEST" not in nodes(cfg) and ST.site(cfg, sid2)          # the node is closed, the site and its passport stay


def test_a_new_site_node_gets_its_passport(cfg):
    st, r = team.op(cfg, {"op": "node_add", "name": "Brīvības 12 TEST", "kind": "site", "people": []})
    assert st == 200
    S = [s for s in ST.sites(cfg) if s["team"] == "Brīvības 12 TEST"]
    assert len(S) == 1 and not ST.is_veh(S[0])
    assert nodes(cfg)["Brīvības 12 TEST"]["site"] == S[0]["id"]
    assert team.op(cfg, {"op": "node_add", "name": "Office TEST", "kind": "office", "people": []})[0] == 200
    assert not [s for s in ST.sites(cfg) if s["team"] == "Office TEST"]   # only the kind «site»
    st, r = team.op(cfg, {"op": "node_set", "name": "Brīvības 12 TEST", "new": "Other TEST"})
    assert st == 400 and r["error"] == "node_site"                       # the conversation and the passport are tied to the name
    assert team.op(cfg, {"op": "node_set", "name": "Brīvības 12 TEST", "kind": "site", "head": ""})[0] == 200


def test_sites_page_in_tiles(cfg):
    ST.create(cfg, "boss", "House TEST", "")
    P = C.people(cfg)
    page = ST.page_list(cfg, dict(P["boss"], id="boss"))
    assert 'href="/m/team?new=site"' in page and "🏗 New site" in page and "🚗 Vehicle" in page
    assert 'name="kind" value="vehicle"' in page and 'id="nk"' not in page and "House TEST" in page
    head = ST.page_list(cfg, dict(P["head"], id="head"))
    assert 'id="nk"' in head and "/m/team?new=site" not in head            # a head has no «Team» page — the form as before


def test_site_page_in_tiles(cfg):
    sid, _ = ST.create(cfg, "boss", "House TEST", "Site TEST")
    ST.add_entry(cfg, "lead1", sid, {"tag": "sewer", "text": "Storm drain TEST", "date": "2026-12-09"})
    P = C.people(cfg)
    page = ST.page_site(cfg, dict(P["boss"], id="boss"), ST.site(cfg, sid))
    assert 'class="ob2"' in page and 'class="card oh"' in page and 'data-open="pnew"' in page and 'id="pnew"' in page
    assert all(x in page for x in ("📌 New entry", "🖨 Print", "⚙️ Managing the site", "Storm drain TEST"))
    assert page.index("⚙️ Managing the site") > page.index('id="pnew"') and 'id="pnew" open' not in page
    w = ST.page_site(cfg, dict(P["w1"], id="w1"), ST.site(cfg, sid))
    assert "⚙️ Managing the site" not in w and "Storm drain TEST" in w and "📌 New entry" in w


def test_team_script_knows_the_site(cfg):
    assert "wizard('site')" in team.JS and "n.sname||n.name" in team.JS and "/m/site/o?id=" in team.JS
    for lang in ("en", "lv", "ru"):
        assert "node_site" in team.ND_ERR[lang] and team.ND[lang]["pasp"]
        assert all(ST.TEXT[lang][k] for k in ("t_new", "t_veh", "q_new", "ctl_h", "ctl_hv", "w_site"))


def test_work_time_of_the_manager_is_switched_in_team_like_everyone_s(cfg):
    """0.99.90: a person written in config.yaml (the manager) gets the same switch — kept in team.json, config.yaml untouched."""
    import worktime as wt
    boss = lambda: C.ccfg(cfg)["people"]["boss"]  # noqa: E731
    was = bool(boss().get("time"))
    st, r = team.op(cfg, {"op": "time_own", "id": "boss", "on": not was})
    assert st == 200 and r["ok"] and bool(boss().get("time")) is (not was)
    assert [p for p in team.view(cfg)["people"] if p["id"] == "boss"][0]["time"] is (not was)
    assert team.op(cfg, {"op": "time_own", "id": "boss", "on": was})[0] == 200 and bool(boss().get("time")) is was
    team.op(cfg, {"op": "node_add", "name": "Office T TEST", "kind": "office"})          # another save keeps the switch
    assert team.time_own_load(cfg) == {"boss": was}
    assert team.op(cfg, {"op": "time_own", "id": "boss", "on": "yes"})[0] == 400         # only true / false
    assert team.op(cfg, {"op": "time_own", "id": "nobody", "on": True})[0] == 404
    base = {"_path": cfg["_path"], "telegram": dict(cfg.get("telegram") or {}, manager_chat_ids=[999]), "worktime": {"enabled": True},
            "channels": {"enabled": True, "people": {"boss": {"name": "Anna TEST", "manager": True, "time": True}}}}
    team.op(cfg, {"op": "time_own", "id": "boss", "on": False})
    assert wt.untracked(base, "") == {"999"}                                             # switched off in «Team» → no bot buttons
    team.op(cfg, {"op": "time_own", "id": "boss", "on": True})
    assert wt.untracked(base, "") == set()
    assert "time_own" in team.JS and "t_on" in team.ND["ru"]


def test_added_people_connect_without_stumbling(cfg, monkeypatch):
    """0.99.90: an old link with no device is renewed for the message; the manager's rename wins over «About me»;
    «reports to» lists only those who have come in."""
    import time
    import about_me
    import passkey as PK
    st, r = team.op(cfg, {"op": "add", "name": "Viktors Paraugs TEST", "role": "worker", "time": True})
    assert st == 200, r
    pid = r["id"]
    old = C.people(cfg)[pid]["key"]
    assert old in r["message"]
    assert old in team.op(cfg, {"op": "message", "id": pid})[1]["message"]              # a fresh link stays
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 25 * 3600)                       # a day later, no phone added
    assert PK.Passkeys(cfg).invite_over(C.people(cfg)[pid])
    msg = team.op(cfg, {"op": "message", "id": pid})[1]["message"]
    new = C.people(cfg)[pid]["key"]
    assert new != old and new in msg and old not in msg and not PK.Passkeys(cfg).invite_over(C.people(cfg)[pid])
    monkeypatch.setattr(time, "time", real)
    assert about_me.save(cfg, pid, {"name": "Viktors Vecais TEST"})[0] == 200             # the person wrote a name themselves
    assert C.ccfg(cfg)["people"][pid]["name"] == "Viktors Vecais TEST"
    me = [p for p in team.view(cfg)["people"] if p["id"] == pid][0]
    assert me["on"] is False                                                            # added, not yet come in
    d = {"op": "edit", "id": pid, "name": "Viktors Jaunais TEST", "role": "worker", "time": True, "reports_to": me["reports_to"]}
    assert team.op(cfg, d)[0] == 200
    assert C.ccfg(cfg)["people"][pid]["name"] == "Viktors Jaunais TEST"                   # the manager's rename is what everyone sees
    assert [p for p in team.view(cfg)["people"] if p["role"] == "boss"][0]["on"] is True
    assert "p.on||(P&&P.reports_to===p.id)" in team.JS
