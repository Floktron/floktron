# -*- coding: utf-8 -*-
"""FLOKTRON · place_page.py — «📍 Confirm place» on the person's own page /m (0.81.0).

0.79.0 (place_check.py) put the request and the answer into the Telegram bot (/mesto). This adds the page:
    - the manager (or a person listed in worktime.place_check.requesters by their channels id) sees on /m who is on
      shift, a 📍 button next to each, and a «🔴 Urgent» box — an urgent request signals the phone in quiet hours too;
    - the worker answers on their own /m page with one button — no Telegram needed (the browser gives one point
      with its accuracy). A worker with Telegram also gets the request there, with «📍 Send place»; either answers it;
    - the same log (data/place_checks.jsonl) and the same rules as the bot: only on shift, answer_min to answer,
      at most once per repeat_min, kept keep_days, «Not now» and no answer = «not confirmed», nothing else happens.
The signal to the phone carries a fixed line, never a name or a place; the request itself is on the page after sign-in.
«No answer» to a requester with Telegram is written by the bot (pc_due); the page only shows it.
A fault here never hides the page.

POST /m/place/ask {who, urgent}   — the requester
POST /m/place/ans {id, ans: send|no, lat, lon, acc} — the worker
POST /m/place/consent {on}        — 0.99.39: the person's own switch «🌙 place requests outside my shift» (off by default)

0.99.39 — outside the shift: the manager (only the manager) also sees the people who allowed it themselves, marked 🌙;
in their quiet time the request is not sent at all; «Not now» and no answer read «place not received».
"""
import datetime
import json
import re
import secrets
import sys
from html import escape

import channels as C
import place_check as PC
import worktime as W

ID_RX = re.compile(r"^pc-[0-9a-f]{8}$")
TG_SEND = None   # tests put a function here: (cfg, chat, text, markup, silent) → "" | error

