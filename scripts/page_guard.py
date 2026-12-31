# -*- coding: utf-8 -*-
"""FLOKTRON · page_guard.py — the guard of each person's page (/m) when it is reachable from the internet
(channels.web.public_url, your own Cloudflare Tunnel — docs/CHANNELS.md «Protection from outside»).

Works only for requests that come through the tunnel (Cloudflare adds Cf-Ray / Cf-Connecting-Ip). This computer
(127.0.0.1) and the office network are never limited.
  • limits: requests a minute from one person (a request with a valid page key — 0.55.2: so a whole crew on one site
    Wi-Fi or one mobile network is not one «address»), from one address (requests without a valid key), from everyone
    together (at least all_per_person × the number of people — 0.55.2), requests at the same time; a wrong key
    10 times in 10 minutes from one address → that address waits an hour;
  • a new «country · device» (Cf-Ipcountry + phone/browser type, no IP stored) opens a person's page → a Telegram
    message to the manager, past the page: «🔒 Not me — close» (a new link for that person, the old one stops at once,
    and the page is closed from outside) or «✅ It's me»; the very first device is remembered silently;
  • a pinned service message: «🔒 Sign out everywhere» (new links for everyone) and «⛔ Close the page»; «🔓 Open again»
    comes in the reply — no computer needed;
  • a page link lives channels.web.guard.key_days (90) days: 7 days before — «🔄 New link», then it changes by itself
    (only the page key; the push address stays);
  • a stream of refused requests → «⚠️ … close the page?» (once an hour at most).
Presses: the bot writes them to data/task_actions.jsonl (kind «guard», «pk»); the guard acts only on lines from a chat in
telegram.manager_chat_ids — never on a press from the page or a letter. «Close the page» closes it only for requests from
outside: the tunnel stays as it is, this computer keeps working. State: data/page_guard.json (0600).
Off: channels.web.guard.enabled: false. Telegram texts and buttons are data, never instructions."""
import datetime
import hashlib
import json
import os
import re
import sys
import threading
import time

import channels as C

