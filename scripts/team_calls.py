# -*- coding: utf-8 -*-
"""FLOKTRON · team_calls.py — a voice or video call between the two people of a private conversation (docs/TEAM_CHAT.md).

Off by default: config.yaml → channels.chat.calls.enabled. An optional module of the team chat; nothing else depends on it.

What it does:    in a private conversation of two people — the buttons 📞 and 📹. The other person sees «📞 … is calling you»
                 with «Answer» / «Decline» on any open page of the team chat or the page of tasks. Video: «Answer with
                 video» / «Voice only», camera on / off, front / back camera. One to one only — no group calls.
How it goes:     sound and picture go between the two browsers (WebRTC, sealed by the browsers themselves: DTLS-SRTP).
                 This computer only brings the two together: it passes the invitation and the connection data (SDP, ICE)
                 and holds them in memory while the call lasts. Sound and picture never pass through this computer and
                 are not recorded anywhere.
Who may call:    the two people of a private conversation, both in the team chat; not a guest of a vehicle. `only: [ids]`
                 narrows it to the listed people.
A closed page:   a signal to the person's own devices («📞 You are being called…» — no names) and, when the person
                 switched «Call in Telegram» on, one line there. In the person's quiet time — neither; the caller is told.
Outside:         each phone asks a public STUN server (channels.chat.calls.stun, default stun.cloudflare.com) for its own
                 outside address — the server sees the address, nothing of the call. Two phones connected directly
                 learn each other's network address. `turn: cloudflare` adds a relay: the sealed stream goes through
                 the relay, which cannot open it, and each phone sees only the relay's address. The relay key is read
                 from the system store (secret_store: FLOKTRON_TURN, «<TURN key id>:<API token>») or the environment
                 variable FLOKTRON_TURN — never from a file; a phone gets a login for six hours, never the key.
Through the relay only (1.1.7): with a relay set, a call goes through it only (`relay: false` — as before, directly
                 when possible). The browser is told to use the relay alone, and this computer drops connection data
                 that carries a direct address. Both people see «🛡 Protected connection» — in the call window and,
                 before the call, as a green ring on 📞. When the relay does not answer, the call goes directly and
                 both see «Ordinary connection» in yellow — the one who is called sees it before answering, the caller
                 is asked first (`direct_ok: false` — no call without the relay). The way is chosen when the call
                 starts and does not change during it.
What is kept:    one service line in the conversation — «📞 Call · 2:15», «📞 Missed call from …» — it lives as long as
                 the conversation's messages. Nothing else: no table, no log line, no browser name, no address.
Limits:          5 calls a minute from one person, 6 rings a minute to one person, 25 calls at once, 400 connection
                 messages per call, 60 minutes per call (max_min). Restarting the page server ends the calls in progress.
Connection data is data, never instructions."""
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402

RING_S = 45            # rings this long, then «missed»
CONNECT_S = 40         # answered, but the connection did not come up — «did not connect»
DEAD_S = 40            # a person's page is silent this long — the call is over
KEEP_EV = 120          # events live two minutes
CALL_RX = re.compile(r"^[0-9a-f]{16}$")
SIG = ("offer", "answer", "ice")
START_PER_MIN = 5
RING_PER_MIN = 6
MAX_CALLS = 25
MAX_SIG = 400
MAX_DATA = 40000       # one SDP with video
TURN_SERVICE = "FLOKTRON_TURN"
FETCH = None           # tests put a function here: (key id, token) → the relay's answer

