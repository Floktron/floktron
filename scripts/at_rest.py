# -*- coding: utf-8 -*-
"""FLOKTRON · at_rest.py — the team's data is kept on disk encrypted (1.1.8).

What is encrypted: the text of team chat messages and the chat's files; receipts (the note, the history, what was read
from the photo) and their photos; site records (the text, the person's own words, the change history, the notes of
deadlines) and their files; the lines of worktime.jsonl, place_checks.jsonl and week.jsonl (hours and places).

How: AES-256-GCM (package `cryptography`), one key of 32 random bytes per company. A new key is made on the first start
and kept in the system store (scripts/secret_store.py: macOS Keychain, Windows Credential Manager, Linux Secret Service),
never in config.yaml, logs, backups or git. A server without a desktop gives the key as a file that only root can read,
handed to the service by systemd (`LoadCredential=floktron-data-key:/etc/floktron/data.key`) — docs/DATA_AT_REST.md.

    text    "enc1:" + key id (8 hex) + ":" + base64url(nonce 12 | ciphertext | tag 16)
    line    the same text form, one per line of a .jsonl file
    file    b"FKT1" + key id (4 bytes) + nonce 12 + ciphertext | tag 16

Reading understands both the encrypted and the old plain form, so the change needs no stop: what is written is always
encrypted (SQLite triggers on the connection, the write helpers below), and `convert` turns the old plain records into
the encrypted form once — checking every record before it replaces it. A record that cannot be opened (another key, a
damaged file) reads as LOCKED; nothing is created over it.

What it does not do: it does not protect a computer that is switched on and signed in — anyone who uses the computer's
account, or the FLOKTRON pages, sees the data as before. Full-disk encryption (FileVault, BitLocker, LUKS) is still the
first layer; this one keeps the data closed in copies of the folder, backups of a rented server and a disk taken out.

    python3 scripts/at_rest.py status            # on / off, where the key is, how much is still plain
    python3 scripts/at_rest.py convert           # turn old plain records into the encrypted form (also runs on start)
    python3 scripts/at_rest.py decrypt           # back to plain text (before going back to a version older than 1.1.8)
    python3 scripts/at_rest.py new-key --file /etc/floktron/data.key   # a key file for a server (written 0600, not shown)
"""
import base64
import contextlib
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import sys
import threading
import time

import durable

VERSION = "1.0"
SERVICE = "FLOKTRON_DATA_KEY"           # name in the system store and of the environment variable
CRED = "floktron-data-key"              # name of the systemd credential
PFX = "enc1:"
FMAGIC = b"FKT1"
AAD_T = b"floktron-at-rest-t1"
AAD_F = b"floktron-at-rest-f1"
LOCKED = "🔒"
COPY = ".before_at_rest_"               # the folder with the copy of a base made before its first conversion
TIDY = 1                                # PRAGMA user_version of a base written anew once by _db_pass
TTL = 300                               # the key is read again from the store at most every 5 minutes
STATE = "at_rest.json"                  # key id (not the key), off, conversions done — in ~/.floktron
_L = threading.RLock()
_K = {"key": None, "kid": None, "at": 0.0, "aes": None, "state": None}

# what each base keeps encrypted: table → columns (TEXT columns only; ids, dates, amounts and states stay plain — the
# pages sort and count by them)
CHAT = {"msg": ("text",)}
RECEIPTS = {"rc": ("note",), "rlog": ("text",), "photo": ("data",)}
SITES = {"entry": ("text", "tag_txt"), "ever": ("data",), "due": ("note", "what_txt")}

# what does not change in a record once it is written: by this a copy of a base is told from a copy of another one with
# the same numbers (a table that is not here is never taken as checked; a photo reading belongs to its receipt)
FIXED = {"msg": ("uid", "ts"), "rc": ("who", "place", "amount"), "rlog": ("rc", "ts", "by"), "photo": (),
         "entry": ("site", "ts", "by_pid"), "site": ("team", "created"), "ever": ("entry", "ts", "by"), "due": ("site", "ts", "by")}


class NoKey(Exception):
    """The data is encrypted with a key that is not here: nothing is written in plain text over it."""


# ---------------------------------------------------------------- where the state lives
def state_dir():
    d = os.environ.get("FLOKTRON_AT_REST_DIR") or os.path.join(os.path.expanduser("~"), ".floktron")
    return os.path.expanduser(d)


