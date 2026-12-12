# -*- coding: utf-8 -*-
"""Channels (0.40, 0.41): each person chooses Telegram, their own page or e-mail (+ push); a press anywhere lands in
data/task_actions.jsonl (scripts/channels.py, scripts/channels_web.py, scripts/task_notice.py).
TEST · FICTIONAL — fictional people and companies; no network (push and mail go to an outbox folder)."""
import datetime
import http.client
import json
import os
import re
import sys
import threading
import urllib.parse

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import task_notice as tn  # noqa: E402


def make_cfg(tmp_path, **web):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
            "telegram": {"data_dir": str(tmp_path / "data")},
            "mail": {"user": "office@fictional.example", "reply_to": "office@fictional.example"},
            "worktime": {"enabled": True, "file": str(tmp_path / "data" / "worktime.jsonl"), "people": {"777": "Jānis TEST"}},
            "channels": {"enabled": True, "web": {"port": 0, **web},
                         "people": {"manager": {"name": "Anna TEST (fictional)", "channel": "telegram", "email": "anna@fictional.example", "manager": True},
                                    "site1": {"name": "Jānis TEST (fictional)", "channel": "web", "time": True, "worktime_who": "777", "tasks": False}}}}


def lines(path):
    try:
        return [json.loads(x) for x in open(path, encoding="utf-8")]
    except OSError:
        return []


@pytest.fixture
def cfg(tmp_path):
    return make_cfg(tmp_path)


def test_people_keys_and_switch(cfg):
    p = C.people(cfg)
    assert p["manager"]["channel"] == "telegram" and len(p["manager"]["key"]) >= 30 and p["manager"]["key"] != p["site1"]["key"]
    assert C.people(cfg)["manager"]["key"] == p["manager"]["key"]          # kept in data/channels_state.json
    assert C.choose(cfg, "manager", "web") == "" and C.people(cfg)["manager"]["channel"] == "web"
    assert C.choose(cfg, "manager", "pigeon") != ""
    assert "e-mail" in C.choose(cfg, "site1", "email")                     # no address → refused
    assert C.choose(cfg, "nobody", "web") != ""


def test_telegram_ok_then_backup(cfg, tmp_path):
    sent = []
    assert C.deliver(cfg, "📬 TEST Ozols SIA · offer", tn.buttons("mail", "a1"), lambda t, m: sent.append(t) or "") == ""
    assert len(sent) == 1
    feed = C.feed(cfg, "manager")
    assert feed and feed[0]["text"].startswith("📬 TEST") and not C.feed(cfg, "site1")       # tasks: false → nothing
    C.choose(cfg, "manager", push=True)
    out = str(tmp_path / "out")
    assert C.deliver(cfg, "🧾 TEST Cloud Ltd 29 €", tn.buttons("gw", "g1"), lambda t, m: "Telegram: timed out", outbox=out) == ""
    push = lines(os.path.join(out, "channels_push.jsonl"))
    assert push and push[0]["body"] == "New task: payment without a document" and "TEST" not in json.dumps(push)
    assert push[0]["url"].endswith(C.people(cfg)["manager"]["topic"])


def test_email_summary_and_reply(cfg, tmp_path):
    out = str(tmp_path / "out")
    C.choose(cfg, "manager", "email")
    C.deliver(cfg, "📬 TEST Kalns SIA · contract", tn.buttons("mail", "b1"), lambda t, m: "")
    C.deliver(cfg, "🆕 TEST Būve SIA 12 000 €", tn.buttons("prospect", "b2"), lambda t, m: "")
    assert C.flush_mail(cfg, out) == 1
    m = lines(os.path.join(out, "channels_mail.jsonl"))[0]
    assert m["to"] == "anna@fictional.example" and m["subject"].startswith("FLOKTRON · 2 tasks")
    mt = [urllib.parse.unquote(x) for x in re.findall(r'mailto:[^"]+', m["html"])]
    assert len(mt) == 4 and all("FLOKTRON-ACT" in x for x in mt)
    subj = mt[0].split("subject=")[1]
    bad = subj[:-4] + "0000"
    n = C.read_replies(cfg, [dict(mid="<1@t>", subject="Re: " + subj, **{"from": "Anna <anna@fictional.example>"}),
                             dict(mid="<2@t>", subject=bad, **{"from": "anna@fictional.example"}),
                             dict(mid="<3@t>", subject=subj, **{"from": "stranger@evil.example"})])
    acts = lines(C.paths(cfg)["actions"])
    assert n == 1 and acts[-1]["by"] == "email" and acts[-1]["key"] == "b1" and acts[-1]["ans"] == "y"
    assert C.read_replies(cfg, [dict(mid="<1@t>", subject=subj, **{"from": "anna@fictional.example"})]) == 0   # once
    assert tn.read_actions(C.paths(cfg)["actions"], 0, "mail")[0][-1]["key"] == "b1"        # modules read it as before


