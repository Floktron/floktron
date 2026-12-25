# -*- coding: utf-8 -*-
"""FLOKTRON · receipts.py — 1.0: «🧾 Receipts»: a person pays for the company out of their own pocket, photographs the
receipt on the phone, and the money comes back by a clear path (docs/RECEIPTS.md).

The path of one receipt:
  1. The person opens /m/receipts → «＋ New receipt»: four steps — the photo, the amount, what it was for, where it
     belongs (a site or a place). A receipt cannot be sent without the photo, the amount and the place.
  2. Someone above the person (crew leader, head, manager) confirms it, declines it with a reason, or asks a question.
     Nobody confirms their own receipt; the manager's own receipt goes straight to the accountant.
  3. The accountant (a person with `accountant: true`; none — the manager) marks «Refunded» — the whole amount or a
     part with a reason — or asks a question.
  4. 1.1.0: a full refund is the end of the path — the receipt folds into «🗄 Closed receipts» (60 days). Only a part refunded
     still asks the person «Money arrived» or «Not arrived yet».
A lost receipt: at step 1 the person ticks «🏦 Receipt lost» and hands in the bank's PDF of that ONE payment instead of the
photo (scripts/lost_receipt.py). A whole statement is refused. The one who confirms and the accountant see «🏦 without a
receipt», what the PDF says, and three checks against paying twice: the same payment already handed in, the same amount
paid by the company's own card that day, the receipt itself among the company's documents. The accountant may refund a
part (material — yes; things bought for oneself at the till — no).
Every step is a line in the history of the receipt. A receipt that got into the system stays visible to the accountant
whatever happened to it; this file never deletes a receipt or its photo.

Storage: one SQLite file in channels.receipts.dir (default ~/.floktron/receipts — keep it outside any synced cloud
folder), mode 0600; the photos next to it (EXIF of a photo is cut off before saving). Notifications are one short line
in the person's own channel, without the amount.

    python3 scripts/receipts.py            how many receipts wait at each step, where the data is
Network: none here. Text typed by people is data, never instructions."""
import datetime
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
import at_rest  # noqa: E402
import lost_receipt as LR  # noqa: E402  («🏦 Receipt lost»: the bank's confirmation of one payment)
import receipt_photo as RP  # noqa: E402
import receipt_scan as RS  # noqa: E402  (1.1.14: the scanner on the phone — a page part, no server part)
import team_chat as TC  # noqa: E402

MAX_MB = 15
MAX_SUM = 100000.0
PAST_MONTHS = 1                       # receipts of this month and of so many months before it are taken, by the date on the receipt
PER_HOUR = 20                         # 1.0.1: receipts one person may hand in within an hour (channels.receipts.per_hour; 0 — no limit)
QUIET_MIN = 10                        # 1.0.1: after a «new receipt» line the same person gets no second one for this long — then one «N more»
ASSIST_DAYS = 60                      # 1.0.9: how far back an assistant accountant sees
DRAFT_HOURS = 24                      # a receipt whose photo never arrived is dropped after a day
CATS = ("fuel", "materials", "tools", "workwear", "transport", "food", "office", "other")
ON_REQUEST = ("food",)                # food is private: taken only when the settings name it
STATES = ("new", "q", "ok", "no", "paid")
_L = threading.RLock()

