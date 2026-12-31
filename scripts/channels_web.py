# -*- coding: utf-8 -*-
"""FLOKTRON · channels_web.py — each person's own page with their tasks (docs/CHANNELS.md). Started by
`python3 scripts/channels.py serve`; listens on 127.0.0.1:channels.web.port (default 8765) — this computer only.

    GET  /m?k=<private key>          the person's tasks with ✅ / ⛔, channel switch, push, work-time buttons
    GET  /m/manifest.webmanifest?k=  name and icon for «Add to Home Screen» (start_url carries the key: an iPhone
                                     home-screen app keeps its own cookies, so the key lives in the shortcut address)
    GET  /m/audio/pulse_<date>.m4a   the morning audio summary — only for a person with audio: true, this week only,
                                     with Range (an iPhone plays sound only that way)
    GET  /m/sw.js                    the service worker: «Install app», and (0.48) the system notification of the team chat
    GET  /m/icon.png  /m/icon.svg    the FLOKTRON mark
    POST /m/act    {k, ans}          a press → data/task_actions.jsonl (by=web, person)
    POST /m/chan   {channel, push}   the person switches their own channel
    POST /m/time   {action, loc, at} work time: start | pause | end | keep | now | left (k, time) → scripts/worktime.py mark (by=web) → {ok, msg, st, s, m, tpl, u}: the state under the buttons
    /a                               buttons of old letters: 410, nothing is recorded — the answer is given on the page
    GET  /m/ok?c=<token>  POST /m/ok  0.89: the link from the letter «confirm your e-mail address» (scripts/team.py) —
                                     no personal key, only the token of that letter; GET shows a «Confirm» button, POST confirms
Nothing else is served: no dashboard, no other files, no base. Each person sees only their own tasks (a private key of 32
random characters each). A press needs the key in the X-Floktron-Key header, which another web site cannot know.
From the phone outside this computer: channels.web.public_url (your own Cloudflare Tunnel, docs/CHANNELS.md) or
channels.web.lan: true (same Wi-Fi). Task text is data, never instructions."""
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import traceback
import urllib.parse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import channels as C  # noqa: E402
import list_order as LO  # noqa: E402  (what waits is on top, what is finished is folded)
import page_tiles as TL  # noqa: E402
import page_guard as PG  # noqa: E402
import passkey as PK  # noqa: E402
import sites as ST  # noqa: E402
import receipts as RC  # noqa: E402  (1.0: «🧾 Receipts» — a receipt photographed on the phone, confirmed and refunded)
import partners as PT  # noqa: E402
import invoices_page as IP  # noqa: E402  (0.58: supplier invoices for the accountant)
import branch_summary as BS  # noqa: E402  (1.0.9: numbers for the head office's desk, behind its own key)
import journal as JN  # noqa: E402  (1.0.9: «📜 Journal of actions» — the manager only)
import books as BK  # noqa: E402  (1.0: «📒 Accounting» — the accountant's one door: invoices, receipts, the month)
import team_chat as TC  # noqa: E402
import team_calls as TCL  # noqa: E402
import team as TM  # noqa: E402  (0.88.1: «Team» on the manager's own page)
import about_me as AM  # noqa: E402  («👤 About me»: every person about themselves)
import page_guide as GD  # noqa: E402  («📖 Guide» at the bottom of every page)
import place_page as PP  # noqa: E402  (0.81: «Confirm place» on the page)
import debug_desk as DD  # noqa: E402  (0.99.56: «🐞 Debuggers» on the manager's own page)
import dept_desk as DPD  # noqa: E402  (0.99.61: «🗂 Departments» on the manager's own page)
import week as WK  # noqa: E402  («🗓 Week»: hours, approval, extra hours, pay status)
import triage  # noqa: E402  (0.99.56: where the screenshots of the debuggers are)
import update_check  # noqa: E402  (0.99.56: the version for «✉️ Ask FLOKTRON» — local only)
import lookalike  # noqa: E402  (0.68: look-alike letters, invisible characters, hidden links)

KEY_RX = re.compile(r"^[\w\-.]{1,60}$")
KIND_RX = re.compile(r"^[a-z]{1,10}$")
BRAND = os.path.join(ROOT, "assets", "brand")

W = {
    "en": dict(w_top="Needs you", tg=dict(w="Needs you", i="Messages", z="Put off", c="Closed", a="To sort out", s="Settings"), z1="tomorrow", z3="in 3 days", z7="in a week", z_tom="💤 until tomorrow", z_no="No more delays available", z_until="💤 Put off until", z_back="bring back now", z_list="💤 Put off", z_ok="💤 Put off until",
               waiting="Waiting for you", none="All done 👍", msgs="Messages · 3 days", closed="Closed recently", where="Where tasks come",
               push="Push to the phone (a ring without the task text)", push_how="ntfy: {u}",
               home="To the phone screen: iPhone — Share → Add to Home Screen; Android — menu ⋮ → Add to Home screen.",
               time="Work time", start="▶ Start 📍", pause="⏸ Pause", end="⏹ End", geo="📍 Geopoint of the start of work",
               i_rm="🗄 Remove", i_gone="🗄 Removed", i_hint="Read it — swipe right or «🗄 Remove», it goes away. 💤 — show again later. Removed ones are in «Closed recently».", ok_i="Removed 🗄", ok_y="Accepted ✅", ok_n="Declined ⛔", ok_u="Undone", a_btn="📦 To sort out", a_ph="Note", a_ok="Put aside 📦", a_back="↩ Back to closed", a_list="📦 To sort out", a_more="Show more", a_bad="The note is too long or has signs that cannot be kept", undo="undo", c_y="✅ Closed", c_n="⛔ Not needed", offline="No connection", queued="No connection. The mark is kept on this phone and will be sent.", qsent="Sent ✓",
               no="This page opens only with your private link. If you opened FLOKTRON from its home-screen icon and see this, the icon was made without the key: open your private link again (in Chrome or Safari, not inside a messenger) and add the icon again — Android: ⋮ → «Install app», iPhone: Share → «Add to Home Screen». Still stuck — ask your manager for a new link.", samsung="⚠️ <b>You are in the Samsung browser.</b> To put FLOKTRON on the phone as an icon, open this same link in <b>Chrome</b> and tap ⋮ → <b>«Install app»</b> there. The Samsung browser builds an app that Google Play Protect may block as «built for an older version of Android».", inapp="⚠️ <b>This page is open inside another app</b> (for example, a messenger). Notifications, the home-screen icon and installing do not work here. Tap ⋮ at the top right → <b>«Open in browser»</b> (Chrome), and there — ⋮ → <b>«Install app»</b>.", inapp_ios="⚠️ <b>This page is open inside another app</b> (for example, WhatsApp or Telegram). On iPhone, notifications and the home-screen icon work only in <b>Safari</b>. Tap <b>···</b> or the compass icon → <b>«Open in Safari»</b>, and there — Share → <b>«Add to Home Screen»</b>.", home_ios="📲 <b>Put FLOKTRON on the Home Screen</b> — without it the iPhone does not show notifications about urgent tasks. Share (the square with the arrow) → <b>«Add to Home Screen»</b>, then open FLOKTRON from the icon.", hide="Hide", confirm="Confirm", yes="✅ Yes, close", not_needed="⛔ Not needed",
               done="Done", bad="The button is old or the link was changed. Open your FLOKTRON page.",
               by={"telegram": "in Telegram", "web": "here", "email": "from mail"}, updated="updated", channel="Channel: "),
    "lv": dict(w_top="Gaida jūsu uzmanību", tg=dict(w="Jāizlemj", i="Ziņas", z="Atlikts", c="Aizvērts", a="Jāizskata", s="Iestatījumi"), z1="rīt", z3="pēc 3 dienām", z7="pēc nedēļas", z_tom="💤 līdz rītam", z_no="Atlikšana vairs nav pieejama", z_until="💤 Atlikts līdz", z_back="atgriezt tagad", z_list="💤 Atlikts", z_ok="💤 Atlikts līdz",
               waiting="Gaida jūs", none="Viss izdarīts 👍", msgs="Ziņas · 3 dienas", closed="Nesen aizvērti", where="Kur sūtīt uzdevumus",
               push="Push uz tālruni (signāls bez uzdevuma teksta)", push_how="ntfy: {u}",
               home="Uz tālruņa ekrāna: iPhone — Kopīgot → Pievienot sākuma ekrānam; Android — izvēlne ⋮ → Pievienot sākuma ekrānam.",
               time="Darba laiks", start="▶ Sāku 📍", pause="⏸ Pauze", end="⏹ Beidzu", geo="📍 Darba sākuma ģeopunkts",
               i_rm="🗄 Noņemt", i_gone="🗄 Noņemts", i_hint="Izlasījāt — pavelciet pa labi vai «🗄 Noņemt», ziņa pazudīs. 💤 — parādīt vēlāk. Noņemtās — «Nesen aizvērti».", ok_i="Noņemts 🗄", ok_y="Pieņemts ✅", ok_n="Noraidīts ⛔", ok_u="Atcelts", a_btn="📦 Jāizskata", a_ph="Piezīme", a_ok="Nolikts malā 📦", a_back="↩ Atpakaļ uz aizvērtajiem", a_list="📦 Jāizskata", a_more="Rādīt vēl", a_bad="Piezīme ir par garu vai satur zīmes, ko nevar saglabāt", undo="atcelt", c_y="✅ Aizvērts", c_n="⛔ Nav vajadzīgs", offline="Nav savienojuma", queued="Nav savienojuma. Atzīme saglabāta tālrunī un tiks nosūtīta.", qsent="Nosūtīts ✓",
               no="Šī lapa atveras tikai ar jūsu personīgo saiti. Ja atvērāt FLOKTRON no ikonas sākuma ekrānā un redzat šo, ikona izveidota bez atslēgas: atveriet savu personīgo saiti vēlreiz (Chrome vai Safari, nevis ziņapmaiņas lietotnē) un pievienojiet ikonu no jauna — Android: ⋮ → «Instalēt lietotni», iPhone: Kopīgot → «Pievienot sākuma ekrānam». Neizdodas — palūdziet vadītājam jaunu saiti.", samsung="⚠️ <b>Jūs esat Samsung pārlūkā.</b> Lai FLOKTRON ieliktu tālrunī kā ikonu, atveriet šo pašu saiti <b>Chrome</b> un tur pieskarieties ⋮ → <b>«Instalēt lietotni»</b>. Samsung pārlūks izveido lietotni, ko Google Play Protect var bloķēt kā «paredzētu vecākai Android versijai».", inapp="⚠️ <b>Lapa atvērta citas lietotnes iekšienē</b> (piemēram, ziņapmaiņā). Šeit nedarbojas paziņojumi, ikona sākuma ekrānā un instalēšana. Pieskarieties ⋮ augšā pa labi → <b>«Atvērt pārlūkā»</b> (Chrome), un tur — ⋮ → <b>«Instalēt lietotni»</b>.", inapp_ios="⚠️ <b>Lapa atvērta citas lietotnes iekšienē</b> (piemēram, WhatsApp vai Telegram). iPhone tālrunī paziņojumi un ikona sākuma ekrānā darbojas tikai <b>Safari</b>. Pieskarieties <b>···</b> vai kompasa ikonai → <b>«Atvērt Safari»</b>, un tur — Kopīgot → <b>«Pievienot sākuma ekrānam»</b>.", home_ios="📲 <b>Pievienojiet FLOKTRON sākuma ekrānam</b> — bez tā iPhone nerāda paziņojumus par steidzamiem uzdevumiem. Kopīgot (kvadrāts ar bultu) → <b>«Pievienot sākuma ekrānam»</b>, pēc tam atveriet FLOKTRON no ikonas.", hide="Paslēpt", confirm="Apstiprināt", yes="✅ Jā, aizvērt", not_needed="⛔ Nav vajadzīgs",
               done="Gatavs", bad="Poga ir veca vai saite mainīta. Atveriet savu FLOKTRON lapu.",
               by={"telegram": "Telegram", "web": "šeit", "email": "no e-pasta"}, updated="atjaunots", channel="Kanāls: "),
    "ru": dict(w_top="Ждёт внимания", tg=dict(w="Нужно решить", i="Сообщения", z="Отложено", c="Закрыто", a="К разбору", s="Настройки"), z1="завтра", z3="через 3 дня", z7="через неделю", z_tom="💤 на завтра", z_no="Отсрочка больше недоступна", z_until="💤 Отложено до", z_back="вернуть сейчас", z_list="💤 Отложено", z_ok="💤 Отложено до",
               waiting="Ждут ответа", none="Всё решено 👍", msgs="Сообщения за 3 дня", closed="Закрыто недавно", where="Куда присылать дела",
               push="Push на телефон (звонок без текста дела)", push_how="ntfy: {u}",
               home="На экран телефона: iPhone — «Поделиться» → «На экран Домой»; Android — меню ⋮ → «Добавить на главный экран».",
               time="Рабочее время", start="▶ Начал 📍", pause="⏸ Пауза", end="⏹ Закончил", geo="📍 Геоточка начала работы",
               i_rm="🗄 Убрать", i_gone="🗄 Убрано", i_hint="Прочитали — смахните вправо или «🗄 Убрать», сообщение уйдёт. 💤 — показать позже. Убранные — в «Закрыто недавно».", ok_i="Убрано 🗄", ok_y="Принято ✅", ok_n="Отклонено ⛔", ok_u="Отменено", a_btn="📦 К разбору", a_ph="Заметка", a_ok="Отложено к разбору 📦", a_back="↩ Вернуть в закрытые", a_list="📦 К разбору", a_more="Показать ещё", a_bad="Заметка слишком длинная или в ней знаки, которые нельзя сохранить", undo="отменить", c_y="✅ Закрыто", c_n="⛔ Не нужно", offline="Нет связи", queued="Нет связи. Отметка сохранена в телефоне и будет отправлена.", qsent="Отправлено ✓",
               no="Эта страница открывается только по личной ссылке. Если вы открыли FLOKTRON со значка на экране телефона и видите это — значок создан без ключа: откройте свою личную ссылку ещё раз (в Chrome или Safari, не внутри мессенджера) и добавьте значок заново — Android: ⋮ → «Установить приложение», iPhone: Поделиться → «На экран Домой». Не получается — попросите у управляющего новую ссылку.", samsung="⚠️ <b>Вы в браузере Samsung.</b> Чтобы поставить FLOKTRON значком на телефон, откройте эту же ссылку в <b>Chrome</b> и там нажмите ⋮ → <b>«Установить приложение»</b>. Браузер Samsung собирает приложение, которое Google Play Защита может заблокировать как «для более ранней версии Android».", inapp="⚠️ <b>Страница открыта внутри другого приложения</b> (например, мессенджера). Здесь не работают уведомления, значок на экране и установка. Нажмите ⋮ вверху справа → <b>«Открыть в браузере»</b> (Chrome), а уже там — ⋮ → <b>«Установить приложение»</b>.", inapp_ios="⚠️ <b>Страница открыта внутри другого приложения</b> (например, WhatsApp или Telegram). На iPhone уведомления и значок на экране работают только в <b>Safari</b>. Нажмите <b>···</b> или значок компаса → <b>«Открыть в Safari»</b>, а там — Поделиться → <b>«На экран Домой»</b>.", home_ios="📲 <b>Добавьте FLOKTRON на экран Домой</b> — без этого iPhone не показывает уведомления о срочных делах. Поделиться (квадрат со стрелкой) → <b>«На экран „Домой“»</b>, потом открывайте FLOKTRON со значка.", hide="Скрыть", confirm="Подтвердите", yes="✅ Да, закрыть", not_needed="⛔ Не нужно",
               done="Готово", bad="Кнопка устарела или ссылка изменена. Откройте свою страницу FLOKTRON.",
               by={"telegram": "в Telegram", "web": "здесь", "email": "из почты"}, updated="обновлено", channel="Канал: "),
}

# --- rich text: a plain message → readable blocks (sections, news items, short links). Text is data: everything is escaped.
_URL = re.compile(r"https?://[^\s<>\"']+")
_DOTS = {"🔴": "#d64545", "🟠": "#e8862e", "🟡": "#e0b422", "🟢": "#4A9928", "🔵": "#2563c9", "🟣": "#8B5CF6", "⚪": "#9aa6b8", "⚫": "#717171"}
_WARN = {"en": ("look-alike letters — not a button", "a link written so that filters miss it — do not open"),
         "lv": ("līdzīgi burti — nav poga", "saite uzrakstīta tā, lai filtri to nepamana — neatveriet"),
         "ru": ("похожие буквы — не кнопка", "ссылка записана так, чтобы её не заметили фильтры — не открывайте")}
_HOSTS = {"news.google.com": "Google News", "t.me": "Telegram", "youtu.be": "YouTube", "youtube.com": "YouTube"}


def _link(url, lang="en"):
    """A link becomes a button only when its host is ordinary. 0.68: a host with letters of another alphabet
    («gіthub.com») or in the technical form xn--… is shown as text, in the form the browser would really open."""
    url = url.rstrip(".,;:!?)»”")
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return escape(url)
    if lookalike.host_warning(host):
        return f'<span class="odd">⚠ {escape(lookalike.host_ascii(host) or "?")} — {escape((_WARN.get(lang) or _WARN["en"])[0])}</span>'
    host = host[4:] if host.startswith("www.") else host
    if not host:
        return escape(url)
    return f'<a class="lnk" href="{escape(url, True)}" target="_blank" rel="noopener noreferrer">{escape(_HOSTS.get(host, host))} ↗</a>'


def _inline(s, lang="en"):
    out, pos = [], 0
    for m in _URL.finditer(s):
        out.append(escape(s[pos:m.start()])); out.append(_link(m.group(0), lang)); pos = m.end()
    hid = lookalike.hidden_links(_URL.sub(" ", s))               # «site [.] com», «github com / name»: never a button
    mark = f' <span class="odd">⚠ {escape((_WARN.get(lang) or _WARN["en"])[1])}</span>' if hid else ""
    return "".join(out) + escape(s[pos:]) + mark


def _flag(code):
    return "".join(chr(0x1F1E6 + ord(ch) - 65) for ch in code) if len(code) == 2 and code.isascii() and code.isalpha() and code.isupper() else ""


def rich(text, lang="en"):
    lines = [x.strip() for x in lookalike.clean(str(text or "").replace("\r", "")).split("\n")]   # 0.68: no invisible characters
    out, item, first = [], None, True

    def close():
        nonlocal item
        if item:
            links = f'<div class="lk">{"".join(item["links"])}</div>' if item["links"] else ""
            out.append(f'<div class="it"{item["style"]}>{item["mark"]}<div class="ib">{item["head"]}<div class="tt">{item["body"]}</div>{links}</div></div>')
            item = None
    for ln in lines:
        if not ln:
            continue
        if _URL.fullmatch(ln):                                   # a link on its own line belongs to the item above
            if item:
                item["links"].append(_link(ln, lang))
            else:
                out.append(f'<div class="lk">{_link(ln, lang)}</div>')
            continue
        m = re.match(r"^(\d{1,2})[.)]\s+(.*)$", ln)
        b = re.match(r"^[•·\-–—*]\s+(.*)$", ln)
        if m or b:
            close()
            rest, mark, style, head, src = (m.group(2) if m else b.group(1)), "", "", "", ""
            if m:
                mark = f'<span class="n">{m.group(1)}</span>'
                t = re.match(r"^\[([A-Za-z]{2,3})\]\s*(.*)$", rest)
                tag = ""
                if t:
                    tag, rest = f'<span class="tag">{_flag(t.group(1).upper())} {escape(t.group(1).upper())}</span>', t.group(2)
                src, sep, title = rest.partition(" · ")
                if sep and len(src) <= 40 and title:
                    head, rest = f'<div class="src">{tag}{escape(src)}</div>', title
                elif tag:
                    head = f'<div class="src">{tag}</div>'
            else:
                if rest[:1] in _DOTS:
                    style, rest = f' style="border-left-color:{_DOTS[rest[0]]}"', rest[1:].lstrip("️ ").strip()
                mark = '<span class="n d"></span>'
                topic, sep, title = rest.partition(": ")
                if sep and len(topic) <= 60 and title and "http" not in topic:
                    head, rest = f'<div class="src"><span class="tag">{escape(topic)}</span></div>', title
            src2 = ""
            k = rest.rfind(" - ")
            if k > 8 and 0 < len(rest) - k - 3 <= 40 and "http" not in rest[k:]:
                tail, rest = rest[k + 3:], rest[:k]
                known = (m and src.lower().startswith(tail.lower().rstrip("…. "))) if m else False   # «Title - Sourc» cut by the feed
                src2 = "" if known else f' <span class="by">{escape(tail)}</span>'
            item = {"mark": mark, "style": style, "head": head, "body": _inline(rest, lang) + src2, "links": []}
            continue
        close()
        if first:
            out.append(f'<div class="ttl">{_inline(ln, lang)}</div>')
        elif ln.endswith(":") and len(ln) <= 60:
            out.append(f'<div class="sec">{escape(ln[:-1])}</div>')
        else:
            out.append(f'<p>{_inline(ln, lang)}</p>')
        first = False
    close()
    return "".join(out)


