# -*- coding: utf-8 -*-
"""Site check (scripts/site_check.py): offline, on FICTIONAL sites (*.example.com) — no network, nothing is sent."""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import site_check as sc  # noqa: E402

LANGS = ("en", "de", "lv")


def cfg(lang="en", **kw):
    c = {"company": {"name": "Demo SIA (TEST · FICTIONAL)", "language": lang},
         "site_check": {"enabled": True, "notify": "telegram",
                        "sites": [{"url": "https://demo-sia.example.com", "word": "Demo", "pages": ["/" + x + "/" for x in LANGS]},
                                  "https://shop-demo.example.com"]}}
    c["site_check"].update(kw)
    return c


def good(word="Demo", ms=300):
    return {"code": 200, "ms": ms, "body": f"<html>{word} SIA</html>"}


def make_checker(over=None, days=None):
    """A checker that answers from a table: url → fetch() result; days: host → certificate days or an error text."""
    over, days = over or {}, days or {}

    def checker(site, t):
        res = {u: over.get(u, good() if "demo-sia" in u else {"code": 200, "ms": 200, "body": "shop"}) for u in site["pages"]}
        d = days.get(site["host"], 80)
        return sc.evaluate(site, res, d if isinstance(d, int) else None, "" if isinstance(d, int) else d, t)
    return checker


class Box:
    def __init__(self):
        self.sent = []

    def __call__(self, text):
        self.sent.append(text)
        return ""


def at(h, m=0):
    return datetime.datetime(2026, 12, 12, h, m)


def row(rows, host):
    return next(r for r in rows if host in r["name"])


def test_off_by_default(tmp_path):
    assert sc.run({"site_check": {"enabled": False, "sites": ["https://a.example.com"]}}, str(tmp_path)) is None
    assert sc.for_dashboard({}, str(tmp_path)) == []
    assert not (tmp_path / "site_check.json").exists()


def test_only_https_real_hosts():
    _, _, s = sc.settings({"site_check": {"enabled": True, "sites": [
        "http://plain.example.com", "https://user:pw@x.example.com", "https://localhost", "https://ok.example.com",
        {"url": "https://ok2.example.com", "pages": ["/a/", "http://evil.example.com/", "https://ok2.example.com/b/"]}]}})
    assert [x["host"] for x in s] == ["ok.example.com", "ok2.example.com"]
    assert s[1]["pages"] == ["https://ok2.example.com/", "https://ok2.example.com/a/", "https://ok2.example.com/b/"]


def test_all_green(tmp_path):
    box = Box()
    r = sc.run(cfg(), str(tmp_path), now=at(6), checker=make_checker(), net=lambda t: True, sender=box)
    assert [x["st"] for x in r["sites"]] == ["ok", "ok"] and not box.sent
    rows = sc.for_dashboard(cfg(), str(tmp_path), now=at(6, 10))
    assert row(rows, "demo-sia")["st"] == "ok" and "4 of 4 pages" in row(rows, "demo-sia")["note"]


def test_one_page_missing_is_yellow_and_named(tmp_path):
    ch = make_checker({"https://demo-sia.example.com/de/": {"code": 404, "ms": 90, "body": ""}})
    r = sc.run(cfg(), str(tmp_path), now=at(6), checker=ch, net=lambda t: True, sender=Box())
    s = r["sites"][0]
    assert s["st"] == "warn" and "demo-sia.example.com/de/ (answer 404)" in s["note"] and s["fix"]


def test_parking_page_without_word(tmp_path):
    ch = make_checker({"https://demo-sia.example.com/lv/": good(word="Parked domain")})
    r = sc.run(cfg(), str(tmp_path), now=at(6), checker=ch, net=lambda t: True, sender=Box())
    assert r["sites"][0]["st"] == "warn" and "no «Demo»" in r["sites"][0]["note"]


