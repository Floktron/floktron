# -*- coding: utf-8 -*-
"""FLOKTRON · autostart.py — everything FLOKTRON put into start-up, in one list, removable in one step (0.64).

Everything FLOKTRON starts by itself carries the name FLOKTRON / floktron, so you, your antivirus and your IT can
see it:
    macOS   ~/Library/LaunchAgents/floktron.<id>.<job>.plist (automatic runs), com.floktron.desk.plist (desk)
    Windows Task Scheduler folder \\FLOKTRON\\ (automatic runs); Start-up folder «FLOKTRON desk.cmd» (desk)
    Linux   crontab lines that run this FLOKTRON folder; ~/.config/autostart/floktron-desk.desktop (desk)
The Telegram bot on a Mac may also be a Login Item «3_bot_start.command» (System Settings → General → Login Items).

    python3 scripts/autostart.py            # list
    python3 scripts/autostart.py --remove   # remove every entry in the list (asks first; --yes skips the question)
"""
import glob
import os
import platform
import subprocess  # nosec B404 - fixed argument lists, never a shell
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LOGIN_ITEM_NOTE = ("macOS: the Telegram bot may also start as a Login Item «3_bot_start.command» — see System "
                   "Settings → General → Login Items (remove it there, or run scripts/install/telegram/5_autostart_off.command).")


def _run(cmd, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=30, **kw)
    except (OSError, subprocess.SubprocessError):
        return None


def entries(system=None, home=None, root=ROOT, run=_run):
    """[(kind, name, where)] — kind: launchd | file | task | cron."""
    system = system or platform.system()
    home = home or os.path.expanduser("~")
    out = []
    if system == "Darwin":
        la = os.path.join(home, "Library", "LaunchAgents")
        for p in sorted(glob.glob(os.path.join(la, "floktron.*.plist")) + glob.glob(os.path.join(la, "com.floktron.*.plist"))):
            out.append(("launchd", os.path.basename(p)[:-6], p))
    elif system == "Windows":
        r = run(["schtasks", "/Query", "/FO", "CSV", "/NH"])
        for line in (r.stdout.splitlines() if r and r.returncode == 0 else []):
            name = line.split(",")[0].strip('"')
            if name.upper().startswith("\\FLOKTRON\\"):
                out.append(("task", name, "Task Scheduler"))
        start = os.path.join(home, "AppData", "Roaming", "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
        for p in sorted(glob.glob(os.path.join(start, "FLOKTRON*"))):
            out.append(("file", os.path.basename(p), p))
    else:
        r = run(["crontab", "-l"])
        for line in (r.stdout.splitlines() if r and r.returncode == 0 else []):
            if root in line and not line.lstrip().startswith("#"):
                out.append(("cron", line.strip(), "crontab"))
        for p in sorted(glob.glob(os.path.join(home, ".config", "autostart", "floktron*.desktop"))):
            out.append(("file", os.path.basename(p), p))
    seen, uniq = set(), []
    for e in out:
        if e[1] not in seen:
            seen.add(e[1])
            uniq.append(e)
    return uniq


def remove(found, system=None, root=ROOT, run=_run):
    """Remove the listed entries. Returns [(name, ok)]."""
    system = system or platform.system()
    done = []
    crons = [e for e in found if e[0] == "cron"]
    for kind, name, where in found:
        if kind == "launchd":
            run(["launchctl", "bootout", f"gui/{os.getuid()}", where])
            try:
                os.remove(where)
                done.append((name, True))
            except OSError:
                done.append((name, False))
        elif kind == "task":
            r = run(["schtasks", "/Delete", "/F", "/TN", name])
            done.append((name, bool(r and r.returncode == 0)))
        elif kind == "file":
            try:
                os.remove(where)
                done.append((name, True))
            except OSError:
                done.append((name, False))
    if crons:
        r = run(["crontab", "-l"])
        keep = [ln for ln in (r.stdout.splitlines() if r and r.returncode == 0 else []) if root not in ln]   # + our «# FLOKTRON <folder>» line
        w = run(["crontab", "-"], input="\n".join(keep) + ("\n" if keep else ""))
        ok = bool(w and w.returncode == 0)
        done += [(e[1], ok) for e in crons]
    return done


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    system = platform.system()
    found = entries(system)
    if not found:
        print("FLOKTRON has nothing in start-up on this computer.")
    else:
        print(f"FLOKTRON in start-up ({len(found)}):")
        for kind, name, where in found:
            print(f"  [{kind}] {name}" + ("" if where in ("crontab", "Task Scheduler") else f"  — {where}"))
    if system == "Darwin":
        print(LOGIN_ITEM_NOTE)
    if "--remove" not in a or not found:
        if found:
            print("Remove all of them: python3 scripts/autostart.py --remove")
        return 0
    if "--yes" not in a:
        if input("Remove all of them? Type yes: ").strip().lower() != "yes":
            print("Nothing removed.")
            return 1
    res = remove(found, system)
    for name, ok in res:
        print(("  removed  " if ok else "  NOT removed (remove it by hand)  ") + name)
    return 0 if all(ok for _, ok in res) else 1


if __name__ == "__main__":
    sys.exit(main())
