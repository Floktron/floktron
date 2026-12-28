# -*- coding: utf-8 -*-
"""FLOKTRON · einvoice.py — 0.60: structured e-invoices (XML, European standard EN 16931) read without AI.

More and more suppliers send an invoice as XML instead of (or next to) a PDF — in Latvia structured e-invoices
between companies become mandatory from 01.01.2028. The XML already holds supplier, numbers, dates and amounts, so no
AI has to read it. But it comes from outside like any letter, so it is read carefully:
  * a file with a DOCTYPE or an ENTITY is refused (no external entities, no «billion laughs»);
  * at most 2 MB per file; only the known fields are taken, as short plain text; amounts must be numbers;
  * nothing in the XML is followed or executed: no links opened, no attachments unpacked;
  * the bank account in it goes through the same checks as on a PDF (0.53: a new or wrong IBAN → STOP; 0.58: an
    unknown supplier → on hold). XML is not «more true» than a PDF — it is only easier to read.

Two syntaxes of EN 16931 are understood: UBL 2.1 (Invoice, CreditNote) and UN/CEFACT CII (CrossIndustryInvoice).
Each file found becomes one record in data/invoices/extraction.json (the same file the assistant fills for PDFs);
then scripts/invoices.py checks it as usual.

Usage:
    python3 scripts/einvoice.py                      # dry run: every *.xml under invoices.folder
    python3 scripts/einvoice.py --apply              # add the records to the extraction file
    python3 scripts/einvoice.py --folder <dir> --extraction <json> [--apply]
"""
import argparse
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET  # nosec B405 — DOCTYPE/ENTITY refused before parsing (see safe_parse)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import durable  # noqa: E402
import safe_xml  # noqa: E402

MAX_BYTES = 2 * 1024 * 1024
UBL_INV = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
UBL_CN = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
RSM = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
RAM = "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
UDT = "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100"
# UNTDID 1001 document type codes → FLOKTRON types
TYPE_CODES = {"380": "invoice", "381": "credit", "386": "advance", "325": "proforma", "389": "invoice", "751": "invoice"}


class Refused(ValueError):
    pass


def text(v, n=120):
    s = unicodedata.normalize("NFC", " ".join(str(v or "").split()))
    return s[:n]


def num(v):
    s = text(v, 30).replace(" ", "").replace(",", ".")
    if not re.fullmatch(r"-?\d{1,12}(\.\d{1,6})?", s):
        return None
    return round(float(s), 2)


def iso(v):
    s = text(v, 20)
    if re.fullmatch(r"\d{8}", s):                       # CII format 102: YYYYMMDD
        s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return s if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) else None


def safe_parse(path):
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        raise Refused(f"larger than {MAX_BYTES // 1024 // 1024} MB")
    with open(path, "rb") as f:
        raw = f.read()
    try:
        raw = safe_xml.text(raw)
    except ValueError:
        raise Refused("not in UTF-8 — refused") from None
    if "<!doctype" in raw.lower() or "<!entity" in raw.lower():
        raise Refused("has a DOCTYPE or ENTITY — refused, an e-invoice never needs one")
    if not raw.lstrip().startswith("<"):
        raise Refused("not XML")
    try:
        return ET.fromstring(raw)  # nosec B314 — no DTD can reach the parser (checked above)
    except ET.ParseError as e:
        raise Refused(f"not readable XML ({e.__class__.__name__})") from None


def _f(el, path, ns):
    x = el.find(path, ns)
    return x.text if x is not None and x.text else ""


def _accounts(el, path, ns):
    """The account, or the list of all of them when the invoice names several: every one is checked, not only the first."""
    got = list(dict.fromkeys(a for a in (re.sub(r"\s", "", text(x.text, 80)).upper() for x in el.findall(path, ns)) if a))
    return got if len(got) > 1 else "".join(got)


def from_ubl(root):
    ns = {"cac": CAC, "cbc": CBC}
    credit = root.tag == "{%s}CreditNote" % UBL_CN
    code = _f(root, "cbc:CreditNoteTypeCode" if credit else "cbc:InvoiceTypeCode", ns)
    sup = root.find("cac:AccountingSupplierParty/cac:Party", ns)
    if sup is None:
        raise Refused("no supplier")
    name = (_f(sup, "cac:PartyLegalEntity/cbc:RegistrationName", ns) or _f(sup, "cac:PartyName/cbc:Name", ns))
    reg = _f(sup, "cac:PartyLegalEntity/cbc:CompanyID", ns)
    vat = _f(sup, "cac:PartyTaxScheme/cbc:CompanyID", ns)
    country = _f(sup, "cac:PostalAddress/cac:Country/cbc:IdentificationCode", ns)
    tot = root.find("cac:LegalMonetaryTotal", ns)
    taxes = [num(t.text) for t in root.findall("cac:TaxTotal/cbc:TaxAmount", ns) if t.text]
    due = _f(root, "cbc:DueDate", ns) or _f(root, "cac:PaymentMeans/cbc:PaymentDueDate", ns)
    return dict(supplier=name, reg=reg or vat, vat_no=vat, country=country,
                type="credit" if credit else TYPE_CODES.get(text(code, 5), "invoice"),
                number=_f(root, "cbc:ID", ns), date=_f(root, "cbc:IssueDate", ns), due=due,
                net=_f(tot, "cbc:TaxExclusiveAmount", ns) if tot is not None else "",
                vat=taxes[0] if taxes else 0,
                total=(_f(tot, "cbc:PayableAmount", ns) or _f(tot, "cbc:TaxInclusiveAmount", ns)) if tot is not None else "",
                currency=_f(root, "cbc:DocumentCurrencyCode", ns), iban=_accounts(root, "cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID", ns))


