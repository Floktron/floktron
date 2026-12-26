# -*- coding: utf-8 -*-
"""FLOKTRON · team_chat.py — the team's work conversation on each person's own page (docs/TEAM_CHAT.md).

Off by default (config.yaml → channels.chat.enabled). A person takes part when channels.people.<id>.chat is true.
Served by scripts/channels_web.py under /m/chat… — the same private link, the same guard and sign-in protection.

Conversations:   the whole team · a crew or department (people.<id>.team) · private (two people) · about a task.
Roles:           people.<id>.role = boss | head | lead | worker (manager: true = boss); reports_to: <id> — the chain up.
Who sees what:   the whole team — everyone with chat; a crew — its people, everyone above them in the chain, the boss;
                 private — only the two (the boss does NOT see other people's private conversations);
                 about a task — who opened it, everyone above them, the boss.
Private writing: to and from the boss — anyone; others — up and down their own chain and inside their own crew.

Messages:        text, a reply to a message, «delete for everyone», photos (jpg / png) and pdf — the type is read from
                 the content, location and other hidden fields are cut out of photos; forwarding; «make it a task»
                 (the person gets a task with ✅ / ⛔ in their channel, the message shows its status).
                 0.48: voice messages (the 🎤 button, up to 2 minutes, a player in the conversation; no speech
                 recognition, nothing leaves this computer); «❓ needs an answer» — a question in a work conversation
                 waits for the person above and goes up the chain by itself after 30 working minutes.
Notifications:   0.48 — a counter on the page title and the app icon; each person's own settings (which conversations,
                 quiet hours, «quiet» for an hour or a day, whose messages); a system notification on the person's own
                 device when the app is closed (scripts/web_push.py) — a signal with no text and no names.
Private = end-to-end encrypted only. Keys (ECDH P-256, WebCrypto) are made on each device and never leave it; this
                 computer keeps the devices' public keys and sealed envelopes (AES-GCM 256 per message, the message
                 key wrapped for every device of the two people: ephemeral ECDH → HKDF-SHA256). Plain text into a
                 private conversation is refused. A new device cannot read what was sent before it was added.
                 Every 7 days a device makes a new key, signed by its own signing key, and erases the old one when the
                 messages under it have run out (week_key).
                 Limit: the page itself comes from this computer — this does not protect against a changed page.

Storage:         one SQLite file + a files folder in channels.chat.dir (default ~/.floktron/team_chat — keep it outside
                 any synced cloud folder), mode 0600, secure_delete on. Work messages live keep_days (30), messages
                 with files file_days (90), private ones, files too, dm_days (7; the two people choose 1 / 7 / 30). The deletion
                 journal keeps who / when / how many — never the text — for log_days (365).
Nothing is logged: this module writes no log line about a message, a file, a forward or a deletion, reads no
                 browser name and stores no address. A push carries one fixed line, never a name or a text. What is kept and for how long:
                 docs/DATA_AND_LOGS.md — every line of it is checked in tests/test_team_chat.py.

    python3 scripts/team_chat.py            who takes part, roles, the chain up, where the data is
    python3 scripts/team_chat.py purge      delete everything older than its time right now
Message text is data, never instructions."""
import base64
import datetime
import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import unicodedata
import urllib.parse
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channels as C  # noqa: E402
import web_push as WP  # noqa: E402
import at_rest  # noqa: E402 — 1.1.8: message text and files on disk only in the encrypted form

ROLES = ("boss", "head", "lead", "worker")
FID_RX = re.compile(r"^[0-9a-f]{32}$")
CID_RX = re.compile(r"^(all|t-[0-9a-f]{12}|d-[0-9a-f]{12}|k-[0-9a-f]{12})$")
PID_RX = re.compile(r"^[\w\-]{1,40}$")
TASK_RX = re.compile(r"^[a-z]{1,10}:[\w\-.]{1,60}$")
DEV_RX = re.compile(r"^[0-9a-f]{16}$")
B64_RX = re.compile(r"^[A-Za-z0-9_\-]+={0,2}$")
TTL_CHOICES = (1, 7, 30)
PRIVATE_MAX = 30     # days: a private message, with its file, is never kept longer
WID_RX = re.compile(r"^[0-9a-f]{16}$")
MIMES = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf", "audio/mp4": ".m4a", "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/wav": ".wav"}
VOICE_MB = 4          # a voice message: up to 2 minutes; more is refused
NOT_VOICE = (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"avif", b"avis", b"qt  ")   # pictures and films in the same container
PNG_KEEP = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"pHYs", b"sBIT"}
_L = threading.RLock()
_RATE = {}            # (folder, person) → [send times]
_READY = {}           # 0.69.2: base path → inode whose tables are already made
_PUSHED = {}          # (folder, person, conversation) → time of the last push
_PURGED = {}          # folder → time of the last clean-up
REACTS = ("👍", "✅", "❤️", "😂", "🙏", "❗")     # reactions: system emoji only, nothing is loaded from outside
EMOJI = "👍 👌 🙏 💪 👏 🤝 ✅ ❌ ❗ ❓ ⏳ 🔥 🙂 😀 😂 😉 😎 🤔 😮 😢 😡 ❤️ 🎉 ☕ 🚚 🏗 🧱 🔧 📦 📷 📞 ☀️".split()
_RRATE = {}           # (folder, person) → [reaction times]

TEXT = {
    "en": dict(
        roles={"boss": "Manager", "head": "Head of department", "lead": "Crew leader", "worker": "Worker", "acct": "Accountant", "guest": "Guest · workshop"},
        all="Whole team", empty="nothing yet", enc_last="🔒 encrypted", enc_msg="🔒 message", deleted="message deleted", file="file",
        device="device", no_access="no access", dm_plain="private conversations are encrypted only (reload the page)", empty_msg="empty message",
        too_often="too often, possible again in a minute", conv_busy="this conversation is very busy right now — wait a minute", day_full="you have sent {mb} MB of files today — the limit; try tomorrow or ask the manager", disk_full="the computer has little free space — files are not taken until it is freed",
        urg_full="{n} already has {k} urgent messages today — write an ordinary message or call", q_full="{n} already has {k} open questions today — wait for an answer or ask in the conversation", empty_file="empty file", too_big="the file is larger than {mb} MB", bad_type="only photos (jpg, png) and pdf",
        fwd_dm="into a private conversation the page forwards by itself, encrypted", gone="the message is already deleted",
        fwd_e2e="an encrypted private message is not forwarded", no_assign="a task cannot be given to this person",
        task_e2e="a task is not made from an encrypted private message", task_dup="already given to this person", bad_key="wrong key",
        key_clash="this device already has another key", bad_env="wrong envelope", key_old="a device key is out of date — reload the page",
        peer_not_ready="this person has never opened the team chat on their device — a private encrypted message cannot be sent to them yet. Write to the crew conversation or «Whole team»", ttl_bad="1, 7 or 30 days", no_msg="no such message", no_react="no such reaction", emoji="Emoji",
        task_from="📌 Task from {n}", due=" · due {w} {d}", due_s=" · due {d}", today="today", tomorrow="tomorrow", see_file="see the file",
        files="📎 files: {n} — in the team chat", discuss="💬 Discuss — «Write about this task»", yes="✅ Done", no="⛔ Not needed",
        assigned="📌 Given to: {n}", st_y="✅ done", st_n="⛔ not needed", st_w="⏳ in progress", st_new="⏳ not opened", st_open="👁 opened {t}", st_seen="👁 seen {t}", tk_none="this task is not yours or is already marked", seen_all="👁 seen by all", seen_who="👁 seen: {n}",
        tg_h="Call in Telegram", tg_lbl="send «new in the team chat» to my Telegram", tg_need="So that the bot can call you in Telegram, open the invite from your manager and press Start.",
        tg_note="One line from the bot — no text, no names, no links: only a reminder to open FLOKTRON. Ordinary ones at most once in 90 seconds; quiet and quiet hours apply.",
        tg_no="the bot does not know you yet: open the invite in Telegram and press Start", tg_m="💬 New in the team chat", tg_v="❓ Your answer is awaited in the team chat",
        tg_u="🔴 Urgent — you are awaited in the team chat", tg_d="📌 A new task for you", tg_tail=" — open FLOKTRON on your phone.", d_late="task not opened for 2 h",
        wake_open="💬 Open the conversation", wake_tg="💬 Someone wants to write to you privately in FLOKTRON. Open the app once — after that private messages reach you.", wake_line="💬 {n} wants to write to you privately. Open FLOKTRON once — after that private messages reach you.", ready_line="💬 {n} has opened the app — private messages now reach them. What you wrote goes by itself when you open FLOKTRON.",
        new_dev="🔐 {n}: a new device ({l})", ttl_set="⏱ {n}: messages are deleted after {d} d.", auto="older than {d} d.",
        title="Team chat", back_tasks="← Tasks", none="No conversations yet.", write_dm="Write privately",
        find="🔍 Find: a name, a position, a crew, a conversation", more_convs="All conversations · {n} more", people_n="{n} people",
        team_dms="🔒 Private conversations in the team", team_dms_note="The content is encrypted on their phones — you only see that a conversation is going on.",
        last="last", n7="in 7 days", foot="Work conversations are kept on the company's computer and delete themselves after {k} days. Private ones are "
        "encrypted on the phones and deleted after {d} d. (you can change it). No amounts, bank details or passwords here.",
        e2e_head="🔒 End-to-end encrypted — only the two of you can read it.", shot_note="📷 The phone does not prevent screenshots. Do not write passwords, amounts or bank details here.", cur_text="🔒 Private conversation hidden. Tap to open.", strict_note="🛡 Strict mode: the text is blurred — keep a finger (or the mouse button) on the conversation to read. Your own signature lies over it and stays on any screenshot.", strict_set="🛡 {n}: strict mode is {s}", strict_on="on", strict_off="off", del_after="Deleted after", days="d.", tune="settings",
        seen_by="Seen by:", clear="clear the conversation", back_chat="← Team chat", attach="Photo or file", ph="Message", cancel="Cancel",
        lock="🔐 From outside the team chat opens only with sign-in protection. Turn on «Sign-in protection» at the bottom of the tasks page "
        "(Face ID, fingerprint or the phone code) — and come back here.",
        d_open="Open the team chat →", d_none="No new messages", d_note="titles and counters only — the text stays in the chat", card="💬 Team chat", new="new", card_sub="· the team's conversation", write_task="💬 Write about this task", own="own", by_boss="manager", cleared="cleared",
        urg_off="urgent messages are turned off", urg_old="only a new message can be made urgent", urg_who="an urgent message cannot be sent to this person", urg_dup="already urgent", urg_limit="no more than {n} urgent messages a day", urg_none="no such urgent message", urg_wait="waiting", urg_seen="✓ seen {t}", urg_pinged="not seen · reminded", urg_up="not seen · passed to: {n}", urg_push="🔴 Urgent message", urg_push_from="🔴 Urgent message from {n}",
        urg_ping="🔴 Urgent: {n} has been waiting for your answer since {t}.", urg_raise="🔴 {w} has not seen an urgent message from {n} ({t}).", urg_raise_conv=" Conversation «{c}» in the team chat.", urg_raise_dm="",
        urg_banner="🔴 Urgent from {n} · {t} — open", urgent="Urgent", you="You —",
        js=dict(key_bad="the other person's key did not pass the check — the message was not sent", pw="⏳ {n} has not opened the app yet. Your message is kept on this phone and will be sent by itself as soon as they open FLOKTRON. A reminder has been sent to them.", pw_file="This person has not opened the app yet — a file can be sent after they open FLOKTRON. A reminder has been sent to them.", pw_sent="✓ Sent: the messages that were waiting", pw_mem="The message was not written to this phone — keep this page open, it will be sent by itself", st_on="🛡 Strict mode — turn on (blur and signature)", st_off="🛡 Strict mode — turn off", urg="🔴 Urgent → ", urg_btn="Seen", tk_btn="👁 Seen", tk_ok="Marked: seen", urg_arm=". Write and send.", urg_whom="Urgent — to whom", urg_ok="Urgent message sent 🔴", urg_fail="The message went out, but the «urgent» mark was not set", react="Reaction", enc="Encryption: ", no_crypto="This browser cannot encrypt — open it on the phone", mb=" MB", kb=" KB", convs="Conversations",
                priv_enc="Privately (will be encrypted)", fwd_ok="Forwarded ✅", encing="Encrypting…", fail="It did not work", fwd_to="Forward to…",
                assign_to="Give the task to", due_for="Due date for ", today="Today", tomorrow="Tomorrow", no_due="No due date", task_ok="Task sent ✅",
                make_task="Make it a task", fwd="↪ forwarded: ", hidden=" (an unknown file is hidden)",
                cant_open="🔒 Opens only on a device that was connected when it was sent", reply="reply", forward="forward", as_task="task",
                delete="delete", del_q="Delete this message for everyone?", del_q_file=" The file is deleted too.", del_ok="Deleted for everyone",
                reply_to="Reply: ", file="file", offline="No connection to FLOKTRON — the text is not lost, try again", sending="Sending…",
                sending_enc="Encrypting and sending…", big="The file is too large", bad_type="only photos (jpg, png) and pdf", sent="Sent ✅",
                sent_enc="Sent 🔒", clear_q="Clear the whole conversation for everyone? Files are deleted too. This cannot be undone.",
                del_in="Delete after {n} d.", dm_title="Private conversation", clear_both="🗑 Clear for both",
                clear_both_q="Erase the whole conversation for both of you? This cannot be undone.", no_access="No access")),
    "lv": dict(
        roles={"boss": "Vadītājs", "head": "Nodaļas vadītājs", "lead": "Brigadieris", "worker": "Darbinieks", "acct": "Grāmatvedis", "guest": "Viesis · serviss"},
        all="Visa komanda", empty="vēl tukšs", enc_last="🔒 šifrēts", enc_msg="🔒 ziņa", deleted="ziņa dzēsta", file="fails",
        device="ierīce", no_access="nav piekļuves", dm_plain="privātās sarunas — tikai šifrētas (pārlādējiet lapu)", empty_msg="tukša ziņa",
        too_often="pārāk bieži, atkal varēs pēc minūtes", conv_busy="šajā sarunā šobrīd ļoti daudz ziņu — uzgaidiet minūti", day_full="šodien nosūtīti {mb} MB failu — tas ir limits; mēģiniet rīt vai jautājiet vadītājam", disk_full="datorā maz brīvas vietas — faili netiek pieņemti, kamēr vieta nav atbrīvota",
        urg_full="{n} šodien jau ir {k} steidzamas ziņas — uzrakstiet parastu ziņu vai piezvaniet", q_full="{n} šodien jau ir {k} atvērti jautājumi — pagaidiet atbildi vai jautājiet sarunā", empty_file="tukšs fails", too_big="fails lielāks par {mb} MB", bad_type="tikai foto (jpg, png) un pdf",
        fwd_dm="uz privāto sarunu lapa pārsūta pati, šifrēti", gone="ziņa jau dzēsta",
        fwd_e2e="šifrētu privāto ziņu nepārsūta", no_assign="šim cilvēkam uzdevumu dot nevar",
        task_e2e="no šifrētas privātās ziņas uzdevumu neveido", task_dup="šim cilvēkam jau uzdots", bad_key="nepareiza atslēga",
        key_clash="šai ierīcei jau ir cita atslēga", bad_env="nepareiza aploksne", key_old="ierīces atslēga novecojusi — pārlādējiet lapu",
        peer_not_ready="šis cilvēks vēl ne reizi nav atvēris saraksti savā ierīcē — privātu šifrētu ziņu viņam pagaidām nosūtīt nevar. Rakstiet brigādes sarunā vai «Visa komanda»", ttl_bad="1, 7 vai 30 dienas", no_msg="tādas ziņas nav", no_react="tādas reakcijas nav", emoji="Emocijzīmes",
        task_from="📌 Uzdevums no {n}", due=" · termiņš {w} {d}", due_s=" · termiņš {d}", today="šodien", tomorrow="rīt", see_file="sk. failu",
        files="📎 faili: {n} — komandas sarakstē", discuss="💬 Apspriest — «Rakstīt par šo uzdevumu»", yes="✅ Izdarīts", no="⛔ Nav vajadzīgs",
        assigned="📌 Uzdots: {n}", st_y="✅ izdarīts", st_n="⛔ nav vajadzīgs", st_w="⏳ darbā", st_new="⏳ nav atvērts", st_open="👁 atvēra {t}", st_seen="👁 redzēja {t}", tk_none="šis uzdevums nav jūsu vai jau atzīmēts", seen_all="👁 redzēja visi", seen_who="👁 redzēja: {n}",
        tg_h="Saukt Telegram", tg_lbl="sūtīt «jauns sarunās» uz manu Telegram", tg_need="Lai bots varētu jūs saukt Telegram, atveriet vadītāja ielūgumu un nospiediet Start.",
        tg_note="Viena rinda no bota — bez teksta, vārdiem un saitēm: tikai atgādinājums atvērt FLOKTRON. Parastās — ne biežāk kā reizi 90 sekundēs; klusums un klusās stundas darbojas.",
        tg_no="bots jūs vēl nepazīst: atveriet ielūgumu Telegram un nospiediet Start", tg_m="💬 Jauns sarunās", tg_v="❓ Sarunās gaida jūsu atbildi",
        tg_u="🔴 Steidzami — jūs gaida sarunās", tg_d="📌 Jums jauns uzdevums", tg_tail=" — atveriet FLOKTRON telefonā.", d_late="uzdevums nav atvērts 2 h",
        wake_open="💬 Atvērt sarunu", wake_tg="💬 Jums vēlas rakstīt personīgi FLOKTRON. Atveriet lietotni vienreiz — pēc tam personīgās ziņas jūs sasniegs.", wake_line="💬 {n} vēlas jums rakstīt personīgi. Atveriet FLOKTRON vienreiz — pēc tam personīgās ziņas jūs sasniegs.", ready_line="💬 {n} ir atvēris lietotni — personīgās ziņas tagad viņu sasniedz. Uzrakstītais aizies pats, kad atvērsiet FLOKTRON.",
        new_dev="🔐 {n}: jauna ierīce ({l})", ttl_set="⏱ {n}: ziņas tiek dzēstas pēc {d} d.", auto="vecāks par {d} d.",
        title="Komandas sarakste", back_tasks="← Uzdevumi", none="Sarunu vēl nav.", write_dm="Rakstīt privāti",
        find="🔍 Atrast: vārds, amats, brigāde, saruna", more_convs="Visas sarunas · vēl {n}", people_n="{n} cilv.",
        team_dms="🔒 Privātās sarunas komandā", team_dms_note="Saturs ir šifrēts viņu tālruņos — redzams tikai tas, ka saruna notiek.",
        last="pēdējā", n7="7 dienās", foot="Darba sarunas glabājas uzņēmuma datorā un pašas dzēšas pēc {k} dienām. Privātās ir šifrētas tālruņos "
        "un dzēšas pēc {d} d. (var mainīt). Summas, rekvizītus un paroles šeit nerakstām.",
        e2e_head="🔒 Pilnīga šifrēšana — lasāt tikai jūs divi.", shot_note="📷 Tālrunis ekrānuzņēmumus neaizliedz. Paroles, summas un rekvizītus šeit nerakstiet.", cur_text="🔒 Privātā saruna ir paslēpta. Pieskarieties, lai atvērtu.", strict_note="🛡 Stingrais režīms: teksts ir izpludināts — turiet pirkstu (vai peles pogu) uz sarakstes, lai lasītu. Pāri ir jūsu paraksts, tas paliek jebkurā ekrānuzņēmumā.", strict_set="🛡 {n}: stingrais režīms ir {s}", strict_on="ieslēgts", strict_off="izslēgts", del_after="Dzēšas pēc", days="d.", tune="iestatīt",
        seen_by="Redz:", clear="notīrīt sarunu", back_chat="← Sarakste", attach="Foto vai fails", ph="Ziņa", cancel="Atcelt",
        lock="🔐 No ārpuses sarakste atveras tikai ar ieejas aizsardzību. Ieslēdziet «Ieejas aizsardzība» uzdevumu lapas apakšā "
        "(Face ID, pirksta nospiedums vai tālruņa kods) — un atgriezieties šeit.",
        d_open="Atvērt komandas saraksti →", d_none="Jaunu ziņu nav", d_note="tikai nosaukumi un skaitītāji — teksts paliek sarakstē", card="💬 Komandas sarakste", new="jaunas", card_sub="· komandas saruna", write_task="💬 Rakstīt par šo uzdevumu", own="savs", by_boss="vadītājs", cleared="notīrīts",
        urg_off="steidzamās ziņas ir izslēgtas", urg_old="par steidzamu var padarīt tikai jaunu ziņu", urg_who="šim cilvēkam steidzamu ziņu nosūtīt nevar", urg_dup="jau steidzama", urg_limit="ne vairāk kā {n} steidzamas ziņas diennaktī", urg_none="tādas steidzamas ziņas nav", urg_wait="gaida", urg_seen="✓ redzēja {t}", urg_pinged="nav redzējis · atgādināts", urg_up="nav redzējis · nodots: {n}", urg_push="🔴 Steidzama ziņa", urg_push_from="🔴 Steidzama ziņa no {n}",
        urg_ping="🔴 Steidzami: {n} gaida jūsu atbildi kopš {t}.", urg_raise="🔴 {w} nav redzējis steidzamu ziņu no {n} ({t}).", urg_raise_conv=" Saruna «{c}» sarakstē.", urg_raise_dm="",
        urg_banner="🔴 Steidzami no {n} · {t} — atvērt", urgent="Steidzami", you="Jūs —",
        js=dict(key_bad="otra cilvēka atslēga neizturēja pārbaudi — ziņa nav nosūtīta", pw="⏳ {n} vēl nav atvēris lietotni. Jūsu ziņa glabājas šajā tālrunī un tiks nosūtīta pati, tiklīdz viņš atvērs FLOKTRON. Atgādinājums viņam nosūtīts.", pw_file="Šis cilvēks vēl nav atvēris lietotni — failu varēs nosūtīt, kad viņš atvērs FLOKTRON. Atgādinājums nosūtīts.", pw_sent="✓ Nosūtīts: ziņas, kas gaidīja", pw_mem="Ziņa netika ierakstīta šajā tālrunī — neaizveriet šo lapu, tā tiks nosūtīta pati", st_on="🛡 Stingrais režīms — ieslēgt (izpludinājums un paraksts)", st_off="🛡 Stingrais režīms — izslēgt", urg="🔴 Steidzami → ", urg_btn="Redzēju", tk_btn="👁 Redzēju", tk_ok="Atzīmēts: redzēju", urg_arm=". Uzrakstiet un nosūtiet.", urg_whom="Steidzami — kam", urg_ok="Steidzamā ziņa nosūtīta 🔴", urg_fail="Ziņa aizgāja, bet atzīme «steidzami» netika uzlikta", react="Reakcija", enc="Šifrēšana: ", no_crypto="Šī pārlūkprogramma neprot šifrēt — atveriet tālrunī", mb=" MB", kb=" KB", convs="Sarunas",
                priv_enc="Privāti (tiks šifrēts)", fwd_ok="Pārsūtīts ✅", encing="Šifrēju…", fail="Neizdevās", fwd_to="Pārsūtīt uz…",
                assign_to="Kam uzdot", due_for="Termiņš: ", today="Šodien", tomorrow="Rīt", no_due="Bez termiņa", task_ok="Uzdevums nosūtīts ✅",
                make_task="Izveidot uzdevumu", fwd="↪ pārsūtīts: ", hidden=" (nezināms fails paslēpts)",
                cant_open="🔒 Atveras tikai ierīcē, kas bija pievienota nosūtīšanas brīdī", reply="atbildēt", forward="pārsūtīt", as_task="uzdevums",
                delete="dzēst", del_q="Dzēst šo ziņu visiem?", del_q_file=" Fails arī tiks dzēsts.", del_ok="Dzēsts visiem",
                reply_to="Atbilde: ", file="fails", offline="Nav savienojuma ar FLOKTRON — teksts nav zudis, mēģiniet vēlreiz", sending="Sūtu…",
                sending_enc="Šifrēju un sūtu…", big="Fails ir pārāk liels", bad_type="tikai foto (jpg, png) un pdf", sent="Nosūtīts ✅",
                sent_enc="Nosūtīts 🔒", clear_q="Notīrīt visu sarunu visiem? Faili arī tiks dzēsti. Atcelt nevar.",
                del_in="Dzēst pēc {n} d.", dm_title="Privātā saruna", clear_both="🗑 Notīrīt abiem",
                clear_both_q="Izdzēst visu saraksti jums abiem? Atcelt nevar.", no_access="Nav piekļuves")),
    "ru": dict(
        roles={"boss": "Управляющий", "head": "Руководитель отдела", "lead": "Бригадир", "worker": "Работник", "acct": "Бухгалтер", "guest": "Гость · автосервис"},
        all="Вся команда", empty="пока пусто", enc_last="🔒 зашифровано", enc_msg="🔒 сообщение", deleted="сообщение удалено", file="файл",
        device="устройство", no_access="нет доступа", dm_plain="личные — только с шифрованием (обновите страницу)", empty_msg="пустое сообщение",
        too_often="слишком часто, снова можно через минуту", conv_busy="в этом разговоре сейчас очень много сообщений — подождите минуту", day_full="сегодня вы уже отправили {mb} МБ файлов — это предел; попробуйте завтра или спросите управляющего", disk_full="на компьютере мало свободного места — файлы не принимаются, пока его не освободят",
        urg_full="у {n} сегодня уже {k} срочных — напишите обычное сообщение или позвоните", q_full="у {n} сегодня уже {k} открытых вопросов — дождитесь ответа или спросите в разговоре", empty_file="пустой файл", too_big="файл больше {mb} МБ", bad_type="можно только фото (jpg, png) и pdf",
        fwd_dm="в личный страница пересылает сама, с шифрованием", gone="сообщение уже удалено",
        fwd_e2e="зашифрованное личное не пересылается", no_assign="этому человеку поручить нельзя",
        task_e2e="из личного зашифрованного дело не делается", task_dup="уже поручено этому человеку", bad_key="неверный ключ",
        key_clash="это устройство уже с другим ключом", bad_env="неверный конверт", key_old="ключ устройства устарел — обновите страницу",
        peer_not_ready="этот человек ещё ни разу не открывал переписку на своём устройстве — личное зашифрованное ему пока не отправить. Напишите в разговор бригады или «Вся команда»", ttl_bad="1, 7 или 30 дней", no_msg="нет такого сообщения", no_react="такой реакции нет", emoji="Смайлики",
        task_from="📌 Дело от {n}", due=" · срок {w} {d}", due_s=" · срок {d}", today="сегодня", tomorrow="завтра", see_file="см. файл",
        files="📎 файлов: {n} — в переписке", discuss="💬 Обсудить — «Написать по делу»", yes="✅ Сделано", no="⛔ Не нужно",
        assigned="📌 Поручено: {n}", st_y="✅ сделано", st_n="⛔ не нужно", st_w="⏳ в работе", st_new="⏳ не открыто", st_open="👁 открыл {t}", st_seen="👁 увидел {t}", tk_none="это дело поручено не вам или уже отмечено", seen_all="👁 видели все", seen_who="👁 видели: {n}",
        tg_h="Сигнал в Telegram", tg_lbl="присылать в Telegram «новое во «Связи»»", tg_need="Чтобы бот мог отправлять вам сигналы в Telegram, откройте приглашение от руководителя и нажмите Start.",
        tg_note="Одна строка от бота — без текста, имён и ссылок: просто напоминание открыть FLOKTRON. Обычное — не чаще раза в 90 секунд; тишина и тихие часы действуют.",
        tg_no="бот вас ещё не знает: откройте приглашение в Telegram и нажмите Start", tg_m="💬 Новое во «Связи»", tg_v="❓ Ждут вашего ответа во «Связи»",
        tg_u="🔴 Срочно — вас ждут во «Связи»", tg_d="📌 Вам новое дело", tg_tail=" — откройте FLOKTRON на телефоне.", d_late="дело не открыто 2 ч",
        wake_open="💬 Открыть разговор", wake_tg="💬 Вам хотят написать лично в FLOKTRON. Откройте приложение один раз — после этого личные сообщения будут до вас доходить.", wake_line="💬 {n} хочет написать вам лично. Откройте FLOKTRON один раз — после этого личные сообщения будут до вас доходить.", ready_line="💬 {n} открыл приложение — личные сообщения теперь доходят. Написанное отправится само, когда вы откроете FLOKTRON.",
        new_dev="🔐 {n}: новое устройство ({l})", ttl_set="⏱ {n}: сообщения удаляются через {d} дн.", auto="старше {d} дн.",
        title="Переписка команды", back_tasks="← Дела", none="Разговоров пока нет.", write_dm="Написать лично",
        find="🔍 Найти: имя, должность, бригада, разговор", more_convs="Все разговоры · ещё {n}", people_n="{n} чел.",
        team_dms="🔒 Личные разговоры команды", team_dms_note="Содержание зашифровано на их телефонах — видно только, что разговор идёт.",
        last="последнее", n7="за 7 дн.", foot="Рабочие разговоры хранятся на компьютере компании и удаляются сами через {k} дней. Личные — "
        "зашифрованы на телефонах, удаляются через {d} дн. (можно поменять). Суммы, реквизиты и пароли сюда не пишем.",
        e2e_head="🔒 Сквозное шифрование — читаете только вы двое.", shot_note="📷 Снимок экрана телефон не запрещает. Пароли, суммы и реквизиты сюда не пишите.", cur_text="🔒 Личный разговор скрыт. Нажмите, чтобы открыть.", strict_note="🛡 Строгий режим: текст размыт — держите палец (или кнопку мыши) на переписке, чтобы читать. Поверх — ваша подпись: она останется на любом снимке.", strict_set="🛡 {n}: строгий режим {s}", strict_on="включён", strict_off="выключен", del_after="Удаляются через", days="дн.", tune="настроить",
        seen_by="Видят:", clear="очистить разговор", back_chat="← Переписка", attach="Фото или файл", ph="Сообщение", cancel="Отмена",
        lock="🔐 Переписка через интернет открывается только с защитой входа. Включите «Защита входа» внизу страницы дел "
        "(Face ID, отпечаток или код телефона) — и вернитесь сюда.",
        d_open="Открыть переписку →", d_none="Новых сообщений нет", d_note="только названия и счётчики — текст остаётся в переписке", card="💬 Переписка", new="нов.", card_sub="· переписка команды", write_task="💬 Написать по делу", own="своё", by_boss="управляющий", cleared="очистка",
        urg_off="срочные сообщения выключены", urg_old="срочным можно сделать только новое сообщение", urg_who="этому человеку срочно написать нельзя", urg_dup="уже срочное", urg_limit="не больше {n} срочных в сутки", urg_none="нет такого срочного", urg_wait="ждёт", urg_seen="✓ видел {t}", urg_pinged="не увидел · напомнили", urg_up="не увидел · передано: {n}", urg_push="🔴 Срочное сообщение", urg_push_from="🔴 Срочное сообщение от {n}",
        urg_ping="🔴 Срочно: {n} ждёт вашего ответа с {t}.", urg_raise="🔴 {w} не увидел срочное сообщение от {n} ({t}).", urg_raise_conv=" Разговор «{c}» в переписке.", urg_raise_dm="",
        urg_banner="🔴 Срочно от {n} · {t} — открыть", urgent="Срочно", you="Вы —",
        js=dict(key_bad="ключ собеседника не прошёл проверку — сообщение не отправлено", pw="⏳ {n} ещё не открывал приложение. Ваше сообщение хранится на этом телефоне и отправится само, как только он откроет FLOKTRON. Напоминание ему отправлено.", pw_file="Этот человек ещё не открывал приложение — файл можно будет отправить, когда он откроет FLOKTRON. Напоминание ему отправлено.", pw_sent="✓ Отправлено: сообщения, которые ждали", pw_mem="Сообщение не записалось в телефон — не закрывайте страницу, оно уйдёт само", st_on="🛡 Строгий режим — включить (размытие и подпись)", st_off="🛡 Строгий режим — выключить", urg="🔴 Срочно → ", urg_btn="Видел", tk_btn="👁 Увидел", tk_ok="Отмечено: увидел", urg_arm=". Напишите и отправьте.", urg_whom="Срочно — кому", urg_ok="Срочное отправлено 🔴", urg_fail="Сообщение отправлено, но отметка «срочно» не сохранилась", react="Реакция", enc="Шифрование: ", no_crypto="Этот браузер не умеет шифровать — откройте на телефоне", mb=" МБ", kb=" КБ", convs="Разговоры",
                priv_enc="Лично (зашифруется)", fwd_ok="Переслано ✅", encing="Шифрую…", fail="Не получилось", fwd_to="Переслать в…",
                assign_to="Кому поручить", due_for="Срок для ", today="Сегодня", tomorrow="Завтра", no_due="Без срока", task_ok="Дело отправлено ✅",
                make_task="Сделать делом", fwd="↪ переслано: ", hidden=" (неизвестный файл скрыт)",
                cant_open="🔒 Открывается только на устройстве, которое было подключено при отправке", reply="ответить", forward="переслать", as_task="делом",
                delete="удалить", del_q="Удалить это сообщение у всех?", del_q_file=" Файл тоже удалится.", del_ok="Удалено у всех",
                reply_to="Ответ: ", file="файл", offline="Нет связи с FLOKTRON — текст не потерян, попробуйте ещё раз", sending="Отправляю…",
                sending_enc="Шифрую и отправляю…", big="Файл слишком большой", bad_type="можно только фото (jpg, png) и pdf", sent="Отправлено ✅",
                sent_enc="Отправлено 🔒", clear_q="Очистить весь разговор у всех? Файлы тоже удалятся. Отменить нельзя.",
                del_in="Удалять через {n} дн.", dm_title="Личный разговор", clear_both="🗑 Очистить у обоих",
                clear_both_q="Стереть всю переписку у вас обоих? Отменить нельзя.", no_access="Нет доступа")),
}


