# -*- coding: utf-8 -*-
"""FLOKTRON · invoices.py — supplier invoices -> accounting, checked against your bank statement.

Two steps, like everywhere in FLOKTRON:
  1. Your AI assistant READS each document (PDF, photo, scan; any language) and writes one record per document
     into data/invoices/extraction.json (format: docs/INVOICES.md, rules: prompts/50_invoices.md).
     The assistant never invents a number: what it cannot read stays empty and the document is flagged.
  2. This script (no AI, no network) does the bookkeeping logic:
       - skips duplicates (same file content, or same supplier + type + number, compared without spaces, dashes and
         case: "PR-2026/118" = "pr 2026 118") — against the base and inside one batch;
       - a record with an empty amount, number, date or an unknown type is NOT booked: it is listed for a person
         ("needs a look") and stays in the extraction file until it is corrected;
       - reads your bank statements (CSV from any bank; Swedbank-style PDF if `pypdf` is installed) and finds the
         payment of every document: amount + same currency + date window + invoice number or supplier name in the
         payment; the number must stand on its own in the payment text (number "12" does not match "2026-11-12"),
         name words shorter than 4 letters and legal forms (SIA, UAB, GmbH ...) do not count;
         a payment with the same amount but neither number nor name is NOT taken (shown as "similar payment");
         incoming money is skipped (D/K column, or the sign of the amount); the same payment in two overlapping
         statements counts once;
       - sets a status and writes tasks for the finance ray:
           paid and found                     -> no task (goes into the hand-over task)
           proforma closed by a final invoice -> no task
           proforma / order / advance paid, no final invoice -> "request the final invoice"
           not paid, due in the future        -> "pay by <date>"
           not found in the statement         -> "check the payment"
           foreign VAT charged / reverse charge -> one task for the accountant (ESTIMATE, to confirm)
         plus one hand-over task: "pass N documents to accounting".
0.58 — the supplier white list (invoices/payees.json, «trusted»): a document from a supplier that is not trusted
and not found paid is put ON HOLD — no task to pay, not in the hand-over to accounting, not on the accountant's page —
until the manager answers «expected» (✅) or «not ordered» (⛔) on the desk / dashboard, in Telegram or with
--expected / --not-ordered <ID>. Trusted = paid by bank transfer 2+ times in your statements, paid once and found,
or confirmed by the manager (--trust). Documents paid by the company card are never held (the money is already gone).
Switch off with invoices: {whitelist: false}.
Dry run by default (prints only). --apply writes the sheet "Invoices" and rows in "Tasks" of data/floktron_base.xlsx.
Nothing is paid, sent or deleted. Your bank login is never needed: you download the statement yourself.

Usage:
    python3 scripts/invoices.py                       # dry run with config.yaml → invoices
    python3 scripts/invoices.py --apply               # write to the base
    python3 scripts/invoices.py --test --apply        # fictional data: tasks get the prefix "TEST:"
Options: --folder <dir>  --extraction <json>  --statements <dir>  --base <xlsx>  --iban <IBAN>  --ray L7  --today YYYY-MM-DD
Try it on the fictional set:  python3 scripts/invoices.py --folder tests/fixtures/invoices/docs \\
    --extraction tests/fixtures/invoices/extraction.json --statements tests/fixtures/invoices/docs/statements \\
    --iban LV80BANK0000435195001 --today 2026-11-22 --test
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import unicodedata
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)
import lookalike  # noqa: E402  (0.68: a key for a name in any alphabet; look-alike letters are only a warning)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

HEAD = ["ID", "Added", "Supplier", "Reg. / VAT no.", "Type", "Document no.", "Date", "Due", "Net", "VAT", "Total",
        "Currency", "Payment method", "Status", "Payment in statement", "Linked to", "Category", "File", "Hash",
        "Tasks", "Checked", "Comment"]
TYPES = {"invoice": "Invoice", "proforma": "Proforma", "advance": "Advance invoice", "order": "Order (not an invoice)",
         "delivery": "Delivery note (not an invoice)", "credit": "Credit note"}
PAY = {"bank": "transfer", "card": "card", "advance": "advance set-off", "cash": "cash"}
SKIP_DIRS = {"statements", "Bankas izraksti", "_done", "_archive"}
REQUIRED = ("file", "supplier", "type", "number", "date", "total")
# legal forms and filler words: never enough on their own to say "this payment is that supplier"
WEAK_WORDS = {"SIA", "AS", "UAB", "AB", "OU", "OY", "GMBH", "AG", "KG", "LTD", "LLC", "INC", "BV", "NV", "SRL", "SPA",
              "SAS", "SARL", "SRO", "SL", "SA", "OOO", "ZAO", "PLC", "CO", "THE", "AND", "UND", "BANK", "SHOP", "STORE",
              "ООО", "ЗАО", "ОАО", "ПАО", "АО", "ИП", "ТОВ", "ТОО", "ЧП", "ФОП", "ЕООД", "ООД", "АД", "ΑΕ", "ΕΠΕ", "ΙΚΕ"}


def d(s):
    return dt.date.fromisoformat(s) if s else None


def fmt(x):
    return x.strftime("%d.%m.%Y") if x else "—"


def money(x):
    return f"{x:,.2f}".replace(",", " ")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def workday(day, n):
    while n > 0:
        day += dt.timedelta(days=1)
        if day.weekday() < 5:
            n -= 1
    return day


def nfc(s):
    return unicodedata.normalize("NFC", s)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def to_float(v, signed=False):
    s = str(v or "").strip().replace(" ", "").replace("\u00a0", "").replace("\u2212", "-")
    if re.search(r",\d{1,2}$", s):
        s = s.replace(".", "").replace(",", ".")
    s = s.replace(",", "")
    try:
        x = float(s)
    except ValueError:
        return None
    return x if signed else abs(x)


def ascii_up(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()


def number_in(number, text):
    """The document number stands on its own in the payment text (separators between its parts may differ).
    Returns 'strong' (4+ letters/digits with a digit), 'weak' (shorter: "12" also stands alone in "2026-11-12", so it
    counts only together with the supplier's name) or ''."""
    n = norm(number)
    if not n or not re.search(r"\d", n):
        return ""
    pat = r"(?<![A-Z0-9])" + r"[^A-Z0-9]{0,2}".join(re.escape(ch) for ch in n) + r"(?![A-Z0-9])"
    if not re.search(pat, ascii_up(text)):
        return ""
    return "strong" if len(n) >= 4 else "weak"


def name_words(doc):
    """Usable supplier words from bank_kw: 4+ letters, not a legal form."""
    out = []
    for k in doc.get("bank_kw") or []:
        words = [w for w in re.split(r"[^A-Z0-9]+", ascii_up(k)) if w]
        good = [w for w in words if len(w) >= 4 and w not in WEAK_WORDS]
        if good:
            out.append(norm(" ".join(good)))
    return out


def problems(rec):
    """Why a record cannot be booked yet ('' = fine)."""
    miss = [k for k in REQUIRED if rec.get(k) in (None, "")]
    if rec.get("type") and rec["type"] not in TYPES:
        miss.append(f"type '{rec['type']}' unknown")
    for k in ("net", "vat", "total", "to_pay"):
        v = rec.get(k)
        if v not in (None, "") and (isinstance(v, bool) or not isinstance(v, (int, float))):
            miss.append(f"{k} is not a number")
    if rec.get("date") and not to_date(rec["date"]):
        miss.append("date is not YYYY-MM-DD")
    return ", ".join(miss)


def doc_key(reg, typ, number):
    """Duplicate key: same supplier + type + number, without spaces / dashes / case."""
    return (norm(reg), str(typ or ""), lookalike.name_key(number))       # «СЧ-118» and «ТН-118» are two documents


def to_date(v):
    s = str(v or "").strip()[:10]
    for f in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


# ---------------------------------------------------------------- bank statements
CSV_COLS = {  # header aliases (lower case) → field
    "date": ("date", "booking date", "datums", "trx.date", "op.datums", "data", "kuupäev", "datum"),
    "cp": ("counterparty", "payee", "beneficiary", "saņēmējs/maksātājs", "partner", "name", "gavėjas/mokėtojas", "saaja/maksja"),
    "amount": ("amount", "summa", "suma", "summa eur", "betrag"),
    "details": ("details", "description", "informācija saņēmējam", "reference", "paskirtis", "selgitus", "verwendungszweck"),
    "dc": ("debit/credit", "debets/kredīts", "d/k", "type"),
    "acc": ("counterparty account", "beneficiary account", "payee account", "iban", "saņēmēja konts", "saņēmēja/maksātāja konts",
            "partnera konts", "konta nr.", "gavėjo sąskaita", "saaja/maksja konto", "kontonummer/iban", "iban zahlungsbeteiligter"),
    "cur": ("currency", "valūta", "valiuta", "valuuta", "währung", "ccy"),
}


def read_csv(path):
    raw = open(path, encoding="utf-8-sig", errors="replace").read()
    dialect = csv.Sniffer().sniff(raw[:4000], delimiters=";,\t")
    rows = list(csv.reader(raw.splitlines(), dialect))
    if not rows:
        return []
    head = [h.strip().lower() for h in rows[0]]
    ix = {k: next((head.index(a) for a in al if a in head), None) for k, al in CSV_COLS.items()}
    if ix["date"] is None or ix["amount"] is None:
        return []
    def g(r, k):
        return r[ix[k]] if ix[k] is not None and ix[k] < len(r) else ""
    body = rows[1:]
    # no D/K column: banks write money out as a negative amount — then a positive one is money in
    signed = ix["dc"] is None and any((to_float(g(r, "amount"), True) or 0) < 0 for r in body)
    out, count = [], {}
    for r in body:
        date, amt = to_date(g(r, "date")), to_float(g(r, "amount"), True)
        if not date or amt is None:
            continue
        if g(r, "dc").strip().upper() in ("K", "C", "CR", "CREDIT", "KREDĪTS", "KREDITS"):
            continue  # money in, not a payment
        if signed and amt > 0:
            continue  # money in, not a payment
        cur = (g(r, "cur").strip().upper() or "EUR")[:3]
        # the same payment in two overlapping statements counts once; two equal payments in ONE file stay two
        key = (date.isoformat(), round(abs(amt), 2), cur, norm(g(r, "cp")), norm(g(r, "details")))
        count[key] = count.get(key, 0) + 1
        out.append(dict(date=date, cp=g(r, "cp"), amount=abs(amt), cur=cur, details=g(r, "details"), acc=g(r, "acc"), code="CSV",
                        arch="|".join(map(str, key)) + f"|{count[key]}"))
    return out


# 0.99.73: banks write an amount from 1 000 with a space («1 123.00», «2 000.00»). The old pattern took «123.00» —
# a paid invoice of 1 123 € was then «not found in the statement». An amount is digits with optional thousand groups
# (space, no-break space, thin space), point or comma, and must start after a blank: «HABALV22 123.00» stays 123.00.
AMOUNT = r"(?<!\S)(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)[.,](\d\d)"
PAGE_JUNK = re.compile(r"^(IBAN: .*(Izraksts|Statement)|Op\.datums|Arhivārais nr\.|Dok\. nr\.|Kods|Pretējās puses nosaukums|"
                       r"Reģistrācijas numurs|Informācija saņēmējam|Konta nr\.|Banka \(SWIFT\)|Debets Kredīts|"
                       r"EUR\s+\d\d\.\d\d\.\d{4}\s|(Debeta|Kredīta) apgrozījums|Komisiju kopsumma|Lpp\.nr\.)")


def pdf_amount(text):
    """The amount at the end of a statement line: «1 123.00» / «1 123,00» / «2000.00» -> float; None if there is none."""
    m = re.search(AMOUNT + r"[ \t]*$", str(text or "").rstrip())
    return float(re.sub(r"\D", "", m.group(1)) + "." + m.group(2)) if m else None


def read_pdf(path, our_iban):
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    text = "\n".join((pg.extract_text() or "") for pg in PdfReader(path).pages)
    head = text[:1500]
    m = re.search(r"IBAN:\s*([A-Z0-9 ]{20,34})", head)
    if not re.search(r"(Account statement|Konta pārskats)", head) or not m:
        return []
    if our_iban and not m.group(1).replace(" ", "").startswith(our_iban):
        return []  # another account
    blocks, cur = [], None
    for ln in text.split("\n"):
        if re.match(r"^\d\d\.\d\d\.\d{4}\s", ln) and not re.search(r"balance|atlikums", ln, re.I):
            cur = [ln]
            blocks.append(cur)
        elif cur is not None and not PAGE_JUNK.match(ln.strip()):
            cur.append(ln)  # the page header of the next page is not part of a payment
    out = []
    for b in blocks:
        body = "\n".join(b)
        m = re.search(r"(\d{16})\s+(\w{3})\s", body)
        if not m or m.group(2) == "KOM":
            continue  # no transaction / bank fee
        arch, code = m.group(1), m.group(2)
        date = dt.datetime.strptime(b[0][:10], "%d.%m.%Y").date()
        ai = next(i for i, ln in enumerate(b) if arch in ln)
        # the counterparty's name may run over 2-3 lines before the line with the archive number
        cp = " ".join(x.strip() for x in [b[0][10:]] + b[1:ai] if x.strip())
        if code == "CTX":
            c = re.search(r"CTX PIRKUMS \S+ (\d\d\.\d\d\.\d{4}) " + AMOUNT + r" (\w{3}) \(\d+\)\s*(.*)", body, re.S)
            if not c or c.group(4) != "EUR":
                continue
            amount = float(re.sub(r"\D", "", c.group(2)) + "." + c.group(3))
            date = dt.datetime.strptime(c.group(1), "%d.%m.%Y").date()
            cp = " ".join(x for x in c.group(5).split("\n")[:2] if not re.fullmatch(AMOUNT, x.strip()))
            details = "card"
        else:
            amount = pdf_amount(b[ai])
            if amount is None:
                continue
            # the payment details often run over 2-3 lines, and the invoice number is often on the last one
            details = " ".join(x.strip() for x in b[ai + 1:] if x.strip())[:300]
        out.append(dict(date=date, cp=cp, amount=amount, cur="EUR", details=details, code=code, arch=arch))
    return out


def read_statements(folder, our_iban="", gaps=None, private=False):
    """private=True (1.1.0): the folder of personal statements — a «privat» file is not skipped there."""
    txns, used = {}, []
    if not folder or not os.path.isdir(folder):
        return [], used
    for root, _, files in os.walk(folder):
        for fn in sorted(files):
            p = os.path.join(root, fn)
            low = fn.lower()
            if "privat" in low and not private:
                continue
            got = read_csv(p) if low.endswith(".csv") else read_pdf(p, our_iban) if low.endswith(".pdf") else []
            if got is None:
                if gaps is not None:
                    gaps.append(f"{fn}: PDF statements need 'pip install pypdf' — or download the statement as CSV")
                continue
            if got:
                used.append(os.path.relpath(p, folder).replace(os.sep, "/"))
            for t in got:
                t["key"] = f'{t["arch"]}|{t["code"]}|{t["amount"]:.2f}'
                txns[(t["arch"], t["code"], round(t["amount"], 2))] = t
    return list(txns.values()), used


# ---------------------------------------------------------------- matching and rules
def match_payments(docs, txns, used=()):
    """used — the payments that closed a document in an earlier run: a payment never closes a second one."""
    free = [t for t in txns if t.get("key") not in used]
    payable = [x for x in docs if x["type"] not in ("delivery", "credit") and x.get("to_pay", x["total"]) > 0]
    for doc in sorted(payable, key=lambda x: x["date"]):
        best, best_s = None, -1.0
        cur = (doc.get("currency") or "EUR").upper()
        words = name_words(doc)
        for t in free:
            if abs(t["amount"] - doc["total"]) > 0.005 or t.get("cur", "EUR") != cur:
                continue
            lag = (t["date"] - d(doc["date"])).days
            if lag < -5 or lag > 90:
                continue
            raw = t["cp"] + " " + t["details"]
            txt = norm(raw)
            num = number_in(doc["number"], raw)
            s = (10 if num == "strong" else 1 if num == "weak" else 0) \
                + (2 if any(w in txt for w in words) else 0) + max(0, 1 - abs(lag) / 90)
            if s > best_s:
                best, best_s = t, s
        if best is None:
            continue
        if best_s < 2:
            doc["similar"] = best
            continue
        doc["pay"] = dict(best, how="number in payment" if best_s >= 10 else "name + amount + date")
        free.remove(best)
    by_sup = {}
    for doc in payable:
        if not doc.get("pay"):
            by_sup.setdefault(doc["reg"], []).append(doc)
    for group in by_sup.values():
        if len(group) < 2:
            continue
        total = round(sum(x["total"] for x in group), 2)
        words = name_words(group[0])
        cur = (group[0].get("currency") or "EUR").upper()
        if not words or any((x.get("currency") or "EUR").upper() != cur for x in group):
            continue
        for t in free:
            txt = norm(t["cp"] + " " + t["details"])
            if abs(t["amount"] - total) < 0.005 and t.get("cur", "EUR") == cur and any(w in txt for w in words):
                for x in group:
                    x["pay"] = dict(t, how=f"one payment for {len(group)} documents")
                    x.pop("similar", None)
                free.remove(t)
                break


# ---------------------------------------------------------------- 0.53: the supplier's bank account (a swapped invoice)
def iban_norm(v):
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper())