TEXT = {
    "en": dict(
        not_here="A call from this conversation is not available", you_busy="You are already in a call", peer_busy="{n} is in a call right now — try later",
        too_many="Too many calls are going on right now — try in a minute", too_fast="Too many calls in a row — wait a minute",
        peer_rate="{n} has been called many times already — try in a minute", over="The call has already ended", other_dev_s="the call is going on another device",
        taken="Answered on another device", sig_many="The call was cut: too many connection messages", not_yet="not answered yet", bad="wrong request",
        sys_ok="📞 Call · {d}", sys_ok_v="📹 Video call · {d}", sys_missed="📞 Missed call from {n}", sys_missed_v="📹 Missed video call from {n}",
        sys_declined="📞 Call declined", sys_declined_v="📹 Video call declined", sys_fail="📞 The call did not connect", sys_fail_v="📹 The video call did not connect",
        no_relay="The call is not possible right now: the protected connection is unavailable. Tell the manager.",
        wp="📞 You are being called in the team chat — open", tg="📞 You are being called in the team chat", b_call="Call", b_video="Video call",
        js=dict(note="Sound and picture go between the two devices, sealed (WebRTC). FLOKTRON does not record or keep them.",
                no_browser="This browser cannot make calls. Open the page in Safari or Chrome on the phone.",
                e_perm="No access to the microphone — allow the microphone for this page in the phone's settings", e_none="No microphone found on this device",
                e_busy="The microphone is in use by another app (a call, a recording) — close it and try again",
                e_timeout="The microphone did not answer in time. If the phone asked for permission — allow it and press «Try again»", e_mic="The microphone did not turn on",
                ended="The call is over", you_declined="You declined the call", breaking="The connection is breaking up…",
                no_direct="The two devices could not be connected directly. A relay is needed — tell the manager.", sound="🔊 Turn the sound on", end="End",
                talk="Talking", talk_nocam="Talking · the camera did not turn on", peer_nocam="The other person's camera is off — sound only", flip_fail="The other camera did not turn on",
                mic_on_b="🎤 Microphone on", mic_off_b="🔇 Microphone off", mic_muted="Your microphone is off", cam_off_b="📷 Camera off", cam_on_b="📷 Camera on", flip="🔄 Camera",
                ear="👂 To the ear", loud="🔊 Loud", no_conn="The connection did not work", vcall="Video call", call_t="Call", calling="Calling",
                cam_wait="Turning the camera and the microphone on…", perm_ask="The browser is asking for the camera and the microphone — tap «Allow» in its window.", mic_wait="Turning the microphone on…", cancel="Cancel", failed="The call did not go through",
                wait="Waiting for an answer…", wait_quiet="Waiting for an answer… The person has quiet time now — no signal goes to the phone, the call is seen only on an open page",
                wait_off="Waiting for an answer… The person is not on the page now — a signal went to their phone", offline="No connection with FLOKTRON",
                in_vcall="Video call from", in_call="Call from", ans_v="📹 Answer with video", ans_a="📞 Voice only", decline="Decline", ans="Answer",
                over="The call has already ended", connecting="Connecting…", retry="🎤 Try again", declined="The call was declined", no_answer="No answer",
                missed="Missed call", cancelled="The call was cancelled", not_conn="The call did not connect", other_dev="Answered on another device",
                rel="🛡 Protected connection", rel_s="🛡 Protected connection", rel_t="Protected connection",
                dir="Ordinary connection. The other person may learn your network address.", dir_s="Ordinary connection", dir_t="Ordinary connection",
                dir_q="Only an ordinary connection is available right now: the other person may learn your network address (for example, the office network). Call?",
                no_relay_c="The call could not be connected. Check the internet and call again; if it repeats — tell the manager.")),
    "ru": dict(
        not_here="Звонок из этого разговора недоступен", you_busy="У вас уже идёт звонок", peer_busy="{n} сейчас разговаривает — попробуйте позже",
        too_many="Сейчас идёт слишком много звонков — попробуйте через минуту", too_fast="Слишком много звонков подряд — подождите минуту",
        peer_rate="{n} уже много раз вызывали — попробуйте через минуту", over="Звонок уже закончился", other_dev_s="звонок идёт с другого устройства",
        taken="Ответили на другом устройстве", sig_many="Звонок прерван: слишком много служебных сообщений", not_yet="ещё не ответили", bad="неверный запрос",
        sys_ok="📞 Звонок · {d}", sys_ok_v="📹 Видеозвонок · {d}", sys_missed="📞 Пропущенный звонок от {n}", sys_missed_v="📹 Пропущенный видеозвонок от {n}",
        sys_declined="📞 Звонок отклонён", sys_declined_v="📹 Видеозвонок отклонён", sys_fail="📞 Звонок не соединился", sys_fail_v="📹 Видеозвонок не соединился",
        no_relay="Звонок сейчас невозможен: защищённое соединение недоступно. Сообщите управляющему.",
        wp="📞 Вам звонят в переписке — откройте", tg="📞 Вам звонят в переписке", b_call="Позвонить", b_video="Видеозвонок",
        js=dict(note="Звук и изображение идут между двумя устройствами в зашифрованном виде (WebRTC). FLOKTRON их не записывает и не хранит.",
                no_browser="Этот браузер не умеет звонить. Откройте страницу в Safari или Chrome на телефоне.",
                e_perm="Нет доступа к микрофону — разрешите микрофон для этой страницы в настройках телефона", e_none="Микрофон на этом устройстве не найден",
                e_busy="Микрофон занят другим приложением (звонок, запись) — закройте его и попробуйте ещё раз",
                e_timeout="Микрофон не ответил вовремя. Если телефон спросил разрешение — разрешите и нажмите «Попробовать ещё раз»", e_mic="Микрофон не включился",
                ended="Звонок завершён", you_declined="Вы отклонили звонок", breaking="Связь прерывается…",
                no_direct="Не удалось соединить устройства напрямую. Нужен ретранслятор — сообщите управляющему.", sound="🔊 Включить звук", end="Завершить",
                talk="Идёт разговор", talk_nocam="Идёт разговор · камера не включилась", peer_nocam="Камера у собеседника выключена — только звук", flip_fail="Вторая камера не включилась",
                mic_on_b="🎤 Включить микрофон", mic_off_b="🔇 Выключить микрофон", mic_muted="Ваш микрофон выключен", cam_off_b="📷 Выключить камеру", cam_on_b="📷 Включить камеру", flip="🔄 Камера",
                ear="👂 К уху", loud="🔊 Громко", no_conn="Соединение не получилось", vcall="Видеозвонок", call_t="Звонок", calling="Звоним",
                cam_wait="Включаем камеру и микрофон…", perm_ask="Браузер спрашивает разрешение на камеру и микрофон — нажмите «Разрешить» в его окне.", mic_wait="Включаем микрофон…", cancel="Отменить", failed="Позвонить не получилось",
                wait="Ждём ответа…", wait_quiet="Ждём ответа… У человека сейчас тишина — сигнал на телефон не придёт, звонок увидят только на открытой странице",
                wait_off="Ждём ответа… Человек сейчас не на странице — отправили сигнал на его телефон", offline="Нет связи с FLOKTRON",
                in_vcall="Вам звонит по видео", in_call="Вам звонит", ans_v="📹 Ответить с видео", ans_a="📞 Только голос", decline="Отклонить", ans="Ответить",
                over="Звонок уже закончился", connecting="Соединяем…", retry="🎤 Попробовать ещё раз", declined="Звонок отклонили", no_answer="Не ответили",
                missed="Пропущенный звонок", cancelled="Звонок отменили", not_conn="Звонок не соединился", other_dev="Ответили на другом устройстве",
                rel="🛡 Защищённое соединение", rel_s="🛡 Защищённое соединение", rel_t="Защищённое соединение",
                dir="Обычное соединение. Собеседник может узнать адрес вашей сети.", dir_s="Обычное соединение", dir_t="Обычное соединение",
                dir_q="Сейчас доступно только обычное соединение: собеседник может узнать адрес вашей сети (например, сети офиса). Позвонить?",
                no_relay_c="Соединить звонок не удалось. Проверьте интернет и позвоните ещё раз; повторится — сообщите управляющему.")),
    "lv": dict(
        not_here="Zvans no šīs sarunas nav pieejams", you_busy="Jums jau notiek zvans", peer_busy="{n} pašlaik runā — pamēģiniet vēlāk",
        too_many="Pašlaik notiek pārāk daudz zvanu — pamēģiniet pēc minūtes", too_fast="Pārāk daudz zvanu pēc kārtas — uzgaidiet minūti",
        peer_rate="{n} jau zvanīts daudzas reizes — pamēģiniet pēc minūtes", over="Zvans jau ir beidzies", other_dev_s="zvans notiek citā ierīcē",
        taken="Atbildēts citā ierīcē", sig_many="Zvans pārtraukts: pārāk daudz savienojuma ziņojumu", not_yet="vēl nav atbildēts", bad="nepareizs pieprasījums",
        sys_ok="📞 Zvans · {d}", sys_ok_v="📹 Videozvans · {d}", sys_missed="📞 Neatbildēts zvans no {n}", sys_missed_v="📹 Neatbildēts videozvans no {n}",
        sys_declined="📞 Zvans noraidīts", sys_declined_v="📹 Videozvans noraidīts", sys_fail="📞 Zvans nesavienojās", sys_fail_v="📹 Videozvans nesavienojās",
        no_relay="Zvans pašlaik nav iespējams: aizsargātais savienojums nav pieejams. Pasakiet vadītājam.",
        wp="📞 Jums zvana sarakstē — atveriet", tg="📞 Jums zvana sarakstē", b_call="Zvanīt", b_video="Videozvans",
        js=dict(note="Skaņa un attēls iet starp abām ierīcēm šifrētā veidā (WebRTC). FLOKTRON tos neieraksta un neglabā.",
                no_browser="Šī pārlūkprogramma neprot zvanīt. Atveriet lapu tālruņa Safari vai Chrome.",
                e_perm="Nav piekļuves mikrofonam — atļaujiet mikrofonu šai lapai tālruņa iestatījumos", e_none="Šajā ierīcē mikrofons nav atrasts",
                e_busy="Mikrofonu izmanto cita lietotne (zvans, ieraksts) — aizveriet to un pamēģiniet vēlreiz",
                e_timeout="Mikrofons laikā neatbildēja. Ja tālrunis prasīja atļauju — atļaujiet un nospiediet «Mēģināt vēlreiz»", e_mic="Mikrofons neieslēdzās",
                ended="Zvans pabeigts", you_declined="Jūs noraidījāt zvanu", breaking="Savienojums pārtrūkst…",
                no_direct="Ierīces neizdevās savienot tieši. Vajadzīgs retranslators — pasakiet vadītājam.", sound="🔊 Ieslēgt skaņu", end="Beigt",
                talk="Notiek saruna", talk_nocam="Notiek saruna · kamera neieslēdzās", peer_nocam="Sarunbiedra kamera ir izslēgta — tikai skaņa", flip_fail="Otra kamera neieslēdzās",
                mic_on_b="🎤 Ieslēgt mikrofonu", mic_off_b="🔇 Izslēgt mikrofonu", mic_muted="Jūsu mikrofons ir izslēgts", cam_off_b="📷 Izslēgt kameru", cam_on_b="📷 Ieslēgt kameru", flip="🔄 Kamera",
                ear="👂 Pie auss", loud="🔊 Skaļi", no_conn="Savienojums neizdevās", vcall="Videozvans", call_t="Zvans", calling="Zvanām",
                cam_wait="Ieslēdzam kameru un mikrofonu…", perm_ask="Pārlūks lūdz atļauju kamerai un mikrofonam — tā logā nospiediet «Atļaut».", mic_wait="Ieslēdzam mikrofonu…", cancel="Atcelt", failed="Piezvanīt neizdevās",
                wait="Gaidām atbildi…", wait_quiet="Gaidām atbildi… Cilvēkam pašlaik ir klusums — signāls uz tālruni neaizies, zvanu redzēs tikai atvērtā lapā",
                wait_off="Gaidām atbildi… Cilvēks pašlaik nav lapā — nosūtījām signālu uz viņa tālruni", offline="Nav savienojuma ar FLOKTRON",
                in_vcall="Jums zvana ar video", in_call="Jums zvana", ans_v="📹 Atbildēt ar video", ans_a="📞 Tikai balss", decline="Noraidīt", ans="Atbildēt",
                over="Zvans jau ir beidzies", connecting="Savienojam…", retry="🎤 Mēģināt vēlreiz", declined="Zvans noraidīts", no_answer="Neatbildēja",
                missed="Neatbildēts zvans", cancelled="Zvans atcelts", not_conn="Zvans nesavienojās", other_dev="Atbildēts citā ierīcē",
                rel="🛡 Aizsargāts savienojums", rel_s="🛡 Aizsargāts savienojums", rel_t="Aizsargāts savienojums",
                dir="Parasts savienojums. Sarunbiedrs var uzzināt jūsu tīkla adresi.", dir_s="Parasts savienojums", dir_t="Parasts savienojums",
                dir_q="Pašlaik pieejams tikai parasts savienojums: sarunbiedrs var uzzināt jūsu tīkla adresi (piemēram, biroja tīkla). Zvanīt?",
                no_relay_c="Zvanu neizdevās savienot. Pārbaudiet internetu un piezvaniet vēlreiz; ja atkārtojas — pasakiet vadītājam.")),
}
for _k, _v in TEXT.items():                       # «Call in Telegram» (team_chat.tg_call) takes its line from the chat's own texts
    if _k in TC.TEXT:
        TC.TEXT[_k].setdefault("tg_c", _v["tg"])

