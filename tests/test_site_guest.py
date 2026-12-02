# -*- coding: utf-8 -*-
"""Sites — a guest of one vehicle (0.87): a workshop signs in like everyone and sees only the passport of that vehicle.
TEST · FICTIONAL — a fictional company, people, workshop and vehicle; no network."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sites as ST  # noqa: E402
import team  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import TEAM, make_cfg, serve  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    team.save(c, {"ws": {"name": "Workshop TEST (fictional)", "role": "worker", "reports_to": "boss"},
                  "busy": {"name": "Busy TEST (fictional)", "role": "worker", "team": TEAM, "reports_to": "lead1"}})
    TC.sync(c)
    return c


@pytest.fixture
def vid(cfg):
    v, err = ST.create(cfg, "boss", "Van TEST", TEAM, "vehicle", "TEST-001", "Fictional Cargo 2.0")
    assert v and not err
    return v


def test_only_the_manager_makes_a_guest_and_only_of_a_vehicle(cfg, vid):
    house, _ = ST.create(cfg, "boss", "House TEST 12", "Warehouse TEST")
    assert ST.guest_set(cfg, "lead1", vid, "ws", True)                       # a crew leader does not
    assert ST.guest_set(cfg, "boss", house, "ws", True)                      # a building site has no guests
    assert "team" in ST.guest_set(cfg, "boss", vid, "busy", True)            # a member of the company is not a guest
    assert "config.yaml" in ST.guest_set(cfg, "boss", vid, "w1", True)
    assert not TC.is_guest(TC.people(cfg)["ws"])
    assert ST.guest_set(cfg, "boss", vid, "ws", True) == ""
    P = TC.people(cfg)
    assert TC.is_guest(P["ws"]) and P["ws"]["guest"] == [vid] and ST.guests(cfg, ST.site(cfg, vid)) == ["ws"]
    assert TC.role_label(cfg, P["ws"]) == "Guest · workshop"


def test_a_guest_sees_the_passport_of_that_vehicle_and_nothing_else(cfg, vid):
    other, _ = ST.create(cfg, "boss", "Truck TEST", "Warehouse TEST", "vehicle", "TEST-002", "")
    ST.guest_set(cfg, "boss", vid, "ws", True)
    P, s = TC.people(cfg), ST.site(cfg, vid)
    assert ST.can_view(cfg, "ws", s) and not ST.can_view(cfg, "ws", ST.site(cfg, other))
    assert not ST.can_write(cfg, "ws", s) and not ST.can_conv(cfg, "ws", s)
    assert ST.months(cfg, "ws", s) == [] and ST.archive(cfg, "ws", s) == []
    assert ST.pin(cfg, "ws", vid, 1, "other", "")[0] is None
    rid, err = ST.add_entry(cfg, "ws", vid, {"text": "Brake pads replaced, front axle", "tag": "other", "date": "2026-12-01"})
    assert rid and not err and ST.entries(cfg, vid)[0]["state"] == "prop"      # a guest proposes, the company confirms
    # the team chat: private messages with the manager only
    assert TC.can_dm(cfg, "ws", "boss", P) and not TC.can_dm(cfg, "ws", "w1", P) and not TC.can_dm(cfg, "w1", "ws", P)
    for cv in TC.convs(cfg) if hasattr(TC, "convs") else []:
        assert cv["kind"] == "dm" or not TC.can_see(cfg, "ws", cv, P)
    assert not TC.can_see(cfg, "ws", {"kind": "all", "team": "", "a": "", "b": ""}, P)
    assert not TC.can_see(cfg, "ws", {"kind": "team", "team": TEAM, "a": "", "b": ""}, P)
    assert "ws" not in TC.members(cfg, {"kind": "all", "team": "", "a": "", "b": ""})
    # taken off the last vehicle the person stays a guest — never a member who sees «Whole team»
    assert ST.guest_set(cfg, "boss", vid, "ws", False) == ""
    P = TC.people(cfg)
    assert TC.is_guest(P["ws"]) and P["ws"]["guest"] == [] and not ST.can_view(cfg, "ws", s)
    assert not TC.can_see(cfg, "ws", {"kind": "all", "team": "", "a": "", "b": ""}, P)


def test_the_pages_of_a_guest(cfg, vid, monkeypatch):
    ST.guest_set(cfg, "boss", vid, "ws", True)
    srv, req = serve(cfg, monkeypatch)
    try:
        st, body, _ = req("GET", "/m", "ws")
        assert st == 200 and b"url=/m/site" in body and b"Tasks" not in body
        st, body, _ = req("GET", f"/m/site/o?id={vid}", "ws")
        page = body.decode()
        assert st == 200 and "Van TEST" in page and "Guest (a workshop)" not in page and "/m/site/a?" not in page
        assert req("GET", f"/m/site/a?id={vid}", "ws")[0] == 404
        st, body, _ = req("GET", "/m/chat", "ws")
        chat = body.decode()
        assert st == 200 and "Whole team" not in chat and TEAM not in chat and "Pēteris" not in chat and "Olga" not in chat
        assert req("GET", "/m/invoices", "ws")[0] == 404 and req("GET", "/m/partners", "ws")[0] == 404
        assert req("POST", "/m/api", "ws", {"op": "x"})[0] == 404
        assert req("POST", "/m/site/api", "ws", {"op": "guest_add", "sid": vid, "who": "ws"})[0] == 400
        st, body, _ = req("GET", f"/m/site/o?id={vid}", "boss")
        assert st == 200 and "Guest (a workshop)" in body.decode() and "Workshop TEST (fictional)" in body.decode()
        assert req("POST", "/m/site/api", "boss", {"op": "guest_del", "sid": vid, "who": "ws"})[0] == 200
        assert req("GET", f"/m/site/o?id={vid}", "ws")[0] == 404
    finally:
        srv.shutdown()
