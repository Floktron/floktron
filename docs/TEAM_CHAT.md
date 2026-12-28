# Team chat — the work conversation on each person's own page

Tasks already come to each person's page ([CHANNELS.md](CHANNELS.md)). The team chat adds the talk around them:
a question about a task, a photo from a site, «done, look», a private word with the crew leader. It lives on the same
page, on the company's own computer. Off by default.

**FLOKTRON is software a company runs on its own computer for its own internal work.** The FLOKTRON project provides no
communication service: nothing passes through it and nothing is stored by it. What is kept, what is logged and for
how long — a statement you can check line by line: [DATA_AND_LOGS.md](DATA_AND_LOGS.md).

## What it does

| | |
|---|---|
| Conversations | the whole team · one per crew or department · private (two people) · about a task («💬 Write about this task» on a task card) |
| Messages | text, a reply to a message, photos (jpg, png) and pdf, forwarding, «delete for everyone» |
| 🎤 Voice messages | while the message field is empty the send button is a microphone: press, speak (up to 2 minutes), press again — a player appears in the conversation. No speech recognition, nothing leaves the company's computer; in a private conversation the recording is encrypted on the phone |
| ❓ Needs an answer | mark your message in a work conversation as a question: it waits for the person above you. They answer, press «Solved» or «Pass up ↑»; no answer in 30 working minutes → it goes up one level by itself |
| 🔔 Notifications | a counter in the page title and on the app icon; each person's own settings — which conversations, quiet hours, «quiet» for an hour or a day, whose messages; a system notification on the person's own device when the app is closed |
| Reactions and emoji | six reactions under a message (👍 ✅ ❤️ 😂 🙏 ❗) with a counter, one per person; an emoji panel next to the message field for the office computer. System emoji only — nothing is loaded from outside. In a private conversation a reaction is encrypted like a message |
| 🔴 Urgent | a red button next to the message field: an urgent message for one person — up and down your own chain, or to and from the manager. They get a push «Urgent», a red banner on their page and a «Seen» button. No «Seen» in 5 minutes → a reminder in their channel; 5 more → the person above them is told (never the text) |
| «Make it a task» | any work message → a task with ✅ / ⛔ for the chosen person, with a due day; the message shows «in progress / done» |
| A tap on a name (0.95) | in the conversation of the whole team or of a crew the author's name above a message is underlined when the rules allow you to write to that person privately; a tap opens that private conversation. Otherwise the name is plain text |
| 📞 📹 Calls (0.90, an optional module, off by default) | in a private conversation — a voice or a video call to the other person, one to one. Sound and picture go between the two phones, sealed by the browsers; nothing is recorded. See «Calls» below |
| Private conversations | end-to-end encrypted only: the keys are made on the two phones and never leave them |
| ⚙ Settings of a conversation | the last button of the top line of every conversation, the same for everybody: who sees it, the time of keeping and strict mode of a private conversation, the archive and clearing (the manager), leaving. The line under the name stays in sight: 🔒 and the days of keeping, or 👥 and the number of people. Rights are checked by each address as before |
| The curtain (0.48.1) | in a private conversation the messages are hidden while the page is in the background or out of focus — the list of open apps shows a lock, not the text. **It does not prevent a screenshot** of an open conversation (no web page can), and ⚙ of the conversation says so in one line: do not write passwords, amounts or bank details there |
| Strict mode (0.50.0) | a switch in the settings of a private conversation, off by default; either of the two turns it on or off and the conversation keeps a line saying who did. The text is blurred and readable only while a finger (or the mouse button) is held on the conversation; the viewer's own name with the date and time lies over it as a pale repeated line — drawn on the device, sent nowhere — and stays on any screenshot; on a computer the screenshot keys (Print Screen, Cmd/Win + Shift) close the conversation with the curtain. **It does not prevent a screenshot** — it makes one less useful and shows whose it is. On a Mac a whole-screen shot can be faster than the curtain |
| On the phone | the same page as tasks; a push is one fixed line such as «New message» — never a text; only an urgent message names its sender (1.0.8) |
| On the office computer | a «💬 Team chat» block on the dashboard: conversation titles and counters, never the text; one click opens the chat |
| Crews in one line (0.99.18) | on the dashboard the crews' conversations are folded into one line «🏢 Crews and offices (N)» with the count of new messages; a press opens the list. The whole team and private conversations stay as lines. A crew put into the archive on the desk is not listed while nobody belongs to it |
| The list on a phone (0.81.3) | a search on top (a name, a position, a crew, a conversation; 0.99.80 — in any alphabet: «Nikolaj», «Nikolay» or «Nikolajs» finds «Николай», «sharov» finds «Šarovs» and «Шаров»); conversations a line each — the whole team, those with new messages and the freshest, the rest under «All conversations · N more»; «Write privately» folded below them. From the dashboard each page opens in a tab of its own name: a second click goes back to that tab |

