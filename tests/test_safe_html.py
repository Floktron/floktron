# -*- coding: utf-8 -*-
"""A letter filled with the same characters is read in moments, and an ordinary one gives the same result as before
(scripts/safe_html.py). TEST · FICTIONAL, no network."""
import datetime
import os
import random
import re
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import collect_replies as CR  # noqa: E402
import gateways as G  # noqa: E402
import mail_watch as MW  # noqa: E402
import meeting_links as ML  # noqa: E402
import safe_html as SH  # noqa: E402

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
CTX = dict(own=set(), tz=UTC, now=NOW, important={}, system=re.compile("FLOKTRON"))
READERS = {"meetings": ML.parse_mail, "mail": lambda r: MW.analyse(r, CTX), "gateways": lambda r: G.analyse(r, "b", UTC, NOW),
           "replies": lambda r: CR.parse(r, ["me@firm.example"])}


@pytest.mark.parametrize("unit", ["<a ", '<a href="', "<a href=x>", "<", "<style>", "<script", "<tr ", "<tr><td>", "\n", "\t \n", " ", "✍️",
                                  "meeting id   ", "password      "])
def test_a_letter_of_the_same_characters_is_read_in_moments(unit):
    for kind in ("html", "plain"):
        raw = ("From: a <a@b.example>\nSubject: FLOKTRON#20261226-L1 T:T1 +\nMessage-ID: <1@x.example>\nDate: Sat, 26 Dec 2026 09:00:00 +0200\n"
               f'MIME-Version: 1.0\nContent-Type: text/{kind}; charset="utf-8"\nContent-Transfer-Encoding: 8bit\n\n'
               + (unit * (300_000 // len(unit)))).encode("utf-8")
        for name, read in READERS.items():
            t = time.monotonic()
            read(raw)
            assert time.monotonic() - t < 6, (name, kind)              # before: minutes


def test_the_same_result_as_the_ordinary_patterns():
    rnd = random.Random(7)
    parts = ["<a href='u1'>", '<a class=x href="u2" id=1>', "<a name=q>", "</a>", "</A>", "text", "<b>", "</b>", "<", ">", " ", "\n", "<style>", "</style>",
             "<SCRIPT x>", "</script>", "<tr>", "<tr class=a>", "</tr>", "<td>", "</td>", "<th>", "</th>"]
    for _ in range(4000):
        h = "".join(rnd.choice(parts) for _ in range(rnd.randint(1, 14)))
        assert SH.no_tags(h) == re.sub(r"<[^>]+>", " ", h)
        assert SH.no_blocks(h) == re.sub(r"(?is)<(style|script).*?</\1>", " ", h), h
        assert SH.links(h) == re.findall(r'(?is)<a\s[^>]*?href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>', h), h
        assert SH.no_links(h) == re.sub(r"(?is)<a\s[^>]*>.*?</a>", " ", h), h
        assert [x[2] for x in SH.pairs(h, "tr")] == re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", h), h


def test_a_bracket_inside_an_address_does_not_hide_the_link():
    assert SH.links('<a href="https://x.example/?a>b">open</a>') == [("https://x.example/?a>b", "open")]


def test_an_ordinary_body_is_not_changed():
    body = "Hello,\n\n   two    spaces\n\n\n\nBest regards\n"
    assert SH.tame(body) == body and len(SH.tame("a" * 900_000)) == SH.LIMIT
