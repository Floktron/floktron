# -*- coding: utf-8 -*-
"""FLOKTRON · bases_backup.py — the bases that live outside the FLOKTRON folder go into the weekly backup (0.99.33).

The team chat (`~/.floktron/team_chat/chat.db`) and the objects (`~/.floktron/sites/sites.db`) keep their SQLite bases
outside the FLOKTRON folder on purpose — outside any folder a cloud app syncs. Before 0.99.33 `scripts/move.py` packed
only `data/`, so a broken disk took the chat and the objects with it. Now `move.py pack` / `backup` asks this module
for a consistent copy of each base and the files that belong to it:

    partners  partners.json as it is (when the partners module is on)
    objects   sites.db as it is (SQLite's own online copy — a base in use is copied whole) + the passport files
    chat      chat.db WITHOUT private conversations and without any conversation with its own deletion time:
              they are meant to disappear, so the copy never carries them. The work conversations (team, crew, task)
              stay as they are on the day of the copy, with their files. Device notification addresses are left out.

The handover profile (a new manager) carries the objects only: the conversations of people and the partners are not
handed over. A section switched off in config.yaml → move.sections (scripts/backup_map.py) is left out.
On `unpack` a base goes back to its place only when there is no base there yet; otherwise it waits in
data/move/last/bases/ and AFTER_MOVE.md says so. Nothing here deletes or changes a live base.
Standard library only.
"""
import os
import sqlite3
import tempfile

PRIVATE = "kind='dm' OR COALESCE(ttl, 0) > 0"       # private conversations and any with their own deletion time


def _homes(cfg):
    """(name, folder) of each base that is switched on in config.yaml."""
    out = []
    try:
        import sites
        if sites.enabled(cfg):
            out.append(("sites", sites.home(cfg)))
    except Exception:  # noqa: BLE001 — a module that cannot load is simply not packed
        pass
    try:
        import team_chat
        if team_chat.enabled(cfg):
            out.append(("team_chat", team_chat.home(cfg)))
    except Exception:  # noqa: BLE001
        pass
    try:
        import partners
        if partners.enabled(cfg):
            out.append(("partners", partners.home(cfg)))
    except Exception:  # noqa: BLE001
        pass
    return out


MAIN = {"sites": "sites.db", "team_chat": "chat.db", "partners": "partners.json"}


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


def collect(cfg, media=True, handover=False, off=(), plain=False):
    """→ ({arcname: bytes}, [(arcname, why skipped)]). Arcnames: bases/<name>/<name>.db and bases/<name>/files/<fid>.
    plain (1.1.8, an archive with a password): records and files encrypted on this disk go in opened."""
    import at_rest
    files, skipped = {}, []
    import backup_map
    for name, home in _homes(cfg):
        if backup_map.BY_BASE[name] in off:
            skipped.append((f"bases/{name}/", "section left out (move.sections)"))
            continue
        if handover and name in ("team_chat", "partners"):
            skipped.append((f"bases/{name}/", "handover: the conversations of people are not handed over"))
            continue
        db = os.path.join(home, MAIN[name])
        if not os.path.exists(db):
            continue
        if name == "partners":                               # one JSON file, written whole by partners.save
            with open(db, "rb") as f:
                files[f"bases/{name}/{MAIN[name]}"] = f.read()
            continue
        with tempfile.TemporaryDirectory() as tmp:
            cp = os.path.join(tmp, "copy.db")
            try:
                _copy(db, cp)
                keep = _clean_chat(cp) if name == "team_chat" else None
                if plain:
                    at_rest.archive_base(cp, name)
                with open(cp, "rb") as f:
                    files[f"bases/{name}/{os.path.basename(db)}"] = f.read()
            except at_rest.NoKey:
                skipped.append((f"bases/{name}/", "encrypted here and the data key is not found (docs/DATA_AT_REST.md)"))
                continue
            except (sqlite3.Error, OSError) as e:
                skipped.append((f"bases/{name}/", f"could not copy the base ({type(e).__name__})"))
                continue
        fdir = os.path.join(home, "files")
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
            with open(p, "rb") as f:
                raw = f.read()
            if plain:
                try:
                    raw = at_rest.archive_bytes(fid, raw)
                except at_rest.NoKey:
                    skipped.append((rel, "encrypted here and the data key is not found"))
                    continue
            files[rel] = raw
    return files, skipped


def plan(cfg):
    """{name: folder to restore into, or None when a base is already there (then the copy waits in data/move/last/)}"""
    out = {}
    for name, home in _homes(cfg):
        db = os.path.join(home, MAIN[name])
        out[name] = None if os.path.exists(db) else home
    return out


def safe_rel(rel):
    """bases/<sites|team_chat>/<sites.db|chat.db> or bases/<…>/files/<one name> — nothing else from an archive."""
    parts = rel.split("/")
    if len(parts) < 3 or parts[0] != "bases" or parts[1] not in MAIN:
        return False
    if any(not p or p in (".", "..") or "\\" in p or ":" in p for p in parts):
        return False
    return (len(parts) == 3 and parts[2] == MAIN[parts[1]]) or (len(parts) == 4 and parts[2] == "files" and parts[1] != "partners")


def restore(rel, b, data, where):
    """Put one bases/… file back (where = plan(cfg)). → the path written. Never over a file that is already there."""
    parts = rel.split("/")
    home = where.get(parts[1]) if safe_rel(rel) else None
    dest = os.path.join(home, *parts[2:]) if home else os.path.join(data, "move", "last", *parts)
    if os.path.exists(dest):
        dest = os.path.join(data, "move", "last", *parts)
    os.makedirs(os.path.dirname(dest), mode=0o700, exist_ok=True)
    fd = os.open(dest + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(b)
    import durable
    durable.replace(dest + ".part", dest)
    return dest
