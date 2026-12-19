# -*- coding: utf-8 -*-
"""FLOKTRON · health.py — the daily check of the program itself, in a few lines.

    core      are the files of the program the files of the release?        (scripts/core_guard.py)
    runs      did the last runs end without an error?                       (data/run.log)
    gate      is the journal of confirmed actions whole?                    (scripts/action_gate.py)
    disk      is there room left where the data lives?
    backup    when did the last backup check pass?                          (scripts/backup_guard.py, if you use it)
    place     is the data folder inside a folder a cloud app syncs?         (0.99.33, a line only when it is)
    signals   how many people of the team chat get no signal on the phone?  (0.99.33, a line only when the chat is on)
    copy      did every section with data get into the last weekly copy?   (0.99.33, scripts/backup_map.py)

The morning run calls it once a day (`scripts/run.py morning`). The result goes to data/health.json — the dashboard
shows it in «🩺 Systems» — and, when the Telegram bot is on, the manager gets ONE short line in the morning:

    🩺 FLOKTRON 0.75.0 · core ✓ · runs ✓ · actions ✓ · disk ✓

That line is on the phone, outside this computer. If it stops coming, or says «!», look at the dashboard.
0.99.51: the line ends with the time of the next check («next 08.12 07:40»), so a missing line is noticed: no line by
then — the computer slept, was off, or macOS stopped the background run. The «runs» row also reads data/launchd.log:
macOS refusing a background run («Operation not permitted») is a warning, not silence.
Only technical facts: no names, no texts, no addresses. Nothing is sent to the FLOKTRON project.

Usage:
    python3 scripts/health.py              # print the check
    python3 scripts/health.py --notify     # also the one line to the manager (once a day)
    python3 scripts/health.py --json

Settings: config.yaml → health: {telegram: true}   # false = no morning line; the dashboard still shows the check
No AI. Standard library only.
"""
import argparse
import datetime
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

FILE = "health.json"
RUN_QUIET_H = 48               # no run for this long → a warning
RUN_DAYS = 3                   # failures are counted over these days
DISK_MIN_GB = 1.0
BACKUP_DAYS = 14

