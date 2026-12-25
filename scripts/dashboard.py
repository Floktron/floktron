# -*- coding: utf-8 -*-
"""FLOKTRON · dashboard.py — one page that shows the whole system at a glance: data/dashboard.html

Open it by double-click (computer) or from your cloud folder app (phone). It works offline: no internet,
no outside fonts or scripts, nothing is sent anywhere. The page re-reads itself every 15 minutes;
scripts/run.py rebuilds it after every run (collect, morning, news, …).

What it shows: health of the system (ring N/M + chips), "needs your attention", rays — who confirmed the morning
message, open tasks, people's answers for 14 days, voice reports, posts of the day, radar signals, consultations
with deadlines, supply chain signals, Telegram leads, and a player for the latest audio summary.

    python3 scripts/dashboard.py [--config config/config.yaml] [--out data/dashboard.html] [--json]
Language: company.language in config (en | ru | lv; others fall back to English).
Colours: colors.main / colors.ok in config; the accent of FLOKTRON itself is violet.
"""
import argparse
import datetime
import glob
import hashlib
import html
import json
import os
import re
import sys

import cameras
import meeting_links
import worktime
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)
import notes  # noqa: E402  (0.62: the «Notes» block — only a frame here, texts come from the desk)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
DONE = {"Done", "Cancelled", "Moved", "Closed"}
OKANS = {"Accepted", "Report", "Done"}
BADANS = {"Question", "Cannot", "No answer"}
LEAD_ROLES = ("boss", "head", "lead")      # 0.99.36: «Cannot» / «Question» from them is shown in red and first
RD = {   # 0.99.36: «Needs your attention» leads to its place; a ray opens what its last answer means
    "en": dict(go="open where it is", who="answered", letter="letter", why="explanation", nowhy="No explanation — only the button was pressed.",
               esc="escalation", team="team", nosite="no sites of this team", noone="Team and sites: the sender is not in the team (an address that is not in «Team»).",
               notasks="The tasks of this letter are not in the Tasks sheet.", nolet="No letters to this ray yet.", due="due", close="close", ago="last letter {n} days ago",
               roles=dict(boss="manager", head="head", lead="team lead", worker="worker", raylead="ray lead", resp="responsible")),
    "ru": dict(go="открыть, где это", who="ответил", letter="письмо", why="пояснение", nowhy="Пояснения нет — человек только нажал кнопку.",
               esc="эскалация", team="группа", nosite="у группы нет объектов", noone="Группа и объекты: отправитель не найден в «Команде» (адрес, которого там нет).",
               notasks="Задачи этого письма в листе «Tasks» не найдены.", nolet="Писем этому лучу пока не было.", ago="последнее письмо {n} дн. назад", due="срок", close="закрыть",
               roles=dict(boss="управляющий", head="руководитель", lead="бригадир", worker="рабочий", raylead="руководитель луча", resp="ответственный")),
    "lv": dict(go="atvērt, kur tas ir", who="atbildēja", letter="vēstule", why="paskaidrojums", nowhy="Paskaidrojuma nav — tikai nospiesta poga.",
               esc="eskalācija", team="grupa", nosite="grupai nav objektu", noone="Grupa un objekti: sūtītājs nav «Komandā» (adrese, kuras tur nav).",
               notasks="Šīs vēstules uzdevumi lapā «Tasks» nav atrasti.", nolet="Šim virzienam vēl nav vēstuļu.", ago="pēdējā vēstule pirms {n} dienām", due="termiņš", close="aizvērt",
               roles=dict(boss="vadītājs", head="vadītājs", lead="brigadieris", worker="strādnieks", raylead="virziena vadītājs", resp="atbildīgais")),
}

T = {
    "en": dict(b_unread="waiting to be read — ask your AI assistant: «read the invoices from mail» (prompts/50_invoices.md)", b_unread_n="waiting to be read", b_hold="new supplier — was this invoice expected? ✅ expected · ⛔ not ordered", b_hold_att="New supplier — invoice expected?", bills="Invoices → accounting", b_docs="documents", b_sum="EUR in invoices", b_paid="payment found in statement", b_topay="EUR to pay / check", none_bills="All invoices paid and checked", no_bills="No invoices yet — scripts/invoices.py adds them", title="control panel", u_new="FLOKTRON {new} is out — you have {cur}", u_what="what is new", u_sec="Security update ({lvl}) in {fix}. Your version {cur} is affected: {text}", u_how="To update, tell your AI assistant: «update FLOKTRON».", u_lvl_important="important", u_lvl_critical="critical", u_done="Updated to FLOKTRON {cur}", u_name="Update check", u_stale="has not worked for {d} days", u_off="switched off", u_fix="see the releases: github.com/floktron/floktron/releases", upd="updated", all_ok="Everything works", notes="Works, with notes",
               check="Something to check", sub="{ok} of {n} systems fine · {a} item(s) need you", calm="Nothing needs your attention",
               att="Needs your attention", next="Coming up", rays="Rays — who confirmed today's tasks", tasks="Open tasks",
               answers="People's answers, 14 days", ok_l="confirmed / report", bad_l="question / no answer",
               voice="Voice reports", posts="Posts today", radar="Radar: news and signals", chain="Supply chain",
               sys="Systems", how=("🔧 How to fix", "What happened", "What to do", "The line goes away by itself when the next check passes.", "The error, to copy and send to the one who helps you:"), sysg=dict(mail="Mail and tasks", news="News and channels", web="Your sites", self="The program itself"), audio="Audio summary", audio_none="appears after the first morning summary",
               k_open="open tasks", k_done="accepted / done", k_sig="signals in 7 days", k_leads="Telegram leads",
               none_att="✅ All quiet — get on with the work.", none_next="No deadlines ahead", none_tasks="No open tasks",
               none_voice="None yet. A team member sends a voice message to your bot — the text appears here.",
               none_posts="No posts planned today", none_sig="No new signals", none_chain="No notable changes", z_more="details", z_less="hide", z_open="open the news", z_search="more news on this, 7 days", z_src="Sources", z_before="Before ({id}, 14 days)", z_none="No signals on this in the 14 days before.", z_all="All measures ({n})", z_obj="Object", z_val="Value", z_dd="Δ day", z_d5="Δ 5 days", z_note="Prices are a reference (public market data), not a purchase price.",
               test="test", foot="the page refreshes itself · your data stays on your computer", days="in {d} d.",
               today="today", tomorrow="tomorrow", late="overdue", due="due", waiting="waiting", nolet="no message yet",
               hidden="+ test tasks hidden: {n}", jobs=("Replies", "Morning message", "News slice", "Supply chain", "Content plan", "Backup"), fixbackup="backup password set? see docs/MOVE.md", open="open", fixlog="see data/run.log", fixbot="is the bot running?", fixchan="a channel did not answer — closed or renamed? see the channel list", s_ack="✅ noted — waiting for the next check", fixmail="is the mail server reachable? see data/run.log", tasks_act="Tasks", inbox="Mail waits for you", i_need="wait for you", i_star="starred, no answer", i_week="messages in 7 days", i_all="in the register", none_inbox="Everything answered 👍", no_inbox="No mail register yet — scripts/mail_watch.py keeps it (docs/MAIL_WATCH.md)", i_rem="reminded", i_att="Mail waits", prosp="New customers: why now", none_prosp="No new prospects", no_prosp="Not switched on: scripts/prospects.py (docs/PROSPECTS.md)", p_new="new", p_top="priority 1"),
    "ru": dict(b_unread="ждёт чтения — попросите ИИ-помощника: «прочитай счета из почты» (prompts/50_invoices.md)", b_unread_n="ждут чтения", b_hold="новый поставщик — ждали этот счёт? ✅ ждали · ⛔ не заказывали", b_hold_att="Новый поставщик — счёт ждали?", bills="Счета → бухгалтерия", b_docs="документов", b_sum="EUR по счетам", b_paid="оплата найдена в выписке", b_topay="EUR к оплате / проверить", none_bills="Все счета оплачены и сверены", no_bills="Счетов пока нет — их добавляет scripts/invoices.py", title="пульт управления", u_new="Вышла FLOKTRON {new} — у вас {cur}", u_what="что нового", u_sec="Обновление безопасности ({lvl}) в версии {fix}. Ваша версия {cur} затронута: {text}", u_how="Чтобы обновить, скажите ИИ-помощнику: «обнови FLOKTRON».", u_lvl_important="важное", u_lvl_critical="критическое", u_done="Обновлено до FLOKTRON {cur}", u_name="Проверка обновлений", u_stale="не работает {d} дн.", u_off="выключена", u_fix="смотрите релизы: github.com/floktron/floktron/releases", upd="обновлено", all_ok="Всё работает", notes="Работает, есть заметки",
               check="Есть что проверить", sub="{ok} из {n} систем в порядке · {a} пункт(ов) требуют внимания",
               calm="Ничего не требует вашего внимания", att="Требует внимания", next="Ближайшее",
               rays="Лучи — кто подтвердил задачи", tasks="Открытые задачи", answers="Ответы людей за 14 дней",
               ok_l="подтвердили / отчёт", bad_l="вопрос / нет ответа", voice="Голосовые отчёты", posts="Соцсети сегодня",
               radar="Радар: новости и сигналы", chain="Цепочка поставок", sys="Системы", how=("🔧 Как решить", "Что случилось", "Что сделать", "Строка уйдёт сама, когда следующая проверка пройдёт.", "Текст ошибки, чтобы скопировать и отправить тому, кто помогает:"), sysg=dict(mail="Почта и задачи", news="Новости и каналы", web="Свои сайты", self="Сама программа"), audio="Аудио-сводка",
               audio_none="появится после первой утренней сводки", k_open="задач в работе", k_done="принято / готово",
               k_sig="сигналов за 7 дн.", k_leads="лидов из Telegram", none_att="✅ Всё спокойно — можно заниматься делом.",
               none_next="Сроков впереди нет", none_tasks="Открытых задач нет",
               none_voice="Пока нет. Сотрудник отправляет голосовое боту — здесь появится текст.",
               none_posts="Сегодня по плану постов нет", none_sig="Новых сигналов нет", none_chain="Без заметных изменений", z_more="подробнее", z_less="свернуть", z_open="открыть новость", z_search="ещё новости по теме за 7 дн.", z_src="Источники", z_before="Раньше ({id}, 14 дн.)", z_none="За 14 дней до этого сигналов по объекту не было.", z_all="Все показатели ({n})", z_obj="Объект", z_val="Значение", z_dd="Δ день", z_d5="Δ 5 дн.", z_note="Цены — ориентир (публичные биржевые данные), не цена закупки.",
               test="тест", foot="страница обновляется сама · данные только на вашем компьютере", days="через {d} дн.",
               today="сегодня", tomorrow="завтра", late="просрочено", due="срок", waiting="ждём ответ", nolet="писем нет",
               hidden="+ тестовых задач скрыто: {n}", jobs=("Сбор ответов", "Утренние письма", "Срез новостей", "Цепочка поставок", "Контент-план", "Резервная копия"), fixbackup="пароль бэкапа задан? см. docs/MOVE.md", open="открыто", fixlog="см. data/run.log", fixbot="бот запущен?", fixchan="канал не ответил — закрыт или переименован? проверьте список каналов", s_ack="✅ отмечено — ждём следующей проверки", fixmail="почтовый сервер доступен? см. data/run.log", tasks_act="Задачи", inbox="Почта ждёт ответа", i_need="ждут вас", i_star="со ⭐ без ответа", i_week="писем за 7 дней", i_all="всего в реестре", none_inbox="Всё отвечено 👍", no_inbox="Реестра почты пока нет — его ведёт scripts/mail_watch.py (docs/MAIL_WATCH.md)", i_rem="напомнено", i_att="Письмо ждёт", prosp="Новые клиенты: почему сейчас", none_prosp="Новых кандидатов нет", no_prosp="Не включено: scripts/prospects.py (docs/PROSPECTS.md)", p_new="новых", p_top="приоритет 1"),
    "lv": dict(b_unread="gaida nolasīšanu — palūdziet AI palīgam: «nolasi rēķinus no pasta» (prompts/50_invoices.md)", b_unread_n="gaida nolasīšanu", b_hold="jauns piegādātājs — vai šo rēķinu gaidījāt? ✅ gaidījām · ⛔ nepasūtījām", b_hold_att="Jauns piegādātājs — rēķinu gaidījāt?", bills="Rēķini → grāmatvedība", b_docs="dokumenti", b_sum="EUR rēķinos", b_paid="maksājums atrasts izrakstā", b_topay="EUR jāmaksā / jāpārbauda", none_bills="Visi rēķini apmaksāti un pārbaudīti", no_bills="Rēķinu vēl nav — tos pievieno scripts/invoices.py", title="vadības panelis", u_new="Iznākusi FLOKTRON {new} — jums ir {cur}", u_what="kas jauns", u_sec="Drošības atjauninājums ({lvl}) versijā {fix}. Jūsu versija {cur} ir skarta: {text}", u_how="Lai atjauninātu, sakiet MI palīgam: «atjaunini FLOKTRON».", u_lvl_important="svarīgs", u_lvl_critical="kritisks", u_done="Atjaunināts uz FLOKTRON {cur}", u_name="Atjauninājumu pārbaude", u_stale="nestrādā {d} dienas", u_off="izslēgta", u_fix="skatiet laidienus: github.com/floktron/floktron/releases", upd="atjaunots", all_ok="Viss strādā", notes="Strādā, ir piezīmes",
               check="Ir ko pārbaudīt", sub="{ok} no {n} sistēmām kārtībā · {a} punkti prasa uzmanību",
               calm="Nekas neprasa jūsu uzmanību", att="Prasa uzmanību", next="Tuvākais", rays="Virzieni — kas apstiprināja",
               tasks="Atvērtie uzdevumi", answers="Atbildes 14 dienās", ok_l="apstiprināja / atskaite", bad_l="jautājums / nav atbildes",
               voice="Balss atskaites", posts="Ieraksti šodien", radar="Radars: ziņas un signāli", chain="Piegādes ķēde",
               sys="Sistēmas", how=("🔧 Kā atrisināt", "Kas notika", "Ko darīt", "Rinda pazudīs pati, kad nākamā pārbaude būs veiksmīga.", "Kļūdas teksts, ko nokopēt un nosūtīt palīgam:"), sysg=dict(mail="Pasts un uzdevumi", news="Ziņas un kanāli", web="Savas vietnes", self="Pati programma"), audio="Audio kopsavilkums", audio_none="parādīsies pēc pirmā rīta kopsavilkuma",
               k_open="atvērti uzdevumi", k_done="pieņemti / gatavi", k_sig="signāli 7 dienās", k_leads="Telegram pieteikumi",
               none_att="✅ Viss mierīgi.", none_next="Termiņu nav", none_tasks="Atvērtu uzdevumu nav",
               none_voice="Vēl nav. Darbinieks sūta balss ziņu botam — šeit parādīsies teksts.", none_posts="Šodien ierakstu nav",
               none_sig="Jaunu signālu nav", none_chain="Būtisku izmaiņu nav", z_more="sīkāk", z_less="paslēpt", z_open="atvērt ziņu", z_search="vairāk ziņu par šo, 7 dienas", z_src="Avoti", z_before="Iepriekš ({id}, 14 dienas)", z_none="14 dienās pirms tam signālu par šo nebija.", z_all="Visi rādītāji ({n})", z_obj="Objekts", z_val="Vērtība", z_dd="Δ diena", z_d5="Δ 5 dienas", z_note="Cenas — orientieris (publiski biržas dati), nevis iepirkuma cena.", test="tests",
               foot="lapa atjaunojas pati · dati paliek jūsu datorā", days="pēc {d} d.", today="šodien", tomorrow="rīt",
               late="nokavēts", due="termiņš", waiting="gaidām", nolet="vēstuļu nav", hidden="+ testa uzdevumi paslēpti: {n}", jobs=("Atbilžu vākšana", "Rīta vēstules", "Ziņu apskats", "Piegādes ķēde", "Satura plāns", "Rezerves kopija"), fixbackup="vai rezerves kopijas parole iestatīta? skat. docs/MOVE.md", open="atvērti", fixlog="skat. data/run.log", fixbot="vai bots strādā?", fixchan="kanāls neatbildēja — slēgts vai pārdēvēts? pārbaudiet kanālu sarakstu", s_ack="✅ atzīmēts — gaidām nākamo pārbaudi", fixmail="vai pasta serveris pieejams? skat. data/run.log", tasks_act="Uzdevumi", inbox="Pasts gaida atbildi", i_need="gaida jūs", i_star="ar ⭐ bez atbildes", i_week="vēstules 7 dienās", i_all="reģistrā kopā", none_inbox="Uz visu atbildēts 👍", no_inbox="Pasta reģistra vēl nav — to ved scripts/mail_watch.py (docs/MAIL_WATCH.md)", i_rem="atgādināts", i_att="Vēstule gaida", prosp="Jauni klienti: kāpēc tieši tagad", none_prosp="Jaunu kandidātu nav", no_prosp="Nav ieslēgts: scripts/prospects.py (docs/PROSPECTS.md)", p_new="jauni", p_top="1. prioritāte"),
}


