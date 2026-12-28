# -*- coding: utf-8 -*-
"""FLOKTRON · load_test.py — a company of N people (default 50 workers + manager, head, crew leaders) on the person
page /m, the team chat, tasks, work time and the Telegram bot, on THIS computer, with fictional data only
(TEST · FICTIONAL). No network, no real config: a temporary folder, a server on 127.0.0.1, deleted at the end.
docs/LOAD_TEST.md.

    python3 scripts/load_test.py                          # the 50-people scenarios, about 4 minutes, prints a table
    python3 scripts/load_test.py --only rush,forge        # some of them
    python3 scripts/load_test.py --workers 250 --only day,bot --seconds 60
    python3 scripts/load_test.py --steps 50,100,150,250 --only day   # the same day for growing companies

Scenarios:
  office   everyone with the team chat open (it asks every 4 s), the counter every 30 s, the page every 90 s, a message a minute
  rush     08:00 — every worker taps «Start» in the same second
  phones   as office, but from outside (through the tunnel), each phone its own address — the guard with its defaults
  wifi     as phones, but the whole crew on one site Wi-Fi (one address)
  year     office with a year of presses in the journal (180 000 lines)
  forge    a worker «presses» the manager's decision on a lead (prospect:P-0001) from their own page
  day      0.69.2: a working day at once — office + «Start» in one second + task buttons (10 tasks each in the feed) +
           «Pause» / «End» + crew leaders writing more, from outside with the guard on (one Wi-Fi per crew)
  bot      0.69.2: the Telegram bot — every worker presses «Start» and a task button at the same minute; the bot answers
           one press after another, so the last person waits for all the others (Telegram itself is simulated)
The server runs in its own process (as in real use); the phones run in several processes of their own (--procs), so the
phones do not slow down each other. Numbers depend on the computer."""
import argparse
import http.client
import json
import multiprocessing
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
TASKS_EACH = 10              # «day»: tasks in each worker's feed (the last two weeks)

SERVER = r"""
import datetime, json, os, sys
sys.path.insert(0, sys.argv[1])
import channels as C, channels_web as CW, page_guard as PG, passkey as PK, team_chat as TC
base, mode, lines, workers = sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
port, public, tasks = int(sys.argv[6]), sys.argv[7], int(sys.argv[8])
PG.notify = lambda cfg, text, buttons=None: ""                      # no Telegram
PK.Passkeys.enabled = lambda self, pid: True                       # TEST: everyone has signed in with Face ID
PK.Passkeys.locked = lambda self, h, u: False
crews = max(3, round(workers / 20))                                 # 0.69.2: a crew of about 20 with its own leader
people = {"boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True, "time": True},
          "head": {"name": "Marta TEST (fictional)", "channel": "web", "chat": True, "role": "head", "reports_to": "boss", "time": True, "tasks": False}}
for c in range(crews):
    people[f"lead{c}"] = {"name": f"Lead{c} TEST", "channel": "web", "chat": True, "role": "lead", "team": f"Site{c} TEST", "reports_to": "head", "time": True, "tasks": False}
for i in range(workers):
    people[f"w{i}"] = {"name": f"Worker{i} TEST", "channel": "web", "chat": True, "team": f"Site{i % crews} TEST", "reports_to": f"lead{i % crews}",
                       "time": True, "tasks": bool(tasks)}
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
if tasks:                                                           # «day»: each worker has tasks of the last two weeks in the feed
    now = datetime.datetime.now()
    with open(C.paths(cfg)["feed"], "w", encoding="utf-8") as f:
        for n in range(tasks):
            for i in range(workers):
                k = f"T{i}-{n}"
                f.write(json.dumps({"id": f"{i:05x}{n:05x}", "ts": (now - datetime.timedelta(hours=n * 30)).strftime("%Y-%m-%d %H:%M"), "person": f"w{i}",
                                    "text": f"TEST · FICTIONAL task {n} for Worker{i}: check the site", "buttons": [["✅", f"fk:task:{k}:y"], ["⛔", f"fk:task:{k}:n"]]}) + "\n")
srv = CW.server(cfg, port=port)
conv = {p: ("t-" + TC._h("team|" + people[p]["team"])) if people[p].get("team") else "all" for p in P}
with open(os.path.join(base, "info.json"), "w") as f:
    json.dump({"port": srv.server_address[1], "keys": {p: u["key"] for p, u in P.items()}, "conv": conv, "crews": crews, "pid": os.getpid()}, f)
srv.serve_forever()
"""


