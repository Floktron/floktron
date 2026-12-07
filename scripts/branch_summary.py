# -*- coding: utf-8 -*-
"""FLOKTRON · branch_summary.py — what waits in this installation, as plain numbers, for the head office's own desk.

A company can run FLOKTRON in more than one place: the crew on a rented server, the office desk on the manager's
computer. The desk then does not see what waits on the server. This file gives the desk a SUMMARY, and nothing else:

  * numbers only — weeks to check, receipts to check, waiting for pay, to reimburse, «receipt lost» without a receipt;
  * the exceptions the manager should look at, each as {kind, receipt id, days}: a receipt with no decision for more
    than `old_days` days (default 7), and a member asking about a reimbursement that did not come (always) — week.overdue();
  * never a name, hours, an amount, a file or any text a person typed. The receipt id is random (16 hex); the desk
    builds the link itself from its own list of paths and only puts the id into it;
  * the desk ASKS (GET /m/api/summary, every few minutes); this installation never connects to the desk;
  * one key, read only, for this door alone: `FLOKTRON_SUMMARY_KEY` (environment variable or the system store,
    scripts/secret_store.py). No key set — the door does not exist (404). A wrong key — 404 and the page guard counts
    it as a wrong key (scripts/page_guard.py: too many → that address waits). The key is compared in constant time.

Settings (config.yaml, all optional):
    branch_summary:
      old_days: 7          # a receipt with no decision this long is an exception
      max_alerts: 30       # at most this many exceptions in one answer (the oldest first)

Command line:
    python3 scripts/branch_summary.py show            # the summary as the desk would get it (on this computer)
    python3 scripts/branch_summary.py new-key FILE    # a new key into an environment file (mode 600), shown once
"""
import datetime
import hmac
import json
import os
import re
import secrets
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import durable  # noqa: E402
import secret_store as SS  # noqa: E402

KEY_NAME = "FLOKTRON_SUMMARY_KEY"
PATH = "/m/api/summary"
RX_ID = re.compile(r"^[0-9a-f]{16}$")
VERSION = 1


def scfg(cfg):
    s = cfg.get("branch_summary") or {}
    try:
        old = int(s.get("old_days", 7))
    except (TypeError, ValueError):
        old = 7
    try:
        mx = int(s.get("max_alerts", 30))
    except (TypeError, ValueError):
        mx = 30
    return {"old_days": min(max(old, 1), 90), "max_alerts": min(max(mx, 0), 200)}


def key():
    return SS.get(KEY_NAME, env=KEY_NAME)


def summary(cfg, now=None):
    """→ the dict the desk gets. Only numbers, kinds and random receipt ids."""
    now = now or datetime.datetime.now()
    out = {"v": VERSION, "ts": now.strftime("%Y-%m-%d %H:%M"), "week": {"sub": 0, "exp": 0, "pay": 0, "reimb": 0}, "lost": 0, "alerts": []}
    try:
        import week as WK
    except Exception:  # noqa: BLE001 — without «My week» there is nothing to count
        return out
    if not WK.enabled(cfg) or not WK.people(cfg):
        return out
    n = WK.counts(cfg, {"id": "", "manager": True}, now.date())
    out["week"] = {k: int(n.get(k, 0)) for k in ("sub", "exp", "pay", "reimb")}
    s = scfg(cfg)
    out["lost"] = sum(1 for e in WK.all_receipts(cfg) if e.get("kind") == "bank" and e["state"] == "new" and not e.get("found"))
    al = [{"k": a["kind"], "id": a["id"], "d": max(0, int(a["days"]))}          # the person id stays here: only the receipt's random id goes
          for a in WK.overdue(cfg, now.date(), s["old_days"]) if a.get("kind") in ("old", "claim") and RX_ID.match(str(a.get("id") or ""))]
    al.sort(key=lambda a: (a["k"] != "claim", -a["d"]))
    out["alerts"] = al[:s["max_alerts"]]
    out["more"] = max(0, len(al) - s["max_alerts"])
    return out


def handle(h, cfg, method, bad=None):
    """GET /m/api/summary with «Authorization: Bearer <key>». Anything else — 404, as if there were no such page.
    bad() — the page guard's «wrong key» for this request (too many from one address → it waits)."""
    k = key()
    auth = h.headers.get("Authorization") or ""
    given = auth[7:].strip() if auth.startswith("Bearer ") else ""
    if method != "GET" or not k or not given or not hmac.compare_digest(given.encode("utf-8", "replace"), k.encode("utf-8")):
        if k and given and bad:
            bad()
        return h._send(404, "not found", "text/plain")
    return h._send(200, json.dumps(summary(cfg), ensure_ascii=False), "application/json")


def new_key(path):
    """A new key into an environment file for the service (KEY=value, mode 600). → the key (to put on the desk once)."""
    k = secrets.token_urlsafe(32)
    lines = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            lines = [x for x in f.read().splitlines() if not x.startswith(KEY_NAME + "=")]
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines + [f"{KEY_NAME}={k}"]) + "\n")
    os.chmod(path + ".new", 0o600)
    durable.replace(path + ".new", path)
    return k


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] == ["show"]:
        import channels as C
        print(json.dumps(summary(C.load_cfg()), ensure_ascii=False, indent=1))
        return 0
    if a[:1] == ["new-key"] and len(a) == 2:
        print(new_key(a[1]))
        print("Restart the page service, then put this key on the desk once. It is not kept anywhere else.", file=sys.stderr)
        return 0
    print(__doc__.split("Command line:")[1].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main())
