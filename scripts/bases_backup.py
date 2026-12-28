# -*- coding: utf-8 -*-
"""FLOKTRON · bases_backup.py — the bases that live outside the FLOKTRON folder go into the weekly backup (0.99.33).

The team chat (`~/.floktron/team_chat/chat.db`) and the objects (`~/.floktron/sites/sites.db`) keep their SQLite bases
outside the FLOKTRON folder on purpose — outside any folder a cloud app syncs. Before 0.99.33 `scripts/move.py` packed
only `data/`, so a broken disk took the chat and the objects with it. Now `move.py pack` / `backup` asks this module
for a consistent copy of each base and the files that belong to it:

    partners  partners.json as it is
    objects   sites.db as it is (SQLite's own online copy — a base in use is copied whole) + the passport files
    receipts  receipts.db as it is + the photos (1.1.35; before, receipts were in no archive)
    chat      chat.db WITHOUT private conversations and without any conversation with its own deletion time:
              they are meant to disappear, so the copy never carries them. The work conversations (team, crew, task)
              stay as they are on the day of the copy, with their files. Device notification addresses are left out.

A base that is off in config.yaml but has records on this disk goes in too. What cannot be copied is named in the list
of what was left out, and the copy is then not called complete (1.1.35).

The handover profile (a new manager) carries the objects only: the conversations and the receipts of people and the
partners are not handed over. A section switched off in config.yaml → move.sections (scripts/backup_map.py) is left out.
On `unpack` a base goes back to its place only when there is no base there yet; otherwise it waits in
data/move/last/bases/ and AFTER_MOVE.md says so. Nothing here deletes or changes a live base.
Standard library only.
"""
import hashlib
import json
import os
import sqlite3
import tempfile
import time

PRIVATE = "kind='dm' OR COALESCE(ttl, 0) > 0"       # private conversations and any with their own deletion time


# Every base outside the FLOKTRON folder: name in the archive → (module with enabled() and home(), its main file).
# A new base gets a line here and a section in backup_map.BY_BASE; tests/test_backup_whole.py fails while it has none.
BASES = {"sites": ("sites", "sites.db"), "team_chat": ("team_chat", "chat.db"),
         "receipts": ("receipts", "receipts.db"), "partners": ("partners", "partners.json")}
MAIN = {k: v[1] for k, v in BASES.items()}
PEOPLE = {"team_chat": "the conversations of people", "partners": "the partners", "receipts": "the receipts of people"}   # not in a handover
# What also lives in ~/.floktron or next to a base and is left on this computer on purpose.
STAYS = {"at_rest.json": "the state of the encryption of this disk", "gate_settings.json": "the confirmation settings in force on this computer",
         "push_key.json": "the key of notifications of this computer", "reader": "the working folder of the reader of photos"}
# By what a base is known again from one copy to the next: the time in a record never changes, and SQLite never gives the
# number of a deleted record of these tables to a new one. So deleting by hand or by age is not a loss, a base made anew is.
KNOWN_BY = {"sites": (("site", "created"), ("entry", "ts")), "team_chat": (("msg", "ts"),), "receipts": (("rlog", "ts"),)}
# The photos a base names: a named one that is not in the folder is lost (chat files go by age and are not checked here).
NAMED = {"sites": "SELECT fid FROM efile", "receipts": "SELECT fid FROM rc WHERE COALESCE(fid, '')<>''"}
MISS = "NOT IN THE COPY: "                           # a reason that begins so makes the whole copy incomplete (move.py says ⚠️, not ✅)


ANEW = "this is another base than in the last copy — made anew after a loss, or an older one put back; the records of before are only in the older archives (docs/MOVE.md)"


def _all(cfg):
    """(name, folder, switched on, error) of every base, also of a module that is off or does not load."""
    import importlib
    out = []
    for name, (mod, _) in BASES.items():
        try:
            m = importlib.import_module(mod)
            out.append((name, m.home(cfg), bool(m.enabled(cfg)), ""))
        except Exception as e:  # noqa: BLE001 — said aloud by collect(), the other bases are still copied
            out.append((name, "", False, type(e).__name__))
    return out


def _homes(cfg):
    """(name, folder) of each base that is switched on, or is off now but has its records on this disk."""
    return [(n, h) for n, h, on, err in _all(cfg) if h and (on or os.path.exists(os.path.join(h, MAIN[n])))]


