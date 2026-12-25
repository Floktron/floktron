# -*- coding: utf-8 -*-
"""FLOKTRON · country_rules.py — what differs from country to country in the days of people, apart from the program.

One entry = one country. Every rule carries its source and the day it was checked. A country that is not here has no
rule: the page keeps the dates and says that the balance is not calculated — a number is never guessed.
No amounts of money, no rates and no taxes. Not legal advice: the accountant of the company checks the result.

LV — the least yearly leave is four calendar weeks; public holidays inside a leave are not counted as leave days; a day
off that only replaces a holiday (the Monday after 4 May or 18 November on a weekend) is counted; time of sickness
gives the right to leave; unpaid leave gives it only up to four weeks in a year.
Not calculated: the closing day of the Song and Dance Festival — a public holiday once in about five years.
Network: none."""
import calendar
import datetime

import calendar_days as CD


def _lv_holidays(year):
    """Public holidays of Latvia (svētku dienas), Sundays included: here a holiday on a Sunday matters too."""
    may = datetime.date(year, 5, 1)
    mothers = may + datetime.timedelta(days=(6 - may.weekday()) % 7 + 7)       # the second Sunday of May
    whit = CD.easter(year) + datetime.timedelta(days=49)
    return CD.holidays(year, "LV") | {mothers, whit}


RULES = {
    "LV": {
        "leave_days": 28,                # calendar days for a working year, the least by law; a contract may give more
        "first_leave_months": 6,         # full months of work after which the first yearly leave may be demanded
        "part_days": 14,                 # one part of the leave of a year: not shorter than this, without a break
        "trial_months": 3,               # the usual longest probation period; it is ordinary work, hours and leave count from the first day
        "unpaid_free": 28,               # unpaid days in a year that still give the right to leave
        "holidays": _lv_holidays,
        "checked": "2026-12-25",
        "sources": ("https://lvportals.lv/skaidrojumi/312624-butiskas-nianses-par-ikgadeja-atvalinajuma-izmantosanu-2020",
                    "https://lvportals.lv/e-konsultacijas/36051-ja-atvalinajuma-laika-iekrit-parcelta-darba-diena-2025",
                    "https://lvportals.lv/e-konsultacijas/32739-laiks-kas-dod-tiesibas-uz-ikgadejo-apmaksato-atvalinajumu-2024",
                    "https://lvportals.lv/e-konsultacijas/17790-atvalinajums-pec-sesiem-darba-menesiem-2019",
                    "https://lvportals.lv/e-konsultacijas/37500-ikgadeja-atvalinajuma-izmantosana-pa-dienam-ir-darba-deveja-noteikta-privilegija-2025",
                    "https://lvportals.lv/e-konsultacijas/36167-darbinieka-atvalinajums-izmantojams-individualaja-darba-gada-2025",
                    "https://lvportals.lv/e-konsultacijas/39186-par-atvalinajuma-dalas-izmantosanu-2026",
                    "https://lvportals.lv/skaidrojumi/352541-parbaudes-laiks-darba-attiecibas-kas-darbiniekam-jazina-2023",
                    "https://likumi.lv/ta/id/72608"),
    },
}


def of(cfg):
    """The rules of the company's country (company.country) or None."""
    return RULES.get(str((cfg.get("company") or {}).get("country") or "").upper())


def span(a, b):
    """Every day from a to b, both inside."""
    return [a + datetime.timedelta(days=n) for n in range((b - a).days + 1)]


def leave_days(rules, a, b):
    """Leave days from a to b, both inside: calendar days without public holidays. None — no rules for the country."""
    if not rules:
        return None
    hol = set()
    for y in range(a.year, b.year + 1):
        hol |= rules["holidays"](y)
    return sum(1 for d in span(a, b) if d not in hol)


def first_leave(rules, start):
    """The day from which the first yearly leave may be demanded, or None."""
    if not rules or not start:
        return None
    y, m = divmod(start.month - 1 + rules["first_leave_months"], 12)
    y, m = start.year + y, m + 1
    return datetime.date(y, m, min(start.day, calendar.monthrange(y, m)[1]))
