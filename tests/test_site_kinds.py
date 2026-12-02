# -*- coding: utf-8 -*-
"""Sites — the kinds of work of the passport (0.84): the list by industry in groups, «other» in the person's own words,
the company's own list. TEST · FICTIONAL — a fictional company and fictional people; no network."""
import json
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import TEAM, make_cfg  # noqa: E402

PACKS = ("construction", "logistics", "production", "rental", "services", "wholesale")


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


@pytest.fixture
def sid(cfg):
    return ST.create(cfg, "boss", "House TEST 12", TEAM)[0]


def test_every_industry_pack_has_kinds_in_three_languages():
    for p in PACKS:
        with open(os.path.join(ROOT, "templates", "industry", p + ".json"), encoding="utf-8") as f:
            wk = json.load(f)["work_kinds"]
        ids = [x["id"] for g in wk for x in g["items"]]
        assert 5 <= len(ids) <= 30 and len(ids) == len(set(ids)) and "other" not in ids, p
        assert all(re.match(r"^[a-z_]{1,20}$", i) for i in ids), p
        for g in wk:
            assert all(g["group"].get(k) for k in ("en", "lv", "ru")), p
            assert all(x.get(k) for x in g["items"] for k in ("en", "lv", "ru")), p


def test_construction_is_the_default_and_keeps_the_old_keys(cfg):
    K = ST.kinds(cfg)
    keys = [k for _, items in K for k, _ in items]
    assert len(K) == 6 and "tiles" in keys and "clean" in keys
    assert all(k in keys for k in ST.TAGS if k != "other")
    html = ST.kind_select(cfg)
    assert html.count("<optgroup") == 6 and 'value="" selected disabled' in html and html.rstrip().endswith("hidden>")
    assert html.index('value="other"') > html.index('value="clean"')


def test_industry_language_and_fallbacks(cfg):
    cfg["channels"]["sites"]["industry"] = "logistics"
    cfg["company"]["language"] = "ru"
    L = ST.kind_labels(cfg)
    assert L["tacho"] == "тахограф — калибровка" and L["sewer"] == "канализация" and list(L)[-1] == "other"
    assert "tiles" not in L
    for bad in ("../../etc/passwd", "nope", "LOGISTICS", 7):
        cfg["channels"]["sites"]["industry"] = bad
        assert [k for _, it in ST.kinds(cfg) for k, _ in it] == [k for k in ST.TAGS if k != "other"]


def test_other_in_own_words_and_empty_choice(cfg, sid):
    assert ST.add_entry(cfg, "lead1", sid, {"tag": "", "text": "something was done (TEST)"}) == (None, ST.tx(cfg)["e_kind"])
    a, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "tiles", "tag_txt": "ignored", "text": "tiles in the bathroom (TEST)"})
    b, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "other", "tag_txt": "  septic   tank <b> ", "text": "a 3 m³ tank by the fence (TEST)"})
    c, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "other", "text": "no words for the kind (TEST)"})
    d, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "other", "tag_txt": "x" * 200, "text": "a long kind (TEST)"})
    E = {e["id"]: e for e in ST.entries(cfg, sid)}
    assert E[a]["tag_txt"] is None and ST.kind_of(cfg, E[a]) == "tiling"
    assert ST.kind_of(cfg, E[b]) == "septic tank <b>" and ST.kind_of(cfg, E[c]) == "other" and len(E[d]["tag_txt"]) == ST.OWN_LEN
    assert [e["id"] for e in ST.entries(cfg, sid, q="septic")] == [b]
    assert [e["id"] for e in ST.entries(cfg, sid, tag="tiles")] == [a]
    P = TC.people(cfg)
    page = ST.page_site(cfg, P["lead1"], ST.site(cfg, sid))
    assert "septic tank &lt;b&gt;" in page and "septic tank <b>" not in page and 'id="kindt"' in page
    pr = ST.page_print(cfg, P["lead1"], ST.site(cfg, sid))
    assert "<h2>septic tank &lt;b&gt; · 1</h2>" in pr and "<h2>tiling · 1</h2>" in pr and pr.index("tiling ·") < pr.index("septic tank")


def test_own_list_replaces_the_industry_and_old_entries_still_read(cfg, sid):
    a, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "tiles", "text": "tiles in the hall (TEST)"})
    cfg["channels"]["sites"]["kinds"] = [{"group": "Warehouse <TEST>", "items": ["racks", "gate / ramp", "", {"x": 1}]}, {"group": "Empty", "items": []}, "junk"]
    K = ST.kinds(cfg)
    assert K == [("Warehouse <TEST>", [(ST.own_key("racks"), "racks"), (ST.own_key("gate / ramp"), "gate / ramp")])]
    assert "Warehouse &lt;TEST&gt;" in ST.kind_select(cfg) and "tiling" not in ST.kind_select(cfg)
    b, _ = ST.add_entry(cfg, "lead1", sid, {"tag": ST.own_key("racks"), "text": "rack row A fixed (TEST)"})
    E = {e["id"]: e for e in ST.entries(cfg, sid)}
    assert ST.kind_of(cfg, E[b]) == "racks"
    assert ST.kind_of(cfg, E[a]) == "tiling"           # not offered any more, but the old entry keeps its label
    cfg["channels"]["sites"]["kinds"] = []
    assert ST.kind_of(cfg, E[a]) == "tiling" and ST.kind_of(cfg, E[b]) == "other"


def test_a_base_from_before_084_gets_the_column(cfg, sid):
    import sqlite3
    path = os.path.join(ST.home(cfg), "sites.db")
    con = sqlite3.connect(path)
    con.executescript("ALTER TABLE entry RENAME TO e2; CREATE TABLE entry AS SELECT id,site,date,tag,text,ref,lat,lon,acc,by_pid,by_role,by_team,state,ts,src_msg,ok_by FROM e2; DROP TABLE e2;")
    con.execute("INSERT INTO entry(site,date,tag,text,state,ts) VALUES(?,?,?,?,?,?)", (sid, "2026-11-30", "storm", "an entry from before 0.84 (TEST)", "ok", 1.0))
    con.commit()
    con.close()
    E = ST.entries(cfg, sid)
    assert len(E) == 1 and E[0]["tag_txt"] is None and ST.kind_of(cfg, E[0]) == "storm drain"
