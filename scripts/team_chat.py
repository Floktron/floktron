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
Private = end-to-end encrypted only. Keys (ECDH P-256, WebCrypto) are made on each device and never leave it; this
                 computer keeps the devices' public keys and sealed envelopes (AES-GCM 256 per message, the message
                 key wrapped for every device of the two people: ephemeral ECDH → HKDF-SHA256). Plain text into a
                 private conversation is refused. A new device cannot read what was sent before it was added.
                 Limit: the page itself comes from this computer — this does not protect against a changed page.

Storage:         one SQLite file + a files folder in channels.chat.dir (default ~/.floktron/team_chat — keep it outside
                 any synced cloud folder), mode 0600, secure_delete on. Work messages live keep_days (30), messages
                 with files file_days (90), private ones dm_days (7; the two people choose 1 / 7 / 30). The deletion
                 journal keeps who / when / how many — never the text — for log_days (365).
Nothing is logged: this module writes no log line about a message, a file, a forward or a deletion, reads no
                 browser name and stores no address. Push says only «New message». What is kept and for how long:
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
import urllib.parse
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channels as C  # noqa: E402

ROLES = ("boss", "head", "lead", "worker")
FID_RX = re.compile(r"^[0-9a-f]{32}$")
CID_RX = re.compile(r"^(all|t-[0-9a-f]{12}|d-[0-9a-f]{12}|k-[0-9a-f]{12})$")
PID_RX = re.compile(r"^[\w\-]{1,40}$")
TASK_RX = re.compile(r"^[a-z]{1,10}:[\w\-.]{1,60}$")
DEV_RX = re.compile(r"^[0-9a-f]{16}$")
B64_RX = re.compile(r"^[A-Za-z0-9_\-]+={0,2}$")
TTL_CHOICES = (1, 7, 30)
MIMES = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf"}
PNG_KEEP = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"pHYs", b"sBIT"}
_L = threading.RLock()
_RATE = {}            # (folder, person) → [send times]
_PUSHED = {}          # (folder, person, conversation) → time of the last push
_PURGED = {}          # folder → time of the last clean-up
REACTS = ("👍", "✅", "❤️", "😂", "🙏", "❗")     # reactions: system emoji only, nothing is loaded from outside
EMOJI = "👍 👌 🙏 💪 👏 🤝 ✅ ❌ ❗ ❓ ⏳ 🔥 🙂 😀 😂 😉 😎 🤔 😮 😢 😡 ❤️ 🎉 ☕ 🚚 🏗 🧱 🔧 📦 📷 📞 ☀️".split()
_RRATE = {}           # (folder, person) → [reaction times]

