# -*- coding: utf-8 -*-
"""FLOKTRON · connections.py — 0.59: an outside accounting program or service sees only what the manager gives it.

An accounting program, a service that reads invoices, an AI assistant with its own connector: each one is a
CONNECTION. A safe channel (HTTPS, a connector) keeps the data from being read or changed on the way — it does not
decide what the service may see, and it does not make what comes back true. That is done here:

  * a white list: no connection in data/connections/connections.json — nothing leaves for it;
  * rights given by the manager, NOTHING by default: which area (supplier invoices, bank statement lines, the
    supplier list), which fields, which months, read only — there is no right to write into FLOKTRON at all;
  * a term: 90 days by default, then the connection stops until the manager renews it;
  * nothing is «open» for the service: it gets a PACKAGE — a folder with the files and manifest.json (rows, period,
    SHA-256 of every file). Dry run first, --apply writes;
  * a journal of every exchange (data/connections/journal.jsonl): time, connection, what, how many rows, the SHA-256
    of the package, who. Every line carries the fingerprint of the line before, so a line cut out or changed
    afterwards is found by `verify` (a plain chain of fingerprints in a file — no blockchain, no network);
  * off in one command, with the list of everything this service has received — for the letter asking it to
    delete the data.

What a service sends back (0.60) is UNTRUSTED input: `answer` reads the files it put into
data/connections/in/<CN-id>/ and puts every line into a QUARANTINE — nothing reaches the base until the manager
presses ✅. A line about an invoice this service never received, an unknown column, a changed amount, number or
date, and above all a changed supplier, registration number or bank account is shown as such; bank details from an
answer can never be accepted (as since 0.53: call the supplier, then `invoices.py --iban-ok`).
No network, no AI, standard library (+ openpyxl, already used by FLOKTRON, to read the base).

Usage (on the company computer — whoever runs it is the manager):
    python3 scripts/connections.py add "TEST Books SIA · FICTIONAL" --reg 40000000000 --country LV --via file \\
        --stored-in EU --dpa yes --mfa yes --limits yes --incidents yes --deletion yes --audit unknown --person anna
    python3 scripts/connections.py grant CN-0001 invoices [--fields supplier,number,date,total,pdf] [--months 2]
    python3 scripts/connections.py revoke CN-0001 invoices
    python3 scripts/connections.py list
    python3 scripts/connections.py export CN-0001 [--apply]          # the package; dry run without --apply
    python3 scripts/connections.py renew CN-0001 [--days 90]
    python3 scripts/connections.py off CN-0001                        # stops it; prints what it ever received
    python3 scripts/connections.py verify                             # is the journal whole?
    python3 scripts/connections.py journal [--from 2026-01-01] [--to 2026-12-31] [--out journal.csv]
    python3 scripts/connections.py grant CN-0001 invoices --answers   # 0.60: it may also send answers back
    python3 scripts/connections.py answer CN-0001 [--apply]           # read its answers into the quarantine
    python3 scripts/connections.py quarantine                         # what waits for you
    python3 scripts/connections.py accept Q-0001 | reject Q-0001
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import durable  # noqa: E402

DATA = os.path.join(ROOT, "data")
VIA = ("file", "key", "assistant")
ANSWERS = ("yes", "no", "unknown")
# the 8 questions before a connection (docs/CONNECTIONS.md) — an informed decision of the manager, not a ban
QUESTIONS = [
    ("registry", "Is the company in an open business register (name, reg. no., country)?"),
    ("stored_in", "Where does the service keep the data — in the EU or outside?"),
    ("dpa", "Is there a data processing agreement (DPA) with the service?"),
    ("mfa", "Does your login to the service use two-factor sign-in?"),
    ("limits", "Can rights be limited on their side (read only, only your company)?"),
    ("incidents", "Do they say how and when they report an incident?"),
    ("deletion", "Can you take your data back and have it deleted when you leave?"),
    ("audit", "Is there an independent security check (e.g. ISO/IEC 27001 or an auditor's report)?"),
]
# EU restrictive measures are the company's own check; this only warns (docs/CONNECTIONS.md)
SANCTIONS_WARN = {"RU", "BY"}

# What an area can give. Anything not listed here can never be given: mail, team chat, work time, cameras,
# voice, keys, people's contacts, the base as a whole.
AREAS = {
    "invoices": {
        "fields": {"id": "ID", "supplier": "Supplier", "reg": "Reg. / VAT no.", "type": "Type", "number": "Document no.",
                   "date": "Date", "due": "Due", "net": "Net", "vat": "VAT", "total": "Total", "currency": "Currency",
                   "status": "Status", "paid": "Payment in statement", "pdf": None},
        "default": ["id", "supplier", "reg", "type", "number", "date", "due", "net", "vat", "total", "currency", "status"],
        "note": "only invoices the manager let through: never «On hold», «not ordered» or test rows",
    },
    "statements": {
        "fields": {"date": "date", "counterparty": "cp", "details": "details", "amount": "amount", "currency": "cur"},
        "default": ["date", "counterparty", "amount", "currency"],
        "note": "payments out of your own account only (invoices.our_iban); money in and private statements are skipped",
    },
    "payees": {
        "fields": {"supplier": "supplier", "reg": "reg", "trusted": "trusted", "iban": "ibans"},
        "default": ["supplier", "reg"],
        "note": "the supplier list; bank accounts only if you tick «iban» (a service that prepares payments)",
    },
}
DEFAULT_DAYS = 90


# ---------------------------------------------------------------- files

def paths(data=DATA):
    base = os.path.join(data, "connections")
    return dict(dir=base, list=os.path.join(base, "connections.json"), journal=os.path.join(base, "journal.jsonl"),
                out=os.path.join(base, "out"), inbox=os.path.join(base, "in"), quarantine=os.path.join(base, "quarantine.json"))


def load(data=DATA):
    try:
        with open(paths(data)["list"], encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(conns, data=DATA):
    p = paths(data)
    os.makedirs(p["dir"], exist_ok=True)
    tmp = p["list"] + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(conns, f, ensure_ascii=False, indent=1, sort_keys=True)
    durable.replace(tmp, p["list"])
    try:
        os.chmod(p["list"], 0o600)
    except OSError:
        pass


def today_of(a):
    return dt.date.fromisoformat(a.today) if getattr(a, "today", None) else dt.date.today()


def now_iso():
    return dt.datetime.now().replace(microsecond=0).isoformat()


# ---------------------------------------------------------------- journal: a chain of fingerprints

def _line_hash(prev, entry):
    body = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev + "\n" + body).encode("utf-8")).hexdigest()


def read_journal(data=DATA):
    out = []
    try:
        with open(paths(data)["journal"], encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        out.append({"_bad": n})
    except OSError:
        pass
    return out


def journal(data, **entry):
    """Append one line: entry + prev (fingerprint of the line before) + h (fingerprint of this line)."""
    p = paths(data)
    os.makedirs(p["dir"], exist_ok=True)
    lines = read_journal(data)
    prev = lines[-1].get("h", "") if lines else ""
    entry = {"ts": entry.pop("ts", None) or now_iso(), **entry}
    rec = {**entry, "prev": prev}
    rec["h"] = _line_hash(prev, {k: v for k, v in rec.items() if k != "h"})
    with open(p["journal"], "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return rec


def verify(data=DATA):
    """→ (ok, message). A line removed, changed or put in between breaks the chain at that place."""
    lines, prev = read_journal(data), ""
    for n, rec in enumerate(lines, 1):
        if "_bad" in rec:
            return False, f"line {n}: not readable"
        if rec.get("prev") != prev:
            return False, f"line {n}: the line before it is not the one it was written after (removed or changed?)"
        if rec.get("h") != _line_hash(prev, {k: v for k, v in rec.items() if k != "h"}):
            return False, f"line {n}: changed after it was written"
        prev = rec["h"]
    return True, f"{len(lines)} lines, the chain is whole"


# ---------------------------------------------------------------- the white list and rights

def next_id(conns):
    n = max([int(k.split("-")[1]) for k in conns if k.startswith("CN-") and k.split("-")[1].isdigit()] or [0])
    return f"CN-{n + 1:04d}"


def state(c, today):
    """active / expired / off"""
    if c.get("status") == "off":
        return "off"
    try:
        if dt.date.fromisoformat(c.get("until", "")) < today:
            return "expired"
    except ValueError:
        return "expired"
    return "active"


def warnings(c):
    w = []
    if (c.get("country") or "").upper() in SANCTIONS_WARN:
        w.append("country on the EU restrictive-measures watch list — check the sanctions lists before you connect")
    ans = c.get("answers") or {}
    if ans.get("stored_in") not in ("EU",):
        w.append("data stored outside the EU or unknown — transfers outside the EU need a legal basis (GDPR ch. V)")
    if ans.get("dpa") != "yes":
        w.append("no data processing agreement — give it fictional data only until there is one")
    for k in ("mfa", "limits", "incidents", "deletion"):
        if ans.get(k) == "no":
            w.append(f"«{k}»: no — {dict(QUESTIONS)[k]}")
    return w


def add(a, data=DATA):
    conns = load(data)
    if a.via not in VIA:
        raise SystemExit(f"--via must be one of {', '.join(VIA)}")
    cid = next_id(conns)
    t = today_of(a)
    c = dict(name=a.name.strip()[:120], reg=(a.reg or "").strip()[:40], country=(a.country or "").strip().upper()[:2],
             via=a.via, person=(a.person or "").strip()[:40], added=t.isoformat(),
             until=(t + dt.timedelta(days=a.days)).isoformat(), status="active", grants={},
             answers={"registry": a.registry, "stored_in": (a.stored_in or "unknown"), "dpa": a.dpa, "mfa": a.mfa,
                      "limits": a.limits, "incidents": a.incidents, "deletion": a.deletion, "audit": a.audit})
    conns[cid] = c
    save(conns, data)
    journal(data, conn=cid, dir="admin", what="added", note=f"via {c['via']}, until {c['until']}, rights: none")
    print(f"{cid} added: {c['name']} · until {c['until']} · rights: NONE yet — give them with `grant`.")
    for w in warnings(c):
        print("  ⚠ " + w)
    return cid


def grant(a, data=DATA):
    conns = load(data)
    c = conns.get(a.id)
    if not c:
        raise SystemExit(f"{a.id}: not on the white list")
    if a.area not in AREAS:
        raise SystemExit(f"area must be one of {', '.join(AREAS)} — nothing else can be given")
    allowed = AREAS[a.area]["fields"]
    fields = [x.strip() for x in (a.fields.split(",") if a.fields else AREAS[a.area]["default"]) if x.strip()]
    bad = [x for x in fields if x not in allowed]
    if bad:
        raise SystemExit(f"{a.area}: unknown fields {', '.join(bad)}; possible: {', '.join(allowed)}")
    answers = bool(getattr(a, "answers", False))
    if answers and a.area != "invoices":
        raise SystemExit("answers are taken only about invoices (0.60)")
    if a.area == "invoices" and "id" not in fields:
        fields = ["id"] + fields                # an answer can only point at an invoice by our ID
    act = "read+answers" if answers else "read"
    c.setdefault("grants", {})[a.area] = {"fields": fields, "months": max(1, min(int(a.months), 24)), "action": act}
    save(conns, data)
    journal(data, conn=a.id, dir="admin", what=f"grant {a.area}", note=f"{act}: {','.join(fields)}; last {a.months} month(s)")
    print(f"{a.id}: {a.area} — {act}: {', '.join(fields)} · last {a.months} month(s). ({AREAS[a.area]['note']})"
          + ("\n  Answers go to the quarantine; nothing reaches your base without your ✅." if answers else ""))


def revoke(a, data=DATA):
    conns = load(data)
    c = conns.get(a.id)
    if not c or a.area not in (c.get("grants") or {}):
        raise SystemExit(f"{a.id}: has no right to {a.area}")
    del c["grants"][a.area]
    save(conns, data)
    journal(data, conn=a.id, dir="admin", what=f"revoke {a.area}")
    print(f"{a.id}: {a.area} taken back.")


def renew(a, data=DATA):
    conns = load(data)
    c = conns.get(a.id)
    if not c or c.get("status") == "off":
        raise SystemExit(f"{a.id}: not active — an «off» connection is added again, not renewed")
    c["until"] = (today_of(a) + dt.timedelta(days=a.days)).isoformat()
    save(conns, data)
    journal(data, conn=a.id, dir="admin", what="renewed", note=f"until {c['until']}")
    print(f"{a.id}: renewed until {c['until']}.")


def received(cid, data=DATA):
    return [r for r in read_journal(data) if r.get("conn") == cid and r.get("dir") == "out"]


def off(a, data=DATA):
    conns = load(data)
    c = conns.get(a.id)
    if not c:
        raise SystemExit(f"{a.id}: not on the white list")
    c["status"], c["grants"], c["off"] = "off", {}, today_of(a).isoformat()
    save(conns, data)
    journal(data, conn=a.id, dir="admin", what="off", note="all rights taken back")
    got = received(a.id, data)
    print(f"{a.id} {c['name']}: OFF. Everything it ever received ({len(got)} package(s)) — ask the service to delete it:")
    for r in got:
        print(f"  {r['ts'][:16]}  {r.get('what')}  rows {r.get('rows')}  sha256 {r.get('sha256', '')[:16]}…")


# ---------------------------------------------------------------- the package

def safe_cell(v):
    """Text from outside never becomes a formula in a spreadsheet the service opens."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _in_period(day, months, today):
    try:
        x = dt.date.fromisoformat(str(day)[:10])
    except ValueError:
        return False
    start = today.replace(day=1)                   # «months: 2» = this month and the one before
    for _ in range(max(0, months - 1)):
        start = (start - dt.timedelta(days=1)).replace(day=1)
    return start <= x <= today


