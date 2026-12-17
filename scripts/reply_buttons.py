# -*- coding: utf-8 -*-
"""FLOKTRON · reply_buttons.py — the buttons of the morning message open a page, not a mail app (1.1.1).

Why: a button made of a «mailto:» link does nothing in many mail apps (Gmail on a phone among them). In a live
installation on 14.12.2026 people pressed «Accept» and nothing happened. When channels.web.public_url is an
https address, every button of the morning message (send_morning.py) is a link to its own page instead:

    GET  /m/reply?l&c&t&x&g&s  — a short page: the task, an optional comment, one button. Nothing happens on GET:
                                 mail scanners open links by themselves, only a press on the page counts.
    POST /m/reply              — the signature is right → the answer is written as a letter file into
                                 data/web_replies/<date>/ with the same subject the mailto button would have made.

collect_replies.py reads that folder together with the mailbox: the reply is recognised by its subject as before,
and the sender check is the signature of the link (HMAC with the secret of the channels, data/.channels_secret)
instead of the «From» line. A link lives DAYS days after the date of its message and cannot be changed: another
task, another message or another answer is another signature. No public_url → link() returns None and the
message keeps its mailto buttons, exactly as before. The comment is data, never a command.
"""
import datetime
import email
import email.utils
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import urllib.parse
from email.message import EmailMessage
from html import escape

CODES = ("OK", "Q", "NO", "T+", "T-")
LID_RX = re.compile(r"^(\d{8})-(L\d{1,3})$")
TID_RX = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")
DAYS = 3
PATH = "/m/reply"
HEADER = "X-Floktron-Web-Reply"
_last, _lock = {}, threading.Lock()
# 15.12.2026: the button answers at once — «Sending…» and no second press; the page then says «✅ Received».
WAIT_JS = ("document.querySelector('form').addEventListener('submit',function(e){var b=this.querySelector('button');"
           "if(b.disabled){e.preventDefault();return}b.disabled=true;b.style.opacity='.7';b.textContent=b.getAttribute('data-w')})")
OK_P = '<p class="big" style="color:#4A9928;font-weight:600">✅ {t}</p>'

TX = {
    "en": dict(OK="✅ Accept", Q="❓ I have a question", NO="⛔ Not today", **{"T+": "+ Done", "T-": "− Did not work out"},
               cm="A comment (optional)", need="Your question", letter="message", task="task",
               wait="Sending…", done="Received. Thank you — this page can be closed.", again="Your answer is already received. This page can be closed.",
               bad="This button is out of date or the link was changed. Please answer the message with «Reply».",
               fail="Could not save the answer. Please answer the message with «Reply»."),
    "lv": dict(OK="✅ Pieņemu", Q="❓ Ir jautājums", NO="⛔ Šodien nesanāks", **{"T+": "+ Izdevās", "T-": "− Neizdevās"},
               cm="Komentārs (ja vēlaties)", need="Jūsu jautājums", letter="vēstule", task="uzdevums",
               wait="Sūtu…", done="Pieņemts. Paldies — lapu var aizvērt.", again="Atbilde jau pieņemta. Lapu var aizvērt.",
               bad="Poga ir novecojusi vai saite mainīta. Lūdzu, atbildiet uz vēstuli ar «Atbildēt».",
               fail="Atbildi neizdevās saglabāt. Lūdzu, atbildiet uz vēstuli ar «Atbildēt»."),
    "ru": dict(OK="✅ Принимаю", Q="❓ Есть вопрос", NO="⛔ Сегодня не получится", **{"T+": "+ Сделано", "T-": "− Не вышло"},
               cm="Комментарий (по желанию)", need="Ваш вопрос", letter="письмо", task="задача",
               wait="Отправляю…", done="Принято. Спасибо — страницу можно закрыть.", again="Ответ уже принят. Страницу можно закрыть.",
               bad="Кнопка устарела или ссылка изменена. Ответьте на письмо обычным «Ответить».",
               fail="Ответ не сохранился. Ответьте на письмо обычным «Ответить»."),
}


def _tx(lang):
    return TX.get(str(lang or "en").strip().lower(), TX["en"])


def _secret(cfg):
    import channels
    return channels._secret(cfg)


def _sig(secret, lid, code, tid, x):
    return hmac.new(secret, f"reply|{lid}|{code}|{tid}|{x}".encode(), hashlib.sha256).hexdigest()[:20]


def public_url(cfg):
    import channels
    u = str(channels.ccfg(cfg)["web"].get("public_url") or "").rstrip("/")
    return u if u.startswith("https://") else ""


def link(cfg, lid, code, tid="", test=False, lang="en", secret=None):
    """The https link of one button, or None (no public https address, or a value it cannot carry → keep mailto)."""
    pub = public_url(cfg)
    tid = str(tid or "")
    if not pub or code not in CODES or not LID_RX.match(str(lid or "")) or (tid and not TID_RX.match(tid)) \
            or (code in ("T+", "T-")) != bool(tid):
        return None
    x = "1" if test else ""
    q = {"l": lid, "c": code}
    if tid:
        q["t"] = tid
    if x:
        q["x"] = x
    lg = str(lang or "").strip().lower()
    if lg in TX and lg != "en":
        q["g"] = lg
    q["s"] = _sig(secret or _secret(cfg), lid, code, tid, x)
    return pub + PATH + "?" + urllib.parse.urlencode(q)


