# Team chat — what is kept, what is logged, and for how long

This page is a statement you can check. Every line of the tables below is tied to a place in the code
(`scripts/team_chat.py`, `scripts/channels_web.py`) and to an automatic test (`tests/test_team_chat.py`, fictional
company, runs on every change). How the chat works: [TEAM_CHAT.md](TEAM_CHAT.md).

## The statement

The team chat is a working tool of a company: tasks, reports from a site, photos, answers. It is not a social
network and not an advertising platform.

1. **Everything is kept on the company's own computer.** The FLOKTRON project runs no server that your
   messages pass through and holds no copy of your data.
2. **There is no message log.** The program writes no log line about a single message, file, forward or deletion:
   no text, no «who to whom», no time.
3. **Addresses and device «fingerprints» are not collected.** No analytics, counters, advertising or outside scripts.
   The web server keeps no request log.
4. **Everything has a time limit.** Work messages — 30 days, messages with files — 90 days, private ones — 7 days.
   The limits are settings. After the limit the record is erased from the base with its place overwritten, and its
   files are deleted.
5. **Private conversations are encrypted on the two people's devices.** The company's computer keeps only a sealed
   envelope and has no keys. The manager sees that a conversation is going on, never what is said.
6. **You can check it yourself.** The code is open; each claim here points to the code and to a test.

**FLOKTRON is software a company runs on its own computer for its own internal work.** SIA KOAGU ELEMENT does not
provide a communication service: it does not carry, relay or store anyone's messages. The company that installs
FLOKTRON decides what is kept and for how long, is responsible for that data, and tells its own people about it —
this page is written so it can be handed to them as it is.

## 1. What is kept and for how long

Since 1.1.8 the text of work messages, the files, receipts, site records and hour marks are written to the disk
encrypted — what exactly, where the key is and what this does not do: [DATA_AT_REST.md](DATA_AT_REST.md).

