# -*- coding: utf-8 -*-
"""FLOKTRON · books.py — 1.0: «📒 Accounting» on the person page (/m/books): one door for the accountant.

What it is: a summary in tiles of what waits for the accountant — supplier invoices (scripts/invoices_page.py) and
receipts (scripts/receipts.py) — and the month of receipts by category with a table to download.
Who sees it: a person with `accountant: true` in channels.people and the manager. Nobody else.
What it does not do: it changes nothing (every action is on the page a tile leads to), it pays nobody, it is not an
accounting program and gives no tax advice. Network: none.
The month counts only receipts that were confirmed (with the accountant or refunded), by the day of the purchase."""
import datetime
import os
import sys
import urllib.parse
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import invoices_page as IP  # noqa: E402
import page_tiles as TL  # noqa: E402
import receipts as RC  # noqa: E402
import books_pack as BP  # noqa: E402  (1.0.9: the export for the accountant)

TX = {
    "en": dict(title="📒 Accounting", back="← Today", inv="Supplier invoices", inv_s="open", rc="Receipts to refund", rc_s="total {s}",
               before="Receipts to confirm", claim="Money not arrived", month="Receipts of the month", prev="← earlier", next="later →",
               cat="For what", n="Receipts", amount="Amount", refunded="Refunded", total="Total", none="No confirmed receipts in this month.",
               csv="⬇ Download the table", rule="",
               open_all="All: {n} →", off="Receipts are switched off in the settings of the company."),
    "ru": dict(title="📒 Бухгалтерия", back="← Сегодня", inv="Счета поставщиков", inv_s="открытых", rc="Чеки к возмещению", rc_s="итого {s}",
               before="Чеки на утверждение", claim="Деньги не пришли", month="Чеки за месяц", prev="← раньше", next="позже →",
               cat="На что", n="Чеков", amount="Сумма", refunded="Возмещено", total="Итого", none="В этом месяце утверждённых чеков нет.",
               csv="⬇ Скачать таблицу", rule="",
               open_all="Все: {n} →", off="Чеки выключены в настройках фирмы."),
    "lv": dict(title="📒 Grāmatvedība", back="← Šodien", inv="Piegādātāju rēķini", inv_s="atvērti", rc="Čeki atmaksai", rc_s="kopā {s}",
               before="Čeki apstiprināšanai", claim="Nauda nav saņemta", month="Mēneša čeki", prev="← agrāk", next="vēlāk →",
               cat="Par ko", n="Čeki", amount="Summa", refunded="Atmaksāts", total="Kopā", none="Šajā mēnesī apstiprinātu čeku nav.",
               csv="⬇ Lejupielādēt tabulu", rule="",
               open_all="Visi: {n} →", off="Čeki ir izslēgti uzņēmuma iestatījumos."),
}
CSS = (".bk{display:grid;grid-template-columns:repeat(2,1fr);gap:6px;margin:8px 0 12px}"
       ".bk a{display:grid;grid-template-columns:auto 1fr;gap:0 8px;align-items:center;text-decoration:none;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:7px 10px;font-size:13.5px;line-height:1.25;font-weight:600}"
       ".bk a b{font-size:18px;grid-row:1/3}.bk a.hot b{color:#C53030}@media (prefers-color-scheme:dark){.bk a.hot b{color:#FC8181}}.bk a span{grid-column:2;font-weight:400;font-size:12px;opacity:.75}"
       ".bko a{display:grid;grid-template-columns:1fr auto;gap:0 10px;padding:9px 0;border-bottom:1px solid var(--line);text-decoration:none;color:var(--ink)}.bko a:last-child{border-bottom:0}.bko i{font-style:normal;font-size:13px;color:var(--mut);grid-column:1/3}"
       ".bkt{width:100%;border-collapse:collapse;font-size:14.5px}.bkt th,.bkt td{padding:7px 4px;border-bottom:1px solid var(--line);text-align:right}"
       ".bkt th:first-child,.bkt td:first-child{text-align:left}.bkt tfoot td{font-weight:700;border-bottom:0}"
       ".bkm{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:0 0 8px}.bkm b{font-size:16px}")


