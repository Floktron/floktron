# -*- coding: utf-8 -*-
"""The team chat (0.44, scripts/team_chat.py, docs/TEAM_CHAT.md) and every line of docs/DATA_AND_LOGS.md.
TEST · FICTIONAL — a fictional company and fictional people; no network: push is a file in a temporary folder."""
import http.client
import json
import os
import re
import sqlite3
import sys
import threading
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import dashboard  # noqa: E402
import page_guard as PG  # noqa: E402
import team_chat as TC  # noqa: E402

HOST = "tasks.fictional.example"
MARK = "TEST-MARK-TEXT-7731"
X = "A" * 43          # a base64url value of the right shape (the server never opens private messages)
def _seg(marker, payload):
    return b"\xff" + bytes([marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


JPEG = (b"\xff\xd8" + _seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00") + _seg(0xE1, b"Exif\x00\x00GPS-TEST-56.95N\x00")
        + _seg(0xFE, b"TEST-NOTE") + _seg(0xDA, b"") + b"\x11\x22\x33" + b"\xff\xd9")


def make_cfg(tmp_path, required=None, **chat):
    people = {
        "boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True, "push": True},
        "head": {"name": "Marta TEST (fictional)", "channel": "web", "chat": True, "role": "head", "reports_to": "boss"},
        "lead1": {"name": "Jānis TEST (fictional)", "channel": "web", "chat": True, "role": "lead", "team": "Site TEST", "reports_to": "head", "push": True},
        "w1": {"name": "Pēteris TEST (fictional)", "channel": "web", "chat": True, "team": "Site TEST", "reports_to": "lead1", "push": True},
        "w2": {"name": "Olga TEST (fictional)", "channel": "web", "chat": True, "team": "Warehouse TEST", "reports_to": "head"},
        "guest": {"name": "Guest TEST (fictional)", "channel": "web"},
    }
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    return {"_path": str(tmp_path / "config.yaml"), "_outbox": str(out), "company": {"language": "en", "name": "FICTIONAL SIA TEST"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
            "channels": {"enabled": True, "people": people,
                         "web": {"port": 0, "public_url": "https://" + HOST, "guard": {"per_ip_min": 100000}, "passkey": {} if required is None else {"required": required}},
                         "chat": dict({"enabled": True, "dir": str(tmp_path / "chat"), "per_min": 1000}, **chat)}}


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def db(c):
    return sqlite3.connect(os.path.join(TC.home(c), "chat.db"))


def team_id(c, name="Site TEST"):
    return "t-" + TC._h("team|" + name)


def key(c, pid, dev="0" * 15 + "1"):
    assert TC.register_key(c, pid, dev, {"kty": "EC", "crv": "P-256", "x": X, "y": X}, "iPhone") == ""
    return f"{pid}/{dev}"


def envelope(*kids, fi=False):
    e = {"v": 1, "iv": "A" * 16, "ct": "B" * 40, "k": {k: {"e": {"kty": "EC", "crv": "P-256", "x": X, "y": X}, "i": "A" * 16, "w": "C" * 64} for k in kids}}
    if fi:
        e["fi"] = "A" * 16
    return e


# ------------------------------------------------------------------ who takes part and who sees what
def test_off_by_default(tmp_path):
    c = make_cfg(tmp_path)
    c["channels"]["chat"]["enabled"] = False
    assert TC.people(c) == {} and not TC.enabled(c)
    c["channels"]["chat"] = {}
    assert not TC.enabled(c)


def test_people_roles_chain(cfg):
    P = TC.people(cfg)
    assert set(P) == {"boss", "head", "lead1", "w1", "w2"}            # «guest» has no chat: true
    assert P["boss"]["role"] == "boss" and P["w1"]["role"] == "worker" and P["lead1"]["role"] == "lead"
    assert TC.chain(cfg, "w1") == ["lead1", "head", "boss"]


def test_who_sees_what(cfg):
    site, wh = TC.conv(cfg, team_id(cfg)), TC.conv(cfg, team_id(cfg, "Warehouse TEST"))
    assert all(TC.can_see(cfg, p, TC.conv(cfg, "all")) for p in TC.people(cfg))
    assert TC.can_see(cfg, "w1", site) and TC.can_see(cfg, "lead1", site) and TC.can_see(cfg, "head", site) and TC.can_see(cfg, "boss", site)
    assert not TC.can_see(cfg, "w2", site) and not TC.can_see(cfg, "w1", wh)
    assert not TC.can_see(cfg, "guest", TC.conv(cfg, "all"))


def test_private_rules(cfg):
    assert TC.can_dm(cfg, "w1", "boss") and TC.can_dm(cfg, "w1", "lead1") and TC.can_dm(cfg, "w1", "head")
    assert not TC.can_dm(cfg, "w1", "w2") and not TC.can_dm(cfg, "w1", "w1") and not TC.can_dm(cfg, "w1", "guest")
    dm = TC.open_dm(cfg, "w1", "lead1")
    assert TC.can_see(cfg, "w1", dm) and TC.can_see(cfg, "lead1", dm)
    assert not TC.can_see(cfg, "boss", dm) and not TC.can_see(cfg, "head", dm)      # the manager does not see other people's private talk
    assert TC.open_dm(cfg, "w1", "w2") is None


# ------------------------------------------------------------------ messages
def test_post_read_unread_reply(cfg):
    tid = team_id(cfg)
    m1, err = TC.post(cfg, "w1", tid, "Tiles TEST delivered\x00‮, 12 boxes")
    assert m1 and not err
    m2, _ = TC.post(cfg, "lead1", tid, "ok", reply_to=m1)
    assert TC.post(cfg, "w2", tid, "x") == (None, "no access")
    assert TC.post(cfg, "w1", tid, "   ")[0] is None
    assert [x["unread"] for x in TC.list_for(cfg, "boss") if x["id"] == tid] == [2]
    ms = TC.messages(cfg, "boss", tid)
    assert ms[0]["text"] == "Tiles TEST delivered, 12 boxes" and ms[1]["q"].startswith("Pēteris: Tiles TEST")
    assert ms[0]["who"] == "Pēteris" and ms[0]["role"] == "Worker" and ms[0]["del"] is True and not ms[0]["me"]
    assert [x["unread"] for x in TC.list_for(cfg, "boss") if x["id"] == tid] == [0]
    assert TC.messages(cfg, "w2", tid) is None
    assert TC.unread_total(cfg, "head") == 2


def test_rate_limit(tmp_path):
    c = make_cfg(tmp_path, per_min=3)
    TC.sync(c)
    res = [TC.post(c, "w1", "all", f"m{i}")[0] for i in range(5)]
    assert [bool(x) for x in res] == [True, True, True, False, False]


def test_push_has_no_name_and_no_text(cfg):
    TC.post(cfg, "w1", team_id(cfg), MARK)
    with open(os.path.join(cfg["_outbox"], "channels_push.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    assert rows and all(r["body"] == "New message" for r in rows)
    assert MARK not in json.dumps(rows) and "Pēteris" not in json.dumps(rows, ensure_ascii=False)


# ------------------------------------------------------------------ files, forwarding, a task from a message
def test_file_type_from_content_and_hidden_fields_cut(cfg):
    tid = team_id(cfg)
    assert TC.upload(cfg, "w1", tid, b"MZ\x90\x00 TEST not a photo", "photo.jpg", "")[0] is None
    assert TC.upload(cfg, "w1", tid, b"", "a.jpg", "")[0] is None
    mid, err = TC.upload(cfg, "w1", tid, JPEG, "../../etc/site photo.JPG", "wall TEST")
    assert mid and not err
    a = TC.messages(cfg, "lead1", tid)[-1]["att"][0]
    assert a["mime"] == "image/jpeg" and a["name"] == "site photo.JPG" and re.match(r"^[0-9a-f]{32}$", a["f"])
    fp, mime, _ = TC.file_get(cfg, "lead1", a["f"])
    with open(fp, "rb") as f:
        stored = f.read()
    assert b"GPS-TEST" not in stored and b"TEST-NOTE" not in stored and b"JFIF" in stored and stored.endswith(b"\x11\x22\x33\xff\xd9")
    assert TC.file_get(cfg, "w2", a["f"]) is None and TC.file_get(cfg, "w1", "../chat.db") is None
    if os.name != "nt":
        assert oct(os.stat(fp).st_mode & 0o777) == "0o600" and oct(os.stat(os.path.join(TC.home(cfg), "chat.db")).st_mode & 0o777) == "0o600"


def test_png_text_chunks_cut():
    def chunk(t, d):
        return len(d).to_bytes(4, "big") + t + d + b"\x00\x00\x00\x00"
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\x00" * 13) + chunk(b"tEXt", b"GPS-TEST") + chunk(b"IDAT", b"xx") + chunk(b"IEND", b"")
    out = TC.strip_png(png)
    assert b"GPS-TEST" not in out and b"IDAT" in out and out.endswith(chunk(b"IEND", b""))


def test_forward_keeps_the_source(cfg):
    tid = team_id(cfg)
    mid, _ = TC.upload(cfg, "w1", tid, JPEG, "p.jpg", "crack TEST")
    nid, err = TC.forward(cfg, "lead1", mid, "all")
    assert nid and not err
    m = TC.messages(cfg, "w2", "all")[-1]
    assert m["fwd"].startswith("Pēteris · 🛠 Site TEST") and m["text"] == "crack TEST" and len(m["att"]) == 1
    assert TC.file_get(cfg, "w2", m["att"][0]["f"])                      # the copy has its own file
    assert TC.forward(cfg, "w2", mid, "all")[0] is None                 # cannot forward what one does not see
    dm = TC.open_dm(cfg, "lead1", "w1")
    assert TC.forward(cfg, "lead1", mid, dm["id"])[0] is None           # into a private talk the phone forwards, sealed


def test_make_task_and_status(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "w1", tid, "The drain on floor 2 TEST leaks")
    assert TC.make_task(cfg, "w1", mid, "w2", "")[0] is None            # not one's own chain
    k, err = TC.make_task(cfg, "lead1", mid, "w1", "tomorrow")
    assert k and not err and TC.make_task(cfg, "lead1", mid, "w1", "")[0] is None
    it = next(i for i in C.feed(cfg, "w1") if i.get("buttons"))
    assert "Task from Jānis" in it["text"] and "floor 2 TEST" in it["text"] and C.parse(it["buttons"][0][1])[:2] == ("chat", k)
    assert "⏳ in progress" in TC.messages(cfg, "lead1", tid)[0]["task"]
    C.record(cfg, "chat", k, "y", "web", "w1")
    assert "✅ done" in TC.messages(cfg, "lead1", tid)[0]["task"]
    assert TC.task_conv(cfg, k) == tid


def test_conversation_about_a_task(cfg):
    cv = TC.open_task(cfg, "w1", "mail:T-1", "Invoice TEST 17 from FICTIONAL SIA\nsecond line")
    assert cv["kind"] == "task" and TC.open_task(cfg, "w1", "mail:T-1", "x")["id"] == cv["id"]
    assert TC.can_see(cfg, "lead1", cv) and TC.can_see(cfg, "boss", cv) and not TC.can_see(cfg, "w2", cv)
    assert TC.open_task(cfg, "w1", "../x", "t") is None


# ------------------------------------------------------------------ private = sealed only
def test_private_plain_text_is_refused(cfg):
    dm = TC.open_dm(cfg, "w1", "lead1")
    assert TC.post(cfg, "w1", dm["id"], "plain TEST")[0] is None
    assert TC.upload(cfg, "w1", dm["id"], JPEG, "a.jpg", "")[0] is None
    assert TC.upload(cfg, "w1", team_id(cfg), b"sealed", "", "", env=envelope("w1/x"))[0] is None


def test_private_envelope(cfg):
    dm = TC.open_dm(cfg, "w1", "lead1")
    a = key(cfg, "w1")
    assert TC.post_e2e(cfg, "w1", dm["id"], envelope(a))[0] is None      # the other person has no device yet
    b = key(cfg, "lead1")
    assert TC.post_e2e(cfg, "w1", dm["id"], envelope(a, "boss/" + "0" * 16))[0] is None      # a stranger's device in the envelope
    assert TC.post_e2e(cfg, "w1", dm["id"], dict(envelope(a, b), plain="x"))[0] is None
    mid, err = TC.post_e2e(cfg, "w1", dm["id"], envelope(a, b))
    assert mid and not err
    fm, err = TC.upload(cfg, "lead1", dm["id"], b"\x01\x02sealed-bytes", "", "", env=envelope(a, b, fi=True))
    assert fm and not err
    ms = [m for m in TC.messages(cfg, "lead1", dm["id"]) if not m["sys"]]
    assert ms[0]["text"] == "" and ms[0]["e2e"]["ct"] == "B" * 40 and ms[1]["att"][0]["mime"] == "application/octet-stream"
    assert TC.messages(cfg, "boss", dm["id"]) is None and TC.keys_for(cfg, "boss", dm["id"]) is None
    assert TC.file_get(cfg, "boss", ms[1]["att"][0]["f"]) is None
    assert TC.post_e2e(cfg, "boss", dm["id"], envelope(a, b))[0] is None
    assert TC.make_task(cfg, "lead1", mid, "w1", "")[0] is None and TC.forward(cfg, "lead1", mid, "all")[0] is None
    assert TC.delete(cfg, "boss", mid) == "no access"
    last = next(x for x in TC.list_for(cfg, "lead1") if x["id"] == dm["id"])["last"]
    assert last.endswith("🔒 encrypted")


def test_keys(cfg):
    assert TC.register_key(cfg, "w1", "zz", {"kty": "EC", "crv": "P-256", "x": X, "y": X}, "") == "wrong key"
    assert TC.register_key(cfg, "w1", "0" * 16, {"kty": "EC", "crv": "P-256", "x": X, "y": X, "d": X}, "") == "wrong key"    # never a private key
    key(cfg, "w1")
    assert TC.register_key(cfg, "w1", "0" * 15 + "1", {"kty": "EC", "crv": "P-256", "x": "B" * 43, "y": X}, "") != ""        # the same device, another key
    for i in range(2, 9):
        key(cfg, "w1", f"{i:016x}")
    assert db(cfg).execute("SELECT COUNT(*) FROM dkey WHERE uid='w1'").fetchone()[0] == 5


def test_manager_sees_only_that_a_private_talk_goes_on(cfg):
    dm = TC.open_dm(cfg, "w1", "lead1")
    TC.post_e2e(cfg, "w1", dm["id"], envelope(key(cfg, "w1"), key(cfg, "lead1")))
    rows = TC.team_dms(cfg, "boss")
    assert rows == [dict(rows[0], a="Jānis", b="Pēteris", n7=1)] and set(rows[0]) == {"a", "b", "last", "n7", "ts"}
    assert TC.team_dms(cfg, "head") == []
    assert dm["id"] not in [x["id"] for x in TC.list_for(cfg, "boss")]


def test_private_time_to_live(cfg):
    dm = TC.open_dm(cfg, "w1", "lead1")
    a, b = key(cfg, "w1"), key(cfg, "lead1")
    assert TC.set_ttl(cfg, "boss", dm["id"], 1) == "no access" and TC.set_ttl(cfg, "w1", dm["id"], 5) != ""
    mid, _ = TC.post_e2e(cfg, "w1", dm["id"], envelope(a, b))
    con = db(cfg)
    con.execute("UPDATE msg SET ts=? WHERE id=?", (time.time() - 2 * 86400, mid))
    con.commit()
    con.close()
    assert TC.purge(cfg, force=True) == 0                                # default 7 days
    assert TC.set_ttl(cfg, "lead1", dm["id"], 1) == ""
    assert TC.purge(cfg, force=True) == 1


# ------------------------------------------------------------------ deleting and the time limits
def test_delete_and_journal_without_text(cfg):
    tid = team_id(cfg)
    m1, _ = TC.post(cfg, "w1", tid, MARK + " one")
    m2, _ = TC.upload(cfg, "w1", tid, JPEG, "p.jpg", MARK + " two")
    fp = TC.file_get(cfg, "w1", TC.messages(cfg, "w1", tid)[-1]["att"][0]["f"])[0]
    assert TC.delete(cfg, "lead1", m1) == "no access"                   # a crew leader is not the manager
    assert TC.delete(cfg, "w1", m1) == "" and TC.delete(cfg, "boss", m2) == ""
    assert not os.path.exists(fp) and TC.messages(cfg, "w1", tid) == []
    assert TC.clear(cfg, "lead1", tid) == "no access"
    TC.post(cfg, "w1", tid, MARK + " three")
    assert TC.clear(cfg, "boss", tid) == ""
    con = db(cfg)
    log = con.execute("SELECT by, conv, n, why FROM dellog ORDER BY rowid").fetchall()
    con.close()
    assert log == [("w1", tid, 1, "own"), ("boss", tid, 1, "boss"), ("boss", tid, 1, "cleared")]
    with open(os.path.join(TC.home(cfg), "chat.db"), "rb") as f:
        assert MARK.encode() not in f.read()                          # secure_delete: the text is not left in the file


def test_time_limits(tmp_path):
    c = make_cfg(tmp_path, keep_days=30, file_days=90, log_days=365)
    TC.sync(c)
    old, _ = TC.post(c, "w1", "all", "old TEST")
    new, _ = TC.post(c, "w1", "all", "new TEST")
    f40, _ = TC.upload(c, "w1", "all", JPEG, "a.jpg", "")
    f100, _ = TC.upload(c, "w1", "all", JPEG, "b.jpg", "")
    con = db(c)
    now = time.time()
    for mid, days in ((old, 31), (f40, 40), (f100, 100)):
        con.execute("UPDATE msg SET ts=? WHERE id=?", (now - days * 86400, mid))
    con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (now - 400 * 86400, "w1", "all", 1, "own"))
    con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (now - 300 * 86400, "w1", "all", 1, "own"))
    con.commit()
    con.close()
    assert TC.purge(c, force=True) == 2
    assert TC.purge(c) == 0                                              # at most once an hour without «force»
    assert [m["id"] for m in TC.messages(c, "w1", "all")] == [new, f40]
    con = db(c)
    log = con.execute("SELECT by, n, why FROM dellog ORDER BY ts").fetchall()
    con.close()
    assert log == [("w1", 1, "own"), ("FLOKTRON", 2, "auto")]            # the 400-day line is gone, the automatic one says only how many
    assert len(os.listdir(TC.files_dir(c))) == 1


# ------------------------------------------------------------------ docs/DATA_AND_LOGS.md, line by line
# ------------------------------------------------------------------ reactions and emoji
def test_reactions_in_a_work_conversation(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "w1", tid, "Tiles delivered TEST 👍🎉 ❤️")
    assert TC.messages(cfg, "lead1", tid)[-1]["text"] == "Tiles delivered TEST 👍🎉 ❤️"      # emoji in the text stay as they are
    assert TC.react(cfg, "lead1", mid, "👍") == "" and TC.react(cfg, "head", mid, "👍") == ""
    rx = TC.reactions(cfg, "w1", tid)[str(mid)]
    assert rx["c"] == [["👍", 2, "Jānis, Marta"]] and rx["me"] == ""
    assert TC.reactions(cfg, "lead1", tid)[str(mid)]["me"] == "👍"
    assert TC.react(cfg, "lead1", mid, "✅") == ""                       # another one replaces the first: one per person
    assert sorted(x[0] for x in TC.reactions(cfg, "w1", tid)[str(mid)]["c"]) == sorted(["👍", "✅"])
    assert TC.react(cfg, "lead1", mid, "✅") == ""                       # the same one again takes it off
    assert TC.reactions(cfg, "w1", tid)[str(mid)]["c"] == [["👍", 1, "Marta"]]
    assert TC.react(cfg, "lead1", mid, "💩") == "no such reaction" and TC.react(cfg, "lead1", mid, "<b>x</b>") == "no such reaction"
    assert TC.react(cfg, "lead1", mid, "", env=envelope("w1/x")) == "no such reaction"
    assert TC.react(cfg, "w2", mid, "👍") == "no access" and TC.reactions(cfg, "w2", tid) == {}
    assert TC.react(cfg, "lead1", 99999, "👍") == "the message is already deleted"
    TC.delete(cfg, "w1", mid)
    con = db(cfg)
    assert con.execute("SELECT COUNT(*) FROM react").fetchone()[0] == 0                       # reactions leave with the message
    con.close()


def test_reactions_in_a_private_conversation_are_sealed(cfg):
    dm = TC.open_dm(cfg, "w1", "lead1")
    a, b = key(cfg, "w1"), key(cfg, "lead1")
    mid, _ = TC.post_e2e(cfg, "w1", dm["id"], envelope(a, b))
    assert TC.react(cfg, "lead1", mid, "👍") == "private conversations are encrypted only (reload the page)"
    assert TC.react(cfg, "lead1", mid, "", env=envelope(a, b)) == ""
    con = db(cfg)
    raw = con.execute("SELECT e FROM react WHERE msg=? AND uid='lead1'", (mid,)).fetchone()[0]
    con.close()
    assert json.loads(raw)["ct"] == "B" * 40 and not any(e in raw for e in TC.REACTS)        # the base holds an envelope, never the emoji
    rx = TC.reactions(cfg, "w1", dm["id"])[str(mid)]
    assert len(rx) == 1 and rx[0]["me"] is False and rx[0]["e2e"]["iv"] == "A" * 16
    assert TC.react(cfg, "lead1", mid, "", env=envelope(a, "boss/" + "0" * 16)) != ""        # a stranger's device
    assert TC.react(cfg, "lead1", mid, "", env=envelope(a, b, fi=True)) != ""
    assert TC.react(cfg, "lead1", mid, "", env=dict(envelope(a, b), ct="B" * 500)) != ""
    assert TC.reactions(cfg, "boss", dm["id"]) == {} and TC.react(cfg, "boss", mid, "", env=envelope(a, b)) == "no access"
    assert TC.react(cfg, "lead1", mid, "") == "" and TC.reactions(cfg, "w1", dm["id"]) == {}


def test_reactions_leave_no_trace_and_have_a_limit(cfg, monkeypatch):
    import inspect
    src = inspect.getsource(TC.react) + inspect.getsource(TC.reactions)
    assert "_push(" not in src and ".log(" not in src and "print(" not in src                 # no push, no log line
    sent = []
    monkeypatch.setattr(TC, "_push", lambda *a: sent.append(a))
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "w1", tid, "x")
    sent.clear()
    TC._RRATE.clear()
    res = [TC.react(cfg, "lead1", mid, "👍") for _ in range(61)]
    assert res[59] == "" and res[60] == "too often — wait a minute" and sent == []
    TC._RRATE.clear()
    TC.react(cfg, "lead1", mid, "🙏")
    con = db(cfg)
    con.execute("UPDATE msg SET ts=? WHERE id=?", (time.time() - 31 * 86400, mid))
    con.commit()
    con.close()
    TC.purge(cfg, force=True)
    con = db(cfg)
    assert con.execute("SELECT COUNT(*) FROM react").fetchone()[0] == 0                       # gone with the message at its time limit
    con.close()


def test_reactions_on_the_page(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        tid = team_id(cfg)
        mid, _ = TC.post(cfg, "w1", tid, "hello TEST")
        st, body, _ = req("POST", "/m/chat/react", who="lead1", body={"mid": mid, "e": "❤️"})
        assert st == 200 and json.loads(body)["ok"]
        assert req("POST", "/m/chat/react", who="lead1", body={"mid": mid, "e": "🙏"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/chat/react", who="w2", body={"mid": mid, "e": "🙏"})[0] == 400
        st, body, _ = req("GET", f"/m/chat/poll?id={tid}&after=0", who="lead1", headers={"X": "1"})
        assert json.loads(body)["rx"][str(mid)] == {"c": [["❤️", 1, "Jānis"]], "me": "❤️"}
        st, body, h = req("GET", "/m/chat/c?id=" + tid)
        page = body.decode()
        assert 'id="em"' in page and 'id="ep"' in page and all(e in page for e in TC.REACTS)
        assert "default-src 'none'" in h["Content-Security-Policy"] and not re.search(r"<(img|link|script)[^>]+(src|href)=[\"']?(https?:)?//", page)
    finally:
        srv.shutdown()


def test_statement_tables(cfg):
    TC.post(cfg, "w1", "all", "x")
    con = db(cfg)
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    cols = {r[1] for r in con.execute("PRAGMA table_info(dellog)")}
    con.close()
    assert names == {"conv", "msg", "seen", "dellog", "att", "task", "dkey", "react", "urgent"}
    assert cols == {"ts", "by", "conv", "n", "why"}                     # the deletion journal has no column for text
    assert sorted(os.listdir(TC.home(cfg))) in (["chat.db"], ["chat.db", "files"])


def test_statement_nothing_is_logged_and_nothing_goes_out():
    with open(os.path.join(ROOT, "scripts", "team_chat.py"), encoding="utf-8") as f:
        src = f.read()
    body = src.split("def main(", 1)[0]
    assert "User-Agent" not in src and "Cf-Ipcountry" not in src and "import logging" not in src
    assert "print(" not in body and ".log(" not in body and "run.log" not in src
    assert not re.search(r"https?://(?!127\.0\.0\.1)", src)             # the page loads nothing from other addresses
    assert "default-src 'none'" in src and "connect-src 'self'" in src
    with open(os.path.join(ROOT, "scripts", "channels_web.py"), encoding="utf-8") as f:
        assert re.search(r"def log_message\(self, \*a\):\s+pass", f.read())      # the web server keeps no request log


def test_statement_doc_matches_code(cfg):
    with open(os.path.join(ROOT, "docs", "DATA_AND_LOGS.md"), encoding="utf-8") as f:
        doc = f.read()
    s = TC.scfg({"channels": {"enabled": True, "chat": {"enabled": True}}})
    assert (s["keep_days"], s["file_days"], s["dm_days"], s["log_days"]) == (30, 90, 7, 365)
    for word in ("30 days", "90 days", "7 days", "365 days", "`conv`", "`msg`", "`seen`", "`dellog`", "`att`", "`task`", "`dkey`", "`react`", "`urgent`", "New message"):
        assert word in doc, word
    low = doc.lower()
    for name in ("telegram", "whatsapp", "signal", "proton", "slack", "viber"):       # no comparisons with other services
        assert name not in low, name


def test_dashboard_block_has_titles_and_counters_only(cfg):
    TC.post(cfg, "w1", team_id(cfg), MARK)
    d = TC.dash(cfg)
    assert d["total"] == 1 and d["person"] == "boss" and MARK not in json.dumps(d, ensure_ascii=False)
    row = next(r for r in d["rows"] if r["unread"])
    assert set(row) == {"id", "title", "unread", "kind", "when"} and row["title"] == "🛠 Site TEST"
    D = dashboard.collect(cfg, data=str(os.path.join(os.path.dirname(cfg["_path"]), "data")))
    html = dashboard.render(D)
    assert 'id="chat"' in html and "/m/local" in html and MARK not in html


# ------------------------------------------------------------------ the page
def serve(c, monkeypatch):
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    srv = CW.server(c, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, who="w1", body=None, outside=False, raw=None, headers=None, cookie=None, host=None):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h = {"Host": host or (HOST if outside else "127.0.0.1")}
        if outside:
            h.update({"Cf-Ray": "test", "Cf-Connecting-Ip": "203.0.113.20"})
        k = C.people(c)[who]["key"] if who else ""
        if cookie is not None:
            h["Cookie"] = cookie
        elif k and method == "GET":
            h["Cookie"] = "fk_k=" + k
        if k and (method == "POST" or (headers or {}).get("X")):
            h["X-Floktron-Key"] = k
        h.update({a: b for a, b in (headers or {}).items() if a != "X"})
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None and "Content-Type" not in h:
            h["Content-Type"] = "application/json"
        cn.request(method, path, body=data, headers=h)
        r = cn.getresponse()
        return r.status, r.read(), dict(r.getheaders())
    return srv, req


# ------------------------------------------------------------------ urgent (0.46)
def _feed(c, pid):
    try:
        with open(C.paths(c)["feed"], encoding="utf-8") as f:
            return [x for x in map(json.loads, f) if x.get("person") == pid]
    except OSError:
        return []


def _pushes(c, body_starts="🔴"):
    with open(os.path.join(c["_outbox"], "channels_push.jsonl"), encoding="utf-8") as f:
        return [x for x in map(json.loads, f) if x["body"].startswith(body_starts)]


def test_urgent_who_may(cfg):
    tid = team_id(cfg)
    assert TC.can_urgent(cfg, "w1", "lead1") and TC.can_urgent(cfg, "lead1", "w1") and TC.can_urgent(cfg, "w1", "boss") and TC.can_urgent(cfg, "boss", "w2")
    assert not TC.can_urgent(cfg, "w1", "w2") and not TC.can_urgent(cfg, "lead1", "w2") and not TC.can_urgent(cfg, "w1", "guest")
    assert {i for i, _ in TC.urgent_to(cfg, "lead1", TC.conv(cfg, tid))} == {"w1", "head", "boss"}
    assert {i for i, _ in TC.urgent_to(cfg, "w1", TC.conv(cfg, "all"))} == {"lead1", "head", "boss"}       # the whole team: still one's own chain only
    mid, _ = TC.post(cfg, "lead1", tid, MARK)
    assert TC.urgent(cfg, "w1", mid, "lead1")                              # someone else's message
    assert TC.urgent(cfg, "lead1", mid, "w2")                              # not in the conversation / not in the chain
    assert TC.urgent(cfg, "lead1", mid, "w1") == ""
    assert TC.urgent(cfg, "lead1", mid, "w1") == "already urgent"
    p = _pushes(cfg)
    assert len(p) == 1 and p[0]["body"] == "🔴 Urgent — open the team chat" and p[0]["headers"]["Priority"] == "urgent"
    assert MARK not in json.dumps(p) and "Jānis" not in json.dumps(p, ensure_ascii=False)
    st = TC.urgent_state(cfg, "w1", tid)[str(mid)]
    assert st == {"to": "Pēteris", "me": True, "st": "waiting"}
    assert TC.urgent_state(cfg, "head", tid)[str(mid)]["me"] is False and TC.urgent_state(cfg, "w2", tid) == {}
    assert [x["mid"] for x in TC.urgent_open(cfg, "w1")] == [mid] and TC.urgent_open(cfg, "lead1") == []


def test_urgent_ladder_reminder_then_up_the_chain(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "lead1", tid, MARK)
    assert TC.urgent(cfg, "lead1", mid, "w1") == ""
    t0 = time.time()
    assert TC.tick(cfg, now=t0 + 240) == 0                                 # earlier than 5 minutes — silence
    assert TC.tick(cfg, now=t0 + 305) == 1
    f = _feed(cfg, "w1")
    assert len(f) == 1 and "Urgent: Jānis" in f[0]["text"] and MARK not in f[0]["text"] and f[0]["buttons"] == []
    assert len(_pushes(cfg)) == 2 and TC.urgent_state(cfg, "lead1", tid)[str(mid)]["st"] == "not seen · reminded"
    assert TC.tick(cfg, now=t0 + 400) == 0
    assert TC.tick(cfg, now=t0 + 610) == 1                                 # up: head (above w1, not the sender)
    f = _feed(cfg, "head")
    assert len(f) == 1 and "Pēteris has not seen an urgent message from Jānis" in f[0]["text"] and MARK not in f[0]["text"]
    assert _feed(cfg, "lead1") == []                                       # nothing goes «up» to the sender
    assert TC.tick(cfg, now=t0 + 915) == 1 and len(_feed(cfg, "boss")) == 1
    assert TC.tick(cfg, now=t0 + 1300) == 1 and TC.tick(cfg, now=t0 + 9000) == 0     # the chain is over — the ladder stops
    assert TC.urgent_state(cfg, "lead1", tid)[str(mid)]["st"] == "not seen · passed to: Marta, Anna"
    assert TC.urgent_seen(cfg, "head", mid) != "" and TC.urgent_seen(cfg, "w1", mid) == ""
    assert TC.urgent_state(cfg, "lead1", tid)[str(mid)]["st"].startswith("✓ seen") and TC.urgent_open(cfg, "w1") == []


def test_urgent_seen_in_time_stops_everything(cfg):
    tid = team_id(cfg)
    mid, _ = TC.post(cfg, "boss", tid, "x")
    assert TC.urgent(cfg, "boss", mid, "w1") == "" and TC.urgent_seen(cfg, "w1", mid) == ""
    assert TC.tick(cfg, now=time.time() + 5000) == 0 and _feed(cfg, "w1") == []


def test_urgent_in_a_private_conversation_keeps_the_text_sealed(cfg):
    key(cfg, "w1"); key(cfg, "boss", "0" * 15 + "2")
    d = TC.open_dm(cfg, "w1", "boss")["id"]
    mid, err = TC.post_e2e(cfg, "w1", d, envelope("w1/" + "0" * 15 + "1", "boss/" + "0" * 15 + "2"))
    assert mid and TC.urgent(cfg, "w1", mid, "boss") == ""
    con = db(cfg)
    kind = con.execute("SELECT kind FROM msg WHERE id=?", (mid,)).fetchone()[0]
    con.close()
    assert kind == "e2e"
    assert TC.tick(cfg, now=time.time() + 305) == 1 and TC.tick(cfg, now=time.time() + 700) == 1      # nobody above the manager → the ladder ends
    assert TC.urgent_state(cfg, "head", d) == {}                          # a third person learns nothing


def test_urgent_limits_and_switch(tmp_path, cfg):
    tid = team_id(cfg)
    ids = [TC.post(cfg, "lead1", tid, f"u{i}")[0] for i in range(4)]
    res = [TC.urgent(cfg, "lead1", i, "w1") for i in ids]
    assert res[:3] == ["", "", ""] and res[3] == "no more than 3 urgent messages a day"
    old, _ = TC.post(cfg, "head", tid, "old")
    con = db(cfg)
    con.execute("UPDATE msg SET ts=? WHERE id=?", (time.time() - 900, old))
    con.commit()
    con.close()
    assert TC.urgent(cfg, "head", old, "lead1") == "only a new message can be made urgent"
    TC.delete(cfg, "lead1", ids[0])
    con = db(cfg)
    assert con.execute("SELECT COUNT(*) FROM urgent WHERE msg=?", (ids[0],)).fetchone()[0] == 0     # deleted with its message
    con.close()
    (tmp_path / "off").mkdir()
    (tmp_path / "num").mkdir()
    off = make_cfg(tmp_path / "off", urgent={"enabled": False})
    TC.sync(off)
    m2, _ = TC.post(off, "boss", "all", "x")
    assert TC.urgent(off, "boss", m2, "w1") == "urgent messages are turned off" and TC.urgent_to(off, "boss", TC.conv(off, "all")) == [] and TC.tick(off) == 0
    u = TC.ucfg(make_cfg(tmp_path / "num", urgent={"ping_min": 2, "up_min": "x", "per_day": 0}))
    assert u == {"on": True, "ping": 2, "up": 5, "per_day": 3}


def test_urgent_leaves_no_trace_in_logs():
    with open(os.path.join(ROOT, "scripts", "team_chat.py"), encoding="utf-8") as f:
        src = f.read()
    part = src.split("# ---------------------------------------------------------------- urgent (0.46)", 1)[1].split("def delete(", 1)[0]
    assert "print(" not in part and ".log(" not in part and "urllib.request" not in src


def test_urgent_on_the_page(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        tid = team_id(cfg)
        st, body, _ = req("GET", "/m/chat/c?id=" + tid, who="lead1")
        html = body.decode()
        ug = html.split("UG=", 1)[1].split(";", 1)[0]
        assert st == 200 and 'id="ug"' in html and '"w1"' in ug and '"w2"' not in ug and "You — <b>Jānis</b>" in html
        st, body, _ = req("POST", "/m/chat/send", who="lead1", body={"id": tid, "text": "urgent TEST"})
        mid = json.loads(body)["id"]
        assert req("POST", "/m/chat/urgent", who="lead1", body={"mid": mid, "who": "w1"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/chat/urgent", who="w1", body={"mid": mid, "who": "lead1"})[0] == 400
        assert req("POST", "/m/chat/urgent", who="lead1", body={"mid": mid, "who": "w1"})[0] == 200
        assert b"Urgent from J" in req("GET", "/m/chat")[1] and b"Urgent from J" in req("GET", "/m")[1]       # the red banner: the chat list and the tasks page
        st, body, _ = req("GET", f"/m/chat/poll?id={tid}&after=0", headers={"X": "1"})
        assert json.loads(body)["ur"][str(mid)] == {"to": "Pēteris", "me": True, "st": "waiting"}
        assert req("POST", "/m/chat/seen", who="head", body={"mid": mid})[0] == 400
        assert req("POST", "/m/chat/seen", body={"mid": mid})[0] == 200
        assert b"Urgent from J" not in req("GET", "/m/chat")[1]
        assert TC.start_ticker(cfg) is False                              # never in tests
    finally:
        srv.shutdown()


def test_page_local(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        st, body, h = req("GET", "/m")
        assert st == 200 and b'href="/m/chat"' in body
        st, body, h = req("GET", "/m/chat")
        assert st == 200 and "Whole team" in body.decode() and "default-src 'none'" in h["Content-Security-Policy"] and h["Cache-Control"] == "no-store"
        nonce = re.search(r"script-src 'nonce-([\w\-]+)'", h["Content-Security-Policy"]).group(1)
        assert f'<script nonce="{nonce}">'.encode() in body
        assert req("GET", "/m/chat", who="guest")[0] == 404              # no chat: true → no chat
        tid = team_id(cfg)
        st, body, _ = req("POST", "/m/chat/send", body={"id": tid, "text": "hello TEST"})
        assert st == 200 and json.loads(body)["ok"]
        assert req("POST", "/m/chat/send", who="w2", body={"id": tid, "text": "x"})[0] == 400
        assert req("POST", "/m/chat/send", body={"id": tid, "text": "x"}, headers={"Origin": "https://evil.example"})[0] == 403
        st, body, _ = req("GET", f"/m/chat/poll?id={tid}&after=0", headers={"X": "1"})
        assert st == 200 and json.loads(body)["m"][0]["text"] == "hello TEST"
        assert req("GET", f"/m/chat/poll?id={tid}&after=0")[0] == 403    # the cookie alone does not read messages
        st, body, _ = req("POST", f"/m/chat/up?id={tid}", raw=JPEG, headers={"Content-Type": "image/jpeg", "X-Name": "p.jpg"})
        assert st == 200
        fid = TC.messages(cfg, "w1", tid)[-1]["att"][0]["f"]
        st, body, h = req("GET", "/m/chat/f/" + fid)
        assert st == 200 and h["Content-Type"] == "image/jpeg" and h["X-Content-Type-Options"] == "nosniff" and "sandbox" in h["Content-Security-Policy"]
        assert req("GET", "/m/chat/f/" + fid, who="w2")[0] == 404
        C.deliver(cfg, "📬 TEST task FICTIONAL SIA", [[{"text": "✅", "callback_data": "fk:mail:T1:y"}]], lambda t, m: "")
        assert b"/m/chat/k?t=mail%3AT1" in req("GET", "/m")[1]
        st, _, h = req("GET", "/m/chat/k?t=mail:T1")
        assert st == 302 and h["Location"].startswith("/m/chat/c?id=k-")
    finally:
        srv.shutdown()


def test_page_from_outside_only_with_sign_in_protection(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        tid = team_id(cfg)
        TC.post(cfg, "lead1", tid, MARK)
        st, body, _ = req("GET", "/m/chat", outside=True)
        assert st == 200 and b"sign-in protection" in body and MARK.encode() not in body and b"Whole team" not in body
        assert req("GET", f"/m/chat/poll?id={tid}&after=0", outside=True, headers={"X": "1"})[0] == 403
        assert req("POST", "/m/chat/send", outside=True, body={"id": tid, "text": "x"})[0] == 403
        assert len(TC.messages(cfg, "w1", tid)) == 1
    finally:
        srv.shutdown()


def test_from_outside_sign_in_protection_is_required_by_default(tmp_path, monkeypatch):
    c = make_cfg(tmp_path)
    C.deliver(c, "📬 " + MARK, [[{"text": "✅", "callback_data": "fk:mail:T1:y"}]], lambda t, m: "")
    srv, req = serve(c, monkeypatch)
    try:
        st, body, _ = req("GET", "/m", outside=True)
        assert st == 200 and b"pkon" in body and MARK.encode() not in body          # only «turn on sign-in protection»
        assert req("POST", "/m/act", outside=True, body={"k": "mail:T1", "ans": "y"})[0] == 403
        assert req("GET", "/m/chat", outside=True)[0] == 200 and req("GET", "/m/audio/x.m4a", outside=True)[0] == 403
        st, body, _ = req("GET", "/m")                                                # in the office — as before
        assert st == 200 and MARK.encode() in body
    finally:
        srv.shutdown()


def test_required_can_be_switched_off(tmp_path, monkeypatch):
    c = make_cfg(tmp_path, required=False)
    C.deliver(c, "📬 " + MARK, [[{"text": "✅", "callback_data": "fk:mail:T1:y"}]], lambda t, m: "")
    srv, req = serve(c, monkeypatch)
    try:
        st, body, _ = req("GET", "/m", outside=True)
        assert st == 200 and MARK.encode() in body                                    # tasks open as before 0.44
        st, body, _ = req("GET", "/m/chat", outside=True)
        assert st == 200 and b"Whole team" not in body                                # the chat — still only with protection
    finally:
        srv.shutdown()


def test_local_entry_only_from_this_computer(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        st, body, h = req("GET", "/m/local", who=None, host="localhost")
        assert st == 200 and b"url=/m/chat" in body
        ck = h["Set-Cookie"]
        assert "fk_k=" + C.people(cfg)["boss"]["key"] in ck and "HttpOnly" in ck and "SameSite=Strict" in ck
        assert req("GET", "/m/local", who=None, outside=True)[0] == 404
        assert req("GET", "/m/local", who=None, headers={"X-Forwarded-For": "203.0.113.9"})[0] == 404
        assert req("GET", "/m/local", who=None, host=HOST)[0] == 404
        assert req("POST", "/m/local", who=None, body={})[0] == 404
    finally:
        srv.shutdown()


def test_server_writes_nothing_about_requests(cfg, monkeypatch, capfd):
    srv, req = serve(cfg, monkeypatch)
    try:
        req("POST", "/m/chat/send", body={"id": "all", "text": MARK})
        req("GET", "/m/chat")
    finally:
        srv.shutdown()
    out = capfd.readouterr()
    assert out.out == "" and out.err == ""
    data = os.path.join(os.path.dirname(cfg["_path"]), "data")
    for root, _, files in os.walk(data):
        for f in files:
            with open(os.path.join(root, f), "rb") as fh:
                assert MARK.encode() not in fh.read(), f                # not a line about the message outside the chat's own base
