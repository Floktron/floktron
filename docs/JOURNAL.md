# Journal of actions — who did what

Since 1.0.9 · `scripts/journal.py` · the page `/m/journal` on the manager's page («📒 Accounting» → «📜 Journal of actions»).

One list, by days: who did what on the pages of the team. To look at and to download — as Excel or as a plain text
file — for today, yesterday, 7 days, a month, or your own period from–to (up to a year).

## What is in it

| Where | What is written down | Kept by |
|---|---|---|
| Accounting | a supplier document opened; a table or a month pack downloaded; an assistant accountant refused an old document; the journal itself downloaded; days of people added, closed or taken off (the number of the record only, no name and no kind) | `data/journal.jsonl` (this module) |
| Receipts | every step of a receipt: handed in, confirmed, declined, question, answer, refunded, money arrived / not arrived | the history of `scripts/receipts.py` |
| Week | submitted, approved, returned, extra hours, paid | `data/week.jsonl` |
| Team | what «👥 Team» wrote down: a link made, an address confirmed, a member taken out | `data/team.log` |

The journal copies nothing: it reads what these pages already keep and shows it together.

## Who sees it

The manager only. From outside the page opens only with the sign-in protection, as «Accounting» does.

## What it does and does not do

- Text that looks like a key or a password is replaced with `•••` before it is shown or written to a file.
- The Excel file is written without libraries; every cell is text, so a spreadsheet does not run a cell as a formula.
- A download of the journal is itself a line of the journal.
- It is not a record of working hours and not a watch over people: only the steps the pages already keep.
- It changes nothing and sends nothing anywhere. Network: none.
