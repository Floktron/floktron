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
POST /m/place/consent {on}        — 0.99.15: the person's own switch «🌙 place requests outside my shift» (off by default)

0.99.15 — outside the shift: the manager (only the manager) also sees the people who allowed it themselves, marked 🌙;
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
    "en": dict(off_note="🌙 — outside the shift: the person allowed it; in their quiet time nothing goes.", head="📍 Confirm place", only="Only people on shift. A request goes — the person decides whether to send one point.",
               urgent="🔴 Urgent — signals in quiet hours too", rules="Answer — {a} min, at most once per {r} min per person, kept {k} days.",
               urg="🔴 URGENT", left="You can answer for {m} more min.", mine="📍 Place requests about you", mine_n="Kept {k} days. The place goes only when you tap.",
               map="map ↗", off_site="off site", gone="The request is gone — the time to answer passed or it was answered.",
               geo_no="This browser gives no place. Open the page in Chrome or Safari.", geo_wait="Finding the place… (up to 20 seconds)",
               geo_den="The phone did not allow the place. Allow «Location» for this site and tap again.",
               geo_err="The place was not found. Turn on location (GPS) and tap again.", offline="No connection — try again",
               p_l="📍 You are asked to confirm your place — open FLOKTRON", p_L="🔴 Urgent: confirm your place — open FLOKTRON",
               p_r="📍 An answer to your place request",
               desk_ask="📍 Ask for a place · on shift {n}", desk_none="No requests yet.",
               desk_note="Only people on shift; the person decides whether to send one point. The map is on the page behind the button — no coordinates here."),
    "ru": dict(off_note="🌙 — вне смены: человек сам разрешил; в его тихое время запрос не уходит.", head="📍 Подтвердить место", only="Только кто на смене. Уйдёт просьба — человек сам решает, отправить ли одну точку.",
               urgent="🔴 Срочно — сигнал и в тихие часы", rules="Ответ — {a} мин, не чаще раза в {r} мин на человека, хранится {k} дней.",
               urg="🔴 СРОЧНО", left="Ответить можно ещё {m} мин.", mine="📍 Запросы места о вас", mine_n="Хранится {k} дней. Место уходит только по вашему нажатию.",
               map="карта ↗", off_site="вне объекта", gone="Запроса уже нет — время ответа прошло или он отвечен.",
               geo_no="Этот браузер не даёт место. Откройте страницу в Chrome или Safari.", geo_wait="Определяю место… (до 20 секунд)",
               geo_den="Телефон не разрешил место. Разрешите «Местоположение» для этого сайта и нажмите ещё раз.",
               geo_err="Место не определилось. Включите геолокацию (GPS) и нажмите ещё раз.", offline="Нет связи — попробуйте ещё раз",
               p_l="📍 Просят подтвердить место — откройте FLOKTRON", p_L="🔴 Срочно: подтвердите место — откройте FLOKTRON",
               p_r="📍 Пришёл ответ на запрос места",
               desk_ask="📍 Запросить место · на смене {n}", desk_none="Запросов пока не было.",
               desk_note="Только кто на смене; человек сам решает, отправить ли одну точку. Карта — на странице по кнопке, здесь координат нет."),
    "lv": dict(off_note="🌙 — ārpus maiņas: cilvēks pats atļāva; viņa klusajā laikā pieprasījums neaiziet.", head="📍 Apstiprināt vietu", only="Tikai maiņā esošie. Aiziet lūgums — cilvēks pats izlemj, vai sūtīt vienu punktu.",
               urgent="🔴 Steidzami — signāls arī klusajās stundās", rules="Atbilde — {a} min, ne biežāk kā reizi {r} min vienam cilvēkam, glabā {k} dienas.",
               urg="🔴 STEIDZAMI", left="Atbildēt var vēl {m} min.", mine="📍 Vietas pieprasījumi par jums", mine_n="Glabā {k} dienas. Vieta aiziet tikai pēc jūsu pieskāriena.",
               map="karte ↗", off_site="ārpus objekta", gone="Pieprasījuma vairs nav — atbildes laiks pagāja vai tas ir atbildēts.",
               geo_no="Šī pārlūkprogramma nedod vietu. Atveriet lapu Chrome vai Safari.", geo_wait="Nosaku vietu… (līdz 20 sekundēm)",
               geo_den="Tālrunis neatļāva vietu. Atļaujiet «Atrašanās vieta» šai vietnei un pieskarieties vēlreiz.",
               geo_err="Vieta netika noteikta. Ieslēdziet atrašanās vietu (GPS) un pieskarieties vēlreiz.", offline="Nav savienojuma — mēģiniet vēlreiz",
               p_l="📍 Lūdz apstiprināt vietu — atveriet FLOKTRON", p_L="🔴 Steidzami: apstipriniet vietu — atveriet FLOKTRON",
               p_r="📍 Atbilde uz vietas pieprasījumu",
               desk_ask="📍 Pieprasīt vietu · maiņā {n}", desk_none="Pieprasījumu vēl nav bijis.",
               desk_note="Tikai maiņā esošie; cilvēks pats izlemj, vai sūtīt vienu punktu. Karte — lapā aiz pogas, šeit koordinātu nav."),
}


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
    """Work-time id → {name, pid}: the bot's people + page people with time (everyone=True: every page person, 0.99.15)."""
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
    evs = W.read(log)
    out = {}
    for who, x in cand.items():
        if me and who == me:
            continue
        try:
            st = W.state_of(evs, who, now)[0]
        except Exception:  # noqa: BLE001
            continue
        if st in ("work", "pause"):
            out[who] = x
    return out


