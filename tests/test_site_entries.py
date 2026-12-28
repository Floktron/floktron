# -*- coding: utf-8 -*-
"""Sites — passport entries (0.99.14): what was saved and where it is kept, a number and an own link, edits with the history,
changes proposed by a member, the passport archive, deleting for good only from the archive, the site journal.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import json
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import JPEG, TEAM, feed, make_cfg, serve  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


@pytest.fixture
def sid(cfg):
    s, err = ST.create(cfg, "boss", "House TEST 12", TEAM)
    assert s and not err
    return s


def entry(cfg, who, sid, text="storm drain Ø110, depth 0.8 m (TEST)"):
    e, err = ST.add_entry(cfg, who, sid, {"tag": "storm", "text": text, "ref": "3.2 m from the corner (TEST)"})
    assert e and not err
    return e


def lines(cfg, sid, eid=None):
    return [r["what"] for r in ST.journal(cfg, sid, eid)]


def test_the_saved_entry_is_shown_with_its_number_and_place(cfg, sid):
    s = ST.site(cfg, sid)
    e = entry(cfg, "lead1", sid)
    assert ST.add_file(cfg, "lead1", e, JPEG, "pipe.jpg") == ""
    page = ST.page_site(cfg, {"id": "lead1"}, s, new=str(e), want="2")
    assert 'id="saved"' in page and f"Written to the passport · №{e}" in page and "photos: 1" in page
    assert "Photos that arrived: 1 of 2" in page and "not in the phone" in page and f'href="/m/site/e?id={e}"' in page
    assert f'class="card je hl cj" id="e{e}"' in page and "<summary>" in page
    assert 'id="saved"' not in ST.page_site(cfg, {"id": "lead1"}, s)
    p, _ = ST.add_entry(cfg, "w1", sid, {"tag": "storm", "text": "a proposal (TEST)"})
    assert "Proposed to the passport" in ST.page_site(cfg, {"id": "w1"}, s, new=str(p))
    assert f"passport №{e}: entry" in lines(cfg, sid, e)[0]


def test_edit_keeps_the_previous_version(cfg, sid):
    s = ST.site(cfg, sid)
    e = entry(cfg, "lead1", sid)
    ST.add_file(cfg, "lead1", e, JPEG, "pipe.jpg")
    fid = ST.efiles(cfg, e)[0]["fid"]
    assert ST.edit_entry(cfg, "lead1", e, {"text": "storm drain Ø110, depth 0.9 m (TEST)"}) == ("ok", "")
    x = ST._entry(cfg, e)
    assert "0.9 m" in x["text"] and x["upd"] and x["ref"] == "3.2 m from the corner (TEST)"
    old = ST._q(cfg, "SELECT * FROM ever WHERE entry=? AND kind='old'", (e,))
    assert len(old) == 1 and "0.8 m" in json.loads(old[0]["data"])["text"]
    assert any("edited — what was done" in w for w in lines(cfg, sid, e))
    assert ST.edit_entry(cfg, "lead1", e, {"text": "storm drain Ø110, depth 0.9 m (TEST)"})[0] == "same"
    assert ST.edit_entry(cfg, "lead1", e, {"text": "x"})[0] is None
    assert ST.edit_entry(cfg, "w2", e, {"text": "not my site (TEST)"})[0] is None
    # a photo removed by an edit stays in the history, the file is kept
    assert ST.edit_entry(cfg, "lead1", e, {"rm": [fid]})[0] == "ok" and not ST.efiles(cfg, e)
    assert os.path.isfile(os.path.join(ST.files_dir(cfg), fid)) and ST.entry_file(cfg, "w1", fid)
    page = ST.page_entry(cfg, {"id": "lead1"}, s, ST._entry(cfg, e), done="ok", edit=True)
    assert "The entry's history" in page and "The entry's journal" in page and 'id="ef"' in page and " open>" in page
    assert 'value="storm" selected' in page and "depth 0.9 m (TEST)</textarea>" in page and fid in page


def test_a_member_proposes_a_change_the_crew_leader_confirms(cfg, sid):
    s = ST.site(cfg, sid)
    e = entry(cfg, "lead1", sid)
    assert ST.edit_entry(cfg, "w1", e, {"text": "storm drain Ø110, depth 1.0 m (TEST)"}) == ("prop", "")
    assert "0.8 m" in ST._entry(cfg, e)["text"] and any(x["person"] == "lead1" and f"№{e}" in x["text"] for x in feed(cfg))
    assert "waiting for confirmation: 1" in ST.card(cfg, {"id": "lead1"})
    assert "a change waits for the crew leader" in ST.page_site(cfg, {"id": "lead1"}, s)
    v = ST.offers(cfg, e)[0]
    assert ST.offer_ok(cfg, "w1", v["id"], True) != "" and ST.offer_ok(cfg, "lead1", v["id"], True) == ""
    assert "1.0 m" in ST._entry(cfg, e)["text"] and any("proposed by Pēteris" in w for w in lines(cfg, sid, e))
    ST.edit_entry(cfg, "w1", e, {"text": "a wrong change (TEST)"})
    v = ST.offers(cfg, e)[0]
    assert ST.offer_ok(cfg, "lead1", v["id"], False) == "" and "1.0 m" in ST._entry(cfg, e)["text"] and not ST.offers(cfg, e)
    # the author changes their own unconfirmed proposal at once; photos only to their own proposal or right after writing
    p, _ = ST.add_entry(cfg, "w1", sid, {"tag": "other", "tag_txt": "TEST spot", "text": "crooked letters TEST"})
    assert ST.edit_entry(cfg, "w1", p, {"text": "straight letters TEST"})[0] == "ok" and ST._entry(cfg, p)["state"] == "prop"
    assert ST.add_file(cfg, "w1", p, JPEG, "a.jpg") == ""
    ST._q(cfg, "UPDATE entry SET ts=? WHERE id=?", (time.time() - 3600, e))
    assert ST.add_file(cfg, "w1", e, JPEG, "b.jpg") != ""
    assert ST.add_file(cfg, "lead1", e, JPEG, "c.jpg") == "" and any("a photo added" in w for w in lines(cfg, sid, e))


def test_the_archive_and_deleting_for_good(cfg, sid):
    s = ST.site(cfg, sid)
    e = entry(cfg, "lead1", sid)
    p, _ = ST.add_entry(cfg, "w1", sid, {"tag": "storm", "text": "a test entry (TEST)"})
    ST.add_file(cfg, "w1", p, JPEG, "a.jpg")
    assert ST.arch_set(cfg, "w1", e, True) != "" and ST.arch_set(cfg, "w1", p, True) == ""
    assert p not in [x["id"] for x in ST.entries(cfg, sid)] and p in [x["id"] for x in ST.entries(cfg, sid, archived=True)]
    page = ST.page_site(cfg, {"id": "boss"}, s)
    assert "The passport archive · 1" in page and "Back to the passport" in page and "Delete for good" in page
    assert "a test entry" not in ST.page_print(cfg, {"id": "boss"}, s)
    assert ST.edit_entry(cfg, "boss", p, {"text": "again (TEST)"})[0] is None and ST.add_file(cfg, "lead1", p, JPEG, "x.jpg") != ""
    assert ST.arch_set(cfg, "w1", p, False) != "" and ST.arch_set(cfg, "lead1", p, False) == ""
    assert ST.delete_entry(cfg, "head", p) != "" and ST.delete_entry(cfg, "lead1", p) != ""     # only the manager deletes for good
    ST.arch_set(cfg, "lead1", p, True)
    fids = [f["fid"] for f in ST._q(cfg, "SELECT fid FROM efile WHERE entry=?", (p,))]
    assert ST.delete_entry(cfg, "head", p) != "" and ST.delete_entry(cfg, "boss", p) == "" and not ST._entry(cfg, p)
    assert not any(os.path.exists(os.path.join(ST.files_dir(cfg), f)) for f in fids) and not ST._q(cfg, "SELECT 1 FROM ever WHERE entry=?", (p,))
    log = lines(cfg, sid)
    assert any(f"passport №{p}: deleted for good" in w for w in log) and not any("a test entry" in w for w in log)   # never the text
    page = ST.page_site(cfg, {"id": "boss"}, s)
    assert "The site journal" in page and "Anna" in page


def test_pages_and_api(cfg, sid, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        e = entry(cfg, "lead1", sid)
        assert req("GET", f"/m/site/e?id={e}", "w1")[0] == 200 and req("GET", f"/m/site/e?id={e}", "w2")[0] == 404
        assert req("GET", "/m/site/e?id=999", "boss")[0] == 404
        st, body, _ = req("POST", "/m/site/api", "lead1", {"op": "edit", "id": e, "text": "storm drain, depth 0.9 m (TEST)"})
        d = json.loads(body)
        assert st == 200 and d["go"] == f"/m/site/e?id={e}&done=ok"
        st, body, _ = req("POST", "/m/site/api", "w1", {"op": "edit", "id": e, "text": "storm drain, depth 1.1 m (TEST)"})
        assert st == 200 and json.loads(body)["go"].endswith("done=prop")
        v = ST.offers(cfg, e)[0]
        assert req("POST", "/m/site/api", "lead1", {"op": "offer", "id": v["id"], "ok": 1})[0] == 200 and "1.1 m" in ST._entry(cfg, e)["text"]
        assert req("POST", "/m/site/api", "lead1", {"op": "arch", "id": e, "on": 1})[0] == 200 and ST._entry(cfg, e)["arch"]
        st, body, _ = req("POST", "/m/site/api", "boss", {"op": "del", "id": e})
        assert st == 200 and json.loads(body)["go"] == f"/m/site/o?id={sid}" and not ST._entry(cfg, e)
        st, body, _ = req("GET", f"/m/site/o?id={sid}&new=1&want=1", "boss")
        assert st == 200
    finally:
        srv.shutdown()


def test_the_manager_deletes_an_entry_at_once_and_anyone_copies_it(cfg, sid):
    s = ST.site(cfg, sid)
    e = entry(cfg, "lead1", sid, "storm drain Ø110 (TEST)\nthe second line")
    ST.add_file(cfg, "lead1", e, JPEG, "pipe.jpg")
    boss, lead = ST.page_site(cfg, {"id": "boss"}, s), ST.page_site(cfg, {"id": "lead1"}, s)
    assert f"copy={e}" in boss and f"copy={e}" in lead and f"Delete entry №{e} with its photos" in boss and f"Delete entry №{e} with its photos" not in lead
    assert "storm drain Ø110 (TEST) · 📷 1" in boss                       # the short row: the first line and the photos
    page = ST.page_site(cfg, {"id": "lead1"}, s, copy=str(e))
    assert f"A copy of entry №{e}" in page and "the second line</textarea>" in page and 'value="3.2 m from the corner (TEST)"' in page and 'value="storm" selected' in page
    assert "A copy of entry" not in ST.page_site(cfg, {"id": "lead1"}, s, copy="999")
    c, _ = ST.add_entry(cfg, "lead1", sid, {"tag": "storm", "text": "storm drain Ø110 (TEST) copy"})
    assert c != e and ST._entry(cfg, e) and not ST.efiles(cfg, c)
    fids = [f["fid"] for f in ST.efiles(cfg, e)]
    assert ST.delete_entry(cfg, "lead1", e) != "" and ST.delete_entry(cfg, "boss", e) == "" and not ST._entry(cfg, e)
    assert not any(os.path.exists(os.path.join(ST.files_dir(cfg), f)) for f in fids)
    for i in range(9):
        ST.add_entry(cfg, "boss", sid, {"tag": "water" if i % 2 else "storm", "text": f"a spot (TEST) {i}"})
    page = ST.page_site(cfg, {"id": "boss"}, s)
    assert page.count('class="gh"') >= 2 and 'class="gh"' not in ST.page_site(cfg, {"id": "boss"}, s, tag="water")
    assert "show all · " in page                                          # the journal: the last 10, the rest folded


def test_a_site_as_a_whole_the_archive_of_sites_and_deleting_for_good(cfg, sid):
    v, err = ST.create(cfg, "boss", "Van TEST", "Van crew TEST", "vehicle", "AB-1234", "Van TEST")
    assert v and not err
    e = entry(cfg, "boss", v, "a test entry (TEST)")
    ST.add_file(cfg, "boss", e, JPEG, "a.jpg")
    ST.edit_entry(cfg, "boss", e, {"text": "a test entry (TEST) edited"})
    assert ST.due_set(cfg, "boss", v, "inspect", "2027-01-01") == ""
    fids = [f["fid"] for f in ST._q(cfg, "SELECT fid FROM efile WHERE entry=?", (e,))]
    assert "Move to the archive of sites" in ST.page_site(cfg, {"id": "boss"}, ST.site(cfg, v))
    assert "Move to the archive of sites" not in ST.page_site(cfg, {"id": "head"}, ST.site(cfg, v))
    assert ST.site_arch(cfg, "head", v, True) != "" and ST.site_arch(cfg, "boss", v, True) == "" and ST.site_arch(cfg, "boss", v, True) != ""
    lst = ST.page_list(cfg, {"id": "boss"})
    assert "The archive of sites · 1" in lst and lst.index("Van TEST") > lst.index("The archive of sites")
    assert lst.index("Add a site") < lst.index("House TEST 12")                      # «＋ Add a site» at the top
    assert "Van TEST" not in ST.page_list(cfg, {"id": "head"}) and "· 1 " in ST.card(cfg, {"id": "boss"})
    assert v not in [x["id"] for x in ST.sites(cfg)] and v in [x["id"] for x in ST.sites(cfg, archived=True)]
    page = ST.page_site(cfg, {"id": "boss"}, ST.site(cfg, v))
    assert "In the archive since" in page and "Back to the list of sites" in page and 'id="sdf"' in page
    assert ST.edit_entry(cfg, "boss", e, {"text": "edited again in the archive (TEST)"})[0] == "ok"
    assert ST.site_arch(cfg, "boss", v, False) == "" and ST.site_delete(cfg, "boss", v, "Van TEST") != ""      # only from the archive
    ST.site_arch(cfg, "boss", v, True)
    assert ST.site_delete(cfg, "head", v, "Van TEST") != "" and ST.site_delete(cfg, "boss", v, "Van") != "" and ST.site(cfg, v)
    assert ST.site_delete(cfg, "boss", v, "  van   TEST ") == "" and not ST.site(cfg, v)
    for sql in ("SELECT 1 FROM entry WHERE site=?", "SELECT 1 FROM due WHERE site=?", "SELECT 1 FROM slog WHERE site=?"):
        assert not ST._q(cfg, sql, (v,))
    assert not ST._q(cfg, "SELECT 1 FROM ever WHERE entry=?", (e,)) and not any(os.path.exists(os.path.join(ST.files_dir(cfg), f)) for f in fids)
    with TC._L:
        con = TC._db(cfg)
        try:
            trace = [tuple(r) for r in con.execute("SELECT * FROM dellog").fetchall()]
        finally:
            con.close()
    assert any(f"site №{v} deleted for good" in str(r) for r in trace) and not any("Van" in str(r) for r in trace)
    assert ST.create(cfg, "boss", "Van TEST 2", "Van crew TEST", "vehicle")[0]          # the crew name is free again
    assert ST.page_list(cfg, {"id": "boss"}, add=True).count(' id="add" open') == 1


def test_the_new_texts_in_every_language():
    for lang in ("lv", "ru"):
        assert set(ST.TEXT[lang]["sn"]) == set(ST.TEXT["en"]["sn"]), lang
        assert set(ST.TEXT[lang]["log"]) == set(ST.TEXT["en"]["log"]), lang
        assert set(ST.TEXT[lang]["sa"]) == set(ST.TEXT["en"]["sa"]), lang
    assert "%" not in ST.JS.replace("%s", "")
