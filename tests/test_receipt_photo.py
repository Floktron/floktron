# -*- coding: utf-8 -*-
"""1.0.2 (scripts/receipt_photo.py, scripts/receipts.py): the photo of a receipt is read on this computer and compared
with what the person typed — a hint for the one who confirms or refunds. The lines of the photos here are invented;
the reader of the computer is not started. TEST · FICTIONAL."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_receipts import GOOD, JPEG, cfg  # noqa: E402,F401
import receipt_photo as RP  # noqa: E402
import receipts as RC  # noqa: E402


@pytest.fixture(autouse=True)
def any_day(cfg):
    """The papers here carry fixed dates; which dates are taken is checked in test_receipts_month.py."""
    cfg["channels"]["receipts"]["past_months"] = -1
    cfg["channels"]["receipts"]["categories"] = list(RC.CATS)      # a company that takes food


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


CRUMPLED = L("RIMI TEST", "Parauga iela 1, Riga", "Cimdi darba 3.49", "Maize 1.20", "Piens 2.25", "Bez PVN 5.74", "PVN 21% 1.20",
             "Sum ma 6.94 EUR", "Skaidra nauda 10.00", "Atlikums 3.06")           # the word of the total is broken — no keyword


def test_the_total_of_a_crumpled_receipt_and_the_kind_of_the_shop():
    """1.0.7: the total is found without the word «total» — by what confirms it (net + tax, EUR, received − change);
    the kind of the shop; fuel apart from other purchases. All of it is a hint for the one who confirms."""
    r = RP.parse(CRUMPLED)
    assert r["tot"] == [] and r["tot2"] == 6.94 and len(r["ev"]) >= 2 and RP.sure_total(r) == 6.94
    assert (r["kind"], r["word"]) == ("grocery", "rimi")
    assert RP.total2(L("kaut kas 12,00")) == (None, []) and RP.sure_total({"tot2": 12.0, "ev": ["eur"]}) is None   # one confirmation is a guess
    assert RP.sure_total(RP.parse(L("kaut kas 12,00"))) is None
    assert RP.flags(r, "workwear", "", amount=8.0) == ["over:6.94", "kind:grocery|rimi"]
    assert RP.flags(r, "workwear", "", amount=6.94) == ["kind:grocery|rimi"] and RP.flags(r, "food", "", amount=2.0) == []
    assert RP.flags(r, "other", "", amount=6.94) == []                                # «other» is never questioned
    assert RP.shop_kind(L("Veikals TEST", "Paldies!")) == ("", "")
    assert RP.shop_kind(L("TESTMART 7"), {"building": ["testmart"]}) == ("building", "testmart")   # the company's own list
    f = dict(RP.parse(FUEL), tot2=23.5, ev=["repeat", "vat"], fuel_sum=19.14)
    assert RP.flags(f, "fuel", "", amount=23.5) == ["mixed:19.14|4.36|1"] and RP.flags(f, "fuel", "", amount=19.14) == ["mixed:19.14|4.36|0"]
    assert RP.fuel_sum(L("Dizeldegviela 10.00 l", "1.914 EUR/l", "19.14")) == 19.14 and RP.fuel_sum(FUEL) is None
    old = {k: v for k, v in r.items() if k not in ("tot2", "ev", "kind", "word", "fuel_sum")}   # read before 1.0.7 — silent
    assert RP.flags(old, "workwear", "", amount=99.0) == []


def test_the_amount_against_a_total_without_the_word(monkeypatch):
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: CRUMPLED)
    assert RP.check("x.jpg", 6.94)["st"] == "ok" and RP.check("x.jpg", 6.94)["tot"] == [6.94]
    assert RP.check("x.jpg", 3.49)["st"] == "part" and RP.check("x.jpg", 8.0)["st"] == "no"


def test_above_the_total_is_said_at_the_moment_of_handing_in(cfg, monkeypatch):
    """The person sees «more than on the receipt» at once; the same amount again goes on, with the note for the one above."""
    cfg["channels"]["receipts"]["photo_check"] = True
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: CRUMPLED)
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)
    rid, _ = RC.add(cfg, "w1", dict(GOOD, amount="8,00", cat="workwear"))
    err = RC.attach(cfg, "w1", rid, JPEG)
    assert "The total on the receipt is 6.94 €, and 8.00 € is given" in err and RC.get(cfg, rid)["state"] == "draft"
    rid, _ = RC.add(cfg, "w1", dict(GOOD, amount="8,00", cat="workwear"))
    assert RC.attach(cfg, "w1", rid, JPEG) == "" and RC.get(cfg, rid)["state"] == "new"
    page = RC.page_list(cfg, {"id": "lead1"}, "team")
    assert "8.00 € is handed in — more than the total of the receipt, 6.94 €" in page
    assert "is not on the photo" not in page                                          # said once, not twice
    assert "handed in as «🧤 Workwear», but the receipt is from a grocery shop (rimi)" in page
    assert hand_in(cfg, "w2", amount="6,94", cat="food")                              # not above — nothing is said
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: None)                  # could not be read — never in the way
    assert hand_in(cfg, "w2", amount="99,00", cat="food")
    assert not [f for f in os.listdir(os.path.join(RC.home(cfg), "reader", "tmp"))]   # no temporary picture is left


def test_a_mismatch_waits_for_an_explanation_and_the_accountant_decides(cfg, monkeypatch):
    """1.1.0 (receipts.explain, off by default): a receipt with a mismatch goes back to the person, not up; after one
    explanation the accountant decides; declined — the same paper receipt may come once more, and not a third time."""
    from test_receipts import feed
    t = RC.TEXT["en"]
    cfg["channels"]["receipts"].update(photo_check=True, explain=True)
    cfg["company"]["country"] = "LV"
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: FUEL)
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)
    good = hand_in(cfg, "w1", day="2026-12-09")                                     # all fits — the usual way, up
    assert RC.get(cfg, good)["state"] == "new"
    rid = hand_in(cfg, "w2", amount="3,27", cat="food", day="2026-12-09")           # not the total, and the same receipt
    r = RC.get(cfg, rid)
    assert r["state"] == "x" and [x["id"] for x in RC.to_confirm(cfg, "boss")] == [good]
    assert any("mismatch was found" in x for x in feed(cfg, "w2")) and not any("Olga" in x for x in feed(cfg, "boss") + feed(cfg, "acc"))
    mine = RC.page_list(cfg, {"id": "w2"}, "mine")
    assert "needs your explanation" in mine and "is not the total of the receipt" in mine and 'data-op="explain"' in mine
    assert RC.waiting(cfg, "w2") == 1
    assert RC.act(cfg, "lead1", rid, "ok") == t["e_state"] and RC.act(cfg, "acc", rid, "explain", {"text": "mine"}) == t["e_right"]
    assert RC.act(cfg, "w2", rid, "explain", {"text": "x" * 400}) == "" and len(RC.history(cfg, rid)[-1]["text"]) == 150
    assert RC.get(cfg, rid)["state"] == "xa" and any("with an explanation" in x for x in feed(cfg, "acc"))
    assert RC.act(cfg, "lead1", rid, "ok") == t["e_right"]                          # a crew leader does not decide it
    page = RC.page_list(cfg, {"id": "acc"}, "acc")
    assert "With an explanation — your decision · 1" in page and RC.waiting(cfg, "acc") >= 1
    assert RC.act(cfg, "acc", rid, "no", {"text": ""}) == "" and RC.get(cfg, rid)["state"] == "no"
    again = hand_in(cfg, "w2", amount="3,27", cat="food", day="2026-12-09")         # the same paper receipt once more
    assert RC.get(cfg, again)["state"] == "xa" and RC.get(cfg, rid)["next"] == again    # the second try: straight to the decision, not to an explanation
    assert any("once more" in x for x in feed(cfg, "acc")) and t["twice"] in RC.page_list(cfg, {"id": "acc"}, "acc")
    assert RC.act(cfg, "w2", rid, "again", {"text": "and the old one"}) == t["e_no_again"]
    assert RC.act(cfg, "acc", again, "no") == "" and not RC.can_again(cfg, RC.get(cfg, again))
    last = hand_in(cfg, "w2", amount="3,27", cat="food", day="2026-12-09")          # a third time — not taken, nobody is disturbed
    n = len(feed(cfg, "acc"))
    assert RC.get(cfg, last)["state"] == "no" and "cannot be handed in again" in RC.history(cfg, last)[-1]["text"] and len(feed(cfg, "acc")) == n
    third = hand_in(cfg, "w1", amount="3,27", cat="food", day="2026-12-09")         # another person — explains and is approved
    assert RC.get(cfg, third)["state"] == "x" and RC.act(cfg, "w1", third, "explain", {"text": "two receipts in one"}) == ""
    assert RC.act(cfg, "acc", third, "ok") == "" and RC.get(cfg, third)["state"] == "ok"
    assert RC.history(cfg, third)[-1]["text"] == "approved with an explanation" and RC.act(cfg, "acc", third, "paid") == ""
    cfg["channels"]["receipts"]["explain"] = False                                  # off — a hint only, as before
    assert RC.get(cfg, hand_in(cfg, "w1", amount="2,00", cat="food", day="2026-12-09"))["state"] == "new"


def rows(*rr):
    """The rows of a photo; a tuple — the pieces of one row, a hair apart in height, as a reader gives them."""
    return [(1.0, round(0.95 - i * 0.03 - n * 0.003, 4), t) for i, r in enumerate(rr) for n, t in enumerate(r if isinstance(r, tuple) else (r,))]


HEAD = ("SHOP TEST", "24.12.2026 12:00", ("Item", "Qty", "Price", "Sum"))
CASH = rows(*HEAD, ("DRINK", "1", "2.09", "2.09 A"), ("DEPOSIT", "1", "0.10", "0.10 F"), ("SNACK", "1", "2.19", "2.19 A"), ("TOTAL", "4.38 EUR"),
            ("Cash", "5.00 EUR"), ("Change", "-0.62 EUR"), ("VAT", "NET", "TAX"), ("A 21%", "3.54", "0.74"))


def _reads(monkeypatch, lines):
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: lines)


def test_the_price_of_one_item_is_not_the_total(monkeypatch, tmp_path):
    """One item, its price and its sum stand in one row, and a deposit looks like a tax: the total is still the total."""
    assert RP.total2(CASH)[0] == 4.38 and len(RP.total2(CASH)[1]) >= 2
    _reads(monkeypatch, CASH)
    assert RP.over(JPEG, "image/jpeg", 4.38, str(tmp_path)) is None                   # the right amount is never questioned
    assert RP.over(JPEG, "image/jpeg", 5.0, str(tmp_path)) == 4.38                    # «received» typed instead of the total
    assert [RP.check("x.jpg", a)["st"] for a in (4.38, 2.19, 5.0, 9.99)] == ["ok", "part", "part", "no"]


def test_a_total_that_was_not_read_is_not_made_up(monkeypatch, tmp_path):
    lost = [x for x in CASH if x[2] not in ("TOTAL", "4.38 EUR")]
    t, ev = RP.total2(lost)
    assert not (t in (2.09, 2.19) and len(ev) >= 2)
    _reads(monkeypatch, lost)
    assert RP.over(JPEG, "image/jpeg", 4.38, str(tmp_path)) is None
    two = rows(*HEAD, ("GLOVES", "1", "2.19 EUR", "2.19"), ("GLOVES", "1", "2.19 EUR", "2.19"), "Thank you!")
    _reads(monkeypatch, two)                                                          # two equal goods, no total on the photo
    assert RP.over(JPEG, "image/jpeg", 4.38, str(tmp_path)) is None and RP.check("x.jpg", 4.38)["st"] == "unread"
    card = rows(*HEAD, ("CEMENT", "2", "5.00", "10.00"), ("TOTAL", "12.10 EUR"), ("Card", "12.10 EUR"), ("VAT 21%", "10.00", "2.10"))
    _reads(monkeypatch, card)
    assert RP.over(JPEG, "image/jpeg", 24.2, str(tmp_path)) == 12.1                   # twice a total the tax confirms


def test_a_reading_by_older_rules_still_tells_the_same_receipt(cfg, monkeypatch):
    cfg["channels"]["receipts"]["photo_check"] = True
    _reads(monkeypatch, FUEL)
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)
    a = hand_in(cfg, "w1", amount="18,84", cat="fuel", day="2026-12-09")
    RC.photo(cfg, RC.get(cfg, a), wait=True)
    RC._q(cfg, "UPDATE photo SET v=1 WHERE rc=?", (a,))
    b = RC.get(cfg, hand_in(cfg, "w2", amount="18,84", cat="fuel", day="2026-12-09"))
    assert f"same:{a}" in RC._flags(cfg, b, RC.photo(cfg, b, wait=True))


def test_fuel_is_known_by_the_count_when_the_word_is_not_read():
    """Litres × price per litre = an amount of the receipt: a pale receipt of a pump without «diesel», «L» or «EUR/L»."""
    pale = L("STACIJA TEST", "Sukn!s 4", "10.851 x 1.844", "20.01", "Bez PVN 16.54", "PVN 21% 3.47", "KOPA 20.01 EUR")
    r = RP.parse(pale)
    assert r["fuel"] is True and r["fuel_sum"] == 20.01 and RP.flags(r, "fuel", "", amount=20.01) == []
    assert RP.parse(L("STACIJA TEST", "10,851", "1,844", "KOPA 20,01 EUR"))["fuel"] is True             # each number in its own row
    more = RP.parse(L("STACIJA TEST", "10.851 x 1.844", "20.01", "Kafija 2.50", "Bez PVN 18.60", "PVN 21% 3.91", "KOPA 22.51 EUR"))
    assert RP.flags(more, "fuel", "", amount=20.01) == ["mixed:20.01|2.50|0"]


def test_goods_by_weight_are_not_fuel():
    goods = [L("VEIKALS TEST", "Aboli 1.250 kg x 1.992", "2.49", "KOPA 2.49 EUR"),                       # weight × price per kilogram
             L("RIMI TEST", "Aboli 1.250 x 1.992", "2.49", "KOPA 2.49 EUR"),                              # «kg» not read, the shop is known
             L("BODE TEST", "Aboli 1.250 x 1.992", "2.49", "Siers 9.80", "Bez PVN 10.16", "PVN 21% 2.13", "KOPA 12.29 EUR"),   # a small part of the receipt
             L("BODE TEST", "Aboli 1.250 x 1,99", "2.49", "KOPA 2.49 EUR"),                               # a price with two decimals
             L("BODE TEST", "Nr. 1.250 1.992", "KOPA 7.10 EUR")]                                          # the numbers do not make an amount
    for x in goods:
        r = RP.parse(x)
        assert r["fuel"] is False and r["fuel_sum"] is None and "fuel" in RP.flags(r, "fuel", ""), x



def test_sent_again_the_same_way_goes_on_with_the_note(cfg, monkeypatch):
    """The person was told «more than on the receipt» and sent it again the same way: the promise is that it goes on with
    a note, so with receipts.explain it is not held for an explanation once more."""
    cfg["channels"]["receipts"].update(photo_check=True, explain=True)
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: CRUMPLED)
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)

    def send(amount):
        rid, _ = RC.add(cfg, "w1", dict(GOOD, amount=amount, cat="food"))
        return rid, RC.attach(cfg, "w1", rid, JPEG)
    rid, err = send("8,00")
    assert "more than on the receipt" in err and RC.get(cfg, rid)["state"] == "draft"
    rid, err = send("8,00")
    assert err == "" and RC.get(cfg, rid)["state"] == "new" and rid in [x["id"] for x in RC.to_confirm(cfg, "boss")]
    assert "more than the total of the receipt, 6.94 €" in RC.page_list(cfg, {"id": "lead1"}, "team")
    assert "more than on the receipt" in send("9,00")[1]                              # another amount is asked about anew
    rid, err = send("3,49")                                                           # found only after the handing-in — still explained
    assert err == "" and RC.get(cfg, rid)["state"] == "x"


def test_a_declined_paper_receipt_does_not_pass_by_sending_twice(cfg, monkeypatch):
    cfg["channels"]["receipts"].update(photo_check=True, explain=True)
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: FUEL)
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)
    rid = hand_in(cfg, "w2", amount="3,27", day="2026-12-09")
    assert RC.act(cfg, "w2", rid, "explain", {"text": "for work"}) == "" and RC.act(cfg, "acc", rid, "no", {"text": ""}) == ""
    monkeypatch.setattr(RP, "over", lambda *a, **k: 18.84)

    def twice():
        for said in (True, False):
            r, _ = RC.add(cfg, "w2", dict(GOOD, amount="20,00", day="2026-12-09"))
            assert bool(RC.attach(cfg, "w2", r, JPEG)) is said
        return r
    rid = twice()
    assert RC.get(cfg, rid)["state"] == "xa" and RC.refusals(RC.get(cfg, rid)) == 1       # the second try, straight to the decision
    assert RC.act(cfg, "acc", rid, "no", {"text": ""}) == "" and RC.get(cfg, twice())["state"] == "no"     # final — not a third time


def test_fuel_on_a_pale_receipt():
    """The word was not read: litres × price per litre = an amount of the receipt; at a station — the line of the pump."""
    head = ("CIRCLE K TEST", "Parauga iela 6 Riga LV-1013")
    tail = ("KOPA 18.10 EUR", "09/12/2026 20:19")

    def fuel(*t):
        return RP.parse(L(*head, *t, *tail))["fuel"]
    assert fuel("p zc d. M ies", "10.000", "18.44 A", "S kn s 6 Cena 1.844 EU l")
    assert fuel("p zc d. M ies", "18.44 A", "Suknis 6 Cena")
    assert not fuel("Kafija latte", "2.50 A") and not fuel("Prece", "10.000", "12.00 A", "1.844")
    assert not RP.parse(L("DEPO TEST", "Suknis udens", "45.00 A", "KOPA 45.00"))["fuel"]
    assert not RP.parse(L("RIMI TEST", "Siers", "0.456", "x 8.99 EUR/kg", "4.10 A", "KOPA 4.10"))["fuel"]


def test_sent_again_with_another_mismatch_is_still_held(cfg, monkeypatch):
    """The amount was confirmed, the kind of the shop was not: that one is explained, and only it stands in the reason."""
    cfg["channels"]["receipts"].update(photo_check=True, explain=True)
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: CRUMPLED)
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)
    for said in (True, False):
        rid, _ = RC.add(cfg, "w1", dict(GOOD, amount="8,00", cat="workwear"))
        assert bool(RC.attach(cfg, "w1", rid, JPEG)) is said
    assert RC.get(cfg, rid)["state"] == "x"
    why = RC.history(cfg, rid)[-1]["text"]
    assert "grocery" in why and "6.94" not in why
