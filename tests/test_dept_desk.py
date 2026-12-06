# -*- coding: utf-8 -*-
"""«🗂 Departments» on the desk and on the manager's own page (0.99.61): what the people of a department sent the bot,
per department; ✅ / ⛔ / 💤 / 📌 / ↩ per item, «💬 Task» into the crew's conversation, «🏗 To a site» as a passport
entry, «✓ Seen». TEST · FICTIONAL — fictional people and pictures; no network."""
import datetime
import json
import os
import sqlite3
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import departments as DP  # noqa: E402
import dept_desk as DD  # noqa: E402
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import TEAM, make_cfg, serve  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    c["telegram"]["departments"] = {"enabled": True, "items": [{"id": "site1", "name": TEAM, "people": ["501", "502"]},
                                                                {"id": "legal", "name": "Legal <b>TEST</b>", "people": ["503"]}]}
    TC.sync(c)
    return c


def fill(cfg):
    data = cfg["telegram"]["data_dir"]
    os.makedirs(data, exist_ok=True)
    dep = DD.depts(cfg, data)[0]
    a = DP.store(data, dep, "501", "Pēteris TEST", "photo", "", JPEG, "image/jpeg")
    b = DP.store(data, dep, "502", "<script>x</script>", "note", "<img src=x onerror=alert(1)> the corner cracked")
    return data, a, b


