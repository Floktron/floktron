# -*- coding: utf-8 -*-
"""«🗓 My week» (scripts/week.py) — TEST · FICTIONAL: the member sees their week, the lunch taken off by the contract,
a lead's correction with the reason, extra hours as a line of their own, submit → approve → changed after approval,
pay status without amounts, receipts new → accepted → reimbursed / not accepted, nobody acts on themselves,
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
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200 + b"\xff\xd9"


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
    assert r["worked"] == 8 * 60 + 30 + 8 * 60 + 15 + 4 * 60 and r["status"] == "draft" and r["pay"] == "none"
    html = WK.page_me(env["cfg"], env["P"]["wrk"], MON)
    assert "lunch −30" in html and "Submit the week" in html and "add a receipt" in html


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
    assert r["status"] == "chg" and r["rows"][2]["fix"] == "forgot to tap" and r["rows"][2]["net"] == 5 * 60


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
    assert "unloaded tiles" in WK.page_me(env["cfg"], env["P"]["wrk"], MON)
    assert a("lead", {"op": "bonus_rm", "pid": "wrk", "id": bid, "why": "double"})[0] == ""
    assert WK.week(env["cfg"], "wrk", MON, NOW)["extra"] == 0


def test_receipts_flow(env):
    cfg, P = env["cfg"], env["P"]
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "fuel", "sum": "12,40", "date": "2026-12-02"}, b"not a file")
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "fuel", "sum": "12,40", "date": "2026-12-02"}, JPEG) == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert e["state"] == "new" and e["sum"] == 12.4
    if os.name != "nt":                      # Windows has no POSIX file modes
        assert oct(os.stat(os.path.join(WK.files_dir(cfg), e["fid"])).st_mode & 0o777) == "0o600"
    assert WK.receipt_file(cfg, P["wrk"], e["id"]) and WK.receipt_file(cfg, P["acc"], e["id"]) and not WK.receipt_file(cfg, P["tg"], e["id"])
    assert env["act"]("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})[0]   # not accepted yet
    assert env["act"]("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == ""
    assert env["act"]("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})[0] == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert e["state"] == "paid" and e["paid_at"]
    assert "reimbursed" in WK.page_me(cfg, P["wrk"], MON)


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
    assert ("/m/week", "⏱ Hours and receipts", "") in CW.nav_links(cfg, P["wrk"], "/m")
    assert ("/m/week", "⏱ Hours and receipts", "") in CW.nav_links(cfg, P["acc"], "/m")      # one door for everyone: the tiles
    assert WK.pid_of_chat(cfg, 5001) == "tg"
    line = WK.tg_line(cfg, "tg", "https://test.example")
    assert line.startswith("⏱ Hours and receipts") and "https://test.example/m/week" in line


def test_note_and_year_archive(env):
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert a("lead", {"op": "note", "pid": "wrk", "date": "2026-11-30", "text": "x"})[0]          # only the member's own note
    assert a("wrk", {"op": "note", "date": "2026-11-30", "text": "drove between three sites, 2 h on the road"})[0] == ""
    assert WK.week(cfg, "wrk", MON, NOW)["rows"][0]["note"].startswith("drove between")
    assert "drove between three sites" in WK.page_team(cfg, P["lead"], MON)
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
        assert st == 200 and "My hours" in page and "nonce-" in hd.get("Content-Security-Policy", "") and "<script>" not in page
        st, body, _ = req("POST", "/m/week/api", {"op": "submit", "wk": MON.isoformat()}, kw)
        assert st == 200 and json.loads(body)["ok"]
        st, body, _ = req("POST", f"/m/week/exp?cat=tools&date={MON.isoformat()}", key=kw, raw=JPEG, ctype="application/octet-stream")
        assert st == 200 and json.loads(body)["ok"]
        st, page, _ = req("GET", f"/m/week/team?k={kl}&w={MON.isoformat()}")
        assert st == 200 and "Anna (TEST)" in page and "submitted" in page
        assert req("POST", "/m/week/api", {"op": "submit"})[0] == 403          # no key — no
        assert req("GET", f"/m/week/year?k={kw}&y=2026")[0] == 200
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)      # the page's own refresh: content + its mark
        cn.request("GET", f"/m/week?w={MON.isoformat()}", headers={"Host": "127.0.0.1", "X-Floktron-Key": kw, "X-Floktron-Part": "1"})
        part = json.loads(cn.getresponse().read().decode())
        assert len(part["v"]) == 16 and "My hours" in part["html"] and "<script" not in part["html"]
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
    WK.add_receipt(cfg, env["P"]["wrk"], {"date": "2026-12-01", "cat": "fuel", "sum": "41,50", "note": "SECRET-NOTE (TEST)"}, JPEG)
    d = WK.dash(cfg, datetime.date(2026, 12, 7))
    assert d["n"]["sub"] == 1 and d["n"]["exp"] == 1 and d["wait"] == 2
    row = next(r for r in d["rows"] if r["name"] == "Anna (TEST)" and r["wk"] == "last week")
    assert row["lvl"] == "wait" and "submitted" in row["st"]
    assert "41,50" not in json.dumps(d) and "SECRET-NOTE" not in json.dumps(d)
    monkeypatch.setattr(WK, "dash", lambda c, today=None, _f=WK.dash: _f(c, datetime.date(2026, 12, 7)))
    D = dashboard.collect(cfg, C.data_dir(cfg))
    assert any(a["cat"] == "week" for a in D["attention"])
    html = dashboard.render(D)
    assert 'data-c="week"' in html and "Anna (TEST)" in html and "/m/local?p=week" in html and "41,50" not in html and "SECRET-NOTE" not in html
    assert dashboard.route({"cat": "week", "text": "x"}, set()) == ("week", "")


def test_a_receipt_needs_no_work_time(env):
    """A receipt has nothing to do with hours: the manager and anyone without work time hand it in as everyone does."""
    cfg, P = env["cfg"], env["P"]
    assert WK.add_receipt(cfg, P["boss"], {"cat": "tool", "sum": "4,24", "obj": "Teika TEST"}, JPEG) == ""
    e = WK.receipts(cfg, "boss")[0]
    assert e["state"] == "ok"                                              # nobody above the manager — straight to the accountant
    acc = WK.page_team(cfg, P["acc"], MON)
    assert "Boss (TEST)" in acc and "4.24" in acc.replace(",", ".")
    assert WK.counts(cfg, P["acc"])["reimb"] == 1
    assert WK.add_receipt(cfg, P["acc"], {"cat": "fuel", "sum": "31"}, JPEG) == ""      # the accountant keeps no work time either
    e2 = WK.receipts(cfg, "acc")[0]
    assert e2["state"] == "new" and WK.counts(cfg, P["boss"])["exp"] == 1
    boss = WK.page_team(cfg, P["boss"], MON)
    assert "Acc (TEST)" in boss
    assert WK.act(cfg, P["boss"], {"op": "exp_ok", "pid": "acc", "id": e2["id"]})[0] == ""
    assert WK.receipts(cfg, "acc")[0]["state"] == "ok"
    assert WK.act(cfg, P["acc"], {"op": "approve", "pid": "boss", "wk": MON.isoformat()})[0]   # hours — still only for those who keep them
    me = WK.page_me(cfg, P["boss"], MON)                                    # the manager's own page: the receipt form and the receipt
    assert 'id="expf"' in me
    assert "straight to the accountant" in me and '<option value="">' in me and 'class="pki"' in me
    assert "straight to the accountant" not in WK.page_me(cfg, P["wrk"], MON)
    assert ("/m/week", "⏱ Hours and receipts", "") in CW.nav_links(cfg, P["wrk"], "/m")
    assert ("/m/week", "⏱ Hours and receipts", "") in CW.nav_links(cfg, P["boss"], "/m")
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "tool", "sum": "5"}, JPEG) == "" and WK.receipts(cfg, "wrk")[-1]["state"] == "new"


def test_receipt_form_asks_for_the_kind_and_lists_sites(tmp_path):
    """0.99.90: nothing is chosen for the member in «kind of expense»; the manager reads their own path; a button of our own for the photo."""
    import week as WK
    src = open(WK.__file__, encoding="utf-8").read()
    assert '<option value="">' in src and "T.nocat" in src and 'class="pki"' in src
    for lg in ("en", "ru", "lv"):
        assert set(WK.TX3[lg]) == set(WK.TX3["en"]) and "nocat=" in src
    assert WK._site_names({}, "nobody") == []


def test_hours_and_receipts_open_with_tiles(env):
    """The first page is tiles: my hours, my receipts, and for a lead / the manager / the accountant what waits; each thing has a page of its own."""
    cfg, P = env["cfg"], env["P"]
    hub = WK.page_hub(cfg, P["wrk"])
    assert 'href="/m/week?v=h"' in hub and 'href="/m/week?v=c"' in hub and "/m/week/team" not in hub and "hand in a receipt" in hub
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "fuel", "sum": "12"}, JPEG) == ""
    assert "in progress: 1" in WK.page_hub(cfg, P["wrk"])
    boss = WK.page_hub(cfg, P["boss"])
    assert 'href="/m/week/team"' in boss and 'href="/m/week/team#chw"' in boss and "work time is off" in boss
    hrs = WK.page_me(cfg, P["wrk"], MON, "h")
    assert 'id="expf"' not in hrs and "My hours" in hrs and 'href="/m/week">' in hrs
    rc = WK.page_me(cfg, P["wrk"], MON, "c")
    assert 'id="expf"' in rc and '<details class="card" open>' in rc and "My receipts" in rc
    off = WK.page_me(cfg, P["boss"], MON, "h")
    assert "Your work time is off" in off and 'href="/m/team"' in off
