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
