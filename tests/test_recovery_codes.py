# -*- coding: utf-8 -*-
"""0.99.27 — recovery codes of a manager (scripts/passkey.py): made only on the company computer, shown once, kept as
hashes; a code typed on a new device stands in for the answer of a device already added; one code works once; five
wrong ones in an hour close the field; under the lockdown codes do not work.
TEST · FICTIONAL — fictional people; no network: Telegram is a list in memory."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import lockdown as LD  # noqa: E402
import passkey as PK  # noqa: E402
from test_idle_devices import ANDROID, IPHONE, Phone, env, make_cfg  # noqa: E402,F401

HOUR = 1 / 24


def ready(env):
    cfg, pks, sent, later = env
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    return cfg, pks, sent, later, pks.codes_new("manager")


def test_codes_are_shown_once_and_kept_as_hashes(env):
    cfg, pks, sent, later, codes = ready(env)
    assert len(codes) == PK.CODE_N == len(set(codes)) and all(len(c) == 19 and c.count("-") == 3 for c in codes)
    raw = open(pks.path, encoding="utf-8").read()
    assert not any(c in raw or c.replace("-", "") in raw for c in codes)
    assert pks.codes_left("manager") == PK.CODE_N
    assert not any(c in json.dumps(sent) for c in codes)


def test_no_codes_no_field(env):
    cfg, pks, sent, _ = env
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    new = Phone(pks, cfg, IPHONE)
    r = new.api("ask")[1]
    assert r["ok"] and not r["code"]
    code, res, _x = new.api("code", {"id": r["id"], "code": "AAAA-AAAA-AAAA-AAAA"})
    assert code == 403 and not res["ok"]


def test_a_code_lets_a_new_device_in_once(env):
    cfg, pks, sent, later, codes = ready(env)
    new = Phone(pks, cfg, IPHONE)
    r = new.api("ask")[1]
    assert r["code"] is True and "recovery code" in sent[-1]["text"] and sent[-1]["buttons"] == []
    n = len(sent)
    code, res, _x = new.api("code", {"id": r["id"], "code": " " + codes[0].lower().replace("-", " ") + " "})
    assert code == 200 and res["ok"]
    assert pks.load()["asks"][r["id"]]["state"] == "ok" and pks.codes_left("manager") == PK.CODE_N - 1
    assert len(sent) == n + 1 and "Codes left: 9" in sent[-1]["text"] and codes[0] not in sent[-1]["text"]
    assert new.api("reg-opts", {"id": r["id"]})[1]["ok"]              # the usual «Continue» goes on from here
    r2 = new.api("ask")[1]
    assert new.api("code", {"id": r2["id"], "code": codes[0]})[0] == 403   # the same code a second time
    assert pks.load()["asks"][r2["id"]]["state"] == "wait"


def test_a_code_is_only_for_the_manager_s_own_waiting_request(env):
    cfg, pks, sent, later, codes = ready(env)
    new = Phone(pks, cfg, IPHONE)
    r = new.api("ask")[1]
    worker = Phone(pks, cfg, IPHONE, pid="site1")
    assert worker.api("code", {"id": r["id"], "code": codes[0]})[0] == 403
    later(11 / 24 / 60)                                                 # the request is 11 minutes old
    assert new.api("code", {"id": r["id"], "code": codes[0]})[0] == 403
    assert pks.codes_left("manager") == PK.CODE_N                       # nothing was spent


def test_five_wrong_codes_close_the_field_for_an_hour(env):
    cfg, pks, sent, later, codes = ready(env)
    new = Phone(pks, cfg, IPHONE)
    r = new.api("ask")[1]
    for i in range(PK.CODE_BAD):
        code, res, _x = new.api("code", {"id": r["id"], "code": "BBBB-BBBB-BBBB-BBB" + "BCDEF"[i]})
        assert code == 403
    assert "closed for an hour" in res["err"] and "closed for an hour" in sent[-1]["text"]
    n = len(sent)
    assert new.api("code", {"id": r["id"], "code": codes[0]})[0] == 403   # a right one is not taken either…
    assert pks.codes_left("manager") == PK.CODE_N and len(sent) == n      # …and is not spent
    later(HOUR + 0.001)
    r = new.api("ask")[1]
    assert new.api("code", {"id": r["id"], "code": codes[0]})[0] == 200


def test_codes_do_not_work_under_the_lockdown(env):
    cfg, pks, sent, later, codes = ready(env)
    new = Phone(pks, cfg, IPHONE)
    r = new.api("ask")[1]
    d = C.data_dir(cfg)
    LD.turn_on(d)
    code, res, _x = new.api("code", {"id": r["id"], "code": codes[0]})
    assert code == 403 and "lockdown" in res["err"] and pks.codes_left("manager") == PK.CODE_N
    LD.turn_off(d)


def test_a_new_set_and_cancel(env):
    cfg, pks, sent, later, codes = ready(env)
    new_set = pks.codes_new("manager")
    phone = Phone(pks, cfg, IPHONE)
    r = phone.api("ask")[1]
    assert phone.api("code", {"id": r["id"], "code": codes[0]})[0] == 403    # the old set no longer works
    assert pks.codes_off("manager") and pks.codes_left("manager") == 0 and not pks.codes_off("manager")
    assert phone.api("code", {"id": r["id"], "code": new_set[0]})[0] == 403


def test_command_line(env, monkeypatch, capsys):
    cfg, pks, sent, _ = env
    monkeypatch.setattr(C, "load_cfg", lambda p=None: cfg)
    assert PK.main(["codes"]) == 1                                      # no device yet — nothing to recover
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    w = Phone(pks, cfg, IPHONE, pid="site1")
    assert PK.main(["codes", "site1"]) == 1                             # only for a manager
    capsys.readouterr()
    assert PK.main(["codes"]) == 0
    out = capsys.readouterr().out
    assert out.count("-") >= 30 and "ONCE" in out and pks.codes_left("manager") == PK.CODE_N
    assert PK.main(["list"]) == 0 and "RECOVERY CODES: manager · 10 left" in capsys.readouterr().out
    assert PK.main(["codes-off"]) == 0 and pks.codes_left("manager") == 0
    del w


def test_manager_telegram_true_has_no_codes(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, manager_telegram=True)
    monkeypatch.setattr(C, "load_cfg", lambda p=None: cfg)
    pks = PK.Passkeys(cfg)
    st = pks.load()
    st["creds"]["manager"] = [{"id": "x", "dev": "TEST"}]
    pks.save(st)
    assert PK.main(["codes"]) == 1 and pks.codes_left("manager") == 0


def test_the_page_has_the_field(env):
    cfg, pks, sent, _ = env
    html = pks.lock_inner(C.people(cfg)["manager"])
    assert "/m/pk/code" in html and "Recovery code" in html
