# Requirements and monthly costs

FLOKTRON itself is free. What you pay for each month are the outside services you choose to connect.
The basic setup (text only) costs about as much as one AI subscription; a live cloud voice adds a second one.
Check your own computer first: `python3 scripts/capacity_check.py` prints which of the variants below it can carry.

## 1. The computer — per variant
Estimates for FLOKTRON's own scripts (the thresholds of `scripts/capacity_check.py`), not a benchmark.

| Variant | Processor | Memory | Free disk | Good to know |
|---|---|---|---|---|
| Text only (letters, Telegram, tasks, radar, invoices) | 2 cores | 4 GB | 2 GB | Python 3.11+, internet; the computer must be on at run times (morning, evening) |
| + computer voice (system voice, free) | 2 cores | 4 GB | 2 GB | macOS `say` or Linux `espeak-ng`; sounds like a machine |
| + voice reports turned into text on this computer | 4 cores | 8 GB | 5 GB | the `faster-whisper` "small" model (≈ 460 MB) downloads once; after that it works offline |
| + live cloud voice (ElevenLabs, paid) | 2 cores | 4 GB | 2 GB | the voice is made by the service, the computer only sends the text |
| + team chat with photos ([TEAM_CHAT](TEAM_CHAT.md)) | 2 cores | 4 GB | + about 1 GB per 10 people (90 days of photos, an estimate) | the base lives in `~/.floktron/team_chat`, outside synced cloud folders |

Any recent Mac, Windows or Linux computer will do, or a small cloud server. Tested on Windows and Linux
(Windows Server 2025, Ubuntu); macOS runs it every day in a real company.

## 1a. The workplace — one computer in your office
FLOKTRON works on one computer in your office, without a server of ours. If that computer is off or the office has no
internet, the people's pages, the morning tasks and the team chat wait until it is back; when it is back, the manager
gets one line «FLOKTRON did not work from … to …» and the missed runs run (scripts/catchup.py). So the workplace is three things together:

| What | Why |
|---|---|
| An uninterruptible power supply (UPS) for the computer and the router | a short power cut or a pulled plug does not stop the pages and runs |
| A router with a backup mobile SIM card | the phones reach the pages when the office line is down |
| A copy of the data on a separate disk, kept outside the office | a theft, a fire or ransomware in the office does not take the copy too ([RANSOMWARE](RANSOMWARE.md), [MOVE](MOVE.md)) |

A setup done for you checks all three.

## 1b. Your own server — in your office
You can keep FLOKTRON entirely on your side: on one computer in your office that runs day and night, without a server
of ours and without anyone else's server room. The manager reaches it from their own computer or phone to look at the
data or change something.

**The server (the computer FLOKTRON runs on)**

| | Minimum | Recommended |
|---|---|---|
| Processor | 2 cores | 4 cores or more — when voice messages and speech in videos are turned into text on this computer |
| Memory | 4 GB | 8 GB or more — for voice-to-text on this computer |
| Disk | SSD, 2 GB free for the program + room for photos (about 1 GB per 10 people for 90 days, an estimate) | SSD, 256 GB or more. A spinning hard disk (HDD) is not recommended — slow |
| System | macOS, Windows or Linux that still receives security updates | — |
| Python | 3.11 or newer | — |
| Mode | never sleeps; starts by itself after a power cut; a cable to the router | plus a UPS and a router with a backup SIM (§1a) |

A computer you already have will do if it meets the table. A laptop — only with sleep turned off and on the charger.
A one-minute check: `python3 scripts/capacity_check.py`.

**What we run it on ourselves** (a test result, not a guarantee):
- A cloud server, Linux, 2 cores, 4 GB — since December 2026 it carries a crew, the bot, the people's pages, the team
  chat, voice messages, calls and notifications.
- The load test for 250 people — a cloud machine, Linux, 4 cores: nothing refused, the slowest 95th percentile 1.7 s;
  the server itself used one core and 59 MB of memory. Conditions — [LOAD_TEST](LOAD_TEST.md).
- Real phones on an office network and a weak mini computer under that load are not tested yet.

**Voice and video calls**
- Voice messages and audio summaries: the voice is made by a cloud service or by the computer's system — the server is
  barely loaded. Voice-to-text on the server itself — 4 cores / 8 GB (above).
- One-to-one calls and video: sound and picture go between the two phones; the server only brings them together. Some
  mobile networks need a relay (an account of your own at a relay provider, [TEAM_CHAT](TEAM_CHAT.md)). Video —
  roughly 0.2–0.7 GB an hour each way (an estimate).
- Office internet: a steady line for calls through a relay and for many video calls at once; we give no exact figure —
  it depends on the network.

**The manager's computer or phone** (to reach the server)
- Any computer with a current browser (Safari, Chrome, Edge, Firefox) — the dashboard and the pages open in the
  browser; power does not matter.
- Phone: iPhone — notifications and the call signal with the page closed from iOS 16.4; Android — through Chrome. For
  calls — allow the microphone and the camera.
- For upkeep (updates, settings) — remote access to the server of your choice; passwords and keys in a password
  manager (§5).

