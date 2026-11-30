# -*- coding: utf-8 -*-
"""FLOKTRON · load_test.py — a company of N people (default 50 workers + manager, head, 3 crew leaders) on the person
page /m and the team chat, on THIS computer, with fictional data only (TEST · FICTIONAL). No network, no real config:
a temporary folder, a server on 127.0.0.1, deleted at the end. docs/LOAD_TEST.md.

    python3 scripts/load_test.py                      # every scenario, about 4 minutes, prints a table
    python3 scripts/load_test.py --only rush,forge    # some of them
    python3 scripts/load_test.py --seconds 20 --workers 80 --json

Scenarios:
  office   everyone with the team chat open (it asks every 4 s), the counter every 30 s, the page every 90 s, a message a minute
  rush     08:00 — every worker taps «Start» in the same second
  phones   as office, but from outside (through the tunnel), each phone its own address — the guard with its defaults
  wifi     as phones, but the whole crew on one site Wi-Fi (one address)
  year     office with a year of presses in the journal (180 000 lines)
  forge    a worker «presses» the manager's decision on a lead (prospect:P-0001) from their own page
The server runs in its own process (as in real use), the phones in this one. Numbers depend on the computer."""
import argparse
import http.client
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
HOST = "tasks.fictional.example"

SERVER = r'''
import datetime, json, os, sys
sys.path.insert(0, sys.argv[1])
import channels as C, channels_web as CW, page_guard as PG, passkey as PK, team_chat as TC
base, mode, lines, workers = sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
port, public = int(sys.argv[6]), sys.argv[7]
PG.notify = lambda cfg, text, buttons=None: ""                      # no Telegram
PK.Passkeys.enabled = lambda self, pid: True                       # TEST: everyone has signed in with Face ID
PK.Passkeys.locked = lambda self, h, u: False
people = {"boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True, "time": True},
          "head": {"name": "Marta TEST (fictional)", "channel": "web", "chat": True, "role": "head", "reports_to": "boss", "time": True, "tasks": False}}
for c in range(3):
    people[f"lead{c}"] = {"name": f"Lead{c} TEST", "channel": "web", "chat": True, "role": "lead", "team": f"Site{c} TEST", "reports_to": "head", "time": True, "tasks": False}
for i in range(workers):
    people[f"w{i}"] = {"name": f"Worker{i} TEST", "channel": "web", "chat": True, "team": f"Site{i % 3} TEST", "reports_to": f"lead{i % 3}", "time": True, "tasks": False}
data = os.path.join(base, "data")
cfg = {"_path": os.path.join(base, "config.yaml"), "_outbox": os.path.join(base, "out"), "company": {"language": "en", "name": "FICTIONAL SIA TEST"},
       "telegram": {"data_dir": data, "manager_chat_ids": ["111"]},
       "worktime": {"enabled": True, "file": os.path.join(data, "worktime.jsonl")},
       "channels": {"enabled": True, "people": people,
                    "web": {"port": 0, "public_url": public, "guard": {} if mode == "tunnel" else {"enabled": False}, "passkey": {"required": False}},
                    "chat": {"enabled": True, "dir": os.path.join(base, "chat")}}}
os.makedirs(cfg["_outbox"], exist_ok=True); os.makedirs(data, exist_ok=True)
TC.sync(cfg)
P = C.people(cfg)
if lines:
    with open(C.paths(cfg)["actions"], "w", encoding="utf-8") as f:
        d0 = datetime.datetime.now() - datetime.timedelta(days=365)
        for n in range(lines):
            ts = (d0 + datetime.timedelta(seconds=n * 31536000 // lines)).strftime("%Y-%m-%d %H:%M")
            f.write(json.dumps({"ts": ts, "chat": "web", "by": "web", "person": f"w{n % workers}", "kind": "chat", "key": f"c-{n:010x}", "ans": "y"}) + "\n")
srv = CW.server(cfg, port=port)
conv = {p: ("t-" + TC._h("team|" + people[p]["team"])) if people[p].get("team") else "all" for p in P}
with open(os.path.join(base, "info.json"), "w") as f:
    json.dump({"port": srv.server_address[1], "keys": {p: u["key"] for p, u in P.items()}, "conv": conv}, f)
srv.serve_forever()
'''


