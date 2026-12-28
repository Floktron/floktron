# -*- coding: utf-8 -*-
"""A card is shown only while its matter is open at the source (scripts/still_open.py) — TEST · FICTIONAL, no network."""
import datetime
import json
import os
import sys
import time

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import action_gate as AG  # noqa: E402
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import gateways as GW  # noqa: E402
import mail_watch as MW  # noqa: E402
import prospects as PR  # noqa: E402
import still_open as SO  # noqa: E402
import subscriptions as SU  # noqa: E402
import task_notice as TN  # noqa: E402

DAY = datetime.timedelta(days=1)


def book(path, sheet, head, rows):
    wb = openpyxl.load_workbook(path) if os.path.exists(path) else openpyxl.Workbook()
    if sheet in wb.sheetnames:
        del wb[sheet]
    ws = wb.create_sheet(sheet)
    ws.append(head)
    for r in rows:
        ws.append([r.get(h) for h in head])
    wb.save(path)


@pytest.fixture
def env(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"}, "telegram": {"data_dir": str(data)},
           "channels": {"enabled": True, "web": {"port": 0, "public_url": "https://test.example", "passkey": {"required": False}},
                        "people": {"boss": {"name": "Boss TEST", "channel": "web", "manager": True}}}}

    def line(kind="", key="", ago=0, text="TEST task"):
        i = f"{abs(hash((kind, key, ago, text))):x}"[:10].rjust(10, "0")
        ts = (datetime.datetime.now() - ago * DAY).strftime("%Y-%m-%d %H:%M")
        C._append(C.paths(cfg)["feed"], {"id": i, "ts": ts, "person": "boss", "text": text,
                                         "buttons": [["✅", f"fk:{kind}:{key}:y"], ["⛔", f"fk:{kind}:{key}:n"]] if kind else []})
        return i

    def off(k, until):
        C._append(C.paths(cfg)["actions"], {"ts": "2026-12-01 10:00", "kind": "son", "key": k, "ans": "y", "person": "boss", "until": until.isoformat()})
    return cfg, str(data), line, off


def keys(cfg):
    return {C.parse(i["buttons"][0][1])[:2] for i in CW.my_feed(cfg, C.people(cfg)["boss"]) if i.get("buttons") and not i.get("closed")}


def test_a_solved_matter_has_no_card(env):
    cfg, data, line, off = env
    a, b = TN.key_of("<a@test>"), TN.key_of("<b@test>")
    old = SU.key_of("y", datetime.date.today() - 20 * DAY)                           # the last charge of a service that has a new date now
    base, radar = os.path.join(data, SO.BASE), os.path.join(data, SO.RADAR)
    for k, key in (("mail", a), ("mail", b), ("gw", "GW-0001"), ("gw", "GW-0002"), ("gw", "GW-0003"), ("sub", "s1"), ("sub", "s2"), ("sub", old),
                   ("prospect", "P-0001"), ("prospect", "P-0002"), ("chat", "c1")):
        line(k, key)
    assert len(keys(cfg)) == 11                                                    # no books at all: everything is shown
    off(f"mail.{a}", datetime.date.today() - DAY)                                   # put off, and its day has come
    book(base, MW.SHEET, MW.HEAD, [{"Message-ID": "<a@test>", "Status": "Answered"}, {"Message-ID": "<b@test>", "Status": "Reminded"}])
    book(base, GW.SHEET, GW.HEAD, [{"ID": "GW-0001", "Status": GW.FOUND + "INV-1"}, {"ID": "GW-0002", "Status": GW.NO_DOC[0]}, {"ID": "GW-0003", "Status": "ask the seller"}])
    book(base, SU.SHEET, SU.HEAD, [{"Service": "x", "Key": "s1", "Status": SU.ST_CANCELLED}, {"Service": "y", "Key": "s2", "Status": SU.ST_ACTIVE}])
    book(radar, PR.SHEET, PR.HEAD, [{"ID": "P-0001", "Decision": "Нет"}, {"ID": "P-0002", "Status": "New"}])
    assert keys(cfg) == {("mail", b), ("gw", "GW-0002"), ("gw", "GW-0003"), ("sub", "s2"), ("prospect", "P-0002"), ("chat", "c1")}
    book(base, MW.SHEET, MW.HEAD, [{"Message-ID": "<a@test>", "Status": "Action needed"}])       # open again, and the other row is gone
    assert ("mail", a) in keys(cfg) and ("mail", b) in keys(cfg)
    with open(base, "wb") as f:
        f.write(b"not a book")
    assert ("sub", "s1") in keys(cfg) and ("gw", "GW-0001") in keys(cfg)               # not checked → shown, never lost


