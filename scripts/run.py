# -*- coding: utf-8 -*-
"""FLOKTRON · run.py — one entry point for the scheduler. Everything goes to data/run.log.

    python3 scripts/run.py morning     # morning messages
    python3 scripts/run.py collect     # read replies (+ routes)          — every 30 min
    python3 scripts/run.py deadline    # who did not answer at all        — at the reply deadline
    python3 scripts/run.py evening     # evening reminder for open tasks
    python3 scripts/run.py news        # evening news slice (1 day)
    python3 scripts/run.py supply      # supply chain watch, light (prices, currencies, news of your watch list)
    python3 scripts/run.py supply_week # supply chain watch, weekly (news 7 days + supplier page changes)
    python3 scripts/run.py summary     # weekly summary to the manager
    python3 scripts/run.py gaps        # weekly list of what FLOKTRON could not do
    python3 scripts/run.py registry    # new companies in the registry (LV)
    python3 scripts/run.py content     # posts of the day, missed posts, duplicate pictures
    python3 scripts/run.py tidy        # the manager's tasks: event happened → Done, tests out, 3/7/14 days (after every collect too)
    python3 scripts/run.py mail        # mail watch by hand (it also runs after every collect, docs/MAIL_WATCH.md)
    python3 scripts/run.py gateways    # payment gateways by hand (it also runs after every collect, docs/GATEWAYS.md)
    python3 scripts/run.py prospects   # new customers like your best ones, with a reason to write now (once a day)
    python3 scripts/run.py update      # is there a newer FLOKTRON? (also runs after every morning run, once a day, docs/UPDATES.md)
    python3 scripts/run.py backup      # weekly backup of the whole setup, password-protected (docs/MOVE.md)
    python3 scripts/run.py dashboard   # rebuild data/dashboard.html (also done after every other run)
    python3 scripts/run.py stats       # run numbers with period and definitions → data/run_stats.json (scripts/run_stats.py)
    python3 scripts/run.py status      # last lines of the log

An operating-system lock (scripts/runlock.py) stops two runs of FLOKTRON from writing the base at the same time:
taking it is atomic, and the system frees it by itself if a run crashes. If the base is open in Excel, the run waits and tries again (up to 10 minutes).
"""
import datetime
import os
import re
import subprocess
import sys
import time

from runlock import RunLock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
LOG = os.path.join(DATA, "run.log")
LOCK = os.path.join(DATA, ".floktron.lock")

JOBS = {
    "morning": ["send_morning.py"],
    "collect": ["collect_replies.py"],
    "deadline": ["collect_replies.py", "--deadline"],
    "evening": ["send_morning.py", "--evening"],
    "news": ["news_slice.py", "--days", "1"],
    "supply": ["supply_watch.py"],
    "supply_week": ["supply_watch.py", "--full"],
    "summary": ["weekly_summary.py"],
    "gaps": ["gaps_report.py"],
    "registry": ["registry_lv.py"],
    "content": ["content_check.py"],
    "mail": ["mail_watch.py"],
    "tidy": ["tasks_tidy.py"],
    "gateways": ["gateways.py"],
    "subscriptions": ["subscriptions.py"],
    "prospects": ["prospects.py"],
    "backup": ["move.py", "backup"],
    "update": ["update_check.py"],
    "cameras": ["cameras.py", "snap"],
    "dashboard": ["dashboard.py"],
    "stats": ["run_stats.py", "--json", os.path.join(DATA, "run_stats.json")],
}


MAIL_JOBS = {"morning", "collect", "deadline", "evening", "mail", "summary"}   # runs that read or send letters


def excel_has_open(path):
    """Excel / LibreOffice leave a lock file next to an open workbook."""
    d, n = os.path.split(path)
    return any(os.path.exists(os.path.join(d, p + n)) for p in ("~$", ".~lock."))