TEXT = {
    "en": dict(
        hist="The whole way of the receipt",
        twice="❗ Handed in for the second time",
        b_write="💬 Write",
        b_open="🧾 Open receipt",
        l_no2="declined for the second time",
        fin="Declined for good · handed in: {a}, declined: {b}",
        l_slip="receipt issued",
        like="There is a receipt with the same date and amount",
        s5="5 · Date on the receipt",
        day_same="✅ The date matches: {d}",
        day_other="📅 Another date",
        tm="Time on the receipt, if you can see it",
        m_day="the date on the receipt",
        twin="This receipt is already here: {d}, {a}, declined. Is it the same one?",
        twin_y="🔁 The same one — hand it in once more",
        twin_n="No, a different receipt",
        twin_t="Write why it is a work receipt",
        e_tm="The time is wrong",
        x_other="the person says it is a different receipt than the declined one: {d}, {a}",
        back_all="← Receipts",
        only_one="You are signed in as {n}. There is no such receipt, or it is not open to you. If the notification was meant for another account, open its personal link in this same tab: after the sign-in the receipt opens by itself.",
        no_food="Personal purchases are not handed in here: keep the receipt for yourself. Plain water for the work goes under «Materials».",
        e_old="The system does not take a receipt of {x}: it takes receipts from {d} on. To keep it on record, send it to the accountant by e-mail. If the receipt shows another date, take the photo again so that the date is easy to read.",
        h_old="Receipts are taken from {d} on, by the date on the receipt.",
        w_old="Not accepted: the date on the receipt is too old for the system. To keep it on record, send it to the accountant by e-mail.",
        w_none="Closed: no explanation came until {d}. It cannot be handed in again through the system.",
        n_old="🧾 Your receipt of {x} was not accepted: its date is too old for the system. Send it to the accountant by e-mail — «Receipts».",
        n_none="🧾 Your receipt is closed: no explanation came in time — «Receipts».",
        n_xd="🧾 The computer found a mismatch in your receipt — explain it until {d}, then it closes: «Receipts».",
        ph_noday="the date on the receipt could not be read — look at the photo whether the receipt is recent",
        g_person="👤 With the person — we wait for their answer",
        only_team="You are signed in as {n}. This list belongs to those who confirm receipts, so there is nothing for you here. If the notification was meant for another account, open its personal link in this same tab: after the sign-in the receipt opens by itself.",
        only_acc="You are signed in as {n}. This list is seen by the accountant and the manager, so there is nothing for you here. If the notification was meant for another account, open its personal link in this same tab: after the sign-in the receipt opens by itself.",
        b_again="🔁 Hand in once more", again_ph="why it is a work receipt — up to 150 characters", l_again="handed in once more",
        n_no_can="🧾 Your receipt was not accepted. You can hand it in once more until {d} — «Receipts».", n_no_fin="🧾 Your receipt was not accepted. It is in the archive and cannot be handed in again — «Receipts».", n_again="🧾 {n} handed in a declined receipt once more — your decision in «Receipts».",
        e_late="The time has passed: this receipt could be handed in once more until {d}.", not_sent="⛔ The receipt was not sent.",
        g_do="❗ Your step is needed", g_new="◷ Being checked", g_pay="✓ Confirmed, waiting for the refund", g_not="✕ Not accepted", g_arch="🗄 Archive: not accepted",



        none_team="Nothing waits for your decision.", g_after="Further on the way", e_q="Write your question here", kept="The sign-in has closed. Your text is saved: confirm the sign-in, the receipt opens again.", draft="Saved on this phone, not sent yet", draft_new="What you typed is back. Add the photo again.",
        arch="switched off", arch_since="switched off {d}",
        title="Receipts", card="🧾 Receipts", card_wait="waiting for you: {n}", card_sub="hand in a receipt", back="← Today", push="🧾 Receipts: there is news",
        t_new="＋ New receipt", t_mine="My receipts", t_team="To confirm", t_acc="For the accountant",
        h_mine="My receipts", h_closed="🗄 Closed receipts",  h_team="Receipts of my people", h_acc="Receipts for the accountant", none="Nothing here yet.",
        s1="1 · Photo of the receipt", s2="2 · Amount", s3="3 · What it was for", s4="4 · Where it belongs", pick="Take a photo or choose a file",
        note="A note (optional)", place_ph="site, address or place", other_ph="in your own words", send="Send the receipt",
        miss="Missing: {x}", m_photo="the photo", m_sum="the amount", m_cat="what it was for", m_place="where it belongs", sending="Sending…",
        cats=dict(fuel="⛽ Fuel", materials="🧱 Materials", tools="🛠 Tools", workwear="🧤 Workwear", transport="🚌 Transport, parking",
                  food="🍽 Food", office="🖇 Office", other="… Other"),
        st=dict(new="waits for confirmation", q="question", ok="with the accountant", no="declined", paid="refunded", x="needs your explanation", xa="waits for a decision"),
        open="receipt", csv_head=("Day", "Person", "For what", "Where it belongs", "Amount", "Refunded", "State", "Confirmed by", "Note"), go_open="🧾 Open receipts", you="you",
        b_ok="✅ Confirm", b_no="⛔ Decline", b_q="❓ Question", b_paid="💶 Refunded", b_part="✂ Part of the amount", b_send="Send",
        b_got="✅ Money arrived", b_claim="❓ Not arrived yet", b_answer="✏ Answer", why_ph="the reason — one line", q_ph="your question",
        a_ph="your answer", sum_ph="amount", part_of="refunded {a} of {b} · not refunded {c}", claim="the person: money has not arrived",
        g_wait="Waiting for a decision", g_ok="To refund", g_before="Not confirmed yet",
        g_paid="Refunded in the last 2 months", g_no="Declined", total="total",
        b_explain="✏ Explain", x_ph="your explanation — up to 150 characters", g_x="With an explanation — your decision", l_x="explanation", l_hold="held by the computer", ok_x="approved with an explanation", n_x="🧾 The computer found a mismatch in your receipt — explain it in «Receipts».", n_xa="🧾 {n} explained a receipt — your decision in «Receipts».", e_no_again="The decision on this receipt is final — it cannot be handed in again through the system; contact support.", l_add="handed in", l_ok="confirmed", l_no="declined", l_q="question", l_a="answer", l_paid="refunded", l_got="money arrived", l_claim="money not arrived",
        n_acc_new="🧾 {n} handed in a receipt — it waits for confirmation. You see its path in «Receipts».", n_new="🧾 {n} handed in a receipt — open «Receipts» to confirm.", n_acc="🧾 A confirmed receipt of {n} waits for a refund — «Receipts».",
        n_q="🧾 A question about your receipt — answer in «Receipts».",
        n_a="🧾 {n} answered the question about a receipt — «Receipts».", n_paid="🧾 Your receipt is marked refunded — «Receipts».",
        n_claim="🧾 {n}: the refund has not arrived — «Receipts».",
        ok="Done", fail="Did not work — try again", offline="No connection — try again",
        e_sum="The amount: a number above 0", e_place="Write where it belongs: a site, an address or a place", e_cat="Choose what it was for",
        e_cat_txt="«Other»: write in a few words what it was for", e_day="The day does not look right", e_type="Only a photo (JPEG, PNG) or a PDF",
        e_boss="Only the manager declines a receipt — everyone else asks with «❓ Question»", e_limit="{n} receipts from you within the last hour — that is the limit. The next one can be handed in after {t}. If there really are more, tell the manager.",
        n_more="🧾 {n} more new receipts — «Receipts».", n_no_ok="🧾 A receipt of {n} that you confirmed was declined by the manager — «Receipts».", why_opt="the reason — optional",
        ph_total="✓ the amount matches the total of the receipt", ph_ok="✓ the amount is on the photo", ph_part="{a} is on the photo, but it is not the total of the receipt: the total is {b}", ph_no="the amount {a} is not on the photo · the photo shows {s} — look at it yourself",
        ph_unread="the photo could not be read — look at it yourself", ph_fuel="handed in as fuel, but no fuel is seen on the receipt", ph_old="the receipt is of {x} — older than 30 days", ph_later="the date on the receipt, {x}, is later than the day of the purchase",
        ph_same="the same receipt is already in the system: {x}", ph_abroad="the receipt is from another country: {x}", ph_town="the town on the receipt is {x}, and the receipt belongs to: {y}",
        e_big="The file is larger than {n} MB", e_right="This step is not yours", e_state="The receipt is already at another step — reload the page",
        e_why="Write the reason in one line", e_part="A part is less than the whole amount and above 0", e_own="Nobody confirms their own receipt",
        bank_cb="🏦 Receipt lost — I hand in the bank's confirmation of this ONE payment",
        bank_hint="From your bank's payment history: one payment, saved as a PDF. Not the whole statement. The day is taken from the payment.",
        bank_tag="📎 no receipt — a file is attached instead",
        ph_over='{a} is handed in — more than the total of the receipt, {b}', ph_kind='handed in as «{c}», but the receipt is from {k} ({w}) — look at the lines of the receipt', ph_mixed='besides fuel there are other purchases on the receipt: fuel {a}, the rest {b}', ph_mixed_over=' — more is handed in than the fuel costs', kinds={'grocery': 'a grocery shop', 'cafe': 'a café', 'pharmacy': 'a pharmacy', 'station': 'a fuel station', 'building': 'a building-materials shop'}, e_over='The total on the receipt is {b}, and you wrote {a} — more than on the receipt. Correct the amount and send again. If the amount is right after all, send it again the same way: the receipt goes on with a note.', e_not_pay="This looks like an invoice or a shop's receipt, not a payment from the bank. Hand in the bank's confirmation of the payment. If it is the payment after all, send it again the same way: it goes on with a note.", e_bank_day='The date of the payment could not be read — choose the day and send again.', locked='The sign-in has closed: the page was open too long. The sign-in opens now — confirm and send again.', s1b='1 · Payment from the bank', bk_doc="the file looks like an invoice or a shop's receipt, not a payment from the bank", bk_kind='handed in as «{c}», but the payee in the file is {k} ({w})',
        e_bank_pdf="«Receipt lost»: the bank's confirmation as a PDF",
        e_stmt="This looks like a whole statement — it shows other payments. Hand in the confirmation of this ONE payment.",
        bk_line="📎 no receipt — a file is attached instead, nobody has checked it",
        bk_read="the file says: {x}",
        bk_unread="the file could not be read — look at it yourself",
        bk_sum="the bank shows {a}, handed in {b}",
        bk_dup="the same amount is already handed in: {x}",
        bk_card="the company's own card paid {a} that day — look whether it is the same purchase",
        bk_found="the receipt itself may be in the company's documents: {x}",
        m_pdf="the payment from the bank"),
    "ru": dict(
        hist="Весь путь чека",
        twice="❗ Подан второй раз",
        b_write="💬 Написать",
        b_open="🧾 Открыть чек",
        l_no2="не принят второй раз",
        fin="Отклонён окончательно · подан: {a}, отклонён: {b}",
        l_slip="чек выбит",
        like="Есть чек с тем же числом и суммой",
        s5="5 · Число на чеке",
        day_same="✅ Совпадает: {d}",
        day_other="📅 Другое число",
        tm="Время на чеке, если видно",
        m_day="числа на чеке",
        twin="Такой чек уже есть: {d}, {a}, отклонён. Это он же?",
        twin_y="🔁 Он же, подать ещё раз",
        twin_n="Нет, другой чек",
        twin_t="Поясните, почему чек рабочий",
        e_tm="Время указано неверно",
        x_other="участник говорит, что это другой чек, не отклонённый {d}, {a}",
        back_all="← Чеки",
        only_one="Вы вошли как {n}. Такого чека нет, или он вам не открыт. Если уведомление было для другого входа, откройте его личную ссылку в этой же вкладке: после входа чек откроется сам.",
        no_food="Личные покупки сюда не подаются: сохраните чек у себя. Обычная вода для работы идёт в «Материалы».",
        e_old="Чек от {x} система не примет: принимаются чеки с {d}. Для учёта отправьте его бухгалтеру письмом. Если на чеке другая дата, переснимите его так, чтобы дату было хорошо видно.",
        h_old="Принимаются чеки с {d}, по дате на самом чеке.",
        w_old="Не принят: дата на чеке слишком старая для системы. Для учёта отправьте его бухгалтеру письмом.",
        w_none="Чек закрыт: пояснения не было до {d}. Через систему его больше не подать.",
        n_old="🧾 Ваш чек от {x} не принят: дата слишком старая для системы. Отправьте его бухгалтеру письмом — «Чеки».",
        n_none="🧾 Ваш чек закрыт: пояснения не было в срок — «Чеки».",
        n_xd="🧾 В вашем чеке компьютер нашёл расхождение — поясните до {d}, иначе чек закроется: «Чеки».",
        ph_noday="дата на чеке не прочиталась — посмотрите на фото, что чек свежий",
        g_person="👤 У участника — ждём его ответа",
        only_team="Вы вошли как {n}. Этот список видят те, кто подтверждает чеки, поэтому для вас здесь ничего нет. Если уведомление было для другого входа, откройте его личную ссылку в этой же вкладке: после входа чек откроется сам.",
        only_acc="Вы вошли как {n}. Этот список видят бухгалтер и управляющий, поэтому для вас здесь ничего нет. Если уведомление было для другого входа, откройте его личную ссылку в этой же вкладке: после входа чек откроется сам.",
        b_again="🔁 Подать ещё раз", again_ph="почему чек рабочий — до 150 знаков", l_again="подан ещё раз",
        n_no_can="🧾 Ваш чек не принят. Подать его ещё раз можно до {d} — «Чеки».", n_no_fin="🧾 Ваш чек не принят. Он в архиве, подать его снова нельзя — «Чеки».", n_again="🧾 {n}: отклонённый чек подан ещё раз — решение за вами в «Чеках».",
        e_late="Срок прошёл: подать этот чек ещё раз можно было до {d}.", not_sent="⛔ Чек не отправлен.",
        g_do="❗ Нужно ваше действие", g_new="◷ На проверке", g_pay="✓ Подтверждены, ждут возмещения", g_not="✕ Не приняты", g_arch="🗄 Архив: не приняты",



        none_team="Решать сейчас нечего.", g_after="Дальше в работе", e_q="Напишите вопрос здесь", kept="Вход закрылся. Текст сохранён: подтвердите вход, и чек откроется снова.", draft="Сохранено на этом телефоне, ещё не отправлено", draft_new="Набранное на месте. Добавьте фото ещё раз.",
        arch="отключён", arch_since="отключён {d}",
        title="Чеки", card="🧾 Чеки", card_wait="ждут вас: {n}", card_sub="подать чек", back="← Сегодня", push="🧾 Чеки: есть новое",
        t_new="＋ Новый чек", t_mine="Мои чеки", t_team="Подтвердить", t_acc="Для бухгалтера",
        h_mine="Мои чеки", h_closed="🗄 Закрытые чеки",  h_team="Чеки моих людей", h_acc="Чеки для бухгалтера", none="Здесь пока пусто.",
        s1="1 · Фото чека", s2="2 · Сумма", s3="3 · На что", s4="4 · Куда отнести", pick="Сфотографировать или выбрать файл",
        note="Пометка (необязательно)", place_ph="объект, адрес или место", other_ph="своими словами", send="Отправить чек",
        miss="Не хватает: {x}", m_photo="фото", m_sum="суммы", m_cat="на что", m_place="куда отнести", sending="Отправляю…",
        cats=dict(fuel="⛽ Топливо", materials="🧱 Материалы", tools="🛠 Инструмент", workwear="🧤 Перчатки и спецодежда", transport="🚌 Транспорт, парковка",
                  food="🍽 Питание", office="🖇 Офис", other="… Другое"),
        st=dict(new="ждёт подтверждения", q="вопрос", ok="к возмещению", no="не принят", paid="возмещён", x="требует пояснения", xa="ждёт решения"),
        open="чек", csv_head=("День", "Кто", "На что", "Куда отнести", "Сумма", "Возмещено", "Состояние", "Подтвердил", "Пометка"), go_open="🧾 Открыть чеки", you="вы",
        b_ok="✅ Подтвердить", b_no="⛔ Отклонить", b_q="❓ Вопрос", b_paid="💶 Возмещено", b_part="✂ Часть суммы", b_send="Отправить",
        b_got="✅ Деньги пришли", b_claim="❓ Ещё не пришли", b_answer="✏ Ответить", why_ph="причина — одной строкой", q_ph="ваш вопрос",
        a_ph="ваш ответ", sum_ph="сумма", part_of="возмещено {a} из {b} · не возмещено {c}", claim="участник: деньги не пришли",
        g_wait="Ждут решения", g_ok="К возмещению", g_before="Ещё не подтверждены",
        g_paid="Возмещено за 2 месяца", g_no="Отклонены", total="итого",
        b_explain="✏ Пояснить", x_ph="ваше пояснение — до 150 знаков", g_x="Чеки с пояснением — решение за вами", l_x="пояснение", l_hold="задержан компьютером", ok_x="одобрен с пояснением", n_x="🧾 В вашем чеке компьютер нашёл расхождение — поясните в «Чеках».", n_xa="🧾 {n} пояснил(а) чек — решение за вами в «Чеках».", e_no_again="По этому чеку решение окончательное — подать его снова через систему нельзя, обратитесь в службу поддержки.", l_add="подан", l_ok="подтверждён", l_no="не принят", l_q="вопрос", l_a="ответ", l_paid="возмещён", l_got="деньги пришли", l_claim="деньги не пришли",
        n_acc_new="🧾 {n} подал(а) чек — он ждёт подтверждения. Его путь виден в «Чеках».", n_new="🧾 {n} подал(а) чек — откройте «Чеки», чтобы подтвердить.", n_acc="🧾 Подтверждённый чек ({n}) ждёт возмещения — «Чеки».",
        n_q="🧾 Вопрос по вашему чеку — ответьте в «Чеках».",
        n_a="🧾 {n} ответил(а) на вопрос по чеку — «Чеки».", n_paid="🧾 Ваш чек отмечен как возмещённый — «Чеки».",
        n_claim="🧾 {n}: возмещение не пришло — «Чеки».",
        ok="Готово", fail="Не вышло — попробуйте ещё раз", offline="Нет связи — попробуйте ещё раз",
        e_sum="Сумма: число больше 0", e_place="Напишите, куда отнести: объект, адрес или место", e_cat="Выберите, на что",
        e_cat_txt="«Другое»: напишите в двух словах, на что", e_day="День указан неверно", e_type="Только фото (JPEG, PNG) или PDF",
        e_boss="Отклоняет чек только управляющий — остальные спрашивают кнопкой «❓ Вопрос»", e_limit="За последний час от вас принято {n} чеков — это предел. Следующий можно подать после {t}. Если чеков на деле больше, скажите управляющему.",
        n_more="🧾 Ещё новых чеков: {n} — «Чеки».", n_no_ok="🧾 Чек ({n}), который вы подтвердили, отклонён управляющим — «Чеки».", why_opt="причина — по желанию",
        ph_total="✓ сумма совпала с итогом чека", ph_ok="✓ сумма есть на фото", ph_part="{a} на фото есть, но это не итог чека: итог {b}", ph_no="суммы {a} на фото нет · на фото: {s} — посмотрите сами",
        ph_unread="фото не читается — посмотрите сами", ph_fuel="подан как топливо, а топлива на чеке не видно", ph_old="чек от {x} — старше 30 дней", ph_later="дата на чеке, {x}, позже дня покупки",
        ph_same="такой же чек уже есть в системе: {x}", ph_abroad="чек из другой страны: {x}", ph_town="город на чеке — {x}, а чек отнесён к: {y}",
        e_big="Файл больше {n} МБ", e_right="Этот шаг не ваш", e_state="Чек уже на другом шаге — обновите страницу",
        e_why="Напишите причину одной строкой", e_part="Часть — меньше всей суммы и больше 0", e_own="Свой чек никто не подтверждает сам",
        bank_cb="🏦 Чек потерян — подаю подтверждение банка об этом ОДНОМ платеже",
        bank_hint="Из истории платежей вашего банка: один платёж, сохранённый в PDF. Не всю выписку. День берётся из платежа.",
        bank_tag="📎 чека нет — вместо него приложен файл",
        ph_over='вписано {a} — больше итога чека {b}', ph_kind='подан как «{c}», а чек — {k} ({w}): посмотрите строки чека', ph_mixed='на чеке кроме топлива есть другие покупки: топливо {a}, остальное {b}', ph_mixed_over=' — вписано больше, чем стоит топливо', kinds={'grocery': 'из продуктового магазина', 'cafe': 'из кафе', 'pharmacy': 'из аптеки', 'station': 'с заправки', 'building': 'из строительного магазина'}, e_over='На чеке итог {b}, а вписано {a} — больше, чем на чеке. Исправьте сумму и подайте ещё раз. Если сумма всё же верная, подайте ещё раз так же: чек уйдёт на проверку с пометкой.', e_not_pay='Это похоже на счёт или чек продавца, а не на платёж из банка. Подайте подтверждение платежа из банка. Если это всё же платёж, подайте ещё раз так же: уйдёт на проверку с пометкой.', e_bank_day='Дата платежа не прочиталась — выберите день и подайте ещё раз.', locked='Вход закрылся: страница была открыта слишком долго. Сейчас откроется вход — подтвердите и подайте ещё раз.', s1b='1 · Платёж из банка', bk_doc='файл похож на счёт или чек продавца, а не на платёж из банка', bk_kind='подан как «{c}», а получатель в файле — {k} ({w})',
        e_bank_pdf="«Чек потерян»: подтверждение банка — в PDF",
        e_stmt="Похоже на всю выписку — в ней видны другие платежи. Подайте подтверждение этого ОДНОГО платежа.",
        bk_line="📎 чека нет — вместо него приложен файл, его никто не проверял",
        bk_read="в файле написано: {x}",
        bk_unread="файл не читается — посмотрите сами",
        bk_sum="в банке {a}, подано {b}",
        bk_dup="такая же сумма уже подана: {x}",
        bk_card="в тот день карта фирмы заплатила {a} — проверьте, не та же ли это покупка",
        bk_found="сам чек, возможно, есть в документах фирмы: {x}",
        m_pdf="платёж из банка"),
    "lv": dict(
        hist="Viss čeka ceļš",
        twice="❗ Iesniegts otro reizi",
        b_write="💬 Rakstīt",
        b_open="🧾 Atvērt čeku",
        l_no2="noraidīts otro reizi",
        fin="Noraidīts galīgi · iesniegts: {a}, noraidīts: {b}",
        l_slip="čeks izsniegts",
        like="Ir čeks ar to pašu datumu un summu",
        s5="5 · Datums uz čeka",
        day_same="✅ Sakrīt: {d}",
        day_other="📅 Cits datums",
        tm="Laiks uz čeka, ja redzams",
        m_day="datuma uz čeka",
        twin="Šāds čeks jau ir: {d}, {a}, noraidīts. Vai tas ir tas pats?",
        twin_y="🔁 Tas pats, iesniegt vēlreiz",
        twin_n="Nē, cits čeks",
        twin_t="Paskaidrojiet, kāpēc tas ir darba čeks",
        e_tm="Laiks norādīts nepareizi",
        x_other="dalībnieks saka, ka tas ir cits čeks, nevis noraidītais {d}, {a}",
        back_all="← Čeki",
        only_one="Jūs esat pieteicies kā {n}. Šāda čeka nav, vai arī tas jums nav pieejams. Ja paziņojums bija citam lietotājam, atveriet viņa personīgo saiti šajā pašā cilnē: pēc pieteikšanās čeks atvērsies pats.",
        no_food="Personīgos pirkumus šeit neiesniedz: saglabājiet čeku pie sevis. Parasts ūdens darbam ir sadaļā «Materiāli».",
        e_old="Čeku ar datumu {x} sistēma nepieņem: tiek pieņemti čeki no {d}. Uzskaitei nosūtiet to grāmatvedim e-pastā. Ja uz čeka ir cits datums, nofotografējiet to vēlreiz tā, lai datums būtu labi redzams.",
        h_old="Tiek pieņemti čeki no {d} pēc datuma uz paša čeka.",
        w_old="Nav pieņemts: datums uz čeka sistēmai ir pārāk vecs. Uzskaitei nosūtiet to grāmatvedim e-pastā.",
        w_none="Čeks ir slēgts: līdz {d} paskaidrojuma nebija. Sistēmā to vairs iesniegt nevar.",
        n_old="🧾 Jūsu čeks ar datumu {x} nav pieņemts: sistēmai tas ir pārāk vecs. Nosūtiet to grāmatvedim e-pastā — «Čeki».",
        n_none="🧾 Jūsu čeks ir slēgts: paskaidrojums netika saņemts laikā — «Čeki».",
        n_xd="🧾 Dators jūsu čekā atrada neatbilstību — paskaidrojiet līdz {d}, citādi čeks tiks slēgts: «Čeki».",
        ph_noday="datumu uz čeka nevarēja nolasīt — apskatiet foto, vai čeks ir nesens",
        g_person="👤 Pie dalībnieka — gaidām atbildi",
        only_team="Jūs esat pieteicies kā {n}. Šo sarakstu redz tie, kas apstiprina čekus, tāpēc jums šeit nekā nav. Ja paziņojums bija citam lietotājam, atveriet viņa personīgo saiti šajā pašā cilnē: pēc pieteikšanās čeks atvērsies pats.",
        only_acc="Jūs esat pieteicies kā {n}. Šo sarakstu redz grāmatvedis un vadītājs, tāpēc jums šeit nekā nav. Ja paziņojums bija citam lietotājam, atveriet viņa personīgo saiti šajā pašā cilnē: pēc pieteikšanās čeks atvērsies pats.",
        b_again="🔁 Iesniegt vēlreiz", again_ph="kāpēc tas ir darba čeks — līdz 150 zīmēm", l_again="iesniegts vēlreiz",
        n_no_can="🧾 Jūsu čeks nav pieņemts. To var iesniegt vēlreiz līdz {d} — «Čeki».", n_no_fin="🧾 Jūsu čeks nav pieņemts. Tas ir arhīvā, atkārtoti iesniegt nevar — «Čeki».", n_again="🧾 {n}: noraidīts čeks iesniegts vēlreiz — lēmums jūsu sadaļā «Čeki».",
        e_late="Termiņš ir pagājis: šo čeku varēja iesniegt vēlreiz līdz {d}.", not_sent="⛔ Čeks nav nosūtīts.",
        g_do="❗ Vajadzīga jūsu rīcība", g_new="◷ Tiek pārbaudīti", g_pay="✓ Apstiprināti, gaida atmaksu", g_not="✕ Nav pieņemti", g_arch="🗄 Arhīvs: nav pieņemti",



        none_team="Šobrīd nav nekā izlemjama.", g_after="Tālāk darbā", e_q="Rakstiet jautājumu šeit", kept="Pieteikšanās ir aizvērusies. Teksts ir saglabāts: apstipriniet pieteikšanos, un čeks atvērsies vēlreiz.", draft="Saglabāts šajā telefonā, vēl nav nosūtīts", draft_new="Ievadītais ir vietā. Pievienojiet foto vēlreiz.",
        arch="atslēgts", arch_since="atslēgts {d}",
        title="Čeki", card="🧾 Čeki", card_wait="gaida jūs: {n}", card_sub="iesniegt čeku", back="← Šodien", push="🧾 Čeki: ir jaunumi",
        t_new="＋ Jauns čeks", t_mine="Mani čeki", t_team="Apstiprināt", t_acc="Grāmatvedim",
        h_mine="Mani čeki", h_closed="🗄 Slēgtie čeki",  h_team="Manu cilvēku čeki", h_acc="Čeki grāmatvedim", none="Šeit vēl nekā nav.",
        s1="1 · Čeka foto", s2="2 · Summa", s3="3 · Par ko", s4="4 · Uz ko attiecas", pick="Nofotografēt vai izvēlēties failu",
        note="Piezīme (nav obligāta)", place_ph="objekts, adrese vai vieta", other_ph="saviem vārdiem", send="Nosūtīt čeku",
        miss="Trūkst: {x}", m_photo="foto", m_sum="summas", m_cat="par ko", m_place="uz ko attiecas", sending="Sūtu…",
        cats=dict(fuel="⛽ Degviela", materials="🧱 Materiāli", tools="🛠 Instrumenti", workwear="🧤 Cimdi un darba apģērbs", transport="🚌 Transports, stāvvieta",
                  food="🍽 Ēdināšana", office="🖇 Birojs", other="… Cits"),
        st=dict(new="gaida apstiprinājumu", q="jautājums", ok="pie grāmatveža", no="noraidīts", paid="atmaksāts", x="vajag jūsu paskaidrojumu", xa="gaida lēmumu"),
        open="čeks", csv_head=("Diena", "Kas", "Par ko", "Kur attiecināt", "Summa", "Atmaksāts", "Stāvoklis", "Apstiprināja", "Piezīme"), go_open="🧾 Atvērt čekus", you="jūs",
        b_ok="✅ Apstiprināt", b_no="⛔ Noraidīt", b_q="❓ Jautājums", b_paid="💶 Atmaksāts", b_part="✂ Daļa summas", b_send="Nosūtīt",
        b_got="✅ Nauda saņemta", b_claim="❓ Vēl nav saņemta", b_answer="✏ Atbildēt", why_ph="iemesls — vienā rindā", q_ph="jūsu jautājums",
        a_ph="jūsu atbilde", sum_ph="summa", part_of="atmaksāts {a} no {b} · nav atmaksāts {c}", claim="dalībnieks: nauda nav saņemta",
        g_wait="Gaida lēmumu", g_ok="Atmaksājami", g_before="Vēl nav apstiprināti",
        g_paid="Atmaksāts pēdējos 2 mēnešos", g_no="Noraidīti", total="kopā",
        b_explain="✏ Paskaidrot", x_ph="jūsu paskaidrojums — līdz 150 zīmēm", g_x="Čeki ar paskaidrojumu — lēmums jūsu", l_x="paskaidrojums", l_hold="aizturēts ar datoru", ok_x="apstiprināts ar paskaidrojumu", n_x="🧾 Dators jūsu čekā atrada neatbilstību — paskaidrojiet sadaļā «Čeki».", n_xa="🧾 {n} paskaidroja čeku — lēmums jūsu sadaļā «Čeki».", e_no_again="Lēmums par šo čeku ir galīgs — atkārtoti iesniegt sistēmā nevar; sazinieties ar atbalsta dienestu.", l_add="iesniegts", l_ok="apstiprināts", l_no="noraidīts", l_q="jautājums", l_a="atbilde", l_paid="atmaksāts", l_got="nauda saņemta", l_claim="nauda nav saņemta",
        n_acc_new="🧾 {n} iesniedza čeku — tas gaida apstiprinājumu. Tā ceļš redzams sadaļā «Čeki».", n_new="🧾 {n} iesniedza čeku — atveriet «Čeki», lai apstiprinātu.", n_acc="🧾 Apstiprināts čeks ({n}) gaida atmaksu — «Čeki».",
        n_q="🧾 Jautājums par jūsu čeku — atbildiet sadaļā «Čeki».",
        n_a="🧾 {n} atbildēja uz jautājumu par čeku — «Čeki».", n_paid="🧾 Jūsu čeks atzīmēts kā atmaksāts — «Čeki».",
        n_claim="🧾 {n}: atmaksa nav saņemta — «Čeki».",
        ok="Gatavs", fail="Neizdevās — mēģiniet vēlreiz", offline="Nav savienojuma — mēģiniet vēlreiz",
        e_sum="Summa: skaitlis, lielāks par 0", e_place="Uzrakstiet, uz ko attiecas: objekts, adrese vai vieta", e_cat="Izvēlieties, par ko",
        e_cat_txt="«Cits»: uzrakstiet dažos vārdos, par ko", e_day="Diena neizskatās pareiza", e_type="Tikai foto (JPEG, PNG) vai PDF",
        e_boss="Čeku noraida tikai vadītājs — pārējie jautā ar «❓ Jautājums»", e_limit="Pēdējā stundā no jums pieņemti {n} čeki — tā ir robeža. Nākamo var iesniegt pēc {t}. Ja čeku tiešām ir vairāk, pasakiet vadītājam.",
        n_more="🧾 Vēl jauni čeki: {n} — «Čeki».", n_no_ok="🧾 Čeku ({n}), ko jūs apstiprinājāt, vadītājs ir noraidījis — «Čeki».", why_opt="iemesls — pēc izvēles",
        ph_total="✓ summa sakrīt ar čeka kopsummu", ph_ok="✓ summa ir redzama fotoattēlā", ph_part="{a} fotoattēlā ir, bet tā nav čeka kopsumma: kopsumma ir {b}", ph_no="summas {a} fotoattēlā nav · fotoattēlā: {s} — apskatiet paši",
        ph_unread="fotoattēlu neizdevās nolasīt — apskatiet paši", ph_fuel="iesniegts kā degviela, bet degviela čekā nav redzama", ph_old="čeks ir no {x} — vecāks par 30 dienām", ph_later="datums čekā, {x}, ir vēlāks par pirkuma dienu",
        ph_same="tāds pats čeks jau ir sistēmā: {x}", ph_abroad="čeks ir no citas valsts: {x}", ph_town="pilsēta čekā — {x}, bet čeks attiecināts uz: {y}",
        e_big="Fails ir lielāks par {n} MB", e_right="Šis solis nav jūsu", e_state="Čeks jau ir citā solī — pārlādējiet lapu",
        e_why="Uzrakstiet iemeslu vienā rindā", e_part="Daļa — mazāka par visu summu un lielāka par 0", e_own="Savu čeku neviens neapstiprina pats",
        bank_cb="🏦 Čeks pazaudēts — iesniedzu bankas apstiprinājumu par šo VIENU maksājumu",
        bank_hint="No jūsu bankas maksājumu vēstures: viens maksājums, saglabāts PDF. Ne viss konta izraksts. Diena tiek ņemta no maksājuma.",
        bank_tag="📎 čeka nav — tā vietā pievienots fails",
        ph_over='ierakstīts {a} — vairāk nekā čeka kopsumma {b}', ph_kind='iesniegts kā «{c}», bet čeks ir {k} ({w}) — apskatiet čeka rindas', ph_mixed='čekā bez degvielas ir citi pirkumi: degviela {a}, pārējais {b}', ph_mixed_over=' — ierakstīts vairāk, nekā maksā degviela', kinds={'grocery': 'no pārtikas veikala', 'cafe': 'no kafejnīcas', 'pharmacy': 'no aptiekas', 'station': 'no degvielas uzpildes stacijas', 'building': 'no būvmateriālu veikala'}, e_over='Čekā kopsumma ir {b}, bet ierakstīts {a} — vairāk nekā čekā. Izlabojiet summu un iesniedziet vēlreiz. Ja summa tomēr ir pareiza, iesniedziet vēlreiz tāpat: čeks aizies pārbaudei ar piezīmi.', e_not_pay='Tas izskatās pēc rēķina vai pārdevēja čeka, nevis bankas maksājuma. Iesniedziet bankas maksājuma apstiprinājumu. Ja tas tomēr ir maksājums, iesniedziet vēlreiz tāpat: aizies pārbaudei ar piezīmi.', e_bank_day='Maksājuma datumu neizdevās nolasīt — izvēlieties dienu un iesniedziet vēlreiz.', locked='Pieteikšanās ir aizvērusies: lapa bija atvērta pārāk ilgi. Tūlīt atvērsies pieteikšanās — apstipriniet un iesniedziet vēlreiz.', s1b='1 · Maksājums no bankas', bk_doc='fails izskatās pēc rēķina vai pārdevēja čeka, nevis bankas maksājuma', bk_kind='iesniegts kā «{c}», bet saņēmējs failā ir {k} ({w})',
        e_bank_pdf="«Čeks pazaudēts»: bankas apstiprinājums PDF formātā",
        e_stmt="Izskatās pēc visa konta izraksta — tajā redzami citi maksājumi. Iesniedziet šī VIENA maksājuma apstiprinājumu.",
        bk_line="📎 čeka nav — tā vietā pievienots fails, to neviens nav pārbaudījis",
        bk_read="failā rakstīts: {x}",
        bk_unread="failu neizdevās nolasīt — apskatiet paši",
        bk_sum="bankā {a}, iesniegts {b}",
        bk_dup="tāda pati summa jau iesniegta: {x}",
        bk_card="tajā dienā uzņēmuma karte samaksāja {a} — pārbaudiet, vai tas nav tas pats pirkums",
        bk_found="pats čeks, iespējams, ir uzņēmuma dokumentos: {x}",
        m_pdf="maksājums no bankas"),
}