TEXT = {
    "en": dict(
               sp_head="📍 People on site", sp_on="on shift {n} of {m}", sp_q="🔍 Name", sp_all="Select all",
               sp_urg="🔴 Urgent", sp_go="📍 Ask the marked for their place", sp_hist="🧾 Place requests on this site",
               sp_note="The person decides whether to send one point. Outside the shift — only those who allowed it, and not in their quiet time. The answer goes into the site report.",
               l_on="🟢 on shift since {t}", l_on0="🟢 on shift", l_pause="⏸ pause · shift since {t}", l_off="🌙 off shift · request allowed",
               l_done="✔ shift over today", l_none="no marks today", l_noff=" · off shift · request not allowed", l_only=" · off shift · request by the manager only",
               l_asked="📍 asked {t}", s_log="📍 place: asked {n}", s_off=" 🌙 outside the shift",
               j_sent=" · ⏳ asked, waiting for the answer", j_fail="not sent", j_sum="Asked: {ok}", j_bad=" · not sent: {n} (the reason is in the line)", j_wait="Sending…",
               d_head="📍 Ask people on sites", d_sub="Who is on site, who marked the start, a place request — and the answers right here.", d_none="No open sites with people.",
               d_noright="Place requests are off.",
               off_note="🌙 — outside the shift: the person allowed it; in their quiet time nothing goes.", head="📍 Confirm place", only="Only people on shift. A request goes — the person decides whether to send one point.",
               urgent="🔴 Urgent", rules="Answer — {a} min, at most once per {r} min per person, kept {k} days.",
               urg="🔴 URGENT", left="{m} min left", mine="📍 Place requests about you", mine_n="One geopoint · kept {k} days",
               map="map ↗", off_site="off site", gone="Request closed",
               geo_no="This browser gives no place. Open the page in Chrome or Safari.", geo_wait="Finding the location…",
               geo_den="The phone did not allow the place. Allow «Location» for this site and tap again.",
               geo_err="The place was not found. Turn on location (GPS) and tap again.", offline="No connection",
               p_l="📍 A request for your place is waiting", p_L="🔴 Urgent: a request for your place is waiting",
               p_r="📍 An answer to your place request",
               desk_ask="📍 Ask for a place · on shift {n}", desk_none="No requests yet."),
    "ru": dict(
               sp_head="📍 Люди объекта", sp_on="на смене {n} из {m}", sp_q="🔍 Имя", sp_all="Выбрать всех",
               sp_urg="🔴 Срочно", sp_go="📍 Спросить место у отмеченных", sp_hist="🧾 Запросы места по объекту",
               sp_note="Человек сам решает, отправить ли одну точку. Вне смены — только тем, кто сам разрешил, и не в их тихое время. Ответ попадает в отчёт объекта.",
               l_on="🟢 на смене с {t}", l_on0="🟢 на смене", l_pause="⏸ пауза · смена с {t}", l_off="🌙 вне смены · запрос разрешён",
               l_done="✔ смена сегодня закончена", l_none="сегодня отметок нет", l_noff=" · вне смены · запрос не разрешён", l_only=" · вне смены · запрос только от управляющего",
               l_asked="📍 спрашивали {t}", s_log="📍 место: спросили {n}", s_off=" 🌙 вне смены",
               j_sent=" · ⏳ спросили, ждём ответа", j_fail="не отправлено", j_sum="Спросили: {ok}", j_bad=" · не отправлено: {n} (причина в строке)", j_wait="Отправляю…",
               d_head="📍 Пинг рабочих по объектам", d_sub="Кто на объекте, кто отметился, запрос места — и ответы здесь же.", d_none="Нет открытых объектов с людьми.",
               d_noright="Запрос места выключен.",
               off_note="🌙 — вне смены: человек сам разрешил; в его тихое время запрос не уходит.", head="📍 Подтвердить место", only="Только кто на смене. Уйдёт просьба — человек сам решает, отправить ли одну точку.",
               urgent="🔴 Срочно", rules="Ответ — {a} мин, не чаще раза в {r} мин на человека, хранится {k} дней.",
               urg="🔴 СРОЧНО", left="Осталось {m} мин", mine="📍 Запросы места о вас", mine_n="Одна геоточка · хранится {k} дней",
               map="карта ↗", off_site="вне объекта", gone="Запрос закрыт",
               geo_no="Этот браузер не даёт место. Откройте страницу в Chrome или Safari.", geo_wait="Определение места…",
               geo_den="Телефон не разрешил место. Разрешите «Местоположение» для этого сайта и нажмите ещё раз.",
               geo_err="Место не определилось. Включите геолокацию (GPS) и нажмите ещё раз.", offline="Нет связи",
               p_l="📍 Запрос места ждёт ответа", p_L="🔴 Срочно: запрос места ждёт ответа",
               p_r="📍 Пришёл ответ на запрос места",
               desk_ask="📍 Запросить место · на смене {n}", desk_none="Запросов пока не было."),
    "lv": dict(
               sp_head="📍 Objekta cilvēki", sp_on="maiņā {n} no {m}", sp_q="🔍 Vārds", sp_all="Atlasīt visus",
               sp_urg="🔴 Steidzami", sp_go="📍 Pajautāt vietu atzīmētajiem", sp_hist="🧾 Vietas pieprasījumi par objektu",
               sp_note="Cilvēks pats izlemj, vai sūtīt vienu punktu. Ārpus maiņas — tikai tiem, kas paši atļāva, un ne viņu klusajā laikā. Atbilde nonāk objekta atskaitē.",
               l_on="🟢 maiņā no {t}", l_on0="🟢 maiņā", l_pause="⏸ pauze · maiņa no {t}", l_off="🌙 ārpus maiņas · pieprasījums atļauts",
               l_done="✔ maiņa šodien beigusies", l_none="šodien atzīmju nav", l_noff=" · ārpus maiņas · pieprasījums nav atļauts", l_only=" · ārpus maiņas · pieprasa tikai vadītājs",
               l_asked="📍 jautāja {t}", s_log="📍 vieta: pajautāja {n}", s_off=" 🌙 ārpus maiņas",
               j_sent=" · ⏳ pajautāja, gaidām atbildi", j_fail="neaizgāja", j_sum="Pajautāts: {ok}", j_bad=" · neaizgāja: {n} (iemesls rindā)", j_wait="Sūtu…",
               d_head="📍 Pajautāt vietu objektos", d_sub="Kas ir objektā, kas atzīmējās, vietas pieprasījums — un atbildes turpat.", d_none="Nav atvērtu objektu ar cilvēkiem.",
               d_noright="Vietas pieprasījums izslēgts.",
               off_note="🌙 — ārpus maiņas: cilvēks pats atļāva; viņa klusajā laikā pieprasījums neaiziet.", head="📍 Apstiprināt vietu", only="Tikai maiņā esošie. Aiziet lūgums — cilvēks pats izlemj, vai sūtīt vienu punktu.",
               urgent="🔴 Steidzami", rules="Atbilde — {a} min, ne biežāk kā reizi {r} min vienam cilvēkam, glabā {k} dienas.",
               urg="🔴 STEIDZAMI", left="Atlikušas {m} min", mine="📍 Vietas pieprasījumi par jums", mine_n="Viens ģeopunkts · glabā {k} dienas",
               map="karte ↗", off_site="ārpus objekta", gone="Pieprasījums slēgts",
               geo_no="Šī pārlūkprogramma nedod vietu. Atveriet lapu Chrome vai Safari.", geo_wait="Vietas noteikšana…",
               geo_den="Tālrunis neatļāva vietu. Atļaujiet «Atrašanās vieta» šai vietnei un pieskarieties vēlreiz.",
               geo_err="Vieta netika noteikta. Ieslēdziet atrašanās vietu (GPS) un pieskarieties vēlreiz.", offline="Nav savienojuma",
               p_l="📍 Vietas pieprasījums gaida atbildi", p_L="🔴 Steidzami: vietas pieprasījums gaida atbildi",
               p_r="📍 Atbilde uz vietas pieprasījumu",
               desk_ask="📍 Pieprasīt vietu · maiņā {n}", desk_none="Pieprasījumu vēl nav bijis."),
}


def when(t, now):
    """0.99.59: «HH:MM» for today, «DD.MM HH:MM» for another day — an old line is not taken for today's."""
    t = str(t or "")
    if len(t) < 16:
        return t[11:16]
    return t[11:16] if t[:10] == now.strftime("%Y-%m-%d") else t[8:10] + "." + t[5:7] + " " + t[11:16]


def lang(cfg):
    x = C.lang_of(cfg)
    return x if x in TEXT else "en"


def pcfg(cfg):
    """The place_check block, or None when work time or the place check is off."""
    w = cfg.get("worktime") or {}
    if not w.get("enabled"):
        return None
    c = PC.cfg(w)
    return c if c.get("enabled") else None


def log_path(cfg, data=None):
    return PC.path_for(W.events_path(cfg, data))


def can_request(cfg, u):
    """The manager, or a person whose channels id (or work-time id) is in worktime.place_check.requesters."""
    c = pcfg(cfg) or {}
    allowed = {str(x) for x in (c.get("requesters") or [])}
    return bool(u.get("manager")) or u["id"] in allowed or str(u.get("worktime_who")) in allowed


