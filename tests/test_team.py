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


# ------------------------------------------------------------------ 0.98: the archive, where a person is, the list
def test_switch_off_to_the_archive_and_back(tmp_path):
    cfg = cfg_for(tmp_path)
    r = add(cfg, name="Anna Paraugs TEST", team="Office TEST", phone="+37120000000", email="anna@fictional.example", confirm=False)[1]
    add(cfg, name="Boris Paraugs TEST", reports_to="anna")
    old_link, code = channels.page_link(cfg, channels.people(cfg)["anna"]), team.load(cfg)["anna"]["invite"]
    assert team.op(cfg, {"op": "archive", "id": "anna"})[1]["error"] == "has_reports"       # people report to her
    assert team.op(cfg, {"op": "archive", "id": "manager"})[1]["error"] == "in_config"
    assert team.op(cfg, {"op": "archive", "id": "boris"})[0] == 200
    assert team.op(cfg, {"op": "archive", "id": "anna"})[0] == 200
    a = team.archive_load(cfg)["anna"]
    assert "anna" not in team.load(cfg) and "anna" not in channels.people(cfg) and "anna" not in team_chat.people(cfg)
    assert a["name"] == "Anna Paraugs TEST" and a["phone"] == "+37120000000" and a["archived"] and "invite" not in a and "worktime_who" not in a
    assert code not in worktime._read_json(worktime.invites_path(team.wt_log(cfg)))          # the unused invite is gone
    v = team.view(cfg)
    assert [x["id"] for x in v["archive"]] == ["anna", "boris"] or {x["id"] for x in v["archive"]} == {"anna", "boris"}
    assert "anna" not in {p["id"] for p in v["people"]} and "2000" not in json.dumps(v["archive"])   # the list carries no contacts
    add(cfg, name="Cits TEST")                                             # a save of the people keeps the archive
    assert set(team.archive_load(cfg)) == {"anna", "boris"}
    st, r2 = team.op(cfg, {"op": "restore", "id": "boris", "lang": "en"})
    u = team.load(cfg)["boris"]
    assert st == 200 and r2["id"] == "boris" and u["reports_to"] == "manager"        # her chief is not in the team → the manager
    assert u["invite"].startswith("wt-") and u["invite"] in r2["message"] and "archived" not in u
    st, r3 = team.op(cfg, {"op": "restore", "id": "anna"})
    new_link = channels.page_link(cfg, channels.people(cfg)["anna"])
    assert st == 200 and new_link != old_link and new_link in r3["message"]          # the old page link stays dead
    assert team.archive_load(cfg) == {} and team.op(cfg, {"op": "restore", "id": "anna"})[0] == 404
    team.op(cfg, {"op": "archive", "id": "anna"})
    add(cfg, name="Anna Paraugs TEST")
    assert team.op(cfg, {"op": "restore", "id": "anna"})[1]["error"] == "same_name"
    assert team.op(cfg, {"op": "purge", "id": "anna"})[0] == 200 and team.archive_load(cfg) == {}
    assert team.op(cfg, {"op": "purge", "id": "anna"})[0] == 404
    log = open(tmp_path / "team.log", encoding="utf-8").read()
    assert "kept in the archive" in log and "back from the archive" in log and "2000" not in log and "fictional.example" not in log


