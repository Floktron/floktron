# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — the header of the desk in groups (scripts/header.py, 0.69): pinned buttons, «☰ Sections», «⚙»;
0.71: buttons and groups of your own — https links only."""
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
    good = {"pins": ["team", "sec:money", "b:1a2b3c"], "order": ["team"], "own": []}
    assert header.clean(good) == good
    assert header.clean({"pins": ["team", "sec:money"], "order": []}) == {"pins": ["team", "sec:money"], "order": [], "own": []}  # a 0.69 file
    assert header.clean({"pins": ["team", "team"]}) == {"pins": ["team"], "order": [], "own": []}          # no doubles
    assert header.clean({"pins": [], "url": "https://x.example", "cmd": "rm -rf"}) == {"pins": [], "order": [], "own": []}
    for bad in ({"pins": list("abcdef")},                        # more than 5 pinned
                {"pins": ["https://evil.example/x"]},            # an address is not a key
                {"pins": ["javascript:alert(1)"]}, {"pins": ["<script>"]}, {"pins": ["rm -rf"]}, {"pins": ["Team"]},
                {"pins": [1]}, {"pins": "team"}, {"pins": ["a" * 41]}, {"order": ["x"] * 41}, ["team"], "team", None):
        with pytest.raises(ValueError):
            header.clean(bad)


def test_no_file_or_a_damaged_file_gives_the_header_as_it_comes(tmp_path):
    p = str(tmp_path / "desk_header.json")
    assert header.load(p) == {"pins": ["team"], "order": [], "own": []}
    (tmp_path / "desk_header.json").write_text("{broken", encoding="utf-8")
    assert header.load(p)["pins"] == ["team"]
    (tmp_path / "desk_header.json").write_text('{"pins": ["https://evil.example"]}', encoding="utf-8")
    assert header.load(p)["pins"] == ["team"]                    # a hand edit with an address is not taken
    header.save(p, {"pins": ["sec:money"], "order": []})
    assert header.load(p) == {"pins": ["sec:money"], "order": [], "own": []}
    with pytest.raises(ValueError):
        header.save(p, {"pins": ["https://evil.example"]})
    assert header.load(p)["pins"] == ["sec:money"]               # a refused save leaves the file as it was


def test_the_script_adds_no_action_of_its_own_and_every_language_has_every_text():
    js = header.JS
    assert js.count("fetch(") == 1 and "fetch('/header'" in js   # its only request: keep the header
    for banned in ("eval(", "innerHTML", "document.write", "new Function", "localStorage", "http://", "location.href", "location.assign", "location =",
                   ".src", "<a ", "createElement('a')"):
        assert banned not in js
    assert js.count("window.open(") == 1 and "window.open(it.url,'_blank','noopener,noreferrer')" in js   # 0.71: the only way out
    assert "https://" not in js and "/^https:\\/\\//i.test" in js                     # no address of its own; it only checks yours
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
        assert json.loads(f.read_text(encoding="utf-8")) == {"pins": ["sec:money", "team"], "order": ["team"], "own": []}
        assert req(port, "POST", "/header", {"pins": ["https://evil.example"]}, H)[0] == 400
        assert req(port, "POST", "/header", {"pins": list("abcdef")}, H)[0] == 400
        assert json.loads(f.read_text(encoding="utf-8"))["pins"] == ["sec:money", "team"]
        own = [{"id": "bank1", "label": "Bank", "icon": "🏦", "url": "https://bank.fictional.example/login", "group": "Accounts"}]
        assert req(port, "POST", "/header", {"pins": ["team", "u:bank1"], "order": [], "own": own}, H)[0] == 200
        assert json.loads(f.read_text(encoding="utf-8")) == {"pins": ["team", "u:bank1"], "order": [], "own": own}
        for u in ("http://bank.fictional.example/", "javascript:alert(1)", "file:///etc/passwd", "https://127.0.0.1:8765/desk"):
            assert req(port, "POST", "/header", {"pins": [], "own": [dict(own[0], url=u)]}, H)[0] == 400
        big = [dict(own[0], id="b%03d" % i, label="L" * 40, group="G" * 30, url="https://x.fictional.example/" + "a" * 470) for i in range(30)]
        assert req(port, "POST", "/header", {"pins": ["team", "u:bank1"], "own": own + big[:29]}, H)[0] == 200   # 30 long ones fit
        assert req(port, "POST", "/header", {"pins": ["team"], "own": own}, H)[0] == 200
        assert json.loads(f.read_text(encoding="utf-8"))["own"] == own
        assert req(port, "POST", "/header", {"pins": ["sec:money", "team"], "own": []}, H)[0] == 200
        assert req(port, "GET", "/header", None, H)[0] == 404                   # nothing to read there
        assert '"pins": ["sec:money", "team"]' in req(port, "GET", "/")[1]      # the next page comes with it
    finally:
        srv.shutdown()


OWN = {"id": "bank1", "label": "Bank", "icon": "🏦", "url": "https://bank.fictional.example/login", "group": "Accounts"}


def test_a_button_of_your_own_is_a_plain_https_link_and_nothing_else():
    for ok in ("https://bank.fictional.example/", "https://bank.fictional.example/a/b?x=1&y=2#z", "https://sub.docs.fictional.example:8443/d/1",
               "https://bank.fictional.example:443/", "https://xn--bcher-kva.example/"):
        assert header.clean_url(ok) == ok
    for bad in ("http://bank.fictional.example/", "javascript:alert(1)", "data:text/html,<b>", "file:///etc/passwd", "ftp://x.example/",
                "//bank.fictional.example/", "bank.fictional.example", " https://bank.fictional.example/", "https://bank.fictional.example/ x",
                "https://user:pw@bank.fictional.example/", "https://bank.fictional.example@evil.example/", "https://127.0.0.1/", "https://127.0.0.1:8765/desk",
                "https://192.168.1.10/", "https://[::1]/", "https://2130706433/", "https://localhost/", "https://printer/", "https://nas.local/",
                "https://srv.internal/", "https://bank.fictional.example:22/", "https://bank.fictional.example:99999/", "https://bank.fictional.example/\"onclick",
                "https://bank.fictional.example/<script>", "https://bank.fictional.example/\\x", "https://bank.fictional.example/\n", "https://",
                "https://-bad.example/", "https://bank.fictional.example/" + "a" * 500, "HTTPS://", None, 5, ["https://bank.fictional.example/"]):
        with pytest.raises(ValueError):
            header.clean_url(bad)


def test_the_list_of_own_buttons_keeps_five_fields_and_refuses_the_rest():
    assert header.clean_own([dict(OWN, cmd="rm -rf", run="open -a Terminal", path="/bin/sh")]) == [OWN]     # what is not a field is dropped
    assert header.clean_own([{"id": "abcd", "label": "  Table  ", "url": "https://docs.fictional.example/d/1"}]) == [
        {"id": "abcd", "label": "Table", "icon": "", "url": "https://docs.fictional.example/d/1", "group": ""}]
    assert header.clean_own([dict(OWN, label="<b>x</b>")])[0]["label"] == "<b>x</b>"                        # kept as text; the page shows it as text
    assert header.clean_own([dict(OWN, label="a\nb\t c")])[0]["label"] == "a b c"                         # one line
    for bad in ([dict(OWN, id="BANK")], [dict(OWN, id="a")], [dict(OWN, id="../x")], [OWN, OWN],              # an id is short, plain, once
                [dict(OWN, label="")], [dict(OWN, label="   ")], [dict(OWN, label="x" * 41)], [dict(OWN, label=5)],
                [dict(OWN, label="Bank\u202egnp.exe")], [dict(OWN, label="Ba\u200bnk")],  # no hidden or turning characters
                [dict(OWN, group="g" * 31)], [dict(OWN, icon="x" * 9)], [dict(OWN, url="http://bank.fictional.example/")],
                [dict(OWN, url="javascript:alert(1)")], ["https://bank.fictional.example/"], {"0": OWN}, "x", None,
                [dict(OWN, id="b%03d" % i) for i in range(header.MAX_OWN + 1)]):
        with pytest.raises(ValueError):
            header.clean_own(bad)


def test_a_pinned_own_button_must_exist_and_the_file_survives_a_refusal(tmp_path):
    p = str(tmp_path / "desk_header.json")
    header.save(p, {"pins": ["team", "u:bank1"], "order": [], "own": [OWN]})
    assert header.load(p) == {"pins": ["team", "u:bank1"], "order": [], "own": [OWN]}
    assert header.clean({"pins": ["team", "u:bank1", "u:gone1"], "own": [OWN]})["pins"] == ["team", "u:bank1"]   # a deleted button leaves the header
    assert header.clean({"pins": ["u:bank1"]})["pins"] == []
    with pytest.raises(ValueError):
        header.save(p, {"pins": ["team"], "own": [dict(OWN, url="https://127.0.0.1:8765/desk")]})
    assert header.load(p)["own"] == [OWN]
    (tmp_path / "desk_header.json").write_text(json.dumps({"pins": ["team"], "own": [dict(OWN, url="file:///x")]}), encoding="utf-8")
    assert header.load(p) == {"pins": ["team"], "order": [], "own": []}          # a hand edit with another kind of address is not taken
    bits = header.page_bits("en", p, {"version": "1", "bot": False})
    assert "file:///x" not in bits
    header.save(p, {"pins": [], "own": [dict(OWN, label="</script><img src=x>")]})
    assert "</script><img" not in header.page_bits("en", p, {"version": "1", "bot": False})


def test_088_4_header_stays_on_top_and_adds_no_action():
    js = header.JS
    assert "position:sticky" in js and "data-sticky" in js           # the row of buttons stays on top
    assert "--hdr-h" in js and ".sectabs" in js                       # the section tabs stand right under it
    assert "panel=el('div','position:fixed;" in js and "pageYOffset" not in js   # menus open under it at any scroll
    assert "@media (max-width:720px)" in js                           # a compact row in a narrow window
    assert js.count("fetch(") == 1 and "fetch('/header'" in js        # no new request, no new action


def test_1126_sections_menu_in_blocks_and_the_fold_is_kept_with_the_header(tmp_path):
    js = header.JS
    assert "data-hdr-block" in js and "WSEC={team:'obj',meet:'mail'}" in js     # a block per section, its windows inside
    assert "localStorage" not in js and "fold:S.fold" in js                     # folded blocks live with the header file
    assert header.clean({"pins": [], "fold": ["sec:obj", "g:1a2b"]})["fold"] == ["sec:obj", "g:1a2b"]
    assert "fold" not in header.clean({"pins": []})                             # nothing folded → the file as before
    for bad in ({"fold": ["<b>"]}, {"fold": ["x"] * 41}, {"fold": "sec:obj"}):
        with pytest.raises(ValueError):
            header.clean(bad)
    p = str(tmp_path / "desk_header.json")
    header.save(p, {"pins": ["team"], "fold": ["sec:sys"]})
    assert header.load(p)["fold"] == ["sec:sys"]