STATUS = {  # how stored English statuses are shown
    "ru": {"Accepted": "Принято", "Question": "Вопрос", "Cannot": "Не могу", "No answer": "Нет ответа", "Report": "Отчёт",
           "Done": "Готово", "Sent": "Отправлено", "New": "Новая", "Moved": "Перенесено", "Not done": "Не сделано",
           "confirm": "подтвердить", "reply": "ответить", "reply?": "ответить?", "decide: attend?": "решить: участвовать?",
           "check deadline": "проверить срок", "read": "прочитать", "starred, waiting": "⭐ отложено"},
    "lv": {"Accepted": "Pieņemts", "Question": "Jautājums", "Cannot": "Nevaru", "No answer": "Nav atbildes", "Report": "Atskaite",
           "Done": "Gatavs", "Sent": "Nosūtīts", "New": "Jauns", "Moved": "Pārcelts", "Not done": "Nav izdarīts",
           "confirm": "apstiprināt", "reply": "atbildēt", "reply?": "atbildēt?", "decide: attend?": "izlemt: piedalīties?",
           "check deadline": "pārbaudīt termiņu", "read": "izlasīt", "starred, waiting": "⭐ atlikts"},
}


def tr(lang, word):
    return STATUS.get(lang, {}).get(str(word), str(word))


def d_of(v):
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v or ""))
    if m:
        return datetime.date(*map(int, m.groups()))
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", str(v or ""))
    return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def sheet(path, name):
    """Rows of a sheet as dicts by header (header = first row with ≥3 filled cells)."""
    if not path or not os.path.exists(path):
        return []
    import openpyxl
    import safe_xlsx  # noqa: F401 — project rule for every script that touches .xlsx (this one only reads)
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 — a locked or broken file must not stop the page
        return []
    if name not in wb.sheetnames:
        return []
    rows = list(wb[name].iter_rows(values_only=True))
    for i, r in enumerate(rows[:8]):
        if sum(1 for c in r if c not in (None, "")) >= 3:
            hdr = [str(c or "").strip() for c in r]
            return [dict(zip(hdr, x)) for x in rows[i + 1:] if any(c not in (None, "") for c in x)]
    return []


def g(row, *names):
    for n in names:
        if row.get(n) not in (None, ""):
            return row[n]
    return ""


DESK_KINDS = ("task", "mail", "inv", "row")   # 0.56: what the desk (scripts/desk.py) and the buttons hide at once; 0.58: inv — invoices on hold


def pressed(cfg, data):
    """0.56: the last press per (kind, key) from the presses journal (Telegram, the person page, the desk).
    «u» undoes. A task or a letter pressed ✅ / ⛔ leaves the dashboard right away — the sheet follows on the next run."""
    name = (cfg.get("telegram") or {}).get("actions_file") or "task_actions.jsonl"
    last, son = {}, {}
    try:
        with open(os.path.join(data, name), encoding="utf-8") as f:
            for line in f:
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if isinstance(a, dict) and a.get("kind") in DESK_KINDS and a.get("ans") in ("y", "n", "u"):
                    last[(a["kind"], str(a.get("key")))] = a["ans"]
                elif isinstance(a, dict) and a.get("kind") == "son" and a.get("ans") in ("y", "u") and "." in str(a.get("key")):
                    son[tuple(str(a["key"]).split(".", 1))] = str(a.get("until") or "") if a["ans"] == "y" else ""
    except OSError:
        pass
    td = datetime.date.today().isoformat()      # 0.99.70: «💤 later» counts here too while its date is still ahead
    return {k for k, v in last.items() if v in ("y", "n")} | {k for k, v in son.items() if k[0] in DESK_KINDS and v > td}


def sys_key(p):
    """0.99.70: the key of a system line that is not fine — its name, state and note. The time of day is left out of
    the note: a job that fails on every run keeps its mark until the next day and does not come back every half hour."""
    note = re.sub(r"\b\d\d:\d\d\b", "", str(p["note"]))
    return "sys-" + hashlib.sha256(f'sys|{p["name"]}|{p["st"]}|{note}'.encode("utf-8")).hexdigest()[:10]


