# -*- coding: utf-8 -*-
"""0.85.3 — five trusted debuggers at once, while a background run works and the desk is used. TEST · FICTIONAL —
fictional people and chats, a temporary folder, the desk on 127.0.0.1, no network.

What is checked: the journal only grows and its numbers never repeat (threads and separate processes), no change of the
list is lost under another one, the bot takes a crowd of pictures and notes one by one without losing or mixing a file,
the desk's own files stay whole JSON, a second background run is refused while the first works, and no «.tmp» is left."""
import datetime
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg  # noqa: E402
import debuggers as dg  # noqa: E402
import desk  # noqa: E402
import runlock  # noqa: E402

SCRIPTS = os.path.join(ROOT, "scripts")
ON = {"debuggers": {"enabled": True}, "debug_shots": {"enabled": True}, "bot_username": "demo_company_bot",
      "team_chat_ids": [777], "restart_ok": True, "desk_restart_ok": True}
CHATS = [5101, 5102, 5103, 5104, 5105]
T0 = datetime.datetime(2026, 12, 2, 12, 0, 0)


def journal(d):
    """Every line must be whole JSON; returns the rows."""
    with open(os.path.join(d, dg.JOURNAL), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def assert_numbers_clean(rows):
    ns = [r["n"] for r in rows]
    assert ns == list(range(1, len(rows) + 1)), "journal numbers repeat or jump"


def writer_proc(d, who, count):
    """A separate process that writes journal lines — another FLOKTRON process next to the bot."""
    code = (f"import sys; sys.path.insert(0, {SCRIPTS!r}); import debuggers as dg\n"
            f"for i in range({count}): dg.log({d!r}, {who!r}, 1, 'note', 'line %d (TEST)' % i)\n")
    return subprocess.Popen([sys.executable, "-c", code])


# ---------------------------------------------------------------- the journal itself
def test_five_processes_and_five_threads_write_one_journal(tmp_path):
    d = str(tmp_path)
    procs = [writer_proc(d, f"Proc {i} (TEST)", 40) for i in range(5)]
    start = threading.Barrier(5)

    def thread(i):
        start.wait()
        for k in range(40):
            dg.log(d, f"Thread {i} (TEST)", 2, "note", f"line {k} (TEST)")
    ts = [threading.Thread(target=thread, args=(i,)) for i in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert all(p.wait(60) == 0 for p in procs)
    rows = journal(d)
    assert len(rows) == 400
    assert_numbers_clean(rows)
    for i in range(5):                                   # each writer's own lines keep their order
        own = [r["text"] for r in rows if r["who"] == f"Proc {i} (TEST)"]
        assert own == [f"line {k} (TEST)" for k in range(40)]


def test_a_line_cut_by_a_power_cut_stays_and_the_next_starts_below(tmp_path):
    d = str(tmp_path)
    dg.log(d, "Dana (TEST)", 1, "note", "first")
    with open(os.path.join(d, dg.JOURNAL), "a", encoding="utf-8") as f:
        f.write('{"n": 2, "at": "2026-12-02 12:0')      # the power went off in the middle of a line
    row = dg.log(d, "Dana (TEST)", 1, "note", "after the cut")
    lines = (tmp_path / dg.JOURNAL).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 and json.loads(lines[2]) == row and row["n"] == 3
    assert [r["text"] for r in dg.rows(d)] == ["first", "after the cut"]    # the cut line is skipped when read


# ---------------------------------------------------------------- the list
def test_five_adds_and_five_joins_at_the_same_moment_lose_nothing(tmp_path):
    d = str(tmp_path)
    codes, start = {}, threading.Barrier(5)

    def add(i):
        start.wait()
        st, _, code = dg.add(d, f"Debugger {i} (TEST)", 1 + i % 3, now=T0)
        assert st == "ok"
        codes[i] = code
    ts = [threading.Thread(target=add, args=(i,)) for i in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(dg.listed(dg.load(d), T0)) == 5 and dg.add(d, "Sixth (TEST)", now=T0)[0] == "full"
    assert sorted(p["n"] for p in dg.load(d)["people"]) == [1, 2, 3, 4, 5]

    res, start = {}, threading.Barrier(5)

    def join(i):
        start.wait()
        res[i] = dg.join(d, codes[i], CHATS[i], now=T0)[0]
    ts = [threading.Thread(target=join, args=(i,)) for i in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert set(res.values()) == {"ok"}
    assert all(dg.who(d, c, now=T0) for c in CHATS)       # every join is kept — none overwrote another
    rows = journal(d)
    assert_numbers_clean(rows)
    assert sorted(r["kind"] for r in rows) == ["grant"] * 5 + ["join"] * 5
    assert not [f for f in os.listdir(d) if f.endswith(".tmp")]


def test_one_link_opened_by_two_accounts_at_once_lets_in_only_one(tmp_path):
    d = str(tmp_path)
    _, _, code = dg.add(d, "Dana (TEST)", now=T0)
    res, start = [], threading.Barrier(6)

    def join(chat):
        start.wait()
        res.append(dg.join(d, code, chat, now=T0)[0])
    ts = [threading.Thread(target=join, args=(6000 + i,)) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(res) == ["ok"] + ["unknown"] * 5


# ---------------------------------------------------------------- the whole picture
def desk_req(port, tok, path, body):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("POST", path, body=json.dumps(body), headers={"Host": f"127.0.0.1:{port}", "X-Floktron-Desk": tok})
    r = c.getresponse()
    r.read()
    return r.status


def test_five_debuggers_the_desk_and_a_background_run_at_once(tmp_path):
    """The bot takes updates one by one (one loop, like poll()); at the same time the desk gets presses from many
    threads, another process writes journal lines, and a background run holds the system lock."""
    b, api = make(tmp_path, **ON)

    def download(file_id, dest):
        with open(dest, "wb") as f:
            f.write(b"\xff\xd8\xff\xd9IMG " + file_id.encode())
        return dest
    api.download = download
    data = str(tmp_path)

    # five debuggers on the list and joined
    for i, chat in enumerate(CHATS):
        b.handle(msg(999, f"/debugger add Debugger {i} (TEST) {1 + i % 3}"))
        code = re.search(r"start=(dbg-[A-Za-z0-9_-]+)", api.to(999)[-1]["text"]).group(1)
        b.handle(msg(chat, "/start " + code))
    assert all(b.dbg_who(c) for c in CHATS)

    # the crowd: every debugger 8 pictures + 8 notes + /journal, mixed like real traffic
    ups = []
    for k in range(8):
        for i, chat in enumerate(CHATS):
            ups.append(msg(chat, "", photo=[{"file_id": f"d{i}-p{k}", "file_size": 900}], caption=f"screen {k} of {i} (TEST)"))
            ups.append(msg(chat, f"note {k} of {i}: the button is cut off (TEST)"))
    ups += [msg(c, "/journal") for c in CHATS] + [msg(999, "/debuggers")]

    # a background run holds the system lock in another process
    lock = os.path.join(data, ".floktron.lock")
    run = subprocess.Popen([sys.executable, "-c",
                            f"import sys,time; sys.path.insert(0, {SCRIPTS!r}); import runlock\n"
                            f"l = runlock.RunLock({lock!r}); assert l.acquire(); print('held', flush=True); time.sleep(3)"],
                           stdout=subprocess.PIPE, text=True)
    assert run.stdout.readline().strip() == "held"

    srv = desk.serve(data, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port, tok = srv.server_address[1], (tmp_path / ".desk_token").read_text().strip()
    statuses, stop = [], threading.Event()

    def desk_user(i):
        while not stop.is_set():
            statuses.append(("layout", desk_req(port, tok, "/layout", {"order": ["chain", "tasks"], "pins": [f"task:T{i}"]})))
            statuses.append(("act", desk_req(port, tok, "/act", {"k": f"task:T{i}", "ans": "y"})))
    desks = [threading.Thread(target=desk_user, args=(i,)) for i in range(5)]
    other = writer_proc(data, "Other process (TEST)", 60)
    [t.start() for t in desks]
    try:
        assert not runlock.RunLock(lock).acquire()       # a second background run is refused while the first works
        for u in ups:                                     # the bot: one loop, one update at a time, a save after the batch
            b.handle(u)
        b.store.save_state()
        assert desk_req(port, tok, "/bot", {"do": "restart"}) == 200
    finally:
        stop.set()
        [t.join() for t in desks]
        srv.shutdown()
        assert other.wait(60) == 0
        assert run.wait(30) == 0

    # the journal: whole lines, numbers 1..N, every picture and note of every debugger is there
    rows = journal(data)
    assert_numbers_clean(rows)
    for i in range(5):
        mine = [r for r in rows if r["who"] == f"Debugger {i} (TEST)"]
        assert [r["kind"] for r in mine].count("shot") == 8 and [r["kind"] for r in mine].count("note") == 8
    assert sum(r["who"] == "Other process (TEST)" for r in rows) == 60

    # the pictures: one file per picture, its fingerprint in the journal matches, shots.jsonl has every one
    shots = os.path.join(data, "debug_shots")
    idx = [json.loads(x) for x in open(os.path.join(shots, "shots.jsonl"), encoding="utf-8")]
    assert len(idx) == 40 and len({r["file"] for r in idx}) == 40
    for r in rows:
        if r["kind"] == "shot":
            assert dg.file_sha(os.path.join(shots, r["file"])) == r["sha256"]
    for r in idx:                                         # no picture landed under someone else's name
        who = int(r["caption"].split(" of ")[1].split(" ")[0])
        assert r["from"] == f"Debugger {who} (TEST)"
        assert open(os.path.join(shots, r["file"]), "rb").read().startswith(b"\xff\xd8\xff\xd9" + f"IMG d{who}-p".encode())

    # every file the bot and the desk keep is whole; nothing half-written is left
    for f in ("bot_state.json", dg.FILE, "desk_layout.json"):
        json.load(open(os.path.join(data, f), encoding="utf-8"))
    acts = [json.loads(x) for x in open(os.path.join(data, "task_actions.jsonl"), encoding="utf-8")]
    assert {st for _, st in statuses} == {200} and len(acts) == sum(k == "act" for k, _ in statuses) > 0
    assert not [f for f in os.listdir(data) if f.endswith(".tmp")]
    assert len(dg.listed(dg.load(data))) == 5
    assert (tmp_path / "bot_restart.request").exists()   # the desk's request waits for the bot, taken once
    b.restart_from_desk()
    assert b._restart_req is True and not (tmp_path / "bot_restart.request").exists()


def test_one_debugger_flooding_is_cut_and_the_others_still_get_in(tmp_path, monkeypatch):
    b, api = make(tmp_path, **ON)
    for i, chat in enumerate(CHATS[:2]):
        b.handle(msg(999, f"/debugger add Debugger {i} (TEST)"))
        code = re.search(r"start=(dbg-[A-Za-z0-9_-]+)", api.to(999)[-1]["text"]).group(1)
        b.handle(msg(chat, "/start " + code))
    import telegram_bot as tb
    minute = (int(time.time() // 60) + 1) * 60 + 5            # all inside one minute
    monkeypatch.setattr(tb.time, "time", lambda: minute)
    for k in range(45):
        b.handle(msg(CHATS[0], f"flood {k} (TEST)"))
    b.handle(msg(CHATS[1], "a calm note (TEST)"))
    rows = dg.rows(str(tmp_path))
    assert sum(r["who"] == "Debugger 0 (TEST)" and r["kind"] == "note" for r in rows) == tb.MAX_PER_MINUTE
    assert any(r["text"] == "a calm note (TEST)" for r in rows)
