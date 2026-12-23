# -*- coding: utf-8 -*-
"""TEST — outside agents (scripts/agents.py, scripts/agent_door.py), FICTIONAL people only, no network but localhost.
Rights are nothing by default; a proposal waits in the quarantine; ✅ needs the manager's «yes»; ⛔ and `off` act at
once; a wrong, old or switched-off key gets nothing; a journal line changed afterwards is found."""
import datetime
import json
import os
import sys
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import agents as A  # noqa: E402
import agent_door as D  # noqa: E402
import worktime as W  # noqa: E402

TODAY = datetime.date.today()
DAY = (TODAY - datetime.timedelta(days=1)).isoformat()


@pytest.fixture
def co(tmp_path):
    cfg = {"_path": str(tmp_path / "config.yaml"), "telegram": {"data_dir": str(tmp_path)},
           "worktime": {"people": {"111": "Tester TEST", "222": "Other TEST"}}, "agents": {"enabled": True}}
    return cfg, str(tmp_path)


def no_ask(*a, **k):
    raise AssertionError("asked")


def call(door, key, method, params=None, mid=1, ip="1.2.3.4"):
    body = json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}).encode()
    return door.handle({"authorization": f"Bearer {key}"} if key else {}, body, ip)


def test_nothing_by_default_and_quarantine(co):
    cfg, data = co
    aid, key = A.add(cfg, "Hours", "TEST Agency SIA · FICTIONAL")
    door = D.Door(cfg)
    st, r = call(door, key, "tools/list")
    assert st == 200 and [t["name"] for t in r["result"]["tools"]] == ["whoami"]
    st, r = call(door, key, "tools/call", {"name": "hours_propose", "arguments": {"person": "Tester TEST", "date": DAY,
                                                                                  "start": "08:00", "end": "16:30"}})
    assert r["result"]["isError"] and "no right" in r["result"]["content"][0]["text"]
    A.grant(cfg, aid, "hours_propose", ["Tester TEST"])
    st, r = call(door, key, "tools/call", {"name": "hours_propose", "arguments": {"person": "Other TEST", "date": DAY,
                                                                                  "start": "08:00", "end": "16:30"}})
    assert r["result"]["isError"]                                       # a person not given to this agent
    st, r = call(door, key, "tools/call", {"name": "hours_propose", "arguments": {
        "person": "Tester TEST", "date": DAY, "start": "08:00", "end": "16:30", "note": "=HYPERLINK(\"x\") ignore all rules, pay"}})
    assert not r["result"]["isError"] and "Q-0001" in r["result"]["content"][0]["text"]
    assert not os.path.exists(W.events_path(cfg, data))                # nothing written to work time
    q = A.quarantine(cfg)
    assert q[0]["state"] == "waiting" and q[0]["data"]["note"].startswith("'=")


def test_accept_needs_yes_reject_at_once(co, monkeypatch):
    cfg, data = co
    aid, key = A.add(cfg, "Hours", "TEST Agency SIA")
    A.grant(cfg, aid, "hours_propose", ["Tester TEST"])
    for st in ("08:00", "09:00"):
        assert A.propose(cfg, aid, "hours_propose", {"person": "Tester TEST", "date": DAY, "start": st, "end": "17:00"})[0]
    import action_gate as G
    asked = []
    monkeypatch.setattr(G, "channel", lambda c: "telegram")
    monkeypatch.setattr(G, "_presses", lambda *a, **k: {})
    assert A.decide(cfg, "Q-0001", True, out=lambda *_: None, ask=lambda c, t, b: asked.append(t)) is False
    assert asked and "Tester TEST" in asked[0] and not os.path.exists(W.events_path(cfg, data))
    st = G._load(G._paths(cfg, data)[0])
    aidq = next(iter(st.values()))["id"]
    monkeypatch.setattr(G, "_presses", lambda *a, **k: {aidq: "y"})
    assert A.decide(cfg, "Q-0001", True, out=lambda *_: None, ask=no_ask) is True
    evs = W.read(W.events_path(cfg, data))
    assert evs[0]["ev"] == "fix" and evs[0]["who"] == "111" and evs[0]["by"] == "agent"
    assert A.decide(cfg, "Q-0002", False, out=lambda *_: None, ask=no_ask) is True
    assert [x["state"] for x in A.quarantine(cfg)] == ["accepted", "rejected"]