# 0.48 — notifications, «needs an answer», notifications on the device, voice messages
TEXT_48 = {
    "en": (dict(
        bad_type="only photos (jpg, png), pdf and voice messages", voice_long="the voice message is too long — up to 2 minutes",
        quiet_bad="quiet hours: «from» and «to» must be different hours from 0 to 23",
        q_off="questions are turned off", q_dm="in a private conversation only the two of you see the question — no mark is needed",
        q_top="there is no one above you in this conversation", q_dup="already marked", q_limit="no more than {n} questions a day", q_none="no such question",
        q_last="there is no one above you — decide yourself or answer",
        q_note="❓ {n} is waiting for your answer in the team chat, conversation «{c}».",
        q_auto="❓ A question from {n} has had no answer for {m} min ({w} did not answer).", q_passed="❓ {w} passed a question from {n} on to you.",
        q_conv=" Conversation «{c}» in the team chat.", q_wait="❓ Waiting for an answer: {n} · since {t}", q_via=" · passed on from: {n}",
        q_withdrawn="✓ question withdrawn {t}", q_solved="✓ solved · {n} {t}", q_banner="❓ Waiting for your answer: {n} · {t} — open",
        q_push="❓ Your answer is awaited in the team chat", wp_m="💬 New in the team chat", wp_t="🔔 Test: notifications work on this device",
        dev_hint="🔔 Notifications are off on this device — a closed app does not tell about anything new.", wp_s="🧾 A new invoice is waiting to be read", wp_d="📌 A new task is waiting for your answer", wp_p="📣 No posts for a while — anything to share?",
        wp_off="notifications on the device are not available", wp_browser="this browser cannot receive notifications",
        wp_key="the device key was not accepted", wp_none="notifications are not turned on on this device yet", wp_refused="the notification service did not take the signal (answer {c}). Turn notifications off and on again on this device",
        ask="Needs an answer", notif="🔔 Notifications", quiet="Quiet", quiet_on="On now", quiet_off="Off now", sil_1h="For 1 hour",
        sil_day="Until the end of the day", sil_on="Until I turn it off", sil_off="Turn quiet off",
        quiet_note="While quiet is on, no notifications come and the counter does not grow. 🔴 Urgent always comes through.",
        quiet_until=" until {t}", quiet_forever=" — until you turn it off", quiet_hours=" (quiet hours {a}:00–{b}:00)",
        quiet_card="🔕 Quiet is on{t} — only 🔴 Urgent comes through.", tune2="Set up", qh="Quiet hours", qh_from="every day from", qh_to="to",
        convs_h="Conversations", convs_note="Untick a conversation — it stays in the list, but no longer notifies you.",
        from_h="Whose messages notify you in work conversations",
        from_note="For example, leave only the people in charge — the workers' talk with the crew leader stops ringing, but stays in the conversation.",
        from_dm="This does not touch private conversations: only the two people get notifications about them.",
        dev_h="Notifications on this device", dev_btn="Turn on notifications on this device", dev_test="Test",
        dev_note="When the app is closed, the device shows «FLOKTRON» and a number on the icon. The signal carries no text and no names — only «something new».",
        muted="notifications off"),
        dict(ask="❓ Needs an answer → ", ask_arm=". Write the question and send.", ask_ok="Question sent ❓",
             ask_fail="The message went out, but the «needs an answer» mark was not set", solved="Solved", withdraw="Withdraw the question", pass_up="Pass up ↑",
             rec="● Recording ", rec_max=" · up to 2:00", no_rec="Voice recording is not available on this device",
             no_mic="The microphone is blocked. iPhone: Settings → Safari → Microphone → «Ask» or «Allow», then close FLOKTRON and open it again. Android: the lock in the address bar → Permissions → Microphone.",
             mic_none="No microphone found on this device", mic_busy="The microphone is in use by another app (a call, a recording) — close it and try again",
             rec_nostart="Recording did not start — close FLOKTRON and open it again",
             rec_retry="The recording was not saved on this phone. Press 🎤 again — another way will be tried.",
             rec_dead="Voice recording does not work on this phone: the recording comes out empty. You can listen to voice messages and answer in text.", rec_dropped="Recording erased",
             rec_short="Too short — not sent", rec_long="The voice message is too long — up to 2 minutes", rec_bad="the recording was not recognised",
             voice="🎤 voice message", voice_fail="🎤 voice message — did not load, reload the page", rec_title="Record a voice message", send="Send",
             saved="Saved", dev_ios="This iPhone runs iOS {v}: iPhone shows notifications from web apps only from iOS 16.4. Turn on «Call in Telegram» above — the bot writes one line when there is something new.", dev_no="Notifications are not available here. iPhone: open FLOKTRON from its home-screen icon (Share → Add to Home Screen). Android: open the page in Chrome, not inside a messenger — ⋮ → «Install app», then open it from the icon. Computer: as an installed app.",
             dev_ok="On for this device ✓", dev_denied="Notifications are blocked in the device settings. iPhone: Settings → Notifications → FLOKTRON → allow. Android: Settings → Apps → FLOKTRON (or Chrome) → Notifications → on.",
             dev_fail="Could not turn them on", dev_retry=". Try again.", dev_hint="Press the button and allow notifications.", dev_wait="Turning on…",
             test_sent="Sent — minimise the app, the signal comes in a few seconds", bad_type="only photos (jpg, png), pdf and voice messages")),
    "lv": (dict(
        bad_type="tikai foto (jpg, png), pdf un balss ziņas", voice_long="balss ziņa ir pārāk gara — līdz 2 minūtēm",
        quiet_bad="klusās stundas: «no» un «līdz» — dažādas stundas no 0 līdz 23",
        q_off="jautājumi ir izslēgti", q_dm="privātā sarunā jautājumu redzat tikai jūs divi — atzīme nav vajadzīga",
        q_top="šajā sarunā virs jums neviena nav", q_dup="jau atzīmēts", q_limit="ne vairāk kā {n} jautājumi diennaktī", q_none="tāda jautājuma nav",
        q_last="virs jums neviena nav — izlemiet paši vai atbildiet",
        q_note="❓ {n} gaida jūsu atbildi sarakstē, saruna «{c}».",
        q_auto="❓ Jautājums no {n} bez atbildes jau {m} min ({w} neatbildēja).", q_passed="❓ {w} nodeva jums jautājumu no {n}.",
        q_conv=" Saruna «{c}» sarakstē.", q_wait="❓ Gaida atbildi: {n} · kopš {t}", q_via=" · nodots no: {n}",
        q_withdrawn="✓ jautājums noņemts {t}", q_solved="✓ atrisināts · {n} {t}", q_banner="❓ Gaida jūsu atbildi: {n} · {t} — atvērt",
        q_push="❓ Sarakstē gaida jūsu atbildi", wp_m="💬 Jaunums sarakstē", wp_t="🔔 Pārbaude: paziņojumi šajā ierīcē darbojas",
        dev_hint="🔔 Šajā ierīcē paziņojumi ir izslēgti — aizvērta lietotne nepaziņos par jaunumiem.", wp_s="🧾 Jauns rēķins gaida izlasīšanu", wp_d="📌 Jauns uzdevums gaida jūsu atbildi", wp_p="📣 Sen nav bijis ierakstu — ir ar ko padalīties?",
        wp_off="paziņojumi ierīcē nav pieejami", wp_browser="šī pārlūkprogramma paziņojumus nesaņem",
        wp_key="ierīces atslēga netika pieņemta", wp_none="šajā ierīcē paziņojumi vēl nav ieslēgti", wp_refused="paziņojumu dienests signālu nepieņēma (atbilde {c}). Izslēdziet un atkal ieslēdziet paziņojumus šajā ierīcē",
        ask="Vajadzīga atbilde", notif="🔔 Paziņojumi", quiet="Klusums", quiet_on="Tagad ieslēgts", quiet_off="Tagad izslēgts", sil_1h="Uz 1 stundu",
        sil_day="Līdz dienas beigām", sil_on="Kamēr neizslēgšu", sil_off="Izslēgt klusumu",
        quiet_note="Klusumā paziņojumi nenāk un skaitītājs neaug. 🔴 Steidzami pienāk vienmēr.",
        quiet_until=" līdz {t}", quiet_forever=" — kamēr neizslēgsiet", quiet_hours=" (klusās stundas {a}:00–{b}:00)",
        quiet_card="🔕 Klusums ir ieslēgts{t} — pienāk tikai 🔴 Steidzami.", tune2="Iestatīt", qh="Klusās stundas", qh_from="katru dienu no", qh_to="līdz",
        convs_h="Sarunas", convs_note="Noņemiet ķeksīti — saruna paliks sarakstā, bet par to vairs neziņos.",
        from_h="No kā ziņot darba sarunās",
        from_note="Piemēram, atstājiet tikai vadītājus — darbinieku sarakste ar brigadieri vairs nezvanīs, bet paliks sarunā.",
        from_dm="Privātās sarunas tas neskar: paziņojumus par tām saņem tikai abi sarunas dalībnieki.",
        dev_h="Paziņojumi šajā ierīcē", dev_btn="Ieslēgt paziņojumus šajā ierīcē", dev_test="Pārbaudīt",
        dev_note="Kad lietotne ir aizvērta, ierīce parādīs «FLOKTRON» un skaitli uz ikonas. Signālā nav ne teksta, ne vārdu — tikai «ir jaunums».",
        muted="paziņojumi izslēgti"),
        dict(ask="❓ Vajadzīga atbilde → ", ask_arm=". Uzrakstiet jautājumu un nosūtiet.", ask_ok="Jautājums nosūtīts ❓",
             ask_fail="Ziņa aizgāja, bet atzīme «vajadzīga atbilde» netika uzlikta", solved="Atrisināts", withdraw="Noņemt jautājumu", pass_up="Nodot augstāk ↑",
             rec="● Ieraksts ", rec_max=" · līdz 2:00", no_rec="Šajā ierīcē balss ieraksts nav pieejams",
             no_mic="Mikrofons ir aizliegts. iPhone: Iestatījumi → Safari → Mikrofons → «Jautāt» vai «Atļaut», tad aizveriet FLOKTRON un atveriet no jauna. Android: slēdzene adreses joslā → Atļaujas → Mikrofons.",
             mic_none="Šajā ierīcē mikrofons nav atrasts", mic_busy="Mikrofonu izmanto cita programma (zvans, ieraksts) — aizveriet to un mēģiniet vēlreiz",
             rec_nostart="Ieraksts nesākās — aizveriet FLOKTRON un atveriet no jauna",
             rec_retry="Ieraksts šajā tālrunī nesaglabājās. Nospiediet 🎤 vēlreiz — tiks izmēģināts cits veids.",
             rec_dead="Šajā tālrunī balss ieraksts nedarbojas: ieraksts ir tukšs. Balss ziņas var klausīties, atbildēt — ar tekstu.", rec_dropped="Ieraksts izdzēsts",
             rec_short="Pārāk īss — ieraksts nav nosūtīts", rec_long="Balss ziņa ir pārāk gara — līdz 2 minūtēm", rec_bad="ieraksts nav atpazīts",
             voice="🎤 balss ziņa", voice_fail="🎤 balss ziņa — neielādējās, pārlādējiet lapu", rec_title="Ierakstīt balss ziņu", send="Nosūtīt",
             saved="Saglabāts", dev_ios="Šajā iPhone ir iOS {v}: paziņojumus no tīmekļa lietotnēm iPhone rāda tikai no iOS 16.4. Ieslēdziet augstāk «Saukt Telegram» — bots uzrakstīs vienu rindu, kad ir jaunums.", dev_no="Šeit paziņojumi nav pieejami. iPhone: atveriet FLOKTRON no ikonas sākuma ekrānā (Kopīgot → Pievienot sākuma ekrānam). Android: atveriet lapu Chrome, nevis ziņapmaiņas lietotnē — ⋮ → «Instalēt lietotni», tad atveriet no ikonas. Datorā — kā instalētu lietotni.",
             dev_ok="Ieslēgti šajā ierīcē ✓", dev_denied="Paziņojumi ir aizliegti ierīces iestatījumos. iPhone: Iestatījumi → Paziņojumi → FLOKTRON → atļaut. Android: Iestatījumi → Lietotnes → FLOKTRON (vai Chrome) → Paziņojumi → ieslēgt.",
             dev_fail="Neizdevās ieslēgt", dev_retry=". Mēģiniet vēlreiz.", dev_hint="Nospiediet pogu un atļaujiet paziņojumus.", dev_wait="Ieslēdzu…",
             test_sent="Nosūtīts — samaziniet lietotni, signāls pienāks pēc dažām sekundēm", bad_type="tikai foto (jpg, png), pdf un balss ziņas")),
    "ru": (dict(
        bad_type="можно только фото (jpg, png), pdf и голосовое", voice_long="голосовое слишком длинное — до 2 минут",
        quiet_bad="тихие часы: с и до — разные часы от 0 до 23",
        q_off="вопросы выключены", q_dm="в личном разговоре вопрос видите только вы двое — пометка не нужна",
        q_top="выше вас в этом разговоре никого нет", q_dup="уже отмечено", q_limit="не больше {n} вопросов в сутки", q_none="нет такого вопроса",
        q_last="выше вас никого нет — решите сами или ответьте",
        q_note="❓ {n} ждёт вашего ответа в переписке, разговор «{c}».",
        q_auto="❓ Вопрос от {n} без ответа {m} мин ({w} не ответил).", q_passed="❓ {w} передал вам вопрос от {n}.",
        q_conv=" Разговор «{c}» в переписке.", q_wait="❓ Ждёт ответа: {n} · с {t}", q_via=" · передано от: {n}",
        q_withdrawn="✓ вопрос снят {t}", q_solved="✓ решено · {n} {t}", q_banner="❓ Ждёт вашего ответа: {n} · {t} — открыть",
        q_push="❓ Ждут вашего ответа в переписке", wp_m="💬 Новое в переписке", wp_t="🔔 Проверка: уведомления на этом устройстве работают",
        dev_hint="🔔 На этом устройстве уведомления выключены — закрытое приложение не сообщит о новом.", wp_s="🧾 Новый счёт ждёт чтения", wp_d="📌 Новое дело — ждёт ответа", wp_p="📣 Давно не было постов — есть чем поделиться?",
        wp_off="уведомления на устройство недоступны", wp_browser="этот браузер не подходит для уведомлений",
        wp_key="ключ устройства не принят", wp_none="на этом устройстве уведомления ещё не включены", wp_refused="служба уведомлений не приняла сигнал (ответ {c}). Выключите и снова включите уведомления на этом устройстве",
        ask="Нужен ответ", notif="🔔 Уведомления", quiet="Тишина", quiet_on="Сейчас включена", quiet_off="Сейчас выключена", sil_1h="На 1 час",
        sil_day="До конца дня", sil_on="Пока не выключу", sil_off="Выключить тишину",
        quiet_note="В тишине не приходят уведомления и не растёт счётчик. 🔴 Срочно приходит всегда.",
        quiet_until=" до {t}", quiet_forever=" — пока не выключите", quiet_hours=" (тихие часы {a}:00–{b}:00)",
        quiet_card="🔕 Тишина включена{t} — приходит только 🔴 Срочно.", tune2="Настроить", qh="Тихие часы", qh_from="каждый день с", qh_to="до",
        convs_h="Разговоры", convs_note="Снимите галочку — разговор останется в списке, но уведомлять о нём не будет.",
        from_h="От кого уведомлять в рабочих разговорах",
        from_note="Например, оставьте только руководителей — переписка работников с бригадиром перестанет звенеть, но останется в разговоре.",
        from_dm="Личные разговоры это не затрагивает: уведомления о них получают только двое.",
        dev_h="Уведомления на этом устройстве", dev_btn="Включить уведомления на этом устройстве", dev_test="Проверить",
        dev_note="Когда приложение закрыто, устройство покажет «FLOKTRON» и число на значке. В сигнале нет ни текста, ни имён — только «пришло новое».",
        muted="уведомления выключены"),
        dict(ask="❓ Нужен ответ → ", ask_arm=". Напишите вопрос и отправьте.", ask_ok="Вопрос отправлен ❓",
             ask_fail="Сообщение отправлено, но отметка «нужен ответ» не сохранилась", solved="Решено", withdraw="Снять вопрос", pass_up="Передать выше ↑",
             rec="● Запись ", rec_max=" · до 2:00", no_rec="На этом устройстве запись голоса недоступна",
             no_mic="Микрофон запрещён. iPhone: Настройки → Safari → Микрофон → «Спрашивать» или «Разрешить», потом закройте FLOKTRON и откройте снова. Android: замок в адресной строке → Разрешения → Микрофон.",
             mic_none="Микрофон на этом устройстве не найден", mic_busy="Микрофон занят другой программой (звонок, запись) — закройте её и попробуйте снова",
             rec_nostart="Запись не началась — закройте FLOKTRON и откройте снова",
             rec_retry="Запись не сохранилась на этом телефоне. Нажмите 🎤 ещё раз — программа попробует другой способ.",
             rec_dead="На этом телефоне запись голоса не работает: запись приходит пустой. Голосовые можно слушать, отвечать — текстом.", rec_dropped="Запись стёрта",
             rec_short="Слишком коротко — запись не отправлена", rec_long="Голосовое слишком длинное — до 2 минут", rec_bad="запись не распознана",
             voice="🎤 голосовое", voice_fail="🎤 голосовое — не загрузилось, обновите страницу", rec_title="Записать голосовое", send="Отправить",
             saved="Сохранено", dev_ios="На этом iPhone iOS {v}: уведомления от веб-приложений iPhone показывает только с iOS 16.4. Включите выше «Сигнал в Telegram» — бот напишет одну строку, когда во «Связи» новое.", dev_no="Здесь уведомления недоступны. iPhone: откройте FLOKTRON со значка на главном экране (Поделиться → На экран «Домой»). Android: откройте страницу в Chrome, не внутри мессенджера — ⋮ → «Установить приложение», потом откройте со значка. Компьютер — как установленное приложение.",
             dev_ok="Включены на этом устройстве ✓", dev_denied="Уведомления запрещены в настройках устройства. iPhone: Настройки → Уведомления → FLOKTRON → разрешить. Android: Настройки → Приложения → FLOKTRON (или Chrome) → Уведомления → включить.",
             dev_fail="Не получилось включить", dev_retry=". Попробуйте ещё раз.", dev_hint="Нажмите кнопку и разрешите уведомления.", dev_wait="Включаю…",
             test_sent="Отправлено — сверните приложение, сигнал придёт через несколько секунд", bad_type="можно только фото (jpg, png), pdf и голосовое")),
}
for _k, (_top, _js) in TEXT_48.items():
    TEXT[_k].update(_top)
    TEXT[_k]["js"].update(_js)

# 0.99.16 — the review of the work: «✅ Accepted» / «↩ Redo» after «done», redo count, the week of the crews
TEXT_RV = {
    "en": dict(rv_ask="✔ Check: {n} marked «done»", rv_after=" · after redo {k}", rv_how="↩ If it has to be redone — write the reason and add photos in «Write about this task»",
               rv_ok_b="✅ Accepted", rv_redo_b="↩ Redo", rv_ok="✔ Accepted — {n}", rv_redo="↩ Redo — {n}", rv_why="Reason: {w}",
               rv_more="💬 Details and photos — «Write about this task»", rv_wait=" · ⏳ to check", rv_done=" · ✔ accepted", rv_count=" · ↩ redone: {k}",
               rv_week="📊 Crews this week {a}–{b}", rv_cols="given · done · accepted · redone · open", rv_all="Whole team", rv_other="Private and per task"),
    "lv": dict(rv_ask="✔ Pārbaudīt: {n} atzīmēja «izdarīts»", rv_after=" · pēc pārtaisīšanas {k}", rv_how="↩ Ja jāpārtaisa — iemeslu un foto ierakstiet «Rakstīt par šo uzdevumu»",
               rv_ok_b="✅ Pieņemts", rv_redo_b="↩ Pārtaisīt", rv_ok="✔ Pieņemts — {n}", rv_redo="↩ Pārtaisīt — {n}", rv_why="Iemesls: {w}",
               rv_more="💬 Sīkāk un foto — «Rakstīt par šo uzdevumu»", rv_wait=" · ⏳ pārbaudē", rv_done=" · ✔ pieņemts", rv_count=" · ↩ pārtaisīts: {k}",
               rv_week="📊 Brigādes nedēļā {a}–{b}", rv_cols="uzdots · izdarīts · pieņemts · pārtaisīts · atvērts", rv_all="Visa komanda", rv_other="Privāti un par uzdevumu"),
    "ru": dict(rv_ask="✔ Проверить: {n} отметил «сделано»", rv_after=" · после переделки {k}", rv_how="↩ Если переделать — причину и фото напишите в «Написать по делу»",
               rv_ok_b="✅ Принято", rv_redo_b="↩ Переделать", rv_ok="✔ Принято — {n}", rv_redo="↩ Переделать — {n}", rv_why="Причина: {w}",
               rv_more="💬 Подробности и фото — «Написать по делу»", rv_wait=" · ⏳ на проверке", rv_done=" · ✔ принято", rv_count=" · ↩ переделок: {k}",
               rv_week="📊 Бригады за неделю {a}–{b}", rv_cols="поручено · сделано · принято · переделок · открыто", rv_all="Вся команда", rv_other="Личные и по делу"),
}
for _k, _v in TEXT_RV.items():
    TEXT[_k].update({k: v for k, v in _v.items() if k not in TEXT[_k]})

# 0.99.45 — the archive of conversations: put away by the manager, or closed because a person left the team
TEXT_ARCH = {
    "en": (dict(leave_btn="🚪 Leave", arch_h="🗄 Archive of conversations", arch_btn="🗄 To the archive", arch_back="↩ Bring back", arch_del="✖ Delete",
                arch_gone="a person left the team", arch_since="in the archive since {d}", arch_first="put the conversation into the archive first",
                arch_row="🗄 in the archive", arch_n="messages: {n}", arch_last="last",
                arch_note="Only names and dates — never the text. A private conversation of a person who left the team is closed for both and comes here by itself. «Write privately» or «Write about this task» brings a conversation back."),
           dict(leave_q="Leave «{n}»? Its conversation leaves your list; the manager can add you again at any time, no new invite.", arch_q="Put this conversation into the archive? It leaves the list for everyone; nothing is deleted.",
                arch_del_q="Delete this conversation for good, with its files? This cannot be undone.")),
    "lv": (dict(leave_btn="🚪 Iziet", arch_h="🗄 Sarunu arhīvs", arch_btn="🗄 Uz arhīvu", arch_back="↩ Atgriezt", arch_del="✖ Dzēst",
                arch_gone="cilvēks aizgājis no komandas", arch_since="arhīvā kopš {d}", arch_first="vispirms ielieciet sarunu arhīvā",
                arch_row="🗄 arhīvā", arch_n="ziņas: {n}", arch_last="pēdējā",
                arch_note="Tikai vārdi un datumi — nekad teksts. Privāta saruna ar cilvēku, kurš aizgājis no komandas, ir slēgta abiem un nonāk šeit pati. «Rakstīt privāti» vai «Rakstīt par šo uzdevumu» sarunu atgriež."),
           dict(leave_q="Iziet no «{n}»? Tās saruna pazudīs no jūsu saraksta; vadītājs var jūs pievienot atkal jebkurā brīdī, bez jauna ielūguma.", arch_q="Ielikt sarunu arhīvā? Tā pazudīs no saraksta visiem; nekas netiek dzēsts.",
                arch_del_q="Dzēst sarunu pavisam, kopā ar failiem? Atsaukt nevarēs.")),
    "ru": (dict(leave_btn="🚪 Выйти", arch_h="🗄 Архив разговоров", arch_btn="🗄 В архив", arch_back="↩ Вернуть", arch_del="✖ Удалить",
                arch_gone="человек ушёл из команды", arch_since="в архиве с {d}", arch_first="сначала уберите разговор в архив",
                arch_row="🗄 в архиве", arch_n="сообщений: {n}", arch_last="последнее",
                arch_note="Только имена и даты — никогда текст. Личный разговор с человеком, который ушёл из команды, закрыт для обоих и попадает сюда сам. «Написать лично» или «Написать по делу» возвращает разговор."),
           dict(leave_q="Выйти из «{n}»? Разговор пропадёт из вашего списка; управляющий может снова добавить вас в любой момент, без нового приглашения.", arch_q="Убрать разговор в архив? Он пропадёт из списка у всех; ничего не удаляется.",
                arch_del_q="Удалить разговор совсем, вместе с файлами? Отменить нельзя.")),
}
for _k, (_top, _js) in TEXT_ARCH.items():
    TEXT[_k].update(_top)
    TEXT[_k]["js"].update(_js)


def tx(cfg):
    return TEXT.get(C.lang_of(cfg)) or TEXT["en"]


# ---------------------------------------------------------------- settings and storage
def scfg(cfg):
    s = C.ccfg(cfg).get("chat") or {}

    def num(k, d, typ=int):
        try:
            v = typ(s.get(k) or d)
        except (TypeError, ValueError):
            v = d
        return v if v > 0 else d
    return {"enabled": s.get("enabled") is True, "keep_days": num("keep_days", 30), "file_days": num("file_days", 90), "dm_days": min(PRIVATE_MAX, num("dm_days", 7)),
            "log_days": num("log_days", 365), "max_len": num("max_len", 2000), "per_min": num("per_min", 20), "max_mb": num("max_mb", 15.0, float),
            "conv_per_min": num("conv_per_min", 60), "day_mb": num("day_mb", 300.0, float), "min_free_gb": num("min_free_gb", 5.0, float)}


def ucfg(cfg):
    """Urgent messages: channels.chat.urgent — on with the chat unless enabled: false."""
    s = (C.ccfg(cfg).get("chat") or {}).get("urgent")
    s = s if isinstance(s, dict) else {}

    def num(k, d):
        try:
            return max(1, int(s.get(k) or d))
        except (TypeError, ValueError):
            return d
    return {"on": s.get("enabled") is not False, "ping": num("ping_min", 5), "up": num("up_min", 5), "per_day": num("per_day", 3),
            "to_day": num("to_day", 15), "name": s.get("sender_in_push") is not False}   # 1.0.8: the device signal names the sender (never the text)


def enabled(cfg):
    return C.enabled(cfg) and scfg(cfg)["enabled"]


def home(cfg):
    """The folder with the base and the files. Default ~/.floktron/team_chat — outside any synced cloud folder."""
    d = os.path.expanduser(str((C.ccfg(cfg).get("chat") or {}).get("dir") or ""))
    return d if d and os.path.isabs(d) else os.path.join(os.path.expanduser("~"), ".floktron", "team_chat")


def files_dir(cfg):
    return os.path.join(home(cfg), "files")


class _Shared:
    """0.69.2: one base connection for a whole page request (a refresh asked for it ~10 times); close() waits for the end."""
    def __init__(self, con):
        self._c = con

    def close(self):
        pass

    def __getattr__(self, n):
        return getattr(self._c, n)


def _db(cfg):
    d = home(cfg)
    path = os.path.join(d, "chat.db")
    memo = getattr(C._REQ, "memo", None)
    if memo is not None and ("db", path) in memo and _READY.get(path) is not None:
        return memo[("db", path)]
    con = _open(d, path)
    if memo is not None:
        memo[("db", path)] = _Shared(con)
        memo.setdefault("_close", []).append(con.close)
        return memo[("db", path)]
    return con


def _open(d, path):
    os.makedirs(d, mode=0o700, exist_ok=True)
    new = not os.path.exists(path)
    con = sqlite3.connect(path, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA secure_delete=ON")
    con.execute("PRAGMA foreign_keys=ON")
    try:
        ino = os.stat(path).st_ino
    except OSError:
        ino = None
    if ino is not None and _READY.get(path) == ino:           # 0.69.2: the tables are made once per base, not on every open
        return at_rest.attach(con, at_rest.CHAT)
    con.executescript("""
CREATE TABLE IF NOT EXISTS conv(id TEXT PRIMARY KEY, kind TEXT, title TEXT, team TEXT, a TEXT, b TEXT, task TEXT, created REAL, ttl INTEGER, strict INTEGER);
CREATE TABLE IF NOT EXISTS msg(id INTEGER PRIMARY KEY AUTOINCREMENT, conv TEXT REFERENCES conv(id) ON DELETE CASCADE,
                               uid TEXT, ts REAL, text TEXT, reply_to INTEGER, kind TEXT DEFAULT 'text', fwd TEXT);
CREATE INDEX IF NOT EXISTS msg_conv ON msg(conv, id);
CREATE TABLE IF NOT EXISTS seen(uid TEXT, conv TEXT, last INTEGER, PRIMARY KEY(uid, conv));
CREATE TABLE IF NOT EXISTS joined(uid TEXT, conv TEXT, mid INTEGER, PRIMARY KEY(uid, conv));
CREATE TABLE IF NOT EXISTS opened(k TEXT, uid TEXT, ts REAL, PRIMARY KEY(k, uid));
CREATE TABLE IF NOT EXISTS taskseen(key TEXT PRIMARY KEY, uid TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS dellog(ts REAL, by TEXT, conv TEXT, n INTEGER, why TEXT);
CREATE TABLE IF NOT EXISTS att(fid TEXT PRIMARY KEY, msg INTEGER, name TEXT, mime TEXT, size INTEGER);
CREATE INDEX IF NOT EXISTS att_msg ON att(msg);
CREATE TABLE IF NOT EXISTS task(key TEXT PRIMARY KEY, conv TEXT, msg INTEGER, by TEXT, who TEXT, due TEXT, created REAL);
CREATE INDEX IF NOT EXISTS task_msg ON task(msg);
CREATE TABLE IF NOT EXISTS dkey(uid TEXT, dev TEXT, pub TEXT, label TEXT, created REAL, PRIMARY KEY(uid, dev));
CREATE TABLE IF NOT EXISTS dwk(uid TEXT, dev TEXT, s TEXT, id TEXT, pub TEXT, t INTEGER, g TEXT, ts REAL, PRIMARY KEY(uid, dev));
CREATE TRIGGER IF NOT EXISTS dwk_del AFTER DELETE ON dkey BEGIN DELETE FROM dwk WHERE uid=OLD.uid AND dev=OLD.dev; END;
CREATE TABLE IF NOT EXISTS dmwait(a TEXT, b TEXT, ts REAL, PRIMARY KEY(a, b));
CREATE TABLE IF NOT EXISTS react(msg INTEGER, uid TEXT, e TEXT, ts REAL, PRIMARY KEY(msg, uid));
CREATE TABLE IF NOT EXISTS urgent(msg INTEGER PRIMARY KEY, who TEXT, by TEXT, ts REAL, step INTEGER, next REAL, seen REAL, up TEXT);
CREATE TABLE IF NOT EXISTS prefs(uid TEXT PRIMARY KEY, j TEXT);
CREATE TABLE IF NOT EXISTS question(msg INTEGER PRIMARY KEY, by TEXT, who TEXT, ts REAL, next REAL, up TEXT, done REAL, done_by TEXT);
CREATE TABLE IF NOT EXISTS push(ep TEXT PRIMARY KEY, uid TEXT, p TEXT, a TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS box(uid TEXT PRIMARY KEY, n INTEGER, ts REAL);
CREATE TABLE IF NOT EXISTS review(key TEXT, rnd INTEGER, state TEXT, by TEXT, ts REAL, why TEXT, done REAL, PRIMARY KEY(key, rnd));
CREATE TABLE IF NOT EXISTS rvmeta(k TEXT PRIMARY KEY, v TEXT);
""")
    cols = [r[1] for r in con.execute("PRAGMA table_info(conv)")]
    for col, typ in (("strict", "INTEGER"), ("arch", "REAL"), ("arch_by", "TEXT")):     # strict: a base made before 0.50.0; arch: before 0.99.45
        if col not in cols:
            try:
                con.execute(f"ALTER TABLE conv ADD COLUMN {col} {typ}")
            except sqlite3.OperationalError:
                pass
    if new:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    try:
        _READY[path] = os.stat(path).st_ino
    except OSError:
        pass
    return at_rest.attach(con, at_rest.CHAT)


def _h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:12]


def _ins(n):
    return ",".join("?" * n)


def _drop(cfg, con, ids):
    """Delete messages together with their files (the files leave the disk at once)."""
    ids = [int(i) for i in ids]
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        q = _ins(len(part))
        for (fid,) in con.execute(f"SELECT fid FROM att WHERE msg IN ({q})", part).fetchall():   # nosec B608 — only «?» marks
            try:
                os.remove(os.path.join(files_dir(cfg), fid))
            except OSError:
                pass
        con.execute(f"DELETE FROM att WHERE msg IN ({q})", part)   # nosec B608
        con.execute(f"DELETE FROM react WHERE msg IN ({q})", part)   # nosec B608
        con.execute(f"DELETE FROM urgent WHERE msg IN ({q})", part)   # nosec B608
        con.execute(f"DELETE FROM question WHERE msg IN ({q})", part)   # nosec B608
        con.execute(f"DELETE FROM msg WHERE id IN ({q})", part)    # nosec B608
    return len(ids)


def _write_file(cfg, data):
    fid = secrets.token_hex(16)
    os.makedirs(files_dir(cfg), mode=0o700, exist_ok=True)
    at_rest.write_new(os.path.join(files_dir(cfg), fid), data)   # 1.1.8: encrypted on disk
    return fid


# ---------------------------------------------------------------- people and the chain
def people(cfg):
    """{id: person} — channels.people with chat: true (plus role, team, reports_to)."""
    if not enabled(cfg):
        return {}
    base = C._people(cfg)
    memo = getattr(C._REQ, "memo", None)              # 0.69.2: one page request — built once, not once per person told
    hit = memo.get(("tc", id(cfg))) if memo is not None else None
    if hit and hit[0] is base:
        return dict(hit[1])                           # the people themselves are read, never changed, by the callers
    raw = C.ccfg(cfg)["people"] or {}
    out = {}
    for pid, u in C.people(cfg).items():
        b = dict(raw.get(pid) or raw.get(_raw_key(raw, pid)) or {})
        if b.get("chat") is not True or not PID_RX.match(pid):
            continue
        r = "boss" if (u.get("manager") or b.get("role") == "boss") else (b.get("role") if b.get("role") in ROLES else "worker")
        out[pid] = dict(u, role=r, team=str(b.get("team") or "")[:60], reports_to=str(b.get("reports_to") or ""),
                        also=[str(t)[:60] for t in (b.get("also") or []) if str(t or "").strip()][:30],
                        accountant=r != "boss" and b.get("accountant") is True, team_chat=b.get("team_chat") is True,
                        guest=_guest_list(b) if r == "worker" else None)   # 0.87: a guest of one vehicle (scripts/sites.py)
    if memo is not None:
        memo[("tc", id(cfg))] = (base, {k: dict(v) for k, v in out.items()})
    return out


def role_label(cfg, u):
    """0.49: the accountant (accountant: true) is shown as «Accountant», everyone else by their role."""
    t = tx(cfg)["roles"]
    if is_guest(u):
        return t["guest"]
    return t["acct"] if (u or {}).get("accountant") else t.get((u or {}).get("role"), t["worker"])


def _raw_key(raw, pid):
    return next((k for k in raw if str(k) == pid), pid)


def is_boss(u):
    return (u or {}).get("role") == "boss"


def _guest_list(b):
    """0.87: `guest: [site id, …]` of a person → the list of ids, or None when the person is not a guest.
    An empty list is still a guest: taken off the last vehicle, the person does not become a member of the company."""
    g = (b or {}).get("guest")
    if not isinstance(g, list):
        return None
    return [int(x) for x in g if isinstance(x, int) or (isinstance(x, str) and x.isdigit())][:50]


def is_guest(u):
    """0.87: a guest of a vehicle (a workshop): sees only the passport of that vehicle and private messages with the
    manager and the people above them — no team conversations, no «Whole team», no tasks, no other page."""
    return isinstance((u or {}).get("guest"), list)


def chain(cfg, pid, P=None):
    """Everyone above the person along reports_to (without the person)."""
    P = P if P is not None else people(cfg)
    out, cur = [], pid
    for _ in range(12):
        nxt = (P.get(cur) or {}).get("reports_to")
        if not nxt or nxt in out or nxt == pid or nxt not in P:
            break
        out.append(nxt)
        cur = nxt
    return out


def teams_of(u):
    """The crews / nodes of a person: their own «team» and the extra ones in «also» (scripts/team.py nodes)."""
    return [t for t in [(u or {}).get("team")] + list((u or {}).get("also") or []) if t]


def in_team(u, team):
    return bool(team) and team in teams_of(u)


def first_name(u, pid=""):
    return (str((u or {}).get("name") or pid).split() or [pid])[0][:30]


def _name(cfg, pid):
    return first_name(C.person(cfg, pid), pid)


def can_dm(cfg, a, b, P=None):
    """0.98: everyone in the company's chat may write to everyone privately. A guest — as before, only upward.
    `channels.chat.private: near` brings the earlier rule back (the manager, the chain above, the same crew)."""
    P = P if P is not None else people(cfg)
    if a == b or a not in P or b not in P:
        return False
    if is_guest(P[a]) or is_guest(P[b]) or str((C.ccfg(cfg).get("chat") or {}).get("private") or "all") == "near":
        return near(cfg, a, b, P)
    return True


