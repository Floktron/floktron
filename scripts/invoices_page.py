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
import re
import unicodedata
import urllib.parse
from html import escape

import journal as JN  # 1.0.9: an opened document and a refusal are lines of the journal of actions

HIDE = ("On hold", "Closed · not ordered")
TX = {
    "en": dict(card="🧾 Supplier invoices", card_sub="open: {n} · invoices only, no mail", h="🧾 Supplier invoices · open {n}",
               intro="Only invoices the manager has let through. New suppliers wait for the manager first. Mail and chats never come here.",
               none="No invoices yet.", lvl1="Assistant accountant: the documents of the last {n} days.", back="← back", open_doc="📄 Open the invoice", net="net", vat="VAT", due="due", of="of",
               stmt="statement", p_h="Path of the document", p_added="Added to FLOKTRON {d}", p_file="file {f}",
               p_read="Read by your AI assistant; the amounts and the payment are checked by the script, without AI",
               p_link="Linked to {x}", p_pay="Payment found in the statement: {x}", p_nopay="No payment found in the statements you gave",
               p_res="Result: {x}", a_h="Whom to ask", a_sup="the supplier — {n}", a_final="the supplier — {n}: ask for the final invoice",
               a_find="the manager (who paid): find the payment or add the bank statement of that month", a_pay="the manager: decides when it is paid"),
    "ru": dict(card="🧾 Счета поставщиков", card_sub="открытых: {n} · только счета, без почты", h="🧾 Счета поставщиков · открытых {n}",
               intro="Здесь только счета, которые управляющий пропустил. Новые поставщики сначала ждут его решения. Почта и переписка сюда не попадают.",
               none="Счетов пока нет.", lvl1="Помощник бухгалтера: документы за последние {n} дней.", back="← назад", open_doc="📄 Открыть счёт", net="без НДС", vat="НДС", due="срок", of="от",
               stmt="выписка", p_h="Путь документа", p_added="Добавлен в FLOKTRON {d}", p_file="файл {f}",
               p_read="Прочитан вашим ИИ-помощником; суммы и платёж сверены программой, без ИИ",
               p_link="Связан с {x}", p_pay="Платёж найден в выписке: {x}", p_nopay="В загруженных выписках платёж не найден",
               p_res="Итог: {x}", a_h="К кому обратиться", a_sup="поставщик — {n}", a_final="поставщик — {n}: попросить итоговый счёт",
               a_find="управляющий (кто платил): найти платёж или добавить выписку за этот месяц", a_pay="управляющий: решает, когда платить"),
    "lv": dict(card="🧾 Piegādātāju rēķini", card_sub="atvērti: {n} · tikai rēķini, bez pasta", h="🧾 Piegādātāju rēķini · atvērti {n}",
               intro="Šeit tikai rēķini, ko vadītājs ir palaidis cauri. Jauni piegādātāji vispirms gaida vadītāja lēmumu. Pasts un sarakste šeit nenonāk.",
               none="Rēķinu vēl nav.", lvl1="Grāmatveža palīgs: pēdējo {n} dienu dokumenti.", back="← atpakaļ", open_doc="📄 Atvērt rēķinu", net="bez PVN", vat="PVN", due="termiņš", of="no",
               stmt="izraksts", p_h="Dokumenta ceļš", p_added="Pievienots FLOKTRON {d}", p_file="fails {f}",
               p_read="Nolasījis jūsu MI palīgs; summas un maksājumu pārbaudījusi programma, bez MI",
               p_link="Saistīts ar {x}", p_pay="Maksājums atrasts izrakstā: {x}", p_nopay="Iesniegtajos izrakstos maksājums nav atrasts",
               p_res="Rezultāts: {x}", a_h="Pie kā vērsties", a_sup="piegādātājs — {n}", a_final="piegādātājs — {n}: palūgt gala rēķinu",
               a_find="vadītājs (kas maksāja): atrast maksājumu vai pievienot šī mēneša izrakstu", a_pay="vadītājs: lemj, kad maksāt"),
}


def tx(cfg):
    return TX.get((cfg.get("company") or {}).get("language") or "en", TX["en"])


def can(u):
    return bool(u.get("accountant") or u.get("manager"))


ASSIST_DAYS = 60
IBAN_RX = re.compile(r"\b([A-Z]{2})\d{2}[A-Z0-9]{9,28}(\w{4})\b")


def level(u):
    """1.0.9: 1 — an assistant accountant (acc_level: 1 on the person, set by the manager): the documents of the last
    ASSIST_DAYS days, account numbers hidden down to the last 4 signs, no downloads; 2 — the chief accountant and the
    manager: everything. Checked here on every request, not by hiding a button."""
    return 1 if (u.get("accountant") and u.get("acc_level") == 1 and not u.get("manager")) else 2


def near(d, today=None):
    """Is the document inside the assistant's window (by its date; without a date — no)."""
    s = str(d.get("Date") or "")[:10]
    return len(s) == 10 and s >= ((today or datetime.date.today()) - datetime.timedelta(days=ASSIST_DAYS)).isoformat()


def mask(v):
    return IBAN_RX.sub(lambda m: m.group(1) + "…" + m.group(2), v) if isinstance(v, str) else v


def for_user(u, rs, today=None):
    """The rows this person may see: an assistant — only the near ones, with account numbers hidden."""
    if level(u) == 2:
        return rs
    return [{k: mask(v) for k, v in d.items()} for d in rs if near(d, today)]


