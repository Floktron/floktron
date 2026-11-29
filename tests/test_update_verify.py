# -*- coding: utf-8 -*-
"""0.53: a checked update — this folder is the signed release commit; packages pinned with SHA-256 (docs/UPDATES.md).
TEST · FICTIONAL — no network."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))


def test_verify_release_commit(tmp_path):
    import update_check as U
    (tmp_path / "CHANGELOG.md").write_text("## 9.9.9 — TEST\n", encoding="utf-8")
    good = {"sha": "a" * 40, "commit": {"verification": {"verified": True, "reason": "valid"}}}
    assert U.verify(str(tmp_path), good, "a" * 40)[0]
    ok, line = U.verify(str(tmp_path), good, "b" * 40)
    assert not ok and "NOT the release" in line
    ok, line = U.verify(str(tmp_path), {"sha": "a" * 40, "commit": {"verification": {"verified": False, "reason": "unsigned"}}}, "a" * 40)
    assert not ok and "did not verify" in line
    assert not U.verify(str(tmp_path))[0]                  # not a git copy: says so, never «OK»


def test_lock_file_pins_every_package_with_hashes():
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    lock = open(os.path.join(root, "requirements-lock.txt"), encoding="utf-8").read()
    pins = dict(re.findall(r"^([A-Za-z0-9_.-]+)==([\d.]+)", lock, flags=re.M))
    assert {"openpyxl", "PyYAML", "et-xmlfile", "tzdata"} <= set(pins)
    for block in re.split(r"\n(?=[A-Za-z])", lock.split("\n", 5)[-1].strip()):
        assert "--hash=sha256:" in block, block[:40]
    assert pins["openpyxl"].startswith("3.1.") and pins["PyYAML"].startswith("6.")     # inside requirements.txt ranges
