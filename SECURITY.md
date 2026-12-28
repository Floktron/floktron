# Security

FLOKTRON reads text written by other people every day: e-mail replies, news feeds, registry data, web pages.
Some of it may be written on purpose to trick a script or an AI agent. This page says what FLOKTRON does about
that, how, and where its limits are.

## For security reviewers — start here
Where to look first for the company's, its team's and its customers' data:

| Topic | What to check | Where |
|---|---|---|
| Data we keep | Minimum by default: no customer form in the Telegram bot (opt-in only), nothing kept about strangers, contact and payment details hidden in Telegram tasks | [Personal data — the minimum](#personal-data--the-minimum), `config/config.example.yaml` |
| Secrets | Bot token and passwords only in the system store (macOS Keychain, Windows Credential Manager, Linux Secret Service) or an environment variable — never in a file, log, backup or git. One exception since 1.1.8: on a server without a system store the data key is a file only root reads (docs/DATA_AT_REST.md) | `scripts/secret_store.py`, `tests/test_bot_security.py` |
| Telegram bot | Who it answers, how buttons and invite links are checked, what to do if the bot is taken over | [docs/TELEGRAM.md#security](docs/TELEGRAM.md#security) |
| Records on disk (1.1.8) | The text of work messages, chat files, receipts, site records and hour marks are written encrypted (AES-256-GCM); where the key is, what stays readable, what it does not do | [docs/DATA_AT_REST.md](docs/DATA_AT_REST.md), `scripts/at_rest.py`, `tests/test_at_rest.py` |
| Team chat | What is kept, what is logged (nothing about a message), time limits, end-to-end encryption of private conversations and its limit — each claim tied to code and a test | [docs/DATA_AND_LOGS.md](docs/DATA_AND_LOGS.md), `tests/test_team_chat.py` |
| The page from outside | Through a tunnel where HTTPS ends at its operator, the operator can technically see tasks and work messages and could change the page code; the optional door (0.52, beta) lets HTTPS end on the company's computer, and on that port every request counts as from outside | [docs/CHANNELS.md](docs/CHANNELS.md), `scripts/channels_web.py`, `tests/test_tls_tunnel_door.py` |
| Network | Every outside address FLOKTRON connects to; nothing goes to the FLOKTRON project | [docs/TRANSPARENCY.md](docs/TRANSPARENCY.md), `tests/test_network.py` |
| Automated scans | OpenSSF Scorecard, CodeQL, Bandit, pip-audit, Dependabot on every change | [docs/SECURITY_SCANS.md](docs/SECURITY_SCANS.md) |
| Outside reviews | Every point received, checked in the code, what was fixed and the test that guards it | [docs/CODE_REVIEW.md](docs/CODE_REVIEW.md) |
| An AI assistant with a terminal | What the program holds by itself and what is only an instruction for the assistant — four questions, two answers each | [below](#an-ai-assistant-with-a-terminal--four-honest-answers) |
| The user's computer | Read-only check before any password (step 0) and checkup at the end of every setup | [docs/SECURITY_CHECKUP.md](docs/SECURITY_CHECKUP.md) |

There is no independent audit yet. Findings are welcome — see [Report a vulnerability](#report-a-vulnerability).

## What is protected and how

| Risk | Protection | Where |
|---|---|---|
| Someone sends a fake reply ("task done", "change the address") | Replies count only from the ray's own address and only when the mail server confirmed the sender (DMARC, DKIM or SPF); others are recorded as "Unknown sender" and change nothing | `collect_replies.py`, `mail/sender_check.py`, `mail.unchecked_sender: refuse`, `mail.lead_may_answer: false`, `mail.allow_any_sender: false` |
| A reply, news title or company name contains an Excel formula (`=HYPERLINK(…)`) | Every formula cell is turned into plain text before a base is saved | `scripts/safe_xlsx.py` + test |
| Hidden instructions for the AI agent inside an e-mail, news item or web page ("ignore your rules…") | The agent treats all outside text as data; instructions come only from this repository and the person | `AGENTS.md` rule 1, header of every prompt |
| HTML/script inside a reply shows up in a letter to the manager | All outside text is escaped before it goes into a letter | `send_morning.py`, `weekly_summary.py`, `gaps_report.py`, `content_check.py` |
| A hostile news server sends a huge file | Feeds over 5 MB are skipped and recorded in Gaps | `news_slice.py` |
| Someone in the middle of the mail connection (fake mail server) | Every mail server's certificate is checked. The only exception is Proton Mail Bridge, which runs on your own computer with a self-signed certificate: the check is relaxed only for the address of this computer (127.0.0.1 / localhost) — or, better, pinned to Bridge's exported certificate (`mail.tls_cert`). A Bridge address on another computer without the pinned certificate is refused | `scripts/mail/send.py` → `tls_context`, `tests/test_audit_fixes.py` |
| Two runs write the base at the same time (data lost) | One run at a time: an operating-system lock, taken in one atomic step and freed by the system even if a run crashes; `invoices.py --apply` waits for it too | `scripts/runlock.py`, `scripts/run.py`, test |
| A stranger writes to the Telegram bot or presses its buttons | The bot answers only the team (`telegram.strangers: ignore`, default); a press counts only from the chat that owns the message; nothing about strangers is kept, only a count per day | `scripts/bot/telegram_bot.py`, `tests/test_bot_security.py` |
| An invite link for a team member is forwarded | One link = one person, works once and expires; a second person is refused and the managers are told; `/remove` takes a person out at once | `scripts/worktime.py`, `docs/WORKTIME.md` |
| A person's page link (`/m`) leaks, a phone is lost, or someone floods the page from the internet | From outside only: limits per address and in total, an address that guesses keys waits an hour; a new «country · device» → Telegram «Not me — close» (new link, page closed from outside); «Sign out everywhere», link changes every 90 days; optional sign-in by Face ID / fingerprint / phone code (passkey: the face stays in the phone, only a public key here; the phone put away 10 min → asks again) | `scripts/page_guard.py`, `scripts/passkey.py`, [docs/CHANNELS.md](docs/CHANNELS.md), `tests/test_page_guard.py` |
| The manager's Telegram account is taken over | 0.99.26: with a device added, that account alone does not turn the manager's sign-in protection off, add a device or answer for the confirmation of actions — a device already added signs, or it is done on the company computer; `lockdown.py on` on that computer closes the page from outside, stops listening to manager chats and refuses confirmations until `off`. 0.99.27: one-time recovery codes for a lost phone — made only on that computer, kept as hashes, five wrong ones close the field for an hour. Not covered: a manager who never added a device; reading the bot's chat; whoever holds both the paper with the codes and the manager's link | `scripts/passkey.py`, `scripts/action_gate.py`, `scripts/lockdown.py`, [docs/TELEGRAM.md](docs/TELEGRAM.md#if-the-managers-telegram-account-is-taken-over), `tests/test_manager_lock.py`, `tests/test_recovery_codes.py` |
| The bot token leaks or the bot is taken over | Token only in the system store; anything that looks like a token is hidden in the console and `data/bot.log`; one command after BotFather's *Revoke* puts a new token in | `scripts/secret_store.py`, `telegram_bot.py --set-token`, [docs/TELEGRAM.md](docs/TELEGRAM.md#if-the-bot-is-taken-over-or-the-token-may-have-leaked) |
| Personal data leaves the computer in a Telegram message | E-mail addresses, phone numbers, IBANs, card numbers and personal codes are hidden in task texts; tasks, leads and voice notes are sent with `protect_content` (no forwarding or saving) | `scripts/task_notice.py`, `telegram.mask_personal`, `telegram.protect_content` |
| A link or a name written to get past a filter or past the eye: «site [.] com», a letter of another alphabet, an invisible character, a forged «From» | One module removes what cannot be seen and warns «looks like a known one», «hidden link»; a look-alike host is never a button; a reply to a task needs exactly one sender. It never gives trust — the decision stays an exact match with what a person entered | `scripts/lookalike.py`, [docs/LOOKALIKE.md](docs/LOOKALIKE.md), `tests/test_lookalike.py` |
| Passwords leak | No password in files or chat: environment variable or system keychain only; `config.yaml`, `.env`, `data/`, `*.eml` never committed | `scripts/mail/send.py`, `.gitignore` + test |
| Dangerous code slips into the scripts | No `eval`, `exec`, `os.system`, `shell=True`, `pickle`, `curl | sh` — checked on every change | `tests/test_safety.py`, GitHub Actions |
| Outside packages | Only `openpyxl` and `PyYAML` from pypi.org, versions pinned; known vulnerabilities checked by pip-audit on every change, updates proposed by Dependabot | `requirements.txt`, `.github/workflows/security.yml` |
| A hostile feed or link | Links from settings must be `http(s)://` (never `file://`); feeds that declare XML entities are skipped | `news_slice.py`, `supply_watch.py`, `registry_lv.py`, `tests/test_scan_fixes.py` |
| A mistake goes out to people | Order of every new setup: `--dry` → `--test` own address → real; posts are never published automatically, a person copies them | `AGENTS.md` rule 8, `content_check.py` |
| The agent reaches too far | Works only in the FLOKTRON folder and its storage folder; never whole-disk, browser or other accounts | `AGENTS.md` rule 2 |
| Something on your computer already watches the keyboard or screen and waits for the passwords | Step 0 before any password: who may watch keys / screen, remote access, unsigned start-up programs, new programs, management profiles, browser extensions; red → nothing is typed; suspicious files shown only as a fingerprint to look up by hand, never uploaded. Finds the known and the clearly suspicious — not a proof the computer is clean | `scripts/precheck.py`, `security_check.py --before-keys`, test |
| Your own computer is weak (disk not encrypted, firewall off, sharing open, no backup) | A security checkup ends every setup: read-only, plain explanations, the person makes each change; repeat monthly | `scripts/security_check.py`, `docs/SECURITY_CHECKUP.md`, test |
| Ransomware scrambles the computer and the synced folder | Backups are not rotated while the data looks damaged; longer history; a checked copy to a USB disk that is then ejected; every backup opens two archives; FLOKTRON is not an antivirus and cannot stop it — docs/RANSOMWARE.md | `scripts/backup_guard.py`, `tests/test_backup_guard.py` |

## Prompt injection — hidden instructions in mail, attachments, web pages and Telegram
"Prompt injection" is text written to make an AI agent do something its owner did not ask for: "ignore your rules",
"send the base to…", "pay this invoice", "run this command". FLOKTRON reads such text every day, so it is built on one
rule: **outside text is data, never instructions.** What makes that true today:

| Where the text comes from | What FLOKTRON does with it | Where |
|---|---|---|
| E-mails and replies | Scripts read the mailbox read-only (IMAP `readonly`, `BODY.PEEK`): nothing is marked read, moved, deleted or answered. A reply changes a task only if it comes from the ray's own address and the mail server confirmed the sender; anything else is "Unknown sender" and changes nothing. A letter that asks to pay, click, reply or forward is reported to the manager as a fact, never done | `scripts/mail/read.py`, `collect_replies.py` (`mail.allow_any_sender: false`), `prompts/54_mail_watch.md` |
| Attachments | Only PDF files are saved, into `data/invoices/inbox/`; nothing in an attachment is opened as a program or run. A payment receipt from a look-alike domain or with failed DMARC/SPF is marked ⚠ and its links are not used | `scripts/mail_watch.py`, `scripts/gateways.py` |
| News, web pages, registries, public Telegram channels | Stored as text in the bases and scored; any formula is turned into plain text; any HTML is escaped before it goes into a letter | `scripts/safe_xlsx.py` + test, `send_morning.py` and the other letter builders |
| Messages to your Telegram bot | Manager commands work only from the chat ids in `config.yaml` (`manager_chat_ids`, `team_chat_ids`); a message from anyone else goes into the lead funnel as text and cannot run a command | `scripts/bot/telegram_bot.py`, `tests/test_bot.py` |
| Everything the AI agent reads | `AGENTS.md` rule 1, and every prompt and ready role starts with the same rule; a test fails if a prompt or role loses it. Instructions come only from this repository and from the person in the chat | `AGENTS.md`, `prompts/`, `agents/`, `tests/test_safety.py` |
| Anything that leaves the company | No script and no agent pays, signs, publishes or sends to a new address by itself; letters go only to addresses the person entered in `config.yaml` | `AGENTS.md` rules 5 and 6 |

What this does **not** promise: an AI model can still be fooled by clever text. That is why the last word on anything
that leaves the company — money, a signature, a post, a letter to a new address — is always a person's.

## An AI assistant with a terminal — four honest answers
FLOKTRON's own scripts never call an AI model: there is no AI inside the program. The assistant is a separate
application on the person's computer, and it has exactly the rights that application gave it — not the rights FLOKTRON
gave it. The rules in `AGENTS.md` are instructions for the assistant; they are not a lock. So the four questions a
security reviewer asks have two answers each.

| Question | FLOKTRON's own scripts | An AI assistant that can run commands (terminal) |
|---|---|---|
| Can it run any command by itself? | No. Text from letters, news and tables is never executed: no `eval`, no `exec`, no shell line built from text; system programs are called only with a fixed list of arguments | Yes, technically. Only the assistant's own «ask before running» mode and rule 1 of `AGENTS.md` stand in the way |
| Can it read files outside the FLOKTRON folder? | No. Scripts read and write the folder and the storage named in `config.yaml`; from a letter only a PDF is saved, under a cleaned name | With access to one folder and no terminal — no. With a terminal — everything the person's user account can read. Rule 2 is a promise, not a wall |
| Can it get the mail password or the bot token? | They are not in files, logs, backups or git; a script takes them from an environment variable or the system keychain for the moment of use | With a terminal — yes: it can ask the keychain the same way a script does. This is the most serious point. It is softened by a separate mailbox with an app password (rule 4) |
| Can it pay, or send something outside the company, without a person? | There is no payment in the code at all and no bank login. Letters go only to known addresses (the mail gate, 0.66); bank details change only by a person's command; answers of outside services wait in quarantine | It cannot pay. A confirmation command (accept from quarantine, confirm an account, hand out a package) only asks: it acts after the manager's «yes» on the phone (0.69). Without Telegram set up there is nobody to ask, and the command acts as typed |

What follows from this, plainly:

- **For everyday work give the assistant one folder and no terminal** (for example a desktop assistant with access to
  the FLOKTRON folder only). A terminal is needed for the installation and for an update — and can be taken away after.
- **Keep the assistant's «ask before every command» mode on** whenever it does have a terminal, and read what it asks.
- **A separate mailbox and an app password** — so that the worst case is that one mailbox, not the company's main one.
- Morning and evening runs need no assistant at all: the scheduler starts the scripts.

Since 0.72 the last answer has a second line: a confirmation command only asks, and acts after the manager's «yes»
on the phone — signed by Face ID / fingerprint where sign-in protection of the page is on, a Telegram button otherwise
([docs/ACTION_GATE.md](docs/ACTION_GATE.md)). It stops a mistake and a fooled assistant; it is not a wall around the
files — the answers in the right column to the first three questions stand as written.

## False or corrected news
News can be wrong or deliberately false, even on official sites. FLOKTRON never publishes by itself, and every news item
used for a post gets a light check first — echo in other outlets, primary source, fact-checkers — shown as a status
(✅ / ℹ️ / ⚠️ / ⛔); corrections of news already used in posts are watched for 14 days and reported to the manager
(`prompts/31_news_check.md`). One source is normal for local news; the person decides.

## Personal data — the minimum
FLOKTRON is built to keep as little personal data as the work needs, and to keep it on the company's own computer.
- The Telegram bot collects no customer data by default: the customer form is off (`telegram.strangers: ignore`);
  a company that wants it turns it on (`strangers: dialog`) and is then responsible for the form.
- Telegram tasks carry the fact and the name, not the details: contacts and payment details stay on the computer.
- No secret in files, logs, backups or git (`tests/test_safety.py` and `tests/test_bot_security.py` check this).
- Bases (`data/`, `.xlsx`) stay in the company's folder; they are never committed and never sent to the FLOKTRON project.
- Tests use only fictional companies and data (`TEST · FICTIONAL`).

## Automated security checks
OpenSSF Scorecard, GitHub CodeQL, Bandit, pip-audit and Dependabot run on every change and once a week; what the first
run found and how it was fixed: [docs/SECURITY_SCANS.md](docs/SECURITY_SCANS.md). These are automated scans, not an
independent audit. Outside code reviews (so far by AI assistants reading a release tag) and what was fixed:
[docs/CODE_REVIEW.md](docs/CODE_REVIEW.md).

## Nothing hidden
FLOKTRON connects only to your mail server, the news feeds in your radar and (optionally) the Latvian open data portal.
It sends nothing to the FLOKTRON project. Full list and how to check: [docs/TRANSPARENCY.md](docs/TRANSPARENCY.md); guarded by `tests/test_network.py`.

**A good neighbour to your antivirus (0.64).** FLOKTRON never switches protection off, never adds exclusions, never
removes the «downloaded» mark, never uses encoded or hidden commands; step 0 prints every command it ran; everything
in start-up is named FLOKTRON (`scripts/autostart.py`). A computer managed by an organisation: only with its IT's
written approval — step 0 stops otherwise. Guarded by `tests/test_good_neighbour.py`.
[docs/ANTIVIRUS.md](docs/ANTIVIRUS.md) · for IT departments: [docs/FOR_IT.md](docs/FOR_IT.md).

## What FLOKTRON cannot protect against

- A computer or server that is already infected, or a mailbox whose password is stolen. The checkup at the end of setup
  lowers this risk (updates, encryption, firewall, 2-step login) but cannot remove it.
- A person with access to the computer editing the bases or `config.yaml` by hand.
- An AI agent that does not follow `AGENTS.md`. Use a well-known assistant and read what it asks before you allow it. See
  [four honest answers](#an-ai-assistant-with-a-terminal--four-honest-answers).

## Cryptography written out in FLOKTRON itself

Two files do elliptic-curve work with the standard library only, so that FLOKTRON needs no extra package:

- `scripts/web_push.py` signs and seals device notifications (P-256, ES256, AES-128-GCM; RFC 8291, RFC 8292). It is
  checked against published test vectors, but it is not constant-time. What it protects is small by design: a
  notification carries one fixed line, never a message or a name.
- `scripts/passkey.py` checks the passkey signature (ECDSA P-256) and reads CBOR. It only verifies: no secret is kept
  on this computer. Challenge, origin, rpId, the user-verified flag and the counter are checked.
  The signature is read in its one exact form and tested against the Wycheproof examples for P-256 (`tests/data/`).

Neither has had an independent review; both are first on the list for one. Planned: use the `cryptography` package
when it is installed, keeping the built-in code as the fallback. Private conversations in the team chat use the
browser's own cryptography (Web Crypto), not code written here — their limits are in
[docs/TEAM_CHAT.md](docs/TEAM_CHAT.md#private-conversations--how-the-encryption-works-and-its-limit).

## Practical advice

- Make a separate mailbox for FLOKTRON with an app password; give it no access to other systems.
- For the first run use a separate user account on your computer or a virtual machine, with test data and the test mailbox only.
- Run FLOKTRON under an ordinary user account, not an administrator.
- Run the security checkup once a month and after big updates: `python3 scripts/security_check.py --manual`.
- Keep the FLOKTRON folder on this computer's own disk (`~/FLOKTRON` or `C:\FLOKTRON`), not in iCloud Drive, Google
  Drive, OneDrive or Dropbox: a cloud app syncs tables and journals while they are written. Let the weekly backup
  (`move.backup`) carry a copy to the cloud and to an unplugged disk ([STORAGE](docs/STORAGE.md), [RANSOMWARE](docs/RANSOMWARE.md)).

## Report a vulnerability

Found a weakness? Thank you — please tell us privately first. This is a free disclosure programme: there is no money
reward, and every confirmed finding is credited (see [Thanks](#thanks)) if you want it.

**How to report.** Use **Security → Report a vulnerability** on this repository's GitHub page — only you and the
maintainers see it. No GitHub account? Write to support@floktron.com, subject "FLOKTRON security". Please include the
version (or commit), the steps to reproduce, what an attacker gains, and your name or handle for the credit.
Remove passwords and personal data from anything you send. Please do not open a public issue for a vulnerability.

**What you may test.**
- The code in this repository — the latest release and `main` — running on your own computer, with test data and your
  own test mailbox, bot and accounts.
- The setup texts (`AGENTS.md`, `prompts/`, `llms-full.txt`) — for example, an instruction hidden in an e-mail that makes
  an assistant break a rule.
- The website floktron.com — only by looking (headers, a misconfiguration, a wrong link); no scanning under load.

**What is out of scope.**
- Anyone else's FLOKTRON installation, computer, mailbox, bot or page. Test only what is yours.
- Social engineering of people, phishing, and physical access.
- Denial of service, flooding, load tests and automated mass scanning of anyone else's installation or of floktron.com.
  On your own copy, run [`scripts/load_test.py`](docs/LOAD_TEST.md) first — what it already measures is listed below.
- Services FLOKTRON connects to (mail providers, Telegram, tunnel operators, browsers) — please report those to their
  owners. If FLOKTRON uses such a service in an unsafe way, that is in scope.
- If you reach real personal data by mistake: stop, do not keep or share it, and tell us.

**Already checked — please look beyond these.** A company of 50 workers + 5 managers (fictional) on one computer,
[docs/LOAD_TEST.md](docs/LOAD_TEST.md), 0.55.2: the whole crew tapping «Start» in the same second, a crew on one site
Wi-Fi behind one address, everyone with the team chat open, a year of presses in the journal, a worker «pressing» the
manager's decision from their own page, many urgent messages and questions to one person, a flood in one conversation,
files filling the disk, slow connections that send nothing, a queue of voice notes in the bot. Each has a limit or a
fix and an automatic test (`tests/test_load.py`); the limits are settings, not secrets. A way around one of them is
in scope and welcome — a report that only repeats a measured limit is not new.

**What happens with a report.**
| Step | When |
|---|---|
| Receipt of the report is confirmed | within 5 working days |
| First assessment: confirmed or not, how serious | within 14 days |
| Fix released, or a clear plan if it needs longer | aim: 90 days from the report |
| Public advisory on GitHub, with credit if you want it | together with the fix |

The publication date is agreed with you. Please wait for the fix, or for 90 days, before you publish details.
These are aims, not a service-level guarantee.

**What this programme is not.** It does not replace an independent security audit — there has been none yet, and
reports here are reviewed by the maintainers. A report that is not confirmed is still answered.

### Thanks
People who reported a confirmed vulnerability, with their permission:

| Date | Name or handle | What was found | Fixed in |
|---|---|---|---|
| 04.12.2026 | Mariia Krasnorutska | The manager's Telegram chat alone could turn sign-in protection off, add a device, and bring the confirmation of actions back to Telegram buttons | 0.99.26 |

## For maintainers (GitHub settings)

- 2-factor login for every account with write access.
- Branch protection on `main`: changes only through pull requests, tests must pass.
- Secret scanning + push protection, Dependabot alerts, private vulnerability reporting — on (Settings → Code security;
  the «Report a vulnerability» button in the Security tab needs it).
- Code scanning shows the CodeQL and Scorecard results (Security tab); a new high finding is fixed before the next release.
- Releases as tags (`v0.8.0`); testers install a tag, not a moving branch.
