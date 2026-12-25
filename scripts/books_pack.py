# -*- coding: utf-8 -*-
"""FLOKTRON · books_pack.py — 1.0.9: «📤 Export for the accountant» (/m/books/export, docs/BOOKS.md).

For an accountant who works outside the company and wants a file, not one more page to sign in to.
  • «📊 Excel» — one workbook for a period: Documents (supplier invoices with the payment status), Expense claims
    (confirmed receipts of the people), Summary by months, Notes (what every status means). The table is written in
    English, Latvian or Russian — the language is chosen on the page, statuses are named the way accounting programs
    name them: Paid, Unpaid, Paid in cash, Credit note, Not payable.
  • «📦 Month pack» — a ZIP for one month: the same workbook with a sheet «VAT», a DRAFT of the Latvian VAT return
    as XML (DokPVNv7, for the manual upload in EDS) and a short note; with absences.enabled — the sheets «People»
    and «Absences» (scripts/absences.py). The draft is built only when company.country is
    LV and invoices.our_vat is filled in; the accountant checks it and uploads it themselves.
Data only: no photos and no files of documents. Only what has passed the checks: invoices the manager still holds
back and receipts not confirmed yet are not in the table — one line in Notes says how many.
Who: the chief accountant (accountant: true without acc_level: 1) and the manager. An assistant accountant does not
download. Every download is a line in the journal of actions (scripts/journal.py).
What it does not do: it sends nothing anywhere, does not sign in to EDS, pays nobody and gives no tax advice. VAT in
the draft is taken from the documents as they were read — the accountant decides. Network: none."""
import datetime
import io
import os
import re
import sys
import time
import urllib.parse
import zipfile
from html import escape
from xml.sax.saxutils import escape as xesc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import absences as AB  # noqa: E402  (people: hours, leave, sick days — when switched on)
import channels as C  # noqa: E402
import invoices_page as IP  # noqa: E402
import journal as JN  # noqa: E402
import receipts as RC  # noqa: E402

LANGS = ("en", "lv", "ru")
PER_HOUR = 20                         # downloads one person may make within an hour
RATE = 0.21                           # the standard VAT rate of Latvia, used only for reverse charge in the draft
EDGE = 150.0                          # PVN 1-I: a document from 150 EUR without VAT is a line of its own
_HITS = {}

