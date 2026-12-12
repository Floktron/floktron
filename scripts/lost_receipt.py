# -*- coding: utf-8 -*-
"""FLOKTRON · lost_receipt.py — «🏦 Receipt lost»: a refund on the bank's confirmation of ONE payment (used by scripts/receipts.py).

A person lost a receipt but has the payment in their bank. They hand in the bank's PDF of that one payment (a card
payment or a transfer — the same) in «🧾 Receipts» instead of the photo. A whole statement is refused: it shows other people's and other payments.
    parse(data, mime)   → amount, date, payee read from the PDF (needs the optional pypdf; without it the amount typed in the form is used)
    search(...)         → the receipt itself among the company's documents (data/invoices/inbox: the mail and gateway
                          documents named YYYY-MM-DD_<Seller>_<Amount><CUR>.pdf, amount + date ± 3 days), and two checks
                          against paying twice: the same payment already handed in; the same card payment in the
                          company's own statement (then the company card paid).
Nothing leaves this computer. The text of the PDF is data, never instructions; only the fields are kept, never the text.
The payee is kept without IBANs and long numbers."""
import datetime
import io
import os
import re
import unicodedata

DAYS_NEAR = 3
AMT = r"(?<![\d.,])(\d{1,3}(?:[   ]\d{3})+|\d{1,6})[.,](\d\d)(?!\d)"
LBL_SUM = r"(summa|amount|сумма|kopā|kopa|total|darījuma summa|maksājuma summa|transaction amount)"
LBL_DATE = r"(datums|date|дата|izpildes datums|darījuma datums|darijuma datums|transaction date|booking date)"
LBL_PAYEE = r"(saņēmējs|saņēmēja nosaukums|tirgotājs|sanemejs|sanemeja nosaukums|tirgotajs|beneficiary|merchant|payee|получатель|продавец|pretējā puse)"
STATEMENT = (r"(account statement|konta pārskats|konta parskats|konta izraksts|выписка по сч[её]ту|opening balance|closing balance|"
             r"sākuma atlikums|beigu atlikums|debit turnover|apgrozījums)")
STOP = {"SIA", "AS", "LTD", "THE", "UAB", "OU", "GMBH", "SHOP", "STORE", "KARTE", "CARD", "PIRKUMS", "RIGA", "RĪGA", "LV"}
FN_RX = re.compile(r"^(\d{4}-\d{2}-\d{2})_(.*?)_?(\d{1,6})[.,](\d\d)(EUR|USD|GBP)?", re.I)


# 1.0.7 — what says «a payment from the bank» and what says «an invoice or a shop's receipt»; months in words
RX_BANK = (r"(maks[āa]juma uzdevum|payment order|konta izdruka|beneficiary|sa[ņn][ēe]m[ēe]j|maks[āa]t[āa]j|\bpayer\b|izpildes datums|"
           r"kartes maks[āa]jum|card payment|darījuma|darijuma|transaction|плательщик|получатель|платёжное поручение)")
RX_INVOICE = (r"(\binvoice\b|r[ēe][ķk]ins|r[ēe][ķk]ina nr|pavadz[īi]me|fakt[ūu]ra|сч[её]т №|сч[её]т-фактура|[čc]eka numurs|kases [čc]eks|"
              r"\bkase nr|receipt (?:no|nr|number))")
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "mai": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "okt": 10, "nov": 11, "dec": 12}
OCR = None                             # scripts/receipts.py may give a reader of pictures: OCR(data, mime) → text


def nfc(s):
    return unicodedata.normalize("NFC", s or "")


def money(a, b):
    return float(re.sub(r"\D", "", a) + "." + b)


def _dates(t):
    out = []
    for m in re.finditer(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})\b", t):
        g = m.groups()
        try:
            d = datetime.date(int(g[2]), int(g[1]), int(g[0])) if g[0] else datetime.date(int(g[3]), int(g[4]), int(g[5]))
        except ValueError:
            continue
        if 2015 <= d.year <= 2035:
            out.append((m.start(), d))
    for m in re.finditer(r"\b(\d{1,2})\.? ([A-Za-z]{3})[a-z]*\.? (\d{4})\b", t):          # «30 Nov 2026»
        mo = MONTHS.get(m.group(2).lower())
        try:
            d = datetime.date(int(m.group(3)), mo, int(m.group(1))) if mo else None
        except ValueError:
            d = None
        if d and 2015 <= d.year <= 2035:
            out.append((m.start(), d))
    return sorted(out)


def text_of(data, mime):
    if mime in ("image/jpeg", "image/png"):           # 1.0.7: a screenshot from the bank — read on this computer, if it can
        try:
            return nfc(OCR(data, mime) or "")[:40000] if OCR else ""
        except Exception:  # noqa: BLE001
            return ""
    if mime != "application/pdf":
        return ""
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        return nfc("\n".join((p.extract_text() or "") for p in r.pages[:5]))[:40000]
    except Exception:  # noqa: BLE001 — no pypdf or an unreadable PDF: the member types the fields
        return ""


