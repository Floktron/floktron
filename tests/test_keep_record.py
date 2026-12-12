# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — 1.0.2: a person with work hours or receipts is never deleted for good — only switched off to the
archive; the accountant sees such a person's receipts with «switched off DD.MM.YYYY» after the name."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import receipts  # noqa: E402
import team  # noqa: E402
import worktime  # noqa: E402
from test_team_nodes import cfg_for  # noqa: E402


def base(tmp):
    cfg = cfg_for(tmp)
    cfg["worktime"] = {"file": str(tmp / "worktime.jsonl")}
    cfg["channels"]["receipts"] = {"dir": str(tmp / "rc")}
    for n in ("Anna Paraugs TEST", "Boris Paraugs TEST"):
        assert team.op(cfg, {"op": "add", "lang": "en", "name": n, "role": "worker", "email": "x@fictional.example"})[0] == 200
    return cfg


def test_hours_keep_the_record(tmp_path):
    cfg = base(tmp_path)
    worktime.add(worktime.events_path(cfg), "anna", "Anna Paraugs TEST", "start")
    assert team.op(cfg, {"op": "remove", "id": "anna"})[1]["error"] == "has_work"
    assert team.op(cfg, {"op": "archive", "id": "anna"})[0] == 200
    assert team.op(cfg, {"op": "purge", "id": "anna"})[1]["error"] == "has_work"
    assert "anna" in team.archive_load(cfg)
    assert team.op(cfg, {"op": "remove", "id": "boris"})[0] == 200          # no hours, no receipts — may go


def test_receipts_keep_the_record_and_show_switched_off(tmp_path):
    cfg = base(tmp_path)
    receipts._q(cfg, "INSERT INTO rc(who, day) VALUES(?, ?)", ("boris", "2026-12-01"))
    assert team.has_work(cfg, "boris") and not team.has_work(cfg, "anna")
    assert team.op(cfg, {"op": "archive", "id": "boris"})[0] == 200
    assert team.op(cfg, {"op": "purge", "id": "boris"})[1]["error"] == "has_work"
    n = receipts._name(cfg, "boris")
    assert n.startswith("Boris Paraugs TEST (switched off ") and n.endswith(")")


def test_error_text_in_every_language():
    for lang, t in team.TX.items():
        assert t["err"]["has_work"], lang
    for lang, t in receipts.TEXT.items():
        assert t["arch_since"] and t["arch"], lang
