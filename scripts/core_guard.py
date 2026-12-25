# -*- coding: utf-8 -*-
"""FLOKTRON · core_guard.py — are the files of the program here the files of the release?

A company's own AI assistant can be asked to «improve» FLOKTRON and change a file of the program without anyone
noticing — until a chain stops working. This script compares the core (scripts/, prompts/, agents/, templates/ and
the rule files in the root) with the list of the release, `core.sha256`, and says what differs:

  changed   a file of the release with other content
  missing   a file of the release that is not here
  extra     a file in a core folder that the release does not have

It reads only. It changes nothing in the program, restores nothing and sends nothing about your company.

Three levels of change (AGENTS.md → «Three levels of change»):
  1  settings — config.yaml, the desk, the bot: yours to change
  2  your own scripts — the folder my_addons/, never inside scripts/
  3  the core — changes only with an update of FLOKTRON (docs/UPDATES.md)

The guard is guarded too:
  - the list is part of the release, and once a day its fingerprint is compared with the same file of that release
    on GitHub (one HTTPS request to raw.githubusercontent.com, nothing about you is sent; `updates.check: false`
    switches it off together with the release check). Offline → said, not hidden;
  - this file is in the list — a changed guard shows up as a changed core file;
  - «keep these changes» and «switch the guard off» wait for the manager's «yes» on the phone
    (scripts/action_gate.py); the answer is one line of data/actions_gate.jsonl;
  - `core_guard: {enabled: false}` in config.yaml alone does not switch it off — without that «yes» the guard goes on
    and says so. While it is off, the dashboard says «off since …» every day.

Limit: all of this lives in a folder on your computer. Whoever has the rights of your user account there — you, or
a program you gave full access — can change any file in it, this one too. The guard reports what it sees; it does
not make a change impossible.

Usage:
    python3 scripts/core_guard.py              # the report (exit 1 when something differs)
    python3 scripts/core_guard.py --json       # the same as JSON
    python3 scripts/core_guard.py --keep       # «these changes are mine» — asks the manager, then stays quiet about
                                               #   exactly these files with exactly this content
    python3 scripts/core_guard.py --off        # switch the guard off — asks the manager
    python3 scripts/core_guard.py --on         # back on
    python3 scripts/core_guard.py --build      # maintainers: write core.sha256 before a release

No AI. Standard library only.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MANIFEST = "core.sha256"
CORE_DIRS = ("scripts", "prompts", "agents", "templates")
CORE_FILES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "SECURITY.md", "requirements.txt", "requirements-lock.txt")
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
STALE_DAYS = 7
SHOW = 8                       # file names in one message

T = {
    "en": dict(ok="core files match release {ver} ({n} files)", diff="core differs from release {ver}: {what}",
               changed="{n} changed", missing="{n} missing", extra="{n} not from the release", kept="{n} kept as yours", kept_no="«kept as yours» is written in the file, but the manager did not confirm it — reported again",
               nolist="the list of the release (core.sha256) is missing — the core cannot be compared",
               badlist="the list here is NOT the list of release {ver} on GitHub — do not trust this copy until it is updated",
               stale="the list was not compared with GitHub for {d} days", never="the list was not compared with GitHub yet",
               off="the core guard is off since {d}", unconfirmed="config.yaml says «core_guard off», but the manager did not confirm it — the guard goes on",
               how="Show: python3 scripts/core_guard.py · your own script belongs in my_addons/ · back to the release: docs/CORE_GUARD.md",
               keep_q="Keep {n} changed core file(s) as they are: {files}", off_q="Switch the core guard off on this computer",
               kept_done="✅ Kept: the guard stays quiet about these {n} file(s) until one of them changes again.",
               nothing="Nothing differs — nothing to keep.", off_done="⚠️ The core guard is off. `--on` switches it back on.",
               on_done="✅ The core guard is on.", name="Core of the program"),
    "ru": dict(ok="файлы ядра совпадают с релизом {ver} ({n} файлов)", diff="ядро отличается от релиза {ver}: {what}",
               changed="изменено {n}", missing="нет {n}", extra="не из релиза {n}", kept="оставлено как своё {n}", kept_no="в файле записано «оставлено как своё», но управляющий это не подтвердил — показано снова",
               nolist="нет списка релиза (core.sha256) — ядро не с чем сверить",
               badlist="список здесь НЕ совпадает со списком релиза {ver} на GitHub — не доверяйте этой копии до обновления",
               stale="список не сверялся с GitHub {d} дн.", never="список ещё не сверялся с GitHub",
               off="сторож ядра выключен с {d}", unconfirmed="в config.yaml сторож выключен, но управляющий это не подтвердил — сторож работает",
               how="Показать: python3 scripts/core_guard.py · свой скрипт кладут в my_addons/ · вернуть как в релизе: docs/CORE_GUARD.md",
               keep_q="Оставить изменённые файлы ядра как есть ({n}): {files}", off_q="Выключить сторож ядра на этом компьютере",
               kept_done="✅ Оставлено: об этих файлах ({n}) предупреждений не будет, пока один из них не изменится снова.",
               nothing="Отличий нет — оставлять нечего.", off_done="⚠️ Сторож ядра выключен. Включить: `--on`.",
               on_done="✅ Сторож ядра включён.", name="Ядро программы"),
    "lv": dict(ok="kodola faili sakrīt ar laidienu {ver} ({n} faili)", diff="kodols atšķiras no laidiena {ver}: {what}",
               changed="mainīti {n}", missing="trūkst {n}", extra="nav no laidiena {n}", kept="atstāti kā savi {n}", kept_no="failā ierakstīts «atstāti kā savi», bet vadītājs to nav apstiprinājis — parādīts atkal",
               nolist="nav laidiena saraksta (core.sha256) — kodolu nav ar ko salīdzināt",
               badlist="saraksts šeit NESAKRĪT ar laidiena {ver} sarakstu GitHub — neuzticieties šai kopijai līdz atjaunināšanai",
               stale="saraksts nav salīdzināts ar GitHub {d} d.", never="saraksts vēl nav salīdzināts ar GitHub",
               off="kodola sargs izslēgts kopš {d}", unconfirmed="config.yaml sargs ir izslēgts, bet vadītājs to nav apstiprinājis — sargs strādā",
               how="Parādīt: python3 scripts/core_guard.py · savu skriptu liek mapē my_addons/ · atgriezt kā laidienā: docs/CORE_GUARD.md",
               keep_q="Atstāt mainītos kodola failus, kā ir ({n}): {files}", off_q="Izslēgt kodola sargu šajā datorā",
               kept_done="✅ Atstāts: par šiem failiem ({n}) sargs klusē, līdz kāds no tiem mainās atkal.",
               nothing="Atšķirību nav — nav ko atstāt.", off_done="⚠️ Kodola sargs ir izslēgts. Ieslēgt: `--on`.",
               on_done="✅ Kodola sargs ir ieslēgts.", name="Programmas kodols"),
}


def lang_of(cfg):
    lang = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return lang if lang in T else "en"


# ---------------------------------------------------------------- fingerprints
def file_sha(path):
    """SHA-256 of a file; in a text file CRLF counts as LF, so a Windows checkout gives the same fingerprint."""
    with open(path, "rb") as f:
        b = f.read()
    if b"\0" not in b[:8192]:
        b = b.replace(b"\r\n", b"\n")
    return hashlib.sha256(b).hexdigest()


def core_files(root=ROOT):
    """Every file of the core that is here → sorted relative paths with «/»."""
    out = [n for n in CORE_FILES if os.path.isfile(os.path.join(root, n))]
    for top in CORE_DIRS:
        for d, dirs, files in os.walk(os.path.join(root, top)):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for n in files:
                if n in SKIP_NAMES or n.endswith(".pyc"):
                    continue
                out.append(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/"))
    return sorted(out)


def manifest_text(root=ROOT):
    return "".join(f"{file_sha(os.path.join(root, p))}  {p}\n" for p in core_files(root))


def read_manifest(root=ROOT):
    """core.sha256 → ({path: sha}, fingerprint of the list itself) or (None, '')."""
    try:
        with open(os.path.join(root, MANIFEST), "rb") as f:
            raw = f.read().replace(b"\r\n", b"\n")
    except OSError:
        return None, ""
    want = {}
    for line in raw.decode("utf-8", "replace").splitlines():
        sha, _, path = line.partition("  ")
        if len(sha) == 64 and path:
            want[path] = sha
    return want, hashlib.sha256(raw).hexdigest()


def scan(root=ROOT):
    """→ dict(listed, changed{path: sha now}, missing[], extra{path: sha now}, list_sha) — or listed=None without a list."""
    want, list_sha = read_manifest(root)
    if want is None:
        return dict(listed=None, changed={}, missing=[], extra={}, list_sha="")
    have = core_files(root)
    changed, extra = {}, {}
    for p in have:
        sha = file_sha(os.path.join(root, p))
        if p not in want:
            extra[p] = sha
        elif want[p] != sha:
            changed[p] = sha
    return dict(listed=len(want), changed=changed, missing=sorted(set(want) - set(have)), extra=extra, list_sha=list_sha)


# ---------------------------------------------------------------- state (data/core_guard.json)
def _data(cfg, data=None):
    import action_gate
    return action_gate._data(cfg, data)


def state_path(cfg, data=None):
    return os.path.join(_data(cfg, data), "core_guard.json")


def load_state(cfg, data=None):
    import action_gate
    return action_gate._load(state_path(cfg, data))


def save_state(cfg, st, data=None):
    import action_gate
    action_gate._save(state_path(cfg, data), st)


def _allowed(cfg, kind, args, data=None):
    """Is there a line «allowed — done» for exactly this action in the journal of the gate?"""
    import action_gate
    fp = action_gate.fingerprint(kind, args)
    log = action_gate._paths(cfg, data)[1]
    try:
        with open(log, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("fp") == fp and str(r.get("result", "")).startswith("allowed"):
                    return True
    except OSError:
        pass
    return False


def _pairs(files):
    """{path: sha} → the arguments of «core-keep»: exactly these files with exactly this content."""
    return [[p, files[p]] for p in sorted(files)]


def has_channel(cfg):
    import action_gate
    return action_gate.mode(cfg) != "off" and bool(action_gate.channel(cfg))


def is_off(cfg, st, data=None):
    """Off only when it was switched off with --off — and, where there is a channel to the manager now, only with
    the manager's «yes» for exactly that day in the journal of the gate."""
    off = st.get("off") or {}
    if not off.get("since"):
        return False
    return (not has_channel(cfg)) or _allowed(cfg, "core-guard-off", [off.get("since")], data)


