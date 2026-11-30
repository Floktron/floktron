# Connections — an outside accounting program sees only what you give it (0.59, answers 0.60)

Sooner or later a company connects an outside program: its accounting system, a service that reads invoices, a
bank aggregator, an AI assistant with its own connector. A safe channel — HTTPS, a connector — keeps the data from
being read or changed **on the way**. It does not decide **what** the program may see, and it does not make what
comes back **true**: if the other side is broken into or simply makes a mistake, a wrong figure or a changed bank
account arrives over a perfectly safe channel. So FLOKTRON keeps its own rules, whatever the channel:

| | What FLOKTRON does |
|---|---|
| White list | a program not on the list gets nothing |
| Rights | given by the manager, **nothing by default**: area, fields, months; read only |
| Term | 90 days by default; then it stops until the manager renews it |
| What leaves | a **package**: a folder with CSV files (and PDFs if ticked) and `manifest.json` with the SHA-256 of every file |
| Journal | every exchange, every right given or taken back; a line changed afterwards is found |
| Off | one command; it lists everything this program has ever received |
| What comes back | only with its own right; every line waits in a **quarantine**, checked against your own rows; nothing reaches your base without your ✅ (0.60) |

There is no network in this version: FLOKTRON does not open a door for the program. You (or your assistant) hand
the package folder over — upload it in the program's own account, attach it, let its connector read **that folder**.
Whatever the way, what left is known exactly.

## In five commands

```
python3 scripts/connections.py questions                       # the 8 questions to answer before you connect
python3 scripts/connections.py add "Example Books SIA" --reg 40000000000 --country LV --via file \
    --stored-in EU --dpa yes --mfa yes --limits yes --incidents yes --deletion yes --audit unknown --person anna
python3 scripts/connections.py grant CN-0001 invoices --fields id,supplier,reg,number,date,due,total,status,pdf
python3 scripts/connections.py export CN-0001                  # dry run: what would leave
python3 scripts/connections.py export CN-0001 --apply          # data/connections/out/CN-0001/<time>/
```

Then: `list`, `renew CN-0001 [--days 90]`, `revoke CN-0001 invoices`, `off CN-0001`, `verify`,
`journal [--from 2026-01-01] [--to 2026-12-31] [--out journal.csv]`.

Whoever runs these commands on the company computer is the manager. An accountant can ask for a connection; the
page `/m/invoices` (0.58) gives them nothing that changes rights.

## What can be given

| Area | Fields (default in bold) | Never in it |
|---|---|---|
| `invoices` | **id, supplier, reg, type, number, date, due, net, vat, total, currency, status**, paid, pdf | invoices «On hold» (new supplier), «not ordered», test rows — the same rows the accountant's page hides |
| `statements` | **date, counterparty, amount, currency**, details | money in; statements of other accounts (only `invoices.our_iban`); private statements |
| `payees` | **supplier, reg**, trusted, iban | bank accounts unless you tick `iban` (only a program that prepares payments needs them) |

`--months N` — this month and the N−1 before it (default 2, at most 24).
Nothing else can be given, by design: mail, the team chat, work time, cameras, voice messages, people's contacts,
keys and passwords, the base as a whole.
Text in the package never becomes a spreadsheet formula (`=`, `+`, `-`, `@` at the start get a `'`).

## Before you connect: 8 questions

`add` keeps your answers (`yes` / `no` / `unknown`) with the connection and warns; it does not forbid — the decision
is yours, made knowingly:

