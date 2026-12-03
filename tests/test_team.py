# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — «👥 Team» on the desk (scripts/team.py, 0.65): add, change, invite, message, new link, take out."""
import http.client
import json
import os
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import channels  # noqa: E402
import desk  # noqa: E402
import team  # noqa: E402
import team_chat  # noqa: E402
import worktime  # noqa: E402


def cfg_for(tmp, bot="FictionalTestBot", pages=True):
    return {"_path": str(tmp / "config.yaml"), "telegram": {"data_dir": str(tmp), "bot_username": bot},
            "channels": {"enabled": pages, "web": {"public_url": "https://tasks.fictional.example"}, "chat": {"enabled": True},
                         "people": {"manager": {"name": "Vadītājs TEST", "manager": True, "chat": True, "role": "boss"},
                                    "site1": {"name": "Jānis TEST", "chat": True, "role": "lead", "reports_to": "manager"}}}}


def add(cfg, **kw):
    return team.op(cfg, dict({"op": "add", "lang": "lv"}, **kw))


def test_add_makes_a_person_an_invite_and_a_message(tmp_path):
    cfg = cfg_for(tmp_path)
    st, r = add(cfg, name="Anna Paraugs TEST", role="worker", team="Office TEST", phone="+371 2000 0000", email="anna@fictional.example",
                tg="@anna_test", note="assistant", days=7)
    assert st == 200 and r["id"] == "anna"
    u = team.load(cfg)["anna"]
    assert u["phone"] == "+37120000000" and u["tg"] == "@anna_test" and u["invite"].startswith("wt-") and u["until"]
    assert u["reports_to"] == "manager"                      # nobody chosen → the manager
    inv = worktime._read_json(worktime.invites_path(team.wt_log(cfg)))
    assert inv[u["invite"]]["name"] == "Anna Paraugs TEST"
    P = channels.people(cfg)
    assert "anna" in P and P["anna"]["channel"] == "web"     # one more channels.people entry, config.yaml untouched
    assert "anna" in team_chat.people(cfg) and team_chat.people(cfg)["anna"]["reports_to"] == "manager"
    assert f"t.me/FictionalTestBot?start={u['invite']}" in r["message"] and channels.page_link(cfg, P["anna"]) in r["message"]
    assert oct(os.stat(team.path(cfg)).st_mode & 0o777) == "0o600" or os.name == "nt"
    log = open(tmp_path / "team.log", encoding="utf-8").read()
    assert "anna" in log and "2000" not in log and "fictional.example" not in log      # the log has only the id


def test_checks_and_ids(tmp_path):
    cfg = cfg_for(tmp_path)
    assert add(cfg, name=" ")[1]["error"] == "name"
    assert add(cfg, name="jānis test")[1]["error"] == "same_name"
    assert add(cfg, name="B TEST", phone="12ab")[1]["error"] == "phone"
    assert add(cfg, name="B TEST", email="x@")[1]["error"] == "email"
    assert add(cfg, name="B TEST", tg="@a b")[1]["error"] == "tg"
    assert add(cfg, name="B TEST", reports_to="nobody")[1]["error"] == "reports_to"
    st, r = add(cfg, name="Ярослава Тест", role="accountant")
    assert st == 200 and r["id"] == "yaroslava" and channels.ccfg(cfg)["people"]["yaroslava"]["accountant"] is True
    assert add(cfg, name="Jānis Otrs TEST")[1]["id"] == "janis"
    assert add(cfg, name="Jānis Trešais TEST")[1]["id"] == "janis2"
    assert "Привет, Ярослава" in team.message(cfg, "yaroslava", "ru") and "Hi Ярослава" in team.message(cfg, "yaroslava", "en")


def test_username_is_optional_and_a_phone_there_becomes_the_phone(tmp_path):
    cfg = cfg_for(tmp_path)
    st, r = add(cfg, name="Pēteris TEST")                                   # no @username at all — fine
    assert st == 200
    st, r = add(cfg, name="Marta TEST", tg="+371 2000 0001")               # many people have no @username: a number typed there
    u = team.load(cfg)[r["id"]]
    assert st == 200 and u["phone"] == "+37120000001" and u.get("tg", "") == ""
    st, r = add(cfg, name="Liene TEST", phone="+37120000002", tg="+37120000003")
    u = team.load(cfg)[r["id"]]
    assert st == 200 and u["phone"] == "+37120000002" and u.get("tg", "") == ""    # the phone field wins