# ---------------------------------------------------------------- the list on GitHub
def fetch_list_sha(ver, timeout=15):
    """The one network request of the guard lives in update_check.py, next to the release check."""
    import update_check
    return hashlib.sha256(update_check.fetch_core_list(ver, timeout).replace(b"\r\n", b"\n")).hexdigest()


def online_check(st, ver, list_sha, today, fetch=fetch_list_sha):
    """Once a day: is core.sha256 here the one of release `ver` on GitHub? Writes st['online']; offline changes nothing."""
    on = st.get("online") or {}
    if on.get("checked") == today and on.get("ver") == ver and on.get("list_sha") == list_sha:
        return on
    try:
        remote = fetch(ver)
    except Exception as e:  # noqa: BLE001 — offline, GitHub down: never fails a run
        st["online"] = dict(on, error=type(e).__name__)
        return st["online"]
    st["online"] = dict(checked=today, ver=ver, list_sha=list_sha, same=(remote == list_sha))
    return st["online"]


# ---------------------------------------------------------------- the report
def status(cfg=None, data=None, root=ROOT, today=None, online=True, fetch=fetch_list_sha, save=True):
    """One check → dict(st: ok|warn|bad|idle, text, files, version, ...). Also kept in data/core_guard.json → last."""
    import update_check
    cfg = cfg or {}
    t = T[lang_of(cfg)]
    today = today or datetime.date.today().isoformat()
    ver = update_check.local_version(root) or "?"
    st = load_state(cfg, data)
    want_off = ((cfg.get("core_guard") or {}).get("enabled", True) is False)
    notes, soft = [], False
    if is_off(cfg, st, data):
        out = dict(st="idle", text=t["off"].format(d=st["off"]["since"]), files=[], version=ver, off=True)
        if save:
            st["last"] = dict(out, at=today)
            save_state(cfg, st, data)
        return out
    if want_off or (st.get("off") or {}).get("since"):
        notes.append(t["unconfirmed"])
        soft = True
    s = scan(root)
    if s["listed"] is None:
        out = dict(st="bad", text=t["nolist"], files=[], version=ver)
    else:
        kept = st.get("kept") or {}
        if kept and has_channel(cfg) and not _allowed(cfg, "core-keep", _pairs(kept), data):
            kept = {}                                  # written into the file without the manager's «yes» — not kept
            notes.append(t["kept_no"])
            soft = True
        now = dict(s["changed"], **s["extra"])
        mine = {p for p, sha in now.items() if kept.get(p) == sha}
        changed = sorted(p for p in s["changed"] if p not in mine)
        extra = sorted(p for p in s["extra"] if p not in mine)
        parts = ([t["changed"].format(n=len(changed))] if changed else []) + \
                ([t["missing"].format(n=len(s["missing"]))] if s["missing"] else []) + \
                ([t["extra"].format(n=len(extra))] if extra else [])
        files = changed + s["missing"] + extra
        if parts:
            out = dict(st="warn", text=t["diff"].format(ver=ver, what=", ".join(parts)), files=files, version=ver)
        else:
            out = dict(st="ok", text=t["ok"].format(ver=ver, n=s["listed"]), files=[], version=ver)
        if mine:
            notes.append(t["kept"].format(n=len(mine)))
        out.update(changed=changed, missing=s["missing"], extra=extra, kept=sorted(mine))
        if online and (cfg.get("updates") or {}).get("check", True) is not False:
            on = online_check(st, ver, s["list_sha"], today, fetch)
            if on.get("same") is False and on.get("list_sha") == s["list_sha"]:
                out.update(st="bad", text=t["badlist"].format(ver=ver))
            elif on.get("checked"):
                try:
                    days = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(on["checked"])).days
                except ValueError:
                    days = 0
                if days >= STALE_DAYS:
                    notes.append(t["stale"].format(d=days))
                    soft = True
            else:
                notes.append(t["never"])
    if notes:
        out["text"] += " · " + " · ".join(notes)
        if out["st"] == "ok" and soft:
            out["st"] = "warn"
    if save:
        st["last"] = dict(out, at=today)
        save_state(cfg, st, data)
    return out


