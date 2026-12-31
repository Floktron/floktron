# -*- coding: utf-8 -*-
"""«📒 Accounting» (1.0, scripts/books.py, docs/BOOKS.md): the accountant's one door — invoices, receipts, the month.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import books as BK  # noqa: E402
import channels as C  # noqa: E402
import receipts as RC  # noqa: E402
from test_receipts import cfg, hand_in, serve  # noqa: E402,F401

YM = datetime.date.today().strftime("%Y-%m")


def fill(c):
    a = hand_in(c, amount="18,84")                                   # fuel — confirmed and refunded in part
    b = hand_in(c, amount="6,00", cat="tools")                       # confirmed, waits for the refund
    hand_in(c, amount="99,00")                                       # not confirmed — not money of the month
    d = hand_in(c, "w2", amount="50,00", cat="office")                 # declined — not money of the month
    e = hand_in(c, amount="1,16", cat="other", cat_txt="=cmd|' /C calc'!A0")
    assert RC.act(c, "lead1", a, "ok") == "" and RC.act(c, "lead1", b, "ok") == "" and RC.act(c, "lead1", e, "ok") == ""
    assert RC.act(c, "boss", d, "no", {"text": "private (TEST)"}) == ""
    assert RC.act(c, "acc", a, "paid", {"part": "10,00", "text": "a part is private (TEST)"}) == ""
    return a, b


def test_month_counts_only_confirmed_receipts(cfg):  # noqa: F811
    fill(cfg)
    m = RC.month(cfg, "acc", YM)
    assert [(k, n, a, p) for k, _, n, a, p in m["cats"]] == [("fuel", 1, 18.84, 10.0), ("tools", 1, 6.0, 0.0), ("other", 1, 1.16, 0.0)]
    assert (m["n"], m["amount"], m["refunded"]) == (3, 26.0, 10.0)
    assert RC.month(cfg, "boss", YM)["n"] == 3
    for who in ("w1", "lead1", "out"):                               # the month is the accountant's and the manager's
        assert RC.month(cfg, who, YM) is None and RC.month_csv(cfg, who, YM) is None and RC.summary(cfg, who) is None
    for bad in ("", "2026-13", "2026-1", "2026-12-01", "x' OR 1=1 --", None):
        assert RC.month(cfg, "acc", bad) is None
    assert RC.month(cfg, "acc", "2001-01")["n"] == 0
    assert RC.summary(cfg, "acc") == {"ok": 2, "ok_sum": 7.16, "before": 1, "claim": 0}


def test_table_for_a_spreadsheet(cfg):  # noqa: F811
    fill(cfg)
    raw = RC.month_csv(cfg, "acc", YM)
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = raw.decode("utf-8-sig").split("\r\n")
    assert rows[0] == "Day,Person,For what,Where it belongs,Amount,Refunded,State,Confirmed by,Note" and len(rows) == 5 and rows[4] == ""
    assert "Fuel,House TEST 12,18.84,10.00,refunded,Jānis TEST (fictional),diesel (TEST)" in rows[1] and "⛽" not in rows[1]
    assert ",6.00,,with the accountant," in rows[2]
    assert "'=cmd|' /C calc'!A0" in rows[3] and ",=cmd" not in raw.decode("utf-8")     # a cell is never a formula
    assert RC._cell("+371 20000000") == "'+371 20000000" and RC._cell("-5") == "'-5" and RC._cell("@x") == "'@x" and RC._cell(" a\nb ") == "a b"
    cfg["company"]["language"] = "lv"
    lv = RC.month_csv(cfg, "acc", YM).decode("utf-8-sig").split("\r\n")
    assert lv[0].startswith("Diena;Kas;Par ko") and ";18,84;10,00;atmaksāts;" in lv[1]


def test_page_tab_and_rights(cfg, monkeypatch):  # noqa: F811
    fill(cfg)
    srv, req = serve(cfg, monkeypatch)
    try:
        home = req("GET", "/m", "acc")[1].decode()
        assert 'href="/m/books"' in home and 'href="/m/books"' in req("GET", "/m", "boss")[1].decode()
        assert 'href="/m/books"' not in req("GET", "/m", "w1")[1].decode() and 'href="/m/books"' not in req("GET", "/m", "lead1")[1].decode()
        st, body, _ = req("GET", "/m/books", "acc")
        page = body.decode()
        assert st == 200 and '<a href="/m/invoices" ><b>0</b>' not in page and 'href="/m/invoices"><b>0</b>🧾 Supplier invoices' in page
        assert 'href="/m/receipts?g=acc" class="hot"><b>2</b>💶 Receipts to refund<span>total 7.16 €</span>' in page
        assert "Receipts to refund · 2</h2>" in page and "Receipts to confirm · 1</h2>" in page and "in progress" not in page
        assert page.index("Receipts to confirm · 1</h2>") < page.index("Receipts of the month") and "waits for confirmation" not in page     # the title says it once
        assert "refunded 10.00 € of" in page                     # refunded in part: the rest is still to pay
        assert "<b>1</b>⏳ Receipts to confirm" in page and "<b>0</b>❓ Money not arrived" in page
        assert "<td>⛽ Fuel</td><td>1</td><td>18.84 €</td><td>10.00 €</td>" in page and "<td>Total</td><td>3</td><td>26.00 €</td><td>10.00 €</td>" in page
        assert f'href="/m/books/month.csv?m={YM}"' in page and "later →" not in page and "← earlier" in page
        assert "No confirmed receipts in this month." in req("GET", "/m/books?m=2001-01", "acc")[1].decode()
        assert YM[5:7] + "." + YM[:4] in req("GET", "/m/books?m=<script>", "acc")[1].decode() and b"<script>alert" not in body
        st, raw, hd = req("GET", f"/m/books/month.csv?m={YM}", "acc")
        assert st == 200 and hd["Content-Type"].startswith("text/csv") and f'receipts-{YM}.csv' in hd["Content-Disposition"] and raw.startswith(b"\xef\xbb\xbf")
        assert req("GET", "/m/books/month.csv?m=2026-13", "acc")[0] == 404 and req("GET", "/m/books/month.csv", "acc")[0] == 404
        for who in ("w1", "lead1", "out"):
            assert req("GET", "/m/books", who)[0] == 404 and req("GET", f"/m/books/month.csv?m={YM}", who)[0] == 404
        assert req("POST", "/m/books", "acc", {})[0] in (403, 404, 405)                        # read-only
        cfg["channels"]["receipts"]["enabled"] = False                                          # without receipts: invoices only
        page = req("GET", "/m/books", "acc")[1].decode()
        assert "Receipts are switched off" in page and "/m/receipts" not in page.split("</header>")[-1]
        assert req("GET", f"/m/books/month.csv?m={YM}", "acc")[0] == 404
        assert 'href="/m/books"' in req("GET", "/m", "acc")[1].decode() and 'href="/m/books"' not in req("GET", "/m", "boss")[1].decode()
    finally:
        srv.shutdown()


def test_month_steps():
    assert BK._shift("2026-01", -1) == "2025-12" and BK._shift("2026-12", 1) == "2027-01" and BK._shift("2026-06", 1) == "2026-07"
    assert BK._ym("2026-13", datetime.date(2026, 12, 11)) == "2026-12" and BK._ym("2026-03") == "2026-03"


def test_receipts_are_approved_and_old_lines_stay_known(cfg):  # noqa: F811
    """RU: a receipt is approved («утвердить»); a line of «Today» written with the former word is still recognised."""
    ru = RC.TEXT["ru"]
    assert ru["b_ok"] == "✅ Утвердить" and BK.TX["ru"]["before"] == "Чеки на утверждение"
    assert not [k for k, v in ru.items() if isinstance(v, str) and "одтвержд" in v and "банка" not in v]
    for key, was in (("n_new", "🧾 Oleg TEST подал(а) чек. Ждёт подтверждения."), ("n_acc_new", "🧾 Новый чек (Oleg TEST) ждёт подтверждения."),
                     ("n_acc", "🧾 Подтверждённый чек (Oleg TEST) ждёт возмещения."), ("n_sum", "🧾 Oleg TEST: сумма подтверждённого чека изменена, ждёт подтверждения.")):
        assert RC._says(was, key)


def test_an_explained_receipt_is_not_among_the_decided(cfg, monkeypatch):  # noqa: F811
    base = dict(RC.get(cfg, hand_in(cfg)), note="<b>note</b>")
    monkeypatch.setattr(RC, "on_the_way", lambda c, p, P=None: [dict(base, id=i + 11, state=s) for i, s in enumerate(("xa", "ok", "q"))])
    boss = dict(C.people(cfg)["boss"], id="boss")
    t, page = RC.tx(cfg), RC.page_list(cfg, boss, "team")
    assert t["g_x"] in page and page.index(t["g_x"]) < page.index("?id=11") < page.index(t["g_after"]) < page.index("?id=12")
    assert "<b>note</b>" not in page
