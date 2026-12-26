"""0.99.75: system notifications do not pile up — one per kind (tag), shown by the service worker (mutable), and closed
by every page of the device when it opens, comes back into view or is closed.
TEST · FICTIONAL: every person and company here is invented."""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels_web as CW  # noqa: E402
import team_chat as TC  # noqa: E402
import web_push as WP  # noqa: E402
from test_team_chat import make_cfg  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    assert TC.push_sub(c, "boss", {"ep": "https://web.push.apple.com/TEST-boss", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) == ""
    return c


def sent(c):
    with open(os.path.join(c["_outbox"], "web_push.jsonl"), encoding="utf-8") as f:
        return [json.loads(x)["payload"] for x in f]


def test_one_notification_per_kind_and_service_worker_shows_it(cfg):
    for k in ("m", "u", "v"):
        TC._wpush(cfg, "boss", k, wait=True)
    nt = [p["notification"] for p in sent(cfg) if "notification" in p]
    assert [n["tag"] for n in nt] == ["fk-m", "fk-u", "fk-v"]
    assert all(n["mutable"] is True for n in nt)
    assert all(set(n) == {"title", "body", "navigate", "app_badge", "tag", "mutable"} for n in nt)   # still no name, no text


def test_service_worker_uses_the_same_tag():
    assert "tag:'fk-'+(d.k||'m')" in CW.SW_JS and "e.notification.close()" in CW.SW_JS


def test_clear_script_closes_all_on_open_return_and_close():
    j = CW.CLEAR_JS
    assert "getRegistrations" in j and "getNotifications" in j and "n.close()" in j
    for ev in ("visibilitychange", "'focus'", "'pagehide'", "'beforeunload'"):
        assert ev in j


def test_every_shell_page_clears_once():
    h = CW.shell({}, "TEST", "<p>TEST Ozols SIA</p>")
    assert h.count(CW.CLEAR_JS) == 1 and "<script>" + CW.CLEAR_JS + CW.PTR_JS + CW.BACKBTN_JS + "</script>" in h


def test_page_with_strict_csp_gets_it_inside_its_nonce_script():
    inner = '<p>TEST</p><script nonce="abc-123">var a=1;</script>'
    h = CW.shell({}, "TEST", inner)
    assert '<script nonce="abc-123">' + CW.CLEAR_JS + CW.PTR_JS + CW.BACKBTN_JS + "var a=1;" in h
    assert len(re.findall(r"<script(?![^>]*nonce)", h)) == 0


def test_page_csp_gives_the_plain_script_a_nonce():
    b, csp = CW.page_csp(CW.shell({}, "TEST", "<p>TEST</p>").encode())
    assert len(re.findall(rb"<script(?![^>]*nonce)", b)) == 0 and "script-src 'nonce-" in csp
