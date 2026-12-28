# -*- coding: utf-8 -*-
"""FLOKTRON · backup_map.py — what the weekly copy holds, section by section, like the backup list of a phone (0.99.33).

Everything FLOKTRON makes during the working day goes into the copy: tables, journals, notes, letters, documents,
voice, photos, meetings, the objects, the work conversations of the team chat, the receipts and the partners. The program itself
(scripts/, prompts/, templates/) is not copied — it comes back from the release. Passwords never go in.

    python3 scripts/move.py map        # the map: each section, where it lives, how much, on or off, in the last copy

A section can be left out on purpose: config.yaml → move: {sections: {photos: false}} (every section is on by default).
After each backup the counts per section (no names, no paths of people) go to data/backup_map.json. The morning
check («🩺 Systems», line «copy») compares them with what is on the disk now: a section that has files, is on, and
had nothing in the last copy — or a folder in ~/.floktron that no section knows — is a warning.
Standard library only.
"""
import datetime as dt
import json
import os

FILE = "backup_map.json"
SECTIONS = ("tables", "journals", "notes", "mail", "documents", "voice", "photos", "meetings", "worktime",
            "objects", "chat", "receipts", "partners", "other")
NAMES = {
    "en": dict(tables="Tables (bases)", journals="Journals and states", notes="Notes and company context",
               mail="Letters and replies", documents="Documents, invoices, library", voice="Voice and audio",
               photos="Photos and video", meetings="Meetings", worktime="Work time", objects="Objects (passports)",
               chat="Team chat — work conversations", receipts="Receipts and their photos", partners="Partners", other="Other data",
               head="What the weekly copy holds", where="where", files="files", on="in the copy", off="left out (move.sections)",
               last="last copy", never="no copy yet", private="private and disappearing conversations are never copied"),
    "ru": dict(tables="Таблицы (базы)", journals="Журналы и состояния", notes="Заметки и контекст компании",
               mail="Письма и ответы", documents="Документы, счета, библиотека", voice="Голос и аудио",
               photos="Фото и видео", meetings="Встречи", worktime="Учёт времени", objects="Объекты (паспорта)",
               chat="Чат команды — рабочие разговоры", receipts="Чеки и их фотографии", partners="Партнёры", other="Прочие данные",
               head="Что входит в недельную копию", where="где", files="файлов", on="в копии", off="исключено (move.sections)",
               last="последняя копия", never="копии ещё нет", private="личные и исчезающие разговоры в копию не идут никогда"),
    "lv": dict(tables="Tabulas (bāzes)", journals="Žurnāli un stāvokļi", notes="Piezīmes un uzņēmuma konteksts",
               mail="Vēstules un atbildes", documents="Dokumenti, rēķini, bibliotēka", voice="Balss un audio",
               photos="Foto un video", meetings="Sapulces", worktime="Darba laiks", objects="Objekti (pases)",
               chat="Komandas tērzēšana — darba sarunas", receipts="Čeki un to foto", partners="Partneri", other="Citi dati",
               head="Kas ir iknedēļas kopijā", where="kur", files="faili", on="kopijā", off="izslēgts (move.sections)",
               last="pēdējā kopija", never="kopijas vēl nav", private="privātās un gaistošās sarunas kopijā nenonāk nekad"),
}
MEDIA = (".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif", ".mp4", ".mov", ".avi")
AUDIO = (".m4a", ".mp3", ".wav", ".ogg", ".oga", ".opus")
BY_DIR = {"notes": "notes", "context": "notes", "audio": "voice", "voice": "voice", "voice_reports": "voice",
          "letters": "mail", "replies": "mail", "web_replies": "mail", "mail": "mail", "channels_out": "mail", "channels_mail_queue": "mail",
          "partner_mail": "mail", "invoices": "documents", "documents": "documents", "library": "documents",
          "meetings": "meetings", "worktime": "worktime"}
BY_BASE = {"sites": "objects", "team_chat": "chat", "receipts": "receipts", "partners": "partners"}


def lang_of(cfg):
    lang = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return lang if lang in NAMES else "en"


