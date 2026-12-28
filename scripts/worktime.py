# -*- coding: utf-8 -*-
"""FLOKTRON · worktime.py — work time: the team marks start / pause / end in Telegram, the manager sees the hours.

How it works (docs/WORKTIME.md):
  1. A team member taps «▶ Start» in the work chat with the bot. With worktime.geo on, Telegram sends ONE location
     point at that moment (the phone asks first). No tracking during the day, no photos, no biometrics.
  2. «⏸ Pause» / «▶ Back» for a break, «⏹ End» at the end of the day.
  3. At worktime.remind_at the bot asks whoever has not ended: «Still at work?» — no answer = the day is flagged
     «no end mark», hours are NOT made up. Only the manager can correct a day, always with a reason (kept in the log).
  4. The dashboard shows who is at work now, today's and this month's hours, and what needs a look.
     Once a month: data/worktime_<YYYY-MM>.xlsx for the accountant (hours, overtime, night, weekend, holidays).

Every mark is one line in data/worktime.jsonl (append-only; corrections are new lines, nothing is rewritten).

    python3 scripts/worktime.py status                     # who is at work now
    python3 scripts/worktime.py month [--month 2026-11]    # → data/worktime_2026-11.xlsx
    python3 scripts/worktime.py remind                     # ask open days (scheduler at remind_at)
    python3 scripts/worktime.py mark --who "Anna" --action start --by dashboard   # any other channel (no Telegram)
    python3 scripts/worktime.py fix --who "Anna" --date 2026-11-26 --end 17:30 --why "forgot to tap"
    python3 scripts/worktime.py invite --name "Anna"             # one-time link for ONE person, lives 24 hours
    python3 scripts/worktime.py remove --who "Anna"                # out of the team (or /remove <chat id> in the bot)
Invite links (0.38): one code = one person — the first chat that opens it owns it, anyone else is refused and the
manager is told. 0.99.89: every invite lives INVITE_HOURS (24) and no longer — the term is a moment ("2026-12-11 09:50"),
not a day; links made earlier with a longer term, and codes written by hand in the config, are cut to 24 hours too.
Network: none here; reminders go through the bot's Api (scripts/bot/telegram_bot.py).
"""
import argparse
import datetime
import functools
import json
import math
import os
import re
import sys
import threading
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)
import at_rest  # noqa: E402  (1.1.8: each line on disk in the encrypted form)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
EVENTS = ("start", "pause", "back", "end", "fix", "still", "yes", "no", "stop")   # still — «▶ Still working»; yes / no — was it work, on a day of leave (scripts/shift_check.py); stop — the contract time a shift without an end was counted by
MOVED = "moved"       # every mark of `who` written above this line belongs to `to` (hand_over); read() applies it and never returns it
FMT = "%Y-%m-%d %H:%M"

TEXT = {
    "en": dict(auto_ask="⏰ Still at work? Your working day by the contract ends at {e}. Started {t}, {h} so far.", auto_closed="⏹ Your day {d} was closed automatically at {e} · end not marked. Worked {h}.", auto_ok="👍 Noted.", ok_btn="👍 Right", off="⏱ Work time is not kept for you — the buttons are removed. Tasks and messages work as before.", start="▶ Start", pause="⏸ Pause", back="▶ Back", end="⏹ End",
               ask_start="Mark the start of work at {t}?", ask_pause="Pause at {t}?",
               ask_back="Back at work at {t}?", ask_end="End the day at {t}?", yes="✅ Yes", no="✖ No", no_done="👌 Nothing marked.",
               how="⏱ Work time: tap the buttons below — «▶ Start» · «⏸ Pause» · «⏹ End». Plain words work too: «start», «pause», «done» — the bot asks to confirm.",
               started="✅ Work started · {t}{site}", paused="⏸ Pause · {t}", backed="▶ Back at work · {t}",
               ended="⏹ Day ended · {t} · {h} today", ended_night="⏹ Shift of {d} ended · {t} · {h}", already="ℹ️ Already at work since {t}.", not_started="ℹ️ The start of work is not marked today.", noend_seen="ℹ️ Shift of {d} since {s}: the end is not marked.",
               on_site=" · {site} ✓", off_site=" · {d} m from {site}", no_geo=" · no location",
               ask_geo="Tap «▶ Start» — Telegram will ask once to share your location at this moment (only this point is kept).",
               remind="⏰ Still at work? Started {t}, {h} so far.", still="▶ Still working", stop_now="⏹ End now",
               keep="👍 OK, the day stays open.", mine="⏱ Today {h} · this week {w} · this month {m}",
               joined="👋 Hello, {n}! You are in the work-time record now. Mark your day with the buttons below.", joined_mgr="👤 {n} joined work time (chat id {c}). Not them? Send /remove {c}",
               invite_bad="⚠️ This invite link no longer works (it was used or it expired). Ask your manager for a new one.",
               invite_used_mgr="⚠️ Someone else opened the invite link of {n} (chat id {c}) — refused. The link is used up; if {n} needs it again, make a new one: worktime.py invite --name …",
               invite_busy="⚠️ This Telegram already belongs to another person of the team. Open the invite in your own Telegram.",
               invite_busy_mgr="⚠️ The invite of {n} was opened in the Telegram of {o} — refused, so that their hours do not mix. The invite still works: {n} opens it in their own Telegram.",
               removed_mgr="✅ chat id {c} ({n}) removed from the team and work time.", not_found="ℹ️ No such person in the team: {c}",
               who_head="👷 At work now", nobody="Nobody is at work now.", forwarded="⚠️ A forwarded location is not accepted — tap «▶ Start».",
               title="Work time", k_now="at work now", k_today="hours today", k_month="hours this month", k_flags="to check", gone_t="🗄 no longer in the team",
               since="since {t}", paused_s="on pause since {t}", done_s="{a}–{b}", absent="no mark today", none="No work-time marks yet. "
               "The team taps «▶ Start» in the bot (docs/WORKTIME.md).", month_head="This month", days="days", hours="hours",
               over="overtime", night="night", weekend="weekend/holiday", flag_noend="no end mark {d}", flag_stop="counted by the contract, no end mark ({d}){why}", stop_why=dict(plan="", late=": began after the working time", off=": a day off or a holiday", none=": no working time in the contract"), stopped="{d} · {s}–{e} · {h}", flag_no="not work ({d})", flag_away="mark on a day away: {k} ({d})", flag_twin="a second start of the same person at {t} ({via}) — not counted, the shift from {t0} counts ({d})", twin_on="ℹ️ Your shift is already on since {t} ({via}) — this mark goes to it.", flag_far="started {dist} m from {site} ({d})",
               flag_nogeo="started without location ({d})", flag_auto="closed automatically at {t} — the contract end, no end mark ({d})", flag_fix="corrected by manager {d}: {why}", flag_long="{h} in one day ({d})", flag_via="marked via {via} ({d})", flag_late="mark «{ev}» {t} arrived {m} min later ({d})",
               late_note="\n🕓 {t}"),
    "ru": dict(auto_ask="⏰ Вы ещё на работе? По договору день до {e}. Начало {t}, уже {h}.", auto_closed="⏹ Ваш день {d} закрыт автоматически в {e} · окончание не отмечено. Отработано {h}.", auto_ok="👍 Принято.", ok_btn="👍 Верно", off="⏱ Учёт рабочего времени для вас не ведётся.", start="▶ Начал работу", pause="⏸ Пауза", back="▶ Продолжил", end="⏹ Закончил",
               ask_start="Отметить начало работы в {t}?", ask_pause="Пауза в {t}?",
               ask_back="Снова на работе в {t}?", ask_end="Закончить день в {t}?", yes="✅ Да", no="✖ Нет", no_done="👌 Ничего не отмечено.",
               how="⏱ Учёт времени: кнопки внизу — «▶ Начал работу» · «⏸ Пауза» · «⏹ Закончил». Можно и словами: «начал», «пауза», «закончил» — бот переспросит.",
               started="✅ Начало работы · {t}{site}", paused="⏸ Пауза · {t}", backed="▶ Работа продолжена · {t}",
               ended="⏹ День закончен · {t} · сегодня {h}", ended_night="⏹ Смена {d} закончена · {t} · {h}", already="ℹ️ Вы уже на работе с {t}.", not_started="ℹ️ Начало работы сегодня не отмечено.", noend_seen="ℹ️ Смена {d} с {s}: окончание не отмечено.",
               on_site=" · {site} ✓", off_site=" · {d} м от «{site}»", no_geo=" · без геоточки",
               ask_geo="Нажмите «▶ Начал работу» — Telegram один раз спросит разрешение отправить место в эту минуту (хранится только эта точка).",
               remind="⏰ Вы ещё на работе? Начало {t}, уже {h}.", still="▶ Ещё работаю", stop_now="⏹ Закончил сейчас",
               keep="👍 Хорошо, день остаётся открытым.", mine="⏱ Сегодня {h} · неделя {w} · месяц {m}",
               joined="👋 Здравствуйте, {n}! Вы подключены к учёту рабочего времени. Отмечайте день кнопками внизу.", joined_mgr="👤 {n} подключился к учёту времени (chat id {c}). Это не он? Отправьте /remove {c}",
               invite_bad="⚠️ Эта ссылка-приглашение больше не действует (уже использована или срок вышел). Попросите новую у управляющего.",
               invite_used_mgr="⚠️ Ссылку-приглашение «{n}» открыл кто-то другой (chat id {c}) — отказано. Ссылка уже использована; если {n} нужна новая: worktime.py invite --name …",
               invite_busy="⚠️ Этот Telegram уже подключён к другому человеку команды. Откройте приглашение в своём Telegram.",
               invite_busy_mgr="⚠️ Приглашение «{n}» открыли в Telegram, который уже подключён к «{o}». Отказано, чтобы часы двух человек не смешались. Приглашение действует: пусть {n} откроет его в своём Telegram.",
               removed_mgr="✅ chat id {c} ({n}) убран из команды и учёта времени.", not_found="ℹ️ В команде такого нет: {c}",
               who_head="👷 Сейчас на работе", nobody="Сейчас на работе никого.", forwarded="⚠️ Пересланное место не принимается — нажмите «▶ Начал работу».",
               title="Учёт рабочего времени", k_now="сейчас на работе", k_today="часов сегодня", k_month="часов за месяц", k_flags="проверить", gone_t="🗄 уже не в команде",
               since="с {t}", paused_s="пауза с {t}", done_s="{a}–{b}", absent="сегодня не отмечался", none="Отметок пока нет. "
               "Сотрудники нажимают «▶ Начал работу» в боте (docs/WORKTIME.md).", month_head="За месяц", days="дней", hours="часов",
               over="сверхурочно", night="ночью", weekend="выходные/праздники", flag_noend="окончание не отмечено ({d})", flag_stop="по договору, окончание не отмечено ({d}){why}", stop_why=dict(plan="", late=": начало после рабочего времени", off=": выходной или праздник", none=": время по договору не указано"), stopped="{d} · {s}–{e} · {h}", flag_no="не работа ({d})", flag_away="отметка в день отсутствия: {k} ({d})", flag_twin="второй старт того же человека в {t} ({via}) — не считается, считается смена с {t0} ({d})", twin_on="ℹ️ Ваша смена уже идёт с {t} ({via}) — отметка пошла в неё.", flag_far="начал в {dist} м от «{site}» ({d})",
               flag_nogeo="начало без геоточки ({d})", flag_auto="закрыто автоматически в {t} — конец по договору, не было отметки ухода ({d})", flag_fix="исправлено управляющим {d}: {why}", flag_long="{h} за один день ({d})", flag_via="отметка через {via} ({d})", flag_late="отметка «{ev}» {t} дошла на {m} мин позже ({d})",
               late_note="\n🕓 {t}"),
    "lv": dict(auto_ask="⏰ Vai vēl esat darbā? Pēc līguma diena līdz {e}. Sākums {t}, jau {h}.", auto_closed="⏹ Jūsu diena {d} slēgta automātiski {e} · beigas nav atzīmētas. Nostrādāts {h}.", auto_ok="👍 Pieņemts.", ok_btn="👍 Pareizi", off="⏱ Darba laika uzskaite jums netiek veikta — pogas noņemtas. Uzdevumi un ziņas darbojas kā līdz šim.", start="▶ Sāku darbu", pause="⏸ Pauze", back="▶ Turpinu", end="⏹ Beidzu",
               ask_start="Atzīmēt darba sākumu {t}?", ask_pause="Pauze {t}?",
               ask_back="Atkal darbā {t}?", ask_end="Beigt dienu {t}?", yes="✅ Jā", no="✖ Nē", no_done="👌 Nekas nav atzīmēts.",
               how="⏱ Darba laiks: pogas apakšā — «▶ Sāku darbu» · «⏸ Pauze» · «⏹ Beidzu». Var arī vārdos: «sāku», «pauze», «beidzu» — bots pārjautās.",
               started="✅ Darba sākums · {t}{site}", paused="⏸ Pauze · {t}", backed="▶ Atkal darbā · {t}",
               ended="⏹ Diena beigta · {t} · šodien {h}", ended_night="⏹ Maiņa {d} beigta · {t} · {h}", already="ℹ️ Jūs jau esat darbā kopš {t}.", not_started="ℹ️ Darba sākums šodien nav atzīmēts.", noend_seen="ℹ️ Maiņa {d} no {s}: beigas nav atzīmētas.",
               on_site=" · {site} ✓", off_site=" · {d} m no «{site}»", no_geo=" · bez vietas",
               ask_geo="Nospiediet «▶ Sāku darbu» — Telegram vienreiz pajautās atļauju nosūtīt atrašanās vietu šajā brīdī (glabā tikai šo punktu).",
               remind="⏰ Vai vēl esat darbā? Sākums {t}, jau {h}.", still="▶ Vēl strādāju", stop_now="⏹ Beidzu tagad",
               keep="👍 Labi, diena paliek atvērta.", mine="⏱ Šodien {h} · nedēļā {w} · mēnesī {m}",
               joined="👋 Sveiki, {n}! Jūs esat pievienots darba laika uzskaitei. Atzīmējiet dienu ar pogām apakšā.", joined_mgr="👤 {n} pievienojās darba laika uzskaitei (chat id {c}). Tas nav viņš? Nosūtiet /remove {c}",
               invite_bad="⚠️ Šī uzaicinājuma saite vairs nedarbojas (jau izmantota vai beidzies termiņš). Palūdziet jaunu vadītājam.",
               invite_used_mgr="⚠️ Uzaicinājuma saiti «{n}» atvēra kāds cits (chat id {c}) — atteikts. Saite jau izmantota; ja {n} vajag jaunu: worktime.py invite --name …",
               invite_busy="⚠️ Šis Telegram jau ir piesaistīts citam komandas darbiniekam. Atveriet uzaicinājumu savā Telegram.",
               invite_busy_mgr="⚠️ Uzaicinājumu «{n}» atvēra Telegram, kas jau piesaistīts «{o}». Atteikts, lai divu cilvēku stundas nesajauktos. Uzaicinājums ir derīgs: lai {n} to atver savā Telegram.",
               removed_mgr="✅ chat id {c} ({n}) izņemts no komandas un darba laika uzskaites.", not_found="ℹ️ Komandā tāda nav: {c}",
               who_head="👷 Tagad darbā", nobody="Tagad darbā neviena nav.", forwarded="⚠️ Pārsūtīta vieta netiek pieņemta — nospiediet «▶ Sāku darbu».",
               title="Darba laika uzskaite", k_now="tagad darbā", k_today="stundas šodien", k_month="stundas mēnesī", k_flags="pārbaudīt", gone_t="🗄 vairs nav komandā",
               since="kopš {t}", paused_s="pauze kopš {t}", done_s="{a}–{b}", absent="šodien nav atzīmējies", none="Atzīmju vēl nav. "
               "Darbinieki spiež «▶ Sāku darbu» botā (docs/WORKTIME.md).", month_head="Mēnesī", days="dienas", hours="stundas",
               over="virsstundas", night="naktī", weekend="brīvdienas/svētki", flag_noend="nav beigu atzīmes {d}", flag_stop="pēc līguma, nav beigu atzīmes ({d}){why}", stop_why=dict(plan="", late=": sākums pēc darba laika", off=": brīvdiena vai svētki", none=": līgumā darba laiks nav norādīts"), stopped="{d} · {s}–{e} · {h}", flag_no="nav darbs ({d})", flag_away="atzīme prombūtnes dienā: {k} ({d})", flag_twin="tā paša cilvēka otrs sākums {t} ({via}) — netiek skaitīts, skaitās maiņa no {t0} ({d})", twin_on="ℹ️ Jūsu maiņa jau notiek kopš {t} ({via}) — atzīme aiziet uz to.", flag_far="sāka {dist} m no «{site}» ({d})",
               flag_nogeo="sāka bez vietas ({d})", flag_auto="slēgts automātiski {t} — beigas pēc līguma, nebija beigu atzīmes ({d})", flag_fix="labojis vadītājs {d}: {why}", flag_long="{h} vienā dienā ({d})", flag_via="atzīme caur {via} ({d})", flag_late="atzīme «{ev}» {t} pienāca {m} min vēlāk ({d})",
               late_note="\n🕓 {t}"),
}


