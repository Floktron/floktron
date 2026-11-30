# -*- coding: utf-8 -*-
"""0.58 — the supplier white list (FICTIONAL documents from tests/fixtures/invoices).
An invoice from a supplier you never paid and never confirmed waits for the manager: no task to pay, not in the hand-over
to accounting, not on the accountant's page — until «expected» (✅) or «not ordered» (⛔)."""
import json
import os
import shutil
import sys

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FX = os.path.join(ROOT, "tests", "fixtures", "invoices")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import invoices as inv  # noqa: E402

IBAN = "LV80BANK0000435195001"


def setup(tmp, extraction=None):
    shutil.copy(os.path.join(ROOT, "templates", "floktron_base_empty.xlsx"), tmp / "floktron_base.xlsx")
    (tmp / "cfg.yaml").write_text("invoices: {}\n", encoding="utf-8")   # white list on (the default)
    return ["--config", str(tmp / "cfg.yaml"), "--folder", os.path.join(FX, "docs"),
            "--extraction", extraction or os.path.join(FX, "extraction.json"),
            "--statements", os.path.join(FX, "statements_csv"), "--base", str(tmp / "floktron_base.xlsx"),
            "--iban", IBAN, "--today", "2026-11-22"]


def rows(tmp, sheet):
    ws = openpyxl.load_workbook(tmp / "floktron_base.xlsx")[sheet]
    h = [c.value for c in ws[1]]
    return [dict(zip(h, r)) for r in ws.iter_rows(min_row=2, values_only=True) if r[0]]


def by_no(tmp):
    return {str(r["Document no."]): r for r in rows(tmp, "Invoices")}


def test_unknown_unpaid_suppliers_wait_for_the_manager(tmp_path, capsys):
    assert inv.main(setup(tmp_path) + ["--test", "--apply"]) == 0
    out = capsys.readouterr().out
    docs = by_no(tmp_path)
    for no in ("2026-0457", "Д-0042"):                          # never paid, never confirmed
        assert docs[no]["Status"].startswith("On hold · new supplier")
    tasks = " | ".join(str(r["Task"]) for r in rows(tmp_path, "Tasks"))
    assert "Musterchemie" not in tasks.split("For the accountant")[0] and "Demo" not in tasks   # no «Pay …» for them
    hand = next(r["Task"] for r in rows(tmp_path, "Tasks") if "to accounting" in str(r["Task"]))
    assert "Pass 7 supplier documents" in hand                    # 9 new − 2 on hold
    assert "On hold — new suppliers" in out
    payees = json.load(open(tmp_path / "invoices" / "payees.json", encoding="utf-8"))
    trusted = [e["supplier"] for e in payees.values() if e.get("trusted")]
    assert any("NORTHWIND" in s.upper() for s in trusted)                # paid and found → trusted


def test_expected_and_not_ordered(tmp_path, capsys):
    a = setup(tmp_path)
    assert inv.main(a + ["--test", "--apply"]) == 0
    ids = {str(r["Document no."]): r["ID"] for r in rows(tmp_path, "Invoices")}
    base = ["--config", str(tmp_path / "cfg.yaml"), "--base", str(tmp_path / "floktron_base.xlsx"), "--today", "2026-11-22"]
    assert inv.main(base + ["--expected", ids["Д-0042"]]) == 0
    assert inv.main(base + ["--not-ordered", ids["2026-0457"]]) == 0
    assert inv.main(base + ["--expected", ids["INV-50731"]]) == 1    # not on hold — nothing to answer
    docs = by_no(tmp_path)
    assert "expected" in docs["Д-0042"]["Status"] and not docs["Д-0042"]["Status"].startswith("On hold")
    assert docs["2026-0457"]["Status"].startswith("Closed · not ordered")
    assert any("the manager: expected" in str(r["Task"]) for r in rows(tmp_path, "Tasks"))
    payees = json.load(open(tmp_path / "invoices" / "payees.json", encoding="utf-8"))
    assert any(e.get("trusted") and "DEMO" in e["supplier"].upper() for e in payees.values())


def test_card_payment_is_never_held(tmp_path):
    src = json.load(open(os.path.join(FX, "extraction.json"), encoding="utf-8"))
    for r in src["docs"]:
        if r.get("number") == "Д-0042":
            r["pay_method"] = "card"
    (tmp_path / "ex.json").write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    assert inv.main(setup(tmp_path, str(tmp_path / "ex.json")) + ["--test", "--apply"]) == 0
    assert not by_no(tmp_path)["Д-0042"]["Status"].startswith("On hold")


def test_trusted_by_hand_goes_straight_through(tmp_path):
    a = setup(tmp_path)
    base = ["--config", str(tmp_path / "cfg.yaml"), "--base", str(tmp_path / "floktron_base.xlsx")]
    assert inv.main(base + ["--trust", "Musterchemie GmbH"]) == 0
    assert inv.main(a + ["--test", "--apply"]) == 0
    assert not by_no(tmp_path)["2026-0457"]["Status"].startswith("On hold")
    assert by_no(tmp_path)["Д-0042"]["Status"].startswith("On hold")


