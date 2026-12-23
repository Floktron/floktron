"""0.77.1: invoices and tasks on the app icon — the same device signal as the team chat, +1 on the icon, never a name or a sum.
TEST · FICTIONAL: every person and company here is invented."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import mail_watch as MW  # noqa: E402
import task_notice as tn  # noqa: E402
import team_chat as TC  # noqa: E402
import web_push as WP  # noqa: E402
from test_team_chat import make_cfg  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    for pid in ("boss", "w1"):
        assert TC.push_sub(c, pid, {"ep": f"https://web.push.apple.com/TEST-{pid}", "p": WP.keypair()[1], "a": WP.b64(bytes(16))}) == ""
    return c


def sent(c):
    try:
        with open(os.path.join(c["_outbox"], "web_push.jsonl"), encoding="utf-8") as f:
            return [json.loads(x) for x in f]
    except OSError:
        return []


def test_task_gives_signal_and_plus_one(cfg):
    n0 = TC.counts(cfg, "boss")["n"]
    assert TC.counts(cfg, "boss")["f"] == 0
    C.deliver(cfg, "📬 TEST Ozols SIA · offer 12 000 €", tn.buttons("mail", "a1"), lambda t, m: "")
    k = TC.counts(cfg, "boss")
    assert k["f"] == 1 and k["n"] == n0 + 1
    mine = [x for x in sent(cfg) if x["url"].endswith("TEST-boss")]
    assert len(mine) == 1
    pl = mine[0]["payload"]
    assert pl["k"] == "d" and pl["n"] == n0 + 1 and pl["to"] == "/m#at=mail:a1"          # 1.1.26: opens at its card
    assert pl["notification"]["app_badge"] == str(n0 + 1) and pl["notification"]["navigate"].endswith("/m#at=mail:a1")
    assert pl["b"] == TC.tx(cfg)["wp_d"]
    assert "Ozols" not in json.dumps(pl, ensure_ascii=False) and "12 000" not in json.dumps(pl, ensure_ascii=False)


def test_report_without_buttons_is_not_a_task(cfg):
    C.deliver(cfg, "Evening report TEST", None, lambda t, m: "")
    assert TC.counts(cfg, "boss")["f"] == 0 and not sent(cfg)


def test_person_without_chat_is_not_counted(cfg):
    assert TC.box_add(cfg, "guest", "s") == 0 and TC.box_n(cfg, "guest") == 0
    assert TC.box_add(cfg, "boss", "x") == 0 and TC.box_n(cfg, "boss") == 0


def test_invoices_one_signal_plus_k_and_page_line(cfg):
    logged = []
    MW.app_icon(cfg, "🧾 Invoices waiting to be read: 3\n• TEST Cloud Ltd/invoice.pdf", 3, logged.append)
    assert not logged and TC.box_n(cfg, "boss") == 3 and TC.box_n(cfg, "w1") == 0
    mine = [x["payload"] for x in sent(cfg)]
    assert len(mine) == 1 and mine[0]["k"] == "s" and mine[0]["b"] == TC.tx(cfg)["wp_s"]
    assert "Cloud" not in json.dumps(mine[0], ensure_ascii=False)
    with open(C.paths(cfg)["feed"], encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    assert rows[-1]["person"] == "boss" and "TEST Cloud Ltd" in rows[-1]["text"] and rows[-1]["buttons"] == []


def test_quiet_time_counts_without_signal(cfg, monkeypatch):
    monkeypatch.setattr(TC, "quiet", lambda *a, **k: True)
    assert TC.box_add(cfg, "boss", "s") == 0
    assert TC.box_n(cfg, "boss") == 1 and not sent(cfg)


def test_opening_the_page_clears(cfg):
    TC.box_add(cfg, "boss", "d")
    TC.box_add(cfg, "boss", "s", k=2)
    assert TC.counts(cfg, "boss")["f"] == 3
    assert TC.box_clear(cfg, "boss") == 3 and TC.counts(cfg, "boss")["f"] == 0
    assert "TC.box_clear(cfg, u[\"id\"])" in open(os.path.join(ROOT, "scripts", "channels_web.py"), encoding="utf-8").read()


def test_chat_signal_still_opens_the_chat(cfg):
    TC._wpush(cfg, "boss", "t")
    pl = sent(cfg)[-1]["payload"]
    assert pl["to"] == "/m/chat" and pl["notification"]["navigate"].endswith("/m/chat")
    assert "d.to||'/m/chat'" in CW.SW_JS and "e.notification.data||'/m/chat'" in CW.SW_JS


def test_three_languages_have_both_lines():
    for lang in ("en", "lv", "ru"):
        t = TC.tx({"company": {"language": lang}})
        assert t["wp_s"].startswith("🧾") and t["wp_d"].startswith("📌")


def test_first_page_hint_only_for_chat_people_and_only_when_on(cfg):
    boss, guest = C.people(cfg)["boss"], C.people(cfg)["guest"]
    html = CW.page(cfg, boss)
    assert 'id="pnh" style="display:none' in html and "/m/chat/prefs" in html and "Notification.permission!=='granted'" in html
    assert 'id="pnh"' not in CW.page(cfg, guest)
    cfg["channels"]["chat"]["device_push"] = False
    assert TC.push_hint(cfg) == ""
