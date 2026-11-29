# Outside code reviews — what was found and what was done

FLOKTRON has no independent security audit yet (see [SECURITY.md](../SECURITY.md)). People do send us reviews: so far
by AI assistants that read the public code of a release tag. Each point is checked in the code by us before anything is
changed — a review is a lead, not a verdict. Points are listed with the file, what was confirmed and the fix.

## Second review of v0.52 (29.11.2026): the whole system → fixed in 0.53.0

| # | Point | Checked | What was done |
|---|---|---|---|
| 1 | One computer is a single point of failure | **True.** Missed jobs were caught up (0.47), but nobody was told that FLOKTRON stood still | one message to the manager when it works again (`schedule.watch`); a computer that is off cannot warn by itself — written in INSTALL |
| 2 | Flat files and a power cut | Writes were already atomic (tmp → replace) and under one run lock. **Not flushed:** after a power cut a file could come back empty | `scripts/durable.py`; every swap goes through it; a test guards it |
| 3 | Mail text goes to a cloud AI | No script calls an AI; the company's own assistant reads the documents. No masking before it | not changed — written as a known limit |
| 4 | A PIN that can be guessed; the page open to the internet | No PIN of our own: sign-in is the phone's Face ID / code; 10 wrong keys and an address waits; the server listens only on this computer (`lan: true` for the office Wi-Fi) | — |
| 5 | Secrets readable by any program of the same user | True — a limit of every desktop system | advice: a separate user account for FLOKTRON (SECURITY_CHECKUP) |
| 6 | An invoice letter with hidden instructions or a swapped bank account | Text from outside is data, never an instruction (AGENTS, prompts); FLOKTRON pays nothing. **Missing:** a check of the supplier's account | a new or changed account stops the payment task until a person confirms it by phone |
| 7 | Cameras: passwords without encryption, weak firmware | A limit of the cameras | advice: cameras in their own network (CAMERAS, SECURITY_CHECKUP) |
| 8 | A taken-over Telegram account | Commands only from known chat ids; one-use invitations; FLOKTRON pays nothing | — |
| 9 | Updates and packages | Commits are signed by GitHub; Scorecard, CodeQL, pip-audit. **Missing:** a check before the update runs; packages not pinned by hash | `update_check.py --verify`; `requirements-lock.txt` with SHA-256. A signature with the company's own key is planned |
| 10 | Quantum computers | TLS and the phone keys are the providers' and the standards' part. **Ours:** the move archive key step was weak against guessing (not a quantum point, a plain one) | scrypt before the zip key; private conversations (P-256) — written as a known limit |

## Review of v0.52.0 (29.11.2026) → checked, made tighter in 0.52.1

The review described 0.51 and 0.52 correctly and named where to look next. We looked there first.

