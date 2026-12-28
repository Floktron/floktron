# -*- coding: utf-8 -*-
"""FLOKTRON · addons.py — your own scripts as add-ons: declared, switched on by the manager, run next to the core.

Level 2 of «Three levels of change» (docs/CORE_GUARD.md): what only your company needs lives in my_addons/<name>/,
never inside scripts/. This script finds the add-ons, shows what each one declares, runs the ones the manager
switched on — after the morning or the evening run — and shows their state on the dashboard.

    my_addons/<name>/addon.yaml     the declaration (below)
    my_addons/<name>/run.py         the program — started as its own process:  python -I run.py
    data/addons/<name>/             the only place it is meant to write; card.json there becomes a card on the dashboard

addon.yaml:
    name: friday_report             # the folder name: a-z, 0-9, _
    title: Orders on Friday
    author: TEST Demo Dev
    version: "1.0"
    what: Counts open orders and writes one line for the dashboard
    reads: [base: Tasks]            # what it reads
    writes: [data/addons/friday_report]
    network: []                     # hosts it talks to; empty = none
    mail: false                     # true = it sends mail (only through scripts/mail/send.py)
    when: [morning]                 # morning | evening
    timeout: 120                    # seconds, up to 600

Rules of the runner:
  - an add-on runs only after `addons.py on <name>` — the declaration is shown, and the manager answers on the phone
    (scripts/action_gate.py). The «yes» is for exactly these files: when a file of the add-on changes, it stops
    running and waits for a new «yes»;
  - its own process, its own time limit; an error or a timeout never stops the run of FLOKTRON;
  - three failures in a row → switched off, said on the dashboard;
  - `addons.py try <name>` runs it once with FLOKTRON_DRY=1 before it is switched on.

The declaration is a declaration, not a fence. An add-on is a Python program with the rights of your user account:
technically it can read and write more than it declares. FLOKTRON shows what is declared, who switched it on and
when its files changed — it does not check what the code does. Switch on only what you or your programmer wrote
or read. FLOKTRON does not download add-ons and has no catalogue of them.

Usage:
    python3 scripts/addons.py                 # the list
    python3 scripts/addons.py show <name>     # the declaration
    python3 scripts/addons.py try <name>      # one trial run (FLOKTRON_DRY=1)
    python3 scripts/addons.py on <name>       # asks the manager
    python3 scripts/addons.py off <name>
    python3 scripts/addons.py run morning     # what scripts/run.py calls

No AI. Standard library + PyYAML.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import signal
import subprocess  # nosec B404 - starts only run.py of an add-on the manager switched on, as a list of arguments
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

DIR = "my_addons"
NAME_RX = re.compile(r"^[a-z][a-z0-9_]{1,29}$")
WHEN = ("morning", "evening")
MAX_FAILS = 3
MAX_TIMEOUT = 600
MAX_ADDONS = 30
OUT_KEEP = 64 * 1024             # of what an add-on prints, only the end is kept
CARD_LINES, CARD_LINKS, CARD_TEXT = 8, 4, 160

T = {
    "en": dict(title="Add-ons", none="No add-ons in my_addons/.", on="on", off="off", changed="files changed — waits for a new «yes»",
               failed="switched off after {n} failures in a row", bad="declaration: {err}", last_ok="last run {at}", last_bad="last run {at} — error",
               never="not run yet", q="Switch on the add-on «{name}» {ver} by {author}: {what} Reads: {reads}. Writes: {writes}. Network: {net}. Mail: {mail}.",
               none_w="nothing", yes="yes", no="no", on_done="✅ «{name}» is on — it runs with: {when}.", off_done="⏸ «{name}» is off.",
               no_such="⛔ No add-on «{name}» in my_addons/.", try_first="⛔ First a trial run of exactly these files: python3 scripts/addons.py try {name} — then on.", try_ok="✅ trial run ended without an error ({sec} s)", try_bad="⚠️ trial run ended with an error (exit {code})",
               timeout="time limit of {s} s", fix="python3 scripts/addons.py", shown="The declaration is not a fence: read the code of an add-on before you switch it on."),
    "ru": dict(title="Дополнения", none="В my_addons/ дополнений нет.", on="вкл", off="выкл", changed="файлы изменены — ждёт нового «да»",
               failed="выключено после {n} сбоев подряд", bad="описание: {err}", last_ok="последний запуск {at}", last_bad="последний запуск {at} — ошибка",
               never="ещё не запускалось", q="Включить дополнение «{name}» {ver}, автор {author}: {what} Читает: {reads}. Пишет: {writes}. Сеть: {net}. Почта: {mail}.",
               none_w="ничего", yes="да", no="нет", on_done="✅ «{name}» включено — запускается с: {when}.", off_done="⏸ «{name}» выключено.",
               no_such="⛔ В my_addons/ нет дополнения «{name}».", try_first="⛔ Сначала пробный запуск именно этих файлов: python3 scripts/addons.py try {name} — потом on.", try_ok="✅ пробный запуск прошёл без ошибки ({sec} с)", try_bad="⚠️ пробный запуск закончился ошибкой (код {code})",
               timeout="лимит времени {s} с", fix="python3 scripts/addons.py", shown="Описание — не ограждение: прочитайте код дополнения, прежде чем включать."),
    "lv": dict(title="Papildinājumi", none="Mapē my_addons/ papildinājumu nav.", on="iesl.", off="izsl.", changed="faili mainīti — gaida jaunu «jā»",
               failed="izslēgts pēc {n} kļūmēm pēc kārtas", bad="apraksts: {err}", last_ok="pēdējā palaišana {at}", last_bad="pēdējā palaišana {at} — kļūda",
               never="vēl nav palaists", q="Ieslēgt papildinājumu «{name}» {ver}, autors {author}: {what} Lasa: {reads}. Raksta: {writes}. Tīkls: {net}. Pasts: {mail}.",
               none_w="neko", yes="jā", no="nē", on_done="✅ «{name}» ir ieslēgts — tiek palaists ar: {when}.", off_done="⏸ «{name}» ir izslēgts.",
               no_such="⛔ Mapē my_addons/ nav papildinājuma «{name}».", try_first="⛔ Vispirms izmēģinājuma palaišana tieši šiem failiem: python3 scripts/addons.py try {name} — tad on.", try_ok="✅ izmēģinājuma palaišana bez kļūdas ({sec} s)", try_bad="⚠️ izmēģinājuma palaišana beidzās ar kļūdu (kods {code})",
               timeout="laika limits {s} s", fix="python3 scripts/addons.py", shown="Apraksts nav žogs: izlasiet papildinājuma kodu, pirms to ieslēdzat."),
}


def lang_of(cfg):
    lang = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return lang if lang in T else "en"


def _data(cfg=None, data=None):
    import action_gate
    return action_gate._data(cfg or {}, data)


def _txt(v, n=200):
    return re.sub(r"[\x00-\x1f\x7f]", " ", str(v if v is not None else "")).strip()[:n]


def _list(v, n=12):
    if v in (None, False, ""):
        return []
    if not isinstance(v, (list, tuple)):
        v = [v]
    out = []
    for x in v[:n]:
        if isinstance(x, dict):
            x = ", ".join(f"{k}: {val}" for k, val in x.items())
        out.append(_txt(x, 80))
    return [x for x in out if x]


# ---------------------------------------------------------------- what is there
def fingerprint(folder):
    """One fingerprint of every file of the add-on: a changed, added or removed file gives another one."""
    # __pycache__ is left out because Python is started so that it never reads it there (run_one); every other folder,
    # also venv and .git, counts: run.py can load code from any of them
    h = hashlib.sha256()
    for d, dirs, files in os.walk(folder):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for n in [x for x in dirs if os.path.islink(os.path.join(d, x))]:
            h.update(f"{os.path.relpath(os.path.join(d, n), folder).replace(os.sep, '/')}\0link\0{os.readlink(os.path.join(d, n))}\n".encode("utf-8", "replace"))
        for n in sorted(files):
            if n == ".DS_Store":
                continue
            p = os.path.join(d, n)
            try:
                if not os.path.isfile(p):         # a pipe or a device would never end
                    raise OSError(p)
                one = hashlib.sha256()
                with open(p, "rb") as f:
                    for block in iter(lambda: f.read(1 << 20), b""):
                        one.update(block)
                body = one.hexdigest()
            except OSError:
                body = "?"
            h.update(f"{os.path.relpath(p, folder).replace(os.sep, '/')}\0{body}\n".encode("utf-8", "replace"))
    return h.hexdigest()[:24]


def _link_out(folder):
    """A linked folder that leads outside the add-on: its files would change without the fingerprint seeing it."""
    home = os.path.realpath(folder)
    for d, dirs, _ in os.walk(folder):
        for n in dirs:
            p = os.path.join(d, n)
            if os.path.islink(p) and not os.path.realpath(p).startswith(home + os.sep):
                return os.path.relpath(p, folder)
    return ""


def declaration(folder, name):
    """addon.yaml → (dict, '') or (None, what is wrong)."""
    if not NAME_RX.match(name):
        return None, "the folder name must be a-z, 0-9, _"
    p = os.path.join(folder, "addon.yaml")
    try:
        import yaml
        with open(p, encoding="utf-8") as f:
            raw = yaml.safe_load(f.read(20000))
    except OSError:
        return None, "no addon.yaml"
    except Exception:  # noqa: BLE001 — a broken file is said, not raised
        return None, "addon.yaml cannot be read"
    if not isinstance(raw, dict):
        return None, "addon.yaml is not a list of fields"
    if str(raw.get("name", "")) != name:
        return None, "name in addon.yaml is not the folder name"
    if not os.path.isfile(os.path.join(folder, "run.py")) or os.path.islink(os.path.join(folder, "run.py")):
        return None, "no run.py"
    when = [w for w in _list(raw.get("when") or ["morning"]) if w in WHEN]
    if not when:
        return None, "when must be morning or evening"
    for key in ("what", "author"):
        if not _txt(raw.get(key)):
            return None, f"{key} is empty"
    try:
        timeout = max(5, min(MAX_TIMEOUT, int(raw.get("timeout", 120))))
    except (TypeError, ValueError):
        timeout = 120
    return dict(name=name, title=_txt(raw.get("title") or name, 60), author=_txt(raw.get("author"), 60), version=_txt(raw.get("version") or "?", 20),
                what=_txt(raw.get("what"), 200), reads=_list(raw.get("reads")), writes=_list(raw.get("writes")),
                network=_list(raw.get("network")), mail=raw.get("mail") is True, when=when, timeout=timeout), ""


def found(root=ROOT):
    """Every folder of my_addons/ → [dict(name, folder, decl or None, err, fp)]"""
    base = os.path.join(root, DIR)
    out = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return out
    for n in names[:MAX_ADDONS * 2]:
        folder = os.path.join(base, n)
        if n.startswith((".", "_")) or not os.path.isdir(folder) or os.path.islink(folder):
            continue
        decl, err = declaration(folder, n)
        out_link = _link_out(folder) if decl else ""
        if out_link:
            decl, err = None, f"{_txt(out_link, 60)} is a link to a folder outside the add-on"
        out.append(dict(name=n, folder=folder, decl=decl, err=err, fp=fingerprint(folder)))
    return out[:MAX_ADDONS]


# ---------------------------------------------------------------- state (data/addons.json)
def state_path(data):
    return os.path.join(data, "addons.json")


def load_state(data):
    import action_gate
    return action_gate._load(state_path(data))


def save_state(data, st):
    import action_gate
    action_gate._save(state_path(data), st)


def _confirmed(cfg, name, fp, data):
    """With a channel to the manager, «on» counts only with the manager's «Allow» for exactly this add-on and these files."""
    import core_guard
    return (not core_guard.has_channel(cfg, data)) or core_guard._allowed(cfg, "addon-on", [name, fp], data)


