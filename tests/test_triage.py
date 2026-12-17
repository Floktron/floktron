# -*- coding: utf-8 -*-
"""0.99 — the review queue: what the manager and the debuggers sent waits under a number until it is answered.
TEST · FICTIONAL — fictional people, a temporary folder, no network."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg  # noqa: E402
import debuggers as dg  # noqa: E402
import triage  # noqa: E402

ON = {"debuggers": {"enabled": True}, "debug_shots": {"enabled": True}}


def bot(tmp_path):
    b, api = make(tmp_path, **ON)

    def download(file_id, dest):
        with open(dest, "wb") as f:
            f.write(b"\xff\xd8\xff\xd9IMG " + file_id.encode())
        return dest
    api.download = download
    return b, api, b.dbg_dir()


def test_a_picture_gets_a_number_and_waits(tmp_path):
    b, api, d = bot(tmp_path)
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="the call did not connect (TEST)"))
    assert "№1" in api.to(999)[-1]["text"]
    its = triage.items(d)
    assert len(its) == 1 and its[0]["n"] == 1 and its[0]["who"] == "manager" and "did not connect" in its[0]["text"]


def test_an_album_is_one_item_with_the_note_of_its_first_picture(tmp_path):
    b, api, d = bot(tmp_path)
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="three screens (TEST)", media_group_id="55"))
    b.handle(msg(999, "", photo=[{"file_id": "b", "file_size": 900}], media_group_id="55"))
    b.handle(msg(999, "", photo=[{"file_id": "c", "file_size": 900}], media_group_id="55"))
    b.handle(msg(999, "", photo=[{"file_id": "x", "file_size": 900}], caption="another one (TEST)"))
    its = triage.items(d)
    assert [(i["n"], len(i["files"]), i["text"]) for i in its] == [(1, 3, "three screens (TEST)"), (4, 1, "another one (TEST)")]


def test_an_answer_closes_the_item_and_goes_to_the_manager_only(tmp_path):
    b, api, d = bot(tmp_path)
    st, p, code = dg.add(d, "Debugger (TEST)", level=1)
    dg.join(d, code, 6001)
    b.handle(msg(6001, "the page shows a wrong date (TEST)"))
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="look (TEST)", media_group_id="9"))
    b.handle(msg(999, "", photo=[{"file_id": "b", "file_size": 900}], media_group_id="9"))
    out = str(tmp_path / "outbox")
    assert [i["ns"] for i in triage.items(d)] == [[3], [4, 5]]            # lines 1–2 are «grant» and «join»: not items
    err, row = triage.answer({}, d, 5, "It is the calls page; nothing to change today (TEST).", outbox=out)   # 5 = second picture of the album
    assert err == "" and row["kind"] == "answer" and row["re"] == 4
    assert [i["n"] for i in triage.items(d)] == [3]                       # the album is closed as a whole, the note still waits
    with open(os.path.join(out, "telegram_tasks.jsonl"), encoding="utf-8") as f:
        sent = [json.loads(x) for x in f]
    assert len(sent) == 1 and "№4" in sent[0]["text"] and "nothing to change" in sent[0]["text"] and sent[0]["buttons"] == []
    assert triage.answer({}, d, 4, "again (TEST)", outbox=out)[1] is None  # answered once
    assert triage.answer({}, d, 3, "  ", outbox=out)[1] is None            # an empty answer is not an answer
    assert triage.answer({}, d, 77, "x (TEST)", outbox=out)[1] is None


def test_the_command_line(tmp_path, capsys):
    b, api, d = bot(tmp_path)
    assert triage.main(["--data", d, "--config", str(tmp_path / "none.yaml")]) == 0
    assert "empty" in capsys.readouterr().out
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="look (TEST)"))
    capsys.readouterr()
    assert triage.main(["--data", d, "--config", str(tmp_path / "none.yaml"), "--json"]) == 0
    its = json.loads(capsys.readouterr().out)
    assert its[0]["n"] == 1 and its[0]["files"][0].endswith(".jpg") and os.path.isabs(its[0]["files"][0])


# ---------------------------------------------------------------- the bot starts the owner's assistant
def test_no_command_in_the_settings_starts_nothing(tmp_path):
    b, api, d = bot(tmp_path)
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="look (TEST)"))
    b.triage_due(now=10 ** 10)
    assert getattr(b, "_tri_proc", None) is None and not os.path.exists(os.path.join(d, "triage_run.log"))


def test_a_new_item_starts_the_assistant_once_and_the_text_never_reaches_the_command(tmp_path):
    import time
    mark = tmp_path / "ran.txt"
    code = ("import os, sys; open(sys.argv[1], 'a').write(os.environ['FLOKTRON_TRIAGE_DATA'] + '|' + '|'.join(sys.argv[2:]) + chr(10))")
    b, api = make(tmp_path, **ON, triage={"run": [sys.executable, "-c", code, str(mark)], "delay_s": 0})
    api.download = lambda file_id, dest: open(dest, "wb").write(b"\xff\xd8\xff\xd9IMG") and dest
    d = b.dbg_dir()
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="; rm -rf / $(evil) (TEST)", media_group_id="1"))
    b.handle(msg(999, "", photo=[{"file_id": "b", "file_size": 900}], media_group_id="1"))
    t0 = time.time() + 1
    b.triage_due(now=t0)
    b.triage_due(now=t0 + 1)                                    # still running or just ended: no second start
    b._tri_proc and b._tri_proc.wait(20)
    b.triage_due(now=t0 + 2)
    b.triage_due(now=t0 + 3)
    lines = mark.read_text().splitlines()
    assert lines == [d + "|"]                                   # once, with the data folder, without a word of the note


def test_the_hourly_ceiling_and_a_stuck_run(tmp_path):
    import time
    b, api = make(tmp_path, **ON, triage={"run": [sys.executable, "-c", "import time; time.sleep(60)"], "delay_s": 0,
                                         "max_per_hour": 1, "timeout_s": 5})
    api.download = lambda file_id, dest: open(dest, "wb").write(b"\xff\xd8\xff\xd9IMG") and dest
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="one (TEST)"))
    t0 = time.time() + 1
    b.triage_due(now=t0)
    p = b._tri_proc
    assert p is not None and p.poll() is None
    b.triage_due(now=t0 + 6)                                    # longer than timeout_s → stopped
    p.wait(20)
    b.triage_due(now=t0 + 7)
    assert b._tri_proc is None
    b.handle(msg(999, "", photo=[{"file_id": "b", "file_size": 900}], caption="two (TEST)"))
    b.triage_due(now=t0 + 8)
    assert b._tri_proc is None                                  # one run an hour: the item waits in the queue
    assert len(triage.items(b.dbg_dir())) == 2
    b.triage_due(now=t0 + 3700)
    assert b._tri_proc is not None
    b._tri_proc.kill()
    b._tri_proc.wait(20)


def test_the_queue_can_start_after_what_was_sent_before(tmp_path):
    b, api, d = bot(tmp_path)
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="old (TEST)"))
    assert triage.main(["--data", d, "--config", str(tmp_path / "none.yaml"), "--start"]) == 0
    assert triage.items(d) == []
    b.handle(msg(999, "", photo=[{"file_id": "b", "file_size": 900}], caption="new (TEST)"))
    assert [i["text"] for i in triage.items(d)] == ["new (TEST)"]
    assert triage.answer({}, d, 1, "late (TEST)", outbox=str(tmp_path / "o"))[1] is None


def test_the_desk_can_ask_for_a_run_with_a_request_file(tmp_path):
    """otl-v1: the desk adds «is it fixed?» to the queue and leaves data/triage_poke.request — the bot starts the
    assistant as for an item from Telegram; the file is taken once; no command in the settings → the file is left alone."""
    b0, _, d0 = bot(tmp_path / "off")
    open(os.path.join(d0, b0.TRIAGE_POKE_FILE), "w").write("x")
    b0.triage_req()
    assert os.path.exists(os.path.join(d0, b0.TRIAGE_POKE_FILE)) and not getattr(b0, "_tri_at", 0)
    b, api = make(tmp_path / "on", **ON, triage={"run": [sys.executable, "-c", "pass"], "delay_s": 0})
    d = b.dbg_dir()
    os.makedirs(d, exist_ok=True)
    b.triage_req()
    assert not getattr(b, "_tri_at", 0)                         # no file — nothing
    open(os.path.join(d, b.TRIAGE_POKE_FILE), "w").write("anything; rm -rf / (TEST)")
    b.triage_req()
    assert getattr(b, "_tri_at", 0) and not os.path.exists(os.path.join(d, b.TRIAGE_POKE_FILE))
