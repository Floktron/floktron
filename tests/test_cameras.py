# -*- coding: utf-8 -*-
"""Site cameras (TEST · FICTIONAL): status from the latest frame, demo cameras are link-only and never fetched,
passwords never shown, only images are saved, the dashboard block. No network, no real camera."""
import datetime
import io
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import cameras as cm  # noqa: E402
import dashboard as db  # noqa: E402

JPG = b"\xff\xd8\xff\xe0" + b"0" * 64
NOW = datetime.datetime(2026, 11, 27, 19, 40)


def cfg(items, lang="en"):
    return {"company": {"language": lang}, "cameras": {"enabled": True, "every_minutes": 15, "items": items}}


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_mask_hides_password():
    assert cm.mask("rtsp://admin:s3cret@10.0.0.2:554/s") == "rtsp://admin:***@10.0.0.2:554/s"
    assert "s3cret" not in cm.mask("http://u:s3cret@cam/snap.jpg")


def test_snapshot_saved_and_demo_never_fetched(tmp_path):
    calls = []

    def opener(req, timeout=0):
        calls.append(req.full_url)
        return Resp(JPG)
    c = cfg([{"id": "gate", "name": "Gate (TEST)", "snapshot": "http://192.0.2.20/snap.jpg"},
             {"id": "demo1", "name": "Camera 1", "demo": True, "url": "https://example.org/cam", "snapshot": "http://example.org/x.jpg"}])
    res = cm.snap(c, str(tmp_path), opener=opener)
    assert calls == ["http://192.0.2.20/snap.jpg"]
    assert res[0]["ok"] and not res[1]["ok"]
    assert (tmp_path / "cameras" / "gate.jpg").read_bytes() == JPG
    assert not (tmp_path / "cameras" / "demo1.jpg").exists()


def test_not_an_image_is_refused(tmp_path):
    c = cfg([{"id": "gate", "snapshot": "http://192.0.2.20/snap.jpg"}])
    ok, note = cm.snap_one(c, str(tmp_path), cm.ccfg(c)["items"][0], opener=lambda r, timeout=0: Resp(b"<html>login</html>"))
    assert not ok and not (tmp_path / "cameras" / "gate.jpg").exists()


def test_status_fresh_stale_never_link(tmp_path):
    d = tmp_path / "cameras"
    d.mkdir()
    for n, age in (("a", 10), ("b", 6 * 60)):
        p = d / f"{n}.jpg"
        p.write_bytes(JPG)
        t = time.mktime((NOW - datetime.timedelta(minutes=age)).timetuple())
        os.utime(p, (t, t))
    c = cfg([{"id": "a", "snapshot": "http://192.0.2.1/s.jpg"}, {"id": "b", "snapshot": "http://192.0.2.2/s.jpg"},
             {"id": "c", "snapshot": "rtsp://192.0.2.3/s"}, {"id": "d", "demo": True, "url": "https://example.org/cam"}])
    r = cm.collect(c, str(tmp_path), NOW)
    assert [x["st"] for x in r["cams"]] == ["ok", "warn", "warn", "idle"]
    assert r["on"] == 1 and r["off"] == 2 and r["attention"]


def test_only_https_links(tmp_path):
    r = cm.collect(cfg([{"id": "d", "demo": True, "url": "javascript:alert(1)"}]), str(tmp_path), NOW)
    assert r["cams"][0]["url"] == ""


def test_dashboard_block_marks_examples(tmp_path):
    c = cfg([{"id": "demo1", "name": "Камера 1", "demo": True, "url": "https://example.org/cam", "source": "Example Cams"}], "ru")
    D = db.collect(c, str(tmp_path), NOW)
    D["_outdir"] = str(tmp_path)
    page = db.render(D)
    assert 'id="cameras"' in page and "пример" in page and "не объект клиента" in page and "Example Cams" in page
    assert "<iframe" not in page