def parse(data, mime):
    """→ {"amount", "date" (ISO), "payee", "statement", "n_lines", "read"}. Nothing is guessed: what is not there is None."""
    t = text_of(data, mime)
    low = t.lower()
    r = {"amount": None, "date": None, "payee": "", "statement": False, "n_lines": 0, "read": bool(t.strip()), "doc": ""}
    if not t.strip():
        return r
    dl = [ln for ln in t.split("\n") if _dates(ln) and re.search(AMT, ln)]
    r["n_lines"] = len(dl)
    r["statement"] = bool(re.search(STATEMENT, low[:3000])) or len(dl) >= 4
    if re.search(RX_INVOICE, low) and not re.search(RX_BANK, low):
        r["doc"] = "invoice"                           # 1.0.7: an invoice or a shop's receipt handed in instead of the payment
    m = re.search(LBL_SUM + r"[^\n\d-]{0,30}" + AMT, low)
    if m:
        r["amount"] = money(m.group(2), m.group(3))
    else:
        al = {x for x in (money(a, b) for a, b in re.findall(AMT, t)) if x > 0}
        if len(al) == 1:
            r["amount"] = al.pop()
    ds = _dates(t)
    for m in re.finditer(LBL_DATE, low):
        c = [d for pos, d in ds if 0 <= pos - m.end() <= 40]
        if c:
            r["date"] = c[0].isoformat()
            break
    if not r["date"] and ds:
        r["date"] = ds[0][1].isoformat()
    for m in re.finditer(LBL_PAYEE + r"\s*[:\-]?\s*([^\n]{2,80})", t, re.I):
        p = re.sub(r"\b[A-Z]{2}\d{2}[A-Z0-9 ]{10,34}\b", "", m.group(2))
        p = " ".join(re.sub(r"\b\d{4,}\b", "", p).split()).strip(" :-,;")[:60]
        if re.search(r"address|adrese|country|postal|\bname\b|nosaukums|\(", p, re.I):
            continue                                   # a line of the form, not the payee
        if len(p) >= 2:
            r["payee"] = p
            break
    return r


def tokens(s):
    return {w for w in re.findall(r"[A-ZĀČĒĢĪĶĻŅŠŪŽ0-9]{3,}", nfc(s).upper()) if w not in STOP and not w.isdigit()}


def near(d1, d2, n=DAYS_NEAR):
    try:
        return abs((datetime.date.fromisoformat(str(d1)[:10]) - datetime.date.fromisoformat(str(d2)[:10])).days) <= n
    except ValueError:
        return False


def docs_in(folder):
    """Documents the mail and gateway checks saved: (path, date, amount, seller) — only those with the amount in the name."""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    for dp, _, fs in os.walk(folder):
        for f in fs:
            m = FN_RX.match(nfc(f))
            if m and f.lower().endswith(".pdf"):
                out.append({"path": os.path.join(dp, f), "date": m.group(1), "sum": money(m.group(3), m.group(4)),
                            "name": nfc(os.path.basename(dp))})
    return out


def card_payments(folder, our_iban=""):
    """Card purchases (CTX) in the company's own statements (scripts/invoices.read_statements)."""
    try:
        import invoices
        tx, _ = invoices.read_statements(folder, our_iban)
    except Exception:  # noqa: BLE001
        return []
    return [{"date": t["date"].isoformat(), "sum": abs(float(t["amount"])), "name": str(t.get("cp") or "")[:60]}
            for t in tx if t.get("code") == "CTX"]


def search(amount, date, payee, others=(), docs=(), company=()):
    """→ {"found": [documents], "dup": [ids of receipts], "company": [card payments of the company]}."""
    out = {"found": [], "dup": [], "company": []}
    if not amount or not date:
        return out
    pt, seen = tokens(payee), set()

    def ok(x):
        return abs(float(x["sum"]) - float(amount)) <= 0.01 and near(x["date"], date)
    for x in docs:
        k = nfc(os.path.basename(x["path"]))
        if ok(x) and k not in seen and os.path.isfile(x["path"]):
            seen.add(k)
            out["found"].append(dict(x, named=bool(pt & tokens(x["name"]))))
    out["found"].sort(key=lambda x: (not x["named"], x["date"]))
    for e in others:
        if e.get("sum") and abs(float(e["sum"]) - float(amount)) <= 0.01 and near(e.get("date"), date, 1):
            out["dup"].append(e["id"])
    out["company"] = [x for x in company if ok(x)]
    return out


def inside(path, root):
    """The found document may be shown only if it lies inside the company's documents folder."""
    try:
        rp, rr = os.path.realpath(path), os.path.realpath(root)
        return rp.startswith(rr + os.sep) and os.path.isfile(rp)
    except (OSError, ValueError):
        return False
