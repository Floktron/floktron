# -*- coding: utf-8 -*-
"""Receipts (1.0, scripts/receipts.py, docs/RECEIPTS.md): a receipt photographed on the phone goes to the people above,
then to the accountant, then the person confirms the money.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import http.client
import json
import os
import re
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import page_guard as PG  # noqa: E402
import receipts as RC  # noqa: E402
import team_chat as TC  # noqa: E402

HOST = "tasks.fictional.example"


def _seg(marker, payload):
    return b"\xff" + bytes([marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


JPEG = (b"\xff\xd8" + _seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00") + _seg(0xE1, b"Exif\x00\x00GPS-TEST-56.95N\x00")
        + _seg(0xDA, b"") + b"\x11\x22\x33" + b"\xff\xd9")
GOOD = {"amount": "18,84", "cat": "fuel", "place": "House TEST 12", "day": "", "note": "diesel (TEST)"}


@pytest.fixture
def cfg(tmp_path):
    people = {
        "boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True},
        "lead1": {"name": "Jānis TEST (fictional)", "channel": "web", "chat": True, "role": "lead", "team": "Crew TEST", "reports_to": "boss"},
        "w1": {"name": "Pēteris TEST (fictional)", "channel": "web", "chat": True, "team": "Crew TEST", "reports_to": "lead1"},
        "w2": {"name": "Olga TEST (fictional)", "channel": "web", "chat": True, "team": "Warehouse TEST", "reports_to": "boss"},
        "acc": {"name": "Ilze TEST (fictional)", "channel": "web", "chat": True, "accountant": True, "reports_to": "boss"},
        "out": {"name": "Outside TEST (fictional)", "channel": "web"},
    }
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    c = {"_path": str(tmp_path / "config.yaml"), "_outbox": str(out), "company": {"language": "en", "name": "FICTIONAL SIA TEST"},
         "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
         "channels": {"enabled": True, "people": people,
                      "web": {"port": 0, "public_url": "https://" + HOST, "guard": {"per_ip_min": 100000}, "passkey": {"required": False}},
                      "chat": {"enabled": True, "dir": str(tmp_path / "chat"), "per_min": 1000},
                      "receipts": {"enabled": True, "dir": str(tmp_path / "receipts"), "photo_check": False}}}
    TC.sync(c)
    return c


def feed(c, who):
    p = C.paths(c)["feed"]
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [x["text"] for x in map(json.loads, (ln for ln in f if ln.strip())) if x["person"] == who]


def hand_in(c, who="w1", **kw):
    rid, err = RC.add(c, who, dict(GOOD, **kw))
    assert rid and not err, err
    assert RC.attach(c, who, rid, JPEG) == ""
    return rid


# ------------------------------------------------------------------ on / off, the form
def test_off_by_default_and_needs_the_chat(cfg):
    assert RC.enabled(cfg)
    cfg["channels"]["receipts"]["enabled"] = False
    assert not RC.enabled(cfg) and RC.card(cfg, C.people(cfg)["boss"]) == "" and RC.dash(cfg) is None
    cfg["channels"]["receipts"] = {"enabled": True, "dir": cfg["channels"]["receipts"]["dir"]}
    cfg["channels"]["chat"]["enabled"] = False
    assert not RC.enabled(cfg)


def test_money_is_read_strictly():
    assert RC.money("18,84") == 18.84 and RC.money(" 1 200.5 ") == 1200.5 and RC.money("7") == 7.0 and RC.money("3,20 €") == 3.2
    for bad in ("", None, "0", "-5", "12,345", "abc", "1e3", "1000000", "5,5,5", "<b>5</b>"):
        assert RC.money(bad) is None


def test_no_receipt_without_amount_place_kind_or_photo(cfg):
    t = RC.TEXT["en"]
    assert RC.add(cfg, "w1", dict(GOOD, amount=""))[1] == t["e_sum"]
    assert RC.add(cfg, "w1", dict(GOOD, place=" "))[1] == t["e_place"]
    assert RC.add(cfg, "w1", dict(GOOD, cat="yacht"))[1] == t["e_cat"]
    assert RC.add(cfg, "w1", dict(GOOD, cat="other"))[1] == t["e_cat_txt"]
    assert RC.add(cfg, "w1", dict(GOOD, day="2019-01-01"))[1] == t["e_day"]
    assert RC.add(cfg, "out", GOOD)[1] == t["e_right"]                       # not in the team
    rid, err = RC.add(cfg, "w1", dict(GOOD, cat="other", cat_txt="a rope (TEST)"))
    assert rid and not err
    assert RC.mine(cfg, "w1") == [] and RC.to_confirm(cfg, "lead1") == []    # no photo yet — seen by nobody
    assert RC.attach(cfg, "w2", rid, JPEG) == t["e_state"]                   # a photo only from the person themselves
    assert RC.attach(cfg, "w1", rid, b"MZ\x90\x00 not a picture") == t["e_type"]
    assert RC.attach(cfg, "w1", rid, JPEG) == ""
    assert RC.attach(cfg, "w1", rid, JPEG) == t["e_state"]                   # one receipt — one photo
    r = RC.mine(cfg, "w1")[0]
    assert r["state"] == "new" and r["amount"] == 18.84 and r["cat_txt"] == "a rope (TEST)"
    with open(os.path.join(RC.files_dir(cfg), r["fid"]), "rb") as f:
        assert b"GPS-TEST" not in f.read()                                   # EXIF is cut off
    assert os.stat(os.path.join(RC.home(cfg), "receipts.db")).st_mode & 0o077 == 0 or os.name == "nt"


# ------------------------------------------------------------------ the path of a receipt
def test_the_whole_path_and_who_may_press(cfg):
    t = RC.TEXT["en"]
    rid = hand_in(cfg)
    assert any("handed in a receipt" in x for x in feed(cfg, "lead1"))
    assert any("waits for confirmation" in x for x in feed(cfg, "acc"))        # 1.0.5: the accountant hears at once
    assert "18" not in " ".join(feed(cfg, "lead1"))                           # no amount in a notification
    assert [r["id"] for r in RC.to_confirm(cfg, "lead1")] == [rid] == [r["id"] for r in RC.to_confirm(cfg, "boss")]
    assert RC.to_confirm(cfg, "w1") == [] and RC.to_confirm(cfg, "w2") == [] and RC.to_confirm(cfg, "acc") == []
    assert RC.act(cfg, "w1", rid, "ok") == t["e_own"]                          # nobody confirms their own receipt
    assert RC.act(cfg, "w2", rid, "ok") == t["e_right"] and RC.act(cfg, "acc", rid, "ok") == t["e_right"]
    assert RC.act(cfg, "acc", rid, "paid") == t["e_state"]                     # not confirmed — not refunded
    assert RC.act(cfg, "lead1", rid, "ok") == ""
    assert RC.act(cfg, "boss", rid, "ok") == t["e_state"]                      # already confirmed by another
    assert RC.get(cfg, rid)["ok_by"] == "lead1" and any("waits for a refund" in x for x in feed(cfg, "acc"))
    assert RC.act(cfg, "lead1", rid, "paid") == t["e_right"]                   # a crew leader does not refund
    assert RC.act(cfg, "acc", rid, "paid") == ""
    r = RC.get(cfg, rid)
    assert r["state"] == "paid" and r["paid"] == 18.84 and r["paid_by"] == "acc" and any("marked refunded" in x for x in feed(cfg, "w1"))
    assert RC.act(cfg, "acc", rid, "got") == t["e_right"]                      # only the person says the money arrived
    assert RC.act(cfg, "w1", rid, "claim") == "" and RC.get(cfg, rid)["claim_ts"] and any("not arrived" in x for x in feed(cfg, "acc"))
    assert RC.act(cfg, "w1", rid, "got") == ""
    r = RC.get(cfg, rid)
    assert r["got_ts"] and r["claim_ts"] is None and RC.act(cfg, "w1", rid, "claim") == t["e_state"]
    assert [h["what"] for h in RC.history(cfg, rid)] == ["add", "ok", "paid", "claim", "got"]
    assert RC.waiting(cfg, "w1") == 0 and RC.waiting(cfg, "acc") == 0
    # 1.1.0: a closed receipt leaves the open list and waits folded in «🗄 Closed receipts»
    page = RC.page_list(cfg, C.person(cfg, "w1"), "mine")
    assert RC.closed(r) and "🗄 Closed receipts · 1" in page and page.index('<details class="rcz"') < page.index(f'id="r{rid}"')
    rid2 = hand_in(cfg)
    page = RC.page_list(cfg, C.person(cfg, "w1"), "mine")
    assert page.index(f'id="r{rid2}"') < page.index('<details class="rcz"') < page.index(f'id="r{rid}"')


def test_a_higher_amount_in_an_answer_is_confirmed_again(cfg):
    t = RC.TEXT["en"]
    rid = hand_in(cfg)
    assert RC.act(cfg, "lead1", rid, "ok") == "" and RC.act(cfg, "acc", rid, "q", {"text": "is it all? (TEST)"}) == ""
    assert RC.act(cfg, "w1", rid, "answer", {"text": "yes (TEST)", "amount": "980"}) == ""
    r = RC.get(cfg, rid)
    assert (r["state"], r["amount"], r["ok_by"], r["ok_ts"]) == ("new", 980.0, None, None)
    a = RC.history(cfg, rid)[-1]["text"]
    assert "18.84" in a and "→" in a and "980" in a                                # both amounts stay in the path
    line = [x for x in feed(cfg, "lead1") if "amount of a confirmed receipt" in x]
    assert len(line) == 1 and "980" not in line[0]
    assert RC.act(cfg, "acc", rid, "paid") == t["e_state"] and [x["id"] for x in RC.to_confirm(cfg, "lead1")] == [rid]
    it = {"go": f"/m/receipts?g=team#r{rid}", "text": line[0]}
    assert not RC.line_done(cfg, "lead1", it)
    assert RC.act(cfg, "lead1", rid, "ok") == "" and RC.line_done(cfg, "lead1", it) and RC.get(cfg, rid)["ok_by"] == "lead1"
    for amount in ("980", "900"):                                                 # the same or a lower one stays confirmed
        assert RC.act(cfg, "acc", rid, "q", {"text": "and now? (TEST)"}) == ""
        assert RC.act(cfg, "w1", rid, "answer", {"amount": amount}) == "" and RC.get(cfg, rid)["state"] == "ok"
    mine = hand_in(cfg, "boss")                                                   # nobody is above the manager: it stays with the accountant
    assert RC.act(cfg, "acc", mine, "q", {"text": "is it all? (TEST)"}) == ""
    assert RC.act(cfg, "boss", mine, "answer", {"amount": "40"}) == "" and RC.get(cfg, mine)["state"] == "ok"


def test_question_answer_decline_and_part(cfg):
    t = RC.TEXT["en"]
    rid = hand_in(cfg, amount="6,78")
    assert RC.act(cfg, "lead1", rid, "q") == t["e_q"] and RC.act(cfg, "lead1", rid, "no", {"text": "x y"}) == t["e_boss"]
    assert RC.act(cfg, "lead1", rid, "q", {"text": "the receipt says 5,78 (TEST)"}) == ""
    assert RC.get(cfg, rid)["state"] == "q" and RC.waiting(cfg, "w1") == 1 and RC.to_confirm(cfg, "lead1") == []
    assert RC.act(cfg, "lead1", rid, "answer", {"text": "x"}) == t["e_right"]
    assert RC.act(cfg, "w1", rid, "answer", {"amount": "abc"}) == t["e_sum"]
    assert RC.act(cfg, "w1", rid, "answer", {"text": "my mistake (TEST)", "amount": "5,78"}) == ""
    r = RC.get(cfg, rid)
    assert r["state"] == "new" and r["amount"] == 5.78 and any("answered the question" in x for x in feed(cfg, "lead1"))
    assert RC.act(cfg, "lead1", rid, "ok") == ""
    assert RC.act(cfg, "acc", rid, "q", {"text": "which site? (TEST)"}) == "" and RC.get(cfg, rid)["back"] == "ok"
    assert RC.act(cfg, "w1", rid, "answer", {"text": "House TEST 12"}) == "" and RC.get(cfg, rid)["state"] == "ok"   # back to the accountant, not to the start
    assert RC.act(cfg, "acc", rid, "paid", {"part": "5,78", "text": "x"}) == t["e_part"]
    assert RC.act(cfg, "acc", rid, "paid", {"part": "5,00"}) == t["e_why"]
    assert RC.act(cfg, "acc", rid, "paid", {"part": "5,00", "text": "a bag is private (TEST)"}) == ""
    r = RC.get(cfg, rid)
    assert r["state"] == "paid" and r["paid"] == 5.0
    html = RC.row_html(cfg, r, "w1", TC.people(cfg), "mine")
    assert "refunded 5.00 € of 5.78 € · not refunded 0.78 €" in html and "Money arrived" in html and t["hist"] not in html
    assert RC.row_html(cfg, r, "w1", TC.people(cfg), "mine", full=True).count(t["hist"]) == 1
    r2 = hand_in(cfg, "w2")
    assert RC.act(cfg, "boss", r2, "no", {"text": "<script>private</script> (TEST)"}) == ""
    assert RC.get(cfg, r2)["state"] == "no" and any("not accepted" in x for x in feed(cfg, "w2"))
    html = RC.row_html(cfg, RC.get(cfg, r2), "w2", TC.people(cfg), "mine")
    assert "<script>" not in html and "&lt;script&gt;private" in html
    assert {x["id"] for x in RC.for_accountant(cfg, "acc")} == {rid, r2}       # declined or refunded — the accountant still sees it
    assert RC.for_accountant(cfg, "lead1") == [] and RC.for_accountant(cfg, "w1") == []


def test_manager_and_accountant_own_receipts(cfg):
    t = RC.TEXT["en"]
    rb = hand_in(cfg, "boss")
    assert RC.get(cfg, rb)["state"] == "ok" and any("waits for a refund" in x for x in feed(cfg, "acc"))   # nobody above — to the accountant
    ra = hand_in(cfg, "acc")
    assert RC.get(cfg, ra)["state"] == "new" and RC.act(cfg, "boss", ra, "ok") == ""
    assert RC.act(cfg, "acc", ra, "paid") == t["e_right"]                      # the accountant does not refund their own receipt
    assert RC.act(cfg, "boss", ra, "paid") == "" and RC.act(cfg, "acc", rb, "paid") == ""
    cfg["channels"]["people"]["acc"]["accountant"] = False                      # no accountant — the manager refunds
    TC.sync(cfg)
    assert RC.accountants(cfg) == ["boss"]


def test_two_presses_at_once_do_not_overwrite(cfg):
    rid = hand_in(cfg)
    stale = RC.get(cfg, rid)
    assert RC.act(cfg, "boss", rid, "no", {"text": "private (TEST)"}) == ""
    assert RC._step(cfg, stale, "ok", ", ok_by=?, ok_ts=?", ("lead1", 1.0)) is False and RC.get(cfg, rid)["state"] == "no"


# ------------------------------------------------------------------ the page
def serve(c, monkeypatch):
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    srv = CW.server(c, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, who, body=None, raw=None, headers=None):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        k = C.people(c)[who]["key"]
        h = {"Host": "127.0.0.1"}
        if method == "GET":
            h["Cookie"] = "fk_k=" + k
        else:
            h["X-Floktron-Key"] = k
        h.update(headers or {})
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None and raw is None:
            h["Content-Type"] = "application/json"
        cn.request(method, path, body=data, headers=h)
        r = cn.getresponse()
        out = r.read()
        cn.close()
        return r.status, out, dict(r.getheaders())
    return srv, req


def test_pages_and_api(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        assert b'href="/m/receipts"' in req("GET", "/m", "w1")[1] and req("GET", "/m/receipts", "out")[0] == 404
        st, body, hd = req("GET", "/m/receipts/new", "w1")
        assert st == 200 and b"1 \xc2\xb7 Photo of the receipt" in body and b"4 \xc2\xb7 Where it belongs" in body and "script-src 'nonce-" in hd["Content-Security-Policy"]
        st, body, _ = req("POST", "/m/receipts/api", "w1", dict(GOOD, op="add", amount=""))
        assert st == 400 and json.loads(body)["err"] == RC.TEXT["en"]["e_sum"]
        st, body, _ = req("POST", "/m/receipts/api", "w1", dict(GOOD, op="add"))
        rid = json.loads(body)["id"]
        assert st == 200 and rid
        assert req("POST", f"/m/receipts/up?id={rid}", "w2", raw=JPEG)[0] == 400
        st, body, _ = req("POST", f"/m/receipts/up?id={rid}", "w1", raw=JPEG, headers={"Content-Type": "application/octet-stream"})
        assert st == 200 and json.loads(body)["ok"]
        fid = RC.get(cfg, rid)["fid"]
        st, body, hd = req("GET", f"/m/receipts/f/{fid}", "lead1")
        assert st == 200 and hd["Content-Type"] == "image/jpeg" and b"GPS-TEST" not in body and "sandbox" in hd["Content-Security-Policy"]
        assert req("GET", f"/m/receipts/f/{fid}", "w2")[0] == 404 and req("GET", f"/m/receipts/f/{fid}", "acc")[0] == 200
        assert req("GET", "/m/receipts/f/" + "0" * 32, "w1")[0] == 404 and req("GET", "/m/receipts/f/../receipts.db", "w1")[0] == 404
        home = req("GET", "/m", "lead1")[1].decode()
        assert 'href="/m/receipts?id=1"' in home and "Open receipts" in home
        st, body, _ = req("GET", "/m/receipts", "lead1")
        assert st == 200 and b"To confirm" in body and b"18.84" in body and b"For the accountant" not in body
        page = req("GET", "/m/receipts?g=acc", "w1")[1]
        assert b"Receipts for the accountant" not in page and b"To confirm" not in page       # a worker has neither tile
        assert req("POST", "/m/receipts/api", "w1", {"op": "ok", "id": rid})[0] == 400
        assert req("POST", "/m/receipts/api", "lead1", {"op": "drop", "id": rid})[0] == 400
        assert req("POST", "/m/receipts/api", "lead1", {"op": "ok", "id": rid})[0] == 200
        st, body, _ = req("GET", "/m/receipts", "acc")
        assert st == 200 and b"To refund</span><span>1 \xc2\xb7 total 18.84" in body and b"Refunded" in body
        assert req("POST", "/m/receipts/api", "acc", {"op": "paid", "id": rid})[0] == 200
        mine_ = req("GET", "/m/receipts?g=mine", "w1")[1]                  # 1.1.0: refunded in full — the end of the path, folded
        assert b"Money arrived" not in mine_.split(b'id="guide"')[0] and "🗄 Closed receipts · 1".encode() in mine_
        home = req("GET", "/m", "acc")[1].decode()                        # a notification leads to the list where one can react
        assert 'href="/m/receipts?id=1"' not in home                    # the step is made — the line has left
        assert 'href="/m/receipts?id=1"' not in req("GET", "/m", "lead1")[1].decode() and 'href="/m/receipts?id=1"' in req("GET", "/m", "w1")[1].decode()
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)      # a press from another site is refused
        cn.request("POST", "/m/receipts/api", body=b"{}", headers={"Host": "127.0.0.1", "X-Floktron-Key": C.people(cfg)["w1"]["key"], "Origin": "https://evil.example"})
        assert cn.getresponse().status == 403
        cn.close()
        cfg["channels"]["receipts"]["enabled"] = False
        assert req("GET", "/m/receipts", "w1")[0] == 404 and b'href="/m/receipts"' not in req("GET", "/m", "w1")[1]
    finally:
        srv.shutdown()


def test_dash_gives_counters_only(cfg):
    hand_in(cfg)
    d = RC.dash(cfg)
    assert d == {"new": 1, "q": 0, "ok": 0, "claim": 0} and "TEST" not in json.dumps(d)


def test_a_notification_carries_only_a_fixed_link(cfg):
    hand_in(cfg)
    with open(C.paths(cfg)["feed"], encoding="utf-8") as f:
        go = [json.loads(x).get("go") for x in f if x.strip()]
    assert go == ["/m/receipts?id=1", "/m/receipts?id=1", "/m/receipts?id=1"] and all(RC.GO_RX.match(g) for g in go)
    for bad in ("/m/receipts?g=x", "//evil.example/m/receipts?g=acc", "/m/receipts?g=acc&x=1", "/m/receipts?g=acc#x", "/m/receipts?g=acc#r1\"x", "javascript:alert(1)", ""):
        assert not RC.GO_RX.match(bad)


def test_home_page_in_tiles(cfg, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        hand_in(cfg)
        body = req("GET", "/m", "lead1")[1].decode()
        assert 'id="fktg"' in body and body.index('id="fktg"') < body.index('id="zhd"')
        for g in ("w", "i", "s"):                                          # every tile has its list in the page
            assert f'<a href="#{g}" data-g="{g}"' in body and f'<section class="tgs" data-g="{g}">' in body
        assert 'data-g="z"' not in body and 'data-g="c"' not in body       # nothing put off or closed — no empty tiles
        assert 'id="fkw" data-d="1" class="hot"><b id="fkwn">1</b>' in body and "<b>1</b>💬 Messages" in body
        assert body.index('data-g="i"><div id="fkinf">') < body.index("handed in a receipt")
    finally:
        srv.shutdown()


def test_accountant_hears_about_a_new_receipt_unless_switched_off(cfg):
    """1.0.5: channels.receipts.acc_new (on by default) — a line to the accountant when a receipt is handed in;
    false → as in 1.0: only when it is confirmed and waits for a refund."""
    cfg["channels"]["receipts"]["acc_new"] = False
    rid = hand_in(cfg)
    assert not feed(cfg, "acc") and any("handed in a receipt" in x for x in feed(cfg, "lead1"))
    assert RC.act(cfg, "lead1", rid, "ok") == "" and any("waits for a refund" in x for x in feed(cfg, "acc"))


def test_the_manager_hears_about_every_new_receipt(cfg):
    """channels.receipts.boss_new (on by default): the nearest lead and the manager get the same line, once each;
    a manager who is also the accountant is not told twice; false → the nearest lead only."""
    hand_in(cfg)
    assert [x for x in feed(cfg, "boss") if "handed in a receipt" in x] == [x for x in feed(cfg, "lead1") if "handed in a receipt" in x]
    assert len(feed(cfg, "boss")) == 1 and len(feed(cfg, "acc")) == 1 and not feed(cfg, "w2")
    hand_in(cfg, amount="7,10")                                            # within the quiet time — counted, not a second line
    assert len(feed(cfg, "boss")) == 1


def test_the_manager_as_accountant_is_told_once_and_can_switch_it_off(cfg):
    del cfg["channels"]["people"]["acc"]["accountant"]
    assert RC.accountants(cfg) == ["boss"]
    hand_in(cfg)
    assert len(feed(cfg, "boss")) == 1
    assert not RC._q(cfg, "SELECT n FROM quiet WHERE pid='boss'", one=True)["n"]      # one receipt — nothing left to count
    cfg["channels"]["receipts"].update(boss_new=False, acc_new=False)
    hand_in(cfg, who="w1", amount="5,55")
    assert not RC._q(cfg, "SELECT n FROM quiet WHERE pid='boss'", one=True)["n"]


def test_a_new_receipt_signals_the_devices_with_one_fixed_line(cfg):
    """The manager's phone hears it too: a fixed line, a fixed link, no name and no amount; «quiet» keeps the phone silent."""
    con = TC._db(cfg)
    for i, who in enumerate(("boss", "lead1", "acc")):
        con.execute("INSERT INTO push(ep, uid, p, a, ts) VALUES(?,?,'p','a',0)", (f"https://push.fictional.example/{i}", who))
    con.commit()
    con.close()
    old, TC.quiet = TC.quiet, lambda c, pid, *a, **k: pid == "acc"
    try:
        hand_in(cfg)
    finally:
        TC.quiet = old
    with open(os.path.join(cfg["_outbox"], "web_push.jsonl"), encoding="utf-8") as f:
        got = [json.loads(x) for x in f]
    assert sorted(x["url"][-1] for x in got) == ["0", "1"]
    for x in got:
        assert x["payload"]["b"] == RC.TEXT["en"]["push"] and x["payload"]["to"] == "/m/receipts?id=1"
        assert "TEST" not in json.dumps(x["payload"]) and "18" not in x["payload"]["b"]


