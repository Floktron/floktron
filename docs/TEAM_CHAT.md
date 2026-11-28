# Team chat — the work conversation on each person's own page

Tasks already come to each person's page ([CHANNELS.md](CHANNELS.md)). The team chat adds the talk around them:
a question about a task, a photo from a site, «done, look», a private word with the crew leader. It lives on the same
page, on the company's own computer. Off by default.

**FLOKTRON is software a company runs on its own computer for its own internal work.** The authors provide no
communication service: nothing passes through them and nothing is stored by them. What is kept, what is logged and for
how long — a statement you can check line by line: [DATA_AND_LOGS.md](DATA_AND_LOGS.md).

## What it does

| | |
|---|---|
| Conversations | the whole team · one per crew or department · private (two people) · about a task («💬 Write about this task» on a task card) |
| Messages | text, a reply to a message, photos (jpg, png) and pdf, forwarding, «delete for everyone» |
| Reactions and emoji | six reactions under a message (👍 ✅ ❤️ 😂 🙏 ❗) with a counter, one per person; an emoji panel next to the message field for the office computer. System emoji only — nothing is loaded from outside. In a private conversation a reaction is encrypted like a message |
| 🔴 Urgent | a red button next to the message field: an urgent message for one person — up and down your own chain, or to and from the manager. They get a push «Urgent», a red banner on their page and a «Seen» button. No «Seen» in 5 minutes → a reminder in their channel; 5 more → the person above them is told (never the text) |
| «Make it a task» | any work message → a task with ✅ / ⛔ for the chosen person, with a due day; the message shows «in progress / done» |
| Private conversations | end-to-end encrypted only: the keys are made on the two phones and never leave them |
| On the phone | the same page as tasks; push says only «New message» |
| On the office computer | a «💬 Team chat» block on the dashboard: conversation titles and counters, never the text; one click opens the chat |

## Who sees what

Each person has a role: `boss` (the manager), `head` (a department), `lead` (a crew) or `worker`, and `reports_to` —
who is above them.

| Conversation | Who sees it |
|---|---|
| Whole team | everyone with `chat: true` |
| A crew / department (`team`) | its people, everyone above them in the chain, the manager |
| Private | only the two people. **The manager does not see other people's private conversations** — only that one is going on |
| About a task | the person who opened it, everyone above them, the manager |

Who can write privately to whom: to and from the manager — anyone; others — up and down their own chain and inside
their own crew.

Who can delete: one's own message — anyone; any work message or a whole work conversation — the manager; a private
conversation — either of the two, for both.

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
2. The person gets a push «🔴 Urgent — open the team chat» (no name, no text), a red banner on the tasks page and in the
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

## The manager on the office computer

`http://localhost:<port>/m/local` opens the manager's own page without a link — only from this very computer (a
request from the tunnel or from the network gets «not found»). The dashboard's «💬 Team chat» block links there.

## Private conversations — how the encryption works, and its limit

Each device makes its own key pair (ECDH P-256, the browser's built-in cryptography) and sends only the public half.
A message is sealed with a fresh AES-GCM 256 key; that key is wrapped separately for every device of the two people.
The company's computer stores the sealed envelope and cannot open it. A device added later cannot read earlier
messages; the conversation shows a line «a new device» so both people notice.

The limit, plainly: the page itself is served by the company's computer. The encryption protects the stored messages
and the way through the tunnel; it does not protect against someone who changes the program on that computer.

## Files

Only photos (jpg, png) and pdf; the type is read from the content, never from the name. Location and other hidden
fields are cut out of a photo before it is saved. A file is given only to a person who sees its conversation.
The phone shrinks a large photo before sending. Disk: about 1 GB for 10 people over 90 days (an estimate for a
team that sends site photos every day).

## Commands

```
python3 scripts/team_chat.py           # who takes part, roles, the chain up, where the data is
python3 scripts/team_chat.py purge     # delete everything older than its time limit right now
```
