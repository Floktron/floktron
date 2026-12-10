# -*- coding: utf-8 -*-
"""«Team» on the manager's own page /m/team (0.88.1): the same operations as on the desk, for the manager only.
TEST · FICTIONAL — a fictional company and people; no network."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import team  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import make_cfg, serve  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def test_only_the_manager_opens_team_on_the_phone(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        st, body, _ = req("GET", "/m", "boss")
        assert st == 200 and b'href="/m/team"' in body
        assert b'href="/m/team"' not in req("GET", "/m", "head")[1]
        st, body, hdr = req("GET", "/m/team", "boss")
        page = body.decode()
        assert st == 200 and "/m/team/api" in page and "team-tx" in page and "nonce-" in hdr.get("Content-Security-Policy", "")
        for who in ("head", "lead1", "w1", "acc"):
            assert req("GET", "/m/team", who)[0] == 404 and req("POST", "/m/team/api", who, {"op": "add", "name": "X TEST"})[0] == 404
        assert req("GET", "/m/team/api", "boss")[0] == 403                    # the list — only with the key in the header
        assert req("POST", "/m/team/api", "boss", {"op": "add", "name": "New TEST"}, headers={"Origin": "https://evil.example"})[0] == 403
    finally:
        srv.shutdown()


def test_the_same_operations_as_on_the_desk(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    k = {"X-Floktron-Key": __import__("channels").people(cfg)["boss"]["key"]}
    try:
        st, body, _ = req("GET", "/m/team/api", "boss", headers={**k, "Cookie": ""})
        d = json.loads(body)
        assert st == 200 and d["ok"] and {p["id"] for p in d["people"]} >= {"boss", "w1"}
        st, body, _ = req("POST", "/m/team/api", "boss", {"op": "add", "name": "Workshop TEST (fictional)", "role": "worker"})
        d = json.loads(body)
        assert st == 200 and d["ok"] and "Workshop" in d["message"] and "/m" in d["message"] and d["id"] in team.load(cfg)
        pid = d["id"]
        st, body, _ = req("POST", "/m/team/api", "boss", {"op": "edit", "id": pid, "name": "Workshop TEST (fictional)", "note": "brakes"})
        assert st == 200 and team.load(cfg)[pid]["note"] == "brakes"
        assert json.loads(req("POST", "/m/team/api", "boss", {"op": "add", "name": "W"})[1])["error"] == "name"
        assert req("POST", "/m/team/api", "boss", {"op": "remove", "id": pid})[0] == 200 and pid not in team.load(cfg)
        with open(os.path.join(os.path.dirname(team.path(cfg)), "team.log"), encoding="utf-8") as f:
            assert "from the manager's page: add" in f.read()
    finally:
        srv.shutdown()


def test_the_switch_and_outside_without_sign_in_protection(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        assert req("GET", "/m/team", "boss", outside=True)[0] != 200          # from outside — first the sign-in protection
        assert req("POST", "/m/team/api", "boss", {"op": "add", "name": "New TEST"}, outside=True)[0] == 403
        assert "New TEST" not in json.dumps(team.load(cfg))
    finally:
        srv.shutdown()
    cfg["channels"]["web"]["team_phone"] = False
    srv, req = serve(cfg, monkeypatch)
    try:
        assert req("GET", "/m/team", "boss")[0] == 404 and b'href="/m/team"' not in req("GET", "/m", "boss")[1]
    finally:
        srv.shutdown()


def test_head_and_lead_open_their_own_groups(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        assert b'href="/m/nodes"' in req("GET", "/m", "lead1")[1] and b'href="/m/nodes"' in req("GET", "/m", "head")[1]
        assert b'href="/m/nodes"' not in req("GET", "/m", "boss")[1] and b'href="/m/nodes"' not in req("GET", "/m", "w1")[1]
        st, body, _ = req("GET", "/m/nodes", "lead1")
        assert st == 200 and "/m/nodes/api" in body.decode() and '"lead": true' in body.decode()
        for who in ("boss", "w1", "acc"):
            assert req("GET", "/m/nodes", who)[0] == 404
        assert req("GET", "/m/nodes/api", "lead1")[0] == 403                 # the list — only with the key in the header
        k = {"X-Floktron-Key": __import__("channels").people(cfg)["lead1"]["key"], "Cookie": ""}
        st, body, _ = req("GET", "/m/nodes/api", "lead1", headers=k)
        d = json.loads(body)
        assert st == 200 and d["lead"] and all(p["id"] != "boss" for p in d["people"])
        st, body, _ = req("POST", "/m/nodes/api", "lead1", {"op": "add", "name": "X TEST"})
        assert st == 403 and json.loads(body)["error"] == "rights"
        assert req("POST", "/m/nodes/api", "lead1", {"op": "node_add", "name": "Lead node TEST"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/nodes/api", "lead1", {"op": "node_add", "name": "Lead node TEST"}, outside=True)[0] == 403
    finally:
        srv.shutdown()
