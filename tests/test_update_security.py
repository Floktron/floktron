# -*- coding: utf-8 -*-
"""0.63: security releases — marked in the notes, worked out on this computer, shown on the dashboard until the update.
Offline, TEST · FICTIONAL releases (tests/fixtures/updates/releases_security.json), Demo SIA."""
import datetime
import json
import os
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import dashboard  # noqa: E402
import desk  # noqa: E402
import update_check as uc  # noqa: E402

REL = os.path.join(ROOT, "tests", "fixtures", "updates", "releases_security.json")
RELS = json.load(open(REL, encoding="utf-8"))
TODAY = datetime.date(2026, 12, 21)


def cfg(tmp_path, **over):
    c = {"company": {"name": "Demo SIA", "language": "en"}, "mail": {"manager_address": ""}, "telegram": {"enabled": True}}
    c.update(over)
    p = tmp_path / "config.yaml"
    p.write_text(yaml.safe_dump(c), encoding="utf-8")
    return str(p)


def run(tmp_path, current, *extra, c=None):
    return uc.main(["--config", c or cfg(tmp_path), "--data", str(tmp_path / "data"), "--releases", REL,
                    "--current", current, *extra])


def js(tmp_path, name):
    p = tmp_path / "data" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def test_security_line_parsed():
    s = uc.security(RELS[0])
    assert s["level"] == "critical" and (s["lo"], s["hi"]) == ("0.70.0", "0.71.0")
    assert s["text"].startswith("the person page of Demo SIA") and "affects" not in s["text"]
    s2 = uc.security(RELS[2])                       # bold markdown form
    assert s2["level"] == "important" and s2["hi"] == "0.70.1"
    assert uc.security(RELS[1]) is None
    assert uc.security({"body": "Security: critical — no range given"})["lo"] is None


def test_affected_range_and_no_range():
    s = uc.security(RELS[0])
    assert uc.affected(s, "0.70.0", "0.71.1") and uc.affected(s, "0.71.0", "0.71.1")
    assert not uc.affected(s, "0.69.9", "0.71.1")          # older than the hole — not affected
    assert not uc.affected(s, "0.71.1", "0.71.1")
    s3 = {"level": "important", "text": "x", "lo": None, "hi": None}
    assert uc.affected(s3, "0.40.0", "0.71.1") and not uc.affected(s3, "0.72.0", "0.71.1")


def test_most_serious_fix_wins():
    news = uc.newer_releases(RELS, "0.70.1")
    st = uc.sec_status(news, "0.70.1")
    assert st["level"] == "critical" and st["version"] == "0.71.1"
    assert uc.sec_status(uc.newer_releases(RELS, "0.69.0"), "0.69.0")["level"] == "important"   # only 0.70.2 concerns it
    assert uc.sec_status(uc.newer_releases(RELS, "0.67.0"), "0.67.0") is None


def test_security_reminder_repeats_until_update(tmp_path):
    run(tmp_path, "0.70.1")
    n = js(tmp_path, "update_notice.json")
    assert n["text"].startswith("🆕 🔐 FLOKTRON 0.71.1: security update") and "/later" in n["text"]
    st = js(tmp_path, "update_state.json")
    assert st["security"]["level"] == "critical" and st["sec_reminded"] == datetime.date.today().isoformat()
    (tmp_path / "data" / "update_notice.json").unlink()
    run(tmp_path, "0.70.1", "--force")                     # same day → no second message
    assert js(tmp_path, "update_notice.json") is None
    st["sec_reminded"] = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    (tmp_path / "data" / "update_state.json").write_text(json.dumps(st), encoding="utf-8")
    run(tmp_path, "0.70.1", "--force")                     # critical: next day again
    assert js(tmp_path, "update_notice.json")["version"] == "0.71.1"


