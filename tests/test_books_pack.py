# -*- coding: utf-8 -*-
"""1.0.9 — the accountant's set: two levels, the export in three languages, «Month pack» with the VAT draft, the journal
of actions (scripts/books_pack.py, scripts/journal.py, docs/BOOKS.md, docs/JOURNAL.md).
TEST · FICTIONAL — a fictional company, fictional people and suppliers; no network."""
import datetime
import io
import os
import re
import sys
import zipfile

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import books as BK  # noqa: E402
import books_pack as BP  # noqa: E402
import channels as C  # noqa: E402
import invoices as INV  # noqa: E402
import invoices_page as IP  # noqa: E402
import journal as JN  # noqa: E402
import receipts as RC  # noqa: E402
import team as TM  # noqa: E402
import team_chat as TC  # noqa: E402
from test_receipts import cfg, hand_in, serve  # noqa: E402,F401

T = datetime.date.today()
M0 = (T.replace(day=1) - datetime.timedelta(days=1)).replace(day=1)        # the first day of the last month
D = lambda n: (M0 + datetime.timedelta(days=n)).isoformat()  # noqa: E731
OLD = (T - datetime.timedelta(days=200)).isoformat()
IBAN = "LV00TEST0000000000001"


def inv(**kw):
    r = {"ID": "INV-" + kw.get("Document no.", "x"), "Added": D(1), "Type": "Invoice", "Currency": "EUR", "Date": D(2)}
    r.update(kw)
    return r


ROWS = [
    inv(**{"Supplier": "FICTIONAL Wood TEST SIA", "Reg. / VAT no.": "LV40000000001", "Document no.": "W-1", "Net": 200.0, "VAT": 42.0, "Total": 242.0,
           "Status": f"Paid {M0 + datetime.timedelta(days=5):%d.%m.%Y}", "Payment in statement": f"05 242.00 FICTIONAL Wood {IBAN}", "Payment method": "transfer"}),
    inv(**{"Supplier": "FICTIONAL Wood TEST SIA", "Reg. / VAT no.": "LV40000000001", "Document no.": "W-2", "Net": 10.0, "VAT": 2.1, "Total": 12.1,
           "Status": "Not found in statement", "Date": D(3)}),
    inv(**{"Supplier": "FICTIONAL Cloud TEST Ltd", "Reg. / VAT no.": "IE0000000AA", "Document no.": "C-1", "Net": 100.0, "VAT": 0.0, "Total": 100.0,
           "Status": "Paid", "Payment method": "card"}),
    inv(**{"Supplier": "=HYPERLINK(\"http://x.test\") TEST", "Document no.": "K-1", "Total": 30.0, "Status": "Paid", "Payment method": "cash"}),
    inv(**{"Supplier": "FICTIONAL Wood TEST SIA", "Document no.": "CR-1", "Type": "Credit note", "Total": 20.0, "Status": "Paid"}),
    inv(**{"Supplier": "FICTIONAL Wood TEST SIA", "Document no.": "A-1", "Type": "Advance invoice", "Total": 50.0, "Status": "Closed by invoice W-1"}),
    inv(**{"Supplier": "FICTIONAL Wood TEST SIA", "Document no.": "O-1", "Type": "Order (not an invoice)", "Total": 5.0, "Status": "—"}),
    inv(**{"Supplier": "FICTIONAL New TEST SIA", "Document no.": "H-1", "Total": 77.0, "Status": "On hold · new supplier — expected?"}),
    inv(**{"Supplier": "FICTIONAL Old TEST SIA", "Document no.": "OLD-1", "Total": 9.0, "Status": "Paid", "Date": OLD, "File": "old.pdf"}),
    inv(**{"Supplier": "FICTIONAL Wood TEST SIA", "Document no.": "N-1", "Total": 8.0, "Status": "To pay by 31.12.2099", "Date": T.isoformat(), "File": "new.pdf"}),
]


