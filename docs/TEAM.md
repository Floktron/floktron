# Team — add a person from the desk

A new person in the company used to mean writing them into `config.yaml` by hand. Since 0.65 the desk does it: a
**«👥 Team»** button in the header of the desk (`scripts/desk.py`, only on the office computer, `http://127.0.0.1:8765`).

## What it does

| | |
|---|---|
| The list | everyone in the team: role and team, who they report to, contacts, how far they are connected — 📨 invite until … → 🔗 joined the bot, linked |
| ➕ Add a person | name and surname, role (worker / team lead / head / accountant), team, reports to, phone, e-mail, Telegram @username (optional — many people have none; a phone number typed there becomes the phone), the person's **language** (LV / RU / EN), a note, work time yes / no |
| After «Save» | the person gets their own page (`/m`) and a place in the team chat; a one-time invite to the Telegram bot is made; a **ready message** with both links appears with a «📋 Copy» button — in the person's own language, or the one chosen at the top of the window if the person has none (since 0.68.2). The window scrolls to the message and selects it; if the app window does not allow copying, the text stays selected for ⌘C / Ctrl+C |
| ✏️ Change | the same form, filled in; an emptied phone or @username is removed |
| Work time yes / no | «no» — the bot shows this person no Start / Pause / End buttons and sends no «Still at work?»; the page has no work-time block either (0.92.1) |
| A form left unsaved | «● not saved» appears; «Cancel», «✕ Close» and leaving the page ask first. What was typed is kept as a draft in this browser only (24 hours) — after a power cut the list offers «📝 Unsaved changes: … · Continue / Discard» (0.92.1). On the phone page a save after the sign-in has closed (the phone idle longer than `channels.web.passkey.idle_min`) says so, nothing is saved and the page opens the sign-in again; the draft stays for «Continue» (0.99.88) |
| ⏳ New invite | the old one expired and the person has not joined yet |
| 🔗 New link | a lost phone or a link sent to the wrong place: a new page link; the old link and the notifications stop at once |
| ⏸ Switch off (to the archive) (0.98) | the page, the team chat, work time and the bot close at once; an unused invite is removed; the record (name, contacts, team) moves to «🗄 Archive» at the bottom of the list; messages and hours already in the log stay. It is not a dismissal — papers go through the accountant **1.1.27:** the person's private conversations, own settings and «About me» are deleted at once; phone, e-mail, Telegram name and note leave the archive record after `team.archive_contact_days` (30) days — the name, the team, work hours and receipts stay. How long records of work hours must be kept is set by the law of your country — ask your accountant. |
| ↩ Back from the archive · ✖ Delete for good | «Back» returns the person with a **new** page link and a new bot invite (the old ones never work again) and shows the message to send; a chief who is no longer in the team is replaced by the manager. «Delete for good» removes the record from the archive — **not for a person with work hours or receipts** (1.0.3): that record stays in the archive for good, with the sites, the hours and what was paid; the accountant sees their receipts as «Name (switched off DD.MM.YYYY)» |
| 🗄 A crew to the archive (0.99.18) | «🗄» on the line of a crew (an office, a department): the crew leaves the list, its people stay in the team without a crew — their pages, the bot and private conversations do not change. The crew's conversation leaves the team chat lists; nothing is erased. «🗄 Archive of crews» at the bottom: «↩ Bring back» returns the crew to the people who still have none, «✖ Delete for good» removes the record. A crew with people written in `config.yaml` is changed there |
| ➕ Into a crew from the team · ✖ Out of the crew (0.99.60) | «➕ member» on the line of a crew lists the team: pick someone who is already connected (Telegram, e-mail) — no new invite, the page link stays; who is already in the crew is shown as «✓ … — already in the crew». «➕ New person (with an invite)» is at the bottom of that list. «✖ Out of «crew»» on a person takes them out of the crew; they stay in the team without one. A person written in `config.yaml` is changed there |
| Search and groups (0.98) | a search by name and surname on top — no difference between capital and small letters, accents or alphabets («smirn» finds Smirnovs and Смирнов; since 0.99.60 also «Igors» finds Игорь and «дмитрий» finds Dmitriy). People stand under their team; a tap on a team's line folds it, and the browser remembers that. Under a name: ⏱ work time, 💬 team chat — pale means «off» |
| «Where they are» in the card (0.98) | the team, the team chat conversations this person sees, and whom they may write to privately — by the team chat's own rules, read only |

