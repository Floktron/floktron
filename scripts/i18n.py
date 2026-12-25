# -*- coding: utf-8 -*-
"""FLOKTRON · texts of the messages. Add a language by copying the "en" block.
Tone: polite and businesslike — tasks are clear, no orders, not chummy."""

TEXTS = {
    "en": dict(
        hello="Good morning, {o}! Here are today's tasks:",
        due="due", letter="message",
        confirm="By 09:00 please confirm whether today works:",
        evening="At the end of the day:",
        note="Please keep the subject line — FLOKTRON recognises the answer by it. The whole conversation stays in one thread.",
        ans="Simply reply to this message (keep the subject line):\n• «+» or «accepted» — the tasks are taken;\n• a question — just write it;\n• «not today» and the reason.",
        eans="In the evening — a reply to this message as well, one line per task, e.g. «1 + agreed on Friday» or «2 - could not reach them».",
        vans="Reply to this message, one line per task — «1 +» (done) or «1 -» (did not work out), a few words if you like.",
        subject="[{c} · {n}] {d} — tasks: {k}",
        e_hello="Good evening, {o}! How did today go? Tasks still open:",
        e_subject="[{c} · {n}] {d} — evening",
        cal_title="Today in your calendar:",
        cal_file="The due dates of these tasks are attached as a calendar file (.ics) — one tap adds them to your calendar.",
    ),
    "lv": dict(
        hello="Labrīt, {o}! Šodienai sagatavoti šādi uzdevumi:",
        due="termiņš", letter="vēstule",
        confirm="Līdz 9:00 būtu labi saņemt apstiprinājumu, vai šodien sanāks:",
        evening="Dienas beigās:",
        note="Lūdzu, nemainiet tēmu — pēc tās FLOKTRON atpazīst atbildi. Visa sarakste paliek vienā pavedienā.",
        ans="Vienkārši atbildiet uz šo vēstuli (tēmu nemainiet):\n• «+» vai «pieņemu» — uzdevumi pieņemti;\n• ir jautājums — vienkārši uzrakstiet to;\n• «nesanāks» un iemesls.",
        eans="Vakarā — arī ar atbildi uz šo vēstuli: katram uzdevumam rinda, piemēram, «1 + norunājām uz piektdienu» vai «2 - nesazvanīju».",
        vans="Atbildiet uz šo vēstuli: katram uzdevumam rinda — «1 +» (izdevās) vai «1 -» (neizdevās), ja vēlaties — pāris vārdu.",
        subject="[{c} · {n}] {d} — uzdevumi: {k}",
        e_hello="Labvakar, {o}! Kā šodien gāja? Vēl atvērtie uzdevumi:",
        e_subject="[{c} · {n}] {d} — vakars",
        cal_title="Šodien kalendārā:",
        cal_file="Šo uzdevumu termiņi pievienoti kā kalendāra fails (.ics) — ar vienu pieskārienu tos var ielikt savā kalendārā.",
    ),
    "ru": dict(
        hello="Доброе утро, {o}! На сегодня подготовлены такие задачи:",
        due="срок", letter="письмо",
        confirm="До 09:00 будет удобно получить подтверждение, получится ли сегодня:",
        evening="В конце дня:",
        note="Тему письма лучше не менять — по ней FLOKTRON узнаёт ответ. Вся переписка остаётся в одной ветке.",
        ans="Просто ответьте на это письмо (тему не меняйте):\n• «+» или «принимаю» — задачи взяты в работу;\n• есть вопрос — просто напишите его;\n• «не получится» и причина.",
        eans="Вечером — тоже ответом на это письмо: по строке на задачу, например «1 + договорились на пятницу» или «2 - не дозвонился».",
        vans="Ответьте на это письмо: по строке на задачу — «1 +» (сделано) или «1 -» (не получилось), по желанию — пара слов.",
        subject="[{c} · {n}] {d} — задач: {k}",
        e_hello="Добрый вечер, {o}! Как прошёл день? Ещё открытые задачи:",
        e_subject="[{c} · {n}] {d} — вечер",
        cal_title="Сегодня в календаре:",
        cal_file="Сроки этих задач приложены файлом календаря (.ics) — одно касание, и они в вашем календаре.",
    ),
}


def texts(lang):
    return TEXTS.get(str(lang or "en").strip().lower(), TEXTS["en"])
