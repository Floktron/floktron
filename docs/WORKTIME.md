# Work time — start, pause, end in Telegram; hours on the dashboard

Your team marks the working day with three buttons in the work chat with your bot. The manager sees who is at work
now, the hours of today and of the month, and what needs a look. Once a month there is a table for the accountant.
Everything runs on your computer and stays in your `data/` folder.

## What a team member sees

Three buttons always stay under the message field:

| Button | What happens |
|---|---|
| **▶ Start** | the shift starts. With `worktime.geo: true` the phone asks once to share its location **at this moment**: one point is kept, nothing during the day |
| **⏸ Pause** / **▶ Back** | a break; the pause is not counted as work |
| **⏹ End** | the shift ends; the bot answers with today's hours |

**Plain words work too (0.64.2).** A short message whose first word is *start / pause / back / done* — in Russian
«начал / пауза / продолжил / закончил», in Latvian «sāku / pauze / turpinu / beidzu» — is understood. The bot never
marks it by itself: it answers *"End the day at 15:44? ✅ Yes / ✖ No"*, and on ✅ the day keeps the time of the
person's own message, not the time of the answer. A longer sentence («закончил плитку в ванной…»), a command, or a
reply to a task is not a mark. A start in words has no location point — for the point, tap **▶ Start**.

`/hours` shows my hours today, this week and this month. The morning task (mail or Telegram) stays as before: the
person gets the task, then taps **▶ Start**.

At `worktime.remind_at` (default 20:00) the bot asks whoever has not ended: *"Still at work? Started 07:48, 12 h so far."*
with **⏹ End now** / **▶ Still working**. If nobody answers, the shift is marked **"no end mark"** and its hours are
**not counted**: FLOKTRON never makes hours up. The manager corrects the day.

Whoever marks time on their own page ([channels](CHANNELS.md)) gets the same question there and as a push (0.47).

**The end of the working day by the contract (0.99.55, off by default).** With `worktime.auto_end.enabled: true` and a
contract end for the person (`day_end` in «👥 Team» — counted only when the person's work time is on, `worktime.day_ends`, `worktime.day_file` or the company-wide
`worktime.day_end`), a shift without an end mark is handled this way: `ask_after_min` (60) after the contract end the
bot asks *"Still at work? Your working day by the contract ends at 17:30…"* (instead of the 20:00 question); at
`close_after_min` after the contract end (when set, e.g. 120) or at `close_at` (23:59), whichever comes first, or when the bot finds the open day later, the log gets a plain end mark **at the contract end**
(`"by": "auto"`), and the person is told: *"Your day 03.12 was closed automatically at 17:30… If it was different,
tell your crew lead or the manager."* The day carries the flag «closed automatically» on the dashboard and in the month
table. **▶ Still working** keeps that shift open (a night on duty, an urgent job) — the person ends it. A shift that
started after the contract end, a person without a contract time, a start — never automatic. The automatic end may
be shorter or longer than the real day: the person sees it, and the manager corrects it with a reason, as below.
Which rules apply (normal day, overtime, how long records are kept) is set by the company for its country — FLOKTRON
counts by the settings it is given.

**The counter stops at midnight (`worktime.midnight.enabled: true`).** An open shift always stops at 00:00 and never goes
on into the next day; work after midnight begins with a new **▶ Start**. Without an end mark only the working time by the
contract is counted: from the contract start (or the real start, if later) to the contract end, own pauses taken off. The rest up to midnight is not counted. The pages show the day, the time and the
hours, without a remark; the month table for the accountant has a column for such days, only when there are any. What counts 0 hours: a start after the contract end, a day off (Sunday, a Saturday without its own time, a
public holiday of `company.country`, `company.holidays`, `worktime.holidays`), a person without a time in the contract or
with «no norm». A contract time that passes midnight (22:00–06:00) is one shift and stops at the next noon.

