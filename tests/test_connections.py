# -*- coding: utf-8 -*-
"""0.59 — connections: an outside accounting program sees only what the manager gives it (FICTIONAL companies).
Rights are nothing by default; the package holds only granted areas, fields and months; held / not-ordered / test
invoices never leave; a term ends; «off» stops it and lists what it received; a journal line changed afterwards
is found."""
import csv
import json
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FX = os.path.join(ROOT, "tests", "fixtures", "invoices")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import connections as cn  # noqa: E402
import invoices as inv  # noqa: E402

IBAN = "LV80BANK0000435195001"
NAME = "TEST Books SIA · FICTIONAL"


def company(tmp):
    """A fictional company: base filled from the fixture invoices (not as --test, so rows look real), config."""
    shutil.copy(os.path.join(ROOT, "templates", "floktron_base_empty.xlsx"), tmp / "floktron_base.xlsx")
    cfg = tmp / "config.yaml"
    cfg.write_text("invoices:\n  folder: '%s'\n  statements: '%s'\n  our_iban: %s\n"
                   % (os.path.join(FX, "docs"), os.path.join(FX, "statements_csv"), IBAN), encoding="utf-8")
    assert inv.main(["--config", str(cfg), "--folder", os.path.join(FX, "docs"), "--extraction",
                     os.path.join(FX, "extraction.json"), "--statements", os.path.join(FX, "statements_csv"),
                     "--base", str(tmp / "floktron_base.xlsx"), "--iban", IBAN, "--today", "2026-11-22", "--apply"]) == 0
    return ["--data", str(tmp), "--config", str(cfg), "--today", "2026-11-22"]


def add(base, *extra):
    cn.main(base + ["add", NAME, "--reg", "40000000000", "--country", "LV", "--stored-in", "EU", "--dpa", "yes", *extra])
    return "CN-0001"


def package(tmp):
    root = tmp / "connections" / "out" / "CN-0001"
    return root / sorted(os.listdir(root))[-1]


def read_csv(p):
    with open(p, encoding="utf-8") as f:
        return list(csv.reader(f))


def test_nothing_leaves_without_rights(tmp_path):
    base = company(tmp_path)
    cid = add(base)
    with pytest.raises(SystemExit, match="no rights given"):
        cn.main(base + ["export", cid, "--apply"])
    assert not (tmp_path / "connections" / "out").exists()
    assert cn.read_journal(str(tmp_path))[-1]["what"] == "refused"


def test_not_on_the_list(tmp_path):
    base = company(tmp_path)
    with pytest.raises(SystemExit, match="not on the white list"):
        cn.main(base + ["export", "CN-0042", "--apply"])


def test_package_holds_only_granted_fields_and_no_held_invoices(tmp_path, capsys):
    base = company(tmp_path)
    cid = add(base)
    cn.main(base + ["grant", cid, "invoices", "--fields", "id,supplier,number,total", "--months", "12"])
    cn.main(base + ["export", cid])                             # dry run: nothing written
    assert not (tmp_path / "connections" / "out").exists()
    cn.main(base + ["export", cid, "--apply"])
    pkg = package(tmp_path)
    rows = read_csv(pkg / "invoices.csv")
    assert rows[0] == ["id", "supplier", "number", "total"]       # the granted fields, nothing else
    numbers = {r[2] for r in rows[1:]}
    assert "2026-0457" not in numbers and "Д-0042" not in numbers   # «On hold · new supplier» never leaves
    assert len(rows) > 1
    assert not (pkg / "statements.csv").exists() and not (pkg / "payees.csv").exists()
    m = json.load(open(pkg / "manifest.json", encoding="utf-8"))
    f = m["files"][0]
    assert f["name"] == "invoices.csv" and f["rows"] == len(rows) - 1 and f["sha256"] == cn._sha_file(pkg / "invoices.csv")
    last = cn.read_journal(str(tmp_path))[-1]
    assert last["dir"] == "out" and last["sha256"] == cn._sha_file(pkg / "manifest.json")


