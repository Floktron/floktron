# -*- coding: utf-8 -*-
"""scripts/receipts.py: a declined receipt may be handed in once more until the end of the month, a second refusal is final;
every card says where the receipt is and whose step it is. TEST · FICTIONAL — invented people, no network."""
import datetime
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_receipts import cfg, feed, hand_in, serve  # noqa: E402,F401
import receipts as RC  # noqa: E402

T = RC.TEXT["en"]


def page(c, who, g="mine"):
    return RC.page_list(c, {"id": who}, g)


def month_end():
    d = datetime.date.today()
    return (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)


def test_declined_once_more_and_then_final(cfg):
    rid = hand_in(cfg)
    assert 'data-op="no"' not in page(cfg, "lead1", "team") and 'data-op="no"' in page(cfg, "boss", "team")      # the crew leader asks, the manager declines
    assert RC.act(cfg, "boss", rid, "no") == "" and RC.act(cfg, "boss", rid, "no") == ""                         # no reason asked; the same press twice
    r = RC.get(cfg, rid)
    assert RC.refusals(r) == 1 and RC.can_again(cfg, r) and RC.again_until(cfg, r) == month_end()                # is one refusal
    assert any(f"once more until {month_end():%d.%m}" in x for x in feed(cfg, "w1"))
    mine = page(cfg, "w1")
    assert 'data-op="again"' in mine and T["g_not"] in mine and "the decision is final" in mine and "rcz" not in mine
    assert RC.act(cfg, "lead1", rid, "again", {"text": "mine"}) == T["e_right"] and RC.act(cfg, "w1", rid, "again") == T["e_why"]
    assert RC.act(cfg, "w1", rid, "again", {"text": "gloves for work (TEST)"}) == ""
    assert RC.get(cfg, rid)["state"] == "xa" and any("once more" in x for x in feed(cfg, "acc"))
    acc = page(cfg, "acc", "acc")
    assert "gloves for work (TEST)" in acc and T["second"] in acc and T["w_xa_me"] in acc
    assert RC.act(cfg, "w1", rid, "again", {"text": "again"}) != "" and RC.act(cfg, "lead1", rid, "ok") == T["e_right"]
    assert RC.act(cfg, "acc", rid, "no", {"text": "a private purchase"}) == "" and RC.refusals(RC.get(cfg, rid)) == 2
    top, _, arch = page(cfg, "w1").partition("rcz")
    assert "18.84" not in top and "18.84" in arch and T["w_fin"] in arch and 'data-op="again"' not in arch       # in the archive, not deleted
    assert RC.act(cfg, "w1", rid, "again", {"text": "a third time"}) == T["e_no_again"]
    assert any("cannot be handed in again" in x for x in feed(cfg, "w1"))
    assert T["g_arch"] + " · 1" in page(cfg, "acc", "acc") and rid in [x["id"] for x in RC.for_accountant(cfg, "acc")]


def test_accepted_the_second_time(cfg):
    rid = hand_in(cfg)
    assert RC.act(cfg, "lead1", rid, "ok") == "" and RC.act(cfg, "boss", rid, "no", {"text": "why?"}) == ""      # declined after the confirmation
    assert RC.act(cfg, "w1", rid, "again", {"text": "for the site"}) == "" and not RC.get(cfg, rid)["ok_by"]
    assert RC.act(cfg, "acc", rid, "ok") == "" and RC.act(cfg, "acc", rid, "paid") == ""
    top, _, shut = page(cfg, "w1").partition("rcz")
    assert "18.84" not in top and T["w_paid"] in shut and f"refunded {datetime.date.today():%d.%m}" in shut
    assert "arrival not confirmed" not in shut and "Money arrived" not in shut                                   # a full refund asks nothing more