def near(cfg, a, b, P=None):
    """The manager, one's own chain, one's own crew — whom a task may be given to (and the private rule before 0.98)."""
    P = P if P is not None else people(cfg)
    if a == b or a not in P or b not in P:
        return False
    if is_boss(P[a]) or is_boss(P[b]):
        return True
    if b in chain(cfg, a, P) or a in chain(cfg, b, P):
        return True
    if is_guest(P[a]) or is_guest(P[b]):                  # 0.87: a guest writes only to the manager and those above them
        return False
    return bool(set(teams_of(P[a])) & set(teams_of(P[b])))


def gone(cv, P):
    """0.99.45: a private conversation or one about a task whose person is no longer in the team chat (switched off, taken
    out). It is closed for everyone — also for the one who stayed — and waits in the manager's «Archive of conversations»."""
    if cv.get("kind") == "dm":
        return cv.get("a") not in P or cv.get("b") not in P
    if cv.get("kind") == "task":
        return cv.get("a") not in P
    return False


def can_see(cfg, pid, cv, P=None):
    P = P if P is not None else people(cfg)
    if pid not in P or not cv:
        return False
    if cv.get("arch") or gone(cv, P):                     # 0.99.45: in the archive — nobody reads or writes there
        return False
    u = P[pid]
    if is_guest(u):                                       # 0.87: a guest — private messages only
        return cv["kind"] == "dm" and pid in (cv["a"], cv["b"])
    if cv["kind"] == "all":                               # 0.49: the accountant is not in «Whole team» unless team_chat: true
        return not (u.get("accountant") and not u.get("team_chat"))
    if cv["kind"] == "dm":
        return pid in (cv["a"], cv["b"])
    if is_boss(u):
        return True
    if cv["kind"] == "team":
        return in_team(u, cv["team"]) or pid in _team_above(cfg, cv["team"], P)
    if cv["kind"] == "task":
        return pid == cv["a"] or pid in chain(cfg, cv["a"], P)
    return False


def _team_above(cfg, team, P):
    """Everyone above the people of a crew (along reports_to). 0.69.2: once per page request, not once per person asked."""
    memo = getattr(C._REQ, "memo", None)
    k = ("ta", id(cfg))
    if memo is not None and k in memo:
        return memo[k].get(team, set())
    allt = {}                                             # every crew at once: one walk along reports_to per person
    for i, x in P.items():
        for t in teams_of(x):
            allt.setdefault(t, set()).update(chain(cfg, i, P))
    if memo is not None:
        memo[k] = allt
    return allt.get(team, set())


def members(cfg, cv):
    P = people(cfg)
    if cv and cv["kind"] == "team":                       # 0.69.2: the same answer as can_see, without asking every person about
        inside = {i for i, x in P.items() if in_team(x, cv["team"])}     # every other person (250 people — 60 000 steps)
        above = _team_above(cfg, cv["team"], P)
        return [i for i, x in P.items() if (is_boss(x) or i in inside or i in above) and not is_guest(x)]
    return [i for i in P if can_see(cfg, i, cv, P)]


# ---------------------------------------------------------------- conversations
def _ensure(con, cid, kind, title, team="", a="", b="", task=""):
    con.execute("INSERT OR IGNORE INTO conv(id,kind,title,team,a,b,task,created) VALUES(?,?,?,?,?,?,?,?)",
                (cid, kind, title, team, a, b, task, time.time()))
    return dict(con.execute("SELECT * FROM conv WHERE id=?", (cid,)).fetchone())


def _unarch(con, cv):
    """0.99.45: «Write privately» / «Write about this task» again — the conversation comes back from the archive by itself."""
    if cv and cv.get("arch"):
        con.execute("UPDATE conv SET arch=NULL, arch_by=NULL WHERE id=?", (cv["id"],))
        cv = dict(cv, arch=None, arch_by=None)
    return cv


def sync(cfg):
    """«Whole team» and one conversation per crew / department appear by themselves; the empty conversation of a
    group that is gone is removed (one with messages stays — only the manager archives it)."""
    with _L:
        con = _db(cfg)
        try:
            _ensure(con, "all", "all", "")
            live = {t for u in people(cfg).values() for t in teams_of(u)} | _made_nodes(cfg)
            for t in sorted(live):
                _ensure(con, "t-" + _h("team|" + t), "team", t, team=t)
            for cid, team in con.execute("SELECT id, team FROM conv WHERE kind='team'").fetchall():
                # a group that is no longer in the team and has not a single message: the empty conversation goes
                if team not in live and not con.execute("SELECT 1 FROM msg WHERE conv=? LIMIT 1", (cid,)).fetchone():
                    con.execute("DELETE FROM seen WHERE conv=?", (cid,))
                    con.execute("DELETE FROM conv WHERE id=?", (cid,))
        finally:
            con.close()


def fresh(cfg, pid):
    """A person has just been added: what is already written in the shared conversations («Whole team», their groups)
    is not «new» for them. Only a starting point is kept (the last message at this moment); «seen» marks are not
    touched, so nobody is shown as having read what they have not. → how many conversations."""
    if pid not in people(cfg):
        return 0
    sync(cfg)
    n = 0
    with _L:
        con = _db(cfg)
        try:
            for r in con.execute("SELECT * FROM conv WHERE kind IN ('all','team')").fetchall():
                cv = dict(r)
                if not can_see(cfg, pid, cv):
                    continue
                m = con.execute("SELECT MAX(id) FROM msg WHERE conv=?", (cv["id"],)).fetchone()[0]
                if m:
                    con.execute("INSERT OR REPLACE INTO joined(uid,conv,mid) VALUES(?,?,?)", (pid, cv["id"], m))
                    n += 1
        finally:
            con.close()
    return n


def rename_team(cfg, old, new):
    """A node got a new name (scripts/team.py): its conversation keeps the history, the people and what they have read."""
    a, b = "t-" + _h("team|" + old), "t-" + _h("team|" + new)
    with _L:
        con = _db(cfg)
        try:
            row = con.execute("SELECT * FROM conv WHERE id=?", (a,)).fetchone()
            if not row:
                return False
            if a == b:
                con.execute("UPDATE conv SET title=?, team=? WHERE id=?", (new, new, a))
                con.commit()
                return True
            if con.execute("SELECT 1 FROM msg WHERE conv=? LIMIT 1", (b,)).fetchone():
                return False                              # a conversation under the new name already has messages: both stay
            con.execute("DELETE FROM conv WHERE id=?", (b,))
            r = dict(row, id=b, title=new, team=new)
            cols = list(r)
            con.execute(f"INSERT INTO conv({','.join(cols)}) VALUES({','.join('?' * len(cols))})",   # nosec B608 — the table's own column names
                        [r[c] for c in cols])
            con.execute("UPDATE msg SET conv=? WHERE conv=?", (b, a))
            con.execute("UPDATE dellog SET conv=? WHERE conv=?", (b, a))
            con.execute("UPDATE task SET conv=? WHERE conv=?", (b, a))
            con.execute("DELETE FROM seen WHERE conv=?", (b,))
            con.execute("UPDATE seen SET conv=? WHERE conv=?", (b, a))
            con.execute("DELETE FROM conv WHERE id=?", (a,))
            con.commit()
            return True
        finally:
            con.close()


def _made_nodes(cfg):
    """Nodes made with «＋ New node» (scripts/team.py): their conversation is there from the start, before anyone joins."""
    try:
        import team
        gone = team.crews_archived(cfg)
        return {k for k in team.nodes_load(cfg) if k.lower() not in gone}
    except Exception:  # noqa: BLE001 — the chat opens without them
        return set()


def conv(cfg, cid):
    if not CID_RX.match(str(cid or "")):
        return None
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT * FROM conv WHERE id=?", (cid,)).fetchone()
            return dict(r) if r else None
        finally:
            con.close()


def open_dm(cfg, a, b):
    if not can_dm(cfg, a, b):
        return None
    x, y = sorted((a, b))
    with _L:
        con = _db(cfg)
        try:
            return _unarch(con, _ensure(con, "d-" + _h(f"dm|{x}|{y}"), "dm", "", a=x, b=y))
        finally:
            con.close()


def open_task(cfg, pid, task_key, title):
    """A conversation about a task (kind:key from the person's feed). One per task and person who opened it."""
    if pid not in people(cfg) or not TASK_RX.match(str(task_key or "")):
        return None
    title = re.sub(r"\s+", " ", str(title or ""))[:90] or task_key
    with _L:
        con = _db(cfg)
        try:
            return _unarch(con, _ensure(con, "k-" + _h(f"task|{pid}|{task_key}"), "task", title, a=pid, task=task_key))
        finally:
            con.close()


def title_for(cfg, cv, pid):
    if cv["kind"] == "dm":
        return "👤 " + _name(cfg, cv["b"] if pid == cv["a"] else cv["a"])
    if cv["kind"] == "all":
        return "👥 " + tx(cfg)["all"]
    return {"team": "🛠 ", "task": "📌 "}.get(cv["kind"], "") + cv["title"]


def list_for(cfg, pid):
    """The person's conversations: the last message, unread count. Fresh ones first."""
    sync(cfg)
    purge(cfg)
    t = tx(cfg)
    P = people(cfg)
    with _L:
        con = _db(cfg)
        try:
            out, pf = [], _prefs(con, pid)
            gone = _crews_put_away(cfg, P)
            for r in con.execute("SELECT * FROM conv").fetchall():
                cv = dict(r)
                if not can_see(cfg, pid, cv, P):
                    continue
                if cv["kind"] == "team" and str(cv["team"]).lower() in gone:
                    continue                                     # 0.99.18: a crew in the archive — its conversation leaves the list, nothing is erased
                last = con.execute("SELECT id, uid, ts, text, kind FROM msg WHERE conv=? ORDER BY id DESC LIMIT 1", (cv["id"],)).fetchone()
                seen = con.execute("SELECT last FROM seen WHERE uid=? AND conv=?", (pid, cv["id"])).fetchone()
                jn = con.execute("SELECT mid FROM joined WHERE uid=? AND conv=?", (pid, cv["id"])).fetchone()
                if jn and jn[0] > (seen[0] if seen else 0):
                    seen = (jn[0],)                              # written before the person was added — not «new» for them
                unread = con.execute("SELECT COUNT(*) FROM msg WHERE conv=? AND id>? AND uid<>?", (cv["id"], seen[0] if seen else 0, pid)).fetchone()[0]
                if cv["kind"] in ("dm", "task") and not last:
                    continue                                     # empty private / task conversations do not litter the list
                line = ""
                if last:
                    line = _name(cfg, last["uid"]) + ": " + (t["enc_last"] if cv["kind"] == "dm" else (last["text"][:80] or "📎"))
                n = unread if not pf else _n_unread(con, pid, cv, seen[0] if seen else 0, pf, P)     # 0.48: by the person's own settings
                out.append({"id": cv["id"], "kind": cv["kind"], "peer": (cv["b"] if pid == cv["a"] else cv["a"]) if cv["kind"] == "dm" else "", "title": title_for(cfg, cv, pid), "unread": unread, "n": n, "mute": cv["id"] in (pf.get("mute") or []),
                            "ts": last["ts"] if last else cv["created"], "last": line})
            out.sort(key=lambda x: (x["kind"] != "all", -x["ts"]))
            return out
        finally:
            con.close()


def _crews_put_away(cfg, P):
    """0.99.18: names (lower case) of the crews put into the archive on the desk that nobody belongs to now. A crew with
    people again — on the desk or in config.yaml — is shown as before."""
    try:
        import team
        gone = team.crews_archived(cfg)
    except Exception:
        return set()
    return gone - {str(t).lower() for x in P.values() for t in teams_of(x)} if gone else gone


def unread_total(cfg, pid):
    """How many new ones — by the person's own settings (muted conversations and filtered roles are not counted)."""
    try:
        return sum(x["n"] for x in list_for(cfg, pid))
    except (sqlite3.Error, OSError):
        return 0


def contacts(cfg, pid):
    P = people(cfg)
    return sorted(((i, first_name(u, i), role_label(cfg, u), u["team"]) for i, u in P.items() if can_dm(cfg, pid, i, P)),
                  key=lambda x: (ROLES.index(P[x[0]]["role"]), x[1]))


# ---------------------------------------------------------------- messages
def _clean(text, n):
    s = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    import lookalike                     # 0.68: one list of invisible characters for every place (zero-width too)
    s = lookalike.clean(s).replace("\t", " ")
    return re.sub(r"\n{4,}", "\n\n\n", s).strip()[:n]


def _rate_ok(cfg, pid, per_min):
    now, k = time.time(), (home(cfg), pid)
    with _L:
        lst = [x for x in _RATE.get(k, []) if now - x < 60]
        if len(lst) >= per_min:
            _RATE[k] = lst
            return False
        lst.append(now)
        _RATE[k] = lst
        return True


def _reply_id(con, cid, reply_to):
    try:
        rt = int(reply_to) if reply_to else None
    except (TypeError, ValueError):
        return None
    return rt if rt and con.execute("SELECT 1 FROM msg WHERE id=? AND conv=?", (rt, cid)).fetchone() else None


def post(cfg, pid, cid, text, reply_to=None):
    """→ (message id, '') or (None, the reason)."""
    s, t, cv = scfg(cfg), tx(cfg), conv(cfg, cid)
    if not cv or not can_see(cfg, pid, cv):
        return None, t["no_access"]
    if cv["kind"] == "dm":
        return None, t["dm_plain"]
    body = _clean(text, s["max_len"])
    if not body:
        return None, t["empty_msg"]
    if not _rate_ok(cfg, pid, s["per_min"]):
        return None, t["too_often"]
    if not _rate_ok(cfg, "conv:" + cid, s["conv_per_min"]):        # 0.55.2: a whole crew writing at once does not drown a conversation
        return None, t["conv_busy"]
    with _L:
        con = _db(cfg)
        try:
            rt = _reply_id(con, cid, reply_to)
            mid = con.execute("INSERT INTO msg(conv,uid,ts,text,reply_to) VALUES(?,?,?,?,?)", (cid, pid, time.time(), body, rt)).lastrowid
            con.execute("INSERT OR REPLACE INTO seen(uid,conv,last) VALUES(?,?,?)", (pid, cid, mid))
        finally:
            con.close()
    for r in members(cfg, cv):
        if r != pid:
            _push(cfg, r, cid, by=pid)
    _answered(cfg, pid, rt)
    return mid, ""


def messages(cfg, pid, cid, after=0, limit=200):
    cv = conv(cfg, cid)
    P = people(cfg)
    if not cv or not can_see(cfg, pid, cv, P):
        return None
    t = tx(cfg)
    try:
        after = int(after or 0)
    except (TypeError, ValueError):
        after = 0
    with _L:
        con = _db(cfg)
        try:
            rows = [dict(r) for r in con.execute("SELECT id, uid, ts, text, reply_to, fwd, kind FROM msg WHERE conv=? AND id>? ORDER BY id DESC LIMIT ?",
                                                  (cid, after, limit))][::-1]
            quote = {}
            for i in {r["reply_to"] for r in rows if r["reply_to"]}:
                q = con.execute("SELECT uid, text, kind FROM msg WHERE id=?", (i,)).fetchone()
                quote[i] = (_name(cfg, q["uid"]) + ": " + (t["enc_msg"] if q["kind"] == "e2e" else q["text"][:90])) if q else t["deleted"]
            if rows:
                con.execute("INSERT INTO seen(uid,conv,last) VALUES(?,?,?) ON CONFLICT(uid,conv) DO UPDATE SET last=MAX(last, excluded.last)",
                            (pid, cid, rows[-1]["id"]))
            boss = is_boss(P.get(pid))
            atts = {}
            if rows:
                for a in con.execute(f"SELECT fid, msg, name, mime, size FROM att WHERE msg IN ({_ins(len(rows))})", [r["id"] for r in rows]):   # nosec B608
                    atts.setdefault(a["msg"], []).append({"f": a["fid"], "name": a["name"], "mime": a["mime"], "size": a["size"]})
            st = task_status(cfg, con, cid)
            dm = {}                                                # 0.95: whose name leads to a private conversation
            if cv["kind"] != "dm":
                dm = {a: a != pid and can_dm(cfg, pid, a, P) for a in {r["uid"] for r in rows if r["kind"] != "sys"}}
            return [{"id": r["id"], "me": r["uid"] == pid, "who": _name(cfg, r["uid"]), "dm": r["uid"] if dm.get(r["uid"]) else "",
                     "role": role_label(cfg, P[r["uid"]]) if r["uid"] in P else "",
                     "t": datetime.datetime.fromtimestamp(r["ts"]).strftime("%d.%m %H:%M"), "text": "" if r["kind"] == "e2e" else r["text"],
                     "e2e": _env(r["text"]) if r["kind"] == "e2e" else None, "sys": r["kind"] == "sys",
                     "q": quote.get(r["reply_to"], ""), "del": r["kind"] != "sys" and (r["uid"] == pid or (boss and cv["kind"] != "dm")),
                     "att": atts.get(r["id"], []), "fwd": r.get("fwd") or "", "task": st.get(r["id"], "")} for r in rows]
        finally:
            con.close()


def alive_ids(cfg, pid, cid, ids):
    """Which of the shown messages still exist (so a deleted one disappears for the others too)."""
    cv = conv(cfg, cid)
    if not cv or not can_see(cfg, pid, cv):
        return []
    ids = [int(x) for x in ids if str(x).isdigit()][:300]
    if not ids:
        return []
    with _L:
        con = _db(cfg)
        try:
            return [r[0] for r in con.execute(f"SELECT id FROM msg WHERE conv=? AND id IN ({_ins(len(ids))})", (cid, *ids))]   # nosec B608
        finally:
            con.close()


# ---------------------------------------------------------------- files, forwarding, a task from a message
def sniff(data):
    """The type comes from the content, never from the name. Only jpg / png / pdf and a voice recording (0.48)."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[4:8] == b"ftyp" and data[8:12] not in NOT_VOICE:
        return "audio/mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm"
    if data[:4] == b"OggS":
        return "audio/ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":       # 0.81.2: the page's own recording, when the phone's recorder gives an empty file
        return "audio/wav"
    return ""


def strip_jpeg(data):
    """Cut APP1–15 (EXIF with the location, XMP…) and comments; the picture itself is untouched."""
    if data[:2] != b"\xff\xd8":
        return data
    out, i, n = [b"\xff\xd8"], 2, len(data)
    while i + 4 <= n and data[i] == 0xFF:
        m = data[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0xDA, 0xD9):
            out.append(data[i:])
            return b"".join(out)
        ln = int.from_bytes(data[i + 2:i + 4], "big")
        if ln < 2 or i + 2 + ln > n:
            return data
        if not ((0xE1 <= m <= 0xEF) or m == 0xFE):       # APP0 (JFIF) stays, APP1–15 and COM do not
            out.append(data[i:i + 2 + ln])
        i += 2 + ln
    return data


def strip_png(data):
    out, i, n = [data[:8]], 8, len(data)
    while i + 12 <= n:
        ln = int.from_bytes(data[i:i + 4], "big")
        typ = data[i + 4:i + 8]
        end = i + 12 + ln
        if end > n:
            return data
        if typ in PNG_KEEP:
            out.append(data[i:end])
        i = end
        if typ == b"IEND":
            break
    return b"".join(out)


def _safe_name(cfg, name, mime):
    base = re.sub(r"[^\w\-. ()]+", "_", os.path.basename(str(name or "")))[:60].strip(" .") or tx(cfg)["file"]
    ext = MIMES[mime]
    return base if base.lower().endswith(ext) or (mime == "image/jpeg" and base.lower().endswith(".jpeg")) else base + ext


def _room(cfg, pid, n):
    """'' or why a file of n bytes is not taken: the person's files today (all conversations, sealed ones too) would pass
    channels.chat.day_mb, or the disk would keep less than min_free_gb. Before, 50 people × 20 files × 15 MB a minute could
    fill the disk — and then mail, backups and everything else on the computer stop too."""
    s, t = scfg(cfg), tx(cfg)
    try:
        import shutil
        os.makedirs(home(cfg), mode=0o700, exist_ok=True)
        if shutil.disk_usage(home(cfg)).free - n < s["min_free_gb"] * 1024 ** 3:
            return t["disk_full"]
    except OSError:
        pass
    with _L:
        con = _db(cfg)
        try:
            used = con.execute("SELECT COALESCE(SUM(a.size),0) FROM att a JOIN msg m ON a.msg=m.id WHERE m.uid=? AND m.ts>?",
                               (pid, time.time() - 86400)).fetchone()[0]
        finally:
            con.close()
    return t["day_full"].format(mb=f"{s['day_mb']:g}") if used + n > s["day_mb"] * 1048576 else ""


def upload(cfg, pid, cid, data, name, caption, env=None):
    """A file into a conversation → (message id, '') or (None, the reason). Private — only sealed (env is the envelope)."""
    s, t, cv = scfg(cfg), tx(cfg), conv(cfg, cid)
    if not cv or not can_see(cfg, pid, cv):
        return None, t["no_access"]
    room = _room(cfg, pid, len(data or b""))                 # 0.55.2: a daily amount per person and free space on the disk
    if room:
        return None, room
    if cv["kind"] == "dm" or env is not None:
        if cv["kind"] != "dm" or env is None:
            return None, t["dm_plain"]
        return _e2e_store(cfg, pid, cv, env, data=data)
    if not data:
        return None, t["empty_file"]
    if len(data) > s["max_mb"] * 1048576:
        return None, t["too_big"].format(mb=f"{s['max_mb']:g}")
    mime = sniff(data)
    if not mime:
        return None, t["bad_type"]
    if mime.startswith("audio/") and len(data) > VOICE_MB * 1048576:
        return None, t["voice_long"]
    data = strip_jpeg(data) if mime == "image/jpeg" else strip_png(data) if mime == "image/png" else data
    if not _rate_ok(cfg, pid, s["per_min"]):
        return None, t["too_often"]
    fid = _write_file(cfg, data)
    with _L:
        con = _db(cfg)
        try:
            mid = con.execute("INSERT INTO msg(conv,uid,ts,text,kind) VALUES(?,?,?,?,?)", (cid, pid, time.time(), _clean(caption, s["max_len"]), "file")).lastrowid
            con.execute("INSERT INTO att VALUES(?,?,?,?,?)", (fid, mid, _safe_name(cfg, name, mime), mime, len(data)))
            con.execute("INSERT OR REPLACE INTO seen(uid,conv,last) VALUES(?,?,?)", (pid, cid, mid))
        finally:
            con.close()
    for r in members(cfg, cv):
        if r != pid:
            _push(cfg, r, cid, by=pid)
    return mid, ""


def file_get(cfg, pid, fid):
    """→ (path, mime, name) — only for a person who sees the conversation of this file."""
    if not FID_RX.match(str(fid or "")):
        return None
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT a.fid, a.name, a.mime, m.conv FROM att a JOIN msg m ON m.id=a.msg WHERE a.fid=?", (fid,)).fetchone()
            if not r:
                return None
            cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
        finally:
            con.close()
    if not can_see(cfg, pid, cv):
        return None
    fp = os.path.join(files_dir(cfg), r["fid"])     # the name comes from the base, never from the request: the request only chooses a row
    return (fp, r["mime"], r["name"]) if os.path.isfile(fp) else None


def targets(cfg, pid):
    """Where a message can be forwarded / who can be given a task."""
    return {"convs": [{"id": x["id"], "title": x["title"]} for x in list_for(cfg, pid)],
            "people": [{"uid": i, "name": n, "role": r} for i, n, r, _ in contacts(cfg, pid)]}


def forward(cfg, pid, mid, to_cid):
    """Forward a message (with its files) into another conversation. Who wrote it and where stays visible."""
    s, t, dst = scfg(cfg), tx(cfg), conv(cfg, to_cid)
    if not dst or not can_see(cfg, pid, dst):
        return None, t["no_access"]
    if dst["kind"] == "dm":
        return None, t["fwd_dm"]
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT * FROM msg WHERE id=?", (int(mid),)).fetchone()
            if not r:
                return None, t["gone"]
            src = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
            if not can_see(cfg, pid, src):
                return None, t["no_access"]
            if r["kind"] in ("e2e", "sys"):
                return None, t["fwd_e2e"]
            if not _rate_ok(cfg, pid, s["per_min"]):
                return None, t["too_often"]
            fwd = (r["fwd"] or f"{_name(cfg, r['uid'])} · {title_for(cfg, src, pid)}")[:120]
            nid = con.execute("INSERT INTO msg(conv,uid,ts,text,kind,fwd) VALUES(?,?,?,?,?,?)", (to_cid, pid, time.time(), r["text"], r["kind"], fwd)).lastrowid
            for a in con.execute("SELECT * FROM att WHERE msg=?", (int(mid),)).fetchall():
                try:
                    data = at_rest.read_file(os.path.join(files_dir(cfg), a["fid"]))
                    if data is None:
                        continue
                    fid = _write_file(cfg, data)
                except OSError:
                    continue
                con.execute("INSERT INTO att VALUES(?,?,?,?,?)", (fid, nid, a["name"], a["mime"], a["size"]))
            con.execute("INSERT OR REPLACE INTO seen(uid,conv,last) VALUES(?,?,?)", (pid, to_cid, nid))
        finally:
            con.close()
    for x in members(cfg, dst):
        if x != pid:
            _push(cfg, x, to_cid, by=pid)
    return nid, ""


def _send_task(cfg, who, text, key, labels=None):
    """The task goes to the person's feed (their page always shows it) and to their channel: push, a summary letter, or
    Telegram for the manager. Buttons «fk:chat:<key>:y|n» — a press lands in data/task_actions.jsonl like any other.
    labels (0.99.16): other words on the two buttons — «✅ Accepted» / «↩ Redo» of a review."""
    t = tx(cfg)
    u = C.people(cfg)[who]
    y, n = labels or (t["yes"], t["no"])
    btns = [[y, f"fk:chat:{key}:y"], [n, f"fk:chat:{key}:n"]]
    p = C.paths(cfg)
    C._append(p["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "person": who, "text": text[:3900], "buttons": btns})
    out = cfg.get("_outbox")
    if u["channel"] == "email" and u["email"]:
        C._append(p["queue"], {"person": who, "text": text[:3900], "buttons": btns})
    if u["channel"] == "telegram" and u["manager"] and not out:
        def go():
            import task_notice
            task_notice._telegram(cfg, text, [[{"text": lab, "callback_data": d} for lab, d in btns]])
        threading.Thread(target=go, daemon=True).start()
        return
    _push(cfg, who, "task:" + key)


def make_task(cfg, pid, mid, who, due):
    """«Make it a task»: the person gets a task in their channel (✅ / ⛔); the conversation shows a line and the status."""
    t, P = tx(cfg), people(cfg)
    if who not in P or not (who == pid or near(cfg, pid, who, P)):      # 0.98: a task — still only one's own chain and crew
        return None, t["no_assign"]
    due = due if due in ("today", "tomorrow") else ""
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT * FROM msg WHERE id=?", (int(mid),)).fetchone()
            if not r:
                return None, t["gone"]
            cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
            if not can_see(cfg, pid, cv, P):
                return None, t["no_access"]
            if r["kind"] in ("e2e", "sys"):
                return None, t["task_e2e"]
            if con.execute("SELECT 1 FROM task WHERE msg=? AND who=?", (int(mid), who)).fetchone():
                return None, t["task_dup"]
            natt = con.execute("SELECT COUNT(*) FROM att WHERE msg=?", (int(mid),)).fetchone()[0]
            key = "c-" + secrets.token_hex(5)
            day = {"today": datetime.date.today(), "tomorrow": datetime.date.today() + datetime.timedelta(days=1)}.get(due)
            con.execute("INSERT INTO task VALUES(?,?,?,?,?,?,?)", (key, cv["id"], int(mid), pid, who, day.isoformat() if day else "", time.time()))
        finally:
            con.close()
    when = t["due"].format(w=t[due], d=f"{day:%d.%m}") if day else ""
    text = (t["task_from"].format(n=first_name(P[pid], pid)) + when + "\n" + ((r["text"] or "")[:300] or t["see_file"])
            + ("\n" + t["files"].format(n=natt) if natt else "") + "\n" + t["discuss"])
    _send_task(cfg, who, text, key)
    if not quiet(cfg, who):
        tg_call(cfg, who, "d")           # 0.57
    post(cfg, pid, cv["id"], t["assigned"].format(n=first_name(P[who], who)) + when, reply_to=mid)
    return key, ""


def task_status(cfg, con, cid):
    """{message id: «📌 Jānis · due 29.11 · ✅ done 14:10»} for the tasks of this conversation."""
    rows = con.execute("SELECT * FROM task WHERE conv=?", (cid,)).fetchall()
    if not rows:
        return {}
    t, ans, out = tx(cfg), C.answered(cfg), {}
    for k in rows:
        a = ans.get(("chat", k["key"])) or {}
        st = {"y": t["st_y"], "n": t["st_n"]}.get(a.get("ans"))
        if not st:   # 0.99.66: the person pressed «👁 Seen» on the task given to them
            s = con.execute("SELECT ts FROM taskseen WHERE key=?", (k["key"],)).fetchone()
            st = t["st_seen"].format(t=_hm(s[0])) if s else None
        if not st:   # 0.57: did the person open the task on their page?
            o = con.execute("SELECT ts FROM opened WHERE k=? AND uid=?", ("chat:" + k["key"], k["who"])).fetchone()
            st = t["st_open"].format(t=_hm(o[0])) if o else t["st_new"]
        when = f" {str(a['ts'])[11:16]}" if a.get("ans") in ("y", "n") and a.get("ts") else ""
        line = f"📌 {_name(cfg, k['who'])}" + (t["due_s"].format(d=f"{k['due'][8:10]}.{k['due'][5:7]}") if k["due"] else "") + f" · {st}{when}"
        line += rv_line(cfg, con, k["key"])                                     # 0.99.16: the review of the work
        out[k["msg"]] = (out[k["msg"]] + "\n" if k["msg"] in out else "") + line
    return out


def mark_opened(cfg, pid, items):
    """0.57: the person page showed these open tasks — the first time of each is kept (k = kind:key, no text, 90 days)."""
    ks = []
    for it in items or []:
        b = C.parse((it.get("buttons") or [[None, ""]])[0][1])
        if b:
            ks.append(f"{b[0]}:{b[1]}")
    if not ks:
        return 0
    with _L:
        con = _db(cfg)
        try:
            now = time.time()
            con.execute("DELETE FROM opened WHERE ts<?", (now - 90 * 86400,))
            con.execute("DELETE FROM taskseen WHERE ts<?", (now - 90 * 86400,))   # 0.99.66
            return sum(con.execute("INSERT OR IGNORE INTO opened(k,uid,ts) VALUES(?,?,?)", (k, pid, now)).rowcount for k in ks)
        finally:
            con.close()


def seen_state(cfg, pid, cid, last_n=30):
    """0.57: {message id: «👁 seen: Anna, Jānis» | «👁 seen by all»} — WORK conversations only (never a private one)."""
    P = people(cfg)
    cv = conv(cfg, cid)
    if not cv or cv["kind"] == "dm" or not can_see(cfg, pid, cv, P):
        return {}
    t, mem = tx(cfg), [m for m in members(cfg, cv) if m in P]
    with _L:
        con = _db(cfg)
        try:
            seen = {r["uid"]: r["last"] for r in con.execute("SELECT uid, last FROM seen WHERE conv=?", (cid,))}
            rows = con.execute("SELECT id, uid FROM msg WHERE conv=? AND kind<>'sys' ORDER BY id DESC LIMIT ?", (cid, last_n)).fetchall()
        finally:
            con.close()
    out = {}
    for r in rows:
        others = [m for m in mem if m != r["uid"]]
        who = [m for m in others if seen.get(m, 0) >= r["id"]]
        if who:
            out[str(r["id"])] = t["seen_all"] if len(who) == len(others) and len(others) > 1 else \
                t["seen_who"].format(n=", ".join(_name(cfg, m) for m in who[:6]) + (f" +{len(who) - 6}" if len(who) > 6 else ""))
    return out


def not_opened(cfg, now=None):
    """0.57: tasks from the chat the person has not opened within channels.chat.opened_wait_min (120) minutes of working time."""
    now = now or time.time()
    v = dict(qcfg(cfg))
    v["wait"] = int((C.ccfg(cfg).get("chat") or {}).get("opened_wait_min") or 120)
    ans = C.answered(cfg)
    with _L:
        con = _db(cfg)
        try:
            rows = [dict(r) for r in con.execute("SELECT t.key, t.who, t.created FROM task t LEFT JOIN opened o "
                                                 "ON o.k='chat:'||t.key AND o.uid=t.who WHERE o.k IS NULL")]
        finally:
            con.close()
    late = [r for r in rows if ("chat", r["key"]) not in ans and _due(r["created"], v) <= now
            and C.person(cfg, r["who"]) is not None]     # 0.99.28: a person no longer in the team (removed, a test one) is not counted
    return {"n": len(late), "who": sorted({_name(cfg, r["who"]) for r in late})}


def tg_chat(u):
    """0.57: the person's chat with the bot — channels.people.<id>.tg_chat, or a numeric worktime_who (joined with an invite)."""
    for x in ((u or {}).get("tg_chat"), (u or {}).get("worktime_who")):
        if x and str(x).lstrip("-").isdigit():
            return str(x)
    return ""


_TGC = {}
TG_SEND = None   # tests put a function here: (cfg, chat, text) → "" | error


def _tg_send(cfg, chat, text):
    if TG_SEND:
        return TG_SEND(cfg, chat, text)
    tg = cfg.get("telegram") or {}
    try:
        from bot.telegram_bot import Api, token_from
        Api(token_from(tg), timeout=20).call("sendMessage", chat_id=chat, text=text[:300], disable_web_page_preview=True, protect_content=True)
        return ""
    except Exception as e:  # noqa: BLE001
        return f"Telegram: {str(e)[:80]}"


def tg_call(cfg, pid, kind, now=None):
    """0.57: one line to the person's Telegram, only when they switched «Call in Telegram» on themselves. No text, no names,
    no links. Ordinary ones at most once in 90 s per person; questions, urgent and tasks — once in 20 s."""
    t = tx(cfg)
    if ("tg_" + kind) not in t:
        return ""
    chat = tg_chat(people(cfg).get(pid))
    if not chat or not prefs(cfg, pid).get("tg"):
        return ""
    now = now or time.time()
    with _L:
        if now - _TGC.get((home(cfg), pid, kind), 0) < (90 if kind == "m" else 20):
            return ""
        _TGC[(home(cfg), pid, kind)] = now
    text = t["tg_" + kind] + t["tg_tail"]
    if TG_SEND:
        return _tg_send(cfg, chat, text) or "ok"
    threading.Thread(target=lambda: _tg_send(cfg, chat, text), daemon=True).start()
    return "ok"


def task_conv(cfg, key):
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT conv FROM task WHERE key=?", (key,)).fetchone()
            return r[0] if r else None
        finally:
            con.close()


# ---------------------------------------------------------------- private conversations: end-to-end encryption
def _b64ok(x, n):
    return isinstance(x, str) and 0 < len(x) <= n and bool(B64_RX.match(x))


def _jwk_ok(j):
    return (isinstance(j, dict) and j.get("kty") == "EC" and j.get("crv") == "P-256" and "d" not in j
            and _b64ok(j.get("x"), 64) and _b64ok(j.get("y"), 64))


