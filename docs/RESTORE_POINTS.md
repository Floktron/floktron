# Restore points — «as it was» for your settings

Since 0.76.0 · `scripts/restore_point.py` · on the desk: «⚙ → ↩ As it was»

A setting is changed — by the manager, or by the company's AI assistant — and something stops working. A restore
point is a copy of the settings as they were at one moment. «Return» writes that copy back.

## What a point holds

| In a point | Not in a point |
|---|---|
| `config/` — `config.yaml` and the other files there | the base, the journals, letters, documents, photos — that is the backup (`scripts/move.py backup`, [RANSOMWARE.md](RANSOMWARE.md)) |
| `my_addons/` — your own scripts ([CORE_GUARD.md](CORE_GUARD.md), level 2) | the files of the program — the release has them ([CORE_GUARD.md](CORE_GUARD.md) → «Back to the release») |
| `data/desk_header.json`, `data/desk_layout.json` — the header, your own buttons and groups, the order of the blocks on the desk | passwords and tokens — they are not in these files |
| `data/voice_say_as.json` — your own names for the voice | a file bigger than 2 MB — it is named as «too big, not in the point» |

## When a point is made

| Why | When |
|---|---|
| every day | once a day with the morning run |
| before a change on the desk | before the desk writes the header or the layout — at most one point in 10 minutes |
| by hand | «Save a point now» on the desk, or `python3 scripts/restore_point.py make`. An AI assistant runs this **before** it changes a setting (`AGENTS.md`, «Three levels of change») |
| before an update | `python3 scripts/restore_point.py make --why update` (`prompts/58_update.md`) |
| before a return | always, before «Return» writes anything — so a return can be returned too |

A point with the same content as the newest one is not written twice.

## «⚙ → ↩ As it was» on the desk

The window lists the points, newest first: when, why, the version of FLOKTRON, and how many files differ from now.
«Show» names the files. «Return» asks once, saves the settings of now as a new point, then writes the files of the
chosen point back. Changes of `config.yaml` work from the next run; reload the page to see the header and layout.

Below the list, «Files of the program» shows the row of the core guard from the last daily check. When files differ:
«Show the files», and «These changes are mine — ask the manager» — the same as `core_guard.py --keep`: the question
goes to the manager's phone ([ACTION_GATE.md](ACTION_GATE.md)). The line about the core on top of the page opens
this window.

The same from the command line:

    python3 scripts/restore_point.py                 # the list
    python3 scripts/restore_point.py show <id>       # what differs from now
    python3 scripts/restore_point.py restore <id>

## Where the points live, and for how long

`data/restore_points/*.zip`, on this computer only, with the access rights of `data/`. Kept: every point of the last
14 days and, whatever the age, the newest 20. Nothing is sent anywhere.

## What it does not do

- It deletes nothing. A file that did not exist at the time of the point stays where it is and is named
  («not in the point, left where they are»).
- It does not take back what already happened: a letter that was sent stays sent, a run stays in the journals,
  a task that was closed stays closed.
- It does not return the base or documents — that is the backup.
- It does not return files of the program.
- Between two points made on the desk within 10 minutes, the states in between are not kept.
- The points are files in a folder on your computer: whoever has the rights of your user account there can change or
  remove them. A point whose content is not what its own list says is not written back.
- A setting changed on the phone page, in the bot or in the base itself is not in these files; a point holds only the
  files named above.

Tests: `tests/test_restore_point.py` (fictional data only, no network).