def state_of(cfg, a, st, data):
    """→ 'bad' | 'off' | 'failed' | 'changed' | 'on'"""
    s = st.get(a["name"]) or {}
    if not a["decl"]:
        return "bad"
    if s.get("off_why") == "fails":
        return "failed"
    if not s.get("on"):
        return "off"
    if s.get("fp") != a["fp"] or not _confirmed(cfg, a["name"], a["fp"], data):
        return "changed"
    return "on"


def describe(a, cfg=None):
    t = T[lang_of(cfg)]
    d = a["decl"]
    return t["q"].format(name=d["title"], ver=d["version"], author=d["author"], what=d["what"].rstrip(".") + ".",
                         reads=", ".join(d["reads"]) or t["none_w"], writes=", ".join(d["writes"]) or t["none_w"],
                         net=", ".join(d["network"]) or t["no"], mail=t["yes"] if d["mail"] else t["no"])


# ---------------------------------------------------------------- run
def out_dir(data, name):
    return os.path.join(data, "addons", name)


def _stop_all(p):
    """Stop what the add-on started and left behind. Unix: its whole process group; Windows: its tree, while it runs."""
    try:
        if os.name == "nt":
            if p.poll() is None:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=20)   # nosec B603 B607 - fixed arguments, our own child
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    if p.poll() is None:
        p.kill()


