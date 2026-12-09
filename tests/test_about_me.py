# -*- coding: utf-8 -*-
"""«👤 About me» (scripts/about_me.py): every person fills in a few lines about themselves on /m/me; the others see them in
the team chat list and the manager in «Team». TEST · FICTIONAL — a fictional company and people; no network."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import about_me  # noqa: E402
import team  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import make_cfg, serve  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def test_save_checks_and_clears(cfg):
    assert about_me.save(cfg, "w1", {"call": "Jānis", "title": "Flīzētājs", "phone": "+371 2000 0000", "about": "x" * 500})[0] == 200
    p = about_me.get(cfg, "w1")
    assert p["call"] == "Jānis" and len(p["about"]) == 300 and p["email"] == ""
    assert about_me.save(cfg, "w1", {"phone": "<script>"})[1]["error"] == "phone"
    assert about_me.save(cfg, "w1", {"email": "no-at.example"})[1]["error"] == "email"
    assert about_me.save(cfg, "w1", {})[0] == 200 and "w1" not in about_me._read(cfg)


def test_every_person_has_the_page_and_only_writes_about_themselves(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        for who in ("boss", "w1"):
            assert b'href="/m/me"' in req("GET", "/m", who)[1]
            st, body, _ = req("GET", "/m/me", who)
            assert st == 200 and 'id="pf"' in body.decode()
        st, body, _ = req("POST", "/m/me", "boss", {"call": "Sergej", "title": "Vadītājs TEST", "phone": "+371 2111 1111", "id": "w1"})
        assert st == 200 and json.loads(body)["ok"]
        assert about_me.get(cfg, "boss")["call"] == "Sergej" and about_me.get(cfg, "w1")["call"] == ""      # «id» is ignored
        assert req("POST", "/m/me", "boss", {"call": "X"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/me", "boss", {"call": "X"}, outside=True)[0] == 403
        assert about_me.get(cfg, "boss")["call"] == "Sergej"
        page = req("GET", "/m/chat", "w1")[1].decode()
        assert "Vadītājs TEST" in page and "+371 2111 1111" in page                        # the others see it
        boss = [p for p in team.view(cfg)["people"] if p["id"] == "boss"][0]
        assert boss["about"]["title"] == "Vadītājs TEST"
    finally:
        srv.shutdown()


def test_own_name_is_the_name_everyone_sees(cfg, monkeypatch):
    import channels as C
    book = C.people(cfg)["boss"]["name"]
    assert about_me.save(cfg, "boss", {"name": "Sergejs  Paraugs"})[0] == 200
    assert C.people(cfg)["boss"]["name"] == "Sergejs Paraugs"
    assert C.ccfg(cfg)["people"]["boss"]["name_book"] == book                         # the manager still sees the first one
    assert TC.first_name(TC.people(cfg)["boss"], "boss") == "Sergejs"
    other = C.people(cfg)["w1"]["name"]
    assert about_me.save(cfg, "boss", {"name": other.upper()})[1]["error"] == "name"   # another person's name — no
    assert about_me.save(cfg, "boss", {"name": "S"})[1]["error"] == "name"
    assert about_me.save(cfg, "boss", {"title": "x"})[0] == 200 and C.people(cfg)["boss"]["name"] == book   # cleared → back
