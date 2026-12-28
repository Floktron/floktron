# -*- coding: utf-8 -*-
"""FLOKTRON · task_notice.py — one task = one Telegram message with two buttons: ✅ done · ⛔ not needed.

Used by mail_watch.py, prospects.py, gateways.py and subscriptions.py when the notice goes to Telegram (docs/TELEGRAM.md).
A press is caught by the bot (scripts/bot/telegram_bot.py): it writes one line to data/task_actions.jsonl
and the message turns into «✅ Closed · dd.mm hh:mm» (buttons gone). A text reply to the message = ✅ with a comment.
Each script then applies its own kind of presses to its own sheet on its next run (read_actions + its own offset).

    send(cfg, text, kind, key, lang, outbox=None)  → "" or an error text
    info(cfg, text, outbox=None)                   → a summary without buttons (nothing to do)
    read_actions(path, offset, kind)               → (presses of that kind, new offset)

callback_data: fk:<kind>:<key>:<y|n> (Telegram allows 64 bytes). Kinds: mail · prospect · gw · sub (0.80, scripts/subscriptions.py).
No text about sheets or columns goes to Telegram: only the fact and the two buttons.
Network: none here — the message goes through the bot's Api (scripts/bot/telegram_bot.py).
Channels (0.40, docs/CHANNELS.md): with channels.enabled each person gets the task in the channel they chose —
Telegram, their own page or e-mail (+ push) — through scripts/channels.py; a press anywhere lands in the same file.
Minimum data (0.38): before a task leaves the computer, e-mail addresses, phone numbers, IBANs, card numbers and
personal codes in its text are hidden (telegram.mask_personal, on by default) — names and subjects stay, so the task
is still clear; the details stay on the computer. The message goes with protect_content (telegram.protect_content,
on by default): it cannot be forwarded or saved from the chat."""
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

UI_LANGS = ("en", "lv", "ru")          # 1.0.2: the languages every page and every notice is written in


def ui_lang(lang):
    """The one language of the pages and the notices: company.language when everything is translated into it,
    English otherwise — never a page in one language with buttons in another. (A letter to a person in the language
    chosen for that person is a different thing and keeps its own language.)"""
    lang = str(lang or "en").lower()
    return lang if lang in UI_LANGS else "en"


LABELS = {  # kind → (✅, ⛔) per company.language
    "en": {"mail": ("✅ Answered", "⛔ Not needed"), "prospect": ("✅ Add to book", "⛔ Not a fit"), "gw": ("✅ Found", "⛔ Not needed"), "sub": ("✅ Keep", "⛔ Already cancelled")},
    "lv": {"mail": ("✅ Atbildēju", "⛔ Nav vajadzīgs"), "prospect": ("✅ Uz grāmatu", "⛔ Neder"), "gw": ("✅ Atradu", "⛔ Nav vajadzīgs"), "sub": ("✅ Paturēt", "⛔ Jau atcēlu")},
    "ru": {"mail": ("✅ Ответил", "⛔ Не нужно"), "prospect": ("✅ В книгу", "⛔ Не подходит"), "gw": ("✅ Нашёл", "⛔ Не нужно"), "sub": ("✅ Оставить", "⛔ Уже отменил")},
    "de": {"mail": ("✅ Beantwortet", "⛔ Nicht nötig"), "prospect": ("✅ Ins Buch", "⛔ Passt nicht"), "gw": ("✅ Gefunden", "⛔ Nicht nötig"), "sub": ("✅ Behalten", "⛔ Schon gekündigt")},
    "et": {"mail": ("✅ Vastasin", "⛔ Pole vaja"), "prospect": ("✅ Raamatusse", "⛔ Ei sobi"), "gw": ("✅ Leidsin", "⛔ Pole vaja"), "sub": ("✅ Jätta alles", "⛔ Juba tühistasin")},
    "lt": {"mail": ("✅ Atsakiau", "⛔ Nereikia"), "prospect": ("✅ Į knygą", "⛔ Netinka"), "gw": ("✅ Radau", "⛔ Nereikia"), "sub": ("✅ Palikti", "⛔ Jau atšaukiau")},
}