- The working time by the contract is set in «👥 Team» → the person → «Working time by the contract, from / to» and
  «Saturday, from / to»; for the whole company — one setting,
  «👥 Team» → «🕘 Company schedule»: start, end, working days, lunch (`data/schedule.json`; before it is set — `worktime.day_start`,
  `day_end`, `sat_start`, `sat_end`, `work_days`, `lunch_min` of `config.yaml`). For a person only what differs is filled in. With no
  time at all the day counts nothing and the lead sees «no schedule set».
- One question on the same day, `ask_after_min` (60) after the contract end; it ends with the day. Nothing is asked about past days.
- **🕒 Change hours** — a day and «+2 h», no words. The lead or the manager accepts (the hours become a line of the week) or
  rejects. It can be sent until the week is approved; a week with hours that wait for a decision is not accepted by itself.
- The contract time a day was counted by is written into the log (`stop`), so a later change of the contract does not change it.
- A tap at 23:59 that arrives after midnight keeps its time; a manager's correction always wins.
- `from` (a date) leaves the shifts that started earlier as they were.

Each row of `worktime.days()` says where its hours come from: `src` = `mark` (the person), `contract` (counted by the contract),
`fix` (corrected by the manager); accepted «Change hours» are lines `bonus` with `expl` in data/week.jsonl.

**The time of the tap, not the time of arrival (0.47).** If the computer with FLOKTRON was off or asleep, or the
phone had no connection, a mark arrives later. The day keeps the time when the button was tapped (the time of the
Telegram message, or the phone's clock on the page), and the log keeps both: `late` (minutes) and `got` (when it
arrived). The person sees «Tapped at 07:45 — it reached the computer 104 min later», the manager sees the mark under
**to check**. Not believed: a time in the future, a time before the person's previous mark, a mark older than 26
hours — those get the time of arrival and the same flag. A phone clock can be set by hand, so, like the location
point, this is a check, not proof.

A night shift (22:00 → 06:30) is one shift on the day it started; night hours are counted separately.

**Not everyone marks time** (0.92.1). A person added in «👥 Team» with «work time: no» gets no Start / Pause / End
buttons, no location request and no «Still at work?» in the bot — the card and the bot say the same. Switched to «yes»
in the card, the buttons are back at the person's next message; no restart. People written only in `config.yaml` are
not touched — except the manager: without `time: true` in `channels.people` the manager has no buttons either
(0.99.6; `/who` stays). `worktime.off_file` (optional) — `{"off": [chat ids]}` kept by another program.

## What the manager sees

On the dashboard ([DASHBOARD](DASHBOARD.md)), the block **⏱ Work time**:

- four numbers: at work now (3/6), hours today, hours this month, marks to check;
- every person: green = working, blue = on pause, grey = finished or not here today; the site from the start mark
  — green ✓ when inside the site radius, orange with the distance when far;
- **one line per person a day (1.1.26)** — a second shift the same day (start, end, start again) no longer makes a
  second line: the hours are added, the line shows the shift that is still open, a day of closed shifts reads «first
  start – last end». The same on the phone (🛠 Work). The log and the month table are not changed;
- the month: days, hours, overtime (over `day_hours` a day), night hours, weekend and holiday hours;
- **to check**: no end mark, started far from the site, a very long day, a mark that arrived late, every manager correction with its reason.
  The first ones also go to "Needs your attention".
- **A person no longer in the team (0.99.57)** — marks of a person who has left the team (not in `worktime.people`,
  not joined by a link, not on the page) are still shown, with «🗄 no longer in the team — does not need attention»,
  and do not go to «Needs your attention». Bring the person back in «👥 Team» and the marks count as before.

In the bot, `/who` (managers only) lists who is at work now.

## Without Telegram

Telegram is the easiest channel, not the only one. Any other channel — the dashboard on the office computer, a
kiosk tablet at the entrance, an e-mail or SMS gateway you already have — marks the same way with one command:

    python3 scripts/worktime.py mark --who "Anna" --action start --by kiosk     # start | pause | back | end

The mark goes to the same log and the same hours; the dashboard shows which channel it came from.

