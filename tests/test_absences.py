# -*- coding: utf-8 -*-
"""Leave and sick days for the accountant (scripts/absences.py, scripts/country_rules.py, docs/ABSENCES.md).
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import datetime
import io
import json
import os
import re
import sys
import zipfile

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
import journal as JN  # noqa: E402
import person_card as PCD  # noqa: E402
import worktime as WT  # noqa: E402
from test_books_pack import helper  # noqa: E402
from test_receipts import cfg, serve  # noqa: E402,F401

D = datetime.date
T = D(2026, 12, 21)
EN = AB.TX["en"]


@pytest.fixture
def c(cfg):  # noqa: F811
    cfg["absences"] = {"enabled": True}
    cfg["company"]["country"] = "LV"
    AB._HITS.clear()
    BP._HITS.clear()
    return cfg


def add(c, pid, kind, a, b="", today=T):
    return AB.act(c, "acc", {"op": "add", "pid": pid, "kind": kind, "a": a, "b": b}, today)


# ------------------------------------------------------------------ rules of the country
def test_latvia_public_holidays_are_not_leave_days():
    lv = CR.RULES["LV"]
    # the published example: two weeks from 22.04.2025 end on 07.05.2025 (1 and 4 May are holidays, Monday 5 May is counted)
    assert CR.leave_days(lv, D(2025, 4, 22), D(2025, 5, 7)) == 14
    assert CR.leave_days(lv, D(2026, 12, 21), D(2027, 1, 3)) == 14 - 5             # 24, 25, 26, 31 December and 1 January
    assert {D(2026, 5, 10), D(2026, 5, 24)} <= lv["holidays"](2026)                # Mother's Day and Whit Sunday
    assert D(2027, 5, 9) in lv["holidays"](2027) and D(2022, 5, 8) in lv["holidays"](2022)      # 1 May 2022 was a Sunday
    assert CR.leave_days(None, D(2026, 1, 1), D(2026, 1, 9)) is None
    assert all(r["sources"] and D.fromisoformat(r["checked"]) for r in CR.RULES.values())


# ------------------------------------------------------------------ records
def test_records_are_checked_and_never_overlap(c):
    assert add(c, "nobody", "leave", "2026-07-01", "2026-07-05") == EN["e_who"]
    assert add(c, "w1", "holiday", "2026-07-01", "2026-07-05") == EN["e_kind"]
    for a, b in (("", "2026-07-05"), ("2026-02-30", "2026-07-05"), ("2026-07-05", "2026-07-01"), ("2019-01-01", "2019-01-02"), ("2026-07-01", "x"), ("2026-07-01", "2029-01-01")):
        assert add(c, "w1", "leave", a, b) == EN["e_day"], (a, b)
    assert add(c, "w1", "leave", "2026-07-01") == EN["e_open"]
    assert add(c, "w1", "sick", "2026-12-22") == EN["e_future"]
    assert add(c, "w1", "leave", "2026-07-01", "2026-07-10") == ""
    assert "01.07.2026" in add(c, "w1", "sick", "2026-07-10", "2026-07-12")        # the same day twice
    assert add(c, "w2", "sick", "2026-07-10", "2026-07-12") == ""                  # another person
    assert add(c, "w1", "sick", "2026-12-14") == ""                                # not closed
    assert "not closed" in add(c, "w1", "leave", "2027-01-04", "2027-01-08")       # an open sick leave has no end
    r = next(x for x in AB.load(c)[0].values() if x["b"] is None)
    assert AB.act(c, "acc", {"op": "end", "id": r["id"], "b": "2026-12-13"}, T) == EN["e_day"]
    assert AB.act(c, "acc", {"op": "end", "id": r["id"], "b": "2026-12-18"}, T) == ""
    assert AB.act(c, "acc", {"op": "end", "id": r["id"], "b": "2026-12-19"}, T) == EN["e_gone"]
    assert add(c, "w1", "leave", "2027-01-04", "2027-01-08") == ""
    assert AB.act(c, "acc", {"op": "off", "id": r["id"]}, T) == "" and r["id"] not in AB.load(c)[0]
    assert AB.act(c, "acc", {"op": "off", "id": r["id"]}, T) == EN["e_gone"] and AB.act(c, "acc", {"op": "zz"}, T) == EN["fail"]


def test_an_open_sick_leave_counts_to_today_only(c):
    assert add(c, "w1", "sick", "2026-12-14") == ""
    r = next(iter(AB.load(c)[0].values()))
    assert AB.count(c, r, D(2026, 12, 1), D(2026, 12, 31), T) == {"cal": 8, "leave": None, "work": 6}
    assert AB.count(c, r, D(2027, 1, 1), D(2027, 1, 31), T) is None


def test_the_file_is_encrypted_and_the_journal_says_no_name_and_no_kind(c):
    if not at_rest.on():
        pytest.skip("no encryption on this computer")
    assert add(c, "w1", "sick", "2026-12-14") == ""
    with open(AB.path(c), encoding="utf-8") as f:
        raw = f.read()
    assert raw.startswith("enc1:") and "sick" not in raw
    assert ("lines", AB.path(c), None) in at_rest.targets(c)
    with open(JN.path(c), encoding="utf-8") as f:
        j = f.read()
    assert "A-" in j and "sick" not in j.lower() and "Pēteris" not in j and "w1" not in j


def test_without_the_key_nothing_is_written(c, monkeypatch):
    assert add(c, "w1", "sick", "2026-12-14") == ""
    size = os.path.getsize(AB.path(c))
    monkeypatch.setattr(at_rest, "state", lambda: "lost")
    assert add(c, "w2", "leave", "2026-07-01", "2026-07-02") == EN["lost"] and os.path.getsize(AB.path(c)) == size
    monkeypatch.undo()
    with open(AB.path(c), "a", encoding="utf-8") as f:
        f.write("enc1:00000000:AAAA\n")                                            # a line of another key
    assert add(c, "w2", "leave", "2026-07-01", "2026-07-02") == EN["lost"]
    assert EN["lost"].split("(")[0] in AB.page(c, C.people(c)["acc"], "2026-12", T)


# ------------------------------------------------------------------ the balance
def test_balance(c):
    ask = lambda **k: AB.act(c, "acc", dict({"op": "bal", "pid": "w1", "date": "2026-01-01", "days": "10"}, **k), T)  # noqa: E731
    assert ask(pid="x") == EN["e_who"] and ask(days="ten") == EN["e_num"] and ask(days="") == EN["e_num"] and ask(date="2027-01-01") == EN["e_day"]
    assert ask(norm="20") == EN["e_norm"].format(n=28)                              # less than the law gives is not taken
    assert ask() == ""
    s = AB.load(c)[1]["w1"]
    assert AB.balance(c, s, [], D(2026, 12, 31)) == 38.0                           # 10 + a whole year
    assert add(c, "w1", "leave", "2026-06-15", "2026-06-28") == ""                 # 14 days, two of them holidays (23, 24 June)
    mine = list(AB.load(c)[0].values())
    assert AB.balance(c, s, mine, D(2026, 12, 31)) == 26.0
    assert AB.balance(c, s, mine, D(2025, 12, 31)) is None and AB.balance(c, None, mine, T) is None
    assert ask(date="2026-12-01", days="-1,5", norm="30") == ""                    # a later line replaces; leave before it is not taken off twice
    s = AB.load(c)[1]["w1"]
    assert (s["days"], s["norm"]) == (-1.5, 30) and AB.balance(c, s, mine, D(2026, 12, 1)) == -1.4
    c["company"]["country"] = "DE"
    assert ask() == EN["e_rule"] and AB.balance(c, s, mine, T) is None


def test_unpaid_leave_over_four_weeks_is_said(c):
    assert add(c, "w1", "unpaid", "2026-03-01", "2026-03-28") == ""
    assert AB.unpaid_over(c, list(AB.load(c)[0].values()), 2026, T) == 0           # 28 days — still fine
    assert add(c, "w1", "unpaid", "2026-04-01", "2026-04-01") == ""
    assert AB.unpaid_over(c, list(AB.load(c)[0].values()), 2026, T) == 29
    assert AB.act(c, "acc", {"op": "bal", "pid": "w1", "date": "2026-01-01", "days": "40"}, T) == ""
    page = PCD.page(c, C.people(c)["acc"], "w1", "2026-04", T)
    assert "unpaid leave in 2026: 29 days" in page and EN["much"].replace("'", "&#x27;") in page


# ------------------------------------------------------------------ the file
def book(raw):
    wb = openpyxl.load_workbook(io.BytesIO(raw))
    return {s.title: [list(r) for r in s.iter_rows(values_only=True)] for s in wb}


def test_month_pack_has_people_only_when_switched_on(c):
    wt = c["worktime"] = {"enabled": True, "file": os.path.join(C.data_dir(c), "worktime.jsonl"), "people": {"777": "Pēteris TEST (fictional)", "888": "Zane TEST (fictional)"}}
    for who, n, a, b in (("777", "Pēteris TEST (fictional)", "2026-07-01 08:00", "2026-07-01 18:00"), ("888", "Zane TEST (fictional)", "2026-07-02 08:00", "2026-07-02 12:00"),
                         ("w1", "Pēteris TEST (fictional)", "2026-07-03 08:00", "2026-07-03 16:00")):
        WT.add(wt["file"], who, n, "start", a)
        WT.add(wt["file"], who, n, "end", b)
    assert add(c, "w1", "leave", "2026-07-27", "2026-08-09") == "" and add(c, "w2", "sick", "2026-06-01", "2026-06-03") == ""
    a, b = D(2026, 7, 1), D(2026, 7, 31)
    for L in ("en", "lv", "ru"):
        raw, _ = BP.pack(c, "07.2026", [], [], {"held": 0, "notinv": 0, "rc": 0}, a, b, L, C.data_dir(c))
        z = zipfile.ZipFile(io.BytesIO(raw))
        S = book(z.read(next(n for n in z.namelist() if n.endswith(".xlsx"))))
        ppl, ab = S[AB.w("s_ppl", L)], S[AB.w("s_abs", L)]
        assert ppl[0] == list(AB.w("h_ppl", L)) and ab[0] == list(AB.w("h_abs", L))
        # one person under two ids (Telegram and the page) is one line: 10 h + 8 h, leave 27–31 July
        assert ppl[1][:9] == ["Pēteris TEST (fictional)", 2, 18, 2, 0, 0, 0, 5, 0]
        assert ppl[2][:3] == ["Zane TEST (fictional)", 1, 4] and ppl[3][0] is None
        assert ab[1][:7] == ["Pēteris TEST (fictional)", AB.w("k_leave", L), "27.07.2026", "09.08.2026", 5, 5, 5] and len(ab) == 2
    c["absences"]["enabled"] = False
    raw, _ = BP.pack(c, "07.2026", [], [], {"held": 0, "notinv": 0, "rc": 0}, a, b, "en", C.data_dir(c))
    z = zipfile.ZipFile(io.BytesIO(raw))
    assert "People" not in book(z.read("Accounting_2026-07.xlsx"))


# ------------------------------------------------------------------ the page
def test_who_sees_the_page_and_how_it_saves(c, monkeypatch):
    helper(c)
    srv, req = serve(c, monkeypatch)
    good = {"op": "add", "pid": "w1", "kind": "leave", "a": "2026-07-01", "b": "2026-07-10"}
    api = "/m/books/people/api"
    try:
        for who in ("w1", "lead1", "acc1", "out"):
            assert req("GET", "/m/books/people", who)[0] == 404 and req("POST", api, who, good)[0] == 404 and req("GET", "/m/books/people/people.xlsx?m=2026-07", who)[0] == 404
        assert b"/m/books/people" not in req("GET", "/m/books", "acc1")[1]
        for who in ("acc", "boss"):
            st, body, hd = req("GET", "/m/books/people", who)
            assert st == 200 and "script-src 'nonce-" in hd["Content-Security-Policy"] and b'href="/m/books/people"' in req("GET", "/m/books", who)[1]
        assert req("POST", api, "acc", good, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", api, "acc", good, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
        assert req("POST", api, "acc", raw=b"[1]")[0] == 400 and req("POST", api, "acc", raw=b"{")[0] == 400 and not AB.load(c)[0]
        assert json.loads(req("POST", api, "acc", good)[1]) == {"ok": True}
        assert "already" in json.loads(req("POST", api, "boss", good)[1])["err"]
        page = req("GET", "/m/books/people?m=2026-07", "boss")[1].decode()
        assert "01.07.2026 – 10.07.2026" in page and "leave days: 10" in page
        assert "Nothing in this month." in req("GET", "/m/books/people?m=<script>x", "acc")[1].decode()
        st, raw, hd = req("GET", "/m/books/people/people.xlsx?m=2026-07", "acc")
        assert st == 200 and "People_2026-07.xlsx" in hd["Content-Disposition"] and book(raw)["People"][1][7] == 10
        assert req("GET", api, "acc")[0] == 403 and req("GET", "/m/books/people/zz", "acc")[0] == 404 and req("POST", "/m/books/people", "acc", {})[0] == 405
        c["absences"]["enabled"] = False
        assert req("GET", "/m/books/people", "acc")[0] == 404 and b"/m/books/people" not in req("GET", "/m/books", "acc")[1]
    finally:
        srv.shutdown()


def test_every_language_has_every_text():
    for L in ("ru", "lv"):
        assert set(AB.TX[L]) == set(EN) and set(AB.TX[L]["k"]) == set(EN["k"])
        for k, v in EN.items():
            if isinstance(v, str):
                assert sorted(re.findall(r"{\w+}", v)) == sorted(re.findall(r"{\w+}", AB.TX[L][k])), (L, k)
    for v in AB.W.values():
        assert len(v) == 3 and len({len(x) for x in v if isinstance(x, tuple)}) <= 1
