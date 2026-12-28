# -*- coding: utf-8 -*-
"""Trust in a supplier follows the account that was paid, not a name on a letter (scripts/invoices.py); a reply closes only a task
of its own ray (scripts/collect_replies.py). TEST · FICTIONAL — made-up firms and accounts, no network."""
import datetime as dt
import json
import os
import sys

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import invoices as inv  # noqa: E402
from test_invoices import make_iban  # noqa: E402
from test_letters_odd import A, LID, S, TODAY, letter, run  # noqa: E402

GOOD, BAD = make_iban("LV", "TEST0000000000001"), make_iban("LV", "TEST0000000000999")
REAL, LOW, HIGH = "LV40000000001", "LV10000000009", "LV90000000009"
NAME = "Demo Druka SIA (TEST)"


class Firm:
    def __init__(self, tmp, column=True):
        self.tmp, self.n, self.column = tmp, 0, column
        (tmp / "docs").mkdir()
        (tmp / "st").mkdir()
        (tmp / "cfg.yaml").write_text("invoices: {}\n", encoding="utf-8")
        wb = openpyxl.Workbook()
        wb.active.title = "Tasks"
        wb.active.append(["ID", "Date", "Ray", "Task", "Source", "Due", "Status", "a", "b", "c", "d"])
        wb.create_sheet("Runs").append(["a"])
        wb.save(tmp / "b.xlsx")

    def pay(self, *rows):
        """rows — (date, amount, details, account)"""
        head, out = "Date;Counterparty;Details;Amount;Currency;D/K" + (";Counterparty account" if self.column else ""), []
        for day, amount, details, acc in rows:
            out.append(f"{day};{NAME if self.column else NAME + ' ' + acc};{details};-{amount};EUR;D" + (f";{acc}" if self.column else ""))
        (self.tmp / "st" / "s.csv").write_text("\n".join([head] + out) + "\n", encoding="utf-8")

    def bill(self, number, total, reg, acc, date="2026-12-10", kind="invoice"):
        self.n += 1
        fn = f"d{self.n}.pdf"
        (self.tmp / "docs" / fn).write_bytes(f"{kind} {number}".encode())
        doc = dict(file=fn, supplier=NAME, reg=reg, number=number, type=kind, date=date, due="2026-12-30", net=total, vat=0, total=total,
                   currency="EUR", vat_country="LV", pay_method="transfer", bank_kw=["Demo Druka"], iban=acc)
        (self.tmp / "ex.json").write_text(json.dumps({"docs": [doc]}), encoding="utf-8")
        assert inv.main(["--config", str(self.tmp / "cfg.yaml"), "--folder", str(self.tmp / "docs"), "--extraction", str(self.tmp / "ex.json"),
                         "--statements", str(self.tmp / "st"), "--base", str(self.tmp / "b.xlsx"), "--apply", "--today", "2026-12-20"]) == 0
        ws = openpyxl.load_workbook(self.tmp / "b.xlsx")["Invoices"]
        return dict(zip([c.value for c in ws[1]], [c.value for c in ws[ws.max_row]]))

    def tasks(self):
        return [str(r[3]) for r in openpyxl.load_workbook(self.tmp / "b.xlsx")["Tasks"].iter_rows(min_row=2, values_only=True)]

    @property
    def payees(self):
        return json.loads((self.tmp / "invoices" / "payees.json").read_text(encoding="utf-8"))

    def answer(self, row, how="--expected"):
        return inv.main(["--config", str(self.tmp / "cfg.yaml"), "--base", str(self.tmp / "b.xlsx"), "--today", "2026-12-20", how, row["ID"]])


TWICE = (("10.10.2026", "242.00", "invoice D-10", GOOD), ("10.11.2026", "121.00", "invoice D-11", GOOD))


@pytest.fixture(params=[True, False], ids=["column", "in the name"])
def firm(tmp_path, request):
    f = Firm(tmp_path, request.param)
    f.pay(*TWICE)
    return f