With [channels](CHANNELS.md) a person who chose their own page gets ▶ Start / ⏸ Pause / ⏹ End right there
(`time: true` and `worktime_who` in `channels.people`) — with one location point at the start if the phone allows it; marks come `by: web`.

### One person, one shift — even from two channels

A person may have the bot, the page and the app at once. If their shift is already on in one of them, ▶ Start in
another does not open a second shift: the press goes to the open one and the person sees «Your shift is already on
since 08:00 (bot)». «The same person» means the page linked to the bot (`worktime_who`) or the same name.

A second shift that got into the log anyway (for example, started on the page before the page was linked to the bot)
is shown under «to check» as «a second start of the same person … — not counted» and is **not counted**: not in
«at work now», not in the hours, not in the month table for the accountant (on the «Days» sheet it stays with 0 hours
and that note). Nothing is deleted from the log; if you want the line closed, the manager adds a correction (`fix`).

## Corrections — only by the manager, always with a reason

    python3 scripts/worktime.py fix --who "Anna" --date 2026-11-26 --end 17:30 --why "forgot to tap End"

The original marks are never changed: the log `data/worktime.jsonl` only grows; a correction is a new line with who,
when and why. The dashboard and the month table show that the day was corrected.

## The month for the accountant

    python3 scripts/worktime.py month --month 2026-11      # → data/worktime_2026-11.xlsx

Sheet **Month**: person, days, hours, overtime, night, weekend/holiday, days without an end mark, corrected days.
Sheet **Days**: every shift with start, end, pause, hours, site and notes. Your accountant applies your own rules
(summed working time, rates, rest periods) — FLOKTRON gives the facts, it does not calculate pay.

## Setup

In `config/config.yaml`:

```yaml
worktime:
  enabled: true
  geo: true                    # one location point at «Start» (the phone asks); false = buttons only
  people:                      # Telegram chat id: name (write /id to the bot to see an id)
    "123456789": "Anna"
  sites:                       # optional: where work happens; the start point is compared with these
    - {name: "Site Park 12", lat: 56.9510, lon: 24.1130, radius_m: 250}
  remind_at: "20:00"
  day_hours: 8
  night: ["22:00", "06:00"]
  holidays: ["2026-11-18"]     # your public holidays (weekends are counted by themselves)
```

The bot must be running ([TELEGRAM](TELEGRAM.md)); the people above join the team automatically and never get the
client dialog.

**Invite link instead of chat ids.** Make one link per person — it works **once, for that one person, and only until
its date** (0.38):

```
python3 scripts/worktime.py invite --name "Anna"
→ https://t.me/<your bot>?start=wt-3f9c0a17b2d84e61   (works once, until 2026-12-04)
```

The person opens the link, taps Start and gets the three buttons; the managers get one message «Anna joined».
The first chat that opens a link owns it. If the link was forwarded and someone else opens it, they are refused and
the managers are told. One Telegram is one person too: an invite opened in a Telegram that already belongs to somebody
else of the team is refused — two people would share one sheet of hours — and stays unused for the right person. Who joined is kept in `data/worktime_people.json`, made links in `data/worktime_invites.json`,
used ones in `data/worktime_invites_used.json`. A phone lost or the wrong person in? Send `/remove <chat id>` to the
bot (managers only) or run `python3 scripts/worktime.py remove --who "Anna"` — the person is out at once, no restart.
An invite link lives **24 hours** (0.99.89; `--hours 1…24` makes it shorter, the old `--days` is not used). A link made
before the update with a longer term is cut to 24 hours from the update. Codes written by hand in `worktime.invites`
still work (`"wt-…": "Anna"` or `"wt-…": {name: "Anna", until: "2026-12-04"}`), also once per person — but only for
24 hours from the moment the bot first sees the code (kept in `data/worktime_invites_seen.json`); for a later person
write a new code or make a link. A code used before 0.38 belongs to whoever joined with it; people who already joined
stay in.
A person who does not want to share a location writes `/in` instead of tapping ▶ Start. Reminders are sent by the bot itself; `python3 scripts/worktime.py remind` does the same from a scheduler.

## Confirm place — one point on request

