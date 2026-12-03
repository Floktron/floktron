# -*- coding: utf-8 -*-
"""0.92 — pictures are fetched in the background, a journal line costs the same in a long journal.
TEST · FICTIONAL — fictional people and chats, a temporary folder, no network (Telegram is a stand-in)."""
import json
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg  # noqa: E402
import debuggers as dg  # noqa: E402

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84\x00\x00\x00\x00IEND\xaeB`\x82")
ON = {"debuggers": {"enabled": True, "max": 10}, "debug_shots": {"enabled": True}, "team_chat_ids": [777]}
CHATS = [6101 + i for i in range(8)]


def slow_download(api, seconds, lock=None):
    def download(file_id, dest):
        time.sleep(seconds)
        with open(dest, "wb") as f:
            f.write(PNG)
        return dest
    api.download = download


def crowd(tmp_path):
    b, api = make(tmp_path, **ON)
    d = b.dbg_dir()
    for i, chat in enumerate(CHATS):
        st, p, code = dg.add(d, f"Debugger {i} (TEST)", level=1, max_people=10)
        assert st == "ok"
        dg.join(d, code, chat)
    return b, api, d


def test_the_bot_answers_while_pictures_are_fetched(tmp_path):
    b, api, d = crowd(tmp_path)
    slow_download(api, 0.3)
    b.shot_async = True
    t = time.perf_counter()
    for i, chat in enumerate(CHATS):
        b.handle(msg(chat, "", photo=[{"file_id": f"p{i}", "file_size": 900}], caption=f"screen {i} (TEST)"))
    b.handle(msg(CHATS[0], "the page shows a wrong date (TEST)"))
    took = time.perf_counter() - t
    assert took < 1.5, f"the bot waited for the downloads: {took:.1f} s"          # 8 downloads one by one = 2.4 s
    assert any("note" in p["text"].lower() or "№" in p["text"] or "#" in p["text"] for p in api.to(CHATS[0]))  # the note is answered at once
    b._shot_queue().join()
    shots = sorted(f for f in os.listdir(b.shots_dir()) if f.endswith(".jpg"))
    assert len(shots) == len(CHATS) == len(set(shots))                            # every picture kept, no name given twice
    with open(os.path.join(b.shots_dir(), "shots.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    assert sorted(r["file"] for r in rows) == shots
    assert {r["caption"] for r in rows} == {f"screen {i} (TEST)" for i in range(len(CHATS))}   # a caption stays with its picture
    ns = [r["n"] for r in dg.rows(d)]
    assert sorted(ns) == list(range(1, len(ns) + 1))
    for chat in CHATS:
        assert any("saved" in p["text"].lower() for p in api.to(chat))


def test_a_failed_download_leaves_no_empty_file(tmp_path):
    b, api, d = crowd(tmp_path)

    def download(file_id, dest):
        raise OSError("TEST: no network")
    api.download = download
    b.handle(msg(CHATS[0], "", photo=[{"file_id": "p", "file_size": 900}]))
    assert [f for f in os.listdir(b.shots_dir()) if f != "shots.jsonl"] == []
    assert "not saved" in api.to(CHATS[0])[-1]["text"]


def test_too_many_waiting_pictures_get_a_plain_answer(tmp_path):
    import queue
    b, api, d = crowd(tmp_path)
    b.shot_async = True
    b._sq = queue.Queue(maxsize=1)                       # nobody takes from this queue
    b.handle(msg(CHATS[0], "", photo=[{"file_id": "a", "file_size": 900}]))
    b.handle(msg(CHATS[1], "", photo=[{"file_id": "b", "file_size": 900}]))
    assert "waiting" in api.to(CHATS[1])[-1]["text"]


def test_a_journal_line_does_not_read_the_whole_journal_again(tmp_path, monkeypatch):
    d = str(tmp_path)
    dg.log(d, "Debugger (TEST)", 1, "note", "one (TEST)")
    path = os.path.join(d, dg.JOURNAL)
    real, reads = open, []

    def spy(p, mode="r", *a, **k):
        if p == path and "r" in mode:
            reads.append(mode)
        return real(p, mode, *a, **k)
    monkeypatch.setattr("builtins.open", spy)
    assert [dg.log(d, "Debugger (TEST)", 1, "note", f"line {i} (TEST)")["n"] for i in range(5)] == [2, 3, 4, 5, 6]
    assert reads == []
    monkeypatch.undo()
    with real(path, "a", encoding="utf-8") as f:         # another process wrote a line past this one
        f.write(json.dumps({"n": 7, "at": "2026-12-03 10:00:00", "who": "Other (TEST)", "level": 1, "kind": "note", "text": "TEST"}) + "\n")
    assert dg.log(d, "Debugger (TEST)", 1, "note", "after (TEST)")["n"] == 8


def test_threads_and_the_number_memory(tmp_path):
    d = str(tmp_path)
    go = threading.Barrier(6)

    def w(i):
        go.wait()
        for k in range(30):
            dg.log(d, f"Thread {i} (TEST)", 1, "note", f"{k} (TEST)")
    ts = [threading.Thread(target=w, args=(i,)) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert [r["n"] for r in dg.rows(d)] == list(range(1, 181))


def test_pictures_of_one_album_are_marked_as_one(tmp_path):
    b, api, d = crowd(tmp_path)
    slow_download(api, 0)
    b.handle(msg(CHATS[0], "", photo=[{"file_id": "a", "file_size": 900}], caption="what is wrong (TEST)", media_group_id="777001"))
    b.handle(msg(CHATS[0], "", photo=[{"file_id": "b", "file_size": 900}], media_group_id="777001"))
    b.handle(msg(CHATS[0], "", photo=[{"file_id": "c", "file_size": 900}]))
    with open(os.path.join(b.shots_dir(), "shots.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    assert [r.get("group") for r in rows] == ["777001", "777001", None]
