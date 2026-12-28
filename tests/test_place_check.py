# -*- coding: utf-8 -*-
"""«📍 Confirm place» (TEST · FICTIONAL): one point only on the worker's tap, only on shift, «not confirmed»,
repeat limit, cleaning after keep_days, the bot's flow. No network."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))

import place_check as pc  # noqa: E402
import telegram_bot as tb  # noqa: E402
import worktime as wt  # noqa: E402

T = datetime.datetime
SITE = {"name": "Site A (TEST)", "lat": 56.95, "lon": 24.10, "radius_m": 250}
W = {"enabled": True, "geo": True, "sites": [SITE], "people": {"1": "Anna (TEST)", "2": "Ivo (TEST)"},
     "place_check": {"enabled": True, "requesters": ["77"]}}
C = pc.cfg(W)


def test_off_by_default():
    assert pc.cfg({})["enabled"] is False
    ok, why, _ = pc.can_ask(pc.cfg({}), "/nonexistent", "1", True, True)
    assert not ok and why == "off"


def test_only_on_shift_and_allowed(tmp_path):
    p = str(tmp_path / pc.FILE)
    assert pc.can_ask(C, p, "1", False, True)[1] == "not_on_shift"
    assert pc.can_ask(C, p, "1", True, False)[1] == "not_allowed"
    assert pc.can_ask(C, p, "1", True, True)[0]


def test_sent_on_site_and_off_site(tmp_path):
    p = str(tmp_path / pc.FILE)
    now = T(2026, 12, 1, 10, 0)
    r = pc.ask(p, "99", "Boss (TEST)", "1", "Anna (TEST)", now)
    assert pc.open_for(p, "1", now + datetime.timedelta(minutes=5))["id"] == r["id"]
    rec = pc.answer(p, r["id"], {"latitude": 56.9501, "longitude": 24.1001, "horizontal_accuracy": 8}, W, now)
    assert rec["status"] == "sent" and rec["inside"] and rec["acc"] == 8
    txt = pc.result_text(rec, "ru")
    assert "на объекте" in txt and "±8 м" in txt and "openstreetmap" in txt
    assert pc.open_for(p, "1", now) is None
    r2 = pc.ask(p, "99", "Boss (TEST)", "2", "Ivo (TEST)", now)
    rec2 = pc.answer(p, r2["id"], {"latitude": 56.96, "longitude": 24.10, "horizontal_accuracy": 300}, W, now)
    t2 = pc.result_text(rec2, "ru")
    assert not rec2["inside"] and "вне объекта" in t2 and "км" in t2 and "приблизительно" in t2


def test_point_rounded_to_5_digits(tmp_path):
    p = str(tmp_path / pc.FILE)
    r = pc.ask(p, "99", "B", "1", "A")
    rec = pc.answer(p, r["id"], {"latitude": 56.123456789, "longitude": 24.987654321}, {})
    assert rec["lat"] == 56.12346 and rec["lon"] == 24.98765 and "site" not in rec
    assert "не передана" in pc.result_text(rec, "ru")


def test_decline_and_timeout_are_not_confirmed(tmp_path):
    p = str(tmp_path / pc.FILE)
    now = T(2026, 12, 1, 10, 0)
    a = pc.ask(p, "99", "B", "1", "Anna (TEST)", now)
    d = pc.decline(p, a["id"], now)
    assert d["status"] == "declined" and "не подтверждено" in pc.result_text(d, "ru")
    b = pc.ask(p, "99", "B", "2", "Ivo (TEST)", now)
    assert pc.expire(p, now + datetime.timedelta(minutes=10), 15) == []
    gone = pc.expire(p, now + datetime.timedelta(minutes=16), 15)
    assert [g["id"] for g in gone] == [b["id"]] and pc.requests(p)[b["id"]]["status"] == "timeout"
    assert "15 мин" in pc.result_text(gone[0], "ru", 15)
    # a late location after the timeout answers nothing
    assert pc.open_for(p, "2", now + datetime.timedelta(minutes=17), 15) is None


def test_repeat_limit_and_open(tmp_path):
    p = str(tmp_path / pc.FILE)
    now = T(2026, 12, 1, 10, 0)
    pc.ask(p, "99", "B", "1", "A", now)
    assert pc.can_ask(C, p, "1", True, True, now + datetime.timedelta(minutes=5))[1] == "already_open"
    pc.expire(p, now + datetime.timedelta(minutes=16), 15)
    ok, why, v = pc.can_ask(C, p, "1", True, True, now + datetime.timedelta(minutes=20))
    assert why == "too_soon" and v["r"] == 10
    assert pc.can_ask(C, p, "1", True, True, now + datetime.timedelta(minutes=31))[0]


def test_purge_after_keep_days(tmp_path):
    p = str(tmp_path / pc.FILE)
    old = pc.ask(p, "99", "B", "1", "A", T(2026, 9, 1, 9, 0))
    pc.decline(p, old["id"], T(2026, 9, 1, 9, 1))
    new = pc.ask(p, "99", "B", "1", "A", T(2026, 11, 30, 9, 0))
    assert pc.purge(p, T(2026, 12, 1, 9, 0), 60) == 1
    assert list(pc.requests(p)) == [new["id"]]
    assert all(r["id"] != old["id"] for r in pc.load(p))


def test_mine_log(tmp_path):
    p = str(tmp_path / pc.FILE)
    assert "не было" in pc.mine(p, "1", "ru")
    r = pc.ask(p, "99", "Boss (TEST)", "1", "A", T(2026, 12, 1, 10, 0))
    pc.decline(p, r["id"])
    m = pc.mine(p, "1", "ru")
    assert "Boss (TEST)" in m and "не сейчас" in m and "60 дней" in m


def test_ask_keyboard_one_point():
    kb = pc.ask_keyboard("ru")
    assert kb["keyboard"][0][0]["request_location"] is True and pc.is_no(kb["keyboard"][1][0]["text"])


# ---- the bot (fake API, TEST · FICTIONAL)
class FakeApi:
    def __init__(self):
        self.sent = []

    def call(self, method, **p):
        self.sent.append((method, p))
        return {"message_id": len(self.sent)}


def bot(tmp_path):
    import yaml
    flow = yaml.safe_load(open(os.path.join(ROOT, "config", "bot_flow.example.yaml"), encoding="utf-8"))
    cfg = {"manager_chat_ids": [99], "_worktime": dict(W), "_company": {"language": "ru"}}
    b = tb.Bot(FakeApi(), flow, cfg, tb.Store(data_dir=str(tmp_path)))
    b.send = lambda chat, text, **k: b.api.sent.append(("send", {"chat_id": chat, "text": text, **k}))
    b.later = lambda method, **p: None
    b.store_dir = str(tmp_path)
    return b


def staff(b, lead_of=("1",)):
    """The page people of the bot: 77 is a crew leader, `lead_of` report to them."""
    P = {"lead": {"name": "Lead (TEST)", "tg_chat": "77"}}
    P.update({f"p{c}": {"name": f"P{c} (TEST)", "worktime_who": c, "reports_to": "lead" if c in lead_of else "boss"} for c in ("1", "2")})
    b.wt_full = lambda: {"channels": {"enabled": True, "people": P}, "telegram": {"data_dir": b.store_dir}, "worktime": b.wt["worktime"], "company": b.wt["company"]}


def msg(chat, text="", **x):
    return {"message": {"chat": {"id": chat, "type": "private"}, "from": {"id": chat, "first_name": "T"}, "text": text,
                        "date": 0, **x}}


def texts_to(b, chat):
    return [p["text"] for m, p in b.api.sent if m == "send" and str(p["chat_id"]) == str(chat)]


def test_bot_flow(tmp_path):
    b = bot(tmp_path)
    assert "77" in b.team                                           # the dispatcher may talk to the bot
    b.handle(msg(99, "/mesto"))
    assert "никого нет" in texts_to(b, 99)[-1]                      # nobody on shift → nobody to ask
    wt.add(b.wt_path(), "1", "Anna (TEST)", "start", datetime.datetime.now().strftime(wt.FMT))
    b.handle(msg(99, "/mesto"))
    pick = [p for m, p in b.api.sent if m == "send" and "inline_keyboard" in str(p.get("markup"))][-1]
    assert pick["markup"]["inline_keyboard"][0][0]["callback_data"] == "pl:1"
    b.handle({"callback_query": {"id": "q", "data": "pl:1", "from": {"id": 99},
                                 "message": {"chat": {"id": 99}, "message_id": 5}}})
    assert "Запрос отправлен" in texts_to(b, 99)[-1] and "подтвердить место" in texts_to(b, 1)[-1]
    # a live location is refused, a forwarded one too
    b.handle(msg(1, location={"latitude": 56.95, "longitude": 24.1, "live_period": 900}))
    assert "Трансляция" in texts_to(b, 1)[-1]
    b.handle(msg(1, location={"latitude": 56.9501, "longitude": 24.1001, "horizontal_accuracy": 6}))
    assert "Место отправлено" in texts_to(b, 1)[-1]
    assert "на объекте" in texts_to(b, 99)[-1] and "±6 м" in texts_to(b, 99)[-1]
    # the location answered the request — it did NOT become a second «start»
    assert sum(1 for e in wt.read(b.wt_path()) if e["ev"] == "start") == 1
    # a worker cannot ask
    b.handle(msg(1, "/mesto"))
    assert "Boss" in texts_to(b, 1)[-1] or "отправлено" in texts_to(b, 1)[-1]
    # Ivo is not on shift → refused, nothing sent to him
    b.pc_ask(99, {"id": 99}, "2")
    assert "не на смене" in texts_to(b, 99)[-1] and texts_to(b, 2) == []


def test_bot_requester_only_direct_people(tmp_path):
    b = bot(tmp_path)
    now = datetime.datetime.now().strftime(wt.FMT)
    wt.add(b.wt_path(), "1", "Anna (TEST)", "start", now)
    wt.add(b.wt_path(), "2", "Ivo (TEST)", "start", now)
    b.pc_ask(77, {"id": 77}, "1")                                   # no page person behind the chat → no right at all
    assert texts_to(b, 1) == []
    staff(b)
    b.handle(msg(77, "/mesto"))
    pick = [p for m, p in b.api.sent if m == "send" and "inline_keyboard" in str(p.get("markup"))][-1]
    assert [r[0]["callback_data"] for r in pick["markup"]["inline_keyboard"]] == ["pl:1"]
    b.handle({"callback_query": {"id": "q", "data": "pl:2", "from": {"id": 77}, "message": {"chat": {"id": 77}, "message_id": 5}}})
    assert texts_to(b, 2) == [] and "Ivo" not in texts_to(b, 77)[-1]  # a forged button: refused, nothing about the shift
    b.pc_ask(77, {"id": 77}, "1")
    assert texts_to(b, 1)


def test_bot_not_now(tmp_path):
    b = bot(tmp_path)
    staff(b)
    wt.add(b.wt_path(), "1", "Anna (TEST)", "start", datetime.datetime.now().strftime(wt.FMT))
    b.pc_ask(77, {"id": 77}, "1")                                   # the dispatcher asks
    b.handle(msg(1, "✖ Не сейчас"))
    assert "не отправлено" in texts_to(b, 1)[-1] and "не подтверждено" in texts_to(b, 77)[-1]
