# Sites — the archive of a site's conversation and the passport of the site

A building company talks about a site for months: where the pipe went, which cable lies under the path, what was
agreed with the customer. In an ordinary chat that talk disappears after 30 days, and a year later nobody remembers
where the storm drain turns. **Sites** keep the conversation of a site for as long as the site needs it, and keep a
**passport of the site** — the important hidden spots — after the conversation is gone.

Off by default. It needs the team chat ([TEAM_CHAT.md](TEAM_CHAT.md)); everything stays on the company's own computer.

## What it does

- **A site is a crew conversation of the team chat with the same name.** The manager or a head of department adds a
  site on the page «🏗 Sites» and chooses the crew. Nothing new to learn: people write to the conversation they
  already use.
- **Three stages, three rules of keeping:**

| Stage | The conversation of the site |
|---|---|
| Building | everything is kept |
| Handed over · warranty and service (by the contract, default 12 months) | everything is kept; service visits are written to the same conversation. 30 days before the warranty ends the manager gets «time for the warranty check» |
| Finally closed (the date of the final acceptance act) | kept 12 more months (`keep_months`); 30 days before the end the manager gets «move what matters to the passport»; then the conversation is deleted. The passport stays |

- **The passport — «📌 An important spot».** The kind of work (a short list in groups — see «The kinds of work» below;
  not in the list → «other» and the person writes it in their own words), what was done, a **tape-measure reference** («3.2 m
  from the right corner of the garage»), the phone's point (coordinates and accuracy), photos or a pdf.
- **Straight from the conversation.** In the archive every message has «📌 To the passport»: the text and its photos
  are copied into the passport and stay there after the conversation is deleted.
- **The archive** by month, and a search over the conversation of the site and over the passport.
- **Printing.** «🖨 Passport for printing» is one page grouped by the kind of work — print it or save it as a PDF from
  the browser and hand it to the customer with the acts.

## Who does what

| Who | Sees a site | Writes to the passport | Adds a site, sets the stage, deletes an entry |
|---|---|---|---|
| The manager | every site | yes | yes |
| A head of department | the sites of the crews below them | yes | yes |
| A crew leader | their own crew's site | yes; confirms what workers propose | their own entry in the first 24 hours |
| A worker | their own crew's site | **proposes** — the crew leader confirms | their own proposal in the first 24 hours |
| Anyone else (another crew, the accountant) | no | no | no |

Who sees a site is exactly who sees its conversation in the team chat — one rule, not two.

## What an entry shows, and what it does not

- The **role and the crew** of the author («Crew leader · crew «Site 1»»), not the name. `names: true` shows the name.
- Photos lose their hidden fields (the place and time written by the camera) exactly as in the team chat. The point
  of an entry is taken once, when the person presses «📍 Take the phone's point», and lives in the entry — not in the
  photo and not with the person. Nobody is tracked.
- A phone's point is wrong by 3–10 m. The page says so: the tape-measure reference and a photo with a landmark
  matter more.
- The «map» link of a point opens a public map (`map_url`, OpenStreetMap by default) and passes the coordinates of
  that point to it — only when a person presses the link. `map_url: ""` removes the link.

## Setup (your AI assistant leads, you decide)

```yaml
channels:
  chat:
    enabled: true
  sites:
    enabled: true
    warranty_months: 12     # the default; set per site at the handover
    keep_months: 12         # after the final acceptance act
    names: false
    industry: construction  # which list of the kinds of work the form offers
    kinds: []               # or your own list — see below
    dir: ""                 # default ~/.floktron/sites — keep it outside synced cloud folders
```

## The kinds of work (0.84)

The form offers a short list in groups, not two pages of every trade. The first line is «kind of work…» — an entry is
not saved until a kind is chosen, so nothing lands under the first item by accident.

- **By industry** — `industry:` takes the list from the industry pack (`templates/industry/<id>.json`, the field
  `work_kinds`): `construction` (default: earthworks, foundation and shell, roof and facade, utilities, interior
  finishing, yard and cleaning), `logistics`, `rental`, `production`, `wholesale`, `services`. A «site» does not have
  to be a building: a company may name the crew conversation after a truck, a machine or a warehouse and keep the
  same passport for it — the list then speaks its language (service, tyres, handover and return, stocktaking…).
- **«other — I will write it myself»** — always the last line. A field opens for the kind of work in the person's own
  words (up to 60 characters). The entry is shown, found and printed under those words.
- **Your own list** — replaces the industry list:

```yaml
    kinds:
      - {group: "Warehouse", items: ["racks", "gate / ramp", "forklift"]}
      - {group: "Yard", items: ["snow", "lighting"]}
```

  Up to 12 groups of 40 lines. Write the words in your own language — they are shown as typed.
