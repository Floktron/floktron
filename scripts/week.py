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
import shift_check as SC
import worktime as W
import at_rest  # 1.1.8: each line on disk in the encrypted form

RX_WK = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RX_ID = re.compile(r"^[0-9a-f]{16}$")
_L = threading.Lock()

TX = {
    "en": dict(title="My week", note_b="💬 Explain a day", note_ph="e.g. drove between three sites, 2 h on the road", note_send="Save the note", note_ok="Note saved ✓", note_l="💬 {x}", yr="📚 My year", yr_h="📚 Year {y}",
               yr_tot="Hours {t} · weeks waiting for a check {a} · waiting for pay {p}", yr_none="No weeks with marks this year.", yr_keep="Your weeks stay here — you can come back to any week of the year.",
               team="Team week", back="← Tasks", prev="← Previous week", next="Next week →", me="🗓 My week", tm="👷 Team week",
               sub="📤 Submit the week", sub_ok="Week submitted ✓", appr="✅ Approve", ret="↩ Return", ret_ask="What is wrong? (the member sees it)",
               paid="💶 Paid", unpaid="↺ Not paid", paid_ok="Marked: paid", fix="✏️ Correct a day", fix_why="Reason (the member sees it)",
               bonus="➕ Extra hours", bonus_why="For what (the member sees it)", rm="✖ remove", rm_ask="Why remove?",
               st=dict(draft="not submitted", sub="⏳ submitted — waiting for a check", ok="✅ approved", ret="↩ returned", chg="✏️ changed after approval — waiting for a check"),
               pay=dict(none="", wait="⏳ waiting for pay", paid="💶 paid {d}"),
               day=["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], worked="worked", lunch="🍽 lunch −{m}", fixed="✏️ corrected: {why}", noend="⚠️ no end mark — the lead corrects it",
               open="⏱ still on", total="Worked {w} · extra {b} · total {t}", over="over the norm {o} (norm {n})", nothing="No marks this week.",
               bonus_l="➕ {h} · {d} · {why} ({by})", who_ret="↩ returned: {why}",
               note="The record is kept for pay: marks, corrections with a reason. It is kept on the company's computer.",
               e_closed="The week is approved and closed — only the manager changes it.", e_self="Your own hours are corrected and approved by your lead or the manager.", e_right="Not yours to change.", e_bad="Not understood.", e_min="From 15 minutes to 8 hours, in steps of 15 minutes.", e_why="The reason is missing.", e_time="Time as HH:MM.", e_done="Done already.",
               people="People", w_sub="waiting for a check", w_pay="waiting for pay", start="start", end="end", tg="🗓 Week {a}–{b}: {w} worked{bo} · {st}{pay}", tg_bo=" + {b} extra", tg_more="More: {u}"),
    "ru": dict(title="Моя неделя", note_b="💬 Пояснить день", note_ph="напр.: ездил между тремя объектами, 2 ч в дороге", note_send="Сохранить пояснение", note_ok="Пояснение сохранено ✓", note_l="💬 {x}", yr="📚 Мой год", yr_h="📚 Год {y}",
               yr_tot="Часов {t} · недель ждут проверки {a} · ждут оплаты {p}", yr_none="В этом году недель с отметками нет.", yr_keep="Ваши недели остаются здесь — к любой неделе года можно вернуться.",
               team="Неделя бригады", back="← Дела", prev="← Прошлая неделя", next="Следующая неделя →", me="🗓 Моя неделя", tm="👷 Неделя бригады",
               sub="📤 Подать неделю", sub_ok="Неделя подана ✓", appr="✅ Утвердить неделю", ret="↩ Вернуть", ret_ask="Что не так? (участник увидит)",
               paid="💶 Выплачено", unpaid="↺ Не выплачено", paid_ok="Отмечено: выплачено", fix="✏️ Исправить день", fix_why="Причина (участник увидит)",
               bonus="➕ Доп. часы", bonus_why="За что (участник увидит)", rm="✖ убрать", rm_ask="Почему убрать?",
               st=dict(draft="не подана", sub="⏳ подана — ждёт проверки", ok="✅ утверждена", ret="↩ возвращена", chg="✏️ изменена после утверждения"),
               pay=dict(none="", wait="⏳ ждёт оплаты", paid="💶 выплачено {d}"),
               day=["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"], worked="отработано", lunch="🍽 обед −{m}", fixed="✏️ исправлено: {why}", noend="⚠️ нет отметки ухода — исправит бригадир",
               open="⏱ идёт", total="Отработано {w} · доп. часы {b} · к учёту {t}", over="сверх нормы {o} (норма {n})", nothing="Отметок за эту неделю нет.",
               bonus_l="➕ {h} · {d} · {why} ({by})", who_ret="↩ возвращена: {why}",
               note="Учёт ведётся для оплаты: отметки, правки с причиной. Хранится на компьютере фирмы.",
               e_closed="Неделя утверждена и закрыта — изменить её может только управляющий.", e_self="Свои часы исправляет и утверждает бригадир или управляющий.", e_right="Это действие вам недоступно.", e_bad="Не понял запрос.", e_min="От 15 минут до 8 часов, шаг 15 минут.", e_why="Причина не указана.", e_time="Время в виде ЧЧ:ММ.", e_done="Уже сделано.",
               people="Люди", w_sub="ждут проверки", w_pay="ждут оплаты", start="начало", end="конец", tg="🗓 Неделя {a}–{b}: отработано {w}{bo} · {st}{pay}", tg_bo=" + доп. {b}", tg_more="Подробно: {u}"),
    "lv": dict(title="Mana nedēļa", note_b="💬 Paskaidrot dienu", note_ph="piem.: braucu starp trim objektiem, 2 st. ceļā", note_send="Saglabāt paskaidrojumu", note_ok="Paskaidrojums saglabāts ✓", note_l="💬 {x}", yr="📚 Mans gads", yr_h="📚 Gads {y}",
               yr_tot="Stundas {t} · nedēļas gaida pārbaudi {a} · gaida izmaksu {p}", yr_none="Šajā gadā nedēļu ar atzīmēm nav.", yr_keep="Jūsu nedēļas paliek šeit — pie jebkuras gada nedēļas var atgriezties.",
               team="Brigādes nedēļa", back="← Uzdevumi", prev="← Iepriekšējā nedēļa", next="Nākamā nedēļa →", me="🗓 Mana nedēļa", tm="👷 Brigādes nedēļa",
               sub="📤 Iesniegt nedēļu", sub_ok="Nedēļa iesniegta ✓", appr="✅ Apstiprināt", ret="↩ Atgriezt", ret_ask="Kas nav pareizi? (dalībnieks redzēs)",
               paid="💶 Izmaksāts", unpaid="↺ Nav izmaksāts", paid_ok="Atzīmēts: izmaksāts", fix="✏️ Labot dienu", fix_why="Iemesls (dalībnieks redzēs)",
               bonus="➕ Papildu stundas", bonus_why="Par ko (dalībnieks redzēs)", rm="✖ noņemt", rm_ask="Kāpēc noņemt?",
               st=dict(draft="nav iesniegta", sub="⏳ iesniegta — gaida pārbaudi", ok="✅ apstiprināta", ret="↩ atgriezta", chg="✏️ mainīta pēc apstiprināšanas — gaida pārbaudi"),
               pay=dict(none="", wait="⏳ gaida izmaksu", paid="💶 izmaksāts {d}"),
               day=["P", "O", "T", "C", "Pk", "S", "Sv"], worked="nostrādāts", lunch="🍽 pusdienas −{m}", fixed="✏️ labots: {why}", noend="⚠️ nav beigu atzīmes — labos brigadieris",
               open="⏱ notiek", total="Nostrādāts {w} · papildu {b} · kopā {t}", over="virs normas {o} (norma {n})", nothing="Šajā nedēļā atzīmju nav.",
               bonus_l="➕ {h} · {d} · {why} ({by})", who_ret="↩ atgriezta: {why}",
               note="Uzskaite tiek veikta samaksai: atzīmes, labojumi ar iemeslu. Glabājas uzņēmuma datorā.",
               e_closed="Nedēļa apstiprināta un slēgta — mainīt to var tikai vadītājs.", e_self="Savas stundas labo un apstiprina brigadieris vai vadītājs.", e_right="Šī darbība jums nav pieejama.", e_bad="Pieprasījums nav saprasts.", e_min="No 15 minūtēm līdz 8 stundām, solis 15 minūtes.", e_why="Iemesls nav norādīts.", e_time="Laiks formā HH:MM.", e_done="Jau izdarīts.",
               people="Cilvēki", w_sub="gaida pārbaudi", w_pay="gaida izmaksu", start="sākums", end="beigas", tg="🗓 Nedēļa {a}–{b}: nostrādāts {w}{bo} · {st}{pay}", tg_bo=" + papildu {b}", tg_more="Sīkāk: {u}"),
}


TX2 = {   # what changed after an approval
    "en": dict(
               st_auto="✅ accepted — the deadline passed", st_self="✅ approved at once — the manager's own week", corr="➕ Correction", corr_why="What is corrected (the member sees it)",
               corr_l="✏️ correction for the week of {w}: {h} · {why} ({by})", e_corr="The week is closed. A «➕ Correction» goes into the open week.",
               corr_h="The week is closed. A correction is a line in the open week — it goes into this month.",
               d_new="✏️ new after the approval — not checked yet", d_edit="✏️ changed after the approval — not checked yet",
               chg_l="✏️ after the approval: {d} — waiting for a check", chg_more="extra hours changed"),
    "ru": dict(
               st_auto="✅ принята — срок вышел", st_self="✅ утверждена сразу — неделя управляющего", corr="➕ Поправка", corr_why="Что исправляется (человек видит)",
               corr_l="✏️ поправка к неделе {w}: {h} · {why} ({by})", e_corr="Неделя закрыта. «➕ Поправка» попадает в открытую неделю.",
               corr_h="Неделя закрыта. Поправка — строка в открытой неделе, идёт в этот месяц.",
               d_new="✏️ новый день после утверждения", d_edit="✏️ изменён после утверждения",
               chg_l="✏️ после утверждения: {d}", chg_more="изменены доп. часы"),
    "lv": dict(
               st_auto="✅ pieņemta — termiņš beidzies", st_self="✅ apstiprināta uzreiz — vadītāja nedēļa", corr="➕ Labojums", corr_why="Kas tiek labots (cilvēks redz)",
               corr_l="✏️ labojums nedēļai {w}: {h} · {why} ({by})", e_corr="Nedēļa slēgta. «➕ Labojums» nonāk atvērtajā nedēļā.",
               corr_h="Nedēļa slēgta. Labojums ir rinda atvērtajā nedēļā — tas iet šajā mēnesī.",
               d_new="✏️ jauna diena pēc apstiprināšanas — vēl nav pārbaudīta", d_edit="✏️ mainīta pēc apstiprināšanas — vēl nav pārbaudīta",
               chg_l="✏️ pēc apstiprināšanas: {d} — gaida pārbaudi", chg_more="mainītas papildu stundas"),
}
NT = {    # one fixed line to the person who acts next — no names, hours or amounts
    "en": dict(sub="🗓 A week waits for your check — «Team week».", appr="🗓 Your week is approved.", ret="🗓 Your week was returned — see why in «My week».",
               paid="💶 Your week is marked paid."),
    "ru": dict(sub="🗓 Неделя ждёт вашей проверки — «Неделя бригады».", appr="🗓 Ваша неделя утверждена и закрыта.", ret="🗓 Вашу неделю вернули — причина в «Моей неделе».",
               paid="💶 Ваша неделя отмечена как выплаченная."),
    "lv": dict(sub="🗓 Nedēļa gaida jūsu pārbaudi — «Brigādes nedēļa».", appr="🗓 Jūsu nedēļa apstiprināta.", ret="🗓 Jūsu nedēļa atgriezta — iemesls «Manā nedēļā».",
               paid="💶 Jūsu nedēļa atzīmēta kā izmaksāta."),
}
TELL_TO = {"sub": "/m/week/team", "appr": "/m/week", "ret": "/m/week", "paid": "/m/week"}   # the signal opens the place where the thing waits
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


def people(cfg):
    """{pid: person} who keep work time (channels.people with time: true)."""
    return {pid: u for pid, u in C.people(cfg).items() if u.get("time")}


def chain(cfg, pid):
    """Everyone above the person along reports_to."""
    raw, out, cur = raw_people(cfg), [], pid
    for _ in range(12):
        nxt = str((raw.get(cur) or {}).get("reports_to") or "")
        if not nxt or nxt in out or nxt == pid:
            break
        out.append(nxt)
        cur = nxt
    return out


def is_mgr(u):
    return bool((u or {}).get("manager"))


def can_lead(cfg, viewer, pid):
    """Approve, return, correct, add hours — never to oneself."""
    if not viewer or viewer["id"] == pid:
        return False
    return is_mgr(viewer) or viewer["id"] in chain(cfg, pid)


def can_pay(viewer):
    return bool(viewer and (is_mgr(viewer) or viewer.get("accountant")))


def my_people(cfg, viewer):
    P = people(cfg)
    if can_pay(viewer) and not is_mgr(viewer):
        return {k: v for k, v in P.items() if k != viewer["id"]}
    return {k: v for k, v in P.items() if can_lead(cfg, viewer, k)}


# ---------------------------------------------------------------- the week of one person
def lunch_cfg(cfg, pid):
    w = cfg.get("worktime") or {}
    own = (raw_people(cfg).get(pid) or {}).get("lunch_min")
    m = own if isinstance(own, int) else w.get("lunch_min", 0)
    return max(0, min(120, int(m or 0))), float(w.get("lunch_after_h", 6))


def _done(rows):
    return [r for r in rows if r.get("state") not in ("work", "pause")]      # a shift still on is checked once it ends


def _snap(rows, bonus):
    return {"d": {r["date"]: [r["start"], r["end"], r["worked"]] for r in _done(rows)}, "b": sorted(b["id"] + ":" + str(b["min"]) for b in bonus)}


def _sig(rows, bonus):
    s = json.dumps([[r["date"], r["start"], r["end"], r["worked"]] for r in _done(rows)] + [[b["id"], b["min"]] for b in bonus], sort_keys=True)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def week(cfg, pid, wk, now=None, L=None, D=None):
    """Everything about one person's week: rows, extra hours, totals, status."""
    now = now or datetime.datetime.now()
    u = people(cfg).get(pid) or C.people(cfg).get(pid) or {"worktime_who": pid, "name": pid}
    who = str(u.get("worktime_who") or pid)
    w = W.wcfg(cfg)
    a, b = wk.isoformat(), (wk + datetime.timedelta(days=6)).isoformat()
    D = D if D is not None else all_days(cfg, now)
    rows = [dict(r) for r in D if r["who"] == who and a <= r["date"] <= b]
    lm, after = lunch_cfg(cfg, pid)
    for r in rows:
        r["lunch"] = 0
        if lm and r["state"] == "done" and r["worked"] > after * 60 and r["pause"] < lm:
            r["lunch"] = min(lm - r["pause"], r["worked"])
        r["net"] = max(0, r["worked"] - r["lunch"])
        r["fix"] = next((f[1]["why"] for f in r["flags"] if f[0] == "fix"), None)
    L = L if L is not None else read(cfg)
    notes = {x["date"]: x.get("text", "") for x in L if x["op"] == "note" and x.get("pid") == pid and a <= x.get("date", "") <= b}
    for r in rows:
        r["note"] = notes.get(r["date"], "")
    gone = {x["ref"] for x in L if x["op"] == "bonus_rm"}
    bonus = [x for x in L if x["op"] in ("bonus", "corr") and x.get("pid") == pid and a <= x.get("date", "") <= b and x["id"] not in gone]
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
    worked = sum(r["net"] for r in rows)
    extra = sum(x["min"] for x in bonus)
    how = "self" if st and st[-1]["op"] == "approve" and st[-1].get("by") == "⚙" else ""
    held = [r for r in rows if r["held"]]                 # not confirmed: nothing here is accepted by silence
    if status in ("draft", "sub", "ret") and auto(cfg) and now.date() >= deadline(wk) and not held:   # 1.1.0: silence is consent
        status, why, how = "ok", "", "auto"
    paid = pay[-1] if pay and pay[-1]["op"] == "paid" else None
    payst = "paid" if paid else ("wait" if status == "ok" and (worked + extra or how != "auto") else "none")
    dh = (raw_people(cfg).get(pid) or {}).get("day_hours")   # 1.0.8: the contract in «Team» → questionnaire: hours a day, or «no norm»
    norm = 10 ** 9 if dh == "free" else int(float(dh) * 5 * 60) if isinstance(dh, (int, float)) and 1 <= dh <= 12 else int(w.get("week_hours", 40) * 60)
    return dict(pid=pid, held=held, name=u.get("name") or pid, full=C.full_name(u) or pid, wk=a, end=b, rows=rows, bonus=bonus,
                worked=worked, extra=extra, total=worked + extra, over=max(0, worked + extra - norm), norm=norm,
                status=status, why=why, sig=sig, how=how, chg_more=chg_more, pay=payst, paid_at=(paid or {}).get("ts", "")[:10],
                by=(st[-1].get("by") or "") if st and st[-1]["op"] == "approve" else "",
                by_at=st[-1].get("ts", "") if st and st[-1]["op"] == "approve" else "")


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


def _reclose(cfg, viewer, pid, wk, now=None):
    """1.0.8: the manager changed a closed week — it stays approved (by them) with the new totals; nobody else reopens it."""
    r = week(cfg, pid, wk, now)
    if r["status"] == "chg" and is_mgr(viewer):
        append(cfg, {"op": "approve", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"], "sig": r["sig"], "snap": _snap(r["rows"], r["bonus"])})


def _held_err(cfg, r):
    return SC.tx(C.lang_of(cfg))["e_held"].format(d=", ".join(sorted({SC.dm(x) for x in r["held"]})))


def can_decide(cfg, viewer, pid):
    """Was it work, on a day of leave: the manager; about the manager's own day — the manager too, nobody is above."""
    return is_mgr(viewer) and (pid != viewer["id"] or not leads_of(cfg, pid))


def _held_html(cfg, r, x, viewer):
    """The state of a shift that is not confirmed, and the one field or the two buttons that settle it."""
    s, pid = SC.tx(C.lang_of(cfg)), r["pid"]
    own = pid == viewer.get("id")
    base = {"pid": pid, "date": x["date"], "start": x["start"], "wk": r["wk"]}
    out = ""
    if x["held"] == "end":
        out = f'<span class="hs">{esc(s["not"])}</span>'
        if own or can_lead(cfg, viewer, pid):
            fid = f'hl{pid}{x["date"]}{x["start"].replace(":", "")}'
            out += f'<div class="hl" id="{esc(fid)}"><label>{esc(s["left"])}<input type="time" name="time"></label>' + _op(dict(base, op="left"), s["save"], "b w", form=fid) + "</div>"
    elif x["held"] == "away":
        out = f'<span class="hs">{esc(s["wait_m"])}</span>'
        if can_decide(cfg, viewer, pid):
            out = '<div class="row">' + _op(dict(base, op="yes"), s["was"], "b y") + _op(dict(base, op="no"), s["wasnt"], "b w") + "</div>"
    return out


def act(cfg, viewer, d, now=None):
    """One button of /m/week → ('', message) or (error, '')."""
    t = tx(cfg)
    op = d.get("op")
    pid = str(d.get("pid") or viewer["id"])
    P = people(cfg)
    if pid not in P:
        return t["e_bad"], ""
    wk = wk_of(d.get("wk"))
    if op == "submit":
        if pid != viewer["id"]:
            return t["e_right"], ""
        if week(cfg, pid, wk, now)["status"] in ("ok", "chg"):      # 1.0.8: an approved week is closed — handed in once
            return t["e_closed"], ""
        r = week(cfg, pid, wk, now)
        if any(x["held"] == "end" for x in r["held"]):
            return _held_err(cfg, r), ""
        append(cfg, {"op": "submit", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"]})
        up = leads_of(cfg, pid)
        if not up and week(cfg, pid, wk, now)["held"]:
            return _held_err(cfg, week(cfg, pid, wk, now)), ""
        if not up:                                     # 1.1.0: nobody above (the manager's own week) — approved at once
            r = week(cfg, pid, wk, now)
            append(cfg, {"op": "approve", "pid": pid, "wk": wk.isoformat(), "by": "⚙", "sig": r["sig"], "snap": _snap(r["rows"], r["bonus"])})
            return "", t["st_self"]
        for x in up:
            tell(cfg, x, "sub")
        return "", t["sub_ok"]
    if op == "note":                                   # the member explains their own day (the road between sites, why 10 h)
        date = str(d.get("date") or "")
        if pid != viewer["id"]:
            return t["e_right"], ""
        if not RX_WK.match(date):
            return t["e_bad"], ""
        append(cfg, {"op": "note", "pid": pid, "date": date, "text": _txt(d.get("text"), 300), "by": pid})
        return "", t["note_ok"]
    if op in ("left", "yes", "no"):                    # a shift that is not confirmed (scripts/shift_check.py)
        date, start = str(d.get("date") or ""), str(d.get("start") or "")
        if not RX_WK.match(date):
            return t["e_bad"], ""
        own = pid == viewer["id"]
        if not (can_lead(cfg, viewer, pid) or own) or (op != "left" and not can_decide(cfg, viewer, pid)):
            return t["e_right"], ""
        who, by, lang = str(P[pid].get("worktime_who") or pid), f"page:{viewer['id']}", C.lang_of(cfg)
        if op == "left":
            return SC.left(cfg, who, date, start, str(d.get("time") or ""), by, lang, now)
        return SC.decide(cfg, who, date, start, op, by, lang, now)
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
        if r["held"]:
            return _held_err(cfg, r), ""
        append(cfg, {"op": "approve", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"], "sig": r["sig"], "snap": _snap(r["rows"], r["bonus"])})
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
        if not RX_WK.match(date) or not (s or e) or any(x and not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", x) for x in (s, e)):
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
        if not RX_WK.match(date):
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
    names = {k: v.get("name") or k for k, v in C.people(cfg).items()}
    out = []
    for x in r["rows"]:
        d = datetime.date.fromisoformat(x["date"])
        tag = []
        if x["state"] in ("work", "pause") and not x["held"]:
            tag.append(t["open"])
        if x.get("away"):                              # a crew lead sees only «away»: health and private reasons are not theirs
            s = SC.tx(C.lang_of(cfg))
            tag.append("🗓 " + (s["kinds"][x["away"]] if can_pay(viewer) or viewer.get("id") == r["pid"] else s["away"]))
        if x["word"] == "no":
            tag.append(SC.tx(C.lang_of(cfg))["wasnt"])
        if x["state"] == "noend" and not x["held"]:
            tag.append(t["noend"])
        if x["lunch"]:
            tag.append(t["lunch"].format(m=_hm(x["lunch"], cfg)))
        if x["fix"] is not None:
            tag.append(t["fixed"].format(why=x["fix"] or "—"))
        if x.get("after"):
            tag.append(t["d_new"] if x["after"] == "new" else t["d_edit"])
        tm = f'{x["start"]}–{x["end"] or "…"}'
        out.append(f'<div class="wr{" hit" if x.get("after") else ""}"><b>{t["day"][d.weekday()]} {d:%d.%m}</b> <span>{tm}</span> <b>{("—" if x["state"] == "noend" else _hm(x["unconf"], cfg)) if x["held"] else _hm(x["net"], cfg)}</b>'
                   + (f'<div class="muted">{esc(" · ".join(tag))}</div>' if tag else "")
                   + (_held_html(cfg, r, x, viewer) if x["held"] else "")
                   + (f'<div class="nt">{esc(t["note_l"].format(x=x["note"]))}</div>' if x.get("note") else "") + "</div>")
    if not out:
        out.append(f'<div class="muted">{t["nothing"]}</div>')
    for b in r["bonus"]:
        if b["op"] == "corr":                          # 1.1.0: a line for a closed week, signed
            h = ("−" if b["min"] < 0 else "+") + _hm(abs(b["min"]), cfg)
            w = datetime.date.fromisoformat(b["corr"])
            out.append(f'<div class="wr bo">{esc(t["corr_l"].format(w=f"{w:%d.%m}", h=h, why=b["why"], by=names.get(b["by"], b["by"])))}</div>')
            continue
        rm = _op({"op": "bonus_rm", "pid": r["pid"], "id": b["id"]}, t["rm"], ask=t["rm_ask"]) if lead else ""
        out.append(f'<div class="wr bo">{esc(t["bonus_l"].format(h=_hm(b["min"], cfg), d=b["date"][8:10] + "." + b["date"][5:7], why=b["why"], by=names.get(b["by"], b["by"])))} {rm}</div>')
    tot = t["total"].format(w=_hm(r["worked"], cfg), b=_hm(r["extra"], cfg), t=_hm(r["total"], cfg))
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


CSS = (".wr{padding:8px 0;border-bottom:1px solid var(--line,#e5e7eb)}.wr span{margin:0 6px}.bo{color:#4A9928}"
       ".nt{color:var(--ink);opacity:.85;font-style:italic;margin-top:2px}.nav2 a,.wr a,#wkp details>div>a{color:var(--acc,#8B5CF6)}.yr{display:block;text-decoration:none;color:var(--ink)}.tot{margin-top:10px;font-weight:700}.st{display:inline-block;border-radius:8px;padding:2px 8px;background:#f3f3f3;color:#1A365D;font-size:14px;margin:2px 0}"
       ".wr.hit{background:rgba(139,92,246,.14);border-radius:8px;padding-left:6px}.st.ok{background:#e7f5e1;color:#2f6b14}.st.ret,.st.chg{background:#fdecec;color:#991b1b}.st.sub{background:#fff7e0;color:#7a5a00}.st.pay{background:#ede9fe;color:#5b21b6}"
       "button.sm{margin:6px 6px 0 0;padding:6px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;font-size:14px}"
       ".fm input,.fm select{display:block;width:100%;margin:6px 0;padding:8px;font-size:16px;box-sizing:border-box}"
       ".two{display:flex;gap:6px}.two input{flex:1}.nav2{display:flex;gap:12px;flex-wrap:wrap;margin:6px 0}"
       # the way to the week or the year before and after: two big keys for a thumb, not two small words
       ".wnav{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0 14px}.wnav a{display:flex;align-items:center;justify-content:center;text-align:center;min-height:56px;padding:6px 10px;"
       "border:2px solid var(--acc,#8B5CF6);border-radius:12px;background:var(--card);color:var(--ink);font-size:17px;font-weight:700;line-height:1.2;text-decoration:none}"
        ".lvgo{display:flex;align-items:center;justify-content:center;min-height:48px;box-sizing:border-box;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink);font-weight:600;text-decoration:none;margin:8px 0}")

JS = """(function(){var K=%s,T=%s,V=%s;function post(d){return fetch('/m/week/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){if(r.status===403){location.reload();return {ok:false,err:T.signin}}return r.json()})}
var mt=0;function msg(s){var m=document.getElementById('msg');if(!m){alert(s);return}m.textContent=s;m.style.display='flex';clearTimeout(mt);mt=setTimeout(function(){m.style.display='none'},3000)}
function form(f){var d={};f.querySelectorAll('[name]').forEach(function(i){if(i.type!=='file')d[i.name]=i.value});return d}
function bind(){document.querySelectorAll('#wkp [data-op]').forEach(function(b){b.onclick=function(){var d=JSON.parse(b.getAttribute('data-op'));function go(){
if(b.hasAttribute('data-form'))Object.assign(d,form(document.getElementById(b.getAttribute('data-form'))));
post(d).then(function(r){if(r.ok){msg(r.msg||T.ok);fresh(true)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})}
if(b.hasAttribute('data-ask'))fkAsk(b.getAttribute('data-ask'),'',function(v){d.why=v;go()});else go()}});
}
function dirty(){var a=document.activeElement;if(a&&/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName))return true;var d=false;document.querySelectorAll('#wkp input').forEach(function(i){if(i.id!=='lpq'&&(i.type==='file'?i.files.length:(i.type!=='date'&&i.value)))d=true});return d}
var busy=false;function fresh(force){if(busy||(!force&&(document.visibilityState!=='visible'||dirty())))return;busy=true;
fetch(location.pathname+location.search,{headers:{'X-Floktron-Key':K,'X-Floktron-Part':'1'}}).then(function(r){if(r.status===403){location.reload();return null}return r.ok?r.json():null}).then(function(r){busy=false;if(!r||(!force&&r.v===V)||(!force&&dirty()))return;
var w=document.getElementById('wkp'),op=[];w.querySelectorAll('details').forEach(function(x){op.push(x.open)});V=r.v;w.innerHTML=r.html;w.querySelectorAll('details').forEach(function(x,i){if(i<op.length&&!force)x.open=op[i]});bind()}).catch(function(){busy=false})}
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
    import leave as LV
    head = (f'<div class="nav2"><a href="/m">{t["back"]}</a>' + (f'<a href="/m/week/team?w={wk.isoformat()}">{t["tm"]}</a>' if lead else "") + f'<a href="/m/week/year?y={wk.year}">{t["yr"]}</a></div>'
            f'<h2>{t["me"]} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
            f'<div class="wnav"><a href="/m/week?w={pv}">{t["prev"]}</a><a href="/m/week?w={nx}">{t["next"]}</a></div>')
    btn = _op({"op": "submit", "wk": r["wk"]}, t["sub"], "b y") if r["status"] in ("draft", "ret") and r["rows"] and not any(x["held"] == "end" for x in r["held"]) else ""
    dates = sorted({x["date"] for x in r["rows"]})
    nform = ""
    if dates:
        opts = "".join(f'<option value="{d}">{t["day"][datetime.date.fromisoformat(d).weekday()]} {d[8:10]}.{d[5:7]}</option>' for d in dates)
        nform = (f'<details class="card"><summary><b>{t["note_b"]}</b></summary><div class="fm" id="ntf"><select name="date">{opts}</select>'
                 f'<input name="text" maxlength="300" placeholder="{esc(t["note_ph"])}">' + _op({"op": "note", "wk": r["wk"]}, t["note_send"], "b v", form="ntf") + "</div></details>")
    form = nform
    return (head + f'<div class="card">{status_html(cfg, r)}' + week_html(cfg, r, u) + (f'<div class="row">{btn}</div>' if btn else "") + "</div>"
            + LV.link(cfg, u) + form + f'<div class="muted" style="margin-top:10px">{t["note"]}</div>')


def page_year(cfg, u, pid, y):
    t = tx(cfg)
    W_ = year(cfg, pid, y)
    pu = C.people(cfg).get(pid) or {}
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
    out = [f'<div class="nav2"><a href="/m">{t["back"]}</a>' + (f'<a href="/m/week?w={wk.isoformat()}">{t["me"]}</a>' if u.get("time") else "") + "</div>"
           + f'<h2>{t["tm"]} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
           f'<div class="wnav"><a href="/m/week/team?w={pv}">{t["prev"]}</a><a href="/m/week/team?w={nx}">{t["next"]}</a></div>']
    lt = LP_T.get(C.lang_of(cfg)) or LP_T["en"]
    if P:
        out.append(f'<div class="lph"><b>{esc(lt["ppl"].format(n=len(P)))}</b> <span class="muted" id="lpn"></span></div>'
                   f'<input id="lpq" class="lpq" type="search" autocomplete="off" placeholder="{esc(lt["find"])}">'
                   f'<div class="muted" style="margin:0 2px 4px">{esc(lt["find_h"])}</div><div class="muted" id="lp0" style="display:none;margin:8px 2px">{esc(lt["none"])}</div>')
    out.append(_me_tile(cfg, u, wk, lt, L, D, opn=not P))
    for nr, (pid, p) in enumerate(sorted(P.items(), key=lambda kv: str(kv[1].get("name") or kv[0]).lower()), 1):
        r = week(cfg, pid, wk, L=L, D=D)
        lead = can_lead(cfg, u, pid)
        b = ""
        lead = lead and (r["status"] not in ("ok", "chg") or is_mgr(u))      # 1.0.8: an approved week is closed — only the manager changes it
        if lead and r["status"] in ("sub", "chg", "draft", "ret") and r["rows"]:
            b += (_op({"op": "approve", "pid": pid, "wk": r["wk"]}, t["appr"]) if not r["held"] else "") + _op({"op": "return", "pid": pid, "wk": r["wk"]}, t["ret"], ask=t["ret_ask"])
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
        out.append(_tile(cfg, u, nr, pid, p, r, lead, lt,
                         week_html(cfg, r, u, lead, fold=True) + _by_html(cfg, r, lt) + (f'<div class="row">{b}</div>' if b else "") + f'<div><a href="/m/week/year?y={wk.year}&pid={urllib.parse.quote(pid)}">{t["yr"].split(" ")[0]} {wk.year}</a></div>' + tools))
    if not P:
        out.append(f'<div class="card muted">—</div>')
    return "".join(out)


# ---------------------------------------------------------------- the team page for 150–200 people: search, numbered tiles, write / call
LP_T = {"en": dict(ppl="👷 People: {n}", find="🔎 Find: first or last name", find_h="Latin or Cyrillic letters, or a part of the name: «gul».",
                   none="Nobody found.", dn="days {n}", found="· found {n}", days="📅 Days of the week · marked {n} of 7",
                   write="Write privately", call="Call", wait="🗓 waits for your check", opening="Opening the conversation…", call_q="Call: ", by="✅ Approved: {n} · {d} · 🔒 week closed", by0="✅ Approved · {d} · 🔒 week closed", me="Me", no_time="no work time kept", no_rc="No receipts of yours this week.", my="🗓 My week", self="nobody approves their own hours or receipts"),
        "ru": dict(ppl="👷 Людей: {n}", find="🔎 Найти: имя или фамилия", find_h="Можно латиницей или кириллицей, можно часть: «гул», «gul».",
                   none="Никого не найдено.", dn="дней {n}", found="· найдено {n}", days="📅 Дни недели · отмечено {n} из 7",
                   write="Написать лично", call="Позвонить", wait="🗓 ждёт проверки", opening="Открываю переписку…", call_q="Позвонить: ", by="✅ Утвердил(а): {n} · {d} · 🔒 неделя закрыта", by0="✅ Утверждено · {d} · 🔒 неделя закрыта", me="Я", no_time="без учёта часов", no_rc="Своих чеков за эту неделю нет.", my="🗓 Моя неделя", self="себе никто ничего не подтверждает"),
        "lv": dict(ppl="👷 Cilvēki: {n}", find="🔎 Meklēt: vārds vai uzvārds", find_h="Var latīņu vai kirilicas burtiem, var daļu: «gul».",
                   none="Neviens nav atrasts.", dn="dienas {n}", found="· atrasti {n}", days="📅 Nedēļas dienas · atzīmētas {n} no 7",
                   write="Rakstīt privāti", call="Zvanīt", wait="🗓 gaida pārbaudi", opening="Atveru saraksti…", call_q="Zvanīt: ", by="✅ Apstiprināja: {n} · {d} · 🔒 nedēļa slēgta", by0="✅ Apstiprināts · {d} · 🔒 nedēļa slēgta", me="Es", no_time="darba laiks netiek uzskaitīts", no_rc="Šonedēļ jūsu čeku nav.", my="🗓 Mana nedēļa", self="sev neviens neko neapstiprina")}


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
    ln = (f'<b>{_hm(r["total"], cfg)}</b> · {esc(lt["dn"].format(n=len({x["date"] for x in r["rows"]})))} {status_html(cfg, r)}' if r else esc(lt["no_time"]))
    if rc:
        ln += f' · 🧾 {len(rc)} · {tot:.2f} €'.replace(".", ",")
    rows = "".join(f'<div class="row" id="r{x["id"]}">🧾 {str(x["day"])[8:10]}.{str(x["day"])[5:7]} · {esc(x["place"] or "")} · {float(x["amount"] or 0):.2f} € · '
                   f'<span class="muted">{esc(tr["st"].get(x["state"], x["state"]))}</span> <a href="/m/receipts?g=mine#r{x["id"]}">→</a></div>' for x in rc)
    inner = ((week_html(cfg, r, u, False, fold=True) + _by_html(cfg, r, lt)) if r else "") + (rows or f'<div class="muted">{esc(lt["no_rc"])}</div>')
    inner += f'<div class="muted" style="margin-top:8px"><a href="/m/week?w={wk.isoformat()}">{esc(lt["my"])}</a> · {esc(lt["self"])}</div>'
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


def _tile(cfg, u, nr, pid, p, r, lead, lt, inner):
    """One person: a rounded tile with a number, closed; the name opens the private conversation."""
    dm, zv = _links(cfg, u, pid)
    nm = esc((C.full_name(p) if C.sees_book(u) else p.get("name")) or pid)      # 1.1.5: the manager sees both names
    name = (f'<button type="button" class="lpn" data-dm="{esc(pid)}" title="{esc(lt["write"])}">{nm}</button>' if dm else f'<span class="lpn0">{nm}</span>')
    acts = ((f'<button type="button" class="lpb1" data-dm="{esc(pid)}" title="{esc(lt["write"])}">💬</button>' if dm else "")
            + (f'<button type="button" class="lpb1" data-dm="{esc(pid)}" data-zv="1" title="{esc(lt["call"])}">📞</button>' if zv else ""))
    badge = f' <span class="st sub">{esc(lt["wait"])}</span>' if lead and r["status"] in ("sub", "chg") else ""
    if r["held"]:                                      # seen without opening the tile
        s = SC.tx(C.lang_of(cfg))
        badge += f' <span class="st chg">{esc(s["not"] if any(x["held"] == "end" for x in r["held"]) else s["wait_m"])}</span>'
    q = esc(_search_key((C.full_name(p) if C.sees_book(u) else p.get("name")) or pid) + " " + str(nr))
    return (f'<details class="lp" data-k="p{esc(pid)}" data-q="{q}"><summary><span class="sn">{nr}</span>'
            f'<span class="lpm">{name}<span class="lps"><b>{_hm(r["total"], cfg)}</b> · {esc(lt["dn"].format(n=len({x["date"] for x in r["rows"]})))} {status_html(cfg, r)}{badge}</span></span>'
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
    n = dict(sub=0, pay=0, held=0)
    for pid in P:
        lead = can_lead(cfg, u, pid)
        for k in range(0, 5):
            r = week(cfg, pid, monday(today) - datetime.timedelta(days=7 * k), L=L, D=D)
            n["held"] += sum(x["held"] == "end" and (lead or False) or x["held"] == "away" and can_decide(cfg, u, pid) for x in r["held"])
            n["sub"] += lead and r["status"] in ("sub", "chg")
            n["pay"] += can_pay(u) and r["pay"] == "wait"
    return n

# ---------------------------------------------------------------- the dashboard on the office computer
DT = {
    "en": dict(title="Hour weeks", sub="weeks to check", pay="waiting for pay", open="Open the weeks of the team →",
               note="names, hours and statuses only — no amounts", this="this week", last="last week"),
    "ru": dict(title="Часовые недели", sub="недель на проверку", pay="ждут оплаты", open="Открыть недели команды →",
               note="только имена, часы и статусы — без сумм", this="эта неделя", last="прошлая неделя"),
    "lv": dict(title="Stundu nedēļas", sub="nedēļas pārbaudei", pay="gaida apmaksu", open="Atvērt komandas nedēļas →",
               note="tikai vārdi, stundas un statusi — bez summām", this="šī nedēļa", last="pagājusī nedēļa"),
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
    """The line «a week waits for your check» has done its job when no week waits for this person any more."""
    if it.get("buttons") or it.get("go") != TELL_TO["sub"] or not any(str(it.get("text") or "") == L["sub"] for L in NT.values()):
        return False
    return not counts(cfg, u)["sub"]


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
        bits = [f"{t[k]}: {n[v]}" for k, v in (("w_sub", "sub"), ("w_pay", "pay")) if n[v]] + ([f'{SC.tx(C.lang_of(cfg))["w_held"]}: {n["held"]}'] if n["held"] else [])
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
    """The page person of a Telegram chat: worktime_who / tg_chat equal to the chat id."""
    c = str(chat_id)
    for pid, u in people(cfg).items():
        if c in (str(u.get("worktime_who") or ""), str(u.get("tg_chat") or "")):
            return pid
    return ""


# ---------------------------------------------------------------- the web paths
def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """The paths /m/week… — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    t = tx(cfg)
    if not enabled(cfg) or not (u["id"] in people(cfg) or my_people(cfg, u)):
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
                if pid not in people(cfg) or not (pid == u["id"] or can_lead(cfg, u, pid) or can_pay(u)):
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
            return h._send(200, shell(cfg, t["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}{SC.CSS}{LP_CSS if path == '/m/week/team' else ''}</style>"), extra={"Content-Security-Policy": csp})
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
