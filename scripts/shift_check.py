# -*- coding: utf-8 -*-
"""FLOKTRON · shift_check.py — is this shift real: a counter that was forgotten, and marks on a day of leave.

Two checks over the marks of scripts/worktime.py, both only point at what does not add up; people decide.
  1. worktime.confirm (off by default). A shift longer than first_h (10) is asked «Still at work?»; every_h (4) after each
     answer — again. «▶ Still working» is one tap, a night shift too. Without an answer the shift goes on, marked «not
     confirmed», and counts NOTHING in the week, the month and the accountant's file until the real end is given: by the person
     themselves, by the crew lead or by the manager. No hour is made up. While such a shift stands, the week is not approved
     and not accepted by itself.
  2. With absences.enabled (scripts/absences.py): a shift on a day of approved leave, of a sick leave or of unpaid leave waits
     for the manager: «It was work» or «Not work». Until then it counts nothing. A business trip is work. The first day of a
     sick leave is not looked at: the person may have worked in the morning. The kind of the absence is said to the person,
     the manager and the accountant; a crew lead sees only «away».
Writes to data/worktime.jsonl: still, end (with `said` — given later), yes / no. Network: none."""
import datetime
import os
import re
import sys
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worktime as W  # noqa: E402

TX = {
    "en": dict(q_left="🕓 The shift of {d} since {s} is not confirmed. When did it end?", not_="not confirmed", since="Shift of {d} since {s}", now="⏹ End now", still="▶ Still working", left="End of work", save="Save",
               saved="⏹ End of the shift of {d}: {t} · {h}", e_left="The end is between {a} and {b}.", e_gone="This shift is closed already.", was="Work", wasnt="Not work", done="✅ Saved", away="away",
               kinds=dict(leave="leave", sick="sick leave", unpaid="unpaid leave"), wait_m="waits for the manager", e_held="A shift is not confirmed yet: {d}.", w_held="not confirmed"),
    "ru": dict(q_left="🕓 Смена {d} с {s} не подтверждена. Во сколько она закончилась?", not_="не подтверждено", since="Смена {d} с {s}", now="⏹ Закончил сейчас", still="▶ Ещё работаю", left="Время ухода", save="Сохранить",
               saved="⏹ Конец смены {d}: {t} · {h}", e_left="Время ухода: между {a} и {b}.", e_gone="Эта смена уже закрыта.", was="Работа", wasnt="Не работа", done="✅ Сохранено", away="отсутствует",
               kinds=dict(leave="отпуск", sick="больничный", unpaid="отпуск без оплаты"), wait_m="ждёт управляющего", e_held="Смена ещё не подтверждена: {d}.", w_held="не подтверждено"),
    "lv": dict(q_left="🕓 Maiņa {d} no {s} nav apstiprināta. Cikos tā beidzās?", not_="nav apstiprināts", since="Maiņa {d} no {s}", now="⏹ Beidzu tagad", still="▶ Vēl strādāju", left="Beigu laiks", save="Saglabāt",
               saved="⏹ Maiņas {d} beigas: {t} · {h}", e_left="Beigu laiks: starp {a} un {b}.", e_gone="Šī maiņa jau ir slēgta.", was="Darbs", wasnt="Nav darbs", done="✅ Saglabāts", away="prombūtnē",
               kinds=dict(leave="atvaļinājums", sick="slimības lapa", unpaid="bezalgas atvaļinājums"), wait_m="gaida vadītāju", e_held="Maiņa vēl nav apstiprināta: {d}.", w_held="nav apstiprināts"),
}
for _v in TX.values():
    _v["not"] = _v.pop("not_")
KINDS = ("leave", "sick", "unpaid")
KEEP_DAYS = 14                      # an old shift without an end stays on the person's page this long; in «Week» it stays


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


# ---------------------------------------------------------------- the forgotten counter
def silent(cfg, path, who, now=None):
    """The person's latest shift, when it is open and not confirmed (else None)."""
    r = rows_of(cfg, who, now, path)
    return r[-1] if r and r[-1]["held"] == "end" else None