W = {
    "paid": ("Paid", "Apmaksāts", "Оплачен"), "due": ("Unpaid", "Nav apmaksāts", "Не оплачен"),
    "own": ("Paid in cash", "Apmaksāts skaidrā naudā", "Оплачен наличными"),
    "credit": ("Credit note", "Kredītrēķins", "Кредит-нота"), "cancel": ("Not payable", "Nav apmaksājams", "Не к оплате"),
    "acc": ("Accepted by the manager, payment not confirmed", "Vadītājs pieņēmis, apmaksa nav apstiprināta", "Принят управляющим, оплата не подтверждена"),
    "b_man": ("The manager's decision (by hand)", "Vadītāja lēmums (manuāli)", "Решение управляющего (вручную)"),
    "x_acc": ("the payment was not found; the manager or the chief accountant accepted the document as the company's by hand. Not in the totals.",
              "maksājums nav atrasts; vadītājs vai galvenais grāmatvedis dokumentu manuāli pieņēma kā uzņēmuma. Kopsummās nav.",
              "платёж не найден; управляющий или главный бухгалтер вручную принял документ как расход фирмы. В итоги не входит."),
    "n_pers": ("Not in the table: {n} documents paid from a personal account or marked personal — not company costs.",
               "Nav tabulā: {n} dokumenti, apmaksāti no personīgā konta vai atzīmēti kā personīgi — nav uzņēmuma izdevumi.",
               "Вне таблицы: {n} документов оплачены с личного счёта или отмечены как личные — не расходы фирмы."),
    "ch_ok": ("Confirmed, to be refunded", "Apstiprināts, jāatmaksā", "Подтверждён, к возмещению"),
    "ch_paid": ("Refunded", "Atmaksāts", "Возмещён"),
    "b_bank": ("Bank statement", "Bankas izraksts", "Банковская выписка"), "b_doc": ("Marked as paid on the document", "Atzīme par apmaksu dokumentā", "Отметка об оплате в документе"),
    "b_adv": ("Prepayment set off", "Ieskaitīts avanss", "Зачтена предоплата"), "b_card": ("Company card", "Uzņēmuma karte", "Карта фирмы"),
    "s_docs": ("Documents", "Dokumenti", "Документы"), "s_ch": ("Expense claims", "Avansa norēķini", "Авансовые отчёты"),
    "s_sum": ("Summary", "Kopsavilkums", "Сводка"), "s_notes": ("Notes", "Skaidrojumi", "Пояснения"), "s_vat": ("VAT", "PVN", "PVN"),
    "h_docs": (("Document date", "Supplier", "Reg. / VAT No.", "Document type", "Document No.", "Net", "VAT", "Total", "Currency", "Payment status", "Payment date", "Status basis", "Payment details"),
               ("Dokumenta datums", "Piegādātājs", "Reģ. / PVN Nr.", "Dokumenta veids", "Dokumenta Nr.", "Bez PVN", "PVN", "Kopā", "Valūta", "Apmaksas statuss", "Apmaksas datums", "Statusa pamatojums", "Maksājuma informācija"),
               ("Дата документа", "Поставщик", "Рег. / PVN №", "Вид документа", "№ документа", "Без PVN", "PVN", "Итого", "Валюта", "Статус оплаты", "Дата оплаты", "Основание статуса", "Платёж (из выписки)")),
    "h_ch": (("Date", "Employee", "Expense purpose", "Amount", "Refunded", "Status"), ("Datums", "Darbinieks", "Izdevumu mērķis", "Summa", "Atmaksāts", "Statuss"),
             ("Дата", "Работник", "Назначение расхода", "Сумма", "Возмещено", "Статус")),
    "h_sum": (("Month", "Documents", "Paid", "Unpaid", "Paid in cash", "Credit notes", "Expense claims", "Expense claims, amount"),
              ("Mēnesis", "Dokumenti", "Apmaksāts", "Nav apmaksāts", "Skaidrā naudā", "Kredītrēķini", "Avansa norēķini", "Avansa norēķini, summa"),
              ("Месяц", "Документов", "Оплачено", "Не оплачено", "Наличными", "Кредит-ноты", "Авансовых отчётов", "Авансовые отчёты, сумма")),
    "h_vat": (("What", "Supplier", "Country", "VAT No.", "Document", "Date", "Net", "VAT", "Where in the return"),
              ("Kas", "Piegādātājs", "Valsts", "PVN Nr.", "Dokuments", "Datums", "Bez PVN", "PVN", "Kur deklarācijā"),
              ("Что", "Поставщик", "Страна", "PVN №", "Документ", "Дата", "Без PVN", "PVN", "Куда в декларации")),
    "t_Invoice": ("Invoice", "Rēķins", "Счёт"), "t_Proforma": ("Proforma", "Priekšapmaksas rēķins", "Проформа"),
    "t_Advance invoice": ("Advance invoice", "Avansa rēķins", "Авансовый счёт"), "t_Credit note": ("Credit note", "Kredītrēķins", "Кредит-нота"),
    "period": ("Period", "Periods", "Период"), "made": ("Prepared by FLOKTRON", "Sagatavoja FLOKTRON", "Собрано FLOKTRON"),
    "n_only": ("Data only, without files and photos. Only documents the manager has let through and receipts that were confirmed.",
               "Tikai dati, bez failiem un fotoattēliem. Tikai dokumenti, ko vadītājs ir palaidis cauri, un apstiprināti čeki.",
               "Только данные, без файлов и фото. Только документы, которые управляющий пропустил, и подтверждённые чеки."),
    "n_out": ("Not in the table: {n} documents wait for the manager or have no amount; {m} orders and delivery notes (not invoices); {c} receipts not confirmed yet.",
              "Nav tabulā: {n} dokumenti gaida vadītāju vai ir bez summas; {m} pasūtījumi un pavadzīmes (nav rēķini); {c} čeki vēl nav apstiprināti.",
              "Вне таблицы: {n} документов ждут управляющего или без суммы; {m} заказов и накладных (не счета); {c} чеков ещё не подтверждены."),
    "n_read": ("Amounts were read from the documents automatically — compare with the document before reporting.",
               "Summas nolasītas no dokumentiem automātiski — pirms atskaites salīdziniet ar dokumentu.",
               "Суммы прочитаны из документов автоматически — перед отчётом сверьте с документом."),
    "n_st": ("Statuses", "Statusi", "Статусы"),
    "x_paid": ("the payment is in the bank statement given to FLOKTRON, or the document itself says it is paid.", "maksājums ir FLOKTRON iesniegtajā bankas izrakstā vai apmaksa atzīmēta pašā dokumentā.",
               "платёж есть в выписке, загруженной в FLOKTRON, или оплата отмечена в самом документе."),
    "x_due": ("no payment found in the statements given so far.", "iesniegtajos izrakstos maksājums nav atrasts.", "в загруженных выписках платёж не найден."),
    "x_own": ("the document says it was paid in cash.", "dokumentā norādīts, ka apmaksāts skaidrā naudā.", "в документе указано, что оплачен наличными."),
    "x_credit": ("a refund or a reduction of an invoice; the amount is negative, a column of its own in Summary.", "atmaksa vai rēķina summas samazinājums; summa ar mīnusu, Kopsavilkumā sava kolonna.",
                 "возврат или уменьшение суммы счёта; сумма с минусом, в «Сводке» своя колонка."),
    "x_cancel": ("an advance or proforma closed by the final invoice; not in the totals, so nothing is counted twice.", "avansa vai priekšapmaksas rēķins, ko noslēdz gala rēķins; kopsummās nav, lai nekas netiktu skaitīts divreiz.",
                 "аванс или проформа, закрытые итоговым счётом; в итоги не входит, чтобы ничего не считалось дважды."),
    "x_ch_ok": ("the receipt of an employee is confirmed, the money is not refunded yet.", "darbinieka čeks apstiprināts, nauda vēl nav atmaksāta.", "чек работника подтверждён, деньги ещё не возмещены."),
    "x_ch_paid": ("refunded to the employee (the column «Refunded» says how much).", "darbiniekam atmaksāts (kolonna «Atmaksāts» rāda, cik).", "работнику возмещено (сколько — в колонке «Возмещено»)."),
    "v_rc": ("EU service, reverse charge", "ES pakalpojums, apgrieztā maksāšana", "Услуга из ЕС, обратное начисление"),
    "v_lv": ("Purchase in Latvia with VAT", "Iegāde Latvijā ar PVN", "Покупка в Латвии с PVN"),
    "v_none": ("The accountant decides: not recognised", "Izlemj grāmatvedis: nav atpazīts", "Решает бухгалтер: не распознан"),
    "v_cr": ("The accountant decides: credit note", "Izlemj grāmatvedis: kredītrēķins", "Решает бухгалтер: кредит-нота"),
    "v_draft": ("DRAFT. The accountant checks it before the upload to EDS. Purchases in Latvia: net and VAT as read from the document. EU services: only suppliers listed in invoices.vat_cards, VAT 21 % of the amount.",
                "MELNRAKSTS. Pirms augšupielādes EDS to pārbauda grāmatvedis. Iegādes Latvijā: summa bez PVN un PVN, kā nolasīts no dokumenta. ES pakalpojumi: tikai piegādātāji no invoices.vat_cards, PVN 21 % no summas.",
                "ЧЕРНОВИК. Перед загрузкой в EDS его проверяет бухгалтер. Покупки в Латвии: сумма без PVN и PVN — как прочитано из документа. Услуги из ЕС: только поставщики из invoices.vat_cards, PVN 21 % от суммы."),
    "v_miss": ("Documents received in this month but dated in another, and payments without a document, are not here — the accountant adds them.",
               "Dokumenti, kas saņemti šajā mēnesī, bet datēti ar citu, un maksājumi bez dokumenta šeit nav — tos pievieno grāmatvedis.",
               "Документов, полученных в этом месяце, но датированных другим, и платежей без документа здесь нет — их добавляет бухгалтер."),
    "v_noxml": ("No XML draft in this pack: it is built for one calendar month, for a company in Latvia with invoices.our_vat filled in.",
                "Šajā paketē XML melnraksta nav: to veido par vienu kalendāro mēnesi uzņēmumam Latvijā, ja aizpildīts invoices.our_vat.",
                "Черновика XML в этом пакете нет: он собирается за один календарный месяц, для фирмы в Латвии с заполненным invoices.our_vat."),
    "readme": ("Pack for the accountant · {name}\r\n\r\nInside:\r\n• {xl} — workbook: documents, expense claims, summary, VAT, notes.\r\n• {xml} — DRAFT of the VAT return for EDS (upload: «Augšupielādēt dokumentu XML formātā», check, then submit).\r\n\r\nData only, without files and photos. Prepared by FLOKTRON {t}.\r\n",
               "Pakete grāmatvedim · {name}\r\n\r\nPaketē:\r\n• {xl} — tabula: dokumenti, avansa norēķini, kopsavilkums, PVN, skaidrojumi.\r\n• {xml} — PVN deklarācijas MELNRAKSTS EDS (augšupielāde: «Augšupielādēt dokumentu XML formātā», pārbaudīt, tad iesniegt).\r\n\r\nTikai dati, bez failiem un fotoattēliem. Sagatavoja FLOKTRON {t}.\r\n",
               "Пакет для бухгалтера · {name}\r\n\r\nВ пакете:\r\n• {xl} — таблица: документы, авансовые отчёты, сводка, PVN, пояснения.\r\n• {xml} — ЧЕРНОВИК декларации PVN для EDS (загрузить: «Augšupielādēt dokumentu XML formātā», проверить, затем подать).\r\n\r\nТолько данные, без файлов и фото. Собрано FLOKTRON {t}.\r\n"),
}
NOTES = ("paid", "due", "own", "credit", "cancel", "acc", "ch_ok", "ch_paid")
UI = {
    "en": dict(title="📤 Export for the accountant", back="← Accounting", lang="Language of the table", pm="Last month", h="Last 6 months", ytd="Since January", py="Last year",
               month="Month", own="Own period", xl="📊 Excel", pack="📦 Month pack", limit="Too many downloads within an hour — try later.", link="📤 Export for the accountant",
               jr="📜 Journal of actions"),
    "ru": dict(title="📤 Выгрузка для бухгалтера", back="← Бухгалтерия", lang="Язык таблицы", pm="Прошлый месяц", h="Последние 6 месяцев", ytd="С начала года", py="Прошлый год",
               month="Месяц", own="Свой период", xl="📊 Excel", pack="📦 Пакет месяца", limit="Слишком много выгрузок за час — попробуйте позже.", link="📤 Выгрузка для бухгалтера",
               jr="📜 Журнал действий"),
    "lv": dict(title="📤 Izguve grāmatvedim", back="← Grāmatvedība", lang="Tabulas valoda", pm="Pagājušais mēnesis", h="Pēdējie 6 mēneši", ytd="Kopš janvāra", py="Pagājušais gads",
               month="Mēnesis", own="Savs periods", xl="📊 Excel", pack="📦 Mēneša pakete", limit="Stundas laikā pārāk daudz lejupielāžu — mēģiniet vēlāk.", link="📤 Izguve grāmatvedim",
               jr="📜 Darbību žurnāls"),
}


