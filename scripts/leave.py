# -*- coding: utf-8 -*-
"""FLOKTRON · leave.py — «🏖 Leave» on the person page (/m/leave): a person picks days, the manager decides day by day.

The person: sees how many days are left and from which day the first leave may be asked for; picks days in a calendar (one
piece or several); puts leave off («remind me later»); says «I am ill» or «something urgent, personal».
The manager (/m/leave/team): the request with a hint — who else of the same role is away, important days of the crew. The
hint never forbids: the manager approves all days or takes single ones off. Approved days are leave records at once.
A person's own request is decided by another manager; the only manager writes their own days in «Accounting».
Sick leave: only the first day. No diagnosis, no certificate, no reason, no free text from the person.
Reminders: absences.remind_days (30) before the first leave and on its day; on the day chosen in «later».
Kept as lines of data/absences.jsonl (scripts/absences.py): append-only, encrypted. Notifications: one fixed line, no names.
Works only with absences.enabled. Network: none (the signal to a phone — scripts/team_chat.py)."""
import datetime
import json
import os
import re
import secrets
import sys
import time
import urllib.parse
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import absences as AB  # noqa: E402
import at_rest  # noqa: E402
import channels as C  # noqa: E402
import country_rules as CR  # noqa: E402
import journal as JN  # noqa: E402
import team_chat as TC  # noqa: E402

MAX_DAYS, MAX_OPEN = 62, 5             # days in one request, open requests of one person
KEY = ("boss", "head", "lead")         # roles whose absence the crew feels first
PATHS = ("/m/leave", "/m/leave/team")
GO_RX = re.compile(r"^/m/leave(/team)?$")
_TICK = {}