def texts(lang):
    return TEXT.get(lang) or TEXT["en"]


def wcfg(cfg):
    w = dict(cfg.get("worktime") or {})
    w.setdefault("day_hours", 8)
    w.setdefault("week_hours", 40)
    w.setdefault("remind_at", "20:00")
    w.setdefault("night", ["22:00", "06:00"])
    w.setdefault("radius_m", 300)
    if midnight_cfg(w) and "_plan" not in w:
        w["_plan"], w["_off"] = plans(cfg), _days_off(cfg)
    return w


def events_path(cfg, data=None):
    w = cfg.get("worktime") or {}
    return os.path.expanduser(w.get("file") or os.path.join(data or DATA, "worktime.jsonl"))


UNITS = {"en": ("h", "min"), "ru": ("ч", "мин"), "lv": ("st.", "min")}
_LANG = ["en"]   # set by collect()/mark() for the texts they build


def hm(minutes, lang=None):
    h, m = UNITS.get(lang or _LANG[0], UNITS["en"])
    minutes = int(round(minutes))
    return f"{minutes // 60} {h} {minutes % 60:02d} {m}" if minutes >= 60 else f"{minutes} {m}"


def hdec(minutes):
    return round(minutes / 60, 2)


def hnum(minutes, lang=None):
    """Hours for people: one decimal, comma in ru/lv (194,4); 0 → «—»."""
    if not minutes:
        return "—"
    s = f"{minutes / 60:.1f}"
    return s.replace(".", ",") if (lang or _LANG[0]) in ("ru", "lv", "de", "lt", "et") else s


# ---------------------------------------------------------------- location
def distance_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return int(2 * r * math.asin(math.sqrt(a)))


