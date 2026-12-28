# Three levels of change, the core guard and the daily check

Since 0.75.0 · `scripts/core_guard.py`, `scripts/health.py` · settings: `config.yaml → core_guard`, `health`

FLOKTRON runs on your computer and the code is yours to read and to change — the licence allows it. In practice a
company, or its own AI assistant, is asked to «improve» something, changes a file of the program, and a chain of the
morning run stops working days later, with nobody knowing why. This page says where a change belongs, and how the
program compares its own files with the release and tells the manager when they differ.

## Three levels of change

| Level | What | Who changes it | Where |
|---|---|---|---|
| **1. Settings** | addresses, people, schedule, buttons and groups of the desk, what is switched on | the manager, alone or with the AI assistant | `config/config.yaml`, the desk, the bot |
| **2. Your own scripts** | a report of your own, an export, a check that only your company needs | you, your assistant, your programmer | the folder `my_addons/` in the FLOKTRON folder — never inside `scripts/` |
| **3. The core** | `scripts/`, `prompts/`, `agents/`, `templates/`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `SECURITY.md`, the `requirements` files | an update of FLOKTRON ([UPDATES.md](UPDATES.md)) | a change you need here → a proposal to the project ([CONTRIBUTING.md](../CONTRIBUTING.md)) or support ([SUPPORT.md](SUPPORT.md)) |

`my_addons/` is not part of the release: an update does not touch it, git does not track it, and the guard does not
count it as the core. Since 0.77 a script there can be an add-on: declared in `addon.yaml`, switched on by the manager, started after the
morning or evening run — [ADDONS.md](ADDONS.md). Nothing from this folder runs until the manager switched it on.

## What the core guard does

`core.sha256` in the root of the repository is part of every release: one line per core file with its SHA-256
fingerprint. The guard reads the core files on your computer, computes the same fingerprints and compares:

| Word | Meaning |
|---|---|
| changed | a file of the release with other content |
| missing | a file of the release that is not here |
| not from the release | a file in a core folder that the release does not have (a copy `*.orig`, a script put into `scripts/`) |

    python3 scripts/core_guard.py            # the report; exit 1 when something differs
    python3 scripts/core_guard.py --json

It runs once a day inside the daily check (below). The dashboard shows one line on top when the core differs, and a
row in «🩺 Systems» always. The guard only reads: it changes no file of the program and restores nothing.

Python keeps ready-made copies of the modules in `scripts/__pycache__`. A copy this Python would run and that is not
what the source compiles to is reported as «changed»: delete the folder `scripts/__pycache__`, Python makes a new one.
Copies made by another version of Python on the same computer are not read.

### Back to the release

- With git: `git status` shows the same files; `git checkout -- <file>` returns one file to the release;
  a file «not from the release» you move out yourself (to `my_addons/` if it is yours).
- Without git (a ZIP copy): download the same release again and replace the file.
- An update ([UPDATES.md](UPDATES.md)) brings every core file to the new release.

Make a copy of your own change first if you still need it.

Settings and your own scripts have their own way back: [RESTORE_POINTS.md](RESTORE_POINTS.md), «⚙ → ↩ As it was» on
the desk (0.76). The line about the core on top of the desk opens that window: «Show the files» and «These changes
are mine».

### «These changes are mine»

    python3 scripts/core_guard.py --keep

asks the manager on the phone ([ACTION_GATE.md](ACTION_GATE.md)): «keep N changed core file(s) as they are», with
the names. After «Allow» the same command, run again, records exactly these files with exactly this content; the
guard then stays quiet about them and says «N kept as yours». A kept file that changes again is reported again.
An update can overwrite a kept file — keep your own copy.

## How the guard itself is checked

| What could happen | What the program does |
|---|---|
| A core file is changed and `core.sha256` is rewritten to match | Once a day the fingerprint of `core.sha256` here is compared with the same file of your release on GitHub (`raw.githubusercontent.com/floktron/floktron/v<version>/core.sha256`). Different → «the list here is NOT the list of release …». No connection → «not compared with GitHub for N days» is shown, not hidden |
| `core_guard.py` itself is changed | It is in the list: a changed guard is a changed core file. A guard that does not answer is shown as «core guard did not answer» |
| The guard is switched off in `config.yaml` | `core_guard: {enabled: false}` alone changes nothing: the guard goes on and says that the manager did not confirm it |
| The guard is switched off for real | `python3 scripts/core_guard.py --off` asks the manager on the phone; after «Allow» the manager gets a message, and the dashboard says «the core guard is off since …» every day. `--on` switches it back on, without a question |
| «Kept» or «off» is written straight into `data/core_guard.json` | Counts only together with the manager's «Allow» for exactly this action in `data/actions_gate.jsonl` (a journal with a chain of fingerprints) |
| The daily check stops running | The dashboard says «the daily check did not run for N days»; with the bot on, the morning line on the manager's phone stops coming |

With no Telegram set up there is nobody to ask: `--keep` and `--off` then act at once and say so
([ACTION_GATE.md](ACTION_GATE.md), `actions.confirm`).

## The daily check — `scripts/health.py`

The morning run (`scripts/run.py morning`) calls it once a day; a finding never fails the run.

