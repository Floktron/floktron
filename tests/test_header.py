# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — the header of the desk in groups (scripts/header.py, 0.69): pinned buttons, «☰ Sections», «⚙»."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import desk  # noqa: E402
import header  # noqa: E402
from test_desk import built, req, start  # noqa: E402


def test_layout_is_two_lists_of_short_keys_and_nothing_else():
    good = {"pins": ["team", "sec:money", "b:1a2b3c"], "order": ["team"]}
    assert header.clean(good) == good
    assert header.clean({"pins": ["team", "team"]}) == {"pins": ["team"], "order": []}          # no doubles
    assert header.clean({"pins": [], "url": "https://x.example", "cmd": "rm -rf"}) == {"pins": [], "order": []}
    for bad in ({"pins": list("abcdef")},                        # more than 5 pinned
                {"pins": ["https://evil.example/x"]},            # an address is not a key
                {"pins": ["javascript:alert(1)"]}, {"pins": ["<script>"]}, {"pins": ["rm -rf"]}, {"pins": ["Team"]},
                {"pins": [1]}, {"pins": "team"}, {"pins": ["a" * 41]}, {"order": ["x"] * 41}, ["team"], "team", None):
        with pytest.raises(ValueError):
            header.clean(bad)


def test_no_file_or_a_damaged_file_gives_the_header_as_it_comes(tmp_path):
    p = str(tmp_path / "desk_header.json")
    assert header.load(p) == {"pins": ["team"], "order": []}
    (tmp_path / "desk_header.json").write_text("{broken", encoding="utf-8")
    assert header.load(p)["pins"] == ["team"]
    (tmp_path / "desk_header.json").write_text('{"pins": ["https://evil.example"]}', encoding="utf-8")
    assert header.load(p)["pins"] == ["team"]                    # a hand edit with an address is not taken
    header.save(p, {"pins": ["sec:money"], "order": []})
    assert header.load(p) == {"pins": ["sec:money"], "order": []}
    with pytest.raises(ValueError):
        header.save(p, {"pins": ["https://evil.example"]})
    assert header.load(p)["pins"] == ["sec:money"]               # a refused save leaves the file as it was


def test_the_script_adds_no_action_of_its_own_and_every_language_has_every_text():
    js = header.JS
    assert js.count("fetch(") == 1 and "fetch('/header'" in js   # its only request: keep the header
    for banned in ("eval(", "innerHTML", "document.write", "new Function", "localStorage", "http://", "https://", "window.open", "location.href"):
        assert banned not in js
    assert "/bot" not in js and "/desk'" not in js and "/team" not in js      # a menu row presses the real button
    assert "it.orig.click()" in js
    keys = set(header.TX["en"])
    assert all(set(header.TX[x]) == keys and all(header.TX[x].values()) for x in header.TX) and set(header.TX) == set(desk.TX)
    import re
    used = set(re.findall(r"\bX\.([a-z_]+)", js))
    assert used <= keys and keys <= used                         # no text without a use, no use without a text
    bits = header.page_bits("en", "/nonexistent", {"version": "</script><b>", "bot": True})
    assert "</script><b>" not in bits and bits.count("<script") == 3


def test_desk_serves_the_header_and_keeps_it_only_with_the_token(tmp_path):
    built(tmp_path)
    srv, port = start(tmp_path)
    try:
        st, pg = req(port, "GET", "/")
        assert st == 200 and '<script src="/header.js"></script>' in pg and 'id="header-layout"' in pg
        assert pg.index('src="/team.js"') < pg.index('src="/header.js"')       # it arranges what the others have put there
        assert f'"version": "{desk.VERSION}"' in pg
        st, js = req(port, "GET", "/header.js")
        assert st == 200 and "data-hdr-menu" in js
        f = tmp_path / "desk_header.json"
        assert req(port, "POST", "/header", {"pins": ["team"]})[0] == 403 and not f.exists()            # no token
        tok = (tmp_path / ".desk_token").read_text().strip()
        H = {"X-Floktron-Desk": tok}
        assert req(port, "POST", "/header", {"pins": ["team"]}, dict(H, Host="evil.example"))[0] == 403
        assert req(port, "POST", "/header", {"pins": ["team"]}, dict(H, Origin="https://evil.example"))[0] == 403
        assert not f.exists()
        assert req(port, "POST", "/header", {"pins": ["sec:money", "team"], "order": ["team"], "extra": 1}, H)[0] == 200
        assert json.loads(f.read_text(encoding="utf-8")) == {"pins": ["sec:money", "team"], "order": ["team"]}
        assert req(port, "POST", "/header", {"pins": ["https://evil.example"]}, H)[0] == 400
        assert req(port, "POST", "/header", {"pins": list("abcdef")}, H)[0] == 400
        assert json.loads(f.read_text(encoding="utf-8"))["pins"] == ["sec:money", "team"]
        assert req(port, "GET", "/header", None, H)[0] == 404                   # nothing to read there
        assert '"pins": ["sec:money", "team"]' in req(port, "GET", "/")[1]      # the next page comes with it
    finally:
        srv.shutdown()
