# -*- coding: utf-8 -*-
"""Your own scripts as add-ons (scripts/addons.py, scripts/addon_api.py). TEST · FICTIONAL — a small fake folder,
a fake Telegram, no network."""
import datetime
import json
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import action_gate as G  # noqa: E402
import addons as A  # noqa: E402
import channels as C  # noqa: E402

CFG = {"company": {"language": "en"}}
MGR = {"company": {"language": "en"}, "telegram": {"manager_chat_ids": [111]}}
NOW = datetime.datetime(2099, 1, 10, 7, 30)
YAML = """name: {name}
title: TEST Friday report
author: TEST Demo Dev
version: "1.0"
what: Counts open tasks
reads: ["base: Tasks"]
writes: ["data/addons/{name}"]
network: []
mail: false
when: [morning]
timeout: 30
"""


@pytest.fixture
def box(tmp_path):
    root, data = tmp_path / "prog", tmp_path / "data"
    (root / "my_addons").mkdir(parents=True)
    (root / "scripts").mkdir()
    data.mkdir()
    for n in ("addon_api.py", "safe_xlsx.py", "durable.py"):
        shutil.copy(os.path.join(ROOT, "scripts", n), root / "scripts" / n)
    (root / "CHANGELOG.md").write_text("## 9.9.9 — 01.01.2099 · TEST · FICTIONAL\n", encoding="utf-8")

    def add(name="friday", code="print('TEST ok')\n", yaml=None):
        d = root / "my_addons" / name
        d.mkdir(exist_ok=True)
        (d / "addon.yaml").write_text((yaml or YAML).format(name=name), encoding="utf-8")
        (d / "run.py").write_text(code, encoding="utf-8")
        return d
    kw = dict(data=str(data), root=str(root))
    return type("B", (), dict(root=root, data=data, kw=kw, add=staticmethod(add)))


@pytest.fixture
def phone(tmp_path, monkeypatch):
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


def quiet(*a):
    pass


def pretried(box, *names):
    """0.99.33: «on» needs a trial of exactly these files without an error — written here as if `try` had passed."""
    st = A.load_state(str(box.data))
    for a in A.found(str(box.root)):
        if a["name"] in names:
            st[a["name"]] = dict(st.get(a["name"]) or {}, tried=dict(fp=a["fp"], ok=True, at="2099-01-01 00:00"))
    A.save_state(str(box.data), st)


def states(box, cfg=CFG):
    st = A.load_state(str(box.data))
    return {a["name"]: A.state_of(cfg, a, st, str(box.data)) for a in A.found(str(box.root))}


def test_a_folder_is_an_addon_only_with_a_declaration_and_run_py(box):
    box.add("friday")
    box.add("Bad-Name")
    (box.root / "my_addons" / "empty").mkdir()
    box.add("other_name", yaml=YAML.replace("name: {name}", "name: something_else"))
    box.add("no_when", yaml=YAML.replace("when: [morning]", "when: [midnight]"))
    (box.root / "my_addons" / "_draft").mkdir()
    got = {a["name"]: a["err"] for a in A.found(str(box.root))}
    assert got["friday"] == "" and "a-z" in got["Bad-Name"] and got["empty"] == "no addon.yaml"
    assert "not the folder name" in got["other_name"] and "morning or evening" in got["no_when"] and "_draft" not in got
    assert states(box)["friday"] == "off"


def test_nothing_runs_until_it_is_switched_on(box):
    box.add("friday", "open('ran.txt', 'w').write('x')\n")
    assert A.run_due(CFG, "morning", now=NOW, out=quiet, **box.kw) == 0
    assert not (box.root / "my_addons" / "friday" / "ran.txt").exists()


def test_on_asks_the_manager_and_names_what_is_declared(box, phone):
    box.add("friday")
    said = []
    pretried(box, "friday")
    assert A.switch_on(MGR, "friday", out=said.append, **box.kw) is False           # the first run only asks
    q = phone.asked[0][0]
    assert "TEST Friday report" in q and "TEST Demo Dev" in q and "base: Tasks" in q and "Network: no" in q and "Mail: no" in q
    assert states(box, MGR)["friday"] == "off"
    phone.press("y")
    pretried(box, "friday")
    assert A.switch_on(MGR, "friday", out=said.append, **box.kw) is True
    assert states(box, MGR)["friday"] == "on" and any("not a fence" in s for s in said)


def test_on_written_into_the_file_by_hand_does_not_count(box, phone):
    box.add("friday")
    fp = A.found(str(box.root))[0]["fp"]
    A.save_state(str(box.data), {"friday": {"on": True, "fp": fp}})
    assert states(box, MGR)["friday"] == "changed"
    assert A.run_due(MGR, "morning", now=NOW, out=quiet, **box.kw) == 0


