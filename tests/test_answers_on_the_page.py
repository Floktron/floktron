# -*- coding: utf-8 -*-
"""A manager who has a device answers on their own page: a new device, the old device of a person and a new link are not decided
or shown in Telegram any more (scripts/passkey.py, scripts/page_guard.py); a press counts only when the button was under the
message and the person may decide it (scripts/bot/telegram_bot.py, scripts/task_notice.py, scripts/tasks_tidy.py).
TEST · FICTIONAL — fictional people; no network: Telegram is a list in memory, the «phone» is the test's own key."""
import json
import os
import re
import sys

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import dashboard as DB  # noqa: E402
import page_guard as PG  # noqa: E402
import passkey as PK  # noqa: E402
import task_notice as TN  # noqa: E402
import tasks_tidy as TT  # noqa: E402
from test_idle_devices import ANDROID, DAY, IPHONE, Phone, env, make_cfg  # noqa: E402,F401
from test_manager_lock import signed  # noqa: E402
from test_task_buttons import actions, bot, msg  # noqa: E402,F401


def press(cfg, kind, key, ans="y", chat="111", **kw):
    path = C.paths(cfg)["actions"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict({"ts": "TEST", "chat": chat, "by": "@TEST", "kind": kind, "key": key, "ans": ans}, **kw)) + "\n")


def guard(cfg, pks):
    g = PG.Guard(cfg)
    g.passkeys = pks
    press(cfg, "guard", "nothing")
    g.process()                                                        # reads presses from here on
    return g


def on_page(cfg, pks, phone, wid, ans="y"):
    """The manager's answer on the page, signed by their device."""
    u = C.people(cfg)["manager"]
    fp = next(x[1] for x in pks.dev_waiting() if x[0] == wid)
    return CW.act_api(cfg, pks, u, "answer", signed(phone, wid, fp, ans))[0]


def two(env):
    cfg, pks, sent, later = env
    boss, w = Phone(pks, cfg, ANDROID), Phone(pks, cfg, IPHONE, pid="site1")
    assert w.register() and boss.register()
    sent.clear()
    return cfg, pks, sent, later, boss, w


# ------------------------------------------------------------------ devices
def test_a_new_device_of_a_person_is_allowed_on_the_page(env):
    cfg, pks, sent, _ = env
    boss = Phone(pks, cfg, ANDROID)
    assert boss.register()
    sent.clear()
    w = Phone(pks, cfg, IPHONE, pid="site1")
    r = w.api("ask")[1]
    assert not any(m["buttons"] for m in sent) and "top of your page" in sent[-1]["text"]
    assert "not in Telegram" in pks.on_press("ask-" + r["id"], True)[0][0]
    assert not w.api("reg-opts", {"id": r["id"]})[1].get("ok")
    (wid, _fp, _what, text), = pks.dev_waiting()
    assert wid == "d-" + r["id"] and r["num"] in text and "Jānis TEST" in text
    assert CW.act_api(cfg, pks, C.people(cfg)["site1"], "answer", signed(boss, wid, _fp, "y"))[0] == 403   # not a manager
    assert on_page(cfg, pks, boss, wid) == 200 and pks.dev_waiting() == []
    assert w.api("reg-opts", {"id": r["id"]})[1]["ok"]


def test_no_may_still_come_from_telegram(env):
    cfg, pks, sent, _ = env
    assert Phone(pks, cfg, ANDROID).register()
    w = Phone(pks, cfg, IPHONE, pid="site1")
    aid = w.api("ask")[1]["id"]
    pks.on_press("ask-" + aid, False)
    assert pks.dev_waiting() == [] and not w.api("reg-opts", {"id": aid})[1].get("ok")


def test_two_devices_by_one_link_are_told_apart_on_the_page(env):
    cfg, pks, sent, _ = env
    boss = Phone(pks, cfg, ANDROID)
    assert boss.register()
    a, b = Phone(pks, cfg, IPHONE, pid="site1"), Phone(pks, cfg, ANDROID, pid="site1")
    ra, rb = a.api("ask", {"dt": "a" * 32})[1], b.api("ask", {"dt": "b" * 32})[1]
    assert sent[-1]["buttons"] == [] and ra["num"] in sent[-1]["text"] and rb["num"] in sent[-1]["text"]
    wait = {x[0]: x[3] for x in pks.dev_waiting()}
    assert set(wait) == {"d-" + ra["id"], "d-" + rb["id"]} and all("DIFFERENT" in t for t in wait.values())
    assert on_page(cfg, pks, boss, "d-" + ra["id"]) == 200
    assert a.api("reg-opts", {"id": ra["id"]})[1]["ok"] and not b.api("reg-opts", {"id": rb["id"]})[1].get("ok")
    assert pks.dev_waiting() == []


