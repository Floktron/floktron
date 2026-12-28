# -*- coding: utf-8 -*-
"""«📍 People of the site» (0.99.57, scripts/place_page.py + scripts/sites.py) — TEST · FICTIONAL: who is on shift on a site,
outside the shift only with the person's own consent and only for the manager, the request carries the site, the line
in the site journal, the report of the site, the page and the script. No network (Telegram and signals are caught)."""
import datetime
import http.client
import json
import os
import shutil
import subprocess
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import page_guard as PG  # noqa: E402
import place_check as PC  # noqa: E402
import place_page as PP  # noqa: E402
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
import worktime as W  # noqa: E402

NOW = datetime.datetime.now().replace(second=0, microsecond=0)
TEAM = "Site TEST"


def make_cfg(tmp_path):
    P = {"boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True},
         "lead": {"name": "Jānis TEST (fictional)", "channel": "web", "chat": True, "role": "lead", "team": TEAM, "time": True},
         "w1": {"name": "Pēteris TEST (fictional)", "channel": "web", "chat": True, "team": TEAM, "time": True, "reports_to": "lead"},
         "w2": {"name": "Kulyaev TEST (fictional)", "channel": "web", "chat": True, "team": TEAM, "time": True, "reports_to": "lead"},
         "far": {"name": "Olga TEST (fictional)", "channel": "web", "chat": True, "team": "Warehouse TEST", "time": True}}
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en", "name": "FICTIONAL SIA TEST"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": [9001]},
            "worktime": {"enabled": True, "geo": False, "file": str(tmp_path / "data" / "worktime.jsonl"),
                         "place_check": {"enabled": True, "requesters": ["lead"]}},
            "channels": {"enabled": True, "people": P, "web": {"port": 0, "guard": {"per_ip_min": 100000}},
                         "chat": {"enabled": True, "dir": str(tmp_path / "chat"), "per_min": 1000},
                         "sites": {"enabled": True, "dir": str(tmp_path / "sites")}}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    TC.sync(cfg)
    monkeypatch.setattr(PP, "TG_SEND", lambda c, chat, text, markup, silent: "")
    monkeypatch.setattr(PP, "_push", lambda c, pid, kind: 1)
    monkeypatch.setattr(PP, "_quiet", lambda c, pid: False)
    W.add(W.events_path(cfg), "w1", "Pēteris TEST (fictional)", "start", (NOW - datetime.timedelta(hours=1)).strftime(W.FMT))
    s, err = ST.create(cfg, "boss", "House TEST 12", TEAM)
    assert s and not err
    return dict(cfg=cfg, sid=s, P=C.people(cfg), fp=PP.log_path(cfg))


def by(L):
    return {d["who"]: d for d in L}


def test_people_of_the_site_and_who_can_be_asked(env):
    cfg, P = env["cfg"], env["P"]
    s = ST.site(cfg, env["sid"])
    pp = ST.site_people(cfg, s)
    assert [x[0] for x in pp][0] == "boss" and "far" not in [x[0] for x in pp]       # the warehouse is not on this site
    L, _ = PP.site_people(cfg, P["boss"], pp, NOW)
    D = by(L)
    assert "boss" not in D and D["w1"]["s"] == "on" and (NOW - datetime.timedelta(hours=1)).strftime("%H:%M") in D["w1"]["line"]
    assert D["w2"]["s"] == "no" and "request not allowed" in D["w2"]["line"] and L[0]["who"] == "w1"
    PC.set_consent(env["fp"], "w2", True, "web", NOW)
    assert by(PP.site_people(cfg, P["boss"], pp, NOW)[0])["w2"]["s"] == "off"
    D = by(PP.site_people(cfg, P["lead"], pp, NOW)[0])                                # a crew leader: outside the shift — no
    assert D["w2"]["s"] == "no" and "by the manager only" in D["w2"]["line"] and "lead" not in D
    assert PP.site_people(cfg, P["w1"], pp, NOW) is None                              # a worker does not ask