def may_see(cfg, u, who):
    """Whose shift, place and requests this person may see and ask for: the manager — everyone; anyone else — only the
    people who report to them directly (week.can_lead). A shared site gives no right. Unknown person → no."""
    if (u or {}).get("manager"):
        return True
    try:
        import week as WK
        ids = [pid for pid, x in C.people(cfg).items() if str(x.get("worktime_who")) == str(who)]
        return bool(ids) and all(WK.can_lead(cfg, u, pid) for pid in ids)
    except Exception as e:  # noqa: BLE001 — not known means not allowed
        print(f"place_page: right — {type(e).__name__}", file=sys.stderr)
        return False


def viewer_of_chat(cfg, chat_id):
    """The page person of a Telegram chat (tg_chat or worktime_who), None — nobody, or two people with one chat: who
    of them is asking is not known, so nobody's rights are used."""
    c = str(chat_id)
    found = [u for u in C.people(cfg).values() if c in (str(u.get("tg_chat") or ""), str(u.get("worktime_who") or ""))]
    return found[0] if len(found) == 1 else None


def by_of(cfg, u):
    """Where the requester gets the answer in Telegram: their own chat; a manager without one — the first
    telegram.manager_chat_ids; else «web:<id>» (the page only — the bot leaves it alone)."""
    for x in (u.get("tg_chat"), u.get("worktime_who")):
        if x and str(x).lstrip("-").isdigit():
            return str(x)
    if u.get("manager"):
        ids = (cfg.get("telegram") or {}).get("manager_chat_ids") or []
        if ids and str(ids[0]).lstrip("-").isdigit():
            return str(ids[0])
    return "web:" + u["id"]


def _cand(cfg, log, everyone=False):
    """Work-time id → {name, pid}: the bot's people + page people with time (everyone=True: every page person, 0.99.39)."""
    cand = {str(k): {"name": str(v), "pid": None} for k, v in W.people(cfg, log).items()}
    for pid, u in C.people(cfg).items():
        if u.get("time") or (everyone and not u.get("manager")):
            cand.setdefault(str(u["worktime_who"]), {"name": u["name"], "pid": None})["pid"] = pid
    return cand


def on_shift(cfg, me=None, now=None, data=None):
    """Who is on shift now: work-time id → {name, pid (channels id or None)}. The bot's people + page people with time."""
    now = now or datetime.datetime.now()
    log = W.events_path(cfg, data)
    cand = _cand(cfg, log)
    evs, w = W.read(log), W.wcfg(cfg)
    out = {}
    for who, x in cand.items():
        if me and who == me:
            continue
        try:
            st = W.state_of(evs, who, now, w)[0]
        except Exception:  # noqa: BLE001
            continue
        if st in ("work", "pause"):
            out[who] = x
    return out


def off_ok(cfg, me=None, now=None, data=None, on=None):
    """0.99.39: people NOT on shift who allowed place requests outside the shift themselves → {id: {name, pid}}."""
    log = W.events_path(cfg, data)
    on = on_shift(cfg, me, now, data) if on is None else on
    ok = PC.consented(PC.path_for(log))
    return {w: x for w, x in _cand(cfg, log, True).items() if w in ok and w not in on and w != me}


def pid_of(cfg, who):
    """The channels id of the person with this work-time id (or None)."""
    try:
        for pid, u in C.people(cfg).items():
            if str(u.get("worktime_who")) == str(who):
                return pid
    except Exception:  # noqa: BLE001
        pass
    return None


def quiet_of(cfg, who):
    """The person's own quiet time (quiet hours / «quiet» on their page); for the bot too. Unknown → not quiet."""
    return _quiet(cfg, pid_of(cfg, who))


# ---------------------------------------------------------------- signals
def _tg(cfg, chat, text, markup=None, silent=False):
    if TG_SEND:
        return TG_SEND(cfg, chat, text, markup, silent)
    if not re.fullmatch(r"-?\d{3,20}", str(chat or "")):
        return "no chat id"
    try:
        from bot.telegram_bot import Api, token_from
        p = {"chat_id": int(chat), "text": text[:900], "disable_web_page_preview": True, "protect_content": True}
        if markup:
            p["reply_markup"] = markup
        if silent:
            p["disable_notification"] = True
        Api(token_from(cfg.get("telegram") or {}), timeout=20).call("sendMessage", **p)
        return ""
    except Exception as e:  # noqa: BLE001
        return f"Telegram: {str(e)[:80]}"


def _push(cfg, pid, kind):
    """A fixed line to the person's devices (team chat device signals) — never a name or a place."""
    if not pid:
        return 0
    try:
        import team_chat as TC
        if pid not in TC.people(cfg):
            return 0
        return TC._wpush(cfg, pid, kind, body=TEXT[lang(cfg)]["p_" + kind], to="/m")
    except Exception as e:  # noqa: BLE001
        print(f"place_page: signal — {str(e)[:80]}", file=sys.stderr)
        return 0


def _quiet(cfg, pid):
    if not pid:
        return False
    try:
        import team_chat as TC
        return pid in TC.people(cfg) and TC.quiet(cfg, pid)
    except Exception:  # noqa: BLE001
        return False


