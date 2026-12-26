# -*- coding: utf-8 -*-
"""One look of a tile on every page of /m: the same height, frame, icon and name. No page draws tiles of its own kind.

The number is only what waits for a decision (or has not been read) of the person who looks: 0 — no number. Amounts go
under the name in small letters. The order on a page: «← Back», the title, about four main tiles, a line, the rest, the guide."""
from html import escape

BACK = {"en": "← Back", "ru": "← Назад", "lv": "← Atpakaļ"}
LINE = None        # in a list of tiles: above — the main ones, below — the rest
CSS = """.fkp{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;margin:12px 0}
.fkpt{box-sizing:border-box;display:flex;align-items:center;gap:14px;width:100%;min-height:88px;margin:0;padding:6px 18px;border:2px solid var(--line,#d8dde3);border-radius:16px;background:var(--card,#fff);color:var(--ink,#1c2530);font-family:inherit;text-align:left;text-decoration:none;line-height:1.2;cursor:pointer;list-style:none;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent}
.fkpt:hover{border-color:#8B5CF6}.fkpt:focus-visible{outline:3px solid #8B5CF6;outline-offset:2px}summary.fkpt::-webkit-details-marker{display:none}
.fkpt>i{flex:none;width:36px;font-size:30px;font-style:normal;font-weight:400;line-height:1;text-align:center}
.fkpt>span{flex:1;min-width:0;font-size:21px;font-weight:700;overflow-wrap:break-word}.fkpt>span small{display:block;margin-top:3px;font-size:16px;font-weight:400;opacity:.75}
.fkpt>em{flex:none;padding:4px 13px;border-radius:99px;background:#3b7a1f;color:#fff;font-size:17px;font-weight:700;font-style:normal;line-height:1.3}.fkpt>em:empty{display:none}
.fkpt.da{background:#1A365D;border-color:#1A365D;color:#fff}.fkpt.da:hover{border-color:#8B5CF6}
.fkph{height:0;margin:18px 0;border:0;border-top:1px solid var(--line,#d8dde3)}.fkpz,h2.fkpz{margin:14px 0 12px;font-size:24px;font-weight:700;line-height:1.2;color:var(--ink,#1c2530);text-transform:none;letter-spacing:0}
@media(min-width:900px){.fkp{grid-template-columns:repeat(2,minmax(0,1fr))}}@media print{.fkp,.fkph{display:none}}"""


def tile(icon, name, href="", n=0, sub="", main=False, attr="", num_attr="", tag=""):
    """One tile. Without an address — a button with its action in attr. num_attr keeps the place of a number that a script changes."""
    k = tag or ("a" if href else "button")
    return (f'<{k} class="fkpt{" da" if main else ""}"' + (f' href="{escape(href, True)}"' if href else ' type="button"' if k == "button" else "") + (" " + attr if attr else "")
            + f'><i aria-hidden="true">{escape(icon)}</i><span>{escape(name)}' + (f"<small>{escape(sub)}</small>" if sub else "") + "</span>"
            + (f'<em{" " + num_attr if num_attr else ""}>{int(n) or ""}</em>' if n or num_attr else "") + f"</{k}>")


def named(text, href="", **kw):
    """«📌 New entry» → a tile: the first word is the icon."""
    icon, _, name = str(text).partition(" ")
    return tile(icon, name, href, **kw) if name else tile("", icon, href, **kw)


def grid(items, css=True, attr=""):
    """Tiles in a grid; LINE — the line between the main ones and the rest. Empty places drop out."""
    out, cur = [], []
    for x in list(items) + [LINE]:
        if x is LINE:
            if cur:
                out.append(f'<div class="fkp"{" " + attr if attr else ""}>' + "".join(cur) + "</div>")
            cur = []
        elif x:
            cur.append(x)
    return (f"<style>{CSS}</style>" if css else "") + '<hr class="fkph">'.join(out)


def title(text):
    return f'<h2 class="fkpz">{text}</h2>'