## Who sees what

Each person has a role: `boss` (the manager), `head` (a department), `lead` (a crew) or `worker`, and `reports_to` —
who is above them.

| Conversation | Who sees it |
|---|---|
| Whole team | everyone with `chat: true` |
| A crew / department (`team`) | its people, everyone above them in the chain, the manager |
| Private | only the two people. **The manager does not see other people's private conversations** — only that one is going on |
| About a task | the person who opened it, everyone above them, the manager |

Who can write privately to whom (0.98): everyone in the team chat — to everyone, in any crew. A guest — only to the
manager and the people above them, as before. A **task** can still be given only up and down one's own chain and
inside one's own crew. `channels.chat.private: near` brings the earlier rule for private messages back (the manager,
one's own chain, one's own crew).

Who can delete: one's own message — anyone; any work message or a whole work conversation — the manager; a private
conversation — either of the two, for both.

**A person who left (1.1.27).** When a person is switched off («to the archive») or taken out of the team on the desk,
their **private conversations are deleted at once**, with the files — for both sides — together with their own
notification settings and their «👤 About me» card. This cannot be undone. Conversations about a task and the team's
conversations stay: they are the company's work. The deletion journal keeps who, when and how many messages — never the text.

**The archive of conversations (0.99.45).** When a person is switched off («to the archive») or taken out of the team on
the desk, their conversations about a task close for everyone — also for the person
who stayed — and move to the manager's **«🗄 Archive of conversations»** at the bottom of the conversation list. The
devices of that person are forgotten at once: their device keys and notification subscriptions are deleted, so an old
phone can no longer read a new private message. The manager sees only the names, the number of messages and the dates —
never the text — and can **✖ Delete** a conversation for good, with its files (after a confirmation). A work
conversation (a crew, a task) the manager can also put away with **«🗄 To the archive»** in the conversation itself and
bring back with **«↩ Bring back»**; «Whole team» is never archived. «Write privately» or «Write about this task» brings a
conversation back by itself. «Delete for good» of a person on the desk deletes their private conversations too. Once an
hour the clean-up deletes the device keys of anyone no longer in the company and the private conversations where both
people left. A new person on the desk never gets the id of someone whose conversations are still kept. The dashboard
on the desk shows the conversation names fresh on every showing — a renamed person is seen at once.

**The accountant (0.49).** A person with `accountant: true` is labelled «Accountant» and is not in the «Whole team»
conversation (add `team_chat: true` to put them there); private conversations and conversations about a task work as
for everyone else.

**The conversation of a site (0.49).** A crew conversation that belongs to a site is kept while the site lives, not
30 days — see [SITES.md](SITES.md).

## Setup (your AI assistant leads, you decide)

1. Channels must be on and the page must work ([CHANNELS.md](CHANNELS.md)).
2. In `config/config.yaml`:

```yaml
channels:
  enabled: true
  chat:
    enabled: true            # everything below has these defaults
    keep_days: 30            # work messages
    file_days: 90            # messages with photos / pdf
    dm_days: 7               # private conversations (the two people can choose 1 / 7 / 30)
    log_days: 365            # the deletion journal: who / when / how many — never the text
    max_mb: 15               # one file
    day_mb: 300              # 0.55.2: files one person sends in a day
    min_free_gb: 5           # 0.55.2: no file is taken when the disk would keep less
    conv_per_min: 60         # 0.55.2: messages a minute in one conversation (per_min, 20, is per person)
    urgent: {per_day: 3, to_day: 15}       # sent by one person / received by one person a day
    questions: {per_day: 10, to_day: 40}   # the same for «needs an answer»
    dir: ""                  # where the base lives; default ~/.floktron/team_chat — keep it OUTSIDE synced cloud folders
  people:
    anna:  {name: "Anna",  manager: true, chat: true}
    marta: {name: "Marta", chat: true, role: head, reports_to: anna}
    janis: {name: "Jānis", chat: true, role: lead, team: "Site 1", reports_to: marta}
    peter: {name: "Pēteris", chat: true, team: "Site 1", reports_to: janis}
```

3. Restart the page (`python3 scripts/channels.py serve`). `python3 scripts/team_chat.py` prints who takes part, each
   role and the chain above each person — check it before telling the team.
4. Tell the team the two rules: **no amounts, bank details or passwords in the chat**, and what is kept for how long
   (hand them [DATA_AND_LOGS.md](DATA_AND_LOGS.md)).

## Urgent messages

For the moment when a message must not wait: water is running on a site, a delivery stands at the gate.

1. Press 🔴 next to the message field, choose the person, write, send.
2. The person gets a push «🔴 Urgent message from Anna» (the sender's first name, never the text; a tap opens that
   conversation; `sender_in_push: false` keeps the fixed «🔴 Urgent message»; the ntfy line is always fixed),
   a red «🔴 Anna» in the pinned bar, a red banner on the tasks page and in the
   chat, and a «Seen» button under the message. The sender sees «waiting», then «✓ seen 12:03».
3. No «Seen» in `ping_min` minutes → one reminder in the person's channel and a second push.
4. `up_min` more minutes → the person above them in `reports_to` gets one line: «Pēteris has not seen an urgent message
   from Jānis (12:01)». Then the next one up, three people at most, never the sender. The message text is not passed up;
   for a private conversation the person above learns only that it happened.

Who can send to whom: up and down one's own chain, and to or from the manager — not to a crew mate, so the button stays
for real work matters. No more than `per_day` urgent messages a day from one person. In a private conversation the text
stays end-to-end encrypted; the «urgent» mark itself is not secret. A phone call is not part of this: the ladder uses
the page, the push and the person's channel only.

```yaml
channels:
  chat:
    urgent: {enabled: true, ping_min: 5, up_min: 5, per_day: 3}    # these are the defaults; enabled: false removes the button
```

## Needs an answer

For a question that must not sink in the conversation: «which tile goes into the second bathroom?»

1. In a work conversation press ❓ next to the message field, write the question, send. (The button is there when
   someone above you sees this conversation; a private conversation needs no mark — only the two of you are in it.)
2. The question goes to the first person above you in `reports_to` who sees the conversation. They get one line in
   their channel («Pēteris is waiting for your answer…», never the text), a push and an amber banner on their page.
3. They reply to the message — that closes the question — or press «Solved», or «Pass up ↑» when it is not their level.
   You can press «Withdraw the question» yourself.
4. No answer in `wait_min` minutes of working time → the question goes up one level by itself, up to the manager.
   The clock stands still in the evening and on a day off, so a question asked on Friday evening is not «overdue» on
   Monday at 07:00.

Everyone in the conversation sees the line under the message: «❓ Waiting for an answer: Jānis · since 12:01», then
«✓ solved · Marta 12:20». A question is not an urgent message: it respects the other person's «quiet».

```yaml
channels:
  chat:
    questions: {enabled: true, wait_min: 30, from_hour: 7, to_hour: 19, days: [0, 1, 2, 3, 4, 5], per_day: 10}
    # the defaults; days: 0 = Monday; enabled: false removes the button
```