def nearest_site(w, lat, lon):
    """(site name, distance m, inside radius) — or ("", None, None) without sites in config."""
    best = None
    for s in w.get("sites") or []:
        try:
            d = distance_m(float(lat), float(lon), float(s["lat"]), float(s["lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        if best is None or d < best[1]:
            best = (str(s.get("name") or "?"), d, d <= float(s.get("radius_m") or w.get("radius_m") or 300))
    return best or ("", None, None)


# ---------------------------------------------------------------- the log
def clean(s, n=120):
    return re.sub(r"[\x00-\x1f]", " ", str(s or "")).strip()[:n]


def add(path, who, name, ev, ts=None, lat=None, lon=None, site="", dist=None, by="bot", **extra):
    """Append one mark. ts = 'YYYY-MM-DD HH:MM' (default now). Returns the record."""
    if ev not in EVENTS and ev != MOVED:
        raise ValueError(ev)
    rec = {"ts": ts or datetime.datetime.now().strftime(FMT), "who": str(who), "name": clean(name, 60), "ev": ev, "by": by}
    if lat is not None and lon is not None:
        rec.update(lat=round(float(lat), 5), lon=round(float(lon), 5))   # ~1 m — enough, no more precision than needed
    if site:
        rec["site"] = clean(site, 60)
    if dist is not None:
        rec["dist"] = int(dist)
    for k, v in extra.items():
        if v not in (None, ""):
            rec[k] = clean(v, 200) if isinstance(v, str) else v
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(at_rest.line_out(json.dumps(rec, ensure_ascii=False)) + "\n")
    return rec


_READ = {}            # 0.69.2: path → [inode, offset, first bytes, marks] — a month of 250 people was read in full on every press
_READ_LOCK = threading.Lock()


def read(path):
    """The marks, oldest first (copies — callers may change them). Only the lines added since the last call are read."""
    if not path or not os.path.exists(path):
        return []
    with _READ_LOCK:
        try:
            st = os.stat(path)
            with open(path, "rb") as f:
                head = f.read(256)
                c = _READ.get(path)
                if not c or c[0] != st.st_ino or st.st_size < c[1] or not head.startswith(c[2][:len(head)]) or len(head) < len(c[2]):
                    c = [st.st_ino, 0, head, []]
                if st.st_size > c[1]:
                    f.seek(c[1])
                    raw = f.read(st.st_size - c[1])
                    end = raw.rfind(b"\n") + 1
                    new = []
                    for line in raw[:end].decode("utf-8", "replace").splitlines():
                        line = at_rest.line_in(line)
                        if not line:
                            continue
                        try:
                            r = json.loads(line)
                            _t(r["ts"])
                        except (ValueError, KeyError, TypeError):
                            continue
                        if isinstance(r, dict) and r.get("ev") == MOVED and r.get("who") and r.get("to"):
                            for e in c[3] + new:
                                if e["who"] == r["who"]:
                                    e["who"] = r["to"]
                            continue
                        if isinstance(r, dict) and r.get("ev") in EVENTS and r.get("who"):
                            new.append(r)
                    if new:
                        c[3] = sorted(c[3] + new, key=lambda r: r["ts"]) if c[3] and new[0]["ts"] < c[3][-1]["ts"] or \
                            any(a["ts"] > b["ts"] for a, b in zip(new, new[1:])) else c[3] + new
                    c[1] += end
                    c[2] = head
                _READ[path] = c
        except OSError:
            return []
        return [dict(r) for r in c[3]]


def hand_over(cfg, path, old, new, name=""):
    """The hours stay with the person, not with the chat: the marks made so far under `old` are from now on the marks of `new`.
    A line is added, nothing is rewritten. Who gets the same chat or phone next starts from an empty sheet."""
    old, new = str(old or ""), str(new or "")
    if not old or not new or old == new:
        return
    if any(e["who"] == old for e in read(path)):
        add(path, old, name, MOVED, by="desk", to=new)
    import place_check
    place_check.hand_over(place_check.path_for(path), old, new)
    try:
        import hours_month
        hours_month.hand_over(cfg, old, new)
    except Exception:  # noqa: BLE001 — no register in this build, or it does not open: it only marks differences, the hours are above
        pass


def follow(cfg, path, pid, cid, name=""):
    """The person pressed Start: the marks made before that under the page id go on under the chat id. Not when a shift is
    still open or the two overlap — those are shown as twins, for the manager to look at."""
    evs = read(path)
    a, b = [e for e in evs if e["who"] == str(pid) and e["ev"] != "fix"], [e for e in evs if e["who"] == str(cid) and e["ev"] != "fix"]
    if a and a[-1]["ev"] not in ("start", "pause", "back", "still") and (not b or a[-1]["ts"] <= b[0]["ts"]):
        hand_over(cfg, path, pid, cid, name)


# ---------------------------------------------------------------- days
@functools.lru_cache(maxsize=65536)
def _t(s):
    return datetime.datetime.strptime(s, FMT)


def apply_fixes(evs):
    """A manager fix (ev=fix, date, start/end, why) replaces that person's start or end mark of that day.
    0.99.28: an end fix on a day whose last shift is still open closes THAT shift (it used to move the end of an
    earlier, finished shift of the same day), and a mark the fix adds carries the person's name from that day —
    a fix given by an id never renames the person (which also hid a twin shift)."""
    fixes = [e for e in evs if e["ev"] == "fix"]
    rest = [e for e in evs if e["ev"] != "fix"]
    for fx in fixes:
        d = fx.get("date") or fx["ts"][:10]
        mine = lambda: [e for e in rest if e["who"] == fx["who"] and e["ts"][:10] == d]
        name = next((e.get("name") for e in reversed(mine()) if e.get("name")), "") or fx.get("name", "")
        for part in ("start", "end"):
            hhmm = fx.get(part)
            if not hhmm:
                continue
            same = [e for e in mine() if e["ev"] == part]
            ts = f"{d} {hhmm}"
            begun = [e["ts"] for e in mine() if e["ev"] == "start"]
            if part == "end" and begun and ts <= begun[-1] and not (same and same[-1]["ts"] > begun[-1]):
                # the last shift of the day started later than this time: it ended the next day (a night shift)
                nxt = (_t(ts) + datetime.timedelta(days=1)).strftime(FMT)
                after = [e for e in rest if e["who"] == fx["who"] and e["ts"] > begun[-1] and e["ev"] in ("start", "end")]
                if after and after[0]["ev"] == "end":
                    after[0].update(ts=nxt, fixed=fx.get("why", ""))
                else:
                    rest.append({"ts": nxt, "who": fx["who"], "name": name, "ev": "end", "by": "manager", "fixed": fx.get("why", "")})
                    rest.sort(key=lambda e: e["ts"])
                continue
            if part == "end" and same:
                starts = [e for e in mine() if e["ev"] == "start"]
                if starts and starts[-1]["ts"] > same[-1]["ts"] and ts >= starts[-1]["ts"]:
                    same = []              # the last shift of the day is open: the fix closes it
            if same:
                (same[0] if part == "start" else same[-1]).update(ts=ts, fixed=fx.get("why", ""))
            else:
                rest.append({"ts": ts, "who": fx["who"], "name": name, "ev": part, "by": "manager", "fixed": fx.get("why", "")})
    rest.sort(key=lambda r: r["ts"])
    return rest, fixes


def night_minutes(a, b, night):
    """Minutes of [a, b) that fall in the night window (e.g. 22:00–06:00)."""
    n0, n1 = (datetime.datetime.strptime(x, "%H:%M").time() for x in night)
    total, t = 0, a
    while t < b:
        nt = t.time()
        inside = (nt >= n0 or nt < n1) if n0 > n1 else (n0 <= nt < n1)
        total += inside
        t += datetime.timedelta(minutes=1)
    return total


MAX_SHIFT_H = 20   # a start without an end for longer than this is a «no end mark» day, never counted


RX_DAY = re.compile(r"^\d{4}-\d\d-\d\d$")


# ---------------------------------------------------------------- the counter stops at midnight
def midnight_cfg(w):
    """worktime.midnight: {enabled, from, ask_after_min} → {"from", "ask"} or None when it is off.
    An open shift stops at 00:00; without an end mark only the working time by the contract is counted."""
    m = (w or {}).get("midnight") or {}
    if not isinstance(m, dict) or m.get("enabled") is not True:
        return None
    try:
        ask = max(0, int(m.get("ask_after_min", 60)))
    except (TypeError, ValueError):
        ask = 60
    return {"from": str(m.get("from")) if RX_DAY.match(str(m.get("from") or "")) else "", "ask": ask}


def stops(w, date):
    """Does a shift that started on this date stop at midnight? Days before midnight.from stay as they were."""
    m = midnight_cfg(w)
    return bool(m) and date >= m["from"]


RX_DAYS = re.compile(r"^0?1?2?3?4?5?6?$")       # working days: «01234» = Monday–Friday
SCHED_F = ("day_start", "day_end", "sat_start", "sat_end")


def sched_path(cfg):
    import task_notice
    return os.path.join(task_notice.data_dir(cfg), "schedule.json")


def company(cfg):
    """The working time of the company: what the manager set in «👥 Team» → «Company schedule» (data/schedule.json), otherwise
    worktime.day_start / day_end / sat_start / sat_end / work_days / lunch_min of config.yaml. A person's own values in «👥 Team» win."""
    w, own = cfg.get("worktime") or {}, _read_json(sched_path(cfg))
    s = own if isinstance(own, dict) and own.get("day_end") else w
    out = {k: str(s.get(k)) if HHMM.match(str(s.get(k) or "")) else "" for k in SCHED_F}
    d = str(s.get("work_days") or "")
    out["work_days"] = d if RX_DAYS.match(d) else ""
    lm = s.get("lunch_min")
    out["lunch_min"] = lm if isinstance(lm, int) else w.get("lunch_min", 0)
    return out


def set_company(cfg, d):
    """→ "" or the code of an error. Shifts already stopped keep the time they were counted by (keep_stops)."""
    s = {k: str(d.get(k) or "").strip() for k in SCHED_F}
    days_, lm = str(d.get("work_days") or ""), str(d.get("lunch_min") if d.get("lunch_min") is not None else "0")
    if any(v and not HHMM.match(v) for v in s.values()) or not s["day_start"] or not s["day_end"] or s["day_start"] == s["day_end"] \
            or bool(s["sat_start"]) != bool(s["sat_end"]) or (s["sat_start"] and s["sat_start"] == s["sat_end"]):
        return "day_t"
    if not days_ or not RX_DAYS.match(days_) or lm not in ("0", "30", "45", "60"):
        return "bad"
    if "5" not in days_:
        s["sat_start"] = s["sat_end"] = ""
    _write_json(sched_path(cfg), {**s, "work_days": days_, "lunch_min": int(lm)})
    return ""


def plans(cfg):
    """{who: {"a", "b", "sa", "sb", "wd"}} — the working time by the contract, from–to, a separate Saturday, the working days;
    "" — not set. The company's come from company(), what a person has of their own — from «👥 Team»; the end — from day_ends()."""
    co = company(cfg)

    def ok(v):
        return str(v) if HHMM.match(str(v or "")) else ""
    base = {"a": co["day_start"], "sa": co["sat_start"], "sb": co["sat_end"], "wd": co["work_days"]}

    def own(u):
        """What the person has of their own, over the company's."""
        o = {k: ok(u.get(f)) for k, f in (("a", "day_start"), ("sa", "sat_start"), ("sb", "sat_end")) if ok(u.get(f))}
        wd = str(u.get("work_days") or "")
        if wd and RX_DAYS.match(wd):
            o["wd"] = wd
        elif o.get("sb") and base["wd"] and "5" not in base["wd"]:      # a Saturday of their own
            o["wd"] = "".join(sorted(base["wd"] + "5"))
        return o
    out = {who: dict(base, b=e) for who, e in day_ends(cfg, events_path(cfg)).items()}
    try:
        import team as T
        for pid, u in T.load(cfg).items():
            who = str(u.get("worktime_who") or "") or T.chat_of(cfg, u) or str(pid)
            if u.get("time") and u.get("day_hours") == "free":          # self-employed, no norm: no time by a contract
                out.pop(who, None)
            elif who in out:
                out[who].update(own(u))
        import week                                              # switched off with the counter running: that day is counted by the contract too
        for u in week.archived(cfg).values():
            if u.get("time") and u.get("day_hours") != "free" and u["worktime_who"] not in out:
                out[u["worktime_who"]] = dict(base, b=ok(u.get("day_end")) or co["day_end"], **own(u))
    except Exception as e:  # noqa: BLE001 — a broken team file never hides the hours
        print(f"worktime plans: {str(e)[:100]}")
    for page, who in links(cfg).items():                    # marks made on the page before the bot was linked: the same contract
        if who in out:
            out[page] = out[who]
    return out


def _days_off(cfg):
    """A test «is this date a public holiday»: the country of the company (calendar_days), its own days, worktime.holidays."""
    import calendar_days as CD
    comp, seen = cfg.get("company") or {}, {}
    own = {str(x) for x in ((cfg.get("worktime") or {}).get("holidays") or [])}

    def off(d):
        if d.year not in seen:
            seen[d.year] = CD.holidays(d.year, comp.get("country", ""), comp.get("holidays") or ())
        return d.isoformat() in own or d in seen[d.year]
    return off


def _at(d, hhmm):
    return datetime.datetime.combine(d, datetime.time.fromisoformat(hhmm))


def _night(p):
    return bool(p and p["a"] and p["b"] and p["b"] <= p["a"])


def limit_of(w, p, t0):
    """The moment an open shift stops: 00:00 after its start; for a night schedule — the next noon, so that the night is one shift."""
    d = t0.replace(hour=0, minute=0)
    if _night(p):
        return d + datetime.timedelta(hours=12 if t0.hour < 12 else 36)
    return d + datetime.timedelta(days=1)


def plan_at(w, p, t0):
    """The working time by the contract on the day of this start → (from or None, to, "") or (None, None, why):
    «none» — no time in the contract, «off» — a day off."""
    if not p or not p["b"]:
        return None, None, "none"
    d, a, b = t0.date(), p["a"], p["b"]
    if _night(p) and t0.time() < _at(d, b).time():
        d -= datetime.timedelta(days=1)                      # after midnight: still the night that began yesterday
    off = w.get("_off")
    wd = p.get("wd") or ("012345" if p["sb"] else "01234")
    if str(d.weekday()) not in wd or (off and off(d)):
        return None, None, "off"
    if d.weekday() == 5 and p["sb"]:
        a, b = p["sa"], p["sb"]
    to = _at(d, b)
    if a and to <= _at(d, a):
        to += datetime.timedelta(days=1)
    return (_at(d, a) if a else None), to, ""


def _stopped(w, sh, p, rec=None):
    """A shift without an end, after it was stopped: only what lies inside the contract time counts →
    {why: plan | late | off | none, worked, night, pause, end}. rec — the contract time written down when it stopped."""
    t0 = _t(sh["start"]["ts"])
    lim = limit_of(w, p, t0)
    if rec:
        a, b, why = (_t(rec["a"]) if rec.get("a") else None), (_t(rec["b"]) if rec.get("b") else None), rec.get("why") or ""
    else:
        a, b, why = plan_at(w, p, t0)
    if b and t0 >= b:
        why = "late"
    if why:
        return dict(why=why, worked=0, night=0, pause=0, end=lim)
    a, seg, segs, pause = max(a, t0) if a else t0, t0, [], 0
    for e in sh["marks"]:
        x = _t(e["ts"])
        if e["ev"] == "pause" and seg:
            segs.append((seg, x))
            seg = None
        elif e["ev"] == "back" and not seg:
            pause += max(0, (min(x, b) - max(segs[-1][1], a)).total_seconds() / 60)
            seg = x
    if seg:
        segs.append((seg, b))
    segs = [(max(x, a), min(y, b)) for x, y in segs]
    segs = [(x, y) for x, y in segs if x < y]
    return dict(why="plan", worked=sum((y - x).total_seconds() / 60 for x, y in segs), night=sum(night_minutes(x, y, w["night"]) for x, y in segs),
                pause=pause, end=segs[-1][1] if segs else a)


def _reach(sh):
    """The moment the MAX_SHIFT_H limit is counted from: the start, or the last «▶ Still working»."""
    return max([sh["start"]["ts"]] + [e["ts"] for e in sh["marks"] if e["ev"] == "still"])


def sessions(evs):
    """Marks of one person in time order → shifts [{start, marks, end}]; a night shift may end the next day."""
    out, cur = [], None
    for e in evs:
        if e["ev"] == "start":
            if cur:
                out.append(cur)          # a new start while one is open: the open one had no end
            cur = {"start": e, "marks": [], "end": None}
        elif cur:
            if (_t(e["ts"]) - _t(_reach(cur))).total_seconds() > MAX_SHIFT_H * 3600:
                out.append(cur)
                cur = None
                continue
            if e["ev"] == "end":
                cur["end"] = e
                out.append(cur)
                cur = None
            else:
                cur["marks"].append(e)
    if cur:
        out.append(cur)
    return out


def days(evs, now=None, w=None, holidays=(), alias=None):
    """Marks → one row per shift (the day = the day of its start): start, end, pause, worked minutes, flags."""
    w = w or wcfg({})
    now = now or datetime.datetime.now()
    evs, fixes = apply_fixes(list(evs))
    fixed = {(e["who"], e.get("date"), e.get("start")): e for e in evs if e["ev"] == "stop"}
    evs = [e for e in evs if e["ev"] != "stop"]
    said = {(e["who"], e.get("date"), e.get("start")): e["ev"] for e in evs if e["ev"] in ("yes", "no")}
    evs = [e for e in evs if e["ev"] not in ("yes", "no")]
    per = {}
    for e in evs:
        per.setdefault(e["who"], []).append(e)
    rows = []
    for who, es in per.items():
        name = next((e.get("name") for e in reversed(es) if e.get("name")), who)
        for sh in sessions(es):
            start, end = sh["start"], sh["end"]
            d = start["ts"][:10]
            t0 = _t(start["ts"])
            alive = end is None and (now - _t(_reach(sh))).total_seconds() <= MAX_SHIFT_H * 3600
            cut = None
            if end is None and stops(w, d):
                p = w["_plan"].get(who) or w["_plan"].get((alias or {}).get(who))
                rec = fixed.get((who, d, start["ts"][11:]))
                alive = now < limit_of(w, p, t0)
                cut = None if alive else _stopped(w, sh, p, rec)
            stop = _t(end["ts"]) if end else (now if alive else None)
            pause, p0, worked, nightm, seg0 = 0, None, 0, 0, t0
            for e in sh["marks"]:
                if e["ev"] == "pause" and p0 is None:
                    p0 = _t(e["ts"])
                    worked += (p0 - seg0).total_seconds() / 60
                    nightm += night_minutes(seg0, p0, w["night"])
                elif e["ev"] == "back" and p0 is not None:
                    pause += (_t(e["ts"]) - p0).total_seconds() / 60
                    p0, seg0 = None, _t(e["ts"])
            if stop and p0 is None:
                worked += max(0, (stop - seg0).total_seconds() / 60)
                nightm += night_minutes(seg0, stop, w["night"])
            elif stop and p0 is not None:
                pause += (stop - p0).total_seconds() / 60
            state = "done" if end else ("pause" if p0 is not None else "work") if alive else "noend"
            if state == "noend":
                worked, nightm = 0, 0          # no end mark → hours are not made up; the manager fixes the day
            flags, held, unconf = [], "", 0
            if cut:
                state, worked, nightm, pause = "done", cut["worked"], cut["night"], cut["pause"]
                flags.append(("stop", {"why": cut["why"]}))
            elif state == "noend":
                flags.append(("noend", {}))
            word = said.get((who, d, start["ts"][11:]), "")
            if word == "no":
                worked, nightm = 0, 0
                flags.append(("no", {}))
            if start.get("dist") is not None and start.get("site") and start.get("inside") is False:
                flags.append(("far", {"dist": start["dist"], "site": start["site"]}))
            if w.get("geo") and start.get("lat") is None and start.get("by") == "bot":
                flags.append(("nogeo", {}))
            if start.get("by") not in (None, "bot", "manager"):
                flags.append(("via", {"via": start["by"]}))
            for e in [start] + sh["marks"] + ([end] if end else []):
                if e.get("late") and not any(f[0] == "late" and f[1]["t"] == e["ts"][11:] for f in flags):
                    flags.append(("late", {"ev": e["ev"], "t": e["ts"][11:], "m": e["late"]}))
            if end and end.get("by") == "auto":
                flags.append(("auto", {"t": end["ts"][11:]}))
            for f in fixes:
                if f["who"] == who and (f.get("date") or f["ts"][:10]) == d:
                    flags.append(("fix", {"why": f.get("why", "")}))
            if worked > 12 * 60:
                flags.append(("long", {"h": hm(worked)}))
            wk = datetime.date.fromisoformat(d).weekday() >= 5 or d in holidays
            rows.append(dict(who=who, name=name, date=d, start=start["ts"][11:], end=end["ts"][11:] if end else cut["end"].strftime("%H:%M") if cut else "",
                             end_day=end["ts"][:10] if end else "", site=start.get("site", ""), inside=start.get("inside"),
                             dist=start.get("dist"), pause=int(pause), worked=int(worked), night=int(nightm), weekend=wk,
                             state=state, over=0 if cut else int(max(0, worked - w["day_hours"] * 60)), flags=flags,
                             since=(p0.strftime("%H:%M") if p0 else start["ts"][11:]), via=start.get("by") or "bot",
                             held=held, unconf=unconf, word=word, stop=cut["why"] if cut else "",
                             src="contract" if cut else "fix" if any(x[0] == "fix" for x in flags) else "mark",      # where the hours come from
                             kept=bool(cut and (who, d, start["ts"][11:]) in fixed)))
    rows.sort(key=lambda r: (r["date"], r["start"], r["who"]))
    _twins(rows, alias)
    return rows


def _day_counts(r):
    """A shift that waits for the decision, or is not work, is not a day of work (yet)."""
    return 0 if r["held"] or r["word"] == "no" else 1


def away(cfg, rows, now=None):
    """The same rows, compared with the leave and the sick days of the company (scripts/shift_check.py); without them — as they are."""
    import shift_check as SC
    return SC.mark_away(cfg, rows, now)


def person_key(name):
    """One person under two ids (Telegram chat id and a page id): the same name, case and spaces aside."""
    return " ".join(str(name or "").split()).casefold()


def _page_ids(cfg):
    try:
        import channels as C
        return set(C.people(cfg)) if C.enabled(cfg) else set()
    except Exception:  # noqa: BLE001 — without channels only the bot's list counts
        return set()


def links(cfg):
    """Page id → the id its marks go to (channels.people.<id>.worktime_who, set when the person pressed Start in the bot).
    A mark made on the page BEFORE that link is the same person — this map says so."""
    try:
        import channels as C
        if not C.enabled(cfg):
            return {}
        return {pid: u["worktime_who"] for pid, u in C.people(cfg).items() if u.get("worktime_who") and u["worktime_who"] != pid}
    except Exception:
        return {}


def same_person(a, b, alias=None):
    """Two shift rows of one person: the same id after the page→bot link, or the same name (case and spaces aside)."""
    al = alias or {}
    if al.get(a["who"], a["who"]) == al.get(b["who"], b["who"]):
        return True
    k = person_key(a["name"])
    return bool(k) and k == person_key(b["name"])


def _twins(rows, alias=None):
    """Two shifts of one person under two ids (Telegram chat id and a page id) that overlap on one day: the later one
    is a twin — flagged for the manager and NOT counted (worked = 0), so a person never goes to the accountant twice."""
    seen = {}
    for r in rows:
        for o in seen.get(r["date"], []):
            if o["who"] == r["who"] or not same_person(o, r, alias):
                continue
            o_end = (o["end"] or "99:99") if o["end_day"] in ("", o["date"]) and not o["stop"] else "99:99"
            if r["start"] < o_end:
                r["flags"].append(("twin", {"t": r["start"], "t0": o["start"], "via": r.get("via") or "?"}))
                r["twin_of"], r["worked"], r["night"], r["over"], r["held"] = o["who"], 0, 0, 0, ""
                break
        if not r.get("twin_of"):
            seen.setdefault(r["date"], []).append(r)


def flag_text(f, row, L):
    k, a = f
    d = datetime.date.fromisoformat(row["date"]).strftime("%d.%m")
    if k == "late":
        a = dict(a, ev=L.get(a["ev"], a["ev"]))
    if k == "stop":
        a = {"why": L["stop_why"].get(a["why"], "")}
    return L["flag_" + k].format(d=d, **a)


# ---------------------------------------------------------------- summaries
def joined_path(log):
    """People who joined with an invite link (worktime.invites) — kept next to the log."""
    return os.path.join(os.path.dirname(os.path.abspath(log)), "worktime_people.json")


def joined(log):
    try:
        with open(joined_path(log), encoding="utf-8") as f:
            d = json.load(f)
        return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def invites_path(log):
    """Invites made with `worktime.py invite` (long random code, expiry) — kept next to the log."""
    return os.path.join(os.path.dirname(os.path.abspath(log)), "worktime_invites.json")


def used_path(log):
    """Which chat used which invite code — an invite works for ONE person only."""
    return os.path.join(os.path.dirname(os.path.abspath(log)), "worktime_invites_used.json")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_json(path, d):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    durable.replace(tmp, path)


INVITE_HOURS = 24          # 0.99.89: how long any invite link can be opened. Not a setting — a longer term is refused.
_MIN = "%Y-%m-%d %H:%M"


def invite_over(until, now=None):
    """Has the term passed? `until` is a moment "YYYY-MM-DD HH:MM" (0.99.89) or an old whole day "YYYY-MM-DD"."""
    u = str(until or "").replace("T", " ")[:16]
    if not u:
        return False
    return u < (now or datetime.datetime.now()).strftime(_MIN if len(u) > 10 else "%Y-%m-%d")


def invite_until_text(until, year=True):
    """"2026-12-11 09:50" → "11.12.2026 09:50" (for messages and pages); an old whole day → "11.12.2026"."""
    u = str(until or "").replace("T", " ")[:16]
    day, _, hm = u.partition(" ")
    p = day.split("-")
    if len(p) != 3:
        return u
    return ".".join(reversed(p if year else p[1:])) + (" " + hm if hm else "")


def seen_path(log):
    """When a code written by hand in the config was first seen — its 24 hours count from that moment."""
    return os.path.join(os.path.dirname(os.path.abspath(log)), "worktime_invites_seen.json")


def _cap(until, limit):
    """The earlier of an old term (a day = its end, or a moment) and `limit`, as a moment."""
    u = str(until or "").replace("T", " ")[:16]
    if len(u) == 10:
        u += " 23:59"
    lim = limit.strftime(_MIN)
    return min(u, lim) if len(u) == 16 else lim


def settle(log, w=None, now=None):
    """0.99.89 — no invite outlives 24 hours. Links made before (a term in days) and not used yet get the earlier of
    their old day and now + 24 h; a code written by hand in the config starts its 24 hours the first time it is seen
    here. People who already joined are not touched. → how many terms were cut."""
    now = now or datetime.datetime.now()
    used, n = _read_json(used_path(log)), 0
    d = _read_json(invites_path(log))
    for code, v in d.items():
        if isinstance(v, dict) and code not in used and len(str(v.get("until") or "")) <= 10:
            v["until"] = _cap(v.get("until"), now + datetime.timedelta(hours=INVITE_HOURS))
            n += 1
    if n:
        _write_json(invites_path(log), d)
    hand = [str(k) for k in ((w or {}).get("invites") or {})]
    seen = _read_json(seen_path(log))
    new = [k for k in hand if k not in seen and k not in used]
    if new:
        seen.update({k: now.strftime(_MIN) for k in new})
        _write_json(seen_path(log), seen)
    return n + len(new)


def invites(log, w):
    """code → {name, until} from worktime.invites (config: "code": "Name" or "code": {name, until}) + made by the CLI.
    A config code has no clock of its own: its term is 24 hours from the moment it was first seen (see settle), or its
    own `until` when that comes earlier."""
    out = {}
    seen = _read_json(seen_path(log))
    for k, v in ((w or {}).get("invites") or {}).items():
        name, own = (str(v.get("name") or ""), v.get("until")) if isinstance(v, dict) else (str(v), (w or {}).get("invites_until"))
        try:
            lim = datetime.datetime.strptime(str(seen.get(str(k)) or ""), _MIN) + datetime.timedelta(hours=INVITE_HOURS)
        except ValueError:
            lim = datetime.datetime.now() + datetime.timedelta(hours=INVITE_HOURS)
        out[str(k)] = {"name": name, "until": _cap(own, lim)}
    for k, v in _read_json(invites_path(log)).items():
        if isinstance(v, dict):
            out[str(k)] = {"name": str(v.get("name") or ""), "until": str(v.get("until") or "")}
        else:
            out[str(k)] = {"name": str(v), "until": ""}
    return {k: v for k, v in out.items() if v["name"]}


def join_check(log, w, code, chat_id, now=None, taken=""):
    """Invite link t.me/<bot>?start=<code>. → (name, status): ok · again (same person) · unknown · used · expired · busy.
    One code = one person: the first chat that opens it owns it; any other chat is refused (and the manager told).
    Expired (the term has passed; 24 hours at most) = refused. Only status ok/again joins.
    One chat = one person too: a chat that already belongs to somebody else (`taken` — found by scripts/team.py
    chat_taken — or joined here under another name) is refused, else the two would share one sheet of hours. The invite
    stays unused: the right person can still open it."""
    now = now or datetime.datetime.now()
    settle(log, w, now)
    inv = invites(log, w).get(str(code))
    if not inv:
        return "", "unknown"
    name, chat = inv["name"], str(chat_id)
    used = _read_json(used_path(log))
    people_ = joined(log)
    if str(code) not in used:   # joined before invites were one-time (0.38): the person with that name owns the code
        owner = next((c for c, n in people_.items() if n == name), "")
        if owner:
            used[str(code)] = {"chat": owner, "ts": "before 0.38"}
            _write_json(used_path(log), used)
    if str(code) in used:
        return (name, "again") if str(used[str(code)].get("chat")) == chat else (name, "used")
    if not inv["until"] or invite_over(inv["until"], now):
        return name, "expired"
    if taken or people_.get(chat, name) != name:
        return name, "busy"
    used[str(code)] = {"chat": chat, "ts": now.strftime(FMT)}
    _write_json(used_path(log), used)
    people_[chat] = name
    _write_json(joined_path(log), people_)
    return name, "ok"


def join(log, w, code, chat_id):
    """Old call: the name when the code lets this chat in, else ''."""
    name, st = join_check(log, w, code, chat_id)
    return name if st in ("ok", "again") else ""


def new_invite(log, name, days=None, now=None, hours=INVITE_HOURS):
    """A new one-time invite: long random code, valid `hours` hours — 24 at most (0.99.89). `days` is kept for old
    callers and is not used: a link never lives longer than a day. → (code, until "YYYY-MM-DD HH:MM")."""
    import secrets
    now = now or datetime.datetime.now()
    settle(log, None, now)
    code = "wt-" + secrets.token_hex(8)
    try:
        hours = max(1, min(int(hours or INVITE_HOURS), INVITE_HOURS))
    except (TypeError, ValueError):
        hours = INVITE_HOURS
    until = (now + datetime.timedelta(hours=hours)).strftime(_MIN)
    d = _read_json(invites_path(log))
    d[code] = {"name": clean(name, 60), "until": until}
    _write_json(invites_path(log), d)
    return code, until


def remove(log, who):
    """Take a person out of the team (joined by invite): chat id or name. → name removed or ''."""
    people_ = joined(log)
    chat = next((c for c, n in people_.items() if c == str(who) or n.lower() == str(who).lower()), "")
    if not chat:
        return ""
    name = people_.pop(chat)
    _write_json(joined_path(log), people_)
    return name


def people(cfg, log=None):
    """chat id → name: worktime.people + who joined by an invite link, else telegram.voice.users."""
    w = cfg.get("worktime") or {}
    tg = cfg.get("telegram") or {}
    p = joined(log) if log else {}
    p.update({str(k): str(v) for k, v in (w.get("people") or {}).items()})
    if not p:
        p = {str(k): str(v) for k, v in ((tg.get("voice") or {}).get("users") or {}).items()}
    return p


def collect(cfg, data=None, now=None):
    """Everything the dashboard shows about work time."""
    now = now or datetime.datetime.now()
    w = wcfg(cfg)
    lang = (cfg.get("company") or {}).get("language", "en")
    L = texts(lang)
    _LANG[0] = lang
    hol = {str(h) for h in (w.get("holidays") or [])}
    alias = links(cfg)
    rows = away(cfg, days(read(events_path(cfg, data)), now, w, hol, alias), now)
    today, month = now.date().isoformat(), now.strftime("%Y-%m")
    team = people(cfg, events_path(cfg, data))
    names = {r["who"]: r["name"] for r in rows}
    names.update(team)
    on, att, mine = [], [], {}
    seen_today = set()
    for r in rows:
        if r["date"] != today and r["state"] not in ("work", "pause") and r.get("end_day") != today:
            continue
        seen_today.add(r["who"])
        if r.get("twin_of"):                     # the same person once more — shown only under «check»
            seen_today.add(r["twin_of"])
            continue
        st = "warn" if r["held"] else {"work": "ok", "pause": "wait", "done": "idle"}.get(r["state"], "warn")
        when = L["since"].format(t=r["since"]) if r["state"] == "work" else L["paused_s"].format(t=r["since"]) if r["state"] == "pause" \
            else L["done_s"].format(a=r["start"], b=r["end"])
        if r["held"]:
            import shift_check as SC
            when = (L["since"].format(t=r["start"]) if not r["end"] else when) + " · " + SC.tx(lang)["wait_m"]
        site = (f'{r["site"]} ✓' if r["inside"] else f'{r["site"]} · {r["dist"]} {"м" if lang == "ru" else "m"}') if r["site"] else ""
        x = dict(st=st, name=names.get(r["who"], r["name"]), when=when, site=site, far=bool(r["site"] and r["inside"] is False),
                 h="—" if r["held"] else hm(r["worked"]), m=r["worked"], state="held" if r["held"] else r["state"], who=r["who"], start=r.get("start") or "", end=r.get("end") or "")
        o = mine.get(r["who"])
        if o is None:
            mine[r["who"]] = x
            on.append(x)
            continue
        # 1.1.26: one line per person — a second shift the same day adds its hours to the same line; the line shows
        # the shift that is still open (or the last one), a day of closed shifts reads «first start – last end»
        o["m"] += x["m"]
        o["h"] = hm(o["m"])
        rank = {"work": 0, "pause": 1}
        if rank.get(x["state"], 2) < rank.get(o["state"], 2) or (x["state"] == o["state"] == "done" and x["end"] >= o["end"]):
            first = min(o["start"], x["start"]) if o["start"] and x["start"] else o["start"] or x["start"]
            o.update({k: x[k] for k in ("st", "when", "site", "far", "state", "end")})
            if o["state"] == "done":
                o["when"] = L["done_s"].format(a=first, b=o["end"])
            o["start"] = first
        elif o["state"] == "done" and x["state"] == "done":
            o["start"] = min(o["start"], x["start"]) if o["start"] and x["start"] else o["start"] or x["start"]
            o["when"] = L["done_s"].format(a=o["start"], b=o["end"])
    for x in on:
        for k in ("who", "start", "end"):
            x.pop(k, None)
    for who, name in team.items():
        if who not in seen_today:
            on.append(dict(st="idle", name=name, when=L["absent"], site="", far=False, h="—", m=0, state="absent"))
    on.sort(key=lambda x: ({"work": 0, "pause": 1, "done": 2, "absent": 3}.get(x["state"], 4), x["name"]))
    mon = {}
    for r in rows:
        if not r["date"].startswith(month):
            continue
        if r.get("twin_of"):
            continue
        m = mon.setdefault(r["who"], dict(name=names.get(r["who"], r["name"]), days=0, m=0, over=0, night=0, wk=0))
        m["days"] += _day_counts(r)
        m["m"] += r["worked"]
        m["over"] += r["over"]
        m["night"] += r["night"]
        m["wk"] += r["worked"] if r["weekend"] else 0
    flags = []
    pages = _page_ids(cfg)                       # 0.99.57: people of the page (channels) are in the team too
    tkeys = {person_key(n) for n in team.values()}
    week_ago = (now.date() - datetime.timedelta(days=7)).isoformat()
    for r in rows:
        if r["date"] < week_ago:
            continue
        gone = bool(team) and r["who"] not in team and alias.get(r["who"], r["who"]) not in team and r["who"] not in pages \
            and r.get("twin_of") not in team and person_key(r["name"]) not in tkeys
        for f in r["flags"]:
            if f[0] == "stop":                   # counted by the contract: nothing to do here, only the monthly table names it
                continue
            lvl = "warn" if f[0] in ("noend", "far", "long", "twin") or (f[0] == "away" and r["held"] == "away") else "idle"
            if f[0] == "twin" and any(x[0] == "fix" for x in r["flags"]):
                lvl = "idle"                     # 0.99.28: the manager has already looked at this twin shift
            if gone:
                lvl = "idle"                     # 0.99.57: a person who left the team — shown, but nothing to do about it here
            flags.append(dict(lvl=lvl, name=names.get(r["who"], r["name"]), text=flag_text(f, r, L) + (" · " + L["gone_t"] if gone else ""), d=r["date"]))
            if lvl == "warn":
                att.append(dict(lvl="warn", text=f'{L["title"]}: {names.get(r["who"], r["name"])} — {flag_text(f, r, L)}', act=""))
    flags.sort(key=lambda x: x["d"], reverse=True)
    flags.sort(key=lambda x: x["lvl"] != "warn")
    team_n = len({person_key(names.get(alias.get(x, x), names.get(x, x))) or alias.get(x, x) for x in set(team) | seen_today})
    return dict(n=len(rows), now=sum(1 for x in on if x["state"] in ("work", "pause")), team=team_n,
                today=hm(sum(x["m"] for x in on)), month=hdec(sum(m["m"] for m in mon.values())),
                on=on, mon=sorted(mon.values(), key=lambda x: -x["m"]), flags=flags[:10], attention=att[:5])


def person_totals(evs, who, now, w):
    rows = [r for r in days(evs, now, w) if r["who"] == str(who)]
    d0 = now.date()
    wk0 = d0 - datetime.timedelta(days=d0.weekday())
    t = sum(r["worked"] for r in rows if r["date"] == d0.isoformat())
    wk = sum(r["worked"] for r in rows if r["date"] >= wk0.isoformat())
    mo = sum(r["worked"] for r in rows if r["date"].startswith(now.strftime("%Y-%m")))
    return t, wk, mo


def state_of(evs, who, now, w=None):
    """'none' | 'work' | 'pause' | 'done' — the person's latest shift (an open night shift counts), plus its start time."""
    r = [x for x in days(evs, now, w) if x["who"] == str(who)]
    if not r:
        return "none", ""
    last = r[-1]
    if last["state"] in ("work", "pause"):
        return last["state"], last["start"]
    if last["stop"]:                             # stopped at midnight: a new day begins with a new «Start»
        return "none", ""
    if last["date"] == now.date().isoformat() or last.get("end_day") == now.date().isoformat():
        return last["state"], last["start"]
    return "none", ""


# ---------------------------------------------------------------- the bot side
def keyboard(lang, geo, state="none"):
    """Reply keyboard under the chat: Start (with location when geo) · Pause/Back · End."""
    L = texts(lang)
    first = {"text": L["start"], "request_location": True} if geo else {"text": L["start"]}
    mid = {"text": L["back"] if state == "pause" else L["pause"]}
    return {"keyboard": [[first], [mid, {"text": L["end"]}]], "resize_keyboard": True, "is_persistent": True}


def which_button(text):
    for lang, L in TEXT.items():
        for k in ("start", "pause", "back", "end"):
            if text == L[k]:
                return k
    return {"/in": "start", "/start_work": "start", "/pause": "pause", "/back": "back", "/out": "end", "/end": "end"}.get(text.split("@")[0], "")


# 0.64.2: a person writes the mark in plain words («закончил», «beidzu», «done») instead of tapping the button.
# Only a SHORT message whose FIRST word is one of these counts, and the bot always asks «End the day at 15:44? Yes / No» —
# «закончил плитку» must never end a day by itself. The time is the time of the message, not of the answer.
WORDS = {
    "start": ("начал", "начала", "начали", "начинаю", "пришел", "пришла", "приступил", "приступила",
              "sāku", "saku", "esmu", "start", "started", "starting"),
    "pause": ("пауза", "перерыв", "обед", "pauze", "pārtraukums", "partraukums", "pusdienas", "pause", "break", "lunch"),
    "back": ("продолжил", "продолжила", "продолжаю", "вернулся", "вернулась", "turpinu", "atpakaļ", "atpakal", "back", "resume", "resumed"),
    "end": ("закончил", "закончила", "закончили", "заканчиваю", "кончил", "кончила", "конец", "ушел", "ушла", "всё", "все",
            "beidzu", "pabeidzu", "beigas", "done", "finished", "end", "stop", "off"),
}
WORDS_MAX = 40       # characters; a longer message is a message, not a mark


def which_words(text):
    """Plain words → 'start' | 'pause' | 'back' | 'end' | ''. Case, «ё», emoji and punctuation do not matter."""
    t = (text or "").strip().lower().replace("ё", "е")
    if not t or len(t) > WORDS_MAX or t.startswith("/"):
        return ""
    words = re.findall(r"[^\W\d_]+", t)
    if not words or len(words) > 4:
        return ""
    for act, ws in WORDS.items():
        if words[0] in ws:
            if act == "end" and words[0] in ("всё", "все") and len(words) > 1:
                return ""                           # «всё понял», «все на месте» — not an end
            if act == "start" and words[0] == "esmu" and "darbā" not in words and "darba" not in words:
                return ""                           # LV «esmu darbā» only
            return act
    return ""


def ask_buttons(lang, act):
    """The question under «End the day at 15:44?»: ✅ yes (callback wt:ok:<act>) · ✖ no (wt:no)."""
    L = texts(lang)
    return [[{"text": L["yes"], "callback_data": f"wt:ok:{act}"}, {"text": L["no"], "callback_data": "wt:no"}]]


LATE_MIN = 3          # a mark that reached the computer this many minutes after the tap is kept with the tap's time + a flag
LATE_MAX_H = 26       # older than this (Telegram keeps undelivered messages about a day) → the time of arrival, flagged


def tap_time(evs, who, at, now):
    """When was the button tapped? → (time to record, minutes late or 0).
    at = the time of the tap as the channel reports it (Telegram message date, the phone's clock on the page).
    The computer was off or asleep, or the phone had no connection → the mark arrives later; the day must show the
    tap, not the arrival. Never the future, never before the person's previous mark, never older than LATE_MAX_H."""
    if not isinstance(at, datetime.datetime):
        return now, 0
    late = (now - at).total_seconds() / 60
    if late < LATE_MIN and (late < 0 or at.date() == now.date()):       # a tap at 23:59 stays in its own day
        return now, 0
    if late > LATE_MAX_H * 60:
        return now, int(late)
    last = max((e["ts"] for e in evs if e["who"] == str(who) and e["ev"] not in ("fix", "yes", "no", "stop")), default="")
    if last and at.strftime(FMT) <= last:
        return now, int(late)
    return at.replace(second=0, microsecond=0), int(late)


def mark(cfg, path, who, name, action, now=None, location=None, lang="en", by="bot", at=None):
    """One button press → (reply text, new state). location = Telegram location dict or None.
    at = when the button was tapped, if the channel knows it (see tap_time); the log keeps both times."""
    real = now or datetime.datetime.now()
    w = wcfg(cfg)
    L = texts(lang)
    _LANG[0] = lang
    evs = read(path)
    now, late = tap_time(evs, who, at, real)
    st, t0 = state_of(evs, who, now, w)
    twin = None
    if st not in ("work", "pause"):              # the same person already on shift under another id
        twin = open_twin(evs, who, name, now, links(cfg), w)   # (bot ↔ page ↔ app) → this press goes to that shift
        if twin:
            who, st, t0 = twin["who"], twin["state"], twin["start"]
    ts = now.strftime(FMT)
    if action != "start" and st not in ("work", "pause"):
        r = last_row(evs, who, now, w)
        if r and r["stop"]:                      # the counter stopped by itself: this press writes nothing
            return L["stopped"].format(d=f'{r["date"][8:10]}.{r["date"][5:7]}', s=r["start"], e=stop_time(w, r), h=hm(r["worked"])), "none"
    if late:
        _add, got = add, real.strftime(FMT)

        def add_late(*a, **k):                   # every line of this press: late minutes + when it arrived
            return _add(*a, late=late, got=got, **k)
        text, st2 = _mark(cfg, path, who, name, action, now, location, L, w, st, t0, ts, by, add_late)
        if action in ("pause", "end") and st2 not in ("work", "pause") and last_noend(evs, who, now, w):
            r = last_noend(evs, who, now, w)            # 1.1.9: as below — a press after a shift with no end
            see_noend(path, who, r)
            return L["noend_seen"].format(d=f'{r["date"][8:10]}.{r["date"][5:7]}', s=r["start"]), st2
        tapped = at.strftime("%H:%M") if isinstance(at, datetime.datetime) else ts[11:]
        return (text + L["late_note"].format(t=tapped, m=late) if text and st2 != st else text), st2
    text, st2 = _mark(cfg, path, who, name, action, now, location, L, w, st, t0, ts, by, add)
    if action in ("pause", "end") and st2 not in ("work", "pause"):
        r = last_noend(evs, who, now, w)               # 1.1.9: a press on an old shift with no end — seen, it leaves the phone
        if r:
            see_noend(path, who, r)
            text = L["noend_seen"].format(d=f'{r["date"][8:10]}.{r["date"][5:7]}', s=r["start"])
    if twin:
        text = L["twin_on"].format(t=twin["start"], via=twin["via"]) + ("\n" + text if action != "start" else "")
    return text, st2


def last_row(evs, who, now, w=None):
    """The person's latest shift, or None."""
    return next((x for x in reversed(days(evs, now, w)) if x["who"] == str(who)), None)


def last_noend(evs, who, now, w=None):
    """1.1.9: the person's latest shift, if it is a shift with no end mark (else None)."""
    r = last_row(evs, who, now, w)
    return r if r and r["state"] == "noend" else None


def stop_time(w, r):
    """«00:00» — the clock time this shift was stopped at (12:00 for a night schedule)."""
    return limit_of(w, w["_plan"].get(r["who"]), _t(f'{r["date"]} {r["start"]}')).strftime("%H:%M")


def _seen_path(path):
    return path + ".seen.json"


def noend_seen(path, who, r):
    """1.1.9: the person has already pressed a button after this shift with no end → its warning no longer stands on
    their phone. The day itself is not changed: it stays «no end mark» for the lead / manager in «Week» to correct."""
    return f'{r["date"]} {r["start"]}' in (_read_json(_seen_path(path)).get(str(who)) or [])


def see_noend(path, who, r):
    with _SEEN_LOCK:
        d = _read_json(_seen_path(path))
        k = f'{r["date"]} {r["start"]}'
        lst = [x for x in d.get(str(who)) or [] if isinstance(x, str)]
        if k not in lst:
            d[str(who)] = (lst + [k])[-20:]
            _write_json(_seen_path(path), d)


_SEEN_LOCK = threading.Lock()


def open_twin(evs, who, name, now, alias=None, w=None):
    """The open shift (work / pause) of the same person (linked id or same name) under another id, or None."""
    me = {"who": str(who), "name": name}
    for r in reversed(days(evs, now, w, alias=alias)):
        if r["who"] != str(who) and r["state"] in ("work", "pause") and not r.get("twin_of") and same_person(me, r, alias):
            return r
    return None


def _mark(cfg, path, who, name, action, now, location, L, w, st, t0, ts, by, add):
    if action == "start":
        if st in ("work", "pause"):
            return L["already"].format(t=t0), st
        lat = lon = None
        site, dist, inside = "", None, None
        extra = {}
        if location:
            lat, lon = location.get("latitude"), location.get("longitude")
            site, dist, inside = nearest_site(w, lat, lon)
            if location.get("horizontal_accuracy"):
                extra["acc"] = int(location["horizontal_accuracy"])
        rec = add(path, who, name, "start", ts, lat, lon, site, dist, by=by, inside=inside, **extra)
        if rec.get("site"):
            where = L["on_site"].format(site=site) if inside else L["off_site"].format(d=dist, site=site)
        else:
            where = "" if location or not w.get("geo") else L["no_geo"]
        return L["started"].format(t=ts[11:], site=where), "work"
    if st not in ("work", "pause"):
        return L["not_started"], st
    if action == "pause":
        if st == "pause":
            action = "back"
        else:
            add(path, who, name, "pause", ts, by=by)
            return L["paused"].format(t=ts[11:]), "pause"
    if action == "back":
        if st != "pause":
            return L["already"].format(t=t0), st
        add(path, who, name, "back", ts, by=by)
        return L["backed"].format(t=ts[11:]), "work"
    if action == "end":
        if st == "pause":
            add(path, who, name, "back", ts, by=by)
        add(path, who, name, "end", ts, by=by)
        rows = [r for r in days(read(path), now, w) if r["who"] == str(who)]
        if rows and rows[-1]["date"] != ts[:10]:     # a night shift belongs to the day it started: its own hours, not «0 min today»
            r = rows[-1]
            return L["ended_night"].format(t=ts[11:], d=f'{r["date"][8:10]}.{r["date"][5:7]}', h=hm(r["worked"])), "done"
        t, _, _ = person_totals(read(path), who, now, w)
        return L["ended"].format(t=ts[11:], h=hm(t)), "done"
    return "", st


def due_reminders(cfg, path, now=None):
    """[(chat id, text)] for open days after remind_at — once per person and day (state file next to the log)."""
    now = now or datetime.datetime.now()
    w = wcfg(cfg)
    if now.strftime("%H:%M") < str(w["remind_at"]):
        return []
    lang = (cfg.get("company") or {}).get("language", "en")
    L = texts(lang)
    _LANG[0] = lang
    sp = path + ".remind.json"
    try:
        done = json.load(open(sp, encoding="utf-8"))
    except (OSError, ValueError):
        done = {}
    out = []
    auto = day_ends(cfg, path) if auto_cfg(cfg)["enabled"] else {}
    for r in days(read(path), now, w):
        if r["state"] not in ("work", "pause"):
            continue
        if r["who"] in auto and (not stops(w, r["date"]) or plan_at(w, w["_plan"].get(r["who"]), _t(f'{r["date"]} {r["start"]}'))[1]):
            # 0.99.55: asked at the contract end instead (auto_end_due)
            continue
        k = f'{r["who"]}:{r["date"]}'
        if k in done:
            continue
        out.append((r["who"], L["remind"].format(t=r["start"], h=hm(r["worked"]))))
        done[k] = now.strftime(FMT)
    if out:
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(done, f)
    return out


# ---------------------------------------------------------------- 0.99.55: the day ends by the contract when the end mark is missing
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def auto_cfg(cfg):
    """worktime.auto_end: {enabled, ask_after_min, close_after_min, close_at, max_days} — off unless switched on.
    close_after_min (optional): close that many minutes after the contract end instead of waiting for close_at."""
    a = dict((cfg.get("worktime") or {}).get("auto_end") or {})
    try:
        ask = max(0, int(a.get("ask_after_min", 60)))
    except (TypeError, ValueError):
        ask = 60
    try:
        md = max(1, int(a.get("max_days", 3)))
    except (TypeError, ValueError):
        md = 3
    try:
        ca = a.get("close_after_min")
        ca = None if ca in (None, "") else max(ask, int(ca))
    except (TypeError, ValueError):
        ca = None
    at = str(a.get("close_at") or "23:59")
    m = midnight_cfg(cfg.get("worktime"))        # with worktime.midnight the same question is asked, but nothing is closed by an end mark
    if m and a.get("enabled") is not True:
        ask = m["ask"]
    return {"enabled": a.get("enabled") is True or bool(m), "close": a.get("enabled") is True, "ask_after_min": ask, "close_after_min": ca,
            "close_at": at if HHMM.match(at) else "23:59", "max_days": md}


def day_ends(cfg, log=None):
    """{who: "HH:MM"} — the end of the working day by each person's contract. Sources, the later wins:
    the company (company()), «👥 Team» (`day_end` of the person, desk), worktime.day_ends {who: HH:MM},
    worktime.day_file (JSON {who: HH:MM} kept by another program). Without a time the person is not closed automatically."""
    w = cfg.get("worktime") or {}
    out = {}
    base = company(cfg)["day_end"]
    if base:
        out.update({str(k): base for k in people(cfg, log)})
        if midnight_cfg(w):                                  # and everybody who marks the time on the page only
            import channels as C
            import team as T
            raw = T.load(cfg)
            out.update({str(u.get("worktime_who") or pid): base for pid, u in C.people(cfg).items() if u.get("time")
                        and (raw.get(pid) or {}).get("day_hours") != "free"})
    try:
        import team as T
        for u in T.load(cfg).values():
            if not u.get("time"):        # no work time = no contract end (and no auto-end)
                continue
            cid = str(u.get("worktime_who") or "") or T.chat_of(cfg, u)
            if cid and HHMM.match(str(u.get("day_end") or "")):
                out[cid] = str(u["day_end"])
    except Exception as e:  # noqa: BLE001 — a broken team file never stops the reminders
        print(f"worktime day_ends: {str(e)[:100]}")
    extra = dict(w.get("day_ends") or {})
    f = w.get("day_file")
    if f:
        f = os.path.expanduser(str(f))
        if not os.path.isabs(f) and log:
            f = os.path.join(os.path.dirname(os.path.abspath(log)), f)
        extra.update(_read_json(f))
    for k, v in extra.items():
        if HHMM.match(str(v or "")):
            out[str(k)] = str(v)
        elif v in ("", None, False):
            out.pop(str(k), None)
    return out


def _auto_state(path):
    try:
        return json.load(open(path + ".auto.json", encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def auto_keep(path, who, now=None, by="bot", w=None):
    """«▶ Still working» on the contract-end question: no automatic end for this open shift."""
    now = now or datetime.datetime.now()
    rows = [r for r in days(read(path), now, w) if r["who"] == str(who) and not r["end"] and not r.get("twin_of")]
    if not rows:
        return False
    st = _auto_state(path)
    st[f'{who}:{rows[-1]["date"]} {rows[-1]["start"]}'] = "keep"
    _write_json(path + ".auto.json", st)
    if rows[-1]["state"] in ("work", "pause"):   # the moment of the press is kept: until then the person was surely at work
        add(path, who, rows[-1]["name"], "still", now.strftime(FMT), by=by)
    return True


def keep_stop(path, w, r, now):
    """One stopped shift: the contract time it was counted by is written down."""
    a, b, why = plan_at(w, w["_plan"].get(r["who"]), _t(f'{r["date"]} {r["start"]}'))
    add(path, r["who"], r["name"], "stop", now.strftime(FMT), by="auto", date=r["date"], start=r["start"],
        a=a.strftime(FMT) if a else "", b=b.strftime(FMT) if b else "", why=why)


def keep_stops(path, w, now, alias=None):
    """Write down the contract time each stopped shift was counted by, once: a later change of the contract does not change it.
    Without a time in the contract nothing is written for eight days after that week began — the time can still be set."""
    for r in days(read(path), now, w, alias=alias):
        if not r["stop"] or r["kept"] or r.get("twin_of"):
            continue
        d = datetime.date.fromisoformat(r["date"])
        if r["stop"] == "none" and (now.date() - d).days + d.weekday() < 8:
            continue
        keep_stop(path, w, r, now)


def auto_end_due(cfg, path, now=None):
    """[(who, text, kind)] — kind «ask»: the contract end passed ask_after_min ago and the shift is still open (once);
    kind «closed»: past close_at (or a later day) the open shift gets an end mark AT the contract end, by «auto».
    A shift the person kept open («▶ Still working»), a shift that started after the contract end, a person without a
    contract time — never closed. Hours are those up to the contract end; the day carries the «auto» flag."""
    a = auto_cfg(cfg)
    if not a["enabled"]:
        return []
    now = now or datetime.datetime.now()
    w = wcfg(cfg)
    ends = day_ends(cfg, path)
    if midnight_cfg(w):
        keep_stops(path, w, now, links(cfg))
    if w.get("week") is True:
        try:
            import week
            week.freeze_daily(cfg, now)
        except Exception as e:  # noqa: BLE001 — not written today: the next pass tries again, the reminders go on
            print(f"worktime closed weeks: {str(e)[:100]}")
    if not ends:
        return []
    lang = (cfg.get("company") or {}).get("language", "en")
    L = texts(lang)
    _LANG[0] = lang
    st = _auto_state(path)
    first = (now.date() - datetime.timedelta(days=a["max_days"])).isoformat()
    team = people(cfg, path)
    out, changed = [], False
    for r in days(read(path), now, w):
        e = ends.get(r["who"])
        if not e or r["end"] or r["date"] < first or r.get("twin_of") or r["state"] not in ("work", "pause", "noend"):
            continue
        k = f'{r["who"]}:{r["date"]} {r["start"]}'
        if st.get(k) in ("keep", "closed"):
            continue
        end_at = _t(f'{r["date"]} {e}')
        cuts = stops(w, r["date"])
        if cuts:                              # the counter stops at midnight by itself; here — only the one question of that day
            end_at = plan_at(w, w["_plan"].get(r["who"]), _t(f'{r["date"]} {r["start"]}'))[1]
            if not end_at or r["state"] == "noend":
                continue
        elif not a["close"]:
            continue
        if end_at <= _t(f'{r["date"]} {r["start"]}'):
            continue                      # started after the contract end (a night or extra shift): the person ends it
        close = _t(f'{r["date"]} {a["close_at"]}')
        if a["close_after_min"] is not None:  # 0.99.55: close soon after the contract end, not only late at night
            close = min(close, end_at + datetime.timedelta(minutes=a["close_after_min"]))
        if not cuts and (now >= close or now.date().isoformat() > r["date"]):
            add(path, r["who"], team.get(r["who"], r["name"]), "end", end_at.strftime(FMT), by="auto")
            st[k] = "closed"
            changed = True
            rows = [x for x in days(read(path), now, w) if x["who"] == r["who"] and x["date"] == r["date"] and x["start"] == r["start"]]
            h = hm(rows[0]["worked"]) if rows else "—"
            d = datetime.date.fromisoformat(r["date"]).strftime("%d.%m")
            out.append((r["who"], L["auto_closed"].format(d=d, e=e, h=h), "closed"))
        elif now >= end_at + datetime.timedelta(minutes=a["ask_after_min"]) and st.get(k) != "asked":
            st[k] = "asked"
            changed = True
            out.append((r["who"], L["auto_ask"].format(e=end_at.strftime("%H:%M"), t=r["start"], h=hm(r["worked"])), "ask"))
    if changed:
        _write_json(path + ".auto.json", {k: v for k, v in st.items() if k.split(":", 1)[-1][:10] >= first})
    return out


def auto_buttons(lang, kind):
    L = texts(lang)
    if kind == "ask":
        return remind_buttons(lang)
    return [[{"text": L["ok_btn"], "callback_data": "wt:auto:ok"}]]


def is_ask(text):
    """Is this line the «Still at work?» question (the reminder or the one at the contract end), in any language."""
    s = str(text or "")
    return any(s.startswith(L[k].split("{", 1)[0].split("?", 1)[0] + "?") for L in TEXT.values() for k in ("remind", "auto_ask"))


def asked(path, who, now=None, w=None):
    """The person's shift that was asked «Still at work?» and is still an open question: work goes on right now, and nobody
    pressed «▶ Still working» for it. An ended or forgotten shift and an answered question → None."""
    now = now or datetime.datetime.now()
    r = next((x for x in reversed(days(read(path), now, w)) if x["who"] == str(who) and not x.get("twin_of")), None)
    if not r or r["state"] != "work":
        return None
    a = _auto_state(path).get(f'{who}:{r["date"]} {r["start"]}')
    return r if a == "asked" or (a != "keep" and f'{who}:{r["date"]}' in _read_json(path + ".remind.json")) else None


def remind_page(cfg, who, text, outbox=None):
    """0.47: the «Still at work?» reminder for a person who marks time on their own page (channels, channel «web»):
    one message on the page + a push with the same line. → True when the person was found there (then no Telegram).
    cfg = the whole config.yaml (channels: is read from it)."""
    try:
        import secrets
        import channels as C
        if not C.enabled(cfg):
            return False
        u = next((x for x in C.people(cfg).values() if x["time"] and x["worktime_who"] == str(who) and x["channel"] == "web"), None)
        if not u:
            return False
        C._append(C.paths(cfg)["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime(FMT),
                                         "person": u["id"], "text": text[:500], "buttons": []})
        err = C.push(cfg, u, "", outbox, text=text[:200])
        if err:
            print(f"worktime remind page: {err}")
        return True
    except Exception as e:  # noqa: BLE001 — a reminder never stops the caller
        print(f"worktime remind page: {str(e)[:100]}")
        return False


def untracked(cfg, log):
    """Chat ids of people whose work time is switched off in «👥 Team» (work time: no) — the bot shows them no
    Start / Pause / End buttons and sends no «Still at work?». Other people written only in config.yaml are not touched;
    the manager (channels.people, `manager: true`) is: without `time: true` the manager has no buttons either (0.99.6).
    cfg = the whole config.yaml. + worktime.off_file: {"off": [chat ids]} kept by another program (optional)."""
    out = set()
    try:
        import team as T
        for u in T.load(cfg).values():
            cid = str(u.get("worktime_who") or "") or T.chat_of(cfg, u)
            if cid and not u.get("time"):
                out.add(str(cid))
    except Exception as e:  # noqa: BLE001 — a broken team file never switches the buttons off for everyone
        print(f"worktime untracked: {str(e)[:100]}")
    try:        # 0.99.6: the manager is a person like any other — `time: true` in channels.people, or no buttons either
        import channels as C
        raw = (cfg.get("channels") or {}).get("people") or {}
        bosses = {str(k): (u or {}) for k, u in raw.items() if (u or {}).get("manager") is True or (u or {}).get("role") == "boss"}
        try:                # 0.99.90: the manager's own switch in «Team» (team.json "time_own") wins over config.yaml
            import team as T2
            tow = T2.time_own_load(cfg)
            bosses = {k: (dict(u, time=tow[k]) if k in tow else u) for k, u in bosses.items()}
        except Exception:  # noqa: BLE001
            pass
        if C.enabled(cfg):
            for pid, u in bosses.items():
                if u.get("time"):
                    continue
                own = {str(x) for x in (u.get("tg_chat"), u.get("worktime_who")) if str(x or "").lstrip("-").isdigit()}
                if not own and len(bosses) == 1:        # one manager, not linked by hand → the bot's manager chats are theirs
                    own = {str(x) for x in (cfg.get("telegram") or {}).get("manager_chat_ids") or []}
                out |= own
    except Exception as e:  # noqa: BLE001
        print(f"worktime untracked (manager): {str(e)[:100]}")
    f = (cfg.get("worktime") or {}).get("off_file")
    if f:
        f = os.path.expanduser(str(f))
        d = _read_json(f if os.path.isabs(f) else os.path.join(os.path.dirname(os.path.abspath(log)), f)).get("off")
        out |= {str(x) for x in d} if isinstance(d, list) else set()
    return out


def remind_buttons(lang):
    L = texts(lang)
    return [[{"text": L["stop_now"], "callback_data": "wt:end"}, {"text": L["still"], "callback_data": "wt:keep"}]]


# ---------------------------------------------------------------- the month for the accountant
def totals(cfg, a, b, data=None, now=None):
    """The hours of the days a…b ("YYYY-MM-DD", both inside) → (shifts, names, {who: {name, days, m, over, night, wk,
    noend, fix, held, stop}}) — minutes, one source for the month table and for the accountant's pack."""
    now = now or datetime.datetime.now()
    w = wcfg(cfg)
    hol = {str(h) for h in (w.get("holidays") or [])}
    lo = (datetime.date.fromisoformat(a) - datetime.timedelta(days=2)).isoformat()             # two days more on each side: a night shift
    hi = (datetime.date.fromisoformat(b[:8] + min(b[8:], "28")) + datetime.timedelta(days=5)).isoformat()      # "…-31" of any month
    evs = [e for e in read(events_path(cfg, data)) if lo <= str(e.get("date") or e["ts"][:10]) <= hi]
    rows = [r for r in away(cfg, days(evs, now, w, hol, links(cfg)), now) if a <= r["date"] <= b]
    names, tot = people(cfg, events_path(cfg, data)), {}
    for r in rows:
        if r.get("twin_of"):                     # the same person twice — only on «Days», with 0 hours and a note
            continue
        t = tot.setdefault(r["who"], dict(name=names.get(r["who"], r["name"]), days=0, m=0, over=0, night=0, wk=0, noend=0, fix=0, held=0, stop=0))
        t["days"] += _day_counts(r)
        t["held"] += bool(r["held"])
        t["stop"] += bool(r["stop"])
        t["m"] += r["worked"]
        t["over"] += r["over"]
        t["night"] += r["night"]
        t["wk"] += r["worked"] if r["weekend"] else 0
        t["noend"] += r["state"] == "noend" and not r["held"]
        t["fix"] += any(f[0] == "fix" for f in r["flags"])
    return rows, names, tot


def month_xlsx(cfg, out, month, data=None, now=None):
    import openpyxl
    import safe_xlsx  # noqa: F401 — every script that writes .xlsx
    from openpyxl.styles import Font, PatternFill
    rows, names, tot = totals(cfg, month + "-01", month + "-31", data, now)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Month"
    head = ["Person", "Days", "Hours", "Overtime h", "Night h", "Weekend/holiday h", "Days without end mark", "Corrected days"]
    wait = any(t["held"] for t in tot.values())
    stop = any(t["stop"] for t in tot.values())             # only where there is such a day: hours by the contract, no end mark
    try:                                                    # «My week»: the lunch by the contract and the accepted extra hours
        import week
        more = week.month_pay(cfg, month + "-01", month + "-31", rows) if (cfg.get("worktime") or {}).get("week") is True else {}
    except Exception as e:  # noqa: BLE001 — the hours of the marks go out as before
        print(f"month table: no lunch and extra hours ({str(e)[:80]})")
        more = {}
    for k, (_, extra) in more.items():                      # accepted hours and not one mark in the month: a row all the same
        if extra and k not in tot:
            tot[k] = dict(name=names.get(k) or week.book_name(cfg, k), days=0, m=0, over=0, night=0, wk=0, noend=0, fix=0, held=0, stop=0)
    pay = any(any(more.get(k, (0, 0))) for k in tot)
    ws.append(head + (["Not confirmed"] if wait else []) + (["Days by the contract, no end mark"] if stop else [])
              + (["Lunch by the contract h", "Extra h", "Hours to pay"] if pay else []))
    for k, t in sorted(tot.items(), key=lambda x: x[1]["name"]):
        lunch, extra = more.get(k, (0, 0))
        ws.append([t["name"], t["days"], hdec(t["m"]), hdec(t["over"]), hdec(t["night"]), hdec(t["wk"]), t["noend"], t["fix"]] + ([t["held"]] if wait else []) + ([t["stop"]] if stop else [])
                  + ([hdec(lunch), hdec(extra), hdec(t["m"] - lunch + extra)] if pay else []))
    ds = wb.create_sheet("Days")
    ds.append(["Date", "Person", "Start", "End", "Pause min", "Hours", "Night h", "Weekend/holiday", "Site", "Distance m", "Notes"])
    for r in rows:
        ds.append([r["date"], names.get(r["who"], r["name"]), r["start"], r["end"], r["pause"], hdec(r["worked"]), hdec(r["night"]),
                   "yes" if r["weekend"] else "", r["site"], r["dist"] if r["dist"] is not None else "",
                   "; ".join(flag_text(f, r, TEXT["en"]) for f in r["flags"] if f[0] != "fix") + ("; corrected" if any(f[0] == "fix" for f in r["flags"]) else "")])
    for sh in (ws, ds):
        for c in sh[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1A365D")
        for col in sh.columns:
            sh.column_dimensions[col[0].column_letter].width = max(10, min(40, max(len(str(c.value or "")) for c in col) + 2))
        sh.freeze_panes = "A2"
    wb.save(out)
    return len(rows)


# ---------------------------------------------------------------- command line
def load_cfg(path):
    if not path or not os.path.exists(path):
        return {}
    import yaml
    with open(path, encoding="utf-8") as f:
        c = yaml.safe_load(f) or {}
    c["_path"] = os.path.abspath(path)
    return c


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON work time")
    ap.add_argument("cmd", choices=["status", "month", "remind", "fix", "mark", "invite", "remove"])
    ap.add_argument("--name", default="", help="invite: the person's name as it should appear")
    ap.add_argument("--hours", type=int, default=INVITE_HOURS, help="invite: how many hours the link works — 1 to 24 (one person only)")
    ap.add_argument("--days", type=int, default=None, help="invite: old option, not used — a link lives 24 hours at most")
    ap.add_argument("--action", choices=["start", "pause", "back", "end"], default="")
    ap.add_argument("--by", default="cli", help="mark: the channel — dashboard, mail, sms, kiosk… (shown to the manager)")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--month", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--who", default="")
    ap.add_argument("--date", default="")
    ap.add_argument("--start", default="")
    ap.add_argument("--end", default="")
    ap.add_argument("--why", default="")
    ap.add_argument("--outbox", default="", help="tests: write reminders to a file instead of Telegram")
    a = ap.parse_args(argv)
    cfg = load_cfg(a.config)
    path = events_path(cfg, a.data)
    if a.cmd == "status":
        D = collect(cfg, a.data)
        for x in D["on"]:
            print(f'{x["name"]:<20} {x["when"]:<18} {x["site"]:<22} {x["h"]}')
        print(f'at work now: {D["now"]} · today {D["today"]} · month {D["month"]} h · to check {len(D["flags"])}')
        return 0
    if a.cmd == "month":
        month = a.month or datetime.date.today().strftime("%Y-%m")
        out = a.out or os.path.join(a.data, f"worktime_{month}.xlsx")
        n = month_xlsx(cfg, out, month, a.data)
        print(f"worktime: {out} · {n} day rows")
        return 0
    if a.cmd == "mark":
        if not (a.who and a.action):
            sys.exit("mark needs --who and --action start|pause|back|end")
        team = people(cfg, path)
        who = next((k for k, v in team.items() if v.lower() == a.who.lower()), a.who)
        loc = {"latitude": a.lat, "longitude": a.lon} if a.lat is not None and a.lon is not None else None
        lang = (cfg.get("company") or {}).get("language", "en")
        print(mark(cfg, path, who, team.get(who, a.who), a.action, location=loc, lang=lang, by=clean(a.by, 20) or "cli")[0])
        return 0
    if a.cmd == "invite":
        if not a.name.strip():
            sys.exit("invite needs --name \"Name Surname\"")
        code, until = new_invite(path, a.name, hours=a.hours)
        if a.days:
            print(f"--days is no longer used: an invite link lives {INVITE_HOURS} hours at most.")
        bot = (cfg.get("telegram") or {}).get("bot_username") or "<your_bot>"
        print(f"Invite for {clean(a.name, 60)} — works once, for one person, until {invite_until_text(until)}:\n  https://t.me/{bot}?start={code}\n"
              "Send it to that person only (not to a group). No restart needed.")
        return 0
    if a.cmd == "remove":
        if not a.who:
            sys.exit("remove needs --who <chat id or name>")
        name = remove(path, a.who)
        print(f"worktime: {name} removed from the team — restart the bot (or send /remove in Telegram)" if name else "worktime: no such person")
        return 0 if name else 1
    if a.cmd == "fix":
        if not (a.who and a.why and (a.start or a.end) and re.match(r"^\d{4}-\d{2}-\d{2}$", a.date or "")):
            sys.exit("fix needs --who, --date YYYY-MM-DD, --start and/or --end HH:MM, and --why (kept in the log)")
        team = people(cfg, path)
        who = next((k for k, v in team.items() if v.lower() == a.who.lower()), a.who)
        add(path, who, team.get(who, a.who), "fix", by="manager", date=a.date, start=a.start, end=a.end, why=a.why)
        print(f"worktime: {team.get(who, a.who)} {a.date} corrected ({a.start or '—'}–{a.end or '—'}): {a.why}")
        return 0
    if a.cmd == "remind":
        lang = (cfg.get("company") or {}).get("language", "en")
        due = due_reminders(cfg, path)
        for chat, text in due:
            if remind_page(cfg, chat, text, a.outbox or None):
                continue
            if a.outbox:
                os.makedirs(a.outbox, exist_ok=True)
                with open(os.path.join(a.outbox, "telegram_worktime.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"chat": chat, "text": text, "buttons": remind_buttons(lang)}, ensure_ascii=False) + "\n")
                continue
            try:
                from bot.telegram_bot import Api, token_from
                Api(token_from(cfg.get("telegram") or {}), timeout=20).call(
                    "sendMessage", chat_id=chat, text=text, reply_markup={"inline_keyboard": remind_buttons(lang)})
            except Exception as e:  # noqa: BLE001
                print(f"worktime remind {chat}: {str(e)[:100]}")
        print(f"worktime: {len(due)} reminder(s)")
        return 0
    return 1


if __name__ == "__main__":
    import utf8_console  # noqa: F401
    sys.exit(main())