def open_shifts(cfg, who, now=None, path=None):
    """Every shift of the person that waits for its real end, the latest first."""
    now = now or datetime.datetime.now()
    first = (now.date() - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    return [r for r in reversed(rows_of(cfg, who, now, path)) if r["held"] == "end" and r["date"] >= first]


def span(cfg, r, now=None, path=None):
    """(from, to) — between these moments the shift can have ended: the last own mark … the next start, the limit or now."""
    now = (now or datetime.datetime.now()).replace(second=0, microsecond=0)
    a = W._t(r["sign"])
    nxt = [W._t(e["ts"]) for e in W.read(path or W.events_path(cfg)) if e["who"] == r["who"] and e["ev"] == "start" and e["ts"] > r["sign"]]
    return a, min([now, a + datetime.timedelta(hours=W.MAX_SHIFT_H)] + nxt)


def left(cfg, who, date, start, hhmm, by, lang="en", now=None, path=None):
    """The real end of a shift, given later as a clock time → (error, "") or ("", the line about the closed shift)."""
    now = now or datetime.datetime.now()
    path = path or W.events_path(cfg)
    t = tx(lang)
    if not W.HHMM.match(str(hhmm or "")):
        return t["e_left"].format(a="00:00", b="23:59"), ""
    r = next((x for x in rows_of(cfg, who, now, path) if x["held"] == "end" and x["date"] == date and x["start"] == start), None)
    if not r:
        return t["e_gone"], ""
    a, b = span(cfg, r, now, path)
    at = W._t(f"{a:%Y-%m-%d} {hhmm}")
    if at < a:
        at += datetime.timedelta(days=1)
    if not a <= at <= b:
        f = "%H:%M" if a.date() == b.date() else "%d.%m %H:%M"
        return t["e_left"].format(a=a.strftime(f), b=b.strftime(f)), ""
    W.add(path, r["who"], r["name"], "end", at.strftime(W.FMT), by=by, said=1, got=now.strftime(W.FMT))
    r = next(x for x in rows_of(cfg, who, now, path) if x["date"] == date and x["start"] == start)
    return "", t["saved"].format(d=dm(r), t=r["end"], h=W.hm(r["worked"], lang) if not r["held"] else t["wait_m"])


def decide(cfg, who, date, start, word, by, lang="en", now=None, path=None):
    """The manager about a shift on a day of absence: yes — work, no — not work → (error, "") or ("", ok)."""
    t = tx(lang)
    r = next((x for x in rows_of(cfg, who, now, path) if x["date"] == date and x["start"] == start), None)
    if not r or word not in ("yes", "no") or not r.get("away") or r["held"] == "end":
        return t["e_gone"], ""
    W.add(path or W.events_path(cfg), r["who"], r["name"], word, (now or datetime.datetime.now()).strftime(W.FMT), by=by, date=date, start=start)
    return "", t["done"]


def _quiet(now, q):
    n, (a, b) = now.strftime("%H:%M"), q
    return (n >= a or n < b) if a > b else a <= n < b


def due(cfg, path, now=None):
    """[(who, text)] — «Still at work?» to whoever has been silent too long: once after each own mark, never in the quiet hours
    (the question stands on the page at once; the signal waits for the morning)."""
    now = now or datetime.datetime.now()
    w = W.wcfg(cfg)
    c = W.confirm_cfg(w)
    if not c or _quiet(now, c["quiet"]):
        return []
    lang = lang_of(cfg)
    L, sp = W.texts(lang), path + ".confirm.json"
    done, auto = W._read_json(sp), W._auto_state(path)
    ends = W.day_ends(cfg, path) if W.auto_cfg(cfg)["enabled"] else {}
    out = []
    for r in W.days(W.read(path), now, w, (), W.links(cfg)):
        if r["held"] != "end" or r.get("twin_of") or r["state"] not in ("work", "pause"):
            continue
        if r["who"] in ends and r["start"] < ends[r["who"]] and auto.get(f'{r["who"]}:{r["date"]} {r["start"]}') != "keep":
            continue                      # the contract end asks and closes this one (worktime.auto_end)
        k = f'{r["who"]}:{r["sign"]}'
        if k in done:
            continue
        out.append((r["who"], L["remind"].format(t=r["start"], h=W.hm(r["unconf"], lang))))
        done[k] = now.strftime(W.FMT)
    if out:
        first = (now - datetime.timedelta(days=KEEP_DAYS)).strftime(W.FMT)
        W._write_json(sp, {k: v for k, v in done.items() if str(v) >= first})
    return out


# ---------------------------------------------------------------- the bot
def left_buttons(cfg, lang, r, now=None, path=None):
    """Under «When did it end?» in Telegram: the full hours of the span, then «End now» and «Still working» while it goes on."""
    a, b = span(cfg, r, now, path)
    h, hours = a.replace(minute=0) + datetime.timedelta(hours=1), []
    while h <= b:
        hours.append({"text": h.strftime("%H:%M"), "callback_data": f'wt:left:{h:%H%M}:{r["date"]}:{r["start"].replace(":", "")}'})
        h += datetime.timedelta(hours=1)
    k = [hours[i:i + 4] for i in range(0, len(hours), 4)]
    if r["state"] in ("work", "pause"):
        t = tx(lang)
        k.append([{"text": t["still"], "callback_data": "wt:keep"}, {"text": t["now"], "callback_data": "wt:now"}])
    return k


LEFT_RX = re.compile(r"^wt:left:(\d\d)(\d\d):(\d{4}-\d\d-\d\d):(\d\d)(\d\d)$")


# ---------------------------------------------------------------- the page
CSS = (".hq{border:2px solid #8B5CF6;border-radius:12px;padding:12px;margin-bottom:10px}.hl{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px;align-items:end;margin:10px 0 4px}"
       ".hl label{display:block;min-width:0;margin:0;padding:0;font-size:14px;color:var(--mut)}.hl input{display:block;min-width:0;-webkit-appearance:none;width:100%;box-sizing:border-box;min-height:52px;margin-top:4px;padding:8px 10px;font:inherit;font-size:18px;"
       "border:2px solid var(--line,#cbd5e1);border-radius:12px;background:var(--card);color:var(--ink)}.hl button.b{width:100%;min-width:0;min-height:52px;margin:0}.wr span.hs{display:block;margin:2px 0;color:#b45309;font-weight:700}@media (prefers-color-scheme:dark){.wr span.hs{color:#fbbf24}}")


def block(cfg, u, now=None):
    """The person's own shifts without a real end, at their working time on /m: «Still working» · «End now» · the time of leaving."""
    lang = lang_of(cfg)
    t, L, out = tx(lang), W.texts(lang), []
    last = silent(cfg, None, u["worktime_who"], now)
    for r in open_shifts(cfg, u["worktime_who"], now)[:3]:
        on = r["state"] in ("work", "pause")
        head = L["remind"].split("?", 1)[0] + "?" if on else t["since"].format(d=dm(r), s=r["start"])
        key = f'{r["date"]} {r["start"]}'
        same = not on and last and (last["date"], last["start"]) == (r["date"], r["start"])      # the line above names this shift already
        out.append(f'<div class="hq" id="tq{"" if on else dm(r)}">' + ("" if same else f"<b>{escape(head)}</b>")
                   + (f'<div class="row"><button class="b y" data-t="keep">{escape(t["still"])}</button><button class="b w" data-t="now">{escape(t["now"])}</button></div>' if on else "")
                   + f'<div class="hl"><label>{escape(t["left"])}<input type="time" data-left="{escape(key, True)}"></label>'
                   f'<button class="b w" data-t="left" data-k="{escape(key, True)}">{escape(t["save"])}</button></div></div>')
    return "".join(out)