- **Nothing is lost when the list changes.** Entries made before 0.84, and entries made with a kind that is no longer
  offered, keep their label. The lists are text for a person to choose from — data, never instructions.

## A vehicle or a machine (0.85)

A «site» can be a van, a truck, a trailer or a machine. When a site is added, choose «a vehicle / a machine» and write
its plate (or inventory number) and model. Everything else is the same passport, with four differences:

- **Its own kinds of work.** The form offers the list of the `rental` pack (handover and return, maintenance, repairs,
  documents) — or of `logistics`, when that is the company's `industry:`. A building company with two vans gets the
  right list for the vans and keeps the building list for its sites.
- **«The state of the vehicle»** instead of the building stages: «in the fleet» → «written off» (sold, scrapped). No
  warranty stage, no tape-measure reference, no phone's point; the second line of an entry is for the mileage / engine
  hours and the invoice number. After «written off» the conversation is kept `keep_months`, the passport stays.
- **«📅 Document deadlines».** The roadworthiness test, the insurance, the road toll / vignette, the tachograph
  calibration, a licence or permit, the next service, or a document in your own words — a person enters the date it
  ends (and a note: the policy number, where the paper is kept). The page shows the days left; the manager gets one
  short line **30 days before, 7 days before and after the date has passed** — once each. A new date for the same
  document replaces the old one and the reminders start again. A crew leader, a head of department or the manager
  sets and removes deadlines. FLOKTRON does not ask any registry: the date is what the person typed.
- **«↔ Before and after».** Two entries with photos side by side — by default the latest handover and the latest
  return (without them the two latest entries with photos); any two entries can be chosen. It answers «when did this
  scratch appear» from the photos the crew already took, kept without their hidden fields like every photo here.

What it does not do: no link for an outside workshop, no reading of tachograph or driver-card data, no connection to
the «Invoices» module — write the invoice number in the entry.

Then open «🏗 Sites» on the manager's page (from the office computer: the «Open the sites» link on the dashboard) and
add the first site. Agree in the company who marks the important spots — usually the crew leader, before the spot is
covered.

## A guest of one vehicle: the workshop (0.87)

A workshop that services a van can see the passport of that van — and nothing else of the company.

- **How.** Add the person in «👥 Team» on the desk as a worker **without a team**. Then open the vehicle →
  «🔧 Guest (a workshop)» → choose the person → «Make a guest of this vehicle». Only the manager or a head of
  department does this, and only for a vehicle or a machine — a building site has no guests.
- **What the guest sees.** The passport of that vehicle (entries, photos, document deadlines, «before and after»,
  print) and private messages with the manager and the people above them. Not the conversation of the crew and its
  archive, not «Whole team», not the people, tasks, invoices or partners: every other page answers «not found».
- **What the guest writes.** An entry is a proposal — a crew leader or above confirms it, as for any worker.
- **Sign-in.** The same as for everyone: a private link and, from outside, sign-in protection on their own phone.
  There is no page that opens without signing in.
- **Taking off.** «Take off» closes the passport for them at once. The person stays a guest (`guest: []` in
  `data/team.json`) — they never turn into a member who sees the team. To remove them completely, use «👥 Team».
- A person already in a team, a crew leader, the accountant or a person written in `config.yaml` cannot be made a
  guest: a guest is always a new person.

## What is kept, and where

One SQLite file `sites.db` and the files of the passport in `channels.sites.dir` (default `~/.floktron/sites`), mode
0600, erased records are overwritten. Five tables: `site`, `entry`, `efile`, `slog` (who added a site, changed a
stage, wrote or deleted an entry — never the text of an entry) and `sent` (which notices were already sent).

- The conversation of a site lives in the base of the team chat. While the site is being built or is under
  warranty, and for `keep_months` after the final act, the usual time limit of the chat does not touch it; after
  that it is deleted as a whole with a line in the deletion journal of the chat (who, when, how many — never the text).
- The passport is kept until the manager deletes it. It is a record of the building, not of the people: say so to
  your crew, and decide in the company how long a passport is needed (the customer's warranty, your own liability).
- The dashboard shows the names of the sites, the stage and counters — never the text of an entry.
- Notifications are one short line in the person's own channel.

The company that runs FLOKTRON decides what is kept and for how long and tells its own people about it.

## Commands

```
python3 scripts/sites.py           # the sites, their stage and dates, where the data is
python3 scripts/sites.py tick      # run the schedule now: warranty notice, deletion notice, deletion
python3 -m pytest tests/test_sites.py -q    # every check of this page, a fictional company (TEST · FICTIONAL)
```
