# -*- coding: utf-8 -*-
"""Sites — a vehicle or a machine as a kind of site (0.85): its own kinds of work and state, the deadlines of its
documents with reminders, «before and after». TEST · FICTIONAL — a fictional company, people and vehicle; no network."""
import datetime
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
from test_sites import JPEG, TEAM, feed, make_cfg, serve  # noqa: E402

TODAY = datetime.date.today()


@pytest.fixture(autouse=True)
def _today_now():
    """TODAY is taken when each test starts, not when the file is imported: a run that crosses midnight
    would otherwise compare yesterday's dates with the code's today."""
    global TODAY
    TODAY = datetime.date.today()


def day(n):
    return (TODAY + datetime.timedelta(days=n)).isoformat()


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


@pytest.fixture
def vid(cfg):
    v, err = ST.create(cfg, "boss", "Van TEST", TEAM, "vehicle", "TEST-001", "Fictional Cargo 2.0")
    assert v and not err
    return v


def test_a_vehicle_has_its_own_kinds_and_state(cfg, vid):
    s = ST.site(cfg, vid)
    assert ST.is_veh(s) and ST.title_of(s) == "Van TEST · TEST-001 · Fictional Cargo 2.0" and ST.ico(s) == "🚗"
    keys = [k for _, items in ST.kinds(cfg, s) for k, _ in items]
    assert "out" in keys and "back" in keys and "sewer" not in keys          # the rental list, not the construction one
    assert "sewer" in [k for _, items in ST.kinds(cfg) for k, _ in items]    # a building site keeps its list
    assert ST.kind_labels(cfg, s)["electric"] == "electrics" != ST.kind_labels(cfg)["electric"]
    assert ST.stage_name(cfg, s) == "in the fleet" and ST.stage_info(cfg, s, True) == "in the fleet"
    assert ST.set_stage(cfg, "boss", vid, "warranty", day(0))               # a vehicle has no warranty stage
    assert not ST.set_stage(cfg, "boss", vid, "final", day(0))
    s = ST.site(cfg, vid)
    assert s["stage"] == "final" and not s["handed"] and "Written off" in ST.stage_info(cfg, s)
    # an ordinary site is as before
    b = ST.create(cfg, "boss", "House TEST 12", "House TEST 12")[0]
    assert not ST.is_veh(ST.site(cfg, b)) and ST.title_of(ST.site(cfg, b)) == "House TEST 12"
    assert ST.due_set(cfg, "boss", b, "insur", day(10))                      # deadlines — only for a vehicle


def test_logistics_company_gets_the_logistics_list_for_a_vehicle(cfg, vid):
    cfg["channels"]["sites"]["industry"] = "logistics"
    keys = [k for _, items in ST.kinds(cfg, ST.site(cfg, vid)) for k, _ in items]
    assert "tacho" in keys and "out" not in keys


def test_deadlines_who_sets_and_one_line_per_document(cfg, vid):
    assert ST.due_set(cfg, "w1", vid, "insur", day(100))                     # a worker does not set deadlines
    assert ST.due_set(cfg, "w2", vid, "insur", day(100))                     # another crew does not see the vehicle
    assert ST.due_set(cfg, "lead1", vid, "nope", day(100)) and ST.due_set(cfg, "lead1", vid, "insur", "31.12.2026")
    assert ST.due_set(cfg, "lead1", vid, "other", day(5))                    # «other» needs a name
    assert not ST.due_set(cfg, "lead1", vid, "insur", day(100), "policy TEST-1")
    assert not ST.due_set(cfg, "lead1", vid, "insur", day(200))              # a new date replaces the old one
    assert not ST.due_set(cfg, "boss", vid, "other", day(5), what_txt="Lift certificate TEST")
    D = ST.dues(cfg, vid)
    assert [(d["what"], d["date"]) for d in D] == [("other", day(5)), ("insur", day(200))]
    assert ST.due_name(cfg, D[0]) == "Lift certificate TEST" and ST.due_name(cfg, D[1]) == "insurance"
    assert ST.due_state(cfg, D[0])[0] == "soon" and ST.due_state(cfg, D[1])[0] == "ok"
    assert ST.due_state(cfg, {"date": day(-3)}) == ("late", "expired 3 days ago")
    assert ST.due_del(cfg, "w1", D[0]["id"]) and not ST.due_del(cfg, "lead1", D[0]["id"])
    assert len(ST.dues(cfg, vid)) == 1


