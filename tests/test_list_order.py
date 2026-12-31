# -*- coding: utf-8 -*-
"""One order for every list (scripts/list_order.py): what waits is on top, the forgotten first, then from the new to the
old; what is finished is folded at the bottom. TEST · FICTIONAL — fictional people; no network."""
import datetime
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "scripts"), os.path.join(ROOT, "tests")]
import channels as C  # noqa: E402
import invoices as INV  # noqa: E402
import invoices_page as IP  # noqa: E402
import list_order as LO  # noqa: E402
import receipts as RC  # noqa: E402
import sites as ST  # noqa: E402
import test_receipts as TR  # noqa: E402
import team_chat as TC  # noqa: E402
import test_sites as TS  # noqa: E402
import test_week as TW  # noqa: E402
import week as WK  # noqa: E402

NOW = datetime.datetime(2026, 12, 29, 12, 0).timestamp()
D = 86400
rcfg = TR.cfg


def pos(page, *what):
    at = [page.index(x) for x in what]
    assert at == sorted(at), dict(zip(what, at))
    return True


def test_the_forgotten_first_then_from_the_new_to_the_old():
    L = [("today", NOW), ("yesterday", NOW - D), ("three", NOW - 3 * D), ("four", NOW - 4 * D), ("ten", NOW - 10 * D)]
    for x in (L, L[::-1]):
        assert [n for n, _ in LO.waiting(x, lambda r: r[1], NOW)] == ["ten", "four", "today", "yesterday", "three"]
    assert [n for n, _ in LO.waiting([("none", None), ("today", NOW)], lambda r: r[1], NOW)] == ["today", "none"]
    late = datetime.datetime(2026, 12, 28, 23, 59).timestamp()                                       # by the calendar, not by hours
    assert LO.age({"company": {"language": "ru"}}, late, NOW) == "вчера"


def test_the_words_of_the_days():
    say = lambda lang, n: LO.age({"company": {"language": lang}}, NOW - n * D, NOW)  # noqa: E731
    assert [say("ru", n) for n in (0, 1, 2, 5, 11, 21, 22)] == ["сегодня", "вчера", "2 дня", "5 дней", "11 дней", "21 день", "22 дня"]
    assert [say("lv", n) for n in (0, 2, 11, 21)] == ["šodien", "2 dienas", "11 dienas", "21 diena"] and say("en", 21) == "21 days"
    assert all(set(LO.T[x]) == set(LO.T["en"]) for x in LO.T)


def test_three_are_seen_the_rest_is_folded_and_a_name_is_text():
    c = {"company": {"language": "ru"}}
    assert LO.more(c, ["a", "b", "c"]) == "abc"
    h = LO.more(c, list("abcde"))
    assert h.startswith("abc<details") and "Ещё · 2" in h and " open" not in h
    assert LO.group(c, "x", []) == LO.done(c, []) == ""
    r = LO.row("Y", "<b>x", "<i>", "<u>", "card")
    assert "<b>x" not in r.replace("<b>&lt;b&gt;x", "") and "<i>" not in r and "<u>" not in r


def _age(c, rid, days):
    RC._q(c, "UPDATE rc SET ts=? WHERE id=?", (time.time() - days * D, rid))


def test_receipts_of_the_crew(rcfg):
    ids = [TR.hand_in(rcfg, amount=str(10 + i)) for i in range(5)]
    for r, d in zip(ids, (0, 1, 6, 2, 9)):
        _age(rcfg, r, d)
    page = RC.page_list(rcfg, C.people(rcfg)["lead1"], "team")
    n = [f'id="r{ids[i]}"' for i in (4, 2, 0, 1, 3)]
    assert pos(page, "Waiting for a decision", *n[:3], "More · 2", *n[3:])
    assert page.count('class="odr R"') == 2 and page.count('class="odr Y"') == 3 and "9 days" in page
    assert RC.act(rcfg, "boss", ids[4], "no", {"text": "TEST"}) == ""
    page = RC.page_list(rcfg, C.people(rcfg)["lead1"], "team")
    assert pos(page, n[1], '<details class="rcz"', n[0])                                             # decided — folded at the bottom
    own = RC.page_list(rcfg, C.people(rcfg)["w1"], "mine")
    assert pos(own, "Being checked", n[1], "Not accepted", n[0])                              # by whose step it is
    assert "id=\"r" not in RC.page_list(rcfg, C.people(rcfg)["w2"], "mine")                          # nothing of another person


