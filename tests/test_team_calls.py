# -*- coding: utf-8 -*-
"""Voice and video calls of a private conversation (0.90, scripts/team_calls.py, docs/TEAM_CHAT.md).
TEST · FICTIONAL — invented people, no real company, no real key, nothing leaves this computer."""
import inspect
import json
import os
import re
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import team_calls as TL  # noqa: E402
import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg, serve  # noqa: E402

A, B = "a" * 16, "b" * 16          # two devices
SDP = "v=0\r\no=- 1 2 IN IP4 127.0.0.1\r\n"


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path, calls={"enabled": True})
    TC.sync(c)
    TL.reset(c)
    yield c
    TL.reset(c)


def dm(c, a="w1", b="lead1"):
    return TC.open_dm(c, a, b)["id"]


def last_line(c, cid):
    return [m for m in TC.messages(c, "lead1", cid) if m.get("sys")][-1]["text"]


def events(c, pid, dev, after=0):
    return TL.poll(c, pid, after, dev)["ev"]


def connect(c, video=False):
    cid = dm(c)
    r, err = TL.start(c, "w1", cid, A, video)
    assert r and not err
    k = r["call"]
    assert TL.sig(c, "lead1", k, "accept", B, None)[0] is not None
    assert TL.sig(c, "w1", k, "offer", A, {"type": "offer", "sdp": SDP})[0] == {}
    assert TL.sig(c, "lead1", k, "answer", B, {"type": "answer", "sdp": SDP})[0] == {}
    assert TL.sig(c, "w1", k, "up", A, None)[0] == {}
    return cid, k