Sometimes the manager needs to know where a person is *now*: the «Start» came without a location, or a driver stands
in a field with a broken truck and cannot say where. With `worktime.place_check.enabled: true` the manager (or a
dispatcher the manager allows) sends `/mesto` (or `/place`) to the bot and taps a name. Only people **on shift** are
listed (after ▶ Start, before ⏹ End).

The person gets a message — who asks, that one point will be sent, who sees it and how long it is kept — and two
buttons: **📍 Send place** (Telegram sends one point at this moment) and **✖ Not now**. The manager gets the point
with a map link and the accuracy the phone reported (±N m; worse than 100 m is marked «approximate»); with `sites`
set also «on site ✓» or «off site, ~N m from …». No answer within `answer_min`, or «Not now» → «not confirmed».

What it does **not** do: no background tracking, no location without the tap, nothing outside the shift (call
instead), a live location and a forwarded one are refused, at most one request per person every `repeat_min`
minutes, no automatic consequence of «not confirmed» — a person decides. The point that answers a request is not a
second «Start». The person sees their own log with `/mesto`. The log `data/place_checks.jsonl` (next to
`worktime.jsonl`) is cleaned after `keep_days`.

```yaml
worktime:
  place_check:
    enabled: false        # off by default
    requesters: []        # chat ids allowed to ask besides the managers — each only about the people who report to them directly
    answer_min: 15        # no answer → «not confirmed»
    repeat_min: 30        # one request per person per 30 min
    keep_days: 60         # the log is cleaned after this
    off_shift_day: 3      # 0.99.39: outside the shift (only people who allowed it), per person in 24 h
    quiet_cmd: []         # 0.99.39: your own command that answers «quiet» for a person id (optional)
```

**On the page /m (0.81).** With the page on (`channels`, [CHANNELS](CHANNELS.md)) the same request works without
Telegram. The manager's page shows «📍 Confirm place»: a button for everyone on shift and a box «🔴 Urgent». The
worker's page shows the request with **📍 Send place** / **✖ Not now**; the browser gives one point at that moment
(the phone asks for permission the first time). A worker who has Telegram also gets the message in the bot and may
answer in either place. The signal to the phone is one fixed line without a name or a place; in the person's quiet
hours an ordinary request waits on the page without a signal, an urgent one signals anyway. A requester with
Telegram gets the answer there as well; a person listed in `requesters` by their `channels.people` id may ask from
the page. The desk shows the last requests — names, time, result, never coordinates — under «Work time»
(`scripts/place_page.py`). If the phone gives only an approximate place (Android: «Approximate» instead of
«Precise» for the site), the answer says ±N m and «approximate».

Precision is what the phone gives (often a few metres outdoors, worse indoors). No public EU rule was found that
sets a number of metres for this; the published guidance (Article 29 Working Party Opinion 2/2017, the Irish DPC note
on vehicle tracking 2020, CNIL 2023) asks for necessity, working time only, telling people in advance and a limited
keeping time. Your company decides its own rules (legal basis, notice to the team, keeping time) — FLOKTRON gives the
small default above. Like the start point, a place is a check, not proof: a phone can stay in a car.

**Outside the shift — only when the person allows it (0.99.39).** Sometimes the manager needs to reach a person who is
not at work: a forest road without an address, «where are you, I can't see you». Each person has their own switch
**🌙 Place requests outside my shift**, **off** by default. Only the person turns it on or off: `/mesto` in the bot
(a button under their own log) or the card «🌙 …» on their page /m. Turning it on shows what it means: only the
manager can ask, each time the person decides, no reason needed, quiet time is respected, at most `off_shift_day`
a day, kept `keep_days`, it is not an emergency service — in danger call 112. Every change of the switch is a line
in the log (who, when, where) — the company can show the choice was the person's own.

