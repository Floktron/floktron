# -*- coding: utf-8 -*-
"""0.53: state files are replaced durably — the new bytes reach the disk before the swap (scripts/durable.py).
TEST · FICTIONAL — no network."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import durable  # noqa: E402


def test_replace_flushes_then_swaps(tmp_path, monkeypatch):
    calls = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: calls.append(fd) or real(fd))
    p, tmp = tmp_path / "state.json", tmp_path / "state.json.tmp"
    p.write_text("old", encoding="utf-8")
    tmp.write_text("new", encoding="utf-8")
    durable.replace(str(tmp), str(p))
    assert p.read_text(encoding="utf-8") == "new" and not tmp.exists()
    assert len(calls) >= (1 if os.name == "nt" else 2)            # the file, and on macOS / Linux the folder too


def test_no_script_swaps_a_file_without_flushing():
    """Every state file goes through durable.replace — a bare os.replace would come back empty after a power cut."""
    bad = []
    for root, _, files in os.walk(os.path.join(ROOT, "scripts")):
        for f in files:
            if f.endswith(".py") and f != "durable.py":
                with open(os.path.join(root, f), encoding="utf-8") as fh:
                    for i, line in enumerate(fh, 1):
                        if re.search(r"\bos\.replace\(", line):
                            bad.append(f"{f}:{i}")
    assert not bad, bad


def test_a_refused_flush_never_loses_the_save(tmp_path, monkeypatch):
    """Windows CI 0.53: a flush on a read-only handle failed with EBADF and the file was not saved at all."""
    def refuse(fd):
        raise OSError(9, "Bad file descriptor")
    monkeypatch.setattr(os, "fsync", refuse)
    p, tmp = tmp_path / "state.json", tmp_path / "state.json.tmp"
    tmp.write_text("new", encoding="utf-8")
    durable.replace(str(tmp), str(p))
    assert p.read_text(encoding="utf-8") == "new" and not tmp.exists()
