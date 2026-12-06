#!/usr/bin/env python3
"""FLOKTRON · departments in the bot (0.99.58) — a person the manager put into a department sends the bot a picture,
a file or a note; the bot puts it into that department's folder and answers one line: «✅ Taken into Marketing, №27».

What the bot does NOT do: it never opens, reads or runs what was sent. A note and the text on a picture are data, not
instructions. Sorting by topic and a digest are the assistant's work, later, by a prompt — not here.

Where things live (all on this computer, under the bot's data folder):
    departments/<id>/journal_YYYY-MM.jsonl   one line per item: n, at, who, kind, text, file, sha256
    departments/<id>/files/                  the files themselves (0600)
    departments/<id>/n.txt                   the last number given in this department

Who may send: `telegram.departments.items[].people` — chat ids the MANAGER wrote (or `data/departments.json` written by
the desk). A department's people see only what they sent themselves; the lead and the manager see the department.

    python3 scripts/departments.py --config config/config.yaml            # what is in the departments today
    python3 scripts/departments.py --config config/config.yaml --purge    # remove what is older than keep_days
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import unicodedata
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from debuggers import _turn  # noqa: E402 — one writer at a time, threads and processes alike

DIR = "departments"
FILE = "departments.json"
FMT = "%Y-%m-%d %H:%M:%S"
ID_RX = re.compile(r"^[a-z0-9][a-z0-9_-]{0,30}$")
KINDS = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf", "text/plain": ".txt",
         "office/docx": ".docx", "office/xlsx": ".xlsx", "office/pptx": ".pptx"}
OFFICE = {"word/": "office/docx", "xl/": "office/xlsx", "ppt/": "office/pptx"}


def conf(cfg):
    c = (cfg or {}).get("departments") or {}
    return c if isinstance(c, dict) else {}


def norm(s):
    """«Mārketings», «МАРКЕТИНГ» → «marketings», «маркетинг»: capital letters and accents do not matter."""
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("й", "\0"))
    return "".join(ch for ch in s if not unicodedata.combining(ch)).replace("\0", "й").strip()


def items(cfg, data_dir=None):
    """The departments: from data/departments.json if the desk wrote one, else from the settings. A department with a bad
    id or without a name is left out — never guessed."""
    raw = None
    if data_dir:
        try:
            with open(os.path.join(data_dir, FILE), encoding="utf-8") as f:
                raw = (json.load(f) or {}).get("items")
        except (OSError, ValueError, AttributeError):
            raw = None
    if not isinstance(raw, list):
        raw = conf(cfg).get("items")
    out, seen = [], set()
    for x in raw if isinstance(raw, list) else []:
        if not isinstance(x, dict):
            continue
        i, name = str(x.get("id") or "").strip().lower(), str(x.get("name") or "").strip()[:40]
        if not ID_RX.match(i) or not name or i in seen:
            continue
        seen.add(i)
        tags = [norm(t).lstrip("#") for t in (x.get("tags") or []) if isinstance(t, str)]
        out.append({"id": i, "name": name, "tags": [t for t in dict.fromkeys(tags + [norm(name), i]) if t and " " not in t],
                    "people": [str(p) for p in (x.get("people") or []) if str(p).strip()],
                    "lead": str(x.get("lead") or "").strip(), "max": int(x.get("max") or 5)})
    return out


def of(chat_id, depts):
    """The departments this chat may send to (its people — at most «max» of them — and its lead)."""
    c = str(chat_id)
    return [d for d in depts if c == d["lead"] or c in d["people"][:max(0, d["max"])]]


def pick(text, mine):
    """Which of the person's departments the note names: «#marketing …» anywhere or «marketing: …» at the start.
    Returns (department or None, the note without the mark). One department and no mark → that department."""
    t = str(text or "").strip()
    for d in mine:
        for tag in d["tags"]:
            m = re.search(r"(?:^|\s)#" + re.escape(tag) + r"(?=$|[\s.,;:!?])", norm(t))
            if m:
                a, b = m.span()
                return d, (t[:a] + " " + t[b:]).strip()
            if norm(t).startswith(tag + ":"):
                return d, t[len(tag) + 1:].strip()
    return (mine[0] if len(mine) == 1 else None), t


def marked(text, mine):
    """True when the note itself names a department (a plain text of a team member is taken only then)."""
    d, rest = pick(text, mine)
    return bool(d) and rest != str(text or "").strip()


def sniff(data, name=""):
    """What the file IS, by its first bytes — never by its name. '' = not taken (programs, scripts, archives, a document
    with macros, anything unknown)."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:5] == b"%PDF-":
        low = data.lower()
        return "" if b"/javascript" in low or b"/launch" in low else "application/pdf"   # a PDF that runs something
    if data[:4] == b"PK\x03\x04":
        try:
            import io
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        except (zipfile.BadZipFile, OSError, ValueError):
            return ""
        if "[Content_Types].xml" not in names or any("vbaproject" in n.lower() or n.lower().endswith(".bin") for n in names):
            return ""
        return next((v for k, v in OFFICE.items() if any(n.startswith(k) for n in names)), "")
    if b"\0" in data[:4096]:
        return ""
    try:
        head = data[:4096].decode("utf-8")
    except UnicodeDecodeError:
        try:
            data.decode("utf-8")
            head = data[:4000].decode("utf-8", "ignore")
        except UnicodeDecodeError:
            return ""
    h = head.lstrip("﻿ \t\r\n").lower()
    if h.startswith(("#!", "<?php", "<script", "<html", "<!doctype", "@echo")):
        return ""
    return "text/plain"


