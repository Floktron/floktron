# -*- coding: utf-8 -*-
"""Partners and the company profile (0.51, scripts/partners.py, docs/PARTNERS.md): linked companies (A) and a link for an
investor (C). Two fictional companies, each with its own FLOKTRON, folder and web server on this computer.
TEST · FICTIONAL — fictional companies and people; no internet."""
import datetime
import http.client
import json
import os
import stat
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import dashboard  # noqa: E402
import page_guard as PG  # noqa: E402
import partners as PT  # noqa: E402

REG_A, REG_B = "40000000001", "40000000002"
CSV = ("regcode;sepa;name;name_before_quotes;name_in_quotes;name_after_quotes;without_quotes;regtype;regtype_text;type;type_text;"
       "registered;terminated;closed;address;index;addressid;region;city;atvk;reregistration_term\n"
       f"{REG_A};;TEST Flīzes SIA · FICTIONAL;;;;;K;;SIA;;2015-03-02;;;Rīga, TEST iela 1;LV-1000;;;;;\n"
       f"{REG_B};;TEST Būve SIA · FICTIONAL;;;;;K;;SIA;;2024-06-10;;;Rīga, TEST iela 2;LV-1000;;;;;\n"
       "40000000003;;TEST Cits SIA · FICTIONAL;;;;;K;;SIA;;2010-01-01;2020-05-05;L;Rīga;LV-1000;;;;;\n")


def make_cfg(tmp_path, name, reg, **extra):
    d = tmp_path / name
    d.mkdir()
    people = {"boss": {"name": f"Boss {name} TEST (fictional)", "channel": "web", "manager": True},
              "w1": {"name": f"Worker {name} TEST (fictional)", "channel": "web"}}
    return {"_path": str(d / "config.yaml"), "_outbox": str(d), "company": {"language": "en", "name": f"{name} TEST"},
            "telegram": {"data_dir": str(d / "data"), "manager_chat_ids": ["111"]},
            "channels": {"enabled": True, "people": people, "web": {"port": 0, "public_url": "", "guard": {"per_ip_min": 100000}}},
            "partners": {"enabled": True, "allow_local": True, "dir": str(d / "partners"),
                         "profile": {"name": f"{name} SIA · FICTIONAL", "reg_no": reg, "country": "LV", "industry": "tiles TEST",
                                     "region": "Riga", "offers": ["tiles", "adhesive"], "since": "2015", "site": "https://example.invalid",
                                     "director": "SHOULD NOT LEAK", "phone": "+371 00000000"}, **extra}}


class Firm:
    def __init__(self, cfg, monkeypatch):
        monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
        self.cfg = cfg
        self.srv = CW.server(cfg, port=0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]
        cfg["channels"]["web"]["public_url"] = f"http://127.0.0.1:{self.port}"

    def req(self, method, path, who=None, body=None, headers=None):
        cn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": "127.0.0.1"}
        if who:
            k = C.people(self.cfg)[who]["key"]
            h["Cookie" if method == "GET" else "X-Floktron-Key"] = ("fk_k=" + k) if method == "GET" else k
        h.update(headers or {})
        data = json.dumps(body).encode() if body is not None else None
        if data is not None:
            h["Content-Type"] = "application/json"
        cn.request(method, path, body=data, headers=h)
        r = cn.getresponse()
        out = r.read()
        cn.close()
        return r.status, out, dict(r.getheaders())

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


@pytest.fixture
def two(tmp_path, monkeypatch):
    a = Firm(make_cfg(tmp_path, "Shop", REG_A), monkeypatch)
    b = Firm(make_cfg(tmp_path, "Builder", REG_B), monkeypatch)
    yield a, b
    a.close()
    b.close()


def link_up(a, b):
    code, err = PT.invite(a.cfg, "boss")
    assert code.startswith(PT.CODE_PREFIX) and not err
    lid, err = PT.accept(b.cfg, "boss", code)
    assert lid and not err, err
    return code