def ui(cfg):
    return UI.get(C.lang_of(cfg)) or UI["en"]


def w(k, L):
    return W[k][LANGS.index(L)]


def can(u):
    """The chief accountant and the manager. Checked on every request."""
    return IP.can(u) and IP.level(u) == 2


def lang(cfg, q):
    v = str((q or {}).get("l") or "")
    return v if v in LANGS else (C.lang_of(cfg) if C.lang_of(cfg) in LANGS else "en")


def _m(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return datetime.date(y, m + 1, 1)


def periods(today=None):
    t = today or datetime.date.today()
    m0 = t.replace(day=1)
    end = m0 - datetime.timedelta(days=1)
    return [("pm", _m(t, -1), end), ("h", _m(t, -6), end), ("ytd", t.replace(month=1, day=1), t), ("py", datetime.date(t.year - 1, 1, 1), datetime.date(t.year - 1, 12, 31))]


def period(q, today=None):
    """p = pm | h | ytd | py | m (m = YYYY-MM) | s (ot, do = YYYY-MM-DD) → (key, name, a, b) or None."""
    t = today or datetime.date.today()
    p = str(q.get("p") or "")[:4]
    for k, a, b in periods(t):
        if p == k:
            return k, f"{a:%d.%m.%Y}–{b:%d.%m.%Y}", a, b
    try:
        if p == "m":
            y, mm = map(int, re.fullmatch(r"(\d{4})-(\d{2})", str(q.get("m") or "")).groups())
            a = datetime.date(y, mm, 1)
            return "m", f"{mm:02d}.{y}", a, _m(a, 1) - datetime.timedelta(days=1)
        if p == "s":
            a, b = datetime.date.fromisoformat(str(q.get("ot") or "")[:10]), datetime.date.fromisoformat(str(q.get("do") or "")[:10])
            if a <= b and (b - a).days <= 3 * 366:
                return "s", f"{a:%d.%m.%Y}–{b:%d.%m.%Y}", a, b
    except (AttributeError, ValueError, TypeError):
        pass
    return None


def _num(v):
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


_DMY = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")


def rows(cfg, data, a, b):
    """→ (documents, claims, out) for the days a…b by the date of the document / of the purchase.
    out = {"held": invoices not in the table, "notinv": orders and delivery notes, "rc": receipts not confirmed yet}."""
    A, B = a.isoformat(), b.isoformat()
    base = IP.paths(cfg, data)[1]
    inside = lambda d: A <= str(d.get("Date") or "")[:10] <= B  # noqa: E731
    out = {"held": sum(1 for d in IP.rows(base, held=True) if inside(d)), "notinv": 0, "rc": 0, "pers": 0}
    docs = []
    for d in IP.rows(base):
        if not inside(d):
            continue
        typ, st, how = str(d.get("Type") or ""), str(d.get("Status") or ""), str(d.get("Payment method") or "")
        if typ.startswith(("Order", "Delivery note")):
            out["notinv"] += 1
            continue
        if st.startswith("Closed · personal"):                 # 1.1.0: not a company cost — not in the company's export
            out["pers"] += 1
            continue
        tot = _num(d.get("Total"))
        if tot is None:
            out["held"] += 1
            continue
        net, vat, basis, pd = _num(d.get("Net")), _num(d.get("VAT")), "", ""
        pay = str(d.get("Payment in statement") or "")
        if typ == "Credit note":
            k, tot, net, vat = "credit", -abs(tot), (-abs(net) if net is not None else None), (-abs(vat) if vat is not None else None)
        elif st.startswith(("Closed by invoice", "Closed · 0.00")):
            k = "cancel"
        elif st.startswith("Closed · accepted by the manager"):   # 1.1.0: accepted by hand, the payment not confirmed
            k, basis = "acc", "b_man"
        elif st.startswith("Paid"):
            k = "own" if how == "cash" else "paid"
            basis = "b_bank" if pay else ("b_adv" if st.startswith("Paid by advance") else ("b_card" if how == "card" else "b_doc"))
            m = _DMY.search(st)
            pd = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""
        else:
            k = "due"
        docs.append({"date": str(d["Date"])[:10], "who": str(d.get("Supplier") or ""), "reg": str(d.get("Reg. / VAT no.") or ""), "type": typ, "num": str(d.get("Document no.") or ""),
                     "net": net, "vat": vat, "sum": tot, "cur": str(d.get("Currency") or "EUR"), "k": k, "basis": basis, "pd": pd, "pay": pay})
    claims = []
    if RC.enabled(cfg):
        P = RC.TC.people(cfg)
        for r in RC._q(cfg, "SELECT * FROM rc WHERE state<>'draft' AND day>=? AND day<=? ORDER BY day, ts LIMIT 20000", (A, B)):
            if r["state"] not in ("ok", "paid"):
                out["rc"] += r["state"] in ("new", "q")
                continue
            claims.append({"date": r["day"], "who": RC._name(cfg, r["who"], P), "cat": r["cat"], "cat_txt": r["cat_txt"] or "", "place": r["place"] or "",
                           "sum": _num(r["amount"]), "paid": _num(r["paid"]) if r["state"] == "paid" else None, "k": "ch_ok" if r["state"] == "ok" else "ch_paid"})
    docs.sort(key=lambda r: (r["date"], r["who"]))
    return docs, claims, out


def summary(docs, claims):
    """Totals by months. «Not payable» is in no total; credit notes — a column of their own (negative)."""
    M = {}
    nul = lambda: {"n": 0, "paid": 0.0, "due": 0.0, "own": 0.0, "credit": 0.0, "chn": 0, "ch": 0.0}  # noqa: E731
    for r in docs:
        if r["k"] in ("paid", "due", "own", "credit"):
            x = M.setdefault(r["date"][:7], nul())
            x["n"] += 1
            x[r["k"]] += r["sum"] or 0
    for r in claims:
        x = M.setdefault(r["date"][:7], nul())
        x["chn"] += 1
        x["ch"] += r["sum"] or 0
    return [(k, {kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in v.items()}) for k, v in sorted(M.items())]


def _d(s):
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}" if len(s) >= 10 else s


