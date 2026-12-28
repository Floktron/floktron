# -*- coding: utf-8 -*-
"""One Telegram chat = one person — TEST · FICTIONAL. Two people with one chat would share one sheet of hours, and each
would see the other's hours on their own page as their own."""
import datetime
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
import channels as C  # noqa: E402
import place_page as PP  # noqa: E402
import team  # noqa: E402
import telegram_bot as tb  # noqa: E402
import week as WK  # noqa: E402
import worktime as W  # noqa: E402

CHAT = 700700700


class FakeApi:
    def __init__(self):
        self.sent = []

    def call(self, method, _retries=2, **p):
        self.sent.append(p)
        return {"message_id": 1}

    def to(self, chat):
        return [p.get("text", "") for p in self.sent if str(p.get("chat_id")) == str(chat)]


@pytest.fixture
def cfg(tmp_path):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
            "telegram": {"data_dir": str(tmp_path / "data"), "bot_username": "x_bot"},
            "worktime": {"enabled": True, "week": True, "file": str(tmp_path / "data" / "worktime.jsonl")},
            "channels": {"enabled": True, "people": {"boss": {"name": "Boss TEST", "manager": True, "tg_chat": "999"}}}}


def add(cfg, name):
    st, r = team.op(cfg, {"op": "add", "name": name, "role": "worker", "reports_to": "boss", "time": True}, "en")
    assert st == 200, r
    pid = next(k for k, v in team.load(cfg).items() if v["name"] == name)
    return pid, team.load(cfg)[pid]["invite"]


def start(cfg, monkeypatch, chat, code):
    """The person opens the link: the real path through the bot."""
    monkeypatch.setattr(W, "load_cfg", lambda *_a, **_k: cfg)
    api = FakeApi()
    b = tb.Bot(api, {"start": "a", "steps": {}}, {"manager_chat_ids": [999], "_worktime": dict(cfg["worktime"]), "_company": {"language": "en"},
                     "_config_path": cfg["_path"]}, tb.Store(data_dir=cfg["telegram"]["data_dir"]))
    b.config_path = cfg["_path"]
    b.handle({"update_id": 1, "message": {"chat": {"id": chat, "type": "private"}, "from": {"id": chat}, "text": "/start " + code}})
    return api


def test_second_person_is_refused_and_the_invite_stays_good(cfg, monkeypatch):
    (a, ca), (b, cb) = add(cfg, "Anna TEST"), add(cfg, "Boris TEST")
    start(cfg, monkeypatch, CHAT, ca)
    api = start(cfg, monkeypatch, CHAT, cb)
    P = C.people(cfg)
    assert P[a]["worktime_who"] == str(CHAT) and P[b]["worktime_who"] == b      # Boris keeps a sheet of his own
    assert "another person" in " ".join(api.to(CHAT)) and "Anna" not in " ".join(api.to(CHAT))
    assert any("Boris TEST" in t and "Anna TEST" in t for t in api.to(999))
    start(cfg, monkeypatch, CHAT + 1, cb)                                        # his own Telegram, the same link
    assert C.people(cfg)[b]["worktime_who"] == str(CHAT + 1)
    y = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    ev = W.events_path(cfg)
    W.add(ev, str(CHAT), "Anna TEST", "start", y + " 03:17")
    W.add(ev, str(CHAT), "Anna TEST", "end", y + " 11:43")
    mon = WK.monday(datetime.date.fromisoformat(y))
    assert "03:17" in WK.page_me(cfg, C.people(cfg)[a], mon) and "03:17" not in WK.page_me(cfg, C.people(cfg)[b], mon)


def test_a_managers_chat_is_not_given_to_a_worker(cfg, monkeypatch):
    pid, code = add(cfg, "Boris TEST")
    start(cfg, monkeypatch, 999, code)                                           # the boss tries the link himself
    assert C.people(cfg)[pid]["worktime_who"] == pid


def test_the_same_person_again_and_a_chat_from_the_archive(cfg, monkeypatch):
    (a, ca), (b, cb) = add(cfg, "Anna TEST"), add(cfg, "Boris TEST")
    start(cfg, monkeypatch, CHAT, ca)
    api = start(cfg, monkeypatch, CHAT, ca)
    assert "another person" not in " ".join(api.to(CHAT))
    assert team.op(cfg, {"op": "archive", "id": a}, "en")[0] == 200
    start(cfg, monkeypatch, CHAT, cb)                                            # the phone went to the next person
    assert C.people(cfg)[b]["worktime_who"] == str(CHAT)


def test_without_pages_the_joined_list_is_enough(tmp_path):
    log = str(tmp_path / "worktime.jsonl")
    one, two, more = W.new_invite(log, "Anna TEST")[0], W.new_invite(log, "Boris TEST")[0], W.new_invite(log, "Anna TEST")[0]
    assert W.join_check(log, {}, one, 1)[1] == "ok"
    assert W.join_check(log, {}, two, 1) == ("Boris TEST", "busy")
    assert two not in json.load(open(W.used_path(log), encoding="utf-8"))
    assert W.join_check(log, {}, more, 1)[1] == "again"                           # a new link for the same person
    assert W.join_check(log, {}, two, 2)[1] == "ok"


def test_two_people_already_on_one_chat_give_no_rights(cfg):
    for p in ("a", "b"):
        cfg["channels"]["people"][p] = {"name": p + " TEST", "tg_chat": "5", "time": True, "role": "lead"}
    assert PP.viewer_of_chat(cfg, 5) is None and WK.pid_of_chat(cfg, 5) == ""
    assert PP.viewer_of_chat(cfg, 999)["id"] == "boss"