def _cfg(path):
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except (OSError, ImportError):
        return {}


def rows_for(area, grant_, cfg, data, today):
    """→ (header, rows, files) for one area, only granted fields and months."""
    fields, months, inv = grant_["fields"], grant_["months"], cfg.get("invoices") or {}
    files = []
    if area == "invoices":
        import invoices_page
        folder, base = invoices_page.paths(cfg, data)
        src = [d for d in invoices_page.rows(base) if _in_period(d.get("Date"), months, today)]
        out = []
        for d in src:
            out.append([safe_cell(d.get(AREAS[area]["fields"][f])) for f in fields if f != "pdf"])
            if "pdf" in fields and d.get("File"):
                p = os.path.realpath(os.path.join(folder, unicodedata.normalize("NFC", str(d["File"]))))
                if p.startswith(os.path.realpath(folder) + os.sep) and p.lower().endswith(".pdf") and os.path.isfile(p):
                    files.append((p, f"{d.get('ID')}.pdf"))
        return [f for f in fields if f != "pdf"], out, files
    if area == "statements":
        import invoices
        folder = inv.get("statements") or os.path.join(data, "invoices", "statements")
        txns, _ = invoices.read_statements(folder, inv.get("our_iban") or "")
        txns = sorted((t for t in txns if _in_period(t["date"].isoformat(), months, today)), key=lambda t: t["date"])
        return fields, [[safe_cell(t["date"].isoformat() if f == "date" else f"{t['amount']:.2f}" if f == "amount"
                                   else t.get(AREAS[area]["fields"][f])) for f in fields] for t in txns], []
    if area == "payees":
        import invoices
        pp = inv.get("payees") or os.path.join(data, "invoices", "payees.json")
        out = []
        for _, e in sorted(invoices.load_payees(pp).items()):
            row = []
            for f in fields:
                v = e.get(AREAS[area]["fields"][f])
                row.append(safe_cell(" ".join(v) if isinstance(v, list) else ("yes" if v is True else "no" if v is False else v)))
            out.append(row)
        return fields, out, []
    return [], [], []


