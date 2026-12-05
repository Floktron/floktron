# -*- coding: utf-8 -*-
"""0.99.33 — three rules for the computer FLOKTRON runs on (TEST · FICTIONAL data only):
the folder outside synced cloud folders, the bases of the chat and the objects in the weekly backup (without private
and disappearing conversations), a trial before the schedule, and the count of people without a signal on the phone."""
import io
import os
import sqlite3
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "install"))
import bases_backup as BB  # noqa: E402
import health  # noqa: E402
import neighbour  # noqa: E402
import team_chat as TC  # noqa: E402


def make_cfg(tmp_path):
    people = {
        "boss": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True, "chat": True},
        "w1": {"name": "Pēteris TEST (fictional)", "channel": "web", "chat": True, "team": "Site TEST"},
        "w2": {"name": "Olga TEST (fictional)", "channel": "web", "chat": True, "team": "Site TEST", "tg_chat": "777"},
    }
    return {"company": {"language": "en", "name": "FICTIONAL SIA TEST"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
            "channels": {"enabled": True, "people": people, "web": {"port": 0},
                         "chat": {"enabled": True, "dir": str(tmp_path / "chat"), "per_min": 1000},
                         "sites": {"enabled": True, "dir": str(tmp_path / "sites")}}}


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    return c


def chat_with_private(cfg):
    """One work conversation with a message and a file, one private and one with its own deletion time."""
    con = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db"))
    work = con.execute("SELECT id FROM conv WHERE kind<>'dm' LIMIT 1").fetchone()[0]
    con.execute("INSERT INTO conv(id, kind, title, a, b, created) VALUES ('dmTEST', 'dm', '', 'boss', 'w1', 0)")
    con.execute("INSERT INTO conv(id, kind, title, created, ttl) VALUES ('ttlTEST', 'team', 'Short TEST', 0, 1)")
    for cid, text in ((work, "TEST work message"), ("dmTEST", "TEST private message"), ("ttlTEST", "TEST short message")):
        cur = con.execute("INSERT INTO msg(conv, uid, ts, text) VALUES (?, 'boss', 0, ?)", (cid, text))
        con.execute("INSERT INTO att(fid, msg, name, mime, size) VALUES (?, ?, 'a.txt', 'text/plain', 4)", (cid + "file", cur.lastrowid))
    con.execute("INSERT INTO push(ep, uid, p, a, ts) VALUES ('https://web.push.apple.com/TEST', 'w1', 'p', 'a', 0)")
    con.commit()
    con.close()
    files = os.path.join(TC.home(cfg), "files")
    os.makedirs(files, exist_ok=True)
    for cid in (work, "dmTEST", "ttlTEST"):
        with open(os.path.join(files, cid + "file"), "wb") as f:
            f.write(b"TEST")
    return work


# ---------------------------------------------------------------- the place of the folder
def test_cloud_place_names_the_synced_folders():
    assert neighbour.cloud_place("/Users/x/Library/Mobile Documents/com~apple~CloudDocs/FLOKTRON") == "iCloud Drive"
    assert neighbour.cloud_place("/Users/x/Library/CloudStorage/GoogleDrive-a@example.com/My Drive/FLOKTRON") == "Google Drive"
    assert neighbour.cloud_place("C:\\Users\\x\\OneDrive\\FLOKTRON") == "OneDrive"
    assert neighbour.cloud_place("/home/x/Dropbox/FLOKTRON") == "Dropbox"
    assert neighbour.cloud_place("/Users/x/FLOKTRON") == "" and neighbour.cloud_place("C:\\FLOKTRON") == ""


def test_health_warns_when_data_is_in_a_cloud_folder(tmp_path):
    t = health.T["en"]
    cloud = tmp_path / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "FLOKTRON" / "data"
    r = health.check_place({}, str(cloud), t, root=str(tmp_path / "prog"))
    assert r["st"] == "warn" and "iCloud Drive" in r["note"] and r["fix"] == "docs/STORAGE.md"
    assert health.check_place({}, str(tmp_path / "FLOKTRON" / "data"), t, root=str(tmp_path / "FLOKTRON")) is None
    for lang in ("ru", "lv"):
        assert set(health.T[lang]) == set(health.T["en"])


def test_security_checkup_warns_on_a_cloud_folder(monkeypatch, tmp_path):
    import security_check as S
    for root, st in ((str(tmp_path / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "FLOKTRON"), S.WARN),
                     (str(tmp_path / "FLOKTRON"), S.INFO)):
        monkeypatch.setattr(S, "ROOT", root)
        rep = S.Report()
        S.check_floktron(rep)
        row = next(r for r in rep.rows if "FLOKTRON folder is" in r["what"])
        assert row["status"] == st


def test_a_table_is_saved_whole(tmp_path):
    import openpyxl
    import safe_xlsx  # noqa: F401
    p = tmp_path / "base.xlsx"
    wb = openpyxl.Workbook()
    wb.active["A1"] = "=HYPERLINK(\"http://bad.example\")"
    wb.save(str(p))
    assert sorted(os.listdir(tmp_path)) == ["base.xlsx"]                              # no .part left behind
    assert openpyxl.load_workbook(str(p)).active["A1"].value.startswith("'=")
    buf = io.BytesIO()
    wb.save(buf)                                                                       # a file object: as before
    assert buf.getvalue()[:2] == b"PK"


# ---------------------------------------------------------------- the bases in the backup
def test_backup_carries_work_conversations_not_private_ones(cfg, tmp_path):
    work = chat_with_private(cfg)
    files, skipped = BB.collect(cfg)
    db = files["bases/team_chat/chat.db"]
    p = tmp_path / "copy.db"
    p.write_bytes(db)
    con = sqlite3.connect(str(p))
    texts = [r[0] for r in con.execute("SELECT text FROM msg")]
    assert texts == ["TEST work message"]
    assert {r[0] for r in con.execute("SELECT id FROM conv")} >= {work} and "dmTEST" not in {r[0] for r in con.execute("SELECT id FROM conv")}
    assert con.execute("SELECT COUNT(*) FROM push").fetchone()[0] == 0
    con.close()
    assert b"TEST private message" not in db and b"TEST short message" not in db        # gone from the pages too
    assert f"bases/team_chat/files/{work}file" in files
    assert "bases/team_chat/files/dmTESTfile" not in files and "bases/team_chat/files/ttlTESTfile" not in files
    live = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db"))                      # the live base is untouched
    assert live.execute("SELECT COUNT(*) FROM msg").fetchone()[0] == 3
    live.close()
    h_files, h_skipped = BB.collect(cfg, handover=True)
    assert not any(k.startswith("bases/team_chat") for k in h_files) and any("handover" in w for _, w in h_skipped)
    m_files, m_skipped = BB.collect(cfg, media=False)
    assert not any("/files/" in k for k in m_files)


def test_restore_puts_a_base_back_only_where_none_is(cfg, tmp_path):
    chat_with_private(cfg)
    files, _ = BB.collect(cfg)
    data = tmp_path / "data_new"
    where = BB.plan(cfg)                                                               # the chat base is here already
    dest = BB.restore("bases/team_chat/chat.db", files["bases/team_chat/chat.db"], str(data), where)
    assert dest.startswith(str(data / "move" / "last"))
    fresh = make_cfg(tmp_path / "fresh")
    where = BB.plan(fresh)
    dest = BB.restore("bases/team_chat/chat.db", files["bases/team_chat/chat.db"], str(data), where)
    assert dest == os.path.join(TC.home(fresh), "chat.db")
    for bad in ("bases/team_chat/../x.db", "bases/other/x.db", "bases/team_chat/evil.py", "bases/team_chat/files/a/b"):
        assert not BB.safe_rel(bad)
    assert BB.safe_rel("bases/sites/sites.db") and BB.safe_rel("bases/team_chat/files/abc")


# ---------------------------------------------------------------- the trial before the schedule
def test_schedule_asks_for_a_trial_first(tmp_path):
    import schedule
    err = io.StringIO()
    assert schedule.trial_gate(str(tmp_path), ask=lambda q: "no", err=err) is False
    assert schedule.trial_gate(str(tmp_path), err=io.StringIO()) is True                  # not from an installer: no question
    assert "--dry" in err.getvalue() and "--test" in err.getvalue()
    assert schedule.trial_gate(str(tmp_path), ask=lambda q: "yes", err=io.StringIO()) is True
    d = tmp_path / "data" / "letters" / "2099-01-01"
    d.mkdir(parents=True)
    (d / "20990101-L1-TEST.html").write_text("TEST", encoding="utf-8")
    assert schedule.trial_gate(str(tmp_path), ask=lambda q: pytest.fail("no question after a trial"), err=io.StringIO()) is True


# ---------------------------------------------------------------- people without a signal
def test_people_without_any_signal_are_counted(cfg):
    assert TC.without_signal(cfg) == (3, 3)
    con = sqlite3.connect(os.path.join(TC.home(cfg), "chat.db"))
    con.execute("INSERT INTO push(ep, uid, p, a, ts) VALUES ('https://web.push.apple.com/TEST', 'w1', 'p', 'a', 0)")
    con.execute("INSERT INTO prefs(uid, j) VALUES ('w2', '{\"tg\": true}')")
    con.commit()
    con.close()
    assert TC.without_signal(cfg) == (1, 3)
    r = health.check_signals(cfg, health.T["en"])
    assert r["st"] == "warn" and r["note"].startswith("1 of 3") and "Anna" not in r["note"]
    off = dict(cfg, channels=dict(cfg["channels"], chat={"enabled": False}))
    assert TC.without_signal(off) is None and health.check_signals(off, health.T["en"]) is None


# ---------------------------------------------------------------- the map of the copy
def test_every_path_has_a_section():
    import backup_map as M
    assert M.section_of("data/floktron_base.xlsx") == "tables"
    assert M.section_of("data/run.log") == "journals" and M.section_of("data/task_actions.jsonl") == "journals"
    assert M.section_of("data/notes/2099-01-01.md") == "notes" and M.section_of("data/context/rules.md") == "notes"
    assert M.section_of("data/audio/pulse.m4a") == "voice" and M.section_of("data/letters/2099-01-01/a.html") == "mail"
    assert M.section_of("data/invoices/scan.jpg") == "documents" and M.section_of("data/notes/photo.jpg") == "photos"
    assert M.section_of("bases/sites/sites.db") == "objects" and M.section_of("bases/team_chat/files/x") == "chat"
    assert M.section_of("bases/partners/partners.json") == "partners"
    assert set(M.NAMES["en"]) == set(M.NAMES["ru"]) == set(M.NAMES["lv"]) and all(k in M.NAMES["en"] for k in M.SECTIONS)
    assert M.switched_off({"move": {"sections": {"photos": False, "chat": True, "nonsense": False}}}) == {"photos"}


def test_the_morning_check_finds_a_section_missing_from_the_copy(cfg, tmp_path):
    import backup_map as M
    root = tmp_path / "prog"
    (root / "data" / "notes").mkdir(parents=True)
    (root / "data" / "notes" / "n.md").write_text("TEST note", encoding="utf-8")
    data = str(root / "data")
    assert M.gaps(cfg, str(root), data, home=str(tmp_path)) is None                     # no copy yet: no line
    M.save(data, {"notes": 1})
    assert M.gaps(cfg, str(root), data, home=str(tmp_path)) == ["chat"]                  # the chat base was never copied
    M.save(data, {"notes": 1, "chat": 1})
    assert M.gaps(cfg, str(root), data, home=str(tmp_path)) == []
    (tmp_path / ".floktron" / "something_new").mkdir(parents=True)
    assert M.gaps(cfg, str(root), data, home=str(tmp_path)) == ["~/.floktron/something_new"]
    off = dict(cfg, move={"sections": {"chat": False}})
    M.save(data, {"notes": 1})
    assert "chat" not in (M.gaps(off, str(root), data, home=str(tmp_path)) or [])
    r = health.check_copy(cfg, data, health.T["en"], root=str(root))
    assert r["st"] == "warn" and r["fix"] == "python3 scripts/move.py map"


def test_a_section_left_out_stays_out_of_the_archive(cfg, tmp_path):
    files, skipped = BB.collect(cfg, off={"chat"})
    assert not any(k.startswith("bases/team_chat") for k in files) and any("move.sections" in w for _, w in skipped)


def test_a_refused_swap_falls_back_to_saving_in_place(tmp_path, monkeypatch):
    import openpyxl
    import durable
    import safe_xlsx  # noqa: F401

    def refuse(tmp, path):
        raise PermissionError(13, "TEST: Windows refuses the swap")
    monkeypatch.setattr(durable, "replace", refuse)
    p = tmp_path / "base.xlsx"
    wb = openpyxl.Workbook()
    wb.active["A1"] = "TEST"
    wb.save(str(p))
    assert sorted(os.listdir(tmp_path)) == ["base.xlsx"] and openpyxl.load_workbook(str(p)).active["A1"].value == "TEST"
