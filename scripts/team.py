# -*- coding: utf-8 -*-
"""FLOKTRON · team.py — «👥 Team» on the desk: add a person, change their details, invite them, take them out
(docs/TEAM.md). 0.65.

On the desk (scripts/desk.py, only this computer) a «👥 Team» button opens the list of people and «➕ Add a person»:
name, role, team, who they report to, phone, e-mail, Telegram @username, a note, work time yes/no. «Save» →
  • the person is kept in data/team.json (owner-only) and counts as one more channels.people entry (own page /m,
    the team chat, work time if switched on) — config.yaml is never rewritten;
  • a one-time invite to the Telegram bot (worktime.py invite: one person, 24 hours — 0.99.89) when telegram.bot_username is set;
  • a ready message in LV / RU / EN with both links — the manager copies it and sends it personally. Nothing is
    sent by FLOKTRON itself.
Two things only the person can do, by design: open the invite and press Start (a Telegram bot cannot write first —
not by phone number, not by @username) and turn on the sign-in protection on their own phone at the first visit.
After Start, the bot and the page are linked by themselves (worktime_who) at once — marks from the page and the bot are one person (0.68.3).
People written in config.yaml channels.people are shown too; their details are changed in config.yaml, and on the
desk they get «message» and «new link» only.

Confirmed contacts (0.89) — so a made-up or mistyped address or number does not slip into the team:
  • e-mail: when a person is added (the form field is «send» by default), when their address changes, and on
    «✉️ Confirm e-mail», FLOKTRON sends one letter in the person's language (mail.* as for all letters) with a link
    <channels.web.public_url>/m/ok?c=<token>. The link opens a page with a «Confirm» button (a POST — mail scanners
    that open links by themselves confirm nothing). Only a SHA-256 fingerprint of the token is kept, for 24 hours (0.99.89; 7 days before); at most
    3 letters a person a day; the confirmation belongs to that address — a new address is «not confirmed» again.
  • phone: no SMS. With telegram.phone_confirm the bot asks after Start «📱 Confirm my number» (Telegram's own
    contact button — only the person's own number) and keeps a fingerprint of the digits, not the number; the list
    compares it with the phone written here: ✅ confirmed / ⚠ another number in Telegram / not confirmed. /phone asks again;
    0.89.4: «📱 Confirm phone» on the desk — the bot sends the same request to a person who already joined (≤3 a day).
The list shows the state under each contact. Only people added on the desk (data/team.json) take part.

Contacts (phone, e-mail, @username) stay in data/team.json on this computer: not in the log, not on other people's
pages. The log line says only the person's id. Every change keeps the previous file as data/team.json.bak.

    python3 scripts/team.py list      # who is in the team and how far they are connected
"""
import datetime
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import durable  # noqa: E402

LOCK = threading.Lock()
ROLES = ("worker", "lead", "head", "accountant", "assistant")    # 1.0.9: "assistant" — an assistant accountant (level 1, docs/BOOKS.md)
PID_RX = re.compile(r"^[a-z][a-z0-9_]{1,23}$")
PHONE_RX = re.compile(r"^\+?\d{7,15}$")
MAIL_RX = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,24}$")
TG_RX = re.compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")
CYR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
               "a b v g d e e zh z i y k l m n o p r s t u f h ts ch sh sch _ y _ e yu ya".split()))
_CACHE = {}
CONFIRM_HOURS, CONFIRM_PER_DAY = 24, 3      # 0.99.89: the link in the letter lives 24 hours (was 7 days)
OUTBOX = None          # tests: a folder — letters go to OUTBOX/team_mail.jsonl instead of the mail server


# ---------------------------------------------------------------- the file
def path(cfg):
    import task_notice
    return os.path.join(task_notice.data_dir(cfg), "team.json")