def test_unknown_field_or_area_cannot_be_given(tmp_path):
    base = company(tmp_path)
    cid = add(base)
    with pytest.raises(SystemExit, match="unknown fields"):
        cn.main(base + ["grant", cid, "invoices", "--fields", "supplier,email"])
    with pytest.raises(SystemExit, match="nothing else can be given"):
        cn.main(base + ["grant", cid, "mail"])


def test_payee_accounts_only_when_ticked(tmp_path):
    base = company(tmp_path)
    cid = add(base)
    cn.main(base + ["grant", cid, "payees"])
    cn.main(base + ["export", cid, "--apply"])
    head = read_csv(package(tmp_path) / "payees.csv")[0]
    assert head == ["supplier", "reg"]                             # no IBAN by default
    import re
    assert not re.search(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b", (package(tmp_path) / "payees.csv").read_text(encoding="utf-8"))


def test_statement_lines_only_from_our_account_and_period(tmp_path):
    base = company(tmp_path)
    cid = add(base)
    cn.main(base + ["grant", cid, "statements", "--months", "1"])
    cn.main(base + ["export", cid, "--apply"])
    rows = read_csv(package(tmp_path) / "statements.csv")
    assert rows[0] == ["date", "counterparty", "amount", "currency"]
    assert all(r[0] >= "2026-11-01" for r in rows[1:])             # «1 month» = this month only


def test_formula_from_outside_stays_text():
    assert cn.safe_cell("=HYPERLINK(\"http://x\")").startswith("'=")
    assert cn.safe_cell("+371 000") == "'+371 000" and cn.safe_cell("Normal SIA") == "Normal SIA"


def test_term_ends_and_renew(tmp_path):
    base = company(tmp_path)
    cid = add(base, "--days", "10")
    cn.main(base + ["grant", cid, "invoices"])
    later = [x if x != "2026-11-22" else "2026-12-05" for x in base]
    with pytest.raises(SystemExit, match="term ended"):
        cn.main(later + ["export", cid, "--apply"])
    cn.main(later + ["renew", cid])
    assert cn.main(later + ["export", cid]) is None                   # dry run passes again


def test_off_stops_and_lists_what_was_received(tmp_path, capsys):
    base = company(tmp_path)
    cid = add(base)
    cn.main(base + ["grant", cid, "invoices"])
    cn.main(base + ["export", cid, "--apply"])
    capsys.readouterr()
    cn.main(base + ["off", cid])
    out = capsys.readouterr().out
    assert "OFF" in out and "1 package(s)" in out and "package invoices" in out
    with pytest.raises(SystemExit, match="switched off"):
        cn.main(base + ["export", cid, "--apply"])
    with pytest.raises(SystemExit, match="not active"):
        cn.main(base + ["renew", cid])


def test_journal_changed_afterwards_is_found(tmp_path):
    base = company(tmp_path)
    cid = add(base)
    cn.main(base + ["grant", cid, "invoices"])
    cn.main(base + ["export", cid, "--apply"])
    assert cn.verify(str(tmp_path))[0]
    p = tmp_path / "connections" / "journal.jsonl"
    lines = p.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[-1])
    rec["rows"] = 0                                                  # someone «corrects» what left
    p.write_text("\n".join(lines[:-1] + [json.dumps(rec, ensure_ascii=False, sort_keys=True)]) + "\n", encoding="utf-8")
    ok, msg = cn.verify(str(tmp_path))
    assert not ok and "changed after it was written" in msg
    p.write_text("\n".join(lines[:1] + lines[2:]) + "\n", encoding="utf-8")   # a line cut out
    ok, msg = cn.verify(str(tmp_path))
    assert not ok and "removed or changed" in msg


def test_warnings_and_dashboard(tmp_path):
    cn.main(["--data", str(tmp_path), "--today", "2026-11-22", "add", "TEST Far Away Ltd · FICTIONAL", "--country", "BY"])
    w = cn.warnings(cn.load(str(tmp_path))["CN-0001"])
    assert any("restrictive" in x for x in w) and any("outside the EU" in x for x in w) and any("fictional data only" in x for x in w)
    import datetime as dt
    d = cn.dash({"company": {"language": "ru"}}, str(tmp_path), today=dt.date(2026, 11, 22))
    assert d["rows"][0]["state"] == "active" and d["rows"][0]["areas"] == [] and d["journal_ok"]
    assert d["L"]["title"] == "Подключения"