def test_later_pauses_reminders(tmp_path):
    run(tmp_path, "0.70.1")
    (tmp_path / "data" / "update_notice.json").unlink()
    assert uc.snooze(str(tmp_path / "data"))[0] == "0.71.1"
    st = js(tmp_path, "update_state.json")
    st["sec_reminded"] = "2000-01-01"
    (tmp_path / "data" / "update_state.json").write_text(json.dumps(st), encoding="utf-8")
    run(tmp_path, "0.70.1", "--force")
    assert js(tmp_path, "update_notice.json") is None


def test_important_every_three_days():
    sec = {"level": "important", "version": "0.70.2"}
    assert not uc.sec_due({"sec_reminded": (TODAY - datetime.timedelta(days=2)).isoformat()}, sec, "/nonexistent", TODAY)
    assert uc.sec_due({"sec_reminded": (TODAY - datetime.timedelta(days=3)).isoformat()}, sec, "/nonexistent", TODAY)


def state(tmp_path, **st):
    d = tmp_path / "data"
    d.mkdir(exist_ok=True)
    base = dict(checked=TODAY.isoformat(), current="0.70.1", latest="0.71.1", security=None)
    base.update(st)
    (d / "update_state.json").write_text(json.dumps(base), encoding="utf-8")
    return str(d)


SEC = dict(level="critical", version="0.71.1", text="the person page could show a task", lo="0.70.0", hi="0.71.0")
L = dashboard.T["en"]


def test_dashboard_red_banner_and_attention(tmp_path):
    data, pulse = state(tmp_path, security=SEC), []
    u = dashboard.update_info({}, data, TODAY, L, pulse, cur="0.70.1")
    assert u["kind"] == "critical" and "0.70.1 is affected" in u["text"]
    D = dict(update=u)
    bar = dashboard.update_bar(D, L)
    assert 'class="updbar u-critical"' in bar and 'data-upd="0.71.1"' in bar and 'data-upd-sec="1"' in bar
    assert "update FLOKTRON" in bar


def test_dashboard_banner_goes_after_update(tmp_path):
    data = state(tmp_path, security=SEC)
    u = dashboard.update_info({}, data, TODAY, L, [], cur="0.71.1")
    assert u["kind"] == "done"                          # one green line until the next check
    assert dashboard.update_bar(dict(update=u), L).count("data-upd") == 0


def test_remind_tomorrow_only_today(tmp_path):
    data = state(tmp_path, security=SEC)
    with open(os.path.join(data, "task_actions.jsonl"), "w", encoding="utf-8") as f:
        f.write(json.dumps(dict(ts=TODAY.isoformat() + " 09:00", kind="upd", key="0.71.1", ans="n", by="desk", chat="desk")) + "\n")
    assert dashboard.update_info({}, data, TODAY, L, [], cur="0.70.1") is None
    assert dashboard.update_info({}, data, TODAY + datetime.timedelta(days=1), L, [], cur="0.70.1")["kind"] == "critical"


def test_new_version_hidden_by_cross(tmp_path):
    data = state(tmp_path, latest="0.71.0", current="0.70.0")
    assert dashboard.update_info({}, data, TODAY, L, [], cur="0.70.0")["kind"] == "new"
    with open(os.path.join(data, "task_actions.jsonl"), "w", encoding="utf-8") as f:
        f.write(json.dumps(dict(ts="2026-12-01 09:00", kind="upd", key="0.71.0", ans="n", by="desk", chat="desk")) + "\n")
    assert dashboard.update_info({}, data, TODAY, L, [], cur="0.70.0") is None


def test_stale_and_off_checks_in_pulse(tmp_path):
    data, pulse = state(tmp_path, checked=(TODAY - datetime.timedelta(days=9)).isoformat(), latest="0.70.1"), []
    dashboard.update_info({}, data, TODAY, L, pulse, cur="0.70.1")
    assert pulse and pulse[0]["st"] == "warn" and "9 days" in pulse[0]["note"]
    pulse = []
    assert dashboard.update_info({"updates": {"check": False}}, data, TODAY, L, pulse, cur="0.70.1") is None
    assert pulse[0]["st"] == "idle"


def test_desk_takes_the_update_press():
    assert "upd" in desk.KINDS and "data-upd" in desk.JS
    assert desk.KEY_RX.match("0.71.1")
