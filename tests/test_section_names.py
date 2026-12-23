"""1.1.26: «✏ Section names» — the company's own words for the sections of the desk, kept with the layout."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import sections  # noqa: E402


def test_names_are_short_plain_lines_of_known_sections():
    base = dict(order=[], pins=[], wpins=[], hidden=[], sec={})
    assert "names" not in sections.clean_layout(base)                               # an older layout stays as it was
    lay = sections.clean_layout(dict(base, names={"obj": "  Объекты   бригады ", "sys": ""}))
    assert lay["names"] == {"obj": "Объекты бригады"}                               # spaces folded, empty = as it comes
    for bad in ({"nope": "x"}, {"obj": "x" * 25}, {"obj": "a<b"}, {"obj": "a\u202eb"}, {"obj": 5}, ["obj"]):
        with pytest.raises(ValueError):
            sections.clean_layout(dict(base, names=bad))


def test_the_script_shows_the_own_name_everywhere_and_every_language_has_the_texts():
    js = sections.JS
    assert "function sn(s){return L.names[s.id]||s.name}" in js
    assert "innerHTML" not in js and "maxLength=24" in js
    for lang in sections.TX:
        assert {"names", "names_t", "save", "cancel"} <= set(sections.TX[lang])
