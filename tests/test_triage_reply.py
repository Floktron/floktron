# -*- coding: utf-8 -*-
"""reply-v1 — the manager answers the assistant's answer («🔎 №N …») right in Telegram, with text, a voice note or a
picture: the reply is a new item that goes on from №N and carries the earlier words, so it is answered in the same
conversation. TEST · FICTIONAL — fictional people, a temporary folder, no network."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg  # noqa: E402
import debuggers as dg  # noqa: E402
import triage  # noqa: E402
import voice  # noqa: E402

ON = {"debuggers": {"enabled": True}, "debug_shots": {"enabled": True}}


def bot(tmp_path, **more):
    b, api = make(tmp_path, **ON, **more)

    def download(file_id, dest):
        with open(dest, "wb") as f:
            f.write((b"OggS" if dest.endswith((".oga", ".ogg", ".m4a", ".mp3")) else b"\xff\xd8\xff\xd9IMG ") + file_id.encode())
        return dest
    api.download = download
    return b, api, b.dbg_dir()


def answered(tmp_path, b, api, d):
    """The manager sends a picture, the assistant answers it: → the text of the answer as it reached Telegram."""
    b.handle(msg(999, "", photo=[{"file_id": "a", "file_size": 900}], caption="why can they not apply? (TEST)"))
    out = str(tmp_path / "outbox")
    err, row = triage.answer({}, d, 1, "A limit of the job site (TEST). 1) read the replies 2) promote 3) post anew.",
                             outbox=out)
    assert err == ""
    with open(os.path.join(out, "telegram_tasks.jsonl"), encoding="utf-8") as f:
        return [json.loads(x) for x in f][-1]["text"]


def reply_to(text):
    return {"message_id": 77, "from": {"id": 1, "is_bot": True, "first_name": "Bot"}, "text": text}


def test_a_text_reply_goes_on_with_the_same_conversation(tmp_path):
    b, api, d = bot(tmp_path)
    sent = answered(tmp_path, b, api, d)
    assert sent.startswith("🔎 №1 ·")
    b.handle(msg(999, "no paid promotion for now — what else? (TEST)", reply_to_message=reply_to(sent)))
    assert "№3" in api.to(999)[-1]["text"] and "№1" in api.to(999)[-1]["text"]
    its = triage.items(d)
    assert len(its) == 1 and its[0]["n"] == 3 and its[0]["follow"] == 1
    th = its[0]["thread"]
    assert [(x["n"], x["who"]) for x in th] == [(1, "manager"), (2, "assistant")]
    assert "apply" in th[0]["text"] and th[0]["pictures"] == 1 and "promote" in th[1]["text"]


def test_the_answer_to_a_reply_says_what_it_goes_on_from_and_the_chain_grows(tmp_path):
    b, api, d = bot(tmp_path)
    sent = answered(tmp_path, b, api, d)
    b.handle(msg(999, "and then? (TEST)", reply_to_message=reply_to(sent)))
    out = str(tmp_path / "outbox")
    triage.answer({}, d, 3, "Then read the replies first (TEST).", outbox=out)
    with open(os.path.join(out, "telegram_tasks.jsonl"), encoding="utf-8") as f:
        second = [json.loads(x) for x in f][-1]["text"]
    assert second.startswith("🔎 №3 ·") and "↩ №1" in second.splitlines()[0]
    b.handle(msg(999, "ok, done (TEST)", reply_to_message=reply_to(second)))
    it = triage.items(d)[0]
    assert it["follow"] == 3 and [x["n"] for x in it["thread"]] == [1, 2, 3, 4]


def test_a_voice_reply_is_transcribed_into_the_conversation_not_into_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "stt", lambda path, **k: "платно пока не продвигаем (TEST)")
    nd = str(tmp_path / "Zametki")
    b, api, d = bot(tmp_path, voice={"enabled": True, "users": {}, "notes_dir": nd})
    sent = answered(tmp_path, b, api, d)
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}, reply_to_message=reply_to(sent)))
    it = triage.items(d)[0]
    assert it["follow"] == 1 and "платно" in it["text"]
    assert not os.path.exists(os.path.join(nd, "notes.json"))            # not a note: a reply
    assert "платно" in api.to(999)[-1]["text"] and "№1" in api.to(999)[-1]["text"]


def test_a_voice_note_without_a_reply_still_goes_to_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "stt", lambda path, **k: "купить плёнку (TEST)")
    nd = str(tmp_path / "Zametki")
    b, api, d = bot(tmp_path, voice={"enabled": True, "users": {}, "notes_dir": nd})
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    assert os.path.exists(os.path.join(nd, "notes.json")) and not triage.items(d)


def test_a_picture_reply_is_part_of_the_conversation(tmp_path):
    b, api, d = bot(tmp_path)
    sent = answered(tmp_path, b, api, d)
    b.handle(msg(999, "", photo=[{"file_id": "b", "file_size": 900}], caption="this screen (TEST)",
                 reply_to_message=reply_to(sent)))
    it = triage.items(d)[0]
    assert it["follow"] == 1 and len(it["files"]) == 1 and it["thread"][0]["n"] == 1


def test_only_a_reply_to_the_bots_own_answer_counts(tmp_path):
    b, api, d = bot(tmp_path)
    sent = answered(tmp_path, b, api, d)
    mine = {"message_id": 70, "from": {"id": 999, "is_bot": False}, "text": sent}       # the manager quoting it himself
    b.handle(msg(999, "hello (TEST)", reply_to_message=mine))
    b.handle(msg(999, "hello (TEST)", reply_to_message=reply_to("✅ Task closed (TEST)")))   # a reply to a task
    assert not triage.items(d)
    b.handle(msg(999, "/journal", reply_to_message=reply_to(sent)))                         # a command stays a command
    assert not triage.items(d)


def test_not_a_manager_gets_nothing_from_a_reply(tmp_path):
    b, api, d = bot(tmp_path)
    sent = answered(tmp_path, b, api, d)
    b.handle(msg(555, "let me in (TEST)", reply_to_message=reply_to(sent)))               # a stranger
    assert not api.to(555) and not triage.items(d)
    st, p, code = dg.add(d, "Debugger (TEST)", level=1)
    dg.join(d, code, 6001)
    b.handle(msg(6001, "a note (TEST)", reply_to_message=reply_to(sent)))                 # a debugger: a plain note
    its = triage.items(d)
    assert len(its) == 1 and "follow" not in its[0] and its[0]["who"] == "Debugger (TEST)"


def test_journal_off_a_reply_is_what_it_was(tmp_path):
    b, api = make(tmp_path)
    b.handle(msg(999, "hello (TEST)", reply_to_message=reply_to("🔎 №1 · manager · 12-04 21:50")))
    assert not triage.items(b.dbg_dir())
