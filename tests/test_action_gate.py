# -*- coding: utf-8 -*-
"""A person's «yes» through another channel (scripts/action_gate.py). TEST · FICTIONAL — no network, a fake Telegram."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import action_gate as G  # noqa: E402
import channels as C  # noqa: E402
from mail import send as S  # noqa: E402

CFG = {"company": {"language": "en"}, "telegram": {"manager_chat_ids": [111]}}


@pytest.fixture
def gate(tmp_path, monkeypatch):
    actions = tmp_path / "task_actions.jsonl"
    monkeypatch.setattr(C, "paths", lambda cfg: {"actions": str(actions)})
    asked, said = [], []

    def ask(cfg, text, buttons):
        asked.append((text, buttons))
        return ""

    def run(kind="iban-ok", args=("TEST Demo Druka", "LV00TEST0000000000001"), cfg=CFG, **kw):
        return G.confirm(cfg, kind, "TEST · FICTIONAL Demo Druka → LV00…0001", list(args), data=str(tmp_path),
                         out=said.append, ask=ask, **kw)

    def press(ans, chat=111, aid=None, ts="2099-01-01 00:00"):
        aid = aid or asked[-1][1][0][1].split(":")[2]
        with open(actions, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": ts, "chat": str(chat), "kind": "act", "key": aid, "ans": ans}) + "\n")
    run.asked, run.said, run.press, run.dir = asked, said, press, tmp_path
    return run


def test_the_first_run_only_asks(gate):
    assert gate() is False
    assert len(gate.asked) == 1 and "confirm a supplier's bank account" in gate.asked[0][0]
    assert [b[1][-2:] for b in gate.asked[0][1]] == [":y", ":n"]
    assert gate() is False and len(gate.asked) == 1                 # the second run waits, it does not ask again


def test_after_allow_the_same_command_acts_once(gate):
    gate()
    gate.press("y")
    assert gate() is True
    assert gate() is False and len(gate.asked) == 2                 # one «yes» = one run; the next asks anew


def test_no_means_no(gate):
    gate()
    gate.press("n")
    assert gate() is False and "«No»" in gate.said[-1]


def test_another_argument_is_another_action(gate):
    gate()
    gate.press("y")
    assert gate(args=("TEST Demo Druka", "LV00TEST0000000000002")) is False        # the «yes» was for another account
    assert len(gate.asked) == 2


def test_a_press_from_another_chat_or_an_old_one_does_not_count(gate):
    gate()
    gate.press("y", chat=222)                                       # a team member, not the manager
    assert gate() is False
    gate.press("y", ts="2000-01-01 00:00")                          # older than the question
    assert gate() is False


def test_the_first_answer_stands(gate):
    gate()
    gate.press("n")
    gate.press("y")
    assert gate() is False


def test_an_answer_expires(gate):
    import time
    gate(now=time.time() - 2 * 3600)
    gate.press("y")
    assert gate() is False and len(gate.asked) == 2


def test_when_nobody_could_be_asked_nothing_is_done(gate, tmp_path):
    ok = G.confirm(CFG, "trust", "TEST", ["x"], data=str(tmp_path), out=gate.said.append, ask=lambda *a: "Telegram: down")
    assert ok is False and "nothing done" in gate.said[-1]


def test_no_channel_works_as_before_and_says_so(gate):
    assert gate(cfg={"company": {"language": "en"}}) is True
    assert "No channel" in gate.said[-1] and not gate.asked


def test_off_is_off(gate):
    assert gate(cfg=dict(CFG, actions={"confirm": "off"})) is True and not gate.asked


def test_the_journal_has_a_chain_and_no_account_number(gate):
    gate()
    gate.press("y")
    gate()
    log = os.path.join(str(gate.dir), "actions_gate.jsonl")
    assert S.verify_journal(log)[0]
    raw = open(log, encoding="utf-8").read()
    assert "LV00TEST" not in raw and "asked (telegram)" in raw and "allowed" in raw
    with open(log, "w", encoding="utf-8") as f:
        f.write(raw.replace("asked (telegram)", "allowed — done", 1))      # a line changed afterwards
    ok, lines = G.check(CFG, str(gate.dir))
    assert not ok and any("❌" in x for x in lines)


def test_unknown_kind_is_refused(gate):
    with pytest.raises(ValueError):
        G.confirm(CFG, "pay", "x", [], data=str(gate.dir))


def test_russian_text(gate):
    gate(cfg=dict(CFG, company={"language": "ru"}))
    assert "подтвердить банковский счёт поставщика" in gate.asked[0][0]


# ------------------------------------------------------------------ the answer signed by the manager's phone (Face ID)
def _phone(tmp_path, monkeypatch):
    import hashlib
    import channels_web as CW
    import passkey as PK
    import page_guard as PG
    from test_page_guard import CID, ORIGIN, Q, RPH, cdata, make_cfg, sign
    sent = []
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: sent.append((text, buttons)) or "")
    cfg = make_cfg(tmp_path)
    pk = PK.Passkeys(cfg)
    st = pk.load()
    st["creds"]["manager"] = [{"id": PK.b64u(CID), "x": hex(Q[0]), "y": hex(Q[1]), "count": 0}]
    pk.save(st)
    u = dict(C.people(cfg)["manager"], id="manager")

    def answer(aid, ans, sign_for=None, origin=ORIGIN):
        o = CW.act_api(cfg, pk, u, "opts", {"id": sign_for or aid, "ans": ans})[1]
        ad = RPH + bytes([0x05]) + (1).to_bytes(4, "big")
        cd = cdata("webauthn.get", o["challenge"], origin)
        return {"act": aid, "ans": ans, "id": PK.b64u(CID), "clientDataJSON": PK.b64u(cd), "authenticatorData": PK.b64u(ad),
                "signature": PK.b64u(sign(ad + hashlib.sha256(cd).digest()))}
    return cfg, pk, u, sent, answer, CW


def test_with_sign_in_protection_the_answer_is_signed_by_the_phone(tmp_path, monkeypatch):
    cfg, pk, u, sent, answer, CW = _phone(tmp_path, monkeypatch)
    said = []
    run = lambda acc="LV00TEST0000000000001": G.confirm(cfg, "iban-ok", "TEST · FICTIONAL", ["TESTDEMO", acc], out=said.append)   # noqa: E731
    assert G.channel(cfg) == "passkey"
    assert run() is False
    assert sent[-1][1] is None and "Face ID" in sent[-1][0]                    # no buttons in Telegram
    aid, fp, what, text = G.waiting(cfg)[0]
    assert "🔐" in CW.act_card(cfg, u) and aid in CW.act_card(cfg, u)
    assert CW.act_card(cfg, dict(C.people(cfg)["site1"], id="site1")) == ""    # not a manager — sees nothing
    card = CW.act_card(cfg, u)
    assert card.startswith('<div id="fkact">') and f'data-actx="{aid}"' in card   # on top of the page, can be put away with «×» or a swipe
    src = open(CW.__file__, encoding="utf-8").read()
    assert "inner = (part(lambda: act_card(cfg, u))" in src                                 # the first thing on /m
    # a line written straight into the file — by a program, by anyone — is not an answer
    C.record(cfg, "act", aid, "y", "111", "manager")
    C.record(cfg, "act", aid, "y", "page", "manager", pk={"id": "x", "clientDataJSON": "", "authenticatorData": "", "signature": ""})
    assert run() is False
    # a signature from another web site, or one made for «No», cannot say «Allow»
    assert CW.act_api(cfg, pk, u, "answer", answer(aid, "y", origin="https://evil.example"))[0] == 403
    no = answer(aid, "n")
    assert CW.act_api(cfg, pk, u, "answer", dict(no, ans="y"))[0] == 403
    assert CW.act_api(cfg, pk, dict(u, manager=False), "answer", answer(aid, "y"))[0] == 403
    assert run() is False
    good = answer(aid, "y")
    assert CW.act_api(cfg, pk, u, "answer", good)[0] == 200
    assert G.waiting(cfg) == [] and CW.act_card(cfg, u) == ""                  # answered — the card is not offered again, even before the command runs
    assert run() is True and G.waiting(cfg) == []
    # the «yes» was for that account only
    assert run("LV00TEST0000000000002") is False
    aid2 = G.waiting(cfg)[0][0]
    assert CW.act_api(cfg, pk, u, "answer", dict(good, act=aid2))[0] == 403    # the old question is gone …
    C.record(cfg, "act", aid2, "y", "page", "manager", pk={k: good[k] for k in ("id", "clientDataJSON", "authenticatorData", "signature")})
    assert run("LV00TEST0000000000002") is False                               # … and its signature does not fit the new one
