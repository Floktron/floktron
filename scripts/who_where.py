# -*- coding: utf-8 -*-
"""FLOKTRON · who_where.py — «📅 Who is where» (/m/leave/who): one calendar of the company for those who lead people.

The manager sees everyone; a head and a lead — only their own people (the reports_to chain). A day shows how many are away;
a tap on it — who, until when and who stands in, by crews. A request is seen before it is decided, so that the lead can say
who stands in; the manager decides (scripts/leave.py).
A sick leave and an unpaid or personal day are «away» for a lead: health and private reasons stay with the manager and the
accountant. Reads data/absences.jsonl; the steps go to /m/leave/api. Network: none."""
import calendar
import datetime
import os
import sys
import urllib.parse
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import absences as AB  # noqa: E402
import calendar_days as CD  # noqa: E402
import channels as C  # noqa: E402
import country_rules as CR  # noqa: E402
import leave as LV  # noqa: E402
import team as TM  # noqa: E402
import team_chat as TC  # noqa: E402

PATH = "/m/leave/who"
TX = {
    "en": dict(title="📅 Who is where", now="today", here="Here", off="On leave", trip="On a trip", away="Away", of="{n} of {m}", asks="Ask for days", wait="waits for the manager", none="No requests now.", cover="Who stands in", nobody="not chosen", save="Save", stand="stands in: {x}", busy="{x} is away too: {d}.", till="until {d}", ask="asks for days",
               day_off="A day off", all_in="Everyone is here.", crew="Crew", no_crew="No crew", free="Here: {x}", trip_t="Send on a business trip", person="Person", a="First day", b="Last day", dot="number — how many are away, ? — a request without an answer", dec="Decide", e_cover="Choose another person."),
    "ru": dict(title="📅 Кто где", now="сегодня", here="На месте", off="В отпуске", trip="В командировке", away="Отсутствуют", of="{n} из {m}", asks="Просят дни", wait="ждёт управляющего", none="Заявок сейчас нет.", cover="Кто заменит", nobody="не выбран", save="Сохранить", stand="заменит: {x}", busy="{x} тоже отсутствует: {d}.", till="до {d}", ask="просит дни",
               day_off="Выходной", all_in="Все на месте.", crew="Бригада", no_crew="Без бригады", free="На месте: {x}", trip_t="Отправить в командировку", person="Человек", a="Первый день", b="Последний день", dot="число — сколько людей отсутствует, ? — заявка без ответа", dec="Решить", e_cover="Выберите другого человека."),
    "lv": dict(title="📅 Kas kur ir", now="šodien", here="Uz vietas", off="Atvaļinājumā", trip="Komandējumā", away="Prombūtnē", of="{n} no {m}", asks="Lūdz dienas", wait="gaida vadītāju", none="Pieteikumu pašlaik nav.", cover="Kas aizvietos", nobody="nav izvēlēts", save="Saglabāt", stand="aizvietos: {x}", busy="{x} arī ir prom: {d}.", till="līdz {d}", ask="lūdz dienas",
               day_off="Brīvdiena", all_in="Visi ir uz vietas.", crew="Brigāde", no_crew="Bez brigādes", free="Uz vietas: {x}", trip_t="Nosūtīt komandējumā", person="Cilvēks", a="Pirmā diena", b="Pēdējā diena", dot="skaitlis — cik cilvēku ir prom, ? — pieteikums bez atbildes", dec="Izlemt", e_cover="Izvēlieties citu cilvēku."),
}


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def scope(cfg, u):
    """Whom this person sees: the manager — everyone, a head or a lead — their own people, anybody else — nobody."""
    P = C.people(cfg)
    if not AB.enabled(cfg) or u["id"] not in P:
        return set()
    ok = {k for k, x in P.items() if LV.can_ask(cfg, x)}
    if u.get("manager"):
        return ok
    raw = C.ccfg(cfg).get("people") or {}
    return ok & TM.below(raw, u["id"]) if str((raw.get(u["id"]) or {}).get("role") or "") in ("head", "lead") else set()


def leads_of(cfg, pid):
    """The heads and leads above a person — who should know that the person will not be there."""
    return [k for k, x in C.people(cfg).items() if k != pid and not x.get("manager") and pid in scope(cfg, x)]


def seen_kind(u, kind):
    return kind if u.get("manager") or kind in ("leave", "trip") else "away"


