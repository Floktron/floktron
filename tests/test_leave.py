# -*- coding: utf-8 -*-
"""Leave asked for by a person and decided by the manager, the card of one person (scripts/leave.py, scripts/person_card.py).
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import datetime
import io
import json
import os
import re
import sys

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import absences as AB  # noqa: E402
import at_rest  # noqa: E402
import books_pack as BP  # noqa: E402
import channels as C  # noqa: E402
import country_rules as CR  # noqa: E402
import dashboard  # noqa: E402,F401
import journal as JN  # noqa: E402
import leave as LV  # noqa: E402
import person_card as PCD  # noqa: E402
import receipts as RC  # noqa: E402
import team as TM  # noqa: E402
import team_chat as TC  # noqa: E402
import week as WK  # noqa: E402
import who_where as WW  # noqa: E402
import worktime as WT  # noqa: E402
from test_receipts import cfg, feed, hand_in, serve  # noqa: E402,F401

D = datetime.date
T = D(2026, 12, 1)
EN = LV.TX["en"]


@pytest.fixture
def c(cfg):  # noqa: F811
    cfg["absences"] = {"enabled": True}
    cfg["company"]["country"] = "LV"
    AB._HITS.clear()
    BP._HITS.clear()
    LV._TICK.clear()
    return cfg


def do(c, by, op, today=T, **k):
    return LV.act(c, C.people(c)[by], dict(k, op=op), today)


def iso(a, b):
    return [x.isoformat() for x in CR.span(a, b)]


JAN = iso(D(2027, 1, 5), D(2027, 1, 14))


def one(c):
    return LV.open_asks(c)[0]


# ------------------------------------------------------------------ the request and the answer
def test_request_then_the_manager_takes_two_days_off(c):
    assert do(c, "w1", "ask", days=JAN) == ""
    assert feed(c, "boss") == [LV.NT["en"]["ask"]] and feed(c, "lead1") == [LV.NT["en"]["team"]] and not AB.load(c)[0]      # nothing is written before the answer
    a = one(c)
    assert do(c, "w1", "ans", id=a["id"], no=[]) == EN["e_who"] and do(c, "lead1", "ans", id=a["id"], no=[]) == EN["e_who"]
    assert do(c, "boss", "ans", id=a["id"], no=["2027-01-20"]) == EN["e_days"]
    assert do(c, "boss", "ans", id=a["id"], no=["2027-01-11", "2027-01-12"]) == ""
    assert sorted((r["a"], r["b"], r["kind"], r["pid"]) for r in AB.load(c)[0].values()) == [(D(2027, 1, 5), D(2027, 1, 10), "leave", "w1"), (D(2027, 1, 13), D(2027, 1, 14), "leave", "w1")]
    assert feed(c, "w1") == [LV.NT["en"]["ans"]] and do(c, "boss", "ans", id=a["id"], no=[]) == EN["e_gone"]
    html, data = LV.page_me(c, C.people(c)["w1"], T)
    assert EN["part"] in html and "11.01 – 12.01.2027" in html and "2027-01-11" not in data["taken"] and "2027-01-05" in data["taken"]


def test_refused_request_writes_no_leave_and_own_request_needs_another_manager(c):
    assert do(c, "w1", "ask", days=JAN) == "" and do(c, "boss", "ans", id=one(c)["id"], no=JAN) == ""
    assert not AB.load(c)[0] and EN["no"] in LV.page_me(c, C.people(c)["w1"], T)[0]
    assert do(c, "boss", "ask", days=JAN) == "" and do(c, "boss", "ans", id=one(c)["id"], no=[]) == EN["e_self"]


def test_days_are_checked(c):
    for bad in (None, [], "2027-01-05", ["x"], [5], ["2026-11-30"], ["2029-01-01"], iso(D(2027, 1, 4), D(2027, 4, 4))):
        assert do(c, "w1", "ask", days=bad) == EN["e_days"], bad
    assert do(c, "w1", "ask", days=["2027-01-01"]) == EN["e_days"]                 # a public holiday alone is not a leave day
    assert do(c, "w1", "ask", days=JAN) == "" and "05.01.2027" in do(c, "w1", "ask", days=["2027-01-05"])
    assert do(c, "w2", "drop", id=one(c)["id"]) == EN["e_gone"] and do(c, "w1", "drop", id=one(c)["id"]) == "" and not LV.open_asks(c)
    assert do(c, "w1", "ask", days=JAN) == ""                                      # days taken back are free again
    assert AB.act(c, "acc", {"op": "add", "pid": "w1", "kind": "leave", "a": "2027-01-06", "b": "2027-01-06"}, T) == ""
    assert "already" in do(c, "boss", "ans", id=one(c)["id"], no=[]) and len(AB.load(c)[0]) == 1       # written meanwhile by the accountant
    for n in range(LV.MAX_OPEN - 1):
        assert do(c, "w1", "ask", days=[f"2027-02-{n + 1:02d}"]) == ""
    assert do(c, "w1", "ask", days=["2027-02-20"]) == EN["e_open"]


def test_a_holiday_inside_does_not_break_the_leave(c):
    assert do(c, "w1", "ask", days=iso(D(2026, 12, 21), D(2027, 1, 3))) == ""
    a = one(c)
    assert len(a["days"]) == 9 and do(c, "boss", "ans", id=a["id"], no=[]) == ""   # 24–26, 31 December and 1 January are not leave days
    r = list(AB.load(c)[0].values())
    assert [(x["a"], x["b"]) for x in r] == [(D(2026, 12, 21), D(2027, 1, 3))] and AB.count(c, r[0], D(2026, 12, 1), D(2027, 1, 31), T)["leave"] == 9


# ------------------------------------------------------------------ the hint
def hints(c, today=T):
    log = AB.ops(c)
    recs, bal, _ = AB.load(c, log)
    return LV.check(c, one(c), recs, LV.state(c, log), bal, AB.starts(c, log), today)


def test_the_hint_sees_crew_and_important_days_but_forbids_nothing(c):
    P = c["channels"]["people"]
    for k in ("lead2", "lead3"):
        P[k] = {"name": k + " TEST (fictional)", "channel": "web", "chat": True, "role": "lead", "team": k, "reports_to": "boss"}
    TC.sync(c)
    assert do(c, "lead1", "ask", days=JAN) == "" and hints(c) == []
    assert AB.act(c, "acc", {"op": "add", "pid": "lead2", "kind": "leave", "a": "2027-01-11", "b": "2027-01-17"}, T) == ""
    assert do(c, "w1", "busy", a="2027-01-11", text="Handover") == EN["e_who"] and do(c, "boss", "busy", a="2027-01-11", b="2027-01-12", text="H") == EN["e_text"]
    assert do(c, "boss", "busy", a="2027-01-11", b="2027-01-12", text="Handover <b>", team="Crew TEST") == ""
    assert [h for h, _ in hints(c)] == [EN["h_few"].format(d="11.01 – 14.01.2027", n=1, m=3), EN["h_busy"].format(d="11.01 – 12.01.2027", x="Handover <b>")]
    html = LV.page_team(c, C.people(c)["boss"], T)
    assert "Handover &lt;b&gt;" in html and "<b>." not in html and html.count('class="d"') == 4
    assert "2027-01-11" in LV.page_me(c, C.people(c)["w1"], T)[1]["busy"] and LV.page_me(c, C.people(c)["w2"], T)[1]["busy"] == []
    assert "Handover" not in LV.page_me(c, C.people(c)["w1"], T)[0]                # people see only the dot
    assert do(c, "boss", "ans", id=one(c)["id"], no=[]) == ""                      # the manager may approve all the same
    bid = next(iter(LV.state(c)["busy"]))
    assert do(c, "boss", "free", id=bid) == "" and do(c, "boss", "free", id=bid) == EN["e_gone"]


def test_the_hint_about_law_and_balance(c):
    assert AB.act(c, "acc", {"op": "start", "pid": "w2", "date": "2026-08-03", "trial": "2026-11-02"}, T) == ""
    assert do(c, "w2", "ask", days=iso(D(2027, 1, 4), D(2027, 1, 18))) == ""
    h = [x for x, _ in hints(c)]
    assert EN["h_early"].format(d="03.02.2027") in h and any(x.startswith("Part of it is taken in advance: 15 asked, 9") for x in h) and len(h) == 2      # 15 days in a row: the long part is there


def start(c, pid="w1", day="2026-06-01"):
    assert AB.act(c, "acc", {"op": "start", "pid": pid, "date": day}, T) == ""


def yr(c, pid="w1", day=T, today=T):
    log = AB.ops(c)
    recs, bal, _ = AB.load(c, log)
    return LV.year(c, pid, recs, bal, AB.starts(c, log), day, today, LV.waiting(LV.state(c, log), pid))


def test_single_days_run_out_and_two_weeks_stay_whole(c):
    start(c)
    y = yr(c)
    assert (y["a"], y["b"], y["left"], y["free"], y["need"]) == (D(2026, 6, 1), D(2027, 5, 31), 28, 14, True)
    assert do(c, "w1", "ask", days=iso(D(2026, 12, 7), D(2026, 12, 8))) == "" and yr(c)["free"] == 12     # a request that waits already counts
    assert do(c, "boss", "ans", id=one(c)["id"], no=[]) == "" and yr(c)["free"] == 12
    assert do(c, "w1", "ask", days=iso(D(2027, 2, 1), D(2027, 2, 12))) == "" and yr(c)["free"] == 0
    assert do(c, "boss", "ans", id=one(c)["id"], no=[]) == ""
    no = EN["only"].format(f=0, n=14, d="31.05.2027")
    assert do(c, "w1", "ask", days=["2027-01-20"]) == no and do(c, "w1", "ask", days=iso(D(2027, 1, 18), D(2027, 1, 30))) == no
    assert do(c, "w1", "ask", days=iso(D(2027, 5, 25), D(2027, 6, 7))) == no                              # half of it would fall into the next year
    assert do(c, "w1", "ask", days=iso(D(2027, 1, 4), D(2027, 1, 17))) == ""
    a = one(c)
    html = LV.page_team(c, C.people(c)["boss"], T)
    assert EN["p_in"].format(n=14) in html and EN["e_solid"].format(n=14) in html and 'class="lvd" hidden' in html
    assert do(c, "boss", "ans", id=a["id"], no=["2027-01-04"]) == EN["e_solid"].format(n=14)
    assert do(c, "boss", "ans", id=a["id"], no=[]) == "" and yr(c)["done"] and yr(c)["left"] == 0
    assert EN["y_done"].format(n=14) in LV.page_me(c, C.people(c)["w1"], T)[0]


def test_two_weeks_first_then_the_rest_is_free(c):
    start(c)
    html, data = LV.page_me(c, C.people(c)["w1"], T)
    assert 'data-mode="b"' in html and data["n"] == 14 and data["years"][0] == {"a": "2026-06-01", "b": "2027-05-31", "need": True, "free": 14, "left": 28}
    assert do(c, "w1", "ask", days=iso(D(2026, 12, 21), D(2027, 1, 8))) == ""                             # 5 holidays inside do not break the row
    assert len(one(c)["days"]) == 14 and do(c, "boss", "ans", id=one(c)["id"], no=[]) == ""
    assert yr(c)["done"] and yr(c)["free"] == 14 and 'data-mode="b"' not in LV.page_me(c, C.people(c)["w1"], T)[0]
    assert do(c, "w1", "ask", days=["2027-02-01"]) == ""


def test_an_urgent_day_does_not_eat_the_two_weeks(c):
    start(c)
    assert AB.act(c, "acc", {"op": "add", "pid": "w1", "kind": "leave", "a": "2026-11-02", "b": "2026-11-13"}, T) == ""
    assert AB.act(c, "acc", {"op": "add", "pid": "w1", "kind": "leave", "a": "2026-11-16", "b": "2026-11-17"}, T) == "" and yr(c)["free"] == 0
    assert do(c, "w1", "personal", day="2026-12-02") == "" and do(c, "boss", "ans", id=one(c)["id"], how="leave") == EN["e_nofree"].format(n=14)
    assert do(c, "boss", "ans", id=one(c)["id"], how="unpaid") == ""


def test_the_accountant_says_that_the_two_weeks_were_taken(c):
    start(c, day="2020-06-01")
    assert yr(c) is None and do(c, "w1", "ask", days=["2027-02-01"]) == ""                                # no balance: nothing to count from
    assert AB.act(c, "acc", {"op": "bal", "pid": "w1", "date": "2026-12-01", "days": "-4", "norm": "28"}, T) == ""
    assert yr(c)["odd"] and not yr(c)["need"] and "too few days are left" in PCD.page(c, C.people(c)["acc"], "w1", "2026-12", T)
    assert AB.act(c, "acc", {"op": "bal", "pid": "w1", "date": "2026-12-01", "days": "-4", "norm": "28", "part": "1"}, T) == ""
    assert yr(c)["done"] and "too few days" not in PCD.page(c, C.people(c)["acc"], "w1", "2026-12", T) and yr(c, day=D(2027, 7, 1))["need"]
    late = D(2027, 5, 25)                                                                                # 14 days do not fit into the year any more: nothing is forced
    start(c, "w2")
    assert not yr(c, "w2", late, late)["need"] and yr(c, "w2", D(2027, 5, 18), D(2027, 5, 18))["need"]


# ------------------------------------------------------------------ illness, a personal day, later
def test_illness_is_only_a_day(c):
    assert do(c, "w1", "sick", diagnosis="flu") == ""
    r = next(iter(AB.load(c)[0].values()))
    assert (r["kind"], r["a"], r["b"]) == ("sick", T, None) and "flu" not in json.dumps(AB.ops(c)[0])
    assert feed(c, "boss") == feed(c, "acc") == [LV.NT["en"]["new"]] and "ill" not in feed(c, "boss")[0].lower().split()
    assert "already" in do(c, "w1", "sick") and do(c, "w2", "unsick", id=r["id"]) == EN["e_gone"]
    assert do(c, "w1", "unsick", id=r["id"], today=T + datetime.timedelta(days=1)) == EN["e_gone"] and do(c, "w1", "unsick", id=r["id"]) == "" and not AB.load(c)[0]
    assert AB.act(c, "acc", {"op": "add", "pid": "w1", "kind": "sick", "a": "2026-12-01"}, T) == ""
    assert do(c, "w1", "unsick", id=next(iter(AB.load(c)[0]))) == EN["e_gone"]     # the accountant's line is not the person's to take off


def test_a_personal_day_is_decided_by_the_manager(c):
    assert do(c, "w1", "personal", day="2027-01-20") == EN["e_days"] and do(c, "w1", "personal", day="2026-12-02") == ""
    assert do(c, "boss", "ans", id=one(c)["id"], no=[]) == EN["e_days"] and do(c, "boss", "ans", id=one(c)["id"], how="unpaid") == ""
    assert [(r["kind"], r["a"], r["b"]) for r in AB.load(c)[0].values()] == [("unpaid", D(2026, 12, 2), D(2026, 12, 2))]
    assert do(c, "w1", "personal", day="2026-12-03") == "" and do(c, "boss", "ans", id=one(c)["id"], how="no") == "" and len(AB.load(c)[0]) == 1


def test_reminders_come_once(c):
    assert CR.first_leave(CR.RULES["LV"], D(2026, 8, 31)) == D(2027, 2, 28)
    assert AB.act(c, "acc", {"op": "start", "pid": "w1", "date": "2026-06-01"}, T) == ""
    at = lambda d: LV.tick(c, datetime.datetime.combine(d, datetime.time(9)), force=True)  # noqa: E731
    assert at(D(2026, 10, 30)) == 0 and at(D(2026, 11, 1)) == 1 and at(D(2026, 11, 2)) == 0 and at(T) == 1 and at(D(2026, 12, 2)) == 0
    assert feed(c, "w1") == [LV.NT["en"]["soon"].format(d="01.12.2026"), LV.NT["en"]["now"]]
    assert do(c, "w1", "later", m=2) == EN["e_days"] and do(c, "w1", "later", m=3) == "" and "01.03.2027" in LV.page_me(c, C.people(c)["w1"], T)[0]
    assert at(D(2027, 2, 28)) == 0 and at(D(2027, 3, 1)) == 1 and at(D(2027, 3, 2)) == 1 and at(D(2027, 3, 3)) == 0 and feed(c, "w1")[-1] == LV.NT["en"]["part"].format(d="31.05.2027")
    c["absences"]["enabled"] = False
    assert LV.tick(c, force=True) == 0 and LV.dash(c) is None


def test_log_is_encrypted_and_the_journal_has_no_names(c, monkeypatch):
    assert do(c, "w1", "ask", days=JAN) == "" and LV.dash(c)["wait"] == 1
    with open(JN.path(c), encoding="utf-8") as f:
        j = f.read()
    assert "R-" in j and "Pēteris" not in j and "leave" not in j.lower()
    if at_rest.on():
        with open(AB.path(c), encoding="utf-8") as f:
            assert '"w1"' not in f.read()            # with the quotes: cipher text may hold the two letters by chance
    monkeypatch.setattr(at_rest, "state", lambda: "lost")
    assert do(c, "w2", "ask", days=JAN) == AB.TX["en"]["lost"]


# ------------------------------------------------------------------ the card of one person
def test_card_and_file_of_one_person(c):
    wt = c["worktime"] = {"enabled": True, "week": True, "file": os.path.join(C.data_dir(c), "worktime.jsonl"), "lunch_min": 30}
    c["channels"]["people"]["w1"]["time"] = True
    TC.sync(c)
    for who, nm in (("w1", "Pēteris TEST (fictional)"), ("w2", "Olga TEST (fictional)")):
        WT.add(wt["file"], who, nm, "start", "2026-11-03 08:00")
        WT.add(wt["file"], who, nm, "end", "2026-11-03 16:30")
    acc = C.people(c)["acc"]
    page = PCD.page(c, acc, "w1", "2026-11", T)
    assert "Missing: 2" in page and "The first working day is not entered." in page and "Week from 02.11.2026: not submitted." in page
    assert AB.act(c, "acc", {"op": "start", "pid": "w1", "date": "2026-06-01", "trial": "2026-08-31"}, T) == ""
    assert AB.act(c, "acc", {"op": "start", "pid": "w1", "date": "2026-06-01", "trial": "2027-08-31"}, T) == AB.TX["en"]["e_day"]
    assert AB.act(c, "acc", {"op": "add", "pid": "w1", "kind": "sick", "a": "2026-11-11", "b": "2026-11-13"}, T) == ""
    assert WK.act(c, C.people(c)["boss"], {"op": "approve", "pid": "w1", "wk": "2026-11-02"})[0] in ("", None)
    page = PCD.page(c, acc, "w1", "2026-11", T)
    assert "Everything is here" in page and "<b>8</b><small>all approved</small>" in page           # 8:30 less half an hour of lunch
    assert "<b>28 d.</b>" in page and "Leave left until 31.05.2027" in page and "<b>3 d.</b><small>11.11.2026 – 13.11.2026</small>" in page and "probation is over" in page
    hand_in(c)
    day = RC.mine(c, "w1")[0]["day"]
    m = D.fromisoformat(day).replace(day=1)
    page = PCD.page(c, acc, "w1", f"{m:%Y-%m}", D.fromisoformat(day))
    assert "1 more not finished" in page and re.search(r"Receipt [\d.]+, [\d.]+ .+: waits for confirmation\.", page)
    end = (m + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1)
    wb = openpyxl.load_workbook(io.BytesIO(JN.book(AB.person_xlsx(c, acc, "w1", min(m, D(2026, 11, 1)), max(end, D(2026, 11, 30))))))
    S = {s.title: [list(r) for r in s.iter_rows(values_only=True)] for s in wb}
    assert set(S) == {"People", "Absences", "Receipts"} and S["People"][1][:3] == ["Pēteris TEST (fictional)", 1, 8] and S["People"][1][8] == 3
    assert "Olga" not in str(S) and len(S["Receipts"]) == 2 and len(S["Absences"]) == 2


def test_the_head_of_the_card_and_the_first_day_from_the_team_form(c, monkeypatch):
    acc = C.people(c)["acc"]
    page = PCD.page(c, acc, "w1", "2026-12", T)
    assert "Enter the first working day" in page and 'data-dm="w1"' in page and "tel:" not in page and PCD.TX["en"]["nophone"] in page and "/m/receipts?g=acc\"" not in page
    assert TM.http(c, "GET")[1]["starts"] == {} and "starts" not in (TM.lead_view(c, "lead1") or {})
    new = {"op": "add", "name": "Zane Nova TEST", "phone": "+371 20000000", "role": "worker", "start": "2026-06-01"}
    assert TM.http(c, "POST", dict(new, start="1900-01-01"))[1]["error"] == "start"
    st, r = TM.http(c, "POST", new)
    assert st == 200 and AB.starts(c)[r["id"]]["date"] == D(2026, 6, 1) and TM.http(c, "GET")[1]["starts"] == {r["id"]: "2026-06-01"}
    page = PCD.page(c, acc, r["id"], "2026-12", T)
    assert 'href="tel:+37120000000"' in page and "Works from <b>01.06.2026</b>" in page
    n = len(AB.ops(c)[0])
    assert TM.http(c, "POST", dict(new, op="edit", id=r["id"]))[0] == 200 and len(AB.ops(c)[0]) == n                   # the same day is not written twice
    assert "+37120000000" not in str(AB.person_xlsx(c, acc, r["id"], D(2026, 12, 1), D(2026, 12, 31)))
    assert 'href="/m/leave"' in RC.page_list(c, C.people(c)["w1"], "") and "/m/leave" in WK.page_me(c, C.people(c)["w1"], D(2026, 11, 30))
    c["absences"]["enabled"] = False
    assert "/m/leave" not in RC.page_list(c, C.people(c)["w1"], "") + WK.page_me(c, C.people(c)["w1"], D(2026, 11, 30)) and "starts" not in TM.http(c, "GET")[1]


def test_who_is_where_shows_a_lead_only_their_own_people(c):
    c["channels"]["people"]["w2"].update(reports_to="lead1", team=c["channels"]["people"]["w1"]["team"])
    TC.sync(c)
    P = C.people(c)
    assert WW.scope(c, P["boss"]) >= {"w1", "w2", "lead1"} and "w1" in WW.scope(c, P["lead1"]) and "boss" not in WW.scope(c, P["lead1"])
    assert WW.scope(c, P["w1"]) == set() and WW.leads_of(c, "w1") == ["lead1"]
    c["channels"]["people"]["w9"] = {"name": "Uldis TEST (fictional)", "channel": "web", "chat": True, "role": "worker", "team": "Other TEST", "reports_to": "boss"}
    TC.sync(c)
    P = C.people(c)
    assert do(c, "w1", "ask", days=iso(D(2027, 1, 11), D(2027, 1, 12))) == ""
    assert feed(c, "lead1") == [LV.NT["en"]["team"]] and "leave" not in feed(c, "lead1")[0]
    a = one(c)
    assert do(c, "w2", "cover", id=a["id"], who="w2") == EN["e_gone"] and do(c, "lead1", "cover", id=a["id"], who="w1") == WW.TX["en"]["e_cover"] == do(c, "lead1", "cover", id=a["id"], who="w9")
    assert do(c, "lead1", "cover", id=a["id"], who="w2") == "" and do(c, "lead1", "ans", id=a["id"], no=[]) == EN["e_who"]
    assert do(c, "lead1", "trip", pid="w2", a="2027-01-12") == EN["e_who"] and do(c, "boss", "trip", pid="w2", a="2027-01-12", b="2027-01-15") == ""
    page = LV.page_team(c, P["boss"], T)
    n = P["w2"]["name"]
    assert "stands in: " + n in page and "is away too: 12.01.2027" in page
    page = WW.page(c, P["lead1"], "2027-01-12", T)
    assert "asks for days" in page and "Business trip until 15.01.2027" in page and "/m/books/person" not in page and "Uldis" not in page and 'data-op="trip"' not in page
    assert "Uldis" in WW.page(c, P["boss"], "2027-01-12", T) and "<small>−1?</small>" in page
    assert do(c, "boss", "ans", id=a["id"], no=[]) == "" and "stands in: " + n in WW.page(c, P["lead1"], "2027-01-11", T)
    b0 = AB.balance(c, {"date": D(2026, 6, 1), "days": 0.0, "norm": 28}, [r for r in AB.load(c)[0].values() if r["pid"] == "w2"], D(2027, 1, 31))
    assert b0 == round(28 * 245 / 365, 1)                                          # a trip takes no leave


def test_a_lead_does_not_learn_that_somebody_is_ill(c):
    c["channels"]["people"]["w2"].update(reports_to="lead1")
    TC.sync(c)
    assert do(c, "w1", "sick") == "" and feed(c, "lead1") == [LV.NT["en"]["who"]]
    P = C.people(c)
    for d in ("", "2026-12-01", "zz", "2050-01-01"):
        page = WW.page(c, P["lead1"], d, T)
        assert "ick leave" not in page and "🤒" not in page and " · away" in page
    assert "Sick leave" in WW.page(c, P["boss"], "", T)
    assert AB.act(c, "acc", {"op": "add", "pid": "w2", "kind": "unpaid", "a": "2026-12-01", "b": "2026-12-04"}, T) == ""
    assert "npaid" not in WW.page(c, P["lead1"], "", T) and "04.12.2026" not in WW.page(c, P["lead1"], "", T).split('id="day"')[1]


def test_who_may_open_what(c, monkeypatch):
    srv, req = serve(c, monkeypatch)
    api = "/m/leave/api"
    try:
        for who in ("w1", "lead1", "acc"):
            st, body, hd = req("GET", "/m/leave", who)
            assert req("GET", "/m/leave/who?d=2027-01-12", who)[0] == (200 if who == "lead1" else 404) and (b"/m/leave/who" in body) == (who == "lead1")
            assert st == 200 and "script-src 'nonce-" in hd["Content-Security-Policy"] and b'href="/m/leave"' in req("GET", "/m", who)[1] and req("GET", "/m/leave/team", who)[0] == 404
        assert req("GET", "/m/leave", "out")[0] == 404 and req("POST", api, "out", {"op": "sick"})[0] == 404
        assert req("GET", "/m/leave/team", "boss")[0] == 200 and b'href="/m/leave/team"' in req("GET", "/m", "boss")[1]
        for hd in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}):
            assert req("POST", api, "w1", {"op": "sick"}, headers=hd)[0] == 403
        assert req("POST", api, "w1", raw=b"[1]")[0] == 400 and req("POST", api, "w1", {"op": "zz"})[0] == 400 and req("GET", api, "w1")[0] == 403 and not AB.load(c)[0]
        day = (D.today() + datetime.timedelta(days=40)).isoformat()
        assert json.loads(req("POST", api, "w1", {"op": "ask", "days": [day]})[1]) == {"ok": True} or CR.leave_days(CR.RULES["LV"], D.fromisoformat(day), D.fromisoformat(day)) == 0
        assert b'href="/m/leave/team"' in req("GET", "/m", "boss")[1]
        for who in ("w1", "lead1"):
            assert req("GET", "/m/books/person?pid=w1", who)[0] == 404 and req("GET", "/m/books/people/people.xlsx?pid=w1", who)[0] == 404
        assert req("GET", "/m/books/person?pid=w1", "acc")[0] == 200 and req("GET", "/m/books/person?pid=w1", "boss")[0] == 200
        assert req("GET", "/m/books/person?pid=nobody", "acc")[0] == 404 and req("GET", "/m/books/person", "acc")[0] == 404
        st, _, hd = req("GET", "/m/books/people/people.xlsx?pid=w1&m=2026-11", "acc")
        assert st == 200 and "Person_2026-11.xlsx" in hd["Content-Disposition"]
        c["absences"]["enabled"] = False
        assert req("GET", "/m/leave", "w1")[0] == 404 and b'href="/m/leave"' not in req("GET", "/m", "w1")[1]
    finally:
        srv.shutdown()


def test_every_language_has_every_text():
    for TX in (LV.TX, LV.NT, PCD.TX, WW.TX):
        for L in ("ru", "lv"):
            assert set(TX[L]) == set(TX["en"])
            for k, v in TX["en"].items():
                if isinstance(v, str):
                    assert sorted(re.findall(r"{\w+}", v)) == sorted(re.findall(r"{\w+}", TX[L][k])), (L, k)
                else:
                    assert len(v) == len(TX[L][k])