TX = {
    "en": dict(title="🏖 Leave", nav="🏖 Leave", go="🏖 Open", hello="Pick your leave", left="Leave left", sent_t="Your requests", mon=("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
               wd=("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"),
               first="From {d} you can ask for your first leave. Earlier — by agreement.", now="You can ask for leave.", unknown="The accountant has not entered your balance yet. You can still ask for days.",
               by="For the next month ask by the {n}th.", pick="Tap the first day, then the last one. You can pick several pieces. Tap a picked day to take it off.", dot="important days at work: you may ask, the manager decides",
               n0="Nothing picked yet", n1="Now tap the last day", sum="Picked: {n}", more="More than you have left. You may send it, the manager decides.", send="Send to the manager", clear="Clear",
               later="Remind me later", l_1="in a month", l_3="in 3 months", l_6="in 6 months", put="Put off. We will remind you on {d}.",
               wait="waits for the manager", yes="approved", part="approved in part", no="not approved", off="These days did not fit: {d}. They stay yours.", drop="Take back", sure="Sure?",
               cant="I cannot come to work", ill="I am ill", urgent="Something urgent, personal", ill_on="You said you are ill from {d}. The manager and the accountant know. Nobody asks for a diagnosis.", ill_off="A mistake, take off", urg_t="Day", urg_go="Send",
               ill_note="Only the day is sent. See a doctor: the doctor opens the sick leave.", p_leave="Personal day", k_no="not possible",
               team="Requests", none="No requests now.", asks="asks for leave", asks_p="has something urgent, personal", ok="No overlaps", hint="Look before you decide",
               h_one="{d}: nobody else has the same role.", h_few="{d}: others with the same role are away too, {n} of {m} stay.", h_busy="{d}: {x}.", h_over="More days than left: {n} asked, {m} left.", h_early="Asked before the first leave is due ({d}).", h_part="After this there is no room for one part of {n} days in a row, which the law asks for.",
               h_note="The system only hints. You decide.", tapd="Tap a day that does not fit", approve="Approve", approve_part="Approve the rest, return the crossed out", refuse="Return the request", as_leave="As leave", as_unpaid="Without pay", as_no="Not possible",
               busy="Important days", busy_h="Handover, concrete, a big delivery. People see a dot on these days, without the text.", busy_x="What it is", busy_team="Crew", busy_all="everyone", busy_add="Add", a="First day", b="Last day", away="Away today", nobody="Everyone is in.", cards="Person cards",
               e_days="Check the days.", e_taken="These days already have a record or a request: {d}.", e_open="Too many open requests.", e_gone="This request is already closed.", e_self="Another manager decides your own request.", e_who="This is not for you.", e_text="Write what it is, up to 80 characters."),
    "ru": dict(title="🏖 Отпуск", nav="🏖 Отпуск", go="🏖 Открыть", hello="Выберите отпуск", left="Осталось отпуска", sent_t="Ваши заявки", mon=("Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"),
               wd=("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"),
               first="С {d} вы можете просить первый отпуск. Раньше — по договорённости.", now="Отпуск можно выбирать.", unknown="Бухгалтер ещё не внёс ваш остаток. Попросить дни всё равно можно.",
               by="На следующий месяц заявку подают до {n}-го числа.", pick="Нажмите первый день, потом последний. Можно набрать несколько кусочков. Нажмите на выбранный день, чтобы убрать его.", dot="важные дни на работе: попросить можно, решит управляющий",
               n0="Пока ничего не выбрано", n1="Теперь нажмите последний день", sum="Выбрано дней: {n}", more="Больше, чем осталось. Отправить можно, решит управляющий.", send="Отправить управляющему", clear="Очистить",
               later="Напомнить позже", l_1="через месяц", l_3="через 3 месяца", l_6="через полгода", put="Отложено. Напомним {d}.",
               wait="ждёт управляющего", yes="одобрено", part="одобрено частично", no="не одобрено", off="Эти дни не подошли: {d}. Они остались у вас.", drop="Забрать заявку", sure="Точно?",
               cant="Не могу выйти на работу", ill="Заболел", urgent="Срочное личное", ill_on="Вы сообщили, что болеете с {d}. Управляющий и бухгалтер знают. Диагноз никто не спрашивает.", ill_off="Ошибся, убрать", urg_t="День", urg_go="Отправить",
               ill_note="Передаётся только день. Обратитесь к врачу: больничный открывает врач.", p_leave="Личный день", k_no="не получится",
               team="Заявки", none="Заявок сейчас нет.", asks="просит отпуск", asks_p="срочное личное дело", ok="Пересечений нет", hint="Обратите внимание",
               h_one="{d}: больше никого с этой ролью нет.", h_few="{d}: другие с этой ролью тоже отсутствуют, остаётся {n} из {m}.", h_busy="{d}: {x}.", h_over="Дней больше, чем осталось: просит {n}, осталось {m}.", h_early="Просит раньше срока первого отпуска ({d}).", h_part="После этого не остаётся места для одной части в {n} дней подряд, а её требует закон.",
               h_note="Система только подсказывает. Решаете вы.", tapd="Нажмите день, который не подходит", approve="Одобрить", approve_part="Одобрить остальные, зачёркнутые вернуть", refuse="Вернуть заявку", as_leave="Как отпуск", as_unpaid="Без оплаты", as_no="Не получится",
               busy="Важные дни", busy_h="Сдача объекта, бетон, большая поставка. Люди видят на этих днях точку, без текста.", busy_x="Что это", busy_team="Бригада", busy_all="все", busy_add="Добавить", a="Первый день", b="Последний день", away="Сегодня отсутствуют", nobody="Все на месте.", cards="Карточки людей",
               e_days="Проверьте дни.", e_taken="На эти дни уже есть запись или заявка: {d}.", e_open="Слишком много открытых заявок.", e_gone="Эта заявка уже закрыта.", e_self="Вашу заявку решает другой управляющий.", e_who="Это не для вас.", e_text="Напишите, что это, до 80 знаков."),
    "lv": dict(title="🏖 Atvaļinājums", nav="🏖 Atvaļinājums", go="🏖 Atvērt", hello="Izvēlieties atvaļinājumu", left="Atlicis atvaļinājums", sent_t="Jūsu pieteikumi", mon=("Janvāris", "Februāris", "Marts", "Aprīlis", "Maijs", "Jūnijs", "Jūlijs", "Augusts", "Septembris", "Oktobris", "Novembris", "Decembris"),
               wd=("Pr", "Ot", "Tr", "Ce", "Pk", "Se", "Sv"),
               first="No {d} varat lūgt pirmo atvaļinājumu. Agrāk — pēc vienošanās.", now="Atvaļinājumu var izvēlēties.", unknown="Grāmatvedis vēl nav ievadījis jūsu atlikumu. Dienas lūgt tomēr var.",
               by="Nākamajam mēnesim piesakieties līdz {n}. datumam.", pick="Nospiediet pirmo dienu, tad pēdējo. Var izvēlēties vairākas daļas. Nospiediet izvēlētu dienu, lai to noņemtu.", dot="svarīgas dienas darbā: lūgt var, lemj vadītājs",
               n0="Vēl nekas nav izvēlēts", n1="Tagad nospiediet pēdējo dienu", sum="Izvēlētas dienas: {n}", more="Vairāk, nekā atlicis. Nosūtīt var, lemj vadītājs.", send="Nosūtīt vadītājam", clear="Notīrīt",
               later="Atgādināt vēlāk", l_1="pēc mēneša", l_3="pēc 3 mēnešiem", l_6="pēc pusgada", put="Atlikts. Atgādināsim {d}.",
               wait="gaida vadītāju", yes="apstiprināts", part="daļēji apstiprināts", no="nav apstiprināts", off="Šīs dienas nederēja: {d}. Tās paliek jums.", drop="Atsaukt", sure="Tiešām?",
               cant="Nevaru ierasties darbā", ill="Saslimu", urgent="Steidzama personīga lieta", ill_on="Jūs paziņojāt, ka slimojat no {d}. Vadītājs un grāmatvedis zina. Diagnozi neviens neprasa.", ill_off="Kļūda, noņemt", urg_t="Diena", urg_go="Nosūtīt",
               ill_note="Tiek nosūtīta tikai diena. Vērsieties pie ārsta: darbnespējas lapu atver ārsts.", p_leave="Personīga diena", k_no="nav iespējams",
               team="Pieteikumi", none="Pieteikumu pašlaik nav.", asks="lūdz atvaļinājumu", asks_p="steidzama personīga lieta", ok="Pārklāšanās nav", hint="Pievērsiet uzmanību",
               h_one="{d}: neviena cita ar šo lomu nav.", h_few="{d}: arī citi ar šo lomu ir prom, paliek {n} no {m}.", h_busy="{d}: {x}.", h_over="Dienu vairāk, nekā atlicis: lūdz {n}, atlicis {m}.", h_early="Lūdz pirms pirmā atvaļinājuma termiņa ({d}).", h_part="Pēc tam nepaliek vietas vienai daļai {n} dienas pēc kārtas, ko prasa likums.",
               h_note="Sistēma tikai norāda. Lemjat jūs.", tapd="Nospiediet dienu, kas neder", approve="Apstiprināt", approve_part="Apstiprināt pārējās, nosvītrotās atgriezt", refuse="Atgriezt pieteikumu", as_leave="Kā atvaļinājumu", as_unpaid="Bez algas", as_no="Nav iespējams",
               busy="Svarīgas dienas", busy_h="Objekta nodošana, betons, liela piegāde. Cilvēki šajās dienās redz punktu, bez teksta.", busy_x="Kas tas ir", busy_team="Brigāde", busy_all="visi", busy_add="Pievienot", a="Pirmā diena", b="Pēdējā diena", away="Šodien prom", nobody="Visi ir uz vietas.", cards="Cilvēku kartītes",
               e_days="Pārbaudiet dienas.", e_taken="Šīm dienām jau ir ieraksts vai pieteikums: {d}.", e_open="Pārāk daudz atvērtu pieteikumu.", e_gone="Šis pieteikums jau ir slēgts.", e_self="Jūsu pieteikumu izlemj cits vadītājs.", e_who="Tas nav jums.", e_text="Uzrakstiet, kas tas ir, līdz 80 zīmēm."),
}
# the only lines that leave the page: no name, no kind of absence
NT = {
    "en": dict(ask="🏖 A request waits for your decision", ans="🏖 There is an answer to your request", new="🗓 A new record in «Leave and sick days»", soon="🏖 From {d} you can ask for your first leave", now="🏖 You can pick the days of your leave now", later="🏖 You asked to be reminded about your leave"),
    "ru": dict(ask="🏖 Заявка ждёт вашего решения", ans="🏖 Есть ответ на вашу заявку", new="🗓 Новая запись в «Отпусках и больничных»", soon="🏖 С {d} вы можете просить первый отпуск", now="🏖 Теперь можно выбрать дни отпуска", later="🏖 Вы просили напомнить об отпуске"),
    "lv": dict(ask="🏖 Pieteikums gaida jūsu lēmumu", ans="🏖 Ir atbilde uz jūsu pieteikumu", new="🗓 Jauns ieraksts sadaļā «Atvaļinājumi un slimības lapas»", soon="🏖 No {d} varat lūgt pirmo atvaļinājumu", now="🏖 Tagad varat izvēlēties atvaļinājuma dienas", later="🏖 Jūs lūdzāt atgādināt par atvaļinājumu"),
}


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def raw(cfg, pid):
    return (C.ccfg(cfg).get("people") or {}).get(pid) or {}


def can_ask(cfg, u):
    """Everyone of the company with a page of their own; never a guest of a vehicle."""
    return AB.enabled(cfg) and not TC.is_guest({"guest": TC._guest_list(raw(cfg, u["id"]))}) and (bool(u.get("time")) or u["id"] in TC.people(cfg))


def _set(cfg, key, dflt, lo, hi):
    v = (cfg.get("absences") or {}).get(key, dflt)
    return v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else dflt


# ---------------------------------------------------------------- what is in the log
def state(cfg, log=None):
    """→ {"asks": {id: {id, pid, kind, days, st: wait | done | gone, ok, no, ts}}, "busy": {id: {a, b, team, text}}, "later": {pid: day}, "told": {(pid, key)}}."""
    asks, busy, later, told = {}, {}, {}, set()
    for j in (log if log is not None else AB.ops(cfg))[0]:
        op, i = j.get("op"), str(j.get("id") or "")
        if op == "ask":
            asks[i] = {"id": i, "pid": str(j["pid"]), "name": str(j.get("name") or j["pid"]), "kind": j["kind"], "days": [AB._day(x) for x in j["days"]], "st": "wait", "ok": [], "no": [], "how": "", "ts": str(j.get("ts") or "")}
            later.pop(str(j["pid"]), None)
        elif op == "ans" and i in asks:
            asks[i].update(st="done", ok=[AB._day(x) for x in j["ok"]], no=[AB._day(x) for x in j["no"]], how=str(j.get("how") or ""))
        elif op == "drop" and i in asks:
            asks[i]["st"] = "gone"
        elif op == "busy":
            busy[i] = {"id": i, "a": AB._day(j["a"]), "b": AB._day(j["b"]), "team": str(j.get("team") or ""), "text": str(j.get("text") or "")}
        elif op == "free":
            busy.pop(i, None)
        elif op == "later":
            later[str(j["pid"])] = AB._day(j["day"])
        elif op == "told":
            told.add((str(j["pid"]), str(j["k"])))
    return {"asks": asks, "busy": busy, "later": later, "told": told}


def open_asks(cfg, log=None):
    return [x for x in state(cfg, log)["asks"].values() if x["st"] == "wait"]


def dmy(d):
    return f"{d:%d.%m.%Y}"


def runs(days, rules=None):
    """Days → [(first, last)]: days in a row; a public holiday between two picked days does not break the row."""
    out = []
    for d in sorted(days):
        if out:
            gap = CR.span(out[-1][1], d)[1:-1]
            if all(rules and x in rules["holidays"](x.year) for x in gap):
                out[-1][1] = d
                continue
        out.append([d, d])
    return [tuple(x) for x in out]


def said(days, rules=None):
    return ", ".join(dmy(a) if a == b else (f"{a:%d.%m} – {dmy(b)}" if a.year == b.year else f"{dmy(a)} – {dmy(b)}") for a, b in runs(days, rules))


def teams(cfg, pid):
    return {str(x).strip().lower() for x in TC.teams_of(raw(cfg, pid))}


def busy_for(cfg, S, pid):
    """The important days that touch this person: of their crew or of everyone."""
    mine = teams(cfg, pid)
    return [b for b in S["busy"].values() if not b["team"] or b["team"].strip().lower() in mine]


# ---------------------------------------------------------------- the hint for the manager
def peers(cfg, pid):
    """Who can stand in: the same role under the same head — for a worker the same crew."""
    P, me = C.people(cfg), raw(cfg, pid)
    role = str(me.get("role") or "worker")
    out = []
    for k in P:
        x = raw(cfg, k)
        if k == pid or P[k].get("manager") or x.get("accountant") or isinstance(x.get("guest"), list) or str(x.get("role") or "worker") != role:
            continue
        if (str(x.get("reports_to") or "") == str(me.get("reports_to") or "")) if role in KEY else bool(teams(cfg, k) & teams(cfg, pid)):
            out.append(k)
    return out


def check(cfg, ask, recs, S, bal, st, today):
    """→ [(text, the days it is about)]: what the manager should see before deciding. Never a refusal."""
    t, rules, pid, out = tx(cfg), CR.of(cfg), ask["pid"], []
    near, role = peers(cfg, pid), str(raw(cfg, pid).get("role") or "worker")
    few = {}
    for d in ask["days"]:
        away = {r["pid"] for r in recs.values() if r["pid"] in near and r["a"] <= d <= (r["b"] or max(today, r["a"]))}
        left, m = len(near) - len(away), len(near) + 1
        if near and away and left * 2 <= m:
            few.setdefault(left, []).append(d)
    for left, ds in sorted(few.items()):
        out.append((t["h_few"].format(d=said(ds, rules), n=left, m=len(near) + 1), ds))
    if not near and role in KEY:
        out.append((t["h_one"].format(d=said(ask["days"], rules)), []))
    for b in sorted(busy_for(cfg, S, pid), key=lambda x: x["a"]):
        ds = [d for d in ask["days"] if b["a"] <= d <= b["b"]]
        if ds:
            out.append((t["h_busy"].format(d=said(ds, rules), x=b["text"]), ds))
    if ask["kind"] != "leave":
        return out
    first = CR.first_leave(rules, (st.get(pid) or {}).get("date"))
    if first and ask["days"][0] < first:
        out.append((t["h_early"].format(d=dmy(first)), []))
    mine = [r for r in recs.values() if r["pid"] == pid]
    b0 = AB.base(cfg, pid, bal, st, today)
    left, n = AB.balance(cfg, b0, mine, today), len(ask["days"])
    ahead = sum(CR.leave_days(rules, max(r["a"], today + datetime.timedelta(days=1)), r["b"]) for r in mine if r["kind"] == "leave" and r["b"] and r["b"] > today) if rules else 0
    if left is not None and n > left - ahead:
        out.append((t["h_over"].format(n=n, m=AB.num(max(0, left - ahead), C.lang_of(cfg))), []))
    if st.get(pid) and rules:                              # one part of a working year — not shorter than 14 days in a row
        s0, d0 = st[pid]["date"], ask["days"][0]
        y = d0.year - s0.year - ((d0.month, d0.day) < (s0.month, s0.day))
        ya = _year_on(s0, y)
        yb = _year_on(s0, y + 1) - datetime.timedelta(days=1)
        parts = [(a, b) for r in mine if r["kind"] == "leave" for a, b in [(max(r["a"], ya), min(r["b"], yb))] if a <= b] + runs(ask["days"], rules)
        used = [CR.leave_days(rules, a, b) for a, b in parts]
        norm = (b0 or {}).get("norm") or rules["leave_days"]
        if max(used) < rules["part_days"] and norm - sum(used) < rules["part_days"]:
            out.append((t["h_part"].format(n=rules["part_days"]), []))
    return out


def _year_on(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:                                     # 29 February
        return datetime.date(d.year + n, 3, 1)


# ---------------------------------------------------------------- notifications
def tell(cfg, pid, key, **kw):
    """One fixed line on the person's page and a signal to their own devices; «quiet» is respected."""
    if pid not in C.people(cfg):
        return
    text = (NT.get(C.lang_of(cfg)) or NT["en"])[key].format(**kw)
    to = "/m/leave/team" if key == "ask" else "/m/leave"
    rec = {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "person": pid, "text": text, "buttons": []}
    try:
        C._append(C.paths(cfg)["feed"], rec if key == "new" else dict(rec, go=to))
        if pid in TC.people(cfg) and not TC.quiet(cfg, pid):
            TC._wpush(cfg, pid, "d", body=text, to="/m" if key == "new" else to)
    except Exception:  # noqa: BLE001  # nosec B110 — a silent device never stops the request; the page shows it anyway
        pass


def managers(cfg, but=""):
    return [k for k, v in C.people(cfg).items() if v.get("manager") and k != but]


def _new(cfg, but):
    for k, v in C.people(cfg).items():
        if AB.can(cfg, v) and k != but:
            tell(cfg, k, "new")


def tick(cfg, now=None, force=False):
    """The reminders, each once: before the first leave, on its day, on the day chosen in «later». At most every 10 minutes."""
    k = AB.path(cfg)
    if not AB.enabled(cfg) or (not force and time.time() - _TICK.get(k, 0) < 600):
        return 0
    _TICK[k] = time.time()
    now = now or datetime.datetime.now()
    today, n = now.date(), 0
    if not force and not 8 <= now.hour < 20:
        return 0
    with AB._L:
        log = AB.ops(cfg)
        if log[1] or at_rest.state() == "lost":
            return 0
        S, st, rules, due = state(cfg, log), AB.starts(cfg, log), CR.of(cfg), []
        for pid, u in C.people(cfg).items():
            if not can_ask(cfg, u):
                continue
            first = CR.first_leave(rules, (st.get(pid) or {}).get("date"))
            if first and datetime.timedelta(0) < first - today <= datetime.timedelta(days=_set(cfg, "remind_days", 30, 0, 90)):
                due.append((pid, f"soon {first}", "soon", {"d": dmy(first)}))
            if first and 0 <= (today - first).days <= 14:
                due.append((pid, f"now {first}", "now", {}))
            if S["later"].get(pid) and S["later"][pid] <= today:
                due.append((pid, f"later {S['later'][pid]}", "later", {}))
        for pid, key, line, kw in due:
            if (pid, key) not in S["told"]:
                AB._append(cfg, "⚙", {"op": "told", "pid": pid, "k": key})
                tell(cfg, pid, line, **kw)
                n += 1
    return n


# ---------------------------------------------------------------- steps
def act(cfg, u, d, today=None):
    """One step of a person or a manager → "" or the text of the refusal."""
    t, today, pid = tx(cfg), today or datetime.date.today(), u["id"]
    op, rules, mgr = d.get("op"), CR.of(cfg), bool(u.get("manager"))
    if op in ("ans", "busy", "free") and not mgr:
        return t["e_who"]
    with AB._L:
        log = AB.ops(cfg)
        if log[1] or at_rest.state() == "lost":
            return AB.tx(cfg)["lost"]
        recs, S, P = AB.load(cfg, log)[0], state(cfg, log), C.people(cfg)
        rid = str(d.get("id") or "")
        ask = S["asks"].get(rid)
        put = lambda **k: AB._append(cfg, pid, dict(k, op=op))  # noqa: E731
        if op in ("ask", "personal"):
            days = d.get("days") if op == "ask" else [d.get("day")]
            days = sorted({AB._day(x) for x in days} - {None}) if isinstance(days, list) and len(days) <= MAX_DAYS and all(isinstance(x, str) and AB._day(x) for x in days) else []
            if rules and op == "ask":
                days = [x for x in days if x not in rules["holidays"](x.year)]
            if not days or days[0] < today or (days[-1] - today).days > (AB.AHEAD if op == "ask" else 14):
                return t["e_days"]
            opened = [x for x in S["asks"].values() if x["pid"] == pid and x["st"] == "wait"]
            if len(opened) >= MAX_OPEN:
                return t["e_open"]
            busy = [x for x in days if any(x in o["days"] for o in opened) or any(r["pid"] == pid and r["a"] <= x and (r["b"] is None or x <= r["b"]) for r in recs.values())]
            if busy:
                return t["e_taken"].format(d=said(busy, rules))
            rid = "R-" + secrets.token_hex(4)
            AB._append(cfg, pid, {"op": "ask", "id": rid, "pid": pid, "name": P[pid]["name"], "kind": "leave" if op == "ask" else "personal", "days": [x.isoformat() for x in days]})
            told = [(k, "ask") for k in managers(cfg, pid)]
        elif op == "drop":
            if not ask or ask["pid"] != pid or ask["st"] != "wait":
                return t["e_gone"]
            put(id=rid, pid=pid)
            told = []
        elif op == "later":
            m = d.get("m")
            if m not in (1, 3, 6):
                return t["e_days"]
            put(pid=pid, day=(today + datetime.timedelta(days=30 * m)).isoformat())
            told, rid = [], "later"
        elif op == "sick":
            err = AB._overlap(cfg, recs, pid, today, None)
            if err:
                return err
            rid = "A-" + secrets.token_hex(4)
            AB._append(cfg, pid, {"op": "add", "id": rid, "pid": pid, "name": P[pid]["name"], "kind": "sick", "a": today.isoformat(), "b": "", "self": True})
            told = "new"
        elif op == "unsick":
            r = recs.get(rid)
            if not r or r["pid"] != pid or r["kind"] != "sick" or r["b"] or r["a"] != today or not any(j.get("id") == rid and j.get("self") for j in log[0]):
                return t["e_gone"]
            AB._append(cfg, pid, {"op": "off", "id": rid})
            told = "new"
        elif op == "ans":
            if not ask or ask["st"] != "wait":
                return t["e_gone"]
            if ask["pid"] == pid:
                return t["e_self"]
            no, how = d.get("no") or [], str(d.get("how") or "")
            if not isinstance(no, list) or not all(isinstance(x, str) for x in no) or {AB._day(x) for x in no} - set(ask["days"]) or (ask["kind"] == "personal" and how not in ("leave", "unpaid", "no")):
                return t["e_days"]
            no = sorted(AB._day(x) for x in no)
            if ask["kind"] == "personal":
                no = ask["days"] if how == "no" else []
            ok, new = [x for x in ask["days"] if x not in no], []
            for a, b in runs(ok, rules):
                err = AB._overlap(cfg, recs, ask["pid"], a, b)
                if err:
                    return err
                new.append({"id": "A-" + secrets.token_hex(4), "kind": how if ask["kind"] == "personal" else "leave", "a": a.isoformat(), "b": b.isoformat()})
            put(id=rid, pid=ask["pid"], name=ask["name"], ok=[x.isoformat() for x in ok], no=[x.isoformat() for x in no], how=how if ask["kind"] == "personal" else "", recs=new)
            told = [(ask["pid"], "ans")]
        elif op == "busy":
            a, b, text, team = AB._day(d.get("a")), AB._day(d.get("b") or d.get("a")), " ".join(str(d.get("text") or "").split()), str(d.get("team") or "")
            if not a or not b or b < a or b < today or (b - a).days > 60 or (b - today).days > AB.AHEAD:
                return t["e_days"]
            if not 2 <= len(text) <= 80:
                return t["e_text"]
            if team and team not in crews(cfg):
                return t["e_who"]
            rid = "B-" + secrets.token_hex(4)
            put(id=rid, a=a.isoformat(), b=b.isoformat(), team=team, text=text)
            told = []
        elif op == "free":
            if rid not in S["busy"]:
                return t["e_gone"]
            put(id=rid)
            told = []
        else:
            return AB.tx(cfg)["fail"]
    JN.write(cfg, pid, "days", rid)
    if told == "new":
        _new(cfg, pid)
        told = []
    for who, key in told:
        tell(cfg, who, key)
    return ""


def crews(cfg):
    out = {}
    for k in C.people(cfg):
        for x in TC.teams_of(raw(cfg, k)):
            out.setdefault(str(x).strip().lower(), str(x).strip())
    return sorted(out.values(), key=str.casefold)


# ---------------------------------------------------------------- pages
CSS = (".lv .big{font-size:26px;font-weight:700;line-height:1.2}.lv .two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:10px}.lv .two .b,.lv .fu{width:100%;min-width:0;min-height:44px}"
       ".lv .q{background:none;border:1px solid var(--line);color:var(--ink);border-radius:10px;min-height:44px;padding:8px 10px;font:inherit;font-size:15px;font-weight:600;cursor:pointer;width:100%}.lv .q[data-sure]{color:var(--bad);border-color:var(--bad)}"
       ".lv .hi{border-left:4px solid var(--acc)}.lv .wa{border-left:4px solid #e0b422}.lv .wa ul{margin:6px 0;padding-left:20px}.lv .er{color:var(--bad);font-weight:600;margin-top:8px}.lv .er:empty{display:none}"
       ".lvc{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px;margin:8px 0;text-align:center}.lvc em{font-style:normal;font-size:13px;color:var(--mut)}"
       ".lvc button,.lvd button{position:relative;min-height:44px;padding:0;font:inherit;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);cursor:pointer}.lvc button.s{background:#6d28d9;border-color:#6d28d9;color:#fff;font-weight:700}.lvc button:disabled{opacity:.4}"
       ".lvc .d:after,.lvd .d:after,.lvo{content:'';width:6px;height:6px;border-radius:6px;background:#e0761a}.lvc .d:after,.lvd .d:after{position:absolute;left:50%;bottom:4px;margin-left:-3px}.lvo{display:inline-block;margin-right:6px}"
       ".lvm{display:flex;justify-content:space-between;align-items:center}.lvm .q{width:44px}.lvd{display:grid;grid-template-columns:repeat(auto-fill,minmax(64px,1fr));gap:6px;margin:8px 0}.lvd button{font-size:15px;font-weight:600}.lvd button[aria-pressed=true]{border:2px dashed var(--bad);color:var(--bad);text-decoration:line-through}"
       ".lv label{display:block;font-size:13px;color:var(--mut);margin-top:10px}.lv label input,.lv label select{display:block;width:100%;min-width:0;box-sizing:border-box;margin-top:4px;font:inherit;font-size:16px;padding:9px 8px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink)}"
       ".lvr{padding:10px 0;border-top:1px solid var(--line)}.lvr:first-of-type{border-top:0}.lv h3{margin:0 0 4px;font-size:17px}")
JS = """(function(K,T,D){function post(d,b,e){b.disabled=true;e.textContent='';
fetch('/m/leave/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){return r.json()}).then(function(r){
if(r.ok)location.reload();else{b.disabled=false;e.textContent=r.err||T.fail}}).catch(function(){b.disabled=false;e.textContent=T.offline})}
document.querySelectorAll('[data-op]').forEach(function(b){b.addEventListener('click',function(){var x=b.closest('[data-box]'),e=x.querySelector('.er'),d={op:b.getAttribute('data-op'),id:x.getAttribute('data-box')};
if(b.hasAttribute('data-ask')&&!b.getAttribute('data-sure')){b.setAttribute('data-sure','1');b.textContent=T.sure;return}
if(b.hasAttribute('data-how'))d.how=b.getAttribute('data-how');if(b.hasAttribute('data-m'))d.m=+b.getAttribute('data-m');
if(d.op==='ask')d.days=S.slice();if(d.op==='ans'){d.no=[];x.querySelectorAll('.lvd [aria-pressed=true]').forEach(function(i){d.no.push(i.getAttribute('data-d'))});if(b.hasAttribute('data-all')){d.no=[];x.querySelectorAll('.lvd [data-d]').forEach(function(i){d.no.push(i.getAttribute('data-d'))})}}
x.querySelectorAll('[name]').forEach(function(i){d[i.name]=i.value});post(d,b,e)})});
document.querySelectorAll('.lvd [data-d]').forEach(function(b){b.addEventListener('click',function(){b.setAttribute('aria-pressed',b.getAttribute('aria-pressed')==='true'?'false':'true');
var x=b.closest('[data-box]'),n=x.querySelectorAll('.lvd [data-d]').length,o=x.querySelectorAll('.lvd [aria-pressed=true]').length,g=x.querySelector('[data-go]');g.textContent=o?T.part:T.approve;g.disabled=o===n})});
var S=[],A=null,c=document.getElementById('lvc');if(!c||!D)return;var y=+D.today.slice(0,4),m=+D.today.slice(5,7)-1,y0=y,m0=m;
function p(n){return(n<10?'0':'')+n}function iso(a,b,d){return a+'-'+p(b+1)+'-'+p(d)}function nx(s){var t=new Date(Date.UTC(+s.slice(0,4),+s.slice(5,7)-1,+s.slice(8)+1));return t.toISOString().slice(0,10)}
function free(k){return k>=D.today&&k<=D.max&&D.hol.indexOf(k)<0&&D.taken.indexOf(k)<0}
function draw(f){var h='',i,k,w=(new Date(Date.UTC(y,m,1)).getUTCDay()+6)%%7,n=new Date(Date.UTC(y,m+1,0)).getUTCDate();for(i=0;i<7;i++)h+='<em>'+T.wd[i]+'</em>';for(i=0;i<w;i++)h+='<span></span>';
for(i=1;i<=n;i++){k=iso(y,m,i);h+='<button type="button" data-k="'+k+'" aria-label="'+i+' '+T.mon[m]+'" aria-pressed="'+(S.indexOf(k)>=0)+'" class="'+(S.indexOf(k)>=0||A===k?'s ':'')+(D.busy.indexOf(k)>=0?'d':'')+'"'+(free(k)?'':' disabled')+'>'+i+'</button>'}
c.innerHTML=h;document.getElementById('lvt').textContent=T.mon[m]+' '+y;document.getElementById('lvp').disabled=y===y0&&m===m0;document.getElementById('lvn').disabled=iso(y,m,n)>=D.max;
document.getElementById('lvs').textContent=A?T.n1:S.length?T.sum.replace('{n}',S.length):T.n0;document.getElementById('lvx').hidden=!(D.left!==null&&S.length>D.left);document.getElementById('lvg').disabled=!S.length||!!A;
if(f){var g=c.querySelector('[data-k="'+f+'"]');if(g)g.focus()}}
c.addEventListener('click',function(e){var b=e.target.closest('[data-k]');if(!b||b.disabled)return;var k=b.getAttribute('data-k'),a,z;
if(A){a=A<k?A:k;z=A<k?k:A;for(;a<=z;a=nx(a))if(free(a)&&S.indexOf(a)<0)S.push(a);A=null}else if(S.indexOf(k)>=0)S.splice(S.indexOf(k),1);else A=k;S.sort();draw(k)});
document.getElementById('lvp').addEventListener('click',function(){if(--m<0){m=11;y--}draw()});document.getElementById('lvn').addEventListener('click',function(){if(++m>11){m=0;y++}draw()});
document.getElementById('lvz').addEventListener('click',function(){S=[];A=null;draw()});draw()})(%s,%s,%s);"""


def _btn(op, text, cls="q", extra=""):
    return f'<button type="button" class="{cls}" data-op="{op}"{extra}>{escape(text)}</button>'


def page_me(cfg, u, today=None):
    """→ (html, data for the calendar)."""
    t, L, pid, today = tx(cfg), C.lang_of(cfg), u["id"], today or datetime.date.today()
    log, rules = AB.ops(cfg), CR.of(cfg)
    recs, bal, _ = AB.load(cfg, log)
    S, st = state(cfg, log), AB.starts(cfg, log)
    mine = [r for r in recs.values() if r["pid"] == pid]
    asks = sorted((x for x in S["asks"].values() if x["pid"] == pid and x["st"] != "gone"), key=lambda x: x["days"][0], reverse=True)
    left = AB.balance(cfg, AB.base(cfg, pid, bal, st, today), mine, today)
    if left is not None:                                   # what is approved ahead is already spoken for
        left = round(left - sum(CR.leave_days(rules, max(r["a"], today + datetime.timedelta(days=1)), r["b"]) for r in mine if r["kind"] == "leave" and r["b"] and r["b"] > today), 1)
    first = CR.first_leave(rules, (st.get(pid) or {}).get("date"))
    say = t["first"].format(d=dmy(first)) if first and first > today else t["now"] if left is not None else t["unknown"]
    H = [f'<div class="muted"><a href="/m">←</a> {escape(u["name"])}</div>']
    if S["later"].get(pid) and S["later"][pid] > today:
        say = t["put"].format(d=dmy(S["later"][pid]))
    H.append(f'<div class="card hi" data-box="later"><div class="muted">{t["left"]}</div><div class="big">{AB.tx(cfg)["days"].format(n=AB.num(left, L)) if left is not None else "—"}</div><div>{escape(say)}</div>'
             f'<details><summary>{t["later"]}</summary><div class="two">' + "".join(_btn("later", t[f"l_{m}"], extra=f' data-m="{m}"') for m in (1, 3, 6)) + '</div></details><div class="er"></div></div>')
    if asks:
        rows = []
        for x in asks[:12]:
            s = t["wait"] if x["st"] == "wait" else t["no"] if not x["ok"] else t["part"] if x["no"] else t["yes"]
            rows.append(f'<div class="lvr" data-box="{escape(x["id"], True)}"><b>{said(x["days"], rules)}</b> · {escape(s)}' + (f' · {t["p_leave"]}' if x["kind"] == "personal" else "")
                        + (f'<div class="muted">{escape(t["off"].format(d=said(x["no"], rules)))}</div>' if x["ok"] and x["no"] else "")
                        + (f'<div style="margin-top:8px">{_btn("drop", t["drop"], extra=" data-ask")}</div><div class="er"></div>' if x["st"] == "wait" else "") + "</div>")
        H.append(f'<h2>{t["sent_t"]}</h2><div class="card">{"".join(rows)}</div>')
    H.append(f'<h2>{t["hello"]}</h2><div class="card" data-box="new"><div>{escape(t["pick"])}</div><div class="lvm" style="margin-top:8px"><button type="button" class="q" id="lvp" aria-label="←">‹</button><b id="lvt"></b><button type="button" class="q" id="lvn" aria-label="→">›</button></div>'
             f'<div class="lvc" id="lvc"></div><div class="muted"><i class="lvo"></i>{escape(t["dot"])}</div><div style="margin-top:8px" aria-live="polite"><b id="lvs"></b><div id="lvx" class="muted" hidden>{escape(t["more"])}</div></div>'
             f'<div class="muted" style="margin:6px 0">{escape(t["by"].format(n=_set(cfg, "ask_by", 20, 1, 28)))}</div><div class="er"></div>'
             f'<button type="button" class="b y fu" data-op="ask" id="lvg">{t["send"]}</button><button type="button" class="q" id="lvz" style="margin-top:8px">{t["clear"]}</button></div>')
    ill = next((r for r in mine if r["kind"] == "sick" and r["b"] is None), None)
    if ill:
        body = f'<div data-box="{escape(ill["id"], True)}">{escape(t["ill_on"].format(d=dmy(ill["a"])))}' + (f'<div style="margin-top:8px">{_btn("unsick", t["ill_off"], extra=" data-ask")}</div>' if ill["a"] == today else "") + '<div class="er"></div></div>'
    else:
        body = (f'<div data-box="ill">{_btn("sick", t["ill"], extra=" data-ask")}<div class="muted" style="margin-top:6px">{escape(t["ill_note"])}</div><div class="er"></div></div>'
                f'<details data-box="urg"><summary>{t["urgent"]}</summary><label>{t["urg_t"]}<input type="date" name="day" value="{today}" min="{today}"></label><div class="er"></div><div style="margin-top:8px">{_btn("personal", t["urg_go"])}</div></details>')
    H.append(f'<h2>{t["cant"]}</h2><div class="card">{body}</div>')
    end = today + datetime.timedelta(days=AB.AHEAD)
    near = lambda a, b: [x.isoformat() for x in CR.span(max(a, today), min(b, end))] if a <= end and b >= today else []  # noqa: E731
    hol = sorted(x.isoformat() for y in {today.year, end.year, today.year + 1} for x in (rules["holidays"](y) if rules else ()) if today <= x <= end)
    taken = sorted({x for r in mine for x in near(r["a"], r["b"] or today)} | {x.isoformat() for a in asks if a["st"] == "wait" for x in a["days"]})
    return "".join(H), {"today": today.isoformat(), "max": end.isoformat(), "hol": hol, "taken": taken, "left": left, "busy": sorted({x for b in busy_for(cfg, S, pid) for x in near(b["a"], b["b"])})}


def page_team(cfg, u, today=None):
    t, today = tx(cfg), today or datetime.date.today()
    log, rules, P = AB.ops(cfg), CR.of(cfg), C.people(cfg)
    recs, bal, _ = AB.load(cfg, log)
    S, st = state(cfg, log), AB.starts(cfg, log)
    name = lambda x: str((P.get(x["pid"]) or x)["name"])  # noqa: E731
    H = [f'<div class="muted"><a href="/m">←</a> {escape(u["name"])}</div><h2>{t["team"]}</h2>']
    asks = sorted((x for x in S["asks"].values() if x["st"] == "wait"), key=lambda x: (x["kind"] != "personal", x["days"][0]))
    for x in asks:
        hints = check(cfg, x, recs, S, bal, st, today)
        hot = {d for _, ds in hints for d in ds}
        card = f'/m/books/person?pid={urllib.parse.quote(x["pid"])}'
        head = f'<h3><a href="{card}" style="color:inherit">{escape(name(x))}</a> {t["asks_p"] if x["kind"] == "personal" else t["asks"]}</h3><div><b>{said(x["days"], rules)}</b> · {AB.tx(cfg)["days"].format(n=len(x["days"]))}</div>'
        body = (f'<div class="card wa"><b>{t["hint"]}</b><ul>' + "".join(f"<li>{escape(h)}</li>" for h, _ in hints) + f'</ul><div class="muted">{t["h_note"]}</div></div>') if hints else f'<div class="muted" style="margin:8px 0">{t["ok"]}</div>'
        if x["pid"] == u["id"]:
            btn = f'<div class="muted">{t["e_self"]}</div>'
        elif x["kind"] == "personal":
            btn = f'<div class="two">{_btn("ans", t["as_leave"], extra=" data-how=leave")}{_btn("ans", t["as_unpaid"], extra=" data-how=unpaid")}</div><div style="margin-top:8px">{_btn("ans", t["as_no"], extra=" data-how=no data-ask")}</div>'
        else:
            btn = (f'<div class="muted">{t["tapd"]}</div><div class="lvd">' + "".join(f'<button type="button" data-d="{d}" aria-pressed="false" class="{"d" if d in hot else ""}">{t["wd"][d.weekday()]} {d:%d.%m}</button>' for d in x["days"])
                   + f'</div><button type="button" class="b y fu" data-op="ans" data-go>{t["approve"]}</button><div style="margin-top:8px">{_btn("ans", t["refuse"], extra=" data-all data-ask")}</div>')
        H.append(f'<div class="card" data-box="{escape(x["id"], True)}">{head}{body}{btn}<div class="er"></div></div>')
    if not asks:
        H.append(f'<div class="card muted">{t["none"]}</div>')
    away = sorted(((name(r), r) for r in recs.values() if AB.clip(r, today, today, today)), key=lambda z: z[0].casefold())
    H.append(f'<h2>{t["away"]} · {len(away)}</h2><div class="card">' + ("".join(f'<div class="lvr"><a href="/m/books/person?pid={urllib.parse.quote(r["pid"])}" style="color:inherit"><b>{escape(n)}</b></a> · {escape(AB.tx(cfg)["k"][r["kind"]])}</div>' for n, r in away) or f'<div class="muted">{t["nobody"]}</div>')
             + f'<div style="margin-top:10px"><a href="/m/books/people">{t["cards"]} →</a></div></div>')
    rows = "".join(f'<div class="lvr" data-box="{escape(b["id"], True)}"><b>{said([b["a"]]) if b["a"] == b["b"] else dmy(b["a"]) + " – " + dmy(b["b"])}</b> · {escape(b["text"])}<div class="muted">{escape(b["team"] or t["busy_all"])}</div><div style="margin-top:6px">{_btn("free", AB.tx(cfg)["rm"], extra=" data-ask")}</div><div class="er"></div></div>'
                   for b in sorted(S["busy"].values(), key=lambda b: b["a"]) if b["b"] >= today)
    opts = f'<option value="">{t["busy_all"]}</option>' + "".join(f'<option value="{escape(x, True)}">{escape(x)}</option>' for x in crews(cfg))
    H.append(f'<h2>{t["busy"]}</h2><div class="card"><div class="muted">{escape(t["busy_h"])}</div>{rows}<details data-box="busy"><summary>{t["busy_add"]}</summary><label>{t["busy_x"]}<input name="text" maxlength="80"></label>'
             f'<label>{t["busy_team"]}<select name="team">{opts}</select></label><div class="two"><label>{t["a"]}<input type="date" name="a" min="{today}"></label><label>{t["b"]}<input type="date" name="b" min="{today}"></label></div>'
             f'<div class="er"></div><div style="margin-top:10px">{_btn("busy", t["busy_add"])}</div></details></div>')
    return "".join(H)


def nav(cfg, u):
    """The tab: the manager — the requests of the team; everyone else — their own leave."""
    return "" if not can_ask(cfg, u) else "/m/leave/team" if u.get("manager") else "/m/leave"


def dash(cfg):
    """For the desk of the manager: how many requests wait. No names."""
    if not AB.enabled(cfg):
        return None
    n = len(open_asks(cfg))
    return {"wait": n, "text": f'{tx(cfg)["title"]}: {tx(cfg)["team"].lower()} — {n}'}


def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """/m/leave… — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json; charset=utf-8")
    if not can_ask(cfg, u) or (path == "/m/leave/team" and not u.get("manager")) or path not in PATHS + ("/m/leave/api",):
        return h._send(404, "not found", "text/plain")
    if tunnel and not pk.enabled(u["id"]):                     # from outside — only with sign-in protection
        return h._send(200, TC.lock_page(cfg, shell)) if method == "GET" and path in PATHS else TC.locked(h, method)
    t = tx(cfg)
    if path == "/m/leave/api":
        if method != "POST" or not h.headers.get("X-Floktron-Key"):
            return h._send(403, "forbidden", "text/plain")
        if str(h.headers.get("Sec-Fetch-Site") or "").lower() in ("cross-site", "same-site") or not TC._origin_ok(h):
            return J(403, {"ok": False, "err": AB.tx(cfg)["e_site"]})
        if not AB._limit(u["id"]):
            return J(429, {"ok": False, "err": AB.tx(cfg)["e_many"]})
        try:
            d = json.loads(h._body(4000) or "{}")
        except ValueError:
            d = None
        err = act(cfg, u, d) if isinstance(d, dict) else AB.tx(cfg)["fail"]
        return J(400, {"ok": False, "err": err}) if err else J(200, {"ok": True})
    if method != "GET":
        return h._send(405, "method not allowed", "text/plain")
    inner, data = (page_team(cfg, u), None) if path == "/m/leave/team" else page_me(cfg, u)
    nonce = secrets.token_urlsafe(12)
    words = dict({k: t[k] for k in ("sure", "n0", "n1", "sum", "approve", "wd", "mon")}, part=t["approve_part"], fail=AB.tx(cfg)["fail"], offline=AB.tx(cfg)["offline"])
    js = JS % (TC._js(u["key"]), TC._js(words), TC._js(data))
    csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"
    return h._send(200, shell(cfg, t["title"], f'<div class="lv">{inner}</div><script nonce="{nonce}">{js}</script>', f"<style>{CSS}</style>"), extra={"Content-Security-Policy": csp})