def test_each_person_gets_messages_in_their_own_language(tmp_path):
    cfg = cfg_for(tmp_path)
    st, r = add(cfg, name="Dmitrijs TEST", plang="ru")                     # the desk is in LV, the person reads Russian
    assert st == 200 and "Привет, Dmitrijs" in r["message"] and team.load(cfg)[r["id"]]["lang"] == "ru"
    assert [p for p in team.view(cfg)["people"] if p["id"] == r["id"]][0]["lang"] == "ru"
    assert add(cfg, name="X TEST", plang="de")[1]["error"] == "plang"
    st, _ = team.op(cfg, {"op": "edit", "id": r["id"], "name": "Dmitrijs TEST", "plang": ""})
    assert st == 200 and "lang" not in team.load(cfg)[r["id"]]          # back to «as chosen at the top»


def test_the_message_is_scrolled_into_view_and_copy_works_without_the_clipboard_api():
    js = team.JS if hasattr(team, "JS") else open(team.__file__, encoding="utf-8").read()
    assert "scrollIntoView" in js and "execCommand('copy')" in js and "copy_keys" in js


def test_edit_and_the_chain(tmp_path):
    cfg = cfg_for(tmp_path)
    add(cfg, name="Anna Paraugs TEST", phone="+37120000000", tg="anna_test")
    st, _ = team.op(cfg, {"op": "edit", "id": "anna", "name": "Anna Paraugs TEST", "email": "anna@fictional.example", "role": "lead",
                          "reports_to": "site1", "time": True})
    u = team.load(cfg)["anna"]
    assert st == 200 and u["email"] == "anna@fictional.example" and u["role"] == "lead" and u["reports_to"] == "site1" and u["time"] is True
    assert "phone" not in u and "tg" not in u                 # an emptied field is removed
    assert team.op(cfg, {"op": "edit", "id": "anna", "name": "Anna Paraugs TEST", "reports_to": "anna"})[1]["error"] == "reports_to"
    add(cfg, name="Pēteris TEST", reports_to="anna")
    assert team.op(cfg, {"op": "edit", "id": "anna", "name": "Anna Paraugs TEST", "reports_to": "peteris"})[1]["error"] == "circle"
    assert team.op(cfg, {"op": "edit", "id": "site1", "name": "Jānis TEST"})[1]["error"] == "in_config"
    assert team.op(cfg, {"op": "remove", "id": "anna"})[1]["error"] == "has_reports"


def test_start_links_by_itself_then_take_out(tmp_path):
    cfg = cfg_for(tmp_path)
    add(cfg, name="Anna Paraugs TEST")
    code = team.load(cfg)["anna"]["invite"]
    log = team.wt_log(cfg)
    assert worktime.join_check(log, {}, code, "900000001")[1] == "ok"        # she pressed Start
    v = {p["id"]: p for p in team.view(cfg)["people"]}
    assert v["anna"]["status"] == "linked" and v["site1"]["status"] == "config"
    assert channels.people(cfg)["anna"]["worktime_who"] == "900000001"
    assert "t.me/" not in team.message(cfg, "anna")                           # no invite after Start
    assert team.op(cfg, {"op": "invite", "id": "anna"})[1]["error"] == "joined"
    old = channels.people(cfg)["anna"]["key"]
    st, r = team.op(cfg, {"op": "newkey", "id": "anna"})
    assert st == 200 and old not in r["message"] and channels.people(cfg)["anna"]["key"] in r["message"]
    assert team.op(cfg, {"op": "remove", "id": "anna"})[0] == 200
    assert "anna" not in channels.people(cfg) and "900000001" not in worktime.joined(log)
    add(cfg, name="Pēteris TEST")
    code2 = team.load(cfg)["peteris"]["invite"]
    team.op(cfg, {"op": "remove", "id": "peteris"})
    assert code2 not in worktime._read_json(worktime.invites_path(log))       # an unused invite is gone too


