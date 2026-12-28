# -*- coding: utf-8 -*-
"""Payment gateways (scripts/gateways.py): offline checks on FICTIONAL data (tests/fixtures/gateways, built at test time).
Mail is a folder of .eml files (INBOX + Spam), the bank statement is a CSV (and a Swedbank-like PDF when pypdf and
reportlab are installed), notices go to an outbox folder — nothing is sent, no network, no link is opened."""
import glob
import os
import shutil
import sys

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FX = os.path.join(ROOT, "tests", "fixtures", "gateways")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, FX)
import gateways as gw  # noqa: E402
import make_gateway_fixtures as make_fixtures  # noqa: E402

CFG = """company: {name: "Demo SIA (TEST · FICTIONAL)", language: en, timezone: Europe/Riga}
mail: {user: office@demo-sia.example.com, manager_address: boss@demo-sia.example.com}
documents: {legal_name: "Demo SIA (TEST · FICTIONAL)", reg_no: "40000000077", vat_no: "LV40000000077", address: "Parauga iela 1, Riga (FICTIONAL)"}
invoices: {folder: "INBOX_DIR", our_iban: "IBAN", ray: L7}
gateways: {enabled: true, notify: mail, out: "OUT_DIR", act_days: 30, card_days: 120}
"""


@pytest.fixture
def world(tmp_path):
    fx = make_fixtures.main(str(tmp_path / "fx"))
    base = tmp_path / "base.xlsx"
    shutil.copy(os.path.join(ROOT, "templates", "floktron_base_empty.xlsx"), base)
    wb = openpyxl.load_workbook(base)
    ws = wb["Invoices"]
    ws.append(["TINV-0001", "2026-11-20", "SIA TEST Veikals (FICTIONAL)", "LV40000000011", "Invoice", "TV-1001", "2026-11-10", "", 24.79, 5.21,
               30.0, "EUR", "card", "Paid 10.11.2026", "10.11.2026 · 30.00 · TEST VEIKALS · name + amount + date", "", "Office", "TEST/TV-1001.pdf",
               "000000000000", "", "no", "TEST"])
    wb.save(base)
    cfg = tmp_path / "config.yaml"
    cfg.write_text(CFG.replace("INBOX_DIR", (tmp_path / "inbox").as_posix()).replace("OUT_DIR", (tmp_path / "gw").as_posix()).replace("IBAN", make_fixtures.IBAN),
                   encoding="utf-8")

    def run(statements="statements_csv", *extra):
        args = ["--config", str(cfg), "--base", str(base), "--mail-folder", os.path.join(fx, "mail"), "--statements", os.path.join(fx, statements),
                "--outbox", str(tmp_path / "out"), "--today", "2026-11-23", "--test", *extra]
        assert gw.main(args) == 0
        wb = openpyxl.load_workbook(base)
        rows = [dict(zip(gw.HEAD, r)) for r in wb[gw.SHEET].iter_rows(min_row=2, values_only=True)]
        tasks = [r for r in wb["Tasks"].iter_rows(min_row=2, values_only=True) if r[0]]
        return rows, tasks

    return dict(tmp=tmp_path, run=run, fx=fx)


def by(rows, word):
    return [r for r in rows if word.lower() in str(r["Seller"]).lower()]


def test_receipts_from_mail(world):
    rows, tasks = world["run"]()
    a = by(rows, "Cloudnote")
    assert len(a) == 1 and a[0]["Document"] == "PDF from the message"            # the copy in Spam is not counted twice
    assert "2026-11-03_TEST_Cloudnote_Ltd_24.20EUR.pdf" in a[0]["File"]
    assert os.path.exists(os.path.join(world["tmp"], "inbox", a[0]["File"]))    # → the usual invoice check
    b = by(rows, "Pixelforge")
    assert b and "Spam" in b[0]["Source"] and b[0]["Amount"] == 20.0 and b[0]["Currency"] == "USD"
    assert "Business invoice needed" in b[0]["Status"] and b[0]["Document"].startswith("copy of the message")
    assert "invoice.stripe.com" in b[0]["How to get the business invoice"] and "pixelforge-test" not in b[0]["How to get the business invoice"]
    assert "Add VAT" in by(rows, "Formwise")[0]["How to get the business invoice"]
    assert by(rows, "Iconkit")[0]["Gateway"] == "Lemon Squeezy"
    e = by(rows, "Notely")
    assert e and e[0]["Gateway"] == "Apple" and e[0]["Amount"] == 4.99 and "reportaproblem" in e[0]["How to get the business invoice"]
    assert by(rows, "Scanly")[0]["Gateway"] == "Google Play"
    assert not [r for r in rows if "What's new" in str(r["Comment"])]           # gateway news is not a payment
    assert not by(rows, "Paraugs")                                               # an ordinary invoice stays with mail watch
    h = [r for r in rows if str(r["Status"]).startswith("⚠")]
    assert len(h) == 1 and not h[0]["How to get the business invoice"] and not h[0]["Payment in statement"]
    req = glob.glob(os.path.join(world["tmp"], "gw", "requests", "*.txt"))
    assert len(req) == 3                                                         # Stripe, Paddle, Lemon — none for Apple / Google
    assert all("DRAFT — not sent" in open(p, encoding="utf-8").read() for p in req)
    assert all(str(t[3]).startswith("TEST:") and t[2] == "L7" for t in tasks if str(t[0]).startswith("TG"))