# ------------------------------------------------------------------ off by default, who may call
def test_off_by_default(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    assert not TL.enabled(c) and not TL.ok_user(c, "w1")
    cid = dm(c)
    assert TL.start(c, "w1", cid, A)[0] is None
    assert TL.js(c, {"id": "w1", "key": "k"}) == "" and TL.button(c, {"id": "w1", "key": "k"}, TC.conv(c, cid)) == ""
    assert TL.tick(c) == 0


def test_only_a_private_conversation_of_the_two(cfg):
    cid = dm(cfg)
    cv = TC.conv(cfg, cid)
    assert TL.allowed(cfg, "w1", cv) and TL.allowed(cfg, "lead1", cv)
    assert not TL.allowed(cfg, "boss", cv) and not TL.allowed(cfg, "w2", cv)             # not theirs — the manager too
    assert not TL.allowed(cfg, "w1", TC.conv(cfg, "all"))                               # no group calls
    assert TL.start(cfg, "boss", cid, A)[1] == "A call from this conversation is not available"
    assert TL.start(cfg, "w1", "all", A)[0] is None and TL.start(cfg, "w1", cid, "nope")[0] is None


def test_only_list_and_a_guest(tmp_path):
    c = make_cfg(tmp_path, calls={"enabled": True, "only": ["boss", "w1"]})
    c["channels"]["people"]["w2"]["guest"] = [1]                                        # a guest of a vehicle
    TC.sync(c)
    TL.reset(c)
    assert TL.ok_user(c, "w1") and not TL.ok_user(c, "lead1")
    assert TL.start(c, "w1", dm(c, "w1", "boss"), A)[0] and TL.start(c, "lead1", dm(c, "lead1", "boss"), A)[0] is None
    c["channels"]["chat"]["calls"] = {"enabled": True}
    assert not TL.ok_user(c, "w2") and TL.start(c, "boss", dm(c, "boss", "w2"), B)[0] is None


# ------------------------------------------------------------------ a call from the first ring to the service line
def test_a_whole_call(cfg):
    cid = dm(cfg)
    n0 = TL.poll(cfg, "lead1", -1, B)["n"]
    r, err = TL.start(cfg, "w1", cid, A)
    assert r and r["to"] == "Jānis" and r["v"] is False and r["ice"] == [{"urls": ["stun:stun.cloudflare.com:3478"]}]
    k = r["call"]
    p = TL.poll(cfg, "lead1", n0, B)
    assert p["ring"] == {"call": k, "from": "Pēteris", "cid": cid, "v": False, "dir": True} and p["ev"][0]["t"] == "ring"
    assert TL.sig(cfg, "w1", k, "offer", A, {"type": "offer", "sdp": SDP})[1] == "not answered yet"
    assert TL.sig(cfg, "w1", k, "accept", A, None)[0] is None                           # the caller cannot answer for the other
    assert TL.sig(cfg, "lead1", k, "accept", B, None)[0] == {"ice": r["ice"], "relay": False, "dir": True}
    assert [e["t"] for e in events(cfg, "w1", A)] == ["accept"]
    assert TL.sig(cfg, "w1", k, "offer", A, {"type": "offer", "sdp": SDP})[0] == {}
    assert TL.sig(cfg, "lead1", k, "ice", B, {"candidate": "candidate:1 1 udp 1 192.0.2.1 9 typ host", "sdpMid": "0", "sdpMLineIndex": 0})[0] == {}
    assert [e["t"] for e in events(cfg, "lead1", B, n0)][-1] == "offer"
    assert TL.sig(cfg, "w1", k, "up", A, None)[0] == {}
    TL._st(cfg)["calls"][k]["up"] -= 135
    assert TL.sig(cfg, "lead1", k, "end", B, None)[0] == {}
    assert last_line(cfg, cid) == "📞 Call · 2:15"
    assert events(cfg, "w1", A)[-1] == {"t": "end", "call": k, "why": "ok", "n": TL._st(cfg)["seq"] - 1}
    assert not TL.busy(cfg, "w1") and TL.sig(cfg, "w1", k, "end", A, None)[1] == "The call has already ended"


def test_video_call_and_video_off(cfg):
    cid, k = connect(cfg, video=True)
    assert TL._st(cfg)["calls"][k]["v"] is True
    TL.sig(cfg, "w1", k, "end", A, None)
    assert last_line(cfg, cid).startswith("📹 Video call · 0:0")
    cfg["channels"]["chat"]["calls"]["video"] = False
    r, _ = TL.start(cfg, "w1", cid, A, True)
    assert r["v"] is False                                                              # goes as a voice call
    assert "false,{" in TL.js(cfg, {"id": "w1", "key": "k"}, TC.conv(cfg, cid))


def test_declined_missed_cancelled_not_connected(cfg):
    cid = dm(cfg)
    k = TL.start(cfg, "w1", cid, A)[0]["call"]
    assert TL.sig(cfg, "lead1", k, "decline", B, None)[0] == {} and last_line(cfg, cid) == "📞 Call declined"
    k = TL.start(cfg, "w1", cid, A)[0]["call"]
    TL.tick(cfg, time.time() + TL.RING_S + 1)
    assert last_line(cfg, cid) == "📞 Missed call from Pēteris" and not TL._st(cfg)["calls"]
    k = TL.start(cfg, "w1", cid, A)[0]["call"]
    TL.sig(cfg, "w1", k, "end", A, None)                                                # the caller gave up while it rang
    assert last_line(cfg, cid) == "📞 Missed call from Pēteris"
    k = TL.start(cfg, "w1", cid, A, True)[0]["call"]
    TL.sig(cfg, "lead1", k, "accept", B, None)
    TL.tick(cfg, time.time() + TL.CONNECT_S + 1)
    assert last_line(cfg, cid) == "📹 The video call did not connect"


def test_two_devices_and_a_reload(cfg):
    cid = dm(cfg)
    k = TL.start(cfg, "w1", cid, A)[0]["call"]
    assert TL.sig(cfg, "w1", k, "end", "c" * 16, None)[1] == "the call is going on another device"
    TL.sig(cfg, "lead1", k, "accept", B, None)
    assert TL.sig(cfg, "lead1", k, "end", "c" * 16, None)[1] == "Answered on another device"
    TL.sig(cfg, "w1", k, "up", A, None)
    assert TL.poll(cfg, "lead1", -1, B)["ev"] == [] and not TL._st(cfg)["calls"]        # the page was opened anew — its call is over
    assert last_line(cfg, cid).startswith("📞 Call · ")


def test_a_silent_page_and_the_length_limit(cfg):
    cid, k = connect(cfg)
    cl = TL._st(cfg)["calls"][k]
    cl["pb"] -= TL.DEAD_S + 1
    assert TL.tick(cfg) == 1 and not TL._st(cfg)["calls"]
    cid, k = connect(cfg)
    now = time.time() + 61 * 60
    cl = TL._st(cfg)["calls"][k]
    cl["pa"] = cl["pb"] = now
    assert TL.tick(cfg, now) == 1 and last_line(cfg, cid).startswith("📞 Call · 61:0")


# ------------------------------------------------------------------ limits
def test_limits(cfg):
    cid = dm(cfg)
    k = TL.start(cfg, "w1", cid, A)[0]["call"]
    assert TL.start(cfg, "w1", dm(cfg, "w1", "boss"), A)[1] == "You are already in a call"
    assert TL.start(cfg, "boss", dm(cfg, "boss", "lead1"), B)[1] == "Jānis is in a call right now — try later"
    TL.sig(cfg, "lead1", k, "accept", B, None)
    assert TL.sig(cfg, "w1", k, "offer", A, {"type": "offer", "sdp": "x" * 41000})[1] == "wrong request"
    assert TL.sig(cfg, "w1", k, "offer", A, {"type": "answer", "sdp": SDP})[1] == "wrong request"
    assert TL.sig(cfg, "w1", k, "nope", A, None)[1] == "wrong request" and TL.sig(cfg, "w1", "zz", "end", A, None)[0] is None
    for _ in range(TL.MAX_SIG):
        r = TL.sig(cfg, "w1", k, "ice", A, {"candidate": "x"})
        if r[0] is None:
            break
    assert r[1] == "The call was cut: too many connection messages" and not TL._st(cfg)["calls"]
    TL.reset(cfg)
    for _ in range(TL.START_PER_MIN):
        TL.sig(cfg, "w1", TL.start(cfg, "w1", cid, A)[0]["call"], "end", A, None)
    assert TL.start(cfg, "w1", cid, A)[1] == "Too many calls in a row — wait a minute"
    TL.reset(cfg)
    st = TL._st(cfg)
    st["calls"] = {f"{i:016x}": {"a": f"x{i}", "b": f"y{i}", "st": "live", "up": time.time(), "t0": time.time(), "ta": time.time(), "pa": time.time(), "pb": time.time(), "cid": cid}
                   for i in range(TL.MAX_CALLS)}
    assert TL.start(cfg, "w1", cid, A)[1] == "Too many calls are going on right now — try in a minute"


# ------------------------------------------------------------------ a closed page: a signal with no names; quiet time
def test_signal_to_a_closed_page(cfg, monkeypatch):
    sent, tg = [], []
    monkeypatch.setattr(TC, "_wpush", lambda c, pid, kind, **kw: sent.append((pid, kind, kw)))
    monkeypatch.setattr(TC, "tg_call", lambda c, pid, kind, now=None: tg.append((pid, kind)))
    cid = dm(cfg)
    r, _ = TL.start(cfg, "w1", cid, A)
    assert r["online"] is False and r["quiet"] is False
    assert sent == [("lead1", "c", {"body": "📞 You are being called in the team chat — open", "to": "/m/chat?call=1"})] and tg == [("lead1", "c")]
    assert "Pēteris" not in sent[0][2]["body"]
    TL.sig(cfg, "w1", r["call"], "end", A, None)
    sent.clear()
    TL.poll(cfg, "lead1", -1, B)                                                        # the page is open — no signal is needed
    r, _ = TL.start(cfg, "w1", cid, A)
    assert r["online"] is True and sent == []
    TL.sig(cfg, "w1", r["call"], "end", A, None)
    TL.reset(cfg)
    assert TC.set_prefs(cfg, "lead1", {"sil": "1h"}) == ""
    r, _ = TL.start(cfg, "w1", cid, A)
    assert r["quiet"] is True and sent == [] and len(tg) == 1                           # quiet time: neither a signal nor a line
    assert all("tg_c" in TC.TEXT[k] for k in TC.TEXT)


# ------------------------------------------------------------------ the relay: a login for the phone, never the key
def test_relay(cfg, monkeypatch):
    base = [{"urls": ["stun:stun.cloudflare.com:3478"]}]
    asked = []

    def fake(kt):
        asked.append(kt)
        return {"iceServers": [{"urls": ["stun:stun.example:3478", "turn:turn.example:3478?transport=udp", "turn:turn.example:53?transport=udp"], "username": "u-TEST", "credential": "c-TEST"}]}
    monkeypatch.setattr(TL, "FETCH", fake)
    sent = {}

    class _R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"iceServers": []}'
    monkeypatch.setattr(TL.urllib.request, "urlopen", lambda req, timeout=0: sent.update(req.header_items()) or _R())
    assert TL._fetch(("KEYID-TEST", "TOKEN-TEST")) == {"iceServers": []}
    assert sent.get("User-agent") == "FLOKTRON-calls"                                   # 0.92.2: without a program name the relay answers 403
    monkeypatch.setenv("FLOKTRON_TURN", "KEYID-TEST:TOKEN-TEST")
    assert TL.ice(cfg) == base and asked == []                                          # turn is not asked for — nobody is called
    cfg["channels"]["chat"]["calls"]["turn"] = "cloudflare"
    v = TL.ice(cfg)
    assert v == [{"username": "u-TEST", "credential": "c-TEST", "urls": ["stun:stun.example:3478", "turn:turn.example:3478?transport=udp"]}]
    assert asked == [("KEYID-TEST", "TOKEN-TEST")] and "TOKEN-TEST" not in json.dumps(v)
    assert TL.ice(cfg) == v and len(asked) == 1                                         # kept for an hour
    TL.reset(cfg)
    monkeypatch.setattr(TL, "FETCH", lambda kt: (_ for _ in ()).throw(OSError("no network TEST")))
    assert TL.ice(cfg) == base                                                          # the relay is out of reach — the direct way
    TL.reset(cfg)
    monkeypatch.delenv("FLOKTRON_TURN")
    monkeypatch.setattr(TL, "_turn_key", lambda: None)
    assert TL.ice(cfg) == base
    cfg["channels"]["chat"]["calls"]["stun"] = ["stun:stun.own.example:3478", "http://no.example"]
    assert TL.ccfg(cfg)["stun"] == ["stun:stun.own.example:3478"]