def notify_worker(cfg, rec, pid):
    """Telegram (when the worker has it) with the one-point button + a signal to the page. Urgent comes through quiet hours."""
    c, lg = pcfg(cfg), lang(cfg)
    L = PC.texts(lg)
    urg, q = bool(rec.get("urgent")), _quiet(cfg, pid)
    if rec.get("off") and q:                       # 0.99.39: outside the shift nothing goes in quiet time (can_ask stops it first)
        return []
    res = []
    if str(rec["who"]).lstrip("-").isdigit():
        t = (TEXT[lg]["urg"] + ". " if urg else "") + PC.ask_text(lg, rec, c["keep_days"])
        e = _tg(cfg, rec["who"], t, PC.ask_keyboard(lg), silent=q and not urg)
        res.append("telegram" if not e else e)
    if pid and (urg or not q):
        res.append(f"signal {_push(cfg, pid, 'L' if urg else 'l')}")
    return res


def notify_requester(cfg, rec):
    c = pcfg(cfg)
    if str(rec.get("by", "")).lstrip("-").isdigit():
        _tg(cfg, rec["by"], PC.result_text(rec, lang(cfg), c["answer_min"]))
    if rec.get("by_web") and not _quiet(cfg, rec["by_web"]):
        _push(cfg, rec["by_web"], "r")


# ---------------------------------------------------------------- requests from the page
def handle(cfg, u, path, d, now=None):
    """→ (http code, json dict)."""
    c = pcfg(cfg)
    if not c:
        return 404, {"ok": False, "err": "off"}
    lg = lang(cfg)
    L, T = PC.texts(lg), TEXT[lg]
    now = now or datetime.datetime.now()
    fp = log_path(cfg)
    if path == "/m/place/ask":
        if not can_request(cfg, u):
            return 403, {"ok": False, "err": L["not_allowed"]}
        who = str(d.get("who") or "")[:40]
        if not may_see(cfg, u, who):                    # before anything is said about the person's shift
            return 403, {"ok": False, "err": L["not_allowed"]}
        me = str(u.get("worktime_who") or u["id"])
        on = on_shift(cfg, me, now)
        shift = who in on
        off = {} if shift else off_ok(cfg, me, now, on=on)
        x = on.get(who) or off.get(who) or {}
        name = x.get("name") or who
        ok, why, v = PC.can_ask(c, fp, who, shift, True, now, manager=bool(u.get("manager")),
                                quiet=not shift and _quiet(cfg, x.get("pid") or pid_of(cfg, who)))
        if not ok:
            return 200, {"ok": False, "err": L[why].format(n=name, **v)}
        rec = {"id": "pc-" + secrets.token_hex(4), "t": PC._ts(now), "ev": "ask", "by": by_of(cfg, u),
               "by_name": PC._clean(u.get("name") or L["boss"]), "by_web": u["id"], "who": who,
               "name": PC._clean(name), "via": "web", "urgent": bool(d.get("urgent"))}
        if not shift:
            rec["off"] = True
        st = _site_of(cfg, u, d.get("sid"))             # 0.99.57: asked from the card of a site — the answer goes into its report
        if st:
            rec["sid"] = st["id"]
        rec = PC._append(fp, rec)
        if st:
            try:
                import sites as ST
                ST._log(cfg, st["id"], u["id"], T["s_log"].format(n=rec["name"]) + (" 🔴" if rec["urgent"] else "") + (T["s_off"] if rec.get("off") else ""))
            except Exception as e:  # noqa: BLE001 — the request itself is already made
                print(f"place_page: site log — {str(e)[:80]}", file=sys.stderr)
        notify_worker(cfg, rec, x.get("pid"))
        return 200, {"ok": True, "msg": L["asked"].format(n=name, m=c["answer_min"])}
    if path == "/m/place/consent":                  # 0.99.39: only the person's own switch, with their own key
        who = str(u.get("worktime_who") or u["id"])
        on = bool(d.get("on"))
        PC.set_consent(fp, who, on, "web", now)
        return 200, {"ok": True, "on": on, "msg": L["c_on_done"].format(d=c["off_shift_day"], k=c["keep_days"]) if on else L["c_off_done"]}
    if path == "/m/place/ans":
        who = str(u.get("worktime_who") or u["id"])
        o = PC.open_for(fp, who, now, c["answer_min"])
        rid = str(d.get("id") or "")
        if not o or not ID_RX.match(rid) or o["id"] != rid:
            return 200, {"ok": False, "err": T["gone"]}
        if d.get("ans") == "no":
            rec = PC.decline(fp, rid, now)
            notify_requester(cfg, rec)
            return 200, {"ok": True, "msg": L["declined_me"]}
        if d.get("ans") != "send":
            return 400, {"ok": False, "err": "bad request"}
        try:
            lat, lon, acc = float(d["lat"]), float(d["lon"]), float(d.get("acc") or 0)
            if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 <= acc <= 100000) or (lat == 0 and lon == 0):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return 400, {"ok": False, "err": "bad location"}
        loc = {"latitude": lat, "longitude": lon}
        if acc:
            loc["horizontal_accuracy"] = max(1, round(acc))
        rec = PC.answer(fp, rid, loc, cfg.get("worktime") or {}, now)
        notify_requester(cfg, rec)
        return 200, {"ok": True, "msg": L["sent_me"].format(t=str(rec.get("answered") or "")[11:16])}
    return 404, {"ok": False, "err": "not found"}


# ---------------------------------------------------------------- 0.99.57: people of a site
def _site_of(cfg, u, sid):
    """The site of a request — only when the requester sees it; anything else → None (the request goes as usual)."""
    try:
        sid = int(sid)
        if isinstance(sid, bool) or sid <= 0:
            return None
        import sites as ST
        s = ST.site(cfg, sid)
        return s if s and ST.can_view(cfg, u["id"], s) else None
    except Exception:  # noqa: BLE001
        return None


