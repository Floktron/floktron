# Invoices → accounting — every supplier document read, checked against the bank, handed over

Supplier documents come in every language and shape: a Latvian *rēķins*, a German *Rechnung*, a Spanish *factura
proforma*, an Estonian *ettemaksuarve*, a scan from a phone, the same invoice forwarded twice, a delivery note that is
not an invoice at all. FLOKTRON reads them, checks each one against your bank statement and gives the finance ray
(by default L7) short tasks: what to pay, what to check, which final invoice to ask for, what to pass to the accountant.

**Tested before release on a fictional set** (no real company inside, every page marked *TEST · FICTIONAL*):
10 documents in 7 languages (LV, EN, DE, ES, LT, ET, RU) plus a Czech scan without a text layer, and a bank statement
as PDF and as CSV — `tests/fixtures/invoices/`. Try it yourself in one line (dry run, writes nothing):

```
python3 scripts/invoices.py --folder tests/fixtures/invoices/docs --extraction tests/fixtures/invoices/extraction.json \
  --statements tests/fixtures/invoices/statements_csv --today 2026-11-22 --test
```

## Two steps

| Step | Who | What |
|---|---|---|
| 1. Read | your AI assistant (`prompts/50_invoices.md`) | opens every new document (PDF, photo, scan), writes one record per document into `data/invoices/extraction.json`: supplier, VAT number, type, number, dates, net / VAT / total, how it is paid, words that identify the supplier in a bank payment. Never invents a figure: what it cannot read stays empty and is flagged |
| 2. Check and hand over | `scripts/invoices.py` (no AI, no network) | skips duplicates, finds every payment in your bank statement, sets a status, writes the sheet **Invoices** and tasks for the finance ray; the dashboard shows the card *Invoices → accounting* |

## What it catches

| Situation | Status | Task |
|---|---|---|
| Paid, payment found (invoice number or supplier name + amount + date) | `Paid <date>` | — (goes into the hand-over task) |
| The same document forwarded again (`FW_ …`, `(1).pdf`), a scan and a photo of the same invoice, or already in the base (number compared without spaces, dashes and case: `PR-2026/118` = `pr 2026 118`) | not added | — |
| A record with an empty total, number or date, or an unknown type (the assistant could not read it) | not booked, listed as *needs a look* until the record is corrected | — (tell the person) |
| Delivery note / *Lieferschein* / *pavadzīme* without amounts | `Not a payment document`, linked to its invoice | — |
| Proforma paid, final invoice set off against it | proforma `Closed by invoice …`, invoice `Paid by advance` | — |
| Proforma, order confirmation or advance invoice paid, no final invoice | `Paid · no final invoice` | ask the supplier for the final invoice |
| Not paid, due date ahead | `To pay by <date>` | pay by the due date |
| Not found in the statement | `Not found in statement` | check the payment |
| Same amount paid to someone else (e.g. a supermarket card payment) | **not** taken as the payment — `(similar payment)` | check the payment, with the similar one named |
| Same amount in another currency; a short number like `12` that also appears in a date; only a legal form (`SIA`, `GmbH`) in common | **not** taken as the payment | check the payment |
| VAT of another country charged / reverse charge | comment on the row | one task for the accountant (ESTIMATE — to confirm) |
| Several orders paid with one card payment | `one payment for N documents` | — |
| **A known supplier's invoice with a NEW bank account (0.53)** — the classic swapped invoice: a letter that looks like the supplier's, with another IBAN | comment `⚠ NEW account — not one of the N this supplier was paid to before` (account numbers are not repeated in messages; the known ones are in `invoices/payees.json`); the task to pay starts with **«⚠ STOP — check the account first»** | one more task, due today: call the supplier on a number you already have (not one from that letter) and confirm the account; then `python3 scripts/invoices.py --iban-ok <reg. no.> <IBAN>`. FLOKTRON never accepts a new account by itself |
| **Several accounts on one document**, not all of them known for this supplier (a PDF or an e-invoice) | comment `⚠ NEW account — the document names N accounts, M of them not known`; no account is remembered from it, each one is confirmed with `--iban-ok` | the same check task |
| An account on the document that fails the IBAN check digits (a typo or a made-up account) | comment `⚠ … fails the IBAN check digits` | the same check task |
| The first invoice of a supplier with an account | comment `first account of this supplier` — remembered in `data/invoices/payees.json` | — |

