# Accounting — one door for the accountant

Since 1.0 · `scripts/books.py` · the page `/m/books` on the person page.

The accountant does not look for their work in several places. The tab «📒 Accounting» opens a summary in tiles:

| Tile | What the number is | Where it leads |
|---|---|---|
| 🧾 Supplier invoices | open invoices the manager has let through | the invoices page ([INVOICES.md](INVOICES.md)) |
| 💶 Receipts to refund | confirmed receipts that wait for a refund, and their total | «For the accountant» in receipts ([RECEIPTS.md](RECEIPTS.md)) |
| ⏳ Receipts not confirmed yet | handed in, wait for the person above | the same list |
| ❓ Money not arrived | refunded, but the person says the money has not come | the same list |

Under the tiles — **the receipts of the month**: one line for each kind of expense (how many receipts, the amount,
how much is refunded) and the total. «← earlier» opens the month before. «⬇ Download the table» gives the same month
as a CSV file, one receipt in a row — for a spreadsheet or for the accounting program.

What is counted: receipts that were **confirmed** (with the accountant or refunded), by the day of the purchase.
Declined and not yet confirmed receipts are not money of the month and are not in the table.

## Who sees it

A person with `accountant: true` in `channels.people`, and the manager. For the manager the tab appears when receipts
are switched on. Nobody else opens the page or the file.

## What it does not do

- It changes nothing: every action is on the page a tile leads to.
- It pays nobody, keeps no ledger and gives no tax advice — it is a summary, not an accounting program.
- The downloaded table is made so that a spreadsheet never runs a cell as a formula.
- Network: none. From outside the page opens only with the sign-in protection, as receipts do.
