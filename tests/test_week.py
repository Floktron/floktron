# -*- coding: utf-8 -*-
"""«🗓 Week» (scripts/week.py) — TEST · FICTIONAL: the member sees their week, the lunch taken off by the contract,
a lead's correction with the reason, extra hours as a line of their own, submit → approve → changed after approval,
pay status without amounts, nobody acts on themselves (receipts are «🧾 Receipts», tests/test_receipts*.py),
the accountant only ticks pay, the Telegram line. No network."""
import datetime
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import week as WK  # noqa: E402
import worktime as W  # noqa: E402

MON = datetime.date(2026, 11, 30)          # a past week: every shift is finished
NOW = datetime.datetime(2026, 12, 7, 9, 0)


def _lines(p):
    """The lines of a log as records see them: on disk they are encrypted (scripts/at_rest.py)."""
    import at_rest
    with open(p, encoding="utf-8") as f:
        return [at_rest.line_in(x.rstrip("\n")) for x in f if x.strip()]


def make_cfg(tmp_path, week=True):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
            "telegram": {"data_dir": str(tmp_path / "data")},
            "worktime": {"enabled": True, "week": week, "lunch_min": 30, "file": str(tmp_path / "data" / "worktime.jsonl")},
            "channels": {"enabled": True, "web": {"port": 0, "public_url": "https://test.example"},
                         "people": {"boss": {"name": "Boss (TEST)", "channel": "web", "manager": True},
                                    "lead": {"name": "Lead (TEST)", "channel": "web", "time": True, "reports_to": "boss"},
                                    "wrk": {"name": "Anna (TEST)", "channel": "web", "time": True, "reports_to": "lead"},
                                    "tg": {"name": "Ivo (TEST)", "channel": "telegram", "time": True, "worktime_who": "5001", "reports_to": "boss"},
                                    "acc": {"name": "Acc (TEST)", "channel": "web", "accountant": True}}}}


def shift(cfg, who, day, a, b, pause=None):
    p = W.events_path(cfg)
    W.add(p, who, who, "start", f"{day} {a}")
    if pause:
        W.add(p, who, who, "pause", f"{day} {pause[0]}")
        W.add(p, who, who, "back", f"{day} {pause[1]}")
    W.add(p, who, who, "end", f"{day} {b}")


@pytest.fixture
def env(tmp_path):
    cfg = make_cfg(tmp_path)
    shift(cfg, "wrk", "2026-11-30", "08:00", "17:00")                       # 9 h, no own pause → lunch −30
    shift(cfg, "wrk", "2026-12-01", "08:00", "17:00", ("12:00", "12:45"))   # own pause 45 → no lunch taken off
    shift(cfg, "wrk", "2026-12-02", "08:00", "12:00")                       # 4 h → no lunch
    P = C.people(cfg)
    return dict(cfg=cfg, P=P, act=lambda by, d: WK.act(cfg, P[by], dict(d, wk=MON.isoformat()), NOW))


def test_off_by_default(tmp_path):
    cfg = make_cfg(tmp_path, week=False)
    assert not WK.enabled(cfg) and WK.card(cfg, C.people(cfg)["wrk"]) == ""
    assert all(h != "/m/week" for h, _, _ in CW.nav_links(cfg, C.people(cfg)["wrk"], "/m"))


def test_member_sees_hours_and_lunch(env):
    r = WK.week(env["cfg"], "wrk", MON, NOW)
    assert [x["lunch"] for x in r["rows"]] == [30, 0, 0]
    assert r["lunch"] == 30 and r["worked"] == 9 * 60 + 8 * 60 + 15 + 4 * 60 and r["status"] == "draft" and r["pay"] == "none"
    html = WK.page_me(env["cfg"], env["P"]["wrk"], MON)
    assert "lunch" not in html and "Submit the week" in html


def test_submit_approve_change_and_pay(env):
    a = env["act"]
    assert a("wrk", {"op": "submit"})[0] == ""
    assert WK.week(env["cfg"], "wrk", MON, NOW)["status"] == "sub"
    assert a("wrk", {"op": "approve", "pid": "wrk"})[0]                   # not to oneself
    assert a("tg", {"op": "approve", "pid": "wrk"})[0]                    # not their lead
    assert a("lead", {"op": "approve", "pid": "wrk"})[0] == ""
    r = WK.week(env["cfg"], "wrk", MON, NOW)
    assert r["status"] == "ok" and r["pay"] == "wait"
    assert a("lead", {"op": "paid", "pid": "wrk"})[0]                     # a lead does not tick pay
    assert a("acc", {"op": "paid", "pid": "wrk"})[0] == ""
    r = WK.week(env["cfg"], "wrk", MON, NOW)
    assert r["pay"] == "paid" and r["paid_at"]
    assert a("boss", {"op": "fix", "pid": "wrk", "date": "2026-12-02", "end": "13:00", "why": "forgot to tap"})[0] == ""
    r = WK.week(env["cfg"], "wrk", MON, NOW)
    assert r["status"] == "ok" and r["by"] == "boss" and r["rows"][2]["fix"] == "forgot to tap" and r["rows"][2]["net"] == 5 * 60


