# -*- coding: utf-8 -*-
"""«🏦 Receipt lost» and the notifications of «🗓 My week» (scripts/week.py, scripts/lost_receipt.py) — TEST · FICTIONAL.
The bank's PDF of one payment (never a whole statement), the search for the receipt among the company's documents,
«accept» only with a found receipt, a part of the amount with the reason, «the money came / did not come», the bank PDF
deleted 30 days after «the money came» (the line stays), and one fixed line to the device of whoever acts next. No network."""
import datetime
import io
import json
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import lost_receipt as LR  # noqa: E402
import team_chat as TC  # noqa: E402
import web_push as WP  # noqa: E402
import week as WK  # noqa: E402
from test_week import JPEG, MON, NOW, make_cfg, shift  # noqa: E402


def pdf(lines):
    """A tiny PDF with one line of text per row (Helvetica) — enough for pypdf to read back."""
    esc = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")  # noqa: E731
    body = "BT /F1 10 Tf 40 800 Td " + " ".join(f"({esc(x)}) Tj 0 -14 Td" for x in lines) + " ET"
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
            f"<< /Length {len(body)} >>\nstream\n{body}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offs.append(out.tell())
        out.write(f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1"))
    x = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for o in offs:
        out.write(f"{o:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode())
    return out.getvalue()


ONE = ["Maksajuma apstiprinajums", "Datums: 02.12.2026", "Sanemejs: BUVMATERIALI TEST SIA LV12TEST0000000000001",
       "Summa: 41,50 EUR", "Konts: LV00FICTIONAL0000000"]
STMT = ["Konta izraksts", "01.12.2026 Fuel TEST 12,40", "02.12.2026 Shop TEST 41,50", "03.12.2026 Cafe TEST 3,20",
        "04.12.2026 Tools TEST 99,00", "05.12.2026 Fuel TEST 20,00"]


@pytest.fixture
def env(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg["_outbox"] = str(tmp_path / "out")
    os.makedirs(cfg["_outbox"])
    cfg["channels"]["chat"] = {"enabled": True}
    for p in cfg["channels"]["people"].values():
        p["chat"] = True
    shift(cfg, "wrk", "2026-11-30", "08:00", "17:00")
    TC.sync(cfg)
    for pid in ("wrk", "lead", "acc", "boss"):
        assert TC.push_sub(cfg, pid, {"ep": f"https://web.push.apple.com/TEST-{pid}", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) == ""
    WK._MT.clear()
    P = C.people(cfg)
    return dict(cfg=cfg, P=P, tmp=tmp_path, act=lambda by, d: WK.act(cfg, P[by], dict(d, wk=MON.isoformat()), NOW))


def pushed(cfg):
    try:
        with open(os.path.join(cfg["_outbox"], "web_push.jsonl"), encoding="utf-8") as f:
            return [(json.loads(x)["url"].rsplit("-", 1)[1], json.loads(x)["payload"]) for x in f]
    except OSError:
        return []


def doc(env, name="BUVMATERIALI TEST SIA", fn="2026-12-03_Buvmateriali-TEST_41.50EUR.pdf"):
    d = env["tmp"] / "data" / "invoices" / "inbox" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / fn).write_bytes(pdf(["Receipt TEST"]))
    return str(d / fn)


# ---------------------------------------------------------------- notifications
def test_week_notifications_go_to_whoever_acts_next(env):
    a, cfg = env["act"], env["cfg"]
    assert a("wrk", {"op": "submit"})[0] == ""
    assert a("lead", {"op": "approve", "pid": "wrk"})[0] == ""
    assert a("acc", {"op": "paid", "pid": "wrk"})[0] == ""
    got = pushed(cfg)
    assert [w for w, _ in got] == ["lead", "wrk", "wrk"]
    for _, pl in got:
        assert pl["k"] == "d" and pl["to"].startswith("/m/week") and "Anna" not in pl["b"] and "€" not in pl["b"]
    assert [pl["to"] for _, pl in got] == ["/m/week/team", "/m/week", "/m/week"]
    assert got[0][1]["b"] == WK.NT["en"]["sub"] and got[2][1]["b"] == WK.NT["en"]["paid"]
    feed = [json.loads(x) for x in open(C.paths(cfg)["feed"], encoding="utf-8")]
    assert [f["person"] for f in feed] == ["lead", "wrk", "wrk"]


def test_receipt_notifications(env):
    cfg, P = env["cfg"], env["P"]
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "fuel", "sum": "12,40", "date": "2026-12-02"}, JPEG) == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert env["act"]("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == ""
    assert env["act"]("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})[0] == ""
    assert [(w, pl["b"]) for w, pl in pushed(cfg)] == [("lead", WK.NT["en"]["exp"]), ("wrk", WK.NT["en"]["exp_ok"]),
                                                      ("acc", WK.NT["en"]["reimb"]), ("wrk", WK.NT["en"]["exp_paid"])]


def test_quiet_person_gets_the_line_but_no_device_signal(env, monkeypatch):
    monkeypatch.setattr(TC, "quiet", lambda c, pid, *a, **k: pid == "lead")
    assert env["act"]("wrk", {"op": "submit"})[0] == ""
    assert pushed(env["cfg"]) == []
    assert any(json.loads(x)["person"] == "lead" for x in open(C.paths(env["cfg"])["feed"], encoding="utf-8"))


# ---------------------------------------------------------------- the bank's PDF
def test_parse_one_payment_and_refuse_a_statement():
    pytest.importorskip("pypdf")
    r = LR.parse(pdf(ONE), "application/pdf")
    assert r["amount"] == 41.5 and r["date"] == "2026-12-02" and not r["statement"]
    assert "BUVMATERIALI" in r["payee"] and "LV12" not in r["payee"]
    s = LR.parse(pdf(STMT), "application/pdf")
    assert s["statement"] and s["n_lines"] >= 4


def test_lost_receipt_waits_then_found_then_accepted(env):
    pytest.importorskip("pypdf")
    cfg, P, a = env["cfg"], env["P"], env["act"]
    err, msg = WK.add_lost(cfg, P["wrk"], {"cat": "materials"}, pdf(STMT))
    assert err.startswith("This looks like a whole statement")
    err, msg = WK.add_lost(cfg, P["wrk"], {"sum": "40,00"}, pdf(ONE))
    assert "41,50" in err and "40,00" in err
    err, msg = WK.add_lost(cfg, P["wrk"], {"cat": "materials"}, pdf(ONE))
    assert err == "" and msg == WK.TX2["en"]["lost_wait"]
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert e["kind"] == "bank" and e["sum"] == 41.5 and e["date"] == "2026-12-02" and not e.get("found")
    assert a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == WK.TX2["en"]["e_nofound"]     # no receipt — no
    assert "Look again" in WK.page_team(cfg, P["lead"], MON)
    doc(env)                                                                                          # the gateway saved it
    assert a("lead", {"op": "exp_find", "pid": "wrk", "id": e["id"]})[0] == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert e["found"].endswith("41.50EUR.pdf")
    assert ("wrk", WK.NT["en"]["found"]) in [(w, pl["b"]) for w, pl in pushed(cfg)]
    fp = WK.receipt_file(cfg, P["acc"], e["id"], "found")
    assert fp and fp[0].endswith("41.50EUR.pdf") and not WK.receipt_file(cfg, P["tg"], e["id"], "found")
    assert a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == ""


def test_found_document_outside_the_folder_is_never_served(env):
    cfg, P = env["cfg"], env["P"]
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "5,00", "date": "2026-12-02"}, JPEG) == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    WK.append(cfg, {"op": "exp_found", "ref": e["id"], "pid": "wrk", "found": "../../config.yaml", "dup": [], "comp": []})
    assert WK.receipt_file(cfg, P["acc"], e["id"], "found") is None


def test_same_payment_twice_and_company_card_are_flagged():
    others = [{"id": "aaaa", "sum": 41.5, "date": "2026-12-02"}, {"id": "bbbb", "sum": 41.5, "date": "2026-12-09"}]
    S = LR.search(41.5, "2026-12-02", "Buvmateriali", others, [], [{"date": "2026-12-03", "sum": 41.5, "name": "BUVMAT"}])
    assert S["dup"] == ["aaaa"] and len(S["company"]) == 1 and S["found"] == []


def test_without_pypdf_the_member_types_the_fields(env, monkeypatch):
    monkeypatch.setattr(LR, "text_of", lambda d, m: "")
    cfg, P = env["cfg"], env["P"]
    assert WK.add_lost(cfg, P["wrk"], {}, pdf(ONE))[0] == WK.TX2["en"]["e_nosum"]
    assert WK.add_lost(cfg, P["wrk"], {"sum": "41,50"}, pdf(ONE))[0] == WK.TX2["en"]["e_nodate"]
    assert WK.add_lost(cfg, P["wrk"], {"sum": "41,50", "date": "2026-12-02"}, pdf(ONE))[0] == ""


# ---------------------------------------------------------------- part of the amount, the money came / did not
def test_part_of_the_amount_needs_a_reason_and_not_more(env):
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "materials", "sum": "41,50", "date": "2026-12-02"}, JPEG) == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == ""
    assert a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"], "sum_ok": "50"})[0] == WK.TX2["en"]["e_big2"]
    assert a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"], "sum_ok": "38,30"})[0] == WK.TX2["en"]["e_partwhy"]
    assert a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"], "sum_ok": "38,30", "why": "water and chocolate"})[0] == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert e["state"] == "paid" and e["sum_ok"] == 38.3 and e["sum_why"] == "water and chocolate"
    assert "water and chocolate" in WK.page_me(cfg, P["wrk"], MON)


