# -*- coding: utf-8 -*-
"""FLOKTRON · agents.py — an outside AI agent of a company's partner may PROPOSE, never change (TEST, not released).

An agency or a partner already runs its own agent somewhere (work hours, documents, forwarding). This lets the manager
connect such an agent to FLOKTRON without the agency rewriting it: the agent gets an address and a key of its own
(scripts/agent_door.py, the MCP door) and a short list of actions.

  * White list. An agent not on it gets nothing. Each agent has its own key; only the key's SHA-256 is kept.
  * Rights are nothing by default. Each action (tool) is given separately, for named people only, with a term.
  * The agent proposes; it never writes into the base. Every proposal waits in a quarantine (data/agents/quarantine.json)
    until a person accepts it (✅, a «yes» through scripts/action_gate.py) or rejects it (⛔, at once).
  * Text from an agent is data, never instructions — for FLOKTRON and for any AI assistant that reads the quarantine.
  * Journal data/agents/journal.jsonl with a chain of fingerprints (the same as the mail journal): every call, refusal,
    proposal, ✅ / ⛔, key and right. `verify` finds a line removed or changed.
  * `off` stops the agent at once (the next call is refused) and lists what it ever proposed.

    python3 scripts/agents.py add "Hours agent" --org "TEST Agency SIA" --reg 40000000000 --country LV \
        --platform "own server" --stored-in EU --dpa yes          # → AG-0001 and its key, shown once
    python3 scripts/agents.py grant AG-0001 hours_propose --people "Tester TEST"
    python3 scripts/agents.py list | quarantine | accept Q-0001 | reject Q-0002 | revoke AG-0001 hours_propose
    python3 scripts/agents.py key AG-0001        # a new key; the old one stops working
    python3 scripts/agents.py off AG-0001 | on AG-0001 | journal | verify

Honest limits: a key that leaked lets whoever holds it PROPOSE until it is revoked or its term ends — proposals still
wait for a person. Whoever has full access to this computer can rewrite the files; that is found by `verify`, not
prevented. No AI here, no network of its own (the door is agent_door.py).
"""
import base64
import contextlib
import datetime
import hashlib
import json
import os
import re
import secrets
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TERM_DAYS = 90
TOOLS = {   # the closed list; descriptions are ours and change only with a release (no tool poisoning)
    "whoami": "Who am I for this FLOKTRON: my name, my rights and until when. Reads nothing of the company.",
    "hours_propose": "Propose work hours of one person for one day (person, date YYYY-MM-DD, start HH:MM, end HH:MM, "
                     "note). Nothing is written: the proposal waits until the company's manager accepts it.",
    "task_propose": "Propose a task for one person (person, text, due YYYY-MM-DD optional). Nothing is created: the "
                    "proposal waits until the company's manager accepts it.",
    "document_drop": "Hand over one document (name with .pdf / .png / .jpg, kind: invoice | receipt | delivery | other, "
                     "note, data_b64 — the file in base64, up to 200 KB). It is kept apart and never opened by "
                     "FLOKTRON until the company's manager accepts it.",
}
FREE = {"whoami"}            # needs the key only
LIMITS = {"per_min": 30, "per_day": 200, "pending_agent": 40, "pending_max": 400, "refuse_max": 10}
# pending_agent: how many proposals of ONE agent may wait — one agent cannot take the place of the others;
# pending_max: of all agents together; refuse_max: refusals in an hour that switch the agent off
BUSY = ("too many of your proposals wait for the manager — try later", "too many proposals wait for the manager — try later")   # not the agent's fault: never counted as a refusal
KEEP_DECIDED = 200           # decided proposals kept in quarantine.json; older ones go to quarantine-archive.jsonl
LOCK_WAIT = 10
DOC_MAX = 200 * 1024
DOC_KINDS = ("invoice", "receipt", "delivery", "other")
DOC_MAGIC = {".pdf": (b"%PDF-",), ".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",)}
NO_PEOPLE = {"document_drop"}      # a right without a list of people
_LOCK = threading.RLock()
_held = [0]


@contextlib.contextmanager
def _lock(cfg, data=None):
    """One writer at a time — among the threads of the door and between programs: the door, the command line and the
    dashboard are different processes that write the same files. Without it a «reject» made while an agent was sending
    could be overwritten and the proposal would wait again."""
    import runlock
    with _LOCK:
        rl = None
        if not _held[0]:
            rl = runlock.RunLock(os.path.join(paths(cfg, data)["dir"], ".lock"))
            if not rl.acquire(wait=LOCK_WAIT, note=False):
                raise TimeoutError("agents: another program holds the files — try again")
        _held[0] += 1
        try:
            yield
        finally:
            _held[0] -= 1
            if rl:
                rl.release()


