# WhatsApp → team chat: a bridge for a team that is moving its work talk

Since 0.70.0 · off by default · `scripts/whatsapp_bridge.py`

A person writes to the **company's work number** in WhatsApp, as they are used to. The message appears in the
[team chat](TEAM_CHAT.md) as that person's ordinary work message, marked «📱 WhatsApp» — in the conversation of
their crew, or in «Whole team». From there the usual rules of the chat hold: who sees it, quiet hours, «needs an
answer», «make it a task». The answer and the rest of the talk happen in the team chat.

It is a one-way bridge **into** the chat, for the weeks while people get used to a separate place for work.

## What it does and what it does not

| It does | It does not |
|---|---|
| asks the provider's API every 10 s for new messages written to the connected number | read WhatsApp groups or any other chats of anyone |
| carries a message over only from a number the manager listed for a person of the team chat | accept other numbers — such a message is only counted; neither the number nor the text is kept |
| writes the text into the team chat base on the company's computer | send anything to WhatsApp: no replies, no auto-answers, no mailings — the file has no sending code |
| deletes the message at the provider right after it is carried over (`delete_at_provider: true`) | carry attachments — the chat gets the line «attachment not carried over» |
| keeps the ids of carried messages in `data/whatsapp_bridge_state.json` | write a number or a text to a log or to that file |

This computer makes the call itself: there is no webhook, no new address and no open door from the internet.

## What you need

- The team chat switched on (`channels.chat.enabled: true`) and the people in it.
- **A separate work number** connected to the WhatsApp Business Platform through your own account at the provider
  (this version works with Twilio). A number that lives in the WhatsApp or WhatsApp Business app on a phone is
  a different thing: the bridge does not touch it and does not read it.
- The provider and Meta charge for their service by their own price lists — look at them before you connect a number.
  A trial account with the provider's shared test number is enough to see how it works.

## Setting up

1. Put the two keys of your provider account into the system store (typed hidden, never written to a file):

   ```
   python3 scripts/secret_store.py set FLOKTRON_WA_SID
   python3 scripts/secret_store.py set FLOKTRON_WA_TOKEN
   ```

2. In `config/config.yaml`:

   ```yaml
   whatsapp_bridge:
     enabled: true
     to: team                    # team — the person's crew conversation; all — «Whole team»
     delete_at_provider: true
     numbers:                    # the number a person writes FROM → the person's id in channels.people
       "+37120000002": site1
   ```

3. Check, then start:

   ```
   python3 scripts/whatsapp_bridge.py --check     # keys, provider answers; carries nothing
   python3 scripts/whatsapp_bridge.py             # keeps checking; Ctrl+C stops it
   ```

   `--once` makes one check and ends — for a scheduler. Messages that were at the provider before the first run
   are not carried over.

## Personal data and the rules of the platform — the company decides

- The messages pass through the provider and Meta before they reach your computer; both are processors chosen by
  the company, under the company's own accounts and contracts. The authors of FLOKTRON receive nothing.
- Tell people that what they write to the work number lands in the team chat, and who sees it there.
- A number is listed only for the person who uses it; a number listed for two people is accepted for nobody.
- Use of the WhatsApp Business Platform is governed by Meta's terms for it. Whether those terms and your labour
  rules fit the way your company wants to use the number is for the company to check.
- The text of a message is data: nothing in it is run or followed.

## Switching off

`whatsapp_bridge.enabled: false` and stop the process. Remove the keys from the system store with your system's
key manager; delete `data/whatsapp_bridge_state.json`. What was carried over stays in the team chat until its
usual time limit.