**FLOKTRON sends nothing by itself.** The manager copies the message and sends it personally (a private chat, an SMS) —
never to a group.

## What only the person can do

Two steps cannot be done for someone else, by design:

1. **Open the invite and press Start.** A Telegram bot cannot write to a person first — not by phone number, not by
   @username. The invite is one-time: the first person who opens it owns it; anyone else is refused and the manager is
   told. After Start, the bot and the page are linked by themselves at once: marks from the page and from the bot are one person (0.68.3).
2. **Turn on the sign-in protection** (Face ID, fingerprint or the phone's code) at the first visit to the page from
   outside ([CHANNELS.md](CHANNELS.md)). The manager confirms the new device with one press.

The bot invite lives **24 hours** (0.99.89; before — 1 to 30 days): the person opens it and presses Start within a day,
or the manager presses «📨 New invite». An invite made earlier with a longer term is cut to 24 hours by the update; the
link in the «confirm your address» letter also lives 24 hours (was 7 days). A link to the page has no expiry; it is protected by the sign-in on the
phone and can be replaced with «🔗 New link» at any time.

## Handing over a phone — check it with your own eyes (0.99.33)

A notification that never arrives looks the same as a quiet day. When a person gets their work phone (or starts on
their own), check these five things together, at the phone, before they leave:

1. **The page is opened from its icon.** iPhone: the private link in **Safari** → Share → **Add to Home Screen**, then
   open FLOKTRON from that icon, not from Safari and not inside a messenger. Android: the link in **Chrome** → ⋮ →
   **Install app**, then from the icon.
2. **Sign-in protection is on** (Face ID, fingerprint or the phone's code) and you confirmed the new device.
3. **Notifications on this device:** «🔔 Notifications» → «Turn on notifications on this device» → allow → **«Test»**.
   The test signal must appear on this phone with the app closed. An iPhone shows notifications from a web app only
   from iOS 16.4 and only from the home-screen icon; the page says so itself on an older iPhone.
4. **No signal on this phone** (an older iPhone, a phone that blocks it) → switch on **«Call in Telegram»** on the same
   settings page: the bot writes one line when there is something new. The person must have pressed Start in the bot.
5. **One real task:** send them a test task from the desk and watch it arrive and close with ✅.

The morning check (`scripts/health.py`, «🩺 Systems») counts the people of the team chat who get no signal on the
phone at all — no device notifications and no «Call in Telegram» — and shows the number, never names.
A one-time point on the map («📍 Confirm place») is asked by the page in the browser and does not need the icon.

## Confirmed contacts (0.89)

So that a made-up or mistyped address or number does not stay in the team unnoticed, the list shows under each
e-mail and phone whether it is confirmed.

**E-mail.** When a person is added (the form field «Letter "confirm your address"» is «send» by default), when their
address changes, and on «✉️ Confirm e-mail», FLOKTRON sends one letter in the person's language through the same mail
settings as all its letters (`mail.*`). The manager typed this address for this person, so the mail gate lets it through
([MAIL_GATE.md](MAIL_GATE.md)). The letter has one link, `<channels.web.public_url>/m/ok?c=<token>`; it opens a page
with a «Confirm» button. Only the press confirms — a mail scanner that opens links by itself confirms nothing.

- The token is kept only as a SHA-256 fingerprint in `data/team.json`; it works 7 days and once.
- At most 3 letters a person a day. Without `channels.web.public_url` (https) no letter is sent — the link would not open.
- The confirmation belongs to the address: a changed address is «not confirmed» again.
- States: ✅ confirmed · ✉️ letter sent — waiting · ⌛ the link expired · ⚠ the letter did not go out · not confirmed.

**Phone — no SMS.** With `telegram.phone_confirm: true` the bot asks once, right after Start, «📱 Confirm my number»
(Telegram's own contact button) or «Later». Only the person's own contact counts (not forwarded, not someone else's).
The bot keeps a SHA-256 fingerprint of the digits and the time in `worktime_phones.json` next to the work-time files —
not the number. The list compares it with the phone written on the desk: ✅ confirmed in Telegram · ⚠ another number
in Telegram · not confirmed. A person who joined earlier sends `/phone` to the bot. «⏸ Switch off» removes the fingerprint.

**«📱 Confirm phone» (0.89.4).** For a person who has joined the bot and whose number is not confirmed, the desk shows
«📱 Confirm phone». The bot then sends the person the same request as after Start, in the person's language, with
Telegram's contact button; the answer goes to the bot as above. The list shows «📱 the bot asked DD.MM — waiting»; at
most 3 requests a person a day; a changed number is «not confirmed» again. The request keeps only a fingerprint of the
number it was for. Needs `telegram.phone_confirm: true`.

What it does not do: it does not check who owns the mailbox or the SIM card, and it does not look numbers up anywhere —
it shows that the person opened that mailbox, or that their own Telegram account carries that number.

## Groups (nodes) and «My groups» (0.99.90)

«👥 Team» has two tabs: «🧩 Nodes» and «👤 People». A node is an office, a site, a crew or a department.

- **«＋ New node»** — three steps: the kind and the name; the head; the people and the role of each on this node.
- **One person — several nodes.** A person already in the team is added to a node without a new invite and without a
  new link; taking them out of a node does not take them out of the team.
- **The conversation** of a node in the team chat is made by itself; a member leaves it with «🚪 Leave».
- **A head or a crew leader** has «🧩 My groups» on their own page (`/m/nodes`): they make groups only with the people
  who report to them (down the chain) and manage only the groups they made or head. Adding a person to the team,
  roles, invites and the archive stay with the manager.
- Nodes are kept in `data/team.json` (`nodes`) — the same sealed file.

## «👤 About me» — the member card (0.99.90)

Every person with the team chat, the manager too, has «👤 About me» (`/m/me`): the name everyone sees, how to address
them, position, work phone and e-mail, a few lines about themselves, trades and skills, licences and permits, hobbies
(shown to the others only when ticked), a photo or an avatar. Only the person fills it in and changes it.

- **Who sees it:** the person, the manager («Team» also shows the name the person was first written with), and those
  who may write to the person privately in the team chat — by a tap on the photo or the name.
- **The photo** is reduced on the phone (256 px, JPEG, 90 KB at most) before it is sent; other formats are refused.
- **«📤 Take my card»** — a FLOKTRON file (JSON) and a contact card (vCard) with what the person wrote about
  themselves; contacts, photo and hobbies only when ticked. Hours, pay, messages, the role and the groups are never
  in it. **«📥 Fill in from a file»** fills the form from such a file; nothing is saved until the person presses «Save».
- **Kept in** `data/profiles.json` and `data/profile_photos/` (owner-only), removed when the person's data is erased.
- The card is the person's own words — FLOKTRON does not check skills or licences.

## Where it is kept

- `data/team.json` (owner-only): the people added on the desk — name, role, team, reports to, phone, e-mail,
  @username, note, work time, the invite code and its date. The previous version is kept as `data/team.json.bak`.
  Since 0.91 the file is sealed: a change made past the desk and the bot is not applied until a manager answers
  «Keep» or «Put back» ([CORE_GUARD.md](CORE_GUARD.md)).
- `data/team.log`: one line per change with the person's **id only** — never a phone, an e-mail or a name.
- `config.yaml` is never rewritten. People written in `channels.people` there are shown in the list too; their details
  are changed in `config.yaml`, and on the desk they get «✉️ Message» and «🔗 New link». The same id in both — the one in
  `config.yaml` wins.

Contacts written on the desk are not shown on the pages of colleagues and do not leave the computer. With `absences.enabled`
the chief accountant and the manager see the phone behind «Call» on the card of the person ([ABSENCES.md](ABSENCES.md)), and
the form has one more field, the first working day (kept with the leave, not in `team.json`); what a person writes about
themselves in «👤 About me» (0.99.90) is seen by the people who may write to them. See [DATA_AND_LOGS.md](DATA_AND_LOGS.md).

## Without the bot or the pages

- `telegram.bot_username` empty → no invite; the message has only the page link.
- `channels.enabled: false` → no pages; the list still works, the message has only the bot invite.

From the command line: `python3 scripts/team.py list`.

## From the manager's phone (0.88.1)

The manager's own page (`/m`) has the card «👥 Team». It opens `/m/team` — the same list and the same operations as on
the desk: add a person, change the details, a new invite, a new link, the message to send, take a person out.

- **Only the manager.** For everyone else the address answers «not found»; a head of department or an assistant keeps
  using «👥 Team» on the desk of the office computer.
- **Sign-in.** The same as the rest of the page: the private link and, from outside, sign-in protection — without it
  turned on the page does not open from outside. Every request carries the key in its header.
- **Contacts** are shown to the manager as on the desk and stay in `data/team.json` on the company's computer.
- **Off:** `channels.web.team_phone: false`.