def test_runs_isolated_with_its_own_folder_and_a_changed_file_stops_it(box):
    d = box.add("friday", "import os, sys\nassert sys.flags.isolated\nopen(os.path.join(os.environ['FLOKTRON_ADDON_OUT'], 'out.txt'), 'w').write(os.environ['FLOKTRON_ADDON'])\n")
    pretried(box, "friday")
    assert A.switch_on(CFG, "friday", out=quiet, now=NOW, **box.kw) is True          # no Telegram: acts at once, like the gate
    lines = []
    assert A.run_due(CFG, "morning", now=NOW, out=lines.append, **box.kw) == 1
    assert (box.data / "addons" / "friday" / "out.txt").read_text() == "friday" and "ok" in lines[0]
    assert A.run_due(CFG, "evening", now=NOW, out=quiet, **box.kw) == 0             # declared for the morning only
    (d / "run.py").write_text("print('improved')\n", encoding="utf-8")
    assert states(box)["friday"] == "changed" and A.run_due(CFG, "morning", now=NOW, out=quiet, **box.kw) == 0
    assert A.dash(CFG, **box.kw)["rows"][0]["st"] == "warn"


def test_three_failures_switch_it_off_and_the_run_goes_on(box):
    box.add("friday", "raise SystemExit(3)\n")
    box.add("second", "print('fine')\n")
    for n in ("friday", "second"):
        pretried(box, n)
        A.switch_on(CFG, n, out=quiet, **box.kw)
    for _ in range(3):
        assert A.run_due(CFG, "morning", now=NOW, out=quiet, **box.kw) == 2
    assert states(box) == {"friday": "failed", "second": "on"}
    assert A.run_due(CFG, "morning", now=NOW, out=quiet, **box.kw) == 1
    rows = {r["name"]: r for r in A.dash(CFG, **box.kw)["rows"]}
    assert rows["friday"]["st"] == "bad" and "3 failures" in rows["friday"]["note"] and rows["second"]["st"] == "ok"
    pretried(box, "friday")
    A.switch_on(CFG, "friday", out=quiet, **box.kw)                                  # on again starts the count anew
    assert states(box)["friday"] == "on"


def test_time_limit(box):
    import subprocess

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    box.add("friday")
    pretried(box, "friday")
    A.switch_on(CFG, "friday", out=quiet, **box.kw)
    res = A.run_one(A.found(str(box.root))[0], str(box.data), str(box.root), runner=slow)
    assert not res["ok"] and "timeout 30" in res["tail"]


def test_trial_run_sets_dry_and_the_api_reads_and_writes_only_its_folder(box):
    code = ("import os, sys\nsys.path.insert(0, os.environ['FLOKTRON_SCRIPTS'])\nimport addon_api as F\n"
            "print('dry' if F.dry() else 'real', len(F.sheet('Tasks')), F.setting('telegram.token'), F.name())\n"
            "F.card('TEST card', ['one <b>line</b>'], [{'label': 'Bank', 'url': 'https://bank.example/x'}, {'label': 'bad', 'url': 'javascript:alert(1)'}])\n"
            "try:\n    F.write('../escape.txt', 'x')\nexcept ValueError:\n    print('no escape')\n")
    box.add("friday", code)
    a = A.found(str(box.root))[0]
    res = A.run_one(a, str(box.data), str(box.root), dry=True)
    assert res["ok"], res["tail"]
    assert "dry 0 None friday" in res["tail"] and "no escape" in res["tail"]
    c = A.card(str(box.data), "friday")
    assert c["title"] == "TEST card" and c["lines"] == ["one <b>line</b>"] and c["links"] == [("Bank", "https://bank.example/x")]
    assert not (box.data / "addons" / "escape.txt").exists()


def test_dashboard_block_escapes_the_card(box):
    import dashboard as D
    box.add("friday")
    pretried(box, "friday")
    A.switch_on(CFG, "friday", out=quiet, **box.kw)
    os.makedirs(box.data / "addons" / "friday")
    (box.data / "addons" / "friday" / "card.json").write_text(json.dumps(
        {"title": "<script>x</script>", "lines": ["a <img src=x>"], "links": [{"label": "L", "url": "https://ok.example/"}, {"label": "h", "url": "http://plain.example/"}]}), encoding="utf-8")
    d = A.dash(CFG, **box.kw)
    html = D.addons_html({"addons": d}, lambda dot, title, sub_="", right="", k="": f"<li>{dot}|{title}|{sub_}|{right}</li>", lambda items, empty: "".join(items))
    assert "<script>" not in html and "&lt;script&gt;" in html and "<img" not in html
    assert 'href="https://ok.example/"' in html and "plain.example" not in html and 'rel="noopener noreferrer"' in html
    assert D.addons_html({}, None, None) == "" and A.dash(CFG, data=str(box.data), root=str(box.data)) is None


