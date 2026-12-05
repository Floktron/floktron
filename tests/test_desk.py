# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — the desk (scripts/desk.py, 0.56): the dashboard you can act on, only on this computer."""
import datetime
import http.client
import json
import os
import shutil
import sys
import threading

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dashboard  # noqa: E402
import desk  # noqa: E402
import tasks_tidy  # noqa: E402
from test_dashboard import TODAY, filled  # noqa: E402


def built(tmp):
    filled(tmp)
    wb = openpyxl.load_workbook(tmp / "floktron_base.xlsx")
    wb["Tasks"].append(["T3", TODAY, "L1", "Send the offer to Demo SIA", "rule", TODAY, "Sent", "", "", "L-3", ""])
    wb.save(tmp / "floktron_base.xlsx")
    rd = openpyxl.load_workbook(tmp / "floktron_radar.xlsx")
    if "Watch_log" not in rd.sheetnames:
        import radar_create
        radar_create.add_watch(rd)
    ws = rd["Watch_log"]
    d0 = datetime.date.fromisoformat(TODAY)
    long_news = "Demo Port: a strike at the fictional harbour — ships wait two days; freight rates up; route not closed. " * 2
    for days, txt in ((6, "Demo Port: first warning of a strike (TEST)"), (0, long_news)):
        ws.append([(d0 - datetime.timedelta(days=days)).isoformat(), "L01", "Demo Port", "news", "—", "—", None, None, "🟡", txt,
                   "https://news.google.com/rss/search?q=%22Demo%20Port%22%20strike%20when%3A1d&hl=en", "PUBLIC (TEST · FICTIONAL)", "auto"])
    ws.append([TODAY, "P01", "Demo metal", "price", 101.5, "EUR/t", 1.25, -2.5, "🟢", "", "https://query1.finance.yahoo.com/v8/finance/chart/ALI=F", "PUBLIC", "auto"])
    rd.save(tmp / "floktron_radar.xlsx")
    dashboard.main(["--data", str(tmp), "--config", os.path.join(tmp, "none.yaml")])
    return tmp