@pytest.mark.parametrize("known", [False, True])
@pytest.mark.parametrize("reg", [LOW, HIGH])
def test_payments_to_a_name_never_trust_a_number_from_a_letter(firm, reg, known):
    if known:
        assert firm.bill("D-11", 121.0, REAL, GOOD, "2026-11-09")["Status"].startswith("Paid")
    for i in range(3):
        row = firm.bill(f"X-{i}", 500.0 + i, reg, BAD)
        assert row["Status"].startswith("On hold") and "looks like" in row["Comment"]
    e = firm.payees[reg]
    assert "trusted" not in e and not e["ibans"] and not any("Pay " in t for t in firm.tasks())


def test_the_real_supplier_goes_through_after_a_paid_invoice(firm):
    assert firm.bill("D-11", 121.0, REAL, GOOD, "2026-11-09")["Status"].startswith("Paid")
    assert firm.payees[REAL]["trusted"] is True and firm.payees[REAL]["ibans"] == [GOOD]
    assert firm.bill("D-12", 300.0, REAL, GOOD)["Status"].startswith("To pay")
    assert "NEW account" in firm.bill("D-13", 310.0, REAL, BAD)["Comment"]
    assert any("STOP" in t and "D-13" in t for t in firm.tasks())


def test_a_paid_looking_letter_with_another_account_gets_no_trust(firm):
    row = firm.bill("D-11", 121.0, HIGH, BAD, "2026-11-09")
    assert row["Status"].startswith("Paid") and "went to another account" in row["Comment"]
    assert HIGH not in firm.payees or not firm.payees[HIGH].get("trusted")
    assert firm.bill("X-2", 4500.0, HIGH, BAD)["Status"].startswith("On hold")


def test_one_payment_closes_one_document(firm):
    assert firm.bill("D-11", 121.0, REAL, GOOD, "2026-11-09")["Status"].startswith("Paid")
    assert not firm.bill("D-11a", 121.0, REAL, GOOD, "2026-11-09")["Status"].startswith("Paid")
    assert len(json.loads((firm.tmp / "invoices" / "payments_used.json").read_text(encoding="utf-8"))) == 1


def test_expected_makes_the_account_known_and_not_ordered_forgets_it(firm):
    a, b = firm.bill("N-1", 50.0, HIGH, BAD), firm.bill("N-2", 60.0, LOW, BAD)
    assert firm.payees[HIGH]["held"] == {"INV-0001": BAD}      # by the row, not by the number
    assert firm.answer(a) == 0 and firm.answer(b, "--not-ordered") == 0
    assert firm.payees[HIGH]["ibans"] == [BAD] and firm.payees[HIGH]["trusted"] is True
    assert firm.payees[LOW]["ibans"] == [] and not firm.payees[LOW].get("held") and "trusted" not in firm.payees[LOW]
    assert "NEW account" in firm.bill("N-3", 70.0, HIGH, GOOD)["Comment"]         # the second account is asked about


@pytest.mark.parametrize("first", ["real", "letter"])
def test_two_documents_with_one_number_never_share_an_account(firm, first):
    OURS = make_iban("LV", "TEST0000000000002")
    kinds = dict(real=("invoice", 50.0, OURS), letter=("proforma", 60.0, BAD))
    order = [first] + [k for k in kinds if k != first]
    ids = {k: firm.bill("N-1", kinds[k][1], HIGH, kinds[k][2], kind=kinds[k][0]) for k in order}
    assert sorted(firm.payees[HIGH]["held"].values()) == sorted([OURS, BAD])
    assert firm.answer(ids["real"]) == 0 and firm.payees[HIGH]["ibans"] == [OURS]
    n = len(firm.tasks())
    assert firm.answer(ids["letter"]) == 0 and firm.payees[HIGH]["ibans"] == [OURS]      # a second account: only with --iban-ok
    new = firm.tasks()[n:]
    assert len(new) == 1 and "STOP" in new[0]


