# -*- coding: utf-8 -*-
"""1.1.14 (scripts/receipt_scan.py, scripts/receipts.py, docs/RECEIPTS.md): the receipt scanner on «＋ New receipt» is a
part of the page — the camera, the frame and the clean picture live in the browser; the scan goes on by the path of a
photo. TEST · FICTIONAL — a fictional company and fictional people; no network."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import receipt_scan as RS  # noqa: E402
import receipts as RC  # noqa: E402
from test_receipts import cfg, serve  # noqa: E402,F401

SRC = open(os.path.join(ROOT, "scripts", "receipt_scan.py"), encoding="utf-8").read()


def test_the_form_offers_the_scanner_and_the_switch_removes_it(cfg, monkeypatch):  # noqa: F811
    srv, req = serve(cfg, monkeypatch)
    try:
        assert RC.scfg(cfg)["scanner"] is True                              # on with receipts, nothing to set
        st, body, hd = req("GET", "/m/receipts/new", "w1")
        page = body.decode()
        assert st == 200 and 'id="rsgo"' in page and "📷 Scan the receipt" in page and 'id="rs"' in page and "FLOKTRON_scan" in page
        assert page.index('id="rsgo"') < page.index('type="file"')           # the file field stays: a photo or a PDF is handed in as before
        csp = hd["Content-Security-Policy"]                                  # the scanner adds no source to the policy of the page
        bare = lambda x: re.sub(r"nonce-[^']+", "nonce", x)  # noqa: E731
        assert bare(csp) == bare(req("GET", "/m/receipts", "w1")[2]["Content-Security-Policy"])
        assert "connect-src 'self'" in csp and "default-src 'none'" in csp and "http" not in csp and "unsafe-eval" not in csp
        lst = req("GET", "/m/receipts", "w1")[1].decode()                    # only the form carries it
        assert "FLOKTRON_scan={" not in lst and 'id="rs"' not in lst
        cfg["channels"]["receipts"]["scanner"] = False
        off = req("GET", "/m/receipts/new", "w1")[1].decode()
        assert 'id="rsgo"' not in off and 'id="rs"' not in off and "FLOKTRON_scan={" not in off and 'type="file"' in off
    finally:
        srv.shutdown()


def test_the_scan_is_handed_in_by_the_path_of_a_photo(cfg, monkeypatch):  # noqa: F811
    """No address of its own: the page knows the two addresses of the form, the scanner knows none."""
    srv, req = serve(cfg, monkeypatch)
    try:
        page = req("GET", "/m/receipts/new", "w1")[1].decode()
        assert set(re.findall(r"'(/m/[a-z/]+)", page)) <= {"/m/receipts/api", "/m/receipts/up", "/m/receipts", "/m/chat/api", "/m/chat/call", "/m/chat"} | set(re.findall(r"'(/m/[a-z/]+)", req("GET", "/m/receipts", "w1")[1].decode()))
        assert "post('/m/receipts/up?id='+r.id,pic(),true)" in page and "/m/" not in RS.JS
    finally:
        srv.shutdown()


def test_the_scanner_asks_nobody_and_keeps_nothing():
    for word in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "EventSource", "import(", "eval(", "Function(", "localStorage", "sessionStorage",
                 "indexedDB", "document.cookie", "http:", "https:", "innerHTML", "document.write", "caches", "serviceWorker", "postMessage"):
        assert word not in RS.JS and word not in RS.CSS, word
    assert "audio:false" in RS.JS and "getUserMedia" in RS.JS and RS.JS.count("getUserMedia") == 2      # the camera only, asked in one place
    assert "getTracks" in RS.JS and "pagehide" in RS.JS and "visibilitychange" in RS.JS                  # the camera stops with the screen
    imports = re.findall(r"^(?:import|from) (\S+)", SRC, re.M)
    assert imports == ["json"]                                             # no file, no process, no socket in the module


def test_texts_in_three_languages_and_english_for_the_rest():
    keys = set(RS.TEXT["en"])
    assert set(RS.TEXT) == {"en", "ru", "lv"} and all(set(RS.TEXT[x]) == keys for x in RS.TEXT) and set(RS.JS_KEYS) <= keys
    assert all(v.strip() for x in RS.TEXT.values() for v in x.values())
    assert RS.js("de") == RS.js("en") and RS.button("lt") == RS.button("en") and RS.js("ru") != RS.js("en") and "__T__" not in RS.js("lv")
    assert "Сканировать чек" in RS.button("ru") and "Skenēt čeku" in RS.button("lv")
    for x in RS.TEXT:
        json.loads(re.search(r"var T=(\{.*?\});", RS.js(x)).group(1))
        assert "<script" not in RS.overlay(x) and "<script" not in RS.button(x)


def test_limits_of_the_picture():
    """At least 1200 px wide (small print is read worse below it), not above 5 megapixels — far below 15 MB of the form."""
    assert "MINW=1200" in RS.JS and "MAXA=5e6" in RS.JS and "'image/jpeg',0.9" in RS.JS and RC.MAX_MB == 15


def test_the_script_of_the_page_is_valid(cfg, monkeypatch, tmp_path):  # noqa: F811
    node = shutil.which("node")
    if not node:
        pytest.skip("no node")
    srv, req = serve(cfg, monkeypatch)
    try:
        for lang in ("en", "ru", "lv"):
            cfg["company"]["language"] = lang
            page = req("GET", "/m/receipts/new", "w1")[1].decode()
            f = tmp_path / f"page_{lang}.js"
            f.write_text("\n".join(re.findall(r"<script nonce=\"[^\"]+\">(.*?)</script>", page, re.S)), encoding="utf-8")
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr[:400]
    finally:
        srv.shutdown()
