# -*- coding: utf-8 -*-
"""FLOKTRON · invoices_page.py — 0.58: «🧾 Supplier invoices» for the accountant on the person page (/m/invoices).

The accountant gets the invoices — not the mailbox, not the team chat. Whether the manager also gives mail access is
the company's own business and is done outside FLOKTRON.
Who sees it: a person with `accountant: true` in channels.people (a card on their page), and the manager (by the address).
What is shown: rows of the sheet "Invoices" that the manager does not hold back — no «On hold» (new supplier, the
manager answers first), no «Closed · not ordered», no test rows. Supplier, document, dates, amounts, status, payment
found in the statement, and the document itself (looked up by the row ID — a path from the request is never used).
Read-only: nothing on this page changes the base. Every opened document is a line in the page server's log.
1.1.0: a document whose payment was not found waits for a decision of the chief accountant or the manager —
«✓ The company's», «👤 Personal», «✕ Not accepted» (and «↩ Undo»). A decision is a press (kind «invq»); the base
follows at the next run of scripts/tasks_tidy.py, as with every press."""
import datetime
import json
import os
import re
import unicodedata
import urllib.parse
from html import escape

import list_order as LO
import journal as JN  # 1.0.9: an opened document and a refusal are lines of the journal of actions

HIDE = ("On hold", "Closed · not ordered", "Closed · not accepted")   # 1.1.0: a document the manager did not accept
CHECK = ("Not found in statement", "Check the payment")
DECIDED = ("Closed · accepted by the manager", "Closed · personal — the manager's decision")
PER_HOUR = 120
TX = {
    "en": dict(
               q_h="Payment not found", b_c="✓ The company's", b_p="👤 Personal", b_n="✕ Not accepted", b_u="↩ Undo the decision",
               pend="Decision recorded: {x}. It goes into the base at the next run of the tasks.", ans=dict(c="the company's", p="personal", n="not accepted", u="undone"),
               e_right="Available to the chief accountant and the manager", e_state="This document does not wait for a decision.", e_many="Hourly limit of decisions",
               e_site="The decision was not recorded: it was not sent from the FLOKTRON page. Go back and refresh the page.", fail="Did not work", offline="No connection",
               card="🧾 Supplier invoices", card_sub="open: {n} · invoices only, no mail", h="🧾 Supplier invoices · open {n}",
               intro="Only invoices the manager has let through. New suppliers wait for the manager first. Mail and chats never come here.",
               none="No invoices yet.", lvl1="Assistant accountant: the documents of the last {n} days.", back="← back", open_doc="📄 Open the invoice", net="net", vat="VAT", due="due", of="of",
               stmt="statement", p_h="Path of the document", p_added="Added to FLOKTRON {d}", p_file="file {f}",
               p_read="Read by the AI assistant · checked",
               p_link="Linked to {x}", p_pay="Payment found in the statement: {x}", p_nopay="No payment found in the statements you gave",
               p_res="Result: {x}", a_h="Whom to ask", a_sup="the supplier — {n}", a_final="the supplier — {n}: ask for the final invoice",
               a_find="the manager (who paid): find the payment or add the bank statement of that month", a_pay="the manager: decides when it is paid"),
    "ru": dict(
               q_h="Платёж не найден", b_c="✓ Фирма", b_p="👤 Личное", b_n="✕ Не принято", b_u="↩ Вернуть решение",
               pend="Решение записано: {x}. В базу оно попадёт при следующем разборе задач.", ans=dict(c="фирма", p="личное", n="не принято", u="снято"),
               e_right="Доступно главному бухгалтеру и управляющему", e_state="Этот документ не ждёт решения.", e_many="Лимит решений в час",
               e_site="Решение не записано: оно отправлено не со страницы FLOKTRON. Вернитесь и обновите страницу.", fail="Не получилось", offline="Нет связи",
               card="🧾 Счета поставщиков", card_sub="открытых: {n} · только счета, без почты", h="🧾 Счета поставщиков · открытых {n}",
               intro="Здесь только счета, которые управляющий пропустил. Новые поставщики сначала ждут его решения. Почта и переписка сюда не попадают.",
               none="Счетов пока нет.", lvl1="Помощник бухгалтера: документы за последние {n} дней.", back="← назад", open_doc="📄 Открыть счёт", net="без НДС", vat="НДС", due="срок", of="от",
               stmt="выписка", p_h="Путь документа", p_added="Добавлен в FLOKTRON {d}", p_file="файл {f}",
               p_read="Прочитан ИИ-помощником · сверено",
               p_link="Связан с {x}", p_pay="Платёж найден в выписке: {x}", p_nopay="В загруженных выписках платёж не найден",
               p_res="Итог: {x}", a_h="К кому обратиться", a_sup="поставщик — {n}", a_final="поставщик — {n}: попросить итоговый счёт",
               a_find="управляющий (кто платил): найти платёж или добавить выписку за этот месяц", a_pay="управляющий: решает, когда платить"),
    "lv": dict(
               q_h="Maksājums nav atrasts", b_c="✓ Uzņēmuma", b_p="👤 Personīgs", b_n="✕ Nav pieņemts", b_u="↩ Atsaukt lēmumu",
               pend="Lēmums ierakstīts: {x}. Bāzē tas nonāks nākamajā uzdevumu apstrādē.", ans=dict(c="uzņēmuma", p="personīgs", n="nav pieņemts", u="atsaukts"),
               e_right="Pieejams galvenajam grāmatvedim un vadītājam", e_state="Šis dokuments negaida lēmumu.", e_many="Lēmumu limits stundā",
               e_site="Lēmums nav ierakstīts: tas nav sūtīts no FLOKTRON lapas. Atgriezieties un atsvaidziniet lapu.", fail="Neizdevās", offline="Nav savienojuma",
               card="🧾 Piegādātāju rēķini", card_sub="atvērti: {n} · tikai rēķini, bez pasta", h="🧾 Piegādātāju rēķini · atvērti {n}",
               intro="Šeit tikai rēķini, ko vadītājs ir palaidis cauri. Jauni piegādātāji vispirms gaida vadītāja lēmumu. Pasts un sarakste šeit nenonāk.",
               none="Rēķinu vēl nav.", lvl1="Grāmatveža palīgs: pēdējo {n} dienu dokumenti.", back="← atpakaļ", open_doc="📄 Atvērt rēķinu", net="bez PVN", vat="PVN", due="termiņš", of="no",
               stmt="izraksts", p_h="Dokumenta ceļš", p_added="Pievienots FLOKTRON {d}", p_file="fails {f}",
               p_read="Nolasījis MI palīgs · pārbaudīts",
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


def _pressed(cfg):
    """{invoice ID: (ans, ts)} — the last decision recorded from this page (1.1.0)."""
    import channels as C
    out = {}
    try:
        path = C.paths(cfg)["actions"]
    except Exception:  # noqa: BLE001 — the page never breaks because of the settings
        return out
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if isinstance(a, dict) and a.get("kind") == "invq":
                    out[str(a.get("key"))] = (a.get("ans"), str(a.get("ts") or ""), str(a.get("person") or ""))
    except OSError:
        pass
    return out


def decide(h, cfg, u, base, d):
    """1.1.0 POST /m/invoices/decide {id, ans}: the chief accountant or the manager decides about a document whose
    payment was not found. Written as a press (kind «invq»); tasks_tidy puts it into the base. → (code, json)."""
    import channels as C
    import team_chat as TC
    t = tx(cfg)
    sfs = str(h.headers.get("Sec-Fetch-Site") or "").lower()       # written by the browser itself; another site cannot fake it
    if sfs in ("cross-site", "same-site") or not TC._origin_ok(h):
        JN.write(cfg, u["id"], "level", "invoice decision refused: not sent from the FLOKTRON page")
        return 403, {"ok": False, "err": t["e_site"]}
    if level(u) != 2:
        JN.write(cfg, u["id"], "level", "invoice decision refused: not the chief accountant or the manager")
        return 403, {"ok": False, "err": t["e_right"]}
    rid, ans = str(d.get("id") or "")[:20], d.get("ans")
    if ans not in ("c", "p", "n", "u"):
        return 400, {"ok": False, "err": t["e_state"]}
    row = next((x for x in rows(base) if str(x.get("ID")) == rid), None)
    st = str((row or {}).get("Status") or "")
    if not row or not (st.startswith(DECIDED) if ans == "u" else st.startswith(CHECK)):
        return 400, {"ok": False, "err": t["e_state"]}
    hour = (datetime.datetime.now() - datetime.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
    if sum(1 for a, ts, who in _pressed(cfg).values() if who == u["id"] and ts >= hour) >= PER_HOUR:
        return 429, {"ok": False, "err": t["e_many"]}
    C.record(cfg, "invq", rid, ans, "web", u["id"], name=str(u.get("name") or u["id"])[:40])
    JN.write(cfg, u["id"], "level", f"invoice {rid}: {TX['en']['ans'][ans]}")
    return 200, {"ok": True, "msg": t["pend"].format(x=t["ans"][ans])}


JS = """(function(K,T){document.querySelectorAll('[data-inv]').forEach(function(b){b.addEventListener('click',function(){b.disabled=true;
fetch('/m/invoices/decide',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify({id:b.getAttribute('data-inv'),ans:b.getAttribute('data-ans')})})
.then(function(r){return r.json()}).then(function(r){if(r.ok)location.reload();else{b.disabled=false;alert(r.err||T.fail)}}).catch(function(){b.disabled=false;alert(T.offline)})})})})(%s,%s);"""


def handle(h, cfg, u, method, path, shell, data, log):
    """→ (code, body, ctype, extra)."""
    if not can(u):
        return 403, "forbidden", "text/plain", {}
    folder, base = paths(cfg, data)
    if path == "/m/invoices/decide":
        if method != "POST" or not h.headers.get("X-Floktron-Key"):
            return 403, "forbidden", "text/plain", {}
        try:
            d = json.loads(h._body(2000) or "{}")
        except ValueError:
            d = None
        code, out = decide(h, cfg, u, base, d) if isinstance(d, dict) else (400, {"ok": False})
        return code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8", {}
    if method != "GET":
        return 405, "method not allowed", "text/plain", {}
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
    rs = sorted(for_user(u, rows(base)), key=lambda d: str(d.get("Due") or "9"))     # by the term: overdue, then the nearest

    seen = {str(x.get(k)) for x in rs for k in ("ID", "Document no.") if x.get(k)}
    can_dec, pressed = level(u) == 2, _pressed(cfg)

    def dec(d):
        """1.1.0: the decision about a document whose payment was not found — the chief accountant or the manager."""
        if not can_dec:
            return ""
        st, rid = str(d.get("Status") or ""), str(d.get("ID"))
        b = lambda a, lab: f'<button type="button" class="b {dict(c="y", p="p", n="n").get(a, "w")}" data-inv="{escape(rid, True)}" data-ans="{a}" style="margin:6px 6px 0 0">{escape(lab)}</button>'  # noqa: E731
        p = pressed.get(rid)
        if st.startswith(CHECK):
            if p and p[0] in ("c", "p", "n"):
                return f'<div class="muted" style="margin-top:6px">{escape(t["pend"].format(x=t["ans"][p[0]]))}</div>'
            return f'<div style="margin-top:6px"><b>{escape(t["q_h"])}</b><div>{b("c", t["b_c"])}{b("p", t["b_p"])}{b("n", t["b_n"])}</div></div>'
        if st.startswith(DECIDED):
            if p and p[0] == "u":
                return f'<div class="muted" style="margin-top:6px">{escape(t["pend"].format(x=t["ans"]["u"]))}</div>'
            return f'<div>{b("u", t["b_u"])}</div>'
        return ""

    def one(d):
        dim = "" if _open(d) else " closed"
        pay = str(d.get("Payment in statement") or "")
        steps, ask = path_of(d, t, seen)
        put = (f'<details style="margin-top:6px"><summary style="cursor:pointer">{escape(t["p_h"])}</summary>'
               f'<ol style="margin:6px 0 6px 18px;padding:0">{"".join(f"<li>{escape(x)}</li>" for x in steps)}</ol>'
               f'<div>{escape(t["a_h"])}: <b>{escape(ask)}</b></div></details>')
        return (f'<div class="card{dim}"><b>{escape(str(d.get("Supplier")))}</b>'
                f'<div>{escape(str(d.get("Type")))} {escape(str(d.get("Document no.")))} · {t["of"]} {_d(d.get("Date"))}'
                + (f' · {t["due"]} {_d(d.get("Due"))}' if d.get("Due") else "") + "</div>"
                f'<div><b>{escape(_m(d.get("Total")))} {escape(str(d.get("Currency") or "EUR"))}</b> '
                f'<span class="muted">({t["net"]} {escape(_m(d.get("Net")))}, {t["vat"]} {escape(_m(d.get("VAT")))})</span></div>'
                f'<div class="muted">{escape(str(d.get("Status")))}' + (f' · {t["stmt"]}: {escape(pay)}' if pay else "") + "</div>"
                + (f'<div style="margin-top:6px"><a href="/m/invoices/doc?id={urllib.parse.quote(str(d.get("ID")))}">{t["open_doc"]}</a></div>'
                   if d.get("File") else "") + dec(d) + put + "</div>")

    def line(d):
        """1 — waits for a decision, 2 — to be paid, 3 — finished. The card opens from one line."""
        st, late = str(d.get("Status") or ""), _open(d) and "" < str(d.get("Due") or "")[:10] < day
        g = 3 if not _open(d) else 1 if st.startswith(CHECK) else 2
        soon = str(d.get("Due") or "")[:10] <= near_ if d.get("Due") else False
        sub = [f'{d.get("Type") or ""} {d.get("Document no.") or ""}'.strip(), (o["over"] + " · " if late else "") + f'{t["due"]} {_d(d.get("Due"))}' if d.get("Due") and g < 3 else f'{t["of"]} {_d(d.get("Date"))}'] + ([st] if g == 1 else [])
        return g, LO.row("G" if g == 3 else "R" if late or g == 1 else "Y" if soon else "", d.get("Supplier") or "", " · ".join(sub), f'{_m(d.get("Total"))} {d.get("Currency") or "EUR"}', one(d))
    o, now = LO.tx(cfg), datetime.date.today()
    day, near_ = now.isoformat(), (now + datetime.timedelta(days=LO.OLD_DAYS)).isoformat()
    opened = [line(d) for d in rs if _open(d)]
    shut = [line(d)[1] for d in sorted((d for d in rs if not _open(d)), key=lambda d: str(d.get("Date") or ""), reverse=True)]
    n = len(opened)
    inner = (f'<div class="muted"><a href="/m">{t["back"]}</a> · {escape(u["name"])} · {datetime.datetime.now():%H:%M}</div>'
             f'<h2>{escape(t["h"].format(n=n))}</h2><div class="muted" style="margin:-2px 0 8px">{t["lvl1"].format(n=ASSIST_DAYS) if level(u) == 1 else t["intro"]}</div>'
             + (LO.group(cfg, o["wait"], [x for g, x in opened if g == 1]) + LO.group(cfg, o["unpaid"], [x for g, x in opened if g == 2]) + LO.done(cfg, shut, o["paid"])
                or f'<div class="card muted">{t["none"]}</div>'))
    if not can_dec:
        return 200, shell(cfg, t["card"], inner), "text/html; charset=utf-8", {}
    import secrets
    import team_chat as TC
    nonce = secrets.token_urlsafe(12)
    js = JS % (TC._js(u.get("key") or ""), TC._js({k: t[k] for k in ("fail", "offline")}))
    csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"
    return (200, shell(cfg, t["card"], inner + f'<script nonce="{nonce}">{js}</script>'), "text/html; charset=utf-8",
            {"Content-Security-Policy": csp})