def _state_path():
    return os.path.join(state_dir(), STATE)


def _state():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(d):
    os.makedirs(state_dir(), mode=0o700, exist_ok=True)
    p = _state_path()
    tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    durable.replace(tmp, p)


@contextlib.contextmanager
def _lock(name="at_rest.lock", wait=30):
    """One process at a time makes the key or converts (a folder as the lock: atomic on every system)."""
    os.makedirs(state_dir(), mode=0o700, exist_ok=True)
    p = os.path.join(state_dir(), name)
    end = time.time() + wait
    while True:
        try:
            os.mkdir(p, 0o700)
            break
        except FileExistsError:
            try:
                if time.time() - os.stat(p).st_mtime > 600:      # left by a process that died
                    os.rmdir(p)
                    continue
            except OSError:
                pass
            if time.time() > end:
                raise TimeoutError("another FLOKTRON process holds the data key lock")
            time.sleep(0.1)
    try:
        yield
    finally:
        try:
            os.rmdir(p)
        except OSError:
            pass


# ---------------------------------------------------------------- the key
def lib():
    """True when the package `cryptography` is installed."""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 — not installed, or no wheel for this computer
        return False


def kid_of(k):
    return hashlib.sha256(b"floktron-kid" + k).hexdigest()[:8]


def _parse_key(s):
    try:
        k = bytes.fromhex(str(s or "").strip())
    except ValueError:
        return None
    return k if len(k) == 32 else None


def _cred_file():
    d = os.environ.get("CREDENTIALS_DIRECTORY")
    return os.path.join(d, CRED) if d else ""


def _read_key():
    """→ (key bytes, where) or (None, ""). Environment, a systemd credential, then the system store."""
    if os.environ.get(SERVICE, "").strip():
        return _parse_key(os.environ[SERVICE]), "environment variable " + SERVICE
    cf = _cred_file()
    if cf and os.path.isfile(cf):
        try:
            with open(cf, encoding="utf-8") as f:
                return _parse_key(f.read()), "systemd credential " + CRED
        except OSError:
            return None, ""
    import secret_store
    v = secret_store.get(SERVICE)
    return (_parse_key(v), secret_store.where(SERVICE) or "system store") if v else (None, "")


def _make_key():
    """A new key into the system store — only when no data was ever encrypted here. → key or None (no store)."""
    import secret_store
    k = secrets.token_bytes(32)
    if secret_store.put(SERVICE, k.hex()):
        return None
    got, _ = _read_key()
    return got


def state():
    """'on' · 'off' (switched off by `decrypt`) · 'no_lib' (no package cryptography) · 'no_store' (no place for a key)
    · 'lost' (data is encrypted, the key is not here)."""
    st = _state()
    if st.get("off"):
        return "off"
    if not lib():
        return "lost" if st.get("kid") else "no_lib"
    try:
        _key()
        return "on"
    except NoKey:
        return "lost"
    except _NoStore:
        return "no_store"


class _NoStore(Exception):
    pass


def _key():
    """→ (key, kid). Made once, kept in the system store; read again every TTL seconds."""
    with _L:
        now = time.time()
        if _K["key"] and now - _K["at"] < TTL:
            return _K["key"], _K["kid"]
        k, _ = _read_key()
        st = _state()
        if k is None and _K["key"] and st.get("kid") == _K["kid"]:
            _K["at"] = now - TTL + 60                 # the store did not answer this time: the checked key stays, asked again in a minute
            return _K["key"], _K["kid"]
        if k is None or not st.get("kid"):
            with _lock():
                st = _state()
                k, _ = _read_key()
                if k is None and st.get("kid"):
                    raise NoKey("the data key is not in the system store")
                if k is None:
                    k = _make_key()
                    if k is None:
                        raise _NoStore()
                if not st.get("kid"):                 # the first key here (made now, or given by the environment / systemd)
                    st["kid"] = kid_of(k)
                    st.setdefault("since", time.strftime("%Y-%m-%d %H:%M"))
                    _save_state(st)
        kid = kid_of(k)
        if st.get("kid") and st["kid"] != kid:
            raise NoKey("the key in the system store is not the one the data was encrypted with")
        if _K["kid"] != kid:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            _K["aes"] = AESGCM(k)
        _K.update(key=k, kid=kid, at=now)
        return k, kid


