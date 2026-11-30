# -*- coding: utf-8 -*-
"""FLOKTRON · invoices_page.py — 0.58: «🧾 Supplier invoices» for the accountant on the person page (/m/invoices).

The accountant gets the invoices — not the mailbox, not the team chat. Whether the manager also gives mail access is
the company's own business and is done outside FLOKTRON.
Who sees it: a person with `accountant: true` in channels.people (a card on their page), and the manager (by the address).
What is shown: rows of the sheet "Invoices" that the manager does not hold back — no «On hold» (new supplier, the
manager answers first), no «Closed · not ordered», no test rows. Supplier, document, dates, amounts, status, payment
found in the statement, and the document itself (looked up by the row ID — a path from the request is never used).
Read-only: nothing on this page changes the base. Every opened document is a line in the page server's log."""
import datetime
import os
import unicodedata
import urllib.parse
from html import escape

HIDE = ("On hold", "Closed · not ordered")
TX = {
    "en": dict(card="🧾 Supplier invoices", card_sub="open: {n} · invoices only, no mail", h="🧾 Supplier invoices · open {n}",
               intro="Only invoices the manager has let through. New suppliers wait for the manager first. Mail and chats never come here.",
               none="No invoices yet.", back="← back", open_doc="📄 Open the invoice", net="net", vat="VAT", due="due", of="of",
               stmt="statement"),
    "ru": dict(card="🧾 Счета поставщиков", card_sub="открытых: {n} · только счета, без почты", h="🧾 Счета поставщиков · открытых {n}",
               intro="Здесь только счета, которые управляющий пропустил. Новые поставщики сначала ждут его решения. Почта и переписка сюда не попадают.",
               none="Счетов пока нет.", back="← назад", open_doc="📄 Открыть счёт", net="без НДС", vat="НДС", due="срок", of="от",
               stmt="выписка"),
    "lv": dict(card="🧾 Piegādātāju rēķini", card_sub="atvērti: {n} · tikai rēķini, bez pasta", h="🧾 Piegādātāju rēķini · atvērti {n}",
               intro="Šeit tikai rēķini, ko vadītājs ir palaidis cauri. Jauni piegādātāji vispirms gaida vadītāja lēmumu. Pasts un sarakste šeit nenonāk.",
               none="Rēķinu vēl nav.", back="← atpakaļ", open_doc="📄 Atvērt rēķinu", net="bez PVN", vat="PVN", due="termiņš", of="no",
               stmt="izraksts"),
}


def tx(cfg):
    return TX.get((cfg.get("company") or {}).get("language") or "en", TX["en"])


def can(u):
    return bool(u.get("accountant") or u.get("manager"))


def paths(cfg, data):
    icfg = cfg.get("invoices") or {}
    return os.path.abspath(icfg.get("folder") or os.path.join(data, "invoices", "inbox")), os.path.join(data, "floktron_base.xlsx")


def rows(base):
    try:
        import openpyxl
        import safe_xlsx  # noqa: F401 — this page only reads, but every script that opens the base loads the guard
        wb = openpyxl.load_workbook(base, read_only=True, data_only=True)
        if "Invoices" not in wb.sheetnames:
            return []
        it = wb["Invoices"].iter_rows(values_only=True)
        h = [str(x or "") for x in next(it)]
        out = []
        for r in it:
            d = {k: (v if v is not None else "") for k, v in zip(h, r)}
            if not d.get("ID") or str(d.get("Status") or "").startswith(HIDE) or str(d.get("Comment") or "").upper().startswith("TEST"):
                continue
            out.append(d)
        return out
    except Exception:  # noqa: BLE001 — the page never breaks because of the base
        return []


def _open(d):
    return not str(d.get("Status") or "").startswith(("Paid", "Closed"))


def card(cfg, u, data):
    if not u.get("accountant"):          # the manager has the dashboard; the card is the accountant's door
        return ""
    t = tx(cfg)
    n = sum(1 for d in rows(paths(cfg, data)[1]) if _open(d))
    return (f'<a class="card" href="/m/invoices" style="display:block;text-decoration:none;color:inherit">'
            f'<b>{t["card"]}</b><div class="muted">{escape(t["card_sub"].format(n=n))}</div></a>')


def _d(v):
    s = str(v or "")[:10]
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}" if len(s) == 10 and s[4] == "-" else s


def _m(v):
    try:
        return f"{float(v):.2f}"
    except (TypeError, ValueError):
        return str(v)


def handle(h, cfg, u, method, path, shell, data, log):
    """→ (code, body, ctype, extra)."""
    if not can(u):
        return 403, "forbidden", "text/plain", {}
    if method != "GET":
        return 405, "method not allowed", "text/plain", {}
    folder, base = paths(cfg, data)
    if path == "/m/invoices/doc":
        rid = (urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("id") or [""])[0]
        d = next((x for x in rows(base) if str(x.get("ID")) == rid), None)
        if not d or not d.get("File"):
            return 404, "not found", "text/plain", {}
        p = os.path.realpath(os.path.join(folder, unicodedata.normalize("NFC", str(d["File"]))))
        if not p.startswith(os.path.realpath(folder) + os.sep) or not p.lower().endswith(".pdf") or not os.path.isfile(p):
            return 404, "not found", "text/plain", {}
        log(f"invoices_page: {u['id']} opened {rid}")
        with open(p, "rb") as f:
            return 200, f.read(), "application/pdf", {"Content-Disposition": 'inline; filename="invoice.pdf"'}
    if path != "/m/invoices":
        return 404, "not found", "text/plain", {}
    t = tx(cfg)
    rs = sorted(rows(base), key=lambda d: (not _open(d), str(d.get("Due") or "9")))

    def one(d):
        dim = "" if _open(d) else ' style="opacity:.65"'
        pay = str(d.get("Payment in statement") or "")
        return (f'<div class="card"{dim}><b>{escape(str(d.get("Supplier")))}</b>'
                f'<div>{escape(str(d.get("Type")))} {escape(str(d.get("Document no.")))} · {t["of"]} {_d(d.get("Date"))}'
                + (f' · {t["due"]} {_d(d.get("Due"))}' if d.get("Due") else "") + "</div>"
                f'<div><b>{_m(d.get("Total"))} {escape(str(d.get("Currency") or "EUR"))}</b> '
                f'<span class="muted">({t["net"]} {_m(d.get("Net"))}, {t["vat"]} {_m(d.get("VAT"))})</span></div>'
                f'<div class="muted">{escape(str(d.get("Status")))}' + (f' · {t["stmt"]}: {escape(pay)}' if pay else "") + "</div>"
                + (f'<div style="margin-top:6px"><a href="/m/invoices/doc?id={urllib.parse.quote(str(d.get("ID")))}">{t["open_doc"]}</a></div>'
                   if d.get("File") else "") + "</div>")
    n = sum(1 for d in rs if _open(d))
    inner = (f'<div class="muted"><a href="/m">{t["back"]}</a> · {escape(u["name"])} · {datetime.datetime.now():%H:%M}</div>'
             f'<h2>{escape(t["h"].format(n=n))}</h2><div class="muted" style="margin:-2px 0 8px">{t["intro"]}</div>'
             + ("".join(one(d) for d in rs) or f'<div class="card muted">{t["none"]}</div>'))
    return 200, shell(cfg, t["card"], inner), "text/html; charset=utf-8", {}