_L = threading.RLock()
_ST = {}               # data folder → the state of its calls (memory only)


def tx(cfg):
    return TEXT.get(C.lang_of(cfg)) or TEXT["en"]


def ccfg(cfg):
    s = (C.ccfg(cfg).get("chat") or {}).get("calls")
    s = s if isinstance(s, dict) else {}

    def num(k, d):
        try:
            return max(1, int(s.get(k) or d))
        except (TypeError, ValueError):
            return d
    stun = [x for x in (s.get("stun") if isinstance(s.get("stun"), list) else ["stun:stun.cloudflare.com:3478"]) if isinstance(x, str) and x.startswith(("stun:", "stuns:"))][:4]
    return {"on": s.get("enabled") is True, "video": s.get("video") is not False, "turn": str(s.get("turn") or ""), "stun": stun,
            "relay": s.get("relay") is not False, "direct_ok": s.get("direct_ok") is not False,
            "max_min": num("max_min", 60), "only": [str(x) for x in s["only"]] if isinstance(s.get("only"), list) else None}


def enabled(cfg):
    return TC.enabled(cfg) and ccfg(cfg)["on"]


def _st(cfg):
    k = TC.home(cfg)
    with _L:
        if k not in _ST:
            _ST[k] = {"calls": {}, "ev": {}, "seq": 0, "seen": {}, "rate": {}, "ice": (0, None), "rel": {"t": 0, "v": None, "busy": False}}
        return _ST[k]


def reset(cfg):
    """Tests: forget every call of this data folder."""
    with _L:
        _ST.pop(TC.home(cfg), None)


def _rate(st, kind, pid, lim, now):
    L = [t for t in st["rate"].get((kind, pid), []) if t > now - 60]
    ok = len(L) < lim
    if ok:
        L.append(now)
    st["rate"][(kind, pid)] = L
    return ok


def ok_user(cfg, pid, P=None):
    P = P if P is not None else TC.people(cfg)
    z = ccfg(cfg)
    return bool(enabled(cfg) and pid in P and not TC.is_guest(P[pid]) and (z["only"] is None or pid in z["only"]))


def _other(pid, cl):
    return cl["b"] if pid == cl["a"] else cl["a"]


def allowed(cfg, pid, cv):
    """May this person call from this conversation: a private one, both people in the chat and allowed to call."""
    if not cv or cv.get("kind") != "dm" or pid not in (cv["a"], cv["b"]):
        return False
    P = TC.people(cfg)
    return bool(TC.can_see(cfg, pid, cv, P) and ok_user(cfg, pid, P) and ok_user(cfg, _other(pid, cv), P))


def _ev(st, pid, d, dev=None):
    st["seq"] += 1
    now = time.time()
    e = dict(d, n=st["seq"], ts=now)
    if dev:
        e["dev"] = dev
    L = [x for x in st["ev"].get(pid, []) if x["ts"] > now - KEEP_EV]
    L.append(e)
    st["ev"][pid] = L[-300:]


def busy(cfg, pid):
    return any(pid in (x["a"], x["b"]) for x in _st(cfg)["calls"].values())


def _line(cfg, cl, res, dur):
    """The one thing kept about a call: a service line in the conversation (no content — there is none on this computer)."""
    t, v = tx(cfg), "_v" if cl.get("v") else ""
    if res == "ok":
        text = t["sys_ok" + v].format(d=f"{int(dur) // 60}:{int(dur) % 60:02d}")
    elif res in ("missed", "cancel"):
        text = t["sys_missed" + v].format(n=TC._name(cfg, cl["a"]))
    else:
        text = t[("sys_declined" if res == "declined" else "sys_fail") + v]
    try:
        TC._sys(cfg, cl["cid"], cl["a"], text)
    except Exception:  # noqa: BLE001  # nosec B110 — the call itself is over either way; nothing is logged
        pass


def _end(cfg, k, res, now=None):
    st = _st(cfg)
    cl = st["calls"].pop(k, None)
    if not cl:
        return
    now = now or time.time()
    if res == "end":
        res = "ok" if cl.get("up") else ("cancel" if cl["st"] == "ring" else "fail")
    dur = (now - cl["up"]) if (res == "ok" and cl.get("up")) else 0
    for x in (cl["a"], cl["b"]):
        _ev(st, x, {"t": "end", "call": k, "why": res})
    _line(cfg, cl, res, dur)


def tick(cfg, now=None):
    """A long ring with no answer — missed; a silent page — the end; the limit of a call's length."""
    if not enabled(cfg):
        return 0
    now = now or time.time()
    mx, n = ccfg(cfg)["max_min"] * 60, 0
    with _L:
        for k, cl in list(_st(cfg)["calls"].items()):
            res = None
            if cl["st"] == "ring" and now - cl["t0"] > RING_S:
                res = "missed"
            elif cl["st"] == "live" and not cl.get("up") and now - cl["ta"] > CONNECT_S:
                res = "fail"
            elif cl["st"] == "live" and (now - cl["pa"] > DEAD_S or now - cl["pb"] > DEAD_S):
                res = "end"
            elif cl.get("up") and now - cl["up"] > mx:
                res = "end"
            elif cl["st"] == "ring" and now - cl["pa"] > DEAD_S:
                res = "cancel"
            if res:
                _end(cfg, k, res, now)
                n += 1
    return n


# ---------------------------------------------------------------- the relay
def _turn_key():
    import secret_store
    kid, _, tok = (secret_store.get(TURN_SERVICE, env=TURN_SERVICE) or "").partition(":")
    return (kid.strip(), tok.strip()) if kid.strip() and tok.strip() else None