def test_the_week_of_the_crew(tmp_path):
    c = TW.make_cfg(tmp_path)
    c["channels"]["people"]["aaa"] = {"name": "Aaa (TEST)", "channel": "web", "time": True, "reports_to": "boss"}
    for p in ("wrk", "lead", "5001", "aaa"):
        TW.shift(c, p, "2026-11-30", "08:00", "17:00")
    P, act = C.people(c), lambda by, d: WK.act(c, P[by], dict(d, wk=TW.MON.isoformat()), TW.NOW)
    assert act("wrk", {"op": "submit"})[0] == "" and act("aaa", {"op": "submit"})[0] == "" and act("boss", {"op": "approve", "pid": "aaa"})[0] == ""
    k = {i: f'data-k="p{i}"' for i in P}
    h = WK.page_team(c, P["boss"], TW.MON)
    assert pos(h, "Waiting for a check", k["wrk"], "Waiting for pay", k["aaa"], "Not submitted", k["tg"], k["lead"])
    assert act("acc", {"op": "paid", "pid": "aaa"})[0] == ""
    assert pos(WK.page_team(c, P["boss"], TW.MON), k["wrk"], k["lead"], "✓ Approved · 1", k["aaa"])
    assert k["aaa"] not in WK.page_team(c, P["lead"], TW.MON)                                        # the order opens nobody else's hours


def test_invoices(tmp_path):
    import openpyxl
    d0 = datetime.date.today()
    day = lambda n: (d0 + datetime.timedelta(days=n)).isoformat()  # noqa: E731
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append(INV.HEAD)
    for i, st, due, of in (("P1", "Paid", -40, -50), ("P2", "Paid", -10, -20), ("U1", "To pay by", 20, -1), ("U2", "To pay by", -4, -9), ("U3", "To pay by", 1, -9), ("U4", "To pay by", 30, -9), ("C1", "Not found in statement", -9, -30)):
        x = {"ID": i, "Supplier": f"FICTIONAL {i}", "Type": "Invoice", "Document no.": i, "Date": day(of), "Due": day(due), "Total": 5, "Status": st}
        ws.append([x.get(k, "") for k in INV.HEAD])
    wb.save(tmp_path / "floktron_base.xlsx")
    c = {"company": {"language": "en"}, "telegram": {"data_dir": str(tmp_path)}, "channels": {"enabled": True, "people": {"boss": {"name": "Anna TEST", "channel": "web", "manager": True}}}}
    h = IP.handle(None, c, {"id": "boss", "name": "Anna TEST", "manager": True, "key": "k" * 20}, "GET", "/m/invoices", lambda a, b, x: x, str(tmp_path), lambda x: None)[1]
    n = {i: f'<b>FICTIONAL {i}</b><small>' for i in ("P1", "P2", "U1", "U2", "U3", "U4", "C1")}
    assert pos(h, "Waiting for a decision", n["C1"], "Not paid", n["U2"], n["U3"], n["U1"], "More · 1", n["U4"], "✓ Paid · 2", n["P2"], n["P1"])
    assert "overdue" in h


def test_the_passport_and_the_sites(tmp_path):
    c = TS.make_cfg(tmp_path)
    TC.sync(c)
    sid = ST.create(c, "boss", "House TEST 12", TS.TEAM)[0]
    add = lambda who, i: ST.add_entry(c, who, sid, {"tag": "storm", "text": f"TEST {i}", "date": f"2026-11-{i + 10}"})[0]  # noqa: E731
    E = [add("lead1", i) for i in range(5)]
    P = [add("w1", 5), add("w1", 6)]
    ST._q(c, "UPDATE entry SET ts=? WHERE id=?", (time.time() - 9 * D, P[0]))
    s, n = ST.site(c, sid), lambda e: f'id="e{e}"'
    h = ST.page_site(c, {"id": "lead1"}, s)
    assert pos(h, "Waiting for a decision", n(P[0]), n(P[1]), n(E[4]), n(E[3]), n(E[2]), "More · 2", n(E[1]), n(E[0]))
    assert pos(ST.page_site(c, {"id": "lead1"}, s, new=str(E[0])), n(E[0]), n(E[4]), "More · 2")      # the one just saved is seen
    assert "More · " not in ST.page_site(c, {"id": "lead1"}, s, q="TEST")                                # a search shows everything it found
    v = ST.create(c, "boss", "Van TEST", "", kind="vehicle", plate="TEST-1", model="Van TEST")[0]
    day = lambda k: (datetime.date.today() + datetime.timedelta(days=k)).isoformat()  # noqa: E731
    for k, w in ((40, "insur"), (-2, "toll"), (90, "permit")):
        assert not ST.due_set(c, "boss", v, w, day(k))
    page = ST.page_list(c, C.people(c)["boss"])
    assert '<b class="odn">1</b>' in page and pos(page, f"/m/site/o?id={v}", f"/m/site/o?id={sid}")   # a term is over — on top
    assert not ST.set_stage(c, "boss", sid, "final", day(0)) and pos(ST.page_list(c, C.people(c)["boss"]), f"/m/site/o?id={v}", "✓ Done · 1", f"/m/site/o?id={sid}")