@pytest.mark.parametrize("waiting", [False, True], ids=["after", "together"])
def test_a_supplier_let_through_without_an_account_gets_none_from_the_next_letter(firm, waiting):
    a = firm.bill("N-8", 50.0, HIGH, "")
    b = firm.bill("N-9", 60.0, HIGH, BAD) if waiting else None
    assert firm.answer(a) == 0 and firm.payees[HIGH]["trusted"] is True
    if waiting:
        assert firm.answer(b) == 0
    else:
        assert "⚠ NEW account" in firm.bill("N-9", 60.0, HIGH, BAD)["Comment"]
    assert firm.payees[HIGH]["ibans"] == [] and any("STOP" in t and "N-9" in t for t in firm.tasks())
    assert "NEW account" in firm.bill("N-10", 70.0, HIGH, BAD)["Comment"]                # it stays so until a person confirms


def old(firm, **entries):
    (firm.tmp / "invoices").mkdir(exist_ok=True)
    (firm.tmp / "invoices" / "payees.json").write_text(json.dumps(entries), encoding="utf-8")


def test_trust_given_before_the_check_is_looked_at_once(firm, capsys):
    paid = dict(supplier=NAME, trusted=True, paid=2, source="paid 2 times (bank statement)")
    old(firm, **{LOW: dict(paid, ibans=[BAD, GOOD]), "NAME:DEMODRUKATEST": dict(paid, ibans=[GOOD]),
                 HIGH: dict(supplier="By Hand SIA (TEST)", ibans=[BAD], trusted=True, source="the manager ✅ 01.12 (A-1)")})
    assert firm.bill("X-1", 4500.0, LOW, BAD)["Status"].startswith("On hold")
    assert "Suppliers to confirm again" in capsys.readouterr().out
    p = firm.payees
    assert "trusted" not in p[LOW] and p[LOW]["ibans"] == [] and p["NAME:DEMODRUKATEST"]["trusted"] is True
    assert p[HIGH]["trusted"] is True and p[HIGH]["ibans"] == [BAD]                # a person's answer stays


def test_right_automatic_trust_stays(firm):
    old(firm, **{REAL: dict(supplier=NAME, trusted=True, paid=2, source="paid 2 times (bank statement)", ibans=[GOOD])})
    assert firm.bill("D-12", 300.0, REAL, GOOD)["Status"].startswith("To pay")


def test_two_numbers_with_one_account_are_both_asked_about():
    e = dict(supplier=NAME, trusted=True, source="paid 2 times (bank statement)", ibans=[GOOD])
    payees = {REAL: dict(e), HIGH: dict(e, ibans=[GOOD])}
    t = dict(date=dt.date(2026, 11, 1), cp=NAME, acc=GOOD, amount=1.0, code="CSV", arch="1", details="")
    assert len(inv.recheck_payees(payees, [t])) == 2
    inv.statement_payees([t, dict(t, arch="2")], payees)
    assert not any(payees[k].get("trusted") for k in (REAL, HIGH))


def test_do_not_trust_holds_for_the_name_too():
    payees = {HIGH: {"supplier": NAME, "ibans": [], "trusted": False}}
    t = dict(date=dt.date(2026, 11, 1), cp=NAME, acc=GOOD, amount=1.0, code="CSV", details="")
    inv.statement_payees([t, t], payees)
    assert not any(e.get("trusted") for e in payees.values())


