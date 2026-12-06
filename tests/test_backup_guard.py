# -*- coding: utf-8 -*-
"""Ransomware-aware backups (scripts/backup_guard.py, 0.54): offline checks on FICTIONAL data only
(TEST · FICTIONAL — Demo SIA). The «ransomware» here is the test itself overwriting fictional files with random bytes."""
import datetime as dt
import json
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import backup_guard as BG  # noqa: E402
import move  # noqa: E402

pytest.importorskip("pyzipper")
from test_move import PW, fill, make_root  # noqa: E402

SENT = []                                                 # messages the managers would get (Telegram is never called)


@pytest.fixture
def old(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    fill(r)
    for i in range(12):                                   # a few more ordinary files, like a real data folder
        (r / "data" / "library" / f"note_{i}.md").write_text(f"TEST · FICTIONAL note {i}\n", encoding="utf-8")
    monkeypatch.setenv("FLOKTRON_MOVE_PASSWORD", PW)
    SENT.clear()
    monkeypatch.setattr(BG, "notify", lambda cfg, text: SENT.append(text) or "")
    return r


def scramble(r, n=6):
    """What ransomware leaves: same files, random bytes, often a new second extension."""
    files = sorted((r / "data" / "library").glob("note_*.md"))[:n]
    for i, p in enumerate(files):
        p.write_bytes(os.urandom(400))
        if i % 2:
            p.rename(str(p) + ".k3x9")
    (r / "data" / "floktron_base.xlsx").write_bytes(os.urandom(2000))


def zips(folder):
    return sorted(f for f in os.listdir(folder) if f.endswith(".zip"))


def test_healthy_data_passes(old):
    h = BG.health(str(old))
    assert h["checked"] >= 15 and h["bad"] == []
    assert not BG.suspicious(h, None)


def test_file_types_are_recognised(tmp_path):
    good = {"a.json": b'{"x": 1}', "b.md": "Rīga — ok ✓".encode(), "c.pdf": b"%PDF-1.7 x", "d.xlsx": b"PK\x03\x04x"}
    bad = {"e.json": b"{not json", "f.md": os.urandom(300), "g.pdf": b"\x00\x01\x02", "h.xlsx.locked": b"x"}
    for n, b in {**good, **bad}.items():
        (tmp_path / n).write_bytes(b)
    for n in good:
        assert BG.file_problem(str(tmp_path / n), n) == "", n
    for n in bad:
        assert BG.file_problem(str(tmp_path / n), n), n
    (tmp_path / "README.md.orig").write_text("patch tool copy", encoding="utf-8")   # a tool's own second extension
    assert BG.file_problem(str(tmp_path / "README.md.orig"), "README.md.orig") == ""
    (tmp_path / "song.m4a").write_bytes(os.urandom(300))   # media: no format promise, never a false alarm
    assert BG.file_problem(str(tmp_path / "song.m4a"), "song.m4a") == ""


def test_emoji_in_text_are_text(tmp_path):
    """0.99.64: a report or a note full of emoji is a text file, not a scrambled one."""
    files = {"report.txt": "TEST · FICTIONAL run of the checks 🧾🗓💶 " * 30 + "\n",
             "note.md": "# 🧾 TEST\n" + "🧾✅⛔💤📌\n" * 200,
             "data.json": json.dumps({"t": "🧾" * 50}, ensure_ascii=False)}
    for n, t in files.items():
        (tmp_path / n).write_text(t, encoding="utf-8")
        assert BG.file_problem(str(tmp_path / n), n) == "", n


def test_garbage_in_text_is_still_found(tmp_path):
    """0.99.64: the emoji fix does not let random bytes, control characters or replacement characters through."""
    rnd = random.Random(212)
    (tmp_path / "a.txt").write_bytes(bytes(rnd.getrandbits(8) for _ in range(4000)))
    (tmp_path / "b.txt").write_text("TEST " + "\ufffd" * 200, encoding="utf-8")
    (tmp_path / "c.txt").write_text("TEST" + "\x01\x02\x03\x04" * 50, encoding="utf-8")
    for n in ("a.txt", "b.txt", "c.txt"):
        assert BG.file_problem(str(tmp_path / n), n) == "not text", n


def test_a_few_always_broken_files_never_raise_the_alarm(old):
    (old / "data" / "old_broken.json").write_text("{", encoding="utf-8")
    h = BG.health(str(old))
    assert len(h["bad"]) == 1 and not BG.suspicious(h, None)
    assert not BG.suspicious(dict(h, bad=h["bad"] * 3), {"bad": 1})


def test_scrambled_data_keeps_every_old_backup(old):
    for d in range(3):
        move.backup(str(old), now=dt.datetime(2026, 11, 1 + d, 19, 30))
    out = old / "data" / "backups"
    before = zips(out)
    assert len(before) == 2                               # keep: 2 in the test config
    scramble(old)
    path, m = move.backup(str(old), now=dt.datetime(2026, 11, 8, 19, 30))
    assert os.path.basename(path).startswith(BG.SUSPECT)
    assert set(before) <= set(zips(out))                  # nothing old removed
    assert len(SENT) == 1 and "KEPT" in SENT[0] and "RANSOMWARE.md" in SENT[0]
    assert m["guard"]["removed"] == [] and not m["guard"]["verified"]
    # the next week is still suspect: the healthy mark was not moved to the damaged state
    move.backup(str(old), now=dt.datetime(2026, 11, 15, 19, 30))
    assert set(before) <= set(zips(out))


def test_suspect_archives_are_never_rotated_out():
    names = [f"FLOKTRON_backup_TEST_2026-{m:02d}-0{d}_1930.zip" for m in (8, 9, 10, 11) for d in (1, 8)]
    names.append("FLOKTRON_backup_suspect_TEST_2026-11-20_1930.zip")
    keep = BG.keep_set(names, weekly=2, monthly=3, quarterly=1)
    assert "FLOKTRON_backup_suspect_TEST_2026-11-20_1930.zip" in keep
    assert {"FLOKTRON_backup_TEST_2026-11-08_1930.zip", "FLOKTRON_backup_TEST_2026-11-01_1930.zip"} <= keep  # weekly
    assert "FLOKTRON_backup_TEST_2026-10-08_1930.zip" in keep and "FLOKTRON_backup_TEST_2026-09-08_1930.zip" in keep
    assert not any("2026-08" in n for n in keep)          # August: older than 3 months and not the newest quarter
    assert len(keep) == 5


def test_longer_history_keeps_months(old):
    for i, day in enumerate((dt.datetime(2026, 9, 6), dt.datetime(2026, 10, 4), dt.datetime(2026, 10, 25),
                             dt.datetime(2026, 11, 1), dt.datetime(2026, 11, 8), dt.datetime(2026, 11, 15))):
        move.backup(str(old), now=day.replace(hour=19, minute=30))
    got = zips(old / "data" / "backups")
    assert any("2026-09-06" in z for z in got)            # September survives as the month (and quarter) copy
    assert any("2026-10-25" in z for z in got) and not any("2026-10-04" in z for z in got)


def test_new_archive_that_does_not_open_never_pushes_out_an_old_one(old, monkeypatch):
    for d in range(2):
        move.backup(str(old), now=dt.datetime(2026, 11, 1 + d, 19, 30))
    before = zips(old / "data" / "backups")
    monkeypatch.setattr(BG, "verify", lambda p, pw, root: ("archive damaged: TEST", None))
    move.backup(str(old), now=dt.datetime(2026, 11, 9, 19, 30))
    assert set(before) <= set(zips(old / "data" / "backups"))
    assert any("does not open" in s for s in SENT)


def test_copy_to_the_disk_is_checked_and_ejected(old, tmp_path, monkeypatch):
    disk = tmp_path / "FLOKTRON-BACKUP"
    disk.mkdir()
    monkeypatch.setattr(BG, "find_disk", lambda label: str(disk))
    ejected = []
    monkeypatch.setattr(BG, "eject", lambda p: ejected.append(p) or True)
    path, m = move.backup(str(old), now=dt.datetime(2026, 11, 1, 19, 30))
    on_disk = disk / "FLOKTRON_backup" / os.path.basename(path)
    assert on_disk.exists() and BG.sha_file(str(on_disk)) == BG.sha_file(path)
    assert move.check(str(on_disk), PW, str(old))["ok"]
    assert ejected == [str(disk)] and m["guard"]["disk"] == str(disk)
    assert any("unplug" in s for s in SENT)
    assert BG.load_state(str(old))["disk"] == "2026-11-01 19:30"
    assert not list((disk / "FLOKTRON_backup").glob("*.part"))


def test_damaged_data_never_reaches_the_disk(old, tmp_path, monkeypatch):
    disk = tmp_path / "FLOKTRON-BACKUP"
    disk.mkdir()
    monkeypatch.setattr(BG, "find_disk", lambda label: str(disk))
    monkeypatch.setattr(BG, "eject", lambda p: True)
    move.backup(str(old), now=dt.datetime(2026, 11, 1, 19, 30))
    clean = zips(disk / "FLOKTRON_backup")
    scramble(old)
    move.backup(str(old), now=dt.datetime(2026, 11, 8, 19, 30))
    assert zips(disk / "FLOKTRON_backup") == clean


def test_reminder_when_the_disk_was_not_seen(old, monkeypatch):
    cfg = (old / "config" / "config.yaml").read_text(encoding="utf-8")
    (old / "config" / "config.yaml").write_text(
        cfg.replace("move: {backup: true,", 'move: {backup: true, disk_label: "FLOKTRON-BACKUP", disk_remind_days: 7,'),
        encoding="utf-8")
    monkeypatch.setattr(BG, "find_disk", lambda label: "")
    move.backup(str(old), now=dt.datetime(2026, 11, 1, 19, 30))
    assert any("FLOKTRON-BACKUP" in s and "∞" in s for s in SENT)
    st = BG.load_state(str(old))
    st["disk"] = "2026-10-30 19:30"
    BG.save_state(str(old), st)
    SENT.clear()
    move.backup(str(old), now=dt.datetime(2026, 11, 2, 19, 30))
    assert SENT == []                                 # seen 3 days ago — no reminder yet


def test_state_holds_no_file_contents(old):
    cfg = move.load_cfg(str(old))
    BG.before_pack(str(old), cfg)
    scramble(old)
    assert BG.before_pack(str(old), cfg)["suspicious"]
    raw = (old / "data" / BG.STATE).read_text(encoding="utf-8")
    assert "TEST · FICTIONAL note" not in raw and "note_0" not in raw