def test_task_notice_routes_through_channels(cfg, tmp_path):
    C.choose(cfg, "manager", "web")
    assert tn.send(cfg, "📬 TEST letter from a…@fictional.example +371 20000000", "mail", "c1", "en") == ""
    it = C.feed(cfg, "manager")[0]
    assert "+371 20000000" not in it["text"] and "a…@fictional.example" in it["text"]           # minimum data stays


@pytest.fixture
def web(tmp_path):
    cfg = make_cfg(tmp_path, public_url="https://tasks.fictional.example")
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, body=None, headers=None):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Host": "127.0.0.1"}
        h.update(headers or {})
        if isinstance(body, dict):
            body = json.dumps(body)
            h["Content-Type"] = "application/json"
        cn.request(method, path, body=body, headers=h)
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())
    req.port = port
    yield cfg, req
    srv.shutdown()


def test_page(web):
    cfg, req = web
    C.deliver(cfg, "📬 TEST <script>alert(1)</script> SIA", tn.buttons("mail", "d1"), lambda t, m: "")
    k, k2 = C.people(cfg)["manager"]["key"], C.people(cfg)["site1"]["key"]
    assert req("GET", "/m")[0] == 403
    st, body, hd = req("GET", "/m?k=" + k)
    assert st == 200 and "&lt;script&gt;" in body and "<script>alert" not in body
    assert "HttpOnly" in hd["Set-Cookie"] and "Secure" in hd["Set-Cookie"]
    assert 'data-t="start"' not in body and 'data-ch="email"' in body
    st, b2, _ = req("GET", "/m?k=" + k2)
    import urllib.parse as _up                                       # a link with other text glued to the key still opens
    st, glued, _ = req("GET", "/m?k=" + k + _up.quote("Ссылка"))
    assert st == 200 and 'data-k="mail:d1"' in glued
    assert req("GET", "/m?k=" + _up.quote("Ссылка"))[0] in (403, 404)
    assert 'data-k="mail:d1"' in body and 'data-k="mail:d1"' not in b2 and 'data-t="start"' in b2   # own tasks only, time buttons
    st, man, _ = req("GET", "/m/manifest.webmanifest?k=" + k)
    assert json.loads(man)["start_url"] == "/m?k=" + k
    assert req("POST", "/m/act", {"k": "mail:d1", "ans": "y"})[0] == 403                    # no key header
    assert req("POST", "/m/act", {"k": "mail:../x", "ans": "y"}, {"X-Floktron-Key": k})[0] == 400
    assert req("POST", "/m/act", {"k": "mail:d1", "ans": "y"}, {"X-Floktron-Key": k})[0] == 200
    a = lines(C.paths(cfg)["actions"])[-1]
    assert a["by"] == "web" and a["person"] == "manager" and a["kind"] == "mail" and a["ans"] == "y"
    assert C.feed(cfg, "manager")[0]["closed"]["ans"] == "y"
    assert req("POST", "/m/chan", {"channel": "web", "push": True}, {"X-Floktron-Key": k})[0] == 200
    assert C.people(cfg)["manager"]["channel"] == "web" and C.people(cfg)["manager"]["push"]


def test_rich_text_for_the_eye():
    h = CW.rich("📰 Evening TEST\n\nOur topic:\n1. [LV] Demo News TEST · A fictional headline - Demo News\n\n"
                "https://news.google.com/rss/articles/" + "A" * 200 + "?oc=5\n• 🟡 Red Sea: Insurance costs rise - Demo Wire\n"
                "<script>alert(1)</script> javascript:alert(1)")
    assert 'class="ttl"' in h and 'class="sec">Our topic<' in h and "🇱🇻 LV" in h and 'class="tag">Red Sea<' in h
    assert ">Google News ↗</a>" in h and "A" * 50 not in re.sub(r'href="[^"]*"', "", h)          # the long address is not shown
    assert 'class="by">Demo Wire<' in h and h.count("Demo News") == 1                         # the repeated source is dropped
    assert "<script>" not in h and 'href="javascript' not in h and "border-left-color:#e0b422" in h