def _purpose(r, L):
    lab = r["cat_txt"] if r["cat"] == "other" and r["cat_txt"] else re.sub(r"^\W+\s*", "", (RC.TEXT.get(L) or RC.TEXT["en"])["cats"].get(r["cat"], r["cat"]))
    return lab + (" · " + r["place"] if r["place"] else "")


def _notes(name, out, a, b, L):
    N = [[w("s_notes", L)], [f'{w("period", L)}: {a:%d.%m.%Y} – {b:%d.%m.%Y}. {w("made", L)} {datetime.datetime.now():%d.%m.%Y %H:%M}.'], [w("n_only", L)], [], [w("n_st", L)]]
    N += [[f'{w(k, L)} — {w("x_" + k, L)}'] for k in NOTES]
    N += [[], [w("n_out", L).format(n=out["held"], m=out["notinv"], c=out["rc"])]] + ([[w("n_pers", L).format(n=out["pers"])]] if out.get("pers") else []) + [[w("n_read", L)]]
    return N


def xlsx(name, docs, claims, out, a, b, L="en", extra=None):
    L = L if L in LANGS else "en"
    blank = lambda v: "" if v is None else v  # noqa: E731
    S = [(w("s_docs", L), [list(w("h_docs", L))]
          + [[_d(r["date"]), r["who"], r["reg"], W.get("t_" + r["type"], (r["type"],) * 3)[LANGS.index(L)], r["num"], blank(r["net"]), blank(r["vat"]), r["sum"], r["cur"],
              w(r["k"], L), _d(r["pd"]), w(r["basis"], L) if r["basis"] else "", r["pay"]] for r in docs],
          (13, 32, 18, 18, 18, 11, 10, 11, 8, 24, 13, 28, 50)),
         (w("s_ch", L), [list(w("h_ch", L))] + [[_d(r["date"]), r["who"], _purpose(r, L), blank(r["sum"]), blank(r["paid"]), w(r["k"], L)] for r in claims], (11, 26, 40, 11, 11, 28))]
    sm = [list(w("h_sum", L))]
    for k, x in summary(docs, claims):
        sm.append([f"{k[5:7]}.{k[:4]}", x["n"], x["paid"], x["due"], x["own"], x["credit"], x["chn"], x["ch"]])
    S.append((w("s_sum", L), sm, (12, 12, 14, 14, 16, 14, 18, 24)))
    S += list(extra or [])
    S.append((w("s_notes", L), _notes(name, out, a, b, L), (140,)))
    return JN.book(S)