def _env(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def _sys(cfg, cid, pid, text):
    """A service line in a conversation (never the content of the talk)."""
    with _L:
        con = _db(cfg)
        try:
            return con.execute("INSERT INTO msg(conv,uid,ts,text,kind) VALUES(?,?,?,?,?)", (cid, pid, time.time(), text[:200], "sys")).lastrowid
        finally:
            con.close()


def register_key(cfg, pid, dev, pub, label):
    """A device's public key. The private key stays in the phone. No more than 5 devices per person."""
    t = tx(cfg)
    if pid not in people(cfg) or not DEV_RX.match(str(dev or "")) or not _jwk_ok(pub):
        return t["bad_key"]
    pj = json.dumps({"kty": "EC", "crv": "P-256", "x": pub["x"], "y": pub["y"]}, sort_keys=True)
    label = re.sub(r"[^\w .\-]", "", str(label or ""))[:30] or t["device"]
    with _L:
        con = _db(cfg)
        try:
            old = con.execute("SELECT pub FROM dkey WHERE uid=? AND dev=?", (pid, dev)).fetchone()
            if old:
                return "" if old[0] == pj else t["key_clash"]
            con.execute("INSERT INTO dkey VALUES(?,?,?,?,?)", (pid, dev, pj, label, time.time()))
            waiting = [r[0] for r in con.execute("SELECT a FROM dmwait WHERE b=?", (pid,))]     # those who wrote before the first key
            con.execute("DELETE FROM dmwait WHERE b=?", (pid,))
            for (d,) in con.execute("SELECT dev FROM dkey WHERE uid=? ORDER BY created DESC, rowid DESC", (pid,)).fetchall()[5:]:
                con.execute("DELETE FROM dkey WHERE uid=? AND dev=?", (pid, d))
            dms = [r[0] for r in con.execute("SELECT id FROM conv WHERE kind='dm' AND (a=? OR b=?)", (pid, pid))]
        finally:
            con.close()
    for cid in dms:
        _sys(cfg, cid, pid, t["new_dev"].format(n=_name(cfg, pid), l=label))
    for w in waiting:
        if w in people(cfg):
            x, y = sorted((w, pid))
            _notify(cfg, w, t["ready_line"].format(n=_name(cfg, pid)), kind="v", go="/m/chat/c?id=d-" + _h(f"dm|{x}|{y}"))
    return ""



def week_key(cfg, pid, d):
    """The changing key of a device: {dev, s, id, k, t, g}. s — the device's signing key (one for good), k — the key itself,
    t — its time, g — the signature. The senders' devices check the signature; this computer only passes it on. The old
    private key is erased by the phone `keep` days after the change. No «new device» line. → ({"id", "keep", "now"}, "")."""
    tr = tx(cfg)
    dev, s, k, i, t, g = (d.get(x) for x in ("dev", "s", "k", "id", "t", "g"))
    if (pid not in people(cfg) or not DEV_RX.match(str(dev or "")) or not _jwk_ok(s) or not _jwk_ok(k) or not WID_RX.match(str(i or ""))
            or type(t) is not int or not 0 < t < 2 ** 53 or not _b64ok(g, 100)):
        return None, tr["bad_key"]
    s, k = (json.dumps({"kty": "EC", "crv": "P-256", "x": x["x"], "y": x["y"]}, sort_keys=True) for x in (s, k))
    with _L:
        con = _db(cfg)
        try:
            if not con.execute("SELECT 1 FROM dkey WHERE uid=? AND dev=?", (pid, dev)).fetchone():
                return None, "nodev"                         # the page registers the device again
            old = con.execute("SELECT * FROM dwk WHERE uid=? AND dev=?", (pid, dev)).fetchone()
            if old and (old["s"] != s or (old["id"] == i and old["pub"] != k)):
                return None, tr["key_clash"]
            if old and old["id"] != i and t <= old["t"]:
                return None, tr["key_old"]
            if not old or old["id"] != i:
                con.execute("INSERT OR REPLACE INTO dwk VALUES(?,?,?,?,?,?,?,?)", (pid, dev, s, i, k, t, g, time.time()))
            keep = max([0] + [dm_ttl(cfg, dict(r)) for r in con.execute("SELECT * FROM conv WHERE kind='dm' AND (a=? OR b=?)", (pid, pid))])
        finally:
            con.close()
    return {"id": i, "keep": min(PRIVATE_MAX, keep or scfg(cfg)["dm_days"]) + 1, "now": int(time.time() * 1000)}, ""     # +1 day: the clean-up runs once an hour


WAKE_EVERY = 6 * 3600


def wake(cfg, pid, cid):
    """A private message cannot be sealed for a person whose phone has no key yet (they have never opened the app).
    The sender's page keeps the text on the sender's phone and calls this: the person gets one line in their feed and
    channel — «open FLOKTRON once» — and, if they joined the bot, one line in Telegram (no name, no text); at most once in 6 hours per pair. When their first
    key arrives (register_key), the sender is told. → {"ok", "ready", "told"}."""
    cv = conv(cfg, cid)
    if not cv or cv["kind"] != "dm" or not can_see(cfg, pid, cv):
        return {"ok": False, "err": tx(cfg)["no_access"]}
    other = cv["b"] if pid == cv["a"] else cv["a"]
    now = time.time()
    with _L:
        con = _db(cfg)
        try:
            if con.execute("SELECT 1 FROM dkey WHERE uid=? LIMIT 1", (other,)).fetchone():
                return {"ok": True, "ready": True, "told": False}
            last = con.execute("SELECT ts FROM dmwait WHERE a=? AND b=?", (pid, other)).fetchone()
            told = not last or now - last[0] >= WAKE_EVERY
            if told:
                con.execute("INSERT OR REPLACE INTO dmwait VALUES(?,?,?)", (pid, other, now))
        finally:
            con.close()
    if told:
        _notify(cfg, other, tx(cfg)["wake_line"].format(n=_name(cfg, pid)), kind="v", go="/m/chat/c?id=" + cv["id"])
        chat = tg_chat(people(cfg).get(other))               # joined the bot — one line there too: without a name, without the text
        if chat and not cfg.get("_outbox"):
            threading.Thread(target=_tg_send, args=(cfg, chat, tx(cfg)["wake_tg"]), daemon=True).start()
        elif chat and TG_SEND:
            _tg_send(cfg, chat, tx(cfg)["wake_tg"])
    return {"ok": True, "ready": False, "told": told}


def key_js(u):
    """For the person's main page: the phone makes and registers its key the first time the app is opened — not only
    when «Chat» is opened — so that private messages can be sent to a new person at once. Messages that wait on this
    phone for the other person's first key go from here too (on opening and every 30 s), not only from «Chat»."""
    return ("(function(){var UID=" + _js(u["id"]) + ",KU=" + _js(u["key"]) + ";function post(p,d){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':KU},"
            "body:JSON.stringify(d)}).then(function(r){return r.json()})}" + E2E_JS + "function fw(){try{var ks=[];for(var i=0;i<localStorage.length;i++){var k=localStorage.key(i);if(k&&k.indexOf('fk-wait-')===0)ks.push(k)}"
            "if(!ks.length)return false;ks.forEach(function(k){var c=k.slice(8);E2E.pwLoad(k).then(function(a){"
            "if(!a.length){localStorage.removeItem(k);return}var lk='fk-wl-'+c;if(Date.now()-(+localStorage.getItem(lk)||0)<60000)return;"
            "fetch('/m/chat/keys?id='+encodeURIComponent(c),{headers:{'X-Floktron-Key':KU}}).then(function(r){return r.json()}).then(function(r){"
            "if(!r.ok||!r.keys.some(function(x){return x.u!==UID}))return;localStorage.setItem(lk,String(Date.now()));var q=Promise.resolve();"
            "a.forEach(function(x){q=q.then(function(){return E2E.seal(r.keys,{t:x},null).then(function(s){return post('/m/chat/send',{id:c,e2e:s.env})}).then(function(z){if(!z.ok)throw 0})})});"
            "return q.then(function(){localStorage.removeItem(k);localStorage.removeItem(lk)},function(){localStorage.removeItem(lk)})}).catch(function(){})}).catch(function(){})});"
            "return true}catch(e){return false}}"
            "if(E2E.ok)E2E.ensure().then(function(){if(fw())var t=setInterval(function(){if(!fw())clearInterval(t)},30000)}).catch(function(){})})();")


def keys_for(cfg, pid, cid):
    cv = conv(cfg, cid)
    if not cv or cv["kind"] != "dm" or not can_see(cfg, pid, cv):
        return None
    with _L:
        con = _db(cfg)
        try:
            rows = con.execute("SELECT k.*, w.s, w.id, w.pub AS wpub, w.t, w.g FROM dkey k LEFT JOIN dwk w ON w.uid=k.uid AND w.dev=k.dev "
                               "WHERE k.uid IN (?,?) ORDER BY k.created", (cv["a"], cv["b"])).fetchall()
            return [dict({"u": r["uid"], "d": r["dev"], "k": json.loads(r["pub"])},
                         **({"w": {"s": json.loads(r["s"]), "id": r["id"], "k": json.loads(r["wpub"]), "t": r["t"], "g": r["g"]}} if r["id"] else {}))
                    for r in rows]
        finally:
            con.close()


def _env_check(cfg, env, cv, con):
    """The envelope: {v:1, iv, ct, k:{"person/device":{e:jwk, i, w, n?}}, fi?}. Every addressee is a registered
    device of the two; n — the number of its changing key, only the one in force."""
    t = tx(cfg)
    if not isinstance(env, dict) or env.get("v") != 1 or not _b64ok(env.get("iv"), 24) or not _b64ok(env.get("ct"), 24000):
        return t["bad_env"]
    if "fi" in env and not _b64ok(env["fi"], 24):
        return t["bad_env"]
    k = env.get("k")
    if not isinstance(k, dict) or not (0 < len(k) <= 10) or set(env) - {"v", "iv", "ct", "k", "fi"}:
        return t["bad_env"]
    known = {f"{r[0]}/{r[1]}": r[2] or "" for r in con.execute(
        "SELECT k.uid, k.dev, w.id FROM dkey k LEFT JOIN dwk w ON w.uid=k.uid AND w.dev=k.dev WHERE k.uid IN (?,?)", (cv["a"], cv["b"]))}
    for kid, w in k.items():
        if kid not in known or not isinstance(w, dict) or not _jwk_ok(w.get("e")) or not _b64ok(w.get("i"), 24) or not _b64ok(w.get("w"), 120) or w.get("n", "") != known[kid]:
            return t["key_old"]
    return ""


def _e2e_store(cfg, pid, cv, env, data=None, reply_to=None):
    s, t = scfg(cfg), tx(cfg)
    if not _rate_ok(cfg, pid, s["per_min"]):
        return None, t["too_often"]
    if data is not None and (not data or len(data) > s["max_mb"] * 1048576 + 64):
        return None, t["too_big"].format(mb=f"{s['max_mb']:g}")
    other = cv["b"] if pid == cv["a"] else cv["a"]
    with _L:
        con = _db(cfg)
        try:
            err = _env_check(cfg, env, cv, con)
            if err:
                return None, err
            if not any(kid.split("/")[0] == other for kid in env["k"]):
                return None, t["peer_not_ready"]
            fid = _write_file(cfg, data) if data is not None else None
            mid = con.execute("INSERT INTO msg(conv,uid,ts,text,reply_to,kind) VALUES(?,?,?,?,?,?)",
                              (cv["id"], pid, time.time(), json.dumps(env, separators=(",", ":")), _reply_id(con, cv["id"], reply_to), "e2e")).lastrowid
            if fid:
                con.execute("INSERT INTO att VALUES(?,?,?,?,?)", (fid, mid, "e2e", "application/octet-stream", len(data)))
            con.execute("INSERT OR REPLACE INTO seen(uid,conv,last) VALUES(?,?,?)", (pid, cv["id"], mid))
        finally:
            con.close()
    _push(cfg, other, cv["id"], by=pid)
    return mid, ""


def post_e2e(cfg, pid, cid, env, reply_to=None):
    cv = conv(cfg, cid)
    if not cv or cv["kind"] != "dm" or not can_see(cfg, pid, cv):
        return None, tx(cfg)["no_access"]
    return _e2e_store(cfg, pid, cv, env, reply_to=reply_to)


def set_ttl(cfg, pid, cid, days):
    t, cv = tx(cfg), conv(cfg, cid)
    if not cv or cv["kind"] != "dm" or not can_see(cfg, pid, cv):
        return t["no_access"]
    try:
        days = int(days)
    except (TypeError, ValueError):
        return t["ttl_bad"]
    if days not in TTL_CHOICES:
        return t["ttl_bad"]
    with _L:
        con = _db(cfg)
        try:
            con.execute("UPDATE conv SET ttl=? WHERE id=?", (days, cid))
        finally:
            con.close()
    _sys(cfg, cid, pid, t["ttl_set"].format(n=_name(cfg, pid), d=days))
    return ""


def set_strict(cfg, pid, cid, on):
    """Strict mode of a private conversation: either of the two turns it on or off; the conversation keeps a line
    saying who did. Only a flag is stored — the blur and the signature are drawn on the device."""
    t, cv = tx(cfg), conv(cfg, cid)
    if not cv or cv["kind"] != "dm" or not can_see(cfg, pid, cv):
        return t["no_access"]
    on = 1 if on is True or on == 1 else 0
    with _L:
        con = _db(cfg)
        try:
            con.execute("UPDATE conv SET strict=? WHERE id=?", (on, cid))
        finally:
            con.close()
    _sys(cfg, cid, pid, t["strict_set"].format(n=_name(cfg, pid), s=t["strict_on"] if on else t["strict_off"]))
    return ""


def dm_ttl(cfg, cv):
    return cv.get("ttl") or scfg(cfg)["dm_days"]


def team_dms(cfg, pid):
    """For the boss only: which private conversations in the team are alive — never the content."""
    if not is_boss(people(cfg).get(pid)):
        return []
    wk, out = time.time() - 7 * 86400, []
    with _L:
        con = _db(cfg)
        try:
            P = people(cfg)
            for cv in con.execute("SELECT * FROM conv WHERE kind='dm' AND a<>? AND b<>?", (pid, pid)).fetchall():
                if cv["arch"] or gone(dict(cv), P):              # 0.99.45: those are in the «Archive of conversations»
                    continue
                r = con.execute("SELECT MAX(ts), SUM(CASE WHEN ts>? THEN 1 ELSE 0 END) FROM msg WHERE conv=? AND kind<>'sys'", (wk, cv["id"])).fetchone()
                if r[0]:
                    out.append({"a": _name(cfg, cv["a"]), "b": _name(cfg, cv["b"]), "last": datetime.datetime.fromtimestamp(r[0]).strftime("%d.%m %H:%M"),
                                "n7": r[1] or 0, "ts": r[0]})
        finally:
            con.close()
    return sorted(out, key=lambda x: -x["ts"])


# ---------------------------------------------------------------- reactions
def react(cfg, pid, mid, e, env=None):
    """A reaction to a message. One per person; the same one again takes it off; e='' takes it off.
    A work conversation takes an emoji from REACTS; a private one — only a sealed envelope (the computer does not know which emoji)."""
    t = tx(cfg)
    now, k = time.time(), (home(cfg), pid)
    with _L:
        lst = [x for x in _RRATE.get(k, []) if now - x < 60]
        if len(lst) >= 60:
            _RRATE[k] = lst
            return t["too_often"]
        lst.append(now)
        _RRATE[k] = lst
        con = _db(cfg)
        try:
            r = con.execute("SELECT conv, kind FROM msg WHERE id=?", (int(mid),)).fetchone()
            if not r:
                return t["gone"]
            cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
            if not can_see(cfg, pid, cv) or r["kind"] == "sys":
                return t["no_access"]
            old = con.execute("SELECT e FROM react WHERE msg=? AND uid=?", (int(mid), pid)).fetchone()
            if cv["kind"] == "dm":
                if env is None:
                    if e:
                        return t["dm_plain"]
                    val = ""
                else:
                    err = _env_check(cfg, env, cv, con)
                    if err or "fi" in env or len(env.get("ct") or "") > 400:
                        return err or t["bad_env"]
                    val = json.dumps(env, separators=(",", ":"))
            else:
                if env is not None or (e and e not in REACTS):
                    return t["no_react"]
                val = "" if (old and old[0] == e) else (e or "")
            if val:
                con.execute("INSERT OR REPLACE INTO react VALUES(?,?,?,?)", (int(mid), pid, val, now))
            else:
                con.execute("DELETE FROM react WHERE msg=? AND uid=?", (int(mid), pid))
        finally:
            con.close()
    return ""


def reactions(cfg, pid, cid):
    """Reactions of a conversation. Work: {id: {"c": [[emoji, count, who], …], "me": mine}}; private: {id: [{"me": bool, "e2e": envelope}]}."""
    cv = conv(cfg, cid)
    if not cv or not can_see(cfg, pid, cv):
        return {}
    with _L:
        con = _db(cfg)
        try:
            rows = con.execute("SELECT r.msg, r.uid, r.e FROM react r JOIN msg m ON m.id=r.msg WHERE m.conv=? ORDER BY r.ts", (cid,)).fetchall()
        finally:
            con.close()
    out = {}
    if cv["kind"] == "dm":
        for r in rows:
            ev = _env(r["e"])
            if ev:
                out.setdefault(str(r["msg"]), []).append({"me": r["uid"] == pid, "e2e": ev})
        return out
    for r in rows:
        o = out.setdefault(str(r["msg"]), {"c": [], "me": ""})
        if r["uid"] == pid:
            o["me"] = r["e"]
        nm = _name(cfg, r["uid"])
        for x in o["c"]:
            if x[0] == r["e"]:
                x[1] += 1
                x[2] += ", " + nm
                break
        else:
            o["c"].append([r["e"], 1, nm])
    return out


# ---------------------------------------------------------------- deleting
# ---------------------------------------------------------------- urgent (0.46)
def can_urgent(cfg, a, b, P=None):
    """Urgent — only up and down one's own chain and to / from the manager (not to a crew mate)."""
    P = P if P is not None else people(cfg)
    if a == b or a not in P or b not in P:
        return False
    return is_boss(P[a]) or is_boss(P[b]) or b in chain(cfg, a, P) or a in chain(cfg, b, P)


def urgent_to(cfg, pid, cv):
    """Whom this person may send an urgent message to in this conversation: [[id, first name], …]."""
    if not ucfg(cfg)["on"]:
        return []
    P = people(cfg)
    return [[i, _name(cfg, i)] for i in members(cfg, cv) if can_urgent(cfg, pid, i, P)]


def urgent(cfg, pid, mid, who):
    """Mark one's OWN message, just sent, as urgent for one person. The text is not touched (in a private conversation it stays sealed)."""
    t, u, now = tx(cfg), ucfg(cfg), time.time()
    if not u["on"]:
        return t["urg_off"]
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT conv, uid, kind, ts FROM msg WHERE id=?", (int(mid),)).fetchone()
            if not r or r["uid"] != pid or r["kind"] == "sys":
                return t["no_msg"]
            if now - r["ts"] > 600:
                return t["urg_old"]
            cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
            if not can_see(cfg, pid, cv) or not can_see(cfg, who, cv) or not can_urgent(cfg, pid, who):
                return t["urg_who"]
            if con.execute("SELECT 1 FROM urgent WHERE msg=?", (int(mid),)).fetchone():
                return t["urg_dup"]
            if con.execute("SELECT COUNT(*) FROM urgent WHERE by=? AND ts>?", (pid, now - 86400)).fetchone()[0] >= u["per_day"]:
                return t["urg_limit"].format(n=u["per_day"])
            k = con.execute("SELECT COUNT(*) FROM urgent WHERE who=? AND ts>?", (who, now - 86400)).fetchone()[0]
            if k >= u["to_day"]:                                  # 0.55.2: a limit per receiver too (50 × 3 = 150 a day to the manager)
                return t["urg_full"].format(n=_name(cfg, who), k=k)
            con.execute("INSERT INTO urgent(msg,who,by,ts,step,next,seen,up) VALUES(?,?,?,?,0,?,NULL,'')", (int(mid), who, pid, now, now + u["ping"] * 60))
            cid = r["conv"]
        finally:
            con.close()
    _push_urgent(cfg, who, *_urg_line(cfg, pid, cid))
    return ""


def urgent_seen(cfg, pid, mid):
    """«Seen» — pressed only by the person the urgent message is for. Stops the reminder and the way up."""
    with _L:
        con = _db(cfg)
        try:
            n = con.execute("UPDATE urgent SET seen=? WHERE msg=? AND who=? AND seen IS NULL", (time.time(), int(mid), pid)).rowcount
        finally:
            con.close()
    return "" if n else tx(cfg)["urg_none"]


def task_mine(cfg, con, cid, pid):
    """0.99.66: ids of the messages of this conversation with a task given to ME that I have not marked «👁 Seen» and not closed."""
    ans = C.answered(cfg)
    rows = con.execute("SELECT t.key, t.msg FROM task t LEFT JOIN taskseen s ON s.key=t.key WHERE t.conv=? AND t.who=? AND s.key IS NULL", (cid, pid)).fetchall()
    return sorted({r["msg"] for r in rows if (ans.get(("chat", r["key"])) or {}).get("ans") not in ("y", "n")})


def task_seen(cfg, pid, mid):
    """0.99.66: «👁 Seen» — pressed only by the person the task is given to. Who gave it sees «👁 seen HH:MM»;
    the task no longer counts as «not opened»."""
    with _L:
        con = _db(cfg)
        try:
            rows = con.execute("SELECT t.key FROM task t LEFT JOIN taskseen s ON s.key=t.key WHERE t.msg=? AND t.who=? AND s.key IS NULL", (int(mid), pid)).fetchall()
            now = time.time()
            for r in rows:
                con.execute("INSERT OR IGNORE INTO taskseen(key,uid,ts) VALUES(?,?,?)", (r["key"], pid, now))
                con.execute("INSERT OR IGNORE INTO opened(k,uid,ts) VALUES(?,?,?)", ("chat:" + r["key"], pid, now))
        finally:
            con.close()
    return "" if rows else tx(cfg)["tk_none"]


def task_seen_at(cfg, key):
    """0.99.78: «HH:MM» when the person pressed «👁 Seen» on this task, else None."""
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT ts FROM taskseen WHERE key=?", (str(key),)).fetchone()
        finally:
            con.close()
    return _hm(r[0]) if r else None


def task_seen_key(cfg, pid, key):
    """0.99.78: task_seen() by the task key (the card in «Tasks»). Pressed only by the person the task is given to."""
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT msg FROM task WHERE key=? AND who=?", (str(key), pid)).fetchone()
        finally:
            con.close()
    return task_seen(cfg, pid, r[0]) if r else tx(cfg)["tk_none"]


def _hm(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%H:%M")


def urgent_state(cfg, pid, cid):
    """For the page: {message id: {"to": whom, "me": it is for me and I have not pressed yet, "st": a status line}} — never the text."""
    cv = conv(cfg, cid)
    if not cv or not can_see(cfg, pid, cv):
        return {}
    t = tx(cfg)
    with _L:
        con = _db(cfg)
        try:
            rows = con.execute("SELECT s.* FROM urgent s JOIN msg m ON m.id=s.msg WHERE m.conv=?", (cid,)).fetchall()
        finally:
            con.close()
    out = {}
    for r in rows:
        if r["seen"]:
            st = t["urg_seen"].format(t=_hm(r["seen"]))
        elif r["up"]:
            st = t["urg_up"].format(n=", ".join(_name(cfg, i) for i in r["up"].split(",") if i))
        elif r["step"] >= 1:
            st = t["urg_pinged"]
        else:
            st = t["urg_wait"]
        out[str(r["msg"])] = {"to": _name(cfg, r["who"]), "me": r["who"] == pid and not r["seen"], "st": st}
    return out


def urgent_open(cfg, pid):
    """Urgent messages waiting for MY «Seen»: [{"mid", "cid", "from", "t"}]."""
    with _L:
        con = _db(cfg)
        try:
            rows = con.execute("SELECT s.msg, s.by, s.ts, m.conv FROM urgent s JOIN msg m ON m.id=s.msg WHERE s.who=? AND s.seen IS NULL ORDER BY s.ts", (pid,)).fetchall()
        finally:
            con.close()
    return [{"mid": r["msg"], "cid": r["conv"], "from": _name(cfg, r["by"]), "t": _hm(r["ts"])} for r in rows]


def _banner(cfg, pid):
    t = tx(cfg)
    def a(x, color, line):
        return (f'<a href="/m/chat/c?id={escape(x["cid"], True)}" style="display:block;text-decoration:none;background:{color};color:#fff;font-weight:700;'
                f'border-radius:12px;padding:12px 14px;margin:8px 0">{escape(t[line].format(n=x["from"], t=x["t"]))}</a>')
    return ("".join(a(x, "#dc2626", "urg_banner") for x in urgent_open(cfg, pid))
            + "".join(a(x, "var(--wrn,#b45309)", "q_banner") for x in question_open(cfg, pid)))             # 0.48: questions waiting for my answer


def _urg_line(cfg, by, cid, line=None):
    """1.0.8: the device signal of an urgent message names who sent it and opens that conversation — never the message text.
    channels.chat.urgent.sender_in_push: false keeps the one fixed line. → (body or None, link or None)."""
    to = "/m/chat/c?id=" + urllib.parse.quote(str(cid)) if cid else None
    if not ucfg(cfg)["name"]:
        return None, to
    return (line or tx(cfg)["urg_push_from"].format(n=_name(cfg, by)))[:120], to


def _push_urgent(cfg, pid, body=None, to=None):
    """A push «Urgent» — high priority; not held back by the pause of ordinary pushes. On the person's own device (an encrypted
    Web Push) the line may name the sender and opens the conversation; the ntfy line stays fixed — no name, no text."""
    if _wpush(cfg, pid, "u", body=body, to=to):               # 0.48: the person's own device — through «quiet» too
        return
    u = C.person(cfg, pid)
    if not u or not u["push"]:
        return
    out, body = cfg.get("_outbox"), tx(cfg)["urg_push"]
    if out:
        C.push(cfg, u, "", out, urgent=body)
    else:
        threading.Thread(target=C.push, args=(cfg, u, "", None, body), daemon=True).start()


_TG = {}         # 0.55.2: who → [time of the last Telegram line, lines held back since]
TG_GAP = 60


def _tg_batch(who, text, now=None):
    """One Telegram line to a person a minute at most (Telegram takes about one message a second into one chat and the
    rest is lost). The lines in between are counted and named in the next one. → the line to send or ''."""
    now = now or time.time()
    with _L:
        last, held = _TG.get(who, [0, 0])
        if now - last < TG_GAP:
            _TG[who] = [last, held + 1]
            return ""
        _TG[who] = [now, 0]
    return text + (f"\n(+{held} …)" if held else "")


GO_RX = re.compile(r"^/m/chat/c\?id=d-[0-9a-f]{1,40}$")
GO_ANY = re.compile(r"^/m/chat/c\?id=(all|[tdk]-[0-9a-f]{12}|d-[0-9a-f]{1,40})$")   # 1.1.0: any conversation — the line leads to where to answer


def _notify(cfg, who, text, kind="u", go="", push=(None, None)):
    """One line without buttons to the person's feed and channel (a summary letter, or Telegram for the manager) plus a push:
    urgent (kind u) or, for a question (kind v), an ordinary one that respects the person's «quiet».
    go — a link to a conversation of this chat: the person's page then shows the line on top, marked, with a button."""
    u = C.person(cfg, who)
    if not u or (kind == "v" and quiet(cfg, who)):
        return
    p = C.paths(cfg)
    it = {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "person": who, "text": text[:3900], "buttons": []}
    if GO_ANY.match(str(go or "")):
        it["go"] = go
    C._append(p["feed"], it)
    if u["channel"] == "email" and u["email"]:
        C._append(p["queue"], {"person": who, "text": text[:3900], "buttons": []})
    if u["channel"] == "telegram" and u["manager"] and not cfg.get("_outbox"):
        line = _tg_batch(who, text)
        if line:
            def go():
                import task_notice
                task_notice._telegram(cfg, line, [], keep=False)
            threading.Thread(target=go, daemon=True).start()
    if kind == "u":
        _push_urgent(cfg, who, *push)
    elif kind == "v":
        _signal(cfg, who, tx(cfg)["q_push"])


def tick(cfg, now=None):
    """The ladder of an urgent message: no «Seen» → a reminder in the person's channel → up the chain, one person at a time
    (never the sender, three people at most). The line that goes up carries no message text. → how many steps were made."""
    u, t = ucfg(cfg), tx(cfg)
    now = now or time.time()
    if not enabled(cfg) or not u["on"]:
        return 0
    n, P = 0, people(cfg)
    with _L:
        con = _db(cfg)
        try:
            rows = [dict(r) for r in con.execute("SELECT s.*, m.conv FROM urgent s JOIN msg m ON m.id=s.msg WHERE s.seen IS NULL AND s.step<90 AND s.next<=?", (now,))]
            for r in rows:
                who, by = r["who"], r["by"]
                if who not in P:
                    con.execute("UPDATE urgent SET step=99 WHERE msg=?", (r["msg"],))
                    continue
                if con.execute("UPDATE urgent SET next=? WHERE msg=? AND step=? AND next<=? AND seen IS NULL",      # one thread takes a step
                               (now + 3600, r["msg"], r["step"], now)).rowcount != 1:
                    continue
                step, up = r["step"], r["up"]
                if step == 0:
                    _notify(cfg, who, t["urg_ping"].format(n=_name(cfg, by), t=_hm(r["ts"])), go="/m/chat/c?id=" + r["conv"], push=_urg_line(cfg, by, r["conv"]))
                    step = 1
                else:
                    done = [i for i in up.split(",") if i]
                    left = [i for i in chain(cfg, who, P) if i != by and i not in done]
                    if left and len(done) < 3:
                        cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
                        seen_ = can_see(cfg, left[0], cv, P)
                        b_, to_ = _urg_line(cfg, by, r["conv"] if seen_ else "", t["urg_raise"].format(w=_name(cfg, who), n=_name(cfg, by), t=_hm(r["ts"])))
                        _notify(cfg, left[0], t["urg_raise"].format(w=_name(cfg, who), n=_name(cfg, by), t=_hm(r["ts"]))
                                + (t["urg_raise_conv"].format(c=title_for(cfg, cv, left[0])) if seen_ else t["urg_raise_dm"]),
                                go=("/m/chat/c?id=" + r["conv"]) if seen_ else "", push=(b_, to_))
                        up, step = ",".join(done + [left[0]]), step + 1
                    else:
                        step = 99
                con.execute("UPDATE urgent SET step=?, next=?, up=? WHERE msg=?", (step, now + u["up"] * 60, up, r["msg"]))
                n += 1
        finally:
            con.close()
    return n


_TICK = {}


def start_ticker(cfg, every=30):
    """A background thread of the page: checks urgent messages and questions every 30 s. One per data folder; not started in tests (cfg["_outbox"])."""
    k = home(cfg)
    with _L:
        if not enabled(cfg) or cfg.get("_outbox") or _TICK.get(k):
            return False
        _TICK[k] = True

    def loop():
        while True:
            time.sleep(every)
            try:
                tick(cfg)
                qtick(cfg)
                rtick(cfg)
                _calls().tick(cfg)
                _leave().tick(cfg)
            except Exception:  # noqa: BLE001  # nosec B110 — the next round tries again; nothing about a message is logged
                pass
    threading.Thread(target=loop, daemon=True).start()
    return True


# ---------------------------------------------------------------- the review of the work (0.99.16)
def rvcfg(cfg):
    """channels.chat.review: off by default. week_day 0 = Monday, week_hour 8 — when the managers get the week of the crews."""
    s = (C.ccfg(cfg).get("chat") or {}).get("review")
    s = s if isinstance(s, dict) else {}
    try:
        wd, wh = int(s.get("week_day", 0)), int(s.get("week_hour", 8))
    except (TypeError, ValueError):
        wd, wh = 0, 8
    return {"on": s.get("enabled") is True, "week": s.get("week", True) is not False, "week_day": wd % 7, "week_hour": max(0, min(23, wh))}


def rv_key(key, rnd):
    """The key of one round of a review: q<round>-<task key> (a press lands in data/task_actions.jsonl as kind «chat»)."""
    return f"q{int(rnd)}-{key}"[:60]


def _rv_since(con, now):
    """Only tasks given after the review was switched on are reviewed: the old ones stay as they were."""
    r = con.execute("SELECT v FROM rvmeta WHERE k='since'").fetchone()
    if r:
        return float(r[0])
    con.execute("INSERT INTO rvmeta VALUES('since', ?)", (str(now),))
    return now


def rv_line(cfg, con, key):
    """« · ⏳ to check» / « · ✔ accepted» and « · ↩ redone: 2» for the status line of a task in its conversation."""
    rows = con.execute("SELECT state FROM review WHERE key=? ORDER BY rnd", (key,)).fetchall()
    if not rows:
        return ""
    t, redo = tx(cfg), sum(1 for r in rows if r[0] == "redo")
    return {"wait": t["rv_wait"], "ok": t["rv_done"]}.get(rows[-1][0], "") + (t["rv_count"].format(k=redo) if redo else "")


def rtick(cfg, now=None):
    """A person pressed ✅ on a task from the chat → the one who gave it gets «✔ Check» with ✅ Accepted / ↩ Redo.
    ↩ opens the task again for the person (with the reason, if it was written), the redo count grows; once a week the
    managers get the crews' numbers. Nothing about a person is scored: only tasks are counted. → steps made."""
    cf = rvcfg(cfg)
    if not enabled(cfg) or not cf["on"]:
        return 0
    now = now or time.time()
    ans, P, t, todo = C.answered(cfg), people(cfg), tx(cfg), []
    with _L:
        con = _db(cfg)
        try:
            since = _rv_since(con, now)
            rows = [dict(r) for r in con.execute("SELECT t.*, m.text AS mtext FROM task t LEFT JOIN msg m ON m.id=t.msg WHERE t.created>=?", (since,))]
            for k in rows:
                if k["by"] == k["who"] or k["by"] not in P or k["who"] not in P:      # a task to oneself — no review
                    continue
                last = con.execute("SELECT * FROM review WHERE key=? ORDER BY rnd DESC LIMIT 1", (k["key"],)).fetchone()
                last = dict(last) if last else None
                if last and last["state"] == "wait":
                    q = ans.get(("chat", rv_key(k["key"], last["rnd"]))) or {}
                    if q.get("ans") == "y":
                        con.execute("UPDATE review SET state='ok', done=? WHERE key=? AND rnd=?", (now, k["key"], last["rnd"]))
                        todo.append(("ok", k, last["rnd"], ""))
                    elif q.get("ans") == "n":
                        why = re.sub(r"\s+", " ", str(q.get("comment") or "")).strip()[:300]
                        con.execute("UPDATE review SET state='redo', why=?, done=? WHERE key=? AND rnd=?", (why, now, k["key"], last["rnd"]))
                        todo.append(("redo", k, last["rnd"], why))
                    continue
                a = ans.get(("chat", k["key"])) or {}
                if a.get("ans") != "y" or (last and last["state"] == "ok"):
                    continue
                rnd = last["rnd"] + 1 if last else 1             # the first time, or «done» again after «redo»
                con.execute("INSERT OR IGNORE INTO review(key,rnd,state,by,ts,why,done) VALUES(?,?,?,?,?,?,?)", (k["key"], rnd, "wait", k["by"], now, "", None))
                todo.append(("ask", k, rnd, re.sub(r"\s+", " ", str(a.get("comment") or "")).strip()[:300]))
            week = _rv_week_due(cfg, con, cf, now)
        finally:
            con.close()
    for kind, k, rnd, extra in todo:
        text = (k.get("mtext") or "").strip()[:300] or t["see_file"]
        if kind == "ask":
            _send_task(cfg, k["by"], t["rv_ask"].format(n=_name(cfg, k["who"])) + (t["rv_after"].format(k=rnd - 1) if rnd > 1 else "")
                       + "\n" + text + (f"\n💬 {extra}" if extra else "") + "\n" + t["rv_how"], rv_key(k["key"], rnd), (t["rv_ok_b"], t["rv_redo_b"]))
        elif kind == "ok":
            _notify(cfg, k["who"], t["rv_ok"].format(n=_name(cfg, k["by"])) + "\n" + text[:200], kind="i")
        else:
            C.record(cfg, "chat", k["key"], "u", "review", k["who"], comment="redo")     # the task is open again for the person
            _send_task(cfg, k["who"], t["rv_redo"].format(n=_name(cfg, k["by"])) + ("\n" + t["rv_why"].format(w=extra) if extra else "")
                       + "\n" + text + "\n" + t["rv_more"], k["key"])
    for pid in ([i for i, u in P.items() if is_boss(u)] if week else []):
        _notify(cfg, pid, week, kind="i")
    return len(todo) + (1 if week else 0)


def _rv_week_due(cfg, con, cf, now):
    """Monday after 08:00 (review.week_day / week_hour), once that day → the text of the week, or ''."""
    if not cf["week"]:
        return ""
    d = datetime.datetime.fromtimestamp(now)
    if d.weekday() != cf["week_day"] or d.hour < cf["week_hour"]:
        return ""
    r = con.execute("SELECT v FROM rvmeta WHERE k='week'").fetchone()
    if r and r[0] == d.date().isoformat():
        return ""
    con.execute("INSERT OR REPLACE INTO rvmeta VALUES('week', ?)", (d.date().isoformat(),))
    return crew_week(cfg, con, now)


def crew_week(cfg, con, now, days=7):
    """The tasks of the last N days by the conversation they were given in (a crew, a department, the whole team):
    given · done · accepted · redone · open. Counts of tasks — no person is ranked."""
    t, ans, t0, g = tx(cfg), C.answered(cfg), now - days * 86400, {}
    rows = con.execute("SELECT t.key, c.kind, c.title, c.team FROM task t LEFT JOIN conv c ON c.id=t.conv WHERE t.created>=?", (t0,)).fetchall()
    for r in rows:
        name = t["rv_all"] if r["kind"] == "all" else (r["title"] or r["team"] if r["kind"] == "team" else t["rv_other"])
        x = g.setdefault(name or t["rv_other"], [0, 0, 0, 0, 0])
        x[0] += 1
        a = (ans.get(("chat", r["key"])) or {}).get("ans")
        rv = [q[0] for q in con.execute("SELECT state FROM review WHERE key=? ORDER BY rnd", (r["key"],))]
        x[1] += a == "y"
        x[2] += bool(rv) and rv[-1] == "ok"
        x[3] += rv.count("redo")
        x[4] += a is None
    if not g:
        return ""
    lines = [t["rv_week"].format(a=f"{datetime.datetime.fromtimestamp(t0):%d.%m}", b=f"{datetime.datetime.fromtimestamp(now):%d.%m}"), t["rv_cols"]]
    for name in sorted(g, key=lambda n: (-g[n][0], n.lower())):
        lines.append(f"🛠 {name[:40]}: " + " · ".join(str(v) for v in g[name]))
    return "\n".join(lines)


# ---------------------------------------------------------------- notifications: each person's own settings (0.48)
ROLE_KEYS = ("worker", "lead", "head", "boss")


def _prefs(con, pid):
    r = con.execute("SELECT j FROM prefs WHERE uid=?", (pid,)).fetchone()
    try:
        d = json.loads(r[0]) if r else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def without_signal(cfg):
    """0.99.33: how many people of the team chat get NO signal on the phone — no notifications on any device of theirs
    and no «Call in Telegram». → (n without, m people) or None when the chat is off or has no base yet. Counts only:
    no names, and the base is opened read-only (nothing is created)."""
    if not enabled(cfg):
        return None
    ppl = people(cfg)
    path = os.path.join(home(cfg), "chat.db")
    if not ppl or not os.path.exists(path):
        return None
    try:
        con = sqlite3.connect("file:" + urllib.parse.quote(path) + "?mode=ro", uri=True, timeout=5)
        try:
            pushed = {r[0] for r in con.execute("SELECT DISTINCT uid FROM push")}
            n = sum(1 for pid, u in ppl.items()
                    if pid not in pushed and not (_prefs(con, pid).get("tg") and tg_chat(u)))
        finally:
            con.close()
    except sqlite3.Error:
        return None
    return n, len(ppl)


def prefs(cfg, pid):
    """A person's notification settings: mute — conversations that do not notify; q — quiet hours [from, to];
    roles — whose messages notify in work conversations (no key — everyone's); sil — «quiet» until this time (0 — off)."""
    with _L:
        con = _db(cfg)
        try:
            return _prefs(con, pid)
        finally:
            con.close()


def quiet(cfg, pid, now=None, pf=None):
    """Is it quiet for this person right now (the button or the quiet hours)? An urgent message comes through anyway."""
    pf = prefs(cfg, pid) if pf is None else pf
    now = now or time.time()
    try:
        if float(pf.get("sil") or 0) > now:
            return True
    except (TypeError, ValueError):
        pass
    q = pf.get("q")
    if isinstance(q, list) and len(q) == 2 and q[0] != q[1]:
        h = datetime.datetime.fromtimestamp(now).hour
        return (q[0] <= h < q[1]) if q[0] < q[1] else (h >= q[0] or h < q[1])
    return False


def quiet_txt(cfg, pid):
    t, pf = tx(cfg), prefs(cfg, pid)
    sil = float(pf.get("sil") or 0)
    if sil > time.time():
        return t["quiet_forever"] if sil > time.time() + 300 * 86400 else t["quiet_until"].format(t=_hm(sil))
    q = pf.get("q")
    return t["quiet_hours"].format(a=q[0], b=q[1]) if isinstance(q, list) and len(q) == 2 else ""


def _role_ok(pf, cv, by, P):
    """The «from whom» filter — work conversations only; a private one always concerns the two."""
    rs = pf.get("roles")
    if cv["kind"] == "dm" or not isinstance(rs, list) or not by:
        return True
    return (P.get(by) or {}).get("role", "worker") in rs


def wants(cfg, pid, cid, by=None, now=None):
    """Should this person get an ordinary notification about a message in conversation cid written by «by»?"""
    pf = prefs(cfg, pid)
    if cid in (pf.get("mute") or []) or quiet(cfg, pid, now, pf):
        return False
    cv = conv(cfg, cid)
    return True if not cv else _role_ok(pf, cv, by, people(cfg))


def _n_unread(con, pid, cv, last, pf, P):
    if cv["id"] in (pf.get("mute") or []):
        return 0
    return sum(r[1] for r in con.execute("SELECT uid, COUNT(*) FROM msg WHERE conv=? AND id>? AND uid<>? GROUP BY uid", (cv["id"], last, pid)).fetchall()
               if _role_ok(pf, cv, r[0], P))


def set_prefs(cfg, pid, d):
    """Save one's own settings. d: {mute: {conversation: true|false}}, {q: [from, to] | None}, {roles: […]}, {sil: "1h" | "day" | "on" | "off"}."""
    t, P = tx(cfg), people(cfg)
    if pid not in P:
        return t["no_access"]
    with _L:
        con = _db(cfg)
        try:
            pf = _prefs(con, pid)
            if isinstance(d.get("mute"), dict):
                m = set(pf.get("mute") or [])
                for cid, off in d["mute"].items():
                    if not CID_RX.match(str(cid)):
                        continue
                    r = con.execute("SELECT * FROM conv WHERE id=?", (cid,)).fetchone()
                    if not r or not can_see(cfg, pid, dict(r), P):
                        continue
                    (m.add if off else m.discard)(cid)
                pf["mute"] = sorted(m)
            if "q" in d:
                q = d["q"]
                if q is None:
                    pf.pop("q", None)
                elif isinstance(q, list) and len(q) == 2 and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 23 for x in q) and q[0] != q[1]:
                    pf["q"] = q
                else:
                    return t["quiet_bad"]
            if "roles" in d:
                rs = [x for x in ROLE_KEYS if isinstance(d["roles"], list) and x in d["roles"]]
                if len(rs) == len(ROLE_KEYS):
                    pf.pop("roles", None)
                else:
                    pf["roles"] = rs
            if "tg" in d:                    # 0.57: «Call in Telegram» — only when the bot knows the person
                if d["tg"] and not tg_chat(P.get(pid)):
                    return t["tg_no"]
                if d["tg"]:
                    pf["tg"] = True
                else:
                    pf.pop("tg", None)
            if "sil" in d:
                day = datetime.datetime.combine(datetime.date.today() + datetime.timedelta(days=1), datetime.time()).timestamp()
                pf["sil"] = {"1h": time.time() + 3600, "day": day, "on": time.time() + 3650 * 86400}.get(str(d["sil"]), 0)
            con.execute("INSERT OR REPLACE INTO prefs(uid, j) VALUES(?,?)", (pid, json.dumps(pf, ensure_ascii=False)))
        finally:
            con.close()
    return ""


# ---------------------------------------------------------------- «needs an answer»: a question in a work conversation (0.48)
def qcfg(cfg):
    """Questions: channels.chat.questions — on with the chat unless enabled: false. The wait counts working time only."""
    s = (C.ccfg(cfg).get("chat") or {}).get("questions")
    s = s if isinstance(s, dict) else {}

    def num(k, d, lo, hi):
        try:
            return min(hi, max(lo, int(s.get(k) if s.get(k) is not None else d)))
        except (TypeError, ValueError):
            return d
    days = [d for d in (s.get("days") if isinstance(s.get("days"), list) else []) if isinstance(d, int) and 0 <= d <= 6] or [0, 1, 2, 3, 4, 5]
    return {"on": s.get("enabled") is not False, "wait": num("wait_min", 30, 1, 10 ** 5), "h0": num("from_hour", 7, 0, 23), "h1": num("to_hour", 19, 1, 24),
            "days": days, "per_day": num("per_day", 10, 1, 10 ** 5), "to_day": num("to_day", 40, 1, 10 ** 5)}


def _work(ts, v):
    d = datetime.datetime.fromtimestamp(ts)
    return d.weekday() in v["days"] and v["h0"] <= d.hour < v["h1"]


def _due(ts, v):
    """When «wait» minutes of WORKING time have passed since ts (the clock stands still in the evening and on a day off)."""
    d = datetime.datetime.fromtimestamp(ts)
    for _ in range(10):
        if _work(d.timestamp(), v):
            break
        start = d.replace(hour=v["h0"], minute=0, second=0, microsecond=0)
        d = start if (d < start and d.weekday() in v["days"]) else (start + datetime.timedelta(days=1))
    return d.timestamp() + v["wait"] * 60


def _above(cfg, pid, cv, skip=(), P=None):
    """The next person up the chain who takes part in the chat and sees this conversation."""
    P = P if P is not None else people(cfg)
    return next((i for i in chain(cfg, pid, P) if i not in skip and can_see(cfg, i, cv, P)), None)


def ask_to(cfg, pid, cv):
    """Who a question from this conversation goes to: [id, first name] or None (a private conversation, no one above, off)."""
    if not qcfg(cfg)["on"] or cv["kind"] == "dm":
        return None
    w = _above(cfg, pid, cv)
    return [w, _name(cfg, w)] if w else None


def _signal(cfg, pid, text):
    """A push with one fixed line at normal priority: the device notification if the person turned it on, otherwise the push of their channel."""
    if _wpush(cfg, pid, "v"):
        return
    u = C.person(cfg, pid)
    if not u or not u["push"]:
        return
    out = cfg.get("_outbox")
    if out:
        C.push(cfg, u, "", out, text=text)
    else:
        threading.Thread(target=C.push, args=(cfg, u, "", None, "", text), daemon=True).start()


def ask(cfg, pid, mid):
    """Mark one's OWN message in a work conversation as a question that waits for the answer of the person above."""
    t, v, now = tx(cfg), qcfg(cfg), time.time()
    if not v["on"]:
        return t["q_off"]
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT conv, uid, kind FROM msg WHERE id=?", (int(mid),)).fetchone()
            if not r or r["uid"] != pid or r["kind"] == "sys":
                return t["no_msg"]
            cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
            if cv["kind"] == "dm":
                return t["q_dm"]
            if not can_see(cfg, pid, cv):
                return t["no_access"]
            who = _above(cfg, pid, cv)
            if not who:
                return t["q_top"]
            if con.execute("SELECT 1 FROM question WHERE msg=?", (int(mid),)).fetchone():
                return t["q_dup"]
            if con.execute("SELECT COUNT(*) FROM question WHERE by=? AND ts>?", (pid, now - 86400)).fetchone()[0] >= v["per_day"]:
                return t["q_limit"].format(n=v["per_day"])
            k = con.execute("SELECT COUNT(*) FROM question WHERE who=? AND ts>? AND done IS NULL", (who, now - 86400)).fetchone()[0]
            if k >= v["to_day"]:                                  # 0.55.2: a limit per receiver too
                return t["q_full"].format(n=_name(cfg, who), k=k)
            con.execute("INSERT INTO question(msg,by,who,ts,next,up,done,done_by) VALUES(?,?,?,?,?,'',NULL,'')", (int(mid), pid, who, now, _due(now, v)))
        finally:
            con.close()
    _notify(cfg, who, t["q_note"].format(n=_name(cfg, pid), c=title_for(cfg, cv, who)), "v",
            go=("/m/chat/c?id=" + cv["id"]) if can_see(cfg, who, cv) else "")
    return ""


def _may_close(cfg, pid, r, P):
    return pid == r["by"] or pid == r["who"] or pid in chain(cfg, r["by"], P) or is_boss(P.get(pid))


def answer(cfg, pid, mid):
    """«Solved» (the person who answers, or anyone above) or «Withdraw the question» (its author)."""
    P = people(cfg)
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT * FROM question WHERE msg=? AND done IS NULL", (int(mid),)).fetchone()
            if not r or pid not in P or not _may_close(cfg, pid, r, P):
                return tx(cfg)["q_none"]
            con.execute("UPDATE question SET done=?, done_by=? WHERE msg=?", (time.time(), pid, int(mid)))
        finally:
            con.close()
    return ""


def _answered(cfg, pid, reply_to):
    """A reply to the question itself from the person who answers, or from anyone above, closes the question."""
    if not reply_to:
        return
    P = people(cfg)
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT * FROM question WHERE msg=? AND done IS NULL", (int(reply_to),)).fetchone()
            if r and pid != r["by"] and _may_close(cfg, pid, r, P):
                con.execute("UPDATE question SET done=?, done_by=? WHERE msg=?", (time.time(), pid, int(reply_to)))
        finally:
            con.close()


def _raise(cfg, con, r, now, auto):
    """The question goes to the next person above. → their id, or None (no one above)."""
    t = tx(cfg)
    cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
    done = [i for i in (r["up"] or "").split(",") if i]
    nxt = _above(cfg, r["who"], cv, skip=set(done) | {r["by"], r["who"]})
    if not nxt:
        return None
    con.execute("UPDATE question SET who=?, up=?, next=? WHERE msg=?", (nxt, ",".join(done + [r["who"]]), _due(now, qcfg(cfg)), r["msg"]))
    line = (t["q_auto"].format(n=_name(cfg, r["by"]), m=int((now - r["ts"]) / 60), w=_name(cfg, r["who"])) if auto
            else t["q_passed"].format(w=_name(cfg, r["who"]), n=_name(cfg, r["by"])))
    _notify(cfg, nxt, line + t["q_conv"].format(c=title_for(cfg, cv, nxt)), "v", go=("/m/chat/c?id=" + cv["id"]) if can_see(cfg, nxt, cv) else "")
    return nxt


def pass_up(cfg, pid, mid):
    """«Pass up» — pressed by the person the question is with right now: not their level."""
    t = tx(cfg)
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT q.*, m.conv FROM question q JOIN msg m ON m.id=q.msg WHERE q.msg=? AND q.done IS NULL", (int(mid),)).fetchone()
            if not r or r["who"] != pid:
                return t["q_none"]
            return "" if _raise(cfg, con, dict(r), time.time(), False) else t["q_last"]
        finally:
            con.close()


def qtick(cfg, now=None):
    """A question with no answer for «wait» minutes of working time goes up one level by itself (up to the manager). → how many went up."""
    v = qcfg(cfg)
    now = now or time.time()
    if not enabled(cfg) or not v["on"]:
        return 0
    n = 0
    with _L:
        con = _db(cfg)
        try:
            rows = [dict(x) for x in con.execute("SELECT q.*, m.conv FROM question q JOIN msg m ON m.id=q.msg WHERE q.done IS NULL AND q.next<=?", (now,))]
            for r in rows:
                if not _work(now, v):
                    con.execute("UPDATE question SET next=? WHERE msg=?", (_due(now, v), r["msg"]))
                    continue
                if con.execute("UPDATE question SET next=? WHERE msg=? AND next<=? AND done IS NULL", (now + 3600, r["msg"], now)).rowcount != 1:
                    continue
                if _raise(cfg, con, r, now, True):
                    n += 1
                else:
                    con.execute("UPDATE question SET next=? WHERE msg=?", (now + 3650 * 86400, r["msg"]))      # no one above — it waits with the top person
        finally:
            con.close()
    return n


def question_state(cfg, pid, cid):
    """For the page: {message id: {"st": a status line, "done", "ok": may close, "up": may pass up, "mine": I asked}} — never the text."""
    cv = conv(cfg, cid)
    P = people(cfg)
    if not cv or cv["kind"] == "dm" or not can_see(cfg, pid, cv, P):
        return {}
    t = tx(cfg)
    with _L:
        con = _db(cfg)
        try:
            rows = [dict(r) for r in con.execute("SELECT q.* FROM question q JOIN msg m ON m.id=q.msg WHERE m.conv=?", (cid,))]
        finally:
            con.close()
    out = {}
    for r in rows:
        if r["done"]:
            st = t["q_withdrawn"].format(t=_hm(r["done"])) if r["done_by"] == r["by"] else t["q_solved"].format(n=_name(cfg, r["done_by"]), t=_hm(r["done"]))
            out[str(r["msg"])] = {"st": st, "done": True, "ok": False, "up": False, "mine": False}
            continue
        up = [i for i in (r["up"] or "").split(",") if i]
        st = t["q_wait"].format(n=_name(cfg, r["who"]), t=_hm(r["ts"])) + (t["q_via"].format(n=", ".join(_name(cfg, i) for i in up)) if up else "")
        out[str(r["msg"])] = {"st": st, "done": False, "ok": _may_close(cfg, pid, r, P), "mine": pid == r["by"],
                              "up": pid == r["who"] and bool(_above(cfg, r["who"], cv, skip=set(up) | {r["by"], r["who"]}, P=P))}
    return out


def question_open(cfg, pid):
    """Questions waiting for MY answer: [{"mid", "cid", "from", "t"}]."""
    with _L:
        con = _db(cfg)
        try:
            rows = con.execute("SELECT q.msg, q.by, q.ts, m.conv FROM question q JOIN msg m ON m.id=q.msg WHERE q.who=? AND q.done IS NULL ORDER BY q.ts", (pid,)).fetchall()
        finally:
            con.close()
    return [{"mid": r["msg"], "cid": r["conv"], "from": _name(cfg, r["by"]), "t": _hm(r["ts"])} for r in rows]


def watch(cfg, pid):
    """For a person in charge: what is still open in the conversations they see (other people's private ones — never).
    {"urgent": urgent messages without «Seen», "questions": questions without an answer, "rows": [...]} — never the text."""
    P = people(cfg)
    with _L:
        con = _db(cfg)
        try:
            rows = [dict(r) for r in con.execute("SELECT s.msg, s.by, s.who, s.ts, m.conv, 'u' AS k FROM urgent s JOIN msg m ON m.id=s.msg WHERE s.seen IS NULL")]
            rows += [dict(r) for r in con.execute("SELECT q.msg, q.by, q.who, q.ts, m.conv, 'q' AS k FROM question q JOIN msg m ON m.id=q.msg WHERE q.done IS NULL")]
            cvs = {r["id"]: dict(r) for r in con.execute("SELECT * FROM conv")}
            mute = _prefs(con, pid).get("mute") or []
        finally:
            con.close()
    out = []
    for r in sorted(rows, key=lambda x: x["ts"]):
        cv = cvs.get(r["conv"])
        if not cv or not can_see(cfg, pid, cv, P):
            continue
        if cv["id"] in mute and r["who"] != pid:                 # a muted conversation — other people's matters in it are not shown
            continue
        if cv["kind"] == "dm" and pid not in (r["by"], r["who"]):
            continue
        out.append({"cid": cv["id"], "title": title_for(cfg, cv, pid), "kind": r["k"], "from": _name(cfg, r["by"]), "to": _name(cfg, r["who"]),
                    "t": _hm(r["ts"]), "me": r["who"] == pid})
    return {"urgent": sum(1 for x in out if x["kind"] == "u"), "questions": sum(1 for x in out if x["kind"] == "q"), "rows": out}


def counts(cfg, pid):
    """Numbers for the app icon and the page title: new — new messages (by the person's settings), u — urgent for me, q — questions for me."""
    u, q, qt = len(urgent_open(cfg, pid)), len(question_open(cfg, pid)), quiet(cfg, pid)
    n = 0 if qt else unread_total(cfg, pid)
    f = box_n(cfg, pid)                  # 0.77.1: invoices and tasks that came since the person last opened their page
    return {"n": n + u + (0 if qt else q) + f, "new": n, "u": u, "q": q, "f": f, "quiet": qt}


def push_hint(cfg):
    """0.77.1: a card for the first page — shown by the page itself only on a device where notifications are not allowed yet
    (a newly installed icon starts without them). One tap leads to the settings with the button."""
    if not push_on(cfg):
        return ""
    t = tx(cfg)
    return (f'<div class="card" id="pnh" style="display:none;border-left:4px solid #8B5CF6">{escape(t["dev_hint"])} '
            f'<a href="/m/chat/prefs" style="font-weight:600">{escape(t["dev_btn"])}</a></div>')


PUSH_HINT_JS = ("(function(){var h=document.getElementById('pnh');if(h&&window.Notification&&'PushManager' in window&&'serviceWorker' in navigator"
                "&&Notification.permission!=='granted')h.style.display='block'})();")


# ---------------------------------------------------------------- invoices and tasks on the app icon (0.77.1)
BOX_KINDS = ("s", "d", "p")    # s — an invoice is waiting to be read, d — a new task, p — no posts for some days (0.78)


def box_n(cfg, pid):
    """How many invoices and tasks came to the person since they last opened their page /m."""
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT n FROM box WHERE uid=?", (pid,)).fetchone()
            return int(r[0]) if r else 0
        finally:
            con.close()


def box_clear(cfg, pid):
    """The person opened their page: the invoices and tasks are seen, the number on the icon goes down. → what it was."""
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT n FROM box WHERE uid=?", (pid,)).fetchone()
            con.execute("DELETE FROM box WHERE uid=?", (pid,))
            return int(r[0]) if r else 0
        finally:
            con.close()


def box_add(cfg, pid, kind, k=1, wait=None, to=None):
    """An invoice (s) or a task (d): +k on the app icon and one fixed line to the person's devices — never a name, a sum
    or the text. During the person's quiet time only the number grows. wait: a short script (the mail check) must not end
    before the signal has gone; by default the main thread waits, a page request does not. → how many devices."""
    if kind not in BOX_KINDS or pid not in people(cfg):
        return 0
    with _L:
        con = _db(cfg)
        try:
            con.execute("INSERT INTO box(uid,n,ts) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET n=n+excluded.n, ts=excluded.ts",
                        (pid, max(1, int(k)), time.time()))
        finally:
            con.close()
    if quiet(cfg, pid):
        return 0
    if wait is None:
        wait = threading.current_thread() is threading.main_thread()
    return _wpush(cfg, pid, kind, wait=wait, to=to if C.AT_RX.match(to or "") else None)   # 1.1.26: a task opens at its card


# ---------------------------------------------------------------- notifications on the device (0.48, scripts/web_push.py)
_WPT = {}             # (folder, person) → time of the last ordinary signal


def push_on(cfg):
    """channels.chat.device_push — on with the chat unless false. A person still turns it on themselves, on their own device."""
    return (C.ccfg(cfg).get("chat") or {}).get("device_push") is not False


def push_title(cfg):
    """channels.chat.push_title — the first line of every notification on a device (default «FLOKTRON»). Two installations
    that reach the same phone (an office computer and a rented server) can each sign their own, e.g. «FLOKTRON · server»."""
    v = " ".join(str((C.ccfg(cfg).get("chat") or {}).get("push_title") or "").split())[:40]
    return v or "FLOKTRON"


def _wkey(cfg):
    """The sender's key — one per installation, next to the base (mode 0600). → (private hex, public base64url)."""
    p = os.path.join(home(cfg), "push_key.json")
    with _L:
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            return d["priv"], d["pub"]
        except (OSError, ValueError, KeyError):
            pass
        priv, pub = WP.keypair()
        os.makedirs(home(cfg), mode=0o700, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"priv": priv, "pub": pub, "made": time.strftime("%Y-%m-%d")}, f)
        return priv, pub


