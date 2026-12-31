# -*- coding: utf-8 -*-
"""0.99.11: Proton Mail Bridge closed before a mail run → started once, the manager told once. TEST · FICTIONAL, no network,
no program is started: the probe, the start and the message are stand-ins."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import bridge_watch as B  # noqa: E402

CFG = {"company": {"language": "en"}, "mail": {"provider": "proton_bridge"}}


def run(tmp_path, states, now, started=None, sent=None, cfg=CFG):
    it = iter(states)
    return B.check(cfg, str(tmp_path), now=now, probe=lambda: next(it), start=lambda: (started.append(1), ["true"])[1] if started is not None else None,
                   send=(sent.append if sent is not None else None), sleep=lambda s: None)


def test_other_providers_do_nothing(tmp_path):
    assert B.check({"mail": {"provider": "gmail"}}, str(tmp_path), probe=lambda: 1 / 0) == "off"
    assert B.check({"mail": {"provider": "proton_bridge", "bridge_watch": False}}, str(tmp_path), probe=lambda: 1 / 0) == "off"


def test_open_bridge_nothing_happens(tmp_path):
    sent, started = [], []
    assert run(tmp_path, [True], 1000, started, sent) == "ok" and not sent and not started


def test_closed_bridge_is_started(tmp_path, monkeypatch):
    monkeypatch.setattr(B.subprocess, "Popen", lambda *a, **k: None)
    sent, started = [], []
    assert run(tmp_path, [False, False, True], 1000, started, sent) == "started"
    assert started and not sent                                   # opened by itself — nobody is bothered


def test_still_closed_one_message_then_one_back(tmp_path, monkeypatch):
    monkeypatch.setattr(B.subprocess, "Popen", lambda *a, **k: None)
    sent, started = [], []
    assert run(tmp_path, [False] * 20, 1000, started, sent) == "down"
    assert len(sent) == 1 and "closed since" in sent[0] and len(started) == 1
    assert run(tmp_path, [False] * 20, 1000 + 600, started, sent) == "down"
    assert len(sent) == 1 and len(started) == 1                   # 10 minutes later: no second start, no second message
    run(tmp_path, [False] * 20, 1000 + 2000, started, sent)
    assert len(started) == 2 and len(sent) == 1                   # after 30 minutes one more start, still one message
    assert run(tmp_path, [True], 5000, started, sent) == "ok"
    assert len(sent) == 2 and "mail bridge works" in sent[1]


def test_start_command_per_system(tmp_path):
    assert B.start_cmd("darwin")[:2] == ["open", "-g"]
    exe = os.path.join("C:\\PF", "Proton AG", "Proton Mail Bridge", "bridge-gui.exe")
    assert B.start_cmd("win32", env={"ProgramFiles": "C:\\PF"}, exists=lambda p: p == exe) == [exe]
    assert B.start_cmd("win32", env={}, exists=lambda p: False) is None
    assert B.start_cmd("linux", which=lambda n: "/usr/bin/" + n if n == "protonmail-bridge" else None) == ["/usr/bin/protonmail-bridge", "--noninteractive"]
