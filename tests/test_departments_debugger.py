# -*- coding: utf-8 -*-
"""0.99.60 — a person of a department who is also a debugger: a picture without a mark asks «Where does this go?» with
the department(s) and «🛠 Troubleshooting»; «#debug» goes to troubleshooting at once; a department's mark goes to the
department. Also: a short network drop while the bot downloads a file is retried. Fictional people only (TEST · FICTIONAL)."""
import os
import sys
import tempfile
import urllib.error
import io

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))

import telegram_bot as tb  # noqa: E402

D1 = [{"id": "crew3", "name": "Crew TEST", "tags": ["crew3"]}]


def mk(dbg=True):
    b = tb.Bot.__new__(tb.Bot)
    b.sent, b.dbgd, b.put = [], [], []
    b.team = {"555": {}}
    b.managers = ["1"]
    b.send = lambda cid, t, **k: b.sent.append((t, k.get("keyboard")))
    b.dbg_on = lambda: True
    b.dbg_who = lambda cid: ({"name": "Tester TEST", "level": 1} if dbg else None)
    b.shot_media = lambda m: bool(m.get("photo") or m.get("document"))
    b.shots_cfg = lambda: {"enabled": True}
    b.dbg_message = lambda cid, d, m, t: b.dbgd.append(m)
    b.dept_put = lambda cid, d, m, n: b.put.append((d["id"], m))
    b.dept_cfg = lambda: {}
    b._answer = lambda q: None
    b.dept_mine = lambda cid: D1
    b.dept_on = lambda: True
    return b


def ph(cap="", g=""):
    m = {"photo": [{"file_id": "x", "file_size": 10}], "caption": cap}
    if g:
        m["media_group_id"] = g
    return m


def press(b, data):
    b.on_dept_button({"message": {"chat": {"id": 555}}, "data": data})


def test_no_mark_asks_with_troubleshooting_and_the_button_sends_it_there():
    b = mk()
    assert b.dept_take(555, D1, ph(), "") is True
    kb = b.sent[-1][1]
    assert [x[0]["callback_data"] for x in kb] == ["dp:crew3", "dp:_dbg"] and kb[1][0]["text"] == tb.DEPT_TEXT["to_debug"]
    press(b, "dp:_dbg")
    assert len(b.dbgd) == 1 and not b.put


def test_the_department_button_still_files_it_in_the_department():
    b = mk()
    b.dept_take(555, D1, ph(), "")
    press(b, "dp:crew3")
    assert b.put and b.put[0][0] == "crew3" and not b.dbgd


def test_marks_decide_at_once():
    b = mk()
    assert b.dept_take(555, D1, ph("login screen #debug"), "") is False and not b.sent
    assert mk().dept_take(555, D1, ph("Отладка: кнопка"), "") is False
    b = mk()
    assert b.dept_take(555, D1, ph("#crew3 a wall"), "") is True and b.put[0][0] == "crew3" and not b.sent
    assert not tb.DBG_MARK.search("the debug of a button") and tb.DBG_MARK.search("#debug")


def test_not_a_debugger_is_as_before_and_an_album_is_remembered():
    b = mk(dbg=False)
    assert b.dept_take(555, D1, ph(), "") is True and b.put and not b.sent        # one department — no question
    b = mk()
    b.dept_take(555, D1, ph("", "G1"), "")
    b.dept_take(555, D1, ph("", "G1"), "")
    press(b, "dp:_dbg")
    assert len(b.dbgd) == 2 and b.dept_take(555, D1, ph("", "G1"), "") is False  # the rest of the album follows
    b = mk()
    press(b, "dp:_dbg")
    assert b.sent[-1][0] == tb.DEPT_TEXT["gone"] and not b.dbgd                  # a button with no open question


class _R(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *e):
        return False


def test_a_network_drop_while_downloading_is_retried(monkeypatch):
    api = tb.Api.__new__(tb.Api)
    api.token, api.timeout = "x", 1
    api.call = lambda *a, **k: {"file_path": "p/a.jpg"}
    n = {"c": 0}

    def flaky(url, timeout=None):
        n["c"] += 1
        if n["c"] < 3:
            raise urllib.error.URLError("drop")
        return _R(b"abc")
    monkeypatch.setattr(tb, "_urlopen", flaky)
    monkeypatch.setattr(tb.time, "sleep", lambda s: None)
    d = os.path.join(tempfile.mkdtemp(), "f")
    api.download("f", d)
    assert n["c"] == 3 and open(d, "rb").read() == b"abc"

    def dead(url, timeout=None):
        raise urllib.error.URLError("drop")
    monkeypatch.setattr(tb, "_urlopen", dead)
    d2 = os.path.join(tempfile.mkdtemp(), "f")
    try:
        api.download("f", d2)
        assert False, "no error"
    except urllib.error.URLError:
        assert not os.path.exists(d2)                                            # no half file left