def push_sub(cfg, pid, d):
    """A device subscribed: the address of its delivery service and the device's two keys. Known services only; 5 devices per person."""
    t = tx(cfg)
    if not push_on(cfg) or pid not in people(cfg):
        return t["wp_off"]
    ep, p, a = str(d.get("ep") or ""), str(d.get("p") or ""), str(d.get("a") or "")
    if not WP.allowed(ep):
        return t["wp_browser"]
    try:
        WP.point(WP.ub64(p))
        if len(WP.ub64(a)) != 16:
            raise ValueError
    except ValueError:
        return t["wp_key"]
    with _L:
        con = _db(cfg)
        try:
            con.execute("INSERT OR REPLACE INTO push(ep,uid,p,a,ts) VALUES(?,?,?,?,?)", (ep, pid, p, a, time.time()))
            for (e,) in con.execute("SELECT ep FROM push WHERE uid=? ORDER BY ts DESC LIMIT -1 OFFSET 5", (pid,)).fetchall():
                con.execute("DELETE FROM push WHERE ep=?", (e,))
        finally:
            con.close()
    return ""


def push_unsub(cfg, pid, ep):
    with _L:
        con = _db(cfg)
        try:
            con.execute("DELETE FROM push WHERE ep=? AND uid=?", (str(ep or ""), pid))
        finally:
            con.close()
    return ""


def push_test(cfg, pid):
    """1.1.4: «Check» — a test signal to each device of the person, waiting for the delivery service's answer. "" when at
    least one device's service accepted it (201); otherwise a line with the answers, so a silent phone is no longer «sent»."""
    t = tx(cfg)
    codes = _wpush(cfg, pid, "t", wait=True)
    if not codes:
        return t["wp_none"]
    if any(200 <= c < 300 for c in codes):
        return ""
    return t["wp_refused"].format(c=", ".join(str(c) if c else "—" for c in codes))


def push_count(cfg, pid):
    with _L:
        con = _db(cfg)
        try:
            return con.execute("SELECT COUNT(*) FROM push WHERE uid=?", (pid,)).fetchone()[0]
        finally:
            con.close()


def _wpush(cfg, pid, kind, wait=False, body=None, to=None):
    """A signal to the person's devices: the kind (m — a message, v — a question, u — urgent, t — a test), the number for the
    app icon and one fixed line — for urgent, the sender's first name (1.0.8). Never message text. Ordinary ones — at most one a minute per person. → how many devices."""
    if kind in ("m", "v", "u"):
        tg_call(cfg, pid, kind)          # 0.57: the same moment and the same quiet rules as the device signal
    if not push_on(cfg):
        return 0
    t, now = tx(cfg), time.time()
    with _L:
        con = _db(cfg)
        try:
            subs = [dict(r) for r in con.execute("SELECT ep, p, a FROM push WHERE uid=?", (pid,))]
        finally:
            con.close()
        if not subs:
            return 0
        if kind == "m":
            if now - _WPT.get((home(cfg), pid), 0) < 60:
                return len(subs)
            _WPT[(home(cfg), pid)] = now
    try:
        n = counts(cfg, pid)["n"]
    except (sqlite3.Error, OSError):
        n = 0
    body = body or {"m": t["wp_m"], "v": t["q_push"], "u": t["urg_push"], "t": t["wp_t"], "s": t["wp_s"], "d": t["wp_d"], "p": t["wp_p"]}.get(kind, t["wp_m"])
    to = to or ("/m" if kind in BOX_KINDS else "/m/chat")     # 0.81: a place request brings its own line and opens the page of tasks             # 0.77.1: an invoice or a task opens the page of tasks
    pl = {"k": kind, "n": n, "b": body, "to": to, "ti": push_title(cfg)}
    urg = "high"   # 0.68.1: Android holds «normal» back for minutes while the phone sleeps; the signal is rare (ordinary — once a minute) and always shown
    pub = (C.ccfg(cfg)["web"].get("public_url") or "").rstrip("/")
    pub = pub if pub.startswith("https:") else ""
    if pub:                                                   # a phone that shows the line by itself reads it from here
        pl.update({"web_push": 8030, "notification": {"title": pl["ti"], "body": body, "navigate": pub + to, "app_badge": str(n),
                                                 "tag": "fk-" + kind, "mutable": True}})   # 0.99.75: one per kind; the service worker shows it, so a page can close it
    out = cfg.get("_outbox")
    if out:
        for x in subs:
            C._append(os.path.join(out, "web_push.jsonl"), {"url": x["ep"], "urgency": urg, "payload": pl})
        return [201] * len(subs) if wait else len(subs)
    key = _wkey(cfg)
    codes = []

    def go():
        for x in subs:
            code = 0
            try:
                code = WP.send(x["ep"], x["p"], x["a"], pl, key[0], pub, urg, {"t": 120, "c": 60}.get(kind, 3600))   # 1.1.4: a call is not delivered late
                if code in (404, 410):                            # the device unsubscribed
                    push_unsub(cfg, pid, x["ep"])
            except Exception:  # noqa: BLE001  # nosec B110 — a signal that did not go is not retried and nothing about it is logged
                pass
            codes.append(code)
    if wait:                                                  # 1.1.4: «Check» waits and says what the delivery service answered
        go()
        return codes
    else:
        threading.Thread(target=go, daemon=True).start()
    return len(subs)


def delete(cfg, pid, mid):
    """«Delete for everyone»: one's own — anyone; any work message — the boss. The text leaves the base at once."""
    t = tx(cfg)
    with _L:
        con = _db(cfg)
        try:
            r = con.execute("SELECT conv, uid, kind FROM msg WHERE id=?", (int(mid),)).fetchone()
            if not r:
                return t["gone"]
            cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
            P = people(cfg)
            if not can_see(cfg, pid, cv, P) or r["kind"] == "sys" or not (r["uid"] == pid or (cv["kind"] != "dm" and is_boss(P.get(pid)))):
                return t["no_access"]
            _drop(cfg, con, [int(mid)])
            con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), pid, r["conv"], 1, "own" if r["uid"] == pid else "boss"))
        finally:
            con.close()
    return ""


def clear(cfg, pid, cid):
    """Clear a whole conversation: a work one — the boss; a private one — either of the two (for both)."""
    t, cv = tx(cfg), conv(cfg, cid)
    if not cv or not can_see(cfg, pid, cv) or not (cv["kind"] == "dm" or is_boss(people(cfg).get(pid))):
        return t["no_access"]
    with _L:
        con = _db(cfg)
        try:
            n = _drop(cfg, con, [x[0] for x in con.execute("SELECT id FROM msg WHERE conv=?", (cid,)).fetchall()])
            con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), pid, cid, n, "cleared"))
            con.execute("VACUUM")
        finally:
            con.close()
    return ""


def purge(cfg, force=False):
    """Delete what is older than its time. At most once an hour (force — now)."""
    k = home(cfg)
    if not force and time.time() - _PURGED.get(k, 0) < 3600:
        return 0
    _PURGED[k] = time.time()
    s, now = scfg(cfg), time.time()
    lim, flim = now - s["keep_days"] * 86400, now - s["file_days"] * 86400
    keep = set()
    try:                                                 # 0.49: the conversation of a live site is not deleted by age (scripts/sites.py)
        import sites
        if sites.enabled(cfg):
            keep = sites.keep_convs(cfg)
    except Exception:  # noqa: BLE001 — the clean-up never falls because of the sites
        keep = set()
    with _L:
        con = _db(cfg)
        try:
            old = [x[0] for x in con.execute("SELECT id, conv FROM msg WHERE ts<? AND (id NOT IN (SELECT msg FROM att WHERE mime NOT LIKE 'audio/%') OR ts<?)", (lim, flim)).fetchall()
                   if x[1] not in keep]
            for cv in con.execute("SELECT id, ttl FROM conv WHERE kind='dm'").fetchall():        # private — their own time
                dl = now - (cv["ttl"] or s["dm_days"]) * 86400
                old += [x[0] for x in con.execute("SELECT id FROM msg WHERE conv=? AND ts<?", (cv["id"], dl)).fetchall()]      # with their files
            n = _drop(cfg, con, sorted(set(old)))
            known = {x[0] for x in con.execute("SELECT fid FROM att")}
            if os.path.isdir(files_dir(cfg)):                            # half-uploaded or lost files older than a day
                for f in os.listdir(files_dir(cfg)):
                    fp = os.path.join(files_dir(cfg), f)
                    try:
                        if f not in known and now - os.path.getmtime(fp) > 86400:
                            os.remove(fp)
                    except OSError:
                        pass
            con.execute("DELETE FROM dellog WHERE ts<?", (now - s["log_days"] * 86400,))
            if n:
                con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (now, "FLOKTRON", "*", n, "auto"))
            n2 = _tidy_gone(cfg, con)                    # 0.99.45: the keys and devices of people no longer in the team
            try:                                             # 1.1.27: contacts of people switched off long ago
                import team
                team.archive_term(cfg)
            except Exception:  # noqa: BLE001 — the desk repeats it when «Team» is opened
                pass
            if n or n2:
                con.execute("VACUUM")
        finally:
            con.close()
    return n


# ---------------------------------------------------------------- 0.99.45: the archive of conversations, people who left
def _kept_ids(cfg):
    """Everyone still in the company: in config.yaml / on the desk, plus those switched off «to the archive» on the desk
    (they may come back). None — when it cannot be said for sure (no manager found): then nothing is tidied."""
    P = C.people(cfg)
    if not any(u.get("manager") for u in P.values()):
        return None
    keep = set(P)
    try:
        import team
        keep |= {k.rstrip("_") for k in team.archive_load(cfg)}
    except Exception:  # noqa: BLE001 — without the desk's archive nothing of the switched-off is tidied: keep them all
        return None
    return keep


def _wipe(cfg, con, cids):
    """Delete conversations for good: messages, files, marks — and the conversation itself."""
    n = 0
    for cid in cids:
        n += _drop(cfg, con, [x[0] for x in con.execute("SELECT id FROM msg WHERE conv=?", (cid,)).fetchall()])
        con.execute("DELETE FROM seen WHERE conv=?", (cid,))
        con.execute("DELETE FROM conv WHERE id=?", (cid,))
    return n


