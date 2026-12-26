# -*- coding: utf-8 -*-
"""FLOKTRON · absences.py — «🗓 People: leave and sick days» for the accountant (/m/books/people, docs/ABSENCES.md).

The chief accountant or the manager writes down three kinds of days: paid leave, sick leave, unpaid leave — a person and
two dates. The page shows the month and the balance of leave; the month pack (scripts/books_pack.py) gets the sheets
«People» (hours and days of every person) and «Absences».
Sick leave: only the dates. No diagnosis, no number and no picture of the sick-leave certificate, no free text at all.
The balance: the accountant gives the balance on a day (from their own program); from that day FLOKTRON adds the yearly
norm day by day and takes off the leave written down here. It is an estimate for planning; the accountant's program
decides. Rules of the country: scripts/country_rules.py; no rules for the country — no balance.
Requests of the people themselves («🏖 Leave», /m/leave) — scripts/leave.py; the card of one person — scripts/person_card.py.
Every step is a line in data/absences.jsonl (append-only, encrypted like the hours); a mistake is taken off by a new line.
Who: the chief accountant (accountant: true without acc_level: 1) and the manager. Nobody else, an assistant neither.
What it does not do: no amounts, rates or taxes, no pay, nothing is sent to anyone. Off by default: absences.enabled.
Network: none."""
import datetime
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import at_rest  # noqa: E402
import calendar_days as CD  # noqa: E402
import channels as C  # noqa: E402
import country_rules as CR  # noqa: E402
import invoices_page as IP  # noqa: E402
import journal as JN  # noqa: E402

KINDS = ("leave", "sick", "unpaid", "trip")      # trip — a business trip: the person works, but is not on the site
MAX_LEN = 400                          # the longest record, days
BACK, AHEAD = 3 * 366, 400             # how far from today a record may begin / end
PER_HOUR = 200
_L = threading.RLock()
_HITS = {}

