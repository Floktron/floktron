# Add-ons — your own scripts next to FLOKTRON

Since 0.77.0 · `scripts/addons.py`, `scripts/addon_api.py` · example: `templates/addons/hello_report/`

This page is for the person who writes code for one company: its own programmer, or its AI assistant. It says where
your code lives, how it is started, what it may lean on — and where a change belongs in the project itself.

## Where the line is

| You want | Where it goes |
|---|---|
| A report, an export, a check that only this company needs | an add-on: `my_addons/<name>/` |
| A setting, a button of the desk, a person, a schedule | settings — level 1 ([CORE_GUARD.md](CORE_GUARD.md)) |
| A change in how FLOKTRON itself works (`scripts/`, `prompts/`, `agents/`, `templates/`) | a pull request to the project ([CONTRIBUTING.md](../CONTRIBUTING.md)) or support ([SUPPORT.md](SUPPORT.md)) — not an add-on, and not an edit in place: the core guard reports it and an update overwrites it |

`my_addons/` is not part of the release: an update does not touch it, git does not track it, the core guard does not
count it, and restore points keep a copy of it ([RESTORE_POINTS.md](RESTORE_POINTS.md)).

## An add-on is a folder with two files

    my_addons/friday_report/
        addon.yaml      the declaration
        run.py          the program

`addon.yaml`:

    name: friday_report            # the folder name: a-z, 0-9, _  (2–30 characters, starts with a letter)
    title: Orders on Friday
    author: Your name or company
    version: "1.0"
    what: Counts open orders and writes one line for the dashboard
    reads: ["base: Tasks"]         # what it reads
    writes: ["data/addons/friday_report"]
    network: []                    # hosts it talks to; empty = none
    mail: false                    # true = it sends mail — only through scripts/mail/send.py
    when: [morning]                # morning | evening — after that run of FLOKTRON
    timeout: 120                   # seconds, up to 600

Start from the example: copy `templates/addons/hello_report/` to `my_addons/hello_report/`.

## How it is switched on

    python3 scripts/addons.py                  # the list and the state of each add-on
    python3 scripts/addons.py show <name>      # the declaration in plain words
    python3 scripts/addons.py try <name>       # one trial run: FLOKTRON_DRY=1, nothing is switched on
    python3 scripts/addons.py on <name>        # only after a trial without an error; asks the manager
    python3 scripts/addons.py off <name>

`on` works only after `try` of exactly the same files ended without an error (0.99.33): a changed file needs a new
trial. Then it shows the declaration and asks the manager on the phone ([ACTION_GATE.md](ACTION_GATE.md)): the name, the
author, what it does, what it reads and writes, network and mail. After «Allow» the same command, run again,
switches the add-on on and saves a restore point first. With no Telegram set up there is nobody to ask — the command
acts at once and says so.

The «yes» is for exactly the files that were in the folder at that moment. When a file of the add-on is changed,
added or removed, the add-on stops running and the dashboard says «files changed — waits for a new «yes»». Every
folder counts, also `venv`, `node_modules` and `.git`; only `__pycache__` does not — the add-on is started so that Python
does not read it. A link to a folder outside the add-on is not accepted. `on`
written into `data/addons.json` by hand does not count.

## How it runs

- After the morning or the evening run, `scripts/run.py` calls `addons.py run <when>`. Each add-on that is on is
  started as its own process: `python -I run.py`, in its own folder, with its time limit.
- When `run.py` ends or its time is over, programs it started and left behind are stopped too (macOS, Linux; on
  Windows — when the time is over). Of what it prints, the last 64 KB are read.
- An error or a timeout is written to `data/run.log` and never stops the run of FLOKTRON or the other add-ons.
- Three failures in a row → the add-on is switched off and the dashboard says so. `on` starts the count anew.
- What the process gets from FLOKTRON — environment variables only:

| Variable | What |
|---|---|
| `FLOKTRON_SCRIPTS` | the folder of `addon_api.py` — put it on `sys.path` |
| `FLOKTRON_ROOT`, `FLOKTRON_DATA` | the FLOKTRON folder and the data folder |
| `FLOKTRON_ADDON`, `FLOKTRON_ADDON_OUT` | the name of the add-on and its own folder `data/addons/<name>/` |
| `FLOKTRON_DRY` | `1` in a trial run |

## What an add-on may lean on — `addon_api`

    import os, sys
    sys.path.insert(0, os.environ["FLOKTRON_SCRIPTS"])
    import addon_api as F

| Function | What |
|---|---|
| `F.sheet("Tasks")` | the rows of a sheet of the base as a list of dicts — read only; `book=` may also be `floktron_radar.xlsx` or `floktron_content.xlsx` |
| `F.setting("company.name")` | a few plain settings: `company.name`, `.language`, `.timezone`, `.country`; anything else → `None` |
| `F.dry()` | `True` in a trial run — compute and print, send nothing, change nothing outside your folder |
| `F.write("report.txt", text)` | a text file in `data/addons/<name>/` (a plain file name) |
| `F.card(title, lines, links)` | a card on the dashboard: up to 8 lines of text and up to 4 `https://` links |
| `F.out_dir()`, `F.name()` | your folder, your name |

These six keep their names and meaning between releases. Every other file in `scripts/` is the inside of the
program: it may change with any update, so an add-on that imports it may stop working after one.

There is no function that sends mail, changes the base or reads a password. Mail goes only through
`scripts/mail/send.py`, with its checks of recipients ([MAIL_GATE.md](MAIL_GATE.md)) — declare `mail: true`.

## The card on the dashboard

`F.card(...)` writes `data/addons/<name>/card.json`. The dashboard shows one block «🧩 Add-ons»: the state of each
add-on and, for an add-on that is on, the title, lines and links of its card. Text is shown as written — no HTML,
no script; a link is shown only when it is an ordinary `https://` address and opens in a new tab.

## Rules for the author

1. Read; write only into `data/addons/<name>/`. Do not write into the base, the journals, `config/` or `scripts/`.
2. Declare everything the code does: every sheet it reads, every host, mail. A declaration that leaves something
   out misleads the manager who answers «Allow».
3. Honour `F.dry()`.
4. No passwords or tokens in the folder. No downloads of code at run time.
5. Fictional data in examples and tests.
6. Print short lines: the output goes to `data/run.log`.

Would other companies need it too? Then it is not an add-on but a proposal to the project — see
[CONTRIBUTING.md](../CONTRIBUTING.md).

## Files

| File | What |
|---|---|
| `my_addons/<name>/` | your add-on — not in the release |
| `data/addons.json` | which add-ons are on, the fingerprint of their files at the «yes», the last run, failures in a row |
| `data/addons/<name>/` | what the add-on wrote; `card.json` — its card |
| `data/actions_gate.jsonl` | the manager's answers ([ACTION_GATE.md](ACTION_GATE.md)) |

## What it does not do

- The declaration is not a fence. An add-on is a Python program with the rights of your user account: technically it
  can read and write more than it declares, and use the network. FLOKTRON shows what is declared, who switched it on
  and that its files changed since — it does not check what the code does. Switch on only code you or your
  programmer wrote or read.
- `python -I` keeps the add-on from picking up modules by accident (environment variables of Python, the user's
  package folder). It is not a sandbox. A program written to hide can also outlive the stop above.
- FLOKTRON does not download, publish, review or recommend add-ons, and has no catalogue of them. An add-on from a
  third party is that party's program.
- An add-on does not become part of the core: support of FLOKTRON does not cover what an add-on did.

Tests: `tests/test_addons.py` (fictional data only, no network).