# ------------------------------------------------------------------ 1.1.7: with a relay set, a call goes through it only
RELAY = {"iceServers": [{"urls": ["stun:stun.example:3478", "turn:turn.example:3478?transport=udp", "turns:turn.example:5349?transport=tcp"],
                         "username": "u-TEST", "credential": "c-TEST"}]}
HOST = "candidate:1 1 udp 2122260223 192.0.2.10 50000 typ host"
SRFLX = "candidate:2 1 udp 1686052607 198.51.100.7 50001 typ srflx raddr 192.0.2.10 rport 50000"
VIA = "candidate:3 1 udp 41885439 203.0.113.5 60000 typ relay raddr 0.0.0.0 rport 0"


def relay_cfg(cfg, monkeypatch, answer=RELAY, **kw):
    monkeypatch.setenv("FLOKTRON_TURN", "KEYID-TEST:TOKEN-TEST")
    if answer is None:
        monkeypatch.setattr(TL, "FETCH", lambda kt: (_ for _ in ()).throw(OSError("no network TEST")))
    else:
        monkeypatch.setattr(TL, "FETCH", lambda kt: answer)
    cfg["channels"]["chat"]["calls"].update({"turn": "cloudflare"}, **kw)
    TL.reset(cfg)


def test_through_the_relay_only(cfg, monkeypatch):
    relay_cfg(cfg, monkeypatch)
    cid = dm(cfg)
    n0 = TL.poll(cfg, "lead1", -1, B)["n"]
    r, _ = TL.start(cfg, "w1", cid, A)
    assert r["relay"] is True and r["dir"] is False
    urls = [u for s in r["ice"] for u in s["urls"]]
    assert urls and all(u.startswith(("turn:", "turns:")) for u in urls)                # the phone is given the relay alone
    assert "TOKEN-TEST" not in json.dumps(r)
    k = r["call"]
    assert TL.poll(cfg, "lead1", n0, B)["ring"]["dir"] is False                         # the one who is called knows before answering
    a, _ = TL.sig(cfg, "lead1", k, "accept", B, None)
    assert a["relay"] is True and a["dir"] is False and a["ice"] == r["ice"]
    n1 = TL._st(cfg)["seq"]
    sdp = "v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\na=" + HOST + "\r\na=" + SRFLX + "\r\na=" + VIA + "\r\na=end-of-candidates\r\n"
    assert TL.sig(cfg, "w1", k, "offer", A, {"type": "offer", "sdp": sdp})[0] == {}
    got = [e for e in events(cfg, "lead1", B, n1) if e["t"] == "offer"][0]["data"]["sdp"]
    assert "typ relay" in got and "typ host" not in got and "typ srflx" not in got and "192.0.2.10 50000 typ" not in got
    assert "a=end-of-candidates" in got and "m=audio" in got
    n2 = TL._st(cfg)["seq"]
    for c in (HOST, SRFLX):                                                             # a direct address is dropped on this computer
        assert TL.sig(cfg, "lead1", k, "ice", B, {"candidate": c, "sdpMid": "0", "sdpMLineIndex": 0})[0] == {}
    assert [e for e in events(cfg, "w1", A, n2) if e["t"] == "ice"] == []
    assert TL.sig(cfg, "lead1", k, "ice", B, {"candidate": VIA, "sdpMid": "0", "sdpMLineIndex": 0})[0] == {}
    assert TL.sig(cfg, "lead1", k, "ice", B, {"candidate": "", "sdpMid": "0", "sdpMLineIndex": 0})[0] == {}
    assert [e["data"]["candidate"] for e in events(cfg, "w1", A, n2) if e["t"] == "ice"] == [VIA, ""]
    assert TL.sig(cfg, "lead1", k, "ice", B, {"candidate": None})[0] is None
    assert TL._cand_ok("") and TL._cand_ok(VIA) and not TL._cand_ok(HOST) and not TL._cand_ok("candidate:9 1 udp 1 192.0.2.1 9")
    assert not TL._cand_ok("candidate:4 1 udp 1 192.0.2.1 9 typ prflx")


