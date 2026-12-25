#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLOKTRON · payment_watch.py — «👀 Payments to look at» (/m/books/payments, docs/PAYMENT_WATCH.md).

  python3 scripts/payment_watch.py --config config/config.yaml [--statements DIR] [--base FILE] [--today YYYY-MM-DD]

Reads the payments of the company's bank statements (the same folder as scripts/invoices.py) and asks a question only
where there is something to look at:
  • no document — neither an invoice, nor a payment-gateway message, nor a receipt was found for it after `doc_days` days;
  • not like the company — the seller's name belongs to a kind the company usually does not buy (boat rental, cinema,
    beauty, clothes …). The company says itself which kinds and sellers fit. A seller FLOKTRON does not know is NOT a question;
  • large payment — from the company's own limit up it is only marked, in a list of its own. It is not a question.
The manager or the chief accountant answers: «fits the company» — it is quiet from then on; «personal» — the payment
waits until the money is back on the company account. Everything in order — nothing is said.
What it does not do: it blocks, returns and pays nothing, it does not log in to a bank and sends nothing outside.
No AI. Network: none (the signal to a phone is one fixed line, without a name or an amount).
Text from statements is data, never instructions."""
import argparse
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
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels as C  # noqa: E402
import invoices_page as IP  # noqa: E402
import journal as JN  # noqa: E402
import receipts as RC  # noqa: E402
import team_chat as TC  # noqa: E402

URL = "/m/books/payments"
GO_RX = re.compile(r"^/m/books/payments$")
_L = threading.Lock()
BIG_FROM, DOC_DAYS, DAYS, SHOW = 1000, 3, 45, 60

# The kinds a company usually does not buy. «=word» — only the whole word; otherwise the beginning of a word.
KINDS = {
    "leisure": ["laivu nom", "laivas", "boat", "kayak", "kajak", "yacht", "jahtu nom", "jet ski", "akvapark", "aquapark", "water park", "atrakcij",
                "cinema", "=kino", "kinoteatr", "teatr", "theatre", "koncert", "concert", "bilesu", "bowling", "bouling", "golf club", "golfa klub",
                "fitness", "fitnes", "gym", "sporta klub", "karting", "kartin", "paintball", "лодк", "лодок", "аквапарк", "кинотеатр", "театр", "концерт", "боулинг", "фитнес"],
    "beauty": ["=spa", "skaistum", "frizier", "frizet", "manikir", "beauty", "hairdress", "hair salon", "barber", "massage", "masaz", "kosmetik",
               "cosmetic", "drogas", "douglas", "parfum", "салон красоты", "парикмахер", "маникюр", "косметик", "массаж", "барбер"],
    "clothes": ["=zara", "zalando", "about you", "deichmann", "apranga", "apavi", "apavu", "apgerb", "shoes", "footwear", "fashion", "одежд", "обувь"],
    "animals": ["veterinar", "vetklinik", "vet clinic", "=zoo", "zooveikal", "zoo veikal", "zoocentr", "pet shop", "petshop", "petcity", "зоомагаз", "ветеринар", "ветклиник"],
    "games": ["steamgames", "steam games", "playstation", "xbox", "nintendo", "roblox", "epic games", "casino", "kazino", "olybet", "betting", "totalizator",
              "loterij", "lottery", "казино", "лотере"],
    "gifts": ["juvelier", "jewel", "rotaslietas", "rotallietas", "=toys", "ювелир", "игрушк"],
    "grocery": ["=maxima", "=rimi", "=lidl", "minitop", "=mego", "=elvi", "=citro", "=aibe", "=vesko", "supermarket", "grocery", "partikas", "продуктов"],
}
WORK_WEAR = re.compile(r"\b(darba|work|safety|drosib|спец|рабоч)")        # working clothes and shoes are a purchase of the company
# Money that has no invoice by its nature: pay, taxes, loans, own accounts, bank fees.
NO_DOC = re.compile(r"\b(alga\b|algas\b|darba alg|avanss alg|salary|wage|зарплат|заработн|nodok|tax\b|taxes|налог|vid\b|valsts kase|valsts budzet|vsaoi|vsaa|"
                    r"dividend|дивиденд|aizdevum|aizdev|kredit|loan\b|кредит|займ|leasing|lizing|procent|interest\b|komisij|commission|комисси|bankas maksa|"
                    r"savs konts|savu kontu|own account|starp saviem|atvalinajum|slimib|darbnespej|komandejum|avansa norek|atmaksa par ceku|naudas iznem|atm\b|cash withdraw)")

TX = {
    "en": dict(title="👀 Payments to look at", back="← Accounting", h="Please look at these", none="Nothing to look at. Everything found its document and looks like the company.",
               kind=dict(leisure="leisure", beauty="beauty and care", clothes="clothes", animals="animals", games="games", gifts="jewellery and gifts", grocery="groceries", own="your own list"),
               r_kind="Does not look like a purchase of the company: {k}. Perhaps the wrong card was used.", r_doc="No document found: neither an invoice nor a receipt.",
               d_ok="The document is found: {d}.", d_wait="The document is not here yet, it is still expected.",
               ok="✅ Fits the company", ok_doc="✅ In order, no document needed", always="✅ Fits, do not ask about this seller again", g_n="{n} payments · {s}", g_ok="✅ All in order, no documents needed", g_show="Show the payments", pers="💳 Personal, the money comes back",
               ph="Personal: waiting for the money back", p_do="Return the amount to the company account.", back_ok="💶 The money is back",
               bh="Large payments · from {v}", b_note="Only marked. These payments are not forbidden and need no answer.", b_none="No large payments in the last {n} days.", big="large payment",
               dh="Answered", st=dict(ok="fits the company", personal="personal", back="the money is back"), undo="↩ Ask again",
               lim="Mark payments from", lim_s="Save", lim_0="0 = do not mark", e_lim="Type an amount from 0 to 1 000 000.", e_state="Already answered. Reload the page.",
               rule="FLOKTRON reads the bank statement and asks. It blocks nothing and pays nobody.", upd="Statement read: {d}", no_st="No statement has been read yet.",
               line="👀 There is a payment worth a look. Please open it.", push="FLOKTRON: a payment to look at", open="Open the payments", card="👀 Payments to look at", tile="Payments to look at",
               t_sub="large: {b} · personal: {p}", offline="No connection. Try again.", fail="It did not work. Reload the page.", card_p="card", tr_p="transfer"),
    "ru": dict(title="👀 Платежи под вниманием", back="← Бухгалтерия", h="Обратите внимание", none="Обращать внимание не на что. У платежей есть документы, и они похожи на траты компании.",
               kind=dict(leisure="отдых и развлечения", beauty="красота и уход", clothes="одежда", animals="животные", games="игры", gifts="украшения и подарки", grocery="продукты", own="ваш список"),
               r_kind="Не похоже на трату компании: {k}. Возможно, оплатили не той картой.", r_doc="Документ не найден: нет ни счёта, ни чека.",
               d_ok="Документ есть: {d}.", d_wait="Документа пока нет, ещё ждём.",
               ok="✅ По делу", ok_doc="✅ Всё в порядке, документа не будет", always="✅ По делу, про этого продавца больше не спрашивать", g_n="платежей: {n} · {s}", g_ok="✅ Всё в порядке, документов не будет", g_show="Показать платежи", pers="💳 Личное, деньги вернут",
               ph="Личное: ждём возврата денег", p_do="Верните сумму на счёт компании.", back_ok="💶 Деньги вернулись",
               bh="Крупные платежи · от {v}", b_note="Просто пометка. Эти платежи не запрещены, отвечать не нужно.", b_none="За последние {n} дней крупных платежей нет.", big="крупный платёж",
               dh="Уже отвечено", st=dict(ok="по делу", personal="личное", back="деньги вернулись"), undo="↩ Спросить снова",
               lim="Помечать платежи от", lim_s="Сохранить", lim_0="0 = не помечать", e_lim="Введите сумму от 0 до 1 000 000.", e_state="Уже отвечено. Обновите страницу.",
               rule="FLOKTRON читает выписку банка и спрашивает. Он ничего не блокирует и никому не платит.", upd="Выписка прочитана: {d}", no_st="Выписок пока не было.",
               line="👀 Есть платёж, на который стоит обратить внимание. Откройте, пожалуйста.", push="FLOKTRON: платёж под вниманием", open="Открыть платежи", card="👀 Платежи под вниманием", tile="Платежи под вниманием",
               t_sub="крупных: {b} · личных: {p}", offline="Нет связи. Попробуйте ещё раз.", fail="Не получилось. Обновите страницу.", card_p="карта", tr_p="перевод"),
    "lv": dict(title="👀 Maksājumi, kam pievērst uzmanību", back="← Grāmatvedība", h="Lūdzu, pievērsiet uzmanību", none="Nav nekā, kam pievērst uzmanību. Maksājumiem ir dokumenti, un tie izskatās pēc uzņēmuma tēriņiem.",
               kind=dict(leisure="atpūta un izklaide", beauty="skaistumkopšana", clothes="apģērbs", animals="dzīvnieki", games="spēles", gifts="rotaslietas un dāvanas", grocery="pārtika", own="jūsu saraksts"),
               r_kind="Neizskatās pēc uzņēmuma tēriņa: {k}. Varbūt samaksāts ar nepareizo karti.", r_doc="Dokuments nav atrasts: nav ne rēķina, ne čeka.",
               d_ok="Dokuments ir: {d}.", d_wait="Dokumenta vēl nav, to vēl gaidām.",
               ok="✅ Uzņēmuma vajadzībām", ok_doc="✅ Viss kārtībā, dokumenta nebūs", always="✅ Uzņēmuma vajadzībām, par šo pārdevēju vairs nejautāt", g_n="maksājumi: {n} · {s}", g_ok="✅ Viss kārtībā, dokumentu nebūs", g_show="Rādīt maksājumus", pers="💳 Personīgi, naudu atmaksās",
               ph="Personīgi: gaidām naudas atmaksu", p_do="Atmaksājiet summu uzņēmuma kontā.", back_ok="💶 Nauda ir atpakaļ",
               bh="Lieli maksājumi · no {v}", b_note="Tikai atzīme. Šie maksājumi nav aizliegti, atbilde nav vajadzīga.", b_none="Pēdējās {n} dienās lielu maksājumu nav.", big="liels maksājums",
               dh="Jau atbildēts", st=dict(ok="uzņēmuma vajadzībām", personal="personīgi", back="nauda ir atpakaļ"), undo="↩ Jautāt vēlreiz",
               lim="Atzīmēt maksājumus no", lim_s="Saglabāt", lim_0="0 = neatzīmēt", e_lim="Ievadiet summu no 0 līdz 1 000 000.", e_state="Jau atbildēts. Atjaunojiet lapu.",
               rule="FLOKTRON nolasa bankas izrakstu un jautā. Tas neko nebloķē un nevienam nemaksā.", upd="Izraksts nolasīts: {d}", no_st="Izrakstu vēl nav bijis.",
               line="👀 Ir maksājums, kam vērts pievērst uzmanību. Lūdzu, atveriet.", push="FLOKTRON: maksājums, kam pievērst uzmanību", open="Atvērt maksājumus", card="👀 Maksājumi, kam pievērst uzmanību", tile="Maksājumi, kam pievērst uzmanību",
               t_sub="lieli: {b} · personīgi: {p}", offline="Nav savienojuma. Mēģiniet vēlreiz.", fail="Neizdevās. Atjaunojiet lapu.", card_p="karte", tr_p="pārskaitījums"),
}
CSS = (".pw{border-left:4px solid #D69E2E}.pw .h{display:flex;justify-content:space-between;gap:10px;font-weight:700}.pw .h b{white-space:nowrap}"
       ".pw p{margin:6px 0}.pw .b{display:block;width:100%;margin:6px 0 0}.pw .w{background:var(--card);color:var(--ink);border:1px solid var(--line)}"
       ".pwl{padding:9px 0;border-bottom:1px solid var(--line)}.pwl:last-child{border-bottom:0}.pwl .h{display:flex;justify-content:space-between;gap:10px}.pwl .h b{white-space:nowrap}"
       ".pwl button{background:none;border:0;padding:6px 0 0;color:var(--mut);font-size:13px;text-decoration:underline}"
       ".pwf{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.pwf input{width:110px;font-size:16px;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}"
       ".pwf .b{flex:none;min-width:0;padding:9px 14px}")


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def _int(v, default, lo, hi):
    try:
        return min(max(int(v), lo), hi)
    except (TypeError, ValueError):
        return default


def pcfg(cfg):
    p = cfg.get("payment_watch") if isinstance(cfg.get("payment_watch"), dict) else {}
    words = lambda k: [str(x)[:60] for x in (p.get(k) or []) if isinstance(x, (str, int))][:300]
    return {"enabled": p.get("enabled") is True, "big_from": _int(p.get("big_from"), BIG_FROM, 0, 1000000), "doc_days": _int(p.get("doc_days"), DOC_DAYS, 0, 60),
            "days": _int(p.get("days"), DAYS, 1, 400), "fits": [k for k in words("fits") if k in KINDS], "ok_words": words("ok_words"), "ask_words": words("ask_words")}


def enabled(cfg):
    return pcfg(cfg)["enabled"]


def can(cfg, u):
    """The manager and the chief accountant; an assistant accountant does not decide about the company's payments."""
    return enabled(cfg) and IP.can(u) and IP.level(u) == 2