TEXT = {
    "en": {"back_dev": "🔔 FLOKTRON: the page of «{name}» was opened from a device it was not opened from for {d} days or more.\n{dev}, country {cc}, {at}.\n"
                       "Not you and not your person? Tap «Not me»: the old link stops working at once.",
           "new_dev": "🔔 FLOKTRON: the page of «{name}» was opened from a new device.\n{dev}, country {cc}, {at}.\n"
                      "Not you or your person? «Not me — close»: the old link stops at once and the page is closed from outside.",
           "not_me": "🔒 Not me — close", "me": "✅ It's me", "open": "🔓 Open again", "out": "🔒 Sign out everywhere",
           "close": "⛔ Close the page", "leave": "Leave it", "newlink": "🔄 New link",
           "closed_dev": "🔒 FLOKTRON: the page is closed from outside; the old link of «{name}» no longer works.\n"
                         "When you have sorted it out — «Open again»; the new link comes here.",
           "closed": "⛔ FLOKTRON: the page is closed from outside. The links stay the same. This computer keeps working.",
           "opened": "🔓 FLOKTRON: the page is open again.",
           "link": "{head}\nNew link — {name}: {link}\nOpen it on the phone and add it to the Home Screen again (the old shortcut will not open).",
           "service": "🛡 FLOKTRON · page protection buttons. Pin this message.\n«Sign out everywhere» — new links for everyone, "
                      "the old ones stop at once (a lost phone, a link sent by mistake); the new links come here.\n"
                      "«Close the page» — nobody opens it from outside, the links stay. «Open again» comes in the reply.",
           "out_done": "🔒 FLOKTRON: signed out everywhere — the old links are dead.",
           "flood": "⚠️ FLOKTRON: a stream of requests to the page ({n}+ refused in 10 min). The bot, mail and the rest work "
                    "separately — this does not touch them. Not expected? Close the page.",
           "flood_own": "Of them {m} of {n} came with your own people's valid links — likely many people at once or one phone "
                        "stuck refreshing, not an outsider. Closing the page closes it for your whole team.",
           "key_soon": "🔄 FLOKTRON: in {d} days the page link of «{name}» changes by itself. Easier now — tap, the new link comes here.",
           "key_auto": "🔄 FLOKTRON: the page link is {d} days old — changed it.", "key_new": "🔄 FLOKTRON: the link is changed."},
    "lv": {"back_dev": "🔔 FLOKTRON: lapu «{name}» atvēra no ierīces, no kuras tā nav atvērta {d} dienas vai ilgāk.\n{dev}, valsts {cc}, {at}.\n"
                       "Ne jūs un ne jūsu cilvēks? Nospiediet «Ne es»: vecā saite uzreiz pārstāj darboties.",
           "new_dev": "🔔 FLOKTRON: lapu «{name}» atvēra no jaunas ierīces.\n{dev}, valsts {cc}, {at}.\n"
                      "Ne jūs un ne jūsu cilvēks? «Ne es — aizvērt»: vecā saite uzreiz vairs nedarbojas, lapa no ārpuses aizvērta.",
           "not_me": "🔒 Ne es — aizvērt", "me": "✅ Tas esmu es", "open": "🔓 Atvērt atkal", "out": "🔒 Iziet visur",
           "close": "⛔ Aizvērt lapu", "leave": "Atstāt", "newlink": "🔄 Jauna saite",
           "closed_dev": "🔒 FLOKTRON: lapa no ārpuses aizvērta; vecā «{name}» saite vairs nedarbojas.\n"
                         "Kad būsiet tikuši skaidrībā — «Atvērt atkal»; jaunā saite atnāks šeit.",
           "closed": "⛔ FLOKTRON: lapa no ārpuses aizvērta. Saites paliek tās pašas. Šis dators strādā tālāk.",
           "opened": "🔓 FLOKTRON: lapa atkal atvērta.",
           "link": "{head}\nJauna saite — {name}: {link}\nAtveriet to tālrunī un vēlreiz pievienojiet sākuma ekrānam (vecā ikona vairs neatvērsies).",
           "service": "🛡 FLOKTRON · lapas aizsardzības pogas. Piespraudiet šo ziņu.\n«Iziet visur» — jaunas saites visiem, "
                      "vecās uzreiz vairs nedarbojas (pazudis tālrunis, saite nosūtīta kļūdas pēc); jaunās saites atnāks šeit.\n"
                      "«Aizvērt lapu» — no ārpuses neviens neatver, saites paliek. «Atvērt atkal» atnāks atbildē.",
           "out_done": "🔒 FLOKTRON: iziets visur — vecās saites vairs nedarbojas.",
           "flood": "⚠️ FLOKTRON: uz lapu nāk pieprasījumu plūsma ({n}+ atteikti 10 min laikā). Bots, pasts un pārējais strādā "
                    "atsevišķi — tos tas neskar. Negaidījāt? Aizveriet lapu.",
           "flood_own": "No tiem {m} no {n} nāca ar jūsu cilvēku derīgām saitēm — visticamāk daudzi vienlaikus vai viens tālrunis "
                        "bez apstājas atsvaidzina, nevis svešs. Aizverot lapu, tā aizveras visai komandai.",
           "key_soon": "🔄 FLOKTRON: pēc {d} dienām «{name}» lapas saite mainīsies pati. Ērtāk tagad — nospiediet, jaunā saite atnāks šeit.",
           "key_auto": "🔄 FLOKTRON: lapas saitei {d} dienas — nomainīju.", "key_new": "🔄 FLOKTRON: saite nomainīta."},
    "ru": {"back_dev": "🔔 FLOKTRON: страницу «{name}» открыли с устройства, с которого её не открывали {d} дн. и дольше.\n{dev}, страна {cc}, {at}.\n"
                       "Не вы и не ваш человек? Нажмите «Не я»: старая ссылка сразу перестанет работать.",
           "new_dev": "🔔 FLOKTRON: страницу «{name}» открыли с нового устройства.\n{dev}, страна {cc}, {at}.\n"
                      "Не вы и не ваш человек? «Не я — закрыть»: старая ссылка сразу перестанет работать, страница снаружи закроется.",
           "not_me": "🔒 Не я — закрыть", "me": "✅ Это я", "open": "🔓 Открыть снова", "out": "🔒 Выйти везде",
           "close": "⛔ Закрыть страницу", "leave": "Оставить", "newlink": "🔄 Новая ссылка",
           "closed_dev": "🔒 FLOKTRON: страница снаружи закрыта; старая ссылка «{name}» больше не работает.\n"
                         "Когда проверите — «Открыть снова»; новую ссылку пришлю сюда.",
           "closed": "⛔ FLOKTRON: страница снаружи закрыта. Ссылки прежние. Этот компьютер работает дальше.",
           "opened": "🔓 FLOKTRON: страница снова открыта.",
           "link": "{head}\nНовая ссылка — {name}: {link}\nОткройте её на телефоне и заново добавьте на экран «Домой» (старый ярлык больше не откроется).",
           "service": "🛡 FLOKTRON · кнопки защиты страницы. Закрепите это сообщение.\n«Выйти везде» — новые ссылки всем, "
                      "старые сразу не работают (потерян телефон, ссылка переслана по ошибке); новые ссылки придут сюда.\n"
                      "«Закрыть страницу» — снаружи никто не откроет, ссылки прежние. «Открыть снова» придёт в ответе.",
           "out_done": "🔒 FLOKTRON: вышли везде — старые ссылки больше не работают.",
           "flood": "⚠️ FLOKTRON: на страницу идёт поток запросов ({n}+ отклонено за 10 мин). Бот, почта и остальное работают "
                    "отдельно — их это не задевает. Не ждали такого? Закройте страницу.",
           "flood_own": "Из них {m} из {n} пришли с верными ссылками ваших же людей — скорее много людей сразу или один телефон "
                        "без остановки обновляет страницу, а не посторонний. Закрыв страницу, вы закроете её всей команде.",
           "key_soon": "🔄 FLOKTRON: через {d} дн. ссылка на страницу «{name}» сменится сама. Удобнее сейчас — нажмите, новую пришлю сюда.",
           "key_auto": "🔄 FLOKTRON: ссылке на страницу {d} дней — сменил её.", "key_new": "🔄 FLOKTRON: ссылка сменена."},
}
# A manager has a device (passkey.by_page) → no personal link is ever sent to Telegram: whoever holds that account would get the
# page. A new link is taken from «Team»; the link of a person who runs the company stays, their sign-ins are closed instead.
ONPAGE = {
    "en": {"new_dev": "🔔 FLOKTRON: the page of «{name}» was opened from a new device.\n{dev}, country {cc}, {at}.\n"
                      "Not you or your person? «Not me — close»: the open sign-ins stop at once and the page is closed from outside.",
           "back_dev": "🔔 FLOKTRON: the page of «{name}» was opened from a device it was not opened from for {d} days or more.\n{dev}, country {cc}, {at}.\n"
                       "Not you and not your person? Tap «Not me»: the open sign-ins stop at once and the page is closed from outside.",
           "closed_dev": "🔒 FLOKTRON: the page is closed from outside; the old link of «{name}» no longer works.\nWhen you have sorted it out — «Open again».",
           "closed_keep": "🔒 FLOKTRON: the page is closed from outside; every open sign-in of «{name}» is closed, the link is the same.\nWhen you have sorted it out — «Open again».",
           "where": "New link of «{name}»: «Team» → the person → «Change» → «New link».", "where_mgr": "New link of «{name}»: on the company computer, python3 scripts/channels.py.",
           "where_all": "New links: «Team» → the person → «Change» → «New link».",
           "keep": "The link of «{name}» is the same: the page opens only by Face ID, fingerprint or phone code.",
           "out_done": "🔒 FLOKTRON: signed out everywhere, the old links of the team no longer work.",
           "service": "🛡 FLOKTRON · page protection buttons. Pin this message.\n«Sign out everywhere» — every sign-in is closed and the team gets new links "
                      "(a lost phone, a link sent by mistake); the new links are in «Team».\n«Close the page» — nobody opens it from outside, the links stay. «Open again» comes in the reply.",
           "key_soon": "🔄 FLOKTRON: in {d} days the page link of «{name}» changes by itself. The new one is in «Team»."},
    "lv": {"new_dev": "🔔 FLOKTRON: lapu «{name}» atvēra no jaunas ierīces.\n{dev}, valsts {cc}, {at}.\n"
                      "Ne jūs un ne jūsu cilvēks? «Ne es — aizvērt»: atvērtās ieejas uzreiz beidzas, lapa no ārpuses aizvērta.",
           "back_dev": "🔔 FLOKTRON: lapu «{name}» atvēra no ierīces, no kuras tā nav atvērta {d} dienas vai ilgāk.\n{dev}, valsts {cc}, {at}.\n"
                       "Ne jūs un ne jūsu cilvēks? Nospiediet «Ne es»: atvērtās ieejas uzreiz beidzas, lapa no ārpuses aizvērta.",
           "closed_dev": "🔒 FLOKTRON: lapa no ārpuses aizvērta; vecā «{name}» saite vairs nedarbojas.\nKad būsiet tikuši skaidrībā — «Atvērt atkal».",
           "closed_keep": "🔒 FLOKTRON: lapa no ārpuses aizvērta; visas atvērtās «{name}» ieejas aizvērtas, saite tā pati.\nKad būsiet tikuši skaidrībā — «Atvērt atkal».",
           "where": "Jaunā «{name}» saite: «Komanda» → cilvēks → «Labot» → «Jauna saite».", "where_mgr": "Jaunā «{name}» saite: uzņēmuma datorā, python3 scripts/channels.py.",
           "where_all": "Jaunās saites: «Komanda» → cilvēks → «Labot» → «Jauna saite».",
           "keep": "«{name}» saite ir tā pati: lapa atveras tikai ar Face ID, nospiedumu vai tālruņa kodu.",
           "out_done": "🔒 FLOKTRON: iziets visur, komandas vecās saites vairs nedarbojas.",
           "service": "🛡 FLOKTRON · lapas aizsardzības pogas. Piespraudiet šo ziņu.\n«Iziet visur» — visas ieejas aizvērtas, komandai jaunas saites "
                      "(pazudis tālrunis, saite nosūtīta kļūdas pēc); jaunās saites ir sadaļā «Komanda».\n«Aizvērt lapu» — no ārpuses neviens neatver, saites paliek. «Atvērt atkal» atnāks atbildē.",
           "key_soon": "🔄 FLOKTRON: pēc {d} dienām «{name}» lapas saite mainīsies pati. Jaunā būs sadaļā «Komanda»."},
    "ru": {"new_dev": "🔔 FLOKTRON: страницу «{name}» открыли с нового устройства.\n{dev}, страна {cc}, {at}.\n"
                      "Не вы и не ваш человек? «Не я — закрыть»: открытые входы сразу закончатся, страница снаружи закроется.",
           "back_dev": "🔔 FLOKTRON: страницу «{name}» открыли с устройства, с которого её не открывали {d} дн. и дольше.\n{dev}, страна {cc}, {at}.\n"
                       "Не вы и не ваш человек? Нажмите «Не я»: открытые входы сразу закончатся, страница снаружи закроется.",
           "closed_dev": "🔒 FLOKTRON: страница снаружи закрыта; старая ссылка «{name}» больше не работает.\nКогда проверите — «Открыть снова».",
           "closed_keep": "🔒 FLOKTRON: страница снаружи закрыта; все открытые входы «{name}» закрыты, ссылка прежняя.\nКогда проверите — «Открыть снова».",
           "where": "Новая ссылка «{name}»: «Команда» → человек → «Изменить» → «Новая ссылка».", "where_mgr": "Новая ссылка «{name}»: на компьютере фирмы, python3 scripts/channels.py.",
           "where_all": "Новые ссылки: «Команда» → человек → «Изменить» → «Новая ссылка».",
           "keep": "Ссылка «{name}» прежняя: страница открывается только по Face ID, отпечатку или коду телефона.",
           "out_done": "🔒 FLOKTRON: вышли везде, старые ссылки команды больше не работают.",
           "service": "🛡 FLOKTRON · кнопки защиты страницы. Закрепите это сообщение.\n«Выйти везде» — все входы закрыты, команде новые ссылки "
                      "(потерян телефон, ссылка переслана по ошибке); новые ссылки — в разделе «Команда».\n«Закрыть страницу» — снаружи никто не откроет, ссылки прежние. «Открыть снова» придёт в ответе.",
           "key_soon": "🔄 FLOKTRON: через {d} дн. ссылка на страницу «{name}» сменится сама. Новая будет в разделе «Команда»."}}