def report(out, cfg=None):
    t = T[lang_of(cfg)]
    icon = {"ok": "✅", "warn": "⚠️", "bad": "⛔", "idle": "⏸"}[out["st"]]
    lines = [f"{icon} {out['text']}"]
    for p in out.get("files", [])[:40]:
        tag = "changed" if p in out.get("changed", []) else "missing" if p in out.get("missing", []) else "extra"
        lines.append(f"   {tag:8} {p}")
    if out["st"] in ("warn", "bad"):
        lines.append(t["how"])
    return "\n".join(lines)


# ---------------------------------------------------------------- the manager decides
def keep(cfg, data=None, root=ROOT, out=print, ask=None):
    """«These changes are mine»: after the manager's «yes» the guard stays quiet about exactly these files with
    exactly this content. A file that changes again is reported again."""
    import action_gate
    t = T[lang_of(cfg)]
    s = scan(root)
    now = dict(s["changed"], **s["extra"])
    if not now:
        out(t["nothing"])
        return True
    args = _pairs(now)
    names = ", ".join(sorted(now)[:SHOW]) + (" …" if len(now) > SHOW else "")
    if not action_gate.confirm(cfg, "core-keep", t["keep_q"].format(n=len(now), files=names), args, data=data, out=out, ask=ask):
        return False
    st = load_state(cfg, data)
    st["kept"] = now
    st["kept_at"] = datetime.date.today().isoformat()
    save_state(cfg, st, data)
    out(t["kept_done"].format(n=len(now)))
    return True


