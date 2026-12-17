# -*- coding: utf-8 -*-
"""0.64.1: the installers check the VERSION of every package against the lock file, not only that it imports;
the move / backup buttons install from lock files with fingerprints too. TEST · FICTIONAL — no network."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "install"))
import deps_ok  # noqa: E402

LOCK = """# TEST
openpyxl==3.1.5 \\
    --hash=sha256:aaaa
PyYAML==6.0.3 \\
    --hash=sha256:bbbb
tzdata==2026.6; sys_platform == "win32" \\
    --hash=sha256:cccc
"""


def test_pins_follow_the_platform_marker():
    assert deps_ok.pins(LOCK, "linux") == [("openpyxl", "3.1.5"), ("PyYAML", "6.0.3")]
    assert ("tzdata", "2026.6") in deps_ok.pins(LOCK, "win32")


def test_the_package_without_a_build_for_an_intel_mac_is_not_asked_for_there():
    lock = LOCK + 'cryptography==50.0.2; sys_platform != "darwin" or platform_machine == "arm64" \\\n    --hash=sha256:dddd\n'
    assert ("cryptography", "50.0.2") in deps_ok.pins(lock, "linux", "x86_64")
    assert ("cryptography", "50.0.2") in deps_ok.pins(lock, "darwin", "arm64")
    assert ("cryptography", "50.0.2") in deps_ok.pins(lock, "win32", "AMD64")
    assert ("cryptography", "50.0.2") not in deps_ok.pins(lock, "darwin", "x86_64")
    real = open(os.path.join(ROOT, "requirements-lock.txt"), encoding="utf-8").read()
    assert {"cryptography", "cffi", "pycparser"} <= {n for n, _ in deps_ok.pins(real, "linux", "x86_64")}
    assert not {"cryptography", "cffi", "pycparser"} & {n for n, _ in deps_ok.pins(real, "darwin", "x86_64")}


def test_an_import_that_works_is_not_enough():
    wanted = deps_ok.pins(LOCK, "linux")
    have = {"openpyxl": "3.1.5", "PyYAML": "5.4.1"}
    assert deps_ok.differences(wanted, have.__getitem__) == [("pyyaml", "6.0.3", "5.4.1")]
    have["PyYAML"] = "6.0.3"
    assert deps_ok.differences(wanted, have.__getitem__) == []


def test_real_lock_files_parse_and_every_installer_uses_them():
    for name in ("requirements-lock.txt", "requirements-move-lock.txt"):
        text = open(os.path.join(ROOT, name), encoding="utf-8").read()
        assert deps_ok.pins(text, "linux"), name
        for block in re.split(r"\n(?=[A-Za-z])", text[text.index("\n" + deps_ok.pins(text, "linux")[0][0]) + 1:].strip()):
            assert "--hash=sha256:" in block, block[:40]
    inst = os.path.join(ROOT, "scripts", "install")
    for f in ("install_mac.command", "install_linux.sh", "install_windows.ps1",
              "move_mac.command", "move_linux.sh", "move_windows.bat"):
        t = open(os.path.join(inst, f), encoding="utf-8").read()
        assert "deps_ok.py" in t and "--require-hashes -r" in t, f
        assert "import openpyxl" not in t, f
        if f.startswith("move_"):
            assert "requirements-move-lock.txt" in t and "pip install --user -q openpyxl" not in t, f
