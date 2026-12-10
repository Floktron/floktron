# -*- coding: utf-8 -*-
"""The head office's desk asks this installation for its numbers (scripts/branch_summary.py) — TEST · FICTIONAL.
Numbers, kinds and random receipt ids only; its own key; no key or a wrong key → 404 as if there were no such page;
and a tap on a notification opens its own place even when the app is already open (the service worker). No network."""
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
import week as WK  # noqa: E402
from test_week import JPEG, MON, NOW, make_cfg, shift  # noqa: E402

KEY = "TEST-summary-key-" + "x" * 30


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    shift(cfg, "wrk", "2026-11-30", "08:00", "17:00")
    WK._MT.clear()
    monkeypatch.setenv(BS.KEY_NAME, KEY)
    return dict(cfg=cfg, P=C.people(cfg))


def test_numbers_only_and_exceptions(env):
    cfg, P = env["cfg"], env["P"]
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "fuel", "sum": "12,40", "date": "2026-12-02", "obj": "TEST Objekts", "note": "TEST note"}, JPEG) == ""
    now = datetime.datetime.now()
    s = BS.summary(cfg, now)
    assert s["v"] == 1 and s["week"]["exp"] == 1 and s["alerts"] == [] and set(s) == {"v", "ts", "week", "lost", "alerts", "more"}
    blob = json.dumps(s, ensure_ascii=False)
    for bad in ("12.4", "12,40", "TEST Objekts", "TEST note", P["wrk"].get("name") or "Worker", "wrk"):
        assert bad not in blob                                               # no amount, site, note, name or person id
    later = now + datetime.timedelta(days=8)                                 # no decision for a week and more → an exception
    s = BS.summary(cfg, later)
    assert [a["k"] for a in s["alerts"]] == ["old"] and re.match(r"^[0-9a-f]{16}$", s["alerts"][0]["id"]) and s["alerts"][0]["d"] >= 7


def test_a_member_asking_about_unpaid_money_comes_first(env):
    cfg, P = env["cfg"], env["P"]
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "7,00", "date": "2026-12-02"}, JPEG) == ""
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "9,00", "date": "2026-12-03"}, JPEG) == ""
    a, b = [e["id"] for e in WK.receipts(cfg, "wrk")]
    assert WK.act(cfg, P["lead"], {"op": "exp_ok", "pid": "wrk", "id": a}, NOW)[0] == ""
    assert WK.act(cfg, P["acc"], {"op": "exp_paid", "pid": "wrk", "id": a}, NOW)[0] == ""
    assert WK.act(cfg, P["wrk"], {"op": "exp_claim", "id": a, "why": "TEST nothing came"}, NOW)[0] == ""
    s = BS.summary(cfg, datetime.datetime.now() + datetime.timedelta(days=10))
    assert [(x["k"], x["id"]) for x in s["alerts"]] == [("claim", a), ("old", b)]
    assert "TEST nothing came" not in json.dumps(s)                          # the member's words stay on the page


def test_old_days_setting_and_cap(env):
    cfg, P = env["cfg"], env["P"]
    for i in range(3):
        assert WK.add_receipt(cfg, P["wrk"], {"sum": "5,00", "date": "2026-12-02"}, JPEG) == ""
    cfg["branch_summary"] = {"old_days": 1, "max_alerts": 2}
    s = BS.summary(cfg, datetime.datetime.now() + datetime.timedelta(days=2))
    assert len(s["alerts"]) == 2 and s["more"] == 1
    cfg["branch_summary"] = {"old_days": "nonsense", "max_alerts": -5}       # a broken setting falls back to safe bounds
    assert BS.scfg(cfg) == {"old_days": 7, "max_alerts": 0}


def test_no_week_no_numbers(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, week=False)
    s = BS.summary(cfg, NOW)
    assert s["week"] == {"sub": 0, "exp": 0, "pay": 0, "reimb": 0} and s["alerts"] == [] and s["lost"] == 0


@pytest.fixture
def web(env):
    cfg = env["cfg"]
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, headers=None):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Host": "127.0.0.1"}
        h.update(headers or {})
        cn.request(method, path, headers=h)
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())
    yield cfg, req
    srv.shutdown()


def test_door_answers_only_with_its_key(web, monkeypatch):
    cfg, req = web
    st, body, hd = req("GET", BS.PATH, {"Authorization": "Bearer " + KEY})
    assert st == 200 and hd["Content-Type"].startswith("application/json") and hd["Cache-Control"] == "no-store"
    assert json.loads(body)["v"] == 1
    for h in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": KEY}, {"X-Floktron-Key": KEY}):
        assert req("GET", BS.PATH, h)[0] == 404                             # the door is not seen without its key
    assert req("POST", BS.PATH, {"Authorization": "Bearer " + KEY})[0] == 404
    page_key = C.people(cfg)["boss"]["key"]                                   # a person's page key is not this key
    assert req("GET", BS.PATH + "?k=" + page_key)[0] == 404
    monkeypatch.delenv(BS.KEY_NAME)
    monkeypatch.setattr(BS.SS, "get", lambda *a, **k: "")
    assert req("GET", BS.PATH, {"Authorization": "Bearer " + KEY})[0] == 404     # no key set — no door at all


def test_wrong_keys_from_outside_are_counted(web, monkeypatch):
    cfg, req = web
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
    if os.name != "nt":                                                    # Windows keeps no such rights
        assert oct(os.stat(p).st_mode)[-3:] == "600"


def test_tap_on_a_notification_opens_its_place_even_when_the_app_is_open():
    sw = CW.SW_JS
    assert "navigate(u)" in sw and "postMessage({go:u})" in sw and "openWindow(u)" in sw
    assert "/^\\/m(\\/|\\?|#|$)/" in sw                                     # only a place of this app, never another site
    assert "addEventListener('message'" in CW.CLEAR_JS and "location.href=g" in CW.CLEAR_JS


def test_a_link_from_another_site_gets_one_same_site_hop(web):
    """The desk's «Open →» is a cross-site link: the page's SameSite=Strict cookie does not come with it. The page loads
    itself once more (same-site), and only that request decides; nothing is counted as a wrong key on the hop."""
    cfg, req = web
    st, body, _ = req("GET", "/m/week/team?e=0123456789abcdef", {"Sec-Fetch-Site": "cross-site"})
    assert st == 200 and 'http-equiv="refresh" content="0"' in body and "0123456789abcdef" not in body
    assert req("GET", "/m/week/team", {"Sec-Fetch-Site": "same-origin"})[0] == 403          # the second hop: the usual answer
    assert req("GET", "/m/week/team", {})[0] == 403                                          # an old browser without the header — as before
    assert req("POST", "/m/week/api", {"Sec-Fetch-Site": "cross-site"})[0] == 403            # only a plain page load gets the hop
    assert req("GET", "/m?k=guessed-TEST-key", {"Sec-Fetch-Site": "cross-site"})[0] == 403   # a guessed key in the link: no hop, counted
    k = C.people(cfg)["boss"]["key"]
    st, body, _ = req("GET", "/m", {"Sec-Fetch-Site": "cross-site", "Cookie": f"fk_k={k}"})  # with the cookie (Lax world) — the page itself
    assert st == 200 and 'http-equiv="refresh" content="0"' not in body