def update_info(cfg, data, today, L, pulse, cur=None):
    """0.63: what the manager should know about FLOKTRON versions — worked out here from data/update_state.json
    (scripts/update_check.py, once a day); nothing is fetched by the dashboard.
    → {kind: critical|important|new|done, version, text} or None. The check itself goes to the 🩺 list."""
    import update_check as uc
    up = cfg.get("updates") or {}
    if up.get("check", True) is False:
        pulse.append(dict(name=L["u_name"], st="idle", note=L["u_off"], fix=""))
        return None
    try:
        with open(os.path.join(data, "update_state.json"), encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    cur = cur or uc.local_version() or st.get("current") or ""
    try:
        days = (today - datetime.date.fromisoformat(str(st.get("checked")))).days
    except ValueError:
        days = None
    if days is not None and days >= 7:
        pulse.append(dict(name=L["u_name"], st="warn", note=L["u_stale"].format(d=days), fix=L["u_fix"]))
    hidden = update_presses(cfg, data, today)
    sec = st.get("security") or None
    if sec and sec.get("level") in uc.LEVELS and uc.affected(sec, cur, sec.get("version")):
        if hidden.get(sec["version"]) == "today":
            return None
        return dict(kind=sec["level"], version=sec["version"], text=L["u_sec"].format(
            lvl=L["u_lvl_" + sec["level"]], fix=sec["version"], cur=cur, text=sec.get("text") or ""))
    latest, was = str(st.get("latest") or ""), str(st.get("current") or "")
    if uc.vtuple(cur) and uc.vtuple(was) and uc.vtuple(cur) > uc.vtuple(was):
        return dict(kind="done", version=cur, text=L["u_done"].format(cur=cur))
    if uc.vtuple(latest) and uc.vtuple(cur) and uc.vtuple(latest) > uc.vtuple(cur) and latest not in hidden:
        return dict(kind="new", version=latest, text=L["u_new"].format(new=latest, cur=cur))
    return None


def update_presses(cfg, data, today):
    """The desk's «✕» / «remind tomorrow» on the update line (kind «upd», key = the version) → {version: always|today}."""
    name = (cfg.get("telegram") or {}).get("actions_file") or "task_actions.jsonl"
    out = {}
    try:
        with open(os.path.join(data, name), encoding="utf-8") as f:
            for line in f:
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if isinstance(a, dict) and a.get("kind") == "upd" and a.get("ans") in ("n", "u"):
                    k = str(a.get("key"))
                    if a["ans"] == "u":
                        out.pop(k, None)
                    else:
                        out[k] = "today" if str(a.get("ts", ""))[:10] == today.isoformat() else "before"
    except OSError:
        pass
    return {k: ("today" if v == "today" else "always") for k, v in out.items()}


def mail_key(mid):
    import task_notice
    return task_notice.key_of(mid)


def human_url(u):
    """0.56: a link a person can open — Google News RSS → the news page, Yahoo chart API → the quote page."""
    u = str(u or "").strip()
    if not u.startswith(("http://", "https://")):
        return ""
    u = u.replace("news.google.com/rss/articles/", "news.google.com/articles/").replace("news.google.com/rss/search", "news.google.com/search")
    m = re.match(r"https://query\d\.finance\.yahoo\.com/v8/finance/chart/([^/?#]+)", u)
    return f"https://finance.yahoo.com/quote/{m.group(1)}" if m else ("" if "/finance/chart/" in u else u)


def news_search(obj, urls=()):
    """«More news on this, 7 days»: the query of the object's own news search if it has one, else its name."""
    from urllib.parse import quote, urlparse, parse_qs
    for u in urls:
        if "news.google.com" in str(u) and "search" in str(u):
            q = re.sub(r"\s*when:\w+", "", parse_qs(urlparse(str(u)).query).get("q", [""])[0]).strip()
            if q:
                return "https://news.google.com/search?q=" + quote(q + " when:7d")
    return "https://news.google.com/search?q=" + quote(f'"{obj}" when:7d')


def load_cfg(path):
    if not path or not os.path.exists(path):
        return {}
    import yaml
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ---------------------------------------------------------------- collect
def people_index(cfg):
    """0.99.36: the team by e-mail → name, role, team, and the sites of that team. Read only; nothing found → empty."""
    out = {"by_mail": {}, "sites": {}}
    try:
        import team_chat
        for pid, u in team_chat.people(cfg).items():
            if u.get("email"):
                out["by_mail"][str(u["email"]).strip().lower()] = dict(pid=pid, name=u.get("name") or pid, role=u.get("role"), team=u.get("team") or "")
    except Exception:       # the team chat is off or not set up — the card says so
        pass
    try:
        import sites
        if sites.enabled(cfg):
            for st_ in sites.sites(cfg):
                out["sites"].setdefault(str(st_["team"] or ""), []).append(str(st_["name"]))
    except Exception:
        pass
    return out


def why_of(c):
    """0.99.36: what the person wrote with the answer — without the quoted letter and the signature."""
    c = re.sub(r"\s+", " ", str(c or "")).strip()
    t = " ".join([re.split(r"Tasks in this letter|Задачи в этом письме|Uzdevumi šajā vēstulē", c)[0]] + re.findall(r"✍️[^:]{0,40}:(.*)", c))
    t = re.split(r"\s(Ar cieņu|С уважением|Best regards|Kind regards|Regards|Mit freundlichen)\b", t)[0]
    t = re.sub(r"^\s*(✅\s*)?(Accepted|Принимаю|Pieņemu)\.?", "", t).strip(" -—:·")
    return t if re.search(r"[^\W\d_]{2}", t) else ""


def ray_detail(r, letter, row, ltasks, ppl):
    """0.99.36: who answered the last letter of a ray and in what role, their explanation, the tasks of that letter
    (with the site, if the Tasks sheet has a «Site» column), the person's team and its sites."""
    d = dict(letter=letter or "", ans="", when="", who="", role="", lead=False, why="", tasks=[], team="", sites=[], stranger=False)
    mail = ""
    if row is not None:
        d["ans"], d["when"] = str(g(row, "Answer")), str(g(row, "Received"))[5:16]
        frm = str(g(row, "From")); m = re.search(r"<([^>]+)>", frm); mail = (m.group(1) if m else frm).strip().lower()
        d["who"] = re.sub(r"\s*<[^>]*>", "", frm).strip().strip('"')
        d["why"] = why_of(g(row, "Comment")) if d["ans"] in BADANS else ""
    resp = str(g(r, "E-mail / messenger")).strip().lower(); lead = str(g(r, "Team lead e-mail")).strip().lower()
    p = ppl["by_mail"].get(mail) if mail else None
    if mail and mail == lead and mail != resp:
        d["role"], d["lead"] = "raylead", True
    elif p:
        d["role"] = p["role"] if p["role"] in ("boss", "head", "lead", "worker") else "worker"
        d["lead"] = p["role"] in LEAD_ROLES
    elif mail and mail == resp:
        d["role"] = "resp"
    elif mail:
        d["role"], d["stranger"] = "resp", True
    if p:
        d["who"] = p["name"]
    d["who"] = d["who"] or str(g(r, "Responsible"))
    p = p or ppl["by_mail"].get(resp)
    if p and p["team"]:
        d["team"], d["sites"] = p["team"], ppl["sites"].get(p["team"], [])
    for t in ltasks:
        d["tasks"].append(dict(id=str(g(t, "Task ID")), text=re.sub(r"\s+", " ", str(g(t, "Task")))[:160], due=str(g(t, "Due"))[:10],
                               st=str(g(t, "Status")), site=str(g(t, "Site"))))
    return d


CARD_IDS = ("meetings", "cameras", "chat", "sites", "connections", "partners", "addons")   # cards that already have their own id


def card_id(key):
    return key if key in CARD_IDS else "b-" + key


def _card_ids(h):
    """0.99.36: every block gets an id (b-<key>) so a line of «Needs your attention» can lead to it; blocks with their own id keep it."""
    return re.sub(r'<div data-c="([a-z0-9_]+)" class="(card[^"]*)">', lambda m: f'<div data-c="{m.group(1)}" class="{m.group(2)}" id="{card_id(m.group(1))}">', h)


def route(a, rids):
    """0.99.36: where an item of «Needs your attention» leads — the block (data-c) and the lines in it."""
    first = str(a.get("text") or "").split(" ", 1)[0]
    cat = a.get("cat")
    if a.get("link"):
        return "meetings", ""
    if cat == "tasks":
        return ("rays", "ray-" + first) if first in rids else ("tasks", "")
    return {"systems": ("sys", ""), "bills": ("bills", ""), "mail": ("inbox", ""), "due": ("next", ""), "content": ("posts", ""),
            "chat": ("chat", ""), "connections": ("connections", ""), "sites": ("sites", ""), "worktime": ("work", ""), "week": ("week", ""),
            "cameras": ("cameras", "")}.get(cat, ("", ""))


def collect(cfg, data=DATA, now=None):
    now = now or datetime.datetime.now()
    today = now.date()
    lang = (cfg.get("company") or {}).get("language", "en")
    L = T.get(lang, T["en"])
    D = dict(lang=lang if lang in T else "en", org=(cfg.get("company") or {}).get("name", ""), updated=now.strftime("%d.%m.%Y %H:%M"),
             attention=[], pulse=[])
    base, radar, content = (os.path.join(data, f) for f in ("floktron_base.xlsx", "floktron_radar.xlsx", "floktron_content.xlsx"))

    # health: the run log of scripts/run.py
    runs = {}
    log = os.path.join(data, "run.log")
    if os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            job, when = None, None
            for line in f.read().splitlines()[-3000:]:
                m = re.match(r"=== (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) (\w+)", line)
                if m:
                    when, job = m.group(1), m.group(2)
                    continue
                m = re.match(r"--- exit (\d+)", line)
                if m and job:
                    runs[job] = (when, int(m.group(1)))

    def age_h(ts):
        return (now - datetime.datetime.strptime(ts, "%Y-%m-%d %H:%M")).total_seconds() / 3600

    def job(name, label, max_h, fix, grp="self"):       # 1.0.5: grp — the block of «🩺 Systems» the row stands in
        if name not in runs:
            return
        when, code = runs[name]
        st = "bad" if code else ("ok" if age_h(when) <= max_h else "warn")
        D["pulse"].append(dict(name=label, st=st, note=when[5:], fix=fix if st != "ok" else "", g=grp))

    J = L["jobs"]
    job("collect", J[0], 2, L["fixmail"], "mail")
    job("morning", J[1], 80, L["fixlog"], "mail")
    job("news", J[2], 30, L["fixlog"], "news")
    job("supply", J[3], 30, L["fixlog"], "news")
    job("content", J[4], 30, L["fixlog"], "news")
    job("backup", J[5], 24 * 8, L["fixbackup"])      # weekly archive of the whole setup (docs/MOVE.md)
    tg = sheet(os.path.join(data, "tg_signals.xlsx"), "Runs")
    if tg:
        r = tg[-1]
        # 0.99.70: the channels are watched at telegram.watch_times, not at midnight — a pass of yesterday evening is still
        # fresh in the morning (it used to turn yellow every night until the first pass of the day)
        try:
            fresh = age_h(str(g(r, "Run"))[:16]) <= 26
        except ValueError:
            fresh = False
        failed = g(r, "Failed")
        ok = fresh and not failed
        D["pulse"].append(dict(name="Telegram", st="ok" if ok else "warn", note=str(g(r, "Run"))[5:16],
                               fix="" if ok else L["fixchan"] if fresh and failed else L["fixbot"], g="news"))
    D["update"] = update_info(cfg, data, today, L, D["pulse"])
    try:        # 0.75: the daily check of the program itself (scripts/health.py) — read from data/health.json, nothing is checked here
        import health
        hrows, D["core"] = health.for_dashboard(cfg, data, today)
        D["pulse"].extend(hrows)
    except Exception:  # noqa: BLE001 — the dashboard is built even when this file is broken
        D["core"] = None
    try:        # your own website up? — read from data/site_check.json (scripts/site_check.py), nothing is checked here
        import site_check
        D["pulse"].extend(dict(x, g="web") for x in site_check.for_dashboard(cfg, data, now))
    except Exception:  # noqa: BLE001 — the dashboard is built even when this file is broken
        pass
    if D["update"] and D["update"]["kind"] in ("important", "critical"):
        D["attention"].insert(0, dict(cat="systems", lvl="bad" if D["update"]["kind"] == "critical" else "warn",
                                      text=D["update"]["text"], act=L["u_how"]))
    done = pressed(cfg, data)
    for p in D["pulse"]:
        if p["st"] not in ("ok", "idle"):       # idle: switched off by the person (0.63: the update check) — not a fault
            # 0.99.70: a yellow or red system line can be marked ✅ / ⛔ / 💤 like any other line. The key holds the state
            # and the note, so the mark covers this warning only: a new state is a new line. A marked line stays in the
            # list (grey) and leaves «Needs attention»; it turns green by itself when the check passes again.
            p["k"] = "row:" + sys_key(p)
            p["ack"] = ("row", sys_key(p)) in done
            if not p["ack"]:
                D["attention"].append(dict(cat="systems", lvl=p["st"], text=f"{p['name']}: {p['note']}", act=p["fix"], k=p["k"]))

    # rays and tasks
    rays, tasks, rec = sheet(base, "Rays"), sheet(base, "Tasks"), sheet(base, "Receipts")
    ans = {str(g(r, "Message ID")): (str(g(r, "Answer")), str(g(r, "Received"))) for r in rec if g(r, "Message ID")}
    rec_row = {str(g(r, "Message ID")): r for r in rec if g(r, "Message ID")}       # 0.99.36: the whole receipt for the ray card
    ppl = people_index(cfg)
    D["rays"] = []
    for r in rays:
        if str(g(r, "Active")).lower() not in ("yes", "да", "jā", "true", "1"):
            continue
        rid = str(g(r, "ID"))
        mine = [t for t in tasks if str(g(t, "Ray")) == rid]
        letters = sorted({str(g(t, "Letter")) for t in mine if g(t, "Letter")})
        last = letters[-1] if letters else ""
        a = ans.get(last)
        open_ = [t for t in mine if str(g(t, "Status")) not in DONE]
        over = [t for t in open_ if d_of(g(t, "Due")) and d_of(g(t, "Due")) < today]
        st = "idle" if not last else "ok" if a and a[0] in OKANS else "warn" if a and a[0] in BADANS else "wait"
        test = "test" in str(g(r, "Responsible", "Comment")).lower()
        D["rays"].append(dict(id=rid, name=str(g(r, "Ray")), who=str(g(r, "Responsible")), st=st, test=test,
                              answer=tr(lang, a[0]) if a else (L["waiting"] if last else L["nolet"]), when=(a[1][5:16] if a else ""),
                              open=len(open_), over=len(over)))
        m = re.match(r"(\d{4})(\d{2})(\d{2})", last)          # 0.99.85: an old letter with nothing open is shown faded, with its age
        try: age = (today - datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))).days if m else None
        except ValueError: age = None
        D["rays"][-1]["old"] = age if age is not None and age > 7 and not open_ and st != "warn" else None
        det = ray_detail(r, last, rec_row.get(last), [t for t in tasks if last and str(g(t, "Letter")) == last], ppl)   # 0.99.36
        D["rays"][-1]["det"] = det
        lead = det["lead"] and a and a[0] in ("Cannot", "Question")
        if over and not test:
            D["attention"].append(dict(cat="tasks", lvl="warn", text=f"{rid} {g(r, 'Ray')}: {L['late']} {len(over)}", act=L["tasks_act"]))
        if st == "warn" and not test:
            why = f" · {det['why'][:60]}" if det["why"] else ""
            if lead:      # 0.99.36: a lead who cannot — first and in red
                D["attention"].insert(0, dict(cat="tasks", lvl="bad", text=f"{rid} {g(r, 'Ray')}: «{tr(lang, a[0])}» — {RD[lang if lang in RD else 'en']['roles'][det['role']]} {det['who']}{why}", act=""))
            else:
                D["attention"].append(dict(cat="tasks", lvl="warn", text=f"{rid} {g(r, 'Responsible')}: «{tr(lang, a[0])}»{why}", act=""))
    acted = pressed(cfg, data)
    openall = [t for t in tasks if str(g(t, "Status")) not in DONE]
    D["kpi"] = dict(open=len(openall), done=sum(1 for t in tasks if str(g(t, "Status")) in ("Done", "Accepted")))
    real = [t for t in openall if not str(g(t, "Task")).upper().startswith("TEST") and ("task", str(g(t, "Task ID"))) not in acted]
    D["tasks"] = [dict(id=str(g(t, "Task ID")), ray=str(g(t, "Ray")), text=str(g(t, "Task"))[:110], st=tr(lang, g(t, "Status")),
                       due=(d_of(g(t, "Due")).strftime("%d.%m") if d_of(g(t, "Due")) else ""),
                       over=bool(d_of(g(t, "Due")) and d_of(g(t, "Due")) < today))
                  for t in sorted(real, key=lambda t: str(g(t, "Due") or "9"))[:8]]
    D["tasks_test"] = len(openall) - len(real)
    days = [today - datetime.timedelta(days=i) for i in range(13, -1, -1)]
    D["answers14"] = [dict(d=d.strftime("%d.%m"), ok=sum(1 for r in rec if d_of(g(r, "Received")) == d and str(g(r, "Answer")) in OKANS),
                           bad=sum(1 for r in rec if d_of(g(r, "Received")) == d and str(g(r, "Answer")) in BADANS)) for d in days]

    # invoices → accounting (sheet "Invoices", written by scripts/invoices.py)
    B = dict(n=0, test=0, sum=0.0, paid=0, fin=0, topay=0.0, items=[])
    for r in sheet(base, "Invoices"):
        if not g(r, "ID"):
            continue
        is_test = str(g(r, "Comment")).upper().startswith("TEST")
        B["n"] += 1
        B["test"] += is_test
        st, typ, tot = str(g(r, "Status") or ""), str(g(r, "Type") or ""), float(g(r, "Total") or 0)
        if "not an invoice" in typ:
            continue
        B["fin"] += 1
        B["sum"] += 0 if st.startswith("Closed") else tot
        B["paid"] += st.startswith(("Paid", "Closed"))
        B["topay"] += tot if st.startswith(("To pay", "Not found")) else 0
        if st.startswith("On hold"):          # 0.58: the supplier white list — the manager answers first
            if ("inv", str(g(r, "ID"))) in acted:
                continue
            B["items"].append(dict(lvl="warn", test=is_test, k=f'inv:{g(r, "ID")}', text=f'🆕 {g(r, "Supplier")} · {typ} {g(r, "Document no.")} · {tot:.2f} EUR', sub=L["b_hold"]))
            if not is_test:
                D["attention"].append(dict(cat="bills", lvl="warn", text=f'{L["b_hold_att"]} {g(r, "Supplier")} {g(r, "Document no.")} · {tot:.2f} EUR', act=""))
            continue
        if not st.startswith(("Paid", "Closed")) or "no final invoice" in st:
            lvl = "bad" if st.startswith("Not found") else "warn" if "no final invoice" in st else "wait"
            B["items"].append(dict(lvl=lvl, test=is_test, text=f'{g(r, "Supplier")} · {typ} {g(r, "Document no.")} · {tot:.2f} EUR', sub=st))
            if lvl == "bad" and not is_test:
                D["attention"].append(dict(cat="bills", lvl="warn", text=f'{L["bills"]}: {g(r, "Supplier")} {g(r, "Document no.")} — {st}', act=""))
    # 0.58: invoices saved from mail that nobody has read yet — visible here, not only in one message
    try:
        import mail_watch
        icfg = cfg.get("invoices") or {}
        iroot = os.path.join(data, "invoices")
        unread, _ = mail_watch.unread_invoices(os.path.abspath(icfg.get("folder") or os.path.join(iroot, "inbox")),
                                               os.path.abspath(icfg.get("extraction") or os.path.join(iroot, "extraction.json")))
    except Exception:
        unread = []
    B["unread"] = len(unread)
    B["items"] += [dict(lvl="wait", test=False, text=f"📄 {u[:80]}", sub=L["b_unread"]) for u in unread[:5]]
    B["items"].sort(key=lambda x: {"bad": 0, "warn": 1}.get(x["lvl"], 2))
    D["bills"] = B

    # mail waits for you (sheet "Mail", written by scripts/mail_watch.py)
    MB = dict(n=0, week=0, need=0, star=0, items=[])
    for r in sheet(base, "Mail"):
        if not g(r, "Message-ID"):
            continue
        MB["n"] += 1
        dd = d_of(g(r, "Date"))
        if dd and dd >= today - datetime.timedelta(days=7):
            MB["week"] += 1
        if str(g(r, "Direction")).startswith("→"):
            continue
        st, need, star = str(g(r, "Status")), str(g(r, "Need")), g(r, "Star") == "⭐"
        if st.lower().startswith(("closed", "answered")) or g(r, "Answered") == "yes":
            continue
        if not (need and need != "invoice → check") and not star:
            continue
        if dd and dd < today - datetime.timedelta(days=21):
            continue
        is_test = str(g(r, "Comment")).upper().startswith("TEST")
        mk = mail_key(g(r, "Message-ID"))
        if ("mail", mk) in acted:
            continue
        MB["need"] += 1
        MB["star"] += star
        who = str(g(r, "Organisation") or g(r, "From / To"))
        lvl = "bad" if need in ("confirm", "reply") else "warn" if need else "wait"
        if need.startswith("deadline: "):
            need = {"ru": "срок", "lv": "termiņš"}.get(lang, "deadline") + need[8:]
        MB["items"].append(dict(lvl=lvl, test=is_test, k="mail:" + mk, d=str(g(r, "Date")), text=f'{"⭐ " if star and need else ""}{tr(lang, need or "starred, waiting")} · {who[:40]}',
                                sub=f'«{str(g(r, "Subject"))[:90]}» · {dd.strftime("%d.%m") if dd else ""} {str(g(r, "Date"))[11:16]}' + (f' · {L["i_rem"]} {g(r, "Reminded")}' if g(r, "Reminded") else "")))
        if lvl == "bad" and not is_test and dd and dd <= today - datetime.timedelta(days=1):
            D["attention"].append(dict(cat="mail", lvl="warn", text=f'{L["i_att"]}: {tr(lang, need)} — {who[:30]}: «{str(g(r, "Subject"))[:50]}»', act=""))
    MB["items"].sort(key=lambda x: ({"bad": 0, "warn": 1}.get(x["lvl"], 2), x["d"]))
    D["inbox"] = MB

    # new customers (sheet "Prospects" in the radar base, written by scripts/prospects.py)
    PR = dict(n=0, new=0, top=0, items=[])
    for r in sheet(radar, "Prospects"):
        if not g(r, "Reg. no."):
            continue
        PR["n"] += 1
        if str(g(r, "Status")) != "New":
            continue
        PR["new"] += 1
        p = int(g(r, "Priority") or 3)
        PR["top"] += p == 1
        PR["items"].append(dict(p=p, s=-(float(g(r, "Score") or 0)), url=str(g(r, "Source")), test=str(g(r, "Comment")).upper().startswith("TEST"),
                                text=f'{str(g(r, "Company"))[:45]}', sub=f'{str(g(r, "Why now"))[:90]}' + (f' · {g(r, "Town")}' if g(r, "Town") else "")))
    PR["items"].sort(key=lambda x: (x["p"], x["s"]))
    D["prospects"] = PR

    # radar
    sig = [s for s in sheet(radar, "Signal_feed") if d_of(g(s, "Date")) and d_of(g(s, "Date")) >= today - datetime.timedelta(days=7)]
    D["signals"] = [dict(src=str(g(s, "Source"))[:40], title=str(g(s, "Title"))[:95], url=str(g(s, "URL")), rel=str(g(s, "Relevance 1–5")))
                    for s in sig[-5:]][::-1]
    D["kpi"]["sig"] = len(sig)
    nxt = []
    for c in sheet(radar, "Consultations"):
        dl = d_of(g(c, "Open until"))
        if dl and dl >= today:
            nxt.append(dict(t=dl.strftime("%d.%m"), days=(dl - today).days, title=str(g(c, "Title"))[:90], url=str(g(c, "URL"))))
    D["next"] = sorted(nxt, key=lambda x: x["days"])[:6]
    for n in D["next"]:
        if n["days"] <= 3:
            D["attention"].append(dict(cat="due", lvl="warn", text=f"{L['due']} {n['t']}: {n['title'][:60]}", act=""))

    # supply chain (sheet written by supply_watch.py)
    sc = sheet(radar, "Watch_log")
    lastd = max((d_of(g(x, "Date")) for x in sc if d_of(g(x, "Date"))), default=None)
    cl = [x for x in sc if d_of(g(x, "Date")) == lastd]
    st_of = lambda x: str(g(x, "Status"))  # noqa: E731
    D["chain"] = dict(date=lastd.strftime("%d.%m") if lastd else "", g=sum("🟢" in st_of(x) for x in cl), y=sum("🟡" in st_of(x) for x in cl),
                      r=sum("🔴" in st_of(x) for x in cl),
                      alerts=[dict(obj=str(g(x, "Object", "Name")), st=st_of(x), text=str(g(x, "Event / news", "Event", "Note"))[:90],
                                   full=str(g(x, "Event / news", "Event", "Note")), url=human_url(g(x, "URL")), src=str(g(x, "Data status") or ""),
                                   id=str(g(x, "ID")),
                                   more=news_search(str(g(x, "Object", "Name")), [g(h, "URL") for h in sc if str(g(h, "ID")) == str(g(x, "ID"))][::-1]),
                                   hist=[dict(d=d_of(g(h, "Date")).strftime("%d.%m"), st=st_of(h), text=str(g(h, "Event / news", "Event", "Note")), url=human_url(g(h, "URL")))
                                         for h in sorted((h for h in sc if str(g(h, "ID")) == str(g(x, "ID")) and str(g(h, "Measure")) == str(g(x, "Measure"))
                                                          and d_of(g(h, "Date")) and lastd - datetime.timedelta(days=14) <= d_of(g(h, "Date")) < lastd),
                                                         key=lambda h: d_of(g(h, "Date")), reverse=True)][:6])
                              for x in cl if st_of(x) in ("🟡", "🔴")][:5],
                      all=[dict(obj=str(g(x, "Object", "Name")), st=st_of(x) or "⚪", val=g(x, "Value"), unit=str(g(x, "Unit") or ""),
                                dd=g(x, "Δ day %"), d5=g(x, "Δ 5 days %"), url=human_url(g(x, "URL")))
                           for x in cl if str(g(x, "Measure")).lower() not in ("news", "page")])

    # content of the day
    D["posts"] = [dict(plat=str(g(p, "Platform")), text=f"{g(p, 'Time')} · {str(g(p, 'Hook'))[:90]}")
                  for p in sheet(content, "Plan") if d_of(g(p, "Date")) == today]

    try:   # 0.80: subscriptions — a renewal soon, a failed automatic payment, a charge after «already cancelled» (scripts/subscriptions.py)
        import subscriptions as SUBS
        for x in SUBS.attention(cfg, base, today):
            D["attention"].append(dict(cat="bills", lvl=x["lvl"], text=x["text"], act=""))
    except (Exception, SystemExit):  # noqa: BLE001  # nosec B110 — the dashboard is built whatever happens here
        pass

    try:   # 0.78: a pause in posts — the same quiet question as in the morning message (scripts/content_check.py)
        import content_check as CC
        gap = CC.gap_note(cfg, [[p.get(h) for h in ("Date", "Time", "Platform", "Language", "Rubric", "Hook", "Text to copy", "First comment",
                                                    "Picture / video file", "Alt text", "Reason / source", "Figures source", "Status", "Link after publishing", "Check")]
                                for p in sheet(content, "Plan") if g(p, "Platform")], today)
        if gap:
            D["attention"].append(dict(cat="content", lvl="warn", text=gap, act=""))
    except (Exception, SystemExit):  # noqa: BLE001  # nosec B110 — the dashboard is built whatever happens here
        pass

    # Telegram leads, voice reports
    D["kpi"]["leads"] = len(sheet(os.path.join(data, "floktron_leads.xlsx"), "Leads"))
    vr = sheet(os.path.join(data, "voice_reports.xlsx"), "Voice")
    D["voice"] = [dict(d=str(g(v, "Date"))[5:16], who=str(g(v, "Who / ray")), text=str(g(v, "Transcript", "Status"))[:140],
                       new=str(g(v, "Status")) == "New") for v in vr[-5:]][::-1]

    # audio summary (written by the morning AI run, read aloud by the bot)
    vc = ((cfg.get("telegram") or {}).get("voice") or {})
    pdir = vc.get("pulse_dir") or ""
    au = sorted(glob.glob(os.path.join(os.path.expanduser(pdir), "pulse_*.m4a"))) if pdir and os.path.isabs(os.path.expanduser(pdir)) else \
        sorted(glob.glob(os.path.join(data, "audio", "pulse_*.m4a")))
    D["audio"] = au[-1] if au else ""
    # work time (data/worktime.jsonl, marks from the bot — scripts/worktime.py, docs/WORKTIME.md)
    D["worktime"] = None
    if (cfg.get("worktime") or {}).get("enabled") or os.path.exists(worktime.events_path(cfg, data)):
        D["worktime"] = worktime.collect(cfg, data, now)
        D["attention"] += [dict(a, cat="worktime") for a in D["worktime"]["attention"]]
    D["place"] = None      # 0.81: «Confirm place» — the last requests: names, time, result; never coordinates (scripts/place_page.py)
    try:
        import place_page
        D["place"] = place_page.summary(cfg, now, 5, data)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of it
        D["place"] = None
    # the team chat (scripts/team_chat.py, docs/TEAM_CHAT.md): conversation titles and counters only, never message text
    D["chat"] = None
    try:
        import team_chat
        if team_chat.enabled(cfg):
            D["chat"] = team_chat.dash(cfg)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of the chat
        D["chat"] = None
    if D["chat"] and D["chat"]["total"]:
        D["attention"].append(dict(cat="chat", lvl="wait", text=f'{D["chat"]["L"]["title"]} · {D["chat"]["total"]} {D["chat"]["L"]["new"]}', act=""))
    if D["chat"] and (D["chat"].get("urgent") or D["chat"].get("questions")):      # 0.48: open urgent messages and questions — numbers only
        c = D["chat"]
        D["attention"].append(dict(cat="chat", lvl="bad" if c["urgent"] else "wait", act="", text=c["L"]["title"]
                                   + (f' · 🔴 {c["L"]["urgent"]}: {c["urgent"]}' if c["urgent"] else "") + (f' · ❓ {c["L"]["ask"]}: {c["questions"]}' if c["questions"] else "")))
    if D["chat"] and D["chat"].get("late"):        # 0.57: a task from the chat not opened for 2 h of working time — numbers and first names
        c = D["chat"]
        D["attention"].append(dict(cat="chat", lvl="wait", act="", text=f'{c["L"]["title"]} · {c["L"]["late"]}: {c["late"]} ({", ".join(c["late_who"])})'))
    try:        # 0.77 — your own add-ons (scripts/addons.py): state and the card each one wrote; text only
        import addons
        D["addons"] = addons.dash(cfg, data)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of an add-on
        D["addons"] = None
    for r in (D["addons"] or {}).get("rows", []):
        if r["st"] in ("warn", "bad"):
            D["attention"].append(dict(cat="systems", lvl=r["st"], text=f'{D["addons"]["title"]} · {r["title"]}: {r["note"]}', act=r["fix"]))
    # 0.49 — the sites (scripts/sites.py): names of sites, stages and counters only
    D["sites"] = None
    try:
        import sites
        D["sites"] = sites.dash(cfg)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of the sites
        D["sites"] = None
    D["week"] = None       # «🗓 My week» (scripts/week.py): names, hours and statuses of the weeks — never amounts
    try:
        import week
        D["week"] = week.dash(cfg)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of it
        D["week"] = None
    D["leave"] = None      # «🏖 Leave» (scripts/leave.py): only how many requests wait — never names
    try:
        import leave
        D["leave"] = leave.dash(cfg)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of it
        D["leave"] = None
    # 0.51 — partners and the company profile (scripts/partners.py): names of linked companies and counters, never keys
    D["partners"] = None
    try:
        import partners
        D["partners"] = partners.dash(cfg)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of the partners
        D["partners"] = None
    # 0.59 — connections (scripts/connections.py): names, state and areas given — never data, never keys
    D["connections"] = None
    try:
        import connections
        D["connections"] = connections.dash(cfg, data)
    except Exception:  # noqa: BLE001 — the dashboard never falls because of the connections
        D["connections"] = None
    if D["connections"]:
        cx = D["connections"]
        if not cx["journal_ok"]:
            D["attention"].append(dict(cat="connections", lvl="bad", act="", text=f'{cx["L"]["title"]}: {cx["L"]["broken"]} — python3 scripts/connections.py verify'))
        for x in cx["rows"]:
            if x["state"] == "expired" and x["areas"]:
                D["attention"].append(dict(cat="connections", lvl="wait", act="", text=f'{cx["L"]["title"]}: {x["name"]} — {cx["L"]["exp"]}'))
            elif x["state"] == "active" and x["left"] is not None and x["left"] <= 14:
                D["attention"].append(dict(cat="connections", lvl="wait", act="", text=f'{cx["L"]["title"]}: {x["name"]} — {cx["L"]["soon"].format(n=x["left"])}'))
        if cx.get("q_wait"):                              # 0.60: answers from services wait in the quarantine
            D["attention"].append(dict(cat="connections", lvl="bad" if cx.get("q_stop") else "wait", act="",
                                       text=f'{cx["L"]["title"]}: {cx["L"]["q"]} — {cx["q_wait"]}'
                                       + (f' · {cx["L"]["q_stop"]}: {cx["q_stop"]}' if cx.get("q_stop") else "")
                                       + ' — python3 scripts/connections.py quarantine'))
    if D["sites"] and D["sites"]["wait"]:
        D["attention"].append(dict(cat="sites", lvl="wait", text=f'{D["sites"]["L"]["title"]}: {D["sites"]["L"]["wait"]} — {D["sites"]["wait"]}', act=""))
    if D["week"] and D["week"]["wait"]:
        wkd = D["week"]
        D["attention"].append(dict(cat="week", lvl="wait", act="", text=f'{wkd["L"]["title"]}: ' + " · ".join(
            f'{wkd["L"][k]} — {wkd["n"][k]}' for k in ("sub",) if wkd["n"][k])))
    if D["leave"] and D["leave"]["wait"]:
        D["attention"].append(dict(cat="leave", lvl="wait", act="", text=D["leave"]["text"]))
    # site cameras (config cameras:, frames from scripts/cameras.py snap — docs/CAMERAS.md)
    D["cameras"] = None
    if (cfg.get("cameras") or {}).get("enabled"):
        D["cameras"] = cameras.collect(cfg, data, now, D.get("lang", "en"))
        D["attention"] += [dict(a, cat="cameras") for a in D["cameras"]["attention"]]
    # online meetings with their official join link (data/meetings.json from scripts/meeting_links.py — docs/MEETINGS.md)
    D["meetings"] = None
    if (cfg.get("meetings") or {}).get("enabled") or os.path.exists(meeting_links.out_path(data)):
        D["meetings"] = meeting_links.collect(cfg, data, now, D.get("lang", "en"))
        D["meetings"]["on"] = bool((cfg.get("meetings") or {}).get("enabled"))
    D["score"] = dict(ok=sum(1 for p in D["pulse"] if p["st"] == "ok"), n=sum(1 for p in D["pulse"] if p["st"] != "idle"))
    D["attention"].sort(key=lambda a: {"bad": 0, "warn": 1}.get(a["lvl"], 2))
    if D["meetings"]:                     # a meeting within the hour and a trick link — always on top
        D["attention"][:0] = [dict(a, cat="meetings") for a in D["meetings"]["attention"]]
    return D