def test_no_block_when_off(tmp_path):
    D = db.collect({"company": {"language": "en"}}, str(tmp_path), NOW)
    D["_outdir"] = str(tmp_path)
    assert 'id="cameras"' not in db.render(D)


def test_button_labels():
    """Own camera → «View site»; a link-only public example keeps «Open camera» (TEST · FICTIONAL)."""
    import cameras
    for lang, own, demo in (("en", "View site", "Open camera"), ("ru", "Смотреть объект", "Открыть камеру"),
                            ("lv", "Skatīt objektu", "Atvērt kameru")):
        L = cameras.texts(lang)
        assert (L["open"], L["open_demo"]) == (own, demo)


def test_check_says_in_plain_words_what_is_wrong(tmp_path, capsys):
    """0.47: `cameras.py check` — one try per camera and what to do, the password never shown (TEST · FICTIONAL)."""
    import urllib.error

    def opener(req, timeout=0):
        if "gate" in req.full_url:
            return io.BytesIO(cm.JPEG + b"x" * 50)
        if "login" in req.full_url:
            return io.BytesIO(b"<html>login</html>")
        if "yard" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
        raise TimeoutError("timed out")

    c = cfg([{"id": "gate", "name": "Gate TEST", "snapshot": "http://user:secret@192.0.2.10/gate.jpg"},
             {"id": "yard", "name": "Yard TEST", "snapshot": "http://192.0.2.11/yard.jpg"},
             {"id": "shop", "name": "Shop TEST", "snapshot": "http://192.0.2.12/shop.jpg"},
             {"id": "door", "name": "Door TEST", "snapshot": "http://192.0.2.13/login"},
             {"id": "ftp", "name": "Old TEST", "snapshot": "ftp://192.0.2.14/x.jpg"},
             {"id": "pub", "name": "Example", "demo": True, "url": "https://cams.example/1"}])
    res = {r["id"]: r for r in cm.check(c, str(tmp_path), opener=opener)}
    assert res["gate"]["ok"] and res["gate"]["plain"].startswith("works") and "secret" not in res["gate"]["address"]
    assert "user name or password" in res["yard"]["plain"]
    assert "another site" in res["shop"]["plain"] and "docs/CAMERAS.md" in res["shop"]["plain"]
    assert "login page" in res["door"]["plain"]
    assert "must start with" in res["ftp"]["plain"]
    assert res["pub"]["note"] == "link only" and "link only" in res["pub"]["plain"]
    assert [r["id"] for r in cm.check(c, str(tmp_path), only="yard", opener=opener)] == ["yard"]
    assert "ffmpeg" in cm.explain("rtsp needs ffmpeg (brew install ffmpeg)") and "stream path" in cm.explain("no frame from rtsp")
    assert cm.explain("something new") == "no frame: something new"


