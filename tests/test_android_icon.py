"""0.68.1 — Android: the home-screen icon opens with the key from any page; a note inside a messenger's built-in browser;
the device signal goes out with high urgency. TEST · FICTIONAL data only."""
import json
import re

from test_team_chat import cfg, serve, team_id  # noqa: F401  (sets the path; pytest fixture and helpers)
import channels_web as CW  # noqa: E402
import team_chat as TC  # noqa: E402

CHROME = "Mozilla/5.0 (Linux; Android 14; SM-A546B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
WEBVIEW = ("Mozilla/5.0 (Linux; Android 14; SM-A546B Build/UP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
           "Chrome/131.0.0.0 Mobile Safari/537.36 Telegram-Android/11.5.3")


def manifests(page):
    return re.findall(r'<link rel="manifest" href="([^"]+)"', page)


def test_every_page_carries_the_manifest_with_the_key(cfg, monkeypatch):  # noqa: F811
    import channels as C
    srv, req = serve(cfg, monkeypatch)
    try:
        k = C.people(cfg)["w1"]["key"]
        want = "/m/manifest.webmanifest?k=" + k
        for path in ("/m", "/m/chat", "/m/chat/c?id=" + team_id(cfg), "/m/chat/prefs"):
            st, body, _ = req("GET", path, headers={"User-Agent": CHROME})
            page = body.decode()
            assert st == 200, path
            assert manifests(page) == [want], path                     # exactly one, with this person's key
            assert "inside another app" not in page, path
        st, man, _ = req("GET", "/m/manifest.webmanifest?k=" + k)
        j = json.loads(man)
        assert j["start_url"] == "/m?k=" + k and j["scope"] == "/m"
    finally:
        srv.shutdown()


def test_messenger_browser_gets_a_note_and_no_key_page_explains(cfg, monkeypatch):  # noqa: F811
    srv, req = serve(cfg, monkeypatch)
    try:
        for path in ("/m", "/m/chat"):
            page = req("GET", path, headers={"User-Agent": WEBVIEW})[1].decode()
            assert "inside another app" in page and "Install app" in page, path
        st, body, _ = req("GET", "/m", who=None, cookie="")
        assert st == 403 and "Install app" in body.decode() and "Add to Home Screen" in body.decode()
    finally:
        srv.shutdown()


def test_samsung_browser_is_sent_to_chrome(cfg, monkeypatch):  # noqa: F811
    sb = ("Mozilla/5.0 (Linux; Android 14; SAMSUNG SM-A546B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/26.0 "
          "Chrome/122.0.0.0 Mobile Safari/537.36")
    srv, req = serve(cfg, monkeypatch)
    try:
        page = req("GET", "/m", headers={"User-Agent": sb})[1].decode()
        assert "Samsung browser" in page and "Chrome" in page and "inside another app" not in page
    finally:
        srv.shutdown()


def test_inapp_detection():
    class H:
        def __init__(self, ua):
            self.headers = {"User-Agent": ua}
    assert CW.inapp(H(WEBVIEW)) and not CW.inapp(H(CHROME))
    assert not CW.inapp(H("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Version/18.1 Mobile/15E148 Safari/604.1"))


def test_device_signal_is_high_urgency():
    src = open(TC.__file__, encoding="utf-8").read()
    body = src.split("def _wpush", 1)[1].split("\ndef ", 1)[0]
    assert 'urg = "high"' in body and '"normal"' not in body


def test_manifest_is_complete_for_samsung_internet(cfg, monkeypatch):  # noqa: F811
    """Samsung Internet calls a page an app only with an id, a name, a standalone start_url and both a 192 and a 512 icon."""
    import struct
    import channels as C
    srv, req = serve(cfg, monkeypatch)
    try:
        k = C.people(cfg)["w1"]["key"]
        j = json.loads(req("GET", "/m/manifest.webmanifest?k=" + k)[1])
        assert j["id"] == "/m" and j["name"] and j["short_name"] and j["display"] == "standalone"
        sizes = {i["sizes"]: i["src"] for i in j["icons"]}
        assert set(sizes) == {"192x192", "512x512"}
        for size, src in sizes.items():
            st, png, _ = req("GET", src)
            assert st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n", src
            w, h = struct.unpack(">II", png[16:24])
            assert f"{w}x{h}" == size, src
        sw = req("GET", "/m/sw.js")[1].decode()
        assert "'fetch'" in sw                                          # an installable page needs a worker with a fetch handler
    finally:
        srv.shutdown()