def test_money_did_not_come_reopens_even_months_later(env):
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "12,40", "date": "2026-12-02"}, JPEG) == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})
    a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})
    assert a("lead", {"op": "exp_claim", "pid": "wrk", "id": e["id"], "why": "x"})[0]                # only the member
    n = len(pushed(cfg))
    assert a("wrk", {"op": "exp_claim", "id": e["id"], "why": "nothing on my card"})[0] == ""
    e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
    assert e["state"] == "ok" and e["claim"] == "nothing on my card"
    assert sorted(w for w, _ in pushed(cfg)[n:]) == ["acc", "lead"]
    assert a("wrk", {"op": "exp_claim", "id": e["id"], "why": "again"})[0]                            # already open
    assert a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})[0] == ""                         # paid again
    assert a("wrk", {"op": "exp_got", "id": e["id"]})[0] == ""
    assert WK.week(cfg, "wrk", MON, NOW)["exps"][0]["got_at"]
    assert a("wrk", {"op": "exp_got", "id": e["id"]})[0]                                              # once


def test_upkeep_reminds_once_and_deletes_the_bank_pdf_30_days_after_the_money_came(env, monkeypatch):
    monkeypatch.setattr(LR, "text_of", lambda d, m: "")
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert WK.add_lost(cfg, P["wrk"], {"sum": "41,50", "date": "2026-12-02"}, pdf(ONE))[0] == ""
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "12,40", "date": "2026-12-01"}, JPEG) == ""
    bank, plain = sorted(WK.week(cfg, "wrk", MON, NOW)["exps"], key=lambda x: x.get("kind") != "bank")
    doc(env)
    a("lead", {"op": "exp_find", "pid": "wrk", "id": bank["id"]})
    for e in (bank, plain):
        assert a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == ""
        assert a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})[0] == ""
    t0 = time.time()
    WK.upkeep(cfg, t0 + 8 * 86400)
    rem = [w for w, pl in pushed(cfg) if pl["b"] == WK.NT["en"]["remind"]]
    assert rem == ["wrk", "wrk"]
    WK.upkeep(cfg, t0 + 9 * 86400)
    assert [w for w, pl in pushed(cfg) if pl["b"] == WK.NT["en"]["remind"]] == rem                    # once
    for e in (bank, plain):
        assert a("wrk", {"op": "exp_got", "id": e["id"]})[0] == ""
    WK.upkeep(cfg, t0 + 20 * 86400)
    assert os.path.isfile(os.path.join(WK.files_dir(cfg), bank["fid"]))                              # not yet
    WK.upkeep(cfg, t0 + 32 * 86400)
    E = {x["id"]: x for x in WK.week(cfg, "wrk", MON, NOW)["exps"]}
    assert E[bank["id"]]["purged"] and not os.path.exists(os.path.join(WK.files_dir(cfg), bank["fid"]))
    assert E[bank["id"]]["sum"] == 41.5 and E[bank["id"]]["date"] == "2026-12-02"                     # the line stays
    assert not E[plain["id"]]["purged"] and os.path.isfile(os.path.join(WK.files_dir(cfg), plain["fid"]))   # a receipt is kept
    assert WK.receipt_file(cfg, P["acc"], bank["id"]) is None