def test_relay_off_as_before(cfg, monkeypatch):
    relay_cfg(cfg, monkeypatch, relay=False)
    assert TL.relay_now(cfg) is None                                                    # no ring on the button, no question
    cid = dm(cfg)
    r, _ = TL.start(cfg, "w1", cid, A)
    assert r["relay"] is False and any(u.startswith("stun:") for s in r["ice"] for u in s["urls"])
    k = r["call"]
    TL.sig(cfg, "lead1", k, "accept", B, None)
    n = TL._st(cfg)["seq"]
    assert TL.sig(cfg, "lead1", k, "ice", B, {"candidate": HOST, "sdpMid": "0", "sdpMLineIndex": 0})[0] == {}
    assert [e["data"]["candidate"] for e in events(cfg, "w1", A, n) if e["t"] == "ice"] == [HOST]


def test_the_relay_does_not_answer(cfg, monkeypatch):
    relay_cfg(cfg, monkeypatch, answer=None)
    cid = dm(cfg)
    n0 = TL.poll(cfg, "lead1", -1, B)["n"]
    r, _ = TL.start(cfg, "w1", cid, A)                                                  # people must reach each other: the direct way, said openly
    assert r and r["relay"] is False and r["dir"] is True and r["ice"] == [{"urls": ["stun:stun.cloudflare.com:3478"]}]
    assert TL.poll(cfg, "lead1", n0, B)["ring"]["dir"] is True
    relay_cfg(cfg, monkeypatch, answer=None, direct_ok=False)                           # the strict way: no call without the relay
    r, err = TL.start(cfg, "w1", cid, A)
    assert r is None and err == TL.TEXT["en"]["no_relay"]
    assert not TL.busy(cfg, "w1") and TL.poll(cfg, "lead1", -1, B)["ring"] is None


