# -*- coding: utf-8 -*-
"""FLOKTRON · whatsapp_bridge.py — a message written in WhatsApp to the company's work number appears in the team chat.

For a team that is moving its work talk out of a personal messenger: a person writes to the company's work number in
WhatsApp, as they are used to; the message lands in the team chat (docs/TEAM_CHAT.md) as that person's ordinary work
message, marked «📱 WhatsApp», and from there the usual rules hold — who sees it, quiet hours, «needs an answer»,
«make it a task». Off by default (whatsapp_bridge.enabled). docs/WHATSAPP_BRIDGE.md.

What it does
    Every N seconds it asks the provider's API (the company's own account) for the list of messages and carries the
    new inbound WhatsApp ones into the team chat. This computer makes the call itself: no webhook, no open door from
    the internet, no new address.

What it does NOT do
    - it does not read WhatsApp groups or anyone's other chats — only what was written to the connected number;
    - it sends nothing to WhatsApp: no replies, no auto-answers, no mailings (there is no sending code in this file);
    - it does not accept a number that the manager has not listed (whatsapp_bridge.numbers): such a message is only
      counted — neither the number nor the text is kept;
    - it does not carry attachments (the chat gets the line «attachment not carried over»);
    - it does not write a number or a text to any log.

Data
    The text goes only into the team chat base on this computer and lives as long as a work message there. With
    delete_at_provider: true (default) the message is deleted at the provider right after it is carried over.
    The account keys live in the system store (scripts/secret_store.py), never in a file:
        python3 scripts/secret_store.py set FLOKTRON_WA_SID
        python3 scripts/secret_store.py set FLOKTRON_WA_TOKEN
    The text of a message is data, never a command.

Run
    python3 scripts/whatsapp_bridge.py            keeps checking (stop: Ctrl+C)
    python3 scripts/whatsapp_bridge.py --once     one check and out (for a scheduler)
    python3 scripts/whatsapp_bridge.py --check    are the keys there, does the provider answer — carries nothing
"""
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import channels as C  # noqa: E402
import durable  # noqa: E402
import secret_store  # noqa: E402
import team_chat as TC  # noqa: E402

API = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages"
SID_RX = re.compile(r"^AC[0-9a-fA-F]{32}$")
MSG_RX = re.compile(r"^[A-Za-z0-9]{10,40}$")
MARK = "📱 WhatsApp · "
NO_FILE = {"en": "(attachment not carried over)", "ru": "(вложение не перенесено)", "lv": "(pielikums nav pārnests)"}


def wcfg(cfg):
    w = cfg.get("whatsapp_bridge")
    w = w if isinstance(w, dict) else {}
    try:
        every = max(5, int(w.get("every_sec") or 10))
    except (TypeError, ValueError):
        every = 10
    nums = {}
    for k, v in (w.get("numbers") or {}).items() if isinstance(w.get("numbers"), dict) else ():
        n = norm(k)
        if n and n not in nums:
            nums[n] = str(v)
        elif n:
            nums[n] = ""                                   # the same number twice → nobody: never guess
    return {"enabled": w.get("enabled") is True, "every_sec": every, "delete_at_provider": w.get("delete_at_provider") is not False,
            "to": "all" if w.get("to") == "all" else "team", "numbers": nums}


def norm(num):
    """«whatsapp:+371 2000 0001» / «0037120000001» → «+37120000001». Without a country code → ''."""
    s = re.sub(r"[^\d+]", "", str(num or "").replace("whatsapp:", ""))
    if s.startswith("00"):
        s = "+" + s[2:]
    return s if re.match(r"^\+\d{8,15}$", s) else ""


def state_path(cfg):
    return os.path.join(C.data_dir(cfg), "whatsapp_bridge_state.json")