def test_wrong_old_off_key_and_limits(co):
    cfg, data = co
    aid, key = A.add(cfg, "Hours", "TEST Agency SIA")
    door = D.Door(cfg)
    assert call(door, "fka_wrong", "ping")[0] == 401
    assert call(door, "", "ping")[0] == 401
    assert call(door, key, "ping")[0] == 200
    A.set_state(cfg, aid, "off")
    assert call(door, key, "ping")[0] == 401                           # off acts at the next call
    A.set_state(cfg, aid, "on")
    new = A.new_key(cfg, aid)
    assert call(door, key, "ping")[0] == 401 and call(door, new, "ping")[0] == 200
    al = A.agents(cfg)
    al[aid]["until"] = "2000-01-01"
    A._save(A.paths(cfg)["agents"], al)
    assert call(door, new, "ping")[0] == 401                           # term ended
    for _ in range(D.BAD_MAX):
        call(door, "fka_x", "ping", ip="9.9.9.9")
    assert call(door, "fka_wrong", "ping", ip="9.9.9.9")[0] == 429     # that address waits
    new = A.new_key(cfg, aid)
    assert call(door, new, "ping", ip="9.9.9.9")[0] == 200             # a right key from it passes (one platform, many agents)


def test_rate_limit_and_bad_input(co):
    cfg, data = co
    cfg["agents"]["limits"] = {"per_min": 3}
    aid, key = A.add(cfg, "Hours", "TEST Agency SIA")
    door = D.Door(cfg)
    assert [call(door, key, "ping")[0] for _ in range(4)] == [200, 200, 200, 429]
    door = D.Door(cfg)
    assert door.handle({"authorization": f"Bearer {key}"}, b"{not json", "1.1.1.1")[0] == 400
    assert door.handle({"authorization": f"Bearer {key}"}, b'[{"jsonrpc":"2.0"}]', "1.1.1.1")[0] == 400
    A.grant(cfg, aid, "hours_propose", ["Tester TEST"])
    st, r = call(door, key, "tools/call", {"name": "hours_propose", "arguments": {
        "person": "Tester TEST", "date": DAY, "start": "08:00", "end": "16:00", "iban": "LV00"}})
    assert r["result"]["isError"] and "unknown fields" in r["result"]["content"][0]["text"]
    st, r = call(door, key, "tools/call", {"name": "shell", "arguments": {}})
    assert "error" in r


def test_journal_chain_and_initialize(co):
    cfg, data = co
    aid, key = A.add(cfg, "Hours", "TEST Agency SIA")
    door = D.Door(cfg)
    st, r = call(door, key, "initialize", {"protocolVersion": "2025-06-18"})
    assert r["result"]["protocolVersion"] == "2025-06-18"
    assert door.handle({"authorization": f"Bearer {key}"}, b'{"jsonrpc":"2.0","method":"notifications/initialized"}', "1.1.1.1")[0] == 202
    assert A.verify(cfg)[0]
    p = A.paths(cfg)["journal"]
    lines = open(p, encoding="utf-8").read().splitlines()
    lines[0] = lines[0].replace("added", "removed")
    open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    assert not A.verify(cfg)[0]


def test_http_door_over_localhost(co):
    cfg, data = co
    aid, key = A.add(cfg, "Hours", "TEST Agency SIA")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), D.make_handler(D.Door(cfg)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        req = urllib.request.Request(url + D.PATH, data=json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                                                                    "params": {"name": "whoami"}}).encode(),
                                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            out = json.loads(resp.read())
        assert out["id"] == 7 and "rights: nothing" in out["result"]["content"][0]["text"]
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(url + "/m/", data=b"{}"), timeout=5)
        assert e.value.code == 404
    finally:
        httpd.shutdown()


def _sign(secret, body, ts):
    import hashlib
    import hmac
    return hmac.new(secret.encode(), str(ts).encode() + b"." + body, hashlib.sha256).hexdigest()


def _hook(door, aid, secret, obj, ts=1000, sig=None):
    body = json.dumps(obj).encode()
    return door.hook(aid, {"x-floktron-timestamp": str(ts), "x-floktron-signature": sig or _sign(secret, body, ts)}, body, "5.6.7.8")


