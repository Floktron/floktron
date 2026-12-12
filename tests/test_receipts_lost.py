# -*- coding: utf-8 -*-
"""«🏦 Receipt lost» in «🧾 Receipts» (scripts/receipts.py + scripts/lost_receipt.py): the bank's PDF of ONE payment
instead of the photo; a whole statement is refused; the one who confirms and the accountant see «🏦 without a receipt»
and the checks against paying twice; a part of the amount can be refunded.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import os
import sqlite3
import sys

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
    assert line.startswith("🏦 without a receipt") and "18.84" in line and "02.12.2026" in line and "BŪVMATERIĀLI TEST" in line
    assert "LV00TEST" not in line and not warn                                     # no IBAN kept, nothing to warn about
    P = TC.people(cfg)
    html = RC.row_html(cfg, r, "lead1", P, "team")
    assert "🏦 without a receipt" in html and "✅ Confirm" in html
    assert "🏦 without a receipt" in RC.row_html(cfg, r, "w1", P, "mine")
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
