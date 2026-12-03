# Load test — a company of 50 to 250 people (0.55.2, 0.69.2)

`scripts/load_test.py` runs a fictional company (TEST · FICTIONAL) on **this** computer: 50 workers in 3 crews, three crew
leaders, a head of department and the manager — 55 phones. A temporary folder, a server on `127.0.0.1` in its own
process, no network, no real config; everything is deleted at the end.

```bash
python3 scripts/load_test.py                      # all six scenarios, about 4 minutes, a table
python3 scripts/load_test.py --only rush,forge    # some of them
python3 scripts/load_test.py --workers 80 --seconds 20 --json
python3 scripts/load_test.py --only day --steps 50,100,150,250 --seconds 60   # 0.69.2: growing companies, one after another
python3 scripts/load_test.py --only bot --workers 250                          # 0.69.2: the Telegram bot (Telegram simulated)
```

From 0.69.2 a company gets a crew leader per ~20 workers (250 → 13 crews), and the phones run in several processes of
their own (`--procs`, up to 4 by default) so that they do not slow each other down; the report shows the server's CPU
(100 % = one core) and memory.

Exit code 0 — every scenario passed (nothing refused, the slowest 95th percentile under 2 s).

## Scenarios

| Scenario | What the phones do |
|---|---|
| `office` | everyone with the team chat open (it asks for news every 4 s), the counter every 30 s, the page every 90 s, one message a minute |
| `rush` | as `office`, and at one moment every worker taps «Start» in the same second (08:00) |
| `phones` | as `rush`, from outside (through the tunnel — the guard with its defaults), each phone its own address |
| `wifi` | as `rush`, from outside, the whole crew on one site Wi-Fi — one address |
| `year` | as `office` with a year of presses in the journal (180 000 lines, ~25 MB) |
| `forge` | a worker «presses» the manager's decision on a lead (`prospect:P-0001`) from their own page |
| `day` (0.69.2) | a working day at once: everyone with the chat open, «Start» in one second, 10 tasks each in the feed and ✅ on two, «Pause» / «End», crew leaders writing three times more, from outside with the guard on — one Wi-Fi per crew |
| `bot` (0.69.2) | the Telegram bot: every worker taps «Start» under the chat and ✅ on a task in the same minute, 150 ms to Telegram (simulated) |

## Results

A cloud machine, Linux, 4 cores, 30 s per scenario, 30.11.2026. Other computers give other milliseconds; the before /
after difference is what matters.

| Scenario | 0.55.1 | 0.55.2 |
|---|---|---|
| `office` | p95 30 ms, nothing refused | p95 17–48 ms, nothing refused |
| `rush` — 50 × «Start» in one second | **14 of 50 connections reset** (the server kept 5 waiting) | 50 of 50, max 82 ms |
| `phones` — chat open, through the tunnel | **21 % of chat requests refused** (one limit of 900 a minute for everyone) | nothing refused |
| `wifi` — one site Wi-Fi | **89 % refused, all 50 «Start» refused** (240 a minute per address) | nothing refused, max 98 ms |
| `year` — 180 000 presses in the journal | chat p95 **12 s**, sending a message p95 **27 s** | chat p95 23 ms |
| `forge` | **accepted** — the leads sheet took the worker's «No» as the manager's | refused (403) |

The same test on a real company computer — Mac, Apple M5, 10 cores, 16 GB, macOS 27.2, Python 3.9, 30 s per scenario,
30.11.2026 (the 0.55.1 run uses the same `load_test.py`):

| Scenario | 0.55.1 | 0.55.2 |
|---|---|---|
| `office` | p95 46 ms, nothing refused | p95 43 ms, nothing refused |
| `rush` | **32 of 50 «Start» refused** | 50 of 50, max 48 ms |
| `phones` | **26 of 50 «Start» refused** | nothing refused, p95 51 ms |
| `wifi` | **285 of 411 chat requests and all 50 «Start» refused** | nothing refused, p95 51 ms |
| `year` | chat p95 **9.3 s**, page p50 2.6 s | chat p95 31 ms |
| `forge` | **accepted** (200) | refused (403) |

## What changed in 0.55.2

| Before | Now | Setting |
|---|---|---|
| A press from the page counted for any key | only a task in the person's own feed; the leads / gateways / mail sheets take only the manager's Telegram or a person who gets these tasks | — |
| Guard limits per address | per person for a request with a valid page key; per address only for requests without one | `channels.web.guard.per_person_min` 240 |
| One total for everyone | at least 40 a minute × the number of people | `all_per_person` 40 (and `all_min` 900) |
| All slots busy → «busy» at once | waits up to 3 s for a free slot | `wait_s` 3 |
| «A stream of requests — close the page?» | says how many came with your own people's valid links | — |
| The journal of presses and the feed read in full on every refresh | read once, then only the new lines | — |
| 5 connections waiting to be accepted | 128 | — |
| A connection that sends nothing held a thread for ever | closed after 30 s | — |
| Urgent messages and questions limited per sender only | also per receiver a day | `channels.chat.urgent.to_day` 15, `questions.to_day` 40 |
| No limit per conversation | 60 messages a minute in one conversation | `channels.chat.conv_per_min` |
| Telegram line to the manager for each urgent message | once a minute at most, the next one says how many were held back | — |
| No limit on files | 300 MB a person a day; nothing taken when the disk would keep less than 5 GB | `channels.chat.day_mb`, `min_free_gb` |
| A voice note transcribed inside the bot's only loop | its own queue (`--loop`) — buttons and «Start» are answered meanwhile | — |

