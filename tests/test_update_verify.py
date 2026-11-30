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


def test_new_files_in_code_folders_are_seen():
    """0.64.1: a new file in scripts/ (e.g. a stray yaml.py that would be imported instead of the package) or a new
    instruction file at the top makes the copy NOT the release; ignored data and own config files do not."""
    import update_check as U
    st = "\n".join([" M scripts/run.py", "?? scripts/yaml.py", "?? prompts/99_extra.md", "?? AGENTS.override.md",
                    "?? config/bot_flow.yaml", "?? docs/notes.txt", "?? docs/helper.py"])
    assert U.foreign_files(st) == ["scripts/run.py", "scripts/yaml.py", "prompts/99_extra.md", "AGENTS.override.md",
                                   "docs/helper.py"]
    assert U.foreign_files("?? config/bot_flow.yaml\n") == [] and U.foreign_files("") == []


def test_verify_stops_on_an_untracked_script(tmp_path):
    import shutil
    import subprocess
    import update_check as U
    if not shutil.which("git"):
        return
    g = ["git", "-C", str(tmp_path), "-c", "user.email=t@example.com", "-c", "user.name=TEST", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## 1.2.3 — 01.01.2026\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "run.py").write_text("# TEST\n", encoding="utf-8")
    subprocess.run(g + ["add", "-A"], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "TEST"], check=True)
    head = subprocess.run(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    good = {"sha": head, "commit": {"verification": {"verified": True}}}
    assert U.verify(str(tmp_path), good)[0]
    (tmp_path / "scripts" / "yaml.py").write_text("# TEST stray module\n", encoding="utf-8")
    ok, line = U.verify(str(tmp_path), good)
    assert not ok and "scripts/yaml.py" in line