def _db(cfg):
    path = os.path.join(C.data_dir(cfg), "payment_watch.db")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    con = sqlite3.connect(path, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE IF NOT EXISTS pay(id TEXT PRIMARY KEY, day TEXT, seller TEXT, amount REAL, cur TEXT, eur REAL, card INTEGER, why TEXT, doc TEXT,
            state TEXT, ok_for TEXT, by TEXT, ts REAL, told INTEGER);
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);""")
    return con


def _q(cfg, sql, args=()):
    """SELECT → rows; anything else → how many rows were changed."""
    with _L:
        con = _db(cfg)
        try:
            cur = con.execute(sql, args)
            return [dict(x) for x in cur.fetchall()] if sql.startswith("SELECT") else cur.rowcount
        finally:
            con.close()


def _kv(cfg, k, default=None):
    r = _q(cfg, "SELECT v FROM kv WHERE k=?", (k,))
    return r[0]["v"] if r else default


def _set(cfg, k, v):
    _q(cfg, "INSERT INTO kv(k, v) VALUES(?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def limit(cfg):
    """The limit typed by the manager on the page wins over the one in config.yaml."""
    return _int(_kv(cfg, "limit"), pcfg(cfg)["big_from"], 0, 1000000)


# ------------------------------------------------------------------ what a payment looks like
def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "").lower()) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", s).strip()


def _has(text, word):
    whole, w = str(word).startswith("="), norm(word)
    return bool(w) and re.search(r"\b" + re.escape(w) + (r"\b" if whole else ""), text) is not None


FORMS = {"sia", "vsia", "as", "ik", "ltd", "llc", "inc", "gmbh", "ou", "uab", "ab", "oy", "sl", "sa"}
WHO = 4


def key_of(seller, n=2):
    """One seller under one key: «BOLT.EU/R/2611» and «BOLT.EU/R/2612» → «bolt eu». The first words before a number, without the legal
    form: two for one card, four (WHO) for «do not ask about this seller again» — so that «Boat Rental A» does not open the way to «Boat Rental B»."""
    words = [w for w in norm(seller).split() if w not in FORMS]
    head = []
    for w in words[:n]:
        if re.search(r"\d", w):
            break
        head.append(w)
    return " ".join(head or words[:1])


def kind_of(text, p):
    """The kind that does not look like the company, or "" — also for a seller nobody knows."""
    n = norm(text)
    if any(_has(n, "=" + w) for w in p["ok_words"]):
        return ""
    if any(_has(n, w) for w in p["ask_words"]):
        return "own"
    for k, words in KINDS.items():
        if k not in p["fits"] and any(_has(n, w) for w in words) and not (k == "clothes" and WORK_WEAR.search(n)):
            return k
    return ""


def money_in(folder):
    """The archive numbers of money that CAME IN, from the PDF statements. The plain text of a PDF loses the columns «Debit» and
    «Credit», so a refund or a deposit would look like a payment: here the amount is measured against the heads of the columns."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return set()
    out = set()
    for root, _, files in os.walk(folder) if folder and os.path.isdir(folder) else ():
        for fn in files:
            if not fn.lower().endswith(".pdf") or "privat" in fn.lower():
                continue
            try:
                for page in PdfReader(os.path.join(root, fn)).pages:
                    bits = []
                    page.extract_text(visitor_text=lambda t, cm, tm, f, size, b=bits: b.append(
                        (tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5], t.strip(), abs(size or 0) * abs(tm[0] or 1) * abs(cm[0] or 1))) if t.strip() else None)
                    head = [x for x, _, t, _ in bits if t in ("Credit", "Kredīts")]
                    rows = [(y, t[:16]) for _, y, t, _ in bits if re.match(r"\d{16}$", t)]
                    for x, y, t, size in bits:
                        if head and re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f]?\d{3})*[.,]\d\d", t):
                            right = x + size * sum(0.556 if c.isdigit() else 0.278 for c in t)      # the amounts stand at the right edge of their column
                            if right > head[0]:
                                out.update(arch for ay, arch in rows if abs(ay - y) < 2)
            except Exception:  # noqa: BLE001 — an unreadable page never stops the check
                continue
    return out


