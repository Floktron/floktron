# Partner letters — business letters between two FLOKTRON companies (TEST, 0.74)

**Off by default.** `config.yaml → partner_mail: {enabled: true}`. Until the legal answers (questions 44–47 to the
company's lawyer) this is a test feature: try it with a fictional partner first (`python3 scripts/partner_mail.py demo`).

## What it is for

A general contractor orders tiles from a supplier; both use FLOKTRON. The request, the offer, the order and the
confirmation are ordinary e-mails — but each company wants a proof later: *this exact letter came from that partner,
on that day, unchanged*, and a list of all such letters kept in order. Partner letters give exactly that, and nothing
more.

## How the letters travel — there is no FLOKTRON server

```
Company A computer                                        Company B computer
FLOKTRON A ── signs ──► A's own mailbox (A's provider) ──► internet mail ──► B's mailbox ──► FLOKTRON B checks, keeps
     │                                                                                              │
data/partner_mail/ (copy + journal)                                         data/partner_mail/ (copy + journal)
```

- Each letter goes **from the company's own address, through the company's own mail service**, with its own logo and
  signature — exactly as a letter written by hand. FLOKTRON delivers nothing itself and has no catalogue of companies.
- Neither FLOKTRON (the project) nor SIA KOAGU ELEMENT sees, receives or stores any of these letters.

## Who sees what on the way

| Who | What they see |
|---|---|
| The mail service of the sender and of the receiver | Addresses, time, subject. The content as each service keeps mail: Gmail keeps letters readable; Proton keeps them encrypted, but a letter that arrives from another service is readable to Proton when it arrives. |
| Mail servers in between | They pass the letter over TLS; they do not keep it. |
| Each company's computer | Its own copies and journal in `data/partner_mail/`; its own key for each pair in the system key store. The private half never leaves the computer. |
| FLOKTRON (the project), SIA KOAGU ELEMENT | Nothing. |

The signature shows a change, a wrong sender or a replay. It does not encrypt: the mail services read the letter as
any other.

**What a company can do itself:** keep `data/` outside a cloud drive, or turn on the cloud's own end-to-end
encryption; turn on disk encryption; for Gmail use an app password and revoke it when it is no longer needed; for each
partner keep only the kinds of letters needed, or pause / turn off.

## How two companies find each other — by invitation only

1. A makes a code: `python3 scripts/partner_mail.py invite --email info@partner.lv` → a code `FLK2-…`, **valid 24
   hours**. Inside: A's address, A's **public** key for this pair, the fingerprint (SHA-256) of a random number that A
   keeps to itself for now, and a one-time word. Nothing in the code lets its reader sign a letter. The code is written
   to `data/partner_mail/invites/PM-….txt` (owner-only), never printed or logged, and the file is removed when the
   partner accepts.
2. A gives the code to B any way: e-mail, Telegram, paper.
3. B accepts: `python3 scripts/partner_mail.py accept FLK2-… --name "Partner SIA" --apply` — B's FLOKTRON makes its own
   key, and one signed «hello» letter with B's public key goes to A. Or B ignores the code: after 24 hours it is dead.
   (The code itself names the day its 24 hours run out; the exact moment is kept by A, who refuses an acceptance that
   comes later.)
4. A reads its mail: `read --apply`. A's FLOKTRON keeps B's key, answers with one letter that carries the random number,
   and shows 6 digits. If the answer could not be sent, the next `read --apply` sends it.
5. B reads its mail: `read`. B's FLOKTRON checks that the number fits the fingerprint in the code and shows its 6 digits.
6. **Both screens now show the same 6 digits** (never written in a letter). The two people call each other, compare
   them, then both `confirm PM-… 123456`. Take the phone number from a contract or your own contacts, not from the
   invitation.

What the digits show: they are made from both public keys and A's number. If someone changed the code on the way, or
accepted it in B's place, the two computers hold different keys and the digits differ — then do not confirm; turn the
pair off and make a new invitation. B's key reaches A before A tells the number, so nobody can look for a key that gives
the right digits; a guess succeeds once in a million. If a second acceptance of the same invitation comes with another
key, `read` says so.

**A pair made before 1.1.17** used one common key made from the code. It is not used any more: letters signed that way
are not taken and nothing can be sent. Update both sides and link again; the old archive and journal stay and `verify`
still checks them.

## The settings of each partner

`set PM-… --accept yes|no --kinds order,confirm --pause --resume --off`

| Setting | What happens |
|---|---|
| accept: yes (default) | signed letters of the chosen kinds are checked, kept and journalled |
| kinds | request, offer, order, confirm, other — others stay ordinary mail («skipped» in the journal) |
| pause | letters are not taken, nothing can be sent; resume later |
| off | the pair is ended on this side; the partner's letters are ordinary mail again |

## What is checked in every letter

The signature `v=3; p=PM-…; k=order; n=12; t=…; s1=…; s2=…` is an Ed25519 signature made with the **sender's own** key
over: the sender, the receiver, the time of signing, the Message-ID, the subject, the kind, a running number and **the
content of every part of the letter, attachments too**. It travels twice in the same letter: in the header
`X-FLOKTRON-Partner` and in a small attachment `floktron-partner.sig` (the partner sees it as one more file; nothing
secret is inside, and a letter where that file holds anything else is refused).

Why twice: a mail service may rewrite a letter on the way. In the test of 01.12.2026 one service dropped the unknown
header, wrote its own Date and re-encoded the text. So what is signed is what survives such a rewrite — the decoded
text and files, not their encoding, and the signing time inside the signature, not the Date header. Letters signed
the earlier way (`v=1`, `v=2`, before 1.1.17) are not taken.

A letter from a partner that carries no signature at all is ordinary mail: it is not kept, and `read` says how many
such letters came, so a lost signature is seen, not skipped silently.

The receiving FLOKTRON refuses and journals:

- a changed text, subject or attachment (signature does not match),
- a letter from another address than the partner's,
- a letter already read (the running number is not new — a replay),
- a letter for a pair it does not know (ignored).

A signed letter says nothing about whether the order is wise — only that it came unchanged from the partner's FLOKTRON.

## What is kept, and where — only on your computer

`data/partner_mail/`: `partners.json` (0600: address, name, status, ticks, running numbers — never a key),
`archive/PM-…/*.eml` (the letters as sent / received), `journal.jsonl` (time, pair, kind, number, subject up to 120
characters, file, SHA-256, chained: each line holds the fingerprint of the line before), `outbox/` (letters of a dry
run without `--apply`). The keys of the pair (ours, and the partner's public one) are in the system store (Keychain, Credential Manager, Secret Service);
`key_store: file` is only for tests and the demo. `python3 scripts/partner_mail.py verify` finds a changed or removed
journal line and a changed or missing archived letter. Both companies' journals list the same letters with the same
SHA-256.

## Honest limits

- The signature shows which FLOKTRON signed the letter. Who the company behind it is, the two people settle by phone.
  Whether this is enough for the tax office or a court is a question to the lawyer (44–47).
- The names of attached files and other headers (Reply-To, Cc) are not signed; the content of the files is.
- Whoever has the company's computer with its open key store can sign as that company.
- Partner letters need the Python package `cryptography`. There is no ready package for a Mac with an Intel processor:
  there the feature refuses to start.
- The letters are ordinary e-mail: they are as private as the two mail services make them.
- Partner letters are separate from [PARTNERS.md](PARTNERS.md) (0.51: profile cards over the task-page tunnel).
