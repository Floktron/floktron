# -*- coding: utf-8 -*-
"""«📍 Confirm place» on the page /m (0.81, scripts/place_page.py) — TEST · FICTIONAL: the manager asks from the page,
urgent and quiet hours, the worker answers without Telegram, «Not now», a foreign id, the repeat limit, the desk
summary without coordinates, the path through the page server. No network (Telegram and signals are caught)."""
import datetime
import http.client
import json
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import place_check as PC  # noqa: E402
import place_page as PP  # noqa: E402
import worktime as W  # noqa: E402

NOW = datetime.datetime.now().replace(second=0, microsecond=0)
SITE = {"name": "Site A (TEST)", "lat": 56.95, "lon": 24.10, "radius_m": 250}


def make_cfg(tmp_path):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": [9001]},
            "worktime": {"enabled": True, "geo": True, "sites": [SITE], "file": str(tmp_path / "data" / "worktime.jsonl"),
                         "people": {"5001": "Ivo (TEST)"}, "place_check": {"enabled": True, "requesters": ["lead"]}},
            "channels": {"enabled": True, "web": {"port": 0},
                         "people": {"boss": {"name": "Boss (TEST)", "channel": "web", "manager": True},
                                    "wrk": {"name": "Anna (TEST)", "channel": "web", "time": True, "reports_to": "lead"},
                                    "tgw": {"name": "Ivo (TEST)", "channel": "telegram", "time": True, "worktime_who": "5001"},
                                    "lead": {"name": "Lead (TEST)", "channel": "web"},
                                    "off": {"name": "Olga (TEST)", "channel": "web", "time": True, "reports_to": "lead"}}}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    tg, pushes, quiet = [], [], set()
    monkeypatch.setattr(PP, "TG_SEND", lambda c, chat, text, markup, silent: tg.append(dict(chat=str(chat), text=text, markup=markup, silent=silent)) or "")
    monkeypatch.setattr(PP, "_push", lambda c, pid, kind: pushes.append((pid, kind)) or 1)
    monkeypatch.setattr(PP, "_quiet", lambda c, pid: pid in quiet)
    t = (NOW - datetime.timedelta(hours=1)).strftime(W.FMT)
    W.add(W.events_path(cfg), "wrk", "Anna (TEST)", "start", t)
    W.add(W.events_path(cfg), "5001", "Ivo (TEST)", "start", t)
    P = C.people(cfg)

    def ask(who, urgent=False, by="boss", now=None):
        return PP.handle(cfg, P[by], "/m/place/ask", {"who": who, "urgent": urgent}, now or NOW)

    def ans(pid, d, now=None):
        return PP.handle(cfg, P[pid], "/m/place/ans", d, now or NOW)
    return dict(cfg=cfg, P=P, tg=tg, pushes=pushes, quiet=quiet, ask=ask, ans=ans, fp=PP.log_path(cfg))


