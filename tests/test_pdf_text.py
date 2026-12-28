# -*- coding: utf-8 -*-
"""scripts/pdf_text.py — a PDF handed in with a receipt is read by a separate program with limits: a heavy or a broken file does not
hold the other pages. TEST · FICTIONAL — the PDF files are made here; no network."""
import os
import sys
import threading
import time
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lost_receipt as LR  # noqa: E402
import pdf_text as PT  # noqa: E402
import receipts as RC  # noqa: E402
from test_receipts import GOOD, cfg  # noqa: E402,F401


def pdf(body, pages=1):
    """A small real PDF: one compressed content for all its pages."""
    z = zlib.compress(body, 9)
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[" + b"3 0 R " * pages + b"]/Count " + str(pages).encode() + b">>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 300]/Resources<</Font<</F 5 0 R>>>>/Contents 4 0 R>>",
            b"<</Length " + str(len(z)).encode() + b"/Filter/FlateDecode>>stream\n" + z + b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += str(i).encode() + b" 0 obj" + o + b"endobj\n"
    x = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at)
    return out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n" + str(x).encode() + b"\n%%EOF"


PAY = pdf(b"BT /F 9 Tf 10 200 Td (Payment order TEST) Tj 0 -20 Td (Date: 02.12.2026) Tj 0 -20 Td (Amount: 18,84 EUR) Tj ET")
HEAVY = pdf(b"BT /F 9 Tf " + b"(aaaaaaaa) Tj 1 0 0 1 0 0 Tm\n" * 1500000 + b"ET", 5)


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(RC, "_PDF", {})


def test_the_text_of_a_payment_is_read():
    pytest.importorskip("pypdf")
    assert "Amount: 18,84" in PT.read(PAY)
    p = LR.parse(PAY, "application/pdf")
    assert p["read"] and p["amount"] == 18.84 and p["date"] == "2026-12-02"


def test_a_broken_file_and_no_pypdf_give_no_text(monkeypatch, tmp_path):
    assert PT.read(b"%PDF-1.4 broken") == "" and PT.read(b"") == ""
    (tmp_path / "pypdf.py").write_text("raise ImportError('TEST')")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    assert PT.read(PAY) == ""


def test_a_heavy_file_is_stopped_and_does_not_hold_this_program(monkeypatch):
    pytest.importorskip("pypdf")
    assert len(HEAVY) < 400000
    monkeypatch.setattr(PT, "TIMEOUT", 2)
    out, n, t0 = [], 0, time.time()
    th = threading.Thread(target=lambda: out.append(PT.read(HEAVY)))
    th.start()
    while th.is_alive():                                               # this program goes on meanwhile
        time.sleep(0.01)
        n += 1
    assert out == [""] and time.time() - t0 < 6 and n > 60


def test_one_at_a_time_then_busy(monkeypatch):
    monkeypatch.setattr(PT, "WAIT", 0.05)
    with PT._ONE:
        with pytest.raises(PT.Busy):
            PT.read(PAY)
    assert PT._ONE.acquire(timeout=0)                                   # and it is free again
    PT._ONE.release()


def test_the_reader_gets_no_key_of_the_company(monkeypatch):
    monkeypatch.setenv("FLOKTRON_DATA_KEY", "TEST")
    seen = {}

    def run(cmd, **kw):
        seen.update(kw, cmd=cmd)
        raise OSError
    monkeypatch.setattr(PT.subprocess, "run", run)
    assert PT.read(b"x") == "" and not any(k.startswith("FLOKTRON") for k in seen["env"]) and len(seen["cmd"]) == 3


def draft(c, who="w1"):
    rid, err = RC.add(c, who, dict(GOOD, bank=True, day="2026-12-02"))
    assert rid and not err, err
    return rid


def test_a_person_hands_in_one_pdf_at_a_time_and_not_too_many(cfg, monkeypatch):  # noqa: F811
    cfg["channels"]["receipts"]["past_months"] = -1
    t = RC.TEXT["en"]
    go, inside = threading.Event(), threading.Event()

    def slow(data, mime):
        inside.set()
        go.wait(5)
        return ""
    monkeypatch.setattr(LR, "text_of", slow)
    a, b, res = draft(cfg), draft(cfg), []
    th = threading.Thread(target=lambda: res.append(RC.attach(cfg, "w1", a, PAY)))
    th.start()
    assert inside.wait(5)
    assert RC.attach(cfg, "w1", b, PAY) == t["e_busy"] and RC.get(cfg, b)["state"] == "draft"
    go.set()
    th.join()
    assert res == [""] and RC.get(cfg, a)["state"] == "new"
    monkeypatch.setattr(LR, "text_of", lambda data, mime: "account statement TEST")
    said = [RC.attach(cfg, "w1", b, PAY) for _ in range(RC.PDF_MAX + 1)]
    assert said[0] == t["e_stmt"] and said[-1] == t["e_many"]
    assert RC.attach(cfg, "w2", draft(cfg, "w2"), PAY) == t["e_stmt"]    # the others are not held

    def busy(data, mime):
        raise PT.Busy
    monkeypatch.setattr(LR, "text_of", busy)
    c = draft(cfg, "lead1")
    assert RC.attach(cfg, "lead1", c, PAY) == t["e_busy"] and RC.get(cfg, c)["state"] == "draft"