def site_people(cfg, u, P, now=None):
    """P = [(channels id, name, role)] of the people of a site → ([{who, name, role, s: on|off|no, line, last}], c) or None.
    s: on — on shift; off — outside the shift, allowed it themselves (only the manager sees it); no — cannot be asked (the
    reason is in line). The same choice as handle(): on_shift() and off_ok()."""
    c = pcfg(cfg)
    if not c or not can_request(cfg, u):
        return None
    lg = lang(cfg)
    L, T = PC.texts(lg), TEXT[lg]
    now = now or datetime.datetime.now()
    me = str(u.get("worktime_who") or u["id"])
    try:
        on = on_shift(cfg, me, now)
    except Exception:  # noqa: BLE001
        on = {}
    try:
        off = off_ok(cfg, me, now, on=on) if u.get("manager") else {}
    except Exception:  # noqa: BLE001
        off = {}
    try:
        evs, w = W.read(W.events_path(cfg)), W.wcfg(cfg)
    except Exception:  # noqa: BLE001
        evs, w = [], None
    last = {}
    for r in PC.requests(log_path(cfg)).values():
        k = str(r.get("who") or "")
        if k and (k not in last or r["t"] > last[k]["t"]):
            last[k] = r
    people = C.people(cfg)
    out = []
    for pid, name, role in P:
        x = people.get(pid) or {}
        if pid == u["id"] or x.get("manager"):
            continue
        wh = str(x.get("worktime_who") or pid)
        if not may_see(cfg, u, wh):
            continue
        try:
            st, start = W.state_of(evs, wh, now, w)
        except Exception:  # noqa: BLE001
            st, start = "none", ""
        t = re.search(r"\d\d:\d\d", str(start or ""))
        t = t.group(0) if t else ""
        if wh in on:
            s, line = "on", (T["l_pause"] if st == "pause" else T["l_on"]).format(t=t) if t else T["l_on0"]
        elif wh in off:
            s, line = "off", (T["l_done"] + " · " if st == "done" else "") + T["l_off"]
        else:
            s = "no"
            line = (T["l_done"] if st == "done" else T["l_none"]) + (T["l_noff"] if u.get("manager") else T["l_only"])
        lr, lh = last.get(wh), ""
        if lr:
            dd = lr["t"][11:16] if lr["t"][:10] == now.strftime("%Y-%m-%d") else lr["t"][8:10] + "." + lr["t"][5:7] + " " + lr["t"][11:16]
            lh = escape(T["l_asked"].format(t=dd)) + (" 🔴" if lr.get("urgent") else "") + " · " + _status(lr, c, now, L, T, True)
        out.append(dict(who=wh, name=name, role=role, s=s, line=line, last=lh))
    rk = {"on": 0, "off": 1, "no": 2}
    return sorted(out, key=lambda d: (rk[d["s"]], d["name"].lower())), c


def site_requests(cfg, u, sid, now=None, k=10):
    """The last place requests made from the card of this site, only about the people this person may see:
    [(when, name, 🔴/🌙, result html)] — its report."""
    c = pcfg(cfg)
    if not c:
        return []
    lg = lang(cfg)
    L, T = PC.texts(lg), TEXT[lg]
    now = now or datetime.datetime.now()
    rs = sorted((r for r in PC.requests(log_path(cfg)).values() if r.get("sid") == sid and may_see(cfg, u, r.get("who"))), key=lambda r: r["t"])[-k:][::-1]
    return [(r["t"][8:10] + "." + r["t"][5:7] + " " + r["t"][11:16], r.get("name") or r.get("who") or "",
             ("🔴" if r.get("urgent") else "") + ("🌙" if r.get("off") else ""), _status(r, c, now, L, T, True)) for r in rs]


PING_CSS = ('<style>.pgo .pgm{color:var(--mut,#717171);font-size:13px}.pgo>summary{cursor:pointer}.pgno{opacity:.55}'
            '.pgr{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-top:1px solid var(--line,#e3e3e3);cursor:pointer}'
            '.pgr input,.pga input,.pgf input{width:20px;height:20px;flex:none;margin-top:2px}.pga{display:block;margin:8px 0}'
            '.pgf{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:10px 0}.pgb{border:0;border-radius:10px;padding:10px 14px;background:#8B5CF6;color:#fff;font-weight:600;font-size:15px}'
            '.pgb:disabled{opacity:.5}.pgq{width:100%;box-sizing:border-box;margin:6px 0}.pgh{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-top:1px solid var(--line,#e3e3e3);font-size:14px}'
            '@media (prefers-color-scheme:dark){.pgb{background:#6d28d9}}</style>')