# ---------------------------------------------------------------- the draft of the Latvian VAT return (DokPVNv7)
def _norm(s):
    return re.sub(r"[^0-9a-zа-яāčēģīķļņšūž]+", " ", str(s).lower()).strip()


def cards(cfg):
    """invoices.vat_cards: [{name, country, vat_no, rule: rc | lv, match: [words of the supplier name]}] — the
    accountant's own decisions, one per supplier."""
    out = []
    for x in (cfg.get("invoices") or {}).get("vat_cards") or []:
        if isinstance(x, dict) and x.get("rule") in ("rc", "lv") and re.fullmatch(r"[A-Z]{2}", str(x.get("country") or "")) and x.get("vat_no"):
            out.append({"name": str(x.get("name") or "")[:120], "country": str(x["country"]), "vat_no": re.sub(r"\s+", "", str(x["vat_no"]))[:20], "rule": x["rule"],
                        "match": [str(m) for m in (x.get("match") or [x.get("name") or ""]) if str(m).strip()]})
    return out


def card_of(r, K):
    who = " " + _norm(r["who"]) + " "
    for x in K:
        if any((" " + _norm(m) + " ") in who for m in x["match"]):
            return x
    m = re.search(r"\bLV\s?(\d{11})\b", r["reg"].upper())
    if m and (r["vat"] or 0) > 0:                         # a Latvian VAT payer and VAT on the document: an ordinary purchase
        return {"name": r["who"], "country": "LV", "vat_no": m.group(1), "rule": "lv", "match": []}
    return None