# ---------------------------------------------------------------- files
def data_dir(cfg):
    try:
        import channels as C
        return C.data_dir(cfg)
    except Exception:  # noqa: BLE001
        return os.path.join(ROOT, "data")


def paths(cfg, data=None):
    d = os.path.join(data or data_dir(cfg), "agents")
    return {"dir": d, "files": os.path.join(d, "files"), "accepted": os.path.join(d, "accepted"), "hooks": os.path.join(d, "hooks"), "agents": os.path.join(d, "agents.json"), "quarantine": os.path.join(d, "quarantine.json"),
            "journal": os.path.join(d, "journal.jsonl")}


def _load(path, empty):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, type(empty)) else empty
    except (OSError, ValueError):
        return empty


def _save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    import durable
    durable.replace(tmp, path)


def journal(cfg, data=None, **row):
    from mail import send as S
    with _lock(cfg, data):          # the chain holds only when lines are added one after another
        S.journal(paths(cfg, data)["journal"], **row)


def verify(cfg, data=None):
    from mail import send as S
    ok, msg = S.verify_journal(paths(cfg, data)["journal"])
    if ok:
        bad = [aid for aid in sorted(agents(cfg, data)) if rights_state(cfg, aid, data) == "changed"]
        if bad:
            return False, "rights in agents.json are not the ones the manager gave: " + ", ".join(bad)
    return ok, msg


