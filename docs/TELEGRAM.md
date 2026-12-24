# Telegram — a bot that turns chats into leads, and a watch on public channels

Two optional parts. Both run on your own computer; nothing goes through the FLOKTRON project.

| Part | What you get | File |
|---|---|---|
| **Bot** | People open your bot, answer a few questions with buttons (what they need → company / crew / private → contacts). Each finished dialog is a lead in `floktron_leads.xlsx` and a Telegram message to you. | `scripts/bot/telegram_bot.py` |
| **Channel watch** | Public Telegram channels you choose are checked by your keywords at set times. Matches come to you in Telegram and go to `tg_signals.xlsx`. | `scripts/tg_watch.py` (run by the bot) |

## How setup goes (your AI assistant leads, you decide)
1. **Goal.** What should the bot do: take requests, orders, support questions, send you reports — or only watch channels?
2. **Dialog.** The assistant writes `config/bot_flow.yaml` from your answers: questions, buttons, branches (e.g. company / private), languages. It checks the file without internet: `python3 scripts/bot/telegram_bot.py --flow-check`. You read every text.
3. **Create the bot — you, in Telegram.** Search **@BotFather** — only the one with the blue check mark and exactly this name. `/newbot` → name → username ending in `bot`. Then `/setjoingroups` → **Disable**, `/setdescription`, `/setabouttext`, `/setcommands`.
4. **Token — you, never in chat.** BotFather gives a token (the key to your bot). Any computer:
   `python3 scripts/bot/telegram_bot.py --set-token` — paste it (nothing is shown); it goes into the system store
   (macOS Keychain; Windows Credential Manager or Linux Secret Service through the package `keyring`, Linux `secret-tool`)
   and is checked with Telegram. Mac: double-clicking `scripts/install/telegram/1_token.command` does the same. A server
   without a store: environment variable `FLOKTRON_TG_TOKEN`. Do not paste the token into any chat, file, e-mail or screenshot.
5. **Check:** `2_check.command` (or `python3 scripts/bot/telegram_bot.py --check`) → `OK — bot @…`.
6. **You become the manager.** Start the bot, open it in Telegram, send `/id`, put the number into `telegram.manager_chat_ids`, restart the bot.
7. **Test every branch** together with the assistant: each finished dialog must arrive to you and appear in `floktron_leads.xlsx`.
8. **Autostart:** `4_autostart_on.command` (Mac) — see "macOS and iCloud" below.
9. **Channels:** forward the bot any post from a public channel → it is added to the watch list (`/channels` shows the list). Times: `telegram.watch_times`, e.g. `["07:05", "18:40"]`.

## Who the bot talks to (0.38)
`telegram.strangers: ignore` (the default): the bot answers **only the team** — `manager_chat_ids`, `team_chat_ids`,
voice users and people who joined with a valid invite link. Anyone else gets no answer, no dialog, no buttons, and
nothing about them is kept (only a count per day in the log, no names, no text). `/id` answers a stranger only while
`manager_chat_ids` is still empty — for your first setup.
`telegram.strangers: dialog` switches the client dialog (leads) on for strangers. Leads are personal data: switch it on
only when you need it, and keep `/privacy` and `/forget` texts in your dialog.

## Tasks: yes / no
Your own chat with the bot is a work chat. The manager (`manager_chat_ids`), the team (`team_chat_ids`) and voice users
**never get the client dialog**: free text and `/start` give a short help, no lead is made. `/client` shows the dialog to try it.

One task = one message with two buttons — mail waiting for you ([Mail watch](MAIL_WATCH.md)), a new prospect
([Prospects](PROSPECTS.md), top 3 only), a card payment without a document ([Gateways](GATEWAYS.md)):

```
📬 Mail · Demo Partner SIA
«Offer for site 7?» · 19.11
waiting 6 d.
[✅ Answered] [⛔ Not needed]
```

- A press → the message turns into `✅ Closed · 25.11 10:31` (buttons gone); the bot writes one line to
  `data/task_actions.jsonl`; the script of that task moves it into its sheet on its next run.
