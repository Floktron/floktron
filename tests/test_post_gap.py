"""0.78: a pause in posts — a quiet question to the manager (scripts/content_check.py), on the dashboard and on the app icon.
TEST · FICTIONAL: every person, company and post here is invented."""
import datetime
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import content_check as CC  # noqa: E402
import team_chat as TC  # noqa: E402
import web_push as WP  # noqa: E402
from test_team_chat import make_cfg  # noqa: E402

TODAY = datetime.date(2026, 12, 1)


def row(day, st, plat="Facebook"):
    v = [None] * 15
    v[CC.DATE], v[CC.PLAT], v[CC.ST], v[CC.HOOK] = day, plat, st, "TEST post (fictional)"
    return v


def test_no_question_before_the_threshold():
    rows = [row("2026-11-30", "Published")]
    assert CC.post_gap(rows, TODAY)["days"] == 1
    assert CC.gap_note({}, rows, TODAY) == ""


def test_question_after_two_days_and_plan_ended():
    rows = [row("2026-11-27", "Published"), row("2026-11-29", "Published"), row("2026-11-26", "Published")]   # not sorted
    g = CC.post_gap(rows, TODAY)
    assert g == dict(days=2, last=datetime.date(2026, 11, 29), next=None)
    t = CC.gap_note({}, rows, TODAY)
    assert "2 d." in t and "29.11" in t and "Anything to share?" in t and t.endswith("The plan has ended.")


def test_next_post_and_post_today():
    rows = [row("2026-11-28", "Published"), row("2026-12-05", "Ready")]
    assert CC.gap_note({}, rows, TODAY).endswith("Next in the plan: 05.12.")
    rows.append(row(TODAY, "Scheduled"))
    assert CC.gap_note({}, rows, TODAY).endswith("There is a post in the plan for today.")


def test_threshold_is_a_setting_and_zero_switches_off():
    rows = [row("2026-11-30", "Published")]
    assert CC.gap_note({"content": {"gap_days": 1}}, rows, TODAY)          # an agency with posts every day
    old = [row("2026-11-01", "Published")]
    assert CC.gap_note({"content": {"gap_days": 0}}, old, TODAY) == ""
    assert CC.gap_note({"content": {"gap_days": False}}, old, TODAY) == ""
    assert CC.gap_note({"content": {"gap_days": 7}}, [row("2026-11-26", "Published")], TODAY) == ""


def test_nothing_published_yet_is_not_a_pause():
    assert CC.post_gap([row("2026-11-20", "Ready")], TODAY) is None
    assert CC.gap_note({}, [row("2026-11-20", "Ready")], TODAY) == ""


def test_by_language():
    rows = [row("2026-11-20", "Published")]
    assert "Есть чем поделиться?" in CC.gap_note({"company": {"language": "ru"}}, rows, TODAY)
    assert "Ir ar ko padalīties?" in CC.gap_note({"company": {"language": "lv"}}, rows, TODAY)
    for T in CC.GAP_TX.values():
        assert set(T) == {"q", "next", "today", "end"}


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    assert TC.push_sub(c, "boss", {"ep": "https://web.push.apple.com/TEST-boss", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) == ""
    return c


def sent(c):
    try:
        with open(os.path.join(c["_outbox"], "web_push.jsonl"), encoding="utf-8") as f:
            return [json.loads(x) for x in f]
    except OSError:
        return []


def test_signal_once_a_day_with_one_fixed_line(cfg, tmp_path):
    text = CC.gap_note(cfg, [row("2026-11-29", "Published")], TODAY)
    state = str(tmp_path / "data" / ".post_gap_state.json")
    n0 = TC.counts(cfg, "boss")["n"]
    assert CC.gap_signal(cfg, text, TODAY, state, outbox=cfg["_outbox"]) is True
    assert CC.gap_signal(cfg, text, TODAY, state, outbox=cfg["_outbox"]) is False       # the same day — silent
    assert TC.counts(cfg, "boss")["f"] == 1 and TC.counts(cfg, "boss")["n"] == n0 + 1
    mine = [x for x in sent(cfg) if x["url"].endswith("TEST-boss")]
    assert len(mine) == 1
    pl = mine[0]["payload"]
    assert pl["k"] == "p" and pl["to"] == "/m" and pl["b"] == TC.tx(cfg)["wp_p"]
    assert pl["notification"]["title"] == "FLOKTRON" and pl["notification"]["body"] == TC.tx(cfg)["wp_p"]
    assert "29.11" not in json.dumps(pl, ensure_ascii=False)                              # no date, no name on the lock screen
    assert CC.gap_signal(cfg, text, TODAY + datetime.timedelta(days=1), state, outbox=cfg["_outbox"]) is True


def test_dashboard_shows_the_question(tmp_path):
    import openpyxl
    import content_create
    import dashboard
    data = tmp_path / "data"
    data.mkdir()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Plan"
    ws.append(content_create.PLAN)
    r = [""] * 15
    r[0], r[2], r[5], r[12] = (datetime.date.today() - datetime.timedelta(days=3)).isoformat(), "Facebook", "TEST post (fictional)", "Published"
    ws.append(r)
    wb.save(data / "floktron_content.xlsx")
    D = dashboard.collect({"company": {"language": "en", "name": "FICTIONAL SIA TEST"}}, data=str(data))
    got = [a for a in D["attention"] if a.get("cat") == "content"]
    assert len(got) == 1 and "Anything to share?" in got[0]["text"] and got[0]["lvl"] == "warn"
    D = dashboard.collect({"company": {"language": "en"}, "content": {"gap_days": 0}}, data=str(data))
    assert not [a for a in D["attention"] if a.get("cat") == "content"]
