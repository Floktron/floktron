# -*- coding: utf-8 -*-
"""The head office's desk asks this installation for its numbers (1.0.9, scripts/branch_summary.py) — TEST · FICTIONAL.
Numbers, kinds and meaningless ids only; its own key; no key or a wrong key → 404 as if there were no such page."""
import datetime
import http.client
import json
import os
import re
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import branch_summary as BS  # noqa: E402
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import receipts as RC  # noqa: E402
from test_receipts import cfg, hand_in  # noqa: E402,F401

KEY = "TEST-summary-key-" + "x" * 30


@pytest.fixture
def env(cfg, monkeypatch):  # noqa: F811
    monkeypatch.setenv(BS.KEY_NAME, KEY)
    return cfg


def test_numbers_only_and_exceptions(env):
    a = hand_in(env, amount="12,40", note="TEST note")
    now = datetime.datetime.now()
    s = BS.summary(env, now)
    assert s["v"] == 1 and s["week"] == {"sub": 0, "exp": 1, "pay": 0, "reimb": 0} and s["alerts"] == [] and s["lost"] == 0
    assert set(s) == {"v", "ts", "week", "lost", "alerts", "more"}
    blob = json.dumps(s, ensure_ascii=False)
    for bad in ("12.4", "12,40", "House TEST", "TEST note", "Pēteris", "w1"):
        assert bad not in blob                                               # no amount, place, note, name or person id
    s = BS.summary(env, now + datetime.timedelta(days=8))                    # no decision for a week and more → an exception
    assert [x["k"] for x in s["alerts"]] == ["old"] and re.match(r"^[0-9a-f]{16}$", s["alerts"][0]["id"]) and s["alerts"][0]["d"] >= 7
    assert s["alerts"][0]["id"] != str(a) and s["alerts"][0]["id"] == BS.summary(env, now + datetime.timedelta(days=9))["alerts"][0]["id"]
    assert RC.act(env, "lead1", a, "ok") == ""
    s = BS.summary(env, now + datetime.timedelta(days=8))
    assert s["week"]["exp"] == 0 and s["week"]["reimb"] == 1 and s["alerts"] == []


def test_a_member_saying_the_money_has_not_come_is_first(env):
    a, b = hand_in(env, amount="7,00"), hand_in(env, amount="9,00")
    assert RC.act(env, "lead1", a, "ok") == "" and RC.act(env, "acc", a, "paid") == ""
    assert RC.act(env, "w1", a, "claim", {"text": "TEST nothing came"}) == ""
    s = BS.summary(env, datetime.datetime.now() + datetime.timedelta(days=10))
    assert [x["k"] for x in s["alerts"]] == ["claim", "old"] and "TEST nothing came" not in json.dumps(s)
    env["branch_summary"] = {"old_days": 1, "max_alerts": 1}
    s = BS.summary(env, datetime.datetime.now() + datetime.timedelta(days=2))
    assert len(s["alerts"]) == 1 and s["more"] == 1
    env["branch_summary"] = {"old_days": "nonsense", "max_alerts": -5}       # a broken setting falls back to safe bounds
    assert BS.scfg(env) == {"old_days": 7, "max_alerts": 0}


def test_nothing_switched_on_no_numbers(env):
    env["channels"]["receipts"]["enabled"] = False
    s = BS.summary(env)
    assert s["week"] == {"sub": 0, "exp": 0, "pay": 0, "reimb": 0} and s["alerts"] == [] and s["lost"] == 0


@pytest.fixture
def web(env):
    srv = CW.server(env, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, headers=None):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Host": "127.0.0.1"}
        h.update(headers or {})
        cn.request(method, path, headers=h)
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())
    yield env, req
    srv.shutdown()


def test_door_answers_only_with_its_key(web, monkeypatch):
    c, req = web
    st, body, hd = req("GET", BS.PATH, {"Authorization": "Bearer " + KEY})
    assert st == 200 and hd["Content-Type"].startswith("application/json") and json.loads(body)["v"] == 1
    for h in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": KEY}, {"X-Floktron-Key": KEY}):
        assert req("GET", BS.PATH, h)[0] == 404                             # the door is not seen without its key
    assert req("POST", BS.PATH, {"Authorization": "Bearer " + KEY})[0] == 404
    page_key = C.people(c)["boss"]["key"]                                     # a person's page key is not this key
    assert req("GET", BS.PATH + "?k=" + page_key)[0] == 404
    monkeypatch.delenv(BS.KEY_NAME)
    monkeypatch.setattr(BS.SS, "get", lambda *a, **k: "")
    assert req("GET", BS.PATH, {"Authorization": "Bearer " + KEY})[0] == 404     # no key set — no door at all


def test_wrong_keys_are_counted(web, monkeypatch):
    c, req = web
    seen = []
    monkeypatch.setattr(BS, "summary", lambda c, now=None: {"v": 1})
    real = BS.handle
    monkeypatch.setattr(BS, "handle", lambda h, c, m, bad=None: real(h, c, m, bad=lambda: (seen.append(1), bad and bad())))
    req("GET", BS.PATH, {"Authorization": "Bearer wrong"})
    req("GET", BS.PATH, {})                                                  # no key at all is not counted as a guess
    assert seen == [1]


def test_new_key_file(tmp_path):
    p = tmp_path / "bot.env"
    p.write_text("FLOKTRON_TG_TOKEN=TEST\nFLOKTRON_SUMMARY_KEY=old\n")
    k = BS.new_key(str(p))
    txt = p.read_text()
    assert txt.count(BS.KEY_NAME + "=") == 1 and f"{BS.KEY_NAME}={k}" in txt and "FLOKTRON_TG_TOKEN=TEST" in txt
    assert len(k) >= 40
    if os.name != "nt":                                                       # Windows has no such file modes
        assert oct(os.stat(p).st_mode)[-3:] == "600"