def forget():
    """Drop the key from this process's memory (tests, after `decrypt`)."""
    with _L:
        _K.update(key=None, kid=None, at=0.0, aes=None)


def on():
    """True when new records are written encrypted here."""
    try:
        return state() == "on"
    except Exception:  # noqa: BLE001
        return False


def _aes_for(kid):
    """The cipher for a key id, or None (another key)."""
    try:
        _key()
    except (NoKey, _NoStore, ImportError):
        return None
    return _K["aes"] if kid == _K["kid"] else None


# ---------------------------------------------------------------- text
def is_enc(v):
    return isinstance(v, str) and v.startswith(PFX)


def enc(t):
    """Text → the encrypted form. None stays None. Raises NoKey when encryption is on but the key is gone."""
    if t is None:
        return None
    _, kid = _key()
    n = secrets.token_bytes(12)
    ct = _K["aes"].encrypt(n, str(t).encode("utf-8"), AAD_T)
    return PFX + kid + ":" + base64.urlsafe_b64encode(n + ct).decode("ascii").rstrip("=")


def _open_text(v):
    p = v[len(PFX):].split(":", 1)
    if len(p) != 2 or len(p[0]) != 8:
        return None
    aes = _aes_for(p[0])
    if aes is None:
        return None
    try:
        raw = base64.urlsafe_b64decode(p[1] + "=" * (-len(p[1]) % 4))
        if len(raw) < 28:
            return None
        return aes.decrypt(raw[:12], raw[12:], AAD_T).decode("utf-8")
    except Exception:  # noqa: BLE001 — damaged or not ours
        return None


def dec(v):
    """The encrypted form → text; plain text (old records) as it is; cannot be opened → LOCKED."""
    if not is_enc(v):
        return v
    p = _open_text(v)
    return LOCKED if p is None else p


def ok(v):
    """True when v is our encrypted form and opens with the current key."""
    return is_enc(v) and _open_text(v) is not None


def need(v):
    """1 when a stored value has to be encrypted (plain text); 0 for NULL, non-text and the encrypted form."""
    if v is None or not isinstance(v, str):
        return 0
    return 0 if ok(v) else 1


# ---------------------------------------------------------------- lines of a .jsonl file
def line_out(obj_json):
    """A JSON line as it goes to the file (without the newline): encrypted when encryption is on. Without the key the
    line is written as it is (an hour mark is not lost) and encrypted at the next start with the key."""
    return enc(obj_json) if on() else obj_json


def line_in(line):
    """A line from the file → the JSON text (or None when it cannot be opened)."""
    line = line.strip()
    if not is_enc(line):
        return line
    p = _open_text(line)
    return p


# ---------------------------------------------------------------- files
def fenc(b):
    _, kid = _key()
    n = secrets.token_bytes(12)
    return FMAGIC + bytes.fromhex(kid) + n + _K["aes"].encrypt(n, bytes(b), AAD_F)


def fdec(b):
    """The file's bytes → the content; an old plain file as it is; cannot be opened → None."""
    b = bytes(b)
    if b[:4] != FMAGIC:
        return b
    aes = _aes_for(b[4:8].hex())
    if aes is None or len(b) < 36:
        return None
    try:
        return aes.decrypt(b[8:20], b[20:], AAD_F)
    except Exception:  # noqa: BLE001
        return None


def fok(b):
    return bytes(b[:4]) == FMAGIC and fdec(b) is not None


def write_new(path, data):
    """A new file (O_EXCL, 0600), encrypted when encryption is on. → bytes written."""
    st = state()
    if st == "lost":
        raise NoKey("the data key is not here: the file is not saved")
    blob = fenc(data) if st == "on" else bytes(data)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(blob)
    return len(blob)


def read_file(path):
    """The content of a file written by write_new (or an old plain one). None — cannot be opened here."""
    with open(path, "rb") as f:
        return fdec(f.read())


@contextlib.contextmanager
def plain_copy(path, folder):
    """A plain copy of a file for a program that needs a path (reading a receipt photo): in `folder` (0700), removed
    at the end. A plain file is given as it is."""
    with open(path, "rb") as f:
        head = f.read(4)
    if head != FMAGIC:
        yield path
        return
    data = read_file(path)
    if data is None:
        yield None
        return
    os.makedirs(folder, mode=0o700, exist_ok=True)
    ext = os.path.splitext(path)[1]
    tmp = os.path.join(folder, "open_" + secrets.token_hex(8) + ext)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        yield tmp
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


