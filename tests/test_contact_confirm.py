# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — confirmed contacts in «👥 Team» (0.89): the letter «confirm your address», the /m/ok page,
the states on the desk, and the bot's «📱 Confirm my number». All people and addresses are made up; letters go to a file."""
import datetime
import hashlib
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "bot"))

import team  # noqa: E402
import worktime  # noqa: E402


def H(s):
    return hashlib.sha256(s.encode()).hexdigest()


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "OUTBOX", str(tmp_path))
    return {"_path": str(tmp_path / "config.yaml"), "telegram": {"data_dir": str(tmp_path), "bot_username": "FictionalTestBot"},
            "company": {"language": "en"},
            "channels": {"enabled": True, "web": {"public_url": "https://tasks.fictional.example"}, "chat": {"enabled": True},
                         "people": {"manager": {"name": "Vadītājs TEST", "manager": True, "chat": True, "role": "boss"}}}}


def letters(cfg):
    p = os.path.join(team.OUTBOX, "team_mail.jsonl")
    return [json.loads(x) for x in open(p, encoding="utf-8")] if os.path.exists(p) else []


def tok(letter):
    return re.search(r"/m/ok\?c=([A-Za-z0-9_\-]+)", letter["text"]).group(1)


def person(cfg, pid):
    return next(p for p in team.view(cfg)["people"] if p["id"] == pid)


def test_a_new_person_gets_one_letter_and_the_link_confirms_only_on_post(cfg):
    st, r = team.op(cfg, {"op": "add", "name": "Līga Paraugs TEST", "email": "liga@fictional.example", "plang": "lv"})
    assert st == 200 and r["mail"] == "sent" and r["sent_to"] == "l•••@fictional.example"
    L = letters(cfg)
    assert len(L) == 1 and L[0]["to"] == "liga@fictional.example" and "Apstipriniet" in L[0]["subject"]
    assert "https://tasks.fictional.example/m/ok?c=" in L[0]["text"] and "t.me/" not in L[0]["text"] and "/m?k=" not in L[0]["text"]
    t = tok(L[0])
    raw = open(team.path(cfg), encoding="utf-8").read()
    assert t not in raw and H(t) in raw                                   # only the fingerprint is kept
    left = datetime.datetime.strptime(team.load(cfg)["liga"]["email_chk"]["until"], "%Y-%m-%d %H:%M") - datetime.datetime.now()
    assert datetime.timedelta(hours=23, minutes=58) < left <= datetime.timedelta(hours=24)      # 0.99.89: 24 hours, was 7 days
    assert person(cfg, "liga")["mail_st"] == "sent"
    assert team.confirm(cfg, t, apply=False) == ("ask", "lv", "l•••@fictional.example")
    assert person(cfg, "liga")["mail_st"] == "sent"                      # looking is not confirming
    assert team.confirm(cfg, t)[0] == "ok" and person(cfg, "liga")["mail_st"] == "ok"
    assert team.confirm(cfg, t)[0] == "bad"                               # once
    assert team.op(cfg, {"op": "confirm_mail", "id": "liga"})[1]["error"] == "already"
    log = open(os.path.join(os.path.dirname(team.path(cfg)), "team.log"), encoding="utf-8").read()
    assert "fictional.example" not in log and t not in log


def test_no_letter_when_switched_off_bad_tokens_and_limits(cfg):
    st, r = team.op(cfg, {"op": "add", "name": "Bez TEST", "email": "bez@fictional.example", "confirm": False})
    assert st == 200 and "mail" not in r and not letters(cfg) and person(cfg, "bez")["mail_st"] == "no"
    for bad in ("", "<script>", "x" * 30, "a" * 200):
        assert team.confirm(cfg, bad)[0] == "bad"
    assert [team.op(cfg, {"op": "confirm_mail", "id": "bez"})[0] for _ in range(4)] == [200, 200, 200, 429]
    d = team.load(cfg)
    d["bez"]["email_chk"]["sent"] = "2020-01-01T08:00"            # 0.99.89: the term counts from the moment the letter was sent
    team.save(cfg, d)
    assert team.confirm(cfg, tok(letters(cfg)[-1]))[0] == "expired" and person(cfg, "bez")["mail_st"] == "expired"
    team.op(cfg, {"op": "add", "name": "Nav TEST"})
    assert team.op(cfg, {"op": "confirm_mail", "id": "nav"})[1]["error"] == "no_email"
    assert team.op(cfg, {"op": "confirm_mail", "id": "manager"})[1]["error"] == "in_config"
    cfg["channels"]["web"]["public_url"] = ""
    team.op(cfg, {"op": "add", "name": "Iekšā TEST", "email": "in@fictional.example"})
    assert person(cfg, "ieksa")["mail_st"] == "no" and team.op(cfg, {"op": "confirm_mail", "id": "ieksa"})[1]["error"] == "no_public"