def cover_name(cfg, ask):
    return str((C.people(cfg).get(ask.get("cover") or "") or {}).get("name") or "")


def cover_away(cfg, ask, recs, today):
    """The days on which the one who stands in is away too."""
    return [d for d in ask["days"] if any(r["pid"] == ask.get("cover") and r["a"] <= d <= (r["b"] or max(today, r["a"])) for r in recs.values())]


def cover_line(cfg, ask, recs, today):
    """→ html: who stands in, with a warning when that person is away as well. Empty — nobody is chosen."""
    t, n = tx(cfg), cover_name(cfg, ask)
    if not n:
        return ""
    bad = cover_away(cfg, ask, recs, today)
    return f'<div>{escape(t["stand"].format(x=n))}</div>' + (f'<div>⚠️ {escape(t["busy"].format(x=n, d=LV.said(bad, CR.of(cfg))))}</div>' if bad else "")


CSS = (".wwt{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:10px 0}.wwt div{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;font-size:14px}.wwt b{display:block;font-size:24px;line-height:1.2}"
       ".wwm{display:flex;justify-content:space-between;align-items:center}.wwm a{display:flex;align-items:center;justify-content:center;width:56px;height:48px;border:1px solid var(--line);border-radius:12px;color:var(--ink);text-decoration:none;font-size:20px;font-weight:600}"
       ".wwc{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px;margin:8px 0;text-align:center}.wwc em{font-style:normal;font-size:13px;color:var(--mut)}.wwc a{display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:52px;border:1px solid var(--line);border-radius:10px;color:var(--ink);text-decoration:none;line-height:1.2}"
       ".wwc a.o{color:var(--mut);background:var(--bg,transparent)}.wwc a.n{border-color:#e0761a}.wwc a.s{border:2px solid var(--acc);font-weight:700}.wwc small{font-size:13px;font-weight:700;color:#c05a0a;min-height:16px}@media (prefers-color-scheme:dark){.wwc small{color:#f6ad55}}")


