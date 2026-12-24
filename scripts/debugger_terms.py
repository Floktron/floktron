# -*- coding: utf-8 -*-
"""
FLOKTRON · debugger_terms.py — a debugger's access never ends silently (1.1.30).

A trusted debugger (scripts/debuggers.py) is on the list until an end date. Before 1.1.30 the date simply passed: the
person was off the list and nobody was told. Now:

  • WARN_DAYS (3) days before the end a strip appears on top of the dashboard and a question on top of the manager's
    own phone page. They are not a notification that can be swiped away: they stay until the manager answers or the
    date passes;
  • the answer is given on the manager's page — «Allow» / «No», signed by the manager's phone (Face ID / fingerprint /
    code), the same way as every other manager's «yes» there (scripts/channels_web.py → act_card);
  • Telegram carries one line only — «there is a question, open your page» — with no name, no date and no button
    (the first day and once more on the last day while there is no answer);
  • «Allow» moves the end date by `telegram.debuggers.days` (30) from the old one, 365 days ahead at most;
  • «No» or no answer — the access ends on its date, as before. The end is written to the journal and the manager is
    told once. A person whose date has passed is put on the list again only with /debugger add (a new link).

Nothing here gives a debugger anything new: the level, the chat and the limits of scripts/debuggers.py stay as they are.
The list is written only through debuggers.load / debuggers.save, under its lock, so the rights guard seals every change.
"""
import datetime
import hashlib
import html

import debuggers

WARN_DAYS, MAX_AHEAD, OLD_DAYS = 3, 365, 30
DAY = "%Y-%m-%d"

TEXT = {
    "en": dict(
        soon="⏳ FLOKTRON: a debugger's access ends soon (code T1). Open your page to decide.",
        ended="⛔ FLOKTRON: a debugger's access ended and was not extended (code T2). The list: /debuggers.",
        extended="✅ {name}: the access is extended until {until}.",
        what="⏳ Extend the debugger's access for {days} days?",
        text="№{n} {name} · level {level} · until {until} — {left}.",
        note="«Allow» extends, «No» — the access ends on its date. Without an answer it ends by itself. The answer is "
             "signed by this phone (Face ID / fingerprint / code).",
        today="today is the last day", tomorrow="1 day left", days="{d} days left",
        bar="⏳ Debugger access ends soon: {list}.", bar_one="№{n} {name} — until {until}",
        bar_how="Decide on the manager's phone page: «Allow» or «No» under the question on top, signed by the phone. "
                "Without an answer the access ends by itself."),
    "ru": dict(
        soon="⏳ FLOKTRON: скоро закончится допуск отладчика (код T1). Откройте свою страницу, чтобы решить.",
        ended="⛔ FLOKTRON: допуск отладчика закончился и не был продлён (код T2). Список: /debuggers.",
        extended="✅ {name}: допуск продлён до {until}.",
        what="⏳ Продлить допуск отладчика на {days} дн.?",
        text="№{n} {name} · уровень {level} · до {until} — {left}.",
        note="«Разрешить» продлевает, «Нет» — допуск закончится в свой день. Без ответа он закончится сам. Ответ "
             "подписывает этот телефон (Face ID / отпечаток / код).",
        today="сегодня последний день", tomorrow="остался 1 день", days="осталось дней: {d}",
        bar="⏳ Скоро закончится допуск отладчика: {list}.", bar_one="№{n} {name} — до {until}",
        bar_how="Решение — на странице управляющего в телефоне: «Разрешить» или «Нет» под вопросом наверху, с подписью "
                "телефона. Без ответа допуск закончится сам."),
    "lv": dict(
        soon="⏳ FLOKTRON: drīz beigsies atkļūdotāja pieeja (kods T1). Atveriet savu lapu, lai izlemtu.",
        ended="⛔ FLOKTRON: atkļūdotāja pieeja beidzās un netika pagarināta (kods T2). Saraksts: /debuggers.",
        extended="✅ {name}: pieeja pagarināta līdz {until}.",
        what="⏳ Pagarināt atkļūdotāja pieeju par {days} d.?",
        text="№{n} {name} · līmenis {level} · līdz {until} — {left}.",
        note="«Atļaut» pagarina, «Nē» — pieeja beigsies savā dienā. Bez atbildes tā beigsies pati. Atbildi paraksta šis "
             "tālrunis (Face ID / pirksta nospiedums / kods).",
        today="šodien pēdējā diena", tomorrow="palikusi 1 diena", days="palikušas dienas: {d}",
        bar="⏳ Drīz beigsies atkļūdotāja pieeja: {list}.", bar_one="№{n} {name} — līdz {until}",
        bar_how="Lēmums — vadītāja lapā tālrunī: «Atļaut» vai «Nē» zem jautājuma augšā, ar tālruņa parakstu. Bez "
                "atbildes pieeja beigsies pati."),
}
CSS = (".dbg-term{margin:0 0 12px;padding:8px 12px;border-radius:10px;font-size:14px;line-height:1.4;"
       "background:#6b46c1;color:#fff}.dbg-term .how{display:block;font-size:13px;opacity:.9;margin-top:2px}")