def section_of(rel):
    """The section of one path inside the archive (data/…, bases/…)."""
    parts = rel.replace("\\", "/").split("/")
    if parts[0] == "bases" and len(parts) > 1:
        return BY_BASE.get(parts[1], "other")
    if parts[0] != "data" or len(parts) < 2:
        return "other"
    low = parts[-1].lower()
    if len(parts) > 2 and parts[1] in BY_DIR:
        sec = BY_DIR[parts[1]]
        if sec not in ("voice", "documents") and low.endswith(MEDIA):
            return "photos"
        return sec
    if low.endswith(MEDIA):
        return "photos"
    if low.endswith(AUDIO):
        return "voice"
    if low.endswith((".xlsx", ".xlsm", ".csv")):
        return "tables"
    if low.endswith((".jsonl", ".json", ".log")):
        return "worktime" if low.startswith("worktime") else "journals"
    return "other"


def switched_off(cfg):
    """Sections left out on purpose: move.sections.<name>: false."""
    s = ((cfg or {}).get("move") or {}).get("sections") or {}
    return {k for k, v in s.items() if k in SECTIONS and v is False} if isinstance(s, dict) else set()


def count(rels):
    out = {}
    for r in rels:
        k = section_of(r)
        out[k] = out.get(k, 0) + 1
    return out


def save(data, counts, now=None, gone=(), marks=None):
    """gone: sections whose base could not be copied — remembered until it is back or the section is switched off.
    marks: by what each base is known again (bases_backup.mark)."""
    p = os.path.join(data, FILE)
    os.makedirs(data, exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"at": (now or dt.datetime.now()).strftime("%Y-%m-%d %H:%M"), "sections": counts, "gone": sorted(gone),
                   "marks": marks or {}}, f, indent=1)
    import durable
    durable.replace(tmp, p)


