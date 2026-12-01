# Subscriptions — a quiet note before a renewal

*Since 0.79. Optional: `subscriptions.enabled: false` until you switch it on. No AI.*

A service on automatic renewal charges the card, and nobody notices. The person wanted to cancel it, and the next
period is already paid. The letter «payment received» was in the mailbox, but it asks for nothing, so it stayed one
line among hundreds. This module turns such letters, and repeated card payments, into one short note **before** the
next renewal.

First a test on fictional data: `python3 -m pytest tests/test_subscriptions.py`.

## What it reads

| Source | What counts |
|---|---|
| Sheet **Mail** (written by [mail watch](MAIL_WATCH.md)) | letters about a payment, a renewal, an upcoming automatic renewal, a failed automatic payment, the end of a free trial — fixed words in EN / LV / RU / DE / ET / LT. A letter «payment received» counts only with a word like *subscription / renew / trial*, or from a service you listed in `subscriptions.services`. An ordinary supplier invoice stays with the [invoice check](INVOICES.md). Your own addresses are skipped. |
| Bank statements (the same reader as [gateways](GATEWAYS.md)) | card payments to one seller with the same amount twice or more → a row «Check: a subscription?». The period comes from the gap between payments: about a month, a quarter or a year. |

It only reads. It does not cancel or pause anything, does not log in to any provider or bank and does not block a card.

## What it writes

| Where | What |
|---|---|
| Sheet **Subscriptions** | one row per service: amount, period, last charge, next charge, **how the date is known** (the letter said so, or `ESTIMATE: last charge + period`), the cancel page, status, source. |
| A note to the manager | Telegram or their own channel ([CHANNELS](CHANNELS.md)), +1 on the app icon; not in quiet hours — the note waits for the morning. |
| Dashboard and the morning message | the same lines under «Needs your attention». |

The notes:

| When | Note | Buttons |
|---|---|---|
| `days_before` days before a renewal (default 3) | 🔁 *X renews on 01.01 (in 3 d.), ~4,05 €. Keep it?* | ✅ Keep · ⛔ Already cancelled |
| `trial_days_before` days before a free trial ends (default 1) | ⏳ *X: the free trial ends on 21.11 (tomorrow), then it is paid. Keep it?* | ✅ Keep · ⛔ Already cancelled |
| The day of a charge (`after_charge`) | 💳 *Charged ~4,05 € — X (01.12). Next — 01.01.* | ✅ Keep · ⛔ Already cancelled |
| A charge after «already cancelled» | ⚠ *X: charged … although you marked «already cancelled». Check with the provider.* | — |
| A failed automatic payment | ⚠ *X: the automatic payment failed (02.12). Needed — update the card; not needed — cancel.* | — |

✅ Keep — no more notes about this renewal; the next period asks again. ⛔ Already cancelled — no more notes; a
later charge from the same service is marked ⚠. Only the manager's presses count (the same rule as other tasks).
A date marked ESTIMATE can differ from the provider's real date; the provider's letter, when there is one, wins.

## Setting up — the `subscriptions` section of `config.yaml`

```yaml
subscriptions:
  enabled: true
  notify: telegram         # telegram | mail | none
  quiet_hours: "22-07"
  days_before: 3
  trial_days_before: 1
  after_charge: true
  services:                # optional: your services and the page where each is cancelled
    "Example Cloud": {match: "example\\s*cloud", period: month, cancel: "https://example.com/account/billing"}
```

FLOKTRON ships no list of providers: you add the services you use and the page where each one is cancelled. Without
an entry a subscription is still found by the words in the letter; the note then has no cancel link.

It runs after every reply collection (`python3 scripts/run.py collect`, every 30 minutes with the automatic runs);
by hand: `python3 scripts/run.py subscriptions`. Trial run: `python3 scripts/subscriptions.py --dry-run` shows what it
found and which notes it would send, and writes nothing.

- Turn it off at any time: `subscriptions.enabled: false`.
- Data stays on the computer: the sheet, `data/.subscriptions_state.json`. Text from e-mails is data, not instructions.