def test_worktime_from_page(web):
    cfg, req = web
    k2 = C.people(cfg)["site1"]["key"]
    st, body, _ = req("POST", "/m/time", {"action": "start", "loc": {"lat": 56.95, "lon": 24.1, "acc": 9}}, {"X-Floktron-Key": k2})
    assert st == 200 and "✅" in json.loads(body)["msg"]
    import worktime
    ev = worktime.read(worktime.events_path(cfg))
    assert ev and ev[-1].get("who") == "777" and ev[-1].get("by") == "web"
    k = C.people(cfg)["manager"]["key"]
    assert req("POST", "/m/time", {"action": "start"}, {"X-Floktron-Key": k})[0] == 400        # time: false


def test_mail_button_confirm_and_hosts(web):
    cfg, req = web
    C.choose(cfg, "manager", "email")
    C.deliver(cfg, "📬 TEST Liepa SIA", tn.buttons("mail", "e1"), lambda t, m: "")
    out = os.path.join(os.path.dirname(C.paths(cfg)["feed"]), "out")
    C.flush_mail(cfg, out)
    href = re.findall(r'href="(https://tasks\.fictional\.example/a\?[^"]+)"', lines(os.path.join(out, "channels_mail.jsonl"))[-1]["html"])
    assert len(href) == 2
    path = href[0].replace("https://tasks.fictional.example", "").replace("&amp;", "&")
    n0 = len(lines(C.paths(cfg)["actions"]))
    st, b, _ = req("GET", path, headers={"Host": "tasks.fictional.example"})
    assert st == 200 and "<form" in b and len(lines(C.paths(cfg)["actions"])) == n0           # opening closes nothing
    q = dict(urllib.parse.parse_qsl(path.split("?", 1)[1]))
    form = {"Host": "tasks.fictional.example", "Content-Type": "application/x-www-form-urlencoded"}
    assert req("POST", "/a", urllib.parse.urlencode(q), form)[0] == 200
    assert lines(C.paths(cfg)["actions"])[-1]["by"] == "email"
    assert req("POST", "/a", urllib.parse.urlencode(dict(q, a="n")), form)[0] == 403         # changed answer → bad signature
    k = C.people(cfg)["manager"]["key"]
    assert req("GET", "/m?k=" + k, headers={"Host": "evil.example"})[0] == 403
    assert req("GET", "/", headers={"Host": "tasks.fictional.example"})[0] == 404             # nothing else is served
    assert req("GET", "/data/task_actions.jsonl")[0] == 404


