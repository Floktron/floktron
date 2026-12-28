# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — 1.0.6: «Path of the document» and «Whom to ask» on the accountant's invoices page."""
import os
import sys

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import invoices as INV  # noqa: E402
import invoices_page as IP  # noqa: E402

ROW = {"ID": "INV-1", "Added": "2026-12-01", "Supplier": "FICTIONAL Wood TEST SIA", "Type": "Invoice", "Document no.": "FT-7",
       "Date": "2026-11-28", "Total": 121.0, "Currency": "EUR", "Status": "Paid 02.12.2026",
       "Payment in statement": "02.12 121.00 FICTIONAL Wood", "File": "inbox/2026/FT-7 <b>.pdf"}


def test_steps_come_from_the_row_only():
    t = IP.TX["en"]
    steps, ask = IP.path_of(ROW, t)
    assert steps[0] == "Added to FLOKTRON 01.12.2026 · file FT-7 <b>.pdf" and "inbox" not in " ".join(steps)   # no folder
    assert steps[-2].startswith("Payment found in the statement: 02.12") and steps[-1] == "Result: Paid 02.12.2026"
    assert ask == "the supplier — FICTIONAL Wood TEST SIA"
    steps, ask = IP.path_of(dict(ROW, **{"Status": "Not found in statement", "Payment in statement": "", "Linked to": "PF-3"}), t)
    assert "Linked to PF-3" in steps and "No payment found in the statements you gave" in steps and ask.startswith("the manager")
    held = dict(ROW, **{"Linked to": "HELD-9"})                          # a row the manager holds back is not named
    assert not any("HELD-9" in s for s in IP.path_of(held, t, seen={"INV-1", "FT-7"})[0])
    assert IP.path_of(dict(ROW, Status="Paid 02.12.2026 · no final invoice"), t)[1].endswith("ask for the final invoice")
    assert IP.path_of(dict(ROW, Status="To pay by 20.12.2026"), t)[1] == t["a_pay"]
    for lang in ("ru", "lv"):                                             # every language has every line
        assert set(IP.TX[lang]) == set(t)


def test_the_page_shows_the_path_escaped(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append(INV.HEAD)
    ws.append([ROW.get(k, "") for k in INV.HEAD])
    wb.save(tmp_path / "floktron_base.xlsx")
    cfg = {"company": {"language": "en"}}
    u = {"id": "acc", "name": "Ilze TEST (fictional)", "accountant": True}
    code, body, ctype, _ = IP.handle(None, cfg, u, "GET", "/m/invoices", lambda c, title, inner: inner, str(tmp_path), lambda x: None)
    assert code == 200 and "Path of the document" in body and "Whom to ask: <b>the supplier — FICTIONAL Wood TEST SIA</b>" in body
    assert "FT-7 &lt;b&gt;.pdf" in body and "<b>.pdf" not in body


class _H:
    def __init__(self, body, headers):
        self.headers, self._b = headers, body

    def _body(self, n=0):
        return self._b


def test_a_payment_not_found_waits_for_a_decision(tmp_path):
    """1.1.0: «✓ The company's / 👤 Personal / ✕ Not accepted» — the chief accountant or the manager, from this page
    only; a press waits for tasks_tidy, which writes the base and closes the task «check the payment»."""
    import json
    import tasks_tidy as TT
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append(INV.HEAD)
    ws.append([dict(ROW, ID="INV-2", Status="Not found in statement", Tasks="T9").get(k, "") for k in INV.HEAD])
    ws.append([ROW.get(k, "") for k in INV.HEAD])
    wt = wb.create_sheet("Tasks")
    wt.append(["Task ID", "Date", "Ray", "Task", "Source / rule", "Due", "Status"])
    wt.append(["T9", "2026-12-01", "L7", "Check the payment: FICTIONAL Wood no. FT-7", "invoices", "2026-12-03", "New"])
    wb.save(tmp_path / "floktron_base.xlsx")
    cfg = {"company": {"language": "en"}, "telegram": {"data_dir": str(tmp_path)}, "channels": {"enabled": True, "people": {"boss": {"name": "Anna TEST", "channel": "web", "manager": True}}}}
    boss = {"id": "boss", "name": "Anna TEST", "manager": True, "key": "k" * 20}
    sh = lambda c, title, inner: inner  # noqa: E731
    page = IP.handle(None, cfg, boss, "GET", "/m/invoices", sh, str(tmp_path), lambda x: None)
    assert "Payment not found" in page[1] and page[1].count("data-inv=") == 3 and "Content-Security-Policy" in page[3]
    for cls, ans in (("y", "c"), ("p", "p"), ("n", "n")):                    # each answer has its own colour: the label is white
        assert f'class="b {cls}" data-inv="INV-2" data-ans="{ans}"' in page[1]
    import re
    import channels_web as CW
    assert re.search(r"\n\.b\{[^}]*background:#", CW.CSS)                      # a button without a colour class is still readable
    post = lambda u, d, h=None: IP.handle(_H(json.dumps(d), dict({"X-Floktron-Key": "k", "Host": "x", "Sec-Fetch-Site": "same-origin"}, **(h or {}))),  # noqa: E731
                                          cfg, u, "POST", "/m/invoices/decide", sh, str(tmp_path), lambda x: None)
    assert post(boss, {"id": "INV-2", "ans": "c"}, {"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert post(boss, {"id": "INV-2", "ans": "c"}, {"Origin": "https://evil.example"})[0] == 403
    asst = {"id": "a1", "name": "Asst", "accountant": True, "acc_level": 1}
    assert post(asst, {"id": "INV-2", "ans": "c"})[0] == 403                       # an assistant accountant does not decide
    assert post(boss, {"id": "INV-1", "ans": "c"})[0] == 400                       # paid — nothing to decide
    assert post(boss, {"id": "INV-2", "ans": "x"})[0] == 400
    assert post(boss, {"id": "INV-2", "ans": "c"})[0] == 200
    page = IP.handle(None, cfg, boss, "GET", "/m/invoices", sh, str(tmp_path), lambda x: None)[1]
    assert "Decision recorded: the company&#x27;s" in page or "Decision recorded: the company's" in page
    acts = os.path.join(str(tmp_path), "task_actions.jsonl")
    wb = openpyxl.load_workbook(tmp_path / "floktron_base.xlsx")
    assert TT.apply_check_presses(wb, TT.check_presses(acts, cfg), __import__("datetime").date(2026, 12, 14)) == ["INV-2 c"]
    st = [r[INV.HEAD.index("Status")].value for r in wb["Invoices"].iter_rows(min_row=2)]
    assert st[0] == "Closed · accepted by the manager (company, payment not confirmed) (Anna TEST 14.12)"
    assert wb["Tasks"]["G2"].value == "Done"
    assert INV.answer_check(wb, "INV-2", "u", __import__("datetime").date(2026, 12, 14)).endswith("↩ undone")
    assert INV.answer_check(wb, "INV-2", "n", __import__("datetime").date(2026, 12, 14)) == "INV-2 n"
    wb.save(tmp_path / "floktron_base.xlsx")
    assert [r["ID"] for r in IP.rows(str(tmp_path / "floktron_base.xlsx"))] == ["INV-1"]   # not accepted — off the page, as «not ordered»