def ping_html(cfg, u, s, P, now=None, search=None, card=True):
    """0.99.57: «📍 People of the site» — who is on shift and since when, the last request, check boxes, «🔴 Urgent»,
    «📍 Ask the marked» and the report of this site. P = [(channels id, name, role)]. "" — nothing to show."""
    if s["stage"] == "final" or s.get("arch"):
        return ""
    R = site_people(cfg, u, P, now)
    if not R or not R[0]:
        return ""
    L, c = R
    T = TEXT[lang(cfg)]
    n_on = sum(1 for d in L if d["s"] == "on")
    rows = "".join(
        f'<label class="pgr{" pgno" if d["s"] == "no" else ""}" data-q="{escape(d["name"] + " " + d["role"], True)}">'
        f'<input type="checkbox" class="pgc" value="{escape(d["who"], True)}"{" disabled" if d["s"] == "no" else ""}>'
        f'<span><b>{escape(d["name"])}</b> <span class="pgm">· {escape(d["role"])}</span><br><span class="pgm">{escape(d["line"])}</span>'
        + (f'<br><span class="pgm">{d["last"]}</span>' if d["last"] else "") + '<b class="pgs"></b></span></label>' for d in L)
    H = site_requests(cfg, u, s["id"], now)
    hist = (f'<div style="margin-top:12px;font-weight:600">{T["sp_hist"]}</div>' + "".join(
        f'<div class="pgh"><span>{escape(t)} · {escape(n)} {escape(f)}</span><span>{x}</span></div>' for t, n, f, x in H)) if H else ""
    js = {k: T[k] for k in ("sp_go", "j_sent", "j_fail", "j_sum", "j_bad", "j_wait")}
    q = search if search is not None else len(L) > 5
    return (f'<details class="pgo{" card" if card else ""}" data-sid="{int(s["id"])}" data-t="{escape(json.dumps(js, ensure_ascii=False), True)}">'
            f'<summary><b>{escape(T["sp_head"] if card else s["name"])}</b> <span class="pgm">· {T["sp_on"].format(n=n_on, m=len(L))}</span></summary>'
            + (f'<input class="pgq" type="search" placeholder="{escape(T["sp_q"], True)}" autocomplete="off">' if q else "")
            + f'<label class="pga"><input type="checkbox" class="pgall"> {T["sp_all"]}</label>{rows}'
            f'<div class="pgf"><label><input type="checkbox" class="pgu"> {T["sp_urg"]}</label><button type="button" class="pgb" disabled>{T["sp_go"]}</button></div>'
            + hist + (f'<div class="pgm">{T["sp_note"]}</div>' if card else "") + '</details>')


# The same script on the phone (the site page) and on the desk. No «%» inside: the pages put it next to %-formatted code.
# Names are compared in any alphabet: Cyrillic → Latin, no diacritics, sh/ch/zh/kh/ts folded, j/y → i, the Latvian -s ending
# dropped, and with 3+ letters also by the consonants alone (Kulyaev = Kuļajevs).
PING_JS = r"""(function(){var OT={'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'e','ж':'z','з':'z','и':'i','й':'j','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r','с':'s','т':'t','у':'u','ф':'f','х':'h','ц':'c','ч':'c','ш':'s','щ':'s','ъ':'','ы':'y','ь':'','э':'e','ю':'ju','я':'ja'};
function onz(t){t=String(t||'').toLowerCase();var r='';for(var i=0;i<t.length;i++){var ch=t.charAt(i);r+=(ch in OT)?OT[ch]:ch}if(r.normalize)r=r.normalize('NFD').replace(/[̀-ͯ]/g,'');
 return r.replace(/x/g,'ks').replace(/shch/g,'s').replace(/sch/g,'s').replace(/sh/g,'s').replace(/ch/g,'c').replace(/zh/g,'z').replace(/kh/g,'h').replace(/ts/g,'c').replace(/[jy]/g,'i').replace(/([a-z]{3,})s(?![a-z])/g,'$1')}
function osk(t){return t.replace(/[aeiou]/g,'')}function A(s,e){return Array.prototype.slice.call((e||document).querySelectorAll(s))}
window.fkPing=function(root,url,hdr,after){if(!root)return;A('.pgo',root).forEach(function(o){if(o.__pg)return;o.__pg=1;var T={};try{T=JSON.parse(o.getAttribute('data-t'))}catch(e){}
 var C=A('.pgc',o),b=o.querySelector('.pgb'),al=o.querySelector('.pgall'),busy=0;
 function n(){var k=C.filter(function(x){return x.checked&&!x.disabled}).length;b.disabled=!k||busy;b.textContent=T.sp_go+(k?' · '+k:'')}
 C.forEach(function(x){x.onchange=n});if(al)al.onchange=function(){C.forEach(function(x){if(!x.disabled&&x.closest('.pgr').style.display!=='none')x.checked=al.checked});n()};
 b.onclick=function(){var L=C.filter(function(x){return x.checked&&!x.disabled});if(!L.length)return;busy=1;b.disabled=true;var u=o.querySelector('.pgu'),ok=0,bad=0,ch=Promise.resolve(),m=o.querySelector('.pgr0');
  if(!m){m=document.createElement('div');m.className='pgm pgr0';b.parentNode.appendChild(m)}m.textContent=T.j_wait;
  L.forEach(function(x){ch=ch.then(function(){var h={'Content-Type':'application/json'};for(var k in hdr)h[k]=hdr[k];
   return fetch(url,{method:'POST',headers:h,cache:'no-store',body:JSON.stringify({who:x.value,urgent:!!(u&&u.checked),sid:+o.getAttribute('data-sid')})}).then(function(r){return r.json()})})
   .then(function(r){var s=x.closest('.pgr').querySelector('.pgs');if(r&&r.ok){ok++;x.checked=false;x.disabled=true;if(s)s.textContent=T.j_sent}else{bad++;if(s)s.textContent=' · ✖ '+((r&&r.err)||T.j_fail)}}).catch(function(){bad++})});
  ch.then(function(){busy=0;if(al)al.checked=false;n();m.textContent=T.j_sum.replace('{ok}',ok)+(bad?T.j_bad.replace('{n}',bad):'');if(after)after()})};n()});
 A('.pgq',root).forEach(function(q){if(q.__pg)return;q.__pg=1;q.oninput=function(){var v=onz(q.value.trim()),k=osk(v);A('.pgo',root).forEach(function(o){var hit=0;
  A('.pgr',o).forEach(function(l){var z=onz(l.getAttribute('data-q')),y=!v||z.indexOf(v)>=0||(k.length>=3&&osk(z).indexOf(k)>=0);l.style.display=y?'flex':'none';if(y)hit++});
  if(!o.classList.contains('card'))o.style.display=(!v||hit)?'':'none';if(v&&hit)o.open=true})}})}})();"""


