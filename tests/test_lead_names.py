# -*- coding: utf-8 -*-
"""A head or a crew leader cannot take the name of a site or of a conversation with messages for a node of theirs: access
goes by the name. TEST · FICTIONAL."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import sites as ST  # noqa: E402
import team  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import make_cfg  # noqa: E402

SITE, CREW = "Secret house TEST", "Old crew TEST"


@pytest.fixture
def firm(tmp_path):
    C._REQ.memo = None
    c = make_cfg(tmp_path)
    TC.sync(c)
    ids = [team.op(c, {"op": "add", "lang": "en", "name": n, "role": r})[1]["id"]
           for n, r in (("Rita Vadone TEST", "lead"), ("Boris Paraugs TEST", "worker"))]
    return c, ids[0], ids[1]


def add(c, who, name):
    return team.lead_op(c, who, {"op": "node_add", "name": name, "kind": "crew", "people": []})


def rename(c, who, old, new):
    return team.lead_op(c, who, {"op": "node_set", "name": old, "new": new})


@pytest.mark.parametrize("name", [SITE, SITE.upper(), f"  {SITE} "])
def test_the_name_of_a_site_is_not_for_a_lead(firm, name):
    c, lead, _ = firm
    sid, _err = ST.create(c, "boss", SITE, "")
    assert add(c, lead, name) == (400, {"ok": False, "error": "node_same"})
    assert add(c, lead, "Mine TEST")[0] == 200
    assert rename(c, lead, "Mine TEST", name) == (400, {"ok": False, "error": "node_same"})
    assert not ST.can_view(c, lead, ST.site(c, sid))


def test_a_site_in_the_archive_keeps_its_name(firm):
    c, lead, _ = firm
    sid, _err = ST.create(c, "boss", SITE, "")
    con = ST._db(c) if hasattr(ST, "_db") else TC._db(c)
    con.execute("UPDATE site SET arch=1 WHERE id=?", (sid,))
    con.commit()
    con.close()
    assert not any(x["id"] == sid for x in ST.sites(c)) and add(c, lead, SITE)[0] == 400


def test_an_old_conversation_does_not_open_by_its_name(firm):
    c, lead, worker = firm
    team.op(c, {"op": "node_add", "name": CREW, "kind": "crew", "people": [{"id": worker}]})
    TC.sync(c)
    cid = ST.cid_of(CREW)
    TC.post(c, worker, cid, "secret words TEST")
    for op in ("crew_archive", "crew_purge"):
        assert team.op(c, {"op": op, "team": CREW})[0] == 200
    TC.sync(c)
    assert add(c, lead, CREW)[0] == 400 and add(c, lead, CREW.lower())[0] == 400
    assert add(c, lead, "Mine TEST")[0] == 200 and rename(c, lead, "Mine TEST", CREW)[0] == 400
    TC.sync(c)
    assert not TC.can_see(c, lead, TC.conv(c, cid))
    assert team.op(c, {"op": "node_add", "name": CREW, "kind": "crew", "people": []})[0] == 200        # the manager can


def test_a_lead_still_makes_and_renames_their_own(firm):
    c, lead, _ = firm
    assert add(c, lead, "Mine TEST")[0] == 200
    TC.sync(c)
    TC.post(c, lead, ST.cid_of("Mine TEST"), "hello TEST")
    assert rename(c, lead, "Mine TEST", "MINE test")[0] == 200            # only the letters' size
    assert rename(c, lead, "MINE test", "Ours TEST")[0] == 200
    assert add(c, lead, "x") == (400, {"ok": False, "error": "node_name"})


def test_a_database_that_does_not_open_means_no(firm, monkeypatch):
    c, lead, _ = firm
    monkeypatch.setattr(TC, "team_has_messages", lambda *a: 1 / 0)
    assert add(c, lead, "Mine TEST")[0] == 400
