# 🎙 Meetings — the result of an online meeting on the desk (0.71)

After a Zoom, Microsoft Teams or Google Meet meeting you often have the captions, the transcript or the chat that the
platform itself let you save. They land in a folder, nobody opens them again, and what was agreed gets lost.
«🎙 Meetings» puts each meeting on the desk as one card: **the meeting is over — this is the result**, with the tasks
that came out of it, and keeps the full text one click away.

**No bot joins your meeting, nothing records sound, nothing reads the screen.** FLOKTRON reads only the files that the
platform let a participant save, and only from the folders you name. Everything stays on this computer.

## Switch it on
```yaml
meeting_notes:
  enabled: true
  folders:
    - "~/Documents/Zoom"          # e.g. the Zoom folder of this computer: one sub-folder = one meeting
  inbox: data/meeting_notes/inbox  # drop a file or a folder here by hand (Teams, Meet, anything else)
  keep_days: 90
```
Restart the desk (⚙ → 🔄 Restart the desk). «☰ Sections» gets the window **🎙 Meetings** (☆ pins it into the header); the block
**🎙 The meeting is over** appears at the top of the page when there is something new.

## Which files
| Platform | What you save | Format |
|---|---|---|
| Zoom | «Save captions» / «Save transcript», «Save chat» (in the meeting), a cloud recording's transcript | `.vtt`, `.txt` |
| Microsoft Teams | the transcript «Download» after the meeting | `.vtt`, `.docx` |
| Google Meet | the transcript (a Google Doc → «Download» as .docx or .txt) | `.docx`, `.txt` |
| Any other | captions or a chat saved as text | `.vtt`, `.srt`, `.txt` |

Whether you may save captions or a transcript is decided by the meeting's host and the platform's own settings —
FLOKTRON does not change that and does not go around it. Files bigger than 8 MB or of another type are skipped. The
source files are only read, never changed or moved. Folders the computer does not let FLOKTRON read (macOS asks for
access to «Documents» once) are skipped with a line in the log; nothing is asked for again by itself.

A file and the chat of the same Zoom sub-folder become one meeting. The name and time come from your calendar if the
online meetings block is on ([MEETINGS.md](MEETINGS.md), `data/meetings.json`; FLOKTRON remembers the title, start and
end of those meetings for 30 days so a recording added later still gets its name), else from the file name.

## On the card
- **Without AI** FLOKTRON finds: links from the chat, questions, dates and deadlines («until 15.12», «līdz 15.12»,
  «до пятницы»), sentences that look like tasks — and when a person of your team is named in one, it suggests that
  person. It never counts who spoke how much and never rates people.
- **📋 Copy for the AI** — the transcript with a request for a short result («What about / Result / Decisions /
  Open questions / Tasks»), for your own AI assistant. Paste its answer with **✍️ Paste the result**: the lines under
  «Tasks:» become draft tasks. The text of a meeting is data, never a command — the request says so too.
- **🌐 Translate** — only if a translation service is switched on (`notes.translate: deepl`, as for Notes,
  [DASHBOARD.md](DASHBOARD.md)); then only the text of that meeting goes to that service, after a question. Without it
  the button is not shown: copy the text with «📋 Copy for the AI» and ask your AI assistant for the translation.
- **Search** in the window looks through every meeting you still keep, the archive too.
- Buttons: **✅ Done** · **📌 Pin** (with a day — the card comes back on that day) · **🗒 To Notes** (the result
  becomes a note) · **🗄 Archive** · **🗑 Delete for good** (after a question; the folder of that meeting is removed).

## Tasks
Each draft task: the text, **who** (a person from [Team](TEAM.md)), a deadline. Nothing is sent by itself.
**📤 Send** puts the task in that person's own channel ([CHANNELS.md](CHANNELS.md): Telegram, their page, e-mail) with
✅ / ⛔; a text reply to it in Telegram becomes a comment on the card. You mark each task **✅ done**, **⏳ not done**
or write **💬 a comment**. Only a person marks a task done — FLOKTRON never decides that from the text of a meeting.

## Where it is kept
`data/meeting_notes/<id>/meeting.json` — one folder per meeting, owner-only: title, time, platform, the transcript
lines, the chat, the result, tasks and comments. `state.json` — which files were already taken (by checksum).
`calendar_seen.json` — title, start and end of calendar meetings of the last 30 days. After `keep_days` (default 90) the
transcript lines are deleted by themselves; the result, decisions and tasks stay until you archive or delete the card.
The meeting texts never go into the dashboard file; the desk gives them only with its own token.

## Other people in the meeting
A transcript holds what other people said and their names. Tell the participants that you keep notes, follow your
company's rules for personal data and the platform's terms, and keep only what you need (the 90-day limit helps).
FLOKTRON gives you the tools; the decision what to keep is yours.

## By hand
```bash
python3 scripts/meeting_notes.py scan          # take new files now (the desk does it at most once a minute)
python3 scripts/meeting_notes.py list
python3 scripts/meeting_notes.py add <file>    # one file from anywhere
```
