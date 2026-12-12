# -*- coding: utf-8 -*-
"""FLOKTRON · rights_guard.py — who may do what is kept as carefully as the program itself (0.91).

Two small files say who belongs to the company and what each person may do: data/team.json (the people added on the
desk: role, team, who they report to, work time) and data/debuggers.json (the white list of trusted debuggers: level,
end date). Until now a line changed in them by hand — or by an AI assistant asked to «fix» something — was simply
taken as the new truth, and a damaged team.json was read as an empty list without a word.

What this guard does, the same way the core guard does it for the program files:

  seal      every change made by FLOKTRON itself (the desk, the bot) ends with one line of data/rights_journal.jsonl:
            the file, the SHA-256 fingerprint of its new content and what changed (ids only — no names, no contacts).
            The journal is a chain of fingerprints: a line removed, changed or put in between is found by --check.
  copy      the content of every sealed state is kept in data/rights_backups/ (the last 30 of each file, owner-only).
  compare   every time the file is read, its fingerprint is compared with the last seal. Different → the change was
            not made by FLOKTRON. It is NOT applied: FLOKTRON goes on with the last sealed content and the managers get
            one message with two buttons — «Keep the change» / «Put back». The same when the file is damaged or gone.
  more      telegram.rights_guard.extra in config.yaml: other JSON files of your own to keep the same way (full paths).
            Every program that writes such a file wraps the write in rights_guard.writing(path).
  decide    only a manager decides: the button in their own Telegram chat, or on this computer
                python3 scripts/rights_guard.py --keep team.json     (asks the manager on the phone — action_gate.py)
                python3 scripts/rights_guard.py --back team.json     (back to the last sealed content; no question)

    python3 scripts/rights_guard.py            # the state of both files and of the journal (exit 1 when something differs)
    python3 scripts/rights_guard.py --check    # the same, and the chain of the journal line by line

Limit, said plainly: all of this lives in a folder on your computer. A person or a program with the rights of your user
account can change the file, the copies and the journal together. The guard finds a change made past FLOKTRON and does
not apply it without a manager; it does not make such a change impossible. No AI. Standard library only.
"""
import datetime
import hashlib
import json
import os
import sys
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import durable  # noqa: E402
from runlock import RunLock  # noqa: E402

FILES = ("team.json", "debuggers.json")
JOURNAL, STATE, BACKUPS, LOCK = "rights_journal.jsonl", "rights_guard.json", "rights_backups", ".rights.lock"
KEEP, LOCK_WAIT = 30, 10
FMT = "%Y-%m-%d %H:%M:%S"
_SEALS = {}                      # journal path → ((mtime, size), {file name: sha})

