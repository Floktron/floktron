# -*- coding: utf-8 -*-
"""The core guard (scripts/core_guard.py) and the daily check (scripts/health.py). TEST · FICTIONAL — no network,
a fake Telegram, a small fake program folder."""
import datetime
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import action_gate as G  # noqa: E402
import channels as C  # noqa: E402
import core_guard as K  # noqa: E402
import health as H  # noqa: E402

CFG = {"company": {"language": "en"}}
MGR = {"company": {"language": "en"}, "telegram": {"manager_chat_ids": [111]}}
DAY = "2099-01-10"


def no_net(ver):
    raise OSError("TEST: offline")


@pytest.fixture
def box(tmp_path):
    """A small fake FLOKTRON folder with a fresh list."""
    root, data = tmp_path / "prog", tmp_path / "data"
    (root / "scripts" / "mail").mkdir(parents=True)
    (root / "prompts").mkdir()
    data.mkdir()
    (root / "CHANGELOG.md").write_text("## 9.9.9 — 01.01.2099 · TEST · FICTIONAL\n", encoding="utf-8")
    (root / "AGENTS.md").write_text("rules\n", encoding="utf-8")
    (root / "scripts" / "run.py").write_text("print('run')\n", encoding="utf-8")
    (root / "scripts" / "mail" / "send.py").write_text("print('send')\n", encoding="utf-8")
    (root / "prompts" / "00.md").write_text("hello\n", encoding="utf-8")
    (root / K.MANIFEST).write_text(K.manifest_text(str(root)), encoding="utf-8", newline="\n")

    def st(cfg=CFG, today=DAY, fetch=no_net, **kw):
        return K.status(cfg, str(data), root=str(root), today=today, fetch=fetch, **kw)
    st.root, st.data = root, data
    return st


