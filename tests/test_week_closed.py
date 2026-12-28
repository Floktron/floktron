# -*- coding: utf-8 -*-
"""A decision is taken once, and a closed week keeps its figures and its rules (scripts/week.py) — TEST · FICTIONAL, no network."""
import datetime
import multiprocessing
import os
import sys
import threading

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_shift_check import at, make, start  # noqa: E402
import channels as C  # noqa: E402
import team as T  # noqa: E402
import week as WK  # noqa: E402
import worktime as W  # noqa: E402

SCHED = {"op": "sched", "day_start": "08:30", "day_end": "17:00", "work_days": "01234", "lunch_min": "0"}


@pytest.fixture
def cfg(tmp_path):
    return make(tmp_path)


def user(c, pid):
    return dict(C.people(c)[pid], id=pid)


def ask(c, date, m, now):
    return WK.act(c, user(c, "wrk"), {"op": "note", "date": date, "min": m}, at(now))


def month(c, tmp_path, m):
    W.month_xlsx(c, str(tmp_path / "m.xlsx"), m)
    return [[x.value for x in r] for r in openpyxl.load_workbook(tmp_path / "m.xlsx")["Month"].iter_rows()][1:]


def by_contract(c):
    for k in ("day_start", "day_ends"):
        c["worktime"].pop(k)
    assert T.op(c, SCHED)[0] == 200


def day(c, date):
    p = W.events_path(c)
    W.add(p, "wrk", "Anna TEST", "start", date + " 08:30", by="web")
    W.add(p, "wrk", "Anna TEST", "end", date + " 17:00", by="web")


def _accept(c, who, ref, gate, out):
    gate.wait()
    out.put(WK.act(c, user(c, who), {"op": "expl_y", "pid": "wrk", "id": ref}, at("2026-12-15 21:00"))[0])


@pytest.mark.parametrize("kind", ["thread", "process"])
def test_two_accept_at_once_one_line(cfg, kind):
    if kind == "process" and "fork" not in multiprocessing.get_all_start_methods():
        pytest.skip("no fork here")
    M = multiprocessing.get_context("fork") if kind == "process" else threading
    import queue
    for n in range(4):
        d = f"2026-12-{14 + n}"
        ask(cfg, d, 60, "2026-12-17 20:00")
        ref = [x["id"] for x in WK.explanations(WK.read(cfg), "wrk", d, d)][-1]
        gate, out = M.Barrier(2), M.Queue() if kind == "process" else queue.Queue()
        T_ = [(M.Process if kind == "process" else M.Thread)(target=_accept, args=(cfg, w, ref, gate, out)) for w in ("lead", "boss")]
        [t.start() for t in T_]
        got = sorted(out.get(timeout=20) for _ in T_)
        [t.join() for t in T_]
        assert got == sorted(["", WK.tx(cfg)["x_gone"]])
        assert len([x for x in WK.read(cfg) if x["op"] == "bonus" and x["date"] == d]) == 1


def test_accepted_hours_without_marks_have_a_row(cfg, tmp_path):
    ask(cfg, "2026-12-15", 480, "2026-12-15 20:00")
    ref = WK.explanations(WK.read(cfg), "wrk", "0", "9")[0]["id"]
    assert not WK.act(cfg, user(cfg, "lead"), {"op": "expl_y", "pid": "wrk", "id": ref}, at("2026-12-15 21:00"))[0]
    rows = month(cfg, tmp_path, "2026-12")
    assert len(rows) == 1 and "Anna TEST" in map(str, rows[0]) and "8" in str(rows[0][-1])


@pytest.mark.parametrize("closed", ["approve", "term", "before"])
def test_a_new_lunch_does_not_touch_a_closed_week(cfg, tmp_path, closed):
    by_contract(cfg)
    day(cfg, "2026-11-17")
    if closed == "term":
        cfg["worktime"]["week_auto"] = True
    else:
        assert not WK.act(cfg, user(cfg, "lead"), {"op": "approve", "pid": "wrk", "wk": "2026-11-16"}, at("2026-11-24 09:00"))[0]
    if closed == "before":                               # an approval written before the rules were kept with it
        L = WK.read(cfg)
        os.remove(WK.log_path(cfg))
        for x in L:
            x.pop("rules", None)
            WK.append(cfg, x)
    mon = datetime.date(2026, 11, 16)

    def look():
        r = WK.week(cfg, "wrk", mon, at("2026-12-26 09:00"))
        return month(cfg, tmp_path, "2026-11"), r["status"], r["lunch"], r["norm"]
    a = look()
    assert a[1] == ("ok" if closed != "term" or WK.auto(cfg) else "draft")
    assert T.op(cfg, dict(SCHED, lunch_min="60"))[0] == 200
    if a[1] == "ok":
        assert look() == a
    assert WK.rules_now(cfg, "wrk")["lunch"][0] == 60    # an open week goes by the new one


def test_a_stop_is_kept_under_the_linked_id(tmp_path):
    c = make(tmp_path)
    c["channels"]["people"]["wrk"]["worktime_who"] = "777"
    c["worktime"]["day_ends"]["777"] = c["worktime"]["day_ends"].pop("wrk")
    start(c, "2026-12-01 08:30", "wrk")
    p = W.events_path(c)

    def look():
        return [(r["worked"], r["stop"]) for r in W.days(W.read(p), at("2026-12-10 09:00"), W.wcfg(c), (), W.links(c))]
    a = look()
    W.auto_end_due(c, p, at("2026-12-10 09:00"))
    W.auto_end_due(c, p, at("2026-12-20 09:00"))
    assert look() == a and a[0][0] > 0


def test_hours_asked_for_an_old_week_wait_until_answered(cfg):
    now = datetime.datetime.now()
    d = (now - datetime.timedelta(days=60)).date()
    assert not WK.act(cfg, user(cfg, "wrk"), {"op": "note", "date": d.isoformat(), "min": 60})[0]
    assert WK.counts(cfg, user(cfg, "lead"))["expl"] == 1
    page = "w=" + WK.monday(d).isoformat()
    assert page in WK.page_team(cfg, user(cfg, "lead"), WK.monday(now.date())) or page in WK.page_past(cfg, user(cfg, "lead"))
    far = WK.monday(now.date()) - datetime.timedelta(days=7 * WK.PAST_WEEKS + 1)
    assert WK.act(cfg, user(cfg, "wrk"), {"op": "note", "date": far.isoformat(), "min": 60})[0]      # no page shows that week


def test_no_such_date_and_no_such_schedule(cfg):
    for d in ("2026-02-31", "2026-13-40", "", "x"):
        assert ask(cfg, d, 60, "2026-12-22 09:00")[0]
        assert WK.act(cfg, user(cfg, "lead"), {"op": "fix", "pid": "wrk", "date": d, "start": "08:00", "why": "x"}, at("2026-12-22 09:00"))[0]
    for x in ({"day_start": ["1"]}, {"work_days": [0, 1]}, {"lunch_min": {"a": 1}}, {"day_start": "17:00", "day_end": "17:00"},
              {"sat_start": "09:00", "sat_end": "09:00"}):
        assert T.op(cfg, dict(SCHED, **x))[0] == 400, x