## The supplier white list (0.58)

An invoice can arrive for something you did not order — a printer you asked for a quote, a company that hopes you will
just pay. FLOKTRON keeps a white list of suppliers in `data/invoices/payees.json` and asks the manager before such an
invoice goes anywhere.

| Who | Becomes trusted when | Their invoice |
|---|---|---|
| A supplier you paid **by bank transfer 2+ times** (read from your statements; card purchases do not count) | at the next run of `invoices.py` — for documents that carry **one of the accounts you paid to** | goes to accounting as before |
| A supplier whose invoice is found **paid** in the statement | at once — when the account on the invoice is **the account the payment went to** (the statement and the invoice both show it). Another account → comment `⚠ the payment went to another account`; no account to compare → the invoice is «Paid», the next one waits for the manager once | goes to accounting as before |
| A supplier the manager confirmed (✅ «expected», or `--trust <reg. no.>`) | at once — for documents with **that reg. no.** | goes to accounting as before |
| Anyone else | — | **On hold · new supplier — expected?** No task to pay, not in «Pass N documents to accounting», not on the accountant's page. On the dashboard / desk: 🆕 with ✅ expected / ⛔ not ordered; also `python3 scripts/invoices.py --expected <ID>` / `--not-ordered <ID>` |
| A document paid by the **company card** (services, payment-gateway receipts) | — | never held: the money is already gone, the accountant needs it |

✅ expected → «To pay by …», a task to pay for the finance ray, the supplier is trusted from now on. ⛔ not ordered →
«Closed · not ordered». A supplier set to `"trusted": false` by hand stays on hold every time. The white list never
replaces the bank-account check above: a trusted supplier with a new account still gets the stop sign.
**Strict matching.** A document is trusted only by its **registration number** or by an **account you already paid to
or confirmed** — never by its name. A document whose name looks like a trusted supplier (the same name with another
reg. no., the beginning of a name, the same first word) stays on hold with the comment «⚠ looks like «…» on the white
list, but the reg. no. differs — check before you answer». An account known for one supplier on a document with another
reg. no. stays on hold too («the account belongs to «…» (another reg. no.)»). `--trust "<name>"` without a number trusts
only documents that carry an account you already paid to; use `--trust <reg. no.>`.
**What a payment proves.** A payment proves a name and an account, never a registration number: it adds trust to a supplier
with a reg. no. only when that supplier — and no other one — already has the paid account. The account from an invoice on hold
is kept aside and becomes known only with ✅ expected. One payment closes one document, also between runs
(`data/invoices/payments_used.json`). In a CSV statement the account is read from its own column (for example
«Counterparty account», «IBAN») or from the counterparty's name.
A supplier let through without an account (the invoice named none, or `--trust`) has no known account yet: the first one that comes
in a letter waits for `--iban-ok` or for a payment to it.
**After an update from 1.1.34 or earlier** automatic trust is checked once against your statements: where the account does not
match, the supplier is asked about again with its next invoice, and the run names it («Suppliers to confirm again»). What a
person confirmed stays.
Switch the white list off: `invoices: {whitelist: false}`.

**Path of the document (1.0.6).** On the accountant's page every invoice opens «Path of the document»: when it was
added, that it was read and checked, what it is linked to, the payment found in the statement and the result; and
«Whom to ask»: the supplier, or the manager who paid. Only what the base holds is shown — the mail is not read.

**The accountant's page (0.58).** A person with `accountant: true` in `channels.people` gets a card «🧾 Supplier
invoices» on their own page (`/m/invoices`): the invoices the manager let through, with amounts, dates, status, the
payment found in the statement and the document itself. Not the mailbox, not the team chat — whether the accountant
also gets mail access is the company's own decision, outside FLOKTRON. The page only reads; a document is looked up
by its row ID, never by a path from the request.

**Invoices nobody has read yet** (saved from mail, no record in the extraction file) are listed on the dashboard card
as «waiting to be read» until your AI assistant reads them (`prompts/50_invoices.md`).

## A payment not found — decided by a person, not left hanging (1.1.0)

