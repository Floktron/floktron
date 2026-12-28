# -*- coding: utf-8 -*-
"""0.60 — structured e-invoices (EN 16931: UBL 2.1 and CII) read without AI, carefully (FICTIONAL companies).
A DOCTYPE/ENTITY is refused, size is capped, missing fields refuse the file, and the record then goes through
invoices.py like any other (a new bank account still stops)."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import einvoice as ei  # noqa: E402

UBL = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
 xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
 <cbc:ID>TEST-UBL-0001</cbc:ID><cbc:IssueDate>2026-11-20</cbc:IssueDate><cbc:DueDate>2026-12-04</cbc:DueDate>
 <cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode><cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
 <cac:AccountingSupplierParty><cac:Party>
  <cac:PostalAddress><cac:Country><cbc:IdentificationCode>LV</cbc:IdentificationCode></cac:Country></cac:PostalAddress>
  <cac:PartyTaxScheme><cbc:CompanyID>LV40000000099</cbc:CompanyID></cac:PartyTaxScheme>
  <cac:PartyLegalEntity><cbc:RegistrationName>SIA Testa Piegāde (FICTIONAL)</cbc:RegistrationName>
   <cbc:CompanyID>40000000099</cbc:CompanyID></cac:PartyLegalEntity>
 </cac:Party></cac:AccountingSupplierParty>
 <cac:PaymentMeans><cbc:PaymentMeansCode>58</cbc:PaymentMeansCode>
  <cac:PayeeFinancialAccount><cbc:ID>LV00 TEST 0000 0000 0009 9</cbc:ID></cac:PayeeFinancialAccount></cac:PaymentMeans>
 <cac:TaxTotal><cbc:TaxAmount currencyID="EUR">21.00</cbc:TaxAmount></cac:TaxTotal>
 <cac:LegalMonetaryTotal><cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
  <cbc:TaxInclusiveAmount currencyID="EUR">121.00</cbc:TaxInclusiveAmount>
  <cbc:PayableAmount currencyID="EUR">121.00</cbc:PayableAmount></cac:LegalMonetaryTotal>
</Invoice>"""

CII = """<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
 xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
 xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
 <rsm:ExchangedDocument><ram:ID>TEST-CII-77</ram:ID><ram:TypeCode>381</ram:TypeCode>
  <ram:IssueDateTime><udt:DateTimeString format="102">20261118</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>
 <rsm:SupplyChainTradeTransaction>
  <ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>Testfirma Beispiel GmbH (FICTIONAL)</ram:Name>
   <ram:PostalTradeAddress><ram:CountryID>DE</ram:CountryID></ram:PostalTradeAddress>
   <ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">DE000000099</ram:ID></ram:SpecifiedTaxRegistration>
  </ram:SellerTradeParty></ram:ApplicableHeaderTradeAgreement>
  <ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>USD</ram:InvoiceCurrencyCode>
   <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    <ram:TaxBasisTotalAmount>50.00</ram:TaxBasisTotalAmount><ram:TaxTotalAmount>9.50</ram:TaxTotalAmount>
    <ram:GrandTotalAmount>59.50</ram:GrandTotalAmount><ram:DuePayableAmount>59.50</ram:DuePayableAmount>
   </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
  </ram:ApplicableHeaderTradeSettlement>
 </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>"""


def put(tmp, name, text):
    p = tmp / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_ubl_is_read(tmp_path):
    r = ei.read(put(tmp_path, "a.xml", UBL), "a.xml")
    assert r["supplier"] == "SIA Testa Piegāde (FICTIONAL)" and r["reg"] == "40000000099" and r["country"] == "LV"
    assert (r["type"], r["number"], r["date"], r["due"]) == ("invoice", "TEST-UBL-0001", "2026-11-20", "2026-12-04")
    assert (r["net"], r["vat"], r["total"]) == (100.0, 21.0, 121.0)
    assert r["iban"] == "LV00TEST0000000000099" and r["source"] == "e-invoice XML" and "currency" not in r


def test_cii_credit_note_is_read(tmp_path):
    r = ei.read(put(tmp_path, "b.xml", CII), "b.xml")
    assert r["type"] == "credit" and r["number"] == "TEST-CII-77" and r["date"] == "2026-11-18"
    assert r["reg"] == "DE000000099" and r["total"] == 59.5 and r["currency"] == "USD"


