"""0.80: subscriptions — a quiet note before a renewal (scripts/subscriptions.py, docs/SUBSCRIPTIONS.md).
TEST · FICTIONAL: every company, service, address and amount here is invented."""
import datetime
import json
import os
import sys

import openpyxl
import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import subscriptions as S  # noqa: E402

MAIL_HEAD = ["Date", "Direction", "From / To", "Address", "Organisation", "Subject", "Summary", "Category", "Need",
             "Dates in mail", "Star", "Answered", "Status", "Reminded", "Attachments", "Invoice file", "Message-ID", "Comment"]


def mail(ws, when, who, addr, subj, short, mid):
    ws.append([when, "← received", who, addr, None, subj, short] + [None] * 9 + [mid, None])


@pytest.fixture()
def env(tmp_path):
    base = tmp_path / "floktron_base.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Mail"
    ws.append(MAIL_HEAD)
    mail(ws, "2026-11-20 20:00", "Demo Cloud Team", "billing@democloud.test", "[Reminder] Your Demo Cloud free trial is ending",
         "Demo Cloud free trial ends tomorrow", "<t1@test>")
    mail(ws, "2026-12-01 16:00", "Demo Payments", "payments@democloud.test", "Demo Cloud: платеж получен",
         "Сообщаем, что 1 дек. 2026 г. мы получили ваш платеж в размере 4,05 € в пользу сервиса Demo Cloud", "<p1@test>")
    mail(ws, "2026-12-01 09:00", "Fictional Host", "billing@fichost.test", "Your Hosting package is due to auto-renew",
         "Your hosting package is due for renewal on Dec 16, 2026 but don't worry", "<h1@test>")
    mail(ws, "2026-12-02 09:00", "Fictional Box", "office@ficbox.test", "Automatic payment failed for 123",
         "The automatic payment to renew your subscription failed", "<f1@test>")
    mail(ws, "2026-12-01 10:00", "Supplier TEST Ltd", "invoices@supplier.test", "Payment received — order 77",
         "Thank you, payment received 120,00 EUR", "<r1@test>")     # an ordinary purchase, not a subscription
    mail(ws, "2026-12-01 11:00", "Us", "office@ourcompany.test", "Demo Cloud: payment received", "our own letter", "<own@test>")
    wb.save(base)
    data = tmp_path / "data"
    data.mkdir()
    cfg = {"company": {"language": "en", "timezone": "Europe/Riga"}, "mail": {"user": "office@ourcompany.test"},
           "telegram": {"enabled": True, "manager_chat_ids": [111], "data_dir": str(data)},
           "subscriptions": {"enabled": True, "services": {
               "Demo Cloud": {"match": r"demo\s*cloud", "period": "month", "cancel": "https://example.test/cancel"},
               "Fictional Host": {"match": r"fictional\s*host|fichost", "cancel": "https://example.test/host"}}}}
    cp = tmp_path / "config.yaml"
    cp.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    out = tmp_path / "out"
    acts = data / "task_actions.jsonl"

    def run(day, hour=10, extra=()):
        f = out / "telegram_tasks.jsonl"
        if f.exists():
            f.unlink()
        S.main(["--config", str(cp), "--base", str(base), "--outbox", str(out), "--no-bank", "--today", day, "--hour", str(hour), *extra])
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []

    def press(key, ans):
        with open(acts, "a", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "sub", "key": key, "ans": ans, "chat": "111"}) + "\n")

    def rows():
        w = openpyxl.load_workbook(base)[S.SHEET]
        return {r[1]: dict(zip(S.HEAD, r)) for r in w.iter_rows(min_row=2, values_only=True)}

    return dict(run=run, press=press, rows=rows, base=base, cfg=cfg, cp=cp, mail=lambda *a: _add(base, *a))


def _add(base, *a):
    wb = openpyxl.load_workbook(base)
    mail(wb["Mail"], *a)
    wb.save(base)


def key_of(msg):
    return msg["buttons"][0][0]["callback_data"].split(":")[2]


def test_charge_day_note_with_buttons_and_cancel_page(env):
    m = env["run"]("2026-12-01")
    dc = [x for x in m if "Demo Cloud" in x["text"]]
    assert len(dc) == 1 and "Charged ~4,05 €" in dc[0]["text"] and "Next — 01.01" in dc[0]["text"]
    assert "https://example.test/cancel" in dc[0]["text"]
    assert [b["text"] for b in dc[0]["buttons"][0]] == ["✅ Keep", "⛔ Already cancelled"]
    assert not any("Supplier" in x["text"] or "own letter" in x["text"] for x in m)
    r = env["rows"]()
    assert r["Demo Cloud"]["Next charge"] == "2027-01-01" and r["Demo Cloud"]["How the date is known"].startswith("ESTIMATE")
    assert r["Fictional Host"]["Next charge"] == "2026-12-16" and r["Fictional Host"]["How the date is known"] == "letter 01.12"
    assert r["Demo Cloud"]["ID"].startswith("SUB-")