# ---------------------------------------------------------------- render
CSS = """
:root{--ink:#14213a;--mut:#5f6b7a;--bg:#f3f3f3;--card:#fff;--line:#e3e6ea;--main:MAIN;--acc:#7c3aed;--okc:OKC;
--ok:#2f6f18;--okbg:#e9f5e3;--warn:#8a5a12;--warnbg:#fdf3e1;--bad:#c53030;--badbg:#fdecec;--wait:#2b6cb0;--waitbg:#e8f0fa}
@media (prefers-color-scheme:dark){:root{--acc:#a78bfa;--ink:#e8edf4;--mut:#9aa6b5;--bg:#0f1724;--card:#182235;--line:#26334a;--okbg:#1d3320;--warnbg:#3a2e17;--badbg:#3b1d1d;--waitbg:#1b2c45;--ok:#7fcf5c;--warn:#e9b45a;--bad:#f58a8a;--wait:#8cb8f0}}
@media (hover:none) and (pointer:coarse){input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=hidden]),textarea,select{font-size:16px!important}}
*{box-sizing:border-box}body{margin:0;font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;background:var(--bg);color:var(--ink)}
a{color:inherit}header{background:var(--main);color:#fff;padding:18px 18px 54px;border-bottom:4px solid var(--acc)}
.top{display:flex;align-items:center;gap:12px;max-width:1180px;margin:0 auto}.logo{width:38px;height:38px;flex:none}.logo svg{display:block;width:38px;height:38px}
.top h1{font-size:19px;margin:0}.top small{display:block;opacity:.75;font-size:12.5px}.upd{margin-left:auto;text-align:right;font-size:12.5px;opacity:.85}
main{max-width:1180px;margin:-40px auto 40px;padding:0 14px}
.hero{display:grid;grid-template-columns:auto 1fr;gap:18px;align-items:center;background:var(--card);border-radius:18px;padding:18px;box-shadow:0 4px 18px rgba(16,32,64,.10)}
.ring{width:118px;height:118px;position:relative}.ring svg{transform:rotate(-90deg)}.ring b{position:absolute;inset:0;display:grid;place-items:center;font-size:30px;font-weight:800}
.hero h2{margin:0 0 6px;font-size:21px}.hero p{margin:0 0 10px;color:var(--mut)}
.chips{display:flex;flex-wrap:wrap;gap:6px}.chip{font-size:12.5px;padding:5px 10px;border-radius:999px;font-weight:600}
.ok{background:var(--okbg);color:var(--ok)}.warn{background:var(--warnbg);color:var(--warn)}.bad{background:var(--badbg);color:var(--bad)}.wait{background:var(--waitbg);color:var(--wait)}.idle{background:var(--bg);color:var(--mut)}
.play{display:flex;align-items:center;gap:12px;margin-top:12px;background:var(--bg);border-radius:14px;padding:10px 12px}.play audio{width:100%;height:34px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(12,1fr);margin-top:14px}
.card{background:var(--card);border-radius:16px;padding:16px;box-shadow:0 1px 3px rgba(16,32,64,.07);grid-column:span 6;min-width:0}.w12{grid-column:span 12}.w4{grid-column:span 4}.w8{grid-column:span 8}
@media (max-width:860px){.card,.w4,.w8{grid-column:span 12}.hero{grid-template-columns:1fr;justify-items:center;text-align:center}.chips{justify-content:center}}
.card h3{margin:0 0 12px;font-size:15.5px}.sysgs{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px;align-items:start}.sysg{background:var(--bg);border-radius:14px;padding:12px 16px 6px}.sysg h4{margin:0 0 4px;font-size:15px}.sysg .list li:first-child{border-top:0}details.how{display:block;margin:6px 0 0}.sysg:has(.how[open]){grid-column:1/-1}details.how summary{cursor:pointer;font-weight:600;color:var(--acc);list-style:none}details.how summary::-webkit-details-marker{display:none}details.how p{margin:6px 0 0;color:var(--ink)}code.howc{display:block;margin:6px 0 2px;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);font:12.5px ui-monospace,Menlo,monospace;user-select:all;-webkit-user-select:all;white-space:pre-wrap;word-break:break-word}.list{list-style:none;margin:0;padding:0}.list li{display:flex;gap:10px;align-items:flex-start;padding:9px 0;border-top:1px solid var(--line)}
.list li:first-child{border-top:0;padding-top:2px}.dot{width:9px;height:9px;border-radius:50%;margin-top:6px;flex:none}
.dot.ok{background:var(--ok)}.dot.warn{background:var(--warn)}.dot.bad{background:var(--bad)}.dot.wait{background:var(--wait)}.dot.idle{background:#717171}
.t{flex:1;min-width:0}.t b{font-weight:600}.sub{display:block;font-size:12.5px;color:var(--mut)}.act{font-size:12px;color:var(--mut)}
.tag{font-size:11.5px;padding:2px 8px;border-radius:6px;font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.kpi{background:var(--bg);border-radius:12px;padding:10px 12px}.kpi b{display:block;font-size:24px;font-weight:800}.kpi span{font-size:12px;color:var(--mut)}
.ray.old{opacity:.55}a.ray{display:block;color:inherit;text-decoration:none;cursor:pointer}a.ray:hover{border-color:var(--acc)}.ray.lead{border:2px solid var(--bad);background:var(--badbg)}
.raydet{display:none;margin-top:12px;border:1px solid var(--line);border-left:4px solid var(--acc);border-radius:12px;padding:10px 14px}.raydet:target,.raydet.on{display:block}
.raydet h4{margin:0 0 6px;display:flex;gap:8px}.raydet p{margin:4px 0}.raydet .why{background:var(--bg);border-radius:8px;padding:6px 10px}.rdx{margin-left:auto;text-decoration:none;color:var(--mut)}
.rl-lead{color:var(--bad)}a.atgo{text-decoration:none;border-bottom:1px dashed var(--mut)}a.atgo:hover{border-bottom-color:var(--acc)}
.go-flash{outline:3px solid var(--acc);outline-offset:2px;border-radius:10px;transition:outline-color .4s}
.rays{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:10px}.ray{border:1px solid var(--line);border-radius:12px;padding:11px 12px;position:relative}
.ray .id{font-size:11px;color:var(--mut);font-weight:700}.ray .nm{font-weight:600;margin:2px 0 6px}.ray .tst{position:absolute;top:9px;right:10px;font-size:10px;color:var(--mut);border:1px solid var(--line);border-radius:5px;padding:0 5px}
.bars{display:flex;gap:4px;align-items:flex-end;height:74px}.bar{flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:2px}
.bar i{display:block;border-radius:3px 3px 0 0;min-height:2px}.bar i.o{background:var(--okc)}.bar i.x{background:#d69e2e;border-radius:0}
.legend{display:flex;gap:12px;font-size:11.5px;color:var(--mut);margin-top:6px}.legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px}
.empty{color:var(--mut);font-size:13.5px}
.wt{display:grid;grid-template-columns:1fr 1fr;gap:18px}.wt h4{margin:2px 0 8px;font-size:13.5px;color:var(--mut)}.tw{overflow-x:auto}
.tb{width:100%;border-collapse:collapse;font-size:13.5px}.tb th{font-size:11.5px;color:var(--mut);font-weight:600;text-align:right;padding:4px 6px}
.tb td{border-top:1px solid var(--line);padding:6px;text-align:right}.tb td:first-child,.tb th:first-child{text-align:left;white-space:nowrap}
@media (max-width:860px){.wt{grid-template-columns:1fr}}footer{text-align:center;color:var(--mut);font-size:12px;margin:24px 0 10px}
.cams{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}.cam{border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column}
.cam .ph{position:relative;aspect-ratio:16/9;background:#0f1724}.cam .ph img,.cam .ph svg{display:block;width:100%;height:100%;object-fit:cover}
.cam .ph .tag{position:absolute;top:8px;left:8px}.cam .ph .ex{left:auto;right:8px;background:#7c3aed;color:#fff}
.cam .cb{padding:10px 12px;display:flex;flex-direction:column;gap:4px;flex:1}.cam .cb b{font-weight:600}.cam .go{margin-top:auto;padding-top:6px;font-weight:600;color:var(--acc);text-decoration:none}
.camnote{font-size:12px;color:var(--mut);margin:10px 0 0}
.meet{display:block;margin-top:3px;font:12.5px/1.35 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--main);text-decoration:underline;word-break:break-all}
.meet:hover{color:var(--acc)}.mwarn{display:block;margin-top:4px;font-size:12.5px;font-weight:600;color:var(--bad)}
@media (prefers-color-scheme:dark){.meet{color:#9cc2f0}}
/* 0.56: a supply chain signal opens (works in the file too, no script) */
details.zoom summary{cursor:pointer;color:var(--mut);font-size:13.5px;list-style:none}details.zoom summary::-webkit-details-marker{display:none}
details.zoom summary:after{content:" ▸ " attr(data-more);color:var(--acc);font-weight:600;white-space:nowrap}
details.zoom[open]>summary{text-align:right}details.zoom[open]>summary span{display:none}details.zoom[open]>summary:after{content:"▾ " attr(data-less)}
details.zoom[open]{background:var(--bg);border-radius:10px;padding:8px 10px;margin-top:4px}
details.zoom p{margin:4px 0;font-size:13.5px;line-height:1.45}details.zoom .src{color:var(--mut);font-size:12.5px}
details.zoom .lnk a{margin-right:14px;color:var(--main);font-weight:600}details.zoom ul.hist{margin:2px 0 0;padding-left:16px;font-size:12.5px;color:var(--mut)}
details.zoom ul.hist li{display:list-item;padding:2px 0;border:0}
details.zoom.all{margin-top:8px}details.zoom.all summary:after{content:" ▸"}details.zoom.all[open]>summary{text-align:left}details.zoom.all[open]>summary:after{content:" ▾"}
table.ct{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:6px}table.ct td,table.ct th{padding:4px 6px;border-bottom:1px solid var(--line);text-align:left}
table.ct .num{text-align:right;white-space:nowrap}table.ct a{color:var(--main)}
/* 0.56: the desk (scripts/desk.py) — buttons, pins, own order; nothing of it shows in the plain file */
.desk-btns{display:none;gap:4px;flex:none;margin-left:6px}body.live .desk-btns{display:inline-flex}
.desk-btns button{border:1px solid var(--line);background:var(--card);border-radius:9px;font-size:15px;line-height:1;padding:6px 8px;cursor:pointer}
.desk-btns button:hover{background:var(--bg)}.desk-pin{opacity:.35}.desk-pin.on,.desk-pin:hover{opacity:1}.desk-pinall{border:0;border-radius:8px;background:var(--bg);color:inherit;font:inherit;cursor:pointer;padding:2px 8px;margin-right:4px}.desk-pinall.ask{background:#C53030;color:#fff;font-size:12.5px;font-weight:600}
.desk-btns{position:relative}.desk-zmenu{position:absolute;right:0;top:100%;z-index:50;display:flex;flex-direction:column;gap:2px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:5px;box-shadow:0 8px 24px rgba(0,0,0,.2)}
.desk-zmenu button{white-space:nowrap;font-size:13px;padding:5px 10px;text-align:left}
.dj-btn{display:none;margin-left:10px;border:1px solid var(--line);background:var(--card);border-radius:9px;font:600 12.5px/1 inherit;font-family:inherit;padding:6px 10px;cursor:pointer;color:inherit}body.live .dj-btn{display:inline-block}
.dj-win{position:fixed;inset:0;z-index:300;background:rgba(16,32,64,.45);display:flex;align-items:flex-start;justify-content:center;padding:6vh 16px;overflow:auto}
.dj-pane{position:relative;background:var(--card);border-radius:16px;padding:20px 22px;max-width:760px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,.3)}.dj-x{position:absolute;right:14px;top:12px;border:0;background:none;font-size:18px;cursor:pointer;color:var(--mut)}
.dj-days{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 12px}.dj-days button{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:4px 10px;font:inherit;font-size:12.5px;cursor:pointer;color:inherit}.dj-days button.on{background:#7c3aed;border-color:#7c3aed;color:#fff}
.dj-pane h4{margin:14px 0 6px;font-size:14px}.dj-list{list-style:none;margin:0;padding:0}.dj-list li{display:flex;gap:10px;align-items:baseline;padding:6px 0;border-top:1px solid var(--line);font-size:14px}
.dj-t,.dj-u,.dj-none{color:var(--mut);font-size:12.5px}.dj-list b{flex:1;font-weight:600}.dj-list a{color:#8B5CF6;cursor:pointer;font-size:12.5px;white-space:nowrap}
.desk-toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:200;background:#1A365D;color:#fff;border-radius:12px;padding:11px 18px;font-size:14.5px;font-weight:600;box-shadow:0 8px 28px rgba(0,0,0,.3)}
.desk-toast a{color:#9ae6b4;margin-left:14px;cursor:pointer;text-decoration:underline}
.desk-done{font-size:12.5px;color:var(--okc);font-weight:600;margin-left:6px}.desk-done a{color:var(--mut);font-weight:500;margin-left:6px;cursor:pointer;text-decoration:underline}
.desk-bar{display:none;font-size:12.5px;color:var(--mut);margin:0 0 10px}body.live .desk-bar{display:block}.desk-bar a{color:var(--acc);cursor:pointer;margin-left:6px}
body.live .card>h3{cursor:grab}body.live .grid{grid-auto-flow:row dense}.card.dragging{opacity:.4}.card.over{outline:2px dashed var(--acc);outline-offset:2px}
[data-c="pins"]{border:2px solid var(--okc)}
.updbar{margin:0 0 12px;padding:8px 12px;border-radius:10px;font-size:14px;line-height:1.4;background:#e2e8f0;color:#1A365D}
.updbar a{color:inherit;margin-left:6px}.updbar .u-how{display:inline-block;margin-left:4px}
.updbar.u-important{background:#b7791f;color:#fff}.updbar.u-critical{background:#c53030;color:#fff}.updbar.u-done{background:#e6f4dc;color:#2f6b19}
.updbar button{margin-left:8px;border:1px solid currentColor;background:transparent;color:inherit;border-radius:6px;padding:1px 8px;cursor:pointer}
@media (max-width:520px){.kpis{grid-template-columns:1fr 1fr}.rays{grid-template-columns:1fr 1fr;gap:8px}.list li{flex-wrap:wrap}.act{flex-basis:100%;padding-left:19px}}
@media (prefers-color-scheme:dark){table.ct a,details.zoom .lnk a{color:#93c5fd}}
"""


