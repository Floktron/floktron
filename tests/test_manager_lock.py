# -*- coding: utf-8 -*-
"""0.99.26 — the manager's Telegram account alone no longer decides the manager's phone check:
  A. a manager who has a device: «Turn off protection» and «Allow» a new device are not Telegram buttons any more —
     a device already added signs the answer, or it is typed on the company computer (scripts/passkey.py);
  B. the confirmation of actions never goes back to Telegram buttons by itself (scripts/action_gate.py);
  C. lockdown — one command on the company computer (scripts/lockdown.py).
TEST · FICTIONAL — fictional people; no network: Telegram is a list in memory, the «phone» is the test's own key."""
import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import action_gate as AG  # noqa: E402
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import lockdown as LD  # noqa: E402
import page_guard as PG  # noqa: E402
import passkey as PK  # noqa: E402
from test_idle_devices import ANDROID, IPHONE, ORIGIN, RPH, H, Phone, cdata, env, make_cfg  # noqa: E402,F401

DAY = 86400


def tg_register(phone):
    """The old way: «Allow» pressed in the manager's Telegram chat — and nothing else."""
    aid = phone.api("ask")[1]["id"]
    phone.pks.on_press("ask-" + aid, True)
    return aid, phone.api("reg-opts", {"id": aid})[1].get("ok", False)


def signed(phone, aid, fp, ans):
    """What a device already added sends to /m/act/answer."""
    phone.n += 1
    ad = RPH + bytes([0x05]) + phone.n.to_bytes(4, "big")
    cd = cdata("webauthn.get", PK.b64u(PK.act_challenge(aid, fp, ans)))
    return {"act": aid, "ans": ans, "id": PK.b64u(phone.cid), "clientDataJSON": PK.b64u(cd), "authenticatorData": PK.b64u(ad),
            "signature": PK.b64u(phone.sign(ad + hashlib.sha256(cd).digest()))}


# ------------------------------------------------------------------ A
def test_first_device_of_a_manager_is_still_allowed_in_telegram(env):
    cfg, pks, sent, _ = env
    a = Phone(pks, cfg, ANDROID)
    aid, ok = tg_register(a)
    assert ok and sent[0]["buttons"]                                   # nothing to protect yet: the usual «Allow / No»


def test_second_device_of_a_manager_is_not_allowed_by_a_telegram_button(env):
    cfg, pks, sent, _ = env
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    thief = Phone(pks, cfg, IPHONE)
    n = len(sent)
    aid, ok = tg_register(thief)                                       # the manager's Telegram is in other hands
    assert not ok
    assert sent[n]["buttons"] == [] and "passkey.py allow" in sent[n]["text"]
    assert pks.load()["asks"][aid]["state"] == "wait"
    assert len(pks.load()["creds"]["manager"]) == 1


def test_a_device_already_added_signs_the_answer_for_a_new_one(env):
    cfg, pks, sent, _ = env
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    new = Phone(pks, cfg, IPHONE)
    aid = new.api("ask")[1]["id"]
    (did, fp, what, text), = pks.dev_waiting()
    assert did == "d-" + aid and "manager" in what and "iPhone" in text
    u = C.people(cfg)["manager"]
    assert CW.act_api(cfg, pks, u, "opts", {"id": did, "ans": "y"})[0] == 200
    worker = C.people(cfg)["site1"]
    assert CW.act_api(cfg, pks, worker, "answer", signed(a, did, fp, "y"))[0] == 403          # not a manager
    assert CW.act_api(cfg, pks, u, "answer", signed(a, did, fp, "n") | {"ans": "y"})[0] == 403  # a signature under «No» is not «Allow»
    assert CW.act_api(cfg, pks, u, "answer", signed(new, did, fp, "y"))[0] == 403              # the new device cannot let itself in
    assert pks.load()["asks"][aid]["state"] == "wait"
    assert CW.act_api(cfg, pks, u, "answer", signed(a, did, fp, "y"))[0] == 200
    assert new.api("reg-opts", {"id": aid})[1]["ok"]
    assert pks.dev_waiting() == []