- **Personal statements** (`invoices.personal_statements`, off when empty): the statements of the owner's own cards.
  A document not found in the company statement but found there (the same matching: amount, date, number or name) is
  «Closed · personal: paid from a personal account DD.MM.YYYY — not a company cost»: no task «check the payment», not
  held as a new supplier, not in the company's export (the notes count it). A file named «privat…» is read there.
- **0.00** — an invoice with a total of 0.00 (free, a discount, a trial) is «Closed · 0.00 — not an expense».
- **The decision.** For a document still «Not found in statement» the chief accountant or the manager presses on
  «🧾 Supplier invoices»: «✓ The company's» (accepted by hand, payment not confirmed: in the export with the basis «the
  manager's decision», not in the totals), «👤 Personal» (out of the export) or «✕ Not accepted» (off the page, as «not
  ordered»); «↩ Undo the decision» takes it back. A decision is a press (kind `invq` in data/task_actions.jsonl) — sent
  only from the page itself (the browser's Sec-Fetch-Site / Origin), at most 120 an hour, a line in the journal of
  actions. The base follows at the next run of `scripts/tasks_tidy.py`, which also closes the task «check the payment».
  An assistant accountant (`acc_level: 1`) sees, but does not decide. FLOKTRON pays nothing.

## E-invoices (XML) — read without AI (0.60)

More and more suppliers send an invoice as XML (European standard EN 16931: UBL 2.1 *Invoice* / *CreditNote* or
UN/CEFACT *CrossIndustryInvoice*); in Latvia structured e-invoices between companies become mandatory from 01.01.2028.
Such a file already holds supplier, registration number, numbers, dates, amounts and the bank account, so:

```
python3 scripts/einvoice.py            # dry run: every *.xml under invoices.folder
python3 scripts/einvoice.py --apply    # adds one record per e-invoice to data/invoices/extraction.json
python3 scripts/invoices.py            # then the usual check
```

It is read carefully, because it comes from outside like any letter: a file with a DOCTYPE or ENTITY is refused
(no external entities), at most 2 MB, only known fields are taken as short plain text, amounts must be numbers, a file
without supplier, number, date or total is refused and listed. Nothing in it is opened or followed. And XML is **not
more true than a PDF**: the bank account goes through the same checks (0.53: a new or different account → STOP),
an unknown supplier is held (0.58).

## Folders (all inside your own `data/`, never in git)

```
data/invoices/inbox/<supplier>/<file>.pdf     ← documents, one folder per supplier (any names, any language)
data/invoices/statements/<file>.csv|.pdf      ← bank statements you download yourself
data/invoices/extraction.json                 ← what the assistant read (step 1)
```

**Bank statements.** Download them yourself from the internet bank — FLOKTRON never logs in to a bank.
CSV from any bank works (columns *date, counterparty, details, amount*, optional *currency*, in EN / LV / LT / ET / DE
names; incoming money is skipped — by the D/K column, or by the sign when outgoing payments are negative). The same
payment in two overlapping statements (October and October–November) counts once. PDF statements in the Swedbank layout work too if `pip install pypdf` is done; otherwise the script says so
and asks for CSV. In a PDF an amount from 1 000 may be written with a space («1 123.00») — it is read whole (0.99.73);
the payment details are taken over all their lines, so an invoice number on the second or third line is found. Only statements of **your** account are read (`invoices.our_iban` in `config.yaml`); a private account
statement in the same folder is skipped.

## config.yaml

```yaml
invoices:
  our_iban: "LV00BANK0000000000000"   # your company account in the statements
  our_vat: "LV00000000000"            # your VAT number; its country is "home" for the VAT check
  ray: L7                             # who gets the tasks (finance)
  whitelist: true                     # 0.58: invoices of new suppliers wait for the manager's ✅ / ⛔ (false = off)
```

## Rules

- **Nothing is paid, sent or deleted.** Tasks go into the morning message of the finance ray like any other task.
- **Dry run first**: `python3 scripts/invoices.py` shows everything and writes nothing; `--apply` writes.
- **Raw materials stay codes.** The base keeps supplier, number, dates and amounts — no product names, recipes or quantities.
- Every VAT remark is an ESTIMATE for your accountant to confirm, never advice.
- Supplier names and numbers come from outside: they are written as plain text, never as spreadsheet formulas.
- Test with fictional data first (`--test`: rows and tasks are marked TEST, the dashboard shows them with a *test* tag).