# FLOKTRON mark (assets/brand/floktron-mark.svg): violet tile, white F whose middle bar is a dot
MARK = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="15" fill="#8B5CF6"/>'
        '<path d="M17 13h31v10H28v7h-11zM17 30h11v21H17z" fill="#fff"/><circle cx="41" cy="35.5" r="6.5" fill="#fff"/></svg>')
FAVICON = "data:image/svg+xml," + MARK.replace('"', "'").replace("#", "%23").replace("<", "%3C").replace(">", "%3E")

# a drawn placeholder for a camera without a local frame (no third-party images): skyline at dusk + lens mark
CAM_PH = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180" aria-hidden="true"><defs><linearGradient id="cg" x1="0" y1="0" x2="0" y2="1">'
          '<stop offset="0" stop-color="#1A365D"/><stop offset="1" stop-color="#3b2a6e"/></linearGradient></defs><rect width="320" height="180" fill="url(#cg)"/>'
          '<path d="M0 140h22v-18h10v-26l6-14 6 14v26h14v-12h16v12h8V84l5-22 5 22v28h12v-20h18v20h10v-8h12V70l7-30 7 30v42h12v-16h20v16h10V96h8l4-12 4 12h8'
          'v20h16v-10h14v10h12v-22h12v22h18v24H0z" fill="#0f1724" opacity=".85"/><path d="M0 150c60-10 120 6 180-2s100-8 140 0v32H0z" fill="#8B5CF6" opacity=".25"/>'
          '<g fill="none" stroke="#fff" stroke-width="3" opacity=".9"><rect x="138" y="66" width="34" height="24" rx="5"/><path d="M172 74l12-7v22l-12-7"/></g>'
          '<circle cx="146" cy="72" r="2.5" fill="#c53030"/></svg>')


