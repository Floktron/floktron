# -*- coding: utf-8 -*-
"""Voice reports from the team without a restart (voice.accept_team) and /restart for the manager (telegram.restart_ok).
All names and chats are TEST · FICTIONAL."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_bot_security import make, msg  # noqa: E402

VOICE = {"file_id": "x", "duration": 3}


def voice_cfg(**extra):
    return {"enabled": True, "users": {}, **extra}


def test_invited_person_voice_refused_by_default(tmp_path):
    b, api = make(tmp_path, voice=voice_cfg())
    b.handle(msg(4242, "/start wt-anna0test"))
    assert "4242" in b.team
    assert "4242" not in b.voice_users()                         # default: only voice.users, as before


def test_invited_person_voice_accepted_with_accept_team_no_restart(tmp_path):
    b, api = make(tmp_path, voice=voice_cfg(accept_team=True))
    assert "4242" not in b.voice_users()
    b.handle(msg(4242, "/start wt-anna0test"))                   # joins while the bot runs
    assert b.voice_users().get("4242") == "Anna (TEST)"           # label = the invite name, same bot object


def test_accept_team_never_lets_strangers_in(tmp_path):
    b, api = make(tmp_path, voice=voice_cfg(accept_team=True))
    b.handle(msg(555, "", voice=VOICE))
    assert not api.to(555) and "555" not in b.voice_users()
    assert not os.path.exists(tmp_path / "voice")


def test_restart_off_by_default(tmp_path):
    b, api = make(tmp_path)
    b.handle(msg(999, "/restart"))
    assert "off" in api.to(999)[-1]["text"] and not getattr(b, "_restart_req", False)


def test_restart_only_for_manager(tmp_path):
    b, api = make(tmp_path, restart_ok=True)
    b.handle(msg(4242, "/start wt-anna0test"))
    b.handle(msg(4242, "/restart"))                              # a team member — no restart
    assert not getattr(b, "_restart_req", False)
    b.handle(msg(555, "/restart"))                               # a stranger — nothing at all
    assert not api.to(555) and not getattr(b, "_restart_req", False)
    b.handle(msg(999, "/restart"))
    assert b._restart_req and "Restarting" in api.to(999)[-1]["text"]