def _load(cfg):
    try:
        with open(state_path(cfg), encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(cfg, st):
    p = state_path(cfg)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    st["seen"] = list(st.get("seen") or [])[-500:]
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    durable.replace(tmp, p)


def keys():
    return (secret_store.get("FLOKTRON_WA_SID", env="FLOKTRON_WA_SID"), secret_store.get("FLOKTRON_WA_TOKEN", env="FLOKTRON_WA_TOKEN"))


def _call(url, sid, tok, method="GET"):
    if not url.startswith("https://api.twilio.com/"):
        raise ValueError("not the provider's address")
    req = urllib.request.Request(url, method=method)  # noqa: S310 — https only, fixed host (checked above)
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{tok}".encode()).decode())
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310  # nosec B310
        b = r.read()
    return json.loads(b) if b else {}


def fetch(sid, tok):
    return _call(API.format(sid=sid) + ".json?" + urllib.parse.urlencode({"PageSize": 50}), sid, tok).get("messages") or []


def drop_remote(sid, tok, msid):
    """Delete one carried-over message at the provider. → True when it is gone."""
    if not MSG_RX.match(str(msid or "")):
        return False
    try:
        _call(API.format(sid=sid) + f"/{msid}.json", sid, tok, "DELETE")
        return True
    except (OSError, ValueError):
        return False


def who(cfg, w, num):
    """A number → a person of the team chat, only from whatsapp_bridge.numbers."""
    pid = w["numbers"].get(norm(num) or "-")
    return pid if pid and pid in TC.people(cfg) else None


def target(cfg, w, pid):
    """The person's crew conversation, else «Whole team»."""
    TC.sync(cfg)
    team = TC.people(cfg)[pid].get("team")
    if w["to"] == "team" and team:
        cv = TC.conv(cfg, "t-" + TC._h("team|" + team))
        if cv and TC.can_see(cfg, pid, cv):
            return cv["id"]
    return "all"


def step(cfg, w, msgs, st, remote_delete=None):
    """One pass over the provider's list. → (carried, not accepted, skipped). `st` is changed in place."""
    seen = set(st.get("seen") or [])
    first = not st.get("started")
    moved = alien = skipped = 0
    for m in reversed(list(msgs or [])):                   # oldest first
        if not isinstance(m, dict):
            continue
        msid = str(m.get("sid") or "")
        if not MSG_RX.match(msid) or msid in seen:
            continue
        seen.add(msid)
        st.setdefault("seen", []).append(msid)
        if first:                                          # what came before the first run stays where it is
            continue
        if m.get("direction") != "inbound" or not str(m.get("from") or "").startswith("whatsapp:"):
            continue
        pid = who(cfg, w, m.get("from"))
        if not pid:
            alien += 1
            continue
        body = str(m.get("body") or "").strip()
        try:
            media = int(m.get("num_media") or 0)
        except (TypeError, ValueError):
            media = 0
        if media:
            note = NO_FILE.get(C.lang_of(cfg)) or NO_FILE["en"]
            body = (body + "\n" if body else "") + note
        if not body:
            skipped += 1
            continue
        mid, _why = TC.post(cfg, pid, target(cfg, w, pid), MARK + body)
        if not mid:
            skipped += 1
            continue
        moved += 1
        if remote_delete and w["delete_at_provider"]:
            remote_delete(msid)
    st["started"] = True
    st["not_accepted"] = int(st.get("not_accepted") or 0) + alien
    return moved, alien, skipped


def check(cfg):
    w = wcfg(cfg)
    sid, tok = keys()
    out = [f"enabled: {w['enabled']} · numbers listed: {len([v for v in w['numbers'].values() if v])} · team chat on: {TC.enabled(cfg)}"]
    if not (SID_RX.match(sid or "") and tok):
        out.append("keys: not found — python3 scripts/secret_store.py set FLOKTRON_WA_SID, then FLOKTRON_WA_TOKEN")
        return 1, out
    try:
        n = len(fetch(sid, tok))
    except (OSError, ValueError) as e:
        out.append("provider: no answer — " + secret_store.redact(str(e)[:80], sid, tok))
        return 1, out
    out.append(f"provider: answers · messages in its list: {n} (nothing was carried over)")
    return 0, out


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cfg = C.load_cfg()
    if "--check" in a:
        code, lines = check(cfg)
        print("\n".join(lines))
        return code
    w = wcfg(cfg)
    if not w["enabled"]:
        print("The bridge is off (whatsapp_bridge.enabled: false).")
        return 0
    if not TC.enabled(cfg):
        print("The team chat is off (channels.chat.enabled) — there is nowhere to carry a message.")
        return 1
    sid, tok = keys()
    if not (SID_RX.match(sid or "") and tok):
        print("No keys in the system store: python3 scripts/secret_store.py set FLOKTRON_WA_SID, then FLOKTRON_WA_TOKEN")
        return 1
    print(f"WhatsApp → team chat. A check every {w['every_sec']} s. Stop: Ctrl+C.")
    while True:
        try:
            st = _load(cfg)
            mv, al, sk = step(cfg, w, fetch(sid, tok), st, lambda x: drop_remote(sid, tok, x))
            _save(cfg, st)
            if mv or al or sk:
                print(time.strftime("%H:%M:%S"), f"carried over: {mv} · from numbers not listed (not accepted): {al} · skipped: {sk}")
        except (OSError, ValueError) as e:
            print(time.strftime("%H:%M:%S"), "pause:", secret_store.redact(str(e)[:80], sid, tok))
        except KeyboardInterrupt:
            return 0
        if "--once" in a:
            return 0
        try:
            time.sleep(w["every_sec"])
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())
