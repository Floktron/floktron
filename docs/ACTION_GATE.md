# A person's «yes» through another channel

Since 0.69.0 · `scripts/action_gate.py` · settings: `config.yaml → actions`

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

`auto`: asks whenever there is someone to ask (`telegram.manager_chat_ids`). With no Telegram the commands act as
before and say so in one line.

## Honest limits

- This stops a mistake and an assistant that was fooled into running a command. It does not lock the files: a program
  with the rights of your user account can still write to the base directly. That is found (journals with a chain,
  `update_check.py --verify`), not prevented. A real wall is a separate user account of the operating system, or an
  assistant without a terminal ([SECURITY.md](../SECURITY.md), «four honest answers»).
- The Telegram button is as strong as the manager's Telegram: an unlocked stolen phone can press it. The signed answer
  needs the face, the finger or the phone's code every time — turn sign-in protection on.
- A signed answer is checked against the public key kept in `data/passkeys.json`. Whoever can replace that file can
  replace the key; the phone's own secret never leaves the phone.
- The answer is for the action as it was asked. What the manager reads is a short text written by the script; read it.

Tests: `tests/test_action_gate.py` (fictional data only).