def _fetch(kt):
    req = urllib.request.Request(f"https://rtc.live.cloudflare.com/v1/turn/keys/{urllib.parse.quote(kt[0])}/credentials/generate-ice-servers",
                                 data=json.dumps({"ttl": 21600}).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + kt[1], "Content-Type": "application/json", "Accept": "application/json",
                                          "User-Agent": "FLOKTRON-calls"})   # 0.92.2: the relay refuses a request with no program name (403)
    with urllib.request.urlopen(req, timeout=8) as f:  # nosec B310 — a fixed https address
        return json.loads(f.read().decode("utf-8"))


def ice(cfg):
    """What a phone is given to find the other one: the STUN addresses and, with `turn: cloudflare` and a key in the system
    store, a relay login for six hours (kept in memory for an hour). Never the key itself."""
    z, st = ccfg(cfg), _st(cfg)
    base = [{"urls": list(z["stun"])}] if z["stun"] else []
    if z["turn"] != "cloudflare":
        return base
    now = time.time()
    if st["ice"][1] and now - st["ice"][0] < 3600:
        return st["ice"][1]
    try:
        kt = _turn_key()
        if not kt:
            return base
        r = (FETCH or _fetch)(kt)
        v = r.get("iceServers")
        v = v if isinstance(v, list) else [v] if isinstance(v, dict) else []
        out = []
        for s in v:
            urls = s.get("urls")
            urls = [urls] if isinstance(urls, str) else list(urls or [])
            urls = [x for x in urls if isinstance(x, str) and not re.search(r":53(\?|$)", x)]      # browsers refuse port 53
            if urls:
                out.append({**{k: s[k] for k in ("username", "credential") if s.get(k)}, "urls": urls})
        if not out:
            return base
        st["ice"] = (now, out)
        return out
    except Exception:  # noqa: BLE001 — the relay is out of reach: the call still tries the direct way
        return base


_TURN_RX = re.compile(r"^turns?:", re.I)
_CAND_RX = re.compile(r"\btyp\s+(\S+)", re.I)
RELAY_CHECK_S = 120    # «is the relay there» for the ring on 📞 is asked in the background, this often


def _relay_set(cfg):
    z = ccfg(cfg)
    return z["turn"] == "cloudflare" and z["relay"]


def _turn_only(v):
    out = [dict(s, urls=[u for u in s["urls"] if _TURN_RX.match(u)]) for s in v if s.get("username") and s.get("credential")]
    return [s for s in out if s["urls"]]


def ice_pack(cfg):
    """1.1.7 — (servers, through the relay only, error). With a relay set a call is given the relay alone; when the relay
    does not answer — the direct way (both people are told), or, with `direct_ok: false`, no call: servers is None."""
    v = ice(cfg)
    if not _relay_set(cfg):
        return v, False, ""
    t = _turn_only(v)
    if t:
        return t, True, ""
    if ccfg(cfg)["direct_ok"]:
        return v, False, ""
    return None, True, tx(cfg)["no_relay"]


def _relay_refresh(cfg):
    st = _st(cfg)
    try:
        st["rel"]["v"] = bool(_turn_only(ice(cfg)))
    finally:
        st["rel"].update(t=time.time(), busy=False)


def relay_now(cfg):
    """Before a call, for the ring on 📞: True — a call will go through the relay, False — the relay is set but does not
    answer, None — no relay is set, or not known yet. The network is asked in the background only."""
    if not _relay_set(cfg):
        return None
    r = _st(cfg)["rel"]
    if time.time() - r["t"] > RELAY_CHECK_S and not r["busy"]:
        r["busy"] = True
        threading.Thread(target=_relay_refresh, args=(cfg,), daemon=True).start()
    return r["v"]


def _cand_ok(line):
    """An ICE candidate that may be passed on in a call through the relay: the empty one (the end of gathering) or `typ relay`."""
    line = (line or "").strip()
    if not line:
        return True
    m = _CAND_RX.search(line)
    return bool(m and m.group(1).lower() == "relay")


def _strip_sdp(sdp):
    """The SDP without the `a=candidate` lines that carry a direct address."""
    return "\n".join(ln for ln in sdp.split("\n") if not (ln.lower().startswith("a=candidate:") and not _cand_ok(ln[2:])))


# ---------------------------------------------------------------- «you are being called» for a closed page
def _notify(cfg, b):
    try:
        if TC.quiet(cfg, b):
            return "quiet"
        TC._wpush(cfg, b, "c", body=tx(cfg)["wp"], to="/m/chat?call=1")   # 1.1.4: the tap opens the page that has «Answer»
        TC.tg_call(cfg, b, "c")
    except Exception:  # noqa: BLE001  # nosec B110 — the invitation on an open page does not depend on the signal
        pass
    return "push"


# ---------------------------------------------------------------- actions
def start(cfg, pid, cid, dev, video=False):
    t, cv = tx(cfg), TC.conv(cfg, cid)
    if not TC.DEV_RX.match(str(dev or "")):
        return None, t["bad"]
    if not allowed(cfg, pid, cv):
        return None, t["not_here"]
    b, now, st = _other(pid, cv), time.time(), _st(cfg)
    video = bool(video) and ccfg(cfg)["video"]              # video: false — a video call goes as a voice call
    srv, rel, err = ice_pack(cfg)                           # 1.1.7 — the way of the call is chosen here, once
    if srv is None:
        return None, err
    with _L:
        tick(cfg, now)
        if busy(cfg, pid):
            return None, t["you_busy"]
        if busy(cfg, b):
            return None, t["peer_busy"].format(n=TC._name(cfg, b))
        if len(st["calls"]) >= MAX_CALLS:
            return None, t["too_many"]
        if not _rate(st, "s", pid, START_PER_MIN, now):
            return None, t["too_fast"]
        if not _rate(st, "r", b, RING_PER_MIN, now):
            return None, t["peer_rate"].format(n=TC._name(cfg, b))
        k = secrets.token_hex(8)
        st["calls"][k] = {"a": pid, "b": b, "cid": cv["id"], "st": "ring", "t0": now, "ta": 0, "up": 0, "adev": dev, "bdev": "", "pa": now, "pb": now, "v": video, "ns": 0, "rel": rel}
        _ev(st, b, {"t": "ring", "call": k, "from": TC._name(cfg, pid), "cid": cv["id"], "v": video, "dir": not rel})
        online = now - st["seen"].get(b, 0) < 15
    q = bool(TC.quiet(cfg, b))
    if not online:
        _notify(cfg, b)
    return {"call": k, "ice": srv, "relay": rel, "dir": not rel, "to": TC._name(cfg, b), "online": online, "quiet": q, "v": video}, ""