def test_a_changed_address_is_not_confirmed_again(cfg):
    team.op(cfg, {"op": "add", "name": "Anna TEST", "email": "a1@fictional.example", "phone": "+37120000001"})
    assert team.confirm(cfg, tok(letters(cfg)[-1]))[0] == "ok"
    st, r = team.op(cfg, {"op": "edit", "id": "anna", "name": "Anna TEST", "email": "a2@fictional.example", "phone": "+37120000001"})
    assert st == 200 and r["mail"] == "sent" and letters(cfg)[-1]["to"] == "a2@fictional.example" and person(cfg, "anna")["mail_st"] == "sent"
    old = tok(letters(cfg)[-1])
    team.op(cfg, {"op": "edit", "id": "anna", "name": "Anna TEST", "email": "a3@fictional.example", "phone": "+37120000001", "confirm": False})
    assert team.confirm(cfg, old)[0] == "bad" and person(cfg, "anna")["mail_st"] == "no"     # the letter was for a2
    n = len(letters(cfg))
    team.op(cfg, {"op": "edit", "id": "anna", "name": "Anna TEST", "email": "a3@fictional.example", "phone": "+37120000001", "note": "x"})
    assert len(letters(cfg)) == n                                          # same address — no letter


def test_without_mail_settings_the_desk_says_so(cfg, monkeypatch):
    monkeypatch.setattr(team, "OUTBOX", None)
    st, r = team.op(cfg, {"op": "add", "name": "Pasts TEST", "email": "p@fictional.example"})
    # server test build: no mail on the installation is not a failed letter — nothing is tried, the desk says «not set up»
    assert st == 200 and "mail" not in r and person(cfg, "pasts")["mail_st"] == "off"
    assert team.op(cfg, {"op": "confirm_mail", "id": "pasts"})[1]["error"] == "no_mail"


def test_phone_states_from_the_bot_fingerprint(cfg):
    for name, phone in (("Ok TEST", "+371 2000 0011"), ("Local TEST", "20000012"), ("Diff TEST", "+37120000013"), ("Wait TEST", "+37120000014")):
        team.op(cfg, {"op": "add", "name": name, "phone": phone})
    d = team.load(cfg)
    for pid, cid in (("ok", "901"), ("local", "902"), ("diff", "903")):
        d[pid]["worktime_who"] = cid
    team.save(cfg, d)
    pp = os.path.join(os.path.dirname(team.wt_log(cfg)), "worktime_phones.json")
    worktime._write_json(pp, {"901": {"h": H("37120000011"), "h8": H("20000011"), "ts": "2026-12-03T00:30"},
                              "902": {"h": H("37120000012"), "h8": H("20000012"), "ts": "2026-12-03T00:31"},
                              "903": {"h": H("37129999999"), "h8": H("29999999"), "ts": "2026-12-03T00:32"}})
    P = {p["id"]: p for p in team.view(cfg)["people"]}
    assert (P["ok"]["phone_st"], P["local"]["phone_st"], P["diff"]["phone_st"], P["wait"]["phone_st"]) == ("ok", "ok", "diff", "wait")
    assert P["ok"]["phone_on"] == "03.12"
    assert team.op(cfg, {"op": "remove", "id": "ok"})[0] == 200 and "901" not in worktime._read_json(pp)


def tgs():
    p = os.path.join(team.OUTBOX, "team_tg.jsonl")
    return [json.loads(x) for x in open(p, encoding="utf-8")] if os.path.exists(p) else []