# ---------------------------------------------------------------- SQLite
def _row(cur, row):
    if any(is_enc(v) for v in row):
        row = tuple(dec(v) if is_enc(v) else v for v in row)
    return sqlite3.Row(cur, row)


def _need_sql(v):
    try:
        return need(v)
    except Exception:  # noqa: BLE001
        return 0


def _enc_sql(v):
    return enc(v)                    # NoKey raises: the write fails instead of storing plain text over encrypted data


def attach(con, spec):
    """A connection to a base: reading opens the encrypted values of any column; writing the columns of `spec`
    ({table: (columns)}) stores only the encrypted form (TEMP triggers of this connection)."""
    con.row_factory = _row
    con.execute("PRAGMA secure_delete=ON")                      # every base opened here clears the space it frees
    st = state()
    if st not in ("on", "lost"):
        return con
    con.create_function("at_rest_need", 1, _need_sql)
    con.create_function("at_rest_enc", 1, _enc_sql)
    have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    sql = []
    for tab, cols in spec.items():
        if tab not in have:
            continue
        tc = {r[1] for r in con.execute(f"PRAGMA table_info({tab})")}       # nosec B608 — table names from the fixed specs above
        pk = "rowid"
        for c in cols:
            if c not in tc:
                continue
            for ev, on_ in (("i", f"AFTER INSERT ON main.{tab}"), ("u", f"AFTER UPDATE OF {c} ON main.{tab}")):
                sql.append(f"CREATE TEMP TRIGGER IF NOT EXISTS at_rest_{tab}_{c}_{ev} {on_} WHEN at_rest_need(NEW.{c}) BEGIN "   # nosec B608 — table and column names from the fixed specs above
                           f"UPDATE {tab} SET {c}=at_rest_enc(NEW.{c}) WHERE {pk}=NEW.{pk}; END;")
    if sql:
        con.executescript("\n".join(sql))
    return con


def _count(con, spec):
    """(plain, encrypted, locked) values of the spec's columns."""
    o = e = z = 0
    have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for tab, cols in spec.items():
        if tab not in have:
            continue
        tc = {r[1] for r in con.execute(f"PRAGMA table_info({tab})")}       # nosec B608 — fixed names
        for c in cols:
            if c not in tc:
                continue
            for (v,) in con.execute(f"SELECT {c} FROM {tab} WHERE {c} IS NOT NULL"):   # nosec B608 — fixed names
                if not isinstance(v, str):
                    continue
                if not is_enc(v):
                    o += 1
                elif _open_text(v) is not None:
                    e += 1
                else:
                    z += 1
    return o, e, z


def _db_pass(path, spec, to_plain=False):
    """Encrypt (or open) every value of the spec's columns in one transaction, check every one before COMMIT.
    → number of values changed. Any mismatch → ROLLBACK and an exception: the base stays as it was."""
    con = sqlite3.connect(path, timeout=30, isolation_level=None)
    n = 0
    try:
        con.execute("PRAGMA secure_delete=ON")
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        con.execute("BEGIN IMMEDIATE")
        try:
            for tab, cols in spec.items():
                if tab not in have:
                    continue
                tc = {r[1] for r in con.execute(f"PRAGMA table_info({tab})")}   # nosec B608 — fixed names
                for c in cols:
                    if c not in tc:
                        continue
                    rows = con.execute(f"SELECT rowid, {c} FROM {tab} WHERE {c} IS NOT NULL").fetchall()   # nosec B608
                    want = {}
                    for rid, v in rows:
                        if not isinstance(v, str):
                            continue
                        if to_plain:
                            if not is_enc(v):
                                continue
                            p = _open_text(v)
                            if p is None:
                                raise NoKey(f"{os.path.basename(path)}: a record cannot be opened with this key")
                            want[rid] = (p, p)
                        else:
                            if is_enc(v) and _open_text(v) is not None:
                                continue
                            if is_enc(v):
                                continue                       # another key: never touched
                            want[rid] = (enc(v), v)
                    for rid, (new, _) in want.items():
                        con.execute(f"UPDATE {tab} SET {c}=? WHERE rowid=?", (new, rid))   # nosec B608 — fixed names
                    for rid, (_, orig) in want.items():           # check before COMMIT: every value opens to the original
                        (got,) = con.execute(f"SELECT {c} FROM {tab} WHERE rowid=?", (rid,)).fetchone()   # nosec B608
                        if (got if to_plain else _open_text(got)) != orig:
                            raise ValueError(f"{os.path.basename(path)}: check failed at {tab}.{c} — nothing changed")
                    n += len(want)
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        if n:
            con.execute("VACUUM")                                  # the old plain pages do not stay in the file
        if not to_plain and con.execute("PRAGMA user_version").fetchone()[0] < TIDY:       # once per base, also an older one put back
            try:
                if not n:
                    con.execute("VACUUM")
                con.execute(f"PRAGMA user_version={TIDY}")
            except sqlite3.OperationalError:                       # the base is busy: the next start does it
                pass
    finally:
        con.close()
    return n


