# Move and backup — the whole setup in one archive

A company changes its computer, moves from one AI assistant to another (for example from Gemini to Claude, or from
ChatGPT to Copilot), or hands the work to a new manager. FLOKTRON packs **everything the company set up** into one
password-protected file and sets it up again on the other computer — with any AI assistant. The same archive,
made every week by itself, is the backup.

Nothing is sent anywhere. The archive is one file on your own computer; you decide where it goes.

## One button

| What | Mac | Windows | Linux | Any AI assistant |
|---|---|---|---|---|
| Pack | double-click `scripts/install/move_mac.command` → `1` | double-click `scripts\install\move_windows.bat` → `1` | `sh scripts/install/move_linux.sh` → `1` | *"Pack FLOKTRON for a move"* |
| Unpack on the new computer | the same → `2` | the same → `2` | the same → `2` | *"Unpack the FLOKTRON move archive"* |
| Backup now | the same → `4`, or `/backup` to the Telegram bot | the same → `4` | the same → `4` | *"Make a FLOKTRON backup"* |

Behind the buttons is one script, `scripts/move.py` (`pack`, `check`, `unpack`, `backup`, `secrets`).

## What is in the archive

| Inside | What |
|---|---|
| `config/config.yaml` | your settings **without passwords** (any field that looks like a password or token is emptied) |
| `config/…` | the other settings files you made: bot dialog, channel list, keywords |
| `data/` | bases, company library, documents, reports, snapshots, audio; `data/context/` — the company's notes for its assistant |
| `bases/` (0.99.33) | the bases that live outside the FLOKTRON folder, in `~/.floktron/`: the objects (`sites.db` and the passport files), the receipts (`receipts.db` and the photos, since 1.1.35), the team chat (`chat.db` with the **work** conversations and their files) and the partners (`partners.json`). Private conversations and any conversation with its own deletion time are taken out of the copy before it is packed, and so are the device notification addresses — the live base is not touched. A new manager's archive (`--profile handover`) carries the objects only. What could not be copied is named in `MANIFEST.json` → `incomplete`, and the program then says ⚠️, not ✅ |
| `custom/` | only the files in `prompts/` and `agents/` the company changed (compared with the shipped version) |
| `COMPANY_CONTEXT.md` | the company in one page for any AI assistant: name, departments, parts switched on, words that must never leave the company, and every note in `data/context/` |
| `SECRETS_TO_ENTER.md` | which passwords to type in again — **names only**, where they are read from (environment variable or keychain) |
| `SCHEDULE.md` | the automatic runs as a plain table and the one command that switches them on for each system |
| `MANIFEST.json` | version, date, profile, SHA-256 and size of every file, what was left out and why |
| `MOVE.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | "start here" for the person and for any agent that opens the folder |

**Never inside:** passwords, tokens, keys, private calendar links; files whose name or text looks like one
(`.env`, `*.pem`, `*.key`, Telegram or API tokens…) are left out and listed in `MANIFEST.json`. Before the archive is
written, every text file in it is checked once more — one hit stops the run and nothing is written.

## The password

- AES-256 (needs one extra package: `python3 -m pip install --user pyzipper` — the buttons install it).
- Since 0.53 the password first goes through **scrypt** (memory-hard, Python's standard library) with a random salt,
  and the zip is locked with that 256-bit result. The zip format's own key step (1000 rounds of PBKDF2-SHA1) is weak
  against guessing; scrypt makes each guess slow and memory-hungry. The salt and settings are in the zip comment —
  they are not secret. Archives made before 0.53 open with their password as before.
- At least 10 characters, typed twice. It is **not stored** in the archive, next to it or in FLOKTRON. Write it down
  where the company keeps its passwords — without it the archive cannot be opened, also not by the FLOKTRON project.
- For the weekly backup the password comes from an environment variable or the system store
  (`move.password_env`, `move.keychain_service`). Not set → the backup does not run and the dashboard shows it.
- `--no-password` exists for tests; then the archive must be kept like any other company document.

## On the new computer

1. Get FLOKTRON into one folder (github.com/floktron/floktron), with any AI assistant that works on the computer.
2. Put the archive into that folder and say: *"Unpack the FLOKTRON move archive"* (or press the button → `2`).
3. `move.py unpack` checks every file against `MANIFEST.json`. What is already in `data/` and `config.yaml` is moved
   aside into `data/data_before_move_<date>/` — nothing is deleted.
4. It writes `data/move/AFTER_MOVE.md` — the assistant goes through it with you: passwords again (you type them),
   paths that pointed to the old computer, the schedule (on here, **off on the old computer** so messages do not go out
   twice), the capacity check, the security checkup, a test message to your own address.
5. The company's own prompts and roles: same FLOKTRON version → put back in place (the shipped file is kept as
   `*.shipped`); a different version → kept in `data/move/restored_custom/`, the assistant compares and takes over
   what the company changed. Nothing is overwritten silently. Since 0.64.1 an archive may carry own changes ONLY as
   text files in `prompts/` and `agents/` (.md, .txt, .yaml, .json); an archive that tries to write anywhere else
   (a script, for example) is refused as a whole. Limit, honestly: the manifest shows that files were not damaged,
   not who made the archive — unpack only an archive you made yourself or got from a person you trust.

From Mac to Windows or Linux and back works the same: the schedule is stored as times, not as system entries.

## Profiles

| Profile | For | What changes |
|---|---|---|
| `full` (default) | your own move or backup | everything above |
| `handover` | a new manager or a new structure of the company | e-mails and phones of people are removed from the config; sheets *Mail*, *Contacts*, *Receipts*, *Voice*, *Leads* are left out of the bases and contact columns (e-mail, phone, messenger, responsible) are emptied; folders with letters, replies and voice are left out, and so are the receipts and the team chat. Since 1.1.23 nobody's access goes along: roles and people of the page `/m`, the bot, work time and departments, page links, phone keys, invitations, and the older copies of these files (`rights_backups/`, `restore_points/`). The new team is entered again |

**What the archive cannot do in a handover.** The previous manager may still know the mailbox password, hold the bot's
token or keep an old copy. `AFTER_MOVE.md` lists what a person closes: a new bot token, new mail passwords, calendar links
and API keys, the tunnel and domain account, and the old computer switched off. A handover archive packed before 1.1.23 is
cleaned the same way when 1.1.23 or later unpacks it; a `full` archive is for your own computer and keeps every sign-in.

**Your own add-ons** (`my_addons/`) are programs, and an archive carries no programs. Since 1.1.23 `AFTER_MOVE.md` names
them; copy the folders by hand, look through them and switch them on again ([ADDONS](ADDONS.md)).

`--no-media` leaves audio, video and photos out (the company library always stays in).

`--no-access` (1.1.36) is for a copy that is kept somewhere else: another disk, a server, a cloud folder. Everything of the
`full` profile is in it except what opens a door by itself: page links, phone keys, open invitations, the state of the bot,
`rights_backups/` and `restore_points/`, and the keys to the pages of partners. A page link in use that stands in a journal or a
sent letter is replaced with `LEFT-OUT`; an `.eml` letter whose packed text holds one is left out. People, roles and departments stay. Not searched: messages of the team chat, workbooks
and pictures. Each file left out is named in `MANIFEST.json`. When such an archive is unpacked, the links and phone keys this
computer already has stay in force; on an empty computer everyone gets a new link and connects the phone again.

## Chats and memory of the AI assistant

The chats and the memory inside an AI vendor's app belong to that vendor's account — FLOKTRON does not read them.
What the company wants its next assistant to know goes into **`data/context/`** (plain Markdown), and it travels in
every archive and in `COMPANY_CONTEXT.md`:

1. Ask the old assistant: *"Write down everything you remember about me and my company — rules, preferences,
   ongoing work — as plain text."* Read it, remove what is private, save it as `data/context/assistant_memory.md`.
2. The vendors also have their own tools (check their help pages, they change): ChatGPT and Claude can export all
   data from their settings; Gemini can import memory and chats from other assistants; Claude can import memory
   from other assistants. These move the chats — FLOKTRON moves the company.

## Weekly backup

```yaml
move:
  backup: true            # every Sunday 19:30 (schedule → backup to change)
  keep: 4                 # the last 4 archives are kept
  backup_dir: ""          # empty = <storage.root>/FLOKTRON_backup, else data/backups
  password_env: "FLOKTRON_MOVE_PASSWORD"
  keychain_service: "FLOKTRON_MOVE"   # Mac: security add-generic-password -s FLOKTRON_MOVE -a floktron -w