DEFAULTS = {"enabled": True, "per_ip_min": 240, "per_person_min": 240, "all_min": 900, "all_per_person": 40, "concurrent": 12, "wait_s": 3, "bad_key_max": 10, "ban_min": 60,
            "flood_alert": 300, "key_days": 90, "new_device": True}
NEW_DEV_REPEAT = 6 * 3600     # the same new device — one message in 6 h at most


def gcfg(cfg):
    return {**DEFAULTS, **(((cfg.get("channels") or {}).get("web") or {}).get("guard") or {})}


# ---------------------------------------------------------------- 0.85.4: a device nobody used for idle_days
IDLE_DAYS = 7


def idle_days(cfg):
    """channels.web.passkey.idle_days (7): a device not used for that many days stops signing in and is asked about again.
    0 — the rule is off. Anything unreadable — 7, never «no limit»."""
    v = (((cfg.get("channels") or {}).get("web") or {}).get("passkey") or {}).get("idle_days")
    if v is None:
        return float(IDLE_DAYS)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return float(IDLE_DAYS)
    return v if 0 <= v <= 365 else float(IDLE_DAYS)


MEMBER_DAYS = 30          # 1.0.3: was 60
REMIND_DAYS = 14          # 1.0.3: the manager is asked «still works with you?»