_MASKS = [
    # e-mail: first letter + domain — «a…@demo.lv»
    (re.compile(r"\b([A-Za-z0-9])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,24})\b"), lambda m: f"{m.group(1)}…@{m.group(2)}"),
    # IBAN: country + last 4 — «LV…1234»
    (re.compile(r"\b([A-Z]{2})\d{2}(?:[ ]?[A-Z0-9]){11,30}\b"), lambda m: m.group(1) + "…" + re.sub(r"\W", "", m.group(0))[-4:]),
    # card number (13–19 digits, spaces or dashes)
    (re.compile(r"\b(?:\d[ -]?){12,18}\d\b"), lambda m: "••••" + re.sub(r"\D", "", m.group(0))[-4:]),
    # personal code: LV 6+5 digits, LT/EE 11 digits starting 3–6
    (re.compile(r"\b\d{6}-[0-9]\d{4}\b|\b[3-6]\d{10}\b"), lambda m: "<personal code>"),
    # phone with a country code: +371 2…  → «+371 …67»
    (re.compile(r"\+\d{1,3}[ ()-]{0,2}\d(?:[ ()-]?\d){5,13}"), lambda m: m.group(0)[:4].rstrip() + " …" + re.sub(r"\D", "", m.group(0))[-2:]),
]


def mask_personal(text):
    """Hide contact and payment details in a task text; names, subjects and amounts stay."""
    s = str(text)
    for rx, fn in _MASKS:
        s = rx.sub(fn, s)
    return s


def via_telegram(cfg, section_cfg=None):
    """True when this module's notice goes to Telegram (its own notify:, else telegram.enabled) — the same rule as mail_watch."""
    how = (section_cfg or {}).get("notify") or ("telegram" if (cfg.get("telegram") or {}).get("enabled") else "mail")
    return how == "telegram"


def key_of(s):
    """Short stable key for long ids (Message-ID)."""
    return hashlib.sha1(str(s).encode("utf-8"), usedforsecurity=False).hexdigest()[:10]


def buttons(kind, key, lang="en"):
    key = re.sub(r"[^A-Za-z0-9_\-]", "", str(key))[:40]
    yes, no = LABELS[ui_lang(lang)].get(kind) or ("✅", "⛔")
    return [[{"text": yes, "callback_data": f"fk:{kind}:{key}:y"}, {"text": no, "callback_data": f"fk:{kind}:{key}:n"}]]


def data_dir(cfg):
    tg = cfg.get("telegram") or {}
    d = os.path.expanduser(tg.get("data_dir") or os.path.join(ROOT, "data"))
    if not os.path.isabs(d):
        d = os.path.join(os.path.dirname(cfg.get("_path") or os.path.join(ROOT, "config", "x")), d)
    return d


def actions_path(cfg):
    return os.path.join(data_dir(cfg), (cfg.get("telegram") or {}).get("actions_file") or "task_actions.jsonl")