def test_lost_through_the_page_server(env):
    import http.client
    import threading
    import channels_web as CW
    cfg = env["cfg"]
    monkey = LR.text_of
    LR.text_of = lambda d, m: ""
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        cn.request("POST", "/m/week/exp?kind=bank&sum=41,50&date=2026-12-02&cat=materials", body=pdf(ONE),
                   headers={"Host": "127.0.0.1", "Content-Type": "application/octet-stream", "X-Floktron-Key": env["P"]["wrk"]["key"]})
        r = json.loads(cn.getresponse().read().decode())
        assert r["ok"], r
        e = WK.week(cfg, "wrk", MON, NOW)["exps"][0]
        assert e["kind"] == "bank"
        cn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        cn.request("GET", f"/m/week?k={env['P']['wrk']['key']}&w={MON.isoformat()}&v=c", headers={"Host": "127.0.0.1"})
        page = cn.getresponse().read().decode()
        assert "Receipt lost" in page and "bank confirmation" in page
    finally:
        LR.text_of = monkey
        srv.shutdown()


# ---------------------------------------------------------------- a receipt is seen whatever week it belongs to
def test_open_receipts_on_top_whatever_the_week(env):
    cfg, P, a = env["cfg"], env["P"], env["act"]
    old = "2026-10-14"                                    # not the week that is open
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "tools", "sum": "108,90", "date": old, "obj": "PavilOsta TEST"}, JPEG) == ""
    e = WK.receipts(cfg, "wrk")[0]
    me = WK.page_me(cfg, P["wrk"], MON)
    assert 'id="myx"' in me and "PavilOsta TEST" in me and "My receipts" in me
    lead = WK.page_team(cfg, P["lead"], MON)
    assert 'id="chw"' in lead and "Anna (TEST) · 14.10" in lead and "Accept" in lead
    assert 'id="chw"' not in WK.page_team(cfg, P["acc"], MON)                      # not accepted yet — not the accountant's
    assert [pl["to"] for _, pl in pushed(cfg)] == [f'/m/week/team?e={e["id"]}#e{e["id"]}']
    assert f'id="e{e["id"]}"' in lead and "e=([0-9a-f]{16})" in WK.JS
    assert a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == ""
    acc = WK.page_team(cfg, P["acc"], MON)
    assert 'id="chw"' in acc and "Reimburse" in acc
    assert 'id="chw"' not in WK.page_team(cfg, P["lead"], MON)
    assert a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})[0] == ""
    assert "The money came" in WK.page_me(cfg, P["wrk"], MON)
    assert a("wrk", {"op": "exp_got", "id": e["id"]})[0] == ""
    assert 'id="myx"' not in WK.page_me(cfg, P["wrk"], MON)                        # settled — leaves the block

    assert pushed(cfg)[-1][1]["to"] == f'/m/week?e={e["id"]}#e{e["id"]}'          # the owner — to their own page


