# -*- coding: utf-8 -*-
"""scripts/receipts.py: receipts of this month and the one before are taken, by the date on the receipt; without an explanation
in time a receipt closes by itself; a notification leads to its receipt. TEST · FICTIONAL — invented people, no network."""
import datetime
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_receipts import GOOD, JPEG, cfg, feed, hand_in  # noqa: E402,F401
import receipt_photo as RP  # noqa: E402
import receipts as RC  # noqa: E402

T = RC.TEXT["en"]
TODAY = datetime.date.today()
FIRST = RC._month(TODAY, -1)                       # the first day that is still taken
OLD = FIRST - datetime.timedelta(days=1)
NEXT_END = RC._month(TODAY, 2) - datetime.timedelta(days=1)


def paper(*days, total="18.84"):
    texts = ["SIA SHOP TEST", "Diesel 12.00 L", f"Total EUR {total}", *(f"{d:%d.%m.%Y}" for d in days)]
    return [(0.95, 0.95 - i * 0.05, t) for i, t in enumerate(texts)]


@pytest.fixture
def photo(cfg, monkeypatch):
    """A reader that «sees» the given paper."""
    seen = {"L": paper(TODAY)}
    cfg["channels"]["receipts"].update(photo_check=True, explain=True)
    monkeypatch.setattr(RP, "reader", lambda: "test")
    monkeypatch.setattr(RP, "lines", lambda path, folder=None: seen["L"])
    monkeypatch.setattr(RP, "start", lambda key, job: job() or True)
    return seen


def page(c, who, g="mine"):
    return RC.page_list(c, {"id": who}, g)


def test_the_months_are_counted_by_the_calendar(cfg):
    d = datetime.date
    assert RC.taken_from(cfg, d(2027, 1, 31)) == d(2026, 12, 1) and RC.taken_from(cfg, d(2026, 12, 1)) == d(2026, 11, 1)
    assert RC.lives_until(cfg, d(2026, 11, 3)) == d(2026, 12, 31) and RC.lives_until(cfg, d(2026, 12, 31)) == d(2027, 1, 31)
    cfg["channels"]["receipts"]["past_months"] = 0
    assert RC.taken_from(cfg, d(2027, 1, 31)) == d(2027, 1, 1)
    cfg["channels"]["receipts"]["past_months"] = -1
    assert RC.taken_from(cfg) is None and RC.lives_until(cfg, d(2026, 11, 3)) is None
    for bad in ("1", True, None, 99, -5):
        cfg["channels"]["receipts"]["past_months"] = bad
        assert RC.scfg(cfg)["past_months"] == 1


def test_the_latest_date_that_is_not_in_the_future_counts():
    far = TODAY + datetime.timedelta(days=40)
    assert RP.day_of(paper(OLD, TODAY, far)) == TODAY.isoformat() and RP.day_of(paper(far)) == "" and RP.day_of(paper()) == ""


def test_a_typed_old_day_is_refused_and_nothing_is_written(cfg):
    rid, err = RC.add(cfg, "w1", dict(GOOD, day=OLD.isoformat()))
    assert rid is None and f"{OLD:%d.%m.%Y}" in err and f"{FIRST:%d.%m.%Y}" in err and "e-mail" in err
    assert RC._q(cfg, "SELECT * FROM rc") == []
    assert RC.add(cfg, "w1", dict(GOOD, day=FIRST.isoformat()))[1] == ""
    assert f'min="{FIRST}"' in RC.page_new(cfg, {"id": "w1"}) and f"{FIRST:%d.%m.%Y}" in RC.page_new(cfg, {"id": "w1"})


def test_an_old_paper_is_refused_at_once_and_goes_to_nobody(cfg, photo):
    photo["L"] = paper(OLD)
    rid, err = RC.add(cfg, "w1", GOOD)                       # typed as today, the paper says otherwise
    assert rid and not err
    assert f"{OLD:%d.%m.%Y}" in RC.attach(cfg, "w1", rid, JPEG)
    assert RC.mine(cfg, "w1") == [] and RC.for_accountant(cfg, "acc") == [] and feed(cfg, "w1") + feed(cfg, "lead1") + feed(cfg, "acc") == []
    assert not os.path.exists(RC.files_dir(cfg)) or os.listdir(RC.files_dir(cfg)) == []
    photo["L"] = paper(FIRST)
    assert RC.get(cfg, hand_in(cfg))["state"] == "new"


def test_an_unread_date_is_taken_with_a_calm_note(cfg, photo):
    photo["L"] = paper()
    assert RC.get(cfg, hand_in(cfg))["state"] == "new"
    assert T["ph_noday"] in page(cfg, "lead1", "team") and "⚠ " + T["ph_noday"] not in page(cfg, "lead1", "team")


