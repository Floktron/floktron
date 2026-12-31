# -*- coding: utf-8 -*-
"""A change of who confirms actions: the earlier managers are told at once and reminded, their «No» stops it at any
moment, without an answer it comes into force after 24 hours. TEST · FICTIONAL — no network."""
import json
import os
import sys
import time

import pytest
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import action_gate as G  # noqa: E402
import channels as C  # noqa: E402

H = 3600


class Box:
    """config.yaml on the disk, what the earlier managers were told, and a press in Telegram."""
    def __init__(self, tmp_path):
        self.dir, self.told, self.err, self.t, self.h = tmp_path, [], "", time.time(), None

    def write(self, *ids, **more):
        c = {"company": {"language": "en"}, "telegram": {"manager_chat_ids": list(ids), "data_dir": str(self.dir)}, **more}
        with open(G.CONFIG, "w", encoding="utf-8") as f:
            yaml.safe_dump(c, f)
        self.cfg = c

    def at(self, h, who="bot", off=False):
        """The bot looks all the time up to this hour (off — nothing ran in between)."""
        while not off and self.h is not None and h - self.h > 0.15:
            self.h += 0.15
            G.watch(now=self.t + self.h * H, who=who)
        self.h = h
        G.watch(now=self.t + h * H, who=who)
        return G.in_force(self.cfg, look=True)[0]["telegram"]["manager_chat_ids"]

    def press(self, ans, chat="111", aid=None, h=0):
        ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.t + h * H))
        with open(C.paths(self.cfg)["actions"], "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": ts, "chat": chat, "kind": "act", "key": aid or self.told[-1][2][0][1].split(":")[2], "ans": ans}) + "\n")


@pytest.fixture
def box(tmp_path, monkeypatch):
    b = Box(tmp_path)

    def tell(c, text, buttons=None):
        b.told.append((text, c["telegram"]["manager_chat_ids"], buttons))
        return b.err
    monkeypatch.setattr(G, "_tell", tell)
    b.write("111")
    G.in_force(b.cfg, now=b.t)                       # the gate has worked: 111 is in force
    return b


def test_told_at_once_reminded_and_in_force_after_24_hours(box):
    box.write("222")
    assert box.at(0) == ["111"] and len(box.told) == 1                    # no command was run
    assert box.told[0][1] == ["111"] and "in 24 hours" in box.told[0][0] and [b[0] for b in box.told[0][2]] == ["✅ Allow", "⛔ No"]
    seen = {}
    for m in range(1, 24 * 60, 7):
        assert box.at(m / 60) == ["111"]
        seen.setdefault(len(box.told), m / 60)
    assert len(box.told) == 4 and [round(seen[n]) for n in (2, 3, 4)] == [6, 12, 20]
    assert ["in 18 hours" in box.told[1][0], "in 12 hours" in box.told[2][0], "in 4 hours" in box.told[3][0]] == [True] * 3
    assert box.at(24.1) == ["222"] and len(box.told) == 5 and box.told[-1][1] == ["111"] and "are in force" in box.told[-1][0]
    assert box.at(30) == ["222"] and len(box.told) == 5


@pytest.mark.parametrize("h", [0, 7, 23.9])
def test_no_stops_it_at_any_moment(box, h):
    box.write("222")
    box.at(0)
    box.at(h)
    box.press("n", h=h)
    n = len(box.told)
    for later in (h, 24.1, 73, 100):
        assert box.at(later) == ["111"]
    assert len(box.told) == n                                             # answered: no more reminders
    box.write("111")
    box.at(101)
    box.write("222")                                                      # written again — asked again
    assert box.at(102) == ["111"] and len(box.told) == n + 1


def test_no_that_came_while_nothing_was_running_still_counts(box):
    box.write("222")
    box.at(0)
    box.press("n", h=3)
    assert box.at(200, off=True) == ["111"]                               # the computer was off for days


def test_yes_brings_exactly_this_change(box):
    box.write("222")
    box.at(0)
    box.press("y", h=1)
    box.write("333")                                                      # not what was allowed
    assert box.at(1) == ["111"]
    box.press("y", h=1)
    assert box.at(1.1) == ["333"] and G.in_force(box.cfg)[1] == []


def test_the_new_manager_cannot_answer_for_the_earlier_one(box):
    box.write("222")
    box.at(0)
    box.press("y", chat="222")
    assert box.at(1) == ["111"]
    aid = box.told[0][2][0][1].split(":")[2]
    assert G.asks_no(box.cfg, 111, aid) and not G.asks_no(box.cfg, 222, aid) and not G.asks_no(box.cfg, 111, "00000000")


def test_off_is_told_once_and_never_comes_by_itself(box):
    box.write("111", actions={"confirm": "off"})
    for h in (0, 6, 12, 20, 25, 80, 100):
        box.at(h)
    assert len(box.told) == 1 and "nothing changes" in box.told[0][0] and G.in_force(box.cfg, look=True)[1] == ["confirm"]


