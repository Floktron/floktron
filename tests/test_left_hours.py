"""The last hours of a person who left: still approved, still paid (scripts/week.py left, scripts/team.py archive)."""
import datetime

import pytest
from test_receipts import cfg, serve  # noqa: E402,F401

import channels as C
import team
import week as WK
import worktime as W

NOW = datetime.datetime.now()
MON = WK.monday(NOW.date()) - datetime.timedelta(days=7)


@pytest.fixture
def c(cfg):  # noqa: F811
    for k in ("lead1", "w1", "w2"):
        cfg["channels"]["people"][k]["time"] = True
    cfg["worktime"] = {"enabled": True, "week": True, "file": C.data_dir(cfg) + "/worktime.jsonl", "lunch_after_h": 6}
    assert team.op(cfg, {"op": "add", "name": "Anna Paraugs TEST", "time": True, "reports_to": "lead1", "day_end": "17:00"}, "en")[0] == 200
    mine = team.load(cfg)
    mine["anna"]["lunch_min"] = 30
    mine["anna"]["worktime_who"] = "900000001"                       # joined the bot: the marks go under the chat id
    team.save(cfg, mine)
    return cfg


def marks(c, who="900000001", days=(0, 1), end="17:00"):
    for k in days:
        d = MON + datetime.timedelta(days=k)
        for ev, t in (("start", "08:30"), ("end", end)):
            if t:
                W.add(W.events_path(c), who, "Anna", ev, ts=f"{d} {t}")


def off(c):
    assert team.op(c, {"op": "archive", "id": "anna"}, "en")[0] == 200


def test_the_last_week_is_approved_after_the_archive_and_reaches_the_accountant(c):
    boss, lead, w2, acc = (C.people(c)[k] for k in ("boss", "lead1", "w2", "acc"))
    marks(c)
    assert team.op(c, {"op": "archive_ask", "id": "anna"}, "en")[1]["un"] == W.hm(1020, C.lang_of(c))
    keys = set(C.people(c))
    off(c)
    assert "worktime_who" not in team.archive_load(c)["anna"] and set(C.people(c)) == keys - {"anna"}
    page, later = WK.page_team(c, boss, MON), WK.page_team(c, boss, MON + datetime.timedelta(days=7))
    assert "Paraugs" in page and '&quot;op&quot;: &quot;approve&quot;, &quot;pid&quot;: &quot;anna&quot;' in page and '&quot;return&quot;, &quot;pid&quot;: &quot;anna&quot;' not in page
    line = f'<a class="card yr" href="/m/week/team?w={MON.isoformat()}"'
    assert "Paraugs" not in later and line in later and "Paraugs" in WK.page_team(c, lead, MON)
    assert "Paraugs" not in WK.page_team(c, w2, MON) and WK.counts(c, boss)["sub"] == 1 and WK.counts(c, w2)["sub"] == 0
    do = lambda who, op, **k: WK.act(c, who, dict(op=op, pid="anna", wk=MON.isoformat(), **k))[0]  # noqa: E731
    assert do(w2, "approve") and do(acc, "approve") and do(boss, "return", why="x") and do(boss, "submit") and do(boss, "note", date=MON.isoformat(), min=60)
    assert do(boss, "bonus", date=MON.isoformat(), min=60, why="x") == "" and do(boss, "approve") == ""
    assert WK.counts(c, boss)["sub"] == 0 and line not in WK.page_team(c, boss, MON + datetime.timedelta(days=7))
    assert do(acc, "paid") == ""


def test_a_person_without_hours_and_a_closed_week_ask_for_nothing(c):
    assert team.op(c, {"op": "archive_ask", "id": "anna"}, "en")[1]["un"] == ""
    marks(c)
    assert WK.act(c, C.people(c)["boss"], dict(op="approve", pid="anna", wk=MON.isoformat()))[0] == ""
    assert team.op(c, {"op": "archive_ask", "id": "anna"}, "en")[1]["un"] == ""
    off(c)
    assert WK.counts(c, C.people(c)["boss"])["sub"] == 0
    assert WK.week(c, "anna", MON)["status"] == "ok"


def test_work_time_switched_off_leaves_the_open_week_to_be_approved(c):
    marks(c, "w1")
    c["channels"]["people"]["w1"]["time"] = False
    boss, w1 = C.people(c)["boss"], C.people(c)["w1"]
    assert WK.counts(c, boss)["sub"] == 1 and WK.act(c, w1, dict(op="approve", pid="w1", wk=MON.isoformat()))[0]
    assert WK.act(c, boss, dict(op="approve", pid="w1", wk=MON.isoformat()))[0] == "" and WK.counts(c, boss)["sub"] == 0


