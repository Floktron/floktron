# -*- coding: utf-8 -*-
"""telegram.short_messages (1.1.31): a manager's Telegram gets a line without names, the text waits on the page.
TEST · FICTIONAL, no network."""
import json
import os
import sys

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
import action_gate as AG  # noqa: E402
import channels as C  # noqa: E402
import mail_watch  # noqa: E402
import meeting_notes  # noqa: E402
import page_guard as PG  # noqa: E402
import short_tg as S  # noqa: E402
import task_notice as tn  # noqa: E402
import telegram_bot as tb  # noqa: E402

PARTNER = "Demo Partner SIA"
PEOPLE = {"boss": {"name": "Anna Demo", "manager": True, "channel": "telegram", "tg_chat": "111"},
          "w1": {"name": "Jānis Paraugs", "channel": "web", "tasks": False, "tg_chat": "222"}}


class FakeApi:
    sent = []

    def __init__(self, *a, **k):
        pass

    def call(self, m, **p):
        FakeApi.sent.append((m, p))
        return {"message_id": 900 + len(FakeApi.sent)}

    def upload(self, m, *a, **p):
        return self.call(m, **p)


@pytest.fixture
def make(tmp_path, monkeypatch):
    FakeApi.sent = []
    monkeypatch.setattr(tb, "Api", FakeApi)
    monkeypatch.setattr(tb, "token_from", lambda tg: "T")
    monkeypatch.setitem(sys.modules, "bot.telegram_bot", tb)

    def go(short=True, channels=True, people=None, lang="en"):
        cfg = {"company": {"language": lang}, "channels": {"enabled": channels, "people": people or PEOPLE},
               "telegram": {"enabled": True, "data_dir": str(tmp_path), "manager_chat_ids": [111, 112], "short_messages": short}}
        p = tmp_path / "config.yaml"
        p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
        return C.load_cfg(str(p))
    return go


def texts():
    return [p["text"] for m, p in FakeApi.sent if m == "sendMessage"]


def page(cfg, pid="boss"):
    return C.feed(cfg, pid)


def test_off_by_default_and_off_without_the_page(make):
    cfg = make(short=None)
    assert S.line(cfg, "x") is None
    tn.send(cfg, f"📬 {PARTNER}", "mail", "k1")
    assert PARTNER in texts()[0] and FakeApi.sent[0][1]["reply_markup"]
    assert S.line(make(channels=False), "x") is None                  # nowhere to read the text — as before
    assert S.line(make(people={"w1": PEOPLE["w1"]}), "x") is None     # nobody is a manager
    assert S.line(make(people={"boss": dict(PEOPLE["boss"], tasks=False)}), "x") is None


def test_a_task_is_a_line_and_the_page_has_the_text_and_buttons(make):
    cfg = make()
    assert tn.send(cfg, f"📬 Mail · {PARTNER}", "mail", "k1") == ""
    assert texts() == [S.TEXT["en"]["new"]] * 2 and "reply_markup" not in FakeApi.sent[0][1]     # both manager chats
    items = page(cfg)
    assert len(items) == 1 and PARTNER in items[0]["text"] and items[0]["buttons"][0][1] == "fk:mail:k1:y"
    assert not os.path.exists(os.path.join(C.data_dir(cfg), "task_sent.jsonl"))
    assert tn.send(cfg, "📬 the second one", "mail", "k2") == "" and len(texts()) == 2             # within 10 minutes: only the page
    assert len(page(cfg)) == 2


def test_a_warning_always_comes(make):
    cfg = make()
    for n in range(3):
        tn.info(cfg, f"⚠️ {PARTNER} {n}")
    assert texts() == [S.TEXT["en"]["warn"]] * 6 and len(page(cfg)) == 3


def test_answer_of_the_review_keeps_its_number(make):
    cfg = make(lang="ru")
    tn.info(cfg, f"🔎 №12 · {PARTNER}")
    assert texts()[0].startswith("🔎 №12 · ответ готов") and PARTNER not in texts()[0]
    assert tb.TRIAGE_ANSWER.match(texts()[0]).group(1) == "12"


def test_not_written_to_the_page_is_said_without_the_text(make, monkeypatch):
    cfg = make()

    def bad(*a):
        raise OSError(PARTNER)
    monkeypatch.setattr(C, "_append", bad)
    assert S.line(cfg, PARTNER) == S.TEXT["en"]["lost"]