def test_the_old_device_is_turned_off_on_the_page(env):
    cfg, pks, sent, later, boss, w = two(env)
    new = Phone(pks, cfg, ANDROID, pid="site1")
    assert new.api("ask")[0] == 403 and sent[-1]["buttons"] == [] and "top of your page" in sent[-1]["text"]
    (wid, fp, _what, text), = pks.dev_waiting()
    assert wid.startswith("o-") and "Android" in text and "iPhone" in text
    assert "not in Telegram" in pks.on_press("off-site1", True)[0][0] and w.login()[0] == 200
    assert on_page(cfg, pks, boss, wid, "n") == 200 and w.login()[0] == 200
    assert new.api("ask")[0] == 403 and pks.dev_waiting() == []          # after «No» it is quiet for an hour
    later(2 / 24)
    assert new.api("ask")[0] == 403
    (wid2, _, _, _), = pks.dev_waiting()
    assert wid2 != wid and on_page(cfg, pks, boss, wid2) == 200
    assert not pks.enabled("site1") and pks.dev_waiting() == []
    assert new.api("ask")[0] == 200                                     # now the link takes one new device


def test_before_a_manager_has_a_device_telegram_decides_as_before(env):
    cfg, pks, sent, _ = env
    w = Phone(pks, cfg, IPHONE, pid="site1")
    aid = w.api("ask")[1]["id"]
    assert sent[-1]["buttons"] and pks.dev_waiting() == []
    pks.on_press("ask-" + aid, True)
    assert w.api("reg-opts", {"id": aid})[1]["ok"]


# ------------------------------------------------------------------ links
def keys(cfg):
    return {p: u["key"] for p, u in C.people(cfg).items()}


def no_links(cfg, sent, old):
    text = "\n".join(m["text"] for m in sent)
    assert not re.search(r"[?&]k=", text) and not any(x in text for x in list(keys(cfg).values()) + list(old.values()))


def test_sign_out_everywhere_shows_no_link_and_keeps_the_managers(env):
    cfg, pks, sent, _, boss, w = two(env)
    g, old, ep = guard(cfg, pks), keys(cfg), dict(pks.load()["epoch"])
    press(cfg, "guard", "out")
    g.process()
    now = keys(cfg)
    assert now["site1"] != old["site1"] and now["manager"] == old["manager"]
    assert pks.load()["epoch"]["manager"] == ep.get("manager", 0) + 1     # the open sign-ins are closed, the device stays
    assert boss.login()[0] == 200
    no_links(cfg, sent, old)
    assert "Team" in "\n".join(m["text"] for m in sent)


def test_a_new_link_and_not_me_show_no_link(env):
    cfg, pks, sent, _, boss, w = two(env)
    g, old = guard(cfg, pks), keys(cfg)
    press(cfg, "guard", "key-site1")
    g.process()
    assert keys(cfg)["site1"] != old["site1"]
    with g.lock:
        g.load()["pending"]["ab12"] = {"pid": "site1", "fp": "x"}
        g.save()
    k2 = keys(cfg)["site1"]
    press(cfg, "guard", "dev-ab12")
    g.process()
    assert keys(cfg)["site1"] != k2 and g.load()["closed"]
    press(cfg, "guard", "open")
    g.process()
    assert not g.load()["closed"]
    no_links(cfg, sent, dict(old, k2=k2))


def test_without_a_managers_device_the_link_comes_to_telegram(env):
    cfg, pks, sent, _ = env
    g = guard(cfg, pks)
    press(cfg, "guard", "key-site1")
    g.process()
    assert keys(cfg)["site1"] in "\n".join(m["text"] for m in sent)


def test_texts_of_all_languages_have_the_same_places():
    for mod, base in ((PK, "T"), (PG, "TEXT")):
        en, src = mod.ONPAGE["en"], getattr(mod, base, None)
        for lang, d in mod.ONPAGE.items():
            assert set(d) == set(en)
            for k, v in d.items():
                assert set(re.findall(r"\{(\w+)\}", v)) == set(re.findall(r"\{(\w+)\}", en[k])), (lang, k)
        assert src is None or set(mod.ONPAGE) <= set(src)


# ------------------------------------------------------------------ presses
def q(data, chat, m, name="demo_test"):
    return {"callback_query": {"id": "q", "data": data, "from": {"id": chat, "first_name": name}, "message": m}}