```

The backup goes to the company cloud folder when `storage.root` exists — so a lost computer does not take the backup
with it. A synced folder is not enough against ransomware (it syncs the damage too): since 0.54 old archives are not
removed while the data looks damaged, more history is kept (`keep_monthly`, `keep_quarterly`), and a USB disk named
in `disk_label` gets a checked copy and is ejected — [RANSOMWARE](RANSOMWARE.md). Restore = the same `unpack`. Switch the automatic runs on again after changing `move.backup`
(`scripts/install/…` → `on`).

## The map — what the copy holds (0.99.33)

Like the backup list of a phone: everything made during the working day goes in, the program itself does not (it
comes back from the release), passwords never.

    python3 scripts/move.py map

shows each section — tables, journals, notes, letters, documents, voice, photos, meetings, work time, objects, team
chat, receipts, partners, other — with where it lives, how many files and MB, and whether it was in the last copy. To leave a
section out on purpose: `config.yaml → move: {sections: {photos: false}}` (all are on by default).

After each weekly backup the number of files per section goes to `data/backup_map.json` (numbers and times only). The morning
check («🩺 Systems», line «copy», `scripts/health.py`) compares it with the disk: a section that has files, is on and
was not in the last copy — or a folder in `~/.floktron/` that no section knows — is a warning with
`python3 scripts/move.py map` next to it.

**On the new computer** a base from `bases/` goes back to its place only when there is no base there yet. A base that
is already there is not touched; the copy waits in `data/move/last/bases/` and `AFTER_MOVE.md` says so.

### What the copy names as missing (1.1.35)

**Archives made before 1.1.35 hold no receipts and no photos of them.** After the update make a new copy
(`python3 scripts/move.py backup`, or `pack`); the morning check reminds of it until then.

The copy is called incomplete, with one message to the manager, when a base cannot be read or its module does not load,
when a base that was in the last copy is not in its place, and when a setting has moved a working folder out of `data/`
(`telegram.data_dir`, `worktime.file`, `cameras.dir`, `invoices.folder` and others): copy that folder yourself, and name
the setting in `move: {copied_elsewhere: [invoices.folder]}` to be reminded of it no more.
A missing base is reported with every copy until it is back, and older archives are not removed meanwhile: they may be the
only ones that hold it. If the records are not needed, switch the section off: `move: {sections: {receipts: false}}`.

**A base made anew.** When a base disappears from the disk, the program starts an empty one at the next opening, and it would
look healthy. Each copy therefore remembers by what the base is known (numbers and times of the newest records, no texts), and
the next one compares. Another base in the same place — a new one, or an older one put back — is reported with every copy, and
older archives are not removed. The same goes for photos of receipts and objects that the base names and the folder does not
have. Records deleted by a person or by age are not reported. A base that cannot be compared (another
structure, a damaged note of the last copy) is packed all the same, and the copy says so. To settle it, either stop FLOKTRON and put the base back from the
last good archive (`unpack` in a separate folder, then `data/move/last/bases/<name>/`), or say that what is there now is right:

    python3 scripts/move.py accept

It settles only what the last copy reported: after lost photos the base itself is still watched, and a base that could not be
read at all stays reported.

The first copy after the update to 1.1.35 has nothing to compare with yet: a loss before it is not noticed, only missing photos.

The message on the phone names sections and numbers; names of files and folders are shown on the computer only.
A part that is switched off now, but has records on the disk, is copied too. On this computer stay the state of the disk
encryption, the confirmation settings in force and the notification key; they are made anew.

**The photos of an earlier move.** Before 1.1.35 `unpack` put back the bases of the objects and the chat without the
photos and files that belong to them. The archive itself holds them. If pictures are missing after such a move, unpack the
same archive with 1.1.35 or later in a separate, fresh FLOKTRON folder on that computer: the bases already there are not
touched, and the files wait in that folder's `data/move/last/bases/<name>/files/`. Copy the missing ones from there to
`~/.floktron/<name>/files/`.

### A deleted site and the copies

A site deleted for good (with its conversation, 0.99.40 — [SITES](SITES.md)) is gone from the working bases at once.
An archive made before that still holds it: archives are not opened and edited afterwards. It leaves with the archive
— by the rotation above (`keep`, `keep_monthly`, `keep_quarterly`), with the defaults about half a year at most. If
it must go sooner, delete the older archives by hand, and tell your lawyer how long your copies are kept.

## Check it yourself

`python3 scripts/move.py check <archive>` opens the archive, recomputes every SHA-256 and lists the passwords to type
in again. `python3 -m pytest tests/test_move.py` runs the checks on a fictional company (TEST · FICTIONAL Demo SIA).