def load(cfg):
    """{id: person} added on the desk. Cached by file time — channels.ccfg() reads it often.
    0.91: the content comes through rights_guard.read — a file changed past FLOKTRON, damaged or gone is not applied:
    the last sealed content is used and the managers are told (scripts/rights_guard.py)."""
    import rights_guard
    p = path(cfg)
    key = tuple(_stamp(x) for x in (p, os.path.join(os.path.dirname(p), rights_guard.JOURNAL)))
    if key == (None, None):
        return {}
    hit = _CACHE.get(p)
    if hit and hit[0] == key:
        return {k: dict(v) for k, v in hit[1].items()}
    try:
        raw = rights_guard.read(p)[1]
        d = json.loads(raw.decode("utf-8")) if raw is not None else {}
        d = {str(k): v for k, v in (d.get("people") or {}).items() if PID_RX.match(str(k)) and isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        d = {}
    key = tuple(_stamp(x) for x in (p, os.path.join(os.path.dirname(p), rights_guard.JOURNAL)))   # a first read seals
    _CACHE[p] = (key, d)
    return {k: dict(v) for k, v in d.items()}


def _stamp(p):
    try:
        st = os.stat(p)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def archive_load(cfg):
    """0.98: {id: person} switched off «to the archive» — kept in the same sealed data/team.json under "archive"."""
    import rights_guard
    try:
        raw = rights_guard.read(path(cfg))[1]
        d = json.loads(raw.decode("utf-8")) if raw is not None else {}
        return {str(k): dict(v) for k, v in (d.get("archive") or {}).items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def crews_load(cfg):
    """0.99.18: {crew name: {"archived": date, "people": [ids]}} — crews (offices) put away «to the archive». Kept in the same
    sealed data/team.json under "crews_archive"."""
    import rights_guard
    try:
        raw = rights_guard.read(path(cfg))[1]
        d = json.loads(raw.decode("utf-8")) if raw is not None else {}
        return {str(k): dict(v) for k, v in (d.get("crews_archive") or {}).items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def nodes_load(cfg):
    """0.99.90 «Nodes»: {name: {"kind", "head", "created", "pos": {id: role on this node}}} — offices, sites, crews
    and departments made with «＋ New node». A node is a team conversation like any crew: its people are those whose
    «team» is this name or who have it in «also» (one person — several nodes). Kept in the same sealed data/team.json."""
    import rights_guard
    try:
        raw = rights_guard.read(path(cfg))[1]
        d = json.loads(raw.decode("utf-8")) if raw is not None else {}
        return {str(k): dict(v) for k, v in (d.get("nodes") or {}).items() if isinstance(v, dict) and _txt(k, 40)}
    except (OSError, ValueError, AttributeError):
        return {}


def time_own_load(cfg):
    """0.99.90: {id: True/False} — work time switched on or off in «Team» for a person written in config.yaml (the manager
    who set FLOKTRON up). config.yaml itself is never rewritten; the switch lives in the same sealed data/team.json."""
    import rights_guard
    try:
        raw = rights_guard.read(path(cfg))[1]
        d = json.loads(raw.decode("utf-8")) if raw is not None else {}
        return {str(k): bool(v) for k, v in (d.get("time_own") or {}).items() if isinstance(v, bool)}
    except (OSError, ValueError, AttributeError):
        return {}


def memberships(u):
    """The nodes (crew names) of one person: their own «team» first, then «also». No duplicates, case kept."""
    out, seen = [], set()
    for t in [(u or {}).get("team")] + list((u or {}).get("also") or []):
        t = _txt(t, 40)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out


def _node_in(u, name):
    return name.lower() in {t.lower() for t in memberships(u)}


def _node_join(u, name):
    """Into a node without a new invite: no own crew → this one becomes it, otherwise it is added to «also»."""
    if _node_in(u, name):
        return False
    if not _txt(u.get("team"), 40):
        u["team"] = name
    else:
        u["also"] = memberships(u)[1:] + [name]
    return True


def _node_out(u, name):
    """Out of a node. When it was the own crew, the first of «also» takes its place (the person keeps their other nodes)."""
    if not _node_in(u, name):
        return False
    rest = [t for t in memberships(u) if t.lower() != name.lower()]
    if rest:
        u["team"] = rest[0]
    else:
        u.pop("team", None)
    if rest[1:]:
        u["also"] = rest[1:]
    else:
        u.pop("also", None)
    return True


def leave_self(cfg, pid, name):
    """A person leaves a node themselves (from the node's conversation): only nodes they are in, only people added on the
    desk. The manager can bring them back with «＋ Connect people» — no new invite."""
    name = _txt(name, 40)
    with LOCK:
        mine = load(cfg)
        u = mine.get(pid)
        if u is None or not name:
            return 400, {"ok": False, "error": "in_config" if u is None else "no_crew"}
        if not _node_out(u, name):
            return 404, {"ok": False, "error": "no_crew"}
        nodes = nodes_load(cfg)
        for k, n in nodes.items():
            if k.lower() == name.lower():
                (n.get("pos") or {}).pop(pid, None)
                if n.get("head") == pid:
                    n["head"] = ""
        save(cfg, mine, "left a node", nodes=nodes)
        log(cfg, f"{pid}: left a node themselves")
    return 200, {"ok": True}


def crews_archived(cfg):
    """Names of the crews in the archive, lower case — the team chat hides their conversations while nobody is in them."""
    return {k.lower() for k in crews_load(cfg)}


def save(cfg, people_, why="saved", archive=None, crews=None, nodes=None, time_own=None):
    import rights_guard
    p = path(cfg)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    archive = archive_load(cfg) if archive is None else archive          # 0.98: a save of the people keeps the archive
    crews = crews_load(cfg) if crews is None else crews                  # 0.99.18: and the archive of crews
    nodes = nodes_load(cfg) if nodes is None else nodes                  # nodes: offices, sites, crews, departments
    time_own = time_own_load(cfg) if time_own is None else time_own      # 0.99.90: work time of a person from config.yaml
    with rights_guard.writing(p, why):                   # 0.91: one writer at a time, the new content is sealed
        if os.path.exists(p):
            with open(p, "rb") as f:
                old = f.read()
            fd = os.open(p + ".bak", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(old)
        tmp = p + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dict({"v": 1, "people": people_}, **({"archive": archive} if archive else {}), **({"crews_archive": crews} if crews else {}), **({"nodes": nodes} if nodes else {}), **({"time_own": time_own} if time_own else {})),
                      f, ensure_ascii=False, indent=1)
        durable.replace(tmp, p)
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
    _CACHE.pop(p, None)


def as_channel_people(cfg):
    """team.json → the shape of config.yaml channels.people (used by channels.ccfg)."""
    out = {}
    for pid, u in load(cfg).items():
        out[pid] = {"name": u.get("name") or pid, "channel": "web", "backup": [], "email": u.get("email") or "",
                    "time": bool(u.get("time")), "chat": True, "role": u.get("role") if u.get("role") in ROLES[:3] else "worker",
                    "team": u.get("team") or "", "reports_to": u.get("reports_to") or "", "accountant": u.get("role") in ("accountant", "assistant")}
        if u.get("role") == "assistant":                               # 1.0.9: level 1 — set by the manager only
            out[pid]["acc_level"] = 1
        if memberships(u)[1:]:                                         # nodes: one person in several nodes
            out[pid]["also"] = memberships(u)[1:]
        if isinstance(u.get("lunch_min"), int):                        # 1.0.8: the contract — lunch and hours a day (scripts/week.py)
            out[pid]["lunch_min"] = u["lunch_min"]
        if u.get("day_hours") == "free" or isinstance(u.get("day_hours"), (int, float)):
            out[pid]["day_hours"] = u["day_hours"]
        if isinstance(u.get("guest"), list):                           # 0.87: a guest of a vehicle (scripts/sites.py)
            out[pid]["guest"] = list(u["guest"])
        cid = str(u.get("worktime_who") or "") or chat_of(cfg, u)     # Start pressed → the same person at once,
        if cid:                                                         # not only after the desk list was opened
            out[pid]["worktime_who"] = cid
            out[pid]["tg_chat"] = cid
    return out


def log(cfg, msg):
    import task_notice
    try:
        with open(os.path.join(task_notice.data_dir(cfg), "team.log"), "a", encoding="utf-8") as f:
            f.write(datetime.datetime.now().strftime("%Y-%m-%d %H:%M") + " " + msg + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- helpers
def _txt(v, n):
    v = "".join(ch for ch in str(v or "") if ch.isprintable()).strip()
    return re.sub(r"\s+", " ", v)[:n]


def make_id(name, taken):
    first = name.split()[0].lower() if name.split() else ""
    s = unicodedata.normalize("NFKD", first)
    s = "".join(CYR.get(ch, ch) for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]", "", s)[:16] or "person"
    if not s[0].isalpha():
        s = "p" + s
    pid, n = s, 2
    while pid in taken:
        pid, n = f"{s}{n}", n + 1
    return pid


def wt_log(cfg):
    import task_notice
    import worktime
    return worktime.events_path(cfg, task_notice.data_dir(cfg))


def bot_name(cfg):
    b = str((cfg.get("telegram") or {}).get("bot_username") or "").lstrip("@")
    return b if re.match(r"^[A-Za-z0-9_]{3,40}$", b) else ""


def chat_of(cfg, u):
    import worktime
    code = (u or {}).get("invite")
    if not code:
        return ""
    used = worktime._read_json(worktime.used_path(wt_log(cfg)))
    return str((used.get(code) or {}).get("chat") or "")


def _all_people(cfg):
    import channels as C
    return C.ccfg(cfg)["people"] or {}


# ---------------------------------------------------------------- what the desk shows
def view(cfg, today=None):
    import channels as C
    today = today or datetime.date.today().isoformat()
    mine = load(cfg)
    linked = False
    for pid, u in mine.items():          # Start pressed → link the bot and the page
        cid = chat_of(cfg, u)
        if cid and u.get("worktime_who") != cid:
            u["worktime_who"] = cid
            linked = True
            log(cfg, f"{pid}: bot and page linked")
    if linked:
        with LOCK:
            save(cfg, mine)
    raw = _all_people(cfg)
    import worktime
    worktime.settle(wt_log(cfg))                     # 0.99.89: an invite made before with a term in days → 24 hours
    out = []
    for pid, b in raw.items():
        pid = str(pid)
        m = mine.get(pid)
        boss = b.get("manager") is True or b.get("role") == "boss"
        if m:
            cid = m.get("worktime_who") or ""
            if cid:
                st = "linked"
            elif m.get("invite") and (not _inv_until(cfg, m) or worktime.invite_over(_inv_until(cfg, m))):
                st = "expired"
            elif m.get("invite"):
                st = "invited"
            else:
                st = "none"
        else:
            st = "config"
        role = "boss" if boss else (("assistant" if str(b.get("acc_level")) == "1" else "accountant") if b.get("accountant") is True else (b.get("role") if b.get("role") in ROLES else "worker"))
        ms, pst = (mail_state(m, today), phone_state(cfg, m)) if m else ("", "")
        out.append({"id": pid, "name": b.get("name") or pid, "book": b.get("name_book") or "", "role": role, "team": b.get("team") or "", "also": memberships(b)[1:],
                    "reports_to": b.get("reports_to") or "", "email": (m or b).get("email") or "",
                    "phone": (m or {}).get("phone") or "", "tg": (m or {}).get("tg") or "", "note": (m or {}).get("note") or "",
                    "lang": (m or {}).get("lang") or "", "time": bool((m or b).get("time")), "chat_only": bool((m or {}).get("chat_only")),
                    "dog_h": ("free" if (m or {}).get("day_hours") == "free" else ("%g" % m["day_hours"]) if isinstance((m or {}).get("day_hours"), (int, float)) else ""),
                    "obed": str(m["lunch_min"]) if isinstance((m or {}).get("lunch_min"), int) else "", "desk": bool(m), "status": st, "until": _inv_until(cfg, m) if m else "",
                    "until_txt": worktime.invite_until_text(_inv_until(cfg, m), year=False) if m else "",
                    "mail_st": ms, "mail_on": _ddmm((m or {}).get("email_ok") or ((m or {}).get("email_chk") or {}).get("sent")),
                    "phone_st": pst, "phone_on": _ddmm(((m or {}).get("phone_ask") or {}).get("sent") if pst in ("asked", "perr")
                                                       else ((_phones(cfg).get(str((m or {}).get("worktime_who") or "")) or {}).get("ts")))})
    ci = _chat_info(cfg)                                   # 0.98: the card shows where the person is and whom they may write to
    try:
        import about_me
        AB = about_me.all_(cfg)                            # «👤 About me»: what the person wrote about themselves
    except Exception:  # noqa: BLE001
        AB = {}
    try:                                                   # 0.99.90: who has really come in — a device on the page or the bot
        import passkey as PK
        devs = PK.Passkeys(cfg).load()["creds"]
    except Exception:  # noqa: BLE001
        devs = {}
    for x in out:
        x["on"] = bool(x["role"] == "boss" or x["status"] in ("linked", "config") or devs.get(x["id"]))
        x["about"] = AB.get(x["id"]) or {}
        i = (ci or {}).get(x["id"])
        x["chat"], x["convs"], x["dm"] = bool(i), (i or {}).get("convs", []), (i or {}).get("dm", [])
    arch = [{"id": k, "name": a.get("name") or k, "date": _ddmm(a.get("archived")), "note": a.get("note") or ""}
            for k, a in sorted(archive_load(cfg).items(), key=lambda t: str(t[1].get("archived") or ""), reverse=True)]
    crews = [{"name": k, "date": _ddmm(a.get("archived")), "n": len(a.get("people") or [])}
             for k, a in sorted(crews_load(cfg).items(), key=lambda t: t[0].lower())]
    if not mail_ready(cfg):                              # no mail on this installation: not a failed letter, just no letters
        for x in out:
            if x["mail_st"] in ("err", "no"):
                x["mail_st"] = "off"
    return {"ok": True, "people": out, "archive": arch, "crews_archive": crews, "nodes": node_list(cfg, raw), "mail": mail_ready(cfg),
            "chat_on": ci is not None, "bot": bool(bot_name(cfg)), "pages": C.enabled(cfg),
            "public": bool(C.ccfg(cfg)["web"].get("public_url")),
            "phone_ask": bool((cfg.get("telegram") or {}).get("phone_confirm"))}


KINDS = ("office", "site", "crew", "dept")


def _site_map(cfg):
    """Live sites (scripts/sites.py) by the name of their conversation, lower case → {"id", "name", "team"}. Vehicles and
    archived sites are left out; {} when «Sites» is off. A site is a node of the team: it is shown and made in one place."""
    try:
        import sites as S
        if not S.enabled(cfg):
            return {}
        return {str(x["team"]).lower(): {"id": x["id"], "name": str(x["name"] or ""), "team": str(x["team"])}
                for x in S.sites(cfg) if not S.is_veh(x) and _txt(x["team"], 40) == str(x["team"])}
    except Exception:  # noqa: BLE001 — the team page must open even when the sites database does not
        return {}


def _site_new(cfg, raw, name):
    """A new node of the kind «site» gets its site (and passport) at once, unless there is one already."""
    try:
        import sites as S
        if not S.enabled(cfg) or name.lower() in _site_map(cfg):
            return
        sid, err = S.create(cfg, _boss(raw), name, name)
        log(cfg, "node: site made" if sid else f"node: site not made ({str(err)[:40]})")
    except Exception as e:  # noqa: BLE001 — the node is made; the site can be added on the sites page
        log(cfg, f"node: site not made: {type(e).__name__}")


def node_list(cfg, raw=None):
    """Every node: those made with «＋ New node» and every crew name people carry (team / also). Archived crews nobody is
    in are left out. → [{"name", "kind", "head", "members": [{"id", "pos"}], "made": bool}] sorted by name."""
    raw = _all_people(cfg) if raw is None else raw
    reg, gone = nodes_load(cfg), crews_archived(cfg)
    names = {}
    for k in reg:
        names.setdefault(k.lower(), k)
    for x in raw.values():
        for t in memberships(x):
            names.setdefault(t.lower(), t)
    sm = _site_map(cfg)
    for low, x in sm.items():                                  # a site nobody made a node for is a node all the same
        if low not in gone:
            names.setdefault(low, x["team"])
    out = []
    for low, name in names.items():
        n = next((v for k, v in reg.items() if k.lower() == low), None) or {}
        mem = [{"id": str(k), "pos": _txt((n.get("pos") or {}).get(str(k)), 30)} for k, x in raw.items()
               if _node_in(x, name) and not ((x or {}).get("manager") is True or (x or {}).get("role") == "boss")]
        if low in gone and not mem:
            continue
        out.append(dict({"name": name, "kind": n.get("kind") if n.get("kind") in KINDS else ("site" if low in sm else "crew"),
                         "head": str(n.get("head") or ""), "members": mem, "made": bool(n), "created": _ddmm(n.get("created")),
                         "by": str(n.get("by") or "")},
                        **({"site": sm[low]["id"], "sname": sm[low]["name"]} if low in sm else {})))
    return sorted(out, key=lambda x: x["name"].lower())


def mail_ready(cfg):
    """Letters can leave this installation (mail.* is set up). Tests (OUTBOX) count as ready."""
    m = cfg.get("mail") or {}
    return bool(OUTBOX) or bool(m.get("user") or m.get("smtp_host"))


def _chat_info(cfg):
    """0.98: {id: {"convs": [the shared conversations the person sees], "dm": [whom they may write to privately]}} by the
    team chat's own rules; None — the team chat is off."""
    try:
        import team_chat as TC
        if not TC.enabled(cfg):
            return None
        P = TC.people(cfg)
        TC.sync(cfg)
        with TC._L:
            con = TC._db(cfg)
            try:
                rows = [dict(r) for r in con.execute("SELECT * FROM conv WHERE kind IN ('all','team') ORDER BY kind, title")]
            finally:
                con.close()
        return {pid: {"convs": [TC.title_for(cfg, cv, pid) for cv in rows if TC.can_see(cfg, pid, cv, P)],
                      "dm": [TC.first_name(P[i], i) for i in P if TC.can_dm(cfg, pid, i, P)]} for pid in P}
    except Exception as e:                                  # the list of people must open even if the chat base does not
        log(cfg, f"team chat details not read: {type(e).__name__}")
        return {}


def _unlink(cfg, u):
    """Close the way into the bot: the linked chat, the phone fingerprint, the unused invite."""
    import worktime
    cid, code = u.get("worktime_who") or chat_of(cfg, u), u.get("invite")
    if cid:
        worktime.remove(wt_log(cfg), cid)
        pp = os.path.join(os.path.dirname(wt_log(cfg)), "worktime_phones.json")    # 0.89: the fingerprint goes too
        ph = worktime._read_json(pp)
        if str(cid) in ph:
            ph.pop(str(cid))
            worktime._write_json(pp, ph)
    if code:
        ip = worktime.invites_path(wt_log(cfg))
        inv = worktime._read_json(ip)
        if code in inv:
            inv.pop(code)
            worktime._write_json(ip, inv)


# ---------------------------------------------------------------- confirmed contacts (0.89)
def _h(s):
    return hashlib.sha256(str(s).encode("utf-8")).hexdigest()


def _ddmm(iso):
    return ".".join(reversed(str(iso or "")[:10].split("-")[1:])) if iso else ""


def _phones(cfg):
    import worktime
    return worktime._read_json(os.path.join(os.path.dirname(wt_log(cfg)), "worktime_phones.json"))


def mail_state(u, today=None):
    """'' no address · ok · sent · expired · err · no."""
    e = str((u or {}).get("email") or "").strip().lower()
    if not e:
        return ""
    if str(u.get("email_ok_for") or "").lower() == e:
        return "ok"
    ch = u.get("email_chk") if isinstance(u.get("email_chk"), dict) else {}
    if str(ch.get("for") or "").lower() != e:
        return "no"
    if ch.get("err"):
        return "err"
    if chk_over(ch):
        return "expired"
    return "sent"


def phone_state(cfg, u):
    """'' no phone · ok · diff · no (joined the bot, not confirmed) · wait (not in the bot yet)."""
    d = re.sub(r"\D", "", str((u or {}).get("phone") or ""))
    if not d:
        return ""
    cid = str(u.get("worktime_who") or "") or chat_of(cfg, u)
    rec = _phones(cfg).get(cid) if cid else None
    if not isinstance(rec, dict):
        if not cid:
            return "wait"
        pa = u.get("phone_ask") if isinstance(u.get("phone_ask"), dict) else {}
        if pa.get("for") == _h(d) and pa.get("chat") == cid:             # 0.89.4: the desk asked the bot to ask the person
            return "perr" if pa.get("err") else "asked"
        return "no"
    if rec.get("h") == _h(d) or (len(d) <= 8 and rec.get("h8") == _h(d[-8:])):    # a local number without the country code
        return "ok"
    return "diff"


def _inv_until(cfg, m):
    """The term of a person's bot invite. The invites file of worktime is the truth (0.99.89 cuts old terms there)."""
    import worktime
    code = (m or {}).get("invite")
    if not code:
        return ""
    v = worktime._read_json(worktime.invites_path(wt_log(cfg))).get(code)
    return str((v or {}).get("until") or "") if isinstance(v, dict) else str((m or {}).get("until") or "")


def chk_until(ch):
    """When the link of a «confirm your address» letter stops working: 24 hours after it was sent (0.99.89) — also
    for a letter sent earlier with «7 days» in it. → "YYYY-MM-DD HH:MM" or ''."""
    try:
        sent = datetime.datetime.fromisoformat(str((ch or {}).get("sent") or ""))
    except ValueError:
        return str((ch or {}).get("until") or "")
    return (sent + datetime.timedelta(hours=CONFIRM_HOURS)).strftime("%Y-%m-%d %H:%M")


def chk_over(ch, now=None):
    import worktime
    u = chk_until(ch)
    return (not u) or worktime.invite_over(u, now)


CMAIL = {
    "lv": ("Apstipriniet e-pasta adresi — FLOKTRON", "Labdien, {first}!",
           "Jūs pievienoja darba sistēmai FLOKTRON un norādīja šo e-pasta adresi. Lūdzu, apstipriniet, ka tā ir jūsu: atveriet saiti un nospiediet «Apstiprināt».",
           "Apstiprināt adresi", "Saite derīga līdz {until}. Ja šo vēstuli negaidījāt, neko nedariet — adrese netiks apstiprināta."),
    "ru": ("Подтвердите адрес e-mail — FLOKTRON", "Здравствуйте, {first}!",
           "Вас добавили в рабочую систему FLOKTRON и указали этот адрес e-mail. Подтвердите, пожалуйста, что он ваш: откройте ссылку и нажмите «Подтвердить».",
           "Подтвердить адрес", "Ссылка действует до {until}. Если вы не ждали этого письма, ничего не делайте — адрес не будет подтверждён."),
    "en": ("Confirm your e-mail address — FLOKTRON", "Hello {first},",
           "You have been added to the FLOKTRON work system with this e-mail address. Please confirm that it is yours: open the link and press “Confirm”.",
           "Confirm address", "The link is valid until {until}. If you did not expect this e-mail, do nothing — the address will not be confirmed."),
}
OKPAGE = {
    "lv": ("Apstiprināt e-pasta adresi {m}?", "Apstiprināt", "✅ Paldies! Adrese apstiprināta. Logu var aizvērt.",
           "Saite neder vai jau izmantota.", "Saite novecojusi — palūdziet atsūtīt jaunu vēstuli."),
    "ru": ("Подтвердить адрес {m}?", "Подтвердить", "✅ Спасибо! Адрес подтверждён. Окно можно закрыть.",
           "Ссылка не подходит или уже использована.", "Ссылка устарела — попросите прислать новое письмо."),
    "en": ("Confirm the e-mail address {m}?", "Confirm", "✅ Thank you! The address is confirmed. You can close this window.",
           "This link does not work or has already been used.", "This link has expired — ask for a new e-mail."),
}


def _mask(e):
    a, _, d = str(e or "").partition("@")
    return (a[:1] + "•••@" + d) if d else "•••"


def confirm_letter(cfg, u, link, until, lang):
    from email.message import EmailMessage
    from html import escape as E
    L = CMAIL.get(lang) or CMAIL["en"]
    first = (u.get("name") or "").split()[0] if (u.get("name") or "").split() else ""
    hi, body, btn = L[1].format(first=first), L[2], L[3]
    import worktime
    tail = L[4].format(until=worktime.invite_until_text(until))
    mail = cfg.get("mail") or {}
    msg = EmailMessage()
    msg["From"] = mail.get("from") or mail.get("user") or ""
    msg["To"] = u["email"]
    msg["Subject"] = L[0]
    if mail.get("reply_to"):
        msg["Reply-To"] = mail["reply_to"]
    msg.set_content(f"{hi}\n\n{body}\n\n{link}\n\n{tail}\n")
    msg.add_alternative(f'<div style="font-family:Arial,sans-serif;font-size:15px;color:#1A365D;max-width:520px"><p>{E(hi)}</p><p>{E(body)}</p>'
                        f'<p style="margin:22px 0"><a href="{E(link)}" style="background:#1A365D;color:#fff;text-decoration:none;padding:11px 20px;'
                        f'border-radius:8px;display:inline-block;font-weight:600">{E(btn)}</a></p>'
                        f'<p style="font-size:13px;color:#717171">{E(tail)}<br>{E(link)}</p></div>', subtype="html")
    return msg


def _send(cfg, msg):
    """→ '' sent, or a short reason. OUTBOX (tests) — written to a file, nothing leaves."""
    if OUTBOX:
        with open(os.path.join(OUTBOX, "team_mail.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"to": msg["To"], "subject": msg["Subject"], "text": msg.get_body(("plain",)).get_content()}, ensure_ascii=False) + "\n")
        return ""
    if not (cfg.get("mail") or {}).get("user") and not (cfg.get("mail") or {}).get("smtp_host"):
        return "mail is not set up (config.yaml → mail)"
    try:
        from mail.send import Sender
        with Sender(cfg.get("mail") or {}, cfg) as s:
            s.send(msg, approved=[msg["To"]])       # the manager typed this address on the desk for this person
        return ""
    except Exception as e:  # noqa: BLE001 — the reason is shown on the desk; the letter can be sent again
        return (str(e) or type(e).__name__)[:80]


def _tg_send(cfg, chat_id, text, markup):
    """0.89.4: one message from the bot → '' or a short reason. OUTBOX (tests) — written to a file, nothing leaves."""
    if OUTBOX:
        with open(os.path.join(OUTBOX, "team_tg.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"chat": str(chat_id), "text": text, "markup": markup}, ensure_ascii=False) + "\n")
        return ""
    tg = cfg.get("telegram") or {}
    try:
        from bot.telegram_bot import Api, token_from
        p = {"chat_id": str(chat_id), "text": text[:3900], "reply_markup": markup}
        if tg.get("protect_content", True) is not False:
            p["protect_content"] = True
        Api(token_from(tg), timeout=20).call("sendMessage", **p)
    except Exception as e:  # noqa: BLE001 — the reason is shown on the desk; the request can be sent again
        return f"Telegram: {(str(e) or type(e).__name__)[:80]}"
    return ""


def send_phone_ask(cfg, mine, pid):
    """0.89.4: the bot asks a person who already joined it to confirm the number with Telegram's contact button — the same
    message as right after Start; the answer goes to the bot (telegram.phone_confirm). The caller holds LOCK and saves `mine`."""
    import channels as C
    from bot.telegram_bot import PHONE_TEXT
    u = mine.get(pid)
    if u is None:
        return 400, {"ok": False, "error": "in_config"}
    d = re.sub(r"\D", "", str(u.get("phone") or ""))
    if not d:
        return 400, {"ok": False, "error": "no_phone"}
    cid = str(u.get("worktime_who") or "") or chat_of(cfg, u)
    if not cid:
        return 400, {"ok": False, "error": "not_joined"}
    if not (cfg.get("telegram") or {}).get("phone_confirm"):
        return 400, {"ok": False, "error": "phone_off"}
    if phone_state(cfg, u) == "ok":
        return 400, {"ok": False, "error": "phone_ok"}
    today = datetime.date.today().isoformat()
    pa = u.get("phone_ask") if isinstance(u.get("phone_ask"), dict) else {}
    n = int(pa.get("n") or 0) if pa.get("day") == today else 0
    if n >= CONFIRM_PER_DAY:
        return 429, {"ok": False, "error": "limit_tg"}
    L = PHONE_TEXT.get(u.get("lang") or C.lang_of(cfg)) or PHONE_TEXT["en"]
    err = _tg_send(cfg, cid, L["ask"], {"keyboard": [[{"text": L["btn"], "request_contact": True}], [{"text": L["later"]}]],
                                        "resize_keyboard": True, "one_time_keyboard": True})
    u["phone_ask"] = {"for": _h(d), "chat": cid, "sent": datetime.datetime.now().isoformat(timespec="minutes"),
                      "day": today, "n": n + 1, "err": err}
    log(cfg, f"{pid}: the bot asked to confirm the phone number " + ("— NOT sent" if err else ""))
    if err:
        return 502, {"ok": False, "error": "tg_fail", "why": err}
    return 200, {"ok": True}


def send_confirm(cfg, mine, pid, why="button"):
    """One letter «confirm your address». The caller holds LOCK and saves `mine`. → (status, dict)."""
    import channels as C
    u = mine.get(pid)
    if u is None:
        return 400, {"ok": False, "error": "in_config"}
    e = str(u.get("email") or "").strip()
    if not e:
        return 400, {"ok": False, "error": "no_email"}
    if mail_state(u) == "ok":
        return 400, {"ok": False, "error": "already"}
    if not mail_ready(cfg):                              # nothing to send with — say so, do not mark the letter as failed
        return 400, {"ok": False, "error": "no_mail"}
    pub = (C.ccfg(cfg)["web"].get("public_url") or "").rstrip("/")
    if not pub.startswith("https://"):
        return 400, {"ok": False, "error": "no_public"}
    today = datetime.date.today()
    ch = u.get("email_chk") if isinstance(u.get("email_chk"), dict) else {}
    n = int(ch.get("n") or 0) if ch.get("day") == today.isoformat() else 0
    if n >= CONFIRM_PER_DAY:
        return 429, {"ok": False, "error": "limit"}
    tok = secrets.token_urlsafe(24)
    until = (datetime.datetime.now() + datetime.timedelta(hours=CONFIRM_HOURS)).strftime("%Y-%m-%d %H:%M")
    err = _send(cfg, confirm_letter(cfg, u, f"{pub}/m/ok?c={tok}", until, u.get("lang") or C.lang_of(cfg)))
    u["email_chk"] = {"for": e, "h": _h(tok), "until": until, "sent": datetime.datetime.now().isoformat(timespec="minutes"),
                      "day": today.isoformat(), "n": n + 1, "err": err}
    log(cfg, f"{pid}: letter «confirm your address» ({why}) " + ("NOT sent" if err else "sent"))
    if err:
        return 502, {"ok": False, "error": "mail_fail", "why": err}
    return 200, {"ok": True, "sent_to": _mask(e)}


def confirm(cfg, tok, apply=True):
    """The link from the letter. apply=False — only look (the page with the button). → (bad|expired|ask|ok, lang, masked address)."""
    import channels as C
    if not re.match(r"^[A-Za-z0-9_\-]{20,64}$", str(tok or "")):
        return "bad", C.lang_of(cfg), ""
    h = _h(tok)
    with LOCK:
        mine = load(cfg)
        for pid, u in mine.items():
            ch = u.get("email_chk") if isinstance(u.get("email_chk"), dict) else {}
            if not (ch.get("h") and secrets.compare_digest(ch["h"], h) and str(ch.get("for") or "").lower() == str(u.get("email") or "").strip().lower()):
                continue
            lang, m = u.get("lang") or C.lang_of(cfg), _mask(u.get("email"))
            if chk_over(ch):
                return "expired", lang, m
            if not apply:
                return "ask", lang, m
            u["email_ok"], u["email_ok_for"] = datetime.datetime.now().isoformat(timespec="minutes"), str(u.get("email") or "").strip()
            u.pop("email_chk", None)
            save(cfg, mine)
            log(cfg, f"{pid}: e-mail confirmed by the link in the letter")
            return "ok", lang, m
    return "bad", C.lang_of(cfg), ""


# ---------------------------------------------------------------- the message for the person
MSG = {
    "lv": ("Sveiki, {first}! Pievienoju Jūs mūsu darba sistēmai FLOKTRON.",
           "1) Telegram: atveriet saiti un nospiediet Start — {inv}\n   (vienai personai, derīga līdz {until}; nevienam nepārsūtiet)",
           "{n}) Jūsu lapa (uzdevumi un sarakste): {page}\n   Pirmajā reizē telefons palūgs ieslēgt Face ID / pirksta nospiedumu vai kodu — tas ir normāli.",
           "Ja kaut kas neatveras, uzrakstiet man."),
    "ru": ("Здравствуйте, {first}! Подключаю вас к нашей рабочей системе FLOKTRON.",
           "1) Telegram: откройте ссылку и нажмите Start — {inv}\n   (для одного человека, действует до {until}; никому не пересылайте)",
           "{n}) Ваша страница (дела и переписка): {page}\n   В первый раз телефон попросит включить Face ID / отпечаток или код — это нормально.",
           "Если что-то не открывается — напишите мне."),
    "en": ("Hi {first}! I'm adding you to our work system FLOKTRON.",
           "1) Telegram: open the link and press Start — {inv}\n   (for one person only, valid until {until}; please don't forward it)",
           "{n}) Your page (tasks and team chat): {page}\n   The first time, your phone will ask to turn on Face ID / fingerprint or a code — that's expected.",
           "If something doesn't open, just message me."),
}


def message(cfg, pid, lang="lv"):
    import channels as C
    L = MSG.get(lang) or MSG["lv"]
    u = C.people(cfg).get(pid)
    if not u:
        return ""
    try:                               # 0.99.90: the link has run out and no phone was added with it (a person added again
        import passkey as PK           # under an old id, a card made days ago) — the message carries a fresh link at once
        if C.enabled(cfg) and u.get("key_at") and PK.Passkeys(cfg).invite_over(u):
            C.new_key(cfg, pid, topic=False)
            u = C.people(cfg).get(pid) or u
            log(cfg, f"{pid}: the link had run out with no device — a new one is made for the message")
    except Exception as e:  # noqa: BLE001 — the message is shown all the same
        log(cfg, f"{pid}: link age not checked — {str(e)[:60]}")
    m = load(cfg).get(pid) or {}
    parts = [L[0].format(first=(u.get("name") or pid).split()[0])]
    inv = bool(m.get("invite") and not m.get("worktime_who") and bot_name(cfg) and not m.get("chat_only"))
    if inv:
        import worktime
        until = worktime.invite_until_text(_inv_until(cfg, m))
        parts.append(L[1].format(inv=f"https://t.me/{bot_name(cfg)}?start={m['invite']}", until=until))
    if C.enabled(cfg):
        parts.append(L[2].format(n=2 if inv else 1, page=C.page_link(cfg, u)))
    parts.append(L[3])
    return "\n\n".join(parts)


# ---------------------------------------------------------------- add / change / invite / new link / take out
def _check(d, raw, self_pid=None):
    """→ (error, clean fields)."""
    name = _txt(d.get("name"), 60)
    if len(name) < 2:
        return "name", None
    if any(_txt((u or {}).get("name"), 60).lower() == name.lower() for k, u in raw.items() if str(k) != self_pid):
        return "same_name", None
    role = d.get("role") if d.get("role") in ROLES else "worker"
    rep = str(d.get("reports_to") or "")
    if rep and (rep not in raw or rep == self_pid):
        return "reports_to", None
    k, seen = rep, set()
    while self_pid and k and k not in seen:               # nobody reports to their own report
        if k == self_pid:
            return "circle", None
        seen.add(k)
        k = str((raw.get(k) or {}).get("reports_to") or "")
    phone = re.sub(r"[\s\-()]", "", str(d.get("phone") or ""))
    if phone and not PHONE_RX.match(phone):
        return "phone", None
    email = _txt(d.get("email"), 120)
    if email and not MAIL_RX.match(email):
        return "email", None
    tg = str(d.get("tg") or "").strip().lstrip("@")
    tg_phone = re.sub(r"[\s\-()]", "", tg)
    if tg and PHONE_RX.match(tg_phone):    # a phone number typed into the optional @username field: keep it as the phone
        phone = phone or tg_phone
        tg = ""
    if tg and not TG_RX.match(tg):
        return "tg", None
    plang = str(d.get("plang") or "").strip().lower()     # the person's own language: their messages are written in it
    if plang and plang not in MSG:
        return "plang", None
    only = d.get("chat_only") in (True, 1, "1")           # team chat only: no bot invite, no hours; a nickname is fine
    hours = bool(d.get("time")) and not only
    if hours and len(name.split()) < 2:                   # hours go to the accountant: a name and a surname
        return "full_name", None
    dh, lm = str(d.get("dog_h") or "").strip(), str(d.get("obed") if d.get("obed") is not None else "").strip()   # 1.0.8: the contract
    if dh not in DOG_H or lm not in DOG_OBED:
        return "bad", None
    dh = ("free" if dh == "free" else float(dh)) if hours and dh else ""
    lm = int(lm) if hours and lm else ""
    return None, {"name": name, "role": role, "reports_to": rep, "phone": phone, "email": email, "tg": "@" + tg if tg else "", "lang": plang,
                  "team": _txt(d.get("team"), 40), "note": _txt(d.get("note"), 80), "time": hours, "chat_only": only or "",
                  "day_hours": dh, "lunch_min": lm}


DOG_H = ("", "8", "7", "6", "4", "9", "10", "12", "free")
DOG_OBED = ("", "30", "45", "60", "0")


def _invite(cfg, u, days=None):
    import worktime
    code, until = worktime.new_invite(wt_log(cfg), u["name"])     # 0.99.89: 24 hours, `days` is not used any more
    u["invite"], u["until"] = code, until


def _boss(raw):
    return next((str(k) for k, u in raw.items() if (u or {}).get("manager") is True or (u or {}).get("role") == "boss"), "")


def has_work(cfg, pid, rec=None):
    """1.0.3: the person left a trace the company keeps — work hours or receipts. Such a person is never deleted for good,
    only switched off to the archive: the record lives on with the sites, the hours and what was paid."""
    pid = str(pid).rstrip("_")
    who = {pid, str((rec or {}).get("worktime_who") or "")} - {""}
    try:
        import worktime
        if any(str(e.get("who")) in who for e in worktime.read(worktime.events_path(cfg))):
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        import receipts
        if os.path.exists(os.path.join(receipts.home(cfg), "receipts.db")) and receipts._q(cfg, "SELECT 1 FROM rc WHERE who=? LIMIT 1", (pid,), one=True):
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


ARCHIVE_CONTACT_DAYS = 30
_ARCHIVE_CONTACTS = ("phone", "email", "tg", "note", "email_ok", "email_ok_for", "email_chk", "phone_ask", "phone_ok")


def archive_contact_days(cfg):
    """1.1.27 — team.archive_contact_days (30): how long the contacts of a switched-off person stay in the archive."""
    try:
        return max(1, int((cfg.get("team") or {}).get("archive_contact_days", ARCHIVE_CONTACT_DAYS)))
    except (TypeError, ValueError, AttributeError):
        return ARCHIVE_CONTACT_DAYS


def archive_term(cfg):
    """1.1.27: a person switched off longer ago than the term — phone, e-mail, Telegram name and note leave the archive
    record. The name, the team and the date stay: work hours and receipts are read by them. Returns the ids changed."""
    with LOCK:
        arch = archive_load(cfg)
        lim = (datetime.date.today() - datetime.timedelta(days=archive_contact_days(cfg))).isoformat()
        done = []
        for key, rec in arch.items():
            if rec.get("contacts_gone") or not rec.get("archived") or str(rec["archived"]) > lim:
                continue
            for f in _ARCHIVE_CONTACTS:
                rec.pop(f, None)
            rec["contacts_gone"] = datetime.date.today().isoformat()
            done.append(key)
        if done:
            save(cfg, load(cfg), "archive: contacts removed by term", arch)
            log(cfg, "archive: the term passed, contacts removed — " + ", ".join(done))
        return done


def _chat_forget(cfg, pid, wipe=False, private=False):
    """0.99.45: a person switched off or taken out — the team chat forgets their devices (scripts/team_chat.py forget).
    1.1.27: private — their private conversations, settings and «About me» go at once."""
    try:
        import team_chat
        team_chat.forget(cfg, pid, wipe, private)
    except Exception:  # noqa: BLE001 — the desk's step itself is done; the hourly clean-up of the chat repeats it
        pass


def _chat_ids(cfg):
    try:
        import team_chat
        return team_chat.used_ids(cfg)
    except Exception:  # noqa: BLE001
        return set()


def op(cfg, d, lang="lv"):
    """One press on the desk → (status, dict). The caller has checked host, origin and token."""
    import channels as C
    if not isinstance(d, dict):
        return 400, {"ok": False, "error": "bad"}
    o = str(d.get("op") or "")
    lang = d.get("lang") if d.get("lang") in MSG else lang
    with LOCK:
        raw, mine = _all_people(cfg), load(cfg)
        if o == "add":
            d = dict(d, reports_to=d.get("reports_to") or _boss(raw))
            err, f = _check(d, raw)
            if err:
                return 400, {"ok": False, "error": err}
            pid = make_id(f["name"], set(map(str, raw)) | set(mine) | _chat_ids(cfg))
            u = {k: v for k, v in f.items() if v not in ("", None)}
            u["time"] = f["time"]
            u["added"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            if bot_name(cfg) and not u.get("chat_only"):
                _invite(cfg, u, d.get("days") or 7)
            mine[pid] = u
            save(cfg, mine)
            log(cfg, f"{pid}: added on the desk")
            try:                                            # what was written in the shared conversations before — not «new» for them
                import team_chat
                if team_chat.enabled(cfg):
                    team_chat.fresh(cfg, pid)
            except Exception as e:  # noqa: BLE001 — the person is added all the same
                log(cfg, f"{pid}: team chat starting point not set — {str(e)[:60]}")
            lang = u.get("lang") or lang
            note = {}
            if u.get("email") and d.get("confirm", True) is not False and mail_ready(cfg):     # 0.89: «confirm your address»
                st, r = send_confirm(cfg, mine, pid, "new person")
                note = {"mail": r.get("sent_to") and "sent" or r.get("error"), "sent_to": r.get("sent_to", "")}
                save(cfg, mine)
        elif o in ("crew_join", "crew_leave"):              # 0.99.60: into a crew from the team — no new invite; out of a crew
            pid = str(d.get("id") or "")
            if pid not in raw:
                return 404, {"ok": False, "error": "no_person"}
            if pid not in mine:
                return 400, {"ok": False, "error": "in_config"}
            if (raw[pid] or {}).get("manager") is True or (raw[pid] or {}).get("role") == "boss":
                return 400, {"ok": False, "error": "boss_crew"}
            if o == "crew_join":
                name = _txt(d.get("team"), 40)
                live = {_txt((x or {}).get("team"), 40) for x in raw.values()} - {""}
                key = next((t for t in live if t.lower() == name.lower()), None)
                if not key:
                    return 404, {"ok": False, "error": "no_crew"}
                if _txt(mine[pid].get("team"), 40).lower() == key.lower():
                    return 400, {"ok": False, "error": "in_crew"}
                mine[pid]["team"] = key                      # the page link, the bot and private conversations stay as they were
            else:
                name = _txt(d.get("team"), 40) or _txt(mine[pid].get("team"), 40)
                if not name or not _node_out(mine[pid], name):           # nodes: the person keeps their other nodes
                    return 400, {"ok": False, "error": "no_crew"}
            save(cfg, mine, "into a crew" if o == "crew_join" else "out of a crew")
            log(cfg, f"{pid}: {'into a crew' if o == 'crew_join' else 'out of a crew'} on the desk")
            return 200, {"ok": True}
        elif o in ("node_add", "node_join", "node_leave", "node_pos", "node_set"):    # nodes: the manager makes up a node himself
            return _node_op(cfg, o, d, raw, mine)
        elif o in ("crew_archive", "crew_restore", "crew_purge"):     # 0.99.18: a crew (an office) to the archive and back
            name, crews = _txt(d.get("team"), 40), crews_load(cfg)
            if o == "crew_archive":
                inside = [k for k, x in raw.items() if _node_in(x, name) and not ((x or {}).get("manager") is True or (x or {}).get("role") == "boss")]
                nodes = nodes_load(cfg)
                nk = next((k for k in nodes if k.lower() == name.lower()), None)
                if name and not inside and nk:                 # a node nobody is in yet — closed straight away
                    crews[nk] = {"archived": datetime.date.today().isoformat(), "people": [], "node": nodes.pop(nk)}
                    save(cfg, mine, "node to the archive", crews=crews, nodes=nodes)
                    return 200, {"ok": True, "moved": 0}
                if name and not inside and name.lower() in _site_map(cfg):    # a site shown as a node, nobody in it: closed the same way
                    key = _site_map(cfg)[name.lower()]["team"]
                    crews[key] = {"archived": datetime.date.today().isoformat(), "people": [],
                                  "node": {"kind": "site", "head": "", "created": datetime.date.today().isoformat(), "pos": {}}}
                    save(cfg, mine, "node to the archive", crews=crews, nodes=nodes)
                    return 200, {"ok": True, "moved": 0}
                if not name or not inside:
                    return 404, {"ok": False, "error": "no_crew"}
                if any(k not in mine for k in inside):
                    return 400, {"ok": False, "error": "crew_in_config"}
                key = next((c for c in crews if c.lower() == name.lower()), nk or next(t for t in memberships(raw[inside[0]]) if t.lower() == name.lower()))
                multi = [k for k in inside if len(memberships(mine[k])) > 1]       # on other nodes too — they come back with the node
                for k in inside:
                    _node_out(mine[k], key)                  # the people stay: page, bot, private conversations and their other nodes
                crews[key] = {"archived": datetime.date.today().isoformat(), "people": sorted(set(inside) | set(crews.get(key, {}).get("people") or []))}
                if multi:
                    crews[key]["multi"] = sorted(multi)
                if nk:
                    crews[key]["node"] = nodes.pop(nk)
                save(cfg, mine, "crew to the archive", crews=crews, nodes=nodes)
                log(cfg, f"a crew went to the archive, people left without a crew: {len(inside)}")
                return 200, {"ok": True, "moved": len(inside)}
            key = next((c for c in crews if c.lower() == name.lower()), None)
            if key is None:
                return 404, {"ok": False, "error": "no_crew"}
            rec, back, nodes = crews.pop(key), 0, nodes_load(cfg)
            if o == "crew_restore":
                multi = set(rec.get("multi") or [])
                for k in rec.get("people") or []:              # whoever got another crew meanwhile stays there; whoever was on
                    if k in mine and (k in multi or not _txt(mine[k].get("team"), 40)) and _node_join(mine[k], key):   # several nodes comes back
                        back += 1
                if isinstance(rec.get("node"), dict):
                    nodes[key] = rec["node"]
            save(cfg, mine, "crew back from the archive" if o == "crew_restore" else "crew archive record deleted", crews=crews, nodes=nodes)
            log(cfg, f"a crew {'came back from the archive, people back: ' + str(back) if o == 'crew_restore' else 'was deleted from the archive'}")
            return 200, {"ok": True, "back": back}
        elif o in ("restore", "purge"):                      # 0.98: a record in the archive
            key, arch = str(d.get("id") or ""), archive_load(cfg)
            rec = arch.get(key)
            if not isinstance(rec, dict):
                return 404, {"ok": False, "error": "no_person"}
            if o == "purge":
                if has_work(cfg, key, rec):                  # 1.0.3: hours or receipts — the record stays in the archive
                    return 400, {"ok": False, "error": "has_work"}
                arch.pop(key)
                save(cfg, mine, "archive record deleted", arch)
                _chat_forget(cfg, key.rstrip("_"), wipe=True)    # 0.99.45: deleted for good — their private conversations too
                log(cfg, f"{key}: deleted from the archive")
                return 200, {"ok": True}
            name = _txt(rec.get("name"), 60)
            if any(_txt((x or {}).get("name"), 60).lower() == name.lower() for x in raw.values()):
                return 400, {"ok": False, "error": "same_name"}
            rec = {k: v for k, v in rec.items() if k not in ("archived", "contacts_gone")}
            if str(rec.get("reports_to") or "") not in {str(k) for k in raw}:
                rec["reports_to"] = _boss(raw)
            pid = key.rstrip("_")
            if not PID_RX.match(pid) or pid in mine or pid in {str(k) for k in raw}:
                pid = make_id(name, set(map(str, raw)) | set(mine) | _chat_ids(cfg))
            if bot_name(cfg):
                _invite(cfg, rec, 7)
            arch.pop(key)
            mine[pid] = rec
            save(cfg, mine, "back from the archive", arch)
            if C.enabled(cfg):
                C.new_key(cfg, pid)                          # the old page link never comes back to life
            log(cfg, f"{pid}: back from the archive")
            lang = rec.get("lang") or lang
        else:
            pid = str(d.get("id") or "")
            if pid not in raw:
                return 404, {"ok": False, "error": "no_person"}
            u = mine.get(pid)
            if o == "time_own":                              # 0.99.90: work time of a person written in config.yaml — like everyone's
                if u is not None or not isinstance(d.get("on"), bool):
                    return 400, {"ok": False, "error": "bad"}
                save(cfg, mine, "work time switched", time_own=dict(time_own_load(cfg), **{pid: d["on"]}))
                log(cfg, f"{pid}: work time {'on' if d['on'] else 'off'} (person from config.yaml)")
                return 200, {"ok": True}
            if o in ("edit", "remove", "archive", "invite") and u is None:
                return 400, {"ok": False, "error": "in_config"}
            if o == "edit":
                err, f = _check(d, raw, pid)
                if err:
                    return 400, {"ok": False, "error": err}
                new_mail = bool(f["email"]) and f["email"].lower() != str(u.get("email") or "").strip().lower()
                if f["email"].lower() != str(u.get("email_ok_for") or "").lower():
                    u.pop("email_ok", None)
                    u.pop("email_ok_for", None)
                if f["name"] != str(u.get("name") or ""):     # 0.99.90: the manager renames — the name the person wrote in «About me» gives way
                    try:
                        import about_me
                        about_me.drop_name(cfg, pid)
                    except Exception as e:  # noqa: BLE001
                        log(cfg, f"{pid}: own name not cleared — {str(e)[:60]}")
                for k, v in f.items():
                    if v in ("", None) and k != "time":
                        u.pop(k, None)
                    else:
                        u[k] = v
                out = {"ok": True}
                if new_mail and d.get("confirm", True) is not False and mail_ready(cfg):     # 0.89: a new address — a new letter
                    st, r = send_confirm(cfg, mine, pid, "address changed")
                    out.update(mail=r.get("sent_to") and "sent" or r.get("error"), sent_to=r.get("sent_to", ""))
                save(cfg, mine)
                log(cfg, f"{pid}: details changed on the desk")
                return 200, out
            if o == "confirm_mail":
                st, r = send_confirm(cfg, mine, pid)
                save(cfg, mine)
                return st, r
            if o == "confirm_phone":                      # 0.89.4: the bot asks the person to confirm the number
                st, r = send_phone_ask(cfg, mine, pid)
                save(cfg, mine)
                return st, r
            if o == "invite":
                if u.get("worktime_who") or chat_of(cfg, u):
                    return 400, {"ok": False, "error": "joined"}
                if not bot_name(cfg):
                    return 400, {"ok": False, "error": "no_bot"}
                _invite(cfg, u, d.get("days") or 7)
                save(cfg, mine)
                log(cfg, f"{pid}: new invite")
            elif o == "newkey":
                if not C.enabled(cfg):
                    return 400, {"ok": False, "error": "pages_off"}
                C.new_key(cfg, pid)
                log(cfg, f"{pid}: new page link (the old one stopped working)")
            elif o == "remove":
                if any(str((x or {}).get("reports_to") or "") == pid for k, x in raw.items() if str(k) != pid):
                    return 400, {"ok": False, "error": "has_reports"}
                if has_work(cfg, pid, u):                    # 1.0.3: hours or receipts — only «⏸ Switch off (to the archive)»
                    return 400, {"ok": False, "error": "has_work"}
                mine.pop(pid)
                save(cfg, mine)
                _unlink(cfg, u)
                _chat_forget(cfg, pid, private=True)         # 0.99.45: device keys out; 1.1.27: private conversations deleted at once
                log(cfg, f"{pid}: taken out of the team")
                return 200, {"ok": True}
            elif o == "archive":                             # 0.98: switched off, the record stays — «back from the archive» later
                if any(str((x or {}).get("reports_to") or "") == pid for k, x in raw.items() if str(k) != pid):
                    return 400, {"ok": False, "error": "has_reports"}
                arch = archive_load(cfg)
                rec = {k: v for k, v in u.items() if k not in ("invite", "until", "worktime_who", "email_chk", "phone_ask")}
                rec["archived"] = datetime.date.today().isoformat()
                key = pid
                while key in arch:
                    key += "_"
                arch[key] = rec
                mine.pop(pid)
                save(cfg, mine, "to the archive", arch)
                _unlink(cfg, u)
                _chat_forget(cfg, pid, private=True)         # 1.1.27: nothing private is kept
                log(cfg, f"{pid}: switched off, kept in the archive")
                return 200, {"ok": True}
            elif o != "message":
                return 400, {"ok": False, "error": "bad"}
    out = {"ok": True, "id": pid, "message": message(cfg, pid, lang)}
    if o == "add":
        out.update(note)
    return 200, out


def _node_op(cfg, o, d, raw, mine, by=""):
    """nodes (the caller holds LOCK): node_add {name, kind, head, people:[{id, pos}]} · node_join {name, people} ·
    node_leave {name, id} · node_pos {name, id, pos} · node_set {name, kind, head}. Only people already accepted — no new
    invite; the manager is never put on a node (sees all). The node's conversation in the team chat appears by itself."""
    name = _txt(d.get("name"), 40)
    nodes = nodes_load(cfg)
    nk = next((k for k in nodes if k.lower() == name.lower()), None)
    live = {t.lower(): t for x in raw.values() for t in memberships(x)}
    if o == "node_add":
        if len(name) < 2:
            return 400, {"ok": False, "error": "node_name"}
        if nk or name.lower() in live or name.lower() in {c.lower() for c in crews_load(cfg)}:
            return 400, {"ok": False, "error": "node_same"}
        kind = d.get("kind") if d.get("kind") in KINDS else "crew"
        nodes[name] = {"kind": kind, "head": "", "created": datetime.date.today().isoformat(), "pos": {}}
        if by:
            nodes[name]["by"] = by                       # made by a head / crew leader on their own page (/m/nodes)
        nk = name
    elif not nk:
        sm = _site_map(cfg)
        if name.lower() not in live and name.lower() not in sm:
            return 404, {"ok": False, "error": "no_crew"}
        nk = live.get(name.lower()) or sm[name.lower()]["team"]   # a crew from before nodes, or a site: the node record is made now
        nodes[nk] = {"kind": "site" if name.lower() in sm else "crew", "head": "", "created": datetime.date.today().isoformat(), "pos": {}}
    n = nodes[nk]
    n.setdefault("pos", {})
    if o in ("node_add", "node_join"):
        ppl = d.get("people") if isinstance(d.get("people"), list) else []
        added, skip = 0, []
        for x in ppl[:250]:
            pid = str((x or {}).get("id") or "")
            if pid not in raw or (raw[pid] or {}).get("manager") is True or (raw[pid] or {}).get("role") == "boss":
                continue
            if pid not in mine:
                skip.append(pid)                         # written in config.yaml — changed there
                continue
            if _node_join(mine[pid], nk):
                added += 1
            pos = _txt((x or {}).get("pos"), 30)
            if pos:
                n["pos"][pid] = pos
        head = str(d.get("head") or "") or (by if o == "node_add" else "")
        if o == "node_add" and head and _node_in(mine.get(head) or raw.get(head) or {}, nk):
            n["head"] = head
        save(cfg, mine, "node: people in", nodes=nodes)
        if o == "node_add" and n.get("kind") == "site":
            _site_new(cfg, raw, nk)
        log(cfg, f"node {'made' if o == 'node_add' else 'joined'}: +{added}" + (f", in config.yaml: {len(skip)}" if skip else ""))
        return 200, {"ok": True, "name": nk, "n": added, "skip": skip}
    pid = str(d.get("id") or "")
    if o == "node_set":
        new = _txt(d.get("new"), 40)
        if "new" in d and new != nk:                      # a new name: people, the node record and its conversation follow
            if len(new) < 2:
                return 400, {"ok": False, "error": "node_name"}
            if new.lower() != nk.lower() and (new.lower() in {k.lower() for k in nodes} or new.lower() in live
                                              or new.lower() in {c.lower() for c in crews_load(cfg)}):
                return 400, {"ok": False, "error": "node_same"}
            if any(_node_in(x, nk) for k, x in raw.items() if str(k) not in mine):
                return 400, {"ok": False, "error": "in_config"}     # someone of this node is written in config.yaml
            if nk.lower() in _site_map(cfg):
                return 400, {"ok": False, "error": "node_site"}     # the site's conversation and passport hang on this name
            for u in mine.values():
                if _node_in(u, nk):
                    ms = [new if t.lower() == nk.lower() else t for t in memberships(u)]
                    u["team"] = ms[0]
                    if ms[1:]:
                        u["also"] = ms[1:]
            nodes[new] = nodes.pop(nk)
            save(cfg, mine, "node renamed", nodes=nodes)
            try:
                import team_chat
                team_chat.rename_team(cfg, nk, new)
            except Exception as e:  # noqa: BLE001 — the name is changed; the old conversation stays in the archive
                log(cfg, f"node renamed, conversation not moved: {type(e).__name__}")
            log(cfg, "node renamed")
            nk, n = new, nodes[new]
            if "kind" not in d and "head" not in d:
                return 200, {"ok": True, "name": nk}
        if d.get("kind") in KINDS:
            n["kind"] = d["kind"]
        if "head" in d:
            h = str(d.get("head") or "")
            n["head"] = h if h and _node_in(raw.get(h) or {}, nk) else ""
        save(cfg, mine, "node changed", nodes=nodes)
        return 200, {"ok": True, "name": nk}
    if pid not in raw:
        return 404, {"ok": False, "error": "no_person"}
    if o == "node_pos":
        pos = _txt(d.get("pos"), 30)
        if pos:
            n["pos"][pid] = pos
        else:
            n["pos"].pop(pid, None)
        save(cfg, mine, "node: role", nodes=nodes)
        return 200, {"ok": True}
    if pid not in mine:                                   # node_leave
        return 400, {"ok": False, "error": "in_config"}
    if not _node_out(mine[pid], nk):
        return 400, {"ok": False, "error": "no_crew"}
    n["pos"].pop(pid, None)
    if n.get("head") == pid:
        n["head"] = ""
    save(cfg, mine, "node: person out", nodes=nodes)
    log(cfg, f"{pid}: out of a node on the desk")
    return 200, {"ok": True}


def guest_set(cfg, pid, sid, on):
    """0.87: make a person added on the desk a guest of the vehicle `sid` (on) or take them off it. → error code or "".
    Only a worker without a team and not the accountant becomes a guest; taken off the last vehicle they stay a guest."""
    pid, sid = str(pid or ""), int(sid)
    with LOCK:
        mine = load(cfg)
        u = mine.get(pid)
        if u is None:
            return "in_config" if pid in {str(k) for k in _all_people(cfg)} else "no_person"
        g = u.get("guest")
        if on:
            if not isinstance(g, list) and (u.get("team") or (u.get("role") or "worker") != "worker"):
                return "not_free"
            if any(str((x or {}).get("reports_to") or "") == pid for k, x in _all_people(cfg).items() if str(k) != pid):
                return "has_reports"
            u["guest"] = sorted(set([x for x in (g or []) if isinstance(x, int)] + [sid]))
        else:
            if not isinstance(g, list) or sid not in g:
                return "no_person"
            u["guest"] = [x for x in g if x != sid]
        save(cfg, mine)
        log(cfg, f"{pid}: {'guest of vehicle' if on else 'taken off vehicle'} {sid}")
    return ""


LEAD_OPS = ("node_add", "node_join", "node_leave", "node_pos", "node_set")


def is_lead(u):
    """A head or a crew leader (not the manager): may make nodes with their own people (/m/nodes)."""
    u = u or {}
    return u.get("manager") is not True and u.get("role") in ("head", "lead")


def below(raw, pid):
    """Everyone whose reports_to chain reaches pid — «their own people» (without pid)."""
    pid, out = str(pid), set()
    for k in raw:
        cur, seen = str(k), set()
        for _ in range(12):
            nxt = str((raw.get(cur) or {}).get("reports_to") or "")
            if not nxt or nxt in seen:
                break
            if nxt == pid:
                out.add(str(k))
                break
            seen.add(nxt)
            cur = nxt
    out.discard(pid)
    return out


def _owns(n, pid):
    return bool(pid) and (str((n or {}).get("head") or "") == pid or str((n or {}).get("by") or "") == pid)


def lead_view(cfg, pid):
    """/m/nodes: the person themselves and their own people; only the nodes they lead or made. No archive, no other contacts."""
    v = view(cfg)
    raw = _all_people(cfg)
    if not is_lead(raw.get(pid)):
        return {"ok": False, "error": "rights"}
    ok = below(raw, pid) | {pid}
    reg = nodes_load(cfg)
    own = {k.lower() for k, n in reg.items() if _owns(n, pid)}
    return {"ok": True, "lead": True, "me": pid, "people": [x for x in v["people"] if x["id"] in ok],
            "nodes": [n for n in v["nodes"] if n["name"].lower() in own], "archive": [], "crews_archive": [],
            "mail": v["mail"], "chat_on": v["chat_on"], "bot": v["bot"], "pages": v["pages"], "public": v["public"], "phone_ask": False}


def lead_op(cfg, pid, d):
    """One press on /m/nodes by a head / crew leader: only node operations, only their own people, only nodes they lead or
    made. A node they make gets them in it and as its lead. → (status, dict)."""
    if not isinstance(d, dict):
        return 400, {"ok": False, "error": "bad"}
    o = str(d.get("op") or "")
    if o not in LEAD_OPS:
        return 403, {"ok": False, "error": "rights"}
    with LOCK:
        raw, mine = _all_people(cfg), load(cfg)
        if not is_lead(raw.get(pid)):
            return 403, {"ok": False, "error": "rights"}
        ok = below(raw, pid) | {pid}
        name = _txt(d.get("name"), 40)
        if o != "node_add":
            n = next((v for k, v in nodes_load(cfg).items() if k.lower() == name.lower()), None)
            if not _owns(n, pid):
                return 403, {"ok": False, "error": "rights"}
        d = dict(d)
        if o in ("node_add", "node_join"):
            ppl = [x for x in (d.get("people") if isinstance(d.get("people"), list) else [])[:250]
                   if str((x or {}).get("id") or "") in ok]
            if o == "node_add" and not any(str((x or {}).get("id")) == pid for x in ppl):
                ppl.insert(0, {"id": pid, "pos": ""})
            d["people"] = ppl
            if str(d.get("head") or "") not in ok:
                d["head"] = ""
        elif o == "node_set":
            if "head" in d and str(d.get("head") or "") not in ok | {""}:
                return 403, {"ok": False, "error": "rights"}
        elif str(d.get("id") or "") not in ok:
            return 403, {"ok": False, "error": "rights"}
        st, r = _node_op(cfg, o, d, raw, mine, by=pid if o == "node_add" else "")
    log(cfg, f"{pid}: {o} from their own page")
    return st, r


def lead_http(cfg, pid, method, body=None):
    if method == "GET":
        r = lead_view(cfg, pid)
        return (200 if r.get("ok") else 403), r
    return lead_op(cfg, pid, body)


def http(cfg, method, body=None, lang="lv"):
    import absences as AB
    if method == "GET":
        v = view(cfg)
        if AB.enabled(cfg):                              # the first working day: written once here, read by «📒 Accounting»; a lead never gets it
            v["starts"] = {k: x["date"].isoformat() for k, x in AB.starts(cfg).items()}
        return 200, v
    day = str(body.get("start") or "") if isinstance(body, dict) and body.get("op") in ("add", "edit") and AB.enabled(cfg) else ""
    if day and not AB.start_ok(AB._day(day)):
        return 400, {"ok": False, "error": "start"}
    st, r = op(cfg, body, lang)
    if day and st == 200 and r.get("ok"):
        pid = str(r.get("id") or body.get("id") or "")
        old = AB.starts(cfg).get(pid) or {}
        if AB._day(day) != old.get("date"):
            keep = old.get("trial") if old.get("trial") and 0 <= (old["trial"] - AB._day(day)).days <= 184 else None
            err = AB.act(cfg, _boss(_all_people(cfg)) or "manager", {"op": "start", "pid": pid, "date": day, "trial": keep.isoformat() if keep else ""})
            if err:
                log(cfg, f"{pid}: the first working day was not written")
                r = dict(r, start="error")
    return st, r


# ---------------------------------------------------------------- the page bits (texts + script served as /team.js)
TX = {
    "en": dict(crew_add="➕ member", crew_pick="➕ Into the crew «{n}»", crew_pick_s="Pick from the team: the person is already connected (Telegram, e-mail) — no new invite.", crew_in="✓ {n} — already in the crew", crew_from="now: {t}", crew_new="➕ New person (with an invite)", crew_cancel="Cancel", crew_out="✖ Out of «{t}»", ask_crew_out="Take «{n}» out of the crew «{t}»? The person stays in the team, without a crew.", crew_none="Nobody with this name in the team. A new person — the button below.", crew_arch="To the archive: the crew is hidden, its people stay in the team without a crew. It can be brought back at the bottom of the list.", ask_crew="Put the crew «{n}» into the archive? Its people stay in the team without a crew; their pages, the bot and private conversations do not change. You can bring it back in «Archive of crews» at the bottom of the list.", crews_h="🗄 Archive of crews", crew_on="in the archive since {d} · people: {n}", crew_back="↩ Bring back", crew_del="✖ Delete for good", ask_crew_del="Delete the crew «{n}» from the archive for good? Its people stay in the team without a crew.", search="🔎 Search by name and surname", none_found="Nobody found. The search goes by name and surname.", g_boss="👔 Management", g_none="No team", arch="⏸ Switch off (to the archive)", ask_arch="Switch «{n}» off? The page, the team chat and the bot close at once. Their private conversations, settings and «About me» are deleted at once and cannot be brought back. The name, work messages, hours and receipts stay; phone, e-mail and note leave the record after the set term (30 days unless changed). «Back from the archive» is at the bottom of the list.", arch_h="🗄 Archive", arch_on="switched off {d}", restore="↩ Back from the archive", ask_restore="Bring «{n}» back to the team? A new personal link and a new bot invite are made.", m_restore="Back in the team. Send the person the new links:", purge="✖ Delete for good", ask_purge="Delete the record «{n}» for good? It cannot be brought back. Hours and messages in the journals stay.", where="Where they are", w_team="Team", w_convs="Team chat conversations", w_chat_off="the team chat is off for this person", w_dm="May write privately to", w_nobody="nobody", w_note="The conversation of a team follows the team: change the team below — the conversation changes.", i_chat="Team chat",
               f_confirm="Letter «confirm your address» to the e-mail", f_confirm_e="If the e-mail is new — letter «confirm your address»", send="send", nosend="do not send",
               cm="✉️ Confirm e-mail", cm2="✉️ Send the letter again", cm_sent="✉️ The letter to confirm the e-mail went to {m}",
               mst={"ok": "✅ confirmed {d}", "sent": "✉️ letter sent {d} — waiting", "expired": "⌛ the link in the letter expired", "err": "⚠ the letter did not go out", "no": "not confirmed"},
               pst={"ok": "✅ confirmed in Telegram {d}", "diff": "⚠ another number in Telegram — check it", "no": "not confirmed — press «📱 Confirm phone» or the person sends /phone to the bot", "wait": "not confirmed — after Start in Telegram", "asked": "📱 the bot asked {d} — waiting", "perr": "⚠ the request did not go out in Telegram"},
               cp="📱 Confirm phone", cp2="📱 Ask again", cp_sent="📱 The bot asked the person in Telegram to confirm the number",
               btn="👥 Team", title="👥 Team", add="➕ Add a member", new="➕ New member", save_add="Save and make an invite", save="Save",
               ask_drop="Changes are not saved. Close without saving?", draft="📝 Unsaved changes: {n} · {t}", draft_new="new person", draft_go="Continue", draft_no="Discard", unsaved="● not saved", cancel="Cancel", close="✕ Close", back="← Tasks", card="👥 Team", card_sub="· add, change, switch off",
               sub_phone="The same «Team» as on the desk, for the manager only. Contacts stay in data/team.json on the company's computer. Only the person can press Start in Telegram and turn on the sign-in protection on their phone.", lang="message language", edit="✏️ Change", msg="✉️ Message", inv="⏳ New invite",
               key="🔗 New link", rm="✖ Take out", copy="📋 Copy", copied="✅ Copied", copy_keys="Text selected — press ⌘C / Ctrl+C", saved="✅ Saved: ",
               sub="Only on this computer. Contacts stay in data/team.json. Only the person can press Start in Telegram and turn on the sign-in protection on their phone.",
               h=["Member", "Role · team", "Contacts", "Connected", ""], f_name="Name and surname *", f_role="Role", f_team="Team / department",
               f_rep="Reports to", f_phone="Phone", f_email="E-mail", f_tg="Telegram @username — optional", f_lang="Language", lang_top="— as chosen at the top —", f_note="Note (what they do)", q_kick="Questionnaire", q_new="New person", s_who="Who", s_contact="Contacts and invite", s_place="Place in the team", s_access="Access", own_h="👤 About me — the person writes it", own_title="Position", own_call="How to address", own_about="About", own_skills="Trades and skills", own_lic="Licences and permits", own_none="Not filled in yet.", own_s="The person fills this in on their phone in «👤 About me»; here it is only to read. No personal data — only work.",
               f_start="First working day (for the accountant)", f_time="Work time", f_dog="Hours a day by the contract (overtime counts from them)", f_obed="Lunch by the contract", dog_def="as for the company", dog_free="no norm — self-employed", obed_n="{n} min, taken off", obed_0="paid — not taken off",  f_only="Team chat only, without the bot", only_yes="yes — one link to the page, a nickname is fine", only_tag="team chat only", f_days="The bot invite works", no="no", yes="yes", days="{n} days",
               roles={"boss": "manager", "worker": "worker", "lead": "team lead", "head": "head", "accountant": "chief accountant", "assistant": "assistant accountant"},
               st={"linked": "🔗 joined the bot, linked", "invited": "📨 invite until {d}", "expired": "⌛ invite expired", "none": "no invite",
                   "config": "from config.yaml"},
               m_new="Done. The message for the new person — copy it and send it personally:", m_key="New link — the old one no longer works. Send it to the person:",
               m_msg="The message — copy it and send it personally to this person", sent="Nothing was sent by itself. Send it in a private chat (Telegram / SMS), not in a group.",
               ask_key="Make a new personal link for «{n}»? The old link and notifications stop working at once.",
               ask_rm="Take «{n}» out of the team? The page, the team chat and work time close at once. Messages and hours already in the log stay.",
               pages_off="Personal pages are off (config.yaml → channels.enabled: false) — the message has only the bot invite.",
               err={"start": "Check the first working day: it is not saved", "no_phone": "This person has no phone number", "not_joined": "The person has not joined the bot yet — an invite and Start first", "phone_off": "Phone confirm is off (config.yaml → telegram.phone_confirm)", "phone_ok": "The number is already confirmed", "limit_tg": "3 requests to this person today already — the next one tomorrow", "tg_fail": "The request did not go out — is the bot set up?", "no_email": "This person has no e-mail", "already": "The address is already confirmed", "no_public": "No outside address of the page (channels.web.public_url) — the link in the letter would not open", "limit": "3 letters to this person today already — the next one tomorrow", "mail_fail": "The letter did not go out — check mail.* and the address", "name": "Write the name and surname", "full_name": "With work time on, a name and a surname are needed (two words). A nickname is for «Team chat only».", "same_name": "A person with this name is already here", "reports_to": "No such person to report to",
                    "circle": "That makes a circle: this person is above them", "phone": "Phone: digits only, + allowed (7–15 digits)",
                    "email": "The e-mail does not look right", "plang": "Language: LV, RU or EN", "tg": "Telegram @username is optional — leave it empty if there is none (the invite link connects the person). Username: latin letters, digits, _ (5–32)",
                    "no_crew": "No such crew", "in_crew": "Already in this crew", "boss_crew": "The manager sees every crew anyway", "crew_in_config": "Some people of this crew are written in config.yaml — change their team there first", "in_config": "This person is written in config.yaml — change them there", "joined": "Already joined the bot — no invite needed",
                    "no_bot": "telegram.bot_username is empty in config.yaml", "has_reports": "People report to this person — give them another head first", "has_work": "This person has work hours or receipts — the record cannot be deleted, it stays in the archive",
                    "pages_off": "Personal pages are off", "no_person": "No such person", "bad": "Not saved", "net": "Not saved — is the desk running?",
                    "locked": "The sign-in has closed (the phone was idle for a while). Nothing was saved. The page now opens the sign-in again — then open «👥 Team»: your unsaved changes are kept, press «Continue»."}),
    "ru": dict(crew_add="➕ участник", crew_pick="➕ В группу «{n}»", crew_pick_s="Выберите из команды: человек уже подключён (Telegram, почта), нового приглашения не нужно.", crew_in="✓ {n} — уже в группе", crew_from="сейчас: {t}", crew_new="➕ Новый человек (с приглашением)", crew_cancel="Отмена", crew_out="✖ Из группы «{t}»", ask_crew_out="Убрать «{n}» из группы «{t}»? Человек останется в команде, без группы.", crew_none="Никого с таким именем в команде. Новый человек — кнопкой ниже.", crew_arch="В архив: группа скрывается, её люди остаются в команде без группы. Вернуть можно внизу списка.", ask_crew="Убрать группу «{n}» в архив? Её люди останутся в команде без группы; страницы, бот и личные разговоры не меняются. Вернуть можно в «Архив групп» внизу списка.", crews_h="🗄 Архив групп", crew_on="в архиве с {d} · людей: {n}", crew_back="↩ Вернуть", crew_del="✖ Удалить совсем", ask_crew_del="Удалить группу «{n}» из архива совсем? Её люди останутся в команде без группы.", search="🔎 Поиск по имени и фамилии", none_found="Никого не нашлось. Поиск идёт по имени и фамилии.", g_boss="👔 Руководство", g_none="Без группы", arch="⏸ Отключить (в архив)", ask_arch="Отключить «{n}»? Страница, «Связь» и бот закроются сразу. Личные разговоры, настройки и «О себе» этого человека стираются сразу, вернуть их нельзя. Имя, рабочая переписка, часы и чеки останутся; телефон, e-mail и заметка уйдут из записи через заданный срок (30 дней, если не менять). «Вернуть из архива» — внизу списка.", arch_h="🗄 Архив", arch_on="отключён(а) {d}", restore="↩ Вернуть из архива", ask_restore="Вернуть «{n}» в команду? Будет новая личная ссылка и новое приглашение в бот.", m_restore="Возвращён(а). Отправьте человеку новые ссылки:", purge="✖ Удалить совсем", ask_purge="Удалить запись «{n}» совсем? Вернуть будет нельзя. Часы и переписка в журналах останутся.", where="Где состоит", w_team="Группа", w_convs="Разговоры «Связи»", w_chat_off="«Связь» для этого участника выключена", w_dm="Может писать лично", w_nobody="никому", w_note="Разговор группы идёт за группой: сменили группу ниже — сменился разговор.", i_chat="«Связь»",
               f_confirm="Письмо «подтвердите адрес» на e-mail", f_confirm_e="Если e-mail новый — письмо «подтвердите адрес»", send="послать", nosend="не посылать",
               cm="✉️ Подтвердить почту", cm2="✉️ Письмо ещё раз", cm_sent="✉️ Письмо для подтверждения e-mail отправлено на {m}",
               mst={"ok": "✅ подтверждена {d}", "sent": "✉️ письмо отправлено {d} — ожидается ответ", "expired": "⌛ ссылка в письме истекла", "err": "⚠ письмо не отправлено", "no": "не подтверждена"},
               pst={"ok": "✅ подтверждён в Telegram {d}", "diff": "⚠ в Telegram другой номер — проверьте", "no": "не подтверждён — нажмите «📱 Подтвердить телефон» или человек пишет боту /phone", "wait": "не подтверждён — после Start в Telegram", "asked": "📱 бот попросил {d} — ждём", "perr": "⚠ запрос в Telegram не отправлен"},
               cp="📱 Подтвердить телефон", cp2="📱 Попросить ещё раз", cp_sent="📱 Бот попросил человека подтвердить номер в Telegram",
               btn="👥 Команда", title="👥 Команда", add="➕ Добавить участника", new="➕ Новый участник", save_add="Сохранить и сделать приглашение", save="Сохранить",
               ask_drop="Изменения не сохранены. Закрыть без сохранения?", draft="📝 Несохранённые изменения: {n} · {t}", draft_new="новый человек", draft_go="Продолжить", draft_no="Не нужно", unsaved="● не сохранено", cancel="Отмена", close="✕ Закрыть", back="← Дела", card="👥 Команда", card_sub="· добавить, изменить, отключить",
               sub_phone="Та же «Команда», что на пульте, только для управляющего. Контакты — только в data/team.json на компьютере фирмы. Без самого человека нельзя: нажать Start в Telegram и включить защиту входа на его телефоне.", lang="язык сообщения", edit="✏️ Изменить", msg="✉️ Сообщение", inv="⏳ Новое приглашение",
               key="🔗 Новая ссылка", rm="✖ Убрать", copy="📋 Копировать", copied="✅ Скопировано", copy_keys="Текст выделен — нажмите ⌘C / Ctrl+C", saved="✅ Сохранено: ",
               sub="Только на этом компьютере. Контакты — только в data/team.json. Без самого человека нельзя: нажать Start в Telegram и включить защиту входа на его телефоне.",
               h=["Участник", "Роль · бригада", "Контакты", "Подключение", ""], f_name="Имя и фамилия *", f_role="Роль", f_team="Бригада / отдел",
               f_rep="Кому подчиняется", f_phone="Телефон", f_email="E-mail", f_tg="Telegram @ник — не обязательно", f_lang="Язык", lang_top="— как выбрано вверху окна —", f_note="Заметка (что делает)", q_kick="Анкета", q_new="Новый участник", s_who="Кто", s_contact="Контакты и приглашение", s_place="Место в команде", s_access="Доступ", own_h="👤 О себе — пишет сам участник", own_title="Должность", own_call="Как обращаться", own_about="О себе", own_skills="Специальности и навыки", own_lic="Лицензии и допуски", own_none="Пока не заполнено.", own_s="Это участник заполняет сам на телефоне в «👤 О себе»; здесь только читать. Персональных данных нет — только работа.",
               f_start="Первый рабочий день (для бухгалтера)", f_time="Учёт рабочего времени", f_dog="Часов в день по договору (от них — сверхурочные)", f_obed="Обед по договору", dog_def="как в фирме", dog_free="без нормы — самозанятый", obed_n="{n} мин, вычитается", obed_0="оплачивается — не вычитается",  f_only="Только связь, без бота", only_yes="да — одна ссылка на страницу, можно никнейм", only_tag="только связь", f_days="Приглашение в бот действует", no="нет", yes="да", days="{n} дн.",
               roles={"boss": "управляющий", "worker": "работник", "lead": "бригадир", "head": "руководитель", "accountant": "главный бухгалтер", "assistant": "помощник бухгалтера"},
               st={"linked": "🔗 вошёл(ла) в бот, связано", "invited": "📨 приглашение до {d}", "expired": "⌛ приглашение истекло", "none": "без приглашения",
                   "config": "из config.yaml"},
               m_new="Готово. Сообщение для нового человека — скопируйте и отправьте лично:", m_key="Новая ссылка — старая уже не работает. Отправьте человеку:",
               m_msg="Сообщение — скопируйте и отправьте лично этому человеку", sent="Ничего не отправлено само. Отправьте в личный чат (Telegram / SMS), не в группу.",
               ask_key="Сделать новую личную ссылку для «{n}»? Старая ссылка и уведомления сразу перестанут работать.",
               ask_rm="Убрать «{n}» из команды? Страница, «Связь» и учёт времени закроются сразу. Переписка и часы в журнале останутся.",
               pages_off="Личные страницы выключены (config.yaml → channels.enabled: false) — в сообщении только приглашение в бот.",
               err={"start": "Проверьте первый рабочий день: он не сохранён", "no_phone": "У человека нет телефона", "not_joined": "Человек ещё не вошёл в бот — сначала приглашение и Start", "phone_off": "Подтверждение номера выключено (config.yaml → telegram.phone_confirm)", "phone_ok": "Номер уже подтверждён", "limit_tg": "Сегодня этому человеку уже 3 просьбы — следующая завтра", "tg_fail": "Запрос не отправлен — проверьте настройки бота", "no_email": "У человека нет e-mail", "already": "Адрес уже подтверждён", "no_public": "Нет адреса страницы снаружи (channels.web.public_url) — ссылку из письма не открыть", "limit": "Сегодня этому человеку уже 3 письма — следующее завтра", "mail_fail": "Письмо не отправлено — проверьте mail.* и адрес", "name": "Нужно имя и фамилия", "full_name": "С учётом рабочего времени нужны имя и фамилия (два слова). Никнейм — только для «Только связь, без бота».", "same_name": "Человек с таким именем уже есть", "reports_to": "Нет такого руководителя",
                    "circle": "Получается круг: этот руководитель подчиняется ему(ей)", "phone": "Телефон: только цифры, можно с + (7–15 цифр)",
                    "email": "E-mail выглядит неверно", "plang": "Язык: LV, RU или EN", "tg": "Telegram @ник не обязателен — если ника нет, оставьте поле пустым (связь идёт по ссылке-приглашению). Ник: латиница, цифры, _ (5–32 знака)",
                    "no_crew": "Нет такой группы", "in_crew": "Уже в этой группе", "boss_crew": "Управляющий и так видит все группы", "crew_in_config": "Часть людей этой группы записана в config.yaml — сначала смените им группу там", "in_config": "Этот человек записан в config.yaml — меняется там", "joined": "Уже вошёл(ла) в бот — приглашение не нужно",
                    "no_bot": "В config.yaml пустой telegram.bot_username", "has_work": "У человека есть часы или чеки — запись удалить нельзя, она остаётся в архиве", "has_reports": "Ему(ей) подчиняются люди — сначала смените им руководителя",
                    "pages_off": "Личные страницы выключены", "no_person": "Нет такого человека", "bad": "Не сохранилось", "net": "Не сохранилось — пульт запущен?",
                    "locked": "Вход закрылся (телефоном какое-то время не пользовались). Ничего не сохранено. Страница сейчас снова откроет вход — потом откройте «👥 Команда»: несохранённое сохранено, нажмите «Продолжить»."}),
    "lv": dict(crew_add="➕ dalībnieks", crew_pick="➕ Grupā «{n}»", crew_pick_s="Izvēlieties no komandas: cilvēks jau ir pieslēgts (Telegram, e-pasts), jauns ielūgums nav vajadzīgs.", crew_in="✓ {n} — jau grupā", crew_from="tagad: {t}", crew_new="➕ Jauns cilvēks (ar ielūgumu)", crew_cancel="Atcelt", crew_out="✖ No grupas «{t}»", ask_crew_out="Izņemt «{n}» no grupas «{t}»? Cilvēks paliek komandā, bez grupas.", crew_none="Komandā nav neviena ar šādu vārdu. Jauns cilvēks — ar pogu zemāk.", crew_arch="Uz arhīvu: grupa tiek paslēpta, tās cilvēki paliek komandā bez grupas. Atgriezt var saraksta apakšā.", ask_crew="Pārvietot grupu «{n}» uz arhīvu? Tās cilvēki paliek komandā bez grupas; lapas, bots un privātās sarunas nemainās. Atgriezt var sadaļā «Grupu arhīvs» saraksta apakšā.", crews_h="🗄 Grupu arhīvs", crew_on="arhīvā kopš {d} · cilvēki: {n}", crew_back="↩ Atgriezt", crew_del="✖ Dzēst pavisam", ask_crew_del="Dzēst grupu «{n}» no arhīva pavisam? Tās cilvēki paliek komandā bez grupas.", search="🔎 Meklēt pēc vārda un uzvārda", none_found="Neviens nav atrasts. Meklēšana notiek pēc vārda un uzvārda.", g_boss="👔 Vadība", g_none="Bez grupas", arch="⏸ Atslēgt (uz arhīvu)", ask_arch="Atslēgt «{n}»? Lapa, sarakste un bots aizvērsies uzreiz. Šīs personas privātās sarunas, iestatījumi un «Par mani» tiek dzēsti uzreiz, tos atjaunot nevar. Vārds, darba sarakste, stundas un čeki paliks; tālrunis, e-pasts un piezīme no ieraksta pazudīs pēc noteiktā termiņa (30 dienas, ja nav mainīts). «Atgriezt no arhīva» — saraksta apakšā.", arch_h="🗄 Arhīvs", arch_on="atslēgts(-a) {d}", restore="↩ Atgriezt no arhīva", ask_restore="Atgriezt «{n}» komandā? Tiks izveidota jauna personīgā saite un jauns ielūgums botā.", m_restore="Atgriezts(-a). Nosūtiet cilvēkam jaunās saites:", purge="✖ Dzēst pavisam", ask_purge="Dzēst ierakstu «{n}» pavisam? Atgriezt nevarēs. Stundas un ziņas žurnālos paliks.", where="Kur ir", w_team="Grupa", w_convs="Sarakstes sarunas", w_chat_off="sarakste šim dalībniekam ir izslēgta", w_dm="Var rakstīt personīgi", w_nobody="nevienam", w_note="Grupas saruna seko grupai: nomainiet grupu zemāk — mainās saruna.", i_chat="Sarakste",
               f_confirm="Vēstule «apstipriniet adresi» uz e-pastu", f_confirm_e="Ja e-pasts jauns — vēstule «apstipriniet adresi»", send="sūtīt", nosend="nesūtīt",
               cm="✉️ Apstiprināt e-pastu", cm2="✉️ Vēstule vēlreiz", cm_sent="✉️ Vēstule e-pasta apstiprināšanai nosūtīta uz {m}",
               mst={"ok": "✅ apstiprināts {d}", "sent": "✉️ vēstule nosūtīta {d} — gaidām", "expired": "⌛ saite vēstulē beigusies", "err": "⚠ vēstule netika nosūtīta", "no": "nav apstiprināts"},
               pst={"ok": "✅ apstiprināts Telegram {d}", "diff": "⚠ Telegram cits numurs — pārbaudiet", "no": "nav apstiprināts — nospiediet «📱 Apstiprināt tālruni» vai cilvēks raksta botam /phone", "wait": "nav apstiprināts — pēc Start Telegram", "asked": "📱 bots palūdza {d} — gaidām", "perr": "⚠ lūgums Telegram netika nosūtīts"},
               cp="📱 Apstiprināt tālruni", cp2="📱 Palūgt vēlreiz", cp_sent="📱 Bots palūdza cilvēkam apstiprināt numuru Telegram",
               btn="👥 Komanda", title="👥 Komanda", add="➕ Pievienot dalībnieku", new="➕ Jauns dalībnieks", save_add="Saglabāt un izveidot ielūgumu", save="Saglabāt",
               ask_drop="Izmaiņas nav saglabātas. Aizvērt bez saglabāšanas?", draft="📝 Nesaglabātas izmaiņas: {n} · {t}", draft_new="jauns cilvēks", draft_go="Turpināt", draft_no="Nevajag", unsaved="● nav saglabāts", cancel="Atcelt", close="✕ Aizvērt", back="← Uzdevumi", card="👥 Komanda", card_sub="· pievienot, labot, atslēgt",
               sub_phone="Tā pati «Komanda», kas uz pults, tikai vadītājam. Kontakti — tikai data/team.json uzņēmuma datorā. Tikai pats cilvēks var nospiest Start Telegram un ieslēgt pieteikšanās aizsardzību savā telefonā.", lang="ziņas valoda", edit="✏️ Labot", msg="✉️ Ziņa", inv="⏳ Jauns ielūgums",
               key="🔗 Jauna saite", rm="✖ Izņemt", copy="📋 Kopēt", copied="✅ Nokopēts", copy_keys="Teksts iezīmēts — nospiediet ⌘C / Ctrl+C", saved="✅ Saglabāts: ",
               sub="Tikai šajā datorā. Kontakti — tikai data/team.json. Tikai pats cilvēks var nospiest Start Telegram un ieslēgt pieteikšanās aizsardzību savā telefonā.",
               h=["Dalībnieks", "Loma · brigāde", "Kontakti", "Pieslēgums", ""], f_name="Vārds un uzvārds *", f_role="Loma", f_team="Brigāde / nodaļa",
               f_rep="Kam pakļauts", f_phone="Telefons", f_email="E-pasts", f_tg="Telegram @lietotājvārds — nav obligāts", f_lang="Valoda", lang_top="— kā izvēlēts augšā —", f_note="Piezīme (ko dara)", q_kick="Anketa", q_new="Jauns dalībnieks", s_who="Kas", s_contact="Kontakti un ielūgums", s_place="Vieta komandā", s_access="Piekļuve", own_h="👤 Par mani — raksta pats dalībnieks", own_title="Amats", own_call="Kā uzrunāt", own_about="Par sevi", own_skills="Specialitātes un prasmes", own_lic="Licences un atļaujas", own_none="Vēl nav aizpildīts.", own_s="To dalībnieks aizpilda pats savā telefonā sadaļā «👤 Par mani»; šeit tikai lasīt. Personas datu nav — tikai darbs.",
               f_start="Pirmā darba diena (grāmatvedim)", f_time="Darba laika uzskaite", f_dog="Stundas dienā pēc līguma (no tām — virsstundas)", f_obed="Pusdienas pēc līguma", dog_def="kā uzņēmumā", dog_free="bez normas — pašnodarbinātais", obed_n="{n} min, atskaita", obed_0="apmaksātas — neatskaita",  f_only="Tikai saziņa, bez bota", only_yes="jā — viena saite uz lapu, var segvārdu", only_tag="tikai saziņa", f_days="Ielūgums botā derīgs", no="nē", yes="jā", days="{n} d.",
               roles={"boss": "vadītājs", "worker": "darbinieks", "lead": "brigadieris", "head": "vadītājs (nodaļa)", "accountant": "galvenais grāmatvedis", "assistant": "grāmatveža palīgs"},
               st={"linked": "🔗 pievienojies botam, sasaistīts", "invited": "📨 ielūgums līdz {d}", "expired": "⌛ ielūgums beidzies", "none": "bez ielūguma",
                   "config": "no config.yaml"},
               m_new="Gatavs. Ziņa jaunajam cilvēkam — nokopējiet un nosūtiet personīgi:", m_key="Jauna saite — vecā vairs nedarbojas. Nosūtiet cilvēkam:",
               m_msg="Ziņa — nokopējiet un nosūtiet personīgi šim cilvēkam", sent="Nekas netika nosūtīts pats. Sūtiet privātā čatā (Telegram / SMS), ne grupā.",
               ask_key="Izveidot jaunu personīgo saiti «{n}»? Vecā saite un paziņojumi uzreiz pārstās darboties.",
               ask_rm="Izņemt «{n}» no komandas? Lapa, sarakste un darba laiks aizvērsies uzreiz. Ziņas un stundas žurnālā paliks.",
               pages_off="Personīgās lapas izslēgtas (config.yaml → channels.enabled: false) — ziņā ir tikai ielūgums botā.",
               err={"start": "Pārbaudiet pirmo darba dienu: tā nav saglabāta", "no_phone": "Cilvēkam nav tālruņa", "not_joined": "Cilvēks vēl nav pievienojies botam — vispirms ielūgums un Start", "phone_off": "Numura apstiprināšana izslēgta (config.yaml → telegram.phone_confirm)", "phone_ok": "Numurs jau apstiprināts", "limit_tg": "Šodien šim cilvēkam jau 3 lūgumi — nākamais rīt", "tg_fail": "Lūgums netika nosūtīts — vai bots ir iestatīts?", "no_email": "Cilvēkam nav e-pasta", "already": "Adrese jau apstiprināta", "no_public": "Nav lapas ārējās adreses (channels.web.public_url) — saite vēstulē neatvērsies", "limit": "Šodien šim cilvēkam jau 3 vēstules — nākamā rīt", "mail_fail": "Vēstule netika nosūtīta — pārbaudiet mail.* un adresi", "name": "Ierakstiet vārdu un uzvārdu", "full_name": "Ar darba laika uzskaiti vajag vārdu un uzvārdu (divi vārdi). Segvārds — tikai «Tikai saziņa, bez bota».", "same_name": "Cilvēks ar šādu vārdu jau ir", "reports_to": "Nav tāda vadītāja",
                    "circle": "Sanāk aplis: šis vadītājs ir pakļauts viņam", "phone": "Telefons: tikai cipari, var ar + (7–15 cipari)",
                    "email": "E-pasts izskatās nepareizs", "plang": "Valoda: LV, RU vai EN", "tg": "Telegram @lietotājvārds nav obligāts — ja tāda nav, atstājiet tukšu (saista uzaicinājuma saite). Vārds: latīņu burti, cipari, _ (5–32)",
                    "no_crew": "Šādas grupas nav", "in_crew": "Jau šajā grupā", "boss_crew": "Vadītājs tāpat redz visas grupas", "crew_in_config": "Daļa šīs grupas cilvēku ir config.yaml — vispirms nomainiet grupu tur", "in_config": "Šis cilvēks ir config.yaml — labo tur", "joined": "Jau pievienojies botam — ielūgums nav vajadzīgs",
                    "no_bot": "config.yaml tukšs telegram.bot_username", "has_work": "Cilvēkam ir darba stundas vai čeki — ierakstu dzēst nevar, tas paliek arhīvā", "has_reports": "Viņam ir pakļauti cilvēki — vispirms nomainiet viņiem vadītāju",
                    "pages_off": "Personīgās lapas izslēgtas", "no_person": "Nav tāda cilvēka", "bad": "Nesaglabājās", "net": "Nesaglabājās — vai pults darbojas?",
                    "locked": "Ieeja aizvērās (telefons kādu laiku netika lietots). Nekas nav saglabāts. Lapa tagad atkal atvērs ieeju — pēc tam atveriet «👥 Komanda»: nesaglabātais ir paturēts, nospiediet «Turpināt»."}),
}


# nodes (0.99.90): texts of the «🧩 Nodes» tab
ND = {
"ru": {
"t_on": "⏱ Включить учёт времени", "t_off": "⏱ Выключить учёт времени",
"tab_nodes": "🧩 Узлы",
"tab_people": "👤 Люди",
"search": "🔎 Узел или человек",
"new_node": "Новый узел",
"ppl": "{n} чел.",
"head_is": "Старший",
"head_w": "старший",
"no_head": "— старший не выбран —",
"free": "Ещё ни на одном узле",
"free_ok": "это нормально, подключить можно в любой момент",
"closed": "Закрытые узлы",
"empty": "Пока никого.",
"chat_note": "Общий разговор узла в «Связи» создаётся сам. Участник может сам выйти из узла кнопкой «🚪 Выйти» в этом разговоре.",
"connect": "Подключить людей",
"connect_s": "Только из уже принятых: Telegram и контакты у них есть, нового приглашения не нужно. Роль — как в анкете или своя для этого узла.",
"connect_go": "Подключить",
"mark": "Отметьте людей",
"edit": "Изменить",
"close_node": "Закрыть узел",
"ask_close": "Закрыть узел «{n}»? Люди остаются в команде и в своих других узлах; переписка не стирается. Вернуть можно внизу, в «Закрытые узлы».",
"kind": "Тип",
"head_q": "Старший (отвечает за узел)", "head_s": "Старший выбирается из людей этого узла. Нужного человека нет в списке — сначала «＋ Подключить людей».", "rename": "Название", "rename_go": "Сохранить название", "renamed": "название изменено",
"people_pos": "Люди на узле · роль",
"out": "Отключить",
"ask_out": "Отключить «{p}» от узла «{n}»? Из команды человек не уходит, другие его узлы остаются.",
"out_done": "отключён(а) от «{n}»",
"back": "Назад",
"where": "Где работает",
"no_node": "не на узле",
"person": "Участник",
"nobody": "Никого не нашлось. Новый человек — вкладка «👤 Люди» → «➕ Добавить участника».",
"find": "🔎 Найти среди принятых",
"as_form": "как в анкете",
"step": "шаг {n} из 3",
"what": "Что создаём",
"name": "Название",
"name_ph": "Название, например «Brīvības 12»",
"next": "Дальше",
"pick_kind": "Выберите тип",
"need_name": "Нужно название",
"who": "Кого подключаем и на какой роли",
"who_s": "Только принятые люди. Можно пропустить и подключить позже.",
"check": "Проверьте",
"create": "Создать узел",
"made": "Узел «{n}» создан",
"kinds": {
"office": "Офис",
"site": "Объект",
"crew": "Бригада",
"dept": "Отдел"
},
"kd": {
"office": "люди одного офиса",
"site": "стройка, адрес; паспорт — в «Объектах»",
"crew": "бригада, которая ездит по объектам",
"dept": "бухгалтерия, продажи, склад…"
},
"pos": [
"старший",
"бригадир",
"мастер",
"работник",
"подсобник",
"руководитель",
"бухгалтер"
]
},
"en": {
"t_on": "⏱ Switch work time on", "t_off": "⏱ Switch work time off",
"tab_nodes": "🧩 Nodes",
"tab_people": "👤 People",
"search": "🔎 Node or person",
"new_node": "New node",
"ppl": "{n} people",
"head_is": "Lead",
"head_w": "lead",
"no_head": "— no lead chosen —",
"free": "Not on any node yet",
"free_ok": "that is fine, they can be connected at any time",
"closed": "Closed nodes",
"empty": "Nobody yet.",
"chat_note": "The node's shared conversation in the team chat appears by itself. A member can leave the node with «🚪 Leave» in that conversation.",
"connect": "Connect people",
"connect_s": "Only people already accepted: Telegram and contacts are there, no new invite is needed. Role — as in their form or their own on this node.",
"connect_go": "Connect",
"mark": "Tick the people",
"edit": "Change",
"close_node": "Close the node",
"ask_close": "Close the node «{n}»? The people stay in the team and on their other nodes; messages are not erased. It can be brought back at the bottom, in «Closed nodes».",
"kind": "Type",
"head_q": "Lead (answers for the node)", "head_s": "The lead is picked from the people of this node. If the person is not in the list — «＋ Add people» first.", "rename": "Name", "rename_go": "Save the name", "renamed": "the name is changed",
"people_pos": "People on the node · role",
"out": "Take off",
"ask_out": "Take «{p}» off the node «{n}»? The person stays in the team, their other nodes stay.",
"out_done": "taken off «{n}»",
"back": "Back",
"where": "Works at",
"no_node": "not on a node",
"person": "Member",
"nobody": "Nobody found. A new person — the «👤 People» tab → «➕ Add a member».",
"find": "🔎 Find among the accepted",
"as_form": "as in the form",
"step": "step {n} of 3",
"what": "What we make",
"name": "Name",
"name_ph": "A name, e.g. «Brīvības 12»",
"next": "Next",
"pick_kind": "Choose the type",
"need_name": "A name is needed",
"who": "Who joins and in what role",
"who_s": "Only accepted people. You can skip this and connect them later.",
"check": "Check",
"create": "Make the node",
"made": "Node «{n}» made",
"kinds": {
"office": "Office",
"site": "Site",
"crew": "Crew",
"dept": "Department"
},
"kd": {
"office": "people of one office",
"site": "a building site, an address; the passport is in «Sites»",
"crew": "a crew that goes from site to site",
"dept": "accounting, sales, warehouse…"
},
"pos": [
"lead",
"foreman",
"master",
"worker",
"helper",
"head",
"accountant"
]
},
"lv": {
"t_on": "⏱ Ieslēgt darba laika uzskaiti", "t_off": "⏱ Izslēgt darba laika uzskaiti",
"tab_nodes": "🧩 Mezgli",
"tab_people": "👤 Cilvēki",
"search": "🔎 Mezgls vai cilvēks",
"new_node": "Jauns mezgls",
"ppl": "{n} cilv.",
"head_is": "Vecākais",
"head_w": "vecākais",
"no_head": "— vecākais nav izvēlēts —",
"free": "Vēl nav nevienā mezglā",
"free_ok": "tas ir normāli, pieslēgt var jebkurā brīdī",
"closed": "Slēgtie mezgli",
"empty": "Pagaidām neviena.",
"chat_note": "Mezgla kopīgā saruna saziņā rodas pati. Dalībnieks var pats iziet no mezgla ar «🚪 Iziet» šajā sarunā.",
"connect": "Pieslēgt cilvēkus",
"connect_s": "Tikai jau pieņemtie: Telegram un kontakti viņiem ir, jauns ielūgums nav vajadzīgs. Loma — kā anketā vai sava šim mezglam.",
"connect_go": "Pieslēgt",
"mark": "Atzīmējiet cilvēkus",
"edit": "Labot",
"close_node": "Slēgt mezglu",
"ask_close": "Slēgt mezglu «{n}»? Cilvēki paliek komandā un savos citos mezglos; sarakste netiek dzēsta. Atgriezt var apakšā, «Slēgtie mezgli».",
"kind": "Veids",
"head_q": "Vecākais (atbild par mezglu)", "head_s": "Vecāko izvēlas no šī mezgla cilvēkiem. Ja cilvēka sarakstā nav — vispirms «＋ Pievienot cilvēkus».", "rename": "Nosaukums", "rename_go": "Saglabāt nosaukumu", "renamed": "nosaukums mainīts",
"people_pos": "Cilvēki mezglā · loma",
"out": "Atslēgt",
"ask_out": "Atslēgt «{p}» no mezgla «{n}»? Cilvēks paliek komandā, citi viņa mezgli paliek.",
"out_done": "atslēgts(-a) no «{n}»",
"back": "Atpakaļ",
"where": "Kur strādā",
"no_node": "nav mezglā",
"person": "Dalībnieks",
"nobody": "Neviens nav atrasts. Jauns cilvēks — cilne «👤 Cilvēki» → «➕ Pievienot dalībnieku».",
"find": "🔎 Meklēt starp pieņemtajiem",
"as_form": "kā anketā",
"step": "solis {n} no 3",
"what": "Ko veidojam",
"name": "Nosaukums",
"name_ph": "Nosaukums, piemēram «Brīvības 12»",
"next": "Tālāk",
"pick_kind": "Izvēlieties veidu",
"need_name": "Vajag nosaukumu",
"who": "Kurus pieslēdzam un kādā lomā",
"who_s": "Tikai pieņemtie cilvēki. Var izlaist un pieslēgt vēlāk.",
"check": "Pārbaudiet",
"create": "Izveidot mezglu",
"made": "Mezgls «{n}» izveidots",
"kinds": {
"office": "Birojs",
"site": "Objekts",
"crew": "Brigāde",
"dept": "Nodaļa"
},
"kd": {
"office": "viena biroja cilvēki",
"site": "būvobjekts, adrese; pase — «Objektos»",
"crew": "brigāde, kas brauc pa objektiem",
"dept": "grāmatvedība, pārdošana, noliktava…"
},
"pos": [
"vecākais",
"brigadieris",
"meistars",
"darbinieks",
"palīgs",
"vadītājs",
"grāmatvedis"
]
}
}
ND_ERR = {"ru": {"node_name": "Нужно название (от 2 знаков)", "node_same": "Узел или группа с таким названием уже есть", "node_site": "У этого узла есть паспорт объекта: переписка и паспорт привязаны к названию, переименовать нельзя", "no_mail": "Почта на этой установке не подключена — письмо не отправить. Телефон подтверждается через Telegram."}, "en": {"node_name": "A name is needed (2 characters or more)", "node_same": "A node or crew with this name already exists", "node_site": "This node has a site passport: the conversation and the passport are tied to the name, so it cannot be renamed", "no_mail": "Mail is not set up on this installation — no letter can go. The phone is confirmed through Telegram."}, "lv": {"node_name": "Vajag nosaukumu (no 2 zīmēm)", "node_same": "Mezgls vai grupa ar šādu nosaukumu jau ir", "node_site": "Šim mezglam ir objekta pase: sarakste un pase ir piesaistītas nosaukumam, pārdēvēt nevar", "no_mail": "Pasts šajā instalācijā nav pieslēgts — vēstuli nosūtīt nevar. Tālrunis tiek apstiprināts caur Telegram."}}
ND_MST = {"ru": "почта на этой установке не подключена", "en": "mail is not set up on this installation", "lv": "pasts šajā instalācijā nav pieslēgts"}
ND["ru"].update(pasp="Паспорт объекта", pasp_m="📌 паспорт", conv_w="разговор")
ND["en"].update(pasp="Site passport", pasp_m="📌 passport", conv_w="conversation")
ND["lv"].update(pasp="Objekta pase", pasp_m="📌 pase", conv_w="saruna")
ND["ru"].update(done="Готово", done_s="Скопируйте сообщение и отправьте человеку лично. Окно закрывается кнопкой «Готово» — потом можно работать дальше.")
ND["en"].update(done="Done", done_s="Copy the message and send it to the person personally. «Done» closes the window — then you can go on.")
ND["lv"].update(done="Gatavs", done_s="Nokopējiet ziņu un nosūtiet cilvēkam personīgi. Logs aizveras ar «Gatavs» — pēc tam var strādāt tālāk.")
ND["ru"].update(lead_title="🧩 Мои группы", lead_sub="Здесь вы сами создаёте группы и объекты со своими людьми (кто у вас в подчинении) и меняете их состав. Без новых приглашений; общий чат группы появляется сам. Остальное — у управляющего.")
ND["en"].update(lead_title="🧩 My groups", lead_sub="Here you make groups and sites with your own people (those who report to you) and change who is in them. No new invites; the group's shared chat appears by itself. Everything else is with the manager.")
ND["lv"].update(lead_title="🧩 Manas grupas", lead_sub="Šeit jūs paši veidojat grupas un objektus ar saviem cilvēkiem (kas jums pakļauti) un maināt to sastāvu. Bez jauniem ielūgumiem; grupas kopējais čats parādās pats. Pārējais — pie vadītāja.")
ND["ru"].update(book="в команде записан как", me_link="👤 О себе", me_s="ваша карточка: как к вам обращаться, должность, контакты — это видят другие")
ND["en"].update(book="added to the team as", me_link="👤 About me", me_s="your own card: how to address you, position, contacts — the others see it")
ND["lv"].update(book="komandā ierakstīts kā", me_link="👤 Par mani", me_s="jūsu kartīte: kā jūs uzrunāt, amats, kontakti — to redz citi")
ND_ERR["ru"]["rights"] = "Это может только управляющий или тот, кто ведёт эту группу"
ND_ERR["en"]["rights"] = "Only the manager or the one who leads this group can do this"
ND_ERR["lv"]["rights"] = "To var tikai vadītājs vai tas, kurš vada šo grupu"
for _l, _t in TX.items():
    _t["nd"] = ND.get(_l) or ND["en"]
    _t["err"].update(ND_ERR.get(_l) or ND_ERR["en"])
    _t["mst"]["off"] = ND_MST.get(_l) or ND_MST["en"]

def page_bits(lang="en"):
    c = json.dumps(TX.get(lang, TX["en"]), ensure_ascii=False).replace("<", "\\u003c")
    return f'<script id="team-tx" type="application/json">{c}</script>'


JS = r"""(function(){var RELOG=false,W=window.__team||{},b=document.body,tok=W.tok||b.getAttribute('data-desk')||b.getAttribute('data-t'),top=document.querySelector('header .top'),upd=document.querySelector('header .upd');
if(!tok||(!top&&!W.page))return;var X={};try{X=JSON.parse(document.getElementById('team-tx').textContent)}catch(e){return}
var HDR=W.hdr||window.__teamHdr||'X-Floktron-Desk',URL_=W.url||'/team',LANG=(document.documentElement.lang==='ru'||document.documentElement.lang==='en')?document.documentElement.lang:'lv',D0=null,LANGT=false,Q='',QV='',ARCH=false,COL={};
try{COL=JSON.parse(localStorage.getItem('floktron-team-col')||'{}')||{}}catch(e){}
var TR={'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'e','ж':'zh','з':'z','и':'i','й':'j','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r','с':'s','т':'t','у':'u','ф':'f','х':'h','ц':'c','ч':'ch','ш':'sh','щ':'sch','ъ':'','ы':'y','ь':'','э':'e','ю':'ju','я':'ja'};
function norm(s){s=String(s||'').toLowerCase();var o='';for(var i=0;i<s.length;i++){var ch=s.charAt(i);o+=(TR[ch]!=null?TR[ch]:ch)}try{o=o.normalize('NFD').replace(/[\u0300-\u036f]/g,'')}catch(e){}return o.replace(/[^a-z0-9]+/g,' ').replace(/^ +| +$/g,'')}
function nk(s){return norm(s).replace(/[jyw]/g,function(c){return c==='w'?'v':'i'}).replace(/([a-z])\1+/g,'$1')}/* 0.99.60: Олег = Olegs, Василий = Vasiliy */
function nw(s){return nk(s).split(' ').filter(Boolean).map(function(w){return w.length>3?w.replace(/s$/,''):w})}
function nm(name,q){var A=nw(name),B=nw(q);return !B.length||B.every(function(b){return A.some(function(a){return a.indexOf(b)===0})})}
function hit(p){return!Q||nm(p.name,QV)}
function el(n,a,t){var e=document.createElement(n);if(a)for(var k in a)e.setAttribute(k,a[k]);if(t!=null)e.textContent=t;return e}
function api(m,d){var h={'Content-Type':'application/json'};h[HDR]=tok;return fetch(URL_,{method:m,headers:h,body:d?JSON.stringify(d):undefined}).then(function(r){return r.json().catch(function(){return{}}).then(function(j){if(r.status===403&&j.error==='locked'&&W.page){RELOG=true;alert((X.err||{}).locked||'');location.reload();return new Promise(function(){})}if(!r.ok||!j.ok)throw new Error((X.err||{})[j.error]||(X.err||{}).bad||'error');return j})},function(){throw new Error((X.err||{}).net||'error')})}
var btn=el('button',{type:'button','class':'tm-btn'},X.btn);if(W.page){}else if(upd){top.insertBefore(btn,upd)}else top.appendChild(btn);
var ov=el('div',{'class':'tm-ov'}),bx=el('div',{'class':'tm-bx'});ov.appendChild(bx);document.body.appendChild(ov);
var DK='floktron-team-draft',DIRTY=null;function dget(){try{var j=JSON.parse(localStorage.getItem(DK)||'null');if(j&&j.v&&Date.now()-j.t<864e5)return j;if(j)localStorage.removeItem(DK)}catch(e){}return null}
function dset(j){try{if(j)localStorage.setItem(DK,JSON.stringify(j));else localStorage.removeItem(DK)}catch(e){}}
function drop(){if(DIRTY&&DIRTY()){if(!confirm(X.ask_drop))return false;dset(null)}DIRTY=null;return true}
window.addEventListener('beforeunload',function(e){if(!RELOG&&DIRTY&&DIRTY()){e.preventDefault();e.returnValue=X.ask_drop;return X.ask_drop}});
function shut(){if(!drop())return;if(W.page){location.href=W.back||'/m'}else ov.style.display='none'}if(W.page)ov.className+=' tm-pg';
ov.addEventListener('click',function(e){if(e.target===ov&&!W.page)shut()});document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!W.page)shut()});
function msgBox(text,title){var w=el('div',{'class':'tm-msg'});w.appendChild(el('div',{'class':'tm-b'},title||X.m_msg));var ta=el('textarea',{rows:'9'});ta.value=text;w.appendChild(ta);
 var c=el('button',{type:'button','class':'tm-k p'},X.copy);c.onclick=function(){ta.focus();ta.select();var ok=false;try{ok=document.execCommand('copy')}catch(e){}if(ok){c.textContent=X.copied;return}(navigator.clipboard?navigator.clipboard.writeText(ta.value):Promise.reject()).then(function(){c.textContent=X.copied},function(){ta.focus();ta.select();c.textContent=X.copy_keys})};
 w.appendChild(c);w.appendChild(el('div',{'class':'tm-s'},X.sent));return w}
function stw(p){var s=(X.st||{})[p.status]||'';return s.replace('{d}',p.until_txt||(p.until||'').split('-').reverse().slice(0,2).join('.'))}
function render(d,extra){D0=d;bx.textContent='';var h=el('div',{'class':'tm-h'});h.appendChild(el('h2',null,W.lead?N.lead_title:X.title));
 var lg=el('select',{title:X.lang});[['lv','LV'],['ru','RU'],['en','EN']].forEach(function(x){var o=el('option',{value:x[0]},x[1]);if(x[0]===LANG)o.selected=true;lg.appendChild(o)});lg.onchange=function(){LANG=lg.value;LANGT=true};
 h.appendChild(el('span',{'class':'tm-s'},X.lang));h.appendChild(lg);var x=el('button',{type:'button','class':'tm-k'},W.page?X.back:X.close);x.onclick=shut;if(!W.page)h.appendChild(x);/* the phone page has its own «← Back» on top */bx.appendChild(h);
 bx.appendChild(el('p',{'class':'tm-s'},W.lead?N.lead_sub:(W.page?X.sub_phone:X.sub)));if(W.page){var me=el('p',{'class':'tm-s'}),ma=el('a',{href:'/m/me'},N.me_link);me.appendChild(ma);me.appendChild(document.createTextNode(' — '+N.me_s));bx.appendChild(me)}if(!d.pages)bx.appendChild(el('p',{'class':'tm-s tm-w'},X.pages_off));if(extra){bx.appendChild(extra);setTimeout(function(){try{extra.scrollIntoView({block:'start',behavior:'smooth'})}catch(e){extra.scrollIntoView()}var ta=extra.querySelector('textarea');if(ta){ta.focus();ta.select()}},60)}
 if(!W.lead)bx.appendChild(seg(d));if(TAB==='nodes'){var sq2=el('input',{type:'search','class':'tm-q',placeholder:N.search,autocomplete:'off'});sq2.value=QV;bx.appendChild(sq2);var hold=el('div');bx.appendChild(hold);var dn=function(){hold.textContent='';hold.appendChild(nodesView(d))};sq2.oninput=function(){QV=sq2.value;Q=norm(QV);dn()};Q=norm(QV);dn();return}
 var dj=dget(),dp=dj&&dj.id?d.people.filter(function(p){return p.id===dj.id&&p.desk})[0]:null;if(dj&&dj.id&&!dp){dset(null);dj=null}
 if(dj){var db=el('p',{'class':'tm-w tm-dr'},X.draft.replace('{n}',dj.v.name||X.draft_new).replace('{t}',new Date(dj.t).toTimeString().slice(0,5))+' '),d1=el('button',{type:'button','class':'tm-k p'},X.draft_go),d2=el('button',{type:'button','class':'tm-k'},X.draft_no);
  d1.onclick=function(){db.remove();form(dp,null,dj.v)};d2.onclick=function(){dset(null);db.remove()};db.appendChild(d1);db.appendChild(d2);bx.appendChild(db)}
 var add=el('button',{type:'button','class':'tm-k p tm-big'},X.add);add.onclick=function(){if(drop())form(null,null)};bx.appendChild(add);
 var sq=el('input',{type:'search','class':'tm-q',placeholder:X.search,autocomplete:'off'});sq.value=QV;bx.appendChild(sq);
 var tb=el('table',{'class':'tm-t'}),names={};d.people.forEach(function(p){names[p.id]=p.name});
 function redraw(){if(DIRTY&&DIRTY())return false;DIRTY=null;var f0=bx.querySelector('.tm-f');if(f0){var h0=f0.parentNode;f0.remove();if(h0&&h0.tagName==='TD')h0.parentNode.remove()}draw();return true}
 sq.oninput=function(){QV=sq.value;Q=norm(QV);redraw()};
 var CARCH=false;function shutG(g){return g==='_arch'?!(ARCH||Q):g==='_crews'?!CARCH:(!Q&&!!COL[g])}
 function grow(g,title,sub){var r=el('tr',{'class':'tm-gr'}),c=el('td',{colspan:'5'});c.appendChild(el('span',null,(shutG(g)?'▸ ':'▾ ')+title));if(sub)c.appendChild(el('span',{'class':'tm-s'},' '+sub));
  if(g.indexOf('t:')===0){var cj=el('button',{type:'button','class':'tm-k',style:'margin-left:10px'},X.crew_add);cj.onclick=function(ev){ev.stopPropagation();if(drop())pick(g.slice(2))};c.appendChild(cj)}
  if(g.indexOf('t:')===0){var ca=el('button',{type:'button','class':'tm-k',style:'margin-left:10px'},'🗄');ca.title=X.crew_arch;ca.onclick=function(ev){ev.stopPropagation();if(!drop())return;if(!confirm(X.ask_crew.replace('{n}',g.slice(2))))return;
   api('POST',{op:'crew_archive',team:g.slice(2)}).then(function(){load()}).catch(function(e){alert(e.message)})};c.appendChild(ca)}
  c.onclick=function(){function fl(){if(g==='_arch')ARCH=!ARCH;else if(g==='_crews')CARCH=!CARCH;else COL[g]=!COL[g]}fl();if(g!=='_arch'&&g!=='_crews'){try{localStorage.setItem('floktron-team-col',JSON.stringify(COL))}catch(e){}}if(!redraw())fl()};r.appendChild(c);tb.appendChild(r)}
 function prow(p){var r=el('tr'),a=el('td');a.appendChild(el('div',{'class':'tm-b'},p.name));if(p.note)a.appendChild(el('div',{'class':'tm-s'},p.note));
  var ic=el('div',{'class':'tm-i'});function IC(s,on,t){ic.appendChild(el('span',{'class':on?'':'tm-off',title:t+': '+(on?X.yes:X.no)},s))}IC('⏱',p.time,X.f_time);if(d.chat_on)IC('💬',p.chat,X.i_chat);a.appendChild(ic);r.appendChild(a);
  var c2=el('td');c2.appendChild(el('div',null,(X.roles[p.role]||p.role)+(p.team?' · '+p.team:'')));if(p.reports_to&&names[p.reports_to])c2.appendChild(el('div',{'class':'tm-s'},'→ '+names[p.reports_to]));r.appendChild(c2);
  var c3=el('td',{'class':'tm-s'});function CS(v,w,k){if(!v)return;c3.appendChild(el('div',null,v));if(w)c3.appendChild(el('div',{'class':'tm-c'+(k==='ok'?' tm-ok':(k==='err'||k==='perr'||k==='diff'?' tm-bad':''))},w))}
  function SW(map,k,d){return k?((map||{})[k]||'').replace('{d}',d||''):''}CS(p.phone,SW(X.pst,p.phone_st,p.phone_on),p.phone_st);CS(p.email,SW(X.mst,p.mail_st,p.mail_on),p.mail_st);CS(p.tg);if(p.lang)c3.appendChild(el('div',null,X.f_lang+': '+p.lang.toUpperCase()));r.appendChild(c3);r.appendChild(el('td',{'class':'tm-s'},p.role==='boss'?'':stw(p)));
  var ac=el('td');function B(lbl,o,ask,title){var k=el('button',{type:'button','class':'tm-k'},lbl);k.onclick=function(){if(ask&&!confirm(ask.replace('{n}',p.name)))return;
   api('POST',{op:o,id:p.id,lang:(LANGT?LANG:(p.lang||LANG))}).then(function(j){if(o==='remove'||o==='archive')return load();load(j.message?msgBox(j.message,o==='newkey'?X.m_key:X.m_msg):null)}).catch(function(e){alert(e.message)})};ac.appendChild(k)}
  if(!p.desk&&N.t_on){var tk=el('button',{type:'button','class':'tm-k'},p.time?N.t_off:N.t_on);tk.onclick=function(){tk.disabled=true;api('POST',{op:'time_own',id:p.id,on:!p.time}).then(function(){load()}).catch(function(e){tk.disabled=false;alert(e.message)})};ac.appendChild(tk)}
  if(p.desk){var ed=el('button',{type:'button','class':'tm-k'},X.edit);ed.onclick=function(){if(!drop())return;form(p)};ac.appendChild(ed)}
  if(p.desk&&p.mail_st&&p.mail_st!=='ok'&&p.mail_st!=='off'){var cm=el('button',{type:'button','class':'tm-k'},p.mail_st==='sent'?X.cm2:X.cm);cm.onclick=function(){cm.disabled=true;
   api('POST',{op:'confirm_mail',id:p.id}).then(function(j){load(el('p',{'class':'tm-ok'},X.cm_sent.replace('{m}',j.sent_to||'')))}).catch(function(e){cm.disabled=false;alert(e.message)})};ac.appendChild(cm)}
  if(p.desk&&p.status==='linked'&&d.phone_ask&&p.phone_st&&p.phone_st!=='ok'&&p.phone_st!=='wait'){var cq=el('button',{type:'button','class':'tm-k'},p.phone_st==='asked'?X.cp2:X.cp);cq.onclick=function(){cq.disabled=true;
   api('POST',{op:'confirm_phone',id:p.id}).then(function(){load(el('p',{'class':'tm-ok'},X.cp_sent))}).catch(function(e){cq.disabled=false;alert(e.message)})};ac.appendChild(cq)}
  if(p.desk&&p.team&&p.role!=='boss'){var co=el('button',{type:'button','class':'tm-k'},X.crew_out.replace('{t}',p.team));co.onclick=function(){if(!confirm(X.ask_crew_out.replace('{n}',p.name).replace('{t}',p.team)))return;
   api('POST',{op:'crew_leave',id:p.id}).then(function(){load()}).catch(function(e){alert(e.message)})};ac.appendChild(co)}
  if(p.role!=='boss'){B(X.msg,'message');if(p.desk&&p.status!=='linked'&&d.bot)B(X.inv,'invite');if(d.pages)B(X.key,'newkey',X.ask_key);if(p.desk)B(X.arch,'archive',X.ask_arch)}
  r.appendChild(ac);tb.appendChild(r)}
 function draw(){tb.textContent='';var tr=el('tr');X.h.forEach(function(s){tr.appendChild(el('th',null,s))});tb.appendChild(tr);
  var G={},order=[],boss=[],none=[],n=0;d.people.forEach(function(p){if(!hit(p))return;n++;if(p.role==='boss')boss.push(p);else if(p.team){if(!G[p.team]){G[p.team]=[];order.push(p.team)}G[p.team].push(p)}else none.push(p)});
  function sec(g,title,list){if(!list.length)return;grow(g,title,'· '+list.length);if(!shutG(g))list.sort(function(x,y){return x.name.localeCompare(y.name)}).forEach(prow)}
  sec('_boss',X.g_boss,boss);order.sort(function(x,y){return x.localeCompare(y)}).forEach(function(t){sec('t:'+t,'🛠 '+t,G[t])});sec('_none',X.g_none,none);
  var AR=(d.archive||[]).filter(hit);if(Q&&!n&&!AR.length){var e0=el('tr');e0.appendChild(el('td',{colspan:'5','class':'tm-s'},X.none_found));tb.appendChild(e0)}
  if(AR.length){grow('_arch',X.arch_h,'· '+AR.length);if(!shutG('_arch'))AR.forEach(function(a){var r=el('tr',{'class':'tm-ar'}),c1=el('td',{colspan:'4'});c1.appendChild(el('div',{'class':'tm-b'},a.name));c1.appendChild(el('div',{'class':'tm-s'},X.arch_on.replace('{d}',a.date)+(a.note?' · '+a.note:'')));r.appendChild(c1);
   var c2=el('td'),rb=el('button',{type:'button','class':'tm-k'},X.restore),pb=el('button',{type:'button','class':'tm-k'},X.purge);
   rb.onclick=function(){if(!confirm(X.ask_restore.replace('{n}',a.name)))return;rb.disabled=true;api('POST',{op:'restore',id:a.id,lang:LANG}).then(function(j){load(msgBox(j.message,X.m_restore))}).catch(function(e){rb.disabled=false;alert(e.message)})};
   pb.onclick=function(){if(!confirm(X.ask_purge.replace('{n}',a.name)))return;api('POST',{op:'purge',id:a.id}).then(function(){load()}).catch(function(e){alert(e.message)})};c2.appendChild(rb);c2.appendChild(pb);r.appendChild(c2);tb.appendChild(r)})}
  var CA=d.crews_archive||[];if(CA.length&&!Q){grow('_crews',X.crews_h,'· '+CA.length);if(!shutG('_crews'))CA.forEach(function(a){var r=el('tr',{'class':'tm-ar'}),c1=el('td',{colspan:'4'});c1.appendChild(el('div',{'class':'tm-b'},'🛠 '+a.name));
   c1.appendChild(el('div',{'class':'tm-s'},X.crew_on.replace('{d}',a.date).replace('{n}',a.n)));r.appendChild(c1);var c2=el('td'),rb=el('button',{type:'button','class':'tm-k'},X.crew_back),pb=el('button',{type:'button','class':'tm-k'},X.crew_del);
   rb.onclick=function(){rb.disabled=true;api('POST',{op:'crew_restore',team:a.name}).then(function(){load()}).catch(function(e){rb.disabled=false;alert(e.message)})};
   pb.onclick=function(){if(!confirm(X.ask_crew_del.replace('{n}',a.name)))return;api('POST',{op:'crew_purge',team:a.name}).then(function(){load()}).catch(function(e){alert(e.message)})};c2.appendChild(rb);c2.appendChild(pb);r.appendChild(c2);tb.appendChild(r)})}}
 Q=norm(QV);draw();bx.appendChild(tb)}
function pick(T){var old=bx.querySelector('.tm-f');if(old)old.remove();var f=el('div',{'class':'tm-f'});/* 0.99.60 */
 f.appendChild(el('div',{'class':'tm-b'},X.crew_pick.replace('{n}',T)));f.appendChild(el('div',{'class':'tm-s'},X.crew_pick_s));
 var q=el('input',{type:'search','class':'tm-q',placeholder:X.search,autocomplete:'off'});f.appendChild(q);var ls=el('div');f.appendChild(ls);
 var L=(D0.people||[]).filter(function(p){return p.role!=='boss'});function isIn(p){return String(p.team||'').toLowerCase()===T.toLowerCase()}
 function dr(){ls.textContent='';L.filter(function(p){return nm(p.name,q.value)}).sort(function(a,b){return isIn(a)-isIn(b)}).forEach(function(p){
  if(isIn(p)){ls.appendChild(el('div',{'class':'tm-s tm-ok',style:'margin:4px 0;padding:8px 10px'},X.crew_in.replace('{n}',p.name)));return}
  var k=el('button',{type:'button','class':'tm-k',style:'display:block;width:100%;text-align:left;margin:4px 0;padding:10px 12px'},p.name+' · '+X.crew_from.replace('{t}',p.team||X.g_none));
  if(!p.desk){k.disabled=true;k.title=(X.err||{}).in_config||''}
  k.onclick=function(){k.disabled=true;api('POST',{op:'crew_join',team:T,id:p.id}).then(function(){load()}).catch(function(e){k.disabled=false;alert(e.message)})};ls.appendChild(k)});
  if(!ls.firstChild)ls.appendChild(el('div',{'class':'tm-s'},X.crew_none))}
 q.oninput=dr;dr();var nb=el('button',{type:'button','class':'tm-k'},X.crew_new);nb.onclick=function(){form(null,null,{team:T})};
 var cb=el('button',{type:'button','class':'tm-k'},X.crew_cancel);cb.onclick=function(){f.remove()};f.appendChild(nb);f.appendChild(cb);
 bx.insertBefore(f,bx.querySelector('.tm-t'));try{f.scrollIntoView({block:'start',behavior:'smooth'})}catch(e){}q.focus()}
function form(P,host,DV){var old=bx.querySelector('.tm-f');if(old)old.remove();var f=el('div',{'class':'tm-f'}),inP=!host;/* 1.0.1: the questionnaire opens in the side panel, one column, by sections */
 if(inP){var pb=el('div');panel([el('div',{'class':'nd-k'},X.q_kick),el('h2',null,P?P.name:X.q_new)],[pb]);host=pb;var cl=function(){if(!drop())return;closeP();PDIM.onclick=closeP};PDIM.onclick=cl;var xx=PN.querySelector('.nd-x');if(xx)xx.onclick=cl}
 else f.appendChild(el('div',{'class':'tm-b'},P?'✏️ '+P.name:X.new));
 if(P&&P.id){var ab=P.about||{},ow=el('div',{'class':'tm-own'});ow.appendChild(el('div',{'class':'tm-fs'},X.own_h));var any=false;
  [['title',X.own_title],['call',X.own_call],['about',X.own_about],['skills',X.own_skills],['lic',X.own_lic]].forEach(function(a){if(!ab[a[0]])return;any=true;var r=el('div',{'class':'tm-or'});r.appendChild(el('span',{'class':'tm-s'},a[1]));r.appendChild(el('div',{'class':'tm-ov2'},ab[a[0]]));ow.appendChild(r)});
  if(!any)ow.appendChild(el('div',{'class':'tm-s'},X.own_none));ow.appendChild(el('div',{'class':'tm-s',style:'margin-top:6px'},X.own_s));f.appendChild(ow)}
 if(P&&P.id&&D0.chat_on){var wh=el('div',{'class':'tm-wh'});wh.appendChild(el('div',{'class':'tm-b'},X.where));wh.appendChild(el('div',null,X.w_team+': '+(P.role==='boss'?X.g_boss:(P.team||X.g_none))));
  wh.appendChild(el('div',null,X.w_convs+': '+(P.chat?((P.convs||[]).join(' · ')||'—'):X.w_chat_off)));wh.appendChild(el('div',{'class':'tm-s'},X.w_note));f.appendChild(wh)}
 var g,F={};function sec(t){f.appendChild(el('div',{'class':'tm-fs'},t));g=el('div',{'class':'tm-g'});f.appendChild(g)}
 function inp(k,l,a){var w=el('div');w.appendChild(el('label',{'for':'tmf_'+k},l));a=a||{};a.id='tmf_'+k;a.autocomplete='off';var i=el('input',a);w.appendChild(i);g.appendChild(w);F[k]=i}
 function sel(k,l,o,v){var w=el('div');w.appendChild(el('label',{'for':'tmf_'+k},l));var s=el('select',{id:'tmf_'+k});o.forEach(function(x){var e=el('option',{value:x[0]},x[1]);if(x[0]===v)e.selected=true;s.appendChild(e)});w.appendChild(s);g.appendChild(w);F[k]=s}
 sec(X.s_who);inp('name',X.f_name,{maxlength:'60'});inp('note',X.f_note,{maxlength:'80'});if(D0.starts){inp('start',X.f_start,{type:'date'});if(P)F.start.value=D0.starts[P.id]||''}
 sec(X.s_contact);inp('phone',X.f_phone,{maxlength:'20',inputmode:'tel',type:'tel',placeholder:'+371…'});inp('email',X.f_email,{maxlength:'120',type:'email'});inp('tg',X.f_tg,{maxlength:'33',placeholder:'@'});sel('plang',X.f_lang,[['',X.lang_top],['lv','LV · latviešu'],['ru','RU · русский'],['en','EN · English']],'');
 sec(X.s_place);sel('role',X.f_role,['worker','lead','head','accountant','assistant'].map(function(k){return[k,X.roles[k]]}),'worker');inp('team',X.f_team,{maxlength:'40'});
 sel('reports_to',X.f_rep,D0.people.filter(function(p){return(!P||p.id!==P.id)&&(p.on||(P&&P.reports_to===p.id))}).map(function(p){return[p.id,p.name]}),(D0.people.filter(function(p){return p.role==='boss'})[0]||{}).id);
 sec(X.s_access);sel('chat_only',X.f_only,[['0',X.no],['1',X.only_yes]],'0');sel('time',X.f_time,[['0',X.no],['1',X.yes]],'0');sel('dog_h',X.f_dog,[['',X.dog_def],['8','8'],['7','7'],['6','6'],['4','4'],['9','9'],['10','10'],['12','12'],['free',X.dog_free]],'');sel('obed',X.f_obed,[['',X.dog_def],['30',X.obed_n.replace('{n}','30')],['45',X.obed_n.replace('{n}','45')],['60',X.obed_n.replace('{n}','60')],['0',X.obed_0]],'');sel('confirm',P?X.f_confirm_e:X.f_confirm,[['1',X.send],['0',X.nosend]],'1');
 if(P){['name','team','phone','email','tg','note'].forEach(function(k){F[k].value=P[k]||''});F.role.value=P.role;if(P.reports_to)F.reports_to.value=P.reports_to;F.time.value=P.time?'1':'0';F.dog_h.value=P.dog_h||'';F.obed.value=P.obed||'';F.plang.value=P.lang||'';F.chat_only.value=P.chat_only?'1':'0'}
 function onl(){var y=F.chat_only.value==='1';if(y)F.time.value='0';F.time.disabled=y;var h=F.time.value!=='1';F.dog_h.disabled=h;F.obed.disabled=h}F.chat_only.addEventListener('change',onl);F.time.addEventListener('change',onl);
 var go=el('button',{type:'button','class':'tm-k p tm-big'},P?X.save:X.save_add),no=el('button',{type:'button','class':'tm-k'},X.cancel);no.onclick=function(){if(!drop())return;f.remove();if(inP){closeP();PDIM.onclick=closeP}else if(host)host.parentNode.remove()};
 function snap(){var o={};for(var k in F)o[k]=F[k].value;return o}var S0=JSON.stringify(snap()),mk=el('span',{'class':'tm-s tm-w',style:'margin-left:8px'});
 if(DV){for(var k in DV)if(F[k])F[k].value=DV[k]}onl();
 function chg(){var v=snap(),dy=JSON.stringify(v)!==S0;mk.textContent=dy?X.unsaved:'';dset(dy?{id:P?P.id:'',t:Date.now(),v:v}:null)}
 DIRTY=function(){return!!f.parentNode&&JSON.stringify(snap())!==S0};f.addEventListener('input',chg);f.addEventListener('change',chg);
 go.onclick=function(){var q={op:P?'edit':'add',lang:LANG};if(P)q.id=P.id;for(var k in F)q[k]=F[k].value;q.time=q.time==='1';q.chat_only=q.chat_only==='1';q.confirm=q.confirm!=='0';go.disabled=true;
  api('POST',q).then(function(j){DIRTY=null;dset(null);var mn=j.mail==='sent'?X.cm_sent.replace('{m}',j.sent_to||''):(j.mail?'⚠ '+((X.err||{})[j.mail]||j.mail):'');if(j.start)mn+=(mn?'. ':'')+'⚠ '+X.err.start;if(P){if(inP){closeP();PDIM.onclick=closeP}return load(el('p',{'class':'tm-ok'},X.saved+q.name+(mn?' · '+mn:'')))}load().then(function(){doneP(j.message,(mn?mn+'. ':'')+X.m_new,q.name)})}).catch(function(e){go.disabled=false;alert(e.message)})};
 var bt=el('div',{'class':'tm-fb'});bt.appendChild(go);bt.appendChild(no);bt.appendChild(mk);f.appendChild(bt);(host||bx).appendChild(f);if(DV)chg();if(!inP||!P)F.name.focus()}
var TAB='nodes',PN=null,PDIM=null,N=X.nd||{};try{TAB=localStorage.getItem('floktron-team-tab')||'nodes'}catch(e){}if(W.lead)TAB='nodes';
var KI={office:'🗂',site:'🏗',crew:'🛠',dept:'📂'};
function ini(n){return String(n||'?').replace(/\(.*\)/,'').trim().split(/\s+/).map(function(w){return w.charAt(0)}).join('').slice(0,2).toUpperCase()}
function PPm(){var m={};(D0.people||[]).forEach(function(p){m[p.id]=p});return m}
function seg(d){var s=el('div',{'class':'nd-seg'});[['nodes',N.tab_nodes+' · '+(d.nodes||[]).length],['people',N.tab_people+' · '+d.people.length]].forEach(function(a){var b=el('button',{type:'button','class':TAB===a[0]?'on':''},a[1]);b.onclick=function(){if(!drop())return;TAB=a[0];try{localStorage.setItem('floktron-team-tab',TAB)}catch(e){}closeP();render(D0)};s.appendChild(b)});return s}
function closeP(){if(PN){PN.style.display='none';PDIM.style.display='none'}}
function KB(t,fn,p){var k=el('button',{type:'button','class':'tm-k'+(p?' p':'')},t);k.onclick=fn;return k}
function panel(head,body,foot){if(!PN){PDIM=el('div',{'class':'nd-dim'});PN=el('div',{'class':'nd-pn'});PDIM.onclick=closeP;document.body.appendChild(PDIM);document.body.appendChild(PN)}
 PN.textContent='';var h=el('div',{'class':'nd-ph'}),x=el('button',{type:'button','class':'nd-x',title:X.close},'×');x.onclick=closeP;h.appendChild(x);head.forEach(function(e){if(e)h.appendChild(e)});PN.appendChild(h);
 var b=el('div',{'class':'nd-pb'});body.forEach(function(e){if(e)b.appendChild(e)});PN.appendChild(b);if(foot&&foot.length){var f=el('div',{'class':'nd-pf'});foot.forEach(function(e){if(e)f.appendChild(e)});PN.appendChild(f)}
 PN.style.display='flex';PDIM.style.display='block';b.scrollTop=0}
function kw(k){return (N.kinds||{})[k]||k}
function posSel(v,p){var s=el('select',{'class':'nd-sel'});s.appendChild(el('option',{value:''},N.as_form+': '+(((X.roles||{})[p.role])||p.role)));(N.pos||[]).forEach(function(w){var o=el('option',{value:w},w);if(w===v)o.selected=true;s.appendChild(o)});if(v&&(N.pos||[]).indexOf(v)<0){var o=el('option',{value:v},v);o.selected=true;s.appendChild(o)}return s}
function where(p,skip){var a=[p.team].concat(p.also||[]).filter(function(t){return t&&t!==skip});return a.length?a.join(', '):N.no_node}
function pickList(skip){var st={},q=el('input',{type:'search','class':'tm-q',placeholder:N.find,autocomplete:'off'}),box=el('div');
 function rd(){box.textContent='';(D0.people||[]).filter(function(p){return p.role!=='boss'&&!skip[p.id]&&nm(p.name,q.value)}).sort(function(a,b){return a.name.localeCompare(b.name)}).forEach(function(p){
  var cb=el('input',{type:'checkbox'}),s=posSel(st[p.id]||'',p);if(p.id in st)cb.checked=true;if(!p.desk){cb.disabled=true;s.disabled=true}
  cb.onchange=function(){if(cb.checked)st[p.id]=s.value;else delete st[p.id]};s.onchange=function(){if(cb.checked)st[p.id]=s.value};
  var lb=el('label',{'class':'nd-lb'});lb.appendChild(cb);var w=el('span');w.appendChild(el('div',null,p.name));w.appendChild(el('div',{'class':'tm-s'},p.desk?where(p)+(p.status!=='linked'?' · '+stw(p):''):(X.err||{}).in_config));lb.appendChild(w);
  var r=el('div',{'class':'nd-pick'});r.appendChild(lb);r.appendChild(s);box.appendChild(r)});
  if(!box.firstChild)box.appendChild(el('div',{'class':'tm-s'},N.nobody))}
 q.oninput=rd;rd();return {els:[q,box],val:function(){return Object.keys(st).map(function(k){return {id:k,pos:st[k]}})}}}
function contacts(p){var a=[],ab=p.about||{};p={phone:p.phone||ab.phone,email:p.email||ab.email,tg:p.tg};if(p.phone){var t=el('a',{'class':'nd-ic',href:'tel:'+p.phone,title:p.phone},'📞');a.push(t)}if(p.email){var m=el('a',{'class':'nd-ic',href:'mailto:'+p.email,title:p.email},'✉️');a.push(m)}if(p.tg){var g=el('a',{'class':'nd-ic',href:'https://t.me/'+String(p.tg).replace(/^@/,''),target:'_blank',rel:'noopener'},'✈️');a.push(g)}return a}
function reload(msg,open){return api('GET').then(function(d){D0=d;render(d,msg?el('p',{'class':'tm-ok'},msg):null);if(open){var n=(d.nodes||[]).filter(function(x){return x.name.toLowerCase()===open.toLowerCase()})[0];if(n)nodeView(n)}}).catch(function(e){alert(e.message)})}
function nodesView(d){var w=el('div'),PP=PPm(),L=(d.nodes||[]).filter(function(n){return !Q||nm(n.name,QV)||n.members.some(function(m){return PP[m.id]&&nm(PP[m.id].name,QV)})}),g=el('div',{'class':'nd-grid'});
 L.forEach(function(n){var ti=el('div',{'class':'nd-ti'});ti.appendChild(el('div',{'class':'nd-k'},(KI[n.kind]||'🛠')+' '+kw(n.kind)+' · '+N.ppl.replace('{n}',n.members.length)));ti.appendChild(el('div',{'class':'nd-n'},n.sname||n.name));ti.appendChild(el('div',{'class':'tm-s'},(n.head&&PP[n.head]?N.head_is+': '+PP[n.head].name:N.no_head)+(n.site?' · '+N.pasp_m:'')+(n.sname&&n.sname!==n.name?' · '+N.conv_w+' «'+n.name+'»':'')));
  var av=el('div',{'class':'nd-av'});n.members.slice(0,5).forEach(function(m){av.appendChild(el('i',{title:PP[m.id]?PP[m.id].name:''},ini(PP[m.id]?PP[m.id].name:'?')))});if(n.members.length>5)av.appendChild(el('i',{'class':'m'},'+'+(n.members.length-5)));
  var t=el('div',{'class':'nd-tile'});t.appendChild(ti);t.appendChild(av);t.onclick=function(){nodeView(n)};g.appendChild(t)});
 var nn=el('div',{'class':'nd-tile nd-new'},'＋ '+N.new_node);nn.onclick=function(){wizard()};g.appendChild(nn);w.appendChild(g);
 var fr=(d.people||[]).filter(function(p){return p.role!=='boss'&&!p.team&&!(p.also||[]).length});if(fr.length&&!Q&&!W.lead){var f=el('p',{'class':'tm-s'});f.appendChild(document.createTextNode(N.free+': '));fr.forEach(function(p,i){var a=el('a',{href:'#'},p.name);a.onclick=function(e){e.preventDefault();personNodes(p)};f.appendChild(a);if(i<fr.length-1)f.appendChild(document.createTextNode(', '))});f.appendChild(document.createTextNode(' — '+N.free_ok));w.appendChild(f)}
 var CA=d.crews_archive||[];if(CA.length&&!Q&&!W.lead){var cw=el('details',{'class':'nd-low'});cw.appendChild(el('summary',null,'🗄 '+N.closed+' · '+CA.length));CA.forEach(function(a){var r=el('div',{'class':'nd-row'}),x=el('div',{'class':'nd-w'});x.appendChild(el('b',null,a.name));x.appendChild(el('div',{'class':'tm-s'},X.crew_on.replace('{d}',a.date).replace('{n}',a.n)));r.appendChild(x);
  r.appendChild(KB(X.crew_back,function(){api('POST',{op:'crew_restore',team:a.name}).then(function(){reload('↩ '+a.name)}).catch(function(e){alert(e.message)})}));cw.appendChild(r)});w.appendChild(cw)}
 return w}
function nodeView(n){var PP=PPm(),rows=[];n.members.forEach(function(m){var p=PP[m.id];if(!p)return;var r=el('div',{'class':'nd-row'});r.appendChild(el('div',{'class':'nd-ini'+(n.head===p.id?' l':'')},ini(p.name)));
  var w=el('div',{'class':'nd-w'});w.appendChild(el('div',{'class':'tm-b'},p.name+((p.about||{}).call?' ('+p.about.call+')':'')));if(p.book&&p.book!==p.name)w.appendChild(el('div',{'class':'tm-s'},N.book+': '+p.book));if((p.about||{}).title)w.appendChild(el('div',{'class':'tm-s'},p.about.title));w.appendChild(el('div',{'class':'tm-s'},(n.head===p.id?'★ '+N.head_w+(m.pos&&m.pos!==N.head_w?' · ':''):'')+(n.head===p.id&&m.pos===N.head_w?'':(m.pos||((X.roles||{})[p.role])||''))));r.appendChild(w);contacts(p).forEach(function(c){r.appendChild(c)});rows.push(r)});
 if(!n.members.length)rows.push(el('p',{'class':'tm-s'},N.empty));
 rows.push(el('p',{'class':'tm-s'},N.chat_note));
 panel([el('div',{'class':'nd-k'},(KI[n.kind]||'🛠')+' '+kw(n.kind)+' · '+N.ppl.replace('{n}',n.members.length)+(n.sname&&n.sname!==n.name?' · '+N.conv_w+' «'+n.name+'»':'')),el('h2',null,n.sname||n.name)],rows,
  [KB('＋ '+N.connect,function(){picker(n)},1),n.site&&!W.lead?KB('📌 '+N.pasp,function(){location.href='/m/site/o?id='+n.site}):null,KB('✏️ '+N.edit,function(){editNode(n)}),W.lead?null:KB('🗄 '+N.close_node,function(){if(!confirm(N.ask_close.replace('{n}',n.name)))return;api('POST',{op:'crew_archive',team:n.name}).then(function(){closeP();reload('🗄 '+n.name)}).catch(function(e){alert(e.message)})})])}
function picker(n){var sk={};n.members.forEach(function(m){sk[m.id]=1});var pk=pickList(sk);
 panel([el('div',{'class':'nd-k'},(KI[n.kind]||'🛠')+' '+n.name),el('h2',null,N.connect)],[el('p',{'class':'tm-s'},N.connect_s)].concat(pk.els),
  [KB(N.connect_go,function(){var v=pk.val();if(!v.length)return alert(N.mark);api('POST',{op:'node_join',name:n.name,people:v}).then(function(j){reload('✓ '+n.name+': +'+j.n,n.name)}).catch(function(e){alert(e.message)})},1),KB(X.cancel,function(){nodeView(n)})])}
function editNode(n){var PP=PPm(),b=[],ks=el('select',{'class':'nd-sel'});var rn=el('input',{'class':'tm-q',maxlength:'40'});rn.value=n.name;
 var rg=KB(N.rename_go,function(){var v=rn.value.trim();if(v.length<2)return alert(N.need_name);if(v===n.name)return;rg.disabled=true;api('POST',{op:'node_set',name:n.name,'new':v}).then(function(j){reload('✓ '+(j.name||v)+' — '+N.renamed,j.name||v)}).catch(function(e){rg.disabled=false;alert(e.message)})},1);
 b.push(el('div',{'class':'nd-sec'},N.rename));b.push(rn);b.push(rg);['office','site','crew','dept'].forEach(function(k){var o=el('option',{value:k},(KI[k])+' '+kw(k));if(k===n.kind)o.selected=true;ks.appendChild(o)});
 ks.onchange=function(){api('POST',{op:'node_set',name:n.name,kind:ks.value}).then(function(){n.kind=ks.value;ks.style.borderColor='#4A9928'}).catch(function(e){alert(e.message)})};
 b.push(el('div',{'class':'nd-sec'},N.kind));b.push(ks);var hd=el('select',{'class':'nd-sel'});hd.appendChild(el('option',{value:''},N.no_head));n.members.forEach(function(m){if(PP[m.id]){var o=el('option',{value:m.id},PP[m.id].name);if(m.id===n.head)o.selected=true;hd.appendChild(o)}});
 hd.onchange=function(){api('POST',{op:'node_set',name:n.name,head:hd.value}).then(function(){n.head=hd.value;hd.style.borderColor='#4A9928'}).catch(function(e){alert(e.message)})};
 b.push(el('div',{'class':'nd-sec'},N.head_q));b.push(hd);b.push(el('p',{'class':'tm-s'},N.head_s));if(n.members.length)b.push(el('div',{'class':'nd-sec'},N.people_pos));
 n.members.forEach(function(m){var p=PP[m.id];if(!p)return;var r=el('div',{'class':'nd-pick'});r.appendChild(el('div',{'class':'nd-w'},p.name));var s=posSel(m.pos,p);
  s.onchange=function(){api('POST',{op:'node_pos',name:n.name,id:p.id,pos:s.value}).then(function(){m.pos=s.value;s.style.borderColor='#4A9928'}).catch(function(e){alert(e.message)})};r.appendChild(s);
  var o=KB(N.out,function(){if(!confirm(N.ask_out.replace('{p}',p.name).replace('{n}',n.name)))return;api('POST',{op:'node_leave',name:n.name,id:p.id}).then(function(){reload('✓ '+p.name+' — '+N.out_done.replace('{n}',n.name),n.name)}).catch(function(e){alert(e.message)})});if(!p.desk)o.disabled=true;r.appendChild(o);b.push(r)});
 panel([el('div',{'class':'nd-k'},N.edit),el('h2',null,n.name)],b,[KB('← '+N.back,function(){reload(null,n.name)})])}
function personNodes(p){var b=[],N0=(D0.nodes||[]).filter(function(n){return !n.members.some(function(m){return m.id===p.id})});
 b.push(el('p',{'class':'tm-s'},N.where+': '+where(p)));if(N0.length&&p.desk){var s1=el('select',{'class':'nd-sel'});N0.forEach(function(n){s1.appendChild(el('option',{value:n.name},(KI[n.kind]||'🛠')+' '+n.name))});var s2=posSel('',p);b.push(s1);b.push(s2);
  b.push(KB(N.connect_go,function(){api('POST',{op:'node_join',name:s1.value,people:[{id:p.id,pos:s2.value}]}).then(function(){closeP();reload('✓ '+p.name+' → '+s1.value)}).catch(function(e){alert(e.message)})},1))}
 panel([el('div',{'class':'nd-k'},N.person),el('h2',null,p.name)],b)}
function wizard(k0){var Wz={kind:(typeof k0==='string'?k0:''),name:'',people:[]},step=1,pk=null;
 function stp(){var s=el('div',{'class':'nd-st'});[1,2,3].forEach(function(i){s.appendChild(el('i',{'class':i<=step?'on':''}))});return s}
 function go(){if(step===1){var k=el('div',{'class':'nd-kinds'}),nmI=el('input',{'class':'tm-q',maxlength:'40',placeholder:N.name_ph});nmI.value=Wz.name;
   ['office','site','crew','dept'].forEach(function(kk){var b=el('button',{type:'button','class':Wz.kind===kk?'on':''});b.appendChild(el('b',null,KI[kk]+' '+kw(kk)));b.appendChild(el('small',null,(N.kd||{})[kk]||''));b.onclick=function(){Wz.kind=kk;Wz.name=nmI.value;go()};k.appendChild(b)});
   panel([el('div',{'class':'nd-k'},N.new_node+' · '+N.step.replace('{n}','1')),el('h2',null,N.what)],[stp(),k,el('div',{'class':'nd-sec'},N.name),nmI],[KB(N.next+' →',function(){Wz.name=nmI.value.trim();if(!Wz.kind)return alert(N.pick_kind);if(Wz.name.length<2)return alert(N.need_name);step=2;go()},1)]);setTimeout(function(){nmI.focus()},50)}
  else if(step===2){pk=pk||pickList({});panel([el('div',{'class':'nd-k'},N.new_node+' · '+N.step.replace('{n}','2')),el('h2',null,Wz.name)],[stp(),el('div',{'class':'nd-sec'},N.who),el('p',{'class':'tm-s'},N.who_s)].concat(pk.els),[KB('← '+N.back,function(){step=1;go()}),KB(N.next+' →',function(){Wz.people=pk.val();step=3;go()},1)])}
  else{var PP=PPm(),hd=el('select',{'class':'nd-sel'});hd.appendChild(el('option',{value:''},N.no_head));Wz.people.forEach(function(x){hd.appendChild(el('option',{value:x.id},PP[x.id].name))});if(W.lead&&PP[W.me]&&!Wz.people.some(function(x){return x.id===W.me})){hd.insertBefore(el('option',{value:W.me},PP[W.me].name),hd.children[1]||null)}if(W.lead)hd.value=W.me;else if(Wz.people[0])hd.value=Wz.people[0].id;
   var cr=KB('✓ '+N.create,function(){cr.disabled=true;api('POST',{op:'node_add',name:Wz.name,kind:Wz.kind,head:hd.value,people:Wz.people}).then(function(j){reload('✓ '+N.made.replace('{n}',Wz.name),j.name)}).catch(function(e){cr.disabled=false;alert(e.message)})},1);
   panel([el('div',{'class':'nd-k'},N.new_node+' · '+N.step.replace('{n}','3')),el('h2',null,N.check)],[stp(),el('div',{'class':'nd-row'},N.kind+': '+KI[Wz.kind]+' '+kw(Wz.kind)),el('div',{'class':'nd-row'},N.name+': '+Wz.name),el('div',{'class':'nd-row'},N.ppl.replace('{n}',Wz.people.length)),el('div',{'class':'nd-sec'},N.head_q),hd,el('p',{'class':'tm-s'},N.chat_note)],[KB('← '+N.back,function(){step=2;go()}),cr])}}
 go()}
function doneP(text,title,name){var bx0=msgBox(text,title),ok=KB('✓ '+(N.done||'OK'),function(){PDIM.onclick=closeP;closeP()},1);panel([el('div',{'class':'nd-k'},N.person),el('h2',null,name||'')],[bx0,el('p',{'class':'tm-s'},N.done_s||'')],[ok]);PDIM.onclick=null;var x=PN.querySelector('.nd-x');if(x)x.style.display='none'}
function load(extra){return api('GET').then(function(d){render(d,extra)}).catch(function(e){bx.textContent='';bx.appendChild(el('p',null,e.message))})}
btn.onclick=function(){ov.style.display='block';return load()};if(W.page)btn.onclick().then(function(){if(D0&&!W.lead&&/[?&]new=site(&|$)/.test(location.search)){try{history.replaceState(null,'','/m/team')}catch(e){}wizard('site')}})})();"""

CSS = (".tm-btn{margin-left:auto;margin-right:12px;align-self:center;background:#fff;color:#1A365D;border:0;border-radius:8px;padding:9px 16px;font:inherit;font-weight:600;"
       "cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.25);white-space:nowrap}header .top .tm-btn+.upd{margin-left:0}"
       ".tm-ov{display:none;position:fixed;inset:0;background:rgba(26,54,93,.55);z-index:9999;overflow:auto;padding:24px 12px}"
       ".tm-bx{max-width:860px;margin:0 auto;background:#fff;color:#1A365D;border-radius:12px;padding:20px 22px;font-size:15px;box-shadow:0 8px 30px rgba(0,0,0,.3)}"
       ".tm-h{display:flex;align-items:center;gap:10px}.tm-h h2{margin:0;font-size:21px;flex:1}.tm-s{font-size:13px;color:#666}.tm-w{color:#a15c00}.tm-b{font-weight:600}"
       ".tm-ok{color:#3b7d20;font-weight:600}.tm-c{font-size:12px;margin:-1px 0 4px;color:#666}.tm-c.tm-ok{font-weight:400;color:#3b7d20}.tm-c.tm-bad{color:#b42318}.tm-t{width:100%;border-collapse:collapse;margin-top:12px}.tm-t td,.tm-t th{padding:7px 8px;border-bottom:1px solid #e5e5e5;text-align:left;vertical-align:top}"
       ".tm-t th{color:#666;font-weight:600;font-size:13px}.tm-k{background:#f3f3f3;border:1px solid #d5d5d5;border-radius:7px;padding:5px 9px;margin:2px 3px 2px 0;cursor:pointer;font:inherit;font-size:13px}"
       ".tm-k.p{background:#1A365D;color:#fff;border-color:#1A365D}.tm-big{font-size:15px;padding:8px 14px;margin-top:10px}"
       ".tm-f{margin-top:14px;padding:16px;border:1px solid #e3e7ee;border-radius:14px;background:#fff;max-width:560px}.tm-f label{display:block;margin:12px 0 5px;font-size:13px;color:#666}"
       ".tm-f input,.tm-f select{width:100%;box-sizing:border-box;padding:12px;border:1px solid #d5dbe5;border-radius:10px;font:inherit;font-size:16px;background:#fff;color:#1A365D}"
       ".tm-f input:focus,.tm-f select:focus{outline:0;border-color:#1A365D;box-shadow:0 0 0 3px rgba(26,54,93,.12)}"
       ".tm-g{display:grid;grid-template-columns:1fr;gap:0}"
       ".tm-fs{font-size:12px;color:#666;text-transform:uppercase;letter-spacing:.04em;margin:18px 0 0;padding-top:12px;border-top:1px solid #eef0f3}.tm-f>.tm-fs:first-child{border-top:0;padding-top:0;margin-top:0}"
       ".tm-fb{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin-top:16px}.tm-fb .tm-big{margin-top:0;padding:12px 20px;border-radius:10px}.tm-fb .tm-k{padding:11px 16px;font-size:15px;border-radius:10px}"
       ".tm-own{background:#f6f8fb;border:1px solid #e3e7ee;border-radius:12px;padding:12px;margin-bottom:6px}.tm-own .tm-fs{border:0;padding:0;margin:0 0 6px}.tm-or{margin:6px 0}.tm-ov2{white-space:pre-wrap;font-size:15px}"
       ".nd-pb .tm-f{margin-top:4px;padding:0;border:0;max-width:none}"
       ".tm-msg{margin:14px 0;padding:12px;border:2px solid #4A9928;border-radius:9px;background:#f6fbf3}"
       ".tm-msg textarea{width:100%;box-sizing:border-box;font:inherit;font-size:14px;border:1px solid #ccc;border-radius:7px;padding:8px;margin:6px 0}"
       ".tm-q{display:block;width:100%;box-sizing:border-box;margin-top:10px;padding:9px 10px;border:1px solid #ccc;border-radius:8px;font:inherit;font-size:16px}"   # 0.98
       ".tm-t .tm-gr td{background:#eef2f8;font-weight:700;cursor:pointer;border-bottom:1px solid #d5dbe5}.tm-gr .tm-s{font-weight:400}.tm-ar{opacity:.75}"
       ".tm-i{font-size:14px;margin-top:2px}.tm-i span{margin-right:6px}.tm-off{opacity:.25;filter:grayscale(1)}"
       ".tm-wh{margin:8px 0 2px;padding:8px 10px;background:#eef2f8;border-radius:8px;font-size:13px}")


# 0.88.1: the same «Team» on the manager's own page /m/team (scripts/channels_web.py) — a page, not a window
ND_CSS = (".nd-seg{display:inline-flex;background:#e9ecf1;border-radius:10px;padding:3px;margin:6px 0 10px}.nd-seg button{border:0;background:none;padding:8px 14px;border-radius:8px;color:#334;font:inherit;cursor:pointer}"
          ".nd-seg button.on{background:#fff;color:#1A365D;font-weight:600;box-shadow:0 1px 3px rgba(0,0,0,.12)}"
          ".nd-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px;margin-top:10px}.nd-tile{background:#fff;border:1px solid #dfe4ec;border-radius:14px;padding:13px;cursor:pointer;color:#1A365D}"
          ".nd-tile:hover{border-color:#1A365D;box-shadow:0 4px 14px rgba(26,54,93,.12)}.nd-k{font-size:12px;color:#666;text-transform:uppercase;letter-spacing:.04em}.nd-n{font-size:18px;font-weight:600;margin:2px 0 5px}"
          ".nd-av{display:flex;margin-top:9px}.nd-av i{width:30px;height:30px;border-radius:50%;background:#1A365D;color:#fff;font-style:normal;font-size:10.5px;display:flex;align-items:center;justify-content:center;border:2px solid #fff;margin-right:-8px}.nd-av i.m{background:#cfd5de;color:#333}"
          ".nd-new{border:2px dashed #c6cdd8;display:flex;align-items:center;justify-content:center;color:#666;min-height:110px;font-weight:600}"
          ".nd-dim{position:fixed;inset:0;background:rgba(26,54,93,.35);z-index:10000;display:none}.nd-pn{position:fixed;top:0;right:0;bottom:0;width:460px;max-width:100%;background:#fff;color:#1A365D;z-index:10001;box-shadow:-8px 0 30px rgba(0,0,0,.18);display:none;flex-direction:column;font-size:15px}"
          ".nd-ph{padding:14px 18px;border-bottom:1px solid #e5e5e5}.nd-ph h2{margin:2px 0 4px;font-size:21px}.nd-pb{padding:10px 18px;overflow:auto;flex:1}.nd-pf{padding:10px 18px calc(10px + env(safe-area-inset-bottom));border-top:1px solid #e5e5e5;display:flex;gap:6px;flex-wrap:wrap}"
          ".nd-x{float:right;border:0;background:none;font-size:26px;color:#666;cursor:pointer;line-height:1}.nd-row{display:flex;align-items:center;gap:10px;padding:9px 0;border-bottom:1px solid #eef0f3}.nd-w{flex:1;min-width:0}"
          ".nd-ini{width:36px;height:36px;border-radius:50%;background:#1A365D;color:#fff;display:flex;align-items:center;justify-content:center;font-size:12px;flex:none}.nd-ini.l{box-shadow:0 0 0 3px #4A9928}"
          ".nd-ic{display:inline-flex;align-items:center;justify-content:center;border:1px solid #d5dbe5;background:#fff;border-radius:9px;min-width:36px;height:36px;text-decoration:none}"
          ".nd-sec{font-size:12px;color:#666;text-transform:uppercase;letter-spacing:.04em;margin:14px 0 4px}.nd-sel{font:inherit;font-size:14px;padding:6px;border:1px solid #ccc;border-radius:8px;max-width:100%}"
          ".nd-kinds{display:grid;grid-template-columns:1fr 1fr;gap:9px}.nd-kinds button{border:2px solid #dfe4ec;background:#fff;border-radius:12px;padding:12px 10px;text-align:left;font:inherit;cursor:pointer;color:#1A365D}"
          ".nd-kinds button b{display:block;font-size:16px}.nd-kinds button small{color:#666}.nd-kinds button.on{border-color:#4A9928;background:#f3faef}"
          ".nd-pick{display:flex;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid #eef0f3}.nd-lb{flex:1;display:flex;gap:8px;align-items:center;cursor:pointer;min-width:0}.nd-pick .nd-sel{max-width:150px}"
          ".nd-st{display:flex;gap:6px;margin:4px 0 12px}.nd-st i{flex:1;height:4px;border-radius:2px;background:#e2e5ea}.nd-st i.on{background:#4A9928}.nd-low{margin-top:16px}.nd-low summary{color:#666;cursor:pointer}"
          "@media(max-width:600px){.nd-grid{grid-template-columns:1fr;gap:8px}.nd-tile{display:flex;align-items:center;gap:10px;padding:11px}.nd-tile .nd-ti{flex:1;min-width:0}.nd-av{margin-top:0}.nd-n{font-size:16px;margin:0}.nd-pn{width:100%}}")
CSS = CSS + ND_CSS


PHONE_CSS = (".tm-pg{display:block;position:static;background:none;padding:0;overflow:visible}.tm-pg .tm-bx{box-shadow:none;padding:12px 4px;max-width:none}"
             "@media(max-width:700px){.tm-pg .tm-t tr{display:block;border-bottom:1px solid #e5e5e5;padding:8px 0}.tm-pg .tm-t th{display:none}"
             ".tm-pg .tm-t td{display:block;border:0;padding:2px 0}.tm-pg .tm-k{padding:9px 12px;font-size:15px}}"
             # 1.1.11: the page follows the theme of the phone, as the other pages of /m
             "@media (prefers-color-scheme:dark){.tm-bx,.tm-f,.tm-f input,.tm-f select,.nd-tile,.nd-pn,.nd-ic,.nd-kinds button,.tm-q,.nd-sel,.tm-msg textarea{background:var(--card);color:var(--ink);border-color:var(--line)}"
             ".tm-pg .tm-bx{background:none}.tm-pg .tm-bx,.nd-pn{color:var(--ink)}.tm-s,.tm-c,.tm-t th,.tm-f label,.tm-fs,.nd-k,.nd-sec,.nd-x,.nd-new,.nd-low summary,.nd-kinds button small{color:var(--mut)}"
             ".tm-ok,.tm-c.tm-ok{color:var(--ok)}.tm-w{color:var(--wrn)}.tm-c.tm-bad{color:var(--bad)}.tm-k,.nd-seg,.nd-st i,.tm-own,.tm-wh,.tm-t .tm-gr td{background:#22304f;color:var(--ink);border-color:var(--line)}"
             ".tm-k.p{background:#2563c9;color:#fff;border-color:#2563c9}.nd-seg button{color:var(--ink)}.nd-seg button.on{background:#3a4d78;color:#fff}.nd-av i{background:#2d4a7a;border-color:var(--card)}.nd-av i.m{background:#4b5872;color:#fff}.nd-ini{background:#2d4a7a}"
             ".nd-tile:hover{border-color:var(--acc)}.nd-new{border-color:#4b5872}.tm-msg,.nd-kinds button.on{background:#1d3324;border-color:#4A9928}.nd-st i.on{background:#4A9928}"
             ".tm-t td,.tm-t th,.tm-pg .tm-t tr,.nd-ph,.nd-pf,.nd-row,.nd-pick,.tm-fs{border-color:var(--line)}}")


def phone_on(cfg):
    import channels as C
    return C.ccfg(cfg)["web"].get("team_phone", True) is not False


def phone_card(cfg, u):
    """The card «👥 Team» at the top of the manager's tasks page."""
    import channels as C
    if not (u or {}).get("manager") or not phone_on(cfg):
        return ""
    x = TX.get(C.lang_of(cfg), TX["en"])
    return (f'<a class="card" href="/m/team" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{x["card"]} '
            f'<span class="muted">{x["card_sub"]}</span> →</a>')


def phone_page(cfg, u):
    """→ (inner html, head html) of /m/team. The key travels in the header of every request, as on the other pages."""
    import channels as C
    conf = json.dumps({"page": True, "tok": u["key"], "hdr": "X-Floktron-Key", "url": "/m/team/api", "back": "/m"}).replace("<", "\\u003c")
    return (f'{page_bits(C.lang_of(cfg))}<script>window.__team={conf};</script><script>{JS}</script>', f"<style>{CSS}{PHONE_CSS}</style>")


def lead_page(cfg, u):
    """→ (inner html, head html) of /m/nodes — the same script in «lead» mode: only nodes, only their own people."""
    import channels as C
    conf = json.dumps({"page": True, "lead": True, "me": u["id"], "tok": u["key"], "hdr": "X-Floktron-Key", "url": "/m/nodes/api",
                       "back": "/m"}).replace("<", "\\u003c")
    return (f'{page_bits(C.lang_of(cfg))}<script>window.__team={conf};</script><script>{JS}</script>', f"<style>{CSS}{PHONE_CSS}</style>")


def main(argv=None):
    import channels as C
    a = list(sys.argv[1:] if argv is None else argv)
    cfgp = None
    if "--config" in a:
        i = a.index("--config")
        cfgp = a[i + 1]
        del a[i:i + 2]
    cfg = C.load_cfg(cfgp)
    for p in view(cfg)["people"]:
        print(f'{p["id"]:12} {p["name"]:24} {p["role"]:10} {p["status"]}')
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401
    sys.exit(main())