OPEN_MAX = 3        # receipts of one group shown on the page; the rest — behind one line


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def can(u):
    return IP.can(u)


def tab(cfg, u):
    """In the row of tabs: the accountant always; the manager — when receipts are on (invoices are on the dashboard)."""
    return bool(u.get("accountant") or (u.get("manager") and RC.enabled(cfg)))


def _ym(v, today=None):
    v = str(v or "")
    return v if RC.MONTH_RX.match(v) else (today or datetime.date.today()).strftime("%Y-%m")


def _shift(ym, k):
    y, m = int(ym[:4]), int(ym[5:7]) + k
    y, m = (y - 1, 12) if m < 1 else ((y + 1, 1) if m > 12 else (y, m))
    return f"{y:04d}-{m:02d}"


def summary(cfg, u, data):
    """→ {"inv": open supplier invoices, "rc": counters of receipts or None}."""
    inv = sum(1 for d in IP.for_user(u, IP.rows(IP.paths(cfg, data)[1])) if IP._open(d))
    try:
        return {"inv": inv, "rc": RC.summary(cfg, u["id"]) if RC.enabled(cfg) else None}
    except Exception as e:  # noqa: BLE001 — the invoices open also when the receipts do not
        print(f"books: receipts — {str(e)[:80]}", file=sys.stderr)
        return {"inv": inv, "rc": None, "away": True}