def test_again_nothing_twice_and_failed_payment_once(env):
    env["run"]("2026-12-01")
    assert env["run"]("2026-12-01") == []
    m = env["run"]("2026-12-02")
    assert sum("automatic payment failed" in x["text"] for x in m) == 1
    assert env["run"]("2026-12-02") == []


def test_quiet_hours_wait_for_morning(env):
    env["run"]("2026-12-01")
    assert env["run"]("2026-12-13", hour=23) == []
    m = env["run"]("2026-12-13", hour=8)
    assert any("Fictional Host renews on 16.12 (in 3 d.)" in x["text"] for x in m)


def test_already_cancelled_then_charged_is_flagged(env):
    env["run"]("2026-12-01")
    host = [x for x in env["run"]("2026-12-13") if "Fictional Host" in x["text"]][0]
    env["press"](key_of(host), "n")
    m = env["run"]("2026-12-14")
    assert env["rows"]()["Fictional Host"]["Status"] == S.ST_CANCELLED and not any("Fictional Host" in x["text"] for x in m)
    env["mail"]("2026-12-16 08:00", "Fictional Host", "billing@fichost.test", "Fictional Host renewal summary",
                "Auto renewal summary: payment received 7,88 USD", "<h2@test>")
    m = env["run"]("2026-12-16")
    assert any(x["text"].startswith("⚠ Fictional Host: charged ~7,88 USD") for x in m)
    assert env["rows"]()["Fictional Host"]["Status"] == S.ST_AFTER
    att = S.attention(env["cfg"], str(env["base"]), datetime.date(2026, 12, 16))
    assert any(a["lvl"] == "bad" and "Fictional Host" in a["text"] for a in att)


def test_keep_stops_notes_until_the_next_period(env):
    env["run"]("2026-12-01")
    dc = [x for x in env["run"]("2026-12-29") if "Demo Cloud renews on 01.01" in x["text"]]
    assert dc and "ESTIMATE" in dc[0]["text"]
    assert any("Demo Cloud" in a["text"] for a in S.attention(env["cfg"], str(env["base"]), datetime.date(2026, 12, 29)))
    env["press"](key_of(dc[0]), "y")
    assert not any("Demo Cloud" in x["text"] for x in env["run"]("2026-12-30"))
    r = env["rows"]()["Demo Cloud"]
    assert r["Status"] == S.ST_KEEP and r["Kept until"] == "2027-01-01"
    assert not any("Demo Cloud" in a["text"] for a in S.attention(env["cfg"], str(env["base"]), datetime.date(2026, 12, 30)))


def test_a_press_from_a_stranger_changes_nothing(env):
    env["run"]("2026-12-01")
    host = [x for x in env["run"]("2026-12-13") if "Fictional Host" in x["text"]][0]
    with open(os.path.join(env["cfg"]["telegram"]["data_dir"], "task_actions.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": "sub", "key": key_of(host), "ans": "n", "chat": "999"}) + "\n")
    env["run"]("2026-12-14")
    assert env["rows"]()["Fictional Host"]["Status"] == S.ST_ACTIVE


def test_switched_off_does_nothing(env):
    cfg = dict(env["cfg"], subscriptions={"enabled": False})
    env["cp"].write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    S.main(["--config", str(env["cp"]), "--base", str(env["base"]), "--no-bank", "--today", "2026-12-01"])
    assert S.SHEET not in openpyxl.load_workbook(env["base"]).sheetnames
    assert S.attention(cfg, str(env["base"]), datetime.date(2026, 12, 1)) == []


def test_period_and_dates():
    d = datetime.date
    assert S.period_of([d(2026, 8, 17), d(2026, 9, 21), d(2026, 10, 18)]) == "month"
    assert S.period_of([d(2025, 11, 6), d(2026, 11, 6)]) == "year"
    assert S.period_of([d(2026, 8, 8), d(2026, 9, 28)]) == "?"
    assert S.add_period(d(2026, 1, 31), "month") == d(2026, 2, 28)
    assert S.date_in("renewal on Dec 16, 2026") == d(2026, 12, 16)
    assert S.date_in("1 дек. 2026 г. мы получили") == d(2026, 12, 1)
    assert S.in_quiet(23, "22-07") and S.in_quiet(6, "22-07") and not S.in_quiet(7, "22-07")


def test_unknown_seller_from_the_statement_is_only_a_row_to_check():
    d = datetime.date
    ev = [dict(src="bank", kind="paid", svc="? Fictionalsoft", date=x, when=None, amt=9.99, cur="EUR", who="FICTIONALSOFT TEST",
               id=f"bank:{i}") for i, x in enumerate([d(2026, 9, 3), d(2026, 10, 3), d(2026, 11, 3)])]
    subs = S.build(ev, S.scfg_of({}), d(2026, 12, 1))
    s = subs["? Fictionalsoft"]
    assert s["per"] == "month" and s["next"] == d(2026, 12, 3) and s["how"].startswith("ESTIMATE")
    once = S.build(ev[:1], S.scfg_of({}), d(2026, 12, 1))
    assert once == {}
