# -*- coding: utf-8 -*-
"""FLOKTRON · place_check.py — «📍 Confirm place»: ONE location point, only when the worker taps.

A manager (or a dispatcher the manager allowed) asks a team member who is ON SHIFT to confirm where they are —
e.g. «started» without a location, or a driver stands in a field with a broken truck. The worker gets a message
with what will be sent, who sees it and how long it is kept, and taps «📍 Send place» or «✖ Not now».

What it does:
    - one point (latitude, longitude, accuracy in metres as the phone reports it), only after the tap;
    - the requester sees «on site ✓ / off site, ~N m» when sites are set, the point and its accuracy;
    - no answer within answer_min, or «Not now» → «not confirmed» — a line in the log, nothing else;
    - a request only while the person is on shift (after «▶ Start», before «⏹ End»);
    - at most one request per person every repeat_min minutes;
    - the log (data/place_checks.jsonl, next to worktime.jsonl) is cleaned after keep_days;
    - the worker sees their own log with /mesto (/place).

Outside the shift (0.99.39) — only when the person allowed it themselves:
    - each person has their own switch «🌙 Place requests outside my shift», OFF by default; only the person turns it
      on or off (/mesto in the bot, or their page /m); every change is a line in the log (who, when) — the company can
      show the choice was the person's own;
    - outside the shift only a manager can ask (not a dispatcher or foreman);
    - in the person's quiet time (quiet hours or «quiet» on their page) the request is not sent at all, urgent or not;
      an 🔴 Urgent message in the team chat still comes through as before;
    - at most off_shift_day requests outside the shift per person in 24 hours;
    - «Not now» and no answer look the same to the manager: «place not received» — no reason needed;
    - the request says «🌙 Outside working time. You may say no — no reason needed.»; it is not tied to work time.

What it does NOT do: no background tracking, no live location (a live location is refused), no location
without a tap, nothing outside the shift unless the person allowed it, no more precision than the phone gives, no
automatic consequences. A phone can be left in a car: this is a check, not proof. It is not an emergency service.

Config (worktime: in config.yaml) — off by default:
    place_check:
      enabled: false
      requesters: []        # chat ids allowed to ask besides the managers, only about their direct reports
      answer_min: 15
      repeat_min: 30
      keep_days: 60
      off_shift_day: 3      # 0.99.39: requests outside the shift per person in 24 h (only to people who allowed them)
      quiet_cmd: []         # 0.99.39: only if quiet settings live outside this config — your own command, see quiet_cmd()

Standard library only. No network.
"""
import datetime
import json
import os
import re
import secrets
import threading

import durable  # a power cut never leaves an empty file
import at_rest  # 1.1.8: each line on disk in the encrypted form

FMT = "%Y-%m-%d %H:%M:%S"
FILE = "place_checks.jsonl"
DEFAULTS = {"enabled": False, "requesters": [], "answer_min": 15, "repeat_min": 30, "keep_days": 60, "off_shift_day": 3,
            "quiet_cmd": []}
WHO_RX = re.compile(r"^-?[\w][\w.\-]{0,39}$")
_LOCK = threading.Lock()

