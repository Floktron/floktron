# FLOKTRON — one page for the IT department

Someone in your organisation would like to use FLOKTRON on a computer you manage. FLOKTRON is installed on a managed
computer **only with your written approval** — it never works around your rules, even where it would technically run.
This page is what you need to decide.

## What it is

| | |
|---|---|
| Product | FLOKTRON — automation of routine office work (morning task letters, reply collection, reminders, dashboard, optional Telegram bot) |
| Publisher / rights holder | SIA KOAGU ELEMENT (Latvia) — support: see [SUPPORT](SUPPORT.md) |
| Licence | Functional Source License 1.1, ALv2 future licence (`FSL-1.1-ALv2`, [LICENSE.md](../LICENSE.md)); source code fully open |
| Source | the public GitHub repository named in [README](../README.md); every release is a tag with release notes ([CHANGELOG](../CHANGELOG.md)) |
| Form | a folder of readable Python scripts, run by Python 3.11+ from python.org. No installer, no `.exe`, no driver, no service with system rights, no administrator password needed |
| Dependencies | `openpyxl`, `et-xmlfile`, `PyYAML` (+ `tzdata` on Windows), pinned to versions and SHA-256 in `requirements-lock.txt`, installed with `pip --require-hashes`. Optional packages are listed in `requirements.txt` |

## What runs, and where

| What | Where it shows | Started by |
|---|---|---|
| Scheduled jobs (`scripts/run.py <job>`) | macOS: `~/Library/LaunchAgents/floktron.<id>.<job>.plist` · Windows: Task Scheduler folder `\FLOKTRON\` · Linux: user crontab lines with the FLOKTRON folder path | the user, with `scripts/install/install_*` |
| Desk (local dashboard, optional) | `com.floktron.desk.plist` / Startup `FLOKTRON desk.cmd` / `~/.config/autostart/floktron-desk.desktop` | the user, `scripts/desk.py --install` |
| Telegram bot (optional) | a Terminal window / Login Item `3_bot_start.command` (macOS); `data/bot.pid` | the user |
| Processes | `python3` / `python.exe` / `pythonw.exe` running scripts inside the FLOKTRON folder | — |

All of it: `python3 scripts/autostart.py` lists it; `--remove` removes it. Full removal: [UNINSTALL](UNINSTALL.md).
Runs as the signed-in user only. Writes only inside the FLOKTRON folder (and the backup folder the user names).

## Network

- **Listens** only on `127.0.0.1:8765` (and `127.0.0.1:8766` if a TLS tunnel is set up) — nothing on the network,
  unless the user sets `channels.web.lan: true`. Tunnels (Cloudflare Tunnel, Tailscale Funnel) are off by default and
  are set up only by the user — on a managed computer only with your approval.
- **Connects out** only to the addresses in [TRANSPARENCY](TRANSPARENCY.md): the user's own mail server, api.telegram.org
  (if the bot is on), api.github.com (daily release check; `updates.check: false` turns it off), and the optional
  sources listed there. Certificates are always checked; FLOKTRON never turns that off. If you inspect HTTPS, allow
  Python through, or FLOKTRON will report a certificate error and stop.
- No telemetry, no analytics, no account with the publisher.

## What it reads on the computer (step 0 and the security check)

Before any password is typed, `scripts/security_check.py --before-keys` READS: accessibility / input-monitoring /
screen-recording permissions, remote-access programs, start-up entries and their signatures, new programs in
Downloads / Desktop / Documents, management and application-control state, browser extension NAMES (no cookies, no
passwords, no history), the antivirus' recent findings and status. It changes nothing, uploads nothing, starts no scan,
and prints every command it ran. On a managed computer it stops with ❌ until the user confirms your approval
(`--it-approved`). Your EDR may notice these reads — that is FLOKTRON.

## What it never does

Never switches off or reconfigures protection, never adds exclusions, never removes the «downloaded» mark, never uses
encoded or hidden commands, never asks for administrator rights, never touches other programs' processes or files,
never reads browser passwords or cookies, never uses the camera or microphone of the computer.
Guarded by tests: `tests/test_good_neighbour.py`, `tests/test_precheck.py`, `tests/test_network.py`.

## Phones

People open their own tasks on `/m` — a web page (HTTPS) in the phone's browser, served by the FLOKTRON computer
through a tunnel the company sets up, ideally on the company's own domain. No app from a store, nothing installed on
the phone, no device management. The browser keeps a sign-in key and, if the person allows it, notifications and
Face ID / fingerprint sign-in (WebAuthn; the biometric check never leaves the phone). Location only at the work-time
start, and only if the company switched it on. On managed phones (MDM, work profile, per-app VPN, web filter): allow
the page's address, or leave the person on Telegram / e-mail — your decision.

## Checking a release

Get the code from the official repository at a release tag. Compare what you have with the tag (`git status`,
`git rev-parse HEAD`); `python3 scripts/update_check.py --verify` checks the release commit and its signature.
Each release on GitHub (from 0.85.2) also carries `floktron-X.Y.Z.zip`, `floktron-X.Y.Z.tar.gz` and `SHA256SUMS`,
made from the release commit by the release workflow. Check a download with `shasum -a 256 -c SHA256SUMS` (macOS),
`sha256sum -c SHA256SUMS` (Linux) or `Get-FileHash floktron-X.Y.Z.zip` (Windows) and compare with the line in the file.
A file that differs from the release is not FLOKTRON's.

## If your security product flags a FLOKTRON file

Do not restore it yet — contact support with the name of the finding and the path. Support compares the fingerprint with the
release and, if it matches, reports the false detection to the maker through their official form ([ANTIVIRUS](ANTIVIRUS.md)).