def test_return_needs_reason(env):
    assert env["act"]("lead", {"op": "return", "pid": "wrk"})[0]
    assert env["act"]("lead", {"op": "return", "pid": "wrk", "why": "Tuesday was 7 h"})[0] == ""
    r = WK.week(env["cfg"], "wrk", MON, NOW)
    assert r["status"] == "ret" and r["why"] == "Tuesday was 7 h"


def test_extra_hours_own_line(env):
    a = env["act"]
    assert a("wrk", {"op": "bonus", "pid": "wrk", "min": 120, "why": "x"})[0]      # not to oneself
    assert a("lead", {"op": "bonus", "pid": "wrk", "min": 7, "why": "x"})[0]       # 15-minute steps
    assert a("lead", {"op": "bonus", "pid": "wrk", "min": 120, "why": "unloaded tiles", "date": "2026-12-01"})[0] == ""
    r = WK.week(env["cfg"], "wrk", MON, NOW)
    assert r["extra"] == 120 and r["total"] == r["worked"] + 120
    bid = r["bonus"][0]["id"]
    html = WK.page_me(env["cfg"], env["P"]["wrk"], MON)
    assert "01.12 · +2 h 00 min" in html and "unloaded tiles" not in html          # the reason is in the journal, the page has the hours
    assert a("lead", {"op": "bonus_rm", "pid": "wrk", "id": bid, "why": "double"})[0] == ""
    assert WK.week(env["cfg"], "wrk", MON, NOW)["extra"] == 0


def test_team_page_and_counts(env):
    env["act"]("wrk", {"op": "submit"})
    lead = WK.page_team(env["cfg"], env["P"]["lead"], MON)
    assert "Anna (TEST)" in lead and "Ivo (TEST)" not in lead and "Approve" in lead
    boss = WK.page_team(env["cfg"], env["P"]["boss"], MON)
    assert "Anna (TEST)" in boss and "Ivo (TEST)" in boss and "Lead (TEST)" in boss
    acc = WK.page_team(env["cfg"], env["P"]["acc"], MON)
    assert "Anna (TEST)" in acc and "Approve" not in acc


def test_nav_and_telegram_line(env, monkeypatch):
    cfg, P = env["cfg"], env["P"]
    assert ("/m/week", "🗓 Week", "") in CW.nav_links(cfg, P["wrk"], "/m")
    assert any(h == "/m/week/team" for h, _, _ in CW.nav_links(cfg, P["acc"], "/m"))
    assert WK.pid_of_chat(cfg, 5001) == "tg"
    line = WK.tg_line(cfg, "tg", "https://test.example")
    assert line.startswith("🗓 Week") and "https://test.example/m/week" in line


def test_note_and_year_archive(env):
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert a("lead", {"op": "note", "pid": "wrk", "date": "2026-11-30", "min": "60"})[0]          # only the member's own hours
    assert a("wrk", {"op": "note", "date": "2026-11-30", "min": "120", "text": "words"})[0] == ""
    assert [x["min"] for x in WK.week(cfg, "wrk", MON, NOW)["ask"]] == [120]
    page = WK.page_team(cfg, P["lead"], MON)
    assert "+2 h 00 min" in page and "words" not in page
    shift(cfg, "wrk", "2026-03-10", "08:00", "16:00")
    Y = WK.year(cfg, "wrk", 2026, NOW)
    assert [r["wk"] for r in Y] == ["2026-11-30", "2026-03-09"]
    page = WK.page_year(cfg, P["wrk"], "wrk", 2026)
    assert "/m/week?w=2026-03-09" in page and "Year 2026" in page
    assert WK.year(cfg, "wrk", 2025, NOW) == []


