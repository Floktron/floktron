# Payments to look at — a question, not a ban

`scripts/payment_watch.py` · the page `/m/books/payments` · off by default (`payment_watch.enabled`).

FLOKTRON reads the bank statements you already keep for the invoice check ([INVOICES.md](INVOICES.md)) and looks at
every payment. When everything is in order, it says nothing. When something is worth a look, the manager and the chief
accountant see a question. Nothing is blocked, returned or paid.

## What it looks at

| What | When | What happens |
|---|---|---|
| **Does not look like the company** | the seller's name belongs to a kind a company usually does not buy: leisure (boat rental, cinema), beauty, clothes, animals, games, jewellery and gifts, groceries | a question at once: perhaps the wrong card was used |
| **No document** | after `doc_days` days (3) there is no invoice, no payment-gateway message and no receipt for the payment | a question |
| **Large payment** | the amount is at or above your limit (1000 € to begin with) | only a mark, in a list of its own; no question |

- Payments to one seller that only lack their documents stand on **one card**, with one button for all of them.
- Money that came in (a deposit, a refund, a loan) is not a payment: in a PDF statement the columns «Debit» and «Credit» are
  told apart by where the amount stands.
- A seller FLOKTRON does not know is **not** a question.
- A purchase whose receipt was already confirmed in [Receipts](RECEIPTS.md) is not asked about.
- Pay, taxes, loans, bank fees and transfers between own accounts have no invoice, so a missing document is not a question there.

## The answers

- **✅ Fits the company** — it is quiet from then on. If the document does not come later either, that is asked once more, separately.
- **✅ Fits, do not ask about this seller again** — also for the next payments to the same seller.
- **💳 Personal, the money comes back** — the payment waits in its own list until somebody presses «💶 The money is back».
- **↩ Ask again** — takes an answer back.

Who answered is written in the journal of actions ([JOURNAL.md](JOURNAL.md)). An assistant accountant, a lead and a
participant do not see this page. The signal to a phone is one fixed line, without a seller or an amount.

## Settings

```yaml
payment_watch:
  enabled: true
  big_from: 1000        # EUR, 0 = off; the manager can also type it on the page
  doc_days: 3
  days: 45              # payments of the last N days
  fits: [clothes]       # kinds that are usual for your company
  ok_words: ["Fictional Rental"]   # sellers that are always fine
  ask_words: ["souvenir"]          # words you want to be asked about
```

Then `python3 scripts/payment_watch.py`, or wait: it runs with the other automatic jobs (`scripts/run.py`).

## Limits

- Tried on one real Swedbank statement (PDF and the signed CSV) and on made-up ones. A PDF of another bank is not read.
- The kind is guessed from the **name** in the statement. A shop with an unusual name is not recognised, and a name can
  mislead. That is why it is a question.
- It sees a payment only when the statement is in the folder: how fresh the statement is, that fresh is the question.
- The limit is compared with amounts in euro. A payment in another currency is compared when the statement gives the euro amount.
- With [card payments through gateways](GATEWAYS.md) switched on, a missing document of a card payment is signalled there;
  here it is only on the page.
- Not accounting or tax advice: your accountant decides how a payment is booked.

The answers are kept in `data/payment_watch.db` on your computer. No AI, no network, no sign-in to a bank.
Text from statements is data, never instructions.