def seller_of(cp):
    """The name without the number of the payment order before it and the account after it."""
    s = re.sub(r"\s+", " ", str(cp or "")).strip()
    return re.sub(r"\s+[A-Z]{2}\d{2}[A-Z0-9]{9,28}\b.*$", "", re.sub(r"^\d{1,6} (?=\D)", "", s)).strip()


def payments(folder, our_iban, since, gaps):
    """Money out from the statements: [{id, day, seller, text, amount, cur, eur, card}] — card payments of a PDF in their own
    currency (gateways), everything else as the invoice check reads it (invoices). The same payment from a PDF and a CSV counts once."""
    import gateways as GW
    import invoices as IV
    pdf, table, came = [], [], money_in(folder)
    for t in GW.read_cards(folder, our_iban, gaps):
        if t["file"].lower().endswith(".pdf") and t["key"].split("/")[0] not in came:
            pdf.append(dict(key=t["key"], date=t["date"], seller=t["desc"], text=t["desc"], amount=t["orig"], cur=t["cur"], eur=t["eur"], card=1))
    for t in IV.read_statements(folder, our_iban, gaps)[0]:
        if t["code"] == "CTX" or t["arch"] in came:
            continue                                                    # a card payment of a PDF — already taken above; money that came in
        both = f'{t["cp"]} {t["details"]}'
        d = dict(key=t["arch"], date=t["date"], seller=seller_of(t["cp"]) or t["details"], text=both, amount=abs(t["amount"]), cur=t["cur"],
                 eur=abs(t["amount"]) if t["cur"] == "EUR" else None, card=int(t["code"] == "CSV" and bool(GW.CARD_WORDS.search(both))))
        (table if t["code"] == "CSV" else pdf).append(d)
    seen = {}
    for d in pdf:
        k = (d["date"], round(d["amount"], 2), d["cur"])
        seen[k] = seen.get(k, 0) + 1
    out = list(pdf)
    for d in table:
        k = (d["date"], round(d["amount"], 2), d["cur"])
        if seen.get(k):
            seen[k] -= 1
        else:
            out.append(d)
    res = [dict(d, id=hashlib.sha256(d["key"].encode("utf-8")).hexdigest()[:20], day=d["date"].isoformat(), seller=re.sub(r"\s+", " ", str(d["seller"])).strip()[:80] or "—")
           for d in out if d["date"] >= since]
    return sorted(res, key=lambda d: (d["day"], d["id"]))