@pytest.mark.parametrize("leads", [False, True])
def test_a_reply_closes_only_a_task_of_its_own_ray(tmp_path, leads):
    cfg, out, box = tmp_path / "config.yaml", tmp_path / "base.xlsx", tmp_path / "box"
    cfg.write_text('company: {name: "Test SIA"}\nmail: {provider: smtp, user: me@t.example, reply_to: me@t.example, '
                   f'lead_may_answer: {str(leads).lower()}, manager_address: boss@firm.example}}\n', encoding="utf-8")
    run(os.path.join(S, "base_create.py"), "--config", str(cfg), "--out", str(out), data=tmp_path)
    wb = openpyxl.load_workbook(out)
    ws = wb["Rays"]
    ws.append(["L1x", "", "", "other@firm.example"])
    for r in ws.iter_rows(min_row=2):
        if r[0].value == "L1":
            r[3].value = A
        if r[0].value == "L2":
            r[3].value = "other@firm.example"
    for tid, ray in (("T001", "L1"), ("T002", "L2"), ("T003", "L2")):
        wb["Tasks"].append([tid, TODAY.isoformat(), ray, "Call", "test", TODAY.isoformat(), "Sent", "", "", LID, ""])
    wb.save(out)
    box.mkdir()
    boss = letter(f"FLOKTRON#{LID} T:T003 +", "<c@firm.example>", "boss@firm.example")
    boss = b"Authentication-Results: mx.host.example; dmarc=pass header.from=firm.example\n" + boss
    for i, raw in enumerate((letter(f"FLOKTRON#{LID} T:T001 +", "<a@firm.example>"), letter(f"FLOKTRON#{LID} T:T002 +", "<b@firm.example>"), boss)):
        (box / f"{i}.eml").write_bytes(raw)
    before = {os.path.join(d, f) for d, _, fs in os.walk(ROOT) for f in fs if f.endswith(".eml")}
    try:
        text = run(os.path.join(S, "collect_replies.py"), "--config", str(cfg), "--base", str(out), "--from-dir", str(box), "--no-escalation",
                   "--no-route", data=tmp_path)
        wb = openpyxl.load_workbook(out)
        state = {r[0]: r[6] for r in wb["Tasks"].iter_rows(min_row=2, values_only=True) if str(r[0]).startswith("T00")}
        assert state["T001"] == "Done" and state["T002"] == "Sent" and "belongs to L2" in text
        assert state["T003"] == ("Done" if leads else "Sent")
        assert any("another ray" in str(r[3]) for r in wb["Receipts"].iter_rows(min_row=2, values_only=True))
    finally:
        for p in {os.path.join(d, f) for d, _, fs in os.walk(ROOT) for f in fs if f.endswith(".eml")} - before:
            os.remove(p)


@pytest.mark.parametrize("both", [[BAD, GOOD], [GOOD, BAD], f"{BAD}, {GOOD}", f"{GOOD} / {BAD}"])
@pytest.mark.parametrize("trusted", [False, True])
def test_a_known_account_never_covers_another_one_beside_it(firm, both, trusted):
    if trusted:
        assert firm.bill("D-11", 121.0, REAL, GOOD, "2026-11-09")["Status"].startswith("Paid")
    row = firm.bill("X-1", 4500.0, REAL, both)
    assert "NEW account — the document names 2 accounts" in row["Comment"]
    pay = [t for t in firm.tasks() if "Pay " in t and "X-1" in t]
    assert all("STOP" in t for t in pay) and bool(pay) == trusted
    assert BAD not in json.dumps(firm.payees)
    if not trusted:                                      # «expected» still leaves the stop sign and remembers no account
        assert firm.answer(row) == 0 and firm.payees[REAL]["ibans"] == []
        assert any("STOP" in t and "Pay " in t for t in firm.tasks())


def test_two_accounts_a_person_confirmed_go_through(firm):
    firm.bill("D-11", 121.0, REAL, GOOD, "2026-11-09")
    old(firm, **{REAL: dict(supplier=NAME, trusted=True, source="the manager", ibans=[GOOD, BAD], confirmed=[BAD, GOOD])})
    row = firm.bill("D-14", 90.0, REAL, [GOOD, BAD])
    assert row["Status"].startswith("To pay") and "⚠" not in str(row["Comment"] or "")


def test_a_paid_document_with_two_accounts_gives_no_trust(firm):
    row = firm.bill("D-11", 121.0, HIGH, [BAD, GOOD], "2026-11-09")
    assert row["Status"].startswith("Paid")
    assert not (firm.payees.get(HIGH) or {}).get("trusted") and BAD not in json.dumps(firm.payees)


def test_accounts_are_read_one_by_one():
    assert inv.accounts(" ".join(GOOD[i:i + 4] for i in range(0, len(GOOD), 4))) == [GOOD]
    assert inv.accounts([GOOD, GOOD.lower(), None]) == [GOOD] and inv.accounts(None) == []
