# -*- coding: utf-8 -*-
"""scripts/receipts.py: the page of one receipt — where it is, the whole path, the decision right there; the manager may decide while
the receipt is with the person. TEST · FICTIONAL — invented people, no network."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_receipts import cfg, feed, hand_in, serve  # noqa: E402,F401
import receipts as RC  # noqa: E402

T = RC.TEXT["en"]


def one(c, who, rid):
    return RC.page_one(c, {"id": who}, str(rid))


def with_the_person(c, st):
    rid = hand_in(c)
    if st == "q":
        assert RC.act(c, "lead1", rid, "q", {"text": "which site?"}) == ""
    else:
        RC._q(c, "UPDATE rc SET state='x', back='new' WHERE id=?", (rid,))
    return rid


def test_the_page_follows_the_receipt_and_shows_the_whole_path(cfg):
    rid = hand_in(cfg)
    p = one(cfg, "lead1", rid)
    assert "18.84" in p and 'data-op="ok"' in p and p.count(T["hist"]) == 1 and "<details" not in p and '<img class="fpic" src="/m/receipts/f/' in p
    assert RC.act(cfg, "lead1", rid, "ok") == ""
    assert 'data-op="paid"' in one(cfg, "acc", rid) and 'data-op="ok"' not in one(cfg, "lead1", rid) and T["st"]["ok"] in one(cfg, "lead1", rid)
    assert RC.act(cfg, "acc", rid, "paid") == ""
    p = one(cfg, "w1", rid)
    assert T["st"]["paid"] in p and p.count("<li ") == 4 and p.split(T["hist"])[1].count(".202") == 4       # every step with its day and time
    assert RC.GO_RX.match(f"/m/receipts?id={rid}") and not RC.GO_RX.match("/m/receipts?id=1&x=2") and not RC.GO_RX.match("/m/receipts?id=")


def test_only_those_who_may_see_it(cfg):
    rid = hand_in(cfg)
    for who, n in (("w2", rid), ("w1", 999), ("w1", "1 OR 1=1"), ("w1", "9" * 30), ("w1", "<b>")):
        p = one(cfg, who, n)
        assert ("18.84" in p) == (who == "w1") and f'data-id="{n}"' not in p and T["only_one"] in p and T["h_mine"] in p and "OR 1" not in p and "<b><" not in p


@pytest.mark.parametrize("st", ["x", "q"])
def test_the_manager_need_not_wait(cfg, st):
    rid = with_the_person(cfg, st)
    p = one(cfg, "boss", rid)
    assert T["b_ok"] in p and 'data-op="no"' in p and 'data-op="ok"' not in one(cfg, "lead1", rid) + one(cfg, "acc", rid)
    assert RC.act(cfg, "lead1", rid, "ok") == T["e_state"] and RC.act(cfg, "acc", rid, "no") == T["e_state"]        # the manager only
    assert RC.act(cfg, "boss", rid, "ok") == "" and RC.get(cfg, rid)["state"] == "ok" and RC.act(cfg, "boss", rid, "ok") in ("", T["e_state"])
    assert any("18.84" not in x and "Receipts" in x for x in feed(cfg, "acc"))
    other = with_the_person(cfg, st)
    assert RC.act(cfg, "boss", other, "no", {"text": "private"}) == ""
    r = RC.get(cfg, other)
    assert r["state"] == "no" and RC.refusals(r) == 1 and RC.can_again(cfg, r) and 'data-op="again"' in one(cfg, "w1", other)


@pytest.mark.parametrize("st", ["x", "xa"])
def test_a_question_instead_of_the_explanation(cfg, st):
    rid = with_the_person(cfg, "x")
    if st == "xa":
        assert RC.act(cfg, "w1", rid, "explain", {"text": "gloves"}) == ""
    assert RC.act(cfg, "boss", rid, "q") == T["e_q"] and RC.act(cfg, "boss", rid, "q", {"text": "for which site?"}) == ""
    assert "for which site?" in one(cfg, "w1", rid) and 'data-op="answer"' in one(cfg, "w1", rid) and 'data-op="q"' not in one(cfg, "boss", rid)
    n = len(feed(cfg, "boss"))
    assert RC.act(cfg, "w1", rid, "answer", {"text": "house 12"}) == ""
    assert RC.get(cfg, rid)["state"] == "xa" and len(feed(cfg, "boss")) == n + 1                 # back for the decision, and the one who asked hears
    assert RC.act(cfg, "boss", rid, "ok") == ""


def test_nobody_decides_their_own(cfg):
    rid = hand_in(cfg, "boss")
    RC._q(cfg, "UPDATE rc SET state='x', back='ok' WHERE id=?", (rid,))
    assert RC.act(cfg, "boss", rid, "ok") == T["e_state"] and 'data-op="ok"' not in one(cfg, "boss", rid)


def test_over_http(cfg, monkeypatch):
    rid = hand_in(cfg)
    srv, req = serve(cfg, monkeypatch)
    try:
        code, body = req("GET", f"/m/receipts?id={rid}", "lead1")[:2]
        assert code == 200 and "18.84" in body.decode()
        code, body = req("GET", f"/m/receipts?id={rid}", "w2")[:2]
        assert code == 200 and "18.84" not in body.decode()
    finally:
        srv.shutdown()
