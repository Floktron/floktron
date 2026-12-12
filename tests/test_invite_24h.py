# -*- coding: utf-8 -*-
"""0.99.89: every invitation link lives 24 hours — the bot invite, old links, hand-written codes, the «confirm your
address» letter, the partner letters code, a debugger's link. TEST · FICTIONAL — fictional people, no network."""
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import worktime as wt  # noqa: E402

NOW = dt.datetime(2026, 12, 10, 9, 50)
H = lambda n, m=0: dt.timedelta(hours=n, minutes=m)  # noqa: E731


def log(tmp_path):
    return str(tmp_path / "worktime.jsonl")


def test_a_new_invite_lives_24_hours_to_the_minute(tmp_path):
    code, until = wt.new_invite(log(tmp_path), "Anna (TEST)", now=NOW)
    assert until == "2026-12-11 09:50" and wt.invite_until_text(until) == "11.12.2026 09:50"
    assert wt.join_check(log(tmp_path), {}, code, 1, now=NOW + H(24, 1)) == ("Anna (TEST)", "expired")
    assert wt.join_check(log(tmp_path), {}, code, 1, now=NOW + H(23, 59)) == ("Anna (TEST)", "ok")
    assert wt.join_check(log(tmp_path), {}, code, 1, now=NOW + H(900)) == ("Anna (TEST)", "again")   # who joined stays in


def test_a_longer_term_cannot_be_asked_for(tmp_path):
    for kw in ({"days": 30}, {"hours": 720}, {"hours": "many"}):
        _, until = wt.new_invite(log(tmp_path), "Ben (TEST)", now=NOW, **kw)
        assert until == "2026-12-11 09:50"
    assert wt.new_invite(log(tmp_path), "Ben (TEST)", now=NOW, hours=2)[1] == "2026-12-10 11:50"       # shorter is fine


def test_links_made_before_the_update_are_cut(tmp_path):
    old = {"wt-week": {"name": "Week (TEST)", "until": "2026-12-17"}, "wt-today": {"name": "Today (TEST)", "until": "2026-12-10"},
           "wt-in": {"name": "In (TEST)", "until": "2026-12-30"}}
    json.dump(old, open(wt.invites_path(log(tmp_path)), "w", encoding="utf-8"))
    json.dump({"wt-in": {"chat": "7", "ts": "2026-12-01 08:00:00"}}, open(wt.used_path(log(tmp_path)), "w", encoding="utf-8"))
    assert wt.settle(log(tmp_path), None, NOW) == 2 and wt.settle(log(tmp_path), None, NOW + H(5)) == 0   # once, not at every look
    d = json.load(open(wt.invites_path(log(tmp_path)), encoding="utf-8"))
    assert d["wt-week"]["until"] == "2026-12-11 09:50"       # 7 days → 24 hours from the update
    assert d["wt-today"]["until"] == "2026-12-10 23:59"      # its own day came earlier — kept
    assert d["wt-in"]["until"] == "2026-12-30"               # used: that person is in, nothing to cut
    assert wt.join_check(log(tmp_path), {}, "wt-week", 1, now=NOW + H(25))[1] == "expired"
    assert wt.join_check(log(tmp_path), {}, "wt-in", 7, now=NOW + H(25))[1] == "again"


def test_a_hand_written_code_gets_a_clock(tmp_path):
    w = {"invites": {"wt-hand": "Hand (TEST)", "wt-dated": {"name": "Dated (TEST)", "until": "2026-12-10"}}}
    assert wt.join_check(log(tmp_path), w, "wt-nobody", 1, now=NOW) == ("", "unknown")        # the first look starts the clock
    assert json.load(open(wt.seen_path(log(tmp_path)), encoding="utf-8"))["wt-hand"] == "2026-12-10 09:50"
    assert wt.join_check(log(tmp_path), w, "wt-dated", 2, now=NOW + H(15))[1] == "expired"    # its own day ended at 23:59
    assert wt.join_check(log(tmp_path), w, "wt-hand", 3, now=NOW + H(24, 1))[1] == "expired"
    w2 = {"invites": {"wt-hand2": "Hand2 (TEST)"}}
    assert wt.join_check(log(tmp_path), w2, "wt-hand2", 4, now=NOW + H(30))[1] == "ok"
    assert wt.join_check(log(tmp_path), w2, "wt-hand2", 4, now=NOW + H(3000))[1] == "again"


