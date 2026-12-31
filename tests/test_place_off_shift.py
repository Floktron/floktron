# -*- coding: utf-8 -*-
"""0.99.39 «📍 Place outside the shift» (TEST · FICTIONAL): off by default; only the person turns it on or off; only the
manager asks outside the shift; quiet time stops it (urgent too); at most off_shift_day a day; «Not now» and no answer
read the same to the manager; the person's choice is kept in the log; the bot and the page. No network."""
import datetime
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
import channels as C  # noqa: E402
import place_check as PC  # noqa: E402
import place_page as PP  # noqa: E402
import worktime as W  # noqa: E402

from test_place_check import bot, staff, msg, texts_to  # noqa: E402
from test_place_page import make_cfg, NOW  # noqa: E402

T = datetime.datetime
CF = PC.cfg({"place_check": {"enabled": True}})


# ---------------------------------------------------------------- the rules
def test_off_by_default_and_only_the_person_changes_it(tmp_path):
    p = str(tmp_path / PC.FILE)
    assert PC.consent(p, "1") == (False, "") and CF["off_shift_day"] == 3
    assert PC.can_ask(CF, p, "1", False, True, manager=True)[1] == "not_on_shift"
    PC.set_consent(p, "1", True, "telegram", T(2026, 12, 3, 18, 0))
    assert PC.consent(p, "1") == (True, "2026-12-03 18:00:00") and PC.consented(p) == {"1"}
    assert PC.can_ask(CF, p, "1", False, True, T(2026, 12, 3, 19, 0), manager=True)[0]
    PC.set_consent(p, "1", False, "web")
    assert not PC.consent(p, "1")[0] and PC.consented(p) == set()
    assert PC.requests(p) == {}                                   # consent lines are not requests


def test_only_manager_quiet_and_day_limit(tmp_path):
    p = str(tmp_path / PC.FILE)
    now = T(2026, 12, 3, 19, 0)
    PC.set_consent(p, "1", True, "", now)
    assert PC.can_ask(CF, p, "1", False, True, now, manager=False)[1] == "off_only_boss"     # a dispatcher — no
    assert PC.can_ask(CF, p, "1", False, True, now, manager=True, quiet=True)[1] == "quiet"
    for i in range(3):
        t = now + datetime.timedelta(minutes=40 * i)
        assert PC.can_ask(CF, p, "1", False, True, t, manager=True)[0]
        r = PC.ask(p, "99", "Boss", "1", "Anna", t, off=True)
        PC.decline(p, r["id"], t)
    ok, why, v = PC.can_ask(CF, p, "1", False, True, now + datetime.timedelta(hours=3), manager=True)
    assert why == "day_limit" and v["c"] == 3
    assert PC.can_ask(CF, p, "1", False, True, now + datetime.timedelta(hours=25), manager=True)[0]
    assert PC.can_ask(CF, p, "1", True, True, now + datetime.timedelta(hours=3), manager=False)[0]   # on shift — as before


def test_no_and_silence_look_the_same_to_the_manager(tmp_path):
    p = str(tmp_path / PC.FILE)
    now = T(2026, 12, 3, 19, 0)
    a = PC.ask(p, "99", "Boss", "1", "Anna", now, off=True)
    b = PC.ask(p, "99", "Boss", "2", "Ivo", now, off=True)
    d = PC.decline(p, a["id"], now)
    e = PC.expire(p, now + datetime.timedelta(minutes=16))[0]
    for lg in ("ru", "lv", "en"):
        assert PC.result_text(d, lg).replace("Anna", "X")[:-7] == PC.result_text({**e, "name": "X"}, lg)[:-7]
    assert "место не получено" in PC.result_text(d, "ru") and "не сейчас" in PC.mine(p, "1", "ru")   # the person sees the truth
    assert PC.ask_text("ru", a, 60).startswith("🌙 Вне рабочего времени") and "ответ добровольный" in PC.ask_text("ru", a, 60)
    assert not PC.ask_text("ru", {"by_name": "B"}, 60).startswith("🌙")
    assert "🌙" in PC.mine(p, "2", "ru")
    assert b["off"] is True