def T(lang):
    return TEXT.get(str(lang or "en")[:2].lower(), TEXT["en"])


def _day(s):
    try:
        return datetime.datetime.strptime(str(s)[:10], DAY).date()
    except ValueError:
        return None


def left_days(p, now=None):
    """Whole days until the end date: 0 — today is the last day. None — the date cannot be read."""
    d = _day(p.get("until"))
    return (d - debuggers._now(now).date()).days if d else None


def left_text(lang, left):
    t = T(lang)
    return t["today"] if left <= 0 else t["tomorrow"] if left == 1 else t["days"].format(d=left)


def pending(data_dir, now=None, warn_days=WARN_DAYS):
    """People on the list whose end date is within `warn_days` and about whom the manager has not answered yet."""
    out = []
    for p in debuggers.listed(debuggers.load(data_dir), now):
        left = left_days(p, now)
        if left is None or left > int(warn_days) or p.get("no_ext") == p.get("until"):
            continue
        out.append(dict(n=p.get("n"), name=str(p.get("name") or ""), level=p.get("level"), until=str(p.get("until")), left=left))
    return out


def sweep(data_dir, now=None, warn_days=WARN_DAYS):
    """Once in a while, from the bot: → (to_tell, ended). `to_tell` — pending people the manager is told about now (the
    first time inside the window and once more on the last day); `ended` — people whose date has passed, each one only
    once: a line «term» goes to the journal. Both are marked in the list, so a restart of the bot repeats nothing."""
    now = debuggers._now(now)
    today, tell, ended = now.strftime(DAY), [], []
    with debuggers._turn(data_dir):
        d = debuggers.load(data_dir)
        dirty = False
        for p in d["people"]:
            if p.get("off"):
                continue
            left = left_days(p, now)
            if left is None:
                continue
            row = dict(n=p.get("n"), name=str(p.get("name") or ""), level=p.get("level"), until=str(p.get("until")), left=left)
            if left < 0:
                if p.get("ended") != p.get("until"):
                    p["ended"], dirty = p.get("until"), True
                    if left < -OLD_DAYS:                 # ended long before this check existed — marked, not announced
                        continue
                    debuggers._log(data_dir, "manager", debuggers.MANAGER_LEVEL, "term",
                                   f"{row['name']} · ended {row['until']} · not extended", now=now)
                    ended.append(row)
            elif left <= int(warn_days) and p.get("no_ext") != p.get("until"):
                told = p.get("warned") or {}
                first = not isinstance(told, dict) or told.get("until") != p.get("until")
                if first or (left == 0 and told.get("day") != today):
                    p["warned"], dirty = {"until": p.get("until"), "day": today}, True
                    tell.append(row)
        if dirty:
            debuggers.save(data_dir, d)
    return tell, ended


