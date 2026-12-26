# -*- coding: utf-8 -*-
"""FLOKTRON · person_card.py — the month of one person for the accountant (/m/books/person?pid=…&m=YYYY-MM).

On top who it is: name, role, first working day, «Write» and «Call». Then what is missing and tiles: hours, receipts, leave, sick leave. A tap on a tile opens its lines. «Download
documents» gives a file with the hours, the days and the receipts of the month — no phone, address, photo or messages.
The sums are the amounts of the receipts; no pay, rates or taxes. Who: the chief accountant and the manager
(absences.can). The steps on the page go to /m/books/people/api (scripts/absences.py). Network: none."""
import datetime
import os
import re
import sys
import urllib.parse
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import about_me as ME  # noqa: E402
import absences as AB  # noqa: E402
import at_rest  # noqa: E402
import channels as C  # noqa: E402
import country_rules as CR  # noqa: E402
import leave as LV  # noqa: E402
import receipts as RC  # noqa: E402
import team as TM  # noqa: E402
import team_chat as TC  # noqa: E402

TX = {
    "en": dict(miss="Missing: {n}", full="Everything is here", hours="Hours", rc="Receipts to refund", leave="Leave left", sick="Sick leave", job="Works from", dl="Download documents", dl_h="In the file: hours, leave and sick days, receipts of the month. No phone, address, photo or messages.",
               m_start="The first working day is not entered.", m_bal="The balance of leave is not entered.", m_week="Week from {d}: {s}.", m_end="Days without an end mark: {n}.", m_rc="Receipt {d}, {a}: {s}.", m_sick="The sick leave from {d} is not closed.{e}", m_ask="A request for leave waits for the manager.",
               ok="all approved", notok="not all approved", nohrs="Work time is not kept for this person.", none="Nothing in this month.", week="Week from {d}", total="Total", dw="days worked: {n}",
               got="refunded {d}", more="{n} more not finished", norc="no open receipts", off="Receipts are switched off.", given="Balance entered", auto="Counted from the first working day", earned="earned since", used="Used", ahead="Approved ahead", left="Left",
               law="By law the first leave may be asked for from {d}, and the whole of it.", part="{n} days in a row until {d}", till="until", adv="Taken in advance", part_y="picked", part_n="not picked yet", m_part="{n} days of leave in a row are not picked yet, until {d}.", m_odd="No {n} days of leave in a row are seen this working year, and too few days are left for them. If they were already taken, say so with the balance.", part_q="{n} days in a row this working year", part_0="not yet", part_1="already taken", move="The rest may be moved to the next year only with the written consent of the person, and for one year.", from_="First working day", trial="Probation until", trial_h="Probation is ordinary work: hours and leave count from the first day.", trial_on="on probation until {d}", trial_off="probation is over", eds=" The dates are in EDS.", notset="not entered", save="Save", add_l="Write down leave agreed without a request", add_s="Write down a sick leave", write="Write", call="Call", nophone="No phone number: it is written in «👥 Team».", edit="Change the first working day", setw="Enter the first working day", setb="Enter the balance"),
    "ru": dict(miss="Не хватает: {n}", full="Всё есть", hours="Часы", rc="Чеки к выплате", leave="Осталось отпуска", sick="Больничный", job="Работает с", dl="Скачать документы", dl_h="В файле: часы, отпуск и больничные, чеки за месяц. Телефона, адреса, фото и переписки нет.",
               m_start="Не внесён первый рабочий день.", m_bal="Не внесён остаток отпуска.", m_week="Неделя с {d}: {s}.", m_end="Дней без отметки ухода: {n}.", m_rc="Чек {d}, {a}: {s}.", m_sick="Больничный с {d} не закрыт.{e}", m_ask="Заявка на отпуск ждёт управляющего.",
               ok="все подтверждены", notok="подтверждены не все", nohrs="Учёт времени для этого человека не ведётся.", none="В этом месяце пусто.", week="Неделя с {d}", total="Всего", dw="отработано дней: {n}",
               got="возмещён {d}", more="ещё {n} не закончены", norc="открытых чеков нет", off="Чеки выключены.", given="Внесён остаток", auto="Считаем с первого рабочего дня", earned="накоплено с тех пор", used="Использовано", ahead="Одобрено вперёд", left="Осталось",
               law="По закону первый отпуск можно просить с {d}, и сразу весь.", part="{n} дней подряд до {d}", till="до", adv="Взято вперёд", part_y="выбраны", part_n="ещё не выбраны", m_part="{n} дней отпуска подряд ещё не выбраны, срок до {d}.", m_odd="В этом рабочем году не видно {n} дней отпуска подряд, и дней на них уже не хватает. Если они были, отметьте это вместе с остатком.", part_q="{n} дней подряд в этом рабочем году", part_0="ещё не было", part_1="уже были", move="Остальное можно перенести на следующий год только с письменного согласия человека и только на один год.", from_="Первый рабочий день", trial="Испытательный срок до", trial_h="Испытательный срок — обычная работа: часы и отпуск считаются с первого дня.", trial_on="испытательный срок до {d}", trial_off="испытательный срок пройден", eds=" Даты есть в EDS.", notset="не внесено", save="Сохранить", add_l="Внести отпуск, согласованный без заявки", add_s="Внести больничный", write="Написать", call="Позвонить", nophone="Телефона нет: его вписывают в «👥 Команда».", edit="Изменить первый рабочий день", setw="Внести первый рабочий день", setb="Внести остаток"),
    "lv": dict(miss="Trūkst: {n}", full="Viss ir", hours="Stundas", rc="Čeki atmaksai", leave="Atlicis atvaļinājums", sick="Darbnespēja", job="Strādā no", dl="Lejupielādēt dokumentus", dl_h="Failā: stundas, atvaļinājums un darbnespēja, mēneša čeki. Tālruņa, adreses, foto un sarakstes nav.",
               m_start="Nav ievadīta pirmā darba diena.", m_bal="Nav ievadīts atvaļinājuma atlikums.", m_week="Nedēļa no {d}: {s}.", m_end="Dienas bez beigu atzīmes: {n}.", m_rc="Čeks {d}, {a}: {s}.", m_sick="Darbnespēja no {d} nav noslēgta.{e}", m_ask="Atvaļinājuma pieteikums gaida vadītāju.",
               ok="visas apstiprinātas", notok="nav apstiprinātas visas", nohrs="Šim cilvēkam darba laiku neuzskaita.", none="Šajā mēnesī nekā nav.", week="Nedēļa no {d}", total="Kopā", dw="nostrādātas dienas: {n}",
               got="atmaksāts {d}", more="vēl {n} nav pabeigti", norc="atvērtu čeku nav", off="Čeki ir izslēgti.", given="Ievadīts atlikums", auto="Skaitām no pirmās darba dienas", earned="uzkrāts kopš tā laika", used="Izmantots", ahead="Apstiprināts uz priekšu", left="Atlicis",
               law="Pēc likuma pirmo atvaļinājumu var lūgt no {d}, uzreiz pilnā apmērā.", part="{n} dienas pēc kārtas līdz {d}", till="līdz", adv="Ņemts uz priekšu", part_y="izvēlētas", part_n="vēl nav izvēlētas", m_part="{n} atvaļinājuma dienas pēc kārtas vēl nav izvēlētas, termiņš līdz {d}.", m_odd="Šajā darba gadā nav redzamas {n} atvaļinājuma dienas pēc kārtas, un dienu tam vairs nepietiek. Ja tās bija, atzīmējiet to kopā ar atlikumu.", part_q="{n} dienas pēc kārtas šajā darba gadā", part_0="vēl nav bijušas", part_1="jau bija", move="Pārējo var pārcelt uz nākamo gadu tikai ar cilvēka rakstveida piekrišanu un tikai uz vienu gadu.", from_="Pirmā darba diena", trial="Pārbaudes laiks līdz", trial_h="Pārbaudes laiks ir parasts darbs: stundas un atvaļinājumu skaita no pirmās dienas.", trial_on="pārbaudes laiks līdz {d}", trial_off="pārbaudes laiks pabeigts", eds=" Datumi ir EDS.", notset="nav ievadīts", save="Saglabāt", add_l="Ierakstīt atvaļinājumu bez pieteikuma", add_s="Ierakstīt darbnespēju", write="Rakstīt", call="Zvanīt", nophone="Tālruņa nav: to ieraksta sadaļā «👥 Komanda».", edit="Mainīt pirmo darba dienu", setw="Ievadīt pirmo darba dienu", setb="Ievadīt atlikumu"),
}
W = {"s": ("Receipts", "Čeki", "Чеки"), "h": (("Day", "Place", "Amount", "State", "Refunded", "Refunded on"), ("Diena", "Vieta", "Summa", "Statuss", "Atmaksāts", "Atmaksas diena"), ("День", "Место", "Сумма", "Состояние", "Возмещено", "Дата возмещения"))}
OPEN = ("new", "q", "x", "xa", "ok")


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def _phone(cfg, pid):
    """The number the person gave in «About me», else the one the manager wrote in «Team». Only digits and +."""
    return re.sub(r"[^0-9+]", "", ME.get(cfg, pid)["phone"] or str((TM.load(cfg).get(pid) or {}).get("phone") or ""))


