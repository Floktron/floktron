# -*- coding: utf-8 -*-
"""0.99.88: «👥 Team» on the phone page — a save after the sign-in has closed (the phone idle past
channels.web.passkey.idle_min) said only «Not saved». Now the page says why and opens the sign-in again; the unsaved
form stays as a draft. TEST · FICTIONAL — no network."""
import json
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import team  # noqa: E402
import team_chat as TC  # noqa: E402


def test_every_language_explains_a_closed_sign_in():
    for lang, tx in team.TX.items():
        msg = tx["err"]["locked"]
        assert msg and msg != tx["err"]["bad"], lang
        import page_guide as GD                                # the guide of the page says which button brings the draft back
        assert lang not in GD.T or f"«{tx['draft_go']}»" in str(GD.T[lang]["team"]), lang


def test_the_page_answers_locked_with_a_new_sign_in_not_a_bare_error():
    js = team.JS
    assert "r.status===403&&j.error==='locked'&&W.page" in js     # only on the phone page: the desk has no sign-in
    assert "location.reload()" in js and "RELOG=true" in js
    assert "if(!RELOG&&DIRTY&&DIRTY())" in js                       # no «close without saving?» on that reload
    assert "localStorage.setItem(DK" in js                           # the draft itself is kept as before


def test_the_server_says_locked_in_json():
    sent = {}

    class H:
        headers = {"Accept": "*/*"}

        def _send(self, code, body, ctype, extra=None):
            sent.update(code=code, body=body, ctype=ctype)

    TC.locked(H(), "POST")
    assert sent["code"] == 403 and json.loads(sent["body"])["error"] == "locked"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_the_script_still_parses():
    r = subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(0,'utf8'))"], input=team.JS,
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