With the switch on, the manager's `/mesto` and the manager's page list the person with 🌙 next to the people on shift.
The request starts with «🌙 Outside working time. You may say no — no reason needed.» and has the same two buttons.
- only a **manager** asks outside the shift — a person in `requesters` asks only their own people, and only on shift;
- in the person's **quiet time** (quiet hours or «quiet» on their page, [TEAM_CHAT](TEAM_CHAT.md)) the request is not
  sent at all — «🔴 Urgent» too; the manager reads «quiet time now — not sent» and can write an 🔴 Urgent message in
  the team chat, which comes through as before. A person without a page has no quiet time known to FLOKTRON
  (a bot whose people keep quiet settings elsewhere names its own command in `quiet_cmd`: it gets the person's
  id and prints `quiet`; `python3` as the first word means the bot's own Python; a command that fails or
  takes more than 10 seconds counts as quiet — the request is not sent);
- at most `off_shift_day` (3) requests outside the shift per person in 24 hours, and the usual `repeat_min`;
- «✖ Not now» and no answer read the same to the manager: **«🌙 place not received»** (bot, page and desk); the
  person's own log shows what really happened;
- the point is not a «Start», work time is not counted; the record is marked 🌙 and kept `keep_days` like the others.

Why so: outside working hours the company has no work purpose of its own, so the basis is the person's choice. The
EDPB guidelines on consent (05/2020, points 21–22) say that an employee's consent is valid only where saying no has
no consequence at all — the switch is off by default, the person turns it off with one tap, and a «no» cannot be
told from silence. Your company decides its own rules and tells the team; FLOKTRON gives this small default.

**A point right after an answer (0.99.57).** A person outside the shift answers a place request and, within 2 minutes,
sends a location again — often a tap on the button that was there a moment ago. The bot no longer takes it as «Start»:
it asks «Start the shift at HH:MM with this point? ✅ / ✖». ✅ starts the shift with that point, ✖ starts nothing.

**People of a site (0.99.57).** On a site's card (phone) and in the desk block «📍 People on sites» the manager or a
requester sees the people of that site's crew (a requester — only those who report to them directly): who is on shift and since when, the last request and its answer,
outside the shift only who allowed it (and only for the manager). Check boxes, «Mark everyone who can be asked»,
«🔴 Urgent», «📍 Ask the marked»; with more than 5 people a search that finds a name in any alphabet. A request asked
from a site carries the site (`"sid"` in `place_checks.jsonl`), writes one line in the site journal (read by the manager and the one who asked), and the answers
show under «🧾 Place requests on this site». The same rules and limits as above.

In the manager's list of the last requests a line from another day shows its date — «05.12 15:02» (0.99.59).

## Personal data — keep it small

Working-time records are an employer's duty in many countries (in the EU see the Court of Justice judgment C-55/18,
2019; in Latvia the Labour Law requires a record of hours worked). FLOKTRON keeps only what that record needs:

| Kept | Not kept |
|---|---|
| name (from your config), chat id, start / pause / back / end times; for a mark that arrived late — how many minutes late and when it arrived | personal code, photos, face or fingerprint (biometrics) |
| one location point at «Start», only with `geo: true`; the site name and the distance | location during the day, routes, live tracking |
| manager corrections with the reason | anything from the phone besides the tapped button |
| «Confirm place» (only with `place_check.enabled`): who asked, when, the answer, one point with accuracy — cleaned after `keep_days` | any point the person did not send |
| 0.99.39: the person's own switch «place requests outside my shift» — on/off, when, bot or page; older changes cleaned after `keep_days`, the latest choice stays | a reason for «Not now» |

Before you switch `geo` on, tell the team in writing what is kept, why and for how long (your privacy notice or work
rules), and decide how long you keep `data/worktime.jsonl`. A forwarded location is refused; a location chosen by hand
on the map cannot be told from a real one by Telegram, so the point is a check, not proof.

## What it is — and what it is not

A quick, honest picture of the shift: who is at work, since when, the hours of the month. It is **not** an access
control system (turnstiles, cards) and not proof for a dispute: a button can be tapped from anywhere, the location is
one point. For most small teams that is exactly enough; where the law or a contract needs more, keep your access
system and use FLOKTRON for the daily picture.

Camera monitoring of workplaces is **not** part of FLOKTRON.