- **Reply** to a task message with text (swipe → Reply) → ✅ with your comment.
- No text about sheets or columns; summaries with nothing to do come without buttons.
- Every task message works on its own, in any order: the press is answered at once, only that message is edited;
  a second press on a closed task says «already closed» and writes nothing.
- Your own words: `telegram.team_texts` (help, closed_y, closed_n, toast, toast_n, toast_already, reply_closed, already).
- Another channel for some people: with [channels](CHANNELS.md) each person chooses Telegram, their own page (an app on
  the phone) or e-mail (+ push), and the same buttons work there; if Telegram is silent, the task goes to the backup channel.

## Short messages: no names in Telegram (1.1.31)

`telegram.short_messages: true` (off by default). A notice on a locked screen is read by whoever stands next to the
phone, and Telegram keeps the chat on its servers. With this on, the managers' chat gets one line, and the text waits on
their own page `/m` ([Channels](CHANNELS.md)), behind its sign-in:

| What | In Telegram | On the page |
|---|---|---|
| A task, a mail or payment summary, a new lead, a person's voice report, a debugger's note, the departments' digest | «🔔 FLOKTRON: something new — open your page», at most once in 10 minutes | the full text and the ✅ / ⛔ buttons |
| A warning (the text starts with ⚠ ⛔ 🚨 🔴) | «⚠️ FLOKTRON: a warning — open your page», every time | the full text |
| The answer of the review «🔎 №N» | the number and «the answer is ready»; a Reply to it still goes on with that conversation | the full text |
| The morning audio summary | the same one line, no audio file; `/pulse` sends the audio when you ask | the text |
| Sign-in protection, changed rights, «allow this action?» answered in Telegram | as before, with the buttons: an answer may be needed at once. People's names become initials | — |
| «Allow this action?» answered on the page | «an action waits for your answer» | the text and the answer |

- What you ask the bot for yourself (`/who`, `/leads`, `/journal`, the answer to your own voice note) comes in full.
- The team's own messages, matches of the channel watch and technical lines (updates, backup, health) do not change.
- It works only when the page is there: `channels.enabled: true` and a person with `manager: true` who gets tasks. Without
  them the setting does nothing. If the page cannot be written, the line says so.
- What was sent before stays in the chat: clear the history in Telegram yourself.

## Work time: start, pause, end

With `worktime.enabled` the team gets three buttons under the message field: ▶ Start (with one location point when
`worktime.geo` is on) · ⏸ Pause · ⏹ End. `/hours` — my hours; `/who` — who is at work now (managers). The bot asks
«Still at work?» at `worktime.remind_at`. Details and what is kept: [WORKTIME](WORKTIME.md).

