# -*- coding: utf-8 -*-
"""0.64 «Good neighbour»: FLOKTRON lives next to the antivirus and the company's rules — nothing hidden, nothing
switched off, no exclusions, a managed computer is the owner's decision. docs/ANTIVIRUS.md, docs/FOR_IT.md."""
import os
import platform
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import autostart  # noqa: E402
import neighbour  # noqa: E402
import precheck as pc  # noqa: E402
import security_check as sc  # noqa: E402


def _all_code():
    for d in ("scripts", "prompts", "agents"):
        for base, _, files in os.walk(os.path.join(ROOT, d)):
            if "__pycache__" in base:
                continue
            for f in files:
                if f.endswith((".py", ".sh", ".command", ".ps1", ".bat", ".md")):
                    p = os.path.join(base, f)
                    yield os.path.relpath(p, ROOT), open(p, encoding="utf-8", errors="replace").read()


def test_nothing_hidden_nothing_switched_off():
    """No encoded PowerShell, no policy bypass, no exclusions, no switching protection off, no stripping the
    «downloaded» mark — in code, installers or the prompts the AI assistant follows."""
    bad = [r"-EncodedCommand", r"-ExecutionPolicy\s+Bypass", r"Add-MpPreference", r"Set-MpPreference",
           r"ExclusionPath", r"DisableRealtimeMonitoring", r"spctl\s+--master-disable", r"xattr\s+-[dcr]",
           r"com\.apple\.quarantine", r"Unblock-File", r"-WindowStyle\s+Hidden", r"tccutil\s+reset"]
    found = []
    for rel, text in _all_code():
        for pat in bad:
            for m in re.finditer(pat, text):
                line = text[text.rfind("\n", 0, m.start()) + 1: text.find("\n", m.end())]
                if "Never" in line or "never" in line or "no \"" in line or "not needed" in line:
                    continue          # a comment that says we never do it
                found.append(f"{rel}: {pat}")
    assert not found, found


def test_powershell_text_goes_as_plain_stdin(monkeypatch):
    seen = {}

    def fake(cmd, **kw):
        seen["cmd"], seen["input"] = cmd, kw.get("input")
        return subprocess.CompletedProcess(cmd, 0, '{"a": 1}', "")
    monkeypatch.setattr(pc.subprocess, "run", fake)
    assert pc.ps_json("Get-Date | ConvertTo-Json -Compress") == [{"a": 1}]
    assert seen["cmd"][-2:] == ["-Command", "-"] and "Get-Date" in seen["input"]
    assert any("Get-Date" in c for c in pc.COMMANDS_RUN)


@pytest.mark.skipif(platform.system() != "Windows", reason="real PowerShell only on Windows")
def test_powershell_stdin_really_works_on_windows():
    got = pc.ps_json("Get-Date | Select-Object Year | ConvertTo-Json -Compress")
    assert got and isinstance(got[0].get("Year"), int)


def test_report_lists_the_commands():
    t = sc.commands_text(["profiles status -type enrollment", "profiles status -type enrollment", "ps -axo comm"])
    assert "Commands this check started" in t and t.count("profiles status") == 1 and "ps -axo comm" in t
    assert sc.commands_text([]) == ""


def test_managed_computer_stops_unless_it_approved(monkeypatch):
    rep = sc.Report()
    monkeypatch.setattr(sys, "argv", ["security_check.py", "--before-keys"])
    pc.managed(rep, "This PC is joined to an organisation", "x")
    assert rep.rows[-1]["status"] == pc.BAD and "WRITTEN approval" in rep.rows[-1]["fix"]
    assert pc.verdict(rep.rows)[0] == "STOP"
    rep2 = sc.Report()
    monkeypatch.setattr(sys, "argv", ["security_check.py", "--before-keys", "--it-approved"])
    pc.managed(rep2, "This PC is joined to an organisation", "x")
    assert rep2.rows[-1]["status"] == pc.INFO and pc.verdict(rep2.rows)[0] == "GO"


def test_app_control():
    assert pc.app_control([{"UsermodeCodeIntegrityPolicyEnforcementStatus": 2}], [])
    assert pc.app_control([], [{"n": 3}])
    assert not pc.app_control([{"UsermodeCodeIntegrityPolicyEnforcementStatus": 0}], [{"n": 0}])
    assert not pc.app_control([], [])


