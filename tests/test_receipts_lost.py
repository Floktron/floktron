# -*- coding: utf-8 -*-
"""«🏦 Receipt lost» in «🧾 Receipts» (scripts/receipts.py + scripts/lost_receipt.py): the bank's PDF of ONE payment
instead of the photo; a whole statement is refused; the one who confirms and the accountant see «🏦 without a receipt»
and the checks against paying twice; a part of the amount can be refunded.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import os
import sqlite3
import sys

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "scripts"))
import channels as C  # noqa: E402
import lost_receipt as LR  # noqa: E402
import receipts as RC  # noqa: E402
import team_chat as TC  # noqa: E402
from test_receipts import GOOD, JPEG, cfg, hand_in  # noqa: E402,F401  (the same fictional company)

PDF = b"%PDF-1.4\n% TEST (fictional)\n%%EOF\n"
ONE = ("Maksājuma uzdevums (TEST)\nDarījuma datums: 02.12.2026\nSaņēmējs: SIA BŪVMATERIĀLI TEST LV00TEST0000000000001\n"
       "Summa: 18,84 EUR\n")
STATEMENT = ("Konta izraksts (TEST)\nSākuma atlikums 100,00\n01.12.2026 RIMI TEST 3,10\n02.12.2026 BŪVMATERIĀLI TEST 18,84\n"
             "03.12.2026 NESTE TEST 40,00\n04.12.2026 OTHER TEST 1,00\n")


@pytest.fixture(autouse=True)
def any_day(cfg):
    """The papers here carry fixed dates; which dates are taken is checked in test_receipts_month.py."""
    cfg["channels"]["receipts"]["past_months"] = -1


def lost(c, who="w1", text=ONE, mp=None, **kw):
    mp.setattr(LR, "text_of", lambda data, mime: text)
    rid, err = RC.add(c, who, dict(GOOD, bank=True, day="2026-12-02", **kw))
    assert rid and not err, err
    return rid, RC.attach(c, who, rid, PDF)


def test_bank_pdf_one_payment_goes_the_usual_way(cfg, monkeypatch):
    rid, err = lost(cfg, mp=monkeypatch)
    assert err == ""
    r = RC.get(cfg, rid)
    assert r["state"] == "new" and r["mime"] == "application/pdf"
    line, warn = RC.bank_line(cfg, r)
    assert line.startswith("📎 no receipt — a file is attached instead") and "18.84" in line and "02.12.2026" in line and "BŪVMATERIĀLI TEST" in line
    assert "LV00TEST" not in line and not warn                                     # no IBAN kept, nothing to warn about
    P = TC.people(cfg)
    html = RC.row_html(cfg, r, "lead1", P, "team")
    assert "📎 no receipt — a file is attached instead" in html and "✅ Confirm" in html
    assert "📎 no receipt — a file is attached instead" in RC.row_html(cfg, r, "w1", P, "mine")
    assert RC.act(cfg, "lead1", rid, "ok") == ""
    assert RC.act(cfg, "acc", rid, "paid", {"part": "12,00", "text": "water and chocolate at the till — not refunded (TEST)"}) == ""
    r = RC.get(cfg, rid)
    assert r["state"] == "paid" and abs(r["paid"] - 12.0) < 0.001
    assert RC.act(cfg, "w1", rid, "got") == ""


def test_a_whole_statement_and_a_photo_are_refused(cfg, monkeypatch):
    rid, err = lost(cfg, text=STATEMENT, mp=monkeypatch)
    assert "whole statement" in err and RC.get(cfg, rid)["state"] == "draft" and not RC.get(cfg, rid)["fid"]
    rid, _ = RC.add(cfg, "w1", dict(GOOD, bank=True))
    assert "PDF" in RC.attach(cfg, "w1", rid, JPEG)


def test_twice_paid_amount_and_unread_pdf_are_marked(cfg, monkeypatch):
    first = hand_in(cfg, day="2026-12-02")                                       # the same purchase, already with a photo
    rid, err = lost(cfg, mp=monkeypatch, amount="20,00")
    assert err == ""
    line, warn = RC.bank_line(cfg, RC.get(cfg, rid))
    assert warn and "the bank shows 18.84 €, handed in 20.00 €" in line
    rid2, _ = lost(cfg, who="w2", mp=monkeypatch)
    line, warn = RC.bank_line(cfg, RC.get(cfg, rid2))
    assert warn and "the same amount is already handed in" in line and RC.get(cfg, first)["state"] == "new"
    rid3, _ = lost(cfg, who="w2", text="", mp=monkeypatch, amount="7,77")
    line, warn = RC.bank_line(cfg, RC.get(cfg, rid3))
    assert "could not be read" in line and not warn


def test_receipt_found_among_the_company_documents(cfg, monkeypatch, tmp_path):
    d = tmp_path / "docs" / "BŪVMATERIĀLI TEST"
    d.mkdir(parents=True)
    (d / "2026-12-03_BUVMATERIALI-TEST_18.84EUR.pdf").write_bytes(PDF)
    cfg["invoices"] = {"folder": str(tmp_path / "docs")}
    rid, err = lost(cfg, mp=monkeypatch)
    line, warn = RC.bank_line(cfg, RC.get(cfg, rid))
    assert err == "" and warn and "2026-12-03_BUVMATERIALI-TEST_18.84EUR.pdf" in line


def test_old_base_gets_the_column_and_the_form_offers_it(cfg):
    os.makedirs(RC.home(cfg), exist_ok=True)
    con = sqlite3.connect(os.path.join(RC.home(cfg), "receipts.db"))
    con.execute("CREATE TABLE rc(id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, day TEXT, cat TEXT, cat_txt TEXT, place TEXT, amount REAL, note TEXT,"
                " fid TEXT, mime TEXT, state TEXT, back TEXT, ts REAL, ok_by TEXT, ok_ts REAL, paid_by TEXT, paid_ts REAL, paid REAL, got_ts REAL, claim_ts REAL)")
    con.close()
    rid = hand_in(cfg)
    assert RC.get(cfg, rid)["bank"] is None
    html = RC.page_new(cfg, C.people(cfg)["w1"])
    assert 'id="bk"' in html and "Receipt lost" in html


# ------------------------------------------------------------------ 1.0.7
INVOICE = "SIA FICTIONAL Tools TEST\nInvoice No. FT-7 (TEST)\n02.12.2026\nTotal: 18,84 EUR\n"


def test_an_invoice_instead_of_the_payment_is_said_at_once(cfg, monkeypatch):
    """1.0.7: an invoice or a shop's receipt handed in as «the payment from the bank» — the person sees it at once; the
    same again goes on, with a note for the one who confirms."""
    rid, err = lost(cfg, text=INVOICE, mp=monkeypatch)
    assert "not a payment from the bank" in err and RC.get(cfg, rid)["state"] == "draft"
    rid, err = lost(cfg, text=INVOICE, mp=monkeypatch)
    assert err == "" and RC.get(cfg, rid)["state"] == "new"
    line, warn = RC.bank_line(cfg, RC.get(cfg, rid))
    assert warn and "looks like an invoice or a shop's receipt" in line
    assert LR.parse(b"x", "application/pdf")["doc"] == "invoice"
    monkeypatch.setattr(LR, "text_of", lambda data, mime: ONE)
    assert LR.parse(b"x", "application/pdf")["doc"] == ""                         # a payment order is a payment


def test_the_day_is_the_day_of_the_payment(cfg, monkeypatch):
    monkeypatch.setattr(LR, "text_of", lambda data, mime: ONE)
    rid, err = RC.add(cfg, "w1", dict(GOOD, bank=True, day=""))                   # the form sends no day
    assert RC.attach(cfg, "w1", rid, PDF) == "" and RC.get(cfg, rid)["day"] == "2026-12-02"
    monkeypatch.setattr(LR, "text_of", lambda data, mime: "Maksājuma uzdevums (TEST)\nSumma: 18,84 EUR\n")
    rid, _ = RC.add(cfg, "w1", dict(GOOD, bank=True, day=""))
    assert "could not be read and is not chosen" in RC.attach(cfg, "w1", rid, PDF) and RC.get(cfg, rid)["state"] == "draft"
    rid, _ = RC.add(cfg, "w1", dict(GOOD, bank=True, day="2026-12-03"))           # the person chose the day
    assert RC.attach(cfg, "w1", rid, PDF) == "" and RC.get(cfg, rid)["day"] == "2026-12-03"
    monkeypatch.setattr(LR, "text_of", lambda data, mime: "Card payment (TEST)\nDate: 30 Nov 2026\nAmount: 18,84 EUR\n")
    assert LR.parse(b"x", "application/pdf")["date"] == "2026-11-30"              # a month in words


def test_a_screenshot_from_the_bank_and_the_payee_against_the_kind(cfg, monkeypatch):
    """1.0.7: a picture from the bank is taken when this computer can read it; the payee is compared with what the
    receipt was handed in for, with the same list of shops as the photos of receipts."""
    shot = "Card payment (TEST)\nDate: 02.12.2026\nMerchant: RIMI TEST\nAmount: 18,84 EUR\n"
    monkeypatch.setattr(RC, "_ocr", lambda c: (lambda data, mime: shot))
    rid, _ = RC.add(cfg, "w1", dict(GOOD, bank=True, day="", cat="workwear"))
    assert RC.attach(cfg, "w1", rid, JPEG) == ""
    r = RC.get(cfg, rid)
    assert r["mime"] == "image/jpeg" and r["day"] == "2026-12-02"
    line, warn = RC.bank_line(cfg, r)
    assert warn and "handed in as «🧤 Workwear», but the payee in the file is a grocery shop (rimi)" in line
    monkeypatch.setattr(RC, "_ocr", lambda c: (lambda data, mime: ""))           # nothing could be read from the picture
    rid, _ = RC.add(cfg, "w1", dict(GOOD, bank=True, day="2026-12-02"))
    assert "PDF" in RC.attach(cfg, "w1", rid, JPEG)
    monkeypatch.setattr(LR, "text_of", lambda data, mime: "Payment order (TEST)\nBeneficiary: Name and address (TEST)\nBeneficiary: SIA Wood TEST\nAmount: 5,00\n")
    assert LR.parse(b"x", "application/pdf")["payee"] == "SIA Wood TEST"          # a line of the form is not the payee


def test_the_form_hides_the_day_and_says_when_the_sign_in_closed(cfg):
    html = RC.page_new(cfg, C.people(cfg)["w1"])
    assert 'id="dw"' in html and 'id="h1"' in html
    assert "r.status===403" in RC.JS and "T.kept" in RC.JS and "T.e_bank_day" in RC.JS
    for lang in ("en", "ru", "lv"):
        assert RC.TEXT[lang]["locked"] and RC.TEXT[lang]["s1b"] and set(RC.TEXT[lang]["kinds"]) == set(RC.TEXT["en"]["kinds"])
    assert "банк" not in RC.TEXT["ru"]["bank_tag"] + RC.TEXT["ru"]["bk_line"] and "bank" not in RC.TEXT["en"]["bank_tag"] + RC.TEXT["en"]["bk_line"]