def _put(fp, blob):
    tmp = fp + ".at_rest_tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    durable.replace(tmp, fp)


def _files_pass(folder, to_plain=False):
    """Every file of a folder (not links, not sub-folders) → encrypted (or plain), checked before it replaces the file."""
    n = 0
    if not folder or not os.path.isdir(folder):
        return 0
    for name in sorted(os.listdir(folder)):
        fp = os.path.join(folder, name)
        if name.endswith(".at_rest_tmp") or os.path.islink(fp) or not os.path.isfile(fp):
            continue
        with open(fp, "rb") as f:
            if (f.read(4) == FMAGIC) != bool(to_plain):
                continue                                           # already in the wanted form: not read whole
            f.seek(0)
            b = f.read()
        if to_plain:
            p = fdec(b)
            if p is None:
                raise NoKey(f"{name}: a file cannot be opened with this key")
            _put(fp, p)
        else:
            blob = fenc(b)
            if fdec(blob) != b:
                raise ValueError(f"{name}: check failed — the file was left as it was")
            _put(fp, blob)
        n += 1
    return n


def _lines_pass(path, to_plain=False):
    """Every line of a .jsonl file → encrypted (or plain). Lines added meanwhile by another process are kept: the file
    is replaced only when it did not grow while it was being converted (else the pass runs again)."""
    if not path or not os.path.isfile(path):
        return 0
    for _ in range(20):
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            raw = f.read(size)
        out, n = [], 0
        for line in raw.decode("utf-8", "replace").splitlines():
            if not line.strip():
                continue
            if to_plain:
                if is_enc(line.strip()):
                    p = _open_text(line.strip())
                    if p is None:
                        raise NoKey(f"{os.path.basename(path)}: a line cannot be opened with this key")
                    out.append(p)
                    n += 1
                else:
                    out.append(line)
            else:
                if is_enc(line.strip()):
                    out.append(line.strip())
                else:
                    e = enc(line)
                    if _open_text(e) != line:
                        raise ValueError(f"{os.path.basename(path)}: check failed — the file was left as it was")
                    out.append(e)
                    n += 1
        if not n:
            return 0
        if os.path.getsize(path) != size:
            continue
        _put(path, ("\n".join(out) + "\n").encode("utf-8"))
        return n
    raise TimeoutError(f"{os.path.basename(path)} kept growing — try again")


# ---------------------------------------------------------------- the company's data: where it is
def targets(cfg, root=None):
    """[(kind, path, spec)] of what this installation keeps: kind db / files / lines."""
    out = []
    try:
        import team_chat
        h = team_chat.home(cfg)
        out += [("db", os.path.join(h, "chat.db"), CHAT), ("files", team_chat.files_dir(cfg), None)]
    except Exception:  # noqa: BLE001
        pass
    try:
        import receipts
        h = receipts.home(cfg)
        out += [("db", os.path.join(h, "receipts.db"), RECEIPTS), ("files", receipts.files_dir(cfg), None)]
    except Exception:  # noqa: BLE001
        pass
    try:
        import sites
        h = sites.home(cfg)
        out += [("db", os.path.join(h, "sites.db"), SITES), ("files", sites.files_dir(cfg), None)]
    except Exception:  # noqa: BLE001
        pass
    try:
        import worktime
        import place_check
        log = worktime.events_path(cfg)
        out += [("lines", log, None), ("lines", os.path.join(os.path.dirname(os.path.abspath(log)), place_check.FILE), None)]
    except Exception:  # noqa: BLE001
        pass
    try:
        import week
        out.append(("lines", week.log_path(cfg), None))
    except Exception:  # noqa: BLE001
        pass
    seen, uniq = set(), []
    for k, p, s in out:
        if p and p not in seen:
            seen.add(p)
            uniq.append((k, p, s))
    return uniq


