# -*- coding: utf-8 -*-
"""0.88.6 — the pinned bar on the phone pages: the logo and the quick links stay on top while the page scrolls.
Each person sees only the links of their own sections; urgent goes first; the sign-in screens keep the plain header.
TEST · FICTIONAL data only."""
import re

from test_team_chat import cfg, make_cfg, serve, team_id  # noqa: F401  (sets the path; pytest fixture and helpers)
import channels_web as CW  # noqa: E402
import team_chat as TC  # noqa: E402


def bar(page):
    assert page.count('<header class="fkh"') == 1, "exactly one pinned bar"
    assert CW.HDR not in page
    nav = re.search(r'<nav class="fkn"[^>]*>(.*?)</nav>', page).group(1)
    return [(h.split("?")[0], c, x) for h, c, x in re.findall(r'<a href="([^"]*)" class="([^"]*)"[^>]*>([^<]*)</a>', nav)]


def test_worker_gets_tasks_and_chat_on_every_page(cfg, monkeypatch):  # noqa: F811
    srv, req = serve(cfg, monkeypatch)
    try:
        for path, on in (("/m", "/m"), ("/m/chat", "/m/chat"), ("/m/chat/c?id=" + team_id(cfg), "/m/chat"), ("/m/chat/prefs", "/m/chat")):
            st, body, _ = req("GET", path)
            assert st == 200, path
            links = bar(body.decode())
            assert [x for _, _, x in links] == ["📋 Tasks", "💬 Chat", "👤 About me"], path
            assert [h for h, c, _ in links if c == "on"] == [on], path
            assert "/m/partners" not in body.decode().split("</header>")[0] and "/m/invoices" not in body.decode().split("</header>")[0]
    finally:
        srv.shutdown()


def test_urgent_goes_first_and_red(cfg, monkeypatch):  # noqa: F811
    mid, err = TC.post(cfg, "lead1", team_id(cfg), "Pump TEST stopped")
    assert not err and TC.urgent(cfg, "lead1", mid, "w1") == ""
    srv, req = serve(cfg, monkeypatch)
    try:
        links = bar(req("GET", "/m")[1].decode())
        assert links[0] == ("/m/chat/c", "u", "🔴 Jānis")                    # 1.0.8: who sent it, not a number
        assert bar(req("GET", "/m", who="w2")[1].decode())[0][2] == "📋 Tasks"     # not for someone else
    finally:
        srv.shutdown()


def test_without_chat_only_tasks(cfg, monkeypatch):  # noqa: F811
    srv, req = serve(cfg, monkeypatch)
    try:
        assert [x for _, _, x in bar(req("GET", "/m", who="guest")[1].decode())] == ["📋 Tasks"]
    finally:
        srv.shutdown()


def test_sign_in_screen_keeps_the_plain_header(tmp_path, monkeypatch):
    c = make_cfg(tmp_path, required=True)
    TC.sync(c)
    srv, req = serve(c, monkeypatch)
    try:
        st, body, _ = req("GET", "/m", outside=True)
        page = body.decode()
        assert st == 200 and 'class="fkh"' not in page and CW.HDR in page
    finally:
        srv.shutdown()


def test_bar_is_sticky_also_on_old_safari():
    css = CW.NAV_CSS
    assert "position:sticky" in css and "position:-webkit-sticky" in css and "top:0" in css
    # iOS 15 Safari has no overflow-x:clip: «hidden» on html too would turn body into a scroll box and the bar would scroll away
    assert "@supports not (overflow-x:clip){html{overflow-x:visible!important}}" in css
    assert all(set(v) == set(CW.NAV_T["en"]) for v in CW.NAV_T.values())


def test_guest_of_a_vehicle_gets_no_tasks_link(tmp_path, monkeypatch):
    c = make_cfg(tmp_path)
    c["channels"]["people"]["shop"] = {"name": "Workshop TEST (fictional)", "channel": "web", "chat": True, "guest": ["car-test"]}
    TC.sync(c)
    srv, req = serve(c, monkeypatch)
    try:
        st, body, _ = req("GET", "/m/chat", who="shop")
        assert st == 200
        labels = [x for _, _, x in bar(body.decode())]
        assert "📋 Tasks" not in labels and "🤝 Partners" not in labels and "🧾 Invoices" not in labels
    finally:
        srv.shutdown()


def test_manager_gets_the_team_link(cfg, monkeypatch):  # noqa: F811
    import team as TM
    srv, req = serve(cfg, monkeypatch)
    try:
        labels = [x for _, _, x in bar(req("GET", "/m", who="boss")[1].decode())]
        assert ("👥 Team" in labels) == bool(TM.phone_on(cfg))
        assert "👥 Team" not in [x for _, _, x in bar(req("GET", "/m")[1].decode())]       # a worker never
        if TM.phone_on(cfg):
            assert bar(req("GET", "/m/team", who="boss")[1].decode())[[x for _, _, x in bar(req("GET", "/m/team", who="boss")[1].decode())].index("👥 Team")][1] == "on"
    finally:
        srv.shutdown()


def test_pull_to_refresh_on_every_page(cfg, monkeypatch):  # noqa: F811
    """An app opened from the home screen has no reload of its own: every /m page carries the pull-down (standalone only)."""
    import channels_web as W
    assert "standalone" in W.PTR_JS and "location.reload()" in W.PTR_JS and "typing()" in W.PTR_JS
    srv, req = serve(cfg, monkeypatch)
    try:
        for path in ("/m", "/m/chat"):
            assert "__fkptr" in req("GET", path)[1].decode(), path
    finally:
        srv.shutdown()
