# -*- coding: utf-8 -*-
"""1.0.1 (scripts/receipts.py): a confirmed receipt is declined by the manager only; one person hands in at most
channels.receipts.per_hour (20) receipts an hour; a flood of receipts gives two lines, not a hundred.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_receipts import GOOD, JPEG, cfg, feed  # noqa: E402,F401
import receipts as RC  # noqa: E402


def hand_in(c, who):
    rid, err = RC.add(c, who, GOOD)
    assert rid and not err, err
    assert RC.attach(c, who, rid, JPEG) == ""
    return rid


def test_only_the_manager_declines_a_confirmed_receipt(cfg):
    rid = hand_in(cfg, "w1")
    assert RC.act(cfg, "lead1", rid, "ok") == "" and RC.get(cfg, rid)["state"] == "ok"
    assert "Only the manager" in RC.act(cfg, "acc", rid, "no")                        # the accountant sends it back with a question instead
    assert RC.act(cfg, "lead1", rid, "no", {"text": "x y"}) != "" and RC.get(cfg, rid)["state"] == "ok"
    assert RC.act(cfg, "boss", rid, "no") == ""                                       # no reason asked
    r = RC.get(cfg, rid)
    assert r["state"] == "no" and r["ok_by"] == "lead1"                               # who confirmed stays on the record
    assert [h["what"] for h in RC.history(cfg, rid)][-1] == "no"
    assert any("not accepted" in x for x in feed(cfg, "w1")) and any("you confirmed" in x for x in feed(cfg, "lead1"))
    assert rid in [x["id"] for x in RC.for_accountant(cfg, "acc")]                    # the accountant still sees it
    n = len(RC.history(cfg, rid))
    RC.act(cfg, "boss", rid, "no")
    assert len(RC.history(cfg, rid)) == n                                             # not twice
    rid2 = hand_in(cfg, "w2")
    assert RC.act(cfg, "boss", rid2, "ok") == ""
    assert 'data-op="no"' not in RC.page_list(cfg, {"id": "acc"}, "acc")
    assert 'data-op="no"' in RC.page_list(cfg, {"id": "boss"}, "acc") and "the reason — optional" in RC.page_list(cfg, {"id": "boss"}, "acc")
    rid3 = hand_in(cfg, "w1")
    assert RC.act(cfg, "lead1", rid3, "ok") == "" and RC.act(cfg, "acc", rid3, "paid") == ""
    assert RC.act(cfg, "boss", rid3, "no") != "" and RC.get(cfg, rid3)["state"] == "paid"   # a refunded receipt is not declined


def test_limit_per_hour_and_two_lines_instead_of_many(cfg):
    assert RC.scfg(cfg)["per_hour"] == 20
    ids = [hand_in(cfg, "w2") for _ in range(20)]
    rid, err = RC.add(cfg, "w2", GOOD)
    assert rid is None and "that is the limit" in err and "after" in err and "manager" in err
    assert len(RC.mine(cfg, "w2")) == 20                                             # nothing stored for the refused one
    assert len([x for x in feed(cfg, "boss") if "handed in a receipt" in x]) == 1    # one line at once, the rest counted
    assert hand_in(cfg, "w1")                                                        # the limit is per person
    RC._tail(cfg)
    assert not [x for x in feed(cfg, "boss") if "more new receipts" in x]            # the quiet time has not passed
    RC._tail(cfg, now=time.time() + RC.QUIET_MIN * 60 + 1)
    more = [x for x in feed(cfg, "boss") if "more new receipts" in x]
    assert more == ["🧾 20 more new receipts — «Receipts»."]                          # 19 of w2 and the one of w1 — the manager hears about every one
    RC._tail(cfg, now=time.time() + 2 * RC.QUIET_MIN * 60 + 2)
    assert len([x for x in feed(cfg, "boss") if "more new receipts" in x]) == 1      # once
    RC._q(cfg, "UPDATE rc SET ts=ts-3700 WHERE who='w2'")
    assert RC.add(cfg, "w2", GOOD)[0]                                                # an hour later the same person hands in again
    assert ids


def test_limit_off_and_unreadable(cfg):
    cfg["channels"]["receipts"]["per_hour"] = 0
    assert RC.scfg(cfg)["per_hour"] == 0 and all(hand_in(cfg, "w2") for _ in range(22))
    cfg["channels"]["receipts"]["per_hour"] = "many"
    assert RC.scfg(cfg)["per_hour"] == 20
