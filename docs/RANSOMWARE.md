# Ransomware — keep a copy it cannot reach

FLOKTRON keeps your data on your own computer, so the copies are yours too. The FLOKTRON project holds no copy of your data
and cannot restore it. This page covers what FLOKTRON does for your copies, what you do, and the steps to take if it happens.

## What ransomware can reach
Ransomware runs with the rights of the person who is logged in. It scrambles everything that person can write **at
that moment**:

| Place | Reached? |
|---|---|
| the computer's own disk | yes |
| a cloud folder that syncs (the sync carries the scrambled files to the cloud and to every other device) | yes — only the cloud's own version history may help, if it has one |
| a backup disk that is plugged in | yes |
| a network folder that is mounted | yes |
| a backup disk that is **unplugged** | no |
| a copy the computer may add to but not change or delete (storage with a lock on old versions) | no |

A copy survives only when the computer cannot change it during the attack. "3-2-1": three copies, on two kinds of
storage, one of them away from the computer.

## What FLOKTRON does (0.54)
| | |
|---|---|
| **Checks the data before old copies are removed** | Every weekly backup (`scripts/move.py backup`) first checks the data: tables and documents must still open, JSON must still be JSON, text must still be text (emoji in notes and reports count as text since 0.99.64), no file may have a strange second extension (`report.xlsx.k3x9`). If clearly more files fail than at the last healthy check, **no old archive is removed**, the new archive is named `FLOKTRON_backup_suspect_…`, nothing goes to the backup disk, and the manager gets one message. A few files that were always broken never raise the alarm |
| **Keeps a longer history** | the newest `keep` weekly archives (default 4) + the newest of each of the last `keep_monthly` months (3) + of the last `keep_quarterly` quarters (1). Ransomware can wait weeks before it starts |
| **Writes to a disk that is not always connected** | name a USB disk `FLOKTRON-BACKUP` (or set `move.disk_label`). When it is plugged in during a backup, the archive is copied, compared byte for byte, opened and checked against its list of files, then the disk is ejected and the manager is told to unplug it. No fresh copy on the disk for `disk_remind_days` (7) → one reminder |
| **Opens the copies** | every backup opens the new archive and the oldest one kept. A new archive that does not open never pushes out an old one |
| **Looks at Time Machine** (Mac) | the security checkup says how old the last copy is and warns when the backup disk stays plugged in |

None of this needs the internet. The check reads at most 64 KB of each file and never writes file contents anywhere —
`data/backup_guard.json` holds only dates and counts. `python3 scripts/backup_guard.py health` runs the check alone.

FLOKTRON is not an antivirus. It cannot stop ransomware or see it while it runs. What it does is make the copies right and
check them, and tell you when the copies should not be replaced.

## What you do
1. **Two USB disks**, used in turn, one kept away from the office. Name them `FLOKTRON-BACKUP`.
2. **Plug one in on backup day** (Sunday 19:30 by default, or `/backup` to the bot), wait for the message, unplug it.
3. **The system's own backup** for the whole computer: Mac — System Settings → General → Time Machine → Add Backup
   Disk → tick *Encrypt Backup*; Windows — Control Panel → File History → Turn on (with the backup disk plugged in).
   Unplug that disk between copies too.
4. **Write the passwords down away from the computer:** the archive password (`move` in `config.yaml`), the Time Machine
   password, the computer's login. Without them a copy opens for nobody, also not for the FLOKTRON project.
5. Keep the system and the browser updated, use an everyday account without administrator rights (the security
   checkup tells you), and an antivirus if you want one.
6. Optional: a cloud store **of your own** with version history or a lock on old versions, for the archives (they are
   already encrypted with your password).

## If it happens
1. **Disconnect the network** — pull the cable, switch Wi-Fi off. Do not switch the computer off yet if you can avoid it
   (an expert may need what is in memory).
2. **Do not plug in any backup disk** into that computer.
3. **Do not pay.** Payment does not guarantee anything and funds the next attack.
4. From a clean device (a phone), **change the passwords** of mail, bank and the Telegram bot (`/revoke` at BotFather,
   then `telegram_bot.py --set-token`), and tell the team.
5. Report it to your country's computer emergency team (in Latvia: CERT.LV) and, if personal data may have left,
   check your duty to report it to the data protection authority within 72 hours.
6. Restore on a **clean** system: reinstall or wipe, install FLOKTRON again (github.com/floktron/floktron), plug in
   the backup disk only now, and run `python3 scripts/move.py unpack <archive>` (docs/MOVE.md). Take the newest archive
   that is **not** `…_suspect_…`; `python3 scripts/move.py check <archive>` shows it opens.

Ransomware that also **copied** your files cannot be undone by any backup. What helps there is keeping little data
(FLOKTRON keeps the minimum; SECURITY.md) and an encrypted disk (FileVault / BitLocker) for a stolen computer.

## Settings
```yaml
move:
  backup: true
  keep: 4                  # weekly archives
  keep_monthly: 3          # + the newest of each of the last 3 months
  keep_quarterly: 1        # + the newest of the last quarter
  disk_label: "FLOKTRON-BACKUP"   # the USB disk's name; "" = no disk copy
  disk_eject: true         # eject it after the copy is checked
  disk_remind_days: 7      # reminder when the disk was not seen for this long (0 = never)
```

## Check it yourself
`python3 -m pytest tests/test_backup_guard.py` overwrites fictional files of a fictional company (TEST · FICTIONAL
Demo SIA) with random bytes and shows that no old archive is removed and nothing reaches the disk.