| What | Where | How long | Who can read it | In the code |
|---|---|---|---|---|
| Work messages (whole team, a crew or department, about a task): text, author, time | one SQLite base on the company's computer, outside any synced cloud folder, file mode 0600 | 30 days (`keep_days`) | the people of the conversation; the manager | table `msg`, `purge()` |
| Photos and pdf of work messages (location and other hidden fields are cut out of photos) | the same folder, `files/`, random names, mode 0600 | 90 days (`file_days`) | whoever sees the conversation | table `att`, `upload()`, `file_get()` |
| Voice messages of work conversations (recorded on the page, up to 2 minutes; no speech recognition) | the same folder, `files/`, as a sound file | 30 days (`keep_days`), like a text message | whoever sees the conversation | `upload()`, `sniff()`, `purge()` |
| Private messages and files (voice messages too) | the same place, sealed only | 7 days by default; the two people choose 1 / 7 / 30 (`dm_days`) | only the two people, on their own devices | `post_e2e()`, `_env_check()`, `set_ttl()` |
| Strict mode of a private conversation | one flag on the conversation (on / off) and a service line saying who switched it | lives with the conversation | the two people | `set_strict()`; the blur and the signature are drawn on the device — `STRICT_JS` sends nothing |
| The list of conversations: kind, title, the two people of a private one; since 0.99.45 when the manager put it into the archive and who | the same base | while the conversation exists | the program; the manager sees the archive — names and dates, never the text | table `conv`, `arch_set()`, `arch_list()` |
| «Read up to message No.» | the same base | while the conversation exists | the program (the «new» counter); since 0.57 in WORK conversations the members see «👁 seen: …» from the same mark — in private ones nobody | table `seen`, `seen_state()` |
| «Opened the task» (0.57): the task key, who, when their page first showed it. No text | the same base | 90 days | whoever gave the task (in its status) and the office dashboard (number and first names — «not opened 2 h») | table `opened`, `mark_opened()`, `not_opened()` |
| «👁 Seen» on a task (0.99.66): the task key, who pressed, when. No text | the same base | 90 days | whoever gave the task (in its status: «👁 seen 10:20») | table `taskseen`, `task_seen()`, `task_mine()` |
| A private message waits for the recipient to open the app (0.99.90): who reminded whom and when. No text — the text stays on the sender's phone | the same base | until the recipient opens the page or is erased | nobody (it limits reminders to one in 6 hours per pair) | table `dmwait`, `wake()`, `register_key()` |
| From which message a person added to the team counts «new» in the shared conversations (0.99.90): the number of the last message at the moment of adding. No text | the same base | until the person is deleted for good | nobody (it only sets the counter) | table `joined`, `fresh()` in `scripts/team_chat.py` |
| Public keys of devices for private conversations, with a device name like «iPhone» | the same base | until the device is replaced (5 per person) | the program; a private key never leaves its device | table `dkey`, `register_key()`; deleted at once when the person is switched off or taken out on the desk, and once an hour for anyone no longer in the company (0.99.45, `forget()`, `_tidy_gone()`) |
| The changing public key of a device, its number, time and signature, and the public signing key | the same base | until the next change (every 7 days); together with the device | the program; the private keys never leave the device, the old one is erased there | table `dwk`, `week_key()` |
| «This message became a task»: who gave it, to whom, the due day | the same base | together with the message | the people of the conversation | table `task`, `make_task()` |
| Reactions to messages: who, to which message, one of six emoji, time. In a private conversation — only a sealed envelope: the computer does not know which emoji | the same base | together with the message | the people of the conversation; in a private one — only the two | table `react`, `react()`, `reactions()` |
| Urgent messages: which message, who sent it, to whom, when, whether «Seen» was pressed and when, whether a reminder went out and to whom it was passed up. **Never the text.** The reminder and the line that goes up are one line in the person's task list («who is waiting, since when»), also without the text | the same base | together with the message | the people of the conversation (in a private one — only the two); the person it was passed up to gets one line «has not seen an urgent message», without the text | table `urgent`, `urgent()`, `urgent_seen()`, `tick()` |
| «Needs an answer»: which message, who asked, who it is with now, since when, to whom it was passed up, who closed it and when. **Never the text.** The line the person above gets says who is waiting and in which conversation, also without the text | the same base | together with the message | the people of the conversation | table `question`, `ask()`, `answer()`, `pass_up()`, `qtick()` |
| The review of the work (0.99.16, off by default): which task, which round, its state (to check · accepted · redo), who checked, when, the reason as the checker wrote it, when it was answered; since when the review runs and the day of the last week message. **Never a grade of a person** — the week message counts tasks per conversation | the same base | together with the task: until the chat is cleaned | the one who gave the task and the person who does it; the managers get the weekly counts per crew | table `review`, table `rvmeta`, `rtick()`, `crew_week()` |
| Each person's own notification settings: which conversations do not notify, quiet hours, «quiet» until when, whose messages notify | the same base | until the person changes them | the program | table `prefs`, `set_prefs()` |
| Devices that asked for system notifications: the address the device's own browser gave for them and the device's two public values a notification is sealed with | the same base; the sender's own key is one file next to it, `push_key.json`, mode 0600, made when the first device asks | until the person's device unsubscribes (5 devices per person) | the program | table `push`, `push_sub()`, `scripts/web_push.py` |
| The number of invoices and tasks that came to a person since they last opened their page (0.77.1): who and how many. No text, no name, no sum | the same base | until the person opens their page `/m` | the program (the number on the app icon) | table `box`, `box_add()`, `box_clear()`; `tests/test_app_icon.py` |
| Deletion journal: who, when, in which conversation, how many messages. **Never the text** | the same base | 365 days (`log_days`) | the manager (through the base) | table `dellog`, `delete()`, `clear()`, `purge()`, `arch_purge()`, `forget()` |
| A voice or video call between the two people of a private conversation (0.90, only if the company switched calls on) | nothing but one service line in that conversation: «📞 Call · 2:15», «📞 Missed call from …», «📞 Call declined», «📞 The call did not connect» (📹 for video). The invitation and the connection data live in the memory of the page server while the call lasts | the line lives as long as the messages of that conversation | the two people | `scripts/team_calls.py`, `_line()`; test «nothing but a service line» |

There are no other tables (test «statement tables»).


## 2. What goes into the program's log

