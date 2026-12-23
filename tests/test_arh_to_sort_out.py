# -*- coding: utf-8 -*-
"""1.1.26: «📦 To sort out» on the phone page — a closed item is put aside with a short note, «↩ Back to closed»
returns it; only one's own item that is already closed; «Show more» folds the closed ones past the first 15.
TEST · FICTIONAL — fictional people; no network."""
import http.client
import json
import os
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import task_notice as tn  # noqa: E402
from test_channels import make_cfg  # noqa: E402


def test_note_is_one_short_plain_line():
    assert C.arh_note("  call   the\nclient ") == "call the client"
    assert C.arh_note("") == ""
    for bad in ("x" * 161, "a<b", "a\u202eb", 5, None):
        try:
            C.arh_note(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_put_aside_with_a_note_and_back(tmp_path):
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
        for n in range(18):
            C.deliver(cfg, f"📬 TEST offer {n} (fictional)", tn.buttons("mail", f"a{n}"), lambda t, m: "")
        P = C.people(cfg)
        km, kw = P["manager"]["key"], P["site1"]["key"]
        act = lambda key, b: req("POST", "/m/act", b, key)
        assert act(km, {"k": "arh:mail.a1", "ans": "y", "note": "x"})[0] == 403          # not closed yet
        for n in range(18):
            assert act(km, {"k": f"mail:a{n}", "ans": "y"})[0] == 200
        body = req("GET", "/m?k=" + km)[1]
        assert body.count('data-ar="1"') == 18 and 'class="more"' in body and 'data-g="a"' not in body   # 15 + «Show more» 3
        assert act(km, {"k": "arh:mail.a1", "ans": "y", "note": "x" * 161})[0] == 400
        assert act(km, {"k": "arh:mail.a1", "ans": "y", "note": "a<b"})[0] == 400
        assert act(kw, {"k": "arh:mail.zz", "ans": "y", "note": "x"})[0] == 403         # not in this person's feed
        assert act(kw, {"k": "arh:mail.a2", "ans": "y", "note": "x"})[0] == 200         # the same task in another person's feed
        assert 'data-g="a"' not in req("GET", "/m?k=" + km)[1].split('id="fktg"')[1].split("</div>")[0]   # — only theirs
        assert act(km, {"k": "arh:son.a1", "ans": "y"})[0] == 400 and act(km, {"k": "arh:mail.../x", "ans": "y"})[0] == 400
        assert act(km, {"k": "arh:mail.a1", "ans": "y", "note": "  ask the   client "})[0] == 200
        body = req("GET", "/m?k=" + km)[1]
        sec = body.split('<section class="tgs" data-g="a">')[1].split("</section>")[0]
        assert 'data-k="mail:a1"' in sec and "📦 ask the client" in sec and 'data-aru="1"' in sec and 'data-a="u"' not in sec
        assert body.count('data-k="mail:a1"') == 1 and 'href="#a" data-g="a"' in body
        assert act(km, {"k": "arh:mail.a1", "ans": "u"})[0] == 200
        body = req("GET", "/m?k=" + km)[1]
        assert '<section class="tgs" data-g="a">' not in body and body.count('data-ar="1"') == 18
    finally:
        srv.shutdown()
