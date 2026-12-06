# -*- coding: utf-8 -*-
"""FLOKTRON · schedule.py — writes the scheduler entries for macOS (launchd), Linux (cron) or Windows (Task Scheduler).
Called by install_mac.command / install_linux.sh / install_windows.ps1 — not meant to be run by hand.

config.yaml → schedule (defaults shown):
    morning:  "07:40"      # working days
    deadline: "09:00"      # working days
    evening:  "18:30"      # working days
    news:     "18:56"      # every day
    content:  "07:12"      # every day — posts of the day, missed posts, duplicates
    summary:  "Fri 16:00"
    gaps:     "Fri 16:10"
    registry: "Mon 07:00"
    supply:      "19:10"   # optional, every day — only if you add it (supply chain watch)
    supply_week: "Mon 19:20" # optional, weekly
    backup:   "Sun 19:30"  # added by itself when move.backup is true (docs/MOVE.md)
    collect_every_minutes: 30
    catch_up_hours: 4        # scripts/catchup.py: a job missed while the computer was off runs when it is back (0 = never)

0.99.51 (macOS): before switching on it says when the folder sits where macOS privacy protection stops background runs
(iCloud Drive, Documents, Desktop, Downloads), and after switching on the installer starts one background run at once
(`schedule.py probe`) and says plainly whether it worked — instead of a schedule that stays silent.
"""
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # scripts/ — neighbour.py

DEFAULTS = {"morning": "07:40", "deadline": "09:00", "evening": "18:30", "news": "18:56", "content": "07:12",
            "summary": "Fri 16:00", "gaps": "Fri 16:10", "registry": "Mon 07:00", "collect_every_minutes": 30}
SETTINGS = {"collect_every_minutes", "catch_up_hours"}   # numbers of the schedule, not jobs
DAILY = {"news", "content", "supply"}  # every day; the other "HH:MM" jobs — working days only
DAYS = {"Mon": 1, "Tue": 2, "Wed": 3, "Thu": 4, "Fri": 5, "Sat": 6, "Sun": 0}


