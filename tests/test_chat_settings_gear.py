# -*- coding: utf-8 -*-
"""⚙ in the top line of every conversation, for every role: the settings are one tap away, nothing is hidden in the text above
the messages, and nobody gets a button they had no right to. TEST · FICTIONAL — no network."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg, team_id  # noqa: E402

SHELL = lambda cfg, t, b, h="": b  # noqa: E731


def _page(c, pid, cid):
    html = TC.page_conv(c, C.person(c, pid), TC.conv(c, cid), SHELL)[0].split("<script")[0]
    top, rest = html.split('<div id="ms">', 1)
    return top, rest[rest.index('<div id="cs">'):]


def _cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def _dm(c, a, b):
    x = TC.open_dm(c, a, b)
    return (x if isinstance(x, dict) else x[0])["id"]


def test_the_gear_is_there_for_every_role_and_kind(tmp_path):
    c = _cfg(tmp_path)
    for pid, cid in (("boss", "all"), ("w1", "all"), ("boss", team_id(c)), ("w1", team_id(c)), ("boss", _dm(c, "boss", "w1")), ("w1", _dm(c, "boss", "w1"))):
        top, sheet = _page(c, pid, cid)
        line = top[:top.index("</div>")]
        assert line.count('id="cfg"') == 1 and line.rstrip().endswith("</button>")          # the last one in the pinned line
        assert 'id="csx"' in sheet
        assert 'class="lb"' not in top                                                     # no settings in the text above the messages


def test_a_private_conversation_offers_the_same_to_both(tmp_path):
    c = _cfg(tmp_path)
    cid = _dm(c, "boss", "w1")
    ids = [re.findall(r'<button (?:id="(\w+)"|class="mi" data-ttl="(\d+)")', _page(c, p, cid)[1]) for p in ("boss", "w1")]
    assert ids[0] == ids[1] and {x[1] for x in ids[0]} >= {"1", "7", "30"} and {x[0] for x in ids[0]} >= {"stb", "cfb"}
    top, sheet = _page(c, "w1", cid)
    days = TC.dm_ttl(c, TC.conv(c, cid))
    assert f'🔒 <span id="ttl">{days}</span>' in top and sheet.count("✓ ") == 1              # the short mark stays in sight
    assert 'id="cur"' in top and 'id="wm"' in top


def test_rights_did_not_change(tmp_path):
    c = _cfg(tmp_path)
    boss, w = _page(c, "boss", team_id(c))[1], _page(c, "w1", team_id(c))[1]
    assert 'id="arc"' in boss and 'id="clr"' in boss
    assert 'id="arc"' not in w and 'id="clr"' not in w
    assert 'id="arc"' not in _page(c, "boss", "all")[1]