def test_the_way_of_a_call_does_not_change(cfg, monkeypatch):
    relay_cfg(cfg, monkeypatch)
    cid = dm(cfg)
    r, _ = TL.start(cfg, "w1", cid, A)
    k = r["call"]
    monkeypatch.setattr(TL, "FETCH", lambda kt: (_ for _ in ()).throw(OSError("no network TEST")))
    TL._st(cfg)["ice"] = (0, None)                                                      # the relay is gone before the answer
    a, err = TL.sig(cfg, "lead1", k, "accept", B, None)
    assert a is None and err == TL.TEXT["en"]["no_relay"] and not TL.busy(cfg, "w1")    # shown as protected — never quietly direct
    TL.reset(cfg)
    monkeypatch.setattr(TL, "FETCH", lambda kt: (_ for _ in ()).throw(OSError("no network TEST")))
    r, _ = TL.start(cfg, "w1", cid, A)
    k = r["call"]
    monkeypatch.setattr(TL, "FETCH", lambda kt: RELAY)                                  # the relay is back before the answer
    a, _ = TL.sig(cfg, "lead1", k, "accept", B, None)
    assert a["relay"] is False and a["dir"] is True                                     # shown as ordinary — stays ordinary


def test_before_the_call(cfg, monkeypatch):
    assert TL.relay_now(cfg) is None and TL.poll(cfg, "w1", -1, A)["rel"] is None       # no relay is set — nothing to show
    relay_cfg(cfg, monkeypatch)
    assert TL.relay_now(cfg) in (None, True)                                            # asked in the background: not known yet, or just answered
    for _ in range(100):
        if not TL._st(cfg)["rel"]["busy"] and TL._st(cfg)["rel"]["t"]:
            break
        time.sleep(0.02)
    assert TL.relay_now(cfg) is True and TL.poll(cfg, "w1", -1, A)["rel"] is True
    monkeypatch.setattr(TL, "FETCH", lambda kt: (_ for _ in ()).throw(OSError("no network TEST")))
    TL._st(cfg)["ice"] = (0, None)
    TL._st(cfg)["rel"]["t"] = 0
    TL.relay_now(cfg)
    for _ in range(100):
        if not TL._st(cfg)["rel"]["busy"] and TL._st(cfg)["rel"]["t"]:
            break
        time.sleep(0.02)
    assert TL.relay_now(cfg) is False
    js = TL._JS
    assert "iceTransportPolicy:'relay'" in js and "REL===false&&!confirm(L.dir_q)" in js and "ver:'1.4'" in js
    assert "fcd" in js


