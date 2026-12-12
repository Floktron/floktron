# -*- coding: utf-8 -*-
"""1.0.1 — channels.web.passkey.member_days (30 since 1.0.2, was 60): a person who is not a manager keeps a device 30 days
without a sign-in; then the device stops signing in and the person's page link is replaced (scripts/passkey.py, page_guard.py).
A manager's device follows idle_days (7) as before. TEST · FICTIONAL data only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_idle_devices import ANDROID, IPHONE, Phone, creds, env, make_cfg  # noqa: E402,F401
import channels as C  # noqa: E402
import page_guard as PG  # noqa: E402
import passkey as PK  # noqa: E402


def test_setting(tmp_path):
    assert PG.member_days(make_cfg(tmp_path)) == 30                                  # nothing written → 30 days (1.0.2)
    assert PG.member_days(make_cfg(tmp_path, member_days=0)) == 0                    # 0 → off: everyone follows idle_days
    assert PG.member_days(make_cfg(tmp_path, member_days=60)) == 60
    assert PG.member_days(make_cfg(tmp_path, member_days="nonsense")) == 30          # unreadable → 30, never «no limit»
    assert PG.member_days(make_cfg(tmp_path, member_days=-3)) == 30 and PG.member_days(make_cfg(tmp_path, member_days=4000)) == 30


def test_a_person_keeps_the_device_30_days_then_the_link_is_replaced(env):
    cfg, pks, sent, later = env
    w, m = Phone(pks, cfg, ANDROID, "site1"), Phone(pks, cfg, IPHONE)
    assert w.register() and m.register() and w.login()[0] == 200 and m.login()[0] == 200
    key0 = C.people(cfg)["site1"]["key"]
    sent.clear()
    later(8)
    assert m.login()[0] == 403                                                       # the manager's device — closed after 7 days, as before
    assert w.login()[0] == 200                                                       # the person's device — still signs in
    assert C.people(cfg)["site1"]["key"] == key0
    later(29)
    assert w.login()[0] == 200                                                       # 29 days after the last sign-in
    later(31)
    pks.sweep(force=True)
    c = creds(pks, "site1")["LV · Android · Chrome"]
    assert c.get("exp") and c.get("burn")
    assert w.login()[0] != 200
    key1 = C.people(cfg)["site1"]["key"]
    assert key1 != key0 and C.by_key(cfg, key0) is None and C.by_key(cfg, key1)      # the old link opens nothing
    t = [x["text"] for x in sent if "Jānis TEST" in x["text"] and "link no longer works" in x["text"]]
    assert len(t) == 1 and "30 days" in t[0] and "link no longer works" in t[0] and "new link" in t[0]
    later(0.01)
    pks.sweep(force=True)
    assert len([x for x in sent if "Jānis TEST" in x["text"] and "link no longer works" in x["text"]]) == 1 and C.people(cfg)["site1"]["key"] == key1   # once


def test_a_key_closed_by_the_former_rule_is_accepted_again(env):
    cfg, pks, sent, later = env
    w = Phone(pks, cfg, ANDROID, "site1")
    assert w.register() and w.login()[0] == 200
    later(10)
    st = pks.load()
    st["creds"]["site1"][0]["exp"] = 1                                               # as 1.0.0 left it: closed after 7 days
    pks.save(st)
    pks.sweep(force=True)
    assert not creds(pks, "site1")["LV · Android · Chrome"].get("exp") and w.login()[0] == 200


def test_off_everyone_follows_idle_days(tmp_path, monkeypatch):
    import time
    sent = []
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: sent.append(text) or "")
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    cfg = make_cfg(tmp_path, member_days=0)
    pks = PK.Passkeys(cfg)
    w = Phone(pks, cfg, ANDROID, "site1")
    assert w.register() and w.login()[0] == 200
    key0 = C.people(cfg)["site1"]["key"]
    clock[0] += 8 * 86400
    pks.swept = 0
    assert w.login()[0] == 403                                                       # 7 days, as in 1.0.0
    assert C.people(cfg)["site1"]["key"] == key0 and "7 days" in sent[-1]            # and the link stays


def test_remind_setting(tmp_path):
    assert PG.remind_days(make_cfg(tmp_path)) == 14                                  # 1.0.2: nothing written → 14 days
    assert PG.remind_days(make_cfg(tmp_path, remind_days=0)) == 0                    # 0 → off
    assert PG.remind_days(make_cfg(tmp_path, remind_days="x")) == 14


def test_the_manager_is_asked_once_after_14_days(env):
    cfg, pks, sent, later = env
    w = Phone(pks, cfg, ANDROID, "site1")
    assert w.register() and w.login()[0] == 200
    sent.clear()
    later(13)
    pks.sweep(force=True)
    assert not [x for x in sent if "Jānis TEST" in x["text"]]                        # 13 days — nothing yet
    later(2)
    pks.sweep(force=True)
    t = [x["text"] for x in sent if "Jānis TEST" in x["text"]]
    assert len(t) == 1 and "14 days" in t[0] and "Still works with you" in t[0] and "Switch off" in t[0]
    later(1)
    pks.sweep(force=True)
    assert len([x for x in sent if "Jānis TEST" in x["text"]]) == 1                  # once per absence
    assert w.login()[0] == 200                                                       # the device still signs in — only a question
    later(15)
    pks.sweep(force=True)
    assert len([x for x in sent if "Still works with you" in x["text"]]) == 2        # back, then away again — a new question


def test_no_question_about_a_manager(env):
    cfg, pks, sent, later = env
    m = Phone(pks, cfg, IPHONE)
    assert m.register() and m.login()[0] == 200
    sent.clear()
    later(15)
    pks.sweep(force=True)
    assert not [x for x in sent if "Still works with you" in x["text"]]