def _copy(src, dst):
    """SQLite's online backup: a consistent copy of a base that may be in use right now."""
    a = sqlite3.connect("file:" + src.replace("?", "%3f").replace("#", "%23") + "?mode=ro", uri=True, timeout=10)
    b = sqlite3.connect(dst)
    try:
        a.backup(b)
    finally:
        a.close()
        b.close()


def _clean_chat(path):
    """Take private and disappearing conversations out of the COPY, and the device addresses. → kept file ids."""
    con = sqlite3.connect(path)
    try:
        con.execute("PRAGMA secure_delete=ON")
        gone = [r[0] for r in con.execute("SELECT id FROM conv WHERE kind='dm' OR COALESCE(ttl, 0) > 0")]   # = PRIVATE
        for cid in gone:
            msgs = [r[0] for r in con.execute("SELECT id FROM msg WHERE conv=?", (cid,))]
            for m in msgs:
                for tab in ("att", "react"):
                    con.execute(f"DELETE FROM {tab} WHERE msg=?", (m,))   # nosec B608 - fixed table names
                for tab in ("urgent", "question"):
                    con.execute(f"DELETE FROM {tab} WHERE msg=?", (m,))   # nosec B608 - fixed table names
            con.execute("DELETE FROM msg WHERE conv=?", (cid,))
            for tab in ("seen", "task", "dellog"):
                con.execute(f"DELETE FROM {tab} WHERE conv=?", (cid,))    # nosec B608 - fixed table names
            con.execute("DELETE FROM conv WHERE id=?", (cid,))
        con.execute("DELETE FROM push")
        keep = {r[0] for r in con.execute("SELECT fid FROM att")}
        con.commit()
        con.execute("VACUUM")
        return keep
    finally:
        con.close()


def mark(name, path):
    """By what the next copy knows this base again: per table the highest number ever given and the times of the first and the
    newest records; of the partners short digests of the links. No texts and no names."""
    if name == "partners":
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        ids = [str(x["id"]) for k in ("links", "views") for x in (st.get(k) or []) if x.get("id")]
        return {"links": sorted(hashlib.sha256(i.encode()).hexdigest()[:12] for i in ids)}
    con, out = sqlite3.connect(path), {}
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for tab, col in KNOWN_BY[name]:
            if not {tab, "sqlite_sequence"} <= have:
                continue                                     # an empty file, or a base with no such table: nothing to be known by
            top = con.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (tab,)).fetchone()
            rows = [r for way, n in (("DESC", 20), ("ASC", 5)) for r in con.execute(
                f"SELECT id, {col} FROM {tab} WHERE typeof({col}) IN ('real', 'integer') ORDER BY id {way} LIMIT {n}")]    # nosec B608 - fixed names above
            out[tab] = {"top": int(top[0]) if top else 0, "at": max([time.time()] + [t for _, t in rows]), "last": {str(i): t for i, t in rows}}
        return {"tabs": out}
    finally:
        con.close()


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def sane(m):
    """Is this a mark as mark() and marks_after() write it? A damaged one is not used."""
    if not isinstance(m, dict) or not all(k in ("tabs", "links", "lost", "lost_ok", "err", "err_ok", "state", "now") for k in m):
        return False
    tabs, links = m.get("tabs", {}), m.get("links", [])
    return (isinstance(tabs, dict) and all(
        isinstance(a, dict) and _num(a.get("top")) and _num(a.get("at")) and isinstance(a.get("last"), dict)
        and all(i.isdigit() and _num(t) for i, t in a["last"].items()) for a in tabs.values())
        and isinstance(links, list) and all(isinstance(x, str) for x in links)
        and all(_num(m.get(k, 0)) for k in ("lost", "lost_ok")) and ("now" not in m or sane(m["now"])))