def test_whitelist_off(tmp_path):
    a = setup(tmp_path)
    (tmp_path / "cfg.yaml").write_text("invoices: {whitelist: false}\n", encoding="utf-8")
    assert inv.main(a + ["--test", "--apply"]) == 0
    assert not any(str(r["Status"]).startswith("On hold") for r in rows(tmp_path, "Invoices"))


def test_statement_counterparties():
    import datetime as dt
    t = lambda cp, code="PRV": dict(cp=cp, code=code, amount=10.0, date=dt.date(2026, 11, 1))  # noqa: E731
    payees = {"LV40000000009": {"supplier": "Hand Set SIA", "ibans": [], "trusted": False}}
    inv.statement_payees([t("TEST Druka SIA LV54TEST0000000000077"), t("TEST Druka SIA LV54TEST0000000000077"),
                          t("Once Only SIA"), t("Card Shop", "CTX"), t("Card Shop", "CTX"), t("Hand Set SIA"), t("Hand Set SIA")], payees)
    k, e = inv.find_payee(payees, {"supplier": "SIA \"TEST Druka\"", "reg": ""})
    assert e and e["trusted"] is True and e["paid"] == 2
    assert inv.find_payee(payees, {"supplier": "Once Only SIA", "reg": ""})[1].get("trusted") is None
    assert inv.find_payee(payees, {"supplier": "Card Shop", "reg": ""})[1] is None        # card purchases are not suppliers
    assert payees["LV40000000009"]["trusted"] is False                                    # a hand-set «do not trust» stays


def test_accountant_page_shows_only_let_through_invoices(tmp_path):
    """/m/invoices: the accountant and the manager — yes; a worker — no; held invoices and paths from the request — never."""
    import http.client
    import threading
    import urllib.parse
    import channels as C
    import channels_web as CW
    data = tmp_path / "data"
    data.mkdir()
    a = setup(tmp_path)
    shutil.copy(tmp_path / "floktron_base.xlsx", data / "floktron_base.xlsx")
    a[a.index("--base") + 1] = str(data / "floktron_base.xlsx")
    assert inv.main(a + ["--apply"]) == 0                          # real rows (no TEST prefix) so the page shows them
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"}, "telegram": {"data_dir": str(data)},
           "invoices": {"folder": os.path.join(FX, "docs")},
           "channels": {"enabled": True, "web": {"port": 0},
                        "people": {"boss": {"name": "Anna TEST (fictional)", "manager": True},
                                   "acct": {"name": "Ilze TEST (fictional)", "accountant": True},
                                   "w1": {"name": "Jānis TEST (fictional)"}}}}
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def get(path, who):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        cn.request("GET", path, headers={"Host": "127.0.0.1", "Cookie": "fk_k=" + C.people(cfg)[who]["key"]})
        r = cn.getresponse()
        return r.status, r.read()
    try:
        st, body = get("/m/invoices", "acct")
        page = body.decode()
        assert st == 200 and "Northwind" in page
        assert "2026-0457" not in page and "Д-0042" not in page          # on hold — not for the accountant
        assert get("/m/invoices", "boss")[0] == 200
        assert get("/m/invoices", "w1")[0] == 403
        wb = openpyxl.load_workbook(data / "floktron_base.xlsx")
        h = [c.value for c in wb["Invoices"][1]]
        rr = [dict(zip(h, r)) for r in wb["Invoices"].iter_rows(min_row=2, values_only=True)]
        ok_id = next(r["ID"] for r in rr if r["Document no."] == "INV-50731")
        held_id = next(r["ID"] for r in rr if r["Document no."] == "2026-0457")
        st, pdf = get("/m/invoices/doc?id=" + urllib.parse.quote(ok_id), "acct")
        assert st == 200 and pdf[:4] == b"%PDF"
        assert get("/m/invoices/doc?id=" + urllib.parse.quote(held_id), "acct")[0] == 404
        assert get("/m/invoices/doc?id=../../config.yaml", "acct")[0] == 404
        assert "Supplier invoices" in get("/m", "acct")[1].decode() and "Supplier invoices" not in get("/m", "w1")[1].decode()
    finally:
        srv.shutdown()


def test_desk_press_answers_a_held_invoice(tmp_path):
    import tasks_tidy
    a = setup(tmp_path)
    assert inv.main(a + ["--test", "--apply"]) == 0
    hid = by_no(tmp_path)["Д-0042"]["ID"]
    acts = tmp_path / "task_actions.jsonl"
    acts.write_text(json.dumps({"kind": "inv", "key": hid, "ans": "y", "by": "desk"}) + "\n", encoding="utf-8")
    wb = openpyxl.load_workbook(tmp_path / "floktron_base.xlsx")
    import datetime as dt
    out = tasks_tidy.apply_invoice_presses(wb, {}, str(tmp_path / "floktron_base.xlsx"), tasks_tidy.invoice_presses(str(acts)), dt.date(2026, 11, 22))
    assert out == [f"{hid} ✅ expected"]
    wb.save(tmp_path / "floktron_base.xlsx")
    assert "expected" in by_no(tmp_path)["Д-0042"]["Status"]
