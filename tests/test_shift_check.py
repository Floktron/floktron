# -*- coding: utf-8 -*-
"""A forgotten counter and marks on a day of leave (scripts/shift_check.py) — TEST · FICTIONAL people, no network."""
import datetime
import json
import os
import sys
import threading
import urllib.request

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import absences as AB  # noqa: E402
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import shift_check as SC  # noqa: E402
import week as WK  # noqa: E402
import worktime as W  # noqa: E402


def at(s):
    return datetime.datetime.strptime(s, W.FMT)


def make(tmp_path, confirm=True, lang="en", **wt):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": lang}, "telegram": {"data_dir": str(tmp_path / "data")},
            "absences": {"enabled": True},
            "worktime": {"enabled": True, "week": True, "file": str(tmp_path / "data" / "worktime.jsonl"), "confirm": {"enabled": confirm}, **wt},
            "channels": {"enabled": True, "web": {"port": 0, "public_url": "https://test.example", "passkey": {"required": False}},
                         "people": {"boss": {"name": "Boss TEST", "channel": "web", "manager": True, "time": True},
                                    "lead": {"name": "Lead TEST", "channel": "web", "time": True, "reports_to": "boss"},
                                    "wrk": {"name": "Anna TEST", "channel": "web", "time": True, "reports_to": "lead"}}}}


@pytest.fixture
def cfg(tmp_path):
    return make(tmp_path)


def start(cfg, ts, who="wrk"):
    W.add(W.events_path(cfg), who, who, "start", ts, by="web")


def row(cfg, now, who="wrk"):
    return SC.rows_of(cfg, who, at(now))[-1]


def absent(cfg, kind, a, b, pid="wrk"):
    os.makedirs(os.path.dirname(AB.path(cfg)), exist_ok=True)
    with open(AB.path(cfg), "a", encoding="utf-8") as f:
        f.write(json.dumps({"op": "add", "id": f"{kind}{a}", "pid": pid, "name": pid, "kind": kind, "a": a, "b": b}) + "\n")


def test_off_nothing_changes(tmp_path):
    cfg = make(tmp_path, confirm=False)
    start(cfg, "2026-12-07 18:34")
    r = row(cfg, "2026-12-08 11:08")
    assert (r["held"], r["worked"], r["state"]) == ("", 994, "work")
    assert row(cfg, "2026-12-08 14:35")["state"] == "noend"


