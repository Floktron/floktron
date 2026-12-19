"""1.0.8 — the team week for 150–200 people: search in any alphabet, numbered tiles (closed), write / call from the tile, days closed. TEST · FICTIONAL."""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402
import week as WK  # noqa: E402
from test_week import MON, make_cfg, shift  # noqa: E402


def _cfg(tmp_path, n=0):
    cfg = make_cfg(tmp_path)
    cfg["company"]["language"] = "ru"
    P = cfg["channels"]["people"]
    P["ap"] = {"name": "Aleksejs Poļakovs (TEST)", "channel": "web", "time": True, "reports_to": "boss"}
    P["ip"] = {"name": "Иван Петров (TEST)", "channel": "web", "time": True, "reports_to": "boss"}
    for i in range(n):
        P[f"p{i:03d}"] = {"name": f"Test{i:03d} Fiktīvs", "channel": "web", "time": True, "reports_to": "boss"}
    shift(cfg, "ap", "2026-11-30", "08:00", "17:00")
    return cfg


def test_tiles_numbered_closed_and_counted(tmp_path):
    cfg = _cfg(tmp_path, n=150)
    h = WK.page_team(cfg, C.people(cfg)["boss"], MON)
    n = h.count('<details class="lp"')
    assert n >= 150 and f"👷 Людей: {n}" in h and 'id="lpq"' in h
    assert '<span class="sn">1</span>' in h and f'<span class="sn">{n}</span>' in h
    assert not re.search(r'<details class="lp"[^>]* open', h)                    # every tile closed
    assert h.count('<details class="lpd"') == n and "📅 Дни недели · отмечено 1 из 7" in h   # days closed inside


def test_search_key_any_alphabet(tmp_path):
    key = WK._search_key("Aleksejs Poļakovs")
    for q in ("Поляков", "polyakov", "Poljakovs"):
        f = TC.fz(q)
        assert f in key or re.sub("[aeiou]", "", f) in key, q
    assert TC.fz("petrov") in WK._search_key("Иван Петров")


def test_write_and_call_follow_chat_rules(tmp_path):
    cfg = _cfg(tmp_path)
    P = C.people(cfg)
    h = WK.page_team(cfg, P["boss"], MON)
    if TC.can_dm(cfg, "boss", "ap", TC.people(cfg)):
        assert 'class="lpn" data-dm="ap"' in h and 'data-dm="ap" title' in h
    else:
        assert 'data-dm="ap"' not in h
    assert 'data-dm="boss"' not in h                                              # not to oneself
    calls = TC._calls()
    if not calls.ok_user(cfg, "ap", TC.people(cfg)):
        assert 'data-zv' not in h                                                 # calls off — no 📞


def test_call_hash_in_calls_script():
    import team_calls
    src = open(team_calls.__file__, encoding="utf-8").read()
    assert "location.hash==='#call'" in src and "confirm(" in src


def test_name_opens_private_chat_and_call_button(tmp_path):
    cfg = _cfg(tmp_path)
    cfg["channels"]["chat"] = {"enabled": True, "calls": {"enabled": True}}
    for k in ("boss", "ap", "ip"):
        cfg["channels"]["people"][k]["chat"] = True
    cfg["channels"]["chat"]["calls"]["only"] = ["boss", "ap"]
    h = WK.page_team(cfg, C.people(cfg)["boss"], MON)
    assert 'class="lpn" data-dm="ap"' in h and 'data-dm="ap" data-zv="1"' in h      # name → private chat; 📞 when both may call
    assert 'class="lpn" data-dm="ip"' in h and 'data-dm="ip" data-zv' not in h       # the second person may not call → only ✉️
    assert 'data-dm="wrk"' not in h                                                    # not in the chat → name only


def test_tile_shows_who_approved(tmp_path):
    cfg = _cfg(tmp_path)
    P = C.people(cfg)
    h = WK.page_team(cfg, P["boss"], MON)
    assert "✅ Утвердил(а)" not in h and "✉️" not in h                          # nothing approved yet; 💬 instead of ✉️
    assert WK.act(cfg, P["boss"], {"op": "approve", "pid": "ap", "wk": MON.isoformat()})[0] == ""
    r = WK.week(cfg, "ap", MON)
    assert r["by"] == "boss" and r["by_at"]
    h = WK.page_team(cfg, P["boss"], MON)
    assert '<div class="lpby">✅ Утвердил(а): Boss (TEST) · ' in h


def test_own_tile_even_without_hours(tmp_path):
    cfg = _cfg(tmp_path)
    P = C.people(cfg)
    h = WK.page_team(cfg, P["boss"], MON)
    me = h.split('data-k="pme"')[1].split("</details>")[0]
    assert h.count('data-k="pme"') == 1 and '<span class="sn">Я</span>' in h and "Boss (TEST)" in me
    assert "без учёта часов" in me and "Одобрить" not in me                      # the manager without hours: view only


def test_approved_week_is_closed_only_manager_changes(tmp_path):
    from test_week import make_cfg as mk, shift as sh
    cfg = mk(tmp_path)
    sh(cfg, "wrk", "2026-12-01", "08:00", "17:00")
    P = C.people(cfg)
    wk = MON.isoformat()
    assert WK.act(cfg, P["lead"], {"op": "approve", "pid": "wrk", "wk": wk})[0] == ""
    assert WK.week(cfg, "wrk", MON)["status"] == "ok"
    assert WK.act(cfg, P["wrk"], {"op": "submit", "wk": wk})[0]                    # handed in once: no reopening by the member
    for op in ({"op": "fix", "pid": "wrk", "wk": wk, "date": "2026-12-01", "end": "16:00", "why": "x"},
               {"op": "return", "pid": "wrk", "wk": wk, "why": "x"}):
        assert WK.act(cfg, P["lead"], op)[0]                                         # the lead does not change a closed week
    h = WK.page_team(cfg, P["lead"], MON).split('data-k="pwrk"')[1].split('data-k="p')[0]
    assert "&quot;approve&quot;" not in h and "🔒 week closed" in h
    assert WK.act(cfg, P["boss"], {"op": "fix", "pid": "wrk", "wk": wk, "date": "2026-12-01", "end": "16:00", "why": "left early"})[0] == ""
    r = WK.week(cfg, "wrk", MON)
    assert r["status"] == "ok" and r["by"] == "boss"                                 # the manager's change keeps it closed, approved by them


def test_contract_hours_and_lunch_from_questionnaire(tmp_path):
    import team as TM
    cfg = make_cfg(tmp_path)
    d = {"op": "add", "name": "Zane Test (TEST)", "role": "worker", "time": True, "dog_h": "10", "obed": "0", "confirm": False}
    st, j = TM.op(cfg, d, "ru")
    assert st == 200 and j.get("ok"), j
    pid = next(k for k, v in TM.load(cfg).items() if v["name"].startswith("Zane"))
    u = TM.load(cfg)[pid]
    assert u["day_hours"] == 10.0 and u["lunch_min"] == 0
    assert WK.lunch_cfg(cfg, pid)[0] == 0 and WK.week(cfg, pid, MON)["norm"] == 10 * 5 * 60
    assert TM.op(cfg, dict(d, op="edit", id=pid, dog_h="free", obed="30"), "ru")[0] == 200
    assert WK.week(cfg, pid, MON)["over"] == 0 and WK.lunch_cfg(cfg, pid)[0] == 30
    assert TM.op(cfg, dict(d, dog_h="13"), "ru")[0] == 400                          # only the listed choices