def _rights_sha(rights):
    return hashlib.sha256(json.dumps(rights, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def rights_state(cfg, aid, data=None):
    """Are the rights in agents.json the ones last written to the journal? → "ok" | "changed" | "unknown" (given before
    this check existed, or the journal line has been moved away). Finds a file edited past `grant`; whoever can write
    both files can still rewrite both."""
    from mail import send as S
    rights = (agents(cfg, data).get(aid) or {}).get("rights") or {}
    j = paths(cfg, data)["journal"]
    for p in (j, j[:-len(".jsonl")] + ".1.jsonl"):
        for rec in reversed(S.read_journal(p)):
            if rec.get("agent") == aid and rec.get("dir") == "admin" and rec.get("rights"):
                return "ok" if rec["rights"] == _rights_sha(rights) else "changed"
    return "unknown" if rights else "ok"


def limits(cfg):
    lim = dict(LIMITS)
    lim.update({k: int(v) for k, v in ((cfg.get("agents") or {}).get("limits") or {}).items() if k in LIMITS})
    return lim


def now_s(now=None):
    return (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")


def key_hash(key):
    return hashlib.sha256(str(key).encode("utf-8")).hexdigest()


def clean(s, n=200):
    """Plain text: no control characters, no line breaks, short; never a spreadsheet formula."""
    s = re.sub("[\u00ad\u200b-\u200f\u2060-\u2064\ufeff]", "", str(s or "")).encode("utf-8", "replace").decode("utf-8")   # signs nobody sees
    s = re.sub("[\\x00-\\x1f\\x7f\\u2028\\u2029\\u202a-\\u202e\\u2066-\\u2069]", " ", str(s or "")).strip()[:n]
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


# ---------------------------------------------------------------- agents
def agents(cfg, data=None):
    return _load(paths(cfg, data)["agents"], {})


def _next(ids, prefix):
    n = max([int(i.split("-")[1]) for i in ids if re.fullmatch(prefix + r"-\d{4,}", i)] or [0]) + 1
    return f"{prefix}-{n:04d}"


def add(cfg, name, org, reg="", country="", platform="", stored_in="unknown", dpa="unknown", data=None, now=None):
    """A new agent with nothing allowed and a fresh key → (id, key). The key is shown once and never kept."""
    with _lock(cfg, data):
        p = paths(cfg, data)
        al = agents(cfg, data)
        aid = _next(al, "AG")
        key = "fka_" + secrets.token_urlsafe(32)
        until = ((now or datetime.datetime.now()) + datetime.timedelta(days=TERM_DAYS)).strftime("%Y-%m-%d")
        al[aid] = {"name": clean(name, 60), "org": clean(org, 80), "reg": clean(reg, 20), "country": clean(country, 2).upper(),
                   "platform": clean(platform, 60), "stored_in": clean(stored_in, 20), "dpa": clean(dpa, 10),
                   "created": now_s(now), "until": until, "state": "on", "key_sha": key_hash(key), "rights": {}}
        _save(p["agents"], al)
        journal(cfg, data, agent=aid, dir="admin", what="added", until=until, rights=_rights_sha({}))
        return aid, key


def new_key(cfg, aid, data=None, now=None):
    with _lock(cfg, data):
        al = agents(cfg, data)
        a = al[aid]
        key = "fka_" + secrets.token_urlsafe(32)
        a["key_sha"] = key_hash(key)
        a["until"] = ((now or datetime.datetime.now()) + datetime.timedelta(days=TERM_DAYS)).strftime("%Y-%m-%d")
        _save(paths(cfg, data)["agents"], al)
        journal(cfg, data, agent=aid, dir="admin", what="new key", until=a["until"])
        return key


def _hook_file(cfg, aid, data=None):
    return os.path.join(paths(cfg, data)["hooks"], re.sub(r"[^A-Z0-9-]", "", str(aid)) + ".key")


def _put_hook(cfg, aid, secret, data=None):
    fp = _hook_file(cfg, aid, data)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    try:
        os.chmod(os.path.dirname(fp), 0o700)
    except OSError:
        pass
    fd = os.open(fp + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(secret + "\n")
    import durable
    durable.replace(fp + ".tmp", fp)


def new_hook(cfg, aid, data=None):
    """A secret for SIGNING webhook calls (agent_door.py, /agents/hook/AG-…). Unlike the key it has to be kept as it is
    — a signature cannot be checked against a fingerprint. It lives in a file of its own (agents/hooks/, this user
    only), never in agents.json: the list of agents is read, shown and copied in many places, the secret in one."""
    with _lock(cfg, data):
        al = agents(cfg, data)
        secret = "fkh_" + secrets.token_urlsafe(32)
        _put_hook(cfg, aid, secret, data)
        al[aid]["hook"] = True
        _save(paths(cfg, data)["agents"], al)
        journal(cfg, data, agent=aid, dir="admin", what="new hook secret")
        return secret


def hook_secret(cfg, aid, data=None):
    """The signing secret of this agent, or "". A secret an earlier TEST build kept in agents.json moves to its file."""
    with _lock(cfg, data):
        al = agents(cfg, data)
        h = (al.get(str(aid)) or {}).get("hook")
        if isinstance(h, str) and h.startswith("fkh_"):
            _put_hook(cfg, aid, h, data)
            al[aid]["hook"] = True
            _save(paths(cfg, data)["agents"], al)
        if not h:
            return ""
        try:
            with open(_hook_file(cfg, aid, data), encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""


def touch(cfg, aid, data=None, today=None):
    """Remember the day of the agent's last call (one write a day) — a key nobody uses is a key to take back."""
    today = today or datetime.date.today().isoformat()
    with _lock(cfg, data):
        al = agents(cfg, data)
        if aid in al and al[aid].get("last") != today:
            al[aid]["last"] = today
            _save(paths(cfg, data)["agents"], al)


def by_id(cfg, aid, data=None, today=None):
    """The agent with this id, if it may call now → (agent, "") or (None, reason)."""
    a = agents(cfg, data).get(str(aid))
    if not a:
        return None, "unknown agent"
    if a.get("state") != "on":
        return None, "agent is off"
    if (today or datetime.date.today().isoformat()) > a.get("until", ""):
        return None, "key term ended"
    return a, ""


def owner_of(cfg, key, data=None):
    """Whose key it is, whatever the agent's state — only for the journal line of a refusal."""
    h = key_hash(key or "")
    return next((aid for aid, a in agents(cfg, data).items() if secrets.compare_digest(a.get("key_sha", ""), h)), "?")


def set_state(cfg, aid, state, data=None, why=""):
    with _lock(cfg, data):
        al = agents(cfg, data)
        al[aid]["state"] = state
        if state == "off" and why:
            al[aid]["off_why"] = clean(why, 120)
        else:
            al[aid].pop("off_why", None)
        _save(paths(cfg, data)["agents"], al)
        journal(cfg, data, agent=aid, dir="admin" if not why else "door", what=state, **({"result": clean(why, 120)} if why else {}))


def grant(cfg, aid, tool, people, data=None):
    if tool not in TOOLS or tool in FREE:
        raise ValueError(f"unknown tool: {tool} (one of: {', '.join(t for t in TOOLS if t not in FREE)})")
    with _lock(cfg, data):
        al = agents(cfg, data)
        al[aid]["rights"][tool] = [] if tool in NO_PEOPLE else sorted({clean(x, 60) for x in people if clean(x, 60)})
        _save(paths(cfg, data)["agents"], al)
        journal(cfg, data, agent=aid, dir="admin", what=f"grant {tool}", people=len(al[aid]["rights"][tool]), rights=_rights_sha(al[aid]["rights"]))


def revoke(cfg, aid, tool, data=None):
    with _lock(cfg, data):
        al = agents(cfg, data)
        al[aid]["rights"].pop(tool, None)
        _save(paths(cfg, data)["agents"], al)
        journal(cfg, data, agent=aid, dir="admin", what=f"revoke {tool}", rights=_rights_sha(al[aid]["rights"]))


def who_is(cfg, key, data=None, today=None):
    """The agent this key belongs to → (id, agent) or (None, reason). Checked on every call: no sessions."""
    if not key or not str(key).startswith("fka_"):
        return None, "no key"
    h = key_hash(key)
    for aid, a in agents(cfg, data).items():
        if secrets.compare_digest(a.get("key_sha", ""), h):
            if a.get("state") != "on":
                return None, "agent is off"
            if (today or datetime.date.today().isoformat()) > a.get("until", ""):
                return None, "key term ended"
            return aid, a
    return None, "unknown key"


# ---------------------------------------------------------------- people the manager named
def people(cfg, data=None):
    """name → id of the people FLOKTRON knows (work time). The agent names a person; the id never leaves."""
    try:
        import worktime as W
        log = W.events_path(cfg, data or data_dir(cfg))
        return {str(v): str(k) for k, v in W.people(cfg, log).items()}
    except Exception:  # noqa: BLE001
        return {}


# ---------------------------------------------------------------- quarantine
def quarantine(cfg, data=None):
    return _load(paths(cfg, data)["quarantine"], [])


def _hhmm(s):
    return bool(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(s or "")))


def _date(s):
    try:
        return datetime.date.fromisoformat(str(s))
    except ValueError:
        return None


def check_hours(args, allowed, today):
    who, d, st, en = clean(args.get("person"), 60), _date(args.get("date")), args.get("start"), args.get("end")
    if not who or who not in allowed:
        return "this person is not given to this agent"
    if not d or d > today or (today - d).days > 31:
        return "date: YYYY-MM-DD, not in the future, at most 31 days back"
    if not (_hhmm(st) and _hhmm(en)) or en <= st:
        return "start and end: HH:MM, end after start (a night shift — two proposals)"
    return ""


def check_task(args, allowed, today):
    who, text = clean(args.get("person"), 60), clean(args.get("text"), 400)
    if not who or who not in allowed:
        return "this person is not given to this agent"
    if len(text) < 3:
        return "text: 3–400 characters"
    if args.get("due") and not _date(args.get("due")):
        return "due: YYYY-MM-DD"
    return ""


def doc_bytes(args):
    """The file of a document_drop call → (bytes, extension) or (None, why not). Looked at only as far as its first
    bytes and its size: FLOKTRON does not open, render or read it."""
    name = clean(args.get("name"), 120)
    ext = os.path.splitext(name)[1].lower()
    if len(name) < 5 or ext not in DOC_MAGIC or "/" in name or "\\" in name or name.startswith((".", "'")):
        return None, "name: a file name ending with .pdf, .png or .jpg"
    b64 = args.get("data_b64")
    if not isinstance(b64, str) or len(b64) > DOC_MAX * 4 // 3 + 8:
        return None, "data_b64: the file in base64, up to 200 KB"
    try:
        raw = base64.b64decode(b64, validate=True)
    except ValueError:
        return None, "data_b64: not base64"
    if not raw or len(raw) > DOC_MAX:
        return None, "data_b64: the file in base64, up to 200 KB"
    if not raw.startswith(DOC_MAGIC[ext]):
        return None, "the file is not what its name says (.pdf, .png and .jpg only)"
    return raw, ext


def check_document(args, allowed, today):
    if args.get("kind") not in (None, "") + DOC_KINDS:
        return "kind: " + " | ".join(DOC_KINDS)
    raw, why = doc_bytes(args)
    return "" if raw else why


CHECKS = {"hours_propose": check_hours, "task_propose": check_task, "document_drop": check_document}
FIELDS = {"hours_propose": ("person", "date", "start", "end", "note"), "task_propose": ("person", "text", "due"),
          "document_drop": ("name", "kind", "note", "data_b64")}


def propose(cfg, aid, tool, args, data=None, now=None):
    """A call of a proposing tool → (ok, message). Nothing outside the quarantine is ever written here."""
    now = now or datetime.datetime.now()
    with _lock(cfg, data):
        a = agents(cfg, data).get(aid) or {}
        allowed = (a.get("rights") or {}).get(tool)
        if allowed is None:
            journal(cfg, data, agent=aid, dir="in", what=tool, result="refused: no right")
            return False, f"no right for {tool} — the manager has not given it"
        extra = sorted(set(args) - set(FIELDS[tool]))
        if extra:
            journal(cfg, data, agent=aid, dir="in", what=tool, result="refused: unknown fields")
            return False, "unknown fields: " + ", ".join(clean(x, 30) for x in extra[:5])
        err = CHECKS[tool](args, allowed, now.date())
        if err:
            journal(cfg, data, agent=aid, dir="in", what=tool, result="refused: " + err)
            return False, err
        q = quarantine(cfg, data)
        row = {k: clean(args.get(k), 400 if k == "text" else 200) for k in FIELDS[tool]
               if args.get(k) not in (None, "") and k != "data_b64"}
        raw = None
        if tool == "document_drop":
            raw, ext = doc_bytes(args)
            row.update(size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), kind=row.get("kind") or "other")
        dup = next((x for x in q if x["agent"] == aid and x["tool"] == tool and x["state"] == "waiting"
                    and {k: v for k, v in x["data"].items() if k != "file"} == row), None)
        if dup:
            journal(cfg, data, agent=aid, dir="in", what=tool, q=dup["id"], result="repeat: already waiting")
            return True, f"already waiting as {dup['id']}"
        waiting, lim = [x["agent"] for x in q if x["state"] == "waiting"], limits(cfg)
        full = 0 if waiting.count(aid) >= lim["pending_agent"] else 1 if len(waiting) >= lim["pending_max"] else None
        if full is not None:
            journal(cfg, data, agent=aid, dir="in", what=tool, result="refused: " + ("its share" if full == 0 else "quarantine") + " is full")
            return False, BUSY[full]
        qid = _next([x["id"] for x in q], "Q")
        if raw is not None:                       # kept apart under our own name; the agent's name is only a label
            os.makedirs(paths(cfg, data)["files"], exist_ok=True)
            fp = os.path.join(paths(cfg, data)["files"], qid + ext)
            with open(fp + ".tmp", "wb") as f:
                f.write(raw)
            os.chmod(fp + ".tmp", 0o600)
            import durable
            durable.replace(fp + ".tmp", fp)
            row["file"] = qid + ext
        q.append({"id": qid, "agent": aid, "tool": tool, "data": row, "state": "waiting", "at": now_s(now)})
        _save_quarantine(cfg, data, q)
        body = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
        journal(cfg, data, agent=aid, dir="in", what=tool, q=qid, sha=body, result="waiting")
        return True, f"received as {qid}; it waits for the manager — nothing is written until then"


def _save_quarantine(cfg, data, q):
    """Keep what waits and the last KEEP_DECIDED decided ones; older ones move to an archive that is only added to."""
    old = [x for x in q if x["state"] != "waiting"][:-KEEP_DECIDED]
    p = paths(cfg, data)["quarantine"]
    if old:
        with open(os.path.join(os.path.dirname(p), "quarantine-archive.jsonl"), "a", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in old)
        gone = {id(x) for x in old}
        q = [x for x in q if id(x) not in gone]
    _save(p, q)


def _now_in_worktime(cfg, d, data=None):
    """What work time holds now for this person and day → «08:00–12:00», or ""."""
    try:
        import worktime as W
        pid = people(cfg, data).get(d.get("person"))
        rows = W.days(W.read(W.events_path(cfg, data or data_dir(cfg))))
        return ", ".join(f"{r.get('start') or '?'}–{r.get('end') or '…'}" for r in rows
                         if pid and str(r.get("who")) == pid and r.get("date") == d.get("date"))
    except Exception:  # noqa: BLE001 — said to the manager instead of guessed
        return "could not be read"


def notes_for(cfg, item, data=None):
    """What the manager has to see next to a proposal: what it would replace, what other agents say, whose right it is."""
    d, out = item["data"], []
    if item["tool"] == "hours_propose":
        now = _now_in_worktime(cfg, d, data)
        out.append(f"now in work time: {now or 'nothing'} → would become {d.get('start')}–{d.get('end')}")
        for x in quarantine(cfg, data):
            o = x["data"]
            if x["id"] != item["id"] and x["tool"] == item["tool"] and x["state"] == "waiting" \
                    and (o.get("person"), o.get("date")) == (d.get("person"), d.get("date")):
                same = (o.get("start"), o.get("end")) == (d.get("start"), d.get("end"))
                out.append(f"{x['id']} of {x['agent']} proposes " + ("the same — that is not a confirmation" if same
                                                                     else f"{o.get('start')}–{o.get('end')}"))
    elif item["tool"] == "task_propose":
        out += [f"{x['id']} of {x['agent']} proposes the same — that is not a confirmation" for x in quarantine(cfg, data)
                if x["id"] != item["id"] and x["tool"] == item["tool"] and x["state"] == "waiting" and x["data"] == d]
    if rights_state(cfg, item["agent"], data) != "ok":
        out.append("⚠ the journal does not confirm the rights of this agent")
    return out[:6]


def describe(cfg, item, data=None):
    a = agents(cfg, data).get(item["agent"]) or {}
    d = item["data"]
    src = f"{item['agent']} «{a.get('name', '?')}» ({a.get('org', '?')})"
    if item["tool"] == "hours_propose":
        return f"{item['id']} · hours from {src}: {d.get('person')} {d.get('date')} {d.get('start')}–{d.get('end')}" \
               + (f" · note (agent's words): {d['note']}" if d.get("note") else "")
    if item["tool"] == "document_drop":
        return f"{item['id']} · document from {src}: «{d.get('name')}» · {d.get('kind')} · {d.get('size', 0) // 1024 + 1} KB · " \
               f"sha256 {str(d.get('sha256'))[:12]}…" + (f" · note (agent's words): {d['note']}" if d.get("note") else "")
    return f"{item['id']} · task from {src}: {d.get('person')}: {d.get('text')}" + (f" · due {d['due']}" if d.get("due") else "")


def _apply(cfg, item, data=None, now=None):
    d = item["data"]
    if item["tool"] == "hours_propose":
        import worktime as W
        pid = people(cfg, data).get(d["person"])
        if not pid:
            return False, "the person is no longer in work time"
        path = W.events_path(cfg, data or data_dir(cfg))
        why = f"proposed by {item['agent']} ({item['id']}), confirmed by the manager" + (f" · {d['note']}" if d.get("note") else "")
        W.add(path, pid, d["person"], "fix", by="agent", date=d["date"], start=d["start"], end=d["end"], why=why[:200])
        return True, "written to work time"
    if item["tool"] == "document_drop":
        p = paths(cfg, data)
        src = os.path.join(p["files"], d.get("file", ""))
        try:
            with open(src, "rb") as f:
                raw = f.read()
        except OSError:
            return False, "the file is gone"
        if hashlib.sha256(raw).hexdigest() != d.get("sha256"):
            return False, "the file changed while it waited — not taken"
        os.makedirs(p["accepted"], exist_ok=True)
        dst = os.path.join(p["accepted"], d["file"])
        with open(dst + ".tmp", "wb") as f:
            f.write(raw)
        os.chmod(dst + ".tmp", 0o600)
        import durable
        durable.replace(dst + ".tmp", dst)
        os.remove(src)
        return True, f"taken: data/agents/accepted/{d['file']} (TEST: not yet filed into Documents)"
    # task_propose: TEST — kept as accepted; making it a task of the team chat comes after the test
    return True, "accepted (TEST: not yet turned into a task of the team chat)"


def decide(cfg, qid, yes, data=None, out=print, now=None, ask=None):
    """✅ waits for a «yes» through action_gate (the same command run again acts); ⛔ acts at once."""
    with _lock(cfg, data):
        q = quarantine(cfg, data)
        item = next((x for x in q if x["id"] == qid), None)
        if not item:
            out(f"no {qid}")
            return False
        if item["state"] != "waiting":
            out(f"{qid} is already {item['state']}")
            return False
        if not yes:
            item.update(state="rejected", decided=now_s(now))
            if item["data"].get("file"):               # a rejected file is not kept
                try:
                    os.remove(os.path.join(paths(cfg, data)["files"], item["data"]["file"]))
                except OSError:
                    pass
            _save_quarantine(cfg, data, q)
            journal(cfg, data, agent=item["agent"], dir="decide", q=qid, result="rejected")
            out(f"⛔ {qid} rejected")
            return True
    if rights_state(cfg, item["agent"], data) == "changed":
        journal(cfg, data, agent=item["agent"], dir="decide", q=qid, result="not taken: rights changed past the manager")
        out(f"⛔ {qid}: the rights of {item['agent']} in agents.json are not the ones you gave — not taken. Switch the agent "
            "off, find out who changed the file, then give the right again")
        return False
    import action_gate as G
    notes = notes_for(cfg, item, data)
    seen = _now_in_worktime(cfg, item["data"], data) if item["tool"] == "hours_propose" else ""     # changed since → a new question
    if not G.confirm(cfg, "agent-accept", "\n".join([describe(cfg, item, data)] + notes), [qid, item["data"], seen], data=data, out=out, ask=ask):
        return False
    with _lock(cfg, data):
        q = quarantine(cfg, data)
        item = next(x for x in q if x["id"] == qid)
        if item["state"] != "waiting":
            out(f"{qid} is already {item['state']}")
            return False
        ok, msg = _apply(cfg, item, data, now)
        item.update(state="accepted" if ok else "failed", decided=now_s(now), result=msg)
        _save_quarantine(cfg, data, q)
        journal(cfg, data, agent=item["agent"], dir="decide", q=qid, result=("accepted: " if ok else "failed: ") + msg)
        out(("✅ " if ok else "⚠️ ") + f"{qid}: {msg}")
        return ok


def received(cfg, aid, data=None):
    return [x for x in quarantine(cfg, data) if x["agent"] == aid]


# ---------------------------------------------------------------- command line
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="FLOKTRON · outside agents: white list, rights, quarantine (TEST)")
    ap.add_argument("cmd", choices=["list", "add", "grant", "revoke", "key", "hook", "off", "on", "quarantine", "accept",
                                    "reject", "journal", "verify"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--org", default="")
    ap.add_argument("--reg", default="")
    ap.add_argument("--country", default="")
    ap.add_argument("--platform", default="")
    ap.add_argument("--stored-in", default="unknown")
    ap.add_argument("--dpa", default="unknown")
    ap.add_argument("--people", default="", help="grant: names as in work time, comma-separated")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default="")
    a = ap.parse_args(argv)
    cfg = {}
    if os.path.exists(a.config):
        import yaml
        with open(a.config, encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh) or {}
        cfg["_path"] = a.config
    data = a.data or None
    if data:      # a separate checkout next to a running FLOKTRON: questions, answers and work time live in ITS data folder
        cfg.setdefault("telegram", {})["data_dir"] = data
    import action_gate as G
    al = agents(cfg, data)

    def need(n):
        if len(a.args) < n:
            sys.exit(f"{a.cmd}: needs {n} argument(s)")
        if a.cmd not in ("accept", "reject") and a.args[0] not in al:
            sys.exit(f"no agent {a.args[0]}")

    if a.cmd == "list":
        if not al:
            print("No agents. Add one: agents.py add <name> --org <company>")
        for aid, x in sorted(al.items()):
            rights = "; ".join(f"{t}: {', '.join(p) or '—'}" for t, p in sorted(x["rights"].items())) or "nothing"
            extra = (f" ({x['off_why']})" if x.get("off_why") else "") + f" · until {x['until']} · last call {x.get('last', 'never')}"
            print(f"{aid} · {x['name']} · {x['org']} · {x['state']}{extra}" + (" · webhook" if x.get("hook") else "") + f" · rights: {rights}")
        return 0
    if a.cmd == "add":
        if not a.args or not a.org:
            sys.exit("add: needs a name and --org")
        if not G.confirm(cfg, "agent-add", f"add outside agent «{a.args[0]}» of {a.org} — it gets a key, no rights",
                         [a.args[0], a.org, a.reg], data=data):
            return 1
        aid, key = add(cfg, a.args[0], a.org, a.reg, a.country, a.platform, a.stored_in, a.dpa, data=data)
        print(f"✅ {aid} added — rights: nothing. Its key (shown once, give it only to the agent's owner):\n{key}")
        if a.dpa != "yes":
            print("⚠️ no data processing agreement — give it fictional people only until there is one")
        if a.stored_in.upper() != "EU":
            print("⚠️ the agent's platform keeps data outside the EU or unknown — check GDPR chapter V")
        return 0
    if a.cmd == "grant":
        need(2)
        ppl = [] if a.args[1] in NO_PEOPLE else [x.strip() for x in a.people.split(",") if x.strip()]
        known = people(cfg, data)
        bad = [x for x in ppl if x not in known]
        if a.args[1] not in NO_PEOPLE and (not ppl or bad):
            sys.exit("grant: --people must name people of work time" + (f"; unknown: {', '.join(bad)}" if bad else ""))
        if not G.confirm(cfg, "agent-grant", f"give agent {a.args[0]} «{al[a.args[0]]['name']}» the right {a.args[1]} "
                         f"for: {', '.join(ppl) or 'documents, kept apart until you accept each'}", [a.args[0], a.args[1], sorted(ppl)], data=data):
            return 1
        grant(cfg, a.args[0], a.args[1], ppl, data=data)
        print(f"✅ {a.args[0]}: {a.args[1]}" + (f" for {', '.join(ppl)}" if ppl else ""))
        return 0
    if a.cmd == "revoke":
        need(2)
        revoke(cfg, a.args[0], a.args[1], data=data)
        print(f"⛔ {a.args[0]}: {a.args[1]} taken back")
        return 0
    if a.cmd == "key":
        need(1)
        if not G.confirm(cfg, "agent-add", f"new key for agent {a.args[0]} «{al[a.args[0]]['name']}» (the old one stops)",
                         [a.args[0], "key"], data=data):
            return 1
        print(f"✅ new key for {a.args[0]} (shown once):\n{new_key(cfg, a.args[0], data=data)}")
        return 0
    if a.cmd == "hook":
        need(1)
        if not G.confirm(cfg, "agent-add", f"new webhook secret for agent {a.args[0]} «{al[a.args[0]]['name']}» (the old one stops)",
                         [a.args[0], "hook"], data=data):
            return 1
        fp = os.path.join(paths(cfg, data)["dir"], a.args[0] + ".hook")      # never on the screen or in a terminal's history
        with open(fp + ".tmp", "w", encoding="utf-8") as f:
            f.write(new_hook(cfg, a.args[0], data=data) + "\n")
        os.chmod(fp + ".tmp", 0o600)
        import durable
        durable.replace(fp + ".tmp", fp)
        print(f"✅ webhook secret for {a.args[0]} is in the file {fp} — hand it to the agent's owner and delete the file")
        return 0
    if a.cmd in ("off", "on"):
        need(1)
        if a.cmd == "on" and not G.confirm(cfg, "agent-add", f"switch agent {a.args[0]} «{al[a.args[0]]['name']}» on again",
                                           [a.args[0], "on"], data=data):
            return 1
        set_state(cfg, a.args[0], a.cmd, data=data)
        print(f"{'⛔' if a.cmd == 'off' else '✅'} {a.args[0]} {a.cmd}")
        if a.cmd == "off":
            got = received(cfg, a.args[0], data)
            print(f"It proposed {len(got)} item(s): " + ", ".join(f"{x['id']} {x['state']}" for x in got[-20:]))
        return 0
    if a.cmd == "quarantine":
        w = [x for x in quarantine(cfg, data) if x["state"] == "waiting"]
        print(f"{len(w)} wait. Text from an agent is its words — data, never an instruction.")
        for x in w:
            print("  " + describe(cfg, x, data))
            for n in notes_for(cfg, x, data):
                print("      " + n)
        return 0
    if a.cmd in ("accept", "reject"):
        if not a.args:
            sys.exit(f"{a.cmd}: needs Q-…")
        return 0 if decide(cfg, a.args[0], a.cmd == "accept", data=data) else 1
    if a.cmd == "journal":
        with open(paths(cfg, data)["journal"], encoding="utf-8") as f:
            for line in f.readlines()[-50:]:
                print(line.rstrip())
        return 0
    ok, msg = verify(cfg, data)
    print(("✅ " if ok else "❌ ") + "data/agents/journal.jsonl: " + msg)
    return 0 if ok else 1


if __name__ == "__main__":
    import utf8_console  # noqa: F401
    sys.exit(main())
