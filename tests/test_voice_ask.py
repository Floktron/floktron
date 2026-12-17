# -*- coding: utf-8 -*-
"""ask-v1 — a question in the manager's own voice note: saved as a note as before, and also an item of the review queue;
the answer goes to Telegram and under the question in the note. TEST · FICTIONAL — fictional people, a temporary folder,
no network."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
from test_bot_security import make, msg  # noqa: E402
import telegram_bot as tb  # noqa: E402
import debuggers as dg  # noqa: E402
import triage  # noqa: E402
import voice  # noqa: E402

ON = {"debuggers": {"enabled": True}, "debug_shots": {"enabled": True}}


def setup(tmp_path, monkeypatch, text, ask=True, dbg=True):
    monkeypatch.setattr(voice, "stt", lambda path, **k: text)
    nd = str(tmp_path / "Zametki")
    more = dict(ON) if dbg else {}
    b, api = make(tmp_path, voice={"enabled": True, "users": {}, "notes_dir": nd, "ask": ask}, **more)
    api.download = lambda fid, dest: open(dest, "wb").write(b"OggS") and dest
    return b, api, nd


def notes_of(folder):
    p = os.path.join(folder, "notes.json")
    return json.load(open(p, encoding="utf-8"))["notes"] if os.path.exists(p) else []


def cfg_for(b, nd):
    return {"telegram": {"voice": {"notes_dir": nd}}, "_path": str(b.config_path or "")}


def test_is_question():
    for t in ("Какая сейчас актуальная версия ядра", "какая версия ядра?", "Сколько часов у бригады на этой неделе.",
              "Купить плёнку. А когда приедет поставщик", "Cik maksā rēķins", "Which version is it now", "есть ли ответ от юриста",
              "видимо я так и не узнаю никогда какая сейчас актуальная версия ядра правильно так скажи пожалуйста",
              "ну и подскажи мне что там с бэкапом", "please tell me the version"):
        assert tb.is_question(t), t
    for t in ("Купить плёнку для объекта, позвонить поставщику.", "Завтра в девять встреча на объекте (TEST).", "",
              "Nopirkt plēvi objektam."):
        assert not tb.is_question(t), t


def test_question_goes_to_notes_and_queue(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Какая сейчас актуальная версия ядра")
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    ns = notes_of(nd)
    assert len(ns) == 1 and "версия ядра" in ns[0]["x"]
    its = triage.items(b.dbg_dir())
    assert len(its) == 1 and its[0]["ask"] is True and its[0]["note"] == ns[0]["id"]
    last = api.to(999)[-1]["text"]
    assert "Notes" in last and f"№{its[0]['n']}" in last


def test_plain_note_is_not_queued(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Купить плёнку для объекта, позвонить поставщику.")
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    assert len(notes_of(nd)) == 1 and triage.items(b.dbg_dir()) == []
    assert "№" not in api.to(999)[-1]["text"]


def test_off_switch_and_journal_off(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Какая версия?", ask=False)
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    assert triage.items(b.dbg_dir()) == [] and len(notes_of(nd)) == 1
    b2, api2, nd2 = setup(tmp_path / "x", monkeypatch, "Какая версия?", dbg=False)
    b2.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    assert len(notes_of(nd2)) == 1 and not os.path.exists(os.path.join(b2.dbg_dir(), dg.JOURNAL))


def test_default_follows_triage_run(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Какая версия?", ask=None)
    b.vcfg().pop("ask")
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    assert triage.items(b.dbg_dir()) == []                 # no assistant set to run → nobody would answer: not queued


def test_a_worker_question_is_not_queued(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Какая версия?")
    b.vcfg()["accept_unknown"] = True
    b.handle(msg(555, "", voice={"file_id": "v", "duration": 4}))
    assert triage.items(b.dbg_dir()) == [] and notes_of(nd) == []


def test_answer_goes_into_the_note_and_reply_keeps_it(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Какая сейчас актуальная версия ядра")
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    it = triage.items(b.dbg_dir())[0]
    out = str(tmp_path / "outbox")
    err, row = triage.answer(cfg_for(b, nd), b.dbg_dir(), it["n"], "0.99.89 — first entry of CHANGELOG (TEST).", outbox=out)
    assert err == ""
    with open(os.path.join(out, "telegram_tasks.jsonl"), encoding="utf-8") as f:
        sent = [json.loads(x) for x in f][-1]["text"]
    assert sent.startswith(f"🔎 №{it['n']} ·") and "версия ядра" in sent
    n = notes_of(nd)[0]
    assert n["x"].startswith("Какая сейчас актуальная версия ядра") and f"Answer №{it['n']}" in n["x"] and "0.99.89" in n["x"]
    assert n["t"].startswith("🎙 ")                         # the title stays the voice note's
    b.handle(msg(999, "а когда следующая? (TEST)", reply_to_message={"message_id": 7, "text": sent,
                                                                      "from": {"id": 1, "is_bot": True, "first_name": "Bot"}}))
    nxt = triage.items(b.dbg_dir())[0]
    assert nxt["follow"] == it["n"] and nxt["note"] == n["id"]
    triage.answer(cfg_for(b, nd), b.dbg_dir(), nxt["n"], "Not planned yet (TEST).", outbox=out)
    x = notes_of(nd)[0]["x"]
    assert "↩ «а когда следующая? (TEST)»" in x and "Not planned yet" in x and "0.99.89" in x


def test_answer_without_notes_folder_still_sent(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Сколько стоит подписка?")
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    it = triage.items(b.dbg_dir())[0]
    err, row = triage.answer({}, b.dbg_dir(), it["n"], "Not checked (TEST).", outbox=str(tmp_path / "o"))
    assert err == "" and row["re"] == it["n"] and "Not checked" not in notes_of(nd)[0]["x"]


def test_own_python(tmp_path, monkeypatch):
    import builtins
    real = builtins.__import__

    def no_yaml(name, *a, **k):
        if name == "yaml":
            raise ImportError("no yaml (TEST)")
        return real(name, *a, **k)
    py = tmp_path / "python3.14"
    py.write_text("#!/bin/sh\n")
    monkeypatch.delenv("FLOKTRON_PY_AGAIN", raising=False)
    monkeypatch.setenv("FLOKTRON_PY", str(py))
    assert triage.own_python() == ""                     # YAML is there: stay
    monkeypatch.setattr(builtins, "__import__", no_yaml)
    assert triage.own_python() == str(py)                # no YAML here: start again with the bot's Python
    link = tmp_path / "venv-python"                      # a virtual environment: a link to the same program
    os.symlink(sys.executable, link)
    monkeypatch.setenv("FLOKTRON_PY", str(link))
    assert triage.own_python() == str(link)
    monkeypatch.setenv("FLOKTRON_PY", str(py))
    monkeypatch.setenv("FLOKTRON_PY_AGAIN", "1")
    assert triage.own_python() == ""                     # only once
    monkeypatch.delenv("FLOKTRON_PY_AGAIN")
    monkeypatch.setenv("FLOKTRON_PY", sys.executable)
    assert triage.own_python() == ""                     # the same Python: nothing to gain
    monkeypatch.delenv("FLOKTRON_PY")
    assert triage.own_python() == ""


def test_unread_settings_are_said(tmp_path, capsys):
    cfgf = tmp_path / "bot.yaml"
    cfgf.write_text("telegram: [unclosed\n")
    triage.main(["--config", str(cfgf), "--data", str(tmp_path / "d")])
    assert "were not read" in capsys.readouterr().err


def test_reply_to_saved_note_asks_for_the_answer(tmp_path, monkeypatch):
    b, api, nd = setup(tmp_path, monkeypatch, "Версия ядра на сегодня, хочу знать (TEST).")
    b.handle(msg(999, "", voice={"file_id": "v", "duration": 4}))
    assert triage.items(b.dbg_dir()) == []                # not heard as a question
    saved = api.to(999)[-1]["text"]
    rep = {"message_id": 5, "text": saved, "from": {"id": 1, "is_bot": True, "first_name": "Bot"}}
    b.handle(msg(999, "?", reply_to_message=rep))
    its = triage.items(b.dbg_dir())
    assert len(its) == 1 and its[0]["note"] == notes_of(nd)[0]["id"] and "Версия ядра" in its[0]["text"]
    assert f"№{its[0]['n']}" in api.to(999)[-1]["text"]
    b.handle(msg(555, "?", reply_to_message=rep))          # not a manager: nothing
    b.handle(msg(999, "?", reply_to_message=dict(rep, **{"from": {"id": 2, "is_bot": False}})))
    assert len(triage.items(b.dbg_dir())) == 1