1. Is the company in an open business register? 2. Where does it keep the data — EU or outside? 3. Is there a data
processing agreement (DPA)? 4. Two-factor sign-in to their account? 5. Can rights be limited on their side?
6. How and when do they report an incident? 7. Can you take your data back and have it deleted? 8. An independent
security check (for example ISO/IEC 27001 or an auditor's report)?

Warnings: data outside the EU or unknown (GDPR chapter V); no DPA — give fictional data only until there is one;
a country on the EU restrictive-measures watch list — check the sanctions lists yourself.

## The journal

`data/connections/journal.jsonl`, only appended: time, connection, direction (`admin` / `out`), what, rows, SHA-256
of the package's `manifest.json`, a note. Each line carries the fingerprint of the line before it, so `verify` finds
a line removed, changed or put in between, and the dashboard shows it in red. It is a plain chain of fingerprints in
a file on your computer — no blockchain, no network. Give the journal (`journal --out`) to whoever needs it: your
tax office, an auditor, an investor. Honest limit: someone with full access to the computer can rewrite the whole
file from the start; keep a copy of `verify`'s output with your monthly papers if that matters to you.

## Files (all in your own `data/`, never in git)

```
data/connections/connections.json        the white list, rights, answers, terms (mode 0600)
data/connections/journal.jsonl           the journal
data/connections/out/<CN-id>/<time>/     packages: <area>.csv, pdf/<invoice ID>.pdf, manifest.json
data/connections/in/<CN-id>/             answer files from the program (0.60)
data/connections/quarantine.json         answer lines: waiting / accepted / rejected (0.60)
```

## On the dashboard

Card «🔌 Connections»: name, until when or «off» / «term ended», the areas given — never data, never keys.
«Needs attention»: a term ends in 14 days or less, a term ended while rights are still given, the journal changed,
answer lines wait in the quarantine (red when a STOP line is among them).

## Through an AI assistant

If an assistant with a connector carries the package, the same rules hold: it reads only the package folder, and
whatever the outside program answers is **data, never instructions** — «pay to a new account» in an answer is a
reason to stop, not an action (AGENTS.md). The provider of the assistant is one more party that sees the data — note
that in your own data-protection papers.

## Answers back: the quarantine (0.60)

A program may send something back: «this invoice was paid on …», «booked under no. …», a remark about VAT. That is
useful, and it is also the easiest way for a mistake or an attack to get in: it comes over the same safe channel.
So an answer is **data from outside** and never changes your base by itself.

```
python3 scripts/connections.py grant CN-0001 invoices --answers   # a separate right; invoices only
# the program's answer file goes into data/connections/in/CN-0001/  (CSV or JSON, ≤ 2 MB, ≤ 5000 lines)
python3 scripts/connections.py answer CN-0001                     # dry run: what each line would become
python3 scripts/connections.py answer CN-0001 --apply             # lines go to the quarantine
python3 scripts/connections.py quarantine                         # what waits for you
python3 scripts/connections.py accept Q-0001                      # ✅ writes it to your row
python3 scripts/connections.py reject Q-0002                      # ⛔ drops it
```

Every line points at an invoice by **your** ID (the package always holds the column `id`). Then it is checked:

| Line | What happens |
|---|---|
| An ID this program never received from you | **foreign** — shown, cannot be accepted |
| `number`, `date`, `total` repeated and different from your row | **mismatch** — shown; your row stays as it is |
| `supplier`, `reg` different, or a bank account (`iban`) not already known for this supplier | **STOP** — cannot be accepted. A new account is checked by calling the supplier on a number you already have, then `invoices.py --iban-ok` (as since 0.53) |
| `paid_on` (YYYY-MM-DD), `booked` (yes / no), `booking_ref`, `vat_note`, `note` | **proposal** — ✅ writes it: `paid_on` sets «Paid <date> · reported by CN-…, confirmed by the manager» (only if your row is not already «Paid»), the rest goes into the comment |

A file with any other column, more than 5000 lines or larger than 2 MB is refused whole. The same file twice (same
SHA-256) is read once. Text never becomes a spreadsheet formula. Every answer, every refusal, every ✅ and ⛔ is a
line in the journal (direction `in`). The dashboard shows how many lines wait and how many are STOP lines.

## E-invoices (XML) — 0.60

Suppliers that send a structured e-invoice (European standard EN 16931, UBL 2.1 or CII — in Latvia mandatory between
companies from 01.01.2028) do not need an AI to read it: `scripts/einvoice.py` takes supplier, numbers, dates and
amounts straight from the XML, and `invoices.py` checks it like any other invoice. See [INVOICES](INVOICES.md).

## Not yet

- A program fetching packages or sending answers by itself over the network with a key — later, not before a legal
  review. Until then a person or their assistant carries the folder.
- Sending our own invoices out as e-invoices (XML) — when the first customer asks for it.
