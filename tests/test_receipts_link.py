# -*- coding: utf-8 -*-
"""A notification about a receipt leads to it even when the sign-in is closed, and waits for the right account.
TEST · FICTIONAL — invented people, no network."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_receipts import cfg, hand_in  # noqa: E402,F401
import channels_web as CW  # noqa: E402
import receipts as RC  # noqa: E402
import team_chat as TC  # noqa: E402


class H:
    def __init__(self, path, accept="text/html"):
        self.path, self.headers = path, {"Accept": accept}

    def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
        self.out = (code, body, extra or {})


def opened(path, accept="text/html"):
    h = H(path, accept)
    TC.locked(h, "GET")
    return h.out


def test_the_closed_sign_in_keeps_the_receipt():
    for p in ("/m/receipts", "/m/receipts?g=acc", "/m/receipts?id=17"):
        code, body, _ = opened(p)
        assert code == 200 and f'u:"{p}"' in body and 'location.replace("/m")' in body
    for p in ("/m/receipts?g=evil", '/m/receipts?id=1"</script>', "/m/receipts?id=", "/m/receipts?id=1\n", "//evil.example/m/receipts", "/m/week", "/m/receipts/f/1"):
        assert opened(p)[0] == 303 and opened(p)[2] == {"Location": "/m"}
    assert opened("/m/receipts?id=17", "*/*")[0] == 403


def test_the_page_waits_for_the_right_account(cfg):
    rid = hand_in(cfg)
    p = RC.page_one(cfg, {"id": "w2"}, str(rid))
    assert f'data-back="/m/receipts?id={rid}"' in p and 'data-n="w2"' in p
    assert 'data-back="/m/receipts?g=acc"' in RC.page_list(cfg, {"id": "w1"}, "acc") and 'data-back="/m/receipts"' in RC.page_one(cfg, {"id": "w2"}, '"><b>')
    assert "alien" not in RC.page_one(cfg, {"id": "w1"}, str(rid)) + RC.page_list(cfg, {"id": "boss"}, "acc") + RC.page_list(cfg, {"id": "w1"}, "mine")


def test_a_list_of_others_shows_the_own_receipts_and_no_words(cfg):
    rid = hand_in(cfg)
    one, mine = RC.page_one(cfg, {"id": "w2"}, str(rid)), RC.page_list(cfg, {"id": "w1"}, "mine")
    for g in ("team", "acc"):
        p = RC.page_list(cfg, {"id": "w1"}, g)
        assert p.replace(RC._alien(f"/m/receipts?g={g}", "w1"), "") == mine and " hidden>" in RC._alien("/m/receipts", "w1")
    assert RC.tx(cfg)["only_one"] in one and f'data-id="{rid}"' not in one and "hidden" not in one.split("alien")[1][:80]


def test_the_home_page_does_not_send_the_same_account_back(cfg):
    p = CW.page(cfg, {x["id"]: x for x in CW.C.people(cfg).values()}["w1"])
    assert 'b.n==="w1")return' in p and "@ME@" not in p
