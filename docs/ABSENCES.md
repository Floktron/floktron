# Leave and sick days — the person, the manager, the accountant

`scripts/absences.py`, `scripts/leave.py`, `scripts/person_card.py`, `scripts/country_rules.py`.
Off by default: `absences: {enabled: true}` in `config.yaml` turns it on.

| Who | Page | What they do |
|---|---|---|
| every person | «🏖 Leave», `/m/leave` | see how many days are left, pick days, put leave off, say «I am ill» |
| the manager | «🏖 Leave», `/m/leave/team` | approve a request or take single days off |
| the chief accountant and the manager | «📒 Accounting» → «🗓 Leave and sick days», `/m/books/people` | open the card of a person, download the documents |

## A request for leave

1. The person taps the first and the last day in a calendar. Several pieces fit in one request. A dot marks important
   days at work; they may be asked for too.
2. The manager gets the request with a hint: others of the same role are away («1 of 3 stay»), important days of the crew
   (a handover, concrete), more days than are left, earlier than the first leave is due, no room for one part of 14 days
   in a row. **The hint never forbids.** A worker is compared with the same crew, a lead with the leads under the same head.
3. The manager approves all days or taps the ones that do not fit. Approved days are leave records at once; the others
   stay with the person. The person's own request is decided by another manager; the only manager enters their own days
   on the card.

«Remind me later» puts leave off for 1, 3 or 6 months. A new person hears it `remind_days` (30) days before the first
leave may be asked for, and on that day — each once. `ask_by` (20) is only a line on the page.

**«I am ill»** sends only the day: an open sick leave begins today, and the manager and the chief accountant hear that
there is a new record. A slip can be taken off the same day. **«Something urgent, personal»** asks for one day; the
manager answers: as leave, without pay, or not possible. There is no field for a reason. Notifications never carry a name
or the kind of absence.

## The card of a person

`/m/books/person?pid=…` shows one month. First what is missing: a week not approved, a day without an end mark, a receipt
that is not finished, an open sick leave, the first working day. Then tiles: hours, receipts to refund, leave left, sick
leave, works from. A tap opens the lines.

- **Hours** come from «🗓 Week» when it is on: lunch taken off, extra hours added ([WORKTIME.md](WORKTIME.md)).
- **Receipts** are refunded only in money. They are never turned into hours: hours are pay and are taxed as pay.
- **Probation** is ordinary work: hours and leave count from the first working day.
- **«Download documents»** is one Excel file with the hours, leave and sick days and receipts of the month. The phone,
  the address, photos and messages are not in it.

## The records

The chief accountant or the manager can also enter days by hand on the card: what it was and two dates.

| Kind | What is kept | Days shown |
|---|---|---|
| 🏖 Leave | first and last day | calendar days, leave days (without public holidays), working days Mon–Fri |
| 🤒 Sick leave | first and last day; the last day may stay empty until it is closed | calendar days, working days |
| ⏸ Unpaid leave | first and last day | calendar days, working days |

- **Sick leave — only the dates.** No diagnosis, no number and no picture of the certificate; there is no field for a
  text. Dates of sickness are still sensitive personal data: decide with your lawyer how long you keep them.
- **Days never lie over each other.** Sickness inside a leave: take the leave off, enter it again shorter, then the
  sick leave.
- **A mistake** is taken off with «Take off». The file only grows: a step is a new line and the old one stays.

## The balance of leave

The accountant enters the balance on a day — from their own program — and the days a year. From that day FLOKTRON adds
the yearly norm day by day (norm × days ÷ 365) and takes off the leave written down here. A ⚠️ says when more than a
year's leave is not used, or when unpaid leave of the year is over the limit that changes the right to leave.

Whoever began within a year needs only the first working day: the balance is counted from it, starting with 0.

It is an estimate for planning. The program of the accountant decides.

## Rules of the country

They live apart from the program, in `scripts/country_rules.py`, each with its source and the day it was checked. There
is one country now — **Latvia** (`company.country: "LV"`), checked on 25.12.2026:

| Rule | Source |
|---|---|
| at least four calendar weeks a year | [LV portāls](https://lvportals.lv/skaidrojumi/312624-butiskas-nianses-par-ikgadeja-atvalinajuma-izmantosanu-2020) |
| public holidays inside a leave are not leave days; the day off that replaces a holiday is counted | [LV portāls](https://lvportals.lv/e-konsultacijas/36051-ja-atvalinajuma-laika-iekrit-parcelta-darba-diena-2025) |
| sickness gives the right to leave, unpaid leave only up to four weeks a year | [LV portāls](https://lvportals.lv/e-konsultacijas/32739-laiks-kas-dod-tiesibas-uz-ikgadejo-apmaksato-atvalinajumu-2024) |
| the first leave may be demanded after six full months, and the whole of it | [LV portāls](https://lvportals.lv/e-konsultacijas/17790-atvalinajums-pec-sesiem-darba-menesiem-2019) |
| one part of the leave of a year is not shorter than two weeks in a row; single days are the employer's good will | [LV portāls](https://lvportals.lv/e-konsultacijas/37500-ikgadeja-atvalinajuma-izmantosana-pa-dienam-ir-darba-deveja-noteikta-privilegija-2025) |
| probation up to three months, with all the rights of ordinary work | [LV portāls](https://lvportals.lv/skaidrojumi/352541-parbaudes-laiks-darba-attiecibas-kas-darbiniekam-jazina-2023) |
| the list of public holidays | [likumi.lv](https://likumi.lv/ta/id/72608) |

These are explanations, not binding advice. The closing day of the Song and Dance Festival is not in the list. For a
country without rules the dates are kept and the balance is not calculated: a number is never guessed.

## The file

«⬇ Hours and days of the month, Excel» on the page, and the same two sheets in «📦 Month pack» ([BOOKS.md](BOOKS.md)):

- **People** — days worked, hours, hours over the daily norm, night, weekend/holiday, days without an end mark (when
  work time is on, [WORKTIME.md](WORKTIME.md)); leave days, sick days, unpaid days, the balance at the end.
- **Absences** — every record with its days inside the period.

Hours over the daily norm are counted day by day. With summed working time the accountant counts overtime for the whole
reference period.

## Who sees it, where it is kept

The cards: the chief accountant and the manager, not an assistant accountant and not a lead. A person sees only their own
days on «🏖 Leave».
Records are in `data/absences.jsonl`, encrypted like the hours ([DATA_AT_REST.md](DATA_AT_REST.md)); without the data
key nothing is written. The journal of actions gets the number of a record, not the name and not the kind.

## What it does not do

No pay, rates or taxes; leave used in advance is not settled when a person leaves; nothing is sent to a tax office or to
anyone else. Network: none, only the usual signal to a person's own phone.
