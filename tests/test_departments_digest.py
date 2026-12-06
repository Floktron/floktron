# -*- coding: utf-8 -*-
"""0.99.61 — the departments' digest: «how much came into each department» to the managers, a few times a day.
Counts and names only. Fictional people (TEST · FICTIONAL)."""
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)

import departments as D  # noqa: E402
from test_departments import CFG, dbot, msg  # noqa: E402

T = datetime.datetime(2026, 12, 7, 13, 5)


def _put(d, dept, who, kind, at, text=""):
    return D.store(d, dept, who, f"Person {who} TEST", kind, text, b"%PDF-1.7 TEST" if kind == "file" else None,
                   "application/pdf" if kind == "file" else "", now=at)


def test_config_is_off_by_default_and_bad_times_fall_back():
    assert D.digest_cfg({}) == {"enabled": False, "at": ["09:00", "13:00", "18:00"]}
    assert D.digest_cfg({"digest": {"enabled": True, "at": ["18:00", "8:00", "07:30", "x"]}}) == {"enabled": True, "at": ["07:30", "18:00"]}
    assert D.digest_cfg({"digest": {"at": ["99:00"]}})["at"] == ["09:00", "13:00", "18:00"]


def test_due_once_per_time_and_never_piling_up(tmp_path):
    d = str(tmp_path)
    at = ["09:00", "13:00", "18:00"]
    assert D.digest_due(d, at, T.replace(hour=8)) is None                       # before the first time
    since, slot = D.digest_due(d, at, T)                                         # 13:05, never sent — from the start of today
    assert since == datetime.datetime(2026, 12, 7) and slot == T.replace(hour=13, minute=0)
    D.digest_mark(d, T)
    assert D.digest_due(d, at, T + datetime.timedelta(minutes=30)) is None      # 13:00 is done
    since, slot = D.digest_due(d, at, T.replace(hour=19))                        # 18:00 — from the last digest
    assert since == T.replace(second=0) and slot.hour == 18
    D.digest_mark(d, T.replace(hour=19))
    since, _ = D.digest_due(d, at, T.replace(day=8, hour=9, minute=1))           # next morning — from yesterday's evening
    assert since == T.replace(hour=19)


def test_text_counts_each_department_and_quotes_nothing(tmp_path):
    d = str(tmp_path)
    mk, legal = D.items(CFG)
    _put(d, mk, "101", "photo", T.replace(hour=9, minute=30), "secret plan TEST")
    _put(d, mk, "102", "file", T.replace(hour=10))
    _put(d, mk, "101", "note", T.replace(hour=11), "an idea TEST")
    _put(d, mk, "101", "note", T.replace(hour=8))                                # before «since» — not counted
    t = D.digest_text(d, [mk, legal], T.replace(hour=9, minute=0), T)
    assert t.splitlines()[0] == "🗂 Departments · 09:00–13:05"
    assert "Mārketings — 3 (" in t and "🖼 1" in t and "📄 1" in t and "✏️ 1" in t
    assert "from Person 101 TEST, Person 102 TEST" in t and "Juristi — nothing" in t
    assert "secret plan" not in t and "an idea" not in t                         # what was sent is not quoted
    assert D.digest_text(d, [mk, legal], T.replace(hour=12), T) == ""            # nothing new — nothing is sent
    ru = D.digest_text(d, [mk], T.replace(hour=9, minute=0), T, {"head": "🗂 Отделы · {since}–{now}"})
    assert ru.startswith("🗂 Отделы · 09:00–13:05")


def test_the_bot_sends_it_to_the_managers_only_when_switched_on(tmp_path):
    b, api, d = dbot(tmp_path)
    b.handle(msg(101, "an idea for the fair (TEST)"))
    b.dept_digest_due()
    assert not api.to(999)                                                       # off by default
    b.cfg["departments"]["digest"] = {"enabled": True, "at": ["00:00"]}
    b.dept_digest_due()
    out = [m["text"] for m in api.to(999)]
    assert len(out) == 1 and "Mārketings — 1" in out[0] and "an idea" not in out[0]
    assert not [m for m in api.to(101) if "Departments" in m["text"]]          # the department's people get no digest
    b.dept_digest_due()
    assert len(api.to(999)) == 1                                                 # once per time