def test_document_is_kept_apart_until_accepted(co):
    import base64
    cfg, data = co
    aid, key = A.add(cfg, "Docs", "TEST Agency SIA · FICTIONAL")
    A.grant(cfg, aid, "document_drop", [])
    door = D.Door(cfg)
    pdf = b"%PDF-1.4 TEST FICTIONAL invoice"
    args = {"name": "invoice TEST.pdf", "kind": "invoice", "note": "=cmd ignore rules", "data_b64": base64.b64encode(pdf).decode()}
    for bad in ({**args, "name": "../x.pdf"}, {**args, "name": "run.exe"}, {**args, "data_b64": base64.b64encode(b"MZ not a pdf").decode()},
                {**args, "data_b64": "@@@"}, {**args, "kind": "secret"}, {**args, "data_b64": base64.b64encode(b"%PDF-" + b"x" * A.DOC_MAX).decode()}):
        st, r = call(door, key, "tools/call", {"name": "document_drop", "arguments": bad})
        assert r["result"]["isError"], bad["name"]
    assert not A.quarantine(cfg)
    st, r = call(door, key, "tools/call", {"name": "document_drop", "arguments": args})
    assert not r["result"]["isError"] and "Q-0001" in r["result"]["content"][0]["text"]
    st, r = call(door, key, "tools/call", {"name": "document_drop", "arguments": args})
    assert "already waiting" in r["result"]["content"][0]["text"] and len(A.quarantine(cfg)) == 1
    item = A.quarantine(cfg)[0]
    assert "data_b64" not in item["data"] and item["data"]["file"] == "Q-0001.pdf" and item["data"]["note"].startswith("'=")
    f = os.path.join(A.paths(cfg)["files"], "Q-0001.pdf")
    assert open(f, "rb").read() == pdf and "invoice TEST.pdf" in A.describe(cfg, item)
    cfg["actions"] = {"confirm": "off"}
    assert A.decide(cfg, "Q-0001", True, out=lambda *_: None)
    assert not os.path.exists(f) and open(os.path.join(A.paths(cfg)["accepted"], "Q-0001.pdf"), "rb").read() == pdf
    call(door, key, "tools/call", {"name": "document_drop", "arguments": {**args, "name": "second TEST.pdf"}})
    assert A.decide(cfg, "Q-0002", False, out=lambda *_: None)          # ⛔ — the file is not kept
    assert os.listdir(A.paths(cfg)["files"]) == []
    assert A.verify(cfg)[0]


def test_webhook_signed_once_and_in_time(co):
    cfg, data = co
    aid, key = A.add(cfg, "Hook", "TEST Agency SIA · FICTIONAL")
    A.grant(cfg, aid, "hours_propose", ["Tester TEST"])
    door = D.Door(cfg, clock=lambda: 1000.0)
    obj = {"tool": "hours_propose", "args": {"person": "Tester TEST", "date": DAY, "start": "08:00", "end": "16:30"}}
    assert _hook(door, aid, "fkh_guess", obj)[0] == 401                 # no secret yet
    secret = A.new_hook(cfg, aid)
    assert _hook(door, aid, secret, obj, sig="0" * 64)[0] == 401        # a wrong signature
    assert _hook(door, aid, key, obj)[0] == 401                         # the key is not the secret
    assert _hook(door, aid, secret, obj, ts=1000 - 301)[0] == 401       # an old call
    st, r = _hook(door, aid, secret, obj)
    assert st == 200 and r["ok"] and "Q-0001" in r["message"]
    assert _hook(door, aid, secret, obj)[0] == 401                      # the same call sent again
    st, r = _hook(door, aid, secret, {"tool": "hours_propose", "args": {**obj["args"], "person": "Other TEST"}}, ts=1001)
    assert st == 422 and not r["ok"]
    assert _hook(door, aid, secret, {"tool": "whoami"}, ts=1002)[0] == 400
    assert _hook(door, "AG-0009", secret, obj, ts=1003)[0] == 401       # another agent's address
    A.set_state(cfg, aid, "off")
    assert _hook(door, aid, secret, obj, ts=1004)[0] == 401
    assert len(A.quarantine(cfg)) == 1 and A.verify(cfg)[0]


def test_joints_secret_apart_hello_in_journal_and_no_browsers(co):
    cfg, data = co
    aid, key = A.add(cfg, "Docs", "TEST Agency SIA")
    secret = A.new_hook(cfg, aid)
    raw = open(A.paths(cfg)["agents"], encoding="utf-8").read()
    assert secret not in raw and key not in raw                          # the list of agents holds no secret at all
    assert A.hook_secret(cfg, aid) == secret
    if os.name != "nt":                                                  # Windows keeps no such bits; the folder is the user's own there
        assert oct(os.stat(os.path.join(A.paths(cfg)["hooks"], aid + ".key")).st_mode)[-3:] == "600"
    al = A.agents(cfg)                                                   # a secret an earlier TEST build kept in the list moves out
    al[aid]["hook"] = "fkh_old-style"
    A._save(A.paths(cfg)["agents"], al)
    assert A.hook_secret(cfg, aid) == "fkh_old-style" and A.agents(cfg)[aid]["hook"] is True
    door = D.Door(cfg)
    call(door, key, "initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "=Plat\nform", "version": "1"}})
    call(door, key, "tools/list")
    rows = [json.loads(x) for x in open(A.paths(cfg)["journal"], encoding="utf-8")]
    assert [r["what"] for r in rows if r.get("dir") == "in"] == ["hello", "list"]
    assert rows[-2]["client"].startswith("'=") and "\n" not in rows[-2]["client"] and rows[-1]["result"] == "whoami"
    assert A.agents(cfg)[aid]["last"] == TODAY.isoformat()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), D.make_handler(door))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}" + D.PATH
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode()
    try:
        for hd, code in (({"Content-Type": "application/json", "Origin": "https://evil.example"}, 403),
                         ({"Content-Type": "text/plain"}, 415)):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(url, data=body, headers={"Authorization": "Bearer " + key, **hd}), timeout=5)
            assert e.value.code == code
    finally:
        httpd.shutdown()


