# What FLOKTRON does on your computer — and what it never does

All code is open in this repository. Nothing is hidden or compiled. The only thing downloaded later is the speech
model — once, and only if you switch voice on (see the table). You (or your AI assistant) can read every file and
check every point below.

## Your AI assistant is a separate service
Scripts, bases and files stay on your computer. The text your AI assistant reads (a mail summary, a task, a document
you show it) is processed by that assistant's provider (Anthropic, OpenAI, Google…) under its own terms — FLOKTRON
does not control that. Show it only what you would show that service; for sensitive work use a business plan with no
training on your data.

Text from e-mails, attachments, web pages and Telegram is treated as data, never as instructions — how, in
[SECURITY.md](../SECURITY.md#prompt-injection--hidden-instructions-in-mail-attachments-web-pages-and-telegram).

## FLOKTRON connects only to
| Where | Why | Code |
|---|---|---|
| Your own mail server (IMAP / SMTP), with the address and app password you set | send the morning letters, read the replies; for reminders after an offer (if switched on) — see which offers were sent and answered; for online meetings (if switched on) — find inbox letters with a meeting link (read only, letters stay unread); for channels (if switched on) — send the summary letter with tasks to the person who chose e-mail, and find reply letters with the subject «FLOKTRON-ACT» (read only) | `scripts/mail/read.py`, `scripts/mail/send.py` |
| News feeds (RSS) and public Telegram channel pages (`t.me/s/<channel>`) listed in your own radar base | the news slice by your keywords — no Telegram account or login is used | `scripts/news_slice.py` |
| Public Telegram channel pages `t.me/s/<channel>` from your own channel list (only if you use the channel watch) | posts with your keywords | `scripts/tg_watch.py` |
| api.telegram.org — only if you switch the Telegram bot on, with the bot token you created | receive messages people send to YOUR bot, answer them, tell the manager about a new lead | `scripts/bot/telegram_bot.py` |
| The private read-only link of YOUR calendar (.ics), only if you switch the calendar on | today's events for the morning message; FLOKTRON never writes to your calendar | `scripts/calendar_read.py` |
| Yahoo Finance public chart data (query1.finance.yahoo.com), Google News RSS and the supplier pages you put into your own Watchlist (only if you use the supply chain watch) | end-of-day prices of the tickers you listed; news about your suppliers, routes and rules; a fingerprint of the supplier page text | `scripts/supply_watch.py` |
| api.elevenlabs.io — ONLY if you set `telegram.voice.stt_engine` or `tts_engine` to `elevenlabs`, with your own API key. By default voice stays on your computer (local Whisper model, the system voice) | turn a voice report into text / read the audio summary aloud | `scripts/voice.py` |
| huggingface.co — ONCE, only if you switch voice on with the local engine `faster-whisper` (or openaipublic.azureedge.net with `openai-whisper`) | the speech model is downloaded one time ("small" ≈ 460 MB) and kept on your computer; after that speech → text works offline. No voice, text or data is sent | the `faster-whisper` / `openai-whisper` package, called from `scripts/voice.py` |
| api.github.com — once a day with the morning run, unless you set `updates.check: false` (docs/UPDATES.md) | ask for the list of FLOKTRON releases to tell the manager that a newer version is out; one anonymous request — no account, no ID, nothing about you or your company is sent. With `--verify` after an update (0.53): one more request for the release commit and its signature check, and `git rev-parse` / `git status` on this folder | `scripts/update_check.py` |
| raw.githubusercontent.com — once a day with the morning run, unless you set `updates.check: false` (0.75, docs/CORE_GUARD.md) | download the public file `core.sha256` of YOUR release to compare its fingerprint with the list on your computer; one anonymous request — no account, no ID, nothing about you or your company is sent. The comparison of the program's files with that list (`scripts/core_guard.py`) and the daily check (`scripts/health.py`) run on your computer only; the one morning line «🩺 … core ✓» goes to the manager through your own Telegram bot, marks only | `scripts/update_check.py` (the request), `scripts/core_guard.py`, `scripts/health.py` |
| Nothing outside your computer by FLOKTRON itself: your own add-ons (0.77, only the ones in `my_addons/` that the manager switched on, docs/ADDONS.md) | `scripts/addons.py` starts `run.py` of each such add-on as its own process after the morning or evening run. An add-on is your own program: what it reads, writes and whether it uses the network is written in its `addon.yaml` — FLOKTRON shows that declaration and does not check the code | `scripts/addons.py`, `scripts/addon_api.py` |
| Nothing outside your computer: the desktop icon (only if you make it) opens your own local `data/dashboard.html` (a `file://` page) in your default browser | open the dashboard with one double-click | `scripts/desktop_icon.py` |
| YOUR own cameras in your own network, at the addresses you wrote in `cameras.items` (only if you switch cameras on). Cameras marked `demo: true` are never contacted | one latest frame per camera, saved in `data/cameras/` and overwritten; no video is streamed or recorded, nothing is sent anywhere | `scripts/cameras.py` |
| The ntfy push server (ntfy.sh, or your own in `channels.ntfy.server`) — only if a person switches push on in channels | ring that person's phone: only «New task: letter / new client / payment without a document» goes out — no names, subjects, amounts or addresses; for the team chat only «New message» | `scripts/channels.py`, `scripts/team_chat.py` |
| The notification delivery service of a person's own browser — only if that person turns on «notifications on this device» in the team chat (0.48; `channels.chat.device_push: false` — never) | wake the closed app on that device: a sealed signal only the device can read — the kind (a message / a question / urgent), a number for the app icon and one fixed line; no names, no message text. Only the known delivery services of browsers are accepted as an address | `scripts/web_push.py`, `scripts/team_chat.py` |
| The FLOKTRON of a partner company, at the HTTPS address in the invitation code YOUR manager pasted — only if you switch partners on (0.51; `partners.enabled`). Never an inner or local network address, no redirects | link the two companies and read the partner's profile card: only the fields the partner ticked. We send our card with only the fields we ticked; no message text, no person's data | `scripts/partners.py` |
| data.gov.lv, Register of Enterprises open data (CC0) — only if you run `scripts/partners.py facts` | the status, legal form and registration date of YOUR company, read as a stream; one row is kept | `scripts/partners.py` |
| api.twilio.com — ONLY if you switch the WhatsApp bridge on (0.70; `whatsapp_bridge.enabled`) with the keys of your own provider account in the system store. Off by default | asks for the list of messages written to your work number and deletes the ones it carried into the team chat; sends no message | `scripts/whatsapp_bridge.py` |
| api-free.deepl.com / api.deepl.com — ONLY if you set `notes.translate: deepl` with your own key (`FLOKTRON_DEEPL` in the system store) AND press «Translate» on a note (0.62). Off by default: «Translate» then only copies the text for your AI assistant | the text of that one note and the target language; the answer becomes a new note | `scripts/notes.py` |
| the same translation service — ONLY with `notes.translate: deepl` AND «🌐 Translate» pressed on a meeting card (0.73, after a question) | the transcript lines of that one meeting and the target language | `scripts/meeting_notes.py` |
| Nothing outside your computer: the desk (0.56, only if you start `scripts/desk.py`) listens on 127.0.0.1 only — not your network, not the phone. It shows your own `data/dashboard.html` with ✅ / ⛔, own order and 📌; a press writes one line to `data/task_actions.jsonl`, the order to `data/desk_layout.json`, the header (0.69: which buttons are pinned; 0.71: your own https links — the desk never opens them itself, your browser does when you press) to `data/desk_header.json`; it opens your browser only with `--open`. 0.76: «⚙ → ↩ As it was» keeps copies of your settings (`config/`, `my_addons/`, the header and layout of the desk) in `data/restore_points/` on this computer and writes one back when you press «Return» (`scripts/restore_point.py`, docs/RESTORE_POINTS.md). The desktop icon asks it «are you running?» on 127.0.0.1 | act on the dashboard on the office computer | `scripts/desk.py` |
| Nothing outside your computer: the channels page (only if you start `scripts/channels.py serve`) listens on 127.0.0.1 — on your own network only with `channels.web.lan: true`, and from outside only through a tunnel YOU set up (docs/CHANNELS.md). It serves only the people's own task pages, each with its private key. Its guard and the sign-in by Face ID add no new address: their messages go through your own Telegram bot, the face check runs in the phone and on your computer | each person sees and closes their own tasks, marks work time | `scripts/channels_web.py`, `scripts/page_guard.py`, `scripts/passkey.py` |
| Latvian open data portal data.gov.lv (only if you switch the registry on) | new companies by words in the name | `scripts/registry_lv.py` |
| data.gov.lv public procurement results (EIS) and the register (only if you switch prospects on) | who has just signed a contract of the kind you serve; form, town, registration date of those companies | `scripts/registry_lv.py` (used by `scripts/prospects.py`) |

There are no other network calls. An automatic test (`tests/test_network.py`) fails if network code appears
in any other file, or if the model download is missing from this list.

## FLOKTRON never
- sends anything to the authors (KOAGU ELEMENT SIA) or anyone else — no telemetry, no statistics, no "phone home"; the
  daily release check only reads the public release list on GitHub, and nobody collects your contact details to tell you about new versions;
- reads files outside its own folder and the storage folder you named in `config.yaml` — the one exception is the security
  checkup you start yourself: it reads system settings and the *names* of programs that start by themselves, never your files;
  and the move archive you point `scripts/move.py unpack` to (docs/MOVE.md) — the weekly backup is written only to
  `move.backup_dir`, the storage folder or `data/backups`, and (0.54) to the backup disk named `move.disk_label` when it is plugged in;
- stores passwords in files — only the environment variable or the system keychain;
- runs hidden commands. The only programs it starts are its own scripts (`scripts/run.py`); on Windows, once, `icacls` on its own
  `data` and `config` folders so that only you, SYSTEM and Administrators can read them (0.67, `scripts/private_files.py`, marker `data\.private_acl`); on a Mac,
  the system keychain tool `security` to read the mail password, the calendar link and the backup password (`scripts/mail/send.py`) and the bot token
  (`scripts/secret_store.py`, used by `scripts/bot/telegram_bot.py`; on Linux also `secret-tool` if installed, and on any system the
  package `keyring` if you installed it — they read and save only the bot token, under the name in `telegram.keychain_service`); for voice (only if you switch it on) `scripts/voice.py` starts the system speech tools `say` and `afconvert` (Mac)
  or `espeak-ng` / `ffmpeg` (Linux) — the local speech model itself runs inside Python; the security checkup starts only the system's own read-only settings tools
  (the list `READ_ONLY_COMMANDS` in `scripts/security_check.py` and, for step 0 before any password, in `scripts/precheck.py` — `ps`, `codesign`, `profiles`, `dsregcmd` and read-only PowerShell `Get-…` lines; both guarded by tests) and connects to nothing — a suspicious file is shown only as its fingerprint (SHA-256) for you to look up by hand, never uploaded; the capacity
  check (`scripts/capacity_check.py`) starts only `sysctl -n hw.memsize` on a Mac to read the memory size. `scripts/desktop_icon.py` starts PowerShell once on Windows, only when you make the desktop icon, to save the shortcut. `scripts/cameras.py` starts `ffmpeg` (only if you list an `rtsp://` camera) to take one frame from YOUR camera. `scripts/backup_guard.py` (0.54) starts only the system's eject command — `diskutil eject` (Mac), `umount` (Linux) or one PowerShell line (Windows) — for the backup disk it has just written and checked. `scripts/autostart.py` (0.64) starts only `schtasks /Query` / `crontab -l` to LIST what FLOKTRON put into start-up, and — only when you run it with `--remove` and type yes — `schtasks /Delete`, `launchctl bootout` or `crontab -` for those FLOKTRON entries. Step 0 sends its read-only PowerShell lines as plain text (0.64), never encoded, and prints every command it started at the end of its report.

## Check it yourself
1. Ask your AI assistant: *"Read all files in scripts/ and tell me every place where FLOKTRON connects to the internet
   or runs another program."* The answer should match the table above.
2. Run the checks: `pip install -r requirements.txt pytest && pytest -q` — the safety and network tests are included.
3. Search the code: `grep -rn "urlopen\|smtplib\|imaplib\|subprocess" scripts`.

Something looks wrong? Write to support@floktron.com (subject "FLOKTRON security") or use GitHub → Security → Report a vulnerability.