def test_card_payments_csv(world):
    rows, tasks = world["run"]()
    assert "24.20 EUR" in by(rows, "Cloudnote")[0]["Payment in statement"]
    assert by(rows, "Formwise")[0]["Charged EUR"] == 15.0 and by(rows, "Notely")[0]["Charged EUR"] == 4.99
    assert by(rows, "Scanly")[0]["Charged EUR"] == 2.99
    v = by(rows, "VECTORLY")
    assert v and "internal act" in v[0]["Status"]                                # 59 days without a document
    assert not by(rows, "VEIKALS")                                               # already in the sheet Invoices
    assert not by(rows, "Paraugs Būve")                                          # a transfer is not a card payment
    acts = glob.glob(os.path.join(world["tmp"], "gw", "acts", "*"))
    if acts:  # reportlab installed
        assert "VECTORLY" in acts[0]
    assert any("internal acts" in str(t[3]) for t in tasks)


def test_notice_and_rerun(world):
    rows, tasks = world["run"]()
    out = world["tmp"] / "out"
    notes = [open(out / f, encoding="utf-8").read() for f in sorted(os.listdir(out))]
    assert len(notes) == 1 and "card payments" in notes[0] and "Pixelforge" in notes[0]
    rows2, tasks2 = world["run"]()
    assert len(rows2) == len(rows) and len(tasks2) == len(tasks)                 # safe to run again


def test_dry_run_writes_nothing(world):
    gw.main(["--config", str(world["tmp"] / "config.yaml"), "--base", str(world["tmp"] / "base.xlsx"), "--mail-folder",
             os.path.join(world["fx"], "mail"), "--statements", os.path.join(world["fx"], "statements_csv"), "--today", "2026-11-23",
             "--dry-run"])
    assert gw.SHEET not in openpyxl.load_workbook(world["tmp"] / "base.xlsx").sheetnames
    assert not os.path.exists(world["tmp"] / "inbox")


def test_card_payments_pdf_foreign_currency(world):
    pytest.importorskip("pypdf")
    pytest.importorskip("reportlab")
    rows, _ = world["run"]("statements_pdf")
    b = by(rows, "Pixelforge")[0]
    assert b["Charged EUR"] == 18.89 and "fee 0.46" in b["Payment in statement"]   # 20.00 USD → 18.89 EUR
    assert by(rows, "Iconkit")[0]["Charged EUR"] == 8.47
    n = by(rows, "NAME-CHEAP")
    assert n and n[0]["Currency"] == "USD" and n[0]["Charged EUR"] == 5.75 and "find the receipt" in n[0]["Status"]
    assert os.path.exists(os.path.join(world["tmp"], "inbox", b["File"]))       # PDF copy of the message


def test_disabled_does_nothing(tmp_path):
    cfg = tmp_path / "c.yaml"
    cfg.write_text("gateways: {enabled: false}\n", encoding="utf-8")
    assert gw.main(["--config", str(cfg), "--base", str(tmp_path / "none.xlsx")]) == 0