def off_ok(cfg, me=None, now=None, data=None, on=None):
    """0.99.15: people NOT on shift who allowed place requests outside the shift themselves → {id: {name, pid}}."""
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
    if rec.get("off") and q:                       # 0.99.15: outside the shift nothing goes in quiet time (can_ask stops it first)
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
        rec = PC._append(fp, rec)
        notify_worker(cfg, rec, x.get("pid"))
        return 200, {"ok": True, "msg": L["asked"].format(n=name, m=c["answer_min"])}
    if path == "/m/place/consent":                  # 0.99.15: only the person's own switch, with their own key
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
    if boss and r.get("off") and st in ("declined", "timeout"):     # 0.99.15: the manager does not see «no» apart from silence
        return "🌙 " + L["r_not_got"]
    if st == "sent":
        a = f' ±{r["acc"]} m' if r.get("acc") else ""
        site = (" · ✅ " + escape(r["site"])) if r.get("site") and r.get("inside") else (" · ⚠ " + T["off_site"] if r.get("site") else "")
        return (f'✅ {escape(str(r.get("answered") or "")[11:16])}{a}{site} · '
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
             + (f'<div style="color:#dc2626;font-weight:700">{T["urg"]}</div>' if o.get("urgent") else "")
             + f'<div>{t}</div><div class="muted" style="margin-top:6px">{T["left"].format(m=left)}</div>'
             f'<div class="pcb"><button class="pcs">{escape(L["send"])}</button><button class="pcn">{escape(L["no"])}</button></div></div>')
    mine = [r for r in PC.requests(fp).values() if r.get("who") == who and (not o or r["id"] != o["id"])]
    if mine:
        rows = "".join(f'<div class="pcr"><span>{escape(r["t"][5:16])} · {escape(r.get("by_name") or "")}</span><span>{_status(r, c, now, L, T)}</span></div>'
                       for r in sorted(mine, key=lambda r: r["t"])[-5:][::-1])
        h += (("" if o else CSS) + f'<details class="card"><summary>{T["mine"]} · {len(mine)}</summary>{rows}'
              f'<div class="muted" style="margin-top:6px">{T["mine_n"].format(k=c["keep_days"])}</div></details>')
    if not u.get("manager"):                        # 0.99.15: the person's own switch — off until they turn it on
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
    on = on_shift(cfg, me, now)
    off = off_ok(cfg, me, now, on=on) if u.get("manager") else {}     # 0.99.15: outside the shift — only the manager
    btns = "".join(f'<button class="pcp" data-pw="{escape(w, True)}">📍 {escape(x["name"].split()[0] if x["name"].split() else w)}</button>'
                   for w, x in sorted(on.items(), key=lambda i: i[1]["name"]))
    btns += "".join(f'<button class="pcn" data-pw="{escape(w, True)}">🌙 {escape(x["name"].split()[0] if x["name"].split() else w)}</button>'
                    for w, x in sorted(off.items(), key=lambda i: i[1]["name"]))
    last = sorted(PC.requests(log_path(cfg)).values(), key=lambda r: r["t"])[-5:][::-1]
    rows = "".join(f'<div class="pcr"><span>{escape(r["t"][11:16])} · {escape((r.get("name") or "").split()[0] if (r.get("name") or "").split() else "")}'
                   f'{" 🔴" if r.get("urgent") else ""}{" 🌙" if r.get("off") else ""}</span><span>{_status(r, c, now, L, T, True)}</span></div>' for r in last)
    return (CSS + f'<h2 id="place">{T["head"]}</h2><div class="card">'
            + (f'<div class="muted">{T["only"]}{(" " + T["off_note"]) if off else ""}</div><div class="pcb">{btns}</div>'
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
    return dict(rows=out, on=n, port=port, head=L2["head"], ask=L2["desk_ask"], note=L2["desk_note"], none=L2["desk_none"])
