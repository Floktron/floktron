# -*- coding: utf-8 -*-
"""The gate guards its own settings; the phone signature is read strictly; the mail password comes from the system
store; a POST from another site is refused. TEST · FICTIONAL — no network."""
import json
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import action_gate as G  # noqa: E402
import channels as C  # noqa: E402
import channels_web as W  # noqa: E402
import passkey as P  # noqa: E402
from mail import send as S  # noqa: E402

H = 3600


def looks(c, t, h0, h1, data=None):
    """The bot and the page look at the file from hour h0 to hour h1 → what waits then."""
    weak = None
    for n in range(int((h1 - h0) * 6.7) + 1):
        for who in ("bot", "page"):
            weak = G.in_force(c, data, now=t + (h0 + n * 0.15) * H, who=who)[1]
    return weak
KEYS = {"creds": {"L0": [{"id": "x", "x": "1", "y": "1"}]}}


def cfg(ids=(111,), **actions):
    return {"company": {"language": "en"}, "telegram": {"manager_chat_ids": list(ids)}, "actions": actions}


@pytest.fixture
def gate(tmp_path, monkeypatch):
    log = tmp_path / "task_actions.jsonl"
    monkeypatch.setattr(C, "paths", lambda c: {"actions": str(log), "state": str(tmp_path / "state.json")})
    asked, said, told = [], [], []
    monkeypatch.setattr(G, "_tell", lambda c, text, buttons=None: told.append((text, c["telegram"]["manager_chat_ids"])) or "")
    monkeypatch.setattr(C, "data_dir", lambda c: str(tmp_path))

    def ask(c, text, buttons):
        asked.append((text, buttons, c["telegram"]["manager_chat_ids"]))
        return ""

    def run(c, args=("TEST",), now=None):
        return G.confirm(c, "iban-ok", "TEST", list(args), data=str(tmp_path), out=said.append, ask=ask, now=now)

    def press(ans="y", chat=111):
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": "2099-01-01 00:00", "chat": str(chat), "kind": "act",
                                "key": asked[-1][1][0][1].split(":")[2], "ans": ans}) + "\n")
    run.asked, run.said, run.press, run.data, run.told = asked, said, press, str(tmp_path), told
    run.accept = lambda c, now=None: G.accept(c, data=str(tmp_path), out=said.append, ask=ask, now=now)
    return run


def test_a_new_installation_with_off_stays_off(gate):
    assert gate(cfg(confirm="off")) is True and not gate.asked


def test_off_written_into_the_file_does_not_act(gate):
    gate(cfg())
    assert gate(cfg(confirm="off"), args=("other",)) is False
    assert "without the manager's «yes»" in "".join(gate.said) and len(gate.asked) == 2
    assert gate(cfg(confirm="off"), args=("late",), now=__import__("time").time() + 1000 * H) is False   # off never comes by itself


def test_off_after_the_managers_yes(gate):
    gate(cfg())
    off = cfg(confirm="off")
    assert gate.accept(off) is False
    gate.press("y")
    assert gate.accept(off) is True
    assert gate(off) is True


def test_no_managers_at_all_is_not_a_way_around(gate):
    gate(cfg())
    assert gate(cfg(ids=()), args=("other",)) is False
    assert gate.asked[-1][2] == ["111"]


def test_a_manager_added_to_the_file_cannot_answer_yet(gate):
    gate(cfg())
    both = cfg(ids=(111, 666))
    gate(both, args=("other",))
    assert gate.asked[-1][2] == ["111"]
    gate.press("y", chat=666)
    assert gate(both, args=("other",)) is False
    gate.press("y", chat=111)
    assert gate(both, args=("other",)) is True


def test_new_managers_count_after_24_hours(gate):
    import time
    t = time.time()
    gate(cfg(), now=t)
    new = cfg(ids=(222,))
    gate(new, args=("a",), now=t)
    gate(new, args=("b",), now=t + 23 * H)
    assert gate.asked[-1][2] == ["111"]
    looks(new, t, 0, 25, gate.data)
    gate(new, args=("c",), now=t + 25 * H)
    assert [str(x) for x in gate.asked[-1][2]] == ["222"]
    other = cfg(ids=(333,))                                      # a third list starts its own 24 hours
    gate(other, args=("d",), now=t + 26 * H)
    assert gate.asked[-1][2] == ["222"]


def test_off_together_with_new_managers_never_acts_by_itself(gate):
    import time
    t = time.time()
    gate(cfg(), now=t)
    bad = cfg(ids=(666,), confirm="off")
    for n, h in enumerate((0, 25, 50, 75)):
        looks(bad, t, max(0, h - 25), h, gate.data)
        assert gate(bad, args=(n,), now=t + h * H) is False


