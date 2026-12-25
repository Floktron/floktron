# -*- coding: utf-8 -*-
"""«👀 Payments to look at» (scripts/payment_watch.py, docs/PAYMENT_WATCH.md): asked, never blocked; in order — silence.
TEST · FICTIONAL — a fictional company, fictional people and sellers; no network."""
import datetime
import os
import stat
import sys

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import payment_watch as PW  # noqa: E402
import receipts as RC  # noqa: E402
from test_receipts import cfg, feed, hand_in, serve  # noqa: E402,F401

TODAY = datetime.date.today()
AGO = lambda n: (TODAY - datetime.timedelta(days=n)).isoformat()  # noqa: E731


@pytest.fixture
def pw(cfg, tmp_path):  # noqa: F811
    cfg["payment_watch"] = {"enabled": True, "big_from": 1000}
    d = tmp_path / "statements"
    d.mkdir()

    def run(rows, inv=(), name="s.csv", today=None):
        (d / name).write_text("Date;Beneficiary;Amount;Currency;Details;D/K\n" + "".join(f"{a};{b};{c};{e};{f};D\n" for a, b, c, e, f in rows), encoding="utf-8")
        base = tmp_path / "base.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Invoices"
        ws.append(["ID", "Total", "Payment in statement", "File"])
        for r in inv:
            ws.append(list(r) + [""])
        wb.save(base)
        return PW.scan(cfg, str(d), str(base), today)
    return cfg, run


BOAT = (AGO(1), "LAIVU NOMA TEST", "1500.00", "EUR", "card purchase")


def test_a_boat_is_asked_about_at_once_and_told_quietly(pw):
    c, run = pw
    assert run([BOAT]) == {"n": 1, "open": 1, "new": 1}
    r = PW.questions(c)[0]
    assert PW.reasons(r) == ["kind:leisure"] and [x["seller"] for x in PW.large(c)] == ["LAIVU NOMA TEST"]
    for who in ("boss", "acc"):
        line = C.feed(c, who)[0]
        assert line["go"] == PW.URL and "LAIVU" not in str(line) and "1500" not in str(line)
    assert not feed(c, "w1") and not feed(c, "lead1")
    n = len(feed(c, "boss"))
    assert run([BOAT])["new"] == 0 and len(feed(c, "boss")) == n                    # said once


def test_in_order_is_silence(pw):
    c, run = pw
    d = datetime.date.today() - datetime.timedelta(days=9)
    rows = [(AGO(9), "Buildmart TEST", "210.00", "EUR", "card purchase"), (AGO(9), "Anna TEST", "1200.00", "EUR", "darba alga par novembri"),
            (AGO(9), "Valsts budžets", "300.00", "EUR", "PVN nodoklis"), (AGO(1), "Unknown Seller TEST", "20.00", "EUR", "card purchase")]
    assert run(rows, [("INV-1", 210.0, f"{d:%d.%m.%Y} · 210.00 EUR")])["open"] == 0 and not feed(c, "boss")
    assert [r["seller"] for r in PW.large(c)] == ["Anna TEST"]                       # large — only marked


def test_no_document_after_some_days_and_the_document_found_later(pw):
    c, run = pw
    rows = [(AGO(5), "Unknown Seller TEST", "20.00", "EUR", "card purchase"), (AGO(5), "Unknown Seller TEST", "20.00", "EUR", "card purchase")]
    assert run(rows)["open"] == 2 and PW.reasons(PW.questions(c)[0]) == ["doc"]
    d = datetime.date.today() - datetime.timedelta(days=5)
    assert run(rows, [("INV-1", 20.0, f"{d:%d.%m.%Y} · 20.00 EUR")])["open"] == 1     # one document covers one payment
    assert run(rows, [("INV-1", 20.0, f"{d:%d.%m.%Y}"), ("INV-2", 20.0, f"{d:%d.%m.%Y}")])["open"] == 0


def test_an_open_question_is_read_on_after_the_window(pw):
    c, run = pw
    old = (AGO(44), "Unknown Seller TEST", "20.00", "EUR", "card purchase")
    assert run([old, (AGO(80), "Too Old TEST", "30.00", "EUR", "card purchase")])["n"] == 1
    d = TODAY - datetime.timedelta(days=44)
    assert run([old], [("INV-1", 20.0, f"{d:%d.%m.%Y}")], today=TODAY + datetime.timedelta(days=30))["open"] == 0