# ------------------------------------------------------------------ the page and the server
def test_on_the_page(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        cid = dm(cfg)
        page = req("GET", "/m/chat/c?id=" + cid)[1].decode()
        assert 'id="fcb"' in page and 'class="top stk"' in page and "fkCall" in page and "/m/chat/call/poll" in page
        assert "position:sticky;top:var(--fkt,0px)" in page and "--fkt" in page          # the top line stays in sight
        team = req("GET", "/m/chat/c?id=all")[1].decode()
        assert 'id="fcb"' not in team and 'class="top stk"' in team and "fkCall" in team   # no group calls; an incoming call is still seen
        assert "fkCall" in req("GET", "/m/chat")[1].decode() and "fkCall" in req("GET", "/m")[1].decode()
        assert "!(window.fkCall&&fkCall.busy())" in req("GET", "/m")[1].decode()         # the page does not reload itself during a call
        dev = "&dev=" + A
        assert req("GET", "/m/chat/call/poll?after=-1" + dev)[0] == 403                  # only the page's own request
        st, body, _ = req("GET", "/m/chat/call/poll?after=-1" + dev, headers={"X": "1"})
        assert st == 200 and json.loads(body) == {"ok": True, "n": 0, "ev": [], "ring": None, "rel": None}
        assert req("GET", "/m/chat/call/poll?after=-1&dev=x", headers={"X": "1"})[0] == 400
        assert req("POST", "/m/chat/call/start", body={"id": cid, "dev": A}, headers={"Origin": "https://evil.example"})[0] == 403
        st, body, _ = req("POST", "/m/chat/call/start", body={"id": cid, "dev": A, "v": True})
        r = json.loads(body)
        assert st == 200 and r["ok"] and r["v"] is True and r["to"] == "Jānis"
        st, body, _ = req("GET", "/m/chat/call/poll?after=0&dev=" + B, who="lead1", headers={"X": "1"})
        assert json.loads(body)["ring"]["from"] == "Pēteris"
        assert req("POST", "/m/chat/call/sig", who="boss", body={"call": r["call"], "t": "end", "dev": B})[0] == 400   # not their call
        assert req("POST", "/m/chat/call/sig", who="lead1", body={"call": r["call"], "t": "decline", "dev": B})[0] == 200
        assert req("POST", "/m/chat/call/start", who="boss", body={"id": cid, "dev": A})[0] == 400
        assert req("POST", "/m/chat/call/sig", raw=b"x" * 50000)[0] == 400 and req("POST", "/m/chat/call/nope", body={})[0] == 404
        cfg["channels"]["chat"]["calls"]["enabled"] = False
        assert req("GET", "/m/chat/call/poll?after=-1" + dev, headers={"X": "1"})[0] == 404
        page = req("GET", "/m/chat/c?id=" + cid)[1].decode()
        assert 'id="fcb"' not in page and "fkCall.call" not in page and 'class="top stk"' in page
    finally:
        srv.shutdown()


def test_texts_in_three_languages():
    assert set(TL.TEXT) == {"en", "ru", "lv"}
    for k in ("ru", "lv"):
        assert set(TL.TEXT[k]) == set(TL.TEXT["en"]) and set(TL.TEXT[k]["js"]) == set(TL.TEXT["en"]["js"])
    used = set(re.findall(r"\bL\.([a-z_]+)\b", TL._JS)) - {"forEach", "length"}
    assert used == set(TL.TEXT["en"]["js"])
    assert not re.search("[А-Яа-яĀ-ž]", TL._JS)                                          # every word of the page comes from the texts


# ------------------------------------------------------------------ what is kept: one service line, nothing else
def test_statement_nothing_but_a_service_line(cfg):
    cid, k = connect(cfg)
    TL.sig(cfg, "w1", k, "end", A, None)
    with open(os.path.join(ROOT, "scripts", "team_calls.py"), encoding="utf-8") as f:
        src = f.read()
    body = src.split("def main(", 1)[0]
    assert "print(" not in body and ".log(" not in body and "import logging" not in src and 'get("User-Agent")' not in src and "userAgent" not in src   # the browser's name is never read
    assert "CREATE TABLE" not in src and "open(" not in body.replace("urlopen(", "")     # no table, no file
    assert re.findall(r"https?://[\w.\-]+", src) == ["https://rtc.live.cloudflare.com"]  # the one outside address: the relay, only when asked for
    assert sorted(os.listdir(TC.home(cfg))) == ["chat.db"]
    assert "sdp" not in inspect.getsource(TL._line) and "data" not in inspect.getsource(TL._line)
    with open(os.path.join(ROOT, "docs", "DATA_AND_LOGS.md"), encoding="utf-8") as f:
        doc = f.read()
    for word in ("Call · 2:15", "never pass through the company's computer", "`team_calls.py`", "STUN"):
        assert word in doc, word
    with open(os.path.join(ROOT, "config", "config.example.yaml"), encoding="utf-8") as f:
        assert re.search(r"calls: *\{enabled: false", f.read())


# ------------------------------------------------------------------ the face of the other person stays free during a video call
def test_video_call_frees_the_face():
    js = TL._JS
    assert "r.videoWidth>0" in js                                   # frames decide, not only the muted flag
    assert "cmp=on2||!!(S&&S.v&&S.st==='live')" in js and "flex-end" in js   # talking: name, time, buttons small at the bottom
    assert "env(safe-area-inset-bottom)" in js and "env(safe-area-inset-top)" in js
    assert "HID=HID?0:1" in js                                      # a tap on the video hides or shows the panel
    assert "L.peer_nocam" in js
    for k in ("en", "ru", "lv"):
        assert TL.TEXT[k]["js"]["peer_nocam"]
    assert "HID=0;clearTimeout(HT);HT=0;hid();box.style.background='rgba(26,54,93,.97)'" in js   # the end of the call brings the usual look back
    assert "function hide4()" in js and "4000" in js                # the panel goes away by itself after 4 s of video
    assert "pc.onconnectionstatechange=function(){" in js           # a second sign of «connected»: the screen never stays on «Waiting…»