T = {
    "en": dict(changed="🔐 FLOKTRON: {file} was changed, but not by FLOKTRON (not from the desk, not from the bot).\n{what}\n"
                       "The change is not applied — FLOKTRON goes on with the last accepted content.",
               broken="🔐 FLOKTRON: {file} is damaged and cannot be read. FLOKTRON goes on with the last accepted content.",
               gone="🔐 FLOKTRON: {file} is gone. FLOKTRON goes on with the last accepted content.",
               lost="🔐 FLOKTRON: {file} differs from the last accepted content and no copy of that content is left. "
                    "Until you decide, FLOKTRON reads it as an empty list.",
               replaced="🔐 FLOKTRON: {file} was changed, but not by FLOKTRON.\n{what}\nThe change was not applied; the next change made "
                        "from the desk or the bot wrote over it. What was found is set aside in data/rights_backups/ (….rejected.…).",
               keep="✅ Keep the change", back="↩️ Put back", kept="✅ {file}: the change is accepted.",
               backed="↩️ {file}: the last accepted content is back.", stale="ℹ️ {file}: nothing to decide any more.",
               again="ℹ️ {file} was changed again after this question — nothing done; a new question follows.",
               cant_keep="⚠️ {file} cannot be read — a damaged file cannot be accepted. «Put back» returns the last accepted content.",
               no_copy="⚠️ {file}: no copy of the last accepted content is left.",
               ok="rights: {n} file(s), the journal is whole", bad_j="rights journal: {msg}", bad_f="rights: {files} changed past FLOKTRON",
               ask="accept {file} as it is now\n{what}", none="no changes of rights to report"),
    "ru": dict(changed="🔐 FLOKTRON: файл {file} изменён, но не программой (не с пульта и не из бота).\n{what}\n"
                       "Изменение не применено — FLOKTRON работает по последнему принятому состоянию.",
               broken="🔐 FLOKTRON: файл {file} испорчен и не читается. FLOKTRON работает по последнему принятому состоянию.",
               gone="🔐 FLOKTRON: файл {file} пропал. FLOKTRON работает по последнему принятому состоянию.",
               lost="🔐 FLOKTRON: файл {file} отличается от последнего принятого состояния, а копии этого состояния нет. "
                    "Пока вы не решите, FLOKTRON читает его как пустой список.",
               replaced="🔐 FLOKTRON: файл {file} был изменён не программой.\n{what}\nИзменение не применялось; следующее изменение с пульта "
                        "или из бота записано поверх. Найденное отложено в data/rights_backups/ (….rejected.…).",
               keep="✅ Принять изменение", back="↩️ Вернуть", kept="✅ {file}: изменение принято.",
               backed="↩️ {file}: возвращено последнее принятое состояние.", stale="ℹ️ {file}: решать уже нечего.",
               again="ℹ️ Файл {file} изменили ещё раз после этого вопроса — ничего не сделано; придёт новый вопрос.",
               cant_keep="⚠️ Файл {file} не читается — испорченный файл принять нельзя. «Вернуть» возвращает последнее принятое состояние.",
               no_copy="⚠️ {file}: копии последнего принятого состояния нет.",
               ok="права: файлов {n}, журнал цел", bad_j="журнал прав: {msg}", bad_f="права: {files} изменён мимо FLOKTRON",
               ask="принять {file} как есть сейчас\n{what}", none="изменений прав нет"),
    "lv": dict(changed="🔐 FLOKTRON: fails {file} ir mainīts, bet to nav darījusi programma (ne no pults, ne no bota).\n{what}\n"
                       "Izmaiņa nav piemērota — FLOKTRON strādā pēc pēdējā pieņemtā stāvokļa.",
               broken="🔐 FLOKTRON: fails {file} ir bojāts un nav nolasāms. FLOKTRON strādā pēc pēdējā pieņemtā stāvokļa.",
               gone="🔐 FLOKTRON: fails {file} ir pazudis. FLOKTRON strādā pēc pēdējā pieņemtā stāvokļa.",
               lost="🔐 FLOKTRON: fails {file} atšķiras no pēdējā pieņemtā stāvokļa, un šī stāvokļa kopijas nav. "
                    "Kamēr neizlemsiet, FLOKTRON to lasa kā tukšu sarakstu.",
               replaced="🔐 FLOKTRON: failu {file} bija mainījusi nevis programma.\n{what}\nIzmaiņa netika piemērota; nākamā izmaiņa no pults "
                        "vai bota ir ierakstīta pa virsu. Atrastais ir nolikts malā mapē data/rights_backups/ (….rejected.…).",
               keep="✅ Pieņemt izmaiņu", back="↩️ Atgriezt", kept="✅ {file}: izmaiņa pieņemta.",
               backed="↩️ {file}: atgriezts pēdējais pieņemtais stāvoklis.", stale="ℹ️ {file}: vairs nav, ko izlemt.",
               again="ℹ️ Fails {file} pēc šī jautājuma ir mainīts vēlreiz — nekas nav darīts; sekos jauns jautājums.",
               cant_keep="⚠️ Fails {file} nav nolasāms — bojātu failu pieņemt nevar. «Atgriezt» atgriež pēdējo pieņemto stāvokli.",
               no_copy="⚠️ {file}: pēdējā pieņemtā stāvokļa kopijas nav.",
               ok="tiesības: faili {n}, žurnāls ir vesels", bad_j="tiesību žurnāls: {msg}", bad_f="tiesības: {files} mainīts garām FLOKTRON",
               ask="pieņemt {file}, kāds tas ir tagad\n{what}", none="tiesību izmaiņu nav"),
}


