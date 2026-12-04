# -*- coding: utf-8 -*-
"""Sites (0.49, scripts/sites.py, docs/SITES.md): the archive of a site's conversation and the passport of the site; plus the
0.49 changes of the team chat (the accountant, a link while the entrance is closed).
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import datetime
import http.client
import json
import os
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
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402

HOST = "tasks.fictional.example"
TEAM = "Site TEST"


def _seg(marker, payload):
    return b"\xff" + bytes([marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


JPEG = (b"\xff\xd8" + _seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00") + _seg(0xE1, b"Exif\x00\x00GPS-TEST-56.95N\x00")
        + _seg(0xDA, b"") + b"\x11\x22\x33" + b"\xff\xd9")


def make_cfg(tmp_path, required=False):
    people = {
        "boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True},
        "head": {"name": "Marta TEST (fictional)", "channel": "web", "chat": True, "role": "head", "reports_to": "boss"},
        "lead1": {"name": "Jānis TEST (fictional)", "channel": "web", "chat": True, "role": "lead", "team": TEAM, "reports_to": "head"},
        "w1": {"name": "Pēteris TEST (fictional)", "channel": "web", "chat": True, "team": TEAM, "reports_to": "lead1"},
        "w2": {"name": "Olga TEST (fictional)", "channel": "web", "chat": True, "team": "Warehouse TEST", "reports_to": "head"},
        "acc": {"name": "Ilze TEST (fictional)", "channel": "web", "chat": True, "accountant": True, "reports_to": "boss"},
        "guest": {"name": "Guest TEST (fictional)", "channel": "web"},
    }
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    return {"_path": str(tmp_path / "config.yaml"), "_outbox": str(out), "company": {"language": "en", "name": "FICTIONAL SIA TEST"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
            "channels": {"enabled": True, "people": people,
                         "web": {"port": 0, "public_url": "https://" + HOST, "guard": {"per_ip_min": 100000}, "passkey": {"required": required}},
                         "chat": {"enabled": True, "dir": str(tmp_path / "chat"), "per_min": 1000},
                         "sites": {"enabled": True, "dir": str(tmp_path / "sites")}}}


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


@pytest.fixture
def sid(cfg):
    s, err = ST.create(cfg, "boss", "House TEST 12", TEAM)
    assert s and not err
    return s


def cid():
    return ST.cid_of(TEAM)


def chat_db(c):
    return sqlite3.connect(os.path.join(TC.home(c), "chat.db"))


def feed(c):
    p = C.paths(c)["feed"]
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


# ------------------------------------------------------------------ on / off, rights, stages
def test_off_by_default_and_needs_the_chat(cfg):
    assert ST.enabled(cfg)
    cfg["channels"]["sites"]["enabled"] = False
    assert not ST.enabled(cfg) and ST.card(cfg, C.people(cfg)["boss"]) == "" and ST.dash(cfg) is None and ST.keep_convs(cfg) == set()
    cfg["channels"]["sites"]["enabled"] = True
    cfg["channels"]["chat"]["enabled"] = False
    assert not ST.enabled(cfg)


def test_who_adds_sees_and_writes(cfg, sid):
    assert ST.create(cfg, "lead1", "Another TEST", "")[0] is None                  # the manager or a head of department
    assert ST.create(cfg, "boss", "House TEST 12 again", TEAM)[0] is None          # one site per conversation
    assert ST.create(cfg, "head", "X", "")[0] is None
    s = ST.site(cfg, sid)
    assert s["stage"] == "build" and ST.cid_of(s["team"]) == "t-" + TC._h("team|" + TEAM)
    assert all(ST.can_view(cfg, p, s) for p in ("boss", "head", "lead1", "w1"))
    assert not ST.can_view(cfg, "w2", s) and not ST.can_view(cfg, "acc", s) and not ST.can_view(cfg, "guest", s)
    assert ST.can_write(cfg, "lead1", s) and ST.can_write(cfg, "head", s) and not ST.can_write(cfg, "w1", s)
    assert ST.site(cfg, "abc") is None and ST.site(cfg, None) is None


def test_stages_and_dates(cfg, sid):
    assert ST.set_stage(cfg, "lead1", sid, "warranty", "2026-01-31") != ""
    assert ST.set_stage(cfg, "boss", sid, "nope", "2026-01-31") != "" and ST.set_stage(cfg, "boss", sid, "warranty", "31.01.2026") != ""
    assert ST.set_stage(cfg, "boss", sid, "warranty", "2026-01-31", "0") != "" and ST.set_stage(cfg, "boss", sid, "warranty", "2026-01-31", "x") != ""
    assert ST.set_stage(cfg, "boss", sid, "warranty", "2026-01-31", "13") == ""
    war, gone = ST.dates(cfg, ST.site(cfg, sid))
    assert war == datetime.date(2027, 2, 28) and gone is None                       # the end of a shorter month
    assert ST.set_stage(cfg, "head", sid, "final", "2027-03-01") == ""
    war, gone = ST.dates(cfg, ST.site(cfg, sid))
    assert gone == datetime.date(2028, 3, 1)
    assert ST.set_stage(cfg, "boss", sid, "build", "") == "" and ST.dates(cfg, ST.site(cfg, sid)) == (None, None)


# ------------------------------------------------------------------ the conversation of a live site is kept
def old_message(c, conv, days, text="OLD-TEST"):
    mid, err = TC.post(c, "lead1", conv, text)
    assert mid, err
    con = chat_db(c)
    con.execute("UPDATE msg SET ts=? WHERE id=?", (time.time() - days * 86400, mid))
    con.commit()
    con.close()
    return mid


def count(c, conv):
    con = chat_db(c)
    n = con.execute("SELECT COUNT(*) FROM msg WHERE conv=?", (conv,)).fetchone()[0]
    con.close()
    return n


def test_conversation_is_kept_while_the_site_lives_and_deleted_after(cfg, sid):
    old_message(cfg, cid(), 400)
    old_message(cfg, "all", 400)
    assert ST.keep_convs(cfg) == {cid()}
    TC.purge(cfg, force=True)
    assert count(cfg, cid()) == 1 and count(cfg, "all") == 0                        # the usual time for everything else
    ST.set_stage(cfg, "boss", sid, "warranty", "2020-01-01")
    TC.purge(cfg, force=True)
    assert count(cfg, cid()) == 1                                                   # warranty: kept, however old
    ST.set_stage(cfg, "boss", sid, "final", (datetime.date.today() - datetime.timedelta(days=200)).isoformat())
    ST.tick(cfg, force=True)
    TC.purge(cfg, force=True)
    assert count(cfg, cid()) == 1                                                   # 12 months after the final act have not passed
    eid, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "storm", "text": "storm drain Ø110, depth 0.8 m (TEST)"})
    ST.set_stage(cfg, "boss", sid, "final", (datetime.date.today() - datetime.timedelta(days=370)).isoformat())
    assert ST.keep_convs(cfg) == set()
    ST.tick(cfg, force=True)
    assert count(cfg, cid()) == 0 and ST.site(cfg, sid)["purged"]
    con = chat_db(cfg)
    log = con.execute("SELECT by, conv, n, why FROM dellog WHERE conv=?", (cid(),)).fetchall()
    con.close()
    assert log and log[-1][0] == "FLOKTRON" and log[-1][2] == 1 and "OLD-TEST" not in str(log)      # the journal never keeps the text
    assert len(ST.entries(cfg, sid)) == 1                                           # the passport stays
    old_message(cfg, cid(), 400)
    TC.purge(cfg, force=True)
    assert count(cfg, cid()) == 0                                                   # after that — the usual time again


def test_notices_before_the_warranty_ends_and_before_deletion(cfg, sid):
    today = datetime.date.today()
    ST.set_stage(cfg, "boss", sid, "warranty", (today - datetime.timedelta(days=345)).isoformat(), "12")
    ST.tick(cfg, force=True)
    ST.tick(cfg, force=True)
    fe = [x for x in feed(cfg) if x["person"] == "boss"]
    assert sum("warranty ends" in x["text"] for x in fe) == 1                       # once
    ST.set_stage(cfg, "boss", sid, "final", (today - datetime.timedelta(days=345)).isoformat())
    ST.tick(cfg, force=True)
    assert sum("will be deleted" in x["text"] for x in feed(cfg) if x["person"] == "boss") == 1


# ------------------------------------------------------------------ the passport
def test_passport_entries_proposals_and_files(cfg, sid):
    assert ST.add_entry(cfg, "w2", sid, {"text": "not my site"})[0] is None
    assert ST.add_entry(cfg, "lead1", sid, {"text": "x"})[0] is None
    eid, err = ST.add_entry(cfg, "lead1", sid, {"tag": "storm", "text": "storm drain Ø110, depth 0.8 m, slope to manhole K2 (TEST)",
                                                 "ref": "3.2 m from the right corner of the garage", "lat": "56.951234567", "lon": "24.113", "acc": "6.4", "date": "2026-11-20"})
    assert eid and not err
    e = ST.entries(cfg, sid)[0]
    assert e["state"] == "ok" and e["tag"] == "storm" and e["lat"] == 56.951235 and e["acc"] == 6.4 and e["date"] == "2026-11-20"
    assert e["by_role"] == "lead" and e["by_team"] == TEAM
    bad, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "nope", "text": "a cable under the path (TEST)", "lat": "956", "lon": "24", "date": "2026-13-45"})
    b = next(x for x in ST.entries(cfg, sid) if x["id"] == bad)
    assert b["tag"] == "other" and b["lat"] is None and b["date"] == datetime.date.today().isoformat()
    pid_, _ = ST.add_entry(cfg, "w1", sid, {"tag": "electric", "text": "a cable 0.6 m deep along the fence (TEST)"})
    assert next(x for x in ST.entries(cfg, sid) if x["id"] == pid_)["state"] == "prop"           # a worker proposes
    assert any(x["person"] == "lead1" and "proposed" in x["text"] for x in feed(cfg))
    assert len(ST.entries(cfg, sid, proposals=False)) == 2
    assert ST.confirm(cfg, "w1", pid_, True) != "" and ST.confirm(cfg, "lead1", pid_, True) == ""
    assert len(ST.entries(cfg, sid, proposals=False)) == 3
    assert [x["id"] for x in ST.entries(cfg, sid, q="garage")] == [eid] and [x["id"] for x in ST.entries(cfg, sid, tag="electric")] == [pid_]
    # files: the type from the content, hidden fields cut out, only for those who see the site
    assert ST.add_file(cfg, "lead1", eid, b"<html>", "x.jpg") != "" and ST.add_file(cfg, "w2", eid, JPEG, "x.jpg") != ""
    assert ST.add_file(cfg, "lead1", eid, JPEG, "../../evil name?.jpg") == ""
    f = ST.entries(cfg, sid, q="garage")[0]["files"][0]
    assert "/" not in f["name"] and f["mime"] == "image/jpeg"
    path, mime = ST.entry_file(cfg, "w1", f["fid"])
    with open(path, "rb") as fh:
        assert b"GPS-TEST" not in fh.read()
    assert ST.entry_file(cfg, "w2", f["fid"]) is None and ST.entry_file(cfg, "w1", "../chat.db") is None
    for _ in range(ST.MAX_FILES - 1):
        assert ST.add_file(cfg, "lead1", eid, JPEG, "p.jpg") == ""
    assert ST.add_file(cfg, "lead1", eid, JPEG, "p.jpg") != ""                     # no more than 10
    # 0.99.14: the author moves their own entry to the archive in the first 24 hours; only the manager deletes for good
    assert ST.delete_entry(cfg, "w1", eid) != "" and ST.delete_entry(cfg, "lead1", bad) != "" and ST.arch_set(cfg, "lead1", bad, True) == ""
    ST._q(cfg, "UPDATE entry SET ts=? WHERE id=?", (time.time() - 2 * 86400, eid))
    assert ST.arch_set(cfg, "w1", eid, True) != ""
    assert ST.arch_set(cfg, "lead1", eid, True) == "" and ST.delete_entry(cfg, "head", eid) != "" and ST.delete_entry(cfg, "boss", eid) == ""
    assert ST.delete_entry(cfg, "boss", bad) == ""
    assert not os.path.exists(path) and len(ST.entries(cfg, sid)) == 1
    w, _ = ST.add_entry(cfg, "w1", sid, {"text": "a proposal that is not needed (TEST)"})
    assert ST.confirm(cfg, "lead1", w, False) == "" and len(ST.entries(cfg, sid)) == 1


def test_pin_a_message_from_the_conversation(cfg, sid):
    mid, _ = TC.upload(cfg, "w1", cid(), JPEG, "pipe.jpg", "the pipe before the screed (TEST)")
    assert mid
    other, _ = TC.post(cfg, "boss", "all", "not the site's conversation")
    assert ST.pin(cfg, "w2", sid, mid, "heat", "")[0] is None and ST.pin(cfg, "lead1", sid, other, "heat", "")[0] is None
    eid, err = ST.pin(cfg, "lead1", sid, mid, "heat", "1.4 m from the door")
    assert eid and not err and ST.pin(cfg, "lead1", sid, mid, "heat", "")[0] is None             # only once
    e = ST.entries(cfg, sid)[0]
    assert e["text"] == "the pipe before the screed (TEST)" and e["ref"] == "1.4 m from the door" and len(e["files"]) == 1 and e["src_msg"] == mid
    TC.delete(cfg, "boss", mid)
    assert os.path.isfile(ST.entry_file(cfg, "lead1", e["files"][0]["fid"])[0])                  # its own copy: stays after the chat deletes


def test_archive_by_month_and_search(cfg, sid):
    old_message(cfg, cid(), 70, "the hatch is under the terrace (TEST)")
    TC.post(cfg, "w1", cid(), "the pipe is laid (TEST)")
    ms = ST.months(cfg, "w1", ST.site(cfg, sid))
    assert len(ms) == 2 and sum(n for _, n in ms) == 2 and ST.months(cfg, "w2", ST.site(cfg, sid)) == []
    s = ST.site(cfg, sid)
    assert [m["text"] for m in ST.archive(cfg, "boss", s, q="HATCH")] == ["the hatch is under the terrace (TEST)"]
    assert len(ST.archive(cfg, "boss", s, month=ms[0][0])) == 1 and len(ST.archive(cfg, "boss", s)) == 2
    assert ST.archive(cfg, "w2", s) == [] and ST.archive(cfg, "acc", s) == []
    assert ST.archive(cfg, "boss", s, month="2026-11' OR 1=1 --") and len(ST.archive(cfg, "boss", s, month="x")) == 2


# ------------------------------------------------------------------ the page
def serve(c, monkeypatch):
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    srv = CW.server(c, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, who, body=None, raw=None, headers=None, outside=False):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        k = C.people(c)[who]["key"]
        h = {"Host": HOST if outside else "127.0.0.1"}
        if outside:
            h.update({"Cf-Ray": "test", "Cf-Connecting-Ip": "203.0.113.20"})
        if method == "GET":
            h["Cookie"] = "fk_k=" + k
        else:
            h["X-Floktron-Key"] = k
        h.update(headers or {})
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None and raw is None:
            h["Content-Type"] = "application/json"
        cn.request(method, path, body=data, headers=h)
        r = cn.getresponse()
        out = r.read()
        cn.close()
        return r.status, out, dict(r.getheaders())
    return srv, req


def test_pages_and_api(cfg, sid, monkeypatch):
    TC.post(cfg, "w1", cid(), "MARK-ARCH-TEST <b>bold</b>")
    srv, req = serve(cfg, monkeypatch)
    try:
        st, body, _ = req("GET", "/m", "w1")
        assert st == 200 and b'href="/m/site"' in body
        assert b'href="/m/site"' not in req("GET", "/m", "w2")[1] and b'href="/m/site"' not in req("GET", "/m", "guest")[1]
        st, body, hd = req("GET", "/m/site", "w1")
        assert st == 200 and b"House TEST 12" in body and "script-src 'nonce-" in hd["Content-Security-Policy"]
        assert b"House TEST 12" not in req("GET", "/m/site", "w2")[1] and req("GET", "/m/site", "guest")[0] == 404
        assert req("GET", f"/m/site/o?id={sid}", "w2")[0] == 404 and req("GET", "/m/site/o?id=abc", "w1")[0] == 404
        st, body, _ = req("GET", f"/m/site/o?id={sid}", "w1")
        assert st == 200 and b"(propose)" in body and b"The stage of the site" not in body
        assert b"The stage of the site" in req("GET", f"/m/site/o?id={sid}", "boss")[1]
        st, body, _ = req("POST", "/m/site/api", "lead1", {"op": "add", "sid": sid, "tag": "water", "text": "<script>alert(1)</script> water pipe (TEST)"})
        eid = json.loads(body)["id"]
        assert st == 200 and eid
        st, body, _ = req("POST", f"/m/site/up?e={eid}&n=p.jpg", "lead1", raw=JPEG, headers={"Content-Type": "application/octet-stream"})
        assert st == 200 and json.loads(body)["ok"]
        assert req("POST", f"/m/site/up?e={eid}&n=p.jpg", "w2", raw=JPEG)[0] == 400
        fid = ST.entries(cfg, sid)[0]["files"][0]["fid"]
        st, body, hd = req("GET", f"/m/site/f/{fid}", "w1")
        assert st == 200 and hd["Content-Type"] == "image/jpeg" and b"GPS-TEST" not in body and "sandbox" in hd["Content-Security-Policy"]
        assert req("GET", f"/m/site/f/{fid}", "w2")[0] == 404
        st, body, _ = req("GET", f"/m/site/o?id={sid}", "w1")
        assert b"<script>alert(1)" not in body and b"&lt;script&gt;alert(1)" in body
        st, body, _ = req("GET", f"/m/site/a?id={sid}&q=mark-arch", "w1")
        assert st == 200 and b"MARK-ARCH-TEST &lt;b&gt;bold" in body
        st, body, _ = req("GET", f"/m/site/p?id={sid}", "w1")
        assert st == 200 and b"The passport of the site: House TEST 12" in body and b"water pipe" in body
        assert req("POST", "/m/site/api", "w1", {"op": "stage", "sid": sid, "stage": "final"})[0] == 400
        assert req("POST", "/m/site/api", "boss", {"op": "stage", "sid": sid, "stage": "warranty", "date": "2026-11-01", "war": "24"})[0] == 200
        assert ST.site(cfg, sid)["war_m"] == 24
        assert req("POST", "/m/site/api", "boss", {"op": "create", "name": "Second TEST"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/site/api", "boss", raw=b"[1]", headers={"Content-Type": "application/json"})[0] == 400
        # from outside — only with sign-in protection, as the team chat
        st, body, _ = req("GET", "/m/site", "w1", outside=True)
        assert st == 200 and b"House TEST 12" not in body
        assert req("GET", f"/m/site/f/{fid}", "w1", outside=True)[0] == 403
        cfg["channels"]["sites"]["enabled"] = False
        assert req("GET", "/m/site", "w1")[0] == 404
    finally:
        srv.shutdown()


def test_dashboard_block_without_the_text_of_entries(cfg, sid):
    ST.add_entry(cfg, "lead1", sid, {"text": "SECRET-ENTRY-TEXT (TEST)"})
    ST.add_entry(cfg, "w1", sid, {"text": "a proposal (TEST)"})
    d = ST.dash(cfg)
    assert d["n"] == 1 and d["wait"] == 1 and d["rows"][0]["n"] == 1 and "SECRET-ENTRY-TEXT" not in json.dumps(d)
    D = dashboard.collect(cfg, C.data_dir(cfg))
    assert D["sites"]["n"] == 1 and any(a["cat"] == "sites" for a in D["attention"])
    html = dashboard.render(D)
    assert 'id="sites"' in html and "House TEST 12" in html and "SECRET-ENTRY-TEXT" not in html and "/m/local?p=sites" in html
    assert html.index("/m/local?p=sitenew") < html.index("House TEST 12")          # 0.99.14: «＋ Add a site» at the top of the block
    ST.site_arch(cfg, "boss", sid, True)
    assert ST.dash(cfg) is None                                                        # an archived site is not on the dashboard


def test_texts_have_the_same_keys_in_every_language():
    def keys(d, pre=""):
        out = set()
        for k, v in d.items():
            out.add(pre + k)
            if isinstance(v, dict):
                out |= keys(v, pre + k + ".")
        return out
    en = keys(ST.TEXT["en"])
    for lang in ("lv", "ru"):
        assert keys(ST.TEXT[lang]) == en, lang
        assert set(TC.TEXT[lang]["roles"]) == set(TC.TEXT["en"]["roles"])


# ------------------------------------------------------------------ 0.49 in the team chat: the accountant, a link while closed
def test_accountant_label_and_whole_team(cfg):
    P = TC.people(cfg)
    assert TC.role_label(cfg, P["acc"]) == "Accountant" and TC.role_label(cfg, P["w1"]) == "Worker" and TC.role_label(cfg, P["boss"]) == "Manager"
    allc = TC.conv(cfg, "all")
    assert not TC.can_see(cfg, "acc", allc) and TC.can_see(cfg, "w1", allc) and TC.can_see(cfg, "boss", allc)
    assert "acc" not in TC.members(cfg, allc) and "all" not in [x["id"] for x in TC.list_for(cfg, "acc")]
    assert TC.post(cfg, "acc", "all", "hello")[0] is None
    assert TC.can_dm(cfg, "acc", "boss")                                           # private conversations stay
    cfg["channels"]["people"]["acc"]["team_chat"] = True
    assert TC.can_see(cfg, "acc", allc) and "acc" in TC.members(cfg, allc)
    cfg["channels"]["people"]["boss"]["accountant"] = True
    assert TC.role_label(cfg, TC.people(cfg)["boss"]) == "Manager" and TC.can_see(cfg, "boss", allc)


def test_link_while_the_entrance_is_closed_leads_to_sign_in(tmp_path, monkeypatch):
    c = make_cfg(tmp_path, required=True)
    TC.sync(c)
    srv, req = serve(c, monkeypatch)
    try:
        nav = {"Accept": "text/html,application/xhtml+xml"}
        for path in ("/m/site", "/m/chat/n", "/m/audio/x.m4a"):
            st, body, hd = req("GET", path, "w1", headers=nav, outside=True)
            assert st == 303 and hd["Location"] == "/m" and body == b"", path     # a link → the sign-in screen
        st, body, hd = req("GET", "/m/chat/n", "w1", headers={"Accept": "*/*"}, outside=True)
        assert st == 403 and json.loads(body) == {"ok": False, "error": "locked"}  # a request of the page itself → 403
        assert req("POST", "/m/act", "w1", {"k": "x:1", "ans": "y"}, headers=nav, outside=True)[0] == 403
        assert req("GET", "/m", "w1", headers=nav, outside=True)[0] == 200         # the sign-in screen itself
    finally:
        srv.shutdown()
