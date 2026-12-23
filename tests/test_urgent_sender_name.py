# -*- coding: utf-8 -*-
"""🔴 Urgent names who sent it (1.0.8): the device signal «🔴 Urgent from Jānis — open the conversation» opens that conversation,
the pinned bar shows «🔴 Jānis», a tap on a notification moves an open page there. Never the message text; the ntfy line stays fixed;
channels.chat.urgent.sender_in_push: false brings back the one fixed line. TEST · FICTIONAL — no network."""
import json
import os
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels_web as CW  # noqa: E402
import team_chat as TC  # noqa: E402
from test_team_chat import HOST, MARK, _device, _wp, envelope, key, make_cfg, team_id  # noqa: E402


def _cfg(tmp_path, **urgent):
    c = make_cfg(tmp_path, urgent=urgent) if urgent else make_cfg(tmp_path)
    TC.sync(c)
    return c


def _ntfy(c):
    try:
        with open(os.path.join(c["_outbox"], "channels_push.jsonl"), encoding="utf-8") as f:
            return [json.loads(x) for x in f]
    except OSError:
        return []


def test_the_device_signal_names_the_sender_and_opens_the_conversation(tmp_path):
    c = _cfg(tmp_path)
    tid = team_id(c)
    _device(c, "w1")
    mid, _ = TC.post(c, "lead1", tid, MARK)
    assert TC.urgent(c, "lead1", mid, "w1") == ""
    w = [x["payload"] for x in _wp(c) if "w1" in x["url"] and x["payload"]["k"] == "u"]
    to = "/m/chat/c?id=" + urllib.parse.quote(tid)
    assert len(w) == 1 and w[0]["k"] == "u" and w[0]["b"] == "🔴 Urgent from Jānis — open the conversation" and w[0]["to"] == to
    assert w[0]["notification"]["body"] == w[0]["b"] and w[0]["notification"]["navigate"] == "https://" + HOST + to
    assert MARK not in json.dumps(_wp(c) + _ntfy(c), ensure_ascii=False)
    assert all("Jānis" not in json.dumps(x, ensure_ascii=False) for x in _ntfy(c))          # the ntfy server reads its line — no name there


def test_the_reminder_and_the_way_up_name_who_and_from_whom(tmp_path):
    c = _cfg(tmp_path)
    tid = team_id(c)
    for p in ("w1", "head"):
        _device(c, p)
    mid, _ = TC.post(c, "lead1", tid, MARK)
    assert TC.urgent(c, "lead1", mid, "w1") == ""
    t0 = time.time()
    assert TC.tick(c, now=t0 + 305) == 1
    w = [x["payload"] for x in _wp(c) if "w1" in x["url"] and x["payload"]["k"] == "u"]
    assert len(w) == 2 and w[1]["b"].startswith("🔴 Urgent from Jānis") and w[1]["to"].endswith(urllib.parse.quote(tid))
    assert TC.tick(c, now=t0 + 610) == 1
    h = [x["payload"] for x in _wp(c) if "head" in x["url"] and x["payload"]["k"] == "u"]
    assert len(h) == 1 and "Pēteris has not seen an urgent message from Jānis" in h[0]["b"] and MARK not in json.dumps(h)


def test_a_private_conversation_does_not_open_for_the_person_above(tmp_path):
    c = _cfg(tmp_path)
    _device(c, "head")
    key(c, "lead1"); key(c, "w1", "0" * 15 + "2")
    d = TC.open_dm(c, "lead1", "w1")["id"]
    mid, err = TC.post_e2e(c, "lead1", d, envelope("lead1/" + "0" * 15 + "1", "w1/" + "0" * 15 + "2"))
    assert mid and not err and TC.urgent(c, "lead1", mid, "w1") == ""
    t0 = time.time()
    TC.tick(c, now=t0 + 305)
    TC.tick(c, now=t0 + 610)
    h = [x["payload"] for x in _wp(c) if "head" in x["url"] and x["payload"]["k"] == "u"]
    assert h and h[0]["to"] == "/m/chat"


def test_the_switch_keeps_the_fixed_line(tmp_path):
    c = _cfg(tmp_path, sender_in_push=False)
    tid = team_id(c)
    _device(c, "w1")
    mid, _ = TC.post(c, "lead1", tid, MARK)
    assert TC.urgent(c, "lead1", mid, "w1") == ""
    w = [x["payload"] for x in _wp(c) if "w1" in x["url"] and x["payload"]["k"] == "u"]
    assert w[0]["b"] == "🔴 Urgent — open the team chat" and "Jānis" not in json.dumps(w, ensure_ascii=False)
    assert w[0]["to"].startswith("/m/chat/c?id=")                       # the tap still opens the conversation


def test_other_signals_keep_their_lines(tmp_path):
    c = _cfg(tmp_path)
    _device(c, "w1")
    TC._wpush(c, "w1", "t")
    w = [x["payload"] for x in _wp(c)]
    assert w[0]["to"] == "/m/chat" and "from" not in w[0]["b"]


def test_the_pinned_bar_and_the_service_worker(tmp_path):
    c = _cfg(tmp_path)
    tid = team_id(c)
    mid, _ = TC.post(c, "lead1", tid, MARK)
    assert TC.urgent(c, "lead1", mid, "w1") == ""
    u = dict(c["channels"]["people"]["w1"], id="w1")
    links = CW.nav_links(c, u, "/m")
    assert links[0] == ("/m/chat/c?id=" + urllib.parse.quote(tid), "🔴 Jānis", "u")
    mid2, _ = TC.post(c, "boss", tid, "second TEST")
    assert TC.urgent(c, "boss", mid2, "w1") == ""
    assert CW.nav_links(c, u, "/m")[0][1] == "🔴 Jānis +1"
    assert "w.navigate(ab)" in CW.SW_JS and "/\\/c\\?id=|[?&]call=1|#at=/" in CW.SW_JS     # 1.1.26: + a task card
