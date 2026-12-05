# -*- coding: utf-8 -*-
"""0.99.40 — the conversation of a site goes with the site: «delete for good» erases the messages of the crew conversation too,
with one line in the deletion trace (who, when, how many — never the text); sites.conv_with_site: false keeps the old way.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import TEAM, make_cfg  # noqa: E402


def _cfg(tmp_path, on=None):
    c = make_cfg(tmp_path)
    if on is not None:
        c["channels"]["sites"]["conv_with_site"] = on
    TC.sync(c)
    return c


def _rows(c, sql, a=()):
    with TC._L:
        con = TC._db(c)
        try:
            return [tuple(r) for r in con.execute(sql, a).fetchall()]
        finally:
            con.close()


def _site_with_talk(c):
    s, err = ST.create(c, "boss", "House TEST 40", TEAM)
    assert s and not err
    for t in ("the pipe is laid (TEST)", "the drain is checked (TEST)"):
        assert TC.post(c, "w1", ST.cid_of(TEAM), t)[0]
    other, _ = TC.post(c, "boss", "all", "not the site's conversation (TEST)")
    assert other
    assert ST.site_arch(c, "boss", s, True) == ""
    return s


def test_on_by_default_and_the_conversation_goes_with_the_site(tmp_path):
    c = _cfg(tmp_path)
    assert ST.scfg(c)["conv_with_site"] is True
    s = _site_with_talk(c)
    page = ST.page_site(c, {"id": "boss"}, ST.site(c, s))
    assert "is erased with it" in page and "stays and goes by the usual keeping time" not in page
    assert ST.site_delete(c, "boss", s, "House TEST 40") == "" and not ST.site(c, s)
    assert not _rows(c, "SELECT 1 FROM msg WHERE conv=?", (ST.cid_of(TEAM),))
    assert _rows(c, "SELECT 1 FROM msg WHERE conv='all'")                         # other conversations are not touched
    trace = _rows(c, "SELECT * FROM dellog")
    assert any(f"the conversation of site №{s} — with the site" in str(r) for r in trace)
    assert not any("pipe" in str(r) or "House" in str(r) for r in trace)          # never the text, never the name


def test_switched_off_the_conversation_stays(tmp_path):
    c = _cfg(tmp_path, on=False)
    assert ST.scfg(c)["conv_with_site"] is False
    s = _site_with_talk(c)
    assert "stays and goes by the usual keeping time" in ST.page_site(c, {"id": "boss"}, ST.site(c, s))
    assert ST.site_delete(c, "boss", s, "House TEST 40") == ""
    assert len(_rows(c, "SELECT 1 FROM msg WHERE conv=? AND kind!='sys'", (ST.cid_of(TEAM),))) >= 2
    assert not any("the conversation of site" in str(r) for r in _rows(c, "SELECT * FROM dellog"))


@pytest.mark.parametrize("bad", ["House", ""])
def test_a_wrong_name_erases_nothing(tmp_path, bad):
    c = _cfg(tmp_path)
    s = _site_with_talk(c)
    assert ST.site_delete(c, "boss", s, bad) != "" and ST.site(c, s)
    assert _rows(c, "SELECT 1 FROM msg WHERE conv=?", (ST.cid_of(TEAM),))


def test_only_the_manager(tmp_path):
    c = _cfg(tmp_path)
    s = _site_with_talk(c)
    assert ST.site_delete(c, "head", s, "House TEST 40") != "" and ST.site(c, s)
    assert _rows(c, "SELECT 1 FROM msg WHERE conv=?", (ST.cid_of(TEAM),))


def test_the_texts_in_every_language():
    for lang in ("en", "lv", "ru"):
        a = ST.TEXT[lang]["sa"]
        assert "{n}" in a["why_conv"] and a["s_del_note"] != a["s_del_note_keep"], lang