TX = {
    "en": dict(title="🗓 People: leave and sick days", back="← Accounting", tile="Leave and sick days", prev="← earlier", next="later →",
               k=dict(leave="🏖 Leave", sick="🤒 Sick leave", unpaid="⏸ Unpaid leave", trip="🧳 Business trip"),
               n_all="people", n_off="on leave today", n_sick="sick today", n_ask="requests wait", left_s="leave left: {n} d.", find="Find a person", month="Records of the month",
               add="Add days", who="Person", choose="— choose —", kind="What", a="First day", b="Last day",
               b_hint="Sick leave not closed yet — leave the last day empty.", save="Save",
               xl="⬇ Hours and days of the month, Excel", none="Nothing in this month.", days="{n} d.", ld="leave days: {n}", wd="working days (Mon–Fri): {n}", open="not closed", rm="Take off", sure="Take off?", end="Close with this day",
               bal="Balance of leave", bal_none="No balance given yet. Take it from your accounting program and enter it below.",
               bal_line="{n} days on {d}", bal_from="given: {n} on {d} · {y} days a year", bal_set="Give a balance", on="On the morning of", left="Days left", norm="Days a year",
               much="more than a year's leave is not used", unp="unpaid leave in {y}: {n} days — over {m} it changes the right to leave, check by hand",
               rule="Latvia: at least {n} calendar days a year, public holidays are not counted. Rules checked {d}. An estimate — your accounting program decides.",
               norule="The rules of this country are not in FLOKTRON yet: the dates are kept, the balance is not calculated.",
               priv="Sick leave: only the dates. Do not enter a diagnosis or the number of the certificate anywhere.",
               lost="Some records cannot be opened (the data key is not here). Nothing can be written until the key is back: docs/DATA_AT_REST.md.",
               e_who="Choose a person.", e_kind="Choose what it is.", e_day="Check the dates.", e_open="Only sick leave may have no last day.", e_future="Sick leave cannot begin in the future.",
               e_over="This person already has days in these dates: {x}.", e_num="Check the number of days.", e_norm="Not less than {n} days a year.", e_gone="There is no such record any more.",
               e_rule="The balance is not calculated for this country.", e_many="Too many steps within an hour — try later.", e_site="Not saved: it was not sent from the FLOKTRON page. Refresh the page.",
               fail="Did not work", offline="No connection"),
    "ru": dict(title="🗓 Люди: отпуск и больничные", back="← Бухгалтерия", tile="Отпуска и больничные", prev="← раньше", next="позже →",
               k=dict(leave="🏖 Отпуск", sick="🤒 Больничный", unpaid="⏸ Отпуск без оплаты", trip="🧳 Командировка"),
               n_all="людей", n_off="в отпуске сегодня", n_sick="болеют сегодня", n_ask="заявок ждут", left_s="отпуск: {n} дн.", find="Найти человека", month="Записи за месяц",
               add="Добавить дни", who="Человек", choose="— выберите —", kind="Что", a="Первый день", b="Последний день",
               b_hint="Больничный ещё не закрыт — оставьте последний день пустым.", save="Сохранить",
               xl="⬇ Часы и дни за месяц, Excel", none="В этом месяце записей нет.", days="{n} дн.", ld="дней отпуска: {n}", wd="рабочих дней (пн–пт): {n}", open="не закрыт", rm="Убрать", sure="Точно убрать?", end="Закрыть этим днём",
               bal="Остаток отпуска", bal_none="Остаток ещё не задан. Возьмите его из своей бухгалтерской программы и внесите ниже.",
               bal_line="{n} дн. на {d}", bal_from="задано: {n} на {d} · {y} дн. в год", bal_set="Задать остаток", on="На утро дня", left="Осталось дней", norm="Дней в год",
               much="не использовано больше годового отпуска", unp="отпуск без оплаты в {y}: {n} дн. — больше {m} меняет право на отпуск, проверьте вручную",
               rule="Латвия: не меньше {n} календарных дней в год, праздничные дни не считаются. Правила проверены {d}. Это оценка, решает ваша бухгалтерская программа.",
               norule="Правил этой страны в FLOKTRON пока нет: даты сохраняются, остаток не считается.",
               priv="Больничный — только даты. Диагноз и номер больничного листа нигде не вносите.",
               lost="Часть записей не открывается (нет ключа данных). Пока ключ не вернётся, записать ничего нельзя: docs/DATA_AT_REST.md.",
               e_who="Выберите человека.", e_kind="Выберите, что это.", e_day="Проверьте даты.", e_open="Без последнего дня может быть только больничный.", e_future="Больничный не может начаться в будущем.",
               e_over="У этого человека на эти даты уже есть запись: {x}.", e_num="Проверьте число дней.", e_norm="Не меньше {n} дней в год.", e_gone="Такой записи уже нет.",
               e_rule="Для этой страны остаток не считается.", e_many="Слишком много действий за час — попробуйте позже.", e_site="Не сохранено: отправлено не со страницы FLOKTRON. Обновите страницу.",
               fail="Не получилось", offline="Нет связи"),
    "lv": dict(title="🗓 Cilvēki: atvaļinājumi un slimības lapas", back="← Grāmatvedība", tile="Atvaļinājumi un slimības lapas", prev="← agrāk", next="vēlāk →",
               k=dict(leave="🏖 Atvaļinājums", sick="🤒 Darbnespēja", unpaid="⏸ Atvaļinājums bez algas", trip="🧳 Komandējums"),
               n_all="cilvēki", n_off="šodien atvaļinājumā", n_sick="šodien slimo", n_ask="pieteikumi gaida", left_s="atvaļinājums: {n} d.", find="Atrast cilvēku", month="Mēneša ieraksti",
               add="Pievienot dienas", who="Cilvēks", choose="— izvēlieties —", kind="Kas", a="Pirmā diena", b="Pēdējā diena",
               b_hint="Darbnespēja vēl nav noslēgta — pēdējo dienu atstājiet tukšu.", save="Saglabāt",
               xl="⬇ Mēneša stundas un dienas, Excel", none="Šajā mēnesī ierakstu nav.", days="{n} d.", ld="atvaļinājuma dienas: {n}", wd="darba dienas (P–Pk): {n}", open="nav noslēgta", rm="Noņemt", sure="Tiešām noņemt?", end="Noslēgt ar šo dienu",
               bal="Atvaļinājuma atlikums", bal_none="Atlikums vēl nav norādīts. Paņemiet to no savas grāmatvedības programmas un ievadiet zemāk.",
               bal_line="{n} d. uz {d}", bal_from="norādīts: {n} uz {d} · {y} d. gadā", bal_set="Norādīt atlikumu", on="Uz dienas rītu", left="Atlikušas dienas", norm="Dienas gadā",
               much="nav izmantots vairāk nekā gada atvaļinājums", unp="atvaļinājums bez algas {y}. gadā: {n} d. — virs {m} tas maina tiesības uz atvaļinājumu, pārbaudiet pats",
               rule="Latvija: vismaz {n} kalendārās dienas gadā, svētku dienas neskaita. Noteikumi pārbaudīti {d}. Tas ir aptuvens aprēķins, lemj jūsu grāmatvedības programma.",
               norule="Šīs valsts noteikumu FLOKTRON vēl nav: datumi tiek saglabāti, atlikums netiek rēķināts.",
               priv="Darbnespēja — tikai datumi. Diagnozi un darbnespējas lapas numuru nekur neievadiet.",
               lost="Daļu ierakstu nevar atvērt (nav datu atslēgas). Kamēr atslēga nav atgriezta, neko nevar ierakstīt: docs/DATA_AT_REST.md.",
               e_who="Izvēlieties cilvēku.", e_kind="Izvēlieties, kas tas ir.", e_day="Pārbaudiet datumus.", e_open="Bez pēdējās dienas var būt tikai darbnespēja.", e_future="Darbnespēja nevar sākties nākotnē.",
               e_over="Šim cilvēkam šajos datumos jau ir ieraksts: {x}.", e_num="Pārbaudiet dienu skaitu.", e_norm="Ne mazāk kā {n} dienas gadā.", e_gone="Tāda ieraksta vairs nav.",
               e_rule="Šai valstij atlikums netiek rēķināts.", e_many="Pārāk daudz darbību stundā — mēģiniet vēlāk.", e_site="Nav saglabāts: nav sūtīts no FLOKTRON lapas. Atsvaidziniet lapu.",
               fail="Neizdevās", offline="Nav savienojuma"),
}
# the workbook: (en, lv, ru), as in books_pack
W = {
    "s_ppl": ("People", "Cilvēki", "Люди"), "s_abs": ("Absences", "Prombūtne", "Отсутствия"),
    "h_ppl": (("Person", "Days worked", "Hours", "Over the daily norm, h (by day)", "Night, h", "Weekend/holiday, h", "Days without end mark", "Leave days", "Sick leave, calendar days", "Unpaid leave, calendar days", "Balance of leave at the end (estimate)"),
              ("Cilvēks", "Nostrādātas dienas", "Stundas", "Virs dienas normas, st. (pa dienām)", "Naktī, st.", "Brīvdienās/svētkos, st.", "Dienas bez beigu atzīmes", "Atvaļinājuma dienas", "Darbnespēja, kalendārās dienas", "Bez algas, kalendārās dienas", "Atvaļinājuma atlikums perioda beigās (aptuveni)"),
              ("Человек", "Отработано дней", "Часы", "Сверх нормы дня, ч (по дням)", "Ночью, ч", "Выходные/праздники, ч", "Дней без отметки ухода", "Дни отпуска", "Больничный, календарных дней", "Без оплаты, календарных дней", "Остаток отпуска на конец (оценка)")),
    "h_abs": (("Person", "What", "First day", "Last day", "Calendar days in the period", "Leave days in the period", "Working days (Mon–Fri) in the period", "Note"),
              ("Cilvēks", "Kas", "Pirmā diena", "Pēdējā diena", "Kalendārās dienas periodā", "Atvaļinājuma dienas periodā", "Darba dienas (P–Pk) periodā", "Piezīme"),
              ("Человек", "Что", "Первый день", "Последний день", "Календарных дней в периоде", "Дней отпуска в периоде", "Рабочих дней (пн–пт) в периоде", "Примечание")),
    "k_leave": ("Leave", "Atvaļinājums", "Отпуск"), "k_sick": ("Sick leave", "Darbnespēja", "Больничный"), "k_unpaid": ("Unpaid leave", "Atvaļinājums bez algas", "Отпуск без оплаты"), "k_trip": ("Business trip", "Komandējums", "Командировка"),
    "open": ("not closed, counted to {d}", "nav noslēgta, skaitīts līdz {d}", "не закрыт, посчитан по {d}"),
    "n_wk": ("Hours are taken from «🗓 Week»: lunch is taken off, extra hours are added.",
             "Stundas ņemtas no «🗓 Nedēļa»: pusdienas atskaitītas, papildu stundas pieskaitītas.",
             "Часы взяты из «🗓 Недели»: обед вычтен, дополнительные часы прибавлены."),
    "n_ot": ("Hours over the daily norm are counted day by day. For summed working time the accountant counts overtime for the whole reference period.",
             "Stundas virs dienas normas skaitītas pa dienām. Summētajam darba laikam virsstundas par visu pārskata periodu aprēķina grāmatvedis.",
             "Часы сверх нормы посчитаны по дням. При суммированном учёте сверхурочные за весь отчётный период считает бухгалтер."),
    "n_hol": ("Work on a public holiday is in «Weekend/holiday» only for days listed in worktime.holidays.",
              "Darbs svētku dienā ailē «Brīvdienās/svētkos» ir tikai dienām, kas norādītas worktime.holidays.",
              "Работа в праздник попадает в «Выходные/праздники» только для дней из worktime.holidays."),
    "n_est": ("The balance of leave is an estimate: the balance given by the accountant, plus the yearly norm day by day, minus the leave written down here.",
              "Atvaļinājuma atlikums ir aptuvens: grāmatveža norādītais atlikums, plus gada norma pa dienām, mīnus šeit ierakstītais atvaļinājums.",
              "Остаток отпуска — оценка: остаток, который задал бухгалтер, плюс годовая норма по дням, минус записанный здесь отпуск."),
}
LANGS = ("en", "lv", "ru")