# ---------------------------------------------------------------- the document comes in a later run
@pytest.fixture
def later(tmp_path):
    """An empty base, a CSV statement and a mailbox that grow between the runs."""
    base, mail, stm = tmp_path / "base.xlsx", tmp_path / "mail", tmp_path / "stm"
    shutil.copy(os.path.join(ROOT, "templates", "floktron_base_empty.xlsx"), base)
    (mail / "INBOX").mkdir(parents=True)
    stm.mkdir()
    cfg = tmp_path / "config.yaml"
    cfg.write_text(CFG.replace("INBOX_DIR", (tmp_path / "inbox").as_posix()).replace("OUT_DIR", (tmp_path / "gw").as_posix()).replace("IBAN", make_fixtures.IBAN),
                   encoding="utf-8")

    class World:
        def pay(self, *lines):
            rows = [f"{d};{who};-{amt};card payment TEST;D" for d, who, amt in lines]
            (stm / "statement.csv").write_text("Date;Counterparty;Amount;Details;D/K\n" + "\n".join(rows) + "\n", encoding="utf-8")

        def paddle(self, name, day, seller, total, **kw):
            make_fixtures.mail(str(tmp_path), name, "INBOX", '"Paddle.com" <help@paddle.com>', f"Your receipt for {seller}", (11, day, 9, 0),
                               f"Seller: {seller}\nOrder ID {name}-55\nTotal €{total}\nView receipt: https://my.paddle.com/receipt/{name}\n", **kw)

        def run(self, today="2026-11-23", *extra):
            assert gw.main(["--config", str(cfg), "--base", str(base), "--mail-folder", str(mail), "--statements", str(stm),
                            "--outbox", str(tmp_path / "out"), "--today", today, *extra]) == 0
            wb = openpyxl.load_workbook(base)
            rows = [dict(zip(gw.HEAD, r)) for r in wb[gw.SHEET].iter_rows(min_row=2, values_only=True)] if gw.SHEET in wb.sheetnames else []
            return rows, [r for r in wb["Tasks"].iter_rows(min_row=2, values_only=True) if r[0]]

        def edit(self, fn):
            wb = openpyxl.load_workbook(base)
            fn(wb)
            wb.save(base)

        def invoice(self, num, total, paid, file=""):
            head = [c.value for c in openpyxl.load_workbook(base)["Invoices"][1]]
            x = {"ID": num, "Total": total, "Currency": "EUR", "Payment in statement": paid, "File": file}
            self.edit(lambda wb: wb["Invoices"].append([x.get(k) for k in head]))

    return World()


def card(rows, word):
    return [r for r in rows if str(r["Source"]).startswith("statement") and word.lower() in r["Seller"].lower()]


def task(tasks, word):
    return [t for t in tasks if word in str(t[3])]


FORMWISE, ICONKIT = ("12.11.2026", "PADDLE.NET* FORMWISE", "15.00"), ("14.11.2026", "PADDLE.NET* ICONKIT", "9.00")


def test_receipt_in_the_next_run_closes_the_row_and_the_task(later):
    later.pay(FORMWISE)
    rows, tasks = later.run()
    assert card(rows, "formwise")[0]["Status"] == "Payment without a document — find the receipt"
    assert task(tasks, "Find the documents")[0][6] == "New"
    later.paddle("c1", 12, "Formwise", "15.00")
    later.run("2026-11-23", "--dry-run")
    rows, tasks = later.run()                                                    # the dry run before it changed nothing
    msg = [r for r in rows if str(r["Source"]).startswith("mail")][0]
    assert msg["Status"].endswith("· payment found")
    assert card(rows, "formwise")[0]["Status"] == f"Document found later: {msg['ID']}"
    find = task(tasks, "Find the documents")[0]
    assert find[6] == "Done" and "found later" in find[7]
    other = task(tasks, "Download the business invoices")[0]                     # same day, its own ID, still to do
    assert other[6] == "New" and other[0] != find[0]
    assert later.run() == (rows, tasks)                                          # nothing changes any more


def test_task_with_two_payments_waits_for_both(later):
    later.pay(FORMWISE, ICONKIT)
    later.run()
    later.paddle("c1", 12, "Formwise", "15.00")
    rows, tasks = later.run("2026-11-24")
    assert card(rows, "formwise")[0]["Status"].startswith("Document found later")
    assert card(rows, "iconkit")[0]["Status"].startswith("Payment without a document")
    assert task(tasks, "Find the documents")[0][6] == "New"
    later.paddle("c2", 14, "Iconkit", "9.00")
    _, tasks = later.run("2026-11-25")
    assert task(tasks, "Find the documents")[0][6] == "Done"