def test_off_by_default(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg["worktime"]["place_check"] = {}
    P = C.people(cfg)
    assert PP.handle(cfg, P["boss"], "/m/place/ask", {"who": "wrk"})[0] == 404
    assert PP.cards(cfg, P["boss"], True) == "" and PP.cards(cfg, P["wrk"]) == "" and PP.summary(cfg) is None


def test_requester_sees_only_people_on_shift(env):
    h = PP.boss_card(env["cfg"], env["P"]["boss"], NOW)
    assert 'data-pw="wrk"' in h and 'data-pw="5001"' in h and 'data-pw="off"' not in h and "Urgent" in h
    assert PP.boss_card(env["cfg"], env["P"]["wrk"], NOW) == ""                     # a worker does not ask
    h = PP.boss_card(env["cfg"], env["P"]["lead"], NOW)
    assert 'data-pw="wrk"' in h and 'data-pw="5001"' not in h and "Ivo" not in h    # a requester: only the people who report to them


def test_worker_cannot_ask_and_off_shift_refused(env):
    code, r = env["ask"]("5001", by="wrk")
    assert code == 403 and not r["ok"]
    code, r = env["ask"]("off")
    assert code == 200 and not r["ok"] and "off shift" in r["err"] and env["tg"] == [] and env["pushes"] == []


def test_page_worker_answers_without_telegram(env):
    code, r = env["ask"]("wrk")
    assert r["ok"] and "Anna (TEST)" in r["msg"]
    rec = list(PC.requests(env["fp"]).values())[0]
    assert rec["by"] == "9001" and rec["by_web"] == "boss" and rec["via"] == "web" and rec["urgent"] is False
    assert env["pushes"] == [("wrk", "l")] and env["tg"] == []                       # no Telegram — the signal to the phone only
    card = PP.worker_card(env["cfg"], env["P"]["wrk"], NOW)
    assert 'id="pcw"' in card and "a request for your place" in card and "URGENT" not in card and "getCurrentPosition" in card
    code, r = env["ans"]("wrk", {"id": rec["id"], "ans": "send", "lat": 56.95005, "lon": 24.10004, "acc": 7.6})
    assert r["ok"] and "Place sent" in r["msg"]
    done = PC.requests(env["fp"])[rec["id"]]
    assert done["status"] == "sent" and done["acc"] == 8 and done["inside"]
    assert env["tg"][-1]["chat"] == "9001" and "on site" in env["tg"][-1]["text"] and "±8 m" in env["tg"][-1]["text"]
    assert ("boss", "r") in env["pushes"]
    assert 'id="pcw"' not in PP.worker_card(env["cfg"], env["P"]["wrk"], NOW)
    assert "map ↗" in PP.boss_card(env["cfg"], env["P"]["boss"], NOW)


def test_telegram_worker_gets_the_button_and_urgent(env):
    code, r = env["ask"]("5001", urgent=True)
    assert r["ok"]
    m = env["tg"][-1]
    assert m["chat"] == "5001" and m["text"].startswith("🔴 URGENT") and m["markup"]["keyboard"][0][0]["request_location"] is True
    assert ("tgw", "L") in env["pushes"]
    assert PC.open_for(env["fp"], "5001", NOW, 15)["urgent"] is True               # the bot answers it by the chat id


def test_quiet_hours_only_urgent_signals(env):
    env["quiet"].update({"wrk", "tgw", "boss"})
    env["ask"]("wrk")
    assert env["pushes"] == []                                                      # quiet — no signal, the request waits on the page
    env["ask"]("5001")
    assert env["tg"][-1]["silent"] is True
    env["ans"]("wrk", {"id": PC.open_for(env["fp"], "wrk", NOW)["id"], "ans": "no"})
    assert env["pushes"] == []                                                      # the requester is quiet too
    code, r = env["ask"]("wrk", urgent=True, now=NOW + datetime.timedelta(minutes=31))
    assert r["ok"] and env["pushes"] == [("wrk", "L")]                              # urgent comes through


def test_decline_foreign_id_and_repeat(env):
    env["ask"]("wrk")
    rid = PC.open_for(env["fp"], "wrk", NOW)["id"]
    assert not env["ans"]("tgw", {"id": rid, "ans": "send", "lat": 1, "lon": 1})[1]["ok"]       # not their request
    assert env["ans"]("wrk", {"id": rid, "ans": "send", "lat": 0, "lon": 0})[0] == 400          # a «zero» point is refused
    assert env["ans"]("wrk", {"id": rid, "ans": "send", "lat": 91, "lon": 0})[0] == 400
    code, r = env["ans"]("wrk", {"id": rid, "ans": "no"})
    assert r["ok"] and PC.requests(env["fp"])[rid]["status"] == "declined" and "not confirmed" in env["tg"][-1]["text"]
    code, r = env["ask"]("wrk", now=NOW + datetime.timedelta(minutes=5))
    assert not r["ok"] and "Next request" in r["err"]
    h = PP.worker_card(env["cfg"], env["P"]["wrk"], NOW)
    assert "Place requests about you · 1" in h and "not now" in h


def test_timeout_shown_and_desk_summary_has_no_coordinates(env):
    env["ask"]("wrk")
    later = NOW + datetime.timedelta(minutes=16)
    assert 'id="pcw"' not in PP.worker_card(env["cfg"], env["P"]["wrk"], later)
    assert "no answer" in PP.boss_card(env["cfg"], env["P"]["boss"], later)
    d = PP.summary(env["cfg"], later)
    assert d["rows"][0]["st"] == "timeout" and d["on"] == 2 and "lat" not in json.dumps(d)


def test_requester_without_telegram_is_page_only(env):
    assert PP.by_of(env["cfg"], env["P"]["lead"]) == "web:lead"
    import telegram_bot as tb
    b = tb.Bot.__new__(tb.Bot)
    sent = []
    b.send = lambda chat, text, **k: sent.append(chat)
    b.pc_tell("web:lead", "x")                                                      # the bot leaves a page requester alone
    b.pc_tell("9001", "x")
    assert sent == [9001]


def test_through_the_page_server(env):
    cfg = env["cfg"]
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def req(method, path, body=None, key=None):
            cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            h = {"Host": "127.0.0.1", "Content-Type": "application/json"}
            if key:
                h["X-Floktron-Key"] = key
            cn.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
            r = cn.getresponse()
            return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())
        kb, kw = env["P"]["boss"]["key"], env["P"]["wrk"]["key"]
        st, body, _ = req("POST", "/m/place/ask", {"who": "wrk"}, kb)
        assert st == 200 and json.loads(body)["ok"]
        rid = PC.open_for(env["fp"], "wrk")["id"]
        st, body, _ = req("POST", "/m/place/ans", {"id": rid, "ans": "send", "lat": 56.96, "lon": 24.1, "acc": 12}, kw)
        assert json.loads(body)["ok"] and "off site" in env["tg"][-1]["text"]
        assert req("POST", "/m/place/ask", {"who": "wrk"})[0] == 403                 # no key — no
        st, page, hd = req("GET", f"/m/work?k={kb}")                      # 0.99.57: «Confirm place» lives in «🛠 Work»
        assert st == 200 and 'id="place"' in page and 'data-pw="wrk"' in page
        assert "<script>" not in page and "nonce-" in hd.get("Content-Security-Policy", "")   # every script carries the page nonce
    finally:
        srv.shutdown()


def test_an_old_line_carries_its_date():
    """0.99.59: today's lines show the time, older lines «DD.MM HH:MM» — also the time of the answer."""
    import datetime as _dt
    import place_page as _PP
    now = _dt.datetime(2026, 12, 6, 14, 10)
    assert _PP.when("2026-12-06 13:05:00", now) == "13:05" and _PP.when("2026-12-05 15:02:21", now) == "05.12 15:02"
    assert _PP.when("", now) == "" and _PP.when(None, now) == ""
    c = {"answer_min": 15}
    L, T = _PP.PC.texts("en"), _PP.TEXT["en"]
    r = {"status": "sent", "answered": "2026-12-05 15:02:38", "lat": 56.9, "lon": 24.1, "t": "2026-12-05 15:02:21"}
    assert "✅ 05.12 15:02" in _PP._status(r, c, now, L, T)
    assert "✅ 14:02 " in _PP._status(dict(r, answered="2026-12-06 14:02:00"), c, now, L, T)