def test_turn_off_from_telegram_does_nothing_once_a_manager_has_a_device(env):
    cfg, pks, sent, _ = env
    a, w = Phone(pks, cfg, ANDROID), Phone(pks, cfg, IPHONE, pid="site1")
    assert a.register() and w.register()
    out = pks.on_press("off-manager", True)
    assert "passkey.py off manager" in out[0][0] and pks.enabled("manager") and a.login()[0] == 200
    out = pks.on_press("off-site1", True)                              # the devices of the team are decided on the page too
    assert "not in Telegram" in out[0][0] and pks.enabled("site1") and w.login()[0] == 200


def test_turn_off_from_telegram_works_while_no_manager_has_a_device(env):
    cfg, pks, sent, _ = env
    w = Phone(pks, cfg, IPHONE, pid="site1")
    assert w.register()
    assert "is off" in pks.on_press("off-site1", True)[0][0] and not pks.enabled("site1")


def test_old_behaviour_is_a_setting(tmp_path, monkeypatch):
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    cfg = make_cfg(tmp_path, manager_telegram=True)
    pks = PK.Passkeys(cfg)
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    pks.on_press("off-manager", True)
    assert not pks.enabled("manager")


def test_company_computer_allow_and_off(env, monkeypatch, capsys):
    cfg, pks, sent, _ = env
    monkeypatch.setattr(C, "load_cfg", lambda path=None: cfg)
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    new = Phone(pks, cfg, IPHONE)
    aid = new.api("ask")[1]["id"]
    assert PK.main(["list"]) == 0 and f"allow {aid}" in capsys.readouterr().out
    assert PK.main(["allow"]) == 0                                     # one device waits — no id needed
    assert new.api("reg-opts", {"id": aid})[1]["ok"]
    assert PK.main(["allow"]) == 1                                     # nothing waits any more
    assert PK.main(["off", "nobody"]) == 1
    assert PK.main(["off", "manager"]) == 0 and "Telegram buttons" in capsys.readouterr().out
    assert not pks.enabled("manager")


# ------------------------------------------------------------------ B
def gate(cfg, tmp_path, said, out):
    return AG.confirm(cfg, "iban-ok", "TEST supplier · LV00…0000", ["TEST supplier", "LV00TEST0000"], data=str(tmp_path / "data"),
                      out=out.append, ask=lambda c, text, buttons: said.append((text, buttons)) or "")


def test_gate_does_not_go_back_to_buttons_when_every_device_is_closed(env, tmp_path):
    cfg, pks, sent, later = env
    assert AG.channel(cfg) == "telegram"                               # a manager who never had a device: buttons, as before
    a = Phone(pks, cfg, ANDROID)
    assert a.register() and AG.channel(cfg) == "passkey"
    later(8)
    n = len(sent)
    pks.sweep(force=True)                                              # 7 days without a sign-in: the key is closed
    assert AG._signers(cfg) == {} and AG.channel(cfg) == "passkey"
    assert "no Telegram buttons" in sent[n]["text"]                    # the manager is told what changed
    said, out = [], []
    assert gate(cfg, tmp_path, said, out) is False
    assert said[0][1] is None and "passkey.py allow" in said[0][0]     # no buttons; how to bring the device back
    assert any("No device" in x for x in out)
    C.record(cfg, "act", "whatever", "y", "111", "manager")            # a press from the manager's chat counts for nothing
    assert gate(cfg, tmp_path, said, out) is False


def test_gate_fallback_telegram_is_an_explicit_setting(env):
    cfg, pks, sent, later = env
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    later(8)
    pks.sweep(force=True)
    cfg["actions"] = {"fallback": "telegram"}
    assert AG.channel(cfg) == "telegram"
    cfg["actions"] = {"fallback": "nonsense"}
    assert AG.channel(cfg) == "passkey"                                # unreadable → wait, never «buttons»