def catch_up():
    """0.47: jobs whose time passed while the computer was off or asleep (Windows, Linux) — scripts/catchup.py.
    Each one is a normal run of its own (own lock, own log block); a problem here never stops collect."""
    try:
        import catchup
        import schedule as S
        log = ""
        if os.path.exists(LOG):
            with open(LOG, encoding="utf-8", errors="replace") as f:
                log = f.read()[-400000:]
        now = datetime.datetime.now()
        g = catchup.gap(S.load(ROOT), log, now)          # 0.53: «FLOKTRON did not work» — once, when it is back
        if g:
            text = catchup.gap_text(g[0], g[1], now)
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"{now:%Y-%m-%d %H:%M} watch: {text}\n")
            try:
                import channels as C
                import page_guard as PG
                PG.notify(C.load_cfg(), text)
            except Exception:  # noqa: BLE001 — no Telegram, no config: the log line is enough
                pass
        for name, planned in catchup.missed(S.load(ROOT), log, now, known=set(JOBS)):
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} catch-up: {name} (planned {planned} — the computer was off or asleep)\n")
            subprocess.run([sys.executable, os.path.abspath(__file__), name], cwd=ROOT, timeout=3600)
    except Exception as e:  # noqa: BLE001
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} catch-up: {str(e)[:120]}\n")
        except OSError:
            pass


