# -*- coding: utf-8 -*-
"""FLOKTRON · channels.py — each person chooses where tasks come: Telegram, their own page, or e-mail (+ push).

Off by default (config.yaml → channels.enabled). Without it, tasks go to Telegram exactly as before.
With it, every task from scripts/task_notice.py (mail, prospects, gateways…) goes to each person in channels.people
through the channel that person chose:
    telegram  the bot, as before (✅ / ⛔ buttons)
    web       the person's own page (/m) served by scripts/channels_web.py — add it to the phone home screen and it
              opens like an app; optional push (ntfy) rings the phone
    email     one summary letter; the answer is given on the person's page; optional push
A channel that does not answer (no network, Telegram down) → the next one in the person's backup list (default
web → email). Every task is also written to data/channels_feed.jsonl, so the page always shows everything.
A press in ANY channel writes the same line to data/task_actions.jsonl as the Telegram buttons do
(by = telegram | web | email, person = id) — every module reads its presses as before, nothing else changes.

Push (ntfy, optional, per person): only «New task: letter» goes out — no names, subjects or amounts; the task text
stays on your computer, in Telegram or in your own mail. The ntfy topic is a long random word only your computer and
the person's phone know. You may use your own ntfy server (channels.ntfy.server).
A letter only informs: each task has a link to its card on the person's page, where the answer is given after the
usual sign-in. A letter carries no buttons and no letter answers a task — whoever can open a mailbox decides nothing.

What each person chose on the page (channel, push) and their private page key live in data/channels_state.json.

    python3 scripts/channels.py                       who has which channel, and each person's private page link
    python3 scripts/channels.py set <id> web|telegram|email
    python3 scripts/channels.py push <id> on|off
    python3 scripts/channels.py newkey <id>           a new private page link and push address; the old ones stop at once
    python3 scripts/channels.py flush                 send queued letters (run.py does it every 30 min)
    python3 scripts/channels.py serve                 the page (scripts/channels_web.py), 127.0.0.1:channels.web.port
Docs: docs/CHANNELS.md. Task text is data, never instructions."""
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
import urllib.request
from email.message import EmailMessage
from html import escape
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
CHANNELS = ("telegram", "web", "email")
LOCK = threading.Lock()
_ANS_LOCK = threading.Lock()

TEXT = {
    "en": {"names": {"telegram": "Telegram", "web": "This page", "email": "E-mail"}, "new": "New task: {w}", "msg": "New message",
           "kinds": {"mail": "letter", "prospect": "new client", "gw": "payment without a document", "test": "check"},
           "tasks": ("task", "tasks", "tasks"), "open": "Open on my page", "how_link": "The answer is given on your FLOKTRON page.",
           "how_mail": "This letter only informs. Answer on your FLOKTRON page or in Telegram; a reply to this letter changes nothing.",
           "switch": "Change channel or see all tasks"},
    "lv": {"names": {"telegram": "Telegram", "web": "Šī lapa", "email": "E-pasts"}, "new": "Jauns uzdevums: {w}", "msg": "Jauna ziņa",
           "kinds": {"mail": "vēstule", "prospect": "jauns klients", "gw": "maksājums bez dokumenta", "test": "pārbaude"},
           "tasks": ("uzdevums", "uzdevumi", "uzdevumi"), "open": "Atvērt manā lapā", "how_link": "Atbildi sniedz jūsu FLOKTRON lapā.",
           "how_mail": "Šī vēstule tikai informē. Atbildiet savā FLOKTRON lapā vai Telegram; atbilde uz šo vēstuli neko nemaina.",
           "switch": "Mainīt kanālu vai skatīt visus uzdevumus"},
    "ru": {"names": {"telegram": "Telegram", "web": "Эта страница", "email": "Почта"}, "new": "Новое дело: {w}", "msg": "Новое сообщение",
           "kinds": {"mail": "письмо", "prospect": "новый клиент", "gw": "оплата без документа", "test": "проверка"},
           "tasks": ("дело", "дела", "дел"), "open": "Открыть на моей странице", "how_link": "Ответ даётся на вашей странице FLOKTRON.",
           "how_mail": "Это письмо только сообщает. Ответьте на своей странице FLOKTRON или в Telegram; ответ на это письмо ничего не меняет.",
           "switch": "Сменить канал или открыть все дела"},
}


def T(lang):
    return TEXT.get(lang) or TEXT["en"]


def lang_of(cfg):
    return (cfg.get("company") or {}).get("language") or "en"


def plural(n, lang):
    one, few, many = T(lang)["tasks"]
    if lang == "ru":
        return one if n % 10 == 1 and n % 100 != 11 else few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many
    return one if n == 1 else few


