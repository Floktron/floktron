# -*- coding: utf-8 -*-
"""How the desk looks and keeps itself fresh (0.99.57, scripts/desk_view.py) — TEST · FICTIONAL: the view script and its
texts on the page, «📍 People on sites» in the section of sites, the fresh block and the place request only with the
desk token, in the manager's name, with the site in the request. No network (Telegram and signals are caught)."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import desk  # noqa: E402
import desk_view  # noqa: E402
import place_page as PP  # noqa: E402
import sections  # noqa: E402
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
import worktime as W  # noqa: E402
from test_desk import built  # noqa: E402
from test_site_ping import NOW, TEAM, make_cfg  # noqa: E402


def _lines(p):
    """The lines of a log as records see them: on disk they are encrypted (scripts/at_rest.py)."""
    import at_rest
    with open(p, encoding="utf-8") as f:
        return [at_rest.line_in(x.rstrip("\n")) for x in f if x.strip()]


def setup(tmp_path, monkeypatch):
    built(tmp_path)
    cfg = make_cfg(tmp_path)
    TC.sync(cfg)
    monkeypatch.setattr(PP, "TG_SEND", lambda c, chat, text, markup, silent: "")
    monkeypatch.setattr(PP, "_push", lambda c, pid, kind: 1)
    monkeypatch.setattr(PP, "_quiet", lambda c, pid: False)
    import datetime
    W.add(W.events_path(cfg), "w1", "Pēteris TEST (fictional)", "start", (NOW - datetime.timedelta(hours=1)).strftime(W.FMT))
    s, _ = ST.create(cfg, "boss", "House TEST 12", TEAM)
    P = desk.paths(str(tmp_path))
    tok = desk.token(P["token"])
    srv = ThreadingHTTPServer(("127.0.0.1", 0), desk.make_handler(P, tok, cfg=cfg))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1], tok, cfg, s


def req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(headers or {})
    c.request(method, path, body=body if isinstance(body, (str, bytes)) or body is None else json.dumps(body), headers=h)
    r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace")


def test_view_layer_and_people_on_sites(tmp_path, monkeypatch):
    srv, port, tok, cfg, sid = setup(tmp_path, monkeypatch)
    H = {"X-Floktron-Desk": tok}
    try:
        st, b = req(port, "GET", "/")
        assert st == 200 and '<script src="/view.js">' in b and 'id="view-tx"' in b and ".dv-th" in b
        assert max(b.index('<script src="/desk.js">'), b.index('<script src="/ping.js">')) < b.index('<script src="/view.js">')
        assert 'data-c="ping"' in b and f'data-sid="{sid}"' in b and "House TEST 12" in b and "Pēteris" in b
        assert '<meta http-equiv="refresh" content="3600">' in b or 'http-equiv="refresh"' not in b
        assert sections.MAP["ping"] == "obj"
        assert req(port, "GET", "/view.js")[0] == 200 and "fkPing" in req(port, "GET", "/ping.js")[1]
        assert req(port, "GET", "/sites/ping")[0] == 403                                    # no token
        st, d = req(port, "GET", "/sites/ping", headers=H)
        assert st == 200 and json.loads(d)["ok"] and "House TEST 12" in json.loads(d)["html"]
        assert req(port, "POST", "/sites/ask", {"who": "w1", "sid": sid})[0] == 403        # no token
        assert req(port, "POST", "/sites/ask", {"who": "w1;rm"}, H)[0] == 400
        assert req(port, "POST", "/sites/ask", "x" * 400, H)[0] == 400
        st, d = req(port, "POST", "/sites/ask", {"who": "w1", "sid": sid, "urgent": True}, H)
        assert st == 200 and json.loads(d)["ok"], d
        rec = [json.loads(x) for x in _lines(PP.log_path(cfg)) if '"ask"' in x][-1]
        assert rec["who"] == "w1" and rec["by_web"] == "boss" and rec["sid"] == sid and rec["urgent"]
    finally:
        srv.shutdown()


def test_no_people_block_without_place_requests(tmp_path):
    h = "<html><head></head><body><main><div class=\"grid\"><div data-c=\"sites\" class=\"card\"></div></div></main></body></html>"
    out = desk_view.page_bits(h, {"company": {"language": "ru"}}, "ru")
    assert 'data-c="ping"' not in out and "Свернуть все" in out and out.index("/view.js") < out.index("</body>")


def test_the_script_parses(tmp_path):
    node = shutil.which("node")
    if not node:
        return
    for js in (desk_view.JS, desk.JS):
        p = str(tmp_path / "dv_check.js")
        with open(p, "w", encoding="utf-8") as f:
            f.write(js)
        assert subprocess.run([node, "--check", p], capture_output=True).returncode == 0
    assert re.search(r"data-src", desk.JS)