def documents(cfg, base, pays):
    """→ {payment id: (name of the document, a person has already said yes to the purchase)}. One document covers one payment."""
    import gateways as GW
    inv, gw = [], []
    if os.path.isfile(base):
        import openpyxl
        import safe_xlsx  # noqa: F401 — every script that opens the base loads the guard
        wb = openpyxl.load_workbook(base, read_only=True, data_only=True)
        try:
            inv = GW.invoice_rows(wb)
            if GW.SHEET in wb.sheetnames:
                it = wb[GW.SHEET].iter_rows(values_only=True)
                h = [str(x or "") for x in next(it, ())]
                gw = [{k: str(v if v is not None else "") for k, v in zip(h, r)} for r in it]
        finally:
            wb.close()
    rcs = RC._q(cfg, "SELECT id, day, amount, state, paid, paid_ts FROM rc WHERE state NOT IN ('draft', 'no')") if RC.enabled(cfg) else []
    out, used = {}, set()

    def take(tag, ref, p, name, said=False):
        if (tag, ref) in used or p["id"] in out:
            return
        used.add((tag, ref))
        out[p["id"]] = (name, said)

    same = lambda a, b: a is not None and b is not None and abs(float(a) - float(b)) < 0.006
    for p in pays:
        dm = datetime.date.fromisoformat(p["day"]).strftime("%d.%m.%Y")
        for r in inv:
            if r["id"] and same(r["total"], p["amount"]) and dm in r["paid"]:
                take("inv", r["id"], p, str(r["id"]))
        for r in gw:                                                    # a message of a payment gateway, or a decision of a person about this very payment
            st, paid = r.get("Status", ""), r.get("Payment in statement", "")
            if r.get("Source", "").startswith("statement"):
                if r.get("Key") == p["key"] and not st.startswith(GW.NO_DOC):
                    take("gw", r["ID"], p, r["ID"])
            elif p["eur"] is not None and paid.startswith(f'{dm} · {p["eur"]:.2f} EUR · ') and norm(paid.split(" · ", 2)[2])[:12] == norm(p["seller"])[:12]:
                take("gw", r["ID"], p, r["ID"])
    near = []
    for p in pays:
        day = datetime.date.fromisoformat(p["day"])
        for r in rcs:
            try:
                if p["card"] and same(r["amount"], p["amount"]) and p["cur"] == "EUR":
                    gap = abs((day - datetime.date.fromisoformat(str(r["day"])[:10])).days)
                elif not p["card"] and r["paid_ts"] and same(r["paid"], p["amount"]):          # a transfer that refunds a receipt
                    gap = abs((day - datetime.date.fromtimestamp(r["paid_ts"])).days)
                else:
                    continue
            except ValueError:
                continue
            if gap <= 3:
                near.append((gap, p["id"], r["id"], p, r))
    for _, _, _, p, r in sorted(near, key=lambda x: x[:3]):            # the closest day first
        take("rc", r["id"], p, f'🧾 {r["id"]}', r["state"] in ("ok", "paid"))
    return out


