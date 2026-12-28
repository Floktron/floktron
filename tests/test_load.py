# -*- coding: utf-8 -*-
"""0.55.2 — a company of 50 people: what used to fall over under load or could be pressed by the wrong person.
TEST · FICTIONAL — fictional people, a temporary folder, a server on 127.0.0.1, no network. The full load test with
numbers is scripts/load_test.py (docs/LOAD_TEST.md); these are the quick locks that keep the fixes in place."""
import http.client
import json
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import page_guard as PG  # noqa: E402
import task_notice as TN  # noqa: E402
import team_chat as TC  # noqa: E402
import load_test as LT  # noqa: E402

HOST = "tasks.fictional.example"


def make_cfg(tmp_path, workers=50, guard=None, chat=None):
    people = {"boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True, "time": True},
              "lead": {"name": "Jānis TEST (fictional)", "channel": "web", "chat": True, "role": "lead", "team": "Site TEST", "reports_to": "boss", "tasks": False}}
    for i in range(workers):
        people[f"w{i}"] = {"name": f"Worker{i} TEST (fictional)", "channel": "web", "chat": True, "team": "Site TEST", "reports_to": "lead",
                           "time": True, "tasks": False}
    return {"_path": str(tmp_path / "config.yaml"), "_outbox": str(tmp_path / "out"), "company": {"language": "en", "name": "FICTIONAL SIA TEST"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
            "worktime": {"enabled": True, "file": str(tmp_path / "data" / "worktime.jsonl")},
            "channels": {"enabled": True, "people": people,
                         "web": {"port": 0, "public_url": "https://" + HOST, "guard": guard if guard is not None else {"enabled": False}, "passkey": {"required": False}},
                         "chat": dict({"enabled": True, "dir": str(tmp_path / "chat")}, **(chat or {}))}}


def serve(cfg, monkeypatch):
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    (os.makedirs(cfg["_outbox"], exist_ok=True))
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(who, method, path, body=None, ip=None):
        h = {"Host": HOST if ip else "127.0.0.1", "Cookie": "fk_k=" + C.people(cfg)[who]["key"], "X-Floktron-Key": C.people(cfg)[who]["key"]}
        if ip:
            h.update({"Cf-Ray": "t", "Cf-Connecting-Ip": ip})
        if body is not None:
            h["Content-Type"] = "application/json"
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
        cn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
        r = cn.getresponse()
        return r.status, r.read()
    return srv, req


def test_a_worker_cannot_press_the_managers_decision(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, workers=3)
    srv, req = serve(cfg, monkeypatch)
    try:
        assert req("w1", "POST", "/m/act", {"k": "prospect:P-0001", "ans": "n"})[0] == 403        # not in w1's feed
        assert req("w1", "POST", "/m/act", {"k": "gw:GW-0003", "ans": "u"})[0] == 403
        C.deliver(cfg, "TEST: a new client (fictional)", [[{"text": "✅", "callback_data": "fk:prospect:P-0002:y"},
                                                          {"text": "⛔", "callback_data": "fk:prospect:P-0002:n"}]], lambda t, m: "", outbox=cfg["_outbox"])
        assert req("boss", "POST", "/m/act", {"k": "prospect:P-0002", "ans": "y"})[0] == 200      # in the manager's own feed
        assert req("w1", "POST", "/m/act", {"k": "prospect:P-0002", "ans": "n"})[0] == 403        # workers have tasks: false
    finally:
        srv.shutdown()
    # the second lock: a line in the journal from someone who does not get these tasks never changes the sheet
    C.record(cfg, "prospect", "P-0003", "n", "web", "w2")
    C.record(cfg, "prospect", "P-0004", "n", "telegram-team", "w2", chat="999")
    acts, _ = TN.read_actions(TN.actions_path(cfg), 0, "prospect", cfg=cfg)
    assert [a["key"] for a in acts] == ["P-0002"]


def test_fifty_people_tap_start_in_one_second(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, guard={})                       # the guard with its defaults, requests from outside
    srv, req = serve(cfg, monkeypatch)
    res = []
    try:
        th = [threading.Thread(target=lambda i=i: res.append(req(f"w{i}", "POST", "/m/time", {"action": "start", "at": int(time.time() * 1000)},
                                                                   ip="198.51.100.7")[0])) for i in range(50)]   # one site Wi-Fi
        [t.start() for t in th]
        [t.join() for t in th]
    finally:
        srv.shutdown()
    assert res.count(200) == 50, res
    assert CW.Server.request_queue_size >= 128


def test_one_wifi_is_not_one_person(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, workers=5, guard={"per_person_min": 3, "per_ip_min": 3})
    srv, req = serve(cfg, monkeypatch)
    try:
        assert [req("w0", "GET", "/m", ip="198.51.100.7")[0] for _ in range(4)] == [200, 200, 200, 429]
        assert all(req(f"w{i}", "GET", "/m", ip="198.51.100.7")[0] == 200 for i in range(1, 5))      # the crew mates on the same Wi-Fi
    finally:
        srv.shutdown()
    g = PG.Guard(make_cfg(tmp_path, workers=50, guard={}))
    assert max(g.g["all_min"], g.g["all_per_person"] * g._n_people()) >= 52 * 40                   # the total grows with the team


def test_a_year_of_presses_is_read_once(tmp_path):
    cfg = make_cfg(tmp_path, workers=2)
    path = C.paths(cfg)["actions"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for n in range(60000):
            f.write(json.dumps({"ts": "2026-01-01 08:00", "kind": "chat", "key": f"c-{n:08x}", "ans": "y"}) + "\n")
    assert len(C.answered(cfg)) == 60000
    t0 = time.perf_counter()
    for _ in range(50):
        C.answered(cfg)
    assert time.perf_counter() - t0 < 0.5                                                        # 50 page refreshes, nothing re-read
    C.record(cfg, "chat", "c-00000001", "u", "web", "w0")
    C.record(cfg, "chat", "c-new", "n", "web", "w0")
    a = C.answered(cfg)
    assert ("chat", "c-00000001") not in a and a[("chat", "c-new")]["ans"] == "n"                 # new lines are seen at once
    os.remove(path)
    C.record(cfg, "chat", "c-fresh", "y", "web", "w0")
    assert list(C.answered(cfg)) == [("chat", "c-fresh")]                                          # a file made anew is read anew


def test_limits_per_receiver_and_per_conversation(tmp_path):
    cfg = make_cfg(tmp_path, workers=10, chat={"urgent": {"to_day": 4}, "questions": {"to_day": 3, "from_hour": 0, "to_hour": 24,
                                                                                         "days": [0, 1, 2, 3, 4, 5, 6]}, "conv_per_min": 15})
    TC.sync(cfg)
    tid = "t-" + TC._h("team|Site TEST")
    res = []
    for i in range(6):
        mid, _ = TC.post(cfg, f"w{i}", tid, "TEST · FICTIONAL urgent")
        res.append(TC.urgent(cfg, f"w{i}", mid, "boss"))
    assert res[:4] == [""] * 4 and "urgent message limit for today, 4" in res[4]
    q = []
    for i in range(6, 10):
        mid, _ = TC.post(cfg, f"w{i}", tid, "TEST · FICTIONAL question")
        q.append(TC.ask(cfg, f"w{i}", mid))
    assert q[:3] == [""] * 3 and "question limit" in q[3]
    sent = [TC.post(cfg, f"w{i % 10}", tid, "TEST · FICTIONAL flood")[1] for i in range(20)]
    assert "message limit" in sent[-1]                                                                # the conversation has a ceiling


def test_telegram_to_the_manager_once_a_minute():
    TC._TG.clear()
    assert TC._tg_batch("boss", "a", now=1000) == "a"
    assert TC._tg_batch("boss", "b", now=1010) == "" and TC._tg_batch("boss", "c", now=1020) == ""
    assert TC._tg_batch("boss", "d", now=1061) == "d\n(+2 …)"


def test_files_have_a_daily_amount(tmp_path):
    cfg = make_cfg(tmp_path, workers=1, chat={"day_mb": 1, "min_free_gb": 0})
    TC.sync(cfg)
    pdf = b"%PDF-1.4\n" + b"0" * 400000
    tid = "t-" + TC._h("team|Site TEST")
    assert TC.upload(cfg, "w0", tid, pdf, "a.pdf", "")[0] and TC.upload(cfg, "w0", tid, pdf, "b.pdf", "")[0]
    mid, err = TC.upload(cfg, "w0", tid, pdf, "c.pdf", "")
    assert not mid and "daily file limit" in err
    full = make_cfg(tmp_path / "full", workers=1, chat={"min_free_gb": 10 ** 9})
    TC.sync(full)
    assert "not enough space" in TC.upload(full, "w0", tid, pdf, "a.pdf", "")[1]


def test_slow_connections_are_closed():
    import inspect
    assert "timeout = 30" in inspect.getsource(CW.make_handler)


def test_the_load_test_runs(tmp_path):
    t, verdict = LT.scenario("forge", 1, 3)
    assert verdict.startswith("PASS")
    t, verdict = LT.scenario("rush", 6, 50)
    assert verdict.startswith("PASS"), (verdict, t)


# ---------------------------------------------------------------- 0.69.2: a company of 250 (small and medium business)
def test_page_key_finds_its_person_only(tmp_path):
    cfg = make_cfg(tmp_path, workers=250)
    P = C.people(cfg)
    assert C.by_key(cfg, P["w17"]["key"])["id"] == "w17"
    k = P["w17"]["key"]
    other = k[:-1] + ("y" if k[-1] == "x" else "x")      # a random key may itself end with «x» — then the «wrong» key was the right one
    assert C.by_key(cfg, other) is None and C.by_key(cfg, "") is None
    u = C.person(cfg, "w3")
    u["name"] = "changed"                                                                    # a copy — the shared map stays
    assert C.person(cfg, "w3")["name"] == "Worker3 TEST (fictional)"


def test_people_follow_a_new_key_and_a_changed_config(tmp_path):
    cfg = make_cfg(tmp_path, workers=5)
    old = C.people(cfg)["w1"]["key"]
    with C.request_scope():
        C.people(cfg)
        new = C.new_key(cfg, "w1")["key"]
        assert new != old and C.by_key(cfg, new)["id"] == "w1" and C.by_key(cfg, old) is None   # seen inside the same request
    cfg["channels"]["people"]["w2"]["name"] = "Renamed TEST"
    assert C.person(cfg, "w2")["name"] == "Renamed TEST"                                     # config changed in place — seen


def test_one_chat_refresh_reads_the_people_once(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, workers=250)
    TC.sync(cfg)
    tid = "t-" + TC._h("team|Site TEST")
    for i in range(40):
        TC.post(cfg, f"w{i}", tid, "TEST · FICTIONAL")
    reads = []
    real = C._read_json
    monkeypatch.setattr(C, "_read_json", lambda p: reads.append(p) or real(p))
    C._PEOPLE.clear()
    with C.request_scope():
        TC.messages(cfg, "w0", tid)
        TC.seen_state(cfg, "w0", tid)
        TC.counts(cfg, "w0")
    assert len([p for p in reads if p.endswith("channels_state.json")]) <= 1                 # was once per name shown (~200)


def test_crew_members_are_the_same_as_who_can_see(tmp_path):
    cfg = make_cfg(tmp_path, workers=12)
    ppl = cfg["channels"]["people"]
    ppl["head"] = {"name": "Head TEST", "channel": "web", "chat": True, "role": "head", "reports_to": "boss"}
    ppl["lead"]["reports_to"] = "head"
    ppl["lead2"] = {"name": "Lead2 TEST", "channel": "web", "chat": True, "role": "lead", "team": "Other TEST", "reports_to": "head"}
    for i in range(6, 12):
        ppl[f"w{i}"].update(team="Other TEST", reports_to="lead2")
    TC.sync(cfg)
    P = TC.people(cfg)
    for team in ("Site TEST", "Other TEST"):
        cv = TC.conv(cfg, "t-" + TC._h("team|" + team))
        assert sorted(TC.members(cfg, cv)) == sorted(i for i in P if TC.can_see(cfg, i, cv, P))
        with C.request_scope():
            assert sorted(TC.members(cfg, cv)) == sorted(i for i in P if TC.can_see(cfg, i, cv, P))
    assert "lead2" not in TC.members(cfg, TC.conv(cfg, "t-" + TC._h("team|Site TEST")))


def test_work_time_journal_is_read_once(tmp_path):
    import worktime as W
    path = str(tmp_path / "wt.jsonl")
    for i in range(3):
        W.add(path, f"c{i}", f"Worker{i} TEST", "start", "2026-12-01 08:0%d" % i)
    a = W.read(path)
    a[0]["ts"] = "changed"                                                                   # copies — the next read is clean
    assert [r["who"] for r in W.read(path)] == ["c0", "c1", "c2"]
    W.add(path, "c9", "Worker9 TEST", "start", "2026-12-01 07:59")                          # an older time added later
    assert [r["who"] for r in W.read(path)][0] == "c9"
    with open(path, "w", encoding="utf-8") as f:                                             # the file written anew (a removal)
        f.write(json.dumps({"ts": "2026-12-01 09:00", "who": "c5", "name": "W5 TEST", "ev": "start"}) + "\n")
    assert [r["who"] for r in W.read(path)] == ["c5"]


def test_bot_answers_presses_in_the_background(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
    import telegram_bot as tb
    slow = LT._FakeTelegram(50)
    b = tb.Bot(slow, {"start": "a", "steps": {"a": {"text": "T", "final": True}}}, {"manager_chat_ids": ["1"], "team_chat_ids": ["2", "3"]},
               tb.Store(data_dir=str(tmp_path)))
    b.senders(4)
    t0 = time.perf_counter()
    for i in range(8):
        b.handle({"update_id": i, "callback_query": {"id": f"q{i}", "data": f"fk:task:K{i}:y", "from": {"id": 2},
                                                     "message": {"message_id": i + 1, "chat": {"id": 2}, "text": "TEST",
                                                                 "reply_markup": {"inline_keyboard": [[{"text": "✅", "callback_data": f"fk:task:K{i}:y"}]]}}}})
    assert time.perf_counter() - t0 < 0.3                       # 16 answers × 50 ms would be 0.8 s one after another
    b._pool.shutdown(wait=True)
    assert slow.calls == 16
    assert sum(1 for _ in open(tmp_path / "task_actions.jsonl", encoding="utf-8")) == 8


def test_the_day_and_bot_scenarios_run():
    t, verdict = LT.scenario("bot", 1, 10)
    assert verdict.startswith("PASS"), (verdict, t)
