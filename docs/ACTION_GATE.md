# A person's «yes» through another channel

Since 0.72.0 · `scripts/action_gate.py` · settings: `config.yaml → actions`

Some commands confirm something for the company: «this bank account is right», «this supplier is trusted», «take this
answer of an outside service into the base», «give this program rights». A command line cannot know who typed it —
a person, or an AI assistant that read a clever letter. So these commands no longer act at once.

## How it works

1. The first run of the command does nothing but ask. The manager gets the question **on the phone**: what is asked,
   in plain words, and when.
2. The manager answers.
   - **With sign-in protection of the page on** (`docs/CHANNELS.md`, «Protection from outside») the question stands at
     the top of the manager's page, and the answer is **signed by the phone** — Face ID, fingerprint or the phone's
     code. The Telegram message carries no buttons. The signature covers this question, this exact action and this
     answer: it cannot be moved to another action, and a signature under «No» cannot say «Allow».
   - **Without it** — two buttons in the manager's Telegram chat: «✅ Allow» / «⛔ No». Only a press from a chat in
     `telegram.manager_chat_ids` counts.
   - **0.99.26 — once a manager has a device, the question does not go back to buttons by itself.** If every device
     of the managers is closed (not used for `passkey.idle_days`, [CHANNELS.md](CHANNELS.md)), the question still goes
     to the page and waits; the Telegram message says that no device can sign now and how to bring one back
     («➕ Add this device» on the page, then `python3 scripts/passkey.py allow` on the company computer). Buttons come
     back only by a step made on the company computer: `python3 scripts/passkey.py off <id>` (the manager has no
     device any more), or `actions.fallback: telegram` in `config.yaml`.
3. The same command, run again within 60 minutes, acts — once. The next time it asks again.
   Another argument (another account, another ID) is another action and needs its own «yes».

If the question could not be delivered, nothing is done.

## What waits for a «yes»

| Command | What it does |
|---|---|
| `invoices.py --iban-ok <supplier> <IBAN>` | confirms a supplier's bank account |
| `invoices.py --trust <supplier>` | puts a supplier on the white list |
| `invoices.py --expected <ID>` | releases a held document for payment |
| `connections.py accept <Q-…>` | takes an answer of an outside service into your base |
| `connections.py grant <id> <area>` | gives an outside program rights to an area |
| `connections.py export <id> --apply` | hands out a package to an outside program |

Saying «no» never waits: `--not-ordered`, `reject`, `revoke`, `off` act at once. The buttons on the desk on this
computer work as before.

## The journal

`data/actions_gate.jsonl`: every question, answer and action — the kind, a fingerprint of the arguments, the result.
Never the account number or the supplier's name. Each line carries the fingerprint of the line before, like the mail
journal: a line removed or changed is found.

    python3 scripts/action_gate.py --check

## Settings

    actions:
      confirm: auto      # auto (default) | off
      fallback: wait     # 0.99.26 — wait (default) | telegram: what to do when a manager has a device, but none can sign now

`auto`: asks whenever there is someone to ask (`telegram.manager_chat_ids`). With no Telegram the commands act as
before and say so in one line.

### The settings of the gate wait for a «yes» too

Once the gate has had somebody to ask, a change in `config.yaml` that makes it weaker does not act at once:
`confirm: off`, a new or an empty list in `telegram.manager_chat_ids`, a new `manager: true` in `channels.people`, and —
when a manager's phone signs the answers — `fallback: telegram`, `manager_telegram: true` or a page without an `https://`
address. The earlier managers are told at once. Until they agree, the earlier managers and the earlier way stay in
force, also for allowing a new device; the command, `--check` and the daily check say so. To confirm the change:

    python3 scripts/action_gate.py --accept      # asks the manager; run it again after «Allow»

