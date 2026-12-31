# -*- coding: utf-8 -*-
"""FLOKTRON · week.py — «🗓 My week»: each member sees their own work week the way the manager sees it.

What a member sees on /m/week (their own page, the same data the manager sees):
  • every shift of the week from the work-time record (scripts/worktime.py): start, end, pause, worked hours;
  • a manager's correction of a day — what it is now and why (the original mark stays in the log);
  • the lunch break taken off by the contract (worktime.lunch_min after worktime.lunch_after_h hours without
    the member's own pause — off by default);
  • «➕ extra hours» a crew lead / the manager added for extra work, with the reason — a line of their own, never
    mixed into the worked hours;
  • the week: not submitted → «📤 submitted» (the member) → «✅ approved» / «↩ returned» (lead / manager);
    changed after approval → back to «waiting for a check»;
  • pay: an approved week «⏳ waiting for pay» → «💶 paid DD.MM» (the accountant or the manager ticks it).
    No amounts, rates or taxes are kept here: FLOKTRON is a time record, not a payroll;
  • «💬 explain a day»: the member's own note to a day (the road between sites, why 10 h instead of 8) — the lead sees it;
  • «📚 My year»: every week of the year stays — hours, what is approved, what is paid;
  • the open page refreshes its content by itself (every 20 s while it is visible and nothing is being typed) — no reload;
  • receipts are «🧾 Receipts» (scripts/receipts.py, docs/RECEIPTS.md) — this page keeps hours only;
  • a short notification at every step — to the person who has to act next (one fixed line, no names, hours or amounts).

Who does what: nobody approves, corrects or adds hours to themselves. A lead — the people who report to them
(reports_to, up the chain), the manager — everyone. «Paid» — the accountant or the manager.
Every step is one line in data/week.jsonl (append-only).
Off by default: worktime.week: true (and worktime.enabled, channels on).
"""
import contextlib
import datetime
import hashlib
import html
import json
import os
import re
import secrets
import threading
import urllib.parse

import ask_field
import channels as C
import list_order as LO
import shift_check as SC
import worktime as W
import at_rest  # 1.1.8: each line on disk in the encrypted form

RX_WK = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RX_ID = re.compile(r"^[0-9a-f]{16}$")
_L = threading.Lock()
_ACT = threading.RLock()