def mask_log(text):
    """0.67: what a job prints goes into data/run.log without contact and payment details: e-mail addresses, phones,
    IBANs, card numbers and personal codes are shortened (task_notice.mask_personal), page keys and bot tokens hidden."""
    import task_notice
    t = task_notice.mask_personal(text)
    t = re.sub(r"([?&](?:k|t)=)[A-Za-z0-9_\-]{12,}", r"\1…", t)                 # page keys in links (/m?k=…)
    return re.sub(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b", "<bot token>", t)        # a Telegram bot token, if one ever slips out


def logged(cmd, f, timeout=None):
    """A job's output → masked → run.log. Same exit code and the same timeout as subprocess.run."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env)
    except subprocess.TimeoutExpired as e:
        f.write(mask_log((e.output or b"").decode("utf-8", "replace")))
        f.flush()
        raise
    f.write(mask_log((r.stdout or b"").decode("utf-8", "replace")))
    f.flush()
    return r


def main():
    job = sys.argv[1] if len(sys.argv) > 1 else ""
    os.makedirs(DATA, exist_ok=True)
    import private_files            # 0.67: data/ and config only for this user (0700 / umask 077; Windows — icacls once)
    note = private_files.protect(ROOT)
    if note:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} {note}\n")
    if job == "status":
        if os.path.exists(LOG):
            with open(LOG, encoding="utf-8") as f:
                print("".join(f.readlines()[-40:]))
        return
    if job not in JOBS:
        sys.exit(__doc__)

    if job == "collect" and len(sys.argv) == 2:
        catch_up()

    # one FLOKTRON run at a time: atomic OS lock, freed by the system even after a crash
    lock = RunLock(LOCK)
    if not lock.acquire():
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} {job}: skipped — another FLOKTRON run is working\n")
        return
    base = os.path.join(DATA, "floktron_base.xlsx")
    for _ in range(10):
        if not excel_has_open(base):
            break
        time.sleep(60)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"\n=== {datetime.datetime.now():%Y-%m-%d %H:%M} {job}\n")
            f.flush()
            if job == "morning":        # 1.1.8: records still plain on disk are encrypted (checked; nothing to do → no line)
                try:
                    import at_rest
                    import channels as C
                    at_rest.start(C.load_cfg())
                except Exception as e:  # noqa: BLE001 — never stops the run
                    f.write(f"at_rest: {type(e).__name__}\n")
            if job in MAIL_JOBS:        # 0.99.11: Proton Mail Bridge closed → start it once, tell the manager once
                try:
                    import bridge_watch
                    import channels as C
                    bridge_watch.check(C.load_cfg(), DATA, send=bridge_watch._send)
                except FileNotFoundError:
                    pass
                except Exception as e:  # noqa: BLE001 — never stops the run
                    f.write(f"bridge_watch: {str(e)[:120]}\n")
            r = logged([sys.executable, os.path.join(HERE, JOBS[job][0])] + JOBS[job][1:] + sys.argv[2:], f)
            f.write(f"--- exit {r.returncode}\n")
            if r.returncode:            # 0.64: blocked by protection? one plain «hint:» line (docs/ANTIVIRUS.md)
                f.flush()
                import neighbour
                neighbour.log_hint(LOG)
            if job == "collect":        # mail watch rides along every 30 minutes (does nothing while mail_watch.enabled is false)
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} mail\n")
                f.flush()
                m = logged([sys.executable, os.path.join(HERE, "mail_watch.py")], f, timeout=900)
                f.write(f"--- exit {m.returncode}\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} tidy\n")   # the manager's tasks: event happened → Done
                f.flush()
                t = logged([sys.executable, os.path.join(HERE, "tasks_tidy.py")], f, timeout=300)
                f.write(f"--- exit {t.returncode}\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} gateways\n")   # card payments → documents (nothing while gateways.enabled is false)
                f.flush()
                try:
                    g = logged([sys.executable, os.path.join(HERE, "gateways.py")], f, timeout=600)
                    f.write(f"--- exit {g.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- gateways: timeout\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} payment watch\n")   # payments worth a look (nothing while payment_watch.enabled is false)
                f.flush()
                try:
                    pw = logged([sys.executable, os.path.join(HERE, "payment_watch.py")], f, timeout=300)
                    f.write(f"--- exit {pw.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- payment watch: timeout\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} subscriptions\n")   # renewals → a quiet note (nothing while subscriptions.enabled is false)
                f.flush()
                try:
                    sb = logged([sys.executable, os.path.join(HERE, "subscriptions.py")], f, timeout=300)
                    f.write(f"--- exit {sb.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- subscriptions: timeout\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} meetings\n")   # online meeting links → dashboard (nothing while meetings.enabled is false)
                f.flush()
                try:
                    mm = logged([sys.executable, os.path.join(HERE, "meeting_links.py")], f, timeout=600)
                    f.write(f"--- exit {mm.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- meetings: timeout\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} site check\n")   # your own website up? (nothing while site_check.enabled is false)
                f.flush()
                try:
                    sc = logged([sys.executable, os.path.join(HERE, "site_check.py")], f, timeout=180)
                    f.write(f"--- exit {sc.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- site check: timeout\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} channels\n")   # e-mail channel: queued letters out, reply presses in (nothing while channels.enabled is false)
                f.flush()
                try:
                    ch = logged([sys.executable, os.path.join(HERE, "channels.py"), "flush"], f, timeout=300)
                    f.write(f"--- exit {ch.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- channels: timeout\n")
            if job == "morning":        # new FLOKTRON version? once a day; offline or off = nothing happens
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} update\n")
                f.flush()
                try:
                    u = logged([sys.executable, os.path.join(HERE, "update_check.py")], f, timeout=120)
                    f.write(f"--- exit {u.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- update: timeout\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} restore point\n")   # 0.76: a copy of the settings once a day (scripts/restore_point.py)
                f.flush()
                try:
                    rp = logged([sys.executable, os.path.join(HERE, "restore_point.py"), "make", "--why", "daily"], f, timeout=120)
                    f.write(f"--- exit {rp.returncode}\n")
                except subprocess.TimeoutExpired:
                    f.write("--- restore point: timeout\n")
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} health\n")   # 0.75: the program checks itself once a day; a finding never fails the run
                f.flush()
                try:
                    logged([sys.executable, os.path.join(HERE, "health.py"), "--notify"], f, timeout=120)
                    f.write("--- exit 0\n")
                except subprocess.TimeoutExpired:
                    f.write("--- health: timeout\n")
            if job in ("morning", "evening"):   # 0.77: your own add-ons that the manager switched on (scripts/addons.py); an error there never fails the run
                f.write(f"=== {datetime.datetime.now():%Y-%m-%d %H:%M} add-ons\n")
                f.flush()
                try:
                    logged([sys.executable, os.path.join(HERE, "addons.py"), "run", job], f, timeout=1800)
                    f.write("--- exit 0\n")
                except subprocess.TimeoutExpired:
                    f.write("--- add-ons: timeout\n")
            if job != "dashboard":      # the one-page overview follows every run; a failure here never fails the job
                subprocess.run([sys.executable, os.path.join(HERE, "dashboard.py")], cwd=ROOT,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
    finally:
        lock.release()


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    main()