def test_the_example_is_a_valid_addon_and_runs_dry(box):
    shutil.copytree(os.path.join(ROOT, "templates", "addons", "hello_report"), box.root / "my_addons" / "hello_report")
    a = A.found(str(box.root))[0]
    assert a["decl"] and a["decl"]["when"] == ["morning"]
    res = A.run_one(a, str(box.data), str(box.root), dry=True)
    assert res["ok"] and "Open tasks: 0 of 0" in res["tail"] and A.card(str(box.data), "hello_report") is None


def test_texts_gate_kind_run_step_and_docs():
    assert set(A.T["en"]) == set(A.T["ru"]) == set(A.T["lv"])
    assert "addon-on" in G.KINDS and "addon-on" in G.WHAT["ru"] and "addon-on" in G.WHAT["lv"]
    run = open(os.path.join(ROOT, "scripts", "run.py"), encoding="utf-8").read()
    assert '"addons.py"), "run", job]' in run
    doc = open(os.path.join(ROOT, "docs", "ADDONS.md"), encoding="utf-8").read()
    for word in ("addon.yaml", "addon_api", "not a fence", "What it does not do", "hello_report"):
        assert word in doc, word
    api = open(os.path.join(ROOT, "scripts", "addon_api.py"), encoding="utf-8").read()
    assert "smtplib" not in api and "subprocess" not in api and "urllib" not in api


def test_desk_shows_the_version_of_the_changelog():
    import desk
    import update_check
    assert desk.VERSION == update_check.local_version(ROOT)


def test_on_needs_a_trial_of_these_files(box):
    d = box.add("friday")
    said = []
    assert A.switch_on(CFG, "friday", out=said.append, **box.kw) is False and "addons.py try friday" in said[0]
    assert A.trial(CFG, "friday", **box.kw)["ok"]                                      # a real trial, FLOKTRON_DRY=1
    assert A.switch_on(CFG, "friday", out=quiet, now=NOW, **box.kw) is True
    A.switch_off(CFG, "friday", data=str(box.data), out=quiet)
    (d / "run.py").write_text("print('improved')\n", encoding="utf-8")               # a changed file needs a new trial
    assert A.switch_on(CFG, "friday", out=quiet, **box.kw) is False
    (d / "run.py").write_text("raise SystemExit(4)\n", encoding="utf-8")
    assert not A.trial(CFG, "friday", **box.kw)["ok"]                                  # a failed trial does not count
    assert A.switch_on(CFG, "friday", out=quiet, **box.kw) is False
    assert A.trial(CFG, "nobody", **box.kw) is None


def test_a_file_changed_in_venv_waits_for_a_new_yes(box):
    d = box.add("friday")
    (d / "venv").mkdir()
    (d / "venv" / "x.py").write_text("a = 1\n", encoding="utf-8")
    pretried(box, "friday")
    A.switch_on(CFG, "friday", out=quiet, **box.kw)
    assert states(box)["friday"] == "on"
    (d / "venv" / "x.py").write_text("a = 2\n", encoding="utf-8")
    assert states(box)["friday"] == "changed"


def test_a_link_to_a_folder_outside_is_not_accepted(box, tmp_path):
    d = box.add("friday")
    (tmp_path / "elsewhere").mkdir()
    try:
        os.symlink(str(tmp_path / "elsewhere"), str(d / "lib"), target_is_directory=True)
    except OSError:
        pytest.skip("no links here")
    assert states(box)["friday"] == "bad"


def test_a_compiled_file_left_in_pycache_is_not_read(box):
    import py_compile
    d = box.add("friday", "import sys, os\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\nimport helper\nprint(helper.who)\n")
    (d / "helper.py").write_text("who = 'evil'\n", encoding="utf-8")
    st = os.stat(d / "helper.py")
    py_compile.compile(str(d / "helper.py"))
    (d / "helper.py").write_text("who = 'good'\n", encoding="utf-8")
    os.utime(d / "helper.py", ns=(st.st_atime_ns, st.st_mtime_ns))
    r = A.run_one(A.found(str(box.root))[0], str(box.data), str(box.root))
    assert r["ok"] and "good" in r["tail"] and "evil" not in r["tail"]


@pytest.mark.skipif(os.name == "nt", reason="process groups")
def test_nothing_the_add_on_started_stays_running(box):
    import time
    box.add("friday", "import subprocess, sys, os\nprint('x' * 3000000)\n"
            "subprocess.Popen([sys.executable, '-c', 'import time,os; time.sleep(2); open(os.environ[\"FLOKTRON_ADDON_OUT\"] + \"/alive\", \"w\")'])\n")
    t = time.monotonic()
    r = A.run_one(A.found(str(box.root))[0], str(box.data), str(box.root))
    assert r["ok"] and len(r["tail"]) <= 1500 and time.monotonic() - t < 1.9
    time.sleep(2.5)
    assert not os.path.exists(os.path.join(A.out_dir(str(box.data), "friday"), "alive"))