## Notifications

**The counter.** New messages, urgent messages and questions waiting for you are one number: in the page title and,
when the page is installed as an app (a phone's home screen, a computer's dock or taskbar), on its icon.

**Invoices and tasks on the same icon (0.77.1).** A new task from FLOKTRON (a letter that needs an answer, a task from
the chat, a payment without a document) and invoices from the mail that wait to be read give the same signal on the
device and add to the same number. The line is fixed — «🧾 A new invoice is waiting to be read» or «📌 A new task is
waiting for your answer» — with no name and no sum; a tap opens the page of tasks. The number goes down when the
person opens their page. During the person's quiet time only the number grows. Telegram and e-mail notices stay as
they are. Tests: `tests/test_app_icon.py`.

**A pause in posts on the same icon (0.78).** When no post has gone out for `content.gap_days` days (default 2,
`0` = off), the manager gets once a day the fixed line «📣 No posts for a while — anything to share?» and +1 on the
icon — a question, never an order, with no date and no name. Tests: `tests/test_post_gap.py`.

**Each person's own settings** — «🔔 Notifications» at the top of the chat:

| Setting | What it does |
|---|---|
| Quiet | for 1 hour, until the end of the day, or until you turn it off: no notifications, the counter does not grow |
| Quiet hours | every day from … to … (for example 20:00–07:00) |
| Conversations | untick one — it stays in the list, but no longer notifies you |
| Whose messages (not for workers) | for example only the people in charge: the workers' talk with the crew leader stops ringing for a head of department, but stays in the conversation |

🔴 Urgent comes through quiet, quiet hours and every filter. A muted conversation still shows what is addressed to
you. The manager's dashboard shows how many urgent messages and questions are still open — numbers only.

**Notifications on the device.** Without them a closed app does not tell about anything new. On the settings page press «Turn on
notifications on this device» and allow them; «Test» sends a signal to this very device and waits for the answer of the phone's delivery service (1.1.4): when the
service refuses, the answer is shown (for example 403) and the device turns notifications off and on by itself once and
tries again. On a phone the page must be
opened from its icon on the home screen. What is worth knowing:

- The signal has to pass through the delivery service of the device's own browser — there is no other way to wake a
  closed app. It is sealed for the device (`scripts/web_push.py`, standard library only): the service sees that a
  signal went to this device, not what is in it.
- Inside the signal: the kind (a message, a question, urgent, an invoice, a task, a pause in posts), the number for the icon and one fixed line such as
  «New in the team chat». Never a name, never the text of a message.
- An ordinary signal — at most one a minute per person; urgent — at once. A person with device notifications gets
  them instead of the ntfy push of their channel, not both.
- Up to 5 devices per person. `device_push: false` turns it off for the whole company.
- One notification per kind (0.99.75): a new one replaces the older one of the same kind, so they do not pile up.
  When a FLOKTRON page on the device opens, comes back into view or is closed, the FLOKTRON notifications still shown
  on that device are cleared — what still waits is on the page and on the app icon. Clearing at the moment the app is
  quit is an attempt: the system may end the page first; the next opening clears them.
- Which installation is it (0.99.77): `channels.chat.push_title` (up to 40 characters, default «FLOKTRON») is the first
  line of every notification. A phone that hears from two installations — say, the office computer and a rented server —
  tells them apart when each signs its own («FLOKTRON · office», «FLOKTRON · server»).