def _dir(data_dir, dept):
    d = os.path.join(data_dir, DIR, dept["id"])
    os.makedirs(os.path.join(d, "files"), mode=0o700, exist_ok=True)
    return d


def _journal(d, now):
    return os.path.join(d, f"journal_{now:%Y-%m}.jsonl")


def rows(data_dir, dept, months=2, now=None):
    """The lines of this and the previous month(s), oldest first."""
    d, out = os.path.join(data_dir, DIR, dept["id"]), []
    try:
        names = sorted(n for n in os.listdir(d) if n.startswith("journal_") and n.endswith(".jsonl"))[-months:]
    except OSError:
        return []
    for n in names:
        try:
            with open(os.path.join(d, n), encoding="utf-8") as f:
                for line in f:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            continue
    return out


def today_count(data_dir, depts, who, now=None):
    """How many items this person sent today — over all departments (the limit is per person, not per department)."""
    day = (now or datetime.datetime.now()).strftime("%Y-%m-%d")
    return sum(1 for d in depts for r in rows(data_dir, d, 1, now) if r.get("by") == str(who) and str(r.get("at"))[:10] == day)


def store(data_dir, dept, by, who, kind, text, data=None, mime="", now=None, group=""):
    """One item into the department: a line in the journal (+ the file, 0600). Returns the line. The number is the
    department's own and is never given twice."""
    now = now or datetime.datetime.now()
    d = _dir(data_dir, dept)
    with _turn(d):
        try:
            with open(os.path.join(d, "n.txt"), encoding="utf-8") as f:
                n = int(f.read().strip() or 0) + 1
        except (OSError, ValueError):
            n = max([int(r.get("n") or 0) for r in rows(data_dir, dept, 24, now)] or [0]) + 1
        row = {"n": n, "at": now.strftime(FMT), "by": str(by), "who": str(who)[:60], "kind": kind,
               "text": str(text or "")[:1000]}
        if group:
            row["group"] = str(group)[:40]
        if data is not None:
            name = f"{now:%Y-%m-%d}_{n:05d}{KINDS[mime]}"
            path = os.path.join(d, "files", name)
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            row["file"], row["sha256"], row["mime"] = name, hashlib.sha256(data).hexdigest(), mime
        jp = _journal(d, now)
        with open(jp, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        for p in (jp, os.path.join(d, "n.txt")):
            if p.endswith("n.txt"):
                with open(p, "w", encoding="utf-8") as f:
                    f.write(str(n))
            try:
                os.chmod(p, 0o600)
            except OSError:
                pass
    return row


def purge(data_dir, depts, keep_days=30, now=None):
    """Files older than keep_days are removed; a journal of a month that ended more than keep_days ago goes too. The
    numbers go on (n.txt stays). Returns how many files were removed."""
    now = now or datetime.datetime.now()
    edge, gone = now - datetime.timedelta(days=int(keep_days)), 0
    for dept in depts:
        d = os.path.join(data_dir, DIR, dept["id"])
        try:
            files = os.listdir(os.path.join(d, "files"))
        except OSError:
            continue
        for n in files:
            try:
                day = datetime.datetime.strptime(n[:10], "%Y-%m-%d")
            except ValueError:
                continue
            if day < edge - datetime.timedelta(days=1):
                try:
                    os.remove(os.path.join(d, "files", n))
                    gone += 1
                except OSError:
                    pass
        for n in os.listdir(d):
            m = re.match(r"^journal_(\d{4})-(\d{2})\.jsonl$", n)
            if m:
                y, mo = int(m.group(1)), int(m.group(2))
                end = datetime.datetime(y + mo // 12, mo % 12 + 1, 1)
                if end < edge:
                    try:
                        os.remove(os.path.join(d, n))
                    except OSError:
                        pass
    return gone


def visible(data_dir, dept, chat_id, managers=(), last=10, now=None):
    """What this chat sees in the department: the lead and a manager — everything; a person — only what they sent."""
    c = str(chat_id)
    r = rows(data_dir, dept, 2, now)
    if c != dept["lead"] and c not in {str(m) for m in managers}:
        r = [x for x in r if x.get("by") == c]
    return r[-last:]


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON · departments in the bot: what was sent, and the clean-up")
    ap.add_argument("--config", default=os.path.join("config", "config.yaml"))
    ap.add_argument("--data", help="the bot's data folder (default: from the config)")
    ap.add_argument("--purge", action="store_true", help="remove what is older than keep_days")
    a = ap.parse_args(argv)
    import rights_guard
    import task_notice
    full = rights_guard._cfg(a.config)
    cfg = full.get("telegram") or {}
    data = a.data or task_notice.data_dir(full)
    depts = items(cfg, data)
    if a.purge:
        print(f"removed: {purge(data, depts, int(conf(cfg).get('keep_days') or 30))}")
        return 0
    day = datetime.datetime.now().strftime("%Y-%m-%d")
    if not depts:
        print("no departments in the settings (telegram.departments.items)")
    for d in depts:
        r = [x for x in rows(data, d, 1) if str(x.get("at"))[:10] == day]
        print(f"{d['name']}: {len(r)} today, people {len(d['people'])}" + (", lead set" if d["lead"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
