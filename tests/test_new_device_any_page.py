"""The «new device» line does not depend on which page of the link is opened first (TEST · FICTIONAL)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_page_guard import ANDROID, k, web  # noqa: E402, F401 — the same server and the same fictional people


@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize("path", ["/m/chat", "/m/chat/c", "/m/chat/prefs"])
def test_new_device_that_opens_the_chat_first(web, path, required):  # noqa: F811
    cfg, req, press, sent, srv = web
    cfg["channels"]["web"]["passkey"]["required"] = required
    req("GET", "/m?k=" + k(cfg))                                   # the person's phone is known
    sent.clear()
    req("GET", f"{path}?k={k(cfg)}", ua=ANDROID, cc="EE")
    assert [m for m in sent if "new device" in m["text"] and "Android · Chrome" in m["text"]]
    n = len(sent)
    req("GET", "/m?k=" + k(cfg), ua=ANDROID, cc="EE")
    assert len(sent) == n                                          # one line for one device, not one for every page


def test_a_page_inside_noticed_too_and_a_picture_is_not(web):  # noqa: F811
    import http.client
    cfg, req, press, sent, srv = web
    req("GET", "/m?k=" + k(cfg))
    sent.clear()

    def get(path, accept):
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        cn.request("GET", f"{path}?k={k(cfg)}", headers={"Host": "tasks.fictional.example", "User-Agent": ANDROID, "Accept": accept,
                                                         "Cf-Ray": "test", "Cf-Connecting-Ip": "203.0.113.20", "Cf-Ipcountry": "EE"})
        cn.getresponse().read()
    get("/m/sig", "*/*")                                           # a request of the page itself is not an opened page
    assert not sent
    get("/m/work", "text/html,application/xhtml+xml")
    assert len([m for m in sent if "new device" in m["text"]]) == 1