def _when(ts):
    return datetime.date.fromtimestamp(ts) if ts else None


def receipts_of(cfg, u, pid, a, b):
    """The receipts of one person that belong to the month: bought in it, refunded in it, or still open from before.
    None — receipts are off or this viewer may not see everyone's."""
    if not RC.enabled(cfg) or not RC.sees_all(cfg, u["id"]) or RC.assistant(cfg, u["id"]):
        return None
    rows = RC._q(cfg, "SELECT * FROM rc WHERE who=? AND state<>'draft' AND day<=? ORDER BY day, id", (pid, b.isoformat()))
    return [r for r in rows if r["day"] >= a.isoformat() or r["state"] in OPEN or (r["paid_ts"] and a <= _when(r["paid_ts"]) <= b)]


def receipt_sheet(cfg, u, pid, a, b, L):
    rows, i, st = receipts_of(cfg, u, pid, a, b), AB.LANGS.index(L), (RC.TEXT.get(L) or RC.TEXT["en"])["st"]
    if rows is None:
        return []
    out = [list(W["h"][i])] + [[AB._dmy(AB._day(r["day"])), r["place"] or "", float(r["amount"] or 0), st.get(r["state"], r["state"]), float(r["paid"] or 0) if r["state"] == "paid" else "",
                                AB._dmy(_when(r["paid_ts"])) if r["state"] == "paid" and r["paid_ts"] else ""] for r in rows]
    return [(W["s"][i], out, (13, 30, 12, 26, 12, 16))]