def _cpu_rss(pid):
    """(CPU seconds, memory in MB) of the server process — Linux /proc, otherwise ps (macOS)."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            x = f.read().rsplit(")", 1)[1].split()
        with open(f"/proc/{pid}/status") as f:
            rss = next(int(line.split()[1]) for line in f if line.startswith("VmRSS:"))
        return (int(x[11]) + int(x[12])) / os.sysconf("SC_CLK_TCK"), rss / 1024
    except (OSError, ValueError, IndexError, StopIteration):
        pass
    try:
        out = subprocess.run(["ps", "-o", "rss=,time=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout.split()
        t = out[1].replace("-", ":").split(":")
        sec = sum(float(v) * m for v, m in zip(reversed(t), (1, 60, 3600, 86400)))
        return sec, int(out[0]) / 1024
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None, None


def _ip(spec, i, crew):
    return {"each": f"198.51.100.{10 + i % 240}", "one": "198.51.100.7", "crew": f"203.0.113.{1 + crew % 250}", "tunnel": "tunnel"}.get(spec)


class Phones:
    """The phones of one process: the same requests as the page /m and the team chat make."""

    def __init__(self, info, url, stats):
        self.info, self.url, self.stats = info, url, stats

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
        data, size = b"", 0
        try:
            cn = (http.client.HTTPSConnection(h["Host"], timeout=30) if self.url
                  else http.client.HTTPConnection("127.0.0.1", self.info["port"], timeout=30))
            cn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
            r = cn.getresponse()
            data = r.read()
            size = len(data)
            st = str(r.status)
            cn.close()
        except Exception as e:  # noqa: BLE001 — counted, not hidden
            st = "error:" + type(e).__name__
        ms = (time.perf_counter() - t0) * 1000
        s = self.stats.setdefault(tag or path.split("?")[0], {"ms": [], "codes": {}, "kb": 0})
        s["ms"].append(ms)
        s["codes"][st] = s["codes"].get(st, 0) + 1
        s["kb"] = max(s["kb"], round(size / 1024))
        return st, data


def _phones_proc(info, url, who_list, t_start, seconds, ip_spec, post_every, rush, day, out_q):
    """One process with its share of the phones (several processes, so the phones do not slow down each other)."""
    stats = {}
    ph = Phones(info, url, stats)                 # dict updates under the GIL: one key per request, no lost counts
    end = t_start + seconds
    crews = info.get("crews", 3)

    def phone(i, who):
        cid = info["conv"][who]
        crew = int(who[1:]) % crews if who.startswith("w") else (int(who[4:]) if who.startswith("lead") else 0)
        ip = _ip(ip_spec, i, crew)
        time.sleep(max(0.0, t_start - time.time()) + random.random() * 4)
        badge = page = 0
        last = 0
        every = post_every / 3 if (day and who.startswith("lead")) else post_every       # crew leaders write more
        nxt = time.time() + random.random() * every
        presses = ([(t_start + seconds * (0.2 + 0.6 * random.random()), f"task:T{who[1:]}-{n}") for n in range(2)]
                   if day and who.startswith("w") else [])
        tmarks = []
        if day and who.startswith("w"):
            if random.random() < 0.3:
                tmarks.append((t_start + seconds * (0.5 + 0.2 * random.random()), "pause"))
            if random.random() < 0.3:
                tmarks.append((t_start + seconds * (0.75 + 0.2 * random.random()), "end"))
        while time.time() < end:
            now = time.time()
            st, data = ph.req(who, "GET", f"/m/chat/poll?id={cid}&after={last}", ip=ip, tag="chat poll (every 4 s)")
            if st == "200":
                try:
                    m = json.loads(data.decode("utf-8")).get("m") or []
                    last = max([last] + [x["id"] for x in m])
                except (ValueError, KeyError, TypeError):
                    pass
            if now >= badge:
                ph.req(who, "GET", "/m/chat/n", ip=ip, tag="counter (every 30 s)")
                badge = now + 30
            if now >= page:
                ph.req(who, "GET", "/m", ip=ip, tag="page /m (every 90 s)")
                page = now + 90
            if now >= nxt:
                ph.req(who, "POST", "/m/chat/send", {"id": cid, "text": f"TEST · FICTIONAL message from {who}"}, ip=ip, tag="send a message")
                nxt = now + every
            for x in [x for x in presses if x[0] <= now]:
                presses.remove(x)
                ph.req(who, "POST", "/m/act", {"k": x[1], "ans": "y"}, ip=ip, tag="task button ✅")
            for x in [x for x in tmarks if x[0] <= now]:
                tmarks.remove(x)
                ph.req(who, "POST", "/m/time", {"action": x[1], "at": int(time.time() * 1000)}, ip=ip, tag="«Pause» / «End»")
            time.sleep(max(0.0, 4 - (time.time() - now)))

    def start_all():
        time.sleep(max(0.0, t_start + seconds / 3 - time.time()))
        ws = [(i, w) for i, w in enumerate(who_list) if w[1].startswith("w")]
        ts = [threading.Thread(target=ph.req, args=(w, "POST", "/m/time", {"action": "start", "at": int(time.time() * 1000)},
                                                    _ip(ip_spec, i, int(w[1:]) % crews), "«Start», all workers in one second"))
              for i, w in [(x[0], x[1][1]) for x in ws]]
        [t.start() for t in ts]
        [t.join() for t in ts]
    th = [threading.Thread(target=phone, args=(i, w)) for i, w in who_list]
    if rush:
        th.append(threading.Thread(target=start_all))
    [t.start() for t in th]
    [t.join() for t in th]
    out_q.put(stats)


class Run:
    def __init__(self, mode, lines, workers, port=0, public_url="", url="", tasks=0):
        self.url = url.rstrip("/")
        self.base = tempfile.mkdtemp(prefix="floktron_load_TEST_")
        self.workers = workers
        with open(os.path.join(self.base, "server.py"), "w", encoding="utf-8") as f:
            f.write(SERVER)
        self.proc = subprocess.Popen([sys.executable, os.path.join(self.base, "server.py"), HERE, self.base, mode, str(lines), str(workers),
                                      str(port), public_url or self.url or "https://" + HOST, str(tasks)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        info = os.path.join(self.base, "info.json")
        for _ in range(600):
            if os.path.exists(info):
                break
            if self.proc.poll() is not None:
                raise SystemExit("load test server did not start: " + self.proc.stderr.read().decode()[-500:])
            time.sleep(0.1)
        time.sleep(0.2)
        with open(info) as f:
            self.info = json.load(f)
        self.stats = {}
        self.server = {}
        self._ph = Phones(self.info, self.url, self.stats)

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.base, ignore_errors=True)

    def req(self, who, method, path, body=None, ip=None, tag=None):
        return self._ph.req(who, method, path, body, ip, tag)[0]

    def phones(self, seconds, ip_spec=None, post_every=60, rush=False, day=False, procs=None):
        crews = self.info.get("crews", 3)
        everyone = [f"w{i}" for i in range(self.workers)] + ["boss", "head"] + [f"lead{c}" for c in range(crews)]
        procs = max(1, min(procs or min(4, os.cpu_count() or 1), len(everyone)))
        ctx = multiprocessing.get_context("spawn")
        q = ctx.Queue()
        t_start = time.time() + 3 + 0.4 * procs                 # every process starts the same second
        chunks = [[(i, w) for i, w in enumerate(everyone) if i % procs == n] for n in range(procs)]
        ps = [ctx.Process(target=_phones_proc, args=(self.info, self.url, ch, t_start, seconds, ip_spec, post_every, rush, day, q)) for ch in chunks]
        [p.start() for p in ps]
        cpu0, peak, samples = None, 0.0, []
        while time.time() < t_start + seconds + 1:
            c, m = _cpu_rss(self.info["pid"])
            if c is not None and time.time() >= t_start:
                cpu0 = (c, time.time()) if cpu0 is None else cpu0
                peak = max(peak, m)
                samples.append((c, time.time()))
            time.sleep(1)
        got = [q.get(timeout=120) for _ in ps]
        [p.join(30) for p in ps]
        for st in got:
            for k, v in st.items():
                s = self.stats.setdefault(k, {"ms": [], "codes": {}, "kb": 0})
                s["ms"] += v["ms"]
                s["kb"] = max(s["kb"], v["kb"])
                for c, n in v["codes"].items():
                    s["codes"][c] = s["codes"].get(c, 0) + n
        if cpu0 and samples:
            c1, t1 = samples[-1]
            busiest = max(((b[0] - a[0]) / max(0.001, b[1] - a[1]) for a, b in zip(samples, samples[1:])), default=0)
            self.server = {"cpu_avg_pct": round(100 * (c1 - cpu0[0]) / max(0.001, t1 - cpu0[1])), "cpu_peak_pct": round(100 * busiest),
                           "rss_peak_mb": round(peak), "phones": len(everyone), "client_procs": procs}

    def table(self):
        out = {}
        for k, s in self.stats.items():
            ms = sorted(s["ms"])
            ok = sum(v for c, v in s["codes"].items() if c.startswith("2"))
            out[k] = {"requests": len(ms), "ok": ok, "refused": len(ms) - ok, "p50_ms": round(ms[len(ms) // 2]),
                      "p95_ms": round(ms[max(0, int(len(ms) * .95) - 1)]), "max_ms": round(ms[-1]), "codes": s["codes"], "kb": s.get("kb", 0)}
        return out


def forge(workers):
    r = Run("local", 0, workers)
    try:
        st = r.req(f"w{min(7, workers - 1)}", "POST", "/m/act", {"k": "prospect:P-0001", "ans": "n"}, tag="worker «presses» the manager's lead decision")
        return r.table(), st
    finally:
        r.close()


class _FakeTelegram:
    """Telegram itself, simulated: each call waits rtt_ms (the trip to Telegram and back), nothing leaves the computer."""

    def __init__(self, rtt_ms):
        self.rtt, self.calls, self.done, self.t0 = rtt_ms / 1000, 0, [], time.perf_counter()
        self.lock = threading.Lock()

    def call(self, method, **p):
        with self.lock:
            self.calls += 1
            n = self.calls
        if self.rtt:
            time.sleep(self.rtt)
        with self.lock:
            self.done.append((time.perf_counter() - self.t0) * 1000)
        return {"message_id": n} if method != "getUpdates" else []


def bot_run(workers, rtt_ms=0, senders=None):
    """Every worker taps «Start» under the chat (the work-time keyboard) and ✅ on a task in the same minute. The bot reads
    the presses one after another; → how long the bot works per press and when the last person has the answer.
    senders=0 — the answers wait for each other (as before 0.69.2); None — the bot's own background senders."""
    sys.path.insert(0, os.path.join(HERE, "bot"))
    import telegram_bot as tb  # noqa: E402
    import worktime  # noqa: E402
    base = tempfile.mkdtemp(prefix="floktron_load_TEST_bot_")
    try:
        chats = [str(5550000 + i) for i in range(workers)]
        cfg = {"manager_chat_ids": ["111"], "team_chat_ids": chats, "strangers": "ignore",
               "_worktime": {"enabled": True, "file": os.path.join(base, "worktime.jsonl"),
                             "people": {c: f"Worker{i} TEST (fictional)" for i, c in enumerate(chats)}},
               "_company": {"language": "en", "name": "FICTIONAL SIA TEST"}}
        flow = {"start": "a", "steps": {"a": {"text": "TEST", "final": True}}}
        api = _FakeTelegram(rtt_ms)
        bot = tb.Bot(api, flow, cfg, tb.Store(data_dir=base))
        bot.voice_async = False
        bot.senders(tb.SENDERS if senders is None else senders)
        start = worktime.texts("en")["start"]
        ups, n = [], 0
        for i, c in enumerate(chats):
            n += 1
            ups.append({"update_id": n, "message": {"message_id": n, "date": int(time.time()), "chat": {"id": int(c), "type": "private"},
                                                    "from": {"id": int(c), "first_name": f"Worker{i}"}, "text": start}})
        for i, c in enumerate(chats):
            n += 1
            ups.append({"update_id": n, "callback_query": {"id": f"q{n}", "data": f"fk:task:T{i}-0:y", "from": {"id": int(c), "username": f"w{i}_test"},
                                                           "message": {"message_id": n, "chat": {"id": int(c), "type": "private"}, "text": "TEST · FICTIONAL task",
                                                                       "reply_markup": {"inline_keyboard": [[{"text": "✅", "callback_data": f"fk:task:T{i}-0:y"}]]}}}})
        api.t0 = t0 = time.perf_counter()
        c0 = time.process_time()
        for u in ups:
            bot.handle(u)
        read_ms = (time.perf_counter() - t0) * 1000
        cpu = (time.process_time() - c0) * 1000
        if getattr(bot, "_pool", None):
            bot._pool.shutdown(wait=True)
        done = sorted(api.done)
        wt = os.path.join(base, "worktime.jsonl")
        marks = sum(1 for _ in open(wt, encoding="utf-8")) if os.path.exists(wt) else 0
        acts = os.path.join(base, "task_actions.jsonl")
        acts_n = sum(1 for _ in open(acts, encoding="utf-8")) if os.path.exists(acts) else 0
        return {"presses": len(ups), "rtt_ms": rtt_ms, "senders": senders if senders is not None else tb.SENDERS,
                "cpu_ms_per_press": round(cpu / len(ups), 2), "all_read_ms": round(read_ms), "telegram_calls": api.calls,
                "first_answer_ms": round(done[0]) if done else 0, "half_answered_ms": round(done[len(done) // 2]) if done else 0,
                "last_answer_ms": round(done[-1]) if done else 0, "start_marks_written": marks, "task_presses_written": acts_n}
    finally:
        shutil.rmtree(base, ignore_errors=True)


def scenario(name, seconds, workers, procs=None):
    if name == "forge":
        t, st = forge(workers)
        return t, ("PASS" if st == "403" else "FAIL") + f" — answer {st} (403 = refused)"
    if name == "bot":
        res = {"Telegram 150 ms, one sender": bot_run(workers, 150, senders=0),
               "Telegram 150 ms, the bot's senders": bot_run(workers, 150)}
        ok = all(v["start_marks_written"] >= workers and v["task_presses_written"] >= workers for v in res.values())
        last = res["Telegram 150 ms, the bot's senders"]["last_answer_ms"]
        verdict = "PASS" if ok and last < 30000 else "FAIL"
        return res, f"{verdict} — every press written: {ok}; the last of {2 * workers} presses answered after {last / 1000:.1f} s (150 ms to Telegram)"
    mode = "tunnel" if name in ("phones", "wifi", "day") else "local"
    r = Run(mode, 180000 if name == "year" else 0, workers, tasks=TASKS_EACH if name == "day" else 0)
    try:
        ip = {"phones": "each", "wifi": "one", "day": "crew"}.get(name)
        r.phones(seconds, ip, rush=name in ("rush", "phones", "wifi", "day"), day=name == "day", procs=procs)
        t = r.table()
        if r.server:
            t["server"] = r.server
    finally:
        r.close()
    rows = [v for k, v in t.items() if k != "server"]
    refused = sum(v["refused"] for v in rows)
    p95 = max(v["p95_ms"] for v in rows)
    verdict = "PASS" if refused == 0 and p95 < 2000 else "FAIL"
    return t, f"{verdict} — refused {refused}, slowest p95 {p95} ms"


def tunnel_run(a):
    """The phones through a real test tunnel. Every phone comes from this computer's one address — like a crew on one
    site Wi-Fi. Never point it at a real installation: the server here is the fictional one, on --port."""
    if not a.port:
        raise SystemExit("--url needs --port (the port the test tunnel points at)")
    r = Run("tunnel", 0, a.workers, port=a.port, url=a.url)
    try:
        r.phones(a.seconds, "tunnel", rush=True, procs=a.procs)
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


def _print(name, verdict, t, workers, seconds):
    print(f"\n== {name}: {verdict}  (TEST · FICTIONAL, {workers} workers + managers, {seconds:g} s)")
    for k, v in t.items():
        if k == "server":
            print(f"   server: CPU average {v['cpu_avg_pct']} % · busiest second {v['cpu_peak_pct']} % (100 % = one core) · memory {v['rss_peak_mb']} MB"
                  f" · {v['phones']} phones in {v['client_procs']} processes")
        elif "presses" in v:
            print(f"   {k:<36} {v['presses']} presses · {v['cpu_ms_per_press']} ms of work each · all read in {v['all_read_ms']} ms"
                  f" · answers: first {v['first_answer_ms']} ms, half {v['half_answered_ms']} ms, last {v['last_answer_ms']} ms")
        else:
            print(f"   {k:<44} {v['requests']:>5} req · ok {v['ok']:>5} · refused {v['refused']:>4} · p50 {v['p50_ms']:>5} ms · p95 {v['p95_ms']:>6} ms"
                  f" · max {v['max_ms']:>6} ms" + (f" · {v['kb']} KB" if v.get("kb", 0) > 4 else ""))


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON load test — fictional company, this computer only")
    ap.add_argument("--only", default="office,rush,phones,wifi,year,forge")
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--workers", type=int, default=50)
    ap.add_argument("--steps", default="", help="several company sizes one after another, e.g. 50,100,150,250 (instead of --workers)")
    ap.add_argument("--procs", type=int, default=0, help="processes for the phones (default: up to 4)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--port", type=int, default=0, help="with --url: the fixed 127.0.0.1 port your test tunnel points at")
    ap.add_argument("--url", default="", help="a test tunnel to --port (e.g. cloudflared tunnel --url http://127.0.0.1:PORT): "
                                               "the phones go through it — the real tunnel, the guard with its defaults")
    a = ap.parse_args(argv)
    if a.url:
        return tunnel_run(a)
    sizes = [int(x) for x in a.steps.split(",") if x.strip()] or [a.workers]
    res, bad = {}, 0
    for n in sizes:
        for name in [x.strip() for x in a.only.split(",") if x.strip()]:
            t, verdict = scenario(name, a.seconds, n, procs=a.procs or None)
            res[name if len(sizes) == 1 else f"{name}@{n}"] = {"workers": n, "verdict": verdict, "table": t}
            bad += verdict.startswith("FAIL")
            if not a.json:
                _print(name, verdict, t, n, a.seconds)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
