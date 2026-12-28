# -*- coding: utf-8 -*-
"""A damaged database of one section closes only that section: «Today» and the others open, the closed one says so
(scripts/channels_web.py, scripts/books.py). TEST · FICTIONAL — a fictional company, a web server on 127.0.0.1; no network."""
import http.client
import json
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import at_rest  # noqa: E402
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import receipts as RC  # noqa: E402
import team_chat as TC  # noqa: E402
from test_receipts import cfg, hand_in  # noqa: E402,F401

DBS = {"chat": "chat/chat.db", "receipts": "receipts/receipts.db", "sites": "sites/sites.db"}
PAGES = {"/m": ("boss", "w1", "acc", "out"), "/m/chat": ("w1",), "/m/receipts": ("w1", "acc"), "/m/books": ("acc", "boss"), "/m/invoices": ("acc",),
         "/m/site": ("boss",), "/m/team": ("boss",), "/m/week/team": ("boss",), "/m/me": ("w1",), "/m/journal": ("boss",)}


@pytest.fixture
def web(cfg, tmp_path):  # noqa: F811
    cfg["channels"]["sites"] = {"enabled": True, "dir": str(tmp_path / "sites")}
    for p in cfg["channels"]["people"].values():
        p["time"] = True
    cfg["worktime"] = {"enabled": True}
    hand_in(cfg)
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(path, who, method="GET", body=None):
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=20)
        cn.request(method, path, body=json.dumps(body) if body is not None else None,
                   headers={"Host": "127.0.0.1", "X-Floktron-Key": C.people(cfg)[who]["key"], "Accept": "text/html", "Content-Type": "application/json"})
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    yield cfg, req, tmp_path
    srv.shutdown()


def spoil(tmp_path, name):
    p = tmp_path / DBS[name]
    for x in p.parent.glob(p.name + "*"):
        x.unlink()
    p.write_bytes(b"garbage" * 5000)
    for mod in (TC, RC):                                                # as after a restart: nothing is remembered as «checked»
        r = getattr(mod, "_READY", None)
        if isinstance(r, (dict, set)):
            r.clear()


def test_healthy_pages_open_without_the_note(web):
    cfg, req, _ = web
    for path, people in PAGES.items():
        for who in people:
            code, body = req(path, who)
            assert code in (200, 404) and "emporarily unavailable" not in body, (path, who, code)
    assert req("/m", "boss")[0] == 200


@pytest.mark.parametrize("name,hit", [("chat", {"/m/chat"}), ("receipts", {"/m/receipts"}), ("sites", {"/m/site"})])
def test_a_damaged_database_closes_only_its_own_section(web, name, hit):
    cfg, req, tmp_path = web
    was = {(p, w): req(p, w)[0] for p, ws in PAGES.items() for w in ws}
    spoil(tmp_path, name)
    now = {(p, w): req(p, w) for p, ws in PAGES.items() for w in ws}
    for (p, w), (code, body) in now.items():
        if p in hit and was[(p, w)] == 200:
            assert code == 503 and "This section is temporarily unavailable" in body and 'href="/m"' in body, (p, w, code)
        else:
            assert code == was[(p, w)], (name, p, w, code)
    word = {"chat": "Chat", "receipts": "Receipts", "sites": "Sites"}[name]
    assert f"Temporarily unavailable: {word}" in now[("/m", "boss")][1]
    assert "emporarily unavailable" not in now[("/m", "out")][1]         # a person without these sections sees no note


def test_accounting_shows_invoices_without_the_receipts(web):
    cfg, req, tmp_path = web
    assert "/m/receipts?g=acc" in req("/m/books", "acc")[1]
    spoil(tmp_path, "receipts")
    code, body = req("/m/books", "acc")
    assert code == 200 and "/m/invoices" in body and "Temporarily unavailable: Receipts to refund" in body


def test_a_press_in_a_damaged_section_gets_an_answer(web):
    cfg, req, tmp_path = web
    spoil(tmp_path, "receipts")
    code, body = req("/m/receipts/api", "w1", "POST", {"op": "add", "amount": "5", "cat": "fuel", "place": "TEST"})
    assert code == 503 and json.loads(body)["ok"] is False and "temporarily" in json.loads(body)["err"]


@pytest.mark.parametrize("name", list(DBS))
def test_the_server_starts_with_a_damaged_database(web, name):
    cfg, req, tmp_path = web
    req("/m/site", "boss")                                              # makes the database of the sites
    spoil(tmp_path, name)
    at_rest.start(cfg)
    assert os.path.getsize(tmp_path / DBS[name]) == 35000                  # the damaged file is left as it is, for the backup and the repair
    assert req("/m", "w1")[0] == 200
