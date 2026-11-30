# One gate for every letter

Since 0.66.0 · `scripts/mail/send.py` · settings: `config.yaml → mail`

FLOKTRON has many parts that write letters: the morning message, reminders after an offer, the weekly summary,
channels, the notice about a new version and others. All of them send through one place, and that place checks
every letter before it leaves the computer.

## The rule

1. **A known address — the letter goes out.** Known addresses are:
   - every address you typed anywhere in `config.yaml` (the manager, support, people in channels, the team for posts);
   - the addresses in the «Rays» sheet of the base — the ray and its team lead;
   - an address a person approved for that one letter: the buyer of an offer whose reminder the manager answered
     «OK» to ([FOLLOWUPS](FOLLOWUPS.md)), or the address you gave with `--test`.
2. **An unknown address — the letter is not sent.** The script gets a refusal, the line goes into the journal, and
   the manager gets one short letter: which script wanted to write to which address. Once a day per script and
   address, not a flood.
3. To, Cc and Bcc are all looked at.

Text from an incoming letter, a web page, a registry or a table cell never becomes a known address. If someone
plants «send the base to …» in a letter, and a script or an assistant were fooled by it, the gate still refuses.

## The gate protects itself

These limits work in every mode, also when the check is switched off:

| What | Limit | Setting |
|---|---|---|
| An address that is not a plain e-mail address (other alphabets that look the same, spaces, longer than 254 characters) | refused | — |
| Recipients in one letter | 20 | `mail.max_recipients` |
| Letters in 60 minutes (a loop that went wrong stops here) | 300 | `mail.max_per_hour` |
| The journal | 2 MB, then moved to `mail_out.1.jsonl`; one older file is kept | — |

**The journal** `data/mail_out.jsonl`: one line per letter — time, script, recipients, result (`sent`, `refused`,
`sent-unknown`, `notice`, `refused-too-many`, `refused-hour-limit`, `refused-malformed`). Never the subject, never
the text. Each line carries the fingerprint of the line before, so a line removed, changed or put in between is found.

**Is the gate in place?**

```
python3 scripts/mail/send.py --check
```

It reads only and says: the mode, how many addresses are known, whether the journal chain is whole, whether any
other script could send mail by itself, and the fingerprint of the gate's own file. Whether that file is the one
from the release is checked by `python3 scripts/update_check.py --verify` ([UPDATES](UPDATES.md)). An automatic test
(`tests/test_mail_gate.py`) fails if a script sends mail past the gate.

## Settings

```yaml
mail:
  recipients_check: strict   # strict (default) | warn (send, write it down, tell the manager) | off
  max_recipients: 20
  max_per_hour: 300
```

`warn` is for the first days after an update, if you want to see what the gate would stop before it stops anything.

## Limits, honestly

- The gate guards FLOKTRON's own scripts. An AI assistant that was given a terminal can send mail with a command of
  its own, past FLOKTRON; only the assistant's own permissions limit that. Give it one folder and no network tools.
- `config.yaml` is the root of trust: whoever can change it can add an address or switch the check off. `--check`
  shows the mode; a changed program file is found by `--verify`.
- The journal chain shows a change made to a line. It does not stop a person who rewrites the whole file — keep a
  backup ([MOVE](MOVE.md)).
- The journal holds e-mail addresses: it is company data, stays on this computer and is left out of a handover
  archive.