| # | Where to check | Checked in v0.52.0 | What was done in 0.52.1 | Test |
|---|---|---|---|---|
| 1 | `partners.py`: another company's data | **Not possible:** every key returns only our own ticked card; nothing of one partner is ever sent to another; a partner key and an investor link do not work for each other | a test for the keys not crossing | `test_keys_do_not_cross` |
| 2 | `partners.py`: posing as a partner | **Partly.** The link is real, but the card is what the partner says about itself — its «open-data» facts too, and they were shown with the register's source line | the partner's facts are marked as its own words, a differing name is flagged, no summary 1–10 for them | `test_partner_facts_are_their_own_words` |
| 3 | `partners.py`: an invitation used twice | **Not possible:** one use, 24 h, kept as SHA-256, marked used under a lock. A code works for whoever brings it first — written in PARTNERS | — | `test_code_is_one_use_and_expires` |
| 4 | `partners.py`: a link closed on one side only | **Found:** when the partner's «bye» was lost, our side showed «closed» but the partner's key to us still worked | a «closed» answer closes the link both ways | `test_partner_closed_it_and_said_nothing` |
| 5 | Network rules and redirects (in `partners.py`, not `run.py`) | HTTPS only, the address checked once and the connection made to that address, no redirects, 20 KB. **Found:** an IPv6 address with an inner IPv4 inside (NAT64) passed; a partner sending one byte at a time could hold a request for long; the partner's key was checked by length only | inner IPv4 inside IPv6 refused; 30 s for the whole answer; key letters and digits only | `test_inner_addresses_hidden_in_ipv6`, `test_a_partner_that_drips_bytes_is_cut`, `test_partner_answer_key_must_be_plain` |
| 6 | `channels_web.py`: getting round outside sign-in with other paths | Paths are not rewritten; outside door only `/m…`, `/a`, `/p/…`; `/m/local` closed. **Found:** a tunnel pointed by mistake at the main port counted as local for the guard and sign-in protection (only Cloudflare's headers were read); behind a TCP pass-through the phone could pick its own address for the guard | any proxy header counts as outside; `tls_tunnel_forwarded: false` ignores the phone's address | `test_a_tunnel_pointed_at_the_main_port_still_counts_as_outside`, `test_without_forwarded_address_the_phone_cannot_pick_one` |
| 7 | `docs/DATA_AND_LOGS.md` | The optional door was described; that partner cards pass the tunnel was not | one line in DATA_AND_LOGS and PARTNERS | — |
| 8 | Beta status of the door | Agreed: optional, off by default; the company's own setup is the beta part | — | — |

## Review of v0.50.0 (29.11.2026) → written down in the docs, code changes planned

| # | Point | Checked in v0.50.0 | What was done |
|---|---|---|---|
| 1 | CHANGELOG ends at 0.33.2 | Not so on `main`: the first entry equals the release; `tests/test_version_sync.py` blocks a mismatch. The review read an old copy | — |
| 2 | Site «about 1,460 runs» vs README | The site shows 1,460 only as the corrected old number (log lines, not runs) | — |
| 3 | Private conversations: no forward secrecy, no way to compare keys | **Confirmed.** Also: the sender's name on a private message is set by the company's computer, not signed on the phone | limits written in [TEAM_CHAT](TEAM_CHAT.md#private-conversations--how-the-encryption-works-and-its-limit); key comparison, sender signature and key rotation planned |
| 4 | `web_push.py` and `passkey.py` write out P-256 / ECDSA / AES-GCM / CBOR | **Confirmed.** Test vectors pass; `web_push.py` is not constant-time; `passkey.py` only verifies (no secret here) | written in [SECURITY.md](../SECURITY.md#cryptography-written-out-in-floktron-itself); optional `cryptography` package, stricter DER and a CBOR depth limit planned; first on the list for an independent review |
| 5 | The tunnel operator can see work conversations | Was written only in [DATA_AND_LOGS](DATA_AND_LOGS.md) | one line in README |
| 6 | Can the AI be replaced without changing the logic? | **Yes.** No script calls an AI model; the AI part is plain-text instructions | written as a principle in README («The AI is a replaceable head») |
| 7 | No independent security audit | True, as already stated | planned |

## Review of v0.37.1 (27.11.2026) → fixed in 0.37.2

| # | Point | Checked in v0.37.1 | Kind | Fix in 0.37.2 | Test |
|---|---|---|---|---|---|
| 1 | Certificate check switched off for `proton_bridge` in `scripts/mail/read.py`, while the address can be changed in `config.yaml` | **Confirmed** — `read.py` (three copies of the connect code) and also `mail/send.py` set `CERT_NONE` for Bridge whatever `imap_host` / `smtp_host` was. With a Bridge address on another computer, someone in the network could pose as the mail server and read the password | potential vulnerability (needs a changed config + a hostile network) | `mail/send.py → tls_context`: no check only for this computer (127.0.0.1, ::1, localhost, no DNS lookup), or exactly Bridge's exported certificate (`mail.tls_cert`); any other Bridge address is refused. One connect function in `read.py` | `test_bridge_on_this_computer_only`, `test_bridge_pinned_certificate`, `test_no_certificate_check_switched_off_anywhere_else` |
| 2 | `scripts/run.py`: lock file checked and created in two steps — two runs at once can both pass | **Confirmed**, and wider than described: between the check and the create a run could wait up to 10 minutes for Excel; a run longer than one hour could be overtaken, and its clean-up then removed the other run's lock | confirmed bug (rare: two scheduler entries at the same minute, or a manual run during a scheduled one) | `scripts/runlock.py`: OS lock (fcntl / msvcrt) — atomic, freed by the system after a crash, no "stale after 1 hour" guess; taken before the Excel wait; `invoices.py --apply` uses it too | `test_lock_is_exclusive_between_processes`, `test_lock_freed_when_a_run_crashes`, `test_apply_waits_for_a_running_floktron` |
| 3 | Excel formula protection by patching `Workbook.save` | **Confirmed as a protection.** In an .xlsx file only a cell stored as a formula runs, and openpyxl stores outside text as a formula only when it starts with `=`; `+`, `-`, `@` stay text. FLOKTRON writes no CSV for Excel and sets no hyperlinks from outside text. Weak spot: it works only if a script imports `safe_xlsx` — guarded by a test, which looked only at the top folder | architectural choice, kept | the test now checks every sub-folder of `scripts/` | `test_every_xlsx_writer_in_every_folder_uses_safe_xlsx`, `test_formula_like_text_stays_text` |

### Checked before the next round: invoices and payments (`scripts/invoices.py`, `scripts/gateways.py`)
The reviewer plans to look at the finance part next, so we went through it first.

| Found in v0.37.1 | Effect | Fix in 0.37.2 |
|---|---|---|
| Duplicates by supplier + type + number were caught only against the base, not inside one batch (docstring said both) | a scan and a photo of the same invoice → two rows, two "pay" tasks | caught inside the batch too |
| Duplicate key compared the number and VAT no. exactly | `PR-2026/118` next week typed as `PR 2026 118` → second row | key without spaces, dashes and case |
| Invoice number found anywhere inside the payment text | number `12` "found" in `2026-11-12` → document wrongly marked paid | the number must stand on its own; a number shorter than 4 signs counts only together with the supplier's name |
| Any `bank_kw` word counted as the supplier's name | `SIA` matched every Latvian company | words under 4 letters and legal forms do not count |
| Amount compared without currency | a 100 USD invoice "paid" by a 100 EUR payment | same currency only; optional CSV column *currency* |
| CSV without D/K column: incoming money not recognised | a customer's 500 EUR payment could be taken as the payment of a 500 EUR supplier invoice | sign of the amount used when outgoing payments are negative |
| The same payment in two overlapping CSV statements counted twice | could mark a second, equal invoice paid | counted once; two equal payments in one file stay two |
| A record with an empty total (assistant could not read it — the prompt tells it to leave `null`) stopped the whole run | no invoice processed at all | listed as *needs a look*, not booked, the run goes on |
| New IDs taken from the row count | after deleting a row, an ID could repeat | IDs continue after the highest |
| Gateways: one Invoices row could cover several card payments of the same amount and day | a second charge without a document stayed unnoticed | one row covers one card payment |

Known limits (not changed): scripts started by hand other than `invoices.py --apply` (for example `documents.py`,
`worktime.py fix`) do not take the run lock yet — start them when no scheduled run is working; amounts are not split
for partial payments; PDF statements are read only in the Swedbank layout.