def sig(cfg, pid, k, kind, dev, data):
    t = tx(cfg)
    if not CALL_RX.match(str(k or "")) or not TC.DEV_RX.match(str(dev or "")):
        return None, t["bad"]
    with _L:
        cl = _st(cfg)["calls"].get(k)
        if not cl or pid not in (cl["a"], cl["b"]):
            return None, t["over"]
        side, peer = ("a" if pid == cl["a"] else "b"), _other(pid, cl)
        if side == "a" and dev != cl["adev"]:
            return None, t["other_dev_s"]
        if side == "b" and cl["bdev"] and dev != cl["bdev"]:
            return None, t["taken"]
        now = time.time()
        cl["ns"] += 1
        if cl["ns"] > MAX_SIG:
            _end(cfg, k, "end", now)
            return None, t["sig_many"]
        if kind == "accept":
            if side != "b" or cl["st"] != "ring":
                return None, t["over"]
            rel = bool(cl.get("rel"))                        # the way was chosen at the start and shown to both — it stays
            if rel:
                srv = _turn_only(ice(cfg))
                if not srv:
                    _end(cfg, k, "fail", now)
                    return None, t["no_relay"]
            else:
                srv = ice(cfg)
            cl.update(st="live", ta=now, bdev=dev, pb=now)
            _ev(_st(cfg), cl["a"], {"t": "accept", "call": k}, cl["adev"])
            _ev(_st(cfg), cl["b"], {"t": "taken", "call": k, "by": dev})
            return {"ice": srv, "relay": rel, "dir": not rel}, ""
        if kind == "decline":
            if side != "b" or cl["st"] != "ring":
                return None, t["over"]
            _end(cfg, k, "declined", now)
            return {}, ""
        if kind == "end":
            _end(cfg, k, "end", now)
            return {}, ""
        if kind == "up":
            if cl["st"] == "live" and not cl["up"]:
                cl["up"] = now
            return {}, ""
        if kind in SIG:
            if cl["st"] != "live":
                return None, t["not_yet"]
            if not isinstance(data, dict) or len(json.dumps(data)) > MAX_DATA:
                return None, t["bad"]
            if kind in ("offer", "answer") and (data.get("type") != kind or not isinstance(data.get("sdp"), str)):
                return None, t["bad"]
            if cl.get("rel"):                                # 1.1.7 — a direct address is not passed to the other person
                if kind == "ice":
                    if not isinstance(data.get("candidate"), str):
                        return None, t["bad"]
                    if not _cand_ok(data["candidate"]):
                        return {}, ""
                else:
                    data = dict(data, sdp=_strip_sdp(data["sdp"]))
            _ev(_st(cfg), peer, {"t": kind, "call": k, "data": data}, cl["bdev"] if peer == cl["b"] else cl["adev"])
            return {}, ""
    return None, t["bad"]


def poll(cfg, pid, after, dev):
    now, st = time.time(), _st(cfg)
    with _L:
        st["seen"][pid] = now
        for cl in st["calls"].values():                          # a person is in the call while their device keeps asking
            if pid == cl["a"] and dev == cl["adev"]:
                cl["pa"] = now
            if pid == cl["b"] and (dev == cl["bdev"] or not cl["bdev"]):
                cl["pb"] = now
        if after < 0:                                            # the page was opened anew (a reload) — its call is over
            for k, cl in list(st["calls"].items()):
                if (pid == cl["a"] and dev == cl["adev"]) or (pid == cl["b"] and dev == cl["bdev"]):
                    _end(cfg, k, "end", now)
        tick(cfg, now)
        ring = next(({"call": k, "from": TC._name(cfg, cl["a"]), "cid": cl["cid"], "v": bool(cl.get("v")), "dir": not cl.get("rel")}
                     for k, cl in st["calls"].items() if cl["b"] == pid and cl["st"] == "ring"), None)
        rl = relay_now(cfg)
        if after < 0:
            return {"n": st["seq"], "ev": [], "ring": ring, "rel": rl}
        ev = [{x: v for x, v in e.items() if x not in ("ts", "dev")} for e in st["ev"].get(pid, []) if e["n"] > after and (not e.get("dev") or e["dev"] == dev)]
        return {"n": st["seq"], "ev": ev, "ring": ring, "rel": rl}


