# -*- coding: utf-8 -*-
"""1.1.4: a call reaches the person wherever their app is open (TEST · FICTIONAL, no network).
- the «you are being called» window with «Answer» is on the week and the receipts pages too, not only in the team chat;
- a tap on the call notification opens the page with «Answer» even when the app is already open on another page;
- the call notification stays until it is tapped or swiped away, vibrates, and is not delivered late;
- «Check» waits for the delivery service and says when it refused, instead of «sent» for a signal nobody took."""
import http.client
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels_web as CW  # noqa: E402
import team_chat as TC  # noqa: E402
import web_push as WP  # noqa: E402
from test_team_chat import make_cfg  # noqa: E402
from test_week import MON, env  # noqa: E402,F401


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    assert TC.push_sub(c, "boss", {"ep": "https://fcm.googleapis.com/fcm/send/TEST-boss", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) == ""
    return c


def test_call_notification_stays_vibrates_and_opens_answer():
    sw = CW.SW_JS
    assert "if(d.k==='c'){o.requireInteraction=true;o.renotify=true;o.vibrate=" in sw
    assert "go=true;" in sw and "w.navigate(ab)" in sw   # 1.1.9: the open app is always moved to the place of the notification («Answer» too)


def test_call_signal_is_short_lived(cfg, monkeypatch):
    cfg.pop("_outbox")
    got = []
    monkeypatch.setattr(TC.WP, "send", lambda *a, **k: got.append(a[7]) or 201)
    TC._wpush(cfg, "boss", "c", wait=True, body="x", to="/m/chat?call=1")
    TC._wpush(cfg, "boss", "t", wait=True)
    assert got == [60, 120]


def test_check_says_when_the_service_refused(cfg, monkeypatch):
    cfg.pop("_outbox")
    monkeypatch.setattr(TC.WP, "send", lambda *a, **k: 403)
    err = TC.push_test(cfg, "boss")
    assert "403" in err and err != TC.tx(cfg)["wp_none"]
    monkeypatch.setattr(TC.WP, "send", lambda *a, **k: 201)
    assert TC.push_test(cfg, "boss") == ""


def test_check_without_devices(cfg):
    assert TC.push_test(cfg, "w1") == TC.tx(cfg)["wp_none"]


def test_check_button_turns_the_device_on_again_once():
    assert "if(once++){msg(r.err);return}" in TC.PUSH_JS + TC.PREFS_JS
    assert "s.unsubscribe()" in TC.PUSH_JS               # a subscription made with another sender key is made anew


def test_week_page_carries_the_call_window(env, monkeypatch):   # noqa: F811
    monkeypatch.setattr(TC._calls(), "js", lambda c, u, cv=None: "/*CALLS-TEST*/")
    srv = CW.server(env["cfg"], port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        cn.request("GET", f"/m/week?k={env['P']['wrk']['key']}&w={MON.isoformat()}", headers={"Host": "127.0.0.1"})
        r = cn.getresponse()
        assert r.status == 200 and "/*CALLS-TEST*/" in r.read().decode("utf-8", "replace")
    finally:
        srv.shutdown()
