# Leave and sick days — for the accountant

`scripts/absences.py`, `scripts/country_rules.py` · the page `/m/books/people` («📒 Accounting» → «🗓 Leave and sick days»).
Off by default: `absences: {enabled: true}` in `config.yaml` turns it on.

The chief accountant or the manager writes down who was away: a person, what it was and two dates. The accountant gets
hours and days of the month in one file and does not collect them from messages at the end of the month.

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

It is an estimate for planning. The program of the accountant decides.

## Rules of the country

They live apart from the program, in `scripts/country_rules.py`, each with its source and the day it was checked. There
is one country now — **Latvia** (`company.country: "LV"`), checked on 25.12.2026:

| Rule | Source |
|---|---|
| at least four calendar weeks a year | [LV portāls](https://lvportals.lv/skaidrojumi/312624-butiskas-nianses-par-ikgadeja-atvalinajuma-izmantosanu-2020) |
| public holidays inside a leave are not leave days; the day off that replaces a holiday is counted | [LV portāls](https://lvportals.lv/e-konsultacijas/36051-ja-atvalinajuma-laika-iekrit-parcelta-darba-diena-2025) |
| sickness gives the right to leave, unpaid leave only up to four weeks a year | [LV portāls](https://lvportals.lv/e-konsultacijas/32739-laiks-kas-dod-tiesibas-uz-ikgadejo-apmaksato-atvalinajumu-2024) |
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

The chief accountant and the manager. An assistant accountant, a lead and the person themselves do not see the page.
Records are in `data/absences.jsonl`, encrypted like the hours ([DATA_AT_REST.md](DATA_AT_REST.md)); without the data
key nothing is written. The journal of actions gets the number of a record, not the name and not the kind.

## What it does not do

No pay, rates or taxes; no requests and approvals of leave; no reminders to people; nothing is sent to a tax office or to
anyone else. Network: none.