def _tidy_gone(cfg, con):
    """Once an hour, with the clean-up: the device keys and notification subscriptions of people no longer in the company
    are deleted, and private conversations where both people left — together with their messages."""
    keep = _kept_ids(cfg)
    if keep is None:
        return 0
    n = 0
    for tb in ("dkey", "push"):
        for (uid,) in con.execute(f"SELECT DISTINCT uid FROM {tb}").fetchall():     # nosec B608 — the table names are ours
            if uid not in keep:
                n += con.execute(f"DELETE FROM {tb} WHERE uid=?", (uid,)).rowcount     # nosec B608
    both = [r["id"] for r in con.execute("SELECT id, a, b FROM conv WHERE kind='dm'").fetchall() if r["a"] not in keep and r["b"] not in keep]
    if both:
        k = _wipe(cfg, con, both)
        con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), "FLOKTRON", "*", k, "left"))
        n += len(both)
    return n


def forget(cfg, uid, wipe=False, private=False):
    """A person switched off or taken out on the desk (scripts/team.py): their device keys and notification subscriptions go
    at once — the old devices can no longer read new private messages. wipe — «Delete for good»: their private and task
    conversations are deleted too. 1.1.27: private — «Switch off»: their private conversations, their own settings and
    «About me» are deleted at once; task conversations stay. Someone still in the company is never touched."""
    uid = str(uid or "")
    if (wipe or private) and PID_RX.match(uid) and uid not in C.people(cfg):
        try:
            import about_me                                # «👤 About me» goes with the record
            about_me.forget(cfg, uid)
        except Exception:  # noqa: BLE001
            pass
    if not PID_RX.match(uid) or uid in C.people(cfg) or not os.path.exists(os.path.join(home(cfg), "chat.db")):
        return 0
    with _L:
        con = _db(cfg)
        try:
            n = 0
            for tb in ("dkey", "push", "box"):
                n += con.execute(f"DELETE FROM {tb} WHERE uid=?", (uid,)).rowcount     # nosec B608 — the table names are ours
            con.execute("DELETE FROM dmwait WHERE a=? OR b=?", (uid, uid))
            if wipe:
                cids = [r[0] for r in con.execute("SELECT id FROM conv WHERE (kind='dm' AND (a=? OR b=?)) OR (kind='task' AND a=?)", (uid, uid, uid)).fetchall()]
                k = _wipe(cfg, con, cids)
                con.execute("DELETE FROM seen WHERE uid=?", (uid,))
                con.execute("DELETE FROM joined WHERE uid=?", (uid,))
                con.execute("DELETE FROM prefs WHERE uid=?", (uid,))
                con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), "FLOKTRON", "*", k, "left"))
                n += len(cids)
            elif private:                                    # 1.1.27: switched off — nothing private is kept; the work stays
                cids = [r[0] for r in con.execute("SELECT id FROM conv WHERE kind='dm' AND (a=? OR b=?)", (uid, uid)).fetchall()]
                k = _wipe(cfg, con, cids)
                con.execute("DELETE FROM prefs WHERE uid=?", (uid,))
                con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), "FLOKTRON", "*", k, "switched off"))
                n += len(cids)
            return n
        finally:
            con.close()


def used_ids(cfg):
    """Ids that still have conversations — the desk gives a new person another id (an old private conversation never opens
    to a newcomer with the same first name)."""
    if not os.path.exists(os.path.join(home(cfg), "chat.db")):
        return set()
    with _L:
        con = _db(cfg)
        try:
            out = set()
            for r in con.execute("SELECT a, b FROM conv WHERE kind IN ('dm', 'task')").fetchall():
                out.update(x for x in (r["a"], r["b"]) if x)
            return out
        finally:
            con.close()


def _who(cfg, pid, arch):
    u = C.person(cfg, pid)
    if u:
        return first_name(u, pid)
    for k, v in arch.items():
        if k.rstrip("_") == pid:
            return first_name(v, pid)
    return pid


def arch_list(cfg, pid):
    """For the manager: the conversations in the archive — names, number of messages and dates, NEVER the text."""
    P = people(cfg)
    if not is_boss(P.get(pid)):
        return []
    try:
        import team
        arch = team.archive_load(cfg)
    except Exception:  # noqa: BLE001
        arch = {}
    t, out = tx(cfg), []
    with _L:
        con = _db(cfg)
        try:
            for r in con.execute("SELECT * FROM conv WHERE kind<>'all'").fetchall():
                cv = dict(r)
                g = gone(cv, P)
                if not (cv.get("arch") or g):
                    continue
                m = con.execute("SELECT COUNT(*), MAX(ts) FROM msg WHERE conv=? AND kind<>'sys'", (cv["id"],)).fetchone()
                if not m[0] and not cv.get("arch"):
                    continue                                     # an empty conversation of someone who left — nothing to keep
                if cv["kind"] == "dm":
                    title = "👤 " + _who(cfg, cv["a"], arch) + " ↔ " + _who(cfg, cv["b"], arch)
                elif cv["kind"] == "task":
                    title = "📌 " + cv["title"] + " · " + _who(cfg, cv["a"], arch)
                else:
                    title = "🛠 " + cv["title"]
                ts = m[1] or cv["created"]
                out.append({"id": cv["id"], "title": title, "n": m[0], "gone": g, "arch": bool(cv.get("arch")), "ts": ts,
                            "last": datetime.datetime.fromtimestamp(ts).strftime("%d.%m.%Y"),
                            "why": t["arch_gone"] if g else t["arch_since"].format(d=datetime.datetime.fromtimestamp(cv["arch"]).strftime("%d.%m.%Y"))})
        finally:
            con.close()
    return sorted(out, key=lambda x: -x["ts"])


def arch_set(cfg, pid, cid, on):
    """The manager puts a conversation into the archive (on) or brings it back. «Whole team» — never; someone else's private
    conversation — only once one of the two has left the team."""
    t, cv, P = tx(cfg), conv(cfg, cid), people(cfg)
    if not cv or not is_boss(P.get(pid)) or cv["kind"] == "all":
        return t["no_access"]
    if cv["kind"] == "dm" and pid not in (cv["a"], cv["b"]) and not gone(cv, P):
        return t["no_access"]
    with _L:
        con = _db(cfg)
        try:
            if on:
                con.execute("UPDATE conv SET arch=?, arch_by=? WHERE id=?", (time.time(), pid, cid))
            else:
                con.execute("UPDATE conv SET arch=NULL, arch_by=NULL WHERE id=?", (cid,))
        finally:
            con.close()
    return ""


def arch_purge(cfg, pid, cid):
    """«✖ Delete» in the archive: the conversation with its messages and files — for good, after a confirmation on the page."""
    t, cv, P = tx(cfg), conv(cfg, cid), people(cfg)
    if not cv or not is_boss(P.get(pid)) or cv["kind"] == "all":
        return t["no_access"]
    if not (cv.get("arch") or gone(cv, P)):
        return t["arch_first"]
    with _L:
        con = _db(cfg)
        try:
            n = _wipe(cfg, con, [cid])
            con.execute("INSERT INTO dellog VALUES(?,?,?,?,?)", (time.time(), pid, cid, n, "archive"))
            con.execute("VACUUM")
        finally:
            con.close()
    return ""


def fresh_titles(cfg, h):
    """0.99.45: the desk shows the dashboard file made earlier — the names of the conversations in it are put fresh on every
    showing (a renamed person, a conversation gone to the archive), so the dashboard never lags behind the team."""
    if 'data-cv="' not in h:
        return h
    try:
        P = people(cfg)
        b = next((i for i, x in P.items() if is_boss(x)), None)
        cur = {x["id"]: x["title"] for x in list_for(cfg, b)} if b else {}
    except Exception:  # noqa: BLE001 — the dashboard is shown as it was made
        return h
    arc = tx(cfg)["arch_row"]
    return re.sub(r'<span data-cv="([A-Za-z0-9_-]{1,40})">[^<]*</span>',
                  lambda m: f'<span data-cv="{m.group(1)}">{escape(cur.get(m.group(1)) or arc)}</span>', h)


def _push(cfg, pid, cid, by=None):
    """«New message» — nothing else: no name, no text. 0.48: by the person's own settings; to their own device if they turned
    that on (scripts/web_push.py), otherwise the push of their channel (channels.push with an empty word)."""
    if not wants(cfg, pid, cid, by) or _wpush(cfg, pid, "m"):
        return
    u = C.person(cfg, pid)
    if not u or not u["push"]:
        return
    now, k = time.time(), (home(cfg), pid, cid)
    with _L:
        if now - _PUSHED.get(k, 0) < 90:                 # do not ring for every message in a row
            return
        _PUSHED[k] = now
    out = cfg.get("_outbox")
    if out:
        C.push(cfg, u, "", out)
    else:
        threading.Thread(target=C.push, args=(cfg, u, ""), daemon=True).start()


# ---------------------------------------------------------------- the dashboard block and the card on the tasks page
def dash(cfg):
    """For the dashboard on the office computer: conversation titles and counters — NEVER message text."""
    P = people(cfg)
    b = next((i for i, x in P.items() if is_boss(x)), None)
    if not b:
        return None
    lst = list_for(cfg, b)
    t, w = tx(cfg), watch(cfg, b)
    no = not_opened(cfg)
    return {"person": b, "total": sum(x["n"] for x in lst), "people": len(P), "urgent": w["urgent"], "questions": w["questions"], "quiet": quiet(cfg, b), "port": int(C.ccfg(cfg)["web"]["port"]),
            "late": no["n"], "late_who": no["who"],
            "L": {"late": t["d_late"], "title": t["card"], "open": t["d_open"], "none": t["d_none"], "note": t["d_note"], "new": t["new"], "urgent": t["urgent"], "ask": t["ask"]},
            "rows": [_dash_row(x) for x in lst[:8]],
            # 0.99.18: the dashboard folds the crews' conversations into one line «Crews and offices (N)»
            "groups": [_dash_row(x) for x in lst if x["kind"] == "team"], "rest": [_dash_row(x) for x in lst if x["kind"] != "team"][:8],
            "groups_title": DASH_GROUPS.get(C.lang_of(cfg) if C.lang_of(cfg) in ("en", "lv", "ru") else "en", DASH_GROUPS["en"])}   # 1.0.2: as on the pages


DASH_GROUPS = {"en": "🏢 Crews and offices", "ru": "🏢 Офисы и группы", "lv": "🏢 Biroji un grupas", "de": "🏢 Büros und Gruppen", "lt": "🏢 Biurai ir grupės",
               "et": "🏢 Kontorid ja rühmad", "pl": "🏢 Biura i grupy", "es": "🏢 Oficinas y grupos", "fr": "🏢 Bureaux et équipes", "it": "🏢 Uffici e gruppi"}


def _dash_row(x):
    return {"id": x["id"], "title": x["title"], "unread": x["unread"], "kind": x["kind"],
            "when": datetime.datetime.fromtimestamp(x["ts"]).strftime("%d.%m %H:%M")}


def banners(cfg, pid):
    """0.99.57: the red «urgent» and the amber «waits for your answer» lines, each opening its conversation — the first thing
    on the page of tasks."""
    try:
        return _banner(cfg, pid) if pid in people(cfg) else ""
    except Exception:  # noqa: BLE001 — never breaks the page
        return ""


def card_link(cfg, u, banner=True):
    """The card «💬 Team chat · N new» at the top of the tasks page (0.99.57: banner=False — the banners are shown above)."""
    if u["id"] not in people(cfg):
        return ""
    t, n = tx(cfg), unread_total(cfg, u["id"])
    return (_banner(cfg, u["id"]) if banner else "") + (f'<a class="card" href="/m/chat" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["card"]}'
            + (f' · <span style="color:var(--acc)">{n} {t["new"]}</span>' if n else f' <span class="muted">{t["card_sub"]}</span>') + ' →</a>')


# ---------------------------------------------------------------- the page
def local(h):
    """A request from this very computer (not through the tunnel, not from the network)."""
    if (getattr(h, "client_address", None) or ("",))[0] not in ("127.0.0.1", "::1"):
        return False
    if any(h.headers.get(x) for x in ("Cf-Ray", "Cf-Connecting-Ip", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto",
                                      "Forwarded", "Cf-Access-Jwt-Assertion")):
        return False
    return (h.headers.get("Host") or "").split(":")[0].lower() in ("127.0.0.1", "localhost")


def _origin_ok(h):
    o = h.headers.get("Origin")
    return not o or (urllib.parse.urlsplit(o).netloc or "").lower() == (h.headers.get("Host") or "").lower()


def _csp(nonce):
    return {"Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' blob:; "
                                       "connect-src 'self'; media-src blob:; manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'"}


def _js(v):
    return json.dumps(v, ensure_ascii=False).replace("<", "\\u003c")


CSS = """.cv{display:block;text-decoration:none;color:var(--ink)}.cv .u{float:right;background:var(--acc);color:#fff;border-radius:999px;font-size:13px;font-weight:700;padding:1px 9px}
.cv .l{color:var(--mut);font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
.top{display:flex;gap:8px;align-items:center;margin:4px 0 8px}.top a{color:var(--acc);text-decoration:none;font-weight:600}
.top.stk{position:-webkit-sticky;position:sticky;top:var(--fkt,0px);z-index:30;background:var(--bg);margin:0 -16px 8px;padding:6px 16px;box-shadow:0 2px 6px rgba(0,0,0,.08)}.top.stk>a,.top.stk>button{flex:none;white-space:nowrap}.top.stk b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.clb{border:1px solid var(--line);background:var(--card);border-radius:10px;min-width:44px;min-height:38px;font-size:18px;line-height:1;padding:0 8px}
#ms{display:flex;flex-direction:column;gap:8px;padding-bottom:150px}
.m{max-width:85%;background:var(--card);border:1px solid var(--line);border-radius:14px 14px 14px 4px;padding:8px 11px;align-self:flex-start}
.m.me{align-self:flex-end;background:#1A365D;color:#fff;border-color:#1A365D;border-radius:14px 14px 4px 14px}
.m .w{font-size:12px;font-weight:700;color:var(--acc)}.m.me .w{display:none}.m .w.dm{cursor:pointer;text-decoration:underline;text-underline-offset:2px;padding:4px 0}.m .x{white-space:pre-wrap;overflow-wrap:anywhere}
.m .f{font-size:11px;opacity:.85;margin-top:3px;display:flex;gap:10px;justify-content:flex-end}.m .f button{background:none;border:0;color:inherit;font-size:12px;padding:0;text-decoration:underline;cursor:pointer}
.m .q{font-size:13px;border-left:3px solid var(--acc);padding-left:7px;margin-bottom:4px;opacity:.85;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#bar{position:fixed;left:0;right:0;bottom:0;background:var(--bg);border-top:1px solid var(--line);padding:8px 16px calc(8px + env(safe-area-inset-bottom))}
#rp{display:none;font-size:13px;color:var(--mut);margin-bottom:6px}#rp button{background:none;border:0;color:var(--acc);font-size:13px}
#bar .r{display:flex;gap:8px}#tx{flex:1;min-height:44px;max-height:140px;border:1px solid var(--line);border-radius:12px;padding:10px;font-family:inherit;font-size:16px;line-height:1.35;background:var(--card);color:var(--ink);resize:none}
#sd{border:0;border-radius:12px;background:var(--okb);color:#fff;font-size:16px;font-weight:700;padding:0 16px}
.m img.im{display:block;max-width:100%;max-height:340px;border-radius:10px;margin:4px 0}.m a.fa{color:inherit;display:block;font-weight:600;margin:4px 0}
.sn{font-size:11px;opacity:.85;margin-top:3px}.tk{font-size:13px;font-weight:600;margin-top:5px;white-space:pre-line;color:var(--ok)}.tk button{margin-left:8px;border:0;border-radius:999px;background:var(--okb);color:#fff;font-size:14px;font-weight:700;padding:5px 14px}.m.me .tk{color:#bfe6a8}
#at{border:1px solid var(--line);background:var(--card);border-radius:12px;font-size:20px;padding:0 10px}
#md{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;align-items:flex-end;z-index:9}#md .mb{background:var(--bg);width:100%;max-height:75vh;overflow:auto;border-radius:16px 16px 0 0;padding:14px 16px calc(14px + env(safe-area-inset-bottom))}
.mh{font-weight:700;margin-bottom:8px}.mi{display:block;width:100%;text-align:left;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:10px;padding:11px 12px;margin:6px 0;font-size:15px}
.mx{width:100%;border:0;background:none;color:var(--acc);font-size:16px;padding:12px}#md .muted{margin-top:8px}
.l2{padding:4px 0}.lb{background:none;border:0;color:var(--acc);font-size:13px;padding:0;text-decoration:underline}.sy{align-self:center;font-size:12px;color:var(--mut);text-align:center;max-width:90%}.e2{font-size:12px;color:var(--ok);font-weight:600}
.m .f{flex-wrap:wrap}.m .f span{white-space:nowrap}.rx{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}.rx:empty{display:none}.rc{border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:999px;font-size:13px;padding:1px 8px;cursor:pointer}.rc.my{border-color:var(--acc);background:#ede9fe;color:#1A365D;font-weight:700}
.rk{display:none;gap:2px;margin-top:5px;flex-wrap:wrap}.rk button{border:0;background:none;font-size:22px;padding:2px 5px;cursor:pointer}
#em{border:1px solid var(--line);background:var(--card);border-radius:12px;font-size:20px;padding:0 8px}#ep{display:none;flex-wrap:wrap;gap:2px;margin-bottom:6px;max-height:128px;overflow:auto}#ep button{border:0;background:none;font-size:24px;padding:3px 6px;cursor:pointer}
.m.urg{border:2px solid #dc2626}.ur{display:none;font-size:13px;font-weight:700;color:var(--bad);margin-top:5px}.m.me .ur{color:#fecaca}.ur button{margin-left:8px;border:0;border-radius:999px;background:#dc2626;color:#fff;font-size:14px;font-weight:700;padding:5px 14px}#ug{border:1px solid var(--line);background:var(--card);border-radius:12px;font-size:18px;padding:0 8px}#bar.ug #ug{background:#dc2626;border-color:#dc2626}#bar.ug #tx{border:2px solid #dc2626}#ugl{display:none;font-size:13px;font-weight:700;color:var(--bad);margin-bottom:6px}#bar.ug #ugl{display:block}
#pq{display:block;width:100%;box-sizing:border-box;padding:10px 12px;margin:0 0 10px;border:1px solid var(--line);border-radius:12px;font:inherit;font-size:16px;background:var(--card);color:var(--ink)}
.cl{padding:4px 12px}.cvr{display:block;text-decoration:none;color:var(--ink);padding:9px 0;border-bottom:1px solid var(--line);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cl>a.cvr:last-of-type{border-bottom:0}
.cvr b{font-weight:600}.cvr .l{color:var(--mut);font-size:14px;margin-left:6px}.cvr .u{float:right;background:var(--acc);color:#fff;border-radius:999px;font-size:13px;font-weight:700;padding:1px 9px;margin-left:6px}.cvr .mu{float:right;margin-left:6px;opacity:.6}
#cvm>summary,#ppl>summary{cursor:pointer}#cvm>summary{color:var(--acc);font-weight:600;padding:10px 0}#cvm .cvr:first-of-type{border-top:1px solid var(--line)}#ppl .pp{margin-top:8px}
.pp{display:flex;flex-wrap:wrap;gap:6px}.pp button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:7px 12px;font-size:14px}
.vp{display:none;margin-top:6px;font-size:14px;font-weight:700;color:var(--wrn,#b45309)}.m.me .vp{color:#fcd34d}.vp button{margin-left:8px;border:0;border-radius:999px;background:#b45309;color:#fff;font-weight:700;font-size:14px;padding:5px 12px}.vp button.g{background:var(--okb)}
.m.vq{box-shadow:0 0 0 2px #f59e0b}#bar.vq #tx{box-shadow:0 0 0 2px #f59e0b}#bar.vq #ugl{display:block;color:var(--wrn,#b45309)}#vq{border:1px solid var(--line);background:var(--card);border-radius:12px}#bar.vq #vq{background:#f59e0b;border-color:#f59e0b}
#bar .r{gap:6px}#at,#em,#ug,#vq{font-size:17px;padding:0;min-width:0;width:38px;flex:none}#sd{padding:0 13px}
.cv .mu{float:right;margin-left:6px;opacity:.6}h2 .nl{float:right;font-size:14px;font-weight:600;text-transform:none;letter-spacing:0;color:var(--acc);text-decoration:none}
.ns label{display:block;padding:7px 0}.ns .row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}.ns .row button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:7px 12px;font-weight:600}.ns select{font-size:16px;padding:6px;border-radius:8px}
.m .vo{margin:4px 0}.m .vo audio{display:block;width:240px;max-width:100%;height:40px}.m .vo span{font-size:12px;opacity:.85}
#rcl{display:none;align-items:center;gap:10px;font-weight:700;color:var(--bad);margin-bottom:6px}#bar.rc #rcl{display:flex}#bar.rc #tx,#bar.rc #at,#bar.rc #em,#bar.rc #ug,#bar.rc #vq{display:none}#bar.rc .r{justify-content:flex-end}#bar.rc #sd{min-height:44px;padding:0 26px;font-size:18px}
#rcx{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:7px 14px;font-size:14px;font-weight:600;margin-left:auto}
@media (max-width:420px){#em{display:none}#bar .r{gap:4px}#at,#ug,#vq{width:auto;padding:0 6px}#sd{padding:0 12px}#tx{min-width:0}}"""

# 1.1.0: a narrow phone (iPhone SE, ≤420 px) drops 🙂 from the input bar (the keyboard has emoji) and packs 📎🔴❓➤
# tighter, so the text field no longer folds into a column.

# The curtain: in a private conversation the messages are hidden while the page is in the background or out of focus,
# so the list of open apps shows a lock, not the text. It does NOT prevent a screenshot of an open conversation —
# no web page can — and the conversation itself says so (shot_note).
CUR_JS = """if(DM){(function(){var b=document.body,c=document.getElementById('cur');function cu(v){b.classList.toggle('cur',!!v)}
document.addEventListener('visibilitychange',function(){cu(document.hidden)});window.addEventListener('pagehide',function(){cu(true)});
window.addEventListener('blur',function(){cu(true)});window.addEventListener('focus',function(){cu(false)});
window.addEventListener('pageshow',function(){cu(document.hidden)});if(c)c.onclick=function(){cu(false)}})()}
"""
CUR_CSS = """#cur{display:none}body.cur #ms,body.cur #bar,body.cur #md{display:none!important}body.cur #cur{display:flex;min-height:55vh;align-items:center;justify-content:center;text-align:center;color:var(--mut);font-weight:600}.shn{font-size:12px;color:var(--mut);margin:-4px 0 10px}
"""

# Strict mode of a private conversation (off by default): the text is blurred and readable only while a finger or the
# mouse button is held on it; the viewer's own name with date and time lies over the conversation (drawn on the
# device, sent nowhere); on a computer the screenshot keys close the conversation with the curtain. It does NOT
# prevent a screenshot — it makes one less useful and shows whose it is. Deliberately simple: sharp while held,
# blurred when released — no guessing of a screenshot from how the finger moves, no viewing window, no timer.
STRICT_JS = """if(DM&&ST){(function(){var b=document.body,m=document.getElementById('ms'),w=document.getElementById('wm'),t0=0;b.classList.add('st');
function rd(v){if(v)t0=Date.now();b.classList.toggle('rd',!!v)}
m.addEventListener('touchstart',function(){rd(1)},{passive:true});['touchend','touchcancel'].forEach(function(n){window.addEventListener(n,function(e){if(!e.touches||!e.touches.length)rd(0)},{passive:true})});
m.addEventListener('mousedown',function(){rd(1)});window.addEventListener('mouseup',function(){rd(0)});window.addEventListener('blur',function(){rd(0)});
m.addEventListener('contextmenu',function(e){e.preventDefault()});m.addEventListener('click',function(e){if(t0&&Date.now()-t0>350){e.stopPropagation();e.preventDefault()}},true);
function p(n){return ('0'+n).slice(-2)}
function wm(){var d=new Date(),t=WM+' · '+p(d.getDate())+'.'+p(d.getMonth()+1)+'.'+d.getFullYear()+' '+p(d.getHours())+':'+p(d.getMinutes());w.textContent='';for(var i=0;i<90;i++){var x=document.createElement('span');x.textContent=t;w.appendChild(x)}}
wm();setInterval(wm,30000);
function shot(e){if((e.key||'')==='PrintScreen'||e.keyCode===44||(e.metaKey&&e.shiftKey)){rd(0);b.classList.add('cur')}}
window.addEventListener('keydown',shot,true);window.addEventListener('keyup',shot,true)})()}
"""
STRICT_CSS = """body.st #ms{filter:blur(7px);-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;transition:filter .12s}body.st.rd #ms{filter:none}#wm{display:none}body.st #wm{display:flex;flex-wrap:wrap;align-content:flex-start;gap:46px 34px;position:fixed;left:-25%;top:-25%;width:150%;height:150%;transform:rotate(-24deg);pointer-events:none;z-index:40;opacity:.16;color:var(--ink);font-size:13px;font-weight:600;overflow:hidden}body.cur #wm{display:none!important}
"""

JS_COMMON = """var U=%s,T=%s;function post(p,d){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':U},body:JSON.stringify(d)}).then(function(r){return r.json()})}
function msg(t){var m=document.getElementById('msg');m.textContent=t;m.style.display='flex';clearTimeout(window._mt);window._mt=setTimeout(function(){m.style.display='none'},Math.max(2500,String(t).length*70))}
var _hid=0;document.addEventListener('visibilitychange',function(){if(document.hidden)_hid=Date.now();else if(_hid&&Date.now()-_hid>600000&&!(window.fkCall&&fkCall.busy()))location.reload()});"""

E2E_JS = r"""var E2E=(function(){var S=crypto.subtle,en=new TextEncoder(),de=new TextDecoder(),ID='me-'+UID;
function b64(buf){var b=new Uint8Array(buf),s='';for(var i=0;i<b.length;i+=8192)s+=String.fromCharCode.apply(null,b.subarray(i,i+8192));return btoa(s).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')}
function ub(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';var r=atob(s),b=new Uint8Array(r.length);for(var i=0;i<r.length;i++)b[i]=r.charCodeAt(i);return b}
function db(){return new Promise(function(ok,no){var r=indexedDB.open('floktron-chat',1);r.onupgradeneeded=function(){r.result.createObjectStore('k')};r.onsuccess=function(){ok(r.result)};r.onerror=function(){no(r.error)}})}
function get(id){return db().then(function(d){return new Promise(function(ok,no){var t=d.transaction('k').objectStore('k').get(id);t.onsuccess=function(){ok(t.result)};t.onerror=function(){no(t.error)}})})}
function put(id,v){return db().then(function(d){return new Promise(function(ok,no){var t=d.transaction('k','readwrite');t.objectStore('k').put(v,id);t.oncomplete=function(){ok()};t.onerror=function(){no(t.error)}})})}
function label(){var u=navigator.userAgent;return /iPhone/.test(u)?'iPhone':/iPad/.test(u)?'iPad':/Android/.test(u)?'Android':/Macintosh/.test(u)?'Mac':/Windows/.test(u)?'Windows':'device'}
var M=null;function mine(){if(M)return M;M=get(ID).then(function(m){if(m)return m;
return S.generateKey({name:'ECDH',namedCurve:'P-256'},false,['deriveBits']).then(function(kp){return S.exportKey('jwk',kp.publicKey).then(function(j){
var dev=Array.prototype.map.call(crypto.getRandomValues(new Uint8Array(8)),function(x){return ('0'+x.toString(16)).slice(-2)}).join('');
var m={dev:dev,priv:kp.privateKey,pub:{kty:'EC',crv:'P-256',x:j.x,y:j.y},reg:false};return put(ID,m).then(function(){return m})})})});return M}
function reg(m){return post('/m/chat/key',{dev:m.dev,pub:m.pub,label:label()}).then(function(r){if(!r.ok)throw new Error(r.err);m.reg=true;return put(ID,m).then(function(){return m})})}
/*a new key every 7 days, signed by the key of the device; the old one is erased when the messages under it have run out*/
var WK='wk-'+UID,DAY=864e5,EC={name:'ECDSA',namedCurve:'P-256'},SG={name:'ECDSA',hash:'SHA-256'},EN=null,AG=0;
function upd(id,f){return db().then(function(d){return new Promise(function(ok,no){var t=d.transaction('k','readwrite'),s=t.objectStore('k'),q=s.get(id),v;q.onsuccess=function(){v=f(q.result);if(v!==undefined)s.put(v,id)};t.oncomplete=function(){ok(v)};t.onerror=t.onabort=function(){no(t.error)}})})}
function pj(k){return S.exportKey('jwk',k).then(function(j){return {kty:'EC',crv:'P-256',x:j.x,y:j.y}})}
function wtxt(id,w){return en.encode(['floktron-wk-v1',id,w.id,w.k.x,w.k.y,w.t].join('|'))}
function wnew(w){return S.generateKey({name:'ECDH',namedCurve:'P-256'},false,['deriveBits']).then(function(p){return pj(p.publicKey).then(function(j){
var id=Array.prototype.map.call(crypto.getRandomValues(new Uint8Array(8)),function(x){return ('0'+x.toString(16)).slice(-2)}).join(''),t=Date.now();for(var i in w.k)t=Math.max(t,w.k[i].t+1);
return upd(WK,function(v){v.k[id]={priv:p.privateKey,pub:j,t:t,on:0,off:0};return v}).then(function(){return id})})})}
function week(m){return get(WK).then(function(w){if(w)return w;return S.generateKey(EC,false,['sign','verify']).then(function(p){return pj(p.publicKey).then(function(j){return upd(WK,function(v){return v||{sk:p.privateKey,s:j,cur:'',chk:0,k:{}}})})})}).then(function(w){
var now=Date.now(),c=w.k[w.cur],old=!c||Math.abs(now-c.on)>=7*DAY;if(!old&&Math.abs(now-w.chk)<DAY)return;
var wait=old?Object.keys(w.k).filter(function(i){return !w.k[i].on&&(!c||w.k[i].t>c.t)}).sort(function(a,b){return w.k[b].t-w.k[a].t})[0]:w.cur;
return (wait?Promise.resolve(wait):wnew(w)).then(function(id){return get(WK).then(function(w){var x={id:id,k:w.k[id].pub,t:w.k[id].t};
return S.sign(SG,w.sk,wtxt(UID+'/'+m.dev,x)).then(function(g){return post('/m/chat/wkey',{dev:m.dev,s:w.s,id:id,k:x.k,t:x.t,g:b64(g)})})}).then(function(r){
if(!r.ok){if(r.err==='nodev'&&!AG){AG=1;return reg(m).then(function(){return week(m)})}throw new Error(r.err)}
var hold=Math.min(31,Math.max(1,+r.keep||31))*DAY;return upd(WK,function(v){var i,k,n=Date.now(),sn=+r.now||n;if(v.cur&&v.k[v.cur]&&v.k[v.cur].t>v.k[id].t)return v;v.cur=id;v.chk=n;if(!v.k[id].on)v.k[id].on=n;
for(i in v.k){k=v.k[i];if(i===id)continue;if(k.t<v.k[id].t&&!k.off)k.off=sn;if(k.off&&sn-k.off>hold)delete v.k[i]}return v})})})})}
function ensure(){if(EN)return EN;EN=mine().then(function(m){return m.reg?m:reg(m)}).then(function(m){return week(m).then(function(){return m},function(){return m})});EN.catch(function(){EN=null});return EN}
/*whom to seal for: the changing key of a device when its signature is right; this phone remembers the signing key and the time, a swapped or an old one is not taken*/
function vet(ks){return Promise.all(ks.map(function(x){var id=x.u+'/'+x.d,w=x.w;return get('pin').then(function(p){p=(p||{})[id];if(!w)return p?null:x;
if(p&&(p.x!==w.s.x||p.y!==w.s.y||w.t<p.t))return null;
return S.importKey('jwk',{kty:'EC',crv:'P-256',x:w.s.x,y:w.s.y},EC,false,['verify']).then(function(k){return S.verify(SG,k,ub(w.g),wtxt(id,w))}).then(function(ok){if(!ok)return null;
return upd('pin',function(v){v=v||{};v[id]={x:w.s.x,y:w.s.y,t:Math.max(w.t,(v[id]||{t:0}).t)};return v}).then(function(){return {u:x.u,d:x.d,k:w.k,n:w.id}})})}).catch(function(){return null})})).then(function(r){r=r.filter(Boolean);
if(r.length<ks.length&&!r.some(function(x){return x.u!==UID})&&ks.some(function(x){return x.u!==UID}))throw new Error((typeof T==='object'&&T&&T.key_bad)||'key check failed');return r})}
function seal(ks,obj,file){return vet(ks).then(function(r){return seal0(r,obj,file)})}
function kek(priv,pub,info){return S.importKey('jwk',{kty:'EC',crv:'P-256',x:pub.x,y:pub.y},{name:'ECDH',namedCurve:'P-256'},false,[]).then(function(pk){return S.deriveBits({name:'ECDH',public:pk},priv,256)})
.then(function(bits){return S.importKey('raw',bits,'HKDF',false,['deriveKey'])}).then(function(h){return S.deriveKey({name:'HKDF',hash:'SHA-256',salt:new Uint8Array(32),info:en.encode('floktron-e2e-v1|'+info)},h,{name:'AES-GCM',length:256},false,['encrypt','decrypt'])})}
function seal0(keys,obj,file){var K,raw,iv=crypto.getRandomValues(new Uint8Array(12)),env={v:1,iv:b64(iv),k:{}};
return S.generateKey({name:'AES-GCM',length:256},true,['encrypt','decrypt']).then(function(k){K=k;return S.exportKey('raw',k)}).then(function(r){raw=r;return S.encrypt({name:'AES-GCM',iv:iv},K,en.encode(JSON.stringify(obj)))})
.then(function(ct){env.ct=b64(ct);return Promise.all(keys.map(function(x){var id=x.u+'/'+x.d;return S.generateKey({name:'ECDH',namedCurve:'P-256'},true,['deriveBits']).then(function(e){
return Promise.all([S.exportKey('jwk',e.publicKey),kek(e.privateKey,x.k,id+(x.n?'|'+x.n:''))]).then(function(a){var wi=crypto.getRandomValues(new Uint8Array(12));
return S.encrypt({name:'AES-GCM',iv:wi},a[1],raw).then(function(w){env.k[id]={e:{kty:'EC',crv:'P-256',x:a[0].x,y:a[0].y},i:b64(wi),w:b64(w)};if(x.n)env.k[id].n=x.n})})})}))})
.then(function(){if(!file)return {env:env};var fi=crypto.getRandomValues(new Uint8Array(12));env.fi=b64(fi);return S.encrypt({name:'AES-GCM',iv:fi},K,file).then(function(fc){return {env:env,blob:fc}})})}
function open(env){return mine().then(function(m){var id=UID+'/'+m.dev,w=env.k[id];if(!w)throw new Error('nokey');
return (w.n?get(WK).then(function(v){v=v&&v.k[w.n];if(!v)throw new Error('nokey');return v.priv}):Promise.resolve(m.priv)).then(function(pr){return kek(pr,w.e,id+(w.n?'|'+w.n:''))}).then(function(kk){return S.decrypt({name:'AES-GCM',iv:ub(w.i)},kk,ub(w.w))}).then(function(raw){return S.importKey('raw',raw,'AES-GCM',false,['decrypt'])})
.then(function(K){return S.decrypt({name:'AES-GCM',iv:ub(env.iv)},K,ub(env.ct)).then(function(pt){return {o:JSON.parse(de.decode(pt)),K:K}})})})}
function openFile(env,K,buf){return S.decrypt({name:'AES-GCM',iv:ub(env.fi)},K,buf)}
/*1.1.8: a message that waits on this phone is kept only encrypted; the key of this device cannot be exported by a script*/function pwKey(){return get('pw-key').then(function(x){if(x)return x;return S.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt']).then(function(n){return put('pw-key',n).then(function(){return n})})})}
function pwSave(k,a){if(!a||!a.length){try{localStorage.removeItem(k)}catch(e){}return Promise.resolve()}var iv=crypto.getRandomValues(new Uint8Array(12));return pwKey().then(function(K){return S.encrypt({name:'AES-GCM',iv:iv},K,en.encode(JSON.stringify(a.slice(-20))))}).then(function(ct){localStorage.setItem(k,JSON.stringify({v:2,iv:b64(iv),ct:b64(ct)}))})}
function pwDrop(k){try{localStorage.removeItem(k)}catch(e){}return []}
function pwLoad(k){var s=null,o=null;try{s=localStorage.getItem(k)}catch(e){}if(!s)return Promise.resolve([]);try{o=JSON.parse(s)}catch(e){}if(Array.isArray(o)){o=o.filter(function(x){return typeof x==='string'}).slice(-20);return pwSave(k,o).then(function(){return o},function(){return o})}if(!o||o.v!==2||!o.iv||!o.ct)return Promise.resolve(pwDrop(k));return get('pw-key').then(function(K){if(!K)throw 0;return S.decrypt({name:'AES-GCM',iv:ub(o.iv)},K,ub(o.ct))}).then(function(pt){var a=JSON.parse(de.decode(pt));return Array.isArray(a)?a:pwDrop(k)},function(){return pwDrop(k)})}
return {ensure:ensure,seal:seal,open:open,openFile:openFile,b64:b64,pwLoad:pwLoad,pwSave:pwSave,ok:!!(window.crypto&&crypto.subtle&&window.indexedDB)}})();"""