def _sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def export(a, data=DATA, cfg=None):
    conns = load(data)
    c = conns.get(a.id)
    today = today_of(a)
    cfg = cfg if cfg is not None else _cfg(a.config)
    if not c:
        journal(data, conn=a.id, dir="out", what="refused", note="not on the white list", rows=0) if a.apply else None
        raise SystemExit(f"{a.id}: not on the white list — nothing leaves")
    st = state(c, today)
    if st != "active" or not c.get("grants"):
        why = "switched off" if st == "off" else f"term ended {c.get('until')} — `renew` first" if st == "expired" else "no rights given"
        if a.apply:
            journal(data, conn=a.id, dir="out", what="refused", note=why, rows=0)
        raise SystemExit(f"{a.id}: {why} — nothing leaves")
    parts, total = [], 0
    for area, g in sorted(c["grants"].items()):
        head, rows, files = rows_for(area, g, cfg, data, today)
        parts.append((area, head, rows, files))
        total += len(rows)
        print(f"  {area}: {len(rows)} row(s), fields {', '.join(head)}" + (f", {len(files)} PDF" if files else "")
              + f" · last {g['months']} month(s)")
    if not a.apply:
        print(f"{a.id} {c['name']}: dry run — {total} row(s) would leave. Nothing written; add --apply.")
        return None
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.join(paths(data)["out"], a.id, stamp)
    os.makedirs(out, exist_ok=True)
    manifest = dict(connection=a.id, name=c["name"], made=now_iso(), today=today.isoformat(), files=[],
                    note="Made by FLOKTRON connections.py. Only what the manager granted; every file has its SHA-256.")
    for area, head, rows, files in parts:
        p = os.path.join(out, f"{area}.csv")
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(rows)
        manifest["files"].append(dict(name=f"{area}.csv", rows=len(rows), fields=head, sha256=_sha_file(p),
                                      months=c["grants"][area]["months"]))
        if files:
            os.makedirs(os.path.join(out, "pdf"), exist_ok=True)
            for src, name in files:
                dst = os.path.join(out, "pdf", name)
                shutil.copyfile(src, dst)
                manifest["files"].append(dict(name=f"pdf/{name}", sha256=_sha_file(dst)))
    for area, head, rows, files in parts:
        if area == "invoices" and "id" in head:
            k = head.index("id")
            c["sent"] = sorted(set(c.get("sent") or []) | {r[k] for r in rows if r[k]})[-5000:]
    save(conns, data)
    mp = os.path.join(out, "manifest.json")
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    pkg = _sha_file(mp)
    journal(data, conn=a.id, dir="out", what="package " + ",".join(x[0] for x in parts), rows=total, sha256=pkg,
            folder=os.path.relpath(out, data).replace(os.sep, "/"))
    print(f"{a.id}: package ready — {out}\n  {total} row(s), manifest sha256 {pkg}. Hand over this folder only.")
    return out