def test_through_the_page_server(env):
    import http.client
    import json
    import threading
    cfg = env["cfg"]
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def req(method, path, body=None, key=None, raw=None, ctype="application/json"):
            cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            h = {"Host": "127.0.0.1", "Content-Type": ctype}
            if key:
                h["X-Floktron-Key"] = key
            cn.request(method, path, body=raw if raw is not None else (json.dumps(body) if body is not None else None), headers=h)
            r = cn.getresponse()
            return r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders())
        kw, kl = env["P"]["wrk"]["key"], env["P"]["lead"]["key"]
        st, page, hd = req("GET", f"/m/week?k={kw}&w={MON.isoformat()}")
        assert st == 200 and "My week" in page and "nonce-" in hd.get("Content-Security-Policy", "") and "<script>" not in page
        st, body, _ = req("POST", "/m/week/api", {"op": "submit", "wk": MON.isoformat()}, kw)
        assert st == 200 and json.loads(body)["ok"]
        assert req("POST", f"/m/week/exp?date={MON.isoformat()}", key=kw, raw=b"x", ctype="application/octet-stream")[0] == 404   # receipts live in «🧾 Receipts»
        st, page, _ = req("GET", f"/m/week/team?k={kl}&w={MON.isoformat()}")
        assert st == 200 and "Anna (TEST)" in page and "submitted" in page
        assert req("POST", "/m/week/api", {"op": "submit"})[0] == 403          # no key — no
        assert req("GET", f"/m/week/year?k={kw}&y=2026")[0] == 200
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)      # the page's own refresh: content + its mark
        cn.request("GET", f"/m/week?w={MON.isoformat()}", headers={"Host": "127.0.0.1", "X-Floktron-Key": kw, "X-Floktron-Part": "1"})
        part = json.loads(cn.getresponse().read().decode())
        assert len(part["v"]) == 16 and "My week" in part["html"] and "<script" not in part["html"]
        WK.act(cfg, env["P"]["lead"], {"op": "approve", "pid": "wrk", "wk": MON.isoformat()}, NOW)
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        cn.request("GET", f"/m/week?w={MON.isoformat()}", headers={"Host": "127.0.0.1", "X-Floktron-Key": kw, "X-Floktron-Part": "1"})
        assert json.loads(cn.getresponse().read().decode())["v"] != part["v"]
        assert req("GET", f"/m/week/year?k={kw}&y=2026&pid=lead")[0] == 404     # not someone else's year
        assert req("GET", f"/m/week/year?k={kl}&y=2026&pid=wrk")[0] == 200
        st, page, _ = req("GET", f"/m?k={kw}")
        assert st == 200 and "/m/week" in page
    finally:
        srv.shutdown()


def test_dashboard_block_hours_and_statuses_no_amounts(env, monkeypatch):
    import dashboard
    cfg = env["cfg"]
    assert WK.dash(dict(cfg, worktime=dict(cfg["worktime"], week=False))) is None       # off → no block
    env["act"]("wrk", {"op": "submit"})
    d = WK.dash(cfg, datetime.date(2026, 12, 7))
    assert d["n"]["sub"] == 1 and d["wait"] == 1 and set(d["n"]) == {"sub", "pay", "held", "expl"}
    row = next(r for r in d["rows"] if r["name"] == "Anna (TEST)" and r["wk"] == "last week")
    assert row["lvl"] == "wait" and "submitted" in row["st"]
    assert "41,50" not in json.dumps(d) and "SECRET-NOTE" not in json.dumps(d)
    monkeypatch.setattr(WK, "dash", lambda c, today=None, _f=WK.dash: _f(c, datetime.date(2026, 12, 7)))
    D = dashboard.collect(cfg, C.data_dir(cfg))
    assert any(a["cat"] == "week" for a in D["attention"])
    html = dashboard.render(D)
    assert 'data-c="week"' in html and "Anna (TEST)" in html and "/m/local?p=week" in html and "41,50" not in html and "SECRET-NOTE" not in html
    assert dashboard.route({"cat": "week", "text": "x"}, set()) == ("week", "")


def test_line_leads_to_the_week(env):
    """1.1.0: the line on the page of the one who acts next leads to the place — «Team week» for the lead,
    «My week» for the member; only the two week paths are accepted, nothing when the week is off."""
    assert env["act"]("wrk", {"op": "submit"})[0] == ""
    feed = [json.loads(x) for x in open(C.paths(env["cfg"])["feed"], encoding="utf-8")]
    it = [x for x in feed if x["person"] == "lead"][-1]
    assert it["go"] == "/m/week/team"
    card = CW.info_card(env["cfg"], it, "x")
    assert 'href="/m/week/team"' in card and "Open the week" in card
    assert 'href="/evil"' not in CW.info_card(env["cfg"], dict(it, go="/evil"), "x")
    env["cfg"]["worktime"]["week"] = False
    assert "Open the week" not in CW.info_card(env["cfg"], it, "x")


