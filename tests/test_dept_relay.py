# -*- coding: utf-8 -*-
"""0.99.63: what a department got goes to the crew's conversation of the team chat (telegram.departments.to_chat) —
off by default; in the sender's name when they are in that conversation, else the manager's with the sender's name;
a picture as a file; once; at most 5 a pass; what did not go goes in the next pass. TEST · FICTIONAL — no network."""
import datetime
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import departments as DP  # noqa: E402
import dept_desk as DD  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import TEAM, make_cfg  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    c["channels"]["people"]["w1"]["tg_chat"] = "501"
    c["telegram"]["departments"] = {"enabled": True, "to_chat": True,
                                    "items": [{"id": "site1", "name": TEAM, "people": ["501", "502"]}]}
    TC.sync(c)
    return c


def msgs(cfg, who="lead1"):
    m = TC.messages(cfg, who, "t-" + TC._h("team|" + TEAM))
    return m.get("items") if isinstance(m, dict) else m


def test_off_by_default(cfg):
    cfg["telegram"]["departments"].pop("to_chat")
    data = cfg["telegram"]["data_dir"]
    DP.store(data, DD.depts(cfg, data)[0], "501", "Pēteris TEST", "note", "the corner cracked")
    assert DD.relay(cfg, data) == 0 and not os.path.exists(os.path.join(data, DD.RELAY))


def test_items_go_to_the_crew_once(cfg):
    data = cfg["telegram"]["data_dir"]
    dep = DD.depts(cfg, data)[0]
    a = DP.store(data, dep, "501", "Pēteris TEST", "photo", "the corner", JPEG, "image/jpeg")
    b = DP.store(data, dep, "502", "<b>Stranger TEST</b>", "note", "<img src=x> measure")
    assert DD.relay(cfg, data) == 2
    m = msgs(cfg)
    pic = next(x for x in m if f"№{a['n']}" in str(x.get("text")))
    assert pic["who"].startswith("Pēteris") and pic["att"] and "the corner" in pic["text"]        # the sender's own, as a file
    note = next(x for x in m if f"№{b['n']}" in str(x.get("text")))
    assert note["who"].startswith("Anna") and "Stranger TEST" in note["text"]                   # not in the crew → the manager
    assert DD.relay(cfg, data) == 0 and len(msgs(cfg)) == len(m)                                 # once
    for i in range(7):
        DP.store(data, dep, "501", "Pēteris TEST", "note", f"note {i}")
    assert DD.relay(cfg, data) == 5 and DD.relay(cfg, data) == 2                                 # at most 5 a pass


def test_older_than_two_days_is_not_sent_on_the_first_pass(cfg):
    data = cfg["telegram"]["data_dir"]
    dep = DD.depts(cfg, data)[0]
    DP.store(data, dep, "501", "Pēteris TEST", "note", "old")
    later = datetime.datetime.now() + datetime.timedelta(days=3)
    assert DD.relay(cfg, data, now=later) == 0 and DD._rjson(data, DD.RELAY)["site1"] == 1


def test_what_did_not_go_goes_next_time(cfg, monkeypatch):
    data = cfg["telegram"]["data_dir"]
    DP.store(data, DD.depts(cfg, data)[0], "501", "Pēteris TEST", "note", "a")
    monkeypatch.setattr(TC, "post", lambda *a, **k: (None, "too often"))
    seen = []
    assert DD.relay(cfg, data, log=seen.append) == 0 and seen and DD._rjson(data, DD.RELAY)["site1"] == 0
    monkeypatch.undo()
    assert DD.relay(cfg, data) == 1
