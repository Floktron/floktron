#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
subscriptions.py - subscriptions: a quiet note before a renewal (docs/SUBSCRIPTIONS.md)

  python3 scripts/subscriptions.py --config config/config.yaml [--base data/floktron_base.xlsx]
                                   [--statements DIR] [--outbox DIR] [--today YYYY-MM-DD] [--hour H]
                                   [--dry-run] [--no-bank] [--no-notify] [--test]

No AI. Runs with the other automatic jobs (after every reply collection once subscriptions.enabled is true).

Why. A service on automatic renewal charged the card, and nobody noticed: the person wanted to cancel it and the
next period was already paid. The payment letter was in the mailbox, but a letter «payment received» asks for nothing,
so it stayed one line among hundreds.

What it does (the sheet Mail and the bank statements are only READ; nothing is cancelled, no account is opened):
A. Sheet Mail (scripts/mail_watch.py writes it): letters about a payment, a renewal, an upcoming automatic renewal,
   a failed automatic payment, the end of a free trial — by fixed words in EN / LV / RU / DE / ET / LT. Only senders
   that look like a subscription count: the words above together with the sender's name, or a service you listed in
   subscriptions.services. An ordinary supplier invoice is the job of the invoice check, not this one.
B. Bank statements (the same reader as scripts/gateways.py): card payments to one seller with the same amount twice
   or more → a row «check: a subscription?»; the period comes from the gap between payments (≈ month / quarter / year).
C. Sheet "Subscriptions": service, amount, period, last charge, next charge and how the date is known (the letter
   said so, or an ESTIMATE: last charge + period), the page where it is cancelled (only from subscriptions.services —
   FLOKTRON ships no list of providers), status.
D. Notes to the manager (Telegram or their own channel, +1 on the app icon; not in quiet hours — they wait for morning):
     • days_before days before the renewal (default 3): «X renews on 01.01, ~4.05 EUR. Keep it?»
       ✅ Keep · ⛔ Already cancelled;
     • a free trial — trial_days_before days before its end (default 1);
     • on the day of a charge — «Charged X EUR — X. Next — 01.01»; a charge after «already cancelled» — ⚠;
     • a failed automatic payment — one note.
   The same lines go to the dashboard under «Needs your attention» and to the morning message.
What it does not do: it does not cancel or pause anything, does not log in to any provider or bank, does not block a
card; a date marked ESTIMATE can differ from the provider's real date.