def test_a_phone_with_the_app_gets_one_signal_not_two(cfg, monkeypatch):
    """1.1.32: a person with ntfy and with the app — the app has the signal, ntfy stays silent; without the app — ntfy as before."""
    ntfy = []
    monkeypatch.setattr(C, "push", lambda c, u, *a, **k: ntfy.append(u.get("name")))
    real = C.people
    monkeypatch.setattr(C, "people", lambda c: {k: dict(v, push="topic") for k, v in real(c).items()})
    monkeypatch.setattr(TC, "_wpush", lambda c, pid, *a, **k: 1 if pid == "boss" else 0)
    RC._notify(cfg, "boss", "line", "team")
    assert not ntfy
    RC._notify(cfg, "lead1", "line", "team")
    assert len(ntfy) == 1


def test_a_question_of_one_sign_and_the_same_press_twice(cfg):
    """The answer of the server was lost on the way and the person pressed again: it is done already, not «at another step»."""
    rid = hand_in(cfg)
    assert RC.act(cfg, "lead1", rid, "q", {"text": "?"}) == "" and RC.get(cfg, rid)["state"] == "q"
    n, f = len(RC.history(cfg, rid)), len(feed(cfg, "w1"))
    assert RC.act(cfg, "lead1", rid, "q", {"text": "?"}) == ""
    assert (len(RC.history(cfg, rid)), len(feed(cfg, "w1"))) == (n, f)                     # nothing is written or sent twice
    assert RC.act(cfg, "lead1", rid, "q", {"text": "another"}) == RC.TEXT["en"]["e_state"]
    assert RC.act(cfg, "boss", rid, "q", {"text": "?"}) == RC.TEXT["en"]["e_state"]        # somebody else's press is not theirs


