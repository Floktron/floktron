# -*- coding: utf-8 -*-
"""FLOKTRON · agent_door.py — the one door for outside agents: MCP over HTTP (TEST, not released).

A separate small process, not part of the page /m: it listens on 127.0.0.1 only; a tunnel in front lets through the
path /agents/mcp and nothing else. If it stops or is flooded, the bot, the page and work time go on.

Protocol: Model Context Protocol, Streamable HTTP, answered as plain JSON (no stream, no session): `initialize`,
`ping`, `tools/list`, `tools/call`; notifications get 202. Every request carries its key: `Authorization: Bearer fka_…`.
The key is checked on every call (scripts/agents.py), so `off` or a new key stops an agent at the next call.

Limits: body ≤ 64 KB; per agent `agents.limits.per_min` / `per_day`; 10 wrong keys from one address → that address
waits 15 minutes. No AI, no outgoing network.

    python3 scripts/agent_door.py serve [--port 8766]
"""
import collections
import hashlib
import hmac
import json
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import agents as A  # noqa: E402

PATH = "/agents/mcp"
BODY_MAX = 320 * 1024                 # a 200 KB document in base64 and its envelope
HOOK = re.compile(r"/agents/hook/(AG-\d{4,9})")
HOOK_SKEW = 300                       # a signed call is good for five minutes, once
VERSIONS = ("2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26")
BAD_MAX, BAD_WAIT = 10, 15 * 60
BAD_KEEP = 5000                       # addresses remembered
UNKNOWN_MAX = 200                     # journal lines an hour about callers without a right key; more are only counted
REQUEST_MAX = 20                      # seconds for one request from the first byte to the answer
OPEN_MAX = 64                         # requests at the same time
SCHEMAS = {
    "whoami": {"type": "object", "properties": {}, "additionalProperties": False},
    "hours_propose": {"type": "object", "additionalProperties": False, "required": ["person", "date", "start", "end"],
                      "properties": {"person": {"type": "string", "description": "the person's name as the manager gave it"},
                                     "date": {"type": "string", "description": "YYYY-MM-DD"},
                                     "start": {"type": "string", "description": "HH:MM"},
                                     "end": {"type": "string", "description": "HH:MM, after start"},
                                     "note": {"type": "string", "description": "optional, up to 200 characters"}}},
    "document_drop": {"type": "object", "additionalProperties": False, "required": ["name", "data_b64"],
                      "properties": {"name": {"type": "string", "description": "file name ending with .pdf, .png or .jpg"},
                                     "kind": {"type": "string", "enum": ["invoice", "receipt", "delivery", "other"]},
                                     "note": {"type": "string", "description": "optional, up to 200 characters"},
                                     "data_b64": {"type": "string", "description": "the file in base64, up to 200 KB"}}},
    "task_propose": {"type": "object", "additionalProperties": False, "required": ["person", "text"],
                     "properties": {"person": {"type": "string"}, "text": {"type": "string", "description": "3–400 characters"},
                                    "due": {"type": "string", "description": "YYYY-MM-DD, optional"}}},
}