def test_request_from_the_site_goes_into_its_report_and_journal(env):
    cfg, P, sid = env["cfg"], env["P"], env["sid"]
    code, r = PP.handle(cfg, P["boss"], "/m/place/ask", {"who": "w1", "urgent": True, "sid": sid}, NOW)
    assert code == 200 and r["ok"]
    rec = PC.open_for(env["fp"], "w1", NOW)
    assert rec["sid"] == sid and rec["urgent"]
    assert any("📍 place: asked Pēteris" in j["what"] and "🔴" in j["what"] for j in ST.journal(cfg, sid))
    PC.answer(env["fp"], rec["id"], {"latitude": 56.95, "longitude": 24.1, "horizontal_accuracy": 9}, {}, NOW)
    H = PP.site_requests(cfg, P["boss"], sid, NOW)
    assert len(H) == 1 and H[0][1].startswith("Pēteris") and H[0][2] == "🔴" and H[0][3].startswith("✅") and "±9 m" in H[0][3]
    # a site the requester does not see, or a broken id — the request goes without a site
    other, _ = ST.create(cfg, "boss", "Other TEST", "Warehouse TEST")
    PP.handle(cfg, P["lead"], "/m/place/ask", {"who": "far", "sid": other}, NOW)
    PP.handle(cfg, P["boss"], "/m/place/ask", {"who": "lead", "sid": "1;drop"}, NOW)
    R = {x["who"]: x for x in PC.requests(env["fp"]).values()}
    assert "sid" not in R.get("lead", {}) and PP.site_requests(cfg, P["boss"], other, NOW) == []


def test_block_html_and_escaping(env):
    cfg, P = env["cfg"], env["P"]
    s = ST.site(cfg, env["sid"])
    h = ST.ping_block(cfg, P["boss"], s)
    assert h.startswith(f'<details class="pgo card" data-sid="{env["sid"]}"') and "on shift 1 of 3" in h
    assert h.count('class="pgc"') == 3 and h.count(" disabled>") == 3 and 'class="pgb"' in h and 'class="pgu"' in h   # lead, w2 + the button
    assert 'class="pgq"' not in h                                                    # search only with more than 5 people
    assert ST.ping_block(cfg, P["w1"], s) == ""                                       # a worker — nothing
    assert ST.ping_block(cfg, P["boss"], dict(s, stage="final")) == "" and ST.ping_block(cfg, P["boss"], dict(s, arch="2026-12-01")) == ""
    h = PP.ping_html(cfg, P["boss"], s, [("w1", "<b>X</b>", 'wor"ker')], NOW)
    assert "<b>X</b>" not in h and "&lt;b&gt;X" in h and "wor&quot;ker" in h


def test_the_site_page_and_the_script(env, monkeypatch):
    cfg = env["cfg"]
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def get(who):
            cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
            cn.request("GET", f"/m/site/o?id={env['sid']}", headers={"Host": "127.0.0.1", "Cookie": "fk_k=" + env["P"][who]["key"]})
            r = cn.getresponse()
            return r.status, r.read().decode("utf-8")
        st, body = get("boss")
        assert st == 200 and 'class="pgo card"' in body and "fkPing(document,'/m/place/ask'" in body and "<script>" not in body
        assert 'class="pgo' not in get("w1")[1]
    finally:
        srv.shutdown()
    nd = shutil.which("node")
    if nd:
        p = os.path.join(os.path.dirname(env["fp"]), "ping.js")
        with open(p, "w", encoding="utf-8") as f:
            f.write(PP.PING_JS)
        assert subprocess.run([nd, "--check", p]).returncode == 0
    assert "%" not in PP.PING_JS


def test_texts_have_the_same_keys():
    assert set(PP.TEXT["en"]) == set(PP.TEXT["ru"]) == set(PP.TEXT["lv"])