def test_document_from_the_sheet_invoices_and_a_draft_act(later):
    later.pay(FORMWISE)
    rows, tasks = later.run("2026-12-20")
    assert card(rows, "formwise")[0]["Status"].startswith("No document for 38 days") and task(tasks, "internal acts")[0][6] == "New"
    later.invoice("INV-0007", 15.0, "12.11.2026 · 15.00 · FORMWISE")
    rows, tasks = later.run("2026-12-21")
    assert card(rows, "formwise")[0]["Status"] == "Document found later: INV-0007 · the draft act is not needed"
    assert task(tasks, "internal acts")[0][6] == "Done"


def test_a_decision_of_a_person_stays(later):
    later.pay(FORMWISE, ICONKIT)
    later.run()

    def press(wb):
        for r in wb[gw.SHEET].iter_rows(min_row=2):
            if "FORMWISE" in r[5].value:
                r[14].value = "Not needed (Telegram ⛔)"
    later.edit(press)
    later.paddle("c1", 12, "Formwise", "15.00")
    rows, tasks = later.run("2026-11-24")
    assert card(rows, "formwise")[0]["Status"] == "Not needed (Telegram ⛔)" and task(tasks, "Find the documents")[0][6] == "New"
    later.paddle("c2", 14, "Iconkit", "9.00")
    rows, tasks = later.run("2026-11-25")
    assert card(rows, "formwise")[0]["Status"] == "Not needed (Telegram ⛔)"
    assert task(tasks, "Find the documents")[0][6] == "Done"                     # one decided, one found


def test_a_task_closed_by_a_person_stays(later):
    later.pay(FORMWISE)
    later.run()

    def cancel(wb):
        for r in wb["Tasks"].iter_rows(min_row=2):
            if r[0].value:
                r[6].value = "Cancelled"
    later.edit(cancel)
    later.paddle("c1", 12, "Formwise", "15.00")
    _, tasks = later.run("2026-11-24")
    assert task(tasks, "Find the documents")[0][6:8] == ("Cancelled", None)


def test_one_document_closes_one_of_two_equal_payments(later):
    later.pay(("14.11.2026", "PADDLE.NET* FORMWISE", "15.00"), FORMWISE)
    later.run()
    later.paddle("c1", 12, "Formwise", "15.00", pdf=("Receipt.pdf", "TEST"))
    rows, tasks = later.run("2026-11-24")
    st = {r["Paid on"]: r["Status"] for r in card(rows, "formwise")}
    assert st["2026-11-12"].startswith("Document found later") and st["2026-11-14"].startswith("Payment without a document")
    # the PDF of the same message becomes a row of the sheet Invoices: still one document
    file = [r for r in rows if str(r["Source"]).startswith("mail")][0]["File"]
    later.invoice("INV-0001", 15.0, "12.11.2026 · 15.00 · FORMWISE", file)
    rows, tasks = later.run("2026-11-25")
    assert {r["Paid on"]: r["Status"] for r in card(rows, "formwise")} == st
    assert task(tasks, "Find the documents")[0][6] == "New"


def test_receipt_first_statement_later(later):
    later.paddle("c1", 12, "Formwise", "15.00")
    rows, _ = later.run()
    assert not rows[0]["Payment in statement"]
    later.pay(FORMWISE)
    rows, _ = later.run("2026-11-24")
    assert len(rows) == 1 and rows[0]["Charged EUR"] == 15.0 and rows[0]["Status"].endswith("· payment found")


# ---------------------------------------------------------------- Revolut (the letter is built from the list of its contents in
# Revolut's help: payment reference, trading name, amount, payment method, date, link to the receipt page)
def revolut(tmp, name, subject, body, frm='"Revolut" <no-reply@revolut.com>'):
    make_fixtures.mail(str(tmp), name, "R", frm, subject, (11, 12, 9, 0), body)
    raw = (tmp / "mail" / "R" / f"{name}.eml").read_bytes()
    return gw.analyse(raw, "INBOX", make_fixtures.TZ, None)


REV_BODY = ("Merchant: TEST Tilehouse (FICTIONAL)\nAmount paid €48.40\nPayment reference: TEST-9f8e\nPayment method: Visa ending in 1234\n"
            "View receipt: https://checkout.revolut.com/test/receipt\n")


