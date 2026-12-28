# -*- coding: utf-8 -*-
"""The counter stops at midnight (worktime.midnight), an explanation with hours, marks on a day of leave (scripts/shift_check.py) — TEST · FICTIONAL people, no network."""
import datetime
import json
import os
import re
import sys
import threading
import urllib.request

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
try:
    import absences as AB  # noqa: E402
except ImportError:            # a build without the module of leave: only the first check
    AB = None
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import shift_check as SC  # noqa: E402
import week as WK  # noqa: E402
import worktime as W  # noqa: E402


def at(s):
    return datetime.datetime.strptime(s, W.FMT)


PLAN = {"wrk": "17:00", "lead": "17:00", "boss": "17:00"}


def make(tmp_path, midnight=True, lang="en", **wt):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": lang, "country": "LV"}, "telegram": {"data_dir": str(tmp_path / "data")},
            "absences": {"enabled": True},
            "worktime": {"enabled": True, "week": True, "file": str(tmp_path / "data" / "worktime.jsonl"), "midnight": {"enabled": midnight},
                         "day_start": "08:30", "day_ends": dict(PLAN), "lunch_min": 60, **wt},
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
    cfg = make(tmp_path, midnight=False)
    start(cfg, "2026-12-07 18:34")
    r = row(cfg, "2026-12-08 11:08")
    assert (r["held"], r["worked"], r["state"], r["stop"]) == ("", 994, "work", "")
    assert row(cfg, "2026-12-08 14:35")["state"] == "noend"


def test_forgotten_day_counts_by_the_contract(cfg):
    start(cfg, "2026-12-07 08:12")                                                       # before the schedule
    assert (row(cfg, "2026-12-07 23:59")["state"], row(cfg, "2026-12-07 23:59")["worked"]) == ("work", 947)
    r = row(cfg, "2026-12-08 00:00")
    assert (r["state"], r["stop"], r["end"], r["worked"], r["over"], r["src"]) == ("done", "plan", "17:00", 510, 0, "contract")
    assert W.state_of(W.read(W.events_path(cfg)), "wrk", at("2026-12-08 00:00"), W.wcfg(cfg)) == ("none", "")
    w = WK.week(cfg, "wrk", datetime.date(2026, 12, 7), at("2026-12-08 09:00"))
    assert (w["total"], w["lunch"]) == (510, 60)                                          # the lunch is the accountant's: the pages show the marked hours
    html = WK.week_html(cfg, w, C.people(cfg)["wrk"])                                    # the day, the time, the hours — nothing else
    assert "08:12–17:00" in html and "8 h 30 min" in html and not re.search("contract|mark|lunch", html)
    start(cfg, "2026-12-09 10:00")                                                       # later than the schedule
    assert row(cfg, "2026-12-10 08:00")["worked"] == 420


def test_after_hours_day_off_and_no_contract_count_nothing(cfg):
    for ts, why in (("2026-12-07 18:34", "late"), ("2026-12-12 10:00", "off"), ("2026-12-13 10:00", "off"), ("2026-12-24 14:33", "off"), ("2026-12-25 18:34", "off")):
        start(cfg, ts)
        r = row(cfg, "2026-12-26 09:00")
        assert (r["stop"], r["worked"], r["state"], r["end"]) == (why, 0, "done", "00:00"), ts
    del cfg["worktime"]["day_ends"]
    start(cfg, "2026-12-28 08:30")
    assert (row(cfg, "2026-12-29 09:00")["stop"], row(cfg, "2026-12-29 09:00")["worked"]) == ("none", 0)


def test_short_saturday(cfg):
    cfg["worktime"].update(sat_start="09:00", sat_end="13:00")
    start(cfg, "2026-12-12 08:50")
    r = row(cfg, "2026-12-13 09:00")
    assert (r["stop"], r["end"], r["worked"]) == ("plan", "13:00", 240)


def test_night_schedule_is_one_shift(cfg):
    cfg["worktime"].update(day_start="22:00", day_ends={"wrk": "06:00"})
    start(cfg, "2026-12-07 21:50")
    assert row(cfg, "2026-12-08 05:00")["state"] == "work"
    r = row(cfg, "2026-12-08 12:00")
    assert (r["date"], r["stop"], r["end"], r["worked"], r["night"]) == ("2026-12-07", "plan", "06:00", 480, 480)
    start(cfg, "2026-12-09 01:00")                                                       # came late into the night of the 8th
    assert (row(cfg, "2026-12-09 12:00")["end"], row(cfg, "2026-12-09 12:00")["worked"]) == ("06:00", 300)


