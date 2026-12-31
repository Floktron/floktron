# -*- coding: utf-8 -*-
"""One order for every list on the pages of the crew: what waits for a decision is on top, inside a group the new ones
come first, what is finished lies folded at the bottom.

    waiting(rows, ts)    — what waits longer than OLD_DAYS first (the longest wait on top), then from the new to the old
    more(cfg, items)     — the first SHOW items, the rest folded under «More · N»
    done(cfg, items)     — everything finished in one folded green line
    row(...)             — a card folded to one line: a colour, a name, a small line and a value on the right

Only the order and the folding: what a person may see is decided by the page before it calls this module."""
import datetime
import time
from html import escape

import channels as C

OLD_DAYS = 3                       # longer than this nobody has decided: red and on top
SHOW = 3                           # items of one group on the page, the rest is folded
T = {"en": dict(more="More", done="Done", today="today", yday="yesterday", days=("{n} day", "{n} days", "{n} days"), wait="Waiting for a decision", asked="Waiting for an answer",
                paid="Paid", unpaid="Not paid", ok="Approved", nosub="Not submitted", sub="Waiting for a check", pay="Waiting for pay", none="Not begun", work="In work", no="Remark", over="overdue"),
     "ru": dict(more="Ещё", done="Готово", today="сегодня", yday="вчера", days=("{n} день", "{n} дня", "{n} дней"), wait="Ждут решения", asked="Ожидается ответ",
                paid="Оплачены", unpaid="Не оплачены", ok="Утверждено", nosub="Не подано", sub="Ждут проверки", pay="Ждут оплаты", none="Не начато", work="В работе", no="Замечание", over="просрочен"),
     "lv": dict(more="Vēl", done="Gatavs", today="šodien", yday="vakar", days=("{n} diena", "{n} dienas", "{n} dienas"), wait="Gaida lēmumu", asked="Gaida atbildi",
                paid="Apmaksāti", unpaid="Nav apmaksāti", ok="Apstiprināts", nosub="Nav iesniegts", sub="Gaida pārbaudi", pay="Gaida izmaksu", none="Nav sākts", work="Darbā", no="Piezīme", over="kavēts")}

CSS = ("""
details.odz:not(.cj):not(.card):not(.pj){margin:0 0 8px}details.odz:not(.cj):not(.card):not(.pj)>summary,details.odr:not(.cj):not(.card):not(.pj)>summary{list-style:none;cursor:pointer;color:var(--ink)}details.odz:not(.cj):not(.card):not(.pj)>summary::-webkit-details-marker,details.odr:not(.cj):not(.card):not(.pj)>summary::-webkit-details-marker{display:none}
details.odz:not(.cj):not(.card):not(.pj)>summary{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:0 0 8px;padding:12px 14px;border:1px solid var(--line);border-radius:12px;background:var(--card);font-weight:700;font-size:16px}
details.odz:not(.cj):not(.card):not(.pj)>summary::after,details.odr:not(.cj):not(.card):not(.pj)>summary::after{content:'▾';flex:none;color:var(--mut)}details.odz:not(.cj):not(.card):not(.pj)[open]>summary::after,details.odr:not(.cj):not(.card):not(.pj)[open]>summary::after{content:'▴'}
details.odz:not(.cj):not(.card):not(.pj).end{margin-top:16px}.odn{float:right;min-width:24px;padding:1px 8px;border-radius:99px;background:#c53030;color:#fff;text-align:center}details.odz:not(.cj):not(.card):not(.pj).end>summary{color:var(--ok)}.odh{display:flex;justify-content:space-between;gap:10px;font-weight:700;font-size:16px;margin:16px 2px 7px;color:var(--ink)}
details.odr:not(.cj):not(.card):not(.pj){border:1px solid var(--line);border-left:7px solid #c3c8ce;border-radius:12px;background:var(--card);margin:0 0 7px}details.odr:not(.cj):not(.card):not(.pj).R{border-left-color:#c53030}details.odr:not(.cj):not(.card):not(.pj).Y{border-left-color:#f2b01e}details.odr:not(.cj):not(.card):not(.pj).V{border-left-color:#8B5CF6}details.odr:not(.cj):not(.card):not(.pj).B{border-left-color:#2563c9}details.odr:not(.cj):not(.card):not(.pj).G{border-left-color:#4A9928}
details.odr:not(.cj):not(.card):not(.pj)>summary{display:flex;align-items:center;gap:10px;min-height:56px;margin:0;padding:9px 12px}.odr>summary>span{flex:1;min-width:0;overflow-wrap:anywhere}.odr>summary b{font-size:17px}.odr>summary small{display:block;color:var(--mut);font-size:14px}.odr>summary em{flex:none;font-style:normal;font-weight:700;white-space:nowrap}.odr.R>summary em{color:var(--bad)}
.odr>.card{border:0;border-top:1px solid var(--line);border-radius:0;margin:0;background:none}""").strip()


def tx(cfg):
    return T.get(C.lang_of(cfg)) or T["en"]


def days(ts, now=None):
    """Whole calendar days since a moment; no moment — 0."""
    if not ts:
        return 0
    now = datetime.date.fromtimestamp(now or time.time())
    return max(0, (now - datetime.date.fromtimestamp(ts)).days)


def late(ts, now=None):
    return days(ts, now) > OLD_DAYS


def waiting(rows, ts, now=None):
    """What waits: the forgotten first, the longest wait on top; then the new ones before the old ones."""
    L = sorted(rows, key=lambda r: ts(r) or 0, reverse=True)
    old = [r for r in L if late(ts(r), now)]
    return old[::-1] + [r for r in L if not late(ts(r), now)]


def age(cfg, ts, now=None):
    """«today», «yesterday», «5 days»."""
    t, n = tx(cfg), days(ts, now)
    if n < 2:
        return t["yday"] if n else t["today"]
    if C.lang_of(cfg) == "ru":
        k = 2 if 11 <= n % 100 <= 14 else 0 if n % 10 == 1 else 1 if 2 <= n % 10 <= 4 else 2
    else:
        k = 0 if C.lang_of(cfg) == "lv" and n % 10 == 1 and n % 100 != 11 else 1
    return t["days"][k].format(n=n)


def head(title, n):
    """The name of a group and how many it has. The names come from the texts of the program."""
    return f'<div class="odh"><span>{escape(title)}</span><span>{n}</span></div>'


def fold(title, items, cls=""):
    """Items under one closed line «title · N»."""
    items = [x for x in items if x]
    return bundle(title, "".join(items), len(items), cls)


def bundle(title, inner, n, cls=""):
    return f'<details class="odz{" " + cls if cls else ""}"><summary>{escape(title)} · {n}</summary>{inner}</details>' if n > 0 else ""


def more(cfg, items, show=SHOW):
    items = [x for x in items if x]
    return "".join(items[:show]) + fold(tx(cfg)["more"], items[show:])


def done(cfg, items, title=""):
    return fold("✓ " + (title or tx(cfg)["done"]), items, "end")


def group(cfg, title, items):
    """A group that is not finished: its name, the first items, the rest folded."""
    items = [x for x in items if x]
    return head(title, len(items)) + more(cfg, items) if items else ""


def row(cls, name, sub, right, inner):
    """A card folded to one line; a press opens it with its buttons."""
    return (f'<details class="odr {cls}"><summary><span><b>{escape(str(name))}</b><small>{escape(str(sub))}</small></span>'
            + (f'<em>{escape(str(right))}</em>' if right else "") + f'</summary>{inner}</details>')
