# -*- coding: utf-8 -*-
"""Whose hours, marks and places a person sees — TEST · FICTIONAL. Only their own and those of the people who report to them
directly; the same site or crew and a place higher up the chain give no right. Checked at the address too, not only on
the page: a direct request with another person's id is refused."""
import datetime
import http.client
import json
import os
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import page_guard as PG  # noqa: E402
import place_check as PC  # noqa: E402
import place_page as PP  # noqa: E402
import sites as ST  # noqa: E402
import team  # noqa: E402
import team_chat as TC  # noqa: E402
import week as WK  # noqa: E402
import worktime as W  # noqa: E402

TEAM = "Site TEST"
NOW = datetime.datetime.now().replace(second=0, microsecond=0)
MON = WK.monday(NOW.date())


def person(name, **k):
    return dict({"name": f"{name} TEST (fictional)", "channel": "web", "chat": True, "team": TEAM, "time": True}, **k)


@pytest.fixture
def env(tmp_path, monkeypatch):
    people = {"boss": person("Boss", manager=True, time=False), "acc": person("Acc", accountant=True, time=False),
              "head": person("Head", role="head", reports_to="boss"), "lead": person("Lead", role="lead", reports_to="head"),
              "w1": person("Worker", reports_to="lead"), "w2": person("Mate", reports_to="lead"),
              "other": person("Other", role="lead", reports_to="boss")}
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en", "name": "FICTIONAL SIA TEST"},
           "telegram": {"data_dir": str(tmp_path / "data")},
           "worktime": {"enabled": True, "week": True, "file": str(tmp_path / "data" / "worktime.jsonl"),
                        "place_check": {"enabled": True, "requesters": ["head", "lead", "other"]}},
           "channels": {"enabled": True, "people": people, "web": {"port": 0, "guard": {"per_ip_min": 100000}},
                        "chat": {"enabled": True, "dir": str(tmp_path / "chat"), "per_min": 1000},
                        "sites": {"enabled": True, "dir": str(tmp_path / "sites")}}}
    TC.sync(cfg)
    monkeypatch.setattr(PP, "TG_SEND", lambda *a: "")
    monkeypatch.setattr(PP, "_push", lambda *a: 1)
    monkeypatch.setattr(PP, "_quiet", lambda *a: False)
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    for who in ("head", "lead", "w1", "w2", "other"):
        W.add(W.events_path(cfg), who, who, "start", (NOW - datetime.timedelta(minutes=5)).strftime(W.FMT))
    sid, err = ST.create(cfg, "boss", "House TEST", TEAM)
    assert sid and not err
    return dict(cfg=cfg, P=C.people(cfg), sid=sid)


SEES = {"boss": {"head", "lead", "w1", "w2", "other"}, "head": {"lead"}, "lead": {"w1", "w2"}, "w1": set(), "w2": set(), "other": set()}
ALL = ("head", "lead", "w1", "w2", "other")


@pytest.mark.parametrize("who", sorted(SEES))
def test_weeks_and_places_by_direct_subordination(env, who):
    cfg, u, own = env["cfg"], env["P"][who], SEES[who]
    assert set(WK.my_people(cfg, u)) == own
    assert {x for x in ALL if x != who and PP.may_see(cfg, u, x)} == own
    page = WK.page_team(cfg, u, MON)
    assert {x for x in ALL if f'data-k="p{x}"' in page} == own
    for x in ALL:
        if x not in own:
            assert WK.act(cfg, u, {"op": "bonus", "pid": x, "min": 60, "why": "x", "wk": MON.isoformat(), "date": NOW.date().isoformat()})[0]
    if PP.can_request(cfg, u):
        card = PP.boss_card(cfg, u, NOW)
        assert {x for x in ALL if f'data-pw="{x}"' in card} == own


def test_accountant_sees_hours_but_no_places(env):
    cfg, u = env["cfg"], env["P"]["acc"]
    assert set(WK.my_people(cfg, u)) == set(ALL)
    assert not PP.can_request(cfg, u) and PP.boss_card(cfg, u, NOW) == ""


def test_the_next_one_up_takes_over_when_the_lead_is_gone(env):
    cfg = env["cfg"]
    cfg["channels"]["people"]["w1"]["reports_to"] = "gone"
    assert not WK.can_lead(cfg, env["P"]["lead"], "w1") and WK.leads_of(cfg, "w1") == ["boss"]