def test_the_week_moves_by_itself_and_closed_weeks_take_a_correction(env):
    """1.1.0 worktime.week_auto (off by default): not approved by Tuesday 00:00 → accepted, the deadline passed; a zero
    week too, without «waiting for pay»; a closed week is changed only by a «➕ Correction» in the open week."""
    cfg, P, a = env["cfg"], env["P"], env["act"]
    tue = datetime.datetime(2026, 12, 8, 0, 0)
    assert WK.week(cfg, "wrk", MON, tue)["status"] == "draft"                     # off — nothing moves
    cfg["worktime"]["week_auto"] = True
    assert WK.week(cfg, "wrk", MON, NOW)["status"] == "draft"                     # Monday: still the lead's time
    r = WK.week(cfg, "wrk", MON, tue)
    assert r["status"] == "ok" and r["how"] == "auto" and r["pay"] == "wait" and "accepted by the deadline" in WK.status_html(cfg, r)
    z = WK.week(cfg, "tg", MON, tue)
    assert z["status"] == "ok" and z["total"] == 0 and z["pay"] == "none"         # a zero week closes too, nothing to pay
    assert WK.act(cfg, P["lead"], {"op": "fix", "pid": "wrk", "wk": MON.isoformat(), "date": "2026-12-02", "end": "13:00", "why": "x"}, tue)[0]
    e = WK.act(cfg, P["boss"], {"op": "fix", "pid": "wrk", "wk": MON.isoformat(), "date": "2026-12-02", "end": "13:00", "why": "x"}, tue)[0]
    assert e == WK.tx(cfg)["e_corr"]                                               # the manager too — a correction, not in place
    c = lambda by, d: WK.act(cfg, P[by], dict(d, op="corr", pid="wrk", wk=MON.isoformat()), tue)  # noqa: E731
    assert c("lead", {"min": 60, "why": "x"})[0] and c("boss", {"min": 7, "why": "x"})[0] and c("boss", {"min": -60})[0]
    assert c("boss", {"min": -60, "why": "Tuesday was 1 h shorter"})[0] == ""
    assert WK.week(cfg, "wrk", MON, tue)["total"] == r["total"]                   # the closed week stays as it was
    nxt = WK.week(cfg, "wrk", MON + datetime.timedelta(days=7), tue)
    assert nxt["extra"] == -60 and "correction for the week of 30.11: −1 h 00 min" in WK.week_html(cfg, nxt, P["boss"])
    assert "➕ Correction" in WK.page_team(cfg, P["boss"], MON)


def test_the_managers_own_week_is_approved_at_once(env):
    cfg = env["cfg"]
    cfg["channels"]["people"]["boss"]["time"] = True
    P = C.people(cfg)
    ok, msg = WK.act(cfg, P["boss"], {"op": "submit", "wk": MON.isoformat()}, NOW)
    r = WK.week(cfg, "boss", MON, NOW)
    assert ok == "" and r["status"] == "ok" and r["how"] == "self" and msg == WK.tx(cfg)["st_self"]


def test_work_name_manager_sees_both_lead_only_work_name(env):
    """1.1.5: a member chose a work name in «👤 About me» — the manager and the accountant see «work name (name in the
    books)» in the team week; the crew leader sees only the work name; a correction writes the name in the books."""
    import about_me
    cfg = env["cfg"]
    assert about_me.save(cfg, "wrk", {"name": "Plitka-7"})[0] == 200
    P = C.people(cfg)
    boss = WK.page_team(cfg, P["boss"], MON)
    assert "Plitka-7 (Anna (TEST))" in boss
    acc = WK.page_team(cfg, P["acc"], MON)
    assert "Plitka-7 (Anna (TEST))" in acc
    lead = WK.page_team(cfg, P["lead"], MON)
    assert "Plitka-7" in lead and "Anna (TEST)" not in lead
    WK.act(cfg, P["lead"], {"op": "fix", "pid": "wrk", "wk": MON.isoformat(), "date": "2026-12-02", "end": "13:00", "why": "forgot"}, NOW)
    rows = [json.loads(x) for x in _lines(W.events_path(cfg))]
    fixes = [r for r in rows if r.get("op") == "fix" or r.get("kind") == "fix" or "fix" in json.dumps(r)]
    assert fixes and all("Plitka" not in json.dumps(r) for r in rows)      # the hours journal keeps the name in the books