TEXT = {
    "en": dict(
        ask="📍 {by} asks you to confirm your place.\nOne point will be sent now (with its accuracy). {by} and the manager see it; it is kept {k} days.\nNothing is sent without your tap.",
        send="📍 Send place", no="✖ Not now",
        sent_me="✅ Place sent ({t}).", declined_me="OK — not sent.",
        sent_by="📍 {n} confirmed the place at {t}{where} · ±{a} m\n{map}",
        sent_by_noacc="📍 {n} confirmed the place at {t}{where} · accuracy not reported\n{map}",
        rough=" · approximate",
        on_site=" · ✅ on site «{s}»", off_site=" · ⚠ off site, ~{d} from «{s}»",
        declined_by="✖ {n} did not send the place ({t}) — not confirmed.",
        timeout_by="⌛ {n} did not answer within {m} min ({t}) — not confirmed.",
        asked="Request sent to {n}. Answer within {m} min.",
        off="«Confirm place» is off (worktime.place_check.enabled).",
        not_allowed="Only the manager or an allowed dispatcher can ask.",
        too_soon="{n} was asked {m} min ago. Next request in {r} min.",
        already_open="{n} already has an open request ({m} min left).",
        boss="Manager", pick="📍 Geopoint request · on shift", nobody="Nobody is on shift",
        live="⚠️ A live location is not accepted — tap «📍 Send place» (one point).",
        forwarded="⚠️ A forwarded location is not accepted — tap «📍 Send place».",
        mine_head="📍 Place requests about you (last {k} days):", mine_none="No place requests about you.",
        r_sent="sent", r_declined="not now", r_timeout="no answer", r_open="waiting",
        not_on_shift="{n}: off shift, request not allowed",
        off_tag="🌙 Outside working time · the answer is voluntary",
        off_only_boss="Off shift: request by the manager only",
        quiet="{n}: quiet hours, request not sent",
        day_limit="{n} was asked {c} times outside the shift in the last 24 h — that is the limit.",
        not_got="🌙 {n}: place not received ({t}).",
        pick_off="📍 Geopoint request",
        c_yes="🌙 Allow requests outside my shift",
        c_no="🌙 Stop requests outside my shift",
        c_state_on="🌙 Place requests outside your shift: allowed (since {t}).",
        c_state_off="🌙 Place requests outside your shift: not allowed.",
        c_info="If you allow it: outside your shift only the manager can ask for your place. Each time you decide: «📍 Send place» (one point) or «✖ Not now» — no reason needed, the manager sees only «place not received». In your quiet time no request comes. At most {d} a day. Kept {k} days. Switch it off any time. This is not an emergency service — in danger call 112.",
        c_on_done="🌙 Allowed. Outside your shift only the manager can ask for your place. Each time you decide: «📍 Send place» (one point) or «✖ Not now» — no reason needed, the manager sees only «place not received». In your quiet time no request comes. At most {d} a day. Kept {k} days. Switch it off any time.\nThis is not an emergency service — in danger call 112.",
        c_off_done="🌙 Switched off. Outside your shift nobody can ask for your place.",
        r_not_got="not received",
    ),
    "ru": dict(
        ask="📍 {by} просит подтвердить место.\nСейчас уйдёт одна точка (с точностью). Увидят {by} и управляющий; хранится {k} дней.\nБез вашего нажатия ничего не отправляется.",
        send="📍 Отправить место", no="✖ Не сейчас",
        sent_me="✅ Место отправлено ({t}).", declined_me="Хорошо — не отправлено.",
        sent_by="📍 {n} подтвердил(а) место в {t}{where} · ±{a} м\n{map}",
        sent_by_noacc="📍 {n} подтвердил(а) место в {t}{where} · точность не передана\n{map}",
        rough=" · приблизительно",
        on_site=" · ✅ на объекте «{s}»", off_site=" · ⚠ вне объекта, ~{d} от «{s}»",
        declined_by="✖ {n} не отправил(а) место ({t}) — не подтверждено.",
        timeout_by="⌛ {n} не ответил(а) за {m} мин ({t}) — не подтверждено.",
        asked="Запрос отправлен: {n}. Ответ — в течение {m} мин.",
        off="«Подтвердить место» выключено (worktime.place_check.enabled).",
        not_allowed="Запросить может только управляющий или разрешённый диспетчер.",
        too_soon="{n} уже спрашивали {m} мин назад. Следующий запрос — через {r} мин.",
        already_open="У {n} уже есть открытый запрос (осталось {m} мин).",
        boss="Управляющий", pick="📍 Запрос геоточки · на смене", nobody="На смене никого нет",
        live="⚠️ Трансляция геопозиции не принимается — нажмите «📍 Отправить место» (одна точка).",
        forwarded="⚠️ Пересланное место не принимается — нажмите «📍 Отправить место».",
        mine_head="📍 Запросы вашего места (за {k} дней):", mine_none="Запросов вашего места не было.",
        r_sent="отправлено", r_declined="не сейчас", r_timeout="нет ответа", r_open="ждёт ответа",
        not_on_shift="{n}: не на смене, запрос не разрешён",
        off_tag="🌙 Вне рабочего времени · ответ добровольный",
        off_only_boss="Вне смены: запрос только от управляющего",
        quiet="{n}: тихие часы, запрос не отправлен",
        day_limit="{n} уже спрашивали вне смены {c} раз(а) за 24 ч — это предел.",
        not_got="🌙 {n}: место не получено ({t}).",
        pick_off="📍 Запрос геоточки",
        c_yes="🌙 Разрешить запросы вне смены",
        c_no="🌙 Выключить запросы вне смены",
        c_state_on="🌙 Запросы места вне смены: разрешены (с {t}).",
        c_state_off="🌙 Запросы места вне смены: не разрешены.",
        c_info="Если разрешите: вне смены ваше место может спросить только управляющий. Каждый раз решаете вы: «📍 Отправить место» (одна точка) или «✖ Не сейчас» — объяснять не нужно, управляющий увидит только «место не получено». В ваше тихое время запрос не приходит. Не больше {d} в сутки. Хранится {k} дней. Выключить можно в любой момент. Это не экстренная служба — при опасности звоните 112.",
        c_on_done="🌙 Разрешено. Вне смены ваше место может спросить только управляющий. Каждый раз решаете вы: «📍 Отправить место» (одна точка) или «✖ Не сейчас» — объяснять не нужно, управляющий увидит только «место не получено». В ваше тихое время запрос не приходит. Не больше {d} в сутки. Хранится {k} дней. Выключить можно в любой момент.\nЭто не экстренная служба — при опасности звоните 112.",
        c_off_done="🌙 Выключено. Вне смены ваше место никто спросить не может.",
        r_not_got="не получено",
    ),
    "lv": dict(
        ask="📍 {by} lūdz apstiprināt atrašanās vietu.\nTagad tiks nosūtīts viens punkts (ar precizitāti). To redz {by} un vadītājs; glabā {k} dienas.\nBez jūsu pieskāriena nekas netiek nosūtīts.",
        send="📍 Nosūtīt vietu", no="✖ Ne tagad",
        sent_me="✅ Vieta nosūtīta ({t}).", declined_me="Labi — nav nosūtīts.",
        sent_by="📍 {n} apstiprināja vietu {t}{where} · ±{a} m\n{map}",
        sent_by_noacc="📍 {n} apstiprināja vietu {t}{where} · precizitāte nav norādīta\n{map}",
        rough=" · aptuveni",
        on_site=" · ✅ objektā «{s}»", off_site=" · ⚠ ārpus objekta, ~{d} no «{s}»",
        declined_by="✖ {n} nenosūtīja vietu ({t}) — nav apstiprināts.",
        timeout_by="⌛ {n} neatbildēja {m} min laikā ({t}) — nav apstiprināts.",
        asked="Pieprasījums nosūtīts: {n}. Atbilde — {m} min laikā.",
        off="«Apstiprināt vietu» ir izslēgts (worktime.place_check.enabled).",
        not_allowed="Pieprasīt var tikai vadītājs vai atļauts dispečers.",
        too_soon="{n} jau jautāja pirms {m} min. Nākamais pieprasījums — pēc {r} min.",
        already_open="{n} jau ir atvērts pieprasījums (atlikušas {m} min).",
        boss="Vadītājs", pick="📍 Ģeopunkta pieprasījums · maiņā", nobody="Maiņā neviena nav",
        live="⚠️ Tiešraides atrašanās vieta netiek pieņemta — nospiediet «📍 Nosūtīt vietu» (viens punkts).",
        forwarded="⚠️ Pārsūtīta vieta netiek pieņemta — nospiediet «📍 Nosūtīt vietu».",
        mine_head="📍 Jūsu vietas pieprasījumi ({k} dienās):", mine_none="Jūsu vietas pieprasījumu nav bijis.",
        r_sent="nosūtīts", r_declined="ne tagad", r_timeout="nav atbildes", r_open="gaida",
        not_on_shift="{n}: nav maiņā, pieprasījums nav atļauts",
        off_tag="🌙 Ārpus darba laika · atbilde ir brīvprātīga",
        off_only_boss="Ārpus maiņas: pieprasa tikai vadītājs",
        quiet="{n}: klusās stundas, pieprasījums nav nosūtīts",
        day_limit="{n} ārpus maiņas jau jautāja {c} reizes 24 h laikā — tā ir robeža.",
        not_got="🌙 {n}: vieta nav saņemta ({t}).",
        pick_off="📍 Ģeopunkta pieprasījums",
        c_yes="🌙 Atļaut pieprasījumus ārpus maiņas",
        c_no="🌙 Izslēgt pieprasījumus ārpus maiņas",
        c_state_on="🌙 Vietas pieprasījumi ārpus maiņas: atļauti (kopš {t}).",
        c_state_off="🌙 Vietas pieprasījumi ārpus maiņas: nav atļauti.",
        c_info="Ja atļausiet: ārpus maiņas jūsu vietu var pieprasīt tikai vadītājs. Katru reizi izlemjat jūs: «📍 Nosūtīt vietu» (viens punkts) vai «✖ Ne tagad» — paskaidrot nevajag, vadītājs redzēs tikai «vieta nav saņemta». Jūsu klusajā laikā pieprasījums nepienāk. Ne vairāk kā {d} diennaktī. Glabā {k} dienas. Izslēgt var jebkurā brīdī. Tas nav ārkārtas dienests — briesmās zvaniet 112.",
        c_on_done="🌙 Atļauts. Ārpus maiņas jūsu vietu var pieprasīt tikai vadītājs. Katru reizi izlemjat jūs: «📍 Nosūtīt vietu» (viens punkts) vai «✖ Ne tagad» — paskaidrot nevajag, vadītājs redzēs tikai «vieta nav saņemta». Jūsu klusajā laikā pieprasījums nepienāk. Ne vairāk kā {d} diennaktī. Glabā {k} dienas. Izslēgt var jebkurā brīdī.\nTas nav ārkārtas dienests — briesmās zvaniet 112.",
        c_off_done="🌙 Izslēgts. Ārpus maiņas jūsu vietu neviens nevar pieprasīt.",
        r_not_got="nav saņemta",
    ),
}
ROUGH_M = 100     # accuracy worse than this → «approximate»


