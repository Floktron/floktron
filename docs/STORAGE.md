# Storage layout (draft v0.1)

Rule: **the working files live on the company's own computer, the cloud keeps copies; the database holds only links and records.**
One task = one ID. Every photo, comment and decision is tied to that ID.

```
~/FLOKTRON/  (or C:\FLOKTRON\)
├── base/                     # database (xlsx now, SQL later) + daily backup copy
│   ├── floktron_base.xlsx
│   └── backup/
├── letters/YYYY-MM-DD/       # outgoing messages (html)
├── replies/YYYY-MM-DD/       # incoming replies (eml / bot json)
├── reports/YYYY-MM/          # evening reports, weekly summaries
├── radar/                    # monitoring results, news, consultations
├── objects/
│   └── <OBJ-ID>_<short name>/
│       ├── plan/             # floors, rooms, task list, drawings (pdf/dwg links)
│       ├── photos/YYYY-MM/   # YYYY-MM-DD_<TASK-ID>_<HHMM>_<worker-ID>.jpg
│       ├── acts/             # signed acceptance acts, milestones
│       └── journal/          # daily site journal (exports)
├── logs/                     # run log + hash log (see below)
└── archive/                  # closed objects → moved to external disk / cold storage
```

## Where the FLOKTRON folder lives (0.99.33)
- **The program and `data/` stay on this computer's own disk:** `~/FLOKTRON` (Mac, Linux) or `C:\FLOKTRON` (Windows).
  A cloud app (iCloud Drive, Google Drive, OneDrive, Dropbox) uploads a table while FLOKTRON is still writing it, can
  leave a «name 2» copy, and on a Mac background runs cannot read iCloud Drive at all. The security checkup and the
  morning check («🩺 Systems», line «place») say so when the folder is inside one.
- **Each base is written whole:** a table is saved next to itself first and swapped in at once (`scripts/safe_xlsx.py`),
  so a sync app or an antivirus never picks up half a file. A table open in Excel at that moment → the run says so.
- **The chat and the objects** keep their SQLite bases in `~/.floktron/` — outside any synced folder by default.
- **The cloud gets copies, not the working files:** the weekly backup (`scripts/move.py backup`, [MOVE](MOVE.md)) packs
  `data/` and the bases of the chat and the objects into one password-protected archive; put that archive in the cloud
  and on an unplugged disk ([RANSOMWARE](RANSOMWARE.md)).

## Naming
- Task ID: `<OBJ-ID>-F<floor>-R<room>-<nnn>` e.g. `OBJ1-F2-R05-014`.
- Photos: date first, then task ID — sorts by time, searchable by task.
- Keep EXIF (date, GPS if allowed) — it is the evidence of when/where.

## Hash log (tamper evidence, no blockchain needed)
At every milestone (task closed, floor finished, act signed) FLOKTRON writes one line to `logs/hash_log.csv`:
`date-time · task/milestone ID · who confirmed · SHA-256 of the files and record`.
Each line also contains the hash of the previous line (a simple chain). Any later change to a photo or record breaks the chain and is visible.

## Retention
- Active objects: on the company computer, with the weekly copy in the cloud.
- Closed objects: 30 days after the final act → archive (external disk + one cloud copy).
- Personal data (names, phones of workers): only in `base/`, never in file names except worker-ID.