def test_a_confirmed_receipt_answers(pw):
    c, run = pw
    rid = hand_in(c, amount="42,00", cat="food")
    day = RC.get(c, rid)["day"]
    rows = [(day, "SUPERMARKET TEST", "42.00", "EUR", "card purchase")]
    assert run(rows)["open"] == 1                                                    # handed in, nobody has confirmed it yet
    assert RC.act(c, "lead1", rid, "ok") == ""
    assert run(rows)["open"] == 0


def test_answers_personal_back_undo(pw):
    c, run = pw
    P = C.people(c)
    run([BOAT])
    i = PW.questions(c)[0]["id"]
    assert PW.act(c, P["boss"], {"id": i, "op": "back"})[0] == 409
    assert PW.act(c, P["boss"], {"id": i, "op": "personal"})[0] == 200
    assert PW.act(c, P["acc"], {"id": i, "op": "ok"})[0] == 409                      # answered already — not overwritten
    assert run([BOAT])["open"] == 0 and len(PW.personal(c)) == 1
    assert PW.act(c, P["acc"], {"id": i, "op": "back"})[0] == 200 and not PW.personal(c)
    assert PW.act(c, P["acc"], {"id": i, "op": "undo"})[0] == 200 and len(PW.questions(c)) == 1
    for bad in ({"id": i, "op": "pay"}, {"id": "x' OR 1=1 --", "op": "ok"}, {}):
        assert PW.act(c, P["boss"], bad)[0] == 400


def test_ok_is_quiet_until_a_new_reason(pw):
    c, run = pw
    run([BOAT])
    assert PW.act(c, C.people(c)["boss"], {"id": PW.questions(c)[0]["id"], "op": "ok"})[0] == 200
    assert run([BOAT])["open"] == 0
    later = run([BOAT], today=TODAY + datetime.timedelta(days=5))                    # the document has not come: another question, asked once
    assert later["open"] == 1 and PW.reasons(PW.questions(c)[0]) == ["doc"]
    assert PW.act(c, C.people(c)["boss"], {"id": PW.questions(c)[0]["id"], "op": "ok"})[0] == 200
    assert run([BOAT], today=TODAY + datetime.timedelta(days=6))["open"] == 0


def test_always_for_this_seller(pw):
    c, run = pw
    two = [BOAT, (AGO(2), "LAIVU NOMA TEST", "90.00", "EUR", "card purchase")]
    assert run(two)["open"] == 2
    i = PW.questions(c)[0]["id"]
    assert PW.act(c, C.people(c)["acc"], {"id": i, "op": "always"})[0] == 200 and not PW.questions(c)
    assert run(two + [(AGO(0), "LAIVU NOMA TEST", "70.00", "EUR", "card purchase"), (AGO(0), "LAIVU NOMA OTHER", "70.00", "EUR", "card purchase")])["open"] == 1
    PW.act(c, C.people(c)["acc"], {"id": i, "op": "undo"})
    run(two)
    assert [r["seller"] for r in PW.questions(c)].count("LAIVU NOMA TEST") == 2      # asked again, and the seller is not remembered any more


def test_the_answer_goes_with_the_payment_to_another_file(pw):
    c, run = pw
    run([BOAT])
    PW.act(c, C.people(c)["boss"], {"id": PW.questions(c)[0]["id"], "op": "ok"})
    assert run([(BOAT[0], "Laivu noma TEST SIA", "1500.00", "EUR", "card 1234")])["open"] == 0
    assert len(PW._q(c, "SELECT * FROM pay")) == 1


@pytest.mark.parametrize("text,kind", [
    ("LAIVU NOMA TEST", "leisure"), ("Прокат лодок ТЕСТ", "leisure"), ("Spa Hotel", "beauty"), ("SPAR TEST", ""), ("Spare parts", ""), ("Zoologs", ""),
    ("VW Golf serviss", ""), ("Kinoteātris", "leisure"), ("Darba apģērbi TEST", ""), ("Apģērbi TEST", "clothes"), ("Rimini Tiles", ""), ("RIMI 12", "grocery"),
    ("Veterinārā klīnika", "animals"), ("Steam cleaning TEST", ""), ("Салон красоты", "beauty"), ("", ""), ("Buildmart TEST", "")])
def test_kinds(text, kind):
    assert PW.kind_of(text, PW.pcfg({})) == kind


