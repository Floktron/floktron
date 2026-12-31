# -*- coding: utf-8 -*-
"""Move and backup (scripts/move.py): offline checks on FICTIONAL data only (TEST · FICTIONAL — Demo SIA).
No real company, no real mailbox; every password and token below is made up."""
import json
import os
import pathlib
import shutil
import sys
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import move  # noqa: E402

pyzipper = pytest.importorskip("pyzipper")

PW = "TEST-fictional-pass-1"
FAKE_TG = "123456789:" + "A" * 35                     # made-up Telegram token shape
CFG = f"""company: {{name: "TEST Demo SIA", language: en, timezone: Europe/Riga, country: LV}}
mail: {{provider: gmail, user: demo@example.com, password_env: FLOKTRON_MAIL_PASSWORD, manager_address: boss@example.com,
       app_password: abcd-efgh-ijkl-mnop}}
telegram: {{enabled: true, token_env: FLOKTRON_TG_TOKEN, keychain_service: FLOKTRON_TG_BOT, manager_chat_ids: [12345],
           note: "{FAKE_TG}"}}
calendar: {{enabled: true, url: "https://calendar.example/private.ics", url_env: FLOKTRON_CAL_URL}}
storage: {{root: "/Users/someone-old/Cloud/FLOKTRON"}}
rays: [{{id: L1, name: Sales, email: anna@example.com, phone: "+371 20000000"}}, {{id: L2, name: Stock}}]
snapshot: {{locked_words: ["TEST secret glue"]}}
move: {{backup: true, keep: 2, password_env: FLOKTRON_MOVE_PASSWORD}}
"""


def make_root(tmp, name="old"):
    r = tmp / name
    for d in ("prompts", "agents", "templates"):
        shutil.copytree(os.path.join(ROOT, d), r / d, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(ROOT, "CHANGELOG.md"), r / "CHANGELOG.md")
    (r / "config").mkdir()
    (r / "data" / "library").mkdir(parents=True)
    (r / "data" / "context").mkdir()
    (r / "data" / "audio").mkdir()
    (r / "data" / "replies").mkdir()
    return r


def fill(r):
    import openpyxl
    import safe_xlsx  # noqa: F401
    (r / "config" / "config.yaml").write_text(CFG, encoding="utf-8")
    (r / "config" / "bot_flow.yaml").write_text("start: hello  # TEST\n", encoding="utf-8")
    (r / "data" / "library" / "company.json").write_text(json.dumps({"name": "TEST Demo SIA", "reg_no": "40000000000"}),
                                                         encoding="utf-8")
    (r / "data" / "context" / "rules.md").write_text("TEST · FICTIONAL: answer customers in Latvian first.\n", encoding="utf-8")
    (r / "data" / ".env").write_text("FLOKTRON_MAIL_PASSWORD=fake\n", encoding="utf-8")
    (r / "data" / "notes.txt").write_text(f"bot {FAKE_TG}\n", encoding="utf-8")
    (r / "data" / "audio" / "pulse_2026-11-25.m4a").write_bytes(b"\x00TEST audio")
    (r / "data" / "replies" / "r1.json").write_text('{"from": "anna@example.com"}', encoding="utf-8")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Rays"
    ws.append(["ID", "Ray", "Responsible", "E-mail / messenger", "Active"])
    ws.append(["L1", "Sales", "Anna TEST", "anna@example.com", "Yes"])
    wb.create_sheet("Mail").append(["From", "Subject"])
    wb.save(r / "data" / "floktron_base.xlsx")
    with open(r / "prompts" / "50_invoices.md", "a", encoding="utf-8") as f:
        f.write("\nTEST company rule: invoices over 1000 EUR go to the director.\n")


@pytest.fixture
def old(tmp_path):
    r = make_root(tmp_path)
    fill(r)
    return r