## Security
| Risk | What happens | Protection in FLOKTRON |
|---|---|---|
| Token leaks | whoever has it controls the bot and reads what people send | system store / environment variable only; never in files, code, logs, backups or chat; anything that looks like a token is hidden in the bot's output and `data/bot.log`; `--set-token` replaces it in one step (below) |
| Your Telegram account is taken over | BotFather hands over all your bots | turn on **Two-Step Verification** (cloud password), passkey, login e-mail; check **Active sessions** (below) |
| Strangers write to the bot | spam, attempts to get data or press old buttons | `strangers: ignore` — they get nothing; buttons and commands work only for the team; a button press counts only from the person in whose chat it is |
| An invite link is forwarded | a stranger joins the team | a link works once, for one person, until its date; a second person is refused and the managers are told; `/remove <chat id>` |
| A task message is forwarded | names, sums go further | `protect_content`: tasks, leads and voice notes cannot be forwarded or saved; tasks hide e-mails, phones, IBANs, card numbers, personal codes (`mask_personal`); `short_messages` keeps the text out of Telegram altogether |
| Fake BotFather | look-alike names ask for the token or money | only @BotFather with the blue check mark |
| Bot added to strange groups | spam, data collection | works only in private chats; `/setjoingroups` → Disable |
| Someone pretends to be the manager | wants to see leads | manager commands work only from `manager_chat_ids` |
| A manager wants to know the FLOKTRON version | `/version` | only from `manager_chat_ids`; a newer version is also told to them once by itself (docs/UPDATES.md) |
| A manager wants to pause security-update reminders | `/later` | 0.63, only from `manager_chat_ids`: 7 days; the dashboard line stays; after the update they stop by themselves |
| A manager wants to restart the bot (new settings in config.yaml) | `/restart` | only from `manager_chat_ids`, and only with `telegram.restart_ok: true` — set it only when the bot runs as a background service that starts it again (launchd KeepAlive, systemd `Restart=always`, a Windows task «restart on failure»); otherwise the bot would just stop. Voice notes in the queue are finished first; back in about 30 s. The same from the office computer: «🔄 Restart the bot» on the desk (0.68.3, [DASHBOARD](DASHBOARD.md)) |
| A manager wants to restart the desk away from the office computer | `/desk` | 0.82, only from `manager_chat_ids` and only with `telegram.desk_restart_ok: true`. The bot asks «Restart the desk?» — «Yes» leaves one file `data/desk_restart.request`; the running desk ([DASHBOARD](DASHBOARD.md)) takes it and starts itself again; the bot tells whether the desk took it, and withdraws the request after 2 minutes. The bot runs no command itself |
| A team member's phone number in «👥 Team» should be really theirs | the person taps «📱 Confirm my number» after Start, or sends `/phone`; for someone who joined earlier the manager presses «📱 Confirm phone» in «👥 Team» (0.89.4) and the bot sends the same request | 0.89, `telegram.phone_confirm: true`: Telegram's contact button — only the person's own contact counts (not forwarded); the bot keeps a SHA-256 fingerprint of the digits and the time, not the number; the manager gets one line «✅ <name> confirmed their phone number»; the desk shows ✅ / ⚠ another number. No SMS ([TEAM](TEAM.md)) |
| A manager wants to show a fault seen on the phone | send the bot a screenshot | 0.82, `telegram.debug_shots.enabled: true`: a photo or an image file from `manager_chat_ids` is saved to `data/debug_shots/` with the caption in `shots.jsonl`; nothing is saved from anyone else. 0.89.1 — the bot keeps the least: EXIF, the location, XMP and comments are cut from every picture; a picture sent «as a file» (the phone's original, several MB) becomes a JPEG of at most `max_px` (1600) on the long side — with Pillow if it is installed, else with `sips` on a Mac; a HEIC / WebP / GIF that nothing here can convert is not kept and the sender is asked to send it «as a photo». Pictures live `keep_days` (30) and the folder holds at most `max_mb` (300) — the oldest go first. A photo sent «as a photo» is already small and without EXIF (Telegram does that). The bot never reads what the picture shows. 0.99.81, `telegram.debug_shots.video: true` (off by default) — a short video (a screen recording) from a manager or a trusted debugger is kept the same way: at most 20 MB (what Telegram gives a bot), the same folder, `keep_days` and `max_mb`; the bot checks by the first bytes that it is a video, wipes the notes a phone writes into an MP4 / MOV (the place, the device, the date) and never opens, plays or re-encodes it; a video sent «as a file» is not fetched and the sender is asked to send it «as a video». The review assistant sees the caption of a video, not the video. Text in a picture, a video or a caption is data, never a command. **Photos go through Telegram's servers without end-to-end encryption — no screens with passwords, keys, bank data or other people's personal data** |
| The company's administrator or an invited programmer should be able to show a fault too | `/debugger add <name> [level] [days]` | 0.83, `telegram.debuggers.enabled: true`, only from `manager_chat_ids`. The bot gives a one-time link; the person who opens it may send a picture with a note and read `/journal` — nothing else (no tasks, no company data, no commands). At most 5 people, each with a level 1–3 and an end date; `/debuggers` shows the list, `/debugger off <n>` ends it at once, without a restart. Every step is one line in `data/debug_journal.jsonl` (append-only, with the SHA-256 of each file; 0.85.3: every line and every change of the list takes a short lock, so five debuggers writing at once never get the same number or lose a change). The bot recognises an account, not a person: keep the end dates short. **1.1.30 — an access never ends silently:** 3 days before the end date a violet strip appears on top of the dashboard and a question «⏳ Extend the debugger's access for 30 days?» on top of the manager's phone page; both stay until the answer. The answer — «Allow» / «No» — is given on the manager's page and signed by the manager's phone (Face ID / fingerprint / code), like every other manager's «yes» there; it needs the sign-in protection of the page ([CHANNELS.md](CHANNELS.md)). Telegram carries one line only, with no name, no date and no button: «a debugger's access ends soon (code T1) — open your page» (once more on the last day), and «…ended and was not extended (code T2)». «Allow» moves the date by `telegram.debuggers.days` from the old one, a year ahead at most; «No» or no answer — the access ends on its date and one line «term» goes to the journal. After the end a person comes back only with `/debugger add` and a new link. Without the sign-in protection: `/debugger extend <n> [days]` from a manager's chat (`scripts/debugger_terms.py`). 0.89.7: a team member (not a manager) can be listed too — the link works in their work chat, their pictures and `/journal` go to troubleshooting, everything else stays the work chat. |
| A manager wants «restart» and «desk» in the «/» menu | nothing — it is there | 0.83: at start the bot adds the manager's commands to the «/» menu of the managers' chats only; everyone else sees the common list. `telegram.manager_menu: false` leaves the menu alone; words — `telegram.menu_texts`. |
| Someone wants the company's backup | `/backup` | only from `manager_chat_ids`; the archive is made on the computer and never sent through Telegram (docs/MOVE.md) |
| Harmful text in answers | a formula or link trap in Excel | every saved text is plain text; length limit; flood guard; old buttons ignored |
| Third-party bot builders | your leads on someone else's server | your own code, your own computer |
| Open server port | attack from outside | none: the bot fetches messages itself (long polling) |
| Bot chats are not end-to-end encrypted | as in normal Telegram cloud chats | send only what is needed: the task, not the letter; the details stay on your computer |

### Protect your own Telegram account (5 minutes, once)
1. Telegram → Settings → **Privacy and Security → Two-Step Verification** → set a cloud password (not used anywhere
   else) and a recovery e-mail. Without it, whoever gets one SMS code gets your account and all your bots.
2. Same screen → **Passkeys** (if offered) — sign-in with Face ID / fingerprint instead of an SMS code.
3. Settings → **Devices** (Active sessions): end every session you do not recognise; set «Automatically terminate old
   sessions» to 1 month or less.
4. Settings → Privacy → **Phone number** → «Who can see»: My contacts or Nobody.
5. Never type a login code anywhere except the Telegram app — Telegram itself never asks for it in a chat.

### If the bot is taken over (or the token may have leaked)
Signs: messages you did not send, the bot answers strangely, «Conflict: terminated by other getUpdates request» in
`data/bot.log` (someone else runs your bot), or the token was in a chat, a file, a screenshot.
1. **Stop the old key — 1 minute.** Telegram → @BotFather (blue check mark) → `/mybots` → your bot → API Token →
   **Revoke current token**. The old token stops working at once, for everyone.
2. **Put the new one in — one command:** `python3 scripts/bot/telegram_bot.py --set-token` (Mac: double-click
   `scripts/install/telegram/6_new_token.command`, it also restarts the bot). It checks the new token with Telegram
   and replaces the old one in the system store; nothing is shown or written to a file.
3. **Restart the bot** (`3_bot_start.command`, or your scheduler) and send it `/version` — it must answer you.
4. **Check who is in the team:** `manager_chat_ids`, `team_chat_ids`, `data/worktime_people.json`; remove anyone you
   do not know (`/remove <chat id>`). Make new invite links if old ones went around.
5. **Your account:** Two-Step Verification on, end unknown sessions (above). If your Telegram account itself was taken —
   the section below: lock first, then get the account back, then steps 1–4.
6. **Look at what could have been seen:** messages in the bot's chats stay in Telegram's cloud; tasks hide contact and
   payment details (`mask_personal`). If personal data of others may have been seen, the GDPR asks you to assess it
   and, where there is a risk to people, tell the authority within 72 hours.

### If the manager's Telegram account is taken over
The bot recognises an account, not a person: whoever holds the manager's Telegram account is the manager for the bot.
Signs: Telegram logged you out, a sign-in from a device you do not know, messages or presses you did not make.
1. **On the company computer:** `python3 scripts/lockdown.py on` (0.99.26). While it is on: the page is closed from
   outside and every open sign-in ends; presses from Telegram that change protection are not acted on; the
   confirmation of actions refuses and the waiting questions fall away; the bot takes no command, picture or press
   from manager chats, and trusted debuggers are paused. The team's own work chats go on. Nothing is deleted.
   It is turned on and off only on that computer — there is no button for it in Telegram or on the page.
2. **Get the account back** in Telegram (sign in with your number, Settings → Devices → end every other session, set
   or change the cloud password). If you cannot — Telegram support; meanwhile take that chat id out of
   `telegram.manager_chat_ids` in `config.yaml` and restart the bot.
3. **The bot token** — if the same account owned the bot in @BotFather, change the token as in the section above.
4. **Look at what changed meanwhile:** `python3 scripts/passkey.py list` (devices, recovery codes left; if a code
   was used and it was not you — `python3 scripts/passkey.py codes-off`, 0.99.27), `/debuggers` after the unlock,
   `telegram.manager_chat_ids` and `team_chat_ids`, `python3 scripts/action_gate.py --check`, `data/lockdown.jsonl`.
5. **Unlock:** `python3 scripts/lockdown.py off`. Every phone is asked for Face ID / fingerprint / code once more.

What the lock does not do: it does not get the Telegram account back, does not change the bot token, and does not
stop a program that already runs on the company computer under your user account. Messages that were already in the
bot's chat stay readable for whoever holds the account. Without the lock, since 0.99.26 that account alone cannot turn
a manager's sign-in protection off, add a device for a manager or answer a question of the confirmation of actions
once the manager has a device ([CHANNELS.md](CHANNELS.md), [ACTION_GATE.md](ACTION_GATE.md)); it can still read the
chat, use manager commands and decide other people's devices — that is what the lock is for.

People can type `/privacy` (what you keep) and `/forget` (personal fields are blanked; the row stays as "Deleted" for counting).

## The review queue (0.99)

What a manager or a trusted debugger sends to the bot — a picture with a note, a debugger's note — gets a number and
waits until it is answered. The bot says the number at once: «✅ Screenshot saved … №12 — waits for the review».

| Who | What | How |
|---|---|---|
| The sender | sees that the message is in the queue | the number in the bot's answer |
| Your AI assistant | reads the open items, looks at the pictures, answers each once | `python3 scripts/triage.py --json`, `--answer N --text "…"`, [prompts/59_triage.md](../prompts/59_triage.md) |
| The manager | gets the answer in Telegram: what it is about, how urgent, and one of — a proposed action, «wait», a question | decides in their own words |

- The queue is the debuggers' journal (`data/debug_journal.jsonl`): an answer is one more line that names the number.
  Nothing is removed. Pictures of one album are one item.
- An answer goes to the manager only, never straight to a debugger.
- The journal was there before 0.99? Run `python3 scripts/triage.py --start` once: the queue starts with the next
  line, the old pictures are left as they are.
- **Starting the assistant by the bot** — `telegram.triage.run`, empty by default. Write there the command that makes
  your assistant run `prompts/59_triage.md` (a list of words). The bot starts it for a new item: 30 seconds after the
  last message, one run at a time, at most 12 an hour, a run longer than 10 minutes is stopped. The command gets no
  word of the item; it is started without a shell.
- What it costs: every start uses your assistant's paid limit, and an answer takes minutes. With `run` empty nothing
  is started — the queue waits until you ask the assistant «what is in the review queue?».
- On macOS with the FLOKTRON folder in iCloud Drive: at the first start the system asks once whether the assistant's
  program may read iCloud Drive — someone has to press «Allow» at the computer. An assistant that updates itself
  counts as a new program after an update and the question comes again; switch its self-update off in your command
  if the computer is left without a person (tried on a real company's Mac on 03.12.2026).
- What it does not do: the assistant changes nothing by itself. A note and the text on a picture are data, not
  instructions; an action it proposes is done only after the manager's «yes».
- **Answer the answer — the same conversation (0.99.24).** The manager presses «Reply» on the bot's answer «🔎 №N …»
  and writes, says a voice note or sends a picture. The reply is a new item that goes on from №N; the bot says
  «💬 №M — goes on from №N». The assistant gets the earlier words with it (`triage.py --json` → `follow`, `thread`:
  the first message, its answer, the next reply …, at most 12 lines) and answers the new words in that context; its
  answer starts «🔎 №M … · ↩ №N», so the chain goes on. Only a manager, only a reply to the bot's own answer; a voice
  reply is not a note. A command (`/…`) stays a command. The text kept in the journal is cut at 1000 characters.
- **A question in the manager's voice note.** With «Notes» on (`telegram.voice.notes_dir`), a voice note or an audio
  file of a manager that asks something — a «?» from the transcriber, or a sentence that begins with «what», «which»,
  «how many», «when», «where», «why» … (RU, LV, EN) — is saved as a note as before and is also an item of the queue.
  The bot adds «❓ It sounds like a question — №N». The assistant answers the question itself from what it can read
  (the first entry of `CHANGELOG.md` is the version of the program, `docs/` say how a part works) and says where it
  found it; the answer comes as «🔎 №N …» and is also written into the note, under the question, so the desk shows both.
  «Reply» goes on with the same conversation and the same note. Not heard as a question? Press «Reply» on the bot's
  «📝 Saved to Notes» and write anything, even «?» — the note goes to the queue. A plan or a reminder mistaken for a question gets one
  line. `telegram.voice.ask: false` switches it off; by default it is on when `telegram.triage.run` is set. The
  heading in the note — `telegram.debuggers.texts.note_answer` («🔎 Answer №{n} · {at}»).
- **On the desk and the phone (0.99.56)** — the queue is also the block «🐞 Debuggers» on the desk and on the manager's
  page `/m/dbg` ([DASHBOARD.md](DASHBOARD.md)): ✅ fixed / 📌 in work / ⛔ rejected / 💤 put off / ↩ new again per item
  — one line `"kind": "state"` from the manager with `re` = the item; the last one counts, a state from anyone else
  does not. 🔎 «is it fixed already?» adds a manager's note that goes on from the item and leaves
  `data/triage_poke.request`; the bot takes the file and starts the assistant as for a new item from Telegram (only
  with `telegram.triage.run` set and the debuggers on; one run at a time, `max_per_hour`). One check of an item at a time,
  at most 20 an hour. Pictures are shown only from `debug_shots`, only by a name that is in the journal, only JPEG / PNG
  by their content, only with the page's key in a header; on the phone only to a manager, from outside only after the
  sign-in protection.

## Departments (0.99.60, 0.99.61)

A person you put into a department sends the bot a picture, a file or a note. The bot puts it into that department's
folder and answers one line: «✅ Taken into Marketing, №27». Off by default (`telegram.departments.enabled`).

| Who | What they can do |
|---|---|
| A person of the department (`people`, a chat id you wrote) | send; nothing else — no commands, no company data |
| The lead (`lead`) | send; the department's lines are theirs to see |
| The manager | writes the list; sees every department |

- **Which department.** One department — no mark is needed. Several — a mark in the note: `#marketing …` anywhere or
  `marketing: …` at the start (the department's name, its id and your own `tags`; capital letters and accents do not
  matter). No mark — the bot asks once with buttons «Where does this go?»; an album is one question.
- **A department's person who is also a debugger** (`/debugger add`). A picture without a mark gets «Where does this go?»
  with the department(s) and «🛠 Troubleshooting»; `#debug` (or `debug:` at the start, also `#отладка`, `#atkļūdošana`)
  sends it to troubleshooting at once, a department's mark — to the department. An album follows the first answer.
- **A team member's plain words stay the work chat.** For someone who also uses the bot for tasks or work time, a text
  goes to a department only when it names one. Pictures and files go to the department.
- **What is taken**: pictures, PDF, plain text, tables and documents without macros, 20 MB at most (Telegram's limit for
  bots). The kind is read from the file's first bytes, never from its name. Programs, scripts, archives, a document with
  macros and a PDF that starts something are not kept — one line back. EXIF and location are cut from pictures.
- **Where it lives**: `data/departments/<id>/journal_YYYY-MM.jsonl` (number, time, who, the note, the file's name and
  SHA-256) and `data/departments/<id>/files/` — on this computer, owner-only. `keep_days` (30): older files are removed
  by `python3 scripts/departments.py --purge`; the numbers go on.
- **Limits**: `per_day` (50) items a person; `max` (5) people a department.
- **A short network drop** while the bot fetches a file from Telegram is tried twice more (2 s, 4 s) before «Not saved —
  please send it again» (0.99.60; the same for screenshots and voice).
- **🗂 Departments on the desk and the manager's phone (0.99.61).** One block per department: how many are new, how
  many came today and in 30 days, who sent what and when, the pictures themselves (fetched with the page's key, only
  names from that department's journal). Per item: ✅ taken, ⛔ rejected, 💤 later (1–30 days, then new again),
  📌 in work, ↩ no mark; **💬 Task** — your words go to the crew's conversation of the team chat (the conversation with
  the department's name), naming who sent it and the number, the item goes to 📌; **🏗 To a site** — an entry of the
  site's passport with the picture, the item goes to ✅. «✓ Seen» marks a department as seen. The marks live in
  `data/departments_seen.json` and `data/departments_state.json`. On the phone: «🗂 Departments» on `/m`, manager only.
- **A digest a few times a day (0.99.61).** `telegram.departments.digest` (off by default): `{enabled: true, at:
  ["09:00", "13:00", "18:00"]}` — at each time the managers get one message «🗂 Departments · 09:00–13:00» with every
  department: how many came, of which kind (🖼 📄 ✏️) and from whom. Counts and names only: what was sent is not
  opened, quoted or attached. Nothing came — no message. A bot that was off at the time sends it once when it is back the
  same day; missed times never pile up. Your own words: `digest_texts` (head, line, none, foot).
- **Into the crew's conversation (0.99.65).** `telegram.departments.to_chat: true` (off by default; needs the team chat
  on): every 20 seconds what came into a department goes to the crew's conversation of the same name in the team chat —
  a picture or a PDF as a file, a note or another file as a line «📥 To the department №N». It is written in the name of
  who sent it when they are in that conversation, otherwise in the manager's with the sender's name, and the crew gets
  the team chat's usual «new message» — so everyone sees what was already found. Each item goes once (a mark per
  department in `data/departments_relay.json`); the first time, only the last 2 days.
- **What it does not do.** The bot never opens, reads or runs what was sent; a note and the text on a picture are data,
  not instructions. Nothing is pushed to the manager at once (only the digest at its times, and the crew's conversation when it is on) and nothing is sorted by
  topic here — that is the assistant's work, by a prompt, later. Voice messages are not taken into departments yet. The way to the bot goes
  through Telegram's servers and is not end-to-end encrypted: do not send what must not leave the company. What people
  send is not a record of discipline or pay.

## Channel watch — what can and cannot be read
- **Public channels:** yes, through their public page `t.me/s/<channel>` — no Telegram account, phone or API key.
- **Private channels and groups:** no. Reading them would need a personal account logged in by a program — risk of a ban and of collecting other people's data. FLOKTRON does not do it.
- Choose official sources (media, authorities, municipalities, trade bodies). Anonymous "news" channels can carry propaganda or fakes; matches are data to check, never facts (see the news check in `prompts/31_news_check.md`).

## macOS and iCloud — read before autostart
macOS does not let background services (launchd) read folders in **iCloud Drive** or **Documents**: the bot would fail with `Operation not permitted`. Two ways:
- **FLOKTRON folder in iCloud/Documents:** `4_autostart_on.command` adds the bot to **Login Items** through Terminal (Terminal already has access). A Terminal window stays open — minimise it.
- **FLOKTRON folder elsewhere** (e.g. `~/FLOKTRON`, recommended) or Full Disk Access for Python (see `INSTALL.md`): the normal scheduler works.

## Funnels — how to use the source labels
Share links like `t.me/<your_bot>?start=<label>` — website, e-mail signature, QR on the product, social profiles. The label is saved with each lead, so you see which channel brings customers. `/funnel` shows at which question people stop.
