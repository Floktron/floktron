# -*- coding: utf-8 -*-
"""FLOKTRON · texts of the messages. Add a language by copying the "en" block.
Tone: polite and businesslike — tasks are clear, no orders, not chummy."""

TEXTS = {
    "en": dict(
        hello="Good morning, {o}! Today's tasks:",
        due="due", letter="message",
        confirm="Confirmation by 09:00:",
        evening="At the end of the day:",
        note="FLOKTRON recognises the answer by the subject line.",
        ans="Reply to this message, the subject line unchanged:\n• «+» or «accepted»: the tasks are taken;\n• a question in your own words;\n• «not today» and the reason.",
        eans="In the evening — a reply to this message as well, one line per task, e.g. «1 + agreed on Friday» or «2 - could not reach them».",
        vans="Reply to this message, one line per task — «1 +» (done) or «1 -» (did not work out), a few words if you like.",
        subject="[{c} · {n}] {d} — tasks: {k}",
        e_hello="Good evening, {o}! Open tasks:",
        e_subject="[{c} · {n}] {d} — evening",
        cal_title="Today in your calendar:",
        cal_file="Due dates of the tasks: calendar file (.ics) attached.",
    ),
    "lv": dict(
        hello="Labrīt, {o}! Šodienas uzdevumi:",
        due="termiņš", letter="vēstule",
        confirm="Apstiprinājums līdz 9:00:",
        evening="Dienas beigās:",
        note="Pēc temata FLOKTRON atpazīst atbildi.",
        ans="Atbilde uz šo vēstuli, temats bez izmaiņām:\n• «+» vai «pieņemu»: uzdevumi pieņemti;\n• jautājums saviem vārdiem;\n• «nesanāks» un iemesls.",
        eans="Vakarā — arī ar atbildi uz šo vēstuli: katram uzdevumam rinda, piemēram, «1 + norunājām uz piektdienu» vai «2 - nesazvanīju».",
        vans="Atbildiet uz šo vēstuli: katram uzdevumam rinda — «1 +» (izdevās) vai «1 -» (neizdevās), ja vēlaties — pāris vārdu.",
        subject="[{c} · {n}] {d} — uzdevumi: {k}",
        e_hello="Labvakar, {o}! Atvērtie uzdevumi:",
        e_subject="[{c} · {n}] {d} — vakars",
        cal_title="Šodien kalendārā:",
        cal_file="Uzdevumu termiņi: kalendāra fails (.ics) pielikumā.",
    ),
    "ru": dict(
        hello="Доброе утро, {o}! Задачи на сегодня:",
        due="срок", letter="письмо",
        confirm="Подтверждение до 09:00:",
        evening="В конце дня:",
        note="По теме письма FLOKTRON узнаёт ответ.",
        ans="Ответ на это письмо, тема без изменений:\n• «+» или «принимаю»: задачи взяты в работу;\n• вопрос своими словами;\n• «не получится» и причина.",
        eans="Вечером — тоже ответом на это письмо: по строке на задачу, например «1 + договорились на пятницу» или «2 - не дозвонился».",
        vans="Ответьте на это письмо: по строке на задачу — «1 +» (сделано) или «1 -» (не получилось), по желанию — пара слов.",
        subject="[{c} · {n}] {d} — задач: {k}",
        e_hello="Добрый вечер, {o}! Открытые задачи:",
        e_subject="[{c} · {n}] {d} — вечер",
        cal_title="Сегодня в календаре:",
        cal_file="Сроки задач: файл календаря (.ics) во вложении.",
    ),
}


def texts(lang):
    return TEXTS.get(str(lang or "en").strip().lower(), TEXTS["en"])