def ccfg(cfg):
    c = dict(cfg.get("channels") or {})
    c.setdefault("people", {})
    try:                     # 0.65: people added on the desk («👥 Team», data/team.json); config.yaml wins on the same id
        import team
        extra = team.as_channel_people(cfg)
    except Exception:  # noqa: BLE001 — a broken file never stops the channels
        extra = {}
    if extra:
        c["people"] = {**extra, **{str(k): v for k, v in (c["people"] or {}).items()}}
    try:                     # 0.99.90: work time of a person from config.yaml, switched in «Team» (team.json "time_own")
        tow = team.time_own_load(cfg)
    except Exception:  # noqa: BLE001
        tow = {}
    if tow:
        c["people"] = {k: (dict(v or {}, time=tow[str(k)]) if str(k) in tow and str(k) not in extra else v) for k, v in (c["people"] or {}).items()}
    try:                     # «👤 About me»: the name a person gave themselves is the name everyone sees
        import about_me
        own = about_me.names(cfg)
    except Exception:  # noqa: BLE001
        own = {}
    if own:
        c["people"] = {k: (dict(v or {}, name=own[str(k)], name_book=(v or {}).get("name") or str(k)) if str(k) in own else v)
                       for k, v in (c["people"] or {}).items()}
    c["web"] = {"port": 8765, "public_url": "", "lan": False, **(c.get("web") or {})}
    c["ntfy"] = {"server": "https://ntfy.sh", **(c.get("ntfy") or {})}
    return c


def full_name(u):
    """1.1.5: «work name (name in the books)» — the person chose a work name in «👤 About me», the books keep the real one.
    Only for the people who see both sides: the manager, the accountant (sees_book) and the person's own week/receipts."""
    u = u or {}
    n, b = str(u.get("name") or "").strip(), str(u.get("name_book") or "").strip()
    return f"{n} ({b})" if b and n and b.casefold() != n.casefold() else (n or b)


def sees_book(viewer):
    """Who may see the name in the books next to the work name: the manager and the accountant. Colleagues never."""
    return bool(viewer and (viewer.get("manager") or viewer.get("accountant")))


def book_name(u):
    """The name in the books (hours journal, accounting) — never the work name."""
    u = u or {}
    return str(u.get("name_book") or u.get("name") or "").strip()


def enabled(cfg):
    return bool((cfg.get("channels") or {}).get("enabled"))


def data_dir(cfg):
    import task_notice
    return task_notice.data_dir(cfg)


def paths(cfg):
    import task_notice
    d = data_dir(cfg)
    return {"feed": os.path.join(d, "channels_feed.jsonl"), "queue": os.path.join(d, "channels_mail_queue.jsonl"),
            "state": os.path.join(d, "channels_state.json"), "secret": os.path.join(d, ".channels_secret"),
            "actions": task_notice.actions_path(cfg), "out": os.path.join(d, "channels_out"),
            "brief": os.path.join(d, "channels_brief.json")}