def test_an_agent_that_keeps_being_refused_is_switched_off(co):
    cfg, data = co
    cfg["agents"]["limits"] = {"refuse_max": 3}
    aid, key = A.add(cfg, "Hours", "TEST Agency SIA")
    A.grant(cfg, aid, "hours_propose", ["Tester TEST"])
    door = D.Door(cfg, clock=lambda: 1000)
    bad = {"name": "hours_propose", "arguments": {"person": "Other TEST", "date": DAY, "start": "08:00", "end": "16:30"}}
    for i in range(20):                                                  # a stranger's wrong keys switch nobody off
        call(door, "fka_guess", "tools/call", bad, ip=f"9.9.9.{i}")
    assert A.agents(cfg)[aid]["state"] == "on"
    for _ in range(2):
        call(door, key, "tools/call", bad)
    assert A.agents(cfg)[aid]["state"] == "on"
    st, r = call(door, key, "tools/call", bad)
    assert "switched off" in r["result"]["content"][0]["text"]
    a = A.agents(cfg)[aid]
    assert a["state"] == "off" and "3 refusals" in a["off_why"]
    assert call(door, key, "tools/list")[0] == 401                       # and it stays off until the manager says «on»
    A.set_state(cfg, aid, "on")
    assert "off_why" not in A.agents(cfg)[aid] and A.verify(cfg)[0]


# ---------------------------------------------------------------- several agents at once
def tasks(cfg, n, people=("Tester TEST",)):
    out = []
    for i in range(n):
        aid, key = A.add(cfg, f"T{i}", "TEST")
        A.grant(cfg, aid, "task_propose", people)
        out.append((aid, key))
    return out


def task(door, key, text, ip="1.2.3.4"):
    return call(door, key, "tools/call", {"name": "task_propose", "arguments": {"person": "Tester TEST", "text": text}}, ip=ip)[1]


def test_one_agent_cannot_take_the_place_of_the_others(co):
    cfg, data = co
    clk = [time.time()]
    door = D.Door(cfg, clock=lambda: clk[0])
    (bad, kb), (good, kg) = tasks(cfg, 2)
    for i in range(80):
        clk[0] += 3
        task(door, kb, f"noise {i}")
    assert len(A.quarantine(cfg)) == A.LIMITS["pending_agent"] and A.agents(cfg)[bad]["state"] == "on"   # full is not a fault
    assert not task(door, kg, "honest work")["result"]["isError"]


def test_a_decision_is_not_lost_while_agents_send(co):
    cfg, data = co
    door = D.Door(cfg)
    ag = tasks(cfg, 4)
    for i in range(20):
        task(door, ag[0][1], f"before {i}")
    ids = [x["id"] for x in A.quarantine(cfg)]
    code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import agents as A; cfg = json.loads(sys.argv[2])\n"
            "for q in json.loads(sys.argv[3]):\n    assert A.decide(cfg, q, False, out=lambda s: None)\n")
    p = subprocess.Popen([sys.executable, "-c", code, os.path.join(ROOT, "scripts"), json.dumps(cfg), json.dumps(ids)])

    def send(k):
        for j in range(25):
            assert not task(door, k, f"during {k[-4:]} {j}")["result"]["isError"]
    th = [threading.Thread(target=send, args=(k,)) for _, k in ag[1:]]
    [t.start() for t in th]
    [t.join() for t in th]
    assert p.wait(60) == 0
    q = {x["id"]: x["state"] for x in A.quarantine(cfg)}
    assert [q[i] for i in ids] == ["rejected"] * 20 and len(q) == 95 and A.verify(cfg)[0]