def test_a_receipt_stays_in_sight_after_the_question_and_folds_when_closed(cfg):
    P, t = C.people(cfg), RC.TEXT["en"]
    a, b, c = (hand_in(cfg, amount=x) for x in ("11,11", "22,22", "33,33"))
    assert RC.act(cfg, "lead1", a, "q", {"text": "which site?"}) == "" and RC.act(cfg, "boss", b, "no", {"text": "private"}) == ""
    page = RC.page_list(cfg, P["lead1"], "team")
    top, _, rest = page.partition(t["g_person"])
    assert "33.33" in top and "11.11" not in top and "22.22" not in top
    asked, _, shut = rest.partition("<details class=\"rcz\">")
    assert "11.11" in asked and "which site?" in asked and "22.22" in shut and t["h_closed"] + " · 1" in shut
    assert "11.11" not in RC.page_list(cfg, P["w2"], "team")                               # nobody else sees it
    acc = RC.page_list(cfg, P["boss"], "acc")
    before, _, folded = acc.partition("<details class=\"rcz\">")
    assert "22.22" not in before and "22.22" in folded and "33.33" in before
    assert before.count('data-op="ok"') == 2                                               # the manager confirms a new receipt right here, and need not wait for an answer
    assert 'data-op="ok"' not in RC.page_list(cfg, P["acc"], "acc")                        # the accountant does not
    assert [r[0]["id"] for r in RC.open_rows(cfg, "boss")][0] == c and len(RC.open_rows(cfg, "boss")) == 2
    assert RC.open_rows(cfg, "lead1") == [] and RC.open_rows(cfg, "w1") == []