def start(tmp):
    srv = desk.serve(str(tmp), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(headers or {})
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace")


def test_file_stays_read_only_and_has_keys(tmp_path):
    built(tmp_path)
    h = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert "default-src 'none'" in h and "<script" not in h            # the plain file: no script at all
    assert 'data-k="task:T1"' in h and 'data-c="tasks"' in h and 'data-c="chain"' in h


def test_chain_opens_with_full_text_sources_links_and_history(tmp_path):
    built(tmp_path)
    h = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert '<details class="zoom">' in h and "route not closed. Demo Port" in h       # whole text, not cut at 90
    assert "PUBLIC (TEST · FICTIONAL)" in h                                            # sources
    assert "news.google.com/search?q=" in h and "news.google.com/rss" not in h          # a page a person can open
    assert "first warning of a strike" in h                                            # 14 days of this object
    assert "finance.yahoo.com/quote/ALI=F" in h and "v8/finance/chart" not in h         # all measures, quote page
    assert 'rel="noopener noreferrer"' in h


def test_desk_serves_live_page_and_rejects_strangers(tmp_path):
    built(tmp_path)
    srv, port = start(tmp_path)
    try:
        st, body = req(port, "GET", "/")
        assert st == 200 and "data-desk=" in body and '<script src="/desk.js">' in body and "script-src 'self'" in body
        assert "/icon/apple-touch-icon.png" in body and "/manifest.webmanifest" in body
        assert req(port, "GET", "/", headers={"Host": "evil.example"})[0] == 403             # DNS rebinding
        assert req(port, "GET", "/icon/../.desk_token")[0] == 404
        assert req(port, "GET", "/icon/apple-touch-icon.png")[0] == 200
        assert req(port, "POST", "/act", {"k": "task:T1", "ans": "y"})[0] == 403               # no token
        tok = (tmp_path / ".desk_token").read_text().strip()
        H = {"X-Floktron-Desk": tok}
        assert req(port, "POST", "/act", {"k": "task:T1", "ans": "y"}, {**H, "Origin": "https://evil.example"})[0] == 403
        assert req(port, "POST", "/act", {"k": "chat:T1", "ans": "y"}, H)[0] == 400            # only task / mail
        assert req(port, "POST", "/act", {"k": "task:T1;rm", "ans": "y"}, H)[0] == 400
        assert req(port, "POST", "/act", {"k": "task:T1", "ans": "y"}, H)[0] == 200
        assert req(port, "POST", "/layout", {"order": ["chain", "tasks"], "pins": ["task:T3"]}, H)[0] == 200
        assert req(port, "POST", "/layout", {"order": "x"}, H)[0] == 400
        assert '"pins": ["task:T3"]' in req(port, "GET", "/")[1]
    finally:
        srv.shutdown()
    lines = [json.loads(x) for x in (tmp_path / "task_actions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines == [dict(lines[0], kind="task", key="T1", ans="y", by="desk")]


def test_sections_tabs_and_their_layout(tmp_path):
    """0.61: tabs over the blocks; 📌 a block on Home, hide, move — kept with the layout, nothing else is written."""
    import re
    import sections
    built(tmp_path)
    h = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    keys = [k for k in re.findall(r'data-c="(\w+)"', h) if k != "pins"]
    assert keys and all(k in sections.MAP for k in keys), [k for k in keys if k not in sections.MAP]   # no block lost
    assert set(sections.MAP.values()) <= set(sections.SECS) and sections.SECS[0] == "home"
    for lang in ("en", "ru", "lv"):
        c = sections.config(lang)
        assert [s["id"] for s in c["secs"]] == sections.SECS and all(c["tx"].values())
    assert "</script" not in sections.JS.lower()
    srv, port = start(tmp_path)
    try:
        tok = (tmp_path / ".desk_token").read_text().strip()
        H = {"X-Floktron-Desk": tok}
        body = req(port, "GET", "/")[1]
        assert 'id="dash-sections"' in body and '<script src="/sections.js"></script>' in body and ".sectabs" in body
        assert body.index('src="/desk.js"') < body.index('src="/sections.js"')          # the desk shares its layout first
        st, js = req(port, "GET", "/sections.js")
        assert st == 200 and "__dashL" in js
        L = {"order": ["chain"], "pins": [], "wpins": ["chain"], "hidden": ["answers"], "sec": {"bills": "mail"}}
        assert req(port, "POST", "/layout", L, H)[0] == 200
        assert json.loads((tmp_path / "desk_layout.json").read_text(encoding="utf-8")) == L
        assert '"hidden": ["answers"]' in req(port, "GET", "/")[1]
        assert req(port, "POST", "/layout", dict(L, sec={"bills": "nowhere"}), H)[0] == 400          # only known sections
        assert req(port, "POST", "/layout", dict(L, sec=["bills"]), H)[0] == 400
        assert req(port, "POST", "/layout", dict(L, hidden=["x" * 41]), H)[0] == 400
        assert req(port, "POST", "/layout", dict(L, extra="<b>"), H)[0] == 200
        assert "extra" not in (tmp_path / "desk_layout.json").read_text(encoding="utf-8")
        assert req(port, "POST", "/layout", {"order": [], "pins": []}, H)[0] == 200                    # «as it was» still works
        assert json.loads((tmp_path / "desk_layout.json").read_text(encoding="utf-8"))["wpins"] == []
    finally:
        srv.shutdown()


def test_old_layout_file_is_still_read(tmp_path):
    f = tmp_path / "desk_layout.json"
    f.write_text(json.dumps({"order": ["tasks"], "pins": ["task:T1"]}), encoding="utf-8")
    assert desk.layout(str(f)) == {"order": ["tasks"], "pins": ["task:T1"], "wpins": [], "hidden": [], "sec": {}}
    f.write_text(json.dumps({"order": ["tasks"], "pins": [], "sec": {"tasks": "nowhere"}}), encoding="utf-8")
    assert desk.layout(str(f)) == {"order": ["tasks"], "pins": []}


def test_press_hides_at_once_and_tidy_closes_the_task(tmp_path):
    built(tmp_path)
    P = desk.paths(str(tmp_path))
    desk.record(P, "task", "T3", "n")
    desk.record(P, "task", "T1", "y")
    desk.record(P, "task", "T1", "u")                                   # undone before the run
    dashboard.main(["--data", str(tmp_path), "--config", os.path.join(tmp_path, "none.yaml")])
    h = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert 'data-k="task:T3"' not in h and 'data-k="task:T1"' in h
    wb = openpyxl.load_workbook(tmp_path / "floktron_base.xlsx")
    res = tasks_tidy.run(wb, {}, datetime.date.fromisoformat(TODAY), presses=tasks_tidy.desk_presses(P["actions"]))
    st = {r[0]: r[6] for r in wb["Tasks"].iter_rows(min_row=2, values_only=True) if r[0]}
    assert res["desk"] == ["T3"] and st["T3"] == "Cancelled" and st["T1"] != "Done"


def test_only_desk_lines_close_tasks(tmp_path):
    f = tmp_path / "a.jsonl"
    f.write_text(json.dumps({"kind": "task", "key": "T9", "ans": "y", "by": "web"}) + "\nnot json\n", encoding="utf-8")
    assert tasks_tidy.desk_presses(str(f)) == {}


def test_desktop_icon_opens_the_desk_when_it_runs(tmp_path):
    import desktop_icon
    built(tmp_path)
    seen = []
    assert desktop_icon.open_dashboard(data=tmp_path, opener=seen.append, probe=lambda: True) == 0
    assert seen == [f"http://127.0.0.1:{desk.PORT}/"]
    seen.clear()
    desktop_icon.open_dashboard(data=tmp_path, opener=seen.append, probe=lambda: False)
    assert seen[0].startswith("file:")


def test_autostart_files(tmp_path):
    for system, part in (("Darwin", "com.floktron.desk.plist"), ("Windows", "FLOKTRON desk.cmd"), ("Linux", "floktron-desk.desktop")):
        f = desk.autostart(home=str(tmp_path), system=system, python="/usr/bin/python3")
        assert f.endswith(part) and os.path.exists(f) and "desk.py" in open(f, encoding="utf-8").read()
        desk.autostart(remove=True, home=str(tmp_path), system=system)
        assert not os.path.exists(f)
    shutil.rmtree(tmp_path, ignore_errors=True)


def test_restart_bot_button_leaves_one_request_the_bot_takes(tmp_path):
    """0.68.3: «🔄 Restart the bot» on the desk — shown only when the bot runs here (data/bot.pid), needs the token,
    writes data/bot_restart.request; the bot takes it once, and restarts only with telegram.restart_ok."""
    built(tmp_path)
    srv, port = start(tmp_path)
    try:
        assert 'data-bot="1"' not in req(port, "GET", "/")[1]                       # no bot here → no button
        (tmp_path / "bot.pid").write_text("4242")
        assert 'data-bot="1"' in req(port, "GET", "/")[1]
        assert req(port, "POST", "/bot", {"do": "restart"})[0] == 403                  # no token
        tok = (tmp_path / ".desk_token").read_text().strip()
        H = {"X-Floktron-Desk": tok}
        assert req(port, "POST", "/bot", {"do": "rm -rf"}, H)[0] == 400
        assert not (tmp_path / "bot_restart.request").exists()
        assert req(port, "POST", "/bot", {"do": "restart"}, H)[0] == 200
        assert (tmp_path / "bot_restart.request").exists()
    finally:
        srv.shutdown()
    sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
    import telegram_bot as tb
    import yaml
    flow = yaml.safe_load(open(os.path.join(ROOT, "config", "bot_flow.example.yaml"), encoding="utf-8"))

    class Api:
        def call(self, *a, **k):
            return {}
    b = tb.Bot(Api(), flow, {"manager_chat_ids": [999]}, tb.Store(data_dir=str(tmp_path)))
    b.restart_from_desk()                                    # restart_ok off → the request is used up, no restart
    assert not getattr(b, "_restart_req", False) and not (tmp_path / "bot_restart.request").exists()
    (tmp_path / "bot_restart.request").write_text("x")
    b = tb.Bot(Api(), flow, {"manager_chat_ids": [999], "restart_ok": True}, tb.Store(data_dir=str(tmp_path)))
    b.restart_from_desk()
    assert b._restart_req is True and not (tmp_path / "bot_restart.request").exists()


def test_restart_desk_button_needs_the_token_and_starts_the_desk_again(tmp_path, monkeypatch):
    """0.68.3: «🔄 Restart the desk» next to «Restart the bot» — always there, needs the token, answers first and
    then runs the same file again with the same options (never --open)."""
    built(tmp_path)
    calls = []
    monkeypatch.setattr(desk.os, "execv", lambda exe, args: calls.append(args))
    srv, port = start(tmp_path)
    try:
        assert "Restart the desk" in desk.TX["en"]["desk"] and "/desk" in desk.JS
        assert "floktron.header.order" not in desk.JS          # 0.69: the order of the header is kept by scripts/header.py
        assert req(port, "POST", "/desk", {"do": "restart"})[0] == 403                 # no token
        tok = (tmp_path / ".desk_token").read_text().strip()
        H = {"X-Floktron-Desk": tok}
        assert req(port, "POST", "/desk", {"do": "rm -rf"}, H)[0] == 400
        desk.ARGV[:] = ["--port", "8765", "--open"]
        assert req(port, "POST", "/desk", {"do": "restart"}, H)[0] == 200
        import time
        for _ in range(40):
            if calls:
                break
            time.sleep(0.05)
        assert calls and calls[0][1].endswith("desk.py") and calls[0][2:] == ["--port", "8765"]
    finally:
        srv.shutdown()
        desk.ARGV[:] = []


def test_decided_items_stay_gone_after_a_reload_or_a_restart(tmp_path):
    """0.99.30: a press between two dashboard runs — the page is not rebuilt yet, but a reload or a restart of the desk
    still keeps the item away; «undo» brings it back; the dashboard file and the sheets are not touched by the desk."""
    built(tmp_path)
    before = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert 'data-k="task:T3"' in before
    done = lambda body: json.loads(body.split('<script id="desk-done" type="application/json">')[1].split("</script>")[0])
    srv, port = start(tmp_path)
    try:
        tok = (tmp_path / ".desk_token").read_text().strip()
        H = {"X-Floktron-Desk": tok}
        assert done(req(port, "GET", "/")[1]) == []
        assert req(port, "POST", "/act", {"k": "task:T3", "ans": "n"}, H)[0] == 200
        assert req(port, "POST", "/act", {"k": "task:T1", "ans": "y"}, H)[0] == 200
        assert req(port, "POST", "/act", {"k": "task:T1", "ans": "u"}, H)[0] == 200      # undone: it comes back
        body = req(port, "GET", "/")[1]
        assert done(body) == ["task:T3"]
        assert body.index('id="desk-done"') < body.index('<script src="/desk.js">')
        js = req(port, "GET", "/desk.js")[1]
        assert "getElementById('desk-done')" in js and "li.remove()" in js
        assert js.index("li.remove()") < js.index("function drawPins")                   # gone before pins are drawn
    finally:
        srv.shutdown()
    srv, port = start(tmp_path)                                                           # the desk restarted
    try:
        assert done(req(port, "GET", "/")[1]) == ["task:T3"]
    finally:
        srv.shutdown()
    assert (tmp_path / "dashboard.html").read_text(encoding="utf-8") == before


def test_pressed_reads_every_channel_and_the_last_press_wins(tmp_path):
    f = tmp_path / "task_actions.jsonl"
    rows = [{"kind": "mail", "key": "abc123", "ans": "n", "by": "telegram"}, {"kind": "inv", "key": "I-1", "ans": "y", "by": "web"},
            {"kind": "inv", "key": "I-1", "ans": "u", "by": "desk"}, {"kind": "task", "key": "T5", "ans": "u", "by": "desk"},
            {"kind": "task", "key": "T5", "ans": "y", "by": "email"}, {"kind": "upd", "key": "1.0.0", "ans": "n", "by": "desk"}]
    f.write_text("".join(json.dumps(r) + "\n" for r in rows) + "not json\n", encoding="utf-8")
    assert desk.pressed(str(f)) == ["mail:abc123", "task:T5"]
    assert desk.pressed(str(tmp_path / "missing.jsonl")) == []