def test_purge_keeps_the_latest_choice(tmp_path):
    p = str(tmp_path / PC.FILE)
    old = T(2026, 9, 1, 10, 0)
    PC.set_consent(p, "1", True, "", old)
    PC.set_consent(p, "1", False, "", old + datetime.timedelta(days=1))
    PC.set_consent(p, "1", True, "", old + datetime.timedelta(days=2))
    PC.set_consent(p, "2", True, "", old)
    PC.purge(p, T(2026, 12, 3, 10, 0), 60)
    rows = [r for r in PC.load(p) if r.get("ev") == "consent"]
    assert len(rows) == 2 and PC.consented(p) == {"1", "2"}


def test_quiet_cmd_is_the_owners_command_and_a_failure_means_quiet(tmp_path):
    c = {**CF, "quiet_cmd": ["python3", "my_quiet.py"]}
    assert PC.quiet_cmd(CF, "5001") is None                                           # no command — the page settings decide
    assert PC.quiet_cmd(c, "5001") == ["python3", "my_quiet.py", "5001"]
    assert PC.quiet_cmd({**CF, "quiet_cmd": "python3 my_quiet.py"}, "-77") == ["python3", "my_quiet.py", "-77"]
    assert PC.quiet_cmd(c, "5001; rm -rf /") == []                                    # an odd id never reaches the command
    b = bot(tmp_path)
    say = tmp_path / "say.py"
    say.write_text("import sys\nprint('quiet' if sys.argv[1] == '2' else 'no')\n", encoding="utf-8")
    b.wt["worktime"]["place_check"] = {"enabled": True, "quiet_cmd": [sys.executable, str(say)]}
    assert b.pc_quiet("2") is True and b.pc_quiet("1") is False
    b.wt["worktime"]["place_check"]["quiet_cmd"] = ["python3", str(say)]            # «python3» = the bot's own Python
    assert b.pc_quiet("2") is True and b.pc_quiet("1") is False
    b.wt["worktime"]["place_check"]["quiet_cmd"] = [sys.executable, str(tmp_path / "missing.py")]
    assert b.pc_quiet("1") is True                                                    # failed → do not send
    b.wt["worktime"]["place_check"]["quiet_cmd"] = [str(tmp_path / "no-such-program")]
    assert b.pc_quiet("1") is True
    b.wt["worktime"]["place_check"]["quiet_cmd"] = []
    assert b.pc_quiet("1") is False                                                   # nothing known → not quiet


# ---------------------------------------------------------------- the bot
def test_bot_switch_and_request_outside_shift(tmp_path, monkeypatch):
    b = bot(tmp_path)
    monkeypatch.setattr(b, "pc_quiet", lambda who: False)
    b.handle(msg(2, "/mesto"))                                      # Ivo: his log + the switch, off
    last = [p for m, p in b.api.sent if m == "send" and str(p["chat_id"]) == "2"][-1]
    assert "не разрешены" in last["text"] and last["markup"]["inline_keyboard"][0][0]["callback_data"] == "po:1"
    b.pc_ask(99, {"id": 99}, "2")
    assert "запрос не разрешён" in texts_to(b, 99)[-1] and texts_to(b, 2)[-1] == last["text"]
    b.handle({"callback_query": {"id": "q", "data": "po:1", "from": {"id": 2}, "message": {"chat": {"id": 2}, "message_id": 7}}})
    assert "вне смены разрешены" in texts_to(b, 2)[-1] and "112" in texts_to(b, 2)[-1] and PC.consent(b.pc_path(), "2")[0]
    b.handle(msg(99, "/mesto"))                                     # the manager sees Ivo with 🌙
    pick = [p for m, p in b.api.sent if m == "send" and "inline_keyboard" in str(p.get("markup"))][-1]
    assert pick["markup"]["inline_keyboard"][0][0] == {"text": "🌙 Ivo (TEST)", "callback_data": "pl:2"}
    staff(b, ("1", "2"))
    b.pc_ask(77, {"id": 77}, "2")                                   # the dispatcher — not outside the shift
    assert "только от управляющего" in texts_to(b, 77)[-1]
    b.handle({"callback_query": {"id": "q", "data": "pl:2", "from": {"id": 99}, "message": {"chat": {"id": 99}, "message_id": 5}}})
    assert texts_to(b, 2)[-1].startswith("🌙 Вне рабочего времени")
    b.handle(msg(2, "✖ Не сейчас"))
    assert "место не получено" in texts_to(b, 99)[-1] and "не отправил" not in texts_to(b, 99)[-1]
    assert not any(e["ev"] == "start" for e in W.read(b.wt_path()))  # not tied to work time
    b.handle({"callback_query": {"id": "q", "data": "po:0", "from": {"id": 2}, "message": {"chat": {"id": 2}, "message_id": 8}}})
    assert "вне смены выключены" in texts_to(b, 2)[-1] and not PC.consent(b.pc_path(), "2")[0]