def test_hints():
    assert "antivirus" in neighbour.tls_hint("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed")
    assert neighbour.tls_hint("timed out") == ""
    w = neighbour.blocked_hint("PermissionError: [WinError 5] Access is denied", "Windows")
    assert "Allow an app" in w and "switch the protection off" in w
    assert "Full Disk Access" in neighbour.blocked_hint("[Errno 1] Operation not permitted", "Darwin")
    assert neighbour.explain("all fine", "Linux") == ""
    from mail.send import with_hint
    assert "antivirus" in with_hint("Cannot connect — CERTIFICATE_VERIFY_FAILED", {"provider": "smtp"})


def test_protected_place(tmp_path):
    h = str(tmp_path)
    assert neighbour.protected_place(os.path.join(h, "Library/Mobile Documents/x/FLOKTRON"), h, "Darwin") == "iCloud Drive"
    assert neighbour.protected_place(os.path.join(h, "Documents", "FLOKTRON"), h, "Darwin") == "Documents"
    assert neighbour.protected_place(os.path.join(h, "FLOKTRON"), h, "Darwin") == ""
    assert neighbour.protected_place(os.path.join(h, "Desktop", "FLOKTRON"), h, "Windows") == "Desktop"
    assert neighbour.protected_place(os.path.join(h, "FLOKTRON"), h, "Linux") == ""


def test_log_hint_after_failed_run(tmp_path):
    log = tmp_path / "run.log"
    log.write_text("=== 2026-11-30 07:00 morning\nPermissionError: [WinError 5] Access is denied\n--- exit 1\n",
                   encoding="utf-8")
    assert neighbour.log_hint(str(log), "Windows")
    assert log.read_text(encoding="utf-8").rstrip().splitlines()[-1].startswith("hint: Windows refused")
    ok = tmp_path / "ok.log"
    ok.write_text("=== x\nall good\n--- exit 0\n", encoding="utf-8")
    assert neighbour.log_hint(str(ok), "Windows") == ""


def test_autostart_lists_only_floktron(tmp_path):
    la = tmp_path / "Library" / "LaunchAgents"
    la.mkdir(parents=True)
    for n in ("floktron.abc123.morning.plist", "com.floktron.desk.plist", "com.other.app.plist"):
        (la / n).write_text("x")
    got = autostart.entries("Darwin", str(tmp_path))
    assert [e[1] for e in got] == ["com.floktron.desk", "floktron.abc123.morning"]

    def fake(cmd, **kw):
        if cmd[:2] == ["schtasks", "/Query"]:
            return subprocess.CompletedProcess(cmd, 0, '"\\FLOKTRON\\morning","x","Ready"\n"\\Other\\job","x","Ready"\n', "")
        if cmd == ["crontab", "-l"]:
            return subprocess.CompletedProcess(cmd, 0, "0 7 * * * /usr/bin/python3 /opt/FLOKTRON/scripts/run.py morning\n"
                                                    "5 * * * * /usr/bin/other\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    win = autostart.entries("Windows", str(tmp_path), run=fake)
    assert [e[1] for e in win] == ["\\FLOKTRON\\morning"]
    lin = autostart.entries("Linux", str(tmp_path), root="/opt/FLOKTRON", run=fake)
    assert len(lin) == 1 and "run.py morning" in lin[0][1]
    calls = []

    def rec(cmd, **kw):
        calls.append((cmd, kw.get("input")))
        return fake(cmd, **kw)
    res = autostart.remove(lin, "Linux", root="/opt/FLOKTRON", run=rec)
    assert res == [(lin[0][1], True)]
    assert calls[-1][0] == ["crontab", "-"] and "other" in calls[-1][1] and "run.py" not in calls[-1][1]


def test_installers_use_the_locked_packages_and_no_shared_tmp():
    inst = os.path.join(ROOT, "scripts", "install")
    for f in ("install_mac.command", "install_linux.sh", "install_windows.ps1"):
        assert "--require-hashes -r" in open(os.path.join(inst, f), encoding="utf-8").read(), f
    assert "/tmp/" not in open(os.path.join(inst, "install_linux.sh"), encoding="utf-8").read()
    tok = open(os.path.join(inst, "telegram", "6_new_token.command"), encoding="utf-8").read()
    assert "pkill" not in tok and "bot.pid" in tok


def test_bot_pid_file(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
    import telegram_bot as tb
    p = tb.write_pid(str(tmp_path))
    assert open(p, encoding="utf-8").read() == str(os.getpid())
