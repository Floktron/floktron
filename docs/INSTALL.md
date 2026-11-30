# Automatic runs — switch FLOKTRON on

After this FLOKTRON works by itself: morning messages, collecting replies every 30 minutes, the reply
deadline, evening reminder, news slice, weekly summary. Times are in `config/config.yaml → schedule`.
Weekends and public holidays (LV, LT, EE built in, plus `company.holidays`) are skipped.

The computer must stay on. For "no computer at all" see the end of this page.

## Mac
1. Open the FLOKTRON folder → `scripts/install` → double-click **install_mac.command**.
2. Type `on` and press Enter.
3. Best: keep the FLOKTRON folder outside iCloud Drive, Documents, Desktop and Downloads (for example `~/FLOKTRON`) —
   then no permission is needed. If it is inside them: System Settings → Privacy & Security → **Full Disk Access** →
   add **Python** (and Terminal) yourself. Without it macOS blocks the runs silently ([ANTIVIRUS](ANTIVIRUS.md)).
4. Switch off: double-click again and type `off`.

## Windows
1. Install Python from python.org (tick **Add python.exe to PATH**). Keep the FLOKTRON folder outside Documents,
   Desktop and OneDrive (for example `C:\FLOKTRON`) — then folder protection against ransomware needs no exception.
2. `scripts/install/install_windows.ps1` → right-click → **Run with PowerShell**.
3. Switch off: `powershell -File scripts\install\install_windows.ps1 off`.

## Linux / small server
```
sh scripts/install/install_linux.sh on     # off — to switch off
```

## What is in start-up, and your antivirus
`python3 scripts/autostart.py` lists everything FLOKTRON put into start-up (all named FLOKTRON / floktron);
`--remove` removes it. FLOKTRON never switches protection off and never adds exclusions — what may appear and why:
[ANTIVIRUS](ANTIVIRUS.md). A computer that belongs to a company: only with its IT's written approval ([FOR_IT](FOR_IT.md)).

## Check that it works
```
python3 scripts/run.py status      # last lines of data/run.log
```
Every run writes `=== <date> <job>` and `--- exit 0` (0 = OK). Two runs never write at the same time;
if the base is open in Excel, the run waits up to 10 minutes.

## Last step — security checkup
`python3 scripts/security_check.py --manual` — read-only check of this computer with plain explanations
([SECURITY_CHECKUP](SECURITY_CHECKUP.md)). Fix ❌ first, then ⚠️; you make every change yourself.

## A computer that does not sleep

FLOKTRON works while its computer is on and awake. When the computer sleeps, the morning messages wait, the bot does
not answer and the page for phones does not open. In the operating company where FLOKTRON runs every day almost
every failed run had one of two causes: the mail bridge was closed, or the computer was asleep.

**What happens when it was off or asleep (0.47)**

| What | After the computer is back |
|---|---|
| A job whose time passed (morning messages, the reply deadline, news…) | runs once, late — if its time was not more than 4 hours ago (`schedule.catch_up_hours`; 0 = never). macOS does this by itself; on Windows and Linux FLOKTRON does it at the next `collect` (every 30 minutes). Never twice, never in the afternoon |
| Work-time buttons tapped in Telegram | Telegram keeps them for about a day; the day shows the time of the tap, flagged «arrived later» ([WORKTIME](WORKTIME.md)) |
| Work-time buttons on a person's own page | the page cannot be reached; a mark tapped on an already open page waits on the phone and goes by itself |
| Replies by e-mail | wait in the mailbox, nothing is lost |
| The manager | **one message when FLOKTRON works again (0.53):** «FLOKTRON did not work from … to … — about N h of working time». Counted only inside working time (`schedule.watch`: default Mon–Fri 07:00–19:00, after 90 silent minutes; `watch: false` switches it off). A computer that is off cannot send anything itself, so the message comes when it is back; for a warning while it is still off you need a second device |

**Keep it awake — the screen may go dark, the computer may not sleep**

| System | Where |
|---|---|
| macOS | System Settings → Battery (laptop: → Options) / Energy → *Prevent automatic sleeping when the display is off* on; a laptop — on the charger, lid open or an external display |
| Windows 11 | Settings → System → Power & battery → Screen and sleep → *When plugged in, put my device to sleep after*: **Never**. A laptop: leave it on the charger — Task Scheduler does not start jobs on battery |
| Linux | `sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target` (a server has no sleep) |

Updates that restart the computer at night are fine: after the restart the jobs go on by themselves (the bot and the
page — if they are set up to start with the computer, see [TELEGRAM](TELEGRAM.md) and [CHANNELS](CHANNELS.md)).
Check after a week: `python3 scripts/run.py stats` shows how many runs failed and lists the lines `catch-up:` in
`data/run.log`.

**Which computer**

| Option | For whom | Cost (estimate) |
|---|---|---|
| The office computer that is on during the working day | a start: morning messages, replies and the evening reminder fit into the day | nothing |
| A mini-PC or an old laptop in the office, always on, on the charger, connected by cable | anyone who wants the bot, the page for phones and work time around the clock | about 10–25 W of electricity |
| Small cloud server (VPS) with Linux, `install_linux.sh on` | technical users; the data then lives on the server you rent | ~5–15 €/month |
| Hosted FLOKTRON run by a support person for several clients | non-technical clients | to be decided |
