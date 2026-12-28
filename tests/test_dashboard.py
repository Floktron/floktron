# -*- coding: utf-8 -*-
"""Dashboard: builds from empty or filled data, escapes everything, loads nothing from the internet."""
import datetime
import os
import re
import shutil
import sys

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import dashboard as db  # noqa: E402

TODAY = datetime.date.today().isoformat()


def filled(tmp):
    shutil.copy(os.path.join(ROOT, "templates", "floktron_base_empty.xlsx"), tmp / "floktron_base.xlsx")
    shutil.copy(os.path.join(ROOT, "templates", "floktron_radar_empty.xlsx"), tmp / "floktron_radar.xlsx")
    wb = openpyxl.load_workbook(tmp / "floktron_base.xlsx")
    for name in ("Rays", "Tasks", "Receipts"):
        ws = wb[name]
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row)
    wb["Rays"].append(["L1", "Sales", "Anna", "a@example.com", "en", "07:40", "Yes", "", ""])
    wb["Rays"].append(["L2", "Stock", "TEST box", "b@example.com", "en", "07:40", "Yes", "test", ""])
    wb["Tasks"].append(["T1", TODAY, "L1", "<script>alert(1)</script> call the client", "rule", "2020-01-01", "Sent", "", "", "L-1", ""])
    wb["Tasks"].append(["T2", TODAY, "L2", "TEST: count stock", "rule", TODAY, "Sent", "", "", "L-2", ""])
    wb["Receipts"].append([TODAY + " 08:01", "L-1", "L1", "Accepted", "", "a@example.com", "<m1>"])
    wb.save(tmp / "floktron_base.xlsx")
    with open(tmp / "run.log", "w", encoding="utf-8") as f:
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        f.write(f"\n=== {now} collect\nok\n--- exit 0\n\n=== {now} news\nboom\n--- exit 1\n")


def test_empty_data_builds(tmp_path):
    assert db.main(["--config", str(tmp_path / "none.yaml"), "--data", str(tmp_path)]) == 0
    page = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert "FLOKTRON" in page and "</html>" in page


def test_filled_data_shows_rays_tasks_and_problems(tmp_path):
    filled(tmp_path)
    D = db.collect({}, str(tmp_path))
    assert {r["id"] for r in D["rays"]} == {"L1", "L2"}
    assert next(r for r in D["rays"] if r["id"] == "L1")["st"] == "ok"
    assert any(p["name"] == "News slice" and p["st"] == "bad" for p in D["pulse"])
    assert any("News slice" in a["text"] for a in D["attention"])
    assert D["tasks_test"] == 1 and len(D["tasks"]) == 1 and D["tasks"][0]["over"]


def test_everything_escaped_and_offline(tmp_path):
    filled(tmp_path)
    db.main(["--config", str(tmp_path / "none.yaml"), "--data", str(tmp_path)])
    page = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert "<script" not in page.lower()                       # task text is shown as text, page has no scripts
    assert "&lt;script&gt;" in page
    assert not re.search(r'(src|href)="(https?:)?//', page)     # no outside fonts, scripts or images
    assert "Content-Security-Policy" in page


def test_language_and_colours(tmp_path):
    filled(tmp_path)
    D = db.collect({"company": {"language": "ru", "name": "Тест"}}, str(tmp_path))
    page = db.render(D, {"main": "#123456; background:url(x)"})
    assert "пульт управления" in page and "--main:#123456;" in page and "url(x)" not in page


def test_the_crews_conversations_are_one_line_in_the_chat_card(tmp_path):
    """0.99.18: the team chat card — «Crews and offices (N)» opens on a press; the whole team and private ones stay as lines."""
    filled(tmp_path)
    D = db.collect({}, str(tmp_path))
    row = lambda i, t, k, u=0: {"id": i, "title": t, "unread": u, "kind": k, "when": "04.12 13:00"}
    L = {"late": "", "title": "Team chat", "open": "Open", "none": "No conversations yet", "note": "note", "new": "new", "urgent": "urgent", "ask": "ask"}
    base = {"person": "manager", "total": 3, "people": 4, "urgent": 0, "questions": 0, "quiet": False, "port": 8765, "late": 0, "late_who": [], "L": L}
    D["chat"] = dict(base, rows=[], rest=[row("all", "👥 Whole team", "all"), row("d-1", "👤 Anna <TEST>", "dm", 1)],
                     groups=[row("t-1", "🛠 Office TEST", "team", 2), row("t-2", "🛠 Store TEST", "team")], groups_title="🏢 Crews and offices")
    page = db.render(D)
    assert 'id="chat-groups"' in page and "🏢 Crews and offices (2)" in page and "Anna &lt;TEST&gt;" in page
    assert page.index("Whole team") < page.index('id="chat-groups"') < page.index("Store TEST")
    D["chat"] = dict(base, rows=[row("all", "👥 Whole team", "all"), row("t-1", "🛠 Office TEST", "team")])       # an older team_chat: as before
    page = db.render(D)
    assert 'id="chat-groups"' not in page and "Office TEST" in page
    D["chat"] = dict(base, rows=[], rest=[], groups=[])
    assert "No conversations yet" in db.render(D)


