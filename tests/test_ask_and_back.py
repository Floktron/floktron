"""«Still at work?» is a question at the working time, not a message that hangs on; «← Back» only inside something."""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import channels as C  # noqa: E402
import channels_web as W  # noqa: E402
import week as WK  # noqa: E402
import worktime as T  # noqa: E402

ASK = "⏰ Ты ещё на работе? Начало 08:00, уже 9 ч 00 мин."


def make(tmp_path):
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "ru"}, "telegram": {"data_dir": str(tmp_path / "data")},
           "worktime": {"enabled": True, "week": True, "file": str(tmp_path / "data" / "worktime.jsonl")},
           "channels": {"enabled": True, "people": {"b": dict(name="Анна TEST", channel="web", manager=True, time=True),
                                                    "w": dict(name="Петерис TEST", channel="web", reports_to="b", time=True)},
                        "web": {"port": 0, "passkey": {"required": False}}}}
    os.makedirs(tmp_path / "data", exist_ok=True)
    return cfg


def shift(cfg, days_ago=0, h=2):
    p = T.events_path(cfg)
    at = datetime.datetime.now() - datetime.timedelta(days=days_ago)
    at = max(at - datetime.timedelta(hours=h), at.replace(hour=0, minute=0)) if not days_ago else at.replace(hour=8, minute=0)
    T.add(p, "b", "Анна TEST", "start", at.strftime(T.FMT), by="web")
    return p, at


def ask(cfg, p, at):
    T._write_json(p + ".remind.json", {f"b:{at:%Y-%m-%d}": at.strftime(T.FMT)})
    assert T.remind_page(cfg, "b", ASK) is True


def test_every_language_is_recognised():
    for L in T.TEXT.values():
        assert T.is_ask(L["remind"].format(t="08:00", h="9 h")) and T.is_ask(L["auto_ask"].format(e="17:00", t="08:00", h="9 h"))
        assert not T.is_ask(L["auto_closed"].format(d="24.12", e="17:00", h="9 h"))
    assert not T.is_ask("") and not T.is_ask(None)


def test_open_question_stands_at_the_time_with_two_answers(tmp_path):
    cfg = make(tmp_path)
    p, at = shift(cfg)
    u = C.people(cfg)["b"]
    s0 = W.page_sig(cfg, u)
    assert W.time_ask(cfg, u) == ""
    ask(cfg, p, at)
    h = W.page(cfg, u)
    assert ASK not in h and 'data-t="keep"' in h and "Ты ещё на работе?" in h and W.my_feed(cfg, u) == []
    assert W.page_sig(cfg, u) != s0
    assert W.time_mark(cfg, u, "keep", None) == T.TEXT["ru"]["keep"]
    assert W.time_ask(cfg, u) == "" and T.state_of(T.read(p), "b", datetime.datetime.now())[0] == "work"


def test_question_goes_away_with_the_end(tmp_path):
    cfg = make(tmp_path)
    p, at = shift(cfg)
    ask(cfg, p, at)
    u = C.people(cfg)["b"]
    assert W.time_ask(cfg, u)
    W.time_mark(cfg, u, "end", None)
    assert W.time_ask(cfg, u) == "" and ASK not in W.page(cfg, u)


def test_yesterdays_question_does_not_hang_while_a_new_day_runs(tmp_path):
    cfg = make(tmp_path)
    p, at = shift(cfg, days_ago=1)
    ask(cfg, p, at)
    shift(cfg)
    u = C.people(cfg)["b"]
    h = W.page(cfg, u)
    assert ASK not in h and 'data-t="keep"' not in h


def test_week_line_goes_when_nothing_waits(tmp_path, monkeypatch):
    cfg = make(tmp_path)
    WK.tell(cfg, "b", "sub")
    u = C.people(cfg)["b"]
    monkeypatch.setattr(WK, "counts", lambda *a: dict(sub=1, pay=0))
    assert len(W.my_feed(cfg, u)) == 1
    monkeypatch.setattr(WK, "counts", lambda *a: dict(sub=0, pay=0))
    assert W.my_feed(cfg, u) == []
    WK.tell(cfg, "b", "appr")
    assert len(W.my_feed(cfg, u)) == 1


def test_back_script_knows_the_bar():
    js = getattr(W, "NAZAD_JS", "") or W.BACKBTN_JS
    assert "nav.fkn a" in js and "S.length<2&&B.indexOf(location.pathname)>=0" in js


def test_previous_and_next_week_are_two_big_keys(tmp_path):
    cfg = make(tmp_path)
    u = C.people(cfg)["b"]
    d = datetime.date(2026, 12, 21)
    for h, path in ((WK.page_me(cfg, u, d), "/m/week"), (WK.page_team(cfg, u, d), "/m/week/team")):
        assert f'<div class="wnav"><a href="{path}?w=2026-12-14">← Прошлая неделя</a><a href="{path}?w=2026-12-28">Следующая неделя →</a></div>' in h
    assert "min-height:56px" in WK.CSS
