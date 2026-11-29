# -*- coding: utf-8 -*-
"""0.52 (beta): the outside door for a tunnel that ends TLS on the company's computer (docs/CHANNELS.md).
Such a tunnel hands requests over from 127.0.0.1, so everything on this port must count as «from outside».
TEST · FICTIONAL — fictional people, no network."""
import http.client
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import page_guard as PG  # noqa: E402

HOST = "office-pc.fictional-net.ts.net"


@pytest.fixture
def doors(tmp_path, monkeypatch):
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
           "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
           "mail": {"user": "office@fictional.example"},
           "channels": {"enabled": True,
                        "web": {"port": 0, "public_url": "https://" + HOST, "tls_tunnel_port": 1, "guard": {"per_ip_min": 100000}},
                        "people": {"manager": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True}}}}
    C.deliver(cfg, "📬 TEST task FICTIONAL SIA", [[{"text": "✅", "callback_data": "fk:mail:T1:y"}]], lambda t, m: "")
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg["channels"]["web"]["tls_tunnel_port"] = 0
    assert CW.external_server(cfg, srv.RequestHandlerClass) is None          # off unless a port is set
    cfg["channels"]["web"]["tls_tunnel_port"] = 1
    ext = CW.ThreadingHTTPServer(("127.0.0.1", 0), CW.external_handler(srv.RequestHandlerClass))
    threading.Thread(target=ext.serve_forever, daemon=True).start()

    def req(port, path, host="127.0.0.1", headers=None, method="GET", server=None):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        cn.request(method, path, headers={"Host": host, **(headers or {})})
        r = cn.getresponse()
        if server is not None:
            server.append(r.getheader("Server") or "")
        return r.status, r.read().decode("utf-8", "replace")
    key = C.people(cfg)["manager"]["key"]
    yield cfg, key, (lambda *a, **k: req(srv.server_address[1], *a, **k)), (lambda *a, **k: req(ext.server_address[1], *a, **k))
    srv.shutdown()
    ext.shutdown()


def test_only_page_paths_from_outside(doors):
    cfg, key, inner, outer = doors
    for p in ("/", "/index.html", "/dashboard", "/favicon.ico", "/x/m"):
        assert outer(p, host=HOST)[0] == 404, p
    assert outer("/m/../x", host=HOST)[0] in (403, 404)         # inside /m the page itself still asks for the key
    assert outer("/m?k=" + key, host=HOST)[0] == 200


def test_local_only_pages_are_closed(doors):
    cfg, key, inner, outer = doors
    assert inner("/m/local")[0] == 200                       # this very computer
    for host in ("127.0.0.1", "localhost", HOST):
        assert outer("/m/local", host=host)[0] == 404, host


def test_outside_needs_sign_in_protection(doors):
    cfg, key, inner, outer = doors
    _, page_in = inner("/m?k=" + key)
    assert "TEST task FICTIONAL SIA" in page_in
    for host in (HOST, "localhost"):
        code, page_out = outer("/m?k=" + key, host=host)
        assert code == 200 and "TEST task FICTIONAL SIA" not in page_out, host


def test_forged_headers_do_not_make_it_local(doors):
    cfg, key, inner, outer = doors
    forged = {"Cf-Ray": "", "Cf-Connecting-Ip": "", "Cf-Ipcountry": "LV", "X-Forwarded-For": ""}
    assert outer("/m/local", host="localhost", headers=forged)[0] == 404
    code, page = outer("/m?k=" + key, host="localhost", headers=forged)
    assert "TEST task FICTIONAL SIA" not in page


def test_wrong_host_and_key(doors):
    cfg, key, inner, outer = doors
    assert outer("/m?k=" + key, host="evil.example")[0] == 403
    assert outer("/m?k=WRONG", host=HOST)[0] == 403


def test_server_header_names_no_python_version(doors):
    cfg, key, inner, outer = doors
    seen = []
    inner("/m?k=" + key, server=seen)
    outer("/m?k=" + key, host=HOST, server=seen)
    assert seen and all("Python" not in v for v in seen), seen


def test_a_tunnel_pointed_at_the_main_port_still_counts_as_outside(doors):
    """0.52.1: «never point the tunnel at the main port» — if it happens anyway, the proxy's own headers make it outside."""
    cfg, key, inner, outer = doors
    for h in ({"X-Forwarded-For": "203.0.113.5"}, {"X-Forwarded-Proto": "https"}, {"Forwarded": "for=203.0.113.5"},
              {"X-Forwarded-Host": HOST}):
        assert inner("/m/local", headers=h)[0] == 404, h
        code, page = inner("/m?k=" + key, host=HOST, headers=h)
        assert "TEST task FICTIONAL SIA" not in page, h


def test_without_forwarded_address_the_phone_cannot_pick_one(doors, monkeypatch):
    """0.52.1, channels.web.tls_tunnel_forwarded: false (a TCP pass-through adds no address): a header the phone sends
    is ignored, so changing it does not get round the wrong-key limit."""
    cfg, key, inner, outer = doors
    seen = []
    base = CW.make_handler(cfg)
    monkeypatch.setattr(PG, "ip_of", lambda h, _o=PG.ip_of: seen.append(_o(h)) or _o(h))
    for fwd, expect in ((True, "198.51.100.7"), (False, "outside")):
        ext = CW.ThreadingHTTPServer(("127.0.0.1", 0), CW.external_handler(base, fwd))
        threading.Thread(target=ext.serve_forever, daemon=True).start()
        seen.clear()
        cn = http.client.HTTPConnection("127.0.0.1", ext.server_address[1], timeout=10)
        cn.request("GET", "/m?k=WRONG", headers={"Host": HOST, "X-Forwarded-For": "198.51.100.7"})
        assert cn.getresponse().status == 403
        ext.shutdown()
        assert seen and set(seen) == {expect}, (fwd, seen)