# ---------------------------------------------------------------- 0.60: answers back go to the quarantine

def sent_ids(tmp):
    return cn.load(str(tmp))["CN-0001"]["sent"]


def answering(tmp, base, answers=True):
    cid = add(base)
    cn.main(base + ["grant", cid, "invoices", "--fields", "id,supplier,number,date,total", "--months", "12"]
            + (["--answers"] if answers else []))
    cn.main(base + ["export", cid, "--apply"])
    return cid


def drop(tmp, name, text):
    d = tmp / "connections" / "in" / "CN-0001"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(text, encoding="utf-8")


def base_row(tmp, base, rid):
    import invoices_page
    cfg = cn._cfg(base[base.index("--config") + 1])
    _, b = invoices_page.paths(cfg, str(tmp))
    return next(r for r in invoices_page.rows(b) if str(r.get("ID")) == rid)


def test_answers_need_their_own_right(tmp_path):
    base = company(tmp_path)
    cid = answering(tmp_path, base, answers=False)
    with pytest.raises(SystemExit, match="not allowed to send answers"):
        cn.main(base + ["answer", cid, "--apply"])
    with pytest.raises(SystemExit, match="only about invoices"):
        cn.main(base + ["grant", cid, "statements", "--answers"])
    with pytest.raises(SystemExit, match="not on the white list"):
        cn.main(base + ["answer", "CN-0042"])


def test_package_remembers_what_was_sent(tmp_path):
    base = company(tmp_path)
    answering(tmp_path, base)
    ids = sent_ids(tmp_path)
    assert ids and all(str(i).strip() for i in ids)
    head = read_csv(package(tmp_path) / "invoices.csv")[0]
    assert head[0] == "id"                                        # an answer points at an invoice by our ID


def test_answer_lines_are_sorted_and_nothing_is_written(tmp_path):
    base = company(tmp_path)
    cid = answering(tmp_path, base)
    rid = sent_ids(tmp_path)[0]
    row = base_row(tmp_path, base, rid)
    drop(tmp_path, "a1.csv",
         "id,number,total,supplier,iban,paid_on,booked\n"
         f"{rid},{row['Document no.']},999.99,Other Name SIA,LV00FAKE0000000000001,2026-11-21,yes\n"
         "INV-NOT-OURS,,,,,2026-11-21,\n")
    before = (tmp_path / "floktron_base.xlsx").read_bytes()
    cn.main(base + ["answer", cid])                                 # dry run
    assert not (tmp_path / "connections" / "quarantine.json").exists()
    cn.main(base + ["answer", cid, "--apply"])
    q = cn.qload(str(tmp_path))
    kinds = {(x["kind"], x["field"]) for x in q}
    assert ("foreign", "id") in kinds                               # never sent to this service
    assert ("mismatch", "total") in kinds                           # differs from our row
    assert ("stop", "supplier") in kinds and ("stop", "iban") in kinds
    assert ("proposal", "paid_on") in kinds and ("proposal", "booked") in kinds
    assert ("mismatch", "number") not in kinds                      # the same number is fine
    assert all(x["state"] == "wait" for x in q)
    assert (tmp_path / "floktron_base.xlsx").read_bytes() == before   # the base is untouched until ✅
    stop = next(x for x in q if x["field"] == "iban")
    assert "FAKE" not in stop["theirs"]                             # the account is not shown whole
    last = cn.read_journal(str(tmp_path))[-1]
    assert last["dir"] == "in" and last["what"] == "answer to quarantine" and last["rows"] == 2
    # the same file again is skipped by its SHA-256
    cn.main(base + ["answer", cid, "--apply"])
    assert len(cn.qload(str(tmp_path))) == len(q)
    d = cn.dash({"company": {"language": "en"}}, str(tmp_path))
    assert d["q_wait"] == len(q) and d["q_stop"] == 2