def esc(s):
    return html.escape(str(s or ""), quote=True)


def meet_link(url):
    """An online meeting link, shown IN FULL as its own text (what you see is where it goes); only official addresses pass."""
    ok = meeting_links.check(url)
    if not ok:
        return ""
    return (f'<a class="meet" href="{esc(ok[1])}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">{esc(ok[1])}</a>')


def link(url, text):
    return f'<a href="{esc(url)}" rel="noopener noreferrer">{esc(text)}</a>' if str(url).startswith("https://") else esc(text)


def update_bar(D, L):
    """0.63: one line on top — grey «a new version is out» (✕ hides it until the next one), amber/red «security update,
    your version is affected» (only «remind tomorrow» on the desk; it goes away after the update), green «updated»."""
    u = D.get("update")
    if not u:
        return ""
    k = u["kind"]
    icon = {"critical": "🔐", "important": "🔐", "new": "🆕", "done": "✅"}[k]
    more = ""
    if k in ("critical", "important"):
        more = f' <span class="u-how">{esc(L["u_how"])}</span>'
    if k in ("critical", "important", "new"):
        more += f' <a href="{esc(update_check_page())}" target="_blank" rel="noopener noreferrer">{esc(L["u_what"])}</a>'
    sec = ' data-upd-sec="1"' if k in ("critical", "important") else ""
    attr = f' data-upd="{esc(u["version"])}"{sec}' if k != "done" else ""
    return f'<div class="updbar u-{k}"{attr} role="status">{icon} <b>{esc(u["text"])}</b>{more}</div>'


def addons_html(D, li, lst):
    """0.77: one block for the company's own add-ons — state, and the lines and https links of each card. Everything
    is escaped; a link opens in a new tab that cannot reach this page."""
    a = D.get("addons")
    if not a:
        return ""
    items = []
    for r in a["rows"]:
        c = r.get("card") or {}
        sub_ = esc(r["note"]) + "".join(f"<br>{esc(x)}" for x in c.get("lines", []))
        links = "".join(f' <a href="{esc(u)}" target="_blank" rel="noopener noreferrer">{esc(lab)}</a>' for lab, u in c.get("links", []))
        items.append(li(r["st"], esc(c.get("title") or r["title"]), sub_ + links, f'<span class=act>{esc(r["fix"])}</span>' if r["fix"] else ""))
    return f'<div data-c="addons" class="card w12" id="addons"><h3>🧩 {esc(a["title"])}</h3>{lst(items, "")}</div>'


def core_bar(D):
    """0.75: the core differs from the release (scripts/core_guard.py) — one amber line on top, for the manager."""
    c = D.get("core")
    if not c:
        return ""
    return (f'<div class="updbar u-{"critical" if c["st"] == "bad" else "important"}" data-core="1" role="status">🧩 <b>{esc(c["text"])}</b>'
            f' <span class="u-how">{esc(c["how"])}</span></div>')


def update_check_page():
    import update_check
    return update_check.RELEASES_PAGE


