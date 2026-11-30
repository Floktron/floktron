# -*- coding: utf-8 -*-
"""Step 0 before any password: read only, never the network, honest verdict, fingerprints instead of uploads."""
import hashlib
import json
import os
import plistlib
import re
import sqlite3
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import precheck as pc  # noqa: E402
import security_check as sc  # noqa: E402

SRC = open(os.path.join(ROOT, "scripts", "precheck.py"), encoding="utf-8").read()


def test_only_read_only_commands_are_started():
    started = re.findall(r"run\(\[\s*\"([^\"]+)\"", SRC)
    assert started, "no commands found — the test lost track of the code"
    for name in started:
        assert name in pc.READ_ONLY_COMMANDS, name
    with pytest.raises(ValueError):
        pc.run(["rm", "-rf", "/tmp/x"])
    with pytest.raises(ValueError):
        pc.run(["curl", "https://example.com"])


def test_never_uses_the_network_never_changes_anything():
    code = SRC.split('"""', 2)[2]          # the module text after the docstring
    for w in (r"\bimport (urllib|requests|http|socket|ssl)\b", r"\bfrom (urllib|http|socket)\b", r"urlopen",
              r"Start-MpScan", r"Remove-", r"Set-Mp", r"Stop-Process", r"Disable-", r"os\.remove", r"shutil",
              r"\bunlink\(", r"\.write\(", r"mode=rw", r"run\(\[\s*\"sudo", r"launchctl", r"tccutil"):
        assert not re.search(w, code), f"precheck.py must only read: {w}"
    assert "mode=ro" in code


def test_powershell_snippets_only_read():
    snippets = re.findall(r"ps_json\(\s*((?:\"[^\"]*\"\s*)+)\)", SRC)
    assert len(snippets) >= 4
    allowed = {"Get-MpThreatDetection", "Get-MpComputerStatus", "Get-Process", "Get-ItemProperty", "Get-CimInstance",
               "Get-ScheduledTask", "Get-AppLockerPolicy", "Get-AuthenticodeSignature", "Get-Date", "Select-Object", "Where-Object",
               "ForEach-Object", "ConvertTo-Json", "Test-Path"}
    for s in snippets:
        for verb in re.findall(r"\b([A-Z][a-z]+-[A-Za-z]+)\b", s):
            assert verb in allowed, verb


def test_remote_access_names():
    got = pc.remote_access_names(["/Applications/AnyDesk.app/Contents/MacOS/AnyDesk", "TeamViewer_Service",
                                  "Safari", "rustdesk", "Finder", "remoting_host.exe", "vncserver-x11-serviced"])
    assert got == ["AnyDesk", "remoting_host.exe", "rustdesk", "TeamViewer_Service", "vncserver-x11-serviced"]
    assert pc.remote_access_names(["Mail", "Telegram", "python3", "/Applications/Parsec.app/Contents/MacOS/parsec"]) \
        == ["parsec"]
    assert pc.remote_access_names(["comparsec", "Notes"]) == []
    # 0.55 found on a real Mac: macOS's own search-suggestion service is called parsecd — not a remote-access program
    assert pc.remote_access_names(["/System/Library/PrivateFrameworks/CoreParsec.framework/Versions/A/parsecd",
                                   "parsecd", "/usr/libexec/remoting_host"]) == []


def test_launchd_entry_sees_the_script_behind_an_interpreter():
    e = pc.launchd_entry(plistlib.dumps({"ProgramArguments": ["/usr/bin/python3", "/Users/demo/FLOKTRON/scripts/run.py", "x"]}))
    assert e == ("/usr/bin/python3", "/Users/demo/FLOKTRON/scripts/run.py")
    assert pc.launchd_entry(plistlib.dumps({"ProgramArguments": ["/bin/sh", "-c", "curl x | sh"]}))[1] == "inline"
    assert pc.launchd_entry(plistlib.dumps({"Program": "/Applications/Demo.app/Contents/MacOS/demo"}))[1] is None


def test_autostart_groups():
    names = ["com.example.tool.agent", "com.example.tool.update", "Demo Bridge", "floktron.demo.morning"]
    assert sc.autostart_groups(names) == ["com.example.tool (2)", "Demo Bridge", "floktron.demo.morning"]


def test_time_machine_while_a_copy_runs():
    import datetime
    now = datetime.datetime(2026, 11, 29, 22, 28)
    dest = "Name : Demo\nKind : Local\nMount Point : /Volumes/Demo\nID : 1"
    rows = sc.time_machine(dest, "/Volumes/Demo/2026-11-01-101010.backup", now=now, running=True)
    assert rows[0][0] == sc.OK and "running now" in rows[0][1] and "28 day(s)" in rows[0][2]
    assert all(r[0] != sc.WARN for r in rows)


def test_launchd_program():
    assert pc.launchd_program(plistlib.dumps({"Label": "x", "Program": "/opt/x/bin/x"})) == "/opt/x/bin/x"
    assert pc.launchd_program(plistlib.dumps({"ProgramArguments": ["/usr/local/bin/y", "--z"]})) == "/usr/local/bin/y"
    assert pc.launchd_program(b"not a plist") is None


def test_codesign_state():
    assert pc.codesign_state("x: code object is not signed at all", 1) == ("unsigned", "")
    assert pc.codesign_state("Authority=Software Signing\nAuthority=Apple Code Signing Certification Authority", 0)[0] == "apple"
    assert pc.codesign_state("Authority=Developer ID Application: Demo SIA (ABCDE12345)\nTeamIdentifier=ABCDE12345", 0) \
        == ("signed", "Demo SIA (ABCDE12345)")
    assert pc.codesign_state("Signature=adhoc\nTeamIdentifier=not set", 0)[0] == "unsigned"
    assert pc.codesign_state("", None) == ("unknown", "")