def texts(lang):
    return TEXT.get(lang) or TEXT["en"]


def cfg(w):
    c = dict(DEFAULTS)
    c.update((w or {}).get("place_check") or {})
    return c


def path_for(worktime_log):
    return os.path.join(os.path.dirname(os.path.abspath(worktime_log)), FILE)


def _now(now=None):
    return now or datetime.datetime.now()


def _ts(now):
    return now.strftime(FMT)


def _clean(s, n=60):
    return re.sub(r"[\x00-\x1f]", " ", str(s or "")).strip()[:n]


def _append(path, rec):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with _LOCK, open(path, "a", encoding="utf-8") as f:
        f.write(at_rest.line_out(json.dumps(rec, ensure_ascii=False)) + "\n")
    return rec


def load(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = at_rest.line_in(line)
                if not line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("ev") == "moved":                   # hand_over: the lines above this one belong to another id
                    for x in out:
                        if str(x.get("who")) == str(r.get("who")):
                            x["who"] = str(r.get("to"))
                    continue
                out.append(r)
    except FileNotFoundError:
        pass
    return out


def requests(path):
    """id → one merged request: who, by, asked, status open|sent|declined|timeout, answered, point."""
    reqs = {}
    for r in load(path):
        rid = r.get("id")
        if not rid:
            continue
        if r.get("ev") == "ask":
            reqs[rid] = {**r, "status": "open"}
        elif rid in reqs and reqs[rid]["status"] == "open" and r.get("ev") in ("sent", "declined", "timeout"):
            reqs[rid].update({k: v for k, v in r.items() if k not in ("ev", "t", "id")})
            reqs[rid]["status"] = r["ev"]
            reqs[rid]["answered"] = r.get("t")
    return reqs


def _age_min(rec, now):
    try:
        return (now - datetime.datetime.strptime(rec["t"], FMT)).total_seconds() / 60
    except (KeyError, ValueError):
        return 10 ** 6


def open_for(path, who, now=None, answer_min=15):
    """The open request for this person (not answered, not older than answer_min) — or None."""
    now = _now(now)
    best = None
    for r in requests(path).values():
        if r.get("who") == str(who) and r["status"] == "open" and _age_min(r, now) <= answer_min:
            if best is None or r["t"] > best["t"]:
                best = r
    return best


def consent(path, who):
    """(allowed, since) — the person's own choice (0.99.39): may the manager ask for their place outside the shift.
    Off until the person turns it on; the last line about them wins."""
    on, since = False, ""
    for r in load(path):
        if r.get("ev") == "consent" and r.get("who") == str(who):
            on, since = bool(r.get("on")), str(r.get("t") or "")
    return on, since


def set_consent(path, who, on, via="", now=None):
    """Only the person themselves calls this (the bot with their own chat, the page with their own key)."""
    return _append(path, {"t": _ts(_now(now)), "ev": "consent", "who": str(who), "on": bool(on), "via": _clean(via, 12)})


def consented(path):
    """Everyone who has allowed requests outside the shift now."""
    st = {}
    for r in load(path):
        if r.get("ev") == "consent" and r.get("who"):
            st[str(r["who"])] = bool(r.get("on"))
    return {w for w, on in st.items() if on}


def hand_over(path, old, new):
    """The requests, the points and the choice stay with the person, not with the chat (scripts/worktime.py hand_over): who gets
    the phone next neither sees the places of the one before nor has their «allowed»."""
    if any(str(r.get("who")) == str(old) for r in load(path)):
        _append(path, {"t": _ts(_now()), "ev": "moved", "who": str(old), "to": str(new)})


def off_count(path, who, now=None):
    """Requests outside the shift to this person in the last 24 hours."""
    now = _now(now)
    return sum(1 for r in requests(path).values() if r.get("who") == str(who) and r.get("off") and _age_min(r, now) < 24 * 60)


def quiet_cmd(c, who):
    """worktime.place_check.quiet_cmd — for an installation where people's quiet settings live outside this config.
    → the words of the command the OWNER wrote in the settings, with the person's id as the last word; None = no
    command set; [] = the id is not a plain id (the caller treats it as quiet). This module starts nothing itself:
    the bot runs the command (never through a shell) and reads «quiet» from its first line."""
    cmd = c.get("quiet_cmd")
    if isinstance(cmd, str):
        import shlex
        cmd = shlex.split(cmd)
    if not (isinstance(cmd, list) and cmd):
        return None
    return [str(x) for x in cmd] + [str(who)] if WHO_RX.match(str(who)) else []


def can_ask(c, path, who, on_shift, allowed, now=None, manager=False, quiet=False):
    """(True, '') or (False, reason key, {format values}).
    Outside the shift (0.99.39): only if the person allowed it, only a manager, never in their quiet time, off_shift_day a day."""
    now = _now(now)
    if not c.get("enabled"):
        return False, "off", {}
    if not allowed:
        return False, "not_allowed", {}
    if not on_shift:
        if not consent(path, who)[0]:
            return False, "not_on_shift", {}
        if not manager:
            return False, "off_only_boss", {}
        if quiet:
            return False, "quiet", {}
        n = off_count(path, who, now)
        if n >= int(c.get("off_shift_day") or 0):
            return False, "day_limit", {"c": n}
    o = open_for(path, who, now, c["answer_min"])
    if o:
        return False, "already_open", {"m": max(1, int(c["answer_min"] - _age_min(o, now)))}
    last = [r for r in requests(path).values() if r.get("who") == str(who)]
    if last:
        age = min(_age_min(r, now) for r in last)
        if age < c["repeat_min"]:
            return False, "too_soon", {"m": int(age), "r": max(1, int(c["repeat_min"] - age))}
    return True, "", {}


def ask(path, by, by_name, who, name, now=None, off=False):
    now = _now(now)
    rid = "pc-" + secrets.token_hex(4)
    rec = {"id": rid, "t": _ts(now), "ev": "ask", "by": str(by), "by_name": _clean(by_name), "who": str(who), "name": _clean(name)}
    if off:
        rec["off"] = True
    return _append(path, rec)


def ask_text(lang, rec, keep_days):
    """What the person gets; outside the shift it starts with «🌙 … you may say no»."""
    L = texts(lang)
    t = L["ask"].format(by=rec.get("by_name") or L["boss"], k=keep_days)
    return (L["off_tag"] + "\n" + t) if rec.get("off") else t


def answer(path, rid, location, w, now=None):
    """One point for an open request → the merged record (with site / distance when sites are set)."""
    import worktime
    now = _now(now)
    lat, lon = float(location["latitude"]), float(location["longitude"])
    rec = {"id": rid, "t": _ts(now), "ev": "sent", "lat": round(lat, 5), "lon": round(lon, 5)}
    if location.get("horizontal_accuracy"):
        rec["acc"] = int(location["horizontal_accuracy"])
    site, dist, inside = worktime.nearest_site(w or {}, lat, lon)
    if site:
        rec.update(site=_clean(site), dist=int(dist), inside=bool(inside))
    _append(path, rec)
    return requests(path).get(rid)


def decline(path, rid, now=None):
    _append(path, {"id": rid, "t": _ts(_now(now)), "ev": "declined"})
    return requests(path).get(rid)


def expire(path, now=None, answer_min=15):
    """Open requests older than answer_min → «timeout» lines. Returns the expired merged records."""
    now = _now(now)
    out = []
    for r in list(requests(path).values()):
        if r["status"] == "open" and _age_min(r, now) > answer_min:
            _append(path, {"id": r["id"], "t": _ts(now), "ev": "timeout"})
            out.append({**r, "status": "timeout", "answered": _ts(now)})
    return out


def purge(path, now=None, keep_days=60):
    """Drop every request asked more than keep_days ago (all its lines). Returns how many requests were dropped."""
    now = _now(now)
    cut = _ts(now - datetime.timedelta(days=int(keep_days)))
    rows = load(path)
    old = {r["id"] for r in rows if r.get("ev") == "ask" and r.get("t", "") < cut}
    last = {}                                       # 0.99.39: the person's latest choice stays; older changes go after keep_days
    for i, r in enumerate(rows):
        if r.get("ev") == "consent":
            last[str(r.get("who"))] = i
    stale = {i for i, r in enumerate(rows) if r.get("ev") == "consent" and r.get("t", "") < cut and last.get(str(r.get("who"))) != i}
    if not old and not stale:
        return 0
    keep = [r for i, r in enumerate(rows) if i not in stale and (not r.get("id") or r.get("id") not in old)]
    tmp = path + ".tmp"
    with _LOCK:
        with open(tmp, "w", encoding="utf-8") as f:
            for r in keep:
                f.write(at_rest.line_out(json.dumps(r, ensure_ascii=False)) + "\n")
        durable.replace(tmp, path)
    return len(old)


def dist_text(d, lang):
    if d is None:
        return ""
    if d >= 1000:
        km = f"{d / 1000:.1f}"
        return (km.replace(".", ",") if lang in ("ru", "lv") else km) + (" km" if lang != "ru" else " км")
    return f"{d} " + ("м" if lang == "ru" else "m")


def map_link(lat, lon):
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}"