# ---------------------------------------------------------------- answers back: the quarantine (0.60)

ANSWER_MAX_BYTES = 2 * 1024 * 1024
ANSWER_MAX_ROWS = 5000
# what an answer may PROPOSE (the manager accepts or rejects each line)
PROPOSE = {"paid_on": "date", "booked": "yes/no", "booking_ref": "text", "vat_note": "text", "note": "text"}
# what an answer may REPEAT to show which invoice it means — must equal our row, otherwise it is shown as a mismatch
REPEAT = {"number": "Document no.", "date": "Date", "total": "Total"}
# what an answer may NEVER change — a different value is a STOP line that cannot be accepted
NEVER = {"supplier": "Supplier", "reg": "Reg. / VAT no.", "iban": None}
ALLOWED_COLS = {"id"} | set(PROPOSE) | set(REPEAT) | set(NEVER)


def qload(data=DATA):
    try:
        with open(paths(data)["quarantine"], encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def qsave(items, data=DATA):
    p = paths(data)["quarantine"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    durable.replace(tmp, p)


def _name_key(v):
    """The same key as invoices.payee_key for a name: any alphabet (0.68)."""
    import lookalike
    return lookalike.name_key(v)


def _key(v):
    """The same key as invoices.norm: letters and digits only, upper case."""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def _clean(v, n=200):
    return " ".join(str(v if v is not None else "").split())[:n]


def _read_answer(path):
    """→ list of dict rows (only text). Raises ValueError with the reason to refuse the whole file."""
    if os.path.getsize(path) > ANSWER_MAX_BYTES:
        raise ValueError("larger than 2 MB")
    low = path.lower()
    if low.endswith(".json"):
        with open(path, encoding="utf-8") as f:
            try:
                d = json.load(f)
            except RecursionError:
                raise ValueError("brackets nested too deep") from None
        rows = d.get("rows") if isinstance(d, dict) else d
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("JSON must be a list of rows (or {\"rows\": [...]})")
    elif low.endswith(".csv"):
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    else:
        raise ValueError("only .csv or .json")
    if len(rows) > ANSWER_MAX_ROWS:
        raise ValueError(f"more than {ANSWER_MAX_ROWS} rows")
    cols = {str(k).strip().lower() for r in rows for k in r if k is not None}
    bad = sorted(cols - ALLOWED_COLS)
    if bad:
        raise ValueError("unknown columns " + ", ".join(bad[:8]) + " — only " + ", ".join(sorted(ALLOWED_COLS)))
    return [{str(k).strip().lower(): _clean(v) for k, v in r.items() if k is not None} for r in rows]


def _ours(cfg, data):
    import invoices_page
    _, base = invoices_page.paths(cfg, data)
    return {str(d.get("ID")): d for d in invoices_page.rows(base)}, base


def _same(field, ours, theirs):
    if field == "total":
        try:
            return abs(float(str(ours).replace(",", ".")) - float(str(theirs).replace(",", "."))) < 0.005
        except ValueError:
            return False
    if field == "date":
        return str(ours)[:10] == str(theirs)[:10]
    norm = lambda s: re.sub(r"[\s\-/._]", "", str(s)).upper()  # noqa: E731
    return norm(ours) == norm(theirs)


def check_answer(cid, c, rows, ours, payee_ibans):
    """Every line → quarantine items (dicts without q/state). Nothing is changed here."""
    items, sent = [], set(c.get("sent") or [])
    for n, r in enumerate(rows, 1):
        rid = r.get("id", "")
        base = dict(conn=cid, inv=rid, line=n)
        if not rid or rid not in sent or rid not in ours:
            items.append(dict(base, kind="foreign", field="id", ours="", theirs=rid,
                              why="this service never received an invoice with this ID from you"))
            continue
        row = ours[rid]
        for f, col in REPEAT.items():
            if r.get(f) and not _same(f, row.get(col), r[f]):
                items.append(dict(base, kind="mismatch", field=f, ours=_clean(row.get(col)), theirs=r[f],
                                  why="differs from your own row — your row stays as it is"))
        for f, col in NEVER.items():
            if not r.get(f):
                continue
            if f == "iban":
                known = (payee_ibans.get(_key(row.get("Reg. / VAT no.")))
                         or payee_ibans.get("NAME:" + _name_key(row.get("Supplier"))) or [])
                if not r[f] or _key(r[f]) not in known:
                    items.append(dict(base, kind="stop", field=f, ours="(known accounts)", theirs=r[f][:6] + "…",
                                      why="a bank account from an answer is never taken — call the supplier on a number you already have"))
            elif not _same(f, row.get(col), r[f]):
                items.append(dict(base, kind="stop", field=f, ours=_clean(row.get(col)), theirs=r[f],
                                  why="supplier data from an answer is never taken"))
        for f, kind in PROPOSE.items():
            v = r.get(f)
            if not v:
                continue
            if kind == "date" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                items.append(dict(base, kind="mismatch", field=f, ours="", theirs=v, why="not a date YYYY-MM-DD"))
                continue
            if kind == "yes/no" and v.lower() not in ("yes", "no", "true", "false", "1", "0"):
                items.append(dict(base, kind="mismatch", field=f, ours="", theirs=v, why="not yes / no"))
                continue
            items.append(dict(base, kind="proposal", field=f, ours="", theirs=v,
                              why="proposed by the service — ✅ writes it to your row, ⛔ drops it"))
    return items


def answer(a, data=DATA, cfg=None):
    conns, today = load(data), today_of(a)
    c = conns.get(a.id)
    if not c:
        raise SystemExit(f"{a.id}: not on the white list — its answers are not read")
    if state(c, today) != "active" or (c.get("grants") or {}).get("invoices", {}).get("action") != "read+answers":
        raise SystemExit(f"{a.id}: not allowed to send answers (grant {a.id} invoices --answers) or not active")
    cfg = cfg if cfg is not None else _cfg(a.config)
    folder = os.path.join(paths(data)["inbox"], a.id)
    files = sorted(f for f in os.listdir(folder) if not f.startswith(".")) if os.path.isdir(folder) else []
    if not files:
        print(f"{a.id}: no answers in {folder}")
        return []
    seen = {r.get("sha256") for r in read_journal(data) if r.get("conn") == a.id and r.get("dir") == "in"}
    ours, _ = _ours(cfg, data)
    import invoices
    inv = cfg.get("invoices") or {}
    pp = inv.get("payees") or os.path.join(data, "invoices", "payees.json")
    payee_ibans = {k: [_key(i) for i in e.get("ibans") or []] for k, e in invoices.load_payees(pp).items()}
    q = qload(data)
    nq = max([int(x["q"].split("-")[1]) for x in q] or [0])
    new = []
    for fn in files:
        p = os.path.join(folder, fn)
        h = _sha_file(p)
        if h in seen:
            print(f"  = {fn}: already read (same SHA-256) — skipped")
            continue
        try:
            rows = _read_answer(p)
        except (ValueError, UnicodeDecodeError, csv.Error) as e:
            print(f"  ⛔ {fn}: refused — {e}")
            if a.apply:
                journal(data, conn=a.id, dir="in", what="answer refused", note=f"{fn}: {e}"[:200], rows=0, sha256=h)
            continue
        items = check_answer(a.id, c, rows, ours, payee_ibans)
        kinds = {k: sum(1 for x in items if x["kind"] == k) for k in ("proposal", "mismatch", "stop", "foreign")}
        print(f"  {fn}: {len(rows)} line(s) → " + ", ".join(f"{k} {v}" for k, v in kinds.items() if v))
        for x in items:
            nq += 1
            new.append(dict(x, q=f"Q-{nq:04d}", state="wait", file=fn, sha256=h, ts=now_iso()))
        if a.apply:
            journal(data, conn=a.id, dir="in", what="answer to quarantine", note=fn[:80], rows=len(rows), sha256=h)
    for x in new:
        print(f"    {x['q']} {x['kind']:8} {x['inv']} {x['field']}: {x['ours'] or '—'} → {x['theirs']} · {x['why']}")
    if not a.apply:
        print(f"Dry run: {len(new)} line(s) would wait in the quarantine. Nothing written; add --apply.")
        return new
    qsave(q + new, data)
    print(f"{len(new)} line(s) wait for you: `connections.py quarantine`, then accept / reject.")
    return new


def quarantine(a, data=DATA):
    items = [x for x in qload(data) if x.get("state") == "wait"]
    if not items:
        print("Quarantine is empty.")
    for x in items:
        print(f"{x['q']}  {x['conn']}  {x['kind']:8} {x['inv']} {x['field']}: {x['ours'] or '—'} → {x['theirs']}  ({x['why']})")


def _apply_to_base(base, x, today):
    import openpyxl
    import safe_xlsx  # noqa: F401 — text from outside never becomes a formula
    wb = openpyxl.load_workbook(base)
    ws = wb["Invoices"]
    h = {str(c.value): i for i, c in enumerate(ws[1]) if c.value}
    for r in ws.iter_rows(min_row=2):
        if str(r[h["ID"]].value) != x["inv"]:
            continue
        note = f"{x['conn']} {x['field']}: {x['theirs']} (✅ {today:%d.%m.%Y})"
        if x["field"] == "paid_on" and not str(r[h["Status"]].value or "").startswith("Paid"):
            d = x["theirs"]
            r[h["Status"]].value = f"Paid {d[8:10]}.{d[5:7]}.{d[:4]} · reported by {x['conn']}, confirmed by the manager"
        old = str(r[h["Comment"]].value or "")
        r[h["Comment"]].value = "; ".join(filter(None, [old, note]))[:1000]
        wb.save(base)
        return True
    return False


def decide_q(a, data=DATA, yes=True, cfg=None):
    q, today = qload(data), today_of(a)
    x = next((i for i in q if i["q"] == a.q), None)
    if not x or x.get("state") != "wait":
        raise SystemExit(f"{a.q}: not waiting in the quarantine")
    if yes and x["kind"] != "proposal":
        raise SystemExit(f"{a.q}: a «{x['kind']}» line cannot be accepted — {x['why']}. Reject it"
                         + (" and, if the account is really new, call the supplier and use invoices.py --iban-ok" if x["field"] == "iban" else ""))
    if yes:
        cfg = cfg if cfg is not None else _cfg(a.config)
        _, base = _ours(cfg, data)
        if not _apply_to_base(base, x, today):
            raise SystemExit(f"{a.q}: invoice {x['inv']} is no longer in the base — nothing written")
    x["state"], x["decided"] = ("accepted" if yes else "rejected"), now_iso()
    qsave(q, data)
    journal(data, conn=x["conn"], dir="in", what=("✅ " if yes else "⛔ ") + x["q"], note=f"{x['inv']} {x['field']}", rows=1)
    print(f"{a.q}: {'accepted — written to your row' if yes else 'rejected — nothing written'}.")


# ---------------------------------------------------------------- views

def listing(a, data=DATA):
    conns, today = load(data), today_of(a)
    if not conns:
        print("No connections. An outside program gets nothing until you `add` it and `grant` an area.")
        return
    for cid, c in sorted(conns.items()):
        g = ", ".join(f"{k} ({','.join(v['fields'])}; {v['months']} mo)" for k, v in sorted((c.get("grants") or {}).items())) or "none"
        print(f"{cid}  {c['name']}  [{state(c, today)}, until {c.get('until')}]  via {c.get('via')}  rights: {g}")
        for w in warnings(c):
            print("    ⚠ " + w)


def journal_out(a, data=DATA):
    rows = [r for r in read_journal(data) if "_bad" not in r
            and (not a.date_from or r["ts"][:10] >= a.date_from) and (not a.date_to or r["ts"][:10] <= a.date_to)]
    ok, msg = verify(data)
    head = ["ts", "conn", "dir", "what", "rows", "sha256", "note", "h"]
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows([[safe_cell(r.get(k, "")) for k in head] for r in rows])
        print(f"{len(rows)} line(s) → {a.out} · journal check: {'✅' if ok else '⛔'} {msg}")
    else:
        for r in rows:
            print(f"{r['ts'][:16]}  {r.get('conn')}  {r.get('dir'):5}  {r.get('what')}  {r.get('rows', '')}  {r.get('note', '')}")
        print(f"journal check: {'✅' if ok else '⛔'} {msg}")


TX = {"en": dict(title="Connections", until="until {d}", soon="ends in {n} d", exp="term ended", off="off", none="no rights",
                 broken="journal changed afterwards", rights="rights", q="from services: waiting for you", q_stop="STOP lines (bank or supplier data)"),
      "ru": dict(title="Подключения", until="до {d}", soon="кончается через {n} дн.", exp="срок кончился", off="отключено",
                 none="без прав", broken="журнал правили задним числом", rights="права", q="от сервисов: на проверке", q_stop="СТОП-строки (реквизиты или данные поставщика)"),
      "lv": dict(title="Pieslēgumi", until="līdz {d}", soon="beidzas pēc {n} d.", exp="termiņš beidzies", off="atslēgts",
                 none="bez tiesībām", broken="žurnāls labots ar atpakaļejošu datumu", rights="tiesības", q="no servisiem: gaida pārbaudi", q_stop="STOP rindas (rekvizīti vai piegādātāja dati)")}


def dash(cfg, data=DATA, today=None):
    """For the dashboard: names, state, rights by area — never keys, never data."""
    conns = load(data)
    if not conns:
        return None
    today = today or dt.date.today()
    L = TX.get((cfg.get("company") or {}).get("language") or "en", TX["en"])
    rows = []
    for cid, c in sorted(conns.items()):
        st = state(c, today)
        left = (dt.date.fromisoformat(c["until"]) - today).days if st == "active" else None
        rows.append(dict(id=cid, name=c.get("name", ""), state=st, left=left, until=c.get("until", ""),
                         areas=sorted((c.get("grants") or {}).keys()), warn=len(warnings(c))))
    ok, _ = verify(data)
    wait = [x for x in qload(data) if x.get("state") == "wait"]
    return dict(L=L, rows=rows, journal_ok=ok, q_wait=len(wait), q_stop=sum(1 for x in wait if x["kind"] == "stop"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--today")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add")
    s.add_argument("name")
    s.add_argument("--reg", default="")
    s.add_argument("--country", default="")
    s.add_argument("--via", default="file", choices=VIA)
    s.add_argument("--person", default="")
    s.add_argument("--days", type=int, default=DEFAULT_DAYS)
    s.add_argument("--stored-in", dest="stored_in", default="unknown", choices=("EU", "non-EU", "unknown"))
    for k in ("registry", "dpa", "mfa", "limits", "incidents", "deletion", "audit"):
        s.add_argument("--" + k, default="unknown", choices=ANSWERS)
    s = sub.add_parser("grant")
    s.add_argument("id")
    s.add_argument("area")
    s.add_argument("--fields", default="")
    s.add_argument("--months", type=int, default=2)
    s.add_argument("--answers", action="store_true", help="0.60: it may send answers back (they go to the quarantine)")
    s = sub.add_parser("revoke")
    s.add_argument("id")
    s.add_argument("area")
    s = sub.add_parser("renew")
    s.add_argument("id")
    s.add_argument("--days", type=int, default=DEFAULT_DAYS)
    s = sub.add_parser("off")
    s.add_argument("id")
    s = sub.add_parser("export")
    s.add_argument("id")
    s.add_argument("--apply", action="store_true")
    s = sub.add_parser("answer")
    s.add_argument("id")
    s.add_argument("--apply", action="store_true")
    sub.add_parser("quarantine")
    for k in ("accept", "reject"):
        s = sub.add_parser(k)
        s.add_argument("q")
    sub.add_parser("list")
    sub.add_parser("verify")
    sub.add_parser("questions")
    s = sub.add_parser("journal")
    s.add_argument("--from", dest="date_from", default="")
    s.add_argument("--to", dest="date_to", default="")
    s.add_argument("--out", default="")
    a = ap.parse_args(argv)
    if a.cmd in ("add", "renew") and not 1 <= a.days <= 365:
        raise SystemExit("--days: 1…365 — a connection never lives without a term")
    if a.cmd == "add":
        return add(a, a.data)
    if a.cmd == "questions":
        for k, q in QUESTIONS:
            print(f"--{k.replace('_', '-')}: {q}")
        return None
    fn = dict(grant=grant, revoke=revoke, renew=renew, off=off, list=listing, journal=journal_out)
    # 0.72: what gives something away or takes something in waits for the manager's «yes» on the phone
    # (scripts/action_gate.py) — the command line cannot know whether a person or an AI assistant typed it
    ask = {"grant": lambda: ("grant", f"{a.id}: {a.area} ({a.fields or 'default fields'}; {a.months} mo"
                                      + ("; may send answers" if a.answers else "") + ")",
                             [a.id, a.area, a.fields, a.months, bool(a.answers)]),
           "export": lambda: ("export", f"{a.id}: a package for the outside program", [a.id]) if a.apply else None,
           "accept": lambda: ("quarantine-accept", f"{a.q}", [a.q])}.get(a.cmd)
    spec = ask() if ask else None
    if spec:
        import action_gate
        if not action_gate.confirm(_cfg(a.config), spec[0], spec[1], spec[2], data=a.data):
            return 3
    if a.cmd == "export":
        return export(a, a.data)
    if a.cmd == "answer":
        answer(a, a.data)
        return 0
    if a.cmd == "quarantine":
        return quarantine(a, a.data)
    if a.cmd in ("accept", "reject"):
        return decide_q(a, a.data, yes=a.cmd == "accept")
    if a.cmd == "verify":
        ok, msg = verify(a.data)
        print(("✅ " if ok else "⛔ ") + msg)
        return 0 if ok else 1
    return fn[a.cmd](a, a.data)


if __name__ == "__main__":
    r = main()
    sys.exit(r if isinstance(r, int) else 0)