def test_a_counter_left_running_is_counted_by_the_contract_after_the_archive(c):
    c["worktime"]["midnight"] = {"enabled": True, "from": "2020-01-01"}
    assert W.set_company(c, dict(day_start="08:30", day_end="17:00", work_days="0123456", lunch_min="30")) == ""
    marks(c, days=(0,), end="")
    before = WK.week(c, "anna", MON)["worked"]
    off(c)
    assert WK.week(c, "anna", MON)["worked"] == before == 510


def test_who_came_back_or_shares_the_id_is_not_doubled(c):
    marks(c)
    off(c)
    assert set(WK.archived(c)) == {"anna"}
    assert team.op(c, {"op": "restore", "id": "anna"}, "en")[0] == 200 and not WK.archived(c)


def test_the_month_table_of_who_left_in_the_middle_keeps_the_lunch_and_the_accepted_hours(c, tmp_path):
    import openpyxl
    marks(c, days=(0,))
    ym = MON.strftime("%Y-%m")
    WK.append(c, {"op": "bonus", "id": "b1", "pid": "anna", "date": MON.isoformat(), "min": 120, "by": "boss"})

    def row():
        W.month_xlsx(c, str(tmp_path / "m.xlsx"), ym)
        R = list(openpyxl.load_workbook(tmp_path / "m.xlsx")["Month"].values)
        return next(dict(zip(R[0], r)) for r in R[1:] if r[0].startswith("Anna"))
    was = row()
    assert (was["Hours"], was["Lunch by the contract h"], was["Extra h"], was["Hours to pay"]) == (8.5, 0.5, 2, 10)
    off(c)
    now = row()
    assert {k: v for k, v in now.items() if k != "Person"} == {k: v for k, v in was.items() if k != "Person"}


@pytest.mark.parametrize("bot", [True, False])
def test_a_new_person_of_the_same_name_does_not_take_the_hours_of_who_left(c, bot):
    """The approved hours belong to the record in the archive: a new «Anna» gets an id of her own."""
    if not bot:                                                      # marked on the page: the marks go under the id itself
        mine = team.load(c)
        mine["anna"].pop("worktime_who")
        team.save(c, mine)
    marks(c, "900000001" if bot else "anna")
    assert WK.act(c, C.people(c)["boss"], dict(op="approve", pid="anna", wk=MON.isoformat()))[0] == ""
    was = {k: WK.week(c, "anna", MON)[k] for k in ("status", "total")}
    off(c)
    st, r = team.op(c, {"op": "add", "name": "Anna Cita TEST", "time": True, "reports_to": "lead1"}, "en")
    assert st == 200 and r["id"] == "anna2" and set(WK.archived(c)) == {"anna"}
    assert {k: WK.week(c, "anna", MON)[k] for k in was} == was and was["status"] == "ok"
    assert WK.week(c, "anna2", MON)["total"] == 0 and WK.week(c, "anna2", MON)["status"] != "ok"
    assert team.op(c, {"op": "restore", "id": "anna"}, "en")[0] == 200
    assert team.load(c)["anna"]["name"] == "Anna Paraugs TEST" and team.load(c)["anna2"]["name"] == "Anna Cita TEST"


def _sheet(c):
    r = WK.week(c, "anna", MON)
    return r["status"], r["total"]


def test_the_chat_given_to_another_person_starts_empty_and_the_hours_come_back_with_the_person(c):
    marks(c, days=(0,))
    assert WK.act(c, C.people(c)["boss"], dict(op="approve", pid="anna", wk=MON.isoformat()))[0] == ""
    was = _sheet(c)
    off(c)
    assert team.has_work(c, "anna", team.archive_load(c)["anna"])                      # never deleted for good
    c["channels"]["people"]["w2"]["worktime_who"] = "900000001"                         # the phone of the firm goes to another worker
    marks(c, days=(1,))
    assert set(WK.archived(c)) == {"anna"} and _sheet(c) == was == ("ok", 510)
    assert [r["date"] for r in WK.week(c, "w2", MON)["rows"]] == [(MON + datetime.timedelta(days=1)).isoformat()]
    assert team.op(c, {"op": "restore", "id": "anna"}, "en")[0] == 200 and _sheet(c) == was
    mine = team.load(c)                                                                 # joins the bot again, from another phone
    mine["anna"]["invite"] = "FAKEcode1"
    team.save(c, mine)
    W._write_json(W.used_path(team.wt_log(c)), {"FAKEcode1": {"chat": "900000002"}})
    assert C.people(c)["anna"]["worktime_who"] == "900000002" and _sheet(c) == was
    assert WK.week(c, "anna", MON)["status"] == "ok" and all(e["ev"] != W.MOVED for e in W.read(W.events_path(c)))
    n = len(open(W.events_path(c), encoding="utf-8").read().splitlines())
    C.people(c)
    assert len(open(W.events_path(c), encoding="utf-8").read().splitlines()) == n       # said once