class Door:
    def __init__(self, cfg, data=None, clock=time.time):
        self.cfg, self.data, self.clock = cfg, data, clock
        self.calls = collections.defaultdict(collections.deque)      # agent → times of calls in the last day
        self.bad = {}                                                 # address → [wrong keys, wait until]
        self.seen = {}                                                # signature of a webhook call → when (no replay)
        self.refusals = collections.defaultdict(collections.deque)   # agent → times of refused proposals in the last hour
        self.unknown = [0, 0]                                         # since when, how many
        self.lock = threading.Lock()

    # -- limits
    def blocked(self, ip):
        with self.lock:
            n, until = self.bad.get(ip, (0, 0))
            return until > self.clock()

    def wrong_key(self, ip):
        with self.lock:
            n, until = self.bad.get(ip, (0, 0))
            n += 1
            if len(self.bad) >= BAD_KEEP and ip not in self.bad:
                now = self.clock()
                self.bad = {k: v for k, v in self.bad.items() if v[1] > now}
                if len(self.bad) >= BAD_KEEP:
                    self.bad.clear()
            self.bad[ip] = (0, self.clock() + BAD_WAIT) if n >= BAD_MAX else (n, until)

    def stranger(self, **row):
        """A journal line about a caller without a right key — a stranger must not be able to fill the disk with them."""
        with self.lock:
            if self.clock() - self.unknown[0] >= 3600:
                self.unknown = [self.clock(), 0]
            self.unknown[1] += 1
            n = self.unknown[1]
        if n <= UNKNOWN_MAX:
            if n == UNKNOWN_MAX:
                row["result"] = str(row.get("result", "")) + " (more in this hour are not written)"
            A.journal(self.cfg, self.data, **row)

    def over_limit(self, aid):
        lim, t = A.limits(self.cfg), self.clock()
        with self.lock:
            q = self.calls[aid]
            while q and q[0] < t - 86400:
                q.popleft()
            if len(q) >= lim["per_day"] or sum(1 for x in q if x > t - 60) >= lim["per_min"]:
                return True
            q.append(t)
            return False

    def refused(self, aid):
        """An agent that keeps asking for what it may not have is broken or in other hands: after `refuse_max` refusals
        in an hour the door switches it off, and only the manager switches it on again. Counts only calls that came
        with the right key or signature — a stranger cannot switch somebody's agent off."""
        lim, t = A.limits(self.cfg)["refuse_max"], self.clock()
        with self.lock:
            q = self.refusals[aid]
            q.append(t)
            while q and q[0] < t - 3600:
                q.popleft()
            if len(q) < lim:
                return False
            q.clear()
        A.set_state(self.cfg, aid, "off", self.data, why=f"switched off by the door: {lim} refusals in an hour")
        return True

    # -- one request
    def handle(self, headers, body, ip):
        """→ (status, dict or None). `headers` — a dict with lower-case names."""
        auth = headers.get("authorization", "")
        key = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        aid, agent = A.who_is(self.cfg, key, self.data)
        if not aid:          # a right key passes even when others at the same address (one cloud platform) sent wrong ones
            if self.blocked(ip):
                return 429, {"error": "too many wrong keys from this address — wait"}
            self.wrong_key(ip)
            self.stranger(agent=A.owner_of(self.cfg, key, self.data) if key else "?", dir="in", what="call",
                          result="refused: " + agent)
            return 401, {"error": "unauthorized"}
        if self.over_limit(aid):
            A.journal(self.cfg, self.data, agent=aid, dir="in", what="call", result="refused: limit")
            return 429, {"error": "too many calls — slow down"}
        A.touch(self.cfg, aid, self.data)
        try:
            msg = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return 400, rpc_err(None, -32700, "parse error")
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return 400, rpc_err(msg.get("id") if isinstance(msg, dict) else None, -32600, "invalid request (one message per request)")
        mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
        if not isinstance(params, dict):
            return 400, rpc_err(None, -32602, "params must be an object")
        if "id" not in msg:                                          # a notification: nothing to answer
            return 202, None
        if method == "initialize":
            v = params.get("protocolVersion")
            ci = params.get("clientInfo") if isinstance(params.get("clientInfo"), dict) else {}
            A.journal(self.cfg, self.data, agent=aid, dir="in", what="hello",
                      client=A.clean(f"{ci.get('name', '?')} {ci.get('version', '')}".strip(), 60))
            return 200, rpc_ok(mid, {"protocolVersion": v if v in VERSIONS else VERSIONS[0],
                                     "capabilities": {"tools": {"listChanged": False}},
                                     "serverInfo": {"name": "floktron-agent-door", "version": "test"},
                                     "instructions": "Proposals only. Nothing you send is written until a person of the "
                                                     "company accepts it."})
        if method == "ping":
            return 200, rpc_ok(mid, {})
        if method == "tools/list":
            mine = ["whoami"] + sorted(agent["rights"])
            A.journal(self.cfg, self.data, agent=aid, dir="in", what="list", result=", ".join(mine))
            return 200, rpc_ok(mid, {"tools": [{"name": t, "description": A.TOOLS[t], "inputSchema": SCHEMAS[t]} for t in mine]})
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            if not isinstance(name, str) or name not in A.TOOLS or not isinstance(args, dict):
                return 200, rpc_err(mid, -32602, "unknown tool")
            if name == "whoami":
                txt = (f"{aid} «{agent['name']}» of {agent['org']}; key valid until {agent['until']}; rights: "
                       + ("; ".join(f"{t} for {', '.join(p)}" for t, p in sorted(agent["rights"].items())) or "nothing"))
                return 200, rpc_ok(mid, tool_text(txt))
            ok, txt = A.propose(self.cfg, aid, name, args, self.data)
            if not ok and txt not in A.BUSY and self.refused(aid):
                txt += " — this agent is now switched off; its owner should talk to the company"
            return 200, rpc_ok(mid, tool_text(txt, error=not ok))
        return 200, rpc_err(mid, -32601, "method not found")


