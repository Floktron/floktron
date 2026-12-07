"""0.99.82 — only today's audio summary stays in the Telegram chat; a week starts on Monday. TEST · FICTIONAL."""
import datetime
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
import channels_web as CW  # noqa: E402
import telegram_bot as tb  # noqa: E402


class FakeApi:
    def __init__(self, fail_delete=()):
        self.calls, self.n, self.fail = [], 100, set(fail_delete)

    def upload(self, method, field, path, **p):
        self.n += 1
        self.calls.append(("upload", p["chat_id"], self.n))
        return {"message_id": self.n}

    def call(self, method, **p):
        self.calls.append((method, p["chat_id"], p["message_id"]))
        if p["message_id"] in self.fail:
            raise tb.BotError("deleteMessage: Bad Request: message can't be deleted")
        return True


def bot(tmp, managers=("999",), api=None):
    d = tmp / "audio"
    d.mkdir(exist_ok=True)
    b = tb.Bot.__new__(tb.Bot)
    b.cfg = {"voice": {"pulse_dir": str(d), "pulse_caption": "TEST summary"}}
    b.config_path = str(tmp / "cfg.yaml")
    b.managers = list(managers)
    b.api = api or FakeApi()
    b.store = types.SimpleNamespace(state={}, state_path=str(tmp / "s.json"), saved=0)
    b.store.save_state = lambda: setattr(b.store, "saved", b.store.saved + 1)
    b.send = lambda chat, text, **k: None
    return b, d


def today_files(d):
    day = datetime.date.today().isoformat()
    (d / f"pulse_{day}.txt").write_text("TEST · FICTIONAL", encoding="utf-8")
    (d / f"pulse_{day}.m4a").write_bytes(b"\x00" * 10)


def test_old_summary_is_deleted_after_the_new_one_is_sent(tmp_path):
    b, d = bot(tmp_path)
    today_files(d)
    b.send_pulse()
    assert b.api.calls == [("upload", 999, 101)]
    b.send_pulse(force=True, only=999)                 # /pulse again (or the next morning)
    assert b.api.calls[1:] == [("upload", 999, 102), ("deleteMessage", 999, 101)]
    assert b.store.state["pulse_msgs"] == {"999": [102]}


def test_a_message_too_old_to_delete_does_not_stop_the_bot(tmp_path):
    b, d = bot(tmp_path, managers=("999", "555"), api=FakeApi(fail_delete={101}))
    today_files(d)
    b.send_pulse()
    b.store.state["pulse_sent"] = ""
    b.send_pulse()
    assert ("deleteMessage", 999, 101) in b.api.calls and ("deleteMessage", 555, 102) in b.api.calls
    assert b.store.state["pulse_msgs"] == {"999": [103], "555": [104]}


def test_failed_upload_keeps_the_previous_summary(tmp_path):
    b, d = bot(tmp_path)
    today_files(d)
    b.send_pulse()

    def boom(*a, **k):
        raise tb.BotError("sendAudio: timeout")
    b.api.upload = boom
    b.send_pulse(force=True, only=999)
    assert not [c for c in b.api.calls if c[0] == "deleteMessage"]
    assert b.store.state["pulse_msgs"] == {"999": [101]}


def test_new_week_erases_audio_of_earlier_weeks_only(tmp_path):
    b, d = bot(tmp_path)
    for day in ("2026-12-06", "2026-12-01", "2026-12-07", "2026-12-08", "2026-12-09"):
        (d / f"pulse_{day}.m4a").write_bytes(b"x")
        (d / f"pulse_{day}.txt").write_text("t", encoding="utf-8")
    (d / "pulse_2026-11-30.mp3").write_bytes(b"x")
    (d / "voice_note.m4a").write_bytes(b"x")
    gone = b.pulse_tidy(today=datetime.date(2026, 12, 9))          # Wednesday; Monday = 07.12
    assert sorted(gone) == ["pulse_2026-11-30.mp3", "pulse_2026-12-01.m4a", "pulse_2026-12-06.m4a"]
    left = os.listdir(d)
    assert {"pulse_2026-12-07.m4a", "pulse_2026-12-09.m4a", "voice_note.m4a", "pulse_2026-12-06.txt"} <= set(left)
    assert b.pulse_tidy(today=datetime.date(2026, 12, 14)) == ["pulse_2026-12-07.m4a", "pulse_2026-12-08.m4a", "pulse_2026-12-09.m4a"]


def test_scheduled_send_tidies_but_pulse_command_does_not(tmp_path):
    b, d = bot(tmp_path)
    today_files(d)
    old = d / "pulse_2020-01-06.m4a"
    old.write_bytes(b"x")
    b.send_pulse(force=True, only=999)
    assert old.exists()
    b.send_pulse()
    assert not old.exists()


def test_the_page_shows_this_week_only(tmp_path):
    d = tmp_path / "audio"
    d.mkdir()
    for day in ("2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"):
        (d / f"pulse_{day}.m4a").write_bytes(b"\x00" * 64)
    cfg = {"telegram": {"voice": {"pulse_dir": str(d)}}}

    def days(t):
        return [x["day"].isoformat() for x in CW.audio_list(cfg, today=t)]
    assert days(datetime.date(2026, 12, 7)) == ["2026-12-07"]                              # Monday: a new week
    assert days(datetime.date(2026, 12, 9)) == ["2026-12-09", "2026-12-08", "2026-12-07"]
    assert days(datetime.date(2026, 12, 6)) == ["2026-12-06", "2026-12-05"]                # Sunday: still last week
    assert days(datetime.date(2026, 12, 14)) == []


def test_the_page_never_plays_the_next_summary_by_itself():
    js = CW.AUDIO_JS
    assert js.count("'ended'") == 1 and "a.addEventListener('ended',function(){try{localStorage.removeItem(P+f())}catch(e){}});" in js
    assert "nexttrack" not in js and "autoplay" not in js