def test_a_question_of_the_gate_ends_with_its_time(env):
    cfg, data, line, _ = env
    line("act", "aaaa")
    line("act", "bbbb")
    assert len(keys(cfg)) == 2
    p = AG._paths(cfg)[0]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"f1": {"id": "aaaa", "until": time.time() + 600}, "f2": {"id": "bbbb", "until": time.time() - 5}}, f)
    assert keys(cfg) == {("act", "aaaa")}


def test_a_message_put_off_comes_back(env):
    cfg, _, line, off = env
    today, P = datetime.date.today(), C.people(cfg)["boss"]
    a, b, c = line(ago=8, text="TEST back today"), line(ago=20, text="TEST still put off"), line(ago=20, text="TEST came back long ago")
    line(ago=8, text="TEST read")
    off(f"inf.{a}", today)
    off(f"inf.{b}", today + 2 * DAY)
    off(f"inf.{c}", today - 9 * DAY)
    page = CW.page(cfg, P)
    msgs = page.split('id="fkinf"')[1].split("<details")[0]
    assert "TEST back today" in msgs and "TEST still put off" in page and "TEST still put off" not in msgs
    assert "TEST came back long ago" not in page and "TEST read" not in page
    k = "fedcba"
    line("chat", k, ago=20)
    assert ("chat", k) not in keys(cfg)
    off(f"chat.{k}", today)
    assert ("chat", k) in keys(cfg)                                                # older than the page shows, but its day is today


def test_a_letter_does_not_carry_what_is_solved(env, tmp_path):
    cfg, data, _, _ = env
    cfg["channels"]["people"]["boss"].update(channel="email", email="boss@test.example")
    book(os.path.join(data, SO.BASE), GW.SHEET, GW.HEAD, [{"ID": "GW-0001", "Status": "Not needed (Telegram ⛔)"}, {"ID": "GW-0002", "Status": GW.NO_DOC[0]}])
    out = str(tmp_path / "out")
    q = C.paths(cfg)["queue"]
    C._append(q, {"person": "boss", "text": "TEST solved", "buttons": [["✅", "fk:gw:GW-0001:y"]]})
    assert C.flush_mail(cfg, out) == 0
    for n in ("1", "2"):
        C._append(q, {"person": "boss", "text": "TEST " + n, "buttons": [["✅", f"fk:gw:GW-000{n}:y"]]})
    assert C.flush_mail(cfg, out) == 1
    with open(os.path.join(out, "channels_mail.jsonl"), encoding="utf-8") as f:
        assert "TEST 2" in (s := f.read()) and "TEST 1" not in s


def test_the_watch_closing_a_letter_by_itself_is_not_an_answer(env):
    cfg, data, line, off = env
    a = TN.key_of("<a@test>")
    line("mail", a, ago=20)
    off(f"mail.{a}", datetime.date.today() - DAY)        # put off, and its day has come
    for st, shown in (("Closed · 14 days", True), ("Closed · 7.5 days", True), ("Closed · service", True), ("Answered", False),
                      ("Closed · Telegram ✅", False), ("Closed · not needed", False), ("closed by phone", False)):
        book(os.path.join(data, SO.BASE), MW.SHEET, MW.HEAD, [{"Message-ID": "<a@test>", "Status": st}])
        assert (("mail", a) in keys(cfg)) is shown, st


def test_a_charge_leaves_only_when_its_service_has_another_date(env):
    cfg, data, line, off = env
    k = SU.key_of("x", datetime.date.today())
    line("sub", k)
    b = os.path.join(data, SO.BASE)
    book(b, SU.SHEET, SU.HEAD, [{"Service": "x", "Key": "", "Status": SU.ST_ACTIVE}, {"Service": "y", "Key": "s2", "Status": SU.ST_ACTIVE}])
    assert ("sub", k) in keys(cfg)                       # the date of this service is not known now: nothing says it is closed
    book(b, SU.SHEET, SU.HEAD, [{"Service": "x", "Key": SU.key_of("x", datetime.date.today() + 30 * DAY), "Status": SU.ST_ACTIVE}])
    assert ("sub", k) not in keys(cfg)
