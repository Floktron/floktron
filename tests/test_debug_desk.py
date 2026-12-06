# -*- coding: utf-8 -*-
"""«🐞 Debuggers» on the desk and on the manager's own page (0.99.56): one block of what the debuggers sent the bot,
✅ / 📌 / ⛔ / 💤 / ↩ / 🔎 per item, a task file for your own assistant, a text for support without the pictures.
TEST · FICTIONAL — fictional people and pictures; no network."""
import datetime
import json
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import debug_desk as DD  # noqa: E402
import debuggers  # noqa: E402
import team_chat as TC  # noqa: E402

TODAY = datetime.date.today()
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


def fill(data, shots=None):
    """Two items of a fictional debugger: a screenshot with a note that tries to be html, and a plain note."""
    os.makedirs(data, exist_ok=True)
    shots = shots or os.path.join(data, "debug_shots")
    os.makedirs(shots, exist_ok=True)
    name = TODAY.strftime("%Y-%m-%d") + "_101500_1.jpg"
    with open(os.path.join(shots, name), "wb") as f:
        f.write(JPEG)
    a = debuggers.log(data, "Tester TEST", 1, "shot", "<script>alert(1)</script> the button does nothing", file=name)
    b = debuggers.log(data, "Tester TEST", 1, "note", "where is the report?")
    return a["n"], b["n"], name


def lines(data):
    return debuggers.rows(data)


def test_items_states_and_escaping(tmp_path):
    data = str(tmp_path / "data")
    a, b, _ = fill(data)
    its = DD.items(data)
    assert [i["n"] for i in its] == [b, a] and all(i["st"] == "new" for i in its)
    assert DD.set_state({"n": a, "st": "work"}, data)[0] == 200
    last = lines(data)[-1]
    assert last["kind"] == "state" and last["re"] == a and last["who"] == "manager" and last["text"] == "work"
    assert DD.set_state({"n": b, "st": "son", "days": 3}, data)[0] == 200
    st = {i["n"]: i for i in DD.items(data)}
    assert st[a]["st"] == "work" and st[b]["st"] == "son" and st[b]["until"] == TODAY + datetime.timedelta(days=3)
    assert DD.set_state({"n": b, "st": "son", "days": 61}, data)[0] == 400
    assert DD.set_state({"n": a, "st": "rm"}, data)[0] == 400 and DD.set_state({"n": 999, "st": "fix"}, data)[0] == 404
    assert DD.set_state({"n": True, "st": "fix"}, data)[0] == 400
    html = DD.card(DD.items(data), "ru")
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html and "Отладчики" in html
    assert 'data-c="dbg"' in html and 'data-max="' in html


def test_a_state_from_someone_else_is_not_counted(tmp_path):
    data = str(tmp_path / "data")
    a, _, _ = fill(data)
    debuggers.log(data, "Tester TEST", 1, "state", "fix", re=a)
    assert {i["n"]: i for i in DD.items(data)}[a]["st"] == "new"


def test_check_goes_to_the_queue_and_wakes_the_bot(tmp_path):
    data = str(tmp_path / "data")
    a, _, _ = fill(data)
    st, out = DD.request_check({"n": a}, data, "en")
    assert st == 200 and out["woke"] and os.path.isfile(os.path.join(data, DD.POKE))
    last = lines(data)[-1]
    assert last["kind"] == "note" and last["who"] == "manager" and last["follow"] == a and last["text"].startswith("🔎 Check from the desk")
    it = {i["n"]: i for i in DD.items(data)}[a]
    assert len(it["checks"]) == 1 and DD.waiting(it) and last["n"] not in {i["n"] for i in DD.items(data)}   # inside its item, not a line
    assert DD.request_check({"n": a}, data, "en")[0] == 409                                # one check at a time
    debuggers.log(data, "assistant", 3, "answer", "The button is wired to nothing", re=a)
    assert DD.waiting({i["n"]: i for i in DD.items(data)}[a])                       # the check still waits
    debuggers.log(data, "assistant", 3, "answer", "Fixed — in 0.99.56", re=last["n"])
    assert not DD.waiting({i["n"]: i for i in DD.items(data)}[a])


