# -*- coding: utf-8 -*-
"""FLOKTRON · week.py — «🗓 My week»: each member sees their own work week the way the manager sees it.

What a member sees on /m/week (their own page, the same data the manager sees):
  • every shift of the week from the work-time record (scripts/worktime.py): start, end, pause, worked hours;
  • a manager's correction of a day — what it is now and why (the original mark stays in the log);
  • the lunch break taken off by the contract (worktime.lunch_min after worktime.lunch_after_h hours without
    the member's own pause — off by default);
  • «➕ extra hours» a crew lead / the manager added for extra work, with the reason — a line of their own, never
    mixed into the worked hours;
  • the week: not submitted → «📤 submitted» (the member) → «✅ approved» / «↩ returned» (lead / manager);
    changed after approval → back to «waiting for a check»;
  • pay: an approved week «⏳ waiting for pay» → «💶 paid DD.MM» (the accountant or the manager ticks it).
    No amounts, rates or taxes are kept here: FLOKTRON is a time record, not a payroll;
  • «💬 explain a day»: the member's own note to a day (the road between sites, why 10 h instead of 8) — the lead sees it;
  • «📚 My year»: every week of the year stays — hours, what is approved, what is paid, which receipts still wait;
  • the open page refreshes its content by itself (every 20 s while it is visible and nothing is being typed) — no reload;
  • receipts the member paid themselves: photo / pdf → «waiting for a check» → «✅ accepted — waiting for
    reimbursement» → «💶 reimbursed DD.MM» or «⛔ not accepted» with the reason;
  • «🏦 Receipt lost»: the bank's PDF of ONE payment instead of the receipt (scripts/lost_receipt.py). FLOKTRON looks for
    the receipt itself among the company's documents and marks a payment handed in twice or paid by the company card.
    Without a found receipt it does not go on to the accountant;
  • the accountant / the manager may reimburse a part, with the reason (personal things bought at the till are not);
  • after «reimbursed» the member ticks «✅ The money came» or «❓ It did not» — a question can be opened at any time and
    the receipt waits for the accountant again. The bank's confirmation is deleted 30 days after «the money came»;
    the line (date, amount, status) stays. Ordinary receipts are company records and are never deleted here;
  • a short notification at every step — to the person who has to act next (one fixed line, no names, hours or amounts).

Who does what: nobody approves, corrects or adds hours to themselves. A lead — the people who report to them
(reports_to, up the chain), the manager — everyone. «Paid» and «reimbursed» — the accountant or the manager.
Every step is one line in data/week.jsonl (append-only). Receipts: data/receipts/ (0600, EXIF removed).
Off by default: worktime.week: true (and worktime.enabled, channels on).
"""
import datetime
import hashlib
import html
import json
import os
import re
import secrets
import threading
import time
import urllib.parse

import channels as C
import lost_receipt as LR
import worktime as W

RX_WK = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RX_ID = re.compile(r"^[0-9a-f]{16}$")
CATS = ("tools", "fuel", "material", "clothes", "other")
MAX_MB = 8
_L = threading.Lock()