# ------------------------------------------------------------------ the check
def scan(cfg, folder, base, today=None, gaps=None):
    """Reads the statements again and brings the list up to date. An answer of a person is never changed: a question comes back
    only for a reason that person has not answered yet. → {n, open, new}"""
    p, today = pcfg(cfg), today or datetime.date.today()
    gaps = gaps if gaps is not None else []
    inv = cfg.get("invoices") if isinstance(cfg.get("invoices"), dict) else {}
    old = {r["id"]: r for r in _q(cfg, "SELECT * FROM pay")}
    first = today - datetime.timedelta(days=p["days"])
    # an older payment is read on while its question is open: its document may still come
    since = min([first] + [datetime.date.fromisoformat(r["day"]) for r in old.values() if r["state"] == "open" and reasons(r)])
    pays = [x for x in payments(folder, str(inv.get("our_iban") or "").replace(" ", ""), since, gaps) if x["date"] >= first or x["id"] in old]
    docs = documents(cfg, base, pays)
    sure = json.loads(_kv(cfg, "sellers", "[]"))
    now_ids = {x["id"] for x in pays}
    left = {}
    for r in old.values():
        if r["id"] not in now_ids:
            left.setdefault((r["day"], round(r["amount"], 2), r["cur"]), []).append(r["id"])
    for x in pays:
        doc, said = docs.get(x["id"], ("", False))
        why = []
        k = "" if said or key_of(x["seller"], WHO) in sure else kind_of(x["text"], p)
        if k:
            why.append("kind:" + k)
        age = (today - datetime.date.fromisoformat(x["day"])).days
        if not doc and age >= p["doc_days"] and (x["card"] or not NO_DOC.search(norm(x["text"]))):
            why.append("doc")
        if x["id"] not in old:
            twin = left.get((x["day"], round(x["amount"], 2), x["cur"]))
            if twin:                                                   # the same payment came again in another file: its answer goes with it
                tid = twin.pop()
                _q(cfg, "UPDATE pay SET id=? WHERE id=?", (x["id"], tid))
                old[x["id"]] = old.pop(tid)
        if x["id"] in old:
            _q(cfg, "UPDATE pay SET seller=?, eur=?, card=?, why=?, doc=? WHERE id=?", (x["seller"], x["eur"], x["card"], ",".join(why), doc, x["id"]))
            if old[x["id"]]["state"] == "ok" and set(why) - set(str(old[x["id"]]["ok_for"] or "").split(",")):
                _q(cfg, "UPDATE pay SET state='open', told=0 WHERE id=? AND state='ok'", (x["id"],))
        else:
            _q(cfg, "INSERT INTO pay(id, day, seller, amount, cur, eur, card, why, doc, state, ok_for, told) VALUES(?,?,?,?,?,?,?,?,?,'open','',0)",
               (x["id"], x["day"], x["seller"], x["amount"], x["cur"], x["eur"], x["card"], ",".join(why), doc))
    if pays:
        _set(cfg, "read", datetime.datetime.now().strftime("%d.%m.%Y %H:%M"))
    gw_on = isinstance(cfg.get("gateways"), dict) and cfg["gateways"].get("enabled") is True
    opened = questions(cfg)
    new = [r for r in opened if not r["told"]]
    # a card payment that only lacks its document is already asked about by gateways.py — here it is on the page, without a second signal
    loud = [r for r in new if not (gw_on and r["card"] and reasons(r) == ["doc"])]
    if loud:
        tell(cfg)
    for r in new:
        _q(cfg, "UPDATE pay SET told=1 WHERE id=?", (r["id"],))
    return {"n": len(pays), "open": len(opened), "new": len(loud)}


