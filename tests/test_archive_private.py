# -*- coding: utf-8 -*-
"""1.1.27 — a person switched off «to the archive» (scripts/team.py, scripts/team_chat.py): their private conversations,
their own settings and «About me» are deleted at once; task conversations, the name, hours and receipts stay; phone,
e-mail and note leave the archive record after the term (team.archive_contact_days, 30).
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import team  # noqa: E402
import team_chat as TC  # noqa: E402
from test_chat_archive import cfg, db, leave, put  # noqa: E402,F401
from test_team import add, cfg_for  # noqa: E402


def test_switch_off_deletes_private_conversations_at_once(cfg):  # noqa: F811
    mine, other = TC.open_dm(cfg, "w1", "w2"), TC.open_dm(cfg, "w1", "boss")
    put(cfg, mine["id"], "w1", "TEST private")
    put(cfg, other["id"], "w1", "TEST other")
    with db(cfg) as con:
        con.execute("INSERT INTO conv(id, kind, a, title, created) VALUES('task_TEST', 'task', 'w2', 'TEST task', 1)")
        con.execute("INSERT INTO msg(conv, uid, ts, text, kind) VALUES('task_TEST', 'w2', 1, 'TEST work', 'text')")
    assert TC.forget(cfg, "w2", private=True) == 0 and TC.conv(cfg, mine["id"])      # still in the team — never touched
    leave(cfg, "w2")
    assert TC.forget(cfg, "w2", private=True) >= 1
    assert TC.conv(cfg, mine["id"]) is None                                          # the private conversation is gone
    assert TC.conv(cfg, other["id"])                                                 # other people's — not touched
    with db(cfg) as con:
        assert con.execute("SELECT COUNT(*) FROM msg WHERE conv=?", (mine["id"],)).fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM msg WHERE conv='task_TEST'").fetchone()[0] == 1     # the work stays
        assert con.execute("SELECT COUNT(*) FROM prefs WHERE uid='w2'").fetchone()[0] == 0
        why, text = con.execute("SELECT why, conv FROM dellog ORDER BY ts DESC").fetchone()
        assert why == "switched off" and "TEST private" not in str(text)             # the journal carries no content


def test_archive_on_the_desk_asks_for_the_private_part(tmp_path, monkeypatch):
    c = cfg_for(tmp_path)
    add(c, name="Boris Paraugs TEST")
    seen = []
    monkeypatch.setattr(TC, "forget", lambda cfg_, uid, wipe=False, private=False: seen.append((uid, wipe, private)) or 0)
    assert team.op(c, {"op": "archive", "id": "boris"})[0] == 200
    assert seen == [("boris", False, True)]
    assert team.op(c, {"op": "purge", "id": "boris"})[0] == 200 and seen[-1] == ("boris", True, False)


def test_contacts_leave_the_archive_after_the_term(tmp_path):
    c = cfg_for(tmp_path)
    add(c, name="Anna Paraugs TEST", team="Office TEST", phone="+37120000000", email="anna@fictional.example", note="TEST note", confirm=False)
    add(c, name="Boris Paraugs TEST", phone="+37120000001")
    team.op(c, {"op": "archive", "id": "anna"})
    team.op(c, {"op": "archive", "id": "boris"})
    assert team.archive_term(c) == [] and team.archive_load(c)["anna"]["phone"]      # the term has not passed
    arch = team.archive_load(c)
    arch["anna"]["archived"] = (datetime.date.today() - datetime.timedelta(days=31)).isoformat()
    team.save(c, team.load(c), "TEST", arch)
    assert team.archive_term(c) == ["anna"]
    a, b = team.archive_load(c)["anna"], team.archive_load(c)["boris"]
    assert not any(k in a for k in ("phone", "email", "note", "tg", "email_ok", "email_chk"))
    assert a["name"] == "Anna Paraugs TEST" and a["team"] == "Office TEST" and a["archived"] and a["contacts_gone"]
    assert b["phone"] == "+37120000001" and "contacts_gone" not in b                 # switched off today — not yet
    assert team.archive_term(c) == []                                                # a second pass changes nothing
    assert [x["name"] for x in team.view(c)["archive"] if x["id"] == "anna"] == ["Anna Paraugs TEST"]
    st, r = team.op(c, {"op": "restore", "id": "anna"})
    u = team.load(c)["anna"]
    assert st == 200 and u["name"] == "Anna Paraugs TEST" and "phone" not in u and "contacts_gone" not in u


def test_the_term_is_a_setting(tmp_path):
    c = cfg_for(tmp_path)
    assert team.archive_contact_days(c) == 30
    c["team"] = dict(c.get("team") or {}, archive_contact_days=7)
    assert team.archive_contact_days(c) == 7
    c["team"]["archive_contact_days"] = "x"
    assert team.archive_contact_days(c) == 30
    add(c, name="Boris Paraugs TEST", phone="+37120000001")
    team.op(c, {"op": "archive", "id": "boris"})
    c["team"]["archive_contact_days"] = 7
    arch = team.archive_load(c)
    arch["boris"]["archived"] = (datetime.date.today() - datetime.timedelta(days=8)).isoformat()
    team.save(c, team.load(c), "TEST", arch)
    assert team.archive_term(c) == ["boris"]