def extend(data_dir, key, days=debuggers.DAYS, until=None, now=None):
    """The manager's «Extend»: the end date moves by `days` from the old one (never more than MAX_AHEAD days from today).
    `until` — the date the question was about: a button pressed twice, or after another answer, changes nothing.
    → the person, or None (not on the list, the date has passed, a stale button)."""
    now = debuggers._now(now)
    with debuggers._turn(data_dir):
        d = debuggers.load(data_dir)
        p = debuggers.find(d, key, now)
        old = _day(p.get("until")) if p else None
        if not old or (until is not None and str(until) != str(p.get("until"))):
            return None
        new = min(old + datetime.timedelta(days=max(1, min(int(days), MAX_AHEAD))),
                  now.date() + datetime.timedelta(days=MAX_AHEAD))
        p["until"] = new.strftime(DAY)
        for k in ("warned", "no_ext"):
            p.pop(k, None)
        debuggers.save(data_dir, d)
        debuggers._log(data_dir, "manager", debuggers.MANAGER_LEVEL, "term", f"{p['name']} · extended until {p['until']}", now=now)
    return p


def decline(data_dir, key, until=None, now=None):
    """The manager's «Do not extend»: the strip goes, the access ends on its date. → the person or None."""
    now = debuggers._now(now)
    with debuggers._turn(data_dir):
        d = debuggers.load(data_dir)
        p = debuggers.find(d, key, now)
        if not p or (until is not None and str(until) != str(p.get("until"))) or p.get("no_ext") == p.get("until"):
            return None
        p["no_ext"] = p.get("until")
        debuggers.save(data_dir, d)
        debuggers._log(data_dir, "manager", debuggers.MANAGER_LEVEL, "term", f"{p['name']} · not extended · ends {p['until']}", now=now)
    return p


def _aid(row):
    return f"t-{int(row['n'])}-{str(row['until']).replace('-', '')}"


def waiting(data_dir, lang="en", days=debuggers.DAYS, now=None):
    """The questions for the top of a manager's page → [(id, fingerprint, what, text)], the shape of
    action_gate.waiting(). The id names the line and the date; the fingerprint also the number of days — the phone
    signs exactly this extension."""
    t, days = T(lang), max(1, min(int(days or debuggers.DAYS), MAX_AHEAD))
    return [(_aid(r), hashlib.sha256(f"term:{r['n']}:{r['until']}:{days}".encode()).hexdigest(), t["what"].format(days=days),
             t["text"].format(n=r["n"], name=r["name"], level=r["level"], until=r["until"], left=left_text(lang, r["left"])))
            for r in pending(data_dir, now)]


def answer(data_dir, aid, ans, days=debuggers.DAYS, now=None):
    """A signed answer from the manager's page: «y» extends, «n» — not extended. → the person or None (a stale id)."""
    parts = str(aid or "").split("-")
    if len(parts) != 3 or parts[0] != "t" or not parts[1].isdigit() or not (parts[2].isdigit() and len(parts[2]) == 8) \
            or ans not in ("y", "n"):
        return None
    until = f"{parts[2][:4]}-{parts[2][4:6]}-{parts[2][6:]}"
    return extend(data_dir, parts[1], days, until=until, now=now) if ans == "y" else decline(data_dir, parts[1], until=until, now=now)


def bar(data_dir, lang="en", now=None):
    """The strip for the dashboard and the manager's phone page: '' when nobody is pending. Names are data — escaped."""
    try:
        rows = pending(data_dir, now)
    except Exception:  # noqa: BLE001 — a page is shown without the strip
        return ""
    if not rows:
        return ""
    t = T(lang)
    lst = "; ".join(t["bar_one"].format(n=r["n"], name=r["name"], until=r["until"]) + " (" + left_text(lang, r["left"]) + ")"
                    for r in rows)
    return (f'<div class="dbg-term" data-dbg-term="{len(rows)}" role="status"><b>{html.escape(t["bar"].format(list=lst))}</b>'
            f'<span class="how">{html.escape(t["bar_how"])}</span></div>')


def desk_bar(h, data_dir, lang="en", now=None):
    """The dashboard page → with the strip right under <main>. Nothing pending or no <main> — the page as it was."""
    try:
        if "data-dbg-term=" in h or "<main>" not in h:
            return h
        b = bar(data_dir, lang, now)
        return h.replace("<main>", "<main>" + b, 1) if b else h
    except Exception:  # noqa: BLE001
        return h