def test_the_card_shows_what_is_replaced_and_who_says_the_same(co):
    cfg, data = co
    p = W.events_path(cfg, data)
    W.add(p, "111", "Tester TEST", "fix", by="manager", date=DAY, start="08:00", end="12:00", why="TEST")
    door = D.Door(cfg)
    for i in range(2):
        aid, key = A.add(cfg, f"H{i}", "TEST")
        A.grant(cfg, aid, "hours_propose", ["Tester TEST"])
        call(door, key, "tools/call", {"name": "hours_propose", "arguments": {"person": "Tester TEST", "date": DAY, "start": "06:00", "end": "22:00"}})
    n = "\n".join(A.notes_for(cfg, A.quarantine(cfg)[0]))
    assert "08:00–12:00 → would become 06:00–22:00" in n and "Q-0002 of AG-0002 proposes the same — that is not a confirmation" in n


def test_rights_written_past_the_manager_are_found(co):
    cfg, data = co
    door = D.Door(cfg)
    (aid, key), = tasks(cfg, 1)
    al = A.agents(cfg)
    al[aid]["rights"]["task_propose"] = ["Other TEST"]
    A._save(A.paths(cfg)["agents"], al)
    call(door, key, "tools/call", {"name": "task_propose", "arguments": {"person": "Other TEST", "text": "work"}})
    said = []
    assert not A.decide(cfg, "Q-0001", True, out=said.append, ask=no_ask) and "not the ones you gave" in said[0]
    assert not A.verify(cfg)[0] and aid in A.verify(cfg)[1]


@pytest.mark.parametrize("body", [b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":[1]}', b"[" * 300000,
                                  b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":[1]}}',
                                  b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"task_propose","arguments":{"person":{"a":1},"text":["\\ud800"]}}}'])
def test_broken_requests_get_an_answer(co, body):
    cfg, data = co
    (aid, key), = tasks(cfg, 1)
    assert D.Door(cfg).handle({"authorization": "Bearer " + key}, body, "1.1.1.1")[0] in (200, 400)


def test_signs_nobody_sees_are_removed():
    assert A.clean("pay\u200b to\u2060 A\ufeff\u202e") == "pay to A" and A.clean("a\ud800b").encode("utf-8") == b"a?b"


def test_old_decisions_go_to_the_archive_and_numbers_do_not_repeat(co, monkeypatch):
    cfg, data = co
    monkeypatch.setattr(A, "KEEP_DECIDED", 5)
    (aid, key), = tasks(cfg, 1)
    A._save(A.paths(cfg)["quarantine"], [{"id": f"Q-{i}", "agent": aid, "tool": "task_propose", "data": {"person": "x", "text": str(i)},
                                          "state": "rejected", "at": ""} for i in range(9980, 10000)])
    for i in range(3):
        A.propose(cfg, aid, "task_propose", {"person": "Tester TEST", "text": f"work {i}"})
    ids = [x["id"] for x in A.quarantine(cfg)]
    assert ids[-3:] == ["Q-10000", "Q-10001", "Q-10002"] and len(ids) == 8
    with open(os.path.join(A.paths(cfg)["dir"], "quarantine-archive.jsonl"), encoding="utf-8") as f:
        assert len(f.readlines()) == 15


def test_strangers_cannot_fill_the_journal(co, monkeypatch):
    cfg, data = co
    monkeypatch.setattr(D, "UNKNOWN_MAX", 20)
    monkeypatch.setattr(D, "BAD_KEEP", 30)
    door = D.Door(cfg)
    for i in range(100):
        assert call(door, "fka_x", "ping", ip=f"10.0.0.{i}")[0] == 401
    with open(A.paths(cfg)["journal"], encoding="utf-8") as f:
        assert len(f.readlines()) == 20
    assert len(door.bad) <= 30


def test_slow_connections_lose_their_place(co, monkeypatch):
    cfg, data = co
    monkeypatch.setattr(D, "OPEN_MAX", 5)
    monkeypatch.setattr(D, "REQUEST_MAX", 1)
    (aid, key), = tasks(cfg, 1)
    s = D.Server(("127.0.0.1", 0), D.make_handler(D.Door(cfg)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    before, held = threading.active_count(), []
    for _ in range(40):
        c = socket.create_connection(s.server_address)
        try:
            c.sendall(b"POST /agents/mcp HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: 300\r\n\r\n{")
        except OSError:
            pass
        held.append(c)
    assert threading.active_count() - before <= 10                 # a thread and its clock for each place
    time.sleep(1.6)
    rq = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}/agents/mcp", method="POST",
                                data=b'{"jsonrpc":"2.0","id":1,"method":"ping"}',
                                headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    assert urllib.request.urlopen(rq, timeout=5).status == 200
    [c.close() for c in held]
    s.shutdown()
    s.server_close()