def test_a_button_that_was_not_under_the_message_is_not_taken(bot):
    b, api, tmp = bot
    m = {"message_id": 5, "chat": {"id": 222}, "text": "📬 TEST", "reply_markup": {"inline_keyboard": TN.buttons("task", "T1", "en")}}
    for data in ("fk:inv:INV-1:y", "fk:task:T2:y", "fk:pk:ask-1:y"):
        b.handle(q(data, 222, m))
    b.handle(q("fk:inv:INV-1:y", 222, {"message_id": 6, "chat": {"id": 222}, "text": "no buttons here"}))
    assert actions(tmp) == []
    b.handle(q("fk:task:T1:y", 222, m))
    assert [a["key"] for a in actions(tmp)] == ["T1"]


def test_a_message_known_as_sent_is_taken_without_its_buttons(bot):
    b, api, tmp = bot
    (tmp / "task_sent.jsonl").write_text(json.dumps({"chat": "222", "mid": 7, "y": "fk:task:T7:y"}) + "\n")
    m = {"message_id": 7, "chat": {"id": 222}, "text": "📬 TEST"}
    b.handle(q("fk:task:T8:y", 222, m))
    assert actions(tmp) == []
    b.handle(q("fk:task:T7:n", 222, m))
    assert [(a["key"], a["ans"]) for a in actions(tmp)] == [("T7", "n")]


CFG = {"telegram": {"manager_chat_ids": ["111"], "team_chat_ids": ["222"]},
       "channels": {"enabled": True, "people": {"boss": {"name": "Anna TEST", "manager": True}, "acc": {"name": "Ilze TEST", "accountant": True},
                                                "asst": {"name": "Asst TEST", "accountant": True, "acc_level": 1}, "w": {"name": "Jānis TEST", "tasks": True}}}}


def lines(tmp_path, *rows):
    p = tmp_path / "task_actions.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("who", [dict(chat="222", by="@worker"), dict(chat="222", by="desk"), dict(chat="222", by="web", person="boss"),
                                 dict(chat="web", by="web", person="w"), dict(chat="email", by="email", person="boss"), {}])
def test_an_invoice_is_not_decided_by_anybody_else(tmp_path, who):
    p = lines(tmp_path, dict(who, kind="inv", key="INV-1", ans="y"), dict(who, kind="invq", key="INV-2", ans="c"),
              dict(who, kind="task", key="T1", ans="y"))
    assert TT.invoice_presses(p, CFG) == {} and TT.check_presses(p, CFG) == {} and TT.desk_presses(p) == {}


@pytest.mark.parametrize("who", [dict(chat="111", by="@boss"), dict(chat="desk", by="desk"), dict(chat="web", by="web", person="boss")])
def test_the_manager_decides_an_invoice(tmp_path, who):
    assert TT.invoice_presses(lines(tmp_path, dict(who, kind="inv", key="INV-1", ans="y")), CFG) == {"INV-1": "y"}


def test_the_payment_question_is_for_the_manager_and_the_chief_accountant(tmp_path):
    row = lambda pid: dict(chat="web", by="web", person=pid, name=pid, kind="invq", key=pid, ans="c")  # noqa: E731
    assert set(TT.check_presses(lines(tmp_path, row("boss"), row("acc"), row("asst"), row("w")), CFG)) == {"boss", "acc"}


def test_the_dashboard_follows_only_the_manager(tmp_path):
    lines(tmp_path, dict(chat="222", by="desk", kind="inv", key="I1", ans="y"), dict(chat="222", by="@w", kind="son", key="inv.I2", ans="y", until="2099-01-01"),
          dict(chat="222", by="@w", kind="upd", key="9.9.9", ans="n"), dict(chat="111", by="@boss", kind="inv", key="I3", ans="y"))
    assert "I3" in str(DB.pressed(CFG, str(tmp_path))) and "I1" not in str(DB.pressed(CFG, str(tmp_path))) and "I2" not in str(DB.pressed(CFG, str(tmp_path)))
    assert DB.update_presses(CFG, str(tmp_path), __import__("datetime").date(2026, 12, 26)) == {}


def test_a_forged_press_does_not_send_an_invoice_to_payment(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invoices"
    ws.append(["ID", "Supplier", "Document no.", "Total", "Status", "Due", "Tasks", "Reg. / VAT no."])
    ws.append(["INV-1", "FAKE SUPPLIER TEST", "77", 4900, "On hold · unknown supplier", "2027-01-10", "", "LV00000000000"])
    wb.create_sheet("Tasks").append(["ID"])
    p = lines(tmp_path, dict(chat="222", by="@worker", kind="inv", key="INV-1", ans="y"))
    TT.apply_invoice_presses(wb, CFG, str(tmp_path / "b.xlsx"), TT.invoice_presses(p, CFG), __import__("datetime").date(2026, 12, 26))
    assert ws["E2"].value == "On hold · unknown supplier"