def from_cii(root):
    ns = {"rsm": RSM, "ram": RAM, "udt": UDT}
    doc = root.find("rsm:ExchangedDocument", ns)
    tr = root.find("rsm:SupplyChainTradeTransaction", ns)
    if doc is None or tr is None:
        raise Refused("not a complete CII invoice")
    sel = tr.find("ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty", ns)
    st = tr.find("ram:ApplicableHeaderTradeSettlement", ns)
    if sel is None or st is None:
        raise Refused("no seller or settlement")
    sm = st.find("ram:SpecifiedTradeSettlementHeaderMonetarySummation", ns)
    vat = ""
    for t in sel.findall("ram:SpecifiedTaxRegistration/ram:ID", ns):
        if (t.get("schemeID") or "").upper() == "VA":
            vat = t.text or ""
    due = st.find("ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime/udt:DateTimeString", ns)
    return dict(supplier=_f(sel, "ram:Name", ns), reg=_f(sel, "ram:SpecifiedLegalOrganization/ram:ID", ns) or vat, vat_no=vat,
                country=_f(sel, "ram:PostalTradeAddress/ram:CountryID", ns),
                type=TYPE_CODES.get(text(_f(doc, "ram:TypeCode", ns), 5), "invoice"), number=_f(doc, "ram:ID", ns),
                date=_f(doc, "ram:IssueDateTime/udt:DateTimeString", ns), due=due.text if due is not None else "",
                net=_f(sm, "ram:TaxBasisTotalAmount", ns) if sm is not None else "",
                vat=_f(sm, "ram:TaxTotalAmount", ns) if sm is not None else 0,
                total=_f(sm, "ram:DuePayableAmount", ns) or _f(sm, "ram:GrandTotalAmount", ns) if sm is not None else "",
                currency=_f(st, "ram:InvoiceCurrencyCode", ns),
                iban=_accounts(st, "ram:SpecifiedTradeSettlementPaymentMeans/ram:PayeePartyCreditorFinancialAccount/ram:IBANID", ns))


def read(path, rel):
    """→ an extraction record (dict) or raises Refused."""
    root = safe_parse(path)
    if root.tag in ("{%s}Invoice" % UBL_INV, "{%s}CreditNote" % UBL_CN):
        r = from_ubl(root)
    elif root.tag == "{%s}CrossIndustryInvoice" % RSM:
        r = from_cii(root)
    else:
        raise Refused("not an EN 16931 invoice (UBL Invoice / CreditNote or CII)")
    total, net, vat = num(r["total"]), num(r["net"]), num(r["vat"]) if r["vat"] not in ("", None) else 0.0
    rec = dict(file=rel, supplier=text(r["supplier"]), reg=text(r["reg"], 40), country=text(r["country"], 2).upper(),
               type=r["type"], number=text(r["number"], 60), date=iso(r["date"]), due=iso(r["due"]) if r["due"] else None,
               net=net if net is not None else 0, vat=vat if vat is not None else 0, total=total,
               vat_country=text(r["country"], 2).upper(), pay_method="bank",
               bank_kw=[w for w in re.findall(r"[A-ZĀ-Ž]{4,}", text(r["supplier"]).upper())[:2]],
               iban=r["iban"], source="e-invoice XML")
    cur = text(r["currency"], 3).upper()
    if cur and cur != "EUR":
        rec["currency"] = cur
    missing = [k for k in ("supplier", "number", "date", "total") if rec.get(k) in (None, "")]
    if missing:
        raise Refused("missing or not a number: " + ", ".join(missing))
    return rec


def scan(folder):
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("statements", "_done", "_archive")]
        for fn in sorted(files):
            if fn.lower().endswith(".xml"):
                p = os.path.join(root, fn)
                out.append((p, unicodedata.normalize("NFC", os.path.relpath(p, folder).replace(os.sep, "/"))))
    return out


def load_cfg(path):
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            return (yaml.safe_load(f) or {}).get("invoices") or {}
    except (OSError, ImportError):
        return {}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--folder")
    ap.add_argument("--extraction")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    cfg = load_cfg(a.config)
    inv = os.path.join(ROOT, "data", "invoices")
    folder = a.folder or cfg.get("folder") or os.path.join(inv, "inbox")
    ext = a.extraction or cfg.get("extraction") or os.path.join(inv, "extraction.json")
    try:
        with open(ext, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    docs = data.get("docs") if isinstance(data.get("docs"), list) else []
    known = {unicodedata.normalize("NFC", str(d.get("file"))) for d in docs if isinstance(d, dict)}
    added, refused = [], []
    for p, rel in scan(folder):
        if rel in known:
            continue
        try:
            rec = read(p, rel)
        except Refused as e:
            refused.append(f"{rel}: {e}")
            continue
        added.append(rec)
        print(f"  + {rel}: {rec['supplier'][:40]} · {rec['type']} {rec['number']} · {rec['date']} · {rec['total']:.2f}"
              + (f" {rec['currency']}" if rec.get("currency") else ""))
    for r in refused:
        print("  ⛔ " + r)
    if not a.apply:
        print(f"Dry run: {len(added)} e-invoice(s) would be added to {ext}, {len(refused)} refused. Add --apply.")
        return 0
    if added:
        data["docs"] = docs + added
        os.makedirs(os.path.dirname(os.path.abspath(ext)), exist_ok=True)
        tmp = ext + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        durable.replace(tmp, ext)
    print(f"Added {len(added)} e-invoice(s) to {ext}; {len(refused)} refused. Next: python3 scripts/invoices.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