def test_overdue_for_the_desk(env):
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "5,00", "date": "2026-12-01"}, JPEG) == ""
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "6,00", "date": "2026-12-02"}, JPEG) == ""
    e1, e2 = sorted(WK.receipts(cfg, "wrk"), key=lambda x: x["sum"])
    today = datetime.date.today()
    assert WK.overdue(cfg, today) == []
    assert [x["kind"] for x in WK.overdue(cfg, today + datetime.timedelta(days=8))] == ["old", "old"]
    a("lead", {"op": "exp_ok", "pid": "wrk", "id": e2["id"]})
    a("acc", {"op": "exp_paid", "pid": "wrk", "id": e2["id"]})
    a("wrk", {"op": "exp_claim", "id": e2["id"], "why": "no money"})
    o = WK.overdue(cfg, today)
    assert o == [{"id": e2["id"], "pid": "wrk", "kind": "claim", "days": 0}]
    assert "no money" not in json.dumps(WK.overdue(cfg, today))


# ---------------------------------------------------------------- «changed after approval» says what changed
def test_changed_after_approval_names_the_day(env):
    import worktime as W
    cfg, P, a = env["cfg"], env["P"], env["act"]
    from test_week import shift
    shift(cfg, "wrk", "2026-12-01", "08:00", "12:00")
    assert a("lead", {"op": "approve", "pid": "wrk"})[0] == ""
    assert WK.week(cfg, "wrk", MON, NOW)["status"] == "ok"
    W.add(W.events_path(cfg), "wrk", "wrk", "start", "2026-12-03 08:00")                # a shift still on — not a change yet
    on = datetime.datetime(2026, 12, 3, 9, 0)
    assert WK.week(cfg, "wrk", MON, on, D=WK.all_days(cfg, on))["status"] == "ok"
    W.add(W.events_path(cfg), "wrk", "wrk", "end", "2026-12-03 10:00")
    assert a("boss", {"op": "fix", "pid": "wrk", "date": "2026-12-01", "end": "13:00", "why": "forgot"})[0] == ""
    r = WK.week(cfg, "wrk", MON, NOW)
    assert r["status"] == "chg"
    after = {x["date"]: x.get("after") for x in r["rows"]}
    assert after == {"2026-11-30": "", "2026-12-01": "edit", "2026-12-03": "new"}
    st = WK.status_html(cfg, r)
    assert "after the approval: Tu 01.12, Th 03.12" in st
    html = WK.week_html(cfg, r, P["wrk"])
    assert "new after the approval" in html and "changed after the approval" in html