# ------------------------------------------------------------------ off by default
def test_off_by_default(tmp_path, monkeypatch):
    c = make_cfg(tmp_path, "Off", REG_A)
    c["partners"]["enabled"] = False
    f = Firm(c, monkeypatch)
    try:
        assert f.req("GET", "/p/card", headers={"Authorization": "Bearer " + "x" * 40})[0] == 404
        assert f.req("GET", "/m/partners", "boss")[0] == 404
        assert PT.card(c, C.people(c)["boss"]) == "" and PT.dash(c) is None
        assert PT.invite(c)[0] == ""
    finally:
        f.close()


# ------------------------------------------------------------------ A) linked companies
def test_invite_links_both_sides_with_ticked_fields_only(two):
    a, b = two
    link_up(a, b)
    la, lb = PT.load(a.cfg)["links"], PT.load(b.cfg)["links"]
    assert len(la) == len(lb) == 1
    assert lb[0]["card"]["name"] == "Shop SIA · FICTIONAL" and la[0]["card"]["name"] == "Builder SIA · FICTIONAL"
    for card in (la[0]["card"], lb[0]["card"]):
        assert "director" not in card and "phone" not in card and "SHOULD NOT LEAK" not in json.dumps(card)
    # the keys others use to read us are kept only as a hash
    raw = open(PT._path(a.cfg), encoding="utf-8").read()
    assert lb[0]["out"] not in raw
    if os.name != "nt":                     # Windows has no Unix file modes; the folder is the user's own
        assert stat.S_IMODE(os.stat(PT._path(a.cfg)).st_mode) == 0o600


def test_code_is_one_use_and_expires(two):
    a, b = two
    code = link_up(a, b)
    lid, err = PT.accept(b.cfg, "boss", code)
    assert not lid and err == PT.tx(b.cfg)["e_used"]
    code2, _ = PT.invite(a.cfg)
    st = PT.load(a.cfg)
    st["invites"][-1]["exp"] = 1
    PT.save(a.cfg, st)
    assert PT.accept(b.cfg, "boss", code2)[0] == ""
    assert PT.accept(b.cfg, "boss", "FLK-P1.garbage")[1] == PT.tx(b.cfg)["e_code"]
    own, _ = PT.invite(a.cfg)
    assert PT.accept(a.cfg, "boss", own)[1] == PT.tx(a.cfg)["e_self"]


def test_ticks_change_what_the_partner_sees(two):
    a, b = two
    link_up(a, b)
    PT.set_ticks(a.cfg, ["name", "industry"])
    assert set(PT.refresh(b.cfg).values()) == {"ok"}
    card = PT.load(b.cfg)["links"][0]["card"]
    assert card["name"] == "Shop SIA · FICTIONAL" and card["industry"] == "tiles TEST"
    assert "offers" not in card and "reg_no" not in card and "region" not in card


def test_close_access_stops_the_key_at_once(two):
    a, b = two
    link_up(a, b)
    out = PT.load(b.cfg)["links"][0]["out"]
    assert a.req("GET", "/p/card", headers={"Authorization": "Bearer " + out})[0] == 200
    assert PT.revoke(a.cfg, PT.load(a.cfg)["links"][0]["id"])
    assert PT.load(a.cfg)["links"] == []
    assert a.req("GET", "/p/card", headers={"Authorization": "Bearer " + out})[0] == 403
    lb = PT.load(b.cfg)["links"][0]          # A told B «bye»: B's side shows «closed by the partner»
    assert lb["state"] == "gone" and lb["out"] == ""


def test_wrong_key_and_bad_requests(two):
    a, _ = two
    assert a.req("GET", "/p/card")[0] == 403
    assert a.req("GET", "/p/card", headers={"Authorization": "Bearer " + "A" * 43})[0] == 403
    assert a.req("POST", "/p/accept", body={"c": "x" * 24, "u": "", "t": "y" * 43})[0] == 404
    assert a.req("POST", "/p/accept", body={"c": "x" * 24, "t": "<script>"})[0] == 400
    assert a.req("POST", "/p/bye", body={})[0] == 403
    assert a.req("GET", "/p/nothing")[0] == 404


