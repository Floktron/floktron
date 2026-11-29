# -*- coding: utf-8 -*-
"""Catch-up (TEST · FICTIONAL): a job whose time passed while the computer was off or asleep runs when it is back —
late, never twice, never hours later, and not on macOS (launchd does it by itself). No network."""
import datetime
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import catchup as cu  # noqa: E402

T = datetime.datetime
S = {"morning": "07:40", "deadline": "09:00", "evening": "18:30", "news": "18:56", "summary": "Fri 16:00", "collect_every_minutes": 30}
THU = T(2026, 11, 26, 8, 10)          # a Thursday


def test_missed_morning_is_caught_up_once():
    assert cu.missed(S, "", THU, "win32") == [("morning", "07:40")]
    log = "=== 2026-11-25 07:40 morning\n--- exit 0\n"                      # yesterday's run does not count
    assert cu.missed(S, log, THU, "linux") == [("morning", "07:40")]
    log += "2026-11-26 08:10 catch-up: morning (planned 07:40 — the computer was off or asleep)\n=== 2026-11-26 08:10 morning\n--- exit 0\n"
    assert cu.missed(S, log, THU, "win32") == []                           # started today → never twice


def test_limits():
    assert cu.missed(S, "", THU, "darwin") == []                           # macOS: launchd starts missed jobs itself
    assert cu.missed(S, "", T(2026, 11, 26, 12, 30), "win32") == [("deadline", "09:00")]   # morning was 5 h ago → too late
    assert cu.missed(S, "", T(2026, 11, 26, 11, 30), "win32") == [("morning", "07:40"), ("deadline", "09:00")]
    assert cu.missed(S, "", T(2026, 11, 26, 7, 40, 30), "win32") == []      # the scheduler is starting it right now
    assert cu.missed(dict(S, catch_up_hours=0), "", THU, "win32") == []     # switched off
    assert cu.missed(dict(S, catch_up_hours=1), "", T(2026, 11, 26, 9, 30), "win32") == [("deadline", "09:00")]
    assert cu.missed(S, "", T(2026, 11, 28, 8, 10), "win32") == []          # Saturday: morning is a working-day job
    assert cu.missed(S, "", T(2026, 11, 28, 19, 30), "win32") == [("news", "18:56")]      # news — every day
    assert cu.missed(S, "", T(2026, 11, 27, 16, 30), "win32") == [("summary", "16:00")]   # Friday only
    assert cu.missed(S, "", T(2026, 11, 26, 16, 30), "win32") == []
    assert cu.missed(dict(S, morning=""), "", THU, "win32") == []           # a job switched off in the config
    assert cu.missed(S, "", THU, "win32", known={"news"}) == []             # only what run.py can start


def test_cli_changes_nothing():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "catchup.py")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.startswith("catch-up:")


def test_the_setting_is_not_a_job():
    """`catch_up_hours` sits in config.yaml → schedule next to the jobs: the installers must not read it as one."""
    sys.path.insert(0, os.path.join(ROOT, "scripts", "install"))
    import schedule as sch
    fixed, every = sch.jobs(dict(S, catch_up_hours=4))
    assert every == 30 and "catch_up_hours" not in [j[0] for j in fixed] and len(fixed) == 5
    for kind in ("linux", "windows"):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "install", "schedule.py"), kind, ROOT, sys.executable],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0 and "collect" in r.stdout and "catch_up" not in r.stdout


# ------------------------------------------------------------------ 0.53: «FLOKTRON did not work» — one message when it is back
def test_silent_working_time_is_told_once():
    import datetime as dt
    import catchup as CU
    log = "=== 2026-11-27 18:30 collect\n--- exit 0\n"
    mon = dt.datetime(2026, 11, 30, 9, 15)                       # Fri 18:30 → Mon 09:15: weekend is not working time
    g = CU.gap({}, log, mon)
    assert g and g[1] == 30 + 135 and "27.11 18:30" in CU.gap_text(g[0], g[1], mon)
    assert CU.gap({}, log, dt.datetime(2026, 11, 30, 7, 30)) is None          # 30 + 30 min — under 90
    assert CU.gap({"watch": False}, log, mon) is None
    assert CU.gap({"watch": {"after_min": 500}}, log, mon) is None
    night = "=== 2026-11-30 18:55 collect\n"
    assert CU.gap({}, night, dt.datetime(2026, 12, 1, 7, 40)) is None       # asleep at night: not a gap
    assert CU.gap({}, "", mon) is None                                       # a fresh install: nothing to say
    log2 = log + "=== 2026-11-30 09:16 collect\n"
    assert CU.gap({}, log2, dt.datetime(2026, 11, 30, 9, 45)) is None       # told once: the next run is on time