## 2. Monthly payments to outside services
Prices as the services publish them, without tax, checked on 26.11.2026. They change — the link is the source.

| Service | Needed? | Price | Source |
|---|---|---|---|
| AI assistant (for example Claude Pro) | yes | $20 per month, or $17 per month billed yearly | [claude.com/pricing](https://claude.com/pricing) |
| Mail — Gmail | yes, one mailbox (or Proton below) | 0 € — a free account works, with 2-Step Verification and an app password | [support.google.com](https://support.google.com/a/answer/6260879) |
| Mail — Proton Mail Plus | only if you choose Proton | €4.99 per month, or €3.99 per month billed yearly | [proton.me](https://proton.me/support/proton-plans) |
| Mail + Drive + Pass — Proton Unlimited | only if you choose Proton for more than mail | €12.99 per month, or €9.99 per month billed yearly | [proton.me](https://proton.me/blog/proton-unlimited-plan) |
| Mail — Outlook / Microsoft 365 | free (Outlook.com) or your Microsoft 365 plan | Microsoft sign-in (OAuth 2.0), no password — [OUTLOOK](OUTLOOK.md) | [support.microsoft.com](https://support.microsoft.com/en-us/office/f4202ebf-89c6-4a8a-bec3-3d60cf7deaef) |
| Telegram bot | optional | 0 € | [core.telegram.org](https://core.telegram.org/bots/faq) |
| Live cloud voice — ElevenLabs Starter | optional | $6 per month, 30,000 credits | [elevenlabs.io/pricing](https://elevenlabs.io/pricing) |
| Live cloud voice — ElevenLabs Creator | optional, for a long daily summary | $22 per month, 121,000 credits | [elevenlabs.io/pricing](https://elevenlabs.io/pricing) |
| Small cloud server | only if no computer is always on | about 5–15 € per month (estimate) | — |
| WhatsApp Business Platform — a separate work number at a provider (0.70: inbound messages into the team chat, [WHATSAPP_BRIDGE](WHATSAPP_BRIDGE.md)) | optional | by the provider's and Meta's price lists | — |

**A free Proton account does not work with FLOKTRON**: FLOKTRON reaches Proton through Proton Mail Bridge, and Bridge
comes only with paid Proton plans. If you want to pay nothing for mail, take a separate Gmail mailbox.

A basic AI subscription is enough to set up FLOKTRON and run it every day; a higher plan only adds room for heavy use.

## 3. What a month costs — three examples (estimates)
| Setup | Per month |
|---|---|
| Text only: AI + Gmail + Telegram | about $20 |
| Text only, with Proton mail | about $20 + €4.99 (Mail Plus) |
| Text + computer voice | about $20 — the system voice is free |
| Text + live cloud voice | about $26–42 ($20 AI + $6–22 voice) |

**How much voice do you need?** One morning summary of 180–260 words is about 1,200–1,600 characters. On
22 working days that is about 26,000–34,000 characters a month (estimate). A short summary fits Starter; a long one,
or a summary seven days a week, needs Creator. Each character of text is one credit with the multilingual voice.

**If the cloud voice fails** (no key, no credits left, no internet), FLOKTRON reads the summary with the computer's
own voice — the morning audio still arrives on time. Voice reports from the team are turned into text on your
computer for free; the cloud speech-to-text (ElevenLabs Scribe) is optional. See [VOICE](VOICE.md).

## 4. Storage and data
| Item | Minimum | Note |
|---|---|---|
| Cloud folder | iCloud / Google Drive / OneDrive, or a local folder | Office: under 1 GB a month. Site photos: about 1–2 GB per active site a month (estimate: 20 photos × 3 MB × 22 days ≈ 1.3 GB) |
| Database | Excel file (`.xlsx`) for tasks and letters; SQLite for the team chat and sites | Load-tested for companies up to 250 people ([LOAD_TEST](LOAD_TEST.md)). The working base is the Excel file so the manager and the accountant can open it; it grows with the years. The daily check ([CORE_GUARD](CORE_GUARD.md)) is the place to watch: when writing into the base becomes slow, the base is to move to SQLite — ask for it as a service (estimate, not a measured limit) |

## 5. Security recommendations
Recommendations, not required steps. The setup ends with a read-only check of the computer's protection
([SECURITY_CHECKUP](SECURITY_CHECKUP.md)); you switch things on yourself.

- **A separate mailbox for FLOKTRON.** We use Proton Mail ourselves: end-to-end encrypted mail, open-source apps that are
  independently audited, Swiss data protection law (paid plan, see §2). Gmail works too.
- **Two-factor sign-in** for mail, Telegram, the AI assistant and GitHub.
- **Passwords and keys** in a password manager or the system keychain — never in files, `config.yaml` or a chat.
- **Disk encryption** (FileVault on Mac, BitLocker on Windows) and automatic system updates.
- **First run** — the safe first test on a fictional company, without your mail and without internet (see README).
- **A weekly backup** with one button ([MOVE](MOVE.md)), an archive with a password only you know.
- **Text from mail, news, web pages and spreadsheet cells is data, not instructions** — for the scripts and for the AI.