def test_one_of_two_managers_left_needs_no_question(gate):
    gate(cfg(ids=(111, 222)))
    assert G.in_force(cfg(ids=(222,)), gate.data)[1] == []


def test_back_to_the_old_settings_clears_the_note(gate):
    gate(cfg())
    assert G.in_force(cfg(confirm="off"), gate.data)[1] == ["confirm"]
    assert G.check(cfg(confirm="off"), gate.data)[0] is False
    assert G.in_force(cfg(), gate.data)[1] == []
    assert G.check(cfg(), gate.data)[0] is True


def test_the_phone_check_is_not_weakened_from_the_file(gate, monkeypatch):
    web = {"web": {"public_url": "https://m.example.test"}, "people": {"L0": {"manager": True}}}
    monkeypatch.setattr(C, "_read_json", lambda p: KEYS)
    monkeypatch.setattr(C, "people", lambda c: {"L0": {"manager": True}})
    good = dict(cfg(), channels=web)
    assert G.channel(good) == "passkey"
    G.in_force(good, gate.data)
    now, weak = G.in_force(dict(cfg(fallback="telegram"), channels=dict(web, web={"public_url": ""})), gate.data)
    assert weak == ["fallback", "public_url"] and G.channel(now) == "passkey"


def page(*managers, ids=(111,), **passkey):
    return dict(cfg(ids=ids), channels={"web": {"public_url": "https://m.example.test", "passkey": passkey},
                                        "people": {p: {"name": p, "manager": p in managers} for p in ("L0", "L5")}})


def test_a_worker_written_as_manager_does_not_sign(gate, monkeypatch):
    import time
    monkeypatch.setattr(C, "_read_json", lambda p: {"creds": {"L0": KEYS["creds"]["L0"], "L5": KEYS["creds"]["L0"]}})
    monkeypatch.setattr(C, "_write_json", lambda p, d: None)
    t = time.time()
    G.in_force(page("L0"), gate.data, now=t)
    bad = page("L0", "L5")
    now, weak = G.in_force(bad, gate.data, now=t)
    assert weak == ["page managers"] and set(G._signers(now)) == {"L0"}
    assert G.may_answer(bad, "L0") and not G.may_answer(bad, "L5")
    G.in_force(page("L5"), gate.data, now=t)                       # the only one replaced: the earlier one still signs
    assert set(G._signers(G.in_force(page("L5"), gate.data, now=t)[0])) == {"L0"}
    assert looks(page("L5"), t, 0, 73, gate.data) == [] and G.may_answer(page("L5"), "L5")


def test_nobody_left_on_the_page_does_not_open_the_buttons(gate, monkeypatch):
    monkeypatch.setattr(C, "_read_json", lambda p: KEYS)
    monkeypatch.setattr(C, "_write_json", lambda p, d: None)
    G.in_force(page("L0"), gate.data)
    now, weak = G.in_force(page(), gate.data)
    assert weak == ["page managers"] and G.channel(now) == "passkey"
    now, weak = G.in_force(page("L0", manager_telegram=True), gate.data)
    assert weak == ["manager_telegram"] and P.Passkeys(page("L0", manager_telegram=True)).mgr_tg is False


def test_the_earlier_managers_hear_of_it_once(gate):
    gate(cfg())
    for n in range(3):
        gate(cfg(ids=(666,)), args=(n,))
    assert len(gate.told) == 1 and gate.told[0][1] == ["111"] and "put config.yaml back" in gate.told[0][0]


def test_a_new_chat_does_not_allow_devices_and_an_old_process_does_not_reset_the_wait(gate, monkeypatch):
    import time
    import page_guard
    t = time.time()
    gate(cfg(), now=t)
    new = cfg(ids=(666,))
    G.in_force(new, gate.data, now=t)
    log = C.paths(new)["actions"]
    open(log, "w", encoding="utf-8").close()
    g = page_guard.Guard(new)
    g._new_presses()
    with open(log, "a", encoding="utf-8") as f:
        for chat in ("666", "111"):
            f.write(json.dumps({"kind": "pk", "ans": "y", "chat": chat, "key": "ask-1"}) + "\n")
    assert [a["chat"] for a in g._new_presses()] == ["111"]
    page_guard.Guard(cfg())._new_presses()                          # started before the change: only looks
    G.in_force(cfg(), look=True)
    assert looks(new, t, 0, 25, gate.data) == []