| Event | What the line holds |
|---|---|
| A message, a file, a voice message, a forward, a reaction, an urgent mark, «Seen», a question, an answer, a change of notification settings, a notification to a device, a reminder, a deletion, clearing a conversation | **nothing — no line is written** |
| A message is made into a task | the task itself goes to the person's task list, like any other task; the chat adds no log line |
| A new device for private conversations | a service line inside that private conversation («a new device: iPhone»); no log line |
| Automatic deletion by time limit | one line in the deletion journal: how many, not which |

## 3. What does not exist at all

| Claim | How to check |
|---|---|
| No request log of the web server | `log_message` of the server is empty; test «server writes nothing about requests» |
| The chat does not read or store the browser name or the address | the module never reads the browser header; the address is used once — to tell «this computer» from the internet; test «nothing is logged and nothing goes out» |
| No analytics, counters, outside scripts or fonts | the page policy `default-src 'none'; connect-src 'self'`; the same test |
| A push notification has no message text | it is one fixed line: «New message», «💬 New in the team chat», «🔴 Urgent — open the team chat» (1.0.8: on a person's own device the urgent line names the sender — «🔴 Urgent from Anna — open the conversation» — and nothing else; `channels.chat.urgent.sender_in_push: false` turns the name off; the ntfy line never has it), «❓ Your answer is awaited in the team chat», «🧾 A new invoice is waiting to be read», «📌 A new task is waiting for your answer» (0.77.1), «📣 No posts for a while — anything to share?» (0.78), or the test line a person sends to their own device; tests «push has no name and no text», «urgent who may», «device notification has no name and no text». A reaction sends no push at all |
| Nothing is sent to a device that did not ask | a person turns notifications on themselves, on their own device; only the delivery services of browsers are accepted as an address, any other is refused; `device_push: false` turns it off for the whole company; the same test |
| A call is not recorded and its sound and picture never pass through the company's computer | they go between the two browsers, sealed by the browsers themselves (WebRTC, DTLS-SRTP); the computer only passes the invitation and the connection data. There is no table of calls, no log line, no browser name. `team_calls.py` holds no code that could save sound; tests in `tests/test_team_calls.py` |
| A voice message is not turned into text and goes nowhere else | there is no speech recognition; the recording goes from the page to the company's computer and stays there; test «voice message» |
| Emoji are the phone's or computer's own | the six reactions and the emoji panel are plain characters; no pictures, fonts or libraries are loaded; test «reactions on the page» |
| Plain text into a private conversation is not accepted | the server refuses it; tests «private …» |
| The phone keeps no copy of the talk | the page forbids caching (`no-store`); only the key for private conversations stays on the device |
| The dashboard on the office computer shows no message text | conversation titles and counters only; test «dashboard block» |

## 4. The limits, honestly

| What | How it really is |
|---|---|
| Sign-in protection (a separate module, not the chat) | remembers for each person «country · device type · browser» and the time of the first and last sign-in — to warn about a new device. The address (IP) is used only in memory to limit request rate and is not written to disk ([CHANNELS.md](CHANNELS.md)) |
| The way through the internet | the page comes from the company's computer through a protected tunnel (HTTPS). The tunnel operator can technically see work messages on the way; private ones are sealed on the devices, which protects them from reading on the way, but the page code also comes through the tunnel, so not from an operator who changes it. With the optional door where HTTPS ends on the company's computer (0.52, beta, [CHANNELS](CHANNELS.md)) the operator sees only encrypted traffic, its time and size. Hence the rule: no amounts, bank details or passwords in work conversations |
| Calls (only if the company switched them on) | to find each other the two phones ask a public STUN server for their own outside address: that server and the other phone see the phone's network address. Where a direct connection is impossible a relay is needed (`turn: cloudflare`, the company's own key): the sealed stream then goes through the relay's operator, who cannot open it but sees that a call is going on, between which addresses and how long. Restarting the page ends the calls in progress. One to one only |
| System notifications on a device (only if the person turns them on) | to wake a closed app the notification has to pass through the delivery service of that device's browser — there is no other way. It is sealed for the device: the service sees that something went to this device and when, not what is in it. Inside are only the kind (a message, a question, urgent), a number for the app icon and one fixed line |
| A voice message in a work conversation | it is kept as a sound file on the company's computer, like a work text — not sealed. In a private conversation it is sealed on the phone like any private file |
| The page itself | it is served by the company's computer. End-to-end encryption does not protect against someone who changes the program on that computer |
| Backups | if the company's computer makes disk backups, a deleted message lives in the backup until the backup's own time limit. The company sets that limit |
| A message that became a task | the task text (up to 300 characters) moves to the task list and lives by the rules of tasks, not of the chat |
| A new device | private messages written before it was added do not open on it |
| Disk encryption | the base is protected by file permissions; against a stolen computer protects the operating system's disk encryption — the company turns it on |
| Keeping a conversation longer | whoever needs it saves it themselves (a screenshot, forwarding into a task). The program keeps nothing «just in case» |

