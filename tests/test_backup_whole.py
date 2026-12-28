# -*- coding: utf-8 -*-
"""1.1.35 — the copy holds every base the program keeps, or says aloud what is missing (scripts/bases_backup.py, move.py).
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import ast
import json
import os
import re
import secrets
import sqlite3
import sys

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import at_rest  # noqa: E402
import backup_guard as BG  # noqa: E402
import backup_map as BM  # noqa: E402
import bases_backup as BB  # noqa: E402
import move  # noqa: E402
import receipts as RC  # noqa: E402
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402
import worktime as W  # noqa: E402

pytest.importorskip("pyzipper")
from test_move import PW, inner, make_root  # noqa: E402
from test_receipts import GOOD, JPEG  # noqa: E402

TEAM = "Site TEST"
CFG = {"company": {"name": "FICTIONAL SIA TEST", "language": "en"},
       "partners": {"enabled": True},
       "channels": {"enabled": True, "chat": {"enabled": True, "per_min": 1000}, "sites": {"enabled": True},
                    "receipts": {"enabled": True, "photo_check": False},
                    "people": {"boss": {"name": "Anna TEST", "channel": "web", "manager": True, "chat": True},
                               "w1": {"name": "Peter TEST", "channel": "web", "chat": True, "team": TEAM, "reports_to": "boss"}}}}


@pytest.fixture(autouse=True)
def forget_the_keys(monkeypatch):
    """The keys of these computers do not stay in memory for the next tests (monkeypatch gives the environment back first)."""
    yield
    monkeypatch.undo()
    at_rest.forget()


def computer(tmp_path, monkeypatch, name):
    """A computer of its own: a home folder, an encryption key and a FLOKTRON folder. → the folder"""
    h = tmp_path / name
    h.mkdir()
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(h))
    monkeypatch.setenv("FLOKTRON_DATA_KEY", secrets.token_bytes(32).hex())
    monkeypatch.setenv("FLOKTRON_AT_REST_DIR", str(h / "state"))
    at_rest.forget()
    return make_root(h, "FLOKTRON")


def write_cfg(root, **over):
    (root / "config" / "config.yaml").write_text(yaml.safe_dump(dict(CFG, **over), allow_unicode=True), encoding="utf-8")


def live(root):
    c = move.load_cfg(str(root))
    c["_path"] = str(root / "config" / "config.yaml")
    c["telegram"] = dict(c.get("telegram") or {}, data_dir=str(root / "data"))
    c["_outbox"] = str(root / "data")
    return c


def fill(root):
    """A working day: a site with a photo in its passport, a receipt with a photo, hours, a partner. → (site, entry, receipt)"""
    write_cfg(root)
    c = live(root)
    TC.sync(c)
    sid, err = ST.create(c, "boss", "House TEST 12", TEAM)
    assert sid and not err
    eid = ST.add_entry(c, "boss", sid, {"date": "2026-12-01", "tag": "note", "text": "TEST pipe behind the wall"})[0]
    assert eid
    ST.add_file(c, "boss", eid, JPEG, "wall.jpg")
    rid, err = RC.add(c, "w1", dict(GOOD))
    assert rid and not err and RC.attach(c, "w1", rid, JPEG) == ""
    W.add(str(root / "data" / "worktime.jsonl"), "1", "Peter TEST", "start", "2026-12-01 08:00")
    p = os.path.join(os.path.expanduser("~"), ".floktron", "partners")
    os.makedirs(p)
    with open(os.path.join(p, "partners.json"), "w", encoding="utf-8") as f:
        f.write('{"partners": []}')
    return sid, eid, rid


@pytest.fixture
def old(tmp_path, monkeypatch):
    r = computer(tmp_path, monkeypatch, "old")
    monkeypatch.setattr(BG, "notify", lambda cfg, text: "")
    monkeypatch.setattr(BG, "find_disk", lambda label: "")
    return r, fill(r)


def test_restored_on_a_clean_computer_everything_is_there(old, tmp_path, monkeypatch):
    r, (sid, eid, rid) = old
    (r / "data" / "week.lock").write_bytes(b"")                         # held by the program at any moment: never packed
    path, m = move.pack(str(r), str(tmp_path / "out"), password=PW)
    assert "data/week.lock" not in {f["path"] for f in m["files"]} and m["incomplete"] == [] and move.check(path, PW, str(r))["ok"]
    new = computer(tmp_path, monkeypatch, "new")                       # another home and another key: nothing of the old computer
    c0 = os.path.join(os.path.expanduser("~"), ".floktron")
    assert not os.path.exists(c0)
    got = move.unpack(path, PW, str(new))
    assert len(got["bases"]) == len(BB.BASES)
    c = live(new)
    x = RC.get(c, rid)
    assert x["amount"] == 18.84 and x["note"] == GOOD["note"] and x["fid"]
    photo = at_rest.read_file(os.path.join(RC.files_dir(c), x["fid"]))
    assert photo and photo.startswith(b"\xff\xd8") and b"\x11\x22\x33" in photo
    e = [z for z in ST.entries(c, sid) if z["id"] == eid][0]
    assert e["text"] == "TEST pipe behind the wall"
    files = os.listdir(os.path.join(ST.home(c), "files"))
    assert files and b"\x11\x22\x33" in at_rest.read_file(os.path.join(ST.home(c), "files", files[0]))
    assert [z["ev"] for z in W.read(str(new / "data" / "worktime.jsonl"))] == ["start"]
    assert os.path.exists(os.path.join(c0, "partners", "partners.json"))
    assert TC.conv(c, ST.cid_of(TEAM))


def test_a_new_base_cannot_be_forgotten():
    """Every place in ~/.floktron and every module that opens a base for writing is in BASES or named in STAYS."""
    places, writers = set(), set()
    for d, _, fs in os.walk(os.path.join(ROOT, "scripts")):
        for f in fs:
            if not f.endswith(".py"):
                continue
            with open(os.path.join(d, f), encoding="utf-8") as h:
                src = h.read()
            places |= set(re.findall(r'"\.floktron",\s*"([^"]+)"', src))
            for n in ast.walk(ast.parse(src)):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "connect" \
                        and isinstance(n.func.value, ast.Name) and n.func.value.id == "sqlite3" and "mode=ro" not in ast.unparse(n):
                    writers.add(f[:-3])
    assert places and places <= set(BB.BASES) | set(BB.STAYS), "a new place in ~/.floktron: add it to bases_backup.BASES (or STAYS)"
    helpers = {"bases_backup", "at_rest"}                               # they open copies and convert the bases of others
    assert writers - helpers <= {v[0] for v in BB.BASES.values()}, "a new base: add it to bases_backup.BASES"
    assert {k for k in BB.BASES} == set(BM.BY_BASE) and set(BM.BY_BASE.values()) <= set(BM.SECTIONS)
    with open(os.path.join(ROOT, "docs", "MOVE.md"), encoding="utf-8") as f:
        doc = f.read()
    assert all(f"`{v[1]}`" in doc for v in BB.BASES.values())


def test_a_base_that_is_gone_is_a_gap_not_ready(old, tmp_path):
    r, _ = old
    _, m = move.backup(str(r), password=PW)
    assert m["incomplete"] == [] and BM.load(str(r / "data"))["sections"]["receipts"] == 2
    os.rename(RC.home(live(r)), str(tmp_path / "elsewhere"))
    _, m = move.backup(str(r), password=PW)
    assert [x["path"] for x in m["incomplete"]] == ["bases/receipts/"]
    assert "Receipts and their photos" in m["guard"]["messages"][-1]


def test_a_module_that_does_not_load_is_a_gap(old, monkeypatch):
    r, _ = old
    monkeypatch.setitem(sys.modules, "receipts", None)
    files, skipped = BB.collect(live(r), plain=True)
    assert "bases/sites/sites.db" in files and not any(k.startswith("bases/receipts") for k in files)
    assert [p for p, w in skipped if w.startswith(BB.MISS)] == ["bases/receipts/"] and move.NOT_IN == BB.MISS


def test_a_damaged_base_is_a_gap_and_the_others_go_in(old):
    r, _ = old
    with open(os.path.join(RC.home(live(r)), "receipts.db"), "wb") as f:
        f.write(b"TEST not a base " * 400)
    files, skipped = BB.collect(live(r), plain=True)
    assert "bases/sites/sites.db" in files and any(p == "bases/receipts/" and w.startswith(BB.MISS) for p, w in skipped)


def test_records_of_a_part_that_is_off_now_are_copied(old):
    r, _ = old
    ch = dict(CFG["channels"], receipts={"enabled": False})
    write_cfg(r, channels=ch)
    files, skipped = BB.collect(live(r), plain=True)
    assert "bases/receipts/receipts.db" in files and not skipped


def test_switched_on_without_records_is_said_but_is_no_gap(tmp_path, monkeypatch):
    r = computer(tmp_path, monkeypatch, "empty")
    write_cfg(r)
    _, m = move.pack(str(r), str(tmp_path / "out"), password=PW)
    assert m["incomplete"] == [] and {"path": "bases/receipts/", "why": "switched on, no records yet"} in m["skipped"]


def test_a_handover_brings_no_receipts_of_people(old, tmp_path):
    r, _ = old
    path, m = move.pack(str(r), str(tmp_path / "out"), profile="handover", password=PW)
    assert not any(k.startswith("bases/receipts") for k in inner(path)) and m["incomplete"] == []
    assert any(x["path"] == "bases/receipts/" and "handover" in x["why"] for x in m["skipped"])


def test_a_store_moved_out_of_data_is_a_gap(old, tmp_path):
    r, _ = old
    far = tmp_path / "far"
    far.mkdir()
    write_cfg(r, cameras={"dir": str(far)}, telegram={"data_dir": "", "leads_file": str(tmp_path / "not-there.xlsx")})
    _, m = move.pack(str(r), str(tmp_path / "out"), password=PW)
    assert [x["path"] for x in m["incomplete"]] == ["cameras.dir"]
    assert str(far) not in str(m["incomplete"] + m["skipped"]) and str(far) in move.gap_lines(m, str(r))[0]     # the path: on the screen only
    assert move.pack(str(r), str(tmp_path / "h"), profile="handover", password=PW)[1]["incomplete"] == []
    for quiet in ({"sections": {"photos": False}}, {"copied_elsewhere": ["cameras.dir"]}):
        write_cfg(r, cameras={"dir": str(far)}, move=quiet)
        _, m = move.pack(str(r), str(tmp_path / "q"), password=PW)
        assert m["incomplete"] == [] and any(x["path"] == "cameras.dir" for x in m["skipped"])
    write_cfg(r, telegram={"data_dir": str(r / "data"), "voice": {"pulse_dir": "../data/audio"}})
    assert move.pack(str(r), str(tmp_path / "out2"), password=PW)[1]["incomplete"] == []


def test_a_loss_is_repeated_until_the_base_is_back_and_old_archives_stay(old, tmp_path):
    import datetime as dt
    r, _ = old
    write_cfg(r, move={"keep": 1, "keep_monthly": 0, "keep_quarterly": 0})
    week = lambda n: move.backup(str(r), now=dt.datetime(2026, 3, 1) + dt.timedelta(weeks=n), password=PW)  # noqa: E731
    first = os.path.basename(week(0)[0])
    base = RC.home(live(r))
    os.rename(base, str(tmp_path / "elsewhere"))
    for n in (1, 2, 3):
        path, m = week(n)
        assert [x["path"] for x in m["incomplete"]] == ["bases/receipts/"] and m["guard"]["removed"] == []
        assert os.path.exists(os.path.join(os.path.dirname(path), first))
    assert "receipts" in BM.gaps(live(r), str(r), str(r / "data"))
    os.rename(str(tmp_path / "elsewhere"), base)
    _, m = week(4)
    assert m["incomplete"] == [] and first in m["guard"]["removed"] and BM.load(str(r / "data"))["gone"] == []
    os.rename(base, str(tmp_path / "elsewhere"))
    assert week(5)[1]["incomplete"]
    write_cfg(r, move={"sections": {"receipts": False}})                # the manager says: not needed
    assert week(6)[1]["incomplete"] == [] and BM.load(str(r / "data"))["gone"] == [] and week(7)[1]["incomplete"] == []


def weeks(r):
    import datetime as dt
    return lambda n: move.backup(str(r), now=dt.datetime(2026, 3, 1) + dt.timedelta(weeks=n), password=PW)[1]


KEEP1 = {"keep": 1, "keep_monthly": 0, "keep_quarterly": 0}


def again(c, name):
    """The program opens the lost base: an empty one appears, and a day of work goes into it."""
    if name == "receipts":
        rid, err = RC.add(c, "w1", dict(GOOD))
        assert rid and not err and RC.attach(c, "w1", rid, JPEG) == ""      # a draft alone is not a record yet: it goes within hours
    elif name == "sites":
        sid, err = ST.create(c, "boss", "House TEST 14", "Other TEST")
        assert sid and not err
    else:
        TC.sync(c)
        assert TC.post(c, "boss", ST.cid_of(TEAM), "TEST a new day")[0]


@pytest.mark.parametrize("name", ["receipts", "sites", "team_chat"])
def test_a_base_made_anew_after_a_loss_is_reported_until_settled(old, name):
    r, _ = old
    write_cfg(r, move=KEEP1)
    c, week, sec = live(r), weeks(r), BM.BY_BASE[name]
    again(c, "team_chat")
    assert week(0)["incomplete"] == []
    db = os.path.join(dict(BB._homes(c))[name], BB.MAIN[name])
    for x in ("", "-wal", "-shm", "-journal"):
        if os.path.exists(db + x):
            os.remove(db + x)
    TC._READY.clear()                                                     # the program was restarted
    open(db, "wb").close()
    assert [x["path"] for x in week(1)["incomplete"]] == [f"bases/{name}/"]     # an empty file in its place
    again(c, name)
    for n in (1, 2, 3):
        m = week(n)
        assert [x["path"] for x in m["incomplete"]] == [f"bases/{name}/"] and m["guard"]["removed"] == []
        assert "Older copies are kept" in m["guard"]["messages"][-1] and f"bases/{name}/{BB.MAIN[name]}" in {f["path"] for f in m["files"]}
        again(c, "team_chat")                                             # the new base grows: it is still another one
    assert sec in BM.gaps(c, str(r), str(r / "data"))
    assert BM.accept(str(r / "data")) == [sec] and BM.accept(str(r / "data")) == []
    m = week(4)
    assert m["incomplete"] == [] and m["guard"]["removed"] and week(5)["incomplete"] == []


def test_partners_made_anew_are_reported(old):
    r, _ = old
    p, week = os.path.join(os.path.expanduser("~"), ".floktron", "partners", "partners.json"), weeks(r)
    put = lambda s: open(p, "w", encoding="utf-8").write(s)  # noqa: E731
    put('{"links": [{"id": "TEST1"}], "views": [{"id": "TEST2"}]}')
    assert week(0)["incomplete"] == []
    put('{"links": [{"id": "TEST1"}, {"id": "TEST3"}], "views": []}')
    assert week(1)["incomplete"] == []
    for bad in ('{"links": []}', "{broken", '{"links": [{"id": "TEST9"}]}'):
        put(bad)
        assert [x["path"] for x in week(2)["incomplete"]] == ["bases/partners/"]
    put('{"links": [{"id": "TEST3"}]}')
    assert week(3)["incomplete"] == []


def test_records_deleted_by_people_and_by_age_are_not_a_loss(old):
    r, (sid, eid, rid) = old
    c, week = live(r), weeks(r)
    for n in range(30):
        assert TC.post(c, "boss", ST.cid_of(TEAM), f"TEST {n}")[0]
    assert week(0)["incomplete"] == []
    con = TC._db(c)
    con.execute("DELETE FROM msg")
    con.commit()
    con.close()
    for f in ST._q(c, "SELECT fid FROM efile"):
        os.remove(os.path.join(ST.files_dir(c), f["fid"]))
    ST._q(c, "DELETE FROM efile")
    ST._q(c, "DELETE FROM entry")
    assert week(1)["incomplete"] == []
    assert TC.post(c, "boss", ST.cid_of(TEAM), "TEST after")[0] and week(2)["incomplete"] == []


def test_lost_photos_are_reported_until_settled(old):
    r, _ = old
    write_cfg(r, move=KEEP1)
    c, week = live(r), weeks(r)
    assert week(0)["incomplete"] == []
    for f in os.listdir(RC.files_dir(c)):
        os.remove(os.path.join(RC.files_dir(c), f))
    for n in (1, 2):
        m = week(n)
        assert [x["path"] for x in m["incomplete"]] == ["bases/receipts/files/"] and m["guard"]["removed"] == []
    assert BM.accept(str(r / "data")) == ["receipts"]
    assert week(3)["incomplete"] == [] and week(4)["incomplete"] == []


def lose(c, name):
    """The file of a base disappears and the program is started again. → its path"""
    db = os.path.join(dict(BB._homes(c))[name], BB.MAIN[name])
    for x in ("", "-wal", "-shm", "-journal"):
        if os.path.exists(db + x):
            os.remove(db + x)
    TC._READY.clear()
    return db


def test_a_new_base_that_outgrew_the_old_one_is_still_another(old):
    r, _ = old
    write_cfg(r, move=KEEP1)
    c, week = live(r), weeks(r)
    for n in range(3):
        assert TC.post(c, "boss", ST.cid_of(TEAM), f"TEST old {n}")[0]
    assert week(0)["incomplete"] == []
    lose(c, "team_chat")
    again(c, "team_chat")
    for n in range(40):
        assert TC.post(c, "boss", ST.cid_of(TEAM), f"TEST new {n}")[0]
    m = week(1)
    assert [x["path"] for x in m["incomplete"]] == ["bases/team_chat/"] and m["guard"]["removed"] == []


def test_a_new_base_is_told_by_time_when_no_old_number_is_left(old):
    r, _ = old
    c = live(r)
    again(c, "team_chat")
    db = os.path.join(dict(BB._homes(c))["team_chat"], "chat.db")
    m = BB.mark("team_chat", db)
    m["tabs"]["msg"].update(top=1, last={"999": 5.0}, at=1000.0)          # a copy of long ago, whose records were deleted by age
    assert BB.another("team_chat", m, db)
    m["tabs"]["msg"]["at"] = 9e9
    assert not BB.another("team_chat", m, db)


def test_a_base_that_cannot_be_compared_is_still_packed(old):
    r, _ = old
    write_cfg(r, move=KEEP1)
    c, week = live(r), weeks(r)
    con = sqlite3.connect(lose(c, "receipts"))
    con.executescript("CREATE TABLE rlog(id INTEGER PRIMARY KEY AUTOINCREMENT, x); INSERT INTO rlog(x) VALUES('TEST');")
    con.close()
    m = week(0)
    assert "bases/receipts/receipts.db" in {f["path"] for f in m["files"]} and [x["path"] for x in m["incomplete"]] == ["bases/receipts/"]
    assert BM.accept(str(r / "data")) == ["receipts"] and week(1)["incomplete"] == [] and week(2)["incomplete"] == []


def test_a_photo_line_without_a_name_does_not_stop_the_copy(old):
    r, _ = old
    ST._q(live(r), "INSERT INTO efile(fid, entry) VALUES(NULL, 1)")
    assert weeks(r)(0)["incomplete"] == []


@pytest.mark.parametrize("marks", [[1], 5, "x", {"sites": 5}, {"sites": {"tabs": {"entry": {"top": "x", "last": []}}}}, {"partners": {"links": 3}},
                                   {"receipts": {"lost_ok": "x"}}, {"receipts": {"state": "another", "now": 7}}, {"team_chat": {"msg": {"top": 1}}}])
def test_a_damaged_note_of_the_last_copy_is_said_once_and_stops_nothing(old, marks):
    r, _ = old
    write_cfg(r, move=KEEP1)
    week, p = weeks(r), str(r / "data" / BM.FILE)
    week(0)
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(dict(d, marks=marks), f)
    BM.accept(str(r / "data"))
    m = week(1)
    assert all("damaged" in x["why"] for x in m["incomplete"]) and m["incomplete"] and m["guard"]["removed"] == []
    assert week(2)["incomplete"] == []


@pytest.mark.parametrize("text", ["{broken", "[]", ""])
def test_a_note_that_cannot_be_read_is_said_too(old, text):
    r, _ = old
    week = weeks(r)
    week(0)
    (r / "data" / BM.FILE).write_text(text, encoding="utf-8")
    assert len(week(1)["incomplete"]) == len(BB.BASES) and week(2)["incomplete"] == []
    (r / "data" / BM.FILE).write_text('{"at": "2026-01-01 00:00", "sections": 5, "gone": {"a": 1}}', encoding="utf-8")     # no marks: written before 1.1.35
    assert week(3)["incomplete"] == []


def test_accept_of_lost_photos_does_not_forget_the_base(old):
    r, _ = old
    write_cfg(r, move=KEEP1)
    c, week = live(r), weeks(r)
    again(c, "team_chat")
    assert week(0)["incomplete"] == []
    for f in os.listdir(RC.files_dir(c)):
        os.remove(os.path.join(RC.files_dir(c), f))
    assert week(1)["incomplete"] and BM.accept(str(r / "data")) == ["receipts"]
    lose(c, "receipts")
    again(c, "receipts")
    m = week(2)
    assert [x["path"] for x in m["incomplete"]] == ["bases/receipts/"] and m["guard"]["removed"] == []
    assert BM.accept(str(r / "data")) == ["receipts"]
    lose(c, "receipts")                                                  # lost once more before the next copy
    again(c, "receipts")
    assert week(3)["incomplete"]


def test_accept_leaves_a_base_that_could_not_be_read(old, monkeypatch):
    r, _ = old
    week = weeks(r)
    assert week(0)["incomplete"] == []
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, "receipts", None)
        assert week(1)["incomplete"]
        assert BM.accept(str(r / "data")) == [] and "receipts" in BM.load(str(r / "data"))["gone"]
    lose(live(r), "receipts")
    assert week(2)["incomplete"] and BM.accept(str(r / "data")) == ["receipts"]
    assert week(3)["incomplete"] == []                                   # no base, and the manager said so


def test_the_tests_have_a_home_of_their_own(tmp_path_factory):
    """No test reads or writes the bases of the person who runs the tests."""
    h = os.path.expanduser("~")
    assert os.path.realpath(h).startswith(os.path.realpath(str(tmp_path_factory.getbasetemp()))) and not os.listdir(h)


def test_every_base_is_known_again():
    assert set(BB.KNOWN_BY) | {"partners"} == set(BB.BASES)


def test_the_message_on_the_phone_has_no_names_of_files(old, monkeypatch):
    r, _ = old
    said = []
    monkeypatch.setattr(BG, "notify", lambda cfg, text: said.append(text))
    (r / "data" / "letters").mkdir(exist_ok=True)
    for n in ("Janis Client TEST 1.txt", "Janis Client TEST 2.txt"):
        (r / "data" / "letters" / n).write_bytes(at_rest.FMAGIC + b"0" * 60)          # cannot be opened with this key
    _, m = move.backup(str(r), password=PW)
    assert len(m["incomplete"]) == 2 and len(said) == 1
    assert "Janis" not in said[0] and "Letters and replies (2)" in said[0]


@pytest.mark.parametrize("where", ["no folder", "closed"])
def test_a_folder_that_cannot_be_written_leaves_the_whole_base_waiting(old, tmp_path, monkeypatch, where):
    r, _ = old
    path, _ = move.pack(str(r), str(tmp_path / "out"), password=PW)
    new = computer(tmp_path, monkeypatch, "new")
    far = tmp_path / "far"
    if where == "no folder":
        far.write_text("TEST", encoding="utf-8")                        # a file where the folder should be
    else:
        far.mkdir()
        real = BB.tempfile.mkstemp

        def closed(*a, **k):
            if str(k.get("dir", "")).startswith(str(far)):
                raise PermissionError("TEST closed")
            return real(*a, **k)
        monkeypatch.setattr(BB.tempfile, "mkstemp", closed)
    plan = BB.plan
    monkeypatch.setattr(BB, "plan", lambda cfg: dict(plan(cfg), receipts=str(far / "receipts")))
    got = move.unpack(path, PW, str(new))
    last = new / "data" / "move" / "last" / "bases" / "receipts"
    assert (last / "receipts.db").exists() and len(os.listdir(last / "files")) == 1      # the base and its photos together
    assert sum("receipts" in x for x in got["bases"]) == 2 and os.path.exists(os.path.join(ST.home(live(new)), "sites.db"))
    assert "receipts" in open(got["after"], encoding="utf-8").read()


def test_the_map_names_an_old_folder_with_records(old, tmp_path):
    r, _ = old
    c = live(r)
    c["channels"]["receipts"]["dir"] = str(tmp_path / "receipts-new")
    assert BM.unknown_homes(c) == ["receipts"]                          # the records stayed in the default folder
    assert "receipts" not in BM.unknown_homes(live(r))