def w(k, L):
    return W[k][LANGS.index(L)]


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def enabled(cfg):
    return (cfg.get("absences") or {}).get("enabled") is True


def can(cfg, u):
    """The chief accountant and the manager, when the module is on. Checked on every request."""
    return enabled(cfg) and IP.can(u) and IP.level(u) == 2


def path(cfg):
    return os.path.join(C.data_dir(cfg), "absences.jsonl")


def _day(s):
    s = str(s or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return None
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        return None


def _dmy(d):
    return f"{d:%d.%m.%Y}"


def num(n, lang="en"):
    s = f"{n:.1f}"
    s = s[:-2] if s.endswith(".0") else s
    return s if lang == "en" else s.replace(".", ",")


# ---------------------------------------------------------------- the log
def ops(cfg):
    """→ (every step of the log in its order, how many lines cannot be opened)."""
    out, bad = [], 0
    try:
        with open(path(cfg), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return out, 0
    for ln in lines:
        if not ln.strip():
            continue
        try:
            j = json.loads(at_rest.line_in(ln) or "")
        except ValueError:
            bad += 1
            continue
        if isinstance(j, dict):
            out.append(j)
    return out, bad


def load(cfg, log=None):
    """→ (records {id: {id, pid, name, kind, a, b or None}}, balances {pid: {date, days, norm}}, lines that cannot be opened)."""
    recs, bal = {}, {}
    L, bad = log if log is not None else ops(cfg)
    for j in L:
        op = j.get("op")
        if op == "ans":                                         # an approved request (scripts/leave.py): one line answers and writes the days
            for x in j.get("recs") or []:
                recs[str(x["id"])] = {"id": str(x["id"]), "pid": str(j["pid"]), "name": str(j.get("name") or j["pid"]), "kind": x["kind"], "a": _day(x["a"]), "b": _day(x["b"])}
        elif op == "add" and j.get("kind") in KINDS and _day(j.get("a")):
            recs[str(j["id"])] = {"id": str(j["id"]), "pid": str(j["pid"]), "name": str(j.get("name") or j["pid"]), "kind": j["kind"], "a": _day(j["a"]), "b": _day(j.get("b"))}
        elif op == "end" and str(j.get("id")) in recs:
            recs[str(j["id"])]["b"] = _day(j.get("b"))
        elif op == "off":
            recs.pop(str(j.get("id")), None)
        elif op == "bal" and _day(j.get("date")):
            bal[str(j["pid"])] = {"date": _day(j["date"]), "days": float(j["days"]), "norm": int(j["norm"]), "part": bool(j.get("part")), "name": str(j.get("name") or j["pid"])}
    return recs, bal, bad


def starts(cfg, log=None):
    """{pid: {"date": first working day, "trial": last day of the probation period or None}} — given by the accountant."""
    out = {}
    for j in (log if log is not None else ops(cfg))[0]:
        if j.get("op") == "start" and _day(j.get("date")):
            out[str(j["pid"])] = {"date": _day(j["date"]), "trial": _day(j.get("trial")), "name": str(j.get("name") or j["pid"])}
    return out


def start_ok(day, today=None):
    return bool(day) and (day - (today or datetime.date.today())).days <= 92 and day.year >= 1960


def base(cfg, pid, bal, st, today):
    """What the balance is counted from: the balance given by the accountant, else — for whoever began within a year — the
    first working day with 0 days. Longer ago FLOKTRON does not know what was used before: None."""
    rules, s = CR.of(cfg), st.get(pid)
    if bal.get(pid) or not rules or not s or not 0 <= (today - s["date"]).days <= 366:
        return bal.get(pid)
    return {"date": s["date"], "days": 0.0, "norm": rules["leave_days"], "name": s["name"], "auto": True}


def _append(cfg, by, rec):
    rec = dict(rec, ts=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), by=by)
    os.makedirs(C.data_dir(cfg), exist_ok=True)
    fd = os.open(path(cfg), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(at_rest.line_out(json.dumps(rec, ensure_ascii=False)) + "\n")


def _limit(pid):
    now = time.time()
    h = [t for t in _HITS.get(pid, []) if now - t < 3600]
    _HITS[pid] = h + ([now] if len(h) < PER_HOUR else [])
    return len(h) < PER_HOUR


def act(cfg, by, d, today=None):
    """One step of the chief accountant or the manager → "" or the text of the refusal. The journal of actions gets a
    line without the name and without the kind of days (it is not encrypted)."""
    t, today = tx(cfg), today or datetime.date.today()
    op, P, rules = d.get("op"), C.people(cfg), CR.of(cfg)
    with _L:
        recs, _, bad = load(cfg)
        if bad or at_rest.state() == "lost":                    # never a plain line next to encrypted ones, never a half list
            return t["lost"]
        if op == "add":
            pid, kind, a = str(d.get("pid") or ""), d.get("kind"), _day(d.get("a"))
            b = _day(d.get("b")) if d.get("b") else None
            if pid not in P:
                return t["e_who"]
            if kind not in KINDS:
                return t["e_kind"]
            if not a or (d.get("b") and not b):
                return t["e_day"]
            if b is None and kind != "sick":
                return t["e_open"]
            if kind == "sick" and a > today:
                return t["e_future"]
            if (today - a).days > BACK or ((b or a) - today).days > AHEAD or (b and not 0 <= (b - a).days < MAX_LEN):
                return t["e_day"]
            err = _overlap(cfg, recs, pid, a, b)
            if err:
                return err
            rid = "A-" + secrets.token_hex(4)
            _append(cfg, by, {"op": "add", "id": rid, "pid": pid, "name": P[pid]["name"], "kind": kind, "a": a.isoformat(), "b": b.isoformat() if b else ""})
        elif op == "end":
            r, b = recs.get(str(d.get("id"))), _day(d.get("b"))
            if not r or r["b"]:
                return t["e_gone"]
            if not b or not 0 <= (b - r["a"]).days < MAX_LEN or (b - today).days > AHEAD:
                return t["e_day"]
            err = _overlap(cfg, recs, r["pid"], r["a"], b, r["id"])
            if err:
                return err
            rid = r["id"]
            _append(cfg, by, {"op": "end", "id": rid, "b": b.isoformat()})
        elif op == "off":
            rid = str(d.get("id"))
            if rid not in recs:
                return t["e_gone"]
            _append(cfg, by, {"op": "off", "id": rid})
        elif op == "bal":
            pid, day, rid = str(d.get("pid") or ""), _day(d.get("date")), "balance"
            if not rules:
                return t["e_rule"]
            if pid not in P:
                return t["e_who"]
            if not day or day > today or (today - day).days > BACK:
                return t["e_day"]
            m = re.fullmatch(r"-?\d{1,3}(?:[.,]\d{1,2})?", str(d.get("days") or "").strip())
            n = re.fullmatch(r"\d{1,2}", str(d.get("norm") or rules["leave_days"]).strip())
            if not m or not n:
                return t["e_num"]
            if int(n.group(0)) < rules["leave_days"]:
                return t["e_norm"].format(n=rules["leave_days"])
            _append(cfg, by, {"op": "bal", "pid": pid, "name": P[pid]["name"], "date": day.isoformat(), "days": float(m.group(0).replace(",", ".")), "norm": int(n.group(0)), "part": str(d.get("part") or "") == "1"})
        elif op == "start":
            pid, day, trial, rid = str(d.get("pid") or ""), _day(d.get("date")), _day(d.get("trial")) if d.get("trial") else None, "start"
            if pid not in P:
                return t["e_who"]
            if not start_ok(day, today) or (d.get("trial") and not (trial and 0 <= (trial - day).days <= 184)):
                return t["e_day"]
            _append(cfg, by, {"op": "start", "pid": pid, "name": P[pid]["name"], "date": day.isoformat(), "trial": trial.isoformat() if trial else ""})
        else:
            return t["fail"]
    JN.write(cfg, by, "days", {"add": "+ ", "end": "= ", "off": "− ", "bal": "", "start": ""}[op] + rid)
    return ""


def _overlap(cfg, recs, pid, a, b, but=""):
    """Days of one person never lie over each other: a sick leave inside a leave — shorten the leave first."""
    t = tx(cfg)
    far = datetime.date.max
    for r in recs.values():
        if r["pid"] == pid and r["id"] != but and r["a"] <= (b or far) and a <= (r["b"] or far):
            return t["e_over"].format(x=f'{t["k"][r["kind"]]} {_dmy(r["a"])} – {_dmy(r["b"]) if r["b"] else t["open"]}')
    return ""


# ---------------------------------------------------------------- counting
def clip(r, a, b, today):
    """The part of a record inside a…b → (first, last) or None. A sick leave that is not closed counts to today."""
    x, y = max(r["a"], a), min(r["b"] or max(today, r["a"]), b)
    return (x, y) if x <= y else None


def count(cfg, r, a, b, today):
    """→ {cal, leave (None without rules or for another kind), work} of a record inside a…b, or None."""
    c = clip(r, a, b, today)
    if not c:
        return None
    return {"cal": (c[1] - c[0]).days + 1, "leave": CR.leave_days(CR.of(cfg), *c) if r["kind"] == "leave" else None, "work": sum(CD.is_working(d, cfg) for d in CR.span(*c))}


def balance(cfg, start, recs, day):
    """Leave left at the end of `day`, or None (no rules, no balance given, a day before it). An estimate."""
    rules = CR.of(cfg)
    if not rules or not start or day < start["date"]:
        return None
    left = start["days"] + start["norm"] * ((day - start["date"]).days + 1) / 365
    for r in recs:
        c = clip(r, start["date"], day, day) if r["kind"] == "leave" else None
        if c:
            left -= CR.leave_days(rules, *c)
    return round(left, 1)


def unpaid_over(cfg, recs, year, today):
    """Unpaid days of a calendar year when they are over what still gives the right to leave, else 0."""
    rules = CR.of(cfg)
    n = sum((count(cfg, r, datetime.date(year, 1, 1), datetime.date(year, 12, 31), today) or {"cal": 0})["cal"] for r in recs if r["kind"] == "unpaid")
    return n if rules and n > rules["unpaid_free"] else 0


def week_hours(cfg, pid, a, b, L=None, D=None):
    """The hours of a person by weeks inside a…b, as they are approved in «🗓 Week»: lunch taken off, extra hours added.
    → [{wk, days, m, status, notes}] or None when weeks are not kept for this person."""
    import week as WK
    if not WK.enabled(cfg) or pid not in WK.people(cfg):
        return None
    out, wk, L, D = [], WK.monday(a), WK.read(cfg) if L is None else L, WK.all_days(cfg) if D is None else D
    while wk <= b:
        r = WK.week(cfg, pid, wk, L=L, D=D)
        rows = [x for x in r["rows"] if a.isoformat() <= x["date"] <= b.isoformat() and not x.get("twin_of")]
        extra = [x for x in r["bonus"] if a.isoformat() <= x["date"] <= b.isoformat()]
        if rows or extra:
            out.append({"wk": wk, "days": len({x["date"] for x in rows if not x["held"] and x["word"] != "no"}), "m": sum(x["net"] for x in rows) + sum(x["min"] for x in extra), "status": r["status"], "noend": sum(x["state"] == "noend" or bool(x["held"]) for x in rows),
                        "notes": [(x["date"], x["note"]) for x in rows if x["note"]]})
        wk += datetime.timedelta(days=7)
    return out


# ---------------------------------------------------------------- the workbook
def sheets(cfg, data, a, b, L="en", today=None, only=None):
    """[(sheet name, rows, widths)] for the month pack: «People» and «Absences». [] when the module is off. only — one person."""
    if not enabled(cfg):
        return []
    import week as WK
    import worktime as WT
    today = today or datetime.date.today()
    log = ops(cfg)
    recs, bal, bad = load(cfg, log)
    st = starts(cfg, log)
    bal = {pid: x for pid in set(bal) | set(st) for x in [base(cfg, pid, bal, st, today)] if x}
    P, by = C.people(cfg), {}
    for r in recs.values():
        by.setdefault(r["pid"], []).append(r)
    rows = {}                                  # key → [name, hours of worktime, pid]
    if (cfg.get("worktime") or {}).get("enabled"):
        ids = {u["worktime_who"]: pid for pid, u in P.items()}
        ids.update({pid: pid for pid in P})
        names = {WT.person_key(u["name"]): pid for pid, u in P.items()}
        for who, x in WT.totals(cfg, a.isoformat(), b.isoformat(), data)[2].items():
            pid = ids.get(who) or names.get(WT.person_key(x["name"]))
            o = rows.setdefault(pid or "wt:" + who, [P[pid]["name"] if pid else x["name"], dict.fromkeys(("days", "m", "over", "night", "wk", "noend"), 0), pid])
            for k in o[1]:
                o[1][k] += x[k]
            o[1]["noend"] += x["held"]         # a shift without its real end (or a decision) counts nothing yet: named with the days without an end mark
        if WK.enabled(cfg):                    # the week is what was approved and paid: lunch taken off, extra hours added
            wl, wd = WK.read(cfg), WK.all_days(cfg)
            for pid in WK.people(cfg):
                h = week_hours(cfg, pid, a, b, wl, wd)
                if h:
                    o = rows.setdefault(pid, [P[pid]["name"], dict.fromkeys(("days", "m", "over", "night", "wk", "noend"), 0), pid])
                    o[1]["m"] = sum(x["m"] for x in h)
    for pid in set(by) | set(bal):
        if pid in bal or any(clip(r, a, b, today) for r in by[pid]):
            nm = (P.get(pid) or bal.get(pid) or by[pid][-1])["name"]
            rows.setdefault(pid, [nm, None, pid])
    blank = lambda v: "" if v is None else v  # noqa: E731
    if only is not None:
        rows = {k: v for k, v in rows.items() if v[2] == only}
    ppl, ab = [list(w("h_ppl", L))], [list(w("h_abs", L))]
    for nm, h, pid in sorted(rows.values(), key=lambda x: x[0].casefold()):
        mine, s = sorted(by.get(pid, []), key=lambda r: r["a"]), {k: 0 for k in KINDS}
        for r in mine:
            c = count(cfg, r, a, b, today)
            if not c:
                continue
            s[r["kind"]] = None if (r["kind"] == "leave" and c["leave"] is None) or s[r["kind"]] is None else s[r["kind"]] + (c["leave"] if r["kind"] == "leave" else c["cal"])
            ab.append([nm, w("k_" + r["kind"], L), _dmy(r["a"]), _dmy(r["b"]) if r["b"] else "", c["cal"], blank(c["leave"]), c["work"], "" if r["b"] else w("open", L).format(d=_dmy(min(b, today)))])
        hrs = [h["days"]] + [WT.hdec(h[k]) for k in ("m", "over", "night", "wk")] + [h["noend"]] if h else [""] * 6
        ppl.append([nm] + hrs + [blank(s["leave"]), s["sick"], s["unpaid"], blank(balance(cfg, bal.get(pid), mine, b))])
    ppl += [[]] + ([[w("n_wk", L)]] if WK.enabled(cfg) else []) + [[w("n_ot", L)], [w("n_hol", L)], [w("n_est", L)]]
    if bad:
        ab.append([TX[L]["lost"]])
    return [(w("s_ppl", L), ppl, (28, 12, 10, 20, 10, 18, 16, 14, 18, 18, 22)), (w("s_abs", L), ab, (28, 24, 13, 13, 18, 18, 20, 30))]


# ---------------------------------------------------------------- the page
CSS = (".ab label{display:block;margin:10px 0 0;font-size:13px;color:var(--mut)}.ab select,.ab input{width:100%;box-sizing:border-box;margin-top:4px;font-size:16px;font-family:inherit;padding:9px 8px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink)}.ab .two{display:grid;grid-template-columns:1fr 1fr;gap:10px}.ab .two label{min-width:0}.ab input{min-width:0}"
       ".ab .er{color:#C53030;margin-top:8px;font-weight:600}@media (prefers-color-scheme:dark){.ab .er{color:#FC8181}}.abr{padding:10px 0;border-bottom:1px solid var(--line)}.abr:last-child{border-bottom:0}"
       ".abr .rm{width:auto;background:none;border:1px solid var(--line);border-radius:10px;padding:7px 12px;font-size:14px;color:var(--ink)}.abr .rm[data-sure]{color:#C53030;border-color:#C53030}"
       ".abr .ac{display:flex;gap:8px;align-items:center;margin-top:6px;flex-wrap:wrap}.abr .ac input{width:auto}"
       ".abt{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:10px 0}.abt div{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;font-size:14px}.abt b{display:block;font-size:24px;line-height:1.2}"
       ".abp{display:flex;justify-content:space-between;gap:10px;align-items:center;min-height:44px;padding:8px 0;border-top:1px solid var(--line);color:var(--ink);text-decoration:none}.abp .muted{text-align:right}.abp[hidden]{display:none}"
       ".abm{display:flex;justify-content:space-between;align-items:center;gap:8px}")
JS = """(function(K,T){function go(d,b,e){b.disabled=true;e.textContent='';
fetch('/m/books/people/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)})
.then(function(r){return r.json()}).then(function(r){if(r.ok)location.reload();else{b.disabled=false;e.textContent=r.err||T.fail}}).catch(function(){b.disabled=false;e.textContent=T.offline})}
document.querySelectorAll('[data-op]').forEach(function(b){b.addEventListener('click',function(){var x=b.closest('[data-box]'),e=x.querySelector('.er'),d={op:b.getAttribute('data-op'),id:x.getAttribute('data-box')};
if(d.op==='off'&&!b.getAttribute('data-sure')){b.setAttribute('data-sure','1');b.textContent=T.sure;return}
x.querySelectorAll('[name]').forEach(function(i){d[i.name]=i.value});go(d,b,e)})});
var q=document.getElementById('abq');if(q)q.addEventListener('input',function(){var v=q.value.trim().toLowerCase();document.querySelectorAll('.abp').forEach(function(a){a.hidden=a.getAttribute('data-n').indexOf(v)<0})})})(%s,%s);"""


def _ym(v, today):
    m = re.fullmatch(r"(20\d{2})-(0[1-9]|1[0-2])", str(v or ""))
    return datetime.date(int(m.group(1)), int(m.group(2)), 1) if m else today.replace(day=1)


def page(cfg, u, ym="", today=None):
    """Everybody at a glance: tiles, then the people — each opens their own card (scripts/person_card.py); the records of
    the month are folded."""
    import leave as LV
    t, L = tx(cfg), C.lang_of(cfg)
    today = today or datetime.date.today()
    a = _ym(ym, today)
    nxt = (a + datetime.timedelta(days=32)).replace(day=1)
    prv, b = (a - datetime.timedelta(days=1)).replace(day=1), nxt - datetime.timedelta(days=1)
    log = ops(cfg)
    recs, bal, bad = load(cfg, log)
    st, asks, P = starts(cfg, log), LV.open_asks(cfg, log), C.people(cfg)
    name = lambda r, pid: (P.get(pid) or r)["name"]  # noqa: E731
    now = {r["pid"]: r["kind"] for r in recs.values() if clip(r, today, today, today)}
    H = [f'<div class="muted"><a href="/m/books">{t["back"]}</a> · {escape(u["name"])}</div>']
    if bad or at_rest.state() == "lost":
        H.append(f'<div class="card">⚠️ {escape(t["lost"])}</div>')
    H.append('<div class="abt">' + "".join(f"<div><b>{n}</b>{escape(x)}</div>" for n, x in (
        (len(P), t["n_all"]), (sum(k in ("leave", "unpaid") for k in now.values()), t["n_off"]), (sum(k == "sick" for k in now.values()), t["n_sick"]), (len(asks), t["n_ask"]))) + "</div>")
    ppl = []
    for pid, x in sorted(P.items(), key=lambda z: z[1]["name"].casefold()):
        left = balance(cfg, base(cfg, pid, bal, st, today), [r for r in recs.values() if r["pid"] == pid], today)
        bits = ([t["k"][now[pid]]] if pid in now else []) + ([t["left_s"].format(n=num(left, L))] if left is not None else [])
        ppl.append(f'<a class="abp" data-n="{escape(x["name"].casefold(), True)}" href="/m/books/person?pid={urllib.parse.quote(pid)}&amp;m={a:%Y-%m}"><b>{escape(x["name"])}</b><span class="muted">{escape(" · ".join(bits))}</span></a>')
    H.append(f'<div class="card"><label style="margin-top:0">{t["find"]}<input id="abq" type="search" autocomplete="off"></label>{"".join(ppl)}</div>')
    rows = []
    for r in sorted(recs.values(), key=lambda r: (r["a"], name(r, r["pid"]))):
        if count(cfg, r, a, b, today):
            rows.append(rec_html(cfg, r, a, b, today, name(r, r["pid"])))
    H.append(f'<details class="card"{" open" if ym else ""}><summary><b>{t["month"]} · {a:%m.%Y}</b></summary><div class="abm"><a href="/m/books/people?m={prv:%Y-%m}">{t["prev"]}</a><b>{a:%m.%Y}</b><a href="/m/books/people?m={nxt:%Y-%m}">{t["next"]}</a></div>'
             + ("".join(rows) or f'<div class="muted" style="margin-top:8px">{t["none"]}</div>')
             + f'<div style="margin-top:12px"><a class="b p" style="display:block;text-align:center;text-decoration:none" href="/m/books/people/people.xlsx?m={a:%Y-%m}">{escape(t["xl"])}</a></div></details>')
    return f'<style>{CSS}</style><div class="ab">{"".join(H)}</div>'


def rec_html(cfg, r, a, b, today, name=""):
    """One record with «Take off» (and «Close with this day» for an open sick leave)."""
    t, c = tx(cfg), count(cfg, r, a, b, today)
    what = [t["days"].format(n=c["cal"])] + ([t["ld"].format(n=c["leave"])] if c["leave"] is not None else []) + [t["wd"].format(n=c["work"])]
    end = "" if r["b"] else (f'<input type="date" name="b" value="{today}" min="{r["a"]}" aria-label="{escape(t["b"], True)}"><button type="button" class="b p" data-op="end">{escape(t["end"])}</button>')
    return (f'<div class="abr" data-box="{escape(r["id"], True)}"><b>{escape(name + " · " if name else "")}{escape(t["k"][r["kind"]])}</b><div>{_dmy(r["a"])} – {_dmy(r["b"]) if r["b"] else escape(t["open"])}</div>'
            f'<div class="muted">{escape(" · ".join(what))}</div><div class="ac">{end}<button type="button" class="rm" data-op="off">{escape(t["rm"])}</button></div><div class="er"></div></div>')


def person_xlsx(cfg, u, pid, a, b):
    """The month of one person as a file: hours, leave and sick days, receipts. Nothing else of the person's card."""
    import person_card as PCD
    L = C.lang_of(cfg) if C.lang_of(cfg) in LANGS else "en"
    return sheets(cfg, C.data_dir(cfg), a, b, L, only=pid) + PCD.receipt_sheet(cfg, u, pid, a, b, L)


def handle(h, cfg, u, method, path_, q, shell):
    """→ (code, body, ctype, extra) for /m/books/people, /m/books/people/api and the card /m/books/person."""
    import team_chat as TC
    if not can(cfg, u):
        return 404, "not found", "text/plain", {}
    t = tx(cfg)
    if path_ == "/m/books/people/api":
        J = lambda code, d: (code, json.dumps(d, ensure_ascii=False), "application/json; charset=utf-8", {})  # noqa: E731
        if method != "POST" or not h.headers.get("X-Floktron-Key"):
            return 403, "forbidden", "text/plain", {}
        if str(h.headers.get("Sec-Fetch-Site") or "").lower() in ("cross-site", "same-site") or not TC._origin_ok(h):
            return J(403, {"ok": False, "err": t["e_site"]})
        if not _limit(u["id"]):
            return J(429, {"ok": False, "err": t["e_many"]})
        try:
            d = json.loads(h._body(2000) or "{}")
        except ValueError:
            d = None
        err = act(cfg, u["id"], d) if isinstance(d, dict) else t["fail"]
        return J(400, {"ok": False, "err": err}) if err else J(200, {"ok": True})
    one = q.get("pid") if path_ in ("/m/books/person", "/m/books/people/people.xlsx") else None
    if (path_ == "/m/books/person" or one is not None) and one not in C.people(cfg) and one not in {r["pid"] for r in load(cfg)[0].values()}:
        return 404, "not found", "text/plain", {}
    if path_ not in ("/m/books/people", "/m/books/people/people.xlsx", "/m/books/person"):
        return 404, "not found", "text/plain", {}
    if method != "GET":
        return 405, "method not allowed", "text/plain", {}
    if path_.endswith(".xlsx"):                                  # the same two sheets as in the month pack, for any program of the accountant
        import books_pack as BP
        if not BP._limit(u["id"]):
            return 429, t["e_many"], "text/plain; charset=utf-8", {}
        a = _ym(q.get("m"), datetime.date.today())
        b = (a + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1)
        L = C.lang_of(cfg) if C.lang_of(cfg) in LANGS else "en"
        JN.write(cfg, u["id"], "xlsx", f"{a:%m.%Y}, {w('s_ppl', L)}, {L.upper()}")
        return (200, JN.book(person_xlsx(cfg, u, one, a, b) if one else sheets(cfg, C.data_dir(cfg), a, b, L)), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                {"Content-Disposition": f'attachment; filename="{"Person" if one else "People"}_{a:%Y-%m}.xlsx"'})
    nonce = secrets.token_urlsafe(12)
    js = JS % (TC._js(u.get("key") or ""), TC._js({k: t[k] for k in ("fail", "offline", "sure")}))
    csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"
    import person_card as PCD
    inner = PCD.page(cfg, u, one, q.get("m")) if one else page(cfg, u, q.get("m"))
    if one:
        js += PCD.JS % (TC._js(u.get("key") or ""), TC._js(t["fail"]))
    return 200, shell(cfg, t["title"], inner + f'<script nonce="{nonce}">{js}</script>'), "text/html; charset=utf-8", {"Content-Security-Policy": csp}
