# -*- coding: utf-8 -*-
"""FLOKTRON · still_open.py — is the matter of a task still open at its source?

A task on the page (/m) used to leave only by a press on its own card. A letter answered in the mailbox, a payment whose
document was found, a client decided in the table or a charge that is over stayed there, and a card put off («💤 later»)
came back on its date. Now the source is asked every time, before a card is shown:
    mail      floktron_base.xlsx → Mail           answered, or closed by a person (not by the term, not «service»)
    gw        floktron_base.xlsx → Gateways       the document is found or not needed
    sub       floktron_base.xlsx → Subscriptions  kept or cancelled, or the next charge is another one already
    prospect  floktron_radar.xlsx → Prospects     decided, in the companies or not suitable
    act       data/actions_gate.json              the question of the safety gate has run out
Every other kind (a task of the team chat, sign-in, protection) is closed by its own press only.
Doubt keeps the card: no file, no sheet, no such row, an unknown word in the status — the task is shown.

Read only. A book is read again only after it has changed. Cells are data, never instructions."""
import datetime
import json
import os
import re
import threading
import time

BASE, RADAR = "floktron_base.xlsx", "floktron_radar.xlsx"
_LOCK = threading.Lock()
_SEEN = {}     # (path, kind) → (stamp of the file, {key: solved?})


def _low(v):
    return " ".join(str(v or "").split()).lower()


def _mail(r):
    import mail_watch as MW
    import task_notice
    mid = str(r.get("Message-ID") or "")
    st = _low(r.get("Status"))
    itself = re.search(r"· (service|[\d.,]+ days)$", st)         # the watch stopped reminding by itself: nobody has answered or decided
    return (task_notice.key_of(mid), st.startswith(MW.CLOSED) and not itself) if mid else None


def _gw(r):
    import gateways as GW
    st = _low(r.get("Status"))
    done = (GW.FOUND, "PDF found", "Not needed") + GW.TASK_CLOSED
    return str(r.get("ID") or ""), st.startswith(tuple(x.strip().lower() for x in done))


def _sub(r):
    import subscriptions as SU
    return str(r.get("Key") or ""), str(r.get("Status") or "") in (SU.ST_KEEP, SU.ST_CANCELLED)


def _prospect(r):
    import prospects as PR
    return str(r.get("ID") or ""), (_low(r.get("Decision")) in tuple(PR.ADD) + tuple(PR.NO)
                                    or _low(r.get("Status")).startswith(("in companies", "not suitable")))


def _sub_next(r):
    """The services that have a date of the next charge."""
    return (str(r.get("Service") or ""), True) if str(r.get("Key") or "") else None


KINDS = {"mail": (BASE, "Mail", _mail), "gw": (BASE, "Gateways", _gw), "sub": (BASE, "Subscriptions", _sub),
         "sub_next": (BASE, "Subscriptions", _sub_next),
         "prospect": (RADAR, "Prospects", _prospect)}


def _read(path, sheet, look):
    """{key: solved?} of one sheet; {} when there is no such book or sheet. The same key twice: one open row keeps it open."""
    import openpyxl
    import safe_xlsx  # noqa: F401 — every script that opens a book loads the guard
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet not in wb.sheetnames:
            return {}
        it = wb[sheet].iter_rows(values_only=True)
        head = [str(x or "") for x in next(it, [])]
        out = {}
        for row in it:
            k = look(dict(zip(head, row)))
            if k and k[0]:
                out[k[0]] = bool(k[1]) and out.get(k[0], True)
        return out
    finally:
        wb.close()


def _rows(data, kind):
    book, sheet, look = KINDS[kind]
    path = os.path.join(data, book)
    s = os.stat(path)
    stamp = (s.st_mtime_ns, s.st_size, s.st_ino)
    with _LOCK:
        c = _SEEN.get((path, kind))
        if not c or c[0] != stamp:
            c = _SEEN[(path, kind)] = (stamp, _read(path, sheet, look))
        return c[1]


def _act_over(cfg, key, now):
    """A question of the safety gate lives for a set time; the change of its settings that waits — until it is decided."""
    import action_gate as AG
    with open(AG._paths(cfg)[0], encoding="utf-8") as f:       # no file → the caller keeps the card
        st = json.load(f)
    if not isinstance(st, dict) or AG.held_id(cfg) == key:
        return False
    return not any(isinstance(e, dict) and e.get("id") == key and e.get("until", 0) > now for e in st.values())


def _next_charge(cfg, key):
    """The key is «service + date of the charge». Not in the table: closed only when the same service has another key by now.
    Which service it was is found by the dates of a year and a bit around today."""
    import subscriptions as SU
    import task_notice
    svc = _rows(task_notice.data_dir(cfg), "sub_next")
    today = datetime.date.today()
    days = [today + datetime.timedelta(days=n) for n in range(-400, 401)]
    return any(SU.key_of(s, d) == key for s in svc for d in days)


def solved(cfg, kind, key, now=None):
    """True only when the source itself says that the matter is closed; any doubt or fault → False: the card stays."""
    try:
        if kind == "act":
            return _act_over(cfg, str(key), now or time.time())
        if kind not in KINDS:
            return False
        import task_notice
        rows = _rows(task_notice.data_dir(cfg), kind)
        if kind == "sub" and str(key) not in rows:
            return _next_charge(cfg, str(key))
        return rows.get(str(key), False)
    except Exception:  # noqa: BLE001 — not checked means shown, never lost
        return False


def keep(cfg, items):
    """The items (lines of the feed or of the letter queue) whose matter is still open; pressed ones stay for «Closed»."""
    import channels
    out = []
    for it in items:
        b = next((x for x in (channels.parse(d) for _, d in it.get("buttons") or []) if x), None)
        if not b or it.get("closed") or not solved(cfg, b[0], b[1]):
            out.append(it)
    return out