def page(cfg, u, data, ym="", today=None):
    t, s = tx(cfg), summary(cfg, u, data)
    today = today or datetime.date.today()
    ym = _ym(ym, today)
    chief = IP.level(u) == 2                               # 1.0.9: an assistant sees two months and downloads nothing
    first = "" if chief else _shift(today.strftime("%Y-%m"), -1)
    ym = max(ym, first)

    def tile(href, num, label, sub="", hot=False):
        cls = ' class="hot"' if hot and num else ""
        return f'<a href="{href}"{cls}><b>{num}</b>{escape(label)}' + (f"<span>{escape(sub)}</span>" if sub else "") + "</a>"
    tiles = tile("/m/invoices", s["inv"], "🧾 " + t["inv"], t["inv_s"], True)
    body = ""
    rc = s["rc"]
    try:
        m = (RC.month(cfg, u["id"], ym) or {"cats": [], "n": 0, "amount": 0, "refunded": 0}) if rc is not None else None
        op = RC.open_rows(cfg, u["id"]) if rc is not None else []   # handed in and not finished — seen here at once, not only as a line in «Today»
    except Exception as e:  # noqa: BLE001 — as in summary()
        print(f"books: receipts — {str(e)[:80]}", file=sys.stderr)
        rc, s["away"] = None, True
    if rc is not None:
        tiles += (tile("/m/receipts?g=acc", rc["ok"], "💶 " + t["rc"], t["rc_s"].format(s=RC.fmt(cfg, rc["ok_sum"])) if rc["ok"] else "", True)
                  + tile("/m/receipts?g=acc", rc["before"], "⏳ " + t["before"]) + tile("/m/receipts?g=acc", rc["claim"], "❓ " + t["claim"], hot=True))
        nxt = _shift(ym, 1)
        nav = ('<div class="bkm">' + (f'<a href="/m/books?m={_shift(ym, -1)}">{t["prev"]}</a>' if _shift(ym, -1) >= first else "<span></span>") + f'<b>{ym[5:7]}.{ym[:4]}</b>'
               + (f'<a href="/m/books?m={nxt}">{t["next"]}</a>' if nxt <= today.strftime("%Y-%m") else "<span></span>") + "</div>")
        if m["n"]:
            rows = "".join(f'<tr><td>{escape(lab)}</td><td>{n}</td><td>{RC.fmt(cfg, a)}</td><td>{RC.fmt(cfg, p)}</td></tr>' for _, lab, n, a, p in m["cats"])
            tbl = (f'<table class="bkt"><thead><tr><th>{t["cat"]}</th><th>{t["n"]}</th><th>{t["amount"]}</th><th>{t["refunded"]}</th></tr></thead><tbody>{rows}</tbody>'
                   f'<tfoot><tr><td>{t["total"]}</td><td>{m["n"]}</td><td>{RC.fmt(cfg, m["amount"])}</td><td>{RC.fmt(cfg, m["refunded"])}</td></tr></tfoot></table>'
                   + (f'<div style="margin-top:12px"><a class="b p" style="display:block;text-align:center;text-decoration:none" href="/m/books/month.csv?m={ym}">{t["csv"]}</a></div>' if chief else ""))
        else:
            tbl = f'<div class="muted">{t["none"]}</div>'
        tr, names = RC.tx(cfg), {"new": t["before"], "ok": t["rc"], "claim": t["claim"]}
        part = lambda r: ([tr["part_of"].format(a=RC.fmt(cfg, r["paid"]), b=RC.fmt(cfg, r["amount"]), c=RC.fmt(cfg, r["amount"] - r["paid"]))]  # noqa: E731
                          if r["state"] == "paid" and r["paid"] is not None and not RC.closed(r) else [])      # refunded in part: the rest is still to pay
        for g in dict.fromkeys(x[3] for x in op):          # a group per state: the title says it once, the line says for what
            rows = [x for x in op if x[3] == g]
            body += (f'<h2>{escape(names.get(g) or tr[g])} · {len(rows)}</h2><div class="card bko">'
                     + "".join(f'<a href="{href}"><b>{escape(who)}</b><b>{RC.fmt(cfg, r["amount"])}</b><i>{escape(" · ".join(RC.for_what(cfg, r) + part(r)))}</i></a>' for r, href, who, _ in rows[:OPEN_MAX])
                     + (f'<a href="/m/receipts?g=acc"><b>{t["open_all"].format(n=len(rows))}</b></a>' if len(rows) > OPEN_MAX else "") + "</div>")
        body += f'<h2>{t["month"]}</h2><div class="card">{nav}{tbl}<div class="muted" style="margin-top:10px">{t["rule"]}</div></div>'
    else:
        body = TL.away(C.lang_of(cfg), [t["rc"]]) if s.get("away") else f'<div class="card muted">{t["off"]}</div>'
    bt = BP.ui(cfg)
    more = "".join(f'<a class="card" href="{href}" style="display:block;text-decoration:none;color:inherit;margin-top:10px"><b>{escape(lab)}</b></a>'
                   for ok, href, lab in ((chief, "/m/books/export", bt["link"]), (bool(u.get("manager")), "/m/journal", bt["jr"])) if ok)
    return (f'<style>{CSS}</style><div class="muted"><a href="/m">{t["back"]}</a> · {escape(u["name"])} · {datetime.datetime.now():%H:%M}</div>'
            f'<div class="bk">{tiles}</div>{body}{more}')


def handle(h, cfg, u, method, path, shell, data):
    """→ (code, body, ctype, extra). Read-only: GET only."""
    if not can(u):
        return 404, "not found", "text/plain", {}
    if method != "GET":
        return 405, "method not allowed", "text/plain", {}
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    if path == "/m/books":
        return 200, shell(cfg, tx(cfg)["title"], page(cfg, u, data, q.get("m") or "")), "text/html; charset=utf-8", {}
    if path in ("/m/books/export", "/m/books/export.xlsx", "/m/books/pack.zip"):
        return BP.handle(h, cfg, u, method, path, shell, data)
    if path == "/m/books/month.csv" and IP.level(u) == 2 and RC.enabled(cfg) and RC.MONTH_RX.match(q.get("m") or ""):
        b = RC.month_csv(cfg, u["id"], q["m"])
        if b is not None:
            return 200, b, "text/csv; charset=utf-8", {"Content-Disposition": f'attachment; filename="receipts-{q["m"]}.csv"'}
    return 404, "not found", "text/plain", {}