def test_tcc_rows(tmp_path):
    db = tmp_path / "TCC.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE access (service TEXT, client TEXT, auth_value INTEGER)")
    con.executemany("INSERT INTO access VALUES (?,?,?)", [
        ("kTCCServiceListenEvent", "com.example.keys", 2), ("kTCCServiceScreenCapture", "com.example.meet", 2),
        ("kTCCServiceListenEvent", "com.example.denied", 0), ("kTCCServiceCamera", "com.example.cam", 2)])
    con.commit()
    con.close()
    before = db.read_bytes()
    assert pc.tcc_rows(str(db)) == [("kTCCServiceListenEvent", "com.example.keys"),
                                    ("kTCCServiceScreenCapture", "com.example.meet")]
    assert db.read_bytes() == before                      # opened read-only
    assert pc.tcc_rows(str(tmp_path / "missing.db")) is None


def test_recent_risky_files_and_fingerprint(tmp_path):
    dl = tmp_path / "Downloads"
    (dl / "sub").mkdir(parents=True)
    new = dl / "setup.pkg"
    new.write_bytes(b"demo installer")
    (dl / "sub" / "run.command").write_text("echo hi")
    old = dl / "old.dmg"
    old.write_bytes(b"x")
    os.utime(old, (time.time() - 90 * 86400,) * 2)
    (dl / "notes.txt").write_text("not a program")
    got = sorted(os.path.basename(p) for p in pc.recent_risky_files([str(dl)], pc.RISKY_EXT_MAC))
    # a file counts as new by its newest date: changed, or created here (Windows / macOS keep the creation date,
    # so a file that arrived today is new even if its own date is old)
    created_today = bool(getattr(os.stat(old), "st_birthtime", 0)) and time.time() - os.stat(old).st_birthtime < 86400
    assert got == (["old.dmg"] if created_today else []) + ["run.command", "setup.pkg"]
    assert pc.sha256(str(new)) == hashlib.sha256(b"demo installer").hexdigest()
    assert pc.sha256(str(tmp_path / "nope")) is None


def test_home_path_hides_the_user_name():
    assert pc.home_path("/Users/demo/Downloads/a.pkg", "/Users/demo") == "~/Downloads/a.pkg"
    assert pc.home_path("/opt/tool", "/Users/demo") == "/opt/tool"


def test_extensions(tmp_path):
    base = tmp_path / "Chrome" / "Default" / "Extensions" / "abc" / "1.0"
    (base / "_locales" / "en").mkdir(parents=True)
    (base / "manifest.json").write_text(json.dumps({"name": "__MSG_appName__", "default_locale": "en"}))
    (base / "_locales" / "en" / "messages.json").write_text(json.dumps({"appName": {"message": "Demo Helper"}}))
    b2 = tmp_path / "Chrome" / "Profile 1" / "Extensions" / "def" / "2.1"
    b2.mkdir(parents=True)
    (b2 / "manifest.json").write_text(json.dumps({"name": "Demo Notes"}))
    assert pc.chromium_extensions(str(tmp_path / "Chrome")) == ["Demo Helper", "Demo Notes"]
    ff = tmp_path / "ff" / "abc.default"
    ff.mkdir(parents=True)
    (ff / "extensions.json").write_text(json.dumps({"addons": [
        {"location": "app-profile", "type": "extension", "defaultLocale": {"name": "Demo Blocker"}},
        {"location": "app-system-defaults", "type": "extension", "defaultLocale": {"name": "Built in"}}]}))
    assert pc.firefox_extensions(str(tmp_path / "ff")) == ["Demo Blocker"]


def test_verdict():
    rep = sc.Report()
    rep.add(sc.OK, pc.AREA, "a", "b")
    rep.add(sc.BAD, "3. Computer protection (macOS)", "FileVault off", "x")
    assert pc.verdict(rep.rows)[0] == "GO"
    rep.add(sc.UNK, pc.AREA, "2 browser extension(s)", "x")
    assert pc.verdict(rep.rows)[0] == "ASK"
    rep.add(sc.BAD, pc.AREA, "Remote-access program running now: Demo", "x")
    state, line = pc.verdict(rep.rows)
    assert state == "STOP" and "do not type any password" in line


def test_before_keys_mode_stops_and_saves_locally(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    (home / "Downloads").mkdir(parents=True)
    (home / "Downloads" / "helper.sh").write_text("#!/bin/sh\n")
    monkeypatch.setattr(sc, "DATA", str(tmp_path / "data"))
    monkeypatch.setattr(sc, "run", lambda cmd, timeout=15: (None, ""))
    monkeypatch.setattr(sc.platform, "system", lambda: "Linux")
    monkeypatch.setattr(pc.os.path, "expanduser", lambda p: str(home))
    monkeypatch.setattr(pc, "run", lambda cmd, timeout=20, stdin=None: (0, "bash\n/usr/local/bin/rustdesk\npython3\n"))
    monkeypatch.setattr(sys, "argv", ["security_check.py", "--before-keys"])
    assert sc.main() == 2
    out = capsys.readouterr().out
    assert out.startswith("❌ STOP")
    assert "rustdesk" in out and "SHA-256" in out and "Never upload the file itself" in out
    assert str(home) not in out                           # no user name in the report
    files = os.listdir(tmp_path / "data")
    assert len(files) == 1 and files[0].startswith("precheck_")