def test_no_bot_and_pages_off(tmp_path):
    cfg = cfg_for(tmp_path, bot="", pages=False)
    st, r = add(cfg, name="Anna Paraugs TEST")
    assert st == 200 and "invite" not in team.load(cfg)["anna"] and "t.me/" not in r["message"] and "/m?k=" not in r["message"]
    assert team.op(cfg, {"op": "invite", "id": "anna"})[1]["error"] == "no_bot"
    assert team.op(cfg, {"op": "newkey", "id": "anna"})[1]["error"] == "pages_off"
    assert team.view(cfg)["pages"] is False


def test_a_broken_team_file_never_stops_the_channels(tmp_path):
    cfg = cfg_for(tmp_path)
    (tmp_path / "team.json").write_text("{not json", encoding="utf-8")
    assert set(channels.people(cfg)) == {"manager", "site1"}


def req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(headers or {})
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    return r.status, r.read().decode("utf-8", "replace")


def test_desk_team_needs_the_token(tmp_path):
    cfg = cfg_for(tmp_path)
    (tmp_path / "dashboard.html").write_text('<html lang="ru"><head></head><body><header><div class="top"><div class="upd">x</div></div></header>'
                                             '<main></main></body></html>', encoding="utf-8")
    P = desk.paths(str(tmp_path))
    tok = desk.token(P["token"])
    srv = __import__("http.server").server.ThreadingHTTPServer(("127.0.0.1", 0), desk.make_handler(P, tok, None, cfg))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        st, page = req(port, "GET", "/")
        assert st == 200 and 'id="team-tx"' in page and "/team.js" in page and "Команда" in page
        assert req(port, "GET", "/team.js")[0] == 200
        assert req(port, "GET", "/team")[0] == 403
        assert req(port, "POST", "/team", {"op": "add", "name": "X TEST"}, {"X-Floktron-Desk": "z" * 40})[0] == 403
        assert req(port, "GET", "/team", headers={"X-Floktron-Desk": tok, "Host": "evil.example"})[0] == 403
        st, body = req(port, "POST", "/team", {"op": "add", "name": "Pēteris TEST"}, {"X-Floktron-Desk": tok})
        assert st == 200 and json.loads(body)["id"] == "peteris"
        st, body = req(port, "GET", "/team", headers={"X-Floktron-Desk": tok})
        assert st == 200 and any(p["id"] == "peteris" for p in json.loads(body)["people"])
    finally:
        srv.shutdown()


def test_start_links_the_page_at_once_without_opening_the_desk(tmp_path):
    """A person pressed Start in the bot and then marks time on the page before anyone opened «👥 Team»:
    the page mark goes to the same person as the bot mark — one row on the dashboard, not two."""
    cfg = cfg_for(tmp_path)
    add(cfg, name="Dmitrijs Paraugs TEST", time=True)
    code = team.load(cfg)["dmitrijs"]["invite"]
    assert "worktime_who" not in team.load(cfg)["dmitrijs"]
    assert worktime.join_check(team.wt_log(cfg), {}, code, "900000002")[1] == "ok"
    P = channels.people(cfg)
    assert P["dmitrijs"]["worktime_who"] == "900000002" and P["dmitrijs"]["tg_chat"] == "900000002"


def test_the_person_form_warns_before_unsaved_changes_are_lost():
    """A card closed by mistake or a power cut must not lose what was typed: a question before «Cancel» / «Close» /
    leaving the page, and a draft kept in the browser (24 h) that is offered again — in LV, RU and EN."""
    import team
    js = team.JS
    assert "beforeunload" in js and "confirm(X.ask_drop)" in js and "localStorage.setItem(DK" in js and "864e5" in js
    assert "no.onclick=function(){if(!drop())return;" in js and "function shut(){if(!drop())return;" in js
    assert "DIRTY=null;dset(null)" in js                      # saved → the draft is gone
    for lang in ("en", "ru", "lv"):
        assert all(team.TX[lang].get(k) for k in ("ask_drop", "draft", "draft_new", "draft_go", "draft_no", "unsaved"))
