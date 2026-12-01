# -*- coding: utf-8 -*-
"""0.6x: the task page and the sign-in page carry a Content-Security-Policy with a fresh nonce, like the team chat.
TEST · FICTIONAL — fictional people, no network beyond 127.0.0.1."""
import http.client
import os
import re
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402


@pytest.fixture
def page(tmp_path):
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
           "telegram": {"data_dir": str(tmp_path / "data")},
           "channels": {"enabled": True, "web": {"port": 0},
                        "people": {"site1": {"name": "Jānis TEST (fictional)", "channel": "web"}}}}
    C.deliver(cfg, "📬 TEST task <script>alert(1)</script> FICTIONAL SIA", [], lambda t, m: "")
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    key = C.people(cfg)["site1"]["key"]

    def get(path):
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        cn.request("GET", path, headers={"Host": "127.0.0.1"})
        r = cn.getresponse()
        return r.getheader("Content-Security-Policy") or "", r.read().decode("utf-8", "replace")
    yield get, key
    srv.shutdown()


def test_task_page_has_csp_with_nonce(page):
    get, key = page
    csp, body = get(f"/m?k={key}")
    m = re.search(r"script-src 'nonce-([\w-]+)'", csp)
    assert m, csp
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp and "unsafe-inline'; img" in csp
    assert "<script>" not in body                       # every own script carries the nonce
    assert f'<script nonce="{m.group(1)}">' in body
    assert "<script>alert(1)" not in body                # task text stays escaped


def test_nonce_is_fresh_each_time(page):
    get, key = page
    a, _ = get(f"/m?k={key}")
    b, _ = get(f"/m?k={key}")
    assert a != b


def test_page_csp_helper():
    b, csp = CW.page_csp(b"<p>x</p><script>1</script>")
    n = re.search(r"nonce-([\w-]+)", csp).group(1)
    assert b == f'<p>x</p><script nonce="{n}">1</script>'.encode()