def test_snapshot_with_a_password(tmp_path, monkeypatch):
    """A camera that asks for a password (Basic, Digest): a real local server (TEST · FICTIONAL)."""
    import base64
    import hashlib
    import http.server
    import threading
    from urllib.request import parse_http_list, parse_keqv_list

    def md5(s):
        return hashlib.md5(s.encode()).hexdigest()
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            a = self.headers.get("Authorization", "")
            seen.append((self.server.server_port, self.path, a))
            if self.path == "/away":
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{other.server_port}/basic")
                self.end_headers()
                return
            d = parse_keqv_list(parse_http_list(a[7:])) if a.startswith("Digest ") else {}
            good = {"/basic": a == "Basic " + base64.b64encode(b"u:p@s:s").decode(),
                    "/digest": bool(d) and d.get("response") == md5(":".join(
                        [md5("u:cam:p@s:s"), d["nonce"], d["nc"], d["cnonce"], d["qop"], md5("GET:/digest")]))}.get(self.path)
            self.send_response(200 if good else 401)
            if not good:
                self.send_header("WWW-Authenticate", 'Basic realm="cam"' if self.path == "/basic" else 'Digest realm="cam", nonce="n1", qop="auth"')
            self.end_headers()
            self.wfile.write(JPG if good else b"")
    srv, other = (http.server.ThreadingHTTPServer(("127.0.0.1", 0), H) for _ in range(2))
    for x in (srv, other):
        threading.Thread(target=x.serve_forever, daemon=True).start()
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")          # a password never goes through a proxy

    def one(path, pw="p%40s%3As"):
        return cm.snap_one({}, str(tmp_path), {"id": "gate", "snapshot": f"http://u:{pw}@127.0.0.1:{srv.server_port}{path}"})
    try:
        assert one("/basic") == (True, "ok") and one("/digest") == (True, "ok")
        for p in ("/basic", "/digest"):
            ok, note = one(p, "wrong")
            n = len(seen)
            assert not ok and "user name or password" in cm.explain(note) and "wrong" not in note
            one(p, "wrong")
            assert sum(bool(a) for _, _, a in seen[n:]) == 1        # one try per frame: the camera must not lock the user
        # the check saw a home address, the request reached the open internet (DNS changed in between, or https → http)
        monkeypatch.setattr(cm, "_outside", lambda h: False)
        monkeypatch.setattr(cm, "_open_net", lambda a: True)
        n = len(seen)
        ok, note = one("/basic")
        assert not ok and "unprotected" in cm.explain(note) and len(seen) == n
        monkeypatch.undo()
        monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
        assert not one("/away")[0]                                  # sent to another address: the password stays
        assert all(not a for port, _, a in seen if port == other.server_port)
    finally:
        for x in (srv, other):
            x.shutdown()
            x.server_close()


def test_password_is_not_sent_over_open_http():
    """http + a password + an address on the internet: nothing is sent; home network, VPN and https are fine."""
    import pytest
    for a in ("http://u:s3cret@8.8.8.8/s.jpg", "http://u:s3cret@[2001:4860:4860::8888]/s.jpg"):
        ok, note = cm.snap_one({}, "/nonexistent", {"id": "x", "snapshot": a}, opener=lambda *b, **k: pytest.fail("sent"))
        assert not ok and "s3cret" not in note and "unprotected" in cm.explain(note)
    for a in ("http://u:p@192.168.1.20:81/s.jpg?ch=1", "http://u:p@100.64.0.5/s.jpg", "https://u:p@8.8.8.8/s.jpg"):
        clean, login = cm._http(a)
        assert "u:p@" not in clean and login
    assert cm._http("http://u:p@192.168.1.20:81/s.jpg?ch=1")[0] == "http://192.168.1.20:81/s.jpg?ch=1"
    assert cm._http("http://8.8.8.8/s.jpg") == ("http://8.8.8.8/s.jpg", None)


def test_password_with_raw_signs_is_never_shown_or_sent():
    import pytest
    for a in ("http://u:s3/cret@10.0.0.1/x", "http://u:12/s3cret@10.0.0.1/x", "http://u:s3#cret@10.0.0.1/x", "http://u:s3@cret@10.0.0.1/x",
              "http://:s3cret@10.0.0.1/x", "rtsp://u:s3/cret@10.0.0.1/x"):
        assert "cret" not in cm.mask(a) and "s3" not in cm.mask(a) and cm.mask(a).endswith(":***@10.0.0.1/x")
    for a in ("http://u:s3/cret@10.0.0.1/x", "http://u:12/s3cret@10.0.0.1/x", "http://u:s3#cret@10.0.0.1/x", "http://u:s3?cret@10.0.0.1/x"):
        ok, note = cm.snap_one({}, "/nonexistent", {"id": "x", "snapshot": a}, opener=lambda *b, **k: pytest.fail("sent"))
        assert not ok and "s3" not in note and "cret" not in note and "%2F" in cm.explain(note)
    assert cm.mask("http://192.168.1.20:81/s.jpg") == "http://192.168.1.20:81/s.jpg"
    assert cm._open_net("2002:808:808::1") and cm._open_net("::ffff:8.8.8.8") and not cm._open_net("fe80::1%en0")