def result_text(rec, lang, answer_min=15):
    """What the requester gets."""
    L = texts(lang)
    t = str(rec.get("answered") or "")[11:16]
    n = rec.get("name") or rec.get("who")
    if rec["status"] == "sent":
        where = ""
        if rec.get("site"):
            where = L["on_site"].format(s=rec["site"]) if rec.get("inside") else \
                L["off_site"].format(d=dist_text(rec.get("dist"), lang), s=rec["site"])
        if rec.get("acc"):
            s = L["sent_by"].format(n=n, t=t, where=where, a=rec["acc"], map=map_link(rec["lat"], rec["lon"]))
            if rec["acc"] > ROUGH_M:
                s = s.replace("\n", L["rough"] + "\n", 1)
            return s
        return L["sent_by_noacc"].format(n=n, t=t, where=where, map=map_link(rec["lat"], rec["lon"]))
    if rec.get("off"):                               # 0.99.39: outside the shift «Not now» and silence look the same
        return L["not_got"].format(n=n, t=t)
    if rec["status"] == "declined":
        return L["declined_by"].format(n=n, t=t)
    return L["timeout_by"].format(n=n, t=t, m=answer_min)


def mine(path, who, lang, keep_days=60, k=10):
    """The worker's own log: who asked, when, what happened."""
    L = texts(lang)
    rs = sorted((r for r in requests(path).values() if r.get("who") == str(who)), key=lambda r: r["t"])[-k:]
    if not rs:
        return L["mine_none"]
    lines = [L["mine_head"].format(k=keep_days)]
    for r in rs:
        lines.append(f'{r["t"][:16]}{" 🌙" if r.get("off") else ""} · {r.get("by_name") or r.get("by")} · {L["r_" + r["status"]]}')
    return "\n".join(lines)


def consent_line(path, who, lang):
    L = texts(lang)
    on, since = consent(path, who)
    return L["c_state_on"].format(t=since[:16]) if on else L["c_state_off"]


def consent_keyboard(path, who, lang):
    """One inline button under /mesto: turn on / turn off — the person's own switch."""
    L = texts(lang)
    on = consent(path, who)[0]
    return {"inline_keyboard": [[{"text": L["c_no"] if on else L["c_yes"], "callback_data": "po:0" if on else "po:1"}]]}


def ask_keyboard(lang):
    """Under the worker's request: one-point location button + «Not now». A reply keyboard (Telegram needs it for location)."""
    L = texts(lang)
    return {"keyboard": [[{"text": L["send"], "request_location": True}], [{"text": L["no"]}]],
            "resize_keyboard": True, "one_time_keyboard": True}


def is_no(text):
    return text in {TEXT[x]["no"] for x in TEXT}
