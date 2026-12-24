# -*- coding: utf-8 -*-
"""
FLOKTRON · debugger_terms.py — a debugger's access never ends silently (1.1.30).

A trusted debugger (scripts/debuggers.py) is on the list until an end date. Before 1.1.30 the date simply passed: the
person was off the list and nobody was told. Now:

  • WARN_DAYS (3) days before the end the manager — the one who put the person on the list — gets one Telegram message
    with two buttons, «Extend» and «Do not extend», and one more on the last day while there is no answer;
  • all that time a strip stays on top of the dashboard and of the manager's own phone page. It is not a notification
    that can be swiped away: it is there until the manager answers or the date passes;
  • «Extend» moves the end date by `telegram.debuggers.days` (30) from the old one, 365 days ahead at most;
  • «Do not extend» or no answer — the access ends on its date, as before. The end is written to the journal and the
    manager is told once. A person whose date has passed is put on the list again only with /debugger add (a new link).

Nothing here gives a debugger anything new: the level, the chat and the limits of scripts/debuggers.py stay as they are.
The list is written only through debuggers.load / debuggers.save, under its lock, so the rights guard seals every change.
The strip only shows; an answer is taken in the manager's own Telegram chat, where the person was put on the list.
"""
import datetime
import html

import debuggers

WARN_DAYS, MAX_AHEAD, OLD_DAYS = 3, 365, 30
DAY = "%Y-%m-%d"

TEXT = {
    "en": dict(
        soon="⏳ Debugger №{n} {name} (level {level}): the access ends {until} — {left}.\nExtend it? Without an answer "
             "it ends on that date by itself.",
        b_yes="✅ Extend for {days} days", b_no="⛔ Do not extend",
        extended="✅ {name}: the access is extended until {until}.",
        declined="⛔ {name}: not extended. The access ends {until}.",
        ended="⛔ Debugger №{n} {name}: the access ended {until} and was not extended. The bot no longer answers them. "
              "To let them in again: /debugger add <name> [level] [days].",
        stale="This question is closed already. /debuggers shows the list.",
        today="today is the last day", tomorrow="1 day left", days="{d} days left",
        bar="⏳ Debugger access ends soon: {list}.", bar_one="№{n} {name} — until {until}",
        bar_how="Answer in Telegram: «Extend» or «Do not extend» under the bot's message, or /debugger extend <n>. "
                "Without an answer the access ends by itself.",
        usage="/debugger extend <n> [days]"),
    "ru": dict(
        soon="⏳ Отладчик №{n} {name} (уровень {level}): допуск заканчивается {until} — {left}.\nПродлить? Без ответа "
             "он закончится в этот день сам.",
        b_yes="✅ Продлить на {days} дн.", b_no="⛔ Не продлевать",
        extended="✅ {name}: допуск продлён до {until}.",
        declined="⛔ {name}: не продлён. Допуск закончится {until}.",
        ended="⛔ Отладчик №{n} {name}: допуск закончился {until} и не был продлён. Бот ему больше не отвечает. "
              "Впустить снова: /debugger add <имя> [уровень] [дни].",
        stale="Этот вопрос уже закрыт. Список: /debuggers.",
        today="сегодня последний день", tomorrow="остался 1 день", days="осталось дней: {d}",
        bar="⏳ Скоро закончится допуск отладчика: {list}.", bar_one="№{n} {name} — до {until}",
        bar_how="Ответьте в Telegram: «Продлить» или «Не продлевать» под сообщением бота, либо /debugger extend <n>. "
                "Без ответа допуск закончится сам.",
        usage="/debugger extend <n> [дни]"),
    "lv": dict(
        soon="⏳ Atkļūdotājs №{n} {name} (līmenis {level}): pieeja beidzas {until} — {left}.\nPagarināt? Bez atbildes "
             "tā šajā dienā beigsies pati.",
        b_yes="✅ Pagarināt par {days} d.", b_no="⛔ Nepagarināt",
        extended="✅ {name}: pieeja pagarināta līdz {until}.",
        declined="⛔ {name}: nav pagarināta. Pieeja beigsies {until}.",
        ended="⛔ Atkļūdotājs №{n} {name}: pieeja beidzās {until} un netika pagarināta. Bots viņam vairs neatbild. "
              "Ielaist atkal: /debugger add <vārds> [līmenis] [dienas].",
        stale="Šis jautājums jau ir slēgts. Saraksts: /debuggers.",
        today="šodien pēdējā diena", tomorrow="palikusi 1 diena", days="palikušas dienas: {d}",
        bar="⏳ Drīz beigsies atkļūdotāja pieeja: {list}.", bar_one="№{n} {name} — līdz {until}",
        bar_how="Atbildiet Telegram: «Pagarināt» vai «Nepagarināt» zem bota ziņas, vai /debugger extend <n>. "
                "Bez atbildes pieeja beigsies pati.",
        usage="/debugger extend <n> [dienas]"),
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


def buttons(row, lang, days=debuggers.DAYS):
    """The two buttons under the manager's message. The data names the line and the date the question is about."""
    t, tail = T(lang), f"{int(row['n'])}:{str(row['until']).replace('-', '')}"
    return [[{"text": t["b_yes"].format(days=int(days)), "callback_data": "dg:x:" + tail}],
            [{"text": t["b_no"], "callback_data": "dg:n:" + tail}]]


def parse(data):
    """«dg:x:3:20270102» → ('x', 3, '2027-01-02'), anything else → None."""
    parts = str(data or "").split(":")
    if len(parts) != 4 or parts[0] != "dg" or parts[1] not in ("x", "n") or not parts[2].isdigit() \
            or not (parts[3].isdigit() and len(parts[3]) == 8):
        return None
    return parts[1], int(parts[2]), f"{parts[3][:4]}-{parts[3][4:6]}-{parts[3][6:]}"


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