TEXT = {
    "en": dict(
        roles={"boss": "Manager", "head": "Head of department", "lead": "Crew leader", "worker": "Worker"},
        all="Whole team", empty="nothing yet", enc_last="🔒 encrypted", enc_msg="🔒 message", deleted="message deleted", file="file",
        device="device", no_access="no access", dm_plain="private conversations are encrypted only (reload the page)", empty_msg="empty message",
        too_often="too often — wait a minute", empty_file="empty file", too_big="the file is larger than {mb} MB", bad_type="only photos (jpg, png) and pdf",
        fwd_dm="into a private conversation the page forwards by itself, encrypted", gone="the message is already deleted",
        fwd_e2e="an encrypted private message is not forwarded", no_assign="a task cannot be given to this person",
        task_e2e="a task is not made from an encrypted private message", task_dup="already given to this person", bad_key="wrong key",
        key_clash="this device already has another key", bad_env="wrong envelope", key_old="a device key is out of date — reload the page",
        peer_not_ready="this person has never opened the team chat on their device — a private encrypted message cannot be sent to them yet. Write to the crew conversation or «Whole team»", ttl_bad="1, 7 or 30 days", no_msg="no such message", no_react="no such reaction", emoji="Emoji",
        task_from="📌 Task from {n}", due=" · due {w} {d}", due_s=" · due {d}", today="today", tomorrow="tomorrow", see_file="see the file",
        files="📎 files: {n} — in the team chat", discuss="💬 Discuss — «Write about this task»", yes="✅ Done", no="⛔ Not needed",
        assigned="📌 Given to: {n}", st_y="✅ done", st_n="⛔ not needed", st_w="⏳ in progress",
        new_dev="🔐 {n}: a new device ({l})", ttl_set="⏱ {n}: messages are deleted after {d} d.", auto="older than {d} d.",
        title="Team chat", back_tasks="← Tasks", none="No conversations yet.", write_dm="Write privately",
        team_dms="🔒 Private conversations in the team", team_dms_note="The content is encrypted on their phones — you only see that a conversation is going on.",
        last="last", n7="in 7 days", foot="Work conversations are kept on the company's computer and delete themselves after {k} days. Private ones are "
        "encrypted on the phones and deleted after {d} d. (you can change it). No amounts, bank details or passwords here.",
        e2e_head="🔒 End-to-end encrypted — only the two of you can read it.", del_after="Deleted after", days="d.", tune="settings",
        seen_by="Seen by:", clear="clear the conversation", back_chat="← Team chat", attach="Photo or file", ph="Message", cancel="Cancel",
        lock="🔐 From outside the team chat opens only with sign-in protection. Turn on «Sign-in protection» at the bottom of the tasks page "
        "(Face ID, fingerprint or the phone code) — and come back here.",
        d_open="Open the team chat →", d_none="No new messages", d_note="titles and counters only — the text stays in the chat", card="💬 Team chat", new="new", card_sub="· the team's conversation", write_task="💬 Write about this task", own="own", by_boss="manager", cleared="cleared",
        urg_off="urgent messages are turned off", urg_old="only a new message can be made urgent", urg_who="an urgent message cannot be sent to this person", urg_dup="already urgent", urg_limit="no more than {n} urgent messages a day", urg_none="no such urgent message", urg_wait="waiting", urg_seen="✓ seen {t}", urg_pinged="not seen · reminded", urg_up="not seen · passed to: {n}", urg_push="🔴 Urgent — open the team chat",
        urg_ping="🔴 Urgent: {n} has been waiting for you in the team chat since {t}. Open the conversation and press «Seen».", urg_raise="🔴 {w} has not seen an urgent message from {n} ({t}).", urg_raise_conv=" Conversation «{c}» in the team chat.", urg_raise_dm=" Contact them yourself.",
        urg_banner="🔴 Urgent from {n} · {t} — open", urgent="Urgent", you="You —",
        js=dict(urg="🔴 Urgent → ", urg_btn="Seen", urg_arm=". Write and send.", urg_whom="Urgent — to whom", urg_ok="Urgent message sent 🔴", urg_fail="The message went out, but the «urgent» mark was not set", react="Reaction", enc="Encryption: ", no_crypto="This browser cannot encrypt — open it on the phone", mb=" MB", kb=" KB", convs="Conversations",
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
        roles={"boss": "Vadītājs", "head": "Nodaļas vadītājs", "lead": "Brigadieris", "worker": "Darbinieks"},
        all="Visa komanda", empty="vēl tukšs", enc_last="🔒 šifrēts", enc_msg="🔒 ziņa", deleted="ziņa dzēsta", file="fails",
        device="ierīce", no_access="nav piekļuves", dm_plain="privātās sarunas — tikai šifrētas (pārlādējiet lapu)", empty_msg="tukša ziņa",
        too_often="pārāk bieži — uzgaidiet minūti", empty_file="tukšs fails", too_big="fails lielāks par {mb} MB", bad_type="tikai foto (jpg, png) un pdf",
        fwd_dm="uz privāto sarunu lapa pārsūta pati, šifrēti", gone="ziņa jau dzēsta",
        fwd_e2e="šifrētu privāto ziņu nepārsūta", no_assign="šim cilvēkam uzdevumu dot nevar",
        task_e2e="no šifrētas privātās ziņas uzdevumu neveido", task_dup="šim cilvēkam jau uzdots", bad_key="nepareiza atslēga",
        key_clash="šai ierīcei jau ir cita atslēga", bad_env="nepareiza aploksne", key_old="ierīces atslēga novecojusi — pārlādējiet lapu",
        peer_not_ready="šis cilvēks vēl ne reizi nav atvēris saraksti savā ierīcē — privātu šifrētu ziņu viņam pagaidām nosūtīt nevar. Rakstiet brigādes sarunā vai «Visa komanda»", ttl_bad="1, 7 vai 30 dienas", no_msg="tādas ziņas nav", no_react="tādas reakcijas nav", emoji="Emocijzīmes",
        task_from="📌 Uzdevums no {n}", due=" · termiņš {w} {d}", due_s=" · termiņš {d}", today="šodien", tomorrow="rīt", see_file="sk. failu",
        files="📎 faili: {n} — komandas sarakstē", discuss="💬 Apspriest — «Rakstīt par šo uzdevumu»", yes="✅ Izdarīts", no="⛔ Nav vajadzīgs",
        assigned="📌 Uzdots: {n}", st_y="✅ izdarīts", st_n="⛔ nav vajadzīgs", st_w="⏳ darbā",
        new_dev="🔐 {n}: jauna ierīce ({l})", ttl_set="⏱ {n}: ziņas tiek dzēstas pēc {d} d.", auto="vecāks par {d} d.",
        title="Komandas sarakste", back_tasks="← Uzdevumi", none="Sarunu vēl nav.", write_dm="Rakstīt privāti",
        team_dms="🔒 Privātās sarunas komandā", team_dms_note="Saturs ir šifrēts viņu tālruņos — redzams tikai tas, ka saruna notiek.",
        last="pēdējā", n7="7 dienās", foot="Darba sarunas glabājas uzņēmuma datorā un pašas dzēšas pēc {k} dienām. Privātās ir šifrētas tālruņos "
        "un dzēšas pēc {d} d. (var mainīt). Summas, rekvizītus un paroles šeit nerakstām.",
        e2e_head="🔒 Pilnīga šifrēšana — lasāt tikai jūs divi.", del_after="Dzēšas pēc", days="d.", tune="iestatīt",
        seen_by="Redz:", clear="notīrīt sarunu", back_chat="← Sarakste", attach="Foto vai fails", ph="Ziņa", cancel="Atcelt",
        lock="🔐 No ārpuses sarakste atveras tikai ar ieejas aizsardzību. Ieslēdziet «Ieejas aizsardzība» uzdevumu lapas apakšā "
        "(Face ID, pirksta nospiedums vai tālruņa kods) — un atgriezieties šeit.",
        d_open="Atvērt komandas saraksti →", d_none="Jaunu ziņu nav", d_note="tikai nosaukumi un skaitītāji — teksts paliek sarakstē", card="💬 Komandas sarakste", new="jaunas", card_sub="· komandas saruna", write_task="💬 Rakstīt par šo uzdevumu", own="savs", by_boss="vadītājs", cleared="notīrīts",
        urg_off="steidzamās ziņas ir izslēgtas", urg_old="par steidzamu var padarīt tikai jaunu ziņu", urg_who="šim cilvēkam steidzamu ziņu nosūtīt nevar", urg_dup="jau steidzama", urg_limit="ne vairāk kā {n} steidzamas ziņas diennaktī", urg_none="tādas steidzamas ziņas nav", urg_wait="gaida", urg_seen="✓ redzēja {t}", urg_pinged="nav redzējis · atgādināts", urg_up="nav redzējis · nodots: {n}", urg_push="🔴 Steidzami — atveriet saraksti",
        urg_ping="🔴 Steidzami: {n} jūs gaida sarakstē kopš {t}. Atveriet sarunu un nospiediet «Redzēju».", urg_raise="🔴 {w} nav redzējis steidzamu ziņu no {n} ({t}).", urg_raise_conv=" Saruna «{c}» sarakstē.", urg_raise_dm=" Sazinieties ar viņu paši.",
        urg_banner="🔴 Steidzami no {n} · {t} — atvērt", urgent="Steidzami", you="Jūs —",
        js=dict(urg="🔴 Steidzami → ", urg_btn="Redzēju", urg_arm=". Uzrakstiet un nosūtiet.", urg_whom="Steidzami — kam", urg_ok="Steidzamā ziņa nosūtīta 🔴", urg_fail="Ziņa aizgāja, bet atzīme «steidzami» netika uzlikta", react="Reakcija", enc="Šifrēšana: ", no_crypto="Šī pārlūkprogramma neprot šifrēt — atveriet tālrunī", mb=" MB", kb=" KB", convs="Sarunas",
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
        roles={"boss": "Управляющий", "head": "Руководитель отдела", "lead": "Бригадир", "worker": "Работник"},
        all="Вся команда", empty="пока пусто", enc_last="🔒 зашифровано", enc_msg="🔒 сообщение", deleted="сообщение удалено", file="файл",
        device="устройство", no_access="нет доступа", dm_plain="личные — только с шифрованием (обновите страницу)", empty_msg="пустое сообщение",
        too_often="слишком часто — подождите минуту", empty_file="пустой файл", too_big="файл больше {mb} МБ", bad_type="можно только фото (jpg, png) и pdf",
        fwd_dm="в личный страница пересылает сама, с шифрованием", gone="сообщение уже удалено",
        fwd_e2e="зашифрованное личное не пересылается", no_assign="этому человеку поручить нельзя",
        task_e2e="из личного зашифрованного дело не делается", task_dup="уже поручено этому человеку", bad_key="неверный ключ",
        key_clash="это устройство уже с другим ключом", bad_env="неверный конверт", key_old="ключ устройства устарел — обновите страницу",
        peer_not_ready="этот человек ещё ни разу не открывал переписку на своём устройстве — личное зашифрованное ему пока не отправить. Напишите в разговор бригады или «Вся команда»", ttl_bad="1, 7 или 30 дней", no_msg="нет такого сообщения", no_react="такой реакции нет", emoji="Смайлики",
        task_from="📌 Дело от {n}", due=" · срок {w} {d}", due_s=" · срок {d}", today="сегодня", tomorrow="завтра", see_file="см. файл",
        files="📎 файлов: {n} — в переписке", discuss="💬 Обсудить — «Написать по делу»", yes="✅ Сделано", no="⛔ Не нужно",
        assigned="📌 Поручено: {n}", st_y="✅ сделано", st_n="⛔ не нужно", st_w="⏳ в работе",
        new_dev="🔐 {n}: новое устройство ({l})", ttl_set="⏱ {n}: сообщения удаляются через {d} дн.", auto="старше {d} дн.",
        title="Переписка команды", back_tasks="← Дела", none="Разговоров пока нет.", write_dm="Написать лично",
        team_dms="🔒 Личные разговоры команды", team_dms_note="Содержание зашифровано на их телефонах — видно только, что разговор идёт.",
        last="последнее", n7="за 7 дн.", foot="Рабочие разговоры хранятся на компьютере компании и удаляются сами через {k} дней. Личные — "
        "зашифрованы на телефонах, удаляются через {d} дн. (можно поменять). Суммы, реквизиты и пароли сюда не пишем.",
        e2e_head="🔒 Сквозное шифрование — читаете только вы двое.", del_after="Удаляются через", days="дн.", tune="настроить",
        seen_by="Видят:", clear="очистить разговор", back_chat="← Переписка", attach="Фото или файл", ph="Сообщение", cancel="Отмена",
        lock="🔐 Переписка через интернет открывается только с защитой входа. Включите «Защита входа» внизу страницы дел "
        "(Face ID, отпечаток или код телефона) — и вернитесь сюда.",
        d_open="Открыть переписку →", d_none="Новых сообщений нет", d_note="только названия и счётчики — текст остаётся в переписке", card="💬 Переписка", new="нов.", card_sub="· переписка команды", write_task="💬 Написать по делу", own="своё", by_boss="управляющий", cleared="очистка",
        urg_off="срочные сообщения выключены", urg_old="срочным можно сделать только новое сообщение", urg_who="этому человеку срочно написать нельзя", urg_dup="уже срочное", urg_limit="не больше {n} срочных в сутки", urg_none="нет такого срочного", urg_wait="ждёт", urg_seen="✓ видел {t}", urg_pinged="не увидел · напомнили", urg_up="не увидел · передано: {n}", urg_push="🔴 Срочно — откройте переписку",
        urg_ping="🔴 Срочно: {n} ждёт вас в переписке с {t}. Откройте разговор и нажмите «Видел».", urg_raise="🔴 {w} не увидел срочное сообщение от {n} ({t}).", urg_raise_conv=" Разговор «{c}» в переписке.", urg_raise_dm=" Свяжитесь с ним сами.",
        urg_banner="🔴 Срочно от {n} · {t} — открыть", urgent="Срочно", you="Вы —",
        js=dict(urg="🔴 Срочно → ", urg_btn="Видел", urg_arm=". Напишите и отправьте.", urg_whom="Срочно — кому", urg_ok="Срочное отправлено 🔴", urg_fail="Сообщение ушло, но пометка «срочно» не поставилась", react="Реакция", enc="Шифрование: ", no_crypto="Этот браузер не умеет шифровать — откройте на телефоне", mb=" МБ", kb=" КБ", convs="Разговоры",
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
    return {"enabled": s.get("enabled") is True, "keep_days": num("keep_days", 30), "file_days": num("file_days", 90), "dm_days": num("dm_days", 7),
            "log_days": num("log_days", 365), "max_len": num("max_len", 2000), "per_min": num("per_min", 20), "max_mb": num("max_mb", 15.0, float)}


def ucfg(cfg):
    """Urgent messages: channels.chat.urgent — on with the chat unless enabled: false."""
    s = (C.ccfg(cfg).get("chat") or {}).get("urgent")
    s = s if isinstance(s, dict) else {}

    def num(k, d):
        try:
            return max(1, int(s.get(k) or d))
        except (TypeError, ValueError):
            return d
    return {"on": s.get("enabled") is not False, "ping": num("ping_min", 5), "up": num("up_min", 5), "per_day": num("per_day", 3)}


def enabled(cfg):
    return C.enabled(cfg) and scfg(cfg)["enabled"]


def home(cfg):
    """The folder with the base and the files. Default ~/.floktron/team_chat — outside any synced cloud folder."""
    d = os.path.expanduser(str((C.ccfg(cfg).get("chat") or {}).get("dir") or ""))
    return d if d and os.path.isabs(d) else os.path.join(os.path.expanduser("~"), ".floktron", "team_chat")


def files_dir(cfg):
    return os.path.join(home(cfg), "files")


def _db(cfg):
    d = home(cfg)
    os.makedirs(d, mode=0o700, exist_ok=True)
    path = os.path.join(d, "chat.db")
    new = not os.path.exists(path)
    con = sqlite3.connect(path, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA secure_delete=ON")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript("""
CREATE TABLE IF NOT EXISTS conv(id TEXT PRIMARY KEY, kind TEXT, title TEXT, team TEXT, a TEXT, b TEXT, task TEXT, created REAL, ttl INTEGER);
CREATE TABLE IF NOT EXISTS msg(id INTEGER PRIMARY KEY AUTOINCREMENT, conv TEXT REFERENCES conv(id) ON DELETE CASCADE,
                               uid TEXT, ts REAL, text TEXT, reply_to INTEGER, kind TEXT DEFAULT 'text', fwd TEXT);
CREATE INDEX IF NOT EXISTS msg_conv ON msg(conv, id);
CREATE TABLE IF NOT EXISTS seen(uid TEXT, conv TEXT, last INTEGER, PRIMARY KEY(uid, conv));
CREATE TABLE IF NOT EXISTS dellog(ts REAL, by TEXT, conv TEXT, n INTEGER, why TEXT);
CREATE TABLE IF NOT EXISTS att(fid TEXT PRIMARY KEY, msg INTEGER, name TEXT, mime TEXT, size INTEGER);
CREATE INDEX IF NOT EXISTS att_msg ON att(msg);
CREATE TABLE IF NOT EXISTS task(key TEXT PRIMARY KEY, conv TEXT, msg INTEGER, by TEXT, who TEXT, due TEXT, created REAL);
CREATE INDEX IF NOT EXISTS task_msg ON task(msg);
CREATE TABLE IF NOT EXISTS dkey(uid TEXT, dev TEXT, pub TEXT, label TEXT, created REAL, PRIMARY KEY(uid, dev));
CREATE TABLE IF NOT EXISTS react(msg INTEGER, uid TEXT, e TEXT, ts REAL, PRIMARY KEY(msg, uid));
CREATE TABLE IF NOT EXISTS urgent(msg INTEGER PRIMARY KEY, who TEXT, by TEXT, ts REAL, step INTEGER, next REAL, seen REAL, up TEXT);
""")
    if new:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return con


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
        con.execute(f"DELETE FROM msg WHERE id IN ({q})", part)    # nosec B608
    return len(ids)


def _write_file(cfg, data):
    fid = secrets.token_hex(16)
    os.makedirs(files_dir(cfg), mode=0o700, exist_ok=True)
    fd = os.open(os.path.join(files_dir(cfg), fid), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return fid


# ---------------------------------------------------------------- people and the chain
def people(cfg):
    """{id: person} — channels.people with chat: true (plus role, team, reports_to)."""
    if not enabled(cfg):
        return {}
    raw = C.ccfg(cfg)["people"] or {}
    out = {}
    for pid, u in C.people(cfg).items():
        b = dict(raw.get(pid) or raw.get(_raw_key(raw, pid)) or {})
        if b.get("chat") is not True or not PID_RX.match(pid):
            continue
        r = "boss" if (u.get("manager") or b.get("role") == "boss") else (b.get("role") if b.get("role") in ROLES else "worker")
        out[pid] = dict(u, role=r, team=str(b.get("team") or "")[:60], reports_to=str(b.get("reports_to") or ""))
    return out


def _raw_key(raw, pid):
    return next((k for k in raw if str(k) == pid), pid)


def is_boss(u):
    return (u or {}).get("role") == "boss"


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


def first_name(u, pid=""):
    return (str((u or {}).get("name") or pid).split() or [pid])[0][:30]


def _name(cfg, pid):
    return first_name(C.people(cfg).get(pid), pid)


def can_dm(cfg, a, b, P=None):
    P = P if P is not None else people(cfg)
    if a == b or a not in P or b not in P:
        return False
    if is_boss(P[a]) or is_boss(P[b]):
        return True
    if b in chain(cfg, a, P) or a in chain(cfg, b, P):
        return True
    return bool(P[a]["team"]) and P[a]["team"] == P[b]["team"]


def can_see(cfg, pid, cv, P=None):
    P = P if P is not None else people(cfg)
    if pid not in P or not cv:
        return False
    u = P[pid]
    if cv["kind"] == "all":
        return True
    if cv["kind"] == "dm":
        return pid in (cv["a"], cv["b"])
    if is_boss(u):
        return True
    if cv["kind"] == "team":
        return u["team"] == cv["team"] or any(x["team"] == cv["team"] and pid in chain(cfg, i, P) for i, x in P.items())
    if cv["kind"] == "task":
        return pid == cv["a"] or pid in chain(cfg, cv["a"], P)
    return False


def members(cfg, cv):
    P = people(cfg)
    return [i for i in P if can_see(cfg, i, cv, P)]


# ---------------------------------------------------------------- conversations
def _ensure(con, cid, kind, title, team="", a="", b="", task=""):
    con.execute("INSERT OR IGNORE INTO conv(id,kind,title,team,a,b,task,created) VALUES(?,?,?,?,?,?,?,?)",
                (cid, kind, title, team, a, b, task, time.time()))
    return dict(con.execute("SELECT * FROM conv WHERE id=?", (cid,)).fetchone())


def sync(cfg):
    """«Whole team» and one conversation per crew / department appear by themselves."""
    with _L:
        con = _db(cfg)
        try:
            _ensure(con, "all", "all", "")
            for t in sorted({u["team"] for u in people(cfg).values() if u["team"]}):
                _ensure(con, "t-" + _h("team|" + t), "team", t, team=t)
        finally:
            con.close()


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
            return _ensure(con, "d-" + _h(f"dm|{x}|{y}"), "dm", "", a=x, b=y)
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
            return _ensure(con, "k-" + _h(f"task|{pid}|{task_key}"), "task", title, a=pid, task=task_key)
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
            out = []
            for r in con.execute("SELECT * FROM conv").fetchall():
                cv = dict(r)
                if not can_see(cfg, pid, cv, P):
                    continue
                last = con.execute("SELECT id, uid, ts, text, kind FROM msg WHERE conv=? ORDER BY id DESC LIMIT 1", (cv["id"],)).fetchone()
                seen = con.execute("SELECT last FROM seen WHERE uid=? AND conv=?", (pid, cv["id"])).fetchone()
                unread = con.execute("SELECT COUNT(*) FROM msg WHERE conv=? AND id>? AND uid<>?", (cv["id"], seen[0] if seen else 0, pid)).fetchone()[0]
                if cv["kind"] in ("dm", "task") and not last:
                    continue                                     # empty private / task conversations do not litter the list
                line = ""
                if last:
                    line = _name(cfg, last["uid"]) + ": " + (t["enc_last"] if cv["kind"] == "dm" else (last["text"][:80] or "📎"))
                out.append({"id": cv["id"], "kind": cv["kind"], "title": title_for(cfg, cv, pid), "unread": unread,
                            "ts": last["ts"] if last else cv["created"], "last": line})
            out.sort(key=lambda x: (x["kind"] != "all", -x["ts"]))
            return out
        finally:
            con.close()


def unread_total(cfg, pid):
    try:
        return sum(x["unread"] for x in list_for(cfg, pid))
    except (sqlite3.Error, OSError):
        return 0


def contacts(cfg, pid):
    P = people(cfg)
    t = tx(cfg)["roles"]
    return sorted(((i, first_name(u, i), t[u["role"]], u["team"]) for i, u in P.items() if can_dm(cfg, pid, i, P)),
                  key=lambda x: (ROLES.index(P[x[0]]["role"]), x[1]))


# ---------------------------------------------------------------- messages
def _clean(text, n):
    s = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    s = "".join(ch for ch in s if ch == "\n" or (ord(ch) >= 32 and ord(ch) != 127 and not (0x202A <= ord(ch) <= 0x202E) and not (0x2066 <= ord(ch) <= 0x2069)))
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
    with _L:
        con = _db(cfg)
        try:
            mid = con.execute("INSERT INTO msg(conv,uid,ts,text,reply_to) VALUES(?,?,?,?,?)", (cid, pid, time.time(), body, _reply_id(con, cid, reply_to))).lastrowid
            con.execute("INSERT OR REPLACE INTO seen(uid,conv,last) VALUES(?,?,?)", (pid, cid, mid))
        finally:
            con.close()
    for r in members(cfg, cv):
        if r != pid:
            _push(cfg, r, cid)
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
            return [{"id": r["id"], "me": r["uid"] == pid, "who": _name(cfg, r["uid"]),
                     "role": t["roles"][P[r["uid"]]["role"]] if r["uid"] in P else "",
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
    """The type comes from the content, never from the name. Only jpg / png / pdf."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:5] == b"%PDF-":
        return "application/pdf"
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


def upload(cfg, pid, cid, data, name, caption, env=None):
    """A file into a conversation → (message id, '') or (None, the reason). Private — only sealed (env is the envelope)."""
    s, t, cv = scfg(cfg), tx(cfg), conv(cfg, cid)
    if not cv or not can_see(cfg, pid, cv):
        return None, t["no_access"]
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
            _push(cfg, r, cid)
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
                    with open(os.path.join(files_dir(cfg), a["fid"]), "rb") as g:
                        fid = _write_file(cfg, g.read())
                except OSError:
                    continue
                con.execute("INSERT INTO att VALUES(?,?,?,?,?)", (fid, nid, a["name"], a["mime"], a["size"]))
            con.execute("INSERT OR REPLACE INTO seen(uid,conv,last) VALUES(?,?,?)", (pid, to_cid, nid))
        finally:
            con.close()
    for x in members(cfg, dst):
        if x != pid:
            _push(cfg, x, to_cid)
    return nid, ""


def _send_task(cfg, who, text, key):
    """The task goes to the person's feed (their page always shows it) and to their channel: push, a summary letter, or
    Telegram for the manager. Buttons «fk:chat:<key>:y|n» — a press lands in data/task_actions.jsonl like any other."""
    t = tx(cfg)
    u = C.people(cfg)[who]
    btns = [[t["yes"], f"fk:chat:{key}:y"], [t["no"], f"fk:chat:{key}:n"]]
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
    if who not in P or not (who == pid or can_dm(cfg, pid, who, P)):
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
        st = {"y": t["st_y"], "n": t["st_n"]}.get(a.get("ans"), t["st_w"])
        when = f" {str(a['ts'])[11:16]}" if a.get("ans") in ("y", "n") and a.get("ts") else ""
        line = f"📌 {_name(cfg, k['who'])}" + (t["due_s"].format(d=f"{k['due'][8:10]}.{k['due'][5:7]}") if k["due"] else "") + f" · {st}{when}"
        out[k["msg"]] = (out[k["msg"]] + "\n" if k["msg"] in out else "") + line
    return out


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
            for (d,) in con.execute("SELECT dev FROM dkey WHERE uid=? ORDER BY created DESC, rowid DESC", (pid,)).fetchall()[5:]:
                con.execute("DELETE FROM dkey WHERE uid=? AND dev=?", (pid, d))
            dms = [r[0] for r in con.execute("SELECT id FROM conv WHERE kind='dm' AND (a=? OR b=?)", (pid, pid))]
        finally:
            con.close()
    for cid in dms:
        _sys(cfg, cid, pid, t["new_dev"].format(n=_name(cfg, pid), l=label))
    return ""


def keys_for(cfg, pid, cid):
    cv = conv(cfg, cid)
    if not cv or cv["kind"] != "dm" or not can_see(cfg, pid, cv):
        return None
    with _L:
        con = _db(cfg)
        try:
            return [{"u": r["uid"], "d": r["dev"], "k": json.loads(r["pub"])}
                    for r in con.execute("SELECT * FROM dkey WHERE uid IN (?,?) ORDER BY created", (cv["a"], cv["b"]))]
        finally:
            con.close()


def _env_check(cfg, env, cv, con):
    """The envelope: {v:1, iv, ct, k:{"person/device":{e:jwk, i, w}}, fi?}. Every addressee is a registered device of the two."""
    t = tx(cfg)
    if not isinstance(env, dict) or env.get("v") != 1 or not _b64ok(env.get("iv"), 24) or not _b64ok(env.get("ct"), 24000):
        return t["bad_env"]
    if "fi" in env and not _b64ok(env["fi"], 24):
        return t["bad_env"]
    k = env.get("k")
    if not isinstance(k, dict) or not (0 < len(k) <= 10) or set(env) - {"v", "iv", "ct", "k", "fi"}:
        return t["bad_env"]
    known = {f"{r[0]}/{r[1]}" for r in con.execute("SELECT uid, dev FROM dkey WHERE uid IN (?,?)", (cv["a"], cv["b"]))}
    for kid, w in k.items():
        if kid not in known or not isinstance(w, dict) or not _jwk_ok(w.get("e")) or not _b64ok(w.get("i"), 24) or not _b64ok(w.get("w"), 120):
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
    _push(cfg, other, cv["id"])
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
            for cv in con.execute("SELECT * FROM conv WHERE kind='dm' AND a<>? AND b<>?", (pid, pid)).fetchall():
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
            con.execute("INSERT INTO urgent(msg,who,by,ts,step,next,seen,up) VALUES(?,?,?,?,0,?,NULL,'')", (int(mid), who, pid, now, now + u["ping"] * 60))
        finally:
            con.close()
    _push_urgent(cfg, who)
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
    return "".join(f'<a href="/m/chat/c?id={escape(x["cid"], True)}" style="display:block;text-decoration:none;background:#dc2626;color:#fff;font-weight:700;'
                   f'border-radius:12px;padding:12px 14px;margin:8px 0">{escape(t["urg_banner"].format(n=x["from"], t=x["t"]))}</a>' for x in urgent_open(cfg, pid))


def _push_urgent(cfg, pid):
    """A push «Urgent» — no name, no text, high priority; not held back by the pause of ordinary pushes."""
    u = C.people(cfg).get(pid)
    if not u or not u["push"]:
        return
    out, body = cfg.get("_outbox"), tx(cfg)["urg_push"]
    if out:
        C.push(cfg, u, "", out, urgent=body)
    else:
        threading.Thread(target=C.push, args=(cfg, u, "", None, body), daemon=True).start()


def _notify(cfg, who, text):
    """One line without buttons to the person's feed and channel (a summary letter, or Telegram for the manager) plus the urgent push."""
    u = C.people(cfg).get(who)
    if not u:
        return
    p = C.paths(cfg)
    C._append(p["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "person": who, "text": text[:3900], "buttons": []})
    if u["channel"] == "email" and u["email"]:
        C._append(p["queue"], {"person": who, "text": text[:3900], "buttons": []})
    if u["channel"] == "telegram" and u["manager"] and not cfg.get("_outbox"):
        def go():
            import task_notice
            task_notice._telegram(cfg, text, [])
        threading.Thread(target=go, daemon=True).start()
    _push_urgent(cfg, who)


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
                    _notify(cfg, who, t["urg_ping"].format(n=_name(cfg, by), t=_hm(r["ts"])))
                    step = 1
                else:
                    done = [i for i in up.split(",") if i]
                    left = [i for i in chain(cfg, who, P) if i != by and i not in done]
                    if left and len(done) < 3:
                        cv = dict(con.execute("SELECT * FROM conv WHERE id=?", (r["conv"],)).fetchone())
                        _notify(cfg, left[0], t["urg_raise"].format(w=_name(cfg, who), n=_name(cfg, by), t=_hm(r["ts"]))
                                + (t["urg_raise_conv"].format(c=title_for(cfg, cv, left[0])) if can_see(cfg, left[0], cv, P) else t["urg_raise_dm"]))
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
    """A background thread of the page: checks urgent messages every 30 s. One per data folder; not started in tests (cfg["_outbox"])."""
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
            except Exception:  # noqa: BLE001  # nosec B110 — the next round tries again; nothing about a message is logged
                pass
    threading.Thread(target=loop, daemon=True).start()
    return True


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
    with _L:
        con = _db(cfg)
        try:
            old = [x[0] for x in con.execute("SELECT id FROM msg WHERE ts<? AND (id NOT IN (SELECT msg FROM att) OR ts<?)", (lim, flim)).fetchall()]
            for cv in con.execute("SELECT id, ttl FROM conv WHERE kind='dm'").fetchall():        # private — their own time
                dl = now - (cv["ttl"] or s["dm_days"]) * 86400
                old += [x[0] for x in con.execute("SELECT id FROM msg WHERE conv=? AND ts<? AND ts>=?", (cv["id"], dl, lim)).fetchall()]
            n = _drop(cfg, con, old)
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
                con.execute("VACUUM")
        finally:
            con.close()
    return n


def _push(cfg, pid, cid):
    """«New message» — nothing else: no name, no text (channels.push with an empty word)."""
    u = C.people(cfg).get(pid)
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
    t = tx(cfg)
    return {"person": b, "total": sum(x["unread"] for x in lst), "people": len(P), "port": int(C.ccfg(cfg)["web"]["port"]),
            "L": {"title": t["card"], "open": t["d_open"], "none": t["d_none"], "note": t["d_note"], "new": t["new"]},
            "rows": [{"id": x["id"], "title": x["title"], "unread": x["unread"], "kind": x["kind"],
                      "when": datetime.datetime.fromtimestamp(x["ts"]).strftime("%d.%m %H:%M")} for x in lst[:8]]}


def card_link(cfg, u):
    """The card «💬 Team chat · N new» at the top of the tasks page."""
    if u["id"] not in people(cfg):
        return ""
    t, n = tx(cfg), unread_total(cfg, u["id"])
    return _banner(cfg, u["id"]) + (f'<a class="card" href="/m/chat" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["card"]}'
            + (f' · <span style="color:var(--acc)">{n} {t["new"]}</span>' if n else f' <span class="muted">{t["card_sub"]}</span>') + ' →</a>')


# ---------------------------------------------------------------- the page
def local(h):
    """A request from this very computer (not through the tunnel, not from the network)."""
    if (getattr(h, "client_address", None) or ("",))[0] not in ("127.0.0.1", "::1"):
        return False
    if any(h.headers.get(x) for x in ("Cf-Ray", "Cf-Connecting-Ip", "X-Forwarded-For", "Cf-Access-Jwt-Assertion")):
        return False
    return (h.headers.get("Host") or "").split(":")[0].lower() in ("127.0.0.1", "localhost")


def _origin_ok(h):
    o = h.headers.get("Origin")
    return not o or (urllib.parse.urlsplit(o).netloc or "").lower() == (h.headers.get("Host") or "").lower()


def _csp(nonce):
    return {"Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' blob:; "
                                       "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'"}


def _js(v):
    return json.dumps(v, ensure_ascii=False).replace("<", "\\u003c")


CSS = """.cv{display:block;text-decoration:none;color:var(--ink)}.cv .u{float:right;background:var(--acc);color:#fff;border-radius:999px;font-size:13px;font-weight:700;padding:1px 9px}
.cv .l{color:var(--mut);font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
.top{display:flex;gap:8px;align-items:center;margin:4px 0 8px}.top a{color:var(--acc);text-decoration:none;font-weight:600}
#ms{display:flex;flex-direction:column;gap:8px;padding-bottom:150px}
.m{max-width:85%;background:var(--card);border:1px solid var(--line);border-radius:14px 14px 14px 4px;padding:8px 11px;align-self:flex-start}
.m.me{align-self:flex-end;background:#1A365D;color:#fff;border-color:#1A365D;border-radius:14px 14px 4px 14px}
.m .w{font-size:12px;font-weight:700;color:var(--acc)}.m.me .w{display:none}.m .x{white-space:pre-wrap;overflow-wrap:anywhere}
.m .f{font-size:11px;opacity:.7;margin-top:3px;display:flex;gap:10px;justify-content:flex-end}.m .f button{background:none;border:0;color:inherit;font-size:12px;padding:0;text-decoration:underline;cursor:pointer}
.m .q{font-size:13px;border-left:3px solid var(--acc);padding-left:7px;margin-bottom:4px;opacity:.85;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#bar{position:fixed;left:0;right:0;bottom:0;background:var(--bg);border-top:1px solid var(--line);padding:8px 16px calc(8px + env(safe-area-inset-bottom))}
#rp{display:none;font-size:13px;color:var(--mut);margin-bottom:6px}#rp button{background:none;border:0;color:var(--acc);font-size:13px}
#bar .r{display:flex;gap:8px}#tx{flex:1;min-height:44px;max-height:140px;border:1px solid var(--line);border-radius:12px;padding:10px;font:16px/1.35 inherit;background:var(--card);color:var(--ink);resize:none}
#sd{border:0;border-radius:12px;background:var(--ok);color:#fff;font-size:16px;font-weight:700;padding:0 16px}
.m img.im{display:block;max-width:100%;max-height:340px;border-radius:10px;margin:4px 0}.m a.fa{color:inherit;display:block;font-weight:600;margin:4px 0}
.tk{font-size:13px;font-weight:600;margin-top:5px;white-space:pre-line;color:var(--ok)}.m.me .tk{color:#bfe6a8}
#at{border:1px solid var(--line);background:var(--card);border-radius:12px;font-size:20px;padding:0 10px}
#md{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;align-items:flex-end;z-index:9}#md .mb{background:var(--bg);width:100%;max-height:75vh;overflow:auto;border-radius:16px 16px 0 0;padding:14px 16px calc(14px + env(safe-area-inset-bottom))}
.mh{font-weight:700;margin-bottom:8px}.mi{display:block;width:100%;text-align:left;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:10px;padding:11px 12px;margin:6px 0;font-size:15px}
.mx{width:100%;border:0;background:none;color:var(--acc);font-size:16px;padding:12px}#md .muted{margin-top:8px}
.l2{padding:4px 0}.lb{background:none;border:0;color:var(--acc);font-size:13px;padding:0;text-decoration:underline}.sy{align-self:center;font-size:12px;color:var(--mut);text-align:center;max-width:90%}.e2{font-size:12px;color:var(--ok);font-weight:600}
.m .f{flex-wrap:wrap}.m .f span{white-space:nowrap}.rx{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}.rx:empty{display:none}.rc{border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:999px;font-size:13px;padding:1px 8px;cursor:pointer}.rc.my{border-color:var(--acc);background:#ede9fe;color:#1A365D;font-weight:700}
.rk{display:none;gap:2px;margin-top:5px;flex-wrap:wrap}.rk button{border:0;background:none;font-size:22px;padding:2px 5px;cursor:pointer}
#em{border:1px solid var(--line);background:var(--card);border-radius:12px;font-size:20px;padding:0 8px}#ep{display:none;flex-wrap:wrap;gap:2px;margin-bottom:6px;max-height:128px;overflow:auto}#ep button{border:0;background:none;font-size:24px;padding:3px 6px;cursor:pointer}
.m.urg{border:2px solid #dc2626}.ur{display:none;font-size:13px;font-weight:700;color:#dc2626;margin-top:5px}.m.me .ur{color:#fecaca}.ur button{margin-left:8px;border:0;border-radius:999px;background:#dc2626;color:#fff;font-size:14px;font-weight:700;padding:5px 14px}#ug{border:1px solid var(--line);background:var(--card);border-radius:12px;font-size:18px;padding:0 8px}#bar.ug #ug{background:#dc2626;border-color:#dc2626}#bar.ug #tx{border:2px solid #dc2626}#ugl{display:none;font-size:13px;font-weight:700;color:#dc2626;margin-bottom:6px}#bar.ug #ugl{display:block}
.pp{display:flex;flex-wrap:wrap;gap:6px}.pp button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:7px 12px;font-size:14px}"""

JS_COMMON = """var U=%s,T=%s;function post(p,d){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':U},body:JSON.stringify(d)}).then(function(r){return r.json()})}
function msg(t){var m=document.getElementById('msg');m.textContent=t;m.style.display='flex';clearTimeout(window._mt);window._mt=setTimeout(function(){m.style.display='none'},2500)}
var _hid=0;document.addEventListener('visibilitychange',function(){if(document.hidden)_hid=Date.now();else if(_hid&&Date.now()-_hid>600000)location.reload()});"""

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
function ensure(){return mine().then(function(m){if(m.reg)return m;return post('/m/chat/key',{dev:m.dev,pub:m.pub,label:label()}).then(function(r){if(!r.ok)throw new Error(r.err);m.reg=true;return put(ID,m).then(function(){return m})})})}
function kek(priv,pub,info){return S.importKey('jwk',{kty:'EC',crv:'P-256',x:pub.x,y:pub.y},{name:'ECDH',namedCurve:'P-256'},false,[]).then(function(pk){return S.deriveBits({name:'ECDH',public:pk},priv,256)})
.then(function(bits){return S.importKey('raw',bits,'HKDF',false,['deriveKey'])}).then(function(h){return S.deriveKey({name:'HKDF',hash:'SHA-256',salt:new Uint8Array(32),info:en.encode('floktron-e2e-v1|'+info)},h,{name:'AES-GCM',length:256},false,['encrypt','decrypt'])})}
function seal(keys,obj,file){var K,raw,iv=crypto.getRandomValues(new Uint8Array(12)),env={v:1,iv:b64(iv),k:{}};
return S.generateKey({name:'AES-GCM',length:256},true,['encrypt','decrypt']).then(function(k){K=k;return S.exportKey('raw',k)}).then(function(r){raw=r;return S.encrypt({name:'AES-GCM',iv:iv},K,en.encode(JSON.stringify(obj)))})
.then(function(ct){env.ct=b64(ct);return Promise.all(keys.map(function(x){var id=x.u+'/'+x.d;return S.generateKey({name:'ECDH',namedCurve:'P-256'},true,['deriveBits']).then(function(e){
return Promise.all([S.exportKey('jwk',e.publicKey),kek(e.privateKey,x.k,id)]).then(function(a){var wi=crypto.getRandomValues(new Uint8Array(12));
return S.encrypt({name:'AES-GCM',iv:wi},a[1],raw).then(function(w){env.k[id]={e:{kty:'EC',crv:'P-256',x:a[0].x,y:a[0].y},i:b64(wi),w:b64(w)}})})})}))})
.then(function(){if(!file)return {env:env};var fi=crypto.getRandomValues(new Uint8Array(12));env.fi=b64(fi);return S.encrypt({name:'AES-GCM',iv:fi},K,file).then(function(fc){return {env:env,blob:fc}})})}
function open(env){return mine().then(function(m){var id=UID+'/'+m.dev,w=env.k[id];if(!w)throw new Error('nokey');
return kek(m.priv,w.e,id).then(function(kk){return S.decrypt({name:'AES-GCM',iv:ub(w.i)},kk,ub(w.w))}).then(function(raw){return S.importKey('raw',raw,'AES-GCM',false,['decrypt'])})
.then(function(K){return S.decrypt({name:'AES-GCM',iv:ub(env.iv)},K,ub(env.ct)).then(function(pt){return {o:JSON.parse(de.decode(pt)),K:K}})})})}
function openFile(env,K,buf){return S.decrypt({name:'AES-GCM',iv:ub(env.fi)},K,buf)}
return {ensure:ensure,seal:seal,open:open,openFile:openFile,b64:b64,ok:!!(window.crypto&&crypto.subtle&&window.indexedDB)}})();"""

LIST_JS = """if(E2E.ok)E2E.ensure().catch(function(){});
document.querySelectorAll('button[data-to]').forEach(function(b){b.onclick=function(){post('/m/chat/open',{to:b.getAttribute('data-to')}).then(function(r){if(r.id)location.href='/m/chat/c?id='+r.id;else msg(r.err||T.no_access)})}});
setInterval(function(){if(!document.hidden)location.reload()},30000);"""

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
function magic(b){var a=new Uint8Array(b.slice(0,8));if(a[0]===0xFF&&a[1]===0xD8)return 'image/jpeg';if(a[0]===0x89&&a[1]===0x50&&a[2]===0x4E&&a[3]===0x47)return 'image/png';
if(a[0]===0x25&&a[1]===0x50&&a[2]===0x44&&a[3]===0x46)return 'application/pdf';return ''}
function sealSend(id,obj,bytes,reply){return E2E.ensure().then(function(){return keys(id)}).then(function(ks){return E2E.seal(ks,obj,bytes)}).then(function(x){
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
function showFile(d,a,url){var l=el('a','fa');l.href=url;l.target='_blank';l.rel='noopener';
if(a.mime.indexOf('image/')===0){var i=el('img','im');i.src=url;i.alt=a.name;i.loading='lazy';l.appendChild(i)}else{l.textContent='📄 '+a.name+(a.size?' · '+kb(a.size):'');if(url.indexOf('blob:')===0)l.download=a.name}
d.insertBefore(l,d.querySelector('.x,.tk'))}
function add(m){if(document.getElementById('m'+m.id))return;
if(m.sys){var y=el('div','sy',m.text+' · '+m.t);y.id='m'+m.id;y.setAttribute('data-id',m.id);box.appendChild(y);last=Math.max(last,m.id);return}
var d=el('div','m'+(m.me?' me':''));d.id='m'+m.id;d.setAttribute('data-id',m.id);
d.appendChild(el('div','w',m.who+(m.role?' · '+m.role:'')));var fw0=el('div','q');fw0.style.display='none';d.appendChild(fw0);if(m.fwd){fw0.textContent=T.fwd+m.fwd;fw0.style.display=''}if(m.q)d.appendChild(el('div','q',m.q));
var x=el('div','x',m.text||'');d.appendChild(x);if(!m.text&&!m.e2e)x.style.display='none';
if(!m.e2e)(m.att||[]).forEach(function(a){showFile(d,a,'/m/chat/f/'+a.f)});
var tk=el('div','tk',m.task||'');tk.id='tk'+m.id;if(!m.task)tk.style.display='none';d.appendChild(tk);
if(m.e2e){x.textContent='🔒 …';E2E.open(m.e2e).then(function(r){x.textContent=r.o.t||'';if(!r.o.t)x.style.display='none';m.text=r.o.t||'';
if(r.o.f){fw0.textContent=T.fwd+r.o.f;fw0.style.display=''}
var a=(m.att||[])[0];if(a&&m.e2e.fi)return fetch('/m/chat/f/'+a.f,KH).then(function(q){return q.arrayBuffer()}).then(function(b){return E2E.openFile(m.e2e,r.K,b)}).then(function(pb){
var mm=magic(pb);if(!mm){x.textContent+=T.hidden;return}showFile(d,{name:r.o.n||T.file,mime:mm,size:pb.byteLength},URL.createObjectURL(new Blob([pb],{type:mm})))})})
.catch(function(){x.textContent=T.cant_open;x.style.opacity='.7'})}
var ur=el('div','ur');ur.id='ur'+m.id;d.appendChild(ur);var rx=el('div','rx');rx.id='rx'+m.id;d.appendChild(rx);var rk=el('div','rk');RS.forEach(function(e){var b=el('button','',e);b.onclick=function(){rk.style.display='none';react(m.id,e)};rk.appendChild(b)});d.appendChild(rk);
var f=el('div','f');f.appendChild(el('span','',m.t));var rb=el('button','','🙂');rb.title=T.react;rb.style.textDecoration='none';rb.onclick=function(){rk.style.display=rk.style.display==='flex'?'none':'flex'};f.appendChild(rb);
var r=el('button','',T.reply);r.onclick=function(){rep=m.id;document.getElementById('rpt').textContent=T.reply_to+m.who+': '+(m.text||T.file).slice(0,60);document.getElementById('rp').style.display='block';tx.focus()};f.appendChild(r);
if(!m.e2e){var fw=el('button','',T.forward);fw.onclick=function(){fwd(m)};f.appendChild(fw);var dk=el('button','',T.as_task);dk.onclick=function(){task(m)};f.appendChild(dk)}
if(m.del){var xb=el('button','',T.delete);xb.onclick=function(){if(!confirm(T.del_q+((m.att||[]).length?T.del_q_file:'')))return;post('/m/chat/del',{mid:m.id}).then(function(r){if(r.ok){d.remove();msg(T.del_ok)}else msg(r.err)})};f.appendChild(xb)}
d.appendChild(f);box.appendChild(d);last=Math.max(last,m.id)}
var MY={},RXC={};
function urAll(ur){Object.keys(ur).forEach(function(id){var b=document.getElementById('ur'+id),v=ur[id];if(!b)return;var sig=JSON.stringify(v);if(b.getAttribute('data-s')===sig)return;b.setAttribute('data-s',sig);
b.textContent=T.urg+v.to+' · '+v.st;b.style.display='block';b.parentNode.classList.add('urg');
if(v.me){var k=el('button','',T.urg_btn);k.onclick=function(){k.disabled=true;post('/m/chat/seen',{mid:+id}).then(function(r){if(r.ok)load(false);else{k.disabled=false;msg(r.err)}}).catch(function(){k.disabled=false;msg(T.offline)})};b.appendChild(k)}})}
var urg=null;function arm(p){urg=p;var bar=document.getElementById('bar');if(p){bar.classList.add('ug');document.getElementById('ugl').textContent=T.urg+p[1]+T.urg_arm;tx.focus()}else bar.classList.remove('ug')}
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
if(r.rx)rxAll(r.rx);if(r.ur)urAll(r.ur);if(r.st)Object.keys(r.st).forEach(function(k){var t=document.getElementById('tk'+k);if(t){t.textContent=r.st[k];t.style.display='block'}});
if((first||nb)&&r.m.length)setTimeout(function(){window.scrollTo(0,document.body.scrollHeight)},80)}).catch(function(){})}
document.getElementById('rpx').onclick=function(){rep=null;document.getElementById('rp').style.display='none'};
function sent(r){var b=document.getElementById('sd');b.disabled=false;if(r.ok){tx.value='';rep=null;document.getElementById('rp').style.display='none';
if(urg&&r.id){var w=urg;arm(null);post('/m/chat/urgent',{mid:r.id,who:w[0]}).then(function(q){if(q.ok)msg(T.urg_ok);else msg(q.err);load(true)}).catch(function(){msg(T.urg_fail);load(true)})}else load(true)}else msg(r.err)}
function send(){var t=tx.value.trim();if(!t)return;var b=document.getElementById('sd');b.disabled=true;
(DM?sealSend(C,{t:t},null,rep):post('/m/chat/send',{id:C,text:t,reply:rep})).then(sent).catch(function(e){b.disabled=false;msg((e&&e.message)||T.offline)})}
document.getElementById('sd').onclick=send;tx.addEventListener('keydown',function(e){if(e.key==='Enter'&&(e.metaKey||e.ctrlKey))send()});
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
if(DM)return b.arrayBuffer().then(function(buf){var mm=magic(buf);if(!mm)throw new Error(T.bad_type);return sealSend(C,{t:cap,n:name,m:mm},buf)}).then(function(r){if(r.ok){tx.value='';msg(T.sent_enc);load(true)}else msg(r.err)});
return fetch('/m/chat/up?id='+C,{method:'POST',headers:{'Content-Type':b.type||'application/octet-stream','X-Floktron-Key':U,'X-Name':encodeURIComponent(name),'X-Caption':encodeURIComponent(cap)},body:b})
.then(function(r){return r.json()}).then(function(r){if(r.ok){tx.value='';msg(T.sent);load(true)}else msg(r.err)})}).catch(function(e){msg((e&&e.message)||T.offline)})};
var cl=document.getElementById('clr');if(cl)cl.onclick=function(){if(!confirm(T.clear_q))return;post('/m/chat/clear',{id:C}).then(function(r){if(r.ok)location.reload();else msg(r.err)})};
var cf=document.getElementById('cfg');if(cf)cf.onclick=function(){function tt(n){return {label:T.del_in.replace('{n}',n),go:function(){post('/m/chat/ttl',{id:C,days:n}).then(function(r){if(r.ok){document.getElementById('ttl').textContent=n;load(false)}else msg(r.err)})}}}
modal(T.dm_title,[tt(1),tt(7),tt(30),{label:T.clear_both,go:function(){if(confirm(T.clear_both_q))post('/m/chat/clear',{id:C}).then(function(r){if(r.ok)location.reload();else msg(r.err)})}}])};
load(true);setInterval(function(){if(!document.hidden)load(false)},4000);"""


def _page(cfg, shell, inner, nonce, js):
    return shell(cfg, tx(cfg)["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}</style>")


def page_list(cfg, u, shell):
    t, s, pid = tx(cfg), scfg(cfg), u["id"]
    nonce = secrets.token_urlsafe(12)
    P = people(cfg)
    rows = "".join(f'<a class="card cv" href="/m/chat/c?id={escape(x["id"], True)}">' + (f'<span class="u">{x["unread"]}</span>' if x["unread"] else "")
                   + f'<b>{escape(x["title"])}</b><div class="l">{escape(x["last"]) or t["empty"]}</div></a>' for x in list_for(cfg, pid))
    ppl = "".join(f'<button data-to="{escape(i, True)}">{escape(n)} · <span class="muted">{escape(r)}{" · " + escape(tm) if tm else ""}</span></button>'
                  for i, n, r, tm in contacts(cfg, pid))
    tdm = team_dms(cfg, pid)
    inner = (f'<div class="top"><a href="/m">{t["back_tasks"]}</a><span class="muted">· {escape(first_name(u, pid))} · {t["roles"][P[pid]["role"]]}</span></div>'
             f'<h2>{t["card"]}</h2>' + _banner(cfg, pid) + (rows or f'<div class="card muted">{t["none"]}</div>')
             + (f'<h2>{t["write_dm"]}</h2><div class="card pp">{ppl}</div>' if ppl else "")
             + ((f'<h2>{t["team_dms"]}</h2><div class="card">' + "".join(
                 f'<div class="l2">{escape(x["a"])} ↔ {escape(x["b"])} <span class="muted">· {t["last"]} {escape(x["last"])} · {t["n7"]}: {x["n7"]}</span></div>' for x in tdm)
                 + f'<div class="muted" style="margin-top:6px">{t["team_dms_note"]}</div></div>') if tdm else "")
             + f'<div class="muted" style="margin-top:10px">{t["foot"].format(k=s["keep_days"], d=s["dm_days"])}</div>')
    js = (JS_COMMON % (_js(u["key"]), _js(t["js"]))) + f"var UID={_js(pid)};" + E2E_JS + LIST_JS
    return _page(cfg, shell, inner, nonce, js), nonce


def page_conv(cfg, u, cv, shell):
    t, s, pid = tx(cfg), scfg(cfg), u["id"]
    nonce = secrets.token_urlsafe(12)
    dm = cv["kind"] == "dm"
    title = title_for(cfg, cv, pid)
    ug = urgent_to(cfg, pid, cv)
    if dm:
        head = (f'<div class="muted" style="margin-bottom:10px">{t["you"]} <b>{escape(first_name(u, pid))}</b>. <span class="e2">{t["e2e_head"]}</span> {t["del_after"]} <b id="ttl">{dm_ttl(cfg, cv)}</b> {t["days"]} · '
                f'<button id="cfg" class="lb">{t["tune"]}</button></div>')
    else:
        who = ", ".join(_name(cfg, i) for i in members(cfg, cv)[:12])
        head = (f'<div class="muted" style="margin-bottom:10px">{t["you"]} <b>{escape(first_name(u, pid))}</b> · {t["roles"][people(cfg)[pid]["role"]]}. {t["seen_by"]} {escape(who)}'
                + (f' · <button id="clr" class="lb">{t["clear"]}</button>' if is_boss(people(cfg).get(pid)) else "") + "</div>")
    inner = (f'<div class="top"><a href="/m/chat">{t["back_chat"]}</a><b>{escape(title)}</b></div>' + head
             + '<div id="ms"></div><div id="bar"><div id="ugl"></div><div id="rp"><span id="rpt"></span> <button id="rpx">✕</button></div><div id="ep"></div>'
             f'<div class="r"><button id="at" title="{escape(t["attach"], True)}">📎</button><input type="file" id="fi" accept="image/*,application/pdf" hidden>'
             f'<button id="em" title="{escape(t["emoji"], True)}">🙂</button>'
             + (f'<button id="ug" title="{escape(t["urgent"], True)}">🔴</button>' if ug else "") +
             f'<textarea id="tx" rows="1" maxlength="{s["max_len"]}" placeholder="{escape(t["ph"], True)}"></textarea><button id="sd">➤</button></div></div>'
             f'<div id="md"><div class="mb"><div id="mdt" class="mh"></div><div id="mdb"></div><button id="mdx" class="mx">{t["cancel"]}</button></div></div>')
    js = ((JS_COMMON % (_js(u["key"]), _js(t["js"])))
          + f"var UID={_js(pid)},C={_js(cv['id'])},DM={'true' if dm else 'false'},TITLE={_js(title)},MAXB={int(s['max_mb'] * 1048576)},RS={_js(REACTS)},EM={_js(EMOJI)},UG={_js(ug)};" + E2E_JS + CONV_JS)
    return _page(cfg, shell, inner, nonce, js), nonce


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
        if method == "GET" and path in ("/m/chat", "/m/chat/c"):
            return h._send(200, lock_page(cfg, shell))
        return h._send(403, "locked", "text/plain")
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
        if path.startswith("/m/chat/f/"):                         # a file — only for a person who sees its conversation
            r = file_get(cfg, pid, path.rsplit("/", 1)[-1])
            if not r:
                return h._send(404, "not found", "text/plain")
            fp, mime, name = r
            with open(fp, "rb") as f:
                data = f.read()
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
            return h._send(403 if path in ("/m/chat/keys", "/m/chat/targets", "/m/chat/poll") else 404, "forbidden", "text/plain")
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
                finally:
                    con.close()
            return J(200, {"ok": True, "m": m, "alive": alive_ids(cfg, pid, cid, (q.get("have") or "").split(".")) + [x["id"] for x in m], "st": st, "rx": reactions(cfg, pid, cid), "ur": urgent_state(cfg, pid, cid)})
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
    if path == "/m/chat/del":
        err = delete(cfg, pid, num(d.get("mid"))) if num(d.get("mid")) else t["no_msg"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/urgent":
        who = str(d.get("who") or "")
        err = urgent(cfg, pid, num(d.get("mid")), who) if (num(d.get("mid")) and PID_RX.match(who)) else t["no_msg"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/seen":
        err = urgent_seen(cfg, pid, num(d.get("mid"))) if num(d.get("mid")) else t["urg_none"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/react":
        err = react(cfg, pid, num(d.get("mid")), str(d.get("e") or ""), env=d.get("e2e")) if num(d.get("mid")) else t["no_msg"]
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/clear":
        err = clear(cfg, pid, str(d.get("id") or ""))
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path == "/m/chat/key":
        err = register_key(cfg, pid, str(d.get("dev") or ""), d.get("pub"), d.get("label"))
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
