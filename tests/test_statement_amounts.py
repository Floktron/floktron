# -*- coding: utf-8 -*-
"""0.99.73 — amounts from 1 000 in a PDF bank statement («1 123.00», «2 000.00») and payment details over several lines.
Before, «1 123.00» was read as 123.00 and only the first line of the details was kept, so an invoice of 1 123 € paid
from the company account showed as «not found in the statement». FICTIONAL companies and accounts only; the PDF reader
is replaced by a fake one that returns the text, so the test does not need pypdf."""
import datetime as dt
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import gateways  # noqa: E402
import invoices as inv  # noqa: E402

IBAN = "LV80BANK0000435195001"
TEXT = """Konta pārskats
01.01.2026 - 31.12.2026
IBAN: LV80 BANK 0000 4351 9500 1 TEST IELA 1, RĪGA,
Debets Kredīts
EUR  01.01.2026 Sākuma atlikums 0.00
25.09.2026 59 EXAMPLE LAW SIA LV00TEST0000000000001  
2026092500000001 PRV  TESTLV22  1 123.00
Fees for the filing and the search.
Advance invoice
Nr. 9532
25.09.2026  Bank AS   
2026092500000001 KOM Payment fee 0.21
11.08.2026  TEST PERSON LV00TEST0000000000002  
2026081100000002 PRV  TESTLV22  2 000.00
Loan repayment
IBAN: LV80BANK0000435195001 Izraksts: 01.01.2026 - 31.12.2026 Lpp.nr. 2/2
Op.datums
Debets Kredīts
20.01.2026 44 SAMPLE TELECOM SIA LV00TEST0000000000003  
2026012000000003 PRV  TESTLV22  14.47
Invoice 777
25.11.2026  SAMPLE UNION INTELLECTUAL
PROPERTY OFFICE 
ES0000000000000000000001  
2026112500000004 INB V00000000002 TESTESMMXXX  1 842.25
1 Fras: TEST PAYMENT 2026
23.03.2026     
2026032300000006 CTX PIRKUMS 535549******3415 20.03.2026 1015.00 EUR (457707) SAMPLE SHOP
Adazi LV-2164 Adazi
1 015.00
22.01.2026     
2026012200000005 CTX PIRKUMS 535549******3415 20.01.2026 1 210.00 USD VALŪTAS KURSS
1.157143, KONVERTĀCIJAS MAKSA 0.17 EUR (699183) SAMPLE-HOSTING.COM*
2OXNJD 85034 PHOENIX
1 045.86
EUR  31.12.2026 Debeta apgrozījums 9 545.77
"""


@pytest.fixture
def fake_pdf(monkeypatch, tmp_path):
    page = types.SimpleNamespace(extract_text=lambda: TEXT)
    mod = types.ModuleType("pypdf")
    mod.PdfReader = lambda path: types.SimpleNamespace(pages=[page])
    monkeypatch.setitem(sys.modules, "pypdf", mod)
    p = tmp_path / "statements" / "statement.pdf"
    p.parent.mkdir()
    p.write_bytes(b"%PDF-1.4 fake")
    return p


@pytest.mark.parametrize("line,want", [("TESTLV22  1 123.00", 1123.0), ("x 2 000.00", 2000.0), ("x 1 842,25", 1842.25),
                                       ("x 12 345 678.90", 12345678.9), ("TESTLV22  14.47", 14.47),
                                       ("TESTLV22 123.00", 123.0), ("12.2025 2.00", 2.0), ("no amount", None)])
def test_pdf_amount(line, want):
    assert inv.pdf_amount(line) == want


def test_statement_amounts_and_details(fake_pdf):
    txns, used = inv.read_statements(str(fake_pdf.parent), IBAN)
    assert used == ["statement.pdf"]
    by = {t["arch"]: t for t in txns}
    assert all(t["code"] != "KOM" for t in txns)
    assert by["2026092500000001"]["amount"] == 1123.0
    assert by["2026092500000001"]["details"].endswith("Nr. 9532")       # details over three lines
    assert by["2026081100000002"]["amount"] == 2000.0
    assert by["2026081100000002"]["details"] == "Loan repayment"        # the next page's header is not glued in
    assert by["2026012000000003"]["amount"] == 14.47                    # a row after a page break
    assert by["2026112500000004"]["amount"] == 1842.25
    assert "PROPERTY OFFICE" in by["2026112500000004"]["cp"]             # a name over two lines
    assert by["2026032300000006"]["amount"] == 1015.0
    assert "2026012200000005" not in by                                  # a card payment in USD is not an EUR payment


def test_invoice_of_1123_is_found_by_its_number(fake_pdf):
    txns, _ = inv.read_statements(str(fake_pdf.parent), IBAN)
    doc = dict(type="invoice", total=1123.0, date="2026-09-18", number="9532", reg="40000000001", supplier="Example Law SIA",
               currency="EUR")
    inv.match_payments([doc], txns)
    assert doc.get("pay") and doc["pay"]["arch"] == "2026092500000001"


def test_card_payment_from_1000(fake_pdf):
    got = {t["key"].split("/")[0]: t for t in gateways.read_card_pdf(str(fake_pdf), IBAN)}
    assert got["2026032300000006"]["eur"] == 1015.0
    usd = got["2026012200000005"]
    assert usd["orig"] == 1210.0 and usd["cur"] == "USD" and usd["eur"] == 1045.86
    assert "1 045.86" not in usd["desc"]