def reasons(r):
    done = set(str(r["ok_for"] or "").split(","))
    return [w for w in str(r["why"] or "").split(",") if w and w not in done]


def questions(cfg):
    return [r for r in _q(cfg, "SELECT * FROM pay WHERE state='open' AND why<>'' ORDER BY day DESC, id") if reasons(r)]


def groups(cfg):
    """What a person sees: a payment that does not look like the company — alone and first; payments that only lack their document —
    one card for one seller, however many they are."""
    first, by = [], {}
    for r in questions(cfg):
        if reasons(r) == ["doc"]:
            by.setdefault(key_of(r["seller"]), []).append(r)
        else:
            first.append([r])
    return first + list(by.values())


def personal(cfg):
    return _q(cfg, "SELECT * FROM pay WHERE state='personal' ORDER BY day DESC, id")


def large(cfg, today=None):
    v = limit(cfg)
    first = ((today or datetime.date.today()) - datetime.timedelta(days=SHOW)).isoformat()
    return _q(cfg, "SELECT * FROM pay WHERE eur>=? AND day>=? ORDER BY day DESC, id", (v, first)) if v else []


def tell(cfg):
    """One quiet line to the manager and the chief accountant: no name and no amount."""
    P, t = C.people(cfg), tx(cfg)
    for pid, u in P.items():
        if not can(cfg, u):
            continue
        if not any(i.get("go") == URL and not i.get("closed") for i in C.feed(cfg, pid)):      # one line, however many payments wait
            C._append(C.paths(cfg)["feed"], {"id": secrets.token_hex(5), "ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "person": pid,
                                             "text": t["line"], "buttons": [], "go": URL})
        try:
            if pid in TC.people(cfg) and not TC.quiet(cfg, pid):
                TC._wpush(cfg, pid, "d", body=t["push"], to=URL)
        except Exception:  # noqa: BLE001  # nosec B110 — a silent device never stops the check; the line is on the page anyway
            pass


def waiting(cfg, u):
    return len(groups(cfg)) if can(cfg, u) else 0


def line_done(cfg, it):
    """The line «there is a payment to look at» goes away when everything is answered."""
    return bool(GO_RX.match(str(it.get("go") or ""))) and not (enabled(cfg) and questions(cfg))


def card(cfg, u):
    n = waiting(cfg, u)
    return (f'<a class="card" href="{URL}" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{tx(cfg)["card"]}'
            f' · <span style="color:var(--wrn,#b45309)">{n}</span> →</a>') if n else ""


def tile(cfg, u):
    """→ (number, label, small line) for «📒 Accounting», or None."""
    if not can(cfg, u):
        return None
    t = tx(cfg)
    return waiting(cfg, u), "👀 " + t["tile"], t["t_sub"].format(b=len(large(cfg)), p=len(personal(cfg)))