def test_reminders_30_days_7_days_and_after_once_each(cfg, vid):
    ST.due_set(cfg, "boss", vid, "inspect", day(40))

    def run(n):
        ST.tick(cfg, now=datetime.datetime.combine(TODAY + datetime.timedelta(days=n), datetime.time(9)), force=True)
        return [x["text"] for x in feed(cfg) if x["person"] == "boss" and "roadworthiness" in x["text"]]
    assert run(0) == []
    assert len(run(10)) == 1 and "30 days left" in run(10)[0] and len(run(12)) == 1
    assert len(run(33)) == 2 and "7 days left" in run(33)[-1]
    assert len(run(41)) == 3 and "expired" in run(41)[-1] and len(run(50)) == 3
    ST.due_set(cfg, "boss", vid, "inspect", day(400))                        # renewed — the reminders start again for the new date
    assert len(run(50)) == 3 and len(run(371)) == 4
    ST.set_stage(cfg, "boss", vid, "final", day(0))                          # written off — no more reminders
    ST.due_set(cfg, "boss", vid, "insur", day(1))
    assert not [x for x in feed(cfg) if "insurance" in x["text"]] and run(2) is not None
    assert not [x for x in feed(cfg) if "insurance" in x["text"]]


def _entry(cfg, vid, tag, text, date, photo=True):
    e, err = ST.add_entry(cfg, "lead1", vid, {"tag": tag, "text": text, "date": date})
    assert e and not err
    if photo:
        assert not ST.add_file(cfg, "lead1", e, JPEG, "side.jpg")
    return e


def test_before_and_after(cfg, vid):
    s = ST.site(cfg, vid)
    assert ST.cmp_pair(cfg, s)[:2] == (None, None)
    a = _entry(cfg, vid, "service", "Oil and filters TEST", day(-9))
    b = _entry(cfg, vid, "tyres", "Winter tyres TEST", day(-8))
    _entry(cfg, vid, "fine", "No photo TEST", day(-7), photo=False)
    A, B, E = ST.cmp_pair(cfg, s)
    assert (A["id"], B["id"]) == (a, b) and len(E) == 2                      # no handover yet — the two latest with photos
    out = _entry(cfg, vid, "out", "Handed over TEST, 84 210 km", day(-5))
    _entry(cfg, vid, "out", "Older handover TEST", day(-20))
    back = _entry(cfg, vid, "back", "Returned TEST, a scratch on the door", day(-1))
    A, B, _ = ST.cmp_pair(cfg, s)
    assert (A["id"], B["id"]) == (out, back)
    A, B, _ = ST.cmp_pair(cfg, s, a, back)
    assert (A["id"], B["id"]) == (a, back)
    html = ST.page_cmp(cfg, {"id": "lead1"}, s)
    assert "Handed over TEST" in html and "scratch on the door" in html and html.count("<img") == 2


def test_pages_and_api(cfg, vid, monkeypatch):
    srv, req = serve(cfg, monkeypatch)
    try:
        st, body, _ = req("POST", "/m/site/api", "boss", {"op": "create", "name": "Digger TEST", "kind": "vehicle", "plate": "T-77", "model": "Fictional 300"})
        assert st == 200
        st, body, _ = req("GET", "/m/site", "boss")
        page = body.decode()
        assert "Digger TEST · T-77 · Fictional 300" in page and 'name="kind" value="vehicle"' in page and "deadlines: 0" in page
        st, body, _ = req("POST", "/m/site/api", "lead1", {"op": "due", "sid": vid, "what": "toll", "date": day(3), "note": "TEST note"})
        assert st == 200
        st, body, _ = req("POST", "/m/site/api", "w1", {"op": "due", "sid": vid, "what": "insur", "date": day(3)})
        assert st == 400
        st, body, _ = req("GET", f"/m/site/o?id={vid}", "lead1")
        page = body.decode()
        assert "Document deadlines" in page and "road toll / vignette" in page and "3 days left" in page and "TEST note" in page
        assert "The state of the vehicle" not in page and "The stage of the site" not in page and 'id="gps"' not in page   # a crew leader does not change the state
        assert 'value="out"' in page and 'value="sewer"' not in page
        st, body, _ = req("GET", f"/m/site/o?id={vid}", "boss")
        page = body.decode()
        assert "The state of the vehicle" in page and "written off" in page and 'name="war"' not in page and "warranty and service" not in page
        assert "The passport of the vehicle" in page and "Before and after" in page
        assert req("GET", f"/m/site/cmp?id={vid}", "lead1")[0] == 200 and req("GET", f"/m/site/cmp?id={vid}", "w2")[0] == 404
        st, body, _ = req("GET", f"/m/site/p?id={vid}", "lead1")
        assert "The passport of the vehicle: Van TEST · TEST-001" in body.decode() and "road toll / vignette" in body.decode()
        d = ST.dues(cfg, vid)[0]
        assert req("POST", "/m/site/api", "lead1", {"op": "due_del", "id": d["id"]})[0] == 200 and not ST.dues(cfg, vid)
    finally:
        srv.shutdown()


def test_texts_of_the_vehicle_in_every_language():
    for lang in ("lv", "ru"):
        assert set(ST.TEXT[lang]) == set(ST.TEXT["en"])
        for k in ("dues", "stages_v", "log_v"):
            assert set(ST.TEXT[lang][k]) == set(ST.TEXT["en"][k]), (lang, k)
    assert set(ST.TEXT["en"]["dues"]) == set(ST.DUES)