def _hook(self, aid, headers, body, ip):
    """The second door, for a platform that cannot speak MCP: POST /agents/hook/AG-0001 with
        X-Floktron-Timestamp: <unix seconds>     X-Floktron-Signature: hex HMAC-SHA256(secret, timestamp + "." + body)
    and the body {"tool": "...", "args": {...}}. The same tools, rights, quarantine and journal; no key travels."""
    agent, why = A.by_id(self.cfg, aid, self.data)
    ts, sig = headers.get("x-floktron-timestamp", ""), headers.get("x-floktron-signature", "").lower()
    secret = A.hook_secret(self.cfg, aid, self.data) if agent else ""
    good = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest() if secret else ""
    if not agent or not secret or not ts.isdigit() or not hmac.compare_digest(good, sig):
        if self.blocked(ip):
            return 429, {"error": "too many wrong signatures from this address — wait"}
        self.wrong_key(ip)
        self.stranger(agent=aid if agent or why != "unknown agent" else "?", dir="in", what="hook",
                      result="refused: " + (why or ("no hook secret" if not secret else "wrong signature")))
        return 401, {"error": "unauthorized"}
    now = self.clock()
    with self.lock:
        for k in [k for k, t in self.seen.items() if t < now - 2 * HOOK_SKEW]:
            del self.seen[k]
        old = abs(now - int(ts)) > HOOK_SKEW
        again = sig in self.seen
        if not old and not again:
            self.seen[sig] = now
    if old or again:
        A.journal(self.cfg, self.data, agent=aid, dir="in", what="hook", result="refused: " + ("old call" if old else "sent twice"))
        return 401, {"error": "old or repeated call"}
    if self.over_limit(aid):
        A.journal(self.cfg, self.data, agent=aid, dir="in", what="hook", result="refused: limit")
        return 429, {"error": "too many calls — slow down"}
    A.touch(self.cfg, aid, self.data)
    try:
        msg = json.loads(body.decode("utf-8"))
        tool, args = msg["tool"], msg.get("args") or {}
    except (ValueError, UnicodeDecodeError, KeyError, TypeError, RecursionError):
        return 400, {"error": 'body: {"tool": "...", "args": {...}}'}
    if not isinstance(tool, str) or tool not in A.TOOLS or tool in A.FREE or not isinstance(args, dict):
        return 400, {"error": "unknown tool"}
    ok, txt = A.propose(self.cfg, aid, tool, args, self.data)
    if not ok and txt not in A.BUSY and self.refused(aid):
        txt += " — this agent is now switched off; its owner should talk to the company"
    return (200 if ok else 422), {"ok": ok, "message": txt}


Door.hook = _hook