def test_a_link_to_one_receipt_shows_it_or_says_why_not(env):
    """?e=<id>: the receipt itself on top whatever its state and week; someone who does not handle it reads why (TEST · FICTIONAL)."""
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert WK.add_receipt(cfg, P["wrk"], {"cat": "tools", "sum": "18,00", "date": "2026-10-14"}, JPEG) == ""
    e = WK.receipts(cfg, "wrk")[0]
    assert a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})[0] == ""
    assert a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})[0] == ""          # settled: in no «waiting» block
    lead = WK.page_team(cfg, P["lead"], MON, eid=e["id"])
    assert "The receipt from the link" in lead and f'id="e{e["id"]}"' in lead and "not in your list" not in lead
    other = WK.page_team(cfg, P["wrk"], MON, eid=e["id"])
    assert "not in your list" in other and f'id="e{e["id"]}"' not in other
    assert "The receipt from the link" not in WK.page_team(cfg, P["lead"], MON)


def test_member_ends_their_own_claim_when_the_money_came_after_all(env):
    """«It did not come» stays on the desk until paid again — or until the member says it came after all (TEST · FICTIONAL)."""
    cfg, P, a = env["cfg"], env["P"], env["act"]
    assert WK.add_receipt(cfg, P["wrk"], {"sum": "9,00", "date": "2026-12-02"}, JPEG) == ""
    e = WK.receipts(cfg, "wrk")[0]
    a("lead", {"op": "exp_ok", "pid": "wrk", "id": e["id"]})
    a("acc", {"op": "exp_paid", "pid": "wrk", "id": e["id"]})
    assert a("wrk", {"op": "exp_claim", "id": e["id"], "why": "not yet"})[0] == ""
    assert [x["kind"] for x in WK.overdue(cfg)] == ["claim"]
    assert "The money came" in WK.page_me(cfg, P["wrk"], MON)
    assert a("wrk", {"op": "exp_got", "id": e["id"]})[0] == ""
    e = WK.receipts(cfg, "wrk")[0]
    assert e["state"] == "paid" and e["got_at"] and not e["claim"] and WK.overdue(cfg) == []
