"""0.99.10 — an old iPhone (iOS below 16.4, e.g. iPhone SE on iOS 15) cannot show notifications from a web app.
The page says so plainly and points to «Call in Telegram» instead of the general home-screen instruction."""
import os
import re
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import team_chat as TC  # noqa: E402


def test_every_language_has_the_old_ios_line():
    for lang, (_, js) in TC.TEXT_48.items():
        assert "{v}" in js["dev_ios"] and "16.4" in js["dev_ios"], lang
        assert TC.TEXT[lang]["tg_h"] in js["dev_ios"], lang          # names the real «Call in Telegram» setting
        assert js["dev_no"], lang                                    # the general line stays for every other device


def test_page_checks_the_ios_version_before_the_general_line():
    js = TC.PREFS_JS
    assert "function iosOld()" in js
    assert js.index("T.dev_ios") < js.index("T.dev_no")


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_ios_version_detection():
    fn = re.search(r"function iosOld\(\)\{.*?\}\n", TC.PREFS_JS, re.S).group(0)
    cases = {"Mozilla/5.0 (iPhone; CPU iPhone OS 15_8_4 like Mac OS X)": "15.8",
             "Mozilla/5.0 (iPhone; CPU iPhone OS 16_3_1 like Mac OS X)": "16.3",
             "Mozilla/5.0 (iPhone; CPU iPhone OS 16_4 like Mac OS X)": None,
             "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X)": None,
             "Mozilla/5.0 (Linux; Android 13; SM-A515F)": None,
             "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)": None}
    for ua, want in cases.items():
        src = "(function(navigator){%sconsole.log(String(iosOld()))})({userAgent:%r})" % (fn, ua)
        out = subprocess.run(["node", "-e", src], capture_output=True, text=True, check=True).stdout.strip()
        assert out == str(want if want else "null"), ua