def test_an_own_policy_page_keeps_the_sign_in_alive(cfg, monkeypatch):
    """From outside, the script that proves the device key had no nonce on «Receipts»: the browser blocked it and the page
    closed after bind_min, together with what was being typed."""
    import passkey as PK
    monkeypatch.setattr(PK.Passkeys, "enabled", lambda self, pid: True)
    monkeypatch.setattr(PK.Passkeys, "locked", lambda self, h, u: False)
    monkeypatch.setattr(PK.Passkeys, "stale", lambda self, h, u: False)
    srv, req = serve(cfg, monkeypatch)
    try:
        for path in ("/m/receipts", "/m/chat", "/m/books", "/m"):
            st, body, hd = req("GET", path, "boss", headers={"Host": HOST, "Cf-Connecting-Ip": "192.0.2.10", "Accept": "text/html"})
            nonce = re.search(r"'nonce-([\w\-]+)'", hd["Content-Security-Policy"]).group(1)
            page = body.decode()
            assert st == 200 and "bprove()" in page, path
            assert page.count("<script") == page.count(f'<script nonce="{nonce}"'), path
    finally:
        srv.shutdown()


def test_the_owner_sees_a_refusal_with_its_reason_before_it_folds(cfg):
    P, rid = C.people(cfg), hand_in(cfg)
    assert RC.act(cfg, "boss", rid, "no", {"text": "private purchase"}) == ""
    page = RC.page_list(cfg, P["w1"], "mine")
    assert "private purchase" in page and "rcz" not in page
    RC._q(cfg, "UPDATE rc SET no_n=2 WHERE id=?", (rid,))                                  # the second refusal — into the archive
    before, _, folded = RC.page_list(cfg, P["w1"], "mine").partition("rcz")
    assert "private purchase" not in before and "private purchase" in folded


