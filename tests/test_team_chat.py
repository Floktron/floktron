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
import at_rest  # noqa: E402
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import dashboard  # noqa: E402
import page_guard as PG  # noqa: E402
import team_chat as TC  # noqa: E402
import web_push as WP  # noqa: E402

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
    assert TC.can_dm(cfg, "w1", "w2")                                   # 0.98: everyone with everyone, another crew too
    assert not TC.can_dm(cfg, "w1", "w1") and not TC.can_dm(cfg, "w1", "guest")     # not oneself, not a person without the chat
    assert TC.near(cfg, "w1", "lead1") and not TC.near(cfg, "w1", "w2")             # a task — one's own chain and crew only
    dm = TC.open_dm(cfg, "w1", "lead1")
    assert TC.can_see(cfg, "w1", dm) and TC.can_see(cfg, "lead1", dm)
    assert not TC.can_see(cfg, "boss", dm) and not TC.can_see(cfg, "head", dm)      # the manager does not see other people's private talk
    dm2 = TC.open_dm(cfg, "w1", "w2")
    assert dm2 and not TC.can_see(cfg, "boss", dm2) and not TC.can_see(cfg, "lead1", dm2)
    cfg["channels"]["chat"]["private"] = "near"                         # the earlier rule, by one setting
    assert not TC.can_dm(cfg, "w1", "w2") and TC.can_dm(cfg, "w1", "lead1") and TC.open_dm(cfg, "w1", "w2") is None


def test_a_name_leads_to_the_private_conversation(cfg):
    """0.95: in a shared conversation the author's name carries the way to a private one — only where the rules allow."""
    for who in ("w1", "w2", "lead1", "boss"):
        assert TC.post(cfg, who, "all", "hello from " + who)[0]
    by = {m["text"][11:]: m["dm"] for m in TC.messages(cfg, "w1", "all")}
    assert by == {"w1": "", "w2": "w2", "lead1": "lead1", "boss": "boss"}     # one's own message — plain text
    assert TC.open_dm(cfg, "w1", by["lead1"])["id"] == TC.open_dm(cfg, "lead1", "w1")["id"]
    assert "post('/m/chat/open',{to:m.dm})" in open(TC.__file__, encoding="utf-8").read()     # the page asks the server, which checks again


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
    stored = at_rest.read_file(fp)                                          # on disk the file is encrypted
    if at_rest.on():
        with open(fp, "rb") as f:
            assert f.read(4) == at_rest.FMAGIC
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
    assert "⏳ not opened" in TC.messages(cfg, "lead1", tid)[0]["task"]          # 0.57: was «⏳ in progress»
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
    monkeypatch.setattr(TC, "_push", lambda *a, **k: sent.append(a))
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
    assert names == {"conv", "msg", "seen", "dellog", "att", "task", "dkey", "react", "urgent", "prefs", "question", "push", "opened", "box", "review", "rvmeta", "taskseen", "dmwait", "joined"}   # 0.99.16: the review of the work; 0.99.66: «👁 Seen» on a task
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
    for word in ("30 days", "90 days", "7 days", "365 days", "`conv`", "`msg`", "`seen`", "`dellog`", "`att`", "`task`", "`dkey`", "`react`", "`urgent`", "`prefs`", "`question`", "`push`", "New message",
                 "Your answer is awaited", "New in the team chat", "nineteen tables", "`dmwait`", "`joined`", "`opened`", "`taskseen`", "`box`", "A new invoice is waiting to be read"):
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


# ------------------------------------------------------------------ 0.48: notifications, questions, device push, voice
ALWAYS = {"questions": {"from_hour": 0, "to_hour": 24, "days": [0, 1, 2, 3, 4, 5, 6]}}
M4A = b"\x00\x00\x00\x1cftypM4A \x00\x00\x00\x00M4A isom" + b"\x00" * 40


def _wp(c):
    try:
        with open(os.path.join(c["_outbox"], "web_push.jsonl"), encoding="utf-8") as f:
            return [json.loads(x) for x in f]
    except OSError:
        return []


