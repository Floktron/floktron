# -*- coding: utf-8 -*-
"""FLOKTRON · catchup.py — a job whose time passed while the computer was off or asleep runs when it is back.

macOS (launchd) starts a missed job by itself after sleep. Windows Task Scheduler and Linux cron do not: the
morning messages planned for 07:40 simply never go out when the computer woke up at 08:10. Since 0.47 every
`run.py collect` (every 30 minutes on all systems) first looks here:

    a job of config.yaml → schedule is caught up when
      · today is one of its days and its time has passed,
      · not more than schedule.catch_up_hours ago (default 4; 0 switches catching up off),
      · and data/run.log has no start of that job today.

So morning messages may come late, never twice and never in the afternoon. On macOS nothing is done here.
The log gets one plain line: `catch-up: morning (planned 07:40 — the computer was off or asleep)`.

    python3 scripts/catchup.py            # what would be caught up now (changes nothing)

Network: none.
"""
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "install"))

DEFAULT_HOURS = 4
SKIP = {"collect"}          # runs every N minutes anyway


def started_today(log_text, day):
    """Names of the jobs that have a start line `=== <day> HH:MM <job>` in the log."""
    return set(re.findall(r"^=== " + re.escape(day) + r" \d\d:\d\d (\w+)", log_text or "", flags=re.M))


def missed(schedule, log_text, now, platform=None, known=None):
    """[(job, "HH:MM")] to run now, in the order of their planned time. schedule = config.yaml → schedule merged
    with the defaults (install/schedule.py load); known = job names run.py can start."""
    platform = sys.platform if platform is None else platform
    if platform == "darwin":
        return []
    try:
        hours = float(schedule.get("catch_up_hours", DEFAULT_HOURS))
    except (TypeError, ValueError):
        hours = DEFAULT_HOURS
    if hours <= 0:
        return []
    import schedule as S
    fixed, _ = S.jobs({k: v for k, v in schedule.items() if k != "catch_up_hours"})
    done = started_today(log_text, now.strftime("%Y-%m-%d"))
    wd = (now.weekday() + 1) % 7                 # install/schedule.py: Mon 1 … Sat 6, Sun 0
    out = []
    for name, days, h, m in fixed:
        if name in SKIP or name in done or (known is not None and name not in known):
            continue
        if days is not None and wd not in days:
            continue
        planned = now.replace(hour=h, minute=m, second=0, microsecond=0)
        late = (now - planned).total_seconds()
        if 60 <= late <= hours * 3600:           # a minute of grace: the scheduler itself may be starting it right now
            out.append((planned, name, f"{h:02d}:{m:02d}"))
    return [(n, t) for _, n, t in sorted(out)]


def main():
    import schedule as S
    log = ""
    p = os.path.join(ROOT, "data", "run.log")
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="replace") as f:
            log = f.read()[-400000:]
    m = missed(S.load(ROOT), log, datetime.datetime.now())
    print("catch-up: nothing" if not m else "\n".join(f"catch-up: {n} (planned {t})" for n, t in m))


if __name__ == "__main__":
    main()