def test_certificate_and_speed(tmp_path):
    t = sc.T["en"]
    site = sc.settings(cfg())[2][0]
    res = {u: good() for u in site["pages"]}
    assert sc.evaluate(site, res, 10, "", t)["st"] == "warn"
    assert sc.evaluate(site, res, 3, "", t)["st"] == "bad"
    assert sc.evaluate(site, res, None, "certificate error: expired", t)["st"] == "bad"
    res[site["pages"][0]] = good(ms=7000)
    s = sc.evaluate(site, res, 80, "", t)
    assert s["st"] == "warn" and "7.0 s" in s["note"]


def test_down_one_line_then_quiet_then_repeat_then_up(tmp_path):
    down = make_checker({u: {"err": "no answer in 15 s"} for u in sc.settings(cfg())[2][0]["pages"]},
                        {"demo-sia.example.com": "no answer in 15 s"})
    box, d = Box(), str(tmp_path)
    r = sc.run(cfg(), d, now=at(8), checker=down, net=lambda t: True, sender=box)
    assert r["sites"][0]["st"] == "bad" and r["sites"][0]["down"] and not box.sent
    sc.run(cfg(), d, now=at(8, 30), checker=down, net=lambda t: True, sender=box)
    assert len(box.sent) == 1 and "demo-sia.example.com does not open (since 12.12 08:00)" in box.sent[0]
    sc.run(cfg(), d, now=at(9), checker=down, net=lambda t: True, sender=box)
    assert len(box.sent) == 1
    sc.run(cfg(), d, now=at(14, 30), checker=down, net=lambda t: True, sender=box)
    assert len(box.sent) == 2
    sc.run(cfg(), d, now=at(15), checker=make_checker(), net=lambda t: True, sender=box)
    assert len(box.sent) == 3 and "opens again" in box.sent[2]
    sc.run(cfg(), d, now=at(15, 30), checker=make_checker(), net=lambda t: True, sender=box)
    assert len(box.sent) == 3


def test_no_internet_here_is_not_site_down(tmp_path):
    box, d = Box(), str(tmp_path)
    down = make_checker({"https://demo-sia.example.com/": {"err": "x"}, **{f"https://demo-sia.example.com/{x}/": {"err": "x"} for x in LANGS}})
    sc.run(cfg(), d, now=at(8), checker=down, net=lambda t: True, sender=box)
    r = sc.run(cfg(), d, now=at(8, 30), checker=down, net=lambda t: False, sender=box)
    assert not r["net"] and all(x["st"] == "warn" and "no internet" in x["note"] for x in r["sites"]) and not box.sent
    sc.run(cfg(), d, now=at(9), checker=down, net=lambda t: True, sender=box)
    assert len(box.sent) == 1          # the pass without internet did not count


def test_notify_none_sends_nothing(tmp_path):
    down = make_checker({u: {"err": "x"} for u in sc.settings(cfg())[2][0]["pages"]})
    box = Box()
    for h in (8, 9):
        sc.run(cfg(notify="none"), str(tmp_path), now=at(h), checker=down, net=lambda t: True, sender=box)
    assert not box.sent


def test_stale_result_is_said(tmp_path):
    sc.run(cfg(lang="ru"), str(tmp_path), now=at(6), checker=make_checker(), net=lambda t: True, sender=Box())
    rows = sc.for_dashboard(cfg(lang="ru"), str(tmp_path), now=at(9))
    assert all(r["st"] == "warn" and "проверка не шла с 12.12 06:00" in r["note"] for r in rows)
    assert row(rows, "shop-demo")["name"] == "Сайт shop-demo.example.com"


def test_dry_writes_nothing(tmp_path):
    r = sc.run(cfg(), str(tmp_path), now=at(6), checker=make_checker(), net=lambda t: True, sender=Box(), dry=True)
    assert r and not os.listdir(tmp_path)


def test_dashboard_shows_the_lines(tmp_path):
    import dashboard
    sc.run(cfg(), str(tmp_path), now=at(6), checker=make_checker(), net=lambda t: True, sender=Box())
    D = dashboard.collect(cfg(), data=str(tmp_path), now=at(6, 5))
    names = [p["name"] for p in D["pulse"]]
    assert "Site demo-sia.example.com" in names and "Site shop-demo.example.com" in names
    json.dumps(D["pulse"])
