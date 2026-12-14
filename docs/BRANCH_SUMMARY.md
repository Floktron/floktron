# Branch summary — what waits in another installation, on your own desk

A company can run FLOKTRON in more than one place: the crew on a rented server, the office desk on the manager's
computer. The desk does not see what waits on the server. `scripts/branch_summary.py` gives the desk the numbers,
and nothing else.

## What the desk gets

`GET /m/api/summary` with the header `Authorization: Bearer <key>`:

```json
{"v": 1, "ts": "2026-12-08 09:00",
 "week": {"sub": 1, "exp": 2, "pay": 0, "reimb": 1},
 "lost": 1,
 "alerts": [{"k": "claim", "id": "3f9c0a1b2c3d4e5f", "d": 2}, {"k": "old", "id": "a1b2c3d4e5f60718", "d": 9}],
 "more": 0}
```

* `week` — `sub` weeks to check, `pay` approved weeks waiting for pay, `exp` receipts waiting for a confirmation or
  an answer, `reimb` confirmed receipts waiting for the refund (the manager's view).
* `lost` — «Receipt lost» lines not decided yet (since 1.1.0 no new ones are handed in; the old ones are still counted).
* `alerts` — only what the manager should look at: `claim` — a member says a refund has not come;
  `old` — a receipt with no decision for `branch_summary.old_days` days (default 7). Each has an id and its age in
  days. The oldest first, at most `max_alerts`; `more` counts the rest.

Never a name, hours, an amount, a file or any text a person typed. The id is 16 hex signs made from the key and the
receipt's number: it tells the desk «the same one as before» and nothing else. The desk opens the place itself
(`/m/receipts`), on the server, where the usual sign-in applies.

Since 1.0.9.

## The key

* Its own key, read only, for this door alone: `FLOKTRON_SUMMARY_KEY` in the environment of the page service, or in
  the system store (`python3 scripts/secret_store.py set FLOKTRON_SUMMARY_KEY`). Never in config.yaml.
* No key set — there is no such page (404). A wrong key — 404 too, and from outside it counts as a wrong key for the
  page guard (too many from one address → that address waits).
* `python3 scripts/branch_summary.py new-key /etc/floktron/summary.env` writes a new key into an environment file
  (mode 600) and shows it once; restart the page service and put the key on the desk.

## Direction

The desk asks, every few minutes. The installation never connects to the desk, so nothing on the desk's computer
has to be open to the network.