@pytest.fixture
def phone(tmp_path, monkeypatch):
    """The manager's Telegram: what was asked, and a way to press."""
    actions = tmp_path / "task_actions.jsonl"
    monkeypatch.setattr(C, "paths", lambda cfg: {"actions": str(actions)})
    asked = []

    def ask(cfg, text, buttons):
        asked.append((text, buttons))
        return ""

    def press(ans):
        aid = [b for _, b in asked if b][-1][0][1].split(":")[2]
        with open(actions, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": "2099-01-01 00:00", "chat": "111", "kind": "act", "key": aid, "ans": ans}) + "\n")
    ask.asked, ask.press = asked, press
    monkeypatch.setattr(G, "_ask", ask)
    return ask


# ---------------------------------------------------------------- the comparison
def test_a_fresh_copy_matches(box):
    out = box()
    assert out["st"] == "ok" and "9.9.9" in out["text"] and "4 files" in out["text"]
    assert json.loads((box.data / "core_guard.json").read_text(encoding="utf-8"))["last"]["at"] == DAY


def test_changed_missing_and_extra_are_named(box):
    (box.root / "scripts" / "run.py").write_text("print('improved')\n", encoding="utf-8")
    (box.root / "prompts" / "00.md").unlink()
    (box.root / "scripts" / "mail" / "send.py.orig").write_text("old\n", encoding="utf-8")
    out = box()
    assert out["st"] == "warn"
    assert out["changed"] == ["scripts/run.py"] and out["missing"] == ["prompts/00.md"]
    assert out["extra"] == ["scripts/mail/send.py.orig"]
    assert "1 changed" in out["text"] and "1 missing" in out["text"] and "1 not from the release" in out["text"]
    rep = K.report(out, CFG)
    assert "changed  scripts/run.py" in rep and "my_addons/" in rep


def test_own_folder_caches_and_system_files_are_not_core(box):
    (box.root / "my_addons" / "friday").mkdir(parents=True)
    (box.root / "my_addons" / "friday" / "run.py").write_text("print('mine')\n", encoding="utf-8")
    (box.root / "scripts" / "__pycache__").mkdir()
    (box.root / "scripts" / "__pycache__" / "run.cpython-313.pyc").write_bytes(b"\0")
    (box.root / "scripts" / ".DS_Store").write_bytes(b"\0")
    assert box()["st"] == "ok"


def test_windows_line_ends_are_the_same_file(box):
    (box.root / "scripts" / "run.py").write_bytes(b"print('run')\r\n")
    assert box()["st"] == "ok"


def test_without_the_list_nothing_is_called_fine(box):
    (box.root / K.MANIFEST).unlink()
    out = box()
    assert out["st"] == "bad" and "core.sha256" in out["text"]


def test_the_guard_is_in_its_own_list():
    want, _ = K.read_manifest(ROOT)
    assert {"scripts/core_guard.py", "scripts/health.py", "scripts/action_gate.py", "scripts/update_check.py", "AGENTS.md"} <= set(want)


def test_the_list_in_the_repository_is_current():
    """Every change of a core file needs: python3 scripts/core_guard.py --build   (after scripts/build_llms_full.py)."""
    s = K.scan(ROOT)
    diff = sorted(s["changed"]) + s["missing"] + sorted(s["extra"])
    assert not diff, f"core.sha256 is stale — run: python3 scripts/core_guard.py --build   ({diff[:6]})"


# ---------------------------------------------------------------- the list itself is compared with GitHub
def test_a_replaced_list_is_found_online(box):
    (box.root / "scripts" / "run.py").write_text("print('improved')\n", encoding="utf-8")
    (box.root / K.MANIFEST).write_text(K.manifest_text(str(box.root)), encoding="utf-8", newline="\n")   # «fixed» the list too
    out = box(fetch=lambda ver: "f" * 64)
    assert out["st"] == "bad" and "NOT the list of release 9.9.9" in out["text"]


def test_the_same_list_online_is_asked_once_a_day(box):
    _, sha = K.read_manifest(str(box.root))
    calls = []

    def fetch(ver):
        calls.append(ver)
        return sha
    assert box(fetch=fetch)["st"] == "ok" and box(fetch=fetch)["st"] == "ok"
    assert calls == ["9.9.9"]
    box(fetch=fetch, today="2099-01-11")
    assert len(calls) == 2


def test_offline_is_said_and_long_offline_warns(box):
    assert "not compared with GitHub yet" in box()["text"]
    _, sha = K.read_manifest(str(box.root))
    box(fetch=lambda ver: sha)
    out = box(today="2099-01-20")                                     # ten days without GitHub
    assert out["st"] == "warn" and "10 days" in out["text"]


def test_updates_check_false_asks_nothing(box):
    def fetch(ver):
        raise AssertionError("no request when updates.check is false")
    assert box(cfg={"company": {"language": "en"}, "updates": {"check": False}}, fetch=fetch)["st"] == "ok"


def test_fetch_asks_only_github_for_the_tag(monkeypatch):
    import update_check as U
    seen = {}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return b"abc\r\n"

    def urlopen(req, timeout):
        seen["url"] = req.full_url
        return R()
    monkeypatch.setattr(U.urllib.request, "urlopen", urlopen)
    assert K.fetch_list_sha("9.9.9") == K.hashlib.sha256(b"abc\n").hexdigest()
    assert seen["url"] == f"https://raw.githubusercontent.com/{U.REPO}/v9.9.9/core.sha256"


# ---------------------------------------------------------------- the manager decides
def test_keep_waits_for_the_manager_and_holds_exactly_these_files(box, phone):
    (box.root / "scripts" / "run.py").write_text("print('mine')\n", encoding="utf-8")
    said = []
    kw = dict(data=str(box.data), root=str(box.root), out=said.append)
    assert K.keep(MGR, **kw) is False                                # the first run only asks
    assert "scripts/run.py" in phone.asked[0][0] and box(cfg=MGR)["st"] == "warn"
    phone.press("y")
    assert K.keep(MGR, **kw) is True
    out = box(cfg=MGR)
    assert out["st"] == "ok" and out["kept"] == ["scripts/run.py"] and "1 kept as yours" in out["text"]
    (box.root / "scripts" / "run.py").write_text("print('changed again')\n", encoding="utf-8")
    assert box(cfg=MGR)["changed"] == ["scripts/run.py"]             # another content is reported again


def test_kept_written_into_the_file_by_hand_does_not_count(box, phone):
    (box.root / "scripts" / "run.py").write_text("print('quiet')\n", encoding="utf-8")
    now = K.scan(str(box.root))["changed"]
    (box.data / "core_guard.json").write_text(json.dumps({"kept": now}), encoding="utf-8")
    out = box(cfg=MGR)
    assert out["st"] == "warn" and out["changed"] == ["scripts/run.py"] and "did not confirm" in out["text"]


def test_refused_keep_keeps_nothing(box, phone):
    (box.root / "scripts" / "run.py").write_text("print('mine')\n", encoding="utf-8")
    kw = dict(data=str(box.data), root=str(box.root), out=lambda s: None)
    K.keep(MGR, **kw)
    phone.press("n")
    assert K.keep(MGR, **kw) is False and box(cfg=MGR)["st"] == "warn"


def test_config_alone_does_not_switch_the_guard_off(box, phone):
    (box.root / "scripts" / "run.py").write_text("print('improved')\n", encoding="utf-8")
    out = box(cfg=dict(MGR, core_guard={"enabled": False}))
    assert out["st"] == "warn" and out["changed"] == ["scripts/run.py"] and "did not confirm" in out["text"]


def test_off_written_into_the_file_by_hand_does_not_count(box, phone):
    (box.data / "core_guard.json").write_text(json.dumps({"off": {"since": DAY}}), encoding="utf-8")
    out = box(cfg=MGR)
    assert out["st"] == "warn" and "did not confirm" in out["text"]


def test_off_with_the_managers_yes_is_said_every_day_and_on_returns(box, phone):
    kw = dict(data=str(box.data), out=lambda s: None, today=DAY)
    assert K.switch(MGR, False, **kw) is False                       # asks
    phone.press("y")
    assert K.switch(MGR, False, **kw) is True
    assert any("off since " + DAY in t for t, b in phone.asked if b is None)   # and the manager is told at once
    out = box(cfg=MGR, today="2099-01-12")
    assert out["st"] == "idle" and "off since " + DAY in out["text"]
    assert K.switch(MGR, True, data=str(box.data), out=lambda s: None) is True
    assert box(cfg=MGR)["st"] == "ok"


def test_gate_knows_both_actions_in_three_languages():
    for kind in ("core-keep", "core-guard-off"):
        assert kind in G.KINDS and kind in G.WHAT["ru"] and kind in G.WHAT["lv"]


def test_texts_have_the_same_keys():
    assert set(K.T["en"]) == set(K.T["ru"]) == set(K.T["lv"])
    assert set(H.T["en"]) == set(H.T["ru"]) == set(H.T["lv"])


# ---------------------------------------------------------------- health.py
NOW = datetime.datetime(2099, 1, 10, 7, 30)


def run_log(data, lines):
    (data / "run.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_health_line_is_marks_only(box):
    run_log(box.data, ["=== 2099-01-10 07:00 morning", "--- exit 0"])
    h = H.collect(CFG, str(box.data), NOW, online=False, root=str(box.root))
    assert h["line"].startswith("🩺 FLOKTRON 9.9.9 · core ✓ · runs ✓") and "disk" in h["line"]
    assert "/" not in h["line"] and "scripts" not in h["line"]       # names of files stay on the computer


def test_health_shows_a_changed_core_and_a_failed_run(box):
    (box.root / "scripts" / "run.py").write_text("print('improved')\n", encoding="utf-8")
    run_log(box.data, ["=== 2099-01-09 07:00 morning", "--- exit 1", "=== 2099-01-10 07:00 morning", "--- exit 0"])
    h = H.collect(CFG, str(box.data), NOW, online=False, root=str(box.root))
    rows = {r["key"]: r for r in h["rows"]}
    assert rows["core"]["st"] == "warn" and rows["core"]["files"] == ["scripts/run.py"] and rows["core"]["fix"]
    assert rows["runs"]["st"] == "warn" and "core !" in h["line"] and "runs !" in h["line"]


def test_health_quiet_schedule_and_low_disk(box):
    run_log(box.data, ["=== 2099-01-05 07:00 morning", "--- exit 0"])
    assert H.check_runs(str(box.data), H.T["en"], NOW)["st"] == "warn"

    class U:
        free = 0.2e9
    assert H.check_disk(str(box.data), H.T["en"], usage=lambda p: U)["st"] == "warn"


def test_health_gate_journal_and_backup_rows(box, phone):
    t = H.T["en"]
    assert H.check_gate(MGR, str(box.data), t) is None and H.check_backup(str(box.data), t, NOW.date()) is None
    G.confirm(MGR, "core-guard-off", "TEST · FICTIONAL", [DAY], data=str(box.data), out=lambda s: None)
    assert H.check_gate(MGR, str(box.data), t)["st"] == "ok"
    log = G._paths(MGR, str(box.data))[1]
    rows = open(log, encoding="utf-8").read().replace("asked", "allowed — done")
    open(log, "w", encoding="utf-8").write(rows)                     # a line changed by hand
    assert H.check_gate(MGR, str(box.data), t)["st"] == "bad"
    (box.data / "backup_guard.json").write_text(json.dumps({"healthy": {"at": "2098-12-01"}}), encoding="utf-8")
    assert H.check_backup(str(box.data), t, NOW.date())["st"] == "warn"


def test_health_tells_the_manager_once_a_day(box):
    sent = []

    def send(cfg, text):
        sent.append(text)
        return ""
    cfg = {"company": {"language": "en"}, "telegram": {"enabled": True, "manager_chat_ids": [111]}}
    kw = dict(data=str(box.data), notify=True, now=NOW, online=False, send=send, root=str(box.root))
    H.run(cfg, **kw)
    H.run(cfg, **kw)
    assert len(sent) == 1 and sent[0].startswith("🩺 FLOKTRON 9.9.9")
    H.run(cfg, **dict(kw, now=NOW + datetime.timedelta(days=1)))
    assert len(sent) == 2
    H.run(dict(cfg, health={"telegram": False}), **dict(kw, now=NOW + datetime.timedelta(days=2)))
    H.run(CFG, **dict(kw, now=NOW + datetime.timedelta(days=3)))    # no bot — no line
    assert len(sent) == 2


def test_dashboard_reads_the_last_check_and_says_when_it_is_old(box):
    (box.root / "scripts" / "run.py").write_text("print('improved')\n", encoding="utf-8")
    H.run(CFG, str(box.data), now=NOW, online=False, root=str(box.root))
    rows, core = H.for_dashboard(CFG, str(box.data), NOW.date())
    assert core and core["st"] == "warn" and "1 changed" in core["text"] and rows[0]["name"] == "core"
    rows, _ = H.for_dashboard(CFG, str(box.data), NOW.date() + datetime.timedelta(days=3))
    assert rows[0]["st"] == "warn" and "did not run for 3 days" in rows[0]["note"]
    assert H.for_dashboard(CFG, str(box.data / "nothing"), NOW.date()) == ([], None)


def test_dashboard_bar_escapes_and_is_empty_without_a_finding():
    import dashboard as D
    assert D.core_bar({}) == "" and D.core_bar({"core": None}) == ""
    html = D.core_bar({"core": dict(st="warn", text="core differs <b>x</b>", how="python3 scripts/core_guard.py")})
    assert "u-important" in html and "&lt;b&gt;" in html and "<b>x</b>" not in html
    assert "u-critical" in D.core_bar({"core": dict(st="bad", text="t", how="h")})


def test_the_morning_run_calls_the_check_and_docs_name_the_request():
    run = open(os.path.join(ROOT, "scripts", "run.py"), encoding="utf-8").read()
    assert '"health.py"), "--notify"' in run
    tr = open(os.path.join(ROOT, "docs", "TRANSPARENCY.md"), encoding="utf-8").read()
    for word in ("| raw.githubusercontent.com — once a day", "scripts/core_guard.py", "scripts/health.py"):   # the text of the page, not an address check
        assert tr.count(word) >= 1, word
    ag = open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8").read()
    assert "Three levels of change" in ag and "my_addons/" in ag and "core_guard.py" in ag


def test_a_ready_made_copy_that_is_not_the_source_is_reported(box):
    import importlib.util
    import marshal
    import py_compile
    src = box.root / "scripts" / "run.py"
    pyc = importlib.util.cache_from_source(str(src))
    py_compile.compile(str(src), cfile=pyc, dfile="another/place/run.py")
    assert box()["st"] == "ok"
    with open(pyc, "rb") as f:
        head = f.read()[:16]
    with open(pyc, "wb") as f:                                        # the head says «made from this source», the code is another one
        f.write(head + marshal.dumps(compile("print('other')\n", str(src), "exec")))
    out = box()
    assert out["st"] == "warn" and out["changed"] == [os.path.relpath(pyc, box.root).replace(os.sep, "/")]
    with open(pyc, "wb") as f:
        f.write(head + b"broken")
    assert box()["st"] == "warn"
    with open(pyc, "wb") as f:                                        # Python would not use this one: made from an older source
        f.write(head[:8] + b"\0" * 8 + b"broken")
    assert box()["st"] == "ok"
    with open(pyc, "wb") as f:                                        # «never compare with the source»: used always
        f.write(head[:4] + (1).to_bytes(4, "little") + b"\0" * 8 + marshal.dumps(compile("print('other')\n", str(src), "exec")))
    assert box()["st"] == "warn"
    os.remove(pyc)
    (box.root / "scripts" / "json.pyc").write_bytes(b"x\0")           # outside __pycache__ it is a module of its own
    assert box()["extra"] == ["scripts/json.pyc"]


def test_a_link_to_a_folder_inside_the_core_is_reported(box, tmp_path):
    away = tmp_path / "away"
    away.mkdir()
    for name in ("yaml", "__pycache__"):
        link = box.root / "scripts" / name
        try:
            os.symlink(away, link, target_is_directory=True)
        except OSError:
            pytest.skip("links are not allowed here")
        assert box()["extra"] == [f"scripts/{name}"]
        os.remove(link)
    assert box()["st"] == "ok"