def another(name, last, path):
    """Is the base at path another one than in the last copy: made anew after a loss, or an older one put back?
    Its own records are looked up by their numbers, however many were added since. And a number given before the last copy
    cannot belong to a record made after it."""
    if name == "partners":
        return bool(last.get("links")) and not set(last["links"]) & set(mark(name, path)["links"])
    con = sqlite3.connect(path)
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for tab, col in KNOWN_BY[name]:
            a = (last.get("tabs") or {}).get(tab)
            if not a or not a["top"]:
                continue
            if not {tab, "sqlite_sequence"} <= have:
                return True
            top = con.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (tab,)).fetchone()
            if not top or top[0] < a["top"]:
                return True
            for i, t in a["last"].items():
                r = con.execute(f"SELECT {col} FROM {tab} WHERE id=?", (int(i),)).fetchone()           # nosec B608 - fixed names above
                if r and r[0] != t:
                    return True
            if con.execute(f"SELECT 1 FROM {tab} WHERE id<=? AND {col}>? LIMIT 1", (a["top"], a["at"] + 3600)).fetchone():    # nosec B608 - fixed names above; an hour for a clock set right
                return True
        return False
    finally:
        con.close()


def _named(name, path):
    con = sqlite3.connect(path)
    try:
        return {r[0] for r in con.execute(NAMED[name]) if isinstance(r[0], str)}
    finally:
        con.close()


def compare(name, path, old, folder=None):
    """→ (the mark of this copy, [(what, why)] to be named). Never raises: a base that cannot be compared is still packed.
    old: the mark of the last copy (None: damaged, {}: there was none); folder: the photos, None when they are left out."""
    gaps, m = [], {}
    if old is None:
        gaps.append(("", "packed, but the note of the last copy (data/backup_map.json) is damaged: nothing to compare with this time"))
        old = {}
    try:
        m = mark(name, path)
        m["state"] = "ok"
        if another(name, old, path):
            m["state"] = "another"
            gaps.append(("", ANEW))
        if folder is not None and name in NAMED and "tabs" in m and m["tabs"]:
            m["lost"] = sum(not os.path.isfile(os.path.join(folder, f)) for f in _named(name, path))
            if m["lost"] > old.get("lost_ok", 0):
                gaps.append(("files/", f"photos named in the base and not in its folder: {m['lost']}"))
    except Exception as e:  # noqa: BLE001 — the comparison never costs the copy itself
        m = dict(m, state="err")
        if not old.get("err_ok"):
            gaps.append(("", f"packed as it is, but its records cannot be compared with the last copy ({type(e).__name__})"))
    if m["state"] == "err" and old.get("err_ok"):
        m["err_ok"] = True
    if old.get("lost_ok"):
        m["lost_ok"] = old["lost_ok"]
    return m, gaps