T = {
    "en": dict(at_rest="data on disk", copy="copy", copy_ok="every section with data is in the last copy", copy_bad="not in the last copy: {what}", fix_copy="python3 scripts/move.py map", place="place", signals="signals", place_bad="the data folder is in {c}: the cloud app syncs tables and journals while they are written", fix_place="docs/STORAGE.md", sig_ok="all {m} people of the team chat get a signal on the phone", sig_bad="{n} of {m} people of the team chat get no signal on the phone (no notifications, no «Call in Telegram»)", fix_sig="docs/TEAM.md — «Handing over a phone»", core="core", runs="runs", gate="actions", rights="rights", lock="lockdown", fix_rights="python3 scripts/rights_guard.py", disk="disk", backup="backup",
               runs_ok="last run {when}, no errors in {d} days", runs_bad="{n} run(s) ended with an error in {d} days (last: {job} {when})",
               runs_quiet="no run for {h} hours — is the schedule on?", runs_blocked="macOS stopped a background run ({when}): the folder is in a protected place", fix_blocked="docs/ANTIVIRUS.md — «Where the folder lives»", next="next", runs_none="no run yet",
               gate_ok="journal of confirmed actions is whole", gate_bad="journal of confirmed actions: {msg}",
               disk_ok="{gb} GB free", disk_bad="only {gb} GB free where the data lives",
               backup_ok="last check passed {d} day(s) ago", backup_old="last backup check passed {d} days ago",
               fix_core="python3 scripts/core_guard.py", fix_runs="data/run.log", fix_gate="python3 scripts/action_gate.py --check",
               fix_disk="free some space", fix_backup="docs/RANSOMWARE.md",
               self="Health check", stale="the daily check of the program did not run for {d} days — is the morning run on?", never="the daily check of the program has not run yet", fix_self="python3 scripts/health.py"),
    "ru": dict(at_rest="данные на диске", copy="копия", copy_ok="все разделы с данными есть в последней копии", copy_bad="нет в последней копии: {what}", fix_copy="python3 scripts/move.py map", place="место", signals="сигналы", place_bad="папка данных лежит в {c}: облако синхронизирует таблицы и журналы, пока они пишутся", fix_place="docs/STORAGE.md", sig_ok="все {m} участников чата команды получают сигнал на телефон", sig_bad="{n} из {m} участников чата команды не получают сигнала на телефон (нет уведомлений и «Зова в Telegram»)", fix_sig="docs/TEAM.md — «Выдача телефона»", core="ядро", runs="прогоны", gate="действия", rights="права", lock="блокировка", fix_rights="python3 scripts/rights_guard.py", disk="диск", backup="копия",
               runs_ok="последний прогон {when}, без ошибок за {d} дн.", runs_bad="прогонов с ошибкой за {d} дн.: {n} (последний: {job} {when})",
               runs_quiet="прогонов нет {h} ч. — расписание включено?", runs_blocked="macOS остановила фоновый прогон ({when}): папка лежит в защищённом месте", fix_blocked="docs/ANTIVIRUS.md — «Where the folder lives»", next="следующая", runs_none="прогонов ещё не было",
               gate_ok="журнал подтверждённых действий цел", gate_bad="журнал подтверждённых действий: {msg}",
               disk_ok="свободно {gb} ГБ", disk_bad="свободно только {gb} ГБ там, где лежат данные",
               backup_ok="последняя проверка прошла {d} дн. назад", backup_old="последняя проверка копии прошла {d} дн. назад",
               fix_core="python3 scripts/core_guard.py", fix_runs="data/run.log", fix_gate="python3 scripts/action_gate.py --check",
               fix_disk="освободите место", fix_backup="docs/RANSOMWARE.md",
               self="Проверка здоровья", stale="ежедневная проверка программы не запускалась {d} дн. — утренний прогон включён?", never="ежедневная проверка программы ещё не запускалась", fix_self="python3 scripts/health.py"),
    "lv": dict(at_rest="dati diskā", copy="kopija", copy_ok="visas sadaļas ar datiem ir pēdējā kopijā", copy_bad="nav pēdējā kopijā: {what}", fix_copy="python3 scripts/move.py map", place="vieta", signals="signāli", place_bad="datu mape atrodas {c}: mākonis sinhronizē tabulas un žurnālus, kamēr tie tiek rakstīti", fix_place="docs/STORAGE.md", sig_ok="visi {m} komandas tērzēšanas dalībnieki saņem signālu tālrunī", sig_bad="{n} no {m} komandas tērzēšanas dalībniekiem nesaņem signālu tālrunī (nav paziņojumu, nav «Saukt Telegram»)", fix_sig="docs/TEAM.md — «Tālruņa izsniegšana»", core="kodols", runs="palaišanas", gate="darbības", rights="tiesības", lock="bloķēšana", fix_rights="python3 scripts/rights_guard.py", disk="disks", backup="kopija",
               runs_ok="pēdējā palaišana {when}, bez kļūdām {d} dienās", runs_bad="palaišanas ar kļūdu {d} dienās: {n} (pēdējā: {job} {when})",
               runs_quiet="nav palaišanu {h} st. — vai grafiks ir ieslēgts?", runs_blocked="macOS apturēja fona palaišanu ({when}): mape atrodas aizsargātā vietā", fix_blocked="docs/ANTIVIRUS.md — «Where the folder lives»", next="nākamā", runs_none="palaišanu vēl nav bijis",
               gate_ok="apstiprināto darbību žurnāls ir vesels", gate_bad="apstiprināto darbību žurnāls: {msg}",
               disk_ok="brīvi {gb} GB", disk_bad="brīvi tikai {gb} GB tur, kur glabājas dati",
               backup_ok="pēdējā pārbaude izdevās pirms {d} d.", backup_old="pēdējā kopijas pārbaude izdevās pirms {d} dienām",
               fix_core="python3 scripts/core_guard.py", fix_runs="data/run.log", fix_gate="python3 scripts/action_gate.py --check",
               fix_disk="atbrīvojiet vietu", fix_backup="docs/RANSOMWARE.md",
               self="Veselības pārbaude", stale="programmas ikdienas pārbaude nav palaista {d} dienas — vai rīta palaišana ir ieslēgta?", never="programmas ikdienas pārbaude vēl nav palaista", fix_self="python3 scripts/health.py"),
}


