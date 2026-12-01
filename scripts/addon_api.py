# -*- coding: utf-8 -*-
"""FLOKTRON · addon_api.py — what an add-on of your own may lean on (docs/ADDONS.md).

An add-on (my_addons/<name>/run.py) is started by scripts/addons.py as its own process. This module is the small,
stable door between the add-on and FLOKTRON: it reads, and it writes only into the add-on's own folder.

    import os, sys
    sys.path.insert(0, os.environ["FLOKTRON_SCRIPTS"])
    import addon_api as F

    rows = F.sheet("Tasks")                     # rows of a sheet of the base — read only
    F.card("Orders", [f"Open tasks: {len(rows)}"])   # a card on the dashboard
    F.write("report.txt", "…")                  # a file in data/addons/<name>/

    F.dry()        True in a trial run (`addons.py try`) — do not send or change anything outside
    F.setting("company.name")                   # a few plain settings, nothing secret

There is no function here that sends mail, changes the base or reads a password, and there will not be one: mail
goes only through scripts/mail/send.py with its own checks. The functions of this module keep their names and
meaning between releases; everything else in scripts/ may change with any update.

Standard library + openpyxl (already installed with FLOKTRON).
"""
import json
import os
import re
import sys

if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SETTINGS = ("company.name", "company.language", "company.timezone", "company.country")
BOOKS = ("floktron_base.xlsx", "floktron_radar.xlsx", "floktron_content.xlsx")
NAME_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,60}$")
MAX_ROWS = 20000


def _env(key):
    v = os.environ.get(key, "")
    if not v:
        raise RuntimeError(f"{key} is not set — an add-on is started by scripts/addons.py (try: python3 scripts/addons.py try <name>)")
    return v


def name():
    return _env("FLOKTRON_ADDON")


def dry():
    """True in a trial run: read and compute, but send nothing and change nothing outside your own folder."""
    return os.environ.get("FLOKTRON_DRY", "") == "1"


def out_dir():
    """data/addons/<name>/ — the add-on's own folder."""
    d = _env("FLOKTRON_ADDON_OUT")
    os.makedirs(d, exist_ok=True)
    return d


def sheet(title, book="floktron_base.xlsx"):
    """The rows of one sheet as a list of dicts (first row = column names). Read only: the file is not changed.
    No such book or sheet → an empty list."""
    if book not in BOOKS:
        raise ValueError("book")
    path = os.path.join(_env("FLOKTRON_DATA"), book)
    if not os.path.isfile(path):
        return []
    import openpyxl
    import safe_xlsx  # noqa: F401 — the formula guard of FLOKTRON stays on in an add-on's process too
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if title not in wb.sheetnames:
            return []
        rows = wb[title].iter_rows(values_only=True)
        head = [str(c).strip() if c is not None else "" for c in next(rows, [])]
        out = []
        for i, r in enumerate(rows):
            if i >= MAX_ROWS:
                break
            if any(c not in (None, "") for c in r):
                out.append({h: c for h, c in zip(head, r) if h})
        return out
    finally:
        wb.close()


def setting(key):
    """One of a few plain settings of config.yaml (company name, language, time zone, country). Anything else → None."""
    if key not in SETTINGS:
        return None
    try:
        import yaml
        with open(os.path.join(_env("FLOKTRON_ROOT"), "config", "config.yaml"), encoding="utf-8") as f:
            cur = yaml.safe_load(f) or {}
    except Exception:  # noqa: BLE001 — no config: no setting
        return None
    for part in key.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur if isinstance(cur, (str, int, float)) else None


def write(filename, text):
    """Write a text file into the add-on's own folder (a plain file name, no folders). → the path"""
    if not NAME_RX.match(filename):
        raise ValueError("filename")
    path = os.path.join(out_dir(), filename)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    import durable
    durable.replace(tmp, path)
    return path


def card(title, lines, links=None):
    """A card on the dashboard: a title, up to 8 short lines of text and up to 4 https links
    [{"label": "…", "url": "https://…"}]. Text only — no HTML; the dashboard shows it as written."""
    body = dict(title=str(title)[:60], lines=[str(x)[:160] for x in list(lines)[:8]],
                links=[dict(label=str(x.get("label", ""))[:40], url=str(x.get("url", ""))[:500]) for x in list(links or [])[:4]])
    return write("card.json", json.dumps(body, ensure_ascii=False, indent=1))