# 0.99.36: «Needs your attention» leads to the place; a ray opens its breakdown

def test_attention_lines_lead_to_their_block():
    rids = {"L1"}
    assert db.route({"cat": "tasks", "text": "L1 Sales: late 1"}, rids) == ("rays", "ray-L1")
    assert db.route({"cat": "tasks", "text": "Something else"}, rids) == ("tasks", "")
    assert db.route({"cat": "systems", "text": "x"}, rids) == ("sys", "")
    assert db.route({"cat": "mail", "text": "x", "link": "https://meet.example"}, rids) == ("meetings", "")
    assert db.route({"cat": "worktime", "text": "x"}, rids) == ("work", "")
    assert db.route({"cat": "nobody-knows", "text": "x"}, rids) == ("", "")
    assert db.card_id("rays") == "b-rays" and db.card_id("meetings") == "meetings"


def test_why_keeps_only_what_the_person_wrote():
    c = "Cannot. The van is broken, back on Friday. Ar cieņu, Anna Tasks in this letter: 1. call the client"
    assert db.why_of(c) == "Cannot. The van is broken, back on Friday."
    assert db.why_of("✅ Accepted") == ""
    assert db.why_of("Tasks in this letter: ... ✍️ Comment: no parts in stock") == "no parts in stock"


def lead_cannot(tmp):
    filled(tmp)
    wb = openpyxl.load_workbook(tmp / "floktron_base.xlsx")
    ws = wb["Rays"]
    ws["I2"] = "boss@example.com"
    wb["Receipts"].append([TODAY + " 09:15", "L-1", "L1", "Cannot", "No car today. Best regards, Max", "Max <boss@example.com>", "<m2>"])
    wb.save(tmp / "floktron_base.xlsx")


def test_a_leads_cannot_comes_first_in_red_with_the_breakdown(tmp_path):
    lead_cannot(tmp_path)
    D = db.collect({}, str(tmp_path))
    r = next(r for r in D["rays"] if r["id"] == "L1")
    d = r["det"]
    assert r["st"] == "warn" and d["role"] == "raylead" and d["lead"] and d["who"] == "Max"
    assert d["why"] == "No car today." and d["letter"] == "L-1" and [t["id"] for t in d["tasks"]] == ["T1"]
    a = next(a for a in D["attention"] if a["cat"] == "tasks" and a["lvl"] == "bad")
    assert a["text"].startswith("L1 Sales") and "Max" in a["text"]
    html = db.render(D)
    assert 'id="raydet-L1"' in html and 'class="ray lead"' in html and 'href="#raydet-L1"' in html
    assert 'class="atgo" href="#b-rays" data-gi="ray-L1"' in html
    assert 'data-c="tasks" class="card" id="b-tasks"' in html and 'id="b-rays"' in html
    assert html.count('id="meetings"') <= 1 and "<script>alert(1)</script>" not in html


def test_a_workers_cannot_stays_a_warning(tmp_path):
    filled(tmp_path)
    wb = openpyxl.load_workbook(tmp_path / "floktron_base.xlsx")
    wb["Receipts"].append([TODAY + " 09:15", "L-1", "L1", "Cannot", "", "Anna <a@example.com>", "<m2>"])
    wb.save(tmp_path / "floktron_base.xlsx")
    D = db.collect({}, str(tmp_path))
    d = next(r for r in D["rays"] if r["id"] == "L1")["det"]
    assert d["role"] == "resp" and not d["lead"]
    assert any(a["cat"] == "tasks" and a["lvl"] == "warn" and a["text"].startswith("L1 Anna") for a in D["attention"])
    assert not any(a["cat"] == "tasks" and a["lvl"] == "bad" for a in D["attention"])


def _tg(tmp, when, failed=0):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Runs"
    ws.append(["Run", "Channels", "Answered", "Failed", "New matches"])
    ws.append([when.strftime("%Y-%m-%d %H:%M"), 4, 4 - failed, failed, 0])
    wb.save(tmp / "tg_signals.xlsx")


def test_the_channel_watch_of_last_evening_is_still_fresh_in_the_morning(tmp_path):
    """0.99.70: the line «Telegram» used to turn yellow at midnight until the first pass of the day."""
    filled(tmp_path)
    now = datetime.datetime.now()
    _tg(tmp_path, now - datetime.timedelta(hours=13))
    assert next(p for p in db.collect({}, str(tmp_path))["pulse"] if p["name"] == "Telegram")["st"] == "ok"
    _tg(tmp_path, now - datetime.timedelta(hours=30))
    p = next(p for p in db.collect({}, str(tmp_path))["pulse"] if p["name"] == "Telegram")
    assert p["st"] == "warn" and p["fix"] == db.T["en"]["fixbot"]
    _tg(tmp_path, now - datetime.timedelta(hours=1), failed=1)
    p = next(p for p in db.collect({}, str(tmp_path))["pulse"] if p["name"] == "Telegram")
    assert p["st"] == "warn" and p["fix"] == db.T["en"]["fixchan"]


