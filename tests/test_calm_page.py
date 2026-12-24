# -*- coding: utf-8 -*-
"""0.99.54: the page /m stays still while someone looks at it (channels.web.refresh). TEST · FICTIONAL — fictional
people, no network beyond 127.0.0.1."""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from html.parser import HTMLParser

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402


def make_cfg(tmp_path, refresh=None):
    web = {"port": 0}
    if refresh is not None:
        web["refresh"] = refresh
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
            "telegram": {"data_dir": str(tmp_path / "data")},
            "channels": {"enabled": True, "web": web,
                         "people": {"boss": {"name": "Boss (TEST)", "channel": "web", "manager": True},
                                    "wrk": {"name": "Anna (TEST)", "channel": "web"}}}}


@pytest.fixture
def srv(tmp_path):
    made = []

    def start(refresh=None):
        cfg = make_cfg(tmp_path, refresh)
        C.deliver(cfg, "📬 TEST task one FICTIONAL SIA", [], lambda t, m: "")
        s = CW.server(cfg, port=0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        made.append(s)

        def get(path, key=None, v=CW.PAGE_V):
            cn = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
            h = {"Host": "127.0.0.1"}
            if key:
                h["Cookie"] = "fk_k=" + key
            if v:
                h["X-Floktron-V"] = v
            cn.request("GET", path, headers=h)
            r = cn.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        return cfg, get, C.people(cfg)
    yield start
    for s in made:
        s.shutdown()


class _Scripts(HTMLParser):
    """The text of every <script> of the page — by the HTML parser, not by a regular expression."""
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.on, self.out = False, []

    def handle_starttag(self, tag, attrs):
        self.on = tag == "script"
        if self.on:
            self.out.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self.on = False

    def handle_data(self, data):
        if self.on:
            self.out[-1] += data


def scripts(body):
    p = _Scripts()
    p.feed(body)
    return p.out


def rz(body):
    return json.loads(re.search(r"var K=\"[^\"]*\",T=\{.*?\},RZ=(\{[^}]*\});", body).group(1))


def test_calm_by_default(srv):
    cfg, get, P = srv()
    st, body = get("/m?k=" + P["wrk"]["key"])
    r = rz(body)
    assert st == 200 and r["mode"] == "calm" and r["hours"] == 1 and len(r["sig"]) == 16
    assert body.count("90000") == 1 and "if(RZ.mode==='reload')setInterval(" in body   # the 90 s reload only as the option
    assert "Something new — show" in body and "translateX(-50%)" in body
    assert "if(RZ.mode!=='reload'&&ms>=6000){rs();return}" in body                    # no reload 6 s after one's own answer
    assert 'id="fkwn"' in body and 'id="fkwz"' in body


def test_reload_option_and_bad_values(srv, tmp_path):
    assert CW.refresh_mode(make_cfg(tmp_path, {"mode": "reload"})) == {"mode": "reload", "hours": 1}
    assert CW.refresh_mode(make_cfg(tmp_path, {"check_hours": 4})) == {"mode": "calm", "hours": 4}
    for bad in ({"mode": "<x>", "check_hours": 3}, {"check_hours": True}, {"check_hours": "2"}, "reload", []):
        assert CW.refresh_mode(make_cfg(tmp_path, bad)) == {"mode": "calm", "hours": 1}
    _, get, P = srv({"mode": "reload"})
    assert rz(get("/m?k=" + P["boss"]["key"])[1])["mode"] == "reload"


def test_fingerprint(srv):
    cfg, get, P = srv()
    kw, kb = P["wrk"]["key"], P["boss"]["key"]
    st, b = get("/m/sig", kw)
    s0 = json.loads(b)["s"]
    assert st == 200 and len(s0) == 16
    assert s0 == rz(get("/m?k=" + kw)[1])["sig"]                                     # the page and the check agree
    assert json.loads(get("/m/sig", kw)[1])["s"] == s0                               # nothing changed — the same
    sb = json.loads(get("/m/sig", kb)[1])["s"]
    C.deliver(cfg, "📬 TEST task two FICTIONAL SIA", [], lambda t, m: "")
    assert json.loads(get("/m/sig", kw)[1])["s"] != s0                               # something new — another one
    assert get("/m/sig")[0] == 403 and get("/m/sig", "wrong-key-000")[0] == 403      # no key — nothing
    assert sb  # the manager has an own fingerprint too


def test_page_js_parses(srv, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("no node")
    _, get, P = srv()
    body = get("/m?k=" + P["boss"]["key"])[1]
    js = "\n".join(scripts(body))
    f = tmp_path / "p.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:400]


def test_page_of_an_older_version_reloads(srv):
    """1.1.32: a page left open during an update never gets cards whose buttons its code does not know."""
    _, get, P = srv()
    kw = P["wrk"]["key"]
    body = get("/m?k=" + kw)[1]
    assert re.fullmatch(r"[0-9a-f]{12}", CW.PAGE_V) and rz(body)["pv"] == CW.PAGE_V
    assert json.loads(get("/m/sig", kw)[1])["v"] == CW.PAGE_V                         # the same code — no reload
    assert json.loads(get("/m/sig", kw, v="000000000000")[1])["v"] == CW.PAGE_V       # another code — the page sees it
    assert get("/m/sig", kw, v=None)[0] == 403                                       # a page from before 1.1.32 reloads on 403
    assert body.count("'X-Floktron-V':RZ.pv") == 2 and "if(r.v!==RZ.pv){" in body and "nv[1]!==RZ.pv" in body