def test_partner_card_is_data_not_markup(two):
    a, b = two
    b.cfg["partners"]["profile"]["name"] = "<script>alert(1)</script> TEST"
    b.cfg["partners"]["profile"]["site"] = "javascript:alert(1)"
    link_up(a, b)
    st, body, hd = a.req("GET", "/m/partners", "boss")
    assert st == 200 and b"<script>alert(1)" not in body and b"&lt;script&gt;alert(1)" in body and b"javascript:alert" not in body
    assert "script-src 'nonce-" in hd["Content-Security-Policy"]
    assert PT.clean_card({"name": "x\x00y", "evil": 1, "open": {"status": "bad", "registered": "1 OR 1"}}) == {"name": "x y"}


def test_url_rules(tmp_path):
    c = make_cfg(tmp_path, "Rules", REG_A)
    c["partners"]["allow_local"] = False
    for u in ("http://example.com", "https://10.0.0.1/", "https://127.0.0.1:9", "https://192.168.1.5", "ftp://x", "https://u:p@example.com", ""):
        assert not PT.url_ok(c, u), u
    c["partners"]["allow_local"] = True
    assert PT.url_ok(c, "http://127.0.0.1:9") and not PT.url_ok(c, "http://example.com")
    assert not PT.url_ok(c, "http://127.0.0.1:9/other/path") and not PT.url_ok(c, "http://127.0.0.1:9/?x=1")


# ------------------------------------------------------------------ C) a link for an investor
def test_investor_link_closes_by_itself_and_by_hand(two):
    a, _ = two
    url, err = PT.view_new(a.cfg, ["name", "industry"], 7, "Investor TEST")
    assert url and not err
    path = url[len(PT.public_base(a.cfg)):]
    st, body, hd = a.req("GET", path)
    assert st == 200 and "Shop SIA · FICTIONAL".encode() in body and b"tiles TEST" in body
    assert b"adhesive" not in body and REG_A.encode() not in body and b"SHOULD NOT LEAK" not in body
    assert "noindex" in hd["X-Robots-Tag"] and "script-src" not in hd["Content-Security-Policy"]
    assert PT.load(a.cfg)["views"][0]["opens"] == 1
    vid = PT.load(a.cfg)["views"][0]["id"]
    assert PT.view_close(a.cfg, vid)
    assert a.req("GET", path)[0] == 410
    url2, _ = PT.view_new(a.cfg, ["name"], 500)              # at most 90 days
    v = PT.load(a.cfg)["views"][-1]
    assert v["exp"] - v["ts"] <= 90 * 86400 + 1
    v["exp"] = 1
    st_ = PT.load(a.cfg)
    st_["views"][-1]["exp"] = 1
    PT.save(a.cfg, st_)
    assert a.req("GET", url2[len(PT.public_base(a.cfg)):])[0] == 410
    assert a.req("GET", "/p/v/" + "z" * 32)[0] == 410


# ------------------------------------------------------------------ open data, the score (off), plates
def test_facts_from_the_register_open_data(tmp_path, two):
    a, b = two
    src = tmp_path / "register.csv"
    src.write_text(CSV, encoding="utf-8")
    f, err = PT.facts(a.cfg, str(src), today=datetime.date(2026, 11, 29))
    assert not err and f["status"] == "active" and f["registered"] == "2015-03-02" and f["form"] == "SIA" and "CC0" in f["src"]
    a.cfg["partners"]["profile"]["reg_no"] = "40000000003"
    assert PT.facts(a.cfg, str(src))[0]["status"] == "terminated"
    a.cfg["partners"]["profile"]["reg_no"] = "123"
    assert PT.facts(a.cfg, str(src))[1]
    a.cfg["partners"]["profile"]["reg_no"] = REG_A
    PT.facts(a.cfg, str(src), today=datetime.date(2026, 11, 29))
    link_up(a, b)
    assert PT.load(b.cfg)["links"][0]["card"]["open"]["registered"] == "2015-03-02"