def tx(cfg):
    return TEXT.get(C.lang_of(cfg)) or TEXT["en"]


def scfg(cfg):
    r = (C.ccfg(cfg).get("receipts") or {})
    cats = [c for c in (r.get("categories") or []) if c in CATS]
    if cats and "other" not in cats:
        cats.append("other")
    try:
        per = int(r.get("per_hour", PER_HOUR))
    except (TypeError, ValueError):
        per = PER_HOUR
    past = r.get("past_months", PAST_MONTHS)
    past = past if isinstance(past, int) and not isinstance(past, bool) and -1 <= past <= 24 else PAST_MONTHS
    return {"past_months": past, "enabled": r.get("enabled") is True, "categories": cats or [c for c in CATS if c not in ON_REQUEST], "currency": str(r.get("currency") or "€")[:4],
            "per_hour": per if 0 <= per <= 1000 else PER_HOUR, "photo_check": r.get("photo_check") is not False,
            "scanner": r.get("scanner") is not False,
            "acc_new": r.get("acc_new") is not False,
            "boss_new": r.get("boss_new") is not False,          # 1.1.32: the manager hears about every new receipt, not only the nearest one above
            "explain": r.get("explain") is True,                 # 1.1.0: a mismatch found by the computer → the person explains → the accountant decides
            "towns": [str(x)[:40] for x in (r.get("towns") or []) if isinstance(x, str)][:200],
            "shops": {k: [str(x)[:40] for x in v if isinstance(x, str)][:200] for k, v in (r.get("shops") or {}).items()
                      if k in RP.KINDS and isinstance(v, list)} if isinstance(r.get("shops"), dict) else {}}        # 1.0.5: the accountant hears about a receipt when it is handed in


def enabled(cfg):
    return TC.enabled(cfg) and scfg(cfg)["enabled"]


def home(cfg):
    """The folder with the base and the photos. Default ~/.floktron/receipts — outside any synced cloud folder."""
    d = os.path.expanduser(str((C.ccfg(cfg).get("receipts") or {}).get("dir") or ""))
    return d if d and os.path.isabs(d) else os.path.join(os.path.expanduser("~"), ".floktron", "receipts")


def files_dir(cfg):
    return os.path.join(home(cfg), "files")


def _db(cfg):
    d = home(cfg)
    os.makedirs(d, mode=0o700, exist_ok=True)
    path = os.path.join(d, "receipts.db")
    new = not os.path.exists(path)
    con = sqlite3.connect(path, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE IF NOT EXISTS rc(id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, day TEXT, cat TEXT, cat_txt TEXT, place TEXT,
            amount REAL, note TEXT, fid TEXT, mime TEXT, state TEXT, back TEXT, ts REAL, ok_by TEXT, ok_ts REAL, paid_by TEXT,
            paid_ts REAL, paid REAL, got_ts REAL, claim_ts REAL);
        CREATE TABLE IF NOT EXISTS rlog(id INTEGER PRIMARY KEY AUTOINCREMENT, rc INTEGER, ts REAL, by TEXT, what TEXT, text TEXT);
        CREATE TABLE IF NOT EXISTS photo(rc INTEGER PRIMARY KEY, k TEXT, v INTEGER, data TEXT);
        CREATE TABLE IF NOT EXISTS quiet(pid TEXT PRIMARY KEY, ts REAL, n INTEGER, g TEXT);
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v INTEGER);
        CREATE INDEX IF NOT EXISTS rc_who ON rc(who, ts);
        CREATE INDEX IF NOT EXISTS rlog_rc ON rlog(rc, id);
    """)
    if "bank" not in {c[1] for c in con.execute("PRAGMA table_info(rc)")}:   # «🏦 Receipt lost»: a base of 1.0.2 gets the column
        con.execute("ALTER TABLE rc ADD COLUMN bank TEXT")
    if "no_n" not in {c[1] for c in con.execute("PRAGMA table_info(rc)")}:   # how many times declined, when, and the record that took its place
        for c in ("no_n INTEGER", "no_ts REAL", "next INTEGER"):
            con.execute("ALTER TABLE rc ADD COLUMN " + c)
    if "shut" not in {c[1] for c in con.execute("PRAGMA table_info(rc)")}:   # closed by the system: old — the date, none — no explanation in time
        con.execute("ALTER TABLE rc ADD COLUMN shut TEXT")
    if "tm" not in {c[1] for c in con.execute("PRAGMA table_info(rc)")}:     # the time on the receipt; prev: the declined one it was compared with (minus — «a different receipt»)
        for c in ("tm TEXT", "prev INTEGER"):
            con.execute("ALTER TABLE rc ADD COLUMN " + c)
    con.execute("INSERT OR IGNORE INTO kv(k, v) SELECT 'days_from', COALESCE(MAX(id), 0) FROM rc")     # what was handed in before this rule is not refused by its date
    con.execute("INSERT OR IGNORE INTO kv(k, v) VALUES('days_ts', ?)", (int(time.time()),))
    if new:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return at_rest.attach(con, at_rest.RECEIPTS)            # 1.1.8: notes, history and readings only in the encrypted form


def _q(cfg, sql, args=(), one=False):
    with _L:
        con = _db(cfg)
        try:
            cur = con.execute(sql, args)
            if sql.lstrip().upper().startswith("SELECT"):
                r = [dict(x) for x in cur.fetchall()]
                return (r[0] if r else None) if one else r
            return cur.lastrowid
        finally:
            con.close()


def _one(s, n):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def _log(cfg, rid, by, what, text=""):
    _q(cfg, "INSERT INTO rlog(rc,ts,by,what,text) VALUES(?,?,?,?,?)", (rid, time.time(), by, what, _one(text, 300)))


GO_RX = re.compile(r"^/m/receipts\?(g=(mine|team|acc)(#r\d{1,9})?|id=\d{1,9})$")      # the only links a notification of this module may carry


def _notify(cfg, pid, text, g="mine", rc=0):
    """One short line in the person's own channel (no amount) and a push with one fixed line.
    rc — the very receipt: the notification opens its own page, whatever step it is at by then; g — the list, when there is no single receipt."""
    to = f"/m/receipts?id={int(rc)}" if rc else "/m/receipts?g=" + g
    u = C.people(cfg).get(pid)
    if not u:
        return
    p = C.paths(cfg)
    C._append(p["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "person": pid, "text": text[:500], "buttons": [], "go": to})
    if u["channel"] == "email" and u["email"]:
        C._append(p["queue"], {"person": pid, "text": text[:500], "buttons": []})
    try:                                                      # 1.1.32: the person's own devices, as for a week or a message; «quiet» is respected
        if pid in TC.people(cfg) and not TC.quiet(cfg, pid) and TC._wpush(cfg, pid, "d", body=tx(cfg)["push"], to=to):
            return                                            # the phone has the signal — not a second one through ntfy
    except Exception:  # noqa: BLE001  # nosec B110 — a silent device never stops the receipt; the line is on the page anyway
        pass
    if not u["push"]:
        return
    out = cfg.get("_outbox")
    if out:
        C.push(cfg, u, "", out, text=tx(cfg)["push"])
    else:
        threading.Thread(target=C.push, args=(cfg, u, "", None, "", tx(cfg)["push"]), daemon=True).start()


def _own_lists(cfg):
    """1.0.7: the company's own towns and shops (channels.receipts.towns, .shops) for the reading of photos."""
    sc = scfg(cfg)
    RP.EXTRA_TOWNS, RP.EXTRA_SHOPS = sc["towns"], sc["shops"]


def _reader_dir(cfg):
    return os.path.join(home(cfg), "reader")


def _ocr(cfg):
    """A reader of pictures for «🏦 Receipt lost» (a screenshot from the bank), or None — no reader, or reading is off."""
    if not scfg(cfg)["photo_check"] or not RP.reader():
        return None
    return lambda data, mime: "\n".join(t for cf, y, t in (RP.read_now(data, mime, _reader_dir(cfg)) or []) if cf >= 0.3)