def _e(v):
    return f"{v:.2f}"


def vat(cfg, docs, a, b):
    """→ (xml bytes or None, rows of the sheet «VAT», totals R50/R55/R62/R64)."""
    K, icfg = cards(cfg), cfg.get("invoices") or {}
    nmr = re.sub(r"\D", "", str(icfg.get("our_vat") or ""))
    one_month = a.day == 1 and (b + datetime.timedelta(days=1)).day == 1 and (a.year, a.month) == (b.year, b.month)
    lv = str((cfg.get("company") or {}).get("country") or "").upper() == "LV" and str(icfg.get("our_vat") or "").upper().startswith("LV") and len(nmr) == 11
    R = {"R50": 0.0, "R55": 0.0, "R62": 0.0, "R64": 0.0}
    I, II, small, sheet = [], [], {}, []
    for r in docs:
        if r["k"] == "cancel":
            continue
        if r["k"] == "credit":
            sheet.append(("v_cr", r["who"], "", "", r["num"], r["date"], r["sum"], None))
            continue
        x = card_of(r, K)
        if not x or r["cur"] != "EUR":
            sheet.append(("v_none", r["who"], "", "", r["num"], r["date"], r["sum"], None))
            continue
        if x["rule"] == "rc":
            net = round(r["sum"], 2)
            v = round(net * RATE, 2)
            R["R50"] += net
            R["R55"] += v
            R["R64"] += v
            II.append((x, r, net, v))
            sheet.append(("v_rc", x["name"], x["country"], x["vat_no"], r["num"], r["date"], net, v))
        else:
            v = round(r["vat"], 2) if r["vat"] is not None else round(r["sum"] - r["sum"] / (1 + RATE), 2)
            net = round(r["net"], 2) if r["net"] is not None else round(r["sum"] - v, 2)
            R["R62"] += v
            if net >= EDGE:
                I.append(("A", x, r, net, v))
            else:
                small.setdefault(x["vat_no"], []).append((x, r, net, v))
            sheet.append(("v_lv", x["name"], x["country"], x["vat_no"], r["num"], r["date"], net, v))
    T = [0.0, 0.0]
    for _, L in small.items():
        s, sv = round(sum(z[2] for z in L), 2), round(sum(z[3] for z in L), 2)
        if s > EDGE:
            I.append(("V", L[0][0], None, s, sv))
        else:
            T[0] += s
            T[1] += sv
    R = {k: round(v, 2) for k, v in R.items()}
    if not (one_month and lv):
        return None, sheet, R
    X = ['<?xml version="1.0" encoding="utf-8"?>', '<DokPVNv7 xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">',
         "  <Precizejums>false</Precizejums>", f"  <ParskGads>{a.year}</ParskGads>", f"  <ParskMen>{a.month:02d}</ParskMen>", f"  <NmrKods>{nmr}</NmrKods>"]
    iban = re.sub(r"\s+", "", str(icfg.get("our_iban") or ""))
    if re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{9,30}", iban):
        X.append(f"  <IbanNumurs>{iban}</IbanNumurs>")
    X.append("  <PVN>")
    X += [f"    <{k}>{_e(v)}</{k}>" for k, v in R.items() if v]
    X.append("  </PVN>")
    n, rI = 0, []
    for kod, x, r, net, v in I:
        n += 1
        doc = f'<DokVeids>1</DokVeids><DokNumurs>{xesc(r["num"])}</DokNumurs><DokDatums>{r["date"]}</DokDatums>' if r else ""
        rI.append(f'    <R><Npk>{n}</Npk><DpValsts>{x["country"]}</DpValsts><DpNumurs>{xesc(x["vat_no"])}</DpNumurs><DpNosaukums>{xesc(x["name"])}</DpNosaukums>'
                  f"<DarVeids>{kod}</DarVeids><VertibaBezPvn>{_e(net)}</VertibaBezPvn><PvnVertiba>{_e(v)}</PvnVertiba>{doc}</R>")
    if T[0]:
        rI.append(f"    <R><Npk>{n + 1}</Npk><DarVeids>T</DarVeids><VertibaBezPvn>{_e(round(T[0], 2))}</VertibaBezPvn><PvnVertiba>{_e(round(T[1], 2))}</PvnVertiba></R>")
    if rI:
        X += ["  <PVN1I>"] + rI + ["  </PVN1I>"]
    if II:
        X.append("  <PVN1II>")
        for n, (x, r, net, v) in enumerate(II, 1):
            X.append(f'    <R><Npk>{n}</Npk><DpValsts>{x["country"]}</DpValsts><DpNumurs>{xesc(x["vat_no"])}</DpNumurs><DpNosaukums>{xesc(x["name"])}</DpNosaukums>'
                     f"<DarVeids>P</DarVeids><VertibaBezPvn>{_e(net)}</VertibaBezPvn><PvnVertiba>{_e(v)}</PvnVertiba><ValVertiba>{_e(net)}</ValVertiba><ValKods>EUR</ValKods>"
                     f'<DokNumurs>{xesc(r["num"])}</DokNumurs><DokDatums>{r["date"]}</DokDatums></R>')
        X.append("  </PVN1II>")
    X.append("</DokPVNv7>")
    return ("\n".join(X) + "\n").encode("utf-8"), sheet, R