def test_a_sum_that_is_not_a_number_is_text(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append(INV.HEAD)
    x = dict.fromkeys(INV.HEAD, "<i>TEST</i>") | {"Date": datetime.date.today().isoformat(), "Due": "", "Comment": ""}
    ws.append([x[k] for k in INV.HEAD])
    wb.save(tmp_path / "floktron_base.xlsx")
    c = {"company": {"language": "en"}, "telegram": {"data_dir": str(tmp_path)}, "channels": {"enabled": True, "people": {}}}
    h = IP.handle(None, c, {"id": "boss", "name": "Anna TEST", "manager": True, "key": "k" * 20}, "GET", "/m/invoices", lambda a, b, x: x, str(tmp_path), lambda x: None)[1]
    assert "&lt;i&gt;TEST" in h and "<i>TEST" not in h


def test_the_name_of_the_group_is_not_said_again_on_the_line(tmp_path):
    c = TW.make_cfg(tmp_path)
    for p in ("wrk", "lead"):
        TW.shift(c, p, "2026-11-30", "08:00", "17:00")
    P, act = C.people(c), lambda by, d: WK.act(c, P[by], dict(d, wk=TW.MON.isoformat()), TW.NOW)
    line = lambda: WK.page_team(c, P["boss"], TW.MON).split('data-k="pwrk"')[1].split("</summary>")[0]  # noqa: E731
    assert 'class="st ' not in line()                                                  # «Not submitted» is the name of the group
    assert act("wrk", {"op": "submit"})[0] == "" and 'class="st ' not in line()
    assert act("boss", {"op": "return", "pid": "wrk", "why": "TEST"})[0] == ""
    assert line().count('class="st ') == 1 and "returned" in line()                    # not what the group says
    assert act("wrk", {"op": "submit"})[0] == "" and act("boss", {"op": "approve", "pid": "wrk"})[0] == "" and 'class="st ' not in line()
    assert act("acc", {"op": "paid", "pid": "wrk"})[0] == "" and line().count('class="st ') == 1 and "paid" in line()


def test_a_receipt_says_for_what_and_where_not_its_state_twice(rcfg):
    TR.hand_in(rcfg)
    for who, view in (("w1", "mine"), ("lead1", "team")):
        x = RC.page_list(rcfg, C.people(rcfg)[who], view).split('class="odr')[1].split("</summary>")[0]
        assert "diesel (TEST)" in x and x.count("small") == 2 and RC.TEXT["en"]["st"]["new"] not in x


def test_what_exactly_waits_is_seen_when_the_line_is_opened(tmp_path, monkeypatch):
    c, real, now = TW.make_cfg(tmp_path), WK.week, {}
    TW.shift(c, "wrk", "2026-11-30", "08:00", "17:00")
    monkeypatch.setattr(WK, "week", lambda cfg, pid, *a, **k: dict(real(cfg, pid, *a, **k), **(now if pid == "wrk" else {})))
    t, own = WK.tx(c), lambda: WK._mark(c, WK.week(c, "wrk", TW.MON), WK.LP_T["en"])

    def tile(**kw):
        now.update(dict(status="sub", why="", held=[], ask=[], how="", pay="none"), **kw)
        return WK.page_team(c, C.people(c)["boss"], TW.MON).split('data-k="pwrk"')[1].split("</summary>", 1)
    for st, word in (("sub", t["x_wait"]), ("ret", "TEST why"), ("ok", t["x_wait"])):      # a question without an answer
        line, inner = tile(status=st, why="TEST why" if st == "ret" else "", ask=[1])
        assert 'class="st ' not in line and word in inner.split("<details")[0] and t["x_wait"] in inner.split("<details")[0]
    tile(status="ret", why="TEST why", ask=[1])
    assert "TEST why" in own()                                                         # the person has to hand it in again
    assert t["st_auto"] in tile(status="ok", how="auto")[1].split("<details")[0]       # nobody approved it: the term was over


def test_a_group_of_several_states_says_the_state_of_each_line(rcfg):
    TR.hand_in(rcfg)
    P, r = TC.people(rcfg), dict(RC._q(rcfg, "SELECT * FROM rc")[0])
    said = lambda st, view: RC.TEXT["en"]["st"][st] in RC.line(rcfg, dict(RC.get(rcfg, r["id"]), state=st), "lead1", P, view).split("</summary>")[0]  # noqa: E731
    assert said("xa", "team") and said("ok", "team") and not said("new", "team")       # «Further at work» holds several
    assert not said("xa", "acc") and not said("ok", "acc")
