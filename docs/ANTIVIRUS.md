# FLOKTRON and your antivirus — a good neighbour

FLOKTRON does not replace your antivirus and does not argue with it. Keep your protection on: you need it, and so do we.
This page says what FLOKTRON does on a computer that has an antivirus, which permission windows you may see, and what
to do if protection stops something. For your IT department there is a separate page: [FOR_IT](FOR_IT.md).

FLOKTRON is not an antivirus and does not promise that a computer is clean ([RANSOMWARE](RANSOMWARE.md)).

## What FLOKTRON is — and is not

- **Not an installer and not an `.exe`.** FLOKTRON is a folder of open, readable scripts. They are run by Python, which
  you install from python.org (Python itself is signed by its publisher). FLOKTRON packs nothing into a program file.
- **Nothing is hidden.** No encoded or hidden commands, no code downloaded and started on the fly, no program that
  changes itself. Step 0 prints every command it started, word for word, at the end of its report.
- **Nothing is weakened.** FLOKTRON never switches protection off, never adds an exclusion, never removes the
  «downloaded from the internet» mark from a file and never turns off the certificate check of a connection.
  Tests check this on every change (`tests/test_good_neighbour.py`).

## The rules FLOKTRON keeps

1. It never switches off or weakens protection — itself or by advice.
2. It never adds exclusions itself. If something must be allowed, YOU allow it in the system's own window, for one
   program (Python) — never for the whole folder.
3. It hides nothing: no hidden windows, no encoded commands, nothing downloaded and run on the fly.
4. It does not touch other programs: never reads, stops or changes the antivirus' processes, files or settings. Their
   state (on / off, age of the virus definitions, what was found) it only READS, through the system's official ways.
5. Everything it puts into start-up is called FLOKTRON, is visible in one list and is removed in one step:
   `python3 scripts/autostart.py` (`--remove`).
6. Checks only read, and only when you start them. Nothing is sent anywhere; fingerprints you look up yourself.
7. If an antivirus flags a FLOKTRON file, support reports it to the antivirus maker through their official form.
8. It promises only what the technology holds and a test checks.

## A computer that belongs to a company

If the computer belongs to your employer or another organisation — it is managed (a management profile, a domain,
a work account set up by IT), or only approved programs may run on it, or your contract says no programs of your own —
**that is the owner's decision, not FLOKTRON's.**

- Step 0 recognises the usual signs of such a computer and stops with ❌.
- FLOKTRON is installed there only with the **written approval of its IT** — even if it would technically run, and
  even for a side job. FLOKTRON never looks for a way around a company rule.
- Give IT the page [FOR_IT](FOR_IT.md): what FLOKTRON does, what it starts, which addresses it uses, its licence and
  how to check the release. With their approval in writing:
  `python3 scripts/security_check.py --before-keys --it-approved`.
- No approval → use a computer of your own for FLOKTRON. Keep your private mail and files apart from the company's.

## Where the folder lives — the one setting that avoids most questions

Keep the FLOKTRON folder **outside** the places the system protects: iCloud Drive, Documents, Desktop, Downloads
(Mac); Documents, Desktop, Pictures and OneDrive (Windows). Good places: `~/FLOKTRON` (Mac, Linux), `C:\FLOKTRON` or
`%USERPROFILE%\FLOKTRON` outside OneDrive (Windows). Then no extra permission is needed for the folder.
Check: `python3 scripts/neighbour.py`.

## Windows you may see — and why