def _vat_sheet(sheet, R, has_xml, L):
    P = [list(w("h_vat", L))]
    where = {"v_rc": "PVN 1-II (P) · 50, 55, 64", "v_lv": "PVN 1-I · 62", "v_none": "—", "v_cr": "—"}
    for kind, who, country, no, num, dt, net, v in sheet:
        P.append([w(kind, L), who, country, no, num, _d(dt), net, "" if v is None else v, where[kind]])
    P += [[], [f"R50 = {_e(R['R50'])} · R55 = {_e(R['R55'])} · R62 = {_e(R['R62'])} · R64 = {_e(R['R64'])}"], [w("v_draft", L)], [w("v_miss", L)]]
    if not has_xml:
        P.append([w("v_noxml", L)])
    return P


def pack(cfg, name, docs, claims, out, a, b, L="en", data=None):
    """ZIP: the workbook (with the sheet «VAT») + the XML draft (one month, Latvia) + a short note. → (bytes, file name)."""
    L = L if L in LANGS else "en"
    x, sheet, R = vat(cfg, docs, a, b)
    xl = xlsx(name, docs, claims, out, a, b, L, extra=[(w("s_vat", L), _vat_sheet(sheet, R, x is not None, L), (36, 30, 8, 14, 22, 11, 11, 10, 26))] + AB.sheets(cfg, data, a, b, L))
    per = f"{a:%Y-%m}" if (a.day == 1 and (a.year, a.month) == (b.year, b.month)) else f"{a:%Y-%m-%d}_{b:%Y-%m-%d}"
    fx, fm = f"Accounting_{per}.xlsx", f"PVN_{per}_draft.xml"
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(fx, xl)
        if x is not None:
            z.writestr(fm, x)
        z.writestr("README.txt", "﻿" + w("readme", L).format(name=name, xl=fx, xml=fm if x is not None else "—", t=f"{datetime.datetime.now():%d.%m.%Y %H:%M}"))
    return bio.getvalue(), f"Accounting_pack_{per}.zip"