def test_the_desk_asks_the_bot_to_ask_for_the_number(cfg):
    """0.89.4: «📱 Confirm phone» — for a person who joined the bot before phone confirm was on."""
    team.op(cfg, {"op": "add", "name": "Igo TEST", "phone": "+37120000031", "plang": "ru"})
    team.op(cfg, {"op": "add", "name": "Navbota TEST", "phone": "+37120000032"})
    team.op(cfg, {"op": "add", "name": "Beztel TEST"})
    d = team.load(cfg)
    d["igo"]["worktime_who"] = "931"
    team.save(cfg, d)
    assert team.op(cfg, {"op": "confirm_phone", "id": "igo"})[1]["error"] == "phone_off"
    cfg["telegram"]["phone_confirm"] = True
    assert team.view(cfg)["phone_ask"] is True
    st, r = team.op(cfg, {"op": "confirm_phone", "id": "igo"})
    T = tgs()
    assert st == 200 and r["ok"] and len(T) == 1 and T[0]["chat"] == "931" and "Подтверждение номера" in T[0]["text"]
    kb = T[0]["markup"]["keyboard"]
    assert kb[0][0]["request_contact"] is True and kb[1][0]["text"] == "Позже"
    p = person(cfg, "igo")
    assert p["phone_st"] == "asked" and p["phone_on"] == datetime.date.today().strftime("%d.%m")
    raw = open(team.path(cfg), encoding="utf-8").read()
    assert "20000031" in raw and raw.count("20000031") == 1                # the number itself only once, the request keeps a fingerprint
    assert [team.op(cfg, {"op": "confirm_phone", "id": "igo"})[0] for _ in range(3)] == [200, 200, 429]
    assert team.op(cfg, {"op": "confirm_phone", "id": "navbota"})[1]["error"] == "not_joined" and len(tgs()) == 3
    assert team.op(cfg, {"op": "confirm_phone", "id": "beztel"})[1]["error"] == "no_phone"
    assert team.op(cfg, {"op": "confirm_phone", "id": "manager"})[1]["error"] == "in_config"
    team.op(cfg, {"op": "edit", "id": "igo", "name": "Igo TEST", "phone": "+37120000039"})
    assert person(cfg, "igo")["phone_st"] == "no"                          # a new number — the old request does not count
    pp = os.path.join(os.path.dirname(team.wt_log(cfg)), "worktime_phones.json")
    worktime._write_json(pp, {"931": {"h": H("37120000039"), "h8": H("20000039"), "ts": "2026-12-03T11:50"}})
    assert person(cfg, "igo")["phone_st"] == "ok" and team.op(cfg, {"op": "confirm_phone", "id": "igo"})[1]["error"] == "phone_ok"


def test_desk_script_and_texts():
    for lg in ("en", "ru", "lv"):
        X = team.TX[lg]
        assert set(X["mst"]) == {"ok", "sent", "expired", "err", "no", "off"} and set(X["pst"]) == {"ok", "diff", "no", "wait", "asked", "perr"}
        assert all(k in X["err"] for k in ("no_email", "already", "no_public", "limit", "mail_fail", "no_phone", "not_joined", "phone_off", "phone_ok", "limit_tg", "tg_fail"))
        assert X["cp"] and X["cp2"] and X["cp_sent"]
    assert "confirm_mail" in team.JS and "q.confirm" in team.JS and "X.pst" in team.JS and "confirm_phone" in team.JS


def test_the_page_from_the_letter(cfg, tmp_path):
    import http.client
    import threading
    import channels_web
    team.op(cfg, {"op": "add", "name": "Web TEST", "email": "web@fictional.example", "plang": "ru"})
    t = tok(letters(cfg)[-1])
    srv = channels_web.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request(method, path, body=body, headers={"Host": "127.0.0.1", "Content-Type": "application/x-www-form-urlencoded"})
        r = c.getresponse()
        return r.status, r.read().decode()

    st, body = req("GET", "/m/ok?c=" + t)
    assert st == 200 and 'method="post"' in body and "Подтвердить" in body and person(cfg, "web")["mail_st"] == "sent"
    st, body = req("POST", "/m/ok", "c=" + t)
    assert st == 200 and "Адрес подтверждён" in body and person(cfg, "web")["mail_st"] == "ok"
    st, body = req("GET", "/m/ok?c=%3Cscript%3Ealert(1)%3C/script%3E")
    assert st == 200 and "<script>alert" not in body
    srv.shutdown()


def test_bot_takes_only_the_persons_own_number(tmp_path):
    import telegram_bot as tb
    b = object.__new__(tb.Bot)
    sent, helped = [], []
    b.cfg = {"phone_confirm": True}
    b.wt = {"company": {"language": "en"}, "worktime": {"people": {"777": "Bots TEST"}}}
    b.managers = {"111"}
    b.send = lambda cid, text, **k: sent.append((cid, text, k))
    b.team_help = lambda cid: helped.append(cid)
    b.wt_path = lambda: str(tmp_path / "worktime.jsonl")
    b.phone_ask(777)
    kb = sent[-1][2]["markup"]["keyboard"]
    assert kb[0][0]["request_contact"] is True and kb[1][0]["text"] == "Later"
    pp = tmp_path / "worktime_phones.json"
    b.phone_confirm(777, {"from": {"id": 777}, "contact": {"user_id": 555, "phone_number": "+37120000020"}})
    b.phone_confirm(777, {"from": {"id": 777}, "contact": {"user_id": 777, "phone_number": "+37120000020"}, "forward_date": 1})
    assert not pp.exists() or "777" not in json.loads(pp.read_text())
    b.phone_confirm(777, {"from": {"id": 777}, "contact": {"user_id": 777, "phone_number": "37120000020"}})
    d = json.loads(pp.read_text())["777"]
    assert d["h"] == H("37120000020") and d["h8"] == H("20000020") and "20000020" not in pp.read_text()
    assert any(x[0] == 111 and "confirmed" in x[1] for x in sent) and helped == [777]