def test_model_states_and_escaping(cfg):
    data, a, b = fill(cfg)
    m = DD.model(cfg, data)
    assert [d["id"] for d in m] == ["site1", "legal"] and m[0]["new"] == 2 and m[0]["today"] == 2 and DD.counts(m) == (2, 2)
    html = DD.card(m, "ru")
    assert "<script>x" not in html and "<img src=x" not in html and "&lt;script&gt;" in html and "Legal &lt;b&gt;TEST" in html
    assert "Отделы" in html and 'data-c="dpt"' in html
    assert DD.set_state(cfg, data, {"d": "site1", "n": a["n"], "st": "work"})[0] == 200
    assert DD.set_state(cfg, data, {"d": "site1", "n": 99, "st": "ok"})[0] == 404
    assert DD.set_state(cfg, data, {"d": "site1", "n": a["n"], "st": "rm"})[0] == 400
    assert DD.set_state(cfg, data, {"d": "../x", "n": a["n"], "st": "ok"})[0] == 404
    st, out = DD.set_state(cfg, data, {"d": "site1", "n": b["n"], "st": "son", "days": 99})
    assert out["until"] == (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    r = {x["n"]: x for x in DD.model(cfg, data)[0]["rows"]}
    assert r[a["n"]]["st"] == "work" and r[b["n"]]["st"] == "son" and DD.model(cfg, data)[0]["new"] == 0
    later = {x["n"]: x for x in DD.model(cfg, data, datetime.date.today() + datetime.timedelta(days=30))[0]["rows"]}
    assert later[b["n"]]["isnew"]                                                        # «later» is over — new again
    DD.set_state(cfg, data, {"d": "site1", "n": a["n"], "st": "new"})
    assert str(a["n"]) not in DD.states(data)["site1"]
    assert DD.mark_seen(cfg, data, {"d": "site1", "n": 999})[1]["seen"] == b["n"]       # never past the last number
    DD.mark_seen(cfg, data, {"d": "site1", "n": 1})
    assert DD.seen(data)["site1"] == b["n"]                                              # never back


def test_files_only_from_the_journal_of_that_department(cfg):
    data, a, _ = fill(cfg)
    assert DD.file_bytes(cfg, data, "site1", a["file"]) == (JPEG, "image/jpeg")
    assert DD.file_bytes(cfg, data, "legal", a["file"]) is None                         # another department
    assert DD.file_bytes(cfg, data, "site1", "../departments.json") is None
    other = os.path.join(data, DP.DIR, "site1", "files", "2026-01-01_00009.jpg")
    open(other, "wb").write(JPEG)
    assert DD.file_bytes(cfg, data, "site1", "2026-01-01_00009.jpg") is None           # not in the journal
    assert DD.body(b"x" * (DD.BODY_MAX + 1)) is None and DD.body(b"[1]") is None and DD.body(b'{"d":"a"}') == {"d": "a"}


def test_task_goes_to_the_crews_conversation(cfg):
    data, a, _ = fill(cfg)
    assert DD.task(cfg, data, {"d": "site1", "n": a["n"], "text": " "})[0] == 400
    st, out = DD.task(cfg, data, {"d": "site1", "n": a["n"], "text": "Redo the corner (TEST)"})
    assert st == 200 and out["st"] == "work" and DD.states(data)["site1"][str(a["n"])]["st"] == "work"
    cid = "t-" + TC._h("team|" + TEAM)
    msgs = TC.messages(cfg, "w1", cid)
    last = (msgs.get("items") if isinstance(msgs, dict) else msgs)[-1]
    assert "Redo the corner (TEST)" in str(last) and "Pēteris TEST" in str(last) and f"№{a['n']}" in str(last)


def test_to_a_site_writes_a_passport_entry_with_the_picture(cfg):
    data, a, _ = fill(cfg)
    s, err = ST.create(cfg, "boss", "House TEST 12", TEAM)
    assert s and not err
    assert DD.to_site(cfg, data, {"d": "site1", "n": a["n"], "s": 9999})[0] == 404
    st, out = DD.to_site(cfg, data, {"d": "site1", "n": a["n"], "s": s})
    assert st == 200 and out["st"] == "ok" and out["entry"] and out["warn"] == ""
    assert [x["name"] for x in DD.site_list(cfg)] == ["House TEST 12"]


def test_the_manager_has_it_on_the_phone_and_nobody_else(cfg, monkeypatch):
    data, a, b = fill(cfg)
    srv, req = serve(cfg, monkeypatch)
    key = {"X-Floktron-Key": __import__("channels").people(cfg)["boss"]["key"]}
    try:
        assert b'href="/m/dept"' in req("GET", "/m", "boss")[1]
        assert b'href="/m/dept"' not in req("GET", "/m", "w1")[1]
        st, body, hdr = req("GET", "/m/dept", "boss")
        page = body.decode()
        assert st == 200 and 'data-b="/m/dept/"' in page and "&lt;script&gt;x" in page and "<script>x" not in page
        for who in ("head", "lead1", "w1", "acc"):
            assert req("GET", "/m/dept", who)[0] == 404 and req("POST", "/m/dept/state", who, {"d": "site1", "n": a["n"], "st": "ok"})[0] == 404
        f = f"/m/dept/f/site1/{a['file']}"
        assert req("GET", f, "boss")[0] == 403                                          # a file — only with the key in a header
        st, pic, hdr = req("GET", f, "boss", headers=key)
        assert st == 200 and pic == JPEG and hdr["Content-Type"] == "image/jpeg"
        assert req("POST", "/m/dept/state", "boss", {"d": "site1", "n": a["n"], "st": "ok"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/dept/state", "boss", raw=b"x" * (DD.BODY_MAX + 5), headers={"Content-Type": "application/json"})[0] == 400
        st, out, _ = req("POST", "/m/dept/state", "boss", {"d": "site1", "n": a["n"], "st": "ok"})
        assert st == 200 and DD.states(data)["site1"][str(a["n"])]["st"] == "ok"
        assert req("POST", "/m/dept/seen", "boss", {"d": "site1", "n": b["n"]})[0] == 200
        assert req("GET", "/m/dept", "boss", outside=True)[0] != 200                    # from outside — first the sign-in protection
    finally:
        srv.shutdown()


def test_the_desk_shows_the_block_and_takes_presses_only_with_the_token(cfg, monkeypatch):
    import http.client
    import threading
    import desk
    data, a, _ = fill(cfg)
    monkeypatch.setattr(desk, "config", lambda: cfg)
    from test_desk import built
    import pathlib
    tmp = built(pathlib.Path(os.path.dirname(data)))
    srv = desk.serve(str(tmp), 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Host": f"127.0.0.1:{port}"}
        h.update(headers or {})
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        return r.status, r.read(), dict(r.getheaders())
    try:
        st, page, _ = req("GET", "/")
        page = page.decode()
        tok = page.split('data-desk="')[1].split('"')[0]
        assert st == 200 and 'data-c="dpt"' in page and '<script src="/dept.js"></script>' in page and 'id="dpt-tx"' in page
        assert req("GET", "/dept.js")[0] == 200
        f = f"/dept/f/site1/{a['file']}"
        assert req("GET", f)[0] == 403
        st, pic, hdr = req("GET", f, headers={"X-Floktron-Desk": tok})
        assert st == 200 and pic == JPEG
        assert req("POST", "/dept/state", json.dumps({"d": "site1", "n": a["n"], "st": "ok"}))[0] == 403
        st, out, _ = req("POST", "/dept/state", json.dumps({"d": "site1", "n": a["n"], "st": "ok"}), {"X-Floktron-Desk": tok})
        assert st == 200 and DD.states(data)["site1"][str(a["n"])]["st"] == "ok"
        assert req("POST", "/dept/rm", json.dumps({}), {"X-Floktron-Desk": tok})[0] == 404
    finally:
        srv.shutdown()
