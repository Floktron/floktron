# -*- coding: utf-8 -*-
"""Work time (TEST · FICTIONAL): marks → shifts and hours, location check, no invented hours, manager fixes,
reminders, the bot's buttons, the dashboard block and the month table. No network."""
import datetime
import json
import os
import subprocess
import sys

import openpyxl
import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))

import dashboard as db  # noqa: E402
import telegram_bot as tb  # noqa: E402
import worktime as wt  # noqa: E402

SITE = {"name": "Site A (TEST)", "lat": 56.95, "lon": 24.10, "radius_m": 250}
CFG = {"company": {"language": "en"}, "worktime": {"enabled": True, "geo": True, "sites": [SITE], "people": {"1": "Anna (TEST)", "2": "Ivo (TEST)"},
                                                     "holidays": ["2026-11-18"]}}
T = datetime.datetime


def _lines(p):
    """The lines of a log as records see them: on disk they are encrypted (scripts/at_rest.py)."""
    import at_rest
    with open(p, encoding="utf-8") as f:
        return [at_rest.line_in(x.rstrip("\n")) for x in f if x.strip()]


def put(path, who, ev, ts, **x):
    wt.add(str(path), who, CFG["worktime"]["people"].get(who, who), ev, ts, **x)


def test_plain_day_with_pause(tmp_path):
    p = tmp_path / "w.jsonl"
    put(p, "1", "start", "2026-11-26 08:00")
    put(p, "1", "pause", "2026-11-26 12:00")
    put(p, "1", "back", "2026-11-26 12:30")
    put(p, "1", "end", "2026-11-26 17:30")
    r = wt.days(wt.read(str(p)), T(2026, 11, 27, 10))[0]
    assert (r["worked"], r["pause"], r["over"], r["state"]) == (540, 30, 60, "done")


def test_night_shift_is_one_shift_with_night_minutes(tmp_path):
    p = tmp_path / "w.jsonl"
    put(p, "2", "start", "2026-11-26 22:00")
    put(p, "2", "end", "2026-11-27 06:30")
    rows = wt.days(wt.read(str(p)), T(2026, 11, 27, 10))
    assert len(rows) == 1 and rows[0]["date"] == "2026-11-26"
    assert rows[0]["worked"] == 510 and rows[0]["night"] == 480


def test_no_end_mark_is_never_counted(tmp_path):
    p = tmp_path / "w.jsonl"
    put(p, "1", "start", "2026-11-25 08:00")
    put(p, "1", "start", "2026-11-26 08:00")       # forgot to end yesterday, started again
    put(p, "1", "end", "2026-11-26 16:00")
    rows = wt.days(wt.read(str(p)), T(2026, 11, 27, 10))
    assert rows[0]["state"] == "noend" and rows[0]["worked"] == 0 and ("noend", {}) in rows[0]["flags"]
    assert rows[1]["worked"] == 480


def test_open_today_counts_until_now_and_old_open_does_not(tmp_path):
    p = tmp_path / "w.jsonl"
    put(p, "1", "start", "2026-11-27 08:00")
    r = wt.days(wt.read(str(p)), T(2026, 11, 27, 10, 30))[0]
    assert r["state"] == "work" and r["worked"] == 150
    r = wt.days(wt.read(str(p)), T(2026, 11, 28, 9, 0))[0]     # 25 h later: no end mark
    assert r["state"] == "noend" and r["worked"] == 0


def test_manager_fix_sets_the_end_and_is_shown(tmp_path):
    p = tmp_path / "w.jsonl"
    put(p, "1", "start", "2026-11-25 08:00")
    wt.add(str(p), "1", "Anna (TEST)", "fix", "2026-11-26 09:00", by="manager", date="2026-11-25", end="16:30", why="forgot (TEST)")
    r = wt.days(wt.read(str(p)), T(2026, 11, 27))[0]
    assert r["state"] == "done" and r["worked"] == 510 and r["flags"][0][0] == "fix"
    lines = _lines(p)
    assert len(lines) == 2 and json.loads(lines[0])["ev"] == "start"   # append-only: the original mark is kept


def test_location_inside_and_far(tmp_path):
    p = str(tmp_path / "w.jsonl")
    now = T(2026, 11, 27, 8, 0)
    txt, st = wt.mark(CFG, p, "1", "Anna (TEST)", "start", now, {"latitude": 56.9501, "longitude": 24.1001}, "en")
    assert st == "work" and "Site A (TEST) ✓" in txt
    txt, _ = wt.mark(CFG, p, "2", "Ivo (TEST)", "start", now, {"latitude": 56.955, "longitude": 24.10}, "en")
    assert "555 m from Site A (TEST)" in txt
    flags = [f for r in wt.days(wt.read(p), now) for f in r["flags"]]
    assert ("far", {"dist": 555, "site": "Site A (TEST)"}) in flags
    rec = json.loads(_lines(p)[0])
    assert set(rec) <= {"ts", "who", "name", "ev", "by", "lat", "lon", "site", "dist", "inside", "acc"}   # nothing more is kept


def test_buttons_state_machine(tmp_path):
    p = str(tmp_path / "w.jsonl")
    t = T(2026, 11, 27, 8, 0)
    assert "The start of work is not marked" in wt.mark(CFG, p, "1", "A", "end", t)[0]
    wt.mark(CFG, p, "1", "A", "start", t)
    assert "Already at work since 08:00" in wt.mark(CFG, p, "1", "A", "start", t)[0]
    assert wt.mark(CFG, p, "1", "A", "pause", t.replace(hour=12))[1] == "pause"
    assert wt.mark(CFG, p, "1", "A", "pause", t.replace(hour=12, minute=30))[1] == "work"   # Pause twice = Back
    txt, st = wt.mark(CFG, p, "1", "A", "end", t.replace(hour=16, minute=30))
    assert st == "done" and "8 h 00 min" in txt
    assert wt.which_button("▶ Начал работу") == "start" and wt.which_button("⏹ Beidzu") == "end" and wt.which_button("hi") == ""