def lang_of(cfg):
    lang = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return lang if lang in T else "en"


def row(key, st, note, fix=""):
    return dict(key=key, st=st, note=note, fix=fix if st not in ("ok", "idle") else "")


def check_core(cfg, data, t, online=True, root=ROOT):
    import core_guard
    try:
        out = core_guard.status(cfg, data, root=root, online=online)
    except Exception as e:  # noqa: BLE001 — a broken guard is a finding, not a crash
        return row("core", "bad", f"core guard did not answer ({type(e).__name__})", t["fix_core"])
    r = row("core", out["st"], out["text"], t["fix_core"])
    r["files"] = out.get("files", [])[:20]
    return r


def blocked_run(data, since):
    """0.99.51: macOS refused a background run (launchd could not start Python on run.py): the refusal is only in
    data/launchd.log — run.log stays silent. → the time of the refusal («dd.mm HH:MM») or ""."""
    import neighbour
    p = os.path.join(data, "launchd.log")
    try:
        at = datetime.datetime.fromtimestamp(os.path.getmtime(p))
        if at < since:
            return ""
        with open(p, encoding="utf-8", errors="replace") as f:
            tail = f.readlines()[-20:]
    except OSError:
        return ""
    return f"{at:%d.%m %H:%M}" if any(neighbour.blocked_hint(ln, "Darwin") for ln in tail) else ""


