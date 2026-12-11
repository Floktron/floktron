# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — one questionnaire in «👥 Team» (stage 1 of the member card): the manager's form opens in the side
panel, one column, by sections, and shows the person's own «👤 About me» read-only; the manager never edits it."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import about_me  # noqa: E402
import team  # noqa: E402
from test_team_nodes import cfg_for  # noqa: E402

KEYS = ("q_kick", "q_new", "s_who", "s_contact", "s_place", "s_access", "own_h", "own_title", "own_call", "own_about",
        "own_skills", "own_lic", "own_none", "own_s")


def test_strings_in_every_language():
    for lang, t in team.TX.items():
        for k in KEYS:
            assert t.get(k), (lang, k)


def test_form_is_sections_in_the_panel():
    js = team.JS
    assert "sec(X.s_who)" in js and "sec(X.s_access)" in js and "inP=!host" in js
    assert "form(p,cell)" not in js                                   # no more form squeezed into a table row
    assert ".tm-g{display:grid;grid-template-columns:1fr;gap:0}" in team.CSS


def test_view_carries_own_about_but_edit_does_not_touch_it(tmp_path):
    cfg = cfg_for(tmp_path)
    assert team.op(cfg, {"op": "add", "lang": "ru", "name": "Anna Paraugs TEST", "role": "worker", "email": "a@fictional.example"})[0] == 200
    assert about_me.save(cfg, "anna", {"title": "Flīzētāja TEST", "skills": "Flīzes"})[0] == 200
    p = [x for x in team.view(cfg)["people"] if x["id"] == "anna"][0]
    assert p["about"]["title"] == "Flīzētāja TEST"
    assert team.op(cfg, {"op": "edit", "id": "anna", "lang": "ru", "name": "Anna Paraugs TEST", "role": "worker",
                         "email": "a@fictional.example", "title": "hacked", "skills": "x"})[0] == 200
    assert about_me.get(cfg, "anna")["title"] == "Flīzētāja TEST" and about_me.get(cfg, "anna")["skills"] == "Flīzes"