def test_score_is_off_until_switched_on(tmp_path, two):
    a, _ = two
    src = tmp_path / "register.csv"
    src.write_text(CSV, encoding="utf-8")
    PT.facts(a.cfg, str(src))
    body = a.req("GET", "/m/partners", "boss")[1]
    assert b"/10" not in body and PT.dash(a.cfg)["score"] is None
    a.cfg["partners"]["score"] = True
    body = a.req("GET", "/m/partners", "boss")[1]
    assert b"10/10" in body and b"not a credit assessment" in body
    assert PT.score({"status": "active", "registered": "2026-06-01"}, datetime.date(2026, 11, 29)) == 4
    assert PT.score({"status": "terminated", "registered": "2010-01-01"}) == 1 and PT.score({}) is None


def test_check_yourself_plates_are_links_only(two):
    a, _ = two
    body = a.req("GET", "/m/partners", "boss")[1].decode("utf-8")
    for name, url in PT.CHECK["LV"]:
        assert name in body and f'href="{url}"' in body
    assert 'rel="noopener noreferrer"' in body


# ------------------------------------------------------------------ the page, the dashboard
def test_page_only_for_the_manager_and_api(two):
    a, b = two
    assert a.req("GET", "/m/partners", "w1")[0] == 404
    assert b'href="/m/partners"' in a.req("GET", "/m", "boss")[1] and b'href="/m/partners"' not in a.req("GET", "/m", "w1")[1]
    st, body, _ = a.req("POST", "/m/partners/api", "boss", {"op": "invite"})
    code = json.loads(body)["code"]
    assert st == 200 and code.startswith(PT.CODE_PREFIX)
    st, body, _ = b.req("POST", "/m/partners/api", "boss", {"op": "accept", "code": code})
    assert st == 200 and json.loads(body)["ok"]
    assert b.req("POST", "/m/partners/api", "w1", {"op": "invite"})[0] == 404
    st, body, _ = a.req("POST", "/m/partners/api", "boss", {"op": "view", "fields": ["name"], "days": 14, "label": "TEST"})
    assert st == 200 and "/p/v/" in json.loads(body)["url"]
    assert a.req("POST", "/m/partners/api", "boss", {"op": "share", "fields": ["name"]})[0] == 200
    assert PT.linked_ticks(a.cfg) == ("name",)
    # from outside only with sign-in protection
    st, body, _ = a.req("GET", "/m/partners", "boss", headers={"Cf-Ray": "t", "Cf-Connecting-Ip": "203.0.113.9"})
    assert st == 200 and b"data-op" not in body


def test_dashboard_card(two):
    a, b = two
    link_up(a, b)
    PT.view_new(a.cfg, ["name"], 7, "Investor TEST")
    D = dashboard.collect(a.cfg, C.data_dir(a.cfg))
    html = dashboard.render(D)
    assert 'id="partners"' in html and "Builder SIA · FICTIONAL" in html and "Investor TEST" in html and "/m/local?p=partners" in html
    assert PT.load(a.cfg)["links"][0]["out"] not in html and "/10" not in html


# ------------------------------------------------------------------ 0.52.1: after the outside review of 0.52.0
def test_partner_facts_are_their_own_words(tmp_path, two):
    """A linked company's card — its «open-data» facts too — is what it says about itself: marked, never scored."""
    a, b = two
    src = tmp_path / "register.csv"
    src.write_text(CSV, encoding="utf-8")
    PT.facts(a.cfg, str(src))                                # A's own facts: «TEST Flīzes SIA · FICTIONAL»
    b.cfg["partners"]["score"] = True
    link_up(a, b)
    body = b.req("GET", "/m/partners", "boss")[1].decode("utf-8")
    t = PT.tx(b.cfg)
    assert t["claim"] in body                                # the partner's facts are marked as its own words
    assert t["mismatch"] in body                             # card name «Shop SIA» ≠ open-data name «TEST Flīzes SIA»
    assert body.count("/10") == 0                            # no summary of a partner's own claims, even with the score on
    own = a.req("GET", "/m/partners", "boss")[1].decode("utf-8")
    assert t["claim"] not in own and PT.tx(a.cfg)["open_src"] in own   # our own facts keep their source line


