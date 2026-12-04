# -*- coding: utf-8 -*-
"""0.99.11: a personal page link turns sign-in protection on only for `invite_hours` (24) after it was made, until the
first phone is added. TEST · FICTIONAL — fictional people, no network: Telegram is a list in memory."""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import passkey as PK  # noqa: E402


def make_cfg(tmp_path, **pk):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
            "channels": {"enabled": True, "web": {"public_url": "https://tasks.fictional.example", "passkey": pk},
                         "people": {"site1": {"name": "Jānis TEST (fictional)", "channel": "web"}}}}


def age(cfg, pid, hours):
    """Make the link of `pid` `hours` old."""
    C.people(cfg)                                      # the state file is made on the first look
    p = C.paths(cfg)["state"]
    st = json.load(open(p, encoding="utf-8"))
    st[pid]["key_at"] = int(time.time() - hours * 3600)
    json.dump(st, open(p, "w", encoding="utf-8"))
    C._PEOPLE.clear()


def mk(tmp_path, monkeypatch, **pk):
    cfg = make_cfg(tmp_path, **pk)
    sent = []
    p = PK.Passkeys(cfg)
    monkeypatch.setattr(p, "say", lambda text, buttons=None: sent.append(text))
    return cfg, p, sent


def test_new_link_has_its_time(tmp_path):
    cfg = make_cfg(tmp_path)
    u = C.people(cfg)["site1"]
    assert abs(u["key_at"] - time.time()) < 5
    age(cfg, "site1", 100)
    old = C.people(cfg)["site1"]["key_at"]
    u2 = C.new_key(cfg, "site1")
    assert u2["key_at"] > old + 3600                   # a new link counts its own hours from now


def test_fresh_link_asks_the_manager(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    u = C.people(cfg)["site1"]
    code, res, _ = p.api(None, "ask", {}, u, "LV · iPhone · Safari")
    assert code == 200 and res["ok"]
    assert "First device of this person: yes" in sent[-1] and "⚠️" not in sent[-1]


def test_old_first_link_does_not_ask(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    age(cfg, "site1", 25)
    u = C.people(cfg)["site1"]
    assert p.invite_over(u)
    code, res, _ = p.api(None, "ask", {}, u, "LV · iPhone · Safari")
    assert code == 403 and "new link" in res["err"] and not sent      # no «Allow» request reaches the manager at all
    block = p.page_block(u)
    assert "new link" in block and "pkon" not in block                # no «turn on» button on the page
    assert not p.invite_over(C.new_key(cfg, "site1"))                 # the manager's new link works again


def test_a_person_with_a_device_adds_the_next_one_as_before(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    age(cfg, "site1", 24 * 30)
    st = p.load()
    st["creds"]["site1"] = [{"id": "TEST", "dev": "iPhone", "exp": 1}]   # a device that was closed for not being used
    p.save(st)
    u = C.people(cfg)["site1"]
    assert not p.invite_over(u)
    code, _, _ = p.api(None, "ask", {}, u, "LV · iPhone · Safari")
    assert code == 200
    assert "First device of this person: no" in sent[-1] and "⚠️" in sent[-1] and "30 d" in sent[-1]


def test_limit_can_be_switched_off(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch, invite_hours=0)
    age(cfg, "site1", 24 * 90)
    assert not p.invite_over(C.people(cfg)["site1"])