def test_bot_quiet_stops_it(tmp_path, monkeypatch):
    b = bot(tmp_path)
    monkeypatch.setattr(b, "pc_quiet", lambda who: True)
    PC.set_consent(b.pc_path(), "2", True)
    n = len(texts_to(b, 2))
    b.pc_ask(99, {"id": 99}, "2")
    assert "тихие часы" in texts_to(b, 99)[-1] and len(texts_to(b, 2)) == n


def test_bot_switch_only_for_team(tmp_path):
    b = bot(tmp_path)
    b.handle({"callback_query": {"id": "q", "data": "po:1", "from": {"id": 555}, "message": {"chat": {"id": 555}, "message_id": 1}}})
    assert PC.consented(b.pc_path()) == set()


# ---------------------------------------------------------------- the page
@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    tg, pushes, quiet = [], [], set()
    monkeypatch.setattr(PP, "TG_SEND", lambda c, chat, text, markup, silent: tg.append(dict(chat=str(chat), text=text, silent=silent)) or "")
    monkeypatch.setattr(PP, "_push", lambda c, pid, kind: pushes.append((pid, kind)) or 1)
    monkeypatch.setattr(PP, "_quiet", lambda c, pid: pid in quiet)
    W.add(W.events_path(cfg), "wrk", "Anna (TEST)", "start", (NOW - datetime.timedelta(hours=1)).strftime(W.FMT))
    return dict(cfg=cfg, P=C.people(cfg), tg=tg, pushes=pushes, quiet=quiet, fp=PP.log_path(cfg))


def test_page_switch_and_ask(env):
    cfg, P = env["cfg"], env["P"]
    card = PP.worker_card(cfg, P["off"], NOW)
    assert 'id="pco"' in card and "not allowed" in card and 'data-co="1"' in card and "112" in card
    assert 'id="pco"' not in PP.worker_card(cfg, P["boss"], NOW)                    # the manager has no switch
    assert "data-pw=\"off\"" not in PP.boss_card(cfg, P["boss"], NOW)
    code, r = PP.handle(cfg, P["off"], "/m/place/consent", {"on": True}, NOW)
    assert r["ok"] and r["on"] and PC.consent(env["fp"], "off")[0]
    assert 'data-pw="off"' in PP.boss_card(cfg, P["boss"], NOW) and "🌙 Olga" in PP.boss_card(cfg, P["boss"], NOW)
    assert 'data-pw="off"' not in PP.boss_card(cfg, P["lead"], NOW)                 # a requester who is not the manager
    code, r = PP.handle(cfg, P["lead"], "/m/place/ask", {"who": "off"}, NOW)
    assert not r["ok"] and "by the manager only" in r["err"]
    env["quiet"].add("off")
    code, r = PP.handle(cfg, P["boss"], "/m/place/ask", {"who": "off", "urgent": True}, NOW)
    assert not r["ok"] and "quiet hours" in r["err"] and env["pushes"] == []          # urgent does not break through
    env["quiet"].clear()
    code, r = PP.handle(cfg, P["boss"], "/m/place/ask", {"who": "off"}, NOW)
    assert r["ok"] and env["pushes"] == [("off", "l")]
    o = PC.open_for(env["fp"], "off", NOW)
    assert o["off"] is True and "Outside working time" in PP.worker_card(cfg, P["off"], NOW)
    PP.handle(cfg, P["off"], "/m/place/ans", {"id": o["id"], "ans": "no"}, NOW)
    assert "place not received" in env["tg"][-1]["text"]
    assert "not received" in PP.boss_card(cfg, P["boss"], NOW) and "not now" not in PP.boss_card(cfg, P["boss"], NOW)
    assert "not now" in PP.worker_card(cfg, P["off"], NOW)                          # the person sees the truth
    assert PP.summary(cfg, NOW)["rows"][0]["st"] == "not_got"
    code, r = PP.handle(cfg, P["off"], "/m/place/consent", {"on": False}, NOW)
    assert not r["on"] and 'data-pw="off"' not in PP.boss_card(cfg, P["boss"], NOW)
    assert PP.quiet_of(cfg, "off") is False and PP.pid_of(cfg, "5001") == "tgw"
