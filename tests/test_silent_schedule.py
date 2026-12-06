# -*- coding: utf-8 -*-
"""0.99.51: a schedule that stays silent is noticed — the installer warns about a protected folder and checks one
background run at once; the morning line says when the next check comes; the «runs» row reads macOS refusals in
data/launchd.log. TEST · FICTIONAL — temporary folders, no launchd, no network."""
import datetime
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "install"))
import health as H  # noqa: E402
import schedule as SCH  # noqa: E402

BLOCK = "/usr/bin/python3: can't open file '/Users/test/Documents/FLOKTRON/scripts/run.py': [Errno 1] Operation not permitted\n"


def box(tmp_path):
    (tmp_path / "data").mkdir()
    return tmp_path, tmp_path / "data"


def test_place_gate_warns_for_a_protected_folder(tmp_path, capsys):
    home = os.path.expanduser("~")
    assert SCH.place_gate(os.path.join(home, "Documents", "FLOKTRON"), "Darwin", ask=lambda q: "no") is False
    assert "Documents" in capsys.readouterr().err
    assert SCH.place_gate(os.path.join(home, "Documents", "FLOKTRON"), "Darwin", ask=lambda q: "yes") is True
    assert SCH.place_gate(os.path.join(home, "FLOKTRON"), "Darwin", ask=lambda q: "no") is True


def test_probe_ok_blocked_silent(tmp_path):
    root, data = box(tmp_path)
    t0 = time.time()
    assert SCH.probe(str(root), t0)[0] == "silent"
    (data / "run.log").write_text(f"\n=== {time.strftime('%Y-%m-%d %H:%M')} collect\n", encoding="utf-8")
    st, txt = SCH.probe(str(root), t0)
    assert st == "ok" and "✅" in txt
    (data / "run.log").write_text("=== 2001-01-01 07:00 collect\n", encoding="utf-8")
    (data / "launchd.log").write_text(BLOCK, encoding="utf-8")
    st, txt = SCH.probe(str(root), t0)
    assert st == "blocked" and "Operation not permitted" in txt and "Full Disk Access" in txt


def test_probe_counts_a_skipped_run(tmp_path):
    root, data = box(tmp_path)
    (data / "run.log").write_text(f"{time.strftime('%Y-%m-%d %H:%M')} collect: skipped — another FLOKTRON run is working\n", encoding="utf-8")
    assert SCH.probe(str(root), time.time())[0] == "ok"


def test_runs_row_reads_a_macos_refusal(tmp_path):
    root, data = box(tmp_path)
    t = H.T["en"]
    now = datetime.datetime.now()
    (data / "run.log").write_text(f"=== {now - datetime.timedelta(hours=3):%Y-%m-%d %H:%M} morning\n--- exit 0\n", encoding="utf-8")
    assert H.check_runs(str(data), t, now)["st"] == "ok"
    (data / "launchd.log").write_text(BLOCK, encoding="utf-8")
    r = H.check_runs(str(data), t, now)
    assert r["st"] == "warn" and "macOS stopped" in r["note"] and "ANTIVIRUS" in r["fix"]
    os.remove(data / "run.log")
    assert H.check_runs(str(data), t, now)["st"] == "warn"         # never a run, but a refusal — not «no run yet»


def test_next_check_in_the_line():
    fri = datetime.datetime(2099, 1, 9, 8, 0)                       # a Friday after the morning run
    assert H.next_check({}, fri) == "12.01 07:40"                   # → Monday
    assert H.next_check({"schedule": {"morning": "06:15"}}, datetime.datetime(2099, 1, 6, 5, 0)) == "06.01 06:15"
    assert H.next_check({"schedule": {"morning": None}}, fri) == ""


def test_the_line_ends_with_the_next_check(tmp_path, monkeypatch):
    root, data = box(tmp_path)
    monkeypatch.setattr(H, "check_core", lambda *a, **k: H.row("core", "ok", "ok"))
    h = H.collect({}, str(data), datetime.datetime(2099, 1, 9, 8, 0), online=False, root=str(root))
    assert h["line"].endswith("· next 12.01 07:40") and h["next"] == "12.01 07:40"