def test_forgotten_counts_nothing_until_the_real_end(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 18:34")
    assert row(cfg, "2026-12-08 04:33")["held"] == ""
    r = row(cfg, "2026-12-08 11:08")
    assert (r["held"], r["worked"], r["night"], r["over"], r["unconf"]) == ("end", 0, 0, 0, 994)
    assert row(cfg, "2026-12-20 11:08")["held"] == "end"                                # two weeks later the same
    text, st = W.mark(cfg, p, "wrk", "wrk", "end", at("2026-12-08 11:08"), by="web")      # «End» in the morning is a question, not 16 hours
    assert st == "ask" and "When did it end" in text and not row(cfg, "2026-12-08 11:08")["end"]
    now = at("2026-12-20 11:08")
    assert SC.left(cfg, "wrk", "2026-12-07", "18:34", "15:00", "web", now=now)[0]          # later than the limit
    assert SC.left(cfg, "wrk", "2026-12-07", "18:34", "02:10", "web", now=now)[0] == ""
    r = row(cfg, "2026-12-20 11:08")
    assert (r["end_day"], r["end"], r["worked"], r["held"]) == ("2026-12-08", "02:10", 456, "")
    assert any(f[0] == "said" for f in r["flags"])
    assert SC.left(cfg, "wrk", "2026-12-07", "18:34", "03:00", "web", now=now)[0]          # once: then the lead corrects it


def test_night_shift_one_tap(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 20:00")
    assert row(cfg, "2026-12-08 06:30")["held"] == "end"
    assert W.auto_keep(p, "wrk", at("2026-12-08 06:30"), by="web")
    r = row(cfg, "2026-12-08 07:00")
    assert (r["held"], r["worked"]) == ("", 660)
    assert row(cfg, "2026-12-08 10:31")["held"] == "end"                                 # asked again 4 h after the tap
    W.auto_keep(p, "wrk", at("2026-12-08 14:00"))
    text, st = W.mark(cfg, p, "wrk", "wrk", "end", at("2026-12-08 17:30"), by="web")      # 21.5 h, confirmed: not lost at the 20 h limit
    assert st == "done" and row(cfg, "2026-12-08 18:00")["worked"] == 1290 and "Shift of 07.12" in text


def test_end_soon_after_the_question_is_the_end(cfg):
    start(cfg, "2026-12-07 08:00")
    assert W.mark(cfg, W.events_path(cfg), "wrk", "wrk", "end", at("2026-12-07 18:40"))[1] == "done"
    start(cfg, "2026-12-08 08:00")
    assert W.mark(cfg, W.events_path(cfg), "wrk", "wrk", "now", at("2026-12-08 23:00"))[1] == "done"     # said plainly: «End now»


def test_pause_and_next_start(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 08:00")
    W.add(p, "wrk", "wrk", "pause", "2026-12-07 12:00")
    assert row(cfg, "2026-12-07 15:59")["held"] == "" and row(cfg, "2026-12-07 16:00")["held"] == "end"
    start(cfg, "2026-12-08 07:00")
    now = at("2026-12-08 09:00")
    assert [r["date"] for r in SC.open_shifts(cfg, "wrk", now)] == ["2026-12-07"]          # yesterday waits, today goes on
    assert SC.left(cfg, "wrk", "2026-12-07", "08:00", "07:30", "web", now=now)[0]          # not after the next start
    assert SC.left(cfg, "wrk", "2026-12-07", "08:00", "12:00", "web", now=now)[0] == ""
    assert [r["worked"] for r in SC.rows_of(cfg, "wrk", now)] == [240, 120]


def test_signal_once_and_not_at_night(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 18:34")
    assert W.due_reminders(cfg, p, at("2026-12-07 20:30")) == []                          # the clock question is replaced
    assert W.due_reminders(cfg, p, at("2026-12-08 04:40")) == []
    out = W.due_reminders(cfg, p, at("2026-12-08 07:00"))
    assert [w for w, _ in out] == ["wrk"] and W.is_ask(out[0][1])
    assert W.due_reminders(cfg, p, at("2026-12-08 08:00")) == []


def test_contract_end_still_closes(tmp_path):
    cfg = make(tmp_path, day_ends={"wrk": "17:00"}, auto_end={"enabled": True, "ask_after_min": 15, "close_after_min": 120}, people={"wrk": "wrk"})
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 07:00")
    assert W.due_reminders(cfg, p, at("2026-12-07 18:00")) == []
    W.auto_end_due(cfg, p, at("2026-12-07 19:00"))
    assert row(cfg, "2026-12-07 19:00")["end"] == "17:00"


def test_month_border_and_accountant(cfg, tmp_path):
    start(cfg, "2026-12-31 20:00")
    now, out = at("2027-01-02 09:00"), str(tmp_path / "m.xlsx")
    W.month_xlsx(cfg, out, "2026-12", now=now)
    ws = openpyxl.load_workbook(out)["Month"]
    assert ws.cell(1, 9).value == "Not confirmed" and [c.value for c in ws[2]][1:] == [0, 0, 0, 0, 0, 0, 0, 1]
    SC.left(cfg, "wrk", "2026-12-31", "20:00", "06:00", "web", now=now)
    W.month_xlsx(cfg, out, "2026-12", now=now)
    ws = openpyxl.load_workbook(out)["Month"]
    assert ws.max_column == 8 and [c.value for c in ws[2]][1:3] == [1, 10]


def test_week_waits(cfg):
    cfg["worktime"]["week_auto"] = True
    P, mon, now = C.people(cfg), datetime.date(2026, 12, 7), at("2026-12-16 09:00")
    start(cfg, "2026-12-07 18:34")
    r = WK.week(cfg, "wrk", mon, now)
    assert r["status"] == "draft" and r["total"] == 0 and len(r["held"]) == 1              # Tuesday 00:00 has passed: not accepted by silence
    do = lambda by, **d: WK.act(cfg, P[by], dict(d, pid="wrk", wk="2026-12-07"), now)     # noqa: E731
    assert do("wrk", op="submit")[0] and do("lead", op="approve")[0]
    assert do("lead", op="left", date="2026-12-07", start="18:34", time="23:00") [0] == ""
    r = WK.week(cfg, "wrk", mon, now)
    assert r["total"] == 266 and r["status"] == "ok"


def test_manager_gives_own_end(cfg):
    start(cfg, "2026-12-07 18:34", "boss")
    err, _ = WK.act(cfg, C.people(cfg)["boss"], {"op": "left", "pid": "boss", "wk": "2026-12-07", "date": "2026-12-07", "start": "18:34", "time": "20:00"}, at("2026-12-09 09:00"))
    assert err == "" and row(cfg, "2026-12-09 09:00", "boss")["worked"] == 86


def test_fix_of_a_night_shift(cfg):
    start(cfg, "2026-12-07 22:00")
    W.add(W.events_path(cfg), "wrk", "wrk", "fix", "2026-12-08 12:00", date="2026-12-07", end="06:00", why="forgot")
    r = row(cfg, "2026-12-08 12:00")
    assert (r["end_day"], r["worked"], r["held"]) == ("2026-12-08", 480, "")


def test_leave_waits_for_the_manager(cfg):
    p, P, now = W.events_path(cfg), C.people(cfg), at("2026-12-09 09:00")
    absent(cfg, "leave", "2026-12-07", "2026-12-20")
    start(cfg, "2026-12-07 08:00")
    W.add(p, "wrk", "wrk", "end", "2026-12-07 12:00", by="web")
    r = row(cfg, "2026-12-09 09:00")
    assert (r["held"], r["away"], r["worked"], r["unconf"]) == ("away", "leave", 0, 240)
    assert W.totals(cfg, "2026-12-01", "2026-12-31", now=now)[2]["wrk"]["m"] == 0
    do = lambda by, op: WK.act(cfg, P[by], {"op": op, "pid": "wrk", "wk": "2026-12-07", "date": "2026-12-07", "start": "08:00"}, now)     # noqa: E731
    assert do("wrk", "yes")[0] and do("lead", "yes")[0]
    assert do("boss", "no")[0] == "" and row(cfg, "2026-12-09 09:00")["held"] == "" and row(cfg, "2026-12-09 09:00")["worked"] == 0
    assert W.totals(cfg, "2026-12-01", "2026-12-31", now=now)[2]["wrk"]["days"] == 0
    assert do("boss", "yes")[0] == "" and row(cfg, "2026-12-09 09:00")["worked"] == 240


def test_sick_first_day_and_trip(cfg):
    absent(cfg, "sick", "2026-12-07", None)
    absent(cfg, "trip", "2026-12-01", "2026-12-03")
    p = W.events_path(cfg)
    for d in ("2026-12-02", "2026-12-07", "2026-12-08"):
        start(cfg, d + " 08:00")
        W.add(p, "wrk", "wrk", "end", d + " 10:00", by="web")
    assert [r["held"] for r in SC.rows_of(cfg, "wrk", at("2026-12-09 09:00"))] == ["", "", "away"]
    P, r = C.people(cfg), WK.week(cfg, "wrk", datetime.date(2026, 12, 7), at("2026-12-09 09:00"))
    lead, boss = WK.week_html(cfg, r, P["lead"], True), WK.week_html(cfg, r, P["boss"], True)
    assert "sick" not in lead and "away" in lead and "Not work" not in lead                # health stays with the manager
    assert "sick leave" in boss and "Not work" in boss
    del p


def test_page(cfg):
    now = datetime.datetime.now()
    a = now - datetime.timedelta(hours=15)
    start(cfg, a.strftime(W.FMT))
    s = CW.server(cfg, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    k = C.people(cfg)["wrk"]["key"]

    def go(path, d=None):
        q = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}{path}", json.dumps(d).encode() if d else None,
                                   {"X-Floktron-Key": k, "Cookie": "fk_k=" + k, "Content-Type": "application/json"})
        return urllib.request.urlopen(q).read().decode()
    try:
        b = go("/m")
        assert 'data-t="now"' in b and 'data-t="left"' in b and "not confirmed" in b
        r = json.loads(go("/m/time", {"action": "end"}))
        assert "When did it end" in r["msg"] and r["s"] == "held" and 'data-t="left"' in r["q"]
        t = a + datetime.timedelta(hours=3)
        r = json.loads(go("/m/time", {"action": "left", "k": a.strftime(W.FMT), "time": t.strftime("%H:%M")}))
        assert "3 h 00 min" in r["msg"] and r["q"] == ""
    finally:
        s.shutdown()


def test_bot_buttons(cfg):
    start(cfg, "2026-12-07 18:34")
    now = at("2026-12-08 11:08")
    k = SC.left_buttons(cfg, "en", SC.silent(cfg, W.events_path(cfg), "wrk", now), now)
    flat = [b for r in k for b in r]
    assert flat[0]["text"] == "19:00" and flat[-1]["callback_data"] == "wt:now" and all(len(b["callback_data"]) <= 64 for b in flat)
    assert SC.LEFT_RX.match(flat[0]["callback_data"]).groups() == ("19", "00", "2026-12-07", "18", "34")


def test_from_leaves_closed_weeks(tmp_path):
    c = make(tmp_path, confirm=True)
    start(c, "2026-12-15 08:00")
    start(c, "2026-12-25 18:34")
    c["worktime"]["confirm"]["from"] = "2026-12-21"
    old, new = SC.rows_of(c, "wrk", at("2026-12-26 15:00"))
    assert (old["state"], old["held"], old["worked"]) == ("noend", "", 0) and new["held"] == "end"
    c["worktime"]["confirm"]["from"] = "soon"                      # not a date: every shift is asked about
    assert [r["held"] for r in SC.rows_of(c, "wrk", at("2026-12-26 15:00"))] == ["end", "end"]


def test_refused_week_leaves_no_line(cfg):
    absent(cfg, "leave", "2026-12-21", "2026-12-27", pid="boss")
    start(cfg, "2026-12-22 08:00", who="boss")
    W.add(W.events_path(cfg), "boss", "boss", "end", "2026-12-22 16:00", by="web")
    boss = WK.people(cfg)["boss"]
    err, _ = WK.act(cfg, dict(boss, id="boss"), {"op": "submit", "pid": "boss", "wk": "2026-12-21"}, at("2026-12-26 12:00"))
    assert err and not [x for x in WK.read(cfg) if x.get("op") == "submit"]