def test_place_requests_history_and_journal(env):
    cfg, P, sid = env["cfg"], env["P"], env["sid"]
    code, r = PP.handle(cfg, P["other"], "/m/place/ask", {"who": "w1", "sid": sid}, NOW)
    assert code == 403 and "shift" not in r["err"] and not PC.requests(PP.log_path(cfg))
    code, r = PP.handle(cfg, P["lead"], "/m/place/ask", {"who": "w1", "sid": sid}, NOW)
    assert code == 200 and r["ok"]
    for who, n in (("boss", 1), ("lead", 1), ("head", 0), ("other", 0)):
        assert len(PP.site_requests(cfg, P[who], sid, NOW)) == n, who
    s, T = ST.site(cfg, sid), TC.people(cfg)
    for who, n in (("boss", 1), ("lead", 1), ("w2", 0), ("other", 0)):
        assert ST._journal_block(cfg, who, s, T).count("📍 place: asked") == n, who
    pp = ST.site_people(cfg, s)
    assert {d["who"] for d in PP.site_people(cfg, P["other"], pp, NOW)[0]} == set()
    assert {d["who"] for d in PP.site_people(cfg, P["lead"], pp, NOW)[0]} == {"w1", "w2"}
    assert "w1" not in PP.ping_html(cfg, P["other"], s, pp, NOW)


def test_contract_hours_only_of_direct_people(tmp_path):
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"}, "telegram": {"data_dir": str(tmp_path / "data")},
           "channels": {"enabled": True, "people": {"boss": {"name": "Boss TEST", "manager": True}}}}

    def add(name, role, rep):
        r = team.op(cfg, {"op": "add", "name": name, "role": role, "reports_to": rep, "time": True, "dog_h": "6"}, "en")
        assert r[0] == 200, r
        return next(k for k, v in team.load(cfg).items() if v["name"] == name)
    head = add("Head Paraugs TEST", "head", "boss")
    lead = add("Lead Paraugs TEST", "lead", head)
    w = add("Worker Paraugs TEST", "worker", lead)
    V = {x["id"]: x for x in team.lead_view(cfg, head)["people"]}
    assert V[lead]["dog_h"] == "6" and V[w]["dog_h"] == "" and not V[w]["time"]
    assert {x["id"]: x["dog_h"] for x in team.lead_view(cfg, lead)["people"]}[w] == "6"


PAGES = ("/m", "/m/work", "/m/week", "/m/week/team", "/m/week/team?past=1", "/m/week/year", "/m/week/year?pid=w2", "/m/chat", "/m/site", "/m/me",
         "/m/nodes", "/m/nodes/api", "/m/team", "/m/team/api", "/m/journal", "/m/journal/chats", "/m/receipts", "/m/invoices", "/m/books", "/m/books/hours",
         "/m/books/hours.xlsx", "/m/books/hours/edlus", "/m/books/month.csv", "/m/books/export.xlsx", "/m/books/pack.zip", "/m/api/summary")


def test_no_page_shows_the_marks_of_a_mate(env):
    """Yesterday's marks of w2 have minutes nobody else has: not on any page of a mate, a foreign lead or the lead's lead."""
    cfg, P = env["cfg"], env["P"]
    day = (NOW - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    for ev, t in (("start", "03:17"), ("end", "11:43")):
        W.add(W.events_path(cfg), "w2", "w2", ev, f"{day} {t}")
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def text(who, path):
            cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
            cn.request("GET", path, headers={"Host": "127.0.0.1", "Cookie": "fk_k=" + P[who]["key"], "X-Floktron-Key": P[who]["key"]})
            return cn.getresponse().read().decode("utf-8", "replace")
        extra = (f"/m/site/o?id={env['sid']}", f"/m/week/team?w={day}")
        for who in ("w1", "other", "head"):
            for path in PAGES + extra:
                b = text(who, path)
                assert "03:17" not in b and "11:43" not in b, (who, path)
        assert "03:17" in text("w2", f"/m/week?w={day}") and "03:17" in text("lead", f"/m/week/team?w={day}")
    finally:
        srv.shutdown()


def test_direct_requests_through_the_server(env):
    cfg, P = env["cfg"], env["P"]
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def go(who, path, body=None):
            cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
            h = {"Host": "127.0.0.1", "Cookie": "fk_k=" + P[who]["key"], "X-Floktron-Key": P[who]["key"], "Content-Type": "application/json"}
            cn.request("POST" if body else "GET", path, body=json.dumps(body) if body else None, headers=h)
            r = cn.getresponse()
            return r.status, r.read().decode("utf-8")
        assert go("w1", "/m/week/year?pid=w1")[0] == 200
        for who, own in SEES.items():
            for x in ALL:
                assert (go(who, f"/m/week/year?pid={x}")[0] == 200) == (x in own or x == who), (who, x)
        assert 'data-k="pw2"' not in go("w1", "/m/week/team")[1] and 'data-k="pw2"' in go("lead", "/m/week/team")[1]
        for who in ("w1", "w2", "other", "head"):
            assert go(who, "/m/place/ask", {"who": "w1" if who != "w1" else "w2"})[0] == 403
            for path in ("/m", "/m/work", f"/m/site/o?id={env['sid']}"):
                b = go(who, path)[1]
                assert 'data-pw="w1"' not in b and 'class="pgc" value="w1"' not in b, (who, path)
        assert go("w1", "/m/journal")[0] == 404
    finally:
        srv.shutdown()
