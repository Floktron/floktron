# -*- coding: utf-8 -*-
"""1.1.26: a notification of a task leads to the place of the decision — the page of tasks at that very card
(/m#at=<kind>:<key>); the phone's notification opens it even when a page of the app is already open.
TEST · FICTIONAL — fictional people; push goes to an outbox folder, no network."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import task_notice as tn  # noqa: E402
from test_channels import make_cfg  # noqa: E402


def test_the_link_is_only_a_card_of_the_page():
    assert C.at_link(("mail", "a1", "y")) == "/m#at=mail:a1"
    assert C.at_link(None) == "" and C.at_link(("mail", "a/../x", "y")) == "" and C.at_link(("x" * 11, "a", "y")) == ""


def test_a_task_push_opens_its_card(tmp_path):
    cfg = make_cfg(tmp_path, public_url="https://floktron.fictional.example")
    cfg["channels"]["people"]["site1"]["tasks"] = True
    assert C.choose(cfg, "site1", None, True) == ""
    out = tmp_path / "out"
    C.deliver(cfg, "📬 TEST offer (fictional)", tn.buttons("mail", "a7"), lambda t, m: "", str(out))
    sent = [json.loads(x) for x in open(out / "channels_push.jsonl", encoding="utf-8")]
    assert sent and all(x["headers"]["Click"] == "https://floktron.fictional.example/m#at=mail:a7" for x in sent)


def test_the_page_and_the_phone_go_to_the_card(tmp_path):
    cfg = make_cfg(tmp_path)
    body = CW.page(cfg, C.people(cfg)["manager"])
    assert CW.AT_JS in body and "x.getAttribute('data-k')===k" in CW.AT_JS and "querySelector('.card[data-k=\"'" not in CW.AT_JS
    assert "#at=/.test(to)" in CW.SW_JS                                    # an open app page is moved to the card, not only focused