def test_a_line_leaves_when_the_receipt_is_decided(cfg):
    """«Handed in a receipt — confirm» goes away by itself once somebody decided, an old line without a number too; news stays."""
    P = C.people(cfg)

    def lines(who):
        return [i["text"] for i in CW.my_feed(cfg, P[who])]
    rid = hand_in(cfg)
    assert any("handed in" in x for x in lines("lead1")) and any("handed in" in x for x in lines("boss")) and any("A new receipt" in x for x in lines("acc"))
    sig = CW.page_sig(cfg, P["boss"])
    assert RC.act(cfg, "lead1", rid, "q", {"text": "?"}) == ""
    assert not any("handed in" in x for w in ("lead1", "boss", "acc") for x in lines(w)) and CW.page_sig(cfg, P["boss"]) != sig
    assert any("question" in x for x in lines("w1"))
    assert RC.act(cfg, "w1", rid, "answer", {"text": "yes"}) == ""
    assert not any("question about your" in x for x in lines("w1")) and any("answered" in x for x in lines("lead1"))
    assert RC.act(cfg, "boss", rid, "no", {"text": "private"}) == ""
    assert not any("answered" in x for x in lines("lead1")) and any("not accepted" in x for x in lines("w1"))
    old = {"text": RC.TEXT["ru"]["n_new"].format(n="Пётр TEST"), "go": "/m/receipts?g=team"}       # written before the lines had a number
    assert RC.line_done(cfg, "lead1", old)
    hand_in(cfg, amount="5,01")
    assert not RC.line_done(cfg, "lead1", old)
    assert not RC.line_done(cfg, "lead1", {"text": "a task", "go": "/m/receipts?g=team"})


def test_the_manager_goes_the_whole_way_with_their_own(cfg):
    del cfg["channels"]["people"]["acc"]["accountant"]
    rid = hand_in(cfg, who="boss")
    assert RC.get(cfg, rid)["state"] == "ok" and RC.act(cfg, "boss", rid, "no") == ""
    assert 'data-op="again"' in RC.page_list(cfg, C.people(cfg)["boss"], "mine")                  # once more, like everybody
    assert RC.act(cfg, "boss", rid, "again", {"text": "for the site"}) == "" and RC.get(cfg, rid)["state"] == "xa"
