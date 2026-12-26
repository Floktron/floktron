# -*- coding: utf-8 -*-
"""1.1.8 — data at rest: message text, files and logs are on disk only in the encrypted form; old data is converted with
a check; the way back; a lost key never leads to a second key. Fictional data only."""
import json
import os
import sqlite3
import sys

import pytest

pytest.importorskip("cryptography")      # a Mac with an Intel processor has no build of it: FLOKTRON works without, these tests do not apply
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import at_rest  # noqa: E402
import secret_store  # noqa: E402
import team_chat as TC  # noqa: E402
import worktime as W  # noqa: E402
from test_team_chat import JPEG, make_cfg, team_id  # noqa: E402

MARK = "TEST-MARK-AT-REST-4417"


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A computer of its own: an empty state folder and a system store kept in a dict (store['ok'] False = no store)."""
    store = {"ok": True, "v": {}}
    monkeypatch.delenv(at_rest.SERVICE, raising=False)
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("FLOKTRON_AT_REST_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(secret_store, "get", lambda s, *a, **k: store["v"].get(s, "") if store["ok"] else "")
    monkeypatch.setattr(secret_store, "where", lambda s, *a, **k: "test store" if s in store["v"] else "")

    def put(s, v, *a, **k):
        if not store["ok"]:
            return "no system store here"
        store["v"][s] = v
        return ""
    monkeypatch.setattr(secret_store, "put", put)
    at_rest.forget()
    yield store
    at_rest.forget()


def raw(path):
    with open(path, "rb") as f:
        return f.read()


# ------------------------------------------------------------------ text, lines, files
def test_text_round_trip_and_forms(box):
    assert at_rest.state() == "on" and len(box["v"][at_rest.SERVICE]) == 64
    e = at_rest.enc("Sveiki, TEST ž 🙂")
    assert e.startswith("enc1:") and "Sveiki" not in e and at_rest.dec(e) == "Sveiki, TEST ž 🙂"
    assert at_rest.enc("a") != at_rest.enc("a")                             # a new nonce every time
    assert at_rest.enc(None) is None and at_rest.dec("plain old") == "plain old" and at_rest.dec(None) is None
    assert at_rest.dec(e[:-4] + "AAAA") == at_rest.LOCKED and at_rest.dec("enc1:zz") == at_rest.LOCKED
    assert at_rest.need("x") == 1 and at_rest.need(e) == 0 and at_rest.need(None) == 0 and at_rest.need(5) == 0
    line = at_rest.line_out(json.dumps({"ev": "start", "n": MARK}))
    assert MARK not in line and json.loads(at_rest.line_in(line + "\n"))["n"] == MARK
    assert at_rest.line_in('{"old": 1}\n') == '{"old": 1}'


def test_file_round_trip_plain_copy_removed(box, tmp_path):
    fp = str(tmp_path / "a.jpg")
    at_rest.write_new(fp, JPEG)
    b = raw(fp)
    assert b[:4] == at_rest.FMAGIC and b"JFIF" not in b and at_rest.read_file(fp) == JPEG
    with pytest.raises(FileExistsError):
        at_rest.write_new(fp, b"x")
    if os.name != "nt":
        assert oct(os.stat(fp).st_mode & 0o777) == "0o600"
    with at_rest.plain_copy(fp, str(tmp_path / "open")) as p:
        assert p != fp and raw(p) == JPEG
    assert os.listdir(tmp_path / "open") == []                              # the plain copy does not stay
    old = tmp_path / "old.png"
    old.write_bytes(b"\x89PNG old plain TEST")
    assert at_rest.read_file(str(old)) == b"\x89PNG old plain TEST"
    with at_rest.plain_copy(str(old), str(tmp_path / "open")) as p:
        assert p == str(old)
    bad = tmp_path / "bad"
    bad.write_bytes(b[:-1] + bytes([b[-1] ^ 1]))
    assert at_rest.read_file(str(bad)) is None                              # a changed file does not open


# ------------------------------------------------------------------ the base: triggers and reading
def test_base_stores_only_the_encrypted_form(box, tmp_path):
    p = str(tmp_path / "t.db")
    con = at_rest.attach(sqlite3.connect(p), {})
    con.execute("CREATE TABLE msg(id INTEGER PRIMARY KEY, text TEXT, n INTEGER)")
    con.commit()
    con.close()
    con = at_rest.attach(sqlite3.connect(p), at_rest.CHAT)
    con.execute("INSERT INTO msg(text, n) VALUES(?, 1)", (MARK,))
    con.execute("INSERT INTO msg(text, n) VALUES(NULL, 2)")
    con.execute("UPDATE msg SET text=? WHERE n=2", (MARK + " two",))
    con.commit()
    r = con.execute("SELECT m.text AS mtext, n FROM msg m ORDER BY n").fetchall()
    assert [x["mtext"] for x in r] == [MARK, MARK + " two"] and r[0]["n"] == 1
    con.close()
    assert MARK.encode() not in raw(p)
    plain = sqlite3.connect(p)
    assert all(v.startswith("enc1:") for (v,) in plain.execute("SELECT text FROM msg"))
    plain.close()


def test_chat_text_and_files_on_disk(box, tmp_path):
    cfg = make_cfg(tmp_path)
    TC.sync(cfg)
    tid = team_id(cfg)
    mid, err = TC.upload(cfg, "w1", tid, JPEG, "wall.jpg", MARK)
    assert mid and not err
    m = TC.messages(cfg, "lead1", tid)[-1]
    assert m["text"] == MARK
    fp = TC.file_get(cfg, "lead1", m["att"][0]["f"])[0]
    assert raw(fp)[:4] == at_rest.FMAGIC
    for name in os.listdir(TC.home(cfg)):
        f = os.path.join(TC.home(cfg), name)
        if os.path.isfile(f):
            assert MARK.encode() not in raw(f), name
    s = at_rest.status(cfg)
    assert s["state"] == "on" and s["plain"] == 0 and s["encrypted"] >= 2 and s["locked"] == 0


# ------------------------------------------------------------------ old data: converted with a check, and the way back
def old_install(box, tmp_path):
    """Data written as before 1.1.8 (no place for a key → plain), then the computer gets a store."""
    box["ok"] = False
    at_rest.forget()
    assert at_rest.state() == "no_store"
    cfg = make_cfg(tmp_path)
    cfg["worktime"] = {"enabled": True, "file": str(tmp_path / "data" / "worktime.jsonl")}
    TC.sync(cfg)
    tid = team_id(cfg)
    assert TC.upload(cfg, "w1", tid, JPEG, "wall.jpg", MARK)[0]
    os.makedirs(tmp_path / "data", exist_ok=True)
    W.add(W.events_path(cfg), "1", "Anna (TEST)", "start", "2026-11-26 08:00")
    assert MARK.encode() in raw(os.path.join(TC.home(cfg), "chat.db"))
    box["ok"] = True
    at_rest.forget()
    return cfg, tid


def test_old_data_is_converted_once_and_back(box, tmp_path, capsys):
    cfg, tid = old_install(box, tmp_path)
    db = os.path.join(TC.home(cfg), "chat.db")
    s = at_rest.status(cfg)
    assert s["plain"] >= 3 and s["encrypted"] == 0
    at_rest.start(cfg)
    s = at_rest.status(cfg)
    assert s == dict(s, state="on", plain=0, locked=0) and s["encrypted"] >= 3
    assert MARK.encode() not in raw(db)                                     # the old pages are gone too (VACUUM)
    assert not [n for n in os.listdir(TC.home(cfg)) if n.startswith(".before_at_rest_")]
    assert TC.messages(cfg, "lead1", tid)[-1]["text"] == MARK
    assert [e["ev"] for e in W.read(W.events_path(cfg))] == ["start"]
    assert raw(W.events_path(cfg)).startswith(b"enc1:")
    before = raw(db)
    assert sum(at_rest.convert(cfg).values()) == 0 and raw(db) == before    # the second start changes nothing
    # the way back: everything in plain text, new records too, the key stays
    assert at_rest.main(["decrypt", "--config", write_cfg(cfg, tmp_path)]) == 0
    assert at_rest.state() == "off" and at_rest.health(cfg) is None
    s = at_rest.status(cfg)
    assert s["encrypted"] == 0 and s["plain"] >= 3 and MARK.encode() in raw(db)
    assert TC.upload(cfg, "w1", tid, JPEG, "two.jpg", MARK + " off")[0]
    assert (MARK + " off").encode() in raw(db) and box["v"][at_rest.SERVICE]
    assert at_rest.main(["on", "--config", write_cfg(cfg, tmp_path)]) == 0
    assert at_rest.status(cfg)["plain"] == 0 and TC.messages(cfg, "lead1", tid)[-1]["text"] == MARK + " off"
    assert MARK not in capsys.readouterr().out


def write_cfg(cfg, tmp_path):
    import yaml
    p = str(tmp_path / "config.yaml")
    with open(p, "w", encoding="utf-8") as f:
        yaml.safe_dump({k: v for k, v in cfg.items() if not k.startswith("_")}, f, allow_unicode=True)
    return p


def bases(cfg):
    """The three bases with one text column each, opened the way the program opens them."""
    import receipts
    import sites
    return [(TC, "chat.db", "msg", "text"), (receipts, "receipts.db", "rlog", "text"), (sites, "sites.db", "entry", "text")]


def many(M, cfg, tab, col, n=120):
    for i in range(n):
        con = M._db(cfg)
        con.execute(f"INSERT INTO {tab}({col}) VALUES(?)", (MARK + "x" * (i * 37 % 2500),))
        con.execute(f"UPDATE {tab} SET {col}=? WHERE rowid=?", (MARK + " again", i // 2 + 1))
        con.close()


def test_every_base_keeps_only_the_encrypted_form(box, tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    for M, name, tab, col in bases(cfg):
        many(M, cfg, tab, col)
        assert MARK.encode() not in raw(os.path.join(M.home(cfg), name)), name


def test_a_base_made_earlier_is_written_anew_once(box, tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    for M, name, tab, col in bases(cfg):
        p = os.path.join(M.home(cfg), name)
        M._db(cfg).close()
        con = at_rest.attach(sqlite3.connect(p, isolation_level=None), {tab: (col,)})
        con.execute("PRAGMA secure_delete=OFF")                             # as a base of an earlier version
        for i in range(60):
            con.execute(f"INSERT INTO {tab}({col}) VALUES(?)", (MARK + "x" * (i * 137 % 2500),))
        con.close()
        assert MARK.encode() in raw(p), name
    rows = {name: len(M._q(cfg, f"SELECT * FROM {tab}")) for M, name, tab, _ in bases(cfg)[1:]}
    real, busy = sqlite3.connect, []
    for M, name, *_ in bases(cfg):                                         # busy: nothing falls, the next start does it
        c = real(os.path.join(M.home(cfg), name), isolation_level=None)
        c.execute("BEGIN IMMEDIATE")
        busy.append(c)
    with monkeypatch.context() as mp:
        mp.setattr(sqlite3, "connect", lambda p, timeout=0, **k: real(p, timeout=0.05, **k))
        at_rest.start(cfg)
    for c in busy:
        c.execute("ROLLBACK")
        c.close()
    at_rest.start(cfg)
    for M, name, tab, _ in bases(cfg):
        p = os.path.join(M.home(cfg), name)
        assert MARK.encode() not in raw(p), name
        if name in rows:
            got = M._q(cfg, f"SELECT * FROM {tab}")
            assert len(got) == rows[name] and all(r["text"].startswith(MARK) for r in got)
        before = raw(p)
        at_rest.start(cfg)
        assert raw(p) == before                                             # once
        assert at_rest.status(cfg)["plain"] == 0


def left_copy(box, tmp_path, monkeypatch):
    """An old installation whose first conversion was cut off: the base is as it was, its plain copy lies next to it."""
    cfg, tid = old_install(box, tmp_path)
    with monkeypatch.context() as mp:
        def cut(*a, **k):
            raise OSError("cut off")
        mp.setattr(at_rest, "_db_pass", cut)
        at_rest.start(cfg)
    db = os.path.join(TC.home(cfg), "chat.db")
    (d,) = at_rest._copies(db)
    assert MARK.encode() in raw(os.path.join(d, "chat.db")) and at_rest.status(cfg)["copies"] == 1
    return cfg, tid, db, d


def test_the_copy_of_an_unfinished_conversion_goes_after_the_check(box, tmp_path, monkeypatch):
    cfg, tid, db, d = left_copy(box, tmp_path, monkeypatch)
    at_rest.start(cfg)
    assert not os.path.exists(d) and at_rest.status(cfg) == dict(at_rest.status(cfg), copies=0, plain=0, locked=0)
    assert TC.messages(cfg, "lead1", tid)[-1]["text"] == MARK


@pytest.mark.parametrize("why", ["record missing", "copy damaged", "another file", "value locked", "another base"])
def test_the_copy_stays_when_anything_is_in_doubt(box, tmp_path, monkeypatch, why):
    cfg, tid, db, d = left_copy(box, tmp_path, monkeypatch)
    cp = os.path.join(d, "chat.db")
    con = sqlite3.connect(db, isolation_level=None)
    if why == "record missing":
        con.execute("DELETE FROM msg WHERE text=?", (MARK,))
    elif why == "value locked":
        con.execute("INSERT INTO msg(conv, uid, ts, text) SELECT conv, uid, ts, ? FROM msg LIMIT 1", ("enc1:00000000:" + "A" * 60,))
    elif why == "another base":                                            # begun anew: the same numbers, other records
        c2 = sqlite3.connect(cp, isolation_level=None)
        c2.execute("UPDATE msg SET ts=ts-9000000, text='another'")
        c2.close()
    elif why == "copy damaged":
        with open(cp, "r+b") as f:
            f.truncate(5000)
    else:
        open(os.path.join(d, "note.txt"), "w").close()
    con.close()
    before = raw(cp)
    at_rest.start(cfg)
    at_rest.start(cfg)
    assert raw(cp) == before and at_rest.status(cfg)["copies"] == 1 and at_rest.status(cfg)["plain"] == 0


@pytest.mark.parametrize("n", [0, 1, 2])
def test_a_copy_is_told_from_a_copy_of_another_base(box, tmp_path, monkeypatch, n):
    """For each of the three bases: its own older copy is recognised, one with the same numbers and other records is not."""
    import shutil
    cfg = make_cfg(tmp_path)
    M, name, tab, col = bases(cfg)[n]
    spec = [at_rest.CHAT, at_rest.RECEIPTS, at_rest.SITES][n]
    assert set(spec) <= set(at_rest.FIXED)
    con = M._db(cfg)
    for i in range(3):
        con.execute(f"INSERT INTO {tab}({col}, ts) VALUES(?, ?)", (MARK, 1000.5 + i))
    con.close()
    p, cp = os.path.join(M.home(cfg), name), str(tmp_path / "copy.db")
    shutil.copy(p, cp)
    con = M._db(cfg)
    con.execute(f"INSERT INTO {tab}({col}, ts) VALUES(?, 2000)", (MARK,))
    con.close()
    assert at_rest._holds_all(p, cp, spec)
    con = sqlite3.connect(cp, isolation_level=None)
    con.execute(f"UPDATE {tab} SET ts=ts+1 WHERE rowid=(SELECT MAX(rowid) FROM {tab})")
    con.close()
    assert not at_rest._holds_all(p, cp, spec)


def test_a_start_after_a_cut_write_puts_the_base_back(box, tmp_path):
    """A process killed in the middle of a write leaves a journal; the start uses it and goes on."""
    import subprocess
    cfg, tid = old_install(box, tmp_path)
    db = os.path.join(TC.home(cfg), "chat.db")
    code = ("import os, sqlite3, sys\nc = sqlite3.connect(sys.argv[1], isolation_level=None)\nc.execute('PRAGMA cache_size=1')\n"
            "c.execute('BEGIN')\nc.execute('CREATE TABLE junk(x)')\nc.execute(\"UPDATE msg SET text='lost'\")\n"
            "c.executemany('INSERT INTO junk VALUES(?)', [('y' * 3000,)] * 300)\nos._exit(9)\n")
    assert subprocess.run([sys.executable, "-c", code, db]).returncode == 9 and os.path.getsize(db + "-journal") > 0
    at_rest.start(cfg)
    s = at_rest.status(cfg)
    assert s["plain"] == 0 and s["copies"] == 0 and TC.messages(cfg, "lead1", tid)[-1]["text"] == MARK
    assert not os.path.exists(db + "-journal")


def test_failed_check_leaves_the_base_as_it_was(box, tmp_path, monkeypatch):
    cfg, tid = old_install(box, tmp_path)
    db = os.path.join(TC.home(cfg), "chat.db")
    assert at_rest.state() == "on"
    real = at_rest._open_text
    monkeypatch.setattr(at_rest, "_open_text", lambda v: "damaged")
    with pytest.raises(ValueError):
        at_rest._db_pass(db, at_rest.CHAT)
    monkeypatch.setattr(at_rest, "_open_text", real)
    con = sqlite3.connect(db)
    assert MARK in [v for (v,) in con.execute("SELECT text FROM msg")]      # ROLLBACK: still the plain text, nothing lost
    con.close()
    at_rest.start(cfg)                                                      # never raises
    assert at_rest.status(cfg)["plain"] == 0


# ------------------------------------------------------------------ the key
def test_lost_key_no_second_key_writes_refused(box, tmp_path):
    cfg = make_cfg(tmp_path)
    TC.sync(cfg)
    tid = team_id(cfg)
    assert TC.upload(cfg, "w1", tid, JPEG, "wall.jpg", MARK)[0]
    kept = box["v"].pop(at_rest.SERVICE)
    at_rest.forget()
    assert at_rest.state() == "lost" and at_rest.SERVICE not in box["v"]    # no new key over encrypted data
    assert "🔒" in at_rest.health(cfg, "ru") and at_rest.health(cfg, "xx") == at_rest.health(cfg, "en")
    assert TC.messages(cfg, "lead1", tid)[-1]["text"] == at_rest.LOCKED
    n = len(os.listdir(TC.files_dir(cfg)))
    with pytest.raises(Exception):
        TC.upload(cfg, "w1", tid, JPEG, "two.jpg", "second TEST")
    assert len(os.listdir(TC.files_dir(cfg))) == n                          # no plain file left behind
    with pytest.raises(at_rest.NoKey):
        at_rest.convert(cfg, to_plain=True)
    box["v"][at_rest.SERVICE] = "ab" * 32                                   # another key is not the key
    at_rest.forget()
    assert at_rest.state() == "lost" and at_rest.status(cfg)["locked"] >= 2
    box["v"][at_rest.SERVICE] = kept
    at_rest.forget()
    assert at_rest.state() == "on" and TC.messages(cfg, "lead1", tid)[-1]["text"] == MARK


def test_store_silent_for_a_moment_keeps_the_checked_key(box, monkeypatch):
    e = at_rest.enc(MARK)
    box["ok"] = False
    monkeypatch.setattr(at_rest, "TTL", 0)
    assert at_rest.dec(e) == MARK and at_rest.state() == "on"


def test_no_package_and_no_store_fall_back_to_plain_with_a_line(box, tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    box["ok"] = False
    at_rest.forget()
    assert at_rest.state() == "no_store" and not at_rest.on() and "docs/DATA_AT_REST.md" in at_rest.health(cfg)
    assert at_rest.line_out("{}") == "{}"
    box["ok"] = True
    monkeypatch.setattr(at_rest, "lib", lambda: False)
    at_rest.forget()
    assert at_rest.state() == "no_lib" and "cryptography" in at_rest.health(cfg, "lv")
    TC.sync(cfg)
    assert TC.upload(cfg, "w1", team_id(cfg), JPEG, "wall.jpg", MARK)[0]    # works as before 1.1.8
    assert at_rest.SERVICE not in box["v"]


def test_key_from_environment_or_systemd_is_remembered(box, tmp_path, monkeypatch):
    k = "cd" * 32
    d = tmp_path / "cred"
    d.mkdir()
    (d / at_rest.CRED).write_text(k + "\n")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(d))
    assert at_rest.state() == "on" and at_rest.status({})["where"].startswith("systemd credential")
    e = at_rest.enc(MARK)
    assert box["v"] == {} and k not in raw(tmp_path / "state" / at_rest.STATE).decode()   # the state holds the key id only
    monkeypatch.delenv("CREDENTIALS_DIRECTORY")
    at_rest.forget()
    assert at_rest.state() == "lost" and box["v"] == {} and at_rest.dec(e) == at_rest.LOCKED
    monkeypatch.setenv(at_rest.SERVICE, k)
    at_rest.forget()
    assert at_rest.dec(e) == MARK


# ------------------------------------------------------------------ a backup / move archive
def test_archive_with_a_password_holds_opened_data_without_one_the_disk_form(box, tmp_path):
    import bases_backup
    import move
    from test_move import PW, fill, inner, make_root
    cfg = make_cfg(tmp_path)
    TC.sync(cfg)
    assert TC.upload(cfg, "w1", team_id(cfg), JPEG, "wall.jpg", MARK)[0]
    got, skipped = bases_backup.collect(cfg, plain=True)
    assert not skipped and MARK.encode() in got["bases/team_chat/chat.db"]
    assert [v for k, v in got.items() if "/files/" in k] == [at_rest.read_file(TC.file_get(cfg, "lead1", TC.messages(cfg, "lead1", team_id(cfg))[-1]["att"][0]["f"])[0])]
    got, _ = bases_backup.collect(cfg)
    assert MARK.encode() not in got["bases/team_chat/chat.db"] and all(v[:4] == at_rest.FMAGIC for k, v in got.items() if "/files/" in k)
    assert MARK.encode() not in raw(os.path.join(TC.home(cfg), "chat.db"))  # the base itself was not touched
    r = make_root(tmp_path)
    fill(r)
    W.add(str(r / "data" / "worktime.jsonl"), "1", "Anna (TEST)", "start", "2026-11-26 08:00")
    assert raw(r / "data" / "worktime.jsonl").startswith(b"enc1:")
    with_pw = inner(move.pack(str(r), str(tmp_path / "a"), password=PW)[0])
    assert json.loads(with_pw["data/worktime.jsonl"].decode().splitlines()[0])["ev"] == "start"
    no_pw = inner(move.pack(str(r), str(tmp_path / "b"))[0], None)
    assert no_pw["data/worktime.jsonl"].startswith(b"enc1:")
    assert "stay encrypted" in [open(os.path.join(tmp_path / "b", n), encoding="utf-8").read() for n in os.listdir(tmp_path / "b") if n.endswith(".txt")][0]
    box["v"].clear()                                                        # the key is gone: left out, with the reason
    at_rest.forget()
    files, man = move.build(str(r), plain=True)
    assert "data/worktime.jsonl" not in files and any(x["path"] == "data/worktime.jsonl" and "data key" in x["why"] for x in man["skipped"])


def test_new_key_file_for_a_server(box, tmp_path, capsys):
    p = str(tmp_path / "etc" / "data.key")
    assert at_rest.main(["new-key", "--file", p]) == 0
    k = raw(p).decode().strip()
    assert len(bytes.fromhex(k)) == 32 and k not in capsys.readouterr().out
    if os.name != "nt":
        assert oct(os.stat(p).st_mode & 0o777) == "0o600"
    assert at_rest.main(["new-key", "--file", p]) == 1 and raw(p).decode().strip() == k   # never over an existing key


# ------------------------------------------------------------------ what «Связь» takes as a file
@pytest.mark.parametrize("data", [
    b'<svg xmlns="http://www.w3.org/2000/svg"><image href="https://tracker.fictional.example/p.gif"/></svg>',
    b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"></svg>',
    b'<!DOCTYPE html><html><img src="https://tracker.fictional.example/p.gif"></html>',
    b'<html><script>fetch("https://tracker.fictional.example/")</script></html>',
])
def test_chat_refuses_svg_and_html_whatever_the_name(box, tmp_path, data):
    cfg = make_cfg(tmp_path)
    TC.sync(cfg)
    assert TC.sniff(data) == ""
    for name in ("photo.jpg", "plan.png", "a.svg", "a.html", "act.pdf"):
        assert TC.upload(cfg, "w1", team_id(cfg), data, name, "")[0] is None
    assert not os.path.isdir(TC.files_dir(cfg)) or os.listdir(TC.files_dir(cfg)) == []


# ------------------------------------------------------------------ the phone: a message that waits for the other person
def test_waiting_message_on_the_phone_is_kept_only_encrypted():
    """Before 1.1.8 the page kept a private message that could not be sent yet as plain text in localStorage
    ('fk-wait-<conversation>'). Now only {v:2, iv, ct}: AES-GCM with a key of this device that a script cannot export."""
    src = open(os.path.join(ROOT, "scripts", "team_chat.py"), encoding="utf-8").read()
    assert "generateKey({name:'AES-GCM',length:256},false," in TC.E2E_JS and "put('pw-key'" in TC.E2E_JS
    assert "localStorage.setItem(k,JSON.stringify({v:2,iv:b64(iv),ct:b64(ct)}))" in TC.E2E_JS
    assert src.count("E2E.pwLoad(k)") == 2 and "E2E.pwLoad(PWK)" in src and "E2E.pwSave(PWK,PWA)" in src
    assert "localStorage.setItem(PWK" not in src and "JSON.parse(localStorage.getItem(PWK)" not in src   # no plain text any more
    assert src.count("JSON.parse(localStorage.getItem(k)||'[]')") == 0 and src.count("pw_mem=") == 3


def test_the_journal_shows_week_steps_kept_encrypted(box, tmp_path):
    """1.1.28: data/week.jsonl is encrypted line by line; the «Journal» page opens the lines."""
    import datetime

    import channels as C
    import journal
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"}, "telegram": {"data_dir": str(tmp_path / "data")},
           "channels": {"enabled": True, "people": {"w1": {"name": "Anna TEST", "channel": "web"}}}}
    os.makedirs(C.data_dir(cfg), exist_ok=True)
    p = os.path.join(C.data_dir(cfg), "week.jsonl")
    with open(p, "w", encoding="utf-8") as f:
        f.write(at_rest.line_out(json.dumps({"ts": "2026-12-22 18:05", "op": "submit", "wk": "2026-W52", "pid": "w1", "by": "w1"})) + "\n")
    assert b"submit" not in raw(p)
    d = datetime.date(2026, 12, 22)
    assert [r[2] for r in journal.rows(cfg, d, d)] == ["week"]