def _device(c, pid, n=1):
    ep = f"https://fcm.googleapis.com/fcm/send/TEST-FICTIONAL-{pid}-{n}"
    assert TC.push_sub(c, pid, {"ep": ep, "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) == ""
    return ep


def test_notification_settings_mute_roles_quiet(cfg):
    tid = team_id(cfg)
    TC.post(cfg, "w1", tid, "one TEST")
    TC.post(cfg, "w1", "all", "two TEST")
    assert TC.counts(cfg, "head") == {"n": 2, "new": 2, "u": 0, "q": 0, "f": 0, "quiet": False}
    assert TC.set_prefs(cfg, "head", {"mute": {tid: True, "t-000000000000": True, "bad": True}}) == ""
    assert TC.prefs(cfg, "head")["mute"] == [tid]                           # only a conversation the person sees
    row = next(x for x in TC.list_for(cfg, "head") if x["id"] == tid)
    assert row["mute"] and row["unread"] == 1 and row["n"] == 0             # stays in the list, is not counted
    assert TC.counts(cfg, "head")["n"] == 1 and not TC.wants(cfg, "head", tid, "w1") and TC.wants(cfg, "head", "all", "w1")
    assert TC.set_prefs(cfg, "head", {"mute": {tid: False}, "roles": ["lead", "head", "boss"]}) == ""
    assert TC.counts(cfg, "head")["n"] == 0 and not TC.wants(cfg, "head", "all", "w1") and TC.wants(cfg, "head", "all", "lead1")
    TC.post(cfg, "lead1", tid, "three TEST")
    assert TC.counts(cfg, "head")["n"] == 1
    assert TC.set_prefs(cfg, "head", {"roles": list(TC.ROLE_KEYS)}) == "" and "roles" not in TC.prefs(cfg, "head")
    assert TC.set_prefs(cfg, "head", {"q": [5, 5]}) != "" and TC.set_prefs(cfg, "head", {"q": [20, True]}) != ""
    h = time.localtime().tm_hour
    assert TC.set_prefs(cfg, "head", {"q": [h, (h + 1) % 24]}) == "" and TC.quiet(cfg, "head")
    assert TC.counts(cfg, "head") == {"n": 0, "new": 0, "u": 0, "q": 0, "f": 0, "quiet": True}
    assert TC.set_prefs(cfg, "head", {"q": None}) == "" and not TC.quiet(cfg, "head")
    assert TC.set_prefs(cfg, "head", {"sil": "1h"}) == "" and TC.quiet(cfg, "head") and not TC.wants(cfg, "head", "all", "boss")
    assert TC.set_prefs(cfg, "head", {"sil": "off"}) == "" and not TC.quiet(cfg, "head")
    assert TC.set_prefs(cfg, "guest", {"sil": "1h"}) != ""                  # not in the chat
    d = TC.dash(cfg)
    assert d["urgent"] == 0 and d["questions"] == 0 and d["quiet"] is False


def test_quiet_holds_ordinary_push_but_not_urgent(cfg):
    tid = team_id(cfg)
    TC.set_prefs(cfg, "w1", {"sil": "on"})
    mid, _ = TC.post(cfg, "lead1", tid, "quiet TEST")
    with open(os.path.join(cfg["_outbox"], "channels_push.jsonl"), encoding="utf-8") as f:
        topics = [json.loads(x)["url"] for x in f]
    assert not any(u.endswith(C.people(cfg)["w1"]["topic"]) for u in topics)       # w1 is quiet: nothing rang
    assert any(u.endswith(C.people(cfg)["boss"]["topic"]) for u in topics)
    assert TC.urgent(cfg, "lead1", mid, "w1") == ""
    assert len(_pushes(cfg)) == 1 and TC.counts(cfg, "w1") == {"n": 1, "new": 0, "u": 1, "q": 0, "f": 0, "quiet": True}


def test_question_goes_to_the_person_above_and_up(tmp_path):
    c = make_cfg(tmp_path, **ALWAYS)
    TC.sync(c)
    tid = team_id(c)
    assert TC.ask_to(c, "w1", TC.conv(c, tid)) == ["lead1", "Jānis"] and TC.ask_to(c, "boss", TC.conv(c, tid)) is None
    mid, _ = TC.post(c, "w1", tid, MARK)
    assert TC.ask(c, "lead1", mid) != "" and TC.ask(c, "w1", 999) != ""              # only one's own message
    assert TC.ask(c, "w1", mid) == "" and TC.ask(c, "w1", mid) != ""                  # once
    line = _feed(c, "lead1")[-1]["text"]
    assert line.startswith("❓ Pēteris is waiting for your answer") and "Site TEST" in line and MARK not in line
    assert [x["body"] for x in _pushes(c, "❓")] == ["❓ Your answer is awaited in the team chat"]
    st = TC.question_state(c, "lead1", tid)[str(mid)]
    assert st["st"].startswith("❓ Waiting for an answer: Jānis") and st["ok"] and st["up"] and not st["mine"] and not st["done"]
    assert TC.question_state(c, "w1", tid)[str(mid)]["mine"] and not TC.question_state(c, "w1", tid)[str(mid)]["up"]
    assert TC.question_open(c, "lead1")[0]["from"] == "Pēteris" and TC.counts(c, "lead1")["q"] == 1
    assert TC.watch(c, "boss")["questions"] == 1 and MARK not in json.dumps(TC.watch(c, "boss"), ensure_ascii=False)
    assert TC.pass_up(c, "head", mid) != "" and TC.pass_up(c, "lead1", mid) == ""     # only the person it is with
    assert TC.question_open(c, "lead1") == [] and TC.question_open(c, "head")[0]["mid"] == mid
    assert "Jānis passed a question from Pēteris on to you" in _feed(c, "head")[-1]["text"]
    assert _feed(c, "lead1")[0]["go"] == _feed(c, "head")[-1]["go"] == "/m/chat/c?id=" + tid   # 1.1.0: to the conversation
    assert TC.GO_ANY.match("/m/chat/c?id=" + tid) and not TC.GO_ANY.match("/m/chat/c?id=t-1\" onclick=")
    assert TC.qtick(c, time.time() + 60) == 0 and TC.qtick(c, time.time() + 31 * 60) == 1      # 30 working minutes → up by itself
    assert TC.question_open(c, "boss")[0]["mid"] == mid and "Marta did not answer" in _feed(c, "boss")[-1]["text"]
    assert TC.qtick(c, time.time() + 3 * 3600) == 0 and TC.pass_up(c, "boss", mid) != ""       # no one above the manager
    assert "passed on from: Jānis, Marta" in TC.question_state(c, "w1", tid)[str(mid)]["st"]
    TC.post(c, "boss", tid, "answer TEST", reply_to=mid)                               # a reply to the question closes it
    st = TC.question_state(c, "w1", tid)[str(mid)]
    assert st["done"] and st["st"].startswith("✓ solved · Anna") and TC.question_open(c, "boss") == []
    con = db(c)
    cols = {r[1] for r in con.execute("PRAGMA table_info(question)")}
    con.close()
    assert cols == {"msg", "by", "who", "ts", "next", "up", "done", "done_by"}        # no column for text


def test_question_closing_limits_and_switch(tmp_path):
    c = make_cfg(tmp_path, questions={"per_day": 2, "from_hour": 0, "to_hour": 24, "days": [0, 1, 2, 3, 4, 5, 6]})
    TC.sync(c)
    tid = team_id(c)
    m1, _ = TC.post(c, "w1", tid, "q1 TEST")
    m2, _ = TC.post(c, "w1", tid, "q2 TEST")
    m3, _ = TC.post(c, "w1", tid, "q3 TEST")
    assert TC.ask(c, "w1", m1) == "" and TC.ask(c, "w1", m2) == "" and "2" in TC.ask(c, "w1", m3)
    assert TC.answer(c, "w2", m1) != ""                                    # a stranger to the question
    assert TC.answer(c, "w1", m1) == "" and "withdrawn" in TC.question_state(c, "w1", tid)[str(m1)]["st"]
    assert TC.answer(c, "head", m2) == "" and "solved · Marta" in TC.question_state(c, "w1", tid)[str(m2)]["st"]   # anyone above may close
    TC.post(c, "w1", tid, "own reply TEST", reply_to=m1)
    key(c, "w1")
    key(c, "lead1", "0" * 15 + "2")
    dm = TC.open_dm(c, "w1", "lead1")
    pm, err = TC.post_e2e(c, "w1", dm["id"], envelope("w1/" + "0" * 15 + "1", "lead1/" + "0" * 15 + "2"))
    assert pm and TC.ask(c, "w1", pm) != "" and TC.ask_to(c, "w1", dm) is None and TC.question_state(c, "w1", dm["id"]) == {}
    TC.delete(c, "w1", m2)
    con = db(c)
    assert con.execute("SELECT COUNT(*) FROM question WHERE msg=?", (m2,)).fetchone()[0] == 0      # leaves with the message
    con.close()
    off = make_cfg(tmp_path / "off", questions={"enabled": False}) if (tmp_path / "off").mkdir() is None else None
    TC.sync(off)
    m, _ = TC.post(off, "w1", team_id(off), "x TEST")
    assert TC.ask(off, "w1", m) != "" and TC.ask_to(off, "w1", TC.conv(off, team_id(off))) is None and TC.qtick(off) == 0


def test_question_waits_for_working_time_only():
    import datetime
    v = TC.qcfg({"channels": {"enabled": True, "chat": {"enabled": True}}})
    assert (v["wait"], v["h0"], v["h1"], v["days"], v["per_day"], v["on"]) == (30, 7, 19, [0, 1, 2, 3, 4, 5], 10, True)
    sat = datetime.datetime(2026, 11, 28, 20, 0).timestamp()              # a Saturday evening → Monday 07:30
    assert datetime.datetime.fromtimestamp(TC._due(sat, v)) == datetime.datetime(2026, 11, 30, 7, 30)
    mon = datetime.datetime(2026, 11, 30, 10, 0).timestamp()
    assert datetime.datetime.fromtimestamp(TC._due(mon, v)) == datetime.datetime(2026, 11, 30, 10, 30)
    assert TC._work(mon, v) and not TC._work(sat, v)


def test_web_push_crypto_matches_published_answers():
    import hashlib
    # AES-128-GCM, the published test cases 1 and 2 of the GCM specification
    assert WP.aes_gcm(bytes(16), bytes(12), b"").hex() == "58e2fccefa7e3061367f1d57a4e7455a"
    assert WP.aes_gcm(bytes(16), bytes(12), bytes(16)).hex() == "0388dace60b6a392f328c2b971b2fe78ab6e47d42cec13bdf53a67b21257bddf"
    # P-256: the public key of the private key 1 is the base point; a signature verifies, a changed text does not
    assert WP.pub_of("%064x" % 1) == WP.b64(WP._enc(WP._G))
    priv, pub = WP.keypair()
    sig = WP.sign(priv, b"TEST FICTIONAL")
    assert len(sig) == 64 and WP.verify(pub, b"TEST FICTIONAL", sig) and not WP.verify(pub, b"TEST FICTIONAL.", sig)
    # RFC 8291 with fixed keys: a known answer (checked once against an independent implementation)
    ua = WP.b64(WP._enc(WP._mul(int("1234567890abcdef" * 4, 16), WP._G)))
    body = WP.encrypt(b'{"k":"m","n":2}', ua, WP.b64(bytes(range(16))), _eph="fedcba0987654321" * 4, _salt=bytes(range(16, 32)))
    assert len(body) == 118 and hashlib.sha256(body).hexdigest() == "75272e29e921cd26a0eaa56cb48d7a4ca2088a67b1bc07180adc4ccbd9aecc68"
    with pytest.raises(ValueError):
        WP.encrypt(b"x", WP.b64(b"\x04" + bytes(64)), WP.b64(bytes(16)))              # a point that is not on the curve
    # who sends: a signed header; only known delivery services, https, port 443
    hdr, sealed = WP.build("https://fcm.googleapis.com/fcm/send/TEST", ua, WP.b64(bytes(16)), {"k": "u", "n": 1}, priv, "https://" + HOST, "high")
    tok = hdr["Authorization"].split("t=")[1].split(",")[0]
    hp, cp, sg = tok.split(".")
    claims = json.loads(WP.ub64(cp))
    assert WP.verify(pub, (hp + "." + cp).encode(), WP.ub64(sg)) and claims["aud"] == "https://fcm.googleapis.com" and claims["sub"] == "https://" + HOST
    assert hdr["Urgency"] == "high" and hdr["Content-Encoding"] == "aes128gcm" and b"TEST" not in sealed
    for bad in ("https://evil.example/x", "http://fcm.googleapis.com/x", "https://fcm.googleapis.com.evil.example/x", "https://fcm.googleapis.com:8443/x",
                "https://user@fcm.googleapis.com/x", "https://[", ""):
        assert not WP.allowed(bad), bad
        with pytest.raises(ValueError):
            WP.build(bad, ua, WP.b64(bytes(16)), {}, priv)
    assert WP.allowed("https://web.push.apple.com/TEST") and WP.allowed("https://updates.push.services.mozilla.com/wpush/v2/TEST")


def test_device_notification_has_no_name_and_no_text(cfg):
    tid = team_id(cfg)
    assert TC.push_sub(cfg, "w1", {"ep": "https://evil.example/x", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) != ""
    assert TC.push_sub(cfg, "w1", {"ep": "https://fcm.googleapis.com/x", "p": "AAAA", "a": WP.b64(bytes(16))}) != ""
    assert TC.push_sub(cfg, "guest", {"ep": "https://fcm.googleapis.com/x", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) != ""
    assert TC._wpush(cfg, "w1", "t") == 0                                   # nothing goes to a device that did not ask
    for i in range(7):
        _device(cfg, "w1", i)
    assert TC.push_count(cfg, "w1") == 5                                    # five devices per person
    TC.push_unsub(cfg, "w1", "https://fcm.googleapis.com/fcm/send/TEST-FICTIONAL-w1-6")
    assert TC.push_count(cfg, "w1") == 4 and TC.push_unsub(cfg, "lead1", "https://fcm.googleapis.com/fcm/send/TEST-FICTIONAL-w1-5") == "" and TC.push_count(cfg, "w1") == 4
    mid, _ = TC.post(cfg, "lead1", tid, MARK)
    TC.post(cfg, "lead1", tid, MARK + " again")                             # at most one ordinary signal a minute
    rows = _wp(cfg)
    assert len(rows) == 4 and all(r["urgency"] == "high" for r in rows)     # 0.68.1: Android holds «normal» back while the phone sleeps
    p = rows[0]["payload"]
    assert p["k"] == "m" and p["n"] == 1 and p["b"] == "💬 New in the team chat" and p["web_push"] == 8030
    assert p["notification"] == {"title": "FLOKTRON", "body": "💬 New in the team chat", "navigate": f"https://{HOST}/m/chat/c?id={tid}", "app_badge": "1", "tag": "fk-m", "mutable": True}   # 1.1.9: the tap opens this conversation
    with open(os.path.join(cfg["_outbox"], "channels_push.jsonl"), encoding="utf-8") as f:
        assert not any(json.loads(x)["url"].endswith(C.people(cfg)["w1"]["topic"]) for x in f)     # the device took it — the other push stays silent
    TC.set_prefs(cfg, "w1", {"sil": "on"})
    assert TC.urgent(cfg, "lead1", mid, "w1") == ""                         # urgent — at once and through «quiet»
    rows = _wp(cfg)[4:]
    assert len(rows) == 4 and rows[0]["urgency"] == "high" and rows[0]["payload"]["k"] == "u" and rows[0]["payload"]["b"] == "🔴 Urgent from Jānis — open the conversation"   # 1.0.8: urgent names the sender
    assert _pushes(cfg) == []
    blob = json.dumps(_wp(cfg)[:4], ensure_ascii=False)
    assert MARK not in blob and "Jānis" not in blob and "Pēteris" not in blob and "Site TEST" not in blob
    blob = json.dumps(_wp(cfg), ensure_ascii=False)
    assert MARK not in blob and "Pēteris" not in blob and "Site TEST" not in blob      # urgent: the sender's first name only, never the text
    assert not os.path.exists(os.path.join(TC.home(cfg), "push_key.json"))  # the sender's key is made only when a device asks for it
    priv, pub = TC._wkey(cfg)
    assert TC._wkey(cfg) == (priv, pub) and WP.pub_of(priv) == pub
    if os.name != "nt":
        assert oct(os.stat(os.path.join(TC.home(cfg), "push_key.json")).st_mode & 0o777) == "0o600"
    off = dict(cfg, channels=dict(cfg["channels"], chat=dict(cfg["channels"]["chat"], device_push=False)))
    assert TC._wpush(off, "w1", "t") == 0 and TC.push_sub(off, "lead1", {"ep": "https://fcm.googleapis.com/x", "p": pub, "a": WP.b64(bytes(16))}) != ""


def test_voice_message(cfg):
    tid = team_id(cfg)
    assert TC.sniff(M4A) == "audio/mp4" and TC.sniff(b"\x1a\x45\xdf\xa3" + b"\x00" * 20) == "audio/webm" and TC.sniff(b"OggS" + b"\x00" * 20) == "audio/ogg"
    assert TC.sniff(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 20) == "" and TC.sniff(b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 20) == ""   # a picture or a film is not a voice message
    mid, err = TC.upload(cfg, "w1", tid, M4A, "voice_0-07.m4a", "")
    assert mid and not err
    a = TC.messages(cfg, "lead1", tid)[-1]["att"][0]
    assert a["mime"] == "audio/mp4" and a["name"] == "voice_0-07.m4a"
    assert at_rest.read_file(TC.file_get(cfg, "lead1", a["f"])[0]) == M4A
    assert TC.file_get(cfg, "w2", a["f"]) is None                           # only who sees the conversation
    big = M4A + b"\x00" * (TC.VOICE_MB * 1048576)
    assert TC.upload(cfg, "w1", tid, big, "voice_9-59.m4a", "") == (None, "the voice message is too long — up to 2 minutes")
    old = time.time() - 40 * 86400                                          # a voice message lives as long as a text one (30 days), a photo — 90
    pid_, _ = TC.upload(cfg, "w1", tid, JPEG, "p.jpg", "")
    con = db(cfg)
    con.execute("UPDATE msg SET ts=? WHERE id IN (?,?)", (old, mid, pid_))
    con.commit()
    con.close()
    assert TC.purge(cfg, force=True) == 1
    left = [m["id"] for m in TC.messages(cfg, "lead1", tid)]
    assert mid not in left and pid_ in left and not os.path.exists(os.path.join(TC.files_dir(cfg), a["f"]))


def test_notifications_on_the_page(tmp_path, monkeypatch):
    c = make_cfg(tmp_path, **ALWAYS)
    TC.sync(c)
    srv, req = serve(c, monkeypatch)
    try:
        tid = team_id(c)
        st, body, h = req("GET", "/m/chat/c?id=" + tid)
        html = body.decode()
        assert st == 200 and 'id="vq"' in html and 'VQ=["lead1", "Jānis"]' in html and 'id="rcl"' in html and "MediaRecorder" in html
        assert "media-src blob:" in h["Content-Security-Policy"] and "worker-src 'self'" in h["Content-Security-Policy"]
        assert 'id="vq"' not in req("GET", "/m/chat/c?id=" + tid, who="boss")[1].decode()        # no one above the manager
        mid = json.loads(req("POST", "/m/chat/send", body={"id": tid, "text": "question TEST"})[1])["id"]
        assert req("POST", "/m/chat/ask", body={"mid": mid}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/chat/ask", who="lead1", body={"mid": mid})[0] == 400
        assert req("POST", "/m/chat/ask", body={"mid": mid})[0] == 200
        assert b"Waiting for your answer: P" in req("GET", "/m/chat", who="lead1")[1] and b"Waiting for your answer: P" in req("GET", "/m", who="lead1")[1]
        st, body, _ = req("GET", "/m/chat/n", who="lead1")
        assert st == 200 and json.loads(body) == {"ok": True, "n": 2, "new": 1, "u": 0, "q": 1, "f": 0, "quiet": False}
        poll = json.loads(req("GET", f"/m/chat/poll?id={tid}&after=0", who="lead1", headers={"X": "1"})[1])
        assert poll["vp"][str(mid)]["up"] and poll["n"] == 1
        assert req("POST", "/m/chat/pass", body={"mid": mid})[0] == 400 and req("POST", "/m/chat/pass", who="lead1", body={"mid": mid})[0] == 200
        assert req("POST", "/m/chat/answer", who="w2", body={"mid": mid})[0] == 400 and req("POST", "/m/chat/answer", who="head", body={"mid": mid})[0] == 200
        st, body, h = req("GET", "/m/chat/prefs", who="head")
        html = body.decode()
        assert st == 200 and "🔔 Notifications" in html and 'data-role="worker"' in html and f'data-cv="{tid}"' in html and 'id="bon"' in html
        assert 'data-role=' not in req("GET", "/m/chat/prefs")[1].decode()                       # a worker has no «from whom» filter
        assert req("POST", "/m/chat/prefs", who="head", body={"sil": "1h"})[0] == 200
        assert "Quiet is on" in req("GET", "/m/chat", who="head")[1].decode()
        assert req("POST", "/m/chat/prefs", who="head", body={"q": [3, 3]})[0] == 400
        assert req("GET", "/m/chat/push/key")[0] == 403                                           # the cookie alone is not enough
        st, body, _ = req("GET", "/m/chat/push/key", headers={"X": "1"})
        k = json.loads(body)["key"]
        assert st == 200 and len(WP.ub64(k)) == 65 and WP.point(WP.ub64(k))
        assert req("POST", "/m/chat/push/test", body={})[0] == 400                                # this device has not turned them on
        sub = {"ep": "https://fcm.googleapis.com/fcm/send/TEST-FICTIONAL", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}
        assert req("POST", "/m/chat/push/sub", body=dict(sub, ep="https://evil.example/x"))[0] == 400
        assert req("POST", "/m/chat/push/sub", body=sub)[0] == 200 and req("POST", "/m/chat/push/test", body={})[0] == 200
        assert _wp(c)[-1]["payload"]["k"] == "t"
        assert req("POST", "/m/chat/push/unsub", body={"ep": sub["ep"]})[0] == 200 and TC.push_count(c, "w1") == 0
        st, body, h = req("GET", "/m/sw.js?v=2", who=None)
        assert st == 200 and b"showNotification(nt.title||d.ti||'FLOKTRON'" in body and h["Service-Worker-Allowed"] == "/m" and b"http" not in body
        st, body, _ = req("POST", f"/m/chat/up?id={tid}", raw=M4A, headers={"Content-Type": "application/octet-stream", "X-Name": "voice_0-03.m4a"})
        fid = TC.messages(c, "w1", tid)[-1]["att"][0]["f"]
        st, body, h = req("GET", "/m/chat/f/" + fid)
        assert st == 200 and h["Content-Type"] == "audio/mp4" and body == M4A and "sandbox" in h["Content-Security-Policy"]
        assert req("GET", "/m/chat/prefs", who="guest")[0] == 404 and req("GET", "/m/chat/n", who="guest")[0] == 404
    finally:
        srv.shutdown()


def test_notifications_leave_no_trace_in_logs():
    with open(os.path.join(ROOT, "scripts", "team_chat.py"), encoding="utf-8") as f:
        src = f.read()
    for fn in ("def set_prefs(", "def ask(", "def answer(", "def pass_up(", "def qtick(", "def push_sub(", "def _wpush("):
        body = src.split(fn, 1)[1].split("\ndef ", 1)[0]
        assert "print(" not in body and ".log(" not in body and "logging" not in body, fn
    with open(os.path.join(ROOT, "scripts", "web_push.py"), encoding="utf-8") as f:
        wp = f.read()
    assert "print(" not in wp and "logging" not in wp and "User-Agent" not in wp
    assert set(re.findall(r'"([a-z0-9.\-]+\.(?:com|org|net))"', wp.split("HOSTS = (", 1)[1].split(")", 1)[0])) == set(WP.HOSTS)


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
    assert f[0]["go"] == "/m/chat/c?id=" + tid                             # 1.1.0: the line leads to the conversation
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
    assert u == {"on": True, "ping": 2, "up": 5, "per_day": 3, "to_day": 15, "name": True}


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


def test_private_conversation_has_the_curtain_and_the_honest_screenshot_line(cfg, monkeypatch):
    """0.48.1: a private conversation hides its text while the page is in the background, and says plainly that
    the phone does not prevent screenshots. Work conversations have neither; nothing new goes to the server."""
    srv, req = serve(cfg, monkeypatch)
    try:
        dm = TC.open_dm(cfg, "w1", "lead1")
        did = dm["id"] if isinstance(dm, dict) else dm
        st, body, h = req("GET", "/m/chat/c?id=" + did, who="w1")
        page = body.decode()
        t = TC.tx(cfg)
        assert st == 200 and 'id="cur"' in page and t["shot_note"] in page and t["cur_text"] in page
        assert "body.cur #ms" in page and "visibilitychange" in page and "pagehide" in page and "DM=true" in page
        assert "default-src 'none'" in h["Content-Security-Policy"]
        work = req("GET", "/m/chat/c?id=" + team_id(cfg), who="w1")[1].decode()
        assert 'id="cur"' not in work and t["shot_note"] not in work and "DM=false" in work
        assert "fetch(" not in TC.CUR_JS and "post(" not in TC.CUR_JS                # the curtain talks to no one
        for lang in ("en", "lv", "ru"):
            assert TC.TEXT[lang]["shot_note"] and TC.TEXT[lang]["cur_text"]
    finally:
        srv.shutdown()


def test_strict_mode_of_a_private_conversation(cfg, monkeypatch):
    """0.50.0: strict mode — off by default, either of the two turns it on; the text is blurred until a finger or
    the mouse button is held, the viewer's own name lies over the conversation, the screenshot keys close it with
    the curtain. Nobody else can switch it, a work conversation has none, and nothing of it goes to the server."""
    srv, req = serve(cfg, monkeypatch)
    try:
        dm = TC.open_dm(cfg, "w1", "lead1")
        did = dm["id"] if isinstance(dm, dict) else dm
        t = TC.tx(cfg)
        page = req("GET", "/m/chat/c?id=" + did, who="w1")[1].decode()
        assert "ST=false" in page and 'id="stn"' not in page and "/m/chat/strict" in page      # off by default
        others = [i for i in C.people(cfg) if i not in ("w1", "lead1")]
        assert others
        for other in others:
            assert TC.set_strict(cfg, other, did, True) == t["no_access"]                     # not their conversation
        assert TC.set_strict(cfg, "w1", team_id(cfg), True) == t["no_access"]                 # not a private one
        assert not TC.conv(cfg, did).get("strict")
        st, body, _ = req("POST", "/m/chat/strict", who="w1", body={"id": did, "on": True})
        assert st == 200 and json.loads(body)["ok"] and TC.conv(cfg, did)["strict"] == 1
        assert any(m.get("sys") and t["strict_on"] in m["text"] for m in TC.messages(cfg, "lead1", did))
        page = req("GET", "/m/chat/c?id=" + did, who="lead1")[1].decode()                      # the other person
        assert "ST=true" in page and 'id="stn"' in page and t["strict_note"] in page and 'id="wm"' in page
        assert "WM=" + TC._js(TC.first_name(C.people(cfg)["lead1"], "lead1")) in page          # the viewer's own name
        assert "body.st #ms{filter:blur" in page and "body.st.rd #ms{filter:none}" in page and "touchstart" in page
        assert "PrintScreen" in page and "e.metaKey&&e.shiftKey" in page
        assert "fetch(" not in TC.STRICT_JS and "post(" not in TC.STRICT_JS                    # drawn on the device only
        work = req("GET", "/m/chat/c?id=" + team_id(cfg), who="w1")[1].decode()
        assert "ST=false" in work and 'id="wm"' not in work
        assert TC.set_strict(cfg, "lead1", did, False) == "" and not TC.conv(cfg, did)["strict"]
        assert any(m.get("sys") and t["strict_off"] in m["text"] for m in TC.messages(cfg, "w1", did))
        for lang in ("en", "lv", "ru"):
            x = TC.TEXT[lang]
            assert x["strict_note"] and x["strict_set"] and x["js"]["st_on"] and x["js"]["st_off"]
            for word in ("screenshots are impossible", "prevents screenshots", "снимок невозможен", "защита от скриншот"):
                assert word not in (x["strict_note"] + x["shot_note"]).lower()
    finally:
        srv.shutdown()


def test_private_wait_line_is_marked_and_goes_from_main_page(cfg):
    """The «wants to write to you privately» line carries a link to that conversation: the person's page shows it on
    top, marked, with a button; the main page also sends what waits on the sender's phone."""
    W = CW
    a, b = "boss", "w1"
    dm = TC.open_dm(cfg, a, b)
    assert TC.wake(cfg, a, dm["id"])["told"] is True
    it = [i for i in C.feed(cfg, b) if i.get("go")]
    assert len(it) == 1 and it[0]["go"] == "/m/chat/c?id=" + dm["id"]
    html = W.page(cfg, C.person(cfg, b))
    html = html if isinstance(html, str) else html[0]
    i, j = html.index('id="fkdm"'), html.index('id="zhd"')
    assert i < j and it[0]["go"] in html[i:j] and "#8B5CF6" in html[i:j]
    assert html.count('href="' + it[0]["go"] + '"') == 1                 # not repeated among ordinary messages
    assert not TC.GO_RX.match("/m/chat/c?id=d-1\" onclick=") and not TC.GO_RX.match("https://x.example/m/chat/c?id=d-1")
    js = TC.key_js(C.person(cfg, a))
    assert "fk-wait-" in js and "/m/chat/send" in js and "E2E.seal" in js


def test_empty_conversation_of_a_gone_group_is_removed(cfg):
    con = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db"))
    for name in ("Old empty TEST", "Old used TEST"):
        con.execute("INSERT INTO conv(id,kind,title,team,a,b,task,created) VALUES(?,?,?,?,?,?,?,?)", ("t-" + TC._h("team|" + name), "team", name, name, "", "", "", 1.0))
    con.execute("INSERT INTO msg(conv,uid,ts,text) VALUES(?,?,?,?)", ("t-" + TC._h("team|Old used TEST"), "w1", time.time(), MARK))
    con.commit()
    TC.sync(cfg)
    left = {r[0] for r in con.execute("SELECT team FROM conv WHERE kind='team'")}
    assert "Old empty TEST" not in left and "Old used TEST" in left and {"Site TEST", "Warehouse TEST"} <= left
    assert con.execute("SELECT COUNT(*) FROM conv WHERE id='all'").fetchone()[0] == 1


def test_old_messages_are_not_new_for_a_person_just_added(cfg):
    con = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db"))
    for _ in range(4):
        con.execute("INSERT INTO msg(conv,uid,ts,text) VALUES(?,?,?,?)", ("all", "boss", time.time(), MARK))
    con.commit()
    cfg["channels"]["people"]["w9"] = {"name": "Ilze TEST (fictional)", "channel": "web", "chat": True, "team": "Site TEST", "reports_to": "lead1"}
    un = lambda pid: {x["id"]: x["unread"] for x in TC.list_for(cfg, pid)}   # noqa: E731
    assert un("w9")["all"] == 4
    assert TC.fresh(cfg, "w9") >= 1 and un("w9")["all"] == 0
    con.execute("INSERT INTO msg(conv,uid,ts,text) VALUES(?,?,?,?)", ("all", "boss", time.time(), MARK))
    con.commit()
    assert un("w9")["all"] == 1 and un("w1")["all"] == 5                      # counted from the moment of adding; the others as before
    assert con.execute("SELECT COUNT(*) FROM seen WHERE uid='w9'").fetchone()[0] == 0   # no «seen» mark is made up
    assert TC.fresh(cfg, "nobody") == 0


def test_narrow_phone_keeps_the_input_in_one_line():
    """1.1.0: on ≤420 px the 🙂 button goes (the keyboard has emoji) and the rest packs tighter."""
    import re as _re
    m = _re.search(r"@media \(max-width:420px\)\{([^@\n]*)\}", TC.CSS)
    assert m and "#em{display:none}" in m.group(1) and "#tx{min-width:0}" in m.group(1)
