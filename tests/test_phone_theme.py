# -*- coding: utf-8 -*-
"""The theme of the phone page (0.99.57, scripts/channels_web.py) — TEST · FICTIONAL: 🌓 as the phone → ☀️ light → 🌙 dark,
the choice in a cookie of this phone only, back to the same page (only a path of /m), the dark rules turned on or off by
the server (also on the pages with a strict script policy). No network."""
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
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402

DK = "prefers-color-scheme:dark"


@pytest.fixture
def srv(tmp_path, monkeypatch):
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"}, "telegram": {"data_dir": str(tmp_path / "data")},
           "channels": {"enabled": True, "web": {"port": 0, "public_url": "https://tasks.fictional.example", "guard": {"per_ip_min": 100000}},
                        "people": {"boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True}},
                        "chat": {"enabled": True, "dir": str(tmp_path / "chat")}, "sites": {"enabled": True, "dir": str(tmp_path / "sites")}}}
    TC.sync(cfg)
    s, _ = ST.create(cfg, "boss", "House TEST", "Team TEST")
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    sv = CW.server(cfg, port=0)
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    key = C.people(cfg)["boss"]["key"]

    def get(path, th=None, ref=None, key=key):
        cn = http.client.HTTPConnection("127.0.0.1", sv.server_address[1], timeout=10)
        h = {"Host": "127.0.0.1", "Cookie": "; ".join(x for x in (key and "fk_k=" + key, th and "fk_th=" + th) if x)}
        if ref is not None:
            h["Referer"] = ref
        cn.request("GET", path, headers=h)
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8"), dict(r.getheaders())
    yield get, s
    sv.shutdown()


def test_the_button_and_the_rules(srv):
    get, sid = srv
    b = get("/m")[1]
    assert 'class="fkt" href="/m/theme"' in b and "🌓" in b and DK in b.replace(" ", "")
    b = get("/m", "dark")[1]
    assert "🌙" in b and "@media all" in b and DK not in b.replace(" ", "") and "color-scheme:dark" in b
    b = get("/m", "light")[1]
    assert "☀️" in b and "@media not all" in b and DK not in b.replace(" ", "")
    b = get(f"/m/site/o?id={sid}", "dark")[1]                      # a page with a strict script policy too
    assert "@media all" in b and 'class="fkt"' in b
    assert "🌓" in get("/m", "evil")[1]


def test_switch_cycles_and_goes_back_only_to_own_pages(srv):
    get, _ = srv
    st, _, h = get("/m/theme", None, "https://tasks.fictional.example/m/chat?x=1")
    assert st == 303 and h["Location"] == "/m/chat?x=1"
    sc = h["Set-Cookie"]
    assert sc.startswith("fk_th=light;") and "SameSite=Strict" in sc and "Path=/m" in sc and "Secure" in sc
    assert get("/m/theme", "light", "/m")[2]["Set-Cookie"].startswith("fk_th=dark;")
    assert get("/m/theme", "dark", "/m")[2]["Set-Cookie"].startswith("fk_th=auto;")
    for bad in ("https://evil.example/x", "https://evil.example//evil.example/m", "/m//evil.example", "/m/theme", "", "/m/a\\b", "javascript:alert(1)"):
        assert get("/m/theme", None, bad)[2]["Location"] == "/m", bad
    assert get("/m/theme", None, "/m", key=None)[0] == 303              # only the look: no key is needed and nothing is read


def test_dark_shades_are_in_the_page_css():
    assert ":root{color-scheme:light dark}" in CW.CSS and "--acc:#b4a0fb" in CW.CSS and "--okb:#3b7d20" in CW.CSS


def test_needs_attention_kinds_lead_to_their_page(tmp_path):
    """0.99.57: a kind of «Needs attention» leads to the page where it is solved when the manager has it; no text in the brief."""
    import json
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"}, "telegram": {"data_dir": str(tmp_path / "data")},
           "channels": {"enabled": True, "web": {"port": 0}, "people": {"boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True}},
                        "chat": {"enabled": True, "dir": str(tmp_path / "chat")}}}
    TC.sync(cfg)
    p = C.paths(cfg)["brief"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"updated": "2026-12-06 10:00", "cats": [{"cat": "chat", "n": 2, "lvl": "bad"}, {"cat": "bills", "n": 1}, {"cat": "due", "n": 3}]}, f)
    u = C.people(cfg)["boss"]
    h = CW.boss_block(cfg, u=u)
    assert '<a class="chip bad go" href="/m/chat">' in h and 'href="/m/invoices"' not in h and "solved on the dashboard" in h
    assert CW.att_go(cfg, u, "due") is None and CW.att_go(cfg, u, "chat") == "/m/chat"


def test_new_appears_by_itself(srv, tmp_path):
    """Calm mode: the page carries the parts that are swapped in place and the script that fetches them (0.99.57)."""
    get, _ = srv
    b = get("/m")[1]
    assert 'id="fkban"' in b and 'id="fkinf"' in b
    assert "function live(" in b and "DOMParser" in b and "function bind(R)" in b
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("no node")
    from test_calm_page import scripts                              # the HTML parser, not a regular expression
    js = "\n".join(scripts(b))
    p = tmp_path / "page.js"
    p.write_text(js, encoding="utf-8")
    assert subprocess.run([node, "--check", str(p)], capture_output=True).returncode == 0


def _contrast(a, b):
    def lum(h):
        h = h.lstrip("#")
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def test_text_and_button_shades_are_readable_in_both_themes():
    """1.1.11: every text shade on the page and on a card, and white on every button — at least 4.5:1."""
    import re
    roots = re.findall(r":root\{(--[^}]*)\}", CW.CSS)
    light = dict(re.findall(r"--(\w+):(#[0-9a-fA-F]{3,6})", roots[0]))
    dark = {**light, **dict(re.findall(r"--(\w+):(#[0-9a-fA-F]{3,6})", roots[1]))}
    for name, v in (("light", light), ("dark", dark)):
        for text in ("ink", "mut", "ok", "acc", "wrn", "bad"):
            for bg in ("bg", "card"):
                assert _contrast(v[text], v[bg]) >= 4.5, (name, text, bg)
        for button in (v["okb"], v["no"], "#1A365D", "#2563c9", "#666", "#7c3aed"):
            assert _contrast("#fff", button) >= 4.5, (name, button)


def test_team_page_follows_the_dark_theme():
    import team
    assert "@media (prefers-color-scheme:dark){.tm-bx" in team.PHONE_CSS