# ------------------------------------------------------------------ the answers
def act(cfg, u, d):
    """POST {id, op}: ok — fits the company; always — and do not ask about this seller again; personal; back — the money is back;
    undo — ask again. {op: limit, v} — the limit of large payments, the manager only. → (code, answer)"""
    t, op = tx(cfg), d.get("op")
    if op == "limit":
        s = re.sub(r"\s", "", str(d.get("v") if d.get("v") is not None else ""))
        if not u.get("manager"):
            return 403, {"ok": False, "err": t["fail"]}
        if not re.fullmatch(r"\d{1,7}", s, re.A) or int(s) > 1000000:
            return 400, {"ok": False, "err": t["e_lim"]}
        _set(cfg, "limit", int(s))
        JN.write(cfg, u["id"], "level", f"large payments are marked from {int(s)} EUR")
        return 200, {"ok": True}
    r = next(iter(_q(cfg, "SELECT * FROM pay WHERE id=?", (str(d.get("id") or "")[:40],))), None)
    if r and op == "all":                                                # every payment of this seller that only lacks its document
        same = [x for x in questions(cfg) if reasons(x) == ["doc"] and key_of(x["seller"]) == key_of(r["seller"])]
        n = sum(_q(cfg, "UPDATE pay SET state='ok', ok_for=why, by=?, ts=?, told=1 WHERE id=? AND state='open'", (u["id"], time.time(), x["id"])) for x in same)
        if n:
            JN.write(cfg, u["id"], "level", f'payments {r["seller"][:40]} ({n}): no document needed')
        return (200, {"ok": True}) if n else (409, {"ok": False, "err": t["e_state"]})
    if not r or op not in ("ok", "always", "personal", "back", "undo"):
        return 400, {"ok": False, "err": t["fail"]}
    new, was = {"ok": "ok", "always": "ok", "personal": "personal", "back": "back", "undo": "open"}[op], {"back": ("personal",), "undo": ("ok", "personal", "back")}.get(op, ("open",))
    if r["state"] not in was:
        return 409, {"ok": False, "err": t["e_state"]}
    ok_for = "" if op == "undo" else r["why"] if new != "back" else r["ok_for"]
    # the state is checked once more in the same step: two presses at once do not overwrite each other
    if not _q(cfg, "UPDATE pay SET state=?, ok_for=?, by=?, ts=?, told=1 WHERE id=? AND state=?", (new, ok_for, u["id"], time.time(), r["id"], r["state"])):
        return 409, {"ok": False, "err": t["e_state"]}
    if op in ("always", "undo"):
        s = [x for x in json.loads(_kv(cfg, "sellers", "[]")) if x != key_of(r["seller"], WHO)]
        _set(cfg, "sellers", json.dumps((s + [key_of(r["seller"], WHO)] if op == "always" and key_of(r["seller"], WHO) else s)[-500:], ensure_ascii=False))
        if op == "always":                                              # the other open questions about this seller: only the kind is answered
            for x in questions(cfg):
                if key_of(x["seller"], WHO) == key_of(r["seller"], WHO):
                    _q(cfg, "UPDATE pay SET why=? WHERE id=?", (",".join(w for w in x["why"].split(",") if not w.startswith("kind:")), x["id"]))
    JN.write(cfg, u["id"], "level", f'payment {r["day"]} {r["seller"][:40]}: ' + ("ask again" if op == "undo" else TX["en"]["st"][new]) + (", seller remembered" if op == "always" else ""))
    return 200, {"ok": True}


# ------------------------------------------------------------------ the page
JS = """(function(K,T){function go(b,d){b.disabled=true;fetch('/m/books/payments/act',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)})
.then(function(r){return r.json()}).then(function(r){if(r.ok)location.reload();else{b.disabled=false;alert(r.err||T.fail)}}).catch(function(){b.disabled=false;alert(T.offline)})}
document.querySelectorAll('[data-op]').forEach(function(b){b.addEventListener('click',function(){go(b,{id:b.getAttribute('data-id'),op:b.getAttribute('data-op')})})});
var s=document.getElementById('pwls');if(s)s.addEventListener('click',function(){go(s,{op:'limit',v:document.getElementById('pwlv').value})})})(%s,%s);"""


def _sum(cfg, v, cur="EUR"):
    s = f"{float(v or 0):,.2f}".replace(",", "\u00a0")
    return (s if C.lang_of(cfg) == "en" else s.replace(".", ",")) + "\u00a0" + ("€" if cur == "EUR" else cur)