def test_nobody_could_be_told_the_wait_is_longer(box):
    box.write("222")
    box.err = "Telegram: down"
    for h in (0, 0.01, 0.2):
        assert box.at(h) == ["111"]
    assert len(box.told) == 2                                             # tried again, not more often than every 10 minutes
    assert box.at(25) == ["111"] and box.at(71.9) == ["111"]
    assert box.at(72.1) == ["222"]


def test_the_24_hours_start_with_the_first_message_that_went(box):
    box.write("222")
    box.err = "Telegram: down"
    box.at(0)
    box.err = ""
    assert box.at(10, off=True) == ["111"] and "in 24 hours" in box.told[-1][0]
    assert box.at(33) == ["111"] and box.at(34.1) == ["222"]


def test_nothing_comes_into_force_in_lockdown(box, monkeypatch):
    import lockdown
    on = [True]
    monkeypatch.setattr(lockdown, "active", lambda d: on[0])
    box.write("222")
    box.at(0)
    assert box.at(30) == ["111"]
    on[0] = False
    assert box.at(30.1) == ["111"] and box.at(53) == ["111"]              # the lockdown does not count: the managers get their day
    assert box.at(55) == ["222"]


def test_the_time_nobody_looked_does_not_count(box):
    box.write("222")
    box.at(0)
    assert box.at(10) == ["111"]
    assert box.at(40, off=True) == ["111"]                                # the computer was off for 30 hours
    n = len(box.told)
    assert box.at(53) == ["111"] and len(box.told) == n + 2               # reminders move on too
    assert box.at(54.5) == ["222"]


def test_looks_that_cannot_hear_a_no_do_not_count(box):
    box.write("222")
    box.at(0)
    for who in ("page", ""):                                              # the answer is a Telegram button: the bot is needed
        assert box.at(30, who=who) == ["111"]
        box.h = 0
    G.in_force(box.cfg, now=box.t + 200 * H)
    assert G.in_force(box.cfg, look=True)[1] == ["managers"]


def test_a_no_to_accept_that_is_not_run_again_stops_it(box):
    box.write("222")
    box.at(0)
    asked = []
    G.accept(box.cfg, ask=lambda c, text, b: asked.append(b) or "", out=lambda s: None, now=box.t + H)
    assert asked[0][1][1] == box.told[0][2][1][1]                         # one question, two messages
    box.press("n", aid=asked[0][1][1].split(":")[2], h=1)
    assert box.at(30) == ["111"]


def test_the_refused_accept_stops_the_change_too(box):
    box.write("222")
    box.at(0)
    asked = []

    def run(h):
        return G.accept(box.cfg, out=lambda s: None, ask=lambda c, text, b: asked.append(b) or "", now=box.t + h * H)
    assert run(1) is False
    box.press("n", aid=asked[0][1][1].split(":")[2], h=1)
    assert run(1.1) is False and box.at(30) == ["111"]


def test_a_new_installation_is_left_alone(box, monkeypatch):
    os.remove(G.MEMORY)
    os.remove(G.MEMORY + ".bak")
    for i in ("1", "2", "3"):
        box.write(i)
        G.watch()
    assert not box.told and not os.path.exists(G.MEMORY)
    monkeypatch.setattr(G, "_signers", lambda c, closed_too=False: {"L0": [1]})     # a manager's device is there: set up
    G.watch()
    assert os.path.exists(G.MEMORY)
    with open(G.CONFIG, "w", encoding="utf-8") as f:
        f.write("a: [")
    G.watch()                                                                       # half written: the next look


def test_every_way_is_tried_and_one_is_enough(tmp_path, monkeypatch):
    import page_guard
    import team_chat
    from mail import send as S
    went, letters = [], []
    monkeypatch.setattr(page_guard, "notify", lambda c, text, b=None: went.append((c["telegram"]["manager_chat_ids"], b)) or
                        ("Telegram: gone" if c["telegram"]["manager_chat_ids"] == ["111"] else ""))
    monkeypatch.setattr(team_chat, "_wpush", lambda c, pid, kind, wait=False, body=None, to=None: went.append((pid, body)) or [201])
    monkeypatch.setattr(C, "push", lambda c, u, word, text="": went.append(("ntfy", u["id"])) or "")

    class Sender:
        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send(self, msg):
            letters.append(msg)
    monkeypatch.setattr(S, "Sender", Sender)
    cfg = {"company": {"language": "en"}, "telegram": {"manager_chat_ids": ["111", "222"], "data_dir": str(tmp_path)}, "mail": {"user": "a@example.test"},
           "channels": {"enabled": True, "people": {"L0": {"name": "T", "manager": True, "email": "boss@example.test", "push": True},
                                                    "L5": {"name": "W", "email": "w@example.test", "push": True}}}}
    assert G._tell(cfg, "text", [("No", "fk:act:1:n")]) == ""
    assert (["111"], [("No", "fk:act:1:n")]) in went and any(x[0] == "L0" for x in went) and ("ntfy", "L0") in went
    assert not any("L5" in x for x in went) and [m["To"] for m in letters] == ["boss@example.test"]
    # a mail server and an ntfy server from the changed file say «sent»: that proves nothing; «_outbox» does not swallow the signal
    alone = dict(cfg, telegram=dict(cfg["telegram"], manager_chat_ids=["111"]), _outbox=str(tmp_path))
    seen = []
    monkeypatch.setattr(team_chat, "_wpush", lambda c, *a, **k: seen.append("_outbox" in c) or [])
    assert G._tell(alone, "text") == "Telegram: gone" and seen == [False] and len(letters) == 2
    only = dict(cfg, telegram=dict(cfg["telegram"], manager_chat_ids=["111"]), channels={}, mail={})
    assert G._tell(only, "text") == "Telegram: gone"