# ---------------------------------------------------------------- cards on the page
CSS = ('<style>.pcb{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.pcb button{flex:1 1 140px;padding:12px;border:0;border-radius:10px;font-weight:600;font-size:15px}'
       '.pcs{background:#4A9928;color:#fff}.pcn{background:#e5e7eb;color:#1A365D}.pcp{background:#1A365D;color:#fff}'
       '.pcr{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-top:1px solid #eee;font-size:14px}</style>')


def _js(u, T):
    w = {k: T[k] for k in ("geo_no", "geo_wait", "geo_den", "geo_err", "offline")}
    return ("<script>(function(){var K=%s,T=%s;function say(t,keep){var m=document.getElementById('msg');if(!m)return;m.textContent=t;m.style.display='flex';"
            "clearTimeout(window._pcT);if(!keep)window._pcT=setTimeout(function(){m.style.display='none'},5000)}"
            "function P(p,d){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){return r.json()})}"
            "function done(r){say(r.msg||r.err||'—');if(r.ok)setTimeout(function(){location.reload()},1800)}"
            "var c=document.getElementById('pcw');if(c){var id=c.getAttribute('data-id');"
            "c.querySelector('.pcn').onclick=function(){P('/m/place/ans',{id:id,ans:'no'}).then(done).catch(function(){say(T.offline)})};"
            "c.querySelector('.pcs').onclick=function(){var b=this;if(!navigator.geolocation){say(T.geo_no);return}"
            "b.disabled=true;say(T.geo_wait,true);"
            "navigator.geolocation.getCurrentPosition(function(p){P('/m/place/ans',{id:id,ans:'send',lat:p.coords.latitude,lon:p.coords.longitude,acc:p.coords.accuracy}).then(done).catch(function(){b.disabled=false;say(T.offline)})},"
            "function(e){b.disabled=false;say(e&&e.code===1?T.geo_den:T.geo_err)},{enableHighAccuracy:true,timeout:20000,maximumAge:0})}}"
            "document.querySelectorAll('button[data-pw]').forEach(function(b){b.onclick=function(){var x=document.getElementById('pcu');b.disabled=true;"
            "P('/m/place/ask',{who:b.getAttribute('data-pw'),urgent:!!(x&&x.checked)}).then(function(r){b.disabled=false;done(r)}).catch(function(){b.disabled=false;say(T.offline)})}})"
            "})();</script>") % (json.dumps(u["key"]), json.dumps(w, ensure_ascii=False).replace("<", "\\u003c"))


def _status(r, c, now, L, T, boss=False):
    st = r["status"]
    if st == "open" and PC._age_min(r, now) > c["answer_min"]:
        st = "timeout"
    if boss and r.get("off") and st in ("declined", "timeout"):     # 0.99.39: the manager does not see «no» apart from silence
        return "🌙 " + L["r_not_got"]
    if st == "sent":
        a = f' ±{r["acc"]} m' if r.get("acc") else ""
        site = (" · ✅ " + escape(r["site"])) if r.get("site") and r.get("inside") else (" · ⚠ " + T["off_site"] if r.get("site") else "")
        return (f'✅ {escape(when(r.get("answered"), now))}{a}{site} · '
                f'<a href="{escape(PC.map_link(r["lat"], r["lon"]), True)}" target="_blank" rel="noopener noreferrer">{T["map"]}</a>')
    return {"open": "⏳ " + L["r_open"], "declined": "✖ " + L["r_declined"], "timeout": "⌛ " + L["r_timeout"]}[st]


def worker_card(cfg, u, now=None):
    """An open request to this person — two buttons; and their own log (who asked, when, what happened)."""
    c = pcfg(cfg)
    if not c:
        return ""
    lg = lang(cfg)
    L, T = PC.texts(lg), TEXT[lg]
    now = now or datetime.datetime.now()
    fp, who = log_path(cfg), str(u.get("worktime_who") or u["id"])
    o = PC.open_for(fp, who, now, c["answer_min"])
    h = ""
    if o:
        left = max(1, int(c["answer_min"] - PC._age_min(o, now)))
        t = escape(PC.ask_text(lg, o, c["keep_days"])).replace("\n", "<br>")
        h = (CSS + f'<div class="card" id="pcw" data-id="{escape(o["id"], True)}" style="border-left:4px solid {"#dc2626" if o.get("urgent") else "#4A9928"}">'
             + (f'<div style="color:var(--bad,#dc2626);font-weight:700">{T["urg"]}</div>' if o.get("urgent") else "")
             + f'<div>{t}</div><div class="muted" style="margin-top:6px">{T["left"].format(m=left)}</div>'
             f'<div class="pcb"><button class="pcs">{escape(L["send"])}</button><button class="pcn">{escape(L["no"])}</button></div></div>')
    mine = [r for r in PC.requests(fp).values() if r.get("who") == who and (not o or r["id"] != o["id"])]
    if mine:
        rows = "".join(f'<div class="pcr"><span>{escape(r["t"][5:16])} · {escape(r.get("by_name") or "")}</span><span>{_status(r, c, now, L, T)}</span></div>'
                       for r in sorted(mine, key=lambda r: r["t"])[-5:][::-1])
        h += (("" if o else CSS) + f'<details class="card"><summary>{T["mine"]} · {len(mine)}</summary>{rows}'
              f'<div class="muted" style="margin-top:6px">{T["mine_n"].format(k=c["keep_days"])}</div></details>')
    if not u.get("manager"):                        # 0.99.39: the person's own switch — off until they turn it on
        h += ("" if CSS in h else CSS) + consent_card(c, u, fp, who, lg)
    return h + (_js(u, T) if o else "")