| System | What may appear | Why | What you do |
|---|---|---|---|
| macOS | «Background Items Added» | the automatic runs (`floktron.*`) and the desk are added to start-up | nothing — this is FLOKTRON; System Settings → General → Login Items shows them |
| macOS | «Terminal wants to control System Events» | only if you switch on the bot's start at login (`4_autostart_on.command`) | Allow — or add it by hand, the script says how |
| macOS | runs do not happen, `Operation not permitted` in `data/run.log` or `data/launchd.log`; the installer says «⛔ macOS stopped the background run» (0.99.51: it warns before switching on and starts one background run at once to check) | the folder is in iCloud / Documents / Desktop and macOS privacy protection stops background runs | best: move the folder (above). Or YOU give Full Disk Access to Python: System Settings → Privacy & Security → Full Disk Access. This lets every Python script read those places — `security_check.py` says this too |
| macOS | «cannot be opened because the developer cannot be verified» | a `.command` file came from a ZIP downloaded in a browser | let your AI assistant get FLOKTRON from the repository, or open it via System Settings → Privacy & Security → «Open Anyway» — your decision |
| Windows | «Unauthorized changes blocked» | folder protection against ransomware (Controlled folder access) stops Python writing in Documents / Desktop | best: move the folder (above). Or YOU allow only `python.exe` / `pythonw.exe`: Windows Security → Virus & threat protection → Ransomware protection → Allow an app. Do not switch the protection off |
| Windows | «Do you want to allow Python on networks?» | only if you set `channels.web.lan: true` (the page for phones in the office Wi-Fi) | allow on Private networks only |
| Windows | a warning before a PowerShell script | the script came from a downloaded ZIP | let your AI assistant get FLOKTRON from the repository |
| Any | the bot or mail fails with `CERTIFICATE_VERIFY_FAILED` | an antivirus or a company proxy that inspects HTTPS / mail traffic stands in the middle | FLOKTRON does not switch the check off. In the antivirus' own settings, let Python through its HTTPS / mail scanning — or ask IT |
| Any | your antivirus notices step 0 | step 0 reads what starts by itself, remote-access programs, browser extension names, what the antivirus found — patterns that also interest an antivirus | nothing — this is FLOKTRON; the report lists every command. Do not switch the antivirus off |

When protection stops a scheduled run, `data/run.log` gets one line `hint: …` with the way out.

FLOKTRON does not use the computer's own camera or microphone: voice reports come as files from Telegram, cameras are
network cameras. It asks for no permission to watch the keyboard or the screen — and step 0 warns about programs that do.

## If your antivirus flags FLOKTRON

1. **Do not delete it, do not restore it, do not add an exclusion.** Leave it in quarantine.
2. Write to support (`docs/SUPPORT.md`): the name of the finding and the path of the file. Send no data files.
3. Support compares the file's fingerprint (SHA-256) with the release (`SHA256SUMS` on the release page). Same file → it is sent to the antivirus maker
   through their official form for false detections, and you are told when to restore it.
4. **Not the same file → it is not ours.** STOP: no passwords on this computer, run step 0 from a clean start, change
   the passwords from another device.

## Phones — the page for people (`/m`)

The page people open on their phones is a web page in the phone's own browser — not an app from a store. It installs
nothing on the phone and asks the phone's system for nothing in the background. The browser itself asks only when the
person chooses: «notifications on this device» (team chat), location at the work-time start (only if your company
switched it on, [WORKTIME](WORKTIME.md)), Face ID / fingerprint sign-in (the check stays in the phone). «Install app»
only puts the page on the home screen.

What a phone's protection may do, and what FLOKTRON does about it — the same rules as on the computer, nothing is
worked around:

| On the phone | What may happen | What you do |
|---|---|---|
| Security app with web protection, a filtering VPN or a DNS filter | it may warn about or block your page's address, especially a new or unusual one (a tunnel address) | use your own domain (for example `tasks.yourcompany.com`, [CHANNELS](CHANNELS.md)); if it is still blocked, the person (or IT) allows that one address in the app's own settings, or reports it to the app maker as a false block. Never «switch the protection off» |
| Protection that inspects HTTPS on the phone (rare; it needs a certificate installed on the phone) | the page may not open, or the browser shows a certificate warning | do not tap through the warning; ask IT. FLOKTRON does not lower the security of the page |
| Battery saver / «sleeping apps» | notifications from the page come late | the person allows the browser to run in the background — their choice |
| **A work phone managed by the company** (management profile, work profile, managed browser, per-app VPN) | the page or its address may be blocked by the company's rules | that is the company's decision: only with its IT's approval. Give IT [FOR_IT](FOR_IT.md) — the page's address, that it is HTTPS only, what it stores in the browser. Never look for a way around it (another browser, a private profile) |

If a person cannot open the page, the same tasks reach them by Telegram or e-mail — each person chooses their channel
([CHANNELS](CHANNELS.md)).

## Other operating systems and server use

On Linux there is usually no antivirus running all the time. Automatic runs are crontab lines that run this folder;
a security module (AppArmor, SELinux) may need the folder to be in your home folder. On a company server the same
rule applies as on a company computer: only with IT approval.

## See also
[FOR_IT](FOR_IT.md) · [SECURITY_CHECKUP](SECURITY_CHECKUP.md) · [TRANSPARENCY](TRANSPARENCY.md) · [UNINSTALL](UNINSTALL.md) · [SECURITY](../SECURITY.md)