def test_stop_cannot_be_accepted_proposal_can(tmp_path):
    base = company(tmp_path)
    cid = answering(tmp_path, base)
    ids = sent_ids(tmp_path)
    rid = next(i for i in ids if not str(base_row(tmp_path, base, i)["Status"]).startswith("Paid"))
    drop(tmp_path, "a2.json", json.dumps({"rows": [{"id": rid, "reg": "LV99999999999", "paid_on": "2026-11-21",
                                                    "note": "=HYPERLINK(\"http://x\")"}]}))
    cn.main(base + ["answer", cid, "--apply"])
    q = cn.qload(str(tmp_path))
    stop = next(x for x in q if x["kind"] == "stop")
    with pytest.raises(SystemExit, match="cannot be accepted"):
        cn.main(base + ["accept", stop["q"]])
    cn.main(base + ["reject", stop["q"]])
    paid = next(x for x in q if x["field"] == "paid_on")
    cn.main(base + ["accept", paid["q"]])
    row = base_row(tmp_path, base, rid)
    assert str(row["Status"]).startswith("Paid 21.11.2026") and "confirmed by the manager" in str(row["Status"])
    assert "CN-0001 paid_on" in str(row["Comment"])
    note = next(x for x in cn.qload(str(tmp_path)) if x["field"] == "note")
    cn.main(base + ["accept", note["q"]])
    import openpyxl
    ws = openpyxl.load_workbook(tmp_path / "floktron_base.xlsx")["Invoices"]
    h = {str(c.value): i for i, c in enumerate(ws[1]) if c.value}
    cell = next(r[h["Comment"]] for r in ws.iter_rows(min_row=2) if str(r[h["ID"]].value) == rid)
    assert cell.data_type != "f"                                    # a formula from outside stays text
    with pytest.raises(SystemExit, match="not waiting"):
        cn.main(base + ["accept", paid["q"]])
    # an invoice already «Paid» in your base keeps its status — the service only adds a note
    done = ids[0] if ids[0] != rid else ids[1]
    old_status = base_row(tmp_path, base, done)["Status"]
    assert str(old_status).startswith("Paid")
    drop(tmp_path, "a3.csv", f"id,paid_on\n{done},2026-11-21\n")
    cn.main(base + ["answer", cid, "--apply"])
    cn.main(base + ["accept", next(x for x in cn.qload(str(tmp_path)) if x["inv"] == done)["q"]])
    assert base_row(tmp_path, base, done)["Status"] == old_status
    states = {x["q"]: x["state"] for x in cn.qload(str(tmp_path))}
    assert states[stop["q"]] == "rejected" and states[paid["q"]] == "accepted"
    whats = [r["what"] for r in cn.read_journal(str(tmp_path)) if r.get("dir") == "in"]
    assert "⛔ " + stop["q"] in whats and "✅ " + paid["q"] in whats
    assert cn.verify(str(tmp_path))[0]


@pytest.mark.parametrize("name,text,why", [
    ("x.csv", "id,email\nA,b@c\n", "unknown columns"),
    ("x.json", json.dumps({"rows": "nope"}), "list of rows"),
    ("x.txt", "hello", "only .csv or .json"),
    ("x.csv", "id,paid_on\n" + "A,2026-11-21\n" * 5001, "more than 5000"),
])
def test_bad_answer_files_are_refused_whole(tmp_path, capsys, name, text, why):
    base = company(tmp_path)
    cid = answering(tmp_path, base)
    drop(tmp_path, name, text)
    capsys.readouterr()
    cn.main(base + ["answer", cid, "--apply"])
    assert why in capsys.readouterr().out
    assert cn.qload(str(tmp_path)) == []
    assert cn.read_journal(str(tmp_path))[-1]["what"] == "answer refused"


def test_bad_values_are_not_proposals(tmp_path):
    base = company(tmp_path)
    cid = answering(tmp_path, base)
    rid = sent_ids(tmp_path)[0]
    drop(tmp_path, "a3.csv", f"id,paid_on,booked\n{rid},21.11.2026,maybe\n")
    cn.main(base + ["answer", cid, "--apply"])
    assert {x["kind"] for x in cn.qload(str(tmp_path))} == {"mismatch"}