def load(data):
    """The note of the last copy. A part of it that is damaged is left out; a damaged note gives marks that are no dict: said by the next copy."""
    try:
        with open(os.path.join(data, FILE), encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return {"sections": {}, "gone": [], "marks": {}}
    except (OSError, ValueError):
        d = None
    if not isinstance(d, dict):
        return {"at": "", "sections": {}, "gone": [], "marks": []}
    s, g = d.get("sections"), d.get("gone")
    return dict(d, sections={k: n for k, n in s.items() if isinstance(n, int)} if isinstance(s, dict) else {},
                gone=[k for k in g if isinstance(k, str)] if isinstance(g, list) else [])


def had(data):
    """Sections the last copy held, and those already reported as gone: one good week without them does not forget a loss."""
    last = load(data)
    return {k for k, n in (last.get("sections") or {}).items() if n} | {k for k in last.get("gone") or [] if k in SECTIONS}


def marks_after(data, seen, off=()):
    """The marks to keep. Of a base that is gone, unread or another one now — those of the last good copy, so the loss is said
    again; what is there instead goes under «now», for accept()."""
    import bases_backup
    old = load(data).get("marks")
    out = {k: v for k, v in (old if isinstance(old, dict) else {}).items() if k in BY_BASE and BY_BASE[k] not in off and bases_backup.sane(v)}
    for k, m in seen.items():
        before = {x: v for x, v in out.get(k, {}).items() if x not in ("state", "now")}
        if m["state"] == "ok":
            out[k] = m
        elif m["state"] == "another":
            out[k] = dict(before, state="another", now=dict(m, state="ok"))
        else:                                                # err: packed, not compared · unread: not packed
            out[k] = dict(before, state=m["state"])
    return out


def accept(data):
    """The manager settled it: what is there now is right. The next copy starts from it, and the rotation goes on. → sections
    A base that is there but could not be read stays reported: there is nothing to accept yet."""
    last = load(data)
    marks = last.get("marks") if isinstance(last.get("marks"), dict) else {}
    left, done, out = [], [], dict(marks)
    for k in [k for k, s in BY_BASE.items() if s in last["gone"]]:
        m = marks.get(k) or {}
        if m.get("state") == "unread":
            left.append(BY_BASE[k])
            continue
        done.append(BY_BASE[k])
        if m.get("state") == "another":
            m = m["now"]
        if m.get("state") == "ok":                           # the base itself is known: only its lost photos are written off
            out[k] = dict(m, lost_ok=m.get("lost", m.get("lost_ok", 0)))
        elif m.get("state") == "err":
            out[k] = dict(m, err_ok=True)
        else:
            out.pop(k, None)                                 # no base at all
    if done:
        save(data, {k: 0 if k in done else n for k, n in last["sections"].items()}, None, left, out)
    return done


def names_of(cfg, items):
    """What is missing, for a message on the phone: sections and numbers, never a name of a file or a folder."""
    t, n = NAMES[lang_of(cfg)], {}
    for x in items:
        p = x["path"]
        k = t[section_of(p)] if p.startswith(("data/", "bases/")) else p          # a setting is named by its key
        n[k] = n.get(k, 0) + 1
    return ", ".join(k if c == 1 else f"{k} ({c})" for k, c in n.items())


def homes(cfg):
    """{section: folder} of the bases that live outside the FLOKTRON folder and are switched on."""
    import bases_backup
    return {BY_BASE[n]: h for n, h in bases_backup._homes(cfg)}


def now_on_disk(cfg, root):
    """{section: (files, bytes)} of what exists now — data/ and the bases outside the folder."""
    out = {}
    import move
    for rel, why in move.data_files(root):
        if (why and not why.startswith("media")) or rel == "data/" + FILE:
            continue
        k = section_of(rel)
        try:
            size = os.path.getsize(os.path.join(root, rel))
        except OSError:
            continue
        n, b = out.get(k, (0, 0))
        out[k] = (n + 1, b + size)
    for sec, h in homes(cfg).items():
        n = b = 0
        for d, _, fs in os.walk(h):
            for f in fs:
                try:
                    b += os.path.getsize(os.path.join(d, f))
                    n += 1
                except OSError:
                    pass
        if n:
            out[sec] = (n, b)
    return out


def unknown_homes(cfg, home=None):
    """Folders in ~/.floktron that no section knows — they would not be in the copy."""
    top = os.path.join(home or os.path.expanduser("~"), ".floktron")
    import bases_backup
    known = {os.path.basename(os.path.normpath(h)) for h in homes(cfg).values()}
    known |= {n for n in BY_BASE if not os.path.exists(os.path.join(top, n, bases_backup.MAIN[n]))} | set(bases_backup.STAYS)
    try:
        return sorted(d for d in os.listdir(top) if os.path.isdir(os.path.join(top, d)) and d not in known and not d.startswith("."))
    except OSError:
        return []


def gaps(cfg, root, data, home=None):
    """→ list of section keys (or «~/.floktron/<name>») that are on, have files, and were not in the last copy.
    None when no copy was ever made here (the backup line says that)."""
    last = load(data)
    if not last.get("sections") and not last.get("at"):
        return None
    had = last.get("sections") or {}
    off = switched_off(cfg)
    out = [k for k, (n, _) in now_on_disk(cfg, root).items() if n and k not in off and not had.get(k)]
    out += [k for k in last.get("gone") or [] if k in SECTIONS and k not in off and k not in out]
    out += ["~/.floktron/" + d for d in unknown_homes(cfg, home)]
    return out


def text(cfg, root, data):
    t = NAMES[lang_of(cfg)]
    disk, off, last = now_on_disk(cfg, root), switched_off(cfg), load(data)
    had = last.get("sections") or {}
    where = homes(cfg)
    lines = [t["head"] + f" · {t['last']}: " + (last.get("at") or t["never"]), ""]
    for k in SECTIONS:
        n, b = disk.get(k, (0, 0))
        if not n and k not in had:
            continue
        place = where.get(k) or os.path.join(root, "data")
        mark = "⏸ " + t["off"] if k in off else ("✅ " + t["on"] if had.get(k) else "⚠️ " + t["on"] + " · " + t["never"])
        lines.append(f"{t[k]:38} {n:6} {t['files']:7} {b / 1e6:9.1f} MB   {mark}")
        lines.append(f"{'':38} {t['where']}: {place}")
    for d in unknown_homes(cfg):
        lines.append(f"⚠️ ~/.floktron/{d} — not in any section, not in the copy")
    lines += ["", "🔒 " + t["private"]]
    return "\n".join(lines)