## «🗓 Week» on the page (worktime.week: true)

Each member sees their own week on /m/week the way the manager sees it: the day, the time and the hours, nothing else. The
reason of a correction is in the journal. The hours are as marked; the lunch by the contract is taken
off only in the count of the norm and in the month table («Lunch by the contract h», «Extra h», «Hours to pay»;
`lunch_min` after `lunch_after_h` hours without an own pause, a person may have
their own `lunch_min` in channels.people), and «➕ extra hours» a lead added for extra work (a line of its own, never
mixed into the worked hours).

| Step | Who |
|---|---|
| 📤 Submit the week | the member |
| ✅ Approve / ↩ Return (with a reason), ✏️ correct a day, ➕ extra hours | the direct lead (reports_to) or the manager — never for themselves |
| 💶 Paid (a week) | the accountant or the manager |

**Who sees the hours of a person.** The person, the one they report to directly (`reports_to`), the manager, and the
accountant for the pay. The same right covers the marks and the place requests. Working on the same site, being in the
same crew or standing higher up the chain gives no right. If the direct lead is switched off, the next one up takes over.

The approval closes the week: the member hands the week in once, and after the approval neither the member nor the
lead reopens it. Only the manager changes a closed week (✏️ correct a day, ➕ extra hours); the week stays approved,
now in the manager's name, and every change stays in the log. A closed week keeps what it was counted by: the lunch, the
norm and the contract time of its days are written down with it, so a schedule or a contract changed later is counted
only in the weeks still open. A question about a day is a private message — it does not reopen the week. The tile shows who approved it and when.

The manager's own week (nobody above them) is approved the moment it is handed in (1.1.0).

**The week moves by itself (1.1.0, `worktime.week_auto: true`, off by default).** A week not approved by Tuesday
00:00 after it — not handed in, handed in, or returned — is accepted: «✅ accepted — the deadline passed». A week with
no marks closes the same way and does not wait for pay. With it on, nobody changes a closed week in place, the manager
neither: the manager adds a «➕ Correction» (±15 minutes to 8 hours, with the reason) — a signed line in the next open
week, so it goes into the month that is still open and the closed, maybe paid week stays as it was.

Hours a day by the contract (overtime counts from them, five days a week) and the lunch by the contract are set in
«👥 Team» → questionnaire, next to «Work time»: 4–12 hours or «no norm — self-employed» (no overtime), lunch 30, 45,
60 minutes taken off or paid (not taken off). Empty — as for the company (`worktime.week_hours`, `worktime.lunch_min`).

«👷 Team week» (/m/week/team) is built for 150–200 people: a search that finds a name typed in Latin or Cyrillic
letters, a numbered tile for each person (closed; ▼ opens it), 💬 a private message and 📞 a call by the team chat's
rules, the days of the week folded. On top is the viewer's own tile «Me»: their own hours (if work time is kept)
and their own receipts of the week, even without hours — to view only.

FLOKTRON keeps no amounts of pay, rates or taxes:
«paid» is a tick a person sets, the pay itself is the accountant's work. The bot's /hours adds one line about the
week. Every step is a line in data/week.jsonl (append-only). Money a person paid for the company — receipts, and a
lost receipt with the bank's confirmation of the payment — goes through «🧾 Receipts» ([RECEIPTS.md](RECEIPTS.md)).

«📚 My year» (/m/week/year) — every week of the year stays: hours, what
is approved, what is paid. The marks and the week log are not cleaned by a timer.

On the dashboard of the office computer the manager has the block «🗓 Hour weeks»: every member's week with hours and
status, the counters (weeks to check, waiting for pay) and a link to the team's weeks. Weeks that wait for a check
also appear in «Needs your attention». Names, hours and statuses only — no amounts.

Under ▶ ⏸ ⏹ on the phone page the person sees their own state right now — at work since…, a pause since…, ended at…,
or a shift without an end — and the button of that state is lit; while work goes on the minutes count on the phone.

Off by default: `worktime.week: true` turns it on (with `worktime.enabled`).
