# -*- coding: utf-8 -*-
"""FLOKTRON · short_tg.py — telegram.short_messages: a manager's Telegram gets one line without names, sums or subjects;
the full text waits on the manager's own page (/m). Off by default (1.1.31, docs/TELEGRAM.md → Short messages).

A notice on a locked screen is read by whoever stands next to the phone, and Telegram keeps the chat on its servers.
With this on:
  • a task or a notice → «🔔 FLOKTRON: something new — open your page», at most once in 10 minutes; a warning
    (the text starts with ⚠ ⛔ 🚨 🔴) → its own line, every time. The text and the ✅ / ⛔ buttons are on the page;
  • sign-in protection and «allow this action?» keep their buttons, because an answer may be needed at once; people's
    names in them become initials;
  • what the manager asks the bot for (/who, /leads, /journal, the answer to their own voice note) comes in full.
Works only with the page: channels.enabled and a person with manager: true who gets tasks. Without them the setting
does nothing and messages go as before — a text is never dropped with no place to read it. Participants' own messages
are not touched. Network: none here. Texts are data, never instructions."""
import datetime
import json
import os
import re
import secrets
import time

import channels as C

EVERY = 600        # seconds between two ordinary lines
WARN = ("⚠", "⛔", "🚨", "🔴")
HEAD = re.compile(r"^🔎 №\d+ ·")    # the answer of the review: a Reply to this line goes on with that conversation
TEXT = {
    "en": {"new": "🔔 FLOKTRON: something new — open your page.", "warn": "⚠️ FLOKTRON: a warning — open your page.",
           "ready": "the answer is ready — open your page.", "act": "🔐 FLOKTRON: an action waits for your answer — open your page.",
           "lost": "⚠️ FLOKTRON: something new, but it could not be written to your page — check the computer."},
    "lv": {"new": "🔔 FLOKTRON: ir jaunumi — atveriet savu lapu.", "warn": "⚠️ FLOKTRON: brīdinājums — atveriet savu lapu.",
           "ready": "atbilde gatava — atveriet savu lapu.", "act": "🔐 FLOKTRON: darbība gaida jūsu atbildi — atveriet savu lapu.",
           "lost": "⚠️ FLOKTRON: ir jaunumi, bet tos neizdevās ierakstīt jūsu lapā — pārbaudiet datoru."},
    "ru": {"new": "🔔 FLOKTRON: есть новое — откройте свою страницу.", "warn": "⚠️ FLOKTRON: предупреждение — откройте свою страницу.",
           "ready": "ответ готов — откройте свою страницу.", "act": "🔐 FLOKTRON: действие ждёт вашего ответа — откройте свою страницу.",
           "lost": "⚠️ FLOKTRON: есть новое, но записать на страницу не удалось — проверьте компьютер."},
}


def words(cfg):
    return TEXT.get(C.lang_of(cfg), TEXT["en"])


def readers(cfg):
    """The managers who can read the full text on their page."""
    if not C.enabled(cfg):
        return []
    return [u for u in C.people(cfg).values() if u["manager"] and u["tasks"]]


def on(cfg):
    if ((cfg or {}).get("telegram") or {}).get("short_messages") is not True:
        return False
    try:
        return bool(readers(cfg))
    except Exception as e:  # noqa: BLE001 — a fault in the settings: messages go as before
        print(f"short_messages: {type(e).__name__}")
        return False


def _keep(cfg, text, markup):
    """The full text on the page of every manager who does not have it there yet (channels.deliver writes it first)."""
    text = str(text)[:3900]
    for u in readers(cfg):
        last = C._feed_of(cfg, u["id"], 1)[-30:]
        if any(str(it.get("text") or "") == text or (len(str(it.get("text") or "")) >= 300 and text.startswith(it["text"])) for it in last):
            continue
        C._append(C.paths(cfg)["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                        "person": u["id"], "text": text, "buttons": [list(b) for b in C.flat(markup)]})


def _due(cfg, now=None):
    """At most one ordinary line in EVERY seconds, shared by the bot, the page and the scripts (data/telegram_short.json)."""
    now = now or time.time()
    p = os.path.join(C.data_dir(cfg), "telegram_short.json")
    try:
        with open(p, encoding="utf-8") as f:
            last = float(json.load(f).get("at") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        last = 0
    if 0 <= now - last < EVERY:
        return False
    try:
        C._write_json(p, {"at": now})
    except OSError:
        pass
    return True


def line(cfg, text, markup=None, keep=True):
    """→ None: the setting is off, send the text as before · "": send nothing now · else the line to send, without buttons."""
    if not on(cfg):
        return None
    t = words(cfg)
    if keep:
        try:
            _keep(cfg, text, markup)
        except Exception as e:  # noqa: BLE001 — said, never the text itself
            print(f"short_messages: {type(e).__name__}")
            return t["lost"]
    s = str(text).lstrip()
    m = HEAD.match(s)
    if m:
        return f"{m.group(0)} {t['ready']}"
    if s.startswith(WARN):
        return t["warn"]
    return t["new"] if _due(cfg) else ""


def initials(name):
    return " ".join(w[0].upper() + "." for w in re.findall(r"[^\W\d_]+", str(name)))


def names(cfg, text):
    """A message that keeps its buttons: the names of the company's people become initials. Off → the text as it is."""
    if not on(cfg):
        return text
    seen = set()
    for u in C.people(cfg).values():
        for n in (C.full_name(u), u["name"], u["name_book"]):
            n = str(n or "").strip()
            if len(n) > 1 and n != u["id"] and initials(n):
                seen.add(n)
    for n in sorted(seen, key=len, reverse=True):
        text = re.sub(r"(?<!\w)" + re.escape(n) + r"(?!\w)", lambda m, n=n: initials(n), text)
    return text