- A device turns notifications on for ONE installation, at that installation's address: a phone turned on at the office
  computer's page hears nothing from a server at another address until 🔔 is turned on in the app of that address too.
  `python scripts/push_check.py` on the sending computer shows the devices each person turned on there (delivery service
  only, no address); `python scripts/push_check.py <person>` sends a test now and prints the answer of the delivery
  service (201 — accepted, 403 — the sender's key or clock refused, 404/410 — the device has left).

## Opened and seen (0.57)
- **A task from the chat** shows its way to whoever gave it: «⏳ not opened» → «👁 opened 10:20» → «✅ done» / «⛔ not
  needed». «Opened» is the first time the person's page showed them the task among the open ones. Kept: the task key,
  the person and that time — no text — for 90 days (table `opened`).
- **«👁 Seen» on a task (0.99.66).** The person a task is given to sees a «👁 Seen» button in the task's line «📌 …» under
  the message and on the task's card in «Tasks» (0.99.78), until they press it or close the task. Only they can press it. Whoever gave the task then sees «👁 seen
  10:20» instead of «opened», and the task no longer counts as «not opened». «Forward» stays a plain message («this is
  what the boss said»); «as a task» stays an instruction down the chain with ✅/⛔ and now «👁 Seen». Kept: the task key,
  the person and that time — no text — for 90 days (table `taskseen`).
- **Work conversations** (whole team, a crew, about a task): under a message «👁 seen: Anna, Jānis» or «👁 seen by all»,
  from the same «read up to» mark that counts new messages. **Private conversations show nothing** — the two decide
  themselves when to look and when to answer.
- A task not opened within `channels.chat.opened_wait_min` (120) minutes of working time (the hours of «Needs an
  answer») is one line on the office dashboard: how many and whose first names. «Not opened» is a hint for the manager,
  not a breach.

## The review of the work — «✅ Accepted» / «↩ Redo» (0.99.16)
Off by default: `channels.chat.review: {enabled: true}`. For tasks made from the chat («📌 Make it a task»).
- **After «✅ done»** the person who gave the task gets «✔ Check: Pēteris marked «done»» with the text of the task, the
  person's comment if there was one, and two buttons: **✅ Accepted** / **↩ Redo**. It comes the same way as a task: their
  page, a summary letter, Telegram for the manager.
- **↩ Redo** opens the task again for the person: «↩ Redo — Jānis» with the reason (a text reply to the message in
  Telegram) and «✅ done» / «⛔ not needed» again. The reason in words and the photos go to «💬 Write about this task» —
  the conversation of the task, as before. When the person presses «done» again, the check comes again («after redo 1»).
- **The status of the task** in its conversation adds « · ⏳ to check», « · ✔ accepted» and « · ↩ redone: N».
- **✔ Accepted** — the person gets one line «✔ Accepted — Jānis». Nothing else changes.
- **The week of the crews** — on Monday after 08:00 (`week_day: 0`, `week_hour: 8`; `week: false` turns it off) every
  manager gets one message: per conversation where tasks were given (a crew, a department, the whole team) — given ·
  done · accepted · redone · open, for the last 7 days.
- **What is not done**: a task given to oneself and a task answered «⛔ not needed» are not checked; tasks given before
  the review was switched on are not checked. Nobody is scored or ranked: the numbers are counts of tasks, not a grade
  of a person; there is no pay, no penalty and no automatic decision.
- **Kept** — table `review` (task key, round, state, who checked, time, the reason as written, when answered) and
  `rvmeta` (since when, the day of the last week message) in the chat base; the presses — in `data/task_actions.jsonl`
  like every other press.

## Call in Telegram — by the person's own choice (0.57)
When the page hangs or is closed, the bot can call: one line «💬 New in the team chat — open FLOKTRON on your phone»
(also «❓ your answer is awaited», «🔴 urgent», «📌 a new task»). **No message text, no names, no amounts, no links.**
- Off for everyone. The person switches it on in «🔔 Notifications» → «Call in Telegram».
- Only when the bot knows the person: `channels.people.<id>.tg_chat`, or the chat of someone who joined with an invite
  (`worktime_who`). Without it the card says to open the invite and press Start.
- Ordinary messages at most once in 90 s; quiet and quiet hours apply (urgent comes through, like the device signal).

## Calls — voice and video, one to one (0.90)

An optional module: off by default, and nothing else in the chat depends on it. `channels.chat.calls: {enabled: true}`
and a restart of the page — the buttons 📞 and 📹 appear on the top line of every private conversation.

- **How a call goes.** The caller presses 📞 or 📹. The other person sees «Call from …» with «Answer» / «Decline» on any
  open page of the chat, the page of tasks, «🗓 Week» or «🧾 Receipts» (1.1.4) (a video call: «Answer with video» /
  «Voice only»). A tap on the call notification opens the page with «Answer», also when the app is already open on
  another page; the call notification stays until tapped or swiped away and is not delivered later than a minute. During the call:
  microphone on / off, «👂 To the ear» / «🔊 Loud», camera on / off, «🔄 Camera» (front / back), «End».
- **A closed page.** The person's devices get the signal «📞 You are being called» — no names —
  and, if they switched «Call in Telegram» on, one line there. In their quiet time neither goes out and the caller is
  told so. An iPhone below iOS 16.4 gets no signals from a web app at all: there a call is seen only on an open page.
- **Where the sound goes.** Between the two browsers (WebRTC), sealed by the browsers themselves. The company's computer
  only brings the two together and keeps nothing but one service line in the conversation («📞 Call · 2:15», «📞 Missed
  call from …»). No recording, no table of calls, no log line.
- **Who may call.** The two people of a private conversation — so the same rule as «who may write privately to whom».
  A guest of a vehicle cannot call or be called. `only: [ids]` narrows calls to the listed people. No group calls: a
  group call needs a server that mixes the streams, and FLOKTRON runs on the company's own computer only.
- **The network.** To find each other the phones ask a public STUN server for their own outside address (`stun`, default
  `stun:stun.cloudflare.com:3478`; your own server can be written there). In some networks (strict mobile or office
  networks) two phones cannot connect directly and the call ends with «A relay is needed». Then: an account of your own
  at a relay provider, `turn: cloudflare`, and the key in the system store —
  `python3 scripts/secret_store.py set FLOKTRON_TURN`, typed as `<TURN key id>:<API token>`. A phone gets a login for
  six hours, never the key. A video call takes roughly 0.2–0.7 GB an hour each way (an estimate: 640×480, up to 600 kbit/s).
- **Through the relay only (1.1.7).** Two phones connected directly learn each other's network address — for example
  the address of the office network. With a relay set (`turn: cloudflare` and the key) a call goes through the relay
  only: each phone sees the relay's address, the relay carries the sealed stream and cannot open it. The browser is
  told to use the relay alone, and the company's computer does not pass on connection data that carries a direct
  address. Both people see «🛡 Protected connection» — a green frame while the call is being set up, a small line at
  the bottom during the call — and, before the call, a green ring on 📞. When the relay does not answer, people still
  reach each other: the call goes directly, both see «Ordinary connection» in yellow (the one who is called — before
  answering), and the caller is asked first. `direct_ok: false` — no call without the relay; `relay: false` — as
  before 1.1.7, directly when possible. The way is chosen when the call starts and does not change during it. Without
  a relay set every call is an ordinary connection and is shown so. Whether the relay answers is asked in the
  background once in two minutes; the pages learn it from the request they already make.
- **Limits.** 5 calls a minute from one person, 6 rings a minute to one person, 25 calls at once, 60 minutes per call
  (`max_min`). `video: false` leaves voice only. A page that is reloaded or closed ends its call; the page does not
  reload itself while a call is going on. Restarting the page server ends the calls in progress.
- **On a phone.** The page asks for the microphone (and the camera for video) when the call starts — the permission is a
  browser setting. An iPhone stops the camera while the page is in the background. The screen is kept awake during a
  video call where the browser allows it.

```yaml
channels:
  chat:
    calls: {enabled: true}     # video: false · turn: cloudflare · relay: true · direct_ok: true · stun: ["stun:…"] · max_min: 60 · only: [anna, janis]
```

`python3 scripts/team_calls.py` prints whether calls are on and whether a relay key is in the system store.

**The top line of a conversation stays in sight (0.90).** «← Team chat», the name and the call buttons no longer scroll
away in a long conversation — in every conversation, with calls on or off.

## From outside — only with sign-in protection

From the internet the chat opens only for a person who has turned on sign-in protection on their page (Face ID, a
fingerprint or the phone code — [CHANNELS.md](CHANNELS.md#protection-from-outside-the-guard-and-sign-in-by-face-id)).
A link alone opens nothing: it shows where to turn the protection on. In the office network and on the computer
itself nothing changes.

Since 0.44 the same holds for the whole page, tasks too, for everyone, by default: safe first. To go back to
«each person decides» (not recommended):

```yaml
channels:
  web:
    passkey: {required: false}   # from outside the tasks page opens by the link alone; the chat still does not
```

A link to a section opened while the entrance is closed leads to the sign-in screen (0.49); files and the page's own
requests get 403.

## The manager on the office computer

`http://localhost:<port>/m/local` opens the manager's own page without a link — only from this very computer (a
request from the tunnel or from the network gets «not found»). The dashboard's «💬 Team chat» block links there.

## Private conversations — how the encryption works, and its limit

Each device makes its own key pair (ECDH P-256, the browser's built-in cryptography) and sends only the public half.
A message is sealed with a fresh AES-GCM 256 key; that key is wrapped separately for every device of the two people.
The company's computer stores the sealed envelope and cannot open it. A device added later cannot read earlier
messages; the conversation shows a line «a new device» so both people notice.

The limit, plainly: the page itself is served by the company's computer. The encryption protects the stored messages
and the way through the tunnel; it does not protect against someone who changes the program on that computer. The page
code also comes through the tunnel: where HTTPS ends at the tunnel operator, an operator who changed that code could
get at the keys. Where HTTPS ends on the company's own computer (optional, [CHANNELS](CHANNELS.md)), the operator only passes encrypted traffic.

The key changes. Every 7 days, when the page is opened, a device makes a new key and signs it with its own signing key.
Messages go to the new key; the old one is erased from the device one day after the time limit of the conversations has
run out — with the default 7 days that is 8 days after the change, never later than 31. A key taken from a device opens
only the messages of its own weeks, not older ones, also not from an old copy of the company's computer. The sender's
device checks the signature and remembers the signing key: a swapped, hidden or older key is not used, the message is
not sent and the page says why. People press nothing, and a planned change shows no «a new device» line.

What it does not cover: a device that was not opened for months changes its key only when it is opened again; messages
written before this version stay under the long-term key until they are deleted. The key does not change with every
message, as it does in dedicated messengers.

The keys of the other person's devices come from the company's computer, and so does the sender's name on a private
message. A changed program there could add a device of its own or put in a message; every added device shows the line
«a new device» in the conversation. A way to compare keys in person is planned.

## Files

Only photos (jpg, png), pdf and voice messages recorded on the page; the type is read from the content, never from
the name. A voice message is up to 2 minutes and lives as long as a text message (`keep_days`), not as long as a photo. On a phone whose built-in recorder returns an empty file
(seen on an iPhone with iOS 15) the page tries a second way and then records the sound itself as a WAV file; if that is empty too, it says
plainly that recording does not work there. The microphone permission of a web app is a browser setting (iPhone: Settings → Safari → Microphone), not a line in the list of apps. Location and other hidden
fields are cut out of a photo before it is saved. A file is given only to a person who sees its conversation.
The phone shrinks a large photo before sending. Disk: about 1 GB for 10 people over 90 days (an estimate for a
team that sends site photos every day).
Since 0.89.6 a recording is made in a format every phone in the team can play: AAC (`.m4a`) where the phone's recorder
offers it (iPhone, newer Android browsers), otherwise the page records a WAV file itself. Before that an Android phone
recorded Opus, which an iPhone with iOS 15 shows as an error instead of playing. Messages recorded earlier stay as they are.

## Commands

```
python3 scripts/team_chat.py           # who takes part, roles, the chain up, where the data is
python3 scripts/team_chat.py purge     # delete everything older than its time limit right now
```