TX = {
    "en": dict(title="⏱ Hours and receipts", note_b="💬 Explain a day", note_ph="e.g. drove between three sites, 2 h on the road", note_send="Save the note", note_ok="Note saved ✓", note_l="💬 {x}", yr="📚 My year", yr_h="📚 Year {y}",
               yr_tot="Hours {t} · weeks waiting for a check {a} · waiting for pay {p} · receipts not closed {e}", yr_none="No weeks with marks this year.", yr_keep="Your weeks and receipts stay here — you can come back to any week of the year.",
               team="Team week", back="← Today", prev="← prev.", next="next →", me="🗓 My week", tm="👷 Team week",
               sub="📤 Submit the week", sub_ok="Week submitted ✓", appr="✅ Approve", ret="↩ Return", ret_ask="What is wrong? (the member sees it)",
               paid="💶 Paid", unpaid="↺ Not paid", paid_ok="Marked: paid", fix="✏️ Correct a day", fix_why="Reason (the member sees it)",
               bonus="➕ Extra hours", bonus_why="For what (the member sees it)", rm="✖ remove", rm_ask="Why remove?",
               st=dict(draft="not submitted", sub="⏳ submitted — waiting for a check", ok="✅ approved", ret="↩ returned", chg="✏️ changed after approval — waiting for a check"),
               pay=dict(none="", wait="⏳ waiting for pay", paid="💶 paid {d}"),
               day=["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], worked="worked", lunch="🍽 lunch −{m}", fixed="✏️ corrected: {why}", noend="⚠️ no end mark — the lead corrects it",
               open="⏱ still on", total="Worked {w} · extra {b} · total {t}", over="over the norm {o} (norm {n})", nothing="No marks this week.",
               bonus_l="➕ {h} · {d} · {why} ({by})", exp_h="🧾 Receipts", exp_new="🧾 I paid myself — add a receipt", exp_send="Send the receipt",
               exp_sum="amount, € (may stay empty)", exp_note="what was bought (short)", exp_obj="site", exp_hint="The receipt goes to the lead and then to the accountant. Write the amount here, not in the chat.",
               cats=dict(tools="tools", fuel="fuel", material="material", clothes="gloves and work clothes", other="other"),
               ex=dict(new="⏳ waiting for a check", ok="✅ accepted — waiting for reimbursement", paid="💶 reimbursed {d}", no="⛔ not accepted: {why}"),
               ex_ok="✅ Accept", ex_no="⛔ Not accepted", ex_paid="💶 Reimbursed", file="receipt", who_ret="↩ returned: {why}",
               note="The record is kept for pay: marks, corrections with a reason, receipts. It is kept on the company's computer. Something wrong — «↩» is not needed: write to your lead in the chat.",
               e_self="Your own hours are corrected and approved by your lead or the manager.", e_right="Not yours to change.", e_bad="Not understood.", e_type="Only a photo (JPEG/PNG) or a PDF.",
               e_big="The file is bigger than {n} MB.", e_min="From 15 minutes to 8 hours, in steps of 15 minutes.", e_why="Write the reason.", e_time="Time as HH:MM.", e_done="Done already.",
               people="People", w_sub="waiting for a check", w_exp="receipts to check", w_pay="waiting for pay", w_reimb="to reimburse",
               start="start", end="end", tg="⏱ Hours and receipts {a}–{b}: {w} worked{bo} · {st}{pay}{ex}", tg_bo=" + {b} extra", tg_ex=" · receipts waiting: {n}", tg_more="More: {u}"),
    "ru": dict(title="⏱ Часы и чеки", note_b="💬 Пояснить день", note_ph="напр.: ездил между тремя объектами, 2 ч в дороге", note_send="Сохранить пояснение", note_ok="Пояснение сохранено ✓", note_l="💬 {x}", yr="📚 Мой год", yr_h="📚 Год {y}",
               yr_tot="Часов {t} · недель ждут проверки {a} · ждут оплаты {p} · чеков не закрыто {e}", yr_none="В этом году недель с отметками нет.", yr_keep="Твои недели и чеки остаются здесь — к любой неделе года можно вернуться.",
               team="Неделя бригады", back="← Сегодня", prev="← пред.", next="след. →", me="🗓 Моя неделя", tm="👷 Неделя бригады",
               sub="📤 Подать неделю", sub_ok="Неделя подана ✓", appr="✅ Принять", ret="↩ Вернуть", ret_ask="Что не так? (участник увидит)",
               paid="💶 Выплачено", unpaid="↺ Не выплачено", paid_ok="Отмечено: выплачено", fix="✏️ Исправить день", fix_why="Причина (участник увидит)",
               bonus="➕ Доп. часы", bonus_why="За что (участник увидит)", rm="✖ убрать", rm_ask="Почему убрать?",
               st=dict(draft="не подана", sub="⏳ подана — ждёт проверки", ok="✅ принята", ret="↩ возвращена", chg="✏️ изменена после принятия — ждёт проверки"),
               pay=dict(none="", wait="⏳ ждёт оплаты", paid="💶 выплачено {d}"),
               day=["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"], worked="отработано", lunch="🍽 обед −{m}", fixed="✏️ исправлено: {why}", noend="⚠️ нет отметки ухода — исправит бригадир",
               open="⏱ идёт", total="Отработано {w} · доп. часы {b} · к учёту {t}", over="сверх нормы {o} (норма {n})", nothing="Отметок за эту неделю нет.",
               bonus_l="➕ {h} · {d} · {why} ({by})", exp_h="🧾 Чеки", exp_new="🧾 Заплатил сам — добавить чек", exp_send="Отправить чек",
               exp_sum="сумма, € (можно пусто)", exp_note="что купил (коротко)", exp_obj="объект", exp_hint="Чек уходит бригадиру, потом бухгалтеру. Сумму пишем здесь, а не в чат.",
               cats=dict(tools="инструмент", fuel="топливо", material="материал", clothes="перчатки и спецодежда", other="другое"),
               ex=dict(new="⏳ ждёт проверки", ok="✅ принят — ждёт возмещения", paid="💶 возмещено {d}", no="⛔ не принят: {why}"),
               ex_ok="✅ Принять", ex_no="⛔ Не принят", ex_paid="💶 Возмещено", file="чек", who_ret="↩ возвращена: {why}",
               note="Учёт ведётся для оплаты: отметки, правки с причиной, чеки. Хранится на компьютере фирмы. Что-то не так — напиши бригадиру в «Связи».",
               e_self="Свои часы исправляет и принимает бригадир или управляющий.", e_right="Это не в твоих правах.", e_bad="Не понял запрос.", e_type="Только фото (JPEG/PNG) или PDF.",
               e_big="Файл больше {n} МБ.", e_min="От 15 минут до 8 часов, шаг 15 минут.", e_why="Напиши причину.", e_time="Время в виде ЧЧ:ММ.", e_done="Уже сделано.",
               people="Люди", w_sub="ждут проверки", w_exp="чеков проверить", w_pay="ждут оплаты", w_reimb="к возмещению",
               start="начало", end="конец", tg="⏱ Часы и чеки {a}–{b}: отработано {w}{bo} · {st}{pay}{ex}", tg_bo=" + доп. {b}", tg_ex=" · чеков ждёт: {n}", tg_more="Подробно: {u}"),
    "lv": dict(title="⏱ Stundas un čeki", note_b="💬 Paskaidrot dienu", note_ph="piem.: braucu starp trim objektiem, 2 st. ceļā", note_send="Saglabāt paskaidrojumu", note_ok="Paskaidrojums saglabāts ✓", note_l="💬 {x}", yr="📚 Mans gads", yr_h="📚 Gads {y}",
               yr_tot="Stundas {t} · nedēļas gaida pārbaudi {a} · gaida izmaksu {p} · čeki nav slēgti {e}", yr_none="Šajā gadā nedēļu ar atzīmēm nav.", yr_keep="Tavas nedēļas un čeki paliek šeit — pie jebkuras gada nedēļas var atgriezties.",
               team="Brigādes nedēļa", back="← Šodien", prev="← iepr.", next="nāk. →", me="🗓 Mana nedēļa", tm="👷 Brigādes nedēļa",
               sub="📤 Iesniegt nedēļu", sub_ok="Nedēļa iesniegta ✓", appr="✅ Apstiprināt", ret="↩ Atgriezt", ret_ask="Kas nav pareizi? (dalībnieks redzēs)",
               paid="💶 Izmaksāts", unpaid="↺ Nav izmaksāts", paid_ok="Atzīmēts: izmaksāts", fix="✏️ Labot dienu", fix_why="Iemesls (dalībnieks redzēs)",
               bonus="➕ Papildu stundas", bonus_why="Par ko (dalībnieks redzēs)", rm="✖ noņemt", rm_ask="Kāpēc noņemt?",
               st=dict(draft="nav iesniegta", sub="⏳ iesniegta — gaida pārbaudi", ok="✅ apstiprināta", ret="↩ atgriezta", chg="✏️ mainīta pēc apstiprināšanas — gaida pārbaudi"),
               pay=dict(none="", wait="⏳ gaida izmaksu", paid="💶 izmaksāts {d}"),
               day=["P", "O", "T", "C", "Pk", "S", "Sv"], worked="nostrādāts", lunch="🍽 pusdienas −{m}", fixed="✏️ labots: {why}", noend="⚠️ nav beigu atzīmes — labos brigadieris",
               open="⏱ notiek", total="Nostrādāts {w} · papildu {b} · kopā {t}", over="virs normas {o} (norma {n})", nothing="Šajā nedēļā atzīmju nav.",
               bonus_l="➕ {h} · {d} · {why} ({by})", exp_h="🧾 Čeki", exp_new="🧾 Samaksāju pats — pievienot čeku", exp_send="Nosūtīt čeku",
               exp_sum="summa, € (var būt tukša)", exp_note="ko nopirku (īsi)", exp_obj="objekts", exp_hint="Čeks aiziet brigadierim, tad grāmatvedim. Summu raksti šeit, nevis čatā.",
               cats=dict(tools="instruments", fuel="degviela", material="materiāls", clothes="cimdi un darba apģērbs", other="cits"),
               ex=dict(new="⏳ gaida pārbaudi", ok="✅ pieņemts — gaida atmaksu", paid="💶 atmaksāts {d}", no="⛔ nav pieņemts: {why}"),
               ex_ok="✅ Pieņemt", ex_no="⛔ Nav pieņemts", ex_paid="💶 Atmaksāts", file="čeks", who_ret="↩ atgriezta: {why}",
               note="Uzskaite tiek veikta samaksai: atzīmes, labojumi ar iemeslu, čeki. Glabājas uzņēmuma datorā. Kaut kas nav pareizi — raksti brigadierim čatā.",
               e_self="Savas stundas labo un apstiprina brigadieris vai vadītājs.", e_right="Tas nav tavās tiesībās.", e_bad="Pieprasījums nav saprasts.", e_type="Tikai foto (JPEG/PNG) vai PDF.",
               e_big="Fails ir lielāks par {n} MB.", e_min="No 15 minūtēm līdz 8 stundām, solis 15 minūtes.", e_why="Uzraksti iemeslu.", e_time="Laiks formā HH:MM.", e_done="Jau izdarīts.",
               people="Cilvēki", w_sub="gaida pārbaudi", w_exp="čeki pārbaudei", w_pay="gaida izmaksu", w_reimb="jāatmaksā",
               start="sākums", end="beigas", tg="⏱ Stundas un čeki {a}–{b}: nostrādāts {w}{bo} · {st}{pay}{ex}", tg_bo=" + papildu {b}", tg_ex=" · čeki gaida: {n}", tg_more="Sīkāk: {u}"),
}


TX3 = {   # 0.99.90: the receipt form — nothing chosen for the member, the manager's own path, a button of our own for the photo
    "en": dict(cat0="— what kind of expense —", nocat="Choose the kind of expense", pick="📷 Photograph the receipt", pick2="📎 Choose the statement (PDF or photo)", date_l="Date of the receipt",
               exp_hint_m="Your receipt goes straight to the accountant. Write the amount here, not in the chat."),
    "ru": dict(cat0="— вид расхода —", nocat="Выберите вид расхода", pick="📷 Сфотографировать чек", pick2="📎 Выбрать выписку (PDF или фото)", date_l="Дата чека",
               exp_hint_m="Ваш чек уходит сразу бухгалтеру. Сумму пишем здесь, а не в чат."),
    "lv": dict(cat0="— izdevuma veids —", nocat="Izvēlieties izdevuma veidu", pick="📷 Nofotografēt čeku", pick2="📎 Izvēlēties izrakstu (PDF vai foto)", date_l="Čeka datums",
               exp_hint_m="Jūsu čeks uzreiz aiziet grāmatvedim. Summu raksti šeit, nevis čatā."),
}
TX4 = {   # the first page «Hours and receipts»: tiles, one thing behind each
    "en": dict(hub="⏱ Hours and receipts", hub_back="← Hours and receipts", h_t="⏱ My hours", h_week="this week {t}", h_off="work time is off",
               c_t="🧾 My receipts", c_n="in progress: {n}", c_0="hand in a receipt", th_t="👷 Hours of the crew", th_n="weeks to check: {n}", th_p="weeks to pay: {n}", th_0="nothing waits",
               tc_t="🧾 Receipts to check", tc_n="to check: {n} · to reimburse: {m}", y_t="📚 My year", y_s="weeks, pay, receipts",
               off_m="Your work time is off. To switch it on: «Team» → «People» → your line → «⏱ Switch work time on». Then the Start / Pause / End card appears on the «Today» page.",
               off_w="Work time is not kept for you. The manager switches it on in «Team». Receipts are handed in without it.", off_go="👥 Open «Team»",
               h_where="Start / Pause / End are on the «Today» page."),
    "ru": dict(hub="⏱ Часы и чеки", hub_back="← Часы и чеки", h_t="⏱ Мои часы", h_week="эта неделя {t}", h_off="учёт времени выключен",
               c_t="🧾 Мои чеки", c_n="в работе: {n}", c_0="подать чек", th_t="👷 Часы бригады", th_n="недель на проверку: {n}", th_p="недель ждут оплаты: {n}", th_0="ничего не ждёт",
               tc_t="🧾 Чеки на проверку", tc_n="проверить: {n} · возместить: {m}", y_t="📚 Мой год", y_s="недели, оплата, чеки",
               off_m="Учёт времени у вас выключен. Включить: «Команда» → «Люди» → ваша строка → «⏱ Включить учёт времени». После этого на странице «Сегодня» появится карточка Начал / Пауза / Закончил.",
               off_w="Учёт времени для вас не ведётся. Его включает управляющий в «Команде». Чеки подаются и без него.", off_go="👥 Открыть «Команду»",
               h_where="Кнопки Начал / Пауза / Закончил находятся на странице «Сегодня»."),
    "lv": dict(hub="⏱ Stundas un čeki", hub_back="← Stundas un čeki", h_t="⏱ Manas stundas", h_week="šī nedēļa {t}", h_off="darba laika uzskaite izslēgta",
               c_t="🧾 Mani čeki", c_n="apstrādē: {n}", c_0="iesniegt čeku", th_t="👷 Brigādes stundas", th_n="nedēļas pārbaudei: {n}", th_p="nedēļas gaida izmaksu: {n}", th_0="nekas negaida",
               tc_t="🧾 Čeki pārbaudei", tc_n="pārbaudīt: {n} · atmaksāt: {m}", y_t="📚 Mans gads", y_s="nedēļas, izmaksa, čeki",
               off_m="Jūsu darba laika uzskaite ir izslēgta. Ieslēgt: «Komanda» → «Cilvēki» → jūsu rinda → «⏱ Ieslēgt darba laika uzskaiti». Pēc tam lapā «Šodien» parādīsies kartīte Sāku / Pauze / Beidzu.",
               off_w="Darba laika uzskaite jums netiek veikta. To ieslēdz vadītājs sadaļā «Komanda». Čekus var iesniegt arī bez tās.", off_go="👥 Atvērt «Komandu»",
               h_where="Pogas Sāku / Pauze / Beidzu atrodas lapā «Šodien»."),
}
TX2 = {   # «Receipt lost», part of the amount, «the money came», notifications
    "en": dict(lost_new="🏦 Receipt lost — the payment is in my bank", lost_send="Send and look for the receipt",
               lost_hint="Open this one payment in your internet bank (card or transfer) and save its PDF — not the whole statement. FLOKTRON looks for the receipt among the company's documents. Found — it goes on like a receipt. Not found — it waits: without a receipt there is no reimbursement yet. The bank's PDF is seen by you, your lead (and above) and the accountant; it is deleted 30 days after you tick «The money came».",
               lost_sum="amount, € (read from the PDF)", bank="🏦 bank confirmation", found="🔎 receipt found", notfound="no receipt found",
               dup="⚠ the same payment was handed in before", comp="⚠ the company card paid this", find="🔎 Look again",
               part="✂️ Part", part_sum="to reimburse, €", part_why="what is not reimbursed (water, sweets…)", part_btn="💶 Reimburse a part",
               part_l="reimbursed {s} € — {why}", got="✅ The money came", claim="❓ It did not come", claim_ask="What is wrong? (the accountant and your lead see it)",
               got_l="✅ money came {d}", claim_l="❓ the member: {why}", money_h="Reimbursement — did the money come?", mine_h="🧾 My receipts — in progress", d_new="✏️ new after the approval — not checked yet", d_edit="✏️ changed after the approval — not checked yet", chg_l="✏️ after the approval: {d} — waiting for a check", chg_more="extra hours changed", wait_h="🧾 Receipts waiting for you", one_h="🧾 The receipt from the link", one_no="This receipt is not in your list: it opens for the crew leader or the accountant of that member. You are signed in as {n}.", purged="the bank PDF is deleted (30 days)",
               e_stmt="This looks like a whole statement ({n} payment lines). Open one payment in the bank and save its PDF.",
               e_diff="The PDF says {a} €, you wrote {b} € — please check.", e_nosum="The amount was not read — write it.", e_nodate="The date was not read — choose it.",
               e_nofound="No receipt found — without a receipt there is no reimbursement yet.", e_big2="Not more than the receipt.", e_partwhy="Write what is not reimbursed.",
               lost_ok="Sent ✓ — the receipt was found.", lost_wait="Sent ✓ — the receipt was not found yet; FLOKTRON looks again every day."),
    "ru": dict(lost_new="🏦 Чек потерян — платёж есть в банке", lost_send="Отправить и поискать чек",
               lost_hint="Открой в интернет-банке этот один платёж (карта или перевод) и сохрани его PDF — не всю выписку. FLOKTRON поищет чек в документах фирмы. Нашёл — дальше как обычный чек. Не нашёл — заявка ждёт: без чека пока не возмещаем. PDF банка видят ты, твой бригадир (и выше) и бухгалтер; он удаляется через 30 дней после «Деньги пришли».",
               lost_sum="сумма, € (прочитается из PDF)", bank="🏦 подтверждение банка", found="🔎 чек найден", notfound="чек не найден",
               dup="⚠ этот платёж уже подавали", comp="⚠ оплачено картой фирмы", find="🔎 Искать ещё",
               part="✂️ Часть", part_sum="к возмещению, €", part_why="что не возмещается (вода, шоколад…)", part_btn="💶 Возместить часть",
               part_l="возмещено {s} € — {why}", got="✅ Деньги пришли", claim="❓ Не пришли", claim_ask="Что не так? (увидят бухгалтер и бригадир)",
               got_l="✅ деньги пришли {d}", claim_l="❓ участник: {why}", money_h="Возмещение — деньги пришли?", mine_h="🧾 Мои чеки — в работе", d_new="✏️ новый день после принятия — ещё не проверен", d_edit="✏️ изменён после принятия — ещё не проверен", chg_l="✏️ после принятия: {d} — ждёт проверки", chg_more="изменены доп. часы", wait_h="🧾 Чеки ждут тебя", one_h="🧾 Чек по ссылке", one_no="Этого чека нет в твоём списке: он открывается у бригадира или бухгалтера этого участника. Ты вошёл как {n}.", purged="PDF банка удалён (30 дней)",
               e_stmt="Это похоже на выписку целиком (строк с платежами: {n}). Открой в банке один платёж и сохрани его PDF.",
               e_diff="В PDF {a} €, а вписано {b} € — проверь.", e_nosum="Сумма не прочиталась — впиши её.", e_nodate="Дата не прочиталась — выбери её.",
               e_nofound="Чек не найден — без чека пока не возмещаем.", e_big2="Не больше суммы чека.", e_partwhy="Напиши, что не возмещается.",
               lost_ok="Отправлено ✓ — чек нашёлся.", lost_wait="Отправлено ✓ — чек пока не нашёлся; FLOKTRON поищет ещё раз завтра."),
    "lv": dict(lost_new="🏦 Čeks pazaudēts — maksājums ir bankā", lost_send="Nosūtīt un meklēt čeku",
               lost_hint="Atver internetbankā šo vienu maksājumu (karte vai pārskaitījums) un saglabā tā PDF — ne visu izrakstu. FLOKTRON meklēs čeku uzņēmuma dokumentos. Atrasts — tālāk kā parasts čeks. Nav atrasts — pieteikums gaida: bez čeka pagaidām neatlīdzina. Bankas PDF redz tu, tavs brigadieris (un augstāk) un grāmatvedis; to dzēš 30 dienas pēc «Nauda saņemta».",
               lost_sum="summa, € (nolasīs no PDF)", bank="🏦 bankas apstiprinājums", found="🔎 čeks atrasts", notfound="čeks nav atrasts",
               dup="⚠ šis maksājums jau iesniegts", comp="⚠ samaksāts ar uzņēmuma karti", find="🔎 Meklēt vēlreiz",
               part="✂️ Daļa", part_sum="atlīdzināt, €", part_why="kas netiek atlīdzināts (ūdens, saldumi…)", part_btn="💶 Atlīdzināt daļu",
               part_l="atlīdzināti {s} € — {why}", got="✅ Nauda saņemta", claim="❓ Nav saņemta", claim_ask="Kas nav kārtībā? (redzēs grāmatvedis un brigadieris)",
               got_l="✅ nauda saņemta {d}", claim_l="❓ dalībnieks: {why}", money_h="Atlīdzība — vai nauda saņemta?", mine_h="🧾 Mani čeki — procesā", d_new="✏️ jauna diena pēc apstiprināšanas — vēl nav pārbaudīta", d_edit="✏️ mainīta pēc apstiprināšanas — vēl nav pārbaudīta", chg_l="✏️ pēc apstiprināšanas: {d} — gaida pārbaudi", chg_more="mainītas papildu stundas", wait_h="🧾 Čeki gaida tevi", one_h="🧾 Čeks no saites", one_no="Šī čeka nav tavā sarakstā: tas atveras dalībnieka brigadierim vai grāmatvedim. Tu esi ienācis kā {n}.", purged="bankas PDF dzēsts (30 dienas)",
               e_stmt="Tas izskatās pēc visa izraksta ({n} maksājumu rindas). Atver bankā vienu maksājumu un saglabā tā PDF.",
               e_diff="PDF ir {a} €, ierakstīts {b} € — pārbaudi.", e_nosum="Summa netika nolasīta — ieraksti to.", e_nodate="Datums netika nolasīts — izvēlies to.",
               e_nofound="Čeks nav atrasts — bez čeka pagaidām neatlīdzina.", e_big2="Ne vairāk par čeka summu.", e_partwhy="Uzraksti, kas netiek atlīdzināts.",
               lost_ok="Nosūtīts ✓ — čeks atrasts.", lost_wait="Nosūtīts ✓ — čeks vēl nav atrasts; FLOKTRON meklēs vēlreiz rīt."),
}
NT = {    # one fixed line to the person who acts next — no names, hours or amounts
    "en": dict(sub="🗓 A week waits for your check — «Team week».", appr="🗓 Your week is approved.", ret="🗓 Your week was returned — see why in «My week».",
               paid="💶 Your week is marked paid.", exp="🧾 A receipt waits for your check — «Team week».", exp_ok="🧾 Your receipt is accepted and goes to the accountant.",
               reimb="🧾 A receipt waits for reimbursement — «Team week».", exp_no="🧾 Your receipt was not accepted — see why in «My week».",
               exp_paid="💶 Your receipt is marked reimbursed. Did the money come? Tick it in «My week».", claim="🧾 A member asks about an unpaid receipt — «Team week».",
               found="🔎 The receipt for your bank payment was found — «My week».", remind="💶 Did the money for your receipt come? Tick it in «My week»."),
    "ru": dict(sub="🗓 Неделя ждёт твоей проверки — «Неделя бригады».", appr="🗓 Твоя неделя принята.", ret="🗓 Твою неделю вернули — причина в «Моей неделе».",
               paid="💶 Твоя неделя отмечена как выплаченная.", exp="🧾 Чек ждёт твоей проверки — «Неделя бригады».", exp_ok="🧾 Твой чек принят и передан бухгалтеру.",
               reimb="🧾 Чек ждёт возмещения — «Неделя бригады».", exp_no="🧾 Твой чек не принят — причина в «Моей неделе».",
               exp_paid="💶 Чек отмечен как возмещённый. Деньги пришли? Отметь в «Моей неделе».", claim="🧾 Участник спрашивает о неоплаченном чеке — «Неделя бригады».",
               found="🔎 Нашёлся чек к твоему платежу из банка — «Моя неделя».", remind="💶 Деньги по чеку пришли? Отметь в «Моей неделе»."),
    "lv": dict(sub="🗓 Nedēļa gaida tavu pārbaudi — «Brigādes nedēļa».", appr="🗓 Tava nedēļa apstiprināta.", ret="🗓 Tava nedēļa atgriezta — iemesls «Manā nedēļā».",
               paid="💶 Tava nedēļa atzīmēta kā izmaksāta.", exp="🧾 Čeks gaida tavu pārbaudi — «Brigādes nedēļa».", exp_ok="🧾 Tavs čeks pieņemts un nodots grāmatvedim.",
               reimb="🧾 Čeks gaida atlīdzību — «Brigādes nedēļa».", exp_no="🧾 Tavs čeks nav pieņemts — iemesls «Manā nedēļā».",
               exp_paid="💶 Čeks atzīmēts kā atlīdzināts. Vai nauda saņemta? Atzīmē «Manā nedēļā».", claim="🧾 Dalībnieks jautā par neapmaksātu čeku — «Brigādes nedēļa».",
               found="🔎 Atrasts čeks tavam bankas maksājumam — «Mana nedēļa».", remind="💶 Vai nauda par čeku saņemta? Atzīmē «Manā nedēļā»."),
}
KEEP_DAYS = 30
TELL_TO = {"sub": "/m/week/team", "exp": "/m/week/team#chw", "reimb": "/m/week/team#chw", "claim": "/m/week/team#chw",
           "appr": "/m/week", "ret": "/m/week", "paid": "/m/week"}   # the signal opens the place where the thing waits
_MT = {}      # data folder → time of the last upkeep (receipts: look again, ask «did the money come?», delete bank PDFs)


def tx(cfg):
    lg = C.lang_of(cfg)
    return dict(TX.get(lg) or TX["en"], **(TX2.get(lg) or TX2["en"]), **(TX3.get(lg) or TX3["en"]), **(TX4.get(lg) or TX4["en"]))


# ---------------------------------------------------------------- notifications (one fixed line, never a name, hours or an amount)
def tell(cfg, pid, key, e=None):
    """A line to the person's feed (their page and channel) and a signal to their own devices (scripts/team_chat.py);
    their «quiet» is respected — the line waits on the page. → devices reached."""
    if not pid or pid not in C.people(cfg):
        return 0
    text = (NT.get(C.lang_of(cfg)) or NT["en"])[key]
    try:
        C._append(C.paths(cfg)["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                         "person": pid, "text": text, "buttons": []})
    except OSError:
        pass
    try:
        import team_chat as TC
        if pid not in TC.people(cfg) or TC.quiet(cfg, pid):
            return 0
        to = TELL_TO.get(key, "/m/week#myx")
        if e and RX_ID.match(str(e.get("id", ""))):          # straight to that receipt: the owner on /m/week, others on /m/week/team
            to = (f'/m/week?e={e["id"]}#e{e["id"]}' if e.get("pid") == pid else f'/m/week/team?e={e["id"]}#e{e["id"]}')
        return TC._wpush(cfg, pid, "d", body=text, to=to)
    except Exception:  # noqa: BLE001 — without the team chat there is no device signal; the line is on the page anyway
        return 0


def leads_of(cfg, pid):
    """Who checks this person's week and receipts: the first one up the chain, otherwise the managers."""
    P = C.people(cfg)
    up = [x for x in chain(cfg, pid) if x in P]
    return up[:1] or [k for k, v in P.items() if is_mgr(v) and k != pid]


def payers(cfg, but=""):
    """The accountant(s); without one — the managers."""
    P = C.people(cfg)
    a = [k for k, v in P.items() if v.get("accountant") and k != but]
    return a or [k for k, v in P.items() if is_mgr(v) and k != but]


def docs_folder(cfg):
    return os.path.abspath((cfg.get("invoices") or {}).get("folder") or os.path.join(data_dir(cfg), "invoices", "inbox"))


def statements_folder(cfg):
    return (cfg.get("invoices") or {}).get("statements") or os.path.join(data_dir(cfg), "invoices", "statements")


def enabled(cfg):
    w = cfg.get("worktime") or {}
    return bool(w.get("enabled") and w.get("week") is True)


def data_dir(cfg):
    return C.data_dir(cfg)


def log_path(cfg):
    return os.path.join(data_dir(cfg), "week.jsonl")


def files_dir(cfg):
    return os.path.join(data_dir(cfg), "receipts")


def esc(s):
    return html.escape(str(s if s is not None else ""), True)


def monday(d):
    return d - datetime.timedelta(days=d.weekday())


def wk_of(s, today=None):
    try:
        d = datetime.date.fromisoformat(s) if s and RX_WK.match(s) else (today or datetime.date.today())
    except ValueError:
        d = today or datetime.date.today()
    return monday(d)


# ---------------------------------------------------------------- the log
def append(cfg, rec):
    rec = dict(rec, ts=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    os.makedirs(data_dir(cfg), exist_ok=True)
    with _L:
        fd = os.open(log_path(cfg), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read(cfg):
    p = log_path(cfg)
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("op"):
                out.append(r)
    return out


# ---------------------------------------------------------------- people and rights
def raw_people(cfg):
    return C.ccfg(cfg).get("people") or {}


def people(cfg):
    """{pid: person} who keep work time (channels.people with time: true)."""
    return {pid: u for pid, u in C.people(cfg).items() if u.get("time")}


def others(cfg):
    """People of the team who keep no work time. A receipt has nothing to do with hours: they hand receipts in like everyone."""
    P = people(cfg)
    return {pid: u for pid, u in C.people(cfg).items() if pid not in P}


def chain(cfg, pid):
    """Everyone above the person along reports_to."""
    raw, out, cur = raw_people(cfg), [], pid
    for _ in range(12):
        nxt = str((raw.get(cur) or {}).get("reports_to") or "")
        if not nxt or nxt in out or nxt == pid:
            break
        out.append(nxt)
        cur = nxt
    return out


def is_mgr(u):
    return bool((u or {}).get("manager"))


def can_lead(cfg, viewer, pid):
    """Approve, return, correct, add hours, accept receipts — never to oneself."""
    if not viewer or viewer["id"] == pid:
        return False
    return is_mgr(viewer) or viewer["id"] in chain(cfg, pid)


def can_pay(viewer):
    return bool(viewer and (is_mgr(viewer) or viewer.get("accountant")))


def my_people(cfg, viewer):
    P = people(cfg)
    if can_pay(viewer) and not is_mgr(viewer):
        return {k: v for k, v in P.items() if k != viewer["id"]}
    return {k: v for k, v in P.items() if can_lead(cfg, viewer, k)}


# ---------------------------------------------------------------- the week of one person
def lunch_cfg(cfg, pid):
    w = cfg.get("worktime") or {}
    own = (raw_people(cfg).get(pid) or {}).get("lunch_min")
    m = own if isinstance(own, int) else w.get("lunch_min", 0)
    return max(0, min(120, int(m or 0))), float(w.get("lunch_after_h", 6))


def _done(rows):
    return [r for r in rows if r.get("state") not in ("work", "pause")]      # a shift still on is checked once it ends


def _snap(rows, bonus):
    return {"d": {r["date"]: [r["start"], r["end"], r["worked"]] for r in _done(rows)}, "b": sorted(b["id"] + ":" + str(b["min"]) for b in bonus)}


def _sig(rows, bonus):
    s = json.dumps([[r["date"], r["start"], r["end"], r["worked"]] for r in _done(rows)] + [[b["id"], b["min"]] for b in bonus], sort_keys=True)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def week(cfg, pid, wk, now=None, L=None, D=None):
    """Everything about one person's week: rows, extra hours, receipts, totals, status."""
    now = now or datetime.datetime.now()
    u = people(cfg).get(pid) or C.people(cfg).get(pid) or {"worktime_who": pid, "name": pid}
    who = str(u.get("worktime_who") or pid)
    w = W.wcfg(cfg)
    a, b = wk.isoformat(), (wk + datetime.timedelta(days=6)).isoformat()
    D = D if D is not None else all_days(cfg, now)
    rows = [dict(r) for r in D if r["who"] == who and a <= r["date"] <= b]
    lm, after = lunch_cfg(cfg, pid)
    for r in rows:
        r["lunch"] = 0
        if lm and r["state"] == "done" and r["worked"] > after * 60 and r["pause"] < lm:
            r["lunch"] = min(lm - r["pause"], r["worked"])
        r["net"] = max(0, r["worked"] - r["lunch"])
        r["fix"] = next((f[1]["why"] for f in r["flags"] if f[0] == "fix"), None)
    L = L if L is not None else read(cfg)
    notes = {x["date"]: x.get("text", "") for x in L if x["op"] == "note" and x.get("pid") == pid and a <= x.get("date", "") <= b}
    for r in rows:
        r["note"] = notes.get(r["date"], "")
    gone = {x["ref"] for x in L if x["op"] == "bonus_rm"}
    bonus = [x for x in L if x["op"] == "bonus" and x.get("pid") == pid and a <= x.get("date", "") <= b and x["id"] not in gone]
    st = [x for x in L if x.get("pid") == pid and x.get("wk") == a and x["op"] in ("submit", "approve", "return")]
    pay = [x for x in L if x.get("pid") == pid and x.get("wk") == a and x["op"] in ("paid", "unpaid")]
    sig = _sig(rows, bonus)
    status, why, chg_more = "draft", "", False
    if st:
        last = st[-1]
        status = {"submit": "sub", "approve": "ok", "return": "ret"}[last["op"]]
        why = last.get("why", "")
        if status == "ok" and last.get("sig") != sig:
            status = "chg"
            sn = last.get("snap")
            for r in _done(rows):                         # which day changed: compared with what was approved
                if sn:
                    old = sn["d"].get(r["date"])
                    r["after"] = "" if old == [r["start"], r["end"], r["worked"]] else ("edit" if old else "new")
                else:                                     # approved before this mark was kept: the days from the approval on
                    r["after"] = "new" if r["date"] >= last.get("ts", "")[:10] else ""
            chg_more = bool(sn) and sn.get("b") != _snap(rows, bonus)["b"]
    paid = pay[-1] if pay and pay[-1]["op"] == "paid" else None
    payst = "paid" if paid else ("wait" if status == "ok" else "none")
    worked = sum(r["net"] for r in rows)
    extra = sum(x["min"] for x in bonus)
    norm = int(w.get("week_hours", 40) * 60)
    return dict(pid=pid, name=u.get("name") or pid, wk=a, end=b, rows=rows, bonus=bonus, exps=receipts(cfg, pid, a, b, L),
                worked=worked, extra=extra, total=worked + extra, over=max(0, worked + extra - norm), norm=norm,
                status=status, why=why, sig=sig, chg_more=chg_more, pay=payst, paid_at=(paid or {}).get("ts", "")[:10])


def all_days(cfg, now=None):
    """Every shift of everyone — computed once for a page that shows many weeks."""
    return W.days(W.read(W.events_path(cfg)), now or datetime.datetime.now(), W.wcfg(cfg))


def year(cfg, pid, y, now=None):
    """The member's archive: every week of the year that has marks, extra hours or receipts, oldest last."""
    now = now or datetime.datetime.now()
    L, D = read(cfg), all_days(cfg, now)
    wk, out = monday(datetime.date(y, 12, 31)), []
    while wk + datetime.timedelta(days=6) >= datetime.date(y, 1, 1):
        if wk <= now.date():
            r = week(cfg, pid, wk, now, L, D)
            if r["rows"] or r["bonus"] or r["exps"]:
                out.append(r)
        wk -= datetime.timedelta(days=7)
    return out


def receipts(cfg, pid, a=None, b=None, L=None):
    L = L if L is not None else read(cfg)
    out = {}
    for x in L:
        if x["op"] == "exp" and x.get("pid") == pid and (a is None or a <= x.get("date", "") <= b):
            out[x["id"]] = dict(x, state="new", why="", paid_at="", got_at="", claim="", sum_ok=None, sum_why="", purged=False, reminded=False)
        elif x.get("ref") not in out:
            continue
        elif x["op"] in ("exp_ok", "exp_no", "exp_paid"):
            e = out[x["ref"]]
            e["state"] = {"exp_ok": "ok", "exp_no": "no", "exp_paid": "paid"}[x["op"]]
            if x["op"] == "exp_paid":
                e.update(paid_at=x["ts"][:10], got_at="", claim="", reminded=False, sum_ok=x.get("sum_ok"), sum_why=x.get("why", "") if x.get("sum_ok") is not None else "")
            else:
                e["why"] = x.get("why", "")
        elif x["op"] == "exp_found":
            out[x["ref"]].update(found=x.get("found", ""), dup=x.get("dup", []), comp=x.get("comp", []))
        elif x["op"] == "exp_got":                     # the money came — also ends the member's own «it did not come»
            e = out[x["ref"]]
            e.update(got_at=x["ts"][:10], claim="", state="paid" if e["state"] == "ok" and e.get("paid_at") else e["state"])
        elif x["op"] == "exp_claim":
            out[x["ref"]].update(state="ok", got_at="", claim=x.get("why", ""))
        elif x["op"] == "exp_remind":
            out[x["ref"]]["reminded"] = True
        elif x["op"] == "exp_purged":
            out[x["ref"]]["purged"] = True
    return list(out.values())


def open_receipt(e, today=None):
    """Still in progress for the member: waits for the lead or the accountant, reimbursed but «the money came» not ticked,
    or not accepted in the last 14 days (so the reason is seen)."""
    if e["state"] in ("new", "ok") or (e["state"] == "paid" and not e.get("got_at")):
        return True
    if e["state"] == "no":
        try:
            return (today or datetime.date.today()) - datetime.date.fromisoformat(str(e.get("ts", ""))[:10]) <= datetime.timedelta(days=14)
        except ValueError:
            return False
    return False


def overdue(cfg, today=None, days=7):
    """For the manager's desk: receipts stuck — «new» without a decision for more than `days`, or a member's
    «it did not come» (claim) still open. → [{id, pid, kind: old|claim, days}] — no amounts, no names."""
    today = today or datetime.date.today()
    out = []
    for e in all_receipts(cfg):
        try:
            age = (today - datetime.date.fromisoformat(str(e.get("ts", ""))[:10])).days
        except ValueError:
            continue
        if e["state"] == "new" and age > days:
            out.append({"id": e["id"], "pid": e["pid"], "kind": "old", "days": age})
        elif e["state"] == "ok" and e.get("claim"):
            out.append({"id": e["id"], "pid": e["pid"], "kind": "claim", "days": age})
    return out


def all_receipts(cfg, L=None):
    L = L if L is not None else read(cfg)
    return [e for pid in {x.get("pid") for x in L if x["op"] == "exp"} for e in receipts(cfg, pid, L=L)]


# ---------------------------------------------------------------- actions
def _min(v):
    try:
        m = int(v)
    except (TypeError, ValueError):
        return None
    return m if 15 <= m <= 480 and m % 15 == 0 else None


def _txt(v, n=200):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def act(cfg, viewer, d, now=None):
    """One button of /m/week → ('', message) or (error, '')."""
    t = tx(cfg)
    op = d.get("op")
    pid = str(d.get("pid") or viewer["id"])
    P = people(cfg)
    if pid not in (C.people(cfg) if str(op).startswith("exp_") else P):      # receipts — anyone of the team; hours — those who keep them
        return t["e_bad"], ""
    wk = wk_of(d.get("wk"))
    if op == "submit":
        if pid != viewer["id"]:
            return t["e_right"], ""
        append(cfg, {"op": "submit", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"]})
        for x in leads_of(cfg, pid):
            tell(cfg, x, "sub")
        return "", t["sub_ok"]
    if op == "note":                                   # the member explains their own day (the road between sites, why 10 h)
        date = str(d.get("date") or "")
        if pid != viewer["id"]:
            return t["e_right"], ""
        if not RX_WK.match(date):
            return t["e_bad"], ""
        append(cfg, {"op": "note", "pid": pid, "date": date, "text": _txt(d.get("text"), 300), "by": pid})
        return "", t["note_ok"]
    if op in ("exp_got", "exp_claim", "exp_find"):
        e = next((x for x in receipts(cfg, pid) if x["id"] == str(d.get("id") or "")), None)
        if not e:
            return t["e_bad"], ""
        if op == "exp_find":
            if not (pid == viewer["id"] or can_lead(cfg, viewer, pid) or can_pay(viewer)) or e.get("kind") != "bank":
                return t["e_right"], ""
            find(cfg, e)
            return "", "🔎"
        if pid != viewer["id"]:
            return t["e_right"], ""
        if op == "exp_got":
            if not (e["state"] == "paid" or (e["state"] == "ok" and e.get("claim") and e.get("paid_at"))) or e["got_at"]:
                return t["e_done"], ""
            append(cfg, {"op": "exp_got", "ref": e["id"], "pid": pid, "by": pid})
            return "", "✅"
        if e["state"] not in ("paid", "ok") or (e["state"] == "ok" and e["claim"]):
            return t["e_done"], ""
        append(cfg, {"op": "exp_claim", "ref": e["id"], "pid": pid, "why": _txt(d.get("why")) or "—", "by": pid})
        for x in set(payers(cfg, pid) + leads_of(cfg, pid)):
            tell(cfg, x, "claim", e)
        return "", "❓"
    if op in ("approve", "return", "fix", "bonus", "bonus_rm", "exp_ok", "exp_no"):
        if pid == viewer["id"]:
            return t["e_self"], ""
        if not can_lead(cfg, viewer, pid):
            return t["e_right"], ""
    if op == "approve":
        r = week(cfg, pid, wk, now)
        append(cfg, {"op": "approve", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"], "sig": r["sig"], "snap": _snap(r["rows"], r["bonus"])})
        tell(cfg, pid, "appr")
        return "", "✅"
    if op == "return":
        why = _txt(d.get("why"))
        if not why:
            return t["e_why"], ""
        append(cfg, {"op": "return", "pid": pid, "wk": wk.isoformat(), "by": viewer["id"], "why": why})
        tell(cfg, pid, "ret")
        return "", "↩"
    if op == "fix":
        why, date = _txt(d.get("why")), str(d.get("date") or "")
        s, e = str(d.get("start") or "").strip(), str(d.get("end") or "").strip()
        if not why:
            return t["e_why"], ""
        if not RX_WK.match(date) or not (s or e) or any(x and not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", x) for x in (s, e)):
            return t["e_time"], ""
        who = str(P[pid].get("worktime_who") or pid)
        extra = {k: v for k, v in (("date", date), ("start", s), ("end", e), ("why", why)) if v}
        W.add(W.events_path(cfg), who, P[pid].get("name") or pid, "fix", by=f"page:{viewer['id']}", **extra)
        return "", "✏️"
    if op == "bonus":
        m, why, date = _min(d.get("min")), _txt(d.get("why")), str(d.get("date") or "")
        if m is None:
            return t["e_min"], ""
        if not why:
            return t["e_why"], ""
        if not RX_WK.match(date):
            date = wk.isoformat()
        append(cfg, {"op": "bonus", "id": secrets.token_hex(8), "pid": pid, "date": date, "min": m, "why": why, "by": viewer["id"]})
        return "", "➕"
    if op == "bonus_rm":
        ref, why = str(d.get("id") or ""), _txt(d.get("why"))
        if not RX_ID.match(ref) or not why:
            return t["e_why"], ""
        if not any(x["op"] == "bonus" and x.get("id") == ref and x.get("pid") == pid for x in read(cfg)):
            return t["e_bad"], ""
        append(cfg, {"op": "bonus_rm", "ref": ref, "pid": pid, "why": why, "by": viewer["id"]})
        return "", "✖"
    if op in ("paid", "unpaid"):
        if not can_pay(viewer) or pid == viewer["id"]:
            return t["e_right"], ""
        append(cfg, {"op": op, "pid": pid, "wk": wk.isoformat(), "by": viewer["id"]})
        if op == "paid":
            tell(cfg, pid, "paid")
        return "", t["paid_ok"] if op == "paid" else "↺"
    if op in ("exp_ok", "exp_no", "exp_paid"):
        ref = str(d.get("id") or "")
        e = next((x for x in receipts(cfg, pid) if x["id"] == ref), None)
        if not e:
            return t["e_bad"], ""
        if op == "exp_paid":
            if not can_pay(viewer) or pid == viewer["id"]:
                return t["e_right"], ""
            if e["state"] != "ok":
                return t["e_done"], ""
        elif e["state"] != "new":
            return t["e_done"], ""
        why = _txt(d.get("why"))
        if op == "exp_no" and not why:
            return t["e_why"], ""
        if op == "exp_ok" and e.get("kind") == "bank" and not e.get("found"):
            return t["e_nofound"], ""
        rec = {"op": op, "ref": ref, "pid": pid, "why": why, "by": viewer["id"]}
        if op == "exp_paid" and str(d.get("sum_ok") or "").strip():      # a part of the amount, with the reason
            try:
                so = round(float(str(d["sum_ok"]).replace(",", ".").replace("€", "").strip()), 2)
            except ValueError:
                return t["e_bad"], ""
            if so < 0 or (e.get("sum") and so > e["sum"] + 0.001):
                return t["e_big2"], ""
            if not (e.get("sum") and abs(so - e["sum"]) < 0.005):
                if len(why) < 3:
                    return t["e_partwhy"], ""
                rec["sum_ok"] = so
        append(cfg, rec)
        if op == "exp_ok":
            tell(cfg, pid, "exp_ok", e)
            for x in payers(cfg, viewer["id"]):
                tell(cfg, x, "reimb", e)
        else:
            tell(cfg, pid, op, e)
        return "", "✓"
    return t["e_bad"], ""


def sniff(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    return ""


def add_receipt(cfg, viewer, q, data):
    """The member's own receipt: the file + category, site, amount, note from the query string."""
    t = tx(cfg)
    pid = viewer["id"]
    if pid not in C.people(cfg):                    # a receipt is not tied to work time: anyone of the team hands it in
        return t["e_right"]
    if not data or len(data) > MAX_MB * 1048576:
        return t["e_big"].format(n=MAX_MB)
    mime = sniff(data)
    if not mime:
        return t["e_type"]
    try:
        import team_chat as TC
        if mime == "image/jpeg":
            data = TC.strip_jpeg(data)
        elif mime == "image/png":
            data = TC.strip_png(data)
    except Exception:  # noqa: BLE001 — without the chat module the file is kept as sent
        pass
    fid = secrets.token_hex(16)
    os.makedirs(files_dir(cfg), mode=0o700, exist_ok=True)
    fd = os.open(os.path.join(files_dir(cfg), fid), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    s = None
    if q.get("sum"):
        try:
            s = round(float(str(q["sum"]).replace(",", ".")), 2)
            s = s if 0 < s < 100000 else None
        except ValueError:
            s = None
    date = q.get("date") if RX_WK.match(q.get("date") or "") else datetime.date.today().isoformat()
    rid = secrets.token_hex(8)
    append(cfg, {"op": "exp", "id": rid, "pid": pid, "date": date, "cat": q.get("cat") if q.get("cat") in CATS else "other",
                 "obj": _txt(q.get("obj"), 60), "note": _txt(q.get("note"), 120), "sum": s, "fid": fid, "mime": mime, "by": pid})
    if is_mgr(viewer):                              # the manager has nobody above: the receipt goes straight to the accountant
        append(cfg, {"op": "exp_ok", "ref": rid, "pid": pid, "by": pid})
        for x in payers(cfg, pid):
            tell(cfg, x, "reimb", {"id": rid, "pid": pid})
        return ""
    for x in leads_of(cfg, pid):
        tell(cfg, x, "exp", {"id": rid, "pid": pid})
    return ""


def add_lost(cfg, viewer, q, data):
    """«🏦 Receipt lost»: the bank's PDF of one payment → the fields, then a search for the receipt. → (error, message)."""
    t = tx(cfg)
    pid = viewer["id"]
    if pid not in C.people(cfg):
        return t["e_right"], ""
    if not data or len(data) > MAX_MB * 1048576:
        return t["e_big"].format(n=MAX_MB), ""
    mime = sniff(data)
    if not mime:
        return t["e_type"], ""
    P = LR.parse(data, mime)
    if P["statement"]:
        return t["e_stmt"].format(n=P["n_lines"]), ""
    s = None
    if str(q.get("sum") or "").strip():
        try:
            s = round(float(str(q["sum"]).replace(",", ".").replace("€", "").strip()), 2)
        except ValueError:
            return t["e_nosum"], ""
    if s is not None and P["amount"] and abs(s - P["amount"]) > 0.01:
        return t["e_diff"].format(a=f'{P["amount"]:.2f}'.replace(".", ","), b=f"{s:.2f}".replace(".", ",")), ""
    s = s if s is not None else P["amount"]
    if not s or not 0 < s < 100000:
        return t["e_nosum"], ""
    date = q.get("date") if RX_WK.match(q.get("date") or "") and not P["date"] else (P["date"] or "")
    if not RX_WK.match(date):
        return t["e_nodate"], ""
    try:
        import team_chat as TC
        data = TC.strip_jpeg(data) if mime == "image/jpeg" else TC.strip_png(data) if mime == "image/png" else data
    except Exception:  # noqa: BLE001
        pass
    fid = secrets.token_hex(16)
    os.makedirs(files_dir(cfg), mode=0o700, exist_ok=True)
    fd = os.open(os.path.join(files_dir(cfg), fid), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    rid = secrets.token_hex(8)
    append(cfg, {"op": "exp", "id": rid, "pid": pid, "date": date, "cat": q.get("cat") if q.get("cat") in CATS else "other", "kind": "bank",
                 "obj": _txt(q.get("obj"), 60), "note": _txt(q.get("note"), 120), "sum": s, "payee": P["payee"], "fid": fid, "mime": mime, "by": pid})
    e = next(x for x in receipts(cfg, pid) if x["id"] == rid)
    found = find(cfg, e, quiet=True)
    for x in leads_of(cfg, pid):
        tell(cfg, x, "exp", e)
    return "", t["lost_ok"] if found else t["lost_wait"]


def find(cfg, e, quiet=False):
    """Look for the receipt of a «Receipt lost» line and check it against paying twice. → the found document (relative path) or ''."""
    others = [x for x in all_receipts(cfg) if x["id"] != e["id"] and x.get("sum")]
    S = LR.search(e["sum"], e["date"], e.get("payee") or "", others, LR.docs_in(docs_folder(cfg)),
                  LR.card_payments(statements_folder(cfg), str((cfg.get("invoices") or {}).get("our_iban") or "")))
    found = os.path.relpath(S["found"][0]["path"], docs_folder(cfg)) if S["found"] else ""
    comp = [f'{x["date"][8:10]}.{x["date"][5:7]} · {x["name"][:40]}' for x in S["company"][:3]]
    if (found, S["dup"], comp) != (e.get("found", ""), e.get("dup", []), e.get("comp", [])):
        append(cfg, {"op": "exp_found", "ref": e["id"], "pid": e["pid"], "found": found, "dup": S["dup"], "comp": comp})
        if found and not e.get("found") and not quiet:
            tell(cfg, e["pid"], "found", e)
    return found


def upkeep(cfg, now=None):
    """At most once an hour: look again for receipts of «Receipt lost» (once a day each); 7 days after «reimbursed» ask
    «did the money come?» once; delete the bank's PDF 30 days after «the money came» (the line stays)."""
    now = now or time.time()
    if now - _MT.get(data_dir(cfg), 0) < 3600:
        return
    _MT[data_dir(cfg)] = now
    L = read(cfg)
    last = {}
    for x in L:
        if x["op"] in ("exp", "exp_found"):
            last[x.get("id") if x["op"] == "exp" else x.get("ref")] = x["ts"]
    for e in all_receipts(cfg, L):
        try:
            age = lambda s: (datetime.datetime.fromtimestamp(now) - datetime.datetime.strptime(s[:16], "%Y-%m-%d %H:%M")).total_seconds()
            if e.get("kind") == "bank" and e["state"] == "new" and not e.get("found") and age(last.get(e["id"], e["ts"])) > 20 * 3600:
                find(cfg, e)
            if e["state"] == "paid" and not e["got_at"] and not e["reminded"] and e["paid_at"] and age(e["paid_at"] + " 00:00") > 7 * 86400:
                append(cfg, {"op": "exp_remind", "ref": e["id"], "pid": e["pid"]})
                tell(cfg, e["pid"], "remind", e)
            if e.get("kind") == "bank" and e["state"] == "paid" and e["got_at"] and not e["purged"] and age(e["got_at"] + " 00:00") > KEEP_DAYS * 86400:
                fp = os.path.join(files_dir(cfg), e["fid"])
                if re.match(r"^[0-9a-f]{32}$", e["fid"]) and os.path.isfile(fp):
                    os.remove(fp)
                append(cfg, {"op": "exp_purged", "ref": e["id"], "pid": e["pid"]})
        except (OSError, ValueError, KeyError):
            continue


def receipt_file(cfg, viewer, ref, which=""):
    """(path, mime) of a receipt the viewer may open: own, their people's, or the accountant / manager.
    which="found" — the receipt FLOKTRON found for a «Receipt lost» line (only inside the company's documents folder)."""
    for e in all_receipts(cfg):
        if e["id"] == ref and (e["pid"] == viewer["id"] or can_lead(cfg, viewer, e["pid"]) or can_pay(viewer)):
            if which == "found":
                fp = os.path.join(docs_folder(cfg), e.get("found") or "")
                return (fp, "application/pdf") if e.get("found") and LR.inside(fp, docs_folder(cfg)) else None
            if e.get("purged"):
                return None
            fp = os.path.join(files_dir(cfg), e["fid"])
            return (fp, e["mime"]) if re.match(r"^[0-9a-f]{32}$", e["fid"]) and os.path.isfile(fp) else None
    return None


# ---------------------------------------------------------------- pages
def _hm(m, cfg):
    return W.hm(m, C.lang_of(cfg))


def _op(d, label, cls="sm", ask=None, form=None):
    a = f' data-ask="{esc(ask)}"' if ask else ""
    f = f' data-form="{esc(form)}"' if form else ""
    return f'<button class="{cls}" data-op="{esc(json.dumps(d))}"{a}{f}>{esc(label)}</button>'


def week_html(cfg, r, viewer, lead=False):
    t = tx(cfg)
    names = {k: v.get("name") or k for k, v in C.people(cfg).items()}
    out = []
    for x in r["rows"]:
        d = datetime.date.fromisoformat(x["date"])
        tag = []
        if x["state"] in ("work", "pause"):
            tag.append(t["open"])
        if x["state"] == "noend":
            tag.append(t["noend"])
        if x["lunch"]:
            tag.append(t["lunch"].format(m=_hm(x["lunch"], cfg)))
        if x["fix"] is not None:
            tag.append(t["fixed"].format(why=x["fix"] or "—"))
        if x.get("after"):
            tag.append(t["d_new"] if x["after"] == "new" else t["d_edit"])
        tm = f'{x["start"]}–{x["end"] or "…"}'
        out.append(f'<div class="wr{" hit" if x.get("after") else ""}"><b>{t["day"][d.weekday()]} {d:%d.%m}</b> <span>{tm}</span> <b>{_hm(x["net"], cfg)}</b>'
                   + (f'<div class="muted">{esc(" · ".join(tag))}</div>' if tag else "")
                   + (f'<div class="nt">{esc(t["note_l"].format(x=x["note"]))}</div>' if x.get("note") else "") + "</div>")
    if not out:
        out.append(f'<div class="muted">{t["nothing"]}</div>')
    for b in r["bonus"]:
        rm = _op({"op": "bonus_rm", "pid": r["pid"], "id": b["id"]}, t["rm"], ask=t["rm_ask"]) if lead else ""
        out.append(f'<div class="wr bo">{esc(t["bonus_l"].format(h=_hm(b["min"], cfg), d=b["date"][8:10] + "." + b["date"][5:7], why=b["why"], by=names.get(b["by"], b["by"])))} {rm}</div>')
    tot = t["total"].format(w=_hm(r["worked"], cfg), b=_hm(r["extra"], cfg), t=_hm(r["total"], cfg))
    over = (" · " + t["over"].format(o=_hm(r["over"], cfg), n=_hm(r["norm"], cfg))) if r["over"] else ""
    return "".join(out) + f'<div class="tot">{esc(tot)}<span class="muted">{esc(over)}</span></div>'


def status_html(cfg, r):
    t = tx(cfg)
    s = t["st"][r["status"]] + ((": " + r["why"]) if r["status"] == "ret" and r["why"] else "")
    if r["status"] == "chg":
        ds = [f'{t["day"][datetime.date.fromisoformat(x["date"]).weekday()]} {x["date"][8:10]}.{x["date"][5:7]}' for x in r["rows"] if x.get("after")]
        if r.get("chg_more"):
            ds.append(t["chg_more"])
        if ds:
            s = t["chg_l"].format(d=", ".join(ds))
    p = t["pay"][r["pay"]].format(d=r["paid_at"][8:10] + "." + r["paid_at"][5:7] if r["paid_at"] else "")
    return f'<span class="st {r["status"]}">{esc(s)}</span>' + (f' <span class="st pay">{esc(p)}</span>' if p else "")


def exps_html(cfg, exps, viewer, lead=False, pay=False, names=None):
    t = tx(cfg)
    rows = []
    for e in exps:
        who = (esc(names.get(e["pid"]) or e["pid"]) + " · ") if names else ""
        st = t["ex"][e["state"]].format(d=(e["paid_at"][8:10] + "." + e["paid_at"][5:7]) if e["paid_at"] else "", why=e["why"])
        money = (" · " + format(e["sum"], ".2f").replace(".", ",") + " €") if e.get("sum") else ""
        b = ""
        bank = e.get("kind") == "bank"
        lead_e = lead if not callable(lead) else lead(e["pid"])
        if lead_e and e["state"] == "new":
            if bank and not e.get("found"):
                b += _op({"op": "exp_find", "pid": e["pid"], "id": e["id"]}, t["find"])
            else:
                b += _op({"op": "exp_ok", "pid": e["pid"], "id": e["id"]}, t["ex_ok"])
            b += _op({"op": "exp_no", "pid": e["pid"], "id": e["id"]}, t["ex_no"], ask=t["e_why"])
        if pay and e["state"] == "ok" and e["pid"] != viewer["id"]:
            fm = "pp" + e["id"]
            b += (_op({"op": "exp_paid", "pid": e["pid"], "id": e["id"]}, t["ex_paid"])
                  + f'<details style="display:inline-block"><summary class="sm">{esc(t["part"])}</summary><div class="fm" id="{fm}">'
                  f'<input name="sum_ok" inputmode="decimal" placeholder="{esc(t["part_sum"])}"><input name="why" placeholder="{esc(t["part_why"])}">'
                  + _op({"op": "exp_paid", "pid": e["pid"], "id": e["id"]}, t["part_btn"], form=fm) + "</div></details>")
        tags = []
        if bank:
            tags.append(t["bank"])
            tags.append(t["found"] if e.get("found") else (t["purged"] if e.get("purged") else t["notfound"]))
            if e.get("dup"):
                tags.append(t["dup"])
            if e.get("comp"):
                tags.append(t["comp"])
        if e.get("sum_ok") is not None:
            tags.append(t["part_l"].format(s=format(e["sum_ok"], ".2f").replace(".", ","), why=e.get("sum_why") or ""))
        if e.get("got_at"):
            tags.append(t["got_l"].format(d=e["got_at"][8:10] + "." + e["got_at"][5:7]))
        if e.get("claim") and e["state"] == "ok":
            tags.append(t["claim_l"].format(why=e["claim"]))
        links = ("" if e.get("purged") else f' <a href="/m/week/f/{e["id"]}" target="_blank">{t["bank"] if bank else t["file"]}</a>')
        if bank and e.get("found"):
            links += f' <a href="/m/week/f/{e["id"]}?w=found" target="_blank">{t["found"]}</a>'
        if e["pid"] == viewer["id"] and e["state"] == "paid" and not e.get("got_at"):
            b += _op({"op": "exp_got", "id": e["id"]}, t["got"]) + _op({"op": "exp_claim", "id": e["id"]}, t["claim"], ask=t["claim_ask"])
        elif e["pid"] == viewer["id"] and e["state"] == "paid":
            b += _op({"op": "exp_claim", "id": e["id"]}, t["claim"], ask=t["claim_ask"])
        elif e["pid"] == viewer["id"] and e["state"] == "ok" and e.get("claim") and e.get("paid_at"):
            b += _op({"op": "exp_got", "id": e["id"]}, t["got"])        # the money came after all — the member ends their own question
        rows.append(f'<div class="wr" id="e{e["id"]}">{"🏦" if bank else "🧾"} {who}{e["date"][8:10]}.{e["date"][5:7]} · {esc(t["cats"].get(e["cat"], ""))}'
                    f'{(" · " + esc(e["obj"])) if e.get("obj") else ""}{esc(money)}{(" · " + esc(e["note"])) if e.get("note") else ""}{links}'
                    f'<div class="muted">{esc(st)}{(" · " + esc(" · ".join(x for x in tags if x))) if tags else ""}</div>{b}</div>')
    return "".join(rows)


CSS = (".wr{padding:8px 0;border-bottom:1px solid var(--line,#e5e7eb)}.wr span{margin:0 6px}.bo{color:#4A9928}"
       ".nt{color:var(--ink);opacity:.85;font-style:italic;margin-top:2px}.nav2 a,.wr a,#wkp details>div>a{color:var(--acc,#8B5CF6)}.yr{display:block;text-decoration:none;color:var(--ink)}.tot{margin-top:10px;font-weight:700}.st{display:inline-block;border-radius:8px;padding:2px 8px;background:#f3f3f3;color:#1A365D;font-size:14px;margin:2px 0}"
       ".wr.hit{background:rgba(139,92,246,.14);border-radius:8px;padding-left:6px}.st.ok{background:#e7f5e1;color:#2f6b14}.st.ret,.st.chg{background:#fdecec;color:#991b1b}.st.sub{background:#fff7e0;color:#7a5a00}.st.pay{background:#ede9fe;color:#5b21b6}"
       "button.sm{margin:6px 6px 0 0;padding:6px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#fff;font-size:14px}"
       ".fm input,.fm select{display:block;width:100%;margin:6px 0;padding:8px;font-size:16px;box-sizing:border-box}"
       ".wg{display:grid;grid-template-columns:1fr 1fr;gap:9px;margin:10px 0 14px;align-items:stretch}.wt{display:block;border:2px solid var(--line,#e5e7eb);background:var(--card,#fff);border-radius:12px;padding:14px 12px;min-height:96px;box-sizing:border-box;text-decoration:none;color:var(--ink,#111)}"
       ".wt b{display:block;font-size:17px}.wt span{display:block;font-size:13px;color:var(--mut,#717171);margin-top:4px}.wt.hot{border-color:#8B5CF6}"
       ".fm .pk{display:block;margin:6px 0;cursor:pointer}.fm .pkb{display:block;text-align:center;background:#6d28d9;color:#fff;border-radius:12px;padding:18px 10px;font-size:19px;font-weight:700}.fm .pkn{display:block;text-align:center;margin-top:4px}.fm button.b{display:block;width:100%;padding:16px 10px;font-size:18px;margin-top:8px;background:#6d28d9}.fm .pki{position:absolute;width:1px;height:1px;opacity:0;margin:0;padding:0}"
       ".two{display:flex;gap:6px}.two input{flex:1}.nav2{display:flex;gap:12px;flex-wrap:wrap;margin:6px 0}")

JS = """(function(){var K=%s,T=%s,V=%s;function post(d){return fetch('/m/week/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){if(r.status===403){location.reload();return {ok:false,err:T.signin}}return r.json()})}
var mt=0;function msg(s){var m=document.getElementById('msg');if(!m){alert(s);return}m.textContent=s;m.style.display='flex';clearTimeout(mt);mt=setTimeout(function(){m.style.display='none'},3000)}
function form(f){var d={};f.querySelectorAll('[name]').forEach(function(i){if(i.type!=='file')d[i.name]=i.value});return d}
function shrink(fi){return new Promise(function(ok){if(!/^image\\//.test(fi.type)){ok(fi);return}var img=new Image();img.onerror=function(){ok(fi)};img.onload=function(){var k=Math.min(1,2000/Math.max(img.width,img.height)),cv=document.createElement('canvas');cv.width=img.width*k;cv.height=img.height*k;cv.getContext('2d').drawImage(img,0,0,cv.width,cv.height);cv.toBlob(function(b){ok(b||fi)},'image/jpeg',.85)};img.src=URL.createObjectURL(fi)})}
function bind(){document.querySelectorAll('#wkp [data-op]').forEach(function(b){b.onclick=function(){var d=JSON.parse(b.getAttribute('data-op'));if(b.hasAttribute('data-ask')){var v=prompt(b.getAttribute('data-ask'),'');if(v===null)return;d.why=v}
if(b.hasAttribute('data-form'))Object.assign(d,form(document.getElementById(b.getAttribute('data-form'))));
post(d).then(function(r){if(r.ok){msg(r.msg||T.ok);fresh(true)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})}});
var lf=document.getElementById('lostf');if(lf)lf.onsubmit=function(e){e.preventDefault();var fi=lf.querySelector('input[type=file]').files[0];if(!fi){msg(T.nofile);return}if(!lf.querySelector('[name=cat]').value){msg(T.nocat);return}var q=new URLSearchParams(form(lf));q.set('kind','bank');msg(T.saving);
shrink(fi).then(function(b){return fetch('/m/week/exp?'+q.toString(),{method:'POST',headers:{'X-Floktron-Key':K,'Content-Type':'application/octet-stream'},body:b})}).then(function(r){return r.json()}).then(function(r){if(r.ok){msg(r.msg||T.sent);fresh(true)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})};
document.querySelectorAll('#wkp .pki').forEach(function(i){i.onchange=function(){var n=i.parentNode.querySelector('.pkn');if(n)n.textContent=i.files.length?'✓ '+i.files[0].name:''}});
var ef=document.getElementById('expf');if(ef){var ec=ef.querySelector('[name=cat]'),en=ef.querySelector('[name=note]');ec.onchange=function(){var o=ec.value==='other';en.style.display=o?'':'none';if(!o)en.value=''}}
if(ef)ef.onsubmit=function(e){e.preventDefault();if(ef.querySelector('[name=cat]').value==='other'&&ef.querySelector('[name=note]').value.trim().length<2){msg(T.nonote);return}var fi=ef.querySelector('input[type=file]').files[0];if(!fi){msg(T.nofile);return}if(!ef.querySelector('[name=cat]').value){msg(T.nocat);return}var q=new URLSearchParams(form(ef));msg(T.saving);
shrink(fi).then(function(b){return fetch('/m/week/exp?'+q.toString(),{method:'POST',headers:{'X-Floktron-Key':K,'Content-Type':'application/octet-stream'},body:b})}).then(function(r){return r.json()}).then(function(r){if(r.ok){msg(T.sent);fresh(true)}else msg(r.err||T.fail)}).catch(function(){msg(T.offline)})}}
function dirty(){var a=document.activeElement;if(a&&/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName))return true;var d=false;document.querySelectorAll('#wkp input').forEach(function(i){if(i.type==='file'?i.files.length:(i.type!=='date'&&i.value))d=true});return d}
var busy=false;function fresh(force){if(busy||(!force&&(document.visibilityState!=='visible'||dirty())))return;busy=true;
fetch(location.pathname+location.search,{headers:{'X-Floktron-Key':K,'X-Floktron-Part':'1'}}).then(function(r){if(r.status===403){location.reload();return null}return r.ok?r.json():null}).then(function(r){busy=false;if(!r||(!force&&r.v===V)||(!force&&dirty()))return;
var w=document.getElementById('wkp'),op=[];w.querySelectorAll('details').forEach(function(x){op.push(x.open)});V=r.v;w.innerHTML=r.html;w.querySelectorAll('details').forEach(function(x,i){if(i<op.length&&!force)x.open=op[i]});bind()}).catch(function(){busy=false})}
function go(){var m=location.search.match(/[?&]e=([0-9a-f]{16})/);if(!m)return;var x=document.getElementById('e'+m[1]);if(!x)return;x.classList.add('hit');for(var p=x.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;x.scrollIntoView({block:'center'})}
bind();go();setInterval(function(){fresh(false)},20000);document.addEventListener('visibilitychange',function(){fresh(false)});
})();"""
JS_T = {"en": dict(ok="Done ✓", fail="Did not work", offline="No connection", saving="Sending…", sent="Receipt sent ✓", nofile="Choose a photo or a PDF", nocat="Choose the kind of expense", nonote="Write what «other» is for", signin="Sign in again…"),
        "ru": dict(ok="Готово ✓", fail="Не получилось", offline="Нет связи", saving="Отправляю…", sent="Чек отправлен ✓", nofile="Выбери фото или PDF", nocat="Выберите вид расхода", nonote="Напишите, за что «другое»", signin="Нужно войти заново…"),
        "lv": dict(ok="Gatavs ✓", fail="Neizdevās", offline="Nav savienojuma", saving="Sūtu…", sent="Čeks nosūtīts ✓", nofile="Izvēlies foto vai PDF", nocat="Izvēlieties izdevuma veidu", nonote="Uzrakstiet, par ko ir «cits»", signin="Jāpiesakās vēlreiz…")}


def _site_names(cfg, pid):
    """The names of the sites this person may see — a pick-list for the receipt form (typing a name of one's own still works)."""
    try:
        import sites as S
        if not S.enabled(cfg):
            return []
        return [s["name"] for s in S.sites(cfg) if S.can_view(cfg, pid, s)][:60]
    except Exception:  # noqa: BLE001 — the list is a convenience; the form works without it
        return []


def page_hub(cfg, u):
    """The first page: one tile for each thing — my hours, my receipts, and for a lead / the manager / the accountant what waits for them."""
    t = tx(cfg)
    timed = bool(u.get("time")) and u["id"] in people(cfg)
    mine = sum(1 for e in receipts(cfg, u["id"]) if open_receipt(e))

    def tile(href, title, sub, hot=False):
        return f'<a class="wt{" hot" if hot else ""}" href="{href}"><b>{esc(title)}</b><span>{esc(sub)}</span></a>'
    hs = t["h_week"].format(t=_hm(week(cfg, u["id"], monday(datetime.date.today()))["total"], cfg)) if timed else t["h_off"]
    tiles = tile("/m/week?v=h", t["h_t"], hs) + tile("/m/week?v=c", t["c_t"], t["c_n"].format(n=mine) if mine else t["c_0"], bool(mine))
    if my_people(cfg, u) or can_pay(u) or is_mgr(u):
        n = counts(cfg, u)
        hsub = " · ".join(x for x in (t["th_n"].format(n=n["sub"]) if n["sub"] else "", t["th_p"].format(n=n["pay"]) if n["pay"] else "") if x) or t["th_0"]
        tiles += tile("/m/week/team", t["th_t"], hsub, bool(n["sub"] or n["pay"]))
        tiles += tile("/m/week/team#chw", t["tc_t"], t["tc_n"].format(n=n["exp"], m=n["reimb"]) if (n["exp"] or n["reimb"]) else t["th_0"], bool(n["exp"] or n["reimb"]))
    tiles += tile(f"/m/week/year?y={datetime.date.today().year}", t["y_t"], t["y_s"])
    return f'<div class="nav2"><a href="/m">{t["back"]}</a></div><h2>{t["hub"]}</h2><div class="wg">{tiles}</div>'


def page_me(cfg, u, wk, view="all"):
    """view: «h» — only the hours, «c» — only the receipts, «all» — both on one page (as before the tiles)."""
    t = tx(cfg)
    r = week(cfg, u["id"], wk)
    pv, nx = (wk - datetime.timedelta(days=7)).isoformat(), (wk + datetime.timedelta(days=7)).isoformat()
    lead = bool(my_people(cfg, u))
    vq = f"&v={view}" if view in ("h", "c") else ""
    back = f'<a href="/m/week">{t["hub_back"]}</a>' if vq else f'<a href="/m">{t["back"]}</a>'
    title = {"h": t["h_t"], "c": t["c_t"]}.get(view, t["me"])
    head = (f'<div class="nav2">{back}' + (f'<a href="/m/week/team?w={wk.isoformat()}">{t["tm"]}</a>' if lead and not vq else "") + (f'<a href="/m/week/year?y={wk.year}">{t["yr"]}</a>' if not vq else "") + '</div>'
            f'<h2>{title} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
            f'<div class="nav2"><a href="/m/week?w={pv}{vq}">{t["prev"]}</a><a href="/m/week?w={nx}{vq}">{t["next"]}</a></div>')
    btn = _op({"op": "submit", "wk": r["wk"]}, t["sub"], "b y") if r["status"] in ("draft", "ret") and r["rows"] else ""
    cats = f'<option value="">{esc(t["cat0"])}</option>' + "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in t["cats"].items())   # nothing chosen for the member: diesel went in as «tools»
    objs = "".join(f'<option value="{esc(n)}">' for n in _site_names(cfg, u["id"]))
    olist = f' list="wkobj"' if objs else ""

    def pick(label, acc, cap=""):              # a button of our own: the phone's «Choose File · no file selected» is in the phone's language
        return (f'<label class="pk"><span class="b pkb">{esc(label)}</span><span class="pkn muted"></span>'
                f'<input class="pki" type="file" accept="{acc}"{cap}></label>')
    form = (f'<details class="card"><summary><b>{t["exp_new"]}</b></summary><form id="expf" class="fm">'
            + pick(t["pick"], "image/*,application/pdf", ' capture="environment"') +
            f'<select name="cat">{cats}</select><label class="muted">{esc(t["date_l"])}<input type="date" name="date" value="{datetime.date.today().isoformat()}"></label>'
            + (f'<datalist id="wkobj">{objs}</datalist>' if objs else "") +
            f'<div class="two"><input name="obj"{olist} placeholder="{esc(t["exp_obj"])}"><input name="sum" inputmode="decimal" placeholder="{esc(t["exp_sum"])}"></div>'
            f'<input name="note" placeholder="{esc(t["exp_note"])}" style="display:none"><button class="b v" type="submit">{t["exp_send"]}</button>'
            f'<div class="muted">{t["exp_hint_m" if is_mgr(u) else "exp_hint"]}</div></form></details>')
    nform = ""            # 0.99.90: the «explain a day» form is gone from the page — a day is explained in the conversation, with photos; old notes are still shown
    form += (f'<details class="card"><summary><b>{t["lost_new"]}</b></summary><form id="lostf" class="fm">'
             + pick(t["pick2"], "application/pdf,image/*") +
             f'<select name="cat">{cats}</select><label class="muted">{esc(t["date_l"])}<input type="date" name="date"></label>'
             f'<div class="two"><input name="obj"{olist} placeholder="{esc(t["exp_obj"])}"><input name="sum" inputmode="decimal" placeholder="{esc(t["lost_sum"])}"></div>'
             f'<input name="note" placeholder="{esc(t["exp_note"])}"><button class="b v" type="submit">{t["lost_send"]}</button>'
             f'<div class="muted">{t["lost_hint"]}</div></form></details>')
    form = nform + form
    mine = [e for e in receipts(cfg, u["id"]) if open_receipt(e)]
    shown = {e["id"] for e in mine}
    ex = exps_html(cfg, [e for e in r["exps"] if e["id"] not in shown], u)
    pend = exps_html(cfg, sorted(mine, key=lambda e: e["date"], reverse=True), u)
    hours = f'<div class="card">{status_html(cfg, r)}' + week_html(cfg, r, u) + (f'<div class="row">{btn}</div>' if btn else "") + "</div>"
    if view == "h":       # only the hours; with work time off — where it is switched on, not an empty week
        if not (u.get("time") and u["id"] in people(cfg)) and not r["rows"]:
            return (head + f'<div class="card">{t["off_m"] if is_mgr(u) else t["off_w"]}'
                    + (f'<div class="row"><a class="b v" style="display:block;text-decoration:none;text-align:center;background:#6d28d9;color:#fff" href="/m/team">{t["off_go"]}</a></div>' if is_mgr(u) else "") + "</div>")
        return head + hours + f'<div class="muted" style="margin-top:10px">{t["h_where"]} {t["note"]}</div>'
    if view == "c":       # only the receipts: the photo button first, then where each receipt is
        form = form.replace('<details class="card"><summary>', '<details class="card" open><summary>', 1)
        return (head + form + (f'<h2 id="myx">{t["mine_h"]}</h2><div class="card">{pend}</div>' if pend else "")
                + (f'<h2>{t["exp_h"]}</h2><div class="card">{ex}</div>' if ex else ""))
    if pend:              # every receipt still in progress, whatever week it belongs to — the member sees where it is
        head += f'<h2 id="myx">{t["mine_h"]}</h2><div class="card">{pend}</div>'
    return (head + f'<div class="card">{status_html(cfg, r)}' + week_html(cfg, r, u) + (f'<div class="row">{btn}</div>' if btn else "") + "</div>"
            + (f'<h2>{t["exp_h"]}</h2><div class="card">{ex}</div>' if ex else "") + form + f'<div class="muted" style="margin-top:10px">{t["note"]}</div>')


def page_year(cfg, u, pid, y):
    t = tx(cfg)
    W_ = year(cfg, pid, y)
    name = (C.people(cfg).get(pid) or {}).get("name") or pid
    own = pid == u["id"]
    q = "" if own else "&pid=" + urllib.parse.quote(pid)
    out = [f'<div class="nav2"><a href="/m/week">{t["me"]}</a></div><h2>{t["yr_h"].format(y=y)}{"" if own else " · " + esc(name)}</h2>'
           f'<div class="nav2"><a href="/m/week/year?y={y - 1}{q}">← {y - 1}</a>' + (f'<a href="/m/week/year?y={y + 1}{q}">{y + 1} →</a>' if y < datetime.date.today().year else "") + "</div>"]
    if not W_:
        out.append(f'<div class="card muted">{t["yr_none"]}</div>')
    else:
        open_ex = sum(1 for r in W_ for e in r["exps"] if e["state"] in ("new", "ok"))
        out.append('<div class="card"><b>' + esc(t["yr_tot"].format(t=_hm(sum(r["total"] for r in W_), cfg), a=sum(r["status"] != "ok" for r in W_),
                                                                p=sum(r["pay"] == "wait" for r in W_), e=open_ex)) + "</b></div>")
        for r in W_:
            ex = sum(1 for e in r["exps"] if e["state"] in ("new", "ok"))
            href = f'/m/week?w={r["wk"]}' if own else f'/m/week/team?w={r["wk"]}'
            out.append(f'<a class="card yr" href="{href}"><b>{r["wk"][8:10]}.{r["wk"][5:7]}–{r["end"][8:10]}.{r["end"][5:7]}</b> · {_hm(r["total"], cfg)}'
                       + (f' <span class="muted">(+{_hm(r["extra"], cfg)})</span>' if r["extra"] else "") + f' {status_html(cfg, r)}'
                       + (f' <span class="st sub">🧾 {ex}</span>' if ex else "") + "</a>")
    out.append(f'<div class="muted" style="margin-top:10px">{t["yr_keep"]}</div>')
    return "".join(out)


def page_team(cfg, u, wk, eid=""):
    t = tx(cfg)
    P = my_people(cfg, u)
    pay = can_pay(u)
    one = ""
    if eid:                                     # a link to one receipt (a notification, the office desk): that receipt on top, whatever its week
        hit = [(pid, e) for pid in list(P) + [k for k in others(cfg) if k != u["id"] and (can_lead(cfg, u, k) or pay)] for e in receipts(cfg, pid) if e["id"] == eid]
        if hit:
            pid, e = hit[0]
            one = (f'<h2>{t["one_h"]}</h2><div class="card">'
                   + exps_html(cfg, [e], u, lead=can_lead(cfg, u, pid), pay=pay, names={k: v.get("name") or k for k, v in P.items()}) + "</div>")
        else:
            one = f'<div class="card" style="border-left:4px solid #8B5CF6">{esc(t["one_no"].format(n=u.get("name") or u["id"]))}</div>'
    pv, nx = (wk - datetime.timedelta(days=7)).isoformat(), (wk + datetime.timedelta(days=7)).isoformat()
    L, D = read(cfg), all_days(cfg)
    O = others(cfg)                                # receipts of people who keep no work time wait here too
    wait = [e for pid in list(P) + [k for k in O if k not in P] for e in receipts(cfg, pid, L=L)
            if (e["state"] == "new" and can_lead(cfg, u, pid)) or (pay and e["state"] == "ok" and pid != u["id"])]
    wait_html = exps_html(cfg, sorted(wait, key=lambda e: e["ts"]), u, lead=lambda pid: can_lead(cfg, u, pid), pay=pay,
                          names={k: v.get("name") or k for k, v in dict(O, **P).items()})
    out = [f'<div class="nav2"><a href="/m">{t["back"]}</a>' + f'<a href="/m/week?w={wk.isoformat()}">{t["me"]}</a>' + "</div>"
           + one + (f'<h2 id="chw">{t["wait_h"]} · {len(wait)}</h2><div class="card">{wait_html}</div>' if wait else "")
           + f'<h2>{t["tm"]} · {wk:%d.%m}–{wk + datetime.timedelta(days=6):%d.%m}</h2>'
           f'<div class="nav2"><a href="/m/week/team?w={pv}">{t["prev"]}</a><a href="/m/week/team?w={nx}">{t["next"]}</a></div>']
    for pid, p in sorted(P.items(), key=lambda kv: str(kv[1].get("name") or kv[0])):
        r = week(cfg, pid, wk, L=L, D=D)
        lead = can_lead(cfg, u, pid)
        b = ""
        if lead and r["status"] in ("sub", "chg", "draft", "ret") and r["rows"]:
            b += _op({"op": "approve", "pid": pid, "wk": r["wk"]}, t["appr"]) + _op({"op": "return", "pid": pid, "wk": r["wk"]}, t["ret"], ask=t["ret_ask"])
        if pay and r["status"] == "ok":
            b += _op({"op": "unpaid" if r["pay"] == "paid" else "paid", "pid": pid, "wk": r["wk"]}, t["unpaid"] if r["pay"] == "paid" else t["paid"])
        tools = ""
        if lead:
            fid, bid = f"fx{pid}", f"bn{pid}"
            tools = (f'<details><summary>{t["fix"]}</summary><div class="fm" id="{esc(fid)}"><input type="date" name="date" value="{r["wk"]}">'
                     f'<div class="two"><input name="start" placeholder="{t["start"]} 08:00"><input name="end" placeholder="{t["end"]} 17:00"></div>'
                     f'<input name="why" placeholder="{esc(t["fix_why"])}">' + _op({"op": "fix", "pid": pid, "wk": r["wk"]}, t["fix"], form=fid) + "</div></details>"
                     f'<details><summary>{t["bonus"]}</summary><div class="fm" id="{esc(bid)}"><input type="date" name="date" value="{r["wk"]}">'
                     f'<select name="min">' + "".join(f'<option value="{m}">{_hm(m, cfg)}</option>' for m in range(15, 481, 15)) + "</select>"
                     f'<input name="why" placeholder="{esc(t["bonus_why"])}">' + _op({"op": "bonus", "pid": pid, "wk": r["wk"]}, t["bonus"], form=bid) + "</div></details>")
        ex = exps_html(cfg, r["exps"], u, lead=lead, pay=pay)
        out.append(f'<details class="card"{" open" if r["status"] in ("sub", "chg") else ""}><summary><b>{esc(p.get("name") or pid)}</b> · {_hm(r["total"], cfg)} {status_html(cfg, r)}</summary>'
                   + week_html(cfg, r, u, lead) + (f'<div class="row">{b}</div>' if b else "") + f'<div><a href="/m/week/year?y={wk.year}&pid={urllib.parse.quote(pid)}">{t["yr"].split(" ")[0]} {wk.year}</a></div>' + tools + (f'<div style="margin-top:8px">{ex}</div>' if ex else "") + "</details>")
    if not P:
        out.append(f'<div class="card muted">—</div>')
    return "".join(out)


def counts(cfg, u, today=None):
    """What waits for this viewer: weeks to check, receipts to check, weeks to pay, receipts to reimburse."""
    today = today or datetime.date.today()
    P, L, D = my_people(cfg, u), read(cfg), all_days(cfg)
    n = dict(sub=0, exp=0, pay=0, reimb=0)
    for pid in P:
        lead = can_lead(cfg, u, pid)
        for k in range(0, 5):
            r = week(cfg, pid, monday(today) - datetime.timedelta(days=7 * k), L=L, D=D)
            n["sub"] += lead and r["status"] in ("sub", "chg")
            n["pay"] += can_pay(u) and r["pay"] == "wait"
        for e in receipts(cfg, pid, L=L):
            n["exp"] += lead and e["state"] == "new"
            n["reimb"] += can_pay(u) and e["state"] == "ok"
    for pid in others(cfg):                        # people without work time: only their receipts
        if pid == u["id"] or pid in P:
            continue
        lead = can_lead(cfg, u, pid)
        if lead or can_pay(u):
            for e in receipts(cfg, pid, L=L):
                n["exp"] += lead and e["state"] == "new"
                n["reimb"] += can_pay(u) and e["state"] == "ok"
    return n

# ---------------------------------------------------------------- the dashboard on the office computer
DT = {
    "en": dict(title="⏱ Hours and receipts", sub="weeks to check", exp="receipts to check", pay="waiting for pay", reimb="to reimburse", open="Open «Hours and receipts» →",
               note="names, hours and statuses only — no amounts", this="this week", last="last week"),
    "ru": dict(title="⏱ Часы и чеки", sub="недель на проверку", exp="чеков на проверку", pay="ждут оплаты", reimb="к возмещению", open="Открыть «Часы и чеки» →",
               note="только имена, часы и статусы — без сумм", this="эта неделя", last="прошлая неделя"),
    "lv": dict(title="⏱ Stundas un čeki", sub="nedēļas pārbaudei", exp="čeki pārbaudei", pay="gaida apmaksu", reimb="jāatlīdzina", open="Atvērt «Stundas un čeki» →",
               note="tikai vārdi, stundas un statusi — bez summām", this="šī nedēļa", last="pagājusī nedēļa"),
}


def dash(cfg, today=None):
    """For the dashboard on the office computer (the manager's view): who has which week, and what waits. Hours and statuses, never amounts."""
    if not enabled(cfg):
        return None
    P = people(cfg)
    if not P:
        return None
    today = today or datetime.date.today()
    mgr = {"id": "", "manager": True}
    t, L, D = tx(cfg), read(cfg), all_days(cfg)
    d = DT.get(C.lang_of(cfg)) or DT["en"]
    rows = []
    for pid in sorted(P, key=lambda k: str(P[k].get("name") or k).lower()):
        for k, lab in ((0, d["this"]), (1, d["last"])):
            r = week(cfg, pid, monday(today) - datetime.timedelta(days=7 * k), L=L, D=D)
            if k and r["status"] == "draft" and not r["total"]:
                continue
            bits = [t["st"][r["status"]]] + ([t["pay"][r["pay"]].format(d=".".join(reversed(r["paid_at"][5:10].split("-"))))] if r["pay"] != "none" else [])
            rows.append({"name": r["name"], "wk": lab, "h": _hm(r["total"], cfg), "st": " · ".join(b for b in bits if b),
                         "lvl": "wait" if r["status"] in ("sub", "chg") or r["pay"] == "wait" else "ok" if r["status"] == "ok" else "idle"})
    n = counts(cfg, mgr, today)
    return {"n": n, "rows": rows, "port": int(C.ccfg(cfg)["web"]["port"]), "L": d, "wait": n["sub"] + n["exp"]}



def card(cfg, u):
    """A line on the main /m page: my week and, for a lead / the manager / the accountant, what waits."""
    if not enabled(cfg):
        return ""
    c = _card(cfg, u)
    return f'<h2>{tx(cfg)["title"]}</h2>' + c if c else ""


def _card(cfg, u):
    if not enabled(cfg):
        return ""
    t = tx(cfg)
    out = ""
    if u.get("time") and u["id"] in people(cfg):
        r = week(cfg, u["id"], monday(datetime.date.today()))
        out += (f'<a class="card" href="/m/week" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["me"]} · {_hm(r["total"], cfg)} · '
                f'{esc(t["st"][r["status"]])} →</a>')
    if my_people(cfg, u):
        n = counts(cfg, u)
        bits = [f"{t[k]}: {n[v]}" for k, v in (("w_sub", "sub"), ("w_exp", "exp"), ("w_pay", "pay"), ("w_reimb", "reimb")) if n[v]]
        out += (f'<a class="card" href="/m/week/team" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["tm"]}'
                + (f' · {esc(" · ".join(bits))}' if bits else "") + " →</a>")
    return out


def tg_line(cfg, pid, public_url=""):
    """The Telegram /hours answer gets one more line: this week, its status, pay, receipts waiting."""
    if not enabled(cfg) or pid not in people(cfg):
        return ""
    t = tx(cfg)
    r = week(cfg, pid, monday(datetime.date.today()))
    waiting = sum(1 for e in receipts(cfg, pid) if e["state"] in ("new", "ok"))
    p = t["pay"][r["pay"]].format(d=r["paid_at"][8:10] + "." + r["paid_at"][5:7] if r["paid_at"] else "")
    s = t["tg"].format(a=r["wk"][8:10] + "." + r["wk"][5:7], b=r["end"][8:10] + "." + r["end"][5:7], w=_hm(r["worked"], cfg),
                       bo=t["tg_bo"].format(b=_hm(r["extra"], cfg)) if r["extra"] else "", st=t["st"][r["status"]],
                       pay=(" · " + p) if p else "", ex=t["tg_ex"].format(n=waiting) if waiting else "")
    if public_url:
        s += "\n" + t["tg_more"].format(u=public_url.rstrip("/") + "/m/week")
    return s


def pid_of_chat(cfg, chat_id):
    """The page person of a Telegram chat: worktime_who / tg_chat equal to the chat id."""
    c = str(chat_id)
    for pid, u in people(cfg).items():
        if c in (str(u.get("worktime_who") or ""), str(u.get("tg_chat") or "")):
            return pid
    return ""


# ---------------------------------------------------------------- the web paths
def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """The paths /m/week… — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    t = tx(cfg)
    if not enabled(cfg) or u["id"] not in C.people(cfg):
        return h._send(404, "not found", "text/plain")
    if tunnel and not pk.enabled(u["id"]):                     # from outside — only with sign-in protection
        import team_chat as TC
        if method == "GET" and path in ("/m/week", "/m/week/team", "/m/week/year"):
            return h._send(200, TC.lock_page(cfg, shell))
        return TC.locked(h, method)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    try:
        upkeep(cfg)
    except Exception:  # noqa: BLE001 — upkeep never stops the page
        pass
    if method == "GET":
        if path in ("/m/week", "/m/week/team", "/m/week/year"):
            wk = wk_of(q.get("w"))
            if path == "/m/week/year":
                pid = q.get("pid") or u["id"]
                if pid not in C.people(cfg) or not (pid == u["id"] or can_lead(cfg, u, pid) or can_pay(u)):
                    return h._send(404, "not found", "text/plain")
                y = int(q["y"]) if re.match(r"^20\d\d$", q.get("y") or "") else datetime.date.today().year
                inner = page_year(cfg, u, pid, y)
            else:
                v = q.get("v") if q.get("v") in ("h", "c") else ("c" if q.get("e") else ("h" if q.get("w") else ""))   # a signal about a receipt or a week opens that page, not the tiles
                inner = (page_me(cfg, u, wk, v) if v else page_hub(cfg, u)) if path == "/m/week" else page_team(cfg, u, wk, eid=q.get("e") if re.match(r"^[0-9a-f]{16}$", q.get("e") or "") else "")
            import team_chat as TC
            ver = hashlib.sha256(inner.encode()).hexdigest()[:16]
            if h.headers.get("X-Floktron-Part"):                # the page asks for its own content: fresh without a reload
                return J(200, {"v": ver, "html": inner})
            nonce = secrets.token_urlsafe(12)
            inner = f'<div id="wkp">{inner}</div>'
            js = JS % (TC._js(u["key"]), TC._js(JS_T.get(C.lang_of(cfg)) or JS_T["en"]), TC._js(ver))
            csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'self'"
            return h._send(200, shell(cfg, t["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}</style>"), extra={"Content-Security-Policy": csp})
        m = re.match(r"^/m/week/f/([0-9a-f]{16})$", path)
        if m:
            r = receipt_file(cfg, u, m.group(1), q.get("w") or "")
            if not r:
                return h._send(404, "not found", "text/plain")
            with open(r[0], "rb") as f:
                return h._send(200, f.read(), r[1], {"Content-Disposition": "inline", "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox"})
        return h._send(404, "not found", "text/plain")
    import team_chat as TC
    if method != "POST" or not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    if path == "/m/week/exp":
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_MB * 1048576:
            return J(413, {"ok": False, "err": t["e_big"].format(n=MAX_MB)})
        if q.get("kind") == "bank":
            err, msg = add_lost(cfg, u, q, h.rfile.read(n))
            return J(200 if not err else 400, {"ok": not err, "err": err, "msg": msg})
        err = add_receipt(cfg, u, q, h.rfile.read(n))
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path != "/m/week/api":
        return h._send(404, "not found", "text/plain")
    try:
        d = json.loads(h._body(8000) or "{}")
    except ValueError:
        d = None
    if not isinstance(d, dict):
        return J(400, {"ok": False, "err": t["e_bad"]})
    err, msg = act(cfg, u, d)
    return J(200 if not err else 400, {"ok": not err, "err": err, "msg": msg})