def check_runs(data, t, now):
    import run_stats
    try:
        with open(os.path.join(data, "run.log"), encoding="utf-8", errors="replace") as f:
            runs, _ = run_stats.parse(f)
    except OSError:
        runs = []
    if not runs:
        b = blocked_run(data, now - datetime.timedelta(days=RUN_DAYS))
        return row("runs", "warn", t["runs_blocked"].format(when=b), t["fix_blocked"]) if b else row("runs", "idle", t["runs_none"])
    last = max(runs, key=lambda r: r["when"])
    b = blocked_run(data, last["when"])
    if b:
        return row("runs", "warn", t["runs_blocked"].format(when=b), t["fix_blocked"])
    hours = int((now - last["when"]).total_seconds() // 3600)
    if hours >= RUN_QUIET_H:
        return row("runs", "warn", t["runs_quiet"].format(h=hours), t["fix_runs"])
    since = now - datetime.timedelta(days=RUN_DAYS)
    bad = [r for r in runs if r["when"] >= since and r["result"] == "failed"]
    if bad:
        b = max(bad, key=lambda r: r["when"])
        return row("runs", "warn", t["runs_bad"].format(n=len(bad), d=RUN_DAYS, job=b["job"], when=f"{b['when']:%d.%m %H:%M}"), t["fix_runs"])
    return row("runs", "ok", t["runs_ok"].format(when=f"{last['when']:%d.%m %H:%M}", d=RUN_DAYS))


def check_gate(cfg, data, t):
    import action_gate
    log = action_gate._paths(cfg, data)[1]
    if not os.path.exists(log):
        return None                                   # nothing was ever asked — no line
    try:
        from mail import send as S
        ok, msg = S.verify_journal(log)
    except Exception as e:  # noqa: BLE001
        ok, msg = False, type(e).__name__
    return row("gate", "ok", t["gate_ok"]) if ok else row("gate", "bad", t["gate_bad"].format(msg=str(msg)[:80]), t["fix_gate"])


def check_rights(cfg, data):
    """0.91: team.json and debuggers.json against their last seal, and the chain of data/rights_journal.jsonl."""
    import rights_guard
    try:
        out = rights_guard.status(data, lang_of(cfg))
    except Exception as e:  # noqa: BLE001 — a broken guard is a finding, not a crash
        return row("rights", "bad", f"rights guard did not answer ({type(e).__name__})", T[lang_of(cfg)]["fix_rights"])
    if out["st"] == "idle":
        return None                                   # no team on the desk, no debuggers — no line
    return row("rights", out["st"], out["text"], T[lang_of(cfg)]["fix_rights"])


def check_lock(cfg, data):
    """0.99.26: scripts/lockdown.py is on — said on the dashboard until it is taken off on this computer."""
    try:
        import lockdown
        st = lockdown.state(data)
    except Exception:  # noqa: BLE001
        return None
    if not st:
        return None
    return row("lock", "bad", lockdown.T[lockdown._lang(cfg)]["on"].format(at=st.get("at", "?")).split("\n")[0], "python3 scripts/lockdown.py off")


def check_disk(data, t, usage=shutil.disk_usage):
    try:
        gb = usage(data if os.path.isdir(data) else ROOT).free / 1e9
    except OSError:
        return None
    return row("disk", "ok", t["disk_ok"].format(gb=f"{gb:.0f}")) if gb >= DISK_MIN_GB \
        else row("disk", "warn", t["disk_bad"].format(gb=f"{gb:.1f}"), t["fix_disk"])


def check_backup(data, t, today):
    try:
        with open(os.path.join(data, "backup_guard.json"), encoding="utf-8") as f:
            at = str(((json.load(f) or {}).get("healthy") or {}).get("at") or "")[:10]
        days = (today - datetime.date.fromisoformat(at)).days
    except (OSError, ValueError, AttributeError):
        return None                                   # the backup guard is not in use — no line
    return row("backup", "ok", t["backup_ok"].format(d=days)) if days < BACKUP_DAYS \
        else row("backup", "warn", t["backup_old"].format(d=days), t["fix_backup"])


def check_at_rest(cfg):
    """1.1.8: a line only when records on disk are NOT encrypted here, or the data key is not found (scripts/at_rest.py)."""
    try:
        import at_rest
        note = at_rest.health(cfg, lang_of(cfg))
        return row("at_rest", "bad" if at_rest.state() == "lost" else "warn", note, "docs/DATA_AT_REST.md") if note else None
    except Exception:  # noqa: BLE001 — the check never breaks the morning line
        return None


def check_place(cfg, data, t, root=ROOT):
    """0.99.33: the data folder inside a folder that a cloud app syncs → a warning (no line when it is on this disk)."""
    import neighbour
    c = neighbour.cloud_place(data) or neighbour.cloud_place(root)
    return row("place", "warn", t["place_bad"].format(c=c), t["fix_place"]) if c else None


def check_copy(cfg, data, t, root=ROOT):
    """0.99.33: a section that has files, is on, and was not in the last weekly copy — or an unknown folder in ~/.floktron."""
    try:
        import backup_map
        g = backup_map.gaps(cfg, root, data)
    except Exception:  # noqa: BLE001 — the map is a hint, never a crash
        return None
    if g is None:
        return None                                   # no copy made here yet — the «backup» line speaks for that
    if not g:
        return row("copy", "ok", t["copy_ok"])
    names = backup_map.NAMES[lang_of(cfg)]
    return row("copy", "warn", t["copy_bad"].format(what=", ".join(names.get(k, k) for k in g)[:200]), t["fix_copy"])


def check_signals(cfg, t):
    """0.99.33: people of the team chat without any signal on the phone. Counts only — the names are on the person's page."""
    try:
        import team_chat
        got = team_chat.without_signal(cfg)
    except Exception:  # noqa: BLE001 — the count is a hint, never a crash
        return None
    if not got:
        return None
    n, m = got
    return row("signals", "warn", t["sig_bad"].format(n=n, m=m), t["fix_sig"]) if n else row("signals", "ok", t["sig_ok"].format(m=m))


def collect(cfg=None, data=None, now=None, online=True, root=ROOT):
    import action_gate
    import update_check
    cfg = cfg or {}
    data = action_gate._data(cfg, data)
    now = now or datetime.datetime.now()
    t = T[lang_of(cfg)]
    rows = [r for r in (check_core(cfg, data, t, online, root), check_runs(data, t, now), check_gate(cfg, data, t), check_rights(cfg, data), check_lock(cfg, data),
                        check_disk(data, t), check_backup(data, t, now.date()), check_place(cfg, data, t, root),
                        check_copy(cfg, data, t, root), check_signals(cfg, t), check_at_rest(cfg)) if r]
    for r in rows:
        r["name"] = t[r["key"]]
    ver = update_check.local_version(root) or "?"
    nxt = next_check(cfg, now)
    return dict(at=now.strftime("%Y-%m-%d %H:%M"), version=ver, rows=rows, next=nxt,
                line=line(ver, rows) + (f" · {t['next']} {nxt}" if nxt else ""))


def next_check(cfg, now):
    """0.99.51: when the next morning check runs (config.yaml → schedule.morning, working days; 07:40 by default) →
    «dd.mm HH:MM», or "" when the morning run is switched off. A missing line is then visible on the phone."""
    m = ((cfg or {}).get("schedule") or {}).get("morning", "07:40")
    try:
        h, mi = (int(x) for x in str(m).split(":"))
    except (ValueError, TypeError):
        return ""
    d = now.date() + datetime.timedelta(days=0 if (now.hour, now.minute) < (h, mi) else 1)
    while d.weekday() >= 5:                            # the morning run is on working days
        d += datetime.timedelta(days=1)
    return f"{d:%d.%m} {h:02d}:{mi:02d}"


def line(ver, rows):
    """The one line for the phone: names and marks only — the details stay on the dashboard."""
    mark = {"ok": "✓", "idle": "–", "warn": "!", "bad": "‼"}
    return f"🩺 FLOKTRON {ver} · " + " · ".join(f"{r['name']} {mark[r['st']]}" for r in rows)


def text(h):
    icon = {"ok": "✅", "idle": "⏸", "warn": "⚠️", "bad": "⛔"}
    out = [f"FLOKTRON {h['version']} · {h['at']}"]
    for r in h["rows"]:
        out.append(f"{icon[r['st']]} {r['name']}: {r['note']}" + (f"  → {r['fix']}" if r["fix"] else ""))
    return "\n".join(out)


def load(data):
    try:
        with open(os.path.join(data, FILE), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data, h):
    import action_gate
    action_gate._save(os.path.join(data, FILE), h)


def run(cfg=None, data=None, notify=False, now=None, online=True, send=None, root=ROOT):
    """One check: write data/health.json; with notify — the one line to the manager, once a day."""
    import action_gate
    cfg = cfg or {}
    data = action_gate._data(cfg, data)
    now = now or datetime.datetime.now()
    prev = load(data)
    h = collect(cfg, data, now, online, root)
    h["notified"] = prev.get("notified", "")
    today = now.strftime("%Y-%m-%d")
    tg = cfg.get("telegram") or {}
    want = notify and tg.get("enabled") and (cfg.get("health") or {}).get("telegram", True) is not False
    if want and h["notified"] != today:
        if send is None:
            import page_guard
            send = page_guard.notify
        if not send(cfg, h["line"]):
            h["notified"] = today
    save(data, h)
    return h


def for_dashboard(cfg, data, today):
    """What the dashboard shows without checking anything itself: the rows of the last check for «🩺 Systems» and,
    when the core differs, one line for the top. A check that did not run is said, not hidden.
    → ([{name, st, note, fix}], core line or None)"""
    t = T[lang_of(cfg)]
    h = load(data)
    if not h.get("rows"):
        return [], None
    try:
        days = (today - datetime.date.fromisoformat(str(h.get("at", ""))[:10])).days
    except ValueError:
        days = 0
    rows = [dict(name=str(r.get("name", "")), st=r.get("st") if r.get("st") in ("ok", "idle", "warn", "bad") else "warn",
                 note=str(r.get("note", "")), fix=str(r.get("fix", ""))) for r in h["rows"] if isinstance(r, dict)]
    if days >= 2:
        rows.insert(0, dict(name=t["self"], st="warn", note=t["stale"].format(d=days), fix=t["fix_self"]))
    core = next((r for r in h["rows"] if isinstance(r, dict) and r.get("key") == "core" and r.get("st") in ("warn", "bad")), None)
    return rows, (dict(st=core["st"], text=str(core.get("note", "")), how=t["fix_core"]) if core else None)


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON · the daily check of the program itself")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=None)
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    import core_guard
    h = run(core_guard.load_cfg(a.config), a.data, notify=a.notify, online=not a.offline)
    print(json.dumps(h, ensure_ascii=False, indent=1) if a.json else text(h))
    return 0 if all(r["st"] in ("ok", "idle") for r in h["rows"]) else 1


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