def check(f, secret, today=None):
    """The fields of a link or of the form → (ok, lid, code, tid, test, why)."""
    lid, code, tid, x, s = (str(f.get(k, "")) for k in ("l", "c", "t", "x", "s"))
    m = LID_RX.match(lid)
    test = x == "1"
    if not m or code not in CODES or x not in ("", "1") or (tid and not TID_RX.match(tid)) or (code in ("T+", "T-")) != bool(tid):
        return False, lid, code, tid, test, "format"
    if not s or not hmac.compare_digest(_sig(secret, lid, code, tid, x), s):
        return False, lid, code, tid, test, "sig"
    try:
        d = datetime.datetime.strptime(m.group(1), "%Y%m%d").date()
    except ValueError:
        return False, lid, code, tid, test, "date"
    if not 0 <= ((today or datetime.date.today()) - d).days <= DAYS:
        return False, lid, code, tid, test, "old"
    return True, lid, code, tid, test, ""


def subject(marker, lid, code, tid, test):
    """The same subject the mailto button makes — collect_replies.py reads it."""
    tag = " TEST" if test else ""
    if code in ("T+", "T-"):
        return f"{marker}{lid}{tag} T:{tid} {code[1]} · web"
    return f"{marker}{lid}{tag} {code} · web"


def web_dir(cfg):
    import task_notice
    return os.path.join(task_notice.data_dir(cfg), "web_replies")


def _marker(cfg):
    return (cfg.get("mail") or {}).get("marker") or "FLOKTRON#"


def save(cfg, lid, code, tid, test, comment, now=None):
    """Write the answer as a letter file for collect_replies.py. Returns the path."""
    now = now or datetime.datetime.now().astimezone()
    sec = _secret(cfg)
    x = "1" if test else ""
    msg = EmailMessage()
    msg["From"] = "FLOKTRON <web-reply@floktron.invalid>"
    msg["Subject"] = subject(_marker(cfg), lid, code, tid, test)
    msg["Date"] = email.utils.format_datetime(now)
    msg["Message-ID"] = f"<web-{now:%Y%m%d%H%M%S}-{secrets.token_hex(6)}@floktron.web>"
    msg[HEADER] = f"{lid}|{code}|{tid}|{x}|{_sig(sec, lid, code, tid, x)}"
    msg.set_content(comment or _tx("en")[code])
    d = os.path.join(web_dir(cfg), now.strftime("%Y-%m-%d"))
    os.makedirs(d, exist_ok=True)
    fn = os.path.join(d, f"{lid}_{code.replace('+', 'P').replace('-', 'M')}{'_' + tid if tid else ''}_{now:%H%M%S}_{secrets.token_hex(3)}.eml")
    with open(fn, "wb") as f:
        f.write(bytes(msg))
    try:
        os.chmod(fn, 0o600)
    except OSError:
        pass
    return fn


def verified(cfg, raw):
    """True when a letter file was written by the page: its header carries a right signature that matches its subject."""
    try:
        msg = email.message_from_bytes(raw)
        lid, code, tid, x, s = str(msg.get(HEADER, "")).split("|")
    except (ValueError, TypeError):
        return False
    if not s or not hmac.compare_digest(_sig(_secret(cfg), lid, code, tid, x), s):
        return False
    return str(msg.get("Subject", "")).startswith(subject(_marker(cfg), lid, code, tid, x == "1").rsplit(" · ", 1)[0])


def read_recent(cfg, days=2, today=None):
    """Raw letter files the page wrote during the last `days` days (and today)."""
    base = web_dir(cfg)
    today = today or datetime.date.today()
    out = []
    for i in range(max(0, int(days)) + 1):
        d = os.path.join(base, (today - datetime.timedelta(days=i)).isoformat())
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if name.endswith(".eml"):
                with open(os.path.join(d, name), "rb") as f:
                    out.append(f.read())
    return out


def page(cfg, method, f, lang=None, today=None, now=None):
    """→ (status, title, inner html, why). why: '' | format | sig | date | old | again | fail | ok."""
    L = _tx(lang or f.get("g"))
    ok, lid, code, tid, test, why = check(f, _secret(cfg), today)
    if not ok:
        return 403, "—", f'<p class="big">{escape(L["bad"])}</p>', why
    head = (f'<p class="muted">{escape(L["letter"])} {escape(lid)}' + (f' · {escape(L["task"])} {escape(tid)}' if tid else "")
            + (" · TEST" if test else "") + "</p>")
    if method == "GET":
        ph = L["need"] if code == "Q" else L["cm"]
        hidden = "".join(f'<input type="hidden" name="{k}" value="{escape(str(f.get(k, "")), True)}">' for k in ("l", "c", "t", "x", "g", "s"))
        cls = "y" if code in ("OK", "T+") else "n"
        inner = (head + f'<form method="post" action="{PATH}">{hidden}'
                 f'<textarea name="m" rows="3" maxlength="1500" placeholder="{escape(ph, True)}" '
                 f'style="width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:10px;margin:8px 0 14px"></textarea>'
                 f'<button class="b {cls}" type="submit" data-w="{escape(L["wait"], True)}">{escape(L[code])}</button></form>'
                 f'<script>{WAIT_JS}</script>')
        return 200, L[code], inner, ""
    key = (lid, code, tid, test)
    with _lock:
        if time.time() - _last.get(key, 0) < 60:
            return 200, L[code], head + f'<p class="big">{escape(L[code])}</p>' + OK_P.format(t=escape(L["again"])), "again"
        _last[key] = time.time()
    txt = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(f.get("m", "")))[:1500].strip()
    try:
        save(cfg, lid, code, tid, test, txt, now)
    except OSError:
        with _lock:
            _last.pop(key, None)
        return 200, L[code], head + f'<p class="big">{escape(L["fail"])}</p>', "fail"
    return 200, L[code], head + f'<p class="big">{escape(L[code])}</p>' + OK_P.format(t=escape(L["done"])), "ok"