def test_the_card_shows_where_a_person_is_and_whom_they_may_write_to(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    cfg = cfg_for(tmp_path)
    cfg["channels"]["chat"]["dir"] = str(tmp_path / "chat")
    add(cfg, name="Anna Paraugs TEST", team="Office TEST")
    add(cfg, name="Boris Paraugs TEST", team="Site TEST", time=True)
    v = team.view(cfg)
    P = {p["id"]: p for p in v["people"]}
    assert v["chat_on"] and P["anna"]["chat"] and len(P["anna"]["convs"]) == 2 and any("Office TEST" in c for c in P["anna"]["convs"])
    assert not any("Site TEST" in c for c in P["anna"]["convs"])                  # another team's conversation is not hers
    assert "Boris" in P["anna"]["dm"] and "Anna" not in P["anna"]["dm"]           # 0.98: everyone with everyone, not oneself
    assert P["boris"]["time"] is True and P["anna"]["time"] is False
    cfg["channels"]["chat"]["enabled"] = False
    v = team.view(cfg)
    assert v["chat_on"] is False and v["people"][0]["convs"] == [] and v["people"][0]["chat"] is False


def test_the_list_has_a_search_groups_and_the_archive():
    js = team.JS
    assert "tm-q" in js and "function norm(" in js and "floktron-team-col" in js              # search, folded groups remembered
    assert "op:'restore'" in js and "op:'purge'" in js and "'archive',X.ask_arch" in js and "X.rm,'remove'" not in js
    for lang in ("en", "ru", "lv"):
        t = team.TX[lang]
        assert all(t.get(k) for k in ("search", "arch", "ask_arch", "restore", "ask_restore", "purge", "ask_purge", "where", "w_dm", "g_boss", "g_none"))
    assert set(team.TX["en"]) == set(team.TX["ru"]) == set(team.TX["lv"])
    assert "сотрудник" not in json.dumps(team.TX["ru"], ensure_ascii=False).lower()               # the word is «участник»


def test_a_crew_goes_to_the_archive_and_comes_back(tmp_path):
    """0.99.18: «🗄» on a crew — the crew leaves the list, its people stay in the team; the crew's conversation leaves the chat list."""
    cfg = cfg_for(tmp_path)
    add(cfg, name="Anna Paraugs TEST", team="Office TEST")
    add(cfg, name="Boris Paraugs TEST", team="Office TEST")
    add(cfg, name="Cits Paraugs TEST", team="Store TEST")
    link = channels.page_link(cfg, channels.people(cfg)["anna"])
    crews = lambda: [x["title"] for x in team_chat.list_for(cfg, "manager") if x["kind"] == "team"]
    assert any("Office TEST" in t for t in crews()) and any("Store TEST" in t for t in crews())
    d = team_chat.dash(cfg)
    assert {x["kind"] for x in d["groups"]} == {"team"} and all(x["kind"] != "team" for x in d["rest"]) and d["groups_title"] and d["rows"]
    assert team.op(cfg, {"op": "crew_archive", "team": "No such TEST"})[1]["error"] == "no_crew"
    st, r = team.op(cfg, {"op": "crew_archive", "team": "office test"})                 # the name — any letter case
    assert st == 200 and r["moved"] == 2
    mine = team.load(cfg)
    assert "team" not in mine["anna"] and "team" not in mine["boris"] and mine["cits"]["team"] == "Store TEST"
    assert channels.page_link(cfg, channels.people(cfg)["anna"]) == link                 # the person's page link is the same
    assert not any("Office TEST" in t for t in crews()) and any("Store TEST" in t for t in crews())
    v = team.view(cfg)
    assert v["crews_archive"] == [{"name": "Office TEST", "date": v["crews_archive"][0]["date"], "n": 2}] and v["crews_archive"][0]["date"]
    add(cfg, name="Dace Paraugs TEST")                                                    # a save of the people keeps the archive of crews
    assert set(team.crews_load(cfg)) == {"Office TEST"}
    team.op(cfg, dict(team.load(cfg)["boris"], op="edit", id="boris", team="Store TEST"))
    st, r = team.op(cfg, {"op": "crew_restore", "team": "Office TEST"})
    mine = team.load(cfg)
    assert st == 200 and r["back"] == 1 and mine["anna"]["team"] == "Office TEST" and mine["boris"]["team"] == "Store TEST"
    assert team.crews_load(cfg) == {} and any("Office TEST" in t for t in crews())
    assert team.op(cfg, {"op": "crew_restore", "team": "Office TEST"})[0] == 404
    team.op(cfg, {"op": "crew_archive", "team": "Office TEST"})
    assert team.op(cfg, {"op": "crew_purge", "team": "Office TEST"})[0] == 200 and team.crews_load(cfg) == {}
    assert "team" not in team.load(cfg)["anna"]                                           # deleted for good — the people stay without a crew
    cfg["channels"]["people"]["site1"]["team"] = "Site TEST"                              # a person written in config.yaml
    assert team.op(cfg, {"op": "crew_archive", "team": "Site TEST"})[1]["error"] == "crew_in_config"
    log = open(tmp_path / "team.log", encoding="utf-8").read()
    assert "a crew went to the archive" in log and "Office TEST" not in log               # the log has no names


def test_the_list_has_the_archive_of_crews():
    js = team.JS
    assert "op:'crew_archive'" in js and "op:'crew_restore'" in js and "op:'crew_purge'" in js and "'_crews'" in js
    for lang in ("en", "ru", "lv"):
        t = team.TX[lang]
        assert all(t.get(k) for k in ("crew_arch", "ask_crew", "crews_h", "crew_on", "crew_back", "crew_del", "ask_crew_del"))
        assert t["err"].get("no_crew") and t["err"].get("crew_in_config")


def test_into_a_crew_from_the_team_and_out_again(tmp_path):
    """0.99.58: «➕ member» on a crew picks someone already in the team — no new invite, the page link stays;
    «✖ Out of the crew» leaves the person in the team without a crew; the search finds Cyrillic and Latin alike."""
    cfg = cfg_for(tmp_path)
    add(cfg, name="Anna Paraugs TEST", team="Office TEST")
    add(cfg, name="Boris Paraugs TEST")
    link = channels.page_link(cfg, channels.people(cfg)["boris"])
    inv = team.load(cfg)["boris"].get("invite")
    st, r = team.op(cfg, {"op": "crew_join", "team": "office test", "id": "boris"})
    mine = team.load(cfg)
    assert st == 200 and mine["boris"]["team"] == "Office TEST" and mine["boris"].get("invite") == inv
    assert channels.page_link(cfg, channels.people(cfg)["boris"]) == link
    assert team.op(cfg, {"op": "crew_join", "team": "Office TEST", "id": "boris"})[1]["error"] == "in_crew"
    assert team.op(cfg, {"op": "crew_join", "team": "No such TEST", "id": "boris"})[1]["error"] == "no_crew"
    assert team.op(cfg, {"op": "crew_join", "team": "Office TEST", "id": "nobody"})[0] == 404
    assert team.op(cfg, {"op": "crew_join", "team": "Office TEST", "id": "manager"})[0] == 400
    assert team.op(cfg, {"op": "crew_join", "team": "Office TEST", "id": "site1"})[1]["error"] == "in_config"
    st, r = team.op(cfg, {"op": "crew_leave", "id": "boris"})
    assert st == 200 and "team" not in team.load(cfg)["boris"] and "boris" in team.load(cfg)
    assert team.op(cfg, {"op": "crew_leave", "id": "boris"})[1]["error"] == "no_crew"
    js = team.JS
    assert "op:'crew_join'" in js and "op:'crew_leave'" in js and "function nm(" in js and "function pick(" in js
    for lang in ("en", "ru", "lv"):
        t = team.TX[lang]
        assert all(t.get(k) for k in ("crew_add", "crew_pick", "crew_in", "crew_out", "ask_crew_out", "crew_none", "crew_new"))
        assert t["err"]["in_crew"] and t["err"]["boss_crew"]
    log = open(tmp_path / "team.log", encoding="utf-8").read()
    assert "into a crew" in log and "Office TEST" not in log


def test_the_team_search_reads_cyrillic_and_latin(tmp_path):
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        return
    js = team.JS
    import re as _re
    tr = _re.search(r"var TR=\{.*?\};", js).group(0)
    body = _re.search(r"function norm\(s\)\{.*?function hit\(p\)", js, _re.S).group(0)[:-len("function hit(p)")]
    probe = tmp_path / "n.js"
    probe.write_text(tr + "\n" + body + """
var P=[['Игорь Гаврилов','igors gavrilovs'],['Dmitriy Gulyaev','дмитрий'],['Inese Ratuta','инесе'],['Andrejs Gavrilovs','андрей гаврилов'],['Игорь Гаврилов','gavrilov'],['Inese Ratuta','игорь']];
console.log(JSON.stringify(P.map(function(x){return nm(x[0],x[1])})))""", encoding="utf-8")
    out = subprocess.run([node, str(probe)], capture_output=True, text=True).stdout.strip()
    assert out == "[true,true,true,true,true,false]"