def test_mail_summary(make):
    cfg = make()
    assert mail_watch.notify(cfg, {"notify": "telegram"}, f"3 letters wait: {PARTNER}", "s", None, print) == ""
    assert set(texts()) == {S.TEXT["en"]["new"]} and PARTNER in page(cfg)[0]["text"]


def test_sign_in_messages_keep_buttons_and_hide_names(make):
    cfg = make()
    PG.notify(cfg, "🔐 «Jānis Paraugs» asks to sign in. Code: 123", [("Allow", "fk:pk:x:y")])
    t = texts()[0]
    assert "Paraugs" not in t and "«J. P.»" in t and "123" in t and FakeApi.sent[0][1]["reply_markup"]
    assert not page(cfg)                                              # past the page, as before
    cfg = make(short=False)
    PG.notify(cfg, "«Jānis Paraugs»")
    assert "Paraugs" in texts()[-1]


def test_action_answered_on_the_page(make, monkeypatch):
    cfg = make()
    monkeypatch.setattr(AG, "_signers", lambda cfg, closed_too=False: {"boss": {}})
    AG._ask(cfg, f"pay {PARTNER}", None)
    assert texts()[0] == S.TEXT["en"]["act"]
    AG._ask(cfg, f"pay {PARTNER}", [("Yes", "fk:act:1:y")])            # answered in Telegram: the text must be read there
    assert PARTNER in texts()[-1]
    monkeypatch.setattr(AG, "_signers", lambda cfg, closed_too=False: {})
    AG._ask(cfg, f"pay {PARTNER}", None)                               # no device can sign: the message says what to do
    assert PARTNER in texts()[-1]


def test_meeting_task_manager_short_participant_full(make):
    people = {"boss": PEOPLE["boss"], "w1": dict(PEOPLE["w1"], channel="telegram")}
    cfg, got = make(people=people), []

    def send(cfg, chat, text, markup):
        got.append((chat, text, markup))
        return ""
    meeting_notes.send_one(cfg, "boss", f"do {PARTNER}", "meet", "a1", tg_send=send)
    meeting_notes.send_one(cfg, "w1", f"do {PARTNER}", "meet", "a2", tg_send=send)
    assert got[0] == ("111", S.TEXT["en"]["new"], None) and PARTNER in page(cfg)[0]["text"]
    assert got[1][0] == "222" and PARTNER in got[1][1] and got[1][2]


def bot_of(cfg):
    flow = yaml.safe_load(open(os.path.join(ROOT, "config", "bot_flow.example.yaml"), encoding="utf-8"))
    return tb.Bot(FakeApi(), flow, dict(cfg["telegram"], _config_path=cfg["_path"]), tb.Store(data_dir=C.data_dir(cfg)))


def test_bot_notice_to_every_manager_and_one_line_on_the_page(make):
    cfg = make()
    b = bot_of(cfg)
    for m in sorted(b.managers):
        b.m_send(int(m), f"🎙 Jānis · {PARTNER}", protect=True)
    assert texts() == [S.TEXT["en"]["new"]] * 2 and len(page(cfg)) == 1
    b.send(111, PARTNER)                                               # an answer to what the manager asked: in full
    assert texts()[-1] == PARTNER
    b2 = bot_of(make(short=False))
    b2.m_send(111, PARTNER)
    assert texts()[-1] == PARTNER


def test_morning_summary_waits_on_the_page(make, tmp_path, monkeypatch):
    cfg = make()
    b = bot_of(cfg)
    txt, audio = tmp_path / "p.txt", tmp_path / "p.m4a"
    txt.write_text(f"Today: {PARTNER}", encoding="utf-8")
    audio.write_bytes(b"x")
    os.utime(audio, (2_000_000_000, 2_000_000_000))
    monkeypatch.setattr(b, "pulse_paths", lambda day=None: (str(txt), str(audio)))
    monkeypatch.setattr(b, "pulse_tidy", lambda today=None: None)
    b.send_pulse()
    assert {m for m, _ in FakeApi.sent} == {"sendMessage"} and PARTNER not in json.dumps(FakeApi.sent)
    assert PARTNER in page(cfg)[0]["text"] and b.store.state["pulse_sent"]
    b.send_pulse(only="111")                                          # /pulse — asked for
    assert FakeApi.sent[-1][0] == "sendAudio"