def collect(cfg, media=True, handover=False, off=(), plain=False, had=(), last=None, seen=None):
    """→ ({arcname: bytes}, [(arcname, why skipped)]). Arcnames: bases/<name>/<name>.db and bases/<name>/files/<fid>.
    plain (1.1.8, an archive with a password): records and files encrypted on this disk go in opened.
    had: sections the last copy held — a base of theirs that is gone now is a gap, not a new empty one.
    last: {name: mark()} of the last good copy; seen: a dict to put the marks of this one into. A base that is another one
    now goes into the archive as it is and is named as a gap: its old records are only in the older archives."""
    import at_rest
    files, skipped = {}, []
    seen = {} if seen is None else seen
    import backup_map
    for name, home, on, err in _all(cfg):
        if backup_map.BY_BASE[name] in off:
            skipped.append((f"bases/{name}/", "section left out (move.sections)"))
            continue
        if handover and name in PEOPLE:
            if err or on or os.path.exists(os.path.join(home, MAIN[name])):
                skipped.append((f"bases/{name}/", f"handover: {PEOPLE[name]} are not handed over"))
            continue
        if err:
            skipped.append((f"bases/{name}/", MISS + f"the module does not load here ({err})"))
            seen[name] = {"state": "unread"}
            continue
        db = os.path.join(home, MAIN[name])
        if not os.path.exists(db):
            if backup_map.BY_BASE[name] in had:
                skipped.append((f"bases/{name}/", MISS + "the last copy had this base and it is not in its place now"))
                seen[name] = {"state": "missing"}
            elif on:
                skipped.append((f"bases/{name}/", "switched on, no records yet"))
            continue
        old = last.get(name, {}) if isinstance(last, dict) else {} if last is None else None
        old = old if sane(old) else None
        if name == "partners":                               # one JSON file, written whole by partners.save
            try:
                with open(db, "rb") as f:
                    files[f"bases/{name}/{MAIN[name]}"] = f.read()
            except OSError as e:
                skipped.append((f"bases/{name}/", MISS + f"could not read the base ({type(e).__name__})"))
                seen[name] = {"state": "unread"}
                continue
            seen[name], g = compare(name, db, old)
            skipped += [(f"bases/{name}/{x}", MISS + w) for x, w in g]
            continue
        fdir = os.path.join(home, "files")
        with tempfile.TemporaryDirectory() as tmp:
            cp = os.path.join(tmp, "copy.db")
            try:
                _copy(db, cp)
                keep = _clean_chat(cp) if name == "team_chat" else None
                if plain:
                    at_rest.archive_base(cp, name)
                with open(cp, "rb") as f:
                    files[f"bases/{name}/{os.path.basename(db)}"] = f.read()
                seen[name], g = compare(name, cp, old, fdir if media and "photos" not in off else None)
                skipped += [(f"bases/{name}/{x}", MISS + w) for x, w in g]
            except at_rest.NoKey:
                skipped.append((f"bases/{name}/", MISS + "encrypted here and the data key is not found (docs/DATA_AT_REST.md)"))
                seen[name] = {"state": "unread"}
                continue
            except (sqlite3.Error, OSError) as e:
                skipped.append((f"bases/{name}/", MISS + f"could not copy the base ({type(e).__name__})"))
                seen[name] = {"state": "unread"}
                continue
        if not os.path.isdir(fdir):
            continue
        for fid in sorted(os.listdir(fdir)):
            p = os.path.join(fdir, fid)
            if not os.path.isfile(p):
                continue
            rel = f"bases/{name}/files/{fid}"
            if keep is not None and fid not in keep:
                continue                                     # a file of a private conversation — never packed
            if not media or "photos" in off:
                skipped.append((rel, "media left out (--no-media)"))
                continue
            try:
                with open(p, "rb") as f:
                    raw = f.read()
            except FileNotFoundError:
                continue                                     # deleted by its owner while the copy was being made
            except OSError as e:
                skipped.append((rel, MISS + f"could not read the file ({type(e).__name__})"))
                continue
            if plain:
                try:
                    raw = at_rest.archive_bytes(fid, raw)
                except at_rest.NoKey:
                    skipped.append((rel, MISS + "encrypted here and the data key is not found"))
                    continue
            files[rel] = raw
    return files, skipped


def plan(cfg):
    """{name: folder to restore into, or None when a base is already there (then the copy waits in data/move/last/)}"""
    out = {}
    for name, home, _, err in _all(cfg):
        if err:
            continue                                         # not in the plan: restore() keeps the copy in data/move/last/
        db = os.path.join(home, MAIN[name])
        out[name] = None if os.path.exists(db) else home
    return out


def safe_rel(rel):
    """bases/<name>/<its main file> or bases/<name>/files/<one name> (names: BASES) — nothing else from an archive."""
    parts = rel.split("/")
    if len(parts) < 3 or parts[0] != "bases" or parts[1] not in MAIN:
        return False
    if any(not p or p in (".", "..") or "\\" in p or ":" in p for p in parts):
        return False
    return (len(parts) == 3 and parts[2] == MAIN[parts[1]]) or (len(parts) == 4 and parts[2] == "files" and parts[1] != "partners")


def _writable(home):
    """Can the base go there? Tried once, by writing: a folder of the old computer (…dir in config.yaml) may be closed here."""
    try:
        for d in (home, os.path.join(home, "files")):
            os.makedirs(d, mode=0o700, exist_ok=True)
            fd, p = tempfile.mkstemp(dir=d)
            os.close(fd)
            os.remove(p)
        return True
    except OSError:
        return False


def _put(dest, b):
    os.makedirs(os.path.dirname(dest), mode=0o700, exist_ok=True)
    fd = os.open(dest + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(b)
    import durable
    durable.replace(dest + ".part", dest)
    return dest


def restore(rel, b, data, where):
    """Put one bases/… file back (where = plan(cfg)). → the path written. Never over a file that is already there.
    A folder that cannot be written is found out at the first file of its base: the whole base then waits in data/move/last/."""
    parts = rel.split("/")
    name = parts[1] if safe_rel(rel) else None
    tried = where.setdefault("", set())
    if where.get(name) and name not in tried:
        tried.add(name)
        if not _writable(where[name]):
            where[name] = None
    last = os.path.join(data, "move", "last", *parts)
    dest = os.path.join(where[name], *parts[2:]) if where.get(name) else last
    return _put(last if os.path.exists(dest) else dest, b)