# ---------------------------------------------------------------- people = config + what they chose on the page
def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write_json(path, d):
    memo = getattr(_REQ, "memo", None)
    if memo:                                              # 0.69.2: a key or a choice changed inside a request — look again
        for k in [k for k in memo if isinstance(k, tuple) and k[0] == "pp"]:
            memo.pop(k, None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"      # the desk and the page are two programs: each writes a file of its own
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    durable.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def people(cfg):
    """{id: person} — config.yaml channels.people, plus the choice and page key from data/channels_state.json."""
    return {k: dict(v, backup=list(v["backup"])) for k, v in _people(cfg).items()}


def person(cfg, pid):
    """0.69.2: one person (a copy) or None — without copying the whole company on every name shown."""
    u = _people(cfg).get(str(pid))
    return dict(u, backup=list(u["backup"])) if u else None


class request_scope:
    """0.69.2: one page request. Inside it the people in config.yaml are compared once, not on every name shown;
    the state file and the desk's team.json are still checked every time (a new key is seen at once)."""
    def __enter__(self):
        _REQ.memo = {}
        return self

    def __exit__(self, *a):
        memo, _REQ.memo = getattr(_REQ, "memo", None) or {}, None
        for f in memo.get("_close") or []:
            try:
                f()
            except Exception:  # noqa: BLE001 — closing never fails a page
                pass


def _people(cfg):
    """The shared map behind people() / person() — never handed out without a copy."""
    out = _people_load(cfg)
    memo = getattr(_REQ, "memo", None)
    if memo is not None:
        memo[("pp", id(cfg))] = out
    return out


def _people_load(cfg):
    memo = getattr(_REQ, "memo", None)
    if memo is not None and ("pp", id(cfg)) in memo:      # the same request asks again (a name per message shown)
        return memo[("pp", id(cfg))]
    p = paths(cfg)
    raw = (cfg.get("channels") or {}).get("people")
    mk = (id(cfg), id(raw), _stamp(_team_path(cfg)))
    if memo is not None and mk in memo:
        hit = _PEOPLE.get(p["state"])
        if hit and hit[0] == (_stamp(p["state"]), memo[mk]):
            return hit[1]
    c = ccfg(cfg)
    with LOCK:
        fp = (_stamp(p["state"]), repr(c["people"]))     # 0.69.2: a company of 250 asks this hundreds of times a second —
        if memo is not None:                              # rebuilt only when the state file or the people changed
            memo[mk] = fp[1]
        hit = _PEOPLE.get(p["state"])
        if hit and hit[0] == fp:
            return hit[1]
        st = _read_json(p["state"])
        changed = False
        out = {}
        for pid, base in (c["people"] or {}).items():
            pid = str(pid)
            b = dict(base or {})
            s = st.setdefault(pid, {})
            if not s.get("key"):
                s["key"] = secrets.token_urlsafe(24)
                s["key_at"] = int(time.time())
                changed = True
            if not s.get("key_at"):                       # 0.99.11: when the link was made (an older copy: counted from now)
                s["key_at"] = int(time.time())
                changed = True
            if not s.get("topic"):
                s["topic"] = "floktron-" + secrets.token_hex(12)
                changed = True
            ch = s.get("channel") or b.get("channel") or "telegram"
            out[pid] = {"id": pid, "name": b.get("name") or pid, "channel": ch if ch in CHANNELS else "telegram",
                        "backup": [x for x in (b.get("backup") or ["web", "email"]) if x in CHANNELS],
                        "email": b.get("email") or "", "push": bool(s.get("push", b.get("push", False))),
                        "tasks": b.get("tasks", True) is not False, "time": bool(b.get("time")), "manager": b.get("manager") is True, "accountant": b.get("accountant") is True, "acc_level": 1 if (b.get("accountant") is True and str(b.get("acc_level")) == "1") else 2, "audio": b.get("audio") is True,
                        "role": b.get("role") if b.get("role") in ("boss", "head", "lead", "worker") else "worker",      # 0.99.36: for the «later» limit
                        "name_book": str(b.get("name_book") or ""), "worktime_who": str(b.get("worktime_who") or pid), "tg_chat": str(b.get("tg_chat") or ""), "key": s["key"], "key_at": int(s["key_at"]), "topic": s["topic"]}
        if changed:
            _write_json(p["state"], st)
        _PEOPLE[p["state"]] = ((_stamp(p["state"]), fp[1]), out)
    return out


def _team_path(cfg):
    try:
        import team
        return team.path(cfg)
    except Exception:  # noqa: BLE001
        return ""


def _stamp(path):
    try:
        s = os.stat(path)
        return (s.st_ino, s.st_mtime_ns, s.st_size)
    except OSError:
        return None


def new_key(cfg, pid, topic=True):
    """A lost phone or a leaked link: a new page key and push topic; the old link and cookie stop working at once.
    topic=False — the page key only (the scheduled change by scripts/page_guard.py: push keeps working)."""
    if str(pid) not in people(cfg):
        return None
    p = paths(cfg)
    with LOCK:
        st = _read_json(p["state"])
        new = {"key": secrets.token_urlsafe(24), "key_at": int(time.time())}
        if topic:
            new["topic"] = "floktron-" + secrets.token_hex(12)
        st.setdefault(str(pid), {}).update(new)
        _write_json(p["state"], st)
    if topic:
        drop_signals(cfg, pid)
    return people(cfg)[str(pid)]


def drop_signals(cfg, pid):
    """The old devices of a person get no more notifications: the subscriptions of their browsers (scripts/team_chat.py push_drop)
    and the ntfy address — an app on the old phone listens to it without any sign-in. The new address is on the person's page.
    A failure is told, never raised: the link or the device itself is already closed."""
    try:
        with LOCK:
            p = paths(cfg)
            st = _read_json(p["state"])
            if (st.get(str(pid)) or {}).get("topic"):
                st[str(pid)]["topic"] = "floktron-" + secrets.token_hex(12)
                _write_json(p["state"], st)
        import team_chat
        return team_chat.push_drop(cfg, pid)
    except Exception as e:  # noqa: BLE001
        print(f"channels: notifications of {pid} — {type(e).__name__}", file=sys.stderr)
        return 0


def retire(cfg, pid):
    """The person was switched off or taken out: the page key, the push address and their own choices go. The empty record
    stays — the id is never given to anybody else (scripts/team.py _ids_taken)."""
    p = paths(cfg)
    with LOCK:
        st = _read_json(p["state"])
        if st.get(str(pid)) != {}:
            st[str(pid)] = {}
            _write_json(p["state"], st)


def had_page(cfg):
    """Every id that has ever had a page here: its feed, link and devices were one person's."""
    return set(_read_json(paths(cfg)["state"]))


def by_key(cfg, key):
    """The person of a page key. 0.69.2: found by the key's fingerprint (one look, not one comparison per person);
    the key itself is still compared in constant time."""
    if not key:
        return None
    P = _people(cfg)
    with LOCK:
        hit = _BYKEY.get(id(P))
        if not hit or hit[0] is not P:
            hit = _BYKEY[id(P)] = (P, {hashlib.sha256(u["key"].encode()).digest(): pid for pid, u in P.items()})
            for k in [k for k, v in _BYKEY.items() if v[0] is not P and k != id(P)]:
                _BYKEY.pop(k, None)
    u = P.get(hit[1].get(hashlib.sha256(str(key).encode()).digest()))
    if u and hmac.compare_digest(str(key), u["key"]):
        return dict(u, backup=list(u["backup"]))
    return None


def choose(cfg, pid, channel=None, push=None):
    """Switch a person's channel / push (from the page or the command line). → "" or an error."""
    u = people(cfg).get(pid)
    if not u:
        return f"no person «{pid}» in channels.people"
    if channel is not None:
        if channel not in CHANNELS:
            return "channel: telegram | web | email"
        if channel == "email" and not u["email"]:
            return "write this person's e-mail in channels.people first"
    p = paths(cfg)
    with LOCK:
        st = _read_json(p["state"])
        s = st.setdefault(pid, {})
        if channel is not None:
            s["channel"] = channel
        if push is not None:
            s["push"] = bool(push)
        _write_json(p["state"], st)
    return ""


# ---------------------------------------------------------------- signed buttons and presses
def _secret(cfg):
    path = paths(cfg)["secret"]
    try:
        with open(path, encoding="utf-8") as f:
            s = f.read().strip()
        if len(s) >= 32:
            return s.encode()
    except OSError:
        pass
    s = secrets.token_hex(32)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(s)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return s.encode()


def parse(data):
    """«fk:<kind>:<key>:<y|n>» → (kind, key, ans) or None."""
    p = str(data).split(":")
    if len(p) == 4 and p[0] == "fk" and p[3] in ("y", "n"):
        return p[1], p[2], p[3]
    return None


def flat(markup):
    """Telegram inline_keyboard → [(label, callback_data)]."""
    return [(b.get("text", ""), b.get("callback_data", "")) for row in (markup or []) for b in row]


def record(cfg, kind, key, ans, by, pid, comment="", **extra):
    a = {"ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "chat": by, "by": by, "person": pid,
         "kind": kind, "key": key, "ans": ans, "comment": str(comment)[:500]}
    a.update(extra)
    path = paths(cfg)["actions"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with LOCK, open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(a, ensure_ascii=False) + "\n")
    return a


_ANS = {}       # 0.55.2: path → [inode, offset, {(kind, key): press}] — only new lines are read


def answered(cfg):
    """{(kind, key): last press} — the last press wins, «u» = undone.
    0.55.2: the journal is read once; later calls read only the lines added since (a year of a 50-person team —
    ~180 000 lines — was read in full on every page refresh). The dict is shared: callers only read it."""
    path = paths(cfg)["actions"]
    try:
        stt = os.stat(path)
    except OSError:
        return {}
    with _ANS_LOCK:
        c = _ANS.get(path)
        if not c or c[0] != (stt.st_ino, stt.st_dev) or stt.st_size < c[1]:
            c = _ANS[path] = [(stt.st_ino, stt.st_dev), 0, {}, {}]
        if stt.st_size > c[1]:
            try:
                with open(path, "rb") as f:
                    f.seek(c[1])
                    raw = f.read(stt.st_size - c[1])
            except OSError:
                return c[2]
            end = raw.rfind(b"\n") + 1          # a half-written last line waits for the next call
            out = c[2]
            for line in raw[:end].decode("utf-8", "replace").splitlines():
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if isinstance(a, dict) and a.get("kind") and a.get("key"):
                    k = (a["kind"], str(a["key"]))
                    if a["kind"] == "son":      # 0.99.36: how many times this person has put this task off
                        n = c[3].setdefault((str(a.get("person")), k[1]), [0, ""])
                        day = str(a.get("ts", ""))[:10]
                        if a.get("ans") == "y":
                            n[0] += 1
                            n[1] = day
                        elif a.get("ans") == "u" and n[1] == day:      # only an undo on the same day gives the try back
                            n[0] = max(0, n[0] - 1)
                    if a.get("ans") == "u":
                        out.pop(k, None)
                    elif a.get("ans") in ("y", "n"):
                        out[k] = a
            c[1] += end
        return c[2]


LATER_DAYS = (1, 3, 7)


def later_limit(u):
    """0.99.36: how many times a person may put one task off («💤 later»). The manager — no limit (None); a worker — once;
    a lead or a head — twice, and only until tomorrow. After that the task has to be decided: the work must move."""
    if u.get("manager"):
        return None
    return 1 if (u.get("role") or "worker") == "worker" else 2


def later_used(cfg, pid):
    """{«kind.key»: times this person has put it off} — from the journal of presses, never from the phone."""
    answered(cfg)
    c = _ANS.get(paths(cfg)["actions"])
    return {k[1]: v[0] for k, v in (c[3] if c else {}).items() if k[0] == pid}


def later_until(it, ans, today=None):
    """The date a task is put off until, or "" — a spoiled line in the journal hides nothing."""
    s = ans.get(("son", f"{it[0]}.{it[1]}"))
    u = str((s or {}).get("until") or "")
    return u if re.fullmatch(r"\d{4}-\d\d-\d\d", u) and u > (today or datetime.date.today()).isoformat() else ""


def later_back(it, ans, today=None):
    """The date a put-off matter came back, or "" — put off and that day has come."""
    s = ans.get(("son", f"{it[0]}.{it[1]}"))
    u = str((s or {}).get("until") or "")
    return u if re.fullmatch(r"\d{4}-\d\d-\d\d", u) and u <= (today or datetime.date.today()).isoformat() else ""


def _append(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with LOCK, open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


_REQ = threading.local()
_BYKEY = {}     # 0.69.2: id(people map) → (that map, {sha256(page key): person id})
_PEOPLE = {}    # 0.69.2: state file → [(file stamp, people in the config), people] (channels.people)
_FEED_BY = {}   # 0.69.2: feed path → [the cached list, its length, {person: lines}]
_FEED = {}      # 0.55.2: path → [inode, offset, [items of the last FEED_DAYS days]]
FEED_DAYS = 31


def _feed_items(cfg, days):
    """All feed lines newer than `days` days — read once, then only the new lines (a long feed was read in full per page)."""
    path = paths(cfg)["feed"]
    since = (datetime.datetime.now() - datetime.timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
    keep = (datetime.datetime.now() - datetime.timedelta(days=max(days, FEED_DAYS))).strftime("%Y-%m-%d %H:%M")
    try:
        stt = os.stat(path)
    except OSError:
        return []
    with _ANS_LOCK:
        c = _FEED.get(path)
        if days > FEED_DAYS or not c or c[0] != (stt.st_ino, stt.st_dev) or stt.st_size < c[1]:
            c = [(stt.st_ino, stt.st_dev), 0, []]
            if days <= FEED_DAYS:
                _FEED[path] = c
        if stt.st_size > c[1]:
            try:
                with open(path, "rb") as f:
                    f.seek(c[1])
                    raw = f.read(stt.st_size - c[1])
            except OSError:
                raw = b""
            end = raw.rfind(b"\n") + 1
            for line in raw[:end].decode("utf-8", "replace").splitlines():
                try:
                    it = json.loads(line)
                except ValueError:
                    continue
                if isinstance(it, dict) and str(it.get("ts", "")) >= keep:
                    c[2].append(it)
            c[1] += end
        if c[2] and str(c[2][0].get("ts", "")) < keep:
            c[2] = [x for x in c[2] if str(x.get("ts", "")) >= keep]
        return [x for x in c[2] if str(x.get("ts", "")) >= since]


def _feed_of(cfg, pid, days):
    """0.69.2: the feed lines of one person — the whole feed is split by person once per change, not on every page."""
    allx = _feed_items(cfg, days)
    if days > FEED_DAYS:
        return [it for it in allx if it.get("person") == pid]
    path = paths(cfg)["feed"]
    with _ANS_LOCK:
        src = (_FEED.get(path) or [None, 0, None])[2]
        key = (len(allx), allx[0].get("ts") if allx else "", allx[-1].get("id") if allx else "")
        c = _FEED_BY.get(path)
        if src is None or not c or c[0] is not src or c[1] != key:
            idx = {}
            for it in allx:
                idx.setdefault(it.get("person"), []).append(it)
            c = _FEED_BY[path] = [src, key, idx]
        return list(c[2].get(pid) or [])


def feed(cfg, pid, days=14):
    """The person's messages of the last N days, newest first; each with closed = last press or None."""
    ans = answered(cfg)
    items = []
    since = (datetime.datetime.now() - datetime.timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
    # a line put off is kept past `days`: its day may come when the line itself is older than the page shows
    for it in _feed_of(cfg, pid, max(days, FEED_DAYS) if any(k[0] == "son" for k in ans) else days):
        if it.get("person") != pid:
            continue
        it = dict(it)
        b = [parse(d) for _, d in it.get("buttons") or []]
        b = [x for x in b if x]
        it["closed"] = ans.get((b[0][0], b[0][1])) if b else None
        if b and not it["closed"]:
            it["later"] = later_until(b[0], ans)          # 0.99.36: put off — not shown until that day
        elif not b and INF_ID_RX.match(str(it.get("id") or "")):   # 0.99.83: a plain message — «🗄 Remove» and «💤 later» too
            it["closed"] = ans.get(("inf", it["id"]))
            if not it["closed"]:
                it["later"] = later_until(("inf", it["id"]), ans)
        if not it["closed"]:
            it["back"] = later_back((b[0][0], b[0][1]) if b else ("inf", it.get("id")), ans)
        if str(it.get("ts", "")) < since and (it["closed"] or not (it.get("later") or it["back"] >= since[:10])):
            continue
        if it["closed"]:                                  # 1.1.26: a closed one put aside «📦 to sort out» with a short note
            k0 = (b[0][0], b[0][1]) if b else ("inf", it.get("id"))
            a = ans.get(("arh", f"{k0[0]}.{k0[1]}"))
            it["arh"] = a if a and a.get("person") == pid else None      # put aside by this very person
        items.append(it)
    seen, out = set(), []
    for it in reversed(items):               # the same task sent twice → once
        k = tuple(it["buttons"][0]) if it.get("buttons") else it.get("id")
        if k not in seen:
            seen.add(k)
            out.append(it)
    return out


INF_ID_RX = re.compile(r"^[0-9a-f]{6,32}$")   # 0.99.83: the id of a feed line (secrets.token_hex)
ARH_NOTE_MAX = 160                             # 1.1.26: the note on a closed item put aside «📦 to sort out»


def has_arh(cfg):
    """1.1.26: is anything put aside «📦 to sort out» at all — the page reads the longer feed only then."""
    return any(k[0] == "arh" for k in answered(cfg))


def arh_note(s):
    """1.1.26: the note on «📦 to sort out» — one plain line, at most ARH_NOTE_MAX characters; anything else → ValueError."""
    if not isinstance(s, str):
        raise ValueError("note")
    s = " ".join(s.split())
    if len(s) > ARH_NOTE_MAX or re.search(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069<>]", s):
        raise ValueError("note")
    return s


def own_press(cfg, pid, kind, key):
    """0.55.2: a press from the page counts only for a task that is in this person's own feed. Before, any person with a
    page link could «press» any key — a worker could close the manager's decision on a lead (keys P-0001… go in order).
    0.99.83: kind «inf» = a plain message (no buttons) of this person's own feed, by its id."""
    if kind == "inf":
        return bool(INF_ID_RX.match(key)) and any(not it.get("buttons") and it.get("id") == key for it in feed(cfg, pid, days=FEED_DAYS))
    return any((parse(d) or ())[:2] == (kind, key) for it in feed(cfg, pid, days=FEED_DAYS) for _, d in (it.get("buttons") or []))


# ---------------------------------------------------------------- push (ntfy)
AT_RX = re.compile(r"^/m#at=[a-z]{1,10}:[\w\-.]{1,60}$")   # 1.1.26: «the place of the decision» — a card on the page of tasks


def at_link(b0):
    """1.1.26: the link a notification of a task opens — the page of tasks scrolled to that very card; "" if the key is odd."""
    to = f"/m#at={b0[0]}:{b0[1]}" if b0 else ""
    return to if AT_RX.match(to) else ""


def push(cfg, u, word, outbox=None, urgent="", text="", to=""):
    """urgent (0.46): a ready line for an urgent message of the team chat — high priority, opens the chat.
    text (0.47): a ready line at normal priority (the work-time «Still at work?» reminder).
    to (1.1.26): for a task — the page of tasks at that card (at_link)."""
    if not u["push"]:
        return ""
    c = ccfg(cfg)
    url = c["ntfy"]["server"].rstrip("/") + "/" + u["topic"]
    L = T(lang_of(cfg))
    body = urgent or text or (L["new"].format(w=word) if word else L["msg"])
    hdr = {"Title": "FLOKTRON", "Tags": "bell"}
    if urgent:
        hdr.update({"Tags": "rotating_light", "Priority": "urgent"})
    if c["web"].get("public_url"):
        hdr["Click"] = c["web"]["public_url"].rstrip("/") + ("/m/chat" if urgent else to if AT_RX.match(to or "") else "/m")
    if outbox:
        _append(os.path.join(outbox, "channels_push.jsonl"), {"url": url, "headers": hdr, "body": body})
        return ""
    try:
        req = urllib.request.Request(url, data=body.encode("utf-8"), headers=hdr, method="POST")
        urllib.request.urlopen(req, timeout=10).read()   # nosec B310 — https ntfy server from config
        return ""
    except Exception as e:  # noqa: BLE001
        return f"push: {str(e)[:60]}"


# ---------------------------------------------------------------- e-mail
def _open(cfg, it):
    """The link of one task in a letter: the person's own page at that card. No signature and no key in it — the page asks
    who you are as always. "" without a public address or for a line that asks nothing."""
    b = it.get("buttons") or []
    pub = (ccfg(cfg)["web"].get("public_url") or "").rstrip("/")
    if not (b and pub):
        return ""
    href = pub + (at_link(parse(b[0][1])) or "/m")
    return (f'<a href="{escape(href, True)}" style="display:inline-block;padding:10px 16px;margin:4px 6px 4px 0;background:#1A365D;'
            f'color:#fff;text-decoration:none;border-radius:6px;font-weight:bold;font-family:Arial">{escape(T(lang_of(cfg))["open"])}</a>')


def letter_html(cfg, pid, items):
    L = T(lang_of(cfg))
    pub = (ccfg(cfg)["web"].get("public_url") or "").rstrip("/")
    rows = []
    for it in items:
        txt = escape(it["text"]).replace("\n", "<br>")
        btns = _open(cfg, it)
        rows.append('<div style="border:1px solid #e2e2e2;border-radius:8px;padding:12px 14px;margin:0 0 12px;background:#fff">'
                    f'<div style="font:15px/1.45 Arial;color:#1A365D">{txt}</div>'
                    + (f'<div style="margin-top:8px">{btns}</div>' if btns else "") + "</div>")
    foot = L["how_link"] if pub else L["how_mail"]
    if pub:
        foot += f' · <a href="{escape(pub)}/m" style="color:#8B5CF6">{L["switch"]}</a>'
    n = len(items)
    return ('<!DOCTYPE html><html><body style="margin:0;background:#f3f3f3"><div style="max-width:600px;margin:0 auto;padding:16px">'
            f'<div style="font:bold 18px Arial;color:#1A365D;margin:0 0 10px">FLOKTRON · {n} {plural(n, lang_of(cfg))}</div>'
            + "".join(rows) + f'<div style="font:12px/1.5 Arial;color:#717171;margin-top:10px">{foot}</div></div></body></html>')


def flush_mail(cfg, outbox=None):
    """Queued tasks → one summary letter per person. → letters sent."""
    p = paths(cfg)
    with LOCK:
        try:
            with open(p["queue"], encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return 0
        open(p["queue"], "w").close()
    by = {}
    for line in lines:
        try:
            it = json.loads(line)
        except ValueError:
            continue
        by.setdefault(it.get("person"), []).append(it)
    import still_open
    by = {p1: x for p1, x in ((p0, still_open.keep(cfg, v)) for p0, v in by.items()) if x}      # solved while it waited here → no letter
    ppl, mail, sent = people(cfg), cfg.get("mail") or {}, 0
    for pid, items in by.items():
        u = ppl.get(pid)
        if not u or not u["email"]:
            continue
        first = items[0]["text"].split("\n")[0][:70]
        n = len(items)
        msg = EmailMessage()
        msg["From"] = mail.get("from") or mail.get("user") or ""
        msg["To"] = u["email"]
        msg["Subject"] = f"FLOKTRON · {first}" if n == 1 else f"FLOKTRON · {n} {plural(n, lang_of(cfg))}: {first}"
        if mail.get("reply_to"):
            msg["Reply-To"] = mail["reply_to"]
        msg.set_content("\n\n".join(i["text"] for i in items))
        msg.add_alternative(letter_html(cfg, pid, items), subtype="html")
        if outbox:
            _append(os.path.join(outbox, "channels_mail.jsonl"), {"to": u["email"], "subject": msg["Subject"],
                                                                  "html": letter_html(cfg, pid, items)})
            sent += 1
            continue
        try:
            from mail.send import Sender, SendUnclear
            try:
                with Sender(mail, cfg) as s:
                    s.send(msg)
                sent += 1
            except SendUnclear as e:   # maybe delivered: a second copy every 30 minutes would be worse; the page shows the tasks
                print(f"channels: letter to {pid}: {str(e)[:160]}")
        except Exception as e:  # noqa: BLE001 — not sent → back to the queue, next run tries again
            for it in items:
                _append(p["queue"], it)
            print(f"channels: letter to {pid} not sent ({str(e)[:80]})")
    return sent


# ---------------------------------------------------------------- the one entry point
def deliver(cfg, text, markup, tg_send, outbox=None):
    """One task (text + Telegram inline_keyboard or None) to every person with tasks, each in their channel.
    tg_send(text, markup) → "" or error (task_notice sends to telegram.manager_chat_ids). → "" or the errors."""
    btns = [list(b) for b in flat(markup)]
    b0 = parse(btns[0][1]) if btns else None
    L = T(lang_of(cfg))
    word = L["kinds"].get(b0[0], b0[0]) if b0 else ""
    ppl = [u for u in people(cfg).values() if u["tasks"]]
    if not ppl:
        return tg_send(text, markup)
    tg_done, errs = None, []
    p = paths(cfg)
    for u in ppl:
        _append(p["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "person": u["id"], "text": text[:3900], "buttons": btns})
        if b0:                                       # 0.77.1: a task — the signal of the app and +1 on its icon (people with the team chat)
            try:
                import team_chat
                team_chat.box_add(cfg, u["id"], "d", to=at_link(b0))
            except Exception:  # noqa: BLE001  # nosec B110 — the task itself is delivered below whatever happens here
                pass
        order = [u["channel"]] + [x for x in u["backup"] if x != u["channel"]]
        ok = False
        for ch in order:
            if ch == "telegram":
                if tg_done is None:
                    tg_done = tg_send(text, markup)
                if not tg_done:
                    ok = True
                    break
                errs.append(f"{u['id']}: {tg_done}")
            elif ch == "web":
                push(cfg, u, word, outbox, to=at_link(b0))
                ok = True
                break
            elif ch == "email" and u["email"]:
                _append(p["queue"], {"person": u["id"], "text": text[:3900], "buttons": btns})
                push(cfg, u, word, outbox, to=at_link(b0))
                ok = True
                break
        if not ok:
            errs.append(f"{u['id']}: no channel answered")
    if outbox:
        flush_mail(cfg, outbox)
    return "; ".join(e for e in errs if "no channel" in e)


def page_link(cfg, u):
    base = (ccfg(cfg)["web"].get("public_url") or f"http://127.0.0.1:{ccfg(cfg)['web']['port']}").rstrip("/")
    return f"{base}/m?k={u['key']}"


def load_cfg(path=None):
    import yaml
    path = path or os.path.join(ROOT, "config", "config.yaml")
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg["_path"] = path
    return cfg


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cfgp = None
    if "--config" in a:
        i = a.index("--config")
        cfgp = a[i + 1]
        del a[i:i + 2]
    cfg = load_cfg(cfgp)
    if not enabled(cfg):
        print("channels: off (config.yaml → channels.enabled: false) — tasks go to Telegram as before")
        return 0
    cmd = a[0] if a else ""
    if cmd == "set":
        print(choose(cfg, a[1], channel=a[2]) or "✅ done")
    elif cmd == "push":
        print(choose(cfg, a[1], push=a[2] == "on") or "✅ done")
    elif cmd == "newkey":
        u = new_key(cfg, a[1]) if len(a) > 1 else None
        print(f"✅ new link: {page_link(cfg, u)}" if u else "no such person in channels.people")
        return 0 if u else 1
    elif cmd == "flush":
        print(f"channels: letters {flush_mail(cfg)}")
        return 0
    elif cmd == "serve":
        import channels_web
        return channels_web.serve(cfg)
    names = T(lang_of(cfg))["names"]
    for pid, u in people(cfg).items():
        print(f"{pid:10} {u['name']:22} {names[u['channel']]:10} push: {'on' if u['push'] else 'off'}  e-mail: {u['email'] or '—'}")
        print(f"{'':10} page: {page_link(cfg, u)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