def test_off_by_default(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg["channels"]["enabled"] = False
    out = str(tmp_path / "o")
    assert tn.send(cfg, "TEST", "mail", "z1", "en", outbox=out) == ""
    assert not os.path.exists(C.paths(cfg)["feed"])


def test_swipe_and_undo(web):
    cfg, req = web
    C.deliver(cfg, "📬 TEST Bērzs SIA", tn.buttons("mail", "s1"), lambda t, m: "")
    k = C.people(cfg)["manager"]["key"]
    body = req("GET", "/m?k=" + k)[1]
    assert "Swipe a task right" not in body and "touchstart" in body and 'data-y="✅ done"' in body and '"undo_b": "Undo"' in body
    assert req("POST", "/m/act", {"k": "mail:s1", "ans": "n"}, {"X-Floktron-Key": k})[0] == 200          # swiped left
    assert C.feed(cfg, "manager")[0]["closed"]["ans"] == "n"
    assert req("POST", "/m/act", {"k": "mail:s1", "ans": "u"}, {"X-Floktron-Key": k})[0] == 200          # «Undo»
    assert not C.feed(cfg, "manager")[0].get("closed") and [a["ans"] for a in lines(C.paths(cfg)["actions"])[-2:]] == ["n", "u"]


def test_manager_block_minimum_data(web, tmp_path):
    """TEST · FICTIONAL: the manager's block shows who is at work, the next meeting and «needs attention» by kind only."""
    import datetime
    import dashboard
    import worktime
    cfg, req = web
    cfg["calendar"] = {"timezone": "Europe/Riga"}
    data = C.data_dir(cfg)
    os.makedirs(data, exist_ok=True)
    k, k2 = C.people(cfg)["manager"]["key"], C.people(cfg)["site1"]["key"]
    assert "For the manager" in req("GET", "/m?k=" + k)[1] and "For the manager" not in req("GET", "/m?k=" + k2)[1]
    worktime.mark(cfg, worktime.events_path(cfg), "777", "Jānis TESTS", "start", now=datetime.datetime.now() - datetime.timedelta(minutes=90),
                  location={"latitude": 56.95, "longitude": 24.1, "horizontal_accuracy": 9})
    now = datetime.datetime.now().astimezone()
    soon = now + datetime.timedelta(hours=2)
    items = [{"title": "TEST demo call with Fictional SIA", "start": soon.isoformat(), "day": soon.date().isoformat(), "svc": "Zoom",
              "url": "https://zoom.us/j/1234567890?pwd=TESTtest"},
             {"title": "TEST trick", "start": soon.isoformat(), "day": soon.date().isoformat(), "svc": "Zoom", "url": "",
              "warn": {"svc": "Zoom", "real": "zoom.evil.example"}},
             {"title": "TEST foreign host", "start": soon.isoformat(), "day": soon.date().isoformat(), "svc": "Zoom", "url": "https://zoom.us.evil.example/j/1"}]
    with open(os.path.join(data, "meetings.json"), "w", encoding="utf-8") as f:
        json.dump({"items": items}, f)
    D = {"attention": [dict(lvl="warn", cat="bills", text="Invoices: TEST Supplier SIA T-1 — 1 234,56 €"), dict(lvl="bad", cat="mail", text="Jānis TESTS: «TEST subject»"),
                       dict(lvl="warn", cat="mail", text="TEST two"), dict(lvl="idle", cat="tasks", text="TEST idle"), dict(lvl="warn", text="TEST no kind")]}
    b = dashboard.brief(cfg, D)
    raw = open(C.paths(cfg)["brief"], encoding="utf-8").read()
    assert [(x["cat"], x["n"]) for x in b["cats"]] == [("mail", 2), ("bills", 1), ("other", 1)] and not re.search(r"TEST|Jānis|1 234|€", raw)
    body = req("GET", "/m?k=" + k)[1]
    blk = body.split("For the manager")[1].split("Waiting for you")[0]
    assert "At work" not in blk and 'href="/m/work"' in body                  # 0.99.57: who is at work — in «🛠 Work»
    wk = req("GET", "/m/work?k=" + k)[1]
    assert "At work · 1 of 1" in wk and "<b>Jānis</b>" in wk and "TESTS" not in wk and "56.95" not in wk and "📍" not in blk
    assert "TEST demo call" in blk and 'href="https://zoom.us/j/1234567890?pwd=TESTtest"' in blk and "Zoom ↗" in blk
    assert "trick" not in blk and "evil.example" not in blk
    assert "Needs attention · 4" in blk and "Mail <b>2</b>" in blk and "Invoices <b>1</b>" in blk and "Supplier" not in blk and "1 234" not in blk
    cfg2 = make_cfg(tmp_path / "off")
    cfg2["channels"]["enabled"] = False
    assert dashboard.brief(cfg2, D) is None and not os.path.exists(C.paths(cfg2)["brief"])


def test_audio_summary_on_the_page(web, tmp_path):
    """TEST · FICTIONAL: the morning audio summary plays on the page of a person with audio: true — and of nobody else."""
    import datetime
    cfg, req = web

    def raw(path, headers=None):
        cn = http.client.HTTPConnection("127.0.0.1", req.port, timeout=5)
        cn.request("GET", path, headers={"Host": "127.0.0.1", **(headers or {})})
        r = cn.getresponse()
        return r.status, r.read(), dict(r.getheaders())
    k, k2 = C.people(cfg)["manager"]["key"], C.people(cfg)["site1"]["key"]
    assert 'id="au"' not in req("GET", "/m?k=" + k)[1]                                    # off until audio: true
    cfg["channels"]["people"]["manager"]["audio"] = True
    assert "It appears here after the first morning summary" in req("GET", "/m?k=" + k)[1]
    d = CW.audio_dir(cfg)
    os.makedirs(d, exist_ok=True)
    today = datetime.date.today()
    sound = bytes(range(256)) * 40
    for back in (0, 1, 3, 9):
        with open(os.path.join(d, f"pulse_{today - datetime.timedelta(days=back)}.m4a"), "wb") as f:
            f.write(sound)
    for name, data in ((f"pulse_{today - datetime.timedelta(days=1)}.mp3", b"mp3"), ("secret.m4a", b"x"), (f"pulse_{today}.txt", b"TEST summary text")):
        with open(os.path.join(d, name), "wb") as f:
            f.write(data)
    body = req("GET", "/m?k=" + k)[1]
    n = sum(1 for back in (0, 1, 3) if back <= today.weekday())                              # a week starts on Monday
    assert "Morning summary" in body and f'data-f="pulse_{today}.m4a"' in body and body.count("data-src=") == (n if n > 1 else 0)      # this week only (0.99.82)
    assert f"pulse_{today - datetime.timedelta(days=1)}.mp3" not in body and "TEST summary text" not in body
    assert "!(au&&!au.paused)" in body                                                    # no reload while it plays
    assert 'id="au"' not in req("GET", "/m?k=" + k2)[1]
    f = f"/m/audio/pulse_{today}.m4a"
    st, b, hd = raw(f + "?k=" + k)
    assert st == 200 and b == sound and hd["Content-Type"] == "audio/mp4" and hd["Accept-Ranges"] == "bytes"
    st, b, hd = raw(f + "?k=" + k, {"Range": "bytes=0-1"})                                # an iPhone asks like this first
    assert st == 206 and b == sound[:2] and hd["Content-Range"] == f"bytes 0-1/{len(sound)}"
    assert raw(f + "?k=" + k, {"Range": "bytes=1000-"})[:2] == (206, sound[1000:])
    assert raw(f + "?k=" + k, {"Range": "bytes=-100"})[:2] == (206, sound[-100:])
    assert raw(f + "?k=" + k, {"Range": "bytes=999999-"})[0] == 416
    assert raw(f, {"Cookie": "fk_k=" + k})[:2] == (200, sound)                            # the home-screen app
    assert raw(f)[0] == 403 and raw(f + "?k=wrong")[0] == 403 and raw(f + "?k=" + k2)[0] == 404
    for bad in ("secret.m4a", "../config.yaml", "%2e%2e/config.yaml", f"pulse_{today}.txt", f"pulse_{today - datetime.timedelta(days=9)}.m4a"):
        st, b, _ = raw("/m/audio/" + bad + "?k=" + k)
        assert st in (403, 404) and b != sound, bad
    assert raw(f + "?k=" + k, {"Host": "evil.example"})[0] == 403
    assert C.new_key(cfg, "nobody") is None and C.new_key(cfg, "manager")["key"] != k            # lost phone: the old link stops
    assert raw(f + "?k=" + k)[0] == 403 and raw(f + "?k=" + C.people(cfg)["manager"]["key"])[0] == 200
    assert raw("/m/sw.js")[2]["Service-Worker-Allowed"] == "/m"                           # Android «Install app»
    assert CW.audio_range("bytes=5-", 10) == (5, 9) and CW.audio_range("items=1-2", 10) is None and CW.audio_range("bytes=10-", 10) is False


# ---------------------------------------------------------------- 0.47: work time on the page — no connection, reminder
def test_page_mark_keeps_the_phone_time_and_queues_offline(web):
    """A mark tapped without a connection is sent later with the time of the tap (TEST · FICTIONAL)."""
    import worktime
    cfg, req = web
    k = C.people(cfg)["site1"]["key"]
    tapped = datetime.datetime.now().replace(second=0, microsecond=0) - datetime.timedelta(minutes=50)
    st, body, _ = req("POST", "/m/time", {"action": "start", "at": tapped.timestamp() * 1000}, {"X-Floktron-Key": k})
    e = worktime.read(worktime.events_path(cfg))[-1]
    assert st == 200 and e["ts"] == tapped.strftime(worktime.FMT) and 49 <= e["late"] <= 51 and e["by"] == "web"
    assert "min later" in json.loads(body)["msg"]
    ahead = (datetime.datetime.now() + datetime.timedelta(hours=3)).timestamp() * 1000          # a phone clock ahead → not believed
    req("POST", "/m/time", {"action": "pause", "at": ahead}, {"X-Floktron-Key": k})
    e = worktime.read(worktime.events_path(cfg))[-1]
    assert e["ev"] == "pause" and "late" not in e and e["ts"] <= datetime.datetime.now().strftime(worktime.FMT)
    assert req("POST", "/m/time", {"action": "end", "at": "yesterday"}, {"X-Floktron-Key": k})[0] == 200   # nonsense → now
    assert CW.tap_at(None) is None and CW.tap_at("x") is None and CW.tap_at(1e30) is None
    page = req("GET", f"/m?k={k}")[1]
    assert "localStorage.getItem(Q)" in page and "addEventListener('online',qflush)" in page and "at:it.t" in page
    assert "kept on this phone" in page                                                        # what the person reads without a connection


def test_still_at_work_reminder_reaches_the_page(cfg, tmp_path):
    """Who marks time on their own page gets «Still at work?» there and as a push, not in Telegram."""
    import worktime
    C.choose(cfg, "site1", None, True)                                                          # push on
    p = worktime.events_path(cfg)
    worktime.add(p, "777", "Jānis TEST", "start", (datetime.datetime.now() - datetime.timedelta(hours=3)).strftime(worktime.FMT), by="web")
    out = str(tmp_path / "out")
    assert worktime.remind_page(cfg, "777", "⏰ Still at work? Started 08:00, 3 h so far.", out) is True
    feed = [x for x in lines(C.paths(cfg)["feed"]) if x["person"] == "site1"]
    assert feed and "Still at work?" in feed[-1]["text"] and feed[-1]["buttons"] == []
    push = lines(os.path.join(out, "channels_push.jsonl"))
    assert push and "Still at work?" in push[-1]["body"] and "Priority" not in push[-1]["headers"]
    assert worktime.remind_page(cfg, "1", "x", out) is False                                    # not on a page → Telegram as before
    C.choose(cfg, "site1", "telegram")
    assert worktime.remind_page(cfg, "777", "x", out) is False                                  # chose Telegram → Telegram
    assert worktime.remind_page({"worktime": {}}, "777", "x", out) is False                     # channels off


def test_later_on_the_phone_page_has_a_limit(tmp_path):
    """0.99.36: «💤 later» on /m — the manager without a limit and with a choice of term; a worker once, a lead twice and only
    until tomorrow; the node counts the date and the tries from the journal; then the task has to be decided."""
    cfg = make_cfg(tmp_path)
    cfg["channels"]["people"]["site1"]["tasks"] = True
    cfg["channels"]["people"]["lead1"] = {"name": "Līga TEST (fictional)", "channel": "web", "role": "lead"}
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, body=None, key=""):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Host": "127.0.0.1", "Content-Type": "application/json"}
        if key:
            h["X-Floktron-Key"] = key
        cn.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    day = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
    try:
        C.deliver(cfg, "📬 TEST task (fictional)", tn.buttons("mail", "z1"), lambda t, m: "")
        P = C.people(cfg)
        km, kw, kl = P["manager"]["key"], P["site1"]["key"], P["lead1"]["key"]
        act = lambda key, b: req("POST", "/m/act", b, key)
        acts = C.paths(cfg)["actions"]
        body = req("GET", "/m?k=" + km)[1]
        assert 'id="fkw"' in body and body.index('id="fkw"') < body.index('id="zhd"') < body.index('id="dkd"')      # the plaque is on top
        assert body.count('data-z="1"') == 1 and body.count('data-zd="') == 3
        bw = req("GET", "/m?k=" + kw)[1]
        assert 'data-z="1"' not in bw and bw.count('data-zd="1"') == 1 and 'data-zd="3"' not in bw and "· 1<" in bw
        assert "· 2<" in req("GET", "/m?k=" + kl)[1]
        assert act("", {"k": "son:mail.z1", "ans": "y", "days": 1})[0] == 403
        for bad in ({"days": 2}, {"days": "1"}, {"days": True}, {"days": 365}, {}, {"ans": "n", "days": 1}, {"k": "son:son.mail.z1", "days": 1},
                    {"k": "son:mail.../x", "days": 1}):
            assert act(km, {"k": "son:mail.z1", "ans": "y", **bad})[0] == 400, bad
        assert act(km, {"k": "son:mail.nope", "ans": "y", "days": 1})[0] == 403                      # not in the feed
        assert act(kw, {"k": "son:mail.z1", "ans": "y", "days": 3})[0] == 400                        # a worker: tomorrow only
        assert not os.path.exists(acts) or lines(acts) == []
        st, r = act(km, {"k": "son:mail.z1", "ans": "y", "days": 3, "until": day(50), "title": "<b>x</b>"})
        row = lines(acts)[-1]
        assert st == 200 and json.loads(r)["until"] == day(3) and row["until"] == day(3) and row["kind"] == "son" and "title" not in row
        body = req("GET", "/m?k=" + km)[1]
        assert 'data-zu="1"' in body and 'data-a="y"' not in body.split('id="zhd"')[1].split("</details>")[0]
        assert act(km, {"k": "son:mail.z1", "ans": "u"})[0] == 200 and 'data-z="1"' in req("GET", "/m?k=" + km)[1]
        assert all(act(km, {"k": "son:mail.z1", "ans": "y", "days": 1})[0] == 200 for _ in range(4))   # the manager: no limit
        assert act(kw, {"k": "son:mail.z1", "ans": "y", "days": 1})[0] == 200
        st, r = act(kw, {"k": "son:mail.z1", "ans": "y", "days": 1})
        assert st == 409 and "✅" in json.loads(r)["err"]
        assert [act(kl, {"k": "son:mail.z1", "ans": "y", "days": 1})[0] for _ in range(3)] == [200, 200, 409]
        assert act(kl, {"k": "son:mail.z1", "ans": "u"})[0] == 200                                    # undone the same day: one try back
        assert [act(kl, {"k": "son:mail.z1", "ans": "y", "days": 1})[0] for _ in range(2)] == [200, 409]
        with open(acts, "a", encoding="utf-8") as f:                                                # «back» a day later gives nothing back
            f.write(json.dumps({"ts": day(1) + " 09:00", "by": "web", "person": "lead1", "kind": "son", "key": "mail.z1", "ans": "u"}) + "\n")
            f.write(json.dumps({"ts": day(1) + " 09:00", "by": "web", "person": "site1", "kind": "son", "key": "mail.z1", "ans": "u"}) + "\n")
        assert act(kl, {"k": "son:mail.z1", "ans": "y", "days": 1})[0] == 409
        bw = req("GET", "/m?k=" + kw)[1]
        assert 'data-zd="1"' not in bw and 'data-a="y"' in bw and "✅" in bw.split('id="zhd"')[1]       # only ✅ / ⛔ are left
        with open(acts, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": day(0) + " 10:00", "by": "web", "person": "manager", "kind": "son", "key": "mail.z1", "ans": "y", "until": "9999<script>"}) + "\n")
        body = req("GET", "/m?k=" + km)[1]
        assert "9999" not in body and 'data-z="1"' in body                                          # a spoiled date hides nothing
    finally:
        srv.shutdown()


def test_messages_can_be_removed_put_off_and_brought_back(tmp_path):
    """0.99.83: a plain message under «Messages · 3 days» — «🗄 Remove» (and a swipe right), «💤 later» for the manager,
    «undo» in «Closed recently»; only one's own message, by its id; the «needs you» number does not count messages."""
    cfg = make_cfg(tmp_path)
    cfg["channels"]["people"]["site1"]["tasks"] = True
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, body=None, key=""):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Host": "127.0.0.1", "Content-Type": "application/json"}
        if key:
            h["X-Floktron-Key"] = key
        cn.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    try:
        C.deliver(cfg, "ℹ️ TEST notice (fictional)", None, lambda t, m: "")       # one line of the feed per person, each with its id
        P = C.people(cfg)
        km, kw = P["manager"]["key"], P["site1"]["key"]
        mid = next(i["id"] for i in C.feed(cfg, "manager") if not i.get("buttons"))
        wid = next(i["id"] for i in C.feed(cfg, "site1") if not i.get("buttons"))
        act = lambda key, b: req("POST", "/m/act", b, key)
        inf = lambda b: b.split('id="fkinf"')[1].split("<details")[0]
        body = req("GET", "/m?k=" + km)[1]
        assert f'data-k="inf:{mid}"' in inf(body) and 'data-i="1"' in inf(body) and 'data-a="y"' in inf(body) and 'data-z="1"' in inf(body)
        assert 'data-a="n"' not in inf(body) and 'id="fkw" data-d="0"' in body                      # a message is not a task
        bw = req("GET", "/m?k=" + kw)[1]
        assert f'data-k="inf:{wid}"' in inf(bw) and 'data-z' not in inf(bw)                          # «later» — the manager only
        assert act("", {"k": "inf:" + mid, "ans": "y"})[0] == 403
        assert act(kw, {"k": "inf:" + mid, "ans": "y"})[0] == 403                                    # someone else's message
        assert act(km, {"k": "inf:nope", "ans": "y"})[0] == 403 and act(km, {"k": "inf:../x", "ans": "y"})[0] == 400
        assert not os.path.exists(C.paths(cfg)["actions"]) or lines(C.paths(cfg)["actions"]) == []
        assert act(km, {"k": "inf:" + mid, "ans": "y"})[0] == 200
        body = req("GET", "/m?k=" + km)[1]
        assert f"inf:{mid}" not in inf(body) and f'data-k="inf:{mid}"' in body and 'data-a="u"' in body   # in «Closed recently»
        assert f"inf:{wid}" in inf(req("GET", "/m?k=" + kw)[1])                                      # the other person's stays
        assert act(km, {"k": "inf:" + mid, "ans": "u"})[0] == 200 and f"inf:{mid}" in inf(req("GET", "/m?k=" + km)[1])
        st, r = act(km, {"k": f"son:inf.{mid}", "ans": "y", "days": 3})
        assert st == 200 and json.loads(r)["until"] == (datetime.date.today() + datetime.timedelta(days=3)).isoformat()
        body = req("GET", "/m?k=" + km)[1]
        assert f"inf:{mid}" not in inf(body) and 'data-zu="1"' in body
        assert act(kw, {"k": f"son:inf.{mid}", "ans": "y", "days": 1})[0] == 403
        assert act(km, {"k": f"son:inf.{mid}", "ans": "u"})[0] == 200 and f"inf:{mid}" in inf(req("GET", "/m?k=" + km)[1])
    finally:
        srv.shutdown()


