# -*- coding: utf-8 -*-
"""1.0.2 (scripts/receipt_photo.py, scripts/receipts.py): the photo of a receipt is read on this computer and compared
with what the person typed — a hint for the one who confirms or refunds. The lines of the photos here are invented;
the reader of the computer is not started. TEST · FICTIONAL."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_receipts import GOOD, JPEG, cfg  # noqa: E402,F401
import receipt_photo as RP  # noqa: E402
import receipts as RC  # noqa: E402


def L(*t):
    return [(1.0, 0.95 - i * 0.03, x) for i, x in enumerate(t)]


FUEL = L("FUEL TEST", "SIA Tests Latvia", "Parauga iela 6 Riga LV-1013", "PVN nr.:LV40000000001", "Dizeld. Miles 9.37L", "A=21,00% 3.27",
         "KOPĀ 18.84 EUR", "Čeka numurs: 1000001", "09/12/2026 20:19")


def test_what_is_read_from_the_lines():
    r = RP.parse(FUEL)
    assert r["tot"] == [18.84] and 18.84 in r["sums"] and 21.0 not in r["sums"]      # a tax rate is not an amount
    assert (r["date"], r["time"], r["nr"], r["fuel"], r["country"]) == ("09.12.2026", "20:19", "1000001", True, "LV")
    assert RP.parse(L("Shop TEST", "Total 12.40", "2026-12-01"))["date"] == "01.12.2026"
    assert RP.country(L("UAB Testas", "PVM kodas LT100000000011")) == "LT" and RP.country(L("Test OÜ", "KMKR EE100000001")) == "EE"
    assert RP.country(L("Shop", "PVN maksatăja kod: LU40000000002")) == "LV"         # a badly read «LV»
    assert RP.country(L("Shop", "Thank you!")) == ""                                 # not seen — not invented


def test_amount_against_the_photo(monkeypatch):
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: FUEL)
    assert RP.check("x.jpg", 18.84)["st"] == "ok"
    assert RP.check("x.jpg", 3.27)["st"] == "part"                                   # on the photo, but not the total
    assert RP.check("x.jpg", 99.0)["st"] == "no"
    assert RP.check("x.pdf", 18.84)["st"] == "unread"
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: L("???", "~~~"))
    assert RP.check("x.jpg", 18.84)["st"] == "unread"
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: None)
    assert RP.check("x.jpg", 18.84) is None                                          # no reader on the computer — silence


def test_flags():
    r = dict(RP.parse(FUEL), st="ok")
    assert RP.flags(r, "fuel", "2026-12-09") == []
    assert RP.flags(dict(r, fuel=False), "fuel", "2026-12-09") == ["fuel"]
    assert RP.flags(r, "food", "2027-02-01") == ["old:09.12.2026"] and RP.flags(r, "food", "2026-12-01") == ["later:09.12.2026"]
    twin = dict(r, nr="1000091")                                                     # the number misread, the day, time and total the same
    assert RP.flags(r, "food", "2026-12-09", [(7, twin), (9, dict(r, date="10.12.2026"))]) == ["same:7"]
    assert RP.flags(r, "food", "2026-12-09", [(7, dict(r, nr="1000002", time="20:25"))]) == []
    assert RP.flags(dict(r, country="LT"), "food", "2026-12-09", home="lv") == ["abroad:LT"]
    assert RP.flags(dict(r, country=""), "food", "2026-12-09", home="LV") == [] and RP.flags(dict(r, country="LT"), "food", "2026-12-09") == []


def hand_in(c, who, **d):
    rid, err = RC.add(c, who, dict(GOOD, **d))
    assert rid and not err, err
    assert RC.attach(c, who, rid, JPEG) == ""
    return rid


def test_the_line_on_the_card(cfg, monkeypatch):
    cfg["channels"]["receipts"]["photo_check"] = True
    cfg["company"]["country"] = "LV"
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: FUEL)
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)                 # read at once, not in the background
    a = hand_in(cfg, "w1", day="2026-12-09")
    page = RC.page_list(cfg, {"id": "lead1"}, "team")
    assert "✓ the amount matches the total of the receipt" in page and "FUEL TEST" in page and "⚠" not in page
    assert "matches the total" not in RC.page_list(cfg, {"id": "w1"}, "mine")       # the hint is for the one who confirms
    b = hand_in(cfg, "w2", amount="3,27", cat="food", day="2026-12-09")
    page = RC.page_list(cfg, {"id": "boss"}, "team")
    assert "⚠ " in page and "is not the total of the receipt" in page
    assert "the same receipt is already in the system: Pēteris TEST (fictional)" in page   # who handed it in, no amount of the other one
    assert RC.act(cfg, "boss", b, "ok") == "" and RC.get(cfg, b)["state"] == "ok"   # a hint, nothing is blocked
    assert "is not the total" in RC.page_list(cfg, {"id": "acc"}, "acc")
    assert a


def test_off_or_no_reader_says_nothing(cfg, monkeypatch):
    called = []
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: called.append(1) or FUEL)
    hand_in(cfg, "w1")                                                               # photo_check: false in the test company
    assert not called and "matches the total" not in RC.page_list(cfg, {"id": "lead1"}, "team")
    cfg["channels"]["receipts"]["photo_check"] = True
    monkeypatch.setattr(RP, "reader", lambda: "")
    hand_in(cfg, "w1")
    assert not called and "⚠" not in RC.page_list(cfg, {"id": "lead1"}, "team")


def test_the_town_on_the_receipt_against_the_place():
    """1.0.7: the town in the head of the receipt and the town named in the place the receipt belongs to. A warning only
    when both are named and none is the same; a street named after a town and the legal address do not count."""
    r = RP.parse(FUEL)
    assert r["towns"] == ["Rīga"]
    assert RP.flags(r, "fuel", "2026-12-09", place="Liepāja, house TEST 12") == ["town:Rīga|Liepāja"]
    assert RP.flags(r, "fuel", "2026-12-09", place="Teika, house TEST 12") == []          # a part of Riga is Riga
    assert RP.flags(r, "fuel", "2026-12-09", place="House TEST 12") == []                 # no town in the place — silent
    assert RP.towns(L("Shop TEST", "Rigas iela 4, Ogre")) == ["Ogre"]                     # «Rīgas iela» is a street
    assert RP.towns(L("Shop TEST", "Jur. adrese: Brivibas 1, Riga", "Veikals: Stacijas 2, Cesis")) == ["Cēsis"]
    assert RP.place_towns("Рига–Лиепая, склад TEST") == ["Rīga", "Liepāja"]
    assert RP.towns(L("Pood TEST", "Narva mnt 7, Tallinn"), extra=["Tallinn"]) == ["Tallinn"]
    assert RP.place_towns("Tartu, maja TEST", extra=["Tallinn", "Tartu"]) == ["Tartu"]
    old = dict(r)
    old.pop("towns")                                                                       # read before 1.0.7 — silent
    assert RP.flags(old, "fuel", "2026-12-09", place="Liepāja") == []