def test_revolut_receipt_of_a_merchant(tmp_path):
    m = revolut(tmp_path, "r1", "Your receipt from TEST Tilehouse", REV_BODY)
    assert (m["gw"], m["seller"], m["amount"], m["cur"], m["fake"]) == ("Revolut", "TEST Tilehouse", 48.4, "EUR", "")
    assert m["portal"].startswith("https://checkout.revolut.com/")
    import datetime as dt
    t = dict(key="k", date=dt.date(2026, 11, 12), orig=48.4, cur="EUR", eur=48.4, fee=0.0, desc="TILEHOUSE*TEST RIGA")
    assert gw.match_cards([t], [m], [])["k"][1] is m                             # by the seller's name in the statement
    assert not gw.match_cards([dict(t, desc="REVOLUT**1234 DUBLIN")], [dict(m, seller="Revolut")], [])   # a top-up of a card


@pytest.mark.parametrize("subject,body", [
    ("You sent €48.40 to TEST Person", "Payment reference: TEST\nReceipt\nAmount paid €48.40\n"),
    ("Your top-up receipt", "Total €48.40\nPayment method: Visa ending in 1234\n"),
    ("Card payment", "You paid €48.40 at TEST Tilehouse\nhttps://apps.apple.com/app/test\n"),
    ("Refund receipt", "Payment reference: TEST\nTotal €48.40\n"),
])
def test_revolut_letters_about_the_own_account_are_not_documents(tmp_path, subject, body):
    assert revolut(tmp_path, "r2", subject, body) is None


def test_revolut_payment_request_and_look_alike(tmp_path):
    ask = "Invoice 77\nTotal €48.40\nPay here: https://checkout.revolut.com/payment-link/test\n"
    assert revolut(tmp_path, "r3", "Invoice 77", ask, '"TEST Tilehouse" <office@tilehouse-test.example>') is None   # not paid yet
    bad = revolut(tmp_path, "r4", "Your receipt", REV_BODY, '"Revolut" <billing@revolut-test.example>')
    assert bad["fake"].startswith("⚠") and not bad["portal"]


def named_pdf(tmp, name, *files):
    """Attachments of a letter made by the fixtures are replaced: [(file name, content)]."""
    import email
    from email import policy
    p = os.path.join(tmp, "mail", "INBOX", name + ".eml")
    with open(p, "rb") as f:
        m = email.message_from_bytes(f.read(), policy=policy.default)
    for fn, data in files:
        m.add_attachment(data, maintype="application", subtype="pdf", filename=fn)
    with open(p, "wb") as f:
        f.write(bytes(m))


def test_a_file_only_named_pdf_is_not_saved_and_the_payment_stays_without_a_document(later, tmp_path):
    later.pay(FORMWISE)
    later.paddle("p1", 12, "Formwise", "15.00")
    named_pdf(tmp_path, "p1", ("Receipt-1.pdf", b"MZ\x90\x00 TEST"))
    for _ in range(2):                                                           # the next run says the same
        rows, tasks = later.run()
        msg = [r for r in rows if str(r["Source"]).startswith("mail")][0]
        assert msg["Document"] == "—" and not msg["File"] and "named PDF but not a PDF, not saved: Receipt-1.pdf" in msg["Status"]
        assert card(rows, "formwise")[0]["Status"] == "Payment without a document — find the receipt"
        assert len(task(tasks, "its attachment is named PDF but is not one")) == 1
        assert not glob.glob(str(tmp_path / "inbox" / "**" / "*.pdf"), recursive=True)


def test_a_real_pdf_beside_a_false_one_is_saved_and_finds_its_payment_later(later, tmp_path):
    later.paddle("p2", 12, "Formwise", "15.00")
    named_pdf(tmp_path, "p2", ("Receipt-2.pdf", b"\r\n\xef\xbb\xbf%PDF-1.4 TEST"), ("Terms.pdf", b"<html>TEST</html>"))
    rows, _ = later.run()
    assert rows[0]["Status"].startswith("PDF →") and rows[0]["Status"].endswith("not saved: Terms.pdf")
    assert len(glob.glob(str(tmp_path / "inbox" / "**" / "*.pdf"), recursive=True)) == 1
    later.pay(FORMWISE)
    rows, _ = later.run()
    assert not card(rows, "formwise") and rows[0]["Status"].endswith("· payment found")