def inner(path, pw=PW):
    with move.open_zip(path, pw) as z:                  # 0.53: the zip key comes from scrypt(password, salt)
        return {i.filename.split("/", 1)[1]: z.read(i) for i in z.infolist()}


def test_pack_has_no_secrets_and_lists_them(old, tmp_path):
    path, m = move.pack(str(old), str(tmp_path / "out"), password=PW)
    files = inner(path)
    blob = b"".join(files.values())
    for s in (b"abcd-efgh-ijkl-mnop", FAKE_TG.encode(), b"private.ics", b"FLOKTRON_MAIL_PASSWORD=fake"):
        assert s not in blob
    names = {s["name"] for s in m["secrets"]}
    assert {"FLOKTRON_MAIL_PASSWORD", "FLOKTRON_TG_TOKEN", "FLOKTRON_TG_BOT", "FLOKTRON_CAL_URL",
            "FLOKTRON_MOVE_PASSWORD"} <= names
    skipped = {s["path"] for s in m["skipped"]}
    assert {"data/.env", "data/notes.txt"} <= skipped
    for k in ("MOVE.md", "MANIFEST.json", "COMPANY_CONTEXT.md", "SECRETS_TO_ENTER.md", "SCHEDULE.md", "AGENTS.md",
              "config/config.yaml", "config/bot_flow.yaml", "data/floktron_base.xlsx", "data/library/company.json"):
        assert k in files, k
    assert b"answer customers in Latvian first" in files["COMPANY_CONTEXT.md"]
    assert b"backup" in files["SCHEDULE.md"]                       # move.backup: true adds the weekly job
    assert "custom/prompts/50_invoices.md" in files                 # the company's own change travels
    assert "custom/prompts/00_setup_wizard.md" not in files         # unchanged shipped files do not
    assert os.path.exists(path[:-4] + "_READ_ME.txt") and PW not in open(path[:-4] + "_READ_ME.txt").read()


def test_archive_needs_the_password(old, tmp_path):
    path, _ = move.pack(str(old), str(tmp_path / "out"), password=PW)
    with zipfile.ZipFile(path) as z:                                # AES: names visible, content not
        assert all(i.flag_bits & 0x1 for i in z.infolist())
    with pytest.raises(move.MoveError, match="password"):
        move.check(path, None, str(old))
    with pytest.raises(move.MoveError, match="wrong password"):
        move.check(path, "not-the-password-1", str(old))
    assert move.check(path, PW, str(old))["ok"]


def test_unpack_on_new_computer(old, tmp_path):
    path, m = move.pack(str(old), str(tmp_path / "out"), password=PW)
    new = make_root(tmp_path, "new")
    (new / "config" / "config.yaml").write_text("company: {name: before}\n", encoding="utf-8")
    (new / "data" / "old_here.txt").write_text("keep me", encoding="utf-8")
    r = move.unpack(path, PW, str(new))
    assert (new / "data" / "floktron_base.xlsx").exists()
    assert "TEST Demo SIA" in (new / "config" / "config.yaml").read_text(encoding="utf-8")
    aside = r["aside"]
    assert open(os.path.join(aside, "old_here.txt")).read() == "keep me"               # nothing deleted
    assert "before" in open(os.path.join(aside, "config.yaml")).read()
    after = open(r["after"], encoding="utf-8").read()
    assert "FLOKTRON_MAIL_PASSWORD" in after and "someone-old" in after and "off" in after.lower()
    live = (new / "prompts" / "50_invoices.md").read_text(encoding="utf-8")
    assert "TEST company rule" in live                                                   # same version → in place
    assert (new / "prompts" / "50_invoices.md.shipped").exists()
    assert r["restored"] == ["prompts/50_invoices.md"]
    assert (new / "data" / "move" / "last" / "COMPANY_CONTEXT.md").exists()