# ---------- which receipts are taken: by the date on the receipt, one rule without exceptions ----------
def _month(d, n):
    """The first day of the month n months away."""
    k = d.year * 12 + d.month - 1 + n
    return datetime.date(k // 12, k % 12 + 1, 1)


def taken_from(cfg, today=None):
    """The earliest date a receipt may carry, or None — no limit (channels.receipts.past_months: -1)."""
    n = scfg(cfg)["past_months"]
    return None if n < 0 else _month(today or datetime.date.today(), -n)


def lives_until(cfg, d):
    """The last day on which a receipt of the day d is still taken and can be explained, or None — no limit."""
    n = scfg(cfg)["past_months"]
    return None if n < 0 else _month(d, n + 1) - datetime.timedelta(days=1)


def _too_old(cfg, day):
    """→ the line for the person, or ''. day — a date or its text; an unreadable one is not judged."""
    first = taken_from(cfg)
    try:
        d = day if isinstance(day, datetime.date) else datetime.date.fromisoformat(str(day or ""))
    except ValueError:
        return ""
    return tx(cfg)["e_old"].format(x=f"{d:%d.%m.%Y}", d=f"{first:%d.%m.%Y}") if first and d < first else ""


def _rule_id(cfg):
    """The last receipt handed in before this rule came."""
    return (_q(cfg, "SELECT v FROM kv WHERE k='days_from'", one=True) or {"v": 0})["v"]


def _paper_day(cfg, r):
    """The date read from the photo of this receipt, or None. Never starts a reading; receipts older than the rule are not judged."""
    if r.get("bank") or r["id"] <= _rule_id(cfg):
        return None
    q = _q(cfg, "SELECT k, data FROM photo WHERE rc=?", (r["id"],), one=True)
    try:
        return datetime.date.fromisoformat(json.loads(q["data"]).get("day") or "") if q and str(q["k"]).startswith((r["fid"] or "-") + "|") else None
    except ValueError:
        return None


def explain_until(cfg, r):
    """The last day the person can explain a receipt held by the computer, or None — no limit.
    What was held before this rule gets the full time from the day the rule came: nobody loses a receipt without a warning."""
    since = (_q(cfg, "SELECT v FROM kv WHERE k='days_ts'", one=True) or {"v": 0})["v"]
    return lives_until(cfg, _paper_day(cfg, r) or datetime.date.fromtimestamp(max(r["ts"] or 0, since if r["id"] <= _rule_id(cfg) else 0) or time.time()))


def _shut(cfg, r, why, text, note):
    """The system closes a receipt: final, the record stays, no decision of a person is asked."""
    if not _step(cfg, r, "no", ", back=?, no_n=2, no_ts=?, shut=?", (r["state"], time.time(), why)):
        return False
    _log(cfg, r["id"], "⚙", "no", text)
    _notify(cfg, r["who"], note, rc=r["id"])
    return True


def _shut_old(cfg, r):
    """A receipt whose date was read only after it was handed in, and the date is too old."""
    d = _paper_day(cfg, r) if r and r["state"] in ("new", "ok", "x") and not r["ok_by"] and not r.get("no_n") else None
    end = lives_until(cfg, d) if d else None
    if not end or datetime.date.fromtimestamp(r["ts"] or 0) <= end:
        return False
    t = tx(cfg)
    return _shut(cfg, r, "old", t["w_old"], t["n_old"].format(x=f"{d:%d.%m.%Y}"))


def _shut_late(cfg, r, today=None):
    """A receipt that waited for an explanation longer than it may."""
    end = explain_until(cfg, r) if r["state"] == "x" else None
    if not end or (today or datetime.date.today()) <= end:
        return False
    t = tx(cfg)
    return _shut(cfg, r, "none", t["w_none"].format(d=f"{end:%d.%m}"), t["n_none"])


def sweep(cfg, today=None):
    """Closes what nobody explained in time. Called when somebody opens the receipts or the first page. → how many."""
    return sum(_shut_late(cfg, r, today) for r in _q(cfg, "SELECT * FROM rc WHERE state='x'"))


_AGAIN = {}                            # 1.0.7: who was already told «above the total» / «not a payment» → what they sent


def _pkey(r):
    return f'{r["fid"] or ""}|{r["amount"]}'


def _read_photo(cfg, r):
    """Read the photo of one receipt on this computer and keep the result (1.0.2, scripts/receipt_photo.py)."""
    if r["mime"] == "application/pdf":
        res = {"st": "unread", "v": RP.VERSION}
    else:
        _own_lists(cfg)
        with at_rest.plain_copy(os.path.join(files_dir(cfg), r["fid"]), os.path.join(home(cfg), "reader", "open")) as fp:
            res = RP.check(fp, r["amount"], os.path.join(home(cfg), "reader")) if fp else None   # 1.1.8: a plain copy only while it is read
    if res is not None:
        _q(cfg, "INSERT OR REPLACE INTO photo(rc, k, v, data) VALUES(?,?,?,?)", (r["id"], _pkey(r), RP.VERSION, json.dumps(res, ensure_ascii=False)))
        _shut_old(cfg, get(cfg, r["id"]))


def photo(cfg, r, wait=False):
    """What was read from the photo of this receipt, or None. Not read yet → read in the background, for the next opening."""
    if not scfg(cfg)["photo_check"] or not r["fid"] or not RP.reader():
        return None
    q = _q(cfg, "SELECT * FROM photo WHERE rc=?", (r["id"],), one=True)
    if q and q["k"] == _pkey(r) and q["v"] == RP.VERSION:
        try:
            return json.loads(q["data"])
        except ValueError:
            return None
    if wait:
        _read_photo(cfg, r)
        return photo(cfg, r) if _q(cfg, "SELECT 1 x FROM photo WHERE rc=? AND k=?", (r["id"], _pkey(r)), one=True) else None
    RP.start((home(cfg), r["id"]), lambda: _read_photo(cfg, r))
    return None


def _flags(cfg, r, res):
    others = []
    for q in _q(cfg, "SELECT rc, data FROM photo WHERE rc<>? AND v<=?", (r["id"], RP.VERSION)):          # a reading by older rules still tells the same paper receipt
        try:
            others.append((q["rc"], json.loads(q["data"])))
        except ValueError:
            pass
    return RP.flags(res, r["cat"], r["day"], others, str((cfg.get("company") or {}).get("country") or ""), r["place"], r["amount"])


def photo_items(cfg, r, P=None, sure=False):
    """[(text, warning?)] — what the computer read from the photo against what was typed, one thing per line; [] — nothing to say.
    sure — the person has already seen that the amount is above the total and sent it again: that line is no warning then."""
    res = photo(cfg, r)
    if not res:
        return []
    t, P = tx(cfg), P if P is not None else TC.people(cfg)
    if res["st"] == "unread":
        return [(t["ph_unread"], False)]
    out = []
    where = " · ".join(x for x in (res.get("shop") or "", res.get("date") or "") if x)
    if res["st"] == "ok":
        out.append(((t["ph_total"] if res.get("tot") else t["ph_ok"]) + (f" ({where})" if where else ""), False))
    elif res["st"] == "part":
        out.append((t["ph_part"].format(a=fmt(cfg, r["amount"]), b=fmt(cfg, res["tot"][0])), True))
    elif (RP.sure_total(res) or 0) + 0.004 < r["amount"] and RP.sure_total(res):
        pass                                            # 1.0.7: «above the total» below says it in one line
    else:
        out.append((t["ph_no"].format(a=fmt(cfg, r["amount"]), s=" · ".join(fmt(cfg, v) for v in res["sums"][:4])), not sure))
    for f in _flags(cfg, r, res):
        k, _, v = f.partition(":")
        if k in ("over", "kind", "mixed"):              # 1.0.7: the total, the kind of the shop, fuel and other purchases
            a, _, b = v.partition("|")
            if k == "over":
                out.append((t["ph_over"].format(a=fmt(cfg, r["amount"]), b=fmt(cfg, float(a))), not sure))
            elif k == "kind":
                out.append((t["ph_kind"].format(c=_cat(cfg, r), k=t["kinds"].get(a, a), w=b), True))
            else:
                b, _, more = b.partition("|")
                out.append((t["ph_mixed"].format(a=fmt(cfg, float(a)), b=fmt(cfg, float(b))) + (t["ph_mixed_over"] if more == "1" else ""), True))
            continue
        if k == "town":                                 # 1.0.7: the town on the receipt against the place it belongs to
            a, _, b = v.partition("|")
            out.append((t["ph_town"].format(x=a, y=b), True))
            continue
        if k == "same":
            o = get(cfg, int(v))
            v = (f'{_name(cfg, o["who"], P)}, {_dt(o["ts"])}, {t["st"].get(o["state"], "")}' if o else "")
        out.append((t["ph_" + k].format(x=v), k != "old"))   # an old receipt is a calm note: most often it was simply forgotten
    if res.get("day") == "" and scfg(cfg)["past_months"] >= 0:
        out.append((t["ph_noday"], False))
    return out


def photo_line(cfg, r, P=None):
    """The same in one line: (text, warning?)."""
    x = photo_items(cfg, r, P)
    return " · ".join(a for a, _ in x), any(w for _, w in x)


def _ring(cfg, pid, text, g, rc=0):
    """1.0.1 — «a new receipt» for the one who confirms or refunds: the first line goes at once; while QUIET_MIN has not
    passed the next ones are only counted, and then one «N more» follows (_tail). A hundred receipts — two lines."""
    now = time.time()
    with _L:
        q = _q(cfg, "SELECT * FROM quiet WHERE pid=?", (pid,), one=True)
        if q and now - (q["ts"] or 0) < QUIET_MIN * 60:
            _q(cfg, "UPDATE quiet SET n=?, g=? WHERE pid=?", ((q["n"] or 0) + 1, g, pid))
            return
        _q(cfg, "INSERT OR REPLACE INTO quiet(pid, ts, n, g) VALUES(?,?,0,?)", (pid, now, g))
    _notify(cfg, pid, text, g, rc)


def _tail(cfg, now=None):
    """The «N more» line after the quiet time. Called when somebody opens the receipts page or hands in a receipt."""
    now = now or time.time()
    with _L:
        rows = [q for q in _q(cfg, "SELECT * FROM quiet WHERE n>0") if now - (q["ts"] or 0) >= QUIET_MIN * 60]
        for q in rows:
            _q(cfg, "UPDATE quiet SET ts=?, n=0 WHERE pid=?", (now, q["pid"]))
    for q in rows:
        _notify(cfg, q["pid"], tx(cfg)["n_more"].format(n=q["n"]), q["g"] or "team")


# ---------------------------------------------------------------- who may do what
def boss_id(cfg, P=None):
    P = P if P is not None else TC.people(cfg)
    return next((i for i, u in P.items() if u["role"] == "boss"), None)


def accountants(cfg, P=None):
    """Who refunds: the people with accountant: true (1.0.9: not an assistant, acc_level: 1); none — the manager."""
    P = P if P is not None else TC.people(cfg)
    a = [i for i, u in P.items() if u.get("accountant") and u.get("acc_level") != 1]
    return a or [i for i in [boss_id(cfg, P)] if i]


def can_use(cfg, pid, P=None):
    P = P if P is not None else TC.people(cfg)
    return pid in P and not TC.is_guest(P[pid])


def above(cfg, who, P=None):
    """Who may confirm the receipt of `who`: everyone above them, and the manager."""
    P = P if P is not None else TC.people(cfg)
    out = [i for i in TC.chain(cfg, who, P) if i != who]
    b = boss_id(cfg, P)
    if b and b != who and b not in out:
        out.append(b)
    return out


def can_confirm(cfg, pid, r, P=None):
    return pid != r["who"] and pid in above(cfg, r["who"], P)


def can_refund(cfg, pid, r, P=None):
    """The accountant, never for their own receipt; the manager — for any (it is their company)."""
    P = P if P is not None else TC.people(cfg)
    return (P.get(pid) or {}).get("role") == "boss" or (pid in accountants(cfg, P) and pid != r["who"])


def sees_all(cfg, pid, P=None):
    P = P if P is not None else TC.people(cfg)
    return pid in accountants(cfg, P) or (P.get(pid) or {}).get("role") == "boss" or bool((P.get(pid) or {}).get("accountant"))


def assistant(cfg, pid, P=None):
    """1.0.9: an assistant accountant (acc_level: 1) sees the receipts of the last ASSIST_DAYS days, refunds nothing,
    downloads nothing."""
    P = P if P is not None else TC.people(cfg)
    u = P.get(pid) or {}
    return bool(u.get("accountant") and u.get("acc_level") == 1 and u.get("role") != "boss")


def _name(cfg, pid, P=None):
    P = P if P is not None else TC.people(cfg)
    if pid in P:
        return str(C.full_name(P.get(pid)) or pid)[:90]     # 1.1.5: a receipt is a paper for the books — work name (name in the books)
    try:                                                  # 1.0.3: switched off — the name stays, with «in the archive since»
        import team
        a = [(k, v) for k, v in team.archive_load(cfg).items() if k.rstrip("_") == str(pid)]
        if a:
            k, v = sorted(a, key=lambda x: str(x[1].get("archived") or ""))[-1]
            d = str(v.get("archived") or "")
            d = ".".join(reversed(d.split("-"))) if d else ""
            return f'{str(v.get("name") or pid)[:60]} ({tx(cfg)["arch_since"].format(d=d) if d else tx(cfg)["arch"]})'
    except Exception:  # noqa: BLE001
        pass
    return str(pid)[:60]


# ---------------------------------------------------------------- the receipt
def money(v):
    """'12,50' / '12.5' / ' 1 200,00 ' → 12.5; anything else → None."""
    s = re.sub(r"[\s €$]", "", str(v if v is not None else "")).replace(",", ".")
    if not re.fullmatch(r"\d{1,6}(\.\d{1,2})?", s):
        return None
    f = round(float(s), 2)
    return f if 0 < f <= MAX_SUM else None


def fmt(cfg, v):
    s = f"{float(v or 0):.2f}"
    return (s if C.lang_of(cfg) == "en" else s.replace(".", ",")) + " " + scfg(cfg)["currency"]


def _day(v, today=None):
    today = today or datetime.date.today()
    try:
        d = datetime.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None
    return d.isoformat() if today - datetime.timedelta(days=366) <= d <= today + datetime.timedelta(days=1) else None


def get(cfg, rid):
    try:
        return _q(cfg, "SELECT * FROM rc WHERE id=?", (int(rid),), one=True)
    except (TypeError, ValueError):
        return None


def add(cfg, pid, d):
    """Step one of the form: the fields. → (id, error). The receipt is seen by nobody until its photo arrives (attach)."""
    t, P = tx(cfg), TC.people(cfg)
    if not can_use(cfg, pid, P):
        return None, t["e_right"]
    per = scfg(cfg)["per_hour"]
    if per:                                                    # 1.0.1: a flood of receipts from one person stops here, with a plain line
        h = _q(cfg, "SELECT COUNT(*) n, MIN(ts) t FROM rc WHERE who=? AND state<>'draft' AND ts>?", (pid, time.time() - 3600), one=True)
        if h and h["n"] >= per:
            return None, t["e_limit"].format(n=h["n"], t=datetime.datetime.fromtimestamp(h["t"] + 3600).strftime("%H:%M"))
    amount, cat = money(d.get("amount")), str(d.get("cat") or "")
    if amount is None:
        return None, t["e_sum"]
    if cat not in scfg(cfg)["categories"]:
        return None, t["e_cat"]
    cat_txt = _one(d.get("cat_txt"), 60)
    if cat == "other" and len(cat_txt) < 2:
        return None, t["e_cat_txt"]
    place = _one(d.get("place"), 80)
    if len(place) < 2:
        return None, t["e_place"]
    day = _day(d.get("day") or datetime.date.today().isoformat())
    if not day:
        return None, t["e_day"]
    if _too_old(cfg, day):
        return None, _too_old(cfg, day)
    tm = str(d.get("tm") or "").strip()
    if tm and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", tm):
        return None, t["e_tm"]
    old = twin(cfg, pid, d) if d.get("same") in ("yes", "no") else None
    if old and d["same"] == "yes":                             # the same paper receipt with a new photo — the second try of the declined one
        if not can_again(cfg, old):
            return None, t["e_no_again"] if refusals(old) > 1 else t["e_late"].format(d=f"{again_until(cfg, old):%d.%m}")
        if len(_one(d.get("note"), 200)) < 2:
            return None, t["twin_t"]
    _q(cfg, "DELETE FROM rc WHERE state='draft' AND ts<?", (time.time() - DRAFT_HOURS * 3600,))
    rid = _q(cfg, "INSERT INTO rc(who,day,cat,cat_txt,place,amount,note,state,ts,bank) VALUES(?,?,?,?,?,?,?,?,?,?)",
             (pid, day, cat, cat_txt if cat == "other" else "", place, amount, _one(d.get("note"), 200), "draft", time.time(),
              ('{"day": 1}' if d.get("day") else "{}") if d.get("bank") is True else None))
    _q(cfg, "UPDATE rc SET tm=?, prev=? WHERE id=?", (tm or None, (old["id"] if d["same"] == "yes" else -old["id"]) if old else None, rid))
    return rid, ""


def twin(cfg, pid, d):
    """A receipt of the same person with the same day and amount that was declined and has not been handed in again — is it the same paper?
    There may be no photo reader here, so the person is asked; the answer goes with the form."""
    amount, day = money(d.get("amount")), _day(d.get("day") or datetime.date.today().isoformat())
    if amount is None or not day or d.get("bank") is True:
        return None
    return _q(cfg, "SELECT * FROM rc WHERE who=? AND day=? AND ABS(amount-?)<0.004 AND state='no' AND next IS NULL ORDER BY id DESC LIMIT 1", (pid, day, amount), one=True)


def attach(cfg, pid, rid, data):
    """Step two: the photo. With it the receipt goes on: to the people above, or — the manager's own, or with nobody
    above — straight to the accountant. → error text or ''."""
    t, P = tx(cfg), TC.people(cfg)
    r = get(cfg, rid)
    if not r or r["who"] != pid or r["state"] != "draft":
        return t["e_state"]
    mime = TC.sniff(data)
    if mime not in ("image/jpeg", "image/png", "application/pdf"):
        return t["e_type"]
    bank, me = None, (home(cfg), pid)
    if r.get("bank"):                                          # «🏦 Receipt lost»: the bank's confirmation of ONE payment
        if mime != "application/pdf" and not _ocr(cfg):
            return t["e_bank_pdf"]
        bank = bank_check(cfg, r, data, mime)
        if mime != "application/pdf" and not bank["read"]:     # a picture nothing could be read from is not a confirmation
            return t["e_bank_pdf"]
        if bank.get("statement"):
            return t["e_stmt"]
        if bank.get("doc") == "invoice" and _AGAIN.get(me) != ("doc", r["amount"]):
            _AGAIN[me] = ("doc", r["amount"])                  # 1.0.7: said once; the same again goes on with a note
            return t["e_not_pay"]
        if '"day"' not in (r.get("bank") or ""):               # the day is the day of the payment
            if not bank.get("date"):
                return t["e_bank_day"]
            if _too_old(cfg, bank["date"]):
                return _too_old(cfg, bank["date"])
            _q(cfg, "UPDATE rc SET day=? WHERE id=? AND state='draft'", (bank["date"], r["id"]))
    elif mime != "application/pdf" and scfg(cfg)["photo_check"]:
        _own_lists(cfg)
        said = {}
        tot = RP.over(data, mime, r["amount"], _reader_dir(cfg), said=said)
        if _too_old(cfg, said.get("day")):                     # not taken and not written down
            return _too_old(cfg, said["day"])
        if tot and _AGAIN.get(me) != ("over", r["amount"]):                                                # 1.0.7: above the total of the receipt — the person sees it at once
            _AGAIN[me] = ("over", r["amount"])
            return t["e_over"].format(a=fmt(cfg, r["amount"]), b=fmt(cfg, tot))
    sure = _AGAIN.pop(me, None) == ("over", r["amount"])       # the same amount sent again: it was seen and is meant
    if mime == "image/jpeg":
        data = TC.strip_jpeg(data)
    elif mime == "image/png":
        data = TC.strip_png(data)
    fid = secrets.token_hex(16)
    os.makedirs(files_dir(cfg), mode=0o700, exist_ok=True)
    at_rest.write_new(os.path.join(files_dir(cfg), fid), data)     # 1.1.8: the photo is encrypted on disk
    up = above(cfg, pid, P)
    state = "new" if up else "ok"
    hold = False
    _q(cfg, "UPDATE rc SET fid=?, mime=?, state=?, ts=?, bank=? WHERE id=? AND state='draft'",
       (fid, mime, state, time.time(), json.dumps(bank, ensure_ascii=False) if bank is not None else None, r["id"]))
    old = get(cfg, abs(r["prev"])) if r.get("prev") else None
    if old and r["prev"] > 0 and can_again(cfg, old) and _step(cfg, get(cfg, r["id"]), "xa", ", no_n=?", (refusals(old),)):
        _q(cfg, "UPDATE rc SET next=? WHERE id=?", (r["id"], old["id"]))
        _log(cfg, r["id"], pid, "again", r["note"])
        _tell_again(cfg, r, pid, P)
        photo(cfg, get(cfg, r["id"]))
        return ""
    _log(cfg, r["id"], pid, "add", t["bank_tag"] if bank is not None else t["x_other"].format(d=_dday(old["day"]), a=fmt(cfg, old["amount"])) if old else "")
    if bank is None and scfg(cfg)["photo_check"] and mime != "application/pdf" and _same_declined(cfg, get(cfg, r["id"]), pid, P):
        return ""
    if bank is None and scfg(cfg)["explain"] and mime != "application/pdf":
        hold = _hold(cfg, get(cfg, r["id"]), pid, P, sure)          # 1.1.0: read now — a mismatch goes back to the person first
    elif bank is None:
        photo(cfg, get(cfg, r["id"]))                         # 1.0.2: the photo is read in the background right away
    if hold:
        return ""
    n = _name(cfg, pid, P)
    _tail(cfg)
    if up:
        _ring(cfg, up[0], t["n_new"].format(n=n), "team", r["id"])     # the nearest one above; the others see it on their page
        rung, b = {pid, up[0]}, boss_id(cfg, P)
        if scfg(cfg)["boss_new"] and b and b not in rung:
            _ring(cfg, b, t["n_new"].format(n=n), "team", r["id"])
            rung.add(b)
        if scfg(cfg)["acc_new"]:                              # 1.0.5: the accountant hears at once and follows the path
            for a in accountants(cfg, P):
                if a not in rung:
                    _ring(cfg, a, t["n_acc_new"].format(n=n), "acc", r["id"])
    else:
        for a in accountants(cfg, P):
            if a != pid:
                _ring(cfg, a, t["n_acc"].format(n=n), "acc", r["id"])
    return ""


def docs_folder(cfg):
    """The company's documents the mail and gateway checks save (invoices.folder, default data/invoices/inbox)."""
    return os.path.abspath((cfg.get("invoices") or {}).get("folder") or os.path.join(C.data_dir(cfg), "invoices", "inbox"))


def bank_check(cfg, r, data, mime="application/pdf"):
    """«🏦 Receipt lost»: what the bank's PDF says and the checks against paying twice — computed once, when it is handed in.
    Only the fields are kept, never the text of the PDF (it is data, not instructions)."""
    LR.OCR = _ocr(cfg)
    b = LR.parse(data, mime)
    _own_lists(cfg)
    kind, word = RP.shop_kind([(1.0, 0.5, b["payee"])]) if b["payee"] else ("", "")
    amount, day = b["amount"] or r["amount"], b["date"] or r["day"]
    others = [{"id": o["id"], "sum": o["amount"], "date": o["day"]}
              for o in _q(cfg, "SELECT id, amount, day FROM rc WHERE id<>? AND state<>'draft'", (r["id"],))]
    inv = cfg.get("invoices") or {}
    S = LR.search(amount, day, b["payee"], others, LR.docs_in(docs_folder(cfg)),
                  LR.card_payments(inv.get("statements") or os.path.join(C.data_dir(cfg), "invoices", "statements"), str(inv.get("our_iban") or "")))
    return {"read": b["read"], "statement": b["statement"], "amount": b["amount"], "date": b["date"], "payee": b["payee"],
            "doc": b.get("doc") or "", "kind": kind, "word": word,
            "dup": S["dup"][:5], "card": [x["sum"] for x in S["company"]][:3],
            "found": [os.path.basename(x["path"])[:80] for x in S["found"]][:3]}


def bank_line(cfg, r, P=None):
    """(text, warning?) — the line «🏦 without a receipt» for the one who confirms or refunds."""
    t, P = tx(cfg), P if P is not None else TC.people(cfg)
    try:
        b = json.loads(r.get("bank") or "{}")
    except ValueError:
        b = {}
    out, warn = [t["bk_line"]], False
    if b.get("read"):
        bits = [fmt(cfg, b["amount"]) if b.get("amount") else "", ".".join(reversed(str(b.get("date") or "").split("-"))), b.get("payee") or ""]
        out.append(t["bk_read"].format(x=" · ".join(x for x in bits if x)))
        if b.get("amount") and abs(float(b["amount"]) - float(r["amount"])) > 0.01:
            out.append(t["bk_sum"].format(a=fmt(cfg, b["amount"]), b=fmt(cfg, r["amount"])))
            warn = True
    else:
        out.append(t["bk_unread"])
    if b.get("doc") == "invoice":                              # 1.0.7
        out.append(t["bk_doc"])
        warn = True
    if b.get("kind") in RP.NOT_FOR.get(r["cat"], ()):
        out.append(t["bk_kind"].format(c=_cat(cfg, r), k=t["kinds"].get(b["kind"], b["kind"]), w=b.get("word") or ""))
        warn = True
    dups = [o for o in (get(cfg, i) for i in b.get("dup") or []) if o]
    if dups:
        out.append(t["bk_dup"].format(x="; ".join(f'{_name(cfg, o["who"], P)}, {_dt(o["ts"])}, {t["st"].get(o["state"], "")}' for o in dups)))
        warn = True
    for a in b.get("card") or []:
        out.append(t["bk_card"].format(a=fmt(cfg, a)))
        warn = True
    if b.get("found"):
        out.append(t["bk_found"].format(x=", ".join(b["found"])))
        warn = True
    return " · ".join(out), warn


def refusals(r):
    """How many times this receipt was declined. Records made before the count: after an explanation it was final."""
    if r.get("no_n") is not None:
        return int(r["no_n"])
    return (2 if r.get("back") == "xa" else 1) if r["state"] == "no" else 0


def again_until(cfg, r):
    """The last day a declined receipt can be handed in once more: the end of the month in which it was declined."""
    ts = r.get("no_ts") or next((h["ts"] for h in reversed(history(cfg, r["id"])) if h["what"] == "no"), None) or r["ts"] or time.time()
    d = datetime.date.fromtimestamp(ts)
    return (d.replace(day=28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)


def can_again(cfg, r, today=None):
    """Declined once, and the month is not over: the person may hand it in once more."""
    return r["state"] == "no" and not r.get("next") and refusals(r) < 2 and (today or datetime.date.today()) <= again_until(cfg, r)


def _refuse(cfg, r, pid, text):
    """One refusal: counted, written down, told to the person together with what they can still do. → False — somebody was faster."""
    if not _step(cfg, r, "no", ", back=?, no_n=?, no_ts=?", (r["state"], refusals(r) + 1, time.time())):
        return False
    _log(cfg, r["id"], pid, "no", text)
    t, x = tx(cfg), get(cfg, r["id"])
    if x["who"] != pid:
        _notify(cfg, x["who"], t["n_no_can"].format(d=f"{again_until(cfg, x):%d.%m}") if can_again(cfg, x) else t["n_no_fin"], rc=r["id"])
    return True


def _same_declined(cfg, r, pid, P):
    """A new photo of a paper receipt that was already declined to the same person. Declined once and in time — this is the
    second try: it goes straight to the decision. Final or too late — it is not taken. → True: nothing more to do with it."""
    old = _q(cfg, "SELECT * FROM rc WHERE who=? AND state='no' AND next IS NULL AND id<?", (pid, r["id"]))
    res = photo(cfg, r, wait=True) if old else None
    if not res or res.get("st") == "unread":
        return False
    hit = []
    for o in old:
        p = _q(cfg, "SELECT data FROM photo WHERE rc=? AND v=?", (o["id"], RP.VERSION), one=True)
        try:
            if p and RP.same(res, json.loads(p["data"])):
                hit.append(o)
        except ValueError:
            pass
    if not hit:
        return False
    t = tx(cfg)
    shut = next((o for o in hit if not can_again(cfg, o)), None)
    if shut:
        if _step(cfg, r, "no", ", back=?, no_n=2, no_ts=?", ("xa", time.time())):
            _log(cfg, r["id"], "⚙", "no", t["e_no_again"] if refusals(shut) > 1 else t["e_late"].format(d=f"{again_until(cfg, shut):%d.%m}"))
        return True
    if _step(cfg, r, "xa", ", no_n=1"):
        for o in hit:
            _q(cfg, "UPDATE rc SET next=? WHERE id=?", (r["id"], o["id"]))
        _log(cfg, r["id"], pid, "again", r["note"] or "")
        _tell_again(cfg, r, pid, P)
    return True


def _tell_again(cfg, r, pid, P):
    for a in accountants(cfg, P):
        if a != pid:
            _notify(cfg, a, tx(cfg)["n_again"].format(n=_name(cfg, pid, P)), "acc", rc=r["id"])


def _hold(cfg, r, pid, P, sure=False):
    """1.1.0 (receipts.explain): the photo is read at once; a mismatch (amount, kind, town, the same receipt twice…)
    keeps the receipt with the person — «needs your explanation». Nobody above and no accountant is disturbed by it.
    sure — the amount above the total was shown at the hand-in and sent again: only other mismatches hold it now, and the
    one who decides still sees the amount marked."""
    photo(cfg, r, wait=True)
    if get(cfg, r["id"])["state"] != r["state"]:               # the date was read and it is too old: closed already
        return True
    bad = [x for x, w in photo_items(cfg, r, P, sure) if w]
    if not bad:
        return False
    if not _step(cfg, r, "x", ", back=?", (r["state"],)):
        return False
    _log(cfg, r["id"], "⚙", "hold", " · ".join(bad)[:300])
    end = explain_until(cfg, r)
    _notify(cfg, pid, tx(cfg)["n_xd"].format(d=f"{end:%d.%m}") if end else tx(cfg)["n_x"], rc=r["id"])
    return True


def _step(cfg, r, state, sets="", args=()):
    """Move the receipt only from the step it was read at — two people pressing at once do not overwrite each other."""
    with _L:
        con = _db(cfg)
        try:
            cur = con.execute(f"UPDATE rc SET state=?{sets} WHERE id=? AND state=?", (state, *args, r["id"], r["state"]))   # nosec B608 — fixed column names
            return cur.rowcount == 1
        finally:
            con.close()


def _boss_now(cfg, r, pid, op, text, P):
    """The manager decides while the receipt is with the person (a question, an explanation), or asks once more after an
    explanation. → error text or ''. A refusal here is counted as any other: the first one leaves one more try."""
    t, who, now = tx(cfg), r["who"], time.time()
    if op == "ok":
        if not _step(cfg, r, "ok", ", ok_by=?, ok_ts=?", (pid, now)):
            return t["e_state"]
        _log(cfg, r["id"], pid, "ok")
        for a in accountants(cfg, P):
            if a != pid:
                _notify(cfg, a, t["n_acc"].format(n=_name(cfg, who, P)), "acc", rc=r["id"])
        return ""
    if op == "no":
        if not _refuse(cfg, r, pid, text):
            return t["e_state"]
        if r["ok_by"] not in (who, pid, None, ""):
            _notify(cfg, r["ok_by"], t["n_no_ok"].format(n=_name(cfg, who, P)), "team", rc=r["id"])
        return ""
    if r["state"] == "q":                                      # one question at a time
        return t["e_state"]
    if not text:
        return t["e_q"]
    if not _step(cfg, r, "q", ", back=?", ("xa",)):            # the answer is the explanation: it comes back for the decision
        return t["e_state"]
    _log(cfg, r["id"], pid, "q", text)
    _notify(cfg, who, t["n_q"], rc=r["id"])
    return ""


def act(cfg, pid, rid, op, d=None):
    """One press on a receipt. → error text or ''."""
    d, t, P = d or {}, tx(cfg), TC.people(cfg)
    r = get(cfg, rid)
    if not r or r["state"] == "draft" or not can_use(cfg, pid, P):
        return t["e_state"]
    text, now, who = _one(d.get("text"), 300), time.time(), r["who"]
    if op in ("ok", "no", "q") and r["state"] == op:           # the answer was lost on the way and the person pressed again — it is done already
        last = (history(cfg, r["id"]) or [{}])[-1]
        if last.get("by") == pid and last.get("what") == op and (last.get("text") or "") == text and now - (last.get("ts") or 0) < 600:
            return ""
    if op in ("ok", "no", "q") and (r["state"] in ("x", "q") or (op == "q" and r["state"] == "xa")) and pid == boss_id(cfg, P) and pid != who:
        return _boss_now(cfg, r, pid, op, text, P)             # the manager does not have to wait for the person
    if op in ("ok", "no", "q") and r["state"] == "new":
        if pid == who:
            return t["e_own"]
        if not can_confirm(cfg, pid, r, P):
            return t["e_right"]
        if op == "no":                                         # the manager only, the reason is optional; everyone else asks
            if pid != boss_id(cfg, P):
                return t["e_boss"]
            return "" if _refuse(cfg, r, pid, text) else t["e_state"]
        if op == "ok":
            if not _step(cfg, r, "ok", ", ok_by=?, ok_ts=?", (pid, now)):
                return t["e_state"]
            _log(cfg, r["id"], pid, "ok")
            for a in accountants(cfg, P):
                if a != pid:
                    _notify(cfg, a, t["n_acc"].format(n=_name(cfg, who, P)), "acc", rc=r["id"])
            return ""
        if not text:                                           # «?» is a question too
            return t["e_q"]
        if not _step(cfg, r, "q", ", back=?", ("new",)):
            return t["e_state"]
        _log(cfg, r["id"], pid, op, text)
        _notify(cfg, who, t["n_q"], rc=r["id"])
        return ""
    if op == "no" and r["state"] == "ok":                      # 1.0.1: a confirmed receipt is declined by the manager only; the reason is optional
        if pid != boss_id(cfg, P):
            return t["e_boss"]
        if not _refuse(cfg, r, pid, text):
            return t["e_state"]
        if r["ok_by"] not in (who, pid, None, ""):
            _notify(cfg, r["ok_by"], t["n_no_ok"].format(n=_name(cfg, who, P)), "team", rc=r["id"])
        return ""
    if op in ("paid", "q") and r["state"] == "ok":
        if not can_refund(cfg, pid, r, P):
            return t["e_right"]
        if op == "q":
            if not text:
                return t["e_q"]
            if not _step(cfg, r, "q", ", back=?", ("ok",)):
                return t["e_state"]
            _log(cfg, r["id"], pid, "q", text)
            _notify(cfg, who, t["n_q"], rc=r["id"])
            return ""
        paid = r["amount"]
        if d.get("part") not in (None, ""):
            paid = money(d.get("part"))
            if paid is None or paid >= r["amount"]:
                return t["e_part"]
            if len(text) < 2:
                return t["e_why"]
        if not _step(cfg, r, "paid", ", paid_by=?, paid_ts=?, paid=?", (pid, now, paid)):
            return t["e_state"]
        _log(cfg, r["id"], pid, "paid", (fmt(cfg, paid) + (" · " + text if text else "")) if paid < r["amount"] else "")
        if who != pid:
            _notify(cfg, who, t["n_paid"], rc=r["id"])
        return ""
    if op == "answer" and r["state"] == "q":
        if pid != who:
            return t["e_right"]
        if len(text) < 2 and d.get("amount") in (None, ""):
            return t["e_why"]
        sets, args = "", ()
        if d.get("amount") not in (None, ""):
            amount = money(d.get("amount"))
            if amount is None:
                return t["e_sum"]
            sets, args = ", amount=?", (amount,)
            text = (text + " · " if text else "") + fmt(cfg, amount)
        back = r["back"] if r["back"] in ("new", "ok", "xa") else "new"
        if not _step(cfg, r, back, sets, args):
            return t["e_state"]
        _log(cfg, r["id"], pid, "a", text)
        asked = next((h["by"] for h in reversed(history(cfg, r["id"])) if h["what"] == "q"), "")
        for a in dict.fromkeys((above(cfg, who, P)[:1] if back == "new" else accountants(cfg, P)) + ([asked] if back == "xa" and asked in P else [])):
            if a != pid:
                _notify(cfg, a, t["n_a"].format(n=_name(cfg, who, P)), "team" if back == "new" else "acc", rc=r["id"])
        return ""
    if op == "explain" and r["state"] == "x":                  # 1.1.0: one explanation; then the accountant decides
        if pid != who:
            return t["e_right"]
        if _shut_late(cfg, r):
            return t["w_none"].format(d=f"{explain_until(cfg, r):%d.%m}")
        text = _one(d.get("text"), 150)
        if len(text) < 2:
            return t["e_why"]
        if not _step(cfg, r, "xa"):
            return t["e_state"]
        _log(cfg, r["id"], pid, "x", text)
        for a in accountants(cfg, P):
            if a != pid:
                _notify(cfg, a, t["n_xa"].format(n=_name(cfg, who, P)), "acc", rc=r["id"])
        return ""
    if op == "again" and r["state"] == "no":                   # once, until the end of the month it was declined in
        if pid != who:
            return t["e_right"]
        if not can_again(cfg, r):
            return t["e_no_again"] if refusals(r) > 1 or r.get("next") else t["e_late"].format(d=f"{again_until(cfg, r):%d.%m}")
        text = _one(d.get("text"), 150)
        if len(text) < 2:
            return t["e_why"]
        if not _step(cfg, r, "xa", ", no_n=1, ok_by=NULL, ok_ts=NULL"):
            return t["e_state"]
        _log(cfg, r["id"], pid, "again", text)
        _tell_again(cfg, r, pid, P)
        return ""
    if op in ("ok", "no") and r["state"] == "xa":
        if not can_refund(cfg, pid, r, P):                     # the accountant (never their own) — or the manager
            return t["e_right"]
        if op == "ok":
            if not _step(cfg, r, "ok", ", ok_by=?, ok_ts=?", (pid, now)):
                return t["e_state"]
            _log(cfg, r["id"], pid, "ok", t["ok_x"])
            return ""
        return "" if _refuse(cfg, r, pid, text) else t["e_state"]
    if op in ("got", "claim") and r["state"] == "paid":
        if pid != who:
            return t["e_right"]
        if op == "got":
            _q(cfg, "UPDATE rc SET got_ts=?, claim_ts=NULL WHERE id=?", (now, r["id"]))
            _log(cfg, r["id"], pid, "got")
            return ""
        if r["got_ts"]:
            return t["e_state"]
        _q(cfg, "UPDATE rc SET claim_ts=? WHERE id=?", (now, r["id"]))
        _log(cfg, r["id"], pid, "claim", text)
        for a in accountants(cfg, P):
            if a != pid:
                _notify(cfg, a, t["n_claim"].format(n=_name(cfg, who, P)), "acc", rc=r["id"])
        return ""
    return t["e_state"]


def history(cfg, rid):
    return _q(cfg, "SELECT * FROM rlog WHERE rc=? ORDER BY id", (rid,))


def mine(cfg, pid):
    return _q(cfg, "SELECT * FROM rc WHERE who=? AND state<>'draft' ORDER BY ts DESC LIMIT 200", (pid,))


def to_confirm(cfg, pid, P=None):
    P = P if P is not None else TC.people(cfg)
    return [r for r in _q(cfg, "SELECT * FROM rc WHERE state='new' ORDER BY ts") if can_confirm(cfg, pid, r, P)]


def on_the_way(cfg, pid, P=None):
    """The receipts of the people below that have left «to confirm»: asked, with the accountant, closed. Whoever may
    decide a receipt still sees where it went."""
    P = P if P is not None else TC.people(cfg)
    return [r for r in _q(cfg, "SELECT * FROM rc WHERE state NOT IN ('draft', 'new') ORDER BY ts DESC LIMIT 500") if can_confirm(cfg, pid, r, P)]


def for_accountant(cfg, pid, P=None, today=None):
    """Everything the accountant sees: nothing is hidden, the refunded ones — for two months on the page."""
    P = P if P is not None else TC.people(cfg)
    if not sees_all(cfg, pid, P):
        return []
    edge = time.mktime(((today or datetime.date.today()) - datetime.timedelta(days=62)).timetuple())
    near = time.mktime(((today or datetime.date.today()) - datetime.timedelta(days=ASSIST_DAYS)).timetuple()) if assistant(cfg, pid, P) else 0
    return [r for r in _q(cfg, "SELECT * FROM rc WHERE state<>'draft' ORDER BY ts DESC LIMIT 2000")
            if (r["state"] != "paid" or (r["paid_ts"] or 0) >= edge) and (r["ts"] or 0) >= near]


def waiting(cfg, pid, P=None):
    """How many receipts wait for this person's own press."""
    P = P if P is not None else TC.people(cfg)
    sweep(cfg)
    n = len(to_confirm(cfg, pid, P))
    n += sum(1 for r in mine(cfg, pid) if r["state"] in ("q", "x") or (r["state"] == "paid" and not r["got_ts"] and not r["claim_ts"] and not closed(r)))
    if sees_all(cfg, pid, P):
        n += sum(1 for r in _q(cfg, "SELECT * FROM rc WHERE state IN ('ok', 'xa')") if can_refund(cfg, pid, r, P))
    return n


def file_of(cfg, pid, fid, P=None):
    """(path, mime) of a receipt photo — for its owner, the people above them and the accountant; else None."""
    P = P if P is not None else TC.people(cfg)
    r = _q(cfg, "SELECT * FROM rc WHERE fid=?", (str(fid),), one=True)
    if not r or not (r["who"] == pid or pid in above(cfg, r["who"], P) or sees_all(cfg, pid, P)):
        return None
    if assistant(cfg, pid, P) and r["who"] != pid and pid not in above(cfg, r["who"], P) and (r["ts"] or 0) < time.time() - ASSIST_DAYS * 86400:
        return None                                           # 1.0.9: the assistant's window holds for the photo too
    p = os.path.join(files_dir(cfg), r["fid"])
    return (p, r["mime"]) if os.path.isfile(p) else None


# ---------------------------------------------------------------- pages
CSS = """.tl{display:grid;grid-template-columns:repeat(2,1fr);gap:6px;margin:8px 0 12px}
.tl a{text-decoration:none;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:7px 10px;font-size:14px;line-height:1.25;font-weight:600;display:grid;grid-template-columns:auto 1fr;gap:0 8px;align-items:center}
.tl a b{font-size:18px}.tl a.on{border-color:var(--acc);box-shadow:0 0 0 1px var(--acc)}.tl a.hot b{color:#C53030}@media (prefers-color-scheme:dark){.tl a.hot b{color:#FC8181}}
.rc .top{display:flex;gap:8px;flex-wrap:wrap;align-items:baseline}.rc .top b{font-size:17px}
.tag{display:inline-block;border-radius:999px;padding:2px 10px;font-size:13px;font-weight:600;background:rgba(113,113,113,.15)}
.ph{margin:2px 0}.ph.w{color:var(--wrn,#b45309);font-weight:600}.ph.k{color:#3b7a21}@media (prefers-color-scheme:dark){.ph.k{color:#8fd070}}
.nw #err{display:none;background:#B3261E;color:#fff;border-radius:10px;padding:12px 14px;margin:12px 0 8px;font-size:15.5px;line-height:1.4;font-weight:600}
.tag.w{background:rgba(214,158,46,.2)}.tag.g{background:rgba(74,153,40,.18)}.tag.r{background:rgba(197,48,48,.15)}
.rc .row .b{min-width:0;font-size:14px;padding:10px 3px}.rc .row .b:nth-last-child(4),.rc .row .b:nth-last-child(4)~.b{flex-basis:45%}@media (max-width:380px){.rc .row .b{font-size:12.5px;padding:10px 2px}}.rc form .fe{flex-basis:100%;font-size:13.5px;color:var(--wrn,#b45309);font-weight:600}.rc form .fe:empty{display:none}
.rc:target{border-color:var(--acc)}details.rcz{margin-top:12px}details.rcz>summary{font-weight:600;font-size:15px;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 14px;margin:0 0 10px}.rc .full{flex-basis:100%}
.rc form{display:none;gap:8px;margin-top:8px;flex-wrap:wrap}.rc form.on{display:flex}
.rc input,.nw input:not([type=checkbox]),.nw select{font-size:16px;padding:10px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);min-width:0}
.rc form input{flex:1 1 60%}.rc form input.s{flex:0 1 110px}
.rc .fpic{display:block;max-width:100%;max-height:300px;border-radius:10px;border:1px solid var(--line);margin:14px 0 0}
.tw2{margin:0 0 10px;padding:9px 12px;border-radius:10px;background:#C53030;color:#fff;font-weight:700}
.hd{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px}.hd>b{font-size:19px;overflow-wrap:anywhere}.rc .hd .b.wr{margin:0;flex:0 0 auto}.hd~div>.tag{font-size:16px;padding:4px 12px}
.hh{margin:16px 0 4px;font-size:16px}.hp{list-style:none;margin:6px 0 0;padding:0}.hp li{position:relative;margin:0;padding:0 0 10px 18px;font-size:15px;line-height:1.35;border-left:2px solid var(--line);overflow-wrap:anywhere}.hp li:last-child{padding-bottom:2px}
.hp li::before{content:"";position:absolute;left:-6px;top:5px;width:10px;height:10px;border-radius:50%;background:#717171}.hp .add::before,.hp .again::before{background:#8B5CF6}.hp .ok::before,.hp .paid::before,.hp .got::before{background:#4A9928}.hp .no::before,.hp .fin::before{background:#B91C1C}.hp b{font-weight:600}.hp .fin b{color:#C53030;font-weight:700}@media (prefers-color-scheme:dark){.hp .fin b{color:#FC8181}}.hp small{display:block;font-size:13px;color:var(--mut)}
.nw .dg{display:grid;grid-template-columns:1fr 1fr;gap:8px}.nw .dg button,.nw #tw button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:10px;padding:13px 6px;font-size:15px;min-height:50px}.nw .dg button.on{background:#1A365D;color:#fff;font-weight:600}.nw #dy{margin-top:8px}.nw .tl2{display:block;margin-top:10px;font-size:14px;color:var(--mut)}
.nw #tw{display:none;margin:12px 0;padding:12px;border:2px solid #8B5CF6;border-radius:12px;font-weight:600}.nw #tw button{display:block;width:100%;margin-top:8px;font-weight:600}.nw #tw .y{background:#6D28D9;color:#fff;border:0}
.rc .b.wr{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:8px 16px;margin:6px 0;border-radius:12px;background:var(--card);color:var(--ink);border:1px solid var(--line);font-size:16px;font-weight:700;text-decoration:none}.rc .b.op{display:flex;margin:8px 0 0}
.rc.one .row{flex-wrap:wrap}.rc.one .row .b{flex:1 1 40%;font-size:16px;font-weight:700;padding:14px 4px;min-height:50px}@media (max-width:380px){.rc.one .row .b{font-size:14px}}.rc .row .b[data-op=no]{background:#B91C1C;color:#fff}
.nw h3{margin:14px 0 6px;font-size:16px}.nw input:not([type=checkbox]),.nw select{width:100%}.nw .cg{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
.nw .cg button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:10px;padding:11px 6px;font-size:15px}
.nw .cg button.on{background:#1A365D;color:#fff;font-weight:600}.nw #miss{color:var(--wrn,#b45309);font-weight:600;margin:12px 0 6px}
.nw .b:disabled{background:#5b6472}
.nw #prev{max-width:100%;max-height:220px;border-radius:10px;display:none;margin-top:8px}"""

JS = """(function(){var K=%s,T=%s,m=document.getElementById('msg');
function say(x){m=m||document.getElementById('msg');if(!m)return;m.textContent=x;m.style.display='flex';clearTimeout(say.t);say.t=setTimeout(function(){m.style.display='none'},4000)}
function ls(){try{var d=JSON.parse(sessionStorage.getItem('fk-rc')||'{}')||{};if(d.who===T.who)return d;sessionStorage.removeItem('fk-rc')}catch(e){}return {who:T.who}}
function keep(k,v){try{var d=ls();if(v)d[k]=v;else delete d[k];sessionStorage.setItem('fk-rc',JSON.stringify(d))}catch(e){}}
function post(u,b,raw){return fetch(u,{method:'POST',headers:raw?{'X-Floktron-Key':K}:{'X-Floktron-Key':K,'Content-Type':'application/json'},body:raw?b:JSON.stringify(b)}).then(function(r){
if(r.status===403){say(T.kept);try{sessionStorage.setItem('fk-back',JSON.stringify({u:location.pathname+location.search+location.hash,t:Date.now()}))}catch(e){}setTimeout(function(){location.reload()},3500);return {ok:false,err:T.kept}}return r.json()})}
var pt=Date.now();function live(){if(Date.now()-pt<60000)return;pt=Date.now();fetch('/m/sig',{cache:'no-store',credentials:'same-origin'}).catch(function(){})}
document.addEventListener('input',live);document.addEventListener('click',live);
function dk(f){return f.closest('.rc').getAttribute('data-id')+'|'+f.getAttribute('data-for')}
function fe(f,x){f.querySelector('.fe').textContent=x||''}
document.querySelectorAll('.rc button[data-op]').forEach(function(b){b.addEventListener('click',function(){var c=b.closest('.rc'),id=c.getAttribute('data-id'),need=b.getAttribute('data-need');
if(need){c.querySelectorAll('form').forEach(function(f){var on=f.getAttribute('data-for')===b.getAttribute('data-op')+(b.getAttribute('data-part')?'p':'')&&!f.classList.contains('on');f.classList.toggle('on',on);if(on)f.querySelector('input').focus()});return}
b.disabled=true;post('/m/receipts/api',{op:b.getAttribute('data-op'),id:id}).then(function(r){if(r.ok)location.reload();else{b.disabled=false;say(r.err||T.fail)}}).catch(function(){b.disabled=false;say(T.offline)})})});
document.querySelectorAll('.rc [data-dm]').forEach(function(b){b.addEventListener('click',function(){b.disabled=true;post('/m/chat/open',{to:b.getAttribute('data-dm')}).then(function(r){b.disabled=false;if(r.ok&&r.id)location.href='/m/chat/c?id='+encodeURIComponent(r.id);else say(r.err||T.fail)}).catch(function(){b.disabled=false;say(T.offline)})})});
var hr=/^#r\\d+$/.test(location.hash)&&document.getElementById(location.hash.slice(1));if(hr){var hz=hr.closest('details.rcz');if(hz)hz.open=true;hr.scrollIntoView({block:'center'})}else if(/^#r\\d+$/.test(location.hash))location.replace('/m/receipts?id='+location.hash.slice(2));addEventListener('hashchange',function(){location.reload()});
var D=ls();document.querySelectorAll('.rc form').forEach(function(f){var I=f.querySelectorAll('input'),v=D[dk(f)];
if(v){I.forEach(function(i){i.value=v[i.name]||''});f.classList.add('on');fe(f,T.draft)}
f.addEventListener('input',function(){var o={},any=0;I.forEach(function(i){o[i.name]=i.value;if(i.value)any=1});fe(f,'');keep(dk(f),any?o:null)});
f.addEventListener('submit',function(e){e.preventDefault();var c=f.closest('.rc'),d={op:f.getAttribute('data-op'),id:c.getAttribute('data-id')},s=f.querySelector('button'),q=f.getAttribute('data-req');if(s.disabled)return;
if(q&&!I[0].value.trim()){fe(f,q);I[0].focus();return}
I.forEach(function(i){d[i.name]=i.value});s.disabled=true;fe(f,'');
post('/m/receipts/api',d).then(function(r){if(r.ok){keep(dk(f),null);location.reload()}else{s.disabled=false;fe(f,r.err||T.fail)}}).catch(function(){s.disabled=false;fe(f,T.offline)})})});
var N=document.getElementById('nw');if(!N)return;var F=N.querySelector('#f'),A=N.querySelector('#am'),P=N.querySelector('#pl'),O=N.querySelector('#ot'),M=N.querySelector('#miss'),S=N.querySelector('#go'),E=N.querySelector('#err'),cat='';
var B=N.querySelector('#bk'),W=N.querySelector('#dw'),H=N.querySelector('#h1'),NT=N.querySelector('#nt'),dayOn=false,X=null,DY=N.querySelector('#dy'),TM=N.querySelector('#tm'),DG=N.querySelectorAll('#dg button'),TW=N.querySelector('#tw'),same='',SW=N.querySelector('#rsw'),SO=N.querySelector('#rsok');
function pic(){return X||F.files[0]}
function prev(x){var p=N.querySelector('#prev');if(x&&/^image\\//.test(x.type)){p.src=URL.createObjectURL(x);p.style.display='block'}else p.style.display='none';if(SO)SO.style.display=X?'block':'none'}
function bk(){N.querySelector('#bkh').style.display=B.checked?'block':'none';W.style.display=B.checked&&!dayOn?'none':'block';NT.style.display=B.checked?'none':'block';H.textContent=B.checked?T.s1b:T.s1;var bd=B.checked&&dayOn;N.querySelector('#dg').style.display=bd?'none':'grid';N.querySelector('#tl').style.display=bd?'none':'block';if(bd)DY.style.display='block';
if(SW){SW.style.display=B.checked?'none':'block';if(B.checked&&X){X=null;prev(F.files[0])}}}
B.addEventListener('change',function(){bk();chk()});
function chk(){var x=[];if(!pic())x.push(B.checked?T.m_pdf:T.m_photo);if(!/^\\s*\\d{1,6}([.,]\\d{1,2})?\\s*$/.test(A.value)||!(parseFloat(A.value.replace(',','.'))>0))x.push(T.m_sum);
if(!cat||(cat==='other'&&O.value.trim().length<2))x.push(T.m_cat);if(P.value.trim().length<2)x.push(T.m_place);if(!B.checked&&!DY.value)x.push(T.m_day);
M.textContent=x.length?T.miss.replace('{x}',x.join(', ')):'';S.disabled=!!x.length;return !x.length}
N.querySelectorAll('.cg button').forEach(function(b){b.addEventListener('click',function(){cat=b.getAttribute('data-c');N.querySelectorAll('.cg button').forEach(function(z){z.classList.toggle('on',z===b)});
O.style.display=cat==='other'?'block':'none';chk()})});
F.addEventListener('change',function(){X=null;prev(F.files[0]);chk()});
if(SW){if(window.FLOKTRON_scan){SO.textContent=window.FLOKTRON_scan.note;N.querySelector('#rsgo').addEventListener('click',function(){window.FLOKTRON_scan.open(function(x){X=x;F.value='';prev(x);chk()})})}else SW.style.display='none'}
function dset(v,o){DG.forEach(function(z,k){z.classList.toggle('on',k===(o?1:0))});DY.style.display=o?'block':'none';DY.value=v;chk()}
DG[0].addEventListener('click',function(){dset(DG[0].getAttribute('data-d'),0)});DG[1].addEventListener('click',function(){dset('',1);DY.focus()});DY.addEventListener('change',chk);
[A,P,O,DY].forEach(function(i){i.addEventListener('input',chk)});N.addEventListener('input',function(e){if(e.target!==NT){TW.style.display='none';same=''}});
TW.querySelector('.y').addEventListener('click',function(){same='yes';if(NT.value.trim().length<2){NT.placeholder=T.twin_t;NT.focus();NT.scrollIntoView({block:'center'});say(T.twin_t);return}S.click()});TW.querySelector('.n').addEventListener('click',function(){same='no';S.click()});
var dn=D['new'];function kn(){keep('new',A.value||P.value||O.value||NT.value||cat?{a:A.value,p:P.value,o:O.value,n:NT.value,d:DY.value,t:TM.value,c:cat}:null)}
if(dn){A.value=dn.a||'';P.value=dn.p||'';O.value=dn.o||'';NT.value=dn.n||'';if(dn.t)TM.value=dn.t;if(dn.d)dset(dn.d,dn.d!==DG[0].getAttribute('data-d'));N.querySelectorAll('.cg button').forEach(function(b){if(b.getAttribute('data-c')===dn.c)b.click()});say(T.draft_new)}
N.addEventListener('input',function(){E.style.display='none'});N.addEventListener('input',kn);N.addEventListener('click',kn);chk();
S.addEventListener('click',function(){if(!chk())return;E.style.display='none';TW.style.display='none';S.disabled=true;S.textContent=T.sending;
function bad(x){S.disabled=false;S.textContent=T.send;if(x!==T.kept){E.textContent=T.not_sent+' '+x;E.style.display='block';E.scrollIntoView({block:'center'})}if(x===T.e_bank_day){dayOn=true;bk()}}
post('/m/receipts/api',{op:'add',amount:A.value,cat:cat,cat_txt:O.value,place:P.value,day:B.checked&&!dayOn?'':DY.value,tm:B.checked?'':TM.value,same:same,note:B.checked?'':NT.value,bank:B.checked}).then(function(r){
if(r.twin){S.disabled=false;S.textContent=T.send;TW.firstChild.textContent=r.twin;TW.style.display='block';TW.scrollIntoView({block:'center'});return}if(!r.ok)return bad(r.err||T.fail);return post('/m/receipts/up?id='+r.id,pic(),true).then(function(u){if(u.ok){keep('new',null);location.href='/m/receipts?g=mine'}else bad(u.err||T.fail)})}).catch(function(){bad(T.offline)})})})();"""


MONTH_RX = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def month(cfg, pid, ym, P=None):
    """1.0: the month for the accountant — the receipts that were confirmed (with the accountant or refunded), by the day
    of the purchase. → None without the right, else {"ym", "cats": [(key, label, n, amount, refunded)], "n", "amount",
    "refunded", "rows": [...]}. Declined and not yet confirmed receipts are not money of the month and are not counted."""
    P = P if P is not None else TC.people(cfg)
    if not sees_all(cfg, pid, P) or not MONTH_RX.match(str(ym or "")):
        return None
    t = tx(cfg)
    rows = _q(cfg, "SELECT * FROM rc WHERE state IN ('ok','paid') AND substr(day,1,7)=? ORDER BY day, ts LIMIT 5000", (ym,))
    cats = {}
    for r in rows:
        c = cats.setdefault(r["cat"], [0, 0.0, 0.0])
        c[0] += 1
        c[1] += float(r["amount"] or 0)
        c[2] += float(r["paid"] or 0) if r["state"] == "paid" else 0.0
    order = [c for c in CATS if c in cats] + sorted(c for c in cats if c not in CATS)
    return {"ym": ym, "cats": [(c, t["cats"].get(c, c), cats[c][0], round(cats[c][1], 2), round(cats[c][2], 2)) for c in order],
            "n": len(rows), "amount": round(sum(float(r["amount"] or 0) for r in rows), 2),
            "refunded": round(sum(float(r["paid"] or 0) for r in rows if r["state"] == "paid"), 2), "rows": rows}


def _cell(v):
    """A cell of the table that a spreadsheet will never run as a formula."""
    v = " ".join(str(v if v is not None else "").split())
    return ("'" + v) if v[:1] in ("=", "+", "-", "@") else v


def month_csv(cfg, pid, ym, P=None):
    """The same month as a table for a spreadsheet: one receipt — one row. → bytes (UTF-8 with the mark) or None."""
    import csv
    import io
    P = P if P is not None else TC.people(cfg)
    m = month(cfg, pid, ym, P)
    if m is None:
        return None
    t, en = tx(cfg), C.lang_of(cfg) == "en"
    num = lambda v: (f"{float(v or 0):.2f}" if en else f"{float(v or 0):.2f}".replace(".", ","))  # noqa: E731
    out = io.StringIO()
    w = csv.writer(out, delimiter="," if en else ";", lineterminator="\r\n")
    w.writerow(t["csv_head"])
    for r in m["rows"]:
        w.writerow([r["day"], _cell(_name(cfg, r["who"], P)), _cell(r["cat_txt"] if r["cat"] == "other" and r["cat_txt"] else re.sub(r"^\W+\s*", "", t["cats"].get(r["cat"], r["cat"]))), _cell(r["place"]), num(r["amount"]),
                    num(r["paid"]) if r["state"] == "paid" else "", t["st"].get(r["state"], r["state"]),
                    _cell(_name(cfg, r["ok_by"], P)) if r["ok_by"] else "", _cell(r["note"])])
    return b"\xef\xbb\xbf" + out.getvalue().encode("utf-8")


def summary(cfg, pid, P=None):
    """Counters for «Accounting»: what waits for the accountant right now. → None without the right."""
    P = P if P is not None else TC.people(cfg)
    if not enabled(cfg) or not sees_all(cfg, pid, P):
        return None
    ok = [r for r in _q(cfg, "SELECT * FROM rc WHERE state='ok'") if can_refund(cfg, pid, r, P)]
    return {"ok": len(ok), "ok_sum": round(sum(float(r["amount"] or 0) for r in ok), 2),
            "before": _q(cfg, "SELECT COUNT(*) AS n FROM rc WHERE state IN ('new','q')")[0]["n"],
            "claim": _q(cfg, "SELECT COUNT(*) AS n FROM rc WHERE state='paid' AND claim_ts IS NOT NULL AND got_ts IS NULL")[0]["n"]}


def _dt(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m") if ts else ""


def _cat(cfg, r):
    t = tx(cfg)
    return r["cat_txt"] if r["cat"] == "other" and r["cat_txt"] else t["cats"].get(r["cat"], r["cat"])


def _dday(day):
    return ".".join(reversed(str(day)[:10].split("-")))


def _slip_time(cfg, r):
    """The time on the receipt: typed by the person, or read from the photo when the day there is the same."""
    if r.get("tm"):
        return r["tm"]
    p = _q(cfg, "SELECT data FROM photo WHERE rc=? AND v=?", (r["id"], RP.VERSION), one=True)
    try:
        x = json.loads(p["data"]) if p else {}
    except ValueError:
        x = {}
    m = re.match(r"([01]?\d|2[0-3])[:.]([0-5]\d)", str(x.get("time") or ""))
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m and x.get("day") == r["day"] else ""


def way(cfg, r):
    """The whole way of one paper receipt, one event a line, over every record it was handed in as: the receipt issued →
    handed in → declined → handed in once more → declined for the second time → the end. → [{ts, by, what, label, text, when}]"""
    t, L = tx(cfg), [r]
    while len(L) < 9:
        q = _q(cfg, "SELECT * FROM rc WHERE next=? ORDER BY id DESC LIMIT 1", (L[0]["id"],), one=True)
        if not q:
            break
        L.insert(0, q)
    tm = next((x for x in (_slip_time(cfg, q) for q in reversed(L)) if x), "")
    out = [{"ts": time.mktime(time.strptime(f'{r["day"]} {tm or "00:00"}', "%Y-%m-%d %H:%M")), "by": "", "what": "slip", "label": t["l_slip"],
            "text": "", "when": _dday(r["day"]) + (f" {tm}" if tm else "")}]
    a = b = 0
    for q in L:
        H = history(cfg, q["id"])
        twice = any(h["what"] == "again" for h in H) and q is not L[0]     # the photo itself showed the same receipt: handing in and «once more» are one event
        for h in H:
            if h["what"] == "add" and twice and not h["text"]:
                continue
            a += h["what"] == "again" or (h["what"] == "add" and not twice)
            b += h["what"] == "no"
            out.append({"ts": h["ts"], "by": h["by"], "what": h["what"], "text": h["text"] or "",
                        "label": t["l_no2"] if h["what"] == "no" and b > 1 else t["l_" + h["what"]],
                        "when": f'{datetime.datetime.fromtimestamp(h["ts"]):%d.%m.%Y %H:%M}' if h["ts"] else ""})
    if r["state"] == "no" and refusals(r) > 1 and b > 1:
        out.append({"ts": out[-1]["ts"], "by": "", "what": "fin", "label": t["fin"].format(a=a, b=b), "text": "", "when": ""})
    return out


def _way_html(cfg, r, P):
    """The whole way stands on the page of one receipt, once, and nowhere else."""
    t = tx(cfg)
    rows = "".join(f'<li class="{h["what"]}"><b>{escape(h["label"][:1].upper() + h["label"][1:])}</b>' + (f' «{escape(h["text"])}»' if h["text"] else "")
                   + (f'<small>{" · ".join(escape(x) for x in (h["when"], _name(cfg, h["by"], P) if h["by"] else "") if x)}</small>' if h["when"] else "") + "</li>" for h in way(cfg, r))
    for q in _q(cfg, "SELECT * FROM rc WHERE who=? AND day=? AND ABS(amount-?)<0.004 AND id<>? AND state<>'draft' ORDER BY id LIMIT 5", (r["who"], r["day"], r["amount"], r["id"])):
        if q["next"] != r["id"] and r["next"] != q["id"]:
            rows += f'<li><a href="/m/receipts?id={q["id"]}">{escape(t["like"])}</a><small>{escape(q["place"])} · {escape(t["st"][q["state"]])}</small></li>'
    return f'<h3 class="hh">{escape(t["hist"])}</h3><ol class="hp">{rows}</ol>'


def _said_html(cfg, r, P):
    """On a card of a list: the person's own note, and the last question, reason or explanation while it matters."""
    t = tx(cfg)
    out = f'<div class="muted">{escape(r["note"])}</div>' if r["note"] else ""
    keys = {"q": ("q",), "no": ("no",), "xa": ("x", "again")}.get(r["state"]) or (("claim",) if r["claim_ts"] and not r["got_ts"] else ())
    last = next((h for h in reversed(history(cfg, r["id"])) if h["what"] in keys and h["text"]), None)
    if last and last["text"] != r["note"]:
        out += f'<div><b>{escape(t["l_" + last["what"]])}: {escape(last["text"])}</b> <span class="muted">· {escape(_name(cfg, last["by"], P))}</span></div>'
    return out


def _form(op, fields, t, part=False, req=""):
    """req — the line shown under an empty field instead of sending it."""
    ins = "".join(f'<input name="{n}" placeholder="{escape(ph, True)}" class="{cl}" maxlength="{mx}"{im}>' for n, ph, cl, mx, im in fields)
    return (f'<form data-op="{op}" data-for="{op}{"p" if part else ""}" data-req="{escape(req, True)}" autocomplete="off">{ins}'
            f'<button class="b p" style="flex:0 0 auto">{t["b_send"]}</button><div class="fe" role="status"></div></form>')


CLOSED_DAYS = 60    # 1.1.0: closed receipts stay in «🗄 Closed receipts» this long, folded


def archived(cfg, r, today=None):
    """A declined receipt that cannot be handed in again: in sight until the 15th of the month after the refusal, then in the archive."""
    if r["state"] != "no" or can_again(cfg, r, today):
        return False
    return bool(r.get("next")) or refusals(r) > 1 or (today or datetime.date.today()) > again_until(cfg, r) + datetime.timedelta(days=15)


def closed(r):
    """1.1.0: nothing is left to do — refunded in full (the end of the path: the person is not asked «did the money arrive?»), or declined."""
    if r["state"] == "no":
        return True
    return r["state"] == "paid" and not (r["paid"] is not None and r["paid"] + 0.004 < r["amount"])


def row_html(cfg, r, pid, P, view, full=False):
    """One receipt as a card. view: mine | team | acc — which buttons are offered; full — on its own page: short, with the photo, the decision and the whole way."""
    t = tx(cfg)
    cls = {"new": "w", "q": "w", "ok": "", "no": "r", "paid": "g", "x": "r", "xa": "w"}[r["state"]]
    tag = t["st"][r["state"]]
    if r["state"] == "paid":
        if r["paid"] is not None and r["paid"] + 0.004 < r["amount"]:
            tag, cls = t["part_of"].format(a=fmt(cfg, r["paid"]), b=fmt(cfg, r["amount"]), c=fmt(cfg, r["amount"] - r["paid"])), "w"
    who = "" if view == "mine" else f'{escape(_name(cfg, r["who"], P))} · '
    twice = refusals(r) and r["state"] in ("new", "q", "x", "xa")        # declined once and handed in again: seen before anything else
    day = _dt(time.mktime(datetime.date.fromisoformat(r["day"]).timetuple()))
    to = r["who"] if r["who"] != pid else next(iter(above(cfg, pid, P)), "")
    write = f'<button class="b wr" data-dm="{escape(to, True)}">{escape(t["b_write"])}</button>' if full and to and TC.can_dm(cfg, pid, to, P) else ""     # straight to the chat with the person
    head = ((f'<div class="tw2">{escape(t["twice"])}</div>' if twice else "")
            + (f'<div class="hd"><b>🧾 {escape(_name(cfg, r["who"], P))}</b>{write}</div><div>{escape(_cat(cfg, r))} · {escape(r["place"])} · {day} · <b>{fmt(cfg, r["amount"])}</b></div>'
               if full else f'<div class="top"><b>{fmt(cfg, r["amount"])}</b><span>{who}{day} · {escape(_cat(cfg, r))} · {escape(r["place"])}</span></div>')
            + f'<div style="margin:4px 0"><span class="tag {cls}">{escape(tag)}</span>'
            + (f' <span class="tag w">{escape(t["bank_tag"])}</span>' if r.get("bank") else "")
            + (f' <span class="tag r">{escape(t["claim"])}</span>' if r["claim_ts"] and not r["got_ts"] else "") + "</div>")
    if full and r["note"] and not any(h["text"] == r["note"] for h in history(cfg, r["id"])):
        head += f'<div class="muted">{escape(r["note"])}</div>'
    if not closed(r) and (view in ("team", "acc") or r["state"] == "x"):   # 1.1.0: and what to explain
        for pl, warn in ([bank_line(cfg, r, P)] if r.get("bank") else photo_items(cfg, r, P)):
            head += f'<div class="muted ph{" w" if warn else " k" if pl.startswith("✓") else ""}">{"⚠ " if warn else ""}{escape(pl)}</div>'
    btn, forms = "", ""
    why = ("text", t["why_ph"], "", 300, "")
    if view == "team" and r["state"] == "new" and can_confirm(cfg, pid, r, P):
        btn = f'<button class="b y" data-op="ok">{t["b_ok"]}</button><button class="b p" data-op="q" data-need="1">{t["b_q"]}</button>'
        forms = _form("q", [("text", t["q_ph"], "", 300, "")], t, req=t["e_q"])
        if pid == boss_id(cfg, P):
            btn += f'<button class="b n" data-op="no" data-need="1">{t["b_no"]}</button>'
            forms += _form("no", [("text", t["why_opt"], "", 300, "")], t)
    elif view == "acc" and r["state"] == "xa" and can_refund(cfg, pid, r, P):    # 1.1.0: the decision after an explanation
        btn = (f'<button class="b y" data-op="ok">{t["b_ok"]}</button>'
               f'<button class="b n" data-op="no" data-need="1">{t["b_no"]}</button>')
        forms = _form("no", [("text", t["why_opt"], "", 300, "")], t)
    elif view == "acc" and r["state"] == "ok" and can_refund(cfg, pid, r, P):
        btn = (f'<button class="b y" data-op="paid">{t["b_paid"]}</button><button class="b p" data-op="q" data-need="1">{t["b_q"]}</button>'
               f'<button class="b n" data-op="paid" data-part="1" data-need="1">{t["b_part"]}</button>')
        forms = (_form("q", [("text", t["q_ph"], "", 300, "")], t, req=t["e_q"])
                 + _form("paid", [("part", t["sum_ph"], "s", 10, ' inputmode="decimal"'), why], t, part=True))
        if pid == boss_id(cfg, P):                             # 1.0.1: only the manager declines a confirmed receipt
            btn += f'<button class="b n" data-op="no" data-need="1">{t["b_no"]}</button>'
            forms += _form("no", [("text", t["why_opt"], "", 300, "")], t)
    elif view == "mine" and r["who"] == pid:
        if r["state"] == "x":
            btn = f'<button class="b p full" data-op="explain" data-need="1">{t["b_explain"]}</button>'
            forms = _form("explain", [("text", t["x_ph"], "", 150, "")], t, req=t["x_ph"])
        elif can_again(cfg, r):
            btn = f'<button class="b p full" data-op="again" data-need="1">{t["b_again"]}</button>'
            forms = _form("again", [("text", t["again_ph"], "", 150, "")], t, req=t["e_why"])
        elif r["state"] == "q":
            btn = f'<button class="b p full" data-op="answer" data-need="1">{t["b_answer"]}</button>'
            forms = _form("answer", [("text", t["a_ph"], "", 300, ""), ("amount", t["sum_ph"], "s", 10, ' inputmode="decimal"')], t)
        elif r["state"] == "paid" and not r["got_ts"] and not closed(r):     # 1.1.0: only a part refunded still asks
            btn = f'<button class="b y" data-op="got">{t["b_got"]}</button>' + ("" if r["claim_ts"] else f'<button class="b n" data-op="claim">{t["b_claim"]}</button>')
    if view != "mine" and r["state"] in ("x", "q", "xa") and pid == boss_id(cfg, P) and pid != r["who"]:      # the manager may decide at any step
        ask = f'<button class="b p" data-op="q" data-need="1">{t["b_q"]}</button>' if r["state"] != "q" else ""
        if r["state"] == "xa":
            btn += ask if btn else ""
        else:
            btn = f'<button class="b y" data-op="ok">{t["b_ok"]}</button>{ask}<button class="b n" data-op="no" data-need="1">{t["b_no"]}</button>'
            forms = _form("no", [("text", t["why_opt"], "", 300, "")], t)
        forms += _form("q", [("text", t["q_ph"], "", 300, "")], t, req=t["e_q"]) if ask and btn else ""
    act_ = (f'<div class="row">{btn}</div>' if btn else "") + forms
    top = f'<div class="card rc{" one" if full else ""}" data-id="{r["id"]}" id="r{r["id"]}">{head}'
    if not full:
        return top + _said_html(cfg, r, P) + act_ + f'<a class="b wr op" href="/m/receipts?id={r["id"]}">{escape(t["b_open"])}</a></div>'
    pic = ""
    if r["fid"]:                                               # the photo is seen before the buttons; a PDF — a link
        seen = f'<img class="fpic" src="/m/receipts/f/{r["fid"]}" alt="{escape(t["open"], True)}">' if str(r["mime"] or "").startswith("image/") else f'📎 {escape(t["open"])}'
        pic = f'<a href="/m/receipts/f/{r["fid"]}" target="_blank" rel="noopener">{seen}</a>'
    return top + pic + act_ + _way_html(cfg, r, P) + "</div>"


def _says(text, key):
    """Is this line of «Today» the text `key` of this module, in any of its languages?"""
    return any(re.fullmatch(re.sub(r"\\\{\w+\\\}", ".*", re.escape(t[key])), text) for t in TEXT.values())


def line_done(cfg, pid, it, P=None):
    """A line of «Today» that asked for a step on a receipt («confirm», «refund», «answer») has done its job when the step
    is made, by whoever made it: the page no longer shows it. A plain piece of news («declined», «refunded») stays."""
    go, text = str(it.get("go") or ""), str(it.get("text") or "")
    if it.get("buttons") or not GO_RX.match(go):
        return False
    m = re.search(r"(?:#r|\?id=)(\d+)$", go)
    r = get(cfg, m.group(1)) if m else None
    if m and not r:
        return False
    P = P if P is not None else TC.people(cfg)
    new = lambda x: x["state"] == "new" and can_confirm(cfg, pid, x, P)
    pay = lambda x: x["state"] in ("ok", "xa") and can_refund(cfg, pid, x, P)
    for keys, step in ((("n_new",), new), (("n_acc_new",), lambda x: x["state"] == "new"), (("n_acc", "n_xa", "n_again"), pay), (("n_a", "n_more"), lambda x: new(x) or pay(x)),
                       (("n_q",), lambda x: x["state"] == "q" and x["who"] == pid), (("n_x", "n_xd"), lambda x: x["state"] == "x" and x["who"] == pid)):
        if any(_says(text, k) for k in keys):
            return not any(step(x) for x in ([r] if r else _q(cfg, "SELECT * FROM rc WHERE state IN ('new', 'ok', 'xa', 'q', 'x')")))
    return False


def _part(title, rs, row, tail="", fold=False, none=""):
    """One group of a list with its number; fold — closed until pressed, for what needs no press any more."""
    if not rs and not none:
        return ""
    rows = "".join(map(row, rs)) or f'<div class="card muted">{none}</div>'
    if fold:
        return f'<details class="rcz"><summary>{title} · {len(rs)}{tail}</summary>{rows}</details>'
    return f'<div class="muted" style="margin:14px 0 6px;font-weight:600">{title} · {len(rs)}{tail}</div>{rows}'


def open_rows(cfg, pid, P=None):
    """For «Accounting»: every receipt that still needs somebody's step → [(receipt, address, person, state)]; what waits for this person first."""
    P = P if P is not None else TC.people(cfg)
    if not enabled(cfg):
        return []
    t = tx(cfg)
    rs = [r for r in for_accountant(cfg, pid, P) if not closed(r)]
    rs.sort(key=lambda r: 0 if r["state"] == "new" and can_confirm(cfg, pid, r, P) else 1 if r["state"] in ("ok", "xa") and can_refund(cfg, pid, r, P) else 2)
    return [(r, f'/m/receipts?id={r["id"]}', _name(cfg, r["who"], P), t["st"][r["state"]]) for r in rs]


def _alien(back, pid, text):
    """Opened under an account it is not for: said plainly; after a sign-in with another account in the same tab `back` opens (channels_web.BACK_JS)."""
    return f'<div class="card" id="alien" data-back="{escape(back, True)}" data-n="{escape(str(pid), True)}">{escape(text)}</div>'


def page_list(cfg, u, g=""):
    t, pid, P = tx(cfg), u["id"], TC.people(cfg)
    _tail(cfg)
    sweep(cfg)
    M, Tm, A = mine(cfg, pid), to_confirm(cfg, pid, P), for_accountant(cfg, pid, P)
    is_up = bool(Tm) or P[pid]["role"] in ("boss", "head", "lead")
    all_ = sees_all(cfg, pid, P)
    n_m = sum(1 for r in M if r["state"] in ("q", "x") or (r["state"] == "paid" and not r["got_ts"] and not r["claim_ts"] and not closed(r)))
    n_a = sum(1 for r in A if r["state"] in ("ok", "xa") and can_refund(cfg, pid, r, P))
    alien = (g == "team" and not is_up) or (g == "acc" and not all_)      # a link meant for another account: said plainly, the own list is not shown instead
    if g not in ("mine", "team", "acc"):
        g = "team" if Tm else ("acc" if n_a else "mine")

    def tile(key, href, num, label, hot):
        return f'<a href="{href}" class="{"on " if g == key else ""}{"hot" if hot else ""}"><b>{num}</b>{label}</a>'
    tiles = tile("new", "/m/receipts/new", "＋", t["t_new"].replace("＋ ", ""), False) + tile("mine", "/m/receipts?g=mine", n_m or len(M), t["t_mine"], n_m)
    if is_up:
        tiles += tile("team", "/m/receipts?g=team", len(Tm), t["t_team"], len(Tm))
    if all_:
        tiles += tile("acc", "/m/receipts?g=acc", n_a, t["t_acc"], n_a)
    if alien:
        body = _alien(f"/m/receipts?g={g}", pid, t["only_" + g].format(n=_name(cfg, pid, P)))
    elif g == "team":
        body = f'<h2>{t["h_team"]}</h2>' + ("".join(row_html(cfg, r, pid, P, "team") for r in Tm) or f'<div class="card muted">{t["none_team"]}</div>')
        W, edge = on_the_way(cfg, pid, P), time.time() - CLOSED_DAYS * 86400     # a receipt does not vanish after the question or the decision
        body += _part(t["g_person"], [r for r in W if r["state"] in ("q", "x")], lambda r: row_html(cfg, r, pid, P, "team"))
        body += _part(t["g_after"], [r for r in W if r["state"] not in ("q", "x") and not closed(r)], lambda r: row_html(cfg, r, pid, P, "team"), fold=True)
        body += _part(t["h_closed"], [r for r in W if closed(r) and (r["paid_ts"] or r["ts"] or 0) >= edge], lambda r: row_html(cfg, r, pid, P, "team"), fold=True)
    elif g == "acc":
        body = f'<h2>{t["h_acc"]}</h2>'
        op = [r for r in A if not closed(r)]
        for key, pick in (("g_x", ("xa",)), ("g_ok", ("ok",)), ("g_before", ("new",)), ("g_person", ("q", "x")), ("g_paid", ("paid",))):
            rs = [r for r in op if r["state"] in pick]
            tot = f' · {t["total"]} {fmt(cfg, sum(r["amount"] for r in rs))}' if rs and key == "g_ok" else ""
            if rs or key == "g_ok":                            # whoever may confirm a new receipt does it right here
                body += _part(t[key], rs, lambda r: row_html(cfg, r, pid, P, "team" if r["state"] == "new" and can_confirm(cfg, pid, r, P) else "acc"), tot, none=t["none"])
        row = lambda r: row_html(cfg, r, pid, P, "acc")
        no = [r for r in A if r["state"] == "no"]              # nothing is left to do — folded, the record stays
        rs = [r for r in A if closed(r) and r["state"] == "paid"]
        body += _part(t["g_not"], [r for r in no if not archived(cfg, r)], row, fold=True)
        body += _part("🗄 " + t["g_paid"], rs, row, f' · {t["total"]} {fmt(cfg, sum(r["amount"] for r in rs))}' if rs else "", fold=True)
        body += _part(t["g_arch"], [r for r in no if archived(cfg, r)], row, fold=True)
    else:
        edge, row = time.time() - CLOSED_DAYS * 86400, lambda r: row_html(cfg, r, pid, P, "mine")   # by whose step it is; what is finished — folded below
        op = [r for r in M if not (r["state"] == "paid" and closed(r)) and not archived(cfg, r)]
        act_ = lambda r: r["state"] in ("q", "x") or (r["state"] == "paid" and not r["got_ts"] and not r["claim_ts"])
        body = f'<h2>{t["h_mine"]}</h2>' + ("" if op else f'<div class="card muted">{t["none"]}</div>')
        body += _part(t["g_do"], [r for r in op if act_(r)], row)
        body += _part(t["g_new"], [r for r in op if r["state"] in ("new", "xa")], row)
        body += _part(t["g_pay"], [r for r in op if r["state"] == "ok" or (r["state"] == "paid" and not act_(r))], row)
        body += _part(t["g_not"], [r for r in op if r["state"] == "no"], row)
        body += _part(t["h_closed"], [r for r in M if r not in op and (r["paid_ts"] or r.get("no_ts") or r["ts"] or 0) >= edge], row, fold=True)
    return f'<div class="muted"><a href="/m">{t["back"]}</a></div><div class="tl">{tiles}</div>{body}'


def page_one(cfg, u, rid):
    """One receipt: where it is, whose step it is, the decision right here and the whole path. A notification leads here, so
    it never leads to a list where the receipt is no longer seen."""
    t, pid, P = tx(cfg), u["id"], TC.people(cfg)
    _tail(cfg)
    sweep(cfg)
    r = get(cfg, rid) if re.fullmatch(r"\d{1,9}", str(rid)) else None
    if r and r["state"] != "draft":
        up = pid != r["who"] and pid in above(cfg, r["who"], P)
        seen = r["who"] == pid or up or sees_all(cfg, pid, P)
        if seen and assistant(cfg, pid, P) and r["who"] != pid and not up:
            seen = (r["ts"] or 0) >= time.time() - ASSIST_DAYS * 86400
        if seen:
            view = "mine" if r["who"] == pid and not (r["state"] in ("ok", "xa") and can_refund(cfg, pid, r, P)) else \
                "team" if up and (r["state"] == "new" or not sees_all(cfg, pid, P)) else "acc"
            return (f'<div class="muted"><a href="/m/receipts?g={view}">{t["back_all"]}</a></div>'
                    + row_html(cfg, r, pid, P, view, full=True))
    return (f'<div class="muted"><a href="/m/receipts">{t["back_all"]}</a></div>'
            + _alien(f"/m/receipts?id={rid}" if re.fullmatch(r"\d{1,9}", str(rid)) else "/m/receipts", pid, t["only_one"].format(n=_name(cfg, pid, P))))


def places(cfg, pid):
    """Names offered at step 4: the sites the person can see (when sites are on). The person may type any other place."""
    try:
        import sites as ST
        if not ST.enabled(cfg):
            return []
        P = TC.people(cfg)
        return [ST.title_of(s) for s in ST.sites(cfg) if ST.can_view(cfg, pid, s, P)][:60]
    except Exception:  # noqa: BLE001 — the form works without the list
        return []


def page_new(cfg, u):
    t, sc = tx(cfg), scfg(cfg)
    cats = "".join(f'<button type="button" data-c="{c}">{escape(t["cats"][c])}</button>' for c in sc["categories"])
    opts = "".join(f'<option value="{escape(p, True)}">' for p in places(cfg, u["id"]))
    no_food = f'<div class="muted" style="margin-top:8px">{escape(t["no_food"])}</div>' if "food" not in sc["categories"] else ""
    today, first = datetime.date.today().isoformat(), taken_from(cfg)
    lowest = f' min="{first}"' if first else ""
    lang = C.lang_of(cfg)
    scan = (RS.button(lang), '<div id="rsok"></div>', RS.overlay(lang)) if sc["scanner"] else ("", "", "")   # 1.1.14
    return (f'<div class="muted"><a href="/m/receipts">← {t["title"]}</a></div><div class="card nw" id="nw">'
            + (f'<div class="muted">{escape(t["h_old"].format(d=f"{first:%d.%m.%Y}"))}</div>' if first else "") +
            f'<h3 id="h1">{t["s1"]}</h3>{scan[0]}<input type="file" id="f" accept="image/jpeg,image/png,application/pdf" aria-label="{escape(t["pick"], True)}">{scan[1]}<img id="prev" alt="">'
            f'<label><input type="checkbox" id="bk"> {escape(t["bank_cb"])}</label><div class="muted" id="bkh" style="display:none">{escape(t["bank_hint"])}</div>'
            f'<h3>{t["s2"]}</h3><input id="am" inputmode="decimal" maxlength="10" placeholder="0{"." if C.lang_of(cfg) == "en" else ","}00 {escape(sc["currency"])}">'
            f'<h3>{t["s3"]}</h3><div class="cg">{cats}</div>{no_food}<input id="ot" maxlength="60" placeholder="{escape(t["other_ph"], True)}" style="display:none;margin-top:8px">'
            f'<h3>{t["s4"]}</h3><input id="pl" list="pls" maxlength="80" placeholder="{escape(t["place_ph"], True)}"><datalist id="pls">{opts}</datalist>'
            f'<div id="dw"><h3>{t["s5"]}</h3><div class="dg" id="dg"><button type="button" data-d="{today}">{escape(t["day_same"].format(d=today[8:] + "." + today[5:7]))}</button>'
            f'<button type="button" data-d="">{escape(t["day_other"])}</button></div><input id="dy" type="date"{lowest} max="{today}" style="display:none" aria-label="{escape(t["day_other"], True)}">'
            f'<label class="tl2" id="tl">{escape(t["tm"])} <input id="tm" type="time"></label></div>'
            f'<input id="nt" maxlength="200" placeholder="{escape(t["note"], True)}" style="margin-top:8px">'
            f'<div id="tw" role="alert"><div></div><button type="button" class="y">{escape(t["twin_y"])}</button><button type="button" class="n">{escape(t["twin_n"])}</button></div>'
            f'<div id="miss"></div><div id="err" role="alert"></div><button class="b y" id="go" style="width:100%">{t["send"]}</button></div>{scan[2]}')


def _send_page(h, cfg, u, shell, inner, scan=False):
    t = tx(cfg)
    nonce = secrets.token_urlsafe(12)
    keys = ("fail", "offline", "miss", "m_photo", "m_pdf", "m_sum", "m_cat", "m_place", "sending", "send", "kept", "draft", "draft_new", "not_sent", "e_bank_day", "s1", "s1b", "m_day", "twin_t")
    js = JS % (TC._js(u["key"]), TC._js({**{k: t[k] for k in keys}, "who": u["id"]})) + TC._calls().js(cfg, u)   # 1.1.4: a call is answered here too
    js += ("(function(){var a=document.getElementById('alien');if(a)try{sessionStorage.setItem('fk-back',JSON.stringify({u:a.getAttribute('data-back'),n:a.getAttribute('data-n'),t:Date.now()}))}"
           "catch(e){}})();")
    css = CSS
    if scan and scfg(cfg)["scanner"]:                          # 1.1.14: the scanner comes first — the form calls it; no new source in the policy below
        js, css = RS.js(C.lang_of(cfg)) + js, CSS + RS.CSS
    csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'self'"
    return h._send(200, shell(cfg, t["title"], inner + f'<script nonce="{nonce}">{js}</script>', f"<style>{css}</style>"), extra={"Content-Security-Policy": csp})


def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """The paths /m/receipts… — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    t, pid = tx(cfg), u["id"]
    if not can_use(cfg, pid):
        return h._send(404, "not found", "text/plain")
    if tunnel and not pk.enabled(pid):                        # from outside — only with sign-in protection, as the team chat
        if method == "GET" and path in ("/m/receipts", "/m/receipts/new"):
            return h._send(200, TC.lock_page(cfg, shell))
        return TC.locked(h, method)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    if method == "GET":
        if path == "/m/receipts":
            return _send_page(h, cfg, u, shell, page_one(cfg, u, q["id"]) if q.get("id") else page_list(cfg, u, q.get("g") or ""))
        if path == "/m/receipts/new":
            return _send_page(h, cfg, u, shell, page_new(cfg, u), scan=True)
        m = re.match(r"^/m/receipts/f/([0-9a-f]{32})$", path)
        r = file_of(cfg, pid, m.group(1)) if m else None
        if not r:
            return h._send(404, "not found", "text/plain")
        data = at_rest.read_file(r[0])
        if data is None:
            return h._send(404, "not found", "text/plain")
        return h._send(200, data, r[1], {"Content-Disposition": "inline", "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox"})
    if method != "POST" or not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    if path == "/m/receipts/up":
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_MB * 1048576:
            return J(413, {"ok": False, "err": t["e_big"].format(n=MAX_MB)})
        err = attach(cfg, pid, q.get("id"), h.rfile.read(n))
        return J(200 if not err else 400, {"ok": not err, "err": err})
    if path != "/m/receipts/api":
        return h._send(404, "not found", "text/plain")
    try:
        d = json.loads(h._body(4000) or "{}")
    except ValueError:
        d = None
    if not isinstance(d, dict):
        return J(400, {"ok": False, "err": t["fail"]})
    op = d.get("op")
    if op == "add":
        old = twin(cfg, pid, d) if d.get("same") not in ("yes", "no") else None
        if old:
            return J(200, {"ok": False, "twin": t["twin"].format(d=_dday(old["day"]), a=fmt(cfg, old["amount"]))})
        rid, err = add(cfg, pid, d)
        return J(200 if not err else 400, {"ok": not err, "err": err, "id": rid})
    if op not in ("ok", "no", "q", "paid", "answer", "got", "claim", "explain", "again"):
        return J(400, {"ok": False, "err": t["fail"]})
    err = act(cfg, pid, d.get("id"), op, d)
    return J(200 if not err else 400, {"ok": not err, "err": err, "msg": t["ok"]})


def card(cfg, u):
    """The card «🧾 Receipts» at the top of the tasks page."""
    if not enabled(cfg) or not can_use(cfg, u["id"]):
        return ""
    t, n = tx(cfg), waiting(cfg, u["id"])
    return (f'<a class="card" href="/m/receipts" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["card"]}'
            + (f' · <span style="color:var(--wrn,#b45309)">{t["card_wait"].format(n=n)}</span>' if n else f' <span class="muted">{t["card_sub"]}</span>') + ' →</a>')


def dash(cfg):
    """For the dashboard on the office computer: counters only — never a name, an amount or a photo."""
    if not enabled(cfg):
        return None
    rs = _q(cfg, "SELECT state, got_ts, claim_ts FROM rc WHERE state<>'draft'")
    return {"new": sum(r["state"] == "new" for r in rs), "q": sum(r["state"] == "q" for r in rs), "ok": sum(r["state"] == "ok" for r in rs),
            "claim": sum(bool(r["claim_ts"]) and not r["got_ts"] for r in rs)}


def main(argv=None):
    cfg = C.load_cfg()
    if not enabled(cfg):
        print("Receipts are off: channels.receipts.enabled (needs channels.chat.enabled) — docs/RECEIPTS.md")
        return 0
    d = dash(cfg)
    print(f"Receipts · wait for confirmation: {d['new']} · question: {d['q']} · to refund: {d['ok']} · money not arrived: {d['claim']}")
    print("Data:", home(cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
