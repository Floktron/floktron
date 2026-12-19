# -*- coding: utf-8 -*-
"""1.1.9 (TEST · FICTIONAL): what a crew sees on its server — an old shift with no end leaves the phone after one press,
an invite carries QR codes, a line about a conversation read in «Chat» is not counted. No network."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import channels_web as W  # noqa: E402
import team  # noqa: E402
import worktime as wt  # noqa: E402

T = datetime.datetime


def _cfg(tmp_path):
    return {"company": {"language": "ru"}, "worktime": {"enabled": True, "file": str(tmp_path / "w.jsonl"),
                                                        "people": {"1": "Anna (TEST)"}}}


def test_a_press_after_a_shift_with_no_end_takes_the_warning_off_the_phone(tmp_path):
    cfg = _cfg(tmp_path)
    p = wt.events_path(cfg)
    wt.add(p, "1", "Anna (TEST)", "start", "2026-12-17 18:10")
    now = T(2026, 12, 19, 9, 32)
    u = {"id": "1", "worktime_who": "1", "name": "Anna (TEST)", "time": True}
    assert W.time_now(cfg, u, now)["state"] == "noend"                       # the warning stands
    text, st = wt.mark(cfg, p, "1", "Anna (TEST)", "end", now=now, lang="ru", by="web")
    assert st == "none" and "17.12" in text and "18:10" in text and "Неделе" in text
    assert W.time_now(cfg, u, now)["state"] == "none"                        # one press — the warning is gone
    rows = wt.days(wt.read(p), now)
    assert rows[-1]["state"] == "noend" and rows[-1]["worked"] == 0          # the day itself is unchanged: the lead fixes it
    wt.mark(cfg, p, "1", "Anna (TEST)", "pause", now=now, lang="ru", by="web")
    assert len(wt._read_json(p + ".seen.json")["1"]) == 1                    # once per shift


def test_start_after_a_shift_with_no_end_opens_a_new_one(tmp_path):
    cfg = _cfg(tmp_path)
    p = wt.events_path(cfg)
    wt.add(p, "1", "Anna (TEST)", "start", "2026-12-17 18:10")
    now = T(2026, 12, 19, 9, 32)
    text, st = wt.mark(cfg, p, "1", "Anna (TEST)", "start", now=now, lang="ru", by="web")
    assert st == "work"
    u = {"id": "1", "worktime_who": "1", "name": "Anna (TEST)", "time": True}
    assert W.time_now(cfg, u, now)["state"] == "work"


def test_an_invite_carries_its_links_as_qr_codes():
    import pytest
    pytest.importorskip("reportlab")                                          # optional: without it — the message as before
    msg = ("Hi!\n\n1) https://t.me/fictional_test_bot?start=AbC123 (24 h)\n\n"
           "2) Your page: https://tasks.fictional.example/m?k=0REtTdJaMzrJTrgiHJQrbxu_NQNvA95j\n\nBye.")
    q = team.qr_links({}, msg)
    assert [x["t"] for x in q] == ["tg", "page"]
    for x in q:
        n = len(x["m"])
        assert n >= 21 and (n - 17) % 4 == 0 and all(len(r) == n and set(r) <= {"0", "1"} for r in x["m"])
        assert x["m"][0][:7] == "1111111" and x["m"][6][:7] == "1111111"     # a finder pattern in the corner
    assert team.qr_links({}, "Your page: http://127.0.0.1:8765/m?k=abc") == []   # an address from inside opens nothing elsewhere
    assert team.qr_links({}, "") == []


def test_the_page_counts_what_it_shows():
    js = W.page_js_for_tests() if hasattr(W, "page_js_for_tests") else open(W.__file__, encoding="utf-8").read()
    assert "function rc()" in js and "fkn'+p[0]" in js                        # every tile is recounted in place
    assert "go=true;" in js                                                    # a tap on a notification always goes to its place


def test_lines_about_a_read_conversation_are_not_counted(monkeypatch):
    monkeypatch.setattr(W.TC, "people", lambda cfg: {"sergej": {}})
    monkeypatch.setattr(W.TC, "list_for", lambda cfg, pid: [{"id": "d-aa11", "unread": 0}, {"id": "t-bb22", "unread": 2}])
    rd = W.chat_read({}, {"id": "sergej"})
    assert "/m/chat/c?id=d-aa11" in rd and "/m/chat/c?id=t-bb22" not in rd
    assert W.chat_read({}, {"id": "stranger"}) == set()


def test_turning_notifications_on_never_hangs_and_says_which_step_stopped():
    import team_chat as TC
    js = TC.PUSH_JS
    assert "function tmo(" in js and "'perm'" in js and "'sw'" in js and "'sub'" in js and "'net'" in js
    assert "getRegistrations" in js                                          # a stuck helper is reset once
    for lang in ("ru", "en", "lv"):
        j = TC.TEXT[lang]["js"]
        assert all(j.get("dev_c_" + k) for k in ("perm", "sw", "sub", "net"))


def test_a_phone_that_left_first_is_not_an_error_in_the_service_log(tmp_path):
    H = W.make_handler(_cfg(tmp_path))
    h = object.__new__(H)

    class Gone:
        def write(self, b):
            raise BrokenPipeError(32, "Broken pipe")
    h.wfile, h._pk_cookie, h.close_connection = Gone(), "", False
    h.send_response = h.send_header = lambda *a, **k: None
    h.end_headers = lambda: None
    h._send(200, "{}", "application/json")                                   # no exception: nothing to answer
    assert h.close_connection is True


def test_a_first_call_says_the_browser_is_waiting_for_allow():
    import team_calls as K
    assert "st(L.perm_ask)" in K._JS and "3500" in K._JS                     # «Turning on…» for 3.5 s → the hint
    for lang in ("ru", "en", "lv"):
        assert K.TEXT[lang]["js"]["perm_ask"]