# 0.48: the counter on the app icon (a phone's home screen, a computer's dock or taskbar) and in the page title
BADGE_JS = r"""window.fkBadge=function(n){try{document.title=(n?'('+n+') ':'')+document.title.replace(/^\(\d+\) /,'');if(navigator.setAppBadge){if(n)navigator.setAppBadge(n).catch(function(){});else navigator.clearAppBadge().catch(function(){})}}catch(e){}};
function fkPoll(){fetch('/m/chat/n',{cache:'no-store',credentials:'same-origin'}).then(function(r){return r.ok?r.json():null}).then(function(r){if(r&&r.ok)fkBadge(r.n)}).catch(function(){})}
"""
BADGE_POLL = "fkPoll();setInterval(fkPoll,30000);"

# 0.48: this device asks its own browser for a notification address and hands it to this computer (scripts/web_push.py)
PUSH_JS = """function fkPush(ask){if(!('serviceWorker' in navigator)||!('PushManager' in window)||!window.Notification)return Promise.resolve('no');
function ub(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';var r=atob(s),b=new Uint8Array(r.length);for(var i=0;i<r.length;i++)b[i]=r.charCodeAt(i);return b}
function go(){if(Notification.permission!=='granted')return 'denied';
return navigator.serviceWorker.register('/m/sw.js?v=2',{scope:'/m'}).catch(function(){}).then(function(){return navigator.serviceWorker.ready}).then(function(reg){try{reg.update().catch(function(){})}catch(e){}return Promise.all([reg.pushManager.getSubscription(),fetch('/m/chat/push/key',{cache:'no-store',headers:{'X-Floktron-Key':U}}).then(function(r){return r.json()})]).then(function(a){var s=a[0],k=a[1];if(!k.ok)throw 0;var nk=ub(k.key);
function same(s){try{var o=new Uint8Array(s.options.applicationServerKey);if(o.length!==nk.length)return false;for(var i=0;i<o.length;i++)if(o[i]!==nk[i])return false;return true}catch(e){return true}}
function sub(){return reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:nk})}
if(s&&same(s))return s;return s?s.unsubscribe().catch(function(){}).then(sub):sub()})})
.then(function(s){var j=s.toJSON();return post('/m/chat/push/sub',{ep:j.endpoint,p:j.keys.p256dh,a:j.keys.auth})}).then(function(r){return r.ok?'ok':(r.err||'err')})}
return (ask?Notification.requestPermission().then(go):Promise.resolve().then(go)).catch(function(e){return 'err'})}
"""

PREFS_JS = """function save(d){post('/m/chat/prefs',d).then(function(r){if(r.ok){msg(T.saved);fkPoll()}else msg(r.err)}).catch(function(){msg(T.offline)})}
document.querySelectorAll('button[data-sil]').forEach(function(b){b.onclick=function(){post('/m/chat/prefs',{sil:b.getAttribute('data-sil')}).then(function(r){if(r.ok)location.reload();else msg(r.err)})}});
function qsave(){var on=document.getElementById('qon').checked;save({q:on?[+document.getElementById('q0').value,+document.getElementById('q1').value]:null})}
['qon','q0','q1'].forEach(function(i){document.getElementById(i).onchange=qsave});
var tgz=document.getElementById('tgz');if(tgz)tgz.onchange=function(){save({tg:tgz.checked})};
document.querySelectorAll('input[data-cv]').forEach(function(x){x.onchange=function(){var m={};m[x.getAttribute('data-cv')]=!x.checked;save({mute:m})}});
document.querySelectorAll('input[data-role]').forEach(function(x){x.onchange=function(){save({roles:[].filter.call(document.querySelectorAll('input[data-role]'),function(y){return y.checked}).map(function(y){return y.getAttribute('data-role')})})}});
var bs=document.getElementById('bs'),bon=document.getElementById('bon'),bts=document.getElementById('bts');
function iosOld(){var m=(navigator.userAgent||'').match(/(iPhone|iPad|iPod).*? OS (\\d+)_(\\d+)/);if(!m)return null;var a=+m[2],b=+m[3];return(a<16||(a===16&&b<4))?(a+'.'+b):null}
function bst(r){if(!bs)return;var io=iosOld();if(io&&r!=='no'){bs.textContent=T.dev_ios.replace('{v}',io);bon.style.display='none';return}if(r==='no'||!window.Notification||!('PushManager' in window)){bs.textContent=T.dev_no;bon.style.display='none';return}
if(r==='ok'){bs.textContent=T.dev_ok;bon.style.display='none';bts.style.display='';return}
if(Notification.permission==='denied'){bs.textContent=T.dev_denied;return}
bs.textContent=r&&r!=='denied'?(T.dev_fail+(r==='err'?'':': '+r)+T.dev_retry):T.dev_hint}
if(bs){bon.onclick=function(){bs.textContent=T.dev_wait;fkPush(true).then(function(r){bst(r);fkPoll()})};
bts.onclick=function(){var once=0;function tst(){post('/m/chat/push/test',{}).then(function(r){if(r.ok){msg(T.test_sent);return}if(once++){msg(r.err);return}msg(T.dev_wait);
navigator.serviceWorker.ready.then(function(g){return g.pushManager.getSubscription()}).then(function(s){return s&&s.unsubscribe()}).catch(function(){}).then(function(){return fkPush(false)}).then(function(x){if(x==='ok')tst();else msg(r.err)})}).catch(function(){msg(T.offline)})}tst()};
bst();if(window.Notification&&Notification.permission==='granted')fkPush(false).then(bst)}"""

# ---------------------------------------------------------------- search in any alphabet (0.99.80)
# One key for a name written in Cyrillic, Latin or Latvian letters («Николай» ↔ «Nikolaj», «Nikolay», «Nikolajs»).
FZ_CY = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "z", "з": "z", "и": "i", "й": "i", "к": "k",
         "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
         "ч": "c", "ш": "s", "щ": "s", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "iu", "я": "ia", "і": "i", "ї": "i", "є": "e", "ґ": "g"}
_FZ_RE = ((re.compile("shch|sch|sh"), "s"), (re.compile("ch"), "c"), (re.compile("zh"), "z"), (re.compile("kh"), "h"),
          (re.compile("ts"), "c"), (re.compile("[jy]"), "i"), (re.compile("i+"), "i"))


def fz(s):
    """The search key: Cyrillic → Latin, Latvian/other marks dropped, sh/ch/zh/kh/ts and j/y folded. Same as fkFz() in the page."""
    s = "".join(FZ_CY.get(ch, ch) for ch in str(s or "").lower())
    s = "".join(ch for ch in unicodedata.normalize("NFKD", s) if not 0x300 <= ord(ch) <= 0x36f)
    for rx, to in _FZ_RE:
        s = rx.sub(to, s)
    return s


def fz_q(s):
    """What goes into data-q: the text as written (lower case) and its search key."""
    s = str(s or "")
    return s.lower() + " " + fz(s)


FZ_JS = ("var FZM=" + json.dumps(FZ_CY, ensure_ascii=False) + ";"
         "function fkFz(s){s=(s||'').toLowerCase();var o='';for(var i=0;i<s.length;i++){var c=s[i];o+=(c in FZM)?FZM[c]:c}"
         "o=o.normalize('NFKD');var p='';for(var j=0;j<o.length;j++){var k=o.charCodeAt(j);if(k<768||k>879)p+=o[j]}"
         "return p.replace(/shch|sch|sh/g,'s').replace(/ch/g,'c').replace(/zh/g,'z').replace(/kh/g,'h').replace(/ts/g,'c').replace(/[jy]/g,'i').replace(/i+/g,'i')}"
         "function fkHit(d,q){if(!q)return true;d=d||'';if(d.indexOf(q)>=0)return true;var f=fkFz(q);if(f&&d.indexOf(f)>=0)return true;"
         "var g=f.replace(/([a-z]{4,})s(?=$| )/g,'$1');return g!==f&&d.indexOf(g)>=0}")


LIST_JS = """if(E2E.ok)E2E.ensure().then(function(){try{for(var i=0;i<localStorage.length;i++){(function(k){if(k.indexOf('fk-wait-')!==0)return;var c=k.slice(8);E2E.pwLoad(k).then(function(a){if(!a.length)return;
fetch('/m/chat/keys?id='+c,{headers:{'X-Floktron-Key':U}}).then(function(r){return r.json()}).then(function(r){if(!r.ok||!r.keys.some(function(x){return x.u!==UID}))return;var q=Promise.resolve();
a.forEach(function(x){q=q.then(function(){return E2E.seal(r.keys,{t:x},null).then(function(s){return post('/m/chat/send',{id:c,e2e:s.env})}).then(function(z){if(!z.ok)throw 0})})});return q.then(function(){localStorage.removeItem(k);msg(T.pw_sent);setTimeout(function(){location.reload()},1500)})}).catch(function(){})}).catch(function(){})})(localStorage.key(i))}}catch(e){}}).catch(function(){});
""" + FZ_JS + """
var pq=document.getElementById('pq');if(pq)pq.oninput=function(){var q=pq.value.toLowerCase().trim(),np=0,nm=0,m=document.getElementById('cvm'),pp=document.getElementById('ppl');
document.querySelectorAll('a.cvr').forEach(function(a){var ok=!q||fkHit(a.getAttribute('data-q'),q);a.style.display=ok?'':'none';if(ok&&m&&m.contains(a))nm++});
document.querySelectorAll('#ppl button[data-to]').forEach(function(b){var ok=!q||fkHit(b.getAttribute('data-q'),q);b.style.display=ok?'':'none';if(ok)np++});
if(m){m.style.display=(q&&!nm)?'none':'';if(q)m.open=nm>0}if(pp){pp.style.display=(q&&!np)?'none':'';if(q)pp.open=np>0}};
document.querySelectorAll('button[data-to]').forEach(function(b){b.onclick=function(e){var cd=e&&e.target&&e.target.closest&&e.target.closest('[data-card]');if(cd){location.href='/m/me?id='+encodeURIComponent(cd.getAttribute('data-card'));return}post('/m/chat/open',{to:b.getAttribute('data-to')}).then(function(r){if(r.id)location.href='/m/chat/c?id='+r.id;else msg(r.err||T.no_access)})}});
document.querySelectorAll('button[data-arb]').forEach(function(b){b.onclick=function(){post('/m/chat/arch',{id:b.getAttribute('data-arb'),on:false}).then(function(r){if(r.ok)location.reload();else msg(r.err)})}});
document.querySelectorAll('button[data-arx]').forEach(function(b){b.onclick=function(){if(!confirm(T.arch_del_q))return;post('/m/chat/arch',{id:b.getAttribute('data-arx'),purge:true}).then(function(r){if(r.ok)location.reload();else msg(r.err)})}});
setInterval(function(){if(!document.hidden&&!(window.fkCall&&fkCall.busy()))location.reload()},30000);"""

CONV_JS = r"""var last=0,rep=null,box=document.getElementById('ms'),tx=document.getElementById('tx'),KH={headers:{'X-Floktron-Key':U}};
if(E2E.ok)E2E.ensure().catch(function(e){if(DM)msg(T.enc+e.message)});else if(DM)msg(T.no_crypto);
function el(t,c,s){var e=document.createElement(t);if(c)e.className=c;if(s!=null)e.textContent=s;return e}
function kb(n){return n>1048576?(n/1048576).toFixed(1)+T.mb:Math.max(1,Math.round(n/1024))+T.kb}
function modal(title,items){var b=document.getElementById('mdb');b.textContent='';document.getElementById('mdt').textContent=title;
items.forEach(function(it){if(it.head){b.appendChild(el('div','muted',it.head));return}var x=el('button','mi',it.label);x.onclick=function(){close();it.go()};b.appendChild(x)});
document.getElementById('md').style.display='flex'}
function close(){document.getElementById('md').style.display='none'}
document.getElementById('mdx').onclick=close;
function TG(){return fetch('/m/chat/targets',KH).then(function(r){return r.json()})}
function keys(id){return fetch('/m/chat/keys?id='+id,KH).then(function(r){return r.json()}).then(function(r){if(!r.ok)throw new Error(T.no_access);return r.keys})}
function magic(b){var a=new Uint8Array(b.slice(0,12));if(a[0]===0x52&&a[1]===0x49&&a[2]===0x46&&a[3]===0x46&&a[8]===0x57&&a[9]===0x41&&a[10]===0x56&&a[11]===0x45)return 'audio/wav';if(a[0]===0xFF&&a[1]===0xD8)return 'image/jpeg';if(a[0]===0x89&&a[1]===0x50&&a[2]===0x4E&&a[3]===0x47)return 'image/png';
if(a[0]===0x25&&a[1]===0x50&&a[2]===0x44&&a[3]===0x46)return 'application/pdf';
if(a[4]===0x66&&a[5]===0x74&&a[6]===0x79&&a[7]===0x70)return 'audio/mp4';if(a[0]===0x1A&&a[1]===0x45&&a[2]===0xDF&&a[3]===0xA3)return 'audio/webm';if(a[0]===0x4F&&a[1]===0x67&&a[2]===0x67&&a[3]===0x53)return 'audio/ogg';return ''}
function sealSend(id,obj,bytes,reply){return E2E.ensure().then(function(){return keys(id)}).then(function(ks){if(!ks.some(function(k){return k.u!==UID})){post('/m/chat/wake',{id:id}).catch(function(){});var e=new Error(bytes?T.pw_file:'PEER');e.peer=1;throw e}return E2E.seal(ks,obj,bytes)}).then(function(x){
if(!x.blob)return post('/m/chat/send',{id:id,e2e:x.env,reply:reply});
return fetch('/m/chat/up?id='+id,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Floktron-Key':U,'X-Env':E2E.b64(new TextEncoder().encode(JSON.stringify(x.env)))},body:x.blob}).then(function(r){return r.json()})})}
function fwd(m){TG().then(function(t){var it=[{head:T.convs}];t.convs.forEach(function(c){if(c.id!==C&&c.id.indexOf('d-')!==0)it.push({label:c.title,go:function(){post('/m/chat/fwd',{mid:m.id,id:c.id}).then(done)}})});
if(t.people.length){it.push({head:T.priv_enc});t.people.forEach(function(p){it.push({label:'👤 '+p.name+' · '+p.role,go:function(){toPerson(p)}})})}
function done(r){if(r.ok)msg(T.fwd_ok);else msg(r.err)}
function toPerson(p){msg(T.encing);post('/m/chat/open',{to:p.uid}).then(function(o){if(!o.ok)throw new Error(o.err);var a=(m.att||[])[0],obj={t:m.text,f:(m.fwd||m.who+' · '+TITLE)};
if(!a)return sealSend(o.id,obj,null);obj.n=a.name;obj.m=a.mime;return fetch('/m/chat/f/'+a.f,KH).then(function(r){return r.arrayBuffer()}).then(function(b){return sealSend(o.id,obj,b)})}).then(done).catch(function(e){msg(e.message||T.fail)})}
modal(T.fwd_to,it)})}
function task(m){TG().then(function(t){var it=[{head:T.assign_to}];t.people.forEach(function(p){it.push({label:'👤 '+p.name+' · '+p.role,go:function(){due(p)}})});
function due(p){modal(T.due_for+p.name,[{label:T.today,go:function(){go('today')}},{label:T.tomorrow,go:function(){go('tomorrow')}},{label:T.no_due,go:function(){go('')}}]);
function go(d){post('/m/chat/task',{mid:m.id,who:p.uid,due:d}).then(function(r){if(r.ok){msg(T.task_ok);load(true)}else msg(r.err)})}}
modal(T.make_task,it)})}
function showVoice(d,a,url){var v=el('div','vo'),au=document.createElement('audio');au.controls=true;au.preload='metadata';v.appendChild(au);
var mt=(a.name||'').match(/voice_(\d+)-(\d\d)/);v.appendChild(el('span','',T.voice+(mt?' · '+mt[1]+':'+mt[2]:'')));d.insertBefore(v,d.querySelector('.tk,.ur,.vp,.rx,.rk,.f'));
if(url.indexOf('blob:')===0){au.src=url;return}
fetch(url,KH).then(function(r){if(!r.ok)throw 0;return r.blob()}).then(function(b){au.src=URL.createObjectURL(new Blob([b],{type:a.mime}))}).catch(function(){v.lastChild.textContent=T.voice_fail})}
function showFile(d,a,url){if(a.mime.indexOf('audio/')===0)return showVoice(d,a,url);var l=el('a','fa');l.href=url;l.target='_blank';l.rel='noopener';
if(a.mime.indexOf('image/')===0){var i=el('img','im');i.src=url;i.alt=a.name;i.loading='lazy';l.appendChild(i)}else{l.textContent='📄 '+a.name+(a.size?' · '+kb(a.size):'');if(url.indexOf('blob:')===0)l.download=a.name}
d.insertBefore(l,d.querySelector('.x,.tk'))}
function add(m){if(document.getElementById('m'+m.id))return;
if(m.sys){var y=el('div','sy',m.text+' · '+m.t);y.id='m'+m.id;y.setAttribute('data-id',m.id);box.appendChild(y);last=Math.max(last,m.id);return}
var d=el('div','m'+(m.me?' me':''));d.id='m'+m.id;d.setAttribute('data-id',m.id);
var wn=el('div','w',m.who+(m.role?' · '+m.role:''));if(m.dm){wn.className='w dm';wn.textContent+=' ›';wn.onclick=function(){post('/m/chat/open',{to:m.dm}).then(function(r){if(r.id)location.href='/m/chat/c?id='+r.id;else msg(r.err||T.no_access)})}}d.appendChild(wn);var fw0=el('div','q');fw0.style.display='none';d.appendChild(fw0);if(m.fwd){fw0.textContent=T.fwd+m.fwd;fw0.style.display=''}if(m.q)d.appendChild(el('div','q',m.q));
var x=el('div','x',m.text||'');d.appendChild(x);if(!m.text&&!m.e2e)x.style.display='none';
if(!m.e2e)(m.att||[]).forEach(function(a){showFile(d,a,'/m/chat/f/'+a.f)});
var tk=el('div','tk',m.task||'');tk.id='tk'+m.id;if(!m.task)tk.style.display='none';d.appendChild(tk);var sn=el('div','sn','');sn.id='sn'+m.id;sn.style.display='none';d.appendChild(sn);
if(m.e2e){x.textContent='🔒 …';E2E.open(m.e2e).then(function(r){x.textContent=r.o.t||'';if(!r.o.t)x.style.display='none';m.text=r.o.t||'';
if(r.o.f){fw0.textContent=T.fwd+r.o.f;fw0.style.display=''}
var a=(m.att||[])[0];if(a&&m.e2e.fi)return fetch('/m/chat/f/'+a.f,KH).then(function(q){return q.arrayBuffer()}).then(function(b){return E2E.openFile(m.e2e,r.K,b)}).then(function(pb){
var mm=magic(pb);if(!mm){x.textContent+=T.hidden;return}showFile(d,{name:r.o.n||T.file,mime:mm,size:pb.byteLength},URL.createObjectURL(new Blob([pb],{type:mm})))})})
.catch(function(){x.textContent=T.cant_open;x.style.opacity='.7'})}
var ur=el('div','ur');ur.id='ur'+m.id;d.appendChild(ur);var vp=el('div','vp');vp.id='vp'+m.id;d.appendChild(vp);var rx=el('div','rx');rx.id='rx'+m.id;d.appendChild(rx);var rk=el('div','rk');RS.forEach(function(e){var b=el('button','',e);b.onclick=function(){rk.style.display='none';react(m.id,e)};rk.appendChild(b)});d.appendChild(rk);
var f=el('div','f');f.appendChild(el('span','',m.t));var rb=el('button','','🙂');rb.title=T.react;rb.style.textDecoration='none';rb.onclick=function(){rk.style.display=rk.style.display==='flex'?'none':'flex'};f.appendChild(rb);
var r=el('button','',T.reply);r.onclick=function(){rep=m.id;document.getElementById('rpt').textContent=T.reply_to+m.who+': '+(m.text||T.file).slice(0,60);document.getElementById('rp').style.display='block';tx.focus()};f.appendChild(r);
if(!m.e2e){var fw=el('button','',T.forward);fw.onclick=function(){fwd(m)};f.appendChild(fw);var dk=el('button','',T.as_task);dk.onclick=function(){task(m)};f.appendChild(dk)}
if(m.del){var xb=el('button','',T.delete);xb.onclick=function(){if(!confirm(T.del_q+((m.att||[]).length?T.del_q_file:'')))return;post('/m/chat/del',{mid:m.id}).then(function(r){if(r.ok){d.remove();msg(T.del_ok)}else msg(r.err)})};f.appendChild(xb)}
d.appendChild(f);box.appendChild(d);last=Math.max(last,m.id)}
var MY={},RXC={};
function tkSeen(t,id){var k=el('button','',T.tk_btn);k.onclick=function(){k.disabled=true;post('/m/chat/task_seen',{mid:+id}).then(function(r){if(r.ok){msg(T.tk_ok);load(false)}else{k.disabled=false;msg(r.err)}}).catch(function(){k.disabled=false;msg(T.offline)})};t.appendChild(k)}
function urAll(ur){Object.keys(ur).forEach(function(id){var b=document.getElementById('ur'+id),v=ur[id];if(!b)return;var sig=JSON.stringify(v);if(b.getAttribute('data-s')===sig)return;b.setAttribute('data-s',sig);
b.textContent=T.urg+v.to+' · '+v.st;b.style.display='block';b.parentNode.classList.add('urg');
if(v.me){var k=el('button','',T.urg_btn);k.onclick=function(){k.disabled=true;post('/m/chat/seen',{mid:+id}).then(function(r){if(r.ok)load(false);else{k.disabled=false;msg(r.err)}}).catch(function(){k.disabled=false;msg(T.offline)})};b.appendChild(k)}})}
function vpAll(vp){[].forEach.call(box.querySelectorAll('.vp'),function(b){var id=b.id.slice(2),v=vp[id],sig=JSON.stringify(v||0);if(b.getAttribute('data-s')===sig)return;b.setAttribute('data-s',sig);
if(!v){b.style.display='none';b.parentNode.classList.remove('vq');return}b.textContent=v.st;b.style.display='block';b.parentNode.classList.toggle('vq',!v.done);
function bt(t,p,cls){var k=el('button',cls||'',t);k.onclick=function(){k.disabled=true;post(p,{mid:+id}).then(function(r){if(r.ok)load(false);else{k.disabled=false;msg(r.err)}}).catch(function(){k.disabled=false;msg(T.offline)})};b.appendChild(k)}
if(v.ok)bt(v.mine?T.withdraw:T.solved,'/m/chat/answer','g');if(v.up)bt(T.pass_up,'/m/chat/pass')})}
var ask=false;function armq(on){ask=on;var bar=document.getElementById('bar');if(on){arm(null);bar.classList.add('vq');document.getElementById('ugl').textContent=T.ask+VQ[1]+T.ask_arm;tx.focus()}else bar.classList.remove('vq')}
var vqb=document.getElementById('vq');if(vqb)vqb.onclick=function(){armq(!ask)};
function after(r,okText){if(urg&&r.id){var w=urg;arm(null);return post('/m/chat/urgent',{mid:r.id,who:w[0]}).then(function(q){msg(q.ok?T.urg_ok:q.err);load(true)}).catch(function(){msg(T.urg_fail);load(true)})}
if(ask&&r.id){armq(false);return post('/m/chat/ask',{mid:r.id}).then(function(q){msg(q.ok?T.ask_ok:q.err);load(true)}).catch(function(){msg(T.ask_fail);load(true)})}
if(okText)msg(okText);load(true)}
var urg=null;function arm(p){urg=p;var bar=document.getElementById('bar');if(p){if(ask)armq(false);bar.classList.add('ug');document.getElementById('ugl').textContent=T.urg+p[1]+T.urg_arm;tx.focus()}else bar.classList.remove('ug')}
var ugb=document.getElementById('ug');if(ugb)ugb.onclick=function(){if(urg){arm(null);return}if(UG.length===1){arm(UG[0]);return}modal(T.urg_whom,UG.map(function(p){return {label:'👤 '+p[1],go:function(){arm(p)}}}))};
function draw(id,list,my){var b=document.getElementById('rx'+id);if(!b)return;MY[id]=my||'';var sig=JSON.stringify([list,my]);if(b.getAttribute('data-s')===sig)return;b.setAttribute('data-s',sig);b.textContent='';
list.forEach(function(x){var c=el('button','rc'+(x[0]===my?' my':''),x[0]+(x[1]>1?' '+x[1]:''));if(x[2])c.title=x[2];c.onclick=function(){react(id,x[0])};b.appendChild(c)})}
function rxAll(rx){[].forEach.call(box.querySelectorAll('.rx'),function(b){var id=b.id.slice(2),v=rx[id];
if(!DM){draw(id,v?v.c:[],v?v.me:'');return}
if(!v){draw(id,[],'');return}
Promise.all(v.map(function(r){var k=r.e2e.iv;if(RXC[k])return {me:r.me,e:RXC[k]};return E2E.open(r.e2e).then(function(o){var e=String(o.o.r||'');if(RS.indexOf(e)<0)return null;RXC[k]=e;return {me:r.me,e:e}}).catch(function(){return null})}))
.then(function(a){var cnt={},my='',list=[];a.forEach(function(r){if(!r)return;if(r.me)my=r.e;if(cnt[r.e])cnt[r.e][1]++;else{cnt[r.e]=[r.e,1,''];list.push(cnt[r.e])}});draw(id,list,my)})})}
function react(id,e){var off=MY[id]===e,p;
if(!DM)p=post('/m/chat/react',{mid:id,e:e});
else if(off)p=post('/m/chat/react',{mid:id,e:''});
else p=E2E.ensure().then(function(){return keys(C)}).then(function(ks){return E2E.seal(ks,{r:e},null)}).then(function(x){return post('/m/chat/react',{mid:id,e2e:x.env})});
p.then(function(r){if(r.ok)load(false);else msg(r.err)}).catch(function(e){msg((e&&e.message)||T.offline)})}
function load(first){var ids=[].map.call(box.children,function(e){return e.getAttribute('data-id')}).slice(-150);
fetch('/m/chat/poll?id='+C+'&after='+last+'&have='+ids.join('.'),KH).then(function(r){return r.json()}).then(function(r){if(!r.ok)return;
if(r.alive){var a={},w={};r.alive.forEach(function(i){a[i]=1});ids.forEach(function(i){w[i]=1});[].slice.call(box.children).forEach(function(e){var i=e.getAttribute('data-id');if(w[i]&&!a[i])e.remove()})}
var nb=window.innerHeight+window.scrollY>=document.body.scrollHeight-80;r.m.forEach(add);
if(r.rx)rxAll(r.rx);if(r.ur)urAll(r.ur);if(r.sn)Object.keys(r.sn).forEach(function(k){var t=document.getElementById('sn'+k);if(t){t.textContent=r.sn[k];t.style.display='block'}});if(r.vp)vpAll(r.vp);if(window.fkBadge&&r.n!=null)fkBadge(r.n);if(r.st)Object.keys(r.st).forEach(function(k){var t=document.getElementById('tk'+k);if(t){var me=(r.tm||[]).indexOf(+k)>=0,sg=r.st[k]+(me?'|1':'');if(t.getAttribute('data-s')===sg)return;t.setAttribute('data-s',sg);t.textContent=r.st[k];t.style.display='block';if(me)tkSeen(t,k)}});
if((first||nb)&&r.m.length)setTimeout(function(){window.scrollTo(0,document.body.scrollHeight)},80)}).catch(function(){})}
document.getElementById('rpx').onclick=function(){rep=null;document.getElementById('rp').style.display='none'};
function sent(r){var b=document.getElementById('sd');b.disabled=false;if(r.ok){tx.value='';tx.style.height='';rep=null;document.getElementById('rp').style.display='none';
after(r,'')}else msg(r.err)}
function send(){var t=tx.value.trim();if(!t)return;var b=document.getElementById('sd');b.disabled=true;
(DM?sealSend(C,{t:t},null,rep):post('/m/chat/send',{id:C,text:t,reply:rep})).then(sent).catch(function(e){b.disabled=false;if(e&&e.peer&&e.message==='PEER'){pwAdd(t);tx.value='';tx.style.height='';return}msg((e&&e.message)||T.offline)})}
var PWK='fk-wait-'+C,PWA=[];function pwGet(){return PWA.slice()}
function pwSet(a){PWA=(a||[]).slice(-20);E2E.pwSave(PWK,PWA).catch(function(){msg(T.pw_mem)})}
function pwShow(){var a=pwGet(),w=document.getElementById('pw');if(!a.length){if(w)w.remove();return}if(!w){w=document.createElement('div');w.id='pw';w.className='card';w.style.cssText='border:1px solid #b45309;margin:8px 0';var m=document.getElementById('ms');m.parentNode.insertBefore(w,m.nextSibling)}w.textContent='';var h=document.createElement('div');h.style.cssText='font-weight:600;color:#b45309';h.textContent=T.pw.replace('{n}',TITLE.replace(/^\S+\s/,''));w.appendChild(h);a.forEach(function(x){var d=document.createElement('div');d.className='muted';d.style.marginTop='4px';d.textContent='· '+x;w.appendChild(d)})}
function pwAdd(t){var a=pwGet();a.push(String(t).slice(0,2000));pwSet(a);pwShow();pwPoll()}
var pwT=null;function pwTry(){var a=pwGet();if(!a.length){clearInterval(pwT);pwT=null;return}keys(C).then(function(ks){if(!ks.some(function(k){return k.u!==UID}))return;clearInterval(pwT);pwT=null;var q=Promise.resolve();a.forEach(function(x){q=q.then(function(){return E2E.seal(ks,{t:x},null).then(function(s){return post('/m/chat/send',{id:C,e2e:s.env})}).then(function(r){if(!r.ok)throw new Error(r.err)})})});return q.then(function(){pwSet([]);pwShow();msg(T.pw_sent);load(false)})}).catch(function(){})}
function pwPoll(){if(!pwT)pwT=setInterval(pwTry,20000)}
if(DM&&E2E.ok)E2E.pwLoad(PWK).then(function(a){if(a.length)PWA=a.concat(PWA).slice(-20);if(!PWA.length)return;pwShow();E2E.ensure().then(pwTry).catch(function(){});pwPoll()}).catch(function(){})
var sd=document.getElementById('sd'),bar=document.getElementById('bar'),rec=null,rch=[],rst=null,rt0=0,rti=null,rsec=0,rdrop=false;
function rmime(){var T=MediaRecorder.isTypeSupported&&function(x){return MediaRecorder.isTypeSupported(x)};if(!T)return '';if(T('audio/mp4;codecs=mp4a.40.2'))return 'audio/mp4;codecs=mp4a.40.2';if(!/Chrome|CriOS|FxiOS|Firefox|Android|SamsungBrowser/.test(navigator.userAgent)&&T('audio/mp4'))return 'audio/mp4';return ''}
function rtick(){rsec=Math.floor((Date.now()-rt0)/1000);document.getElementById('rct').textContent=T.rec+Math.floor(rsec/60)+':'+('0'+rsec%60).slice(-2)+(rsec>=100?T.rec_max:'');if(rsec>=120)recStop(false)}
function WavRec(st){var AC=window.AudioContext||window.webkitAudioContext,ac=new AC(),src=ac.createMediaStreamSource(st),pr=(ac.createScriptProcessor||ac.createJavaScriptNode).call(ac,4096,1,1),buf=[],n=0,pk=0,sr=ac.sampleRate,k=Math.max(1,Math.round(sr/11025)),me={state:'inactive',mimeType:'audio/wav',ondataavailable:null,onstop:null,requestData:function(){},
start:function(){me.state='recording';pr.onaudioprocess=function(e){var d=e.inputBuffer.getChannelData(0),o=new Int16Array(Math.floor(d.length/k));for(var i=0;i<o.length;i++){var s=0;for(var j=0;j<k;j++)s+=d[i*k+j];s=Math.max(-1,Math.min(1,s/k));o[i]=s<0?s*32768:s*32767;if(o[i]&&Math.abs(o[i])>pk)pk=Math.abs(o[i])}buf.push(o);n+=o.length};
src.connect(pr);pr.connect(ac.destination);if(ac.state==='suspended'&&ac.resume)ac.resume()},
stop:function(){me.state='inactive';try{pr.disconnect();src.disconnect()}catch(e){}pr.onaudioprocess=null;var h=new ArrayBuffer(44),v=new DataView(h),r=Math.round(sr/k);function w(o,s){for(var i=0;i<s.length;i++)v.setUint8(o+i,s.charCodeAt(i))}
w(0,'RIFF');v.setUint32(4,36+n*2,true);w(8,'WAVEfmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,r,true);v.setUint32(28,r*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);w(36,'data');v.setUint32(40,n*2,true);
var b=(n&&pk)?new Blob([h].concat(buf),{type:'audio/wav'}):new Blob([]);try{ac.close()}catch(e){}setTimeout(function(){if(me.ondataavailable)me.ondataavailable({data:b});if(me.onstop)me.onstop()},0)}};return me}
function recCan(){return !!(navigator.mediaDevices&&(window.MediaRecorder||window.AudioContext||window.webkitAudioContext))}
function recStart(){if(!recCan()){msg(T.no_rec);return}if(rec||recStart.b)return;recStart.b=1;
navigator.mediaDevices.getUserMedia({audio:true}).then(function(st){recStart.b=0;rst=st;var mt=window.MediaRecorder?rmime():'';var md=recMode(),pl=md>0,wv=(md>=2||!window.MediaRecorder||(!mt&&!pl))&&(window.AudioContext||window.webkitAudioContext);try{rec=wv?WavRec(st):pl?new MediaRecorder(st):new MediaRecorder(st,mt?{mimeType:mt,audioBitsPerSecond:32000}:{})}catch(e){rec=window.MediaRecorder?new MediaRecorder(st):WavRec(st)}
rch=[];rdrop=false;var r1=rec;rec.ondataavailable=function(e){if(rec===r1&&e.data&&e.data.size)rch.push(e.data)};rec.onstop=recDone;try{if(pl||wv)rec.start();else rec.start(1000)}catch(e){rec.start()}rt0=Date.now();rsec=0;bar.classList.add('rc');rtick();rti=setInterval(rtick,250)})
.catch(function(e){recStart.b=0;var n=(e&&e.name)||'';msg(n==='NotAllowedError'||n==='SecurityError'?T.no_mic:n==='NotFoundError'||n==='OverconstrainedError'?T.mic_none:n==='NotReadableError'||n==='AbortError'?T.mic_busy:T.rec_nostart)})}
function recStop(drop){if(!rec)return;rdrop=drop;clearInterval(rti);rsec=Math.max(rsec,Math.round((Date.now()-rt0)/1000));var r0=rec;try{if(rec.state==='recording'&&rec.requestData)rec.requestData()}catch(e){}try{rec.stop()}catch(e){}bar.classList.remove('rc');setTimeout(function(){if(rec===r0)recDone()},2500)}
function recOff(){try{rst.getTracks().forEach(function(t){t.stop()})}catch(e){}}
function recMode(){try{return +(localStorage.getItem('ft-rec')||0)}catch(e){return 0}}
function recFail(){var n=Math.min(3,recMode()+1);try{localStorage.setItem('ft-rec',n)}catch(e){}msg(n<3?T.rec_retry:T.rec_dead)}
function recDone(){if(!rec)return;if(!rdrop&&!rch.length&&!recDone.w){recDone.w=1;setTimeout(recDone,700);return}recDone.w=0;var mt=((rec&&rec.mimeType)||'audio/mp4').split(';')[0],ch=rch;rec=null;rch=[];recOff();if(rdrop){msg(T.rec_dropped);return}
var b=new Blob(ch,{type:mt});if(rsec<1){msg(T.rec_short);return}if(!b.size){recFail();return}if(b.size>VMAX){msg(T.rec_long);return}
var name='voice_'+Math.floor(rsec/60)+'-'+('0'+rsec%60).slice(-2)+(/mp4/.test(mt)?'.m4a':/ogg/.test(mt)?'.ogg':/wav/.test(mt)?'.wav':'.webm');msg(DM?T.sending_enc:T.sending);
(DM?b.arrayBuffer().then(function(buf){var mm=magic(buf);if(!mm)throw new Error(T.rec_bad);return sealSend(C,{t:'',n:name,m:mm},buf)})
:fetch('/m/chat/up?id='+C,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Floktron-Key':U,'X-Name':encodeURIComponent(name),'X-Caption':''},body:b}).then(function(r){return r.json()}))
.then(function(r){if(r.ok)after(r,DM?T.sent_enc:T.sent);else msg(r.err)}).catch(function(e){msg((e&&e.message)||T.offline)})}
document.getElementById('rcx').onclick=function(){recStop(true)};
function sdi(){var t=(rec||tx.value.trim())?'➤':'🎤';if(sd.textContent!==t){sd.textContent=t;sd.title=t==='🎤'?T.rec_title:T.send}}
if(recCan()){setInterval(sdi,250);sdi()}
sd.onclick=function(){if(rec){recStop(false);return}if(!tx.value.trim()&&recCan()){recStart();return}send()};tx.addEventListener('keydown',function(e){if(e.key==='Enter'&&(e.metaKey||e.ctrlKey))send()});
tx.addEventListener('input',function(){tx.style.height='auto';tx.style.height=Math.min(140,tx.scrollHeight)+'px'});
var ep=document.getElementById('ep');EM.forEach(function(e){var b=el('button','',e);b.onclick=function(){var a=tx.selectionStart==null?tx.value.length:tx.selectionStart,z=tx.selectionEnd==null?a:tx.selectionEnd;
tx.value=tx.value.slice(0,a)+e+tx.value.slice(z);var p=a+e.length;tx.focus();tx.setSelectionRange(p,p)};ep.appendChild(b)});
document.getElementById('em').onclick=function(){ep.style.display=ep.style.display==='flex'?'none':'flex'};
var fi=document.getElementById('fi');document.getElementById('at').onclick=function(){fi.click()};
function shrink(file){return new Promise(function(ok){if(!/^image\//.test(file.type)||file.type==='image/gif'){ok(file);return}var im=new Image(),url=URL.createObjectURL(file);
im.onload=function(){var k=Math.min(1,1600/Math.max(im.naturalWidth,im.naturalHeight)),cv=document.createElement('canvas');cv.width=Math.round(im.naturalWidth*k);cv.height=Math.round(im.naturalHeight*k);
cv.getContext('2d').drawImage(im,0,0,cv.width,cv.height);URL.revokeObjectURL(url);cv.toBlob(function(b){ok(b||file)},'image/jpeg',0.85)};im.onerror=function(){URL.revokeObjectURL(url);ok(file)};im.src=url})}
fi.onchange=function(){var file=fi.files[0];fi.value='';if(!file)return;msg(DM?T.sending_enc:T.sending);shrink(file).then(function(b){if(b.size>MAXB){msg(T.big);return}
var name=(file.name||'photo').replace(/\.(heic|heif|png|jpeg)$/i,'')+(b.type==='image/jpeg'&&!/\.jpe?g$/i.test(file.name||'')?'.jpg':''),cap=tx.value.trim().slice(0,500);
if(DM)return b.arrayBuffer().then(function(buf){var mm=magic(buf);if(!mm)throw new Error(T.bad_type);return sealSend(C,{t:cap,n:name,m:mm},buf)}).then(function(r){if(r.ok){tx.value='';tx.style.height='';after(r,T.sent_enc)}else msg(r.err)});
return fetch('/m/chat/up?id='+C,{method:'POST',headers:{'Content-Type':b.type||'application/octet-stream','X-Floktron-Key':U,'X-Name':encodeURIComponent(name),'X-Caption':encodeURIComponent(cap)},body:b})
.then(function(r){return r.json()}).then(function(r){if(r.ok){tx.value='';tx.style.height='';after(r,T.sent)}else msg(r.err)})}).catch(function(e){msg((e&&e.message)||T.offline)})};
var ac=document.getElementById('arc');if(ac)ac.onclick=function(){if(!confirm(T.arch_q))return;post('/m/chat/arch',{id:C,on:true}).then(function(r){if(r.ok)location.href='/m/chat';else msg(r.err)})};
var lvn=document.getElementById('lvn');if(lvn)lvn.onclick=function(){if(!confirm(String(T.leave_q||'').replace('{n}',lvn.getAttribute('data-n'))))return;post('/m/chat/leave',{id:C}).then(function(r){if(r.ok)location.href='/m/chat';else msg(r.err)})};
var cl=document.getElementById('clr');if(cl)cl.onclick=function(){if(!confirm(T.clear_q))return;post('/m/chat/clear',{id:C}).then(function(r){if(r.ok)location.reload();else msg(r.err)})};
var cf=document.getElementById('cfg');if(cf)cf.onclick=function(){function tt(n){return {label:T.del_in.replace('{n}',n),go:function(){post('/m/chat/ttl',{id:C,days:n}).then(function(r){if(r.ok){document.getElementById('ttl').textContent=n;load(false)}else msg(r.err)})}}}
modal(T.dm_title,[tt(1),tt(7),tt(30),{label:ST?T.st_off:T.st_on,go:function(){post('/m/chat/strict',{id:C,on:!ST}).then(function(r){if(r.ok)location.reload();else msg(r.err)})}},{label:T.clear_both,go:function(){if(confirm(T.clear_both_q))post('/m/chat/clear',{id:C}).then(function(r){if(r.ok)location.reload();else msg(r.err)})}}])};
load(true);setInterval(function(){if(!document.hidden)load(false)},4000);"""