# ------------------------------------------------------------------ C
def test_lockdown_on_off(env, tmp_path):
    cfg, pks, sent, _ = env
    d = C.data_dir(cfg)
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    said, out = [], []
    AG.channel(cfg)
    assert gate(cfg, tmp_path, said, out) is False and AG.waiting(cfg, data=str(tmp_path / "data"))
    new = Phone(pks, cfg, IPHONE)
    aid = new.api("ask")[1]["id"]
    ep = pks.load()["epoch"].get("manager", 0)
    assert not LD.active(d)
    assert LD.turn_on(d) == (True, 1, 1)
    assert LD.turn_on(d)[0] is False                                   # already on
    assert LD.active(d) and LD.active_cfg(cfg) and "ON" in LD.line(cfg)
    assert pks.load()["epoch"]["manager"] == ep + 1                    # every open session ended
    assert pks.load()["asks"][aid]["state"] == "no" and pks.dev_waiting() == []
    assert AG.waiting(cfg, data=str(tmp_path / "data")) == []          # the waiting question fell away
    out.clear()
    assert gate(cfg, tmp_path, said, out) is False and "Lockdown" in out[0] and len(said) == 1   # nothing new is asked
    g = PG.Guard(cfg)
    assert g.closed() and g.enter(H(ANDROID)) == (403, "closed")
    assert g.enter(H(ANDROID, outside=False)) is None                  # this computer keeps working
    assert LD.turn_off(d) and not LD.active(d) and not g.closed()
    assert LD.turn_off(d) is False
    rows = [json.loads(x) for x in open(os.path.join(d, "lockdown.jsonl"), encoding="utf-8")]
    assert [r["what"] for r in rows] == ["on", "off"]


def test_lockdown_skips_telegram_presses_for_good(env):
    cfg, pks, sent, _ = env
    d = C.data_dir(cfg)
    g = PG.Guard(cfg)
    g.process()                                                        # the first run starts at the end of the file
    LD.turn_on(d)
    C.record(cfg, "guard", "out", "y", "111", "manager")               # «Sign out everywhere» pressed in a taken-over chat
    keys = {p: u["key"] for p, u in C.people(cfg).items()}
    g.process()
    LD.turn_off(d)
    g.process()                                                        # not acted on after the unlock either
    assert {p: u["key"] for p, u in C.people(cfg).items()} == keys


def test_lockdown_file_that_does_not_read_counts_as_on(tmp_path):
    d = str(tmp_path)
    with open(os.path.join(d, "lockdown.json"), "w", encoding="utf-8") as f:
        f.write("{broken")
    assert LD.active(d)


def test_lockdown_cli(env, monkeypatch, capsys):
    cfg, pks, sent, _ = env
    import task_notice
    d = C.data_dir(cfg)
    monkeypatch.setattr(task_notice, "data_dir", lambda c: d)
    assert LD.main(["--config", "/nonexistent.yaml"]) == 0 and "off" in capsys.readouterr().out
    assert LD.main(["on", "--config", "/nonexistent.yaml"]) == 0 and "Locked" in capsys.readouterr().out
    assert LD.main(["status", "--config", "/nonexistent.yaml"]) == 0 and "ON" in capsys.readouterr().out
    assert LD.main(["off", "--config", "/nonexistent.yaml"]) == 0 and "Unlocked" in capsys.readouterr().out


def test_health_line(env):
    cfg, pks, sent, _ = env
    import health
    d = C.data_dir(cfg)
    assert health.check_lock(cfg, d) is None
    LD.turn_on(d)
    r = health.check_lock(cfg, d)
    assert r and r["st"] == "bad" and "lockdown.py off" in json.dumps(r)


def test_bot_takes_nothing_from_a_manager_or_a_debugger_under_lockdown(tmp_path):
    from test_bot_security import msg, press
    from test_debuggers import bot, invite
    b, api = bot(tmp_path)
    code = invite(b, api)
    b.handle(msg(555, "/start " + code))                               # a trusted debugger joined
    d = b.dbg_dir()
    LD.turn_on(d)
    n9, n5, n7 = len(api.to(999)), len(api.to(555)), len(api.to(777))
    b.handle(msg(999, "/debugger add Thief (TEST)"))
    b.handle(msg(999, "/debuggers"))
    b.handle(press(999, "fk:guard:out:y"))
    b.handle(msg(555, "/journal"))
    new9 = api.to(999)[n9:]
    assert len(new9) == 1 and "lockdown" in new9[0]["text"].lower()    # one line, once
    assert len(api.to(555)) == n5 + 1
    import debuggers as dg
    assert len(dg.listed(dg.load(d))) == 1                                        # nobody was added
    actions = os.path.join(d, "task_actions.jsonl")
    assert not os.path.exists(actions) or "guard" not in open(actions, encoding="utf-8").read()   # the press was not written
    b.handle(msg(777, "/help"))                                        # a team member's chat goes on
    assert len(api.to(777)) > n7
    LD.turn_off(d)
    b.handle(msg(999, "/debuggers"))
    assert len(api.to(999)) == n9 + 2
