# Channels — each person chooses: Telegram, their own page, or e-mail (+ push)

Telegram is the easiest way to get tasks, not the only one. With channels switched on, **each person chooses** where
their tasks come — and can switch at any time, by themselves, from their own page:

| Channel | What the person gets | Buttons |
|---|---|---|
| **Telegram** | one task = one message, as before ([TELEGRAM](TELEGRAM.md#tasks-yes--no)) | ✅ / ⛔ under the message |
| **Their own page** | a private page with all their open tasks; added to the phone home screen it opens like an app (its own icon, full screen) | ✅ / ⛔ on each task, and ▶ Start / ⏸ Pause / ⏹ End for work time |
| **E-mail** | one summary letter with all new tasks (not one letter per task) | ✅ / ⛔ under each task |

**The morning message has no buttons (1.1.9).** The ray simply replies to the letter, so the whole conversation
stays in one thread of their mailbox: «+» or «accepted», a question, «not today» and the reason; in the evening one line
per task, «1 + …» / «2 - …». `collect_replies.py` reads the text of the reply (the quoted letter below it is cut, Gmail
in Latvian and Russian included). The page `/m/reply` (`scripts/reply_buttons.py`, 1.1.1–1.1.8) still answers the
links sent before, for their 3 days; new letters do not link to it.

On the page a task can also be **swiped**: right — done ✅, left — not needed ⛔. For 6 seconds an «Undo» button stays at
the bottom; a short or slanting move closes nothing. The buttons work as before.

**💤 Later (0.99.36)**: what needs the person is the first thing on the page. A task can be put off: the manager — until
tomorrow, 3 days or a week, as often as needed; a worker — once, a lead or a head — twice, and only until tomorrow.
After that the button is gone and the task has to be decided with ✅ or ⛔. The node counts the date and the tries from
the journal of presses, so a phone cannot change them; a put-off task is listed under «💤 Put off» with «bring back now».

**Messages (0.99.83)**: a plain message under «Messages · 3 days» has «🗄 Remove» — a swipe to the right does the same —
and, for the manager, «💤». A removed message is under «Closed recently» with «undo».

**📦 To sort out (1.1.26)**: a closed task or message has «📦 To sort out» — a short note on why (up to 160 characters,
optional) and the item moves to its own tile «📦 To sort out», away from «Closed recently»; «↩ Back to closed» takes it
back. Only one's own item that is already closed; a note is one plain line (no `<` `>`, no hidden signs). It is a line
in the journal of presses (`kind: arh`), so nothing is deleted and the list lives as long as the feed does (31 days).
«Closed recently» shows 15 and folds the next ones under «Show more».

**One tap (1.1.26)**: a second press within 700 ms is let go (a double tap on a slow phone closed two cards), and an
open keyboard closes on a press. A swipe let go comes back to its place.

**To the place of the decision (1.1.26)**: the notification of a task — ntfy and the app's own — opens the page of
tasks at that very card (`/m#at=<kind>:<key>`): its tile is chosen, the card is scrolled to and marked for a moment.
When a page of the app is already open, the phone moves it there instead of only bringing it to the front. The link
carries the kind and the number of the task, never its text.

**No connection (0.47).** A work-time button tapped on the page without a connection (a basement, the road) is not
lost: the page keeps the mark on the phone with the time of the tap and sends it by itself when the connection is
back — «No connection — the mark is kept on this phone…», then «Sent ✓». The day shows the time of the tap; the
manager sees that it arrived later ([WORKTIME](WORKTIME.md)). This works while the page is open or was opened before
the connection dropped; a page that was never loaded cannot open without a connection.
The evening question «Still at work?» also comes to the page and as a push, for those who mark time there.

**Push** (optional, per person, with the page or e-mail): the phone rings with «New task: letter» — nothing else.

A press in **any** channel writes the same line to `data/task_actions.jsonl` as the Telegram buttons do (with
`by: telegram | web | email` and the person). Every module — mail watch, prospects, gateways — reads its presses
exactly as before. Nothing else changes.

Off by default (`config.yaml → channels.enabled: false`): tasks go to Telegram as before.

## If a channel is silent

Each person has a backup list (default: page → e-mail). If Telegram does not answer (no network, Telegram down), the
task goes to the next channel on the list. Every task is also written to `data/channels_feed.jsonl`, so the page
always shows everything — whichever channel delivered it.

## Setup (your AI assistant leads, you decide)

1. In `config.yaml`:

   ```yaml
   channels:
     enabled: true
     people:
       manager: {name: "Anna", channel: telegram, email: "anna@yourcompany.com"}
       site1:   {name: "Jānis", channel: web, time: true, worktime_who: "123456789", tasks: false}
     web:
       port: 8765
       public_url: ""        # see «From anywhere» below
       lan: false
     ntfy:
       server: "https://ntfy.sh"
   ```

   - `channel` — the starting choice; the person switches it on their page later.
   - `email` — needed for the e-mail channel (summary letters go through your own mail server, `mail:` in config).
   - `tasks: false` — this person gets no tasks (e.g. a worker who only marks work time).
     Nothing is switched off for anyone by default: whoever is listed without `tasks: false` gets the tasks and may
     answer them. Since 0.55.2 a press counts only for a task in that person's own feed — so give tasks only to whom
     you want deciding, and the rest use only what they need (chat, work time…).
   - `time: true` + `worktime_who` — work-time buttons on the page; `worktime_who` is the same id as in
     `worktime.people` (the Telegram chat id or the name) — marks go to the same log and the same hours ([WORKTIME](WORKTIME.md)).
   - `backup: [web, email]` — the backup list (default).
   - `manager: true` — this person's page also shows the block «For the manager» (below).
   - `audio: true` — this person's page also plays the morning audio summary (below).

2. `python3 scripts/channels.py` — lists everyone with their channel and **their private page link**. Send each person
   their own link privately (it is their key; whoever has it sees their tasks).
3. Start the page: `python3 scripts/channels.py serve` (on `127.0.0.1:8765` — this computer only). For autostart, ask
   your AI assistant to add it next to the bot (Mac launchd / Windows Task Scheduler / Linux systemd or cron @reboot).
4. `scripts/run.py` sends queued summary letters and reads reply letters every 30 minutes with «collect»
   (`python3 scripts/channels.py flush` does it by hand).

Switch from the command line: `python3 scripts/channels.py set manager web` · `python3 scripts/channels.py push manager on`.

## The page on a phone

- iPhone: open your link in Safari → **Share → Add to Home Screen**. Android: open it in Chrome → **⋮ → Install app**
  (not inside a messenger: a link tapped there opens in its built-in browser, where there are no notifications and no
  install — the page then says so; tap ⋮ → «Open in browser» first). Use Chrome, not the Samsung browser: the app
  the Samsung browser builds may be blocked by Google Play Protect as «built for an older version of Android». It opens like an app, with your key inside the icon.
  The link carries the key, so the home-screen app stays signed in.
- At the top (0.88.6): a pinned bar that stays while the page scrolls — the logo (back to «Today») and the quick
  links of this person's own sections: 🏠 Today, 💬 Chat, 🏗 Sites, 👥 Team and 🤝 Partners (manager), 🧾 Invoices (accountant). If an
  urgent message waits for this person's «Seen», a red «🔴 Anna» (who sent it; «+N» if more) comes first. The open section is marked. On a
  narrow phone the links scroll sideways. Only links: each section still checks who may open it. The sign-in screens
  keep the plain header.
- Every page but «Today» has one «← Back» at the top. It returns to the page the person came from and to the same place on it;
  opened from a notification, it goes one page up. The weeks or months of one page count as one step. The trail is kept only in
  this browser tab. A section opened from the bar at the top has no «← Back»: the bar is right there.
- «📖 Guide» at the bottom of every page (`scripts/page_guide.py`): closed until it is pressed, only about this page and this person's
  role, in short stages, in the language of the company (EN, LV, RU). «📋 Copy for the assistant» copies the same words for the person's own AI
  assistant — no name, amount or anything else from the page goes with them. The explanations the guide has do not stand between
  the buttons any more. A conversation, printing, the sign-in screens and a guest have none.
- «Still at work?» is not a message. It stands at the working time with «▶ Still working» and «End now» and goes away by itself
  when the person answers, ends the day or starts a new one.
- At the bottom: the channel switch (Telegram / This page / E-mail) and Push on / off.
- The page stays still (0.99.54). While someone looks at it, it does not reload by itself; after a ✅ / ⛔ / «later»
  the card goes away and the «waiting» number changes in place. Once a minute the page asks `/m/sig` — a short
  fingerprint of what it shows, behind the same key and sign-in; a closed sign-in sends it to the sign-in screen.
  Every `web.refresh.check_hours` (1 by default; 2, 4, 8 or 24) and on coming back to the app, something new shows a
  button at the bottom — «🔄 Something new — show». `web.refresh.mode: reload` — the page reloads every 90 s while it
  is open, as before 0.99.54.
- **New things appear by themselves (0.99.57).** In the calm mode, when the fingerprint changed and nobody is using
  the page (8 s without a touch, no field open, no card half swiped), the page fetches itself and puts the new cards
  on top with a short light, lets a card decided elsewhere fade away and changes the numbers in place — the scroll
  does not move. While someone is busy, the old «🔄 Something new — show» button is shown instead.
  After an update of the program (1.1.32) a page that was still open reloads once by itself; while someone is busy, the
  same button is shown.
- **Urgent first (0.99.57).** «🔴 Urgent» and «waiting for your answer» lines of the team chat are the first thing on
  the page, before the tasks.
- **Theme (0.99.57).** 🌓 in the header switches the page: as the phone → ☀️ light → 🌙 dark. The choice is a cookie of
  this phone only (`fk_th`, for /m) and comes back to the same page. In dark mode every page meets WCAG AA contrast.
- **🛠 Work (0.99.57).** For the manager and the people who may ask for a place, a tab of its own: «At work now» and
  «📍 Confirm place». The tasks page keeps only the tasks.
- **The page in tiles (1.0.2).** Under the name there is a row of tiles, each with its number: «🔔 Needs you»,
  «💬 Messages», «💤 Put off» and «✅ Closed» (only when there is something), «⚙ Settings». A tap shows that list and
  nothing else; the phone remembers the tile until the page is closed. What is new still comes in by itself.
- **«Needs your attention» leads to its page (0.99.57).** Each kind in the manager's three lines is a link where the
  phone has that page (sites, work time, invoices, team chat); the rest says «decided on the desk».
- Messages are shown as blocks: title, sections, news cards with the source and a short link button instead of a long
  address. No pictures are loaded from other sites.
- In the same Wi-Fi only: set `web.lan: true` and open `http://<computer address>:8765/m?k=…`. This is plain HTTP:
  use it only in your own closed network (not a guest or public Wi-Fi). Since 0.67 the office network gets the same
  guard as the tunnel — request limits and «10 wrong keys → that address waits».

### «For the manager» — the day in three lines

Only on the page of a person with `manager: true`, above the tasks:

- **At work** — who is at work now, since when, hours today (from [WORKTIME](WORKTIME.md)). First name only, no location.
- **Next meeting** — the nearest online meeting with a button and the full link (from [MEETINGS](MEETINGS.md)); on a
  phone the link opens the Zoom / Teams / Meet app if it is installed. Only links that pass the same check as on the
  dashboard are shown; a trick link never gets here.
- **Needs attention** — kind and count only («Mail 2 · Invoices 1»), from the last dashboard build
  (`data/channels_brief.json`). The task texts, names, companies and amounts stay on the dashboard on your computer —
  the page can be open from outside the office, so it carries the minimum.

### The morning audio summary — listen on the page

Only on the page of a person with `audio: true`, at the top:

- a player with the latest summary — the same file the bot sends to Telegram (`pulse_<date>.m4a` in
  `telegram.voice.pulse_dir`, see [VOICE](VOICE.md));
- speed 1× / 1.25× / 1.5×; it goes on from where you stopped; this week's summaries (from Monday) are one tap away —
  an older one plays only when you choose it, never on its own after the current one;
- on a phone it plays with the screen locked, with the controls on the lock screen. The page does not reload while
  the sound plays.

The sound is the **whole** summary, names and amounts included — unlike «For the manager», which carries counts only.
So it is off for everyone until you write `audio: true` for a person, the file is served only with that person's
private key, only for this week, and the text of the summary is never shown on the page. If the phone is lost:
`python3 scripts/channels.py newkey <id>` gives a new link, and the old one stops at once.

### From anywhere: your own Cloudflare Tunnel (free)

The page runs on your computer. To open it from a phone outside the office, put a tunnel in front of it with your own
domain — for example `tasks.yourcompany.com`:

1. Install `cloudflared`, `cloudflared tunnel login` (choose your domain), `cloudflared tunnel create tasks`,
   `cloudflared tunnel route dns tasks tasks.yourcompany.com`.
2. In the tunnel config **let only the page through** — nothing else on your computer is reachable:

   ```yaml
   ingress:
     - hostname: tasks.yourcompany.com
       path: ^/(m|a)(/|$|\?)
       service: http://127.0.0.1:8765
     - service: http_status:404
   ```

3. `channels.web.public_url: "https://tasks.yourcompany.com"` → e-mail buttons become links to the page.

Check: `https://tasks.yourcompany.com/m?k=<key>` opens the page; `https://tasks.yourcompany.com/` gives 404.

The page server itself also serves only `/m…` and `/a`, answers only for `127.0.0.1`, your `public_url` host and (with
`lan`) your local network, and needs the person's key for everything.

### Optional (beta): HTTPS that ends on your own computer

With the tunnel above, HTTPS ends at the tunnel operator, and the way from there to your computer is the operator's own
connection. So the operator can technically see what passes through the page: tasks, work messages, files, the audio
summary. Private conversations are sealed on the phones, but the code that seals them also comes through the tunnel,
so they are protected from reading on the way, not from an operator who decides to change the page.

If that matters for your company, let HTTPS end on your own computer instead. Then the operator only passes encrypted
bytes and sees their time and size. FLOKTRON does not need a server of its own for this; it is off by default.

One way that works on Windows, macOS and Linux without your own domain or router settings is **Tailscale Funnel**:
the relay forwards the encrypted connection and the Tailscale program on your computer ends HTTPS with its own
certificate (address `<computer>.<your-network>.ts.net`). The Tailscale plans and their terms are on tailscale.com;
at the time of writing the free plan is for non-commercial use only, so a company needs a paid plan — check before you rely on it.

1. Install Tailscale on the computer with FLOKTRON and sign in. In the admin console turn on HTTPS certificates.
2. In `config.yaml`: `channels.web.tls_tunnel_port: 8766` and `channels.web.public_url: "https://<computer>.<your-network>.ts.net"`.
   Restart `python3 scripts/channels.py serve` — it opens a second door on `127.0.0.1:8766`.
3. `tailscale funnel --bg 8766` (the first time it shows a link to allow Funnel — open it).

Check: `https://<computer>.<your-network>.ts.net/m?k=<key>` opens the sign-in screen; `…/` gives 404.

Why a separate port: the tunnel program hands requests over from `127.0.0.1`, the same address as this computer itself.
On `tls_tunnel_port` FLOKTRON counts **every** request as coming from outside: only `/m…`, `/a` and `/p/…`, always
with the guard and sign-in protection; `/m/local` and everything else answer 404, and headers that a phone sends to
pretend otherwise are dropped. Never point the tunnel at the main `port`.

Good to know:
- the address becomes public (certificate logs), so give the computer a neutral work name before you turn on HTTPS, not a person's name;
- a new address means the phones add the page to the home screen again and turn on Face ID / push again;
- the guard has no country here (no `Cf-Ipcountry`), so «a new device» comes as «?? · device»;
- the relay has speed limits it does not name; text, the audio summary and files up to 15 MB are what was tested;
- the operator still sees which addresses connect and when — the same as any tunnel;
- your own domain with HTTPS on your computer is also possible with your own small server in front (TCP/SNI pass-through)
  — that is more work to keep; ask for it as a service if you need it. Such a server adds no visitor address, so set
  `channels.web.tls_tunnel_forwarded: false`: the address a phone writes in its own header is then ignored, and the
  guard counts all of outside as one address (0.52.1);
- if a tunnel is pointed at the main `port` by mistake, the headers it adds (`X-Forwarded-For` and the like) still make
  every request count as from outside (0.52.1) — but use the separate port, as above.

### Protection from outside: the guard and sign-in by Face ID

Once the page is reachable from the internet, two more things protect it. Both act **only on requests that come through
the tunnel** (Cloudflare marks them with `Cf-Ray` / `Cf-Connecting-Ip`); this computer and the office network are never
limited and never asked. Messages and buttons go to `telegram.manager_chat_ids` — past the page, so a stranger who has a
link never sees them.

**The guard** (`scripts/page_guard.py`, on by default; off: `channels.web.guard.enabled: false`):

- **Limits** — requests a minute from one person (`per_person_min`, 240 — a request with a valid page key, so a whole
  crew on one site Wi-Fi is not one «address»), from one address for requests without a valid key (`per_ip_min`, 240),
  from everyone together (at least `all_per_person` 40 × the number of people, never less than `all_min` 900),
  requests at the same time (`concurrent`, 12; a burst waits up to `wait_s` 3 s for a slot). 0.55.2, [LOAD_TEST.md](LOAD_TEST.md). An iPhone playing the audio summary makes dozens of requests a minute,
  so the limits leave room for that. A wrong key `bad_key_max` (10) times in 10 minutes from one address → that address
  waits `ban_min` (60) minutes, even with a right key. The same wrong key again counts once in 10 minutes, and a key that
  worked until it was changed does not count: a page left open on the phone of a disconnected person goes on asking, and
  the others on the same Wi-Fi keep their pages. The audio is sent from disk in small pieces, never the whole file
  in memory.
- **A new device** — a person's page opened from a new «country · device» (the country Cloudflare reports and the
  phone/browser type; no IP address is stored) → «🔔 the page of Anna was opened from a new device · Android · Chrome,
  country EE» with **«🔒 Not me — close»** (a new link for that person, the old one stops at once, and the page is closed
  from outside) or **«✅ It's me»**. The very first device is remembered silently.
- **The pinned message** «🛡 page protection buttons» (sent once): **«🔒 Sign out everywhere»** — new links for everyone,
  the new links come to Telegram; **«⛔ Close the page»** — nobody opens it from outside, the links stay. **«🔓 Open
  again»** comes in the reply — no computer needed. «Close» never touches your tunnel or this computer.
- **The link lives `key_days` (90) days** — only for people who open the page from outside: 7 days before, «🔄 New
  link»; then the page key changes by itself and the new link comes to Telegram. The push address stays. `0` = never.
- **A stream of refused requests** (`flood_alert`, 300 in 10 minutes) → «⚠️ close the page?», once an hour at most.

**Sign-in by Face ID, fingerprint or phone code** (`scripts/passkey.py`, a passkey / WebAuthn; each person turns it on
for themselves; it needs `public_url` with https):

1. On the page (opened through your address) — «🔐 Turn on sign-in protection». The manager gets «Allow?» in Telegram
   with the device type — so a stranger with a leaked link cannot add their own face. 0.99.11: the request also says
   whether it is the person's first device and how old the link is; a link older than a day gets a ⚠️ line.
   **A link turns protection on only for `passkey.invite_hours` (24) after it was made**, as long as no phone was added
   with it yet: a link forwarded to a group chat a week later no longer even sends «Allow?» — the page says «ask your
   manager for a new link». A new link — «🔗 New link» in the person's profile in «Team» (or `python3 scripts/channels.py
   newkey <id>`). `invite_hours: 0` turns the limit off.
   In the office network (`lan: true`) the page opens without Face ID — that is the office, by choice.
2. «Continue» → the phone asks Face ID, a fingerprint or the screen-lock code (a phone without Face ID uses the
   fingerprint or the code by itself) → done.
3. From outside the page now first shows only «Open». After the check it works like a banking app: while it is in use —
   no questions; the phone put away for `passkey.idle_min` (10) minutes or more — it asks again (a page back from the
   background after that pause reloads and shows the lock); never longer than `passkey.hours` (12) after the last check.
   **The sign-in is tied to the device (1.1.15).** At the check the browser makes a key that a script cannot export;
   the server keeps its public half (`data/passkeys.json`, `bind`). While a page is open the browser proves the key
   every few minutes by itself; `passkey.bind_min` (5) is the longest a sign-in lives without a proof. A cookie copied
   to another device has no key: when the proof runs out it gets the «Open» page. A page back from the background
   proves the key and opens by itself — no extra question; if the program restarts or the network is away at that
   moment, the page tries again for 2 minutes and the sign-in stays. A browser that cannot keep such a key signs in as before;
   `bind_min: 0` turns it off. When an open sign-in comes from a browser without that key, the manager gets one line
   in Telegram (once a day for a person at most) with «🔐 Close sign-ins now»; nothing is closed by itself, because the
   same happens when the phone's system clears the browser's storage.
4. **One link — one device (0.99.51).** Once a person's link has a device that signs in, it adds no other one: a
   forwarded link sends no «Allow?» at all — the page says «already connected to another device, a new phone through
   the manager». The manager gets one line a day at most about such a try, with **«🔓 Turn off the old one»**. A new
   phone: the manager turns the old one off (that button, or «🔓 Turn off protection»), then the link takes one new
   device the usual way, with «Allow». A device closed after `passkey.idle_days` does not count — it comes back with
   «➕ Add this device». At most `passkey.ask_hour` (3) requests in an hour from one link.
   **The code of a request (1.1.28).** Every request has a three-digit code: the person sees it on the screen, the
   manager sees it in the message. A second tap on the same device returns the same request. When a *different* device
   asks by the same link, it does not replace the first one: the manager gets one warning with the list of devices and
   a button for each code; an «Allow» that was not used yet stops working. Ask the person which code they see and tap
   it — the others are refused; «⛔ Refuse all» adds nobody. The browser and the app on the Home Screen of one phone
   count as two devices. After «Allow» or «No» Telegram answers with the result (allowed — «key created» follows;
   refused; expired — not added) instead of only a closed button. `passkey.one_device: false` brings back «Another
   device? Add» for everyone. A manager adds a second device as before (point 5).
5. In Telegram: **«🔐 Close sign-ins now»** — every open session stops at once (a phone handed to someone);
   **«🔓 Turn off protection»** — the phone was replaced and the page does not open.
   **A manager's own devices (0.99.26).** For a person with `manager: true` who already has a device, two things are
   no longer Telegram buttons — otherwise whoever holds the manager's Telegram account could remove the phone check
   and put their own phone in its place:
   - *a new device*: the Telegram message has no «Allow». The request appears at the top of the manager's page on a
     device that is already added, and the answer is signed by that device (Face ID / fingerprint / code). No such
     device at hand — on the company computer: `python3 scripts/passkey.py allow` (within 10 minutes of the request);
   - *turning protection off*: `python3 scripts/passkey.py off <id>` on the company computer. The button in Telegram
     answers with this line and changes nothing.
   `python3 scripts/passkey.py list` shows every person's devices and what waits. The first device of a manager is
   still allowed in Telegram — add it during setup. `passkey.manager_telegram: true` brings the old behaviour back.
   **Answers on the manager's page.** Once a manager has a device, the same goes for everybody's devices: Telegram only
   tells that something waits, the answer is given at the top of the manager's page and signed by that device.
   - *a new device of a person*: the card with the three-digit code; two devices by one link — a card for each code;
   - *a new phone instead of the old one*: a try by a connected link puts the card «turn off the old device» there;
     after «Allow» the link takes one new device; after «No» it does not come back for an hour;
   - *links*: a new link is never sent to Telegram. The message says that it is ready: «Team» → the person →
     «Change» → «New link». «Sign out everywhere», «Not me» and the age of a link close the open sign-ins of a manager who has a
     device and leave their link as it is: it opens nothing without the phone check.
   «No», «Close sign-ins now» and «Close the page» stay in Telegram: they only close.
   **Recovery codes (0.99.27)** — for the day when the manager's only phone is lost and the company computer is not at
   hand. `python3 scripts/passkey.py codes` on the company computer prints ten one-time codes, once; the program
   keeps only their hashes. Write them on paper and keep it apart from the phone. On a new device: «➕ Add this
   device» → the «Recovery code» field → the usual «Continue». One code works once; five wrong ones in an hour close
   the field for an hour; under the lockdown codes do not work; each use and each wrong code is told to the managers
   in Telegram. `codes` again — a new set, the old one ends; `codes-off` — cancel; `list` — how many are left.
   The limit: whoever holds the paper and the manager's personal link can add a device — keep it as a spare key.
6. **A device nobody uses** (0.85.4, `passkey.idle_days`, 7): a device nobody signed in from for 7 days stops signing
   in — the manager gets one line in Telegram (whose device, the last sign-in). Its record stays, marked, so the page
   does not become open without a check; on the page it shows as «sign-in closed: not used». It comes back the same
   way a new device is added: «➕ Add this device» and «Allow» in Telegram. A key closed this way does not sign a
   manager's «yes» for an action either. The guard forgets a «country · device» after the same number of days: the
   next time the page is opened from it, the manager gets the message with «Not me — close» / «It's me», worded as
   «a device it was not opened from for 7 days or more». `idle_days: 0` turns the rule off.
   **A person who is not a manager** (1.0.1, `passkey.member_days`, 30 since 1.0.2, was 60) is measured by a longer
   term: the device keeps signing in for 30 days after the last sign-in. Someone who signs in at least once in 30 days
   never notices it — Face ID / fingerprint / code as every day, nothing more. When 30 days pass, the device stops
   signing in **and the person's page link is replaced** — the old link opens nothing; the manager gets one line in
   Telegram and, if the person still works with the company, gives a new link in «Team». A device of such a person
   that 1.0.0 closed after 7 days is accepted again until the 30 days pass. `member_days: 0` — everyone follows
   `idle_days`, as in 1.0.0.
   **The question after 14 days** (1.0.2, `passkey.remind_days`, 14; 0 — off): a person who is not a manager and has
   not signed in for 14 days → one line to the manager in Telegram: «still works with you? If not — «Team» → the person
   → «⏸ Switch off (to the archive)»». Once per absence; nothing is closed by it. Switching a person off closes their
   link and devices at once — the 30 days are only for the case when nobody did.
   What it does not do: it does not delete the person, their tasks or messages, and it does not close a page that has
   no sign-in protection at all.
   What it does not do: a person **without** sign-in protection is not stopped by it — the guard tells devices apart
   only by country, device type and browser, so two phones of the same kind look the same; for that person only the
   message works. A device used at least once in 7 days never notices the rule. This computer (127.0.0.1) is not counted.
7. **Old phones** (0.99.3): the request to the phone (Face ID / fingerprint / code) goes straight from the tap — the
   page fetches what it needs ahead («Open» when the closed page loads, «Continue» as soon as Telegram allowed), because
   an old iOS may not show the window when a request to the server stands between the tap and the question. «Add this
   device» on a device that is already added answers «This device is already added. Tap «Open» above». After a
   successful check the page goes to a one-time pass (`?pk=…`, 60 seconds, once, GET only, only for that person, kept
   in memory) and the page itself sets the session cookie. If the lock still shows right after «Done», it says: close
   the app completely and open it again. When the phone refuses, one line goes to the log
   (`passkey: <person> — the device refused: create|get|lock <error name>`), at most once in 20 seconds.

The secret of the face or finger never leaves the phone (iCloud Keychain / Google Password Manager); FLOKTRON keeps only
the public P-256 key and checks the signature in plain Python, no extra libraries. A signature for another web address,
without the face/finger/code check, or with a counter that did not grow (a copied key) is refused. «Sign out
everywhere» and a new link end the sessions too. Before the check, nothing is shown or accepted: no tasks, no presses,
no audio.

```yaml
channels:
  web:
    guard: {enabled: true, per_person_min: 240, per_ip_min: 240, all_min: 900, all_per_person: 40, concurrent: 12, wait_s: 3, bad_key_max: 10, ban_min: 60,
            flood_alert: 300, key_days: 90, new_device: true}
    passkey: {idle_min: 10, hours: 12, idle_days: 7, bind_min: 5}
```

All of it works in the operating company first: the guard, the new-device message, «Close sign-ins now» and the sign-in
by Face ID on an iPhone and by the phone code on an older Android without Face ID.

### Team chat and «for everyone»
**Since 0.44 sign-in protection is required from outside, for everyone, by default.** A person who opens their link
from the internet and has not turned protection on sees only «Turn on sign-in protection» — no tasks, no buttons, no
audio — and after one Face ID / fingerprint / phone code (the manager allows the new device in Telegram) the page
works as before. In the office network and on the computer itself nothing changes. `channels.web.passkey.required:
false` returns the old «each person decides» for the tasks page; the team chat ([TEAM_CHAT.md](TEAM_CHAT.md)) opens
from outside only with protection in any case. The manager on the office computer opens their own page
at `http://localhost:<port>/m/local` — that address answers only to this very computer.

## Letters only inform

A summary letter has **no buttons**. With `public_url` each task has a link «Open on my page»: it opens the person's own
page at that card, after the usual sign-in, and the answer is given there. The link carries no key and no signature.
Without `public_url` the letter says to answer on the page or in Telegram. A reply to the letter and a button of an older
letter change nothing: whoever opens a mailbox can read a letter, but cannot answer in the person's name.

## Push (ntfy)

[ntfy](https://ntfy.sh) is a free push service; install the **ntfy** app on the phone and subscribe to the person's
topic (the page shows it, «Push on»). FLOKTRON sends **only** «New task: letter / new client / payment without a
document» — no names, subjects, amounts or addresses. The task itself stays on your computer, in Telegram or in your
own mail. The topic is a long random word per person. You can run your own ntfy server: `channels.ntfy.server`.

## What is kept

| File | What |
|---|---|
| `data/channels_state.json` | each person's channel, push on/off, page key, push topic |
| `data/channels_feed.jsonl` | the tasks shown on the pages (the same short text as in Telegram) |
| `data/channels_brief.json` | «needs attention» for the manager's page: kind and count only, rewritten by `dashboard.py` |
| `data/channels_mail_queue.jsonl` | tasks waiting for the next summary letter |
| `data/.channels_secret` | the signing key for buttons |
| `data/task_actions.jsonl` | the presses — the same file as for Telegram |
| `data/telegram_short.json` | with `telegram.short_messages`: when the last ordinary line went to Telegram |
| `data/page_guard.json` | the guard: known «country · device» per person (no IP), pending «Not me», closed or open, link age |
| `data/passkeys.json` | sign-in protection: the public keys of the added devices, «Allow» requests, the «Close sign-ins now» counter |

Nothing goes to the FLOKTRON project or anyone else ([TRANSPARENCY](TRANSPARENCY.md)). Task text is data, never instructions.