def render(D, colors=None):
    L = T[D["lang"]]
    colors = colors or {}
    css = CSS.replace("MAIN", re.sub(r"[^#0-9A-Fa-f]", "", str(colors.get("main") or "#1A365D"))[:7]) \
             .replace("OKC", re.sub(r"[^#0-9A-Fa-f]", "", str(colors.get("ok") or "#4A9928"))[:7])
    ok, n, att = D["score"]["ok"], D["score"]["n"], D["attention"]
    head = L["all_ok"] if not att else (L["check"] if any(a["lvl"] == "bad" for a in att) else L["notes"])
    sub = L["sub"].format(ok=ok, n=n, a=len(att)) if att else L["calm"]
    frac = ok / n if n else 1
    col = "#4A9928" if frac == 1 else "#d69e2e" if frac >= .7 else "#c53030"
    c = 2 * 3.14159 * 50
    ring = (f'<div class="ring"><svg width="118" height="118" viewBox="0 0 118 118"><circle cx="59" cy="59" r="50" fill="none" stroke="var(--line)" stroke-width="11"/>'
            f'<circle cx="59" cy="59" r="50" fill="none" stroke="{col}" stroke-width="11" stroke-linecap="round" stroke-dasharray="{c*frac:.1f} {c:.1f}"/></svg><b>{ok}/{n}</b></div>')

    def li(dot, title, sub_="", right="", k=""):
        return f'<li{f" data-k={chr(34)}{esc(k)}{chr(34)}" if k else ""}><span class="dot {dot}"></span><span class="t"><b>{title}</b>{f"<span class=sub>{sub_}</span>" if sub_ else ""}</span>{right}</li>'

    def lst(items, empty):
        return f'<ul class="list">{"".join(items) or f"<li class=empty>{esc(empty)}</li>"}</ul>'

    def sys_how(p):
        """1.0.5 «🔧 How to fix» — under a yellow or red row: what happened, what to do, and the text of the error to copy
        (for the one who helps you; a click selects it whole). No script, nothing is sent anywhere; the row goes away when the next check passes."""
        if p["st"] in ("ok", "idle") or p.get("ack"):
            return ""
        H = L["how"]
        err = f'{p["name"]}: {p["note"]}' + (f' ({p["fix"]})' if p["fix"] else "")
        return (f'<details class="how"><summary>{esc(H[0])}</summary><p><b>{esc(H[1])}.</b> {esc(p["name"])}: {esc(p["note"])}</p>'
                + (f'<p><b>{esc(H[2])}.</b> {esc(p["fix"])}</p>' if p["fix"] else "") + f'<p>{esc(H[3])}</p>'
                f'<p>{esc(H[4])}</p><code class="howc">{esc(err)}</code></details>')

    def sys_row(p):
        return li('idle' if p.get('ack') else p['st'], esc(p['name']), esc(p['note']) + (' · ' + esc(L['s_ack']) if p.get('ack') else '') + sys_how(p),
                  '', '' if p.get('ack') else p.get('k', ''))

    # 1.0.5: «🩺 Systems» in blocks — mail and tasks, news and channels, your sites, the program itself. One block only
    # (a fresh install) → the plain list, as before.
    sys_by = {}
    for p in D["pulse"]:
        sys_by.setdefault(p.get("g") if p.get("g") in L["sysg"] else "self", []).append(p)
    if len(sys_by) > 1:
        sys_blocks = '<div class="sysgs">' + "".join(
            f'<div class="sysg" data-g="{k}"><h4>{esc(L["sysg"][k])}</h4>{lst([sys_row(p) for p in sys_by[k]], "—")}</div>'
            for k in L["sysg"] if k in sys_by) + "</div>"
    else:
        sys_blocks = lst([sys_row(p) for p in D["pulse"]], "—")

    rids = {r["id"] for r in D["rays"]}

    def golink(a, txt):           # 0.99.36: the item leads to its block (the sections open it); the desk lights up the line
        key, gi = route(a, rids)
        if not key:
            return txt
        return f'<a class="atgo" href="#{card_id(key)}" data-gi="{esc(gi)}" title="{esc(RD.get(D["lang"], RD["en"])["go"])}">{txt}</a>'

    chips = "".join(f'<span class="chip {p["st"]}">{"✓" if p["st"] == "ok" else "!"} {esc(p["name"])}</span>' for p in D["pulse"])
    audio = (f'<div class="play"><span class="t"><b>{L["audio"]}</b><span class="sub">{esc(os.path.basename(D["audio"]))}</span>'
             f'<audio controls preload="none" src="{esc(os.path.relpath(D["audio"], D.get("_outdir", DATA)))}"></audio></span></div>') if D["audio"] else \
        f'<div class="play"><span class="t"><b>{L["audio"]}</b><span class="sub">{L["audio_none"]}</span></span></div>'
    R = RD.get(D["lang"], RD["en"])
    rays, raydets = "", ""
    for r in D["rays"]:
        extra = (f' · {L["open"]} {r["open"]}' if r["open"] else "") + (f' · {L["late"]} {r["over"]}' if r["over"] else "")
        tst = f'<span class="tst">{L["test"]}</span>' if r["test"] else ""
        d = r.get("det") or {}
        lead = d.get("lead") and r["st"] == "warn"
        role = R["roles"].get(d.get("role") or "", "")
        old = "" if r.get("old") is None else " · " + R["ago"].format(n=r["old"])
        rays += (f'<a class="ray{" lead" if lead else ""}{" old" if old else ""}" href="#raydet-{esc(r["id"])}" data-ray="{esc(r["id"])}" data-gi="ray-{esc(r["id"])}">{tst}<div class="id">{esc(r["id"])}</div>'
                 f'<div class="nm">{esc(r["name"])}</div><span class="tag {"bad" if lead else r["st"]}">{esc(r["answer"])}{" · " + esc(role) if lead else ""}</span> '
                 f'<span class="sub">{esc(d.get("who") or r["who"] if lead else r["who"])}{" · " + esc(r["when"]) if r["when"] else ""}{esc(extra)}{esc(old)}</span></a>')
        if not d.get("letter"):
            body = f'<p class="sub">{esc(R["nolet"])}</p>'
        else:
            body = (f'<p><b>{esc(d["who"])}</b>' + (f' · <b class="{"rl-lead" if d["lead"] else ""}">{esc(role)}</b>' if role else "")
                    + (f' · {esc(d["when"])}' if d["when"] else "") + f' · <span class="tag {r["st"]}">{esc(r["answer"])}</span> · {esc(R["letter"])} {esc(d["letter"])}</p>'
                    + (f'<p class="why">✍️ {esc(d["why"])}</p>' if d["why"] else (f'<p class="sub">{esc(R["nowhy"])}</p>' if r["st"] == "warn" else ""))
                    + (f'<p>👥 {esc(R["team"])} {esc(d["team"])}: ' + (", ".join(f'<a href="#sites">{esc(x)}</a>' for x in d["sites"]) or esc(R["nosite"])) + '</p>'
                       if d["team"] else f'<p class="sub">{esc(R["noone"])}</p>')
                    + (lst([li("ok" if t["st"] in ("Done", "Accepted") else "warn" if t["st"] in ("Cannot", "Question", "Not done") else "wait", esc(t["text"]),
                               esc(f'{t["id"]} · {R["due"]} {t["due"]} · {t["st"]}') + (f' · 🏗 {esc(t["site"])}' if t["site"] else "")) for t in d["tasks"]], "")
                       if d["tasks"] else f'<p class="sub">{esc(R["notasks"])}</p>'))
        raydets += (f'<div class="raydet" id="raydet-{esc(r["id"])}"><h4>{esc(r["id"])} · {esc(r["name"])}'
                    f'<a class="rdx" href="#b-rays" title="{esc(R["close"])}">✕</a></h4>{body}</div>')
    mx = max([a["ok"] + a["bad"] for a in D["answers14"]] + [1])
    bars = "".join(f'<div class="bar" title="{a["d"]}"><i class="x" style="height:{a["bad"]/mx*64:.0f}px"></i><i class="o" style="height:{a["ok"]/mx*64:.0f}px"></i></div>' for a in D["answers14"])
    k = D["kpi"]
    kp = "".join(f'<div class="kpi"><b>{v}</b><span>{esc(t)}</span></div>' for v, t in
                 ((k["open"], L["k_open"]), (k["done"], L["k_done"]), (k.get("sig", 0), L["k_sig"]), (k.get("leads", 0), L["k_leads"])))
    bl = D.get("bills") or dict(n=0)
    if bl["n"] or bl.get("unread"):
        kb = "".join(f'<div class="kpi"><b>{v}</b><span>{esc(t)}</span></div>' for v, t in (
            (bl["n"], L["b_docs"] + (f' ({L["test"]}: {bl["test"]})' if bl["test"] else "")), (f'{bl["sum"]:,.2f}'.replace(",", " "), L["b_sum"]),
            (f'{bl["paid"]}/{bl["fin"]}', L["b_paid"]), (f'{bl["topay"]:,.2f}'.replace(",", " "), L["b_topay"]))
            + (((bl["unread"], L["b_unread_n"]),) if bl.get("unread") else ()))
        bills = f'<div class="kpis" style="margin-bottom:10px">{kb}</div>' + lst(
            [li(x["lvl"], esc(x["text"]), esc(x["sub"]), f'<span class="tag idle">{L["test"]}</span>' if x["test"] else "", x.get("k", "")) for x in bl["items"][:8]], L["none_bills"])
    else:
        bills = lst([], L["no_bills"])
    mb = D.get("inbox") or dict(n=0)
    if mb["n"]:
        ki = "".join(f'<div class="kpi"><b>{v}</b><span>{esc(t)}</span></div>' for v, t in (
            (mb["need"], L["i_need"]), (mb["star"], L["i_star"]), (mb["week"], L["i_week"]), (mb["n"], L["i_all"])))
        inbox = f'<div class="kpis" style="margin-bottom:10px">{ki}</div>' + lst(
            [li(x["lvl"], esc(x["text"]), esc(x["sub"]), f'<span class="tag idle">{L["test"]}</span>' if x["test"] else "", x.get("k", "")) for x in mb["items"][:10]], L["none_inbox"])
    else:
        inbox = lst([], L["no_inbox"])
    pr_ = D.get("prospects") or dict(n=0)
    if pr_["n"]:
        kq = "".join(f'<div class="kpi"><b>{v}</b><span>{esc(t)}</span></div>' for v, t in ((pr_["new"], L["p_new"]), (pr_["top"], L["p_top"])))
        prosp = f'<div class="kpis" style="margin-bottom:10px">{kq}</div>' + lst(
            [li("ok" if x["p"] == 1 else "wait", link(x["url"], x["text"]), esc(x["sub"]), f'<span class="tag idle">{L["test"]}</span>' if x["test"] else "") for x in pr_["items"][:6]], L["none_prosp"])
    else:
        prosp = lst([], L["no_prosp"])
    wt = D.get("worktime")
    work = ""
    if wt:
        WL = worktime.texts(D["lang"])
        kw = "".join(f'<div class="kpi"><b>{v}</b><span>{esc(t)}</span></div>' for v, t in (
            (f'{wt["now"]}/{wt["team"]}' if wt["team"] else wt["now"], WL["k_now"]), (wt["today"], WL["k_today"]),
            (worktime.hnum(wt["month"] * 60), WL["k_month"]), (len([f for f in wt["flags"] if f["lvl"] == "warn"]), WL["k_flags"])))
        ppl = lst([li(x["st"], esc(x["name"]), esc(x["when"]) + (f' · <span class="tag {"warn" if x["far"] else "ok"}">📍 {esc(x["site"])}</span>' if x["site"] else ""),
                      f'<span class="act"><b>{esc(x["h"])}</b></span>') for x in wt["on"]], WL["none"])
        mrows = "".join(f'<tr><td>{esc(m["name"])}</td><td>{m["days"]}</td><td><b>{worktime.hnum(m["m"])}</b></td><td>{worktime.hnum(m["over"])}</td>'
                        f'<td>{worktime.hnum(m["night"])}</td><td>{worktime.hnum(m["wk"])}</td></tr>' for m in wt["mon"])
        mon = (f'<h4>{WL["month_head"]}</h4><div class="tw"><table class="tb"><tr><th></th><th>{WL["days"]}</th><th>{WL["hours"]}</th><th>{WL["over"]}</th>'
               f'<th>{WL["night"]}</th><th>{WL["weekend"]}</th></tr>{mrows}</table></div>') if mrows else ""
        fl = (f'<h4>⚠ {WL["k_flags"]}</h4>' + lst([li(f["lvl"], esc(f["name"]), esc(f["text"])) for f in wt["flags"]], "—")) if wt["flags"] else ""
        work = f'<div class="kpis" style="margin-bottom:10px">{kw}</div><div class="wt"><div>{ppl}</div><div>{mon}{fl}</div></div>'
    pl = D.get("place")
    if pl and work:
        dot = {"sent": "ok", "open": "wait", "declined": "idle", "timeout": "wait", "not_got": "idle"}   # 0.99.39: not_got — outside the shift
        work += (f'<h4>{esc(pl["head"])}</h4>' + lst([li(dot.get(x["st"], "idle"), esc(x["name"]) + (" 🔴" if x["urgent"] else ""), esc(x["when"]),
                                                      f'<span class="act">{esc(x["txt"])}</span>') for x in pl["rows"]], pl["none"])
                 + '<p class="sub">' + (f'<a href="http://localhost:{pl["port"]}/m/local?p=place" target="floktron-place">{esc(pl["ask"].format(n=pl["on"]))}</a> · ' if pl["port"] else "")
                 + f'{esc(pl["note"])}</p>')
    tch = D.get("chat")
    chat_html = ""
    if tch:
        url = f'http://localhost:{tch["port"]}/m/local'       # opens only from this very computer (channels_web.py)
        # 0.81.3: every page from the dashboard opens in a tab of its own name — a second press goes back to that tab, not a new one
        crow = lambda x: li("wait" if x["unread"] else "ok", f'<span data-cv="{esc(x["id"])}">{esc(x["title"])}</span>',   # 0.99.45: the desk puts fresh names in
                           esc(x["when"]), f'<span class="act"><b>{x["unread"]}</b></span>' if x["unread"] else "")
        grp = tch.get("groups") if isinstance(tch.get("groups"), list) else None
        if grp:                                           # 0.99.18: the crews' conversations — one line that opens on a press
            gnew = sum(int(x["unread"] or 0) for x in grp)
            chat_html = ((lst([crow(x) for x in tch.get("rest") or []], "") if tch.get("rest") else "")
                         + f'<details id="chat-groups" style="margin-top:6px"><summary style="cursor:pointer;font-weight:700;padding:6px 0">{esc(tch.get("groups_title") or "🏢")} ({len(grp)})'
                         + (f' <span class="act"><b>{gnew}</b></span>' if gnew else "") + f'</summary>{lst([crow(x) for x in grp], "")}</details>')
        else:
            chat_html = lst([crow(x) for x in (tch.get("rest") if grp is not None else tch["rows"])], tch["L"]["none"])
        chat_html = (chat_html
                     + f'<p class="sub"><a href="{url}" target="floktron-chat">{esc(tch["L"]["open"])}</a> · {esc(tch["L"]["note"])}</p>')
    sd, sites_html = D.get("sites"), ""
    if sd:                                               # 0.49: sites — names, stages, counters; never the text of an entry
        SL = sd["L"]
        sites_html = (f'<p style="margin:0 0 8px"><a href="http://localhost:{sd["port"]}/m/local?p=sitenew" target="floktron-sites" '   # 0.99.14: «add» at the top
                      f'style="display:inline-block;padding:8px 14px;border-radius:10px;background:#7c3aed;color:#fff;font-weight:700;text-decoration:none">{esc(SL.get("add") or "+")}</a></p>'
                      + lst([li("idle" if x["purged"] else "wait" if x["wait"] else "ok", esc(x["name"]),
                              esc(" · ".join(v for v in (x["stage"], (SL["until"] + " " + x["until"]) if x["until"] else "", SL["gone"] if x["purged"] else "") if v)),
                              f'<span class="act"><b>{x["n"]}</b> {esc(SL["entries"])}' + (f' · {x["wait"]} {esc(SL["wait"])}' if x["wait"] else "") + '</span>')
                           for x in sd["rows"][:12]], "—")
                      + f'<p class="sub"><a href="http://localhost:{sd["port"]}/m/local?p=sites" target="floktron-sites">{esc(SL["open"])}</a></p>')
    wkd, week_html = D.get("week"), ""
    if wkd:                                              # «🗓 My week»: who has which week and what waits — hours and statuses, never amounts
        WL = wkd["L"]
        cnt = " · ".join(f'{esc(WL[k])}: <b>{wkd["n"][k]}</b>' for k in ("sub", "pay") if wkd["n"][k])
        week_html = ((f'<p style="margin:0 0 8px">{cnt}</p>' if cnt else "")
                     + lst([li(x["lvl"], esc(x["name"]), esc(x["wk"] + " · " + x["st"]), f'<span class="act"><b>{esc(x["h"])}</b></span>') for x in wkd["rows"][:24]], "—")
                     + f'<p class="sub"><a href="http://localhost:{wkd["port"]}/m/local?p=week" target="floktron-week">{esc(WL["open"])}</a> · {esc(WL["note"])}</p>')
    pd, partners_html = D.get("partners"), ""
    if pd:                                               # 0.51: partners — linked companies, investor links, our open-data facts
        PL, PT_ = pd["L"], pd["T"]
        own = pd["own"]
        ownl = (f'{esc(PT_["st"].get(own.get("status", ""), "—"))}' + (f' · {esc(PT_["reg"])} {esc(own["registered"])}' if own.get("registered") else "")
                + f' · {esc(PT_["asof"].format(d=own.get("date", "—")))}') if own else esc(PT_["open_none"])
        bar = ""
        if pd["score"] is not None:
            bar = ('<span class="act" title="' + esc(PT_["score_note"]) + '">' + "".join("■" if i < pd["score"] else "□" for i in range(10)) + f' {pd["score"]}/10</span>')
        rows = [li("ok" if own.get("status") == "active" else "wait", esc(pd["name"] or "—") + f' · {esc(PT_["mine"])}', ownl, bar)]
        rows += [li("idle" if x["gone"] else "wait" if x["status"] == "terminated" else "ok", esc(x["name"]), esc(" · ".join(v for v in (x["industry"], PT_["gone"] if x["gone"] else PT_["seen"].format(d=x["seen"])) if v)),
                    f'<span class="act">{esc(PT_["st"].get(x["status"], ""))}</span>' if x["status"] else "") for x in pd["rows"][:12]]
        rows += [li("wait", "🔗 " + esc(v["label"]), esc(PT_["until"].format(d=v["until"]) + " · " + PT_["opened"].format(n=v["opens"]))) for v in pd["views"][:6]]
        partners_html = (lst(rows, "—") + f'<p class="sub">{esc(PL["linked"])}: {len([x for x in pd["rows"] if not x["gone"]])} · {esc(PL["links"])}: {len(pd["views"])}'
                         + (f' · {esc(PL["codes"])}: {pd["codes"]}' if pd["codes"] else "")
                         + f' · <a href="http://localhost:{pd["port"]}/m/local?p=partners" target="floktron-partners">{esc(PL["open"])}</a></p>')
    cx, conn_html = D.get("connections"), ""
    if cx:                                               # 0.59: connections — who may read what, until when
        CL = cx["L"]
        conn_html = lst([li("idle" if x["state"] == "off" else "bad" if x["state"] == "expired" else "wait" if x["warn"] or not x["areas"] else "ok",
                            esc(x["name"]),
                            esc(" · ".join(v for v in (CL["off"] if x["state"] == "off" else CL["exp"] if x["state"] == "expired" else CL["until"].format(d=x["until"]),
                                                      (CL["rights"] + ": " + ", ".join(x["areas"])) if x["areas"] else CL["none"]) if v)))
                         for x in cx["rows"][:12]]
                        + ([li("bad" if cx.get("q_stop") else "wait", esc(CL["q"]), esc(str(cx["q_wait"])
                               + (f' · {CL["q_stop"]}: {cx["q_stop"]}' if cx.get("q_stop") else "")))] if cx.get("q_wait") else []), "—")
    cm = D.get("cameras")
    cams_html = ""
    if cm:
        CL = cameras.texts(D["lang"])
        cards = ""
        for x in cm["cams"]:
            ph = (f'<img src="{esc(os.path.relpath(x["frame"], D.get("_outdir", DATA)))}" alt="{esc(x["name"])}" loading="lazy">' if x["frame"] else CAM_PH)
            ex = f'<span class="tag ex">{CL["demo"]}</span>' if x["demo"] else ""
            meta = " · ".join(v for v in (x["place"], CL["shot"].format(t=x["when"]) if x["when"] else "") if v)
            src = f'<span class="sub">{esc(CL["demo_note"].format(src=x["source"] or "—"))}</span>' if x["demo"] else ""
            go = f'<a class="go" href="{esc(x["url"])}" target="_blank" rel="noopener noreferrer">{CL["open_demo"] if x["demo"] else CL["open"]} ↗</a>' if x["url"] else ""
            ex = ex or f'<span class="tag {x["st"]}">● {esc(x["stx"])}</span>'
            cards += (f'<div class="cam"><div class="ph">{ph}{ex}</div>'
                      f'<div class="cb"><b>{esc(x["name"])}</b>{f"<span class=sub>{esc(meta)}</span>" if meta else ""}{src}{go}</div></div>')
        live = [x for x in cm["cams"] if not x["demo"]]
        kc = "".join(f'<div class="kpi"><b>{v}</b><span>{esc(t)}</span></div>' for v, t in (
            (f'{cm["on"]}/{len(live)}' if live else "—", CL["k_on"]), (cm["off"], CL["k_off"]), (cm["n"], CL["k_all"])))
        cams_html = (f'<div class="kpis" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px">{kc}</div>'
                     f'<div class="cams">{cards}</div>' if cm["cams"] else lst([], CL["none"])) + f'<p class="camnote">🛡 {CL["rule"]}</p>'
    mt = D.get("meetings")
    meets_html = ""
    if mt is not None:
        ML = meeting_links.texts(D["lang"])

        def mline(x):
            when = x["day"].strftime("%d.%m") + (" " + x["time"] if x["time"] else "")
            src = ML["from_mail"].format(w=x["frm"]) if x["frm"] else ML["cal"] if x["src"] == "calendar" else ML["mail"]
            sub_ = " · ".join(v for v in (when, x["svc"], src, ML["nodate"] if x["nodate"] else "") if v)
            if x["warn"]:
                body = f'<span class="mwarn">⚠ {esc(ML["warn"].format(svc=x["warn"].get("svc", "?"), real=x["warn"].get("real", "?")))}</span>'
            else:
                ex = x["extra"] or {}
                idc = " · ".join(v for v in ((f'{ML["mid"]} {ex["mid"]}' if ex.get("mid") else ""), (f'{ML["code"]} {ex["code"]}' if ex.get("code") else "")) if v)
                body = meet_link(x["url"]) + (f'<span class="sub">{esc(idc)}</span>' if idc else "")
            dot = "bad" if x["warn"] else "warn" if x["days"] <= 0 else "wait"
            return (f'<li><span class="dot {dot}"></span><span class="t"><b>🎥 {esc(x["title"])}</b>'
                    f'<span class="sub">{esc(sub_)}</span>{body}</span></li>')
        meets_html = lst([mline(x) for x in mt["items"][:10]], ML["none"] if mt.get("on") else ML["off"]) + \
            f'<p class="camnote">🛡 {esc(ML["rule"])}</p>'
    def zoom(a):
        """0.56: a supply chain signal opens — the whole text, the sources, the link, more news, 14 days of this object."""
        go = lambda u, t: f'<a href="{esc(u)}" target="_blank" rel="noopener noreferrer">{esc(t)} ↗</a>' if u else ""  # noqa: E731
        hist = "".join(f'<li><b>{esc(h["d"])} {esc(h["st"])}</b> {esc(h["text"])} {go(h["url"], "")}</li>' for h in a.get("hist", []))
        full = a.get("full") or a["text"]
        short = full if len(full) <= 110 else full[:105].rsplit(" ", 1)[0] + "…"
        return (f'<li><span class="dot {"bad" if a["st"] == "🔴" else "warn"}"></span><span class="t"><b>{esc(a["obj"])}</b>'
                f'<details class="zoom"><summary data-more="{esc(L["z_more"])}" data-less="{esc(L["z_less"])}"><span>{esc(short)}</span></summary>'
                f'<p>{esc(full)}</p>' + (f'<p class="src">{L["z_src"]}: {esc(a["src"])}</p>' if a.get("src") else "")
                + f'<p class="lnk">{go(a.get("url"), L["z_open"])}{go(a.get("more"), L["z_search"])}</p>'
                + (f'<p class="src">{esc(L["z_before"].format(id=a.get("id", "")))}:</p><ul class="hist">{hist}</ul>' if hist else f'<p class="src">{L["z_none"]}</p>')
                + '</details></span></li>')

    def chain_all(rows):
        if not rows:
            return ""
        pc = lambda v: f"{v:+.2f} %" if isinstance(v, (int, float)) else esc(v or "")  # noqa: E731
        tr_ = "".join(f'<tr><td>{esc(r["st"])}</td><td>' + (f'<a href="{esc(r["url"])}" target="_blank" rel="noopener noreferrer">{esc(r["obj"])}</a>' if r["url"] else esc(r["obj"]))
                      + f'</td><td class="num">{esc(r["val"])} {esc(r["unit"])}</td><td class="num">{pc(r["dd"])}</td><td class="num">{pc(r["d5"])}</td></tr>' for r in rows)
        return (f'<details class="zoom all"><summary>{esc(L["z_all"].format(n=len(rows)))}</summary><table class="ct"><tr><th></th><th>{L["z_obj"]}</th>'
                f'<th>{L["z_val"]}</th><th>{L["z_dd"]}</th><th>{L["z_d5"]}</th></tr>{tr_}</table><p class="src">{L["z_note"]}</p></details>')

    ch = D["chain"]
    chain = (f'<div class="chips" style="margin-bottom:8px"><span class="chip ok">🟢 {ch["g"]}</span><span class="chip warn">🟡 {ch["y"]}</span>'
             f'<span class="chip bad">🔴 {ch["r"]}</span><span class="sub">{esc(ch["date"])}</span></div>'
             + lst([zoom(a) for a in ch.get("alerts", [])], L["none_chain"]) + chain_all(ch.get("all") or []))
    nxt = lst([li("warn" if x["days"] <= 3 else "wait", link(x["url"], x["title"]),
                  L["today"] if x["days"] == 0 else L["tomorrow"] if x["days"] == 1 else L["days"].format(d=x["days"]) + " · " + x["t"]) for x in D["next"]], L["none_next"])
    return _card_ids(f"""<!DOCTYPE html><html lang="{D['lang']}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="900"><meta name="robots" content="noindex"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; media-src 'self' file:; img-src 'self' data: file:">
<link rel="icon" href="{FAVICON}"><title>FLOKTRON · {esc(D['org'])}</title><style>{css}</style></head><body>
<header><div class="top"><div class="logo">{MARK}</div><div><h1>FLOKTRON · {L['title']}</h1><small>{esc(D['org'])}</small></div><div class="upd">{L['upd']}<br><b>{esc(D['updated'])}</b></div></div></header>
<main>{update_bar(D, L)}{core_bar(D)}<section class="hero">{ring}<div><h2>{head}</h2><p>{sub}</p><div class="chips">{chips}</div>{audio}</div></section><div class="grid">
<div data-c="att" class="card w8"><h3>⚡ {L['att']}</h3>{lst([li(a['lvl'], golink(a, esc(a['text'])), meet_link(a['link']) if a.get('link') else '', f'<span class=act>{esc(a["act"])}</span>' if a['act'] else '', a.get('k', '')) for a in att[:8]], L['none_att'])}</div>
<div data-c="next" class="card w4"><h3>📅 {L['next']}</h3>{nxt}</div>
{f'<div data-c="meetings" class="card w12" id="meetings"><h3>🎥 {meeting_links.texts(D["lang"])["title"]}</h3>{meets_html}</div>' if meets_html else ''}
<div data-c="kpis" class="card w12"><div class="kpis">{kp}</div></div>
{f'<div data-c="cameras" class="card w12" id="cameras"><h3>📹 {cameras.texts(D["lang"])["title"]}</h3>{cams_html}</div>' if cams_html else ''}
{f'<div data-c="chat" class="card w12" id="chat"><h3>{esc(tch["L"]["title"])}</h3>{chat_html}</div>' if chat_html else ''}
{f'<div data-c="work" class="card w12"><h3>⏱ {worktime.texts(D["lang"])["title"]}</h3>{work}</div>' if work else ''}
{f'<div data-c="week" class="card w12"><h3>🗓 {esc(wkd["L"]["title"])}</h3>{week_html}</div>' if week_html else ''}
{f'<div data-c="sites" class="card w12" id="sites"><h3>🏗 {esc(sd["L"]["title"])}</h3>{sites_html}</div>' if sites_html else ''}
{f'<div data-c="connections" class="card w12" id="connections"><h3>🔌 {esc(cx["L"]["title"])}</h3>{conn_html}</div>' if conn_html else ''}
{f'<div data-c="partners" class="card w12" id="partners"><h3>🤝 {esc(pd["L"]["title"])}</h3>{partners_html}</div>' if partners_html else ''}
<div data-c="rays" class="card w12"><h3>🧭 {L['rays']}</h3><div class="rays">{rays}</div>{raydets}</div>
<div data-c="tasks" class="card"><h3>✅ {L['tasks']}</h3>{lst([li('bad' if t['over'] else 'wait', esc(t['text']), esc(t['ray'] + ' · ' + t['st'] + (' · ' + L['due'] + ' ' + t['due'] if t['due'] else '')), '', 'task:' + t['id']) for t in D['tasks']], L['none_tasks'])}{f'<p class=sub>{L["hidden"].format(n=D["tasks_test"])}</p>' if D['tasks_test'] else ''}</div>
<div data-c="bills" class="card w12"><h3>🧾 {L['bills']}</h3>{bills}</div>
<div data-c="inbox" class="card w12"><h3>📥 {L['inbox']}</h3>{inbox}</div>
<div data-c="prosp" class="card w12"><h3>🔎 {L['prosp']}</h3>{prosp}</div>
<div data-c="answers" class="card"><h3>📊 {L['answers']}</h3><div class="bars">{bars}</div><div class="legend"><span><i style="background:var(--okc)"></i>{L['ok_l']}</span><span><i style="background:#d69e2e"></i>{L['bad_l']}</span></div></div>
<div data-c="voice" class="card"><h3>🎙 {L['voice']}</h3>{lst([li('wait' if v['new'] else 'idle', esc(v['who'] + ' · ' + v['d']), esc(v['text'])) for v in D['voice']], L['none_voice'])}</div>
<div data-c="posts" class="card"><h3>📣 {L['posts']}</h3>{lst([li('wait', esc(p['plat']), esc(p['text'])) for p in D['posts']], L['none_posts'])}</div>
<div data-c="radar" class="card"><h3>📡 {L['radar']}</h3>{lst([li('wait', link(s['url'], s['title']), esc(s['src'])) for s in D['signals']], L['none_sig'])}</div>
<div data-c="chain" class="card"><h3>🚚 {L['chain']}</h3>{chain}</div>
{notes.card_html(D["lang"])}
{addons_html(D, li, lst)}
<div data-c="sys" class="card w12"><h3>🩺 {L['sys']}</h3>{sys_blocks}</div>
</div><footer>FLOKTRON · {L['foot']}</footer></main></body></html>""")


