# Changelog

History of FLOKTRON. Newest first.
Every change in this repository is also a git commit with date and description — the full archive.
Project started 2026-10-10 (first ray in production in an operating company); public since 2026-11-18.

## 1.1.36 — 31.12.2026 · What waits is on top of every list; one letter stays one letter
Block: Order and protection, Channels, Money and documents
Security: important — corrections of the page guard, of answers by letter and of the supplier invoices page; for everybody who uses team pages, invoices or answers by letter; update to 1.1.36; affects 0.1.0–1.1.35
- **Order of lists** ([docs/SITES.md](docs/SITES.md)) — receipts, supplier invoices, the weeks of the crew, sites and the passport of a
  site: what waits for a decision is on top, longer than three days is red and first; three items of a group are seen, «More · N» opens
  the rest; what is finished is folded at the bottom. A line does not repeat the name of its group; a receipt says for what and for which
  site. In «Accounting» receipts are grouped by their state. Who may see what did not change.
- **Shorter pages** ([docs/TEAM.md](docs/TEAM.md)) — pages, notices and letters carry the matter only; explanations are in the guide at the
  bottom of each page; «nodes» are now «groups». Rights and data do not change.
- **One letter stays one letter** — the connection to the mail server breaks while a letter is on its way: it is not sent a second time,
  the log says so. A letter that surely did not go out is tried again, and one refused address no longer holds the letters of the others.
  The same holds for reminders to buyers after an offer.
- **Answers by letter** — «+-» above, below or around our letter is not read as «accepted»; a very long line is read quickly.
- **The same Wi-Fi** ([docs/CHANNELS.md](docs/CHANNELS.md)) — the open page of a person who was switched off no longer makes everybody behind
  the same address wait. The person still sees nothing new.
- **A copy without access** ([docs/MOVE.md](docs/MOVE.md)) — `python3 scripts/move.py pack --no-access` for a copy kept elsewhere: people,
  roles and work are in it; page links, phone keys and open invitations are not. Unpacked on a computer in use, it leaves the links and
  phones there as they are.
- **Change of managers and of the bot** — another Telegram bot while a change of managers waits: the earlier managers are asked again by the
  new bot, and the 24 hours start anew.
- **The plan** ([docs/ROADMAP.md](docs/ROADMAP.md)) — written anew: the idea, what works today and what is being worked on.
- **Tests** — no test asks anything outside the computer it runs on.
- **Correction** — README no longer gives the numbers of automatic runs, letters and answers: the counts in the earlier versions were not
  correct.

## 1.1.35 — 28.12.2026 · Security: checks of payees, devices and confirmations; to know before the update
Block: Order and protection, Channels, Money and documents
Security: important — stricter checks of supplier accounts, new devices, answers and the settings of the confirmation; for everybody who uses invoices, receipts or team pages; update to 1.1.35; affects 0.1.0–1.1.34
- **To know before the update**
  - **Suppliers** ([docs/INVOICES.md](docs/INVOICES.md)) — automatic trust is checked once against your bank statements; some
    suppliers are asked about again with their next invoice. What a person confirmed stays. A document that names several accounts,
    one of them unknown, waits for the manager.
  - **Devices** ([docs/CHANNELS.md](docs/CHANNELS.md)) — once the manager has a device with Face ID or a fingerprint, new devices
    of the team are allowed on the manager's page, no longer in Telegram.
  - **Confirmation** ([docs/ACTION_GATE.md](docs/ACTION_GATE.md)) — a weaker setting in `config.yaml` waits for the manager's «yes»:
    `python3 scripts/action_gate.py --accept`. The earlier managers are told at once and reminded; their «No» stops the change.
    Without an answer a new list of managers comes into force after 24 hours. The program needs the right to write in `~/.floktron`.
  - **Receipts** ([docs/RECEIPTS.md](docs/RECEIPTS.md)) — an amount raised after the confirmation is confirmed again.
  - **Copies and receipts** ([docs/MOVE.md](docs/MOVE.md)) — the weekly copy and the archive of a move held no receipts and no
    photos of them. Archives made before 1.1.35 do not have them: make a new copy after the update.
  - **Hours** ([docs/WORKTIME.md](docs/WORKTIME.md)) — a lead sees the hours and the places only of the people who report to them directly. If
    somebody else has to see them, change «Reports to» in «👥 Team».
  - **Names of groups** — a team lead cannot give a group the name of a site or of a conversation that has messages; the manager can.
- **Heavy and damaged files** — a PDF is read by a separate short program; long pages, letters and files do not hold the work of
  the others; a damaged base closes its own section only.
- **Attachments** — a file that is only named .pdf is not saved: the row of the letter says so, and the payment stays without a document.
- **Passwords** — the mail password, the calendar link and the backup password can be kept in the system store on Windows and Linux too.
- **Files on disk** ([docs/DATA_AT_REST.md](docs/DATA_AT_REST.md)) — each base is written anew once after the update; the records stay.
- **Settings of a conversation** ([docs/TEAM_CHAT.md](docs/TEAM_CHAT.md)) — one ⚙ at the end of the top line of every conversation: who
  sees it, the time of keeping, strict mode, the archive and clearing. Who may do what did not change.
- **An open shift stops at midnight** ([docs/WORKTIME.md](docs/WORKTIME.md)) — `worktime.midnight`: without «End» only the working time by
  the contract counts, from–to. One «Company schedule» in «👥 Team» for all (start, end, working days, lunch); a person has only what differs. A shift after midnight begins with a new «Start»; a night shift by the contract goes on.
- **«Change hours»** — the person sends hours for a day until the week is approved; the lead or the manager accepts or rejects them.
- **Pages of hours** — the day, the time and the hours only. The lunch by the contract, extra hours and the hours to pay are columns of the
  month table for the accountant; the reason of a correction is in the journal.
- **Texts of the pages** — shorter: the state, the data and the buttons. The explanations are in «📖 Guide» at the bottom of each page, in
  three languages; the desk of the office computer has one too.
- **Hours of a person switched off** ([docs/TEAM.md](docs/TEAM.md)) — the lunch and the accepted extra hours stay in the month table, the weeks
  not approved yet are approved in «Team week», and the question before the switch-off names these hours. A new person of the same name, and a person who gets the same phone or Telegram, start with hours of their own; who comes back from the archive has the earlier hours again. The same holds for the places a person sent and for «requests outside my shift»; the page link, the notices and the devices of a person who was removed never open for a later person of the same name.
- **Hours and places of others** ([docs/WORKTIME.md](docs/WORKTIME.md)) — the hours, the start and end marks and the places of a person are
  seen by the person, by the lead the person directly reports to and by the manager and the accountant for their work. Before, leads
  higher up the line saw them too.
- **One Telegram, one person** — an invitation is not accepted from a Telegram account that already belongs to somebody else in the team.
- **A new link closes the old access** ([docs/TEAM.md](docs/TEAM.md)) — a new link, «Not me», «Leave everywhere» and a device switched off also stop
  the notices on the earlier phone and the unused invitation to the bot.
- **«👥 Team» as cards** ([docs/TEAM.md](docs/TEAM.md)) — the name, the work and the lead; «Change» and «Switch off»; one «New link» with a QR code.
- **Texts checked against the program** — `scripts/README.md` still said that Outlook does not work yet; Outlook and Microsoft 365 work since
  1.0.1 ([docs/OUTLOOK.md](docs/OUTLOOK.md)). The same check corrected `templates/README.md`, the roadmap and four other pages. A test now
  compares the files, links, switches and settings named in the documents with the program.
- **Date and time fields on iPhone** — they no longer reach past the edge of the screen.
- **The country of the company as a word** — «Latvia», «Latvija», «Латвия» in `config.yaml` count the public holidays like «LV», and a receipt from home is not marked as one from abroad; a country
  whose holidays are not known is named to the manager under «Company schedule».
- **A plain reply to the morning letter** — read by the person's own words, without the letter quoted or pasted around them. «Accepted» needs a word
  of consent («+», «ok», «accepted»), a refusal or a question is recorded as such, and in a report the lines that say something plain are recorded.
  Anything else is «Not clear»: the tasks stay as they are and the team lead gets the text. An automatic holiday notice is not an answer.
- **Tasks put off** — before a card is shown again, its source is checked: what is solved meanwhile is not shown; what cannot be checked is.
- **A copy that is not whole says so** ([docs/MOVE.md](docs/MOVE.md)) — a base that cannot be read, or a working folder outside
  `data/`, is named, and the manager gets one message; before, the copy said «ready». A base that disappeared and was started anew is
  reported too, and older archives stay until the manager settles it (`move.py accept`).
- **Photos after a move** ([docs/MOVE.md](docs/MOVE.md)) — `unpack` now puts back the photos and files of the sites and the chat too.
  Before, only the bases went back. The older archives hold these files; how to take them out is in the document.
- **Move and backup** ([docs/MOVE.md](docs/MOVE.md)) — the archive is made also when `config.yaml` has numbers as keys, such as the ids in
  `telegram.users`; before, `move.py pack` stopped with an error and no archive was written.

## 1.1.34 — 26.12.2026 · Security: a mailed reply counts only when the mail server confirmed who sent it; changing keys of private messages; one page of a receipt
Block: Order and protection, Channels, Money and documents
Security: important — a reply to the morning message with the right address in «From» was accepted also when the mail server had
checked nothing, so whoever knew a person's address and the subject could answer in their name; who: companies that read the
replies to the morning letters; affects 0.8.0–1.1.33; what to do: update to 1.1.34.
- **Who sent the reply** ([docs/LOOKALIKE.md](docs/LOOKALIKE.md) → Who really sent the reply)
  - **What** — the reply changes a task only when the company's own mail server confirmed the sender: `dmarc=pass`, or a DKIM
    signature or SPF pass of the same domain. A pass of another domain and results that came with the letter itself do not count.
  - **Not confirmed** — a line in «Receipts», nothing changes, and the manager gets one letter per run, without the text of the
    reply. A failed check is refused as before.
  - **To know before the update** — if your mail server writes no check results, or a person's domain has no DKIM / SPF, replies by
    mail stop counting: the person answers on their page, or `mail.unchecked_sender: accept` returns the old behaviour. Letters
    inside one company on Microsoft 365 are recognised (`mail.provider: outlook`).
  - **The limit** — a stolen mailbox passes every check: whoever has it can answer for that one person, not for others.
- **A new device** ([docs/CHANNELS.md](docs/CHANNELS.md)) — the manager gets the «new device» line whichever page of a person's link
  is opened first. Before, a device that opened the chat page first saw only the sign-in screen, and the line came when it opened
  the first page. One line for one device, as before.
- **Private messages: changing keys** ([docs/TEAM_CHAT.md](docs/TEAM_CHAT.md#private-conversations--how-the-encryption-works-and-its-limit))
  - **What** — a device makes a new key every 7 days, when the page is opened, and signs it; the old one is erased from the device
    one day after the time limit of the conversations has run out. A key that does not pass the check is not used and the page
    says why. People press nothing.
  - **Files** — a private message with a file now goes with the time limit of its conversation; `dm_days` above 30 counts as 30.
  - **The limit** — a device not opened for months changes its key only when it is opened again; messages written before the
    update stay under the earlier key until they are deleted; after a return to 1.1.33, messages written meanwhile do not open.
- **Receipts** ([docs/RECEIPTS.md](docs/RECEIPTS.md))
  - **One page of one receipt** — a notification, a line in «Today» and «🧾 Open receipt» open that receipt: the photo, large
    buttons, the whole way with days and times, and «💬 Write», from where «← Back» returns to it. After a closed sign-in the
    same receipt opens. A list or a receipt meant for others is not shown: the person sees their own receipts.
  - **Once more** — a declined receipt can be handed in again until the end of that month and is marked in red; the second refusal
    is final, the receipt stays in the archive. The manager decides at any step; «Decline» is on the manager's page only.
  - **The date on the receipt** — receipts of this month and the one before are taken (`channels.receipts.past_months: 1`, `-1` =
    no limit). The form asks whether the date matches, and whether a receipt like a declined one is the same one.
  - **Personal purchases** — not taken, and the guide says so. Food counts as personal and is no longer among the default kinds;
    `food` in `channels.receipts.categories` brings it back.
  - **The total** — when the price and the sum of one item stood in one row, that price could pass for the total. Now an amount
    counts as repeated only in two different rows, the tax is looked for with the rates printed on the receipt, and when the total
    was not read, the person is not stopped. Photos are read again when a receipt is opened.
  - **An amount sent again** — with `explain: true` an amount above the total, sent again as it is, came back to the person for an
    explanation. Now it goes to the one who decides, with the mark; any other mismatch still waits for an explanation.
  - **Fuel** — when the word is unreadable, fuel is known by litres × price per litre = an amount of the receipt.
- **Pages on the phone** ([docs/CHANNELS.md](docs/CHANNELS.md)) — one «← Back», which returns to the page the person came from;
  the first page is «🏠 Today» everywhere; the week before and after are two large keys; «Still at work?» stands at the working
  time and goes away once it is answered or the day ends.
- **«📖 Guide» at the bottom of every page** ([docs/CHANNELS.md](docs/CHANNELS.md)) — closed until it is pressed: how this page works, for
  this person's role, in EN, LV and RU. «📋 Copy for the assistant» copies the text for one's own AI assistant; nothing from the page
  itself goes with it. A conversation, printing and the sign-in screens have none.
- **Words** — the pages and notifications give the state, the data and the buttons, in plain and polite words; explanations stand in
  «📖 Guide». In Latvian and Russian people are addressed with «jūs» / «вы» everywhere. The rules have not changed.
- **Not tried** — the mail check on live mailboxes of Gmail and Microsoft 365; these pages on real phones.
- **Tests** — test_sender_check, test_new_device_any_page, test_chat_key_change, test_receipts_again, test_receipts_history,
  test_receipts_link, test_receipts_month, test_receipts_page, test_back_button, test_ask_and_back,
  test_page_guide (new), test_receipt_photo (more).

## 1.1.33 — 24.12.2026 · Security: letters only inform, one mailbox answers for one person; the sign-in stays when the program restarts
Block: Channels, Order and protection
Security: important — whoever could open a person's mailbox could answer a task from a button in a summary letter without
the sign-in of the page, and from the mailbox of a lead or the manager could answer the morning message for other people;
who: companies that use the e-mail channel or read the replies to the morning letters; affects 0.8.0–1.1.32; what to do: update to 1.1.33.
- **A letter no longer decides anything** ([docs/CHANNELS.md](docs/CHANNELS.md) → Letters only inform)
  - **Why** — a button in a summary letter worked without the sign-in of the page, so whoever could open a mailbox could
    also answer in that person's name.
  - **What** — a letter has a link «Open on my page» instead of buttons: the answer is given there, after the usual
    sign-in. The link carries no key and no signature. Buttons of older letters answer 410 and record nothing.
- **One mailbox answers for one person** — a mailed reply to the morning message counts only from the person's
  own address. The team lead and the manager answer for others on their page.
  - **To know before the update** — if a lead or the manager answered by mail for somebody else, such replies are now
    recorded as «Unknown sender»; `mail.lead_may_answer: true` returns the old behaviour. A person on the e-mail channel
    without a public page address answers on the page in the office network or in Telegram.
- **The sign-in stays when the program restarts while a phone comes back** — the page got an error or its one-time line was
  gone with the old process, and it asked for Face ID again; the manager could get a false line about a sign-in without
  its device key. Now the page tries again every 3 seconds for up to 2 minutes, and a line lost in a restart raises no
  alarm. A wrong key against a live line is refused and reported as before; the sign-in times are unchanged.
- **Tests** — tests/test_reply_buttons.py (4 new), tests/test_channels.py (2 rewritten), tests/test_device_bound.py (3 new).

## 1.1.32 — 24.12.2026 · a page left open during an update renews itself; questions on the page itself; a signal about a new receipt; the sign-in no longer closes while you write
Block: Channels, Money and documents
- **Why** — the page of tasks brings new cards in without a reload. After an update of the program a page that was still
  open got cards of the new version, while its own code was the old one: a button of a new kind did not answer.
- **What** ([docs/CHANNELS.md](docs/CHANNELS.md)) — the page knows the version of its code and compares it in the check
  once a minute and on coming back to the app. Another version — the page reloads; while the person taps, writes or has
  an open field, it shows «🔄 Something new — show» instead. Pages opened before 1.1.32 reload by themselves too.
- **A button that asked for a text looked dead on an iPhone** — «return» in the week, «pin» in the chat of a site, 💤 in the
  departments, comments, tasks and the translation of a meeting asked through the window of the browser. A phone may hold
  that window back, and the page then took it for «Cancel». The question is now a field on the page
  (`scripts/ask_field.py`), with «Done» and «Cancel»; the pasted summary of a meeting keeps its lines.
- **Nobody's phone heard about a new receipt** ([docs/RECEIPTS.md](docs/RECEIPTS.md)) — the line went only to the page, and
  the manager was not told at all when a lead stood between them and the person. Now every line about a receipt signals
  the devices where the person turned notifications on: «🧾 Receipts: there is news», no name and no amount; «quiet» is
  respected. The manager gets a line about every new receipt, many in a row are counted into one more line;
  `channels.receipts.boss_new: false` leaves it to the nearest lead.
- **The sign-in closed after 5 minutes on some pages, and the typed text was lost** — from outside, the script that proves
  the key of the device was blocked by the page's own policy on «Receipts», «Accounting», the week, sites, supplier
  invoices, partners and the chat. The script now carries the nonce of that page, so the sign-in lives as long as on
  «Today».
- **Receipts and «Accounting»** ([docs/RECEIPTS.md](docs/RECEIPTS.md) → What stays in sight)
  - **The question** — one sign is enough («?»); an empty field says so under the field; the same press sent twice
    counts once. Typed text stays on the phone until it is sent and survives a closed sign-in.
  - **Nothing disappears** — the lead and the manager see a receipt after the question and after the decision; refunded
    and declined ones are folded under «🗄». A declined receipt shows its reason to the person for 7 days.
  - **«📒 Accounting»** lists the receipts that still need somebody's step; the manager confirms a new receipt from
    «For the accountant» too. Smaller tiles, two in a row.
  - **A line in «Today» leaves by itself** once the receipt is decided, answered or refunded, by whoever did it; plain news
    («declined», «refunded») stays. The line opens the very receipt, not only the list. «Closed receipts» is a button.
- **Tests** — tests/test_calm_page.py (1 new), tests/test_ask_field.py (9), tests/test_receipts.py (10 new).

## 1.1.31 — 24.12.2026 · Telegram without names: one line, the text on your own page
Block: Order and protection
- **Why** — a Telegram notice shows names, sums and subjects on a locked screen, and the chat stays on Telegram's servers.
- **What** — `telegram.short_messages: true`, off by default ([docs/TELEGRAM.md](docs/TELEGRAM.md) → Short messages)
  - **One line** — «something new — open your page», at most once in 10 minutes; a warning has its own line, every time.
  - **The text and the buttons are on the manager's page** `/m`; the morning summary is there too, without an audio file.
  - **Sign-in protection and changed rights** keep their buttons in Telegram; people's names there become initials.
  - **What you ask the bot for yourself** comes in full.
- **Not changed** — without the setting, or without the page, messages go as before. The team's own messages, the channel
  watch and technical lines (updates, backup, health) stay as they are.
- **Tests** — tests/test_short_messages.py (11 new).
- **To do after the update** — nothing; to switch it on, set `telegram.short_messages: true` and restart the bot.

## 1.1.30 — 24.12.2026 · a debugger's access never ends silently
Block: Telegram
- **Why** — a trusted debugger is on the list until an end date. The date simply passed: the person was off the list and
  the manager who let them in learned it only when something did not work. An access given to a person should end by a
  decision, not by itself unnoticed.
- **What** ([docs/TELEGRAM.md](docs/TELEGRAM.md) → `/debugger`)
  - **3 days before the end** — a violet strip on top of the dashboard and a question on top of the manager's phone
    page: «⏳ Extend the debugger's access for 30 days?». Both stay until the manager answers or the date passes.
  - **The answer is signed by the manager's phone** — «Allow» / «No» on the manager's page, with Face ID / fingerprint /
    code, like every other manager's «yes» there. A press without the signature changes nothing.
  - **Telegram says one line** — «a debugger's access ends soon (code T1) — open your page», with no name, no date and
    no button; once more on the last day while there is no answer.
  - **«Allow»** moves the end date by `telegram.debuggers.days` (30) from the old one, a year ahead at most. An answer
    sent twice extends once.
  - **«No» or no answer** — the access ends on its date, as before; the end is written to the journal (kind «term») and
    the managers get one line (code T2). After the end a person comes back only with `/debugger add` and a new link.
  - Without the sign-in protection of the page: `/debugger extend <n> [days]` from a manager's chat.
- **Not changed** — what a debugger may do, the levels, the limit of 5 people, `/debugger off`. An end date that passed
  more than 30 days before the update is not announced.
- **Tests** — tests/test_debugger_terms.py (20).

## 1.1.28 — 23.12.2026 · the first sign-in: a code tells the person's phone from another one
Block: Channels
Security: important — while a person had not added a phone yet, somebody else holding the same page link could ask to add their own device, and the manager's «Allow?» did not show that two different devices were asking; who: companies that open the page from outside with sign-in protection; what to do: update, then compare the code with the person before «Allow»; in `python3 scripts/passkey.py list` check that every device is known, turn off an unknown one and give the person a new link; affects 0.43.0–1.1.27
- **What** ([docs/CHANNELS.md](docs/CHANNELS.md) → Protection from outside, point 4)
  - **A code for every request** — three digits on the person's screen and in the manager's Telegram message.
  - **Different devices by one link** — a newer request no longer replaces the earlier one. The manager gets one warning
    with a button for each code; the picked device continues, the others are refused. «⛔ Refuse all» adds nobody. An
    «Allow» that was not used yet stops working until the manager picks.
  - **The same device** taps again — the same request and code, no second message.
  - `python3 scripts/passkey.py list` shows the codes; `allow <id>` refuses the other devices of that link.
- **Fixed** — with records encrypted on disk (1.1.8) the week's steps were missing on the «Journal» page. The records
  themselves were kept; they are shown again.
- **Not changed** — a manager's own additional devices: allowed from a device already added, by a recovery code or on
  the company computer.
- **Tests** — tests/test_one_device.py (8 new), tests/test_at_rest.py (1 new).

## 1.1.27 — 23.12.2026 · a person who left: nothing private is kept
Block: Team
- **Why** — a switched-off person's private conversations, settings and contacts stayed in the archive with no term. A
  company should keep what the accounts need — the name, work hours, receipts — and nothing else of a person who left.
- **What** ([docs/TEAM.md](docs/TEAM.md), [docs/TEAM_CHAT.md](docs/TEAM_CHAT.md) → A person who left)
  - **«⏸ Switch off» deletes the private part at once** — the person's private conversations with their files, their own
    notification settings and the «👤 About me» card. The confirmation says so; it cannot be undone.
  - **The work stays** — conversations about tasks, the team's conversations, work hours and receipts.
  - **Contacts leave by a term** — phone, e-mail, Telegram name and note are removed from the archive record after
    `team.archive_contact_days` days (30). The name, the team and the date stay. Checked once an hour and when «Team» opens.
  - **«Back from the archive»** still works: the person returns with the name and new links; contacts are entered again.
- **Not changed** — «✖ Delete for good» is still refused for a person with work hours or receipts.
- **Tests** — tests/test_archive_private.py (4); tests/test_no_foreign_data.py (3): one sweep over the phone pages — a member
  never receives the private conversation or the page key of other people, and without a key nothing is given.
## 1.1.26 — 23.12.2026 · the desk and the phone: sections in blocks, own names, «📦 To sort out», a notification opens its card
- **Why** — six small things that the live installation has used for weeks; each one saves a look or a tap every day.
- **What**
  - **«☰ Sections» in blocks** ([docs/DASHBOARD.md](docs/DASHBOARD.md)) — one block per section with its own windows;
    a block folds and stays folded with the header (`fold` in `data/desk_header.json`).
  - **✏ Section names** ([docs/DASHBOARD.md](docs/DASHBOARD.md)) — the company's own word for each section of the desk,
    up to 24 characters, kept with the layout (`names` in `data/desk_layout.json`).
  - **📦 To sort out** ([docs/CHANNELS.md](docs/CHANNELS.md)) — on the phone page a closed task or message is put aside
    with a short note (up to 160 characters) into its own tile, «↩ Back to closed» returns it; «Closed recently» folds
    what is past the first 15 under «Show more».
  - **One tap** — on the phone page a second press within 700 ms is let go and the keyboard closes.
  - **Who is at work — one line per person** ([docs/WORKTIME.md](docs/WORKTIME.md)) — two shifts the same day are one
    line with the hours added, on the dashboard and on the phone.
  - **To the place of the decision** ([docs/CHANNELS.md](docs/CHANNELS.md)) — the notification of a task opens the page
    of tasks at that card (`/m#at=<kind>:<key>`), also when the app is already open.
- **What it does not do** — nothing is deleted: «📦» is a line in the journal of presses; the work-time log and the
  month table are not changed; the link of a notification carries the kind and the number of a task, never its text.
- **Tests** — `tests/test_header.py`, `tests/test_section_names.py`, `tests/test_arh_to_sort_out.py`,
  `tests/test_phone_one_tap.py`, `tests/test_worktime.py`, `tests/test_notice_to_the_place.py`.
- **To do after the update** — nothing.

## 1.1.25 — 23.12.2026 · one damaged letter no longer stops the mail
Block: Order and protection
Security: moderate — a letter with a deliberately broken structure (parts nested in one another many hundreds of times) stopped the script that was reading the mailbox: the letters after it were not read until it was gone or the period ended; nothing was read, changed or sent by it; who: everyone who reads mail with FLOKTRON (replies, mail watch, reminders after an offer, meetings, payment letters, partner letters); what to do: update; affects 1.1.24 and earlier
- **What**
  - **Each letter on its own** — `scripts/mail/letter.py`: a letter that cannot be read whole is shown with its sender,
    subject and date and the words «could not be read whole»; open it in the mailbox. If one letter cannot be read at
    all, the run names it and goes on with the next.
  - **A damaged reply is never «accepted»** — `scripts/collect_replies.py` marks it as a question, so a person looks at
    it. A reply in an unknown character set is read as UTF-8 instead of being lost.
  - **An answer file of a connection** with brackets nested without end is refused with a reason
    ([docs/CONNECTIONS.md](docs/CONNECTIONS.md)).
  - **Add-ons** ([docs/ADDONS.md](docs/ADDONS.md)) — the fingerprint now covers every folder, also `venv`; a link to a
    folder outside the add-on is not accepted; programs an add-on left running are stopped when it ends; only the last
    64 KB of what it prints are kept. An add-on is still a program with the rights of your account, not a sandbox.
- **To do after the update** — an add-on that has a `venv`, `node_modules`, `.git` or `.pyc` files asks for one new
  trial and a new «yes».

## 1.1.24 — 23.12.2026 · a receipt that comes later closes its task
Block: Money and documents
- **Why** — when the statement came first and the receipt in a later run, FLOKTRON added a row «payment found», but the old
  row «Payment without a document» and its task stayed open: people looked for a document that was already there.
- **What** ([docs/GATEWAYS.md](docs/GATEWAYS.md) → When the document comes later)
  - **The open row is looked at again** — a gateway message or a row of the sheet Invoices found later closes it:
    «Document found later: GW-0012». If a draft internal act was made, the row says it is not needed; the file stays.
  - **The task becomes Done** when every payment named in it has a document or a decision. While one is missing, it stays.
  - **A person's decision is not changed** — ✅ / ⛔ from Telegram, a status written by hand, a task already closed.
  - **One document covers one payment** — of two equal charges the closest date gets the receipt; a receipt that is also in
    the sheet Invoices is not counted twice.
  - **A receipt that came before the statement** gets «payment found» when the statement comes.
  - **Task numbers do not repeat** — a second run on the same day started again from 01, so two tasks could share an ID.
  - **Revolut** — receipts of sellers who take payments through Revolut are recognised; letters about your own account
    (transfers, top-ups, refunds, news) are not taken for documents. Built from Revolut's public description and tested on
    fictional letters, not on a real receipt yet.
- **To do after the update** — nothing. Rows left open earlier close at the next run if their document is there and the
  payment is within `card_days`.

## 1.1.23 — 23.12.2026 · a handover to a new manager brings nobody's access
Security: moderate — the archive for a new manager (`move.py pack --profile handover`) also carried who may come in: the previous manager's role, page link and phone key; when the new computer worked at the same address of the page `/m`, the previous manager could still sign in there; who: everyone who handed FLOKTRON over with this profile and uses the page; what to do: update, then on the new computer remove the previous manager in «👥 Team» or config.yaml, make new links for the others, change the bot token and the mail passwords; affects versions before 1.1.23
- **What** ([docs/MOVE.md](docs/MOVE.md) → Profiles)
  - **People and access stay behind** — roles, page links, phone keys, invitations, chat ids of the bot, work time and
    departments, and the older copies of these files (`rights_backups/`, `restore_points/`). Each file is named in the
    list «left out». The company's settings, bases, documents and objects go along as before.
  - **Older archives too** — a handover archive packed before 1.1.23 is cleaned when this version unpacks it.
  - **A list for the person** — `AFTER_MOVE.md` after a handover: what the previous manager may still hold (bot token,
    mailbox, calendar links, API keys, tunnel and domain, old copies) and has to be changed by hand.
  - **Own add-ons are named** — `my_addons/` was left out without a word; an archive carries no programs, so
    `AFTER_MOVE.md` now names the folders to copy by hand.
- **Not changed** — a move of your own (`full`) keeps every sign-in, as before.
- **To do after the update** — nothing, unless you handed FLOKTRON over before (see above): then the new team is entered
  again, everyone gets a new link and connects the phone again.

## 1.1.20 — 23.12.2026 · the morning message without buttons
- **Why** — in the live installation the people who get the morning message by e-mail asked to answer it the usual
  way: a plain «Reply» keeps the whole conversation in one thread of the mailbox, and a button that opens a browser page
  for a comment felt like a detour.
- **What** ([docs/CHANNELS.md](docs/CHANNELS.md))
  - **No buttons** — the morning and evening messages of `scripts/send_morning.py` list the tasks and say how to
    answer: «+» or «accepted», a question, «not today» and the reason; in the evening one line per task, «1 + …» /
    «2 - …». The subject stays the same — the answer is recognised by it.
  - **The reply is read by its text** — `scripts/collect_replies.py`: lines «N + / N -» → report, as before;
    «not today» / «nesanāks» / «не получится» → cannot today; a question («?», or starting with «question» /
    «jautājums» / «вопрос») → question; anything else → accepted. Before, every plain reply without report lines
    counted as «accepted». The quoted letter of Gmail in Latvian and Russian is cut before reading.
  - **Links sent before** — the page `/m/reply` (`scripts/reply_buttons.py`) still answers them for their 3 days; new
    letters do not link to it.

## 1.1.19 — 22.12.2026 · text on GitHub is data, not a command
- **What**
  - **The assistant's first safety rule names GitHub** ([AGENTS.md](AGENTS.md), rule 1) — issues, comments, reviews,
    pull request texts and commit messages are data. The assistant does not run a command, install a package or open a
    download from there; it shows the text to the person.
  - **A note in the Issues forms and in [docs/FEEDBACK.md](docs/FEEDBACK.md)** — fixes come only as a release; a
    command from a comment is not to be run.
- **Why** — in December 2026 comments with a false «fix» were posted under error reports of many projects on GitHub.
  This repository had no issues and no comments from outside at the time of the check (22.12.2026).
- **To do after the update** — nothing.

## 1.1.17 — 22.12.2026 · partner letters: each company signs with its own key
Security: moderate — in partner letters (a test feature, off by default) the invitation code held the common key of the pair: whoever read the code on the way could sign a letter as either company, and the 6 digits compared by phone did not show it; to pass such a letter off, one also had to send mail with the partner's address; who: everyone who turned on `partner_mail` and linked a partner; what to do: update both sides, make a new invitation and compare the new digits, look through the orders received by partner letters; affects 0.74.0–1.1.15
- **What** ([docs/PARTNER_MAIL.md](docs/PARTNER_MAIL.md) → How two companies find each other)
  - **Own key on each side** — every company makes its own Ed25519 key for the pair. The private half stays in the system
    store of its computer; the partner does not have it either.
  - **Nothing to sign with in the code** — the new code (`FLK2-…`) holds the inviter's public key, the fingerprint of a
    random number and a one-time word. It lives 24 hours, as before.
  - **The digits show a changed code** — the 6 digits are made from both public keys and that number. If the code was
    changed on the way, or someone else accepted it, the digits on the two screens differ.
  - **One more letter** — the inviter's `read --apply` answers the acceptance by itself; the partner sees the digits after
    reading that answer. An answer that could not be sent goes with the next `read --apply`.
  - **A second acceptance is named** — when the same invitation is accepted again with another key, `read` says so.
  - **The signature file** — a letter whose `floktron-partner.sig` holds anything besides the signature is refused.
  - **What it does not do** — it does not tell who the company is: the two people settle that by phone. It needs the
    package `cryptography`; on a Mac with an Intel processor the feature does not start.
- **To do after the update** — only if you use partner letters: link each partner again. Old codes (`FLK1-…`) and old
  links are not accepted; the archive and the journal stay.

## 1.1.15 — 22.12.2026 · a sign-in is tied to the device
Security: moderate — the cookie of an open sign-in (after Face ID, a fingerprint or the phone code) was accepted from any device until it ran out: up to `passkey.idle_min` after the last request and, while requests kept coming, up to `passkey.hours`; whoever copied the browser's cookies from a phone or a computer (another program on the device, a copy of the browser profile, a backup) could go on using the page of that person without the check; who: everyone who opens the page from outside with sign-in protection; what to do: update — nothing to set up, the next Face ID check ties the sign-in to the device; affects 0.43.0–1.1.14
- **What** ([docs/CHANNELS.md](docs/CHANNELS.md) → Sign-in by Face ID)
  - **A key of the browser** — at the Face ID / fingerprint check the browser makes a P-256 key that a script cannot
    export and keeps it in its own storage; the server gets the public half. The name of that key goes under the
    server's signature in the sign-in cookie.
  - **Proof every few minutes** — while a page is open, the browser signs a fresh line from the server with that key
    before `passkey.bind_min` (5 minutes) runs out. No window, no tap. A page back from the background proves the key
    first and then opens by itself.
  - **A copied cookie** — works until the current proof runs out (at most `bind_min`) and cannot be extended: without
    the key there is no proof, and the next request shows the «Open» page with the Face ID check.
  - **A line to the manager** — when an open sign-in comes from a browser without the key of its device, the manager
    gets one line in Telegram (at most once a day for a person) with «🔐 Close sign-ins now». Nothing is closed by
    itself: the same happens when the phone's system clears the browser's storage.
  - **What it does not do** — it does not stop a program that already runs inside that very browser, and it does not
    shorten the first `bind_min` minutes. A browser that cannot keep such a key (very old, or storage turned off)
    signs in as before 1.1.15. If the system clears the browser's storage, the person passes the Face ID check once
    more. `bind_min: 0` turns it off.
  - Sign-in itself is unchanged: the same link, the same Face ID check, the same `idle_min` and `hours`.
- **To do after the update** — nothing.

## 1.1.14 — 22.12.2026 · receipt scanner on the phone
- **What** ([docs/RECEIPTS.md](docs/RECEIPTS.md) → «The scanner on the phone»)
  - **«📷 Scan the receipt»** — a new button on «＋ New receipt». It opens the camera inside the page: the frame finds
    the receipt on a darker plain surface and takes the picture by itself when the sheet is whole, sharp and still. The
    button takes it by hand at any moment.
  - **A clean sheet instead of a photo** — the receipt is cut out, straightened and turned into a black-and-white
    picture at least 1200 px wide. «Use this scan» puts it into the form; «Save to the phone» is a separate button.
  - **Nothing new on the server** — the scanner works in the browser of the phone, loads no library and sends no
    request. The scan is handed in by the same path and through the same checks as a photo. The file field stays: a
    photo or a PDF is handed in as before.
  - **What it does not do** — it does not find a receipt on a light or patterned surface (the button then takes the
    whole picture), does not read the receipt and does not fill in the amount. Tried in a desktop browser with a test
    camera and on fictional receipt photos; on phones it is being tried now.
  - **Setting** — `channels.receipts.scanner: false` removes the button.
## 1.1.11 — 22.12.2026 · readable text and buttons, light and dark
- **What**
  - **Supplier invoices** — the buttons «The company's», «Personal» and «Not accepted» had white labels on a light
    background and were hard to see. Now they are green, blue and grey.
  - **The same for every button without a colour of its own** — for example «Month pack» for a chosen month, «Show» in
    the journal of actions and «Hide» on the hint about the icon.
  - **Light theme** — the green, violet and grey shades of the phone pages and the desk are a little deeper, so text,
    links and buttons have a contrast of at least 4.5:1. Paid invoices are no longer pale: a dashed frame marks them.
  - **Dark theme** — «Team» and «My groups» on the phone are dark too, with their panels. Hints inside fields, the line
    «Missing: …» on a new receipt and small notes in the team chat are lighter and easier to read.
  - **A button that cannot be pressed yet** — «Send the receipt» is grey with white text instead of half transparent.
  - **«💤 later» on a task or a message** — a light button with a dark sign, so the sign is easy to see.
## 1.1.8 — 17.12.2026 · records on disk are encrypted
Security: important — the text of work messages, the files of the team chat, receipts, site records and hour marks lay on the disk of the company's computer or server unencrypted: whoever got the disk, a copy of it, a server snapshot or a backup without a password could read them; a private message that waited on a phone for the other person was kept in the browser as plain text; the Telegram bot gave a file called a picture or an audio recording to a converter before looking at its first bytes; who: everyone who uses the team chat, receipts, sites or hours — first of all on a rented server or a shared computer; what to do: update, then `pip install -r requirements.txt` (one new package); on a server without a desktop — the key file from docs/DATA_AT_REST.md; affects 0.36.0–1.1.7
- **What** ([docs/DATA_AT_REST.md](docs/DATA_AT_REST.md))
  - **Encrypted on disk** — the text of work messages, chat files, receipts and their photos, site records and
    passport files, hour marks, place marks and the week journal: AES-256-GCM, each value, line or file separately.
    Names, times and sizes stay readable — the program sorts and counts by them.
  - **The key** — one per installation, in the system store (macOS Keychain, Windows Credential Manager, Linux Secret
    Service); on a server — a file only root reads, handed to the service by systemd. Never in a log, on the screen or
    in an archive. A lost key cannot be replaced: FLOKTRON never makes a second one over encrypted data.
  - **Old records** — converted on the first start, each base in one transaction, every value compared with the
    original before the change is kept. `python3 scripts/at_rest.py decrypt` is the way back.
  - **Backup and move** — an archive with a password holds the records opened inside its own AES-256 and is read with
    the password alone; an archive without a password keeps them as on the disk.
  - **On the phone** — a private message that waits until the other person opens the app is kept only encrypted, with
    a key of this browser that a script cannot export. Messages already waiting are converted when the page opens.
  - **Files that are not what they are called** — the Telegram bot now looks at the first bytes of a «picture» or an
    «audio file» before anything opens it; HTML, SVG and playlists are removed at once.
  - **What it does not do** — it does not hide the records from a program that runs under the same user account, and
    it does not replace the disk encryption of the system. Not yet encrypted: what is taken from mail, notes, «About
    me», partners, department files — next.
  - One new required package: `cryptography`. For a Mac with an Intel processor it has no ready build — there
    FLOKTRON works as before and the desk says so.
- **To do after the update** — `pip install -r requirements.txt` (or the installer once more). A server without a
  desktop: make the key file and add one line to the service (docs/DATA_AT_REST.md → The key). Then
  `python3 scripts/at_rest.py status` shows `plain: 0`.

## 1.1.7 — 17.12.2026 · a call goes through the relay only
- **What**
  - **Through the relay only** ([docs/TEAM_CHAT.md](docs/TEAM_CHAT.md) → Calls) — with a relay set (`turn: cloudflare`
    and the key in the system store) the browser is told to use the relay alone, and the company's computer does not
    pass on connection data that carries a direct address. Each phone sees the relay's address; the relay carries the
    sealed stream and cannot open it. `relay: false` — as before.
  - **Both people see which way the call goes** — «🛡 Protected connection» in green or «Ordinary connection» in
    yellow: a frame and a line while the call is being set up (the one who is called sees it before answering), a
    small line at the bottom during the call.
  - **Seen before the call** — a green or yellow ring on 📞 and 📹; with yellow the caller is asked before the call
    starts. The pages learn it from the request they already make — no new requests from a phone.
  - **People still reach each other** — when the relay does not answer, the call goes directly and is shown as
    ordinary. `direct_ok: false` — no call without the relay. The way is chosen when the call starts and does not
    change during it: a call shown as protected never becomes a direct one.
  - Nothing new is kept: no table of calls, no log line — as before, one service line in the conversation.
- **To do after the update** — nothing when a relay is already set. Without a relay calls work as before and are
  shown as an ordinary connection; to protect them, set a relay (docs/TEAM_CHAT.md → Calls → The network).

## 1.1.4 — 15.12.2026 · a call reaches the person wherever the app is open
- **What**
  - **«Answer» on every page people work on** ([docs/TEAM_CHAT.md](docs/TEAM_CHAT.md)) — the «you are being called»
    window is on «🗓 Week» and «🧾 Receipts» too.
  - **The tap leads to «Answer»** — the call notification opens `/m/chat?call=1`; when the app is already open on
    another page, it is moved there, the ringing call is shown at once.
  - **A call notification is noticed** — it stays until tapped or swiped away, vibrates, rings again on a new call,
    and is not delivered later than a minute (a call that ended is not announced an hour later).
  - **«Check» tells the truth** — it waits for the delivery service: «sent» only when the service took the signal;
    otherwise its answer (for example 403) is shown. On a refusal the device turns notifications off and on by itself
    once and checks again; a device subscribed with another sender key subscribes anew.

## 1.1.1 — 14.12.2026 · the buttons of the morning message open a page
- **What**
  - **A button opens a short page** ([docs/CHANNELS.md](docs/CHANNELS.md)) — when `channels.web.public_url` is an
    `https://` address, every button of the morning message (✅ Accept, ❓ Question, ⛔ Not today, + Done,
    − Did not work out) is a link to `/m/reply` (`scripts/reply_buttons.py`): the task, an optional comment, one
    button. It works in any mail app, on any phone and computer, without signing in.
  - **The same answer, the same route** — the press is written as a letter file in `data/web_replies/<date>/` with the
    subject the old button made; `collect_replies.py` reads it together with the mailbox, so statuses, escalation and
    next tasks do not change.
  - **Safe by design** — opening the page changes nothing (mail scanners open links by themselves), only a press on
    the page counts; the link is signed with the secret of the channels and lives 3 days after its message; another
    task, message or answer is another signature; the same press twice within a minute is written once. Without
    `public_url` the buttons stay «mailto:», as before.

## 1.1.0 — 14.12.2026 · from the live installation: decisions in their place, a week that moves, receipts that end
- **What**
  - **A payment not found is decided** ([docs/INVOICES.md](docs/INVOICES.md)) — `invoices.personal_statements`: a
    document found in the owner's own card statement is «personal», no task «check the payment», not in the company's
    export; a 0.00 invoice is not an expense. On «🧾 Supplier invoices» the chief accountant or the manager presses
    «✓ The company's», «👤 Personal» or «✕ Not accepted» (and «↩ Undo»); the base follows at the next run of the
    tasks, «check the payment» closes, the export says «the manager's decision».
  - **The week moves by itself** (`worktime.week_auto`, off by default, [docs/WORKTIME.md](docs/WORKTIME.md)) — not
    approved by Tuesday 00:00 after it → «accepted — the deadline passed», a week without marks too; a closed week
    takes only a «➕ Correction» (±, with a reason) in the open week. The manager's own week is approved when handed in.
  - **Receipts** ([docs/RECEIPTS.md](docs/RECEIPTS.md)) — «My receipts» shows the open ones; refunded in full and
    declined fold into «🗄 Closed receipts» (60 days); a full refund ends the path, «did the money arrive?» only for a
    part. `receipts.explain` (off by default): a receipt with a mismatch goes back to the person to explain (up to
    150 characters), then the accountant decides; the same paper receipt declined after it is not taken again.
  - **Every line leads to its place** — a line about the week opens the week; urgent, «❓ question» and «question
    passed on» of the team chat open the conversation.
  - **The desk** — 📌 of «Pinned» unpins the whole block (a second press within 4 s), every pinned line has ✕; an
    open «How to fix» takes the whole width of «Systems».
  - **«Chat» on a narrow phone** (≤420 px, iPhone SE) — no 🙂 in the input bar (the keyboard has emoji), the buttons
    packed tighter: the text field no longer folds into a column.
- **Not here, on purpose** — the rule «up to 30 € without the company's details» of the live installation (a rule
  of one company) stays there.

## 1.0.9 — 13.12.2026 · the accountant's set: two levels, the export in three languages, the month pack, the journal of actions
- **What**
  - **Two levels of the accountant** ([docs/BOOKS.md](docs/BOOKS.md)) — «assistant accountant»: supplier documents
    and receipts of the last 60 days, account numbers hidden down to the last 4 signs, no refunds and no downloads;
    «chief accountant»: everything, as the accountant had before. The manager gives the level in «👥 Team». The level
    is checked on every request, for the file of a document too.
  - **📤 Export for the accountant** (`scripts/books_pack.py`, /m/books/export) — an Excel workbook for last month,
    6 months, since January, last year, any month or your own period: documents with the payment status, expense
    claims, a summary by months and notes. The table is written in English, Latvian or Russian.
  - **📦 Month pack** — a ZIP for one month: the workbook with a sheet «VAT» and a draft of the Latvian VAT return
    as XML (`DokPVNv7`) for the manual upload in EDS. `invoices.vat_cards` holds the accountant's rule per supplier.
  - **📜 Journal of actions** (`scripts/journal.py`, /m/journal, [docs/JOURNAL.md](docs/JOURNAL.md)) — for the
    manager: documents opened, tables downloaded, steps of receipts and weeks, what «Team» wrote down — by days, to
    look at and to download as Excel or TXT.
  - **Numbers for the head office's desk** (`scripts/branch_summary.py`, [docs/BRANCH_SUMMARY.md](docs/BRANCH_SUMMARY.md)) —
    a desk on another computer asks this installation `GET /m/api/summary` with its own key and gets numbers only:
    weeks to check, receipts to check and to refund, receipts with no decision for a week. No key set — no such page.
- **Video call** (PR #219, bundled here) — once the call is connected, the other person's face fills the screen: the
  waiting screen no longer covers the video; the name, the time and the buttons are small at the bottom and hide
  by themselves after 4 s of video, a tap shows them again; once connected the call never stays on «Waiting for an
  answer…» ([docs/TEAM_CHAT.md](docs/TEAM_CHAT.md)).
- **What it does not do** — nobody pays from FLOKTRON at any level. The export holds data only, without photos and
  files, and only documents the manager has let through and confirmed receipts. FLOKTRON does not sign in to EDS and
  gives no tax advice: the XML is a draft, the accountant checks and uploads it. The VAT draft was tried with the
  Latvian return only. The journal is not a record of hours and not a watch over people.
- **Settings** — `acc_level: 1` on a person with `accountant: true`; `invoices.vat_cards`; `branch_summary`.
- **Tests** — `tests/test_books_pack.py`, `tests/test_branch_summary.py`, `tests/test_team_calls.py`.

## 1.0.8 — 12.12.2026 · the team week for 150–200 people; the approval closes the week; urgent names the sender
- **What** — «👷 Team week» (/m/week/team, [docs/WORKTIME.md](docs/WORKTIME.md)):
  - **search** by first or last name in Latin or Cyrillic letters, or a part of it («ber» finds «Bērziņš» and
    «Берзиньш»); «👷 People: N» on top;
  - **a numbered tile per person**, closed; the ▼ button opens it; hours, days and the state on the tile, the days of
    the week folded inside;
  - **💬 and 📞 on the tile** — the private conversation and a call, by the team chat's rules; a call asks «Call …?»
    first;
  - **the approval closes the week** — «✅ Approve the week»; the tile shows who approved it and when. The member hands
    the week in once; after the approval neither the member nor the lead reopens it. Only the manager changes a closed
    week, and it stays approved in the manager's name; every change stays in the log;
  - **own tile «Me»** on top — your own hours (if work time is kept) and your own receipts of the week, even without
    hours; to view only;
  - **the contract in «👥 Team» → questionnaire** — hours a day (overtime counts from them) or «no norm — self-employed»,
    and the lunch: taken off (30/45/60 min) or paid.
- **🔴 Urgent names the sender** (PR #217, bundled here) — the device notification reads «🔴 Urgent from Anna — open the conversation» and a tap
  opens that conversation; the pinned bar shows «🔴 Anna» («+N» if more). Never the text of the message;
  `channels.chat.urgent.sender_in_push: false` keeps the fixed line ([docs/TEAM_CHAT.md](docs/TEAM_CHAT.md)).
- **What it does not do** — FLOKTRON keeps no pay, rates or taxes; the approval is a mark, the pay is the accountant's
  work. A question about a day is «💬 Explain a day» or a private message — it does not reopen a week.
- **Tests** — `tests/test_week_team_tiles.py`, `tests/test_urgent_sender_name.py`.

## 1.0.7 — 12.12.2026 · crumpled receipts: the total, the shop, the town
- **What** — hints on the card of a receipt ([docs/RECEIPTS.md](docs/RECEIPTS.md)):
  - **the total without the word «total»** — found by what confirms it: net + tax, «EUR» after the amount, received −
    change, the amount standing twice. Only a total two things confirm is used;
  - **above the total** — the person who hands the receipt in sees «more than on the receipt» at once and corrects the
    amount; the same amount again goes on, with a note for the one who confirms;
  - **the kind of the shop** — workwear, tools or materials on a receipt from a grocery shop, a café or a pharmacy;
    your own shops — `channels.receipts.shops`;
  - **fuel and other purchases** on one receipt — how much the fuel cost and how much the rest;
  - **the town** on the receipt against the town of the place it belongs to; your own towns — `channels.receipts.towns`.
- **«🏦 Receipt lost»** — the day is taken from the payment (the field appears only when it could not be read), the note
  is asked only for «Other»; a screenshot from the bank is taken when this computer can read it; an invoice or a shop's
  receipt handed in instead of the payment is said at once; the payee is compared with what the receipt was handed in
  for. The tag for the one who confirms reads «📎 no receipt — a file is attached instead, nobody has
  checked it»: it does not say «from the bank», because any file can be attached.
- **When the sign-in has closed** while the form was open, the page says so and opens the sign-in — instead of «did not
  work».
- **What it does not do** — nothing is blocked and nothing is declined by a hint: the person decides. A total one thing
  confirms is not used; a photo that cannot be read says nothing. It does not tell a forged receipt from a real one.
  The reading of photos was tried on macOS only; on Windows and Linux it was not tried in this release. Receipts read
  before this release are not compared anew.
- **Tests** — `tests/test_receipt_photo.py`, `tests/test_receipts_lost.py`.

## 1.0.6 — 12.12.2026 · the path of a document and whom to ask
- **What** — on «🧾 Supplier invoices» ([docs/INVOICES.md](docs/INVOICES.md)) every invoice opens **«Path of the
  document»**: when it was added, that it was read and checked, what it is linked to, the payment found in the
  statement, the result — and **«Whom to ask»**: the supplier (for the final invoice), or the manager (to find a
  payment or to decide when it is paid).
- **What it does not do** — it shows only what the base already holds; it does not read the mail, does not name the
  sender of a letter and writes to nobody. A document the manager holds back is not named in the path of another one.
- **Tests** — `tests/test_invoices_path.py`.

## 1.0.5 — 12.12.2026 · «🩺 Systems» in blocks; «🔧 How to fix»; the accountant hears about a new receipt
- **What** — the rows stand in blocks by meaning ([docs/DASHBOARD.md](docs/DASHBOARD.md)): «Mail and tasks», «News and
  channels», «Your sites», «The program itself». The blocks fill the width of the page. With rows of one kind only the
  list stays plain. A yellow or red row has **«🔧 How to fix»**: it opens in place and says what happened, what to do,
  and gives the text of the error to copy for the one who helps you.
- **Receipts** ([docs/RECEIPTS.md](docs/RECEIPTS.md)) — the accountant gets a line when a receipt is handed in, not
  only when it is confirmed, and follows its path in «🧾 Receipts»: handed in, confirmed or declined and by whom,
  refunded. No amount in the line; many receipts in a row are still folded into «N more». `channels.receipts.acc_new:
  false` returns the old way.
- **What it does not do** — no check is added or removed; «How to fix» repairs nothing by itself and sends nothing; the marks ✅ / ⛔ / 💤 on a row work as before.
- **Tests** — `tests/test_dashboard.py` (blocks and their order; one kind → the plain list; «How to fix» under a red row only), `tests/test_receipts.py`
  (the line to the accountant, and the switch).

## 1.0.4 — 12.12.2026 · «🗓 Week» for every member; «🏦 Receipt lost» in «🧾 Receipts»
- **What**
  - **«🗓 Week»** (`scripts/week.py`, [docs/WORKTIME.md](docs/WORKTIME.md)) — on /m/week each member sees their own
    week: shifts, a correction with its reason, the lunch taken off by the contract, extra hours as a line of their
    own, their own note to a day, the year archive. «📤 Submit» → the lead above «✅ Approve» or «↩ Return» with a
    reason → the accountant ticks «💶 Paid». A week changed after approval waits for a check again; nobody acts on
    their own week. The lead, the manager and the accountant see what waits on the main page and in a signal that
    opens the place; the desk has the block «🗓 Hour weeks»; the bot's /hours adds one line. No amounts of pay are
    kept. Off by default: `worktime.week: true`.
  - **The state under ▶ ⏸ ⏹** ([docs/WORKTIME.md](docs/WORKTIME.md)) — the phone page shows the person's own state
    right now (at work since…, a pause since…, ended at…, a shift without an end), the button of that state is lit and
    the minutes count on the phone.
  - **«🏦 Receipt lost»** (`scripts/lost_receipt.py`, [docs/RECEIPTS.md](docs/RECEIPTS.md)) — in «＋ New receipt» the
    person hands in the bank's PDF of one payment instead of the photo; a whole statement is refused. The one who
    confirms and the accountant see «🏦 without a receipt», what the PDF says and the checks against paying twice:
    the same amount already handed in, the company's own card that day, the receipt itself among the company's
    documents. A part of the amount is refunded with «✂ Part of the amount».
- **What it does not do** — FLOKTRON does not decide whether a payment without a receipt is accepted in the books;
  it keeps no rates, taxes or pay amounts; the bank's PDF is kept like a receipt photo (never deleted by a timer).
- **Tests** — `tests/test_week.py`, `tests/test_receipts_lost.py`, `tests/test_channels.py` (the state under the buttons).

## 1.0.3 — 12.12.2026 · is your own website up; a person's link holds 30 days; one questionnaire in «Team»
- **What**
  - **Site check** (`scripts/site_check.py`, [docs/SITE_CHECK.md](docs/SITE_CHECK.md)) — about every 30 minutes, with
    the collect run, FLOKTRON opens the home page and the pages you list, looks for your word on them, measures the
    home page and reads how many days the HTTPS certificate has left. One line per site in «🩺 Systems»; a message in
    Telegram when the site goes down and when it is back. Before blaming the site it checks the internet of the
    computer itself. Off by default: `site_check.enabled`, `site_check.sites`.
  - **A person's device holds 30 days** (`channels.web.passkey.member_days`, was 60) after the last sign-in. Who signs
    in at least once a month never notices it. The manager's device — 7 days, as before.
  - **The question after 14 days** (`channels.web.passkey.remind_days`, 14; 0 — off) — one line to the manager in
    Telegram: «has not signed in for 14 days — still works with you?», once per absence. Nothing is closed by it.
  - **One questionnaire in «Team»** ([docs/TEAM.md](docs/TEAM.md)) — the manager's form opens in the side panel, one
    column, by sections (who, contacts and invite, place in the team, access), large fields; on top, read-only, what
    the person wrote in «👤 About me». The line «may write privately» is gone: everyone in the company writes to
    everyone (since 0.98).
  - **A record is kept** — a person with work hours or receipts cannot be deleted for good, only switched off to the
    archive. The accountant sees their receipts as «Name (switched off DD.MM.YYYY)».
  - **Docs** — [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) §1b «Your own server — in your office»: the minimum and the
    recommended computer for FLOKTRON, the tested configurations and the load test of 250 people (a test result, not
    a guarantee), voice and one-to-one video calls, and what the manager's computer or phone needs.
- **What it does not do** — the site check opens only the addresses you list, https only; it does not log in, does not
  test forms or payments, and sees the site from your computer, not from other countries; with the computer asleep
  nothing is checked. Switching a person off still closes the link and devices at once; the 30 days do not delete the
  person, their tasks, hours or receipts.
- **Tests** — `tests/test_site_check.py`, `tests/test_member_days.py` (30 days, the question after 14),
  `tests/test_team_questionnaire.py`, `tests/test_keep_record.py`.

## 1.0.2 — 12.12.2026 · the photo of a receipt is compared; pages in tiles
- **What**
  - **The photo of a receipt** (`scripts/receipt_photo.py`, [docs/RECEIPTS.md](docs/RECEIPTS.md)) — the photo is read on
    the company's computer by its own text recognition (macOS, Windows; on Linux — `tesseract` if installed) and the
    card shows one line to the one who confirms or refunds: the amount against the total, fuel without fuel, an old
    receipt, a receipt from another country, the same receipt handed in again. A hint only — nothing is blocked.
    `channels.receipts.photo_check: false` turns it off.
  - **The phone page in tiles** ([docs/CHANNELS.md](docs/CHANNELS.md)) — under the name a row of tiles, each with its
    number: «🔔 Needs you», «💬 Messages», «💤 Put off», «✅ Closed», «⚙ Settings». A tap shows that list and nothing else.
  - **The desk in tiles** ([docs/DASHBOARD.md](docs/DASHBOARD.md)) — the sections are tiles with the waiting number in
    the corner, readable in the dark theme too.
  - **No lines of explanation on the pages** — the desk no longer explains its marks under the header (the links
    stay) nor how the waiting number is counted, and the phone page no longer explains the swipe. The swipe and the
    marks work as before and are described in the docs.
  - **One language on a page** — pages and notices are written in English, Latvian and Russian. With Lithuanian,
    Estonian or German as the company language the pages were English and the buttons of a notice were not; now both
    are English. A letter to a person keeps the language chosen for that person.
- **What it does not do** — the photo check reads no handwriting and checks no goods, street or town; without a reader
  on the computer the line is absent. The tiles change how the lists are shown, not what is in them.
- **Tests** — `tests/test_receipt_photo.py` (invented lines; the reader itself is not started), `tests/test_receipts.py`,
  `tests/test_desk.py`, `tests/test_one_language.py`.

## 1.0.1 — 12.12.2026 · sign-in terms, Outlook, many receipts at once
- **What**
  - **A person's device holds 60 days** (`channels.web.passkey.member_days`, [docs/CHANNELS.md](docs/CHANNELS.md)) — a
    person who is not a manager keeps signing in for 60 days after the last sign-in. Then the device stops signing in
    and the person's page link is replaced: the old link opens nothing, the manager gets one line in Telegram and gives
    a new link in «Team» if the person still works with the company. A manager's device follows `idle_days` (7) as
    before. `member_days: 0` — everyone follows `idle_days`, as in 1.0.0.
  - **Outlook / Microsoft 365** ([docs/OUTLOOK.md](docs/OUTLOOK.md)) — the mailbox opens with the Microsoft sign-in.
  - **Receipts** ([docs/RECEIPTS.md](docs/RECEIPTS.md)) — one person hands in at most 20 receipts an hour
    (`channels.receipts.per_hour`); the first «new receipt» line goes at once, the next 10 minutes are counted and one
    «N more» line follows; a confirmed receipt is declined by the manager only, the reason is optional, and the
    declined receipt stays visible to the accountant.
  - **Python 3.11 is the minimum** ([docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)); tested on 3.11 and 3.12.
- **What it does not do** — the 60-day term does not delete the person, their tasks or messages. The «N more» line is
  not sent by a timer. The accountant cannot decline a receipt.
- **Tests** — `tests/test_member_days.py`, `tests/test_receipts_flood.py`, `tests/test_mail_microsoft.py`.

## 1.0.0 — 11.12.2026 · receipts and «Accounting»
- **What**
  - **«🧾 Receipts»** (`scripts/receipts.py`, [docs/RECEIPTS.md](docs/RECEIPTS.md)) — a person photographs the receipt
    and fills in four steps on one screen: the photo, the amount, what it was for, where it belongs. The page says what
    is still missing. Someone above the person confirms, asks or declines with a reason; the accountant marks the
    refund — whole or a part with a reason; the person marks «Money arrived» or «Not arrived yet». A question returns
    to the step it came from. Every step is a line in the history of the receipt.
  - **«📒 Accounting»** (`scripts/books.py`, [docs/BOOKS.md](docs/BOOKS.md)) — one tab for the accountant: tiles with
    open supplier invoices, receipts to refund and their total, receipts not confirmed yet, money that has not arrived;
    under them the receipts of the month by kind of expense and «⬇ Download the table» (CSV). Read-only. The tab
    takes the place of «Invoices» in the row of tabs; the invoices page itself is as it was.
  - **A notification leads to the place** — a line about a receipt has the button «🧾 Open receipts» that opens the
    list where the person can react.
- **Rules kept in the code** — a receipt is not sent without the photo, the amount and the place; nobody confirms
  their own receipt and an accountant does not refund their own; a receipt stays visible to the accountant whatever
  happened to it; FLOKTRON does not delete receipts or their photos; a notification carries no amount; the photo is
  saved without EXIF and opens only for its owner, the people above them and the accountant.
- **Nothing else is touched** — the module is new files and a few lines that connect it to the phone page. Off by
  default: `channels.receipts.enabled: true` switches receipts on (the team chat must be on).
- **Not in this version** — reading the amount and the date from the photo of a receipt and the warning about the same
  receipt handed in twice.
- **Checks** — `tests/test_receipts.py`, `tests/test_books.py`; a fictional company.

## 0.99.90 — 10.12.2026 · groups in «Team», «👤 About me» and the member card
- **What**
  - **Groups (nodes) in «👥 Team»** — two tabs, «🧩 Nodes» and «👤 People». «＋ New node» in three steps: the kind
    (office, site, crew, department) and the name, the head, the people with their role on this node. One person can be
    on several nodes; a person already in the team is added to a node **without a new invite**. The node's conversation
    in the team chat is made by itself; a member can leave it with «🚪 Leave» in the conversation.
  - **A site is a node of the team** — sites are shown among the nodes of «👥 Team»; a new node of the kind «site»
    gets its site and passport at once, and the node has «📌 Site passport». The sites page no longer has its own long
    form: «🏗 New site» opens the wizard in «Team», «🚗 Vehicle / machine» is added on the sites page. A node with a
    passport is not renamed (the conversation and the passport hang on the name).
  - **The sites page and the page of one site in tiles** — a head card with the name and the stage, quick tiles
    (conversation, new entry, archive, print), folding blocks as tiles; rare actions (the stage, the archive of the
    site, its journal) are at the bottom under «⚙️ Managing the site». Only the layout: rights and data are as before.
  - **Work time of the manager is switched like everyone's** — a person written in `config.yaml` (the manager who set
    FLOKTRON up) could not be changed in «Team». Now the list of people has «⏱ Switch work time on / off» for them:
    on — the same Start / Pause / End card on the phone and the buttons in the bot, off — neither. The switch is kept
    in `data/team.json` (`time_own`); `config.yaml` is not rewritten.
  - **Connecting a new person goes without stumbling** — four fixes found on a live trial. A messenger that makes a
    picture of the pasted link (WhatsApp, Telegram and the like) is no longer taken for the person: nothing of the page
    is given to it, no device is remembered and no «new device» message goes to the manager. A link that has run out
    with no phone added (a card made days ago, a person added again) is replaced by a fresh one as soon as the manager
    opens «Message». A name the manager changes in «Team» is the name everyone sees, also when the person had written
    another one in «About me». «Reports to» lists only people who have come in (a device on the page or the bot).
  - **A question in the manager's voice note gets an answer** — a voice note of the manager with a question is saved
    to the notes as before and also goes to the review queue; the answer comes back as «🔎 №N» in Telegram and is
    written under the question in the note. A reply to «📝 Saved to Notes» asks for the answer too. Setting
    `telegram.voice.ask` (on by default when `telegram.triage.run` is set). Details — `docs/TELEGRAM.md`.
  - **Fix: the answers of the review were not sent after a change of Python** — `scripts/triage.py` now restarts
    itself with the bot's own interpreter when the system `python3` has no PyYAML.
  - **A head or a crew leader makes groups too** — «🧩 My groups» (`/m/nodes`): only with their own people (those who
    report to them, down the chain) and only the groups they made or head. Everything else in «Team» stays with the
    manager.
  - **«Team chat only, without the bot»** in «Add a person» — for someone who only needs the team chat: no bot invite
    is made, the message to send holds one link to the page, work time is off, and a nickname is accepted. With work
    time on, a name and a surname are asked for (two words).
  - **A node can be renamed** — «✏️ Change» → «Name». The people, their roles, the head and the node's conversation
    with its history move to the new name. The head is picked from the people of the node.
  - **After «Add a person»** the page shows a «Done» panel with the message to send instead of staying on the form;
    when no outgoing mail is set up, the letter buttons are not shown.
  - **«👤 About me»** (`/m/me`) — every person, the manager too, fills in a card about themselves: the name everyone
    sees, how to address them, position, work phone and e-mail, a few lines, trades and skills, licences and permits,
    hobbies (shown to the others only when the person ticks so), a photo or an avatar (JPEG, reduced on the phone to
    256 px, 90 KB at most). After «Save» the finished card is shown. The others open the card by a tap on the photo
    or the name in the team chat; the photo stands in the list of private conversations.
  - **«📤 Take my card»** — the person downloads their own card: a FLOKTRON file (JSON) and a contact card (vCard).
    Contacts, photo and hobbies go into the file only when ticked. **«📥 Fill in from a file»** in «About me» fills the
    form from such a file; the person checks it and presses «Save» themselves.
  - **A private message to a person who has not opened the app yet** — private conversations are sealed with the key of
    the recipient's phone, and the key appears when the person first opens their page. Until then the text waits on the
    sender's phone under a «⏳ … will be sent by itself» line; the recipient gets a reminder on their page and, when
    connected to the bot, in Telegram (no name, no text; at most once in 6 hours per pair). The key is now made on the
    first opening of `/m`, not only in the team chat; when it appears, the waiting messages go out by themselves
    (table `dmwait`, `POST /m/chat/wake`). Files do not wait in this queue.
    The reminder and the «… has opened the app» line stand at the top of the person's page, marked, with a button
    that opens that conversation; the waiting messages also go out from the main page (on opening and every 30 s).
  - **A person just added** does not get the earlier messages of «Whole team» and of their groups counted as new:
    the count starts from the moment of adding (table `joined`; «seen» marks are not touched).
  - **Empty conversations of groups that are gone** are removed from the team chat by themselves; a conversation that
    holds messages stays until the manager archives it.
  - **The «🔐 Allow / No» question stands at the very top of `/m`**, can be put aside with «×» or a swipe until the
    next opening (the question keeps waiting), and leaves the page by itself after the answer.
    Once answered, the question is not offered again on a reload of the page. The question in Telegram now names
    which FLOKTRON asks: the company and the address of the page.
  - **Pull down to refresh** on `/m` when it is opened from the home screen (not while a text is being typed).
- **Who sees a card** — the person, the manager, and those who may write to the person privately in the team chat.
  Nobody but the person can change it. Hours, pay, messages, the role and the groups never go into the card file.
- **Where it is kept** — `data/profiles.json` and `data/profile_photos/` on the company's computer (owner-only);
  removed together with the person's data when the person is erased. Nodes are kept in the sealed `data/team.json`.
- **What it does not do** — the card is not checked by anyone: skills and licences are the person's own words, not a
  confirmation. The file is handed over by the person; FLOKTRON sends it nowhere.
- **Tests** — `tests/test_team_nodes.py`, `tests/test_about_me.py` (6), `tests/test_team_phone.py`,
  `tests/test_phone_bar.py`.

## 0.99.89 — 10.12.2026 · every invitation link lives 24 hours
- **What** — one rule for a worker, a team lead, a manager, a partner and a debugger: the link lives **24 hours**, a
  longer term cannot be set.
  - the bot invite (`worktime.py invite`, «➕ Add a person» and «📨 New invite» in «Team»): the term is a moment
    («until 11.12.2026 09:50»), not a day; the choice «2 / 7 / 14 days» is gone from the form; `--hours 1…24` makes it
    shorter, the old `--days` is accepted and not used;
  - links made **before** the update and not used yet are cut to 24 hours from the update (or their old day, when that
    comes earlier) — the first time the bot or «Team» looks at them;
  - a code written by hand in `worktime.invites` works for 24 hours from the moment the bot first sees it
    (`data/worktime_invites_seen.json`);
  - the «confirm your address» letter: 24 hours from the moment it was sent — also for a letter sent earlier;
  - a partner letters code `FLK1-…`: 24 hours; the code names the day, the inviter keeps the exact moment and refuses
    an acceptance that comes later;
  - a debugger's one-time link: 24 hours at most (`telegram.debuggers.link_hours` above 24 counts as 24).
- **What it does not change** — people who already joined stay in; the sign-in on a person's page (24 hours for the
  first phone, since 0.99.11) and the partners' page code (24 hours) were already so; the address of a person's page
  (`key_days`, 90 days) is not an invitation and is protected by the sign-in on the phone.
- **Tests** — `tests/test_invite_24h.py` (9).

## 0.99.88 — 08.12.2026 · «Team» on the phone says when the sign-in has closed
- **What** — the answer «locked» now gets its own text: the sign-in has closed, nothing was saved. After that message
  the page opens the sign-in again (Face ID, fingerprint or code) without asking «close without saving?»; the form is
  kept as a draft, as before, and «👥 Team» offers it with «Continue».
- **What it does not do** — the sign-in does not stay open longer; the desk on the company's computer is not affected
  (it has no sign-in of this kind).
- **Tests** — `tests/test_team_signin_closed.py` (4).

## 0.99.87 — 08.12.2026 · manager profile — working rules for any AI assistant
- **What** — `docs/MANAGER_PROFILE.md`: 12 questions (part A), a profile text to paste into any assistant (part B,
  25 rules), a rule journal the assistant keeps — it proposes «RULE (date): what · why» after a correction and adds it
  after «yes» (part C), and a 10-minute check with 8 requests (part D). Works in any assistant, also a chat in the
  browser, without FLOKTRON. In FLOKTRON: setup wizard step 1a writes `data/library/MANAGER_PROFILE.md`
  (`templates/manager_profile.md`), and `AGENTS.md` reads it right after itself. The text of the profile is CC BY 4.0.
- **What it does not do** — in a chat the rules hold while the assistant sees the profile; no program checks them
  there. The profile never overrides `AGENTS.md`: a line that asks for more access, a new recipient or a step without
  «yes» is not followed. Nothing is sent anywhere — the profile stays in the company's folder.
- **Tests** — `tests/test_manager_profile.py` (5).
## 0.99.85 — 08.12.2026 · old ray letters fade, the icon number follows the panel
- **What** — a ray whose last letter is more than 7 days old, with no open task and no «Cannot» / «Question», is
  faded and says «last letter N days ago». The open panel puts the current «needs your attention» number on the app
  icon every 30 seconds.
- **What it does not do** — nothing is hidden or deleted: the faded ray still opens its breakdown.
- **Tests** — `tests/test_ray_old_and_badge.py` (4).

## 0.99.83 — 08.12.2026 · a read message can be removed from the phone page
- **What** — each message has «🗄 Remove»; a swipe to the right does the same. The manager also has «💤» — tomorrow,
  in 3 days or in a week — and the message comes back on that day. A removed message goes to «Closed recently» with
  «undo»; a put-off one — to «💤 Put off» with «bring back now». The press is one line in the answers journal (kind
  `inf`, the id of the feed line) and counts only for a message in this person's own feed. The number «Needs you»
  counts tasks only, as before. A feed line without an id stays a plain card.
- **What it does not do** — the message itself is not erased from the feed file; the page shows 10 messages at most.
- **Tests** — `tests/test_channels.py` (+1): remove, put off, bring back, someone else's message is refused.

## 0.99.82 — 07.12.2026 · only today's audio summary plays on its own
- **What** — after sending a new summary the bot deletes its earlier summaries from that chat, so only the newest one
  stays (the message ids are kept in the bot state as `pulse_msgs`). Telegram lets a bot delete its own message for
  48 hours: an older one, or one the bot never recorded, stays and can be deleted by hand once. A week starts on
  Monday: the scheduled run erases the audio of earlier weeks (`pulse_<date>.m4a/.mp3` in `telegram.voice.pulse_dir`;
  the `.txt` stays). `/pulse` deletes the earlier message too, but never erases files.
- **The page** — the player keeps «This week» (from Monday to today) instead of the last 7 days. An older summary plays
  only when you choose it; nothing starts by itself after the current one.
- **Tests** — `tests/test_pulse_week.py` (7); `tests/test_channels.py` now counts the week from Monday.

## 0.99.81 — 07.12.2026 · a short video for troubleshooting
- **What** — `telegram.debug_shots.video: true` (off by default): a video or a GIF-like animation from a manager or a
  trusted debugger is saved next to the screenshots — 20 MB at most, the same `keep_days` (30) and `max_mb` (300),
  one line in `shots.jsonl` and in the debuggers' journal. The bot checks by the first bytes that the file is a video
  (MP4 / MOV / WebM) and wipes the notes a phone writes into an MP4 / MOV — the place, the device, the date («udta» /
  «meta» inside «moov» become empty boxes; the picture and the sound are untouched). It never opens, plays or
  re-encodes the video. A video sent «as a file» is not fetched: the sender is asked to send it «as a video».
- **Limits** — the review assistant sees the caption, not the video. Videos travel through Telegram's servers without
  end-to-end encryption, like photos: no screens with passwords, keys, bank data or other people's personal data.
- **Tests** — `tests/test_debug_video.py` (6).
## 0.99.80 — 07.12.2026 · the search of the team chat finds a name in any alphabet
- **What** — every line the search looks in (a conversation, a person, an archived conversation) also carries a search
  key: Cyrillic turned into Latin letters, Latvian and other marks dropped, sh/ch/zh/kh/ts and j/y folded
  (`scripts/team_chat.py`, `fz()`); the page makes the same key from what is typed (`FZ_JS`). «Nikolaj», «Nikolay» and
  «Nikolajs» find «Николай»; «sharov» finds «Šarovs» and «Шаров»; «Julija» finds «Юлия».
- **Data** — nothing new is stored; the key is made when the page is drawn.
- **Tests** — `tests/test_search_alphabets.py` (16, fictional names; the page and the computer give the same key).

## 0.99.78 — 07.12.2026 · «👁 Seen» also on the task's card in «Tasks»
- **What** — the card of a task from the team chat has the same «👁 Seen» button next to «Write about this task», until it
  is pressed; then «👁 seen 10:20». Only the person it is given to can press it (`POST /m/chat/task_seen` with the task key;
  the same check as in the conversation). Whoever gave the task sees «👁 seen HH:MM» in the conversation, as before.
- Tests: `tests/test_chat_task_seen.py` (+1).
## 0.99.77 — 07.12.2026 · which installation a notification is from, and why a device stays silent
- **What** — `channels.chat.push_title` (up to 40 characters, default «FLOKTRON») is the first line of the notification,
  in both forms of the signal (`scripts/team_chat.py`; the service worker in `scripts/channels_web.py` reads it too).
  `scripts/push_check.py` shows, on the sending computer, whether the signal is on, the public https address, the title,
  the sender's key and how many devices each person turned on there (delivery service name only); with a person it
  sends a test signal now and prints the answer of the delivery service.
- **Good to know** — a device turns notifications on for one installation, at its address. A phone turned on at the
  office computer's page hears nothing from a server at another address until 🔔 is turned on in that app too.
- **Data** — nothing new is stored; the check prints no device address, no key and no message text.
- **Tests** — `tests/test_push_title.py` (6, fictional company); `tests/test_team_chat.py` updated for the title.

## 0.99.75 — 07.12.2026 · notifications on a device do not pile up
- **What** — the device signal (`scripts/team_chat.py`) carries a tag per kind (`fk-m`, `fk-u`, `fk-v`, …) and
  `mutable`, so the app's own service worker shows it with that tag: a new notification replaces the older one of the
  same kind. Every page of the phone page and the team chat (`scripts/channels_web.py`, `CLEAR_JS` in `shell()`) closes
  the FLOKTRON notifications still shown on its device when it opens, comes back into view or is closed; what still
  waits is on the page and on the app icon. On a page with its own nonce script the clearing runs inside it, so the
  strict script policy is unchanged.
- **Limit** — at the moment the app is quit the clearing is an attempt: the system may end the page first. The next
  opening of the app clears them. The desk on the computer has no service worker, so it has nothing to close.
- **Who should look** — nobody has to do anything: the next opening of the app uses the new page.
- **Data** — nothing new is stored; the signal still carries no name and no message text.
- **Tests** — `tests/test_notifications_clear.py` (6, fictional company); `tests/test_team_chat.py` updated for the tag.

## 0.99.73 — 07.12.2026 · amounts from 1 000 in a PDF bank statement are read whole
- **What** — `scripts/invoices.py` reads an amount with thousand groups (space, no-break space, thin space; point or
  comma) as one number, and only where it starts after a blank, so a bank code like «HABALV22 123.00» stays 123.00.
  The payment details and the counterparty's name are taken over all their lines; the header of the next page is no
  longer glued to a payment. `scripts/gateways.py` (card payments in a PDF statement) reads «1 015.00» and the EUR line
  «1 045.86» of a foreign-currency purchase the same way. CSV statements were not affected.
- **Who should look** — anyone who checked invoices against PDF statements with payments from 1 000 €: run the
  invoice check again; an invoice that showed as «not found» may now show as paid.
- **Data** — nothing new is stored.
- **Tests** — `tests/test_statement_amounts.py` (11, fictional companies).

## 0.99.70 — 07.12.2026 · a system warning can be marked, and «Telegram» is no longer yellow every night
- **What** — on the desk a yellow or red line of «🩺 Systems» has ✅ / ⛔ / 💤 like every other line, and so has its
  twin in «Needs your attention». A marked line stays in «Systems», grey, with «✅ noted — waiting for the next check»,
  and leaves «Needs your attention», the counters and the count on the phone page. It turns green by itself when the
  check passes; a new state is a new warning. A job that fails on every run keeps its mark until the next day.
  «Telegram» is green while the last channel watch is not older than 26 hours and every channel answered; a channel
  that did not answer gets its own hint.
- **Data** — nothing new is stored: a mark is one line in `data/task_actions.jsonl` (kind `row`), as for any line.
- **Tests** — `tests/test_dashboard.py`, `tests/test_desk.py`.

## 0.99.66 — 06.12.2026 · «👁 Seen» on a task given in the team chat
- **What** — the person a task is given to sees a «👁 Seen» button in the task's line «📌 …» under the message, until
  they press it or close the task. Only they can press it (`POST /m/chat/task_seen`). Whoever gave the task sees
  «👁 seen 10:20», and the task no longer counts as «not opened» on the office dashboard. «Forward» stays a plain
  message; «as a task» stays an instruction with ✅/⛔ and now «👁 Seen».
- **Kept** — the task key, who pressed, when; no text; 90 days (table `taskseen`, docs/DATA_AND_LOGS.md).
- Tests: `tests/test_chat_task_seen.py` (4).
## 0.99.65 — 06.12.2026 · what a department got is seen in the crew's conversation
- **What** — `telegram.departments.to_chat: true` (off by default, needs the team chat on): every 20 seconds the bot
  passes each new item to the crew's conversation of the same name — a picture or a PDF as a file, the rest as a line
  «📥 To the department №N» — in the name of who sent it (or the manager's with the sender's name, when the sender is not
  in that conversation). The crew gets the team chat's usual «new message». Each item goes once; the first time, the
  last 2 days only; at most 5 a pass; what did not go («too often») goes in the next pass.
- **What it does not do** — the bot does not open or read what was sent; a note is data, shown as text. A voice
  message and an Office file go as a line with the file's name — the file stays in «🗂 Departments».
- Tests: `tests/test_dept_relay.py` (4).
## 0.99.64 — 06.12.2026 · emoji in a text file no longer look like a scrambled file to the backup check
- **What** — `scripts/backup_guard.py`: only the specials block U+FFF0–U+FFFF (the replacement character � and its
  neighbours) still counts as garbage, together with control characters, as before. Random bytes, control characters,
  replacement characters and a second extension (`report.xlsx.k3x9`) are found exactly as before.
- Tests: `tests/test_backup_guard.py` (+2).

## 0.99.61 — 06.12.2026 · departments on the desk and the phone; a digest a few times a day
- **What** —
  - **new `scripts/dept_desk.py`: «🗂 Departments» on the desk** — one block per department: new, today, 30 days, who
    sent what and when, the pictures. Per item ✅ taken, ⛔ rejected, 💤 later (1–30 days, then new again), 📌 in work,
    ↩ no mark; «✓ Seen» per department;
  - **💬 Task** — the manager's words go to the crew's conversation of the team chat, naming who sent the item and its
    number; the item goes to 📌. **🏗 To a site** — an entry of the site's passport with the picture; the item goes to ✅;
  - **the manager's phone**: «🗂 Departments» on `/m` (`/m/dept`), the same block and buttons — manager only, after the
    key and, from outside, after the sign-in protection;
  - **the digest** (`telegram.departments.digest`, off by default): at 09:00, 13:00 and 18:00 one message to the
    managers — how many came into each department, of which kind and from whom. Nothing came — no message.
- **What it does not do** — the digest has counts and names only; what was sent is not opened, quoted or attached.
  A file is given only by a name in that department's journal, only with the page's key. Sorting by topic and a review
  by the assistant are not here yet.
- Tests: `tests/test_dept_desk.py` (6), `tests/test_departments_digest.py` (4).

## 0.99.60 — 06.12.2026 · departments in the bot; into a crew from the team; a debugger in a department; a dropped download retried
- **What** —
  - **new `scripts/departments.py`** and `telegram.departments` (off by default): the manager lists the departments
    and the chat ids of their people. A person of a department sends a picture, a file or a note — the bot answers
    «✅ Taken into Marketing, №27» and files it under `data/departments/<id>/`;
  - **which department**: one — no mark; several — `#marketing …` or `marketing: …`; no mark — one question with
    buttons, also for an album;
  - **a department's person who is also a debugger**: a picture without a mark asks «Where does this go?» with the
    department(s) and «🛠 Troubleshooting»; `#debug` goes to troubleshooting at once;
  - **what is taken**: pictures, PDF, text, tables and documents without macros, up to 20 MB; the kind is read from
    the first bytes, never from the name; EXIF and location are cut from pictures;
  - **limits**: 50 items a person a day, 5 people a department, files kept 30 days (`--purge`);
  - **«👥 Team» (`scripts/team.py`)**: «➕ member» on a crew lists the team — pick a person, no new invite, the page
    link stays; who is already there shows «✓ already in the crew»; «✖ Out of «crew»» on a person (they stay in the
    team). The search reads Cyrillic and Latin alike: «Andris» finds Андрис, «петерис» finds Pēteris;
  - **the bot**: a short network drop while it fetches a file from Telegram is tried twice more before «Not saved».
- **What it does not do** — the bot never opens, reads or runs what was sent; nothing is sorted by topic and nothing is
  pushed to the manager at once. A team member's plain words stay the work chat unless they name a department. Voice
  messages are not taken into departments yet.
- Tests: `tests/test_departments.py` (10), `tests/test_departments_debugger.py` (5), `tests/test_team.py` (+2);
  fictional people and files.

## 0.99.59 — 06.12.2026 · Place requests: a line from another day shows its date
- **What** (`scripts/place_page.py`, `when`) — today's lines keep the time («15:02 · Anna»), older lines show the date
  («05.12 15:02 · Anna»); the same for the time of an answer («✅ 05.12 15:02»). Only the view changes.
- Tests: `tests/test_place_page.py` (fictional data only).

## 0.99.57 — 06.12.2026 · Live phone and desk: new things appear by themselves, dark mode, people on sites, pins lead to their place
- **Phone** (`scripts/channels_web.py`, `scripts/team_chat.py`)
  - New cards appear on top by themselves in the calm mode when nobody is using the page; a card decided elsewhere
    fades; numbers change in place; the scroll stays. While someone is busy — the old «Something new» button.
  - «🔴 Urgent» and «waiting for your answer» lines of the team chat come first on the page.
  - 🌓 / ☀️ / 🌙 in the header: as the phone, light or dark (a cookie of this phone); dark mode meets WCAG AA on every page.
  - «🛠 Work» — «At work now» and «📍 Confirm place» on a tab of their own for the manager and the requesters.
  - «Needs your attention»: each kind leads to its page on the phone where there is one.
- **Desk** (`scripts/desk_view.py`, new; `scripts/desk.py`, `scripts/sections.py`, `scripts/dashboard.py`)
  - 🌓 / ☀️ / 🌙 at the bottom left; dark mode meets WCAG AA (15 places fixed, also the stand-alone dashboard file).
  - «▸ Collapse all / ▾ Expand all» and ▾ / ▸ on every block; long lists show 5 lines and «▸ Show all · N».
  - Lists refresh by themselves once a minute when the page is quiet — shown again at the same place, new lines lit up;
    the full page refresh is hourly.
  - 📌 a pinned line says «↗ <block>» and a click leads to the line in its block.
  - «📍 People on sites» in «Sites and people»: per open site who is on shift, check boxes, 🔴, «📍 Ask the marked» and
    the site's report (`GET /sites/ping`, `POST /sites/ask` — this computer and the desk token only, the manager's name).
- **People of a site** (`scripts/place_page.py`, `scripts/sites.py`) — the same block on the site's card on the phone;
  a request asked from a site carries it (`"sid"`), writes a line in the site journal and shows in the site's report.
  Names are found in any alphabet (Cyrillic or Latin, with or without diacritics).
- **A point right after a place answer** (`scripts/bot/telegram_bot.py`) — a location within 2 minutes of answering a
  request outside the shift asks «Start the shift at HH:MM with this point? ✅ / ✖» instead of starting it.
- **Work time** (`scripts/worktime.py`) — marks of a person who left the team are shown with «🗄 no longer in the team»
  and do not go to «Needs your attention».
- **Safety** — every new route behind the existing key or desk token; bodies ≤ 300 bytes, ids by pattern; the theme
  cookie only returns to a page of /m; texts escaped. No new data is collected.
- **Docs** — `docs/CHANNELS.md`, `docs/DASHBOARD.md`, `docs/SITES.md`, `docs/WORKTIME.md`.
- Tests: `tests/test_phone_theme.py`, `tests/test_site_ping.py`, `tests/test_place_then_start.py`,
  `tests/test_desk_view.py`, `tests/test_worktime.py` (fictional data only).

## 0.99.56 — 06.12.2026 · What the debuggers send — on the desk and on the phone, with a status for each
- **What** (`scripts/debug_desk.py`, new) — the block «🐞 Debuggers» on the desk (section «System», 📌 brings it to
  Home) and on the manager's own page `/m/dbg` (a card on /m, buttons for a finger). One folded box: 📌 In work,
  🆕 New, 💤 Put off, ✅⛔ Decided. A line opens a window with the pictures, the note, the assistant's review and its
  checks. Per item one set of buttons: ✅ fixed, 📌 in work, ⛔ rejected, 💤 put off (tomorrow, 3 days, a week),
  ↩ new again — one line of kind `state` in `data/debug_journal.jsonl`, written only through `debuggers.log`.
  - **🔎 «Is it fixed already?»** — a manager's note that goes on from the item; `data/triage_poke.request` asks the
    bot to start the assistant now (`scripts/bot/telegram_bot.py` `triage_req`, same limits as a new item from
    Telegram). The answer «Fixed / Not fixed / Not checked» comes in Telegram and appears in the block by itself.
  - **🛠 A task for the assistant** — `data/debug_tasks/dbg-N.md` (what was sent, the pictures, the review, the checks;
    everything sent is in blocks marked as data) and one line copied for the chat with your own assistant; the item
    goes to 📌. Nothing is started and no code is changed by the desk.
  - **✉️ Ask FLOKTRON** — a text for support@floktron.com without the pictures; e-mails, phones, IBANs, links and long
    keys are cut out. It is shown and copied — nothing is sent.
  - New items, answers and presses made on the other screen (desk ↔ phone) appear without a reload (asked every 15 s
    only while the page is visible). A check waiting for the assistant says so; an answer that came is marked «🆕 answer»
    until the item is opened.
- **Safety** — texts are escaped and are data, never commands; a picture only by a name from the journal, only from
  `debug_shots`, no links, JPEG / PNG by content, ≤ 25 MB, only with the page's key in a header; a press only with the
  key, a body of at most 300 bytes, a status from the list, an existing item; on the phone only a manager, from outside
  only after the sign-in protection. The desk's page policy now lets a picture fetched with the key be shown (`blob:`).
- **Docs** — `docs/DASHBOARD.md`, `docs/TELEGRAM.md` («The review queue»).
- Tests: `tests/test_debug_desk.py`, `tests/test_triage.py` (fictional data only).

## 0.99.55 — 06.12.2026 · the working day ends by the contract when the end mark is forgotten
- **Automatic end** (`scripts/worktime.py`, `worktime.auto_end`, off by default) — for a person with a contract end of
  the working day (`day_end` in «👥 Team», `worktime.day_ends`, `worktime.day_file` or `worktime.day_end`), the bot asks
  «Still at work?» `ask_after_min` after that time; `close_after_min` after it (if set) or at `close_at` (or when the open day is found later) the log gets a
  plain end mark at the contract end, `"by": "auto"`. The person is told the time and the hours and that a crew lead
  or the manager corrects it with a reason if it was different. «▶ Still working» keeps the shift open. Nothing starts
  automatically; a shift that began after the contract end and a person without a contract time are never closed. A
  `day_end` in «👥 Team» counts only while the person's work time is on.
- **Shown** — the day carries «closed automatically at 17:30 — the contract end» (not an alarm) on the dashboard and
  in the month table; the 20:00 question is not sent to people handled this way.
- **Docs** — `docs/WORKTIME.md`, `config/config.example.yaml`.
- Tests: `tests/test_worktime.py` (fictional data only).

## 0.99.54 — 06.12.2026 · The page on a phone stays still
- **What** —
  - `scripts/channels_web.py`: **calm by default.** While someone looks at the page, it does not reload by itself.
    After one's own ✅ / ⛔ / «later» the card goes away and the «waiting» number changes in place — no reload.
    Once a minute the page asks `GET /m/sig` — a short fingerprint of its tasks, messages and answers (behind the same
    key and sign-in as the page itself). A closed sign-in sends the page to the sign-in screen, as before. Every
    `check_hours` and on coming back to the app after 2 minutes or more, a changed fingerprint shows one button at
    the bottom: «🔄 Something new — show». Nothing moves until it is tapped.
  - `channels.web.refresh`: `{mode: calm, check_hours: 1}` by default; `check_hours`: 1, 2, 4, 8 or 24;
    `mode: reload` — the page reloads every 90 s while it is open, as before 0.99.54.
  - Sign-in by Face ID / fingerprint / code is not changed (`passkey.idle_min`).
  - `tests/test_calm_page.py`: calm by default, the option, bad values, the fingerprint, no key — nothing, the page
    script parses.

## 0.99.51 — 05.12.2026 · One link — one device; a schedule that stays silent is noticed
- **What** —
  - `scripts/passkey.py`: **one link of a person — one device.** A link that already has a device that signs in adds
    no other one and sends no «Allow?»; the page says so; the manager gets one line a day at most about a try, with
    «🔓 Turn off the old one». After that the link takes one new device the usual way. A device closed after
    `idle_days` comes back as before. **One request waits at a time** (a newer one replaces it), **at most
    `passkey.ask_hour` (3) in an hour** from one link. After «Allow» / «No» Telegram answers with the **result**
    (allowed, then «key created»; refused; expired — not added; replaced by a newer one; for a manager's device —
    not from Telegram). Switch: `channels.web.passkey.one_device` (on; `false` — as before). A manager's devices —
    unchanged (0.99.26, 0.99.27).
  - `scripts/install/schedule.py`, `install_mac.command`: before switching the schedule on — a plain warning when the
    folder sits in a place macOS protects (at the keyboard: «switch on anyway? yes/no»); right after — one background
    run at once and a plain answer: ✅ it worked / ⛔ macOS stopped it (with the way out) / ⏳ look at the log in a
    few minutes.
  - `scripts/health.py`: the morning line ends with **the time of the next check** («next 08.12 07:40») — no line by
    then means something is wrong; the «runs» row reads `data/launchd.log` and warns when macOS refused a background
    run.
- Docs: [CHANNELS](docs/CHANNELS.md) (point 4), [CORE_GUARD](docs/CORE_GUARD.md), [ANTIVIRUS](docs/ANTIVIRUS.md).
  Tests: `tests/test_one_device.py` (8), `tests/test_silent_schedule.py` (6).

## 0.99.45 — 05.12.2026 · Team chat: the archive of conversations — a person who left, their devices, fresh names
- **What** (`scripts/team_chat.py`, `scripts/team.py`, `scripts/desk.py`, `scripts/dashboard.py`) —
  - a private conversation or one about a task whose person is no longer in the team chat is **closed for everyone**
    and moves to the manager's new **«🗄 Archive of conversations»** (bottom of the conversation list): names, number
    of messages, dates — **never the text**; there **✖ Delete** removes it for good with its files, after a
    confirmation;
  - the manager can put a crew or task conversation away with **«🗄 To the archive»** and bring it back with
    **«↩ Bring back»**; «Whole team» — never; someone else's private conversation — never while both are in the team;
    «Write privately» / «Write about this task» brings a conversation back by itself (new `POST /m/chat/arch`);
  - switched off or taken out on the desk → the person's **device keys and notification subscriptions are deleted at
    once**; «Delete for good» in the desk's archive deletes their private conversations too; once an hour the
    clean-up does the same for anyone no longer in the company (it waits if no manager is found) and deletes private
    conversations where both people left;
  - a new person on the desk never gets the id of someone whose conversations are still kept;
  - the desk puts the team chat's conversation names into the dashboard **fresh on every showing** — no more old names
    until the next dashboard run.
- Nothing to set up. Data: two new fields on the conversation (when and by whom it was archived) —
  [DATA_AND_LOGS](docs/DATA_AND_LOGS.md). Tests: `tests/test_chat_archive.py` (9).

## 0.99.40 — 05.12.2026 · A site deleted for good takes its conversation with it
- **What** (`scripts/sites.py`) — «Delete for good» (only the manager, only from the archive of sites, with the name
  typed) now erases the messages of the site's crew conversation too, with their photos and files, through the same
  path as the age cleaning of the chat. The deletion journal of the chat gets one more line: who, when, the number of
  the site and how many messages — never the name or the text. The delete form says what goes.
- **Switch** — `channels.sites.conv_with_site` (on by default); `false` keeps the conversation as before: it goes by
  the usual keeping time of the chat, and the form says so.
- **Copies** — archives made earlier still hold the conversation until they leave the rotation of the backup (with the
  defaults about half a year at most) — [MOVE](docs/MOVE.md#a-deleted-site-and-the-copies).
- Nothing to set up. Tests: `tests/test_site_conv_delete.py` (6).

## 0.99.39 — 05.12.2026 · «📍 Confirm place» outside the shift — only when the person allows it
- **What** (`scripts/place_check.py`, `scripts/place_page.py`, `scripts/bot/telegram_bot.py`) —
  - each person has their own switch **«🌙 Place requests outside my shift»**, **off by default**; only the person turns
    it on or off — `/mesto` in the bot (a button under their own log) or the card on their page /m (new
    `POST /m/place/consent`); turning it on shows what it means, ending with «this is not an emergency service — in
    danger call 112»; every change is a line in `data/place_checks.jsonl` (who, when, bot or page), older changes are
    cleaned after `keep_days`, the latest choice stays;
  - with the switch on, the **manager** (only the manager — not a dispatcher or foreman) sees the person with 🌙 in
    `/mesto` and on the page; the request starts with «🌙 Outside working time. You may say no — no reason needed.»;
  - in the person's **quiet time** (quiet hours or «quiet» on their page) nothing is sent, «🔴 Urgent» too — the
    manager reads «quiet time now — not sent»; an 🔴 Urgent message in the team chat comes through as before
    (quiet settings kept outside this config: `worktime.place_check.quiet_cmd`, your own command — a failure
    counts as quiet);
  - at most `worktime.place_check.off_shift_day` (3) requests outside the shift per person in 24 hours;
  - «✖ Not now» and no answer read the same to the manager — «🌙 place not received» — in the bot, on the page and
    on the desk; the person's own log shows what really happened;
  - the point is not a «Start», work time is not counted.
- **What it does not do** — nothing changes for requests on shift; no background tracking; the manager cannot turn
  the switch on for anyone; it is not an emergency service. Why consent and not more: EDPB guidelines 05/2020 on
  consent, points 21–22 — [WORKTIME](docs/WORKTIME.md#confirm-place--one-point-on-request).
- Nothing to set up (the switch exists where «Confirm place» is on). Tests: `tests/test_place_off_shift.py` (10,
  fictional people).
## 0.99.36 — 05.12.2026 · one standard for every line: ✅ ⛔ 💤, the day journal, numbers you can read; «Needs your attention» leads to the place
- **A decided line leaves whole** (`scripts/desk.py`) — after ✅ or ⛔ the line is removed from the page, no grey trace
  stays; a note at the bottom offers «undo» for 8 seconds. The decision itself stays in the journal of presses. The
  dashboard shows only what is not decided yet.
- **The same buttons on every tab** — a line of any list block (opportunities, news, supply chain, coming up, offers,
  voice notes…) gets its own key `row:<block>-<hash of its link or title>` and the buttons ✅ / ⛔ / 💤 / 📌. Only the
  page changes: the sheets, the mail and the news sources are not touched. The «System» block has no such buttons.
- **💤 Later** — tomorrow, in 3 days or in a week: the line leaves and comes back by itself on that day. Written as
  `son:<kind>.<key>` with `until`; no new answer value, so the scripts that read ✅ / ⛔ never take it for «not needed».
  The desk accepts a date only from tomorrow to 60 days ahead.
- **Day journal** — «📅 Day journal» in «Needs your attention»: for each of the last 14 days what was done, what was
  not needed and what was put off (until when), with «bring back». Read only, from the journal of presses
  (`desk.journal`, `GET /journal` with the desk token); no new data file. Each press now also keeps the title of its line.
- **Numbers on the tabs** (`scripts/sections.py`) — one rule: a tab counts the lines with a yellow or red dot, Home also
  every line of «Needs your attention». Under the tabs: «🔔 Waiting for you: N», the tabs it is made of, and on a tab
  the very lines that are counted — a click leads to the line. The window title and the app icon show the same total.
  Everything is counted again the moment a line leaves.
- **The phone page** (`scripts/channels.py`, `scripts/channels_web.py`) — what needs you is the first thing on `/m`,
  the list under it; «Where tasks come» is folded and remembers its state. «💤 Later» for one's own tasks: the manager
  without a limit and with a choice of term; a worker once, a lead or a head twice, and only until tomorrow — then the
  task has to be decided, so the work keeps moving. The node counts the date and the tries from the journal, never the
  phone; an undo gives a try back only on the same day.
- **Checked against** — someone else's or an invented task (403), a date from the phone (ignored), a nested or spoiled
  key (400), a spoiled line in the journal (hides nothing), text in the request (not stored from the phone; on the desk
  the title is cut to 160 characters and shown as text, never as HTML).
- Not in this version: the «No answer» block with the delivery journal, tabs and pins on the phone page.
- **«Needs your attention» leads to the place, a ray shows what «Cannot» means:**
- **Needs your attention** (`scripts/dashboard.py`) — every line is a link to its block: the section opens, the page
  scrolls there, and on the desk the lines it is about light up for a moment (a ray, the invoices, the mail, coming up,
  the team chat, connections, sites, work time, cameras, the system). Every block now has an id (`b-<block>`).
- **Ray breakdown** — a click on a ray tile opens a panel: who answered the last letter and in what role (the ray's
  «Team lead e-mail» = ray lead; otherwise the role from «Team»: boss / head / lead / team member), when, what they
  wrote with «Cannot» or «Question» (the quoted letter and the signature are cut off), the escalation, the tasks of
  that letter (with the site, if the Tasks sheet has a «Site» column) and the person's team with its sites. A lead who
  cannot or asks comes first in «Needs your attention», in red; a team member's answer stays a warning and goes the
  usual way through the lead. Read only: nothing is written or sent.
- **The desk** (`scripts/desk.py`) — the panel opens and closes in place (the sections keep the address bar clean);
  a line of «Needs your attention» that points at a ray opens its breakdown.
- Tests: `tests/test_dashboard.py` (fictional data only).
## 0.99.33 — 05.12.2026 · the computer FLOKTRON runs on: folder, copy, trial, phones
- **The folder** — the security checkup now warns when the FLOKTRON folder is in iCloud Drive, Google Drive, OneDrive,
  Dropbox or Proton Drive (`scripts/neighbour.py cloud_place`), and the morning check («🩺 Systems») gets the line
  «place». Each table is now written next to itself and swapped in whole (`scripts/safe_xlsx.py`): a sync app or an
  antivirus never picks up half a file, and a table open in Excel is named. `SECURITY.md`, `docs/STORAGE.md` and the
  setup wizard say the same: the folder on this disk, copies in the cloud.
- **The copy** — `scripts/bases_backup.py`: `move.py pack` and the weekly `backup` carry the objects (`sites.db` and
  the passport files), the work conversations of the team chat with their files, and the partners. Private
  conversations and any conversation with its own deletion time are taken out of the copy before it is packed (the
  live base is not touched); device notification addresses too. `unpack` puts a base back only where none is yet.
- **The map** — `python3 scripts/move.py map` lists what the copy holds section by section (tables, journals, notes,
  letters, documents, voice, photos, meetings, work time, objects, team chat, partners, other): where, how much, in the
  last copy or not. A section can be left out on purpose (`move.sections`). The morning check gets the line «copy»:
  a section with files that was not in the last copy, or an unknown folder in `~/.floktron`, is a warning
  (`scripts/backup_map.py`, `docs/MOVE.md`).
- **The trial first** — `addons.py on` works only after `try` of exactly the same files ended without an error; a
  changed file needs a new trial. Switching the schedule on with no trial letter found (`--test`) says the order
  `--dry` → `--test` → schedule and asks once at the keyboard (`scripts/install/schedule.py`).
- **Phones** — `docs/TEAM.md` «Handing over a phone»: five things to check at the phone, with the iPhone note (web app
  notifications from iOS 16.4 and from the home-screen icon only) and «Call in Telegram» as the way for the others.
  The morning check gets the line «signals»: how many people of the team chat get no signal on the phone at all —
  a number, never names.
- Tests: `tests/test_node_rules.py`, `tests/test_addons.py` (fictional data only).

## 0.99.30 — 05.12.2026 · what you decided on the desk stays gone
- **The desk** (`scripts/desk.py`) — every time it serves the page it reads `data/task_actions.jsonl` again (presses
  from the desk, Telegram, the person page and the e-mail buttons; the last press wins, «undo» brings the item back)
  and the page drops those tasks, letters and invoices before anything is drawn — also from «📌 Pinned». A reload of
  the page or «🔄 Restart the desk» between two runs no longer brings a decided item back. Only the page changes: the
  dashboard file, the sheets, the mail, the calendar and the notes are not touched; ask for an item again and it is
  still there. «Remind tomorrow» on the update line and 📌 work as before.
- Tests: `tests/test_desk.py` (fictional data only).

## 0.99.28 — 05.12.2026 · open days closed the right way, no leftovers on the dashboard
- **Work time, manager fix** (`scripts/worktime.py`) — `worktime.py fix --end` on a day whose last shift is still open
  now closes that open shift (before, it moved the end of an earlier, finished shift of the same day). A mark the fix
  adds carries the person's name from that day, so a fix given by an id never renames the person — and a second start
  of the same person under another id stays a twin, not counted. A twin shift the manager has already fixed stays in
  «to check» but no longer asks for attention. The log is still append-only.
- **Meeting links** (`scripts/meeting_links.py`) — a letter with a meeting link but without a readable time («time —
  in the letter») is no longer shown once every date it names has passed (for example «webinar 02.12.26. 16:00»
  seen on 04.12). A letter that names no date is kept for three days, as before.
- **Team chat** (`scripts/team_chat.py`) — «task not opened» counts only people who are still in the team; tasks of a
  removed or test person no longer show on the dashboard.
- Tests: `tests/test_worktime.py`, `tests/test_meeting_links.py`, `tests/test_chat_seen_call.py` (fictional data only).

## 0.99.27 — 05.12.2026 · recovery codes for a manager's sign-in
- **Recovery codes** (`scripts/passkey.py`) — `python3 scripts/passkey.py codes` on the company computer prints ten
  one-time codes for a manager who already has a device. They are shown once: write them on paper and keep them apart
  from the phone. The program keeps only their hashes (`data/passkeys.json`). On a new device, after «Add this
  device», the page shows a «Recovery code» field next to «confirm on a device already added»; a right code allows
  that one device, and the usual «Continue» with Face ID / fingerprint / code follows.
- **Limits built in** — one code works once; five wrong codes in an hour close the field for an hour; a code is taken
  only for the manager's own request and within its 10 minutes; under the lockdown codes do not work. Each use and
  each wrong code is told to the managers in Telegram (the device, how many codes are left) — the code itself is never
  sent or logged. `codes` again makes a new set and ends the old one; `codes-off` cancels them; `list` shows how many
  are left. Nobody gets codes by default: without the command there is no field on the page.
- **What it does not do** — whoever holds the paper with the codes and the manager's personal link can add a device:
  keep the paper as you keep a spare key. Codes do not open the page by themselves and do not confirm actions — they
  only allow a device to be added. With `manager_telegram: true` there are no codes (Telegram buttons decide).
- **The page scrolls to the answer** — after «Add this device» the line under the button (and the code field) could
  stay below the screen on a phone, so the tap looked like it did nothing. The page now scrolls to it.
- **Docs** — `docs/CHANNELS.md` («A manager's own devices»), `docs/TELEGRAM.md`, `SECURITY.md`.
- Tests: `tests/test_recovery_codes.py` (10, fictional data only).

## 0.99.26 — 04.12.2026 · the manager's Telegram account alone no longer decides the phone check
- **A manager's own devices** (`scripts/passkey.py`) — for a manager who already has a device, «Allow» a new device
  and «Turn off protection» are no longer Telegram buttons. A new device is allowed by a device already added (the
  request is at the top of the manager's page, the answer is signed by Face ID / fingerprint / code) or on the company
  computer: `python3 scripts/passkey.py allow`. Turning off: `python3 scripts/passkey.py off <id>`.
  `python3 scripts/passkey.py list` shows devices and what waits. Other people's devices — as before.
  `channels.web.passkey.manager_telegram: true` brings the buttons back.
- **The confirmation of actions does not go back to buttons by itself** (`scripts/action_gate.py`) — every device of
  the managers closed → the question goes to the page and waits; Telegram says that no device can sign now and how to
  bring one back. The line about a closed device says it too. `actions.fallback: telegram` — buttons, as before.
- **Lockdown** (`scripts/lockdown.py on | off`, new) — one command on the company computer for the hour when the
  manager's Telegram account may be in other hands: the page is closed from outside, open sign-ins end, Telegram
  presses that change protection are skipped, nothing is confirmed, the bot takes nothing from manager chats and
  debuggers. Turned on and off only on that computer. One line on the dashboard while it is on (`scripts/health.py`).
- **What it does not do** — a manager who never added a device is still asked and allowed through Telegram (add the
  first device during setup); the lock does not get the Telegram account back and does not change the bot token;
  messages already in the bot's chat stay readable for whoever holds the account. No recovery codes yet.
- **Docs** — `docs/ACTION_GATE.md` (honest limits), `docs/CHANNELS.md` («A manager's own devices»),
  `docs/TELEGRAM.md` («If the manager's Telegram account is taken over»), `SECURITY.md`.
- Tests: `tests/test_manager_lock.py` (14, fictional data only).
- Thanks to Mariia Krasnorutska for reporting the manager sign-in issue.

## 0.99.24 — 04.12.2026 · reply to the assistant's answer in Telegram — the same conversation
- **«Reply» on «🔎 №N» goes on with the conversation** (`scripts/bot/telegram_bot.py`) — text, a voice note (transcribed
  on this computer as before; with `notes_dir` it is not a note) or a picture. The reply is a new item of the queue
  that goes on from №N; the bot says «💬 №M — goes on from №N. The answer comes here.» (`telegram.debuggers.texts.follow`).
  Only a manager, only with the journal on, only a reply to the bot's own answer; a command stays a command.
- **The assistant gets the earlier words** (`scripts/triage.py`, `scripts/debuggers.py`) — the journal line keeps
  `follow`; `triage.py --json` gives `follow` and `thread` (the first message, the answer, the next reply …, at most
  12 lines, oldest first). No session of the assistant is kept: the conversation is the journal. The answer starts
  «🔎 №M … · ↩ №N», so a reply to it goes on further.
- **prompts/59_triage.md v0.2, point 3a** — answer the new words in the context; «no» is a decision; a «yes» still
  changes nothing from here — say what is done next and by whom.
- Tests: `tests/test_triage_reply.py`. Docs: docs/TELEGRAM.md → «The review queue».

## 0.99.21 — 04.12.2026 · an audio file in the bot is a voice message; the manager's voice goes to «Notes»
- **An audio file = a voice message** (`scripts/bot/telegram_bot.py`) — `.m4a`, `.mp3`, `.aac`, `.wav`, `.ogg`, `.opus`,
  `.flac`, `.caf` sent as a file or as music is transcribed the same way, on this computer; the file keeps its own
  extension. Only the team; strangers get nothing. Over 20 MB (the Telegram limit for bots) — «please split it».
- **The manager's voice → «Notes»** — with `telegram.voice.notes_dir` (e.g. `"../data/notes"`) a voice message or an audio
  file from `manager_chat_ids` becomes a note `#voice` titled «🎙 date time · file name», up to `notes_max_seconds`
  (20 min); the bot answers with the text. Off by default; the team's voice messages stay reports.
- Tests: `tests/test_audio_notes.py`. Docs: docs/VOICE.md, config.example.yaml.

## 0.99.18 — 04.12.2026 · a crew to the archive and back; the crews' conversations in one line on the dashboard
- **«👥 Team» → «🗄» on a crew** (`scripts/team.py`) — the crew leaves the list, its people stay in the team without a
  crew: page links, the bot and private conversations do not change. «🗄 Archive of crews» at the bottom of the list:
  «↩ Bring back» (the crew returns to those of its people who still have none) and «✖ Delete for good». Kept in the
  sealed `data/team.json` under `crews_archive`; the log has counts only, no names. A crew with people written in
  `config.yaml` is changed there.
- **Team chat** (`scripts/team_chat.py`) — the conversation of a crew in the archive leaves the lists while nobody
  belongs to the crew; nothing is erased, and it is back as soon as the crew has people again.
- **Dashboard** (`scripts/dashboard.py`) — in «💬 Team chat» the crews' conversations are one line «🏢 Crews and
  offices (N)» with the count of new messages; a press opens them. Titles and counters only, as before.
- Tests: `test_a_crew_goes_to_the_archive_and_comes_back`, `test_the_list_has_the_archive_of_crews`,
  `test_the_crews_conversations_are_one_line_in_the_chat_card`.

## 0.99.16 — 04.12.2026 · the review of the work: «✅ Accepted» / «↩ Redo» after «done», the redo count, the week of the crews
- **Team chat → tasks** (`scripts/team_chat.py`, `docs/TEAM_CHAT.md`) — off by default, `channels.chat.review:
  {enabled: true}`. After «✅ done» on a task made from the chat, the person who gave it gets «✔ Check» with **✅ Accepted**
  / **↩ Redo**. «↩» opens the task again for the person, with the reason written in reply; the photos and details go to
  «💬 Write about this task» as before. «Done» again → the check comes again («after redo 1»). The status line of the task
  adds «⏳ to check», «✔ accepted», «↩ redone: N».
- **The week of the crews** — Monday after 08:00 every manager gets one message: per conversation where tasks were given
  — given · done · accepted · redone · open for 7 days (`week`, `week_day`, `week_hour`).
- **Not done** — tasks to oneself, «⛔ not needed» and tasks given before switching on are not checked. Counts of tasks
  only: no grade or ranking of a person, no pay, no automatic decision.
- **Storage** — tables `review` and `rvmeta` in the chat base (made on the first start, nothing to do);
  `docs/DATA_AND_LOGS.md` has the line. EN / LV / RU.
- **Tests** — `tests/test_work_review.py` (6); `tests/test_team_chat.py` knows the two new tables.

## 0.99.14 — 04.12.2026 · passport entries: you see what was saved and where; edit, copy, archive, journal; the archive of sites
- **Sites → passport** (`scripts/sites.py`, `docs/SITES.md`) — after saving, the page goes to a green line «✅ Written
  to the passport · №N · date · kind · photos: k» and outlines the entry; it says where the entry is kept (the
  database of «Sites» on the company's computer, not the phone's «Photos», not «Downloads») and how many photos
  arrived if fewer than chosen. Every entry has a number and its own link `/m/site/e?id=N`.
- **«✏️ Edit»** — kind, text, reference, date, add or remove photos. The previous version stays in «🕓 The entry's
  history» with who and when; a removed photo is kept there. A worker proposes a change, the crew leader accepts or
  declines it; the card «🏗 Sites» counts it.
- **«🗄 To the archive» / «↩ Back to the passport»** — an archived entry leaves the passport, the search and the print
  and stays under «🗄 The passport archive». **«Delete for good»** — only the manager, only from the archive.
- **«🧾 The site journal»** on the page of a site and «🧾 The entry's journal» on the page of an entry: who and when,
  the number of the entry and what changed — never the text of an entry. Storage: new columns `entry.arch`,
  `entry.arch_by`, `entry.upd`, `efile.gone`, `slog.entry` and the table `ever`; an older base gets them on the first
  start, nothing to do. EN / LV / RU.
- **«⧉ Copy»** an entry — the form opens filled with its kind, text and reference (no photos); saving makes a new
  entry. The manager deletes an entry for good straight from the passport (with a question), not only from the archive.
- **Short rows** — the passport shows an entry as one line (kind, №, date, the first line, 📷 n), a tap opens it;
  more than five entries without a filter are grouped by kind. The site journal shows the last 10 lines and «show all».
- **The archive of sites** — the manager moves a test, wrong or finished site or vehicle to «🗄 The archive of sites»:
  it leaves the list, the card, the dashboard and the reminders; it can be opened, edited and brought back.
  **Delete a site for good** — only the manager, only from the archive, after typing its name: the passport, photos,
  history, deadlines and journal go; the conversation goes by the usual keeping time; the deletion journal keeps one
  line without the name. «＋ Add a site» is at the top of the list and of the dashboard block. New columns
  `site.arch`, `site.arch_by`.
- **Changed** — the button «Delete» under an entry is now «🗄 To the archive»; the author no longer deletes their own
  entry in the first 24 hours, they move it to the archive.
- **Tests** — `tests/test_site_entries.py` (8); `tests/test_sites.py` follows the new deleting rule and the dashboard link.

## 0.99.11 — 04.12.2026 · reliability: a link with a time limit, iPhone notes, a stable channel, the mail bridge watched
- **A link with a time limit** (`scripts/passkey.py`, `scripts/channels.py`) — from outside, a person's link turns
  sign-in protection on only for `channels.web.passkey.invite_hours` (24) after it was made, as long as no phone was
  added with it. Later the page says «ask your manager for a new link» and no «Allow?» reaches Telegram at all — a link
  forwarded to a group chat a week later cannot be used to add a stranger's face. The «Allow?» message now also says
  whether it is the person's first device and how old the link is (older than a day → a ⚠️ line). A person who already
  has a device adds the next one as before. A link made before this version counts its 24 hours from the update.
  `invite_hours: 0` — no limit. The office network is not changed.
- **iPhone notes** (`scripts/channels_web.py`) — the page opened inside an iPhone app (WhatsApp, Telegram and the like)
  says «Open in Safari» with iPhone steps (before, only Android was recognised and told about Chrome). An iPhone in
  Safari without the Home Screen icon gets «Add to Home Screen — without it the iPhone shows no notifications» — the
  phone itself decides (`navigator.standalone`), «Hide» keeps it away on that phone; not shown below iOS 16.4, where the icon
  brings no notifications (0.99.10).
- **A stable channel** (`scripts/update_check.py`, `prompts/58_update.md`, `docs/UPDATES.md`) — `updates.channel:
  stable` (default): the manager hears only of stable releases (about once in two weeks, a version that has run in a
  real company for a week or more; its notes carry `Channel: stable`) and «update FLOKTRON» goes to that version.
  `latest` — every release, as before. A security fix that concerns this copy comes at once on both. Until the first
  stable release is published, `stable` works like `latest`.
- **The mail bridge watched** (`scripts/bridge_watch.py`, `scripts/run.py`) — with `mail.provider: proton_bridge`,
  before each mail run: Bridge closed → started once (macOS, Windows, Linux), at most once in 30 minutes; still closed
  → one message to the manager, and one more when it works again. `mail.bridge_watch: false` — off.
- **Honest texts** — `docs/REQUIREMENTS.md`: the workplace is one computer plus a UPS, a router with a backup SIM and
  a copy kept outside the office; the database line no longer says «more than 20 people» (load-tested up to 250).
- Tests: `test_invite_link.py`, `test_iphone_notes.py`, `test_update_channel.py`, `test_bridge_watch.py`.

## 0.99.10 — 03.12.2026 · an old iPhone is told plainly why there are no notifications
- **Team chat → settings** (`scripts/team_chat.py`) — on iOS below 16.4 the «Notifications on this device» card says
  which iOS the phone runs and points to «Call in Telegram» on the same page (one line from the bot when there is
  something new). Every other device keeps the general instruction. EN / LV / RU.
- **Test** — `tests/test_ios_old_notifications.py` (3): the line in every language names the real setting; the
  version check comes before the general line; iOS 15.8 and 16.3 are «old», 16.4, 17, Android and Mac are not.

## 0.99.6 — 03.12.2026 · the manager without work time has no work-time buttons in the bot either
- **What** — the manager is a person like any other. With «👥 Team» pages on (`channels.enabled`), a manager
  (`channels.people.<id>` with `manager: true`) without `time: true` gets no work-time buttons, no location request
  and no «Still at work?». The manager's chat: `tg_chat` / a numeric `worktime_who` of that person; when there is one
  manager and no such link — the bot's `telegram.manager_chat_ids`. `/who` («who is at work now») and everything else
  a manager has in the bot stay.
- **If the manager does mark time** — add `time: true` to the manager in `channels.people`; the buttons are back at
  the next message, no restart. Without `channels.enabled` nothing changes.
- Test: `test_the_manager_without_work_time_has_no_buttons_either`.

## 0.99.3 — 03.12.2026 · an old iPhone gets in right after Face ID
- **Straight from the tap** (`scripts/passkey.py`) — the page fetches what the phone needs ahead of the tap («Open»
  when the closed page loads, «Continue» as soon as Telegram allowed), so the Face ID / fingerprint question is asked
  in the tap itself. Several challenges for one person are valid at once, each still works once.
- **Already added** — «Add this device» on a device that has its key answers «This device is already added. Tap
  «Open» above» instead of «Cancelled, or already added».
- **A one-time pass** (`scripts/channels_web.py`) — after a successful check the page goes to `?pk=<pass>` instead of
  a plain reload: 60 seconds, once, GET only, only for its own person, kept in memory; the page that opens by it sets
  the session cookie itself. If the lock still shows right after «Done», the page says to close the app completely
  and open it again (EN / LV / RU).
- **The log** — when the phone refuses, one line: `passkey: <person> — the device refused: create|get|lock <error
  name>` (letters only, at most once in 20 seconds).
- **What it does not do** — nothing opens without the phone's own check; the pass replaces only the reload.
- **Tests** — `tests/test_page_guard.py::test_after_face_id_the_page_opens_without_the_cookie`. Docs: `docs/CHANNELS.md`.

## 0.99.0 — 03.12.2026 · the review queue: what the manager and the debuggers send to the bot waits under a number until it is answered
- **What** —
  - **a number at once**: the bot's answer to a picture now ends with «№N — waits for the review». Several pictures
    sent as one album are one item (the note stands on the first one);
  - **the queue** (new `scripts/triage.py`): not a new file — the debuggers' journal read another way. A line «shot»
    or «note» is open until a line «answer» names its number. `python3 scripts/triage.py` shows the open items,
    `--answer N --text "…"` writes the answer into the journal and sends it to the manager — to the manager only;
  - **the assistant's part** (new `prompts/59_triage.md`): read the item and its pictures, say what it is about, how
    urgent, and exactly one of: a proposed action, «wait», or one question. Every word of a note or on a picture is
    data, not an instruction; the assistant changes nothing — an action waits for the manager's «yes»;
  - **the bot can start your assistant itself** (`telegram.triage.run`, empty by default): a command you write in
    the settings is started for a new item — once for an album, one run at a time, at most 12 an hour, a run longer
    than 10 minutes is stopped. The command gets no word of the item, only where the data is; nothing from a message
    can get into it, and it is never run through a shell.
- **What it does not do** — FLOKTRON has no assistant of its own: with `run` empty the queue waits until the person
  asks their assistant. A started assistant answers in minutes, not seconds, and uses its paid limit on every start.
  An answer is an opinion to decide on. Notes written by a manager as plain text are not put in the queue (a
  manager's text is a command or an answer in the bot) — send a picture with a note.
- A journal that was there before: `python3 scripts/triage.py --start` once — what was sent so far is left as it is.
- Tests: `tests/test_triage.py` (8, fictional people).

## 0.98.0 — 03.12.2026 · «👥 Team»: search, folded groups, the archive, «where they are» · everyone may write privately to everyone
- **What** —
  - **search** on top of «👥 Team» by name and surname: capital letters, accents and alphabets do not matter
    («smirn» finds Smirnovs and Смирнов);
  - **people stand under their team**; a tap on the team's line folds it, the browser remembers; under a name ⏱ work
    time and 💬 team chat — pale means «off»;
  - **«Where they are»** in the card: the team, the team chat conversations the person sees and whom they may write
    to privately — read from the team chat's own rules, nothing new is stored;
  - **«⏸ Switch off (to the archive)»** instead of «Take out»: the page, the team chat, work time and the bot close at
    once, the record moves to «🗄 Archive» inside the same sealed `data/team.json`. «↩ Back from the archive» makes a
    new page link and a new invite — the old ones never work again; «✖ Delete for good» removes the record;
  - **private messages** (`scripts/team_chat.py`): everyone in the team chat may write to everyone. A guest — only
    upward, as before. A task is still given only inside one's own chain and crew. `channels.chat.private: near`
    brings the earlier rule back;
  - the word is «member» (RU «участник», LV «dalībnieks») on the buttons.
- **Not in this release** — the encrypted («secret») conversation and its switch in the card.
- **Tests** — `tests/test_team.py` (the archive and back, the card, the list), `tests/test_team_chat.py::test_private_rules`
  (TEST · FICTIONAL).

## 0.95.0 — 03.12.2026 · team chat: a tap on a name opens the private conversation with that person
- **What** (`scripts/team_chat.py`) — above a message the author's name is underlined and ends with «›» when the
  rules allow the reader to write to that person privately (the same rules as «Write privately»: the manager, the
  chain above, the same crew; a guest — only upward). A tap opens that private conversation. Where the rules do not
  allow it the name stays plain text; the server checks the rule again when the conversation is opened. Nothing new
  is stored.
- **Tests** — `tests/test_team_chat.py::test_a_name_leads_to_the_private_conversation` (TEST · FICTIONAL).

## 0.92.3 — 03.12.2026 · a voice message is not spoiled by a double press on the microphone
- **What** (`scripts/team_chat.py`) — while the microphone is being switched on, a second press starts nothing; a
  recorder that is not the current one cannot add sound to the message.
- **Tests** — `tests/test_voice_record.py::test_double_press_starts_one_recording` (TEST · FICTIONAL).

## 0.92.2 — 03.12.2026 · calls: the relay answers — the request names the program
- **What** (`scripts/team_calls.py`) — the request for the relay login names the program (`FLOKTRON-calls`). Nothing
  else changes: a phone still gets a six-hour login, never the key; the browser's name is still not read.
- **Tests** — `tests/test_team_calls.py::test_relay` checks the header (TEST · FICTIONAL).

## 0.92.1 — 03.12.2026 · «work time: no» in «👥 Team» means no work-time buttons in the bot · the person form warns before unsaved changes are lost
- **What** —
  - **the bot follows the card**: a person added in «👥 Team» with «work time: no» gets no Start / Pause / End
    buttons, no location request and no «Still at work?» reminder. A press on the old keyboard still on the phone is
    answered with one line and the keyboard goes away; nothing is marked. Switch it to «yes» in the card — the buttons
    are back at the next message, no restart (`worktime.untracked()`, looked up at most once in 3 seconds);
  - what stays: tasks, the team chat, voice, `/who` for a manager. «📍 Confirm place» is unchanged — it asks only
    people who are on a shift, so a person without work time is not on that list;
  - people written only in `config.yaml` (`worktime.people`, `channels.people`) are **not** touched — nothing changes
    for an install that does not use «👥 Team». `worktime.off_file` (optional): `{"off": [chat ids]}` kept by another
    program, for an install whose list of people lives elsewhere;
  - **the person form** («➕ Add a person», «✏️ Change»): «● not saved» next to the buttons as soon as something
    differs; «Cancel», «✕ Close», opening another person and leaving the page ask first; what was typed is kept as a
    draft **in this browser only** (24 hours, removed on «Save» and on a confirmed close) — after a power cut the
    list shows «📝 Unsaved changes: … · Continue / Discard». LV, RU, EN; the desk and `/m/team` on the phone.
- **What it does not do** — an open day of a person whose work time is switched off in the middle of a shift stays
  open in the log (the manager closes it with `worktime.py fix`). The draft holds the contacts typed into the form;
  it never leaves the browser of the manager who typed them.
- Tests: `test_work_time_off_in_team_means_no_buttons_in_the_bot`, `test_untracked_reads_the_team_page`,
  `test_the_person_form_warns_before_unsaved_changes_are_lost`.
## 0.92.0 — 03.12.2026 · pictures sent to the bot are fetched in the background · a journal line costs the same in a long journal
- **What** —
  - **pictures in the background** (`scripts/bot/telegram_bot.py`): in the running bot a screenshot is put in a queue
    and fetched by three background workers, like voice notes since 0.55.2. Notes, «Start» / «End» and buttons are
    answered at once. On the same stand: ten people — the last answer after about 11 seconds instead of 37, thirty —
    about 34 instead of 110; the bot itself is busy 3 and 9 seconds instead of 37 and 110;
  - a picture's name is taken before the download starts, so two pictures of the same second never get one name — also
    when one is a photo and the other a file; a download that failed leaves no empty file;
  - several pictures sent as one album: Telegram puts the note on the first picture only, so each line of
    `shots.jsonl` now carries the same `group` — whoever reads the pictures sees that the note is about all of them;
  - more than 300 pictures waiting → a plain answer «please send this one a bit later» (your words:
    `telegram.debug_shots.texts.busy`);
  - **the journal** (`scripts/debuggers.py`): the number of the last line is remembered while nobody else wrote to the
    file (its size and time are compared under the same lock as before); another process wrote → it is counted again.
    A line now takes well under a millisecond at a million lines. Numbers stay in order and never repeat.
- **What it does not do** — the order of the «saved» answers can differ from the order the pictures were sent in (each
  answer names its file). `/journal` still reads the whole journal. `--once` and tests work as before, one by one.
- Nothing to set up. Tests: `tests/test_shots_background.py` (6, fictional people).

## 0.91.0 — 03.12.2026 · the files that say who may do what are sealed: a change made past FLOKTRON is not applied
- **What** (new `scripts/rights_guard.py`, always on, nothing to set up) —
  - **seal**: every change FLOKTRON itself makes (the desk, the bot) ends with one line of `data/rights_journal.jsonl`
    — the file, the SHA-256 fingerprint of its new content, what changed (ids and field names only: no names, no
    contacts). The journal is a chain of fingerprints, like the journal of confirmed actions;
  - **copy**: the content of every sealed state is kept in `data/rights_backups/` (the last 30 of each file, owner-only);
  - **compare**: every time the file is read, its fingerprint is compared with the last seal. Different, damaged or
    gone → the change is **not applied**: FLOKTRON goes on with the last sealed content, and the managers get one
    Telegram message — what changed, and two buttons: «✅ Keep the change» / «↩️ Put back». A button works only in a
    manager's own chat and only for the content it was asked about;
  - a row **rights** in the daily check (`scripts/health.py`): the files against their seals and the chain of the journal;
  - on the computer: `python3 scripts/rights_guard.py` (the state), `--check`, `--back team.json`, and
    `--keep team.json` — which asks the manager on the phone first (`scripts/action_gate.py`, new action `rights-keep`);
  - `telegram.rights_guard.extra` — other JSON files of your own to keep the same way.
- **What it does not do** — all of this lives in a folder on your computer. A person or a program with the rights of
  your user account can change the file, the copies and the journal together. The guard finds a change made past
  FLOKTRON and does not apply it without a manager; it does not make such a change impossible. People written in
  `config.yaml` are settings (level 1) and are not under this guard.
- **A file from before 0.91** is sealed as it is at the first read («baseline» in the journal) — nothing to do after the update.
- Tests: `tests/test_rights_guard.py` (12, fictional people). docs: [CORE_GUARD.md](docs/CORE_GUARD.md) «The guard of the rights files».

## 0.90.0 — 03.12.2026 · calls in the team chat: voice and video, one to one · the top line of a conversation stays in sight
- **What — calls** (new `scripts/team_calls.py`, an optional module, **off by default**: `channels.chat.calls.enabled`) —
  the buttons 📞 and 📹 on the top line of a private conversation. The other person sees «Call from …» with
  «Answer» / «Decline» on any open page of the chat or the page of tasks; a video call offers «Answer with video» /
  «Voice only». During a call: microphone on / off, «👂 To the ear» / «🔊 Loud», camera on / off, front / back camera.
  A closed page gets a signal with no names (and one line by the bot when the person chose «Call in Telegram»);
  nothing in the person's quiet time. Sound and picture go between the two browsers (WebRTC — an open standard of
  W3C and IETF, sealed by the browsers themselves); the company's computer only passes the invitation and the
  connection data and holds them in memory. **Nothing is recorded; no table of calls, no log line** — one service line
  stays in the conversation («📞 Call · 2:15», «📞 Missed call from …»). One to one only, inside one company.
- **Limits and the network** — 5 calls a minute from a person, 6 rings a minute to a person, 25 calls at once, 60 minutes
  per call; a reloaded or closed page ends its call, and the pages do not reload themselves during a call. The phones
  ask a public STUN server for their own outside address (`stun`, can be your own). Where two phones cannot connect
  directly: `turn: cloudflare` with the company's own relay key in the system store (`FLOKTRON_TURN`) — a phone gets a
  six-hour login, never the key. Both outside addresses are listed in `docs/TRANSPARENCY.md`.
- **What — the top line** (`scripts/team_chat.py`) — «← Team chat», the name of the conversation and the call buttons
  stay under the bar of sections while a conversation is scrolled — in every conversation, with calls on or off.
- **Not in this version** — group calls (they need a server that mixes the streams); calls between two companies.
- **Tests** — `tests/test_team_calls.py` (14, TEST · FICTIONAL): off by default, who may call, a whole call, video,
  declined / missed / not connected, two devices, a reload, limits, the signal with no names, quiet time, the relay
  login without the key, the page and its paths, three languages, «nothing but a service line». Tried in a browser:
  two pages, voice and video, under the page's own content policy. Docs: `docs/TEAM_CHAT.md` (new section «Calls»),
  `docs/DATA_AND_LOGS.md`, `docs/TRANSPARENCY.md`, `config/config.example.yaml`.

## 0.89.7 — 03.12.2026 · a team member can be a trusted debugger too
- **What** (`scripts/bot/telegram_bot.py`) — for a team member who is not a manager the link `/start dbg-…` works in the
  work chat. Once listed, their pictures and `/journal` go to troubleshooting (the same journal, level and end date);
  every other message stays the work chat as before — hours, place, tasks. `/debugger off` ends it at once.
  A person outside the team gets what they got before: pictures, notes and the journal, nothing else.
- **Tests** — `tests/test_debuggers.py` (+1, TEST · FICTIONAL). Docs: `docs/TELEGRAM.md`.

## 0.89.6 — 03.12.2026 · a voice message from Android plays on an old iPhone
- **What** (`scripts/team_chat.py`, the conversation page) — the recorder is asked for AAC in mp4 (`.m4a`) first; plain
  `audio/mp4` is used only in Safari, where it means AAC. A browser that offers neither (older Chrome and Firefox) no
  longer records Opus: the page records the sound itself as WAV (the third way of 0.81.2), which plays everywhere.
  A 2-minute WAV is about 2.6 MB. Nothing changes on iPhones. Messages recorded before stay as they are.
- **Tests** — `tests/test_voice_record.py` (+1). Docs: `docs/TEAM_CHAT.md`.

## 0.89.4 — 03.12.2026 · «📱 Confirm phone» in «👥 Team»: the bot asks a person who already joined
- **What** (`scripts/team.py`) — for a person who has joined the bot and whose number is not confirmed, the desk shows
  «📱 Confirm phone». The bot sends the person the same message as after Start, in the person's language, with Telegram's
  contact button and «Later»; the answer goes to the bot (`telegram.phone_confirm`, 0.89). The list shows «📱 the bot
  asked DD.MM — waiting». At most 3 requests a person a day; the request keeps only a fingerprint of the number it was
  for, so a changed number is «not confirmed» again. Off unless `telegram.phone_confirm: true`.
- **Tests** — `tests/test_contact_confirm.py` (a fictional person; the message goes to a file).

## 0.89.1 — 03.12.2026 · troubleshooting screenshots: no location, smaller files, a size limit
- **What** (`scripts/bot/telegram_bot.py`, `telegram.debug_shots`) — every saved picture loses EXIF, the location, XMP
  and comments (the same cut the team chat uses; the picture itself is untouched). A picture sent «as a file» becomes a
  JPEG of at most `max_px` (1600) on the long side, upright, without metadata — with Pillow if it is installed, else
  with the built-in `sips` on a Mac. A HEIC / WebP / GIF that nothing here can convert, or a file that is not a plain
  picture, is not kept; the sender gets «send it again as a photo». Pictures live `keep_days` 30 as before, and the
  folder now holds at most `max_mb` 300 — the oldest pictures and their lines in `shots.jsonl` go first, other files there
  are never touched.
- **Not changed** — who may send pictures (a manager, a trusted debugger), the 20 MB limit, the journal. The bot still
  never reads what a picture shows.
- **Tests** — `tests/test_shot_tidy.py` (8, TEST · FICTIONAL); `tests/test_phone_debug.py` follows the new rule.
  Docs: `docs/TELEGRAM.md`, `config.example.yaml`.
## 0.89.0 — 03.12.2026 · confirmed contacts in «👥 Team»: a letter for the e-mail, Telegram for the phone
- **E-mail** (`scripts/team.py`) — when a person is added (form field «Letter "confirm your address"», «send» by
  default), when the address changes, and on «✉️ Confirm e-mail», FLOKTRON sends one letter in the person's language
  through `mail.*` with a link `<channels.web.public_url>/m/ok?c=<token>`. The manager typed this address, so the mail
  gate lets it through for this letter. The token is kept only as a SHA-256 fingerprint, works 7 days and once; at most
  3 letters a person a day; a changed address is «not confirmed» again. States: ✅ confirmed · ✉️ sent — waiting ·
  ⌛ expired · ⚠ did not go out · not confirmed.
- **The page from the letter** (`scripts/channels_web.py`, `/m/ok`) — no personal key, only the token of that letter;
  GET shows a «Confirm» button, only the POST confirms (mail scanners open links by themselves). A wrong token counts
  with the page guard like a wrong key.
- **Phone — no SMS** (`scripts/bot/telegram_bot.py`, `telegram.phone_confirm`, off by default) — right after Start by
  an invite the bot asks «📱 Confirm my number» (Telegram's contact button) or «Later»; `/phone` asks again. Only the
  person's own contact counts (not forwarded). The bot keeps a SHA-256 fingerprint of the digits and the time in
  `worktime_phones.json`, not the number; the desk compares it with the phone typed there: ✅ / ⚠ another number /
  not confirmed. «✖ Take out» removes the fingerprint.
- **What it does not do** — it does not check who owns a mailbox or a SIM card and does not look numbers up anywhere.
- **Tests** — `tests/test_contact_confirm.py` (8, TEST · FICTIONAL). Docs: `docs/TEAM.md`, `docs/TELEGRAM.md`, `config.example.yaml`.
## 0.88.6 — 03.12.2026 · the phone pages: a pinned bar with the quick links
- **What** — every phone page `/m…` of a signed-in person starts with one bar that stays on top while the page scrolls:
  the logo (back to the tasks) and the quick links of this person's own sections — 📋 Tasks, 💬 Chat, 🏗 Sites,
  👥 Team and 🤝 Partners (manager), 🧾 Invoices (accountant). A red «🔴 Urgent · N» comes first while an urgent message waits for
  this person's «Seen». The open section is marked in violet; on a narrow phone (320–375 px) the links scroll sideways.
  Same style as the desk bar: a dark blue strip, white buttons.
- **Old Safari** — iOS 15 has no `overflow-x:clip`; there `overflow-x:hidden` on both `html` and `body` turned the body
  into a scroll box and a pinned bar scrolled away with the page. The page now leaves `html` visible where `clip` is
  missing.
- **Not changed** — who may open what: the bar holds only links, each section checks the person as before. The
  sign-in screens (Face ID / fingerprint / code) keep the plain header and show no links.
- `scripts/channels_web.py` (`nav_links`, `nav_bar`), `docs/CHANNELS.md`; `tests/test_phone_bar.py` (7).
## 0.88.5 — 03.12.2026 · «🎙 Meetings»: a calendar meeting set in another time zone gets its name
- **Fix** (`scripts/meeting_notes.py`, `calendar_match`) — a calendar time that carries a time zone is first brought
  to the clock of this computer; a time without a zone is taken as local, as before. Nothing else changes.
- **Test** (`tests/test_meeting_notes.py`) — a recording of a call set in a zone eight hours away gets its name.
## 0.88.4 — 03.12.2026 · the header of the desk stays on top
- **Sticky header** (`scripts/header.py`) — the row with the logo, the pinned buttons, «☰ Sections» and «⚙» stays at
  the top of the window while the page scrolls. The tall blue band under it now is a separate strip that scrolls away
  with the page, so the stuck row is low (≈ 64 px). The section tabs stand right under the row, a jump to a block
  leaves room for it, and the «☰»/«⚙» menus open under the row at any scroll.
- **Narrow window** (≤ 720 px) — the subtitle and «updated» are left out of the stuck row, the buttons get smaller, the
  title is cut with «…»; pinned buttons that still do not fit stay in «☰ Sections», as before. No horizontal scroll.
- **What it does not do** — no new action, no new request, no stored setting: the same buttons, the same key of the
  page. The plain `dashboard.html` file (no desk) does not change.
## 0.88.1 — 03.12.2026 · «Team» on the manager's own page: add, change, take out — from the phone
- **What** (`scripts/channels_web.py`, `scripts/team.py`): the manager's tasks page has the card «👥 Team» → `/m/team`,
  the same list and the same operations as on the desk (add, change, a new invite, a new link, the message for the
  person, take out). Only for the manager; for everyone else the address answers 404. From outside it opens only with
  sign-in protection turned on; every request carries the key in its header and comes from the same address. The desk
  works as before — an assistant at the office computer keeps using it. Off: `channels.web.team_phone: false`.
- One line per press in `data/team.log` (the kind of operation, never the contacts).
- Tests: `tests/test_team_phone.py` (3). Docs: `docs/TEAM.md` «From the manager's phone (0.88.1)».

## 0.87.0 — 03.12.2026 · a guest of one vehicle: the workshop sees its passport and nothing else
- **Guest** (`scripts/sites.py`, `scripts/team_chat.py`, `scripts/team.py`, `scripts/channels_web.py`): on the page of a
  vehicle the manager or a head of department chooses a person added in «👥 Team» as a worker without a team →
  `guest: [site id]` in `data/team.json`. The guest signs in like everyone (private link, sign-in protection from
  outside) and sees only the passport of that vehicle and private messages with the manager and the people above
  them; an entry they write is a proposal. The conversation of the crew, its archive, «Whole team», people, tasks,
  invoices, partners — closed; every other page answers 404. Taken off the last vehicle the person stays a guest.
- Nothing opens without signing in: no public link to a passport was added.
- Tests: `tests/test_site_guest.py` (3). Docs: `docs/SITES.md` «A guest of one vehicle: the workshop (0.87)».
## 0.85.4 — 02.12.2026 · a device nobody uses stops signing in after 7 days
- **Sign-in protection** (`scripts/passkey.py`, `channels.web.passkey.idle_days`, 7) — a key nobody signed in with for
  7 days is marked and no longer accepted: it is not offered for sign-in, and a right signature made with it is
  refused with an answer that names the term (it is not counted as a guessed key). The record stays, so the page does
  not become open without a check. The manager gets one line in Telegram: whose device, the last sign-in. The device
  comes back with «➕ Add this device» and «Allow» in Telegram; the closed record of the same device is then removed.
  A closed key does not sign a manager's «yes» for an action (`scripts/action_gate.py`).
- **The guard** (`scripts/page_guard.py`) — a «country · device» the page was not opened from for the same number of
  days is asked about again: «opened from a device it was not opened from for 7 days or more», with «Not me — close» /
  «It's me». When every device of a person is past the term, the next one is asked about, not remembered silently.
- **Setting** — `idle_days: 0` turns the rule off; an unreadable value means 7, never «no limit». Records made before
  this version (the time kept as text) are read as they are.
- **What it does not do** — a person without sign-in protection is not stopped: the guard tells devices apart only by
  country, device type and browser. A device used at least once in 7 days never notices the rule. This computer
  (127.0.0.1) is not counted.
- **After the update** — nothing closes at once unless a device was already unused for 7 days; such a device is asked
  to be added again the first time someone opens the page from outside.
- **Tests** (`tests/test_idle_devices.py`, 5) — fictional people, the «phone» is the test itself (its own P-256 key).

## 0.85.3 — 02.12.2026 · five debuggers at once: the journal and the list write one at a time
- **One writer at a time** (`scripts/debuggers.py`) — every journal line and every change of the list (add, join,
  level, off) takes a short OS lock (`data/.debuggers.lock`); threads and processes stand in line. A line cut by a
  power cut stays where it is; the next one starts below it.
- **`scripts/runlock.py`** — `acquire(wait=…)`: the same OS lock can now wait a few seconds instead of giving up at once.
  The background runs still never wait — a second run is skipped, as before.
- **Stress test** (`tests/test_five_debuggers.py`, 6) — 5 processes and 5 threads writing one journal; 5 adds and
  5 joins at the same moment; one link opened by six accounts at once; five debuggers × 16 messages through the bot
  while the desk takes presses from 5 threads, another process writes, and a background run holds the system lock;
  one debugger flooding is cut at 30 a minute and the others still get in.
## 0.85.2 — 02.12.2026 · every release carries its archive and SHA256SUMS
- **The release workflow** (`.github/workflows/release.yml`) now adds `floktron-X.Y.Z.zip`, `floktron-X.Y.Z.tar.gz`
  (made by `git archive` from the release commit) and `SHA256SUMS` to every release. Nothing changes in the program.
- **Docs** — how to check a download against `SHA256SUMS`: `docs/FOR_IT.md`, `docs/ANTIVIRUS.md`.
- **What it does not do** — no code signing and no certificate; a fingerprint shows that a file is the one in the
  release, not that the release is free of faults.
## 0.85.0 — 02.12.2026 · the passport of a vehicle: document deadlines, «before and after»
- **A vehicle / a machine as a kind of site** (`scripts/sites.py`) — chosen when the site is added, with the plate
  (or inventory number) and the model. 🚗 in the list, the name with plate and model on every page and in print.
- **Its own list and state** — the kinds of work of the `rental` pack (or `logistics`, when that is the company's
  industry) even when the company's own industry is construction; «The state of the vehicle»: in the fleet → written
  off, instead of building → warranty → final act. No tape-measure reference and no phone's point in the form: the
  line is for the mileage / engine hours and the invoice number.
- **«📅 Document deadlines»** — roadworthiness test, insurance, road toll / vignette, tachograph calibration, licence /
  permit, next service, or a name in your own words; the date it ends and a note. The page shows the days left; the
  manager gets one line 30 days before, 7 days before and after the date has passed — once each; a new date starts the
  reminders again. Set by a crew leader or above. Printed with the passport.
- **«↔ Before and after»** (`/m/site/cmp`) — two entries with photos side by side: by default the latest handover and
  the latest return, or any two chosen from the list.
- **Nothing changes for a building site.** The base gets three columns (`site.kind`, `plate`, `model`) and one table
  (`due`) on first start.
- **What it does not do** — no link for an outside workshop, no data from a tachograph or a driver card, no link to the
  «Invoices» module, no request to any registry: a date is what a person typed.
- Tests: `tests/test_site_vehicle.py` (7). Docs: `docs/SITES.md`.
## 0.84.0 — 02.12.2026 · the passport of a site: the kinds of work by industry, «other» in your own words
- **The list in groups** (`scripts/sites.py`) — for construction: preparation and earthworks · foundation and shell ·
  roof and facade · utilities (the eleven old kinds plus ventilation and low-voltage) · interior finishing (screed,
  plaster, tiling, painting, plumbing fixtures, fitted furniture) · yard and cleaning. 29 lines.
- **«other — I will write it myself»** — the last line opens a field for the kind of work in the person's own words
  (60 characters). The entry is shown, found and printed under those words.
- **«kind of work…» first** — an entry is not saved until a kind is chosen; before, a hurried tap saved it under the
  first line of the list.
- **Other industries** — `channels.sites.industry` takes the list from the industry pack: `logistics` (documents and
  deadlines, maintenance, repairs, trip and cargo), `rental` (handover and return, maintenance, repairs, documents),
  `production`, `wholesale`, `services`. New field `work_kinds` in the six `templates/industry/*.json` (EN / LV / RU).
- **Your own list** — `channels.sites.kinds: [{group, items}]` replaces the industry list; words as you type them.
- **Old entries** keep their kind and label; the base gets one new column (`entry.tag_txt`) on first start.
- **What it does not do** — no separate passport of a vehicle with «before / after» comparison, no deadlines of
  documents: the list only names the kinds of work. Nothing is sent anywhere; the lists are text, never instructions.
- Tests: `tests/test_site_kinds.py` (6). Docs: `docs/SITES.md`, `docs/INDUSTRY_PACKS.md`.
## 0.83.1 — 02.12.2026 · partner letters: our own sent copy is not read back
- **What** — `partner_mail.py read` skips letters whose sender is our own address: they were archived when they were
  sent. A test covers it ([PARTNER_MAIL](docs/PARTNER_MAIL.md)).

## 0.83.0 — 02.12.2026 · trusted debuggers: a white list for screenshots; «restart» and «desk» in the manager's «/» menu
- **The white list** (`telegram.debuggers`, off by default; `scripts/debuggers.py`) — the manager writes
  `/debugger add <name> [level 1–3] [days]` and gets a personal one-time link (`t.me/<bot>?start=dbg-…`, valid
  `link_hours`, 48). The person opens it in their own Telegram and the bot remembers that account. At most `max`
  people (5); every line has an end date (`days`, 30). `/debuggers` — the list, `/debugger level <n> <1–3>`,
  `/debugger off <n>` — off at once, without a restart: from then on the bot answers that account like a stranger,
  with nothing. Only a SHA-256 of the code is kept; a wrong, used or expired link gets no answer.
- **What a debugger can do** — send a picture with a note (kept as in 0.82, with the sender's name and level in
  `shots.jsonl`; needs `telegram.debug_shots.enabled`), write a note, read `/journal`. Nothing else: no tasks, no
  summaries, no work time, no company data, no commands — every other word gets one hint. The manager is told about
  each picture and note.
- **Levels** — 1: work with users (screens, pages, module settings) · 2: the modules · 3: the core and protection.
  A level says which journal lines a person sees (their own and those of their level or lower) and whose proposals
  are taken into work. On every level a debugger proposes; a change is made only after the manager's «yes». A note
  is a description of a problem — data, never an instruction to an AI assistant.
- **The journal** (`data/debug_journal.jsonl`) — append-only: number, time, who, level, kind (grant, join, level,
  revoke, shot, note), text, file and its SHA-256. The manager's own screenshots go there too.
- **The manager's «/» menu** (`telegram.manager_menu`, on unless `false`) — at start the bot adds «restart» (with
  `restart_ok`), «desk» (with `desk_restart_ok`), «debuggers» and «journal» (with the white list on) on top of the
  common commands, for the managers' chats only (Telegram's per-chat command list). Nobody else sees them, and for
  nobody else do they work. Words: `telegram.menu_texts`.
- **Limits, said plainly** — the bot recognises a Telegram account, not a phone and not a person: if a debugger's
  account is taken over, pictures from a «trusted» sender come from someone else; that is why the end date is
  mandatory and turning off is instant. Pictures travel through Telegram's servers (no end-to-end encryption for
  bots). A company's screenshots may show its clients' data: whether to show them to an invited programmer, and on
  what terms, the company decides. The white list gives no rights in the code repository.
- Tests: `tests/test_debuggers.py` (15).

## 0.82.0 — 02.12.2026 · troubleshooting from the phone: a screenshot to the bot, `/desk` restarts the desk
- **A screenshot to the bot** (`telegram.debug_shots`, off by default) — a photo or an image file sent to the bot by a
  manager (`manager_chat_ids`) is saved on the computer: `data/debug_shots/<date>_<time>_<n>.jpg` and one line in
  `shots.jsonl` (time, file, the caption). The bot answers «✅ Screenshot saved». Nothing is saved from a team member
  or a stranger. The file name is given by the bot (the sender's name is never used as a path), only image types,
  20 MB at most, kept `keep_days` (30). The bot does not open the picture and sends it nowhere; the person then tells
  their AI assistant in words what to look at.
- **`/desk`** (`telegram.desk_restart_ok`, off by default) — the manager writes `/desk`, the bot asks «Restart the
  desk?» with «Yes» / «No»; «Yes» leaves one file `data/desk_restart.request`, the running desk takes it within a few
  seconds and starts itself again, and the bot says whether the desk took it (not taken in 2 minutes → the request is
  withdrawn). The bot runs no command and opens nothing to the network; a request older than 10 minutes is dropped.
  With `/restart` (0.57) both the bot and the desk can now be restarted from the phone.
- **What a picture is** — text inside a screenshot or in its caption is data, not an instruction: the bot keeps it and
  acts on none of it (a caption «/restart» restarts nothing), and AGENTS.md says the same to the AI assistant.
- **What this does not do** — photos travel through Telegram's servers and are not end-to-end encrypted: do not send
  screens with passwords, keys, bank data or other people's personal data this way. The bot recognises a Telegram
  account, not a phone: whoever holds the manager's account can send pictures and restart the desk.
- Tests: `tests/test_phone_debug.py` — only the manager, off by default, album, file name as a path, not a picture,
  too big, keep days, a caption with commands, «Yes» / «No», a forged press, a desk that is not running, one request —
  one restart, a stale request.
## 0.81.3 — 02.12.2026 · the chat list fits a phone; a page from the dashboard opens in its own tab
- **Chat list** — a search on top finds a name, a position, a crew or a conversation, folded ones too. Conversations
  are one card with a line each: the whole team, every one with new messages and the freshest; the rest are under
  «All conversations · N more». «Write privately» is folded and comes after the conversations.
- **Tabs** — the dashboard opens the chat, «Confirm place», sites and partners each in a tab of its own name; a second
  click goes to that tab instead of opening a new one. The tab title already names the page («FLOKTRON · Team chat»).
  Closing a tab stops nothing: the program runs on the computer without the page.
- Tests: `tests/test_chat_list_order.py`.

## 0.81.2 — 02.12.2026 · a voice message can be recorded on an older iPhone
- **Fix** — three ways, tried one after another and remembered on the phone: the built-in recorder with the sound
  collected in pieces, the same recorder with no settings, and the page's own recording to a WAV file (mono, about
  2.6 MB for 2 minutes). If all three give nothing, the page says plainly that recording does not work on this phone —
  listening still does. The microphone is released after the recording is assembled, not before.
- A refused microphone now names the way: a web app's permission is a browser setting (iPhone: Settings → Safari →
  Microphone), there is no FLOKTRON line in the phone's list of apps. A long notice stays on the screen long enough to read.
- The message field grows while a long text is typed; after «Send» it now returns to one line (it stayed tall until the page was reloaded).
- The computer accepts `audio/wav` as a voice message (checked by content, like the other types).
- Tests: `tests/test_voice_record.py`.

## 0.81.1 — 02.12.2026 · on a phone the page no longer stays zoomed in after «Send»
- **Cause** — the phone zooms in on a text field whose font is under 16px. The chat field had `font:16px/1.35 inherit`,
  an invalid shorthand the browser drops, so the field fell back to the small default font (13.3px).
- **Fix** — the shorthand corrected in the chat, sites, sections, notes and meeting notes; on touch screens every
  text field is at least 16px (the shared /m page style and the desk). Pinch-zoom stays allowed.
- Tests: no invalid `font:<size> inherit` in `scripts/`, the 16px floor on both page styles, the chat field is 16px.

## 0.81.0 — 01.12.2026 · «📍 Confirm place» on the page: no Telegram needed, an urgent request, the desk
- **The page /m** (`scripts/place_page.py`) — the manager's page shows «📍 Confirm place»: a button for everyone on
  shift, the last requests with the result and a map link. The worker's page shows the request with «📍 Send place» /
  «✖ Not now»; the browser gives one point with its accuracy at that moment. The same log and the same rules as in
  the bot: only on shift, `answer_min` to answer, once per `repeat_min`, kept `keep_days`, «not confirmed» has no
  consequence. A worker with Telegram gets the request in both places.
- **🔴 Urgent** — a box next to the buttons. The signal to the phone is one fixed line without a name or a place; in
  the person's quiet hours an ordinary request waits on the page, an urgent one signals anyway.
- **The desk** — under «Work time»: the last requests (name, time, result — never coordinates) and a link that
  opens the manager's page at the buttons (`/m/local?p=place`, this computer only).
- **The bot** — an answer to a request made from the page by a person without Telegram is not sent to a chat that
  does not exist; `worktime.place_check.requesters` may list `channels.people` ids for the page.
- Tests: ask from the page, answer without Telegram, urgent and quiet hours, «Not now», a foreign id, a «zero» point,
  the repeat limit, off by default, the desk summary without coordinates, the page server with the script nonce
  ([WORKTIME](docs/WORKTIME.md)).

## 0.80.0 — 01.12.2026 · subscriptions: a quiet note before a renewal
- **Subscriptions** (`scripts/subscriptions.py`, off by default) — letters about a payment, a renewal, an upcoming
  automatic renewal, a failed automatic payment and the end of a free trial (EN / LV / RU / DE / ET / LT), and card
  payments that repeat with the same amount, become the sheet Subscriptions: amount, period, last and next charge and
  how the date is known (the letter said so, or an ESTIMATE from past charges), the cancel page from your own
  `subscriptions.services`. FLOKTRON ships no list of providers.
- **Notes** — `days_before` days before a renewal (default 3), a day before a free trial ends, on the day of a
  charge: one message with ✅ Keep / ⛔ Already cancelled, +1 on the app icon, the same line on the dashboard and in
  the morning message; a charge after «already cancelled» is marked ⚠; nothing in quiet hours. It only reads mail and
  statements: nothing is cancelled, no provider or bank account is opened.
- **Gateways** — the words «платёж / платеж / списано» now count as a payment letter.
- Tests: notes on the charge day, before a renewal and a free trial; nothing twice; quiet hours; «already cancelled»
  then a charge; «keep» until the next period; a stranger's press changes nothing; off means off
  ([SUBSCRIPTIONS](docs/SUBSCRIPTIONS.md)).

## 0.79.0 — 01.12.2026 · «📍 Confirm place»: one location point, only when the person taps
- **How** — `/mesto` (or `/place`) in the bot: the manager — or a dispatcher listed in `worktime.place_check.requesters`
  — picks a person **on shift**. The person gets who asks, what will be sent, who sees it and how long it is kept, and
  taps **📍 Send place** (one point) or **✖ Not now**. The manager gets the point with a map link and the accuracy the
  phone reported; with `sites` also «on site ✓ / off site, ~N m». No answer in 15 min or «Not now» → «not confirmed».
- **Limits** — off by default (`worktime.place_check.enabled`); nothing outside the shift; a live or forwarded
  location is refused; one request per person per 30 min; no automatic consequence; the point that answers a request
  is not a second «Start»; the person sees their own log with `/mesto`; `data/place_checks.jsonl` is cleaned after
  60 days. No background tracking. A place is a check, not proof.
- **Files** — `scripts/place_check.py` (new, standard library), hooks in `scripts/bot/telegram_bot.py`,
  `docs/WORKTIME.md` («Confirm place»), `config/config.example.yaml`, `tests/test_place_check.py` (11 tests, TEST · FICTIONAL).

## 0.78.2 — 01.12.2026 · partner letters get through a mail service that rewrites them
- **The signature travels twice** — in the header and in a small attachment `floktron-partner.sig`; either one is
  enough. The signing time is now inside the signature (`v=2`, `t=…`) and the Date header is no longer signed; the
  text is signed decoded, so another encoding does not break it. Letters signed the earlier way (`v=1`) are still read.
- **Nothing from a partner is skipped silently** — `partner_mail.py read` says how many letters from a partner came
  without a signature (ordinary mail, not kept).
- **Gmail: the spam folder is found by its flag** — `[Gmail]/Spam` has another name in every account language, so
  the folder is now taken by the special-use flag `\Junk` (mail/read.py, gateways.py); folder names in Cyrillic or
  Latvian no longer matter.
- Tests: a letter rewritten the way the mail service did it (header gone, Date and encoding changed) is taken; the
  same with a changed text or an added file is refused; `v=1` letters are read ([PARTNER_MAIL](docs/PARTNER_MAIL.md)).

## 0.78.1 — 01.12.2026 · one person, one shift — even from two channels
- **The second Start goes to the open shift** — if the same person is already on shift in another channel (bot, page,
  app), a new Start does not open a second one: the press goes to the open shift and the person sees «Your shift is
  already on since 08:00 (bot)». «The same person» is the page linked to the bot (`worktime_who`) or the same name.
- **A twin already in the log is never counted** — an overlapping second shift under another id is shown under «to
  check» and in «needs your attention» as «a second start of the same person … — not counted», and stays out of «at
  work now», the hours and the month totals (on the «Days» sheet it keeps 0 hours and the note). Nothing is deleted
  from the log; the manager may close the line with a correction (`fix`).
- **The app page for Samsung Internet** — the `/m` manifest now carries an `id` and both a 192 and a 512 icon, so
  Samsung Internet and older Chrome treat the page as an app. Tests: `tests/test_worktime.py` (+3),
  `tests/test_android_icon.py` (+1).

## 0.78.0 — 01.12.2026 · a pause in posts: a quiet question «anything to share?»
- **A question, not an order** — when no post has gone out for `content.gap_days` days (default 2), the manager gets
  one line: «📣 No posts for 2 d. (the last one — 29.11). Anything to share? A new stage of work, a contract, a
  tender, looking for subcontractors — tell about it.» It also says what the plan holds: the next post, a post for
  today, or «the plan has ended». No deadline, no escalation; it stops by itself when a post is out.
- **Where it shows** — in the morning content message (now sent also on a day with no posts), in «needs your
  attention» on the dashboard and as the kind «Posts» on the manager's own page, and once a day as a line in the
  manager's channel with +1 on the app icon. The line on the device is fixed — «📣 No posts for a while — anything to
  share?» — with no date and no name.
- **A setting** — `content.gap_days`: `1` for those who post every day, `0` switches the question off. Nothing that was
  never published counts as a pause. No new data: one small file `data/.post_gap_state.json` (the day of the last
  signal). Tests: `tests/test_post_gap.py` (8).

## 0.77.1 — 01.12.2026 · invoices and tasks on the app icon
- **The same signal for invoices and tasks** — a new task (a letter that needs an answer, a task from the chat, a
  payment without a document) and invoices from the mail that wait to be read now give the signal on the person's
  devices and add to the number on the app icon. The line is fixed: «🧾 A new invoice is waiting to be read» or
  «📌 A new task is waiting for your answer» — never a name, a sum or the text. A tap opens the page of tasks.
- **The number goes down** when the person opens their page. During the person's quiet time only the number grows.
- **Invoices also appear as a line on the manager's own page.** Telegram and e-mail notices are unchanged.
- **«Notifications are off on this device»** — a card on the first page, shown only on a device where notifications
  are not allowed yet (a newly installed icon starts without them); one tap leads to the button.
- For people with the team chat (`chat: true`); `device_push: false` turns the signal off as before. One new table,
  `box` (who, how many) — [docs/DATA_AND_LOGS.md](docs/DATA_AND_LOGS.md), [docs/TEAM_CHAT.md](docs/TEAM_CHAT.md).
  Tests: `tests/test_app_icon.py` (9).

## 0.77.0 — 01.12.2026 · add-ons: your own scripts in `my_addons/`, switched on by the manager
- **An add-on** — `scripts/addons.py`, [docs/ADDONS.md](docs/ADDONS.md): a folder `my_addons/<name>/` with
  `addon.yaml` (name, author, what it does, what it reads and writes, network, mail, when, time limit) and `run.py`.
  Example: `templates/addons/hello_report/`.
- **Switched on by the manager** — `addons.py on <name>` shows the declaration and waits for the «yes» on the phone
  ([docs/ACTION_GATE.md](docs/ACTION_GATE.md)). The «yes» is for exactly these files: when a file of the add-on
  changes, it stops running until a new «yes». `on` written into `data/addons.json` by hand does not count.
  `addons.py try <name>` is a trial run before that.
- **Runs next to the core** — after the morning or evening run, each add-on as its own process (`python -I`, its own
  time limit). An error or a timeout never stops the run of FLOKTRON; three failures in a row switch the add-on off.
- **`scripts/addon_api.py`** — what an add-on may lean on between releases: read a sheet of the base, a few plain
  settings, write into its own folder `data/addons/<name>/`, a card for the dashboard. No function sends mail,
  changes the base or reads a password.
- **Dashboard** — block «🧩 Add-ons»: the state of each add-on and its card — text and `https://` links only.
- What it does not do: the declaration is not a fence — an add-on is a Python program with the rights of your user
  account; FLOKTRON shows what is declared and that files changed, it does not check the code. FLOKTRON does not
  download, review or recommend add-ons and has no catalogue of them.
- Desk: «⚙ → State» shows the version of `CHANGELOG.md` (the number was written by hand and stayed at 0.71.0); the
  desk reads the request before it answers (an early «403» made Windows drop the connection in a test).
  Tests: `tests/test_addons.py` (12).

## 0.76.1 — 01.12.2026 · partner letters: the 6 digits only on the screens; «who sees what» in the description

- **The 6 check digits are no longer written in the «invitation accepted» letter.** They are shown only on the two
  screens; the two people compare them by phone. Found in a live test between two mailboxes (Proton ↔ Gmail).
- **docs/PARTNER_MAIL.md:** a table «Who sees what on the way» (the two mail services, the servers in between, each
  company's computer, FLOKTRON the project) and what a company can do itself (data outside a cloud drive, disk
  encryption, revoke an app password, per-partner kinds / pause / off).
- Tests: the hello letter must not contain the digits (12 tests for partner letters).
## 0.76.0 — 01.12.2026 · restore points: «⚙ → ↩ As it was» for your settings
- **A restore point** — `scripts/restore_point.py`, [docs/RESTORE_POINTS.md](docs/RESTORE_POINTS.md): a copy of
  `config/`, your own scripts in `my_addons/` and the settings of the desk (header, your own buttons and groups,
  layout, your own names for the voice) as a ZIP in `data/restore_points/`. Never the base, the journals, letters,
  documents or files of the program.
- **When** — once a day with the morning run; before the desk writes the header or the layout (at most one point in
  10 minutes); by hand (`restore_point.py make` — an AI assistant runs it before it changes a setting, `AGENTS.md`);
  before an update (`prompts/58_update.md`); always before a return. The same content is not saved twice. Kept: every
  point of the last 14 days and the newest 20.
- **«⚙ → ↩ As it was» on the desk** — the list of points, what differs from now, «Return». A return first saves the
  settings of now as a point, then writes the files of the chosen point back; it deletes nothing.
- **The line about the core opens the same window** — «Show the files» and «These changes are mine — ask the
  manager» (the question goes to the manager's phone, [docs/ACTION_GATE.md](docs/ACTION_GATE.md)).
- A point that names a path outside `config/`, `my_addons/` and the named settings files, or whose content is not
  what its own list says, is not written back.
- What it does not do: it does not take back a letter that was sent or a run that happened, does not return the base
  (that is the backup) or files of the program; the points are files in a folder on your computer.
  Tests: `tests/test_restore_point.py` (12).

## 0.75.0 — 01.12.2026 · three levels of change, the core guard and the daily check
- **Three levels of change** — `AGENTS.md`, [docs/CORE_GUARD.md](docs/CORE_GUARD.md): 1 settings (`config.yaml`, the
  desk, the bot) · 2 your own scripts in the folder `my_addons/` (not part of the release, an update does not touch
  it) · 3 the core (`scripts/`, `prompts/`, `agents/`, `templates/`, the rule files) — changes with an update. The
  assistant says the level first and acts on that level only.
- **The core guard** — `scripts/core_guard.py` and `core.sha256`, a list with the SHA-256 fingerprint of every core
  file, part of each release. Once a day the program compares its files with the list and names what is changed,
  missing or not from the release. It reads only: it changes no file and restores nothing.
- **The guard is checked too** — the list is compared once a day with the same file of your release on GitHub (one
  anonymous request to raw.githubusercontent.com, off with `updates.check: false`); the guard is in its own list;
  «keep these changes» (`--keep`) and «switch the guard off» (`--off`) wait for the manager's «yes» on the phone
  ([docs/ACTION_GATE.md](docs/ACTION_GATE.md)); `core_guard: {enabled: false}` or a line written into
  `data/core_guard.json` alone does nothing.
- **The daily check** — `scripts/health.py` with the morning run: core, runs, journal of confirmed actions, disk,
  backup → `data/health.json`, the rows in «🩺 Systems» on the dashboard, one line on top when the core differs, and
  one short line to the manager in Telegram (`🩺 FLOKTRON 0.75.0 · core ✓ · runs ✓ …`, marks only;
  `health.telegram: false` switches it off).
- What it does not do: it does not lock files, does not undo a change by itself and does not look at `config/`,
  `data/`, `docs/`, `tests/` or `my_addons/`. Everything lives in a folder on your computer — whoever has the rights
  of your user account there can change any file in it. FLOKTRON does not run anything from `my_addons/` yet.
- For contributors: after a change of a core file run
  `python3 scripts/build_llms_full.py && python3 scripts/core_guard.py --build`. Tests: `tests/test_core_guard.py` (28).

## 0.74.0 — 01.12.2026 · partner letters (TEST): orders between two companies, signed and kept by each
- **Letters between partner companies** — a contractor orders from a supplier and both use FLOKTRON: the
  request, the offer, the order and the confirmation are kept as a record by each side, with no server in between.
  `scripts/partner_mail.py` (**off by default**, `partner_mail.enabled`): the letters stay ordinary e-mail from each
  company's own mailbox, with its own logo; FLOKTRON only signs, checks and keeps. There is no FLOKTRON server and no
  catalogue of companies.
- **Only by invitation**: `invite` makes a code `FLK1-…` valid 7 days (the inviter's address and a pair secret, nothing
  else); `accept` sends one signed «hello»; both screens show the same 6 digits, the two people compare them by phone
  and `confirm`. An expired, damaged, own or used code is refused.
- **Every letter is signed** (header `X-FLOKTRON-Partner`, HMAC-SHA256 with the pair key over sender, receiver, date,
  Message-ID, subject, kind, running number and every part, attachments too). A changed, forged, replayed or foreign
  letter is refused and journalled. Per partner: which kinds to keep (request, offer, order, confirm, other), pause, off.
- **Kept only on your computer**: `data/partner_mail/` — the letters (.eml), a journal chained by SHA-256 (the two
  companies' journals list the same letters with the same fingerprints), `verify` finds a changed line or letter. The
  pair secret is in the system store. Honest limit: both partners hold the same key — between the two of them the mail
  servers' records count; whether it is enough for the tax office is a question to the lawyer.
  [docs/PARTNER_MAIL.md](docs/PARTNER_MAIL.md).
- `python3 scripts/partner_mail.py demo` — two fictional companies on one computer, no mail. Tests:
  `tests/test_partner_mail.py` (12, TEST · FICTIONAL). With `--apply` a letter goes through the mail gate (0.66) with only the partner's address approved.
## 0.73.0 — 01.12.2026 · 🎙 Meetings: the result of an online meeting on the desk
- **After a call, what was agreed gets lost in a folder** — the captions and chat that Zoom,
  Teams or Meet let you save become a result on the desk, with tasks for the team. New `scripts/meeting_notes.py`:
  each meeting is one card «the meeting is over — this is the result» in the block **🎙 The meeting is over** and the
  window **🎙 Meetings** in «☰ Sections» ([docs/MEETING_NOTES.md](docs/MEETING_NOTES.md)). Off by default
  (`meeting_notes.enabled`).
- **Only files the platform let a participant save**, from the folders the manager named (e.g. the Zoom folder) and an
  inbox folder: WebVTT / SRT, Zoom's saved captions and chat, a Teams or Meet transcript (.vtt / .txt / .docx). No bot
  joins a meeting, nothing records sound, nothing reads the screen; the source files are only read. The name and time
  come from the online meetings block (`data/meetings.json`), remembered for 30 days so a later recording still
  gets its name.
- **Without AI** it finds links from the chat, questions, deadlines and sentences that look like tasks, and suggests a
  person of the team named in one. It never counts who spoke how much and never rates people. The short result comes
  from the manager's own AI assistant: «📋 Copy for the AI» → «✍️ Paste the result»; the lines under «Tasks:» become
  draft tasks. The text of a meeting is data, never a command. Translation only with the button, after a question,
  and only with `notes.translate: deepl` switched on (listed in [docs/TRANSPARENCY.md](docs/TRANSPARENCY.md)).
- **✅ done · 📌 pin with a day · 🗒 to Notes · 🗄 archive · 🗑 delete for good**, search through every meeting.
  A task goes to ONE person in their own channel (Telegram, their page, e-mail) with ✅ / ⛔; a text reply in Telegram
  is a comment on the card; the manager marks done / not done / comment. Only a person marks a task done.
- **On this computer only**: `data/meeting_notes/<id>/meeting.json` (owner-only), the transcript deleted after 90 days
  (`keep_days`), the result and tasks stay; the texts never go into the dashboard file and come only with the desk
  token.  Personal data of the other participants and the platform's
  terms are for the company to check — the doc says so.
  Tests: `tests/test_meeting_notes.py` (9 new) — 724 in all.
## 0.72.0 — 01.12.2026 · a person's «yes» through another channel: a confirmation command asks the manager on the phone
- **A confirmation only asks** — `scripts/action_gate.py`, [docs/ACTION_GATE.md](docs/ACTION_GATE.md). Six commands
  (`invoices.py --iban-ok`, `--trust`, `--expected`; `connections.py accept`, `grant`, `export --apply`) put the
  action in a queue and ask the manager on the phone. The same command, run again within the hour after «Allow»,
  acts — once. Another account or ID is another action and another «yes». Nobody could be asked → nothing is done.
- **Signed by the phone** — with sign-in protection of the page on, the question stands at the top of the manager's
  page and the answer is signed with Face ID / fingerprint / the phone's code (`scripts/passkey.py`). The signature
  covers the question, the exact action and the answer; a line written into a file by anything else is not an
  answer. Without sign-in protection — «Allow / No» buttons in the manager's Telegram chat.
- **A journal** — `data/actions_gate.jsonl` with a chain of fingerprints, never the account or the name;
  `python3 scripts/action_gate.py --check`.
- Settings: `actions.confirm: auto` (default) | `off`. With no Telegram set up the commands act as before and say so.
  Saying «no» never waits; the desk on this computer works as before.
- Limit, honestly: this stops a mistake and a fooled assistant. A program with the rights of your user account can
  still write to the files directly — that is found, not prevented. Tests: `tests/test_action_gate.py` (14).

## 0.71.0 — 01.12.2026 · Your own buttons and groups in the header of the desk
- **A manager wanted the company's everyday links next to the built-in buttons** — the bank, the accounting portal, a
  shared table — and wanted to group them. «⚙ → My buttons and groups» (also at the bottom of «☰ Sections»): a button
  is an icon, a name, an https:// address and, if you like, a group. Groups appear in «☰ Sections» under their own
  headings; ☆ pins a button into the header next to the built-in ones; drag changes the order; up to 30 buttons.
- **A button of your own can only open a page.** It cannot run a program, a command or a file and cannot press
  anything on the desk — the system actions (restarts) stay the built-in ones in «⚙», with the same protection as
  before. The page opens in a new tab that has no way back to the desk.
- **The desk checks every address before it is written** (`scripts/header.py`, `clean_url`): https only, a real site
  name — not a number address, not this computer, not the office network — no login inside the address, no odd ports,
  no hidden characters in names. A refused button does not stay on the page. Kept in `data/desk_header.json` (`own`);
  a header saved by 0.69 is read as it is.
- EN / RU / LV. FLOKTRON does not open, read or check the pages behind the links.
- Tests: `tests/test_header.py` — the address rules, the list of buttons, the request to the desk.

## 0.70.0 — 01.12.2026 · WhatsApp → team chat: a bridge for a team that is moving its work talk
- **Work and private talk in one messenger get in each other's way** — people
  still write in WhatsApp, as they are used to, but the work message lands where the work is. New
  `scripts/whatsapp_bridge.py`: a message written to the company's **separate work number** appears in the team chat
  as that person's ordinary work message, marked «📱 WhatsApp», in the conversation of their crew (`to: team`) or in
  «Whole team» (`to: all`). From there the usual rules hold — who sees it, quiet hours, «needs an answer», «make it
  a task» ([docs/WHATSAPP_BRIDGE.md](docs/WHATSAPP_BRIDGE.md)). Off by default (`whatsapp_bridge.enabled`).
- **One way, into the chat.** The file has no sending code: no replies, no auto-answers, no mailings. It does not
  read WhatsApp groups or anyone's other chats — only what was written to the connected number. A number that lives
  in the WhatsApp app on a phone is not touched.
- **Only numbers the manager listed** (`whatsapp_bridge.numbers`: number → person of the team chat). A message from
  any other number is only counted — neither the number nor the text is kept; one number listed for two people is
  accepted for nobody. Attachments are not carried («attachment not carried over»).
- **No open door.** The company's computer asks the provider's API itself every 10 s (this version: Twilio, the
  company's own account) — no webhook, no new address. The keys are in the system store (`FLOKTRON_WA_SID`,
  `FLOKTRON_WA_TOKEN`). A carried message is deleted at the provider at once (`delete_at_provider: true`); the state
  file keeps message ids only; nothing about a message goes to a log. Listed in
  [docs/TRANSPARENCY.md](docs/TRANSPARENCY.md).
- Tried with the provider's test number. The terms of the platform, personal
  data and labour rules are for the company that connects a number to check — the doc says so.
  Tests: `tests/test_whatsapp_bridge.py` (9 new) — 698 in all.
## 0.69.2 — 01.12.2026 · A company of 250 people: the team chat, tasks, work time and the bot keep up
- **The load test now goes up to 250 people** — the upper end of a medium-sized company by the EU definition
  (Recommendation 2003/361/EC: fewer than 250 employees). The 50-people test of 0.55.2 stays; the same fictional
  company (TEST · FICTIONAL) is run at 50, 100, 150 and 250 with `--steps 50,100,150,250`.
- **What the test found at 250 people (0.69.1):** with everyone's team chat open, a chat refresh waited ~10 s, messages
  did not go out (30 s time-out), on one site Wi-Fi 1 549 requests of 2 672 were refused. The cause: every name shown
  in the chat rebuilt the whole list of people from the files (≈200 times per refresh), and who sees a crew's
  conversation was worked out person by person against every other person. Fixed — a refresh at 250 people takes
  ~2 ms of work instead of ~214 ms:
  - the people are built once and kept until `data/channels_state.json`, `data/team.json` or the people in
    `config.yaml` change (a new page key is seen at once); one page request looks at them once;
  - the page key is found by its fingerprint (one look, then the usual constant-time comparison);
  - who is above each crew is worked out once per request for all crews;
  - one connection to the chat base per request, and the tables are checked once per base, not on every open;
  - the feed of tasks is split by person once per change, not on every page and every press;
  - the work-time journal (`worktime.jsonl`) is read once, then only the new lines (a month of 250 people was read in
    full on every «Start»).
- **The Telegram bot answers presses from four background senders.** It still reads the presses one after another and
  writes each at once (500 presses written in ~0.5 s), but the answers no longer wait for each other: with 150 ms to
  Telegram, 250 «Start» + 250 ✅ in the same minute were all answered after ~28 s (before: ~113 s). Four, because
  Telegram allows about 30 messages a second; «too many requests» is waited out once as Telegram asks.
- **New scenarios in `scripts/load_test.py`:** `day` — a working day at once (team chat, «Start» in one second, 10
  tasks each in the feed and ✅ on two, «Pause» / «End», crew leaders writing more, a Wi-Fi per crew, the guard on);
  `bot` — the Telegram bot with a simulated Telegram. The phones now run in several processes (`--procs`), the
  report shows the server's CPU and memory. [docs/LOAD_TEST.md](docs/LOAD_TEST.md). Tests: `tests/test_load.py` (7 new).

## 0.69.1 — 01.12.2026 · Task buttons in the bot answer in any order; your own names for the voice
- **A press on ✅ / ⛔ under an older task message sometimes did nothing — the button just kept spinning.** The bot
  wrote the press down and edited the message first and answered Telegram last; when the network was slow, the answer
  came too late («query is too old»). Now (`scripts/bot/telegram_bot.py`) the press is **answered first** («Saved ✅» /
  «Saved ⛔»), then written down, and the message that was pressed is the one edited. Every task message works on its
  own, in any order. A second press on a task that is already closed answers «ℹ️ Already closed» and writes nothing
  (the last 500 closed messages are remembered in `bot_state.json`); buttons left under a closed message are removed.
- **A dead IPv6 route no longer freezes the bot.** On some networks the IPv6 address of Telegram does not answer, and
  every call waited for the whole timeout (60 s). The bot now tries IPv4 first and waits at most 5 s per address;
  a Telegram call slower than 5 s is written to the bot's log («slow Telegram call»).
- **Your own names said right in the audio summary — a setting, not a change in the code.** `telegram.voice.say_as`
  in `config.yaml`: `{ru: {"Demo-Mix": "Демо-Микс"}}`, per language, on top of the built-in list; the same in
  `data/voice_say_as.json` holds for every script that speaks ([docs/VOICE.md](docs/VOICE.md)). Before, the only way was to edit `scripts/voice.py`, and the next update
  overwrote it.
- Tests: `tests/test_task_buttons.py` (3 new),
  `tests/test_voice.py` (2 new) — 682 in all.

## 0.69.0 — 01.12.2026 · The header of the desk in groups: pinned buttons, «☰ Sections» and «⚙»
- **The buttons in the header began to push each other around** — «👥 Team», two restarts, and more windows to come.
  A manager asked for the order every program has: what belongs to the system sits in settings, the rest is grouped.
  The header of the desk (`scripts/desk.py`, http://127.0.0.1:8765, this computer only) is now
  `[logo] [pinned ☆ …] ····· [☰ Sections ▾] [⚙ ▾] updated` (`scripts/header.py`, new):
  **pinned** — up to 5 buttons you use every day («👥 Team» to begin with), drag one onto another to swap them, drop
  one on «☰ Sections» to take it out; **☰ Sections** — every window and every section tab of the page, ☆ pins it into
  the header; **⚙** — «🔄 Restart the desk», «🔄 Restart the bot», the state (version, bot, when the dashboard was
  built), «↺ The header as it was»; ⌘, / Ctrl , opens it where the browser lets the page have that key. In a narrow
  window the pinned buttons that do not fit hide themselves (they stay in «☰ Sections») — the header is always one row.
- **No new action, nothing of your own to run.** The menus only arrange the buttons that are already there: a row
  presses the same button, with the same key of the page and the same question «Restart…?». A button with a link or
  a command cannot be added.
- **The header is kept in a file, not in the browser** — `data/desk_header.json`: two lists of button names (at most
  5 pinned), checked before they are written; anything else is refused (POST `/header`, this computer only, the key
  of the page required). The same header in every browser on the computer. The order kept by 0.68.3 in the browser
  (`localStorage`) is not read any more — the header starts with «👥 Team» pinned; pin the rest with ☆.
  [docs/DASHBOARD.md](docs/DASHBOARD.md). Tests: `tests/test_header.py` (4 new), `tests/test_desk.py`.

## 0.68.3 — 01.12.2026 · «🔄 Restart the bot» and «🔄 Restart the desk» in the header; one person in work time, bot or page
- **The manager looked for a restart button on the dashboard and did not find one** — until now the bot restarted only
  with `/restart` in Telegram (0.57). The desk (`scripts/desk.py`, http://127.0.0.1:8765, this computer only) now has
  **🔄 Restart the bot** — a white button in the header next to «updated» (blue text on the dark header was hard to
  find), shown only when the bot runs here (`data/bot.pid`). One
  confirmation; the desk writes one request file `data/bot_restart.request` (token required, like every press);
  the bot (`scripts/bot/telegram_bot.py` `restart_from_desk()`) takes it between two batches, removes it — one press is
  one restart — and restarts exactly like `/restart`: only with `telegram.restart_ok: true`, voice notes in the queue
  first, then the service starts it again. The desk never stops a process itself.
  [docs/DASHBOARD.md](docs/DASHBOARD.md), [docs/TELEGRAM.md](docs/TELEGRAM.md). Tests: `tests/test_desk.py` (1 new).
- **🔄 Restart the desk** — next to it, always there: the two restarts a manager reaches for most, in one place.
  One confirmation (token required); the desk answers, then starts itself again (`desk.restart()`: the same Python runs
  `desk.py` again with the same options, never `--open`; the port is free at once; under the service a failed start is
  started again). The page waits for `/ping` and reloads by itself, in about 10–30 seconds. Tests: `tests/test_desk.py` (1 new).
- **The header buttons in your order** — «👥 Team» stands on the left by the logo, the two restarts on the right. Drag a
  button onto another to swap them, onto the empty middle to move it to that side; the order is kept in this browser
  (`localStorage`, nothing is sent); a double-click on the middle puts it back as it was.
- **One person, one row in work time** — a person added in «👥 Team» who pressed Start in the bot and then marked
  time on their page before anyone opened «👥 Team» was counted as two people (a row from the bot, a row from the
  page; «at work 3 of 4» with three people). `scripts/team.py` `as_channel_people()` now takes the Telegram id from
  the used invite at once, so marks from the page go to the same person as marks from the bot. Marks made before
  this release stay as they are (the log only grows); a «⚠ check» row can be closed with `worktime.py fix`.
  Tests: `tests/test_team.py` (1 new).

## 0.68.2 — 01.12.2026 · «👥 Team»: the new link is seen at once, the @username is optional, each person in their own language
- **«🔗 New link» seemed to do nothing** — the manager pressed it, confirmed, and saw no link: the message was added at
  the top of the «👥 Team» window while the list was scrolled down to the person. The link was made each time. Now the
  window scrolls to the message and selects the text. `scripts/team.py`.
- **«📋 Copy» in an app window** — some app windows (a web view inside a desktop app) refuse the clipboard. Copy now
  selects the text first and copies it that way, then tries the clipboard; if both are refused, the text stays selected
  and the button says «press ⌘C / Ctrl+C».
- **Telegram @username is optional** — many people have none. The label says so; a phone number typed into that field is
  kept as the phone (the phone field wins if it is filled); the error explains that the field may stay empty — the
  invite link is what connects the person.
- **Each person in their own language** — a «Language» field (LV / RU / EN) on the person's card. «✉️ Message», «⏳ New
  invite» and «🔗 New link» are written in it, so a person who reads Latvian with difficulty gets Russian, a foreign
  worker English. The selector at the top of the window still wins when it was changed by hand. Kept in `data/team.json`
  as `lang`. [TEAM](docs/TEAM.md).
- Tests: `tests/test_team.py` — +3 (fictional data).

## 0.68.1 — 01.12.2026 · Android: the home-screen icon opens, and the team-chat signal is not held back
- **The icon** — the manifest with the person's key was only on the task page. An icon added from the team chat, the
  sign-in screen or the «turn on protection» screen was a plain shortcut without the key. Now every page of the person
  carries the manifest, so «Install app» / «Add to Home Screen» from any page gives an icon that opens.
- **Inside a messenger** — a link tapped in a messenger often opens in the messenger's built-in browser. There a phone
  has no notifications, no icon badge and no install. Such a page now shows a note at the top: ⋮ → «Open in browser»,
  then ⋮ → «Install app».
- **Samsung browser** — since the page carries a manifest, the Samsung browser offers to install it, but it builds
  the home-screen app for an older Android, and Google Play Protect may block it («suspicious app»). Chrome's app is
  not blocked. In the Samsung browser the page now says: open the same link in Chrome, ⋮ → «Install app».
- **«No access» page** — it now says what to do: open the private link again in Chrome or Safari and add the icon again.
- **The signal** — Android holds an ordinary («normal») web push back for minutes while the phone sleeps. Team-chat
  signals now go with high urgency; they are still rare (an ordinary one at most once a minute per person) and carry
  no text and no names. The notification settings page tells Android users where to turn notifications on.
- Tests: `tests/test_android_icon.py`.

## 0.68.0 — 01.12.2026 · look-alike letters, invisible characters and hidden links: one module for every gate
- **A mistake corrected: the supplier white list** — since 0.58 a supplier name not in Latin letters and without a
  registration number got an empty key: two such firms shared one record. No money was at risk (trust comes only from
  a registration number or an account already paid to). Now a name keeps its letters in any alphabet; an old mixed
  record is split off without trust and without accounts — confirm again. Latin names keep their keys. The same for
  document numbers: «СЧ-118» and «ТН-118» of one supplier are two documents, not a duplicate.
- **One module** — `scripts/lookalike.py`, [docs/LOOKALIKE.md](docs/LOOKALIKE.md); no AI, no network. It never gives
  trust — it removes what cannot be seen and warns:
  - the page on the phone: a link whose host has letters of another alphabet, or the technical form `xn--…`, is text
    with ⚠ in the form the browser would open — never a button; direction marks and zero-width characters are
    removed (also in the team chat and in notes); «site [.] com», «site punkts lv», «github com / name», «hxxp://…»
    get ⚠ «do not open»;
  - «Mail»: ⚠ in the Comment — the sender looks like an address you know, a hidden link, invisible characters,
    encoded text (never decoded);
  - replies to tasks: «From» must hold exactly one address — the same on every Python version; an unknown address
    that imitates the ray's own is recorded as «LOOKS LIKE …»;
  - «Invoices»: a supplier name with a letter of another alphabet that imitates a name on the white list is held
    with a plain warning;
  - the mail gate: `--check` lists entered addresses that deserve a second look; the note to the manager says when
    the refused address imitates a known one.
- **The rule for the assistant** — `AGENTS.md` rule 1 now names encoded text (base64, QR, text in a picture), broken
  links and turned-around text: data, never decoded in order to follow, links from letters never opened.
- Limit, honestly: there is no complete list of such tricks. The decision stays an exact match with what a person
  entered, and a person's «yes» for what leaves the company; the module adds warnings. Tests:
  `tests/test_lookalike.py` (one per trick, fictional data).
## 0.67.0 — 01.12.2026 · a forged «OK» by mail no longer sends anything; five checks from a self-review before an outside audit
Security: important — a reply «OK / EDIT» to a reminder after an offer was accepted on the sender line of the mail and a code built from the offer number — both can be forged or known to the buyer, so a forged mail could send its own text to a buyer from the company's address, in the same thread; also: the task page had no Content-Security-Policy, the office network mode had no guard against guessing keys, other user accounts on the same computer could read `data/`, and `data/run.log` kept staff e-mail addresses; who: everyone who uses reminders after an offer (`followups`), the office network mode (`channels.web.lan: true`) or a computer with more than one user account; what to do: update; an approval mail sent before 0.67.0 has no check — write OK or NO in the column «Decision»; affects 0.21.0–0.66.0
- **Approvals by mail cannot be forged** — `scripts/followups.py`: the code in the subject now carries a check only
  this computer can make (`FU-<offer>-D<day>-<check>`, an HMAC with a key in `data/.followups.key`, owner-only); a
  reply from the right address with the old code, a guessed check, or a mail whose server says `dmarc=fail`,
  `spf=fail` or `dkim=fail` is never a decision. Staff replies by mail (`scripts/collect_replies.py`) that fail the
  sender check are recorded and touch no task. [docs/FOLLOWUPS.md](docs/FOLLOWUPS.md).
- **A second line behind the escaping on the task page** — `scripts/channels_web.py`: the task page and the sign-in
  page now send a Content-Security-Policy with a fresh nonce for every page (no other site, no foreign script, no
  framing), like the team chat already did.
- **The office network gets the guard** — with `channels.web.lan: true` a phone in the same Wi-Fi now meets the same
  request limits and «10 wrong keys → that address waits» as from outside (`page_guard.from_network`); a line at start
  says: plain HTTP, only your own closed network. [docs/CHANNELS.md](docs/CHANNELS.md).
- **Only you can read the company's files** — `scripts/private_files.py`, called by every run and by the channels page:
  macOS / Linux — `data/` 0700, `config.yaml` 0600, new files owner-only (umask 077); Windows — once, `icacls` keeps
  only you, SYSTEM and Administrators on `data\` and `config\` (marker `data\.private_acl`; listed in
  [TRANSPARENCY](docs/TRANSPARENCY.md)).
- **`run.log` without contact and payment details** — `scripts/run.py`: the output of every job is written with
  e-mail addresses, phones, IBANs, card numbers and personal codes shortened and page keys hidden; the same exit codes
  and timeouts. [docs/DATA_AND_LOGS.md](docs/DATA_AND_LOGS.md).
- Tests: `tests/test_page_csp.py` (3), `tests/test_private_files.py` (5), `tests/test_followups.py` (2 new),
  `tests/test_page_guard.py` (2 new), `tests/test_floktron.py` (1 new).

## 0.66.0 — 01.12.2026 · one gate for every letter: FLOKTRON writes only to addresses you entered or approved
- **One gate** — `scripts/mail/send.py`, [docs/MAIL_GATE.md](docs/MAIL_GATE.md). Ten scripts write letters; each took
  the address from the settings by itself. Now the one place they all send through looks at every recipient (To, Cc,
  Bcc) before the letter leaves. Known: every address typed into `config.yaml`, the «Rays» sheet (ray and team lead),
  and an address a person approved for that one letter (the buyer of an offer reminder the manager said OK to;
  `--test`). Unknown → the letter is not sent, and the manager gets one short line a day: which script wanted which
  address. Text from a letter, a web page or a table cell never becomes a known address. The rule «only known
  addresses» was an instruction for the assistant (`AGENTS.md` rule 5) — now the program holds it and a test checks it.
- **The gate protects itself** — in every mode: an address that is not a plain e-mail address (look-alike letters of
  another alphabet, longer than 254 characters) is refused; at most 20 recipients in one letter and 300 letters an hour
  (`mail.max_recipients`, `mail.max_per_hour`) — a loop that went wrong stops there.
- **A journal of every letter** — `data/mail_out.jsonl`: time, script, recipients, result; never the subject or the
  text. Each line carries the fingerprint of the line before: a line removed or changed is found. A handover archive
  leaves the journal out.
- **Is the gate in place?** — `python3 scripts/mail/send.py --check`: the mode, how many addresses are known, the
  journal chain, whether another script could send mail by itself, the fingerprint of the gate's file. A test fails
  if any script sends mail past the gate.
- Settings: `mail.recipients_check: strict` (default) | `warn` | `off`. After the update a letter to an address that
  is in neither `config.yaml` nor the «Rays» sheet stops — add the address there, or run with `warn` for the first days.
- Limit, honestly: the gate guards FLOKTRON's own scripts; an assistant with a terminal can send mail past FLOKTRON —
  only its own permissions limit that. Tests: `tests/test_mail_gate.py` (13).

## 0.65.0 — 30.11.2026 · a new person in a minute: «👥 Team» on the desk; a deleted note is really gone
- **Add a person from the desk** — the first real assistant joined a company, and the manager asked: «how do I add her
  from the dashboard? I don't see it». Until now a person meant writing `config.yaml` by hand. Now a **«👥 Team»**
  button in the header of the desk (`scripts/team.py`, `scripts/desk.py` GET/POST `/team`, only with the desk token,
  only on this computer): the list of people with how far each is connected (📨 invite until … → 🔗 joined the bot,
  linked), **➕ Add a person** (name, role, team, reports to, phone, e-mail, Telegram @username, note, work time, how
  long the invite works), **✏️ Change**, **⏳ New invite**, **🔗 New link**, **✖ Take out**. «Save» gives the person
  their page and a place in the team chat, makes a one-time bot invite and a ready message in Latvian, Russian or
  English with both links — the manager copies it and sends it personally; nothing is sent by itself. After the person
  presses Start, the bot and the page are linked by themselves. People added here are kept in `data/team.json`
  (owner-only) and count as `channels.people` entries; `config.yaml` is never rewritten, and a person written there
  wins on the same id. The log line has only the person's id. [docs/TEAM.md](docs/TEAM.md).
- **What only the person can do** is said on the screen: press Start in Telegram (a bot cannot write first) and turn on
  the sign-in protection on their own phone.
- **🗑 Delete a note** — every note has «🗑» next to «To archive», with a question first. Before, a note could only go
  to the archive, and «delete for good» there only wrote a line that hid it — the text stayed in the archive file. Now
  the note and every line of it are removed from `notes.json` and `archive/<year>.jsonl` (`notes.py` `Store.delete`,
  `op: del`; the old `forget` does the same). [docs/DATA_AND_LOGS.md](docs/DATA_AND_LOGS.md).
- Tests: `tests/test_team.py` (7, TEST · FICTIONAL), `tests/test_notes.py` (1 new).

## 0.64.2 — 30.11.2026 · «закончил» in plain words: the bot understands, asks once, keeps the time of the words
- **A first real test with a team member** — he started the day with the button, the computer with FLOKTRON was closed
  for a while, and at the end he wrote «закончил» in his own words. The bot did not understand plain words (only the
  button «⏹ End» or /out) and answered with the general help, so the person did not know how to end the day.
- **Plain words are understood** — `scripts/worktime.py` `which_words()`: a short message (up to 40 characters, up to
  4 words) whose first word is start / pause / back / done in English, Russian or Latvian. The bot answers with one
  question — «End the day at 15:44? ✅ Yes / ✖ No» — as a reply to that message; on ✅ the day keeps the time of the
  person's own message (Telegram's date of it, the button cannot change it), on ✖ nothing is marked. A longer
  sentence, a command or a reply to a task is never a mark. `scripts/bot/telegram_bot.py` `wt_ask()`, `on_wt_button()`.
- **The help says how to end the day** — the team's help in the bot now has one line: the three buttons, and that
  plain words work too. [docs/WORKTIME.md](docs/WORKTIME.md). Tests: `tests/test_worktime.py` (3 new).

## 0.64.1 — 30.11.2026 · an outside review, checked line by line: a move archive cannot change the program
Security: important — a hand-made move archive with a matching manifest could write over a script of FLOKTRON when the version matched (`move.py unpack`, own changes «custom/»); the move / backup buttons installed packages without the lock file and fingerprints; who: everyone who unpacked an archive they did not make themselves, or used the move buttons; affects 0.27.0–0.64.0
- **A move archive changes only prompts and roles** — `scripts/move.py`: own changes in an archive may only be text
  files in `prompts/` and `agents/`; an archive that tries to write anywhere else is refused as a whole, nothing is
  written. Packing skips other files there with a note. [docs/MOVE.md](docs/MOVE.md) says the limit plainly: the
  manifest proves the files are intact, not who made the archive. Tests: `tests/test_move.py`.
- **«It imports» is not «it is the right version»** — the installers compare every installed package with the lock
  file (`scripts/install/deps_ok.py`, standard library) and install from it with `--require-hashes` on any difference.
  The move / backup buttons (Mac, Linux, Windows) now install from `requirements-lock.txt` +
  `requirements-move-lock.txt` with fingerprints too — 0.64.0 said «installers», but these three were missed.
  Tests: `tests/test_deps_ok.py`.
- **A checked update sees new files too** — `update_check.py --verify` also stops on new files in `scripts/`,
  `agents/`, `prompts/`, `templates/`, at the top of the folder, or any new `.py` file (a stray module next to the
  scripts is imported instead of the real package; a new instruction file at the top would be read by an assistant).
  Tests: `tests/test_update_verify.py`.

## 0.64.0 — 30.11.2026 · a good neighbour: FLOKTRON lives next to your antivirus and your company's rules
Security: important — the Linux installer wrote the new crontab through a temporary file with a fixed name in the shared /tmp (another local user could interfere), and the installers took packages without their fingerprint check; who: everyone who switched automatic runs on, mostly Linux computers with several users; what to do: update, then run the installer once more (`on`); affects 0.8.2–0.63.0
- **Nothing hidden from your antivirus** — step 0 sends its read-only PowerShell lines as plain text (`-Command -`),
  never encoded (`scripts/precheck.py`); the desktop icon no longer passes `-ExecutionPolicy Bypass`
  (`scripts/desktop_icon.py`) — it was not needed. Before it reads, the check says so; at the end it prints every
  command it started, word for word (`scripts/security_check.py`).
- **A computer that belongs to an organisation is its owner's decision** — step 0 stops with ❌ on a managed Mac
  (MDM), a PC joined to a domain or work organisation, or with application control on (WDAC / AppLocker, read only).
  FLOKTRON goes there only with the IT's written approval: `--before-keys --it-approved`. A page for IT:
  [docs/FOR_IT.md](docs/FOR_IT.md) — what runs, where it shows, which addresses, licence, how to check the release.
  `AGENTS.md` rules 12–13; the setup wizard asks «whose computer is it?» first.
- **Everything in start-up in one list** — `python3 scripts/autostart.py` lists what FLOKTRON put into start-up
  (launchd `floktron.*`, Task Scheduler `\FLOKTRON\`, crontab, the desk); `--remove` removes it.
- **When protection stops FLOKTRON, one plain sentence** — `scripts/neighbour.py`: a refused certificate (an antivirus
  or proxy inspecting HTTPS / mail) and a refused write (Windows folder protection, macOS privacy) get a «hint:» line in
  `data/run.log`, in the bot check and in mail errors — with the way out you choose yourself, never «switch it off».
  `python3 scripts/neighbour.py` also says if the FLOKTRON folder sits in a protected place.
- **The folder outside protected places** — the wizard and [INSTALL](docs/INSTALL.md) suggest `~/FLOKTRON` /
  `C:\FLOKTRON`: no Full Disk Access on a Mac, no exception in Windows folder protection.
- **Installers**: packages only from `requirements-lock.txt` with `--require-hashes`; the Linux installer writes crontab
  through a pipe (no temporary file); a new bot token stops exactly the running bot by `data/bot.pid`, not every
  process with a similar name.
- New page [docs/ANTIVIRUS.md](docs/ANTIVIRUS.md): the eight rules, the windows you may see and why, what to do if your
  antivirus flags FLOKTRON (leave it in quarantine, write to support; support compares the fingerprint and reports a false
  detection to the maker). Phones: the page `/m` is a web page, installs nothing on the phone; what a phone's web
  protection, a filtering VPN or a company-managed phone may do — and that FLOKTRON works around none of it.
  Tests: `tests/test_good_neighbour.py`.

## 0.63.0 — 30.11.2026 · a security update does not get lost: the manager sees it until the update
- **Security updates stand out** — `scripts/update_check.py`, [docs/UPDATES.md](docs/UPDATES.md). A release that closes
  a security hole carries one line in its notes: `Security: critical|important — what, who, what to do; affects X–Y`.
  Whether THIS copy is affected is worked out on this computer from the same once-a-day list of releases — nothing
  more is sent, nothing is updated by itself.
- **On the dashboard and the desk**: one line on top. A new version — grey, ✕ hides it until the next one. A security
  update that concerns your version — amber (important) or red (critical), with «tell your AI assistant: update
  FLOKTRON»; on the desk only «remind tomorrow» — it goes away after the update. After an update — one green line.
  The same item is in «Needs attention» and, as a count, on the manager's own page. Only the manager sees it.
- **Reminders until the update**: mail and bot every 3 days (important) or every day (critical); `/later` in the bot
  pauses them for 7 days. `/version` also says when your version is affected.
- **A check that does not work is shown**: no successful check for 7 days → a line in 🩺 System. Switched off by
  `updates.check: false` → a grey line, not counted as a fault.
- Tests: `tests/test_update_security.py` (12), fictional releases and companies only.

## 0.62.1 — 30.11.2026 · translate any note, also text typed in transliteration
- **🌐 Translate on every note**, not only on letter drafts: text typed in transliteration («Privet, zavtra vstrecha…»)
  becomes Cyrillic with «→ Russian», or Latvian with «→ Latvian»; the answer is saved as a new note next to the original.
  Off by default — the text is copied with a request for your AI assistant; with `notes.translate: deepl` only the text
  of that one note goes to the service. [docs/DASHBOARD.md](docs/DASHBOARD.md)
- Tests: `tests/test_notes.py` +1 case (fictional texts only).

## 0.62.0 — 30.11.2026 · notes on the desk: paste, draft a letter, tag, find
- **Notes** — `scripts/notes.py`, [docs/DASHBOARD.md](docs/DASHBOARD.md). A block «🗒 Notes» on the desk (section Mail and
  channels; 📌 shows it on Home): paste copied text (from a letter, a web page, text from a photo) and save with ⌘/Ctrl
  Enter; mark the source; draft letters with «To», copy or open in the mail program; #tags as filters; search through
  the notes and the archive; 📌 a note on top. Up to 5 000 characters a note, a longer paste becomes linked parts.
- **Stays fast and apart**: `data/notes/` only on this computer, never in the dashboard file, loaded only when the
  block is opened and only with the desk token; at most 500 in use; not opened for 90 days → archive by year (search
  finds it, one click brings it back). A handover move archive leaves the notes out.
- **Translate a draft**: off by default — the draft is copied with a request for your AI assistant. With
  `notes.translate: deepl` and a key in the system store (`FLOKTRON_DEEPL`) only the draft text goes to DeepL and the
  answer becomes a new draft.
- Tests: `tests/test_notes.py` (5), fictional companies only.

## 0.61.0 — 30.11.2026 · the dashboard in sections: Home and a few directions, you pin what you need
- **Sections** — `scripts/sections.py`, [docs/DASHBOARD.md](docs/DASHBOARD.md) («The desk»). On the desk the blocks are
  grouped into tabs: Home · Sites and people · Money and clients · Mail and channels · Market and news · System ·
  Everything. A tab shows how many items wait there. On a block: 📌 — show it on Home too (it stays in its section);
  ⋯ — hide it (a line at the bottom of the section brings it back) or move it to another section, or back.
  Nothing is switched off by default — only order and grouping. Mail and messengers are a section of their own:
  they are a means, not one department's.
- The choice is kept in `data/desk_layout.json` next to the order and pinned items (`wpins`, `hidden`, `sec`); only known
  sections and short block keys are accepted, anything else is dropped; a layout file from 0.56–0.60 is read as before.
  «↺ as it was» resets it all. The plain file `data/dashboard.html` is unchanged: no script, one page.
- Tests: `tests/test_desk.py` (+2), fictional companies only.

## 0.60.0 — 30.11.2026 · answers from a service: a quarantine; e-invoices (XML) without AI
- **Answers back go to a quarantine** — `scripts/connections.py`, [docs/CONNECTIONS.md](docs/CONNECTIONS.md). A program
  may send answers only with its own right (`grant CN-0001 invoices --answers`; invoices only). Its file
  (`data/connections/in/CN-0001/`, CSV or JSON, ≤ 2 MB, ≤ 5000 lines, only known columns) is checked line by line
  against **your** rows: an ID it never received → *foreign*; number, date or total different → *mismatch*, your row
  stays; supplier, registration number or a bank account not already known → **STOP**, cannot be accepted;
  `paid_on`, `booked`, `booking_ref`, `vat_note`, `note` → *proposal*. Nothing reaches your base without your ✅
  (`accept Q-…`); ⛔ (`reject`) drops it. `paid_on` accepted sets «Paid <date> · reported by …, confirmed by the
  manager» only on a row not already paid. The same file twice is read once (SHA-256); every answer, refusal, ✅ and ⛔
  is in the journal (direction `in`). The package now always carries the column `id` and remembers which invoices
  left.
- **E-invoices (XML)** — `scripts/einvoice.py`, [docs/INVOICES.md](docs/INVOICES.md). EN 16931 UBL 2.1
  (Invoice, CreditNote) and CII are read without AI into `extraction.json`, then `invoices.py` checks them as usual (a new
  account → STOP, an unknown supplier → on hold). A DOCTYPE / ENTITY is refused, 2 MB at most, only known fields as
  short text. In Latvia structured B2B e-invoices become mandatory from 01.01.2028.
- **Dashboard**: «Needs attention» and the card «🔌 Connections» show how many answer lines wait and how many are STOP.
- Tests: `tests/test_connections.py` (+9), `tests/test_einvoice.py` (12), fictional companies only.

## 0.59.0 — 30.11.2026 · connections: an outside accounting program sees only what you give it
- **Connections** — `scripts/connections.py`, [docs/CONNECTIONS.md](docs/CONNECTIONS.md). An outside accounting
  program, an invoice-reading service or an assistant's connector gets data only if it is on the white list
  (`data/connections/connections.json`) and only what the manager granted: area (`invoices`, `statements`,
  `payees`), fields, months — read only, **nothing by default**. A safe channel protects the way, not what the
  program may see or what it sends back; these rules hold whatever the channel.
- **A package, not an open door.** `export CN-0001` (dry run; `--apply` writes) makes a folder with CSV files, the
  ticked PDFs and `manifest.json` with the SHA-256 of every file. Invoices «On hold», «not ordered» and test rows never
  leave (the same rows the accountant's page hides); bank accounts of suppliers only if `iban` is ticked; statement
  lines only of your own account. Text never becomes a spreadsheet formula.
- **A term** — 90 days by default, `renew` to go on; `off` takes every right back and lists everything the program
  has ever received, for the letter asking it to delete the data.
- **A journal with a chain of fingerprints** — `data/connections/journal.jsonl`: every right given or taken back,
  every package (rows, SHA-256), every refusal. `verify` finds a line removed or changed afterwards; the dashboard
  shows it. `journal --out` gives the lines for a period to a tax office, an auditor or an investor.
- **8 questions before a connection** (register, where the data is kept, a data processing agreement, two-factor
  sign-in, limits on their side, incidents, deletion, an independent check) kept with the connection; warnings for data
  outside the EU, no agreement, a country on the EU restrictive-measures watch list. Informed choice, not a ban.
- **Dashboard** card «🔌 Connections» (name, term, areas — never data or keys); «Needs attention» when a term ends in
  ≤ 14 days, has ended with rights still given, or the journal changed.
- Not yet: reading answers back with a quarantine, e-invoices XML (0.60); fetching over the network — not before a
  legal review.
- Tests: `tests/test_connections.py` (11, fictional companies).

## 0.58.0 — 30.11.2026 · invoices you did not expect wait for you
- **The supplier white list.** `data/invoices/payees.json` now also says who is trusted: suppliers you paid by bank
  transfer 2+ times (read from your statements; card purchases do not count), suppliers whose invoice is found paid,
  and those the manager confirmed. An invoice from anyone else is **On hold · new supplier — expected?**: no task to
  pay, not in «Pass N documents to accounting», not on the accountant's page. The manager answers ✅ expected /
  ⛔ not ordered on the desk / dashboard (or `invoices.py --expected / --not-ordered <ID>`, `--trust <reg. no. or name>`).
  Documents paid by the company card are never held. `invoices: {whitelist: false}` switches it off.
  **Strict:** trusted only by the registration number or an account already paid to / confirmed — never by name. A
  look-alike name (other reg. no., beginning of a name, same first word) stays on hold with «⚠ looks like … — check»;
  a known account on a document with another reg. no. stays on hold too.
  [docs/INVOICES.md](docs/INVOICES.md#the-supplier-white-list-058)
- **The accountant's page** `/m/invoices`: a person with `accountant: true` sees only the invoices the manager let
  through, with the document — no mail, no team chat. Read-only; a document is found by its row ID, never by a path.
- **Invoices from mail nobody has read yet** are listed on the dashboard card «waiting to be read».
- **mail_watch:** an invoice is recognised from the text too («Pielikumā nosūtu rēķinu», «attached … invoice») when a
  PDF is attached — also with a typo in the subject; «lūdzu, nosūtiet / atsūtiet / atbildiet …» is a reply awaited.
- Tests: `tests/test_invoice_whitelist.py` (14, fictional companies, 6 of them on look-alike suppliers), +1 in `tests/test_mail_watch.py`.

## 0.57.0 — 30.11.2026 · a new person in 10–15 minutes, opened and seen, a call in Telegram
- **Voice reports from the whole team, no restart** — `telegram.voice.accept_team: true`: everyone in the team, also
  people who joined with an invite link, may send voice reports; the bot follows the team while it runs. Off by default.
- **`/restart` for the manager** — only `manager_chat_ids`, only with `telegram.restart_ok: true` (the bot runs as a
  background service that starts it again). Voice notes in the queue are finished first, the command is not taken
  twice, back in about 30 s with the settings read again. Off by default.
- **Opened and seen** — a task from the team chat shows «⏳ not opened → 👁 opened 10:20 → ✅ done»; under a message in a
  work conversation «👁 seen: …» / «👁 seen by all»; private conversations show nothing. A task not opened within 2 h of
  working time is one line on the dashboard. New table `opened` (task key, person, time — no text, 90 days),
  [docs/DATA_AND_LOGS.md](docs/DATA_AND_LOGS.md).
- **Call in Telegram, by the person's own choice** — off for everyone; switched on in «🔔 Notifications». One line from
  the bot without text, names or links; at most once in 90 s; quiet hours apply. [docs/TEAM_CHAT.md](docs/TEAM_CHAT.md).
- Tests: `tests/test_voice_team_restart.py`, `tests/test_chat_seen_call.py` (fictional people).

## 0.56.0 — 30.11.2026 · the desk: act on the dashboard
The dashboard file stays what it was — read-only, no script, sends nothing. New: `scripts/desk.py`, a tiny server only
on the office computer (http://127.0.0.1:8765), shows the same page you can act on.
[docs/DASHBOARD.md](docs/DASHBOARD.md#the-desk--act-on-the-dashboard)
- **✅ done / ⛔ not needed** on open tasks and on mail that waits for you. The item leaves at once, «undo» stays next to
  it. The press is the same line in `data/task_actions.jsonl` as a Telegram button (by «desk»); `tasks_tidy.py` closes
  the task on the next run (Done / Cancelled), `mail_watch.py` closes the letter. Rebuilding the page hides pressed items.
- **Your own order of the blocks** — drag a block by its title — and **📌 pinned items** in a block on top, «↺ as it
  was» puts it back. Kept in `data/desk_layout.json`. A block let go outside the window never stays stuck.
- **A supply chain signal opens** (also in the plain file, no script): the whole text, the sources, «open the news»,
  «more news on this, 7 days», the same object over the 14 days before, and «All measures» with the change for a day
  and 5 days. Google News RSS and the Yahoo chart API turn into pages a person can open.
- **The FLOKTRON mark** for the tab and for «Add to Dock» (Safari) / «Install app» (Chrome, Edge) — the desk in the Dock
  with its own icon. The desktop icon opens the desk when it runs, else the file as before.
- **Protection**: 127.0.0.1 only; Host 127.0.0.1 / localhost only (no DNS rebinding); a press needs the token that is
  inside the page (`data/.desk_token`, owner-only); a foreign Origin is refused; only kinds task and mail; our own script
  only (`script-src 'self'`). `python3 scripts/desk.py --install` starts it with the computer (macOS / Windows / Linux).

## 0.55.2 — 30.11.2026 · a company of 50 people
A load test of a fictional company — 50 workers in three crews plus five managers — found where the person page and
the team chat gave way, and one hole: a worker could «press» the manager's decision. All fixed; the test ships with
FLOKTRON — [docs/LOAD_TEST.md](docs/LOAD_TEST.md), `python3 scripts/load_test.py`.
- **A press only on your own task.** The page took a press for any key, and the leads / gateways / mail sheets did not
  look at who pressed; lead numbers go in order (P-0001…). Now the page takes only a task from the person's own feed,
  and these sheets take only the manager's Telegram or a person who gets these tasks.
- **A crew on one site Wi-Fi is not one address.** The guard counted requests per address: 50 phones behind one
  Wi-Fi got 89 % refused, every «Start» refused. Now a request with a valid page key counts for that person
  (`per_person_min` 240); the address limit stays for requests without one.
- **The total grows with the team** — at least 40 a minute per person (`all_per_person`); with the chat open on
  55 phones, 21 % of requests from outside were refused before. A burst waits up to 3 s for a free slot (`wait_s`).
- **The «stream of requests» message says how many came with your own people's links** — so the manager does not
  close the page for the whole team because of a busy morning.
- **A year of presses is no longer read on every refresh.** The journal and the feed are read once, then only the new
  lines: with 180 000 presses the chat answered in 12 s and a message took up to 27 s; now 23 ms.
- **50 people tapping «Start» in the same second** — 14 connections were reset (the server kept 5 waiting); now 128.
  A connection that sends nothing is closed after 30 s.
- **Limits per receiver**: urgent messages 15 a day to one person (`urgent.to_day`), open questions 40
  (`questions.to_day`); one conversation 60 messages a minute (`conv_per_min`); a Telegram line to the manager once a
  minute at most, the next one says how many were held back.
- **Files**: 300 MB a person a day (`day_mb`); nothing is taken when the disk would keep less than 5 GB
  (`min_free_gb`) — a full disk stops mail and backups too.
- **Voice notes in their own queue** (`--loop`): the bot answers buttons and «Start» while it transcribes.
- SECURITY.md «Already checked» — what the load test covers, so reviewers look beyond it.
- New tests `tests/test_load.py` (9); 464 in all.
## 0.55.1 — 29.11.2026 · how to report a vulnerability
A free vulnerability disclosure programme, written out in [SECURITY.md «Report a vulnerability»](SECURITY.md#report-a-vulnerability).
No code changes.
- **Private first:** the GitHub «Report a vulnerability» button, or support@floktron.com with the subject "FLOKTRON security";
  the issue form now points there too.
- **What you may test:** the code on your own computer with test data, the setup texts, the website only by looking.
  Out of scope: other people's installations, social engineering, denial of service, load and mass scanning.
- **What we do:** receipt confirmed within 5 working days, first assessment within 14 days, fix aimed within 90 days,
  public advisory with credit together with the fix. These are aims of a small team, not a guarantee.
- **Thanks instead of money:** a list of people who reported a confirmed vulnerability, with their permission.
- Honest line: the programme does not replace an independent audit — there has been none yet.
- New automatic test `tests/test_disclosure.py` (5) keeps the section complete; 455 in all.
## 0.55.0 — 29.11.2026 · a check before any password
Passwords, app passwords and the bot token are typed during setup. The security checkup came at the end — after them.
If a program already watched the keyboard or the screen, it got the keys before any check could see it. Now the setup
starts with a short read-only check, before the first key — [SECURITY_CHECKUP «Step 0»](docs/SECURITY_CHECKUP.md).
- **`security_check.py --before-keys`** (wizard step 0.7, never skipped) — new section «0. Before any password»:
  who may watch keys, the screen or other apps (macOS Input Monitoring, Screen Recording, Accessibility), remote-access
  programs running or installed, programs that start by themselves without a developer signature (macOS `codesign`,
  Windows start-up apps and scheduled tasks), management by an organisation, browser extensions, new programs and
  scripts in Downloads / Desktop / Documents, threats the built-in antivirus found (Windows).
- **One line on top: STOP / not yet / continue.** STOP → no password is typed on this computer (exit code 2 for assistants).
- **Fingerprints, never uploads** — a suspicious file is shown as its SHA-256 for the person to look up by hand in a public
  database of known malicious files. Files are not sent anywhere; the check uses no network and starts no scan.
- Honest wording: it finds the known and the clearly suspicious; no check proves a computer is clean.
- **A start-up entry that runs a script is shown as a script** — `python3 run.py` carries Apple's signature for python,
  not for the script; such entries now name the script and its fingerprint (FLOKTRON's own are counted apart).
- First run on a real Mac fixed three things: macOS's own search-suggestion service `parsecd` was taken for a
  remote-access program (system folders are now skipped, whole names only); a Time Machine copy running right now no
  longer reads as «last copy 28 days ago»; the start-up list is grouped by maker instead of 30 single names.
- The full checkup at the end runs section 0 too. New automatic tests: 15 (read only, no network, PowerShell `Get-` only,
  parsers, scripts behind interpreters, verdict, STOP) — TEST · FICTIONAL; 450 in all.
- Overview PDF 1.39 (floktron.com, 10 languages): new page 23 «Partners and the company profile» (0.51) and «A check
  before any password» (0.55); version and tests are 0.55.0, 450. `llms.txt` lists docs/SECURITY_CHECKUP.md.
## 0.54.0 — 29.11.2026 · backups that survive ransomware
Your data stays on your computer, so the copies are yours as well. Ransomware damages everything the computer can write at
that moment: the disk, the synced cloud folder, a plugged-in disk. This release makes the copies right and checks them,
and keeps them from being replaced by damaged ones — [RANSOMWARE](docs/RANSOMWARE.md).
- **Old copies are not removed when the data looks damaged** — before the weekly backup removes old archives, it checks
  that tables and documents still open, JSON is JSON and text is text. Clearly more failing files than last time → nothing
  old is removed, the new archive is named `…_suspect_…`, one message to the manager. Before 0.54 the last 4 were kept
  without a check: four weeks of damaged data could replace every good copy.
- **Longer history** — 4 weekly + the newest of each of the last 3 months + of the last quarter (`keep_monthly`,
  `keep_quarterly`).
- **A disk that is not always connected** — a USB disk named `FLOKTRON-BACKUP`: copied, compared, opened and checked,
  ejected, «unplug it now»; a reminder when it was not seen for 7 days.
- **Copies are opened** — every backup opens the new archive and the oldest one kept; a new archive that does not open
  never pushes out an old one.
- **Security checkup** (Mac): age of the last Time Machine copy, and a warning when its disk stays plugged in.
- New automatic tests: backup guard (11), Time Machine advice (1) — TEST · FICTIONAL.
## 0.53.0 — 29.11.2026 · reliability and a swapped bank account
A second outside review looked at the whole system: one computer, files, updates, the move archive. Five points were
real; they are fixed here. [CODE_REVIEW](docs/CODE_REVIEW.md).
- **A known supplier with a NEW bank account** ([INVOICES](docs/INVOICES.md)) — the classic swapped invoice. The
  assistant copies the account from the document (`iban`); FLOKTRON compares it with the accounts this supplier was
  paid to before. A new one → the task to pay starts with «⚠ STOP — check the account first», and one more task asks to
  confirm it by a phone number you already have. Never accepted by itself: `invoices.py --iban-ok <reg. no.> <IBAN>`.
  An account that fails the IBAN check digits is flagged too.
- **A power cut never leaves an empty file** — every state file is flushed to the disk before it is swapped in
  (`scripts/durable.py`; a test makes sure no script swaps a file without it).
- **«FLOKTRON did not work»** — one message to the manager when it works again after silent working time
  (`schedule.watch`, default Mon–Fri 07:00–19:00, after 90 minutes; [INSTALL](docs/INSTALL.md)).
- **A checked update** — `update_check.py --verify` after `git pull`: this folder must be the release commit and GitHub
  must have verified its signature. Packages from `requirements-lock.txt` with `--require-hashes` (SHA-256 of every file).
- **The move archive** — the password goes through scrypt with a random salt before it locks the zip; the zip format's own
  key step (PBKDF2-SHA1, 1000 rounds) was weak against guessing. Older archives still open ([MOVE](docs/MOVE.md)).
- **Advice for a stricter setup:** a separate user account for FLOKTRON; cameras in their own network ([SECURITY_CHECKUP](docs/SECURITY_CHECKUP.md)).
- **Quantum computers — a plan, not a promise:** what is already strong (files, archives, hash log) and what follows the
  new standards when the tools are ready (private conversations, release signature) — [ROADMAP](docs/ROADMAP.md).
- New automatic tests: invoices (3), durable files (2), the watch (1), a checked update (2), the archive key (1) — TEST · FICTIONAL.
## 0.52.1 — 29.11.2026 · partners and the outside door: tighter after an outside review of 0.52.0
An outside review of 0.52.0 named what to check in the partners and the outside door. It was checked in the code: no
way was found to read another company's data or to open the pages without a key, and the investor link and the
partner key do not work for each other. Six places were made tighter. [CODE_REVIEW](docs/CODE_REVIEW.md).
- **A partner's card is its own words:** the «open-data» facts on a linked company's card are what that company sends
  about itself. They are now marked «as the partner states it — not checked by us», with the «check it yourself» links;
  a name that differs from the open-data name is flagged; the summary 1–10 is never shown for a partner's own claims.
- **A tunnel pointed by mistake at the main port** still counts as from outside: any proxy header (`X-Forwarded-For`,
  `X-Forwarded-Proto`, `X-Forwarded-Host`, `Forwarded`) now switches on the guard and sign-in protection, not only Cloudflare's.
- **The outside door behind a TCP pass-through** (`channels.web.tls_tunnel_forwarded: false`): the address a phone writes
  in its own header is ignored, so changing it does not get round the wrong-key limit.
- **The partner closed the link but its «bye» was lost:** our next refresh sees «closed» and closes the link both ways.
- **Network rules:** an IPv6 address that carries an inner IPv4 address (NAT64, 6to4, mapped) is refused too; a
  partner's whole answer has 30 seconds, however slowly it is sent; the partner's key must be plain letters and digits.
- **Honest limits:** a partner's card passes the tunnel of each company, as the task page does (DATA_AND_LOGS, PARTNERS).
- 8 new automatic tests (`tests/test_partners.py`, `tests/test_tls_tunnel_door.py`, TEST · FICTIONAL).
## 0.52.0 — 29.11.2026 · optional (beta): HTTPS that ends on the company's own computer
Through a tunnel where HTTPS ends at its operator, the operator can technically see what passes through the page.
Now a company can let HTTPS end on its own computer instead; the operator then passes only encrypted traffic. Off by
default, nothing changes for anyone who does not turn it on. [CHANNELS](docs/CHANNELS.md).
- **A second door** — `channels.web.tls_tunnel_port` (e.g. 8766), only on `127.0.0.1`, for a tunnel that ends HTTPS on
  this computer (the guide uses Tailscale Funnel: Windows, macOS, Linux, no own domain or router settings needed).
- **Everything on that door counts as from outside:** only `/m…`, `/a`, `/p/…`; always the guard and sign-in protection;
  `/m/local` and the rest — 404; headers a phone sends to look «local» are dropped.
- **Honest limits, rewritten:** where HTTPS ends at the tunnel operator, private conversations are protected from reading
  on the way, but the page code also comes through the tunnel — README, TEAM_CHAT, DATA_AND_LOGS, SECURITY.
- The page no longer names its Python version in the `Server` header.
- Tested live: a Mac, an iPhone on mobile internet, Face ID, through Tailscale Funnel
  (certificate on the company's computer, TLS 1.3). Tailscale's free plan is for non-commercial use only — a company needs a paid plan.
- 6 new automatic tests (`tests/test_tls_tunnel_door.py`, TEST · FICTIONAL).
## 0.51.0 — 29.11.2026 · partners and the company profile: linked companies, a link for an investor
Companies that work together link their own FLOKTRONs directly. There is no central server and no common register.
Each manager decides with ticks what the other side sees. [PARTNERS](docs/PARTNERS.md).
- **Linked companies** (`scripts/partners.py`, `partners`, off by default):
  - an invitation code works once and is valid for 24 hours;
  - the partner's FLOKTRON brings the code back over HTTPS, and each side gets its own key;
  - each side sees the other's profile card with only the ticked fields;
  - either side closes the access, and the key stops working at once.
- **A link for an investor** — a page with the ticked fields that closes by itself after 7–90 days or earlier by
  hand. The manager sees how many times it was opened.
- **Open-data facts** — only from official open data: for Latvia, the Register of Enterprises on data.gov.lv (CC0),
  with status, legal form and registration date. The date of the data is always shown.
- **Check it yourself** — company portals appear only as a link; their data is never read or shown.
- **The summary 1–10** is in the code but off (`partners.score: false`) until the legal check.
- **Safety and pages:**
  - the network rules: HTTPS only, never to an inner address, no redirects, at most 20 KB;
  - keys are stored only as SHA-256;
  - the manager's page `/m/partners` opens from outside only with sign-in protection;
  - the dashboard block «Partners and profile».
- 14 new automatic tests on two fictional companies, each with its own server.
## 0.50.0 — 29.11.2026 · team chat: strict mode of a private conversation
A web page cannot forbid a screenshot, so a private conversation gets the next best: a screenshot gives
little, shows whose it is, and people know the rules. [TEAM_CHAT](docs/TEAM_CHAT.md).
- **Strict mode** — a switch in the settings of a private conversation, off by default. Either of the two turns it
  on or off; the conversation keeps a line saying who did.
- **Blurred until held** — the text is blurred and readable only while a finger (or the mouse button) is held on
  the conversation; released — blurred again. Text cannot be selected in this mode.
- **The viewer's signature** — the viewer's own name with the date and time lies over the conversation as a pale
  repeated line and stays on any screenshot. It is drawn on the device and sent nowhere.
- **On a computer** — the screenshot keys (Print Screen, Cmd/Win + Shift) close the conversation with the curtain.
- **Honest limits** — it does not prevent a screenshot; on a Mac a whole-screen shot can be faster than the
  curtain. Only one flag is stored on the company's computer ([DATA_AND_LOGS](docs/DATA_AND_LOGS.md)).
- 1 new automatic test on a fictional company; 397 in all.
## 0.49.0 — 29.11.2026 · sites: the archive of a site's conversation and the passport of the site
A building site is talked about for months, and an ordinary work chat forgets it in 30 days. Now a crew conversation
can belong to a site and live as long as the site needs it; what must outlive it goes to the passport of the site.
[SITES](docs/SITES.md), [TEAM_CHAT](docs/TEAM_CHAT.md).
- **Sites** (`scripts/sites.py`, `channels.sites`, off by default) — the manager or a head of department adds a site
  and chooses the crew conversation. Three stages: building; handed over · warranty and service; finally closed. The
  conversation is kept during the first two and 12 more months after the final acceptance act, then deleted as a
  whole with a line in the deletion journal. The manager is told 30 days before the warranty ends and 30 days before
  the deletion.
- **The passport of the site** — «📌 An important spot»: the kind of work, what was done, a tape-measure reference,
  the phone's point with its accuracy, photos or a pdf (hidden fields are cut out of photos). A crew leader and
  above write; a worker proposes and the crew leader confirms. «📌 To the passport» takes a message with its photos
  straight from the archive. An entry shows the role and the crew, not the name (`names: true` shows it).
- **The archive** by month, a search over the conversation and the passport, and «🖨 Passport for printing» — one
  page for the customer. The dashboard gets a block «Sites»: names, stages and counters, never the text of an entry.
- **The accountant in the team chat** — a person with `accountant: true` is labelled «Accountant» and is not in the
  «Whole team» conversation unless `team_chat: true`; private and task conversations work as before.
- **A link while the entrance is closed** — opening a link to a section of the page while sign-in protection asks
  for Face ID / fingerprint / code now leads to the sign-in screen instead of a bare «locked»; files and the page's
  own requests still get 403.
- 13 new automatic tests on a fictional company (`tests/test_sites.py`); 396 in all.
- `docs/FLOKTRON_overview.pdf` = overview 1.38 (25 pages): page 22 «Channels» — a twelfth card «Sites»; the open
  version and tests are 0.49.0, 396.
## 0.48.1 — 29.11.2026 · team chat: a private conversation hides in the background and is honest about screenshots
A web page cannot prevent a screenshot; a private conversation does two things instead. [TEAM_CHAT](docs/TEAM_CHAT.md).
- **The curtain.** When the page of a private conversation goes to the background or loses focus, the messages are
  hidden and a lock is shown instead — the text is not what the phone shows in its list of open apps. Coming back (or
  a tap on the lock) opens it again; from outside the sign-in protection still asks after 10 minutes, as before.
- **One honest line** in every private conversation: «The phone does not prevent screenshots. Do not write passwords,
  amounts or bank details here.» English, Latvian, Russian.
- Work conversations are unchanged. The curtain runs only on the device: nothing new is sent to the company's
  computer, nothing is logged. Limits, said plainly: it does not stop a screenshot or a photo of an open conversation.
- Tests: 384 (one new: the curtain and the line are in a private conversation and absent from a work one; the
  curtain's code talks to no one).

## 0.48.0 — 29.11.2026 · team chat: notifications, «needs an answer», voice messages
The team chat got what a working day asks for first: to notice a message when the app is closed, to not be rung by
every conversation, to get an answer to a question, and to say a thing instead of typing it.
[TEAM_CHAT](docs/TEAM_CHAT.md), [DATA_AND_LOGS](docs/DATA_AND_LOGS.md).
- **A counter** — new messages, urgent messages and questions waiting for you are one number in the page title and on
  the app icon (a phone's home screen, a computer's dock or taskbar).
- **Each person's own settings**, «🔔 Notifications» at the top of the chat: «quiet» for an hour, until the end of the
  day or until turned off; quiet hours every day; which conversations notify; for people in charge — whose messages
  notify in work conversations (a head of department is no longer rung by every line between workers and their crew
  leader). 🔴 Urgent comes through all of it.
- **❓ Needs an answer** — mark your message in a work conversation as a question. It goes to the first person above
  you who sees the conversation: one line in their channel (never the text), a push, an amber banner. They reply,
  press «Solved» or «Pass up ↑». No answer in 30 minutes of working time → it goes up one level by itself, up to the
  manager; the clock stands still in the evening and on a day off (`channels.chat.questions`).
- **Notifications on the device** — a system notification and the number on the icon when the app is closed. Each
  person turns it on themselves, on their own device, and can send a test. The signal is sealed for the device and
  carries a kind, a number and one fixed line — never a name, never message text. It passes through the delivery
  service of the device's own browser (there is no other way to wake a closed app); only those services are accepted
  as an address. New `scripts/web_push.py`: the sender's signature and the sealing are written with the standard
  library only and checked against published test vectors — no new package. `channels.chat.device_push: false` turns
  it off for the whole company. A person with device notifications gets them instead of the ntfy push, not both.
- **🎤 Voice messages** — while the message field is empty the send button is a microphone: press, speak (up to
  2 minutes), press again; a player appears in the conversation. No speech recognition and no outside service: the
  recording goes from the page to the company's computer and lives as long as a text message. In a private
  conversation it is encrypted on the phone like any private file. An urgent message or a question can now be a
  photo or a voice message, not only text.
- The manager's dashboard counts open urgent messages and questions in «Needs attention» — numbers only.
- Three new tables (`prefs`, `question`, `push`) — every one is in the statement [DATA_AND_LOGS](docs/DATA_AND_LOGS.md)
  with its test; [TRANSPARENCY](docs/TRANSPARENCY.md) names the new outside address. Nothing about a question, a
  setting or a signal is written to the log.
- Texts in EN / LV / RU. 11 new tests (fictional company); 383 tests. Checked in a browser: recording and playing a
  voice message (a work and a private conversation), a question and «Solved», the settings page, the notification.
- Run numbers recounted: 983 runs 08.11–29.11.2026, 28 failed (2.8 %).
- `docs/FLOKTRON_overview.pdf` = overview 1.37 (25 pages): page 22 «Channels» — the card «Team chat» names voice
  messages, «needs an answer» and notifications; open version/tests 0.48.0, 383.

## 0.47.0 — 29.11.2026 · work time that survives a sleeping computer and a lost connection
An outside review of work time and site cameras was checked against the code line by line. Two of its remarks were
already covered (the evening «Still at work?» question exists since 0.36; one optional location point at «Start»),
and it led to real gaps, some of which the review itself did not name. All fixed here.
- **The time of the tap, not the time of arrival.** A work-time mark used to get the time when this computer
  processed it. With the computer off until 09:30, a «Start» tapped at 07:45 was written as 09:30. Now the day keeps
  the time of the tap — the time of the Telegram message, the phone's clock on the page — and the log keeps both
  (`late` minutes, `got`). The person reads «Tapped at 07:45 — it reached the computer 104 min later», the manager
  sees the mark under «to check». Not believed: a time in the future, a time before the person's previous mark, a
  mark older than 26 hours (`worktime.tap_time`).
- **No connection on the page**: a ▶ Start / ⏸ Pause / ⏹ End tapped without a connection stays on the phone with its
  time and goes by itself when the connection is back («…kept on this phone…», then «Sent ✓»). Works while the page
  is open; a page never loaded still cannot open without a connection — said so in [CHANNELS](docs/CHANNELS.md).
- **«Still at work?» on the page**: who marks time on their own page gets the evening question there and as a push;
  before, it went to Telegram only and such a person got nothing (`worktime.remind_page`).
- **Catch-up on Windows and Linux**: a job whose time passed while the computer was off or asleep (morning messages,
  the reply deadline, news…) runs once when it is back, if not more than 4 hours late (`schedule.catch_up_hours`,
  0 = never) — checked at every `collect`; never twice, never in the afternoon. macOS did this by itself already.
  New `scripts/catchup.py`; the log says `catch-up: morning (planned 07:40 — the computer was off or asleep)`.
- **A computer that does not sleep** — a new part of [INSTALL](docs/INSTALL.md): what happens to each thing when the
  computer was off, the sleep settings for macOS, Windows and Linux, which computer to choose.
- **Cameras: `cameras.py check`** tries every camera once and says in plain words what is wrong (password, no
  answer, not a picture at this address, ffmpeg missing); the password is never shown. [CAMERAS](docs/CAMERAS.md):
  a new part «A camera on another site», and plain words on ONVIF — it means the snapshot address such cameras give;
  FLOKTRON does not search the network for cameras.
- [WORKTIME](docs/WORKTIME.md): «What it is — and what it is not»: a quick picture of the shift, not an access
  control system and not proof for a dispute.
- Texts in EN / LV / RU. 11 new tests (fictional company); 372 tests. No new packages.
- Run numbers recounted: 959 runs 08.11–29.11.2026, 28 failed (2.9 %).
- `docs/FLOKTRON_overview.pdf` = overview 1.36 (25 pages): page 19 «Work time» — a row «new in 0.47» (the time of the
  tap, no connection, the evening question on the page) and the line «a quick picture of the shift, not an access
  control system»; page 20 «Cameras» — RTSP or HTTP, for ONVIF cameras their snapshot address; open version/tests
  0.47.0, 372.

## 0.46.0 — 29.11.2026 · team chat: urgent messages
Checked on an iPhone and on the office computer.
- **🔴 Urgent** — a red button next to the message field: an urgent message for one person, in a crew conversation,
  the whole team or a private conversation (`urgent()`, POST `/m/chat/urgent`). Only up and down one's own chain and to
  or from the manager; no more than 3 a day from one person (`per_day`).
- **«Seen»**: the person gets a push «🔴 Urgent — open the team chat» (no name, no text, high priority), a red banner
  on the tasks page and in the chat, a red frame and a «Seen» button; the sender sees «waiting», then «✓ seen 12:03»
  (`urgent_seen()`, POST `/m/chat/seen`).
- **If nobody presses**: after 5 minutes (`ping_min`) one reminder in the person's channel and a second push; after 5
  more (`up_min`) the person above them in `reports_to` gets one line «… has not seen an urgent message from …», then
  the next one up — three people at most, never the sender (`tick()`, a background thread of the page, every 30 s).
  The message text is never passed up. A phone call is not part of this release.
- In a private conversation the text stays end-to-end encrypted; only the «urgent» mark is known to the computer.
- No log line about an urgent message, a «Seen» or a reminder. One new table, `urgent` (which message, who, to whom,
  when, seen or not, passed to whom — never the text), deleted together with its message — added to the statement
  [DATA_AND_LOGS](docs/DATA_AND_LOGS.md) (nine tables). `channels.chat.urgent: {enabled: false}` removes the button.
- Clearer words when a private message cannot be sealed because the other person has never opened the team chat; the
  top of every conversation shows whose page it is («You — Jānis · Crew leader»).
- **Fixed — a link with other text glued to the key**: a link to one's page pasted together with a note (non-Latin
  characters right after the key) made the request fail, 502 through the tunnel. The page now takes the key itself.
- Texts in EN / LV / RU. 7 new tests in `tests/test_team_chat.py` (fictional company); 361 tests. No new packages.
- Run numbers recounted: 957 runs 08.11–29.11.2026, 28 failed (2.9 %).
- `docs/FLOKTRON_overview.pdf` = overview 1.35 (25 pages): page 22 «Channels» — the card «Team chat» names urgent
  messages, the chat phone picture shows one; open version/tests 0.46.0, 361.

## 0.45.0 — 28.11.2026 · team chat: reactions and emoji
Checked on an iPhone and on the office computer.
- **Reactions under a message**: six of them (👍 ✅ ❤️ 😂 🙏 ❗), one tap, a counter next to the emoji and who put it;
  one reaction per person per message, the same one again takes it off (`react()`, `reactions()`, POST `/m/chat/react`).
- **An emoji panel next to the message field** (🙂): 32 emoji for the office computer, where there is no emoji
  keyboard; a tap puts the emoji at the cursor. On the phone the keyboard's own emoji work as before.
- **System emoji only**: the reactions and the panel are plain characters of the phone or computer. No pictures, fonts
  or libraries are loaded, the page policy stays `default-src 'none'`.
- **In a private conversation a reaction is sealed like a message**: the company's computer keeps an envelope and does
  not know which emoji it is; plain reactions into a private conversation are refused.
- A reaction sends no push and writes no log line; it is deleted together with its message (by hand or at the time
  limit). One new table, `react` — added to the statement [DATA_AND_LOGS](docs/DATA_AND_LOGS.md) (eight tables).
- Texts in EN / LV / RU. 4 new tests in `tests/test_team_chat.py` (fictional company); 354 tests. No new packages.
- Run numbers recounted: 938 runs 08.11–28.11.2026, 28 failed (3.0 %).
- `docs/FLOKTRON_overview.pdf` = overview 1.34 (25 pages): page 22 «Channels» — the card «Team chat» names reactions and
  emoji, the chat phone picture shows them.

## 0.44.0 — 28.11.2026 · team chat on the page, and a statement about data you can check
Checked on an iPhone with Face ID and on the office computer.
- **Team chat** (`scripts/team_chat.py`, off by default — `channels.chat.enabled`, people with `chat: true`): the whole
  team, one conversation per crew or department, private (two people), and about a task («💬 Write about this task» on
  a task card). Text, replies, photos (jpg, png) and pdf — the type is read from the content, location and other hidden
  fields are cut out of photos — forwarding, «delete for everyone», and «make it a task»: the person gets ✅ / ⛔ in
  their channel, the message shows the status.
- **Roles and the chain** (`role: boss | head | lead | worker`, `team`, `reports_to`): each person sees their own
  conversations; a crew's conversation — its people, everyone above them, the manager. The manager does not see other
  people's private conversations — only that one is going on.
- **Private = end-to-end encrypted only**: keys are made on each device (ECDH P-256, the browser's own cryptography),
  the computer keeps sealed envelopes (AES-GCM 256) and refuses plain text into a private conversation. The two people
  choose 1 / 7 / 30 days.
- **Nothing is logged about a message**; no request log, no analytics, no outside scripts (`default-src 'none'`); push
  says only «New message». Time limits: work messages 30 days, with files 90, private 7; a deletion journal without
  text for 365 days (`log_days`). All of it is a statement tied to code and tests: [DATA_AND_LOGS](docs/DATA_AND_LOGS.md).
- **Safe by default — changes an existing setup:** from outside the page now opens only with sign-in protection (Face
  ID, a fingerprint or the phone code), for everyone. **If your team opens the page through a tunnel:** after the
  update each person who had not turned protection on sees «Turn on sign-in protection» instead of their tasks, turns
  it on once (the manager allows the device in Telegram), and the page works as before. Nothing changes in the office
  network, on the computer itself, or for Telegram and e-mail. `channels.web.passkey.required: false` returns «each
  person decides» for the tasks page; the team chat opens from outside only with protection in any case.
- **The manager on the office computer**: a «💬 Team chat» block on the dashboard (titles and counters, never the
  text) and `http://localhost:<port>/m/local` — the manager's page without a link, only from this very computer.
- FLOKTRON is software a company runs for its own internal work: the authors provide no communication service and
  nothing passes through them (README, [TEAM_CHAT](docs/TEAM_CHAT.md)).
- Texts in EN / LV / RU. New tests `tests/test_team_chat.py` (29, fictional company); 350 tests. No new packages.
- Run numbers recounted: 937 runs 08.11–28.11.2026, 28 failed (3.0 %).
- `docs/FLOKTRON_overview.pdf` = overview 1.33 (25 pages): page 22 «Channels» now has the card «Team chat» and a third
  phone picture; the card «Protection from outside» says sign-in from outside is required.

## 0.43.0 — 28.11.2026 · the page from outside: a guard, and sign-in by Face ID
Checked on an iPhone (Face ID), a Samsung with Chrome and an older Android without Face ID (the phone code).
- **The guard** (`scripts/page_guard.py`, on by default, only for requests through the tunnel — this computer and the
  office network are never limited): requests a minute per address (240) and in total (900), 12 at the same time; an
  address that tries 10 wrong keys in 10 minutes waits an hour; a stream of refused requests → «⚠️ close the page?» in
  Telegram. The audio summary is now sent from disk in 256 KB pieces, never the whole file in memory.
- **«Opened from a new device»**: a new «country · device» on a person's page (Cloudflare's country + phone/browser
  type; no IP stored) → Telegram to the manager with «🔒 Not me — close» (a new link for that person, the old one stops,
  the page is closed from outside) or «✅ It's me». A pinned message «🛡 page protection buttons»: «🔒 Sign out
  everywhere» (new links for everyone, sent to Telegram), «⛔ Close the page», and «🔓 Open again» in the reply — no
  computer needed. A link lives 90 days (only for people who open the page from outside): 7 days before — «🔄 New link»,
  then it changes by itself; the push address stays.
- **Sign-in by Face ID, fingerprint or phone code** (`scripts/passkey.py`, a passkey / WebAuthn, each person turns it
  on on the page; the manager allows it in Telegram, so a stranger with a leaked link cannot add their own face). From
  outside the page then first shows only «Open»; after the check — no questions while in use, the phone put away for
  10 minutes → it asks again (`channels.web.passkey.idle_min`), never longer than 12 h. «➕ Add this device» for a second
  phone; Telegram «🔐 Close sign-ins now» and «🔓 Turn off protection». The face or finger stays in the phone; only a
  public P-256 key is kept, the signature is checked in plain Python — no new packages. Before the check: no tasks, no
  presses, no audio.
- Presses for the guard count only from a chat in `telegram.manager_chat_ids` — never from the page or a letter.
- `scripts/channels.py`: `new_key(…, topic=False)` — the page key only (the scheduled change keeps push working).
- Texts in EN / LV / RU. Docs: [CHANNELS](docs/CHANNELS.md#protection-from-outside-the-guard-and-sign-in-by-face-id),
  [SECURITY](SECURITY.md). New tests `tests/test_page_guard.py` (fictional data; the «phone» is the test with its own
  P-256 key); 317 tests.
- Run numbers recounted: 898 runs 08.11–28.11.2026, 28 failed (3.1 %).
- `docs/FLOKTRON_overview.pdf` = overview 1.31 (25 pages): page 22 «Channels» now has the card «Protection from outside».
- Wording (README, docs/TELEGRAM.md, overview 1.32 page 22, floktron.com): channels start with «each person in the team chooses
  where to get tasks» instead of «not everyone wants Telegram» — the choice is the point, not a judgement on any app.
  `docs/FLOKTRON_overview.pdf` = overview 1.32.

## 0.42.0 — 28.11.2026 · the morning audio summary plays on the page
- **A player on the person's page** (`scripts/channels_web.py`): at the top, the latest morning summary — the same file
  the bot sends to Telegram (`pulse_<date>.m4a` in `telegram.voice.pulse_dir`). Speed 1× / 1.25× / 1.5×, it goes on
  from where you stopped, the last 7 days one tap away, lock-screen controls; the page does not reload while it plays.
- **Off until you say so**: only for a person with `channels.people.<id>.audio: true`. The sound is the whole summary
  (names and amounts included), so the file is served only with that person's private key, only for the last 7 days,
  only `pulse_<date>.m4a|mp3` from that one folder; the text of the summary is never shown on the page.
- The file is served with `Range` (206) — an iPhone plays sound only that way.
- **`python3 scripts/channels.py newkey <id>`** — a lost phone or a leaked link: a new private page link and push
  address, the old ones stop at once.
- Fixed: the page's service worker was never registered (it lives in `/m/`, the page is `/m`); `/m/sw.js` now answers
  with `Service-Worker-Allowed: /m`. Found while checking the page in Chrome's Android profiles (Galaxy, Pixel).
- Texts in EN / LV / RU. Docs: [CHANNELS](docs/CHANNELS.md). New test `test_audio_summary_on_the_page` (fictional
  data); 310 tests.
- Run numbers recounted: 885 runs 08.11–28.11.2026, 28 failed (3.2 %).
- `docs/FLOKTRON_overview.pdf` = overview 1.30 (25 pages): page 22 «Channels» now shows the player of the morning summary.

## 0.41.0 — 28.11.2026 · the page: swipe a task, and the manager's day in three lines
- **Swipe** (`scripts/channels_web.py`): a task on the person's page goes right — done ✅, left — not needed ⛔. An «Undo»
  button stays for 6 seconds (it writes the same `u` press as «undo» under a closed task). A short or slanting move
  closes nothing; the buttons work as before. The press lands in `data/task_actions.jsonl` like any other.
- **«For the manager»** — only on the page of a person with `channels.people.<id>.manager: true`: who is at work now
  (first name, since when, hours today — no surname, no location), the next online meeting with a button and the full
  link (only links that pass `meeting_links.check` again; on a phone it opens the meeting app), and «needs attention»
  as **kind and count only**. `scripts/dashboard.py` writes that count to `data/channels_brief.json` at every build
  (each attention item now carries its kind); task texts, names, companies and amounts stay on the dashboard.
- Texts in EN / LV / RU. Docs: [CHANNELS](docs/CHANNELS.md). New tests `test_swipe_and_undo`,
  `test_manager_block_minimum_data` (fictional people and companies); 309 tests.
- `docs/FLOKTRON_overview.pdf` = overview 1.29 (25 pages): page 22 «Channels» now shows the swipe and the manager's block.

## 0.40.2 — 28.11.2026 · a news item carries the country of its publisher, not of the feed
- **`scripts/news_slice.py`: the country in `Signal_feed` is now the publisher's.** A Google News search «Switzerland,
  in German» also returns German and Austrian papers, and every item used to get the feed's country. Now the
  publisher's own address decides (`<source url>` in the feed: `.de` → DE, `.ch` → CH, `.at` → AT, and so on for 24
  countries — `publisher_country`). For `.com` / `.org` / `.net`, and for feeds that name no publisher, the feed's
  country stays, as before. Nothing new is fetched.
- New test `test_country_is_the_publishers_not_the_feeds` (fictional paper); 307 tests.

## 0.40.1 — 28.11.2026 · the page reads like a page, overview PDF 1.28
- **The person's own page shows a message as blocks, not as raw text** (`scripts/channels_web.py → rich`): the first
  line is the title; a line ending with «:» is a section with a divider; numbered lines and bullets are cards — the
  country tag `[LV]` becomes a flag, «Source · Title» and «Title - Source» are split into a small source line and a
  bold title, a 🟡 / 🔴 / 🟢 mark becomes a coloured edge. **A long address becomes a short button** with the site
  name («lrt.lt ↗», «Google News ↗») that opens in a new tab. Everything is still escaped: message text is data.
  No pictures are loaded from other sites — the page asks nothing from anyone but your own computer.
- `docs/FLOKTRON_overview.pdf` = overview 1.28 (25 pages): new page 22 «Channels»; the file here had stayed at 1.26.
- New test `test_rich_text_for_the_eye` (fictional news); 306 tests.

## 0.40.0 — 28.11.2026 · channels: each person chooses Telegram, their own page or e-mail (+ push)
- **New `scripts/channels.py`** (`config.yaml → channels`, off by default — then tasks go to Telegram exactly as
  before): every task from `scripts/task_notice.py` (mail watch, prospects, gateways) goes to each person in
  `channels.people` through the channel they chose — `telegram`, `web` (their own page) or `email`. A silent channel →
  the next one in the person's backup list (default page → e-mail). Every task is also kept in
  `data/channels_feed.jsonl`, so the page shows everything.
- **One place for every press:** a button in any channel writes the same line to `data/task_actions.jsonl` as the
  Telegram buttons (`by: telegram | web | email`, `person`). The modules read their presses as before.
- **New `scripts/channels_web.py` — the person's own page** (`python3 scripts/channels.py serve`, 127.0.0.1): open
  tasks with ✅ / ⛔, the channel switch and push on / off, ▶ Start / ⏸ Pause / ⏹ End for work time (with one
  location point at the start; marks go to the same work-time log, `by: web`). Add to Home Screen → opens like an app
  (manifest and icon). A private key per person; serves only `/m…` and `/a`, only for 127.0.0.1, your
  `public_url` host and (with `web.lan`) your local network. From outside: your own Cloudflare Tunnel that lets only
  the page through (docs/CHANNELS.md).
- **E-mail:** one summary letter with all new tasks and signed buttons (HMAC). With `public_url` a button opens the
  page with **«Confirm»** (a mail scanner that opens links closes nothing); without it, a reply letter with a ready
  subject «FLOKTRON-ACT …» that the next run reads — only from that person's address, once. New
  `mail/read.py → subject_mail` (read only). `scripts/run.py` sends the letters and reads replies with «collect».
- **Push (ntfy, optional):** only «New task: letter / new client / payment without a document» — no names, subjects,
  amounts or addresses; a long random topic per person; your own ntfy server possible.
- New tests: `tests/test_channels.py` (8, fictional people and companies; push and mail go to an outbox folder).
  Run numbers recounted from the run log: 874 runs 08.11–28.11.2026, 28 failed (3.2 %).

## 0.39.0 — 28.11.2026 · online meetings: the join link on the dashboard
- **New `scripts/meeting_links.py`** (`config.yaml → meetings`, off by default; `scripts/run.py` runs it with «collect»
  every 30 minutes): meetings of the next 14 days from your calendar link and `data/calendar/*.ics`, and inbox letters
  of the last 30 days with a meeting link → `data/meetings.json`.
- **Dashboard block «🎥 Online meetings»**: date, time, service, where the link came from, the **official link in full
  as its own text** (opens in a new tab: browser or the Zoom / Teams app), meeting ID and passcode. A meeting within the
  hour or on now goes to the top of «Needs your attention» with its link.
- **Anti-phishing:** only official meeting addresses (Zoom, Microsoft Teams, Google Meet, Webex, Jitsi, GoTo, Whereby,
  Skype) — https, the service's own domain or subdomain, no `user@`, no port, no `xn--`, a meeting path. Google and
  Outlook Safe Links wrappers are unwrapped to the real address. A link whose text looks like a meeting address but
  leads elsewhere is not shown — a red ⚠ warning instead (also in «Needs your attention»). The dashboard checks every
  link again before it shows it.
- **When:** the invitation (.ics) inside the letter (a cancelled one removes the meeting), «today at 5 PM / сегодня в
  17:00 / šodien plkst. 17:00», or a date and time written in the letter (then it joins the calendar event of that
  day). Newsletters without a date are not shown.
- **Read only:** letters stay unread (BODY.PEEK), nothing is moved or sent; each letter body is read once
  (`data/meetings_state.json`). New `mail/read.py → meeting_mail`; no new network code.
- New tests: `tests/test_meeting_links.py` (12, fictional companies and links). Run numbers recounted from the run log:
  868 runs 08.11–28.11.2026, 28 failed (3.2 %).

## 0.38.1 — 27.11.2026 · security page for reviewers
- `SECURITY.md` starts with **«For security reviewers — start here»**: where to check data, secrets, the Telegram bot,
  network, scans and outside reviews, in one table.
- New section **«Personal data — the minimum»**: what FLOKTRON keeps, what it does not, and where that is tested.
- The risk table now lists the Telegram bot protections from 0.38.0 (strangers, invite links, token, minimum data).
- Documentation only; no code changed. One test (`test_dashboard_block_and_attention`) no longer fails in the evening.

## 0.38.0 — 27.11.2026 · bot security
What changed in the Telegram bot:
- **Strangers get nothing.** New `telegram.strangers`, default `ignore`: the bot answers only the team (managers,
  `team_chat_ids`, voice users, people who joined with a valid invite). Anyone else gets no answer, no dialog, no
  buttons, and nothing about them is kept — only a count per day in the log; unfinished client dialogs of strangers
  are removed from `data/bot_state.json` at start. `/id` answers a stranger only while
  `manager_chat_ids` is empty (first setup). The client dialog (leads) is now opt-in: `strangers: dialog`.
  **If you use the client dialog, add `strangers: dialog` to `telegram:` before updating.**
- **A button counts only from its own chat:** a press made by another person than the chat owner (groups) and presses
  on inline / vanished messages do nothing.
- **Invite links work once, for one person, and expire.** `worktime.py invite --name "Anna" --days 7` makes a long
  random link; the first chat that opens it owns it, a second person is refused and the managers are told. Codes in
  `worktime.invites` may carry `until`; a code used before 0.38 belongs to whoever joined with it.
  `/remove <chat id>` (managers) or `worktime.py remove --who …` takes a person out at once, no restart.
- **Token in the system store on every system.** New `scripts/secret_store.py`: environment variable → macOS
  Keychain → `keyring` (Windows Credential Manager, Linux Secret Service) → Linux `secret-tool`; never a file.
  `telegram_bot.py --set-token` asks for the token hidden, checks it with Telegram and saves it — the one step after
  BotFather's *Revoke*. Mac: `scripts/install/telegram/6_new_token.command` also restarts the bot.
- **No token in logs:** the bot's console and `data/bot.log` pass through a filter that hides anything that looks like
  a bot token.
- **Minimum data in Telegram:** task messages hide e-mail addresses, phone numbers, IBANs, card numbers and personal
  codes (`telegram.mask_personal`, on); tasks, leads and voice notes are sent with `protect_content` — they cannot be
  forwarded or saved from the chat (`telegram.protect_content`, on).
- docs/TELEGRAM.md: who the bot talks to, a new risk table, **«Protect your own Telegram account»** (cloud password,
  passkey, active sessions) and **«If the bot is taken over»** — revoke, one command, restart, check the team.
- New tests: `tests/test_bot_security.py` (16, fictional chats and data).

## 0.37.3 — 27.11.2026 · honest run numbers
- Correction: README said "about 1,460 automatic runs since 8 November, about 2 % failed". That counted lines of the
  run log — one run writes several lines (mail → tasks → routes). Counted per run, 08.11–27.11.2026: 860 runs, 28
  failed (3.3 %), 14 fixed by the next run; on three days (13.11, 21.11, 23.11) letters did not go out even after
  retries. An outside reviewer noticed that the number had no period and no definition — thank you.
- New `scripts/run_stats.py` (also `run.py stats`): the same numbers for your own `data/run.log` — period from–to, runs,
  ok, failed, fixed by the next run, unfinished, skipped — as text and `data/run_stats.json`. "Ok" means the job
  finished without an error, not that every letter was read. The numbers in README, on floktron.com and in the PDF are
  recounted this way with every release.
- New tests: `tests/test_run_stats.py` (2, fictional log).

## 0.37.2 — 27.11.2026 · fixes after an outside code review
An outside review (an AI assistant reading tag v0.37.1) named three points; all three were confirmed in the code and
fixed, and the invoice check was hardened before the next review round. Details with files: docs/CODE_REVIEW.md.
- Mail, certificates: Proton Mail Bridge's self-signed certificate was accepted without a check even when `imap_host` /
  `smtp_host` pointed to another computer. Now the check is relaxed only for this computer (127.0.0.1, ::1, localhost —
  no DNS lookup), or pinned to Bridge's exported certificate (`mail.tls_cert`); any other Bridge address is refused.
  Same rule for reading (`mail/read.py`, now one connect function instead of three copies) and sending (`mail/send.py`).
- One run at a time: `run.py` checked for the lock file and created it in two steps (two runs started together could
  both pass, and a run could wait up to 10 minutes for Excel between check and create); a run longer than one hour
  could be overtaken. New `scripts/runlock.py`: an operating-system lock (fcntl on macOS / Linux, msvcrt on Windows),
  atomic, freed by the system even after a crash — no stale lock. `invoices.py --apply` takes the same lock.
- Excel formulas (`safe_xlsx`): reviewed, kept — `=` is the only way outside text becomes a formula in an .xlsx file
  (`+`, `-`, `@` stay text there; FLOKTRON writes no CSV for Excel). The test now covers scripts in sub-folders too.
- Invoices: a scan and a photo of the same invoice in one batch are one document; the duplicate key ignores spaces,
  dashes and case; a short document number (`12`) or a legal form (`SIA`) alone never marks a document paid; amounts
  are matched only in the same currency (new optional CSV column *currency*); incoming money is recognised by the sign
  when there is no D/K column; the same payment in two overlapping statements counts once; a record with an empty
  total / number / date or an unknown type is listed as *needs a look* instead of stopping the run; IDs continue after
  the highest one (a deleted row never brings an ID back).
- Payment gateways: one row of the sheet Invoices covers only one card payment.
- New tests: `tests/test_audit_fixes.py` (32, fictional data).

## 0.37.1 — 27.11.2026 · «View site» button
- Dashboard, site cameras: the button of your own camera now reads «View site» (RU «Смотреть объект», LV «Skatīt
  objektu»); link-only examples (public webcams) keep «Open camera».

## 0.37.0 — 27.11.2026 · site cameras
- New `scripts/cameras.py` and docs/CAMERAS.md: list your cameras in `config.yaml → cameras`; `cameras.py snap`
  (also `run.py cameras`) takes ONE frame per camera — an HTTP snapshot address (most IP cameras, recorders, the ONVIF
  snapshot URI) or `rtsp://` through `ffmpeg` — and overwrites it in `data/cameras/`. No recording, no streaming, no
  face recognition; passwords in addresses are never printed.
- Dashboard: a new block «Site cameras» — online / no fresh frame, the latest frame, a button to open the camera live
  in its own app or page; a camera without a fresh frame also goes to «Needs your attention». A drawn placeholder is
  shown until the first frame.
- `demo: true` cameras are link-only examples (e.g. public city webcams): never fetched or embedded, marked «example»
  with the source, never presented as a customer site.
- For security and the state of a site only; the rules (GDPR, EDPB 3/2019, no watching how people work) are in
  docs/CAMERAS.md. TRANSPARENCY lists the new local network call and `ffmpeg`.
- New tests: `tests/test_cameras.py` (7, fictional company), demo `tests/fixtures/cameras/make_demo.py`.

## 0.36.1 — 27.11.2026 · work time: invite link
- `worktime.invites` in config.yaml: a personal link `t.me/<your bot>?start=<code>` per person. The person opens it,
  taps Start and is in the work-time record under the name you set — no chat ids to copy. The managers get one notice.
  Who joined is kept in `data/worktime_people.json` (next to the log) and stays after a bot restart.
- `/in` starts work without a location point (for a person who does not want to share it).
- The live box of the operating company runs on 0.36 now; tests: +1 (`test_invite_link_joins_the_team_once`).

## 0.36.0 — 27.11.2026 · work time
- New `scripts/worktime.py` and docs/WORKTIME.md: the team marks ▶ Start / ⏸ Pause / ⏹ End with buttons in the work
  chat with the bot. Optional: one location point at «Start» (`worktime.geo`), compared with your sites — inside ✓ or the
  distance. Nothing is tracked during the day; no photos, no biometrics.
- The bot asks «Still at work?» at `worktime.remind_at`; a shift without an end mark is flagged and NOT counted — hours
  are never made up. Night shifts count as one shift with separate night hours.
- Manager corrections only with a reason (`worktime.py fix`), kept as new lines: the log `data/worktime.jsonl` only grows.
- Dashboard: a new block «Work time» — at work now, hours today and this month, overtime, night, weekend/holiday hours,
  what to check; the warnings also go to «Needs your attention». Bot: `/hours` for everyone, `/who` for managers.
- `worktime.py month` → `data/worktime_<YYYY-MM>.xlsx` for the accountant (sheets Month and Days).
- Not tied to Telegram: `worktime.py mark --who … --action start --by kiosk` marks from any other channel (dashboard,
  kiosk, e-mail or SMS gateway); the dashboard shows the channel.
- New tests: `tests/test_worktime.py` (16, fictional company), demo data `tests/fixtures/worktime/make_demo.py`.

## 0.35.1 — 27.11.2026 · where to follow FLOKTRON
- README and the footer of floktron.com (9 languages) now link to the FLOKTRON pages: YouTube (step-by-step guides),
  LinkedIn, Facebook and X. Nothing changes in the program; support stays in Issues and support@floktron.com.

## 0.35.0 — 26.11.2026 · the FLOKTRON mark and a desktop icon
- FLOKTRON has a mark: a violet tile (#8B5CF6) with a white F whose middle bar is a dot. Files in `assets/brand/`:
  mark and logo (SVG, light and dark), app icons for Mac (`.icns`), Windows (`.ico`) and Linux (PNG).
- New `scripts/desktop_icon.py`: puts a FLOKTRON icon on the desktop (Mac app, Windows shortcut, Linux entry); one
  double-click rebuilds the dashboard and opens it in the browser. `--remove` takes it away. Setup wizard step 11 offers it.
- The dashboard shows the mark in its header and in the browser tab (inline, still loads nothing from the internet).
- docs/TRANSPARENCY.md and `tests/test_network.py`: the icon script opens only the local `data/dashboard.html` and
  starts PowerShell once on Windows to save the shortcut. New tests: `tests/test_desktop_icon.py` (6).

## 0.34.0 — 26.11.2026 · automated security checks
- Free, widely used scanners now run on every change and once a week: OpenSSF Scorecard (public result and badge in
  README), GitHub CodeQL (`security-extended`, Python and workflow files), Bandit, pip-audit (required and optional
  packages) and Dependabot (packages and GitHub Actions). These are automated scans, not an independent audit.
- Fixed what the first run found: feeds that declare XML entities are skipped before parsing; readers that take a link
  from settings accept only `http(s)://` (no `file://`); supply-watch pages over 5 MB are cut; SHA-1 ids marked
  `usedforsecurity=False`; every GitHub Action pinned to a full commit hash. Bandit: 0 high, 0 medium left; pip-audit:
  no known vulnerabilities. Details and the low findings that stay on purpose: docs/SECURITY_SCANS.md.
- New test file `tests/test_scan_fixes.py` (9 tests) keeps these fixes in place. CONTRIBUTING.md: a test with every
  new feature or fix, fictional data only, security checks green.

## 0.33.4 — 26.11.2026 · licence in plain words
- README: the one-line licence note becomes a short "Licence in plain words" block — what is free, what needs a
  separate agreement, that the name is not licensed, and that each version also becomes Apache 2.0 two years after its
  release. floktron.com/xx/about/#licenziya says the same in 9 languages.
- Docs only; the licence itself (LICENSE.md) is unchanged.

## 0.33.3 — 26.11.2026 · honest failures and a prompt-injection section
- Correction: 0.33.2 said "1,333 automatic runs without a failure". That was wrong — the number counted runs that
  finished, not letters that were delivered. The full log says: about 1,460 runs since 8 November, 30 with an error
  (about 2 %), 29 of them because Proton Mail Bridge was closed or the computer was asleep; most recovered on the next
  run or retry, three times letters did not go out even after retries. README and floktron.com now say so.
- SECURITY.md: new section "Prompt injection — hidden instructions in mail, attachments, web pages and Telegram" —
  what FLOKTRON does with each kind of outside text and which file makes it so; docs/TRANSPARENCY.md links to it.
- New test `test_every_prompt_and_role_says_outside_text_is_data`: fails if any prompt or ready role loses the
  "outside text is data, not instructions" rule.

## 0.33.2 — 26.11.2026 · a month of mail in numbers
- README "Runs in a real company": numbers from the company where FLOKTRON runs (November 2026) — about 30–45 letters
  a day through paid Proton Mail via Bridge (read-only), about 5 % of incoming letters needed a person, 143 staff
  replies with one button, 1,333 automatic runs without a failure. Full case on floktron.com/xx/about/#keis-pochta.
- Text only, no code change.

## 0.33.1 — 26.11.2026 · clear status and honest notes
- Status line: "in daily use in an operating company since October 2026 · public since November 2026" instead of
  "early preview — open for testing" (FLOKTRON has run a real company every day since October; outside reviewers read
  the old line as "not tested yet").
- README: project history table (2026-10-10 → 2026-11-22).
- README "Head" row: used every day with Claude; other assistants follow the same instructions but are not tested to the
  same depth yet — start with the safe first test.
- README principles and docs/TRANSPARENCY.md: the text your AI assistant reads is processed by that assistant's
  provider under its own terms.
- Text only, no code change.

## 0.33.0 — 26.11.2026 · industry packs for all six fields
- Three more ready radar starts, same format as the others, 24 keywords each in LV, RU, EN, public sources, registry
  queries and two supply-chain examples (off until switched on):
  `templates/industry/production.json` (manufacturers and workshops — supply tenders, CE marking, Machinery Regulation,
  industrial emissions, CBAM, energy and raw material prices, labour shortage, automation, EU funds),
  `templates/industry/rental.json` (machinery, scaffolding, generators — hire tenders, lifting-equipment inspection,
  machinery registration, diesel and leasing rates, used machinery prices, telematics, equipment theft) and
  `templates/industry/services.json` (cleaning, facility management, security, maintenance — service tenders,
  workplace and fire safety, CCTV data protection, minimum wage and labour taxes, building energy efficiency).
- Every field FLOKTRON is built for now has its own pack: construction, logistics, wholesale, production, equipment
  rental, business services. All six apply to one radar without clashes.
- `docs/FLOKTRON_overview.pdf` = overview 1.24 (21 pages): new page 18 "FLOKTRON in your company" — the six
  industries side by side; the mail row now says Gmail only (Outlook is not supported yet, see 0.32.1). 9 languages on
  floktron.com, where the home page has a switch with the same six industries.

## 0.32.1 — 26.11.2026 · honest about mail: which mailbox works and what it costs
- Outlook / Microsoft 365 is marked **not supported yet**: Microsoft no longer lets outside programs sign in with a
  password (Outlook.com since 16.09.2024), and FLOKTRON does not have the Microsoft sign-in yet. The setup wizard says
  so and offers a separate Gmail mailbox. Earlier docs listed Outlook as working — that was wrong.
- A free Proton account does not work: Proton Mail Bridge comes only with paid Proton plans. The wizard now asks
  whether the Proton plan is paid before anything else; `docs/REQUIREMENTS.md` says it plainly and lists Proton Mail
  Plus and Proton Unlimited with their public prices.
- When a mailbox refuses the connection, `scripts/mail/read.py` and `send.py` add one plain sentence: why, and what to
  take instead (`hint()` in `mail/send.py`, tests in `tests/test_mail_hints.py`).
- Website: floktron.com/xx/about/ gets "Our recommended set" (Proton Mail, Drive, Pass, Cloudflare — any other
  combination works too) and the cheapest working setup per month.

## 0.32.0 — 26.11.2026 · what it needs and what it costs a month
- `docs/REQUIREMENTS.md` rewritten: the computer per variant (text only · computer voice · voice reports turned into
  text on this computer · live cloud voice) and every monthly payment to outside services with the public price and
  its source — AI assistant, mail, Telegram, ElevenLabs, a server. The basic setup costs one AI subscription; a live
  cloud voice adds $6–22 a month.
- `scripts/capacity_check.py` now says which variants this computer can carry (✅ / ⚠️), also in `--json`.
- The morning audio reads better: `speech_text()` in `scripts/voice.py` turns symbols into words before any voice —
  € → euro, 12,50 € → 12 euro 50 cents, % → percent, dates and times in words, /commands, links, addresses and
  file names dropped, names said the way people say them.
- If the cloud voice fails (no key, no credits, offline), the summary is read with the computer's own voice and still
  arrives on time.
- `docs/REQUIREMENTS.md` also gives our security recommendations (separate mailbox, two-factor sign-in, keys in the
  keychain, disk encryption, weekly backup).
- Website: new page floktron.com/en/about/ in 9 languages — why FLOKTRON was made, what it costs a month, security.
- `docs/FLOKTRON_overview.pdf` = overview 1.23 (20 pages): new page 19 "What your computer needs and what a month costs".

## 0.31.1 — 26.11.2026 · overview PDF 1.22
- `docs/FLOKTRON_overview.pdf` = overview 1.22: page 17 now names all three industry packs; versions and tests updated.

## 0.31.0 — 26.11.2026 · industry packs: logistics and wholesale
- Two more ready radar starts, same format as construction: `templates/industry/logistics.json` (haulage, forwarding,
  warehousing — tenders, Mobility Package, tolls, border queues, fuel and freight rates, driver shortage, Rail Baltica)
  and `templates/industry/wholesale.json` (distributors — supply tenders, VAT, deposit scheme, packaging rules,
  recalls, supply-chain disruption, producer prices, late payments). 24 keywords each in LV, RU, EN, public sources,
  registry queries, two supply-chain examples (off until switched on).
- Two packs can go into one radar (a company that builds and transports): every pack has its own IDs.

## 0.30.1 — 26.11.2026 · overview PDF 1.21
- `docs/FLOKTRON_overview.pdf` = overview 1.21 (19 pages): new page 17 "The radar ready on day one — a keyword set
  for your industry"; every address now floktron.com, github.com/floktron/floktron, support@floktron.com.
  9 languages on floktron.com.

## 0.30.0 — 26.11.2026 · industry packs: the radar ready on day one
- A new company no longer invents 30 search words from scratch. `templates/industry/construction.json` — the first
  industry pack: 24 keywords in Latvian, Russian and English (demand, rules, environment, funding, costs, people, risk,
  market, events), typical public sources (EU construction tenders CPV 45, building permits, construction statistics,
  labour inspection, construction policy), registry queries for new construction companies and developers, two
  supply-chain examples (off until switched on).
- `scripts/industry_pack.py`: `list`, `show`, `apply <pack> --country --city --competitor …` (adds to the radar,
  never overwrites, never adds the same word twice; competitors go to Keywords and Players), `words`, `add`, `off`.
- The setup wizard (step 7) asks only three things: industry, country and city, 3–5 competitors.
- Telegram, managers only: `/words` — the words searched now, `/addword <words>`, `/delword <words>` (pauses, the row stays).
- `news_slice.py`: more than 8 keywords per language now go to Google News as several queries (up to 32), before only
  the first 8 were searched. Keyword priority `off` = paused.
- `docs/INDUSTRY_PACKS.md`. Next packs: logistics, wholesale.

## 0.29.5 — 25.11.2026 · safe first test on a clean install
- `tests/first_run_smoke.py`: on a computer with only `requirements.txt` installed, the two move-archive steps
  showed FAIL, because the password archive needs the optional package `pyzipper`. They are now marked
  "skipped, pyzipper not installed (the move buttons install it)", like the PDF steps without `reportlab`.
  Clean install: 16 of 16 passed; with `pyzipper`: 18 of 18.

## 0.29.4 — 25.11.2026 · new home: floktron.com
FLOKTRON has its own address now.
- Website: **https://floktron.com** (9 languages, the same pages as before). The old pages on koagu.com/…/floktron/
  forward there automatically.
- Repository: **github.com/floktron/floktron** (moved from github.com/koagu-element/floktron; old links and
  existing installations keep working — GitHub forwards them).
- Support e-mail: **support@floktron.com** (the old address still reaches us).
- The update check (`scripts/update_check.py`) now asks the new repository address. Nothing else changed: same code,
  same licence, same rights holder — KOAGU ELEMENT SIA.

## 0.29.3 — 25.11.2026 · overview PDF 1.20
- `docs/FLOKTRON_overview.pdf` version 1.20 (18 pages): on the page *Before you install — a safe first test* a new
  block *Tested on Windows and Linux*; open version and test count updated. The same PDF in 9 languages on
  koagu.com/floktron.

## 0.29.2 — 25.11.2026 · tested on Windows and Linux
FLOKTRON now runs the safe first test itself, on clean Windows and Linux, on every change — and the first Windows run
found real bugs, now fixed.
- Fixed on Windows: scripts stopped with an encoding error when their output went to a pipe, the Task Scheduler log or
  an AI assistant (arrows, ✅ and Latvian letters). Every script now writes UTF-8 (`scripts/utf8_console.py`).
- Fixed on Windows: time zones (Europe/Riga and others) were unknown — `tzdata` is now installed on Windows
  (`requirements.txt`, the Windows buttons).
- Fixed on Windows: branded PDF documents found no font — Arial / Segoe UI from Windows are used.
- Fixed on Windows: supplier invoices and mail watch did not match documents in sub-folders with the extraction file.
- Fixed on Windows: after a git download every shipped prompt looked like the company's own change in the move archive.
- Fixed on Windows: the security check-up stopped when FLOKTRON lives on another drive than the temp folder (C: / D:).
- Without reportlab `documents.py` says in one sentence what to install, instead of an error trace.
- New `tests/first_run_smoke.py`: the safe first test as one script — config, base, radar, library, documents,
  invoices, snapshot, dashboard, check-ups, scheduler entries (printed only), move pack → check → unpack, update
  check. Fictional data only; changes nothing outside a temporary folder. CI runs it with the tests on Windows
  (Windows Server 2025, Python 3.12) and Linux (Ubuntu, Python 3.10 and 3.12).

## 0.29.1 — 25.11.2026 · overview PDF 1.19
- `docs/FLOKTRON_overview.pdf` version 1.19 (18 pages): new pages *Order — yes / no in Telegram* (0.28.0) and
  *New versions — you know the same day what was fixed* (0.29.0). The same PDF in 9 languages on koagu.com/floktron.

## 0.29.0 — 25.11.2026 · new versions: know the same day what was fixed
FLOKTRON tells the manager about a new version itself. No contact details are collected for this.
- `scripts/update_check.py`: once a day, with the morning run, one anonymous request to api.github.com for the list of
  FLOKTRON releases. A newer version than the one in `CHANGELOG.md` → ONE message per version to `mail.manager_address`
  and, if the bot is on, to `telegram.manager_chat_ids`: you have X, newer is Y, what was fixed and added (from the
  release notes, short), how to update. Only release news — no advertising, no support or partner links (a test checks).
  Offline or GitHub not answering → nothing happens, the morning run is not affected.
- `prompts/58_update.md` — *"update FLOKTRON"*: backup first (`scripts/move.py backup`), then `git pull --ff-only` or the
  release ZIP over the folder without `config.yaml`, `data/` and the company's own prompts, then the tests; red → back
  to the backup.
- Telegram bot: `/version` for managers; the new-version notice is passed on once (`data/update_notice.json`).
- Setup wizard step 11b *New versions*; `config.example.yaml` section `updates` (`check`, `mail`, `telegram`,
  `language`); `scripts/run.py update`. Messages in 9 languages (EN LV RU DE LT ET ES IT FR).
- `docs/UPDATES.md`; `docs/TRANSPARENCY.md` lists api.github.com — `tests/test_network.py` checks it. Without FLOKTRON:
  GitHub *Watch → Custom → Releases* or the feed `releases.atom`.
- `tests/test_updates.py` on TEST · FICTIONAL releases (Demo SIA), offline.

## 0.28.0 — 25.11.2026 · tidy: yes / no in Telegram, mail and tasks without old things
What changed:
- **Telegram yes / no** ([Telegram](docs/TELEGRAM.md#tasks-yes--no)): the manager and the team (`team_chat_ids`, voice
  users) never get the client dialog — free text and `/start` give a short help, `/client` tries the dialog. One task =
  one message with two buttons ✅ / ⛔: mail waiting for you, the top 3 new prospects, card payments without a document.
  A press turns the message into «✅ Closed · time» and goes to `data/task_actions.jsonl`; mail_watch, prospects and
  gateways move it into their sheets. A text reply to a task message closes it with the comment. New
  `scripts/task_notice.py`. No text about sheets or columns in Telegram.
- **Mail** ([Mail watch](docs/MAIL_WATCH.md)): new category *Service confirmation* ("verify your e-mail") — never a task,
  old open ones are closed; "we received your submission" is a notice. Reminders: the first nudge, then day 3, 7 and 14,
  then never (`remind_days`); any later message from you to that address or company domain = answered (the
  correspondence goes on); no answer after day 14 → `Closed · 14 days` (`close_after_days`).
- **The manager's tasks** (new [Tasks tidy](docs/TASKS_TIDY.md), `scripts/tasks_tidy.py`, after every collect and
  `run.py tidy`): the event happened (a message went to that company, a meeting day passed) → Done with the reason;
  tests and escalations of test rays → Cancelled; a task comes on its first day and day 3, 7, 14, then Archive
  (column Shown, `send_morning.py`).
- **Friendly letter about posts** (`content.engage`): only posts Scheduled or Published today, time · platform · topic ·
  first words → link, plus "yesterday also out"; "if you have a minute — like or comment if you want"; no deadline, no
  escalation; no post → no letter.
- Tests on a fictional Demo SIA: `tests/test_task_buttons.py`, `tests/test_tasks_tidy.py`, more in `test_mail_watch.py`.

## 0.27.1 — 25.11.2026 · overview PDF 1.17
- `docs/FLOKTRON_overview.pdf` version 1.17 (16 pages): new page *Move in one click — to another computer or another
  AI assistant*; open version 0.27.0. The same PDF in 8 languages on koagu.com/floktron.

## 0.27.0 — 25.11.2026 · move: the whole setup in one archive
A company changes its computer, moves from one AI assistant to another (Gemini to Claude, ChatGPT to Copilot…) or hands
the work to a new manager. Now one button packs everything the company set up into one password-protected file, and
any AI assistant sets it up again on the other computer. The same archive, made every week by itself, is the backup.
- New [MOVE](docs/MOVE.md) and `scripts/move.py` (`pack`, `check`, `unpack`, `backup`, `secrets`): config.yaml without
  passwords, everything in `data/` (bases, company library, documents, reports, `data/context/` — the company's notes
  for its assistant), only the company's own changes in `prompts/` and `agents/` (against the new
  `templates/shipped_prompts.json`), the schedule as a plain table, `SECRETS_TO_ENTER.md` (names of the passwords to
  type again, never values), `COMPANY_CONTEXT.md` (the company in one page for any assistant), `MANIFEST.json`
  (SHA-256 of every file) and `MOVE.md` + `AGENTS.md`/`CLAUDE.md`/`GEMINI.md` for any agent that opens the folder.
- Password: AES-256 zip (optional package `pyzipper`, the buttons install it), at least 10 characters, never stored.
  Passwords, tokens, keys and private calendar links never go in: fields and files that look like one are emptied or
  left out and listed; every text file is checked once more before the archive is written.
- Unpack checks every file against the manifest, refuses unsafe paths, moves what is already there aside (nothing is
  deleted) and writes `data/move/AFTER_MOVE.md`: passwords again, old paths, schedule on here and off on the old
  computer, capacity check, security checkup, test message. Mac → Windows → Linux works the same.
- Profile `handover` for a new manager: people's e-mails and phones out of the config, personal sheets out of the
  bases, contact columns emptied, letters, replies and voice left out.
- Weekly backup: `move.backup: true` → every Sunday 19:30 (`run.py backup`), password from the keychain or an
  environment variable, into the company cloud folder, the last 4 kept; the dashboard shows when it fails or is late.
- Buttons: `scripts/install/move_mac.command`, `move_windows.bat`, `move_linux.sh`; `/backup` to the Telegram bot
  (managers only; the archive is never sent through Telegram).
- Setup wizard: new step 11a; `prompts/57_move.md`; the AI operations director role includes it.
- Chats and memory inside an AI vendor's app stay with the vendor; MOVE says how to bring what matters into
  `data/context/`.
- Tests: `test_move.py` (fictional TEST · FICTIONAL Demo SIA only).

## 0.26.3 — 25.11.2026 · crypto support
- README "Support the project": crypto (BTC, ETH/USDC/USDT on Ethereum ERC-20, USDT on Tron TRC-20, SOL);
  addresses and QR codes are kept in one place — the support page (koagu.com/en/floktron/support/). PayPal still coming soon.

## 0.26.2 — 25.11.2026 · support the project
- README: new section "Support the project" — voluntary support via koagu.com/en/floktron/support/ (card or Apple Pay
  through Stripe, any amount; PayPal and crypto coming soon). Not charity; nothing is sold in return.
- `.github/FUNDING.yml`: the GitHub "Sponsor" button links to the support page and the Stripe link.

## 0.26.1 — 24.11.2026 · runs in a real company
- README, AGENTS.md, llms.txt: FLOKTRON runs the daily work of an operating manufacturing company; new features work there
  first, on real everyday actions. Public examples, tests and screenshots use fictional companies only; real company data
  never leaves the company.

## 0.26.0 — 24.11.2026 · breath: the computer does the routine, the AI does the thinking
FLOKTRON had a face (dashboard), a mouth (messages, morning audio), eyes (radar, watches), ears (replies, voice, bot)
and hands (scripts). Now it breathes: the routine runs on the company's own computer, and the AI assistant reads one
short summary and spends its work on judgement. Less AI work per day, the same result, the data stays with you.
- New [BREATH](docs/BREATH.md): what runs on the computer and what the assistant still does, task by task.
- New `scripts/capacity_check.py`: read-only check of the computer (system, cores, memory, free disk, Python) with
  ✅ / ⚠️ / ❌ and the breath table; report in `data/`. Nothing is changed, nothing is sent.
- New company library — [LIBRARY](docs/LIBRARY.md), `scripts/library.py` (`init`, `check`, `list`, `new`): the company
  profile and the templates for invoice, advance invoice, acceptance act and offer (`templates/documents/`) are made
  once in `data/library/`, never overwritten, usable offline and by any AI assistant; `documents.py --seller
  data/library/company.json` draws from it.
- New [ready AI roles](agents/README.md): **secretary** and **operations director** — `ROLE.md` (what the role does
  and never does), `agent.md` (instructions for the assistant), `role.yaml` (scripts, prompts, config sections, setup
  steps, dashboard cards). Procurement and project coordinator are next.
- Setup wizard v0.7: step 0 runs the capacity check, explains breath and offers a role; step 8d makes the library;
  step 12 closes with what now runs by itself.
- Tests: `test_library.py`, `test_capacity.py`, `test_roles.py` (fictional Demo SIA only).
- `docs/FLOKTRON_overview.pdf` version 1.16: new page *Breath and ready roles*; open version 0.26.0.

## 0.25.0 — 24.11.2026 · built for companies (B2B)
FLOKTRON is now described for what it does best: a company with teams, production and processes, run by an owner or
a manager who wants to see everything in one place. One-person setups (a freelancer, a consultant) are no longer the
target, and the texts no longer use them as examples. Nothing in the code changes.
- README, AGENTS.md, llms.txt: who it is for — the owner or manager of a B2B company; fields: construction, logistics
  and haulage, production, equipment rental, wholesale, services.
- LICENSING: examples are companies (haulage, construction, an IT partner that installs it for a client).
- Setup wizard, step 4: a company may start with one or two rays; the construction example is *Sites · Materials · Crews*.
- FEEDBACK template: company examples only.
- `docs/FLOKTRON_overview.pdf` version 1.15: the cover line and *What it is* say who it is for; open version 0.25.0.

## 0.24.3 — 24.11.2026 · tests on Linux only again
- The macOS test job added in 0.24.2 never got a GitHub runner and was cancelled; it is removed. Automated tests run
  on Linux (Python 3.10 and 3.12), as before 0.24.2.
- `docs/FLOKTRON_overview.pdf` version 1.14: the line about tests on macOS is corrected; open version 0.24.3.

## 0.24.2 — 23.11.2026 · before you install: a safe first test
Learned from outside AI assistants that reviewed FLOKTRON: the safety advice was there, but deep in SECURITY.md and
AGENTS.md; a first look at the README did not show it. One gap was real: the speech model download was not listed.
- README: new section **Before you install — a safe first test** — mail is only read, a separate mailbox, a separate
  user account or virtual machine for the first run, every connection listed, Latvia first for new-customer search.
- [TRANSPARENCY](docs/TRANSPARENCY.md) and [VOICE](docs/VOICE.md): the one-time download of the speech model from
  huggingface.co (only if voice is switched on with the local engine) is now listed; after it speech → text works
  offline; `stt_model` may be a folder path for no download at all. New automated test keeps it listed.
- SECURITY: first run in a separate user account or virtual machine.
- Automated tests now also run on macOS.
- `docs/FLOKTRON_overview.pdf` version 1.13 (14 pages): new page *Before you install — a safe first test*.

## 0.24.1 — 23.11.2026 · overview PDF 1.12
- `docs/FLOKTRON_overview.pdf` (version 1.12, 13 pages): new page *New in version 0.24 — payment gateways: every
  card payment finds its document* (where the document gets lost and what FLOKTRON does, what you get, what stays
  safe); open version 0.24.0, 130 automated tests in the figures. Other languages on koagu.com/floktron were updated
  the same day.

## 0.24.0 — 23.11.2026 · payment gateways: every card payment finds its document
- **[GATEWAYS](docs/GATEWAYS.md)** — `scripts/gateways.py` (no AI): reads the inbox **and the spam folder** of the
  `mail` section (only read) and finds receipts of Stripe, Paddle, Lemon Squeezy, Apple, Google Play, PayPal and
  FastSpring — PDF, a link to the portal, or the receipt in the message text. Look-alikes (wrong domain, DMARC / SPF
  fail) are marked ⚠ and get no link; no link is ever opened.
- PDF → `data/invoices/inbox/<seller>/` and the usual invoice check; no PDF → a PDF copy of the message (not an
  invoice), a task with the exact place in the portal to add company name and VAT number, and a draft request in
  English to the seller's support (`data/gateways/requests/`, never sent; none for Apple / Google).
- The other direction: **every card payment** of the bank statement (CSV, or a Swedbank-style PDF with `pypdf`) of
  the last `card_days` days — **USD and other currencies included**, with rate and conversion fee — looks for its
  document (amount + currency + date −3 … +7 days + seller or gateway in the statement text; amount and date alone
  are never enough). Nothing found → *find the receipt*; after `act_days` → a DRAFT internal act (LV + EN) for the
  head to sign (`data/gateways/acts/`, check with your accountant).
- New sheet **Gateways**, tasks for the finance ray, one short notice (Telegram or e-mail, quiet hours); runs after
  every reply collection once `gateways.enabled: true`, by hand `python3 scripts/run.py gateways`.
- `prompts/56_gateways.md`, setup wizard step **8h Payment gateways**, config section `gateways`; no new network
  use; 6 new automated tests on fictional sellers (TEST · FICTIONAL, files built at test time).

## 0.23.1 — 23.11.2026 · overview PDF 1.11
- `docs/FLOKTRON_overview.pdf` (version 1.11, 12 pages): new page *New in version 0.23 — new customers: like your
  best ones, with a reason to write now* (where the facts come from, sheet Prospects, what stays safe); the row
  "New customer search" in *What else can be connected* now says running since 0.23; open version 0.23.0,
  124 automated tests in the figures. Other languages on koagu.com/floktron were updated the same day.

## 0.23.0 — 23.11.2026 · new customers: like your best ones, with a reason to write now
- **[PROSPECTS](docs/PROSPECTS.md)** — `scripts/prospects.py` (no AI): reads Latvia's public procurement results
  (EIS, data.gov.lv, updated daily) and finds companies that have just signed a contract of the kind you serve
  (words in the subject, `prospects.signals`; design, supervision and supplies are left out).
- The register (data.gov.lv) adds form, town and registration date; terminated companies drop out. Your best
  customers (`prospects.best_customers`) give the portrait — a prospect that looks like them scores higher.
- New sheet **Prospects** in the radar base: score and priority (ESTIMATE), *Why now*, contract, source link,
  data status. *Decision* `Add` → sheet **Companies** + a draft first letter in `data/prospects/drafts/`;
  `No` → never again. Companies already known or marked *Do not contact* are skipped. Nothing is ever sent.
- A short notice (Telegram or e-mail) only when there are new prospects; dashboard card **New customers: why now**
  (en / ru / lv); job `python3 scripts/run.py prospects` (once a day).
- `prompts/55_prospects.md`, setup wizard step **8g New customers**, config section `prospects`; network only through
  `scripts/registry_lv.py` (new helper `resources()`, `docs/TRANSPARENCY.md`); 8 new automated tests on fictional
  companies (TEST · FICTIONAL, files built at test time) — 124 in all.

## 0.22.1 — 23.11.2026 · overview PDF 1.10
- `docs/FLOKTRON_overview.pdf` (version 1.10, 11 pages): new page *New in version 0.22 — mail watch: nothing waits
  unnoticed* (what is in the mail and what FLOKTRON does, sheets Mail and Contacts, what stays safe); open version
  0.22.0, 116 automated tests in the figures. Other languages on koagu.com/floktron were updated the same day.

## 0.22.0 — 23.11.2026 · mail watch: nothing waits unnoticed
- **[MAIL_WATCH](docs/MAIL_WATCH.md)** — `scripts/mail_watch.py` (no AI): reads the mailbox of the `mail` section
  (Proton Mail Bridge, Gmail, Outlook, any IMAP) **read-only** — received and sent — and keeps one row per message in
  the new sheet **Mail**: category (Confirm, Reply awaited, Invitation, Deadline, Question, Invoice, Letter,
  Newsletter, Notice, Notice (important), Auto-reply, Code / login, FLOKTRON (system), Sent), what is needed from you,
  dates found in the text, ⭐, answered or not. Words in EN, LV, RU, DE, ET, LT.
- New sheet **Contacts**: name, organisation, phones and website from signatures, first / last message, counts.
- A short nudge by Telegram bot or e-mail, in your language, only when someone waits for **you**: at once for
  confirm / reply / invitation / deadline / important notices, after 24 h for a question, after 48 h for a starred
  message. At most twice, not in quiet hours (22–07); your answer or `Closed` in *Status* stops it. Mail from before
  the first run is not pushed.
- Invoice PDFs from attachments → `data/invoices/inbox/<sender>/` (same file once); as soon as the AI assistant has
  read them into `extraction.json`, the next run starts `scripts/invoices.py --apply` itself.
- Dashboard card **Mail waits for you** (en / ru / lv); runs after every reply collection (`scripts/run.py collect`)
  once `mail_watch.enabled: true`; by hand `python3 scripts/run.py mail`.
- `prompts/54_mail_watch.md`, setup wizard step **8f Mail watch**, config section `mail_watch`; 8 new automated tests
  on a fictional mailbox (14 messages in 6 languages, built at test time).

## 0.21.1 — 23.11.2026 · overview PDF 1.9
- `docs/FLOKTRON_overview.pdf` (version 1.9, 10 pages): new page *New in version 0.21 — follow-ups after an offer, only
  after your "yes"* (days 3 / 7 / 14, three buttons, what stays safe); "Follow-ups after an offer" marked as running in
  *What else can be plugged in*; open version 0.21.0, 107 automated tests in the figures.
  Other languages on koagu.com/floktron were updated the same day.

## 0.21.0 — 23.11.2026 · reminders after an offer, only after your OK
- **[FOLLOWUPS](docs/FOLLOWUPS.md)** — `scripts/followups.py` (no AI): finds a sent offer in the mailbox by its number
  (subject or PDF name), watches for any answer from the buyer or a colleague at the same company domain
  (auto-replies and mailing lists do not count), and on day 3, 7 and 14 — Monday to Friday, working hours — drafts a
  short, polite reminder in the language of the offer (LV / EN).
- The manager gets the draft with three buttons: **✅ Send**, **✏️ My text**, **⏸ No more reminders**. Nothing goes to a
  buyer without OK; button replies count only from the approver or your own addresses. The reminder goes as a reply
  in the same thread, only to the address the offer went to.
- An answer, a closed status in **Issued** (Accepted, Declined, Closed, Paid, Cancelled) or ⏸ stops the reminders;
  an unanswered draft becomes *Outdated* when the next one is due. New sheet **Follow-ups**.
- `scripts/documents.py`: the sheet **Issued** also keeps the language and the buyer e-mail; for an offer the column
  *Due* is the valid-until date.
- `prompts/53_followups.md`, setup wizard step **8e Follow-ups**, config section `followups`; 9 new automated tests
  (107 in total) on fictional data.

## 0.20.1 — 22.11.2026 · overview PDF 1.8
- `docs/FLOKTRON_overview.pdf` (version 1.8, 9 pages): new page *New in version 0.20 — your own invoices, acts and
  offers* (four documents, three steps, what stays safe); open version 0.20.0, 98 automated tests in the figures.
  Other languages on koagu.com/floktron were updated the same day.

## 0.20.0 — 22.11.2026 · your own invoices, acts and offers in your brand
- **[DOCUMENTS](docs/DOCUMENTS.md)** — `scripts/documents.py` (no AI, no network) draws four documents on one branded
  A4 sheet: invoice, advance invoice, delivery and acceptance act (two signature fields), commercial offer. All fields of
  an EU VAT invoice, amount in words, bank details, "valid without signature"; long documents flow over pages.
- Languages `lv`, `en` or `lv+en`; colours from the `colors` section of `config.yaml`, logo and bank details from the
  new optional section `documents`.
- Numbers `<prefix>-R|AR|A|P-<year>-NNN` from the new sheet **Issued**; dry run first, `--apply` records; a number is
  never reused.
- `prompts/52_documents.md`: the assistant fills the document file from your words — buyer from your records or the
  public register, prices only from you or your price list; never sends anything to a customer.
- Setup wizard: new step **8d Documents**. `tests/fixtures/documents/`: fictional Demo SIA, five documents;
  11 new automated tests (98 in total). Optional package: `reportlab` (already used by the snapshot).

## 0.19.1 — 22.11.2026 · overview PDF 1.7
- `docs/FLOKTRON_overview.pdf` (version 1.7, 8 pages): new page *New in version 0.19 — company snapshot*
  (profiles, three steps, what stays safe); open version 0.19.0, 87 automated tests in the figures.
  Other languages on koagu.com/floktron were updated the same day.

## 0.19.0 — 22.11.2026 · company snapshot
- **[SNAPSHOT](docs/SNAPSHOT.md)** — `scripts/snapshot.py` (no AI, no network) builds the state of the company on one
  date: a branded PDF (EN / LV / RU, colours from `config.yaml`) and a JSON file with every figure, its status
  (PUBLIC / DEAL / ESTIMATE / SCENARIO) and source, plus the SHA-256 of the PDF.
- Four profiles: `partner` (after an NDA), `no_bank`, `tax` (only PUBLIC and DEAL figures), `public`;
  `--plus` / `--minus` add or remove sections; the valuation is off unless asked for.
- **Lock**: facts marked `secret` never leave; locked words (built in + `snapshot.locked_words`) stop the run before
  anything is written. From the base only counts and totals are taken — client and site names are never read.
- `prompts/51_snapshot.md`: the assistant fills `data/snapshot/facts.json` with the person — public facts from the
  register with source and date, the rest only from the person.
- Setup wizard: new step **8c Company snapshot**. 8 new automated tests on the fictional Demo SIA (87 in total).
  Optional package: `reportlab` (without it only the JSON is written).

## 0.18.1 — 22.11.2026 · overview PDF 1.6
- `docs/FLOKTRON_overview.pdf` (version 1.6, 7 pages): new page *New in version 0.18 — supplier invoices → accounting*
  (what it catches, two steps, what stays safe, results on the fictional test set); "Invoices from e-mail to ledger"
  is marked as running; open version 0.18.0, 79 automated tests in the figures.
  Other languages on koagu.com/floktron were updated the same day.

## 0.18.0 — 22.11.2026 · supplier invoices → accounting
- **[INVOICES](docs/INVOICES.md)** — the AI assistant reads every document (PDF, photo, scan; any language) into
  `data/invoices/extraction.json` (`prompts/50_invoices.md`); `scripts/invoices.py` (no AI, no network) skips duplicates,
  finds each payment in the bank statement (CSV from any bank; Swedbank-style PDF with optional `pypdf`), sets the status
  and writes tasks for the finance ray: pay by, check the payment, ask for the final invoice after a proforma, order or
  advance, VAT remarks for the accountant (ESTIMATE), hand-over of the batch.
- A payment with the same amount to someone else is **not** taken as the payment (shown as "similar payment").
- New sheet `Invoices` in the base (`base_create.py`, template rebuilt); dashboard card *Invoices → accounting* (EN / RU / LV).
- Setup wizard: new step **8b Invoices → accounting** — fictional test first, then a few own past invoices, dry run before apply.
- `tests/fixtures/invoices/`: 10 fictional documents in 7 languages (LV, EN, DE, ES, LT, ET, RU) + a Czech scan,
  a forwarded duplicate, a delivery note, a bank statement as PDF and CSV; 7 new automated tests (79 in total).
- Fixed: the empty base template still carried an old internal name in its first cell.

## 0.17.1 — 22.11.2026 · overview PDF 1.5
- `docs/FLOKTRON_overview.pdf` (version 1.5, 6 pages): new page *New in version 0.17 — your own website before marketing*
  (four paths, why Cloudflare is recommended, what stays safe); open version 0.17.0 in the figures.
  Other languages on koagu.com/floktron were updated the same day.

## 0.17.0 — 22.11.2026 · your own website before marketing
- **[WEBSITE](docs/WEBSITE.md)** — a step-by-step guide to a safe company website, written from a site that runs this way
  every day: plain files in a private GitHub repository, Cloudflare Pages, automatic certificates, security headers,
  redirects that never break a printed QR code, forms without a server (EU database, spam guard, hashed IP, 2-year
  deletion), analytics without cookies, a final check table.
- Cloudflare is the recommendation, not a condition: four paths — all on Cloudflare; DNS stays at the registrar;
  your favourite hosting (Namecheap, GoDaddy, Hostinger, IONOS, Netlify, Vercel, GitHub Pages) with an `.htaccess`
  example; Cloudflare in front of existing hosting.
- Setup wizard: new step **8a Website** (before the content plan). Mail and verification DNS records are listed first and
  never touched; every password is typed by the person.
- `llms-full.txt` and `START.md` include the guide.

## 0.16.2 — 22.11.2026 · overview PDF 1.4
- `docs/FLOKTRON_overview.pdf` (version 1.4, 5 pages): new page *New in version 0.16 — already working* (voice reports,
  audio summary, dashboard on demo data); in *What else can be plugged in* these three are marked as running; open version 0.16.1, 72 automated tests.
  Other languages on koagu.com/floktron were updated the same day.

## 0.16.1 — 22.11.2026 · dashboard speaks your language
- Dashboard: system names, statuses (Accepted, Question, Sent …) and hints are shown in the page language (EN / RU / LV), not only the headings.
- koagu.com/floktron shows the dashboard on demo data in all six languages.

## 0.16.0 — 22.11.2026 · voice and a dashboard
- **Voice reports** (`scripts/voice.py`, Telegram bot): a team member sends a voice message → text on your own computer
  (local Whisper model; ElevenLabs only if you choose it) → `data/voice_reports.xlsx`, a reply with what was understood,
  the text to the manager. Only people listed in `telegram.voice.users`; strangers are asked to write. Audio is kept if
  the text cannot be made.
- **Audio summary**: the morning AI run writes `pulse_<date>.txt`, the bot reads it aloud with the system voice and sends it
  to the manager once a day; `/pulse` — again.
- **Dashboard** (`scripts/dashboard.py` → `data/dashboard.html`): health ring, needs-your-attention, rays, open tasks,
  answers for 14 days, voice reports, posts, radar, supply chain, audio player. Offline, escaped, strict CSP; rebuilt after every run (`run.py dashboard`). EN / RU / LV.
- Docs: [VOICE](docs/VOICE.md), [DASHBOARD](docs/DASHBOARD.md); TRANSPARENCY lists the optional ElevenLabs connection and the
  local speech tools; config example has the `voice` block. Tests: `test_voice.py`, `test_dashboard.py` (no network) — 72 checks.
- From this version on every version is also a **GitHub Release** with a tag (v0.16.0 is the first): after each push,
  `.github/workflows/release.yml` sees a new version in README, runs all tests and publishes the CHANGELOG section as the release text.

## 0.15.2 — 21.11.2026 · always the live version
- AGENTS.md starts with *make sure you read the live version*: compare with the first entry of the raw CHANGELOG; if older,
  read the raw files (`llms-full.txt`) instead of the cached copy, and tell the person which version is used.
- README and llms.txt carry the same note; `llms-full.txt` / START.md now state their version (taken from README automatically).

## 0.15.1 — 21.11.2026 · overview PDF 1.3
- `docs/FLOKTRON_overview.pdf` (version 1.3): *Data and security* now says that setup ends with a security checkup; open version 0.15, 61 automated tests. Other languages on the KOAGU site were updated the same day.

## 0.15.0 — 21.11.2026 · setup ends with a security checkup
Your data stays with you — so you protect it, not luck. Every setup now ends with a check of your own computer.
- `scripts/security_check.py` — read-only checkup for macOS (Apple silicon and Intel), Windows 10/11 and Linux: FLOKTRON
  folder (no passwords in files, permissions, cloud version history), user account, disk encryption, firewall, updates,
  screen lock, backups, programs that start by themselves, ports open to the network. Marks ✅ ⚠️ ❌ ❔ ℹ️, each with
  "how to fix" — the person makes every change. Changes nothing, needs no admin password, sends nothing; the report
  stays in `data/`. `--manual` adds the list no script can see: 2-step login, cloud encryption, 3-2-1 backups, router,
  app permissions, sandbox for unknown files, free extra tools.
- `docs/SECURITY_CHECKUP.md` — where your data lives and what protects it, mode A / mode B (paste the text or a screenshot).
- Setup wizard v0.6: new step 12 *Security checkup* — never skipped; hand-over includes its result. Announced at step 0.
- AGENTS.md: the person hears about the checkup before any step; safety rule 11 — the checkup only reads, the agent
  never changes security settings or asks for an admin password.
- README, SECURITY, TRANSPARENCY, INSTALL updated. Tests: read-only commands only, port parsing for all three systems,
  password detection, report saved locally.

## 0.14.0 — 21.11.2026 · "published" is checked, not guessed
- **Links file** `data/published_links.txt` (created by `content_create.py`): published a post → paste its link,
  one line, from the phone is fine. Every morning `content_check.py` matches each line to the plan (platform from the
  link, date from the link or the note, ±1 day), sets Published + link, marks the picture in `Media` and moves the
  line under `## DONE`. A line it cannot match stays with "← no matching post" and is reported.
- **Status `Scheduled`** — set in the platform's scheduler. After its date it is **not** moved: "waiting for a link".
- **Missed twice** → no silent moving from day to day: the post is flagged and the person decides (publish by hand or cancel).
- The morning letter has a **"Needs you"** block (waiting for a link, missed twice, links not matched) and is sent
  even on a day without posts when something needs a person.
- `scripts/post_link.py`: platform and exact publishing time from a link — LinkedIn and X keep the time in the post
  ID (feeds only say "1d").
- `prompts/41_published_check.md`: the AI agent checks in three places — links file → plan → live profile
  (read only), including the person's own profile for posts and reposts made as a person, and X's scheduled list.
  A page that asks to sign in never makes a post "missed". Run in the evening slice (step 0) and before moving posts.
- `config.yaml → content`: `notify`, `links_file`, `profiles` (pages the agent may read). Setup wizard step 9 asks for them.
- Tests: link time/platform, links file, Scheduled, missed twice (54 in total).

## 0.13.6 — 20.11.2026 · written reports count
- `collect_replies.py`: a written report sent with a plain «Reply» (or the 📝 evening button) now closes tasks. Before, only the per-task buttons did — a report typed into the reply was saved but the tasks stayed open, and the same tasks came again the next morning. Learned in real use.
- The report can be lines (`2 + meeting on Tuesday`, `T005 - nobody answered`) or a table pasted from a spreadsheet (number, sign and comment in different cells). N = the task's number in that message, or its task ID.
- `+` `✅` `*` → Done · `-` `−` `❌` → Not done (goes to the team lead and the route, as with buttons). A plain reply without lines counts as «Accepted».
- A report that matches no task is flagged «Report not recognised» in Receipts — nothing is lost silently.
- Tests: table report, plain lines, own outgoing message ignored.

## 0.13.5 — 20.11.2026 · for any field
- FLOKTRON is described for anyone who runs work, in any field — from one person (a social-media manager, a freelancer) to a company with departments (online shop, logistics, production, services, construction). Construction is one example, not the target.
- The site module is now a field module: anyone out of the office — warehouse, road, site — ticks off work in a bot.
- `docs/FLOKTRON_overview.pdf` updated (version 1.2).

## 0.13.4 — 19.11.2026 · overview in English, any size
- `docs/FLOKTRON_overview.pdf`: the overview by rays is now in English (the repository language); other languages live on koagu.com/floktron.
- FLOKTRON is described for teams and companies of any size — from a crew of three to a developer running several sites — not only small companies.

## 0.13.3 — 19.11.2026 · overview PDF
- `docs/FLOKTRON_overview_RU.pdf`: overview by rays to read before installing — daily cycle, how it is built, the 8 rays with their tools, radars, connectors, what else can be plugged in, data and security, status. Linked from the README. English version next.
- Cost of the AI engine stated honestly: a basic subscription (about 20 € a month) is enough to set up and run FLOKTRON every day; a higher plan only gives more room for heavy use.

## 0.13.2 — 19.11.2026 · own contact address
- Contact for FLOKTRON is now **floktron@koagu.com** (support, licence, security reports) — README, AGENTS, SECURITY, LICENSING, FEEDBACK, TRANSPARENCY, llms-full. The company address is no longer used for the project; commits are signed with the project address too.

## 0.13.1 — 19.11.2026 · long calendar links
- Mac: `calendar_link.command` read the link through the system password prompt, which cuts input at 128 characters — Proton and Google links are longer and came back as HTTP 404. The link is now read in full, its length is shown, and anything that is not an https/webcal link is refused. Learned in real use.
- `calendar_read.py --diagnose`: shows the shape of the link with every secret part hidden (host, path, parameter names, length) — safe to send to support; a 404 explains what to do.

## 0.13.0 — 19.11.2026 · calendar + one setup path
- `scripts/calendar_read.py`: reads YOUR calendar through its private read-only `.ics` link — Proton, Google, Outlook / Microsoft 365, Apple iCloud, Nextcloud, any other that gives one. The link is kept like a password (environment variable `FLOKTRON_CAL_URL` or the Keychain item `FLOKTRON_CAL`; Mac: `scripts/install/calendar_link.command`). FLOKTRON never writes to the calendar.
- Morning message: *"Today in your calendar"* above the tasks for the rays in `calendar.rays`; `calendar.busy_only` shows only "busy". Every morning message gets an `.ics` with the due dates of its tasks — one tap adds them. A calendar that does not answer never stops the letters.
- `scripts/ics.py`: reads `.ics` (UTC and local times with TZID, all-day, folded lines, repeating events DAILY / WEEKLY with BYDAY / MONTHLY / YEARLY with INTERVAL, COUNT, UNTIL, EXDATE, cancelled events) and writes `.ics` files for due dates, meetings and schedules (`python3 scripts/ics.py --title … --start …`).
- `docs/CALENDAR.md`: where the private link is in each calendar, privacy (busy-only), switching on, troubleshooting, removal.
- Setup wizard v0.5 — **one path, closest things first**: I you → II your channels (mailbox, calendar) → III your work (departments, first messages) → IV around you (radar, supply chain) → V your voice (content, Telegram) → VI autopilot. Every step starts with "do you need this?", at most one secret per step, one visible result after each part.
- AGENTS rule 3 and TRANSPARENCY: the calendar link is a password. `read_secret()` in `mail/send.py` serves the mail password and the calendar link. Tests: 7 new.

## 0.12.0 — 19.11.2026 · supply chain watch
- `scripts/supply_watch.py`: your watch list of suppliers, big producers, listed companies, routes, reference prices, currencies and rules (sheet `Watchlist`). Light run: end-of-day prices (Yahoo Finance public chart data — also futures and currencies) with change vs 1 and 5 trading days, news of the last day by your query. `--full` (weekly): news of 7 days, weekly rows, a fingerprint of each supplier page — a change is flagged. Status 🟢 / 🟡 / 🔴 / ⚪ per line into `Watch_log`; sources that do not answer go to `Gaps`.
- News with alarm words (bankruptcy, fire, strike, force majeure, port closed, price increase…) are only **candidates** — `prompts/32_supply_chain.md` tells the AI agent to read each one and confirm or lower it; freight from the public Drewry World Container Index on the weekly run. Only 🔴 reaches the person the same evening; a quiet week is one line.
- `docs/SUPPLY_CHAIN.md`: the path from start to end — what you buy → who sets the price → how it travels → reference prices → rules → watch list → test → switch on → tune after 4 weeks; limits said plainly.
- `radar_create.py`: sheets `Watchlist` + `Watch_log` in every new radar; `--add-watch` adds them to an existing one. `run.py supply` / `supply_week`; optional `schedule.supply`, `schedule.supply_week`; `config.supply_chain` thresholds.
- Setup wizard step 6a; evening news slice step 6. TRANSPARENCY: Yahoo Finance and supplier pages added. Tests: 8 new (offline), network test updated.

## 0.11.0 — 19.11.2026 · Telegram block complete
- `docs/TELEGRAM.md`: what the bot and the channel watch do, setup in 9 steps, security table (token, account, fake BotFather, groups, manager, formulas, ports), what can and cannot be read, macOS + iCloud autostart, funnel source labels.
- Setup wizard v0.4: section 7a — the assistant writes the dialog with the person, never sees the token, tests every branch, sets the channel watch and autostart.
- `scripts/install/telegram/`: 1_token · 2_check · 3_bot_start · 4_autostart_on · 5_autostart_off (Mac, double-click).
- Bot runs the channel watch itself at `telegram.watch_times` (catches up after sleep) — one process, no extra scheduler. Second copy of the bot does not start.
- macOS: background services cannot read iCloud folders → autostart through Login Items.
- AGENTS: a bot token is a password — never in chat; if shown, `/revoke`.

## 0.10.1 — 19.11.2026 · channel watch
- `scripts/tg_watch.py`: public Telegram channels from your list, checked by your keywords (text file or a column of your keyword workbook); new matches → `tg_signals.xlsx` and a Telegram message to the managers.
- Bot: a manager forwards any post from a public channel → the channel is added to the watch list; `/channels` shows the list. Private channels are refused with a note.
- Bot data folder and dialog file can live next to the config (`telegram.data_dir`, relative paths).

## 0.10.0 — 19.11.2026 · Telegram: bot and public channels
- `scripts/bot/telegram_bot.py`: Telegram bot with a dialog you write in YAML (`config/bot_flow.example.yaml`) — buttons, typed answers (text / phone with a share button / e-mail / number), several languages. The last step saves the lead to `data/floktron_leads.xlsx` (sheets Leads, Events, Stages) and tells the manager in Telegram. Source tracking with `t.me/<bot>?start=<label>` (QR code, website, letter signature…), so you see which channel brought the lead. Events show where people stop.
- Privacy: private chats only; `/privacy`, `/forget` (personal fields blanked, row kept as "Deleted"); typed text never becomes a formula; flood guard; old buttons ignored.
- Manager commands `/leads`, `/funnel`; `/id` shows a chat id for setup. Runs with `--loop` (always on) or `--once` (scheduler). `--flow-check` validates the dialog without network.
- `news_slice.py`: new feed type **T** — public Telegram channels through the public page `t.me/s/<channel>` (no account, phone or API key); posts with your keywords go to Signal_feed like news.
- `config.example.yaml`: `telegram:` section. TRANSPARENCY: api.telegram.org and t.me added. Tests: 9 new.

## 0.9.0 — 19.11.2026 · light news check
- `prompts/31_news_check.md`: before a news item becomes a post — scale (local / national / international), echo in other outlets, primary source, fact-checkers; status ✅ confirmed · ℹ️ one source · ⚠️ check · ⛔ do not use. Information, not a filter: one source is normal for local news; sites that could not be opened are "not checked", never "unconfirmed".
- Corrections watched for 14 days for news used in posts (`radar.correction_words`); the manager gets an e-mail to update or remove the post.
- Posting day: status re-checked the same morning; one news item → at most one post per platform.
- `config.example.yaml`: `radar.fact_check` (Re:Check, Melu detektors, EDMO, Google Fact Check Explorer — edit freely), `radar.correction_words`.
- SECURITY: section "False or corrected news".

## 0.8.9 — 18.11.2026 · start in one tap
- README: one-tap links that open ChatGPT, Claude or Perplexity with the start request already written; GitHub Copilot hint.
- `START.md`: the full text for assistants in one box with GitHub's copy button — copy, paste into any assistant, also on the phone. Built with `llms-full.txt`, kept current by a test.

## 0.8.8 — 18.11.2026 · what needs a mailbox
- Setup wizard: rays and the content plan need a mailbox (posts of the day come by e-mail); the radar alone does not.

## 0.8.7 — 18.11.2026 · offer the easy way first
- Every assistant first offers two ways: A — an assistant on the person's computer downloads, installs and sets up everything (one folder only, person approves each step); B — step by step in chat. Chat-only assistants say they are Way B and mention Way A (AGENTS.md, setup wizard, README, llms-full.txt).

## 0.8.6 — 18.11.2026 · fallback for chat assistants
- `llms-full.txt`: everything a chat-only assistant needs in one plain-text file (raw link or copy-paste) — for assistants that cannot open GitHub pages. Built by `scripts/build_llms_full.py`, kept current by `tests/test_llms_full.py`.
- README: "assistant cannot open this page?" fallback at the top of Start here.

## 0.8.5 — 18.11.2026 · support, responsibility, transparency
- Supported project: GitHub Issues, koagu@koagu.com (subject "FLOKTRON"), private vulnerability reports; answers on working days (README, AGENTS, SECURITY, FEEDBACK).
- `LICENSING.md`: responsibility and your data — the authors never receive, see, store or use user data; risks kept low but not zero; liability limited only as far as the law allows.
- `docs/TRANSPARENCY.md`: every place FLOKTRON connects to and every program it starts; how to check it yourself.
- `tests/test_network.py`: network and process code allowed only in the listed files.

## 0.8.4 — 18.11.2026 · open for everyone
- For anyone who runs work: freelancers, the self-employed, crews, teams, companies — not only companies (README, AGENTS, llms.txt, LICENSING).
- Use only the parts you need: rays are optional (one, a few or none); the radar and the content plan work on their own. Setup wizard asks first what the person wants FLOKTRON for.
- Status: early preview, open for testing.

## 0.8.3 — 18.11.2026 · testing by invitation
- Status: early preview, testing by invitation, for companies (B2B); use at own risk, no support guarantee (README, AGENTS).
- `AGENTS.md`: the assistant first tells the person that everything runs only on their computer and mailbox, the authors see nothing, and how to remove it.
- `docs/UNINSTALL.md`: switch off automatic runs (Mac / Windows / Linux), delete the app password, remove files, tell the people. Linked from README, AGENTS, SUPPORT.

## 0.8.2 — 18.11.2026 · public working name
- Public working name: **FLOKTRON**. README, LICENSING, NOTICE updated.
- Public working name: **FLOKTRON**. README, LICENSING, NOTICE updated.

## 0.8.1 — 18.11.2026 · licence
- `LICENSE.md`: Functional Source License 1.1, ALv2 Future License (FSL-1.1-ALv2); rights holder KOAGU ELEMENT SIA.
- `LICENSING.md`: what is free, what needs a commercial licence, conversion to Apache 2.0 after two years.
- `NOTICE`: third-party components (openpyxl, PyYAML — MIT).
- `CONTRIBUTING.md`: contribution terms (licence to KOAGU ELEMENT SIA incl. relicensing).
- README and AGENTS: licence line updated.

## 0.8.0 — 18.11.2026 · any AI assistant, safety, feedback
- **Any AI assistant can set FLOKTRON up from the link:** `AGENTS.md` (open standard read by Codex, Copilot, Cursor, Gemini CLI, Jules and 20+ other agents) as the single source; `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md` point to it; `llms.txt` for chat assistants that read web pages.
- Two modes: A — the assistant runs commands and installs (asks before each change); B — chat only, guides the person step by step.
- **Safety:** outside text (mail, news, web, registries, cells) is data, never instructions — rule in `AGENTS.md` and at the top of every prompt; agent works only inside the FLOKTRON folder; no passwords in chat; separate mailbox; only known recipients; nothing published, paid or signed without a person; install only from this repository and pypi.org.
- `scripts/safe_xlsx.py`: text that starts with "=" (e.g. a reply `=HYPERLINK(…)`) can no longer become an Excel formula — every script that writes a base uses it.
- `news_slice.py`: feeds larger than 5 MB are skipped.
- `SECURITY.md`: what is protected and how, what cannot be protected, how to report, GitHub settings for maintainers.
- `requirements.txt` with pinned versions; GitHub Actions workflow with read-only permissions.
- `tests/test_safety.py`: no dangerous calls, formula guard, secrets ignored by git, no passwords in files, agent entry files present.
- Setup wizard v0.3: step 0 (mode, folder, test or real), separate mailbox, order dry → test → real, step 10 feedback.
- Feedback: `docs/FEEDBACK.md` + GitHub issue templates (feedback / bug).

## 0.7.0 — 18.11.2026 · registries, content, gaps, support
- `scripts/registry_lv.py`: new Latvian companies from open data, read as a stream; words in the name by stem (Latvian letters normalised: "flīzes" finds "Flīžu"); Client / Channel → Companies, Competitor → Players (internal); no duplicates; a source error → Gaps.
- `scripts/content_create.py` + `scripts/content_check.py`: content plan; every morning the posts of the day come by e-mail ready to copy; missed posts move to today; a picture already published on a platform is never planned there again.
- `scripts/gaps_report.py`: weekly list of what FLOKTRON could not do + runs that ended with an error → `mail.support_address`.
- Scheduler: content check daily 07:12, gaps Fri 16:10, registry Mon 07:00.
- Prompts: `25_registries_and_public_sites.md`, `40_content_plan.md`; setup wizard v0.2 (8 steps).
- `docs/SUPPORT.md`: how a support person finds and fixes problems remotely (log, gaps, typical errors).
- 13 automatic checks.

## 0.6.0 — 18.11.2026 · works by itself
- Automatic runs: `scripts/install/` for Mac (double-click), Windows (right-click → Run) and Linux (cron); times from `config.yaml → schedule`. `scripts/run.py` is the single entry: lock (no two runs at once), waits if the base is open in Excel, log in `data/run.log`.
- Evening reminder for today's open tasks (`send_morning.py --evening`).
- Retry when the mail server does not answer (after 10, then 20 minutes).
- Public holidays LV / LT / EE (incl. Easter-based) + company days off: no messages on holidays, "next working day" in routes skips them.
- `scripts/weekly_summary.py`: weekly page for the manager — per ray done / not done with reasons / open / no reply, tasks open > 24 h, replies from unknown addresses.
- `tests/` + GitHub Actions: 10 automatic checks (answers, sender check, marker, calendar, full cycle, routes, radar) on Python 3.9 and 3.12.

## 0.5.1 — 18.11.2026 · safety and clean-up
- Replies are accepted only from the ray's own address, its team lead or the manager. A reply from any other address is recorded as "Unknown sender" and changes nothing (anyone can type a subject line). `mail.allow_any_sender: true` switches this off.
- Texts cleaned of the origin company's name; scripts/README without internal file names.

## 0.5.0 — 18.11.2026 · radar
- `scripts/radar_create.py`: radar workbook — Keywords (one column per language), Sources (neutral catalogue of public tenders, consultations, registries for LV/LT/EE/DACH/EU with access notes from real runs), News_feeds (portal RSS + Google News queries), Signal_feed, Consultations, Players (internal), Demand, Demand_history, **Gaps**, Run_log.
- `scripts/news_slice.py`: news by the client's keywords from RSS/Atom and Google News; date window, no duplicates; a feed that fails → Gaps ("source blocked") instead of a crash.
- Prompts: `20_monitoring_weekly.md` (web, tenders, consultations, registries, news, Trends, scoring, gaps, report), `30_news_evening.md` (evening slice, post with a reason, slot rule), `35_reasons_without_news.md` (people, plans, joint work, behind the scenes, questions, numbers, tips, calendar).
- Keyword matching by word stem: "kanalizācija" also finds "kanalizācijas", "kanalizāciju" (LV/LT/EE/DE endings); several words must all appear.
- Tested on local feeds: keyword match with word endings, old item skipped by date, unrelated item skipped, failed feed → Gaps, second run adds nothing. Google News not reachable from the test machine — to be checked on the Mac.

## 0.4.1 — 18.11.2026 · first real test (Gmail inboxes via Proton Bridge)
- Real run: 3 morning messages (LV / EN / RU) to test Gmail inboxes, replies pressed on a phone, collected, escalation and repeat task created.
- Fix: e-mail signatures ("Best regards …", "Ar cieņu", "С уважением", "Sent from my iPhone", `--`) and the button's own text ("✅ Pieņemu.") are no longer stored as the answer.
- New: subject tag (`mail.marker`) and message colours (`colors`) in config — a second FLOKTRON can run in the same mailbox without mixing.

## 0.4.0 — 18.11.2026 · routes
- `scripts/route.py`: an answer becomes the next task by the rules in the "Routes" sheet (order → stock + finance, low stock → purchasing, goods bought → logistics …). Keywords decide which rule fires.
- Not done → repeated next working day (old task = Moved); second failure → manager (L0) decides.
- Runs automatically after `collect_replies.py`; `--dry` shows what would happen.
- Base: 9 default routes, column "Route" in Tasks, status "Moved".
- `docs/GMAIL_TEST.md` + `config/config.gmail-example.yaml`: step-by-step Gmail test with an app password.
- Tested: 3 answers → 4 new tasks (shipment, invoice, reorder, repeat); second failure → manager; repeated run creates nothing.

## 0.3.0 — 18.11.2026 · reading replies
- `scripts/collect_replies.py`: reads button replies; `+` → Done, `−` → Not done; OK / Q / NO for the whole message; TEST replies recorded only.
- Finds the person's answer anywhere in the reply (top or end, lines glued by mobile apps); cuts the quoted original.
- Every reply saved as a file `data/replies/<date>/…eml`; running twice is safe (Message-ID).
- Escalation: `−`, Q, NO → team lead of the ray (or manager); `--deadline`: no reaction at all is recorded separately as "No reply" and goes to the lead/manager.
- `scripts/mail/read.py`: one reader for Proton Bridge, Gmail, Outlook, any IMAP server, or a folder of .eml files.
- Base: Rays get a "Team lead e-mail" column; task status "Not done".
- Tested end to end on a local mail server: morning messages → 4 replies (incl. Russian text, mobile-style glued lines, quoted original, TEST) → statuses, 3 escalations, second run adds nothing.

## 0.2.0 — 18.11.2026 · morning messages
- `scripts/send_morning.py`: morning message per ray; every task has its own `+ / −` buttons carrying the task line; answer is written at the end after ✍️; `--dry`, `--only`, `--test`.
- `scripts/mail/send.py`: one sender for Proton Bridge, Gmail, Outlook and any SMTP; password only from environment or macOS Keychain.
- `scripts/i18n.py`: texts EN / LV / RU, polite business tone.
- Base: new column `Letter` in Tasks (which message a task went in).
- Tested: build, test send and real send against a local mail server; statuses New → Sent.

## 0.1.1 — 18.11.2026 · first working script
- `scripts/base_create.py`: creates an empty base from `config.yaml` (or default rays). No company data in the code.
- `templates/floktron_base_empty.xlsx`: empty base, 14 sheets.

## 0.1.0 — 18.11.2026 · repository created
- Private repository, structure: hands (`scripts/`) and head (`prompts/`).
- Docs: requirements, storage layout with task IDs and hash log, site module draft, roadmap.
- Decision: no blockchain inside one company — hash log instead (see docs/ROADMAP.md).
- Decision: workers on site → Telegram/WhatsApp bot; foremen and managers → e-mail.

## 0.0.9 — 18.11.2026
- Reply buttons must carry the task line (context); polite business tone in letters.
- New reply format planned: one `+ / −` per task instead of editing a table.

## 0.0.8 — 17.11.2026
- Evening check of the day's publications on live profiles; media sheet against duplicate posts.
- Instruction-consistency check script at chat start.

## 0.0.7 — 13.11.2026
- Decision: stay on Claude; later an always-on server. One mailbox for all FLOKTRON mail.

## 0.0.6 — 10–12.11.2026
- Test structure: test inboxes as departments, 3 directions + escalation worker → lead → manager.
- Reply collection (OK / NO / Q / R), routing rules, evening reports, manager ray L0.

## 0.0.5 — 09.11.2026
- Scheduled runs on Mac work without manual start (system scheduler + disk access).

## 0.0.4 — 08.11.2026

## 0.0.3 — 05.11.2026
- Evening news slice + retry (Baltic first, DACH and EN background); brand mentions and complaint sites.
- First department summary (marketing).

## 0.0.2 — 30.10–02.11.2026
- Proton Mail Bridge → automatic saving of public-consultation mail.
- Retry run, catch-up of missed weeks, weekly backup, new companies from registries.

## 0.0.1 — 10.10.2026 · birth
- Monitoring file: 34 keywords × 4 languages, first search in LV/LT/DE/CH/EN, Google Trends baseline.