def _deliver(cfg, text, markup, outbox):
    tg = cfg.get("telegram") or {}
    if tg.get("mask_personal", True) is not False:
        text = mask_personal(text)
    if outbox:   # tests and trial runs: a file instead of Telegram
        os.makedirs(outbox, exist_ok=True)
        with open(os.path.join(outbox, "telegram_tasks.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"text": text, "buttons": markup or []}, ensure_ascii=False) + "\n")
        if (cfg.get("channels") or {}).get("enabled"):   # 0.40: the same file for tests, plus each person's own channel
            import channels
            return channels.deliver(cfg, text, markup, lambda t, m: "", outbox=outbox)
        return ""
    if (cfg.get("channels") or {}).get("enabled"):       # 0.40: each person's own channel (docs/CHANNELS.md)
        import channels
        return channels.deliver(cfg, text, markup, lambda t, m: _telegram(cfg, t, m))
    return _telegram(cfg, text, markup)


def _telegram(cfg, text, markup, keep=True):
    """keep=False — the caller has already written the full text to the person's page (telegram.short_messages)."""
    tg = cfg.get("telegram") or {}
    import short_tg
    short = short_tg.line(cfg, text, markup, keep)       # 1.1.31: one line without names, the text and the buttons are on the page
    if short is not None:
        text, markup = short, None
        if not text:
            return ""
    ids = [str(x) for x in (tg.get("manager_chat_ids") or [])]
    if not ids:
        return "Telegram: telegram.manager_chat_ids is empty"
    try:
        from bot.telegram_bot import Api, token_from
        api = Api(token_from(tg), timeout=20)
    except Exception as e:  # noqa: BLE001
        return f"Telegram: {e}"[:120]
    for cid in ids:
        p = {"chat_id": cid, "text": text[:3900], "disable_web_page_preview": True}
        if tg.get("protect_content", True) is not False:
            p["protect_content"] = True
        if markup:
            p["reply_markup"] = {"inline_keyboard": markup}
        try:
            res = api.call("sendMessage", **p)
        except Exception as e:  # noqa: BLE001
            return f"Telegram: {str(e)[:80]}"
        if markup and isinstance(res, dict) and res.get("message_id"):
            try:   # lets the bot find the task when someone replies with text
                with open(os.path.join(data_dir(cfg), "task_sent.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"chat": cid, "mid": res["message_id"], "y": markup[0][0]["callback_data"]}) + "\n")
            except OSError:
                pass
    return ""


def send(cfg, text, kind, key, lang="en", outbox=None):
    return _deliver(cfg, text, buttons(kind, key, lang), outbox)


def info(cfg, text, outbox=None):
    return _deliver(cfg, text, None, outbox)


def trusted(cfg, a):
    """0.55.2: a press that may change the manager's sheets (leads, gateways, mail): in a manager's Telegram chat, or on
    the page / in a signed letter of a person who gets these tasks (channels.people.<id>.tasks). The page itself now takes
    only a task from the person's own feed (channels.own_press); this is the second lock."""
    if str(a.get("chat")) in {str(x) for x in ((cfg.get("telegram") or {}).get("manager_chat_ids") or [])}:
        return True
    if a.get("by") in ("web", "email") and a.get("chat", a["by"]) == a["by"]:   # a Telegram name may be «web» too — its chat is a number
        import channels
        return bool((channels.people(cfg).get(str(a.get("person"))) or {}).get("tasks"))
    return False


def by_desk(a):
    """A press made on the desk of the company computer. The bot writes the number of the chat, so a person whose Telegram
    name is «desk» is not the desk."""
    return a.get("by") == "desk" and a.get("chat", "desk") == "desk"


def manager_press(cfg, a):
    """The desk, or a press that `trusted` takes: what everybody sees and what goes to payment is decided by nobody else."""
    return by_desk(a) or trusted(cfg, a)


def read_actions(path, offset=0, kind=None, cfg=None):
    """New presses after byte offset → (list of dicts, new offset). A half-written last line waits for the next run.
    cfg given (0.55.2) → only the manager's presses (trusted)."""
    if not path or not os.path.exists(path):
        return [], 0
    if offset > os.path.getsize(path):
        offset = 0   # the file was made anew
    with open(path, "rb") as f:
        f.seek(offset)
        raw = f.read()
    end = raw.rfind(b"\n") + 1
    out = []
    for line in raw[:end].decode("utf-8", "replace").splitlines():
        try:
            a = json.loads(line)
        except ValueError:
            continue
        if isinstance(a, dict) and a.get("key") and a.get("ans") in ("y", "n") and (kind is None or a.get("kind") == kind) \
                and (cfg is None or trusted(cfg, a)):
            out.append(a)
    return out, offset + end


def note(a):
    """Text for the Comment column: «Telegram 25.11 10:31 ✅ “comment”»."""
    return f"Telegram {a.get('ts', '')}: {'✅' if a.get('ans') == 'y' else '⛔'}" + (f" «{str(a['comment'])[:200]}»" if a.get("comment") else "")