def test_another_data_dir_is_not_a_way_around(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(G, "_tell", lambda c, text, buttons=None: "")
    t, asked = time.time(), []

    def c(d, ids=(111,), **actions):
        x = cfg(ids=ids, **actions)
        x["telegram"]["data_dir"] = str(tmp_path / d)
        return x

    def run(x, a, now=t):
        return G.confirm(x, "iban-ok", "T", [a], out=lambda s: None, now=now, ask=lambda q, text, b: asked.append(q["telegram"]) or "")
    assert run(c("a"), 1) is False
    assert run(c("b", confirm="off"), 2) is False and asked[-1]["data_dir"] == str(tmp_path / "a")
    assert run(c("b", ids=(666,)), 3) is False and asked[-1]["manager_chat_ids"] == ["111"]
    assert not (tmp_path / "b").exists()
    now, weak = G.in_force(c("b"), now=t)
    assert weak == ["data_dir"] and now["telegram"]["data_dir"] == str(tmp_path / "a")
    assert looks(c("b"), t, 0, 25) == []                                  # the folder was moved: 24 hours


def test_a_process_with_old_settings_writes_nothing_down(gate, monkeypatch):
    import time
    import yaml
    t = time.time()

    def write(c):
        with open(G.CONFIG, "w", encoding="utf-8") as f:
            yaml.safe_dump(c, f)
        return c
    old = write(cfg(ids=(111, 222)))
    G.in_force(old, now=t)
    new = write(cfg())
    assert G.in_force(new, now=t)[1] == []                                              # 222 is taken out
    for h in (0, 73, 200):
        assert G.in_force(old, now=t + h * H)[0]["telegram"]["manager_chat_ids"] == ["111"]
    assert not gate.told
    lost = write(cfg(ids=(333,)))
    for h in range(0, 23):
        assert looks(lost, t, h, h + 1) == ["managers"]
        G.in_force(new, now=t + h * H + 60)
    assert len(gate.told) == 4 and looks(lost, t, 23, 25) == [] and len(gate.told) == 5    # told, three reminders, in force
    with open(G.CONFIG, "w", encoding="utf-8") as f:
        f.write("a: [")                                                                 # half written
    assert G.in_force(cfg(ids=(444,)), now=t + 90 * H)[1] == ["managers"] and len(gate.told) == 5


def test_each_config_file_has_its_own_memory(gate, tmp_path, monkeypatch):
    gate(cfg())
    other = tmp_path / "other.yaml"
    other.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["x", "--config", str(other)])
    own = cfg(ids=(5,))
    own["telegram"]["data_dir"] = str(tmp_path / "second company")
    assert G._file() == os.path.realpath(other) and G.in_force(own, look=True)[1] == []
    assert G.in_force(cfg(ids=(5,)), look=True)[1] == ["managers"]                      # the same data folder: the same company
    assert G.confirm(cfg(confirm="off"), "iban-ok", "T", ["q"], data=gate.data, out=lambda x: None, ask=lambda *a: "") is False
    monkeypatch.setattr(sys, "argv", ["x"])
    assert G.in_force(cfg(ids=(5,)), look=True)[1] == ["managers"]


def test_a_path_written_into_the_file_does_not_move_the_folder(tmp_path):
    c = cfg()
    c["telegram"]["data_dir"] = "data"
    G.in_force(c)
    now, weak = G.in_force(dict(c, _path=str(tmp_path / "away" / "config" / "x")))
    assert weak == ["data_dir"] and G._data(now) == G._folder(c)[0]
    assert G.in_force(dict(c, _path=G.CONFIG))[1] == []                                 # what the scripts themselves put there


def test_a_second_file_that_turns_to_the_folder_of_the_company_asks_its_managers(gate, tmp_path, monkeypatch):
    gate(cfg())
    other = tmp_path / "other.yaml"
    monkeypatch.setattr(sys, "argv", ["x", "--config", str(other)])
    own = cfg(ids=(666,))
    own["telegram"]["data_dir"] = str(tmp_path / "second company")
    assert G.in_force(own)[1] == []
    t = time.time()
    for look in (True, False, True):
        now, weak = G.in_force(cfg(ids=(666,)), now=t, look=look)
        assert weak == ["managers"] and [str(x) for x in now["telegram"]["manager_chat_ids"]] == ["111"]
    looks(cfg(ids=(666,), confirm="off"), t, 0, 73)
    now, weak = G.in_force(cfg(ids=(666,), confirm="off"), now=t + 73 * 3600)
    assert weak and now["actions"]["confirm"] == "auto"                                 # «off» never comes by itself
    monkeypatch.setattr(sys, "argv", ["x"])
    assert [str(x) for x in G.in_force(cfg(), look=True)[0]["telegram"]["manager_chat_ids"]] == ["111"]


