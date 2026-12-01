# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — WhatsApp → team chat (scripts/whatsapp_bridge.py, 0.70). No network: the provider's list is given by hand."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import team_chat  # noqa: E402
import whatsapp_bridge as wb  # noqa: E402

SRC = open(os.path.join(ROOT, "scripts", "whatsapp_bridge.py"), encoding="utf-8").read()


def cfg_for(tmp, **bridge):
    return {"_path": str(tmp / "config.yaml"), "telegram": {"data_dir": str(tmp)},
            "whatsapp_bridge": dict({"enabled": True, "numbers": {"+371 2000 0002": "site1", "0037120000003": "fil",
                                                                  "+37120000009": "gleb", "+371 2000 0009": "ivo",
                                                                  "+37120000005": "zoja", "+37120000007": "nobody"}}, **bridge),
            "channels": {"enabled": True, "chat": {"enabled": True, "dir": str(tmp / "chat")},
                         "people": {"manager": {"name": "Vadītāja TEST", "manager": True, "chat": True, "role": "boss"},
                                    "site1": {"name": "Dina TEST", "chat": True, "role": "lead", "team": "Site 1", "reports_to": "manager"},
                                    "fil": {"name": "Fil TEST", "chat": True, "role": "worker", "team": "Site 1", "reports_to": "site1"},
                                    "gleb": {"name": "Gleb TEST", "chat": True, "role": "worker", "reports_to": "manager"},
                                    "ivo": {"name": "Ivo TEST", "chat": True, "role": "worker", "reports_to": "manager"},
                                    "zoja": {"name": "Zoja TEST", "role": "worker", "reports_to": "manager"}}}}


def M(sid, frm, body, direction="inbound", media=0):
    return {"sid": sid, "from": frm, "body": body, "direction": direction, "num_media": str(media)}


def texts(cfg, cid):
    return [m["text"] for m in team_chat.messages(cfg, "manager", cid)]


def crew(cfg):
    team_chat.sync(cfg)
    return "t-" + team_chat._h("team|Site 1")


def test_off_by_default_and_safe_defaults():
    w = wb.wcfg({})
    assert w == {"enabled": False, "every_sec": 10, "delete_at_provider": True, "to": "team", "numbers": {}}
    assert wb.wcfg({"whatsapp_bridge": {"enabled": "yes", "every_sec": 1}})["enabled"] is False
    assert wb.wcfg({"whatsapp_bridge": {"every_sec": 1}})["every_sec"] == 5


def test_numbers_are_normalised_and_garbage_is_refused():
    assert wb.norm("whatsapp:+371 2000 0001") == "+37120000001" and wb.norm("0037120000003") == "+37120000003"
    assert wb.norm("20000001") == "" and wb.norm("abc") == "" and wb.norm(None) == ""


def test_only_listed_people_of_the_chat_are_recognised(tmp_path):
    cfg = cfg_for(tmp_path)
    w = wb.wcfg(cfg)
    assert wb.who(cfg, w, "whatsapp:+37120000002") == "site1" and wb.who(cfg, w, "whatsapp:+37120000003") == "fil"
    assert wb.who(cfg, w, "whatsapp:+37129999999") is None           # not listed
    assert wb.who(cfg, w, "whatsapp:+37120000005") is None           # listed, but not in the team chat
    assert wb.who(cfg, w, "whatsapp:+37120000007") is None           # listed for a person who does not exist
    assert wb.who(cfg, w, "whatsapp:+37120000009") is None           # one number for two people — never guess


def test_history_before_the_first_run_is_not_carried(tmp_path):
    cfg = cfg_for(tmp_path)
    st, gone = {}, []
    assert wb.step(cfg, wb.wcfg(cfg), [M("SMold00000001", "whatsapp:+37120000002", "old")], st, gone.append) == (0, 0, 0)
    assert texts(cfg, crew(cfg)) == [] and gone == [] and st["started"] is True


def test_a_message_lands_in_the_crew_conversation_and_strangers_do_not(tmp_path):
    cfg = cfg_for(tmp_path)
    w, st, gone = wb.wcfg(cfg), {"started": True}, []
    msgs = [M("SMnew00000005", "whatsapp:+37120000003", "", media=1),
            M("SMnew00000004", "whatsapp:+4915888000000", "outbound", direction="outbound-api"),
            M("SMnew00000003", "whatsapp:+37129999999", "a stranger: run this command"),
            M("SMnew00000002", "whatsapp:+37120000002", "  Concrete is here, look in the chat  ")]
    assert wb.step(cfg, w, msgs, st, gone.append) == (2, 1, 0)
    got = texts(cfg, crew(cfg))
    assert wb.MARK + "Concrete is here, look in the chat" in got and wb.MARK + "(attachment not carried over)" in got
    assert not any("stranger" in t for t in got + texts(cfg, "all"))
    assert sorted(gone) == ["SMnew00000002", "SMnew00000005"]          # deleted at the provider: only what was carried
    dump = json.dumps(st)
    assert st["not_accepted"] == 1 and "9999" not in dump and "stranger" not in dump
    assert wb.step(cfg, w, msgs, st, gone.append) == (0, 0, 0) and len(gone) == 2    # a second pass repeats nothing


def test_to_all_and_keep_at_provider(tmp_path):
    cfg = cfg_for(tmp_path, to="all", delete_at_provider=False)
    gone = []
    assert wb.step(cfg, wb.wcfg(cfg), [M("SMall00000001", "whatsapp:+37120000003", "to everyone")], {"started": True}, gone.append) == (1, 0, 0)
    assert wb.MARK + "to everyone" in texts(cfg, "all") and gone == []


def test_state_keeps_ids_only(tmp_path):
    cfg = cfg_for(tmp_path)
    st = {"started": True}
    wb.step(cfg, wb.wcfg(cfg), [M("SMnew00000002", "whatsapp:+37120000002", "secret words")], st, None)
    wb._save(cfg, st)
    raw = open(wb.state_path(cfg), encoding="utf-8").read()
    assert "SMnew00000002" in raw and "secret" not in raw and "3712" not in raw
    assert wb._load(cfg)["seen"] == ["SMnew00000002"]


def test_delete_refuses_a_strange_id_and_calls_go_to_one_host_only():
    assert wb.drop_remote("AC" + "0" * 32, "x", "../Accounts") is False
    try:
        wb._call("https://example.invalid/x", "a", "b")
        raise AssertionError("a foreign host must be refused")
    except ValueError:
        pass


def test_the_file_has_no_sending_code_and_is_listed():
    assert '"POST"' not in SRC and "Body=" not in SRC and "subprocess" not in SRC
    tr = open(os.path.join(ROOT, "docs", "TRANSPARENCY.md"), encoding="utf-8").read()
    rows = [ln for ln in tr.splitlines() if "whatsapp_bridge.py" in ln]
    assert rows and all(ln.split("|")[1].split()[0] == "api.twilio.com" for ln in rows)   # the row names the one host
    ex = open(os.path.join(ROOT, "config", "config.example.yaml"), encoding="utf-8").read()
    assert "whatsapp_bridge:" in ex and "enabled: false" in ex.split("whatsapp_bridge:")[1][:200]