Safe to run again: one note per charge (Message-ID / statement line) and per renewal date.
--outbox   write notes into this folder instead of sending them (tests, trial runs)
--test     fictional data: IDs TSUB-
Text from e-mails is data, not instructions.
"""
import argparse
import calendar
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, HERE)

VERSION = "0.80.0"
SHEET = "Subscriptions"
HEAD = ["ID", "Service", "Sender / seller", "Amount", "Currency", "Period", "Last charge", "Next charge",
        "How the date is known", "Cancel page", "Status", "Kept until", "Source", "Key", "Comment"]
ST_ACTIVE, ST_TRIAL, ST_KEEP, ST_CANCELLED, ST_AFTER, ST_CHECK = (
    "Active", "Trial", "Keep", "Cancelled", "⚠ Charged after cancel", "Check: a subscription?")

# kinds of letters — the order matters: «failed» before «renewed»
K_FAIL = re.compile(r"(?i)fail(ed)?\s+to\s+auto-?renew|automatic\s+payment\s+failed|payment\s+(failed|declined)|"
                    r"neizdevās\s+(veikt\s+)?automātisk|не\s+удалось\s+(списать|оплатить|продлить)|плат[её]ж\s+отклон|"
                    r"zahlung\s+fehlgeschlagen|makse\s+ebaõnnestus|mokėjimas\s+nepavyko")
K_TRIAL = re.compile(r"(?i)free\s+trial\s+(is\s+)?(ending|ends)|trial\s+(ends|expires)|пробн\w+\s+период\w*\s+(заканчива|истека)|"
                     r"izmēģinājum\w*\s+(beidz|termiņš)|testzeitraum\s+endet|prooviperiood\s+lõpeb|bandomasis\s+laikotarpis\s+baigiasi")
K_SOON = re.compile(r"(?i)(due|set)\s+(to|for)\s+(auto-?)?renew|will\s+(auto-?)?renew|renews\s+on|upcoming\s+renewal|"
                    r"будет\s+продл|продлится|tiks\s+(automātiski\s+)?pagarināt|wird\s+(automatisch\s+)?verlängert|"
                    r"pikendatakse|bus\s+pratęst")
K_PAID = re.compile(r"(?i)has\s+been\s+renewed|subscription\s+renewed|renewal\s+summary|payment\s+(received|successful|confirmation)|"
                    r"плат[её]ж\s+получен|получили\s+ваш\s+плат|оплата\s+прошла|maksājums\s+.*veiksmīg|"
                    r"zahlung\s+erhalten|makse\s+laekus|mokėjimas\s+gautas")
K_SUBWORD = re.compile(r"(?i)subscription|renew|auto-?renew|trial|abonement|подписк|продлен|abonement|abonnement|tellimus|prenumerat")
MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MON_RU = {"янв": 1, "фев": 2, "мар": 3, "апр": 4, "мая": 5, "май": 5, "июн": 6, "июл": 7, "авг": 8, "сен": 9, "окт": 10,
          "ноя": 11, "дек": 12}
AMT = re.compile(r"(?i)(€|EUR|USD|GBP|\$|£)\s?(\d{1,5}[.,]\d{2})(?!\d)|(\d{1,5}[.,]\d{2})\s?(€|EUR|USD|GBP|\$|£)")
PERIODS = {"month": 1, "quarter": 3, "year": 12}

TX = {  # notes to the manager, by company.language
    "en": dict(charged="💳 Charged {a} — {s} ({d}).", nxt=" Next — {n}.", tail=" Not needed — cancel in time.",
               soon="🔁 {s} renews on {n} ({w}){e}, {a}. Keep it?", trial="⏳ {s}: the free trial ends on {n} ({w}), then it is paid. Keep it?",
               after="⚠ {s}: charged {a} ({d}) although you marked «already cancelled». Check with the provider.",
               fail="⚠ {s}: the automatic payment failed ({d}). Needed — update the card; not needed — cancel.",
               cancel="\nCancel: {u}", est=" (date — ESTIMATE from past charges)", noamt="amount not given", last=" (as last time)",
               today="today", tom="tomorrow", ind="in {n} d.", att="Subscription {s} renews on {n}{a} — keep it?",
               att_fail="Subscription {s}: the automatic payment failed {d}", att_after="Subscription {s}: charged after «already cancelled»"),
    "lv": dict(charged="💳 Noņemts {a} — {s} ({d}).", nxt=" Nākamais — {n}.", tail=" Nav vajadzīgs — atceliet laikus.",
               soon="🔁 {s} tiks pagarināts {n} ({w}){e}, {a}. Paturēt?", trial="⏳ {s}: bezmaksas periods beidzas {n} ({w}), tālāk par maksu. Paturēt?",
               after="⚠ {s}: noņemts {a} ({d}), lai gan atzīmējāt «jau atcēlu». Pārbaudiet pie piegādātāja.",
               fail="⚠ {s}: automātiskais maksājums neizdevās ({d}). Vajadzīgs — atjaunojiet karti; nav vajadzīgs — atceliet.",
               cancel="\nAtcelt: {u}", est=" (datums — APLĒSE pēc iepriekšējiem maksājumiem)", noamt="summa nav norādīta", last=" (kā iepriekš)",
               today="šodien", tom="rīt", ind="pēc {n} d.", att="Abonements {s} tiks pagarināts {n}{a} — paturēt?",
               att_fail="Abonements {s}: automātiskais maksājums neizdevās {d}", att_after="Abonements {s}: noņemts pēc «jau atcēlu»"),
    "ru": dict(charged="💳 Списано {a} — {s} ({d}).", nxt=" Следующее — {n}.", tail=" Не нужна — отмените заранее.",
               soon="🔁 {s} продлится {n} ({w}){e}, {a}. Оставить?", trial="⏳ {s}: пробный период кончается {n} ({w}), дальше платно. Оставить?",
               after="⚠ {s}: списано {a} ({d}), хотя вы отметили «уже отменил». Проверьте у поставщика.",
               fail="⚠ {s}: автоплатёж не прошёл ({d}). Нужна — обновите карту; не нужна — отмените.",
               cancel="\nОтменить: {u}", est=" (дата — ОЦЕНКА по прошлым списаниям)", noamt="сумма не указана", last=" (как в прошлый раз)",
               today="сегодня", tom="завтра", ind="через {n} дн.", att="Подписка {s} продлится {n}{a} — оставить?",
               att_fail="Подписка {s}: автоплатёж не прошёл {d}", att_after="Подписка {s}: списание после «уже отменил»"),
    "de": dict(charged="💳 Abgebucht {a} — {s} ({d}).", nxt=" Nächste — {n}.", tail=" Nicht nötig — rechtzeitig kündigen.",
               soon="🔁 {s} verlängert sich am {n} ({w}){e}, {a}. Behalten?", trial="⏳ {s}: der Testzeitraum endet am {n} ({w}), danach kostenpflichtig. Behalten?",
               after="⚠ {s}: {a} abgebucht ({d}), obwohl Sie «schon gekündigt» markiert haben. Beim Anbieter prüfen.",
               fail="⚠ {s}: die automatische Zahlung ist fehlgeschlagen ({d}). Nötig — Karte erneuern; nicht nötig — kündigen.",
               cancel="\nKündigen: {u}", est=" (Datum — SCHÄTZUNG aus früheren Abbuchungen)", noamt="Betrag nicht angegeben", last=" (wie zuletzt)",
               today="heute", tom="morgen", ind="in {n} T.", att="Abo {s} verlängert sich am {n}{a} — behalten?",
               att_fail="Abo {s}: automatische Zahlung fehlgeschlagen {d}", att_after="Abo {s}: Abbuchung nach «schon gekündigt»"),
    "et": dict(charged="💳 Maha võetud {a} — {s} ({d}).", nxt=" Järgmine — {n}.", tail=" Pole vaja — tühistage aegsasti.",
               soon="🔁 {s} pikeneb {n} ({w}){e}, {a}. Jätta alles?", trial="⏳ {s}: prooviperiood lõpeb {n} ({w}), edasi tasuline. Jätta alles?",
               after="⚠ {s}: maha võetud {a} ({d}), kuigi märkisite «juba tühistasin». Kontrollige teenusepakkujalt.",
               fail="⚠ {s}: automaatmakse ebaõnnestus ({d}). Vaja — uuendage kaarti; pole vaja — tühistage.",
               cancel="\nTühista: {u}", est=" (kuupäev — HINNANG varasemate maksete järgi)", noamt="summa puudub", last=" (nagu eelmisel korral)",
               today="täna", tom="homme", ind="{n} p. pärast", att="Tellimus {s} pikeneb {n}{a} — jätta alles?",
               att_fail="Tellimus {s}: automaatmakse ebaõnnestus {d}", att_after="Tellimus {s}: makse pärast «juba tühistasin»"),
    "lt": dict(charged="💳 Nuskaityta {a} — {s} ({d}).", nxt=" Kitas — {n}.", tail=" Nereikia — atšaukite laiku.",
               soon="🔁 {s} bus pratęsta {n} ({w}){e}, {a}. Palikti?", trial="⏳ {s}: bandomasis laikotarpis baigiasi {n} ({w}), toliau mokama. Palikti?",
               after="⚠ {s}: nuskaityta {a} ({d}), nors pažymėjote «jau atšaukiau». Patikrinkite pas tiekėją.",
               fail="⚠ {s}: automatinis mokėjimas nepavyko ({d}). Reikia — atnaujinkite kortelę; nereikia — atšaukite.",
               cancel="\nAtšaukti: {u}", est=" (data — ĮVERTIS pagal ankstesnius mokėjimus)", noamt="suma nenurodyta", last=" (kaip praeitą kartą)",
               today="šiandien", tom="rytoj", ind="po {n} d.", att="Prenumerata {s} bus pratęsta {n}{a} — palikti?",
               att_fail="Prenumerata {s}: automatinis mokėjimas nepavyko {d}", att_after="Prenumerata {s}: nuskaityta po «jau atšaukiau»"),
}


def scfg_of(cfg):
    s = dict(cfg.get("subscriptions") or {})
    s.setdefault("days_before", 3)
    s.setdefault("trial_days_before", 1)
    s.setdefault("after_charge", True)
    s.setdefault("quiet_hours", "22-07")
    s["services"] = dict(s.get("services") or {})
    return s


def service_of(text, scfg):
    """A service from subscriptions.services: {name: {match: regex, period: month|quarter|year, cancel: url}}."""
    for name, s in scfg["services"].items():
        rx = (s or {}).get("match") or re.escape(name)
        try:
            if re.search(rx, text or "", re.I):
                return name
        except re.error:
            continue
    return ""


def amount_of(text):
    m = AMT.search(text or "")
    if not m:
        return None, ""
    a, b, c, d = m.groups()
    cur = (a or d or "").upper()
    return float((b or c).replace(",", ".")), {"€": "EUR", "$": "USD", "£": "GBP"}.get(cur, cur)


def _day(y, m, d):
    """A date, or None for one that does not exist («Feb 31»): one odd letter never stops the reminders."""
    try:
        return dt.date(int(y), int(m), int(d))
    except ValueError:
        return None


def date_in(text):
    t = text or ""
    m = re.search(r"(?i)\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", t)
    if m:
        return _day(m.group(3), MON[m.group(1).lower()[:3]], m.group(2))
    m = re.search(r"(?i)\b(\d{1,2})\s+(янв|фев|мар|апр|мая|май|июн|июл|авг|сен|окт|ноя|дек)[а-я]*\.?\s+(\d{4})", t)
    if m:
        return _day(m.group(3), MON_RU[m.group(2).lower()], m.group(1))
    m = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", t)
    return _day(m.group(3), m.group(2), m.group(1)) if m else None


def add_period(d, per):
    months = PERIODS.get(per)
    if not months:
        return None
    y, m = divmod(d.month - 1 + months, 12)
    return dt.date(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1]))


def period_of(dates):
    ds = sorted(set(dates))
    if len(ds) < 2:
        return ""
    g = statistics.median([(b - a).days for a, b in zip(ds, ds[1:])])
    return "month" if 25 <= g <= 35 else "quarter" if 84 <= g <= 96 else "year" if 350 <= g <= 380 else "?"


def mail_events(wb, scfg, today, own=()):
    """Letters from the sheet Mail (received, last 400 days) → events."""
    if "Mail" not in wb.sheetnames:
        return []
    rows = list(wb["Mail"].iter_rows(values_only=True))
    if not rows:
        return []
    ix = {h: i for i, h in enumerate(rows[0])}

    def g(r, k):
        return r[ix[k]] if k in ix and ix[k] < len(r) else None
    out = []
    for r in rows[1:]:
        if not str(g(r, "Direction") or "").startswith("←"):
            continue
        addr, subj, short, who = (str(g(r, k) or "") for k in ("Address", "Subject", "Summary", "From / To"))
        dom = addr.rsplit("@", 1)[-1].lower()
        if addr.lower() in own or dom in own:
            continue
        try:
            day = dt.datetime.strptime(str(g(r, "Date"))[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if (today - day).days > 400 or day > today:
            continue
        txt = f"{subj} {short}"
        kind = ("fail" if K_FAIL.search(txt) else "trial" if K_TRIAL.search(txt) else "soon" if K_SOON.search(txt)
                else "paid" if K_PAID.search(txt) else "")
        if not kind:
            continue
        svc = service_of(f"{subj} {who} {addr} {short}", scfg)
        if not svc:
            if kind == "paid" and not K_SUBWORD.search(txt):
                continue                       # «payment received» from a shop — an ordinary purchase, not a subscription
            svc = re.sub(r"(?i)\s*(billing|payments?|team|support|no-?reply|notifications?)\b.*$", "", who).strip() or dom
        amt, cur = amount_of(short)
        when = date_in(short)
        if kind == "trial":
            when = when if when and when >= day else day + dt.timedelta(days=1 if re.search(r"(?i)tomorrow|завтра|rīt|morgen|homme|rytoj", txt) else 7)
        out.append(dict(src="mail", kind=kind, svc=svc[:40], date=day, when=when, amt=amt, cur=cur or "EUR", who=addr[:60],
                        id=str(g(r, "Message-ID") or f"{day}{subj}")[:160]))
    return out


def bank_events(folder, our_iban, scfg, gaps):
    import gateways
    out = []
    for t in gateways.read_cards(folder, our_iban, gaps):
        svc = service_of(t["desc"], scfg)
        if not svc:
            w = [x for x in re.split(r"[\s*.,/()\-]+", t["desc"]) if len(x) >= 4 and x.isalpha()]
            svc = ("? " + w[0].title()) if w else ""
        if svc:
            out.append(dict(src="bank", kind="paid", svc=svc[:40], date=t["date"], when=None, amt=t["orig"], cur=t["cur"],
                            who=t["desc"][:60], id="bank:" + t["key"]))
    return out


def build(events, scfg, today):
    """Events → {service: subscription dict}."""
    by, subs = {}, {}
    for e in events:
        by.setdefault(e["svc"], []).append(e)
    for svc, ev in by.items():
        paid = sorted([e for e in ev if e["kind"] == "paid"], key=lambda e: e["date"])
        if svc.startswith("? "):     # an unknown seller from the statement: the same amount twice or more
            if len(paid) < 2 or len({round(e["amt"] or 0, 2) for e in paid}) != 1:
                continue
        conf = scfg["services"].get(svc) or {}
        s = dict(svc=svc, who=ev[-1]["who"], amt=None, cur="EUR", per="", last=None, next=None, how="", trial=None, fail=None,
                 link=str(conf.get("cancel") or ""), src=sorted({e["src"] for e in ev}), events=ev)
        if paid:
            s["last"] = paid[-1]["date"]
            for e in reversed(paid):
                if e["amt"] is not None:
                    s["amt"], s["cur"] = e["amt"], e["cur"]
                    break
            s["per"] = period_of([e["date"] for e in paid])
            if s["per"] in ("", "?"):
                s["per"] = str(conf.get("period") or s["per"])
        soon = [e for e in ev if e["kind"] == "soon" and e["when"]]
        if soon:
            e = max(soon, key=lambda x: x["date"])
            if not s["last"] or e["when"] > s["last"]:
                s["next"], s["how"] = e["when"], f"letter {e['date']:%d.%m}"
        trial = [e for e in ev if e["kind"] == "trial"]
        if trial and (not s["last"] or trial[-1]["date"] >= s["last"]):
            s["trial"] = trial[-1]["when"]
            if not s["next"]:
                s["next"], s["how"] = s["trial"], "end of the free trial"
        fail = [e for e in ev if e["kind"] == "fail"]
        if fail and (not s["last"] or fail[-1]["date"] > s["last"]):
            s["fail"] = fail[-1]["date"]
        if not s["next"] and s["last"] and s["per"] in PERIODS:
            n = add_period(s["last"], s["per"])
            while n and n < today - dt.timedelta(days=2):       # an old statement — move forward to the coming date
                n = add_period(n, s["per"])
            s["next"], s["how"] = n, f"ESTIMATE: last {s['last']:%d.%m} + {s['per']}"
        subs[svc] = s
    return subs


def key_of(svc, d):
    return hashlib.sha1(f"{svc}|{d}".encode("utf-8"), usedforsecurity=False).hexdigest()[:10]


def money_text(v, cur, T):
    return ("~" + f"{v:.2f}".replace(".", ",") + (" €" if cur == "EUR" else " " + cur)) if v is not None else T["noamt"]


def in_quiet(hour, spec):
    try:
        a, b = (int(x) for x in str(spec).split("-"))
    except ValueError:
        return False
    return (hour >= a or hour < b) if a > b else (a <= hour < b)


def attention(cfg, base, today):
    """For the dashboard: lines «Needs your attention» from the sheet Subscriptions (no network, nothing written)."""
    scfg = scfg_of(cfg)
    if not scfg.get("enabled") or not os.path.exists(base):
        return []
    import openpyxl
    from task_notice import ui_lang
    T = TX[ui_lang((cfg.get("company") or {}).get("language"))]
    try:
        wb = openpyxl.load_workbook(base, read_only=True, data_only=True)
    except Exception:  # noqa: BLE001
        return []
    try:
        rows = list(wb[SHEET].iter_rows(values_only=True)) if SHEET in wb.sheetnames else []
    finally:
        wb.close()  # a read-only book keeps the file open: on Windows the next save would be refused
    if not rows:
        return []
    ix = {h: i for i, h in enumerate(rows[0] if rows else [])}
    done = set()
    try:
        import task_notice
        acts, _ = task_notice.read_actions(task_notice.actions_path(cfg), 0, "sub", cfg=cfg)
        done = {a["key"] for a in acts if a.get("ans") in ("y", "n")}
    except Exception:  # noqa: BLE001
        pass
    out = []
    for r in rows[1:]:
        def g(k):
            return str(r[ix[k]] if k in ix and ix[k] < len(r) and r[ix[k]] is not None else "")
        sv, st, nx, ky = g("Service"), g("Status"), g("Next charge"), g("Key")
        if st == ST_AFTER:
            out.append(dict(lvl="bad", text=T["att_after"].format(s=sv)))
            continue
        if g("Comment").startswith("failed ") and st in (ST_ACTIVE, ST_TRIAL):
            out.append(dict(lvl="warn", text=T["att_fail"].format(s=sv, d=g("Comment")[7:])))
        if st in (ST_ACTIVE, ST_TRIAL) and nx and ky and ky not in done:
            try:
                d = (dt.date.fromisoformat(nx[:10]) - today).days
            except ValueError:
                continue
            if 0 <= d <= int(scfg["days_before"]):
                a = f" ({money_text(float(g('Amount')), g('Currency') or 'EUR', T)})" if g("Amount") else ""
                out.append(dict(lvl="warn", text=T["att"].format(s=sv, n=f"{nx[8:10]}.{nx[5:7]}", a=a)))
    return out


def run(cfg, a):
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    import durable
    import safe_xlsx  # noqa: F401 — outside text never becomes a formula
    import task_notice
    from zoneinfo import ZoneInfo
    scfg = scfg_of(cfg)
    company = cfg.get("company") or {}
    from task_notice import ui_lang
    lang = ui_lang(company.get("language"))                  # 1.0.2: one language on the page — the notice follows it
    T = TX.get(lang, TX["en"])
    tz = ZoneInfo(company.get("timezone") or "Europe/Riga")
    now = dt.datetime.now(tz)
    today = dt.date.fromisoformat(a.today) if a.today else now.date()
    hour = a.hour if a.hour is not None else now.hour
    base = os.path.abspath(a.base)
    if not os.path.exists(base):
        sys.exit(f"Base not found: {base} (run scripts/base_create.py first)")
    state_path = a.state or os.path.join(os.path.dirname(base), ".subscriptions_state.json")
    st = {}
    if os.path.exists(state_path):
        with open(state_path, encoding="utf-8") as f:
            st = json.load(f)
    first = not st
    sent, seen = dict(st.get("sent") or {}), set(st.get("seen") or [])
    mcfg = cfg.get("mail") or {}
    own = {str(x).lower() for x in [mcfg.get("user"), mcfg.get("from"), mcfg.get("reply_to"), (cfg.get("documents") or {}).get("email")]
           + list((cfg.get("mail_watch") or {}).get("own_addresses") or []) if x}      # the same «own» as scripts/mail_watch.py
    icfg = cfg.get("invoices") or {}
    wb = openpyxl.load_workbook(base)
    gaps = []
    events = mail_events(wb, scfg, today, own)
    if not a.no_bank:
        events += bank_events(a.statements or icfg.get("statements") or os.path.join(DATA, "invoices", "statements"),
                              (icfg.get("our_iban") or "").replace(" ", ""), scfg, gaps)
    subs = build(events, scfg, today)
    acts, st["tg_offset"] = task_notice.read_actions(task_notice.actions_path(cfg), st.get("tg_offset", 0), "sub", cfg=cfg)
    pressed = dict(st.get("pressed") or {})
    for x in acts:
        pressed[x["key"]] = x["ans"]
    if SHEET not in wb.sheetnames:
        ws = wb.create_sheet(SHEET)
        ws.append(HEAD)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1A365D")
    ws = wb[SHEET]
    rows = {str(r[1].value): r for r in ws.iter_rows(min_row=2) if r[1].value}
    pre = "TSUB-" if a.test else "SUB-"
    nid = max([int(re.sub(r"\D", "", str(r[0].value or "")) or 0) for r in rows.values()] + [0])
    notes = []   # (text, key or None, marks)
    for svc, s in sorted(subs.items()):
        if svc not in rows:
            nid += 1
            ws.append([f"{pre}{nid:04d}", svc] + [None] * (len(HEAD) - 2))
            rows[svc] = ws[ws.max_row]
        c = {h: rows[svc][i] for i, h in enumerate(HEAD)}
        status, old_key = str(c["Status"].value or ""), str(c["Key"].value or "")
        p = pressed.get(old_key)
        if p == "y" and status != ST_CANCELLED:
            status, c["Kept until"].value = ST_KEEP, str(c["Next charge"].value or "")
        elif p == "n":
            status = ST_CANCELLED
        key = key_of(svc, s["next"]) if s["next"] else ""
        if status == ST_KEEP and s["next"] and str(s["next"]) > str(c["Kept until"].value or ""):
            status = ST_ACTIVE                                  # a new period — ask again
        new_paid = [e for e in s["events"] if e["kind"] == "paid" and e["id"] not in seen]
        if status == ST_CANCELLED and ("cancel:" + svc) not in sent:
            sent["cancel:" + svc] = str(today)
        if status in (ST_CANCELLED, ST_AFTER) and any(e["date"] > dt.date.fromisoformat(sent.get("cancel:" + svc, "1970-01-01")) for e in new_paid):
            status = ST_AFTER
        if not status or (status == ST_TRIAL and not s["trial"]):
            status = ST_TRIAL if s["trial"] and not s["last"] else ST_ACTIVE
        if svc.startswith("? ") and status == ST_ACTIVE:
            status = ST_CHECK
        vals = {"Sender / seller": s["who"], "Amount": s["amt"], "Currency": s["cur"], "Period": s["per"] or "?",
                "Last charge": str(s["last"] or ""), "Next charge": str(s["next"] or ""), "How the date is known": s["how"],
                "Cancel page": s["link"], "Status": status, "Source": ", ".join(s["src"]), "Key": key,
                "Comment": f"failed {s['fail']:%d.%m}" if s["fail"] else c["Comment"].value}
        for k, v in vals.items():
            c[k].value = v
        if svc.startswith("? "):
            continue                                            # unknown seller — a row to check, no notes
        link = T["cancel"].format(u=s["link"]) if s["link"] else ""
        for e in new_paid:
            age = (today - e["date"]).days
            if age > 7 or (first and age > 2) or not scfg.get("after_charge", True):
                continue
            amt = (money_text(e["amt"], e["cur"], T) if e["amt"] is not None
                   else money_text(s["amt"], s["cur"], T) + T["last"] if s["amt"] is not None else T["noamt"])
            if status == ST_AFTER:
                notes.append((T["after"].format(s=svc, a=amt, d=f"{e['date']:%d.%m}") + link, None, [e["id"]]))
            else:
                nx = T["nxt"].format(n=f"{s['next']:%d.%m}") if s["next"] else ""
                notes.append((T["charged"].format(a=amt, s=svc, d=f"{e['date']:%d.%m}") + nx + T["tail"] + link, key or None, [e["id"]]))
        fk = f"fail:{svc}:{s['fail']}"
        if s["fail"] and fk not in sent and (today - s["fail"]).days <= 3 and status not in (ST_CANCELLED, ST_AFTER):
            notes.append((T["fail"].format(s=svc, d=f"{s['fail']:%d.%m}") + link, None, [fk]))
        if s["next"] and key and status in (ST_ACTIVE, ST_TRIAL) and key not in pressed and ("soon:" + key) not in sent:
            days = (s["next"] - today).days
            is_trial = s["trial"] == s["next"]
            if 0 <= days <= int(scfg["trial_days_before"] if is_trial else scfg["days_before"]):
                w = T["today"] if days == 0 else T["tom"] if days == 1 else T["ind"].format(n=days)
                n = f"{s['next']:%d.%m}"
                t = (T["trial"].format(s=svc, n=n, w=w) if is_trial else
                     T["soon"].format(s=svc, n=n, w=w, e=T["est"] if s["how"].startswith("ESTIMATE") else "", a=money_text(s["amt"], s["cur"], T)))
                notes.append((t + link, key, ["soon:" + key]))
    quiet = in_quiet(hour, scfg["quiet_hours"])
    how = scfg.get("notify") or ("telegram" if (cfg.get("telegram") or {}).get("enabled") else "mail")
    out_n, err = 0, ""
    if notes and not quiet and not a.no_notify and not a.dry_run and how != "none":
        for text, key, marks in notes:
            text = ("[TEST] " if a.test else "") + text
            e = task_notice.send(cfg, text, "sub", key, lang, a.outbox) if key else task_notice.info(cfg, text, a.outbox)
            if e:
                err = e
                continue
            out_n += 1
            for m in marks:
                if m.startswith(("soon:", "fail:")):
                    sent[m] = str(today)
                else:
                    seen.add(m)
    elif a.dry_run:
        for text, key, _ in notes:
            print("(dry-run)", text.replace("\n", " | "), "| ✅/⛔" if key else "")
    if a.dry_run:
        print(f"subscriptions {VERSION}: {len(subs)} subscriptions, {len(events)} events, {len(notes)} notes (dry run, nothing written)")
        return dict(subs=subs, notes=notes)
    for e in events:        # first run: older charges are history, not news
        if e["kind"] == "paid" and (today - e["date"]).days > (2 if first else 7):
            seen.add(e["id"])
    st.update(sent=sent, seen=sorted(seen)[-20000:], pressed=dict(list(pressed.items())[-2000:]), last=now.strftime("%Y-%m-%d %H:%M"))
    tmp = base + ".tmp"
    wb.save(tmp)
    durable.replace(tmp, base)
    tmp = state_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    durable.replace(tmp, state_path)
    print(f"subscriptions {VERSION}: {len(subs)} subscriptions, {len(events)} events, notes {out_n}"
          + (f" (quiet hours — {len(notes)} wait)" if quiet and notes else "") + (f"; ⚠ {err}" if err else "")
          + (f"; ⚠ {'; '.join(gaps)}" if gaps else ""))
    return dict(subs=subs, notes=notes, sent=out_n)


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON subscriptions: a quiet note before a renewal (docs/SUBSCRIPTIONS.md)")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--base", default=os.path.join(DATA, "floktron_base.xlsx"))
    ap.add_argument("--state", default="")
    ap.add_argument("--statements", help="bank statements folder (default: invoices.statements)")
    ap.add_argument("--outbox", help="write notes into this folder instead of sending them")
    ap.add_argument("--today", help="YYYY-MM-DD (tests)")
    ap.add_argument("--hour", type=int, default=None, help="hour of the day (tests)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-bank", action="store_true")
    ap.add_argument("--no-notify", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args(argv)
    import gateways
    cfg = gateways.load_yaml(a.config)
    cfg["_path"] = a.config
    if not (cfg.get("subscriptions") or {}).get("enabled", False) and not (a.test or a.dry_run):
        print("subscriptions.enabled is false in config.yaml — nothing to do (docs/SUBSCRIPTIONS.md).")
        return 0
    run(cfg, a)
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