def test_a_broken_memory_is_not_an_empty_one(gate, monkeypatch):
    import core_guard
    gate(cfg())
    good = open(G.MEMORY, encoding="utf-8").read()
    for bad in ("{", "[]", '{"x": 1}', '{"x": {"now": {"mode": "auto", "managers": "666"}}}'):
        with open(G.MEMORY, "w", encoding="utf-8") as f:
            f.write(bad)
        assert gate(cfg(confirm="off"), args=(bad,)) is False and gate.asked[-1][2] == ["111"]      # the copy next to it
        for p in (G.MEMORY, G.MEMORY + ".bak"):
            with open(p, "w", encoding="utf-8") as f:
                f.write(bad)
        n = len(gate.asked)
        assert gate(cfg(confirm="off"), args=(bad,)) is False and len(gate.asked) == n and "cannot be read" in gate.said[-1]
        assert G.accept(cfg(confirm="off"), data=gate.data, out=gate.said.append) is False
        assert core_guard.has_channel(cfg(confirm="off"), gate.data) and not G.may_answer(page("L5"), "L5")
        assert open(G.MEMORY, encoding="utf-8").read() == bad and G.check(cfg(), gate.data)[0] is False
        for p in (G.MEMORY, G.MEMORY + ".bak"):
            with open(p, "w", encoding="utf-8") as f:
                f.write(good)


def test_a_memory_that_cannot_be_written_says_so(gate, tmp_path, monkeypatch):
    (tmp_path / "home").write_text("x", encoding="utf-8")
    monkeypatch.setattr(G, "MEMORY", str(tmp_path / "home" / "gate_settings.json"))
    assert gate(cfg()) is False and not gate.asked and "cannot be " in gate.said[-1]
    assert G.check(cfg(), gate.data)[0] is False


def test_a_record_of_an_older_release_gets_the_new_settings(gate):
    gate(cfg())
    d = json.load(open(G.MEMORY, encoding="utf-8"))
    for v in d.values():
        del v["now"]["tg"], v["now"]["page"]
    for p in (G.MEMORY, G.MEMORY + ".bak"):
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f)
    assert G.in_force(cfg(ids=(666,)), look=True)[1] == ["managers"]


def test_a_file_cannot_say_it_was_looked_at():
    import yaml
    assert type(yaml.safe_load("a: 1")) is dict and not isinstance(cfg(), G._InForce)


def test_signature_examples_of_wycheproof():
    with open(os.path.join(ROOT, "tests", "data", "wycheproof_p256_sha256.json"), encoding="utf-8") as f:
        d = json.load(f)
    n = 0
    for x, y, tests in d["groups"]:
        for tid, msg, sig, good in tests:
            assert P.ecdsa_ok((int(x, 16), int(y, 16)), bytes.fromhex(msg), bytes.fromhex(sig)) is good, tid
            n += 1
    assert n > 400


def test_mail_password_from_the_system_store(monkeypatch):
    import secret_store
    monkeypatch.delenv("FLOKTRON_MAIL_PASSWORD", raising=False)
    monkeypatch.setattr(secret_store, "get", lambda service: {"FLOKTRON_MAIL": "TEST-secret"}.get(service, ""))
    assert S._password({"keychain_service": "FLOKTRON_MAIL"}) == "TEST-secret"
    with pytest.raises(S.MailError) as e:
        S._password({"keychain_service": "OTHER"})
    assert "secret_store.py set OTHER" in str(e.value)
    with pytest.raises(S.MailError):
        S._password({})
    monkeypatch.setenv("FLOKTRON_MAIL_PASSWORD", "TEST-env")
    assert S._password({"keychain_service": "FLOKTRON_MAIL"}) == "TEST-env"


@pytest.mark.parametrize("headers, ok", [
    ({}, True),                                                       # a program, an old phone
    ({"Origin": "null", "Sec-Fetch-Site": "same-origin"}, True),      # our own form
    ({"Origin": "https://m.example.test"}, True),
    ({"Origin": "https://M.example.test", "Sec-Fetch-Site": "same-origin"}, True),
    ({"Origin": "https://m.example.test", "Host": "127.0.0.1:8765", "Sec-Fetch-Site": "same-origin"}, True),   # behind a tunnel
    ({"Origin": "https://evil.example"}, False),
    ({"Origin": "https://www.example.test", "Sec-Fetch-Site": "same-site"}, False),
    ({"Origin": "null", "Sec-Fetch-Site": "cross-site"}, False),
    ({"Origin": "https://m.example.test.evil.example"}, False)])
def test_a_post_from_another_site_is_refused(headers, ok):
    c = {"channels": {"web": {"public_url": "https://m.example.test"}}}
    assert W.own_post(c, dict({"Host": "m.example.test"}, **headers)) is ok