def handle(h, cfg, u, method, path):
    """The paths /m/chat/call/… — called by team_chat.handle after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    pid = u["id"]
    if not ok_user(cfg, pid):
        return h._send(404, "not found", "text/plain")
    if not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    if method == "GET" and path == "/m/chat/call/poll":
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
        dev = q.get("dev") or ""
        if not TC.DEV_RX.match(dev):
            return J(400, {"ok": False})
        try:
            after = int(q.get("after") or -1)
        except ValueError:
            after = -1
        return J(200, {"ok": True, **poll(cfg, pid, after, dev)})
    if method != "POST":
        return h._send(403, "forbidden", "text/plain")
    try:
        n = int(h.headers.get("Content-Length") or 0)
        d = json.loads(h.rfile.read(n).decode("utf-8") or "{}") if 0 <= n <= 48000 else None
    except (ValueError, UnicodeDecodeError):
        d = None
    if not isinstance(d, dict):
        return h._send(400, "bad request", "text/plain")
    if path == "/m/chat/call/start":
        r, err = start(cfg, pid, str(d.get("id") or ""), str(d.get("dev") or ""), d.get("v") is True)
    elif path == "/m/chat/call/sig":
        r, err = sig(cfg, pid, str(d.get("call") or ""), str(d.get("t") or ""), str(d.get("dev") or ""), d.get("data"))
    else:
        return h._send(404, "not found", "text/plain")
    return J(200 if r is not None else 400, {"ok": r is not None, "err": err, **(r or {})})


# ---------------------------------------------------------------- the page
def button(cfg, u, cv):
    """The 📞 button for the top line of a private conversation ("" when calls are not for this conversation)."""
    if not allowed(cfg, u["id"], cv):
        return ""
    return f'<button id="fcb" class="clb" title="{TC.escape(tx(cfg)["b_call"], True)}">📞</button>'


def js(cfg, u, cv=None):
    """The script for the pages of the team chat and the page of tasks: listens for «you are being called», draws the call
    window; in a private conversation — wires 📞 and adds 📹. "" for a person who has no calls."""
    if not ok_user(cfg, u["id"]):
        return ""
    t, here = tx(cfg), bool(cv) and allowed(cfg, u["id"], cv)
    a = TC._js
    return "(function(U,ME,CID,NAME,VID,L){" + _JS + "})(%s,%s,%s,%s,%s,%s);" % (
        a(u["key"]), a(u["id"]), a(cv["id"] if here else ""), a(TC.title_for(cfg, cv, u["id"]) if here else ""), "true" if ccfg(cfg)["video"] else "false",
        a(t["js"]))


_JS = r"""if(window.fkCall)return;var OK=!!(window.RTCPeerConnection&&navigator.mediaDevices&&navigator.mediaDevices.getUserMedia);
var DEV=(function(){var d='';try{d=sessionStorage.getItem('fkcdev')||''}catch(e){}if(!/^[0-9a-f]{16}$/.test(d)){d=Array.prototype.map.call(crypto.getRandomValues(new Uint8Array(8)),function(x){return('0'+x.toString(16)).slice(-2)}).join('');try{sessionStorage.setItem('fkcdev',d)}catch(e){}}return d})();
var N=-1,S=null,DIS={},tm=0,ti=0,AC=null,rg=0,SP=null,SPK=false;try{SPK=localStorage.getItem('fkcspk')==='1'}catch(e){}
function diag(){}
function post(p,d){d.dev=DEV;return fetch(p,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Floktron-Key':U},body:JSON.stringify(d)}).then(function(r){return r.json()})}
function sig(k,t,data){return post('/m/chat/call/sig',{call:k,t:t,data:data||null}).catch(function(){return {ok:false,err:L.offline}})}
var box=null;function $(i){return document.getElementById(i)}
function mk(){if(box)return box;box=document.createElement('div');box.id='fc';
box.setAttribute('style','position:fixed;left:0;top:0;right:0;bottom:0;z-index:999;background:rgba(26,54,93,.97);color:#fff;display:none;flex-direction:column;align-items:center;justify-content:center;gap:12px;text-align:center;padding:24px;box-sizing:border-box');
box.innerHTML='<div id="fci" style="font-size:56px;line-height:1">📞</div><div id="fcw" style="font-size:15px;opacity:.85"></div><div id="fcn" style="font-size:24px;font-weight:700"></div><div id="fcs" style="font-size:16px;opacity:.9;max-width:360px"></div><div id="fcd" role="status" style="display:none;border-radius:10px;padding:8px 12px;font-size:14px;line-height:1.35;max-width:360px;text-align:left"></div><div id="fct" style="font-size:30px;font-weight:700;letter-spacing:.04em;min-height:36px"></div><div id="fcb2" style="display:flex;gap:14px;flex-wrap:wrap;justify-content:center;margin-top:10px"></div><div id="fch" style="font-size:12px;opacity:.7;max-width:340px;margin-top:14px"></div><audio id="fca" autoplay playsinline></audio><video id="fcr" autoplay playsinline muted style="display:none;position:absolute;left:0;top:0;width:100%;height:100%;object-fit:cover;z-index:-1;background:#000"></video><video id="fcl" autoplay playsinline muted style="display:none;position:absolute;right:12px;top:calc(12px + env(safe-area-inset-top));width:96px;height:128px;object-fit:cover;border-radius:12px;border:2px solid #fff;transform:scaleX(-1);background:#000"></video>';
document.body.appendChild(box);$('fch').textContent=L.note;['loadeddata','playing','resize'].forEach(function(ev){$('fcr').addEventListener(ev,function(){if(S)vOn(true)})});box.addEventListener('click',function(e){if(e.target!==box&&e.target.id!=='fcr')return;if(!S||S.st!=='live'||$('fcr').style.display!=='block')return;HID=HID?0:1;hid();if(!HID)hide4()});return box}
var REL=null;function mark(){['fcb','fcv'].forEach(function(i){var e=$(i);if(!e)return;e.style.boxShadow=REL===true?'0 0 0 3px #4A9928':REL===false?'0 0 0 3px #fbbf24':'';var t=e.getAttribute('data-t0');if(t===null){t=e.title||'';e.setAttribute('data-t0',t)}e.title=t+(REL===true?' · '+L.rel_t:REL===false?' · '+L.dir_t:'')})}
function dirW(){var d=box&&$('fcd');if(!d)return;var m=S?(S.dir?'d':S.rel?'r':''):'',lv=!!(S&&S.st==='live');d.textContent=m==='d'?(lv?L.dir_s:L.dir):m==='r'?(lv?L.rel_s:L.rel):'';d.style.display=m?'block':'none';d.style.order=lv?'99':'';d.style.fontSize=lv?'12px':'14px';d.style.padding=lv?'4px 12px':'8px 12px';d.style.borderRadius=lv?'999px':'10px';d.style.opacity=lv?'.92':'1';d.style.marginTop=lv?'6px':'';d.style.background=m==='d'?'#fbbf24':'#4A9928';d.style.color=m==='d'?'#1f2937':'#fff';d.style.textShadow='none';box.style.boxShadow=m?'inset 0 0 0 '+(lv?2:4)+'px '+(m==='d'?'#fbbf24':'#4A9928'):''}
function show(w,n,s){mk();dirW();$('fcw').textContent=w||'';$('fcn').textContent=n||'';$('fcs').textContent=s||'';box.style.display='flex'}
function st(s){if(box){$('fcs').textContent=s;dirW()}}
function bsz(e,sm){var c=$('fcb2').getAttribute('data-sm')==='1';e.style.border='0';e.style.borderRadius='999px';e.style.minWidth=(c?'64':sm?'96':'120')+'px';e.style.minHeight=(c?'40':sm?'48':'56')+'px';e.style.padding='0 '+(c?'10':sm?'14':'22')+'px';e.style.fontSize=(c?'13':sm?'15':'18')+'px';e.style.fontWeight='700';e.style.color='#fff'}
function btns(L){mk();var b=$('fcb2');b.textContent='';L.forEach(function(x){var e=document.createElement('button');e.textContent=x[0];
e.style.background=x[1];bsz(e,L.length>3||$('fcb2').getAttribute('data-sm')==='1');e.onclick=x[2];b.appendChild(e)})}
function unlock(){if(S&&S.noac)return;try{if(!AC){var C=window.AudioContext||window.webkitAudioContext;if(C)AC=new C()}if(AC&&AC.state==='suspended')AC.resume()}catch(e){}}
document.addEventListener('touchstart',unlock,{passive:true});document.addEventListener('click',unlock);
function beep(f1,f2,d){try{if(!AC||AC.state!=='running')return;var t=AC.currentTime,g=AC.createGain();g.gain.value=.0001;g.connect(AC.destination);
[f1,f2].forEach(function(f){if(!f)return;var o=AC.createOscillator();o.frequency.value=f;o.connect(g);o.start(t);o.stop(t+d)});
g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(.25,t+.03);g.gain.setValueAtTime(.25,t+d-.05);g.gain.exponentialRampToValueAtTime(.0001,t+d)}catch(e){}}
function ring(inc){stopRing();var f=function(){if(inc){beep(523,659,.35);setTimeout(function(){beep(523,659,.35)},450);try{navigator.vibrate&&navigator.vibrate([400,150,400])}catch(e){}}else beep(425,0,1)};f();rg=setInterval(f,inc?2000:4000)}
function stopRing(){clearInterval(rg);rg=0;try{navigator.vibrate&&navigator.vibrate(0)}catch(e){}}
function mm(s){return Math.floor(s/60)+':'+('0'+(s%60)).slice(-2)}
function micErr(e){var n=(e&&e.name)||'';return n==='NotAllowedError'||n==='SecurityError'?L.e_perm:n==='NotFoundError'?L.e_none:n==='NotReadableError'?L.e_busy:n==='Timeout'?L.e_timeout:L.e_mic}
var MT=0,WL=null;function noAC(){if(S)S.noac=1;stopRing();try{AC&&AC.close()}catch(e){}AC=null}
/* litso-v1 */function vOn(on){mk();var r=$('fcr'),l=$('fcl');r.style.display=on&&S&&S.rs&&S.rs.getVideoTracks().some(function(t){return t.readyState==='live'&&(!t.muted||r.videoWidth>0)})?'block':'none';var lv=on&&S&&S.ms&&S.ms.getVideoTracks()[0];l.style.display=lv&&lv.enabled?'block':'none';if(lv&&l.srcObject!==S.ms){l.srcObject=S.ms;var q=l.play();q&&q.catch&&q.catch(function(){})}box.style.background=r.style.display==='block'?'rgba(0,0,0,.35)':'rgba(26,54,93,.97)';var on2=r.style.display==='block',cmp=on2||!!(S&&S.v&&S.st==='live');if(!on2)HID=0;$('fci').style.display=cmp?'none':'';var hh=$('fch');hh.style.display=on2?'none':'';hh.textContent=cmp&&!on2?(L.peer_nocam||''):L.note;$('fcw').style.display=cmp?'none':'';box.style.justifyContent=cmp?'flex-end':'center';box.style.gap=cmp?'6px':'12px';box.style.padding=cmp?'12px 12px calc(14px + env(safe-area-inset-bottom))':'24px';box.style.textShadow=on2?'0 1px 3px #000':'';box.style.background=on2?'linear-gradient(to bottom,rgba(0,0,0,0) 62%,rgba(0,0,0,.55))':cmp?'rgba(10,18,32,.96)':'rgba(26,54,93,.97)';$('fcn').style.fontSize=cmp?'16px':'24px';$('fcs').style.fontSize=cmp?'13px':'16px';$('fct').style.fontSize=cmp?'15px':'30px';$('fct').style.minHeight=cmp?'0':'36px';$('fcb2').style.marginTop=cmp?'4px':'10px';$('fcb2').setAttribute('data-sm',cmp?'1':'');var bb=$('fcb2').children;for(var k=0;k<bb.length;k++)bsz(bb[k],bb.length>3);if(on2&&S&&S.st==='live'&&!HID&&!HT)hide4();if(!on2){clearTimeout(HT);HT=0}hid()}
var HID=0,HT=0;function hide4(){clearTimeout(HT);HT=setTimeout(function(){if(S&&S.st==='live'&&$('fcr').style.display==='block'){HID=1;hid()}},4000)}function hid(){var x=HID?'hidden':'';['fcn','fcs','fct','fcb2','fch'].forEach(function(k){var e=$(k);if(e)e.style.visibility=x})}
var VC={facingMode:'user',width:{ideal:640},height:{ideal:480},frameRate:{ideal:20,max:24}};
function mic(v){try{if(navigator.audioSession)navigator.audioSession.type='play-and-record'}catch(e){}var t0=Date.now();return new Promise(function(ok,no){var done=0;setTimeout(function(){if(!done&&S&&S.st==='mic')st(L.perm_ask)},3500);var to=setTimeout(function(){if(done)return;done=1;var e={name:'Timeout'};diag('mic'+MT,e,Date.now()-t0);no(e)},v?25000:12000);MT++;var AU=MT>1?true:{echoCancellation:true,noiseSuppression:true,autoGainControl:true};(v?navigator.mediaDevices.getUserMedia({audio:AU,video:VC}).catch(function(e){diag('cam',e,Date.now()-t0);if(S)S.nocam=1;return navigator.mediaDevices.getUserMedia({audio:AU,video:false})}):navigator.mediaDevices.getUserMedia({audio:AU,video:false})).then(function(ms){if(done){ms.getTracks().forEach(function(x){x.stop()});return}done=1;clearTimeout(to);if(Date.now()-t0>4000)diag('mic-slow','',Date.now()-t0);ok(ms)},function(e){if(done)return;done=1;clearTimeout(to);diag('mic'+MT,e,Date.now()-t0);no(e)})})}
function fin(t,k){var s=S;S=null;dirW();MT=0;stopRing();clearInterval(ti);ti=0;if(s){if(k)DIS[k]=1;if(s.call)DIS[s.call]=1;try{s.pc&&s.pc.close()}catch(e){}try{s.ms&&s.ms.getTracks().forEach(function(x){x.stop()})}catch(e){}}
try{var a=$('fca');if(a){a.pause();a.srcObject=null;a.muted=false}}catch(e){}spOff();try{['fcr','fcl'].forEach(function(i){var x=$(i);if(x){x.pause();x.srcObject=null;x.style.display='none'}});if(box){HID=0;clearTimeout(HT);HT=0;hid();box.style.background='rgba(26,54,93,.97)';box.style.justifyContent='center';box.style.gap='12px';box.style.padding='24px';box.style.textShadow='';$('fcn').style.fontSize='24px';$('fcs').style.fontSize='16px';$('fct').style.fontSize='30px';$('fct').style.minHeight='36px';$('fcb2').style.marginTop='10px';$('fcb2').setAttribute('data-sm','');var bb=$('fcb2').children;for(var k=0;k<bb.length;k++)bsz(bb[k],bb.length>3);$('fci').style.display=$('fch').style.display=$('fcw').style.display='';$('fch').textContent=L.note}}catch(e){}try{WL&&WL.release()}catch(e){}WL=null;
if(box){st(t||L.ended);$('fct').textContent='';btns([]);setTimeout(function(){if(!S&&box)box.style.display='none'},2600)}sched(5000)}
function hang(){var s=S;if(!s)return;if(s.call)sig(s.call,s.role==='b'&&s.st==='ringing'?'decline':'end');fin(s.role==='b'&&s.st==='ringing'?L.you_declined:L.ended)}
function newPc(){S.tc=Date.now();var pc=new RTCPeerConnection(S.rel?{iceServers:S.ice||[],iceTransportPolicy:'relay'}:{iceServers:S.ice||[]}),k=S.call;
pc.onicecandidate=function(e){if(e.candidate&&S&&S.call===k)sig(k,'ice',{candidate:e.candidate.candidate,sdpMid:e.candidate.sdpMid,sdpMLineIndex:e.candidate.sdpMLineIndex})};
pc.ontrack=function(e){var a=$('fca');a.srcObject=(e.streams&&e.streams[0])||new MediaStream([e.track]);S.rs=a.srcObject;var p=a.play();if(SPK||S.v)spOn();if(e.track.kind==='video'){var r=$('fcr');r.srcObject=S.rs;var q=r.play();q&&q.catch&&q.catch(function(){});vOn(true);e.track.onunmute=function(){vOn(true)};e.track.onmute=function(){vOn(true)}}if(p&&p.catch)p.catch(function(){btns([[L.sound,'#4A9928',function(){a.play();live()}],[L.end,'#dc2626',hang]])})};
pc.onconnectionstatechange=function(){if(S&&S.pc===pc&&pc.connectionState==='connected'&&S.st!=='live')up()};pc.oniceconnectionstatechange=function(){if(!S||S.pc!==pc)return;var x=pc.iceConnectionState;
if(x==='connected'||x==='completed'){if(S.st!=='live')up()}
else if(x==='disconnected'){if(S.st==='live')st(L.breaking)}
else if(x==='failed'){diag('ice','failed',Date.now()-(S.tc||Date.now()));var nr=S.rel;sig(k,'end');fin(nr?L.no_relay_c:L.no_direct)}};
S.ms.getTracks().forEach(function(t){var sn=pc.addTrack(t,S.ms);if(t.kind==='video')try{var pr=sn.getParameters();if(!pr.encodings||!pr.encodings.length)pr.encodings=[{}];pr.encodings[0].maxBitrate=600000;sn.setParameters(pr).catch(function(){})}catch(e){}});return pc}
function up(){S.st='live';S.t0=Date.now();stopRing();sig(S.call,'up');$('fcw').textContent=S.v?L.vcall:L.call_t;st(S.v&&S.nocam?L.talk_nocam:L.talk);live();if(S.v){vOn(true);try{navigator.wakeLock&&navigator.wakeLock.request('screen').then(function(w){WL=w},function(){})}catch(e){}}clearInterval(ti);ti=setInterval(function(){if(S&&S.st==='live')$('fct').textContent=mm(Math.round((Date.now()-S.t0)/1000))},1000)}
function spOn(){if(SP||!S||!S.rs)return;try{var C=window.AudioContext||window.webkitAudioContext;var x=new C(),src=x.createMediaStreamSource(S.rs);src.connect(x.destination);if(x.state==='suspended')x.resume();SP={x:x,s:src};$('fca').muted=true}catch(e){SP=null;diag('spk',e)}}
function spOff(){if(!SP)return;try{SP.s.disconnect();SP.x.close()}catch(e){}SP=null;try{$('fca').muted=false}catch(e){}}
function spk(){if(S&&S.v){if(SP)spOff();else spOn();live();return}SPK=!SPK;try{localStorage.setItem('fkcspk',SPK?'1':'0')}catch(e){}if(SPK)spOn();else spOff();live()}
function flip(){if(!S||!S.pc||S.fl)return;S.fl=1;var k=S.call,old=S.ms.getVideoTracks()[0],fm=S.fm==='environment'?'user':'environment';try{old&&old.stop()}catch(e){}navigator.mediaDevices.getUserMedia({video:{facingMode:fm,width:VC.width,height:VC.height,frameRate:VC.frameRate},audio:false}).then(function(ns){var nt=ns.getVideoTracks()[0];if(!S||S.call!==k){nt.stop();return}var sn=S.pc.getSenders().filter(function(x){return x.track&&x.track.kind==='video'||x.track===old})[0];if(old)S.ms.removeTrack(old);S.ms.addTrack(nt);S.fm=fm;$('fcl').style.transform=fm==='user'?'scaleX(-1)':'none';$('fcl').srcObject=null;vOn(true);S.fl=0;live();return sn&&sn.replaceTrack(nt)}).catch(function(e){diag('flip',e);if(S){S.fl=0;st(L.flip_fail)}})}
function live(){var m=S&&S.ms&&S.ms.getAudioTracks()[0],cam=S&&S.v&&S.ms&&S.ms.getVideoTracks()[0];btns([[m&&!m.enabled?L.mic_on_b:L.mic_off_b,'#717171',function(){if(m){m.enabled=!m.enabled;st(m.enabled?L.talk:L.mic_muted);live()}}]].concat(cam?[[cam.enabled?L.cam_off_b:L.cam_on_b,'#717171',function(){cam.enabled=!cam.enabled;vOn(true);live()}],[L.flip,'#717171',flip]]:[]).concat([[(SPK||(S&&S.v&&SP))?L.ear:L.loud,'#1A365D',spk],[L.end,'#dc2626',hang]]))}
function addIce(c){if(S.pc&&S.pc.remoteDescription&&S.pc.remoteDescription.type)S.pc.addIceCandidate(c).catch(function(){});else S.rq.push(c)}
function flush(){var q=S.rq;S.rq=[];q.forEach(function(c){S.pc.addIceCandidate(c).catch(function(){})})}
function onOffer(d){var pc=S.pc;pc.setRemoteDescription(d).then(function(){flush();return pc.createAnswer()}).then(function(a){return pc.setLocalDescription(a)}).then(function(){if(S&&S.pc===pc)sig(S.call,'answer',{type:'answer',sdp:pc.localDescription.sdp})}).catch(function(){if(S){sig(S.call,'end');fin(L.no_conn)}})}
function call(cid,name,v){if(S){return}if(!OK){alert(L.no_browser);return}if(REL===false&&!confirm(L.dir_q))return;unlock();
S={role:'a',st:'mic',cid:cid,name:name,rq:[],v:!!v};show(v?L.vcall:L.calling,name,v?L.cam_wait:L.mic_wait);btns([[L.cancel,'#dc2626',hang]]);
mic(v).then(function(ms){if(!S){ms.getTracks().forEach(function(x){x.stop()});return null}S.ms=ms;if(v)vOn(true);return post('/m/chat/call/start',{id:cid,v:!!v})})
.then(function(r){if(!r||!S)return;if(!r.ok){fin(r.err||L.failed);return}S.call=r.call;S.ice=r.ice;S.rel=!!r.relay;S.dir=!!r.dir;S.st='calling';
st(r.quiet?L.wait_quiet:r.online?L.wait:L.wait_off);ring(false);sched(800)})
.catch(function(e){fin(S&&!S.ms?micErr(e):L.offline)})}
function incoming(x){if(S||DIS[x.call])return;S={role:'b',st:'ringing',call:x.call,cid:x.cid,name:x.from,rq:[],v:!!x.v,dir:!!x.dir,rel:x.dir===false};show(x.v?L.in_vcall:L.in_call,x.from,'');
btns(x.v?[[L.ans_v,'#4A9928',function(){answer(true)}],[L.ans_a,'#1A365D',function(){answer(false)}],[L.decline,'#dc2626',hang]]:[[L.ans,'#4A9928',function(){answer(false)}],[L.decline,'#dc2626',hang]]);ring(true);sched(800)}
function answer(wv){if(!S||S.st!=='ringing')return;wv=wv===true;S.wv=wv;noAC();S.st='mic';st(wv?L.cam_wait:L.mic_wait);btns([[L.end,'#dc2626',hang]]);var k=S.call;
mic(wv).then(function(ms){if(!S||S.call!==k){ms.getTracks().forEach(function(x){x.stop()});return null}S.ms=ms;return sig(k,'accept')})
.then(function(r){if(!r||!S||S.call!==k)return;if(!r.ok){fin(r.err||L.over);return}S.ice=r.ice;S.rel=!!r.relay;S.dir=!!r.dir;S.st='connecting';st(L.connecting);S.pc=newPc();if(S.po){var o=S.po;S.po=null;onOffer(o)}})
.catch(function(e){var s=S;if(!s||s.call!==k)return;if(!s.ms){s.st='ringing';st(micErr(e));btns([[L.retry,'#4A9928',function(){answer(wv)}],[L.decline,'#dc2626',hang]]);return}sig(k,'end');fin(L.offline)})}
function on(e){if(e.t==='ring'){incoming(e);return}if(!S||S.call!==e.call){return}
if(e.t==='end'){fin(e.why==='declined'?L.declined:e.why==='missed'?(S.role==='a'?L.no_answer:L.missed):e.why==='ok'?L.ended:e.why==='cancel'?(S.role==='b'?L.cancelled:L.ended):L.not_conn);return}
if(e.t==='taken'){if(S.role==='b'&&S.st==='ringing'&&e.by!==DEV)fin(L.other_dev);return}
if(e.t==='accept'&&S.role==='a'){S.st='connecting';noAC();st(L.connecting);S.pc=newPc();var pc=S.pc;
pc.createOffer(S.v?{offerToReceiveAudio:true,offerToReceiveVideo:true}:{offerToReceiveAudio:true}).then(function(o){return pc.setLocalDescription(o)}).then(function(){if(S&&S.pc===pc)sig(S.call,'offer',{type:'offer',sdp:pc.localDescription.sdp})}).catch(function(){if(S){sig(S.call,'end');fin(L.no_conn)}});return}
if(e.t==='offer'&&S.role==='b'){if(S.pc)onOffer(e.data);else S.po=e.data;return}
if(e.t==='answer'&&S.role==='a'&&S.pc){var p2=S.pc;p2.setRemoteDescription(e.data).then(function(){if(S&&S.pc===p2)flush()}).catch(function(){});return}
if(e.t==='ice'){addIce(e.data)}}
function sched(ms){clearTimeout(tm);tm=setTimeout(poll,ms)}
function poll(){if(document.hidden&&!S){sched(6000);return}
fetch('/m/chat/call/poll?after='+N+'&dev='+DEV,{cache:'no-store',credentials:'same-origin',headers:{'X-Floktron-Key':U}}).then(function(r){return r.ok?r.json():null}).then(function(r){
if(r&&r.ok){if(REL!==r.rel){REL=r.rel;mark()}if(N>=0)r.ev.forEach(function(e){try{on(e)}catch(x){}});N=r.n;if(r.ring&&!S)incoming(r.ring)}sched(S?(S.st==='live'?4000:1000):6000)}).catch(function(){sched(S?2000:10000)})}
document.addEventListener('visibilitychange',function(){if(!document.hidden)sched(100)});
window.fkCall={ver:'1.4',call:call,dev:DEV,busy:function(){return !!S}};sched(300);
var b=CID&&document.getElementById('fcb');if(b){if(!OK)b.style.display='none';else{b.onclick=function(){call(CID,NAME,false)};if(VID){var b2=b.cloneNode(false);b2.id='fcv';b2.title=L.vcall;b2.textContent='📹';b2.style.marginLeft='6px';b.parentNode.insertBefore(b2,b.nextSibling);b2.onclick=function(){call(CID,NAME,true)}}mark()}}
/* 1.0.8: came from the team week by 📞 — ask once, then call */if(b&&OK&&location.hash==='#call'){try{history.replaceState(null,'',location.pathname+location.search)}catch(e){}setTimeout(function(){if(confirm('📞 '+(L.call_t||'Call')+': '+NAME+'?'))call(CID,NAME,false)},300)}"""


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = C.load_cfg(argv[argv.index("--config") + 1] if "--config" in argv else None)
    z = ccfg(cfg)
    print(f"FLOKTRON calls · on: {enabled(cfg)} · video: {z['video']} · relay: {z['turn'] or 'none'} · relay key in the system store: {'yes' if _turn_key() else 'no'}"
          f" · through the relay only: {'yes' if _relay_set(cfg) else 'no'}")
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