RICH_CSS = """.t{word-wrap:break-word;overflow-wrap:anywhere}.t p{margin:6px 0}.ttl{font-weight:700;font-size:17px;margin:0 0 6px}
.sec{font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--acc);border-top:1px solid var(--line);margin:14px 0 8px;padding-top:12px}
.it{display:flex;gap:10px;align-items:flex-start;border-left:3px solid var(--line);background:rgba(128,140,170,.09);border-radius:0 10px 10px 0;padding:9px 10px;margin:0 0 8px}
.it .n{flex:none;width:24px;height:24px;border-radius:50%;background:var(--acc);color:#fff;font-size:13px;font-weight:700;display:flex;align-items:center;justify-content:center}
.it .n.d{display:none}.ib{min-width:0;flex:1}.src{font-size:12px;color:var(--mut);margin:0 0 3px}.tag{display:inline-block;font-weight:700;color:var(--ink);background:rgba(128,140,170,.2);border-radius:6px;padding:1px 7px;margin-right:6px}
.tt{font-weight:600;line-height:1.35}.by{font-weight:400;color:var(--mut);font-size:13px;white-space:nowrap}.by:before{content:"· "}
.odd{color:var(--wrn,#b45309);font-size:13px;font-weight:600}.lk{margin-top:7px;display:flex;gap:6px;flex-wrap:wrap}.lnk{display:inline-block;font-size:13px;font-weight:600;color:var(--acc);text-decoration:none;border:1px solid var(--acc);border-radius:999px;padding:3px 11px}"""

CSS = """:root{--bg:#f3f3f3;--card:#fff;--ink:#1A365D;--mut:#666;--ok:#3b7d20;--okb:#3b7d20;--no:#666;--acc:#7c3aed;--wrn:#b45309;--bad:#c53030;--line:#e3e3e3}
@media (prefers-color-scheme:dark){:root{--bg:#0f1724;--card:#17223a;--ink:#e8eef8;--mut:#9aa6b8;--ok:#6cc644;--acc:#b4a0fb;--wrn:#fbbf24;--bad:#fc8181;--line:#2a3756}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 -apple-system,system-ui,Segoe UI,Arial,sans-serif;padding:0 16px 40px}
header{display:flex;align-items:center;gap:10px;padding:16px 0 8px}header img{width:34px;height:34px;border-radius:8px}h1{font-size:20px;margin:0}
h2{font-size:15px;margin:22px 0 8px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:0 0 10px}
.muted{color:var(--mut);font-size:13px}.big{font-size:22px}.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.b{flex:1;min-width:120px;border:0;background:#666;border-radius:10px;padding:12px 10px;font-size:16px;font-weight:600;color:#fff;cursor:pointer}
.b.y{background:var(--okb)}.b.n{background:var(--no)}.b.w{background:#1A365D}.b.p{background:#2563c9}
.seg{display:flex;border:1px solid var(--line);border-radius:10px;overflow:hidden}.seg button{flex:1;border:0;background:var(--card);color:var(--ink);padding:11px 4px;font-size:15px}
.b.on{box-shadow:0 0 0 3px var(--card),0 0 0 6px #8B5CF6;transform:scale(1.03)}#tst[data-s=work]{color:var(--ok)}#tst[data-s=pause]{color:var(--wrn)}#tst[data-s=noend],#tst[data-s=held]{color:var(--bad)}
.seg button.on{background:#1A365D;color:#fff;font-weight:600}.closed{background:none;border-style:dashed}::placeholder{color:var(--mut);opacity:1}.undo{background:none;border:0;color:var(--acc);font-size:14px;padding:0;margin-top:6px}
details summary{cursor:pointer;color:var(--mut);margin:18px 0 8px}code{font-size:13px;word-break:break-all}label{display:flex;gap:10px;align-items:center;margin-top:12px}
#msg{position:fixed;left:16px;right:16px;bottom:16px;background:#1A365D;color:#fff;border-radius:10px;padding:12px 14px;display:none;z-index:5;align-items:center;justify-content:space-between;gap:12px}
#msg button{background:none;border:1px solid rgba(255,255,255,.6);color:#fff;border-radius:8px;padding:6px 12px;font-size:15px;font-weight:600}
/* iPhone: a date or time field drawn by the system ignores box-sizing and grows past the screen by its own padding */
input[type=date],input[type=time],input[type=month]{-webkit-appearance:none;appearance:none;box-sizing:border-box;min-width:0;max-width:100%;min-height:44px}input::-webkit-date-and-time-value{text-align:left}:where(input[type=date],input[type=time],input[type=month]){border:1px solid var(--line);border-radius:10px;padding:8px;background:var(--card);color:var(--ink)}
/* a phone zooms in on a field whose font is under 16px and stays zoomed after «Send» */
@media (hover:none) and (pointer:coarse){input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=hidden]),textarea,select{font-size:16px!important}}
html,body{overflow-x:hidden;overflow-x:clip;max-width:100%}.card[data-k]{position:relative;touch-action:pan-y;transition:transform .18s ease,opacity .18s ease}
.card.sy{box-shadow:inset 5px 0 0 var(--ok)}.card.sn{box-shadow:inset -5px 0 0 var(--no)}
.card.sy::before,.card.sn::after{position:absolute;top:50%;transform:translateY(-50%);white-space:nowrap;font-weight:700;font-size:15px;opacity:.55}
.card.sy::before{content:attr(data-y);right:100%;margin-right:14px;color:var(--ok)}.card.sn::after{content:attr(data-n);left:100%;margin-left:14px;color:var(--mut)}
.card.go::before,.card.go::after{opacity:1}.card.gone{opacity:0;pointer-events:none;height:0;min-height:0;padding-top:0;padding-bottom:0;margin:0;border-width:0;overflow:hidden}
.boss .bt{font-weight:700;margin:14px 0 6px}.boss .bt:first-child{margin-top:0}.br{display:flex;align-items:center;gap:8px;padding:4px 0}.br .muted{flex:1}.bh2{font-weight:600;white-space:nowrap}
.dot{width:9px;height:9px;border-radius:50%;background:var(--mut);flex:none}.dot.ok{background:var(--ok)}.dot.wait{background:#e0b422}
.bm{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:4px 0}.bm .live{color:var(--ok)}.bm .lnk{flex:none}
.ml{display:block;font-size:12px;color:var(--mut);word-break:break-all;margin:0 0 4px}
.chips{display:flex;gap:6px;flex-wrap:wrap}.chip{border:1px solid var(--line);border-left:4px solid #e0b422;border-radius:8px;padding:4px 9px;font-size:14px}.chip.bad{border-left-color:#d64545}
a.chip.go{color:var(--ink);text-decoration:none;font-weight:600}
/* 0.99.57: dark — every text at least WCAG AA (4.5:1); the brand violet and green get a deeper shade under white text */
:root{color-scheme:light dark}
@media (prefers-color-scheme:dark){.fkn a.on,.b.v,span.u,.it .n,button.s{background:#6d28d9!important}
.chips a.on{background:#2d4a7a!important;color:#fff!important}#at{color:var(--ink)}}""" + RICH_CSS


W2 = {   # 0.41: swipe and the manager's block
    'en': dict(undo_b='Undo', back='Undone — the task is back',
               s_y='✅ done', s_n='⛔ not needed', boss='For the manager', b_work='⏱ At work', b_of='of', b_today='today', b_nomarks='No marks today.',
               b_meet='🎥 Next meeting', b_nomeet='No online meetings with a link in the next 7 days.', b_att='⚠ Needs attention',
               b_calm='Nothing urgent 👍', b_at='as of', b_desk='solved on the dashboard on the office computer', b_live='Now',
               b_today_at='Today {t}', b_tom_at='Tomorrow {t}',
               cats={'systems': 'Systems', 'tasks': 'Rays and tasks', 'bills': 'Invoices', 'mail': 'Mail', 'due': 'Deadlines', 'worktime': 'Work time', 'cameras': 'Cameras', 'meetings': 'Meetings', 'chat': 'Team chat', 'sites': 'Sites', 'content': 'Posts', 'other': 'Other'}),
    'lv': dict(undo_b='Atcelt',
               back='Atcelts — uzdevums ir atpakaļ', s_y='✅ izdarīts', s_n='⛔ nav vajadzīgs', boss='Vadītājam', b_work='⏱ Darbā', b_of='no',
               b_today='šodien', b_nomarks='Šodien atzīmju nav.', b_meet='🎥 Tuvākā tikšanās',
               b_nomeet='Tuvākajās 7 dienās tiešsaistes tikšanos ar saiti nav.', b_att='⚠ Jāpievērš uzmanība', b_calm='Nekā steidzama 👍', b_at='uz',
               b_desk='risina panelī biroja datorā', b_live='Tagad', b_today_at='Šodien {t}', b_tom_at='Rīt {t}',
               cats={'systems': 'Sistēmas', 'tasks': 'Stari un uzdevumi', 'bills': 'Rēķini', 'mail': 'Pasts', 'due': 'Termiņi', 'worktime': 'Darba laiks', 'cameras': 'Kameras', 'meetings': 'Tikšanās', 'chat': 'Komandas čats', 'sites': 'Objekti', 'content': 'Ieraksti', 'other': 'Cits'}),
    'ru': dict(undo_b='Отменить',
               back='Отменено — дело вернулось', s_y='✅ решено', s_n='⛔ не нужно', boss='Для управляющего', b_work='⏱ На работе', b_of='из',
               b_today='сегодня', b_nomarks='Сегодня отметок нет.', b_meet='🎥 Ближайшая встреча', b_nomeet='Онлайн-встреч со ссылкой на 7 дней нет.',
               b_att='⚠ Требует внимания', b_calm='Ничего срочного 👍', b_at='на', b_desk='решается на дашборде на компьютере офиса',
               b_live='Идёт сейчас', b_today_at='Сегодня в {t}', b_tom_at='Завтра в {t}',
               cats={'systems': 'Системы', 'tasks': 'Лучи и задачи', 'bills': 'Счета', 'mail': 'Письма', 'due': 'Сроки', 'worktime': 'Учёт времени', 'cameras': 'Камеры', 'meetings': 'Встречи', 'chat': 'Командный чат', 'sites': 'Объекты', 'content': 'Соцсети', 'other': 'Прочее'}),
}
for _k, _v in W2.items():
    W[_k].update(_v)

W3 = {   # 0.42: the morning audio summary on the page
    'en': dict(au='Morning summary', au_none="🎧 No summary yet", au_wait="Today's summary is not here yet.",
               au_arch='This week', au_today='Today', au_yest='Yesterday', wd=('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')),
    'lv': dict(au='Rīta kopsavilkums', au_none="🎧 Kopsavilkuma vēl nav", au_wait='Šodienas kopsavilkuma vēl nav.',
               au_arch='Šī nedēļa', au_today='Šodien', au_yest='Vakar', wd=('P', 'O', 'T', 'C', 'Pk', 'S', 'Sv')),
    'ru': dict(au='Утренняя сводка', au_none="🎧 Сводки ещё нет", au_wait='Сегодняшней сводки ещё нет.',
               au_arch='Архив недели', au_today='Сегодня', au_yest='Вчера', wd=('Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс')),
}
for _k, _v in W3.items():
    W[_k].update(_v)


W4 = {   # 0.99.54: a calm page
    "en": dict(new_b="🔄 Something new — show"),
    "lv": dict(new_b="🔄 Ir jaunumi — parādīt"),
    "ru": dict(new_b="🔄 Есть новое — показать"),
}
for _k, _v in W4.items():
    W[_k].update(_v)


def L(cfg):
    return W.get(C.lang_of(cfg)) or W["en"]


TS = {    # the person's own state under the three buttons — so a tap is never a guess
    "en": dict(work="▶ At work since {s} · {h}", pause="⏸ Pause since {p} · at work since {s} · {h} worked", done="⏹ Ended at {e} · today {h}",
               noend="Shift of {d} · {s} · the end is not marked", stop="{d} · {s}–{e} · {h}", none="No marks today"),
    "ru": dict(work="▶ Работа идёт с {s} · {h}", pause="⏸ Пауза с {p} · работа с {s} · отработано {h}", done="⏹ Закончил в {e} · сегодня {h}",
               noend="Смена {d} · {s} · окончание не отмечено", stop="{d} · {s}–{e} · {h}", none="Сегодня отметок нет"),
    "lv": dict(work="▶ Darbā kopš {s} · {h}", pause="⏸ Pauze kopš {p} · darbā kopš {s} · nostrādāts {h}", done="⏹ Beidzu {e} · šodien {h}",
               noend="Maiņa {d} · {s} · beigas nav atzīmētas", stop="{d} · {s}–{e} · {h}", none="Šodien atzīmju nav"),
}


def my_feed(cfg, u):
    """The person's feed without the lines that asked for a step which is already made: on a receipt (receipts.line_done),
    on a week (week.line_done). «Still at work?» is never a message here: the question stands at the working time itself, with
    its two answers, and only while it is a question (time_ask)."""
    import still_open
    import worktime
    items = [i for i in C.feed(cfg, u["id"]) if i.get("closed") or i.get("buttons") or not worktime.is_ask(i.get("text"))]
    items = still_open.keep(cfg, items)       # the matter is solved at its source → no card, put off or not
    try:
        if any(WK.GO_RX.match(str(i.get("go") or "")) for i in items):
            items = [i for i in items if i.get("closed") or not WK.line_done(cfg, u, i)]
    except Exception:  # noqa: BLE001 — never breaks the page: the lines stay
        pass
    try:
        if not RC.enabled(cfg) or not any(RC.GO_RX.match(str(i.get("go") or "")) for i in items):
            return items
        P = TC.people(cfg)
        return [i for i in items if i.get("closed") or not RC.line_done(cfg, u["id"], i, P)]
    except Exception:  # noqa: BLE001 — never breaks the page: the lines stay
        return items


def rc_wait(cfg, u):
    """(how many receipts wait for this person's own press, the card that opens them): a receipt that waits for a decision, a
    refund, an explanation or an answer is a thing to decide, also after its line in the messages is gone."""
    try:
        n = RC.waiting(cfg, u["id"]) if RC.enabled(cfg) and RC.can_use(cfg, u["id"]) else 0
        return n, RC.card(cfg, u) if n else ""
    except Exception:  # noqa: BLE001 — never breaks the page
        return 0, ""


def time_now(cfg, u, now=None):
    """The person's own shift right now: {state: work|pause|done|noend|none, text, m (minutes worked), since}."""
    import worktime
    now = now or datetime.datetime.now()
    t = TS.get(C.lang_of(cfg)) or TS["en"]
    try:
        rows = [r for r in worktime.away(cfg, worktime.days(worktime.read(worktime.events_path(cfg)), now, worktime.wcfg(cfg)), now)
                if r["who"] == str(u.get("worktime_who") or u["id"])]
    except Exception:  # noqa: BLE001 — a broken log never breaks the page
        rows = []
    r = rows[-1] if rows else None
    if not r or (r["state"] == "done" and not r["stop"] and now.date().isoformat() not in (r["date"], r.get("end_day"))) or \
            (r["state"] == "noend" and (r["date"] < (now.date() - datetime.timedelta(days=3)).isoformat()
                                        or worktime.noend_seen(worktime.events_path(cfg), r["who"], r))):
        return dict(state="none", text=t["none"], m=0, tpl="", u="")
    lg = C.lang_of(cfg) if C.lang_of(cfg) in worktime.UNITS else "en"
    if r["stop"]:                                 # stopped at midnight: one quiet line on the day it stopped, a new «Start» replaces it
        w = worktime.wcfg(cfg)
        lim = worktime.limit_of(w, w["_plan"].get(r["who"]), worktime._t(f'{r["date"]} {r["start"]}'))
        if lim.date() != now.date():
            return dict(state="none", text=t["none"], m=0, tpl="", u="")
        return dict(state="none", text=t["stop"].format(d=f'{r["date"][8:10]}.{r["date"][5:7]}', s=r["start"], e=f"{lim:%H:%M}", h=worktime.hm(r["worked"], lg)), m=0, tpl="", u="")
    if r["held"]:                                 # a mark on a day of leave: the manager decides
        import shift_check as SC
        s = SC.tx(lg)
        txt = s["since"].format(d=SC.dm(r), s=r["start"]) + f' · {s["kinds"][r["away"]]} · {s["wait_m"]}'
        return dict(state="held", text=txt, m=r["unconf"], tpl="", u="|".join(worktime.UNITS[lg]))
    h = worktime.hm(r["worked"], lg)
    st = r["state"]
    kw = dict(s=r["start"], p=r.get("since", ""), e=r["end"], d=f'{r["date"][8:10]}.{r["date"][5:7]}')
    txt = t[st].format(h=h, **kw)
    # while work goes on, the phone counts the minutes itself: the text with {h} left open + the units
    tpl = t[st].format(h="{h}", **kw) if st == "work" else ""
    return dict(state=st, text=txt, m=r["worked"], tpl=tpl, u="|".join(worktime.UNITS[lg]))


def time_ask(cfg, u):
    """«Still at work?» at the person's own working time — with «▶ Still working» next to «End»; "" when nothing is asked."""
    import worktime
    try:
        if not u["time"] or not (cfg.get("worktime") or {}).get("enabled") or not worktime.asked(worktime.events_path(cfg), u["worktime_who"], w=worktime.wcfg(cfg)):
            return ""
        t = worktime.texts(C.lang_of(cfg))
        return (f'<div id="tq" style="border:2px solid #8B5CF6;border-radius:12px;padding:12px;margin-bottom:10px"><b>{escape(t["remind"].split("?", 1)[0])}?</b>'
                f'<div class="row"><button class="b y" data-t="keep">{escape(t["still"])}</button><button class="b w" data-t="end">{escape(t["stop_now"])}</button></div></div>')
    except Exception:  # noqa: BLE001 — never breaks the page
        return ""


REFRESH_HOURS = (1, 2, 4, 8, 24)


def refresh_mode(cfg):
    """0.99.54, channels.web.refresh: {mode: calm | reload, check_hours: 1}. calm (default) — the page /m never
    reloads by itself while someone looks at it; reload — every 90 s while it is open, as before 0.99.54."""
    r = C.ccfg(cfg)["web"].get("refresh") or {}
    r = r if isinstance(r, dict) else {}
    h = r.get("check_hours", 1)
    ok = isinstance(h, int) and not isinstance(h, bool) and h in REFRESH_HOURS
    return {"mode": "reload" if r.get("mode") == "reload" else "calm", "hours": h if ok else 1}


def _page_v():
    """1.1.32: a fingerprint of the program's page code. A page opened before an update has another one and reloads itself."""
    h = hashlib.sha256()
    here = os.path.dirname(os.path.abspath(__file__))
    for n in sorted(x for x in os.listdir(here) if x.endswith(".py")):
        try:
            with open(os.path.join(here, n), "rb") as f:
                h.update(n.encode("utf-8") + b"\0" + f.read())
        except OSError:
            continue
    return h.hexdigest()[:12]


PAGE_V = _page_v()                                    # once per start: the page and the check always agree


