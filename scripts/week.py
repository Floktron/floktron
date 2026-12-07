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
  • «📚 My year»: every week of the year stays — hours, what is approved, what is paid, which receipts still wait;
  • the open page refreshes its content by itself (every 20 s while it is visible and nothing is being typed) — no reload;
  • receipts the member paid themselves: photo / pdf → «waiting for a check» → «✅ accepted — waiting for
    reimbursement» → «💶 reimbursed DD.MM» or «⛔ not accepted» with the reason.

Who does what: nobody approves, corrects or adds hours to themselves. A lead — the people who report to them
(reports_to, up the chain), the manager — everyone. «Paid» and «reimbursed» — the accountant or the manager.
Every step is one line in data/week.jsonl (append-only). Receipts: data/receipts/ (0600, EXIF removed).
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
import time
import urllib.parse

import channels as C
import worktime as W

RX_WK = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RX_ID = re.compile(r"^[0-9a-f]{16}$")
CATS = ("tools", "fuel", "material", "clothes", "other")
MAX_MB = 8
_L = threading.Lock()

TX = {
    "en": dict(title="My week", note_b="💬 Explain a day", note_ph="e.g. drove between three sites, 2 h on the road", note_send="Save the note", note_ok="Note saved ✓", note_l="💬 {x}", yr="📚 My year", yr_h="📚 Year {y}",
               yr_tot="Hours {t} · weeks waiting for a check {a} · waiting for pay {p} · receipts not closed {e}", yr_none="No weeks with marks this year.", yr_keep="Your weeks and receipts stay here — you can come back to any week of the year.",
               team="Team week", back="← Tasks", prev="← prev.", next="next →", me="🗓 My week", tm="👷 Team week",
               sub="📤 Submit the week", sub_ok="Week submitted ✓", appr="✅ Approve", ret="↩ Return", ret_ask="What is wrong? (the member sees it)",
               paid="💶 Paid", unpaid="↺ Not paid", paid_ok="Marked: paid", fix="✏️ Correct a day", fix_why="Reason (the member sees it)",
               bonus="➕ Extra hours", bonus_why="For what (the member sees it)", rm="✖ remove", rm_ask="Why remove?",
               st=dict(draft="not submitted", sub="⏳ submitted — waiting for a check", ok="✅ approved", ret="↩ returned", chg="✏️ changed after approval — waiting for a check"),
               pay=dict(none="", wait="⏳ waiting for pay", paid="💶 paid {d}"),
               day=["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], worked="worked", lunch="🍽 lunch −{m}", fixed="✏️ corrected: {why}", noend="⚠️ no end mark — the lead corrects it",
               open="⏱ still on", total="Worked {w} · extra {b} · total {t}", over="over the norm {o} (norm {n})", nothing="No marks this week.",
               bonus_l="➕ {h} · {d} · {why} ({by})", exp_h="🧾 Receipts", exp_new="🧾 I paid myself — add a receipt", exp_send="Send the receipt",
               exp_sum="amount, € (may stay empty)", exp_note="what was bought (short)", exp_obj="site", exp_hint="The receipt goes to the lead and then to the accountant. Write the amount here, not in the chat.",
               cats=dict(tools="tools", fuel="fuel", material="material", clothes="gloves and work clothes", other="other"),
               ex=dict(new="⏳ waiting for a check", ok="✅ accepted — waiting for reimbursement", paid="💶 reimbursed {d}", no="⛔ not accepted: {why}"),
               ex_ok="✅ Accept", ex_no="⛔ Not accepted", ex_paid="💶 Reimbursed", file="receipt", who_ret="↩ returned: {why}",
               note="The record is kept for pay: marks, corrections with a reason, receipts. It is kept on the company's computer. Something wrong — «↩» is not needed: write to your lead in the chat.",
               e_self="Your own hours are corrected and approved by your lead or the manager.", e_right="Not yours to change.", e_bad="Not understood.", e_type="Only a photo (JPEG/PNG) or a PDF.",
               e_big="The file is bigger than {n} MB.", e_min="From 15 minutes to 8 hours, in steps of 15 minutes.", e_why="Write the reason.", e_time="Time as HH:MM.", e_done="Done already.",
               people="People", w_sub="waiting for a check", w_exp="receipts to check", w_pay="waiting for pay", w_reimb="to reimburse",
               start="start", end="end", tg="🗓 Week {a}–{b}: {w} worked{bo} · {st}{pay}{ex}", tg_bo=" + {b} extra", tg_ex=" · receipts waiting: {n}", tg_more="More: {u}"),
    "ru": dict(title="Моя неделя", note_b="💬 Пояснить день", note_ph="напр.: ездил между тремя объектами, 2 ч в дороге", note_send="Сохранить пояснение", note_ok="Пояснение сохранено ✓", note_l="💬 {x}", yr="📚 Мой год", yr_h="📚 Год {y}",
               yr_tot="Часов {t} · недель ждут проверки {a} · ждут оплаты {p} · чеков не закрыто {e}", yr_none="В этом году недель с отметками нет.", yr_keep="Твои недели и чеки остаются здесь — к любой неделе года можно вернуться.",
               team="Неделя бригады", back="← Дела", prev="← пред.", next="след. →", me="🗓 Моя неделя", tm="👷 Неделя бригады",
               sub="📤 Подать неделю", sub_ok="Неделя подана ✓", appr="✅ Принять", ret="↩ Вернуть", ret_ask="Что не так? (участник увидит)",
               paid="💶 Выплачено", unpaid="↺ Не выплачено", paid_ok="Отмечено: выплачено", fix="✏️ Исправить день", fix_why="Причина (участник увидит)",
               bonus="➕ Доп. часы", bonus_why="За что (участник увидит)", rm="✖ убрать", rm_ask="Почему убрать?",
               st=dict(draft="не подана", sub="⏳ подана — ждёт проверки", ok="✅ принята", ret="↩ возвращена", chg="✏️ изменена после принятия — ждёт проверки"),
               pay=dict(none="", wait="⏳ ждёт оплаты", paid="💶 выплачено {d}"),
               day=["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"], worked="отработано", lunch="🍽 обед −{m}", fixed="✏️ исправлено: {why}", noend="⚠️ нет отметки ухода — исправит бригадир",
               open="⏱ идёт", total="Отработано {w} · доп. часы {b} · к учёту {t}", over="сверх нормы {o} (норма {n})", nothing="Отметок за эту неделю нет.",
               bonus_l="➕ {h} · {d} · {why} ({by})", exp_h="🧾 Чеки", exp_new="🧾 Заплатил сам — добавить чек", exp_send="Отправить чек",
               exp_sum="сумма, € (можно пусто)", exp_note="что купил (коротко)", exp_obj="объект", exp_hint="Чек уходит бригадиру, потом бухгалтеру. Сумму пишем здесь, а не в чат.",
               cats=dict(tools="инструмент", fuel="топливо", material="материал", clothes="перчатки и спецодежда", other="другое"),
               ex=dict(new="⏳ ждёт проверки", ok="✅ принят — ждёт возмещения", paid="💶 возмещено {d}", no="⛔ не принят: {why}"),
               ex_ok="✅ Принять", ex_no="⛔ Не принят", ex_paid="💶 Возмещено", file="чек", who_ret="↩ возвращена: {why}",
               note="Учёт ведётся для оплаты: отметки, правки с причиной, чеки. Хранится на компьютере фирмы. Что-то не так — напиши бригадиру в «Связи».",
               e_self="Свои часы исправляет и принимает бригадир или управляющий.", e_right="Это не в твоих правах.", e_bad="Не понял запрос.", e_type="Только фото (JPEG/PNG) или PDF.",
               e_big="Файл больше {n} МБ.", e_min="От 15 минут до 8 часов, шаг 15 минут.", e_why="Напиши причину.", e_time="Время в виде ЧЧ:ММ.", e_done="Уже сделано.",
               people="Люди", w_sub="ждут проверки", w_exp="чеков проверить", w_pay="ждут оплаты", w_reimb="к возмещению",
               start="начало", end="конец", tg="🗓 Неделя {a}–{b}: отработано {w}{bo} · {st}{pay}{ex}", tg_bo=" + доп. {b}", tg_ex=" · чеков ждёт: {n}", tg_more="Подробно: {u}"),
    "lv": dict(title="Mana nedēļa", note_b="💬 Paskaidrot dienu", note_ph="piem.: braucu starp trim objektiem, 2 st. ceļā", note_send="Saglabāt paskaidrojumu", note_ok="Paskaidrojums saglabāts ✓", note_l="💬 {x}", yr="📚 Mans gads", yr_h="📚 Gads {y}",
               yr_tot="Stundas {t} · nedēļas gaida pārbaudi {a} · gaida izmaksu {p} · čeki nav slēgti {e}", yr_none="Šajā gadā nedēļu ar atzīmēm nav.", yr_keep="Tavas nedēļas un čeki paliek šeit — pie jebkuras gada nedēļas var atgriezties.",
               team="Brigādes nedēļa", back="← Uzdevumi", prev="← iepr.", next="nāk. →", me="🗓 Mana nedēļa", tm="👷 Brigādes nedēļa",
               sub="📤 Iesniegt nedēļu", sub_ok="Nedēļa iesniegta ✓", appr="✅ Apstiprināt", ret="↩ Atgriezt", ret_ask="Kas nav pareizi? (dalībnieks redzēs)",
               paid="💶 Izmaksāts", unpaid="↺ Nav izmaksāts", paid_ok="Atzīmēts: izmaksāts", fix="✏️ Labot dienu", fix_why="Iemesls (dalībnieks redzēs)",
               bonus="➕ Papildu stundas", bonus_why="Par ko (dalībnieks redzēs)", rm="✖ noņemt", rm_ask="Kāpēc noņemt?",
               st=dict(draft="nav iesniegta", sub="⏳ iesniegta — gaida pārbaudi", ok="✅ apstiprināta", ret="↩ atgriezta", chg="✏️ mainīta pēc apstiprināšanas — gaida pārbaudi"),
               pay=dict(none="", wait="⏳ gaida izmaksu", paid="💶 izmaksāts {d}"),
               day=["P", "O", "T", "C", "Pk", "S", "Sv"], worked="nostrādāts", lunch="🍽 pusdienas −{m}", fixed="✏️ labots: {why}", noend="⚠️ nav beigu atzīmes — labos brigadieris",
               open="⏱ notiek", total="Nostrādāts {w} · papildu {b} · kopā {t}", over="virs normas {o} (norma {n})", nothing="Šajā nedēļā atzīmju nav.",
               bonus_l="➕ {h} · {d} · {why} ({by})", exp_h="🧾 Čeki", exp_new="🧾 Samaksāju pats — pievienot čeku", exp_send="Nosūtīt čeku",
               exp_sum="summa, € (var būt tukša)", exp_note="ko nopirku (īsi)", exp_obj="objekts", exp_hint="Čeks aiziet brigadierim, tad grāmatvedim. Summu raksti šeit, nevis čatā.",
               cats=dict(tools="instruments", fuel="degviela", material="materiāls", clothes="cimdi un darba apģērbs", other="cits"),
               ex=dict(new="⏳ gaida pārbaudi", ok="✅ pieņemts — gaida atmaksu", paid="💶 atmaksāts {d}", no="⛔ nav pieņemts: {why}"),
               ex_ok="✅ Pieņemt", ex_no="⛔ Nav pieņemts", ex_paid="💶 Atmaksāts", file="čeks", who_ret="↩ atgriezta: {why}",
               note="Uzskaite tiek veikta samaksai: atzīmes, labojumi ar iemeslu, čeki. Glabājas uzņēmuma datorā. Kaut kas nav pareizi — raksti brigadierim čatā.",
               e_self="Savas stundas labo un apstiprina brigadieris vai vadītājs.", e_right="Tas nav tavās tiesībās.", e_bad="Pieprasījums nav saprasts.", e_type="Tikai foto (JPEG/PNG) vai PDF.",
               e_big="Fails ir lielāks par {n} MB.", e_min="No 15 minūtēm līdz 8 stundām, solis 15 minūtes.", e_why="Uzraksti iemeslu.", e_time="Laiks formā HH:MM.", e_done="Jau izdarīts.",
               people="Cilvēki", w_sub="gaida pārbaudi", w_exp="čeki pārbaudei", w_pay="gaida izmaksu", w_reimb="jāatmaksā",
               start="sākums", end="beigas", tg="🗓 Nedēļa {a}–{b}: nostrādāts {w}{bo} · {st}{pay}{ex}", tg_bo=" + papildu {b}", tg_ex=" · čeki gaida: {n}", tg_more="Sīkāk: {u}"),
}


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def enabled(cfg):
    w = cfg.get("worktime") or {}
    return bool(w.get("enabled") and w.get("week") is True)


def data_dir(cfg):
    return C.data_dir(cfg)


def log_path(cfg):
    return os.path.join(data_dir(cfg), "week.jsonl")


def files_dir(cfg):
    return os.path.join(data_dir(cfg), "receipts")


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
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read(cfg):
    p = log_path(cfg)
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for line in f:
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
    """Approve, return, correct, add hours, accept receipts — never to oneself."""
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


def _sig(rows, bonus):
    s = json.dumps([[r["date"], r["start"], r["end"], r["worked"]] for r in rows] + [[b["id"], b["min"]] for b in bonus], sort_keys=True)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def week(cfg, pid, wk, now=None, L=None, D=None):
    """Everything about one person's week: rows, extra hours, receipts, totals, status."""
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
    bonus = [x for x in L if x["op"] == "bonus" and x.get("pid") == pid and a <= x.get("date", "") <= b and x["id"] not in gone]
    st = [x for x in L if x.get("pid") == pid and x.get("wk") == a and x["op"] in ("submit", "approve", "return")]
    pay = [x for x in L if x.get("pid") == pid and x.get("wk") == a and x["op"] in ("paid", "unpaid")]
    sig = _sig(rows, bonus)
    status, why = "draft", ""
    if st:
        last = st[-1]
        status = {"submit": "sub", "approve": "ok", "return": "ret"}[last["op"]]
        why = last.get("why", "")
        if status == "ok" and last.get("sig") != sig:
            status = "chg"
    paid = pay[-1] if pay and pay[-1]["op"] == "paid" else None
    payst = "paid" if paid else ("wait" if status == "ok" else "none")
    worked = sum(r["net"] for r in rows)
    extra = sum(x["min"] for x in bonus)
    norm = int(w.get("week_hours", 40) * 60)
    return dict(pid=pid, name=u.get("name") or pid, wk=a, end=b, rows=rows, bonus=bonus, exps=receipts(cfg, pid, a, b, L),
                worked=worked, extra=extra, total=worked + extra, over=max(0, worked + extra - norm), norm=norm,
                status=status, why=why, sig=sig, pay=payst, paid_at=(paid or {}).get("ts", "")[:10])


def all_days(cfg, now=None):
    """Every shift of everyone — computed once for a page that shows many weeks."""
    return W.days(W.read(W.events_path(cfg)), now or datetime.datetime.now(), W.wcfg(cfg))


def year(cfg, pid, y, now=None):
    """The member's archive: every week of the year that has marks, extra hours or receipts, oldest last."""
    now = now or datetime.datetime.now()
    L, D = read(cfg), all_days(cfg, now)
    wk, out = monday(datetime.date(y, 12, 31)), []
    while wk + datetime.timedelta(days=6) >= datetime.date(y, 1, 1):
        if wk <= now.date():
            r = week(cfg, pid, wk, now, L, D)
            if r["rows"] or r["bonus"] or r["exps"]:
                out.append(r)
        wk -= datetime.timedelta(days=7)
    return out


def receipts(cfg, pid, a=None, b=None, L=None):
    L = L if L is not None else read(cfg)
    out = {}
    for x in L:
        if x["op"] == "exp" and x.get("pid") == pid and (a is None or a <= x.get("date", "") <= b):
            out[x["id"]] = dict(x, state="new", why="", paid_at="")
        elif x["op"] in ("exp_ok", "exp_no", "exp_paid") and x.get("ref") in out:
            e = out[x["ref"]]
            e["state"] = {"exp_ok": "ok", "exp_no": "no", "exp_paid": "paid"}[x["op"]]
            e["why"] = x.get("why", "")
            if x["op"] == "exp_paid":
                e["paid_at"] = x["ts"][:10]
    return list(out.values())


def all_receipts(cfg, L=None):
    L = L if L is not None else read(cfg)
    return [e for pid in {x.get("pid") for x in L if x["op"] == "exp"} for e in receipts(cfg, pid, L=L)]


# ---------------------------------------------------------------- actions
def _min(v):
    try:
        m = int(v)
    except (TypeError, ValueError):
        return None
    return m if 15 <= m <= 480 and m % 15 == 0 else None


def _txt(v, n=200):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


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
        append(cfg, {"op": "submit", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"]})
        return "", t["sub_ok"]
    if op == "note":                                   # the member explains their own day (the road between sites, why 10 h)
        date = str(d.get("date") or "")
        if pid != viewer["id"]:
            return t["e_right"], ""
        if not RX_WK.match(date):
            return t["e_bad"], ""
        append(cfg, {"op": "note", "pid": pid, "date": date, "text": _txt(d.get("text"), 300), "by": pid})
        return "", t["note_ok"]
    if op in ("approve", "return", "fix", "bonus", "bonus_rm", "exp_ok", "exp_no"):
        if pid == viewer["id"]:
            return t["e_self"], ""
        if not can_lead(cfg, viewer, pid):
            return t["e_right"], ""
    if op == "approve":
        append(cfg, {"op": "approve", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"], "sig": week(cfg, pid, wk, now)["sig"]})
        return "", "✅"
    if op == "return":
        why = _txt(d.get("why"))
        if not why:
            return t["e_why"], ""
        append(cfg, {"op": "return", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"], "why": why})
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
        W.add(W.events_path(cfg), who, P[pid].get("name") or pid, "fix", by=f"page:{viewer['id']}", **extra)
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
        return "", "➕"
    if op == "bonus_rm":
        ref, why = str(d.get("id") or ""), _txt(d.get("why"))
        if not RX_ID.match(ref) or not why:
            return t["e_why"], ""
        if not any(x["op"] == "bonus" and x.get("id") == ref and x.get("pid") == pid for x in read(cfg)):
            return t["e_bad"], ""
        append(cfg, {"op": "bonus_rm", "ref": ref, "pid": pid, "why": why, "by": viewer["id"]})
        return "", "✖"
    if op in ("paid", "unpaid"):
        if not can_pay(viewer) or pid == viewer["id"]:
            return t["e_right"], ""
        append(cfg, {"op": op, "pid": pid, "wk": wk.isoformat(), "by": viewer["id"]})
        return "", t["paid_ok"] if op == "paid" else "↺"
    if op in ("exp_ok", "exp_no", "exp_paid"):
        ref = str(d.get("id") or "")
        e = next((x for x in receipts(cfg, pid) if x["id"] == ref), None)
        if not e:
            return t["e_bad"], ""
        if op == "exp_paid":
            if not can_pay(viewer) or pid == viewer["id"]:
                return t["e_right"], ""
            if e["state"] != "ok":
                return t["e_done"], ""
        why = _txt(d.get("why"))
        if op == "exp_no" and not why:
            return t["e_why"], ""
        append(cfg, {"op": op, "ref": ref, "pid": pid, "why": why, "by": viewer["id"]})
        return "", "✓"
    return t["e_bad"], ""


def sniff(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    return ""


def add_receipt(cfg, viewer, q, data):
    """The member's own receipt: the file + category, site, amount, note from the query string."""
    t = tx(cfg)
    pid = viewer["id"]
    if pid not in people(cfg):
        return t["e_right"]
    if not data or len(data) > MAX_MB * 1048576:
        return t["e_big"].format(n=MAX_MB)
    mime = sniff(data)
    if not mime:
        return t["e_type"]
    try:
        import team_chat as TC
        if mime == "image/jpeg":
            data = TC.strip_jpeg(data)
        elif mime == "image/png":
            data = TC.strip_png(data)
    except Exception:  # noqa: BLE001 — without the chat module the file is kept as sent
        pass
    fid = secrets.token_hex(16)
    os.makedirs(files_dir(cfg), mode=0o700, exist_ok=True)
    fd = os.open(os.path.join(files_dir(cfg), fid), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    s = None
    if q.get("sum"):
        try:
            s = round(float(str(q["sum"]).replace(",", ".")), 2)
            s = s if 0 < s < 100000 else None
        except ValueError:
            s = None
    date = q.get("date") if RX_WK.match(q.get("date") or "") else datetime.date.today().isoformat()
    append(cfg, {"op": "exp", "id": secrets.token_hex(8), "pid": pid, "date": date, "cat": q.get("cat") if q.get("cat") in CATS else "other",
                 "obj": _txt(q.get("obj"), 60), "note": _txt(q.get("note"), 120), "sum": s, "fid": fid, "mime": mime, "by": pid})
    return ""


def receipt_file(cfg, viewer, ref):
    """(path, mime) of a receipt the viewer may open: own, their people's, or the accountant / manager."""
    for e in all_receipts(cfg):
        if e["id"] == ref and (e["pid"] == viewer["id"] or can_lead(cfg, viewer, e["pid"]) or can_pay(viewer)):
            fp = os.path.join(files_dir(cfg), e["fid"])
            return (fp, e["mime"]) if re.match(r"^[0-9a-f]{32}$", e["fid"]) and os.path.isfile(fp) else None
    return None


# ---------------------------------------------------------------- pages
def _hm(m, cfg):
    return W.hm(m, C.lang_of(cfg))


def _op(d, label, cls="sm", ask=None, form=None):
    a = f' data-ask="{esc(ask)}"' if ask else ""
    f = f' data-form="{esc(form)}"' if form else ""
    return f'<button class="{cls}" data-op="{esc(json.dumps(d))}"{a}{f}>{esc(label)}</button>'


def week_html(cfg, r, viewer, lead=False):
    t = tx(cfg)
    names = {k: v.get("name") or k for k, v in C.people(cfg).items()}
    out = []
    for x in r["rows"]:
        d = datetime.date.fromisoformat(x["date"])
        tag = []
        if x["state"] in ("work", "pause"):
            tag.append(t["open"])
        if x["state"] == "noend":
            tag.append(t["noend"])
        if x["lunch"]:
            tag.append(t["lunch"].format(m=_hm(x["lunch"], cfg)))
        if x["fix"] is not None:
            tag.append(t["fixed"].format(why=x["fix"] or "—"))
        tm = f'{x["start"]}–{x["end"] or "…"}'
        out.append(f'<div class="wr"><b>{t["day"][d.weekday()]} {d:%d.%m}</b> <span>{tm}</span> <b>{_hm(x["net"], cfg)}</b>'
                   + (f'<div class="muted">{esc(" · ".join(tag))}</div>' if tag else "")
                   + (f'<div class="nt">{esc(t["note_l"].format(x=x["note"]))}</div>' if x.get("note") else "") + "</div>")
    if not out:
        out.append(f'<div class="muted">{t["nothing"]}</div>')
    for b in r["bonus"]:
        rm = _op({"op": "bonus_rm", "pid": r["pid"], "id": b["id"]}, t["rm"], ask=t["rm_ask"]) if lead else ""
        out.append(f'<div class="wr bo">{esc(t["bonus_l"].format(h=_hm(b["min"], cfg), d=b["date"][8:10] + "." + b["date"][5:7], why=b["why"], by=names.get(b["by"], b["by"])))} {rm}</div>')
    tot = t["total"].format(w=_hm(r["worked"], cfg), b=_hm(r["extra"], cfg), t=_hm(r["total"], cfg))
    over = (" · " + t["over"].format(o=_hm(r["over"], cfg), n=_hm(r["norm"], cfg))) if r["over"] else ""
    return "".join(out) + f'<div class="tot">{esc(tot)}<span class="muted">{esc(over)}</span></div>'


def status_html(cfg, r):
    t = tx(cfg)
    s = t["st"][r["status"]] + ((": " + r["why"]) if r["status"] == "ret" and r["why"] else "")
    p = t["pay"][r["pay"]].format(d=r["paid_at"][8:10] + "." + r["paid_at"][5:7] if r["paid_at"] else "")
    return f'<span class="st {r["status"]}">{esc(s)}</span>' + (f' <span class="st pay">{esc(p)}</span>' if p else "")


def exps_html(cfg, exps, viewer, lead=False, pay=False):
    t = tx(cfg)
    rows = []
    for e in exps:
        st = t["ex"][e["state"]].format(d=(e["paid_at"][8:10] + "." + e["paid_at"][5:7]) if e["paid_at"] else "", why=e["why"])
        money = (" · " + format(e["sum"], ".2f").replace(".", ",") + " €") if e.get("sum") else ""
        b = ""
        if lead and e["state"] == "new":
            b += _op({"op": "exp_ok", "pid": e["pid"], "id": e["id"]}, t["ex_ok"]) + _op({"op": "exp_no", "pid": e["pid"], "id": e["id"]}, t["ex_no"], ask=t["e_why"])
        if pay and e["state"] == "ok" and e["pid"] != viewer["id"]:
            b += _op({"op": "exp_paid", "pid": e["pid"], "id": e["id"]}, t["ex_paid"])
        rows.append(f'<div class="wr">🧾 {e["date"][8:10]}.{e["date"][5:7]} · {esc(t["cats"].get(e["cat"], ""))}'
                    f'{(" · " + esc(e["obj"])) if e.get("obj") else ""}{esc(money)}{(" · " + esc(e["note"])) if e.get("note") else ""}'
                    f' <a href="/m/week/f/{e["id"]}" target="_blank">{t["file"]}</a><div class="muted">{esc(st)}</div>{b}</div>')
    return "".join(rows)


CSS = (".wr{padding:8px 0;border-bottom:1px solid var(--line,#e5e7eb)}.wr span{margin:0 6px}.bo{color:#4A9928}"
       ".nt{color:var(--ink);opacity:.85;font-style:italic;margin-top:2px}.nav2 a,.wr a,#wkp details>div>a{color:var(--acc,#8B5CF6)}.yr{display:block;text-decoration:none;color:var(--ink)}.tot{margin-top:10px;font-weight:700}.st{display:inline-block;border-radius:8px;padding:2px 8px;background:#f3f3f3;color:#1A365D;font-size:14px;margin:2px 0}"
       ".st.ok{background:#e7f5e1;color:#2f6b14}.st.ret,.st.chg{background:#fdecec;color:#991b1b}.st.sub{background:#fff7e0;color:#7a5a00}.st.pay{background:#ede9fe;color:#5b21b6}"
       "button.sm{margin:6px 6px 0 0;padding:6px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;font-size:14px}"
       ".fm input,.fm select{display:block;width:100%;margin:6px 0;padding:8px;font-size:16px;box-sizing:border-box}"
       ".two{display:flex;gap:6px}.two input{flex:1}.nav2{display:flex;gap:12px;flex-wrap:wrap;margin:6px 0}")

JS = """(function(){var K=%s,T=%s,V=%s;function post(d){return fetch('/m/week/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){if(r.status===403){location.reload();return {ok:false,err:T.signin}}return r.json()})}
var mt=0;function msg(s){var m=document.getElementById('msg');if(!m){alert(s);return}m.textContent=s;m.style.display='flex';clearTimeout(mt);mt=setTimeout(function(){m.style.display='none'},3000)}
function form(f){var d={};f.querySelectorAll('[name]').forEach(function(i){if(i.type!=='file')d[i.name]=i.value});return d}
function shrink(fi){return new Promise(function(ok){if(!/^image\\//.test(fi.type)){ok(fi);return}var img=new Image();img.onerror=function(){ok(fi)};img.onload=function(){var k=Math.min(1,2000/Math.max(img.width,img.height)),cv=document.createElement('canvas');cv.width=img.width*k;cv.height=img.height*k;cv.getContext('2d').drawImage(img,0,0,cv.width,cv.height);cv.toBlob(function(b){ok(b||fi)},'image/jpeg',.85)};img.src=URL.createObjectURL(fi)})}
function bind(){document.querySelectorAll('#wkp [data-op]').forEach(function(b){b.onclick=function(){var d=JSON.parse(b.getAttribute('data-op'));if(b.hasAttribute('data-ask')){var v=prompt(b.getAttribute('data-ask'),'');if(v===null)return;d.why=v}
if(b.hasAttribute('data-form'))Object.assign(d,form(document.getElementById(b.getAttribute('data-form'))));
post(d).then(function(r){if(r.ok){msg(r.msg||T.ok);fresh(true)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})}});
var ef=document.getElementById('expf');if(ef)ef.onsubmit=function(e){e.preventDefault();var fi=ef.querySelector('input[type=file]').files[0];if(!fi){msg(T.nofile);return}var q=new URLSearchParams(form(ef));msg(T.saving);
shrink(fi).then(function(b){return fetch('/m/week/exp?'+q.toString(),{method:'POST',headers:{'X-Floktron-Key':K,'Content-Type':'application/octet-stream'},body:b})}).then(function(r){return r.json()}).then(function(r){if(r.ok){msg(T.sent);fresh(true)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})}}
function dirty(){var a=document.activeElement;if(a&&/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName))return true;var d=false;document.querySelectorAll('#wkp input').forEach(function(i){if(i.type==='file'?i.files.length:(i.type!=='date'&&i.value))d=true});return d}
var busy=false;function fresh(force){if(busy||(!force&&(document.visibilityState!=='visible'||dirty())))return;busy=true;
fetch(location.pathname+location.search,{headers:{'X-Floktron-Key':K,'X-Floktron-Part':'1'}}).then(function(r){if(r.status===403){location.reload();return null}return r.ok?r.json():null}).then(function(r){busy=false;if(!r||(!force&&r.v===V)||(!force&&dirty()))return;
var w=document.getElementById('wkp'),op=[];w.querySelectorAll('details').forEach(function(x){op.push(x.open)});V=r.v;w.innerHTML=r.html;w.querySelectorAll('details').forEach(function(x,i){if(i<op.length&&!force)x.open=op[i]});bind()}).catch(function(){busy=false})}
bind();setInterval(function(){fresh(false)},20000);document.addEventListener('visibilitychange',function(){fresh(false)});
})();"""
JS_T = {"en": dict(ok="Done ✓", fail="Did not work", offline="No connection", saving="Sending…", sent="Receipt sent ✓", nofile="Choose a photo or a PDF", signin="Sign in again…"),
        "ru": dict(ok="Готово ✓", fail="Не получилось", offline="Нет связи", saving="Отправляю…", sent="Чек отправлен ✓", nofile="Выбери фото или PDF", signin="Нужно войти заново…"),
        "lv": dict(ok="Gatavs ✓", fail="Neizdevās", offline="Nav savienojuma", saving="Sūtu…", sent="Čeks nosūtīts ✓", nofile="Izvēlies foto vai PDF", signin="Jāpiesakās vēlreiz…")}


def page_me(cfg, u, wk):
    t = tx(cfg)
    r = week(cfg, u["id"], wk)
    pv, nx = (wk - datetime.timedelta(days=7)).isoformat(), (wk + datetime.timedelta(days=7)).isoformat()
    lead = bool(my_people(cfg, u))
    head = (f'<div class="nav2"><a href="/m">{t["back"]}</a>' + (f'<a href="/m/week/team?w={wk.isoformat()}">{t["tm"]}</a>' if lead else "") + f'<a href="/m/week/year?y={wk.year}">{t["yr"]}</a></div>'
            f'<h2>{t["me"]} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
            f'<div class="nav2"><a href="/m/week?w={pv}">{t["prev"]}</a><a href="/m/week?w={nx}">{t["next"]}</a></div>')
    btn = _op({"op": "submit", "wk": r["wk"]}, t["sub"], "b y") if r["status"] in ("draft", "ret") and r["rows"] else ""
    cats = "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in t["cats"].items())
    form = (f'<details class="card"><summary><b>{t["exp_new"]}</b></summary><form id="expf" class="fm">'
            '<input type="file" accept="image/*,application/pdf" capture="environment">'
            f'<select name="cat">{cats}</select><input type="date" name="date" value="{datetime.date.today().isoformat()}">'
            f'<div class="two"><input name="obj" placeholder="{esc(t["exp_obj"])}"><input name="sum" inputmode="decimal" placeholder="{esc(t["exp_sum"])}"></div>'
            f'<input name="note" placeholder="{esc(t["exp_note"])}"><button class="b v" type="submit">{t["exp_send"]}</button>'
            f'<div class="muted">{t["exp_hint"]}</div></form></details>')
    dates = sorted({x["date"] for x in r["rows"]})
    nform = ""
    if dates:
        opts = "".join(f'<option value="{d}">{t["day"][datetime.date.fromisoformat(d).weekday()]} {d[8:10]}.{d[5:7]}</option>' for d in dates)
        nform = (f'<details class="card"><summary><b>{t["note_b"]}</b></summary><div class="fm" id="ntf"><select name="date">{opts}</select>'
                 f'<input name="text" maxlength="300" placeholder="{esc(t["note_ph"])}">' + _op({"op": "note", "wk": r["wk"]}, t["note_send"], "b v", form="ntf") + "</div></details>")
    form = nform + form
    ex = exps_html(cfg, r["exps"], u)
    return (head + f'<div class="card">{status_html(cfg, r)}' + week_html(cfg, r, u) + (f'<div class="row">{btn}</div>' if btn else "") + "</div>"
            + (f'<h2>{t["exp_h"]}</h2><div class="card">{ex}</div>' if ex else "") + form + f'<div class="muted" style="margin-top:10px">{t["note"]}</div>')


def page_year(cfg, u, pid, y):
    t = tx(cfg)
    W_ = year(cfg, pid, y)
    name = (C.people(cfg).get(pid) or {}).get("name") or pid
    own = pid == u["id"]
    q = "" if own else "&pid=" + urllib.parse.quote(pid)
    out = [f'<div class="nav2"><a href="/m/week">{t["me"]}</a></div><h2>{t["yr_h"].format(y=y)}{"" if own else " · " + esc(name)}</h2>'
           f'<div class="nav2"><a href="/m/week/year?y={y - 1}{q}">← {y - 1}</a>' + (f'<a href="/m/week/year?y={y + 1}{q}">{y + 1} →</a>' if y < datetime.date.today().year else "") + "</div>"]
    if not W_:
        out.append(f'<div class="card muted">{t["yr_none"]}</div>')
    else:
        open_ex = sum(1 for r in W_ for e in r["exps"] if e["state"] in ("new", "ok"))
        out.append('<div class="card"><b>' + esc(t["yr_tot"].format(t=_hm(sum(r["total"] for r in W_), cfg), a=sum(r["status"] != "ok" for r in W_),
                                                                p=sum(r["pay"] == "wait" for r in W_), e=open_ex)) + "</b></div>")
        for r in W_:
            ex = sum(1 for e in r["exps"] if e["state"] in ("new", "ok"))
            href = f'/m/week?w={r["wk"]}' if own else f'/m/week/team?w={r["wk"]}'
            out.append(f'<a class="card yr" href="{href}"><b>{r["wk"][8:10]}.{r["wk"][5:7]}–{r["end"][8:10]}.{r["end"][5:7]}</b> · {_hm(r["total"], cfg)}'
                       + (f' <span class="muted">(+{_hm(r["extra"], cfg)})</span>' if r["extra"] else "") + f' {status_html(cfg, r)}'
                       + (f' <span class="st sub">🧾 {ex}</span>' if ex else "") + "</a>")
    out.append(f'<div class="muted" style="margin-top:10px">{t["yr_keep"]}</div>')
    return "".join(out)


def page_team(cfg, u, wk):
    t = tx(cfg)
    P = my_people(cfg, u)
    pay = can_pay(u)
    pv, nx = (wk - datetime.timedelta(days=7)).isoformat(), (wk + datetime.timedelta(days=7)).isoformat()
    L, D = read(cfg), all_days(cfg)
    out = [f'<div class="nav2"><a href="/m">{t["back"]}</a>' + (f'<a href="/m/week?w={wk.isoformat()}">{t["me"]}</a>' if u.get("time") else "") + "</div>"
           f'<h2>{t["tm"]} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
           f'<div class="nav2"><a href="/m/week/team?w={pv}">{t["prev"]}</a><a href="/m/week/team?w={nx}">{t["next"]}</a></div>']
    for pid, p in sorted(P.items(), key=lambda kv: str(kv[1].get("name") or kv[0])):
        r = week(cfg, pid, wk, L=L, D=D)
        lead = can_lead(cfg, u, pid)
        b = ""
        if lead and r["status"] in ("sub", "chg", "draft", "ret") and r["rows"]:
            b += _op({"op": "approve", "pid": pid, "wk": r["wk"]}, t["appr"]) + _op({"op": "return", "pid": pid, "wk": r["wk"]}, t["ret"], ask=t["ret_ask"])
        if pay and r["status"] == "ok":
            b += _op({"op": "unpaid" if r["pay"] == "paid" else "paid", "pid": pid, "wk": r["wk"]}, t["unpaid"] if r["pay"] == "paid" else t["paid"])
        tools = ""
        if lead:
            fid, bid = f"fx{pid}", f"bn{pid}"
            tools = (f'<details><summary>{t["fix"]}</summary><div class="fm" id="{esc(fid)}"><input type="date" name="date" value="{r["wk"]}">'
                     f'<div class="two"><input name="start" placeholder="{t["start"]} 08:00"><input name="end" placeholder="{t["end"]} 17:00"></div>'
                     f'<input name="why" placeholder="{esc(t["fix_why"])}">' + _op({"op": "fix", "pid": pid, "wk": r["wk"]}, t["fix"], form=fid) + "</div></details>"
                     f'<details><summary>{t["bonus"]}</summary><div class="fm" id="{esc(bid)}"><input type="date" name="date" value="{r["wk"]}">'
                     f'<select name="min">' + "".join(f'<option value="{m}">{_hm(m, cfg)}</option>' for m in range(15, 481, 15)) + "</select>"
                     f'<input name="why" placeholder="{esc(t["bonus_why"])}">' + _op({"op": "bonus", "pid": pid, "wk": r["wk"]}, t["bonus"], form=bid) + "</div></details>")
        ex = exps_html(cfg, r["exps"], u, lead=lead, pay=pay)
        out.append(f'<details class="card"{" open" if r["status"] in ("sub", "chg") else ""}><summary><b>{esc(p.get("name") or pid)}</b> · {_hm(r["total"], cfg)} {status_html(cfg, r)}</summary>'
                   + week_html(cfg, r, u, lead) + (f'<div class="row">{b}</div>' if b else "") + f'<div><a href="/m/week/year?y={wk.year}&pid={urllib.parse.quote(pid)}">{t["yr"].split(" ")[0]} {wk.year}</a></div>' + tools + (f'<div style="margin-top:8px">{ex}</div>' if ex else "") + "</details>")
    if not P:
        out.append(f'<div class="card muted">—</div>')
    return "".join(out)


def counts(cfg, u, today=None):
    """What waits for this viewer: weeks to check, receipts to check, weeks to pay, receipts to reimburse."""
    today = today or datetime.date.today()
    P, L, D = my_people(cfg, u), read(cfg), all_days(cfg)
    n = dict(sub=0, exp=0, pay=0, reimb=0)
    for pid in P:
        lead = can_lead(cfg, u, pid)
        for k in range(0, 5):
            r = week(cfg, pid, monday(today) - datetime.timedelta(days=7 * k), L=L, D=D)
            n["sub"] += lead and r["status"] in ("sub", "chg")
            n["pay"] += can_pay(u) and r["pay"] == "wait"
        for e in receipts(cfg, pid, L=L):
            n["exp"] += lead and e["state"] == "new"
            n["reimb"] += can_pay(u) and e["state"] == "ok"
    return n

# ---------------------------------------------------------------- the dashboard on the office computer
DT = {
    "en": dict(title="Hour weeks", sub="weeks to check", exp="receipts to check", pay="waiting for pay", reimb="to reimburse", open="Open the weeks of the team →",
               note="names, hours and statuses only — no amounts", this="this week", last="last week"),
    "ru": dict(title="Часовые недели", sub="недель на проверку", exp="чеков на проверку", pay="ждут оплаты", reimb="к возмещению", open="Открыть недели команды →",
               note="только имена, часы и статусы — без сумм", this="эта неделя", last="прошлая неделя"),
    "lv": dict(title="Stundu nedēļas", sub="nedēļas pārbaudei", exp="čeki pārbaudei", pay="gaida apmaksu", reimb="jāatlīdzina", open="Atvērt komandas nedēļas →",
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
            rows.append({"name": r["name"], "wk": lab, "h": _hm(r["total"], cfg), "st": " · ".join(b for b in bits if b),
                         "lvl": "wait" if r["status"] in ("sub", "chg") or r["pay"] == "wait" else "ok" if r["status"] == "ok" else "idle"})
    n = counts(cfg, mgr, today)
    return {"n": n, "rows": rows, "port": int(C.ccfg(cfg)["web"]["port"]), "L": d, "wait": n["sub"] + n["exp"]}



def card(cfg, u):
    """A line on the main /m page: my week and, for a lead / the manager / the accountant, what waits."""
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
        bits = [f"{t[k]}: {n[v]}" for k, v in (("w_sub", "sub"), ("w_exp", "exp"), ("w_pay", "pay"), ("w_reimb", "reimb")) if n[v]]
        out += (f'<a class="card" href="/m/week/team" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["tm"]}'
                + (f' · {esc(" · ".join(bits))}' if bits else "") + " →</a>")
    return out


def tg_line(cfg, pid, public_url=""):
    """The Telegram /hours answer gets one more line: this week, its status, pay, receipts waiting."""
    if not enabled(cfg) or pid not in people(cfg):
        return ""
    t = tx(cfg)
    r = week(cfg, pid, monday(datetime.date.today()))
    waiting = sum(1 for e in receipts(cfg, pid) if e["state"] in ("new", "ok"))
    p = t["pay"][r["pay"]].format(d=r["paid_at"][8:10] + "." + r["paid_at"][5:7] if r["paid_at"] else "")
    s = t["tg"].format(a=r["wk"][8:10] + "." + r["wk"][5:7], b=r["end"][8:10] + "." + r["end"][5:7], w=_hm(r["worked"], cfg),
                       bo=t["tg_bo"].format(b=_hm(r["extra"], cfg)) if r["extra"] else "", st=t["st"][r["status"]],
                       pay=(" · " + p) if p else "", ex=t["tg_ex"].format(n=waiting) if waiting else "")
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
                return J(200, {"v": ver, "html": inner})
            nonce = secrets.token_urlsafe(12)
            inner = f'<div id="wkp">{inner}</div>'
            js = JS % (TC._js(u["key"]), TC._js(JS_T.get(C.lang_of(cfg)) or JS_T["en"]), TC._js(ver))
            csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'self'"
            return h._send(200, shell(cfg, t["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}</style>"), extra={"Content-Security-Policy": csp})
        m = re.match(r"^/m/week/f/([0-9a-f]{16})$", path)
        if m:
            r = receipt_file(cfg, u, m.group(1))
            if not r:
                return h._send(404, "not found", "text/plain")
            with open(r[0], "rb") as f:
                return h._send(200, f.read(), r[1], {"Content-Disposition": "inline", "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox"})
        return h._send(404, "not found", "text/plain")
    import team_chat as TC
    if method != "POST" or not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    if path == "/m/week/exp":
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_MB * 1048576:
            return J(413, {"ok": False, "err": t["e_big"].format(n=MAX_MB)})
        err = add_receipt(cfg, u, q, h.rfile.read(n))
        return J(200 if not err else 400, {"ok": not err, "err": err})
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
