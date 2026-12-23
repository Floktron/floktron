# -*- coding: utf-8 -*-
"""0.99.51: one link of a person — one device; a code for every request; different devices are told apart (1.1.28); at most `ask_hour` in an hour; the result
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


A, B = "phone-A-TEST-0123456789", "phone-B-TEST-0123456789"


def ask(p, cfg, pid, dev="LV · iPhone · Safari", dt=A):
    return p.api(None, "ask", {"dt": dt} if dt else {}, C.people(cfg)[pid], dev)


def state(p, cfg, aid, op="status"):
    return p.api(None, op, {"id": aid}, C.people(cfg)["site1"], "")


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


def test_the_same_device_gets_the_same_request(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a = ask(p, cfg, "site1")[1]
    for _ in range(5):
        assert ask(p, cfg, "site1")[1] == a             # one message, one code, the hour limit is not spent
    assert len(sent) == 1 and len(a["num"]) == 3 and f"Code: {a['num']}" in sent[0][0]
    assert A not in open(p.path, encoding="utf-8").read()     # only a hash of the browser's mark is kept


def test_hour_limit(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    for _ in range(3):
        p.on_press("ask-" + ask(p, cfg, "site1")[1]["id"], False)
    code, res, _ = ask(p, cfg, "site1")
    assert code == 403 and "in an hour" in res["err"]


def test_manager_request_is_still_replaced_by_a_newer_one(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    key(p, "boss")
    a, b = ask(p, cfg, "boss")[1]["id"], ask(p, cfg, "boss", dt=B)[1]["id"]
    st = p.load()["asks"]
    assert st[a]["state"] == "replaced" and st[b]["state"] == "wait"
    assert "replaced by a newer one" in p.on_press("ask-" + a, True)[0][0]


def test_two_devices_by_one_link_are_told_apart_by_the_code(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a, b = ask(p, cfg, "site1")[1], ask(p, cfg, "site1", dt=B)[1]
    text, btn = sent[-1]
    assert "DIFFERENT devices" in text and a["num"] != b["num"] and a["num"] in text and b["num"] in text
    assert [x[1] for x in btn] == [f"fk:pk:pick-{a['id']}:y", f"fk:pk:pick-{b['id']}:y", f"fk:pk:none-{b['id']}:y"]
    for x in (a, b):
        assert "no longer decides" in p.on_press("ask-" + x["id"], True)[0][0]      # an ordinary «Allow» does nothing now
        assert state(p, cfg, x["id"])[1]["state"] == "wait" and state(p, cfg, x["id"], "reg-opts")[0] == 403
    assert a["num"] in p.on_press("pick-" + a["id"], True)[0][0]
    assert state(p, cfg, a["id"], "reg-opts")[0] == 200
    assert state(p, cfg, b["id"])[1]["state"] == "no" and state(p, cfg, b["id"], "reg-opts")[0] == 403
    assert "already answered" in p.on_press("pick-" + b["id"], True)[0][0] and state(p, cfg, b["id"], "reg-opts")[0] == 403


def test_an_unused_allow_is_taken_back_when_another_device_asks(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a = ask(p, cfg, "site1")[1]["id"]
    p.on_press("ask-" + a, True)
    assert state(p, cfg, a, "reg-opts")[0] == 200
    b = ask(p, cfg, "site1", dt=B)[1]["id"]
    assert state(p, cfg, a, "reg-opts")[0] == 403 and state(p, cfg, b, "reg-opts")[0] == 403


def test_refuse_all(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a, b = ask(p, cfg, "site1")[1]["id"], ask(p, cfg, "site1", dt=B)[1]["id"]
    assert "refused" in p.on_press("none-" + b, True)[0][0]
    assert {v["state"] for v in p.load()["asks"].values()} == {"no"}
    assert "expired" in p.on_press("none-" + b, True)[0][0]
    assert "already answered" in p.on_press("pick-" + a, True)[0][0]


def test_a_browser_without_a_mark_counts_as_another_device(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    ask(p, cfg, "site1")
    ask(p, cfg, "site1", dt="")
    assert "DIFFERENT devices" in sent[-1][0]


def test_the_company_computer_allows_one_and_refuses_the_other(tmp_path, monkeypatch, capsys):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a, b = ask(p, cfg, "site1")[1], ask(p, cfg, "site1", dt=B)[1]
    monkeypatch.setattr(C, "load_cfg", lambda *_: cfg)
    assert PK.main(["allow"]) == 1                      # two wait — nothing is allowed without the id
    out = capsys.readouterr().out
    assert f"code {a['num']}" in out and "DIFFERENT DEVICES" in out
    assert PK.main(["allow", b["id"]]) == 0
    st = p.load()["asks"]
    assert st[b["id"]]["state"] == "ok" and st[a["id"]]["state"] == "no"


def test_every_language_has_the_new_lines():
    for t in PK.TEXT.values():
        assert "{n}" in t["num"] and "{n}" in t["tg_num"] and "{list}" in t["tg_both"] and "{n}" in t["pick"] and "{name}" in t["tg_none"]
        assert t["none"] and t["code_w"] and t["tg_use_pick"]


def test_results_come_back_to_telegram(tmp_path, monkeypatch):
    cfg, p, sent = mk(tmp_path, monkeypatch)
    a = ask(p, cfg, "site1")[1]["id"]
    out = p.on_press("ask-" + a, True)
    assert "allowed" in out[0][0] and "key created" in out[0][0]
    assert "already answered" in p.on_press("ask-" + a, True)[0][0]
    st = p.load()
    st["asks"] = {}
    p.save(st)
    b = ask(p, cfg, "site1")[1]["id"]
    assert "NOT added" in p.on_press("ask-" + b, False)[0][0]
    c = ask(p, cfg, "site1")[1]["id"]
    st = p.load()
    st["asks"][c]["at"] = time.time() - 11 * 60
    p.save(st)
    assert "expired" in p.on_press("ask-" + c, True)[0][0] and p.load()["asks"][c]["state"] == "wait"