def test_read_later_and_too_old_is_closed_by_the_system(cfg, photo, monkeypatch):
    monkeypatch.setattr(RP, "over", lambda *a, **k: None)     # at the hand-in the photo was not read in time
    photo["L"] = paper(OLD)
    rid = hand_in(cfg)
    r = RC.get(cfg, rid)
    assert r["state"] == "no" and r["shut"] == "old" and not RC.can_again(cfg, r)
    assert feed(cfg, "lead1") == [] and len(feed(cfg, "w1")) == 1 and f"{OLD:%d.%m.%Y}" in feed(cfg, "w1")[0]
    assert T["w_old"] in page(cfg, "w1") and 'data-op="again"' not in page(cfg, "w1")


def test_handed_in_before_the_rule_is_not_refused_by_its_date(cfg, photo, monkeypatch):
    monkeypatch.setattr(RP, "over", lambda *a, **k: None)
    photo["L"] = paper(OLD)
    RC._q(cfg, "UPDATE kv SET v=1000 WHERE k='days_from'")
    rid = hand_in(cfg)
    assert RC.get(cfg, rid)["state"] != "no" and RC.explain_until(cfg, RC.get(cfg, rid)) == NEXT_END
    RC._q(cfg, "UPDATE rc SET ts=? WHERE id=?", (time.time() - 200 * 86400, rid))
    assert RC.explain_until(cfg, RC.get(cfg, rid)) == NEXT_END                       # the full time from the day the rule came


def test_without_an_explanation_it_closes_by_itself(cfg, photo):
    photo["L"] = paper(TODAY, total="99.99")
    rid = hand_in(cfg)
    r = RC.get(cfg, rid)
    assert r["state"] == "x" and f"until {NEXT_END:%d.%m}" in feed(cfg, "w1")[0]
    assert f"Explain it until {NEXT_END:%d.%m}" in page(cfg, "w1")
    top = page(cfg, "acc", "acc").partition(T["g_person"])
    assert top[1] and "18.84" in top[2] and "18.84" not in top[0] and T["g_person"] in page(cfg, "lead1", "team")    # seen: whose answer is awaited
    assert RC.sweep(cfg, NEXT_END) == 0 and RC.sweep(cfg, NEXT_END + datetime.timedelta(days=1)) == 1
    r = RC.get(cfg, rid)
    assert r["state"] == "no" and r["shut"] == "none" and not RC.can_again(cfg, r)
    assert T["w_none"].format(d=f"{NEXT_END:%d.%m}") in page(cfg, "w1") and feed(cfg, "lead1") == []
    assert RC.act(cfg, "w1", rid, "explain", {"text": "too late"}) != "" and RC.act(cfg, "w1", rid, "again", {"text": "too late"}) == T["e_no_again"]


def test_a_late_explanation_is_not_taken(cfg, photo, monkeypatch):
    photo["L"] = paper(TODAY, total="99.99")
    rid = hand_in(cfg)
    monkeypatch.setattr(RC, "explain_until", lambda c, r: TODAY - datetime.timedelta(days=1))
    assert "Closed" in RC.act(cfg, "w1", rid, "explain", {"text": "a day late"}) and RC.get(cfg, rid)["state"] == "no"


def test_a_link_for_another_account_says_so(cfg):
    hand_in(cfg)
    for g in ("team", "acc"):
        p = page(cfg, "w1", g)
        assert "You are signed in as Pēteris TEST" in p and "18.84" not in p
    assert "18.84" in page(cfg, "w1") and "You are signed in" not in page(cfg, "lead1", "team")


@pytest.mark.parametrize("lang", ["en", "ru", "lv"])
def test_the_line_of_today_leaves_when_explained(cfg, lang):
    text = RC.TEXT[lang]["n_xd"].format(d="31.12")
    assert RC._says(text, "n_xd") and not RC._says(text, "n_none")


def test_food_is_taken_only_when_the_settings_name_it(cfg):
    assert RC.add(cfg, "w1", dict(GOOD, cat="food"))[1] == T["e_cat"]
    form = RC.page_new(cfg, {"id": "w1"})
    assert 'data-c="food"' not in form and T["no_food"] in form and 'data-c="materials"' in form
    cfg["channels"]["receipts"]["categories"] = ["fuel", "food"]
    form = RC.page_new(cfg, {"id": "w1"})
    assert RC.add(cfg, "w1", dict(GOOD, cat="food"))[1] == "" and 'data-c="food"' in form and T["no_food"] not in form