def test_an_open_shift_on_the_page_is_not_joined_to_the_chat(c):
    marks(c, "anna", days=(0,), end="")
    W.follow(c, W.events_path(c), "anna", "900000001")
    assert {e["who"] for e in W.read(W.events_path(c))} == {"anna"}


def test_the_places_and_the_consent_do_not_go_to_the_next_owner_of_the_phone(c):
    import place_check as PC
    p, chat = PC.path_for(W.events_path(c)), "900000001"
    PC.set_consent(p, chat, True, "bot")
    PC._append(p, {"id": "r1", "t": PC._ts(NOW), "ev": "ask", "by": "111", "who": chat, "name": "Anna"})
    PC._append(p, {"id": "r1", "t": PC._ts(NOW), "ev": "sent", "lat": 56.9, "lon": 24.1})
    off(c)
    assert PC.consented(p) == set() and not PC.consent(p, chat)[0] and {r["who"] for r in PC.requests(p).values()} == {"anna"}
    PC.set_consent(p, chat, True, "bot")                              # the next owner chooses for themselves
    assert PC.consented(p) == {chat}
    PC._append(p, {"id": "r0", "t": "2020-01-01 00:00:00", "ev": "ask", "by": "111", "who": chat})
    assert PC.purge(p) == 1 and PC.consented(p) == {chat} and {r["who"] for r in PC.requests(p).values()} == {"anna"}


@pytest.mark.parametrize("way", ["remove", "archive", "purge"])
def test_a_namesake_never_opens_the_page_of_who_left(c, way):
    import passkey
    pid = team.op(c, {"op": "add", "name": "Zane Pirmā TEST"}, "en")[1]["id"]
    was, now = dict(C.people(c)[pid]), datetime.datetime.now().strftime(W.FMT)
    C._append(C.paths(c)["feed"], {"id": "ab" * 5, "ts": now, "person": pid, "text": "private", "buttons": []})
    pk = passkey.Passkeys(c)
    pk.save({**pk.load(), "creds": {pid: [{"id": "FAKE"}], "boss": [{"id": "FAKE2"}]}, "asks": {"x1": {"pid": pid}, "x2": {"pid": "w1"}}})
    for op in {"purge": ("archive", "purge")}.get(way, (way,)):
        assert team.op(c, {"op": op, "id": pid}, "en")[0] == 200
    st = pk.load()
    assert set(st["creds"]) == {"boss"} and set(st["asks"]) == {"x2"} and C.by_key(c, was["key"]) is None
    new = team.op(c, {"op": "add", "name": "Zane Otrā TEST"}, "en")[1]["id"]
    assert new != pid and C.people(c)[new]["key"] != was["key"] and C.people(c)[new]["topic"] != was["topic"] and not C.feed(c, new)
    assert C.by_key(c, was["key"]) is None
    if way == "archive":
        assert team.op(c, {"op": "restore", "id": pid}, "en")[1]["id"] == pid
        assert C.by_key(c, was["key"]) is None and C.people(c)[pid]["topic"] != was["topic"] and not pk.enabled(pid)


def test_two_programs_never_write_into_one_unfinished_file(c, monkeypatch):
    """The desk and the page are two programs with the same data: each has an unfinished file of its own, so a file of devices is
    never left half written (an unreadable one would mean «nobody has a device»)."""
    import os

    import durable
    p, seen, real = C.data_dir(c) + "/passkeys.json", [], durable.replace

    def other_program_writes_now(tmp, path):
        seen.append(tmp)
        if len(seen) == 1:
            with monkeypatch.context() as m:
                m.setattr(os, "getpid", lambda: 999999)
                C._write_json(path, {"creds": {"boss": ["second"]}})
        real(tmp, path)
    monkeypatch.setattr(durable, "replace", other_program_writes_now)
    C._write_json(p, {"creds": {"boss": ["first"]}})
    assert len(set(seen)) == 2 and C._read_json(p) == {"creds": {"boss": ["first"]}}
    assert not [f for f in os.listdir(C.data_dir(c)) if f.endswith(".tmp")]