def _uri(p):
    return "file:" + p.replace("?", "%3f").replace("#", "%23") + "?mode=ro"


def _settle(p):
    """A write to the base was cut off (power, a killed process): SQLite puts the base back by its journal, and only a
    connection that may write can do it — a read-only one just fails."""
    if os.path.exists(p + "-journal"):
        con = sqlite3.connect(p, timeout=30)
        try:
            con.execute("SELECT count(*) FROM sqlite_master").fetchone()
        finally:
            con.close()


def _copies(p):
    """Folders with a copy of this base made before a conversion that did not come to its end."""
    d = os.path.dirname(p)
    try:
        return [os.path.join(d, n) for n in sorted(os.listdir(d)) if n.startswith(COPY) and os.path.isdir(os.path.join(d, n))
                and not os.path.islink(os.path.join(d, n))]
    except OSError:
        return []


def _holds_all(p, copy, spec):
    """The base opens whole, every value in it opens and is encrypted, and every record of the copy is in it: the
    same number and the same fields that never change (FIXED)."""
    a = sqlite3.connect(_uri(p), uri=True, timeout=10)
    b = sqlite3.connect(_uri(copy), uri=True, timeout=10)
    try:
        if any(c.execute("PRAGMA integrity_check").fetchone()[0] != "ok" for c in (a, b)):
            return False
        o, _, z = _count(a, spec)
        if o or z:
            return False
        names = "SELECT name FROM sqlite_master WHERE type='table'"
        ta, tb = {x[0] for x in a.execute(names)}, {x[0] for x in b.execute(names)}
        if not tb & set(spec):
            return False
        for tab in tb & set(spec):
            if tab not in ta or tab not in FIXED:
                return False
            if any(set(FIXED[tab]) - {x[1] for x in c.execute(f"PRAGMA table_info({tab})")} for c in (a, b)):   # nosec B608 — fixed names
                return False
            cols = ", ".join(["rowid"] + [f'"{x}"' for x in FIXED[tab]])
            here, there = ({tuple(x) for x in c.execute(f"SELECT {cols} FROM {tab}")} for c in (a, b))          # nosec B608 — fixed names
            if there - here:
                return False
        return True
    finally:
        a.close()
        b.close()


def _drop_copies(tg):
    """Remove the copies left by an unfinished conversion — only when the base is checked against them (_holds_all).
    In any doubt nothing is removed: `status` shows how many copies are left. → removed."""
    n = 0
    for kind, p, spec in tg:
        if kind != "db" or not os.path.isfile(p):
            continue
        for d in _copies(p):
            c = os.path.join(d, os.path.basename(p))
            try:
                if os.listdir(d) != [os.path.basename(p)] or not _holds_all(p, c, spec):
                    continue
                shutil.rmtree(d)
                n += 1
            except (OSError, sqlite3.Error):
                continue
    return n


def _backup(tg, stamp):
    """A copy of every base before its first conversion — in the base's folder, 0700; removed after a checked pass."""
    made = []
    for kind, p, _ in tg:
        if kind != "db" or not os.path.isfile(p):
            continue
        d = os.path.join(os.path.dirname(p), COPY + stamp)
        os.makedirs(d, mode=0o700, exist_ok=True)
        dst = os.path.join(d, os.path.basename(p))
        a = sqlite3.connect("file:" + p.replace("?", "%3f").replace("#", "%23") + "?mode=ro", uri=True, timeout=10)
        b = sqlite3.connect(dst)
        try:
            a.backup(b)
        finally:
            a.close()
            b.close()
        os.chmod(dst, 0o600)
        made.append(d)
    return made


