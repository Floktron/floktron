"""0.99.76: the first line of a device notification can name the installation (channels.chat.push_title), so a phone that
hears from two installations (an office computer and a rented server) tells them apart; `team_chat.py push-check` shows
why a device stays silent. TEST · FICTIONAL: every person and company here is invented."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels_web as CW  # noqa: E402
import push_check as PC  # noqa: E402
import team_chat as TC  # noqa: E402
import web_push as WP  # noqa: E402
from test_team_chat import make_cfg  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    assert TC.push_sub(c, "boss", {"ep": "https://web.push.apple.com/TEST-boss", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) == ""
    return c


def sent(c):
    with open(os.path.join(c["_outbox"], "web_push.jsonl"), encoding="utf-8") as f:
        return [json.loads(x)["payload"] for x in f]


def test_default_title_is_floktron(cfg):
    TC._wpush(cfg, "boss", "u", wait=True)
    p = sent(cfg)[-1]
    assert p["ti"] == "FLOKTRON"
    if "notification" in p:
        assert p["notification"]["title"] == "FLOKTRON"


def test_own_title_goes_to_both_paths(cfg):
    cfg["channels"]["chat"]["push_title"] = "  FLOKTRON ·   server  "
    cfg["channels"]["web"]["public_url"] = "https://TEST.example.invalid"
    TC._wpush(cfg, "boss", "u", wait=True)
    p = sent(cfg)[-1]
    assert p["ti"] == "FLOKTRON · server" and p["notification"]["title"] == "FLOKTRON · server"


def test_title_is_cut_to_40(cfg):
    cfg["channels"]["chat"]["push_title"] = "X" * 90
    assert TC.push_title(cfg) == "X" * 40


def test_service_worker_reads_the_title():
    assert "showNotification(nt.title||d.ti||'FLOKTRON'" in CW.SW_JS


def test_push_check_lists_devices_without_address(cfg, capsys):
    assert PC.push_check(cfg) == 0
    out = capsys.readouterr().out
    assert "boss: 1 device(s) · web.push.apple.com" in out and "TEST-boss" not in out


def test_push_check_sends_a_test_and_prints_the_answer(cfg, capsys, monkeypatch):
    got = []
    monkeypatch.setattr(TC.WP, "send", lambda *a, **k: got.append(a[3]) or 403)
    assert PC.push_check(cfg, ["boss"]) == 1
    assert "→ web.push.apple.com: 403" in capsys.readouterr().out
    assert got[0]["k"] == "t" and got[0]["ti"] == "FLOKTRON"
