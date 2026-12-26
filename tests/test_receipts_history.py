# -*- coding: utf-8 -*-
"""The whole way of a receipt (scripts/receipts.py, docs/RECEIPTS.md): the receipt issued → handed in → declined →
handed in once more → declined for the second time → the end; one event a line, also when the second try is a new photo.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import datetime
import time

from test_receipts import GOOD, RC, TC, cfg, feed, hand_in  # noqa: F401

TODAY = datetime.date.today().isoformat()


def whats(c, rid):
    return [h["what"] for h in RC.way(c, RC.get(c, rid))]


def test_the_whole_way_of_one_record(cfg):
    t = RC.TEXT["en"]
    rid = hand_in(cfg, "boss", tm="10:27")                                       # the manager tries the whole way alone
    assert RC.act(cfg, "boss", rid, "no") == "" and RC.can_again(cfg, RC.get(cfg, rid))
    assert 'data-op="again"' in RC.row_html(cfg, RC.get(cfg, rid), "boss", TC.people(cfg), "mine")
    assert RC.act(cfg, "boss", rid, "again", {"text": ""}) == t["e_why"] and RC.act(cfg, "w1", rid, "again", {"text": "yes"}) == t["e_right"]
    assert RC.act(cfg, "boss", rid, "again", {"text": "glue for the site (TEST)"}) == "" and RC.get(cfg, rid)["state"] == "xa"
    assert RC.act(cfg, "acc", rid, "no", {"text": "private (TEST)"}) == ""
    r = RC.get(cfg, rid)
    H = RC.way(cfg, r)
    assert [h["what"] for h in H] == ["slip", "add", "no", "again", "no", "fin"]
    assert H[0]["when"].endswith(" 10:27") and all(len(h["when"]) == 16 for h in H[:-1])
    assert H[3]["text"] == "glue for the site (TEST)" and H[4]["label"] == t["l_no2"] and H[5]["label"] == t["fin"].format(a=2, b=2)
    assert not RC.can_again(cfg, r) and RC.act(cfg, "boss", rid, "again", {"text": "once more"}) == t["e_no_again"]
    html = RC.row_html(cfg, r, "boss", TC.people(cfg), "mine", full=True)
    assert html.count(t["hist"]) == 1 and t["twice"] not in html and "handed in: 2, declined: 2" in html and 'data-op="again"' not in html


def test_the_same_paper_with_a_new_photo(cfg):
    a = hand_in(cfg)
    d = dict(GOOD, day=TODAY)
    assert RC.twin(cfg, "w1", d) is None                                         # not declined — nothing to ask
    assert RC.act(cfg, "boss", a, "no", {"text": "private (TEST)"}) == ""
    assert RC.twin(cfg, "w1", d)["id"] == a and RC.twin(cfg, "w2", d) is None and RC.twin(cfg, "w1", dict(d, amount="1,00")) is None
    assert RC.add(cfg, "w1", dict(d, same="yes", note=" "))[1] == RC.TEXT["en"]["twin_t"]
    b = hand_in(cfg, same="yes", note="tiles for House TEST 12")
    assert RC.get(cfg, a)["next"] == b and RC.get(cfg, b)["state"] == "xa" and any("a second time" in x for x in feed(cfg, "acc"))
    assert whats(cfg, b) == ["slip", "add", "no", "again"] and whats(cfg, a)[-1] == "no"
    assert not RC.can_again(cfg, RC.get(cfg, a))
    assert RC.act(cfg, "acc", b, "no", {"text": "no (TEST)"}) == ""
    assert whats(cfg, b) == ["slip", "add", "no", "again", "no", "fin"] and "handed in: 2, declined: 2" in RC.way(cfg, RC.get(cfg, b))[-1]["label"]
    assert RC.twin(cfg, "w1", d)["id"] == b and RC.add(cfg, "w1", dict(d, same="yes"))[1] == RC.TEXT["en"]["e_no_again"]
    c = hand_in(cfg, same="no")                                                  # a different receipt: the usual way, and the decider is told
    assert RC.get(cfg, c)["state"] == "new" and "different receipt" in RC.history(cfg, c)[0]["text"]


def test_only_until_the_end_of_the_month(cfg):
    rid = hand_in(cfg)
    assert RC.act(cfg, "boss", rid, "no", {"text": "private (TEST)"}) == ""
    RC._q(cfg, "UPDATE rc SET no_ts=? WHERE id=?", (time.time() - 40 * 86400, rid))
    assert not RC.can_again(cfg, RC.get(cfg, rid)) and "has passed" in RC.act(cfg, "w1", rid, "again", {"text": "yes"})
    assert whats(cfg, rid) == ["slip", "add", "no"]                              # events only: no reminders among them


def test_the_time_and_the_records_made_before(cfg):
    assert RC.add(cfg, "w1", dict(GOOD, tm="25:00"))[1] == RC.TEXT["en"]["e_tm"]
    rid = hand_in(cfg)
    assert len(RC.way(cfg, RC.get(cfg, rid))[0]["when"]) == 10                  # no time known — only the day, no 00:00
    a, b = hand_in(cfg, "w2", amount="10,80"), hand_in(cfg, "w2", amount="10,80")
    assert RC.act(cfg, "boss", a, "no", {"text": "x y"}) == ""
    html = RC.row_html(cfg, RC.get(cfg, b), "boss", TC.people(cfg), "acc", full=True)
    assert "same date and amount" in html and f'/m/receipts?id={a}"' in html      # two separate records are not glued, a link leads to the other


def test_one_receipt_is_short_and_leads_to_the_person(cfg):
    t, P = RC.TEXT["en"], TC.people(cfg)
    rid = hand_in(cfg)
    show = lambda who, view, **k: RC.row_html(cfg, RC.get(cfg, rid), who, P, view, **k)
    html = show("lead1", "team", full=True)
    assert 'data-dm="w1"' in html and t["b_write"] in html and t["twice"] not in html
    assert 'data-dm="w1"' not in show("w1", "mine", full=True) and "data-dm=" not in show("lead1", "team")
    assert t["b_open"] in show("lead1", "team") and t["hist"] not in show("lead1", "team")
    assert RC.act(cfg, "boss", rid, "no", {"text": "private (TEST)"}) == "" and t["twice"] not in show("acc", "acc", full=True)
    assert RC.act(cfg, "w1", rid, "again", {"text": "glue for the site (TEST)"}) == ""
    assert t["twice"] in show("acc", "acc", full=True) and t["twice"] in show("acc", "acc") and "the accountant decides" not in show("acc", "acc")
    assert RC.act(cfg, "acc", rid, "no", {"text": "private (TEST)"}) == "" and t["twice"] not in show("acc", "acc", full=True)
