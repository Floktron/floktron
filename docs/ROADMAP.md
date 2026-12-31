# Roadmap

What FLOKTRON is being made into, and how the work on it goes. This page has no dates and makes no promises about
future functions: what is ready is in the [CHANGELOG](../CHANGELOG.md), release by release.

## The idea

**FLOKTRON collects, checks and reminds. You decide.**

It is not an autonomous system. The manager sets it up once: people, addresses, schedule, what may go out by itself
and what waits for a «yes». After that the daily routine runs on the company's own computer without anyone sitting in
front of it. The manager comes in when something needs them: confirms, declines, gives a task, looks at the result
and goes on.

## What this rests on today

| The daily question | How it works |
|---|---|
| Where does a letter go? | Every letter FLOKTRON sends passes one gate. By default a known address gets it; to an unknown one it is not sent, and the manager is told — [MAIL_GATE](MAIL_GATE.md) |
| Who says «yes»? | A reminder to a buyer, a supplier's new bank account, data for an outside program wait for a person — [FOLLOWUPS](FOLLOWUPS.md), [ACTION_GATE](ACTION_GATE.md) |
| Where is a receipt now? | Its card shows the step it is at and whose turn it is, from handing in to the refund — [RECEIPTS](RECEIPTS.md) |
| What if a button is pressed twice, or there is no connection? | A quick second press does not count. A work-time mark tapped on an open page without a connection stays on the phone and is sent later, with the time of the tap — [CHANNELS](CHANNELS.md) |
| What if the computer was off? | The morning run that was missed starts late, up to 4 hours by default, and after a long gap in working time the manager gets a message about it — [INSTALL](INSTALL.md) |
| What needs me now? | One page: what works, what waits for a decision, who has answered — [DASHBOARD](DASHBOARD.md) |

Limits: FLOKTRON works while its computer is on and has a connection. It can make mistakes when it reads a document or
a letter, so money, contracts and acceptance stay with a person.

## What we work on

The aim is a good tool for everyday work. In this order:

1. **Errors and security**: corrected first, in a release of their own when needed.
2. **Fewer steps**: a page is understood at a glance, an answer is one press.
3. **Settings**: each company switches on only the parts it needs and adjusts them to its own way of working.
4. **Texts that match the program**: the guide and these pages are compared with the code at every release.

A new function works first in the daily routine of an operating company, and only then comes into the open version.

## Encryption

FLOKTRON uses standard encryption and follows the standards. Files and archives (AES-256, SHA-256) keep a sufficient
margin even against a large quantum computer. The key exchange of private conversations (ECDH P-256,
[TEAM_CHAT](TEAM_CHAT.md)) is the part such a computer could one day open from an old recording. The way forward is a
second, post-quantum key (ML-KEM, NIST FIPS 203) next to today's one, when browsers offer it in their built-in
cryptography. This step is not built yet.

## Your wish

What is missing in your work? Write to us: [FEEDBACK](FEEDBACK.md).