def _start(cmd, cwd=None, env=None, timeout=None, **_):
    """Like subprocess.run with the output in one stream, but: only the end of the output is kept in memory, and
    nothing the add-on started stays running after it ended or ran out of time."""
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,   # nosec B603 - a fixed argument list, no shell
                         start_new_session=os.name != "nt")
    tail = bytearray()

    def read():
        try:
            for block in iter(lambda: p.stdout.read1(65536), b""):
                tail.extend(block)
                del tail[:-OUT_KEEP]
        except (OSError, ValueError):
            pass
    t = threading.Thread(target=read, daemon=True)
    t.start()
    try:
        p.wait(timeout=timeout)
    finally:
        _stop_all(p)
        p.wait()
        t.join(3)
    return subprocess.CompletedProcess(cmd, p.returncode, bytes(tail))


def run_one(a, data, root=ROOT, dry=False, runner=_start):
    """Start run.py of one add-on as its own process. → dict(ok, code, sec, tail)"""
    d = a["decl"]
    out = out_dir(data, a["name"])
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", FLOKTRON_ROOT=root, FLOKTRON_SCRIPTS=os.path.join(root, "scripts"),
               FLOKTRON_DATA=data, FLOKTRON_ADDON=a["name"], FLOKTRON_ADDON_OUT=out, FLOKTRON_DRY="1" if dry else "")
    t0 = time.monotonic()
    try:
        with tempfile.TemporaryDirectory() as empty:      # compiled files are looked for there, never in __pycache__ of the add-on
            r = runner([sys.executable, "-I", "-B", "-X", "pycache_prefix=" + empty, os.path.join(a["folder"], "run.py")],
                       cwd=a["folder"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=d["timeout"])
        code, tail = r.returncode, (r.stdout or b"").decode("utf-8", "replace")[-1500:]
    except subprocess.TimeoutExpired:
        code, tail = -1, f"timeout {d['timeout']} s"
    except OSError as e:
        code, tail = -2, type(e).__name__
    return dict(ok=code == 0, code=code, sec=round(time.monotonic() - t0, 1), tail=tail)


def run_due(cfg, when, data=None, root=ROOT, now=None, out=print, runner=_start):
    """What scripts/run.py calls after the morning / evening run: every add-on that is on, unchanged and due."""
    data = _data(cfg, data)
    now = now or datetime.datetime.now()
    st = load_state(data)
    ran = 0
    for a in found(root):
        if state_of(cfg, a, st, data) != "on" or when not in a["decl"]["when"]:
            continue
        res = run_one(a, data, root, runner=runner)
        s = st.setdefault(a["name"], {})
        s["last"] = dict(at=now.strftime("%Y-%m-%d %H:%M"), ok=res["ok"], sec=res["sec"], code=res["code"])
        s["fails"] = 0 if res["ok"] else int(s.get("fails", 0)) + 1
        if s["fails"] >= MAX_FAILS:
            s.update(on=False, off_why="fails")
        ran += 1
        out(f"--- add-on {a['name']}: {'ok' if res['ok'] else 'error'} (exit {res['code']}, {res['sec']} s)")
        if not res["ok"] and res["tail"]:
            out(res["tail"])
    if ran:
        save_state(data, st)
    return ran


def trial(cfg, name, data=None, root=ROOT, runner=_start, now=None):
    """0.99.33: one trial run (FLOKTRON_DRY=1). A run without an error is remembered with the fingerprint of the files:
    «on» is possible only after it, and a changed file needs a new trial. → result of run_one, or None (no such add-on)."""
    data = _data(cfg, data)
    a = next((x for x in found(root) if x["name"] == name), None)
    if not a or not a["decl"]:
        return None
    res = run_one(a, data, root, dry=True, runner=runner)
    st = load_state(data)
    st[name] = dict(st.get(name) or {}, tried=dict(fp=a["fp"], ok=res["ok"], at=(now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")))
    save_state(data, st)
    return res


def tried(data, a):
    """Did a trial of exactly these files end without an error?"""
    tr = (load_state(data).get(a["name"]) or {}).get("tried") or {}
    return tr.get("ok") is True and tr.get("fp") == a["fp"]


def switch_on(cfg, name, data=None, root=ROOT, out=print, ask=None, now=None):
    import action_gate
    data = _data(cfg, data)
    t = T[lang_of(cfg)]
    a = next((x for x in found(root) if x["name"] == name), None)
    if not a:
        out(t["no_such"].format(name=_txt(name, 40)))
        return False
    if not a["decl"]:
        out("⛔ " + t["bad"].format(err=a["err"]))
        return False
    if not tried(data, a):
        out(t["try_first"].format(name=_txt(name, 40)))
        return False
    text = describe(a, cfg)
    out(text)
    out(t["shown"])
    if not action_gate.confirm(cfg, "addon-on", text[:900], [name, a["fp"]], data=data, out=out, ask=ask):
        return False
    try:
        import restore_point
        restore_point.make("manual", root=root, data=data)
    except Exception:  # noqa: BLE001 — a point that could not be written never blocks the switch
        pass
    st = load_state(data)
    st[name] = dict(st.get(name) or {}, on=True, fp=a["fp"], since=(now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M"), fails=0)
    st[name].pop("off_why", None)
    save_state(data, st)
    out(t["on_done"].format(name=a["decl"]["title"], when=", ".join(a["decl"]["when"])))
    return True


def switch_off(cfg, name, data=None, out=print):
    data = _data(cfg, data)
    st = load_state(data)
    st[name] = dict(st.get(name) or {}, on=False)
    st[name].pop("off_why", None)
    save_state(data, st)
    out(T[lang_of(cfg)]["off_done"].format(name=_txt(name, 40)))
    return True


# ---------------------------------------------------------------- the card and the dashboard
def card(data, name):
    """data/addons/<name>/card.json → dict(title, lines[], links[(label, https url)]) or None. Text only; links https only."""
    import header
    try:
        with open(os.path.join(out_dir(data, name), "card.json"), encoding="utf-8") as f:
            raw = json.loads(f.read(20000))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    links = []
    for x in (raw.get("links") if isinstance(raw.get("links"), list) else [])[:CARD_LINKS]:
        try:
            links.append((_txt(x.get("label"), 40) or "link", header.clean_url(x.get("url"))))
        except (ValueError, AttributeError, TypeError):
            continue
    lines = [_txt(x, CARD_TEXT) for x in (raw.get("lines") if isinstance(raw.get("lines"), list) else [])[:CARD_LINES]]
    return dict(title=_txt(raw.get("title"), 60), lines=[x for x in lines if x], links=links)


def dash(cfg, data=None, root=ROOT):
    """For the dashboard: [dict(name, title, st: ok|warn|bad|idle, note, fix, card)] — empty without my_addons/."""
    data = _data(cfg, data)
    t = T[lang_of(cfg)]
    st = load_state(data)
    rows = []
    for a in found(root):
        s = st.get(a["name"]) or {}
        state = state_of(cfg, a, st, data)
        last = s.get("last") or {}
        ran = (t["last_ok"] if last.get("ok") else t["last_bad"]).format(at=_txt(last.get("at"), 16)) if last else t["never"]
        if state == "bad":
            row = dict(st="bad", note=t["bad"].format(err=a["err"]))
        elif state == "failed":
            row = dict(st="bad", note=t["failed"].format(n=MAX_FAILS))
        elif state == "changed":
            row = dict(st="warn", note=t["changed"])
        elif state == "off":
            row = dict(st="idle", note=t["off"])
        else:
            row = dict(st="ok" if last.get("ok", True) else "warn", note=f"{t['on']} · {ran}")
        d = a["decl"] or {}
        row.update(name=a["name"], title=d.get("title") or a["name"], fix="" if row["st"] in ("ok", "idle") else f"{t['fix']} show {a['name']}",
                   card=card(data, a["name"]) if state == "on" else None)
        rows.append(row)
    return dict(title=t["title"], rows=rows) if rows else None


# ---------------------------------------------------------------- command line
def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON · your own scripts as add-ons")
    ap.add_argument("do", nargs="?", default="list", choices=["list", "show", "try", "on", "off", "run"])
    ap.add_argument("arg", nargs="?", default="")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=None)
    a = ap.parse_args(argv)
    import core_guard
    cfg = core_guard.load_cfg(a.config)
    data = _data(cfg, a.data)
    t = T[lang_of(cfg)]
    if a.do == "run":
        if a.arg not in WHEN:
            return 2
        run_due(cfg, a.arg, data)
        return 0
    if a.do == "list":
        d = dash(cfg, data)
        if not d:
            print(t["none"])
            return 0
        for r in d["rows"]:
            print(f"{ {'ok': '✅', 'warn': '⚠️', 'bad': '⛔', 'idle': '⏸'}[r['st']] } {r['name']:24} {r['note']}")
        return 0
    if a.do == "off":
        return 0 if switch_off(cfg, a.arg, data) else 2
    if a.do == "on":
        return 0 if switch_on(cfg, a.arg, data) else 2
    one = next((x for x in found() if x["name"] == a.arg), None)
    if not one:
        print(t["no_such"].format(name=_txt(a.arg, 40)))
        return 2
    if not one["decl"]:
        print("⛔ " + t["bad"].format(err=one["err"]))
        return 2
    print(describe(one, cfg))
    print(t["shown"])
    if a.do == "try":
        res = trial(cfg, a.arg, data)
        print(res["tail"].rstrip())
        print(t["try_ok"].format(sec=res["sec"]) if res["ok"] else t["try_bad"].format(code=res["code"]))
        return 0 if res["ok"] else 1
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
