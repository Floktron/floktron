# -*- coding: utf-8 -*-
"""1.1.30 · a debugger's access never ends silently: three days before the end date a strip stays on the dashboard and
a question on the manager's phone page; the answer is signed by the manager's phone; Telegram carries one line with no
name and no button; no answer — the access ends by itself and the end is written down. All names and chats are
TEST · FICTIONAL."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from test_bot_security import make, msg, press  # noqa: E402
import debuggers as dg  # noqa: E402
import debugger_terms as dt  # noqa: E402

T0 = datetime.datetime(2026, 12, 2, 12, 0, 0)
ON = {"debuggers": {"enabled": True}, "bot_username": "demo_company_bot"}


def at(days, hour=12):
    return T0 + datetime.timedelta(days=days, hours=hour - 12)


def person(d, name="Dana Debugger (TEST)", days=10):
    return dg.add(d, name, 1, days, now=T0)[1]


def kinds(d, kind="term"):
    return [r["text"] for r in dg.rows(d) if r["kind"] == kind]


# ---------------------------------------------------------------- the list
def test_nobody_is_pending_before_the_last_three_days(tmp_path):
    d = str(tmp_path)
    person(d)                                                   # until 2026-12-12
    assert dt.pending(d, now=at(6)) == [] and dt.sweep(d, now=at(6)) == ([], [])
    row = dt.pending(d, now=at(7))[0]
    assert (row["n"], row["until"], row["left"]) == (1, "2026-12-12", 3)
    assert dt.pending(d, now=at(10))[0]["left"] == 0             # the last day is still a day of access
    assert dt.pending(d, now=at(11)) == []                       # the date has passed — nothing to extend


def test_the_manager_is_told_once_and_once_more_on_the_last_day(tmp_path):
    d = str(tmp_path)
    person(d)
    tell, ended = dt.sweep(d, now=at(7))
    assert [r["n"] for r in tell] == [1] and not ended
    assert dt.sweep(d, now=at(7, 18)) == ([], [])                # the same day — no second message
    assert dt.sweep(d, now=at(8)) == ([], []) and dt.sweep(d, now=at(9)) == ([], [])
    assert [r["left"] for r in dt.sweep(d, now=at(10))[0]] == [0]
    assert dt.sweep(d, now=at(10, 20)) == ([], [])
    assert dt.pending(d, now=at(10)) != []                       # the strip stays all the time


def test_extend_moves_the_date_from_the_old_one_and_asks_again_next_time(tmp_path):
    d = str(tmp_path)
    person(d)
    dt.sweep(d, now=at(7))
    p = dt.extend(d, 1, 30, until="2026-12-12", now=at(8))
    assert p["until"] == "2027-01-11" and "warned" not in p
    assert dt.pending(d, now=at(8)) == [] and dg.find(dg.load(d), "1", at(30))
    assert kinds(d) == ["Dana Debugger (TEST) · extended until 2027-01-11"]
    assert dt.extend(d, 1, 30, until="2026-12-12", now=at(8)) is None          # the same button again changes nothing
    assert dg.load(d)["people"][0]["until"] == "2027-01-11"
    assert [r["until"] for r in dt.sweep(d, now=at(37))[0]] == ["2027-01-11"]  # the new date gets its own question


def test_extend_never_goes_further_than_a_year(tmp_path):
    d = str(tmp_path)
    person(d)
    assert dt.extend(d, 1, 5000, now=at(8))["until"] == (at(8).date() + datetime.timedelta(days=365)).isoformat()


def test_do_not_extend_hides_the_strip_and_the_access_ends_on_its_date(tmp_path):
    d = str(tmp_path)
    person(d)
    dt.sweep(d, now=at(7))
    assert dt.decline(d, 1, until="2026-12-12", now=at(8))["no_ext"] == "2026-12-12"
    assert dt.pending(d, now=at(9)) == [] and dt.sweep(d, now=at(10)) == ([], [])
    assert dg.find(dg.load(d), "1", at(10)) and not dg.find(dg.load(d), "1", at(11))
    assert dt.decline(d, 1, until="2026-12-12", now=at(8)) is None             # answered already
    assert dt.extend(d, 1, 30, now=at(9))["until"] == "2027-01-11"             # the manager may still change their mind
    assert dt.pending(d, now=at(9)) == []


def test_no_answer_the_access_ends_and_it_is_written_down_once(tmp_path):
    d = str(tmp_path)
    person(d)
    dt.sweep(d, now=at(7))
    tell, ended = dt.sweep(d, now=at(11))
    assert not tell and [(r["n"], r["until"]) for r in ended] == [(1, "2026-12-12")]
    assert dt.sweep(d, now=at(12)) == ([], [])
    assert kinds(d) == ["Dana Debugger (TEST) · ended 2026-12-12 · not extended"]
    assert dt.extend(d, 1, 30, now=at(11)) is None               # after the end — only /debugger add, with a new link
    assert dg.who(d, 4242, now=at(11)) is None


def test_an_old_end_from_before_the_update_is_not_announced(tmp_path):
    d = str(tmp_path)
    person(d)
    assert dt.sweep(d, now=at(100)) == ([], []) and kinds(d) == []
    assert dg.load(d)["people"][0]["ended"] == "2026-12-12"


def test_a_person_turned_off_is_never_asked_about(tmp_path):
    d = str(tmp_path)
    person(d)
    dg.turn_off(d, "1", now=at(1))
    assert dt.pending(d, now=at(8)) == [] and dt.sweep(d, now=at(8)) == ([], []) and dt.sweep(d, now=at(20)) == ([], [])


def test_every_change_goes_through_the_rights_guard(tmp_path):
    import rights_guard
    d = str(tmp_path)
    person(d)
    dt.sweep(d, now=at(7))
    dt.extend(d, 1, 30, now=at(8))
    rights_guard.read(os.path.join(d, dg.FILE))
    assert not rights_guard.findings(d).get(dg.FILE)             # sealed by FLOKTRON itself — nothing to ask about


def test_the_question_names_the_line_the_date_and_the_days(tmp_path):
    d = str(tmp_path)
    person(d)
    assert dt.waiting(d, "en", 30, now=at(6)) == []
    aid, fp, what, text = dt.waiting(d, "en", 30, now=at(8))[0]
    assert aid == "t-1-20261212" and "30 days" in what and "Dana Debugger (TEST)" in text and "2 days left" in text
    assert dt.waiting(d, "en", 14, now=at(8))[0][1] != fp       # another number of days — another thing to sign
    for bad in ("", "t-1", "t-x-20261212", "t-1-2026-12-12", "d-1-20261212", "t-1-20261212-1", None):
        assert dt.answer(d, bad, "y", now=at(8)) is None
    assert dt.answer(d, aid, "maybe", now=at(8)) is None and dt.answer(d, "t-2-20261212", "y", now=at(8)) is None
    assert dt.answer(d, aid, "y", 30, now=at(8))["until"] == "2027-01-11"
    assert dt.answer(d, aid, "y", 30, now=at(8)) is None         # the same answer again changes nothing


# ---------------------------------------------------------------- the strip
def test_the_strip_shows_only_while_somebody_is_pending_and_escapes_the_name(tmp_path):
    d = str(tmp_path)
    person(d, "<b>Dana</b> (TEST)")
    assert dt.bar(d, "en", now=at(6)) == ""
    b = dt.bar(d, "ru", now=at(8))
    assert 'class="dbg-term"' in b and "&lt;b&gt;Dana&lt;/b&gt;" in b and "<b>Dana" not in b and "2026-12-12" in b
    assert "осталось дней: 2" in b and "Telegram" not in b
    assert "Atkļūdotāja" in dt.bar(d, "lv", now=at(8)).replace("atkļūdotāja", "Atkļūdotāja")
    page = "<html><head></head><body><main><section></section></main></body></html>"
    out = dt.desk_bar(page, d, "en", now=at(8))
    assert out.index("<main>") < out.index("dbg-term") < out.index("<section>")
    assert dt.desk_bar(out, d, "en", now=at(8)) == out            # never twice
    assert dt.desk_bar(page, d, "en", now=at(6)) == page
    dt.decline(d, 1, now=at(8))
    assert dt.bar(d, "en", now=at(8)) == ""


def test_a_broken_list_never_breaks_a_page(tmp_path):
    (tmp_path / dg.FILE).write_text("{not json", encoding="utf-8")
    assert dt.bar(str(tmp_path), "en") == "" and dt.desk_bar("<main>", str(tmp_path)) == "<main>"


# ---------------------------------------------------------------- the bot
def soon(tmp_path, days=2, **cfg):
    b, api = make(tmp_path, **{**ON, **cfg})
    dg.add(str(tmp_path), "Dana Debugger (TEST)", 1, days)        # from today: inside the window at once
    return b, api


def test_bot_says_one_line_without_a_name_a_date_or_a_button(tmp_path):
    b, api = soon(tmp_path)
    b.dbg_term_due()
    m = api.to(999)[-1]
    assert "T1" in m["text"] and "Dana" not in m["text"] and "202" not in m["text"]
    assert "inline_keyboard" not in m["reply_markup"]
    n = len(api.to(999))
    b._dbg_term_at = 0
    b.dbg_term_due()
    assert len(api.to(999)) == n                                  # a second turn of the loop repeats nothing


def test_bot_is_silent_when_the_list_is_off(tmp_path):
    b, api = soon(tmp_path, debuggers={"enabled": False})
    b.dbg_term_due()
    assert api.to(999) == []


def test_a_press_in_telegram_extends_nothing(tmp_path):
    b, api = soon(tmp_path)
    was = dg.load(str(tmp_path))["people"][0]["until"]
    for data in ("dg:x:1:" + was.replace("-", ""), "t-1-" + was.replace("-", "")):
        b.handle(press(999, data))
    assert dg.load(str(tmp_path))["people"][0]["until"] == was


def test_the_command_extends_for_the_manager_only(tmp_path):
    b, api = soon(tmp_path, team_chat_ids=[777])
    was = dg.load(str(tmp_path))["people"][0]["until"]
    b.handle(msg(777, "/debugger extend 1"))                      # not a manager — the date does not move
    assert dg.load(str(tmp_path))["people"][0]["until"] == was
    b.handle(msg(999, "/debugger extend 1 14"))
    assert dg.load(str(tmp_path))["people"][0]["until"] == (datetime.date.fromisoformat(was) + datetime.timedelta(days=14)).isoformat()
    assert "extended until" in api.to(999)[-1]["text"]
    b.handle(msg(999, "/debugger extend 9"))
    assert "No such person" in api.to(999)[-1]["text"]


def test_bot_tells_once_when_the_access_ended(tmp_path):
    b, api = make(tmp_path, **ON)
    d = str(tmp_path)
    dg.add(d, "Dana Debugger (TEST)", 1, 1, now=datetime.datetime.now() - datetime.timedelta(days=5))
    b.dbg_term_due()
    m = api.to(999)[-1]
    assert "T2" in m["text"] and "Dana" not in m["text"] and "inline_keyboard" not in m["reply_markup"]
    n = len(api.to(999))
    b._dbg_term_at = 0
    b.dbg_term_due()
    assert len(api.to(999)) == n


# ---------------------------------------------------------------- the manager's page: the answer is signed by the phone
def _page(tmp_path, monkeypatch):
    from test_action_gate import _phone
    import channels as C
    cfg, pk, u, sent, answer, CW = _phone(tmp_path, monkeypatch)
    d = C.data_dir(cfg)
    dg.add(d, "Dana Debugger (TEST)", 1, 2)
    return cfg, pk, u, answer, CW, d


def test_the_question_is_on_top_of_the_managers_page_only(tmp_path, monkeypatch):
    import channels as C
    cfg, pk, u, answer, CW, d = _page(tmp_path, monkeypatch)
    card = CW.act_card(cfg, u)
    aid = dt.waiting(d, "en", 30)[0][0]
    assert aid in card and "Dana Debugger (TEST)" in card and "Extend" in card and "signed by this phone" in card
    assert CW.act_card(cfg, dict(C.people(cfg)["site1"], id="site1")) == ""


def test_only_a_signed_answer_of_the_manager_extends(tmp_path, monkeypatch):
    cfg, pk, u, answer, CW, d = _page(tmp_path, monkeypatch)
    aid = dt.waiting(d, "en", 30)[0][0]
    was = dg.load(d)["people"][0]["until"]
    assert CW.act_api(cfg, pk, u, "answer", {"act": aid, "ans": "y"})[0] == 403                    # no signature
    assert CW.act_api(cfg, pk, u, "answer", answer(aid, "y", origin="https://evil.example"))[0] == 403
    assert CW.act_api(cfg, pk, u, "answer", dict(answer(aid, "n"), ans="y"))[0] == 403            # «No» signed, «Allow» sent
    assert CW.act_api(cfg, pk, dict(u, manager=False), "answer", answer(aid, "y"))[0] == 403
    assert dg.load(d)["people"][0]["until"] == was
    good = answer(aid, "y")
    assert CW.act_api(cfg, pk, u, "answer", good) == (200, {"ok": True})
    assert dg.load(d)["people"][0]["until"] == (datetime.date.fromisoformat(was) + datetime.timedelta(days=30)).isoformat()
    assert CW.act_api(cfg, pk, u, "answer", good)[0] == 403                                        # the same answer again
    assert aid not in CW.act_card(cfg, u)


def test_a_signed_no_leaves_the_date_and_takes_the_question_away(tmp_path, monkeypatch):
    cfg, pk, u, answer, CW, d = _page(tmp_path, monkeypatch)
    aid = dt.waiting(d, "en", 30)[0][0]
    was = dg.load(d)["people"][0]["until"]
    assert CW.act_api(cfg, pk, u, "answer", answer(aid, "n"))[0] == 200
    p = dg.load(d)["people"][0]
    assert p["until"] == was and p["no_ext"] == was and dt.waiting(d, "en", 30) == [] and dt.bar(d, "en") == ""