def iban_ok(v):
    """ISO 13616 check digits (mod 97). A typo or a made-up account fails it."""
    s = iban_norm(v)
    if not re.match(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$", s):
        return False
    n = "".join(str(int(ch, 36)) for ch in s[4:] + s[:4])
    return int(n) % 97 == 1


def accounts(v):
    """Every account a document names (a list, or one string with several), each once, in the order they are printed."""
    out = []
    for one in v if isinstance(v, (list, tuple)) else [v]:
        parts = [one] if iban_ok(one) else re.split(r"[,;|/\r\n]+", str(one or ""))
        out += [a for a in map(iban_norm, parts) if a]
    return list(dict.fromkeys(out))


def pick_accounts(docs, payees):
    """A document with several accounts is judged by the one we do NOT know: a known account beside it proves nothing."""
    for x in docs:
        accs = accounts(x.get("iban"))
        if len(accs) > 1:
            known = [i for k in (payee_key(x), "NAME:" + payee_name(x.get("supplier"))) for i in (payees.get(k) or {}).get("ibans") or []]
            new = [i for i in accs if i not in known]
            x["accounts"], x["accounts_new"] = accs, new
            accs = new or accs
        x["iban"] = accs[0] if accs else ""


def pay_account(t):
    """The account a payment went to, as the bank printed it; "" when the statement does not say."""
    if iban_ok(t.get("acc")):
        return iban_norm(t["acc"])
    m = re.search(r"\b([A-Z]{2}\d{2}[A-Z0-9]{10,30})\b", str(t.get("cp") or "").upper())
    return m.group(1) if m and iban_ok(m.group(1)) else ""


def payee_key(x):
    """The white-list key: the reg. no., else the name. 0.68: the name key keeps the letters of ANY alphabet — before,
    every name not in Latin letters became the same empty key and two firms shared one record."""
    return norm(x.get("reg")) or ("NAME:" + lookalike.name_key(x.get("supplier")))


def load_payees(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict):
        return {}
    e = d.pop("NAME:", None)        # a record made before 0.68 from names not in Latin letters: several firms in one
    if isinstance(e, dict):
        k = "NAME:" + lookalike.name_key(e.get("supplier"))
        if k != "NAME:" and k not in d:        # it keeps the last name it had — and no trust: a person confirms again
            d[k] = {"supplier": e.get("supplier"), "ibans": [], "note": "split from a mixed record (0.68) — confirm again"}
    return d


def load_used(path):
    """{payment: the document it closed} — written by earlier runs."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def save_payees(path, payees):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payees, f, ensure_ascii=False, indent=1, sort_keys=True)
    durable.replace(tmp, path)


def payee_name(name):
    """«Demo Druka, SIA» / «SIA "Demo Druka"» / «DEMO DRUKA SIA LV00TEST…» → DEMODRUKA: the name without legal forms and accounts."""
    s = re.sub(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b", " ", " ".join(lookalike.words_up(name)))
    return "".join(w for w in s.split() if w not in WEAK_WORDS)


def find_payee(payees, x):
    """The white-list ENTRY to keep up to date (never the trust decision — that is trusted_payee): by reg. no., then by
    the exact name without legal forms (only an entry that has no reg. no.: a name on a letter proves nothing about a
    number), then by a known account. Never by the beginning of a name."""
    k = payee_key(x)
    if k in payees:
        return k, payees[k]
    nm = payee_name(x.get("supplier"))
    if not norm(x.get("reg")) and len(nm) >= 3:      # with a reg. no. only that number counts — no other entry by name
        for k2, e in payees.items():
            if k2.startswith("NAME:") and payee_name(e.get("supplier") or k2.replace("NAME:", "")) == nm:
                return k2, e
    acc = iban_norm(x.get("iban"))
    if acc:
        for k2, e in payees.items():
            if acc in (e.get("ibans") or []):
                return k2, e
    return k, None


def _first_word(name):
    s = re.sub(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b", " ", " ".join(lookalike.words_up(name)))
    w = [x for x in s.split() if x not in WEAK_WORDS]
    return w[0] if w else ""


def _reg_of(k, e):
    return "" if k.startswith("NAME:") else k


def trusted_payee(payees, x):
    """0.58 (strict): is the document's supplier trusted? → (entry | None, why, hint).
    Trust comes ONLY from the registration number on the document, or from an account on the document that you already
    paid to / confirmed. A similar name is never trust — only a hint «looks like …» for the manager.
    An account known for a supplier with ANOTHER reg. no. is never trust either (and is said in the hint)."""
    reg, acc = norm(x.get("reg")), iban_norm(x.get("iban"))
    if reg and "trusted" in (payees.get(reg) or {}):
        return payees[reg], "reg", ""
    if acc and not x.get("accounts_new"):            # a known account beside an unknown one is not trust
        for k2, e in payees.items():
            if acc in (e.get("ibans") or []):
                other = _reg_of(k2, e)
                if reg and other and other != reg:
                    return None, "", f"the account belongs to «{e.get('supplier') or k2}» (another reg. no.) — check"
                return e, "iban", ""
    nm, hint = payee_name(x.get("supplier")), ""
    odd = lookalike.mixed(x.get("supplier")) or lookalike.trick_chars(x.get("supplier"))
    listed = {k2: e for k2, e in payees.items() if "trusted" in e or e.get("ibans") or e.get("paid")}   # not the ones that only wait
    twin = lookalike.looks_like(x.get("supplier"), [e.get("supplier") for e in listed.values() if e.get("supplier")])
    if twin:                                         # 0.68: «Dеmo Druka» with a letter of another alphabet
        return None, "", (f"the name is written with look-alike letters of another alphabet — it imitates «{twin}» "
                          "on the white list; do not pay before you call the supplier by a number you already had")
    if odd:
        hint = "the name mixes alphabets or holds invisible characters — read it letter by letter"
    if len(nm) >= 3 and not hint:
        for k2, e in listed.items():
            if reg and k2 == reg:
                continue
            other = payee_name(e.get("supplier") or k2.replace("NAME:", ""))
            fw = _first_word(e.get("supplier") or k2.replace("NAME:", ""))
            if other and (other == nm or (min(len(other), len(nm)) >= 4 and (other.startswith(nm) or nm.startswith(other)))
                          or (len(fw) >= 4 and fw == _first_word(x.get("supplier")))):
                hint = (f"looks like «{e.get('supplier') or k2}» on the white list, but the "
                        + ("reg. no. differs" if reg and _reg_of(k2, e) else "reg. no. / account do not match")
                        + " — check before you answer")
                break
    return None, "", hint


AUTO = re.compile(r"^(paid \d+ times|payment found in the statement)")       # trust that no person gave


def recheck_payees(payees, txns):
    """Entries made before the account was compared: trust that no person gave stays only where every account of the
    entry was really paid to and belongs to no other reg. no.; accounts nobody confirmed or paid to are forgotten.
    Once per entry («v»: 2), and only when there are statements to judge by. → the names that wait for the manager again."""
    paid = {pay_account(t) for t in txns if t.get("code") != "CTX"} - {""}
    if not txns:
        return []
    owners, out = {}, []
    for k, e in payees.items():
        for acc in set(e.get("ibans") or []) if _reg_of(k, e) else ():
            owners[acc] = owners.get(acc, 0) + 1
    for k, e in payees.items():
        if e.get("v") == 2:
            continue
        e["v"] = 2
        auto = AUTO.match(str(e.get("source") or ""))
        if "trusted" in e and not auto:                       # a person's own answer
            continue
        was, by_hand = list(e.get("ibans") or []), e.get("confirmed") or []
        if not _reg_of(k, e):                                 # an entry of a name: its accounts are only those really paid to
            e["ibans"] = [i for i in was if i in paid or i in by_hand]
        elif not (auto and was and all(i in paid or i in by_hand for i in was) and all(owners[i] == 1 for i in was)):
            e["ibans"] = [i for i in was if i in by_hand]     # a paid account too: before, it came here by the name alone
            if auto:
                for f in ("trusted", "source", "paid"):
                    e.pop(f, None)
                e["note"] = "trusted without a check of the account — confirm again"
                out.append(e.get("supplier") or k)
    return out


def statement_payees(txns, payees, our_name=""):
    """0.58: counterparties of OUTGOING payments in the statements → the white list. 2+ payments = trusted.
    Card purchases (code CTX) are not suppliers to trust. A person's own hand-set entry is never overridden.
    A payment proves a name and an ACCOUNT, never a reg. no.: it goes to the entry of the name («NAME:…»), and to an entry
    with a reg. no. only when that entry — and no other one — already holds the account that was paid."""
    seen, by_acc = {}, {}
    own = payee_name(our_name)
    for t in txns:
        if t.get("code") == "CTX":
            continue
        nm = payee_name(t.get("cp"))
        if len(nm) < 3 or (own and nm == own):
            continue
        e = seen.setdefault(nm, {"supplier": re.sub(r"\s*\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b.*$", "", str(t.get("cp") or "")).strip()[:60], "n": 0, "ibans": set()})
        e["n"] += 1
        acc = pay_account(t)
        if acc:
            e["ibans"].add(acc)
            by_acc[acc] = by_acc.get(acc, 0) + 1
    refused = {payee_name(e.get("supplier")) for e in payees.values() if e.get("trusted") is False}
    changed = 0

    def trust(e, n):
        nonlocal changed
        e["paid"] = max(int(e.get("paid") or 0), n)
        if "trusted" not in e and n >= 2:
            e["trusted"], e["source"], e["v"] = True, f"paid {n} times (bank statement)", 2
            changed += 1
    for nm, v in seen.items():
        k, e = find_payee(payees, {"supplier": v["supplier"], "reg": ""})
        if e is None:
            e = payees.setdefault("NAME:" + nm, {"supplier": v["supplier"], "ibans": [], "v": 2})
            changed += 1
        for acc in sorted(v["ibans"]):
            if acc not in e.setdefault("ibans", []):
                e["ibans"].append(acc)
                changed += 1
        trust(e, 0 if nm in refused else v["n"])              # a supplier marked «do not trust» is not trusted by its name either
    for acc, n in by_acc.items():
        having = [e for k, e in payees.items() if not k.startswith("NAME:") and acc in (e.get("ibans") or [])]
        if len(having) == 1:
            trust(having[0], n)
    return changed


def whitelist(docs, tasks, payees):
    """0.58: documents of suppliers that are not trusted → on hold, their tasks removed. → the held documents.
    Strict: trusted by reg. no. or a known account only (trusted_payee); a similar name is only a hint."""
    held = []
    for x in docs:
        if x["type"] in ("delivery", "credit") or x.get("pay_method") == "card" or x.get("own_pay") or x.get("status") == ST_ZERO:
            continue
        if x.get("pay"):                       # the money is gone, nothing to hold; trust — only to the account it went to
            k, acc, to = payee_key(x), iban_norm(x.get("iban")), pay_account(x["pay"])
            if to and to in (x.get("accounts") or []):
                pass                               # several accounts on it: the payment is right, but it gives no trust
            elif acc and to and acc != to:
                x["comment"] = "; ".join(filter(None, [x["comment"], "⚠ the payment went to another account than the one on this document — check"]))
            elif acc and to and not any(acc in (e.get("ibans") or []) for k2, e in payees.items() if k2 != k and not k2.startswith("NAME:")):
                e = payees.setdefault(k, {"supplier": x["supplier"], "ibans": [], "v": 2})
                x["acc_ok"] = True
                if "trusted" not in e:
                    e["trusted"], e["source"], e["v"] = True, f"payment found in the statement ({x['number']})", 2
            continue
        e, _why, hint = trusted_payee(payees, x)
        if e and e.get("trusted") is True:
            x["acc_ok"] = True
            continue
        x["hold"] = True
        x["status"] = "On hold · new supplier — expected?" if not (e and e.get("trusted") is False) else "On hold · supplier marked «do not trust»"
        x["comment"] = "; ".join(filter(None, [x["comment"], f"⚠ {hint}" if hint else "",
                                                "the manager answers ✅ expected / ⛔ not ordered (desk, Telegram or "
                                                f"python3 scripts/invoices.py --expected / --not-ordered <ID>)"]))
        for t in list(tasks):
            if t["doc"] is x:
                tasks.remove(t)
            elif isinstance(t["doc"], list) and x in t["doc"]:
                t["doc"] = [z for z in t["doc"] if z is not x]
                if not t["doc"]:
                    tasks.remove(t)
        held.append(x)
    return held


def remember_accounts(docs, payees, first):
    """Which of the accounts seen for the first time to keep. An account from a document that waits for the manager is only
    noted with it («held») and becomes known by «expected»; one from a document nobody let through is not kept at all."""
    keep = {}
    for x in docs:
        key, acc = payee_key(x), iban_norm(x.get("iban"))
        if acc not in (first.get(key) or {}).get("ibans", []):
            continue
        if x.get("acc_ok"):
            k = keep.setdefault(key, {"supplier": x["supplier"], "ibans": []})
            if acc not in k["ibans"]:
                k["ibans"].append(acc)
        else:
            if x.get("hold"):
                payees.setdefault(key, {"supplier": x["supplier"], "ibans": [], "v": 2}).setdefault("held", {})[x["id"]] = acc
            x["comment"] = x["comment"].replace(FIRST_ACC, "first account of this supplier")
    return keep


FIRST_ACC = "first account of this supplier (remembered)"


def answer_hold(wb, inv_id, yes, payees, today, by="the manager"):
    """✅ expected → «To pay by …» + a task to pay + the supplier becomes trusted; ⛔ → «Closed · not ordered».
    Only rows that are on hold. → a short line for the log, or '' if there is nothing to do."""
    if "Invoices" not in wb.sheetnames:
        return ""
    ws = wb["Invoices"]
    h = {str(c.value): i for i, c in enumerate(ws[1]) if c.value}
    for r in ws.iter_rows(min_row=2):
        if str(r[h["ID"]].value) != str(inv_id) or not str(r[h["Status"]].value or "").startswith("On hold"):
            continue
        sup, num, tot = r[h["Supplier"]].value, r[h["Document no."]].value, float(r[h["Total"]].value or 0)
        key = payee_key({"supplier": sup, "reg": r[h["Reg. / VAT no."]].value or ""})
        acc = ((payees.get(key) or {}).get("held") or {}).pop(str(inv_id), "")
        if not yes:
            r[h["Status"]].value = f"Closed · not ordered ({by} ⛔ {today:%d.%m})"
            return f"{inv_id} ⛔ not ordered"
        due = to_date(r[h["Due"]].value)
        r[h["Status"]].value = (f"To pay by {fmt(due)}" if due and due >= today else "Check the payment") + f" · expected ({by} ✅)"
        e = payees.setdefault(key, {"supplier": sup, "ibans": []})
        # another account became known, or the supplier was let through without one, while this document waited
        swapped = bool(acc) and acc not in (e.get("ibans") or []) and (bool(e.get("ibans")) or unconfirmed(e))
        if swapped and "Comment" in h:
            r[h["Comment"]].value = "; ".join(filter(None, ["⚠ NEW account — not one known for this supplier", str(r[h["Comment"]].value or "")]))
        if "Tasks" in wb.sheetnames:
            wt = wb["Tasks"]
            tid = f"I{today:%Y%m%d}-H{wt.max_row:03d}"
            stop = "⚠ STOP — check the account first. " if swapped or ACC_WARN.search(str(r[h["Comment"]].value or "") if "Comment" in h else "") else ""
            wt.append([tid, today.isoformat(), "L7", stop + f"Pay {sup} no. {num}: {money(tot)} EUR" + (f" by {fmt(due)}" if due else "")
                       + " (the manager: expected)", "invoices → accounting", (due or today).isoformat(), "New", "", "", "", ""])
            old = str(r[h["Tasks"]].value or "")
            r[h["Tasks"]].value = ", ".join(filter(None, [old, tid]))
        if acc and not swapped and not e.get("ibans"):    # its first account; a second one is confirmed only with --iban-ok
            e["ibans"] = [acc]
        e["v"] = 2
        e["trusted"], e["source"] = True, f"{by} ✅ {today:%d.%m} ({num})"   # exactly this reg. no. — never a look-alike entry
        return f"{inv_id} ✅ expected"
    return ""


ACC_WARN = re.compile(r"⚠ (NEW account|the account on the document fails)")


def unconfirmed(e):
    """The supplier is let through, but no account of theirs is known: the next letter must not bring its own. Known — «expected»
    for a document that names the account, --iban-ok, a real payment to it."""
    return bool(e) and e.get("trusted") is True and not e.get("ibans")


def check_payees(docs, tasks, payees, today):
    """The account on each document against the accounts this supplier was paid to before.
    A NEW account for a known supplier is the classic swapped invoice: the task to pay gets a stop sign and one more
    task asks to confirm it by a phone number you already have. Never updated by itself — a person confirms
    (python3 scripts/invoices.py --iban-ok <reg. no.> <IBAN>). → the accounts seen for the first time (to remember)."""
    first = {}
    for x in docs:
        acc = iban_norm(x.get("iban"))
        if not acc or x["type"] == "delivery":
            continue
        key, known = payee_key(x), (payees.get(payee_key(x)) or {}).get("ibans") or []
        warn = ""
        many, new = x.get("accounts") or [acc], x.get("accounts_new")
        if not all(iban_ok(i) for i in many):
            warn = "the account on the document fails the IBAN check digits"
        elif new:                                    # never remembered from here: each one is confirmed with --iban-ok
            warn = f"NEW account — the document names {len(many)} accounts, {len(new)} of them not known for this supplier"
        elif len(many) > 1:
            pass
        elif known and acc not in known:
            warn = f"NEW account — not one of the {len(known)} this supplier was paid to before"
        elif unconfirmed(payees.get(key)) and pay_account(x.get("pay") or {}) != acc:
            warn = "NEW account — no account of this supplier is confirmed yet"
        elif not known:
            first.setdefault(key, {"supplier": x["supplier"], "ibans": []})
            if acc not in first[key]["ibans"]:
                first[key]["ibans"].append(acc)
            x["comment"] = "; ".join(filter(None, [x["comment"], FIRST_ACC]))
        if not warn:
            continue
        x["iban_warn"] = warn
        x["comment"] = "; ".join(filter(None, [f"⚠ {warn}", x["comment"]]))
        for t in tasks:
            if t["doc"] is x and t["text"].startswith("Pay "):
                t["text"] = "⚠ STOP — check the account first. " + t["text"]
        tasks.append(dict(doc=x, due=today, text=(
            f"⚠ {x['supplier']} no. {x['number']}: {warn}. Before any payment call the supplier on a number you already "
            f"have (not one from this letter) and confirm the account. If it is right: python3 scripts/invoices.py --iban-ok "
            f"{x.get('reg') or x['supplier']} <the IBAN from the document>. Account numbers are not repeated in "
            f"messages; known ones are in invoices/payees.json")))
    return first


ST_PERS = "Closed · personal: paid from a personal account"     # 1.1.0 — not in the company's export
ST_ZERO = "Closed · 0.00 — not an expense"
CHECK = ("Not found in statement", "Check the payment")             # what a person decides by hand (1.1.0)
DEC = {"c": "Closed · accepted by the manager (company, payment not confirmed)", "p": "Closed · personal — the manager's decision",
       "n": "Closed · not accepted"}


def personal_payments(docs, folder, gaps=None):
    """1.1.0 (invoices.personal_statements): a document not paid from the company account but found in a personal
    statement (a card of the owner) — «personal», not «check the payment». The same matching as for the company."""
    if not folder:
        return 0
    txns, _ = read_statements(folder, "", gaps, private=True)
    rest = [x for x in docs if not x.get("pay")]
    match_payments(rest, txns)
    n = 0
    for x in rest:
        if x.get("pay"):
            x.pop("similar", None)
            x["own_pay"] = x.pop("pay")
            n += 1
    return n


def answer_check(wb, inv_id, ans, today, by="the manager"):
    """1.1.0: a person's decision on a document whose payment was not found: c — the company's (accepted by hand),
    p — personal (not a company cost), n — not accepted, u — undo the decision. Its task «check the payment» is closed.
    → a short line for the log, or '' if there is nothing to do."""
    if "Invoices" not in wb.sheetnames or ans not in ("c", "p", "n", "u"):
        return ""
    ws = wb["Invoices"]
    h = {str(c.value): i for i, c in enumerate(ws[1]) if c.value}
    for r in ws.iter_rows(min_row=2):
        if str(r[h["ID"]].value) != str(inv_id):
            continue
        st = str(r[h["Status"]].value or "")
        if ans == "u":
            if not st.startswith(tuple(DEC.values())):
                return ""
            r[h["Status"]].value = f"Not found in statement · decision undone ({by} {today:%d.%m})"
            return f"{inv_id} ↩ undone"
        if not st.startswith(CHECK):
            return ""
        r[h["Status"]].value = f"{DEC[ans]} ({by} {today:%d.%m})"
        tids = {x.strip() for x in str(r[h["Tasks"]].value or "").split(",") if x.strip()} if "Tasks" in h else set()
        if tids and "Tasks" in wb.sheetnames:
            wt = wb["Tasks"]
            th = {str(c.value): i for i, c in enumerate(wt[1]) if c.value}
            for tr in wt.iter_rows(min_row=2):
                if str(tr[th["Task ID"]].value) in tids and str(tr[th["Status"]].value or "") == "New" and "check the payment" in str(tr[th["Task"]].value or "").lower():
                    tr[th["Status"]].value = "Done"
        return f"{inv_id} {ans}"
    return ""


def decide(docs, today, home="LV"):
    by_num = {(x["reg"], x["number"]): x for x in docs}
    tasks, foreign, rc, final = [], [], [], {}
    for x in docs:
        x.update(link="", status="", comment=x.get("note", ""))
        if x.get("settles") and (x["reg"], x["settles"]) in by_num:
            by_num[(x["reg"], x["settles"])]["closed_by"] = x["number"]
    for x in docs:
        pay = x.get("pay")
        if x.get("own_pay") and x["type"] not in ("delivery", "credit"):   # 1.1.0: found in a personal statement, not the company's
            x["status"] = f"{ST_PERS} {fmt(x['own_pay']['date'])} — not a company cost"
            continue
        if x["type"] in ("invoice", "receipt") and not x.get("settles") and abs(x["total"]) < 0.005:   # 1.1.0: free, a discount, a trial
            x["status"] = ST_ZERO
            continue
        if x["type"] == "delivery":
            x["status"] = "Not a payment document"
            x["link"] = f"invoice {x['ref']}" if x.get("ref") else ""
            continue
        if x["type"] == "credit":
            x["status"] = "Credit note — check it is set off"
            tasks.append(dict(doc=x, due=workday(today, 3), text=f"Credit note {x['supplier']} no. {x['number']} ({money(x['total'])} EUR): check that it is set off or refunded"))
            continue
        if x["type"] == "invoice" and x.get("settles"):
            p = by_num.get((x["reg"], x["settles"]))
            x["link"] = f"proforma {x['settles']}"
            if p and p.get("pay"):
                x["status"] = f"Paid by advance {fmt(p['pay']['date'])}"
            else:
                x["status"] = "Advance set-off — advance not found in statement"
                tasks.append(dict(doc=x, due=workday(today, 2), text=f"Check the advance {x['settles']} ({x['supplier']}): final invoice {x['number']} is set off against it, but the payment is not in the statement"))
        elif x["type"] == "proforma" and x.get("closed_by"):
            x["status"] = f"Closed by invoice {x['closed_by']}" + (f" · paid {fmt(pay['date'])}" if pay else "")
            x["link"] = f"invoice {x['closed_by']}"
        elif pay and (x["type"] in ("proforma", "order") or (x["type"] == "advance" and not x.get("counts_as_tax_invoice"))):
            x["status"] = f"Paid {fmt(pay['date'])} · no final invoice"
            final.setdefault(x["reg"], []).append(x)
        elif pay:
            x["status"] = f"Paid {fmt(pay['date'])}"
        else:
            due = d(x.get("due"))
            if due and due >= today:
                x["status"] = f"To pay by {fmt(due)}"
                tasks.append(dict(doc=x, due=due, text=f"Pay {x['supplier']} {TYPES[x['type']].lower()} no. {x['number']} of {fmt(d(x['date']))}: {money(x['total'])} EUR by {fmt(due)}"))
            else:
                sim = x.get("similar")
                hint = f"; similar payment {fmt(sim['date'])} {sim['amount']:.2f} to '{sim['cp'][:25]}' — another payee?" if sim else ""
                x["status"] = "Not found in statement" + (" (similar payment)" if sim else "")
                tasks.append(dict(doc=x, due=workday(today, 2), text=f"Check the payment: {x['supplier']} no. {x['number']} of {fmt(d(x['date']))}, {money(x['total'])} EUR — not found in the statement" + (f", was due {fmt(due)}" if due else "") + hint))
        vc = x.get("vat_country") or home
        if vc != home and x["vat"] > 0 and not x.get("closed_by"):
            foreign.append(x)
            x["comment"] = "; ".join(filter(None, [x["comment"], f"VAT of {vc} {money(x['vat'])} EUR — not {home} VAT (ESTIMATE: not deductible at home, confirm with the accountant)"]))
        if vc != home and x["vat"] == 0 and x.get("reverse_charge"):
            rc.append(x)
            x["comment"] = "; ".join(filter(None, [x["comment"], f"reverse charge: self-account the VAT in the {home} return (ESTIMATE)"]))
    for grp in final.values():
        x, nums = grp[0], ", ".join(z["number"] for z in grp)
        kind = {"proforma": "proforma", "order": "order", "advance": "advance invoice"}[x["type"]]
        order = f" (order {x['order']})" if x.get("order") else ""
        tasks.append(dict(doc=grp, due=workday(today, 3), text=(
            f"Ask {x['supplier']} for the final invoice for {kind} no. {nums}{order}: paid {money(sum(z['total'] for z in grp))} EUR "
            f"on {fmt(x['pay']['date'])} ({PAY.get(x['pay_method'], x['pay_method'])}); without it the cost cannot be booked")))
    if foreign or rc:
        t = "For the accountant (ESTIMATE, to confirm): "
        if foreign:
            t += (f"foreign VAT in {len(foreign)} invoices ({'/'.join(sorted({z['vat_country'] for z in foreign}))}), "
                  f"{money(sum(z['vat'] for z in foreign))} EUR — usually not deductible at home; give your own VAT number when ordering in the EU. ")
        if rc:
            t += f"Reverse charge in {len(rc)} invoices (no. {', '.join(z['number'] for z in rc)}, {money(sum(z['net'] for z in rc))} EUR) — self-account the VAT."
        tasks.append(dict(doc=foreign + rc, due=workday(today, 5), text=t.strip()))
    return tasks


# ---------------------------------------------------------------- main
def load_cfg(path):
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            return (yaml.safe_load(f) or {}).get("invoices") or {}
    except (OSError, ImportError):
        return {}


def iban_confirm(a, cfg):
    """--iban-ok <reg. no. or supplier name> <IBAN>: a person confirmed the account (by a number they already had)."""
    who, acc = a.iban_ok
    acc = iban_norm(acc)
    if not iban_ok(acc):
        print("Not a valid IBAN (check digits) — nothing changed")
        return 1
    base = a.base or os.path.join(DATA, "floktron_base.xlsx")
    path = cfg.get("payees") or os.path.join(os.path.dirname(os.path.abspath(base)), "invoices", "payees.json")
    payees = load_payees(path)
    key = norm(who) if re.search(r"\d", who) else "NAME:" + lookalike.name_key(who)
    e = payees.setdefault(key, {"supplier": who, "ibans": []})
    if acc not in e["ibans"]:
        e["ibans"].append(acc)
    if acc not in e.setdefault("confirmed", []):
        e["confirmed"].append(acc)
    save_payees(path, payees)
    print(f"Confirmed. This supplier now has {len(e['ibans'])} known account(s) in {path}")
    return 0


def hold_cli(a, cfg):
    """--expected / --not-ordered <ID>, --trust <reg. no. or name>: the manager's answer from the command line."""
    base = a.base or os.path.join(DATA, "floktron_base.xlsx")
    path = cfg.get("payees") or os.path.join(os.path.dirname(os.path.abspath(base)), "invoices", "payees.json")
    payees = load_payees(path)
    today = d(a.today) if a.today else dt.date.today()
    if a.trust:
        k, e = find_payee(payees, {"supplier": a.trust, "reg": a.trust if re.search(r"\d", a.trust) else ""})
        e = e if e is not None else payees.setdefault(k, {"supplier": a.trust, "ibans": []})
        e["trusted"], e["source"] = True, f"--trust {today:%d.%m}"
        save_payees(path, payees)
        print(f"Trusted: {e['supplier']} (in {path}). Its next documents go straight to accounting."
              + ("" if re.search(r"\d", a.trust) else "\n  By name only: its documents are trusted when they carry an account you"
                 " already paid to. Better: --trust <reg. no.> (a similar name is never trust)."))
        return 0
    import openpyxl
    sys.path.insert(0, HERE)
    import safe_xlsx  # noqa: F401
    from runlock import RunLock
    lock = RunLock(os.path.join(os.path.dirname(os.path.abspath(base)), ".floktron.lock"))
    if not lock.acquire():
        print("Another FLOKTRON run is writing the base right now — try again in a few minutes.")
        return 2
    try:
        wb = openpyxl.load_workbook(base)
        msg = answer_hold(wb, a.expected or a.not_ordered, bool(a.expected), payees, today)
        if not msg:
            print("No document on hold with this ID — nothing changed")
            return 1
        tmp = base + ".tmp"
        wb.save(tmp)
        durable.replace(tmp, base)
        save_payees(path, payees)
        print(msg)
        return 0
    finally:
        lock.release()


def person_said_yes(a, kind, text, args):
    """0.72: a command that confirms something waits for the manager's «yes» on the phone (scripts/action_gate.py).
    The command line cannot know who typed it — a person or an AI assistant."""
    import action_gate
    try:
        import yaml
        with open(a.config, encoding="utf-8") as f:
            full = yaml.safe_load(f) or {}
    except (OSError, ImportError, ValueError):
        full = {}
    data = os.path.dirname(os.path.abspath(a.base)) if a.base else None
    return action_gate.confirm(full, kind, text, args, data=data)


def short_acc(acc):
    acc = iban_norm(acc)
    return f"{acc[:4]}…{acc[-4:]}" if len(acc) > 8 else "…"


def run(a):
    cfg = load_cfg(a.config)
    if getattr(a, "iban_ok", None):
        who, acc = a.iban_ok
        if iban_ok(iban_norm(acc)) and not person_said_yes(
                a, "iban-ok", f"{lookalike.clean(who)[:80]} → {short_acc(acc)}", [lookalike.name_key(who), iban_norm(acc)]):
            return 3
        return iban_confirm(a, cfg)
    if getattr(a, "trust", None) and not person_said_yes(
            a, "trust", lookalike.clean(a.trust)[:80], [lookalike.name_key(a.trust)]):
        return 3
    if getattr(a, "expected", None) and not person_said_yes(
            a, "expected", f"ID {lookalike.clean(a.expected)[:40]}", [str(a.expected)]):
        return 3
    if getattr(a, "expected", None) or getattr(a, "not_ordered", None) or getattr(a, "trust", None):
        return hold_cli(a, cfg)
    inv = os.path.join(DATA, "invoices")
    folder = a.folder or cfg.get("folder") or os.path.join(inv, "inbox")
    extraction = a.extraction or cfg.get("extraction") or os.path.join(inv, "extraction.json")
    statements = a.statements or cfg.get("statements") or os.path.join(inv, "statements")
    our_iban = (a.iban or cfg.get("our_iban") or "").replace(" ", "")
    home = (cfg.get("home_country") or (cfg.get("our_vat") or "LV")[:2]).upper()
    ray = a.ray or cfg.get("ray") or "L7"
    base = a.base or os.path.join(DATA, "floktron_base.xlsx")
    today = d(a.today) if a.today else dt.date.today()
    if not os.path.exists(extraction):
        print(f"No extraction file yet: {extraction}\nAsk your AI assistant to read the documents (prompts/50_invoices.md).")
        return 1
    with open(extraction, encoding="utf-8") as f:
        raw_docs = json.load(f).get("docs") or []
    recs, unbookable = {}, []
    for r in raw_docs:
        why = problems(r) if isinstance(r, dict) else "not a record"
        if why:
            unbookable.append(f"{(r.get('file') if isinstance(r, dict) else '') or '?'}: {why}")
            if isinstance(r, dict) and r.get("file"):
                recs[nfc(r["file"])] = None   # known file, but not booked until corrected
            continue
        recs[nfc(r["file"])] = dict(r, file=nfc(r["file"]), reg=r.get("reg") or "", date=to_date(r["date"]).isoformat(),
                                    number=str(r["number"]).strip(), net=r.get("net") or 0, vat=r.get("vat") or 0,
                                    pay_method=r.get("pay_method") or "bank",
                                    due=to_date(r["due"]).isoformat() if r.get("due") and to_date(r["due"]) else None)

    wb, have_hash, have_key, max_id = None, set(), set(), 0
    if a.apply or os.path.exists(base):
        import openpyxl
        sys.path.insert(0, HERE)
        import safe_xlsx  # noqa: F401  (supplier names and numbers come from outside: never let them become formulas)
        if os.path.exists(base):
            wb = openpyxl.load_workbook(base)
            if "Invoices" in wb.sheetnames:
                ws = wb["Invoices"]
                h = [c.value for c in ws[1]]
                for r in ws.iter_rows(min_row=2, values_only=True):
                    row = dict(zip(h, r))
                    have_hash.add(row.get("Hash"))
                    have_key.add(doc_key(row.get("Reg. / VAT no."), row.get("Type"), row.get("Document no.")))
                    m = re.match(r"T?INV-(\d+)$", str(row.get("ID") or ""))
                    if m:
                        max_id = max(max_id, int(m.group(1)))
        elif a.apply:
            sys.exit(f"Base not found: {base} (run scripts/base_create.py first)")

    new, dup, unread, seen, seen_key = [], [], [], {}, {}
    forwarded = re.compile(r"(^|/)(FW|FWD|RE)[_: ]|\(\d\)\.pdf$", re.I)
    for rel, rec in sorted(((k, v) for k, v in recs.items() if v), key=lambda kv: (bool(forwarded.search(kv[0])), kv[0])):
        p = os.path.join(folder, rel)
        if not os.path.exists(p):
            print("! file not found:", rel)
            continue
        rec["hash"] = sha(p)
        key = doc_key(rec["reg"], TYPES[rec["type"]], rec["number"])
        if rec["hash"][:12] in have_hash or key in have_key:
            dup.append(f"{rel} (already in the base)")
        elif rec["hash"] in seen:
            dup.append(f"{rel} = copy of {seen[rec['hash']]}")
        elif key in seen_key:   # another file (a scan, a photo) of the same document
            dup.append(f"{rel} = same supplier, type and number as {seen_key[key]}")
        else:
            seen[rec["hash"]] = rel
            seen_key[key] = rel
            new.append(rec)
    for root, dirs, files in os.walk(folder):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            rel = nfc(os.path.relpath(os.path.join(root, fn), folder).replace(os.sep, "/"))  # "/" as in the extraction file, on Windows too
            if fn.lower().endswith((".pdf", ".jpg", ".jpeg", ".png", ".heic")) and rel not in recs:
                unread.append(rel)

    gaps = []
    txns, used = read_statements(statements, our_iban, gaps)
    payees_path = cfg.get("payees") or os.path.join(os.path.dirname(os.path.abspath(base)), "invoices", "payees.json")
    used_path = os.path.join(os.path.dirname(os.path.abspath(payees_path)), "payments_used.json")
    spent = load_used(used_path)
    match_payments(new, txns, spent)
    personal_payments(new, cfg.get("personal_statements") or "", gaps)   # 1.1.0
    tasks = decide(new, today, home)
    payees = load_payees(payees_path)
    held, again, wl = [], [], cfg.get("whitelist", True) is not False
    if wl:
        again = recheck_payees(payees, txns)
    pre, tpre = ("TINV", "TI") if a.test else ("INV", "I")
    seq = max_id + 1   # after the highest ID in the sheet: deleted rows never make an ID come back
    for x in sorted(new, key=lambda z: z["date"]):
        x["id"] = f"{pre}-{seq:04d}"
        seq += 1
    for e in payees.values():
        for x in new:
            (e.get("held") or {}).pop(x["id"], None)      # left by a row somebody deleted from the sheet
    pick_accounts(new, payees)     # the IDs come first: an account that waits belongs to one row, never to a number two documents may share
    first_seen = check_payees(new, tasks, payees, today)
    if wl:
        statement_payees(txns, payees, cfg.get("our_name") or "")
        held = whitelist(new, tasks, payees)
        first_seen = remember_accounts(new, payees, first_seen)

    hand = [x for x in new if not x.get("hold")]   # 0.58: held documents do not go to accounting yet
    if hand:
        fin = [x for x in hand if x["type"] not in ("delivery",)]
        tot = sum(x["total"] for x in fin if not x.get("closed_by") and x["type"] != "credit")
        paid = sum(1 for x in fin if x["status"].startswith(("Paid", "Closed")))
        dates = [d(x["date"]) for x in hand]
        tasks.append(dict(doc=hand, due=workday(today, 3), text=(
            f"Pass {len(hand)} supplier documents ({fmt(min(dates))}–{fmt(max(dates))}) to accounting, {money(tot)} EUR; "
            f"payment found in the statement: {paid} of {len(fin)}. Sheet 'Invoices', {min(x['id'] for x in hand)}…{max(x['id'] for x in hand)}")))
    stamp = today.strftime("%Y%m%d")
    for i, t in enumerate(tasks, 1):
        t["id"] = f"{tpre}{stamp}-{i:02d}"
        for z in (t["doc"] if isinstance(t["doc"], list) else [t["doc"]]):
            z.setdefault("task_ids", []).append(t["id"])

    print(f"Statements: {len(txns)} payments from " + ("; ".join(used) or "— none —"))
    for g in gaps:
        print("  gap:", g)
    print(f"New documents: {len(new)} · duplicates / already in base: {len(dup)} · not read yet: {len(unread)}"
          + (f" · needs a look: {len(unbookable)}" if unbookable else ""))
    for u in unbookable:
        print("  needs a look (not booked — correct the record, never guess a figure):", u)
    for u in dup:
        print("  duplicate:", u)
    for u in unread:
        print("  not read yet (no record in the extraction file):", u)
    for x in sorted(new, key=lambda z: z["date"]):
        p = x.get("pay")
        print(f"  {x['id']} {x['date']} {x['supplier'][:30]:30} {TYPES[x['type']][:15]:15} {x['number']:13} {x['total']:9.2f}  {x['status']}"
              + (f"  [{p['how']}]" if p else ""))
    if held:
        print(f"On hold — new suppliers, the manager answers first ({len(held)}): " + ", ".join(f"{x['id']} {x['supplier'][:30]}" for x in held))
    if again:
        print(f"Suppliers to confirm again with their next invoice ({len(again)}): " + ", ".join(str(z)[:30] for z in again))
    print(f"Tasks for {ray}: {len(tasks)}")
    for t in tasks:
        print(f"  {t['id']} due {fmt(t['due'])}: {t['text']}")
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write("| ID | Date | Supplier | Type | No. | Total, EUR | Status | Payment |\n|---|---|---|---|---|---:|---|---|\n")
            for x in sorted(new, key=lambda z: z["date"]):
                p = x.get("pay")
                f.write(f"| {x['id']} | {fmt(d(x['date']))} | {x['supplier']} | {TYPES[x['type']]} | {x['number']} | {money(x['total'])} | {x['status']} | "
                        + (f"{fmt(p['date'])} · {p['how']}" if p else "—") + " |\n")
            f.write("\n| Task | Due | Text |\n|---|---|---|\n" + "".join(f"| {t['id']} | {fmt(t['due'])} | {t['text']} |\n" for t in tasks))
    if not a.apply:
        print("DRY RUN — nothing written. Add --apply to write to the base.")
        return 0
    from runlock import RunLock
    lock = RunLock(os.path.join(os.path.dirname(os.path.abspath(base)), ".floktron.lock"))
    if not lock.acquire():
        print("Another FLOKTRON run is writing the base right now — nothing written. Try again in a few minutes.")
        return 2
    try:
        code = _write(a, wb, base, new, tasks, today, ray)
        for k, v in first_seen.items():
            payees.setdefault(k, {"supplier": v["supplier"], "ibans": []})["ibans"] += [i for i in v["ibans"] if i not in payees[k]["ibans"]]
        if first_seen or wl:
            save_payees(payees_path, payees)
        if not a.test:
            now_used = {x["pay"]["key"]: x["id"] for x in new if (x.get("pay") or {}).get("key") and not x.get("own_pay")}
            if now_used:
                save_payees(used_path, {**spent, **now_used})
        return code
    finally:
        lock.release()


def _write(a, wb, base, new, tasks, today, ray):

    from openpyxl.styles import Font, PatternFill
    if "Invoices" not in wb.sheetnames:
        ws = wb.create_sheet("Invoices")
        ws.append(HEAD)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1A365D")
        ws.freeze_panes = "A2"
    ws = wb["Invoices"]
    for x in sorted(new, key=lambda z: z["date"]):
        p = x.get("pay")
        ws.append([x["id"], today.isoformat(), x["supplier"], x["reg"], TYPES[x["type"]], x["number"], x["date"], x.get("due") or "",
                   x["net"], x["vat"], x["total"], x.get("currency", "EUR"), PAY.get(x["pay_method"], x["pay_method"]), x["status"],
                   f"{fmt(p['date'])} · {p['amount']:.2f} · {p['cp'][:30]} · {p['how']}" if p else "", x["link"],
                   x.get("category", "Purchase"), x["file"], x["hash"][:12], ", ".join(x.get("task_ids", [])), "no",
                   ("TEST · fictional company; " if a.test else "") + x["comment"]])
    wt = wb["Tasks"]
    for t in tasks:
        wt.append([t["id"], today.isoformat(), ray, ("TEST: " if a.test else "") + t["text"], "invoices → accounting",
                   t["due"].isoformat(), "New", "", "", "", ""])
    tmp = base + ".tmp"
    wb.save(tmp)
    durable.replace(tmp, base)
    print(f"WRITTEN to {base}: Invoices +{len(new)}, Tasks +{len(tasks)}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON invoices → accounting")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--folder")
    ap.add_argument("--extraction")
    ap.add_argument("--statements")
    ap.add_argument("--base")
    ap.add_argument("--iban")
    ap.add_argument("--ray")
    ap.add_argument("--today")
    ap.add_argument("--report")
    ap.add_argument("--iban-ok", nargs=2, metavar=("REG_OR_NAME", "IBAN"),
                    help="0.53: a person confirmed a supplier's new account by a phone number they already had")
    ap.add_argument("--expected", metavar="ID", help="0.58: a document on hold was expected — to pay, supplier trusted")
    ap.add_argument("--not-ordered", metavar="ID", help="0.58: a document on hold was not ordered — closed")
    ap.add_argument("--trust", metavar="REG_OR_NAME", help="0.58: put a supplier on the white list")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--test", action="store_true")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