## 4a. The conversation of a site (0.49)

If the company turns on sites ([SITES.md](SITES.md), off by default), the crew conversation that belongs to a site is
kept longer than the limits above: during the building, during the warranty, and 12 more months after the final
acceptance act. After that it is deleted as a whole, with a line in the deletion journal (who, when, how many —
never the text). Every other conversation keeps its usual limit. The page «🏗 Sites» shows each person the date
until which the conversation of their site is kept. For a vehicle added as a site (0.85) the same base keeps its
plate, model and the dates its documents end, as a person typed them — nothing is asked from any registry.


## 4b. Receipts (1.0)

If the company turns on receipts ([RECEIPTS.md](RECEIPTS.md), off by default), each receipt a person hands in is one
row (who, the day, the amount, what for, where it belongs, the steps it went through) and one photo without EXIF, in
`~/.floktron/receipts` (or `channels.receipts.dir`). FLOKTRON never deletes them: how long accounting documents are
kept is set by the law of your country. A notification about a receipt carries no amount.

## 4b. Partners and the company profile (0.51)

The desk keeps the manager's notes (0.62, [DASHBOARD.md](DASHBOARD.md)) in `data/notes/`: `notes.json` — the notes in
use (text, title, where it came from, the «To» of a draft, #tags, times), at most 500; `archive/<year>.jsonl` — notes not
opened for 90 days and those moved by hand; «🗑 delete» (0.65, on any note, in use or in the archive) removes the note
and every line of it from these files — nothing of the text is kept. Texts never go into
the dashboard file or anywhere else; only with `notes.translate: deepl` the text of one note goes to that service when
the manager presses «Translate».

«🎙 Meetings» (0.73, [MEETING_NOTES.md](MEETING_NOTES.md), off by default) keeps each meeting in
`data/meeting_notes/<id>/meeting.json`: title, time, platform, the transcript and chat lines, the result, tasks and
comments; `state.json` — checksums of the files already taken; `calendar_seen.json` — title, start and end of calendar
meetings of the last 30 days. The transcript lines are deleted by themselves after `meeting_notes.keep_days` (default
90); «🗑 Delete for good» removes the meeting's folder. The source files in your Zoom folder or the inbox are only read.

**Who can read these files (0.67).** On macOS and Linux every FLOKTRON run makes `data/` 0700 and
`config/config.yaml` 0600, and new files are created for the owner only (umask 077) — another user account on the same
computer cannot list or open them. On Windows, once, `data\` and `config\` keep only you, SYSTEM and Administrators
(`icacls`, marker `data\.private_acl`; `scripts/private_files.py`). `data/run.log` gets the jobs' output with e-mail
addresses, phones, IBANs, card numbers and personal codes shortened and page keys hidden (`run.py` `mask_log`).

What a person writes about themselves in «👤 About me» (0.99.90, [TEAM.md](TEAM.md)) is in `data/profiles.json`: the
name everyone sees, how to address them, position, work phone and e-mail, a few lines, trades, licences, hobbies. The
photo is a JPEG in `data/profile_photos/` (256 px, 90 KB at most; the file is named by a fingerprint of the person's
id). Both are removed when the person's data is erased. A card file («📤 Take my card») is made on request and handed
to the person's own browser — it is not kept and is sent nowhere.

People added on the desk with «👥 Team» (0.65, [TEAM.md](TEAM.md)) are in `data/team.json` (mode 0600): name, role,
team, reports to, phone, e-mail, the @username for the bot, a note, work time yes / no, the invite code and its date; the
previous version is `data/team.json.bak`. `data/team.log` has one line per change with the person's id only — never a
phone, an e-mail or a name. Since 1.0.9 `data/journal.jsonl` (mode 0600) has one line for each accounting action — a document opened, a table or a month pack downloaded, an assistant refused an old document — with the person's id and the id of the document, never an amount; the manager reads it on «📜 Journal of actions» ([JOURNAL.md](JOURNAL.md)). Since 0.91 `team.json` and `debuggers.json` are sealed: `data/rights_journal.jsonl`
(file, fingerprint, ids and field names of what changed — no names, no contacts) and `data/rights_backups/` (the last
30 sealed contents of each, mode 0600) — [CORE_GUARD.md](CORE_GUARD.md). «Switch off (to the archive)» (0.98) moves the person's record inside the same sealed `team.json` from `people` to `archive` (name, role,
team, contacts, note, the date — without the invite, the bot link and the unfinished confirmations), and removes them from work time and the unused invite;
«Delete for good» removes the record from the archive. It stays there until the manager deletes it.

If the company adds a connection ([CONNECTIONS.md](CONNECTIONS.md), none by default), `data/connections/` holds the
white list with rights and answers (`connections.json`, mode 0600), the journal of exchanges (`journal.jsonl`: time,
connection, what, rows, SHA-256 — never the data itself), the packages made for each program (`out/`), the answer
files a program sent back (`in/`) and the lines waiting for your ✅ / ⛔ (`quarantine.json`, 0.60). Nothing is
sent anywhere by FLOKTRON; delete a package folder once it is handed over if you do not want to keep a copy.

If the company turns on partners ([PARTNERS.md](PARTNERS.md), off by default), one file `partners.json` (mode 0600,
default `~/.floktron/partners`) keeps the business card of each linked company as it was last read, the keys (those
others use to read us — only as SHA-256), investor links (SHA-256, the ticks, the closing date, how many times
opened) and our open-data facts with their date. No person's data and no message text. Closing a link deletes it
from the file at once; the partner's key stops working. The cards travel through the tunnel of each company, as the task
page does: where HTTPS ends at the tunnel operator, the operator can technically see them on the way.

If the company turns on partner letters ([PARTNER_MAIL.md](PARTNER_MAIL.md), 0.74, a test, off by default),
`data/partner_mail/` holds `partners.json` (0600: partner address, name, status, ticks, running numbers — never a
key: the keys of the pair are in the system store), the letters as sent and received (`archive/PM-…/*.eml`), the journal
(`journal.jsonl`: time, pair, kind, number, subject up to 120 characters, file, SHA-256, each line chained to the one
before) and the letters of a dry run (`outbox/`). The letters travel as ordinary e-mail through the company's own
mailbox; nothing goes to FLOKTRON or SIA KOAGU ELEMENT. `python3 scripts/partner_mail.py verify` checks the chain and
every archived letter.

## 5. Check it yourself

```
python3 -m pytest tests/test_team_chat.py -q      # every check of this page, a fictional company (TEST · FICTIONAL)
python3 scripts/team_chat.py                      # where the base is, who has which role
python3 scripts/team_chat.py purge                # delete everything older than its limit right now
sqlite3 ~/.floktron/team_chat/chat.db ".tables"   # twenty tables: conv msg seen dellog att task dkey dwk react urgent prefs question push opened box review rvmeta taskseen dmwait joined
```

## 6. Why these numbers

The limits are defaults; change them in `config.yaml` → `channels.chat`.

- The law sets no fixed period for a work chat: keep data no longer than the purpose needs, and be able to say why.
- One year for the deletion journal is a common choice for an activity journal: long enough to answer «who cleared
  this and when», short enough to justify. If your company falls under stricter security rules (for example as a
  provider of essential or important services), set `log_days` to what those rules ask.
- Accounting and personnel retention periods (years) are about accounting documents and personnel files, not about a
  work chat. A document that must be kept belongs in your document system, not in a conversation.