def test_old_whole_day_terms_still_read(tmp_path):
    assert wt.invite_over("2026-12-10", NOW) is False and wt.invite_over("2026-12-09", NOW) is True
    assert wt.invite_over("2026-12-10 09:49", NOW) is True and wt.invite_over("2026-12-10T09:51", NOW) is False
    assert wt.invite_until_text("2026-12-10") == "10.12.2026" and wt.invite_until_text("2026-12-11 09:50", year=False) == "11.12 09:50"


def test_team_shows_the_moment_and_has_no_days_choice(tmp_path):
    import team
    cfg = {"_path": str(tmp_path / "config.yaml"), "telegram": {"data_dir": str(tmp_path), "bot_username": "FictionalTestBot"},
           "channels": {"enabled": True, "web": {"public_url": "https://tasks.fictional.example"}, "chat": {"enabled": True},
                        "people": {"manager": {"name": "Vadītājs TEST", "manager": True, "chat": True, "role": "boss"}}}}
    st, r = team.op(cfg, {"op": "add", "lang": "en", "name": "Anna Paraugs TEST", "role": "worker", "days": 30})
    assert st == 200, r
    p = next(x for x in team.view(cfg)["people"] if x["id"] == r["id"])
    left = dt.datetime.strptime(p["until"], "%Y-%m-%d %H:%M") - dt.datetime.now()
    assert p["status"] == "invited" and H(23, 58) < left <= H(24) and p["until_txt"] == wt.invite_until_text(p["until"], year=False)
    assert wt.invite_until_text(p["until"]) in team.message(cfg, r["id"], "en")
    assert "sel('days'" not in team.JS and "q.days" not in team.JS             # the «2 / 7 / 14 days» choice is gone
    inv = wt._read_json(wt.invites_path(team.wt_log(cfg)))                     # an invite of the old kind, a week long
    inv[team.load(cfg)[r["id"]]["invite"]]["until"] = (dt.date.today() + dt.timedelta(days=7)).isoformat()
    wt._write_json(wt.invites_path(team.wt_log(cfg)), inv)
    p = next(x for x in team.view(cfg)["people"] if x["id"] == r["id"])
    assert len(p["until"]) == 16 and dt.datetime.strptime(p["until"], "%Y-%m-%d %H:%M") - dt.datetime.now() <= H(24)


def test_confirm_letter_lives_24_hours_from_sending(tmp_path):
    import team
    sent = (dt.datetime.now() - H(25)).isoformat(timespec="minutes")
    old = {"for": "a@test.example", "until": (dt.date.today() + dt.timedelta(days=6)).isoformat(), "sent": sent}    # a «7 days» letter
    assert team.chk_over(old) is True
    assert team.chk_over({"sent": (dt.datetime.now() - H(23)).isoformat(timespec="minutes")}) is False
    assert team.chk_over({}) is True and team.CONFIRM_HOURS == 24
    assert team.mail_state({"email": "a@test.example", "email_chk": old}) == "expired"


def test_partner_code_lives_24_hours(tmp_path):
    import partner_mail as pm

    class Keys(dict):
        put = dict.__setitem__

    cfg = {"mail": {"from": "a@test-buve.example"}}
    pid, code, exp = pm.invite("info@test-flizes.example", 14, str(tmp_path), cfg, Keys())
    p = pm.load(str(tmp_path))[pid]
    left = dt.datetime.strptime(p["expires_at"], "%Y-%m-%d %H:%M") - dt.datetime.now()
    assert H(23, 58) < left <= H(24) and exp == dt.datetime.strptime(p["expires_at"], "%Y-%m-%d %H:%M").date()
    assert pm.read_code(code)["expires"] == exp and pm.INVITE_HOURS == 24


def test_debugger_link_24_hours_at_most(tmp_path):
    import debuggers as dg
    assert dg.LINK_HOURS == 24
    dg.add(str(tmp_path), "Dana (TEST)", days=3, link_hours=72, now=NOW)
    raw = open(os.path.join(str(tmp_path), [f for f in os.listdir(str(tmp_path)) if f.endswith(".json")][0]), encoding="utf-8").read()
    assert NOW.strftime("%Y-%m-%d") not in raw.split("link_until")[1][:20] and (NOW + H(24)).strftime("%Y-%m-%d") in raw.split("link_until")[1][:24]