def _calls():
    """0.90: voice and video calls of a private conversation — scripts/team_calls.py (it imports this module, so it is taken late)."""
    import team_calls
    return team_calls


def _leave():
    """Reminders about leave — scripts/leave.py (it imports this module, so it is taken late)."""
    import leave
    return leave


STK_JS = ("(function(){var h=document.querySelector('.fkh');function f(){document.documentElement.style.setProperty('--fkt',(h?h.offsetHeight:0)+'px')}"
          "f();window.addEventListener('resize',f)})();")   # 0.90: the top line of a conversation stays under the pinned bar of sections


def _page(cfg, shell, inner, nonce, js):
    return shell(cfg, tx(cfg)["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}{CUR_CSS}{STRICT_CSS}</style>")


def conv_rows(t, L, top=5, av=None):
    """0.81.3: the conversations in one card, a line each. On top «the whole team», every one with new messages and the
    freshest (top in all); the rest under «All conversations · N more» (folded). The search on top finds the folded ones too —
    with 100 people the page no longer has to be scrolled through screens of names before anything can be done."""
    if not L:
        return ""

    def row(x):
        q = escape(fz_q(x["title"] + " " + (x["last"] or "")), True)
        return (f'<a class="cvr" data-q="{q}" href="/m/chat/c?id={escape(x["id"], True)}">' + (f'<span class="u">{x["unread"]}</span>' if x["unread"] else "")
                + (f'<span class="mu" title="{escape(t["muted"], True)}">🔕</span>' if x["mute"] else "")
                + (av(x) if av and x.get("peer") else "")
                + f'<b>{escape(x["title"][2:] if av and x.get("peer") and x["title"].startswith("👤 ") else x["title"])}</b><span class="l">{escape(x["last"]) or t["empty"]}</span></a>')
    if len(L) <= top + 2:
        return '<div class="card cl">' + "".join(row(x) for x in L) + '</div>'
    first = [x for x in L if x["kind"] == "all" or x["unread"]]
    for x in sorted(L, key=lambda x: -x["ts"]):
        if len(first) >= top:
            break
        if x not in first:
            first.append(x)
    ids = {x["id"] for x in first}
    rest = [x for x in L if x["id"] not in ids]
    first.sort(key=lambda x: (x["kind"] != "all", -x["unread"], -x["ts"]))
    return ('<div class="card cl">' + "".join(row(x) for x in first)
            + (f'<details id="cvm"><summary>{escape(t["more_convs"].format(n=len(rest)))}</summary>' + "".join(row(x) for x in rest) + '</details>' if rest else "")
            + '</div>')


def page_list(cfg, u, shell):
    t, s, pid = tx(cfg), scfg(cfg), u["id"]
    nonce = secrets.token_urlsafe(12)
    P = people(cfg)
    cs = contacts(cfg, pid)
    try:
        import about_me
        AB = about_me.all_(cfg)                           # «👤 About me»: their own lines under the name
    except Exception:  # noqa: BLE001
        AB = {}

    def _av(i, n):
        try:
            return about_me.avatar(cfg, i, n, small=True).replace("<img ", '<img data-card="' + escape(i, True) + '" ', 1).replace('<span class="av avs"', '<span data-card="' + escape(i, True) + '" class="av avs"', 1)
        except Exception:  # noqa: BLE001
            return ""

    def _ab(i):
        a = AB.get(i) or {}
        x = " · ".join(v for v in (a.get("title"), a.get("phone"), a.get("email")) if v)
        return (f'<br><!--email_off--><span class="muted">{escape(x)}</span><!--/email_off-->' if x else "") + (f'<br><span class="muted">{escape(a["about"][:160])}</span>' if a.get("about") else "")
    def _cav(x):
        try:
            return about_me.avatar(cfg, x["peer"], first_name(P.get(x["peer"]), x["peer"]), small=True)
        except Exception:  # noqa: BLE001
            return ""
    rows = conv_rows(t, list_for(cfg, pid), av=_cav)
    ppl = "".join(f'<button data-to="{escape(i, True)}" data-q="{escape(fz_q(n + " " + r + " " + tm + " " + (AB.get(i) or {}).get("call", "") + " " + (AB.get(i) or {}).get("title", "")), True)}">'
                  f'{_av(i, n)}{escape(n)} · <span class="muted">{escape(r)}{" · " + escape(tm) if tm else ""}</span>{_ab(i)}</button>'
                  for i, n, r, tm in cs)
    tdm, arx = team_dms(cfg, pid), arch_list(cfg, pid)
    inner = (f'<div class="top"><a href="/m">{t["back_tasks"]}</a><span class="muted">{escape(first_name(u, pid))} · {role_label(cfg, P[pid])}</span></div>'
             f'<h2>{t["card"]}<a class="nl" href="/m/chat/prefs">{t["notif"]}</a></h2>' + _banner(cfg, pid)
             + (f'<div class="card muted">{escape(t["quiet_card"].format(t=quiet_txt(cfg, pid)))} <a href="/m/chat/prefs">{t["tune2"]}</a></div>' if quiet(cfg, pid) else "")
             + f'<input id="pq" type="search" autocomplete="off" placeholder="{escape(t["find"], True)}">'
             + (rows or f'<div class="card muted">{t["none"]}</div>')
             + (f'<details class="card" id="ppl"><summary><b>{t["write_dm"]}</b> <span class="muted">· {t["people_n"].format(n=len(cs))}</span></summary>'
                f'<div class="pp">{ppl}</div></details>' if ppl else "")
             + ((f'<h2>{t["team_dms"]}</h2><div class="card">' + "".join(
                 f'<div class="l2">{escape(x["a"])} ↔ {escape(x["b"])} <span class="muted">· {t["last"]} {escape(x["last"])} · {t["n7"]}: {x["n7"]}</span></div>' for x in tdm)
                 + f'<div class="muted" style="margin-top:6px">{t["team_dms_note"]}</div></div>') if tdm else "")
             + ((f'<details class="card" id="arx"><summary><b>{t["arch_h"]}</b> <span class="muted">({len(arx)})</span></summary>' + "".join(
                 f'<div class="l2" data-q="{escape(fz_q(x["title"]), True)}">{escape(x["title"])} <span class="muted">· {escape(x["why"])} · {t["arch_n"].format(n=x["n"])} · {t["arch_last"]} {escape(x["last"])}</span> '
                 + (f'<button class="lb" data-arb="{escape(x["id"], True)}">{t["arch_back"]}</button> ' if x["arch"] and not x["gone"] else "")
                 + f'<button class="lb" data-arx="{escape(x["id"], True)}">{t["arch_del"]}</button></div>' for x in arx)
                 + f'<div class="muted" style="margin-top:6px">{t["arch_note"]}</div></details>') if arx else "")
             + f'<div class="muted" style="margin-top:10px">{t["foot"].format(k=s["keep_days"], d=s["dm_days"])}</div>')
    js = (JS_COMMON % (_js(u["key"]), _js(t["js"]))) + f"var UID={_js(pid)};" + E2E_JS + LIST_JS + BADGE_JS + BADGE_POLL
    cj = _calls().js(cfg, u)                                  # 0.90: «you are being called» is seen on this page too
    if push_on(cfg):
        js += PUSH_JS + "if(window.Notification&&Notification.permission==='granted')fkPush(false);"
    return _page(cfg, shell, inner, nonce, js + cj), nonce


def page_prefs(cfg, u, shell):
    """The page «🔔 Notifications» — one person's own settings."""
    t, pid = tx(cfg), u["id"]
    nonce = secrets.token_urlsafe(12)
    pf = prefs(cfg, pid)
    q = pf.get("q") if isinstance(pf.get("q"), list) and len(pf.get("q")) == 2 else None
    rs = pf.get("roles") if isinstance(pf.get("roles"), list) else list(ROLE_KEYS)

    def hrs(sel):
        return "".join(f'<option value="{h}"{" selected" if h == sel else ""}>{h}:00</option>' for h in range(24))
    sil = "".join(f'<button data-sil="{k}">{t["sil_" + k]}</button>' for k in ("1h", "day", "on", "off"))
    inner = (f'<div class="top"><a href="/m/chat">{t["back_chat"]}</a><b>{t["notif"]}</b></div><div class="ns">'
             f'<div class="card"><b>{t["quiet"]}</b><div class="muted">' + (t["quiet_on"] + escape(quiet_txt(cfg, pid)) if quiet(cfg, pid) else t["quiet_off"])
             + f'</div><div class="row">{sil}</div><div class="muted">{t["quiet_note"]}</div></div>'
             f'<div class="card"><b>{t["qh"]}</b><div class="row"><label style="padding:0"><input type="checkbox" id="qon"{" checked" if q else ""}> {t["qh_from"]}</label>'
             f'<select id="q0">{hrs(q[0] if q else 20)}</select> {t["qh_to"]} <select id="q1">{hrs(q[1] if q else 7)}</select></div></div>'
             f'<div class="card"><b>{t["convs_h"]}</b><div class="muted">{t["convs_note"]}</div>'
             + "".join(f'<label><input type="checkbox" data-cv="{escape(x["id"], True)}"{"" if x["mute"] else " checked"}> {escape(x["title"])}</label>' for x in list_for(cfg, pid))
             + "</div>"
             + ((f'<div class="card"><b>{t["from_h"]}</b><div class="muted">{t["from_note"]}</div>'
                 + "".join(f'<label><input type="checkbox" data-role="{k}"{" checked" if k in rs else ""}> {t["roles"][k]}</label>' for k in ROLE_KEYS)
                 + f'<div class="muted">{t["from_dm"]}</div></div>') if people(cfg)[pid]["role"] != "worker" else "")
             + (f'<div class="card"><b>{t["tg_h"]}</b><label><input type="checkbox" id="tgz"{" checked" if prefs(cfg, pid).get("tg") else ""}> {t["tg_lbl"]}</label>'
                f'<div class="muted">{t["tg_note"]}</div></div>' if tg_chat(people(cfg)[pid]) else f'<div class="card muted"><b>{t["tg_h"]}</b><br>{t["tg_need"]}</div>')
             + ((f'<div class="card"><b>{t["dev_h"]}</b><div class="muted" id="bs"></div><div class="row"><button id="bon">{t["dev_btn"]}</button>'
                 f'<button id="bts" style="display:none">{t["dev_test"]}</button></div><div class="muted">{t["dev_note"]}</div></div>') if push_on(cfg) else "")
             + "</div>")
    js = (JS_COMMON % (_js(u["key"]), _js(t["js"]))) + BADGE_JS + BADGE_POLL + (PUSH_JS if push_on(cfg) else "") + PREFS_JS
    return _page(cfg, shell, inner, nonce, js), nonce


def page_conv(cfg, u, cv, shell):
    t, s, pid = tx(cfg), scfg(cfg), u["id"]
    nonce = secrets.token_urlsafe(12)
    dm = cv["kind"] == "dm"
    strict = dm and bool(cv.get("strict"))
    title = title_for(cfg, cv, pid)
    ug, vq = urgent_to(cfg, pid, cv), ask_to(cfg, pid, cv)
    if dm:
        head = (f'<div class="muted" style="margin-bottom:10px">{t["you"]} <b>{escape(first_name(u, pid))}</b>. <span class="e2">{t["e2e_head"]}</span> {t["del_after"]} <b id="ttl">{dm_ttl(cfg, cv)}</b> {t["days"]} · '
                f'<button id="cfg" class="lb">{t["tune"]}</button></div><div class="shn">{t["shot_note"]}</div>' + (f'<div class="shn" id="stn">{t["strict_note"]}</div>' if strict else "") + f'<div id="cur">{t["cur_text"]}</div><div id="wm"></div>')
    else:
        who = ", ".join(_name(cfg, i) for i in members(cfg, cv)[:12])
        head = (f'<div class="muted" style="margin-bottom:10px">{t["you"]} <b>{escape(first_name(u, pid))}</b> · {role_label(cfg, people(cfg)[pid])}. {t["seen_by"]} {escape(who)}'
                + (f' · <button id="clr" class="lb">{t["clear"]}</button>' if is_boss(people(cfg).get(pid)) else "")
                + (f' · <button id="arc" class="lb">{t["arch_btn"]}</button>' if is_boss(people(cfg).get(pid)) and cv["kind"] != "all" else "")
                + (f' · <button id="lvn" class="lb" data-n="{escape(cv["team"], True)}">{t["leave_btn"]}</button>' if can_leave(cfg, pid, cv) else "") + "</div>")
    inner = (f'<div class="top stk"><a href="/m/chat">{t["back_chat"]}</a><b>{escape(title)}</b>{_calls().button(cfg, u, cv)}</div>' + head   # 0.90: the line stays in sight
             + '<div id="ms"></div><div id="bar"><div id="ugl"></div>'
             f'<div id="rcl"><span id="rct">{t["js"]["rec"]}0:00</span><button id="rcx">{t["cancel"]}</button></div>'
             '<div id="rp"><span id="rpt"></span> <button id="rpx">✕</button></div><div id="ep"></div>'
             f'<div class="r"><button id="at" title="{escape(t["attach"], True)}">📎</button><input type="file" id="fi" accept="image/*,application/pdf" hidden>'
             f'<button id="em" title="{escape(t["emoji"], True)}">🙂</button>'
             + (f'<button id="ug" title="{escape(t["urgent"], True)}">🔴</button>' if ug else "")
             + (f'<button id="vq" title="{escape(t["ask"], True)}">❓</button>' if vq else "") +
             f'<textarea id="tx" rows="1" maxlength="{s["max_len"]}" placeholder="{escape(t["ph"], True)}"></textarea><button id="sd">➤</button></div></div>'
             f'<div id="md"><div class="mb"><div id="mdt" class="mh"></div><div id="mdb"></div><button id="mdx" class="mx">{t["cancel"]}</button></div></div>')
    js = ((JS_COMMON % (_js(u["key"]), _js(t["js"])))
          + f"var UID={_js(pid)},C={_js(cv['id'])},DM={'true' if dm else 'false'},ST={'true' if strict else 'false'},WM={_js(first_name(u, pid))},TITLE={_js(title)},MAXB={int(s['max_mb'] * 1048576)},RS={_js(REACTS)},EM={_js(EMOJI)},UG={_js(ug)},VQ={_js(vq)},VMAX={VOICE_MB * 1048576};" + E2E_JS + CUR_JS + STRICT_JS + CONV_JS + BADGE_JS + STK_JS + _calls().js(cfg, u, cv))
    return _page(cfg, shell, inner, nonce, js), nonce


def can_leave(cfg, pid, cv):
    """Nodes: a person added on the desk leaves a node (its conversation) themselves. The manager does not — sees all."""
    u = people(cfg).get(pid)
    if not cv or cv.get("kind") != "team" or not u or is_boss(u) or not in_team(u, cv["team"]):
        return False
    try:
        import team
        return pid in team.load(cfg)
    except Exception:  # noqa: BLE001
        return False


def locked(h, method):
    """0.49: a link opened while the entrance is closed leads to the sign-in screen /m; files, audio and requests of the page
    itself get 403 as before."""
    if method == "GET" and "text/html" in (h.headers.get("Accept") or ""):
        if re.fullmatch(r"/m/receipts(\?(g=(mine|team|acc)|id=[0-9]{1,9}))?", h.path):   # a notification about a receipt: after the sign-in it opens, not the home page
            return h._send(200, '<!DOCTYPE html><meta charset="utf-8"><title>FLOKTRON</title><script>try{sessionStorage.setItem("fk-back",'
                                f'JSON.stringify({{u:"{h.path}",t:Date.now()}}))}}catch(e){{}}location.replace("/m")</script>'
                                '<noscript><a href="/m">FLOKTRON</a></noscript>')
        return h._send(303, "", "text/plain", {"Location": "/m"})
    return h._send(403, json.dumps({"ok": False, "error": "locked"}), "application/json")


def lock_page(cfg, shell):
    t = tx(cfg)
    return shell(cfg, t["title"], f'<div class="top"><a href="/m">{t["back_tasks"]}</a></div><div class="card">{t["lock"]}</div>')


def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """The paths /m/chat… — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    pid, t = u["id"], tx(cfg)
    if pid not in people(cfg):
        return h._send(404, "not found", "text/plain")
    if tunnel and not pk.enabled(pid):                        # from outside — only with sign-in protection
        if method == "GET" and path in ("/m/chat", "/m/chat/c", "/m/chat/prefs"):
            return h._send(200, lock_page(cfg, shell))
        return locked(h, method)
    if path.startswith("/m/chat/call/"):                      # 0.90: calls (scripts/team_calls.py), off by default
        return _calls().handle(h, cfg, u, method, path)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    sec = "; Secure" if (C.ccfg(cfg)["web"].get("public_url") or "").startswith("https") else ""
    ck = {"Set-Cookie": f"fk_k={u['key']}; Path=/m; Max-Age=31536000; HttpOnly; SameSite=Strict{sec}"}
    hk = bool(h.headers.get("X-Floktron-Key"))
    if method == "GET":
        if path == "/m/chat":
            body, n = page_list(cfg, u, shell)
            return h._send(200, body, extra={**_csp(n), **ck})
        if path == "/m/chat/c":
            cv = conv(cfg, q.get("id"))
            if not cv or not can_see(cfg, pid, cv):
                return h._send(404, "not found", "text/plain")
            body, n = page_conv(cfg, u, cv, shell)
            return h._send(200, body, extra={**_csp(n), **ck})
        if path == "/m/chat/prefs":                               # 0.48: the person's own notification settings
            body, n = page_prefs(cfg, u, shell)
            return h._send(200, body, extra={**_csp(n), **ck})
        if path == "/m/chat/n":                                   # 0.48: the counter for the app icon and the title — numbers only
            return J(200, {"ok": True, **counts(cfg, pid)})
        if path.startswith("/m/chat/f/"):                         # a file — only for a person who sees its conversation
            r = file_get(cfg, pid, path.rsplit("/", 1)[-1])
            if not r:
                return h._send(404, "not found", "text/plain")
            fp, mime, name = r
            data = at_rest.read_file(fp)
            if data is None:                                      # 1.1.8: encrypted with a key that is not here
                return h._send(404, "not found", "text/plain")
            if mime == "application/octet-stream":                # a sealed file of a private conversation — the phone opens it
                return h._send(200, data, mime, {"Content-Disposition": "attachment; filename=floktron.bin", "Content-Security-Policy": "default-src 'none'; sandbox"})
            return h._send(200, data, mime, {"Content-Disposition": "inline; filename*=UTF-8''" + urllib.parse.quote(name),
                                             "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"})
        if path == "/m/chat/k":                                   # «Write about this task»
            k = q.get("t") or ""                                  # «t», not «k»: «k» in the address is the person's page key
            if k.startswith("chat:"):                             # a task made in the chat → back to that conversation
                cid = task_conv(cfg, k[5:])
                cv = conv(cfg, cid) if cid else None
                if cv and can_see(cfg, pid, cv):
                    return h._send(302, "", "text/plain", {"Location": "/m/chat/c?id=" + cv["id"]})
            title = ""
            for it in C.feed(cfg, pid, days=30):
                for _, d in (it.get("buttons") or []):
                    b = C.parse(d)
                    if b and f"{b[0]}:{b[1]}" == k:
                        title = (it.get("text") or "").strip().split("\n")[0]
            cv = open_task(cfg, pid, k, title)
            if not cv:
                return h._send(400, "bad request", "text/plain")
            return h._send(302, "", "text/plain", {"Location": "/m/chat/c?id=" + cv["id"]})
        if not hk:
            return h._send(403 if path in ("/m/chat/keys", "/m/chat/targets", "/m/chat/poll", "/m/chat/push/key") else 404, "forbidden", "text/plain")
        if path == "/m/chat/push/key":                            # 0.48: the sender's public key, for the device's subscription
            if not push_on(cfg):
                return J(404, {"ok": False, "key": ""})
            return J(200, {"ok": True, "key": _wkey(cfg)[1]})
        if path == "/m/chat/keys":
            ks = keys_for(cfg, pid, q.get("id"))
            return J(200 if ks is not None else 404, {"ok": ks is not None, "keys": ks or []})
        if path == "/m/chat/targets":
            return J(200, {"ok": True, **targets(cfg, pid)})
        if path == "/m/chat/poll":
            cid = q.get("id")
            m = messages(cfg, pid, cid, after=q.get("after") or 0)
            if m is None:
                return J(404, {"ok": False})
            with _L:
                con = _db(cfg)
                try:
                    st = task_status(cfg, con, cid)
                    tm = task_mine(cfg, con, cid, pid)                          # 0.99.66
                finally:
                    con.close()
            return J(200, {"ok": True, "m": m, "alive": alive_ids(cfg, pid, cid, (q.get("have") or "").split(".")) + [x["id"] for x in m], "st": st, "tm": tm, "rx": reactions(cfg, pid, cid), "ur": urgent_state(cfg, pid, cid),
                           "vp": question_state(cfg, pid, cid), "sn": seen_state(cfg, pid, cid), "n": counts(cfg, pid)["n"]})
        return h._send(404, "not found", "text/plain")
    if method != "POST" or not hk or not _origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    if path == "/m/chat/up":                                      # a file: the raw body; the name and caption in headers
        mb = scfg(cfg)["max_mb"]
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n <= 0 or n > mb * 1048576 + 64:
            return J(413 if n > 0 else 400, {"ok": False, "err": t["too_big"].format(mb=f"{mb:g}") if n > 0 else t["empty_file"]})
        data, env = h.rfile.read(n), None
        ev = h.headers.get("X-Env")
        if ev:                                                    # a sealed file of a private conversation
            try:
                env = json.loads(base64.urlsafe_b64decode(ev + "=" * (-len(ev) % 4)).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return J(400, {"ok": False, "err": t["bad_env"]})
        mid, err = upload(cfg, pid, q.get("id") or "", data, urllib.parse.unquote(h.headers.get("X-Name") or ""),
                          urllib.parse.unquote(h.headers.get("X-Caption") or ""), env=env)
        return J(200 if mid else 400, {"ok": bool(mid), "id": mid, "err": err})
    try:
        n = int(h.headers.get("Content-Length") or 0)
        d = json.loads(h.rfile.read(n).decode("utf-8") or "{}") if 0 <= n <= 64000 else None
    except (ValueError, UnicodeDecodeError):
        d = None
    if not isinstance(d, dict):
        return h._send(400, "bad request", "text/plain")

    def num(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0
    if path == "/m/chat/send":
        if d.get("e2e") is not None:
            mid, err = post_e2e(cfg, pid, str(d.get("id") or ""), d.get("e2e"), d.get("reply"))
        else:
            mid, err = post(cfg, pid, str(d.get("id") or ""), d.get("text"), d.get("reply"))
        return J(200 if mid else 400, {"ok": bool(mid), "id": mid, "err": err})
    if path == "/m/chat/wake":                                       # the peer has no key yet: remind them, the text stays on the sender's phone
        return J(200, wake(cfg, pid, str(d.get("id") or "")))
    if path == "/m/chat/leave":                                      # nodes: a person leaves a node themselves
        cv = conv(cfg, str(d.get("id") or ""))
        if not can_leave(cfg, pid, cv):
            return J(400, {"ok": False, "err": t["no_msg"]})
        import team
        code, r = team.leave_self(cfg, pid, cv["team"])
        return J(code, {"ok": bool(r.get("ok")), "err": "" if r.get("ok") else str(r.get("error") or "")})
    if path == "/m/chat/del":
        err = delete(cfg, pid, num(d.get("mid"))) if num(d.get("mid")) else t["no_msg"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/urgent":
        who = str(d.get("who") or "")
        err = urgent(cfg, pid, num(d.get("mid")), who) if (num(d.get("mid")) and PID_RX.match(who)) else t["no_msg"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/task_seen":                                      # 0.99.66: «👁 Seen» on a task given to me
        k = str(d.get("k") or "")                                         # 0.99.78: from the card in «Tasks» — by the task key
        err = (task_seen_key(cfg, pid, k[5:]) if k.startswith("chat:") else
               task_seen(cfg, pid, num(d.get("mid"))) if num(d.get("mid")) else t["tk_none"])
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/seen":
        err = urgent_seen(cfg, pid, num(d.get("mid"))) if num(d.get("mid")) else t["urg_none"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path in ("/m/chat/ask", "/m/chat/answer", "/m/chat/pass"):       # 0.48: «needs an answer»
        fn = {"/m/chat/ask": ask, "/m/chat/answer": answer, "/m/chat/pass": pass_up}[path]
        err = fn(cfg, pid, num(d.get("mid"))) if num(d.get("mid")) else t["no_msg"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path in ("/m/chat/push/sub", "/m/chat/push/unsub", "/m/chat/push/test"):   # 0.48: this device for system notifications
        if path.endswith("/sub"):
            err = push_sub(cfg, pid, d)
        elif path.endswith("/unsub"):
            err = push_unsub(cfg, pid, d.get("ep"))
        else:
            err = push_test(cfg, pid)
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/prefs":                                       # 0.48: the person's own notification settings
        err = set_prefs(cfg, pid, d)
        return J(200 if not err else 400, {"ok": not err, "err": err, "quiet": quiet(cfg, pid)})
    if path == "/m/chat/react":
        err = react(cfg, pid, num(d.get("mid")), str(d.get("e") or ""), env=d.get("e2e")) if num(d.get("mid")) else t["no_msg"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/arch":                                    # 0.99.45: the manager's archive of conversations
        cid = str(d.get("id") or "")
        err = arch_purge(cfg, pid, cid) if d.get("purge") is True else arch_set(cfg, pid, cid, d.get("on") is True)
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/clear":
        err = clear(cfg, pid, str(d.get("id") or ""))
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/key":
        err = register_key(cfg, pid, str(d.get("dev") or ""), d.get("pub"), d.get("label"))
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/wkey":
        r, err = week_key(cfg, pid, d)
        return J(200 if r else 400, dict({"ok": bool(r), "err": err}, **(r or {})))
    if path == "/m/chat/strict":
        err = set_strict(cfg, pid, str(d.get("id") or ""), d.get("on"))
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/ttl":
        err = set_ttl(cfg, pid, str(d.get("id") or ""), d.get("days"))
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/fwd":
        nid, err = forward(cfg, pid, num(d.get("mid")), str(d.get("id") or "")) if num(d.get("mid")) else (None, t["no_msg"])
        return J(200 if nid else 400, {"ok": bool(nid), "id": str(d.get("id") or ""), "err": err})
    if path == "/m/chat/task":
        key, err = make_task(cfg, pid, num(d.get("mid")), str(d.get("who") or ""), str(d.get("due") or "")) if num(d.get("mid")) else (None, t["no_msg"])
        return J(200 if key else 400, {"ok": bool(key), "err": err})
    if path == "/m/chat/open":
        to = str(d.get("to") or "")
        cv = open_dm(cfg, pid, to) if PID_RX.match(to) else None
        return J(200 if cv else 403, {"ok": bool(cv), "id": cv["id"] if cv else None, "err": "" if cv else t["no_access"]})
    return h._send(404, "not found", "text/plain")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = C.load_cfg(argv[argv.index("--config") + 1] if "--config" in argv else None)
    if not enabled(cfg):
        print("team chat is off: config.yaml → channels.enabled and channels.chat.enabled (docs/TEAM_CHAT.md)")
        return 0
    t = TEXT["en"]["roles"]
    P = people(cfg)
    print(f"FLOKTRON team chat · data: {home(cfg)}")
    for pid, u in P.items():
        print(f"  {pid}: {u['name']} · {t[u['role']]} · {u['team'] or '—'} · above: {', '.join(chain(cfg, pid, P)) or '—'}")
    if "purge" in argv:
        print("deleted:", purge(cfg, force=True))
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