def switch(cfg, on, data=None, out=print, ask=None, today=None):
    import action_gate
    t = T[lang_of(cfg)]
    st = load_state(cfg, data)
    if on:
        st.pop("off", None)
        save_state(cfg, st, data)
        out(t["on_done"])
        return True
    today = today or datetime.date.today().isoformat()
    if not action_gate.confirm(cfg, "core-guard-off", t["off_q"], [today], data=data, out=out, ask=ask):
        return False
    st["off"] = dict(since=today)
    save_state(cfg, st, data)
    if has_channel(cfg):
        try:
            action_gate._ask(cfg, "⚠️ FLOKTRON: " + t["off"].format(d=today), None)
        except Exception:  # noqa: BLE001 — the line on the dashboard still tells
            pass
    out(t["off_done"])
    return True


def load_cfg(path):
    if not path or not os.path.exists(path):
        return {}
    import yaml
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON · are the files of the program the files of the release?")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--offline", action="store_true", help="do not compare the list with GitHub")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--off", action="store_true")
    ap.add_argument("--on", action="store_true")
    ap.add_argument("--build", action="store_true", help="maintainers: write core.sha256")
    a = ap.parse_args(argv)
    if a.build:
        text = manifest_text(ROOT)
        with open(os.path.join(ROOT, MANIFEST), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"{MANIFEST} written: {text.count(chr(10))} files")
        return 0
    cfg = load_cfg(a.config)
    if a.keep:
        return 0 if keep(cfg, a.data) else 2
    if a.off or a.on:
        return 0 if switch(cfg, a.on, a.data) else 2
    out = status(cfg, a.data, online=not a.offline)
    print(json.dumps(out, ensure_ascii=False, indent=1) if a.json else report(out, cfg))
    return 0 if out["st"] in ("ok", "idle") else 1


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
