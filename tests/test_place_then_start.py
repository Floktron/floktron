"""0.99.57 (TEST · FICTIONAL): a second location right after answering a place request outside the shift asks
«Start the shift?» instead of starting it; otherwise «▶ Start» works as before."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_place_check import bot, msg, texts_to  # noqa: E402  (sets the path)
import place_check as PC  # noqa: E402
import worktime as W  # noqa: E402

LOC = {"latitude": 56.9501, "longitude": 24.1001, "horizontal_accuracy": 7}


def ts(dt): return int(dt.timestamp())


def asked(b, chat):
    return [p for m, p in b.api.sent if m == "sendMessage" and str(p.get("chat_id")) == str(chat)]


def answer_off_shift(b, now):
    PC.set_consent(b.pc_path(), "2", True)
    b.pc_quiet = lambda who: False
    b.pc_ask(99, {"id": 99}, "2")
    b.handle(msg(2, location=LOC, date=ts(now), message_id=10))
    assert "Место отправлено" in texts_to(b, 2)[-1]


def starts(b): return [e for e in W.read(b.wt_path()) if e["ev"] == "start"]


def test_second_point_asks_and_yes_starts_with_the_point(tmp_path):
    b = bot(tmp_path); now = datetime.datetime.now()
    answer_off_shift(b, now)
    b.handle(msg(2, location=LOC, date=ts(now + datetime.timedelta(seconds=24)), message_id=11))
    q = asked(b, 2)[-1]
    assert "Начать смену" in q["text"] and q["reply_to_message_id"] == 11 and starts(b) == []
    assert q["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "wt:ok:start"
    b.handle({"callback_query": {"id": "q", "data": "wt:ok:start", "from": {"id": 2},
                                 "message": {"chat": {"id": 2}, "message_id": 12, "text": q["text"],
                                             "reply_to_message": {"date": ts(now + datetime.timedelta(seconds=24))}}}})
    s = starts(b)
    assert len(s) == 1 and s[0].get("lat") is not None


def test_no_starts_nothing(tmp_path):
    b = bot(tmp_path); now = datetime.datetime.now()
    answer_off_shift(b, now)
    b.handle(msg(2, location=LOC, date=ts(now), message_id=11))
    b.handle({"callback_query": {"id": "q", "data": "wt:no", "from": {"id": 2},
                                 "message": {"chat": {"id": 2}, "message_id": 12, "text": "?"}}})
    assert starts(b) == [] and b.pc_pend_loc(2) is None


def test_later_point_starts_as_before(tmp_path):
    b = bot(tmp_path); now = datetime.datetime.now()
    answer_off_shift(b, now)
    b.handle(msg(2, location=LOC, date=ts(now + datetime.timedelta(minutes=3)), message_id=11))
    assert len(starts(b)) == 1 and asked(b, 2) == []


def test_plain_start_unchanged(tmp_path):
    b = bot(tmp_path)
    b.handle(msg(2, location=LOC, date=ts(datetime.datetime.now()), message_id=11))
    assert len(starts(b)) == 1 and asked(b, 2) == []
