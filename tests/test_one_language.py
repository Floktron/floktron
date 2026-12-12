# -*- coding: utf-8 -*-
"""1.0.2 — one language on a page: pages and notices are written in English, Latvian and Russian; with another company
language both the page and the buttons of a notice are English, never a mix. TEST · FICTIONAL."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import task_notice as TN  # noqa: E402


def test_the_language_of_pages_and_notices():
    assert [TN.ui_lang(x) for x in ("en", "lv", "ru", "RU", "lt", "et", "de", "pl", "", None)] == ["en", "lv", "ru", "ru", "en", "en", "en", "en", "en", "en"]


def test_buttons_of_a_notice_follow_it():
    for kind in ("mail", "gw", "sub", "prospect"):
        en = [b["text"] for b in TN.buttons(kind, "k1", "en")[0]]
        for lang in ("lt", "et", "de", "pl"):
            assert [b["text"] for b in TN.buttons(kind, "k1", lang)[0]] == en
        assert [b["text"] for b in TN.buttons(kind, "k1", "ru")[0]] != en and [b["text"] for b in TN.buttons(kind, "k1", "lv")[0]] != en


def test_every_notice_to_the_manager_takes_the_language_through_ui_lang():
    """The modules that write a notice read company.language only through ui_lang."""
    for name in ("gateways.py", "mail_watch.py", "subscriptions.py", "content_check.py", "update_check.py"):
        src = open(os.path.join(ROOT, "scripts", name), encoding="utf-8").read()
        assert "ui_lang(" in src, name
        assert not re.search(r'lang = \(?company\.get\("language", "en"\)', src), name