def test_reminder_once_per_day(tmp_path):
    p = str(tmp_path / "w.jsonl")
    put(p, "1", "start", "2026-11-27 08:00")
    assert wt.due_reminders(CFG, p, T(2026, 11, 27, 19, 0)) == []
    due = wt.due_reminders(CFG, p, T(2026, 11, 27, 20, 1))
    assert len(due) == 1 and due[0][0] == "1" and "Still at work" in due[0][1]
    assert wt.due_reminders(CFG, p, T(2026, 11, 27, 21, 0)) == []


def test_weekend_holiday_and_month_xlsx(tmp_path):
    p = tmp_path / "worktime.jsonl"
    put(p, "1", "start", "2026-11-18 08:00")     # holiday from config
    put(p, "1", "end", "2026-11-18 12:00")
    put(p, "1", "start", "2026-11-21 08:00")     # Saturday
    put(p, "1", "end", "2026-11-21 10:00")
    out = tmp_path / "m.xlsx"
    assert wt.month_xlsx(CFG, str(out), "2026-11", str(tmp_path), T(2026, 11, 27)) == 2
    ws = openpyxl.load_workbook(out)["Month"]
    assert [c.value for c in ws[2]][:6] == ["Anna (TEST)", 2, 6, 0, 0, 6]


def test_dashboard_block_and_attention(tmp_path):
    put(tmp_path / "worktime.jsonl", "1", "start", max(datetime.datetime.now().replace(hour=0, minute=1), datetime.datetime.now() - datetime.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"))   # today, at most an hour ago: passes at any time of day
    put(tmp_path / "worktime.jsonl", "2", "start", "2026-01-05 08:00")     # long ago, no end
    cfg = dict(CFG, company={"language": "ru", "name": "TEST · FICTIONAL"})
    D = db.collect(cfg, str(tmp_path))
    assert D["worktime"]["now"] == 1 and D["worktime"]["team"] == 2
    page = db.render(D)
    assert "Учёт рабочего времени" in page and "Anna (TEST)" in page and "сейчас на работе" in page


def test_dashboard_without_worktime_has_no_block(tmp_path):
    D = db.collect({}, str(tmp_path))
    assert D["worktime"] is None and "⏱" not in db.render(D)


class FakeApi:
    def __init__(self):
        self.sent = []

    def call(self, method, **p):
        self.sent.append((method, p))
        return {"message_id": len(self.sent)}


@pytest.fixture
def bot(tmp_path):
    flow = yaml.safe_load(open(os.path.join(ROOT, "config", "bot_flow.example.yaml"), encoding="utf-8"))
    api = FakeApi()
    cfg = {"manager_chat_ids": [999], "_worktime": CFG["worktime"], "_company": {"language": "ru"}}
    return tb.Bot(api, flow, cfg, tb.Store(data_dir=str(tmp_path))), api, tmp_path


def msg(chat, text="", **extra):
    m = {"chat": {"id": chat, "type": "private"}, "from": {"username": "tester"}, "text": text}
    m.update(extra)
    return {"update_id": 1, "message": m}


def test_bot_start_with_location_pause_end(bot):
    b, api, tmp = bot
    b.handle(msg(1, "/start"))
    kb = api.sent[-1][1]["reply_markup"]["keyboard"]
    assert kb[0][0]["request_location"] is True and kb[0][0]["text"] == "▶ Начал работу"
    b.handle(msg(1, "", location={"latitude": 56.9501, "longitude": 24.1001}))
    assert "Начало работы" in api.sent[-1][1]["text"] and "Site A (TEST) ✓" in api.sent[-1][1]["text"]
    b.handle(msg(1, "⏸ Пауза"))
    assert api.sent[-1][1]["reply_markup"]["keyboard"][1][0]["text"] == "▶ Продолжил"
    b.handle(msg(1, "⏹ Закончил"))
    assert "День закончен" in api.sent[-1][1]["text"]
    evs = [json.loads(x)["ev"] for x in _lines(tmp / "worktime.jsonl")]
    assert evs == ["start", "pause", "back", "end"]


def test_bot_ignores_forwarded_location_and_strangers(bot):
    b, api, tmp = bot
    b.handle(msg(1, "", location={"latitude": 1, "longitude": 1}, forward_date=1))
    assert "Пересланное место" in api.sent[-1][1]["text"]
    b.handle(msg(555, "▶ Начал работу"))          # not in the team → the client dialog, no mark
    assert not os.path.exists(tmp / "worktime.jsonl")


def test_bot_reminder_buttons_and_who(bot):
    b, api, tmp = bot
    b.handle(msg(1, "▶ Начал работу"))
    b.handle({"update_id": 3, "callback_query": {"id": "q", "data": "wt:end", "from": {},
                                                 "message": {"chat": {"id": 1}, "message_id": 7, "text": "⏰ Вы ещё на работе?"}}})
    assert any(m == "editMessageText" and "День закончен" in p["text"] for m, p in api.sent)
    b.handle(msg(999, "/who"))
    assert "Сейчас на работе никого" in api.sent[-1][1]["text"]


def test_invite_link_joins_the_team_once(tmp_path):
    flow = yaml.safe_load(open(os.path.join(ROOT, "config", "bot_flow.example.yaml"), encoding="utf-8"))
    api = FakeApi()
    w = {**CFG["worktime"], "invites": {"wt-k3x9q2": "Anna (TEST)"}}
    cfg = {"manager_chat_ids": [999], "_worktime": w, "_company": {"language": "ru"}}
    b = tb.Bot(api, flow, cfg, tb.Store(data_dir=str(tmp_path)))
    b.handle(msg(4242, "/start wt-wrong"))                 # an unknown code → the normal client dialog
    assert "4242" not in b.team and not os.path.exists(tmp_path / "worktime_people.json")
    b.handle(msg(4242, "/start wt-k3x9q2"))
    texts = [p.get("text", "") for m, p in api.sent if m == "sendMessage"]
    assert any("Anna (TEST)" in t and "подключился" in t for t in texts)          # the manager is told
    assert api.sent[-1][1]["reply_markup"]["keyboard"][0][0]["text"] == "▶ Начал работу"
    b.handle(msg(4242, "▶ Начал работу"))
    assert json.loads(_lines(tmp_path / "worktime.jsonl")[0])["name"] == "Anna (TEST)"
    n = len(api.sent)
    b.handle(msg(4242, "/start wt-k3x9q2"))                # the same link again: no second notice
    assert not any("подключился" in p.get("text", "") for m, p in api.sent[n:])
    b2 = tb.Bot(api, flow, cfg, tb.Store(data_dir=str(tmp_path)))   # after a restart the person is still in
    assert "4242" in b2.team
    assert any(x["name"] == "Anna (TEST)" for x in wt.collect({"worktime": w, "company": {"language": "ru"}}, str(tmp_path))["on"])


def test_cli_fix_and_month(tmp_path):
    cfgp = tmp_path / "config.yaml"
    yaml.safe_dump(CFG, open(cfgp, "w", encoding="utf-8"), allow_unicode=True)
    put(tmp_path / "worktime.jsonl", "1", "start", "2026-11-25 08:00")
    run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "worktime.py"), *a, "--config", str(cfgp),  # noqa: E731
                                     "--data", str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
    assert run("fix", "--who", "Anna (TEST)", "--date", "2026-11-25").returncode != 0      # a reason is required
    r = run("fix", "--who", "Anna (TEST)", "--date", "2026-11-25", "--end", "16:00", "--why", "forgot (TEST)")
    assert r.returncode == 0, r.stderr
    r = run("month", "--month", "2026-11")
    assert r.returncode == 0 and (tmp_path / "worktime_2026-11.xlsx").exists()


def test_mark_without_telegram_is_shown_with_its_channel(tmp_path):
    cfgp = tmp_path / "config.yaml"
    yaml.safe_dump(CFG, open(cfgp, "w", encoding="utf-8"), allow_unicode=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "worktime.py"), "mark", "--who", "Anna (TEST)", "--action", "start",
                        "--by", "dashboard", "--config", str(cfgp), "--data", str(tmp_path)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and "Work started" in r.stdout
    rows = wt.days(wt.read(str(tmp_path / "worktime.jsonl")))
    assert rows[0]["who"] == "1" and ("via", {"via": "dashboard"}) in rows[0]["flags"]


# ---------------------------------------------------------------- 0.47: the time of the tap, not the time of arrival
def test_late_mark_keeps_the_time_of_the_tap(tmp_path):
    """The computer was off: «Start» tapped at 07:45 arrives at 09:30 → the day starts at 07:45, flagged (TEST · FICTIONAL)."""
    p = str(tmp_path / "w.jsonl")
    now = T(2026, 11, 26, 9, 30)
    text, st = wt.mark(CFG, p, "1", "Anna (TEST)", "start", now=now, at=T(2026, 11, 26, 7, 45, 20))
    e = wt.read(p)[-1]
    assert (e["ts"], e["late"], e["got"], st) == ("2026-11-26 07:45", 104, "2026-11-26 09:30", "work")
    assert "07:45" in text and "🕓 07:45" in text
    wt.mark(CFG, p, "1", "Anna (TEST)", "end", now=T(2026, 11, 26, 16, 0), at=T(2026, 11, 26, 15, 59))   # on time → no flag
    r = wt.days(wt.read(p), T(2026, 11, 26, 17))[0]
    assert (r["start"], r["end"], r["worked"]) == ("07:45", "16:00", 495)
    assert [f for f in r["flags"] if f[0] == "late"] == [("late", {"ev": "start", "t": "07:45", "m": 104})]
    assert "arrived 104 min later" in wt.flag_text(r["flags"][-1], r, wt.texts("en"))
    assert "дошла на 104 мин позже" in wt.flag_text(r["flags"][-1], r, wt.texts("ru"))
    assert "pienāca 104 min vēlāk" in wt.flag_text(r["flags"][-1], r, wt.texts("lv"))


def test_tap_time_is_never_believed_blindly(tmp_path):
    p = str(tmp_path / "w.jsonl")
    now = T(2026, 11, 26, 12, 0)
    assert wt.tap_time([], "1", T(2026, 11, 26, 11, 59), now) == (now, 0)                       # on time
    assert wt.tap_time([], "1", T(2026, 11, 26, 12, 30), now) == (now, 0)                       # a clock ahead → not believed
    assert wt.tap_time([], "1", "07:45", now) == (now, 0) and wt.tap_time([], "1", None, now) == (now, 0)
    t, late = wt.tap_time([], "1", T(2026, 11, 24, 8, 0), now)                                  # two days old → arrival time, flagged
    assert t == now and late > 26 * 60
    put(p, "1", "start", "2026-11-26 08:00")
    put(p, "1", "pause", "2026-11-26 10:00")
    t, late = wt.tap_time(wt.read(p), "1", T(2026, 11, 26, 9, 0), now)                          # before the previous mark → never reorders the day
    assert t == now and late == 180
    assert wt.tap_time(wt.read(p), "1", T(2026, 11, 26, 10, 30), now) == (T(2026, 11, 26, 10, 30), 90)
    assert wt.tap_time(wt.read(p), "2", T(2026, 11, 26, 9, 0), now)[0] == T(2026, 11, 26, 9, 0)  # another person's marks do not matter


def test_bot_records_the_message_time(bot):
    """Telegram kept the taps while the computer was off; the bot starts later and reads them."""
    import time as _time
    b, api, tmp = bot
    tapped = datetime.datetime.now().replace(second=0, microsecond=0) - datetime.timedelta(minutes=95)
    b.handle(msg(1, "▶ Начал работу", date=int(_time.mktime(tapped.timetuple()))))
    e = json.loads(_lines(tmp / "worktime.jsonl")[-1])
    assert e["ts"] == tapped.strftime(wt.FMT) and 94 <= e["late"] <= 96 and e["got"] > e["ts"]
    assert "🕓 " + tapped.strftime("%H:%M") in api.sent[-1][1]["text"]
    b.handle(msg(1, "⏸ Пауза", date=int(_time.time())))                                           # a fresh tap → no flag
    e = json.loads(_lines(tmp / "worktime.jsonl")[-1])
    assert e["ev"] == "pause" and "late" not in e
    b.handle(msg(1, "▶ Продолжил"))                                                                # no date at all → now
    assert "late" not in json.loads(_lines(tmp / "worktime.jsonl")[-1])


def test_late_mark_is_shown_to_the_manager(tmp_path):
    p = tmp_path / "worktime.jsonl"
    cfg = {**CFG, "worktime": {**CFG["worktime"], "file": str(p)}}
    wt.mark(cfg, str(p), "1", "Anna (TEST)", "start", now=T(2026, 11, 26, 9, 30), at=T(2026, 11, 26, 7, 45))
    c = wt.collect(cfg, str(tmp_path), T(2026, 11, 26, 10, 0))
    assert any("arrived 105 min later" in f["text"] for f in c["flags"])


def test_plain_words_are_understood_but_never_too_much():
    """0.64.2: «закончил» in words is a mark (after a question); a sentence, a command, a long text is not."""
    assert wt.which_words("закончил") == "end" and wt.which_words("Закончил!") == "end" and wt.which_words("ЗАКОНЧИЛА 👍") == "end"
    assert wt.which_words("beidzu") == "end" and wt.which_words("Done.") == "end" and wt.which_words("всё") == "end"
    assert wt.which_words("начал") == "start" and wt.which_words("esmu darbā") == "start" and wt.which_words("пауза") == "pause"
    assert wt.which_words("продолжил") == "back" and wt.which_words("перерыв на обед") == "pause"
    for t in ("привет", "всё понял", "esmu mājās", "/end", "", "закончил плитку в ванной на втором этаже, завтра затирка"):
        assert wt.which_words(t) == "", t


def test_bot_words_ask_first_then_record_the_time_of_the_words(bot):
    """A worker's case (TEST): started, the computer slept, he wrote «закончил» → a question with ✅ / ✖, the day ends at
    the time of HIS message, not at the time of the answer; ✖ records nothing; a reply to a task stays a task."""
    b, api, tmp = bot
    started = T.now() - datetime.timedelta(hours=5)
    put(tmp / "worktime.jsonl", "1", "start", started.strftime(wt.FMT))
    words_at = T.now() - datetime.timedelta(minutes=30)
    b.handle(msg(1, "закончил", message_id=50, date=int(words_at.timestamp())))
    m, p = api.sent[-1]
    assert m == "sendMessage" and p["text"].startswith("Закончить день в " + words_at.strftime("%H:%M"))
    assert p["reply_to_message_id"] == 50 and p["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "wt:ok:end"
    assert [json.loads(x)["ev"] for x in _lines(tmp / "worktime.jsonl")] == ["start"]   # nothing yet
    q = {"chat": {"id": 1}, "message_id": 51, "text": p["text"], "reply_to_message": {"message_id": 50, "date": int(words_at.timestamp())}}
    b.handle({"update_id": 4, "callback_query": {"id": "q", "data": "wt:no", "from": {"id": 1}, "message": q}})
    assert any(m == "editMessageText" and "Ничего не отмечено" in p["text"] for m, p in api.sent)
    assert len(_lines(tmp / "worktime.jsonl")) == 1
    b.handle({"update_id": 5, "callback_query": {"id": "q2", "data": "wt:ok:end", "from": {"id": 1}, "message": q}})
    assert any(m == "editMessageText" and ("День закончен" in p["text"] or "закончена" in p["text"]) for m, p in api.sent)      # «Смена 27.12 закончена» after midnight
    last = json.loads(_lines(tmp / "worktime.jsonl")[-1])
    assert last["ev"] == "end" and last["ts"] == words_at.strftime(wt.FMT)
    n = len(api.sent)
    b.handle(msg(1, "закончил", reply_to_message={"message_id": 9, "text": "a task"}))
    assert not any("Закончить день" in p.get("text", "") for m, p in api.sent[n:])


def test_help_says_how_to_end_the_day(bot):
    b, api, tmp = bot
    b.handle(msg(1, "/help"))
    assert "«⏹ Закончил»" in api.sent[-1][1]["text"] and "словами" in api.sent[-1][1]["text"]


# ---------------------------------------------------------------- one person under two ids (bot and page): never counted twice
def test_overlapping_twin_is_flagged_and_not_counted(tmp_path):
    p = tmp_path / "worktime.jsonl"
    wt.add(str(p), "1", "Anna (TEST)", "start", "2026-11-26 08:00", by="bot")
    wt.add(str(p), "anna", "anna  (test)", "start", "2026-11-26 08:03", by="web")     # the page, before the link — same person
    wt.add(str(p), "1", "Anna (TEST)", "end", "2026-11-26 16:00", by="bot")
    wt.add(str(p), "2", "Ivo (TEST)", "start", "2026-11-26 08:01", by="bot")          # another person at the same time — counted
    wt.add(str(p), "2", "Ivo (TEST)", "end", "2026-11-26 16:01", by="bot")
    rows = wt.days(wt.read(str(p)), T(2026, 11, 26, 18))
    tw = [r for r in rows if r.get("twin_of")]
    assert len(tw) == 1 and tw[0]["who"] == "anna" and tw[0]["twin_of"] == "1" and tw[0]["worked"] == 0
    assert tw[0]["flags"][-1] == ("twin", {"t": "08:03", "t0": "08:00", "via": "web"})
    assert sum(r["worked"] for r in rows if not r.get("twin_of")) == 960
    cfg = dict(CFG, company={"language": "ru", "name": "TEST · FICTIONAL"})
    D = wt.collect(cfg, str(tmp_path), T(2026, 11, 26, 18))
    assert D["month"] == wt.hdec(960) and D["team"] == 2
    assert any("второй старт того же человека в 08:03" in f["text"] and f["lvl"] == "warn" for f in D["flags"])
    out = tmp_path / "m.xlsx"
    wt.month_xlsx(cfg, str(out), "2026-11", str(tmp_path), T(2026, 11, 30, 12))
    ws = openpyxl.load_workbook(out)["Month"]
    names = [r[0] for r in ws.iter_rows(min_row=2, values_only=True) if r[0]]
    assert len([n for n in names if "anna" in str(n).lower()]) == 1           # one line for Anna in the month totals


def test_end_fix_closes_the_open_last_shift_not_an_earlier_one(tmp_path):
    p = tmp_path / "w.jsonl"
    put(p, "1", "start", "2026-11-26 08:00")
    put(p, "1", "end", "2026-11-26 09:00")
    put(p, "1", "start", "2026-11-26 13:00")                      # the second shift of the day is left open
    wt.add(str(p), "1", "1", "fix", "2026-11-28 09:00", by="manager", date="2026-11-26", end="17:30", why="forgot (TEST)")
    rows = wt.days(wt.read(str(p)), T(2026, 11, 28, 10))
    assert [(r["start"], r["end"], r["state"], r["worked"]) for r in rows] == [("08:00", "09:00", "done", 60), ("13:00", "17:30", "done", 270)]
    assert {r["name"] for r in rows} == {"Anna (TEST)"}              # a fix given by an id does not rename the person
    put(p, "1", "end", "2026-11-26 18:00")                         # nothing open any more: the fix moves the last end, as before
    wt.add(str(p), "1", "1", "fix", "2026-11-28 09:05", by="manager", date="2026-11-26", end="16:00", why="left earlier (TEST)")
    rows = wt.days(wt.read(str(p)), T(2026, 11, 28, 10))
    assert [(r["start"], r["end"]) for r in rows] == [("08:00", "09:00"), ("13:00", "16:00")]


def test_a_fixed_twin_is_still_not_counted_and_no_longer_asks_for_attention(tmp_path):
    p = tmp_path / "worktime.jsonl"
    wt.add(str(p), "1", "Anna (TEST)", "start", "2026-11-26 08:00", by="bot")
    wt.add(str(p), "anna", "Anna (TEST)", "start", "2026-11-26 08:03", by="web")
    wt.add(str(p), "1", "Anna (TEST)", "end", "2026-11-26 16:00", by="bot")
    wt.add(str(p), "anna", "anna", "fix", "2026-11-27 09:00", by="manager", date="2026-11-26", end="16:00", why="same shift (TEST)")
    rows = wt.days(wt.read(str(p)), T(2026, 11, 27, 10))
    tw = [r for r in rows if r.get("twin_of")]
    assert len(tw) == 1 and tw[0]["worked"] == 0 and tw[0]["name"] == "Anna (TEST)"
    D = wt.collect(CFG, str(tmp_path), T(2026, 11, 27, 10))
    assert not [a for a in D["attention"] if "08:03" in a["text"]]
    assert any("08:03" in f["text"] and f["lvl"] == "idle" for f in D["flags"])


def test_page_id_linked_to_bot_is_the_same_person_even_with_another_name(tmp_path, monkeypatch):
    import channels as C
    monkeypatch.setattr(C, "enabled", lambda cfg: True)
    monkeypatch.setattr(C, "people", lambda cfg: {"dm": {"id": "dm", "worktime_who": "1"}, "2": {"id": "2", "worktime_who": "2"}})
    p = tmp_path / "w.jsonl"
    wt.add(str(p), "1", "Dima (TEST)", "start", "2026-11-26 10:37", by="bot")
    wt.add(str(p), "dm", "dm", "start", "2026-11-26 10:40", by="web")
    rows = wt.days(wt.read(str(p)), T(2026, 11, 26, 12), alias=wt.links({"channels": {"enabled": True}}))
    assert [r["who"] for r in rows if r.get("twin_of")] == ["dm"]
    assert len([r for r in wt.days(wt.read(str(p)), T(2026, 11, 26, 12)) if r.get("twin_of")]) == 0   # without the link — two people


def test_second_start_from_another_channel_goes_to_the_open_shift(tmp_path):
    p = str(tmp_path / "w.jsonl")
    wt.mark(CFG, p, "1", "Anna (TEST)", "start", now=T(2026, 11, 26, 8, 0), by="bot")
    text, st = wt.mark(CFG, p, "anna-page", "Anna (TEST)", "start", now=T(2026, 11, 26, 8, 3), by="web")
    assert "already on since 08:00" in text and st == "work"
    assert [e["who"] for e in wt.read(p)] == ["1"]                            # no second shift was written
    text, st = wt.mark(CFG, p, "anna-page", "Anna (TEST)", "end", now=T(2026, 11, 26, 16, 0), by="web")
    assert st == "done"
    r = wt.days(wt.read(p), T(2026, 11, 26, 18))
    assert len(r) == 1 and r[0]["who"] == "1" and r[0]["worked"] == 480


def test_work_time_off_in_team_means_no_buttons_in_the_bot(bot):
    """«Work time: no» in «👥 Team» and the bot must say the same: no Start / Pause / End, no mark, no reminder."""
    b, api, tmp = bot
    b.wt["worktime"]["off_file"] = "worktime_off.json"
    json.dump({"off": ["1"]}, open(os.path.join(str(tmp), "worktime_off.json"), "w"))
    b.handle(msg(1, "/start"))
    assert api.sent[-1][1]["reply_markup"] == {"remove_keyboard": True} and "Учёт времени" not in api.sent[-1][1]["text"]
    b.handle(msg(1, "▶ Начал работу"))                      # a press on the old keyboard, still on the person's screen
    assert "не ведётся" in api.sent[-1][1]["text"] and api.sent[-1][1]["reply_markup"] == {"remove_keyboard": True}
    b.handle(msg(1, location={"latitude": 56.95, "longitude": 24.1}))
    assert "не ведётся" in api.sent[-1][1]["text"]
    assert wt.read(b.wt_path()) == []                       # nothing was marked
    n = len(api.sent)
    b.handle({"update_id": 3, "callback_query": {"id": "q", "data": "wt:end", "from": {},
                                                 "message": {"chat": {"id": 1}, "message_id": 7, "text": "⏰"}}})
    assert not any(m == "editMessageText" for m, _ in api.sent[n:])
    b.handle(msg(2, "/start"))                              # everyone else keeps the buttons
    assert "keyboard" in api.sent[-1][1]["reply_markup"]
    b.handle(msg(2, "▶ Начал работу"))
    assert len(wt.read(b.wt_path())) == 1
    b.handle(msg(999, "/who"))                              # the manager still sees who is at work
    assert "tester" in api.sent[-1][1]["text"] or "Сейчас" in api.sent[-1][1]["text"]
    json.dump({"off": []}, open(os.path.join(str(tmp), "worktime_off.json"), "w"))   # switched back on — no restart
    b._wt_off_at = 0
    b.handle(msg(1, "/start"))
    assert "keyboard" in api.sent[-1][1]["reply_markup"]


def test_untracked_reads_the_team_page(tmp_path):
    import team
    cfg = {"_path": str(tmp_path / "config.yaml"), "telegram": {"data_dir": str(tmp_path)}, "worktime": {"enabled": True}}
    team.save(cfg, {"anna": {"name": "Anna TEST", "time": False, "worktime_who": "111"},
                    "boris": {"name": "Boris TEST", "time": True, "worktime_who": "222"},
                    "nochat": {"name": "Carl TEST", "time": False}})
    assert wt.untracked(cfg, os.path.join(os.path.dirname(team.path(cfg)), "worktime.jsonl")) == {"111"}


def test_the_manager_without_work_time_has_no_buttons_either(tmp_path):
    """0.99.6: the manager's card says «work time: no» — the bot must not show the manager Start / Pause / End."""
    base = {"_path": str(tmp_path / "config.yaml"), "telegram": {"data_dir": str(tmp_path), "manager_chat_ids": [999]},
            "worktime": {"enabled": True}}
    log = str(tmp_path / "worktime.jsonl")
    ch = lambda **boss: {"enabled": True, "people": {"boss": {"name": "Anna TEST", "manager": True, **boss},  # noqa: E731
                                                     "w1": {"name": "Boris TEST", "tg_chat": "555"}}}
    assert wt.untracked({**base, "channels": ch()}, log) == {"999"}                  # the only manager → the bot's manager chat
    assert wt.untracked({**base, "channels": ch(time=True)}, log) == set()           # the manager marks time → buttons stay
    assert wt.untracked({**base, "channels": ch(tg_chat="777")}, log) == {"777"}     # linked by hand → that chat
    assert wt.untracked(base, log) == set()                                          # no channels → nothing changes


# ---------------------------------------------------------------- 0.99.55: the day ends by the contract when the end mark is missing
def auto(tmp, day_end="17:30", **a):
    w = dict(CFG["worktime"], day_end=day_end, auto_end=dict({"enabled": True}, **a))
    return dict(CFG, worktime=w)


def test_auto_end_asks_after_the_contract_end_then_closes_at_the_contract_end(tmp_path):
    p = str(tmp_path / "worktime.jsonl")
    cfg = auto(tmp_path)
    put(p, "1", "start", "2026-12-03 08:00")
    assert wt.auto_end_due(cfg, p, T(2026, 12, 3, 18, 0)) == []                 # 30 min after 17:30 — not yet
    ask = wt.auto_end_due(cfg, p, T(2026, 12, 3, 18, 31))
    assert [(w_, k) for w_, _, k in ask] == [("1", "ask")] and "17:30" in ask[0][1]
    assert wt.auto_end_due(cfg, p, T(2026, 12, 3, 19, 0)) == []                 # asked once
    assert wt.due_reminders(cfg, p, T(2026, 12, 3, 20, 5)) == []                # no second «Still at work?» at 20:00
    done = wt.auto_end_due(cfg, p, T(2026, 12, 3, 23, 59))
    assert [k for _, _, k in done] == ["closed"] and "9 h 30 min" in done[0][1]
    r = wt.days(wt.read(p), T(2026, 12, 4, 9))[0]
    assert (r["end"], r["state"], r["worked"]) == ("17:30", "done", 570) and ("auto", {"t": "17:30"}) in r["flags"]
    last = json.loads(_lines(p)[-1])
    assert last["ev"] == "end" and last["by"] == "auto" and last["ts"] == "2026-12-03 17:30"   # a plain end mark
    assert wt.auto_end_due(cfg, p, T(2026, 12, 4, 9)) == []                    # never twice
    D = wt.collect(cfg, str(tmp_path), T(2026, 12, 4, 9))
    assert not D["attention"] and any("automatically at 17:30" in f["text"] and f["lvl"] == "idle" for f in D["flags"])


def test_auto_end_never_starts_a_day_and_respects_still_working(tmp_path):
    p = str(tmp_path / "w.jsonl")
    cfg = auto(tmp_path)
    assert wt.auto_end_due(cfg, p, T(2026, 12, 3, 23, 59)) == []                # no start — nothing is made up
    put(p, "1", "start", "2026-12-03 08:00")
    wt.auto_end_due(cfg, p, T(2026, 12, 3, 18, 31))
    assert wt.auto_keep(p, "1", T(2026, 12, 3, 18, 40))                          # «▶ Still working» (a night on duty)
    assert wt.auto_end_due(cfg, p, T(2026, 12, 4, 0, 30)) == []
    assert wt.days(wt.read(p), T(2026, 12, 4, 0, 30))[0]["state"] == "work"
    put(p, "2", "start", "2026-12-03 19:00")                                    # started after the contract end
    assert wt.auto_end_due(cfg, p, T(2026, 12, 4, 0, 30)) == []


def test_auto_end_closes_a_day_found_late_and_keeps_the_next_start(tmp_path):
    p = str(tmp_path / "w.jsonl")
    cfg = auto(tmp_path)
    put(p, "1", "start", "2026-12-03 08:00")
    put(p, "1", "start", "2026-12-04 07:55")                                    # the computer was off overnight
    out = wt.auto_end_due(cfg, p, T(2026, 12, 4, 8, 0))
    assert [k for _, _, k in out] == ["closed"]
    rows = wt.days(wt.read(p), T(2026, 12, 4, 8, 0))
    assert [(r["date"], r["end"], r["state"]) for r in rows] == [("2026-12-03", "17:30", "done"), ("2026-12-04", "", "work")]


def test_auto_end_only_for_people_with_a_contract_time_and_off_by_default(tmp_path):
    p = str(tmp_path / "w.jsonl")
    put(p, "1", "start", "2026-12-03 08:00")
    put(p, "2", "start", "2026-12-03 08:00")
    assert wt.auto_end_due(CFG, p, T(2026, 12, 4, 9)) == []                    # off by default
    cfg = auto(tmp_path, day_end="")
    cfg["worktime"]["day_ends"] = {"2": "16:30"}
    out = wt.auto_end_due(cfg, p, T(2026, 12, 4, 9))
    assert [w_ for w_, _, _ in out] == ["2"]
    rows = {r["who"]: r for r in wt.days(wt.read(p), T(2026, 12, 4, 9))}
    assert rows["1"]["state"] == "noend" and rows["1"]["worked"] == 0 and rows["2"]["end"] == "16:30"
    (tmp_path / "day.json").write_text(json.dumps({"1": "17:00", "2": ""}), encoding="utf-8")
    cfg["worktime"]["day_file"] = "day.json"
    assert wt.day_ends(cfg, p) == {"1": "17:00"}


def test_auto_end_can_close_soon_after_the_contract_end(tmp_path):
    p = str(tmp_path / "w.jsonl")
    put(p, "1", "start", "2026-12-06 08:58")
    cfg = auto(tmp_path, day_end="09:00", ask_after_min=15, close_after_min=120)
    assert wt.auto_end_due(cfg, p, T(2026, 12, 6, 9, 10)) == []
    assert [k for _, _, k in wt.auto_end_due(cfg, p, T(2026, 12, 6, 9, 16))] == ["ask"]
    assert wt.auto_end_due(cfg, p, T(2026, 12, 6, 10, 59)) == []
    assert [k for _, _, k in wt.auto_end_due(cfg, p, T(2026, 12, 6, 11, 0))] == ["closed"]
    rows = wt.days(wt.read(p), T(2026, 12, 6, 11, 1))
    assert rows[0]["end"] == "09:00" and rows[0]["worked"] == 2
    assert wt.auto_cfg({"worktime": {"auto_end": {"ask_after_min": 60, "close_after_min": 10}}})["close_after_min"] == 60
    assert wt.auto_cfg({"worktime": {"auto_end": {}}})["close_after_min"] is None


def test_team_contract_end_only_counts_with_work_time_on(tmp_path, monkeypatch):
    import types
    fake = types.SimpleNamespace(
        load=lambda cfg: {"a": {"time": True, "day_end": "17:00", "worktime_who": "1"},
                          "b": {"time": False, "day_end": "16:30", "worktime_who": "2"},
                          "c": {"day_end": "16:00", "worktime_who": "3"}},
        chat_of=lambda cfg, u: "")
    monkeypatch.setitem(sys.modules, "team", fake)
    p = str(tmp_path / "w.jsonl")
    assert wt.day_ends(auto(tmp_path, day_end=""), p) == {"1": "17:00"}


def test_bot_still_working_keeps_the_shift_open(tmp_path):
    p = str(tmp_path / "w.jsonl")
    put(p, "1", "start", "2026-12-03 08:00")
    assert wt.auto_buttons("ru", "closed") == [[{"text": "👍 Верно", "callback_data": "wt:auto:ok"}]]
    assert wt.auto_buttons("en", "ask")[0][1]["callback_data"] == "wt:keep"
    assert "Ваш день 03.12 закрыт автоматически в 17:30" in wt.texts("ru")["auto_closed"].format(d="03.12", e="17:30", h="9 ч")


def test_bot_sends_the_auto_end_and_keeps_a_shift_on_still_working(tmp_path, monkeypatch):
    flow = yaml.safe_load(open(os.path.join(ROOT, "config", "bot_flow.example.yaml"), encoding="utf-8"))
    api = FakeApi()
    w = dict(CFG["worktime"], day_end="17:30", auto_end={"enabled": True})
    b = tb.Bot(api, flow, {"manager_chat_ids": [999], "_worktime": w, "_company": {"language": "ru"}}, tb.Store(data_dir=str(tmp_path)))
    p = str(tmp_path / "worktime.jsonl")
    put(p, "1", "start", "2026-12-03 08:00")
    put(p, "2", "start", "2026-12-03 08:00")
    clock = {"now": T(2026, 12, 3, 18, 40)}
    real = wt.auto_end_due
    monkeypatch.setattr(wt, "auto_end_due", lambda cfg, path, now=None: real(cfg, path, clock["now"]))
    b.wt_due()
    asks = [p_ for m, p_ in api.sent if m == "sendMessage" and "По договору день до 17:30" in p_["text"]]
    assert sorted(str(x["chat_id"]) for x in asks) == ["1", "2"]
    b.handle({"update_id": 3, "callback_query": {"id": "q", "data": "wt:keep", "from": {},
                                                 "message": {"chat": {"id": 1}, "message_id": 7, "text": asks[0]["text"]}}})
    clock["now"] = T(2026, 12, 4, 0, 5)
    b.wt_due()
    closed = [p_ for m, p_ in api.sent if m == "sendMessage" and "закрыт автоматически" in p_["text"]]
    assert [str(x["chat_id"]) for x in closed] == ["2"] and closed[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "wt:auto:ok"


def test_a_person_who_left_the_team_waits_for_nothing(tmp_path):
    """0.99.57: an open shift of a person no longer in the team is shown with a plain label, not in «Needs attention»."""
    p = tmp_path / "worktime.jsonl"
    wt.add(str(p), "9", "Gone (TEST)", "start", "2026-11-26 08:00", by="bot")       # not in worktime.people any more
    put(p, "1", "start", "2026-11-26 08:00")
    D = wt.collect(CFG, str(tmp_path), T(2026, 11, 27, 9))
    g = [f for f in D["flags"] if f["name"] == "Gone (TEST)"]
    a = [f for f in D["flags"] if f["name"] == "Anna (TEST)"]
    assert g and all(f["lvl"] == "idle" and "no longer in the team" in f["text"] for f in g)
    assert a and any(f["lvl"] == "warn" for f in a)
    assert not any("Gone (TEST)" in x["text"] for x in D["attention"]) and any("Anna (TEST)" in x["text"] for x in D["attention"])


def test_1126_who_is_at_work_is_one_line_per_person_with_the_hours_added(tmp_path):
    """1.1.26: two shifts the same day are one line — the hours add up, the open shift is what the line shows; a day of
    closed shifts reads «first start – last end». The log itself is not changed."""
    p = wt.events_path(CFG, str(tmp_path))
    put(p, "1", "start", "2026-11-26 08:00")
    put(p, "1", "end", "2026-11-26 12:00")
    put(p, "1", "start", "2026-11-26 13:00")
    put(p, "2", "start", "2026-11-26 07:00")
    put(p, "2", "end", "2026-11-26 09:00")
    put(p, "2", "start", "2026-11-26 10:00")
    put(p, "2", "end", "2026-11-26 11:30")
    before = _lines(p)
    D = wt.collect(CFG, str(tmp_path), T(2026, 11, 26, 14))
    anna = [x for x in D["on"] if x["name"] == "Anna (TEST)"]
    ivo = [x for x in D["on"] if x["name"] == "Ivo (TEST)"]
    assert len(anna) == 1 and anna[0]["state"] == "work" and anna[0]["m"] == 240 + 60
    assert len(ivo) == 1 and ivo[0]["state"] == "done" and ivo[0]["m"] == 120 + 90 and "07:00" in ivo[0]["when"] and "11:30" in ivo[0]["when"]
    assert D["now"] == 1 and _lines(p) == before and not {"who", "start", "end"} & set(anna[0])