def convert(cfg, root=None, to_plain=False, log=print):
    """Bring every base, folder of files and .jsonl file to the encrypted form (or back, to_plain). Safe to call on
    every start: a second call changes nothing. → {path: changed} ; raises on a failed check (nothing replaced there)."""
    if not to_plain and not on():
        return {}
    tg = targets(cfg, root)
    done = {}
    with _lock("at_rest.convert"):
        stamp = time.strftime("%Y%m%d_%H%M%S_") + secrets.token_hex(3)      # never the folder of an earlier copy
        need_any = False
        for kind, p, spec in tg:
            if kind == "db" and os.path.isfile(p):
                _settle(p)
                con = sqlite3.connect("file:" + p.replace("?", "%3f").replace("#", "%23") + "?mode=ro", uri=True, timeout=10)
                try:
                    o, e, _ = _count(con, spec)
                finally:
                    con.close()
                if (e if to_plain else o):
                    need_any = True
        kept = _backup(tg, stamp) if need_any else []
        for kind, p, spec in tg:
            if kind == "db" and os.path.isfile(p):
                done[p] = _db_pass(p, spec, to_plain)
            elif kind == "files":
                done[p] = _files_pass(p, to_plain)
            elif kind == "lines":
                done[p] = _lines_pass(p, to_plain)
        for d in kept:                                   # every pass checked itself: the plain copy is not kept
            shutil.rmtree(d, ignore_errors=True)
        if not to_plain:
            _drop_copies(tg)
    n = sum(done.values())
    if n and log:
        log(f"at_rest: {'opened' if to_plain else 'encrypted'} {n} records and files")
    return done


def status(cfg, root=None):
    """{state, where, plain, encrypted, locked, copies} — numbers only."""
    st = state()
    _, where = _read_key() if st in ("on", "lost") else (None, "")
    o = e = z = left = 0
    for kind, p, spec in targets(cfg, root):
        if kind == "db" and os.path.isfile(p):
            _settle(p)
            left += len(_copies(p))
            con = sqlite3.connect("file:" + p.replace("?", "%3f").replace("#", "%23") + "?mode=ro", uri=True, timeout=10)
            try:
                a, b, c = _count(con, spec)
            finally:
                con.close()
            o, e, z = o + a, e + b, z + c
        elif kind == "files" and os.path.isdir(p):
            for name in os.listdir(p):
                fp = os.path.join(p, name)
                if not os.path.isfile(fp) or os.path.islink(fp):
                    continue
                with open(fp, "rb") as f:
                    h = f.read(8)
                if h[:4] != FMAGIC:
                    o += 1
                elif _aes_for(h[4:8].hex()):
                    e += 1
                else:
                    z += 1
        elif kind == "lines" and os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    if not is_enc(line):
                        o += 1
                    elif _open_text(line) is not None:
                        e += 1
                    else:
                        z += 1
    return {"state": st, "where": where, "plain": o, "encrypted": e, "locked": z, "copies": left}


def start(cfg, root=None):
    """Called when FLOKTRON starts (run.py, the channels page): converts what is still plain. Never raises."""
    try:
        if on():
            convert(cfg, root, log=lambda s: print(s, file=sys.stderr))
    except Exception as e:  # noqa: BLE001 — the start never falls because of it; status shows it
        print(f"at_rest: conversion stopped — {type(e).__name__}: {e}", file=sys.stderr)


def health(cfg, lang="en"):
    """One line for the dashboard, or None when all is well (or the person switched it off)."""
    st = state()
    T = {
        "en": {"no_lib": "Data on disk is not encrypted: the package «cryptography» is not installed on this computer "
                         "(pip install -r requirements.txt). Turn on full-disk encryption (FileVault / BitLocker).",
               "no_store": "Data on disk is not encrypted: no place for the key on this computer — on a server see "
                           "docs/DATA_AT_REST.md (a key file for systemd).",
               "lost": "The data key is not found: encrypted records show as 🔒; new messages, receipts and site records are not saved, hours "
                       "are written in plain text until the key is back. Put the key back (docs/DATA_AT_REST.md → The key)."},
        "ru": {"no_lib": "Данные на диске не зашифрованы: на этом компьютере не установлен пакет «cryptography» "
                         "(pip install -r requirements.txt). Включите шифрование диска (FileVault / BitLocker).",
               "no_store": "Данные на диске не зашифрованы: на этом компьютере нет места для ключа — для сервера см. "
                           "docs/DATA_AT_REST.md (файл ключа для systemd).",
               "lost": "Ключ данных не найден: зашифрованные записи показаны как 🔒; новые сообщения, чеки и записи объектов не "
                       "сохраняются, часы пишутся открытым текстом, пока ключ не вернётся. Верните ключ (docs/DATA_AT_REST.md → Ключ)."},
        "lv": {"no_lib": "Dati diskā nav šifrēti: šajā datorā nav instalēta pakotne «cryptography» "
                         "(pip install -r requirements.txt). Ieslēdziet diska šifrēšanu (FileVault / BitLocker).",
               "no_store": "Dati diskā nav šifrēti: šajā datorā nav vietas atslēgai — serverim skatiet "
                           "docs/DATA_AT_REST.md (atslēgas fails systemd).",
               "lost": "Datu atslēga nav atrasta: šifrētie ieraksti redzami kā 🔒; jauni ziņojumi, čeki un objektu ieraksti netiek "
                       "saglabāti, stundas tiek rakstītas atklātā tekstā, līdz atslēga atgriežas. Atjaunojiet atslēgu (docs/DATA_AT_REST.md → Atslēga)."},
    }
    if st in ("on", "off"):
        return None
    return (T.get(lang) or T["en"])[st]