def test_a_system_warning_can_be_marked_and_comes_back_only_as_a_new_one(tmp_path):
    """0.99.70: a yellow or red system line has a key; marked — it leaves «Needs attention» and stays grey in «Systems»."""
    import json
    filled(tmp_path)
    D = db.collect({}, str(tmp_path))
    p = next(p for p in D["pulse"] if p["name"] == "News slice")
    assert re.match(r"^row:sys-[0-9a-f]{10}$", p["k"]) and not p["ack"]
    assert any(a.get("k") == p["k"] for a in D["attention"])
    assert all("k" not in q for q in D["pulse"] if q["st"] == "ok")
    page = db.render(D)
    assert page.count(f'data-k="{p["k"]}"') == 2            # the line in «Systems» and its twin in «Needs attention»
    with open(tmp_path / "task_actions.jsonl", "w", encoding="utf-8") as f:
        f.write(json.dumps(dict(by="desk", chat="desk", kind="row", key=p["k"][4:], ans="y")) + "\n")
    D = db.collect({}, str(tmp_path))
    q = next(q for q in D["pulse"] if q["name"] == "News slice")
    assert q["ack"] and q["st"] == "bad" and not any("News slice" in a["text"] for a in D["attention"])
    page = db.render(D)
    assert p["k"] not in page and db.T["en"]["s_ack"] in page
    with open(tmp_path / "task_actions.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(by="desk", chat="desk", kind="row", key=p["k"][4:], ans="u")) + "\n")
    assert not next(q for q in db.collect({}, str(tmp_path))["pulse"] if q["name"] == "News slice")["ack"]
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    with open(tmp_path / "task_actions.jsonl", "a", encoding="utf-8") as f:                 # «💤 later»
        f.write(json.dumps(dict(by="desk", chat="desk", kind="son", key="row." + p["k"][4:], ans="y", until=tomorrow)) + "\n")
    assert next(q for q in db.collect({}, str(tmp_path))["pulse"] if q["name"] == "News slice")["ack"]


def test_a_mark_on_a_failing_job_holds_for_the_day():
    a = dict(name="News slice", st="bad", note="12-07 07:10")
    assert db.sys_key(a) == db.sys_key(dict(a, note="12-07 07:40")) != db.sys_key(dict(a, note="12-08 07:10"))
    assert db.sys_key(a) != db.sys_key(dict(a, st="warn"))


def test_systems_stand_in_blocks(tmp_path):
    """1.0.5: «🩺 Systems» — rows grouped into blocks (mail and tasks, news and channels, …); one group → the plain list."""
    filled(tmp_path)
    D = db.collect({}, str(tmp_path))
    g = {p["name"]: p.get("g") for p in D["pulse"]}
    assert g["Replies"] == "mail" and g["News slice"] == "news"
    assert db.main(["--config", str(tmp_path / "none.yaml"), "--data", str(tmp_path)]) == 0
    page = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert '<div class="sysg" data-g="mail"><h4>Mail and tasks</h4>' in page
    assert '<div class="sysg" data-g="news"><h4>News and channels</h4>' in page
    assert page.index('data-g="mail"') < page.index('data-g="news"')
    with open(tmp_path / "run.log", "w", encoding="utf-8") as f:       # one group only → no blocks
        f.write(f"\n=== {datetime.datetime.now():%Y-%m-%d %H:%M} collect\nok\n--- exit 0\n")
    assert db.main(["--config", str(tmp_path / "none.yaml"), "--data", str(tmp_path)]) == 0
    assert 'class="sysg"' not in (tmp_path / "dashboard.html").read_text(encoding="utf-8")


def test_how_to_fix_under_a_red_row(tmp_path):
    """1.0.5: a yellow or red row of «🩺 Systems» has «🔧 How to fix»: what happened, what to do, the error to copy.
    A green row has none."""
    filled(tmp_path)
    assert db.main(["--config", str(tmp_path / "none.yaml"), "--data", str(tmp_path)]) == 0
    page = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert page.count('<details class="how">') == 1                      # «News slice» failed, «Replies» is green
    how = page[page.index('<details class="how">'):]
    how = how[:how.index("</details>")]
    assert "🔧 How to fix" in how and "What happened" in how and "see data/run.log" in how
    assert '<code class="howc">News slice: ' in how and "<script" not in page
    # 1.1.0: an open «How to fix» takes the whole width of «Systems» (the text was squeezed into one narrow column) — CSS only
    assert ".sysg:has(.how[open]){grid-column:1/-1}" in page