CSS = (".pct{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:10px 0}.pct button{font:inherit;text-align:left;border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--ink);padding:12px;cursor:pointer;display:flex;flex-direction:column}"
       ".pct button:last-child:nth-child(odd){grid-column:1/-1}.pct b{font-size:24px;line-height:1.2}.pct span{font-size:14px}.pct small{font-size:13px;color:var(--mut)}.pct button[aria-expanded=true]{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc)}"
       ".pcr{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-top:1px solid var(--line)}.pcr>b{flex:none;white-space:nowrap}.pcr small{display:block;color:var(--mut);font-size:13px}.abm a{display:flex;align-items:center;justify-content:center;min-height:48px;min-width:104px;box-sizing:border-box;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink);font-weight:600;text-decoration:none}.pcm{border-left:4px solid #e0b422}.pcm.ok{border-left-color:var(--ok)}.pcm ul{margin:6px 0 0;padding-left:20px}"
       ".pch{margin:10px 0}.pcn{display:flex;gap:12px;align-items:center}.pch h2{text-transform:none;font-size:22px;letter-spacing:0;color:var(--ink);margin:0}.pch .av{width:56px;height:56px;flex:none;border-radius:50%;object-fit:cover;background:#1A365D;color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:20px;font-weight:600}"
       ".pcb{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:12px 0 4px}.pcb[data-n=\"1\"]{grid-template-columns:1fr}.pcb .b{display:block;width:100%;box-sizing:border-box;text-align:center;text-decoration:none;min-width:0}.pcl{display:block;color:inherit;text-decoration:none}.pcl .pcr>b:after{content:' ›'}.pcl .pcr{flex-wrap:nowrap}.pcd details{margin-top:8px}")
