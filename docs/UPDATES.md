# New versions — know the same day that something was fixed

FLOKTRON is a living project: bugs get fixed and features added, often within a day of a report. So that you do not
fight a problem that is already solved, FLOKTRON tells you itself when a newer version is out — **without anyone
collecting your contact details**.

## How it works
| What | How |
|---|---|
| The check | Once a day, together with the morning run (`scripts/run.py morning` → `scripts/update_check.py`), FLOKTRON asks GitHub for the list of its own releases: one HTTPS request to `api.github.com/repos/floktron/floktron/releases`. No account, no ID, no data about you, your company or your computer is sent — only the standard request (GitHub sees an IP address, as with any web page). |
| The message | If a release is newer than the version on your computer (the first `## X.Y.Z` of `CHANGELOG.md`), the manager gets **one** message per new version: by e-mail to `mail.manager_address` and, if the Telegram bot is on, in the bot to `telegram.manager_chat_ids`. It says: you have X, newer is Y, what was fixed and added (from the release notes), how to update. |
| Only release news | No advertising, no newsletters, no support or partner links — never. At most one message per version. |
| Offline | No internet or GitHub not answering → nothing happens, the morning run is not affected; the next try is tomorrow. |
| In the bot | `/version` — your version, the newest one and when it was checked (managers only); 0.63: whether your version is affected by a security fix; `/later` pauses the security reminders for 7 days. |
| On the dashboard | 0.63: one line on top — a new version (grey), a security update that concerns you (amber/red), «updated» (green). |

## Two channels: stable and latest (0.99.11)
FLOKTRON changes fast — often several versions a week. A company does not need every one of them.

| `updates.channel` | What the manager is told about | For whom |
|---|---|---|
| `stable` (default) | only **stable** releases — about once in two weeks, a version that has run in a real company for a week or more without being taken back | a company that wants calm |
| `latest` | every release, the same day | those who test new things first |

- A **security fix that concerns your version comes at once on both channels** — it never waits for the next stable release.
- «Update FLOKTRON» on `stable` goes to the newest stable release, not to the newest commit (`prompts/58_update.md`).
- Before every update a backup is made; if something goes wrong, the backup brings the old state back (below).
- A stable release has the plain line `Channel: stable` in its notes. Until the first one is published, `stable` works like `latest`.

## Security updates (0.63)
A release that closes a security hole has one line in its notes (the CHANGELOG section of that version):

    Security: critical — <what was wrong, who is affected, what to do>; affects 0.60.0–0.62.0

| Level | When | What the manager sees while THIS copy is affected |
|---|---|---|
| `critical` | data could leak, or the hole is already used | red line on top of the dashboard and the desk; mail and bot **every day** |
| `important` | everything else about protection | amber line; mail and bot **every 3 days** |

- **Worked out here.** The same once-a-day list of releases; whether your version is inside «affects» is decided on
  your computer. Without «affects» every version older than the fix counts as affected. Nothing more is sent.
- **Nothing updates by itself.** You update: tell your AI assistant «update FLOKTRON» (below). The line and the
  reminders stop by themselves when your version is no longer affected.
- **Not now:** on the desk «remind tomorrow» hides the line for today; in the bot `/later` pauses the mail and bot
  reminders for 7 days (`data/update_snooze.json`). The line comes back; the decision stays yours.
- **Only the manager** sees it (dashboard, desk, the manager's chats in the bot, the count on the manager's own page).
  People in the team cannot update, so they are not shown it.
- **Silence is not «all fine»:** no successful check for 7 days → a warning in 🩺 System; switched off → a grey line.
- A normal new version: one grey line («✕» hides it until the next version), one mail and one bot message — as before.

For maintainers: put the `Security:` line in the CHANGELOG section of every release that fixes a vulnerability, with
the level and the affected range; `tests/test_update_security.py` shows the forms that are read.

## Update
Tell your AI assistant: **"update FLOKTRON"**. It follows `prompts/58_update.md`: first a backup of the whole setup
(`scripts/move.py backup`, docs/MOVE.md), then the new version, then the tests. Your `config/config.yaml`, everything in
`data/` and your own changed prompts stay. If something does not work, the backup brings the old state back.

**Between updates (0.75).** Once a day the program compares its own files with the list of the release, `core.sha256`,
and shows on the dashboard when they differ — [CORE_GUARD.md](CORE_GUARD.md). Your own scripts belong in `my_addons/`:
an update does not touch that folder.

**A checked update (0.53).** In a git copy, after `git pull`, the assistant runs
`python3 scripts/update_check.py --verify`: it compares this folder with the release commit on GitHub and checks that
GitHub verified that commit's signature. Not the same → stop, nothing runs. Since 0.64.1 it also stops on NEW files
in `scripts/`, `agents/`, `prompts/`, `templates/`, at the top of the folder, or any new `.py` file — a stray module
next to the scripts would be loaded instead of the real package. Your data and `config.yaml` are not looked at. Packages install with
`pip install --require-hashes -r requirements-lock.txt`: each one is pinned to one version and checked by SHA-256, so a
package swapped on the index does not install. Since 0.64.1 the installers also compare the VERSION of every package
already on the computer with the lock file (`scripts/install/deps_ok.py`) — «it imports» is not enough — and the
move / backup buttons install from `requirements-move-lock.txt` with fingerprints too. Limit, honestly: both checks prove that you got the published
release, not who published it — a signature with the company's own offline key is planned.

## Switch it off, or follow releases yourself
- `updates.channel: latest` — news of every release; `stable` (default) — only stable ones and security fixes.
- `updates.check: false` in `config/config.yaml` — FLOKTRON never asks GitHub. `updates.mail: false` / `updates.telegram: false`
  switch off one of the two messages.
- Follow the releases without FLOKTRON: on GitHub press **Watch → Custom → Releases** on
  github.com/floktron/floktron (needs a GitHub account), or subscribe to the feed
  `https://github.com/floktron/floktron/releases.atom` in any RSS reader (no account).

## Files
| File | What |
|---|---|
| `data/update_state.json` | when it was checked, your version, the newest version, which version the manager was told about |
| `data/update_notice.json` | the message for the bot; the bot sends it once and marks it `sent` |
| `data/update_state.json` → `security` | 0.63: the security fix that concerns this copy (level, version, text, range) and `sec_reminded` — the last reminder |
| `data/update_snooze.json` | 0.63: `/later` — the version and the date until which the reminders pause |