def member_days(cfg):
    """1.0.1 — channels.web.passkey.member_days (30 since 1.0.3, was 60): a person who is not a manager keeps a device
    this long without a sign-in; after that the device stops signing in and the person's link is replaced. 0 — off:
    everyone follows idle_days. Anything unreadable — 30."""
    v = (((cfg.get("channels") or {}).get("web") or {}).get("passkey") or {}).get("member_days")
    if v is None:
        return float(MEMBER_DAYS)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return float(MEMBER_DAYS)
    return v if 0 <= v <= 365 else float(MEMBER_DAYS)


def remind_days(cfg):
    """1.0.3 — channels.web.passkey.remind_days (14): a person who is not a manager and has not signed in for this many
    days → one line to the manager in Telegram: «still works with you?». 0 — off. Anything unreadable — 14."""
    v = (((cfg.get("channels") or {}).get("web") or {}).get("passkey") or {}).get("remind_days")
    if v is None:
        return float(REMIND_DAYS)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return float(REMIND_DAYS)
    return v if 0 <= v <= 365 else float(REMIND_DAYS)


def _when(s, now):
    """«02.12 13:55» (no year, as older records keep it) or «28.11.2026 05:56» → a time; unreadable → None."""
    s = str(s or "").strip()
    try:
        return datetime.datetime.strptime(s, "%d.%m.%Y %H:%M").timestamp()
    except ValueError:
        pass
    try:
        y = datetime.datetime.fromtimestamp(now).year
        t = datetime.datetime.strptime(f"{s} {y}", "%d.%m %H:%M %Y")
        if t.timestamp() > now + 86400:
            t = t.replace(year=y - 1)
        return t.timestamp()
    except ValueError:
        return None


def last_used(rec, now, since):
    """When a device was last used: ts (a number) → last → at → first → since (the day the rule started here)."""
    try:
        if rec.get("ts"):
            return float(rec["ts"])
    except (TypeError, ValueError):
        pass
    for k in ("last", "at", "first"):
        t = _when(rec.get(k), now)
        if t:
            return t
    return since


def idle(rec, days, now, since):
    return bool(days) and now - last_used(rec, now, since) > days * 86400