@contextlib.contextmanager
def one_at_a_time(cfg):
    """Read, check and write as one step: two people (or two presses, or the page and the bot) never decide the same thing twice.
    Inside the program — a lock of the threads, between programs — a lock of the operating system on data/week.lock."""
    with _ACT:
        if getattr(_HELD, "on", False):
            yield
            return
        os.makedirs(data_dir(cfg), exist_ok=True)
        fd = os.open(os.path.join(data_dir(cfg), "week.lock"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _sys_lock(fd, True)
            _HELD.on = True
            yield
        finally:
            _HELD.on = False
            _sys_lock(fd, False)
            os.close(fd)


_HELD = threading.local()


def _sys_lock(fd, on):
    try:
        import fcntl
    except ImportError:                                # Windows: tries for ten seconds, then an error: nothing is written twice
        import msvcrt
        os.lseek(fd, 0, 0)
        msvcrt.locking(fd, msvcrt.LK_LOCK if on else msvcrt.LK_UNLCK, 1)
        return
    fcntl.flock(fd, fcntl.LOCK_EX if on else fcntl.LOCK_UN)

TX = {
    "en": dict(title="My week", note_b="🕒 Change hours", note_send="Send", no_plan="no schedule set", yr="📚 My year", cur="🗓 This week", past="📚 Earlier weeks", yr_h="📚 Year {y}",
               yr_tot="Hours {t} · weeks waiting for a check {a} · waiting for pay {p}", yr_none="No weeks with marks this year.", yr_keep="",
               team="Team week", back="← Tasks", prev="← Previous week", next="Next week →", me="🗓 My week", tm="👷 Team week",
               sub="📤 Submit the week", sub_ok="Week submitted ✓", appr="✅ Approve", ret="↩ Return", ret_ask="Reason of the return",
               paid="💶 Paid", unpaid="↺ Not paid", paid_ok="Marked: paid", fix="✏️ Correct a day", fix_why="Reason",
               bonus="➕ Extra hours", bonus_why="Grounds", rm="✖ remove", rm_ask="Reason",
               st=dict(draft="not submitted", sub="⏳ submitted", ok="✅ approved", ret="↩ returned", chg="✏️ changed after approval — waiting for a check"),
               pay=dict(none="", wait="⏳ waiting for pay", paid="💶 paid {d}"),
               day=["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], worked="worked",
               total="Worked {w} · extra {b} · total {t}", total0="Worked {w}", over="over the norm {o}", nothing="No marks this week.",
               bonus_l="{d} · {h}", who_ret="↩ returned: {why}",
               note="",
               e_closed="The week is approved and closed.", e_self="Your own hours are corrected and approved by your lead or the manager.", e_right="Not yours to change.", e_bad="Not understood.", e_min="From 15 minutes to 8 hours, in steps of 15 minutes.", e_why="The reason is missing.", e_time="Time as HH:MM.", e_done="Done already.",
               people="People", w_sub="waiting for a check", w_pay="waiting for pay", start="start", end="end", tg="🗓 Week {a}–{b}: {w} worked{bo} · {st}{pay}", tg_bo=" + {b} extra", tg_more="More: {u}"),
    "ru": dict(title="Моя неделя", note_b="🕒 Изменить часы", note_send="Отправить", no_plan="график не указан", yr="📚 Мой год", cur="🗓 Текущая неделя", past="📚 Прошлые недели", yr_h="📚 Год {y}",
               yr_tot="Часов {t} · недель ждут проверки {a} · ждут оплаты {p}", yr_none="В этом году недель с отметками нет.", yr_keep="",
               team="Неделя бригады", back="← Дела", prev="← Прошлая неделя", next="Следующая неделя →", me="🗓 Моя неделя", tm="👷 Неделя бригады",
               sub="📤 Подать неделю", sub_ok="Неделя подана ✓", appr="✅ Утвердить неделю", ret="↩ Вернуть", ret_ask="Причина возврата",
               paid="💶 Выплачено", unpaid="↺ Не выплачено", paid_ok="Отмечено: выплачено", fix="✏️ Исправить день", fix_why="Причина",
               bonus="➕ Дополнительные часы", bonus_why="Основание", rm="✖ убрать", rm_ask="Причина",
               st=dict(draft="не подана", sub="⏳ подана", ok="✅ утверждена", ret="↩ возвращена", chg="✏️ изменена после утверждения"),
               pay=dict(none="", wait="⏳ ждёт оплаты", paid="💶 выплачено {d}"),
               day=["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"], worked="отработано",
               total="Отработано {w} · дополнительно {b} · всего {t}", total0="Отработано {w}", over="сверх нормы {o}", nothing="Отметок за эту неделю нет.",
               bonus_l="{d} · {h}", who_ret="↩ возвращена: {why}",
               note="",
               e_closed="Неделя утверждена и закрыта.", e_self="Свои часы исправляет и утверждает бригадир или управляющий.", e_right="Это действие вам недоступно.", e_bad="Запрос не распознан.", e_min="От 15 минут до 8 часов, шаг 15 минут.", e_why="Причина не указана.", e_time="Время в виде ЧЧ:ММ.", e_done="Уже сделано.",
               people="Люди", w_sub="ждут проверки", w_pay="ждут оплаты", start="начало", end="конец", tg="🗓 Неделя {a}–{b}: отработано {w}{bo} · {st}{pay}", tg_bo=" + доп. {b}", tg_more="Подробно: {u}"),
    "lv": dict(title="Mana nedēļa", note_b="🕒 Mainīt stundas", note_send="Nosūtīt", no_plan="grafiks nav norādīts", yr="📚 Mans gads", cur="🗓 Šī nedēļa", past="📚 Iepriekšējās nedēļas", yr_h="📚 Gads {y}",
               yr_tot="Stundas {t} · nedēļas gaida pārbaudi {a} · gaida izmaksu {p}", yr_none="Šajā gadā nedēļu ar atzīmēm nav.", yr_keep="",
               team="Brigādes nedēļa", back="← Uzdevumi", prev="← Iepriekšējā nedēļa", next="Nākamā nedēļa →", me="🗓 Mana nedēļa", tm="👷 Brigādes nedēļa",
               sub="📤 Iesniegt nedēļu", sub_ok="Nedēļa iesniegta ✓", appr="✅ Apstiprināt", ret="↩ Atgriezt", ret_ask="Atgriešanas iemesls",
               paid="💶 Izmaksāts", unpaid="↺ Nav izmaksāts", paid_ok="Atzīmēts: izmaksāts", fix="✏️ Labot dienu", fix_why="Iemesls",
               bonus="➕ Papildu stundas", bonus_why="Pamatojums", rm="✖ noņemt", rm_ask="Iemesls",
               st=dict(draft="nav iesniegta", sub="⏳ iesniegta", ok="✅ apstiprināta", ret="↩ atgriezta", chg="✏️ mainīta pēc apstiprināšanas — gaida pārbaudi"),
               pay=dict(none="", wait="⏳ gaida izmaksu", paid="💶 izmaksāts {d}"),
               day=["P", "O", "T", "C", "Pk", "S", "Sv"], worked="nostrādāts",
               total="Nostrādāts {w} · papildu {b} · kopā {t}", total0="Nostrādāts {w}", over="virs normas {o}", nothing="Šajā nedēļā atzīmju nav.",
               bonus_l="{d} · {h}", who_ret="↩ atgriezta: {why}",
               note="",
               e_closed="Nedēļa apstiprināta un slēgta.", e_self="Savas stundas labo un apstiprina brigadieris vai vadītājs.", e_right="Šī darbība jums nav pieejama.", e_bad="Pieprasījums nav saprasts.", e_min="No 15 minūtēm līdz 8 stundām, solis 15 minūtes.", e_why="Iemesls nav norādīts.", e_time="Laiks formā HH:MM.", e_done="Jau izdarīts.",
               people="Cilvēki", w_sub="gaida pārbaudi", w_pay="gaida izmaksu", start="sākums", end="beigas", tg="🗓 Nedēļa {a}–{b}: nostrādāts {w}{bo} · {st}{pay}", tg_bo=" + papildu {b}", tg_more="Sīkāk: {u}"),
}


TX2 = {   # what changed after an approval; the explanation with hours
    "en": dict(x_h="Hours", x_0="Hours", x_wait="waits for a decision", x_no="not accepted", x_y="✅ Accept", x_n="⛔ Reject", x_sent="Hours sent ✓", x_done="Accepted ✓", x_off="Rejected ✓",
               x_txt="Hours are not chosen.", x_gone="These hours have a decision already.", x_held="Hours wait for a decision: {d}.", x_b="hours to decide",
               st_auto="✅ accepted by the deadline", st_self="✅ approved", corr="➕ Correction", corr_why="Content of the correction",
               corr_l="✏️ correction for the week of {w}: {h}", e_corr="The week is closed.",
               corr_h="The week is closed.",
               chg_l="✏️ after the approval: {d} — waiting for a check", chg_more="extra hours changed"),
    "ru": dict(x_h="Часы", x_0="Часы", x_wait="ждёт решения", x_no="не принято", x_y="✅ Принять", x_n="⛔ Отклонить", x_sent="Часы отправлены ✓", x_done="Принято ✓", x_off="Отклонено ✓",
               x_txt="Часы не выбраны.", x_gone="По этим часам уже есть решение.", x_held="Часы ждут решения: {d}.", x_b="часы на решение",
               st_auto="✅ принята по сроку", st_self="✅ утверждена", corr="➕ Поправка", corr_why="Содержание поправки",
               corr_l="✏️ поправка к неделе {w}: {h}", e_corr="Неделя закрыта.",
               corr_h="Неделя закрыта.",
               chg_l="✏️ после утверждения: {d}", chg_more="изменены дополнительные часы"),
    "lv": dict(x_h="Stundas", x_0="Stundas", x_wait="gaida lēmumu", x_no="nav pieņemts", x_y="✅ Pieņemt", x_n="⛔ Noraidīt", x_sent="Stundas nosūtītas ✓", x_done="Pieņemts ✓", x_off="Noraidīts ✓",
               x_txt="Stundas nav izvēlētas.", x_gone="Par šīm stundām lēmums jau ir.", x_held="Stundas gaida lēmumu: {d}.", x_b="stundas lēmumam",
               st_auto="✅ pieņemta pēc termiņa", st_self="✅ apstiprināta", corr="➕ Labojums", corr_why="Labojuma saturs",
               corr_l="✏️ labojums nedēļai {w}: {h}", e_corr="Nedēļa slēgta.",
               corr_h="Nedēļa slēgta.",
               chg_l="✏️ pēc apstiprināšanas: {d} — gaida pārbaudi", chg_more="mainītas papildu stundas"),
}
NT = {    # one fixed line to the person who acts next — no names, hours or amounts
    "en": dict(sub="🗓 A week waits for your check.", appr="🗓 Your week is approved.", ret="🗓 Your week was returned.",
               paid="💶 Your week is marked paid.", expl="🗓 Hours wait for a decision.", ans="🗓 There is a decision on your hours."),
    "ru": dict(sub="🗓 Неделя ждёт вашей проверки.", appr="🗓 Ваша неделя утверждена и закрыта.", ret="🗓 Ваша неделя возвращена.",
               paid="💶 Ваша неделя отмечена как выплаченная.", expl="🗓 Часы ждут решения.", ans="🗓 По вашим часам есть решение."),
    "lv": dict(sub="🗓 Nedēļa gaida jūsu pārbaudi.", appr="🗓 Jūsu nedēļa apstiprināta.", ret="🗓 Jūsu nedēļa atgriezta.",
               paid="💶 Jūsu nedēļa atzīmēta kā izmaksāta.", expl="🗓 Stundas gaida lēmumu.", ans="🗓 Par jūsu stundām ir lēmums."),
}
TELL_TO = {"sub": "/m/week/team", "appr": "/m/week", "ret": "/m/week", "paid": "/m/week", "expl": "/m/week/team", "ans": "/m/week"}   # the signal opens the place where the thing waits
GO_RX = re.compile(r"^/m/week(/team)?$")   # 1.1.0: the line on the person's page leads to the same place (only these two paths)
GO_T = {"en": "🗓 Open the week", "ru": "🗓 Открыть неделю", "lv": "🗓 Atvērt nedēļu"}


def tx(cfg):
    lg = C.lang_of(cfg)
    return dict(TX.get(lg) or TX["en"], **(TX2.get(lg) or TX2["en"]))


# ---------------------------------------------------------------- notifications (one fixed line, never a name, hours or an amount)
def tell(cfg, pid, key):
    """A line to the person's feed (their page and channel) and a signal to their own devices (scripts/team_chat.py);
    their «quiet» is respected — the line waits on the page. → devices reached."""
    if not pid or pid not in C.people(cfg):
        return 0
    text = (NT.get(C.lang_of(cfg)) or NT["en"])[key]
    try:
        C._append(C.paths(cfg)["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                         "person": pid, "text": text, "buttons": [], "go": TELL_TO.get(key, "/m/week")})
    except OSError:
        pass
    try:
        import team_chat as TC
        if pid not in TC.people(cfg) or TC.quiet(cfg, pid):
            return 0
        return TC._wpush(cfg, pid, "d", body=text, to=TELL_TO.get(key, "/m/week"))
    except Exception:  # noqa: BLE001 — without the team chat there is no device signal; the line is on the page anyway
        return 0


def leads_of(cfg, pid):
    """Who checks this person's week: the first one up the chain, otherwise the managers."""
    P = C.people(cfg)
    up = [x for x in chain(cfg, pid) if x in P]
    return up[:1] or [k for k, v in P.items() if is_mgr(v) and k != pid]


def payers(cfg, but=""):
    """The accountant(s); without one — the managers."""
    P = C.people(cfg)
    a = [k for k, v in P.items() if v.get("accountant") and k != but]
    return a or [k for k, v in P.items() if is_mgr(v) and k != but]


def enabled(cfg):
    w = cfg.get("worktime") or {}
    return bool(w.get("enabled") and w.get("week") is True)


def auto(cfg):
    """1.1.0 worktime.week_auto (off by default): the week moves by itself — what is not approved by Tuesday 00:00
    after it is accepted («the deadline passed»); a closed week is changed only by a «➕ Correction» in the open week."""
    return bool((cfg.get("worktime") or {}).get("week_auto") is True)


def deadline(wk):
    return wk + datetime.timedelta(days=8)          # Tuesday 00:00 after the week


def data_dir(cfg):
    return C.data_dir(cfg)


def log_path(cfg):
    return os.path.join(data_dir(cfg), "week.jsonl")


def esc(s):
    return html.escape(str(s if s is not None else ""), True)


def monday(d):
    return d - datetime.timedelta(days=d.weekday())


def wk_of(s, today=None):
    try:
        d = datetime.date.fromisoformat(s) if s and RX_WK.match(s) else (today or datetime.date.today())
    except ValueError:
        d = today or datetime.date.today()
    return monday(d)


# ---------------------------------------------------------------- the log
def append(cfg, rec):
    rec = dict(rec, ts=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    os.makedirs(data_dir(cfg), exist_ok=True)
    with _L:
        fd = os.open(log_path(cfg), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(at_rest.line_out(json.dumps(rec, ensure_ascii=False)) + "\n")
    return rec


def read(cfg):
    p = log_path(cfg)
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = at_rest.line_in(line)
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("op"):
                out.append(r)
    return out


# ---------------------------------------------------------------- people and rights
def raw_people(cfg):
    return C.ccfg(cfg).get("people") or {}


def archived(cfg):
    """{pid: record} switched off to the archive («👥 Team»); their marks are under this id (worktime.hand_over). Read only: no key, no link, no rights —
    the record is here because the hours of a person who left are still approved and paid."""
    import team
    raw, out = raw_people(cfg), {}
    for key, u in sorted(team.archive_load(cfg).items(), key=lambda x: str(x[1].get("archived") or "")):
        pid = key.rstrip("_")
        if pid not in raw:
            out[pid] = dict({k: v for k, v in u.items() if k not in ("manager", "accountant")}, id=pid, worktime_who=pid)
    return out


def left(cfg):
    """{pid: person} whose work time is not kept any more: in the archive, or switched off in «Team»."""
    return {**archived(cfg), **{pid: u for pid, u in C.people(cfg).items() if not u.get("time")}}


def record(cfg, pid):
    raw = raw_people(cfg)
    return raw.get(pid) or ({} if pid in raw else archived(cfg).get(pid) or {})


def people(cfg):
    """{pid: person} who keep work time (channels.people with time: true)."""
    return {pid: u for pid, u in C.people(cfg).items() if u.get("time")}


def chain(cfg, pid):
    """Everyone above the person along reports_to."""
    raw, out, cur = raw_people(cfg), [], pid
    for _ in range(12):
        nxt = str(((raw.get(cur) or {}) if cur != pid else record(cfg, pid)).get("reports_to") or "")
        if not nxt or nxt in out or nxt == pid:
            break
        out.append(nxt)
        cur = nxt
    return out


def is_mgr(u):
    return bool((u or {}).get("manager"))


def can_lead(cfg, viewer, pid):
    """See, approve, return, correct, add hours: the manager and the one the person reports to directly (when that one is
    switched off — the next one up, as in leads_of). Never oneself. The leads higher up and the people of the same
    site or crew have no right to the hours of the person."""
    if not viewer or viewer["id"] == pid:
        return False
    return is_mgr(viewer) or viewer["id"] in leads_of(cfg, pid)


def can_pay(viewer):
    return bool(viewer and (is_mgr(viewer) or viewer.get("accountant")))


def my_people(cfg, viewer):
    P = people(cfg)
    if can_pay(viewer) and not is_mgr(viewer):
        return {k: v for k, v in P.items() if k != viewer["id"]}
    return {k: v for k, v in P.items() if can_lead(cfg, viewer, k)}


def left_weeks(cfg, viewer, L, D, today=None):
    """{pid: (person, {Monday})} — who left and has hours in the weeks the crew page shows: these weeks are approved like any other."""
    P = {k: v for k, v in left(cfg).items() if k != viewer["id"] and (can_pay(viewer) or can_lead(cfg, viewer, k))}
    if not P:
        return {}
    of, out, old = {str(u.get("worktime_who") or pid): pid for pid, u in P.items()}, {}, _oldest(today or datetime.date.today()).isoformat()
    days = [(of.get(r["who"]), r["date"]) for r in D] + [(x.get("pid"), x.get("date") or "") for x in L if x["op"] in ("bonus", "corr", "expl")]
    for pid, day in days:
        if pid in P and day >= old:
            out.setdefault(pid, (P[pid], set()))[1].add(wk_of(day))
    return out


def _oldest(today):
    return monday(today) - datetime.timedelta(days=7 * PAST_WEEKS)


def waits(r, gone=False):
    """Does the week wait for an approval. Who left cannot hand a week in: every open week of theirs with hours waits."""
    return r["status"] in ("sub", "chg") or (gone and r["status"] in ("draft", "ret") and bool(r["total"] or r["held"] or r["ask"]))


def open_min(cfg, pid, now=None):
    """Minutes of a person that nobody has approved yet: shown before the person is switched off."""
    now = now or datetime.datetime.now()
    L, D, n = read(cfg), all_days(cfg, now), 0
    for k in range(PAST_WEEKS + 1):
        r = week(cfg, pid, monday(now.date()) - datetime.timedelta(days=7 * k), now, L, D)
        if r["status"] != "ok":
            n += sum(x["unconf"] if x["held"] else x["worked"] for x in r["rows"] if r["status"] != "chg" or x.get("after"))
            n += (r["extra"] if r["status"] != "chg" else 0) + sum(x["min"] for x in r["ask"])
    return max(0, n)


# ---------------------------------------------------------------- the week of one person
def lunch_of(r, lm, after):
    """Minutes of the lunch by the contract inside one shift. The pages show the hours as they are marked; only the accountant's
    count takes the lunch off (worktime.month_xlsx, the norm of the week)."""
    return min(lm - r["pause"], r["worked"]) if lm and r["state"] == "done" and r["worked"] > after * 60 and r["pause"] < lm else 0


def lunch_cfg(cfg, pid):
    w = cfg.get("worktime") or {}
    own = record(cfg, pid).get("lunch_min")
    m = own if isinstance(own, int) else W.company(cfg)["lunch_min"]
    return max(0, min(120, int(m or 0))), float(w.get("lunch_after_h", 6))


def rules_now(cfg, pid):
    """What the hours of a person are counted by today: the lunch by the contract and the norm of the week."""
    dh = record(cfg, pid).get("day_hours")   # 1.0.8: the contract in «Team» → questionnaire: hours a day, or «no norm»
    norm = 10 ** 9 if dh == "free" else int(float(dh) * 5 * 60) if isinstance(dh, (int, float)) and 1 <= dh <= 12 else int((cfg.get("worktime") or {}).get("week_hours", 40) * 60)
    return {"lunch": list(lunch_cfg(cfg, pid)), "norm": norm}


def rules_of(L):
    """{(person, week): what a closed week is counted by} — written down when it closed; a returned week is open again."""
    out = {}
    for x in L:
        k = (x.get("pid"), x.get("wk"))
        if x["op"] == "return":
            out.pop(k, None)
        elif x["op"] in ("approve", "rules") and isinstance(x.get("rules"), dict):
            out[k] = x["rules"]
    return out


def freeze(cfg, now=None):
    """Every closed week that has no rules of its own yet (closed by the term, or before this was kept) gets today's.
    Runs once a day and before each change of the company schedule or of a person's contract. → how many were written."""
    now = now or datetime.datetime.now()
    with one_at_a_time(cfg):
        L, has, last, ask, seen = read(cfg), None, {}, set(), {}
        has = rules_of(L)
        ans = {x["ref"] for x in L if x["op"] in ("expl_y", "expl_n")}
        who = {str((u or {}).get("worktime_who") or pid): pid for pid, u in {**archived(cfg), **raw_people(cfg)}.items()}
        for x in L:
            if x["op"] in ("submit", "approve", "return"):
                last[(x.get("pid"), x.get("wk"))] = x["op"]
            elif x.get("date") and x["op"] in ("bonus", "corr", "expl"):
                k = (x.get("pid"), wk_of(x["date"]).isoformat())
                seen.setdefault(k, [])
                if x["op"] == "expl" and x["id"] not in ans:
                    ask.add(k)
        for r in all_days(cfg, now):
            if r["who"] in who:
                seen.setdefault((who[r["who"]], wk_of(r["date"]).isoformat()), []).append(r)
        n = 0
        for k, rows in sorted(seen.items()):
            if k in has or k[0] not in who.values():
                continue
            if last.get(k) == "approve" or (auto(cfg) and now.date() >= deadline(datetime.date.fromisoformat(k[1])) and k not in ask
                                            and not any(r["held"] for r in rows)):
                append(cfg, {"op": "rules", "pid": k[0], "wk": k[1], "rules": rules_now(cfg, k[0])})
                _keep(cfg, rows, now)
                n += 1
        return n


_FROZEN = {}


def freeze_daily(cfg, now):
    p, d = log_path(cfg), now.date()
    if _FROZEN.get(p) != d:
        freeze(cfg, now)
        _FROZEN[p] = d


def _done(rows):
    return [r for r in rows if r.get("state") not in ("work", "pause")]      # a shift still on is checked once it ends


def _snap(rows, bonus):
    return {"d": {r["date"]: [r["start"], r["end"], r["worked"]] for r in _done(rows)}, "b": sorted(b["id"] + ":" + str(b["min"]) for b in bonus)}


def _sig(rows, bonus):
    s = json.dumps([[r["date"], r["start"], r["end"], r["worked"]] for r in _done(rows)] + [[b["id"], b["min"]] for b in bonus], sort_keys=True)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def explanations(L, pid, a, b):
    """The person's explanations with hours for the days a…b: [{id, date, min, text, ans: "" | "y" | "n"}], the oldest first.
    A new one for the same day replaces the one that still waits."""
    ans = {x["ref"]: x["op"][-1] for x in L if x["op"] in ("expl_y", "expl_n")}
    out = []
    for x in L:
        if x["op"] == "expl" and x.get("pid") == pid and a <= x.get("date", "") <= b:
            out = [o for o in out if o["ans"] or o["date"] != x["date"]]
            out.append(dict(x, ans=ans.get(x["id"], "")))
    return out


def week(cfg, pid, wk, now=None, L=None, D=None):
    """Everything about one person's week: rows, extra hours, totals, status."""
    now = now or datetime.datetime.now()
    u = C.people(cfg).get(pid) or archived(cfg).get(pid) or {"worktime_who": pid, "name": pid}
    who = str(u.get("worktime_who") or pid)
    w = W.wcfg(cfg)
    a, b = wk.isoformat(), (wk + datetime.timedelta(days=6)).isoformat()
    D = D if D is not None else all_days(cfg, now)
    rows = [dict(r) for r in D if r["who"] == who and a <= r["date"] <= b]
    L = L if L is not None else read(cfg)
    rules = rules_of(L).get((pid, a)) or rules_now(cfg, pid)      # a closed week is counted by what it was closed with
    lc = rules["lunch"]
    for r in rows:
        r["lunch"] = lunch_of(r, *lc)
        r["net"] = max(0, r["worked"] - r["lunch"])
        r["fix"] = next((f[1]["why"] for f in r["flags"] if f[0] == "fix"), None)
    gone = {x["ref"] for x in L if x["op"] == "bonus_rm"}
    bonus = [x for x in L if x["op"] in ("bonus", "corr") and x.get("pid") == pid and a <= x.get("date", "") <= b and x["id"] not in gone]
    expl = explanations(L, pid, a, b)
    ask = [x for x in expl if not x["ans"]]
    st = [x for x in L if x.get("pid") == pid and x.get("wk") == a and x["op"] in ("submit", "approve", "return")]
    pay = [x for x in L if x.get("pid") == pid and x.get("wk") == a and x["op"] in ("paid", "unpaid")]
    sig = _sig(rows, bonus)
    status, why, chg_more = "draft", "", False
    if st:
        last = st[-1]
        status = {"submit": "sub", "approve": "ok", "return": "ret"}[last["op"]]
        why = last.get("why", "")
        if status == "ok" and last.get("sig") != sig:
            status = "chg"
            sn = last.get("snap")
            for r in _done(rows):                         # which day changed: compared with what was approved
                if sn:
                    old = sn["d"].get(r["date"])
                    r["after"] = "" if old == [r["start"], r["end"], r["worked"]] else ("edit" if old else "new")
                else:                                     # approved before this mark was kept: the days from the approval on
                    r["after"] = "new" if r["date"] >= last.get("ts", "")[:10] else ""
            chg_more = bool(sn) and sn.get("b") != _snap(rows, bonus)["b"]
    worked, lunch = sum(r["worked"] for r in rows), sum(r["lunch"] for r in rows)
    extra = sum(x["min"] for x in bonus)
    how = "self" if st and st[-1]["op"] == "approve" and st[-1].get("by") == "⚙" else ""
    held = [r for r in rows if r["held"]]                 # waits for a decision: nothing here is accepted by silence
    if status in ("draft", "sub", "ret") and auto(cfg) and now.date() >= deadline(wk) and not held and not ask:   # 1.1.0: silence is consent
        status, why, how = "ok", "", "auto"
    paid = pay[-1] if pay and pay[-1]["op"] == "paid" else None
    payst = "paid" if paid else ("wait" if status == "ok" and (worked + extra or how != "auto") else "none")
    norm = rules["norm"]
    return dict(pid=pid, rules=rules, held=held, expl=expl, ask=ask, name=u.get("name") or pid, full=C.full_name(u) or pid, wk=a, end=b, rows=rows, bonus=bonus,
                worked=worked, extra=extra, total=worked + extra, lunch=lunch, over=max(0, worked - lunch + extra - norm), norm=norm,
                status=status, why=why, sig=sig, how=how, chg_more=chg_more, pay=payst, paid_at=(paid or {}).get("ts", "")[:10],
                by=(st[-1].get("by") or "") if st and st[-1]["op"] == "approve" else "",
                by_at=st[-1].get("ts", "") if st and st[-1]["op"] == "approve" else "")


def month_pay(cfg, a, b, rows):
    """{who: (lunch by the contract, extra hours)} in minutes, for the accountant's month: what the hours of the shifts do not say."""
    L, out, per = read(cfg), {}, {}
    gone, rules = {x["ref"] for x in L if x["op"] == "bonus_rm"}, rules_of(L)
    for r in rows:
        if not r.get("twin_of"):
            per.setdefault(r["who"], []).append(r)
    for pid, u in {**archived(cfg), **raw_people(cfg)}.items():
        who, lc = str((u or {}).get("worktime_who") or pid), lunch_cfg(cfg, pid)
        out[who] = (sum(lunch_of(r, *(rules.get((pid, wk_of(r["date"]).isoformat())) or {"lunch": lc})["lunch"]) for r in per.get(who, [])),
                    sum(x["min"] for x in L if x["op"] in ("bonus", "corr") and x.get("pid") == pid and a <= x.get("date", "") <= b and x["id"] not in gone))
    return out


def book_name(cfg, who):
    """The name for the accountant of a person who has no marks."""
    for pid, u in {**left(cfg), **people(cfg)}.items():
        if who in (pid, str(u.get("worktime_who") or "")):
            return C.book_name(u) or u.get("name") or pid
    return who


def all_days(cfg, now=None):
    """Every shift of everyone — computed once for a page that shows many weeks."""
    now = now or datetime.datetime.now()
    return W.away(cfg, W.days(W.read(W.events_path(cfg)), now, W.wcfg(cfg)), now)


def year(cfg, pid, y, now=None):
    """The member's archive: every week of the year that has marks or extra hours, oldest last."""
    now = now or datetime.datetime.now()
    L, D = read(cfg), all_days(cfg, now)
    wk, out = monday(datetime.date(y, 12, 31)), []
    while wk + datetime.timedelta(days=6) >= datetime.date(y, 1, 1):
        if wk <= now.date():
            r = week(cfg, pid, wk, now, L, D)
            if r["rows"] or r["bonus"]:
                out.append(r)
        wk -= datetime.timedelta(days=7)
    return out


# ---------------------------------------------------------------- actions
def _min(v):
    try:
        m = int(v)
    except (TypeError, ValueError):
        return None
    return m if 15 <= m <= 480 and m % 15 == 0 else None


def _txt(v, n=200):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _approve(cfg, r, by, now=None):
    """The week closes: what it was counted by (the lunch, the norm, the contract time of the days without an end) stays with it."""
    append(cfg, {"op": "approve", "pid": r["pid"], "wk": r["wk"], "by": by, "sig": r["sig"], "snap": _snap(r["rows"], r["bonus"]),
                 "rules": r["rules"]})
    _keep(cfg, r["rows"], now)


def _keep(cfg, rows, now=None):
    w = W.wcfg(cfg)
    for x in rows:
        if x["stop"] and not x["kept"] and not x.get("twin_of"):
            W.keep_stop(W.events_path(cfg), w, x, now or datetime.datetime.now())


def _reclose(cfg, viewer, pid, wk, now=None):
    """1.0.8: the manager changed a closed week — it stays approved (by them) with the new totals; nobody else reopens it."""
    r = week(cfg, pid, wk, now)
    if r["status"] == "chg" and is_mgr(viewer):
        _approve(cfg, r, viewer["id"], now)


def _expl_err(cfg, r):
    return tx(cfg)["x_held"].format(d=", ".join(sorted({SC.dm(x) for x in r["ask"]})))


def _held_err(cfg, r):
    return SC.tx(C.lang_of(cfg))["e_held"].format(d=", ".join(sorted({SC.dm(x) for x in r["held"]})))


def can_decide(cfg, viewer, pid):
    """Was it work, on a day of leave: the manager; about the manager's own day — the manager too, nobody is above."""
    return is_mgr(viewer) and (pid != viewer["id"] or not leads_of(cfg, pid))


def _held_html(cfg, r, x, viewer):
    """A mark on a day of leave: the state and the two buttons of the manager."""
    s, pid = SC.tx(C.lang_of(cfg)), r["pid"]
    base = {"pid": pid, "date": x["date"], "start": x["start"], "wk": r["wk"]}
    if can_decide(cfg, viewer, pid):
        return '<div class="row">' + _op(dict(base, op="yes"), s["was"], "b y") + _op(dict(base, op="no"), s["wasnt"], "b w") + "</div>"
    return f'<span class="hs">{esc(s["wait_m"])}</span>'


def can_answer(cfg, viewer, pid):
    """Who decides on an explanation with hours: the lead or the manager above, never the person themselves."""
    return can_lead(cfg, viewer, pid)


def signed(m, cfg):
    return ("−" if m < 0 else "+") + _hm(abs(m), cfg)


def _expl_html(cfg, r, x, viewer):
    """One explanation with hours: waiting (with the two buttons for who decides) or not accepted. An accepted one is a line of extra hours."""
    t = tx(cfg)
    line = f'<div><b>{esc(signed(x["min"], cfg))}</b></div>'
    if x["ans"]:
        return line + f'<div class="muted">{esc(t["x_no"])}</div>'
    if can_answer(cfg, viewer, r["pid"]):
        d = {"pid": r["pid"], "id": x["id"], "wk": r["wk"]}
        return line + '<div class="row">' + _op(dict(d, op="expl_y"), t["x_y"], "b y") + _op(dict(d, op="expl_n"), t["x_n"], "b w") + "</div>"
    return line + f'<span class="hs">{esc(t["x_wait"])}</span>'


X_MAX, X_MIN = 720, -480                # an explanation: at most +12 h and −8 h to one day


PAST_WEEKS = 26


def day_open(day, today):
    """The hours of a day can be changed from the day itself back to the oldest week the crew page shows."""
    return _oldest(today) <= day <= today


def _explain(cfg, viewer, pid, date, d, now=None):
    """«+2 h»: the hours the person worked beyond the marks, for a day of an open week → the lead or the manager decides."""
    t, day = tx(cfg), datetime.date.fromisoformat(date)
    try:
        m = int(d.get("min"))
    except (TypeError, ValueError):
        return t["e_bad"], ""
    if not X_MIN <= m <= X_MAX or m % 15 or not day_open(day, (now or datetime.datetime.now()).date()):
        return t["e_bad"], ""
    if not m:
        return t["x_txt"], ""
    if week(cfg, pid, monday(day), now)["status"] in ("ok", "chg"):
        return t["e_closed"], ""
    rid, up = secrets.token_hex(8), leads_of(cfg, pid)
    append(cfg, {"op": "expl", "id": rid, "pid": pid, "date": date, "min": m, "by": pid})
    if not up:                                         # nobody above: the manager's own hours, as the week itself
        _accept(cfg, pid, {"id": rid, "date": date, "min": m}, "⚙")
        return "", t["x_done"]
    for x in up:
        tell(cfg, x, "expl")
    return "", t["x_sent"]


def _accept(cfg, pid, x, by):
    append(cfg, {"op": "expl_y", "ref": x["id"], "pid": pid, "date": x["date"], "by": by})
    append(cfg, {"op": "bonus", "id": secrets.token_hex(8), "pid": pid, "date": x["date"], "min": x["min"], "why": "", "by": by, "expl": x["id"]})


def _answer(cfg, viewer, pid, d, now=None):
    """«Accept» — the hours become a signed line of the week; «Reject» — nothing is counted, the explanation stays with the answer."""
    t, ref = tx(cfg), str(d.get("id") or "")
    if not can_answer(cfg, viewer, pid):
        return t["e_right"], ""
    x = next((x for x in explanations(read(cfg), pid, "0000", "9999") if x["id"] == ref and not x["ans"]), None)
    if not x:
        return t["x_gone"], ""
    if d["op"] == "expl_y":
        _accept(cfg, pid, x, viewer["id"])
    else:
        append(cfg, {"op": "expl_n", "ref": ref, "pid": pid, "date": x["date"], "by": viewer["id"]})
    tell(cfg, pid, "ans")
    return "", t["x_done"] if d["op"] == "expl_y" else t["x_off"]


def act(cfg, viewer, d, now=None):
    """One button of /m/week → ('', message) or (error, '')."""
    with one_at_a_time(cfg):
        return _act(cfg, viewer, d, now)


def is_day(s):
    """«2026-02-31» has the look of a date and is none."""
    try:
        return bool(RX_WK.match(s)) and bool(datetime.date.fromisoformat(s))
    except (TypeError, ValueError):
        return False


LEFT_OPS = ("approve", "fix", "bonus", "bonus_rm", "corr", "yes", "no", "expl_y", "expl_n", "paid", "unpaid")      # who left hands nothing in: no «return»


def _act(cfg, viewer, d, now=None):
    t = tx(cfg)
    op = d.get("op")
    pid = str(d.get("pid") or viewer["id"])
    P = people(cfg)
    if pid not in P and op in LEFT_OPS:
        P = {**left(cfg), **P}
    if pid not in P:
        return t["e_bad"], ""
    wk = wk_of(d.get("wk"))
    if op == "submit":
        if pid != viewer["id"]:
            return t["e_right"], ""
        if week(cfg, pid, wk, now)["status"] in ("ok", "chg"):      # 1.0.8: an approved week is closed — handed in once
            return t["e_closed"], ""
        r = week(cfg, pid, wk, now)
        up = leads_of(cfg, pid)
        if not up and r["held"]:                       # refused before anything is written
            return _held_err(cfg, r), ""
        append(cfg, {"op": "submit", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"]})
        if not up:                                     # 1.1.0: nobody above (the manager's own week) — approved at once
            r = week(cfg, pid, wk, now)
            _approve(cfg, r, "⚙", now)
            return "", t["st_self"]
        for x in up:
            tell(cfg, x, "sub")
        return "", t["sub_ok"]
    if op == "note":                                   # hours the marks do not show: they count after a decision; no words, only hours
        date = str(d.get("date") or "")
        if pid != viewer["id"]:
            return t["e_right"], ""
        if not is_day(date):
            return t["e_bad"], ""
        return _explain(cfg, viewer, pid, date, d, now)
    if op in ("yes", "no"):                            # a mark on a day of leave (scripts/shift_check.py)
        date, start = str(d.get("date") or ""), str(d.get("start") or "")
        if not is_day(date):
            return t["e_bad"], ""
        if not can_decide(cfg, viewer, pid):
            return t["e_right"], ""
        return SC.decide(cfg, str(P[pid].get("worktime_who") or pid), date, start, op, f"page:{viewer['id']}", C.lang_of(cfg), now)
    if op in ("expl_y", "expl_n"):
        return _answer(cfg, viewer, pid, d, now)
    if op in ("approve", "return", "fix", "bonus", "bonus_rm", "corr"):
        if pid == viewer["id"]:
            return t["e_self"], ""
        if not can_lead(cfg, viewer, pid):
            return t["e_right"], ""
        if op == "fix":
            wk = wk_of(str(d.get("date") or ""), wk)
        closed = week(cfg, pid, wk, now)["status"] in ("ok", "chg")
        if not is_mgr(viewer) and closed:              # 1.0.8: the approval is final; only the manager changes it
            return t["e_closed"], ""
        if auto(cfg) and closed and op != "corr":      # 1.1.0: with the moving week nobody changes a closed week in place
            return t["e_corr"], ""
    if op == "corr":
        if not auto(cfg) or not is_mgr(viewer) or not closed:
            return t["e_right"], ""
        why = _txt(d.get("why"))
        try:
            m = int(d.get("min"))
        except (TypeError, ValueError):
            m = 0
        if not m or abs(m) > 480 or m % 15:
            return t["e_min"], ""
        if not why:
            return t["e_why"], ""
        n = (now or datetime.datetime.now()).date()
        into = monday(n)
        while week(cfg, pid, into, now)["status"] in ("ok", "chg"):
            into += datetime.timedelta(days=7)
        append(cfg, {"op": "corr", "id": secrets.token_hex(8), "pid": pid, "date": max(into, n).isoformat() if into == monday(n) else into.isoformat(),
                     "corr": wk.isoformat(), "min": m, "why": why, "by": viewer["id"]})
        return "", "✏️"
    if op == "approve":
        r = week(cfg, pid, wk, now)
        if r["held"] or r["ask"]:
            return (_held_err if r["held"] else _expl_err)(cfg, r), ""
        _approve(cfg, r, viewer["id"], now)
        tell(cfg, pid, "appr")
        return "", "✅"
    if op == "return":
        why = _txt(d.get("why"))
        if not why:
            return t["e_why"], ""
        append(cfg, {"op": "return", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"], "why": why})
        tell(cfg, pid, "ret")
        return "", "↩"
    if op == "fix":
        why, date = _txt(d.get("why")), str(d.get("date") or "")
        s, e = str(d.get("start") or "").strip(), str(d.get("end") or "").strip()
        if not why:
            return t["e_why"], ""
        if not is_day(date) or not (s or e) or any(x and not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", x) for x in (s, e)):
            return t["e_time"], ""
        who = str(P[pid].get("worktime_who") or pid)
        extra = {k: v for k, v in (("date", date), ("start", s), ("end", e), ("why", why)) if v}
        W.add(W.events_path(cfg), who, C.book_name(P[pid]) or pid, "fix", by=f"page:{viewer['id']}", **extra)
        _reclose(cfg, viewer, pid, wk_of(date), now)
        return "", "✏️"
    if op == "bonus":
        m, why, date = _min(d.get("min")), _txt(d.get("why")), str(d.get("date") or "")
        if m is None:
            return t["e_min"], ""
        if not why:
            return t["e_why"], ""
        if not is_day(date):
            date = wk.isoformat()
        append(cfg, {"op": "bonus", "id": secrets.token_hex(8), "pid": pid, "date": date, "min": m, "why": why, "by": viewer["id"]})
        _reclose(cfg, viewer, pid, wk_of(date), now)
        return "", "➕"
    if op == "bonus_rm":
        ref, why = str(d.get("id") or ""), _txt(d.get("why"))
        if not RX_ID.match(ref) or not why:
            return t["e_why"], ""
        if not any(x["op"] == "bonus" and x.get("id") == ref and x.get("pid") == pid for x in read(cfg)):
            return t["e_bad"], ""
        append(cfg, {"op": "bonus_rm", "ref": ref, "pid": pid, "why": why, "by": viewer["id"]})
        _reclose(cfg, viewer, pid, wk, now)
        return "", "✖"
    if op in ("paid", "unpaid"):
        if not can_pay(viewer) or pid == viewer["id"]:
            return t["e_right"], ""
        append(cfg, {"op": op, "pid": pid, "wk": wk.isoformat(), "by": viewer["id"]})
        if op == "paid":
            tell(cfg, pid, "paid")
        return "", t["paid_ok"] if op == "paid" else "↺"
    return t["e_bad"], ""


# ---------------------------------------------------------------- pages
def _hm(m, cfg):
    return W.hm(m, C.lang_of(cfg))


def _op(d, label, cls="sm", ask=None, form=None):
    a = f' data-ask="{esc(ask)}"' if ask else ""
    f = f' data-form="{esc(form)}"' if form else ""
    return f'<button class="{cls}" data-op="{esc(json.dumps(d))}"{a}{f}>{esc(label)}</button>'


def week_html(cfg, r, viewer, lead=False, fold=False):
    """fold — the days sit under «📅 Days of the week», closed (the team page with many people)."""
    t = tx(cfg)
    out, last = [], {x["date"]: x for x in r["rows"]}
    for x in r["rows"]:
        d = datetime.date.fromisoformat(x["date"])
        tag = []
        if x.get("away"):                              # a crew lead sees only «away»: health and private reasons are not theirs
            s = SC.tx(C.lang_of(cfg))
            tag.append("🗓 " + (s["kinds"][x["away"]] if can_pay(viewer) or viewer.get("id") == r["pid"] else s["away"]))
        if x["word"] == "no":
            tag.append(SC.tx(C.lang_of(cfg))["wasnt"])
        # The page is what the pay is counted from: the day, the time, the hours. Where the hours come from (x["src"]), the lunch by the
        # contract and why somebody corrected a day are in the data, the monthly table and the journal, never here.
        if x["stop"] == "none" and lead:               # nothing to count by: the manager sees why it is 0
            tag.append(t["no_plan"])
        tm = f'{x["start"]}–{x["end"] or "…"}'
        out.append(f'<div class="wr{" hit" if x.get("after") else ""}"><b>{t["day"][d.weekday()]} {d:%d.%m}</b> <span>{tm}</span> <b>{_hm(x["unconf"] if x["held"] else x["worked"], cfg)}</b>'
                   + (f'<div class="muted">{esc(" · ".join(tag))}</div>' if tag else "")
                   + (_held_html(cfg, r, x, viewer) if x["held"] else "")
                   + "".join(_expl_html(cfg, r, e, viewer) for e in r["expl"] if e["ans"] != "y" and e["date"] == x["date"] and x is last[x["date"]]) + "</div>")
    for e in r["expl"]:                                # a day without marks
        if e["ans"] != "y" and e["date"] not in last:
            d = datetime.date.fromisoformat(e["date"])
            out.append(f'<div class="wr"><b>{t["day"][d.weekday()]} {d:%d.%m}</b>{_expl_html(cfg, r, e, viewer)}</div>')
    if not out:
        out.append(f'<div class="muted">{t["nothing"]}</div>')
    for b in r["bonus"]:
        if b["op"] == "corr":                          # 1.1.0: a line for a closed week, signed
            h = ("−" if b["min"] < 0 else "+") + _hm(abs(b["min"]), cfg)
            w = datetime.date.fromisoformat(b["corr"])
            out.append(f'<div class="wr bo">{esc(t["corr_l"].format(w=f"{w:%d.%m}", h=h))}</div>')
            continue
        rm = _op({"op": "bonus_rm", "pid": r["pid"], "id": b["id"]}, t["rm"], ask=t["rm_ask"]) if lead else ""
        out.append(f'<div class="wr bo">{esc(t["bonus_l"].format(h=signed(b["min"], cfg), d=b["date"][8:10] + "." + b["date"][5:7]))} {rm}</div>')
    tot = t["total" if r["extra"] else "total0"].format(w=_hm(r["worked"], cfg), b=_hm(r["extra"], cfg), t=_hm(r["total"], cfg))
    over = (" · " + t["over"].format(o=_hm(r["over"], cfg), n=_hm(r["norm"], cfg))) if r["over"] else ""
    tot_h = f'<div class="tot">{esc(tot)}<span class="muted">{esc(over)}</span></div>'
    if fold:
        lt = LP_T.get(C.lang_of(cfg)) or LP_T["en"]
        nd = len({x["date"] for x in r["rows"]})
        return tot_h + f'<details class="lpd" data-k="d{esc(r["pid"])}"><summary>{esc(lt["days"].format(n=nd))}</summary>' + "".join(out) + "</details>"
    return "".join(out) + tot_h


def status_html(cfg, r):
    t = tx(cfg)
    s = t["st"][r["status"]] + ((": " + r["why"]) if r["status"] == "ret" and r["why"] else "")
    if r.get("how"):
        s = t["st_" + r["how"]]
    if r["status"] == "chg":
        ds = [f'{t["day"][datetime.date.fromisoformat(x["date"]).weekday()]} {x["date"][8:10]}.{x["date"][5:7]}' for x in r["rows"] if x.get("after")]
        if r.get("chg_more"):
            ds.append(t["chg_more"])
        if ds:
            s = t["chg_l"].format(d=", ".join(ds))
    p = t["pay"][r["pay"]].format(d=r["paid_at"][8:10] + "." + r["paid_at"][5:7] if r["paid_at"] else "")
    return f'<span class="st {r["status"]}">{esc(s)}</span>' + (f' <span class="st pay">{esc(p)}</span>' if p else "")


CSS = (".wr{padding:8px 0;border-bottom:1px solid var(--line,#e5e7eb)}.wr span{margin:0 6px}.wr span.hs{display:block;margin:2px 0;color:#b45309;font-weight:700}@media (prefers-color-scheme:dark){.wr span.hs{color:#fbbf24}}.bo{color:#4A9928}"
       ".nt{color:var(--ink);opacity:.85;font-style:italic;margin-top:2px}.nav2 a,.wr a,#wkp details>div>a{color:var(--acc,#8B5CF6)}.yr{display:block;text-decoration:none;color:var(--ink)}.tot{margin-top:10px;font-weight:700}.st{display:inline-block;border-radius:8px;padding:2px 8px;background:#f3f3f3;color:#1A365D;font-size:14px;margin:2px 0}"
       ".wr.hit{background:rgba(139,92,246,.14);border-radius:8px;padding-left:6px}.st.ok{background:#e7f5e1;color:#2f6b14}.st.ret,.st.chg{background:#fdecec;color:#991b1b}.st.sub{background:#fff7e0;color:#7a5a00}.st.pay{background:#ede9fe;color:#5b21b6}"
       "button.sm{margin:6px 6px 0 0;padding:6px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;font-size:14px}"
       ".fm input,.fm select{display:block;width:100%;margin:6px 0;padding:8px;font-size:16px;box-sizing:border-box}"
       ".two{display:flex;gap:6px}.two input{flex:1}.nav2{display:flex;gap:12px;flex-wrap:wrap;margin:6px 0}"
       # the way to the week or the year before and after: two big keys for a thumb, not two small words
       ".wnav{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0 14px}.wnav a{display:flex;align-items:center;justify-content:center;text-align:center;min-height:56px;padding:6px 10px;"
       "border:2px solid var(--acc,#8B5CF6);border-radius:12px;background:var(--card);color:var(--ink);font-size:17px;font-weight:700;line-height:1.2;text-decoration:none}")

JS = """(function(){var K=%s,T=%s,V=%s;function post(d){return fetch('/m/week/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){if(r.status===403){location.reload();return {ok:false,err:T.signin}}return r.json()})}
var mt=0;function msg(s){var m=document.getElementById('msg');if(!m){alert(s);return}m.textContent=s;m.style.display='flex';clearTimeout(mt);mt=setTimeout(function(){m.style.display='none'},3000)}
function form(f){var d={};f.querySelectorAll('[name]').forEach(function(i){if(i.type!=='file')d[i.name]=i.value});return d}
function bind(){document.querySelectorAll('#wkp [data-op]').forEach(function(b){b.onclick=function(){var d=JSON.parse(b.getAttribute('data-op'));function go(){
if(b.hasAttribute('data-form'))Object.assign(d,form(document.getElementById(b.getAttribute('data-form'))));
post(d).then(function(r){if(r.ok){msg(r.msg||T.ok);fresh(true)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})}
if(b.hasAttribute('data-ask'))fkAsk(b.getAttribute('data-ask'),'',function(v){d.why=v;go()});else go()}});
}
function dirty(){var a=document.activeElement;if(a&&/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName))return true;var d=false;document.querySelectorAll('#wkp input').forEach(function(i){if(i.id!=='lpq'&&(i.type==='file'?i.files.length:(i.type!=='date'&&i.value)))d=true});return d}
/* what was open stays open by whose it is, not by its place: a person moves between the groups */
function opened(w){var n={};return [].map.call(w.querySelectorAll('details'),function(x){var l=x.closest('details.lp'),z=x.closest('details.odz'),k;
if(x===l)k=x.getAttribute('data-k');else if(l)k=l.getAttribute('data-k')+'/'+(x.getAttribute('data-k')||'');else if(x===z){for(var h=x.previousElementSibling;h&&!h.matches('.odh');)h=h.previousElementSibling;k=x.className+(x.matches('.end')||!h?'':h.firstElementChild.textContent)}else k='-';
n[k]=(n[k]||0)+1;return [k+'#'+n[k],x.open]})}
var busy=false;function fresh(force){if(busy||(!force&&(document.visibilityState!=='visible'||dirty())))return;busy=true;
fetch(location.pathname+location.search,{headers:{'X-Floktron-Key':K,'X-Floktron-Part':'1'}}).then(function(r){if(r.status===403){location.reload();return null}return r.ok?r.json():null}).then(function(r){busy=false;if(!r||(!force&&r.v===V)||(!force&&dirty()))return;
var w=document.getElementById('wkp'),op=opened(w);V=r.v;w.innerHTML=r.html;var nw=opened(w);w.querySelectorAll('details').forEach(function(x,i){var k=nw[i][0],o=force?null:op.filter(function(y){return y[0]===k})[0];if(o)x.open=o[1]});bind()}).catch(function(){busy=false})}
bind();setInterval(function(){fresh(false)},20000);document.addEventListener('visibilitychange',function(){fresh(false)});
})();"""
JS_T = {"en": dict(ok="Done ✓", fail="Did not work", offline="No connection", signin="Sign in again…"),
        "ru": dict(ok="Готово ✓", fail="Не получилось", offline="Нет связи", signin="Нужно войти заново…"),
        "lv": dict(ok="Gatavs ✓", fail="Neizdevās", offline="Nav savienojuma", signin="Jāpiesakās vēlreiz…")}


def page_me(cfg, u, wk):
    t = tx(cfg)
    r = week(cfg, u["id"], wk)
    pv, nx = (wk - datetime.timedelta(days=7)).isoformat(), (wk + datetime.timedelta(days=7)).isoformat()
    lead = bool(my_people(cfg, u))
    head = (f'<div class="nav2"><a href="/m">{t["back"]}</a>' + (f'<a href="/m/week/team?w={wk.isoformat()}">{t["tm"]}</a>' if lead else "") + f'<a href="/m/week/year?y={wk.year}">{t["yr"]}</a></div>'
            f'<h2>{t["me"]} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
            f'<div class="wnav"><a href="/m/week?w={pv}">{t["prev"]}</a><a href="/m/week?w={nx}">{t["next"]}</a></div>')
    btn = _op({"op": "submit", "wk": r["wk"]}, t["sub"], "b y") if r["status"] in ("draft", "ret") and (r["rows"] or r["bonus"]) else ""
    shut, today = r["status"] in ("ok", "chg"), datetime.date.today()
    dates = sorted({x["date"] for x in r["rows"]}) if shut else [x.isoformat() for x in (wk + datetime.timedelta(days=k) for k in range(7)) if x <= today]
    nform = ""
    if dates and not shut:
        pick = next((x["date"] for x in reversed(r["rows"]) if x["stop"]), dates[-1])          # the day most likely meant
        opts = "".join(f'<option value="{d}"{" selected" if d == pick else ""}>{t["day"][datetime.date.fromisoformat(d).weekday()]} {d[8:10]}.{d[5:7]}</option>' for d in dates)
        hrs = (f'<select name="min" aria-label="{esc(t["x_h"])}"><option value="0">{esc(t["x_0"])}</option>'
                               + "".join(f'<option value="{m}">{signed(m, cfg)}</option>' for m in [*range(15, X_MAX + 1, 15), *range(-15, X_MIN - 1, -15)]) + "</select>")
        nform = (f'<details class="card"><summary><b>{t["note_b"]}</b></summary><div class="fm" id="ntf"><select name="date">{opts}</select>{hrs}'
                 + _op({"op": "note", "wk": r["wk"]}, t["note_send"], "b v", form="ntf") + "</div></details>")
    return (head + f'<div class="card">{status_html(cfg, r)}' + week_html(cfg, r, u) + (f'<div class="row">{btn}</div>' if btn else "") + "</div>"
            + nform + f'<div class="muted" style="margin-top:10px">{t["note"]}</div>')


def page_year(cfg, u, pid, y):
    t = tx(cfg)
    W_ = year(cfg, pid, y)
    pu = C.people(cfg).get(pid) or archived(cfg).get(pid) or {}
    name = (C.full_name(pu) if C.sees_book(u) else pu.get("name")) or pid      # 1.1.5: work name (name in the books)
    own = pid == u["id"]
    q = "" if own else "&pid=" + urllib.parse.quote(pid)
    out = [f'<div class="nav2"><a href="/m/week">{t["me"]}</a></div><h2>{t["yr_h"].format(y=y)}{"" if own else " · " + esc(name)}</h2>'
           f'<div class="wnav"><a href="/m/week/year?y={y - 1}{q}">← {y - 1}</a>' + (f'<a href="/m/week/year?y={y + 1}{q}">{y + 1} →</a>' if y < datetime.date.today().year else "") + "</div>"]
    if not W_:
        out.append(f'<div class="card muted">{t["yr_none"]}</div>')
    else:
        out.append('<div class="card"><b>' + esc(t["yr_tot"].format(t=_hm(sum(r["total"] for r in W_), cfg), a=sum(r["status"] != "ok" for r in W_),
                                                                p=sum(r["pay"] == "wait" for r in W_))) + "</b></div>")
        for r in W_:
            href = f'/m/week?w={r["wk"]}' if own else f'/m/week/team?w={r["wk"]}'
            out.append(f'<a class="card yr" href="{href}"><b>{r["wk"][8:10]}.{r["wk"][5:7]}–{r["end"][8:10]}.{r["end"][5:7]}</b> · {_hm(r["total"], cfg)}'
                       + (f' <span class="muted">(+{_hm(r["extra"], cfg)})</span>' if r["extra"] else "") + f' {status_html(cfg, r)}'
                       + "</a>")
    out.append(f'<div class="muted" style="margin-top:10px">{t["yr_keep"]}</div>')
    return "".join(out)


def page_team(cfg, u, wk):
    t = tx(cfg)
    P = my_people(cfg, u)
    pay = can_pay(u)
    pv, nx = (wk - datetime.timedelta(days=7)).isoformat(), (wk + datetime.timedelta(days=7)).isoformat()
    L, D = read(cfg), all_days(cfg)
    gone, live = left_weeks(cfg, u, L, D), list(P)      # who left, with hours in this very week
    G = {pid: p for pid, (p, wks) in gone.items() if wk in wks}
    P = {**P, **G}
    out = [f'<div class="nav2"><a href="/m">{t["back"]}</a>' + (f'<a href="/m/week?w={wk.isoformat()}">{t["me"]}</a>' if u.get("time") else "") + "</div>"
           + f'<h2>{t["tm"]} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
           f'<div class="wnav"><a href="/m/week/team?w={pv}">{t["prev"]}</a><a href="/m/week/team?w={nx}">{t["next"]}</a></div>']
    lt = LP_T.get(C.lang_of(cfg)) or LP_T["en"]
    ask = {}                                           # the other weeks with hours that wait for this viewer: a line leads to each
    for pid in live:
        for x in explanations(L, pid, "0000", "9999") if can_answer(cfg, u, pid) else []:
            if not x["ans"]:
                ask[wk_of(x["date"])] = ask.get(wk_of(x["date"]), 0) + 1
    for pid, (_, wks) in gone.items():                 # and the weeks of who left that nobody approved
        for m in wks if can_lead(cfg, u, pid) else []:
            ask[m] = ask.get(m, 0) + waits(week(cfg, pid, m, L=L, D=D), True)
    out += [f'<a class="card yr" href="/m/week/team?w={m.isoformat()}" style="display:flex"><b style="flex:1">{m:%d.%m}–{m + datetime.timedelta(days=6):%d.%m.%Y}</b><span>{n}</span></a>'
            for m, n in sorted(ask.items()) if m != wk and n]
    if P:
        out.append(f'<div class="lph"><b>{esc(lt["ppl"].format(n=len(P)))}</b> <span class="muted" id="lpn"></span></div>'
                   f'<input id="lpq" class="lpq" type="search" autocomplete="off" placeholder="{esc(lt["find"])}">' +
                   f'<div class="muted" id="lp0" style="display:none;margin:8px 2px">{esc(lt["none"])}</div>')
    out.append(_me_tile(cfg, u, wk, lt, L, D, opn=not P))
    lo, W_ = LO.tx(cfg), {pid: week(cfg, pid, wk, L=L, D=D) for pid in P}
    sent = {x["pid"]: str(x.get("ts") or "") for x in L if x["op"] == "submit" and x.get("wk") == wk.isoformat() and x.get("pid") in P}

    def part(pid):
        """0 — waits for a check, 1 — for the pay (only for whoever ticks it), 2 — not handed in yet, 3 — nothing is left to do."""
        r = W_[pid]
        return 0 if waits(r, pid in G) or r["held"] or r["ask"] else 2 if r["status"] != "ok" else 1 if pay and r["pay"] == "wait" else 3
    S, K = {pid: part(pid) for pid in P}, ([], [], [], [])
    acc = pay and not is_mgr(u)                                # the accountant: the pay is their own step, the check is not
    order = sorted(P, key=lambda i: str(P[i].get("name") or i).lower())
    order.sort(key=lambda i: sent.get(i, "") if S[i] == 0 else "", reverse=True)
    order = [i for g in ((1, 0, 2, 3) if acc else (0, 1, 2, 3)) for i in order if S[i] == g]
    for nr, pid in enumerate(order, 1):
        p, r = P[pid], W_[pid]
        lead = can_lead(cfg, u, pid)
        b = ""
        lead = lead and (r["status"] not in ("ok", "chg") or is_mgr(u))      # 1.0.8: an approved week is closed — only the manager changes it
        if lead and r["status"] in ("sub", "chg", "draft", "ret") and (r["rows"] or r["bonus"]):
            b += (_op({"op": "approve", "pid": pid, "wk": r["wk"]}, t["appr"]) if not (r["held"] or r["ask"]) else "") + (_op({"op": "return", "pid": pid, "wk": r["wk"]}, t["ret"], ask=t["ret_ask"]) if pid not in G else "")
        if pay and r["status"] == "ok":
            b += _op({"op": "unpaid" if r["pay"] == "paid" else "paid", "pid": pid, "wk": r["wk"]}, t["unpaid"] if r["pay"] == "paid" else t["paid"])
        tools = ""
        if lead and auto(cfg) and r["status"] in ("ok", "chg"):     # 1.1.0: a closed week — only a correction, into the open week
            cid = f"cr{pid}"
            tools = (f'<details><summary>{t["corr"]}</summary><div class="fm" id="{esc(cid)}"><div class="muted">{esc(t["corr_h"])}</div>'
                     f'<select name="min">' + "".join(f'<option value="{m}"{" selected" if m == 60 else ""}>{"−" if m < 0 else "+"}{_hm(abs(m), cfg)}</option>'
                                                       for m in list(range(-480, 0, 15)) + list(range(15, 481, 15))) + "</select>"
                     f'<input name="why" placeholder="{esc(t["corr_why"])}">' + _op({"op": "corr", "pid": pid, "wk": r["wk"]}, t["corr"], form=cid) + "</div></details>")
        elif lead:
            fid, bid = f"fx{pid}", f"bn{pid}"
            tools = (f'<details><summary>{t["fix"]}</summary><div class="fm" id="{esc(fid)}"><input type="date" name="date" value="{r["wk"]}">'
                     f'<div class="two"><input name="start" placeholder="{t["start"]} 08:00"><input name="end" placeholder="{t["end"]} 17:00"></div>'
                     f'<input name="why" placeholder="{esc(t["fix_why"])}">' + _op({"op": "fix", "pid": pid, "wk": r["wk"]}, t["fix"], form=fid) + "</div></details>"
                     f'<details><summary>{t["bonus"]}</summary><div class="fm" id="{esc(bid)}"><input type="date" name="date" value="{r["wk"]}">'
                     f'<select name="min">' + "".join(f'<option value="{m}">{_hm(m, cfg)}</option>' for m in range(15, 481, 15)) + "</select>"
                     f'<input name="why" placeholder="{esc(t["bonus_why"])}">' + _op({"op": "bonus", "pid": pid, "wk": r["wk"]}, t["bonus"], form=bid) + "</div></details>")
        K[S[pid]].append(_tile(cfg, u, nr, pid, p, r, S[pid], lt,
                         week_html(cfg, r, u, lead, fold=True) + _by_html(cfg, r, lt) + (f'<div class="row">{b}</div>' if b else "") + f'<div><a href="/m/week/year?y={wk.year}&pid={urllib.parse.quote(pid)}">{t["yr"].split(" ")[0]} {wk.year}</a></div>' + tools))
    top = [LO.group(cfg, lo["sub"], K[0]), LO.group(cfg, lo["pay"], K[1])]
    out += (top[::-1] if acc else top) + [LO.group(cfg, lo["nosub"], K[2]) if wk < monday(datetime.date.today()) or K[0] or K[1] or K[3] else LO.more(cfg, K[2]), LO.done(cfg, K[3], lo["ok"])]
    if not P:
        out.append(f'<div class="card muted">—</div>')
    return "".join(out)


# ---------------------------------------------------------------- the team page for 150–200 people: search, numbered tiles, write / call
LP_T = {"en": dict(ppl="👷 People: {n}", find="🔎 Find: first or last name",
                   none="Nobody found.", dn="days {n}", found="· found {n}", days="📅 Days of the week · marked {n} of 7",
                   write="Write privately", call="Call", wait="⏳ waits for a check", opening="Opening the conversation…", call_q="Call: ", by="✅ Approved: {n} · {d} · 🔒 week closed", by0="✅ Approved · {d} · 🔒 week closed", me="Me", no_time="no work time kept", no_rc="No receipts of yours this week.", my="🗓 My week", self="nobody approves their own hours or receipts"),
        "ru": dict(ppl="👷 Людей: {n}", find="🔎 Имя или фамилия",
                   none="Никого не найдено.", dn="дней {n}", found="· найдено {n}", days="📅 Дни недели · отмечено {n} из 7",
                   write="Написать лично", call="Позвонить", wait="⏳ ждёт проверки", opening="Переписка открывается…", call_q="Позвонить: ", by="✅ Утвердил(а): {n} · {d} · 🔒 неделя закрыта", by0="✅ Утверждено · {d} · 🔒 неделя закрыта", me="Я", no_time="без учёта часов", no_rc="Своих чеков за эту неделю нет.", my="🗓 Моя неделя", self=""),
        "lv": dict(ppl="👷 Cilvēki: {n}", find="🔎 Meklēt: vārds vai uzvārds",
                   none="Neviens nav atrasts.", dn="dienas {n}", found="· atrasti {n}", days="📅 Nedēļas dienas · atzīmētas {n} no 7",
                   write="Rakstīt privāti", call="Zvanīt", wait="⏳ gaida pārbaudi", opening="Atveru saraksti…", call_q="Zvanīt: ", by="✅ Apstiprināja: {n} · {d} · 🔒 nedēļa slēgta", by0="✅ Apstiprināts · {d} · 🔒 nedēļa slēgta", me="Es", no_time="darba laiks netiek uzskaitīts", no_rc="Šonedēļ jūsu čeku nav.", my="🗓 Mana nedēļa", self="sev neviens neko neapstiprina")}


def _mark(cfg, r, lt, part=None):
    """One mark on a line, never two: it waits for a check, or how far the week is. part — the group the line stands in (page_team): what the
    name of the group says is not said again; what exactly waits is seen when the line is opened."""
    if part in (0, 1) or (part == 2 and r["status"] == "draft") or (part == 3 and r["pay"] == "none"):
        return ""
    if r["status"] in ("sub", "chg") or r["status"] == "ok" and (r["held"] or r["ask"]):      # not handed in, returned — the step of the person: it stays in sight
        return f'<span class="st sub">{esc(lt["wait"])}</span>'
    h = status_html(cfg, r)
    return h[h.index('<span class="st pay">'):] if '<span class="st pay">' in h else h      # the pay comes after the approval: it says both


def _me_tile(cfg, u, wk, lt, L=None, D=None, opn=False):
    """«Me»: one's own hours (if work time is kept) and one's own receipts of the week, even without hours; view only — nobody approves for oneself."""
    pid = u.get("id") or ""
    r = week(cfg, pid, wk, L=L, D=D) if u.get("time") else None
    rc = []
    try:
        import receipts as RC
        if RC.enabled(cfg):
            a, b = wk.isoformat(), (wk + datetime.timedelta(days=6)).isoformat()
            rc = [x for x in RC.mine(cfg, pid) if a <= str(x["day"] or "") <= b]
            tr = RC.tx(cfg)
    except Exception:
        rc = []
    tot = sum(float(x["amount"] or 0) for x in rc)
    ln = (f'<b>{_hm(r["total"], cfg)}</b> · {esc(lt["dn"].format(n=len({x["date"] for x in r["rows"]})))} {_mark(cfg, r, lt)}' if r else esc(lt["no_time"]))
    if rc:
        ln += f' · 🧾 {len(rc)} · {tot:.2f} €'.replace(".", ",")
    rows = "".join(f'<div class="row" id="r{x["id"]}">🧾 {str(x["day"])[8:10]}.{str(x["day"])[5:7]} · {esc(x["place"] or "")} · {float(x["amount"] or 0):.2f} € · '
                   f'<span class="muted">{esc(tr["st"].get(x["state"], x["state"]))}</span> <a href="/m/receipts?g=mine#r{x["id"]}">→</a></div>' for x in rc)
    inner = ((week_html(cfg, r, u, False, fold=True) + _by_html(cfg, r, lt)) if r else "") + (rows or f'<div class="muted">{esc(lt["no_rc"])}</div>')
    inner += f'<div class="muted" style="margin-top:8px"><a href="/m/week?w={wk.isoformat()}">{esc(lt["my"])}</a>{" · " + esc(lt["self"]) if lt["self"] else ""}</div>'
    nm = esc(u.get("name") or pid)
    return (f'<details class="lp lpme" data-k="pme" data-q="{esc(_search_key(u.get("name") or pid))}"{" open" if opn else ""}><summary><span class="sn">{esc(lt["me"])}</span>'
            f'<span class="lpm"><span class="lpn0">{nm}</span><span class="lps">{ln}</span></span><span class="lpx"><span class="lpa" aria-hidden="true"></span></span></summary>'
            f'<div class="lpi">{inner}</div></details>')


def _by_html(cfg, r, lt):
    """Who approved the week and when: the accountant counts by the approved week."""
    if not r.get("by_at"):
        return ""
    who = (C.people(cfg).get(r["by"]) or {}).get("name") or ""
    d = r["by_at"]
    when = f"{d[8:10]}.{d[5:7]} {d[11:16]}".strip()
    return f'<div class="lpby">{esc(lt["by"].format(n=who, d=when) if who else lt["by0"].format(d=when))}</div>'


def _search_key(text):
    """The search key of a name: the chat's key (Cyrillic ↔ Latin) plus the consonants of each word, so «Поляков» finds «Poļakovs» and «Polyakov»."""
    import team_chat as TC
    s = str(text or "")
    return TC.fz_q(s) + " " + " ".join(re.sub("[aeiou]", "", TC.fz(w)) for w in s.split())


def _links(cfg, u, pid):
    """(may write privately, may call) — by the rules of the team chat and of calls."""
    try:
        import team_chat as TC
        P = TC.people(cfg)
        if pid == u["id"] or not TC.can_dm(cfg, u["id"], pid, P):
            return False, False
        Z = TC._calls()
        return True, bool(Z.ok_user(cfg, u["id"], P) and Z.ok_user(cfg, pid, P))
    except Exception:
        return False, False


def _tile(cfg, u, nr, pid, p, r, part, lt, inner):
    """One person: a rounded tile with a number, closed; the name opens the private conversation."""
    dm, zv = _links(cfg, u, pid)
    nm = esc((C.full_name(p) if C.sees_book(u) else p.get("name")) or pid)      # 1.1.5: the manager sees both names
    name = (f'<button type="button" class="lpn" data-dm="{esc(pid)}" title="{esc(lt["write"])}">{nm}</button>' if dm else f'<span class="lpn0">{nm}</span>')
    acts = ((f'<button type="button" class="lpb1" data-dm="{esc(pid)}" title="{esc(lt["write"])}">💬</button>' if dm else "")
            + (f'<button type="button" class="lpb1" data-dm="{esc(pid)}" data-zv="1" title="{esc(lt["call"])}">📞</button>' if zv else ""))
    if r["status"] == "chg" or r["how"] == "auto" or part == 0 and (r["status"] == "ret" or r["held"] or r["ask"]):      # what exactly waits, closed by the deadline: inside, not on the line
        why = status_html(cfg, r) if r["status"] != "sub" else ""
        why += f' <span class="st chg">{esc(SC.tx(C.lang_of(cfg))["wait_m"])}</span>' if r["held"] else ""
        why += f' <span class="st chg">💬 {esc(tx(cfg)["x_wait"])}</span>' if r["ask"] else ""
        inner = f'<div style="margin:8px 0 4px">{why}</div>' + inner
    q = esc(_search_key((C.full_name(p) if C.sees_book(u) else p.get("name")) or pid) + " " + str(nr))
    return (f'<details class="lp" data-k="p{esc(pid)}" data-q="{q}"><summary><span class="sn">{nr}</span>'
            f'<span class="lpm">{name}<span class="lps"><b>{_hm(r["total"], cfg)}</b> · {esc(lt["dn"].format(n=len({x["date"] for x in r["rows"]})))} {_mark(cfg, r, lt, part)}</span></span>'
            f'<span class="lpx">{acts}<span class="lpa" aria-hidden="true"></span></span></summary><div class="lpi">{inner}</div></details>')


LP_CSS = (".lph{display:flex;align-items:baseline;gap:8px;margin:10px 2px 6px;font-size:17px}"
          ".lpq{width:100%;box-sizing:border-box;font:inherit;font-size:18px;padding:13px 12px;border:2px solid var(--ink,#1A365D);border-radius:12px;min-height:52px;background:var(--card,#fff);color:var(--ink,#1A365D);margin-bottom:6px}"
          "details.lp{border:2px solid var(--ink,#1A365D);border-radius:12px;margin:8px 0;background:var(--card,#fff)}"
          "details.lp>summary{list-style:none;display:flex;align-items:center;gap:10px;padding:10px 12px;min-height:52px;margin:0;color:var(--ink,#1A365D);cursor:pointer}"
          "details.lp>summary::-webkit-details-marker{display:none}"
          ".lp .sn{flex:none;min-width:26px;height:26px;line-height:26px;text-align:center;border-radius:13px;background:#1A365D;color:#fff;font-size:13px;font-weight:700;padding:0 4px;box-sizing:border-box}"
          ".lpm{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}"
          ".lpn,.lpn0{font:inherit;font-size:18px;font-weight:700;color:var(--ink,#1A365D);text-align:left;background:none;border:0;padding:0;margin:0;cursor:pointer}"
          ".lpn{text-decoration:underline;text-decoration-color:var(--line,#ddd);text-underline-offset:4px}.lps{font-size:13px;opacity:.8}.lps .st{font-size:12px}"
          ".lpx{flex:none;display:flex;align-items:center;gap:6px}"
          ".lpb1{font-size:20px;line-height:1;padding:8px 10px;border:1px solid var(--line,#ddd);border-radius:12px;background:var(--card,#fff);color:var(--ink,#1A365D);cursor:pointer}"
          "details.lp.lpme{border-color:#4A9928}.lpme .sn{background:#4A9928}"
          ".lpby{margin:8px 0 4px;font-size:14px;font-weight:600;color:#4A9928}"
          ".lpa{display:inline-flex;align-items:center;justify-content:center;min-width:42px;height:38px;box-sizing:border-box;border:2px solid var(--ink,#1A365D);border-radius:12px;background:var(--card,#fff);color:var(--ink,#1A365D);font-size:18px;font-weight:700;font-variant-emoji:text}"
          ".lpa::after{content:'▼'}details.lp[open]>summary .lpa::after{content:'▲'}details.lp[open]>summary .lpa{background:var(--ink,#1A365D);color:var(--card,#fff)}"
          "details.lp[open]>summary{border-bottom:1px solid var(--line,#ddd)}.lpi{padding:4px 12px 12px}details.lpd>summary{margin:10px 0 4px;font-weight:600;cursor:pointer}"
          "@media(max-width:420px){.lpb1{padding:7px 8px;font-size:18px}.lpn,.lpn0{font-size:17px}}")

LP_JS = r"""(function(K,LT){function sk(w){return fkFz(w).replace(/[aeiou]/g,'')}
function hit(d,v){return v.split(/\s+/).every(function(w){if(!w||fkHit(d,w))return true;var k=sk(w);return k.length>=3&&d.indexOf(k)>=0})}
var LQ='',SO='fkLpOpen';function rd(){try{return JSON.parse(sessionStorage.getItem(SO)||'[]')}catch(e){return[]}}
function sv(){try{sessionStorage.setItem(SO,JSON.stringify([].map.call(document.querySelectorAll('details.lp[open],details.lpd[open]'),function(d){return d.getAttribute('data-k')})))}catch(e){}}
function f(auto){var q=document.getElementById('lpq');if(!q)return;var v=(q.value||'').trim().toLowerCase(),k=0,last=null;LQ=q.value;
 [].forEach.call(document.querySelectorAll('details.lp'),function(d){var h=!v||hit(d.getAttribute('data-q')||'',v);d.style.display=h?'':'none';if(h){k++;last=d}});
 [].forEach.call(document.querySelectorAll('details.odz'),function(z){if(v){if(!z.hasAttribute('data-w'))z.setAttribute('data-w',z.open?1:0);z.open=true}else if(z.hasAttribute('data-w')){z.open=z.getAttribute('data-w')==='1';z.removeAttribute('data-w')}});
 document.getElementById('lp0').style.display=k?'none':'';document.getElementById('lpn').textContent=v?LT.found.replace('{n}',k):'';if(auto&&v&&k===1&&!last.open)last.open=true}
function hs(){var h=location.hash.slice(1);if(!h)return;var e=document.getElementById(h);if(!e)return;for(var p=e.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;setTimeout(function(){e.scrollIntoView({block:'center'})},60)}
function msg(s){var m=document.getElementById('msg');if(!m)return;m.textContent=s;m.style.display='flex';setTimeout(function(){m.style.display='none'},3000)}
function bind(){var q=document.getElementById('lpq');if(!q)return;if(q.value!==LQ)q.value=LQ;q.oninput=function(){f(true)};var o=rd();
 [].forEach.call(document.querySelectorAll('details[data-k]'),function(d){if(o.indexOf(d.getAttribute('data-k'))>=0)d.open=true;d.addEventListener('toggle',sv)});f(false);
 [].forEach.call(document.querySelectorAll('#wkp [data-dm]'),function(b){b.onclick=function(e){e.preventDefault();e.stopPropagation();msg(LT.opening);
  fetch('/m/chat/open',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify({to:b.getAttribute('data-dm')})}).then(function(r){return r.json()})
  .then(function(r){if(r.ok&&r.id)location.href='/m/chat/c?id='+encodeURIComponent(r.id)+(b.getAttribute('data-zv')?'#call':'');else msg(r.err||'—')}).catch(function(){msg('—')})}})}
var w=document.getElementById('wkp');if(w&&window.MutationObserver)new MutationObserver(function(){if(document.getElementById('lpq')&&!document.getElementById('lpq').oninput)bind()}).observe(w,{childList:true});
bind();hs();window.addEventListener('hashchange',hs)})(%s,%s);"""


def counts(cfg, u, today=None):
    """What waits for this viewer: weeks to check, weeks to pay."""
    today = today or datetime.date.today()
    P, L, D = my_people(cfg, u), read(cfg), all_days(cfg)
    n = dict(sub=0, pay=0, held=0, expl=0)
    for pid in P:
        lead = can_lead(cfg, u, pid)
        if can_answer(cfg, u, pid):                    # whatever the week: it waits until somebody decides
            n["expl"] += sum(not x["ans"] for x in explanations(L, pid, "0000", "9999"))
        for k in range(0, 5):
            r = week(cfg, pid, monday(today) - datetime.timedelta(days=7 * k), L=L, D=D)
            n["held"] += len(r["held"]) if can_decide(cfg, u, pid) else 0
            n["sub"] += lead and r["status"] in ("sub", "chg")
            n["pay"] += can_pay(u) and r["pay"] == "wait"
    for pid, (_, wks) in left_weeks(cfg, u, L, D, today).items():      # who left: the last hours wait until they are approved
        lead = can_lead(cfg, u, pid)
        for wk in wks:
            r = week(cfg, pid, wk, L=L, D=D)
            n["expl"] += len(r["ask"]) if can_answer(cfg, u, pid) else 0
            n["held"] += len(r["held"]) if can_decide(cfg, u, pid) else 0
            n["sub"] += lead and waits(r, True)
            n["pay"] += can_pay(u) and r["pay"] == "wait" and wk >= monday(today) - datetime.timedelta(days=28)
    return n

# ---------------------------------------------------------------- the dashboard on the office computer
DT = {
    "en": dict(title="Hour weeks", sub="weeks to check", pay="waiting for pay", open="Open the weeks of the team →",
               note="", this="this week", last="last week"),
    "ru": dict(title="Часовые недели", sub="недель на проверку", pay="ждут оплаты", open="Открыть недели команды →",
               note="", this="эта неделя", last="прошлая неделя"),
    "lv": dict(title="Stundu nedēļas", sub="nedēļas pārbaudei", pay="gaida apmaksu", open="Atvērt komandas nedēļas →",
               note="", this="šī nedēļa", last="pagājusī nedēļa"),
}


def dash(cfg, today=None):
    """For the dashboard on the office computer (the manager's view): who has which week, and what waits. Hours and statuses, never amounts."""
    if not enabled(cfg):
        return None
    P = people(cfg)
    if not P:
        return None
    today = today or datetime.date.today()
    mgr = {"id": "", "manager": True}
    t, L, D = tx(cfg), read(cfg), all_days(cfg)
    d = DT.get(C.lang_of(cfg)) or DT["en"]
    rows = []
    for pid in sorted(P, key=lambda k: str(P[k].get("name") or k).lower()):
        for k, lab in ((0, d["this"]), (1, d["last"])):
            r = week(cfg, pid, monday(today) - datetime.timedelta(days=7 * k), L=L, D=D)
            if k and r["status"] == "draft" and not r["total"]:
                continue
            bits = [t["st"][r["status"]]] + ([t["pay"][r["pay"]].format(d=".".join(reversed(r["paid_at"][5:10].split("-"))))] if r["pay"] != "none" else [])
            rows.append({"name": r["full"], "wk": lab, "h": _hm(r["total"], cfg), "st": " · ".join(b for b in bits if b),
                         "lvl": "wait" if r["status"] in ("sub", "chg") or r["pay"] == "wait" else "ok" if r["status"] == "ok" else "idle"})
    n = counts(cfg, mgr, today)
    return {"n": n, "rows": rows, "port": int(C.ccfg(cfg)["web"]["port"]), "L": d, "wait": n["sub"]}


def line_done(cfg, u, it):
    """Has this line done its job? «A week waits for your check» and «an explanation waits» — when nothing of the kind waits
    any more; «your week was returned» — when no week of the person is returned any more."""
    text = str(it.get("text") or "")
    if it.get("buttons") or not GO_RX.match(str(it.get("go") or "")):
        return False
    if text in [L["sub"] for L in NT.values()]:
        return not counts(cfg, u)["sub"]
    if text in [L["expl"] for L in NT.values()]:
        return not counts(cfg, u)["expl"]
    if text in [L["ret"] for L in NT.values()] and u["id"] in people(cfg):
        L, D, now = read(cfg), all_days(cfg), monday(datetime.date.today())
        return not any(week(cfg, u["id"], now - datetime.timedelta(days=7 * k), L=L, D=D)["status"] == "ret" for k in range(5))
    return False


def card(cfg, u):
    """A line on the main /m page: my week and, for a lead / the manager / the accountant, what waits."""
    if not enabled(cfg):
        return ""
    c = _card(cfg, u)
    return f'<h2>{tx(cfg)["title"]}</h2>' + c if c else ""


def _card(cfg, u):
    if not enabled(cfg):
        return ""
    t = tx(cfg)
    out = ""
    if u.get("time") and u["id"] in people(cfg):
        r = week(cfg, u["id"], monday(datetime.date.today()))
        out += (f'<a class="card" href="/m/week" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["me"]} · {_hm(r["total"], cfg)} · '
                f'{esc(t["st"][r["status"]])} →</a>')
    if my_people(cfg, u):
        n = counts(cfg, u)
        bits = [f"{t[k]}: {n[v]}" for k, v in (("w_sub", "sub"), ("w_pay", "pay")) if n[v]] + ([f'{SC.tx(C.lang_of(cfg))["w_held"]}: {n["held"]}'] if n["held"] else []) + ([f'{t["x_b"]}: {n["expl"]}'] if n["expl"] else [])
        out += (f'<a class="card" href="/m/week/team" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["tm"]}'
                + (f' · {esc(" · ".join(bits))}' if bits else "") + " →</a>")
    return out


def tg_line(cfg, pid, public_url=""):
    """The Telegram /hours answer gets one more line: this week, its status, pay."""
    if not enabled(cfg) or pid not in people(cfg):
        return ""
    t = tx(cfg)
    r = week(cfg, pid, monday(datetime.date.today()))
    p = t["pay"][r["pay"]].format(d=r["paid_at"][8:10] + "." + r["paid_at"][5:7] if r["paid_at"] else "")
    s = t["tg"].format(a=r["wk"][8:10] + "." + r["wk"][5:7], b=r["end"][8:10] + "." + r["end"][5:7], w=_hm(r["worked"], cfg),
                       bo=t["tg_bo"].format(b=_hm(r["extra"], cfg)) if r["extra"] else "", st=t["st"][r["status"]],
                       pay=(" · " + p) if p else "")
    if public_url:
        s += "\n" + t["tg_more"].format(u=public_url.rstrip("/") + "/m/week")
    return s


def pid_of_chat(cfg, chat_id):
    """The page person of a Telegram chat: worktime_who / tg_chat equal to the chat id. Two people with one chat → ''."""
    c = str(chat_id)
    found = [pid for pid, u in people(cfg).items() if c in (str(u.get("worktime_who") or ""), str(u.get("tg_chat") or ""))]
    return found[0] if len(found) == 1 else ""


# ---------------------------------------------------------------- the web paths
def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """The paths /m/week… — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    t = tx(cfg)
    if not enabled(cfg) or not (u["id"] in people(cfg) or my_people(cfg, u) or can_pay(u)):
        return h._send(404, "not found", "text/plain")
    if tunnel and not pk.enabled(u["id"]):                     # from outside — only with sign-in protection
        import team_chat as TC
        if method == "GET" and path in ("/m/week", "/m/week/team", "/m/week/year"):
            return h._send(200, TC.lock_page(cfg, shell))
        return TC.locked(h, method)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    if method == "GET":
        if path in ("/m/week", "/m/week/team", "/m/week/year"):
            wk = wk_of(q.get("w"))
            if path == "/m/week/year":
                pid = q.get("pid") or u["id"]
                if pid not in {**left(cfg), **people(cfg)} or not (pid == u["id"] or can_lead(cfg, u, pid) or can_pay(u)):
                    return h._send(404, "not found", "text/plain")
                y = int(q["y"]) if re.match(r"^20\d\d$", q.get("y") or "") else datetime.date.today().year
                inner = page_year(cfg, u, pid, y)
            else:
                inner = page_me(cfg, u, wk) if path == "/m/week" and u["id"] in people(cfg) else page_team(cfg, u, wk)
            import team_chat as TC
            ver = hashlib.sha256(inner.encode()).hexdigest()[:16]
            if h.headers.get("X-Floktron-Part"):                # the page asks for its own content: fresh without a reload
                import page_guide as GD
                k = "team_week" if path == "/m/week/team" else "year" if path == "/m/week/year" else "week"
                return J(200, {"v": ver, "html": GD.bare(cfg, k, inner) if C.lang_of(cfg) in GD.T else inner})
            nonce = secrets.token_urlsafe(12)
            inner = f'<div id="wkp">{inner}</div>'
            js = ask_field.JS + JS % (TC._js(u["key"]), TC._js(JS_T.get(C.lang_of(cfg)) or JS_T["en"]), TC._js(ver))
            if path == "/m/week/team":                          # 1.0.8: search, tiles, write / call from the team page
                js += TC.FZ_JS + LP_JS % (TC._js(u["key"]), TC._js(LP_T.get(C.lang_of(cfg)) or LP_T["en"]))
            js += TC._calls().js(cfg, u)                        # 1.1.4: «you are being called» with «Answer» is seen on the week too
            csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'"
            return h._send(200, shell(cfg, t["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}{LP_CSS if path == '/m/week/team' else ''}</style>"), extra={"Content-Security-Policy": csp})
        return h._send(404, "not found", "text/plain")
    import team_chat as TC
    if method != "POST" or not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    if path != "/m/week/api":
        return h._send(404, "not found", "text/plain")
    try:
        d = json.loads(h._body(8000) or "{}")
    except ValueError:
        d = None
    if not isinstance(d, dict):
        return J(400, {"ok": False, "err": t["e_bad"]})
    err, msg = act(cfg, u, d)
    return J(200 if not err else 400, {"ok": not err, "err": err, "msg": msg})