@pytest.mark.parametrize("text,why", [
    ('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>', "DOCTYPE"),
    ('<?xml version="1.0"?><!ENTITY a SYSTEM "file:///etc/passwd"><x/>', "DOCTYPE"),
    ("not xml at all", "not XML"),
    ("<x><y></x>", "not readable"),
    ('<?xml version="1.0"?><Order/>', "not an EN 16931"),
    (UBL.replace("<cbc:ID>TEST-UBL-0001</cbc:ID>", ""), "number"),
    (UBL.replace("121.00</cbc:PayableAmount>", "lots</cbc:PayableAmount>").replace("121.00</cbc:TaxInclusiveAmount>", "x</cbc:TaxInclusiveAmount>"), "total"),
])
def test_refused(tmp_path, text, why):
    with pytest.raises(ei.Refused, match=why):
        ei.read(put(tmp_path, "c.xml", text), "c.xml")


def test_size_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(ei, "MAX_BYTES", 100)
    with pytest.raises(ei.Refused, match="larger"):
        ei.read(put(tmp_path, "d.xml", UBL), "d.xml")


def test_scan_and_apply(tmp_path, capsys):
    folder = tmp_path / "inbox"
    put(folder, "Testa/a.xml", UBL)
    put(folder, "b.xml", CII)
    put(folder, "bad.xml", '<!DOCTYPE x><x/>')
    put(folder, "statements/s.xml", UBL)                            # bank statements are not invoices
    ext = tmp_path / "extraction.json"
    ext.write_text(json.dumps({"docs": [{"file": "b.xml", "supplier": "x"}]}), encoding="utf-8")
    assert ei.main(["--config", str(tmp_path / "none.yaml"), "--folder", str(folder), "--extraction", str(ext)]) == 0
    assert len(json.loads(ext.read_text(encoding="utf-8"))["docs"]) == 1     # dry run
    ei.main(["--config", str(tmp_path / "none.yaml"), "--folder", str(folder), "--extraction", str(ext), "--apply"])
    docs = json.loads(ext.read_text(encoding="utf-8"))["docs"]
    assert [d["file"] for d in docs] == ["b.xml", "Testa/a.xml"]            # already known b.xml not added twice
    out = capsys.readouterr().out
    assert "⛔ bad.xml" in out
    ei.main(["--config", str(tmp_path / "none.yaml"), "--folder", str(folder), "--extraction", str(ext), "--apply"])
    assert len(json.loads(ext.read_text(encoding="utf-8"))["docs"]) == 2     # nothing twice


def test_then_invoices_checks_it_like_any_other(tmp_path):
    """An XML is not «more true» than a PDF: a new supplier with an unknown account is still held."""
    import shutil
    import invoices as inv
    folder = tmp_path / "inbox"
    put(folder, "a.xml", UBL)
    ext = tmp_path / "extraction.json"
    ei.main(["--config", str(tmp_path / "none.yaml"), "--folder", str(folder), "--extraction", str(ext), "--apply"])
    shutil.copy(os.path.join(ROOT, "templates", "floktron_base_empty.xlsx"), tmp_path / "b.xlsx")
    cfg = tmp_path / "config.yaml"
    cfg.write_text("invoices:\n  payees: '%s'\n" % (tmp_path / "payees.json"), encoding="utf-8")
    assert inv.main(["--config", str(cfg), "--folder", str(folder), "--extraction", str(ext),
                     "--base", str(tmp_path / "b.xlsx"), "--today", "2026-11-22", "--apply"]) == 0
    import openpyxl
    ws = openpyxl.load_workbook(tmp_path / "b.xlsx")["Invoices"]
    h = {str(c.value): i for i, c in enumerate(ws[1]) if c.value}
    rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if r[h["ID"]]]
    assert len(rows) == 1 and rows[0][h["Document no."]] == "TEST-UBL-0001"
    assert str(rows[0][h["Status"]]).startswith("On hold")


def test_every_account_of_an_e_invoice_is_kept(tmp_path):
    means = ' <cac:PaymentMeans><cac:PayeeFinancialAccount><cbc:ID>LV00 TEST 0000 0000 0008 8</cbc:ID></cac:PayeeFinancialAccount></cac:PaymentMeans>\n <cac:TaxTotal>'
    r = ei.read(put(tmp_path, "a.xml", UBL.replace(" <cac:TaxTotal>", means)), "a.xml")
    assert r["iban"] == ["LV00TEST0000000000099", "LV00TEST0000000000088"]
    pay = "".join(f"<ram:SpecifiedTradeSettlementPaymentMeans><ram:PayeePartyCreditorFinancialAccount><ram:IBANID>{i}</ram:IBANID>"
                  "</ram:PayeePartyCreditorFinancialAccount></ram:SpecifiedTradeSettlementPaymentMeans>" for i in ("DE00TEST01", "DE00TEST02", "DE00TEST01"))
    r = ei.read(put(tmp_path, "b.xml", CII.replace("</ram:InvoiceCurrencyCode>", "</ram:InvoiceCurrencyCode>" + pay)), "b.xml")
    assert r["iban"] == ["DE00TEST01", "DE00TEST02"]