def base(c):
    data = C.data_dir(c)
    os.makedirs(os.path.join(data, "invoices", "inbox"), exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append(INV.HEAD)
    for r in ROWS:
        ws.append([r.get(k, "") for k in INV.HEAD])
    wb.save(os.path.join(data, "floktron_base.xlsx"))
    for n in ("old.pdf", "new.pdf"):
        with open(os.path.join(data, "invoices", "inbox", n), "wb") as f:
            f.write(b"%PDF-1.4 TEST")
    return data


def helper(c):
    c["channels"]["people"]["acc1"] = {"name": "Marta TEST (fictional)", "channel": "web", "chat": True, "accountant": True, "acc_level": 1, "reports_to": "boss"}
    TC.sync(c)
    return C.people(c)


def sheets(raw):
    wb = openpyxl.load_workbook(io.BytesIO(raw))
    return {ws.title: [[x for x in row] for row in ws.iter_rows(values_only=True)] for ws in wb.worksheets}


def test_two_levels(cfg):  # noqa: F811
    P = helper(cfg)
    assert IP.level(P["acc"]) == 2 and IP.level(P["acc1"]) == 1 and IP.level(P["boss"]) == 2 and IP.level(dict(P["boss"], acc_level=1)) == 2
    assert BP.can(P["acc"]) and BP.can(P["boss"]) and not BP.can(P["acc1"]) and not BP.can(P["w1"])
    data = base(cfg)
    rs = IP.rows(IP.paths(cfg, data)[1])
    near = IP.for_user(P["acc1"], rs)
    assert "OLD-1" in [d["Document no."] for d in rs] and "OLD-1" not in [d["Document no."] for d in near] and len(IP.for_user(P["acc"], rs)) == len(rs)
    blob = " ".join(str(v) for d in near for v in d.values())
    assert IBAN not in blob and "LV…0001" in blob and IBAN in " ".join(str(v) for d in rs for v in d.values())
    a = hand_in(cfg, amount="6,00")                                           # an assistant sees, but does not refund
    assert RC.act(cfg, "lead1", a, "ok") == ""
    assert RC.accountants(cfg) == ["acc"] and RC.sees_all(cfg, "acc1") and RC.assistant(cfg, "acc1") and not RC.assistant(cfg, "acc")
    assert [r["id"] for r in RC.for_accountant(cfg, "acc1")] == [a] and RC.act(cfg, "acc1", a, "paid") != "" and RC.get(cfg, a)["state"] == "ok"
    RC._q(cfg, "UPDATE rc SET ts=ts-? WHERE id=?", (90 * 86400, a))
    assert RC.for_accountant(cfg, "acc1") == [] and [r["id"] for r in RC.for_accountant(cfg, "acc")] == [a]
    assert RC.file_of(cfg, "acc1", RC.get(cfg, a)["fid"]) is None and RC.file_of(cfg, "acc", RC.get(cfg, a)["fid"]) is not None
    del cfg["channels"]["people"]["acc"]                                      # no chief accountant — the manager refunds
    TC.sync(cfg)
    assert RC.accountants(cfg) == ["boss"]


def test_team_role_assistant():
    assert "assistant" in TM.ROLES
    for lang in ("en", "ru", "lv"):
        assert TM.TX[lang]["roles"]["assistant"] and TM.TX[lang]["roles"]["accountant"]


def test_rows_statuses_and_what_stays_out(cfg):  # noqa: F811
    data = base(cfg)
    a, b = hand_in(cfg, amount="18,84", day=D(4)), hand_in(cfg, amount="6,00", cat="tools", day=D(5))
    hand_in(cfg, amount="99,00", day=D(6))                                    # not confirmed — not in the table
    assert RC.act(cfg, "lead1", a, "ok") == "" and RC.act(cfg, "lead1", b, "ok") == "" and RC.act(cfg, "acc", a, "paid", {"part": "10,00", "text": "TEST"}) == ""
    _, name, A, B = BP.period({"p": "pm"})
    docs, claims, out = BP.rows(cfg, data, A, B)
    assert {r["num"]: r["k"] for r in docs} == {"W-1": "paid", "W-2": "due", "C-1": "paid", "K-1": "own", "CR-1": "credit", "A-1": "cancel"}
    by = {r["num"]: r for r in docs}
    assert by["W-1"]["basis"] == "b_bank" and by["W-1"]["pd"] == (M0 + datetime.timedelta(days=5)).isoformat() and by["C-1"]["basis"] == "b_card" and by["CR-1"]["sum"] == -20.0
    assert out == {"held": 1, "notinv": 1, "rc": 1, "pers": 0}
    assert [(r["k"], r["sum"], r["paid"]) for r in claims] == [("ch_paid", 18.84, 10.0), ("ch_ok", 6.0, None)]
    assert BP.summary(docs, claims) == [(M0.strftime("%Y-%m"), {"n": 5, "paid": 342.0, "due": 12.1, "own": 30.0, "credit": -20.0, "chn": 2, "ch": 24.84})]


def test_workbook_in_three_languages_and_never_a_formula(cfg):  # noqa: F811
    data = base(cfg)
    _, name, A, B = BP.period({"p": "pm"})
    docs, claims, out = BP.rows(cfg, data, A, B)
    for L, (s1, paid, unpaid) in {"en": ("Documents", "Paid", "Unpaid"), "lv": ("Dokumenti", "Apmaksāts", "Nav apmaksāts"), "ru": ("Документы", "Оплачен", "Не оплачен")}.items():
        raw = BP.xlsx(name, docs, claims, out, A, B, L)
        S = sheets(raw)
        assert list(S)[0] == s1 and len(S) == 4
        st = [r[9] for r in S[s1][1:]]
        assert paid in st and unpaid in st and len(S[s1][0]) == 13
        z = zipfile.ZipFile(io.BytesIO(raw))
        x = z.read("xl/worksheets/sheet1.xml").decode()
        assert "<f>" not in x and 't="inlineStr"' in x and "=HYPERLINK" in x            # the cell is text, not a formula
        assert "<v>242.0</v>" in x                                                       # a number stays a number
        notes = " ".join(str(r[0]) for r in list(S.values())[-1] if r[0])
        assert "1" in notes and BP.w("n_read", L) in notes
    for k, v in BP.W.items():                                                            # every line exists in every language
        assert len(v) == 3 and all(v), k
    assert set(BP.UI["ru"]) == set(BP.UI["en"]) == set(BP.UI["lv"])
    for bad in ("bank", "банк"):                                                         # a receipt is never called a bank payment here
        assert bad not in " ".join(BP.W[k][i].lower() for k in ("ch_ok", "ch_paid", "x_ch_ok", "x_ch_paid", "s_ch") for i in range(3))


def test_month_pack_and_vat_draft(cfg):  # noqa: F811
    data = base(cfg)
    cfg["company"]["country"] = "LV"
    cfg["invoices"] = {"our_vat": "LV40000000009", "our_iban": IBAN,
                       "vat_cards": [{"name": "FICTIONAL Cloud TEST Ltd", "country": "IE", "vat_no": "0000000AA", "rule": "rc", "match": ["fictional cloud"]},
                                     {"name": "broken", "rule": "anything"}]}
    assert len(BP.cards(cfg)) == 1
    _, name, A, B = BP.period({"p": "pm"})
    docs, claims, out = BP.rows(cfg, data, A, B)
    xml, sheet, R = BP.vat(cfg, docs, A, B)
    assert R == {"R50": 100.0, "R55": 21.0, "R62": 44.1, "R64": 21.0}
    x = xml.decode()
    assert x.startswith('<?xml version="1.0" encoding="utf-8"?>\n<DokPVNv7') and f"<ParskMen>{A.month:02d}</ParskMen>" in x and "<NmrKods>40000000009</NmrKods>" in x
    assert "<DarVeids>A</DarVeids><VertibaBezPvn>200.00</VertibaBezPvn><PvnVertiba>42.00</PvnVertiba>" in x           # from 150 EUR — a line of its own
    assert "<DarVeids>T</DarVeids><VertibaBezPvn>10.00</VertibaBezPvn><PvnVertiba>2.10</PvnVertiba>" in x             # the small ones together
    assert "<DpValsts>IE</DpValsts><DpNumurs>0000000AA</DpNumurs>" in x and "<DarVeids>P</DarVeids><VertibaBezPvn>100.00</VertibaBezPvn><PvnVertiba>21.00</PvnVertiba>" in x
    kinds = {r[4]: r[0] for r in sheet}
    assert kinds == {"W-1": "v_lv", "W-2": "v_lv", "C-1": "v_rc", "K-1": "v_none", "CR-1": "v_cr"}                     # not recognised → the accountant decides
    raw, fn = BP.pack(cfg, name, docs, claims, out, A, B, "lv")
    z = zipfile.ZipFile(io.BytesIO(raw))
    per = A.strftime("%Y-%m")
    assert fn == f"Accounting_pack_{per}.zip" and sorted(z.namelist()) == sorted([f"Accounting_{per}.xlsx", f"PVN_{per}_draft.xml", "README.txt"])
    S = sheets(z.read(f"Accounting_{per}.xlsx"))
    assert "PVN" in S and "MELNRAKSTS" in " ".join(str(r[0]) for r in S["PVN"]) and "MELNRAKSTS" in z.read("README.txt").decode("utf-8-sig")
    assert not any(n.lower().endswith((".pdf", ".jpg", ".png")) for n in z.namelist())                                  # data only
    cfg["company"]["country"] = "EE"                                                     # not Latvia — no XML, the workbook stays
    raw, _ = BP.pack(cfg, name, docs, claims, out, A, B, "en")
    assert [n for n in zipfile.ZipFile(io.BytesIO(raw)).namelist() if n.endswith(".xml")] == []
    cfg["company"]["country"] = "LV"
    assert BP.vat(cfg, docs, A, B + datetime.timedelta(days=3))[0] is None             # more than one month — no XML
    cfg["invoices"]["our_vat"] = ""
    assert BP.vat(cfg, docs, A, B)[0] is None


def test_periods():
    d = datetime.date(2026, 12, 13)
    assert [(k, a.isoformat(), b.isoformat()) for k, a, b in BP.periods(d)] == [
        ("pm", "2026-11-01", "2026-11-30"), ("h", "2026-06-01", "2026-11-30"), ("ytd", "2026-01-01", "2026-12-13"), ("py", "2025-01-01", "2025-12-31")]
    assert BP.period({"p": "m", "m": "2026-02"}, d)[2:] == (datetime.date(2026, 2, 1), datetime.date(2026, 2, 28))
    assert BP.period({"p": "s", "ot": "2026-01-05", "do": "2026-01-09"}, d)[0] == "s"
    for bad in ({}, {"p": "m", "m": "2026-13"}, {"p": "m", "m": "x"}, {"p": "s", "ot": "2026-02-01", "do": "2026-01-01"}, {"p": "s", "ot": "2020-01-01", "do": "2026-01-01"}, {"p": "zz"}):
        assert BP.period(bad, d) is None


def test_pages_rights_and_the_journal(cfg, monkeypatch):  # noqa: F811
    helper(cfg)
    base(cfg)
    a = hand_in(cfg, amount="6,00")
    assert RC.act(cfg, "lead1", a, "ok") == ""
    monkeypatch.setattr(BP, "_HITS", {})
    srv, req = serve(cfg, monkeypatch)
    try:
        page = req("GET", "/m/books", "acc")[1].decode()
        assert 'href="/m/books/export"' in page and 'href="/m/journal"' not in page
        boss = req("GET", "/m/books", "boss")[1].decode()
        assert 'href="/m/books/export"' in boss and 'href="/m/journal"' in boss
        low = req("GET", "/m/books", "acc1")[1].decode()                                # the assistant: no export, no table to download
        assert 'href="/m/books/export"' not in low and "month.csv" not in low and "← earlier" in low
        ym = T.strftime("%Y-%m")
        assert BK._shift(ym, -1)[5:7] + "." in req("GET", "/m/books?m=2001-01", "acc1")[1].decode()      # not further back than the month before
        assert req("GET", f"/m/books/month.csv?m={ym}", "acc1")[0] == 404
        for path in ("/m/books/export", "/m/books/export.xlsx?p=pm", "/m/books/pack.zip?p=pm"):
            assert req("GET", path, "acc1")[0] == 404 and req("GET", path, "w1")[0] == 404
        st, body, _ = req("GET", "/m/books/export?l=lv", "acc")
        ex = body.decode()
        assert st == 200 and "<b>LV</b>" in ex and 'href="/m/books/export.xlsx?p=pm&amp;l=lv"' in ex and ex.count("pack.zip") == 2 and 'href="/m/books/export.xlsx?p=py&amp;l=lv"' in ex
        st, raw, hd = req("GET", "/m/books/export.xlsx?p=pm&l=ru", "acc")
        assert st == 200 and "spreadsheetml" in hd["Content-Type"] and "Accounting_" in hd["Content-Disposition"] and list(sheets(raw))[0] == "Документы"
        st, raw, hd = req("GET", "/m/books/pack.zip?p=pm&l=en", "boss")
        assert st == 200 and hd["Content-Type"] == "application/zip" and "README.txt" in zipfile.ZipFile(io.BytesIO(raw)).namelist()
        assert req("GET", "/m/books/export.xlsx?p=zz", "acc")[0] == 404 and req("GET", "/m/books/pack.zip", "acc")[0] == 404
        inv_low = req("GET", "/m/invoices", "acc1")[1].decode()                          # invoices: the last 60 days, account numbers hidden
        assert "OLD-1" not in inv_low and "N-1" in inv_low and IBAN not in inv_low and "last 60 days" in inv_low
        assert "OLD-1" in req("GET", "/m/invoices", "acc")[1].decode()
        assert req("GET", "/m/invoices/doc?id=INV-OLD-1", "acc1")[0] == 403 and req("GET", "/m/invoices/doc?id=INV-N-1", "acc1")[0] == 200
        assert req("GET", "/m/invoices/doc?id=INV-OLD-1", "acc")[0] == 200
        for who in ("acc", "acc1", "w1", "lead1"):                                       # the journal is the manager's
            assert req("GET", "/m/journal", who)[0] == 404 and req("GET", "/m/journal/journal.xlsx?p=today", who)[0] == 404
        st, body, _ = req("GET", "/m/journal", "boss")
        j = body.decode()
        assert st == 200 and "downloaded the table" in j and "downloaded the month pack" in j and "refused: an old document INV-OLD-1" in j
        assert "opened the document INV-N-1" in j and "Marta TEST (fictional)" in j and "receipt " + str(a) + ": confirmed" in j and "Jānis TEST (fictional)" in j
        st, raw, hd = req("GET", "/m/journal/journal.xlsx?p=7", "boss")
        S = sheets(raw)
        rows = list(S.values())[0]
        assert st == 200 and rows[0] == ["Day", "Time", "Where", "Who", "What"] and any("Accounting" == r[2] for r in rows) and any("Receipts" == r[2] for r in rows)
        st, raw, hd = req("GET", "/m/journal/journal.txt?p=today", "boss")
        assert st == 200 and raw.startswith(b"\xef\xbb\xbf") and b"\t" in raw and "downloaded the journal".encode() in raw      # the download itself is a line
        assert req("GET", "/m/journal/journal.txt?p=s&ot=2026-02-01&do=2026-01-01", "boss")[0] == 404
        assert req("POST", "/m/journal", "boss", {})[0] in (403, 404, 405)
        monkeypatch.setattr(BP, "PER_HOUR", 1)                                           # too many downloads within an hour
        monkeypatch.setattr(BP, "_HITS", {})
        assert req("GET", "/m/books/export.xlsx?p=pm", "acc")[0] == 200 and req("GET", "/m/books/export.xlsx?p=pm", "acc")[0] == 429
    finally:
        srv.shutdown()


def test_journal_hides_keys_and_reads_every_source(cfg):  # noqa: F811
    assert JN.hide("token: abc") == "token: •••" and JN.hide("x aB3dE5fG7hJ9kL1mN3pQ5rS7tU9v y") == "x ••• y" and JN.hide("FICTIONAL Wood TEST SIA") == "FICTIONAL Wood TEST SIA"
    assert JN.write(cfg, "acc", "xlsx", "TEST\nline  two " + "z" * 500) and not JN.write(cfg, "acc", "nonsense", "x")
    with open(os.path.join(C.data_dir(cfg), "team.log"), "a", encoding="utf-8") as f:
        f.write(f"{T.isoformat()} 09:00 w1: bot and page linked\nbroken line\n")
    with open(os.path.join(C.data_dir(cfg), "week.jsonl"), "a", encoding="utf-8") as f:
        f.write('{"op": "approve", "pid": "w1", "wk": "2026-12-07", "by": "lead1", "ts": "%s 10:00"}\nnot json\n' % T.isoformat())
    R = JN.rows(cfg, T, T)
    by = {r[2]: r for r in R}
    assert set(by) == {"books", "team", "week"} and len(by["books"][4]) <= 400 and "\n" not in by["books"][4]
    assert by["team"][3] == "Pēteris TEST (fictional)" and by["team"][4] == "bot and page linked"
    assert by["week"][3] == "Jānis TEST (fictional)" and by["week"][4] == "week 2026-12-07 approved of Pēteris TEST (fictional)"
    assert JN.rows(cfg, T - datetime.timedelta(days=9), T - datetime.timedelta(days=8)) == []
    if os.name != "nt":                                                       # Windows has no such file modes
        assert oct(os.stat(JN.path(cfg)).st_mode)[-3:] == "600"
    for lang in ("ru", "lv"):
        assert set(JN.TX[lang]) == set(JN.TX["en"]) and set(JN.TX[lang]["k"]) == set(JN.KINDS) and set(JN.TX[lang]["wk"]) == set(JN.TX["en"]["wk"])
    assert JN.period({"p": "7"}, T) == ("7", T - datetime.timedelta(days=6), T) and JN.period({"p": "s", "ot": "x"}, T) is None
    assert re.match(r"^\d\d\.\d\d\.\d{4}$", JN.table(cfg, R)[1][0])


def test_decided_by_hand_and_personal_documents(cfg):  # noqa: F811
    """1.1.0: «accepted by the manager» — its own status, basis «the manager's decision», not in the totals;
    «personal» — not in the company's export at all, only counted in the notes."""
    ROWS.extend([inv(**{"Supplier": "FICTIONAL Taxi TEST", "Document no.": "P-1", "Total": 14.0, "Status": "Closed · personal: paid from a personal account 03.11.2026 — not a company cost"}),
                 inv(**{"Supplier": "FICTIONAL Tools TEST", "Document no.": "M-1", "Net": 40.0, "VAT": 8.4, "Total": 48.4,
                        "Status": "Closed · accepted by the manager (company, payment not confirmed) (Anna 14.12)"}),
                 inv(**{"Supplier": "FICTIONAL Free TEST", "Document no.": "Z-1", "Total": 0.0, "Status": "Closed · 0.00 — not an expense"})])
    try:
        data = base(cfg)
        _, name, A, B = BP.period({"p": "pm"})
        docs, claims, out = BP.rows(cfg, data, A, B)
        by = {r["num"]: r for r in docs}
        assert "P-1" not in by and out["pers"] == 1
        assert by["M-1"]["k"] == "acc" and by["M-1"]["basis"] == "b_man" and by["Z-1"]["k"] == "cancel"
        assert BP.summary(docs, claims)[0][1]["n"] == 5                     # neither is in the totals
        notes = " ".join(str(x) for row in BP._notes(name, out, A, B, "en") for x in row)
        assert "1 documents paid from a personal account" in notes and "accepted the document as the company's by hand" in notes
    finally:
        del ROWS[-3:]