# ---------------------------------------------------------------- a move / backup archive
def archive_bytes(name, raw):
    """A file of data/ as it goes into a password-protected archive (scripts/move.py): opened, so the archive is read
    with its password alone, on any computer. Raises NoKey when it cannot be opened here."""
    raw = bytes(raw)
    if raw[:4] == FMAGIC:
        p = fdec(raw)
        if p is None:
            raise NoKey(f"{os.path.basename(name)}: cannot be opened with this key")
        return p
    if not name.lower().endswith(".jsonl") or PFX.encode() not in raw:
        return raw
    out = []
    for line in raw.decode("utf-8", "replace").splitlines():
        if is_enc(line.strip()):
            line = _open_text(line.strip())
            if line is None:
                raise NoKey(f"{os.path.basename(name)}: a line cannot be opened with this key")
        out.append(line)
    return ("\n".join(out) + "\n").encode("utf-8")


def archive_base(path, name):
    """A COPY of a base for a password-protected archive: every value opened. Raises NoKey when one cannot be."""
    spec = {"team_chat": CHAT, "sites": SITES, "receipts": RECEIPTS}.get(name)
    if spec:
        _db_pass(path, spec, to_plain=True)


# ---------------------------------------------------------------- command line
def _new_key_file(path):
    if os.path.exists(path):
        return f"{path} already exists — nothing changed"
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(secrets.token_bytes(32).hex() + "\n")
    return ""


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["new-key"]:
        if len(a) == 3 and a[1] == "--file":
            err = _new_key_file(a[2])
            print(f"✅ key file written (0600): {a[2]}" if not err else f"⚠️ {err}")
            return 0 if not err else 1
        print("usage: at_rest.py new-key --file /etc/floktron/data.key")
        return 2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import channels as C
    cfg = C.load_cfg(a[a.index("--config") + 1] if "--config" in a else None)
    a = [x for i, x in enumerate(a) if x != "--config" and (i == 0 or a[i - 1] != "--config")]
    if a[:1] == ["status"] or not a:
        s = status(cfg)
        print(f"state: {s['state']}" + (f" · key: {s['where']}" if s["where"] else ""))
        print(f"plain: {s['plain']} · encrypted: {s['encrypted']} · cannot be opened here: {s['locked']}")
        if s["copies"]:
            print(f"copies of bases from an unfinished conversion: {s['copies']} (folders {COPY}… next to the bases; "
                  "removed by themselves once the base is checked against them)")
        return 0
    if a[:1] == ["convert"]:
        if not on():
            print(f"⚠️ encryption is not on here ({state()}) — nothing changed")
            return 1
        convert(cfg)
        s = status(cfg)
        print(f"✅ plain: {s['plain']} · encrypted: {s['encrypted']}")
        return 0 if not s["plain"] else 1
    if a[:1] == ["decrypt"]:
        convert(cfg, to_plain=True)
        st = _state()
        st["off"] = True
        _save_state(st)
        forget()
        s = status(cfg)
        print(f"✅ plain again: {s['plain']} · still encrypted: {s['encrypted']}. New records are written in plain text "
              "until `at_rest.py on`. The key stays in the system store.")
        return 0
    if a[:1] == ["on"]:
        st = _state()
        st.pop("off", None)
        _save_state(st)
        forget()
        convert(cfg)
        print(f"✅ state: {state()}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
