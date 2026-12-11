# Receipts — money a person paid for the company comes back by a clear path

Since 1.0 · `scripts/receipts.py` · the page `/m/receipts` on every person's own page.

A worker buys fuel, a box of screws or a pair of gloves with their own money. Without a system the receipt lives in a
pocket, then in a chat, and at the end of the month nobody remembers what was confirmed and what was paid back.
«🧾 Receipts» gives one path, and every step of it is seen.

## The path of one receipt

1. **The person hands it in** — «🧾 Receipts» → «＋ New receipt», four steps on one screen:
   the photo of the receipt, the amount, what it was for, where it belongs (a site, an address or a place).
   The page says what is still missing; a receipt is not sent without the photo, the amount and the place.
2. **Someone above the person confirms it** — the crew leader, the head or the manager: «✅ Confirm»,
   «❓ Question» or «⛔ Decline» with a reason in one line. Nobody confirms their own receipt.
   The manager's own receipt, and the receipt of a person with nobody above them, goes straight to the accountant.
3. **The accountant refunds** — «💶 Refunded» for the whole amount, «✂ Part of the amount» with a reason, or
   «❓ Question». The accountant is a person with `accountant: true`; with none, the manager does this step.
   An accountant does not refund their own receipt — the manager does.
4. **The person closes it** — «✅ Money arrived» or «❓ Not arrived yet». The second one is seen by the accountant
   until the money arrives.

A question goes back to the person; their answer (they may correct the amount) returns the receipt to the step the
question came from, not to the start.

## What each person sees

| Who | Tiles on `/m/receipts` |
|---|---|
| Everyone in the team | «＋ New receipt», «My receipts» |
| Crew leader, head, manager | also «To confirm» — the receipts of the people below them |
| Accountant, manager | also «For the accountant» — to refund, not confirmed yet, refunded in the last 2 months, declined |

A card shows the current state of the receipt. The person's own note is always seen; a question or a reason is shown
in bold only while it waits for an answer; everything earlier folds under «history · N».

The month by kind of expense and the table to download are on «📒 Accounting» ([BOOKS.md](BOOKS.md)).

## Rules that do not bend

- A receipt that got into the system **stays visible to the accountant** whatever happened to it — confirmed, declined
  or refunded. A worker cannot close a receipt alone so that it disappears.
- FLOKTRON **never deletes** a receipt or its photo. How long accounting documents must be kept is set by the law of
  your country — ask your accountant and keep the folder at least that long, and not shorter than the site lives.
- A notification is one short line **without the amount**; the amount is seen only on the page. The line has the button
  «🧾 Open receipts» that opens the list where the person can react.
- The photo is saved without its EXIF (no place, no phone model). Only JPEG, PNG and PDF, up to 15 MB.
- The photo of a receipt opens for its owner, the people above them and the accountant — for nobody else.
- FLOKTRON does not pay anybody and does not count wages. «Refunded» is the accountant's own mark.

## Switch on

```yaml
channels:
  chat:
    enabled: true          # receipts use the people, roles and «reports to» of the team
  receipts:
    enabled: true
    dir: ""                # the base and the photos; default ~/.floktron/receipts — keep it outside synced cloud folders
    categories: []         # empty = all: fuel, materials, tools, workwear, transport, food, office, other
    currency: "€"
```

`python3 scripts/receipts.py` prints how many receipts wait at each step and where the data is.

## Data

One SQLite file `receipts.db` (mode 0600) and the folder `files/` next to it. Include the folder in your backup
(`docs/STORAGE.md`). Network: none — the module sends nothing anywhere.