def test_other_version_never_overwrites_prompts(old, tmp_path):
    path, _ = move.pack(str(old), str(tmp_path / "out"), password=PW)
    new = make_root(tmp_path, "new")
    (new / "CHANGELOG.md").write_text("# Changelog\n\n## 9.9.9 — later\n", encoding="utf-8")
    r = move.unpack(path, PW, str(new))
    assert "TEST company rule" not in (new / "prompts" / "50_invoices.md").read_text(encoding="utf-8")
    assert (new / "data" / "move" / "restored_custom" / "prompts" / "50_invoices.md").exists()
    assert "compare" in open(r["after"], encoding="utf-8").read()


def test_handover_removes_people(old, tmp_path):
    import openpyxl
    path, m = move.pack(str(old), str(tmp_path / "out"), profile="handover", password=PW)
    files = inner(path)
    cfg = files["config/config.yaml"].decode()
    assert "anna@example.com" not in cfg and "boss@example.com" not in cfg and "20000000" not in cfg
    assert "12345" not in cfg
    import io
    wb = openpyxl.load_workbook(io.BytesIO(files["data/floktron_base.xlsx"]))
    assert "Mail" not in wb.sheetnames
    rows = list(wb["Rays"].iter_rows(values_only=True))
    assert rows[1][0] == "L1" and rows[1][2] is None and rows[1][3] is None
    assert not any(k.startswith("data/replies/") for k in files)
    assert path.endswith("_handover.zip")


def test_tampered_or_unsafe_archive_is_refused(old, tmp_path):
    path, _ = move.pack(str(old), str(tmp_path / "out"), password=None)            # test only: no password
    files = inner(path, "")
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        for k, v in files.items():
            z.writestr(f"{move.TOP}/{k}", v + b"x" if k == "data/library/company.json" else v)
    r = move.check(str(bad), None, str(old))
    assert not r["ok"] and "data/library/company.json" in r["bad"]
    with pytest.raises(move.MoveError, match="damaged"):
        move.unpack(str(bad), None, str(make_root(tmp_path, "n2")))
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr(f"{move.TOP}/MANIFEST.json", files["MANIFEST.json"])
        z.writestr(f"{move.TOP}/../../outside.txt", b"x")
    with pytest.raises(move.MoveError, match="unsafe path"):
        move.check(str(evil), None, str(old))


def test_backup_needs_a_password_and_keeps_the_last(old, tmp_path, monkeypatch):
    import datetime as dt
    monkeypatch.delenv("FLOKTRON_MOVE_PASSWORD", raising=False)
    with pytest.raises(move.MoveError, match="backup password not set"):
        move.backup(str(old))
    monkeypatch.setenv("FLOKTRON_MOVE_PASSWORD", PW)
    for d in range(3):
        move.backup(str(old), now=dt.datetime(2026, 11, 1 + d, 19, 30))
    out = old / "data" / "backups"                                   # storage.root does not exist here
    zips = sorted(f for f in os.listdir(out) if f.endswith(".zip"))
    assert len(zips) == 2 and "2026-11-03" in zips[-1]                # keep: 2
    path, m = move.pack(str(old), str(tmp_path / "o2"), password=PW)
    assert not any(f["path"].startswith("data/backups/") for f in m["files"])   # archives are never packed again


def test_no_media_and_short_password(old, tmp_path, monkeypatch):
    path, m = move.pack(str(old), str(tmp_path / "out"), password=PW, media=False)
    assert "data/audio/pulse_2026-11-25.m4a" in {s["path"] for s in m["skipped"]}
    monkeypatch.delenv("FLOKTRON_MOVE_PASSWORD", raising=False)
    monkeypatch.setattr(move.getpass, "getpass", lambda *_: "short")
    with pytest.raises(move.MoveError, match="too short"):
        move.ask_password()


