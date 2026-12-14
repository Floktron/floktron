# -*- coding: utf-8 -*-
"""1.1.0: «🏦 Receipt lost» is taken away from «🧾 Receipts» — one way of handing in, a receipt. The form says «write to
the company's support»; a «lost» draft is refused; receipts handed in that way before 1.1.0 stay and are still shown
with what their file said.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "scripts"))
import channels as C  # noqa: E402
import receipts as RC  # noqa: E402
import team_chat as TC  # noqa: E402
from test_receipts import GOOD, JPEG, cfg, hand_in  # noqa: E402,F401  (the same fictional company)

PDF = b"%PDF-1.4\n% TEST (fictional)\n%%EOF\n"


def test_the_module_is_gone():
    assert not os.path.exists(os.path.join(os.path.dirname(ROOT), "scripts", "lost_receipt.py"))
    assert not hasattr(RC, "bank_check") and not hasattr(RC, "LR")


def test_the_form_says_write_to_support(cfg):
    html = RC.page_new(cfg, C.people(cfg)["w1"])
    assert "Receipt lost? Write to the company&#x27;s support" in html
    assert "I hand in the bank's confirmation" not in html and "<label><input type=\"checkbox\" id=\"bk\">" not in html
    for lang in ("ru", "lv"):
        assert RC.TEXT[lang]["lost_line"] and RC.TEXT[lang]["e_lost"]


def test_a_lost_receipt_is_not_taken(cfg):
    rid, err = RC.add(cfg, "w1", dict(GOOD, bank=True))                          # an old page still sends «bank»
    assert rid and not err and RC.get(cfg, rid)["bank"] is None                     # a plain receipt, not «lost»
    assert RC.attach(cfg, "w1", rid, JPEG) == "" and RC.get(cfg, rid)["state"] != "draft"
    rid, _ = RC.add(cfg, "w1", dict(GOOD))
    RC._q(cfg, "UPDATE rc SET bank=? WHERE id=?", ("{}", rid))                    # a «lost» draft started before 1.1.0
    assert "support" in RC.attach(cfg, "w1", rid, PDF) and RC.get(cfg, rid)["state"] == "draft"


def test_one_handed_in_before_stays_and_is_shown(cfg):
    rid = hand_in(cfg)
    old = {"read": True, "statement": False, "amount": 18.84, "date": "2026-12-02", "payee": "SIA BŪVMATERIĀLI TEST",
           "doc": "", "kind": "", "word": "", "dup": [], "card": [], "found": []}
    RC._q(cfg, "UPDATE rc SET bank=?, mime=? WHERE id=?", (json.dumps(old, ensure_ascii=False), "application/pdf", rid))
    r = RC.get(cfg, rid)
    line, warn = RC.bank_line(cfg, r)
    assert line.startswith("📎 no receipt — a file is attached instead") and "18.84" in line and not warn
    html = RC.row_html(cfg, r, "lead1", TC.people(cfg), "team")
    assert "📎 no receipt — a file is attached instead" in html and "✅ Confirm" in html
    assert RC.act(cfg, "lead1", rid, "ok") == ""