def rpc_ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def rpc_err(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def tool_text(text, error=False):
    return {"content": [{"type": "text", "text": text}], "isError": bool(error)}


def make_handler(door):
    class H(BaseHTTPRequestHandler):
        server_version = "floktron"
        sys_version = ""

        def log_message(self, *a):          # no access log with addresses on disk; the journal keeps what matters
            pass

        def _send(self, status, obj):
            raw = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            if obj is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if raw:
                self.wfile.write(raw)

        def _ip(self):
            return self.headers.get("CF-Connecting-IP") or self.client_address[0]

        def do_POST(self):
            path = self.path.split("?")[0]
            hk = HOOK.fullmatch(path)
            if path != PATH and not hk:
                return self._send(404, {"error": "not found"})
            if self.headers.get("Origin"):         # a page in somebody's browser, not an agent's server: never
                return self._send(403, {"error": "this door is not for browsers"})
            if not hk and not (self.headers.get("Content-Type") or "").lower().startswith("application/json"):
                return self._send(415, {"error": "Content-Type: application/json"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0 or n > BODY_MAX:
                return self._send(413, {"error": "too large"})
            body = self.rfile.read(n)
            hd = {k.lower(): v for k, v in self.headers.items()}
            try:
                status, obj = door.hook(hk.group(1), hd, body, self._ip()) if hk else door.handle(hd, body, self._ip())
            except TimeoutError:
                status, obj = 503, {"error": "busy — try again"}
            except Exception as e:  # noqa: BLE001 — a request nobody foresaw is refused, the door stays open
                print(f"agent door: a request was refused ({type(e).__name__})", file=sys.stderr)
                status, obj = 500, {"error": "this request could not be handled"}
            self._send(status, obj)

        def do_GET(self):                     # no server-to-client stream in this door
            self._send(405 if self.path.split("?")[0] == PATH else 404, {"error": "use POST"})

        do_DELETE = do_GET

    return H


class Server(ThreadingHTTPServer):
    """At most OPEN_MAX requests at a time, each at most REQUEST_MAX seconds in all — a caller that opens connections
    and sends a byte now and then holds a place for that time and no longer."""
    daemon_threads = True

    def __init__(self, *a, **k):
        self.places = threading.BoundedSemaphore(OPEN_MAX)
        super().__init__(*a, **k)

    def process_request(self, request, client_address):
        if not self.places.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.places.release()
            raise

    def process_request_thread(self, request, client_address):
        def late():
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        t = threading.Timer(REQUEST_MAX, late)
        t.daemon = True
        t.start()
        try:
            super().process_request_thread(request, client_address)
        finally:
            t.cancel()
            self.places.release()

    def handle_error(self, request, client_address):      # a broken connection is not an event
        pass


def serve(cfg, port=None, data=None):
    port = int(port or (cfg.get("agents") or {}).get("port") or 8766)
    httpd = Server(("127.0.0.1", port), make_handler(Door(cfg, data)))
    print(f"agent door: http://127.0.0.1:{port}{PATH} (only this path; put a tunnel in front of it)")
    httpd.serve_forever()


if __name__ == "__main__":
    import argparse
    import utf8_console  # noqa: F401
    ap = argparse.ArgumentParser(description="FLOKTRON · the door for outside agents (MCP over HTTP, TEST)")
    ap.add_argument("cmd", choices=["serve"])
    ap.add_argument("--port", type=int)
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default="")
    ap.add_argument("--on", action="store_true", help="TEST: open the door without agents.enabled in config.yaml")
    a = ap.parse_args()
    conf = {}
    if os.path.exists(a.config):
        import yaml
        with open(a.config, encoding="utf-8") as fh:
            conf = yaml.safe_load(fh) or {}
        conf["_path"] = a.config
    if a.data:
        conf.setdefault("telegram", {})["data_dir"] = a.data
    if not a.on and not (conf.get("agents") or {}).get("enabled"):
        sys.exit("agents: off (config.yaml → agents.enabled: true to open the door)")
    serve(conf, a.port, a.data or None)
