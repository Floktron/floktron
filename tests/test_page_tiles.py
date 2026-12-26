# -*- coding: utf-8 -*-
"""TEST · FICTIONAL: one look of a tile on every page of /m (scripts/page_tiles.py)."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import page_tiles as TL  # noqa: E402

HERE = os.path.join(os.path.dirname(__file__), "..", "scripts")


def test_number_only_when_something_waits_and_text_is_escaped():
    assert "<em" not in TL.tile("🧾", "Receipts", "/m/receipts", n=0)
    assert "<em>3</em>" in TL.tile("🧾", "Receipts", "/m/receipts", n=3)
    h = TL.tile("🧾", "<b>x</b>", '/m?a="><script>', sub="<i>")
    assert "<script>" not in h and "&lt;b&gt;x&lt;/b&gt;" in h and "&lt;i&gt;" in h
    assert TL.tile("⬆", "Go").startswith('<button class="fkpt" type="button"')


def test_line_between_main_and_the_rest_and_empty_places_drop_out():
    a = TL.tile("1", "A", "/a")
    assert TL.grid([a, "", TL.LINE, None], css=False) == f'<div class="fkp">{a}</div>'
    assert TL.grid([a, TL.LINE, a], css=False).count('<hr class="fkph">') == 1
    assert TL.grid([]).count("<div") == 0


def test_one_height_and_two_in_a_row_only_on_a_computer():
    assert "min-height:88px" in TL.CSS and re.search(r"@media\(min-width:900px\)\{\.fkp\{grid-template-columns:repeat\(2", TL.CSS)
