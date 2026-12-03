# -*- coding: utf-8 -*-
"""0.91 — the guard of the rights files: a change made past FLOKTRON is found, not applied, and only a manager decides.
TEST · FICTIONAL: Demo SIA, people that do not exist."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, os.path.join(HERE, "..", "scripts", "bot"))

import debuggers as D  # noqa: E402
import rights_guard as RG  # noqa: E402
import team as TM  # noqa: E402
from mail import send as S  # noqa: E402


def _cfg(tmp_path):
    return {"_path": str(tmp_path / "config.yaml"), "telegram": {"data_dir": str(tmp_path / "data")},
            "company": {"language": "en", "name": "Demo SIA TEST"}}


def _people():
    return {"anna": {"name": "Anna TEST (fictional)", "role": "worker", "team": "Office TEST", "reports_to": "boss", "time": True},
            "juris": {"name": "Juris TEST (fictional)", "role": "lead", "team": "Site TEST", "reports_to": "boss", "time": False}}


def _edit(path, fn):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    fn(d)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)


def test_a_save_is_sealed_and_read_back(tmp_path):
    cfg = _cfg(tmp_path)
    TM.save(cfg, _people())
    d = str(tmp_path / "data")
    assert RG.read(TM.path(cfg))[0] == "ok"
    assert TM.load(cfg)["juris"]["role"] == "lead"
    rows = S.read_journal(os.path.join(d, RG.JOURNAL))
    assert len(rows) == 1 and rows[0]["file"] == "team.json" and "+anna" in rows[0]["what"]
    assert "Anna" not in json.dumps(rows) and S.verify_journal(os.path.join(d, RG.JOURNAL))[0]
    assert oct(os.stat(os.path.join(d, RG.JOURNAL)).st_mode & 0o777) == "0o600" or os.name == "nt"


def test_a_role_raised_by_hand_is_not_applied(tmp_path):
    cfg = _cfg(tmp_path)
    TM.save(cfg, _people())
    assert TM.load(cfg)["anna"]["role"] == "worker"
    _edit(TM.path(cfg), lambda d: d["people"]["anna"].update(role="head"))
    assert TM.load(cfg)["anna"]["role"] == "worker"                       # the last sealed content
    d = str(tmp_path / "data")
    f = RG.findings(d)["team.json"]
    assert f["state"] == "changed" and "anna: role worker→head" in f["what"] and f["copy"]
    assert "not by FLOKTRON" in RG.message(d, "team.json") and len(RG.buttons(d, "team.json")) == 2
    assert RG.status(d)["st"] == "bad"


def test_keep_accepts_and_back_returns(tmp_path):
    cfg = _cfg(tmp_path)
    d = str(tmp_path / "data")
    TM.save(cfg, _people())
    _edit(TM.path(cfg), lambda x: x["people"]["anna"].update(role="head"))
    TM.load(cfg)
    keep = [b for _, b in RG.buttons(d, "team.json") if b.startswith("rg:k:")][0]
    assert "accepted" in RG.press([TM.path(cfg)], keep)
    assert TM.load(cfg)["anna"]["role"] == "head" and "team.json" not in RG.findings(d)
    _edit(TM.path(cfg), lambda x: x["people"].pop("juris"))
    assert "juris" in TM.load(cfg)
    back = [b for _, b in RG.buttons(d, "team.json") if b.startswith("rg:b:")][0]
    assert "is back" in RG.press([TM.path(cfg)], back)
    assert "juris" in TM.load(cfg) and RG.read(TM.path(cfg))[0] == "ok"
    assert [f for f in os.listdir(os.path.join(d, RG.BACKUPS)) if ".rejected." in f]
    assert S.verify_journal(os.path.join(d, RG.JOURNAL))[0]
    assert RG.status(d)["st"] == "ok"


def test_an_old_button_does_not_accept_a_newer_change(tmp_path):
    cfg = _cfg(tmp_path)
    d = str(tmp_path / "data")
    TM.save(cfg, _people())
    _edit(TM.path(cfg), lambda x: x["people"]["anna"].update(team="Other TEST"))
    TM.load(cfg)
    keep = [b for _, b in RG.buttons(d, "team.json") if b.startswith("rg:k:")][0]
    _edit(TM.path(cfg), lambda x: x["people"]["anna"].update(role="boss"))
    assert "changed again" in RG.press([TM.path(cfg)], keep)
    assert TM.load(cfg)["anna"]["role"] == "worker"
    assert "role worker→boss" in RG.findings(d)["team.json"]["what"]


def test_a_damaged_or_missing_file_is_never_an_empty_team(tmp_path):
    cfg = _cfg(tmp_path)
    d = str(tmp_path / "data")
    TM.save(cfg, _people())
    with open(TM.path(cfg), "w", encoding="utf-8") as f:
        f.write('{"v": 1, "people": {"anna": ')                        # cut in the middle
    assert set(TM.load(cfg)) == {"anna", "juris"}
    assert RG.findings(d)["team.json"]["state"] == "broken"
    assert [b for _, b in RG.buttons(d, "team.json")] and all(b.startswith("rg:b:") for _, b in RG.buttons(d, "team.json"))
    assert RG.keep(d, "team.json") == "cant_keep"
    os.remove(TM.path(cfg))
    assert set(TM.load(cfg)) == {"anna", "juris"} and RG.findings(d)["team.json"]["state"] == "gone"
    assert RG.back(d, "team.json") == "backed" and RG.read(TM.path(cfg))[0] == "ok"


def test_a_file_from_before_the_guard_is_sealed_once(tmp_path):
    cfg = _cfg(tmp_path)
    d = str(tmp_path / "data")
    os.makedirs(d)
    with open(TM.path(cfg), "w", encoding="utf-8") as f:
        json.dump({"v": 1, "people": _people()}, f)
    assert set(TM.load(cfg)) == {"anna", "juris"}
    rows = S.read_journal(os.path.join(d, RG.JOURNAL))
    assert len(rows) == 1 and rows[0]["why"].startswith("baseline")
    assert TM.load(cfg) and len(S.read_journal(os.path.join(d, RG.JOURNAL))) == 1


def test_a_debugger_level_raised_by_hand_stays_low(tmp_path):
    d = str(tmp_path)
    st, p, code = D.add(d, "Dbg TEST (fictional)", level=1)
    D.join(d, code, 7001)
    _edit(os.path.join(d, D.FILE), lambda x: x["people"][0].update(level=3))
    assert D.who(d, 7001)["level"] == 1
    assert "#1: level 1→3" in RG.findings(d)["debuggers.json"]["what"]
    _edit(os.path.join(d, D.FILE), lambda x: x["people"].append(dict(x["people"][0], n=2, name="Ghost TEST", chat="7002")))
    assert D.who(d, 7002) is None                                         # a line added by hand is nobody
    assert D.turn_off(d, 1)["name"] == "Dbg TEST (fictional)"             # the manager's own change goes over it …
    assert D.who(d, 7001) is None and D.who(d, 7002) is None
    f = RG.findings(d)["debuggers.json"]                                  # … and the managers are still told
    assert f["state"] == "replaced" and RG.buttons(d, "debuggers.json") == []
    RG.told(d, "debuggers.json")
    assert RG.findings(d) == {} and RG.status(d)["st"] == "ok"


def test_a_removed_journal_line_is_found(tmp_path):
    cfg = _cfg(tmp_path)
    d = str(tmp_path / "data")
    for role in ("worker", "lead", "head"):
        p = _people()
        p["anna"]["role"] = role
        TM.save(cfg, p)
    j = os.path.join(d, RG.JOURNAL)
    lines = open(j, encoding="utf-8").read().splitlines()
    with open(j, "w", encoding="utf-8") as f:
        f.write("\n".join([lines[0], lines[2]]) + "\n")
    assert RG.status(d)["st"] == "bad" and "journal" in RG.status(d)["text"]


def test_copies_are_kept_to_a_limit(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    monkeypatch.setattr(RG, "KEEP", 3)
    for i in range(6):
        p = _people()
        p["anna"]["team"] = f"Team{i} TEST"
        TM.save(cfg, p)
    names = [f for f in os.listdir(os.path.join(str(tmp_path / "data"), RG.BACKUPS)) if f.startswith("team.json.")]
    assert len(names) == 3 and TM.load(cfg)["anna"]["team"] == "Team5 TEST"


class _Api:
    def __init__(self):
        self.sent = []

    def call(self, method, **p):
        self.sent.append((method, p))
        return {"message_id": len(self.sent)}


def test_the_bot_tells_the_managers_once_and_takes_only_their_press(tmp_path):
    import telegram_bot as tb
    d = str(tmp_path)
    api = _Api()
    bot = tb.Bot(api, {"start": "a", "steps": {"a": {"text": "TEST", "final": True}}},
                 {"manager_chat_ids": ["111"], "team_chat_ids": ["222"], "strangers": "ignore", "debuggers": {"enabled": True},
                  "_company": {"language": "en", "name": "Demo SIA TEST"}}, tb.Store(data_dir=d))
    st, p, code = D.add(d, "Dbg TEST (fictional)", level=1)
    D.join(d, code, 7001)
    bot.rights_due()
    assert not api.sent
    _edit(os.path.join(d, D.FILE), lambda x: x["people"][0].update(level=3))
    bot.rights_due()
    bot.rights_due()
    asks = [p for m, p in api.sent if m == "sendMessage"]
    assert len(asks) == 1 and asks[0]["chat_id"] == 111 and "level 1→3" in asks[0]["text"]
    data = asks[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    assert data.startswith("rg:k:" + RG.pid(os.path.join(d, D.FILE)) + ":")

    def press(chat):
        bot.handle({"update_id": 1, "callback_query": {"id": "q", "data": data, "from": {"id": chat},
                                                       "message": {"message_id": 5, "chat": {"id": chat, "type": "private"}, "text": "x"}}})
    press(222)                                                            # a team member is not a manager
    assert D.who(d, 7001)["level"] == 1 and "debuggers.json" in RG.findings(d)
    press(111)
    assert D.who(d, 7001)["level"] == 3 and RG.findings(d) == {}


def test_health_has_a_rights_row(tmp_path):
    import health
    cfg = _cfg(tmp_path)
    d = str(tmp_path / "data")
    assert health.check_rights(cfg, d) is None
    TM.save(cfg, _people())
    assert health.check_rights(cfg, d)["st"] == "ok"
    _edit(TM.path(cfg), lambda x: x["people"]["anna"].update(role="head"))
    r = health.check_rights(cfg, d)
    assert r["st"] == "bad" and r["fix"] == "python3 scripts/rights_guard.py"


def test_another_file_of_the_company_can_be_guarded_too(tmp_path):
    """telegram.rights_guard.extra: any JSON file whose writers use rights_guard.writing. Contacts and keys never reach
    the journal — only that they changed."""
    p = str(tmp_path / "own" / "people.json")
    os.makedirs(os.path.dirname(p))
    body = {"users": {"anna": {"role": "worker", "phone": "+371 20000000", "web_token": "tok-TEST-1"}}, "web": {"lan": False}}
    with RG.writing(p, "own tool"):
        with open(p, "w", encoding="utf-8") as f:
            json.dump(body, f)
    assert RG.read(p)[0] == "ok"
    _edit(p, lambda x: x["users"]["anna"].update(role="boss", web_token="tok-TEST-2", phone="+371 20000001"))
    st, raw = RG.read(p)
    assert st == "changed" and json.loads(raw)["users"]["anna"]["role"] == "worker"
    what = RG.findings(os.path.dirname(p))["people.json"]["what"]
    assert "role worker→boss" in what and "web_token" in what and "phone" in what
    assert "tok-TEST" not in what and "2000000" not in what
    assert "accepted" in RG.press([p], [b for _, b in RG.buttons(os.path.dirname(p), "people.json") if ":k:" in b][0])
    assert RG.status(os.path.dirname(p))["st"] == "ok"