def test_the_company_says_what_fits(pw):
    p = lambda **k: PW.pcfg({"payment_watch": k})  # noqa: E731
    assert PW.kind_of("LAIVU NOMA TEST", p(fits=["leisure"])) == "" and PW.kind_of("LAIVU NOMA TEST", p(ok_words=["laivu noma"])) == ""
    assert PW.kind_of("Souvenir TEST", p(ask_words=["souvenir"])) == "own"
    assert PW.pcfg({"payment_watch": {"big_from": "x", "fits": ["no"], "days": -5}}) == dict(PW.pcfg({}), days=1)


def test_the_limit_is_the_managers(pw):
    c, run = pw
    P = C.people(c)
    run([(AGO(1), "Buildmart TEST", "150.00", "EUR", "card purchase"), (AGO(1), "Buildmart TEST", "149.99", "EUR", "card purchase")])
    assert not PW.large(c) and PW.act(c, P["acc"], {"op": "limit", "v": "150"})[0] == 403
    assert PW.act(c, P["boss"], {"op": "limit", "v": "150"})[0] == 200 and len(PW.large(c)) == 1 and not PW.questions(c)
    for bad in ("", "-1", "1e5", "9999999", "٣", None):
        assert PW.act(c, P["boss"], {"op": "limit", "v": bad})[0] == 400
    assert PW.act(c, P["boss"], {"op": "limit", "v": 0})[0] == 200 and not PW.large(c)


def test_page_who_sees_and_the_home_page(pw, monkeypatch):
    c, run = pw
    c["channels"]["people"]["asst"] = {"name": "Assistant TEST", "channel": "web", "chat": True, "accountant": True, "acc_level": 1, "reports_to": "boss"}
    PW.TC.sync(c)
    run([(AGO(1), "LAIVU NOMA <b>x</b>", "1500.00", "EUR", "card purchase")])
    srv, req = serve(c, monkeypatch)
    try:
        for who in ("w1", "lead1", "asst", "out"):
            assert req("GET", PW.URL, who)[0] == 404 and req("POST", PW.URL + "/act", who, {"op": "limit", "v": 1})[0] == 404
        body = req("GET", PW.URL, "acc")[1].decode()
        assert "LAIVU NOMA &lt;b&gt;x" in body and "<b>x</b>" not in body and 'id="pwlv"' not in body and "1,500" not in body
        assert 'id="pwlv"' in req("GET", PW.URL, "boss")[1].decode()
        assert f'href="{PW.URL}" class="hot"><b>1</b>' in req("GET", "/m/books", "boss")[1].decode()
        home = req("GET", "/m", "boss")[1].decode()
        assert '<span id="fkwz">1</span>' in home and f'class="card" href="{PW.URL}"' in home and PW.TX["en"]["line"] in home
        assert PW.URL not in req("GET", "/m", "w1")[1].decode()
        sig = CW.page_sig(c, C.people(c)["boss"])
        i = PW.questions(c)[0]["id"]
        assert req("POST", PW.URL + "/act", "boss", {"id": i, "op": "ok"}, headers={"Origin": "https://evil.example"})[0] == 403
        assert req("POST", PW.URL + "/act", "boss", raw=b"[]")[0] == 400
        assert req("POST", PW.URL + "/act", "boss", {"id": i, "op": "ok"})[0] == 200
        home = req("GET", "/m", "boss")[1].decode()
        assert '<span id="fkwz">0</span>' in home and PW.TX["en"]["line"] not in home and CW.page_sig(c, C.people(c)["boss"]) != sig
        c["payment_watch"]["enabled"] = False
        assert req("GET", PW.URL, "boss")[0] == 404 and PW.URL not in req("GET", "/m/books", "boss")[1].decode()
    finally:
        srv.shutdown()


def test_no_second_signal_about_a_document_when_gateways_ask(pw):
    c, run = pw
    c["gateways"] = {"enabled": True}
    r = run([(AGO(5), "Unknown Seller TEST", "20.00", "EUR", "card purchase")])
    assert (r["open"], r["new"]) == (1, 0) and not feed(c, "boss")