def test_schedule_adds_backup_only_when_switched_on(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "scripts", "install"))
    import schedule as sch
    r = tmp_path / "r"
    (r / "config").mkdir(parents=True)
    (r / "config" / "config.yaml").write_text("move: {backup: false}\n", encoding="utf-8")
    assert "backup" not in sch.load(str(r))
    (r / "config" / "config.yaml").write_text("move: {backup: true}\n", encoding="utf-8")
    assert sch.load(str(r))["backup"] == "Sun 19:30"
    fixed, _ = sch.jobs(sch.load(str(r)))
    assert ("backup", [0], 19, 30) in fixed


def test_dashboard_shows_a_failed_backup(tmp_path):
    import datetime as dt
    import dashboard
    (tmp_path / "run.log").write_text("\n=== 2026-11-22 19:30 backup\n❌ backup password not set\n--- exit 2\n", encoding="utf-8")
    D = dashboard.collect({"company": {"language": "en"}}, data=str(tmp_path), now=dt.datetime(2026, 11, 25, 8, 0))
    p = [x for x in D["pulse"] if x["name"] == "Backup"]
    assert p and p[0]["st"] == "bad" and "MOVE" in p[0]["fix"]


def test_archive_key_is_scrypt_and_old_archives_still_open(old, tmp_path):
    """0.53: the zip is locked with scrypt(password, salt), not with the password itself; a pre-0.53 archive opens too."""
    path, _ = move.pack(str(old), str(tmp_path / "out"), password=PW)
    with pyzipper.AESZipFile(path) as z:
        assert z.comment.startswith(move.KDF_TAG) and b"salt=" in z.comment
        z.setpassword(PW.encode())
        with pytest.raises(RuntimeError):
            z.read(z.infolist()[0])                     # the bare password no longer opens it
    assert move.check(path, PW, str(old))
    with pytest.raises(move.MoveError, match="wrong password"):
        move.read_all(path, PW + "x")
    legacy = tmp_path / "legacy.zip"                    # as 0.52 and older wrote it
    with pyzipper.AESZipFile(str(legacy), "w", compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as z:
        z.setpassword(PW.encode())
        for k, v in move.read_all(path, PW).items():
            z.writestr(f"{move.TOP}/{k}", v)
    assert "MANIFEST.json" in move.read_all(str(legacy), PW)


def test_archive_cannot_replace_program_code(old, tmp_path):
    """0.64.1: a hand-made archive with a matching manifest must not write over scripts/ (or anything outside
    prompts/ and agents/), even when the version matches — before, unpack wrote any custom/<path> in place."""
    import hashlib
    path, _ = move.pack(str(old), str(tmp_path / "out"), password=None)            # test only: no password
    files = inner(path, "")
    m = json.loads(files["MANIFEST.json"])
    for evil_path in ("custom/scripts/run.py", "custom/prompts/x.py", "custom/README.md", "custom/templates/a.md"):
        payload = b"print('TEST evil')\n"
        mm = dict(m, files=m["files"] + [dict(path=evil_path, sha256=hashlib.sha256(payload).hexdigest(), size=len(payload))])
        bad = tmp_path / f"evil_{abs(hash(evil_path))}.zip"
        with zipfile.ZipFile(bad, "w") as z:
            for k, v in files.items():
                z.writestr(f"{move.TOP}/{k}", json.dumps(mm).encode() if k == "MANIFEST.json" else v)
            z.writestr(f"{move.TOP}/{evil_path}", payload)
        new = make_root(tmp_path, f"n_{abs(hash(evil_path))}")
        (new / "scripts").mkdir()
        (new / "scripts" / "run.py").write_text("# shipped\n", encoding="utf-8")
        with pytest.raises(move.MoveError, match="program files"):
            move.unpack(str(bad), None, str(new))
        assert (new / "scripts" / "run.py").read_text(encoding="utf-8") == "# shipped\n"


def test_custom_path_rule():
    ok = move.custom_path_ok
    assert ok("data/x.json") and ok("config/config.yaml")
    assert ok("custom/prompts/50_invoices.md") and ok("custom/agents/secretary/role.yaml")
    assert not ok("custom/scripts/run.py") and not ok("custom/prompts/evil.py") and not ok("custom/x.md")
    assert not ok("custom/prompts//x.md") and not ok("custom/templates/a.md")


# ---------------------------------------------------------------- 1.1.23: a handover brings nobody's access
ACCESS = ("passkeys.json", "channels_state.json", "page_guard.json", "team.json", "team.json.bak", "debuggers.json", "rights_journal.jsonl",
          "rights_guard.json", "rights_backups/team.json.1.json", "restore_points/2026-12-01_daily.zip", "worktime_people.json",
          "worktime_invites_used.json", "bot_state.json", "departments.json", "profiles.json")
TEAM_CFG = """channels:
  enabled: true
  web: {public_url: "https://tasks.fictional.example"}
  people:
    boss: {name: Old Boss TEST, channel: web, manager: true}
    site1: {name: Janis TEST, channel: web}
worktime: {enabled: true, people: {"777001": Janis TEST}, invites: {"wt-7f3a91c2": Anna TEST}, place_check: {requesters: ["777002"]}}
whatsapp_bridge: {numbers: {"+37120000002": site1}}
"""


def with_team(old, monkeypatch):
    cfg = CFG.replace("telegram: {enabled: true,", 'telegram: {enabled: true, data_dir: "../data", team_chat_ids: ["777003"], voice: {users: {"777004": L1}}, '
                      'departments: {items: [{id: mkt, name: Marketing, people: ["777005"], lead: "777006"}]},')
    (old / "config" / "config.yaml").write_text(cfg + TEAM_CFG, encoding="utf-8")
    monkeypatch.setenv("HOME", str(old.parent / "home"))
    import channels as C
    boss = C.people(C.load_cfg(str(old / "config" / "config.yaml")))["boss"]        # makes the page key, as the program does
    for f in ACCESS:
        p = old / "data" / f
        p.parent.mkdir(exist_ok=True)
        if f == "passkeys.json":
            p.write_text(json.dumps({"creds": {"boss": [{"id": "OLDBOSS", "x": "0x1", "y": "0x2"}]}}), encoding="utf-8")
        elif f != "channels_state.json":
            p.write_text("{}", encoding="utf-8")
    (old / "my_addons" / "friday_report").mkdir(parents=True)
    (old / "my_addons" / "friday_report" / "run.py").write_text("print('TEST')\n", encoding="utf-8")
    return boss


def no_old_access(new, boss):
    import channels as C
    import passkey as PK
    cfg = C.load_cfg(str(new / "config" / "config.yaml"))
    assert not C.people(cfg) and C.by_key(cfg, boss["key"]) is None
    assert not PK.Passkeys(cfg).enabled("boss")
    raw = (new / "config" / "config.yaml").read_text(encoding="utf-8")
    assert "Old Boss" not in raw and "77700" not in raw and "wt-7f3a91c2" not in raw and "+37120000002" not in raw
    assert "tasks.fictional.example" in raw and "Marketing" in raw                  # the company's settings stay
    assert not [f for f in ACCESS if (new / "data" / f).exists()]


def test_handover_brings_nobody_in(old, tmp_path, monkeypatch):
    boss = with_team(old, monkeypatch)
    path, m = move.pack(str(old), str(tmp_path / "out"), profile="handover", password=PW)
    assert not [f for f in ACCESS if "data/" + f in inner(path)]
    assert {"data/" + f for f in ACCESS} <= {s["path"] for s in m["skipped"]}        # named, not dropped in silence
    new = make_root(tmp_path, "new")
    r = move.unpack(path, PW, str(new))
    no_old_access(new, boss)
    after = open(r["after"], encoding="utf-8").read()
    assert "previous manager still holds" in after and "/revoke" in after and "friday_report" in after


def test_handover_archive_of_an_older_version_is_cleaned_too(old, tmp_path, monkeypatch):
    boss = with_team(old, monkeypatch)
    with monkeypatch.context() as mp:                                                # as it was packed before 1.1.23
        mp.setattr(move, "is_access", lambda rel: False)
        mp.setattr(move, "close_access", lambda cfg: [])
        path, _ = move.pack(str(old), str(tmp_path / "out"), profile="handover", password=PW)
    assert "data/passkeys.json" in inner(path) and "Old Boss" in inner(path)["config/config.yaml"].decode()
    new = make_root(tmp_path, "new")
    r = move.unpack(path, PW, str(new))
    no_old_access(new, boss)
    assert "data/passkeys.json" in open(r["after"], encoding="utf-8").read()


def test_own_move_keeps_the_sign_in(old, tmp_path, monkeypatch):
    boss = with_team(old, monkeypatch)
    path, m = move.pack(str(old), str(tmp_path / "out"), password=PW)
    new = make_root(tmp_path, "new")
    r = move.unpack(path, PW, str(new))
    import channels as C
    import passkey as PK
    cfg = C.load_cfg(str(new / "config" / "config.yaml"))
    assert C.by_key(cfg, boss["key"])["manager"] and PK.Passkeys(cfg).enabled("boss")
    after = open(r["after"], encoding="utf-8").read()
    assert "previous manager" not in after and "friday_report" in after
    assert not any("my_addons" in k for k in inner(path))                            # an archive still carries no programs


@pytest.mark.parametrize("profile", ["full", "handover"])
def test_config_with_number_keys_is_packed(old, tmp_path, profile):
    """1.1.35: YAML reads `123: Anna` as a number and `on:` as true; the archive was not made at all."""
    p = old / "config" / "config.yaml"
    p.write_text(CFG.replace("manager_chat_ids: [12345]", 'manager_chat_ids: [12345], users: {777001: "Anna TEST"}')
                 + '7: "TEST top"\non: "TEST switch"\nsites: {2026: {key_env: FLOKTRON_SITE_KEY}}\n', encoding="utf-8")
    path, m = move.pack(str(old), str(tmp_path / "out"), profile=profile, password=PW)
    assert {"FLOKTRON_MAIL_PASSWORD", "FLOKTRON_SITE_KEY"} <= {s["name"] for s in m["secrets"]}
    assert (b"Anna TEST" in inner(path)["config/config.yaml"]) == (profile == "full")
    new = make_root(tmp_path, "new")
    move.unpack(path, PW, root=str(new))
    assert (new / "config" / "config.yaml").exists()


# ---------------------------------------------------------------- 1.1.36: a copy kept elsewhere opens no door
SIGNIN = ("passkeys.json", "channels_state.json", "page_guard.json", "rights_backups/team.json.1.json",
          "restore_points/2026-12-01_daily.zip", "worktime_invites_used.json", "bot_state.json")


def test_copy_without_access(old, tmp_path, monkeypatch):
    boss = with_team(old, monkeypatch)
    (old / "data" / "sent_letters.jsonl").write_text(json.dumps({"text": "https://tasks.fictional.example/m?k=" + boss["key"], "to": "Janis TEST"}) + "\n", encoding="utf-8")
    p = pathlib.Path(os.path.expanduser("~")) / ".floktron" / "partners"         # Windows: USERPROFILE, not HOME
    p.mkdir(parents=True, exist_ok=True)
    (p / "partners.json").write_text(json.dumps({"links": [{"id": "a1", "in": "0" * 64, "out": "FAKE-partner-token-TEST-0000000000", "card": {"name": "TEST Partner"}}],
                                                 "invites": [{"h": "FAKE"}], "views": []}), encoding="utf-8")
    path, m = move.pack(str(old), str(tmp_path / "out"), password=PW, access=False)
    f = inner(path)
    assert path.endswith("_no_access.zip") and m["access"] is False and not [x for x in SIGNIN if "data/" + x in f]
    assert {"data/" + x for x in SIGNIN} <= {s["path"] for s in m["skipped"]}
    assert {"data/team.json", "data/worktime_people.json", "data/departments.json", "data/profiles.json", "data/replies/r1.json"} <= set(f)
    cfg = f["config/config.yaml"].decode()
    assert "Old Boss" in cfg and "wt-7f3a91c2" not in cfg
    for k, v in f.items():
        assert boss["key"].encode() not in v and boss["topic"].encode() not in v and b"FAKE-partner-token" not in v, k
    assert b"Janis TEST" in f["data/sent_letters.jsonl"] and b"TEST Partner" in f["bases/partners/partners.json"]
    full, _ = move.pack(str(old), str(tmp_path / "out2"), password=PW)               # without the flag nothing changes
    assert "data/passkeys.json" in inner(full) and boss["key"].encode() in inner(full)["data/sent_letters.jsonl"]


def test_copy_without_access_and_letters(old, tmp_path, monkeypatch):
    """A link inside a packed (base64) letter, and the code of an open partner invitation."""
    from email.message import EmailMessage
    boss = with_team(old, monkeypatch)
    d = old / "data" / "replies"
    d.mkdir(parents=True, exist_ok=True)
    for n, text in (("a", "https://tasks.fictional.example/m?k=" + boss["key"]), ("b", "TEST without a link")):
        m = EmailMessage()
        m.set_content(text, cte="base64")
        (d / f"{n}.eml").write_bytes(bytes(m))
    inv = old / "data" / "partner_mail" / "invites"
    inv.mkdir(parents=True, exist_ok=True)
    (inv / "p1.txt").write_text("FLK2-FAKE-TEST", encoding="utf-8")
    path, m = move.pack(str(old), str(tmp_path / "out"), password=PW, access=False)
    f = inner(path)
    assert "data/replies/a.eml" not in f and "data/replies/b.eml" in f and "data/partner_mail/invites/p1.txt" not in f
    assert {"data/replies/a.eml", "data/partner_mail/invites/p1.txt"} <= {x["path"] for x in m["skipped"]}


def test_unpacking_it_leaves_the_doors_of_this_computer_alone(old, tmp_path, monkeypatch):
    import channels as C
    import passkey as PK
    boss = with_team(old, monkeypatch)
    path, _ = move.pack(str(old), str(tmp_path / "out"), password=PW, access=False)
    now = json.loads((old / "data" / "passkeys.json").read_text(encoding="utf-8"))
    now["creds"]["boss"][0]["id"] = "NEWPHONE"
    (old / "data" / "passkeys.json").write_text(json.dumps(now), encoding="utf-8")
    r = move.unpack(path, PW, str(old))                                              # back on the same computer
    cfg = C.load_cfg(str(old / "config" / "config.yaml"))
    assert C.by_key(cfg, boss["key"])["manager"] and PK.Passkeys(cfg).enabled("boss")
    assert "NEWPHONE" in (old / "data" / "passkeys.json").read_text(encoding="utf-8")
    assert os.path.exists(os.path.join(r["aside"], "passkeys.json"))                 # kept aside as well
    assert "Let people in again" in open(r["after"], encoding="utf-8").read()
    new = make_root(tmp_path, "new")                                                 # and on an empty one nobody comes in by an old link
    move.unpack(path, PW, str(new))
    cfg = C.load_cfg(str(new / "config" / "config.yaml"))
    assert C.by_key(cfg, boss["key"]) is None and not PK.Passkeys(cfg).enabled("boss") and "boss" in C.people(cfg)


def test_unreadable_links_stop_the_copy_without_access(old, tmp_path, monkeypatch):
    with_team(old, monkeypatch)
    (old / "data" / "channels_state.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(move.MoveError):
        move.pack(str(old), str(tmp_path / "out"), password=PW, access=False)
