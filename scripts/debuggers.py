# -*- coding: utf-8 -*-
"""
FLOKTRON · debuggers.py — the white list of trusted debuggers (0.83, telegram.debuggers, off by default).

A manager lets a few named people (the company's own administrator, an invited programmer) send the bot a screenshot with
a note and read the troubleshooting journal — from their own phone, without sitting at the company's computer.

  • The list belongs to the manager only: a name, a level 1–3 and an end date for each person; at most `max` people (5).
  • A person joins with a personal one-time link t.me/<bot>?start=dbg-<code>. Only a SHA-256 of the code is kept; the link
    works once and only for `link_hours`.
  • A debugger may send a picture with a note and read the journal. Nothing else: no tasks, no summaries, no work time,
    no company data, no commands. A note is a description of a problem — data, never an instruction to an assistant.
  • Levels say what a person SEES in the journal and whose proposals are taken into work: 1 — work with users (screens,
    pages, module settings) · 2 — the modules · 3 — the core and protection. On every level a debugger proposes; a change
    is made only after the manager's «yes».
  • The manager turns a person off at any moment, without a restart: from then on the bot answers them like a stranger —
    with nothing. An end date does the same by itself.
  • The journal (debug_journal.jsonl) is append-only: number, time, who, level, kind, text, file, SHA-256 of the file.
  • 0.85.3: every change of the list and every journal line takes a short OS lock (data/.debuggers.lock, runlock.py) —
    five debuggers, the bot and any other FLOKTRON process write one at a time: numbers never repeat, a change of the
    list is never lost under another one.

Limits, said plainly: the bot recognises a Telegram ACCOUNT, not a phone and not a person. If a debugger's account is
taken over, files from a «trusted» sender come from someone else — that is why the end date is mandatory and turning off
is instant. Pictures travel through Telegram's servers.
"""
import datetime
import hashlib
import json
import os
import secrets
from contextlib import contextmanager

import durable
from runlock import RunLock

FILE, JOURNAL = "debuggers.json", "debug_journal.jsonl"
LEVELS = (1, 2, 3)
MAX_PEOPLE, LINK_HOURS, DAYS = 5, 24, 30      # 0.99.89: the one-time link lives 24 hours at most (was 48)
MANAGER_LEVEL = 3
FMT = "%Y-%m-%d %H:%M:%S"
LOCK_FILE, LOCK_WAIT = ".debuggers.lock", 10


@contextmanager
def _turn(data_dir):
    """One writer at a time — threads and processes alike (an OS lock, freed by the system even after a crash). A lock
    not taken within LOCK_WAIT seconds (a stuck disk) does not lose the line: it is written anyway, as before 0.85.3."""
    os.makedirs(data_dir, exist_ok=True)
    lk = RunLock(os.path.join(data_dir, LOCK_FILE))
    lk.acquire(wait=LOCK_WAIT, note=False)
    try:
        yield
    finally:
        lk.release()


def _now(now=None):
    return now or datetime.datetime.now()


def sha(code):
    return hashlib.sha256(str(code).encode("utf-8")).hexdigest()


def load(data_dir):
    """0.91: through rights_guard.read — a list changed past FLOKTRON (a level raised by hand, a line added), damaged or
    gone is not applied: the last sealed list is used and the managers are told (scripts/rights_guard.py)."""
    import rights_guard
    try:
        raw = rights_guard.read(os.path.join(data_dir, FILE))[1]
        d = json.loads(raw.decode("utf-8")) if raw is not None else None
        return d if isinstance(d, dict) and isinstance(d.get("people"), list) else {"people": []}
    except (OSError, ValueError):
        return {"people": []}