class Run:
    def __init__(self, mode, lines, workers, port=0, public_url="", url=""):
        self.url = url.rstrip("/")
        self.base = tempfile.mkdtemp(prefix="floktron_load_TEST_")
        self.workers = workers
        with open(os.path.join(self.base, "server.py"), "w", encoding="utf-8") as f:
            f.write(SERVER)
        self.proc = subprocess.Popen([sys.executable, os.path.join(self.base, "server.py"), HERE, self.base, mode, str(lines), str(workers),
                                      str(port), public_url or self.url or "https://" + HOST],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        info = os.path.join(self.base, "info.json")
        for _ in range(300):
            if os.path.exists(info):
                break
            if self.proc.poll() is not None:
                raise SystemExit("load test server did not start: " + self.proc.stderr.read().decode()[-500:])
            time.sleep(0.1)
        time.sleep(0.2)
        with open(info) as f:
            self.info = json.load(f)
        self.stats, self.lock = {}, threading.Lock()

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.base, ignore_errors=True)

    def req(self, who, method, path, body=None, ip=None, tag=None):
        h = {"Host": HOST if ip else "127.0.0.1", "Cookie": "fk_k=" + self.info["keys"][who]}
        if self.url:                       # through a real tunnel: the tunnel adds its own headers, the address is this computer's
            h["Host"] = urllib.parse.urlsplit(self.url).hostname
        elif ip:
            h.update({"Cf-Ray": "load-test", "Cf-Connecting-Ip": ip})
        if method == "POST" or "/chat/" in path:
            h["X-Floktron-Key"] = self.info["keys"][who]
        if method == "POST":
            h["Content-Type"] = "application/json"
        t0 = time.perf_counter()
        try:
            cn = (http.client.HTTPSConnection(h["Host"], timeout=30) if self.url
                  else http.client.HTTPConnection("127.0.0.1", self.info["port"], timeout=30))
            cn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
            r = cn.getresponse()
            r.read()
            st = str(r.status)
            cn.close()
        except Exception as e:  # noqa: BLE001 — counted, not hidden
            st = "error:" + type(e).__name__
        ms = (time.perf_counter() - t0) * 1000
        with self.lock:
            s = self.stats.setdefault(tag or path.split("?")[0], {"ms": [], "codes": {}})
            s["ms"].append(ms)
            s["codes"][st] = s["codes"].get(st, 0) + 1
        return st

    def phones(self, seconds, ip_of, post_every=60, rush=False):
        everyone = [f"w{i}" for i in range(self.workers)] + ["boss", "head", "lead0", "lead1", "lead2"]
        end = time.time() + seconds

        def phone(i, who):
            cid, ip = self.info["conv"][who], ip_of(i)
            time.sleep(random.random() * 4)
            badge = page = 0
            nxt = time.time() + random.random() * post_every
            while time.time() < end:
                now = time.time()
                self.req(who, "GET", f"/m/chat/poll?id={cid}&after=0", ip=ip, tag="chat poll (every 4 s)")
                if now >= badge:
                    self.req(who, "GET", "/m/chat/n", ip=ip, tag="counter (every 30 s)")
                    badge = now + 30
                if now >= page:
                    self.req(who, "GET", "/m", ip=ip, tag="page /m (every 90 s)")
                    page = now + 90
                if now >= nxt:
                    self.req(who, "POST", "/m/chat/send", {"id": cid, "text": f"TEST · FICTIONAL message from {who}"}, ip=ip, tag="send a message")
                    nxt = now + post_every
                time.sleep(max(0.0, 4 - (time.time() - now)))

        def start_all():
            time.sleep(seconds / 3)
            ts = [threading.Thread(target=self.req, args=(f"w{i}", "POST", "/m/time", {"action": "start", "at": int(time.time() * 1000)}, ip_of(i),
                                                         "«Start», all workers in one second")) for i in range(self.workers)]
            [t.start() for t in ts]
            [t.join() for t in ts]
        th = [threading.Thread(target=phone, args=(i, w)) for i, w in enumerate(everyone)]
        if rush:
            th.append(threading.Thread(target=start_all))
        [t.start() for t in th]
        [t.join() for t in th]

    def table(self):
        out = {}
        for k, s in self.stats.items():
            ms = sorted(s["ms"])
            ok = sum(v for c, v in s["codes"].items() if c.startswith("2"))
            out[k] = {"requests": len(ms), "ok": ok, "refused": len(ms) - ok, "p50_ms": round(ms[len(ms) // 2]),
                      "p95_ms": round(ms[max(0, int(len(ms) * .95) - 1)]), "max_ms": round(ms[-1]), "codes": s["codes"]}
        return out


def forge(workers):
    r = Run("local", 0, workers)
    try:
        st = r.req(f"w{min(7, workers - 1)}", "POST", "/m/act", {"k": "prospect:P-0001", "ans": "n"}, tag="worker «presses» the manager's lead decision")
        return r.table(), st
    finally:
        r.close()


def scenario(name, seconds, workers):
    if name == "forge":
        t, st = forge(workers)
        return t, ("PASS" if st == "403" else "FAIL") + f" — answer {st} (403 = refused)"
    mode = "tunnel" if name in ("phones", "wifi") else "local"
    r = Run(mode, 180000 if name == "year" else 0, workers)
    try:
        ip = {"phones": lambda i: f"198.51.100.{10 + i % 240}", "wifi": lambda i: "198.51.100.7"}.get(name, lambda i: None)
        r.phones(seconds, ip, rush=name in ("rush", "phones", "wifi"))
        t = r.table()
    finally:
        r.close()
    refused = sum(v["refused"] for v in t.values())
    p95 = max(v["p95_ms"] for v in t.values())
    verdict = "PASS" if refused == 0 and p95 < 2000 else "FAIL"
    return t, f"{verdict} — refused {refused}, slowest p95 {p95} ms"


def tunnel_run(a):
    """The phones through a real test tunnel. Every phone comes from this computer's one address — like a crew on one
    site Wi-Fi. Never point it at a real installation: the server here is the fictional one, on --port."""
    if not a.port:
        raise SystemExit("--url needs --port (the port the test tunnel points at)")
    r = Run("tunnel", 0, a.workers, port=a.port, url=a.url)
    try:
        r.phones(a.seconds, lambda i: "tunnel", rush=True)
        t = r.table()
    finally:
        r.close()
    refused = sum(v["refused"] for v in t.values())
    verdict = ("PASS" if refused == 0 else "FAIL") + f" — refused {refused}, slowest p95 {max(v['p95_ms'] for v in t.values())} ms"
    print(json.dumps({"tunnel": {"verdict": verdict, "table": t}}, ensure_ascii=False, indent=1) if a.json else f"== tunnel ({a.url}): {verdict}")
    if not a.json:
        for k, v in t.items():
            print(f"   {k:<44} {v['requests']:>5} req · ok {v['ok']:>5} · refused {v['refused']:>4} · p50 {v['p50_ms']:>5} ms · p95 {v['p95_ms']:>6} ms · codes {v['codes']}")
    return 1 if refused else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON load test — fictional company, this computer only")
    ap.add_argument("--only", default="office,rush,phones,wifi,year,forge")
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--workers", type=int, default=50)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--port", type=int, default=0, help="with --url: the fixed 127.0.0.1 port your test tunnel points at")
    ap.add_argument("--url", default="", help="a test tunnel to --port (e.g. cloudflared tunnel --url http://127.0.0.1:PORT): "
                                               "the phones go through it — the real tunnel, the guard with its defaults")
    a = ap.parse_args(argv)
    if a.url:
        return tunnel_run(a)
    res, bad = {}, 0
    for name in [x.strip() for x in a.only.split(",") if x.strip()]:
        t, verdict = scenario(name, a.seconds, a.workers)
        res[name] = {"verdict": verdict, "table": t}
        bad += verdict.startswith("FAIL")
        if not a.json:
            print(f"\n== {name}: {verdict}  (TEST · FICTIONAL, {a.workers} workers + 5 managers, {a.seconds:g} s)")
            for k, v in t.items():
                print(f"   {k:<44} {v['requests']:>5} req · ok {v['ok']:>5} · refused {v['refused']:>4} · p50 {v['p50_ms']:>5} ms · p95 {v['p95_ms']:>6} ms · max {v['max_ms']:>6} ms")
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