JS = """document.querySelectorAll('.pct button').forEach(function(b){b.addEventListener('click',function(){var o=b.getAttribute('aria-expanded')==='true';
document.querySelectorAll('.pct button').forEach(function(x){x.setAttribute('aria-expanded','false')});document.querySelectorAll('.pcd').forEach(function(x){x.hidden=true});
if(!o){b.setAttribute('aria-expanded','true');document.getElementById(b.getAttribute('aria-controls')).hidden=false}})});
document.querySelectorAll('[data-dm]').forEach(function(b){b.addEventListener('click',function(){var e=document.getElementById('pce');b.disabled=true;e.textContent='';fetch('/m/chat/open',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':%s},body:JSON.stringify({to:b.getAttribute('data-dm')})})
.then(function(r){return r.json()}).then(function(r){if(!r.id)throw 0;location.href='/m/chat/c?id='+encodeURIComponent(r.id)}).catch(function(){b.disabled=false;e.textContent=%s})})});"""


def page(cfg, u, pid, ym="", today=None):
    import worktime as WT
    t, at, L, today = tx(cfg), AB.tx(cfg), C.lang_of(cfg), today or datetime.date.today()
    a = AB._ym(ym, today)
    nxt = (a + datetime.timedelta(days=32)).replace(day=1)
    prv, b = (a - datetime.timedelta(days=1)).replace(day=1), nxt - datetime.timedelta(days=1)
    log, rules = AB.ops(cfg), CR.of(cfg)
    recs, bal, bad = AB.load(cfg, log)
    st, S = AB.starts(cfg, log), LV.state(cfg, log)
    mine = sorted((r for r in recs.values() if r["pid"] == pid), key=lambda r: r["a"])
    P = C.people(cfg)
    name = str((P.get(pid) or (mine[-1] if mine else {"name": pid}))["name"])
    row = lambda x, small, v="": f'<div class="pcr"><span>{escape(str(x))}' + (f"<small>{escape(str(small))}</small>" if small else "") + f"</span><b>{escape(str(v))}</b></div>"  # noqa: E731
    days = lambda n: at["days"].format(n=AB.num(float(n), L))  # noqa: E731
    form = lambda op, inner, label, title: (f'<details data-box="{op}"><summary>{escape(title)}</summary><input type="hidden" name="pid" value="{escape(pid, True)}">{inner}<div class="er"></div><button type="button" class="b y" data-op="{op}" style="width:100%;margin-top:10px">{escape(label)}</button></details>')  # noqa: E731
    miss, tiles, det = [], [], {}

    def tile(key, label, num, sub, inner, head=""):
        tiles.append(f'<button type="button" aria-expanded="false" aria-controls="pc-{key}"><span>{escape(label)}</span><b>{escape(str(num))}</b><small>{escape(sub)}</small></button>')
        det[key] = f'<div class="card pcd" id="pc-{key}" hidden><b>{escape(head or label)}</b>{inner}</div>'
    # work
    s = st.get(pid)
    first = CR.first_leave(rules, s["date"]) if s else None
    if not s:
        miss.append(t["m_start"])
    trial = "" if not s or not s["trial"] else t["trial_on"].format(d=AB._dmy(s["trial"])) if s["trial"] >= today else t["trial_off"]
    # hours
    wk = AB.week_hours(cfg, pid, a, b)
    if wk is not None:
        import week as WK
        lab = WK.tx(cfg)["st"]
        late = [x for x in wk if x["status"] != "ok" and x["wk"] + datetime.timedelta(days=6) < today]
        miss += [t["m_week"].format(d=AB._dmy(x["wk"]), s=lab[x["status"]]) for x in late]
        noend, total, nd = sum(x["noend"] for x in wk), sum(x["m"] for x in wk), sum(x["days"] for x in wk)
        body = "".join(row(t["week"].format(d=AB._dmy(x["wk"])), " · ".join([lab[x["status"]]] + [f"{d[8:10]}.{d[5:7]}: {n}" for d, n in x["notes"]]), AB.num(WT.hdec(x["m"]), L)) for x in wk)
        tile("h", t["hours"], AB.num(WT.hdec(total), L), t["none"] if not wk else t["ok"] if all(x["status"] == "ok" for x in wk) else t["notok"], (body + row(t["total"], t["dw"].format(n=nd), AB.num(WT.hdec(total), L))) if wk else f'<div class="muted">{t["none"]}</div>')
    else:
        x = None
        if (cfg.get("worktime") or {}).get("enabled"):
            who = {pid, str((P.get(pid) or {}).get("worktime_who") or pid)}
            for k, v in WT.totals(cfg, a.isoformat(), b.isoformat(), C.data_dir(cfg))[2].items():
                if k in who or WT.person_key(v["name"]) == WT.person_key(name):
                    x = {"m": v["m"] + (x or {"m": 0})["m"], "days": v["days"] + (x or {"days": 0})["days"], "noend": v["noend"] + v["held"] + (x or {"noend": 0})["noend"]}
        noend = x["noend"] if x else 0
        tile("h", t["hours"], AB.num(WT.hdec(x["m"]), L) if x else "—", t["dw"].format(n=x["days"]) if x else "", row(t["total"], t["dw"].format(n=x["days"]), AB.num(WT.hdec(x["m"]), L)) if x else f'<div class="muted">{t["nohrs"]}</div>')
    if noend:
        miss.append(t["m_end"].format(n=noend))
    # receipts
    rs = receipts_of(cfg, u, pid, a, b)
    if rs is None:
        pass
    else:
        rt = RC.tx(cfg)["st"]
        due, opened = [r for r in rs if r["state"] == "ok"], [r for r in rs if r["state"] in ("new", "q", "x", "xa")]
        dm = lambda r: AB._dmy(AB._day(r["day"]))  # noqa: E731
        miss += [t["m_rc"].format(d=dm(r), a=RC.fmt(cfg, r["amount"]), s=rt[r["state"]]) for r in opened]
        go = lambda r, x: f'<a class="pcl" href="/m/receipts?id={r["id"]}">{x}</a>' if r["state"] in OPEN else x  # noqa: E731
        body = "".join(go(r, row(f'{r["place"] or "—"}, {dm(r)}', t["got"].format(d=AB._dmy(_when(r["paid_ts"]))) if r["state"] == "paid" and r["paid_ts"] else rt.get(r["state"], r["state"]), RC.fmt(cfg, r["paid"] if r["state"] == "paid" else r["amount"]))) for r in rs)
        tile("r", t["rc"], RC.fmt(cfg, sum(float(r["amount"] or 0) for r in due)), t["more"].format(n=len(opened)) if opened else t["norc"],
             body or f'<div class="muted">{t["none"]}</div>', W["s"][AB.LANGS.index(L)] if L in AB.LANGS else W["s"][0])
    # leave
    b0 = AB.base(cfg, pid, bal, st, today)
    left = AB.balance(cfg, b0, mine, today)
    lv = [r for r in mine if r["kind"] == "leave"]
    ahead = sum(CR.leave_days(rules, max(r["a"], today + datetime.timedelta(days=1)), r["b"]) for r in lv if r["b"] and r["b"] > today) if rules else 0
    ask = [x for x in S["asks"].values() if x["pid"] == pid and x["st"] == "wait"]
    if rules and left is None and s:
        miss.append(t["m_bal"])
    if ask:
        miss.append(t["m_ask"])
    inner, y, pn = "", LV.year(cfg, pid, recs, bal, st, today, today), (rules or {}).get("part_days")
    if y and y["odd"]:
        miss.append(t["m_odd"].format(n=pn))
    elif y and y["need"] and (y["b"] - today).days <= 90:
        miss.append(t["m_part"].format(n=pn, d=AB._dmy(y["b"])))
    if left is not None:
        used = sum((AB.count(cfg, r, b0["date"], today, today) or {"leave": 0})["leave"] for r in lv)
        inner = (row(t["auto"] if b0.get("auto") else t["given"], AB._dmy(b0["date"]), days(b0["days"])) + row(t["earned"].capitalize(), at["bal_from"].format(n=AB.num(b0["days"], L), d=AB._dmy(b0["date"]), y=b0["norm"]) if not b0.get("auto") else "", days(left + used - b0["days"]))
                 + row(t["used"], "", days(used)) + row(t["ahead"], "", days(ahead)) + (row(t["left"], f'{t["till"]} {AB._dmy(y["b"])}', days(max(0, y["left"]))) + (row(t["adv"], "", days(ahead - left)) if ahead > left else "") if y else row(t["left"], "", days(left - ahead))))
        if left > b0["norm"]:
            inner += f'<div>⚠️ {escape(at["much"])}</div>'
    if y and not y["odd"] and (y["need"] or y["done"]):
        inner += row(t["part"].format(n=pn, d=AB._dmy(y["b"])), t["move"], t["part_y"] if y["done"] else t["part_n"])
    over = AB.unpaid_over(cfg, mine, today.year, today)
    if over:
        inner += f'<div>⚠️ {escape(at["unp"].format(y=today.year, n=over, m=rules["unpaid_free"]))}</div>'
    if first:
        inner += f'<div class="muted" style="margin-top:8px">{escape(t["law"].format(d=AB._dmy(first)))}</div>'
    show = [r for r in mine if r["kind"] != "sick" and (AB.clip(r, a, b, today) or r["a"] > today)]
    inner += "".join(AB.rec_html(cfg, r, r["a"], r["b"], today) for r in show)
    if rules:
        inner += form("bal", f'<label>{at["on"]}<input type="date" name="date" value="{today}" max="{today}"></label><div class="two"><label>{at["left"]}<input name="days" inputmode="decimal" maxlength="6"></label><label>{at["norm"]}<input name="norm" inputmode="numeric" maxlength="2" value="{rules["leave_days"]}"></label></div><label>{t["part_q"].format(n=pn)}<select name="part"><option value="">{t["part_0"]}</option><option value="1">{t["part_1"]}</option></select></label>', t["save"], t["setb"])
    inner += f'<div class="muted" style="margin-top:8px">{escape(at["rule"].format(n=rules["leave_days"], d=AB._dmy(AB._day(rules["checked"]))) if rules else at["norule"])}</div>'
    when = f'<div class="two"><label>{at["a"]}<input type="date" name="a"></label><label>{at["b"]}<input type="date" name="b"></label></div>'
    kinds = "".join(f'<option value="{k}">{escape(at["k"][k])}</option>' for k in AB.KINDS if k != "sick")
    inner += form("add", f'<label>{at["kind"]}<select name="kind">{kinds}</select></label>{when}', t["save"], t["add_l"])
    soon = [r for r in lv if r["a"] > today]
    tile("l", t["leave"] + (f' {t["till"]} {AB._dmy(y["b"])}' if y else ""), days(max(0, y["left"]) if y else left - ahead) if left is not None else "—", f'{t["ahead"]}: {LV.said([d for r in soon for d in CR.span(r["a"], r["b"])], rules)}' if soon else t["m_ask"] if ask else "" if left is not None else t["notset"], inner)
    # sick leave
    sk = [r for r in mine if r["kind"] == "sick" and AB.clip(r, a, b, today)]
    miss += [t["m_sick"].format(d=AB._dmy(r["a"]), e=t["eds"] if rules and rules is CR.RULES.get("LV") else "") for r in sk if not r["b"]]
    n = sum(AB.count(cfg, r, a, b, today)["cal"] for r in sk)
    tile("s", t["sick"], days(n), ", ".join(f'{AB._dmy(r["a"])} – {AB._dmy(r["b"]) if r["b"] else at["open"]}' for r in sk) or t["none"],
         "".join(AB.rec_html(cfg, r, a, b, today) for r in sk) + ("" if sk else f'<div class="muted">{t["none"]}</div>')
         + form("add", f'<input type="hidden" name="kind" value="sick">{when}<div class="muted" style="margin-top:8px">{escape(at["b_hint"])} {escape(at["priv"])}</div>', t["save"], t["add_s"]))
    # the head of the card: who it is, since when, how to reach
    ch, raw = TC.people(cfg), LV.raw(cfg, pid)
    phone = _phone(cfg, pid)
    sub = " · ".join(x for x in (TC.role_label(cfg, dict(raw, **(ch.get(pid) or {}))) if raw else "", ", ".join(str(x) for x in TC.teams_of(raw))) if x)
    sform = form("start", f'<div class="two"><label>{t["from_"]}<input type="date" name="date" value="{s["date"] if s else ""}"></label><label>{t["trial"]}<input type="date" name="trial" value="{(s["trial"] or "") if s else ""}"></label></div><div class="muted" style="margin-top:8px">{escape(t["trial_h"])}</div>', t["save"], t["edit"] if s else t["setw"])
    btn = [f'<button type="button" class="b y" data-dm="{escape(pid, True)}">💬 {escape(t["write"])}</button>'] if TC.enabled(cfg) and TC.can_dm(cfg, u["id"], pid) else []
    btn += [f'<a class="b y" href="tel:{escape(phone, True)}">📞 {escape(t["call"])}</a>'] if phone and pid != u["id"] else []
    top = (f'<div class="card pch"><div class="pcn">{ME.avatar(cfg, pid, name)}<div><h2>{escape(C.full_name(P.get(pid)) or name)}</h2>' + (f'<div class="muted">{escape(sub)}</div>' if sub else "")
           + (f'<div>{escape(t["job"])} <b>{AB._dmy(s["date"])}</b></div>' + (f'<div class="muted">{escape(trial)}</div>' if trial else "") if s else "") + "</div></div>"
           + (f'<div class="pcb" data-n="{len(btn)}">{"".join(btn)}</div><div class="er" id="pce"></div>' if btn else "") + (f'<div class="muted">{escape(t["nophone"])}</div>' if not phone and pid != u["id"] else "") + ("" if s and pid in TM.load(cfg) else sform) + "</div>")
    q = f"pid={urllib.parse.quote(pid)}&amp;m="
    H = [f'<div class="muted"><a href="/m/books/people">← {escape(at["title"])}</a></div>{top}',
         f'<div class="abm"><a href="/m/books/person?{q}{prv:%Y-%m}">{at["prev"]}</a><b>{a:%m.%Y}</b><a href="/m/books/person?{q}{nxt:%Y-%m}">{at["next"]}</a></div>']
    if bad or at_rest.state() == "lost":
        H.append(f'<div class="card">⚠️ {escape(at["lost"])}</div>')
    H.append(f'<div class="card pcm{"" if miss else " ok"}" style="margin-top:10px"><b>{escape(t["miss"].format(n=len(miss)) if miss else t["full"])}</b>' + (f'<ul>{"".join(f"<li>{escape(x)}</li>" for x in miss)}</ul>' if miss else "") + "</div>")
    H.append(f'<div class="pct">{"".join(tiles)}</div>{"".join(det.values())}'
             f'<a class="b y" style="display:block;text-align:center;text-decoration:none" href="/m/books/people/people.xlsx?{q}{a:%Y-%m}">⬇ {escape(t["dl"])}</a><div class="muted" style="margin-top:6px">{escape(t["dl_h"])}</div>')
    return f'<style>{AB.CSS}{CSS}</style><div class="ab">{"".join(H)}</div>'
