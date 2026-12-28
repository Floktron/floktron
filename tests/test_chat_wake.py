# -*- coding: utf-8 -*-
"""A private message to a person who has never opened the app: the phone's key is made at the first opening of the main
page, the person gets one reminder (no message text), and the sender is told when the key appears.
TEST · FICTIONAL — a fictional company and people; no network."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import make_cfg, serve  # noqa: E402

PUB = {"kty": "EC", "crv": "P-256", "x": "A" * 43, "y": "B" * 43}


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def feed(cfg, who):
    try:
        with open(C.paths(cfg)["feed"], encoding="utf-8") as f:
            return [json.loads(x)["text"] for x in f if x.strip() and json.loads(x).get("person") == who]
    except OSError:
        return []


def test_reminder_once_and_the_sender_is_told_when_the_key_appears(cfg, monkeypatch):
    dm = TC.open_dm(cfg, "boss", "w1")
    sent = []
    monkeypatch.setattr(TC, "TG_SEND", lambda c, chat, text: sent.append((chat, text)) or "")
    cfg["channels"]["people"]["w1"]["tg_chat"] = "555"
    r = TC.wake(cfg, "boss", dm["id"])
    assert r == {"ok": True, "ready": False, "told": True}
    assert len(sent) == 1 and sent[0][0] == "555" and "FLOKTRON" in sent[0][1] and "Anna" not in sent[0][1]   # Telegram: no name
    line = feed(cfg, "w1")
    assert len(line) == 1 and "New private message: Anna" in line[0]
    assert TC.wake(cfg, "boss", dm["id"])["told"] is False and len(feed(cfg, "w1")) == 1 and len(sent) == 1      # not again within 6 hours
    assert TC.wake(cfg, "w2", dm["id"])["ok"] is False                                        # not their conversation
    n = len(feed(cfg, "boss"))
    assert TC.register_key(cfg, "w1", "ab" * 8, PUB, "iPhone") == ""
    assert len(feed(cfg, "boss")) == n + 1                                                    # «has opened the app»
    assert TC.wake(cfg, "boss", dm["id"]) == {"ok": True, "ready": True, "told": False}
    assert len(feed(cfg, "w1")) == 1


def test_the_main_page_makes_the_key_and_the_page_asks_to_wake(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        home = req("GET", "/m", "w1")[1].decode()
        assert "/m/chat/key" in home and "E2E.ensure()" in home                              # the key at the first opening
        dm = TC.open_dm(cfg, "boss", "w1")
        st, body, _ = req("POST", "/m/chat/wake", "boss", {"id": dm["id"]})
        assert st == 200 and json.loads(body)["told"] is True
        page = req("GET", "/m/chat/c?id=" + dm["id"], "boss")[1].decode()
        assert "fk-wait-" in page and "/m/chat/wake" in page
    finally:
        srv.shutdown()