| Row | What is looked at |
|---|---|
| core | the core guard above |
| runs | `data/run.log`: when the last run was, how many ended with an error in three days, no run for 48 hours |
| actions | `data/actions_gate.jsonl`: is the chain of the journal whole (only when the journal exists) |
| disk | free space where the data lives (a warning under 1 GB) |
| backup | when the last backup check passed (only when you use `scripts/backup_guard.py`) |

The result is written to `data/health.json`; the dashboard shows it in «🩺 Systems». With the Telegram bot on, the
manager gets one line in the morning:

    🩺 FLOKTRON 0.99.51 · core ✓ · runs ✓ · actions ✓ · disk ✓ · next 08.12 07:40

**No line by the time it names — something is wrong:** the computer slept or was off, or macOS stopped the background
run. Silence is not «all fine» (0.99.51). The «runs» row also reads `data/launchd.log`: macOS refusing a background run
(«Operation not permitted») is a warning, not silence.

`✓` fine · `!` look at the dashboard · `‼` a finding of the guard or of the journal · `–` not in use. The line
carries marks only — no file names, no company data. It is on the phone, outside the computer the check ran on.

    python3 scripts/health.py              # print the check
    python3 scripts/health.py --notify     # also the one line to the manager (once a day)

## Settings

    core_guard:
      enabled: true      # false needs the manager's «yes»: python3 scripts/core_guard.py --off
    health:
      telegram: true     # false = no morning line; the dashboard still shows the check

`updates.check: false` also switches off the daily comparison of the list with GitHub.

## Files

| File | What |
|---|---|
| `core.sha256` | part of the release: SHA-256 of every core file |
| `data/core_guard.json` | the last result, the files kept as yours, «off since», when the list was last compared with GitHub |
| `data/health.json` | the last daily check: rows, the line, the day the manager was told |

Only technical facts: file names of the program, fingerprints, dates, counts. Nothing is sent to the FLOKTRON project. The one
network request is the download of the public file `core.sha256` from GitHub ([TRANSPARENCY.md](TRANSPARENCY.md)).

## What it does not do

- It does not lock files and does not make a change impossible. Everything here lives in a folder on your computer:
  whoever has the rights of your user account there — you, or a program you gave full access — can change any file in
  it, the guard and its records too. This concerns your own copy on your own computer only; other companies' copies
  and the release on GitHub are not reachable from it.
- It does not undo a change by itself and does not say whether a change is good or bad — only that the file is not
  the file of the release.
- It does not look at `config/`, `data/`, `docs/`, `tests/` or `my_addons/`.
- It does not check your own scripts in `my_addons/` (their own fingerprint is kept by `scripts/addons.py`, [ADDONS.md](ADDONS.md)).
- The daily comparison with GitHub covers the list, not each file on GitHub; `python3 scripts/update_check.py --verify`
  ([UPDATES.md](UPDATES.md)) checks a git copy against the signed release commit.

## For maintainers and contributors

Any change of a core file changes its fingerprint. Before a commit:

    python3 scripts/build_llms_full.py && python3 scripts/core_guard.py --build

`tests/test_core_guard.py` fails while `core.sha256` is stale. Tests: fictional data only, no network.

## The guard of the rights files (0.91)

`scripts/rights_guard.py` · always on · nothing to set up

Two small files say who belongs to the company and what each person may do: `data/team.json` (the people added on the
desk — [TEAM.md](TEAM.md)) and `data/debuggers.json` (the white list of trusted debuggers — [TELEGRAM.md](TELEGRAM.md)).
They are kept the way the core is:

| Step | What happens |
|---|---|
| seal | every change FLOKTRON itself makes (the desk, the bot) ends with one line of `data/rights_journal.jsonl`: the file, the SHA-256 fingerprint of its new content and what changed — ids and field names only, never a name, a phone or an e-mail. The journal is a chain of fingerprints: a line removed, changed or put in between is found |
| copy | the content of every sealed state goes to `data/rights_backups/` (the last 30 of each file, owner-only) |
| compare | every time the file is read, its fingerprint is compared with the last seal |
| not applied | different, damaged or gone → FLOKTRON goes on with the last sealed content. A level raised by hand stays as it was; a damaged file is not an empty team |
| tell | the managers get one Telegram message: what changed, and «✅ Keep the change» / «↩️ Put back». The row **rights** of the daily check turns red |
| decide | only a manager: the button in their own chat (it carries the fingerprint it was asked about — a file changed again asks again), or on the computer `python3 scripts/rights_guard.py --back team.json` / `--keep team.json` (the second asks the manager on the phone first) |

A change FLOKTRON makes while such a finding waits goes over the content found; that content is set aside in
`data/rights_backups/<file>.rejected.<time>` and the managers are told all the same.

`telegram.rights_guard.extra: ["/full/path/people.json"]` puts other JSON files of your own under the same guard; a
program that writes such a file wraps the write in `rights_guard.writing(path)`.

**What it does not do.** All of this lives in a folder on your computer. A person or a program with the rights of your
user account can change the file, the copies and the journal together. The guard finds a change made past FLOKTRON and
does not apply it without a manager; it does not make such a change impossible. People written in `config.yaml` are
settings (level 1) and are not under this guard.
