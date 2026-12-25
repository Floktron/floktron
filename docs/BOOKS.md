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

## Two levels of the accountant (1.0.9)

| | Assistant accountant | Chief accountant |
|---|---|---|
| For whom | a trainee, a helper | the company's accountant, in-house or outside |
| Supplier documents | the last 60 days | all |
| Account numbers (IBAN) in the rows | hidden down to the last 4 signs | shown |
| Opening the document itself | only inside the 60 days; an older one is refused and the refusal is written to the journal | yes |
| Receipts | sees the last 60 days; does not refund | sees all; marks «Refunded» |
| Month table, export, month pack | no | yes |

The level is given by the manager only: in «👥 Team» the role «assistant accountant» or «chief accountant»
(in `config.yaml`: `accountant: true` and, for the assistant, `acc_level: 1`). The level is checked on every request,
not by hiding a button. Without a chief accountant the manager refunds, as before. Nobody pays from FLOKTRON at any
level: it keeps documents in order, the payment is made by a person in the bank.

## Export for the accountant (1.0.9)

«📤 Export for the accountant» (`/m/books/export`, `scripts/books_pack.py`) — for an accountant who works outside the
company and wants a file. No sign-in, no app: the manager or the chief accountant presses a period and passes the file
on in their own way.

- **Periods** — last month, last 6 months, since January, last year, any month, your own period from–to.
- **📊 Excel** — one workbook: «Documents» (supplier invoices: dates, supplier, numbers, net, VAT, total, the payment
  status, its basis and the payment found in the statement), «Expense claims» (confirmed receipts of the people),
  «Summary» by months, «Notes» (what every status means and what is not in the table).
- **The language of the table** — English, Latvian or Russian, chosen on the page. Statuses are named the way
  accounting programs name them: Paid, Unpaid, Paid in cash, Credit note, Not payable.
- **📦 Month pack** — a ZIP for one month: the workbook with a sheet «VAT», a **draft** of the Latvian VAT return as
  XML (`DokPVNv7`) and a short note. The draft is built when `company.country` is `LV` and `invoices.our_vat` is
  filled in. A purchase in Latvia goes into it when the document carries a Latvian VAT number and VAT; an EU service
  with reverse charge — only for suppliers the accountant listed in `invoices.vat_cards`. Everything else is on the
  sheet «VAT» as «the accountant decides». The accountant checks the draft and uploads it in EDS themselves.

With `absences.enabled` the pack also has the sheets «People» (hours, leave and sick days of every person) and
«Absences» — see [ABSENCES.md](ABSENCES.md).

What is in the table: only documents the manager has let through and receipts that were confirmed. Data only — no
photos and no files of documents. One line in «Notes» says how many documents and receipts stayed out.

What it does not do: FLOKTRON does not sign in to EDS and sends nothing there; it gives no tax advice; amounts and VAT
are taken from the documents as they were read, so the accountant compares them with the document. Tried with the
Latvian return only. Every download is a line in the journal of actions ([JOURNAL.md](JOURNAL.md)); one person may
download 20 times within an hour.

## Who sees it

A person with `accountant: true` in `channels.people` (an assistant — within the limits above), and the manager. For the manager the tab appears when receipts
are switched on. Nobody else opens the page or the file.

## What it does not do

- The summary changes nothing: every action is on the page a tile leads to.
- It pays nobody, keeps no ledger and gives no tax advice — it is a summary, not an accounting program.
- The downloaded table is made so that a spreadsheet never runs a cell as a formula.
- Network: none. From outside the page opens only with the sign-in protection, as receipts do.