# ---------------------------------------------------------------- the page
def _limit(pid, now=None):
    now = now or time.time()
    h = [t for t in _HITS.get(pid, []) if now - t < 3600]
    if len(h) >= PER_HOUR:
        _HITS[pid] = h
        return False
    _HITS[pid] = h + [now]
    return True


def page(cfg, u, q, today=None):
    t, L = ui(cfg), lang(cfg, q)
    today = today or datetime.date.today()
    langs = " ".join((f"<b>{x.upper()}</b>" if x == L else f'<a href="/m/books/export?l={x}">{x.upper()}</a>') for x in LANGS)
    H = [f'<div class="muted"><a href="/m/books">{escape(t["back"])}</a> · {escape(u["name"])}</div>',
         f'<div class="card">{escape(t["lang"])}: {langs}</div>']
    for k, a, b in periods(today):
        H.append(f'<div class="card"><b>{escape(t[k])}</b> <span class="muted">{a:%d.%m.%Y} – {b:%d.%m.%Y}</span>'
                 f'<div style="display:flex;gap:8px;margin-top:8px"><a class="b p" style="flex:1;text-align:center;text-decoration:none" href="/m/books/export.xlsx?p={k}&amp;l={L}">{escape(t["xl"])}</a>'
                 + (f'<a style="flex:1;text-align:center;text-decoration:none;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 8px;color:var(--ink);font-weight:600" href="/m/books/pack.zip?p={k}&amp;l={L}">{escape(t["pack"])}</a>' if k == "pm" else "") + "</div></div>")
    m = today.replace(day=1) - datetime.timedelta(days=1)
    H.append(f'<form class="card" method="get" action="/m/books/export.xlsx"><b>{escape(t["month"])}</b><input type="hidden" name="p" value="m"><input type="hidden" name="l" value="{L}">'
             f'<div style="margin:8px 0"><input type="month" name="m" value="{m:%Y-%m}" required></div>'
             f'<div style="display:flex;gap:8px"><button class="b p" style="flex:1">{escape(t["xl"])}</button><button class="b" style="flex:1" formaction="/m/books/pack.zip">{escape(t["pack"])}</button></div></form>')
    H.append(f'<form class="card" method="get" action="/m/books/export.xlsx"><b>{escape(t["own"])}</b><input type="hidden" name="p" value="s"><input type="hidden" name="l" value="{L}">'
             f'<div style="margin:8px 0"><input type="date" name="ot" required> – <input type="date" name="do" required></div>'
             f'<button class="b p" style="width:100%">{escape(t["xl"])}</button></form>')
    return "".join(H)


def handle(h, cfg, u, method, path, shell, data):
    """→ (code, body, ctype, extra) for /m/books/export, /m/books/export.xlsx, /m/books/pack.zip. GET only."""
    if not can(u):
        return 404, "not found", "text/plain", {}
    if method != "GET":
        return 405, "method not allowed", "text/plain", {}
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    t = ui(cfg)
    if path == "/m/books/export":
        return 200, shell(cfg, t["title"], page(cfg, u, q)), "text/html; charset=utf-8", {}
    per = period(q)
    if not per or path not in ("/m/books/export.xlsx", "/m/books/pack.zip"):
        return 404, "not found", "text/plain", {}
    if not _limit(u["id"]):
        return 429, t["limit"], "text/plain; charset=utf-8", {}
    _, name, a, b = per
    L = lang(cfg, q)
    docs, claims, out = rows(cfg, data, a, b)
    line = f"{name}, {len(docs)} + {len(claims)}, {L.upper()}"
    if path.endswith(".zip"):
        body, fn = pack(cfg, name, docs, claims, out, a, b, L, data)
        JN.write(cfg, u["id"], "pack", line)
        return 200, body, "application/zip", {"Content-Disposition": f'attachment; filename="{fn}"'}
    JN.write(cfg, u["id"], "xlsx", line)
    fn = f"Accounting_{a:%Y-%m-%d}_{b:%Y-%m-%d}.xlsx"
    return 200, xlsx(name, docs, claims, out, a, b, L), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", {"Content-Disposition": f'attachment; filename="{fn}"'}
