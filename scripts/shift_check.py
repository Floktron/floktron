# -*- coding: utf-8 -*-
"""FLOKTRON · shift_check.py — marks on a day of leave.

With absences.enabled (scripts/absences.py): a shift on a day of approved leave, of a sick leave or of unpaid leave waits for
the manager: «It was work» or «Not work». Until then it counts nothing. A business trip is work. The first day of a sick leave
is not looked at: the person may have worked in the morning. The kind of the absence is said to the person, the manager and
the accountant; a crew lead sees only «away». (A forgotten counter is handled by worktime.midnight in scripts/worktime.py.)
Writes to data/worktime.jsonl: yes / no. Network: none."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worktime as W  # noqa: E402

TX = {
    "en": dict(e_gone="Nothing waits for a decision here.", was="Work", wasnt="Not work", done="✅ Saved", away="away", since="Shift of {d} since {s}",
               kinds=dict(leave="leave", sick="sick leave", unpaid="unpaid leave"), wait_m="waits for the manager", e_held="A shift waits for a decision: {d}.", w_held="wait for a decision"),
    "ru": dict(e_gone="Решение здесь уже не нужно.", was="Работа", wasnt="Не работа", done="✅ Сохранено", away="отсутствует", since="Смена {d} с {s}",
               kinds=dict(leave="отпуск", sick="больничный", unpaid="отпуск без оплаты"), wait_m="ждёт управляющего", e_held="Смена ждёт решения: {d}.", w_held="ждут решения"),
    "lv": dict(e_gone="Lēmums šeit vairs nav vajadzīgs.", was="Darbs", wasnt="Nav darbs", done="✅ Saglabāts", away="prombūtnē", since="Maiņa {d} no {s}",
               kinds=dict(leave="atvaļinājums", sick="slimības lapa", unpaid="bezalgas atvaļinājums"), wait_m="gaida vadītāju", e_held="Maiņa gaida lēmumu: {d}.", w_held="gaida lēmumu"),
}
KINDS = ("leave", "sick", "unpaid")


def tx(lang):
    return TX.get(lang) or TX["en"]


def lang_of(cfg):
    return (cfg.get("company") or {}).get("language", "en")


def dm(r):
    return f'{r["date"][8:10]}.{r["date"][5:7]}'


# ---------------------------------------------------------------- the absences
def _absent(cfg):
    """{pid: [(kind, first day, last day or None)]} — {} when the module is not there or is off."""
    try:
        import absences as AB
    except ImportError:
        return {}
    if not AB.enabled(cfg):
        return {}
    out = {}
    for r in AB.load(cfg)[0].values():
        if r["kind"] in KINDS and r["a"]:
            a = r["a"] + datetime.timedelta(days=1) if r["kind"] == "sick" else r["a"]
            if r["b"] is None or a <= r["b"]:
                out.setdefault(r["pid"], []).append((r["kind"], a, r["b"]))
    return out


def mark_away(cfg, rows, now=None):
    """Shifts that began on a day of absence get `away` (the kind) and wait for a decision; the hours count nothing till then."""
    try:
        away = _absent(cfg)
        if not away:
            return rows
        import channels as C
        ids = {str(u.get("worktime_who") or pid): pid for pid, u in C.people(cfg).items()}
    except Exception as e:  # noqa: BLE001 — a broken file of absences never hides the hours
        print(f"shift check: {str(e)[:100]}")
        return rows
    for r in rows:
        pid = ids.get(r["who"], r["who"])
        d = datetime.date.fromisoformat(r["date"])
        kind = next((k for k, a, b in away.get(pid, []) if a <= d and (b is None or d <= b)), "")
        if not kind or r.get("twin_of"):
            continue
        r["away"] = kind
        r["flags"].append(("away", {"k": tx(W._LANG[0])["kinds"][kind]}))
        if not r["word"] and not r["held"]:
            r.update(held="away", unconf=r["worked"], worked=0, night=0, over=0)
    return rows


def rows_of(cfg, who, now=None, path=None):
    now = now or datetime.datetime.now()
    rows = W.days(W.read(path or W.events_path(cfg)), now, W.wcfg(cfg), (), W.links(cfg))
    return [r for r in W.away(cfg, rows, now) if r["who"] == str(who) and not r.get("twin_of")]


def decide(cfg, who, date, start, word, by, lang="en", now=None, path=None):
    """The manager about a shift on a day of absence: yes — work, no — not work → (error, "") or ("", ok)."""
    t = tx(lang)
    r = next((x for x in rows_of(cfg, who, now, path) if x["date"] == date and x["start"] == start), None)
    if not r or word not in ("yes", "no") or not r.get("away"):
        return t["e_gone"], ""
    W.add(path or W.events_path(cfg), r["who"], r["name"], word, (now or datetime.datetime.now()).strftime(W.FMT), by=by, date=date, start=start)
    return "", t["done"]
