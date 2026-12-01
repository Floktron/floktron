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

What it does NOT do: no background tracking, no live location (a live location is refused), no location
without a tap, nothing outside the shift, no more precision than the phone gives, no automatic consequences.
A phone can be left in a car: this is a check, not proof.

Config (worktime: in config.yaml) — off by default:
    place_check:
      enabled: false
      requesters: []        # chat ids allowed to ask besides the managers (dispatcher, foreman)
      answer_min: 15
      repeat_min: 30
      keep_days: 60

Standard library only. No network.
"""
import datetime
import json
import os
import re
import secrets
import threading

import durable  # a power cut never leaves an empty file

FMT = "%Y-%m-%d %H:%M:%S"
FILE = "place_checks.jsonl"
DEFAULTS = {"enabled": False, "requesters": [], "answer_min": 15, "repeat_min": 30, "keep_days": 60}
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
        not_on_shift="{n} is not on shift now — no request outside working time. Call instead.",
        too_soon="{n} was asked {m} min ago. Next request in {r} min.",
        already_open="{n} already has an open request ({m} min left).",
        boss="Manager", pick="📍 Whose place to confirm? (only people on shift)", nobody="Nobody is on shift now.",
        live="⚠️ A live location is not accepted — tap «📍 Send place» (one point).",
        forwarded="⚠️ A forwarded location is not accepted — tap «📍 Send place».",
        mine_head="📍 Place requests about you (last {k} days):", mine_none="No place requests about you.",
        r_sent="sent", r_declined="not now", r_timeout="no answer", r_open="waiting",
    ),
    "ru": dict(
        ask="📍 {by} просит подтвердить место.\nСейчас уйдёт одна точка (с точностью). Увидят {by} и управляющий; хранится {k} дней.\nБез твоего нажатия ничего не уходит.",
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
        not_on_shift="{n} сейчас не на смене — вне рабочего времени запрос не отправляется. Лучше позвонить.",
        too_soon="{n} уже спрашивали {m} мин назад. Следующий запрос — через {r} мин.",
        already_open="У {n} уже есть открытый запрос (осталось {m} мин).",
        boss="Управляющий", pick="📍 Чьё место подтвердить? (только кто на смене)", nobody="Сейчас на смене никого нет.",
        live="⚠️ Трансляция геопозиции не принимается — нажми «📍 Отправить место» (одна точка).",
        forwarded="⚠️ Пересланное место не принимается — нажми «📍 Отправить место».",
        mine_head="📍 Запросы места о тебе (за {k} дней):", mine_none="Запросов места о тебе не было.",
        r_sent="отправлено", r_declined="не сейчас", r_timeout="нет ответа", r_open="ждёт ответа",
    ),
    "lv": dict(
        ask="📍 {by} lūdz apstiprināt atrašanās vietu.\nTagad tiks nosūtīts viens punkts (ar precizitāti). To redz {by} un vadītājs; glabā {k} dienas.\nBez tava pieskāriena nekas netiek nosūtīts.",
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
        not_on_shift="{n} tagad nav maiņā — ārpus darba laika pieprasījums netiek sūtīts. Labāk piezvanīt.",
        too_soon="{n} jau jautāja pirms {m} min. Nākamais pieprasījums — pēc {r} min.",
        already_open="{n} jau ir atvērts pieprasījums (atlikušas {m} min).",
        boss="Vadītājs", pick="📍 Kura vietu apstiprināt? (tikai maiņā esošie)", nobody="Maiņā pašlaik neviena nav.",
        live="⚠️ Tiešraides atrašanās vieta netiek pieņemta — spied «📍 Nosūtīt vietu» (viens punkts).",
        forwarded="⚠️ Pārsūtīta vieta netiek pieņemta — spied «📍 Nosūtīt vietu».",
        mine_head="📍 Vietas pieprasījumi par tevi ({k} dienās):", mine_none="Vietas pieprasījumu par tevi nav bijis.",
        r_sent="nosūtīts", r_declined="ne tagad", r_timeout="nav atbildes", r_open="gaida",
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
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def load(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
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


def can_ask(c, path, who, on_shift, allowed, now=None):
    """(True, '') or (False, reason key, {format values})."""
    now = _now(now)
    if not c.get("enabled"):
        return False, "off", {}
    if not allowed:
        return False, "not_allowed", {}
    if not on_shift:
        return False, "not_on_shift", {}
    o = open_for(path, who, now, c["answer_min"])
    if o:
        return False, "already_open", {"m": max(1, int(c["answer_min"] - _age_min(o, now)))}
    last = [r for r in requests(path).values() if r.get("who") == str(who)]
    if last:
        age = min(_age_min(r, now) for r in last)
        if age < c["repeat_min"]:
            return False, "too_soon", {"m": int(age), "r": max(1, int(c["repeat_min"] - age))}
    return True, "", {}


def ask(path, by, by_name, who, name, now=None):
    now = _now(now)
    rid = "pc-" + secrets.token_hex(4)
    return _append(path, {"id": rid, "t": _ts(now), "ev": "ask", "by": str(by), "by_name": _clean(by_name),
                          "who": str(who), "name": _clean(name)})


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
    if not old:
        return 0
    keep = [r for r in rows if r.get("id") not in old]
    tmp = path + ".tmp"
    with _LOCK:
        with open(tmp, "w", encoding="utf-8") as f:
            for r in keep:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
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
        lines.append(f'{r["t"][:16]} · {r.get("by_name") or r.get("by")} · {L["r_" + r["status"]]}')
    return "\n".join(lines)


def ask_keyboard(lang):
    """Under the worker's request: one-point location button + «Not now». A reply keyboard (Telegram needs it for location)."""
    L = texts(lang)
    return {"keyboard": [[{"text": L["send"], "request_location": True}], [{"text": L["no"]}]],
            "resize_keyboard": True, "one_time_keyboard": True}


def is_no(text):
    return text in {TEXT[x]["no"] for x in TEXT}
