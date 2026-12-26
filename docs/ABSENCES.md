# Leave and sick days — the person, the manager, the accountant

`scripts/absences.py`, `scripts/leave.py`, `scripts/who_where.py`, `scripts/person_card.py`, `scripts/country_rules.py`.
Off by default: `absences: {enabled: true}` in `config.yaml` turns it on.

| Who | Page | What they do |
|---|---|---|
| every person | «🏖 Leave», `/m/leave`; also from «🧾 Receipts» and «🗓 Week» | see how many days are left, pick days, put leave off, say «I am ill» |
| the manager | «🏖 Leave», `/m/leave/team` | approve a request or take single days off |
| a lead or a head, the manager | «📅 Who is where», `/m/leave/who` | see who is away on a day and say who stands in |
| the chief accountant and the manager | «📒 Accounting» → «🗓 Leave and sick days», `/m/books/people` | open the card of a person, download the documents |

## A request for leave

1. The person taps the first and the last day in a calendar. Several pieces fit in one request. A dot marks important
   days at work; they may be asked for too.
2. The manager gets the request with a hint: others of the same role are away («1 of 3 stay»), important days of the crew
   (a handover, concrete), more days than are left, days taken in advance, earlier than the first leave is due.
   **The hint never forbids.** A worker is compared with the same crew, a lead with the leads under the same head.
3. The manager approves all days or taps the ones that do not fit. Approved days are leave records at once; the others
   stay with the person. The person's own request is decided by another manager; the only manager enters their own days
   on the card.

### Two weeks in a row

The law asks for one part of the leave of a working year that is not shorter than two weeks in a row. FLOKTRON keeps it
whole; this is the one rule that is not a hint:

- 28 days of a year are 14 days in a row and 14 days that may be taken one by one, in any order.
- In «14 days in a row» one tap on the first day sets all of them. When the single days have run out, every tap does so.
- A request that would leave no room for the 14 days is not sent. The manager cannot cross single days out of them, and an
  urgent personal day cannot be taken from them.
- After them the rest is free: by days, or moved to the next year — only with the written consent of the person and for one
  year. FLOKTRON does not make that paper.
- The person hears it once, 90 days before the working year ends; the card of the person shows it too.

The working year begins on the first working day of the person. Without that day or a balance nothing is forced. If the two
weeks were taken before FLOKTRON, the accountant says so together with the balance. When 14 days do not fit into the year
any more, nothing is forced either. Entries by hand are facts and are never refused.

«Remind me later» puts leave off for 1, 3 or 6 months. A new person hears it `remind_days` (30) days before the first
leave may be asked for, and on that day — each once. `ask_by` (20) is only a line on the page.

**«I am ill»** sends only the day: an open sick leave begins today, and the manager and the chief accountant hear that
there is a new record. A slip can be taken off the same day. **«Something urgent, personal»** asks for one day; the
manager answers: as leave, without pay, or not possible. There is no field for a reason. Notifications never carry a name
or the kind of absence.

## Who is where

One calendar for those who lead people (`scripts/who_where.py`). The manager sees everyone; a head and a lead see only the
people below them. A day shows how many are away; a tap shows by crews who is on leave, on a business trip or away, until
when, and who stands in.

- A lead hears at once that one of their people asks for days, before the decision. The lead chooses **who stands in**; the
  manager sees it next to the request, with a warning when that person is away too. The manager decides, not the lead.
- **Sick leave, unpaid leave and personal days are only «away» for a lead**, without the last day: health and private reasons
  stay with the manager and the accountant.
- **A business trip** is entered by the manager. It takes no leave and does not change the hours.

## The card of a person

`/m/books/person?pid=…` shows one month. On top: the name, the role and the crew, the first working day, «Write» (a private
conversation in the team chat) and «Call» (the number the person gave in «👤 About me», else the one written in «👥 Team»).
Then what is missing: a week not approved, a day without an end mark, a receipt that is not finished, an open sick leave, the
first working day. Then four tiles: hours, receipts to refund, leave left, sick leave. A tap opens the lines; a receipt that is
not finished opens itself. Days are written down inside their own tile: sick leave in «Sick leave», leave in «Leave left».

The first working day is one field in «👥 Team» when a person is added; the card reads the same date.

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
| the year of leave is the working year of the person, not the calendar year | [LV portāls](https://lvportals.lv/e-konsultacijas/36167-darbinieka-atvalinajums-izmantojams-individualaja-darba-gada-2025) |
| a part may move to the next year with written consent, for one year; at least two weeks in a row stay in this year | [LV portāls](https://lvportals.lv/e-konsultacijas/39186-par-atvalinajuma-dalas-izmantosanu-2026) |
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
