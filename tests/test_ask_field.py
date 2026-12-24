# -*- coding: utf-8 -*-
"""1.1.29 (scripts/ask_field.py): a question with a text field is a part of the page — the browser's prompt() may be held
back on an iPhone, and the button then looked dead. No network, no company data."""
import glob
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ask_field as AF  # noqa: E402
import dept_desk  # noqa: E402
import meeting_notes  # noqa: E402


def src(name):
    with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as f:
        return f.read()


def test_no_page_asks_with_the_window_of_the_browser():
    bad = [os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "scripts", "**", "*.py"), recursive=True)
           if os.path.basename(p) != "ask_field.py" and re.search(r"\bprompt\(['\"XTb]", open(p, encoding="utf-8").read())]
    assert not bad, bad


@pytest.mark.parametrize("name", ["week.py", "sites.py", "meeting_notes.py", "dept_desk.py"])
def test_a_page_that_asks_brings_the_field_with_it(name):
    s = src(name)
    assert "fkAsk(" in s and "ask_field.JS + " in s


def test_the_field_never_builds_html_from_text():
    assert "innerHTML" not in AF.JS and "insertAdjacentHTML" not in AF.JS and "textContent" in AF.JS
    assert set(AF.TEXT) == {"en", "ru", "lv"}


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
@pytest.mark.parametrize("js", [AF.JS, meeting_notes.JS, dept_desk.JS], ids=["field", "meetings", "departments"])
def test_the_script_is_valid(js, tmp_path):
    p = tmp_path / "x.js"
    p.write_text(js, encoding="utf-8")
    r = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
