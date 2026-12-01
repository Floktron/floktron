# -*- coding: utf-8 -*-
"""Saved points of the settings and «as it was» (scripts/restore_point.py). TEST · FICTIONAL — a small fake folder,
no network."""
import datetime
import json
import os
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import desk as D  # noqa: E402
import header as HD  # noqa: E402
import restore_point as R  # noqa: E402

T0 = datetime.datetime(2099, 1, 10, 7, 0, 0)


@pytest.fixture
def box(tmp_path):
    root, data = tmp_path / "prog", tmp_path / "data"
    (root / "config").mkdir(parents=True)
    (root / "my_addons" / "friday").mkdir(parents=True)
    (root / "scripts").mkdir()
    data.mkdir()
    (root / "CHANGELOG.md").write_text("## 9.9.9 — 01.01.2099 · TEST · FICTIONAL\n", encoding="utf-8")
    (root / "config" / "config.yaml").write_text("company:\n  name: TEST Demo Buve\nmail:\n  morning: '07:30'\n", encoding="utf-8")
    (root / "my_addons" / "friday" / "run.py").write_text("print('TEST report')\n", encoding="utf-8")
    (root / "scripts" / "run.py").write_text("print('core')\n", encoding="utf-8")
    (data / "desk_header.json").write_text('{"pins": ["team"]}', encoding="utf-8")
    (data / "floktron_base.xlsx").write_bytes(b"TEST base")
    (data / "mail_journal.jsonl").write_text("{}\n", encoding="utf-8")

    def at(minutes=0):
        return T0 + datetime.timedelta(minutes=minutes)
    kw = dict(root=str(root), data=str(data))
    return type("B", (), dict(root=root, data=data, kw=kw, at=staticmethod(at)))


def test_a_point_holds_settings_and_own_scripts_only(box):
    info = R.make("manual", now=box.at(), **box.kw)
    assert info["id"] == "20990110-070000-manual" and info["version"] == "9.9.9"
    assert sorted(info["files"]) == ["config/config.yaml", "data/desk_header.json", "my_addons/friday/run.py"]
    with zipfile.ZipFile(box.data / "restore_points" / (info["id"] + ".zip")) as z:
        assert "scripts/run.py" not in z.namelist() and not any("xlsx" in n or "jsonl" in n for n in z.namelist())


def test_the_same_content_is_not_saved_twice(box):
    assert R.make("manual", now=box.at(), **box.kw)
    assert R.make("daily", now=box.at(60), **box.kw) is None
    (box.root / "config" / "config.yaml").write_text("mail:\n  morning: '09:00'\n", encoding="utf-8")
    assert R.make("daily", now=box.at(120), **box.kw)["why"] == "daily"
    assert [p["why"] for p in R.points(str(box.data))] == ["daily", "manual"]


def test_the_desk_makes_at_most_one_point_in_ten_minutes(box):
    R.make("manual", now=box.at(), **box.kw)
    (box.data / "desk_header.json").write_text('{"pins": []}', encoding="utf-8")
    assert R.make("desk", now=box.at(3), **box.kw) is None
    assert R.make("desk", now=box.at(11), **box.kw)["why"] == "desk"


def test_show_and_return_and_the_return_can_be_returned(box):
    first = R.make("manual", now=box.at(), **box.kw)
    cfg = box.root / "config" / "config.yaml"
    cfg.write_text("mail:\n  morning: 'improved'\n", encoding="utf-8")
    (box.root / "my_addons" / "friday" / "run.py").unlink()
    (box.root / "my_addons" / "new.py").write_text("print('later')\n", encoding="utf-8")
    d = R.diff(first, **box.kw)
    assert d == dict(changed=["config/config.yaml"], gone=["my_addons/friday/run.py"], new=["my_addons/new.py"])
    out = R.restore(first["id"], now=box.at(30), **box.kw)
    assert out["ok"] and sorted(out["written"]) == ["config/config.yaml", "my_addons/friday/run.py"]
    assert "TEST Demo Buve" in cfg.read_text(encoding="utf-8")
    assert out["kept"] == ["my_addons/new.py"] and (box.root / "my_addons" / "new.py").exists()     # nothing is deleted
    assert out["before"].endswith("-before-restore")
    back = R.restore(out["before"], now=box.at(40), **box.kw)                                        # and back again
    assert back["ok"] and "improved" in cfg.read_text(encoding="utf-8")
    assert (box.data / "floktron_base.xlsx").read_bytes() == b"TEST base"                            # the base is never touched


def test_a_point_that_was_tampered_with_writes_nothing_outside(box):
    info = R.make("manual", now=box.at(), **box.kw)
    path = box.data / "restore_points" / (info["id"] + ".zip")
    bad = dict(info, files=dict(info["files"], **{"config/../scripts/run.py": "0" * 64, "data/floktron_base.xlsx": "0" * 64, "/etc/x": "0" * 64}))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("point.json", json.dumps(bad))
        z.writestr("config/config.yaml", "mail: stolen\n")                 # not the content the point lists
        for arc in ("config/../scripts/run.py", "data/floktron_base.xlsx", "/etc/x"):
            z.writestr(arc, "TEST evil")
    (box.root / "config" / "config.yaml").write_text("mail: now\n", encoding="utf-8")
    out = R.restore(info["id"], now=box.at(5), **box.kw)
    assert out["written"] == []
    assert (box.root / "scripts" / "run.py").read_text(encoding="utf-8") == "print('core')\n"
    assert (box.data / "floktron_base.xlsx").read_bytes() == b"TEST base"
    assert (box.root / "config" / "config.yaml").read_text(encoding="utf-8") == "mail: now\n"
    assert R._target("my_addons/../config/x", str(box.root), str(box.data)) is None
    assert R.find("../../x", str(box.data)) is None and R.restore("nope", **box.kw) == dict(ok=False, error="nopoint")