def page_sig(cfg, u):
    """0.99.54: a short fingerprint of what the page of tasks shows (tasks, messages, answers, questions that wait for a
    manager). Read only. Equal fingerprints — nothing new to show."""
    try:
        q = []
        if u.get("manager"):
            import action_gate
            q = [x[0] for x in action_gate.waiting(cfg)] + [x[0] for x in PK.Passkeys(cfg).dev_waiting()]
        raw = json.dumps([my_feed(cfg, u), q, rc_wait(cfg, u)[0], bool(time_ask(cfg, u))], sort_keys=True, default=str, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001 — never breaks the page
        print(f"channels_web: page fingerprint — {str(e)[:80]}", file=sys.stderr)
        raw = ""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- the manager's block (people.<id>.manager: true)
def boss_time(cfg, now):
    """Who is at work: first name, since when, hours today. No surname, no location."""
    if not (cfg.get("worktime") or {}).get("enabled"):
        return None
    try:
        import worktime
        d = worktime.collect(cfg, C.data_dir(cfg), now)
    except Exception:  # noqa: BLE001 — a broken work-time log must not take the page down
        return None
    return dict(now=d["now"], team=d["team"], today=d["today"],
                on=[dict(name=(str(x["name"]).split() or ["—"])[0][:20], state=x["state"], when=x["when"], h=x["h"]) for x in d["on"][:8]])


def boss_meet(cfg, now):
    """The next online meetings (data/meetings.json): only links that pass meeting_links.check again, never a trick link."""
    try:
        import meeting_links
        import ics
        zone = ics.zone(meeting_links.tz_of(cfg))
        if now is None:
            now = datetime.datetime.now(zone).replace(tzinfo=None) if zone else datetime.datetime.now()
        now = now.replace(tzinfo=None)
        items = meeting_links.collect(cfg, C.data_dir(cfg), now, C.lang_of(cfg))["items"]
    except Exception:  # noqa: BLE001
        return []
    t = L(cfg)
    out = []
    for x in items:
        if x.get("warn") or not x.get("url") or x.get("nodate") or not 0 <= x["days"] <= 7:
            continue
        hm = x.get("time") or ""
        try:
            st = datetime.datetime.combine(x["day"], datetime.time.fromisoformat(hm)) if hm else None
        except ValueError:
            st = None
        if st and st < now - datetime.timedelta(hours=1):
            continue                                   # started more than an hour ago
        live = bool(st and st <= now)
        when = t["b_live"] if live else t["b_today_at"].format(t=hm).strip() if x["days"] == 0 else \
            t["b_tom_at"].format(t=hm).strip() if x["days"] == 1 else (x["day"].strftime("%d.%m") + (" " + hm if hm else ""))
        out.append(dict(when=when, live=live, title=x["title"][:70], svc=x["svc"], url=x["url"], sort=(x["days"], hm or "99")))
    return sorted(out, key=lambda m: m["sort"])[:2]


def boss_att(cfg):
    """«Needs attention» from data/channels_brief.json (written by dashboard.py): kind and count only."""
    try:
        with open(C.paths(cfg)["brief"], encoding="utf-8") as f:
            d = json.load(f)
        cats = [dict(cat=str(x["cat"]), n=int(x["n"]), lvl="bad" if x.get("lvl") == "bad" else "warn") for x in d.get("cats", []) if int(x.get("n", 0)) > 0][:10]
        return dict(updated=str(d.get("updated", ""))[:16], cats=cats, total=sum(x["n"] for x in cats))
    except (OSError, ValueError, KeyError, TypeError):
        return None


ATT_GO = {"chat": "/m/chat", "sites": "/m/site", "bills": "/m/invoices", "worktime": "/m/work", "week": "/m/week/team"}   # 0.99.57


def work_on(cfg, u):
    """0.99.57: the tab «🛠 Work» — for the manager when work time is on, and for whoever may ask for a place."""
    try:
        return bool((u.get("manager") and (cfg.get("worktime") or {}).get("enabled")) or (PP.pcfg(cfg) and PP.can_request(cfg, u)))
    except Exception:  # noqa: BLE001
        return False


def work_page(cfg, u, now=None):
    """0.99.57: «🛠 Work» — who is at work now (the manager) and «📍 Confirm place»; the page of tasks keeps the tasks."""
    t = L(cfg)
    h = ""
    if u.get("manager"):
        wt = boss_time(cfg, now or datetime.datetime.now())
        if wt:
            h += f'<h2>{t["boss"]}</h2><div class="card boss">{_work_rows(t, wt)}</div>'
    return h + PP.cards(cfg, u, True)


def _work_rows(t, wt):
    dot = {"work": "ok", "pause": "wait"}
    rows = "".join(f'<div class="br"><span class="dot {dot.get(x["state"], "")}"></span><b>{escape(x["name"])}</b>'
                   f'<span class="muted">{escape(str(x["when"]))}</span><span class="bh2">{escape(str(x["h"]))}</span></div>' for x in wt["on"])
    return (f'<div class="bt">{t["b_work"]} · {int(wt["now"])}' + (f' {t["b_of"]} {int(wt["team"])}' if wt["team"] else "")
            + f' <span class="muted">· {t["b_today"]} {escape(str(wt["today"]))}</span></div>' + (rows or f'<div class="muted">{t["b_nomarks"]}</div>'))


def att_go(cfg, u, cat):
    """0.99.57: «Needs attention» on the phone — a kind leads to the page where it is solved, when this person has that
    page (the same rule as the pinned bar); else None — it is solved on the desk. The brief still carries no text."""
    href = ATT_GO.get(cat)
    try:
        return href if href and any(h == href for h, _, _ in nav_links(cfg, u, "/m")) else None
    except Exception:  # noqa: BLE001
        return None


def boss_block(cfg, now=None, u=None):
    t = L(cfg)
    wt = None if (u and work_on(cfg, u)) else boss_time(cfg, now or datetime.datetime.now())    # 0.99.57: in «🛠 Work» when it is there
    mt, at = boss_meet(cfg, now), boss_att(cfg)
    h = ""
    if wt:
        h += _work_rows(t, wt)
    h += f'<div class="bt">{t["b_meet"]}</div>'
    h += "".join(f'<div class="bm"><div><b class="{"live" if m["live"] else ""}">{escape(m["when"])}</b> · {escape(m["title"])}</div>'
                 f'<a class="lnk" href="{escape(m["url"], True)}" target="_blank" rel="noopener noreferrer">{escape(m["svc"])} ↗</a></div>'
                 f'<a class="ml" href="{escape(m["url"], True)}" target="_blank" rel="noopener noreferrer">{escape(m["url"])}</a>' for m in mt) \
        or f'<div class="muted">{t["b_nomeet"]}</div>'
    if at:
        def chip(x):
            go = att_go(cfg, u, x["cat"]) if u else None
            inner = f'{escape(t["cats"].get(x["cat"], t["cats"]["other"]))} <b>{x["n"]}</b>'
            return (f'<a class="chip {x["lvl"]} go" href="{go}">{inner} ›</a>' if go
                    else f'<span class="chip {x["lvl"]}" title="{escape(t["b_desk"], True)}">{inner}</span>')
        chips = "".join(chip(x) for x in at["cats"])
        h += (f'<div class="bt">{t["b_att"]} · {at["total"]}</div>' + (f'<div class="chips">{chips}</div>' if chips else f'<div class="muted">{t["b_calm"]}</div>')
              + f'<div class="muted" style="margin-top:6px">{t["b_at"]} {escape(at["updated"][11:16] or at["updated"])}</div>')
    return f'<h2>{t["boss"]}</h2><div class="card boss">{h}</div>'


# ---------------------------------------------------------------- the morning audio summary (people.<id>.audio: true)
# The bot writes pulse_<date>.m4a (docs/VOICE.md); the page only reads. The sound is the whole summary, so it is served
# only to a person with audio: true, only with their private key, only for this week (from Monday; 0.99.82). The text is never shown.
AUDIO_RX = re.compile(r"^pulse_(\d{4}-\d{2}-\d{2})\.(m4a|mp3)$")
AUDIO_DAYS = 7
AUDIO_MAX = 60 * 1024 * 1024


def audio_dir(cfg):
    d = os.path.expanduser(str(((cfg.get("telegram") or {}).get("voice") or {}).get("pulse_dir") or ""))
    if d and not os.path.isabs(d) and cfg.get("_path"):
        d = os.path.join(os.path.dirname(cfg["_path"]), d)
    return d if d and os.path.isabs(d) else os.path.join(C.data_dir(cfg), "audio")


def audio_list(cfg, today=None):
    """[{day, file}] newest first; one file a day (m4a before mp3).
    0.99.82: only this week — a week starts on Monday, earlier weeks are not shown (the bot erases their audio)."""
    today = today or datetime.date.today()
    days = min(AUDIO_DAYS, today.weekday() + 1)
    d = audio_dir(cfg)
    try:
        names = os.listdir(d)
    except OSError:
        return []
    best = {}
    for n in names:
        m = AUDIO_RX.match(n)
        if not m:
            continue
        try:
            day = datetime.date.fromisoformat(m.group(1))
        except ValueError:
            continue
        f = os.path.join(d, n)
        try:
            if not (0 <= (today - day).days < days) or os.path.islink(f) or not os.path.isfile(f) or not (0 < os.path.getsize(f) <= AUDIO_MAX):
                continue
        except OSError:
            continue
        if day not in best or n.endswith(".m4a"):
            best[day] = n
    return [dict(day=day, file=best[day]) for day in sorted(best, reverse=True)]


def audio_range(header, n):
    """A Range header → (first, last) | None (no range) | False (cannot be satisfied)."""
    m = re.match(r"^\s*bytes=(\d*)-(\d*)\s*$", header or "")
    if not m or not (m.group(1) or m.group(2)):
        return None
    if m.group(1):
        a, b = int(m.group(1)), min(int(m.group(2)) if m.group(2) else n - 1, n - 1)
    else:
        a, b = max(0, n - int(m.group(2))), n - 1
    return False if a >= n or a > b else (a, b)


def audio_block(cfg, u):
    if not u.get("audio"):
        return ""
    t = L(cfg)
    lst = audio_list(cfg)
    if not lst:
        return f'<h2>{t["au"]}</h2><div class="card muted">{t["au_none"]}</div>'
    today = datetime.date.today()
    q = "?k=" + urllib.parse.quote(u["key"], safe="")

    def lab(x):
        dd = (today - x["day"]).days
        return f'{t["au_today"] if dd == 0 else t["au_yest"] if dd == 1 else t["wd"][x["day"].weekday()]} {x["day"]:%d.%m}'
    x = lst[0]
    arch = "".join(f'<button class="ap{" on" if i == 0 else ""}" data-src="/m/audio/{escape(y["file"], True)}{escape(q, True)}" data-f="{escape(y["file"], True)}" '
                   f'data-l="{escape(lab(y), True)}">▶ {escape(lab(y))}</button>' for i, y in enumerate(lst))
    return (f'<h2>{t["au"]}</h2><div class="card au"><div class="at">🎧 <span id="aul">{escape(lab(x))}</span></div>'
            f'<audio id="au" controls preload="metadata" src="/m/audio/{escape(x["file"], True)}{escape(q, True)}" data-f="{escape(x["file"], True)}"></audio>'
            '<div class="seg sp" id="sp"><button data-r="1" class="on">1×</button><button data-r="1.25">1.25×</button><button data-r="1.5">1.5×</button></div>'
            + ("" if x["day"] == today else f'<div class="muted" style="margin-top:6px">{t["au_wait"]}</div>')
            + (f'<div class="muted" style="margin-top:10px">{t["au_arch"]}</div><div class="aps">{arch}</div>' if len(lst) > 1 else "") + "</div>")


AUDIO_CSS = """.au .at{font-weight:700;margin:0 0 8px}.au audio{width:100%;display:block}.sp{margin-top:8px}.sp button{padding:8px 4px}
.aps{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}.ap{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:6px 12px;font-size:14px}
.ap.on{border-color:var(--acc);color:var(--acc);font-weight:700}"""
CSS += AUDIO_CSS

AUDIO_JS = ("(function(){var a=document.getElementById('au');if(!a)return;var P='fk_pos_',R='fk_rate',N=%s;"
            "function f(){return a.getAttribute('data-f')}"
            "function rate(r){a.playbackRate=r;a.defaultPlaybackRate=r;document.querySelectorAll('#sp button').forEach(function(b){b.classList.toggle('on',+b.getAttribute('data-r')===r)});try{localStorage.setItem(R,r)}catch(e){}}"
            "var r0=1;try{r0=+localStorage.getItem(R)||1}catch(e){}"
            "document.querySelectorAll('#sp button').forEach(function(b){b.onclick=function(){rate(+b.getAttribute('data-r'))}});"
            "a.addEventListener('loadedmetadata',function(){a.playbackRate=a.defaultPlaybackRate;var p=0;try{p=+localStorage.getItem(P+f())||0}catch(e){}if(p>5&&p<a.duration-5)a.currentTime=p});"
            "var lt=0;a.addEventListener('timeupdate',function(){if(Date.now()-lt<3000)return;lt=Date.now();try{localStorage.setItem(P+f(),a.currentTime)}catch(e){}});"
            "a.addEventListener('ended',function(){try{localStorage.removeItem(P+f())}catch(e){}});"
            "a.addEventListener('play',function(){if('mediaSession' in navigator&&window.MediaMetadata){navigator.mediaSession.metadata=new MediaMetadata({title:N+' · '+document.getElementById('aul').textContent,artist:'FLOKTRON',artwork:[{src:'/m/icon.png',sizes:'512x512',type:'image/png'}]})}});"
            "document.querySelectorAll('.ap').forEach(function(b){b.onclick=function(){document.querySelectorAll('.ap').forEach(function(x){x.classList.remove('on')});b.classList.add('on');"
            "a.setAttribute('data-f',b.getAttribute('data-f'));document.getElementById('aul').textContent=b.getAttribute('data-l');a.src=b.getAttribute('data-src');a.defaultPlaybackRate=a.playbackRate;a.play().catch(function(){})}});"
            "rate(r0)})();")


# 0.48: the service worker shows the system notification of the team chat and sets the number on the app icon. The signal
# carries a kind, a number and one fixed line — never a name or message text (scripts/web_push.py, docs/TEAM_CHAT.md).
SW_JS = ("self.addEventListener('fetch',function(){});self.addEventListener('install',function(){self.skipWaiting()});"
         "self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim())});"
         "self.addEventListener('push',function(e){var d={};try{d=e.data?e.data.json():{}}catch(x){}var nt=d.notification||{},b=nt.body||d.b||'',n=+d.n||0;"
         "try{if(navigator.setAppBadge){(n?navigator.setAppBadge(n):navigator.clearAppBadge()).catch(function(){})}}catch(x){}"
         "var o={body:b,tag:'fk-'+(d.k||'m'),data:d.to||'/m/chat'};if(d.k==='c'){o.requireInteraction=true;o.renotify=true;o.vibrate=[500,200,500,200,500]}"
         "e.waitUntil(self.registration.showNotification(nt.title||d.ti||'FLOKTRON',o))});"
         "self.addEventListener('notificationclick',function(e){e.notification.close();var to=e.notification.data||'/m/chat',ab=new URL(to,self.location.origin).href,"
         "go=/^\\/m\\/receipts\\?|\\/c\\?id=|[?&]call=1|#at=/.test(to);e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true})"
         ".then(function(cs){for(var i=0;i<cs.length;i++){var w=cs[i];if('focus' in w){if(go&&w.navigate&&w.url!==ab)return w.navigate(ab).then(function(x){return (x||w).focus()})"
         ".catch(function(){return w.focus()});return w.focus()}}return self.clients.openWindow(ab)}))});")


PAGE_CSP = ("default-src 'none'; script-src 'nonce-{n}'; style-src 'unsafe-inline'; img-src 'self' data: blob:; "
            "media-src 'self' blob:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'")


def page_csp(b):
    """0.67: a second line behind the escaping. Every <script> our own code writes gets a fresh nonce; a script that
    somehow got into the page without one (from a task text, a name) does not run, and nothing goes to another site."""
    n = secrets.token_urlsafe(16)
    return b.replace(b"<script>", f'<script nonce="{n}">'.encode("ascii")), PAGE_CSP.format(n=n)


# 0.99.75: system notifications do not pile up. When a page of this device opens, comes back into view or is closed,
# every FLOKTRON notification still shown on the device is closed — what still waits is on the page and on the app icon.
# Closing on quit is an attempt: the system may end the page first; the next opening clears them for sure.
CLEAR_JS = ("(function(){if(!('serviceWorker' in navigator))return;function clr(){try{navigator.serviceWorker.getRegistrations()"
            ".then(function(rs){rs.forEach(function(r){if(r.getNotifications)r.getNotifications().then(function(ns){ns.forEach(function(n){"
            "try{n.close()}catch(e){}})}).catch(function(){})})}).catch(function(){})}catch(e){}}clr();"
            "document.addEventListener('visibilitychange',function(){if(document.visibilityState==='visible')clr()});"
            "window.addEventListener('focus',clr);window.addEventListener('pagehide',clr);window.addEventListener('beforeunload',clr)})();")


# Pull down to refresh: an app opened from the home screen (iOS «standalone») has no reload of its own — the page pulls
# down and nothing happens. Only in that mode, only from the very top of whatever scrolls under the finger, never while
# something is being typed (the text would be lost) and never inside an open side panel.
PTR_JS = ("(function(){var sa=navigator.standalone===true||(window.matchMedia&&matchMedia('(display-mode: standalone)').matches);"
          "if(!sa||window.__fkptr)return;window.__fkptr=1;var L=(document.documentElement.lang||'en').slice(0,2),"
          "T={ru:['↓ Потяните, чтобы обновить','↻ Отпустите — обновить'],lv:['↓ Velciet, lai atjaunotu','↻ Atlaidiet — atjaunot'],"
          "en:['↓ Pull to refresh','↻ Release to refresh']}[L]||['↓','↻'],y0=null,dy=0,K=70,b=document.createElement('div');"
          "b.style.cssText='position:fixed;left:0;right:0;top:0;z-index:100000;text-align:center;font:600 14px -apple-system,sans-serif;"
          "color:#fff;background:#1A365D;padding:8px 0;transform:translateY(-100%);transition:transform .15s;pointer-events:none';"
          "document.addEventListener('DOMContentLoaded',function(){document.body.appendChild(b)});"
          "function top0(el){for(;el&&el!==document.documentElement;el=el.parentElement){if(el.scrollTop>0)return false;"
          "if(el.closest&&el.closest('.nd-pn,textarea,select,input,[contenteditable]'))return false}return (window.scrollY||document.documentElement.scrollTop||0)<=0}"
          "function typing(){var a=document.activeElement;return !!(a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))}"
          "document.addEventListener('touchstart',function(e){y0=(e.touches.length===1&&!typing()&&top0(e.target))?e.touches[0].clientY:null;dy=0},{passive:true});"
          "document.addEventListener('touchmove',function(e){if(y0===null)return;dy=e.touches[0].clientY-y0;if(dy<=8){b.style.transform='translateY(-100%)';return}"
          "b.textContent=dy>K?T[1]:T[0];b.style.transform='translateY('+(Math.min(dy,K)-K)*0.4+'px)'},{passive:true});"
          "function end(){if(y0!==null&&dy>K){b.textContent=T[1];b.style.transform='translateY(0)';setTimeout(function(){location.reload()},60)}"
          "else b.style.transform='translateY(-100%)';y0=null;dy=0}"
          "document.addEventListener('touchend',end,{passive:true});document.addEventListener('touchcancel',function(){y0=null;dy=0;b.style.transform='translateY(-100%)'},{passive:true})})();")


# The sign-in closed while something was being typed on «Receipts»: after the sign-in the same list opens again (once, within 15 minutes).
# The same way back for a notification opened while the sign-in is closed (team_chat.locked). b.n: the page was opened under an account
# it is not open to (scripts/receipts.py) — it waits for another account, this one stays where it is.
BACK_JS = ("(function(){try{var b=JSON.parse(sessionStorage.getItem('fk-back')||'null');if(b&&b.n&&b.n===@ME@)return;sessionStorage.removeItem('fk-back');"
           "if(b&&Date.now()-b.t<9e5&&/^\\/m\\/receipts(\\/new)?(\\?(g=(mine|team|acc)|id=\\d+))?(#r\\d+)?$/.test(b.u))location.replace(b.u)}catch(e){}})();")


# «← Back» — one on every page of the phone, always the same word, and it returns exactly where the person came from.
# The server writes the link to the page one level up (works without scripts); the trail of this tab (sessionStorage, only
# paths of /m) sends the tap to the previous page and to the same place on it. Weeks, months and years of one page are one step.
BACKBTN_T = {"en": "← Back", "ru": "← Назад", "lv": "← Atpakaļ"}
BACKBTN_CSS = ('a.fkb{display:inline-block;background:#1A365D;color:#fff!important;border-radius:10px;padding:9px 16px;margin:2px 6px 8px 0;font-size:16px;'
             'font-weight:700;line-height:1.2;text-decoration:none}@media print{a.fkb{display:none}}')
BACKBTN_JS = ("(function(){var K='fk-trail',P=location.pathname+location.search,S=[];try{S=JSON.parse(sessionStorage.getItem(K)||'[]')}catch(e){}if(!Array.isArray(S))S=[];"
            "S=S.filter(function(x){return x&&/^\\/m([\\/?]|$)/.test(x.u)});"
            "function same(u){var a=u.split('?');return a[0]+'?'+(a[1]||'').split('&').filter(function(x){return x&&!/^(w|y|m|ym|d)=/.test(x)}).join('&')}"
            "function save(){try{sessionStorage.setItem(K,JSON.stringify(S.slice(-30)))}catch(e){}}"
            "var n=S.length,y=0;if(P==='/m')S=[];else if(n>1&&S[n-2].u===P){S.pop();S.pop()}else if(n&&same(S[n-1].u)===same(P))S.pop();"
            "try{var r=JSON.parse(sessionStorage.getItem('fk-trail-y')||'null');sessionStorage.removeItem('fk-trail-y');if(r&&r.u===P)y=r.y}catch(e){}"
            "S.push({u:P,y:y});save();"
            # a section opened from the pinned bar is not «inside» anything: there is nothing to go back from, the bar is right there
            "var B=[].map.call(document.querySelectorAll('nav.fkn a'),function(a){return a.pathname});"
            "if(S.length<2&&B.indexOf(location.pathname)>=0)document.querySelectorAll('a.fkb').forEach(function(a){a.style.display='none'});"
            "document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('nav.fkn a,a.fkl');if(a&&!e.metaKey&&!e.ctrlKey){S=[];save()}},true);"
            "if(y)setTimeout(function(){scrollTo(0,y)},0);"
            "addEventListener('pagehide',function(){if(!S.length)return;S[S.length-1].y=Math.round(scrollY);save()});"
            "document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a.fkb');if(!a||e.defaultPrevented||e.metaKey||e.ctrlKey||S.length<2)return;"
            "e.preventDefault();var b=S[S.length-2];try{sessionStorage.setItem('fk-trail-y',JSON.stringify(b))}catch(x){}location.href=b.u})})();")


def back_button(cfg, body, path):
    """The first «← …» link of the page becomes «← Back»; a page without one gets it under the pinned bar. The tasks page has none,
    and neither has the first page of a guest (a guest has no tasks page)."""
    if path == "/m" or "</header>" not in body:
        return body
    links = body.partition('<nav class="fkn"')[2].partition("</nav>")[0]      # plain search: the page also carries text people typed
    home = links.partition('<a href="')[2].partition('"')[0]
    if not home:
        return body
    t = BACKBTN_T.get(C.lang_of(cfg)) or BACKBTN_T["en"]
    top, rest = body.split("</header>", 1)
    m = re.search(r'<a (?:class="lk" )?href="(/m(?:/(?!week/year)[^"]*)?)">←[^<]*</a>', rest[:rest.find("<script") if "<script" in rest else None])
    if m:
        rest = rest[:m.start()] + f'<a class="fkb" href="{m.group(1)}">{t}</a>' + rest[m.end():]
    elif path != urllib.parse.urlsplit(home).path:
        up = path.rsplit("/", 1)[0] if path.count("/") > 2 else "/m"
        if up == "/m" and 'href="/m" class=' not in links:
            up = home
        rest = f'<div class="fkbw"><a class="fkb" href="{escape(up, True)}">{t}</a></div>' + rest
    else:
        return body
    return top + f"</header><style>{BACKBTN_CSS}</style>" + rest


def with_clear(inner):
    """0.99.75: a page with its own nonce script (team chat) gets the clearing inside it; any other page gets its own
    <script>, which page_csp() gives a nonce."""
    m = re.search(r'<script nonce="[\w\-]+">', inner)
    return inner[:m.end()] + CLEAR_JS + PTR_JS + BACKBTN_JS + inner[m.end():] if m else inner + "<script>" + CLEAR_JS + PTR_JS + BACKBTN_JS + "</script>"


def shell(cfg, title, inner, head=""):
    return (f'<!DOCTYPE html><html lang="{escape(C.lang_of(cfg))}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
            f'<title>FLOKTRON · {escape(title)}</title><link rel="icon" href="/m/icon.svg"><link rel="apple-touch-icon" href="/m/icon.png">'
            f'{head}<style>{CSS}{LO.CSS}</style></head><body><header><img src="/m/icon.png" alt=""><h1>FLOKTRON</h1></header>{with_clear(inner)}'
            '<div id="msg"></div></body></html>')


# 0.88.6: the pinned bar on the phone — the logo and the quick links stay on top while the page scrolls, in the style of
# the pinned bar of the desk (0.88.4): a dark blue strip, white buttons, the open section in violet, «🔴 Urgent · N» first.
# Only links: what a person may open is still decided by each section itself.
HDR = '<header><img src="/m/icon.png" alt=""><h1>FLOKTRON</h1></header>'
NAV_T = {
    'en': dict(week='🗓 Week', work='🛠 Work', books='📒 Accounting', receipts='🧾 Receipts', tasks='🏠 Today', chat='💬 Chat', team='👥 Team', nodes='🧩 My groups', me='👤 About me', sites='🏗 Sites', partners='🤝 Partners', invoices='🧾 Invoices', urgent='🔴 {n}', nav='Sections'),
    'lv': dict(week='🗓 Nedēļa', work='🛠 Darbs', books='📒 Grāmatvedība', receipts='🧾 Čeki', tasks='🏠 Šodien', chat='💬 Čats', team='👥 Komanda', nodes='🧩 Manas grupas', me='👤 Par mani', sites='🏗 Objekti', partners='🤝 Partneri', invoices='🧾 Rēķini', urgent='🔴 {n}', nav='Sadaļas'),
    'ru': dict(week='🗓 Неделя', work='🛠 Работа', books='📒 Бухгалтерия', receipts='🧾 Чеки', tasks='🏠 Сегодня', chat='💬 Связь', team='👥 Команда', nodes='🧩 Мои группы', me='👤 О себе', sites='🏗 Объекты', partners='🤝 Партнёры', invoices='🧾 Счета', urgent='🔴 {n}', nav='Разделы'),
}
NAV_CSS = ('.fkh{position:-webkit-sticky;position:sticky;top:0;z-index:40;display:flex;align-items:center;gap:8px;'
           'margin:0 -16px 10px;padding:8px 0 8px 12px;background:#1A365D;color:#fff;box-shadow:0 2px 10px rgba(0,0,0,.18)}'
           '.fkh .fkl{display:flex;align-items:center;gap:8px;flex:none;color:#fff;text-decoration:none}'
           '.fkh img{width:30px;height:30px;border-radius:8px;flex:none}.fkh h1{font-size:17px;margin:0;color:#fff;letter-spacing:.02em}'
           '.fkn{flex:1;min-width:0;display:flex;gap:6px;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;padding:2px 12px 3px 2px;'
           '-webkit-mask-image:linear-gradient(to right,#000 90%,transparent);mask-image:linear-gradient(to right,#000 90%,transparent)}'
           '.fkn::-webkit-scrollbar{display:none}'
           '.fkn a{flex:none;background:#fff;color:#1A365D;border-radius:8px;padding:7px 11px;font-size:14px;font-weight:600;line-height:1.2;'
           'text-decoration:none;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,.25)}'
           '.fkn a.on{background:#7c3aed;color:#fff}.fkn a.u{background:#dc2626;color:#fff}'
           '.fkt{flex:none;color:#fff;text-decoration:none;font-size:19px;line-height:1;padding:6px 12px 6px 2px}'
           '@media (max-width:519px){.fkh h1{display:none}}'
           'html{scroll-padding-top:64px}'
           # iOS 15 Safari has no overflow-x:clip; «hidden» on both html and body makes body a scroll box and the bar scrolls away
           '@supports not (overflow-x:clip){html{overflow-x:visible!important}}')


def nav_links(cfg, u, path):
    """The quick links this person has: [(href, label, kind)], kind "u" = urgent. A fault in a section only drops its link."""
    t = NAV_T.get(C.lang_of(cfg)) or NAV_T["en"]
    pid, out = u["id"], []
    try:
        chat = TC.enabled(cfg) and pid in TC.people(cfg)
    except Exception:  # noqa: BLE001
        chat = False
    if chat:
        try:
            ur = TC.urgent_open(cfg, pid)
            if ur:
                out.append(("/m/chat/c?id=" + urllib.parse.quote(str(ur[0]["cid"])), t["urgent"].format(n=ur[0]["from"] + (f" +{len(ur) - 1}" if len(ur) > 1 else "")), "u"))   # 1.0.8: who sent it
        except Exception:  # noqa: BLE001
            pass
    try:
        guest = bool(TC.is_guest(TC.people(cfg).get(pid)))  # 0.87: a guest of a vehicle has no page of tasks
    except Exception:  # noqa: BLE001
        guest = False
    if not guest:
        out.append(("/m", t["tasks"], ""))
    if chat:
        out.append(("/m/chat", t["chat"], ""))
    for ok, href, key in ((lambda: not guest and work_on(cfg, u), "/m/work", "work"),   # 0.99.57: who is at work and «Confirm place» — a tab of its own
                          (lambda: WK.enabled(cfg) and (u["id"] in WK.people(cfg) or bool(WK.my_people(cfg, u))), "/m/week" if u.get("time") else "/m/week/team", "week"),   # «🗓 Week»: hours, approval, pay status
                          (lambda: chat and bool(ST.card(cfg, u)), "/m/site", "sites"),
                          (lambda: chat and not guest and RC.enabled(cfg), "/m/receipts", "receipts"),   # 1.0: hand in a receipt, confirm, refund   # only with a site to see or to manage — as the card
                          (lambda: not guest and bool(u.get("manager")) and TM.phone_on(cfg), "/m/team", "team"),   # 0.88.1
                          (lambda: not guest and TM.is_lead(u) and TM.phone_on(cfg), "/m/nodes", "nodes"),   # a head / crew leader: their own groups
                          (lambda: not guest and PT.enabled(cfg) and bool(u.get("manager")), "/m/partners", "partners"),
                          (lambda: not guest and BK.tab(cfg, u), "/m/books", "books"),   # 1.0: invoices, receipts and the month behind one tab
                          (lambda: not guest and chat, "/m/me", "me")):
        try:
            if ok():
                out.append((href, t[key], ""))
        except Exception:  # noqa: BLE001
            pass
    return out


def nav_bar(cfg, u, path):
    """The pinned bar: the logo (home = the tasks page) and the quick links; the open section is marked."""
    t = NAV_T.get(C.lang_of(cfg)) or NAV_T["en"]
    links = nav_links(cfg, u, path)
    cur = next((h for h, _, k in links if not k and h != "/m" and (path == h or path.startswith(h + "/"))), "/m" if path == "/m" else "")
    a = "".join(f'<a href="{escape(h, True)}" class="{"u" if k else ("on" if h == cur else "")}"'
                + (' aria-current="page"' if h == cur and not k else "") + f'>{escape(x)}</a>' for h, x, k in links)
    return (f'<style>{NAV_CSS}</style><header class="fkh"><a class="fkl" href="/m" aria-label="FLOKTRON"><img src="/m/icon.png" alt="">'
            f'<h1>FLOKTRON</h1></a><nav class="fkn" aria-label="{escape(t["nav"], True)}">{a}</nav></header>')

# 0.99.57: the theme of the page, chosen on the phone — 🌓 as the phone (default) → ☀️ light → 🌙 dark. The choice is a cookie
# (fk_th, only the look, no data); the server turns the dark rules on or off while it sends the page, so it works the same
# on the pages with a strict script policy, before any script runs and without a flash.
THEMES = ("auto", "light", "dark")
THEME_T = {"en": {"auto": "Theme: as the phone", "light": "Theme: light", "dark": "Theme: dark"},
           "ru": {"auto": "Тема: как на телефоне", "light": "Тема: светлая", "dark": "Тема: тёмная"},
           "lv": {"auto": "Tēma: kā tālrunī", "light": "Tēma: gaiša", "dark": "Tēma: tumša"}}
THEME_ICO = {"auto": "🌓", "light": "☀️", "dark": "🌙"}
_DARK_Q = ("@media (prefers-color-scheme:dark)", "@media (prefers-color-scheme: dark)", "@media(prefers-color-scheme:dark)")


def theme_of(cookie):
    m = re.search(r"(?:^|;\s*)fk_th=(auto|light|dark)(?:;|$)", str(cookie or ""))
    return m.group(1) if m else "auto"


def theme_back(referer):
    """Back to the same page — only a path of /m on this server; anything else → /m."""
    r = urllib.parse.urlsplit(str(referer or ""))
    back = r.path + ("?" + r.query if r.query else "")
    if not (r.path == "/m" or r.path.startswith("/m/")) or r.path.startswith("/m/theme") or "//" in back or re.search(r"[\x00-\x20\\]", back):
        return "/m"
    return back[:400]


def theme_apply(cfg, body, m):
    """The dark rules always on (dark) or never (light); the 🌓 / ☀️ / 🌙 link in the pinned bar."""
    if m != "auto":
        for q in _DARK_Q:
            body = body.replace(q, "@media all" if m == "dark" else "@media not all")
        body = body.replace("color-scheme:light dark", "color-scheme:" + m)
    if '<nav class="fkn"' in body and 'class="fkt"' not in body:
        tt = escape((THEME_T.get(C.lang_of(cfg)) or THEME_T["en"])[m], True)
        body = body.replace("</nav></header>", f'</nav><a class="fkt" href="/m/theme" title="{tt}" aria-label="{tt}">{THEME_ICO[m]}</a></header>', 1)
    return body


# 0.68.1: Android — the manifest with the person's key on every page, and a note inside another app's built-in browser
INAPP_RX = re.compile(r"; wv\)|Telegram|FBAN|FBAV|Instagram", re.I)


def inapp(h):
    """The page is open in another app's built-in browser (a messenger and the like), not in Chrome or Safari:
    no notifications, no home-screen icon, no install there."""
    try:
        return bool(INAPP_RX.search(h.headers.get("User-Agent") or ""))
    except Exception:
        return False


IOS_RX = re.compile(r"iPhone|iPad|iPod")
PREVIEW_RX = re.compile(r"^WhatsApp/|TelegramBot|facebookexternalhit|Facebot|Twitterbot|Slackbot|Discordbot|LinkedInBot|SkypeUriPreview", re.I)


def ios_inapp(ua):
    """0.99.11: an iPhone app's own built-in browser (WhatsApp, Telegram, Viber and the like): WebKit without the «Safari/»
    word Safari, Chrome and Firefox for iPhone all carry, or a known in-app marker. Not perfect — an app that opens Safari's
    own view looks like Safari; the Home Screen note below catches those."""
    if not IOS_RX.search(ua or ""):
        return False
    return bool(INAPP_RX.search(ua)) or ("AppleWebKit" in ua and "Safari/" not in ua)


def note_key(h):
    """Which note goes on top of the page: «inapp», «inapp_ios» (0.99.11), «samsung» (its home-screen app is built for an
    old Android and Google Play Protect may block it — Chrome's is not) or none."""
    try:
        if ios_inapp(h.headers.get("User-Agent") or ""):
            return "inapp_ios"
    except Exception:
        pass
    if inapp(h):
        return "inapp"
    try:
        return "samsung" if "SamsungBrowser" in (h.headers.get("User-Agent") or "") else ""
    except Exception:
        return ""


def home_note(t, h):
    """0.99.11: an iPhone in Safari, the page not on the Home Screen → no notifications at all on iOS. The page itself knows
    (navigator.standalone), so the note is hidden and shown by the phone; «Hide» keeps it away on this phone."""
    try:
        ua = h.headers.get("User-Agent") or ""
        if not IOS_RX.search(ua):
            return ""
        m = re.search(r"OS (\d+)[_.](\d+)", ua)
        if m and (int(m.group(1)), int(m.group(2))) < (16, 4):   # below iOS 16.4 the icon brings no notifications (0.99.10 says so in the chat settings)
            return ""
    except Exception:
        return ""
    return (f'<div class="card" id="fkhome" style="display:none;border-left:4px solid #8B5CF6">{t["home_ios"]} '
            f'<button class="b" id="fkhomex" style="margin-top:8px">{escape(t["hide"])}</button></div>'
            "<script>(function(){var d=document.getElementById('fkhome');if(!d||navigator.standalone!==false)return;"
            "try{if(localStorage.getItem('fk_home_x'))return}catch(e){}d.style.display='';"
            "document.getElementById('fkhomex').onclick=function(){d.style.display='none';try{localStorage.setItem('fk_home_x','1')}catch(e){}}})();</script>")


def manifest(u):
    """The install card — Samsung Internet and older Chrome want a 192 and a 512 icon, an id and a lang to call the page an app."""
    return {"id": "/m", "name": "FLOKTRON", "short_name": "FLOKTRON", "lang": "en", "dir": "ltr",
            "start_url": f"/m?k={u['key']}", "scope": "/m", "display": "standalone", "orientation": "portrait",
            "background_color": "#f3f3f3", "theme_color": "#1A365D",
            "icons": [{"src": "/m/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                      {"src": "/m/icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}]}


def man_head(u):
    """«Install app» / «Add to Home Screen» from any page gives an icon that opens with the key."""
    return (f'<link rel="manifest" href="/m/manifest.webmanifest?k={escape(u["key"], True)}"><meta name="theme-color" content="#1A365D">'
            '<meta name="apple-mobile-web-app-capable" content="yes">')


def arh_bits(t, it):
    """1.1.26: on a closed card — «📦 To sort out» with a short note; on one already put aside — the note and «↩ Back to closed».
    Undo of the press itself stays only on a card that is not put aside (one step back at a time)."""
    a = it.get("arh")
    if a:
        note = f'<div class="t" style="margin-top:6px">📦 {escape(str(a.get("comment") or ""))}</div>' if a.get("comment") else ""
        return f'{note}<button class="undo" data-aru="1" style="margin-right:14px">{t["a_back"]}</button>'
    return (f'<button class="undo" data-ar="1" style="margin-right:14px">{t["a_btn"]}</button>'
            f'<div class="row ar" style="display:none"><input maxlength="{C.ARH_NOTE_MAX}" placeholder="{escape(t["a_ph"], True)}" style="flex:1;min-width:0">'
            f'<button class="b p" data-arok="1" style="flex:0 0 auto;min-width:0">📦</button></div><button class="undo" data-a="u">{t["undo"]}</button>')


def card(cfg, it, chat=False, later=None):
    t = L(cfg)
    b = it.get("buttons") or []
    ts = str(it.get("ts", ""))
    txt = f'<div class="t">{rich(it["text"], C.lang_of(cfg))}</div><div class="muted">{escape(ts[8:10])}.{escape(ts[5:7])} {escape(ts[11:16])}</div>'
    p0 = C.parse(b[0][1]) if b else None
    if not p0:
        return info_card(cfg, it, txt, later)
    k = escape(f"{p0[0]}:{p0[1]}", True)
    cl = it.get("closed")
    if cl:
        return (f'<div class="card closed" data-k="{k}">{txt}<div class="muted">{t["c_y"] if cl["ans"] == "y" else t["c_n"]} · '
                f'{escape(str(cl.get("ts", ""))[11:16])} {escape(t["by"].get(cl.get("by"), ""))}</div>{arh_bits(t, it)}</div>')
    if it.get("later"):          # 0.99.36: put off — only «bring back now»
        return (f'<div class="card closed" data-k="{k}">{txt}<div class="muted">{t["z_until"]} {escape(it["later"][8:10])}.{escape(it["later"][5:7])}</div>'
                f'<button class="undo" data-zu="1">{t["z_back"]}</button></div>')
    btns = "".join(f'<button class="b {C.parse(d)[2]}" data-a="{C.parse(d)[2]}">{escape(lab)}</button>' for lab, d in b if C.parse(d))
    if later is True:            # the manager: any term, no limit
        btns += ('<button class="b" data-z="1" style="flex:0 0 56px;min-width:56px;background:#e8edf5;color:#1A365D;border:1px solid #b9c4d4">💤</button></div><div class="row zr" style="display:none">'
                 + "".join(f'<button class="b p" data-zd="{n}" style="min-width:0">{t[x]}</button>' for n, x in ((1, "z1"), (3, "z3"), (7, "z7"))))
    elif later:                  # (limit, used): until tomorrow only, while tries are left
        left = later[0] - later[1].get(f"{p0[0]}.{p0[1]}", 0)
        btns += (f'<button class="b" data-zd="1" style="flex:0 0 auto;min-width:0;background:#e8edf5;color:#1A365D;border:1px solid #b9c4d4">{t["z_tom"]} · {left}</button>' if left > 0
                 else f'</div><div class="muted" style="margin-top:6px">{t["z_no"]}')
    talk = (f'<a href="/m/chat/k?t={urllib.parse.quote(f"{p0[0]}:{p0[1]}")}" style="display:block;margin-top:10px;color:var(--acc);text-decoration:none;'
            f'font-weight:600">{TC.tx(cfg)["write_task"]}</a>') if chat else ""        # 0.44: a conversation about this very task
    if chat and p0[0] == "chat":                                                     # 0.99.78: «👁 Seen» on the card of a task from the chat
        ct = TC.tx(cfg)
        try:
            at = TC.task_seen_at(cfg, p0[1])
        except Exception:  # noqa: BLE001 — the card shows without it
            at = None
        seen = (f'<div class="muted" style="margin-top:10px">{escape(ct["st_seen"].format(t=at))}</div>' if at else
                f'<button class="b" data-uv="1" data-ok="{escape(ct["js"]["tk_ok"], True)}" style="flex:0 0 auto;min-width:0;margin-top:10px;background:var(--okb);padding:6px 14px">'
                f'{escape(ct["js"]["tk_btn"])}</button>')
        talk = seen + talk
    return f'<div class="card" data-k="{k}" data-y="{escape(t["s_y"], True)}" data-n="{escape(t["s_n"], True)}">{txt}<div class="row">{btns}</div>{talk}</div>'


def info_card(cfg, it, txt, later=None):
    """0.99.83: a plain message (no buttons) — «🗄 Remove» and «💤 later», swipe right removes; it comes back with «undo».
    A line without an id (an old feed) stays a plain card."""
    iid = str(it.get("id") or "")
    if not C.INF_ID_RX.match(iid):
        return f'<div class="card">{txt}</div>'
    t = L(cfg)
    k = escape("inf:" + iid, True)
    cl = it.get("closed")
    if cl:
        return (f'<div class="card closed" data-k="{k}" data-i="1">{txt}<div class="muted">{t["i_gone"]} · {escape(str(cl.get("ts", ""))[11:16])}</div>'
                f'{arh_bits(t, it)}</div>')
    if it.get("later"):
        return (f'<div class="card closed" data-k="{k}" data-i="1">{txt}<div class="muted">{t["z_until"]} {escape(it["later"][8:10])}.{escape(it["later"][5:7])}</div>'
                f'<button class="undo" data-zu="1">{t["z_back"]}</button></div>')
    btns = f'<button class="b y" data-a="y" style="background:#1A365D">{escape(t["i_rm"])}</button>'
    go = str(it.get("go") or "")
    if TC.GO_ANY.match(go):                        # a line of the team chat (a private message, an urgent one, a question) — straight to that conversation
        btns = f'<a class="b" href="{escape(go, True)}" style="background:#7c3aed;text-decoration:none;text-align:center">{escape(TC.tx(cfg)["wake_open"])}</a>' + btns
    elif RC.GO_RX.match(go) and RC.enabled(cfg):   # 1.0: a line about a receipt opens the list where the person can react
        btns = f'<a class="b" href="{escape(go, True)}" style="background:#7c3aed;text-decoration:none;text-align:center">{escape(RC.tx(cfg)["go_open"])}</a>' + btns
    elif WK.GO_RX.match(go) and WK.enabled(cfg):   # 1.1.0: a line about a week opens «My week» or «Team week», where the person acts
        btns = f'<a class="b" href="{escape(go, True)}" style="background:#7c3aed;text-decoration:none;text-align:center">{escape(WK.GO_T.get(C.lang_of(cfg)) or WK.GO_T["en"])}</a>' + btns
    if later is True:
        btns += ('<button class="b" data-z="1" style="flex:0 0 56px;min-width:56px;background:#e8edf5;color:#1A365D;border:1px solid #b9c4d4">💤</button></div><div class="row zr" style="display:none">'
                 + "".join(f'<button class="b p" data-zd="{n}" style="min-width:0">{t[x]}</button>' for n, x in ((1, "z1"), (3, "z3"), (7, "z7"))))
    return f'<div class="card" data-k="{k}" data-i="1">{txt}<div class="row">{btns}</div></div>'


ACT_T = {"en": ("🔐 Waiting for your «yes»", "✅ Allow", "⛔ No", "Asked on the company computer. The answer is signed by this phone (Face ID / fingerprint / code). If it was not you — «No».", "Done ✓", "Not confirmed"),
         "lv": ("🔐 Gaida jūsu «jā»", "✅ Atļaut", "⛔ Nē", "Pieprasīts uzņēmuma datorā. Atbildi paraksta šis tālrunis (Face ID / pirksta nospiedums / kods). Ja tas nebijāt jūs — «Nē».", "Gatavs ✓", "Nav apstiprināts"),
         "ru": ("🔐 Ждёт вашего «да»", "✅ Разрешить", "⛔ Нет", "Запрошено на компьютере фирмы. Ответ подписывает этот телефон (Face ID / отпечаток / код). Если это не вы — «Нет».", "Готово ✓", "Не подтверждено")}


def act_card(cfg, u):
    """0.72: questions of scripts/action_gate.py for a manager — «Allow / No», each answer signed by the phone."""
    try:                                              # a manager in force answers also after config.yaml took them off the list
        import action_gate
        items = action_gate.waiting(cfg) if action_gate.may_answer(cfg, u["id"]) else []
    except Exception as e:  # noqa: BLE001
        print(f"channels_web: action_gate — {str(e)[:80]}", file=sys.stderr)
        items = []
    if not u.get("manager"):
        items = [x for x in items if x[0] == action_gate.held_id(cfg)]
    if not u.get("manager") and not items:
        return ""
    try:                                              # 0.99.26: a new device of a manager waits for a device already added
        pks = PK.Passkeys(cfg)
        dev, dnote = pks.dev_waiting(), pks.m()["note"]
    except Exception as e:  # noqa: BLE001
        print(f"channels_web: passkey — {str(e)[:80]}", file=sys.stderr)
        dev, dnote = [], ""
    try:                                              # 1.1.30: a debugger's access ends soon — extend or not, signed too
        import debugger_terms
        term, tnote = debugger_terms.waiting(C.data_dir(cfg), C.lang_of(cfg), term_days(cfg)), debugger_terms.T(C.lang_of(cfg))["note"]
    except Exception as e:  # noqa: BLE001
        print(f"channels_web: debugger term — {str(e)[:80]}", file=sys.stderr)
        term, tnote = [], ""
    items = (dev + term if u.get("manager") else []) + items
    if not items:
        return ""
    h, yes, no, note, done, fail = ACT_T.get(C.lang_of(cfg)) or ACT_T["en"]
    rows = "".join(f'<div class="card" data-actc="{escape(aid, True)}" style="border:2px solid #8B5CF6;position:relative">'
                   f'<button type="button" data-actx="{escape(aid, True)}" aria-label="×" style="position:absolute;top:6px;right:8px;border:0;background:none;'
                   f'font-size:22px;line-height:1;color:var(--mut,#717171);padding:4px 8px">×</button><b style="display:block;padding-right:34px">{escape(what)}</b><div class="t" style="white-space:pre-line">{escape(text)}</div>'
                   f'<div class="muted" style="margin:8px 0">{escape(dnote if aid[:2] in ("d-", "o-") else tnote if aid.startswith("t-") else note)}</div><div class="row">'
                   f'<button class="b y" data-act="{escape(aid, True)}" data-ans="y">{escape(yes)}</button>'
                   f'<button class="b n" data-act="{escape(aid, True)}" data-ans="n">{escape(no)}</button></div>'
                   f'<div class="muted" data-actm="{escape(aid, True)}"></div></div>' for aid, _fp, what, text in items)
    js = ("<script>(function(){var K=" + PK._js(u["key"]) + ",D=" + PK._js(done) + ",F=" + PK._js(fail) + ";" + PK.JS_B64 + "var W=document.getElementById('fkact');"
          "document.querySelectorAll('button[data-act]').forEach(function(b){b.onclick=function(){var id=b.getAttribute('data-act'),"
          "an=b.getAttribute('data-ans'),m=document.querySelector('[data-actm=\"'+id+'\"]'),cd=b.closest('[data-actc]'),bs=cd.querySelectorAll('button[data-act]');"
          "function lock(v){bs.forEach(function(x){x.disabled=v})}lock(true);m.textContent='…';"
          "fp('/m/act/opts',{id:id,ans:an}).then(function(o){if(!o.ok){m.textContent=o.err||F;lock(false);return}"
          "return navigator.credentials.get({publicKey:{challenge:u2b(o.challenge),rpId:o.rpId,userVerification:'required',timeout:60000,"
          "allowCredentials:o.allow.map(function(i){return{type:'public-key',id:u2b(i)}})}}).then(function(c){var r=c.response;"
          "return fp('/m/act/answer',{act:id,ans:an,id:c.id,clientDataJSON:b2u(r.clientDataJSON),authenticatorData:b2u(r.authenticatorData),signature:b2u(r.signature)})})"
          ".then(function(x){if(x&&x.ok){m.textContent=D;m.style.cssText='font-weight:600;color:'+(an==='y'?'var(--ok)':'var(--mut)');"
          "bs.forEach(function(q){q.style.display='none'});setTimeout(function(){cd.remove();if(!W.querySelector('[data-actc]'))W.remove()},1400)}"
          "else if(x){m.textContent=x.err||F;lock(false)}})})"
          ".catch(function(){m.textContent=F;lock(false)})}});"
          # «×» or a swipe aside puts the card away on this phone until the app is opened again — the question itself keeps waiting
          "var H={};try{H=JSON.parse(sessionStorage.getItem('fk-act-hid')||'{}')}catch(e){}"
          "function hide(id){H[id]=1;try{sessionStorage.setItem('fk-act-hid',JSON.stringify(H))}catch(e){}var c=W.querySelector('[data-actc=\"'+id+'\"]');if(c)c.style.display='none';"
          "if(!W.querySelector('[data-actc]:not([style*=\"display: none\"])'))W.style.display='none'}"
          "W.querySelectorAll('[data-actc]').forEach(function(c){var id=c.getAttribute('data-actc'),x0=null,dx=0;if(H[id])hide(id);"
          "c.querySelector('[data-actx]').onclick=function(){hide(id)};"
          "c.addEventListener('touchstart',function(e){x0=e.touches.length===1?e.touches[0].clientX:null;dx=0},{passive:true});"
          "c.addEventListener('touchmove',function(e){if(x0===null)return;dx=e.touches[0].clientX-x0;if(Math.abs(dx)>24){c.style.transform='translateX('+dx+'px)';c.style.opacity=String(Math.max(.3,1-Math.abs(dx)/260))}},{passive:true});"
          "c.addEventListener('touchend',function(){if(Math.abs(dx)>120)hide(id);c.style.transform='';c.style.opacity='';x0=null;dx=0},{passive:true})})"
          "})();</script>")
    return f'<div id="fkact"><h2>{escape(h)}</h2>' + rows + js + "</div>"


def term_days(cfg):
    """telegram.debuggers.days — by how many days «Allow» extends a debugger's access (1.1.30)."""
    try:
        return max(1, min(int((((cfg.get("telegram") or {}).get("debuggers") or {}).get("days")) or 30), 365))
    except (TypeError, ValueError, AttributeError):
        return 30


def act_api(cfg, pk, u, op, d):
    """POST /m/act/opts | /m/act/answer → (code, dict). Only a manager, only for a question that waits, only with a
    signature of that manager's phone under exactly this action and this answer."""
    import action_gate
    fail = (ACT_T.get(C.lang_of(cfg)) or ACT_T["en"])[5]
    aid, ans = str(d.get("act" if op == "answer" else "id") or ""), str(d.get("ans") or "")
    if aid.startswith("t-"):                          # 1.1.30: a debugger's access ends soon
        import debugger_terms
        pool = debugger_terms.waiting(C.data_dir(cfg), C.lang_of(cfg), term_days(cfg)) if u.get("manager") else []
    else:
        pool = pk.dev_waiting() if aid[:2] in ("d-", "o-") else action_gate.waiting(cfg)
    item = next((x for x in pool if x[0] == aid), None)
    gate = u.get("manager") or (item and aid == action_gate.held_id(cfg))     # a change of the managers: those in force answer
    if not gate or not item or ans not in ("y", "n") or not action_gate.may_answer(cfg, u["id"]):
        return 403, {"ok": False, "err": fail}
    if op == "opts":
        o = pk.act_opts(u["id"], aid, item[1], ans)
        return (200, o) if o else (400, {"ok": False, "err": fail})
    if op == "answer":
        with pk.lock:
            creds = pk.load()["creds"].get(u["id"], [])
        rp, origin = pk.rp()
        sig = {k: str(d.get(k) or "")[:4000] for k in ("id", "clientDataJSON", "authenticatorData", "signature")}
        if not PK.act_signed(creds, rp, origin, aid, item[1], ans, sig):
            return 403, {"ok": False, "err": fail}
        if aid.startswith("t-"):                      # 1.1.30: the signed answer moves the date, or leaves it to end
            p = debugger_terms.answer(C.data_dir(cfg), aid, ans, term_days(cfg))
            return (200, {"ok": True}) if p else (403, {"ok": False, "err": fail})
        if aid.startswith("d-"):                      # 0.99.26: a new device — allowed by a manager's device already added
            return (200, {"ok": True}) if pk.decide(aid[2:], ans == "y") else (403, {"ok": False, "err": fail})
        if aid.startswith("o-"):                      # the old device of a person — turned off by the manager's signature
            return (200, {"ok": True}) if pk.off_decide(aid[2:], ans == "y") else (403, {"ok": False, "err": fail})
        C.record(cfg, "act", aid, ans, "page", u["id"], pk=sig)
        return 200, {"ok": True}
    return 404, {"ok": False}


def extra_cards(cfg, u):
    """0.49: the card of the sites at the top of the tasks page (0.51: and of the partners). A fault in it never hides the tasks."""
    out = ""
    for mod in (ST, PT, IP):
        try:
            out += mod.card(cfg, u, C.data_dir(cfg)) if mod is IP else mod.card(cfg, u)
        except Exception as e:  # noqa: BLE001
            print(f"channels_web: {mod.__name__} card — {str(e)[:80]}", file=sys.stderr)
    try:
        out += TM.phone_card(cfg, u)                      # 0.88.1: «👥 Team» for the manager
    except Exception as e:  # noqa: BLE001
        print(f"channels_web: team card — {str(e)[:80]}", file=sys.stderr)
    try:
        if u.get("manager") and DD.visible(C.data_dir(cfg)):
            out += DD.phone_card(C.lang_of(cfg), C.data_dir(cfg))   # 0.99.56: «🐞 Debuggers» for the manager
    except Exception as e:  # noqa: BLE001
        print(f"channels_web: debuggers card — {str(e)[:80]}", file=sys.stderr)
    try:
        if u.get("manager") and DPD.visible(cfg, C.data_dir(cfg)):
            out += DPD.phone_card(cfg, C.lang_of(cfg), C.data_dir(cfg))   # 0.99.61: «🗂 Departments» for the manager
    except Exception as e:  # noqa: BLE001
        print(f"channels_web: departments card — {str(e)[:80]}", file=sys.stderr)
    return out


TILES_CSS = (".tg{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0 14px}"
             ".tg a{display:block;text-decoration:none;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 6px;text-align:center;font-size:14px;font-weight:600}"
             ".tg a b{display:block;font-size:20px}.tg a.on{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc)}.tg a.hot b{color:#C53030}@media (prefers-color-scheme:dark){.tg a.hot b{color:#FC8181}}"
             "body[data-g] .tgs{display:none}body[data-g=w] .tgs[data-g=w],body[data-g=i] .tgs[data-g=i],body[data-g=z] .tgs[data-g=z],body[data-g=c] .tgs[data-g=c],body[data-g=a] .tgs[data-g=a],body[data-g=s] .tgs[data-g=s]{display:block}"
             "body[data-g] .tgs>details>summary{display:none}body:not([data-g]) .tge{display:none}")
# 1.1.26: «the place of the decision» — /m#at=<kind>:<key> (a notification of a task) shows that card: its tile is chosen,
# the card is scrolled to and marked for a moment. The key is only compared with the cards' own data-k, never put in a selector.
AT_JS = ("(function(){function at(){var h=location.hash||'';if(h.indexOf('#at=')!==0)return;var k=decodeURIComponent(h.slice(4)),c=null;"
         "document.querySelectorAll('.card[data-k]').forEach(function(x){if(!c&&x.getAttribute('data-k')===k)c=x});"
         "try{history.replaceState(null,'',location.pathname+location.search)}catch(e){}if(!c)return;var s=c.closest('.tgs'),a=s&&document.querySelector('#fktg a[data-g=\\''+s.getAttribute('data-g')+'\\']');"
         "if(a)a.click();var d=c.closest('details');while(d){d.open=true;d=d.parentElement&&d.parentElement.closest('details')}"
         "setTimeout(function(){c.scrollIntoView({block:'center'});c.classList.add('fkat');setTimeout(function(){c.classList.remove('fkat')},2600)},60)}"
         "at();window.addEventListener('hashchange',at)})();")
AT_CSS = ".card.fkat{outline:3px solid #8B5CF6;outline-offset:2px;transition:outline-color .6s}"
TILES_JS = ("(function(){var G=document.getElementById('fktg');if(!G)return;function set(g){document.body.setAttribute('data-g',g);"
            "G.querySelectorAll('a').forEach(function(a){a.classList.toggle('on',a.getAttribute('data-g')===g)});try{sessionStorage.setItem('fkg',g)}catch(e){}}"
            "var g='w';try{g=sessionStorage.getItem('fkg')||'w'}catch(e){}if(!G.querySelector('a[data-g=\"'+g+'\"]'))g='w';set(g);"
            "G.querySelectorAll('a').forEach(function(a){a.onclick=function(e){e.preventDefault();set(a.getAttribute('data-g'));window.scrollTo(0,0)}})})();")


def away(cfg, u):
    """The names of this person's sections that cannot be opened now: «Today» says so instead of showing nothing of them."""
    t, pid, out = NAV_T.get(C.lang_of(cfg)) or NAV_T["en"], u["id"], []
    try:
        chat = pid in TC.people(cfg)
    except Exception:  # noqa: BLE001
        chat = True
    for on, key, f in ((chat, "chat", lambda: TC.list_for(cfg, pid)), (chat, "sites", lambda: ST.enabled(cfg) and ST.sites(cfg)),
                       (chat, "receipts", lambda: RC.enabled(cfg) and RC.waiting(cfg, pid))):
        if on:
            try:
                f()
            except Exception:  # noqa: BLE001
                out.append(t[key].split(" ", 1)[-1])
    return out


def page(cfg, u, protect=""):
    t = L(cfg)
    items = my_feed(cfg, u)
    since3 = (datetime.datetime.now() - datetime.timedelta(days=3)).strftime("%Y-%m-%d")
    later_ = [i for i in items if i.get("buttons") and not i.get("closed") and i.get("later")]       # 0.99.36
    open_ = [i for i in items if i.get("buttons") and not i.get("closed") and not i.get("later")]
    lim = C.later_limit(u)
    zz = True if lim is None else (lim, C.later_used(cfg, u["id"]))
    try:      # 0.57: the first time an open task is shown = «opened» for whoever gave it in the team chat
        if u["id"] in TC.people(cfg):
            TC.mark_opened(cfg, u["id"], open_)
    except Exception:  # noqa: BLE001 — never breaks the page
        pass
    info = [i for i in items if not i.get("buttons") and not i.get("closed")
            and (str(i.get("ts", "")) >= since3 or i.get("later") or str(i.get("back") or "") >= since3)]    # put off: back for 3 days
    later_ += [i for i in info if i.get("later")]                  # 0.99.83: a message put off — in «💤 put off»
    info = [i for i in info if not i.get("later")]
    dm_ = [i for i in info if TC.GO_RX.match(str(i.get("go") or ""))][:5]      # a private message waits — on top, marked
    info = [i for i in info if i not in dm_]
    done = [i for i in items if i.get("closed") and not i.get("arh")]
    more, done = done[15:60], done[:15]                # 1.1.26: «Show more» — the next ones are in the page, folded
    arh_ = ([i for i in C.feed(cfg, u["id"], days=C.FEED_DAYS) if i.get("closed") and i.get("arh")][:60]
            if C.has_arh(cfg) else [])    # 1.1.26: «📦 To sort out» — kept while the feed keeps them
    names = C.T(C.lang_of(cfg))["names"]
    chat = u["id"] in TC.people(cfg)                 # 0.44: the team chat (scripts/team_chat.py), off by default
    seg = "".join(f'<button data-ch="{ch}" class="{"on" if u["channel"] == ch else ""}">{escape(names[ch])}</button>' for ch in C.CHANNELS)
    ntfy = C.ccfg(cfg)["ntfy"]["server"].rstrip("/") + "/" + u["topic"]
    tm = ""
    if u["time"] and (cfg.get("worktime") or {}).get("enabled"):
        ts = time_now(cfg, u)                        # the person's own state under the buttons — a tap is never a guess
        on = {k: (" on" if ts["state"] == k else "") for k in ("work", "pause", "done")}
        tst = (f'<div id="tst" data-s="{ts["state"]}" data-m="{ts["m"]}" data-tpl="{escape(ts["tpl"])}" data-u="{escape(ts["u"])}"'
               f' style="font-weight:700;margin-bottom:8px">{escape(ts["text"])}</div>')
        tm = (f'<h2>{t["time"]}</h2><div class="card">{tst}<div id="tqb">{time_ask(cfg, u)}</div><div class="row" style="margin-top:0"><button class="b y{on["work"]}" data-t="start">{t["start"]}</button>'
              f'<button class="b p{on["pause"]}" data-t="pause">{t["pause"]}</button><button class="b w{on["done"]}" data-t="end">{t["end"]}</button></div>'
              f'<div class="muted" id="tmsg" style="margin-top:8px">{t["geo"]}</div></div>')
    try:
        tm += WK.card(cfg, u)                        # «🗓 Week» and, for a lead / the manager / the accountant, what waits
    except Exception:  # noqa: BLE001 — never breaks the page
        pass
    # 1.0: the page in tiles — a number on each tile, a tap shows only that list (the lists stay in the page: what is new
    # still comes in by itself, and without scripts everything is shown one under another)
    def tile(g, num, label, hot=False, ident=""):
        hot_cls = ' class="hot"' if hot and num else ""           # 1.0.2: kept outside the f-string — Python 3.11
        num_id = ' id="fkwn"' if g == "w" else ""
        return f'<a href="#{g}" data-g="{g}"{ident}{hot_cls}><b{num_id}>{num}</b>{escape(label)}</a>'
    rcn, rcc = rc_wait(cfg, u)
    n_w = len(open_) + rcn
    tiles = ('<div class="tg" id="fktg">' + tile("w", n_w, "🔔 " + t["tg"]["w"], True, f' id="fkw" data-d="{n_w}"')
             + tile("i", len(info[:10]), "💬 " + t["tg"]["i"]) + (tile("z", len(later_), "💤 " + t["tg"]["z"]) if later_ else "")
             + (tile("c", len(done) + len(more), "✅ " + t["tg"]["c"]) if done else "") + (tile("a", len(arh_), t["tg"]["a"].join(("📦 ", ""))) if arh_ else "")
             + tile("s", "⚙", t["tg"]["s"]) + "</div>")
    wait = (f'<details id="zhd" open><summary style="font-size:17px;font-weight:700;color:var(--ink)">{t["waiting"]} · <span id="fkwz">{n_w}</span></summary>'
            + f'<div id="fkrc">{rcc}</div>' + ("".join(card(cfg, i, chat, zz) for i in open_) or ("" if rcc else f'<div class="card muted">{t["none"]}</div>')) + "</details>")
    put_off = (f'<section class="tgs" data-g="z"><details open><summary>{t["z_list"]} · {len(later_)}</summary>' + "".join(card(cfg, i) for i in later_) + "</details></section>" if later_ else "")

    def part(f):                                     # one block of the page: a fault in it never hides the others
        try:
            return f() or ""
        except Exception as e:  # noqa: BLE001
            print(f"channels_web: a block of «Today» — {str(e)[:80]}", file=sys.stderr)
            return ""
    out_ = away(cfg, u)
    inner = (part(lambda: act_card(cfg, u))          # a question that waits for «Allow / No» stands on top of the page, above everything
             + '<style>#fkdm>.card{border-left:5px solid #8B5CF6;background:rgba(139,92,246,.14)}' + TILES_CSS + AT_CSS + '</style><div id="fkdm">' + "".join(card(cfg, i, later=zz) for i in dm_) + '</div>'
             + f'<div class="muted">{escape(u["name"])} · {t["updated"]} {datetime.datetime.now():%H:%M}</div>' + tiles + f'<div id="fkban">{part(lambda: TC.banners(cfg, u["id"])) if chat else ""}</div>' + (TL.away(C.lang_of(cfg), out_) if out_ else "")
             + '<section class="tgs" data-g="w">' + wait + (part(lambda: TC.push_hint(cfg)) if chat else "") + PP.cards(cfg, u) + part(lambda: audio_block(cfg, u)) + tm
             + (part(lambda: boss_block(cfg, u=u)) if u.get("manager") else "") + ("" if work_on(cfg, u) else PP.cards(cfg, u, True)) + (part(lambda: TC.card_link(cfg, u, banner=False)) if chat else "") + part(lambda: extra_cards(cfg, u)) + "</section>" + put_off
             + '<section class="tgs" data-g="i"><div id="fkinf">' + (f'<h2>{t["msgs"]}</h2><div class="muted" style="margin:-2px 0 8px">{t["i_hint"]}</div>' + "".join(card(cfg, i, later=zz) for i in info[:10]) if info else "") + '</div>'
             + ("" if info else f'<div class="card muted tge">{t["none"]}</div>') + "</section>"
             + (f'<section class="tgs" data-g="c"><details open><summary>{t["closed"]} · {len(done) + len(more)}</summary>' + "".join(card(cfg, i) for i in done)
                + (f'<details class="more"><summary style="display:block;font-weight:600;color:var(--acc);margin:6px 0">{t["a_more"]} · {len(more)}</summary>'
                   + "".join(card(cfg, i) for i in more) + "</details>" if more else "") + "</details></section>" if done else "")
             + (f'<section class="tgs" data-g="a"><details open><summary>{t["a_list"]} · {len(arh_)}</summary>' + "".join(card(cfg, i) for i in arh_) + "</details></section>" if arh_ else "")
             + '<section class="tgs" data-g="s">' + protect + f'<details id="dkd" open><summary>{t["where"]}</summary><div class="card"><div class="seg" id="seg">{seg}</div>'
             f'<label><input type="checkbox" id="push" {"checked" if u["push"] else ""}> {t["push"]}</label>'
             f'<div class="muted" style="margin-top:8px">{t["push_how"].format(u="<code>" + escape(ntfy) + "</code>")}</div>'
             f'<div class="muted" style="margin-top:8px">{t["home"]}</div></div></details></section>')
    js = ("<script>(function(){var K=%s,T=%s,RZ=%s;var mt=0;function msg(s,undo,ms){var m=document.getElementById('msg');m.textContent=s;if(undo){var b=document.createElement('button');b.textContent=T.undo_b;b.onclick=undo;m.appendChild(b)}"
          "m.style.display='flex';clearTimeout(mt);mt=setTimeout(function(){m.style.display='none'},ms||2500)}"
          "function post(p,d){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){return r.json()})}"
          "var rt=0;function later(ms){clearTimeout(rt);if(RZ.mode!=='reload'&&ms>=6000){rs();return}rt=setTimeout(function(){location.reload()},ms)}"
          # 0.99.54: calm — after one's own ✅ / ⛔ / later the card is already gone: no reload, the number changes in place
          "function rs(){fetch('/m/sig',{cache:'no-store',credentials:'same-origin',headers:{'X-Floktron-V':RZ.pv}}).then(function(r){return r.ok?r.json():null}).then(function(r){if(r&&r.ok)RZ.sig=r.s}).catch(function(){})}"
          "function dn(){var w=document.getElementById('fkw');if(!w)return;var d=Math.max(0,(+w.getAttribute('data-d')||0)-1);w.setAttribute('data-d',d);"
          "['fkwn','fkwz'].forEach(function(i){var e=document.getElementById(i);if(e)e.textContent=String(d)})}"
          "function back(c){c.style.transform='';c.classList.remove('sy','sn','go','gone')}"
          # 1.1.26: a double tap is one tap — a second press within 700 ms is let go, and the keyboard closes
          "var LT=0;function tap(){var n=Date.now();if(n-LT<700)return false;LT=n;try{if(document.activeElement&&document.activeElement.blur)document.activeElement.blur()}catch(e){}return true}"
          "function act(c,a,b){if(!tap()){back(c);return}var k=c.getAttribute('data-k');if(b)b.disabled=true;"
          "return post('/m/act',{k:k,ans:a}).then(function(){if(a==='u'){msg(T.ok_u);later(700);return}"
          "c.classList.add('gone');if(!c.classList.contains('closed')&&!c.getAttribute('data-i'))dn();c.style.transform='';c.classList.remove('sy','sn','go');"
          "msg(a==='y'?(c.getAttribute('data-i')?T.ok_i:T.ok_y):T.ok_n,function(){clearTimeout(rt);post('/m/act',{k:k,ans:'u'}).then(function(){msg(T.back);later(700)})},6000);later(6000)})"
          ".catch(function(){if(b)b.disabled=false;back(c);msg(T.offline)})}"
          "function bind(R){R.querySelectorAll('.card[data-k] button[data-a]').forEach(function(b){b.onclick=function(){act(b.closest('.card'),b.getAttribute('data-a'),b)}});"
          "function sk(c){return 'son:'+c.getAttribute('data-k').replace(':','.')}"
          "document.querySelectorAll('details[data-keep]').forEach(function(d){var k='fkd:'+d.id;try{var v=localStorage.getItem(k);if(v==='1')d.open=true;else if(v==='0')d.open=false}catch(e){}"
          "d.addEventListener('toggle',function(){try{localStorage.setItem(k,d.open?'1':'0')}catch(e){}})});"
          "R.querySelectorAll('.card[data-k] button[data-z]').forEach(function(b){b.onclick=function(){var r=b.closest('.card').querySelector('.zr');r.style.display=r.style.display==='none'?'flex':'none'}});"
          "R.querySelectorAll('.card[data-k] button[data-zd]').forEach(function(b){b.onclick=function(){if(!tap())return;var c=b.closest('.card'),k=sk(c);b.disabled=true;post('/m/act',{k:k,ans:'y',days:+b.getAttribute('data-zd')}).then(function(r){"
          "if(r&&r.err){b.disabled=false;msg(r.err,null,5000);return}if(!r||!r.ok)throw 0;c.classList.add('gone');if(!c.getAttribute('data-i'))dn();"
          "msg(T.z_ok+' '+r.until.slice(8)+'.'+r.until.slice(5,7),function(){clearTimeout(rt);post('/m/act',{k:k,ans:'u'}).then(function(){msg(T.back);later(700)})},6000);later(6000)})"
          ".catch(function(){b.disabled=false;msg(T.offline)})}});"
          # 0.99.78: «👁 Seen» on a task from the chat — only the person it is given to; the card stays
          "R.querySelectorAll('.card[data-k] button[data-uv]').forEach(function(b){b.onclick=function(){var c=b.closest('.card');b.disabled=true;post('/m/chat/task_seen',{k:c.getAttribute('data-k')}).then(function(r){"
          "if(r&&r.ok){var s=document.createElement('div');s.className='muted';s.style.marginTop='10px';s.textContent=b.textContent;b.parentNode.replaceChild(s,b);msg(b.getAttribute('data-ok'))}else{b.disabled=false;msg((r&&r.err)||T.offline)}})"
          ".catch(function(){b.disabled=false;msg(T.offline)})}});"
          # 1.1.26: «📦 To sort out» — a closed one is put aside with a short note; «↩ Back to closed» takes it back
          "R.querySelectorAll('.card[data-k] button[data-ar]').forEach(function(b){b.onclick=function(){var r=b.closest('.card').querySelector('.ar');r.style.display=r.style.display==='none'?'flex':'none';if(r.style.display==='flex')r.querySelector('input').focus()}});"
          "R.querySelectorAll('.card[data-k] button[data-arok]').forEach(function(b){b.onclick=function(){if(!tap())return;var c=b.closest('.card'),i=c.querySelector('.ar input');b.disabled=true;"
          "post('/m/act',{k:'arh:'+c.getAttribute('data-k').replace(':','.'),ans:'y',note:i.value.slice(0,160)}).then(function(r){if(!r||!r.ok){b.disabled=false;msg((r&&r.err)||T.offline,null,5000);return}"
          "c.classList.add('gone');msg(T.a_ok);later(700)}).catch(function(){b.disabled=false;msg(T.offline)})}});"
          "R.querySelectorAll('.card[data-k] button[data-aru]').forEach(function(b){b.onclick=function(){if(!tap())return;var c=b.closest('.card');b.disabled=true;"
          "post('/m/act',{k:'arh:'+c.getAttribute('data-k').replace(':','.'),ans:'u'}).then(function(){msg(T.back);later(700)}).catch(function(){b.disabled=false;msg(T.offline)})}});"
          "R.querySelectorAll('.card[data-k] button[data-zu]').forEach(function(b){b.onclick=function(){if(!tap())return;b.disabled=true;post('/m/act',{k:sk(b.closest('.card')),ans:'u'}).then(function(){msg(T.back);later(700)}).catch(function(){b.disabled=false;msg(T.offline)})}});"
          "R.querySelectorAll('.card[data-k]:not(.closed)').forEach(function(c){var x0=null,y0=0,dx=0,mv=false,by=c.querySelector('button[data-a=y]'),bn=c.querySelector('button[data-a=n]');"
          "function th(){return Math.min(110,c.offsetWidth*0.3)}"
          "c.addEventListener('touchstart',function(e){if(e.touches.length!==1||e.target.closest('a,button')){x0=null;return}x0=e.touches[0].clientX;y0=e.touches[0].clientY;dx=0;mv=false},{passive:true});"
          "c.addEventListener('touchmove',function(e){if(x0===null)return;var X=e.touches[0].clientX-x0,Y=e.touches[0].clientY-y0;"
          "if(!mv){if(Math.abs(X)<12)return;if(Math.abs(Y)>Math.abs(X)){x0=null;return}mv=true;c.style.transition='none'}"
          "if((X>0&&!by)||(X<0&&!bn))X=0;dx=X;c.style.transform='translateX('+X+'px)';c.classList.toggle('sy',X>0);c.classList.toggle('sn',X<0);c.classList.toggle('go',Math.abs(X)>=th())},{passive:true});"
          "function end(cancel){if(x0===null)return;x0=null;c.style.transition='';if(!cancel&&mv&&Math.abs(dx)>=th()){c.classList.add('gone');act(c,dx>0?'y':'n',null)}else back(c)}"
          "c.addEventListener('touchend',function(){end(false)});c.addEventListener('touchcancel',function(){end(true)})});}bind(document);"
          "document.querySelectorAll('#seg button').forEach(function(b){b.onclick=function(){post('/m/chan',{channel:b.getAttribute('data-ch')}).then(function(r){if(r.ok){msg(T.channel+b.textContent);setTimeout(function(){location.reload()},700)}else msg(r.err)})}});"
          "var p=document.getElementById('push');p.onchange=function(){post('/m/chan',{push:p.checked}).then(function(){msg(p.checked?'Push ✓':'Push ✗')})};"
          # 0.47: a work-time mark tapped without a connection waits on the phone with the time of the tap and goes by itself
          "var Q='fq:'+K,qb=false;function ql(){try{var q=JSON.parse(localStorage.getItem(Q)||'[]');return Array.isArray(q)?q:[]}catch(e){return[]}}"
          "function qs(q){try{localStorage.setItem(Q,JSON.stringify(q.slice(-20)))}catch(e){}}"
          "function tshow(s){var e=document.getElementById('tmsg');if(e)e.textContent=s;msg(s,null,4000)}"
          "function tst(r){var q=document.getElementById('tqb');if(q&&r&&r.ok)q.innerHTML=r.q||'';var e=document.getElementById('tst');if(!e||!r||!r.st)return;e.textContent=r.st;e.setAttribute('data-s',r.s);e.setAttribute('data-m',r.m||0);e.setAttribute('data-tpl',r.tpl||'');e.setAttribute('data-u',r.u||'');"
          "var m={start:'work',pause:'pause',end:'done'};document.querySelectorAll('button[data-t]').forEach(function(b){b.classList.toggle('on',m[b.getAttribute('data-t')]===r.s)})}"
          "setInterval(function(){var e=document.getElementById('tst');if(!e||!/^(work|held)$/.test(e.getAttribute('data-s')))return;var tp=e.getAttribute('data-tpl'),u=(e.getAttribute('data-u')||'h|min').split('|');if(!tp)return;"
          "var m=(+e.getAttribute('data-m')||0)+1;e.setAttribute('data-m',m);e.textContent=tp.replace('{h}',m>=60?Math.floor(m/60)+' '+u[0]+' '+('0'+m%%60).slice(-2)+' '+u[1]:m+' '+u[1])},60000);"
          "function send(it){return fetch('/m/time',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify({action:it.a,loc:it.l,at:it.t,k:it.k,time:it.v})})"
          ".then(function(r){if(r.status===400)return false;if(!r.ok)return null;return r.json()}).catch(function(){return null})}"
          "function qadd(it){var q=ql();q.push(it);qs(q);tshow(T.queued)}"
          "function qflush(){var q=ql();if(qb||!q.length)return;qb=true;send(q[0]).then(function(r){qb=false;if(r===null)return;var z=ql();z.shift();qs(z);"
          "if(r&&r.msg)tshow(r.msg+(z.length?'':' · '+T.qsent));tst(r);qflush()})}"
          "window.addEventListener('online',qflush);setInterval(qflush,30000);qflush();"
          "document.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('button[data-t]');if(b&&!b.disabled)(function(){var a=b.getAttribute('data-t'),t0=Date.now();b.disabled=true;"
          "function go(l){var it={a:a,l:l,t:t0};b.disabled=false;if(ql().length){qadd(it);return}"
          "send(it).then(function(r){if(r===null)qadd(it);else if(r){tshow(r.msg);tst(r)}})}"
          "if(a==='start'&&navigator.geolocation){navigator.geolocation.getCurrentPosition(function(q){go({lat:q.coords.latitude,lon:q.coords.longitude,acc:q.coords.accuracy})},function(){go(null)},{timeout:8000,maximumAge:60000})}else go(null)})()});"
          "if('serviceWorker' in navigator){navigator.serviceWorker.register('/m/sw.js?v=2',{scope:'/m'}).catch(function(){})}"
          "var au=document.getElementById('au');"
          "function idle(){return document.getElementById('msg').style.display!=='flex'&&!(au&&!au.paused)&&!(window.fkCall&&fkCall.busy())}"
          "if(RZ.mode==='reload')setInterval(function(){if(!document.hidden&&idle())location.reload()},90000);"
          # 0.99.54: calm — no reload while someone looks; a light check once a minute (a closed sign-in → the sign-in
          # screen), something new → a button at the bottom, every check_hours and on coming back to the app
          # 0.99.57: live — when the page is idle (no touch for 8 s, no field in use, no message on screen), what is new comes in
          # by itself: new tasks on top of «Waiting» with a short highlight, the ones solved elsewhere fade out, the numbers change
          # in place, the page does not jump. While the person is busy — the button as before.
          "else{var t0=Date.now(),H=RZ.hours*3600000,hid=0,tch=0;document.addEventListener('touchstart',function(){tch=Date.now()},{passive:true});"
          "var st0=document.createElement('style');st0.textContent='@keyframes fkin{from{background:rgba(139,92,246,.35)}to{background:transparent}}.fkin{animation:fkin 4s ease}';document.head.appendChild(st0);"
          "function busy(){var a=document.activeElement;return Date.now()-tch<8000||(a&&/INPUT|TEXTAREA|SELECT/.test(a.tagName))||!idle()||!!document.querySelector('.card[data-k].sy,.card[data-k].sn')}"
          "function live(s){var y=window.scrollY;fetch(location.pathname+location.search,{cache:'no-store',credentials:'same-origin'}).then(function(r){return r.ok?r.text():null}).then(function(t){if(!t||busy()){if(t)pill();return}"
          "var nv=t.match(/\"pv\": ?\"([0-9a-f]+)\"/);if(nv&&nv[1]!==RZ.pv){if(typing())pill();else location.reload();return}"
          "var d=new DOMParser().parseFromString(t,'text/html'),z=document.getElementById('zhd'),nz=d.getElementById('zhd');if(!z||!nz){pill();return}"
          "var have={};z.querySelectorAll('.card[data-k]').forEach(function(c){have[c.getAttribute('data-k')]=c});var now={},top=z.querySelector('.card[data-k],.card.muted'),n=0;"
          "nz.querySelectorAll('.card[data-k]').forEach(function(c){var k=c.getAttribute('data-k');now[k]=1;if(have[k])return;var w=document.createElement('div');w.appendChild(document.importNode(c,true));var x=w.firstChild;bind(w);x.classList.add('fkin');"
          "if(top)z.insertBefore(x,top);else z.appendChild(x);n++});"
          "Object.keys(have).forEach(function(k){var c=have[k];if(!now[k]&&!c.classList.contains('gone'))c.classList.add('gone')});"
          "var em=z.querySelector('.card.muted');if(em&&(z.querySelector('.card[data-k]:not(.gone)')||nz.querySelector('#fkrc a')))em.remove();"
          "var nw=d.getElementById('fkw'),w=document.getElementById('fkw');if(nw&&w){var v=nw.getAttribute('data-d');w.setAttribute('data-d',v);['fkwn','fkwz'].forEach(function(i){var e=document.getElementById(i);if(e)e.textContent=v})}"
          "['fkdm','fkban','fkinf','fkrc','tqb'].forEach(function(i){var a=document.getElementById(i),b=d.getElementById(i);if(a&&b&&a.innerHTML!==b.innerHTML){a.innerHTML=b.innerHTML;a.classList.remove('fkin');void a.offsetWidth;a.classList.add('fkin');bind(a)}});"
          "if(n&&!z.open)z.open=true;window.scrollTo(0,y);RZ.sig=s;var u=document.getElementById('fkupd');if(u)u.remove()}).catch(function(){pill()})}"
          "function typing(){return Array.prototype.some.call(document.querySelectorAll('.zr,.ar'),function(e){return e.style.display==='flex'})}"
          "function pill(){if(document.getElementById('fkupd'))return;var b=document.createElement('button');b.id='fkupd';b.textContent=T.new_b;"
          "b.style.cssText='position:fixed;left:50%%;transform:translateX(-50%%);bottom:calc(16px + env(safe-area-inset-bottom));z-index:60;background:#7c3aed;color:#fff;border:0;border-radius:24px;padding:13px 22px;font-size:16px;font-weight:700;box-shadow:0 4px 14px rgba(0,0,0,.25)';"
          "b.onclick=function(){b.disabled=true;location.reload()};document.body.appendChild(b)}"
          "function chk(cmp){fetch('/m/sig',{cache:'no-store',credentials:'same-origin',headers:{'X-Floktron-V':RZ.pv}}).then(function(r){if(r.status===403){location.reload();return null}return r.ok?r.json():null})"
          # 1.1.32: the program was updated — new cards never come into a page with the old code: it reloads, or shows the button while the person is busy
          ".then(function(r){if(!r||!r.ok||!cmp)return;if(r.v!==RZ.pv){if(busy()||typing())pill();else location.reload();return}t0=Date.now();if(r.s!==RZ.sig){if(busy())pill();else live(r.s)}}).catch(function(){})}"
          "setInterval(function(){if(!document.hidden)chk(true)},60000);"
          "document.addEventListener('visibilitychange',function(){if(document.hidden){hid=Date.now();return}if(hid&&Date.now()-hid>=120000)chk(true)})}"
          "})();") % (
        json.dumps(u["key"]), json.dumps({k: t[k] for k in ("ok_y", "ok_n", "ok_i", "ok_u", "offline", "channel", "undo_b", "back", "queued", "qsent", "z_ok", "new_b", "a_ok")}, ensure_ascii=False).replace("<", "\\u003c"),
        json.dumps(dict(refresh_mode(cfg), sig=page_sig(cfg, u), pv=PAGE_V)))
    if chat:                                         # the phone's key for private messages is made at the first opening of the app
        js += TC.key_js(u)
    if chat:                                         # 0.48: the number of the team chat on the app icon and in the page title
        js += TC.PUSH_HINT_JS                        # 0.77.1: «notifications are off on this device» — only where they are
        js += ("(function(){fetch('/m/chat/n',{cache:'no-store',credentials:'same-origin'}).then(function(r){return r.ok?r.json():null}).then(function(r){if(!r||!r.ok)return;"
               "document.title=(r.n?'('+r.n+') ':'')+document.title.replace(/^\\(\\d+\\) /,'');"
               "if(navigator.setAppBadge){if(r.n)navigator.setAppBadge(r.n).catch(function(){});else navigator.clearAppBadge().catch(function(){})}}).catch(function(){})})();")
    js += BACKBTN_JS
    js += BACK_JS.replace("@ME@", json.dumps(str(u["id"])).replace("<", "\\u003c"))
    js += AUDIO_JS % json.dumps(t["au"], ensure_ascii=False).replace("<", "\\u003c")
    if chat:
        js += TCL.js(cfg, u)                          # 0.90: «you are being called» is seen on the page of tasks too (off by default)
    js += TILES_JS
    js += AT_JS
    js += "</script>"
    head = (f'<link rel="manifest" href="/m/manifest.webmanifest?k={escape(u["key"], True)}"><meta name="theme-color" content="#1A365D">'
            '<meta name="apple-mobile-web-app-capable" content="yes">')
    return shell(cfg, t["waiting"], inner + js, head)


def tap_at(at, now=None):
    """The phone's time of the tap (ms since 1970, 0.47) → datetime or None. A clock ahead of this computer is not believed."""
    now = now or datetime.datetime.now()
    try:
        t = datetime.datetime.fromtimestamp(float(at) / 1000)
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    return t if t <= now + datetime.timedelta(minutes=2) else None


def time_mark(cfg, u, action, loc, at=None):
    import worktime
    location = None
    if action == "start" and isinstance(loc, dict):
        try:
            location = {"latitude": float(loc["lat"]), "longitude": float(loc["lon"]), "horizontal_accuracy": float(loc.get("acc") or 0)}
        except (KeyError, TypeError, ValueError):
            location = None
    if action == "keep":                             # «▶ Still working»: this shift is not ended automatically
        lg = C.lang_of(cfg)
        return worktime.texts(lg)["keep"] if worktime.auto_keep(worktime.events_path(cfg), u["worktime_who"], by="web", w=worktime.wcfg(cfg)) else worktime.texts(lg)["no_done"]
    text, _ = worktime.mark(cfg, worktime.events_path(cfg), u["worktime_who"], u["name"], action, location=location,
                            lang=C.lang_of(cfg), by="web", at=tap_at(at))
    return text


def host_ok(cfg, host):
    host = (host or "").split(":")[0].lower()
    if host in ("127.0.0.1", "localhost"):
        return True
    pub = urllib.parse.urlsplit(C.ccfg(cfg)["web"].get("public_url") or "").hostname
    if pub and host == pub.lower():
        return True
    return bool(C.ccfg(cfg)["web"].get("lan")) and re.match(r"^(192\.168|10|172\.(1[6-9]|2\d|3[01]))\.\d+\.\d+$", host) is not None


def own_post(cfg, headers):
    """Was this request sent by our own page? A browser says where a POST comes from; another site is refused here,
    before any cookie is read. «null» is what our own forms send (Referrer-Policy: no-referrer); a program that is not
    a browser sends neither header — both go on to the key and the sign-in as before."""
    site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
    if site in ("cross-site", "same-site"):
        return False
    if site == "same-origin":                             # the browser's own word; a tunnel may change Host on the way
        return True
    origin = (headers.get("Origin") or "").strip().lower()
    if not origin or origin == "null":
        return True
    o = urllib.parse.urlsplit(origin)
    return o.netloc == (headers.get("Host") or "").strip().lower() and host_ok(cfg, o.netloc)


def make_handler(cfg):
    guard = PG.Guard(cfg)                 # 0.43: limits, new device, buttons in Telegram (scripts/page_guard.py)
    pk = PK.Passkeys(cfg, guard)          # 0.43: Face ID / fingerprint / phone code from outside (scripts/passkey.py)
    guard.passkeys = pk

    class H(BaseHTTPRequestHandler):
        server_version = "FLOKTRON-channels"
        timeout = 30                      # 0.55.2: a connection that sends nothing for 30 s is closed (it held a thread for ever)
        sys_version = ""                  # 0.52: no Python version in the Server header
        _pk_cookie = _bind = ""
        _nav = ""                         # 0.88.6: the pinned bar, set once the person is known and signed in

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
            if self._nav and isinstance(body, str) and ctype.startswith("text/html") and HDR in body:
                body = body.replace(HDR, self._nav, 1)     # 0.88.6: the pinned bar with the quick links
                at = urllib.parse.urlsplit(self.path)
                body = back_button(cfg, body, at.path.rstrip("/") or "/m")
                if code == 200:
                    try:
                        body = GD.put(cfg, self._u, at.path.rstrip("/") or "/m", at.query, body, (extra or {}).get("Content-Security-Policy", ""))
                    except Exception as e:  # noqa: BLE001 — never breaks the page
                        print(f"channels_web: guide — {str(e)[:80]}", file=sys.stderr)
            if isinstance(body, str) and ctype.startswith("text/html"):
                body = theme_apply(cfg, body, theme_of(self.headers.get("Cookie")))   # 0.99.57: the theme chosen on this phone
            own = re.search(r"script-src 'nonce-([\w\-]+)'", str((extra or {}).get("Content-Security-Policy", "")))
            if own and self._bind and isinstance(body, str):       # a page with its own policy blocked the proof of the device key — and closed after bind_min
                body = body.replace(self._bind, self._bind.replace("<script>", f'<script nonce="{own.group(1)}">', 1), 1)
            b = body if isinstance(body, bytes) else body.encode("utf-8")
            if ctype.startswith("text/html") and not any(k.lower() == "content-security-policy" for k in (extra or {})):
                b, csp = page_csp(b)                      # 0.67: the task page and the sign-in page too, not only the chat
                extra = {**(extra or {}), "Content-Security-Policy": csp}
            self.send_response(code)
            for k, v in [("Content-Type", ctype), ("Content-Length", str(len(b))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY")] + list((extra or {}).items()):
                self.send_header(k, v)
            if self._pk_cookie and code < 400 and "fk_s=" not in str((extra or {}).get("Set-Cookie", "")):
                self.send_header("Set-Cookie", self._pk_cookie)       # 0.43: a live sign-in goes on for idle_min more
            self.end_headers()
            self.wfile.write(b)

        def _q(self):
            return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}

        def _body(self, limit=4000):
            n = min(int(self.headers.get("Content-Length") or 0), limit)
            return self.rfile.read(n).decode("utf-8", "replace")

        def _key(self):
            key = self.headers.get("X-Floktron-Key") or self._q().get("k") or ""
            if not key:
                m = re.search(r"(?:^|;\s*)fk_k=([\w\-]+)", self.headers.get("Cookie") or "")
                key = m.group(1) if m else ""
            m = re.match(r"[A-Za-z0-9_\-]{1,200}", key)     # 0.46: a link pasted with other text glued to it — take the key itself
            return m.group(0) if m else ""

        def _who(self):
            return C.by_key(cfg, self._key())

        def do_GET(self):
            self._guarded("GET")

        def do_POST(self):
            self._guarded("POST")

        def _guarded(self, method):
            """0.43: first the guard (only requests from outside), then the page."""
            self._pk_cookie = ""
            self._nav = self._bind = ""
            self._u, self._sent = None, False
            with C.request_scope():                       # 0.69.2: the guard and the page share one look at the people
                g = guard.enter(self)
                if g:
                    return self._send(g[0], g[1], "text/plain")
                try:
                    self._route(method)
                except (BrokenPipeError, ConnectionResetError):   # the phone is gone — nobody to answer
                    self.close_connection = True
                except Exception:  # noqa: BLE001 — a fault of one section is a plain answer, not a cut connection
                    traceback.print_exc()
                    self.close_connection = True
                    if not self._sent:
                        self._away(method)
                finally:
                    guard.leave(self)

        def send_response(self, *a, **kw):
            self._sent = True
            super().send_response(*a, **kw)

        def _away(self, method):
            """503: this section cannot be opened now; the pinned bar leads to the others."""
            lang = C.lang_of(cfg)
            name, text = (TL.AWAY.get(lang) or TL.AWAY["en"])[:2]
            if method == "GET" and "text/html" in (self.headers.get("Accept") or "text/html"):
                return self._send(503, shell(cfg, name, TL.away(lang)))
            self._send(503, json.dumps({"ok": False, "err": text, "error": text}, ensure_ascii=False), "application/json")

        def _route(self, method):
            path = urllib.parse.urlsplit(self.path).path
            if not host_ok(cfg, self.headers.get("Host")) or (method == "POST" and not own_post(cfg, self.headers)):
                return self._send(403, "forbidden", "text/plain")
            t = L(cfg)
            if path == "/m/sw.js":
                return self._send(200, SW_JS, "application/javascript",
                                  {"Service-Worker-Allowed": "/m", "Cache-Control": "no-cache"})   # the worker lives in /m/, the page is /m
            if path in ("/m/icon.png", "/m/icon-192.png", "/m/icon.svg"):
                f = os.path.join(BRAND, {"/m/icon.png": "floktron-512.png", "/m/icon-192.png": "floktron-192.png"}.get(path, "favicon.svg"))
                if os.path.isfile(f):
                    with open(f, "rb") as fh:
                        return self._send(200, fh.read(), "image/png" if path.endswith(".png") else "image/svg+xml")
                return self._send(404, "not found", "text/plain")
            if path == "/a":
                return self._a(t)
            if path.startswith("/p/"):                    # 0.51: partner companies and investor links — each request carries its own key (scripts/partners.py)
                return PT.public(self, cfg, method, path, shell)
            if not (path == "/m" or path.startswith("/m/")):
                return self._send(404, "not found", "text/plain")
            if path == "/m/theme" and method == "GET":   # 0.99.57: 🌓 → ☀️ → 🌙 — only the look, kept on this phone; back to the same page
                m = THEMES[(THEMES.index(theme_of(self.headers.get("Cookie"))) + 1) % len(THEMES)]
                sec = "; Secure" if str(C.ccfg(cfg)["web"].get("public_url") or "").startswith("https") else ""
                return self._send(303, "", "text/plain", {"Location": theme_back(self.headers.get("Referer")), "Cache-Control": "no-store",
                                                          "Set-Cookie": f"fk_th={m}; Path=/m; Max-Age=31536000; SameSite=Strict{sec}"})
            if path == "/m/local":                        # 0.44: the manager's own page from this very computer, no link needed
                boss = next((x for x in C.people(cfg).values() if x["manager"]), None)
                if method != "GET" or not boss or not TC.local(self):
                    return self._send(404, "not found", "text/plain")
                to = "/m/chat" if boss["id"] in TC.people(cfg) else "/m"
                to = {"tasks": "/m", "sites": "/m/site", "sitenew": "/m/site?add=1", "partners": "/m/partners", "place": "/m/work#place", "week": "/m/week/team"}.get(self._q().get("p") or "", to)   # 0.49
                return self._send(200, f'<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={to}"><a href="{to}">FLOKTRON</a>',
                                  extra={"Set-Cookie": f"fk_k={boss['key']}; Path=/m; Max-Age=31536000; HttpOnly; SameSite=Strict"})
            if path == "/m/ok":                           # 0.89: «confirm your e-mail address» — the token of the letter, not a page key
                return self._ok(method)
            if path == "/m/reply":                        # 1.1.1: a button of the morning message — signed link, not a page key (scripts/reply_buttons.py)
                return self._reply(method)
            if path == BS.PATH:                           # 1.0.9: the head office's desk asks for the numbers of this installation (scripts/branch_summary.py)
                return BS.handle(self, cfg, method, bad=lambda: guard.bad_key(self))
            u = self._who()
            if not u:
                guard.bad_key(self, self._key())
                return self._send(403, shell(cfg, "—", f"<p>{t['no']}</p>"))
            if method == "GET" and PREVIEW_RX.search(self.headers.get("User-Agent") or ""):
                # 0.99.90: a messenger makes a picture of the link the manager has just pasted (WhatsApp, Telegram and the like).
                # That is not the person: nothing of the page is given, no device is remembered, no «new device» alarm.
                return self._send(200, '<!DOCTYPE html><meta charset="utf-8"><meta name="robots" content="noindex"><title>FLOKTRON</title>',
                                  extra={"Cache-Control": "no-store"})
            nk = note_key(self)
            note = f'<div class="card" style="border-left:4px solid #e0b422">{t[nk]}</div>' if nk else home_note(t, self)

            def pshell(c_, title, inner, head=""):        # 0.68.1: every page of this person carries the manifest with the key
                self._bind = pk.bind_js(u) if PG.tunnel(self) else ""
                return shell(c_, title, note + inner, head + man_head(u) + self._bind)
            if method == "GET" and (path in ("/m", "/m/chat", "/m/chat/c", "/m/chat/prefs") or "text/html" in (self.headers.get("Accept") or "")):
                guard.seen(self, u)                       # a new device is noticed on any page of the link, not only on the first one
            if path.startswith("/m/pk/"):                 # sign-in protection: turn on / open (scripts/passkey.py)
                if method != "POST" or not self.headers.get("X-Floktron-Key"):
                    return self._send(403, "forbidden", "text/plain")
                try:
                    d = json.loads(self._body(20000) or "{}")
                except ValueError:
                    return self._send(400, "bad request", "text/plain")
                code, res, extra = pk.api(self, path[len("/m/pk/"):], d if isinstance(d, dict) else {}, u, " · ".join(PG.device_of(self)))
                return self._send(code, json.dumps(res, ensure_ascii=False), "application/json", extra)
            sec = "; Secure" if (C.ccfg(cfg)["web"].get("public_url") or "").startswith("https") else ""
            pas = self._q().get("pk") if method == "GET" else ""
            pas = pk.redeem(u, pas) if pas else False
            if pas:                                       # 0.99.3: right after Face ID — the one-time pass, not the cookie of the fetch (iOS 15)
                self._pk_cookie = pk.cookie(u, kid=pas if isinstance(pas, str) else "")
            elif pk.locked(self, u):                      # from outside: first Face ID / fingerprint / code
                if method == "GET" and path in ("/m", "/m/chat", "/m/chat/c", "/m/chat/prefs"):
                    return self._send(200, pshell(cfg, PK.TEXT.get(C.lang_of(cfg), PK.TEXT["en"])["h"], pk.lock_inner(u)),
                                      extra={"Set-Cookie": f"fk_k={u['key']}; Path=/m; Max-Age=31536000; HttpOnly; SameSite=Strict{sec}"})
                if path != "/m/manifest.webmanifest":
                    return TC.locked(self, method)        # 0.49: a link → the sign-in screen /m, anything else → 403
            elif pk.stale(self, u):                       # 1.1.15: the sign-in is tied to this device — the browser proves its key again
                if method == "GET" and "text/html" in (self.headers.get("Accept") or ""):
                    return self._send(200, shell(cfg, PK.TEXT.get(C.lang_of(cfg), PK.TEXT["en"])["h"], pk.bind_page(u), man_head(u)))
                if path != "/m/manifest.webmanifest":
                    return TC.locked(self, method)
            else:
                self._pk_cookie = pk.refresh(self, u)
            if pk.required and PG.tunnel(self) and pk.rp()[0] and not pk.enabled(u["id"]):
                # 0.44, channels.web.passkey.required: from outside nothing opens until the person turns sign-in protection on
                if method == "GET" and path in ("/m", "/m/chat", "/m/chat/c", "/m/chat/prefs"):
                    return self._send(200, pshell(cfg, PK.TEXT.get(C.lang_of(cfg), PK.TEXT["en"])["h"], pk.page_block(u)),
                                      extra={"Set-Cookie": f"fk_k={u['key']}; Path=/m; Max-Age=31536000; HttpOnly; SameSite=Strict{sec}"})
                if path != "/m/manifest.webmanifest":
                    return TC.locked(self, method)        # 0.49: a link → the sign-in screen /m, anything else → 403
            if TC.is_guest(TC.people(cfg).get(u["id"])):      # 0.87: a guest of a vehicle — its passport and private messages, nothing else
                if method == "GET" and path == "/m":
                    return self._send(200, '<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=/m/site"><a href="/m/site">FLOKTRON</a>',
                                      extra={"Set-Cookie": f"fk_k={u['key']}; Path=/m; Max-Age=31536000; HttpOnly; SameSite=Strict{sec}"})
                if not (path == "/m/manifest.webmanifest" or path == "/m/site" or path.startswith("/m/site/") or path == "/m/chat" or path.startswith("/m/chat/")):
                    return self._send(404, "not found", "text/plain")
            try:                                          # 0.88.6: only now — the sign-in screens keep the plain header
                self._nav, self._u = nav_bar(cfg, u, path), u
            except Exception as e:  # noqa: BLE001 — never breaks the page
                print(f"channels_web: pinned bar — {str(e)[:80]}", file=sys.stderr)
            if path in ("/m/act/opts", "/m/act/answer"):      # 0.72: a manager's signed «yes / no» (scripts/action_gate.py)
                if method != "POST" or not self.headers.get("X-Floktron-Key"):
                    return self._send(403, "forbidden", "text/plain")
                try:
                    d = json.loads(self._body(20000) or "{}")
                except ValueError:
                    return self._send(400, "bad request", "text/plain")
                code, res = act_api(cfg, pk, u, path.rsplit("/", 1)[1], d if isinstance(d, dict) else {})
                return self._send(code, json.dumps(res, ensure_ascii=False), "application/json")
            if path == "/m/chat" or path.startswith("/m/chat/"):     # 0.44: the team chat (scripts/team_chat.py)
                if not TC.enabled(cfg):
                    return self._send(404, "not found", "text/plain")
                return TC.handle(self, cfg, u, method, path, pk, pshell, PG.tunnel(self))
            if path == "/m/receipts" or path.startswith("/m/receipts/"):   # 1.0: receipts (scripts/receipts.py)
                if not RC.enabled(cfg):
                    return self._send(404, "not found", "text/plain")
                return RC.handle(self, cfg, u, method, path, pk, pshell, PG.tunnel(self))
            if path == "/m/site" or path.startswith("/m/site/"):     # 0.49: sites — the archive and the passport (scripts/sites.py)
                if not ST.enabled(cfg):
                    return self._send(404, "not found", "text/plain")
                return ST.handle(self, cfg, u, method, path, pk, pshell, PG.tunnel(self))
            if path == "/m/week" or path.startswith("/m/week/"):     # «🗓 Week» (scripts/week.py)
                return WK.handle(self, cfg, u, method, path, pk, pshell, PG.tunnel(self))
            if path == "/m/work":                         # 0.99.57: «🛠 Work» — who is at work, «📍 Confirm place»
                if method != "GET" or not work_on(cfg, u):
                    return self._send(404, "not found", "text/plain")
                return self._send(200, pshell(cfg, (NAV_T.get(C.lang_of(cfg)) or NAV_T["en"])["work"], work_page(cfg, u)))
            if path in ("/m/team", "/m/team/api"):        # 0.88.1: «👥 Team» on the manager's own page — the same operations as on the desk
                if not u.get("manager") or not TM.phone_on(cfg):
                    return self._send(404, "not found", "text/plain")
                if PG.tunnel(self) and not pk.enabled(u["id"]):       # from outside — only with sign-in protection
                    return TC.locked(self, method)
                if path == "/m/team":
                    if method != "GET":
                        return self._send(404, "not found", "text/plain")
                    inner, head = TM.phone_page(cfg, u)
                    return self._send(200, pshell(cfg, TM.TX.get(C.lang_of(cfg), TM.TX["en"])["title"], inner, head))
                if not self.headers.get("X-Floktron-Key") or not TC._origin_ok(self):
                    return self._send(403, "forbidden", "text/plain")
                d = None
                if method == "POST":
                    try:
                        d = json.loads(self._body(20000) or "{}")
                    except ValueError:
                        return self._send(400, "bad request", "text/plain")
                memo, C._REQ.memo = getattr(C._REQ, "memo", None), None      # the person just added must be seen at once:
                try:                                                        # the people remembered for this request are from before
                    code, res = TM.http(cfg, method, d, C.lang_of(cfg) if C.lang_of(cfg) in TM.MSG else "en")
                finally:
                    C._REQ.memo = memo
                if method == "POST" and isinstance(d, dict):
                    TM.log(cfg, f"from the manager's page: {str(d.get('op') or '')[:12]}")
                return self._send(code, json.dumps(res, ensure_ascii=False), "application/json")
            if path in ("/m/me", "/m/me/photo", "/m/me/card.json", "/m/me/card.vcf"):           # «👤 About me» — every person, only about themselves
                try:
                    if TC.is_guest(TC.people(cfg).get(u["id"])):
                        return self._send(404, "not found", "text/plain")
                except Exception:  # noqa: BLE001
                    pass
                return AM.handle(self, cfg, u, method, path, pk, pshell, PG.tunnel(self))
            if path in ("/m/nodes", "/m/nodes/api"):      # a head / crew leader makes groups with their own people (scripts/team.py lead_*)
                if not TM.is_lead(u) or not TM.phone_on(cfg):
                    return self._send(404, "not found", "text/plain")
                if PG.tunnel(self) and not pk.enabled(u["id"]):       # from outside — only with sign-in protection
                    return TC.locked(self, method)
                if path == "/m/nodes":
                    if method != "GET":
                        return self._send(404, "not found", "text/plain")
                    inner, head = TM.lead_page(cfg, u)
                    return self._send(200, pshell(cfg, (TM.ND.get(C.lang_of(cfg)) or TM.ND["en"])["lead_title"], inner, head))
                hv = self.headers.get("X-Floktron-Key") or ""
                if not hv or not hmac.compare_digest(hv.encode("utf-8", "replace"), str(u["key"]).encode("utf-8")) or not TC._origin_ok(self):
                    return self._send(403, "forbidden", "text/plain")
                d = None
                if method == "POST":
                    try:
                        d = json.loads(self._body(20000) or "{}")
                    except ValueError:
                        return self._send(400, "bad request", "text/plain")
                code, res = TM.lead_http(cfg, u["id"], method, d)
                return self._send(code, json.dumps(res, ensure_ascii=False), "application/json")
            if path == "/m/dbg" or path.startswith("/m/dbg/"):     # 0.99.56: «🐞 Debuggers» — only a manager, the same as on the desk
                if not u.get("manager"):
                    return self._send(404, "not found", "text/plain")
                if PG.tunnel(self) and not pk.enabled(u["id"]):       # from outside — only with sign-in protection
                    return TC.locked(self, method)
                lang, data = C.lang_of(cfg), C.data_dir(cfg)
                if path == "/m/dbg":
                    if method != "GET":
                        return self._send(404, "not found", "text/plain")
                    return self._send(200, pshell(cfg, DD.T(lang)["title"], DD.phone_inner(u["key"], lang, data)))
                hv = self.headers.get("X-Floktron-Key") or ""
                if not hv or not hmac.compare_digest(hv.encode("utf-8", "replace"), str(u["key"]).encode("utf-8")) or not TC._origin_ok(self):
                    return self._send(403, "forbidden", "text/plain")
                m = re.match(r"^/m/dbg/(img/[\w\-.]{1,40}|item|new|state|check|task|ask)$", path)
                if not m:
                    return self._send(404, "not found", "text/plain")
                w, shots = m.group(1), triage.shots_dir(cfg, data)
                if method == "GET" and w.startswith("img/"):
                    pic = DD.image(w[4:], data, shots)
                    return self._send(200, pic[0], pic[1]) if pic else self._send(404, "not found", "text/plain")
                if method == "GET" and w in ("item", "new"):
                    st, out = DD.get(w, urllib.parse.urlsplit(self.path).query, data, lang)
                elif method == "POST" and w in ("state", "check", "task", "ask"):
                    try:
                        n = int(self.headers.get("Content-Length") or 0)
                    except ValueError:
                        n = -1
                    d = DD.body(self.rfile.read(n) if 0 <= n <= DD.BODY_MAX else b"x" * (DD.BODY_MAX + 1))
                    if d is None:
                        return self._send(400, "bad request", "text/plain")
                    st, out = DD.post(w, d, data, lang, update_check.local_version(ROOT) or "?",
                                      os.path.relpath(shots, os.path.dirname(data)))
                    if st == 200:
                        print(f"channels_web: debuggers from the manager's page: №{d.get('n')} {w} {str(d.get('st') or '')[:6]}", file=sys.stderr)
                else:
                    return self._send(404, "not found", "text/plain")
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/m/dept" or path.startswith("/m/dept/"):   # 0.99.61: «🗂 Departments» — only a manager, the same as on the desk
                if not u.get("manager"):
                    return self._send(404, "not found", "text/plain")
                if PG.tunnel(self) and not pk.enabled(u["id"]):       # from outside — only with sign-in protection
                    return TC.locked(self, method)
                lang, data = C.lang_of(cfg), C.data_dir(cfg)
                if path == "/m/dept":
                    if method != "GET":
                        return self._send(404, "not found", "text/plain")
                    return self._send(200, pshell(cfg, DPD.T(lang)["title"], DPD.phone_inner(u["key"], cfg, lang, data)))
                hv = self.headers.get("X-Floktron-Key") or ""
                if not hv or not hmac.compare_digest(hv.encode("utf-8", "replace"), str(u["key"]).encode("utf-8")) or not TC._origin_ok(self):
                    return self._send(403, "forbidden", "text/plain")
                m = re.match(r"^/m/dept/(?:f/([a-z0-9][a-z0-9_-]{0,30})/([\w\-.]{1,40})|(sites|seen|state|task|site))$", path)
                if not m:
                    return self._send(404, "not found", "text/plain")
                if method == "GET" and m.group(1):
                    f = DPD.file_bytes(cfg, data, m.group(1), m.group(2))
                    return self._send(200, f[0], f[1]) if f else self._send(404, "not found", "text/plain")
                if method == "GET" and m.group(3) == "sites":
                    st, out = 200, {"items": DPD.site_list(cfg)}
                elif method == "POST" and m.group(3) in DPD.WORDS:
                    try:
                        n = int(self.headers.get("Content-Length") or 0)
                    except ValueError:
                        n = -1
                    d = DPD.body(self.rfile.read(n) if 0 <= n <= DPD.BODY_MAX else b"x" * (DPD.BODY_MAX + 1))
                    if d is None:
                        return self._send(400, "bad request", "text/plain")
                    st, out = DPD.post(m.group(3), d, cfg, data, lang)
                    if st == 200:
                        print(f"channels_web: departments from the manager's page: {out.get('d')} {m.group(3)} {str(out.get('st') or '')[:6]}", file=sys.stderr)
                else:
                    return self._send(404, "not found", "text/plain")
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/m/partners" or path.startswith("/m/partners/"):   # 0.51: partners and the company profile (scripts/partners.py)
                if not PT.enabled(cfg):
                    return self._send(404, "not found", "text/plain")
                return PT.handle(self, cfg, u, method, path, pk, pshell, PG.tunnel(self))
            if path == "/m/books" or path.startswith("/m/books/"):   # 1.0: «📒 Accounting» (scripts/books.py) — read-only
                if not BK.can(u):
                    return self._send(404, "not found", "text/plain")
                if PG.tunnel(self) and not pk.enabled(u["id"]):   # amounts — from outside only with sign-in protection
                    return self._send(200, TC.lock_page(cfg, pshell)) if method == "GET" and path == "/m/books" else TC.locked(self, method)
                code, body, ctype, extra = BK.handle(self, cfg, u, method, path, pshell, C.data_dir(cfg))
                return self._send(code, body, ctype, extra)
            if path == "/m/journal" or path.startswith("/m/journal/"):   # 1.0.9: «📜 Journal of actions» (scripts/journal.py) — the manager only
                if not u.get("manager"):
                    return self._send(404, "not found", "text/plain")
                if PG.tunnel(self) and not pk.enabled(u["id"]):
                    return self._send(200, TC.lock_page(cfg, pshell)) if method == "GET" and path == "/m/journal" else TC.locked(self, method)
                code, body, ctype, extra = JN.handle(self, cfg, u, method, path, pshell)
                return self._send(code, body, ctype, extra)
            if path == "/m/invoices" or path.startswith("/m/invoices/"):   # 0.58: supplier invoices for the accountant (scripts/invoices_page.py)
                code, body, ctype, extra = IP.handle(self, cfg, u, method, path, pshell, C.data_dir(cfg), lambda m: print(m, file=sys.stderr))
                return self._send(code, body, ctype, extra)
            if method == "GET" and path.startswith("/m/audio/"):
                return self._audio(u, path[len("/m/audio/"):])
            if method == "GET" and path == "/m/manifest.webmanifest":
                return self._send(200, json.dumps(manifest(u)), "application/manifest+json")
            if method == "GET" and path == "/m/sig":    # 0.99.54: «anything new?» — behind the same lock as the page
                if not self.headers.get("X-Floktron-V"):  # 1.1.32: a page opened before 1.1.32 reloads itself on 403
                    return self._send(403, "old page", "text/plain", {"Cache-Control": "no-store"})
                return self._send(200, json.dumps({"ok": True, "s": page_sig(cfg, u), "v": PAGE_V}), "application/json", {"Cache-Control": "no-store"})
            if method == "GET" and path == "/m":
                if u["id"] in TC.people(cfg):
                    try:
                        TC.box_clear(cfg, u["id"])        # 0.77.1: the page of tasks is open — invoices and tasks are seen
                    except Exception as e:  # noqa: BLE001 — «Today» opens also when the chat does not
                        print(f"channels_web: the number on the icon — {str(e)[:80]}", file=sys.stderr)
                return self._send(200, page(cfg, u, pk.page_block(u) + pk.bind_js(u) if PG.tunnel(self) else "").replace("</header>", "</header>" + note, 1), extra={"Set-Cookie": f"fk_k={u['key']}; Path=/m; Max-Age=31536000; HttpOnly; SameSite=Strict{sec}"})
            if method != "POST" or not self.headers.get("X-Floktron-Key"):
                return self._send(403, "forbidden", "text/plain")
            try:
                d = json.loads(self._body() or "{}")
            except ValueError:
                return self._send(400, "bad request", "text/plain")
            if path in ("/m/place/ask", "/m/place/ans", "/m/place/consent"):   # 0.81: «Confirm place» on the page; 0.99.39 the own switch
                code, r = PP.handle(cfg, u, path, d if isinstance(d, dict) else {})
                return self._send(code, json.dumps(r, ensure_ascii=False), "application/json")
            if path == "/m/act":
                kind, _, key = str(d.get("k", "")).partition(":")
                ans = str(d.get("ans", ""))
                if kind == "son":       # 0.99.36: «💤 later» for one's own task — the term comes from a short list, the node counts the date
                    k0, _, k1 = key.partition(".")
                    dn = d.get("days")
                    lim = C.later_limit(u)
                    if (not KIND_RX.match(k0) or k0 == "son" or not KEY_RX.match(k1) or ans not in ("y", "u")
                            or (ans == "y" and not (type(dn) is int and dn in (C.LATER_DAYS if lim is None else (1,))))):
                        return self._send(400, "bad request", "text/plain")
                    if not C.own_press(cfg, u["id"], k0, k1):
                        return self._send(403, json.dumps({"ok": False, "error": "not your task"}), "application/json")
                    if ans == "y" and lim is not None and C.later_used(cfg, u["id"]).get(key, 0) >= lim:
                        return self._send(409, json.dumps({"ok": False, "err": L(cfg)["z_no"]}, ensure_ascii=False), "application/json")
                    until = (datetime.date.today() + datetime.timedelta(days=dn)).isoformat() if ans == "y" else ""
                    C.record(cfg, "son", key, ans, "web", u["id"], **({"until": until} if until else {}))
                    return self._send(200, json.dumps({"ok": True, "until": until}), "application/json")
                if kind == "arh":       # 1.1.26: «📦 to sort out» — only one's own item that is already closed; a short plain note
                    k0, _, k1 = key.partition(".")
                    try:
                        note = C.arh_note(d.get("note", "")) if ans == "y" else ""
                    except ValueError:
                        return self._send(400, json.dumps({"ok": False, "err": L(cfg)["a_bad"]}, ensure_ascii=False), "application/json")
                    if not KIND_RX.match(k0) or k0 in ("son", "arh") or not KEY_RX.match(k1) or ans not in ("y", "u"):
                        return self._send(400, "bad request", "text/plain")
                    if not C.own_press(cfg, u["id"], k0, k1) or not C.answered(cfg).get((k0, k1)):
                        return self._send(403, json.dumps({"ok": False, "error": "not your closed item"}), "application/json")
                    C.record(cfg, "arh", key, ans, "web", u["id"], note)
                    return self._send(200, json.dumps({"ok": True}), "application/json")
                if not KIND_RX.match(kind) or not KEY_RX.match(key) or ans not in ("y", "n", "u"):
                    return self._send(400, "bad request", "text/plain")
                if not C.own_press(cfg, u["id"], kind, key):     # 0.55.2: only a task from this person's own feed
                    return self._send(403, json.dumps({"ok": False, "error": "not your task"}), "application/json")
                C.record(cfg, kind, key, ans, "web", u["id"])
                return self._send(200, json.dumps({"ok": True}), "application/json")
            if path == "/m/chan":
                ch = d.get("channel")
                err = C.choose(cfg, u["id"], ch if ch in C.CHANNELS else None, None if d.get("push") is None else bool(d.get("push")))
                return self._send(200 if not err else 400, json.dumps({"ok": not err, "err": err}, ensure_ascii=False), "application/json")
            if path == "/m/time":
                act = d.get("action")
                if act not in ("start", "pause", "end", "keep") or not u["time"] or not (cfg.get("worktime") or {}).get("enabled"):
                    return self._send(400, "bad request", "text/plain")
                m = time_mark(cfg, u, act, d.get("loc"), d.get("at"))
                ts = time_now(cfg, u)                     # the state under the buttons is drawn again at once
                return self._send(200, json.dumps({"ok": True, "msg": m, "st": ts["text"], "s": ts["state"], "m": ts["m"], "tpl": ts["tpl"], "u": ts["u"], "q": time_ask(cfg, u)}, ensure_ascii=False), "application/json")
            return self._send(404, "not found", "text/plain")

        def _audio(self, u, name):
            # the file name is taken from the folder listing, never from the request: the request only chooses among them
            own = next((x["file"] for x in audio_list(cfg) if x["file"] == name), None) if u.get("audio") else None
            if not own:
                return self._send(404, "not found", "text/plain")
            fp = os.path.join(audio_dir(cfg), own)
            try:
                n = os.path.getsize(fp)
            except OSError:
                return self._send(404, "not found", "text/plain")
            ctype = "audio/mp4" if own.endswith(".m4a") else "audio/mpeg"
            r = audio_range(self.headers.get("Range"), n)
            if r is False:
                return self._send(416, b"", ctype, {"Content-Range": f"bytes */{n}", "Accept-Ranges": "bytes"})
            if r:
                return self._stream(206, fp, r[0], r[1], ctype, {"Content-Range": f"bytes {r[0]}-{r[1]}/{n}", "Accept-Ranges": "bytes"})
            if n == 0:
                return self._send(200, b"", ctype, {"Accept-Ranges": "bytes"})
            return self._stream(200, fp, 0, n - 1, ctype, {"Accept-Ranges": "bytes"})

        def _stream(self, code, fp, a, b, ctype, extra):
            """0.43: the file from disk in 256 KB pieces, never the whole file in memory."""
            self.send_response(code)
            for k, v in [("Content-Type", ctype), ("Content-Length", str(b - a + 1)), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY")] + list(extra.items()):
                self.send_header(k, v)
            if self._pk_cookie:
                self.send_header("Set-Cookie", self._pk_cookie)
            self.end_headers()
            try:
                with open(fp, "rb") as fh:
                    fh.seek(a)
                    left = b - a + 1
                    while left > 0:
                        ch = fh.read(min(262144, left))
                        if not ch:
                            break
                        self.wfile.write(ch)
                        left -= len(ch)
            except (BrokenPipeError, ConnectionResetError):
                pass                                   # the phone skipped ahead or closed — normal

        def _ok(self, method):
            import team as TM
            if method not in ("GET", "POST"):
                return self._send(404, "not found", "text/plain")
            f = self._q() if method == "GET" else {k: v[0] for k, v in urllib.parse.parse_qs(self._body(2000)).items()}
            tok = f.get("c", "")
            st, lang, m = TM.confirm(cfg, tok, apply=(method == "POST"))
            if st == "bad":
                guard.bad_key(self)
            L = TM.OKPAGE.get(lang) or TM.OKPAGE["en"]
            if st == "ask":
                inner = (f'<p class="big">{escape(L[0].format(m=m))}</p><form method="post" action="/m/ok">'
                         f'<input type="hidden" name="c" value="{escape(tok, True)}"><button class="b y" type="submit">{escape(L[1])}</button></form>')
            else:
                inner = f'<p class="big">{escape({"ok": L[2], "expired": L[4]}.get(st, L[3]))}</p>'
            return self._send(200, shell(cfg, "FLOKTRON", inner), extra={"X-Robots-Tag": "noindex"})

        def _reply(self, method):
            import reply_buttons as RB
            if method not in ("GET", "POST"):
                return self._send(404, "not found", "text/plain")
            f = self._q() if method == "GET" else {k: v[0] for k, v in urllib.parse.parse_qs(self._body(16000)).items()}
            code, title, inner, why = RB.page(cfg, method, f)
            if why in ("format", "sig"):
                guard.bad_key(self)
            return self._send(code, shell(cfg, title, inner), extra={"X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"})

        def _a(self, t):
            """Buttons of letters sent before they were taken out: they decide nothing, the answer is given on the page."""
            return self._send(410, shell(cfg, "—", f'<p class="big">{t["bad"]}</p><p><a class="b y" href="/m">FLOKTRON</a></p>'))
    H.guard, H.passkeys = guard, pk
    return H


class Server(ThreadingHTTPServer):
    """0.55.2: room for 128 connections waiting to be accepted (the default 5 dropped ~1 in 3 when 50 people tapped
    «Start» in the same second)."""
    request_queue_size = 128
    daemon_threads = True


def server(cfg, port=None):
    w = C.ccfg(cfg)["web"]
    return Server(("0.0.0.0" if w.get("lan") else "127.0.0.1", int(port if port is not None else w["port"])), make_handler(cfg))  # nosec B104 — only with channels.web.lan


# 0.52 (beta, optional): a second door for a tunnel that ends TLS on this computer (Tailscale Funnel, docs/CHANNELS.md).
# Such a tunnel hands the request to this computer from 127.0.0.1, so on this port everything counts as «from outside».
EXT_PATH = re.compile(r"^/(m|m/.*|a|p/.*)$")       # the same paths the tunnel lets through


def external_handler(base, forwarded=True):
    """A handler for the outside door: only the page paths; headers that would make a request look «local» or carry
    a country are dropped; the marks the guard, sign-in protection and the team chat use for «through the tunnel» are set."""
    class HX(base):
        server_version = "FLOKTRON-ext"

        def parse_request(self):
            if not super().parse_request():
                return False
            fwd = [x.strip() for x in (self.headers.get("X-Forwarded-For") or "").split(",") if x.strip()] if forwarded else []
            for k in set(self.headers.keys()):
                if k.lower().startswith("cf-") or (not forwarded and k.lower() == "x-forwarded-for"):
                    del self.headers[k]
            # the last hop is the one the tunnel itself added; 0.52.1: a TCP pass-through adds none — then
            # (channels.web.tls_tunnel_forwarded: false) the phone's own header is ignored and all of outside is one address
            ip = (fwd[-1] if fwd else "outside")[:64]
            self.headers["Cf-Ray"] = "ext-" + secrets.token_hex(6)
            self.headers["Cf-Connecting-Ip"] = ip
            if not fwd:
                self.headers["X-Forwarded-For"] = ip
            return True

        def _guarded(self, method):
            if not EXT_PATH.match(urllib.parse.urlsplit(self.path).path):
                self._pk_cookie = ""
                return self._send(404, "not found", "text/plain")
            return base._guarded(self, method)
    return HX


def external_server(cfg, handler):
    """The outside door, or None. Always only 127.0.0.1 — the tunnel program on this computer connects to it."""
    port = int(C.ccfg(cfg)["web"].get("tls_tunnel_port") or 0)
    if not port:
        return None
    fwd = C.ccfg(cfg)["web"].get("tls_tunnel_forwarded") is not False
    return Server(("127.0.0.1", port), external_handler(handler, fwd))


def serve(cfg):
    import private_files                             # 0.67: data/ and config only for this user
    note = private_files.protect(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if note:
        print(note)
    import at_rest                                   # 1.1.8: what is still plain on disk is encrypted (checked, once)
    at_rest.start(cfg)
    srv = server(cfg)
    srv.RequestHandlerClass.guard.start_watch()      # 0.43: presses from Telegram every 10 s, link age once an hour
    import action_gate
    action_gate.start_watch("page")                        # 1.1.35: a change of who confirms actions is told at once, not with the next command
    ext = external_server(cfg, srv.RequestHandlerClass)   # 0.52: same guard and sign-in state, the outside door
    if ext:
        threading.Thread(target=ext.serve_forever, daemon=True).start()
        print(f"FLOKTRON outside door (TLS ends on this computer): 127.0.0.1:{ext.server_address[1]} — everything here counts as from outside")
    if C.ccfg(cfg)["web"].get("lan"):
        print("FLOKTRON: office network mode (channels.web.lan: true) — plain HTTP inside your own Wi-Fi: use it only in a "
              "closed network you trust (not a guest or public Wi-Fi). Wrong keys and floods are limited here too.")
    TC.start_ticker(cfg)                             # 0.46: urgent messages in the team chat — a reminder and the way up
    print(f"FLOKTRON channels page: http://127.0.0.1:{srv.server_address[1]}/m  (each person — their own link: python3 scripts/channels.py)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
