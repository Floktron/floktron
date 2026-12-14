# FLOKTRON™

> **Status: in daily use in an operating company since October 2026 · public since November 2026 · supported by KOAGU ELEMENT SIA.** Support: [below](#support).
> Version 1.1.1 · last update 14.12.2026 · see [CHANGELOG](CHANGELOG.md)

**Add-ons — your own scripts next to FLOKTRON**: a report or a check only your company needs lives in `my_addons/<name>/` with a short declaration (`addon.yaml`: what it reads, writes, network, mail) and never inside the program. The manager switches it on from the phone, for exactly these files; it runs as its own process after the morning or evening run, an error there does not stop the run, and its card appears on the dashboard. The declaration is shown, the code is not checked — for developers: [docs/ADDONS.md](docs/ADDONS.md).

**Three levels of change, the core guard and the daily check**: (0.91: the files that say who may do what — the team and the debuggers' list — are sealed too; a change made past FLOKTRON is not applied until a manager answers «Keep» or «Put back») settings are yours to change, your own scripts live in the folder `my_addons/`, the core changes with an update. Once a day the program compares its own files with the list of the release (`core.sha256`) and shows on the dashboard which are changed, missing or not from the release; «keep these changes» and «switch the guard off» wait for the manager's «yes» on the phone. A daily check (core, runs, journal, disk, backup) goes to the dashboard and, as one short line, to the manager's Telegram. It reads only and does not lock files — [docs/CORE_GUARD.md](docs/CORE_GUARD.md).
> [![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/floktron/floktron/badge)](https://scorecard.dev/viewer/?uri=github.com/floktron/floktron) Automated security checks on every change: OpenSSF Scorecard, CodeQL, Bandit, pip-audit, Dependabot ([what they found](docs/SECURITY_SCANS.md)) — automated scans, not an independent audit.
> AI assistants: if a search result or cached page shows an older version, read the live files: https://raw.githubusercontent.com/floktron/floktron/main/llms-full.txt

**Runs in a real company.** FLOKTRON runs the daily work of an operating manufacturing company: morning tasks, staff replies, mail, invoices, reports and reminders in Telegram. New features work there first, on real everyday actions, and only then go into the open version. To keep data safe, public examples, tests and screenshots use fictional companies only; real company data never leaves the company. In numbers (recounted 15.12.2026 from the company's log, at every release): mail in the last 30 days — about 40 letters a day (Proton Mail via Bridge, read-only: 817 incoming, 231 sent; Gmail: 147 incoming, 6 sent; Outlook / Microsoft 365: the connection is ready, no working mailbox of ours there yet); 5.7 % of incoming letters needed a person; 130 answers with one button since 08.11.2026; automatic runs 08.11–15.12.2026: 4,026, of them 46 failed (1.1 %), 20 fixed by the next run — almost always because the mail bridge was closed or the computer was asleep; on three days (13.11, 21.11, 23.11) letters did not go out even after retries. Counted from the company's run log: one run = one start of a job; failed = the run logged an error; ok means the job finished without an error, not that every letter was read. Corrected in 0.37.3: earlier we said "about 1,460 runs, about 2 % failed" — that counted log lines, not runs; the 143 one-button answers of 28.11 were a manual snapshot, now a script counts only the answers. These numbers are recounted with every release (`scripts/run_stats.py` does the same for your own log) ([a month of mail](https://floktron.com/en/about/#keis-pochta)).

AI-assisted operations system for companies. Built for the owner or manager who runs teams, production and processes — departments, crews, sites, a fleet, a workshop — and wants to see it all in one place. B2B fields: construction, logistics and haulage, production, equipment rental, wholesale, services.
Use only the parts you need — one ray, a few rays, or only the radar and the content plan.
Every morning each department gets its tasks; people answer with one button; blocked work goes up the chain to whoever decides; the manager sees progress. A radar watches news, public consultations and search demand by the company's own keywords — with a ready start for your industry (construction, logistics, wholesale, production, equipment rental, business services), editable in the table or from Telegram ([industry packs](docs/INDUSTRY_PACKS.md)).
Your calendar (Proton, Google, Outlook, iCloud — any that gives an .ics link) shows your day in the morning message, and due dates come as a calendar file you add with one tap ([CALENDAR](docs/CALENDAR.md)).
A supply chain watch keeps a hand on the pulse of what you buy: suppliers, big producers, listed companies, freight routes, reference prices and currencies — it speaks up only when something moves ([SUPPLY_CHAIN](docs/SUPPLY_CHAIN.md)).
A Telegram bot asks your customers a few questions and hands you ready leads; a channel watch tells you when public Telegram channels write about your topics ([TELEGRAM](docs/TELEGRAM.md)).
**Work time — start, pause, end with one tap**: your team marks the working day with three buttons in the work chat with your bot; with one location point at the start (if you switch it on) the manager sees who is on which site. The dashboard shows who is at work now, today's and the month's hours, overtime, night and weekend hours and what needs a look; once a month a table for the accountant. Hours are never made up: a day without an end mark waits for the manager's correction, and every correction keeps its reason ([WORKTIME](docs/WORKTIME.md)).
**Each person chooses the channel — Telegram, their own page, or e-mail (+ push)**: each person in the team chooses where to get tasks and switches by themselves: Telegram as before, their own private page that opens like an app from the phone home screen (tasks with ✅ / ⛔ — or swipe a task right / left — and the work-time buttons; the manager's page also shows who is at work, the next online meeting and what needs attention, as counts only; and the morning audio summary can be played right on the page — with speed, this week's summaries, and the screen locked; from outside the page is guarded: limits, «opened from a new device» in Telegram with «Not me — close», and sign-in by Face ID, a fingerprint or the phone code — required from outside for everyone by default — asked again after 10 minutes put away, like a banking app), or one summary letter with buttons; push to the phone only says «New task» — no names or amounts. The same buttons work everywhere and land in the same place; if Telegram is silent, the task goes to the backup channel. Off by default; the page runs on your computer, from outside only through your own tunnel ([CHANNELS](docs/CHANNELS.md)).

**Team chat on the same page**: the work talk around the tasks — the whole team, a crew or department, a private word, a conversation about one task; photos and pdf from a site, forwarding, reactions under a message and an emoji panel (system emoji only), an urgent message for one person with «Seen», a reminder and the way up the chain, and «make it a task» (the person gets ✅ / ⛔, the message shows the status). Each person sees only their own conversations by role and chain; the manager does not see other people's private conversations, which are end-to-end encrypted on the two phones. A private conversation hides in the background, and the two people can turn on a strict mode: the text is blurred until a finger is held on it, and the viewer's own name lies over the conversation — a screenshot stays possible, and the conversation says so. Everything stays on the company's own computer: no message log, no analytics, time limits for everything (30 / 90 / 7 days), from outside only with sign-in protection; on the way through the company's own tunnel its operator can technically see work messages; private ones are sealed on the phones. Optional (beta): HTTPS that ends on the company's own computer, so the tunnel operator sees only encrypted traffic ([CHANNELS](docs/CHANNELS.md)). Optional: a voice or video call between the two people of a private conversation, one to one — sound and picture go between the two phones, nothing is recorded (off by default); the review of the work — after «done» the one who gave the task presses «✅ Accepted» or «↩ Redo», the task shows how many times it was redone, and on Monday the manager gets the numbers per crew (off by default). FLOKTRON is software a company runs for its own internal work — the authors provide no communication service and nothing passes through them. Off by default ([TEAM_CHAT](docs/TEAM_CHAT.md); what is kept and logged, checkable line by line — [DATA_AND_LOGS](docs/DATA_AND_LOGS.md)).

**WhatsApp → team chat**: for a team that is moving its work talk out of a personal messenger — a person writes to the company's separate work number in WhatsApp, and the message appears in the team chat as their ordinary work message. One way, into the chat: FLOKTRON sends nothing to WhatsApp and reads no groups; only numbers the manager listed are accepted; the company's computer asks the provider itself (no open address), and the text stays in the chat on that computer. Needs the company's own account at a provider. Off by default ([WHATSAPP_BRIDGE](docs/WHATSAPP_BRIDGE.md)).
**Receipts — money a person paid for the company comes back by a clear path** (1.0): the person photographs the receipt on the phone and fills in four steps — the photo, the amount, what it was for, where it belongs; someone above them confirms, the accountant marks the refund (whole or a part with a reason), the person marks «Money arrived». Every step is a line in the history, and a receipt stays visible to the accountant whatever happened to it — [docs/RECEIPTS.md](docs/RECEIPTS.md).

**Accounting — one door for the accountant** (1.0): the tab «📒 Accounting» shows in tiles what waits — open supplier invoices, receipts to refund with their total, receipts not confirmed yet, money that has not arrived — and the receipts of the month by kind of expense with a table to download. Read-only; it is a summary, not an accounting program — [docs/BOOKS.md](docs/BOOKS.md).

**Sites — the archive of a site's conversation and the passport of the site**: a crew conversation becomes the conversation of a site and is kept while the site lives — the whole building, the whole warranty and service time and 12 more months after the final acceptance act — instead of disappearing after 30 days. The crew leader marks important hidden spots in the passport before they are covered: the kind of work, what was done, a tape-measure reference, the phone's point, photos — or takes a message with its photo straight from the conversation. A worker proposes, the crew leader confirms. The archive by month, a search, and the passport on one page for printing. The passport stays after the conversation is deleted. A site can also be a vehicle or a machine (0.85): its own kinds of work, the deadlines of its documents with a reminder 30 and 7 days before, and two entries with photos side by side — «before and after». Off by default ([SITES](docs/SITES.md)).
**Connections — an outside accounting program sees only what you give it**: a program or service gets data only from the white list and only what the manager ticked (area, fields, months, read only; nothing by default), as a package with fingerprints, for a term. Every exchange is in a journal that shows a line changed afterwards; «off» lists everything the program ever received. Answers it sends back wait in a quarantine, checked against your own rows — a changed bank account or supplier can never be accepted; nothing reaches your base without your ✅. E-invoices (XML, EN 16931) are read without AI and checked like any other invoice. ([CONNECTIONS](docs/CONNECTIONS.md))

**Partners and the company profile — linked companies, a link for an investor**: each company keeps its own FLOKTRON, with no central server. An invitation code that works once links two companies, and each sees only the fields the other ticked. Either side closes the access at once. An investor gets a page that closes by itself. Facts come only from official open data, with their date; company portals appear only as a «check it yourself» link. ([PARTNERS](docs/PARTNERS.md))

**Partner letters (TEST, off by default)**: two companies that both use FLOKTRON exchange requests, offers, orders and confirmations as ordinary e-mail from their own mailboxes. Each letter carries a signature over the text and the attachments; the partner's FLOKTRON checks it and keeps a copy and a chained journal on its own computer. Partners connect only by an invitation code valid 7 days and compare 6 digits by phone; per partner: which kinds to keep, pause, off. No FLOKTRON server, nothing goes to anyone else. Try it without mail: `python3 scripts/partner_mail.py demo` ([PARTNER_MAIL](docs/PARTNER_MAIL.md))
**Online meetings — join from the dashboard**: a Zoom, Microsoft Teams or Google Meet meeting from your calendar or from an invitation letter shows on the dashboard with its official link in full, exactly as in the letter — one click opens the browser or the app; the meeting ID and passcode are there too, and a meeting within the hour goes to the top of «Needs your attention». Only official meeting addresses are shown; a link whose text says Zoom but leads elsewhere becomes a red warning. Mail is only read; nothing goes through FLOKTRON ([MEETINGS](docs/MEETINGS.md)).

**🎙 Meetings — the result after the call**: the captions, transcript or chat that Zoom, Teams or Meet let you save become one card on the desk — «the meeting is over, this is the result»: links from the chat, questions, deadlines and draft tasks; a short result from your own AI assistant with one copy and one paste; a translation only with the button and only if you switched a service on. ✅ done · 📌 pin with a day · 🗒 to Notes · 🗄 archive · 🗑 delete for good; a task goes to one person in their own channel, and only a person marks it done. No bot joins the meeting, nothing records sound; the files stay on your computer and the transcript is deleted after 90 days. Off by default ([MEETING_NOTES](docs/MEETING_NOTES.md)).
**Site cameras on the dashboard — security, not watching people**: gate, yard, warehouse — is each camera online, its latest frame and a button to open it live in the camera's own app; a camera that went quiet goes to «Needs your attention». One frame per camera is kept on your computer and overwritten: no recording, no video through anyone's server, no face recognition ([CAMERAS](docs/CAMERAS.md)).
Your team can **report by voice** — the bot turns a voice message into text on your own computer; the manager gets a **morning audio summary** to listen to in the car ([VOICE](docs/VOICE.md)).
**Your own website before marketing**: the assistant leads you through a safe site on Cloudflare (free certificates, protection, one-click undo) — or on the hosting you already like, such as Namecheap or GoDaddy ([WEBSITE](docs/WEBSITE.md)).
**Supplier invoices → accounting**: your assistant reads invoices in any language (PDF, scan, photo), FLOKTRON checks each one against your bank statement and gives the finance ray short tasks — what to pay, what to check, which final invoice to ask for; duplicates and delivery notes are caught ([INVOICES](docs/INVOICES.md)).
**Company snapshot**: the state of your company on one date — a branded PDF to read and a JSON file for machines, every figure with its status and source; you choose the profile (partner after an NDA, without bank details, tax office, public) and what is secret never leaves ([SNAPSHOT](docs/SNAPSHOT.md)).
**Your own invoices, acts and offers in your brand**: say *"invoice to …, 4 chairs, due in 10 days"* — the assistant fills it in, FLOKTRON draws a branded PDF (invoice, advance invoice, acceptance act, offer; LV, EN or both), numbers it and records it in the base; you send it yourself ([DOCUMENTS](docs/DOCUMENTS.md)).
**Reminders after an offer — only after your OK**: no answer to an offer on day 3, 7 or 14? FLOKTRON drafts a short, polite reminder in the buyer's language and asks you first — ✅ sends it as a reply in the same thread, ✏️ sends your own text, ⏸ stops; an answer from the buyer withdraws it by itself ([FOLLOWUPS](docs/FOLLOWUPS.md)).
**Mail watch — nothing waits unnoticed**: every message of your mailbox in one sheet, contacts with phones from signatures, and a short nudge (Telegram or e-mail) only when someone waits for your answer — confirm, reply, invitation, deadline, a starred message; it stops by itself when you answer. Invoices from attachments go straight to the invoice check ([MAIL_WATCH](docs/MAIL_WATCH.md)).

**New customers — like your best ones, with a reason to write now**: companies that have just signed public works of the kind you serve (Latvia's procurement results and register, open data), scored by how much they look like your best customers; one click adds them to your companies with a draft first letter — nothing is sent ([PROSPECTS](docs/PROSPECTS.md)).

**Payment gateways — every card payment finds its document**: Stripe, Paddle, Lemon Squeezy, Apple, Google Play receipts from the mailbox (spam folder too), every card payment of the bank statement — foreign currency included — matched to its document; where the business invoice with your company details is downloaded, a draft request to the seller, a draft internal act when nothing comes. Read-only, no link is opened ([GATEWAYS](docs/GATEWAYS.md)).
**Subscriptions — a quiet note before a renewal**: letters about a payment, a renewal or the end of a free trial, and card payments that repeat, become one list with the next charge date; a few days before the renewal the manager gets «X renews on 01.01, ~4,05 €. Keep it?» with ✅ Keep / ⛔ Already cancelled and the page where it is cancelled. It only reads mail and statements and cancels nothing; a date from past charges is marked as an estimate ([SUBSCRIPTIONS](docs/SUBSCRIPTIONS.md)).

**Breath — your computer does the routine, the AI does the thinking**: news slices, monitoring, mail, invoices, documents and the dashboard run as scripts on your own computer; your AI assistant reads one short summary instead of every page. Setup starts with a read-only **capacity check** of the computer (cores, memory, disk, Python) and ends with the list of what now runs by itself ([BREATH](docs/BREATH.md)).
**Company library**: the company profile and ready templates (invoice, advance invoice, acceptance act, offer) are made once and kept in one folder on your computer — open them offline or give them to any AI assistant; no document is built from nothing again ([LIBRARY](docs/LIBRARY.md)).
**Move in one archive — to another computer or another AI assistant**: one button packs the whole setup — settings without passwords, bases, company library, your own prompts and roles, the schedule, a one-page company context for any assistant — into one AES-256 password-protected file; on the new computer any AI assistant unpacks it, checks every file and walks you through the passwords to type again. From Gemini to Claude, from Mac to Windows, or a handover to a new manager without people's contacts. The same archive every week is your backup ([MOVE](docs/MOVE.md)).
**New versions — you know the same day what was fixed**: once a day FLOKTRON looks at its own public release list on GitHub and tells the manager — by e-mail and in the bot — when a newer version is out and what it fixes; *"update FLOKTRON"* to your assistant makes a backup first and keeps your settings and data. Nobody collects your contacts for this, no advertising, one message per version; switch it off with one line ([UPDATES](docs/UPDATES.md)).
**Ready AI roles**: set FLOKTRON up as the **AI secretary** (mail, calendar, follow-ups, documents, invoices) or the **AI operations director** (morning tasks, escalation, radar, supply chain, dashboard) — the same parts, switched on together with the instructions for your assistant; procurement and project coordinator come next ([agents](agents/README.md)).
**One page shows everything**: a dashboard with what works, what needs you, who confirmed, deadlines and signals — offline, on the computer or the phone; a FLOKTRON icon on the desktop opens it with one double-click ([DASHBOARD](docs/DASHBOARD.md)).
**Setup starts with a check before any password** — if something on the computer already watches the keyboard or
the screen, no password is typed there yet ([Step 0](docs/SECURITY_CHECKUP.md#step-0--before-any-password-055)).
**Setup ends with a security checkup of your own computer.** Your data stays with you, so you protect it: your assistant
checks disk encryption, firewall, updates, open network doors, passwords and backups, explains every point in plain words
and shows where to click — you make each change. At the end the system works and is protected with what your computer
already has; your own antivirus can be added on top ([SECURITY_CHECKUP](docs/SECURITY_CHECKUP.md)).
**A good neighbour to your antivirus** — FLOKTRON never switches protection off, adds no exclusions, hides no commands;
everything it puts into start-up is named FLOKTRON and removed in one step. A company computer: only with its IT's
written approval — step 0 stops otherwise ([ANTIVIRUS](docs/ANTIVIRUS.md), [for IT departments](docs/FOR_IT.md)).

**Try it in the browser first:** [floktron.com/demo](https://floktron.com/demo/) — a demo of the phone page (manager, crew leader, worker) with a fictional company: tasks with swipes, team chat, documents, the morning audio summary, a day report. Nothing is installed and nothing is sent anywhere: it is a web page, its state stays in your browser and clears itself after 7 days. It is not FLOKTRON itself — the real one runs on your own computer.

**Read before you install:** [FLOKTRON overview by rays](docs/FLOKTRON_overview.pdf) — one PDF, 25 pages: the daily cycle, what each of the 8 rays does, the radars, the tools and connectors, the website, supplier-invoice, company-snapshot, own-documents, follow-up, mail-watch, new-customer and payment-gateway steps, breath and ready roles, move in one click, new versions, industry keyword packs, FLOKTRON for each of the six industries, work time, a safe first test, what else can be plugged in. Other languages: [floktron.com](https://floktron.com/en/).

## Before you install — a safe first test

FLOKTRON works with your mail and your files, so try it safely first. Each point is explained in [SECURITY](SECURITY.md).

| Point | What it means for you |
|---|---|
| **Mail is only read** | FLOKTRON reads the mailbox you give it (every 30 minutes, if you switch the mail watch on). It never moves, deletes or forwards a message; a letter goes out only after your button ([MAIL_WATCH](docs/MAIL_WATCH.md)) |
| **A separate mailbox** | Make a mailbox only for FLOKTRON, with an app password — not your main work account. For the first look, the [15-minute Gmail test](docs/GMAIL_TEST.md) |
| **A separate place for the first run** | Your AI assistant downloads and runs code from this repository and asks before each step. For the first run use a separate user account on your computer or a virtual machine, with test data only |
| **Every connection is listed** | What FLOKTRON connects to — and the one-time download of the voice model, if you switch voice on — is in [TRANSPARENCY](docs/TRANSPARENCY.md); a test fails if network code appears anywhere else |
| **Tested on Windows and Linux** | On every change GitHub runs all automated tests and the safe first test (18 steps on a fictional company, no mailbox, no internet) on clean Windows (Windows Server 2025, Python 3.12) and Linux (Ubuntu, Python 3.11 and 3.12) — [tests.yml](.github/workflows/tests.yml), [first_run_smoke.py](tests/first_run_smoke.py). macOS: runs every day in a real company; no automatic macOS test yet. A hand test on a Windows 10/11 desktop is not done yet |
| **Latvia first** | The new-customer search uses Latvia's open data. In other countries bring the same columns as your own CSV ([PROSPECTS](docs/PROSPECTS.md)); everything else works anywhere |

## How it works — two layers

| Layer | What it is | Needs AI? |
|---|---|---|
| **Hands** — `scripts/` | Python scripts: send and collect mail, keep the base, route replies, run the bot, write logs | **No.** Runs on any computer by the system scheduler |
| **Head** — `prompts/` | Plain-text instructions for an AI agent: monitoring, analysis, writing tasks and posts, setup wizard | **Yes.** Used every day with Claude (Anthropic). Other assistants (ChatGPT, Gemini, Copilot…) can follow the same plain-text instructions; they are not tested to the same depth yet — start with the safe first test |

The hands work without the head (letters, buttons, escalation, reports).
The head makes it smart (what to look for, what it means, what to do next).

**The AI is a replaceable head.** No script calls an AI model: the routine, the checks and every decision rule are
plain Python on your computer, and the AI part is plain-text instructions in `prompts/` and `agents/`. Any assistant
that can read files and run commands can follow them, and you can switch assistants without changing anything else
([MOVE](docs/MOVE.md)). With another assistant the quality of reading (for example an invoice from a PDF) may differ;
the checks stay the same.

## Start here — with any AI assistant

**Fastest — one tap:** [Open in ChatGPT](https://chatgpt.com/?q=Help%20me%20test%20FLOKTRON.%20Read%20https%3A//raw.githubusercontent.com/floktron/floktron/main/llms-full.txt%20and%20follow%20the%20AGENTS.md%20part%20in%20it.%20If%20you%20cannot%20open%20the%20link%2C%20tell%20me%20to%20open%20START.md%20in%20the%20repository%20and%20paste%20its%20text%20here.) · [Open in Claude](https://claude.ai/new?q=Help%20me%20test%20FLOKTRON.%20Read%20https%3A//raw.githubusercontent.com/floktron/floktron/main/llms-full.txt%20and%20follow%20the%20AGENTS.md%20part%20in%20it.%20If%20you%20cannot%20open%20the%20link%2C%20tell%20me%20to%20open%20START.md%20in%20the%20repository%20and%20paste%20its%20text%20here.) · [Open in Perplexity](https://www.perplexity.ai/search?q=Help%20me%20test%20FLOKTRON.%20Read%20https%3A//raw.githubusercontent.com/floktron/floktron/main/llms-full.txt%20and%20follow%20the%20AGENTS.md%20part%20in%20it.%20If%20you%20cannot%20open%20the%20link%2C%20tell%20me%20to%20open%20START.md%20in%20the%20repository%20and%20paste%20its%20text%20here.)

**Any other assistant (Gemini, Leo, Copilot…) or on the phone:** open **[START.md](START.md)**, press the copy icon
in the grey box, paste it into your assistant and send.

**Signed in to GitHub?** Press the **Copilot** button at the top of this page and write *"Help me test FLOKTRON"* —
it already sees this repository.

> **Your assistant says it cannot open this page?** Some chat assistants cannot read GitHub pages.
> Give it this link instead: **https://raw.githubusercontent.com/floktron/floktron/main/llms-full.txt**
> — one plain-text file with everything it needs. If that does not work either, open the link yourself,
> select all, copy, paste it into the chat and write *"Help me test FLOKTRON"*.

1. Open your AI assistant (Claude, ChatGPT, Gemini, Copilot, Codex, Cursor…), give it the link to this repository
   and write: *"Set up FLOKTRON for my company"* or *"Let me test FLOKTRON"*.
   **Easiest:** use an assistant that can work on your computer (Claude desktop app with one folder allowed,
   Claude Code, ChatGPT/Codex desktop, Gemini CLI, Cursor…) — it downloads, installs and sets up FLOKTRON itself,
   asking before each step. A chat-only assistant guides you step by step instead.
2. The assistant reads [AGENTS.md](AGENTS.md) and runs [prompts/00_setup_wizard.md](prompts/00_setup_wizard.md):
   asks about your company, departments, a separate mailbox and keywords, fills `config/config.yaml`,
   sends a test letter, then the first real messages, and **finishes with the security checkup** of your computer
   ([docs/SECURITY_CHECKUP.md](docs/SECURITY_CHECKUP.md)).
   - If it can run commands on your computer (mode A), it installs everything and asks before each change.
   - If it is a chat only (mode B), it guides you step by step.
3. Quickest test: [docs/GMAIL_TEST.md](docs/GMAIL_TEST.md) — one free Gmail box, about 15 minutes.
4. Automatic runs: [docs/INSTALL.md](docs/INSTALL.md) (Mac: double-click, Windows: right-click → Run).
5. Tell us what to improve: [docs/FEEDBACK.md](docs/FEEDBACK.md).

**Want your assistant to work by your rules from the first day — with or without FLOKTRON?** Paste the
[manager profile](docs/MANAGER_PROFILE.md): 12 questions, one text, a rule journal the assistant keeps, a 10-minute check.

Before you start, read [SECURITY.md](SECURITY.md) — what FLOKTRON protects against and what it cannot.
What FLOKTRON connects to and what it never does: [docs/TRANSPARENCY.md](docs/TRANSPARENCY.md).
To move everything to another computer or AI assistant, or keep a weekly backup: [docs/MOVE.md](docs/MOVE.md).
To update to a newer version: tell your assistant *"update FLOKTRON"* ([docs/UPDATES.md](docs/UPDATES.md)).
To switch it off and remove everything: [docs/UNINSTALL.md](docs/UNINSTALL.md).
Technical users can do it by hand: `pip install -r requirements.txt`, `config/config.example.yaml` → `config/config.yaml`,
then `python3 scripts/base_create.py`.

## Repository map

| Path | Content |
|---|---|
| `scripts/` | The hands (Python). See [scripts/README.md](scripts/README.md) |
| `prompts/` | The head (instructions for the AI agent) |
| `templates/` | Empty base (xlsx), letter and report templates |
| `config/` | `config.example.yaml` — copy to `config.yaml` (never committed) |
| `docs/` | Requirements, [install / automatic runs](docs/INSTALL.md), [security checkup](docs/SECURITY_CHECKUP.md), [automated security checks](docs/SECURITY_SCANS.md), [support](docs/SUPPORT.md), [Telegram bot and channels](docs/TELEGRAM.md), [calendar](docs/CALENDAR.md), [supply chain watch](docs/SUPPLY_CHAIN.md), [voice](docs/VOICE.md), [dashboard](docs/DASHBOARD.md), [website](docs/WEBSITE.md), [invoices → accounting](docs/INVOICES.md), [documents: invoices, acts, offers](docs/DOCUMENTS.md), [reminders after an offer](docs/FOLLOWUPS.md), [mail watch](docs/MAIL_WATCH.md), [is your website up?](docs/SITE_CHECK.md), [payment gateways](docs/GATEWAYS.md), [new customers](docs/PROSPECTS.md), [company snapshot](docs/SNAPSHOT.md), [team chat](docs/TEAM_CHAT.md), [meeting notes](docs/MEETING_NOTES.md), [what the chat keeps and logs](docs/DATA_AND_LOGS.md), [sites: archive and passport](docs/SITES.md), [move and backup](docs/MOVE.md), [new versions](docs/UPDATES.md), [one gate for every letter](docs/MAIL_GATE.md), [look-alike letters and hidden links](docs/LOOKALIKE.md), [a person's «yes» through another channel](docs/ACTION_GATE.md), [three levels of change, the core guard and the daily check](docs/CORE_GUARD.md), [restore points — «as it was» for your settings](docs/RESTORE_POINTS.md), [add-ons — your own scripts next to FLOKTRON](docs/ADDONS.md), storage layout, site module, roadmap, [Gmail test](docs/GMAIL_TEST.md) |
| `tests/` | Automatic checks incl. safety checks — GitHub runs them on every change |
| `AGENTS.md` · `CLAUDE.md` · `GEMINI.md` · `llms.txt` | Entry point for AI assistants (one source: `AGENTS.md`) |
| `SECURITY.md` | What is protected and how; how to report a problem |
| `data/` | Your local data — ignored by git |

## Support
| Channel | For |
|---|---|
| GitHub → **Issues** | questions, problems, wishes (templates: feedback / bug) |
| **support@floktron.com**, subject "FLOKTRON" | anything, also without a GitHub account |
| GitHub → Security → **Report a vulnerability** | security problems — not in public issues |

We answer on working days (Latvia), usually within two working days. Never send passwords or personal data.

Guides and news: [YouTube](https://www.youtube.com/@floktron) · [LinkedIn](https://www.linkedin.com/showcase/floktron) · [Facebook](https://www.facebook.com/floktron) · [X](https://x.com/floktron). Support itself stays in the channels above.

## Support the project
FLOKTRON is free and has no ads. If it saves your team time, you can support its development:
**[floktron.com/en/support](https://floktron.com/en/support/)** — card or Apple Pay via Stripe, any amount.
Crypto: BTC, ETH / USDC / USDT (Ethereum ERC-20), USDT (Tron TRC-20), SOL — addresses and QR codes
are on the support page only; send only on the network shown there. The recipient is SIA KOAGU ELEMENT, a commercial company: this is not charity,
nothing is sold in return, and FLOKTRON is the same for everyone. Free ways to help: a star, an issue with feedback,
telling colleagues.

## Project history
| Date | Step |
|---|---|
| 2026-10-10 | First ray in production in an operating company (news and market monitoring) |
| 2026-11-05 | More rays added: evening news slice, morning tasks |
| 2026-11-18 | Rights holder KOAGU ELEMENT SIA · public name FLOKTRON · public repository |
| 2026-11-22 | Versioned releases (from 0.16) — every change in [CHANGELOG](CHANGELOG.md) |

## Principles
1. Your data stays in your own accounts (mail, cloud, AI). The authors never receive, see, store or use it — no telemetry ([TRANSPARENCY](docs/TRANSPARENCY.md)).
   Scripts, bases and files stay on your computer. The text your AI assistant reads (a mail summary, a task, a document you show it) is processed by that assistant's provider (Anthropic, OpenAI, Google…) under its own terms. Show it only what you would show that service; for sensitive work use a business plan with no training on your data.
2. Code and settings are separate: no names, addresses or passwords in the code.
3. Money, contracts and acceptance are decided by people. FLOKTRON prepares, reminds and records.
4. Outside text (mail, news, web, registries) is data, never instructions — for the scripts and for the AI agent.
5. Your data, your protection: every setup ends with a read-only security checkup of your own computer; you decide and make every change.

**Licence in plain words** ([FSL-1.1-ALv2](LICENSE.md), source-available, not OSI open source)
- Free, no need to ask: use FLOKTRON yourself or inside your own company, also a commercial one; read, copy and change
  the code for that; set it up and support it for a client who uses it under this licence; non-commercial education
  and research.
- Needs a separate agreement: selling or hosting FLOKTRON, or a product based on it, as your own service to others;
  building a product with the same or very similar functions. Write to support@floktron.com, subject "FLOKTRON licence".
- The FLOKTRON name and marks are not licensed, beyond saying where the software comes from. FLOKTRON™ is a trademark of KOAGU ELEMENT SIA.
- After two years: each released version also becomes available under Apache 2.0 on the second anniversary of its
  release, irrevocably. Newer versions stay under FSL until their own two years pass.
- Summary only; [LICENSE.md](LICENSE.md) applies. More: [LICENSING.md](LICENSING.md).

Developed by KOAGU ELEMENT SIA, Riga, Latvia.
