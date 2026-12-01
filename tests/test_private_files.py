# -*- coding: utf-8 -*-
"""0.6x: data/ and config only for the user who runs FLOKTRON; run.log without contact and payment details.
TEST · FICTIONAL — fictional addresses; nothing is sent."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import private_files as PF  # noqa: E402
import run as RUN  # noqa: E402


@pytest.mark.skipif(os.name != "posix", reason="POSIX rights")
def test_posix_data_0700_config_0600_and_new_files_private(tmp_path):
    old = os.umask(0o022)                         # the old state: the system default, others could read
    try:
        (tmp_path / "data").mkdir()
        (tmp_path / "config").mkdir()
        cfg = tmp_path / "config" / "config.yaml"
        cfg.write_text("a: 1\n")
        assert (os.stat(tmp_path / "data").st_mode & 0o077) != 0
        assert PF.protect(str(tmp_path)) == ""
        assert (os.stat(tmp_path / "data").st_mode & 0o777) == 0o700
        assert (os.stat(cfg).st_mode & 0o777) == 0o600
        p = tmp_path / "data" / "run.log"
        p.write_text("x")
        assert (os.stat(p).st_mode & 0o077) == 0              # nobody else: group and others get nothing
    finally:
        os.umask(old)


def test_windows_icacls_call_is_fixed_and_keeps_system_and_admins():
    a = PF.icacls_args(r"C:\FLOKTRON\data", r"OFFICE\anna")
    assert a[:4] == ["icacls", r"C:\FLOKTRON\data", "/inheritance:r", "/grant:r"]
    assert r"OFFICE\anna:(OI)(CI)F" in a and "*S-1-5-18:(OI)(CI)F" in a and "*S-1-5-32-544:(OI)(CI)F" in a


def test_windows_runs_once_and_never_raises(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    calls = []
    monkeypatch.setattr(PF.os, "name", "nt")
    monkeypatch.setenv("USERNAME", "anna")
    monkeypatch.setattr(PF.subprocess, "run", lambda a, **k: calls.append(a) or subprocess.CompletedProcess(a, 0, b"", b""))
    assert "only for" in PF.protect(str(tmp_path))
    assert PF.protect(str(tmp_path)) == "" and len(calls) == 1       # the marker: done once
    monkeypatch.setattr(PF.subprocess, "run", lambda a, **k: (_ for _ in ()).throw(OSError("no icacls")))
    (tmp_path / "data" / PF.MARK).unlink()
    assert "did not run" in PF.protect(str(tmp_path))                 # a failure is a log line, not a crash


def test_run_log_is_masked():
    s = RUN.mask_log("L2: sent → anna.berzina@fictional-sia.example.com\n"
                     "call +371 2000 1234, IBAN LV80BANK0000435195001\n"
                     "link https://tasks.example/m?k=AbCdEfGhIjKlMnOpQrStUvWx1234\n"
                     "token 123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\n"
                     "=== 2026-11-26 11:00 collect\n")
    assert "anna.berzina@" not in s and "a…@fictional-sia.example.com" in s
    assert "2000 1234" not in s and "LV80BANK0000435195001" not in s
    assert "AbCdEfGhIjKlMnOp" not in s and "m?k=…" in s
    assert "AAAAAAAAAAAA" not in s
    assert "=== 2026-11-26 11:00 collect" in s


def test_logged_keeps_exit_code_and_masks(tmp_path):
    out = tmp_path / "log"
    with open(out, "w", encoding="utf-8") as f:
        r = RUN.logged([sys.executable, "-c", "import sys; print('to boss@fictional.example'); sys.exit(3)"], f)
    assert r.returncode == 3
    t = out.read_text(encoding="utf-8")
    assert "boss@" not in t and "b…@fictional.example" in t
