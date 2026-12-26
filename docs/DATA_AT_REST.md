# Records on disk are encrypted (1.1.8)

*Deutsch / latviešu / русский — ask your AI assistant to read this page to you in your language.*

Before 1.1.8 the base of the team chat, its files, receipts, site records and the hour marks lay on the disk of the
company's computer as ordinary files. Private conversations were already sealed on the phones; everything else could be
read by anyone who got the disk, a copy of it or a snapshot of a rented server.

From 1.1.8 these records are written to the disk encrypted. This page says what exactly, where the key is, and what
this does **not** do.

## What is encrypted

| Where | What | How |
|---|---|---|
| Team chat (`~/.floktron/team_chat/chat.db`) | the text of every work message | each value separately, AES-256-GCM |
| Team chat files (`…/team_chat/files/`) | photos, PDF, voice messages | each file whole |
| Receipts (`~/.floktron/receipts/`) | notes, the text read from a photo, the photos | values and files |
| Sites (`~/.floktron/sites/`) | records, notes, the history of changes, passport files | values and files |
| Hours (`data/worktime.jsonl`), place marks, the week journal | every line | each line separately |
| The phone | a private message that waits until the other person opens the app | AES-256-GCM with a key of this browser that a script cannot export |

Not encrypted in 1.1.8 (planned next): what is taken from mail into `data/`, notes, «About me», partners, department
files, the workbook `floktron_base.xlsx`. Names of people and conversations, times, who wrote to whom and file sizes
stay readable in the bases: the program needs them to sort and to count. For all of this — and in any case — turn on
the disk encryption of the system (FileVault, BitLocker, LUKS); `python3 scripts/security_check.py` checks it.

## What this does not do

- It does not hide the records from a program that runs under the same user account while FLOKTRON works: that
  program can ask the system store for the key the same way FLOKTRON does.
- It does not replace disk encryption and does not replace a backup.
- It is not end-to-end encryption: the company's computer opens the records to show them. Private conversations stay
  sealed on the phones as before ([DATA_AND_LOGS.md](DATA_AND_LOGS.md)).

What it changes: a copied or stolen disk, a snapshot of a server, a backup without a password, a file that got into
a synced folder — without the key they hold ciphertext.

## The key

One key (32 random bytes) per installation, made on the first start. FLOKTRON looks for it in this order:

1. the environment variable `FLOKTRON_DATA_KEY` (64 hex characters);
2. a systemd credential named `floktron-data-key` (a server, see below);
3. the system store: macOS Keychain, Windows Credential Manager, Linux Secret Service — item `FLOKTRON_DATA_KEY`.

`~/.floktron/at_rest.json` keeps only the key's fingerprint (8 characters), never the key. The key is never printed,
logged or put into an archive.

**A server without a desktop** has no system store. There the key is a file that only root can read, and systemd hands
it to the service:

```
sudo python3 scripts/at_rest.py new-key --file /etc/floktron/data.key
```

and in the unit of every FLOKTRON service (`[Service]`):

```
LoadCredential=floktron-data-key:/etc/floktron/data.key
```

then `sudo systemctl daemon-reload` and restart the services. The file is on the same disk as the data: this covers a
copied base, a backup and a file that leaks, not a copy of the whole disk. For that the provider's disk encryption has
to be on as well.

**If the key is lost** the encrypted records cannot be opened by anyone, the FLOKTRON project included. FLOKTRON
never makes a second key over encrypted data: the pages show 🔒 instead of the text, new messages, receipts and site
records are refused, hour marks are written in plain text until the key is back, and the desk shows one red line.
The way back is a backup with a password (below) or the key itself.

## Backup and move

- An archive **with a password** (`move.py pack`, `move.py backup`) holds the records opened inside the archive's own
  AES-256: it is read with the archive password alone, on any computer. After unpacking, the new computer encrypts
  them with its own key on the next start.
- An archive **without a password** keeps the records as they are on the disk — encrypted with this computer's key.
  It opens only where that key is.

So the thing to keep safe is the backup password, as before.

## The first start after the update

Nothing to switch on. When the desk page starts, and once more with the morning run, FLOKTRON converts what is still
plain: each base in one transaction, every value is opened again and compared with the original before the change is
kept; each file is checked before it replaces the old one. A copy of each base is made first and removed after the
check passes. Each base file is written anew once, the records stay as they are. A second start changes nothing. An
interrupted conversion leaves the base as it was;
the copy made before it is removed by a later start, once the base is checked against it — in any doubt it stays, and
`status` shows it.

```
python3 scripts/at_rest.py status     # state, where the key is, how many records are plain / encrypted
python3 scripts/at_rest.py convert    # the same conversion by hand
python3 scripts/at_rest.py decrypt    # the way back: everything in plain text again, new records too
python3 scripts/at_rest.py on         # switch it on again
```

## When it is not switched on

- **The package `cryptography` is missing** (`pip install -r requirements.txt`). For a Mac with an Intel processor the
  current versions of this package have no ready build — there FLOKTRON works as before 1.1.8 and the desk says so.
- **No place for the key** (a Linux server without Secret Service and without the systemd credential).

In both cases the desk shows one yellow line «data on disk», and nothing else changes.

## Files that are not what they are called (1.1.8)

A page or a drawing made of text (HTML, SVG, a playlist) can make the program that opens it ask another computer for
a picture — and that computer then learns the network address. The team chat already took only JPEG, PNG, PDF and
voice recordings, by the first bytes of the file. From 1.1.8 the Telegram bot does the same before anything opens the
file: a «picture» sent as a file must start like a JPEG, PNG, GIF, WebP or HEIC; an «audio file» like a real
recording. Anything else is removed at once and the sender gets one line.

## Check it yourself

`tests/test_at_rest.py` — the forms on disk, the conversion with its check, the way back, a lost key, a server key,
archives with and without a password. `tests/test_phone_debug.py`, `tests/test_audio_notes.py` — files that are not
what they are called.
