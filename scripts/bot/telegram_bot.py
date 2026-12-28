# -*- coding: utf-8 -*-
"""FLOKTRON · bot/telegram_bot.py — Telegram bot: a configurable dialog (funnel) that turns chats into leads.
Task buttons v1.1 (2026-11-27): every task message works on its own, in any order — the press is answered first
(Telegram stops the spinner only on that answer), the task key comes only from callback_data, the message pressed
is edited; a second press on a closed task answers «already closed» and writes nothing.
Network v1.2 (2026-11-27): IPv4 first, at most 5 s to connect per address — a dead IPv6 route used to freeze every
Telegram call for the whole timeout (60 s), so presses made meanwhile arrived too late («query is too old»).

The dialog lives in a YAML file (config/bot_flow.yaml, example: config/bot_flow.example.yaml):
steps with a text, buttons (choose → next step) or a typed answer (text / phone / email / number).
The last step saves the lead to data/floktron_leads.xlsx and tells the manager in Telegram.
Every step reached is written to the "Events" sheet, so you can see where people stop (the funnel).

No extra packages: only the Python standard library + openpyxl + PyYAML (already used by FLOKTRON).
The bot talks only to api.telegram.org. It stores nothing outside data/.

Setup (5 minutes):
    1. In Telegram open @BotFather → /newbot → copy the token.
    2. export FLOKTRON_TG_TOKEN=...            (or macOS Keychain, telegram.keychain_service in config.yaml)
    3. python3 scripts/bot/telegram_bot.py --check      # token works? shows the bot name
    4. Write /id to your bot → it answers your chat id → put it in telegram.manager_chat_ids
    5. python3 scripts/bot/telegram_bot.py --loop       # keep running (launchd/systemd keep it alive)

Other modes:
    --once     read new messages once and exit (for a scheduler every 1–2 minutes)
    --flow-check   validate the dialog file and print the step tree, no network
Voice (telegram.voice, optional): a team member sends a voice message → it is transcribed on this computer
(scripts/voice.py) → saved to data/voice_reports.xlsx and sent to the manager as text. Audio summary: when a text file
voice.pulse_dir/pulse_<YYYY-MM-DD>.txt appears (written by the morning AI run), the bot reads it aloud and sends the audio
to the managers — to listen in the car. See docs/VOICE.md.
The team (manager_chat_ids, team_chat_ids, voice users) never gets the client dialog: free text and /start give a short help;
tasks come one per message with two buttons ✅ / ⛔ (scripts/task_notice.py) — a press is written to data/task_actions.jsonl
and the message turns into «✅ Closed · dd.mm hh:mm»; a text reply to a task message closes it with the comment. /client — try the dialog.
Screenshots for troubleshooting (0.82, telegram.debug_shots, off by default): a photo or an image file from a manager is
saved next to the bot's data (debug_shots/ + shots.jsonl) — from nobody else; 0.89.1: without EXIF / location, a picture
sent «as a file» shrunk to max_px, at most max_mb. /desk (0.82, telegram.desk_restart_ok): the
manager restarts the desk from the phone after «Yes» — one request file, the desk takes it itself.
Phone confirm (0.89, telegram.phone_confirm, off by default): right after Start by an invite the bot asks «📱 Confirm my
number» (Telegram's contact button — the person's own number only) and keeps a fingerprint of the digits, not the number;
/phone asks again. The desk «👥 Team» compares it with the phone typed there (docs/TEAM.md).
The manager's own «/» menu (0.83, telegram.manager_menu): «restart» and «desk» are listed only in a manager's chat.
Trusted debuggers (0.83, telegram.debuggers, off by default, scripts/debuggers.py): /debugger add <name> [level] [days] gives
a one-time link; that person may send a picture with a note and read /journal — nothing else; /debugger off <n> ends it at once.
Manager commands (only from manager_chat_ids): /leads — last 10 leads · /funnel — how many reached each step · /pulse — audio summary now ·
/channels — watched channels; forward a post from a public channel to add it (telegram.channels_file) ·
/backup — password-protected backup of the whole setup now, kept on the computer (docs/MOVE.md) ·
/version — this FLOKTRON version and the newest one (docs/UPDATES.md); a new version is told to the managers once
/later — 0.63: pause the security-update reminders for 7 days (they stop by themselves after the update)
/words — radar keywords now searched · /addword <words> — add one · /delword <words> — pause one (docs/INDUSTRY_PACKS.md)
Work time (worktime.enabled, docs/WORKTIME.md): the team gets three buttons — ▶ Start (one location point when worktime.geo) ·
⏸ Pause · ⏹ End; /hours — my hours · /who — who is at work now (managers)
«📍 Confirm place» (worktime.place_check, off by default): /mesto — the manager picks a person on shift, the person taps
«📍 Send place» (one point) or «✖ Not now»; the worker's /mesto shows their own log (scripts/place_check.py)
Anyone: /start (optionally /start <source>, e.g. t.me/<bot>?start=qr_bucket) · /menu · /privacy · /forget · /id
  — only with telegram.strangers: dialog. Default since 0.38 (strangers: ignore): the bot answers NOBODY outside
  manager_chat_ids / team_chat_ids / voice users / people who joined with a valid invite — no dialog, no data kept
  (only /id while manager_chat_ids is still empty, for the first setup).

Security (0.38, docs/TELEGRAM.md «If the bot is taken over»):
  token — environment variable or the system store (macOS Keychain, Windows Credential Manager / Linux Secret Service
  via `keyring`, Linux secret-tool), never a file: `--set-token` asks for it hidden and checks it;
  nothing that looks like a token reaches the console or data/bot.log;
  task messages, leads and voice notes go with protect_content (no forwarding, no saving);
  invite links work once, for one person, and can expire; /remove <chat id> takes a person out at once (managers).
"""
import argparse
import datetime
import hashlib
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, SCRIPTS)
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)

API = "https://api.telegram.org/bot{token}/{method}"
MAX_TEXT = 500            # longest typed answer we keep
CLOSED_KEEP = 500         # closed task messages remembered in bot_state.json (a second press → «already closed»)
MAX_PER_MINUTE = 30       # messages from one chat per minute; more are ignored (flood guard)
SENDERS = 4               # 0.69.2: answers to presses sent in the background at once (Telegram allows ~30 a second)
SOURCE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")   # Telegram deep-link payload rules
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")
PHONE_RE = re.compile(r"^\+?[0-9 ()-]{7,20}$")
LEAD_COLUMNS = ["Date", "Lead ID", "Source", "Language", "Telegram", "Chat ID", "Stage", "Name", "Company",
                "Phone", "Email", "Answers", "Next step", "Owner", "Updated"]
CORE_FIELDS = {"name": "Name", "company": "Company", "phone": "Phone", "email": "Email"}
VOICE_COLUMNS = ["Date", "Chat ID", "Telegram", "Who / ray", "Seconds", "Transcript", "File", "Status"]
VOICE_TEXT = {  # replies to the person who sent a voice message (override in telegram.voice.texts)
    "saved": "✅ Report saved:\n«{text}»\nIf something is wrong — just send another voice message.",
    "later": "✅ Voice message received — it will be transcribed a little later.",
    "not_team": "Voice reports are accepted only from the team. Please write your question as text 🙂",
    "off": "Please write your message as text 🙂",
    "note": "📝 Saved to «Notes»:\n«{text}»",                          # 0.99.21: the manager's own voice / audio file
    "ask": "❓ It sounds like a question — №{n}. The answer comes here and into the note.",   # ask-v1
    "not_audio": "⚠️ This file is not an audio recording — it was not kept. Please send a voice message.",
    "too_big": "⚠️ This audio file is bigger than 20 MB — Telegram does not give it to the bot. Please split it or send it as a voice message.",
}
# 0.99.21: an audio file sent «as a file» (Voice Memos .m4a, .mp3 …) is taken like a voice message
AUDIO_EXT = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".oga", ".opus", ".flac", ".caf")
AUDIO_MIME = {"audio/ogg": ".oga", "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a",
              "audio/m4a": ".m4a", "audio/aac": ".aac", "audio/x-aac": ".aac", "audio/wav": ".wav", "audio/x-wav": ".wav",
              "audio/wave": ".wav", "audio/flac": ".flac", "audio/x-flac": ".flac", "audio/opus": ".opus", "audio/x-caf": ".caf"}
AUDIO_MAX_BYTES = 20 * 1024 * 1024        # the Bot API gives a bot files up to 20 MB


TEAM_TEXT = {  # replies in the team's own chat — managers never get the client dialog (override in telegram.team_texts)
    "help": "This is your work chat. One message = one task: ✅ done · ⛔ not needed.\n"
            "Or reply to a task message with text — it closes with your comment.\n/pulse — audio summary · /client — try the client dialog",
    "closed_y": "✅ Closed", "closed_n": "⛔ Not needed", "toast": "Saved ✅", "toast_n": "Saved ⛔",
    "toast_already": "ℹ️ Already closed",
    "reply_closed": "✅ Closed with your comment.", "already": "ℹ️ This task is already closed.",
}


MENU_TEXT = {"restart": "Restart the bot", "desk": "Restart the desk", "debuggers": "Trusted debuggers",
             "journal": "Troubleshooting journal"}   # the manager's «/» menu (override in telegram.menu_texts)
DBG_TEXT = {  # the white list of trusted debuggers (override in telegram.debuggers.texts)
    "off": "ℹ️ The list of debuggers is off (telegram.debuggers.enabled).",
    "usage": "/debuggers — the list\n/debugger add <name> [level 1–3] [days]\n/debugger level <n> <1–3>\n"
             "/debugger extend <n> [days]\n/debugger off <n>\n"
             "/journal — last lines",
    "empty": "The list is empty. /debugger add <name> [level 1–3] [days]",
    "row": "{n}. {name} · level {level} · until {until} · {state}",
    "joined": "joined", "waiting": "link not opened yet",
    "added": "✅ {name} · level {level} · until {until}.\nSend this link to that person only — it works once, for {hours} h:\n"
             "{link}\nThey will be able to send a picture with a note and read the journal. Nothing else.",
    "added_nolink": "✅ {name} · level {level} · until {until}.\nNo link (telegram.bot_username is empty). The one-time "
                    "message for that person to send to the bot:\n/start dbg-{code}",
    "full": "The list is full ({max}). Turn someone off first: /debugger off <n>",
    "exists": "A person with this name is already on the list.",
    "bad": "Not understood.\n",
    "level_set": "✅ {name} · level {level}", "turned_off": "✅ {name} is off the list. The bot no longer answers them.",
    "not_found": "No such person on the list. /debuggers",
    "welcome": "✅ {name}, you are on the list of debuggers until {until} (level {level}).\nSend a screenshot with a note about "
               "what is wrong. /journal shows the last lines.\nPictures travel through Telegram's servers: no screens with "
               "passwords, keys or bank data.",
    "hint": "Send a screenshot with a note (the caption), or /journal.",
    "note": "📝 Noted: line {n}.",
    "journal_empty": "The journal is empty.",
    "to_manager": "🛠 {name} (level {level}): {file}\n{caption}",
    "note_to_manager": "🛠 {name} (level {level}), line {n}:\n{text}",
    "follow": "💬 №{n} — goes on from №{re}. The answer comes here.",      # reply-v1: a reply to «🔎 №N»
}

TRIAGE_ANSWER = re.compile(r"^🔎 №(\d+) ·")   # reply-v1: the first line of an answer from scripts/triage.py

# ask-v1: a question in the manager's own voice note. A «?» from the transcriber, or a sentence that starts with a question
# word (RU / LV / EN). A miss costs one short «no question here» from the assistant; no action ever follows from it.
QUESTION_WORDS = {
    "какой", "какая", "какое", "какие", "каков", "сколько", "когда", "где", "куда", "откуда", "почему", "зачем", "как",
    "кто", "кому", "чей", "чья", "чьё", "чем", "есть ли", "можно ли", "нужно ли", "правда ли", "а какая", "а какой",
    "а сколько", "а когда", "а где", "а почему", "а как", "а кто",
    "kāds", "kāda", "kādi", "kādas", "cik", "kad", "kur", "kāpēc", "kā", "kas", "kurš", "kura", "vai",
    "what", "which", "how", "when", "where", "why", "who", "whose", "is there", "are there", "can we", "do we", "does",
}
# Words that ask wherever they stand: a transcriber often gives no punctuation at all («… tell me please which version …»)
QUESTION_ANYWHERE = {
    "какой", "какая", "какое", "какие", "сколько", "почему", "зачем", "скажи", "скажите", "подскажи", "подскажите",
    "ответь", "ответьте", "расскажи", "расскажите", "напомни", "напомните", "объясни", "объясните",
    "kāds", "kāda", "kādi", "kādas", "cik", "kāpēc", "pasaki", "pasakiet", "atgādini",
    "which", "why",
}
_ASK_PHRASES = ("tell me", "remind me", "how many", "how much")
_SENTENCES = re.compile(r"[^.!?…\n]+[.!?…]?")


def is_question(text):
    """ask-v1: True when a transcript holds a question: a «?», or a sentence that begins with a question word."""
    t = str(text or "").strip()
    if not t:
        return False
    if "?" in t:
        return True
    low = t.lower()
    if QUESTION_ANYWHERE.intersection(re.findall(r"[\w-]+", low)) or any(p in low for p in _ASK_PHRASES):
        return True
    for sent in _SENTENCES.findall(t):
        words = re.findall(r"[\w-]+", sent.lower())
        if not words:
            continue
        head1, head2 = words[0], " ".join(words[:2])
        if head1 in QUESTION_WORDS or head2 in QUESTION_WORDS:
            return True
    return False


def update_check_affected(sec, cur):
    import update_check
    return update_check.affected(sec, cur, sec.get("version"))