def consent_card(c, u, fp, who, lg):
    L = PC.texts(lg)
    on = PC.consent(fp, who)[0]
    info = escape(L["c_info"].format(d=c["off_shift_day"], k=c["keep_days"]))
    return (f'<details class="card" id="pco"><summary>{escape(PC.consent_line(fp, who, lg))}</summary>'
            f'<div class="muted" style="margin-top:6px">{info}</div>'
            f'<div class="pcb"><button class="{"pcn" if on else "pcp"}" data-co="{0 if on else 1}">{escape(L["c_no"] if on else L["c_yes"])}</button></div></details>'
            "<script>(function(){var b=document.querySelector('button[data-co]');if(!b)return;b.onclick=function(){b.disabled=true;"
            "fetch('/m/place/consent',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':%s},"
            "body:JSON.stringify({on:b.getAttribute('data-co')==='1'})}).then(function(r){return r.json()}).then(function(r){"
            "var m=document.getElementById('msg');if(m&&r.msg){m.textContent=r.msg;m.style.display='flex'}setTimeout(function(){location.reload()},2500)})"
            ".catch(function(){b.disabled=false})}})();</script>") % json.dumps(u["key"])


def boss_card(cfg, u, now=None):
    """The requester: who is on shift — a 📍 button each, «🔴 Urgent», the last requests."""
    c = pcfg(cfg)
    if not c or not can_request(cfg, u):
        return ""
    lg = lang(cfg)
    L, T = PC.texts(lg), TEXT[lg]
    now = now or datetime.datetime.now()
    me = str(u.get("worktime_who") or u["id"])
    on = {w: x for w, x in on_shift(cfg, me, now).items() if may_see(cfg, u, w)}
    off = off_ok(cfg, me, now, on=on) if u.get("manager") else {}     # 0.99.39: outside the shift — only the manager
    btns = "".join(f'<button class="pcp" data-pw="{escape(w, True)}">📍 {escape(x["name"].split()[0] if x["name"].split() else w)}</button>'
                   for w, x in sorted(on.items(), key=lambda i: i[1]["name"]))
    btns += "".join(f'<button class="pcn" data-pw="{escape(w, True)}">🌙 {escape(x["name"].split()[0] if x["name"].split() else w)}</button>'
                    for w, x in sorted(off.items(), key=lambda i: i[1]["name"]))
    last = sorted((r for r in PC.requests(log_path(cfg)).values() if may_see(cfg, u, r.get("who"))), key=lambda r: r["t"])[-5:][::-1]
    rows = "".join(f'<div class="pcr"><span>{escape(when(r["t"], now))} · {escape((r.get("name") or "").split()[0] if (r.get("name") or "").split() else "")}'
                   f'{" 🔴" if r.get("urgent") else ""}{" 🌙" if r.get("off") else ""}</span><span>{_status(r, c, now, L, T, True)}</span></div>' for r in last)
    return (CSS + f'<h2 id="place">{T["head"]}</h2><div class="card">'
            + (f'<div class="muted">{T["only"]}</div>' + (f'<div class="muted">{T["off_note"]}</div>' if off else "") + f'<div class="pcb">{btns}</div>'
               f'<label style="display:block;margin-top:10px"><input type="checkbox" id="pcu"> {T["urgent"]}</label>'
               if btns else f'<div class="muted">{escape(L["nobody"])}</div>')
            + (f'<div style="margin-top:10px">{rows}</div>' if rows else "")
            + f'<div class="muted" style="margin-top:8px">{T["rules"].format(a=c["answer_min"], r=c["repeat_min"], k=c["keep_days"])}</div></div>'
            + _js(u, T))


def cards(cfg, u, boss=False):
    """For channels_web.page(): a fault never hides the page."""
    try:
        return boss_card(cfg, u) if boss else worker_card(cfg, u)
    except Exception as e:  # noqa: BLE001
        print(f"place_page: card — {str(e)[:80]}", file=sys.stderr)
        return ""


def summary(cfg, now=None, k=5, data=None):
    """For the desk: the last requests (name, time, result) — no coordinates; the port of the page when a manager has one."""
    c = pcfg(cfg)
    if not c:
        return None
    L = PC.texts(lang(cfg))
    now = now or datetime.datetime.now()
    out = []
    for r in sorted(PC.requests(log_path(cfg, data)).values(), key=lambda r: r["t"])[-k:][::-1]:
        st = r["status"]
        if st == "open" and PC._age_min(r, now) > c["answer_min"]:
            st = "timeout"
        if r.get("off") and st in ("declined", "timeout"):
            st = "not_got"
        out.append(dict(name=r.get("name") or r.get("who"), when=r["t"][5:16], st=st, urgent=bool(r.get("urgent")),
                        txt=L["r_" + st] + (f' ±{r["acc"]} m' if st == "sent" and r.get("acc") else "")))
    try:
        n = len(on_shift(cfg, None, now, data))
    except Exception:  # noqa: BLE001
        n = 0
    port = 0
    try:
        if any(x.get("manager") for x in C.people(cfg).values()):
            port = int(C.ccfg(cfg)["web"]["port"])
    except Exception:  # noqa: BLE001
        port = 0
    L2 = TEXT[lang(cfg)]
    return dict(rows=out, on=n, port=port, head=L2["head"], ask=L2["desk_ask"], none=L2["desk_none"])