def test_the_earlier_manager_answers_on_the_page_after_a_restart_with_the_new_file(tmp_path, monkeypatch):
    from test_action_gate import _phone
    cfg, pk, u, sent, answer, CW = _phone(tmp_path, monkeypatch)
    monkeypatch.setattr(G, "_tell_mail", lambda c, t: False)
    t = time.time()
    G.in_force(cfg, now=t)
    ppl = {k: dict(v, manager=False) for k, v in cfg["channels"]["people"].items()}
    other = next(k for k in ppl if k != "manager")
    ppl[other]["manager"] = True
    bad = dict(cfg, channels=dict(cfg["channels"], people=ppl), telegram=dict(cfg["telegram"], manager_chat_ids=["666"]))
    G.in_force(bad, now=t)
    assert [b[0] for b in sent[-1][1]] == ["⛔ No"] and "your FLOKTRON page" in sent[-1][0]      # «Allow» only with Face ID
    me, new = dict(C.people(bad)["manager"], id="manager"), dict(C.people(bad)[other], id=other)
    assert not me["manager"] and new["manager"]
    aid = G.waiting(bad)[0][0]
    assert aid in CW.act_card(bad, me) and "666" in CW.act_card(bad, me) and aid not in CW.act_card(bad, new)
    assert CW.act_api(bad, pk, new, "opts", {"id": aid, "ans": "y"})[0] == 403
    G.in_force(bad, now=t + 60)
    C.record(bad, "act", aid, "y", "111", "manager")                                         # a line in the file is not «Allow»
    assert G.in_force(bad, now=t + 60)[1]
    u.update(manager=False)
    assert CW.act_api(bad, pk, me, "answer", answer(aid, "n"))[0] == 200
    assert CW.act_card(bad, me) == ""
    for m in range(0, 30 * 60, 9):
        assert G.in_force(bad, now=t + m * 60, who="page")[1]


def test_the_bot_takes_the_answer_of_an_earlier_manager(box, monkeypatch):
    from bot import telegram_bot as B
    box.write("222")
    box.at(0)
    aid = box.told[0][2][0][1].split(":")[2]
    b = B.Bot.__new__(B.Bot)
    done = []
    b.team, b.config_path, b.ttext = {"222"}, G.CONFIG, {"toast": "ok", "toast_n": "no"}
    b.later = lambda *a, **k: None
    b.close_task = lambda chat, msg, data, frm: done.append((chat, data)) or True

    def q(chat, data):
        return {"id": "1", "message": {"chat": {"id": chat}, "message_id": 5}, "data": data, "from": {"id": chat}}
    assert b.on_gate_button(q(111, f"fk:act:{aid}:n")) and done == [(111, f"fk:act:{aid}:n")]
    assert not b.on_gate_button(q(999, f"fk:act:{aid}:n")) and not b.on_gate_button(q(111, "fk:act:00000000:n")) and len(done) == 1


def test_another_bot_asks_again_and_the_wait_starts_anew(box, monkeypatch):
    """1.1.36: a «No» under the message of the earlier bot never arrives once another bot is in use."""
    bot = ["100"]
    monkeypatch.setattr(G, "_bot_id", lambda c: bot[0])
    box.write("222")
    box.at(0)
    box.at(20)
    n = len(box.told)
    bot[0] = "200"
    assert box.at(20.2) == ["111"] and len(box.told) == n + 1 and "in 24 hours" in box.told[-1][0]
    assert box.at(30) == ["111"]                                          # 24 hours after the first message are over
    n = len(box.told)
    for h in (30.2, 30.3, 30.4, 30.5):                                    # two programs with different tokens: no new questions, no new wait
        bot[0] = "100" if bot[0] == "200" else "200"
        box.at(h)
    assert len(box.told) == n
    bot[0] = ""                                                           # a program that does not know the token
    box.at(30.6)
    assert len(box.told) == n
    bot[0] = "200"
    assert box.at(43.9) == ["111"]
    box.press("n", h=43.9)
    assert box.at(60) == ["111"]


def test_another_bot_and_no_answer_still_ends(box, monkeypatch):
    bot = ["100"]
    monkeypatch.setattr(G, "_bot_id", lambda c: bot[0])
    box.write("222")
    box.at(0)
    bot[0] = "200"
    box.at(10)
    assert box.at(24.1) == ["111"]                                        # counted from the message of the new bot
    assert box.at(35) == ["222"]


def test_the_number_of_the_bot_is_not_its_secret(monkeypatch):
    monkeypatch.setenv("FLOKTRON_TG_TOKEN", "123456789:" + "FAKE" * 8 + "abc")
    assert G._bot_id({"telegram": {}}) == "123456789"
