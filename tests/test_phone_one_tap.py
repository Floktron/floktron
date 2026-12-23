# -*- coding: utf-8 -*-
"""1.1.26: on the phone page a double tap is one tap — a second press within 700 ms is let go and the keyboard closes.
TEST · FICTIONAL — the page is built for a fictional person; nothing is sent."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
from test_channels import make_cfg  # noqa: E402


def test_every_press_on_the_page_goes_through_the_one_tap_guard(tmp_path):
    cfg = make_cfg(tmp_path)
    body = CW.page(cfg, C.people(cfg)["manager"])
    assert "function tap(){var n=Date.now();if(n-LT<700)return false" in body and ".blur()" in body
    assert "function act(c,a,b){if(!tap()){back(c);return}" in body             # a swipe let go comes back, it does not vanish
    for b in ("data-zd", "data-zu", "data-arok", "data-aru"):
        assert f"button[{b}]').forEach(function(b){{b.onclick=function(){{if(!tap())return;" in body