def texts(lang):
    return T.get(str(lang or "en").lower()[:2]) or T["en"]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _now(now=None):
    return (now or datetime.datetime.now()).strftime(FMT)


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def _write(path, raw):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
    durable.replace(path + ".tmp", path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


@contextmanager
def _turn(d):
    """One writer at a time, threads and processes alike (an OS lock). Not taken within LOCK_WAIT seconds (a stuck
    disk) → the work goes on anyway: a seal late is better than a change lost."""
    os.makedirs(d, exist_ok=True)
    lk = RunLock(os.path.join(d, LOCK))
    lk.acquire(wait=LOCK_WAIT, note=False)
    try:
        yield
    finally:
        lk.release()


# ---------------------------------------------------------------- what the file says about rights (ids only)
def _team_view(raw):
    d = json.loads(raw.decode("utf-8"))
    out = {}
    for pid, u in (d.get("people") or {}).items():
        if isinstance(u, dict):
            out[str(pid)] = {"role": u.get("role") or "worker", "time": "on" if u.get("time") else "off",
                             "team": u.get("team") or "", "reports_to": u.get("reports_to") or "",
                             "also": ",".join(str(t) for t in (u.get("also") or [])),
                             "guest": ",".join(str(x) for x in u["guest"]) if isinstance(u.get("guest"), list) else "",
                             "bot": "linked" if u.get("worktime_who") else ""}
    return out


def _dbg_view(raw):
    d = json.loads(raw.decode("utf-8"))
    return {"#" + str(p.get("n")): {"level": str(p.get("level")), "until": str(p.get("until") or ""),
                                    "off": "off" if p.get("off") else "", "chat": "joined" if p.get("chat") else ""}
            for p in (d.get("people") or []) if isinstance(p, dict)}


SHOWN = {"role", "level", "until", "time", "team", "reports_to", "manager", "boss", "accountant", "acc_level", "channel", "off", "tasks", "chat"}


def _any_view(raw):
    """Any other JSON file put under the guard (telegram.rights_guard.extra): {id: {field: value}} of its «people» /
    «users» (else of its top level). Only the fields in SHOWN are kept readable; of every other value only a short
    fingerprint — the journal says THAT a contact or a key changed, never what it is."""
    d = json.loads(raw.decode("utf-8"))
    if not isinstance(d, dict):
        raise ValueError
    rows = {}
    for sect in ("people", "users"):
        if isinstance(d.get(sect), dict):
            rows.update({str(k): v for k, v in d[sect].items()})
    rest = {k: v for k, v in d.items() if k not in ("people", "users") or not isinstance(v, dict)}
    rows["(settings)"] = rest
    out = {}
    for k, u in rows.items():
        u = u if isinstance(u, dict) else {"value": u}
        out[k] = {str(f): (str(v) if f in SHOWN and isinstance(v, (str, int, float, bool, type(None))) else
                           "#" + sha(json.dumps(v, ensure_ascii=False, sort_keys=True).encode("utf-8"))[:6]) for f, v in u.items()}
    return out


VIEWS = {"team.json": _team_view, "debuggers.json": _dbg_view}


def view(name, raw):
    """→ {id: {field: value}} or None when the content is not what this file must be."""
    if raw is None:
        return None
    try:
        v = VIEWS.get(name, _any_view)(raw)
        return v if isinstance(v, dict) else None
    except (ValueError, AttributeError, TypeError, KeyError, UnicodeDecodeError):
        return None


def diff(name, old, new, limit=12):
    """What changed between two contents, in ids and field names: «+anna», «−#3», «inese: role worker→lead»."""
    a, b = view(name, old) or {}, view(name, new)
    if b is None:
        return "unreadable"
    out = ["+" + k for k in b if k not in a] + ["−" + k for k in a if k not in b]
    for k in b:
        if k in a and a[k] != b[k]:
            fields = [f for f in list(b[k]) + [f for f in a[k] if f not in b[k]] if a[k].get(f) != b[k].get(f)]
            out.append(k + ": " + ", ".join(f if str(a[k].get(f) or b[k].get(f)).startswith("#") else
                                            f"{f} {a[k].get(f) or '—'}→{b[k].get(f) or '—'}" for f in fields))
    more = len(out) - limit
    return "; ".join(out[:limit]) + (f"; … +{more}" if more > 0 else "") if out else "no change of rights (other details only)"


# ---------------------------------------------------------------- the journal and the copies
def _journal(d):
    return os.path.join(d, JOURNAL)


def seals(d):
    """{file name: sha of the last seal}. Reads the journal (and the one older file) only when it changed."""
    path = _journal(d)
    try:
        st = os.stat(path)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    hit = _SEALS.get(path)
    if hit and hit[0] == key:
        return hit[1]
    from mail import send as S
    out = {}
    for p in (path[:-len(".jsonl")] + ".1.jsonl", path):
        for r in S.read_journal(p):
            if r.get("file") and r.get("sha"):
                out[r["file"]] = r["sha"]
    _SEALS[path] = (key, out)
    return out


def _copy_path(d, name, h):
    return os.path.join(d, BACKUPS, f"{name}.{h[:32]}")


def copy_of(d, name, h):
    raw = _read(_copy_path(d, name, h)) if h else None
    return raw if raw is not None and sha(raw) == h else None


def _seal(d, name, raw, why, now=None):
    from mail import send as S
    old_h = seals(d).get(name)
    h = sha(raw)
    _write(_copy_path(d, name, h), raw)
    S.journal(_journal(d), file=name, sha=h, why=str(why)[:80], what=diff(name, copy_of(d, name, old_h), raw)[:600])
    _SEALS.pop(_journal(d), None)
    try:
        os.chmod(_journal(d), 0o600)
    except OSError:
        pass
    _prune(d, name, h)
    _finding(d, name, None)
    return h


def _prune(d, name, keep_sha):
    bd = os.path.join(d, BACKUPS)
    try:
        mine = [f for f in os.listdir(bd) if f.startswith(name + ".") and ".rejected." not in f and not f.endswith(".tmp")]
        mine.sort(key=lambda f: os.path.getmtime(os.path.join(bd, f)), reverse=True)
        for f in mine[KEEP:]:
            if not f.endswith(keep_sha[:32]):
                os.remove(os.path.join(bd, f))
    except OSError:
        pass


@contextmanager
def writing(path, why="saved"):
    """Around every write FLOKTRON itself makes to a guarded file: one writer at a time, and the new content is sealed
    before anyone else can read it as «changed by someone else». A content changed past FLOKTRON that this write goes
    over is set aside first (rights_backups/<name>.rejected.<time>) and the managers are still told about it."""
    from mail import send as S
    d, name = os.path.dirname(os.path.abspath(path)), os.path.basename(path)
    with _turn(d):
        _SEALS.pop(_journal(d), None)
        before, sealed, over = _read(path), seals(d).get(name), None
        if before is not None and sealed and sha(before) != sealed:
            over = {"found": sha(before), "state": "replaced", "since": _now(), "copy": True,
                    "what": diff(name, copy_of(d, name, sealed), before)[:600]}
            _write(os.path.join(d, BACKUPS, f"{name}.rejected.{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"), before)
            S.journal(_journal(d), file=name, sha=sealed, why="a change made past FLOKTRON was written over", what=over["what"])
        yield
        raw = _read(path)
        if raw is not None:
            _seal(d, name, raw, why)
            if over:
                _finding(d, name, over)


# ---------------------------------------------------------------- findings (data/rights_guard.json)
def findings(d):
    try:
        with open(os.path.join(d, STATE), encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def _finding(d, name, rec):
    st = findings(d)
    if rec is None:
        if name not in st:
            return
        st.pop(name)
    else:
        old = st.get(name) or {}
        if old.get("found") == rec["found"]:
            return                                        # the same finding: «since» and «told» stay
        st[name] = rec
    _write(os.path.join(d, STATE), json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8"))


def told(d, name):
    st = findings(d)
    if name in st and st[name].get("state") == "replaced":   # nothing to decide — said once, then forgotten
        return _finding(d, name, None)
    if name in st and not st[name].get("told"):
        st[name]["told"] = _now()
        _write(os.path.join(d, STATE), json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8"))


# ---------------------------------------------------------------- reading
def read(path, now=None):
    """The content FLOKTRON works with → (state, raw):
      ok       the file is what FLOKTRON sealed last                          → its content
      none     no file and never one                                         → None
      changed  the file differs from the last seal (edited past FLOKTRON)    → the last sealed content
      broken   the file differs and is not readable as what it must be       → the last sealed content
      gone     a sealed file is not there any more                           → the last sealed content
    A file that was there before this guard (no seal yet) is sealed as it is, once («baseline») — unless it is damaged.
    With «changed / broken / gone» and no copy of the sealed content left, raw is None: an empty list, never more rights."""
    d, name = os.path.dirname(os.path.abspath(path)), os.path.basename(path)
    raw, sealed = _read(path), seals(d).get(name)
    if raw is not None and sealed and sha(raw) == sealed:
        f = findings(d).get(name) if os.path.exists(os.path.join(d, STATE)) else None
        if f and f.get("state") != "replaced":            # «replaced» stays until the managers were told
            _finding(d, name, None)
        return "ok", raw
    if raw is None and not sealed:
        return "none", None
    with _turn(d):                                        # a writer may be between «replace» and «seal» — look again in turn
        _SEALS.pop(_journal(d), None)
        raw, sealed = _read(path), seals(d).get(name)
        if raw is not None and sealed and sha(raw) == sealed:
            if (findings(d).get(name) or {}).get("state") != "replaced":
                _finding(d, name, None)
            return "ok", raw
        if raw is None and not sealed:
            return "none", None
        if not sealed:
            if view(name, raw) is None:                   # damaged before the first seal: nothing to fall back to
                _finding(d, name, {"found": sha(raw), "state": "broken", "since": _now(now), "copy": False})
                return "broken", None
            _seal(d, name, raw, "baseline — the state found when the guard started", now)
            return "ok", raw
        state = "gone" if raw is None else ("changed" if view(name, raw) is not None else "broken")
        good = copy_of(d, name, sealed)
        _finding(d, name, {"found": sha(raw) if raw is not None else "", "state": state, "since": _now(now), "copy": good is not None,
                           "what": diff(name, good, raw)[:600] if state == "changed" else ""})
        return state, good


def scan(d):
    """Look at every guarded file of this folder → [(name, state)] for the files that are there or were sealed."""
    out = []
    for name in list(FILES) + sorted(n for n in seals(d) if n not in FILES):
        st, _ = read(os.path.join(d, name))
        if st != "none":
            out.append((name, st))
    return out


# ---------------------------------------------------------------- the manager's decision
def keep(d, name, why="kept by the manager", expect=""):
    """The change made past FLOKTRON is accepted → 'kept' · 'cant_keep' (damaged or gone) · 'stale' (nothing differs)."""
    path = os.path.join(d, name)
    with _turn(d):
        _SEALS.pop(_journal(d), None)
        raw = _read(path)
        if raw is not None and sha(raw) == seals(d).get(name):
            _finding(d, name, None)
            return "stale"
        if view(name, raw) is None:
            return "cant_keep"
        if expect and not sha(raw).startswith(expect):    # one «yes» is for one content
            return "again"
        _seal(d, name, raw, why)
    return "kept"


def back(d, name, now=None):
    """The last sealed content is put back; what was found goes to rights_backups/<name>.rejected.<time> →
    'backed' · 'no_copy' · 'stale'."""
    from mail import send as S
    path = os.path.join(d, name)
    with _turn(d):
        _SEALS.pop(_journal(d), None)
        raw, sealed = _read(path), seals(d).get(name)
        if raw is not None and sealed and sha(raw) == sealed:
            _finding(d, name, None)
            return "stale"
        good = copy_of(d, name, sealed)
        if good is None:
            return "no_copy"
        if raw is not None:
            _write(os.path.join(d, BACKUPS, f"{name}.rejected.{(now or datetime.datetime.now()).strftime('%Y%m%d_%H%M%S')}"), raw)
        _write(path, good)
        S.journal(_journal(d), file=name, sha=sealed, why="put back by the manager", what="the content found was set aside")
        _SEALS.pop(_journal(d), None)
        _finding(d, name, None)
    return "backed"


def message(d, name, lang="en"):
    """The text for the managers about one finding, or '' when there is none."""
    f = findings(d).get(name)
    if not f:
        return ""
    t = texts(lang)
    if not f.get("copy"):
        return t["lost"].format(file=name)
    if f.get("state") == "replaced":
        return t["replaced"].format(file=name, what=f.get("what") or "")
    return t[f.get("state") if f.get("state") in ("changed", "broken", "gone") else "changed"].format(file=name, what=f.get("what") or "")


def pid(path):
    """A short stable id of a guarded file for a button (callback data is at most 64 bytes)."""
    return sha(os.path.abspath(path).encode("utf-8"))[:8]


def buttons(d, name, lang="en"):
    f, t = findings(d).get(name) or {}, texts(lang)
    if not f or f.get("state") == "replaced":
        return []
    i, tag = pid(os.path.join(d, name)), (f.get("found") or "gone")[:8]
    row = [(t["back"], f"rg:b:{i}:{tag}")] if f.get("copy") else []
    return ([(t["keep"], f"rg:k:{i}:{tag}")] if f.get("state") == "changed" or (f.get("state") == "broken" and not f.get("copy")) else []) + row


def press(paths, data, lang="en"):
    """A manager's button «rg:<k|b>:<file id>:<first 8 of the found fingerprint>» → the answer text ('' — not ours)."""
    t = texts(lang)
    try:
        _, op, i, tag = str(data).split(":")
        path = [p for p in paths if pid(p) == i][0]
    except (ValueError, IndexError):
        return ""
    d, name = os.path.dirname(os.path.abspath(path)), os.path.basename(path)
    read(path)                                            # what is there NOW — not what was there when the question was asked
    f = findings(d).get(name)
    if not f or f.get("state") == "replaced":
        return t["stale"].format(file=name)
    if (f.get("found") or "gone")[:8] != tag:             # the file changed again since the question — a new question follows
        return t["again"].format(file=name)
    return t[keep(d, name, expect=tag) if op == "k" else back(d, name)].format(file=name)


# ---------------------------------------------------------------- the daily check and the command line
def status(d, lang="en"):
    """→ dict(st: ok|bad|idle, text, files) for health.py. Read-only apart from the findings file."""
    from mail import send as S
    t = texts(lang)
    found = scan(d)
    if not found and not os.path.exists(_journal(d)):
        return dict(st="idle", text=t["none"], files=[])
    jok, jmsg = S.verify_journal(_journal(d))
    bad = [n for n, s in found if s != "ok"]
    if bad:
        return dict(st="bad", text=t["bad_f"].format(files=", ".join(bad)), files=bad)
    if not jok:
        return dict(st="bad", text=t["bad_j"].format(msg=str(jmsg)[:80]), files=[])
    return dict(st="ok", text=t["ok"].format(n=len(found)), files=[])


def _cfg(path):
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        cfg["_path"] = os.path.abspath(path)
        return cfg
    except Exception:  # noqa: BLE001 — no config: the default data folder
        return {}


def main(argv=None):
    import argparse
    import utf8_console  # noqa: F401
    ap = argparse.ArgumentParser(description="FLOKTRON · the guard of the rights files (team.json, debuggers.json)")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default="", help="the data folder (default: from the config)")
    ap.add_argument("--check", action="store_true", help="also verify the journal line by line")
    ap.add_argument("--keep", metavar="FILE", help="accept the file as it is now — asks the manager on the phone")
    ap.add_argument("--back", metavar="FILE", help="put the last sealed content back")
    a = ap.parse_args(argv)
    cfg = _cfg(a.config)
    import task_notice
    d = a.data or task_notice.data_dir(cfg)
    lang = str(((cfg.get("company") or {}).get("language")) or "en")
    t = texts(lang)
    for name, op in ((a.keep, "keep"), (a.back, "back")):
        if not name:
            continue
        if os.path.basename(name) != name or (name not in FILES and name not in seals(d)):
            print("⚠️ " + " | ".join(sorted(set(FILES) | set(seals(d)))))
            return 2
        if op == "keep":
            st, _ = read(os.path.join(d, name))
            if st == "ok":
                print(t["stale"].format(file=name))
                return 0
            import action_gate
            f = findings(d).get(name) or {}
            if not action_gate.confirm(cfg, "rights-keep", t["ask"].format(file=name, what=f.get("what") or ""),
                                       [name, f.get("found") or ""], data=d):
                return 3
            print(t[keep(d, name, "kept by the manager (command line)", expect=(f.get("found") or "")[:32])].format(file=name))
        else:
            print(t[back(d, name)].format(file=name))
        return 0
    from mail import send as S
    bad = 0
    for name, st in scan(d):
        print(("✅ " if st == "ok" else "❌ ") + f"{name}: {st}")
        if st != "ok":
            bad = 1
            print("   " + message(d, name, lang).replace("\n", "\n   "))
    jok, jmsg = S.verify_journal(_journal(d))
    print(("✅ " if jok else "❌ ") + f"data/{JOURNAL}: {jmsg}")
    if a.check:
        for r in S.read_journal(_journal(d))[-20:]:
            print(f"   {r.get('at', '')} {r.get('file', '')} {str(r.get('sha', ''))[:12]} · {r.get('why', '')} · {r.get('what', '')}")
    return 1 if bad or not jok else 0


if __name__ == "__main__":
    sys.exit(main())