SHOT_WORKERS = 3          # 0.92: pictures fetched at once in the background (a picture is a download, not a calculation)
SHOT_EXT = (".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif")
VIDEO_EXT = (".mp4", ".mov", ".webm")     # 0.99.81 — a short screen recording for troubleshooting (telegram.debug_shots.video)
def looks_like(kind, head):
    """1.1.8: is it a picture / an audio recording by its first bytes — never by the name or the type the sender declared.
    A page or a drawing made of text (HTML, SVG, a playlist) is neither: it is not kept and never given to a converter."""
    h = bytes(head[:16])
    if kind == "picture":
        return (h[:3] == b"\xff\xd8\xff" or h[:8] == b"\x89PNG\r\n\x1a\n" or h[:6] in (b"GIF87a", b"GIF89a")
                or (h[:4] == b"RIFF" and h[8:12] == b"WEBP")
                or (h[4:8] == b"ftyp" and h[8:12] in (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1")))
    if kind == "audio":
        return (h[:4] in (b"OggS", b"fLaC", b"caff", b"\x1a\x45\xdf\xa3") or h[:3] == b"ID3" or h[4:8] == b"ftyp"
                or (h[:4] == b"RIFF" and h[8:12] == b"WAVE") or h[:5] == b"#!AMR"
                or (len(h) > 1 and h[0] == 0xFF and h[1] & 0xE0 == 0xE0))          # MP3 / AAC frames
    return False


SHOT_TEXT = {  # replies to the manager who sent a screenshot (override in telegram.debug_shots.texts)
    "saved": "✅ Screenshot saved: {file}",
    "failed": "⚠️ The screenshot was not saved — please send it again.",
    "too_big": "⚠️ This file is too big for the bot (20 MB at most).",
    "queued": "\n№{n} — waits for the review.",
    "busy": "⏳ Too many pictures are waiting — please send this one a bit later.",
    "as_photo": "⚠️ This picture was not kept — please send it again as a photo, not as a file.",
    "not_picture": "⚠️ This file is not a picture — it was not kept. Please send a photo or a screenshot.",
    "saved_video": "✅ Video saved: {file}",
    "as_video": "⚠️ This video was not kept — please send it again as a video, not as a file.",
}
DEPT_TEXT = {  # 0.99.60 — departments in the bot (override in telegram.departments.texts)
    "taken": "✅ Taken into {dept}, №{n}",
    "where": "Where does this go?",
    "gone": "This question is no longer open — please send it again.",
    "kind": "⚠️ Not taken: pictures, PDF, text, tables and documents without macros only — no programs, scripts or archives.",
    "too_big": "⚠️ This file is too big for the bot (20 MB at most).",
    "failed": "⚠️ Not saved — please send it again.",
    "limit": "⚠️ That is {n} items today — the limit. The rest tomorrow, or ask your manager.",
    "hint": "Send a picture, a file or a note — it goes to your department. A note may name it: {tags}",
    "to_debug": "🛠 Troubleshooting",
}
DBG_MARK = re.compile(r"(?i)(?:^|\s)#(?:debug|отладка|atkļūdošana)(?=$|[\s.,;:!?])|^\s*(?:debug|отладка|atkļūdošana):")   # 0.99.60
SHOT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}_\d+\.[a-z0-9]{3,4}$")   # only the bot's own picture / video names


DESK_TEXT = {  # /desk — the manager restarts the desk from the phone (override in telegram.desk_restart_texts)
    "ask": "Restart the desk? It is back in 10–30 seconds.", "yes": "Yes, restart", "no": "No",
    "sent": "⏳ The request is left for the desk…", "cancelled": "Cancelled — the desk was not restarted.",
    "done": "✅ The desk took the request and is starting again.",
    "no_answer": "⚠️ The desk did not take the request in 2 minutes — it is probably not running. The request is withdrawn.",
    "off": "ℹ️ /desk is off (telegram.desk_restart_ok).",
}



# phone confirm (telegram.phone_confirm) — the bot asks once after an invite, or on /phone
PHONE_TEXT = {
    "en": {"ask": "📱 Please confirm your phone number: tap the button below. Telegram sends your own number to the company's "
                  "computer once — only to check that the number in the team list is right.",
           "btn": "📱 Confirm my number", "later": "Later", "ok": "✅ Thank you — your number is confirmed.",
           "other": "This is not your own contact. Tap the button to send your own number.",
           "mgr": "✅ {n} confirmed their phone number in Telegram."},
    "lv": {"ask": "📱 Lūdzu, apstipriniet savu tālruņa numuru: nospiediet pogu zemāk. Telegram vienreiz nosūtīs jūsu numuru "
                  "uzņēmuma datoram — tikai lai pārbaudītu, ka komandas sarakstā numurs ir pareizs.",
           "btn": "📱 Apstiprināt numuru", "later": "Vēlāk", "ok": "✅ Paldies — numurs apstiprināts.",
           "other": "Šis nav jūsu kontakts. Nospiediet pogu, lai nosūtītu savu numuru.",
           "mgr": "✅ {n} apstiprināja tālruņa numuru Telegram."},
    "ru": {"ask": "📱 Подтвердите, пожалуйста, свой номер телефона: нажмите кнопку ниже. Telegram один раз отправит ваш номер "
                  "на компьютер фирмы — только чтобы проверить, что в списке команды номер верный.",
           "btn": "📱 Подтвердить номер", "later": "Позже", "ok": "✅ Спасибо — номер подтверждён.",
           "other": "Это не ваш контакт. Нажмите кнопку, чтобы отправить свой номер.",
           "mgr": "✅ {n} подтвердил(а) номер телефона в Telegram."},
}

class BotError(Exception):
    pass


# ---------------------------------------------------------------- config and flow
def load_yaml(path):
    if not os.path.exists(path):
        return {}
    import yaml
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def token_service(cfg):
    return cfg.get("keychain_service") or "FLOKTRON_TG_BOT"


def token_from(cfg):
    """Environment variable → macOS Keychain → system keyring (Windows / Linux) → secret-tool. Never a file."""
    import secret_store
    env = cfg.get("token_env", "FLOKTRON_TG_TOKEN")
    tok = secret_store.get(token_service(cfg), env=env)
    if tok:
        return tok
    raise BotError(f"No bot token: run `python3 scripts/bot/telegram_bot.py --set-token` (system store "
                   f"'{token_service(cfg)}') or set environment variable {env}")


def set_token(cfg):
    """--set-token: new token from @BotFather (after /revoke) → system store → checked with getMe. Never printed."""
    import secret_store
    print("Paste the token from @BotFather and press Enter. Nothing is shown — that is normal.")
    tok = secret_store.ask_hidden("Token: ")
    if not secret_store.TG_TOKEN_RX.fullmatch(tok):
        raise BotError("This does not look like a bot token (digits:letters). Nothing saved.")
    try:
        me = Api(tok, timeout=20).call("getMe")
    except (BotError, OSError) as e:
        raise BotError(f"Telegram does not accept this token ({secret_store.redact(e, tok)}). Nothing saved.") from None
    err = secret_store.put(token_service(cfg), tok)
    if err:
        raise BotError(f"Not saved: {err}")
    print(f"✅ Token saved in {secret_store.where(token_service(cfg)) or 'the system store'} — bot @{me.get('username')}.\n"
          "   Now restart the bot. If an environment variable with an old token is set, remove it.")


def check_flow(flow):
    """Return a list of problems in the dialog file (empty = fine)."""
    probs = []
    steps = flow.get("steps") or {}
    langs = flow.get("languages") or ["en"]
    if flow.get("start") not in steps:
        probs.append(f"start step '{flow.get('start')}' is not in steps")
    finals = 0
    for sid, st in steps.items():
        if not isinstance(st, dict):
            probs.append(f"{sid}: must be a mapping")
            continue
        if not st.get("text"):
            probs.append(f"{sid}: no text")
        elif isinstance(st["text"], dict):
            miss = [l for l in langs if l not in st["text"]]
            if miss:
                probs.append(f"{sid}: text missing language(s) {', '.join(miss)}")
        kinds = [k for k in ("buttons", "input", "final") if st.get(k)]
        if len(kinds) != 1:
            probs.append(f"{sid}: needs exactly one of buttons / input / final (has {kinds or 'none'})")
        if st.get("final"):
            finals += 1
        if st.get("input") and st["input"] not in ("text", "phone", "email", "number"):
            probs.append(f"{sid}: input must be text / phone / email / number")
        if st.get("input") and not st.get("save"):
            probs.append(f"{sid}: input step needs 'save: <field>'")
        nexts = [b.get("next") for b in st.get("buttons") or [] if not b.get("url")]
        if st.get("input"):
            nexts.append(st.get("next"))
        for n in nexts:
            if n not in steps:
                probs.append(f"{sid}: next step '{n}' does not exist")
        for b in st.get("buttons") or []:
            if not b.get("label"):
                probs.append(f"{sid}: a button has no label")
            if b.get("url") and not str(b["url"]).startswith("https://"):
                probs.append(f"{sid}: link buttons must use https://")
    if not finals:
        probs.append("no final step (final: true) — leads would never be saved")
    return probs


def say(text, lang, fields=None):
    """Pick the language, fill {field} placeholders with the person's answers (never with code)."""
    if isinstance(text, dict):
        text = text.get(lang) or text.get("en") or next(iter(text.values()), "")
    fields = fields or {}
    return re.sub(r"\{(\w+)\}", lambda m: str(fields.get(m.group(1), "")), str(text or ""))


def write_pid(data_dir):
    """0.64: data/bot.pid — so a restart stops exactly THIS bot (by its number), never «every process with a similar
    name». Removed when the bot leaves normally."""
    import atexit
    p = os.path.join(data_dir, "bot.pid")
    try:
        os.makedirs(data_dir, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        return None

    def _gone():
        try:
            with open(p, encoding="utf-8") as f:
                if f.read().strip() == str(os.getpid()):
                    os.remove(p)
        except OSError:
            pass
    atexit.register(_gone)
    return p


# ---------------------------------------------------------------- Telegram API
CONNECT_TIMEOUT = 5       # seconds per address; then the next address (IPv4 is tried first)
SLOW_CALL = 5             # a Telegram call slower than this (not counting the long poll) goes to the log


class _QuickConnection(http.client.HTTPSConnection):
    """HTTPS that never hangs on one dead address: IPv4 first, short connect timeout, then the normal read timeout."""
    def connect(self):
        err = None
        addrs = socket.getaddrinfo(self.host, self.port, 0, socket.SOCK_STREAM)
        for fam, typ, proto, _, sa in sorted(addrs, key=lambda a: a[0] != socket.AF_INET):
            sock = socket.socket(fam, typ, proto)
            sock.settimeout(min(CONNECT_TIMEOUT, self.timeout or CONNECT_TIMEOUT))
            try:
                sock.connect(sa)
            except OSError as e:
                err = e
                sock.close()
                continue
            sock.settimeout(self.timeout)
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
            return
        raise err or OSError(f"cannot connect to {self.host}")


class _QuickHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_QuickConnection, req, context=self._context)


_urlopen = urllib.request.build_opener(_QuickHTTPS()).open


class Api:
    def __init__(self, token, timeout=60):
        self.token, self.timeout = token, timeout

    def call(self, method, **params):
        data = json.dumps(params).encode("utf-8")
        req = urllib.request.Request(API.format(token=self.token, method=method), data=data,
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with _urlopen(req, timeout=self.timeout) as r:  # nosec B310 - fixed https:// address
                out = json.loads(r.read(2_000_000).decode("utf-8"))
            slow = time.time() - t0 - (params.get("timeout") or 0 if method == "getUpdates" else 0)
            if slow > SLOW_CALL:
                print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} slow Telegram call {method}: {time.time() - t0:.1f}s")
        except urllib.error.HTTPError as e:
            try:
                out = json.loads(e.read(100_000).decode("utf-8"))
            except ValueError:
                raise BotError(f"{method}: HTTP {e.code}") from None
        if not out.get("ok"):
            raise BotError(f"{method}: {out.get('description', 'error')}")
        return out.get("result")


    def download(self, file_id, dest):
        """Telegram file → local path (voice messages are small .oga files)."""
        info = self.call("getFile", file_id=file_id)
        url = "https://api.telegram.org/file/bot{}/{}".format(self.token, info["file_path"])
        for n in range(3):                 # a short network drop must not lose the file: two more tries
            try:
                with _urlopen(url, timeout=self.timeout) as r:  # nosec B310 - fixed https:// address
                    data = r.read(25_000_000)
                break
            except (urllib.error.URLError, OSError):
                if n == 2:
                    raise
                time.sleep(2 * (n + 1))
        with open(dest, "wb") as f:
            f.write(data)
        return dest

    def upload(self, method, field, path, **params):
        """Send a file (sendAudio / sendDocument) as multipart/form-data."""
        import uuid
        b = uuid.uuid4().hex
        body = b""
        for k, v in params.items():
            v = json.dumps(v) if isinstance(v, (dict, list)) else str(v)
            body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        with open(path, "rb") as f:
            body += (f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{os.path.basename(path)}"\r\n'
                     f"Content-Type: application/octet-stream\r\n\r\n").encode() + f.read() + b"\r\n"
        body += f"--{b}--\r\n".encode()
        req = urllib.request.Request(API.format(token=self.token, method=method), data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        with _urlopen(req, timeout=max(self.timeout, 120)) as r:  # nosec B310 - fixed https:// address
            out = json.loads(r.read(2_000_000).decode("utf-8"))
        if not out.get("ok"):
            raise BotError(f"{method}: {out.get('description', 'error')}")
        return out.get("result")


# ---------------------------------------------------------------- storage
class Store:
    """data/bot_state.json — sessions and the update offset; data/floktron_leads.xlsx — leads and events."""

    def __init__(self, data_dir=DATA, leads_file=None):
        os.makedirs(data_dir, exist_ok=True)
        self.state_path = os.path.join(data_dir, "bot_state.json")
        self.leads_path = leads_file or os.path.join(data_dir, "floktron_leads.xlsx")
        self.state = {"offset": 0, "sessions": {}, "flood": {}}
        if os.path.exists(self.state_path):
            with open(self.state_path, encoding="utf-8") as f:
                self.state.update(json.load(f))

    def save_state(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=1)
        durable.replace(tmp, self.state_path)

    def _wb(self):
        import openpyxl
        import safe_xlsx  # noqa: F401 — typed answers never become formulas
        if os.path.exists(self.leads_path):
            return openpyxl.load_workbook(self.leads_path)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Leads"
        ws.append(LEAD_COLUMNS)
        wb.create_sheet("Events").append(["Date", "Session", "Source", "Step", "Answer"])
        wb.create_sheet("Stages").append(["Stage", "Meaning"])
        for s in [("New", "came from the bot, nobody answered yet"),
                  ("Contacted", "manager wrote or called"),
                  ("Qualified", "real need, volume and timing known"),
                  ("Offer", "offer or calculation sent"),
                  ("Test", "introductory stage on the client's water"),
                  ("Won", "paid / contract"),
                  ("Lost", "no — reason in Next step"),
                  ("Deleted", "person asked to forget their data")]:
            wb["Stages"].append(list(s))
        return wb

    def add_event(self, session, source, step, answer=""):
        wb = self._wb()
        wb["Events"].append([now_str(), session, source, step, str(answer)[:120]])
        self._save(wb)

    def add_lead(self, row):
        wb = self._wb()
        wb["Leads"].append([row.get(c, "") for c in LEAD_COLUMNS])
        self._save(wb)

    def forget(self, chat_id):
        """Blank personal data of this chat in Leads (row stays for counting, stage = Deleted)."""
        if not os.path.exists(self.leads_path):
            return 0
        wb = self._wb()
        ws, n = wb["Leads"], 0
        idx = {c: i for i, c in enumerate(LEAD_COLUMNS)}
        for row in ws.iter_rows(min_row=2):
            if str(row[idx["Chat ID"]].value) == str(chat_id):
                for c in ("Telegram", "Chat ID", "Name", "Company", "Phone", "Email", "Answers"):
                    row[idx[c]].value = ""
                row[idx["Stage"]].value = "Deleted"
                row[idx["Updated"]].value = now_str()
                n += 1
        self._save(wb)
        return n

    def add_voice(self, row, path=None):
        """data/voice_reports.xlsx, sheet Voice: one row per voice message."""
        import openpyxl
        import safe_xlsx  # noqa: F401
        path = path or os.path.join(os.path.dirname(self.state_path), "voice_reports.xlsx")
        if os.path.exists(path):
            wb = openpyxl.load_workbook(path)
        else:
            wb = openpyxl.Workbook()
            wb.active.title = "Voice"
            wb.active.append(VOICE_COLUMNS)
        wb["Voice"].append([row.get(c, "") for c in VOICE_COLUMNS])
        for _ in range(5):
            try:
                wb.save(path)
                return path
            except PermissionError:
                time.sleep(3)
        raise BotError("voice_reports.xlsx is locked (open in Excel?)")

    def last_leads(self, k=10):
        if not os.path.exists(self.leads_path):
            return []
        rows = list(self._wb()["Leads"].iter_rows(min_row=2, values_only=True))
        return rows[-k:]

    def funnel(self):
        if not os.path.exists(self.leads_path):
            return {}
        seen = {}
        for d, sess, src, step, ans in self._wb()["Events"].iter_rows(min_row=2, values_only=True):
            seen.setdefault(step, set()).add(sess)
        return {k: len(v) for k, v in seen.items()}

    def _save(self, wb):
        for _ in range(5):
            try:
                wb.save(self.leads_path)
                return
            except PermissionError:      # open in Excel — wait a little
                time.sleep(3)
        raise BotError("data/floktron_leads.xlsx is locked (open in Excel?) — lead kept in bot_state.json")


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def session_id(chat_id, started):
    return hashlib.sha256(f"{chat_id}:{started}".encode()).hexdigest()[:10]


# ---------------------------------------------------------------- the bot
def rp_abs(vc, bot):
    """telegram.voice.reports_file → an absolute path (relative to the config file), or None."""
    rp = vc.get("reports_file")
    if rp and not os.path.isabs(os.path.expanduser(rp)):
        rp = os.path.join(os.path.dirname(bot.config_path or bot.store.state_path), rp)
    return rp and os.path.expanduser(rp)


LOCK_TEXT = ("🚨 FLOKTRON: lockdown is on. Nothing is taken from this chat until it is taken off on the company computer "
             "(python3 scripts/lockdown.py off).")

class Bot:
    def __init__(self, api, flow, cfg, store):
        self.api, self.flow, self.cfg, self.store = api, flow, cfg, store
        self.steps = flow["steps"]
        self.langs = flow.get("languages") or ["en"]
        self.managers = {str(x) for x in cfg.get("manager_chat_ids") or []}
        self.config_path = cfg.get("_config_path")
        voice_users = (cfg.get("voice") or {}).get("users") or {}
        # the team: managers + team_chat_ids + voice users — tasks, buttons ✅/⛔, never the client funnel
        self.team = self.managers | {str(x) for x in cfg.get("team_chat_ids") or []} | {str(k) for k in voice_users}
        self.team_base = set(self.team)
        # 0.38: strangers (not team) — "ignore" (default): no answer, nothing kept · "dialog": the client funnel
        self.strangers = "dialog" if str(cfg.get("strangers") or "ignore").lower() == "dialog" else "ignore"
        self.protect = cfg.get("protect_content", True) is not False   # team messages: no forwarding / saving
        self._people_mtime = None
        self.ttext = {**TEAM_TEXT, **(cfg.get("team_texts") or {})}
        # work time (scripts/worktime.py, docs/WORKTIME.md): top-level worktime: of config.yaml, passed in by main()
        self.wt = {"worktime": cfg.get("_worktime") or {}, "company": cfg.get("_company") or {},
                   "telegram": {"voice": {"users": voice_users}}}
        self.wt_on = bool(self.wt["worktime"].get("enabled"))
        if self.wt_on:   # + who joined with an invite link t.me/<bot>?start=<code> (worktime.invites)
            import worktime
            self.wt["worktime"] = {**self.wt["worktime"], "people": {**worktime.joined(self.wt_path()),
                                                                     **(self.wt["worktime"].get("people") or {})}}
            self.team |= {str(k) for k in self.wt["worktime"].get("people") or {}}
            self.team |= self.pc_requesters()
            self._people_mtime = self._people_stamp()
        if self.strangers == "ignore":   # minimum data: unfinished client dialogs of strangers are not kept
            old = [c for c in list(self.store.state.get("sessions") or {}) if c not in self.team]
            for c in old:
                self.store.state["sessions"].pop(c, None)
            if old:
                self.store.save_state()
                print(f"{now_str()} strangers: ignore — {len(old)} old client dialog(s) removed from bot_state.json")

    def _people_stamp(self):
        import worktime
        try:
            return os.path.getmtime(worktime.joined_path(self.wt_path()))
        except OSError:
            return None

    def refresh_team(self):
        """Someone was removed (worktime.py remove) or joined meanwhile → the team follows without a restart."""
        if not self.wt_on or self._people_stamp() == self._people_mtime:
            return
        import worktime
        self._people_mtime = self._people_stamp()
        joined = worktime.joined(self.wt_path())
        self.wt["worktime"]["people"] = {**joined, **((self.cfg.get("_worktime") or {}).get("people") or {})}
        self.team = self.team_base | {str(k) for k in self.wt["worktime"]["people"]} | self.pc_requesters()

    # ---- sending
    def m_full(self):
        """1.1.31: the whole config for telegram.short_messages (the bot itself holds only its own part) — read again when
        the file changes. None — the setting is off or there is no file."""
        if self.cfg.get("short_messages") is not True or not self.config_path:
            return None
        try:
            at = os.path.getmtime(self.config_path)
            if getattr(self, "_m_full", (0, None))[0] != at:
                import channels
                self._m_full = (at, channels.load_cfg(self.config_path))
            return self._m_full[1]
        except Exception as e:  # noqa: BLE001 — an unreadable config: messages go as before
            print(f"{now_str()} short_messages: {type(e).__name__}")
            return None

    def m_send(self, m, text, **k):
        """A notice to a manager: with telegram.short_messages — one line, the text is on their page (scripts/short_tg.py)."""
        full = self.m_full()
        if full:
            import short_tg
            last = getattr(self, "_m_said", None)
            if last and last[0] == text and time.time() - last[2] < 60:      # the next manager of the same notice
                short = last[1]
            else:
                short = short_tg.line(full, text)
                self._m_said = (text, short, time.time())
            if short is not None:
                return self.send(m, short, **k) if short else None
        return self.send(m, text, **k)

    def send(self, chat_id, text, keyboard=None, contact_button=None, markup=None, protect=False, later=False):
        p = {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}
        if protect and self.protect:
            p["protect_content"] = True      # the message cannot be forwarded or saved
        if markup:
            p["reply_markup"] = markup
        elif keyboard:
            p["reply_markup"] = {"inline_keyboard": keyboard}
        elif contact_button:
            p["reply_markup"] = {"keyboard": [[{"text": contact_button, "request_contact": True}]],
                                 "resize_keyboard": True, "one_time_keyboard": True}
        else:
            p["reply_markup"] = {"remove_keyboard": True}
        if later:
            return self.later("sendMessage", **p)
        return self.api.call("sendMessage", **p)

    def later(self, method, **p):
        """0.69.2: the answer to a press goes out from a few senders in the background, so the next press is handled at once.
        Before, 250 people pressing «Start» at 08:00 waited for each other's answers from Telegram (the last ~2.5 min).
        Without the running loop (tests, --once) — at once, as before. Errors are printed, never stop the bot."""
        pool = getattr(self, "_pool", None)
        if pool is None:
            try:
                return self.api.call(method, **p)
            except BotError as e:
                print(f"{now_str()} {method}: {e}")
                return None
        pool.submit(self._out, method, p)
        return None

    def _out(self, method, p):
        for attempt in (0, 1):
            try:
                return self.api.call(method, **p)
            except (BotError, OSError) as e:
                m = re.search(r"retry after (\d+)", str(e))
                if attempt == 0 and m:                    # Telegram: too many at once → wait as it asks, once
                    time.sleep(min(int(m.group(1)), 30))
                    continue
                print(f"{now_str()} {method}: {e}")
                return None

    def senders(self, n=SENDERS):
        """The background senders for answers to presses (started by poll(); the load test starts them itself)."""
        if getattr(self, "_pool", None) is None and n:
            import concurrent.futures
            self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=n, thread_name_prefix="tg-out")
        return getattr(self, "_pool", None)

    def show(self, chat_id, sess):
        sid = sess["step"]
        st = self.steps[sid]
        lang = sess.get("lang") or self.langs[0]
        text = say(st["text"], lang, sess["fields"])
        if st.get("buttons"):
            kb = []
            for i, b in enumerate(st["buttons"]):
                label = say(b["label"], lang)[:64]
                if b.get("url"):
                    kb.append([{"text": label, "url": b["url"]}])
                else:
                    kb.append([{"text": label, "callback_data": f"s:{sid}:{i}"[:64]}])
            self.send(chat_id, text, keyboard=kb)
        elif st.get("input") == "phone":
            self.send(chat_id, text, contact_button=say(self.flow.get("share_phone_label", "Share phone"), lang))
        else:
            self.send(chat_id, text)
        if not sess.get("logged_" + sid):
            sess["logged_" + sid] = True
            self.store.add_event(sess["id"], sess.get("source", ""), sid)
        if st.get("final"):
            self.finish(chat_id, sess)

    def finish(self, chat_id, sess):
        f = dict(sess["fields"])
        answers = "; ".join(f"{k}: {v}" for k, v in f.items() if k not in CORE_FIELDS)
        lead_id = "TG-" + datetime.date.today().strftime("%y%m%d") + "-" + sess["id"][:4].upper()
        row = {"Date": now_str(), "Lead ID": lead_id, "Source": sess.get("source", ""),
               "Language": sess.get("lang", ""), "Telegram": sess.get("user", ""), "Chat ID": str(chat_id),
               "Stage": "New", "Answers": answers, "Next step": self.flow.get("next_step", "Contact within 1 hour"),
               "Owner": "", "Updated": now_str()}
        for k, col in CORE_FIELDS.items():
            row[col] = f.get(k, "")
        try:
            self.store.add_lead(row)
        except BotError:
            self.store.state.setdefault("unsaved_leads", []).append(row)
        note = [f"🆕 {lead_id} · {row['Source'] or 'direct'} · {row['Language']}",
                f"{row['Name']} {('· ' + row['Company']) if row['Company'] else ''}".strip(),
                f"☎ {row['Phone'] or '—'} · ✉ {row['Email'] or '—'} · {row['Telegram'] or ''}",
                answers]
        for m in self.managers:
            try:
                self.m_send(int(m), "\n".join(x for x in note if x), protect=True)
            except BotError:
                pass
        sess["done"] = True

    def start(self, chat_id, user, payload=""):
        started = time.time()
        source = payload if SOURCE_RE.match(payload or "") else ""
        sess = {"id": session_id(chat_id, started), "step": self.flow["start"], "fields": {},
                "source": source, "user": user, "started": started,
                "lang": self.langs[0] if len(self.langs) == 1 else ""}
        self.store.state["sessions"][str(chat_id)] = sess
        self.show(chat_id, sess)

    # ---- receiving
    def flood(self, chat_id):
        key, minute = str(chat_id), int(time.time() // 60)
        rec = self.store.state["flood"].get(key, [minute, 0])
        rec = [minute, rec[1] + 1] if rec[0] == minute else [minute, 1]
        self.store.state["flood"][key] = rec
        return rec[1] > MAX_PER_MINUTE

    def stranger(self, chat_id):
        return str(chat_id) not in self.team

    def ignore(self, what, chat_id):
        """A stranger with strangers: ignore — no answer, nothing kept; only a count in the log (no text, no name)."""
        n = self.store.state.setdefault("ignored", {})
        day = datetime.date.today().isoformat()
        n[day] = int(n.get(day, 0)) + 1
        for k in sorted(n)[:-14]:
            n.pop(k, None)
        if n[day] in (1, 10, 100):
            print(f"{now_str()} ignored {what} from a chat outside the team (today: {n[day]})")

    def locked_chat(self, upd):
        """0.99.26: scripts/lockdown.py is on → nothing is taken from a manager's chat or from a trusted debugger: no
        command, no picture, no press. One line back, at most once in 10 minutes. The team's work chats go on.
        The lock is taken off only on the company computer — never from here."""
        try:
            import lockdown
            if not lockdown.active(self.dbg_dir()):
                return False
        except Exception:  # noqa: BLE001
            return False
        q = upd.get("callback_query") or {}
        chat_id = ((q.get("message") or upd.get("message") or {}).get("chat") or {}).get("id")
        if chat_id is None:
            return False
        dbg = None
        if str(chat_id) not in self.managers:
            try:
                dbg = self.dbg_on() and self.dbg_who(chat_id)
            except Exception:  # noqa: BLE001
                dbg = None
            if not dbg:
                return False
        if q:
            self._answer(q)
        told = self.__dict__.setdefault("_lock_told", {})
        if time.time() - told.get(str(chat_id), 0) > 600:
            told[str(chat_id)] = time.time()
            self.send(chat_id, (self.cfg.get("menu_texts") or {}).get("locked") or LOCK_TEXT)
        return True

    def handle(self, upd):
        self.refresh_team()
        if self.locked_chat(upd):
            return
        if "callback_query" in upd:
            q = upd["callback_query"]
            if not isinstance(q.get("message"), dict) or not (q["message"].get("chat") or {}).get("id"):
                return                                   # inline / too old message — nothing to act on
            chat_id = q["message"]["chat"]["id"]
            if str((q.get("from") or {}).get("id", chat_id)) != str(chat_id):
                return self._answer(q)                   # a press in someone else's chat (group) — never acts
            if str(q.get("data", "")).startswith("dp:"):     # 0.99.60: «Where does this go?» — a department's person may be
                return self.on_dept_button(q)                # outside the team; the handler itself answers nobody else
            if str(q.get("data", "")).startswith("fk:act:") and self.on_gate_button(q):   # 1.1.35: an earlier manager
                return
            if self.strangers == "ignore" and self.stranger(chat_id):
                self.ignore("a button press", chat_id)
                return self._answer(q)
            if str(q.get("data", "")).startswith("fk:"):     # task buttons ✅ / ⛔ (scripts send them to the team)
                return self.on_task_button(q)
            if str(q.get("data", "")).startswith("wt:"):     # work-time reminder: ⏹ end now / ▶ still working
                return self.on_wt_button(q)
            if str(q.get("data", "")).startswith("rg:"):     # 0.91: a rights file changed past FLOKTRON — keep / put back
                return self.on_rights_button(q)
            if str(q.get("data", "")).startswith("dk:"):     # /desk: the manager's «Yes / No» to restarting the desk
                return self.on_desk_button(q)
            if str(q.get("data", "")).startswith("pl:"):     # «📍 Confirm place»: the requester picked a person
                return self.on_pc_button(q)
            if str(q.get("data", "")).startswith("po:"):     # 0.99.39: the person's own switch «place requests outside my shift»
                return self.on_pc_consent(q)
            try:
                self.api.call("answerCallbackQuery", callback_query_id=q["id"])
            except BotError:
                pass
            if self.flood(chat_id):
                return
            self.on_button(chat_id, q.get("data", ""), q.get("from", {}))
            return
        msg = upd.get("message")
        if not msg or msg.get("chat", {}).get("type") != "private":
            return                                  # the bot works only in private chats
        chat_id = msg["chat"]["id"]
        if self.flood(chat_id):
            return
        user = "@" + msg["from"]["username"] if msg.get("from", {}).get("username") else \
            (msg.get("from", {}).get("first_name") or "")
        text = (msg.get("text") or "").strip()
        lang = (self.store.state["sessions"].get(str(chat_id)) or {}).get("lang") or self.langs[0]
        if self.voice_media(msg) and not (
                self.strangers == "ignore" and self.stranger(chat_id)):
            return self.on_voice(chat_id, user, msg)
        if text and not text.startswith("/") and self.triage_reply_of(chat_id, msg):   # reply-v1: a reply to «🔎 №N»
            return self.triage_follow(chat_id, self.triage_reply_of(chat_id, msg), text)
        if text and not text.startswith("/"):                # ask-v1: a reply to «📝 Saved to Notes» — «answer this one»
            nid, said = self.note_reply_of(chat_id, msg)
            if nid:
                q = self.voice_question(self.vcfg(), said + "\n↩ " + text, nid, sure=True)
                if q:
                    return self.send(chat_id, self.vtext("ask").replace("{n}", str(q)))
        team = str(chat_id) in self.team
        if self.wt_on and text.startswith("/start ") and re.match(r"^wt-[A-Za-z0-9_-]{4,40}$", text[7:].strip()):
            return self.wt_join(chat_id, text[7:].strip())
        if self.dept_on() and str(chat_id) not in self.managers:   # 0.99.60: a person of a department — a picture, a file
            mine = self.dept_mine(chat_id)                         # or a note goes into the department's folder
            if mine and self.dept_take(chat_id, mine, msg, text):
                return
        if not team and self.dbg_on():                   # 0.83: a trusted debugger — pictures, notes and the journal only
            if text.startswith("/start dbg-"):
                return self.dbg_join(chat_id, text[11:].strip())
            dbg = self.dbg_who(chat_id)
            if dbg:
                return self.dbg_message(chat_id, dbg, msg, text)
        if team and self.dbg_on() and str(chat_id) not in self.managers:   # 0.89.7: a team member the manager also listed as
            if text.startswith("/start dbg-"):                              # a debugger: the link works, pictures and /journal go
                return self.dbg_join(chat_id, text[11:].strip())            # to troubleshooting; the rest stays the work chat
            dbg = self.dbg_who(chat_id)
            if dbg and (text.split("@")[0] == "/journal" or (self.shot_any(msg) and self.shots_cfg().get("enabled"))):
                return self.dbg_message(chat_id, dbg, msg, text)
        if not team and self.strangers == "ignore":
            if text == "/id" and not self.managers:      # first setup only: the owner learns their own chat id
                return self.send(chat_id, f"chat id: {chat_id}")
            return self.ignore("a message", chat_id)
        if self.shot_any(msg):                           # screenshots for troubleshooting: the manager only, off by default
            if str(chat_id) in self.managers and self.shots_cfg().get("enabled"):
                return self.on_shot(chat_id, msg)
        if team and self.cfg.get("phone_confirm"):       # phone confirm: the person's own number, once, via Telegram's contact button
            if msg.get("contact"):
                return self.phone_confirm(chat_id, msg)
            if text.split("@")[0] == "/phone":
                return self.phone_ask(chat_id)
            if text in {t["later"] for t in PHONE_TEXT.values()}:
                return self.team_help(chat_id)
        if str(chat_id) in self.managers and re.match(r"^/remove(@\w+)?\s+\S+", text):
            return self.remove_cmd(chat_id, text.split(None, 1)[1].strip())
        if team and self.wt_on and self.pc_cfg().get("enabled"):
            r = self.pc_message(chat_id, msg, text)
            if r is not False:
                return r
        if team and self.wt_on and not self.wt_for(chat_id):     # work time: no in «👥 Team» → no buttons, no marks
            import worktime
            if text.split("@")[0] == "/who" and str(chat_id) in self.managers:
                return self.wt_info(chat_id, "/who")
            if msg.get("location") or worktime.which_button(text) or text.split("@")[0] == "/hours":
                return self.send(chat_id, worktime.texts(self.wt["company"].get("language", "en"))["off"])   # old buttons go away
        elif team and self.wt_on:
            if msg.get("location"):
                return self.wt_mark(chat_id, msg, "start", location=msg["location"])
            import worktime
            act = worktime.which_button(text)
            if act:
                return self.wt_mark(chat_id, msg, act)
            act = "" if msg.get("reply_to_message") else worktime.which_words(text)   # a reply to a task stays a task
            if act:
                return self.wt_ask(chat_id, msg, act)
            if text.split("@")[0] in ("/hours", "/who"):
                return self.wt_info(chat_id, text.split("@")[0])
        if team and text in ("/start", "/menu", "/help") or (team and text.startswith("/start ")):
            return self.team_help(chat_id)
        if team and text == "/client":
            return self.start(chat_id, user, "team_test")
        if text.startswith("/start"):
            return self.start(chat_id, user, text[6:].strip())
        if text == "/menu":
            return self.start(chat_id, user, (self.store.state["sessions"].get(str(chat_id)) or {}).get("source", ""))
        if text == "/id":
            return self.send(chat_id, f"chat id: {chat_id}")
        if text == "/privacy":
            return self.send(chat_id, say(self.flow.get("privacy", "We keep only what you type here."), lang))
        if text == "/forget":
            self.store.state["sessions"].pop(str(chat_id), None)
            self.store.forget(chat_id)
            return self.send(chat_id, say(self.flow.get("forgotten", "Done — your data is deleted."), lang))
        if str(chat_id) in self.managers and text == "/pulse":
            return self.send_pulse(force=True, only=chat_id)
        if str(chat_id) in self.managers and text == "/backup":
            return self.backup_now(chat_id)
        if str(chat_id) in self.managers and text.split("@")[0] == "/restart":
            return self.restart_cmd(chat_id)
        if str(chat_id) in self.managers and text.split("@")[0] in ("/desk", "/pult"):
            return self.desk_restart_cmd(chat_id)
        if str(chat_id) in self.managers and re.match(r"^/(debuggers?|journal)(@\w+)?(\s|$)", text):
            return self.dbg_cmd(chat_id, text)
        if str(chat_id) in self.managers and text == "/version":
            return self.version_info(chat_id)
        if str(chat_id) in self.managers and text.split("@")[0] == "/later":
            return self.update_later(chat_id)
        if str(chat_id) in self.managers and re.match(r"/(words|addword|delword)(@\w+)?(\s|$)", text):
            return self.keywords_cmd(chat_id, text)
        if str(chat_id) in self.managers and text in ("/leads", "/funnel", "/channels"):
            return self.manager(chat_id, text)
        if str(chat_id) in self.managers and self.cfg.get("channels_file"):
            origin = msg.get("forward_origin") or {}
            ch = origin.get("chat") if origin.get("type") == "channel" else msg.get("forward_from_chat")
            if ch:
                return self.add_channel(chat_id, ch)
        sess = self.store.state["sessions"].get(str(chat_id))
        if team and not (sess and not sess.get("done") and sess.get("source") == "team_test"):
            return self.on_team_text(chat_id, msg, text)      # the team is never a client
        if not sess or sess.get("done"):
            return self.start(chat_id, user)
        st = self.steps.get(sess["step"], {})
        if st.get("input"):
            value = text
            if st["input"] == "phone" and msg.get("contact"):
                value = msg["contact"].get("phone_number", "")
            self.on_input(chat_id, sess, st, value)
        else:
            self.send(chat_id, say(self.flow.get("use_buttons", "Please use the buttons ↑"), lang))
            self.show(chat_id, sess)

    # ---- the team's tasks: one message = one task, buttons ✅ / ⛔, reply with text = ✅ with a comment
    def actions_file(self):
        return os.path.join(os.path.dirname(self.store.state_path), self.cfg.get("actions_file") or "task_actions.jsonl")

    def restart_cmd(self, chat_id):
        """Manager only, and only with telegram.restart_ok: true (the bot runs as a background service that starts it again,
        e.g. launchd KeepAlive / systemd Restart=always). The bot leaves after this batch's offset is saved — /restart is not
        delivered twice."""
        if not self.cfg.get("restart_ok"):
            return self.send(chat_id, "ℹ️ /restart is off: the bot is not set up as a background service (telegram.restart_ok).")
        self._restart_req = True
        return self.send(chat_id, "🔄 Restarting — back in about 30 seconds. Settings (config.yaml) are read again.")

    RESTART_FILE = "bot_restart.request"

    def restart_from_desk(self):
        """0.68.3: the button «🔄 Restart the bot» on the desk (scripts/desk.py, this computer only) leaves
        data/bot_restart.request; the bot takes it here, between two batches — like /restart, and only with
        telegram.restart_ok: true. The file is removed either way, so one press is one restart."""
        dirs = {os.path.dirname(self.store.state_path), DATA}
        for d in dirs:
            p = os.path.join(d, self.RESTART_FILE)
            if not os.path.exists(p):
                continue
            try:
                os.remove(p)
            except OSError:
                continue
            if self.cfg.get("restart_ok"):
                self._restart_req = True
                print(f"{now_str()} restart asked on the desk")
            else:
                print(f"{now_str()} the desk asked for a restart, but telegram.restart_ok is off — the bot stays (docs/TELEGRAM.md)")

    # ---- /desk: restart the desk from the phone (telegram.desk_restart_ok) — the manager only, after «Yes»
    DESK_RESTART_FILE = "desk_restart.request"
    DESK_WAIT = 120          # seconds the desk has to take the request

    def desk_texts(self):
        return {**DESK_TEXT, **(self.cfg.get("desk_restart_texts") or {})}

    def desk_restart_cmd(self, chat_id):
        t = self.desk_texts()
        if not self.cfg.get("desk_restart_ok"):
            return self.send(chat_id, t["off"])
        return self.send(chat_id, t["ask"], keyboard=[[{"text": t["yes"], "callback_data": "dk:y"},
                                                       {"text": t["no"], "callback_data": "dk:n"}]])

    def on_desk_button(self, q):
        """0.82: one «Yes» = one request file next to the bot's data; the desk itself takes it and starts again. The bot runs
        nothing and opens nothing: no command, no port."""
        chat_id, t = q["message"]["chat"]["id"], self.desk_texts()
        self._answer(q)
        if str(chat_id) not in self.managers or not self.cfg.get("desk_restart_ok"):
            return
        mid = q["message"].get("message_id")
        if str(q.get("data")) != "dk:y":
            return self.later("editMessageText", chat_id=chat_id, message_id=mid, text=t["cancelled"])
        if getattr(self, "_desk_req", None):
            return self.later("editMessageText", chat_id=chat_id, message_id=mid, text=t["sent"])
        path = os.path.join(os.path.dirname(self.store.state_path), self.DESK_RESTART_FILE)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(now_str() + " bot\n")
        durable.replace(path + ".tmp", path)
        self._desk_req = (chat_id, time.time(), path)
        print(f"{now_str()} desk restart asked by the manager")
        return self.later("editMessageText", chat_id=chat_id, message_id=mid, text=t["sent"])

    # ---- 0.91: the guard of the rights files (scripts/rights_guard.py) — team.json, debuggers.json
    def rights_paths(self):
        import rights_guard
        d = os.path.dirname(os.path.abspath(self.store.state_path))
        extra = (self.cfg.get("rights_guard") or {}).get("extra") or []
        base = os.path.dirname(os.path.abspath(self.config_path)) if self.config_path else d     # relative = from the config file
        return [os.path.join(d, n) for n in rights_guard.FILES] + \
            [os.path.abspath(os.path.join(base, os.path.expanduser(str(x)))) for x in extra if x]

    def rights_lang(self):
        return str((self.cfg.get("_company") or {}).get("language") or "en")

    # ---- 0.99: the review queue (scripts/triage.py) — the bot can start the owner's own assistant for a new item
    def triage_cfg(self):
        c = self.cfg.get("triage") or {}
        return c if isinstance(c, dict) else {}

    def triage_run_cmd(self):
        """telegram.triage.run — the command the OWNER wrote in the settings (a list of words, or one line split like a
        shell would, never run through a shell). Nothing from a message ever gets into it."""
        run = self.triage_cfg().get("run")
        if isinstance(run, str):
            import shlex
            run = shlex.split(run)
        return [str(x) for x in run] if isinstance(run, list) and run else []

    def triage_reply_of(self, chat_id, msg):
        """reply-v1: the manager replied (Telegram «Reply») to the bot's own answer «🔎 №N …» → N, else 0. Only a manager,
        only with the journal on, only a message the bot itself sent: a reply to anything else stays what it was."""
        if str(chat_id) not in self.managers or not self.dbg_on():
            return 0
        rep = msg.get("reply_to_message") or {}
        if not isinstance(rep, dict) or not (rep.get("from") or {}).get("is_bot"):
            return 0
        m = TRIAGE_ANSWER.match(str(rep.get("text") or ""))
        return int(m.group(1)) if m else 0

    def triage_follow(self, chat_id, n, text, said=""):
        """reply-v1: the reply is a new item of the queue that goes on from №n — the assistant gets the earlier words with
        it (scripts/triage.py → «thread») and answers in the same conversation. Text and voice; a picture goes as a shot."""
        import debuggers
        row = debuggers.log(self.dbg_dir(), "manager", debuggers.MANAGER_LEVEL, "note", text, follow=n)
        self.triage_poke()
        return self.send(chat_id, said + self.dbg_text("follow").format(n=row["n"], re=n))

    def triage_poke(self):
        """A new item is in the queue: start the assistant a little later (an album arrives as several messages)."""
        if self.triage_run_cmd():
            self._tri_at = time.time() + float(self.triage_cfg().get("delay_s", 30))

    TRIAGE_POKE_FILE = "triage_poke.request"

    def triage_req(self):
        """otl-v1 (06.12.2026): the manager's desk added an item to the queue («🔎 is it fixed?») and left
        data/triage_poke.request — start the assistant as for a new item from Telegram (same delay, one run at a time,
        max_per_hour). The file carries nothing the run uses: the assistant reads the queue itself."""
        if not self.triage_run_cmd() or not self.dbg_on():
            return
        p = os.path.join(self.dbg_dir(), self.TRIAGE_POKE_FILE)
        if os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                return
            self.triage_poke()

    def triage_due(self, now=None):
        """Once per turn of the loop. One run at a time; a run longer than timeout_s (600) is stopped; at most max_per_hour
        (12) runs — more items simply wait for the next run. The command gets no text of the item: only where the data
        is (FLOKTRON_TRIAGE_DATA); it reads the queue itself with scripts/triage.py."""
        now = now or time.time()
        cmd = self.triage_run_cmd()
        proc = getattr(self, "_tri_proc", None)
        try:
            if proc is not None:
                if proc.poll() is None:
                    if now - self._tri_started > float(self.triage_cfg().get("timeout_s", 600)):
                        proc.kill()
                        print(f"{now_str()} review: the assistant's run took too long — stopped")
                    return
                print(f"{now_str()} review: the assistant's run ended (code {proc.returncode})")
                self._tri_proc = None
            at = getattr(self, "_tri_at", 0)
            if not cmd or not at or now < at:
                return
            runs = [x for x in getattr(self, "_tri_runs", []) if now - x < 3600]
            if len(runs) >= int(self.triage_cfg().get("max_per_hour", 12)):
                self._tri_runs = runs
                return                                   # the item stays in the queue; the next free hour slot takes it
            import triage
            d = self.dbg_dir()
            if not triage.items(d):
                self._tri_at = 0
                return
            log = open(os.path.join(d, "triage_run.log"), "ab")
            env = dict(os.environ, FLOKTRON_TRIAGE_DATA=d, FLOKTRON_PY=sys.executable)   # ask-v1: triage.py reads the settings with the bot's own Python
            self._tri_proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env,
                                              cwd=ROOT)
            log.close()
            self._tri_started, self._tri_at, self._tri_runs = now, 0, runs + [now]
            print(f"{now_str()} review: the assistant is started for the queue")
        except Exception as e:  # noqa: BLE001 — the review must never stop the bot
            self._tri_at = 0
            print(f"{now_str()} review: not started ({type(e).__name__}: {str(e)[:80]})")

    def rights_due(self):
        """Once per turn of the loop: are the rights files what FLOKTRON sealed last? A change made past FLOKTRON is not
        applied (the readers take the last sealed content); here the managers get one message with «Keep» / «Put back»."""
        if not self.managers or (self.cfg.get("rights_guard") or {}).get("tell") is False:
            return
        try:
            import rights_guard
            for path in self.rights_paths():
                d, name = os.path.dirname(path), os.path.basename(path)
                rights_guard.read(path)
                f = rights_guard.findings(d).get(name)
                if not f or f.get("told"):
                    continue
                text = rights_guard.message(d, name, self.rights_lang())
                kb = [[{"text": lab, "callback_data": data}] for lab, data in rights_guard.buttons(d, name, self.rights_lang())]
                import short_tg
                full = self.m_full()
                short_text = short_tg.names(full, text) if full else text      # 1.1.31: the buttons stay, names → initials
                for m in self.managers:
                    self.send(int(m), short_text, keyboard=kb or None, protect=True)
                rights_guard.told(d, name)
                print(f"{now_str()} rights guard: {name} — {f.get('state')}")
        except Exception as e:  # noqa: BLE001 — the guard must never stop the bot
            print(f"{now_str()} rights guard: {type(e).__name__}")

    def on_rights_button(self, q):
        """Only a manager, only in their own chat: «Keep the change» seals the file as it is, «Put back» returns the last
        sealed content. The button carries the fingerprint it was asked about — a file changed again asks again."""
        chat_id = q["message"]["chat"]["id"]
        self._answer(q)
        if str(chat_id) not in self.managers:
            return
        import rights_guard
        ans = rights_guard.press(self.rights_paths(), q.get("data"), self.rights_lang())
        if ans:
            print(f"{now_str()} rights guard: a manager answered — {ans[:60]}")
            self.later("editMessageText", chat_id=chat_id, message_id=q["message"].get("message_id"),
                       text=(str(q["message"].get("text") or "") + "\n\n" + ans)[:4000])

    def desk_restart_tick(self):
        """Between two batches: the desk took the file → «done»; it did not within DESK_WAIT → the request is withdrawn."""
        req = getattr(self, "_desk_req", None)
        if not req:
            return
        chat_id, at, path = req
        t = self.desk_texts()
        if not os.path.exists(path):
            self._desk_req = None
            return self.send(chat_id, t["done"])
        if time.time() - at > self.DESK_WAIT:
            self._desk_req = None
            try:
                os.remove(path)
            except OSError:
                pass
            return self.send(chat_id, t["no_answer"])

    def team_help(self, chat_id):
        self.store.state["sessions"].pop(str(chat_id), None)   # an unfinished client dialog of a team member — gone
        if self.wt_for(chat_id):
            import worktime
            lang = self.wt["company"].get("language", "en")
            st, _ = worktime.state_of(worktime.read(self.wt_path()), chat_id, datetime.datetime.now(), worktime.wcfg(self.wt_full()))
            tip = "\n\n" + worktime.texts(lang)["ask_geo"] if self.wt["worktime"].get("geo") else ""
            tip = "\n\n" + worktime.texts(lang)["how"] + tip
            return self.send(chat_id, self.ttext["help"] + tip,
                             markup=worktime.keyboard(lang, self.wt["worktime"].get("geo"), st))
        return self.send(chat_id, self.ttext["help"])

    # ---- work time: Start (one location point when worktime.geo) · Pause/Back · End — scripts/worktime.py
    def wt_for(self, chat_id):
        """Is work time kept for this person? «Work time: no» in «👥 Team» → no buttons, no marks, no reminder —
        the page and the bot say the same. Followed without a restart (looked up at most once in 3 seconds)."""
        if not self.wt_on:
            return False
        now = time.time()
        if now - getattr(self, "_wt_off_at", 0) > 3:
            import worktime
            try:
                full = worktime.load_cfg(self.config_path) if self.config_path else {}
                self._wt_off = worktime.untracked({**full, "worktime": self.wt["worktime"]}, self.wt_path())
            except Exception as e:  # noqa: BLE001 — never stop the bot; the last known list stays
                print(f"{now_str()} worktime off list: {e}")
            self._wt_off_at = now
        return str(chat_id) not in getattr(self, "_wt_off", ())

    def wt_path(self):
        import worktime
        f = self.wt["worktime"].get("file")
        return os.path.expanduser(f) if f else os.path.join(os.path.dirname(self.store.state_path), "worktime.jsonl")

    def wt_name(self, chat_id, frm):
        people = {str(k): str(v) for k, v in (self.wt["worktime"].get("people") or {}).items()}
        return people.get(str(chat_id)) or ("@" + frm["username"] if frm.get("username") else str(frm.get("first_name") or chat_id))

    def _answer(self, q, text=""):
        if q.get("id") is not None:
            self.later("answerCallbackQuery", callback_query_id=q["id"], text=text)

    def remove_cmd(self, chat_id, who):
        """/remove <chat id or name> (managers): out of the team and work time at once — e.g. a phone was lost."""
        import worktime
        lang = self.wt["company"].get("language", "en")
        L = worktime.texts(lang)
        name = worktime.remove(self.wt_path(), who) if self.wt_on else ""
        if not name:
            return self.send(chat_id, L["not_found"].format(c=who[:40]))
        self._people_mtime = None            # force: the team follows the file right now
        self.refresh_team()
        return self.send(chat_id, L["removed_mgr"].format(c=who[:40], n=name))

    def chat_taken(self, code, chat_id):
        """Who of the team list already has this chat (scripts/team.py chat_taken). The list does not open → '' and
        worktime.join_check still compares with those who joined by an invite."""
        if not self.config_path:
            return ""
        import team
        import worktime
        try:
            return team.chat_taken(worktime.load_cfg(self.config_path), code, chat_id)
        except Exception as e:  # noqa: BLE001 — never stop the bot
            print(f"{now_str()} team list for an invite: {e}")
            return ""

    def wt_join(self, chat_id, code):
        """Invite link: works once, for ONE person, for 24 hours; the managers are told (and of any misuse)."""
        import worktime
        lang = self.wt["company"].get("language", "en")
        taken = self.chat_taken(code, chat_id)
        name, status = worktime.join_check(self.wt_path(), self.wt["worktime"], code, chat_id, taken=taken)
        if status == "unknown":
            if self.strangers == "ignore" and self.stranger(chat_id):
                return self.ignore("an unknown invite code", chat_id)
            return self.start(chat_id, "", code) if self.stranger(chat_id) else self.team_help(chat_id)
        if status in ("used", "expired"):
            if status == "used":
                for m in self.managers:
                    try:
                        self.m_send(int(m), worktime.texts(lang)["invite_used_mgr"].format(n=name, c=chat_id))
                    except BotError as e:
                        print(f"{now_str()} worktime invite notice: {e}")
            print(f"{now_str()} invite refused ({status}) for chat {chat_id}")
            return self.send(chat_id, worktime.texts(lang)["invite_bad"])
        if status == "busy":                     # this Telegram is another person's: two people never share one sheet of hours
            other = taken or worktime.joined(self.wt_path()).get(str(chat_id)) or str(chat_id)
            for m in self.managers:
                try:
                    self.m_send(int(m), worktime.texts(lang)["invite_busy_mgr"].format(n=name, o=other))
                except BotError as e:
                    print(f"{now_str()} worktime invite notice: {e}")
            print(f"{now_str()} invite refused (busy) for chat {chat_id}")
            return self.send(chat_id, worktime.texts(lang)["invite_busy"])
        self._people_mtime = self._people_stamp()
        new = str(chat_id) not in (self.wt["worktime"].get("people") or {})
        self.wt["worktime"]["people"] = {**(self.wt["worktime"].get("people") or {}), str(chat_id): name}
        self.team.add(str(chat_id))
        if new:
            for m in self.managers:
                try:
                    self.m_send(int(m), worktime.texts(lang)["joined_mgr"].format(n=name, c=chat_id))
                except BotError as e:
                    print(f"{now_str()} worktime join notice: {e}")
        self.send(chat_id, worktime.texts(lang)["joined"].format(n=name))
        if new and self.cfg.get("phone_confirm"):
            return self.phone_ask(chat_id)       # «Confirm my number» / «Later» → then the usual help and buttons
        return self.team_help(chat_id)

    # ---- phone confirm (telegram.phone_confirm): the team list keeps a number; is it really this person's?
    def phones_path(self):
        return os.path.join(os.path.dirname(self.wt_path()), "worktime_phones.json")

    def phone_texts(self):
        return PHONE_TEXT.get(self.wt["company"].get("language", "en")) or PHONE_TEXT["en"]

    def phone_ask(self, chat_id):
        L = self.phone_texts()
        return self.send(chat_id, L["ask"], markup={"keyboard": [[{"text": L["btn"], "request_contact": True}], [{"text": L["later"]}]],
                                                    "resize_keyboard": True, "one_time_keyboard": True})

    def phone_confirm(self, chat_id, msg):
        """Only the person's own contact counts (contact.user_id == sender, not forwarded). Kept: a SHA-256 fingerprint of
        the digits and the time — not the number. The team list compares it with the number the manager typed."""
        L = self.phone_texts()
        ct, frm = msg.get("contact") or {}, msg.get("from") or {}
        if not ct.get("user_id") or str(ct.get("user_id")) != str(frm.get("id")) or msg.get("forward_origin") or msg.get("forward_date"):
            self.send(chat_id, L["other"])
            return self.phone_ask(chat_id)
        digits = re.sub(r"\D", "", str(ct.get("phone_number") or ""))
        if not 7 <= len(digits) <= 15:
            self.send(chat_id, L["other"])
            return self.phone_ask(chat_id)
        import worktime
        p = self.phones_path()
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            d = d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            d = {}
        d[str(chat_id)] = {"h": hashlib.sha256(digits.encode()).hexdigest(), "h8": hashlib.sha256(digits[-8:].encode()).hexdigest(),
                           "ts": datetime.datetime.now().isoformat(timespec="minutes")}
        worktime._write_json(p, d)
        print(f"{now_str()} phone confirmed for chat {chat_id}")
        self.send(chat_id, L["ok"])
        name = self.wt_name(chat_id, frm)
        for m in self.managers:
            if str(m) != str(chat_id):
                try:
                    self.m_send(int(m), L["mgr"].format(n=name))
                except BotError as e:
                    print(f"{now_str()} phone confirm notice: {e}")
        return self.team_help(chat_id)

    def wt_mark(self, chat_id, msg, act, location=None):
        import worktime
        lang = self.wt["company"].get("language", "en")
        if location is not None and (msg.get("forward_origin") or msg.get("forward_from") or msg.get("forward_date")):
            return self.send(chat_id, worktime.texts(lang)["forwarded"])
        at = None                    # 0.47: the day shows when the button was tapped, not when this computer woke up
        try:
            at = datetime.datetime.fromtimestamp(int(msg["date"]))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            pass
        reply, st = worktime.mark(self.wt_full(), self.wt_path(), chat_id, self.wt_name(chat_id, msg.get("from") or {}), act,
                                  location=location, lang=lang, at=at)
        return self.send(chat_id, reply, markup=worktime.keyboard(lang, self.wt["worktime"].get("geo"), st), later=True)

    def wt_ask(self, chat_id, msg, act):
        """0.64.2: «закончил» written in words → «End the day at 15:44? ✅ / ✖», sent as a reply to that message:
        the time recorded on ✅ is Telegram's date of the person's own message (it cannot be changed by the button)."""
        import worktime
        lang = self.wt["company"].get("language", "en")
        try:
            t = datetime.datetime.fromtimestamp(int(msg["date"])).strftime("%H:%M")
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            t = datetime.datetime.now().strftime("%H:%M")
        p = {"chat_id": chat_id, "text": worktime.texts(lang)["ask_" + act].format(t=t),
             "reply_markup": {"inline_keyboard": worktime.ask_buttons(lang, act)}}
        if msg.get("message_id"):
            p["reply_to_message_id"] = msg["message_id"]
        return self.api.call("sendMessage", **p)

    def wt_info(self, chat_id, cmd):
        import worktime
        lang = self.wt["company"].get("language", "en")
        L = worktime.texts(lang)
        now = datetime.datetime.now()
        if cmd == "/hours":
            t, w, m = worktime.person_totals(worktime.read(self.wt_path()), chat_id, now, worktime.wcfg(self.wt))
            text = L["mine"].format(h=worktime.hm(t, lang), w=worktime.hm(w, lang), m=worktime.hm(m, lang))
            try:                                 # «🗓 My week» (scripts/week.py): status, extra hours, pay + the page link
                import week
                full = worktime.load_cfg(self.config_path) if self.config_path else {}
                full = {**full, "worktime": self.wt["worktime"], "company": self.wt["company"]}
                if week.enabled(full):
                    import channels
                    pid = week.pid_of_chat(full, chat_id)
                    line = week.tg_line(full, pid, channels.ccfg(full)["web"].get("public_url") or "") if pid else ""
                    text += ("\n" + line) if line else ""
            except Exception as e:  # noqa: BLE001 — the hours still go out
                print(f"{now_str()} week: {e}")
            return self.send(chat_id, text)
        if str(chat_id) not in self.managers:
            return self.team_help(chat_id)
        D = worktime.collect(self.wt, os.path.dirname(self.wt_path()), now)
        lines = [f'{x["name"]} · {x["when"]}' + (f' · 📍 {x["site"]}' if x["site"] else "") for x in D["on"] if x["state"] in ("work", "pause")]
        return self.send(chat_id, L["who_head"] + "\n" + ("\n".join(lines) if lines else L["nobody"]))

    def wt_due(self):
        """At worktime.remind_at: «Still at work?» to whoever has not ended — once a day per person."""
        if not self.wt_on:
            return
        self.pc_due()
        import worktime
        lang = self.wt["company"].get("language", "en")
        full = None
        auto = worktime.auto_cfg(self.wt)["enabled"]
        both = self.wt
        if auto:                             # 0.99.55: «👥 Team» (contract end of each person) lives in the whole config
            try:
                full = worktime.load_cfg(self.config_path) if self.config_path else {}
                both = {**full, "worktime": self.wt["worktime"], "company": self.wt["company"]}
            except Exception as e:  # noqa: BLE001
                print(f"{now_str()} worktime config: {e}")
        try:
            for chat, text in worktime.due_reminders(both, self.wt_path()):
                if full is None:             # 0.47: who marks time on their own page gets the reminder there
                    full = worktime.load_cfg(self.config_path) if self.config_path else {}
                if not self.wt_for(chat):
                    continue
                if full and worktime.remind_page(full, chat, text):
                    continue
                try:
                    self.send(int(chat) if str(chat).lstrip("-").isdigit() else chat, text, keyboard=worktime.remind_buttons(lang))
                except BotError as e:
                    print(f"{now_str()} worktime reminder {chat}: {e}")
        except Exception as e:  # noqa: BLE001 — never stop the bot
            print(f"{now_str()} worktime: {e}")
        try:                                 # 0.99.55: the end of the working day by the contract (worktime.auto_end)
            for chat, text, kind in (worktime.auto_end_due(both, self.wt_path()) if auto else []):
                if full is None:
                    full = worktime.load_cfg(self.config_path) if self.config_path else {}
                if not self.wt_for(chat):
                    continue
                if full and worktime.remind_page(full, chat, text):
                    continue
                try:
                    self.send(int(chat) if str(chat).lstrip("-").isdigit() else chat, text, keyboard=worktime.auto_buttons(lang, kind))
                except BotError as e:
                    print(f"{now_str()} worktime auto end {chat}: {e}")
        except Exception as e:  # noqa: BLE001
            print(f"{now_str()} worktime auto end: {e}")

    # ---- «📍 Confirm place» (scripts/place_check.py): ONE point, only on the worker's tap, only on shift
    def pc_cfg(self):
        import place_check
        return place_check.cfg(self.wt["worktime"])

    def pc_requesters(self):
        try:
            c = (self.wt["worktime"].get("place_check") or {}) if getattr(self, "wt", None) else {}
        except Exception:  # noqa: BLE001
            return set()
        return {str(x) for x in (c.get("requesters") or [])} if c.get("enabled") else set()

    def pc_path(self):
        import place_check
        return place_check.path_for(self.wt_path())

    def pc_allowed(self, chat_id):
        return str(chat_id) in self.managers or str(chat_id) in self.pc_requesters()

    def pc_sees(self, chat_id, who):
        """The manager — everyone; a requester — only the people who report to them directly (place_page.may_see)."""
        if str(chat_id) in self.managers:
            return True
        try:
            import place_page
            full = self.wt_full()
            return place_page.may_see(full, place_page.viewer_of_chat(full, chat_id), who)
        except Exception as e:  # noqa: BLE001 — not known means not allowed
            print(f"{now_str()} place right: {type(e).__name__}")
            return False

    def pc_on_shift(self):
        import worktime
        now = datetime.datetime.now()
        evs = worktime.read(self.wt_path())
        people = {str(k): str(v) for k, v in (self.wt["worktime"].get("people") or {}).items()}
        wc = worktime.wcfg(self.wt_full())
        return {w: n for w, n in people.items() if worktime.state_of(evs, w, now, wc)[0] in ("work", "pause")}

    def pc_message(self, chat_id, msg, text):
        """A location or «Not now» answering an open request; /mesto. False = not ours, the normal flow goes on."""
        import place_check
        import worktime
        lang = self.wt["company"].get("language", "en")
        L = place_check.texts(lang)
        c = self.pc_cfg()
        cmd = text.split("@")[0].split(" ")[0]
        if cmd in ("/mesto", "/place"):
            arg = text.split(None, 1)[1].strip() if " " in text.strip() else ""
            if not self.pc_allowed(chat_id) or arg in ("moi", "me", "mans"):
                return self.send(chat_id, place_check.mine(self.pc_path(), chat_id, lang, c["keep_days"]) + "\n\n"
                                 + place_check.consent_line(self.pc_path(), chat_id, lang),
                                 markup=place_check.consent_keyboard(self.pc_path(), chat_id, lang))
            on = {w: n for w, n in self.pc_on_shift().items() if self.pc_sees(chat_id, w)}
            off = self.pc_off_ok(on) if str(chat_id) in self.managers else {}    # 0.99.39: outside the shift — only the manager
            if arg:
                both = {**off, **on}
                hit = [w for w, n in both.items() if w == arg or n.lower().startswith(arg.lower())]
                if len(hit) == 1:
                    return self.pc_ask(chat_id, msg.get("from") or {}, hit[0])
            if not on and not off:
                return self.send(chat_id, L["nobody"])
            kb = [[{"text": f"📍 {n}"[:60], "callback_data": f"pl:{w}"[:64]}] for w, n in sorted(on.items(), key=lambda x: x[1])]
            kb += [[{"text": f"🌙 {n}"[:60], "callback_data": f"pl:{w}"[:64]}] for w, n in sorted(off.items(), key=lambda x: x[1])]
            return self.send(chat_id, L["pick_off"] if off else L["pick"], markup={"inline_keyboard": kb})
        o = place_check.open_for(self.pc_path(), chat_id, None, c["answer_min"])
        if not o:
            return self.pc_after(chat_id, msg)                  # 0.99.57
        back = worktime.keyboard(lang, self.wt["worktime"].get("geo"),
                                 worktime.state_of(worktime.read(self.wt_path()), chat_id, datetime.datetime.now(), worktime.wcfg(self.wt_full()))[0]) if self.wt_for(chat_id) else None
        if msg.get("location"):
            if msg.get("forward_origin") or msg.get("forward_from") or msg.get("forward_date"):
                return self.send(chat_id, L["forwarded"])
            if msg["location"].get("live_period"):
                return self.send(chat_id, L["live"])
            rec = place_check.answer(self.pc_path(), o["id"], msg["location"], self.wt["worktime"])
            self.pc_tell(o["by"], place_check.result_text(rec, lang, c["answer_min"]))
            return self.send(chat_id, L["sent_me"].format(t=rec["answered"][11:16]), markup=back)
        if place_check.is_no(text):
            rec = place_check.decline(self.pc_path(), o["id"])
            self.pc_tell(o["by"], place_check.result_text(rec, lang, c["answer_min"]))
            return self.send(chat_id, L["declined_me"], markup=back)
        return False

    PC_AFTER_SEC = 120
    PC_AFTER_TEXT = {"ru": "📍 Место уже отправлено. Начать смену в {t} с этой точкой?",
                     "en": "📍 Your location is already sent. Start the shift at {t} with this point?",
                     "lv": "📍 Vieta jau nosūtīta. Sākt maiņu {t} ar šo punktu?"}

    def pc_after(self, chat_id, msg):
        """0.99.57: a second location right after answering a place request outside the shift
        (the «▶ Start» button takes the place of «📍 Send location») does not start the shift by itself — it asks.
        False = not this case, the normal flow goes on."""
        import place_check
        import worktime
        loc = msg.get("location")
        if not loc or loc.get("live_period") or not self.wt_for(chat_id):
            return False
        try:
            at = datetime.datetime.fromtimestamp(int(msg["date"]))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            at = datetime.datetime.now()
        if worktime.state_of(worktime.read(self.wt_path()), chat_id, at, worktime.wcfg(self.wt_full()))[0] in ("work", "pause"):
            return False
        hit = False
        for r in place_check.requests(self.pc_path()).values():
            if r.get("who") != str(chat_id) or r["status"] != "sent" or not r.get("off"):
                continue
            try:
                dt = (at - datetime.datetime.strptime(str(r.get("answered") or ""), place_check.FMT)).total_seconds()
            except ValueError:
                continue
            if -5 <= dt <= self.PC_AFTER_SEC:
                hit = True
        if not hit:
            return False
        if not hasattr(self, "_pc_pend"):
            self._pc_pend = {}
        self._pc_pend[str(chat_id)] = (loc, datetime.datetime.now())
        lang = self.wt["company"].get("language", "en")
        p = {"chat_id": chat_id, "text": self.PC_AFTER_TEXT.get(lang, self.PC_AFTER_TEXT["en"]).format(t=at.strftime("%H:%M")),
             "reply_markup": {"inline_keyboard": worktime.ask_buttons(lang, "start")}}
        if msg.get("message_id"):
            p["reply_to_message_id"] = msg["message_id"]
        return self.api.call("sendMessage", **p)

    def pc_pend_loc(self, chat_id):
        """0.99.57: the location kept for «✅ Yes» (at most 15 minutes), taken once."""
        x = getattr(self, "_pc_pend", {}).pop(str(chat_id), None)
        return x[0] if x and (datetime.datetime.now() - x[1]).total_seconds() <= 900 else None

    def pc_ask(self, chat_id, frm, who):
        import place_check
        lang = self.wt["company"].get("language", "en")
        L = place_check.texts(lang)
        c = self.pc_cfg()
        if not self.pc_allowed(chat_id) or not self.pc_sees(chat_id, who):      # before anything is said about the person's shift
            return self.send(chat_id, L["not_allowed"])
        on = self.pc_on_shift()
        name = on.get(str(who)) or self.wt_name(who, {})
        shift = str(who) in on
        ok, why, v = place_check.can_ask(c, self.pc_path(), who, shift, self.pc_allowed(chat_id), None,
                                         manager=str(chat_id) in self.managers, quiet=not shift and self.pc_quiet(who))
        if not ok:
            return self.send(chat_id, L[why].format(n=name, **v))
        by = self.wt_name(chat_id, frm or {})
        if not by or str(by).lstrip("-").isdigit():      # a manager who is not in the work-time list
            by = L["boss"]
        rec = place_check.ask(self.pc_path(), chat_id, by, who, name, off=not shift)
        try:
            self.send(int(who), place_check.ask_text(lang, rec, c["keep_days"]), markup=place_check.ask_keyboard(lang))
        except BotError as e:
            print(f"{now_str()} place request {who}: {e}")
        return self.send(chat_id, L["asked"].format(n=name, m=c["answer_min"]))

    def pc_off_ok(self, on=None):
        """0.99.39: people NOT on shift who allowed place requests outside the shift themselves → {id: name}."""
        import place_check
        on = self.pc_on_shift() if on is None else on
        people = {str(k): str(v) for k, v in (self.wt["worktime"].get("people") or {}).items()}
        ok = place_check.consented(self.pc_path())
        return {w: n for w, n in people.items() if w in ok and w not in on}

    def pc_quiet(self, who):
        """The person's own quiet time from their page settings (quiet hours / «quiet»); none known → not quiet."""
        try:
            import place_check
            cmd = place_check.quiet_cmd(self.pc_cfg(), who)      # the owner's own command, when quiet settings live elsewhere
            if cmd is not None:
                if not cmd:
                    return True
                if cmd[0] in ("python", "python3"):              # the same Python the bot runs on
                    cmd[0] = sys.executable
                try:                                             # a command that fails or takes over 10 s counts as quiet:
                    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
                    return r.returncode != 0 or r.stdout.strip().lower().startswith("quiet")
                except Exception as e:  # noqa: BLE001           # outside the shift a doubt means «do not send»
                    print(f"{now_str()} place quiet command: {type(e).__name__}")
                    return True
            import place_page
            return place_page.quiet_of(load_yaml(self.config_path) if self.config_path else {}, who)
        except Exception as e:  # noqa: BLE001
            print(f"{now_str()} place quiet {who}: {e}")
            return False

    def on_pc_consent(self, q):
        """«🌙 Allow / stop requests outside my shift» — only the person's own chat changes their own switch."""
        import place_check
        chat_id = q["message"]["chat"]["id"]
        self.later("answerCallbackQuery", callback_query_id=q["id"])
        if not self.wt_on or not self.pc_cfg().get("enabled") or str(chat_id) not in self.team or self.flood(chat_id):
            return
        lang = self.wt["company"].get("language", "en")
        L, c = place_check.texts(lang), self.pc_cfg()
        on = str(q.get("data") or "") == "po:1"
        place_check.set_consent(self.pc_path(), chat_id, on, "telegram")
        return self.send(chat_id, L["c_on_done"].format(d=c["off_shift_day"], k=c["keep_days"]) if on else L["c_off_done"],
                         markup=place_check.consent_keyboard(self.pc_path(), chat_id, lang))

    def pc_tell(self, chat, text):
        if not str(chat).lstrip("-").isdigit():      # 0.81: asked from the page by a person without Telegram — the page shows the answer
            return
        try:
            self.send(int(chat), text)
        except BotError as e:
            print(f"{now_str()} place result {chat}: {e}")

    def on_pc_button(self, q):
        chat_id = q["message"]["chat"]["id"]
        self.later("answerCallbackQuery", callback_query_id=q["id"])
        if not (self.wt_on and self.pc_allowed(chat_id)) or self.flood(chat_id):
            return
        who = str(q.get("data") or "")[3:]
        if who.lstrip("-").isdigit():
            return self.pc_ask(chat_id, q.get("from") or {}, who)

    def pc_due(self):
        """Open requests past answer_min → «not confirmed» to the requester; the log cleaned after keep_days (once a day)."""
        try:
            c = self.pc_cfg()
            if not c.get("enabled"):
                return
            import place_check
            lang = self.wt["company"].get("language", "en")
            for r in place_check.expire(self.pc_path(), None, c["answer_min"]):
                self.pc_tell(r["by"], place_check.result_text(r, lang, c["answer_min"]))
            day = datetime.date.today().isoformat()
            if getattr(self, "_pc_purged", "") != day:
                self._pc_purged = day
                place_check.purge(self.pc_path(), None, c["keep_days"])
        except Exception as e:  # noqa: BLE001 — never stop the bot
            print(f"{now_str()} place check: {e}")

    def on_wt_button(self, q):
        import worktime
        chat_id = q["message"]["chat"]["id"]
        lang = self.wt["company"].get("language", "en")
        toast = ""
        if self.wt_for(chat_id) and str(chat_id) in self.team and not self.flood(chat_id):
            data = str(q.get("data") or "")
            if data in ("wt:end", "wt:now") or data.startswith("wt:left:"):
                reply, _ = worktime.mark(self.wt_full(), self.wt_path(), chat_id, self.wt_name(chat_id, q.get("from") or {}), "end", lang=lang)
            elif data.startswith("wt:ok:") and data[6:] in ("start", "pause", "back", "end"):
                at = None            # 0.64.2: the time of the person's own words (the message this question answers)
                try:
                    at = datetime.datetime.fromtimestamp(int(q["message"]["reply_to_message"]["date"]))
                except (KeyError, TypeError, ValueError, OverflowError, OSError):
                    pass
                loc = self.pc_pend_loc(chat_id) if data == "wt:ok:start" else None      # 0.99.57
                reply, _ = worktime.mark(self.wt_full(), self.wt_path(), chat_id, self.wt_name(chat_id, q.get("from") or {}),
                                           data[6:], lang=lang, at=at, **({"location": loc} if loc else {}))
            elif data == "wt:no":
                self.pc_pend_loc(chat_id)                                                   # 0.99.57
                reply = worktime.texts(lang)["no_done"]
            elif data == "wt:auto:ok":      # 0.99.55: the person agrees with the automatic end of the day
                reply = worktime.texts(lang)["auto_ok"]
            else:
                if data == "wt:keep":         # 0.99.55: «▶ Still working» — no automatic end for this shift
                    worktime.auto_keep(self.wt_path(), chat_id, w=worktime.wcfg(self.wt_full()))
                reply = worktime.texts(lang)["keep"]
            if q["message"].get("message_id") is not None:   # the reminder turns into the answer, its buttons go away
                self.later("editMessageText", chat_id=chat_id, message_id=q["message"]["message_id"],
                           text=((q["message"].get("text") or "") + "\n\n" + reply)[:4000])
            toast = "✅"
        self.later("answerCallbackQuery", callback_query_id=q["id"], text=toast)

    def wt_full(self):
        """The whole config with the work time of the bot: the people of the page and the absences are read from it."""
        import worktime
        try:
            full = worktime.load_cfg(self.config_path) if self.config_path else {}
        except Exception as e:  # noqa: BLE001 — never stop the bot
            print(f"{now_str()} worktime config: {e}")
            full = {}
        return {**full, "worktime": self.wt["worktime"], "company": self.wt["company"]}

    @staticmethod
    def parse_task(data):
        parts = str(data).split(":")
        return parts if len(parts) == 4 and parts[0] == "fk" and parts[3] in ("y", "n") else None

    def task_closed(self, chat_id, msg):
        """'' = still open; 'y' / 'n' = this very message was already closed (remembered, or the label is in its text)."""
        done = self.store.state.get("closed_tasks") or {}
        mid = f"{chat_id}:{msg.get('message_id')}"
        if mid in done:
            return done[mid]
        text = msg.get("text") or ""
        for k, a in (("closed_y", "y"), ("closed_n", "n")):
            if f"\n\n{self.ttext[k]} · " in text:
                return a
        return ""

    def mark_closed(self, chat_id, msg, ans):
        done = self.store.state.setdefault("closed_tasks", {})
        done[f"{chat_id}:{msg.get('message_id')}"] = ans
        for k in list(done)[:-CLOSED_KEEP]:
            done.pop(k, None)

    def edit_quiet(self, method, **p):
        if getattr(self, "_pool", None) is not None:      # 0.69.2: in the background, like the other answers to presses
            self._pool.submit(self._edit_now, method, p)
            return
        self._edit_now(method, p)

    def _edit_now(self, method, p):
        try:
            self.api.call(method, **p)
        except (BotError, KeyError) as e:
            if "not modified" not in str(e):          # same text / buttons already gone — nothing to do
                print(f"{now_str()} task button: message not edited: {e}")

    def close_task(self, chat_id, msg, data, frm, comment=""):
        """One task = the message pressed (or replied to): write the press, edit THAT message, remember it closed."""
        parts = self.parse_task(data)
        if not parts:
            return False
        who = "@" + frm["username"] if frm.get("username") else str(frm.get("first_name") or chat_id)
        rec = {"ts": now_str(), "chat": str(chat_id), "by": who, "kind": parts[1], "key": parts[2], "ans": parts[3],
               "comment": re.sub(r"[\x00-\x1f]", " ", comment or "").strip()[:MAX_TEXT]}
        with open(self.actions_file(), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.mark_closed(chat_id, msg, parts[3])
        label = self.ttext["closed_y" if parts[3] == "y" else "closed_n"]
        text = (msg.get("text") or "").rstrip() + f"\n\n{label} · {datetime.datetime.now():%d.%m %H:%M}"
        if rec["comment"]:
            text += f"\n💬 {rec['comment'][:300]}"
        if msg.get("message_id"):   # no reply_markup → Telegram removes the buttons
            self.edit_quiet("editMessageText", chat_id=chat_id, message_id=msg["message_id"], text=text[:4000],
                            disable_web_page_preview=True)
        return True

    def offered(self, chat_id, msg, data):
        """Was this very button under this message? The message comes from Telegram's server, the pressed data — from the
        app of the person: a changed app may send any text. A manager's press is taken as it is (their own chat)."""
        if str(chat_id) in self.managers:
            return True
        rows = (msg.get("reply_markup") or {}).get("inline_keyboard") or []
        if rows:
            return any(str(b.get("callback_data", "")) == data for row in rows for b in row)
        return self.task_of(chat_id, msg).split(":")[:3] == data.split(":")[:3]

    def on_gate_button(self, q):
        """config.yaml took a manager off the list and the bot was started again: until the change comes into force their
        «Allow / No» to exactly that change still counts (scripts/action_gate.py). → True when it was such a press."""
        msg, data = q["message"], str(q.get("data", ""))
        chat_id, parts = msg["chat"]["id"], self.parse_task(data)
        if str(chat_id) in self.team or not parts or not self.config_path:
            return False
        try:
            import action_gate
            if not action_gate.asks_no(dict(load_yaml(self.config_path), _path=self.config_path), chat_id, parts[2]):
                return False
        except Exception as e:  # noqa: BLE001 — then as every stranger
            print(f"{now_str()} action gate: {type(e).__name__}")
            return False
        self.later("answerCallbackQuery", callback_query_id=q["id"], text=self.ttext["toast"] if parts[3] == "y" else self.ttext["toast_n"])
        return self.close_task(chat_id, msg, data, q.get("from", {}))

    def on_task_button(self, q):
        msg = q["message"]
        chat_id = msg["chat"]["id"]
        data = str(q.get("data", ""))
        parts = self.parse_task(data)
        ok = str(chat_id) in self.team and not self.flood(chat_id) and parts is not None \
            and (self.offered(chat_id, msg, data) or bool(self.task_closed(chat_id, msg)))
        done = self.task_closed(chat_id, msg) if ok else ""
        toast = "" if not ok else self.ttext["toast_already"] if done else \
            (self.ttext.get("toast_y") or self.ttext["toast"]) if parts[3] == "y" else self.ttext["toast_n"]
        # answer FIRST: Telegram waits only a few seconds, then the button just spins (0.69.2: from the background senders)
        self.later("answerCallbackQuery", callback_query_id=q["id"], text=toast)
        if ok and not done:
            self.close_task(chat_id, msg, data, q.get("from", {}))
        elif ok and msg.get("reply_markup") and msg.get("message_id"):   # closed, but buttons left (an edit failed)
            self.edit_quiet("editMessageReplyMarkup", chat_id=chat_id, message_id=msg["message_id"])
        state = "ignored (not in team / flood / bad data / no such button)" if not ok else "already closed" if done else "saved"
        print(f"{now_str()} task button {data} from {chat_id} msg {msg.get('message_id')}: {state}")

    def task_of(self, chat_id, rep):
        """callback_data of ✅ under the message the team member replied to ('' = not an open task)."""
        for row in (rep.get("reply_markup") or {}).get("inline_keyboard") or []:
            for b in row:
                d = str(b.get("callback_data", ""))
                if d.startswith("fk:") and d.endswith(":y"):
                    return d
        sent = os.path.join(os.path.dirname(self.actions_file()), "task_sent.jsonl")   # written by scripts/task_notice.py
        found = ""
        if rep.get("message_id") and os.path.exists(sent):
            with open(sent, encoding="utf-8") as f:
                for line in f:
                    try:
                        s = json.loads(line)
                    except ValueError:
                        continue
                    if str(s.get("chat")) == str(chat_id) and s.get("mid") == rep["message_id"]:
                        found = str(s.get("y", ""))
        if found and any(self.ttext[k] in (rep.get("text") or "") for k in ("closed_y", "closed_n")):
            return "closed"
        return found

    def on_team_text(self, chat_id, msg, text):
        rep = msg.get("reply_to_message") or {}
        data = self.task_of(chat_id, rep) if rep else ""
        if data and self.task_closed(chat_id, rep):
            data = "closed"
        if data == "closed":
            return self.send(chat_id, self.ttext["already"])
        if data and text:
            self.close_task(chat_id, rep, data, msg.get("from", {}), comment=text)
            return self.send(chat_id, self.ttext["reply_closed"])
        return self.team_help(chat_id)

    def on_button(self, chat_id, data, frm):
        sess = self.store.state["sessions"].get(str(chat_id))
        parts = data.split(":")
        if not sess or len(parts) != 3 or parts[0] != "s" or parts[1] != sess["step"] or sess.get("done"):
            return                                  # old button from an earlier message — ignore
        try:
            b = self.steps[parts[1]]["buttons"][int(parts[2])]
        except (KeyError, IndexError, ValueError):
            return
        for k, v in (b.get("set") or {}).items():
            if k == "lang" and v in self.langs:
                sess["lang"] = v
            else:
                sess["fields"][k] = v
        self.store.add_event(sess["id"], sess.get("source", ""), parts[1], say(b["label"], "en"))
        sess["step"] = b["next"]
        self.show(chat_id, sess)

    def on_input(self, chat_id, sess, st, value):
        lang = sess.get("lang") or self.langs[0]
        value = re.sub(r"[\x00-\x1f]", " ", value or "").strip()[:MAX_TEXT]
        kind = st["input"]
        ok = bool(value) and (
            kind == "text" or (kind == "email" and EMAIL_RE.match(value))
            or (kind == "phone" and PHONE_RE.match(value))
            or (kind == "number" and re.match(r"^\d{1,7}([.,]\d{1,2})?$", value)))
        skip = st.get("optional") and value.lower() in ("-", "—", "nav", "нет", "no", "skip")
        if not ok and not skip:
            self.send(chat_id, say(st.get("error") or self.flow.get("bad_input", "Please check and send again."), lang))
            return
        sess["fields"][st["save"]] = "" if skip else value
        self.store.add_event(sess["id"], sess.get("source", ""), sess["step"], "(skipped)" if skip else "(answer)")
        sess["step"] = st["next"]
        self.show(chat_id, sess)

    def add_channel(self, chat_id, ch):
        """A manager forwarded a post: put its public channel on the watch list (scripts/tg_watch.py reads it)."""
        name = ch.get("username") or ""
        if not re.match(r"^[A-Za-z0-9_]{4,64}$", name):
            return self.send(chat_id, f"⚠️ «{ch.get('title', '')}» — private channel, it cannot be watched (no public page).")
        path = self.cfg["channels_file"]
        have = set()
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                have = {l.split("#")[0].strip().lower() for l in f}
        if name.lower() in have:
            return self.send(chat_id, f"ℹ️ @{name} is already watched.")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{name}  # {str(ch.get('title', ''))[:60]} · added {now_str()}\n")
        return self.send(chat_id, f"✅ @{name} added to channel monitoring ({str(ch.get('title', ''))[:60]}).")

    def keywords_cmd(self, chat_id, text):
        """/words · /addword <words> · /delword <words> — the radar keywords, edited from the phone (docs/INDUSTRY_PACKS.md)."""
        import industry_pack as ip
        cmd, _, arg = text.partition(" ")
        cmd, arg = cmd.split("@")[0], re.sub(r"[\x00-\x1f]", " ", arg).strip()[:80]
        path = self.cfg.get("radar_file") or os.path.join(DATA, "floktron_radar.xlsx")
        if not os.path.exists(path):
            return self.send(chat_id, "ℹ️ No radar yet — ask your AI assistant to set up the radar (step 7 of the wizard).")
        import openpyxl
        wb = openpyxl.load_workbook(path)
        if cmd == "/words":
            rows = ip.words(wb)
            lines = [f"{t}" for _, _, t in rows[:60]]
            more = f"\n… and {len(rows) - 60} more" if len(rows) > 60 else ""
            return self.send(chat_id, f"🔎 Searched every run ({len(rows)}):\n" + ("\n".join(lines) or "— none") + more +
                             "\n\n/addword <words> — add · /delword <words> — pause")
        if not arg:
            return self.send(chat_id, f"Write the words after the command, e.g. {cmd} facade insulation")
        kid = ip.add_word(wb, arg) if cmd == "/addword" else ip.switch_off(wb, arg)
        if not kid:
            return self.send(chat_id, "ℹ️ Already in the radar." if cmd == "/addword" else f"ℹ️ Not found: {arg} — see /words")
        try:
            wb.save(path)
        except PermissionError:
            return self.send(chat_id, "❌ The radar file is open on the computer (Excel?) — close it and try again.")
        return self.send(chat_id, (f"✅ Added: {arg}" if cmd == "/addword" else f"⏸ Paused: {arg}") +
                         " — from the next news run.")

    def backup_now(self, chat_id):
        """/backup: the password-protected archive of the whole setup, made on this computer (docs/MOVE.md).
        The archive is NOT sent to Telegram — it stays on the computer / in the company cloud."""
        self.send(chat_id, "⏳ Backup is being made on the computer…")
        try:
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "move.py"), "backup"], cwd=ROOT,
                               capture_output=True, text=True, timeout=1800)
            line = (r.stdout.strip().splitlines() or ["❌ no answer"])[-1]
        except subprocess.TimeoutExpired:
            line = "❌ backup took longer than 30 minutes — see data/run.log"
        return self.send(chat_id, line.replace(ROOT, "FLOKTRON") + "\nThe archive stays on the computer; it is not sent here.")

    # ---- new FLOKTRON versions (scripts/update_check.py writes the notice; the bot only passes it on)
    def update_paths(self):
        dirs = [os.path.dirname(self.store.state_path), DATA]
        return [os.path.join(d, n) for d in dict.fromkeys(dirs) for n in ("update_notice.json", "update_state.json")]

    def _read_json(self, p):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def version_info(self, chat_id):
        from update_check import local_version
        st = next((x for x in map(self._read_json, self.update_paths()[1::2]) if x), {}) or {}
        cur = local_version() or "?"
        latest, checked = st.get("latest") or "—", st.get("checked") or "—"
        tail = ("\nNewer version available — tell your AI assistant: \"update FLOKTRON\"."
                if latest not in ("—", cur) else "")
        sec = st.get("security") or {}
        if sec and update_check_affected(sec, cur):
            tail = (f"\n🔐 Security update ({sec.get('level')}) in {sec.get('version')}: your {cur} is affected — "
                    f"{sec.get('text', '')}" + tail)
        return self.send(chat_id, f"FLOKTRON {cur}\nNewest on GitHub: {latest} (checked {checked}){tail}")

    def update_later(self, chat_id):
        """/later (managers): the security reminders for the current fix pause for 7 days; the dashboard banner stays."""
        import update_check
        data = os.path.dirname(self.store.state_path)
        r = update_check.snooze(data if os.path.exists(os.path.join(data, "update_state.json")) else DATA)
        if not r:
            return self.send(chat_id, "No security update is waiting — nothing to pause.")
        return self.send(chat_id, f"⏸ Reminders about the security update {r[0]} pause until {r[1]}. "
                                  "The dashboard still shows it. To update, tell your AI assistant: \"update FLOKTRON\".")

    def update_due(self):
        """Pass a new-version notice to the managers once (only release news; no links besides the releases page)."""
        for p in self.update_paths()[0::2]:
            n = self._read_json(p)
            if not n or n.get("sent") or not self.managers:
                continue
            for m in self.managers:
                try:
                    self.send(m, str(n.get("text") or "")[:3500])
                except Exception as e:  # noqa: BLE001 — never stop the bot
                    print(f"{now_str()} update notice: {e}")
            n["sent"] = True
            with open(p, "w", encoding="utf-8") as f:
                json.dump(n, f, ensure_ascii=False)

    def manager(self, chat_id, cmd):
        if cmd == "/channels":
            path = self.cfg.get("channels_file") or ""
            lines = [l.strip() for l in open(path, encoding="utf-8")] if path and os.path.exists(path) else []
            lines = [l for l in lines if l and not l.startswith("#")]
            return self.send(chat_id, "Watched channels:\n" + ("\n".join(lines) or "— none yet. Forward any post from a public channel to add it."))
        if cmd == "/leads":
            rows = self.store.last_leads()
            lines = [f"{r[1]} · {r[6]} · {r[7] or '—'} · {r[8] or ''} · {r[9] or r[10] or ''}" for r in rows]
            return self.send(chat_id, "\n".join(lines) or "No leads yet.")
        f = self.store.funnel()
        order = list(self.steps)
        lines = [f"{s}: {f[s]}" for s in order if s in f]
        return self.send(chat_id, "Reached each step (sessions):\n" + ("\n".join(lines) or "—"))

    # ---- screenshots for troubleshooting (telegram.debug_shots) — the manager's own pictures, kept on this computer
    def shots_cfg(self):
        c = self.cfg.get("debug_shots") or {}
        return c if isinstance(c, dict) else {}

    @staticmethod
    def shot_media(msg):
        """file_id, extension, size of a picture in the message (a photo, or an image sent as a file); None = no picture."""
        if msg.get("photo"):
            ph = max(msg["photo"], key=lambda x: int(x.get("file_size") or x.get("width") or 0))
            return ph.get("file_id"), ".jpg", int(ph.get("file_size") or 0)
        doc = msg.get("document") or {}
        if str(doc.get("mime_type") or "").startswith("image/"):
            ext = os.path.splitext(str(doc.get("file_name") or ""))[1].lower()
            return doc.get("file_id"), ext if ext in SHOT_EXT else ".img", int(doc.get("file_size") or 0)
        return None

    @staticmethod
    def video_media(msg):
        """0.99.81: file_id, extension, size of a video in the message — a «video» or a GIF-like «animation». A video sent
        «as a file» is the phone's original (it may carry the place it was taken): extension «.vid» = ask to send it as a video."""
        vid = msg.get("video") or msg.get("animation")
        if vid:
            mime = str(vid.get("mime_type") or "")
            ext = ".mov" if mime == "video/quicktime" else ".webm" if mime == "video/webm" else ".mp4"
            return vid.get("file_id"), ext, int(vid.get("file_size") or 0)
        doc = msg.get("document") or {}
        if str(doc.get("mime_type") or "").startswith("video/"):
            return doc.get("file_id"), ".vid", int(doc.get("file_size") or 0)
        return None

    def shot_any(self, msg):
        """A picture, or — with telegram.debug_shots.video: true — a video."""
        return self.shot_media(msg) or (self.video_media(msg) if self.shots_cfg().get("video") else None)

    @staticmethod
    def video_clean(data):
        """0.99.81: is it a video by its first bytes, and the same bytes without the notes a phone writes into an MP4 / MOV
        (the place, the device, the date): the «udta» and «meta» boxes inside «moov» and its tracks become empty «free»
        boxes in place — sizes and offsets stay, the picture and the sound are untouched. None = not a video."""
        if data[:4] == b"\x1a\x45\xdf\xa3":             # WebM / Matroska
            return data
        if data[4:8] != b"ftyp":
            return None
        buf = bytearray(data)

        def walk(start, end, depth):
            pos = start
            while pos + 8 <= end:
                size, kind, head = int.from_bytes(buf[pos:pos + 4], "big"), bytes(buf[pos + 4:pos + 8]), 8
                if size == 1 and pos + 16 <= end:
                    size, head = int.from_bytes(buf[pos + 8:pos + 16], "big"), 16
                elif size == 0:
                    size = end - pos
                if size < head or pos + size > end:
                    return
                if depth and kind in (b"udta", b"meta"):
                    buf[pos + 4:pos + 8] = b"free"
                    buf[pos + head:pos + size] = bytes(size - head)      # the notes themselves are wiped, not only hidden
                elif kind in (b"moov", b"trak") and depth < 2:
                    walk(pos + head, pos + size, depth + 1)
                pos += size
        walk(0, len(buf), 0)
        return bytes(buf)

    def shots_dir(self):
        d = self.shots_cfg().get("dir") or "debug_shots"
        d = os.path.expanduser(str(d))
        return d if os.path.isabs(d) else os.path.join(os.path.dirname(self.store.state_path), d)

    def on_shot(self, chat_id, msg, dbg=None):
        """0.82: save the picture next to the bot's data: <day>_<time>_<n><ext> + one line in shots.jsonl (time, file, caption).
        Nothing is sent anywhere; files older than keep_days (30) are removed on the next picture.
        0.89.1 — keep the least: no EXIF / location / XMP in any picture, a picture sent «as a file» becomes a JPEG of at most
        max_px (1600) on the long side, and the folder stays under max_mb (300) — the oldest pictures go first."""
        c, t = self.shots_cfg(), {**SHOT_TEXT, **(self.shots_cfg().get("texts") or {})}
        file_id, ext, size = self.shot_any(msg)
        if ext == ".vid":                                # 0.99.81: a video «as a file» is not fetched at all
            return self.send(chat_id, t["as_video"])
        if not file_id or size > 20_000_000:             # Telegram gives bots files up to 20 MB
            return self.send(chat_id, t["too_big"])
        if getattr(self, "shot_async", False):           # 0.92: --loop — pictures are fetched in the background, the bot keeps answering
            import queue
            try:
                return self._shot_queue().put_nowait((chat_id, msg, dbg))
            except queue.Full:
                return self.send(chat_id, t["busy"])
        return self._shot_job(chat_id, msg, dbg)

    def _shot_queue(self):
        """0.92: a few background workers fetch the pictures. Before, ten people sending a picture each kept everyone waiting
        for the downloads one after another — «Start» / «End», notes and buttons stood behind them."""
        if getattr(self, "_sq", None) is None:
            import queue
            import threading
            self._sq = queue.Queue(maxsize=300)

            def work():
                while True:
                    job = self._sq.get()
                    try:
                        self._shot_job(*job)
                    except Exception as e:  # noqa: BLE001 — one bad picture must not stop the queue
                        print(f"{now_str()} shot: {type(e).__name__} {str(e)[:120]}")
                    finally:
                        self._sq.task_done()
            for _ in range(SHOT_WORKERS):
                threading.Thread(target=work, daemon=True).start()
        return self._sq

    def _shot_lock(self):
        if getattr(self, "_sl", None) is None:
            import threading
            self._sl = threading.Lock()
        return self._sl

    def _shot_job(self, chat_id, msg, dbg=None):
        c, t = self.shots_cfg(), {**SHOT_TEXT, **(self.shots_cfg().get("texts") or {})}
        file_id, ext, size = self.shot_any(msg)
        video = ext in VIDEO_EXT
        d = self.shots_dir()
        os.makedirs(d, mode=0o700, exist_ok=True)
        now = datetime.datetime.now()
        with self._shot_lock():                          # one at a time: the name is taken before the download starts
            self.shots_prune(d, int(c.get("keep_days") or 30), now)
            base, n = now.strftime("%Y-%m-%d_%H%M%S"), 1
            while any(os.path.exists(os.path.join(d, f"{base}_{n}{e}")) for e in SHOT_EXT + VIDEO_EXT + (".img",)):
                n += 1                                   # the same number is not given twice, whatever the picture's kind
            name = f"{base}_{n}{ext}"
            os.close(os.open(os.path.join(d, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        try:
            self.api.download(file_id, os.path.join(d, name))
            os.chmod(os.path.join(d, name), 0o600)
        except (BotError, OSError, KeyError) as e:
            print(f"{now_str()} shot: not saved ({type(e).__name__})")
            self._shot_drop(os.path.join(d, name))
            return self.send(chat_id, t["failed"])
        if not video:                                    # 1.1.8: by the first bytes, before any converter opens the file
            try:
                with open(os.path.join(d, name), "rb") as f:
                    head = f.read(16)
            except OSError:
                head = b""
            if not looks_like("picture", head):
                self._shot_drop(os.path.join(d, name))
                print(f"{now_str()} shot: a file that is not a picture — not kept")
                return self.send(chat_id, t["not_picture"])
        try:
            name, why = self.video_tidy(d, name) if video else self.shot_tidy(d, name, bool(msg.get("document")), c)
        except OSError as e:
            print(f"{now_str()} shot: not tidied ({type(e).__name__})")
            self._shot_drop(os.path.join(d, name))
            return self.send(chat_id, t["failed"])
        if why:
            return self.send(chat_id, t[why])
        row = {"at": now.strftime("%Y-%m-%d %H:%M:%S"), "file": name, "caption": str(msg.get("caption") or "")[:1000]}
        if dbg:
            row["from"], row["level"] = dbg["name"], dbg["level"]
        if msg.get("media_group_id"):                    # 0.92: several pictures sent as one album — Telegram puts the note on the
            row["group"] = str(msg["media_group_id"])[:40]   # first one only; the same «group» says they belong together
        with self._shot_lock():
            self.shots_cap(d, c.get("max_mb", 300), name)
            with open(os.path.join(d, "shots.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{now_str()} shot saved: {name}" + (" (a debugger)" if dbg else ""))
        queued = ""
        if self.dbg_on():                                # the shared journal: who, what file, its fingerprint
            import debuggers
            jr = debuggers.log(self.dbg_dir(), dbg["name"] if dbg else "manager", dbg["level"] if dbg else debuggers.MANAGER_LEVEL,
                               "shot", row["caption"], file=name, file_sha=debuggers.file_sha(os.path.join(d, name)),
                               group=row.get("group"), follow=0 if dbg else self.triage_reply_of(chat_id, msg))
            queued = t["queued"].format(n=jr["n"])       # 0.99: the line waits for the review (scripts/triage.py)
            self.triage_poke()
        if dbg:
            for m in self.managers:
                self.m_send(int(m), self.dbg_text("to_manager").format(name=dbg["name"], level=dbg["level"], file=name,
                                                                     caption=row["caption"]), protect=True, later=True)
        return self.send(chat_id, t["saved_video" if video else "saved"].format(file=name) + queued)

    # ---- 0.99.60: departments (telegram.departments) — scripts/departments.py. The bot takes and files; it never opens,
    # reads or runs what was sent. A note and the text on a picture are data, not instructions.
    def dept_cfg(self):
        c = self.cfg.get("departments") or {}
        return c if isinstance(c, dict) else {}

    def dept_on(self):
        return bool(self.dept_cfg().get("enabled"))

    def dept_data(self):
        return os.path.dirname(self.store.state_path)

    def dept_text(self, key):
        return (self.dept_cfg().get("texts") or {}).get(key) or DEPT_TEXT[key]

    def dept_digest_due(self):
        """0.99.61: «how much came into each department» to the managers at telegram.departments.digest.at (off by
        default). Counts and names only — what was sent is never opened, quoted or attached."""
        if not self.dept_on() or not self.managers:
            return
        import departments as DP
        dc = DP.digest_cfg(self.dept_cfg())
        if not dc["enabled"]:
            return
        try:
            due = DP.digest_due(self.dept_data(), dc["at"])
            if not due:
                return
            now = datetime.datetime.now()
            text = DP.digest_text(self.dept_data(), self.dept_all(), due[0], now, self.dept_cfg().get("digest_texts"))
            DP.digest_mark(self.dept_data(), now)        # marked first: a failed send is not repeated every second
            for m in sorted(self.managers) if text else []:
                try:
                    self.m_send(int(m) if str(m).lstrip("-").isdigit() else m, text)
                except BotError as e:
                    print(f"{now_str()} departments digest {m}: {e}")
        except Exception as e:  # noqa: BLE001 — never stop the bot
            print(f"{now_str()} departments digest: {e}")

    def dept_relay_due(self):
        """0.99.65: telegram.departments.to_chat: true → every 20 s what came into a department goes to the crew's
        conversation of the team chat (scripts/dept_desk.py relay). Off by default."""
        if not self.dept_on() or self.dept_cfg().get("to_chat") is not True or not self.config_path:
            return
        now = time.time()
        if now - getattr(self, "_dept_relay_at", 0) < 20:
            return
        self._dept_relay_at = now
        try:
            import dept_desk
            import worktime
            n = dept_desk.relay(worktime.load_cfg(self.config_path), self.dept_data(),
                                log=lambda s: print(f"{now_str()} {s}"))
            if n:
                print(f"{now_str()} departments → team chat: {n}")
        except Exception as e:  # noqa: BLE001 — never stop the bot
            print(f"{now_str()} departments → team chat: {e}")

    def dept_all(self):
        import departments as DP
        return DP.items(self.cfg, self.dept_data())

    def dept_mine(self, chat_id):
        import departments as DP
        return DP.of(chat_id, self.dept_all())

    def dept_take(self, chat_id, mine, msg, text):
        """True = the message was a department's material and is dealt with. A team member's plain words stay the work
        chat unless they name a department («#marketing …»); a command is never material; a debugger's picture without
        a department's mark stays troubleshooting."""
        import departments as DP
        media = bool(msg.get("document") or msg.get("photo"))
        note = str(msg.get("caption") or text or "")
        dbg_ask = False                                  # 0.99.60: a department's person who is also a debugger
        if not media:
            if not text or text.startswith("/"):
                return False
            if str(chat_id) in self.team and not DP.marked(text, mine):
                return False
        elif self.dbg_on() and self.shot_media(msg) and not DP.marked(note, mine) and self.dbg_who(chat_id):
            if DBG_MARK.search(note) or getattr(self, "_dp_group", {}).get(str(msg.get("media_group_id") or "")) == "_dbg":
                return False                             # «#debug» / the rest of an album sent to troubleshooting
            dbg_ask = True                               # no mark — ask: the department(s) or troubleshooting
        wait = getattr(self, "_dp_wait", None)
        if wait is None:
            wait = self._dp_wait = {}
        grp = str(msg.get("media_group_id") or "")
        w = wait.get(str(chat_id))
        if grp and w and w.get("group") == grp and time.time() - w["at"] < 600:
            w["msgs"].append(msg)                        # the next picture of the album the bot already asked about
            return True
        known = getattr(self, "_dp_group", {})
        dept, rest = (None, note) if dbg_ask else DP.pick(note, mine)
        if not dept and grp and known.get(grp):
            dept = next((d for d in mine if d["id"] == known[grp]), None)
        if not dept:
            wait[str(chat_id)] = {"msgs": [msg], "at": time.time(), "group": grp}
            self.send(chat_id, self.dept_text("where"),
                      keyboard=[[{"text": d["name"], "callback_data": "dp:" + d["id"]}] for d in mine]
                      + ([[{"text": self.dept_text("to_debug"), "callback_data": "dp:_dbg"}]] if dbg_ask else []))
            return True
        if grp:
            if not hasattr(self, "_dp_group"):
                self._dp_group = {}
            self._dp_group[grp] = dept["id"]
            for k in list(self._dp_group)[:-50]:
                self._dp_group.pop(k, None)
        self.dept_put(chat_id, dept, msg, rest)
        return True

    def on_dept_button(self, q):
        chat_id = (q.get("message") or {}).get("chat", {}).get("id")
        mine = self.dept_mine(chat_id) if chat_id is not None and self.dept_on() else []
        if not mine:                                     # not a department's person — not a word back
            return self.ignore("a button", chat_id)
        self._answer(q)
        w = (getattr(self, "_dp_wait", None) or {}).pop(str(chat_id), None)
        if str(q.get("data", ""))[3:] == "_dbg":         # 0.99.60: «🛠 Troubleshooting» pressed
            dbg = self.dbg_who(chat_id) if self.dbg_on() else None
            if not w or not dbg or time.time() - w["at"] > 3600:
                return self.send(chat_id, self.dept_text("gone"))
            if w.get("group"):
                if not hasattr(self, "_dp_group"):
                    self._dp_group = {}
                self._dp_group[w["group"]] = "_dbg"
            for m in w["msgs"]:
                self.dbg_message(chat_id, dbg, m, str(m.get("caption") or ""))
            return
        dept = next((d for d in mine if d["id"] == str(q.get("data", ""))[3:]), None)
        if not w or not dept or time.time() - w["at"] > 3600:
            return self.send(chat_id, self.dept_text("gone"))
        import departments as DP
        for m in w["msgs"]:
            self.dept_put(chat_id, dept, m, DP.pick(str(m.get("caption") or m.get("text") or ""), [dept])[1])

    def dept_put(self, chat_id, dept, msg, note):
        if getattr(self, "shot_async", False) and (msg.get("document") or msg.get("photo")):
            import threading                             # a file is a download — the bot keeps answering meanwhile
            return threading.Thread(target=self._dept_job, args=(chat_id, dept, msg, note), daemon=True).start()
        return self._dept_job(chat_id, dept, msg, note)

    def _dept_job(self, chat_id, dept, msg, note):
        import departments as DP
        import team_chat as TC
        data_dir, c = self.dept_data(), self.dept_cfg()
        cap = int(c.get("per_day") or 50)
        if DP.today_count(data_dir, self.dept_all(), chat_id) >= cap:
            return self.send(chat_id, self.dept_text("limit").format(n=cap))
        who = self.wt_name(chat_id, msg.get("from") or {})
        grp = msg.get("media_group_id") or ""
        doc, photo = msg.get("document") or {}, msg.get("photo")
        if not (doc or photo):
            row = DP.store(data_dir, dept, chat_id, who, "note", note)
            return self.send(chat_id, self.dept_text("taken").format(dept=dept["name"], n=row["n"]))
        if photo:
            ph = max(photo, key=lambda x: int(x.get("file_size") or x.get("width") or 0))
            file_id, size = ph.get("file_id"), int(ph.get("file_size") or 0)
        else:
            file_id, size = doc.get("file_id"), int(doc.get("file_size") or 0)
        if not file_id or size > 20_000_000:             # Telegram gives bots files up to 20 MB
            return self.send(chat_id, self.dept_text("too_big"))
        tmp_dir = os.path.join(data_dir, DP.DIR, "_in")
        os.makedirs(tmp_dir, mode=0o700, exist_ok=True)
        tmp = os.path.join(tmp_dir, f"{os.getpid()}_{time.time_ns()}.part")
        try:
            os.close(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            self.api.download(file_id, tmp)
            with open(tmp, "rb") as f:
                data = f.read()
        except (BotError, OSError, KeyError) as e:
            print(f"{now_str()} department: not saved ({type(e).__name__})")
            return self.send(chat_id, self.dept_text("failed"))
        finally:
            self._shot_drop(tmp)
        mime = DP.sniff(data)                            # by the first bytes, never by the name
        if not mime:
            print(f"{now_str()} department: a file of a kind that is not taken — not kept")
            return self.send(chat_id, self.dept_text("kind"))
        if mime == "image/jpeg":
            data = TC.strip_jpeg(data)                   # no EXIF / location in what is kept
        elif mime == "image/png":
            data = TC.strip_png(data)
        row = DP.store(data_dir, dept, chat_id, who, "photo" if photo else "file", note, data=data, mime=mime, group=grp)
        print(f"{now_str()} department {dept['id']}: №{row['n']} kept ({mime})")
        return self.send(chat_id, self.dept_text("taken").format(dept=dept["name"], n=row["n"]))

    # ---- 0.83: the white list of trusted debuggers (telegram.debuggers) — scripts/debuggers.py
    def dbg_cfg(self):
        c = self.cfg.get("debuggers") or {}
        return c if isinstance(c, dict) else {}

    def dbg_on(self):
        return bool(self.dbg_cfg().get("enabled"))

    def dbg_dir(self):
        return os.path.dirname(self.store.state_path)

    def dbg_text(self, key):
        return (self.dbg_cfg().get("texts") or {}).get(key) or DBG_TEXT[key]

    def dbg_who(self, chat_id):
        import debuggers
        return debuggers.who(self.dbg_dir(), chat_id)

    def dbg_join(self, chat_id, code):
        """A one-time link. A wrong, used or expired code gets what a stranger gets: nothing."""
        import debuggers
        ok = re.match(r"^[A-Za-z0-9_-]{8,60}$", code)
        st, p = debuggers.join(self.dbg_dir(), code, chat_id) if ok else ("unknown", None)
        if st != "ok":
            return self.ignore("a message", chat_id)
        print(f"{now_str()} debugger joined: line {p['n']}")
        for m in self.managers:
            self.m_send(int(m), "🛠 " + self.dbg_text("row").format(n=p["n"], name=p["name"], level=p["level"], until=p["until"],
                                                                   state=self.dbg_text("joined")), protect=True, later=True)
        return self.send(chat_id, self.dbg_text("welcome").format(name=p["name"], until=p["until"], level=p["level"]))

    def dbg_message(self, chat_id, dbg, msg, text):
        """All a debugger can do: a picture with a note, a note, /journal. Every other word gets one hint — no commands,
        no tasks, no company data."""
        import debuggers
        if self.shot_any(msg) and self.shots_cfg().get("enabled"):
            return self.on_shot(chat_id, msg, dbg=dbg)
        if text.split("@")[0] == "/journal":
            return self.dbg_journal(chat_id, dbg["name"], dbg["level"])
        if text and not text.startswith("/"):
            row = debuggers.log(self.dbg_dir(), dbg["name"], dbg["level"], "note", text)
            self.triage_poke()
            for m in self.managers:
                self.m_send(int(m), self.dbg_text("note_to_manager").format(name=dbg["name"], level=dbg["level"], n=row["n"],
                                                                          text=row["text"]), protect=True, later=True)
            return self.send(chat_id, self.dbg_text("note").format(n=row["n"]))
        return self.send(chat_id, self.dbg_text("hint"))

    def dbg_journal(self, chat_id, name, level):
        import debuggers
        rows = debuggers.visible(self.dbg_dir(), name, level)
        if not rows:
            return self.send(chat_id, self.dbg_text("journal_empty"))
        lines = [f"{r['n']}. {r['at'][5:16]} · {r['who']} · {r['kind']}" + (f" · {r['file']}" if r.get("file") else "")
                 + (f"\n   {r['text'][:200]}" if r.get("text") else "") for r in rows]
        return self.send(chat_id, "\n".join(lines), protect=True)

    def dbg_cmd(self, chat_id, text):
        """The manager's side: the list, a new person, a level, turning off, the journal."""
        import debuggers
        if not self.dbg_on():
            return self.send(chat_id, self.dbg_text("off"))
        c, d, parts = self.dbg_cfg(), self.dbg_dir(), text.split()
        cmd, args = parts[0].split("@")[0], parts[1:]
        if cmd == "/journal":
            return self.dbg_journal(chat_id, "manager", debuggers.MANAGER_LEVEL)
        if cmd == "/debuggers" or not args:
            people = debuggers.listed(debuggers.load(d))
            if not people:
                return self.send(chat_id, self.dbg_text("empty"))
            rows = [self.dbg_text("row").format(n=p["n"], name=p["name"], level=p["level"], until=p["until"],
                                                state=self.dbg_text("joined" if p.get("chat") else "waiting")) for p in people]
            return self.send(chat_id, "\n".join(rows) + "\n\n" + self.dbg_text("usage"), protect=True)
        act, rest = args[0].lower(), args[1:]
        if act == "add" and rest:
            nums = []
            while len(rest) > 1 and rest[-1].isdigit() and len(nums) < 2:
                nums.insert(0, int(rest.pop()))
            level, days = (nums + [None, None])[:2]
            if len(nums) == 1 and nums[0] not in debuggers.LEVELS:      # «add Name 14» — days only
                level, days = None, nums[0]
            mx = int(c.get("max") or debuggers.MAX_PEOPLE)
            hours = max(1, min(int(c.get("link_hours") or debuggers.LINK_HOURS), debuggers.LINK_HOURS))   # 0.99.89: 24 h at most
            st, p, code = debuggers.add(d, " ".join(rest), level or 1, days or int(c.get("days") or debuggers.DAYS),
                                        max_people=mx, link_hours=hours)
            if st == "full":
                return self.send(chat_id, self.dbg_text("full").format(max=mx))
            if st == "exists":
                return self.send(chat_id, self.dbg_text("exists"))
            if st != "ok":
                return self.send(chat_id, self.dbg_text("bad") + self.dbg_text("usage"))
            bot = str(self.cfg.get("bot_username") or "").lstrip("@")
            print(f"{now_str()} debugger added: line {p['n']}, level {p['level']}")
            if not bot:
                return self.send(chat_id, self.dbg_text("added_nolink").format(name=p["name"], level=p["level"],
                                                                                until=p["until"], code=code), protect=True)
            return self.send(chat_id, self.dbg_text("added").format(
                name=p["name"], level=p["level"], until=p["until"], hours=hours,
                link=f"https://t.me/{bot}?start=dbg-{code}"), protect=True)
        if act == "level" and len(rest) == 2 and rest[1].isdigit():
            p = debuggers.set_level(d, rest[0], int(rest[1]))
            return self.send(chat_id, self.dbg_text("level_set").format(name=p["name"], level=p["level"]) if p
                             else self.dbg_text("not_found"))
        if act == "extend" and rest and (len(rest) == 1 or rest[-1].isdigit()):     # 1.1.30: «extend 2» · «extend 2 14»
            import debugger_terms
            days = int(rest[1]) if len(rest) > 1 else self.dbg_days()
            p = debugger_terms.extend(d, rest[0], days)
            if p:
                print(f"{now_str()} debugger extended: line {p['n']}")
            return self.send(chat_id, self.dbg_term_text("extended").format(name=p["name"], until=p["until"]) if p
                             else self.dbg_text("not_found"), protect=True)
        if act == "off" and rest:
            p = debuggers.turn_off(d, " ".join(rest))
            if p:
                print(f"{now_str()} debugger turned off: line {p['n']}")
            return self.send(chat_id, self.dbg_text("turned_off").format(name=p["name"]) if p else self.dbg_text("not_found"))
        return self.send(chat_id, self.dbg_text("bad") + self.dbg_text("usage"))

    # ---- 1.1.30: a debugger's access never ends silently (scripts/debugger_terms.py)
    def dbg_days(self):
        try:
            return max(1, min(int(self.dbg_cfg().get("days") or 30), 365))
        except (TypeError, ValueError):
            return 30

    def dbg_term_text(self, key):
        import debugger_terms
        return (self.dbg_cfg().get("texts") or {}).get("term_" + key) or debugger_terms.T(self.rights_lang())[key]

    def dbg_term_due(self):
        """Between two batches, at most once in 10 minutes: an end date inside the last days, or a date that has passed →
        one line to the managers, with no name, no date and no button. The answer is given on the manager's own page,
        signed by the phone; the bot only says that a question waits there."""
        if not self.managers or not self.dbg_on() or time.time() - getattr(self, "_dbg_term_at", 0) < 600:
            return
        self._dbg_term_at = time.time()
        try:
            import debugger_terms
            tell, ended = debugger_terms.sweep(self.dbg_dir())
            for key, rows in (("soon", tell), ("ended", ended)):
                if rows:
                    for m in self.managers:
                        self.send(int(m), self.dbg_term_text(key), protect=True)
                    print(f"{now_str()} debugger term: {key} — lines {', '.join(str(r['n']) for r in rows)}")
        except Exception as e:  # noqa: BLE001 — the reminder must never stop the bot
            print(f"{now_str()} debugger term: {type(e).__name__}")

    # ---- 0.83: the manager's own «/» menu — restart and desk are listed only in a manager's chat
    def manager_menu(self):
        """Telegram keeps one list of commands per chat. Everyone keeps the common list; a manager's chat gets the
        manager's commands on top of it. Nobody else sees them — and for nobody else do they work."""
        if self.cfg.get("manager_menu") is False or not self.managers:
            return []
        t = {**MENU_TEXT, **(self.cfg.get("menu_texts") or {})}
        own = [k for k, on in (("restart", self.cfg.get("restart_ok")), ("desk", self.cfg.get("desk_restart_ok")),
                               ("debuggers", self.dbg_on()), ("journal", self.dbg_on())) if on]
        if not own:
            return []
        try:
            common = self.api.call("getMyCommands")
        except (BotError, OSError):
            common = []
        cmds = [{"command": k, "description": str(t[k])[:256]} for k in own]
        cmds += [{"command": x["command"], "description": x.get("description") or x["command"]}
                 for x in (common if isinstance(common, list) else [])
                 if isinstance(x, dict) and x.get("command") and x["command"] not in own]
        for m in self.managers:
            try:
                self.api.call("setMyCommands", commands=cmds[:100], scope={"type": "chat", "chat_id": int(m)})
            except (BotError, OSError, ValueError) as e:
                print(f"{now_str()} manager menu: not set ({type(e).__name__})")
        return cmds

    @staticmethod
    def _shot_drop(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def video_tidy(self, d, name):
        """0.99.81: a video is kept as it came (never opened, played or re-encoded) — only checked by its first bytes and
        freed from the phone's notes (video_clean). Not a video → removed. Returns (file name, '' or the key of the text)."""
        path = os.path.join(d, name)
        with open(path, "rb") as f:
            data = f.read()
        clean = self.video_clean(data)
        if clean is None:
            self._shot_drop(path)
            print(f"{now_str()} shot: a file that is not a video — removed")
            return name, "failed"
        if clean != data:
            fd = os.open(path + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(clean)
            durable.replace(path + ".part", path)
        os.chmod(path, 0o600)
        return name, ""

    def shot_tidy(self, d, name, as_file, c):
        """0.89.1: what stays on the disk is the least the troubleshooting needs. Telegram already sends a «photo» small and
        without EXIF; a picture sent «as a file» is the phone's original — several MB, with the place it was taken. Such a
        picture becomes a JPEG of at most max_px on the long side (Pillow if installed, else sips on a Mac); a HEIC / WebP /
        GIF that cannot be converted here, or a file that is not a picture at all, is removed. Then EXIF, location, XMP and
        comments are cut from every JPEG / PNG (the picture itself is untouched). The bot never reads what is in the picture.
        Returns (file name, '' or the key of the text for the sender)."""
        import team_chat as TC
        path = os.path.join(d, name)
        px = int(c.get("max_px", 1600) or 0)
        with open(path, "rb") as f:
            data = f.read()
        mime = TC.sniff(data)
        if as_file and px > 0:
            out = os.path.join(d, os.path.splitext(name)[0] + ".jpg")
            tmp = out + ".part"
            if self.shot_shrink(path, tmp, px):
                if path != out:
                    self._shot_drop(path)
                durable.replace(tmp, out)
                path, name = out, os.path.basename(out)
                with open(path, "rb") as f:
                    data = f.read()
                mime = TC.sniff(data)
            else:
                self._shot_drop(tmp)
        if as_file and mime not in ("image/jpeg", "image/png"):
            self._shot_drop(path)
            print(f"{now_str()} shot: a file that could not be made a plain picture — removed")
            return name, "as_photo"
        clean = TC.strip_jpeg(data) if mime == "image/jpeg" else TC.strip_png(data) if mime == "image/png" else data
        if clean != data:
            fd = os.open(path + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(clean)
            durable.replace(path + ".part", path)
        os.chmod(path, 0o600)
        return name, ""

    @staticmethod
    def shot_shrink(src, dst, px):
        """A smaller JPEG copy without any metadata, at most px on the long side; False = nothing here can do it."""
        try:
            from PIL import Image, ImageOps
        except ImportError:
            Image = None
        if Image is not None:
            try:
                Image.MAX_IMAGE_PIXELS = 60_000_000          # a phone picture is 12–48 MP; more is refused, not decoded
                with Image.open(src) as im:
                    im = ImageOps.exif_transpose(im)         # the picture stays upright once the EXIF is gone
                    im.thumbnail((px, px))
                    if im.mode not in ("RGB", "L"):
                        im = im.convert("RGB")
                    im.save(dst, "JPEG", quality=82, optimize=True)
                return True
            except Exception:  # noqa: BLE001 — Pillow cannot read it (HEIC without a plugin, a broken file): try sips
                pass
        import shutil
        if sys.platform == "darwin" and shutil.which("sips"):
            try:
                r = subprocess.run(["sips", "-Z", str(px), "-s", "format", "jpeg", "-s", "formatOptions", "82", src,
                                    "--out", dst], capture_output=True, timeout=60)
                return r.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 0
            except (OSError, subprocess.SubprocessError):
                return False
        return False

    @staticmethod
    def shots_cap(d, max_mb, keep=None):
        """0.89.1: the folder holds at most max_mb of the bot's own pictures; the oldest go first (never `keep`, the one
        just saved). 0 = no limit. Lines of removed pictures leave shots.jsonl too."""
        try:
            cap = float(max_mb or 0) * 1048576
        except (TypeError, ValueError):
            cap = 300 * 1048576
        if cap <= 0:
            return []
        own = sorted(fn for fn in os.listdir(d) if SHOT_RE.match(fn))
        total = sum(os.path.getsize(os.path.join(d, fn)) for fn in own)
        gone = []
        for fn in own:
            if total <= cap:
                break
            if fn == keep:
                continue
            total -= os.path.getsize(os.path.join(d, fn))
            Bot._shot_drop(os.path.join(d, fn))
            gone.append(fn)
        idx = os.path.join(d, "shots.jsonl")
        if gone and os.path.exists(idx):
            rows = [x for x in open(idx, encoding="utf-8").read().splitlines() if x.strip()]
            keep_rows = [x for x in rows if not any(f'"file": "{g}"' in x for g in gone)]
            with open(idx, "w", encoding="utf-8") as f:
                f.write("".join(x + "\n" for x in keep_rows))
        return gone

    @staticmethod
    def shots_prune(d, keep_days, now):
        """Only our own files (<date>_<time>_<n>.<ext>) older than keep_days; shots.jsonl keeps the same period."""
        limit = (now - datetime.timedelta(days=max(1, keep_days))).strftime("%Y-%m-%d")
        for fn in os.listdir(d):
            if SHOT_RE.match(fn) and fn[:10] < limit:
                try:
                    os.remove(os.path.join(d, fn))
                except OSError:
                    pass
        idx = os.path.join(d, "shots.jsonl")
        if os.path.exists(idx):
            rows = [x for x in open(idx, encoding="utf-8").read().splitlines() if x.strip()]
            keep = [x for x in rows if x[8:18] >= limit or not x.startswith('{"at": "')]
            if len(keep) != len(rows):
                with open(idx, "w", encoding="utf-8") as f:
                    f.write("".join(x + "\n" for x in keep))

    # ---- voice
    def vcfg(self):
        return self.cfg.get("voice") or {}

    def vtext(self, key):
        return (self.vcfg().get("texts") or {}).get(key) or VOICE_TEXT[key]

    @staticmethod
    def audio_doc(msg):
        """0.99.21: a document that is audio (by its type or its name) — None otherwise."""
        doc = msg.get("document") or {}
        if not doc.get("file_id"):
            return None
        mime = str(doc.get("mime_type") or "").lower()
        ext = os.path.splitext(str(doc.get("file_name") or ""))[1].lower()
        return doc if (mime.startswith("audio/") or ext in AUDIO_EXT) else None

    def voice_media(self, msg):
        return msg.get("voice") or msg.get("audio") or msg.get("video_note") or self.audio_doc(msg) or {}

    @staticmethod
    def audio_ext(msg, media):
        if msg.get("video_note"):
            return ".mp4"
        ext = os.path.splitext(str(media.get("file_name") or ""))[1].lower()
        if ext in AUDIO_EXT:
            return ext
        return AUDIO_MIME.get(str(media.get("mime_type") or "").lower().split(";")[0]) or (".oga" if msg.get("voice") else ".m4a")

    def notes_dir(self, vc=None):
        """0.99.21: telegram.voice.notes_dir — the folder of the «Notes» block; empty = the manager's voice stays a report."""
        d = (vc if vc is not None else self.vcfg()).get("notes_dir")
        if not d:
            return None
        d = os.path.expanduser(str(d))
        return d if os.path.isabs(d) else os.path.join(os.path.dirname(self.config_path or self.store.state_path), d)

    def on_voice(self, chat_id, user, msg):
        vc = self.vcfg()
        if not vc.get("enabled"):
            return self.send(chat_id, self.vtext("off"))
        users = self.voice_users(vc)
        is_mgr = str(chat_id) in self.managers
        if str(chat_id) not in users and not is_mgr and not vc.get("accept_unknown"):
            return self.send(chat_id, self.vtext("not_team"))
        media = self.voice_media(msg)
        if int(media.get("file_size") or 0) > AUDIO_MAX_BYTES:
            return self.send(chat_id, self.vtext("too_big"))
        mx = int(vc.get("notes_max_seconds", 1200) if (is_mgr and self.notes_dir(vc)) else vc.get("max_seconds", 300))
        if int(media.get("duration") or 0) > mx:
            return self.send(chat_id, f"⚠️ Max {mx // 60} min per message — please split it.")
        if getattr(self, "voice_async", False):          # 0.55.2: --loop — transcription in its own queue, the bot keeps answering
            import queue
            try:
                return self._voice_queue().put_nowait((chat_id, user, msg))
            except queue.Full:
                return self.send(chat_id, "⏳ Too many voice notes are waiting — please send this one a bit later.")
        return self._voice_job(chat_id, user, msg)

    def _voice_queue(self):
        """One background worker, one voice note at a time (the computer's processor is the limit anyway). Before, 50 voice
        notes at the end of the day kept the whole bot silent — «Start» / «End» and task buttons waited behind them."""
        if getattr(self, "_vq", None) is None:
            import queue
            import threading
            self._vq = queue.Queue(maxsize=500)

            def work():
                while True:
                    job = self._vq.get()
                    try:
                        self._voice_job(*job)
                    except Exception as e:  # noqa: BLE001 — one bad note must not stop the queue
                        print(f"{now_str()} voice: {str(e)[:120]}")
            threading.Thread(target=work, daemon=True).start()
        return self._vq

    def voice_users(self, vc=None):
        """chat id → label. voice.users from config (read at start) + with voice.accept_team: true everyone in the team,
        including people who joined with an invite link — they follow refresh_team(), so a new person needs no restart."""
        vc = vc if vc is not None else self.vcfg()
        users = {str(k): str(v) for k, v in (vc.get("users") or {}).items()}
        if vc.get("accept_team"):
            people = (self.wt.get("worktime") or {}).get("people") or {}
            for cid in self.team - self.managers:
                users.setdefault(str(cid), str(people.get(cid) or people.get(str(cid)) or "team"))
        return users

    def _voice_job(self, chat_id, user, msg):
        vc = self.vcfg()
        users = self.voice_users(vc)
        is_mgr = str(chat_id) in self.managers
        media = self.voice_media(msg)
        vdir = os.path.join(os.path.dirname(self.store.state_path), "voice")
        os.makedirs(vdir, exist_ok=True)
        ext = self.audio_ext(msg, media)
        path = os.path.join(vdir, datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + f"_{chat_id}{ext}")
        who = users.get(str(chat_id), "manager" if is_mgr else "unknown")
        row = {"Date": now_str(), "Chat ID": str(chat_id), "Telegram": user, "Who / ray": who,
               "Seconds": media.get("duration", ""), "File": os.path.basename(path), "Status": "New"}
        full = ""
        try:
            self.api.download(media["file_id"], path)
            with open(path, "rb") as f:                  # 1.1.8: by the first bytes, before the speech program opens the file
                head = f.read(16)
        except Exception as e:  # noqa: BLE001
            print(f"{now_str()} voice: not fetched ({type(e).__name__})")
            head = None
        if head is not None and not looks_like("audio", head):
            self._shot_drop(path)
            print(f"{now_str()} voice: a file that is not an audio recording — not kept")
            return self.send(chat_id, self.vtext("not_audio"))
        try:
            if head is None:
                self.api.download(media["file_id"], path)
            import voice
            full = voice.stt(path, lang=vc.get("stt_lang"), engine=vc.get("stt_engine", "auto"),
                             model=vc.get("stt_model", "small")) or ""
            row["Transcript"] = full[:3000]
        except Exception as e:  # noqa: BLE001 — keep the file, transcribe later
            row["Transcript"], row["Status"] = "", f"not transcribed: {str(e)[:120]}"
        follow = self.triage_reply_of(chat_id, msg) if is_mgr else 0
        if follow and full.strip():                      # reply-v1: a voice reply to «🔎 №N» goes on with that conversation
            row["Status"] = f"reply to №{follow}"
            self.store.add_voice(row, rp_abs(vc, self))
            return self.triage_follow(chat_id, follow, full, said="🎙 «" + full[:1500] + "»\n")
        nd = self.notes_dir(vc) if is_mgr else None
        if nd and full.strip():                          # 0.99.21: the manager's own voice → «Notes», tag #voice
            try:
                import notes
                tag = str(vc.get("notes_tag") or "voice")
                name = str(media.get("file_name") or "").strip()
                made = notes.Store(nd).add(full, src="other", tags=(tag,),
                                           title="🎙 " + now_str() + (" · " + name[:60] if name else ""))
                row["Status"] = "note " + made[0]["id"]
                self.store.add_voice(row, rp_abs(vc, self))
                said = self.vtext("note").replace("{text}", full[:1500])
                q = self.voice_question(vc, full, made[0]["id"])     # ask-v1: a question → the review queue
                return self.send(chat_id, said + ("\n" + self.vtext("ask").replace("{n}", str(q)) if q else ""))
            except Exception as e:  # noqa: BLE001 — the note failed: the report path below still keeps the text
                row["Status"] = f"note failed: {str(e)[:100]}"
        self.store.add_voice(row, rp_abs(vc, self))
        if row["Transcript"]:
            self.send(chat_id, self.vtext("saved").replace("{text}", row["Transcript"][:1500]))
        else:
            self.send(chat_id, self.vtext("later"))
        note = f"🎙 {who} · {user} · {row['Seconds']} s\n" + (row["Transcript"][:3000] or "(" + row["Status"] + ")")
        for m in self.managers:
            if m != str(chat_id):
                try:
                    self.m_send(int(m), note, protect=True)
                except BotError:
                    pass

    def note_reply_of(self, chat_id, msg):
        """ask-v1: the manager replied (Telegram «Reply») to the bot's own «📝 Saved to Notes: «…»» → (the id of that note,
        its words), else ("", ""). The question was not heard as one (no «?», no question word) — a reply, even a bare
        «?», asks for the answer. The note is found by its words among the newest ones; nothing from the reply is run."""
        if str(chat_id) not in self.managers or not self.dbg_on():
            return "", ""
        rep = msg.get("reply_to_message") or {}
        if not isinstance(rep, dict) or not (rep.get("from") or {}).get("is_bot"):
            return "", ""
        head = self.vtext("note").split("{text}")[0]
        body = str(rep.get("text") or "")
        nd = self.notes_dir()
        if not nd or not head.strip() or not body.startswith(head):
            return "", ""
        said = body[len(head):].split("»\n")[0].rstrip("»").strip()
        if not said:
            return "", ""
        try:
            import notes
            for n in notes.Store(nd).load()[:30]:
                if str(n.get("x") or "").startswith(said[:200]):
                    return n["id"], said
        except Exception as e:  # noqa: BLE001 — the notes file is not readable: the reply stays an ordinary message
            print(f"{now_str()} notes: {str(e)[:120]}")
        return "", ""

    def voice_question(self, vc, text, note_id, sure=False):
        """ask-v1: the manager's voice note asks something → one more item of the review queue, tied to the note, so the
        assistant answers it like a picture (scripts/triage.py, prompts/59_triage.md 3b) and the answer is also written
        into the note. Only with the journal on; telegram.voice.ask — default: on when the assistant is set to run
        (telegram.triage.run). → the number of the item, or 0."""
        if not self.dbg_on() or not vc.get("ask", bool(self.triage_run_cmd())) or not (sure or is_question(text)):
            return 0
        import debuggers
        row = debuggers.log(self.dbg_dir(), "manager", debuggers.MANAGER_LEVEL, "note", text, note=note_id, ask=1)
        self.triage_poke()
        return row["n"]

    def pulse_paths(self, day=None):
        d = self.vcfg().get("pulse_dir")
        if not d:
            return None, None
        d = os.path.expanduser(d)
        if not os.path.isabs(d):
            d = os.path.join(os.path.dirname(self.config_path or self.store.state_path), d)
        day = day or datetime.date.today().isoformat()
        return os.path.join(d, f"pulse_{day}.txt"), os.path.join(d, f"pulse_{day}.m4a")

    def send_pulse(self, force=False, only=None):
        """Read today's summary text aloud and send it to the managers (once a day; /pulse = now)."""
        txt, audio = self.pulse_paths()
        if not txt:
            return only and self.send(only, "Audio summary is off (telegram.voice.pulse_dir).")
        if not os.path.exists(txt):
            return only and self.send(only, "No summary text for today yet — it appears after the morning run.")
        vc = self.vcfg()
        if not os.path.exists(audio) or os.path.getmtime(audio) < os.path.getmtime(txt):
            import voice
            with open(txt, encoding="utf-8") as f:
                voice.tts(f.read(), audio, lang=vc.get("tts_lang", "en"), engine=vc.get("tts_engine", "auto"),
                          voice=vc.get("tts_voice"), say_as=vc.get("say_as"))
        cap = "🎧 " + (vc.get("pulse_caption") or "Morning summary") + " · " + datetime.date.today().strftime("%d.%m")
        full, short = None if only else self.m_full(), False
        if full:                                                # 1.1.31: telegram.short_messages — the summary waits on the page
            import short_tg
            short = short_tg.on(full)
        if short:
            with open(txt, encoding="utf-8") as f:
                said = cap + "\n" + f.read()
            for m in self.managers:
                try:
                    self.m_send(int(m), said)
                except (BotError, OSError) as e:
                    print(f"{now_str()} audio summary → {m}: {e}")
        sent = self.store.state.setdefault("pulse_msgs", {})   # 0.99.82: chat → ids of earlier summaries
        for m in ([str(only)] if only else [] if short else self.managers):
            try:
                res = self.api.upload("sendAudio", "audio", audio, chat_id=int(m), caption=cap, title=cap[2:])
            except (BotError, OSError) as e:
                print(f"{now_str()} audio summary → {m}: {e}")
                continue
            # Telegram plays every audio file of a chat one after another: keep only the newest summary there
            for mid in sent.get(str(m)) or []:
                try:
                    self.api.call("deleteMessage", chat_id=int(m), message_id=int(mid))
                except (BotError, OSError, ValueError) as e:   # older than 48 h or already gone — nothing to do
                    print(f"{now_str()} audio summary: old message {mid} in {m} stays: {e}")
            mid = res.get("message_id") if isinstance(res, dict) else None
            sent[str(m)] = [mid] if mid else []
        if not only:
            self.store.state["pulse_sent"] = datetime.date.today().isoformat()
            try:
                self.pulse_tidy()
            except OSError as e:
                print(f"{now_str()} audio summary: tidy: {e}")
        self.store.save_state()

    def pulse_tidy(self, today=None):
        """0.99.82: a week starts on Monday — audio summaries of earlier weeks are erased (the .txt stays)."""
        txt, _ = self.pulse_paths()
        if not txt:
            return []
        folder = os.path.dirname(txt)
        today = today or datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        gone = []
        for name in sorted(os.listdir(folder)):
            m = re.match(r"^pulse_(\d{4}-\d{2}-\d{2})\.(m4a|mp3)$", name)
            if not m:
                continue
            try:
                day = datetime.date.fromisoformat(m.group(1))
            except ValueError:
                continue
            fp = os.path.join(folder, name)
            if day < monday and os.path.isfile(fp) and not os.path.islink(fp):
                os.remove(fp)
                gone.append(name)
        if gone:
            print(f"{now_str()} audio summary: new week, erased {len(gone)} old file(s)")
        return gone

    def pulse_due(self):
        if not self.vcfg().get("pulse_dir") or self.store.state.get("pulse_sent") == datetime.date.today().isoformat():
            return
        txt, _ = self.pulse_paths()
        if txt and os.path.exists(txt):
            try:
                self.send_pulse()
            except Exception as e:  # noqa: BLE001 — never stop the bot
                print(f"{now_str()} audio summary: {e}")
                self.store.state["pulse_sent"] = datetime.date.today().isoformat()   # do not retry every minute

    def watch_due(self):
        """Channel watch inside the bot: run tg_watch at telegram.watch_times (e.g. ["07:05", "18:40"]).
        A time already passed today and not yet run (Mac was asleep, bot just started) runs now."""
        if not self.config_path or not self.cfg.get("watch_times"):
            return
        now = datetime.datetime.now()
        done = self.store.state.setdefault("watch_done", {})
        for t in self.cfg["watch_times"]:
            hh, mm = (int(x) for x in str(t).split(":"))
            if (now.hour, now.minute) >= (hh, mm) and done.get(str(t)) != now.strftime("%Y-%m-%d"):
                done[str(t)] = now.strftime("%Y-%m-%d")
                self.store.save_state()
                try:
                    from tg_watch import run as watch_run
                    watch_run(self.config_path)
                except Exception as e:  # noqa: BLE001 — the watch must never stop the bot
                    print(f"{now_str()} channel watch: {e}")

    reached = 0.0                                 # when Telegram answered getUpdates last

    def poll(self, once=False):
        timeout = 0 if once else 50
        if not once:
            self.manager_menu()
        while True:
            self.watch_due()
            self.pulse_due()
            self.update_due()
            self.rights_due()
            self.dbg_term_due()
            self.triage_req()
            self.triage_due()
            self.wt_due()
            self.dept_digest_due()
            self.dept_relay_due()
            try:
                ups = self.api.call("getUpdates", offset=self.store.state["offset"], timeout=timeout,
                                    allowed_updates=["message", "callback_query"])
                self.reached = time.time()
            except (BotError, OSError) as e:
                import neighbour
                h = neighbour.tls_hint(str(e))
                print(f"{now_str()} getUpdates: {e}" + (f"\n  hint: {h}" if h else ""))
                if once:
                    return
                time.sleep(15)
                continue
            self.voice_async = not once
            self.shot_async = not once
            if not once:
                self.senders()
            for u in ups or []:
                self.store.state["offset"] = u["update_id"] + 1
                try:
                    self.handle(u)
                except Exception as e:  # noqa: BLE001 — one bad message must not stop the bot
                    print(f"{now_str()} update {u.get('update_id')}: {e}")
            self.store.save_state()
            if once:
                return
            self.restart_from_desk()
            self.desk_restart_tick()
            if getattr(self, "_restart_req", False):
                vq = getattr(self, "_vq", None)
                for _ in range(120):                      # voice notes in the queue are finished first (≤ 2 min)
                    if vq is None or vq.empty():
                        break
                    time.sleep(1)
                print(f"{now_str()} restart (/restart or the desk button) — the service starts the bot again")
                sys.stdout.flush()
                os._exit(0)


def main():
    ap = argparse.ArgumentParser(description="FLOKTRON Telegram bot")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--flow", default="")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--loop", action="store_true")
    g.add_argument("--once", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--flow-check", action="store_true")
    g.add_argument("--set-token", action="store_true",
                   help="save a new token from @BotFather (after /revoke) to the system store, hidden, and check it")
    a = ap.parse_args()
    full = load_yaml(a.config)
    cfg = full.get("telegram") or {}
    cfg["_worktime"], cfg["_company"] = full.get("worktime") or {}, full.get("company") or {}
    flow_path = a.flow or cfg.get("flow") or os.path.join(ROOT, "config", "bot_flow.yaml")
    flow_path = os.path.expanduser(flow_path)
    if not os.path.isabs(flow_path):          # relative to the config file (or to the box without one)
        base = os.path.dirname(os.path.abspath(a.config)) if os.path.exists(a.config) else ROOT
        flow_path = os.path.join(base, flow_path)
    flow = load_yaml(flow_path)
    probs = check_flow(flow)
    if a.flow_check:
        print(f"flow: {flow_path}")
        for sid, st in (flow.get("steps") or {}).items():
            kind = "final" if st.get("final") else f"input:{st.get('input')}" if st.get("input") else \
                f"{len(st.get('buttons') or [])} buttons"
            print(f"  {sid:<18} {kind}")
        print("OK" if not probs else "PROBLEMS:\n  " + "\n  ".join(probs))
        sys.exit(1 if probs else 0)
    if probs:
        sys.exit("Dialog file has problems (run --flow-check):\n  " + "\n  ".join(probs))
    if a.set_token:
        try:
            set_token(cfg)
        except BotError as e:
            sys.exit(str(e))
        return
    try:
        api = Api(token_from(cfg))
        import secret_store   # 0.38: nothing that looks like the token reaches the console or data/bot.log
        sys.stdout = secret_store.RedactingStream(sys.stdout, api.token)
        sys.stderr = secret_store.RedactingStream(sys.stderr, api.token)
        if a.check:
            try:
                me = api.call("getMe")
            except OSError as e:          # 0.64: no network, or protection in the middle — say which, in one sentence
                import neighbour
                sys.exit(f"Cannot reach Telegram — {e}. " + (neighbour.tls_hint(str(e)) or "Check the internet connection."))
            print(f"OK — bot @{me.get('username')} ({me.get('first_name')}). Managers: {cfg.get('manager_chat_ids') or 'none yet'}")
            return
        data_dir = os.path.expanduser(cfg.get("data_dir") or DATA)
        if not os.path.isabs(data_dir):
            data_dir = os.path.join(os.path.dirname(os.path.abspath(a.config)), data_dir)
        leads = cfg.get("leads_file") and os.path.expanduser(cfg["leads_file"])
        if cfg.get("channels_file") and not os.path.isabs(os.path.expanduser(cfg["channels_file"])):
            cfg["channels_file"] = os.path.join(os.path.dirname(os.path.abspath(a.config)), cfg["channels_file"])
        cfg["_config_path"] = os.path.abspath(a.config)
        if not a.once:
            write_pid(data_dir)
        print(f"{now_str()} bot running — data in {data_dir}. Channel watch at {cfg.get('watch_times') or 'off'}. Stop: Ctrl+C")
        bot = Bot(api, flow, cfg, Store(data_dir=data_dir, leads_file=leads))
        if not a.once:                            # 1.1.35: a change of who confirms actions is told at once
            import action_gate
            action_gate.start_watch("bot", reached=lambda: time.time() - bot.reached < 300)
        bot.poll(once=a.once)
    except BotError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    main()