## 250 people — a medium-sized company (0.69.2)

By the EU definition (Recommendation 2003/361/EC) a small company has fewer than 50 employees, a medium-sized one fewer
than 250. A cloud machine, Linux, 4 cores (the server uses one), 01.12.2026, fictional data, the same `load_test.py`
on 0.69.1 and on 0.69.2:

| Scenario, 250 workers + 14 managers | 0.69.1 | 0.69.2 |
|---|---|---|
| `office`, 40 s — chat poll p50 / p95 | **10.5 s / 15.8 s**, 63 of 148 messages not sent (30 s time-out) | 8 / 31 ms, nothing refused |
| `wifi`, 40 s — one site Wi-Fi | **1 908 of 3 314 requests refused**, 148 of 250 «Start» refused | nothing refused, «Start» p95 1.6 s |
| `day`, 40–60 s — the working day | **2 232 of 3 633 refused**, server at 100 % | nothing refused, slowest p95 1.7 s, server 52 % on average |
| `day` with 100 workers, 40–60 s | 7 refused, chat poll p95 2.6 s | nothing refused, chat poll p95 15 ms |
| `bot` — 500 presses in one minute | the last answer after 113 s | written in 0.5 s, the last answer after 28 s |

The `day` scenario for growing companies (0.69.2, 60 s each):

| Workers | Refused | Chat poll p50 / p95 | «Start» in one second, p95 | Page /m p95 | Server CPU avg / busiest second | Memory |
|---|---|---|---|---|---|---|
| 50 | 0 | 5 / 11 ms | 98 ms | 21 ms | 7 % / 20 % | 30 MB |
| 100 | 0 | 5 / 15 ms | 230 ms | 42 ms | 14 % / 44 % | 36 MB |
| 150 | 0 | 6 / 28 ms | 1.1 s | 63 ms | 24 % / 69 % | 42 MB |
| 250 | 0 | 14 / 917 ms | 1.7 s | 1.2 s | 52 % / 100 % | 59 MB |

At 250 the busiest seconds are the first ones, when every phone opens the page and taps «Start» at once; afterwards the
server is at about half of one core. Everyone with the chat open at the same time is the hardest case — the page asks
for news only while it is on the screen. The rest of the 250 scenarios on 0.69.2: `office`, `rush`, `phones`, `wifi`,
`year`, `forge` — all passed (slowest p95 1.6 s, the «Start» burst).

What it changed is in [CHANGELOG 0.69.2](../CHANGELOG.md). On a real company computer the numbers are its own — run
`python3 scripts/load_test.py --only day --steps 50,100,150,250` there.

## Through a real tunnel

A test tunnel of your own to a fixed port — never your real installation. The phones then come from this computer's
one address, like a crew on one site Wi-Fi, and the tunnel adds its own headers:

```bash
cloudflared tunnel --url http://127.0.0.1:8799        # prints a temporary https://….trycloudflare.com address
python3 scripts/load_test.py --port 8799 --url https://<that address> --seconds 30
```

Close the tunnel when it is done (Ctrl-C).

Measured 30.11.2026 on the MacBook Air M5, 0.55.2, a Cloudflare quick tunnel (cloudflared 2026.11.2, signed by
Cloudflare Inc.), 50 workers + 5 managers, fictional data:

| Run | Chat poll p50 / p95 | Page /m p50 / p95 | Send p95 | «Start», 50 in one second | Refused |
|---|---|---|---|---|---|
| 30 s | 321 / 689 ms | 1046 / 2668 ms | 582 ms | 50 of 50 · p95 536 ms | 0 of 590 |
| 60 s | 427 / 994 ms | 2945 / 4948 ms | 704 ms | 50 of 50 · p95 751 ms | 0 of 1070 |

The guard refused nobody. The tunnel adds the round trip (~0.3–0.7 s per action); the full /m page is the slow part
through it (locally under 15 ms) — page size and round trips, not refusals. A smaller first page is the next thing to
look at if phone page load matters.

If you check the download: the SHA-256 in Cloudflare's release notes is the one of the `cloudflared` file inside the
archive, not of the `.tgz` — compare after unpacking, or check `codesign -dv` (Authority: Cloudflare Inc.).

## Not covered here

A real phone network (the tunnel test above ran from one computer), the sign-in with Face ID (the test treats everyone as signed in), Telegram
itself (the `bot` scenario simulates it with 150 ms per call), the desk (one person on this computer). The real computer — run the script on it; the numbers are its own.

## Pictures sent to the bot at the same minute (0.92)

A test stand, fictional people, Telegram replaced by a stand-in (0.15 s for a call, 0.25 s for a photo, 1.2 s for a
picture sent as a file). Everyone sends three photos, one file and two notes at the same minute. Your numbers depend on
the connection.

| People | Last answer before | Last answer in 0.92 | The bot is busy before | in 0.92 |
|---|---|---|---|---|
| 5 | 18 s | 6 s | 18 s | 1.5 s |
| 10 | 37 s | 11 s | 37 s | 3 s |
| 20 | 74 s | 23 s | 74 s | 6 s |
| 30 | 110 s | 34 s | 110 s | 9 s |

Before, the bot fetched every picture itself and everybody waited in one line. Now three background workers fetch the
pictures; notes, «Start» / «End» and buttons are answered at once. No picture lost, no number of the journal given
twice, no EXIF left in a kept picture.