def load(root):
    p = os.path.join(root, "config", "config.yaml")
    cfg = {}
    if os.path.exists(p):
        import yaml
        with open(p, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    s = dict(DEFAULTS, **(cfg.get("schedule") or {}))
    if (cfg.get("move") or {}).get("backup") is True:
        s.setdefault("backup", "Sun 19:30")       # weekly backup of the whole setup (docs/MOVE.md)
    return s


def hm(t):
    h, m = str(t).split(":")
    return int(h), int(m)


def jobs(s):
    """(name, weekdays or None for every day, hour, minute) + collect interval."""
    out = []
    for name, val in s.items():
        if name in SETTINGS or not val:
            continue
        val = str(val)
        if " " in val:                                   # "Fri 16:00" → once a week
            day, t = val.split()
            out.append((name, [DAYS[day[:3].title()]]) + hm(t))
        else:
            out.append((name, None if name in DAILY else [1, 2, 3, 4, 5]) + hm(val))
    return out, int(s.get("collect_every_minutes") or 30)


def mac(root, py, ident, la):
    s = load(root)
    fixed, every = jobs(s)
    run = os.path.join(root, "scripts", "run.py")

    def plist(name, when_xml):
        p = os.path.join(la, f"floktron.{ident}.{name}.plist")
        with open(p, "w", encoding="utf-8") as f:
            f.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>floktron.{ident}.{name}</string>
<key>ProgramArguments</key><array><string>{py}</string><string>{run}</string><string>{name}</string></array>
<key>WorkingDirectory</key><string>{root}</string>
{when_xml}
<key>StandardOutPath</key><string>{root}/data/launchd.log</string>
<key>StandardErrorPath</key><string>{root}/data/launchd.log</string>
</dict></plist>
""")
    for name, wd, h, m in fixed:
        items = "".join(f"<dict><key>Weekday</key><integer>{d}</integer><key>Hour</key><integer>{h}</integer>"
                        f"<key>Minute</key><integer>{m}</integer></dict>" for d in wd) if wd else \
            f"<dict><key>Hour</key><integer>{h}</integer><key>Minute</key><integer>{m}</integer></dict>"
        plist(name, f"<key>StartCalendarInterval</key><array>{items}</array>")
    plist("collect", f"<key>StartInterval</key><integer>{every * 60}</integer>")


def linux(root, py):
    s = load(root)
    fixed, every = jobs(s)
    run = os.path.join(root, "scripts", "run.py")
    lines = [f"# FLOKTRON {root}"]
    for name, wd, h, m in fixed:
        days = ",".join(str(d) for d in wd) if wd else "*"
        lines.append(f"{m} {h} * * {days} cd '{root}' && '{py}' '{run}' {name}")
    lines.append(f"*/{every} * * * * cd '{root}' && '{py}' '{run}' collect")
    print("\n".join(lines))


def windows(root, py):
    s = load(root)
    fixed, every = jobs(s)
    run = os.path.join(root, "scripts", "run.py")
    names = {1: "MON", 2: "TUE", 3: "WED", 4: "THU", 5: "FRI", 6: "SAT", 0: "SUN"}
    for name, wd, h, m in fixed:
        sched = f'/SC WEEKLY /D {",".join(names[d] for d in wd)}' if wd else "/SC DAILY"
        print(f'schtasks /Create /F /TN "FLOKTRON\\{name}" /TR "\\"{py}\\" \\"{run}\\" {name}" {sched} /ST {h:02d}:{m:02d}')
    print(f'schtasks /Create /F /TN "FLOKTRON\\collect" /TR "\\"{py}\\" \\"{run}\\" collect" /SC MINUTE /MO {every}')


TRIAL = ("Before the schedule: the order is always --dry (build only) -> --test <your own address> -> the schedule.\n"
         "No trial letter was found in data/letters/. First:\n"
         "    python3 scripts/send_morning.py --dry\n"
         "    python3 scripts/send_morning.py --test <your own address>\n"
         "and look at the letter yourself.")


def trial_seen(root):
    """0.99.33: did a --test run build a letter here? (send_morning.py writes data/letters/<day>/<id>-TEST.html)"""
    return bool(glob.glob(os.path.join(root, "data", "letters", "*", "*-TEST.html")))


def trial_gate(root, ask=None, err=sys.stderr):
    """No trial letter yet → say the order. From an installer at a keyboard (FLOKTRON_ASK_TRIAL=1): ask once, «yes» goes on.
    → True = go on."""
    if trial_seen(root):
        return True
    print(TRIAL, file=err)
    if ask is None:
        if os.environ.get("FLOKTRON_ASK_TRIAL") != "1" or not sys.stdin or not sys.stdin.isatty():
            return True                                  # not from an installer at a keyboard (tests, a script): only the warning

        def ask(q):                                      # the question goes to stderr: stdout carries the entries
            print(q, end="", file=err, flush=True)
            return input()
    try:
        ans = ask("Switch the schedule on anyway? (yes/no) ")
    except EOFError:
        return False
    return str(ans).strip().lower() in ("yes", "y", "jā", "ja", "да")


PLACE = ("⚠️  The FLOKTRON folder is inside {where}. macOS privacy protection stops background runs there: the schedule\n"
         "would be switched on and stay silent — no morning letter, no checks.\n"
         "Best: move the folder outside (for example ~/FLOKTRON) and switch the schedule on from there.\n"
         "Or give Full Disk Access to Python yourself: System Settings → Privacy & Security → Full Disk Access.\n"
         "Right after switching on, one background run is started to see whether it works.")


def place_gate(root, system=None, ask=None, err=None):
    """0.99.51: the folder in a place macOS protects → say it before the schedule; at a keyboard ask once. → True = go on."""
    import neighbour
    err = err or sys.stderr
    where = neighbour.protected_place(root, system=system or ("Darwin" if sys.platform == "darwin" else None))
    if not where:
        return True
    print(PLACE.format(where=where), file=err)
    if ask is None:
        if os.environ.get("FLOKTRON_ASK_TRIAL") != "1" or not sys.stdin or not sys.stdin.isatty():
            return True

        def ask(q):
            print(q, end="", file=err, flush=True)
            return input()
    try:
        ans = ask("Switch the schedule on here anyway? (yes/no) ")
    except EOFError:
        return False
    return str(ans).strip().lower() in ("yes", "y", "jā", "ja", "да")


PROBE = {"ok": "✅ A background run worked ({when}). The schedule is on.",
         "blocked": "⛔ macOS stopped the background run: «{line}».\n{hint}\nThe schedule is switched on, but it will stay silent until this is fixed.",
         "silent": "⏳ The background run has not answered yet. In a few minutes look at data/run.log: a new line «=== … collect» means it works;\n"
                   "«Operation not permitted» in data/launchd.log means macOS stops it (see docs/ANTIVIRUS.md → «Where the folder lives»)."}


def probe(root, since, system="Darwin"):
    """0.99.51: after `launchctl kickstart` of the collect job: did the run start (data/run.log), or did macOS refuse it
    (data/launchd.log)? → ("ok" | "blocked" | "silent", text)."""
    import neighbour
    data = os.path.join(root, "data")
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(since - 60))
    try:
        with open(os.path.join(data, "launchd.log"), encoding="utf-8", errors="replace") as f:
            tail = f.readlines()[-40:]
        if os.path.getmtime(os.path.join(data, "launchd.log")) >= since - 1:
            bad = next((ln.strip() for ln in reversed(tail) if neighbour.blocked_hint(ln, system)), "")
            if bad:
                return "blocked", PROBE["blocked"].format(line=bad[:160], hint=neighbour.blocked_hint(bad, system))
    except OSError:
        pass
    try:
        with open(os.path.join(data, "run.log"), encoding="utf-8", errors="replace") as f:
            for ln in reversed(f.readlines()[-400:]):
                if (ln.startswith("=== ") and ln[4:20] >= stamp and ln.rstrip().endswith(" collect")) or \
                        (ln[:16] >= stamp and " collect: skipped" in ln):
                    return "ok", PROBE["ok"].format(when=ln[4:20] if ln.startswith("=== ") else ln[:16])
    except OSError:
        pass
    return "silent", PROBE["silent"]


if __name__ == "__main__":
    kind = sys.argv[1]
    if kind == "probe":                                  # schedule.py probe <root> <since, unix seconds>
        st, txt = probe(sys.argv[2], float(sys.argv[3]))
        print(txt)
        sys.exit({"ok": 0, "blocked": 4, "silent": 5}[st])
    if kind == "mac" and not place_gate(sys.argv[2], "Darwin"):
        print("Nothing was switched on.", file=sys.stderr)
        sys.exit(3)
    if not trial_gate(sys.argv[2]):
        print("Nothing was switched on.", file=sys.stderr)
        sys.exit(3)
    if kind == "mac":
        mac(*sys.argv[2:6])
    elif kind == "linux":
        linux(*sys.argv[2:4])
    elif kind == "windows":
        windows(*sys.argv[2:4])