def test_the_time_to_hand_in_once_more_ends_with_the_month(cfg):
    rid = hand_in(cfg)
    assert RC.act(cfg, "boss", rid, "no") == ""
    dec = time.mktime((2026, 12, 25, 12, 0, 0, 0, 0, -1))
    RC._q(cfg, "UPDATE rc SET no_ts=? WHERE id=?", (dec, rid))
    r, d = RC.get(cfg, rid), datetime.date
    assert RC.again_until(cfg, r) == d(2026, 12, 31)
    assert RC.can_again(cfg, r, d(2026, 12, 31)) and not RC.can_again(cfg, r, d(2027, 1, 1))
    assert not RC.archived(cfg, r, d(2027, 1, 15)) and RC.archived(cfg, r, d(2027, 1, 16))                       # in sight until the 15th
    RC._q(cfg, "UPDATE rc SET no_ts=? WHERE id=?", (time.time() - 70 * 86400, rid))
    assert "The time has passed" in RC.act(cfg, "w1", rid, "again", {"text": "late"})


def test_records_made_before_the_count(cfg):
    a, b = hand_in(cfg), hand_in(cfg, amount="5,00")
    RC._q(cfg, "UPDATE rc SET state='no', back='new' WHERE id=?", (a,))
    RC._q(cfg, "UPDATE rc SET state='no', back='xa' WHERE id=?", (b,))
    assert RC.can_again(cfg, RC.get(cfg, a)) and RC.refusals(RC.get(cfg, b)) == 2 and not RC.can_again(cfg, RC.get(cfg, b))


def test_every_card_says_where_the_receipt_is(cfg):
    def now(who, g):
        return re.findall(r'<div class="now[^"]*">([^<]+)</div>', page(cfg, who, g))
    rid = hand_in(cfg)
    assert T["w_new_me"] in now("lead1", "team") and T["w_new_me"] in now("boss", "team") and any("Jānis" in x for x in now("w1", "mine"))
    assert RC.act(cfg, "lead1", rid, "q", {"text": "which site?"}) == ""
    assert now("w1", "mine") == [T["w_q_me"]] and "Pēteris" in now("lead1", "team")[0] and T["g_do"] + " · 1" in page(cfg, "w1")
    assert RC.act(cfg, "w1", rid, "answer", {"text": "Teika"}) == "" and RC.act(cfg, "lead1", rid, "ok") == ""
    assert now("acc", "acc") == [T["w_ok_me"]] and "Ilze" in now("w1", "mine")[0] and T["g_pay"] in page(cfg, "w1")
    assert RC.act(cfg, "acc", rid, "paid") == ""
    for who, g in (("w1", "mine"), ("lead1", "team"), ("acc", "acc"), ("boss", "acc")):
        assert now(who, g) == [T["w_paid"]] and page(cfg, who, g).count('<li class="d">') == 3
    for t in RC.TEXT.values():                                                       # the same keys and the same places for names in every language
        assert set(t) == set(T)
        for k, v in T.items():
            if isinstance(v, str):
                assert set(re.findall(r"{\w}", v)) == set(re.findall(r"{\w}", t[k])), k


def test_what_was_not_sent_is_said_in_the_form(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        body = req("GET", "/m/receipts/new", "w1")[1].decode()
        assert 'id="err" role="alert"' in body and "The receipt was not sent" in body
        rid = hand_in(cfg)
        assert req("POST", "/m/receipts/api", "boss", {"op": "no", "id": rid})[0] == 200
        assert req("POST", "/m/receipts/api", "w1", {"op": "again", "id": rid, "text": "for work"})[0] == 200
    finally:
        srv.shutdown()


def test_a_waiting_receipt_is_a_thing_to_decide_on_the_first_page(cfg):
    """A second receipt within ten minutes sends no second line — «Needs you» still shows it, for whoever has to press."""
    import channels as C
    import channels_web as CW
    P = C.people(cfg)
    assert "waiting for you" not in CW.page(cfg, P["boss"])
    a, b = hand_in(cfg), hand_in(cfg, amount="5,00")
    sig = CW.page_sig(cfg, P["boss"])
    home = CW.page(cfg, P["boss"])
    assert "waiting for you: 2" in home and 'id="fkwz">2<' in home and "waiting for you" not in CW.page(cfg, P["w1"])
    assert RC.act(cfg, "boss", a, "ok") == "" and RC.act(cfg, "lead1", b, "q", {"text": "which site?"}) == ""
    assert CW.page_sig(cfg, P["boss"]) != sig and "waiting for you: 1" in CW.page(cfg, P["w1"])
    assert "waiting for you: 1" in CW.page(cfg, P["acc"]) and "waiting for you" not in CW.page(cfg, P["lead1"])
