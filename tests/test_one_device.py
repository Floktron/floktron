# -*- coding: utf-8 -*-
"""0.99.51: one link of a person — one device; one waiting request at a time, at most `ask_hour` in an hour; the result
of a press comes back to Telegram. TEST · FICTIONAL — fictional people, no network: Telegram is a list in memory."""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import passkey as PK  # noqa: E402


def mk(tmp_path, monkeypatch, **pk):
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
           "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
           "channels": {"enabled": True, "web": {"public_url": "https://tasks.fictional.example", "passkey": pk},
                        "people": {"site1": {"name": "Jānis TEST (fictional)", "channel": "web"},
                                   "boss": {"name": "Vadītājs TEST (fictional)", "channel": "web", "manager": True}}}}
    sent = []
    p = PK.Passkeys(cfg)
    monkeypatch.setattr(p, "say", lambda text, buttons=None: sent.append((text, buttons)))
    return cfg, p, sent


def key(p, pid, dev="LV · Android · Chrome", exp=None):
    st = p.load()
    x = {"id": "k-" + pid, "x": "0x1", "y": "0x2", "count": 0, "at": "05.12.2026 18:00", "dev": dev, "ts": int(time.time())}
    if exp:
        x["exp"] = int(time.time())
    st["creds"][pid] = [x]
    st["asks"] = {}
    p.save(st)


def ask(p, cfg, pid, dev="LV · iPhone · Safari"):
    return p.api(None, "ask", {}, C.people(cfg)[pid], dev)


def test_first_device_asks_with_buttons(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    code, res, _ = ask(p, cfg, "site1")
    assert code == 200 and res["ok"] and sent[-1][1] and "First device of this person: yes" in sent[-1][0]


def test_connected_link_adds_no_other_device(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    key(p, "site1")
    code, res, _ = ask(p, cfg, "site1")
    assert code == 403 and "already connected" in res["err"]
    assert "one more device" in sent[-1][0] and any("off-site1" in b[1] for b in sent[-1][1])
    for _ in range(5):
        ask(p, cfg, "site1")
    assert len(sent) == 1                               # one line a day, not a flood
    assert not p.load()["asks"]                         # no request was made
    blk = p.page_block(C.people(cfg)["site1"])
    assert "Another device? Add" not in blk and "already connected" in blk


def test_turn_off_the_old_one_then_one_new_device(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    key(p, "site1")
    out = p.on_press("off-site1", True)
    assert "is off" in out[0][0] and "one new device" in out[0][0] and not p.enabled("site1")
    assert ask(p, cfg, "site1")[0] == 200


def test_closed_key_can_come_back(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    key(p, "site1", exp=True)
    assert ask(p, cfg, "site1")[0] == 200 and "First device of this person: no" in sent[-1][0]


def test_switch_off_keeps_the_old_way(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch, one_device=False)
    key(p, "site1")
    assert ask(p, cfg, "site1")[0] == 200
    assert "Another device? Add" in p.page_block(C.people(cfg)["site1"])


def test_manager_still_adds_a_second_device(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    key(p, "boss")
    code, res, _ = ask(p, cfg, "boss")
    assert code == 200 and not sent[-1][1]              # no button: a device already added or the company computer
    assert "Another device? Add" in p.page_block(C.people(cfg)["boss"])
    out = p.on_press("ask-" + res["id"], True)
    assert "NOT added" in out[0][0] and p.load()["asks"][res["id"]]["state"] == "wait"


def test_one_waiting_request_and_hour_limit(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a = ask(p, cfg, "site1")[1]["id"]
    b = ask(p, cfg, "site1")[1]["id"]
    st = p.load()["asks"]
    assert st[a]["state"] == "replaced" and st[b]["state"] == "wait"
    assert "replaced by a newer one" in p.on_press("ask-" + a, True)[0][0] and p.load()["asks"][a]["state"] == "replaced"
    assert ask(p, cfg, "site1")[0] == 200
    code, res, _ = ask(p, cfg, "site1")
    assert code == 403 and "in an hour" in res["err"]


def test_results_come_back_to_telegram(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a = ask(p, cfg, "site1")[1]["id"]
    out = p.on_press("ask-" + a, True)
    assert "allowed" in out[0][0] and "key created" in out[0][0]
    assert "already answered" in p.on_press("ask-" + a, True)[0][0]
    b = ask(p, cfg, "site1")[1]["id"]
    assert "NOT added" in p.on_press("ask-" + b, False)[0][0]
    c = ask(p, cfg, "site1")[1]["id"]
    st = p.load()
    st["asks"][c]["at"] = time.time() - 11 * 60
    p.save(st)
    assert "expired" in p.on_press("ask-" + c, True)[0][0] and p.load()["asks"][c]["state"] == "wait"