def test_keys_do_not_cross(two):
    """A partner's key is not an investor link and the other way round; a wrong key closes nothing."""
    a, b = two
    link_up(a, b)
    out = PT.load(b.cfg)["links"][0]["out"]
    url, _ = PT.view_new(a.cfg, ["name"], 7, "Investor TEST")
    vtok = url.rsplit("/", 1)[1]
    assert a.req("GET", "/p/v/" + out)[0] == 410
    assert a.req("GET", "/p/card", headers={"Authorization": "Bearer " + vtok})[0] == 403
    assert a.req("POST", "/p/bye", body={}, headers={"Authorization": "Bearer " + vtok})[0] == 403
    assert PT.load(a.cfg)["links"][0]["state"] == "ok"
    assert a.req("GET", "/p/card", headers={"Authorization": "Bearer " + out})[0] == 200


def test_partner_closed_it_and_said_nothing(two):
    """The partner removed the link but its «bye» was lost: our next refresh sees 403 and closes it both ways."""
    a, b = two
    link_up(a, b)
    a_reads_b = PT.load(a.cfg)["links"][0]["out"]
    assert b.req("GET", "/p/card", headers={"Authorization": "Bearer " + a_reads_b})[0] == 200
    st = PT.load(a.cfg)
    b_reads_a = PT.load(b.cfg)["links"][0]["out"]
    st["links"] = []                                         # A forgets the link without telling B
    PT.save(a.cfg, st)
    assert set(PT.refresh(b.cfg).values()) == {"gone"}
    lb = PT.load(b.cfg)["links"][0]
    assert lb["state"] == "gone" and lb["out"] == "" and lb["in"] == ""
    assert b.req("GET", "/p/card", headers={"Authorization": "Bearer " + a_reads_b})[0] == 403
    assert b_reads_a                                         # (B had a key to A; A's side no longer knows it)


def test_inner_addresses_hidden_in_ipv6():
    import ipaddress as ip
    for x in ("64:ff9b::a00:1", "64:ff9b::7f00:1", "::ffff:10.0.0.1", "2002:a00:1::1", "::127.0.0.1", "::ffff:192.168.1.5",
              "100.98.0.1", "fd00::1", "fe80::1"):
        assert not PT._global(ip.ip_address(x)), x
    for x in ("8.8.8.8", "2606:4700::1111", "64:ff9b::808:808"):
        assert PT._global(ip.ip_address(x)), x


def test_partner_answer_key_must_be_plain(two, monkeypatch):
    a, b = two
    code, _ = PT.invite(a.cfg)
    monkeypatch.setattr(PT, "_call", lambda *x, **k: (200, {"ok": True, "t": "x" * 30 + "\r\nX-Evil: 1"}))
    assert PT.accept(b.cfg, "boss", code) == ("", PT.tx(b.cfg)["e_net"])
    assert PT.load(b.cfg)["links"] == []


def test_a_partner_that_drips_bytes_is_cut(tmp_path, monkeypatch):
    """No partner can hold our request longer than DEADLINE, however slowly it sends."""
    import socket
    import time as _t
    c = make_cfg(tmp_path, "Slow", REG_A)
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def drip():
        s, _ = srv.accept()
        s.recv(4096)
        s.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 15000\r\n\r\n")
        try:
            for _ in range(200):
                s.sendall(b" ")
                _t.sleep(0.05)
        except OSError:
            pass
        s.close()
    threading.Thread(target=drip, daemon=True).start()
    monkeypatch.setattr(PT, "DEADLINE", 1)
    t0 = _t.monotonic()
    assert PT._call(c, "GET", f"http://127.0.0.1:{port}", "/p/card", token="x" * 40) == (0, {})
    assert _t.monotonic() - t0 < 5
    srv.close()