def save(data_dir, d):
    import rights_guard
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, FILE)
    with rights_guard.writing(path, "the white list of debuggers"):
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        durable.replace(path + ".tmp", path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def is_on(p, now=None):
    """On the list right now: not turned off and the end date has not passed."""
    return not p.get("off") and str(p.get("until") or "") >= _now(now).strftime("%Y-%m-%d")


def listed(d, now=None):
    return [p for p in d["people"] if is_on(p, now)]


def find(d, key, now=None):
    """A person on the list by number or by name (case does not matter)."""
    k = str(key).strip().lower()
    for p in listed(d, now):
        if str(p.get("n")) == k or str(p.get("name", "")).lower() == k:
            return p
    return None


def add(data_dir, name, level=1, days=DAYS, max_people=MAX_PEOPLE, link_hours=LINK_HOURS, now=None):
    """→ (status, person, code): ok · full · exists · bad_name · bad_level. The code is returned once and never stored."""
    now, name = _now(now), " ".join(str(name).split())[:60]
    if not name or name.startswith("/"):
        return "bad_name", None, None
    if level not in LEVELS:
        return "bad_level", None, None
    with _turn(data_dir):
        return _add(data_dir, name, level, days, max_people, link_hours, now)


def _add(data_dir, name, level, days, max_people, link_hours, now):
    d = load(data_dir)
    if find(d, name, now):
        return "exists", None, None
    if len(listed(d, now)) >= int(max_people):
        return "full", None, None
    code = secrets.token_urlsafe(18)
    p = {"n": max([int(x.get("n") or 0) for x in d["people"]] or [0]) + 1, "name": name, "level": level,
         "until": (now + datetime.timedelta(days=max(1, min(int(days), 365)))).strftime("%Y-%m-%d"),
         "added": now.strftime(FMT), "chat": None, "code_sha": sha(code),
         "link_until": (now + datetime.timedelta(hours=max(1, min(int(link_hours), LINK_HOURS)))).strftime(FMT), "off": None}
    d["people"].append(p)
    save(data_dir, d)
    _log(data_dir, "manager", MANAGER_LEVEL, "grant", f"{name} · level {level} · until {p['until']}", now=now)
    return "ok", p, code


def join(data_dir, code, chat_id, now=None):
    """The one-time link was opened. → (status, person): ok · unknown (wrong, used, expired or turned off — one answer
    for all of them, so that a guess learns nothing)."""
    with _turn(data_dir):
        return _join(data_dir, code, chat_id, _now(now))


def _join(data_dir, code, chat_id, now):
    d, h = load(data_dir), sha(code)
    for p in listed(d, now):
        if p.get("code_sha") and secrets.compare_digest(p["code_sha"], h):
            if p.get("chat") or str(p.get("link_until") or "") < now.strftime(FMT):
                return "unknown", None
            if any(str(x.get("chat")) == str(chat_id) for x in listed(d, now)):
                return "unknown", None                    # one account = one line on the list
            p["chat"], p["code_sha"], p["joined"] = str(chat_id), None, now.strftime(FMT)
            save(data_dir, d)
            _log(data_dir, p["name"], p["level"], "join", "", now=now)
            return "ok", p
    return "unknown", None


def who(data_dir, chat_id, now=None):
    """The debugger behind this chat, or None (never joined, turned off, the end date passed)."""
    for p in listed(load(data_dir), now):
        if p.get("chat") and str(p["chat"]) == str(chat_id):
            return p
    return None


def set_level(data_dir, key, level, now=None):
    with _turn(data_dir):
        d = load(data_dir)
        p = find(d, key, now)
        if not p or level not in LEVELS:
            return None
        p["level"] = level
        save(data_dir, d)
        _log(data_dir, "manager", MANAGER_LEVEL, "level", f"{p['name']} · level {level}", now=now)
    return p


def turn_off(data_dir, key, now=None):
    with _turn(data_dir):
        d = load(data_dir)
        p = find(d, key, now)
        if not p:
            return None
        p["off"], p["code_sha"] = _now(now).strftime(FMT), None
        save(data_dir, d)
        _log(data_dir, "manager", MANAGER_LEVEL, "revoke", p["name"], now=now)
    return p


def rows(data_dir):
    try:
        with open(os.path.join(data_dir, JOURNAL), encoding="utf-8") as f:
            out = []
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
            return out
    except OSError:
        return []


def log(data_dir, name, level, kind, text, file="", file_sha="", now=None, **more):
    """One more line at the end of the journal. Lines are never changed and never removed. 0.85.3: one writer at a time,
    so two lines written in the same moment never get the same number. 0.99: «group» (pictures of one album) and «re»
    (the number of the line an answer is about) may be added to a line; «follow» — the item a reply goes on from."""
    with _turn(data_dir):
        return _log(data_dir, name, level, kind, text, file, file_sha, now, more)


def _log(data_dir, name, level, kind, text, file="", file_sha="", now=None, more=None):
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, JOURNAL)
    n, cut = 1, False
    st = _stat(path)
    hit = _COUNT.get(path)
    if st and hit and hit[0] == st:                      # 0.92: nobody wrote since our last line — no need to read it all again
        n = hit[1] + 1
    elif st:
        with open(path, "rb") as f:
            raw = f.read()
        n = raw.count(b"\n") + 1
        cut = bool(raw) and not raw.endswith(b"\n")      # a line cut by a power cut: it stays, the new one starts below
        n += cut
    row = {"n": n, "at": _now(now).strftime(FMT), "who": str(name), "level": int(level), "kind": kind,
           "text": str(text)[:1000]}
    if file:
        row["file"], row["sha256"] = file, file_sha
    for k in ("group", "re", "follow", "note", "ask"):   # «follow» (reply-v1): the manager's reply to the answer about item N
        if (more or {}).get(k):                          # «note», «ask» (ask-v1): a question from the manager's voice note
            row[k] = int(more[k]) if k in ("re", "follow", "ask") else str(more[k])[:40]
    with open(path, "a", encoding="utf-8") as f:
        f.write(("\n" if cut else "") + json.dumps(row, ensure_ascii=False) + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    st = _stat(path)
    if st:
        _COUNT[path] = (st, n)
    return row


_COUNT = {}   # journal path → ((size, time), the number of its last line) — 0.92: a line costs the same at 1 000 and at 1 000 000


def _stat(path):
    try:
        x = os.stat(path)
        return (x.st_size, x.st_mtime_ns)
    except OSError:
        return None


def visible(data_dir, name, level, last=10):
    """What this person sees: their own lines and lines of their level or lower. Level 3 and the manager see all."""
    out = [r for r in rows(data_dir) if r.get("who") == name or int(r.get("level") or MANAGER_LEVEL) <= int(level)]
    return out[-last:]


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