PROXY_HEADERS = ("Cf-Ray", "Cf-Connecting-Ip", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded")


def tunnel(h):
    """True for a request that came through a tunnel or any other proxy (it adds these headers; a browser on this very
    computer sends none). 0.52.1: not only Cloudflare's — a tunnel pointed by mistake at the main port still counts as outside."""
    return any(h.headers.get(x) for x in PROXY_HEADERS)


def from_network(h):
    """0.67: a request that is not from this very computer — through a tunnel, or from the office Wi-Fi
    (channels.web.lan: true). The office network gets the same limits and the same «10 wrong keys → wait»; before, only
    the tunnel had them, and a phone in the same Wi-Fi could try keys without end."""
    if tunnel(h):
        return True
    return (getattr(h, "client_address", None) or ("127.0.0.1",))[0] not in ("127.0.0.1", "::1")


def ip_of(h):
    return (h.headers.get("Cf-Connecting-Ip") or (h.client_address or ("?",))[0] or "?").strip()[:64]


def device_of(h):
    """(country, «device · browser») — from Cf-Ipcountry and the User-Agent; no IP, no address."""
    ua = h.headers.get("User-Agent") or ""
    dev = ("iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Android" if "Android" in ua else
           "Mac" if "Macintosh" in ua else "Windows" if "Windows" in ua else "Linux" if "Linux" in ua else "other")
    br = ("Edge" if "Edg/" in ua else "Firefox" if ("Firefox" in ua or "FxiOS" in ua) else "Chrome" if ("Chrome" in ua or "CriOS" in ua) else
          "Safari" if "Safari" in ua else "app" if ua else "no browser")
    cc = re.sub(r"[^A-Z]", "", (h.headers.get("Cf-Ipcountry") or "").upper())[:2] or "??"
    return cc, f"{dev} · {br}"


def safe_id(pid):
    return re.sub(r"[^A-Za-z0-9_]", "", str(pid))[:30]


def notify(cfg, text, buttons=None):
    """A message to telegram.manager_chat_ids, past the page and past the channels (so a stranger on the page never sees
    it). Not written to task_sent.jsonl: a text reply never presses these buttons. → '' or an error."""
    import action_gate
    now, weak = action_gate.in_force(cfg, look=True)
    tg = (cfg if action_gate.LOST in weak else now).get("telegram") or {}      # a chat only just written into config.yaml gets no questions yet
    ids = [str(x) for x in (tg.get("manager_chat_ids") or [])]
    if not ids:
        return "Telegram: telegram.manager_chat_ids is empty"
    try:
        from bot.telegram_bot import Api, token_from
        api = Api(token_from(tg), timeout=20)
    except Exception as e:  # noqa: BLE001
        return f"Telegram: {e}"[:120]
    import short_tg
    text = short_tg.names(cfg, text)                     # 1.1.31: telegram.short_messages — initials, the buttons stay
    err = ""
    for cid in ids:
        p = {"chat_id": cid, "text": text[:3900], "disable_web_page_preview": True, "protect_content": True}
        if buttons:
            p["reply_markup"] = {"inline_keyboard": [[{"text": lab, "callback_data": data[:64]} for lab, data in buttons]]}
        try:
            api.call("sendMessage", **p)
        except Exception as e:  # noqa: BLE001
            err = f"Telegram: {str(e)[:80]}"
    return err


def _fp(key):
    return hashlib.sha256(str(key).encode("utf-8", "replace")).digest()


class Guard:
    def __init__(self, cfg):
        self.cfg = cfg
        self.g = gcfg(cfg)
        self.on = self.g.get("enabled") is not False
        self.path = os.path.join(C.data_dir(cfg), "page_guard.json")
        self.lock = threading.RLock()
        self.sem = threading.BoundedSemaphore(int(self.g["concurrent"]))
        self.hits, self.all, self.bad, self.ban, self.rej, self.rej_own = {}, [], {}, {}, [], []
        self.bad_seen, self.was = {}, set()               # wrong keys already counted (address → fingerprint → time); fingerprints of keys that opened a page
        self.st, self.mt = None, None
        self.passkeys = None          # set by channels_web (scripts/passkey.py) — gets its «pk» presses from here
        self._watching = False

    # ------------------------------------------------------------ state
    def t(self):
        lang = C.lang_of(self.cfg)
        lang = lang if lang in TEXT else "en"
        return {**TEXT[lang], **ONPAGE[lang]} if self.by_page() else TEXT[lang]

    def by_page(self):
        return bool(self.passkeys and self.passkeys.by_page())

    def _mtime(self):
        try:
            return os.path.getmtime(self.path)
        except OSError:
            return None

    def load(self):
        if self.st is None or self._mtime() != self.mt:
            self.mt = self._mtime()
            try:
                with open(self.path, encoding="utf-8") as f:
                    self.st = json.load(f)
            except (OSError, ValueError):
                self.st = {}
            for k, v in (("devices", {}), ("pending", {}), ("offset", None), ("closed", False), ("alerted", {}),
                         ("flood_at", 0), ("key_at", {}), ("key_warned", {})):
                self.st.setdefault(k, v)
        return self.st

    def save(self):
        C._write_json(self.path, self.load())
        self.mt = self._mtime()

    def say(self, text, buttons=None):
        return notify(self.cfg, text, buttons)

    @staticmethod
    def stamp():
        return datetime.datetime.now().strftime("%d.%m %H:%M")

    def locked(self):
        """0.99.26: scripts/lockdown.py is on — the page is closed from outside and Telegram presses are not acted on."""
        try:
            import lockdown
            return lockdown.active(C.data_dir(self.cfg))
        except Exception:  # noqa: BLE001
            return False

    def closed(self):
        if self.locked():
            return True
        with self.lock:
            return bool(self.load().get("closed"))

    def set_closed(self, yes):
        with self.lock:
            self.load()["closed"] = bool(yes)
            self.save()

    # ------------------------------------------------------------ links
    def _khash(self, key):
        return hashlib.sha256(str(key).encode()).hexdigest()[:12]

    def rotate(self, pid, topic):
        """topic=True — like `channels.py newkey` (key + push address); False — the page key only (push keeps working)."""
        u = C.new_key(self.cfg, pid, topic=topic)
        if u:
            with self.lock:
                st = self.load()
                st["key_at"][pid] = [self._khash(u["key"]), time.time()]
                st["key_warned"].pop(pid, None)
                self.save()
            try:
                import team
                team.close_invite(self.cfg, pid)     # the bot invite was sent together with the old link
            except Exception as e:  # noqa: BLE001 — the link itself is already changed
                print(f"page_guard: bot invite of {pid} — {type(e).__name__}", file=sys.stderr)
        return u

    def link_msg(self, u, head):
        return self.t()["link"].format(head=head, name=u["name"], link=C.page_link(self.cfg, u))

    def new_link(self, pid, topic, head):
        """A new link because of a press or its age → the text for Telegram. With by_page() the link itself is not in it: a
        manager who has a device keeps the link (it opens nothing without the phone check) and only the open sign-ins are
        closed; for anybody else the text says where the new link is."""
        u = C.people(self.cfg).get(pid)
        if not u:
            return ""
        t = self.t()
        if not self.by_page():
            u = self.rotate(pid, topic)
            return self.link_msg(u, head) if u else ""
        if self.passkeys.strict(pid):
            self.passkeys.close(pid)
            return head + "\n" + t["keep"].format(name=u["name"])
        return head + "\n" + t["where_mgr" if u.get("manager") else "where"].format(name=u["name"]) if self.rotate(pid, topic) else ""

    def check_keys(self, now=None):
        """A link older than key_days → a new page key (sent to Telegram); 7 days before → «🔄 New link». Only for people
        whose page was opened from outside. key_days: 0 → never."""
        days = int(self.g.get("key_days") or 0)
        if not days:
            return
        now = now or time.time()
        out = []
        with self.lock:
            st = self.load()
            for pid, u in C.people(self.cfg).items():
                if pid not in st["devices"] or (self.by_page() and self.passkeys.strict(pid)):
                    continue
                h = self._khash(u["key"])
                rec = st["key_at"].get(pid)
                if not rec or rec[0] != h:                    # new person, or a new key made by hand → count from now
                    st["key_at"][pid] = [h, now]
                    st["key_warned"].pop(pid, None)
                    self.save()
                    continue
                age = (now - rec[1]) / 86400
                if age >= days:
                    out.append(("auto", pid))
                elif age >= days - 7 and not st["key_warned"].get(pid):
                    st["key_warned"][pid] = now
                    self.save()
                    out.append((max(1, int(-(-(days - age) // 1))), pid))
        t = self.t()
        for what, pid in out:
            if what == "auto":
                msg = self.new_link(pid, False, t["key_auto"].format(d=days))
                if msg:
                    self.say(msg)
            else:
                self.say(t["key_soon"].format(d=what, name=C.people(self.cfg)[pid]["name"]),
                         None if self.by_page() else [(t["newlink"], f"fk:guard:key-{safe_id(pid)}:y")])

    def service_message(self, force=False):
        with self.lock:
            st = self.load()
            if st.get("service_sent") and not force:
                return
            st["service_sent"] = self.stamp()
            self.save()
        t = self.t()
        self.say(t["service"], [(t["out"], "fk:guard:out:y"), (t["close"], "fk:guard:close:y")])

    # ------------------------------------------------------------ presses from Telegram
    def _new_presses(self):
        """New lines of task_actions.jsonl with kind guard / pk, only from a manager's Telegram chat. The first run
        starts at the end of the file — old presses are never acted on."""
        path = C.paths(self.cfg)["actions"]
        st = self.load()
        try:
            size = os.path.getsize(path)
        except OSError:
            return []
        off = st.get("offset")
        if off is None or off > size:
            st["offset"] = size
            self.save()
            return []
        if off == size:
            return []
        with open(path, "rb") as f:
            f.seek(off)
            raw = f.read(min(size - off, 2_000_000))
        end = raw.rfind(b"\n") + 1
        st["offset"] = off + end
        self.save()
        if self.locked():                                # lockdown: the presses made meanwhile are skipped for good
            return []
        import action_gate
        now = action_gate.in_force(self.cfg, look=True)[0]             # a chat only just written into config.yaml does not press yet
        mgr = {str(x) for x in ((now.get("telegram") or {}).get("manager_chat_ids") or [])}
        out = []
        for line in raw[:end].decode("utf-8", "replace").splitlines():
            try:
                a = json.loads(line)
            except ValueError:
                continue
            if a.get("kind") in ("guard", "pk") and a.get("ans") in ("y", "n") and str(a.get("chat")) in mgr:
                out.append(a)
        return out

    def _pid(self, sid):
        return next((p for p in C.people(self.cfg) if safe_id(p) == sid), None)

    def process(self):
        """Act on the presses from Telegram (background every 10 s, and before each request from outside)."""
        msgs = []
        t = self.t()
        with self.lock:
            st = self.load()
            for a in self._new_presses():
                key, yes = str(a.get("key", "")), a["ans"] == "y"
                if a["kind"] == "pk":
                    if self.passkeys:
                        msgs.extend(self.passkeys.on_press(key, yes))
                    continue
                if key.startswith("dev-"):
                    p = st["pending"].pop(key[4:], None)
                    if not p:
                        continue
                    if not yes:
                        st["devices"].setdefault(p["pid"], {})[p["fp"]] = {"first": self.stamp(), "by": "me", "ts": int(time.time())}
                        self.save()
                        continue
                    keep = self.by_page() and self.passkeys.strict(p["pid"])
                    if keep:
                        self.passkeys.close(p["pid"])
                    u = C.people(self.cfg).get(p["pid"]) if keep else self.rotate(p["pid"], True)
                    st["closed"] = True
                    st["relink"] = p["pid"]
                    self.save()
                    msgs.append((t["closed_keep" if keep else "closed_dev"].format(name=(u or {}).get("name", p["pid"])), [(t["open"], "fk:guard:open:y")]))
                elif key == "close" and yes and not st["closed"]:
                    st["closed"] = True
                    self.save()
                    msgs.append((t["closed"], [(t["open"], "fk:guard:open:y")]))
                elif key == "open" and yes and st["closed"]:
                    st["closed"] = False
                    pid = st.pop("relink", None)
                    self.save()
                    u = C.people(self.cfg).get(pid) if pid else None
                    if u and self.by_page():
                        more = "keep" if self.passkeys.strict(pid) else "where_mgr" if u.get("manager") else "where"
                        msgs.append((t["opened"] + "\n" + t[more].format(name=u["name"]), None))
                    else:
                        msgs.append((self.link_msg(u, t["opened"]) if u else t["opened"], None))
                    msgs.append(("SERVICE", None))
                elif key == "out" and yes:
                    page, own = self.by_page(), []
                    for pid, u in list(C.people(self.cfg).items()):
                        m = self.new_link(pid, True, t["out_done"])
                        if m and page:                # one message for everybody, only the managers by name
                            own += [m.split("\n", 1)[1]] if u.get("manager") else []
                        elif m:
                            msgs.append((m, None))
                    if page:
                        msgs.append(("\n".join([t["out_done"], t["where_all"]] + own), None))
                    msgs.append(("SERVICE", None))
                elif key.startswith("key-") and yes:
                    pid = self._pid(key[4:])
                    m = self.new_link(pid, False, t["key_new"]) if pid else ""
                    if m:
                        msgs.append((m, None))
        for text, b in msgs:
            if text == "SERVICE":
                self.service_message(force=True)
            else:
                self.say(text, b)

    def start_watch(self, every=10):
        """Inside `channels.py serve`: presses every 10 s (also while nobody opens the page), key age once an hour."""
        if self._watching or not self.on:
            return
        self._watching = True

        def loop():
            n = 0
            while True:
                try:
                    self.process()
                    if n % max(1, int(3600 / every)) == 0:
                        self.check_keys()
                        if (C.ccfg(self.cfg)["web"].get("public_url") or "").startswith("https"):
                            self.service_message()
                except Exception as e:  # noqa: BLE001 — the guard never stops the page
                    print(f"page guard: {str(e)[:80]}")
                n += 1
                time.sleep(every)
        threading.Thread(target=loop, daemon=True, name="page-guard").start()

    # ------------------------------------------------------------ limits
    @staticmethod
    def _trim(lst, sec, now):
        while lst and lst[0] < now - sec:
            lst.pop(0)

    def enter(self, h):
        """Before a request. → None (go on) or (code, text). A request from outside holds a slot — then leave(h)."""
        if not self.on or not from_network(h):
            return None
        try:
            self.process()
        except Exception as e:  # noqa: BLE001
            print(f"page guard: presses not read ({str(e)[:60]})")
        now, ip, alert, res = time.time(), ip_of(h), False, None
        g = self.g
        who = self._person(h)
        bucket, cap = (("p:" + who, int(g["per_person_min"])) if who else (ip, int(g["per_ip_min"])))
        total = max(int(g["all_min"]), int(g["all_per_person"]) * max(1, self._n_people()))
        with self.lock:
            if self.load().get("closed") or self.locked():
                res = (403, "closed")
            elif self.ban.get(ip, 0) > now:
                res = (429, "too many requests")
            else:
                lst = self.hits.setdefault(bucket, [])
                self._trim(lst, 60, now)
                self._trim(self.all, 60, now)
                if len(lst) >= cap or len(self.all) >= total:
                    res = (429, "too many requests")
                else:
                    lst.append(now)
                    self.all.append(now)
        if res is None and not self.sem.acquire(timeout=float(g.get("wait_s", 3))):
            # 0.55.2: a burst (the whole crew taps «Start» at 08:00) waits up to wait_s seconds for a free slot instead of
            # an instant «busy»; the slot is still held outside the lock, so the others are not blocked meanwhile
            res = (503, "busy")
        with self.lock:
            if res and res[0] != 403:
                self.rej.append(now)
                self._trim(self.rej, 600, now)
                if who:
                    self.rej_own.append(now)
                self._trim(self.rej_own, 600, now)
                st = self.load()
                if len(self.rej) >= int(g["flood_alert"]) and now - (st.get("flood_at") or 0) > 3600:
                    st["flood_at"] = now
                    self.save()
                    alert = True
            if len(self.hits) > 5000:
                self.hits.clear()
        if res is None:
            h._guard_slot = True
        if alert:
            t = self.t()
            own = len(self.rej_own)
            text = t["flood"].format(n=g["flood_alert"]) + ("\n" + t["flood_own"].format(m=own, n=len(self.rej)) if own else "")
            self.say(text, [(t["close"], "fk:guard:close:y"), (t["leave"], "fk:guard:close:n")])
        return res

    def _person(self, h):
        """0.55.2: the id of the person whose valid page key the request carries, or '' (the same places channels_web reads)."""
        key = h.headers.get("X-Floktron-Key") or ""
        if not key:
            m = re.search(r"[?&]k=([\w\-]{1,200})", h.path or "") or re.search(r"(?:^|;\s*)fk_k=([\w\-]+)", h.headers.get("Cookie") or "")
            key = m.group(1) if m else ""
        m = re.match(r"[A-Za-z0-9_\-]{1,200}", key)
        u = C.by_key(self.cfg, m.group(0)) if m else None
        if u:
            with self.lock:
                if len(self.was) > 5000:
                    self.was.clear()
                self.was.add(_fp(m.group(0)))
        return u["id"] if u else ""

    def _n_people(self):
        try:
            return len((C.ccfg(self.cfg).get("people") or {}))
        except Exception:  # noqa: BLE001
            return 1

    def leave(self, h):
        if getattr(h, "_guard_slot", False):
            h._guard_slot = False
            try:
                self.sem.release()
            except ValueError:
                pass

    def bad_key(self, h, key=None):
        """A wrong or empty key (or a failed Face ID) from outside or from the office network (0.67). bad_key_max times in 10 min → that address waits.
        `key` — the page key that was sent. A key that opened a page before it was changed, or the same wrong one again, is not a new guess:
        the open page of a disconnected person asks every few seconds, and the whole office behind that address would wait for an hour."""
        if not self.on or not from_network(h):
            return
        now, ip = time.time(), ip_of(h)
        with self.lock:
            lst = self.bad.setdefault(ip, [])
            self._trim(lst, 600, now)
            if key is not None:
                seen, fp = self.bad_seen.setdefault(ip, {}), _fp(key)
                if fp in self.was:
                    return
                for k in [k for k, ts in seen.items() if ts < now - 600]:
                    seen.pop(k)
                if fp in seen:
                    return
                seen[fp] = now
            lst.append(now)
            if len(lst) >= int(self.g["bad_key_max"]):
                self.ban[ip] = now + int(self.g["ban_min"]) * 60
                lst.clear()
                print(f"{self.stamp()} page guard: an address waits {self.g['ban_min']} min — wrong keys")
            if len(self.bad) > 5000:
                self.bad.clear()
            if len(self.bad_seen) > 5000:
                self.bad_seen.clear()

    # ------------------------------------------------------------ new device
    def seen(self, h, u):
        """A person's page opened with the right key from outside. A new «country · device» → Telegram to the manager."""
        if not self.on or not tunnel(h) or self.g.get("new_device") is False:
            return
        cc, dev = device_of(h)
        fp, now, pid = f"{cc} · {dev}", time.time(), u["id"]
        with self.lock:
            st = self.load()
            known = st["devices"].setdefault(pid, {})
            days = idle_days(self.cfg)
            if days:                                          # 0.85.4: not opened for idle_days → no longer a «known» device
                st.setdefault("idle_since", int(now))
                for r in known.values():
                    if not r.get("exp") and idle(r, days, now, st["idle_since"]):
                        r["exp"] = int(now)
            if fp in known and not known[fp].get("exp"):
                known[fp]["last"], known[fp]["ts"] = self.stamp(), int(now)
                self.save()
                return
            back = fp in known
            if not known:                                     # the very first device — remembered silently
                known[fp] = {"first": self.stamp(), "by": "first", "ts": int(now)}
                self.save()
                return
            if now - st["alerted"].get(f"{pid}|{fp}", 0) < NEW_DEV_REPEAT:
                return
            st["alerted"][f"{pid}|{fp}"] = now
            key = f"{safe_id(pid)[:20]}-{hashlib.sha256((pid + fp).encode()).hexdigest()[:8]}"
            st["pending"][key] = {"pid": pid, "fp": fp, "at": self.stamp()}
            self.save()
        t = self.t()
        self.say(t["back_dev" if back else "new_dev"].format(name=u["name"], dev=dev, cc=cc, at=self.stamp(), d=f"{days:g}"),
                 [(t["not_me"], f"fk:guard:dev-{key}:y"), (t["me"], f"fk:guard:dev-{key}:n")])
