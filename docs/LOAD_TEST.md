# Load test — a company of 50 people (0.55.2)

`scripts/load_test.py` runs a fictional company (TEST · FICTIONAL) on **this** computer: 50 workers in 3 crews, three crew
leaders, a head of department and the manager — 55 phones. A temporary folder, a server on `127.0.0.1` in its own
process, no network, no real config; everything is deleted at the end.

```bash
python3 scripts/load_test.py                      # all six scenarios, about 4 minutes, a table
python3 scripts/load_test.py --only rush,forge    # some of them
python3 scripts/load_test.py --workers 80 --seconds 20 --json
```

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
itself. The real computer — run the script on it; the numbers are its own.