def page(cfg, u, today=None):
    t, v = tx(cfg), limit(cfg)
    P = C.people(cfg)
    day = lambda r: f'{r["day"][8:10]}.{r["day"][5:7]}.{r["day"][:4]}'
    big = lambda r: bool(v and r["eur"] is not None and r["eur"] >= v)
    btn = lambda r, op, lab, cls="w": f'<button type="button" class="b {cls}" data-op="{op}" data-id="{r["id"]}">{escape(lab)}</button>'
    head = lambda r: f'<div class="h"><span>{escape(r["seller"])}</span><b>{_sum(cfg, r["amount"], r["cur"])}</b></div>'
    sub = lambda r: f'<div class="muted">{day(r)} · {t["card_p"] if r["card"] else t["tr_p"]}' + (f' · 🔶 {t["big"]}' if big(r) else "") + "</div>"

    def ask(r):
        ws = reasons(r)
        kind = next((w[5:] for w in ws if w.startswith("kind:")), "")
        say = ([t["r_kind"].format(k=t["kind"].get(kind, kind))] if kind else []) + ([t["r_doc"]] if "doc" in ws else [t["d_ok"].format(d=r["doc"])] if r["doc"] else [t["d_wait"]])
        return (f'<div class="card pw">{head(r)}{sub(r)}' + "".join(f"<p>{escape(s)}</p>" for s in say)
                + btn(r, "ok", t["ok_doc"] if "doc" in ws else t["ok"], "y") + (btn(r, "always", t["always"]) if kind else "") + btn(r, "personal", t["pers"]) + "</div>")

    def many(g):
        cur = {r["cur"] for r in g}
        total = " + ".join(_sum(cfg, sum(r["amount"] for r in g if r["cur"] == c), c) for c in sorted(cur))
        small = lambda r: "".join(f'<button type="button" data-op="{o}" data-id="{r["id"]}">{escape(lab)}</button> ' for o, lab in (("ok", t["ok_doc"]), ("personal", t["pers"])))
        return (f'<div class="card pw"><div class="h"><span>{escape(g[0]["seller"])}</span></div><div class="muted">{t["g_n"].format(n=len(g), s=total)}</div><p>{escape(t["r_doc"])}</p>'
                f'<details><summary>{t["g_show"]}</summary>' + "".join(row(r, small(r)) for r in g) + "</details>" + btn(g[0], "all", t["g_ok"], "y") + "</div>")

    def row(r, tail=""):
        return f'<div class="pwl">{head(r)}{sub(r)}{tail}</div>'

    def said(r):
        who = (P.get(r["by"]) or {}).get("name") or r["by"] or ""
        return f'<div class="muted">{escape(t["st"][r["state"]])} · {escape(str(who))}</div>'
    op, pers, bigs = groups(cfg), personal(cfg), large(cfg, today)
    done = _q(cfg, "SELECT * FROM pay WHERE state IN ('ok', 'back') ORDER BY ts DESC LIMIT 30")
    read = _kv(cfg, "read")
    html = (f'<style>{CSS}</style><div class="muted"><a href="/m/books">{t["back"]}</a> · {escape(t["upd"].format(d=read) if read else t["no_st"])}</div>'
            f'<h2>{t["h"]} · {len(op)}</h2>' + ("".join(ask(g[0]) if len(g) == 1 else many(g) for g in op) or f'<div class="card muted">{t["none"] if read else t["no_st"]}</div>'))
    if pers:
        html += f'<h2>{t["ph"]} · {len(pers)}</h2>' + "".join(
            f'<div class="card pw">{head(r)}{sub(r)}<p>{t["p_do"]}</p>{btn(r, "back", t["back_ok"], "y")}{btn(r, "undo", t["undo"])}</div>' for r in pers)
    if v:
        html += (f'<h2>{t["bh"].format(v=_sum(cfg, v))} · {len(bigs)}</h2><div class="card"><div class="muted">{t["b_note"] if bigs else t["b_none"].format(n=SHOW)}</div>'
                 + "".join(row(r) for r in bigs) + "</div>")
    if u.get("manager"):
        html += (f'<div class="card pwf"><label for="pwlv">{t["lim"]}</label><input id="pwlv" inputmode="numeric" maxlength="7" value="{v}"> €'
                 f'<button type="button" class="b p" id="pwls">{t["lim_s"]}</button><span class="muted">{t["lim_0"]}</span></div>')
    if done:
        undo = lambda r: f'<button type="button" data-op="undo" data-id="{r["id"]}">{t["undo"]}</button>'
        html += f'<details class="card"><summary>{t["dh"]} · {len(done)}</summary>' + "".join(row(r, said(r) + undo(r)) for r in done) + "</details>"
    return html + f'<div class="muted" style="margin-top:10px">{t["rule"]}</div>'


def handle(h, cfg, u, method, path, shell):
    """→ (code, body, ctype, extra). The caller has already checked the sign-in."""
    if not can(cfg, u):
        return 404, "not found", "text/plain", {}
    if path == URL + "/act":
        if method != "POST" or not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
            return 403, "forbidden", "text/plain", {}
        try:
            d = json.loads(h._body(2000) or "{}")
        except ValueError:
            d = None
        code, out = act(cfg, u, d) if isinstance(d, dict) else (400, {"ok": False})
        return code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8", {}
    if path != URL or method != "GET":
        return 404, "not found", "text/plain", {}
    t, nonce = tx(cfg), secrets.token_urlsafe(12)
    js = JS % (TC._js(u.get("key") or ""), TC._js({k: t[k] for k in ("fail", "offline")}))
    return 200, shell(cfg, t["title"], page(cfg, u) + f'<script nonce="{nonce}">{js}</script>'), "text/html; charset=utf-8", TC._csp(nonce)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "config.yaml"))
    ap.add_argument("--statements")
    ap.add_argument("--base")
    ap.add_argument("--today")
    a = ap.parse_args(argv)
    cfg = C.load_cfg(a.config)
    if not enabled(cfg):
        print("payment_watch: off (payment_watch.enabled in config.yaml)")
        return 0
    data = C.data_dir(cfg)
    inv = cfg.get("invoices") if isinstance(cfg.get("invoices"), dict) else {}
    gaps = []
    r = scan(cfg, os.path.abspath(a.statements or inv.get("statements") or os.path.join(data, "invoices", "statements")),
             a.base or os.path.join(data, "floktron_base.xlsx"), datetime.date.fromisoformat(a.today) if a.today else None, gaps)
    print(f'payment_watch: payments {r["n"]}, to look at {r["open"]}, new {r["new"]}' + (f" · ⚠ {'; '.join(sorted(set(gaps)))}" if gaps else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