- The page (`channels.py serve`) and the bot look at `config.yaml` every minute. The earlier managers get the message
  through everything they have: Telegram, a signal on the device, ntfy, e-mail; quiet hours do not hold it back. The same
  question with «Allow» and «No» stands on top of their page, also when `config.yaml` no longer names them as managers.
  When a manager's phone signs the answers, Telegram has only «No».
- A new list of managers or another data folder also comes into force by itself 24 hours after the first message — so a
  lost phone does not lock the company out. Reminders go after 6, 12 and 20 hours. When no message reached a Telegram chat
  or a device of the earlier managers, it is tried again every 10 minutes and the wait is 72 hours; ntfy and e-mail are sent
  too but do not start the 24 hours, because their servers stand in the same file. `off` never comes by itself.
- Only time in which a «No» can arrive counts: the bot runs and reaches Telegram, or, when a phone signs the answers, the page
  runs. While the computer is off or a lockdown is on, the wait stands still.
- «No» stops the change at any moment before that: it does not come into force by itself any more. `--accept`
  asks the same question, and «No» to it stops the change too. Another change of the file asks anew.
- Fewer managers from the same list, or a stricter setting, act at once. So does the first setup: before the gate has
  had anybody to ask, everything is set freely, and `confirm: off` from the start stays off.
- What is in force is kept in `~/.floktron/gate_settings.json`, for each config file; another `telegram.data_dir` waits
  for the «yes» or 24 hours too. Moving the folder: change the file, run `--accept` while the page and the bot still run
  with the old one, then move the data and start them again.
- Without the page and the bot running, the message goes with the first command that asks for a «yes» or with the daily check,
  and the 24 hours do not run.
- The phone of the only manager is in someone else's hands and they keep answering «No»: the person at the company computer
  removes the record of this file from `~/.floktron/gate_settings.json` and its `.bak`; `config.yaml` then counts.

## Honest limits

- This stops a mistake and an assistant that was fooled into running a command. It does not lock the files: a program
  with the rights of your user account can still write to the base directly. That is found (journals with a chain,
  `update_check.py --verify`), not prevented. A real wall is a separate user account of the operating system, or an
  assistant without a terminal ([SECURITY.md](../SECURITY.md), «four honest answers»).
- The Telegram button is as strong as the manager's Telegram: an unlocked stolen phone can press it, and so can
  whoever took the Telegram account over. The signed answer needs the face, the finger or the phone's code every
  time — turn sign-in protection on.
- 0.99.26: with sign-in protection on, the manager's Telegram chat alone no longer removes it, adds a device to it or
  answers for it ([CHANNELS.md](CHANNELS.md), «A manager's own devices»). What stays: a manager who **never** added a
  device is asked with Telegram buttons, and their first device is allowed with a Telegram button. Add the first
  device during setup, at the company computer.
- The commands in the table start only on the company computer. Telegram answers a question; it cannot start one.
- If the manager's Telegram account may be in other hands: `python3 scripts/lockdown.py on` — nothing is confirmed
  until it is taken off on the company computer ([TELEGRAM.md](TELEGRAM.md#if-the-managers-telegram-account-is-taken-over)).
- A signed answer is checked against the public key kept in `data/passkeys.json`. Whoever can replace that file can
  replace the key; the phone's own secret never leaves the phone.
- The answer is for the action as it was asked. What the manager reads is a short text written by the script; read it.

- A person newly written as `manager: true` sees the manager's pages at once; only their «yes» does not count yet.
- Whoever can delete `~/.floktron/gate_settings.json` and its `.bak` starts with empty memory; the journal in `data/` keeps
  the line about a held change. A file that is there and cannot be read is not empty: nothing is confirmed until a person
  brings it back or deletes both.
- Another config file (`--config`) with the same data folder falls under the same settings in force, also when it
  had a folder of its own before; one with a folder of its own is another company and starts with empty memory.

Tests: `tests/test_action_gate.py`, `tests/test_gate_settings.py` (fictional data only).