def paths(cfg, data):
    icfg = cfg.get("invoices") or {}
    return os.path.abspath(icfg.get("folder") or os.path.join(data, "invoices", "inbox")), os.path.join(data, "floktron_base.xlsx")


def rows(base, held=False):
    """The rows the manager has let through; held=True — only the ones still held back (1.0.9: counted in the export)."""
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
            if not d.get("ID") or str(d.get("Comment") or "").upper().startswith("TEST") or str(d.get("Status") or "").startswith(HIDE) != held:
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
    n = sum(1 for d in for_user(u, rows(paths(cfg, data)[1])) if _open(d))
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


def path_of(d, t, seen=None):
    """1.0.6 «Path of the document» and «Whom to ask» for one row of the sheet "Invoices" → ([steps], whom).
    Only what the base itself holds: when the document was added, that it was read, what it is linked to, the payment in
    the statement and the result. Nothing is looked up anywhere; the file is named, its folder is not. `seen` — the IDs and
    numbers of the rows this page shows: a link to a row that is held back is left out."""
    st, pay, sup = str(d.get("Status") or ""), str(d.get("Payment in statement") or ""), str(d.get("Supplier") or "—")
    f = os.path.basename(str(d.get("File") or "").replace("\\", "/"))
    steps = [t["p_added"].format(d=_d(d.get("Added"))) + (" · " + t["p_file"].format(f=f) if f else ""), t["p_read"]]
    if d.get("Linked to") and (seen is None or str(d["Linked to"]) in seen):   # a document the manager holds back is not named
        steps.append(t["p_link"].format(x=str(d["Linked to"])))
    steps.append(t["p_pay"].format(x=pay) if pay else t["p_nopay"])
    steps.append(t["p_res"].format(x=st))
    if "no final invoice" in st:
        ask = t["a_final"].format(n=sup)
    elif st.startswith(("Not found", "Check the payment")):
        ask = t["a_find"]
    elif st.startswith("To pay"):
        ask = t["a_pay"]
    else:
        ask = t["a_sup"].format(n=sup)
    return steps, ask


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
        if level(u) == 1 and not near(d):                       # 1.0.9: the window holds for the file too, not only for the list
            JN.write(cfg, u["id"], "refused", rid)
            return 403, "forbidden", "text/plain", {}
        p = os.path.realpath(os.path.join(folder, unicodedata.normalize("NFC", str(d["File"]))))
        if not p.startswith(os.path.realpath(folder) + os.sep) or not p.lower().endswith(".pdf") or not os.path.isfile(p):
            return 404, "not found", "text/plain", {}
        log(f"invoices_page: {u['id']} opened {rid}")
        JN.write(cfg, u["id"], "doc", rid)
        with open(p, "rb") as f:
            return 200, f.read(), "application/pdf", {"Content-Disposition": 'inline; filename="invoice.pdf"'}
    if path != "/m/invoices":
        return 404, "not found", "text/plain", {}
    t = tx(cfg)
    rs = sorted(for_user(u, rows(base)), key=lambda d: (not _open(d), str(d.get("Due") or "9")))

    seen = {str(x.get(k)) for x in rs for k in ("ID", "Document no.") if x.get(k)}

    def one(d):
        dim = "" if _open(d) else ' style="opacity:.65"'
        pay = str(d.get("Payment in statement") or "")
        steps, ask = path_of(d, t, seen)
        put = (f'<details style="margin-top:6px"><summary style="cursor:pointer">{escape(t["p_h"])}</summary>'
               f'<ol style="margin:6px 0 6px 18px;padding:0">{"".join(f"<li>{escape(x)}</li>" for x in steps)}</ol>'
               f'<div>{escape(t["a_h"])}: <b>{escape(ask)}</b></div></details>')
        return (f'<div class="card"{dim}><b>{escape(str(d.get("Supplier")))}</b>'
                f'<div>{escape(str(d.get("Type")))} {escape(str(d.get("Document no.")))} · {t["of"]} {_d(d.get("Date"))}'
                + (f' · {t["due"]} {_d(d.get("Due"))}' if d.get("Due") else "") + "</div>"
                f'<div><b>{_m(d.get("Total"))} {escape(str(d.get("Currency") or "EUR"))}</b> '
                f'<span class="muted">({t["net"]} {_m(d.get("Net"))}, {t["vat"]} {_m(d.get("VAT"))})</span></div>'
                f'<div class="muted">{escape(str(d.get("Status")))}' + (f' · {t["stmt"]}: {escape(pay)}' if pay else "") + "</div>"
                + (f'<div style="margin-top:6px"><a href="/m/invoices/doc?id={urllib.parse.quote(str(d.get("ID")))}">{t["open_doc"]}</a></div>'
                   if d.get("File") else "") + put + "</div>")
    n = sum(1 for d in rs if _open(d))
    inner = (f'<div class="muted"><a href="/m">{t["back"]}</a> · {escape(u["name"])} · {datetime.datetime.now():%H:%M}</div>'
             f'<h2>{escape(t["h"].format(n=n))}</h2><div class="muted" style="margin:-2px 0 8px">{t["lvl1"].format(n=ASSIST_DAYS) if level(u) == 1 else t["intro"]}</div>'
             + ("".join(one(d) for d in rs) or f'<div class="card muted">{t["none"]}</div>'))
    return 200, shell(cfg, t["card"], inner), "text/html; charset=utf-8", {}