def test_off_by_default_and_file_rights(cfg, pw, tmp_path):  # noqa: F811
    c, run = pw
    run([BOAT])
    if os.name != "nt":
        assert stat.S_IMODE(os.stat(os.path.join(C.data_dir(c), "payment_watch.db")).st_mode) == 0o600
    assert not PW.enabled({}) and not PW.enabled({"payment_watch": {"enabled": "yes"}}) and PW.card({}, {"manager": True, "id": "x"}) == ""
    assert {tuple(sorted(v)) for v in PW.TX.values()} == {tuple(sorted(PW.TX["en"]))}
    assert all(set(v["kind"]) == set(PW.KINDS) | {"own"} for v in PW.TX.values())


def test_one_card_for_one_seller(pw):
    c, run = pw
    u = C.people(c)["boss"]
    assert run([(AGO(5 + n), f"RIDE.TEST/R/26112{n}", "7.00", "EUR", "card purchase") for n in range(4)] + [BOAT, (AGO(5), "Other TEST", "3.00", "EUR", "card purchase")])["open"] == 6
    g = PW.groups(c)
    assert sorted(len(x) for x in g) == [1, 1, 4] and PW.reasons(g[0][0]) == ["kind:leisure"] and PW.waiting(c, u) == 3
    ride = next(x for x in g if len(x) == 4)[0]["id"]
    html = PW.page(c, u)
    assert "4 payments" in html and "28.00" in html
    assert PW.act(c, u, {"id": ride, "op": "all"})[0] == 200 and PW.waiting(c, u) == 2
    assert PW.act(c, u, {"id": ride, "op": "all"})[0] == 409


def test_seller_key():
    assert PW.key_of("BOLT.EU/R/2611281147 10134") == PW.key_of("BOLT.EU/ R/2612021717") == "bolt eu"
    assert PW.key_of("SIA 4shop TEST") == "4shop" and PW.key_of("SIA Alpha TEST") != PW.key_of("SIA Beta TEST") and PW.key_of("") == ""
    assert PW.seller_of("44 PHONE TEST SIA LV00TEST0000000000000 Bill 1") == "PHONE TEST SIA"


def test_the_bank_file_without_a_header(pw, tmp_path):
    import invoices as IV
    d = datetime.date.today()
    row = lambda *a: ";".join(f'"{x}"' for x in a)  # noqa: E731
    A, D = "LV00TEST0000000000000", f"{d:%d.%m.%Y}"
    f = tmp_path / "statement.csv"
    f.write_bytes("\r\n".join([
        row(A, "10", D, "", "Opening balance", "235,63", "EUR", "K", "", "AS", "", ""),
        row(A, "20", D, "", "PIRKUMS 0000******0000 " + AGO(2)[8:] + "." + AGO(2)[5:7] + "." + AGO(2)[:4] + " 1 015.00 EUR (1) LAIVU NOMA TEST   Riga", "1015,00", "EUR", "D", "1", "CTX", "", ""),
        row(A, "20", D, "Anna TEST | X | LV1", "Aizdevums saskaņā ar līgumu", "70,00", "EUR", "K", "2", "INB", "", ""),
        row(A, "20", D, "Zaļā TEST SIA | X | LV2", "Rēķins 1", "43,56", "EUR", "D", "3", "IZP", "", ""),
        row(A, "20", D, "", "Komisija", "0,57", "EUR", "D", "3", "KOM", "", "")]).encode("cp1257"))
    got = IV.read_csv(str(f))
    assert [(x["cp"], x["amount"], x["date"].isoformat()) for x in got] == [("LAIVU NOMA TEST Riga", 1015.0, AGO(2)), ("Zaļā TEST SIA", 43.56, d.isoformat())]


def test_money_that_came_in_is_not_a_payment(tmp_path):
    canvas = pytest.importorskip("reportlab.pdfgen.canvas")
    p = canvas.Canvas(str(tmp_path / "s.pdf"))
    p.setFont("Helvetica", 7)
    put = lambda x, y, s: p.drawString(x, y, s)  # noqa: E731
    put(60, 800, "IBAN: LV00TEST0000000000000 Account statement")
    put(468.1, 779, "Debit")
    put(519.2, 779, "Credit")
    for n, (y, amount, right) in enumerate(((745, "13.91", 513), (719, "150.00", 565), (690, "2 000.00", 565), (660, "12 000.00", 513))):
        put(56.7, y, f"20260617002791{n:02d}")
        p.drawRightString(right, y, amount)
    p.save()
    assert PW.money_in(str(tmp_path)) == {"2026061700279101", "2026061700279102"}
