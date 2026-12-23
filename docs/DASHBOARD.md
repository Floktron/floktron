# Dashboard — the whole system on one page

`data/dashboard.html` — open it by double-click on the computer, or from your cloud folder app on the phone
(put FLOKTRON's `data/` in iCloud / Google Drive / OneDrive, see [STORAGE](STORAGE.md)).

- **Works offline and sends nothing**: no internet, no outside fonts or scripts, a strict Content-Security-Policy;
  every text from your data is escaped.
- **Always fresh**: `scripts/run.py` rebuilds it after every run (collect, morning, news, …); the page re-reads itself every 15 minutes.
  Build by hand: `python3 scripts/run.py dashboard` (or `python3 scripts/dashboard.py`).

## Icon on the desktop — open the dashboard with one double-click
`python3 scripts/desktop_icon.py` puts a FLOKTRON icon on the desktop: on a Mac `FLOKTRON.app`, on Windows the
shortcut `FLOKTRON.lnk`, on Linux `floktron.desktop` (also in the applications menu). Double-click it: the dashboard is
rebuilt from the latest data and opens in your default browser. Nothing is downloaded, nothing keeps running, no admin
rights. `--remove` takes the icon away; moved the FLOKTRON folder — run the script again. On a Mac, the first time only:
if the Mac asks, right-click the icon → Open → Open. The page itself also shows the FLOKTRON mark in the browser tab.

## The desk — act on the dashboard
`python3 scripts/desk.py --open` (0.56) — the same page at **http://127.0.0.1:8765**, only on this computer, with:
- **✅ done / ⛔ not needed** on open tasks and on mail that waits for you. The item leaves at once; «undo» next to it.
  It stays gone (0.99.30): each time the desk serves the page it reads the presses again, so reloading the page or
  restarting the desk before the next dashboard run does not bring a decided item back. The mail, the calendar, the
  notes and the sheets keep everything — only the line on the page goes.
  A press is one line in `data/task_actions.jsonl` (like a Telegram button, by «desk»): `tasks_tidy.py` sets the task
  Done / Cancelled on the next run, `mail_watch.py` closes the letter; the page itself hides pressed items at once.
- **One standard for every line (0.99.36)** — on the desk every line of a list block has ✅ done / used, ⛔ not needed,
  💤 later (tomorrow, 3 days, a week — it comes back by itself) and 📌 pin. A decided line leaves the page whole; «undo»
  is offered for 8 seconds, and «📅 Day journal» in «Needs your attention» shows what was decided on each of the last
  14 days, with «bring back». Only the page changes — the sheets, the mail and the news sources are not touched.
- **Systems in blocks (1.0.5)** — the rows of «🩺 Systems» stand in blocks by meaning: «Mail and tasks», «News and
  channels», «Your sites», «The program itself». The blocks fill the width of the page. With rows of one kind only (a
  fresh install) the list stays plain, as before.
- **«🔧 How to fix» (1.0.5)** — a yellow or red row of «🩺 Systems» opens in place: what happened, what to do, and the
  text of the error to copy for the one who helps you (a click selects it whole). A green row has none; the row goes
  away by itself when the next check passes.
- **System lines (0.99.70)** — a yellow or red line of «🩺 Systems» has the same ✅ / ⛔ / 💤. A marked line stays in
  the list, grey, with «✅ noted — waiting for the next check», and leaves «Needs your attention» and the counters. It
  turns green by itself when the check passes again; a new state shows as a new warning.
- **🗂 Departments (0.99.61)** — what the people of a department sent the bot ([TELEGRAM.md](TELEGRAM.md#departments-09960-09961)),
  one block per department, at the top of the grid: new, today, 30 days, the pictures. Per item ✅ taken, ⛔ rejected,
  💤 later, 📌 in work, ↩ no mark, «💬 Task» (your words into the crew's conversation of the team chat) and «🏗 To a
  site» (a passport entry with the picture); «✓ Seen» per department. The same on the manager's phone (`/m/dept`).
- **🐞 Debuggers (0.99.56)** — what a manager or a trusted debugger sent the bot (screenshots, notes; the review queue
  below in [TELEGRAM.md](TELEGRAM.md#the-review-queue-099)) is one folded block in «System» (📌 brings it to Home):
  📌 In work, 🆕 New, 💤 Put off, ✅⛔ Decided. A line opens a window with the pictures, the note and the assistant's
  review. Per item: ✅ fixed, 📌 in work, ⛔ rejected, 💤 put off (tomorrow, 3 days, a week), ↩ new again, and
  🔎 «is it fixed already?» — the question goes to the review queue and the bot starts the assistant now (same limits).
  «🛠 A task for the assistant» writes `data/debug_tasks/dbg-N.md` (everything sent is marked as data) and copies one
  line for the chat with your own assistant; «✉️ Ask FLOKTRON» shows a text for support@floktron.com without the
  pictures, with e-mails, phones, IBANs, links and long keys cut out — nothing is sent by itself. New items, answers and
  presses made on the other screen (desk ↔ phone) appear without a reload; an answer that came is marked «🆕 answer». The same block is on the manager's own phone page (`/m/dbg`, a card on /m), bigger buttons.
- **Theme, collapsing, fresh by itself (0.99.57)** — at the bottom left «🌓 As the computer → ☀️ Light → 🌙 Dark»: the
  page's own dark rules are switched on or off, the choice stays in this browser. «▸ Collapse all / ▾ Expand all» next
  to «↺ as it was», and ▾ / ▸ on the title of every block: a collapsed block is only its title, easy to drag. A list of
  more than 6 lines shows 5 and «▸ Show all · N» (the choice is kept per block). In dark mode every text meets WCAG AA.
  Once a minute, when nobody has touched the page for 15 s and no field or window is open, the desk asks for the page
  again; only if a list changed is it shown again at the same place, the new lines lit up. The page's own full refresh
  is once an hour instead of every 15 minutes.
- **📌 A pin leads to its place (0.99.57)** — every pinned line says «↗ <block>»; a click opens the block's section,
  unfolds it and lights the line up, where ✅ / ⛔ / 💤 are at hand.
- **📍 People on sites (0.99.57)** — with place requests on ([WORKTIME](WORKTIME.md#confirm-place--one-point-on-request)) and
  sites, the section «Sites and people» has one block: a folded line per open site with who is on shift, check boxes,
  «🔴 Urgent», «📍 Ask the marked» and the site's report; one search for every site when there are more than 5 people.
  The requests go in the manager's name, only from this computer with the desk token; the block refreshes itself once
  a minute while nobody uses it.
- **Numbers on the tabs (0.99.36)** — a tab counts the lines with a yellow or red dot; Home also counts every line of
  «Needs your attention». «🔔 Waiting for you: N» under the tabs shows what the total is made of and, on a tab, the
  counted lines themselves. The app icon and the window title show the same number. A device signal writes the number it had when
  it was sent; the open panel puts the current number back every 30 seconds (0.99.85).
- **Needs your attention leads to the place (0.99.36)** — every line there is a link: it opens the section and the block
  it is about and lights up the lines (a ray that did not answer, the invoice, the letter, the team chat, the sites).
  **A ray opens its breakdown**: click a ray tile and you see who answered the last letter and in what role (the ray's
  «Team lead e-mail» = ray lead; otherwise the role from «Team»), when, what they wrote with «Cannot» or «Question»
  (without the quoted letter and the signature), the tasks of that letter, and the person's team with its sites. A lead
  who cannot or asks comes first in «Needs your attention» and red; a team member's answer stays a warning and goes
  the usual way (the escalation to the lead). Tasks can carry a site: add a column «Site» to the Tasks sheet and the
  breakdown shows it next to each task. Read only — nothing is written or sent. In the plain file (no script) the
  links work too; a ray opens its breakdown below the tiles.
  A ray whose last letter is more than 7 days old, with nothing open and no «Cannot» / «Question», is faded and says
  «last letter N days ago» (0.99.85), so the current rays stand out.
- **Own order** — drag a block by its title; **📌** — pin any item into the block on top. Kept in `data/desk_layout.json`;
  «↺ as it was» resets.
- **No hint line (1.0.2)** — the line under the header no longer explains the marks (✅ done, ⛔ not needed, 📌 pin on top;
  on a block 📌 shows it on Home too, ⋯ hides or moves it; a block is dragged by its title). They are described here; the
  line keeps only its links — «↺ as it was», «collapse all», «expand all».
- **Sections as tiles (1.0.2)** — the row of sections is a row of tiles, as on the phone: the mark, the name and, in the
  corner, the number that waits. On a narrow window the tiles stand three in a row.
- **Sections (0.61)** — the blocks are grouped into tabs, so you do not look through one long page:
  🏠 Home (needs attention, coming up, numbers, your pins) · 🏗 Sites and people (team chat, sites, cameras, work time,
  rays, tasks, voice) · 💶 Money and clients (invoices, new clients, connections, partners) · ✉️ Mail and channels
  (mail, meetings) · 📡 Market and news (radar, supply chain, posts) · ⚙ System · ▤ Everything (all blocks on one page,
  as before). The number on a tab is how many items there wait for you. On every block: **📌** — show it on Home too
  (it stays in its own section); **⋯** — hide it or move it to another section. A hidden block is a line «Hidden: …» at
  the bottom of its section — one click brings it back. Nothing is switched off by default; you choose what you keep
  in sight. Kept in `data/desk_layout.json` with the order; «↺ as it was» resets all of it. The map of blocks is
  `scripts/sections.py` (a new block that is not in it shows on Home). The plain file has no script, so it stays one page.
  **✏ Section names (1.1.26)** — under the tabs: the company's own word for each section (up to 24 characters, one
  line); an empty field brings the usual name back. Kept with the layout (`names` in `data/desk_layout.json`).
- **👥 Team (0.65)** — a button in the header: the people, «➕ Add a person» (name, role, team, reports to, phone,
  e-mail, @username), ✏️ change, a one-time bot invite and a ready message with both links to copy, 🔗 a new link,
  ✖ take out. Nothing is sent by itself. [TEAM.md](TEAM.md).
- **🎙 Meetings (0.73)** — a window in «☰ Sections» (☆ pins it into the header) and the block «🎙 The meeting is over» (`scripts/meeting_notes.py`,
  off until `meeting_notes.enabled: true`): the captions, transcript or chat that Zoom, Teams or Meet let you save become
  one card with the result, links, questions, deadlines and draft tasks; ✅ done · 📌 pin with a day · 🗒 to Notes ·
  🗄 archive · 🗑 delete for good; 📤 send a task to a person's own channel. [MEETING_NOTES.md](MEETING_NOTES.md).
- **Notes (0.62)** — the block «🗒 Notes» (`scripts/notes.py`; section Mail and channels, 📌 brings it to Home).
  Paste text you copied from a letter, a web page or a photo (the phone reads the text in a photo; you copy it) and
  press ⌘/Ctrl Enter; mark where it came from; write a **draft letter** (To, text) and copy it or open it in your mail
  program; **#tags** become filters; **search** looks through the notes and the archive; 📌 keeps a note on top.
  Up to 5 000 characters a note — a longer paste becomes linked parts «1/2», «2/2». Kept apart from the work data in
  `data/notes/` (`notes.json`, at most 500 in use); a note not opened for 90 days moves to `data/notes/archive/<year>.jsonl`
  by itself, search finds it there, one click brings it back; **🗑** (0.65) deletes a note for good — in use or in the
  archive, after a question; the text is really removed from the files. The texts are
  never in the dashboard file and come only with the desk token, so the page stays fast however many notes there are.
  **Translate** a note or a draft (text typed in transliteration becomes Cyrillic with «Russian»): by default nothing
  leaves the computer — the text is copied with a request «translate into …»
  for your AI assistant. A translation service can be switched on: `notes.translate: deepl` in config.yaml and the key
  with `python3 scripts/secret_store.py set FLOKTRON_DEEPL`; then only the text of that note goes to that service and the
  answer becomes a new note next to it. Read the service's own terms first: some free plans may keep the texts;
  for business letters choose a plan that does not. A move archive for a new owner (`--handover`) leaves the notes out.
- **🔄 Restart the bot** (0.68.3; since 0.69 in «⚙») — shown only when the Telegram bot runs on this computer
  (`data/bot.pid`). One confirmation, then the desk leaves one request file `data/bot_restart.request`; the bot takes it
  between two batches (within about a minute), finishes the voice notes in the queue and leaves, the service starts it
  again and it reads config.yaml anew — the same as `/restart` in Telegram, and also only with `telegram.restart_ok: true`
  ([TELEGRAM](TELEGRAM.md)). The desk never stops a process itself.
- **🔄 Restart the desk** (0.68.3; since 0.69 in «⚙») — always there. Away from this computer (0.82): the manager's `/desk`
  in the Telegram bot, after «Yes», leaves `data/desk_restart.request` and the desk takes it ([TELEGRAM](TELEGRAM.md)). One confirmation, then the desk starts itself again with
  the same code and settings and the page reloads by itself (about 10–30 seconds). Both buttons answer only on this
  computer (127.0.0.1, the host and origin are checked) and only with the page's own key (`data/.desk_token`, owner-only);
  the request carries no command — the desk only runs its own file again.
- **The header in groups** (0.69, `scripts/header.py`) — the header reads like any program, however many buttons come later:
  `[logo] [pinned ☆ …] ····· [☰ Sections ▾] [⚙ ▾] updated`.
  **Pinned** — what you use every day, up to 5 («👥 Team» to begin with): drag one onto another to swap them, drop one
  on «☰ Sections» to take it out of the header. **☰ Sections** — every window («👥 Team» …) and every section tab of the
  page; **☆** pins it into the header, ★ takes it out. Since 1.1.26 the list is in blocks — one block per section with
  its own windows under it («👥 Team» under 🏗 Sites and people, «🎙 Meetings» under ✉️ Mail and channels), the other
  windows in a block of their own; a block folds with ▾/▸ and stays folded (`fold` in `data/desk_header.json`). **⚙** — the system: «🔄 Restart the desk», «🔄 Restart the bot»
  (when the bot runs here), the state (version, bot, when the dashboard was built) and «↺ The header as it was»;
  ⌘, / Ctrl , opens it where the browser lets the page have that key. A narrow window hides the pinned buttons that do
  not fit — they stay in «☰ Sections», the header stays one row. The menus add no action: a row presses the same
  button, with the same key of the page and the same question. A button of your own (a link, a command) cannot be
  added here. Kept in `data/desk_header.json` — two lists of button names, checked by the desk before it is written —
  so the header is the same in every browser on this computer.
  **The header stays on top** (0.88.4): scroll down a long page and the row of buttons stays where it is — «🔄 Restart
  the desk» in «⚙», «👥 Team», «☰ Sections» are one click away; the blue band under it scrolls with the page, the
  section tabs stand right under it and the menus open under it. In a narrow window the subtitle and «updated» are
  left out of the row and the buttons get smaller.
- **Your own buttons and groups** (0.71) — «⚙ → My buttons and groups» (also at the bottom of «☰ Sections»): a manager
  adds the links the company opens every day — the bank, the accounting portal, a shared table. A button is an icon,
  a name, an **https:// address** and, if you like, a group; the groups appear in «☰ Sections» under their own
  headings, **☆** pins a button into the header, drag changes the order, up to 30 buttons. A press opens the address
  in a new tab that has no way back to the desk. **A button of your own can only open a page** — it cannot run a
  program, a command or a file, and it cannot press anything on the desk; the system actions stay the built-in ones in
  «⚙». The desk checks every address before it is written: https only, a real site name (not a number address, not
  this computer or the office network), no login inside the address, no odd ports. Kept in the same
  `data/desk_header.json` (`own`). FLOKTRON does not open, read or check the pages themselves — what is behind a link
  is the choice of the person who adds it.
- **In the Dock / taskbar with the FLOKTRON mark**: Safari → File → Add to Dock; Chrome / Edge → Install app.
  The desktop icon (above) opens the desk when it runs.
- **Start with the computer**: `python3 scripts/desk.py --install` (macOS LaunchAgent, Windows Startup, Linux autostart);
  `--remove` stops it.

What it does not do: it is not reachable from the network or the phone (for the phone — the person page,
[CHANNELS](CHANNELS.md)); it does not write the base itself; no other presses than task and mail.
Protection: Host and Origin checked, a press needs the token inside the page (`data/.desk_token`, owner-only), a strict
Content-Security-Policy that lets only the desk's own script talk only to the desk. The plain file keeps its policy:
no script at all.

A supply chain signal opens in both: the whole text, the sources, the link to the news, «more news on this, 7 days»,
the same object over the 14 days before; «All measures» shows every price with the change for a day and 5 days.

## What you see

**The line on top (0.63).** Above everything, at most one line about FLOKTRON itself: a new version is out (grey, ✕
hides it until the next one); a security update that concerns YOUR version (amber or red — it stays until you update,
on the desk only «remind tomorrow»); or «updated» (green, for a day). Worked out on this computer from the daily check
of releases — see [UPDATES.md](UPDATES.md#security-updates-063).

**The core line (0.75).** Under it, one amber line when the files of the program differ from the release, red when
the list of the release itself does not match GitHub; the rows of the daily check stand in «🩺 Systems» — see
[CORE_GUARD.md](CORE_GUARD.md). The dashboard checks nothing itself: it reads `data/health.json`. On the desk a click on this line opens «⚙ → ↩ As it was» (0.76, [RESTORE_POINTS.md](RESTORE_POINTS.md)): saved points of your settings, and the files of the core that differ.

| Block | From |
|---|---|
| Ring N/M + chips — which parts work | `data/run.log` (last run and exit code of each job), Telegram channel watch |
| Needs your attention | failed or late runs, overdue tasks, questions from people, deadlines within 3 days |
| Coming up | open consultations with a deadline (radar) |
| Online meetings — date, time, service, the official join link in full, ID and passcode; a trick link only as a red warning | `data/meetings.json` from `scripts/meeting_links.py` (your calendar + invitation letters, [MEETINGS](MEETINGS.md)); a meeting within the hour also goes to the top of *Needs your attention* |
| Rays — who confirmed today's tasks | sheets Rays / Tasks / Receipts of `floktron_base.xlsx` (test rays are marked) |
| Work time — at work now, hours today and this month, overtime, night, weekend, what to check | `data/worktime.jsonl`, marks from the bot ([WORKTIME](WORKTIME.md)); no end mark or a start far from the site also goes to *Needs your attention* |
| Site cameras — online / no fresh frame, the latest frame, a button to open the camera; public webcams only as marked *examples* (link) | `config.yaml → cameras`, frames from `scripts/cameras.py snap` in `data/cameras/` ([CAMERAS](CAMERAS.md)); a camera without a fresh frame also goes to *Needs your attention* |
| Sites — the name, the stage, the date the warranty or the keeping of the conversation ends, entries in the passport and proposals waiting; never the text of an entry | `scripts/sites.py` ([SITES](SITES.md)); off unless `channels.sites.enabled` |
| Partners and profile — our open-data facts with their date, the names of linked companies and the date of their card, open investor links (until, opened N×); never a key | `scripts/partners.py` ([PARTNERS](PARTNERS.md)) |
| Open tasks · answers for 14 days | Tasks, Receipts |
| Voice reports · audio summary player | `voice_reports.xlsx`, `pulse_*.m4a` ([VOICE](VOICE.md)) |
| Connections — name, term, areas given, answer lines waiting (0.60); never data or keys | `scripts/connections.py` ([CONNECTIONS](CONNECTIONS.md)) |
| Invoices → accounting | sheet Invoices ([INVOICES](INVOICES.md)) |
| Mail waits for you — waiting for you, starred without an answer, messages in 7 days, up to 10 rows | sheet Mail ([MAIL_WATCH](MAIL_WATCH.md)); a confirm / reply older than a day also goes to *Needs your attention* |
| New customers: why now — new prospects, priority 1, up to 6 rows with the reason and the town | sheet Prospects in the radar base ([PROSPECTS](PROSPECTS.md)) |
| Posts today · radar signals · supply chain | `floktron_content.xlsx` Plan, `floktron_radar.xlsx` Signal_feed / Watch_log |

Language follows `company.language` (en, ru, lv); colours follow `colors.main` / `colors.ok`.
The page holds your internal data — do not publish it on the web.