def test_old_points_go_but_the_newest_twenty_stay(box):
    cfg = box.root / "config" / "config.yaml"
    for i in range(25):                                              # 25 points of one day: all inside 14 days — all stay
        cfg.write_text(f"n: {i}\n", encoding="utf-8")
        R.make("manual", now=box.at(i), **box.kw)
    assert len(R.points(str(box.data))) == 25
    cfg.write_text("n: later\n", encoding="utf-8")
    R.make("daily", now=T0 + datetime.timedelta(days=40), **box.kw)   # 40 days later: only the newest 20 stay
    ps = R.points(str(box.data))
    assert len(ps) == R.KEEP_LAST and ps[0]["why"] == "daily"


def test_big_files_and_links_are_not_settings(box):
    (box.root / "my_addons" / "big.bin").write_bytes(b"0" * (R.MAX_FILE + 1))
    (box.root / "my_addons" / "__pycache__").mkdir()
    (box.root / "my_addons" / "__pycache__" / "x.pyc").write_bytes(b"\0")
    info = R.make("manual", now=box.at(), **box.kw)
    assert "my_addons/big.bin" not in info["files"] and info["skipped"] == ["my_addons/big.bin"]
    assert not any("__pycache__" in a for a in info["files"])


def test_texts_have_the_same_keys():
    assert set(R.TX["en"]) == set(R.TX["ru"]) == set(R.TX["lv"])
    for k in ("why", "err"):
        assert set(R.TX["en"][k]) == set(R.TX["ru"][k]) == set(R.TX["lv"][k])
    assert set(R.TX["en"]["why"]) == set(R.WHYS)


# ---------------------------------------------------------------- the desk
@pytest.fixture
def desk(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "dashboard.html").write_text('<html lang="en"><head><meta http-equiv="Content-Security-Policy" content="x"><link rel="icon" href="x"></head>'
                                         '<body><header><div class="top"><div class="upd">u</div></div></header><main></main></body></html>', encoding="utf-8")
    P = D.paths(str(data))
    tok = D.token(P["token"])
    srv = ThreadingHTTPServer(("127.0.0.1", 0), D.make_handler(P, tok, cfg={}))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def call(path, body=None, token=tok):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Floktron-Desk": token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")
    call.data, call.P = data, P
    yield call
    srv.shutdown()


def test_desk_needs_the_token_and_lists_points(desk):
    assert desk("/restore", token="wrong")[0] == 403
    assert desk("/restore", {"do": "make"}, token="wrong")[0] == 403
    st, body = desk("/restore", {"do": "make"})
    assert st == 200 and json.loads(body)["ok"]
    st, body = desk("/restore")
    d = json.loads(body)
    assert st == 200 and len(d["points"]) == 1 and d["points"][0]["why"] == "manual" and d["core"] is None
    assert desk("/restore", {"do": "format-disk"})[0] == 400
    assert desk("/restore", {"do": "restore", "id": "../x"})[0] == 404


def test_desk_saves_the_header_of_before_and_returns_it(desk):
    assert desk("/header", {"pins": ["team"], "order": []})[0] == 200          # the first write: a point of «no header yet»
    assert desk("/restore", {"do": "make"})[0] == 200                           # the header with «team»
    pid = json.loads(desk("/restore")[1])["points"][0]["id"]
    R.DESK_GAP_MIN, gap = 0, R.DESK_GAP_MIN
    try:
        assert desk("/header", {"pins": [], "order": []})[0] == 200
    finally:
        R.DESK_GAP_MIN = gap
    assert json.loads(open(desk.P["header"], encoding="utf-8").read())["pins"] == []
    out = json.loads(desk("/restore", {"do": "restore", "id": pid})[1])
    assert out["ok"] and "data/desk_header.json" in out["written"]
    assert json.loads(open(desk.P["header"], encoding="utf-8").read())["pins"] == ["team"]


def test_page_loads_the_window_before_the_header_and_the_gear_shows_it(desk):
    st, pg = desk("/")
    assert st == 200 and pg.index('src="/restore.js"') < pg.index('src="/header.js"') and 'id="restore-tx"' in pg
    st, js = desk("/restore.js")
    assert st == 200 and "innerHTML" not in js and "data-hk" in js and "eval(" not in js
    assert "hk==='restore'" in HD.JS and "row(p,'restore')" in HD.JS


def test_core_bar_opens_the_window_and_the_morning_run_makes_a_point():
    import dashboard
    assert 'data-core="1"' in dashboard.core_bar({"core": dict(st="warn", text="t", how="h")})
    run = open(os.path.join(ROOT, "scripts", "run.py"), encoding="utf-8").read()
    assert '"restore_point.py"), "make", "--why", "daily"' in run
    ag = open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8").read()
    assert "restore_point.py make" in ag