def test_page_shows_the_shift_state_under_the_buttons(web):
    """Under ▶/⏸/⏹ the person sees what is going on now, and the button of that state is lit (TEST · FICTIONAL)."""
    cfg, req = web
    k = C.people(cfg)["site1"]["key"]
    page = req("GET", f"/m?k={k}")[1]
    assert 'id="tst" data-s="none"' in page and "No marks today" in page
    t0 = (datetime.datetime.now() - datetime.timedelta(minutes=75)).replace(second=0, microsecond=0)
    r = json.loads(req("POST", "/m/time", {"action": "start", "at": t0.timestamp() * 1000}, {"X-Floktron-Key": k})[1])
    assert r["s"] == "work" and r["st"].startswith("▶ At work since " + t0.strftime("%H:%M")) and "1 h 1" in r["st"]
    assert "{h}" in r["tpl"] and r["u"] == "h|min" and 74 <= r["m"] <= 76
    page = req("GET", f"/m?k={k}")[1]
    assert 'data-s="work"' in page and 'class="b y on" data-t="start"' in page and "setInterval(function(){var e=document.getElementById('tst')" in page
    r = json.loads(req("POST", "/m/time", {"action": "pause"}, {"X-Floktron-Key": k})[1])
    assert r["s"] == "pause" and r["st"].startswith("⏸ Pause since") and r["tpl"] == ""
    assert 'class="b p on" data-t="pause"' in req("GET", f"/m?k={k}")[1]
    r = json.loads(req("POST", "/m/time", {"action": "end"}, {"X-Floktron-Key": k})[1])
    assert r["s"] == "done" and r["st"].startswith("⏹ Ended at")
    assert 'class="b w on" data-t="end"' in req("GET", f"/m?k={k}")[1]