def test_pauses(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 08:30")
    W.add(p, "wrk", "wrk", "pause", "2026-12-07 12:00")
    W.add(p, "wrk", "wrk", "back", "2026-12-07 12:40")
    r = row(cfg, "2026-12-08 09:00")
    assert (r["pause"], r["worked"]) == (40, 470)
    start(cfg, "2026-12-08 08:30")
    W.add(p, "wrk", "wrk", "pause", "2026-12-08 15:00")                                  # never came back from the pause
    r = row(cfg, "2026-12-09 09:00")
    assert (r["end"], r["worked"]) == ("15:00", 390)


def test_presses_after_midnight(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 08:30")
    n = len(W.read(p))
    text, st = W.mark(cfg, p, "wrk", "wrk", "end", at("2026-12-08 00:20"), by="web")
    assert st == "none" and text == "07.12 · 08:30–00:00 · 8 h 30 min" and len(W.read(p)) == n              # nothing is written
    assert W.mark(cfg, p, "wrk", "wrk", "start", at("2026-12-08 00:21"), by="web")[1] == "work"
    assert W.mark(cfg, p, "wrk", "wrk", "end", at("2026-12-08 02:00"), by="web")[1] == "done"
    assert [r["worked"] for r in SC.rows_of(cfg, "wrk", at("2026-12-08 09:00"))] == [510, 99]


def test_a_tap_before_midnight_arrives_after_it(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 08:30")
    assert W.mark(cfg, p, "wrk", "wrk", "end", at("2026-12-08 00:01"), by="web", at=at("2026-12-07 23:59"))[1] == "done"
    r = row(cfg, "2026-12-08 09:00")
    assert (r["end_day"], r["end"], r["worked"], r["stop"], r["src"]) == ("2026-12-07", "23:59", 929, "", "mark")
    start(cfg, "2026-12-09 08:30")
    W.auto_end_due(cfg, p, at("2026-12-10 00:05"))                                       # the stop is written down already
    assert W.mark(cfg, p, "wrk", "wrk", "end", at("2026-12-10 07:30"), by="web", at=at("2026-12-09 18:00"))[1] == "done"
    assert (row(cfg, "2026-12-10 09:00")["end"], row(cfg, "2026-12-10 09:00")["stop"]) == ("18:00", "")


def test_one_question_the_same_day(cfg):
    p = W.events_path(cfg)
    cfg["worktime"]["people"] = {"wrk": "wrk"}
    start(cfg, "2026-12-07 08:30")
    assert W.auto_end_due(cfg, p, at("2026-12-07 17:59")) == [] and W.due_reminders(cfg, p, at("2026-12-07 20:30")) == []
    out = W.auto_end_due(cfg, p, at("2026-12-07 18:00"))
    assert [(w, k) for w, _, k in out] == [("wrk", "ask")] and W.is_ask(out[0][1])
    w = W.wcfg(cfg)
    assert W.asked(p, "wrk", at("2026-12-07 21:00"), w)
    assert W.auto_end_due(cfg, p, at("2026-12-07 22:00")) == [] and W.auto_end_due(cfg, p, at("2026-12-08 08:00")) == []
    assert not W.asked(p, "wrk", at("2026-12-08 00:00"), w)                              # the question ends with the day
    assert not any(e["ev"] == "end" for e in W.read(p))


def test_the_contract_changes_later(cfg):
    p = W.events_path(cfg)
    start(cfg, "2026-12-07 08:30")
    W.auto_end_due(cfg, p, at("2026-12-08 00:01"))
    W.auto_end_due(cfg, p, at("2026-12-08 00:02"))
    assert sum(e["ev"] == "stop" for e in W.read(p)) == 1
    cfg["worktime"]["day_ends"] = {"wrk": "15:00"}
    assert row(cfg, "2026-12-09 09:00")["worked"] == 510
    cfg["worktime"]["day_ends"] = {}                                                     # no time in the contract yet
    start(cfg, "2026-12-09 08:30")
    W.auto_end_due(cfg, p, at("2026-12-10 09:00"))
    assert row(cfg, "2026-12-10 09:00")["stop"] == "none"
    cfg["worktime"]["day_ends"] = {"wrk": "16:00"}                                       # set the same week: the day counts by it
    assert row(cfg, "2026-12-10 09:00")["worked"] == 450


def test_a_correction_wins(cfg):
    start(cfg, "2026-12-07 08:30")
    W.auto_end_due(cfg, W.events_path(cfg), at("2026-12-08 00:01"))
    W.add(W.events_path(cfg), "wrk", "wrk", "fix", "2026-12-08 12:00", date="2026-12-07", end="19:00", why="stayed")
    r = row(cfg, "2026-12-08 12:00")
    assert (r["end"], r["worked"], r["stop"], r["src"]) == ("19:00", 630, "", "fix")


def test_from_leaves_closed_weeks(cfg):
    cfg["worktime"]["midnight"]["from"] = "2026-12-14"
    p = W.events_path(cfg)
    start(cfg, "2026-12-08 22:00")
    W.add(p, "wrk", "wrk", "end", "2026-12-09 02:00", by="web")
    start(cfg, "2026-12-10 08:30")
    start(cfg, "2026-12-14 08:30")
    W.auto_end_due(cfg, p, at("2026-12-15 09:00"))
    assert [(r["state"], r["stop"], r["worked"]) for r in SC.rows_of(cfg, "wrk", at("2026-12-15 09:00"))] == [("done", "", 240), ("noend", "", 0), ("done", "plan", 510)]


def test_month_for_the_accountant(cfg, tmp_path):
    start(cfg, "2026-12-07 08:30")
    now, out = at("2026-12-09 09:00"), str(tmp_path / "m.xlsx")
    W.month_xlsx(cfg, out, "2026-12", now=now)
    ws = openpyxl.load_workbook(out)["Month"]
    assert ws.cell(1, 9).value == "Days by the contract, no end mark" and [c.value for c in ws[2]][1:] == [1, 8.5, 0, 0, 0, 0, 0, 1, 1, 0, 7.5]
    assert [ws.cell(1, k).value for k in (10, 11, 12)] == ["Lunch by the contract h", "Extra h", "Hours to pay"]
    d = W.collect(cfg, now=now)
    assert d["attention"] == [] and all(f["lvl"] == "idle" for f in d["flags"])            # a note by the day, never a warning


def test_explanation_with_hours(cfg):
    cfg["worktime"]["week_auto"] = True
    P, mon, now = C.people(cfg), datetime.date(2026, 12, 7), at("2026-12-09 09:00")
    start(cfg, "2026-12-07 08:30")

    def do(by, now=now, **d):
        return WK.act(cfg, P[by], dict(d, pid="wrk", wk="2026-12-07"), now)
    assert do("wrk", op="note", date="2026-12-07", min="0", text="only words")[0]          # hours only: no words are kept here
    assert do("wrk", op="note", date="2026-12-07", min="121")[0] and do("wrk", op="note", date="2026-12-10", min="60")[0]
    assert do("lead", op="note", date="2026-12-07", min="120")[0]
    assert do("wrk", op="note", date="2026-12-07", min="60")[0] == ""
    assert do("wrk", op="note", date="2026-12-07", min="120")[0] == ""  # replaces the one that waits
    r = WK.week(cfg, "wrk", mon, now)
    assert [x["min"] for x in r["ask"]] == [120] and r["total"] == 510
    assert do("lead", op="approve")[0] and do("wrk", op="submit")[0] == ""
    assert WK.week(cfg, "wrk", mon, at("2026-12-20 09:00"))["status"] == "sub"              # not accepted by silence while it waits
    own, lead = WK.week_html(cfg, r, P["wrk"]), WK.week_html(cfg, r, P["lead"], True)
    assert "waits for a decision" in own and "expl_y" not in own and "expl_y" in lead and "expl_n" in lead
    x = r["ask"][0]["id"]
    assert do("wrk", op="expl_y", id=x)[0]                                               # never one's own
    assert do("lead", op="expl_y", id=x)[0] == "" and do("lead", op="expl_n", id=x)[0]      # one answer
    r = WK.week(cfg, "wrk", mon, now)
    assert (r["total"], r["ask"], r["bonus"][0]["expl"]) == (630, [], x)
    assert do("wrk", op="note", date="2026-12-08", min="-60")[0] == ""
    assert do("lead", op="expl_n", id=WK.week(cfg, "wrk", mon, now)["ask"][0]["id"])[0] == ""
    r = WK.week(cfg, "wrk", mon, now)
    assert r["total"] == 630 and "not accepted" in WK.week_html(cfg, r, P["wrk"])
    assert do("lead", op="approve")[0] == "" and do("wrk", op="note", date="2026-12-07", min="60")[0]      # an approved week is closed
    assert WK.act(cfg, P["boss"], dict(op="note", date="2026-12-07", min="60", pid="boss", wk="2026-12-07"), now)[0] == ""
    assert WK.week(cfg, "boss", mon, now)["total"] == 60                                  # nobody above the manager


def test_lines_leave_with_their_reason(cfg):
    cfg["worktime"]["week_auto"] = False
    P, day = C.people(cfg), datetime.date.today().isoformat()
    WK.act(cfg, P["wrk"], {"op": "note", "pid": "wrk", "date": day, "min": "60"})
    texts = lambda who: [i["text"] for i in CW.my_feed(cfg, P[who])]                      # noqa: E731
    assert WK.NT["en"]["expl"] in texts("lead")
    x = WK.week(cfg, "wrk", WK.monday(datetime.date.today()))["ask"][0]["id"]
    WK.act(cfg, P["boss"], {"op": "expl_n", "pid": "wrk", "id": x})
    assert WK.NT["en"]["expl"] not in texts("lead")                                       # decided by someone else: gone here too
    wk = WK.monday(datetime.date.today()).isoformat()
    WK.act(cfg, P["lead"], {"op": "return", "pid": "wrk", "wk": wk, "why": "Monday"})
    assert WK.NT["en"]["ret"] in texts("wrk")
    WK.act(cfg, P["wrk"], {"op": "submit", "pid": "wrk", "wk": wk})
    assert WK.NT["en"]["ret"] not in texts("wrk")


def test_manager_own_week_refused_writes_nothing(cfg):
    if AB is None:
        pytest.skip("no module of leave in this build")
    absent(cfg, "leave", "2026-12-07", "2026-12-08", "boss")
    start(cfg, "2026-12-07 08:00", "boss")
    W.add(W.events_path(cfg), "boss", "boss", "end", "2026-12-07 12:00", by="web")
    assert WK.act(cfg, C.people(cfg)["boss"], {"op": "submit", "pid": "boss", "wk": "2026-12-07"}, at("2026-12-09 09:00"))[0]
    assert WK.read(cfg) == []


def test_page_after_the_stop(cfg, monkeypatch):
    start(cfg, "2026-12-07 14:33")
    start(cfg, "2026-12-08 18:34")
    u = C.people(cfg)["wrk"]
    now = at("2026-12-09 09:00")
    s = CW.time_now(cfg, u, now)
    assert s["state"] == "none" and s["text"] == "08.12 · 18:34–00:00 · 0 min"
    assert CW.time_ask(cfg, u) == ""                                                    # no question about the past, on any day
    assert CW.time_now(cfg, u, at("2026-12-10 09:00"))["text"] == "No marks today"
    start(cfg, "2026-12-09 08:30")
    assert CW.time_now(cfg, u, at("2026-12-09 09:30"))["state"] == "work"


def test_team_card_has_the_working_time(cfg):
    import team as T
    d = {"name": "Anna TEST", "role": "worker", "reports_to": "boss", "time": True, "day_start": "08:30", "day_end": "17:00", "sat_start": "", "sat_end": ""}
    err, f = T._check(d, {"boss": {"name": "Boss TEST"}})
    assert err is None and (f["day_start"], f["day_end"], f["sat_end"]) == ("08:30", "17:00", "")
    assert T._check(dict(d, day_end=""), {"boss": {}})[0] == "day_t" and T._check(dict(d, day_end="25:00"), {"boss": {}})[0] == "day_t"
    old = {k: v for k, v in d.items() if not k.startswith(("day_", "sat_"))}
    assert "day_end" not in T._check(old, {"boss": {}})[1]                               # an older page: the time stays as it was


@pytest.mark.skipif(AB is None, reason="no module of leave in this build")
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


@pytest.mark.skipif(AB is None, reason="no module of leave in this build")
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


def test_a_corrected_day_and_its_reason_are_in_the_journal(cfg):
    import journal
    P, now, day = C.people(cfg), datetime.datetime.now(), datetime.date.today()
    W.add(W.events_path(cfg), "wrk", "wrk", "start", f"{day} 00:01", by="web")
    assert WK.act(cfg, P["lead"], {"op": "fix", "pid": "wrk", "date": day.isoformat(), "start": "00:01", "end": "00:02", "why": "TEST reason"}, now)[0] == ""
    assert "TEST reason" not in WK.page_team(cfg, P["boss"], WK.monday(day))
    assert any(r[2] == "week" and r[3] == "Lead TEST" and "TEST reason" in r[4] and "Anna TEST" in r[4] for r in journal.rows(cfg, day, day))


def test_one_schedule_of_the_company_and_only_the_difference_of_a_person(cfg):
    import team as T
    cfg["worktime"].pop("day_start"), cfg["worktime"].pop("day_ends")
    cfg["worktime"]["lunch_min"] = 0
    p = W.events_path(cfg)
    for d in ("2026-12-03 08:30", "2026-12-05 09:00", "2026-12-06 09:00"):                 # Thursday, Saturday, Sunday, never ended
        W.add(p, "wrk", "wrk", "start", d, by="web")
    now = at("2026-12-07 08:00")
    row = lambda: [(r["worked"], r["stop"]) for r in W.days(W.read(p), now, W.wcfg(cfg)) if r["who"] == "wrk"]
    assert [x[1] for x in row()] == ["none"] * 3
    P, wk = C.people(cfg), datetime.date(2026, 11, 30)
    r = WK.week(cfg, "wrk", wk, now)
    assert WK.week_html(cfg, r, P["boss"], True).count("no schedule set") == 3 and "no schedule set" not in WK.week_html(cfg, r, P["wrk"])
    for bad in ({"day_start": "08:30"}, {"day_start": "8", "day_end": "17:00", "work_days": "01234"}, {"day_start": "08:30", "day_end": "17:00", "work_days": ""},
                {"day_start": "08:30", "day_end": "17:00", "work_days": "01234", "lunch_min": "7"}, {"day_start": "08:30", "day_end": "17:00", "work_days": "012345", "sat_start": "09:00"}):
        assert T.op(cfg, dict(bad, op="sched"))[0] == 400
    ok = {"op": "sched", "day_start": "08:30", "day_end": "17:00", "work_days": "01234", "lunch_min": "30", "sat_start": "09:00", "sat_end": "13:00"}
    st, j = T.op(cfg, ok)
    assert st == 200 and j["sched"] == {"day_start": "08:30", "day_end": "17:00", "sat_start": "", "sat_end": "", "work_days": "01234", "lunch_min": 30}
    assert row() == [(510, "plan"), (0, "off"), (0, "off")] and WK.lunch_cfg(cfg, "wrk")[0] == 30
    assert T.view(cfg)["sched"]["day_end"] == "17:00"
    T.op(cfg, dict(ok, work_days="0123456"))                                             # a Saturday with its own time, Sunday as the others
    assert row() == [(510, "plan"), (240, "plan"), (480, "plan")]
    T.save(cfg, {"wrk": {"name": "wrk", "time": True, "worktime_who": "wrk", "day_start": "10:00", "work_days": "01234"}})
    assert row() == [(420, "plan"), (0, "off"), (0, "off")]                               # only the difference: a later start, no weekend
    T.save(cfg, {"wrk": {"name": "wrk", "time": True, "worktime_who": "wrk", "day_hours": "free"}})
    assert "wrk" not in W.day_ends(cfg) and row()[0] == (0, "none")                       # no norm: the schedule is not theirs


def test_a_later_change_of_the_company_schedule_does_not_change_the_counted_days(cfg):
    import team as T
    cfg["worktime"].pop("day_start"), cfg["worktime"].pop("day_ends")
    p, now = W.events_path(cfg), at("2026-12-04 08:00")
    W.add(p, "wrk", "wrk", "start", "2026-12-03 08:30", by="web")
    W.keep_stops(p, W.wcfg(cfg), now)                                                      # no schedule yet: nothing is written down
    ok = {"op": "sched", "day_start": "08:30", "day_end": "17:00", "work_days": "01234", "lunch_min": "0"}
    T.op(cfg, ok)
    W.keep_stops(p, W.wcfg(cfg), now)
    T.op(cfg, dict(ok, day_end="20:00"))
    assert [r["worked"] for r in W.days(W.read(p), now, W.wcfg(cfg))] == [510]