def brief(cfg, D, now=None):
    """For the manager's own page (scripts/channels_web.py, docs/CHANNELS.md): «needs your attention» as kind + count only.
    The page can be opened from outside the office, so no task text, name, company or amount goes into this file."""
    import channels
    if not channels.enabled(cfg):
        return None
    cats = {}
    for a in D.get("attention") or []:
        if a.get("lvl") not in ("bad", "warn"):
            continue
        x = cats.setdefault(a.get("cat") or "other", dict(cat=a.get("cat") or "other", n=0, lvl="warn"))
        x["n"] += 1
        if a["lvl"] == "bad":
            x["lvl"] = "bad"
    d = dict(updated=(now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M"),
             cats=sorted(cats.values(), key=lambda x: (x["lvl"] != "bad", -x["n"], x["cat"])))
    path = channels.paths(cfg)["brief"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    durable.replace(tmp, path)
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON dashboard")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--out", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    cfg = load_cfg(a.config)
    D = collect(cfg, a.data)
    if a.json:
        print(json.dumps(D, ensure_ascii=False, indent=1, default=str))
        return 0
    brief(cfg, D)
    out = a.out or os.path.join(a.data, "dashboard.html")
    D["_outdir"] = os.path.dirname(os.path.abspath(out))
    os.makedirs(D["_outdir"], exist_ok=True)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(render(D, cfg.get("colors")))
    durable.replace(tmp, out)
    print(f"dashboard: {out} · {D['score']['ok']}/{D['score']['n']} · attention {len(D['attention'])}")
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