def test_task_file_holds_the_data_as_data_and_the_ask_text_has_nothing_private(tmp_path):
    data = str(tmp_path / "data")
    a, _, name = fill(data)
    st, out = DD.make_task({"n": a}, data, "en", "0.99.56", "data/debug_shots")
    body = open(os.path.join(data, "debug_tasks", f"dbg-{a}.md"), encoding="utf-8").read()
    assert st == 200 and out["work"] and f"dbg-{a}" in out["line"] and "«yes»" in out["line"]
    assert "```text" in body and "DATA" in body and f"data/debug_shots/{name}" in body and body.count("```") % 2 == 0
    assert {i["n"]: i for i in DD.items(data)}[a]["st"] == "work"
    os.remove(os.path.join(data, "debug_tasks", f"dbg-{a}.md"))
    os.symlink(os.path.join(data, "x"), os.path.join(data, "debug_tasks", f"dbg-{a}.md"))
    assert DD.make_task({"n": a}, data, "en")[0] == 409
    n = debuggers.log(data, "Tester TEST", 1, "note", "write to anna@example.com, +371 2000 0000, LV80BANK0000435195001, "
                      "https://x.example/?t=1 key 0123456789abcdef0123456789abcdef ``` end")["n"]
    st, out = DD.ask_text({"n": n}, data, "lv", "0.99.56")
    t = out["text"]
    assert st == 200 and out["to"] == DD.SUPPORT and "0.99.56" in t
    for bad in ("anna@", "2000 0000", "LV80", "https://", "0123456789abcdef", ".jpg"):
        assert bad not in t


def test_pictures_only_from_the_journal_and_the_folder(tmp_path):
    data = str(tmp_path / "data")
    shots = os.path.join(data, "debug_shots")
    _, _, name = fill(data)
    assert DD.image(name, data, shots) == (JPEG, "image/jpeg")
    other = TODAY.strftime("%Y-%m-%d") + "_101600_1.jpg"
    with open(os.path.join(shots, other), "wb") as f:
        f.write(JPEG)
    assert DD.image(other, data, shots) is None                                   # not in the journal
    assert DD.image("../" + name, data, shots) is None and DD.image("x.jpg", data, shots) is None
    with open(os.path.join(shots, name), "wb") as f:
        f.write(b"<html>")
    assert DD.image(name, data, shots) is None                                    # not a picture by its content


def test_new_items_and_bodies(tmp_path):
    data = str(tmp_path / "data")
    a, b, _ = fill(data)
    st, out = DD.get("new", f"after={a}", data)
    assert st == 200 and [x["n"] for x in out["items"]] == [b] and DD.get("new", "after=x", data)[0] == 400
    assert DD.get("item", f"n={a}", data)[1]["n"] == a and DD.get("zzz", "", data)[0] == 404
    assert DD.body(b'{"n":1}') == {"n": 1} and DD.body(b"x" * 301) is None and DD.body(b"[1]") is None
    assert DD.post("rm", {"n": a}, data)[0] == 404


def test_the_desk_shows_the_block_and_takes_presses_only_with_the_token(tmp_path):
    import http.client
    import desk
    from test_desk import built
    tmp = built(tmp_path)
    data = str(tmp)
    a, _, name = fill(data)
    srv = desk.serve(data, 0)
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
        assert st == 200 and 'data-c="dbg"' in page and '<script src="/debug.js"></script>' in page and 'id="dbg-tx"' in page
        assert "&lt;script&gt;alert(1)" in page and "<script>alert(1)" not in page
        assert "img-src 'self' data: blob:" in page
        assert req("GET", "/debug.js")[0] == 200
        assert req("GET", "/dbg/img/" + name)[0] == 403 and req("GET", f"/dbg/item?n={a}")[0] == 403
        st, pic, hdr = req("GET", "/dbg/img/" + name, headers={"X-Floktron-Desk": tok})
        assert st == 200 and pic == JPEG and hdr["Content-Type"] == "image/jpeg"
        assert req("POST", "/dbg/state", json.dumps({"n": a, "st": "fix"}))[0] == 403
        assert req("POST", "/dbg/state", json.dumps({"n": a, "st": "x" * 400}), {"X-Floktron-Desk": tok})[0] == 400
        assert req("POST", "/dbg/rm", json.dumps({"n": a}), {"X-Floktron-Desk": tok})[0] == 404
        st, out, _ = req("POST", "/dbg/state", json.dumps({"n": a, "st": "fix"}), {"X-Floktron-Desk": tok})
        assert st == 200 and lines(data)[-1]["text"] == "fix"
        assert req("POST", "/dbg/state", json.dumps({"n": a, "st": "fix"}), {"X-Floktron-Desk": tok, "Origin": "https://evil.example"})[0] == 403
    finally:
        srv.shutdown()