def page(cfg, u, day="", today=None):
    t, lt, today = tx(cfg), LV.tx(cfg), today or datetime.date.today()
    log, rules, P, mgr = AB.ops(cfg), CR.of(cfg), C.people(cfg), bool(u.get("manager"))
    recs, _, bad = AB.load(cfg, log)
    S, who = LV.state(cfg, log), scope(cfg, u)
    d = AB._day(day) or today
    if abs((d - today).days) > AB.AHEAD:
        d = today
    recs = {k: r for k, r in recs.items() if r["pid"] in who}
    asks = sorted((x for x in S["asks"].values() if x["pid"] in who and x["st"] == "wait"), key=lambda x: x["days"][0])
    cov = {(x["pid"], y): cover_name(cfg, x) for x in S["asks"].values() if x.get("cover") and x["st"] == "done" for y in x["ok"]}
    at = lambda y: {r["pid"]: r for r in recs.values() if r["a"] <= y <= (r["b"] or max(today, r["a"]))}  # noqa: E731
    name = lambda k: str(P[k]["name"])  # noqa: E731
    H = [f'<div class="muted"><a href="/m">←</a> {escape(u["name"])}</div><h2>{t["title"]} · {escape(t["now"])}</h2>']
    if bad:
        H.append(f'<div class="card">⚠️ {escape(AB.tx(cfg)["lost"])}</div>')
    now = [seen_kind(u, r["kind"]) for r in at(today).values()]
    n_off, n_trip = now.count("leave"), now.count("trip")
    H.append('<div class="wwt">' + "".join(f"<div><b>{n}</b>{escape(x)}</div>" for n, x in ((t["of"].format(n=len(who) - len(now), m=len(who)), t["here"]), (n_off, t["off"]), (n_trip, t["trip"]), (len(now) - n_off - n_trip, t["away"]))) + "</div>")
    # requests: who stands in
    rows = []
    for x in asks:
        opts = f'<option value="">{escape(t["nobody"])}</option>' + "".join(f'<option value="{escape(k, True)}"{" selected" if x.get("cover") == k else ""}>{escape(name(k))}</option>' for k in sorted((who | {u["id"]}) - {x["pid"]}, key=lambda k: name(k).casefold()))
        rows.append(f'<div class="lvr" data-box="{escape(x["id"], True)}"><b>{escape(name(x["pid"]))}</b> {escape(t["ask"])}<div><b>{LV.said(x["days"], rules)}</b> · {escape(t["wait"])}</div>{cover_line(cfg, x, recs, today)}'
                    f'<label>{escape(t["cover"])}<select name="who">{opts}</select></label><div class="er"></div><div class="two">{LV._btn("cover", t["save"])}' + (f'<a class="b y fu" style="text-align:center;text-decoration:none;box-sizing:border-box" href="/m/leave/team">{escape(t["dec"])}</a>' if mgr else "") + "</div></div>")
    if rows:
        H.append(f'<h2>{t["asks"]} · {len(rows)}</h2><div class="card">{"".join(rows)}</div>')
    # the month
    a = d.replace(day=1)
    n = calendar.monthrange(a.year, a.month)[1]
    prv, nxt = (a - datetime.timedelta(days=1)).replace(day=1), a + datetime.timedelta(days=n)
    cells = "".join(f"<em>{x}</em>" for x in lt["wd"]) + "<span></span>" * a.weekday()
    for i in range(n):
        y = a + datetime.timedelta(days=i)
        k, q = len(at(y)), any(y in x["days"] for x in asks)
        cells += f'<a href="{PATH}?d={y}#day" class="{"s " if y == d else ""}{"n " if k or q else ""}{"" if CD.is_working(y, cfg) else "o"}"><span>{i + 1}</span><small>{"−" + str(k) if k else ""}{"?" if q else ""}</small></a>'
    H.append(f'<div class="card" style="margin-top:10px"><div class="wwm"><a href="{PATH}?d={prv}" aria-label="←">‹</a><b>{lt["mon"][a.month - 1]} {a.year}</b><a href="{PATH}?d={nxt}" aria-label="→">›</a></div><div class="wwc">{cells}</div><div class="muted">{escape(t["dot"])}</div></div>')
    # the chosen day, by crews
    A, groups = at(d), {}
    for k in who:
        x = TC.teams_of(LV.raw(cfg, k))
        groups.setdefault(str(x[0]).strip() if x else "", []).append(k)
    body = ""
    for g in sorted(groups, key=lambda g: (not g, g.casefold())):
        ks = sorted(groups[g], key=lambda k: name(k).casefold())
        out = [k for k in ks if k in A]
        body += f'<div class="lvr"><div class="lvm"><b>{escape(g or t["no_crew"])}</b><span>{escape(t["of"].format(n=len(ks) - len(out), m=len(ks)))}</span></div>'
        for k in out:
            r, c = A[k], cov.get((k, d))
            kind = seen_kind(u, r["kind"])
            nm = f'<a href="/m/books/person?pid={urllib.parse.quote(k)}" style="color:inherit">{escape(name(k))}</a>' if AB.can(cfg, u) else escape(name(k))
            body += f'<div>{nm} · {escape(AB.tx(cfg)["k"].get(kind) or t["away"].lower())}{" " + escape(t["till"].format(d=LV.dmy(r["b"]))) if r["b"] and (mgr or kind != "away") else ""}' + (f'<div class="muted">{escape(t["stand"].format(x=c))}</div>' if c else "") + "</div>"
        for x in asks:
            if x["pid"] in ks and d in x["days"] and x["pid"] not in A:
                body += f'<div class="muted">{escape(name(x["pid"]))} · {escape(t["ask"])}</div>'
        ok = [name(k) for k in ks if k not in A]
        body += (f'<div class="muted">{escape(t["free"].format(x=", ".join(ok)))}</div>' if ok and out else "") + "</div>"
    full = "" if A else f'<div>{escape(t["all_in"])}</div>'
    H.append(f'<h2 id="day">{lt["wd"][d.weekday()]} {LV.dmy(d)}{"" if CD.is_working(d, cfg) else " · " + t["day_off"]}</h2><div class="card">{full}{body}</div>')
    if mgr:
        opts = "".join(f'<option value="{escape(k, True)}">{escape(name(k))}</option>' for k in sorted(who, key=lambda k: name(k).casefold()))
        H.append(f'<div class="card"><details data-box="trip"><summary>{escape(t["trip_t"])}</summary><label>{t["person"]}<select name="pid">{opts}</select></label><div class="two"><label>{t["a"]}<input type="date" name="a" value="{d}"></label><label>{t["b"]}<input type="date" name="b" value="{d}"></label></div><div class="er"></div><div style="margin-top:10px">{LV._btn("trip", t["save"])}</div></details></div>')
    return f"<style>{CSS}</style>" + "".join(H)