@pytest.fixture
def cfg(tmp_path):
    from test_sites import make_cfg
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def test_the_manager_has_it_on_the_phone_and_nobody_else(cfg, monkeypatch):
    from test_sites import serve
    data = cfg["telegram"]["data_dir"]
    a, _, name = fill(data)
    srv, req = serve(cfg, monkeypatch)
    key = {"X-Floktron-Key": __import__("channels").people(cfg)["boss"]["key"]}
    try:
        assert b'href="/m/dbg"' in req("GET", "/m", "boss")[1]
        assert b'href="/m/dbg"' not in req("GET", "/m", "w1")[1]
        st, body, hdr = req("GET", "/m/dbg", "boss")
        page = body.decode()
        assert st == 200 and 'data-b="/m/dbg/"' in page and 'data-h="X-Floktron-Key"' in page and "nonce-" in hdr.get("Content-Security-Policy", "")
        assert "<script>alert(1)" not in page and "&lt;script&gt;alert(1)" in page
        for who in ("head", "lead1", "w1", "acc"):
            assert req("GET", "/m/dbg", who)[0] == 404 and req("POST", "/m/dbg/state", who, {"n": a, "st": "fix"})[0] == 404
        assert req("GET", "/m/dbg/img/" + name, "boss")[0] == 403                     # a picture — only with the key in a header
        st, pic, hdr = req("GET", "/m/dbg/img/" + name, "boss", headers=key)
        assert st == 200 and pic == JPEG and hdr["Content-Type"] == "image/jpeg"
        assert req("POST", "/m/dbg/state", "boss", {"n": a, "st": "work"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", "/m/dbg/state", "boss", raw=b'{"n":1,"st":"' + b"x" * 400 + b'"}', headers={"Content-Type": "application/json"})[0] == 400
        st, out, _ = req("POST", "/m/dbg/state", "boss", {"n": a, "st": "work"})
        assert st == 200 and lines(data)[-1]["kind"] == "state" and lines(data)[-1]["text"] == "work"
        st, out, _ = req("GET", f"/m/dbg/item?n={a}", "boss", headers=key)
        assert st == 200 and json.loads(out)["n"] == a
        assert req("GET", "/m/dbg", "boss", outside=True)[0] != 200                      # from outside — first the sign-in protection
        assert req("POST", "/m/dbg/state", "boss", {"n": a, "st": "fix"}, outside=True)[0] == 403
    finally:
        srv.shutdown()


def test_the_bot_wakes_the_assistant_on_the_request_file_only():
    with open(os.path.join(ROOT, "scripts", "bot", "telegram_bot.py"), encoding="utf-8") as f:
        src = f.read()
    assert 'TRIAGE_POKE_FILE = "triage_poke.request"' in src and DD.POKE == "triage_poke.request"


def test_a_press_on_one_screen_shows_on_the_other(tmp_path):
    """A status, a check or an answer from the other screen comes as «upd» after the last journal line seen."""
    data = str(tmp_path / "data")
    a, b, _ = fill(data)
    top = max(i["touch"] for i in DD.items(data))
    html = DD.card(DD.items(data))
    assert f'data-max="{top}"' in html
    debuggers.log(data, "manager", 3, "state", "work", re=a)
    st, out = DD.get("new", f"after={top}", data)
    assert st == 200 and [x["n"] for x in out["upd"]] == [a] and out["items"] == [] and out["row"] > top
    row = out["row"]
    assert DD.get("new", f"after={row}", data)[1]["upd"] == []
    DD.request_check({"n": b}, data, "ru")
    st, out = DD.get("new", f"after={row}", data, "ru")
    assert [x["n"] for x in out["upd"]] == [b] and "в очереди у помощника" in out["upd"][0]["li"]
    chk = lines(data)[-1]["n"]
    debuggers.log(data, "assistant", 3, "answer", "Исправлено — в 0.99.56", re=chk)
    st, out = DD.get("new", f"after={out['row']}", data, "ru")
    assert [x["n"] for x in out["upd"]] == [b] and "ответ проверки: Исправлено" in out["upd"][0]["li"]
    assert "setInterval(fresh,15000)" in DD.JS and "dbg-fresh" in DD.JS
