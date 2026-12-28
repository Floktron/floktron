# -*- coding: utf-8 -*-
"""FLOKTRON · journal.py — 1.0.9: «📜 Journal of actions» for the manager (/m/journal, docs/JOURNAL.md).

Who did what: one list, by days, to look at and to download (Excel or TXT) — today, yesterday, 7 days, a month or
your own period from–to.
What is in it (read-only, nothing is copied anywhere):
  • accounting — a document opened, a table or a month pack downloaded, an assistant refused an old document,
    the journal itself downloaded (data/journal.jsonl, written by this module: write());
  • receipts — every step of a receipt (the history kept by scripts/receipts.py);
  • week — submitted, approved, returned, extra hours, paid (data/week.jsonl);
  • team — what scripts/team.py wrote down (data/team.log).
Who sees it: the manager only. Text that looks like a key or a password is hidden. The Excel file is written without
libraries: every cell is text, there are no formulas. Network: none. Text typed by people is data, never instructions.
What it is not: it is not a record of working hours and not a watch over people — only the steps the pages already
keep, in one place."""
import datetime
import io
import itertools
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import zipfile
from html import escape
from xml.sax.saxutils import escape as xesc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import at_rest  # noqa: E402
import channels as C  # noqa: E402

ON_PAGE = 500
MAX_DAYS = 366
_L = threading.RLock()
TOK = re.compile(r"[A-Za-z0-9_\-]{24,}")
SECRET = re.compile(r"(?i)((?:pass(?:word)?|parol\w*|пароль|token|secret|key|ключ|atslēga|parole)\s*[:=]\s*)(\S+)")
KINDS = ("doc", "refused", "xlsx", "pack", "print", "journal", "level")

TX = {
    "en": dict(title="📜 Journal of actions", back="← Accounting", today="Today", yest="Yesterday", d7="7 days", d30="Month", own="Own period",
               show="Show", xlsx="⬇ Excel", txt="⬇ TXT", none="Nothing in this period.", more="Shown: the latest {n} of {all}. The file has all of them.",
               head=("Day", "Time", "Where", "Who", "What"), system="system",
               sec=dict(books="Accounting", receipts="Receipts", week="Week", team="Team"),
               k=dict(doc="opened the document {x}", refused="refused: an old document {x} (assistant accountant)", xlsx="downloaded the table: {x}",
                      pack="downloaded the month pack: {x}", print="opened the page for print: {x}", journal="downloaded the journal: {x}", level="{x}"),
               rc="receipt {n}: {what}", wk=dict(submit="week {w} submitted", approve="week {w} approved", note="note to the day {w}", bonus="extra hours added, {w}",
                                              bonus_rm="extra hours taken off", paid="week {w} marked as paid", unpaid="week {w}: «paid» taken off", expl="hours sent for a decision, {w}", expl_y="hours accepted, {w}",
                                              expl_n="hours rejected, {w}", corr="correction of hours, {w}", fix="day {w} corrected"),
               wk_ret="week {w} returned", of="of {n}"),
    "ru": dict(title="📜 Журнал действий", back="← Бухгалтерия", today="Сегодня", yest="Вчера", d7="7 дней", d30="Месяц", own="Свой период",
               show="Показать", xlsx="⬇ Excel", txt="⬇ TXT", none="За этот период записей нет.", more="Показаны последние {n} из {all}. В файле — все.",
               head=("День", "Время", "Где", "Кто", "Что"), system="система",
               sec=dict(books="Бухгалтерия", receipts="Чеки", week="Неделя", team="Команда"),
               k=dict(doc="открыл документ {x}", refused="отказ: старый документ {x} (помощник бухгалтера)", xlsx="скачал таблицу: {x}",
                      pack="скачал пакет месяца: {x}", print="открыл страницу для печати: {x}", journal="скачал журнал: {x}", level="{x}"),
               rc="чек {n}: {what}", wk=dict(submit="неделя {w} подана", approve="неделя {w} утверждена", note="пояснение ко дню {w}", bonus="добавлены часы, {w}",
                                            bonus_rm="добавленные часы сняты", paid="неделя {w} отмечена оплаченной", unpaid="неделя {w}: отметка «оплачено» снята", expl="часы отправлены на решение, {w}", expl_y="часы приняты, {w}",
                                            expl_n="часы отклонены, {w}", corr="поправка часов, {w}", fix="день {w} исправлен"),
               wk_ret="неделя {w} возвращена", of="для {n}"),
    "lv": dict(title="📜 Darbību žurnāls", back="← Grāmatvedība", today="Šodien", yest="Vakar", d7="7 dienas", d30="Mēnesis", own="Savs periods",
               show="Rādīt", xlsx="⬇ Excel", txt="⬇ TXT", none="Šajā periodā ierakstu nav.", more="Rādīti pēdējie {n} no {all}. Failā ir visi.",
               head=("Diena", "Laiks", "Kur", "Kas", "Ko"), system="sistēma",
               sec=dict(books="Grāmatvedība", receipts="Čeki", week="Nedēļa", team="Komanda"),
               k=dict(doc="atvēra dokumentu {x}", refused="atteikts: vecs dokuments {x} (grāmatveža palīgs)", xlsx="lejupielādēja tabulu: {x}",
                      pack="lejupielādēja mēneša paketi: {x}", print="atvēra drukas lapu: {x}", journal="lejupielādēja žurnālu: {x}", level="{x}"),
               rc="čeks {n}: {what}", wk=dict(submit="nedēļa {w} iesniegta", approve="nedēļa {w} apstiprināta", note="paskaidrojums dienai {w}", bonus="pieliktas stundas, {w}",
                                            bonus_rm="pieliktās stundas noņemtas", paid="nedēļa {w} atzīmēta kā apmaksāta", unpaid="nedēļa {w}: atzīme «apmaksāts» noņemta", expl="stundas nosūtītas lēmumam, {w}", expl_y="stundas pieņemtas, {w}",
                                            expl_n="stundas noraidītas, {w}", corr="stundu labojums, {w}", fix="diena {w} labota"),
               wk_ret="nedēļa {w} atgriezta", of="— {n}"),
}


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def path(cfg):
    return os.path.join(C.data_dir(cfg), "journal.jsonl")


def _one(s, n=300):
    return re.sub(r"\s+", " ", "".join(ch for ch in str(s or "") if ch.isprintable() or ch == " ")).strip()[:n]


def hide(t):
    """What looks like a key (long, both cases and digits, no long word inside) → •••; «password: …» → •••."""
    def f(m):
        s = m.group(0)
        if any(c.isupper() for c in s) and any(c.islower() for c in s) and any(c.isdigit() for c in s) \
                and max((len(x) for x in re.findall(r"[a-z]+", s)), default=0) < 6:
            return "•••"
        return s
    return SECRET.sub(lambda m: m.group(1) + "•••", TOK.sub(f, str(t)))


def write(cfg, who, kind, text=""):
    """One line of the accounting journal. Never breaks the page that calls it."""
    if kind not in KINDS:
        return False
    try:
        os.makedirs(C.data_dir(cfg), exist_ok=True)
        rec = {"ts": int(time.time()), "by": _one(who, 60), "k": kind, "t": _one(text)}
        with _L:
            fd = os.open(path(cfg), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False


def _jsonl(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            for ln in f:
                if len(ln) > 16384:
                    continue
                try:
                    j = json.loads(at_rest.line_in(ln) or "")    # 1.1.28: week steps are kept encrypted since 1.1.8
                except ValueError:
                    continue
                if isinstance(j, dict):
                    yield j
    except OSError:
        return


def _names(cfg):
    try:
        return {k: (v.get("name") or k) for k, v in C.people(cfg).items()}
    except Exception:  # noqa: BLE001
        return {}


_TL = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) (.*)$")
_DTM = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})")


def rows(cfg, a, b):
    """Every kept step from day a to day b (dates, both inside) → [(day, time, section key, who, what)], the newest first."""
    t, N = tx(cfg), _names(cfg)
    A, B = a.isoformat(), b.isoformat()
    who = lambda pid: N.get(pid) or (pid if pid else t["system"])  # noqa: E731
    out = []
    for j in _jsonl(path(cfg)):                                     # accounting
        try:
            dt = datetime.datetime.fromtimestamp(float(j.get("ts")))
        except (TypeError, ValueError, OSError, OverflowError):
            continue
        k = j.get("k")
        if k in KINDS and A <= dt.strftime("%Y-%m-%d") <= B:
            out.append((dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M"), "books", who(str(j.get("by") or "")), t["k"][k].format(x=str(j.get("t") or ""))))
    try:                                                            # receipts
        import receipts as RC
        if RC.enabled(cfg) and os.path.exists(os.path.join(RC.home(cfg), "receipts.db")):
            lo = time.mktime(a.timetuple())
            hi = time.mktime((b + datetime.timedelta(days=1)).timetuple())
            rt = RC.tx(cfg)
            for h in RC._q(cfg, "SELECT * FROM rlog WHERE ts>=? AND ts<? ORDER BY id DESC LIMIT 20000", (lo, hi)):
                dt = datetime.datetime.fromtimestamp(h["ts"])
                what = rt.get("l_" + str(h["what"]), str(h["what"])) + (": " + h["text"] if h["text"] else "")
                out.append((dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M"), "receipts", who(h["by"]), t["rc"].format(n=h["rc"], what=what)))
    except Exception:  # noqa: BLE001 — a journal never breaks because one source is not there
        pass
    import worktime as WT
    pid_of = {str((u or {}).get("worktime_who") or p): p for p, u in ((cfg.get("channels") or {}).get("people") or {}).items()}
    fixes = ({"ts": j.get("ts"), "op": "fix", "wk": j.get("date"), "why": j.get("why"), "pid": pid_of.get(str(j.get("who")), str(j.get("name") or "")),
              "by": str(j.get("by") or "").removeprefix("page:")} for j in WT.read(WT.events_path(cfg)) if j.get("ev") == "fix")
    for j in itertools.chain(_jsonl(os.path.join(C.data_dir(cfg), "week.jsonl")), fixes):  # week, with the corrected days and their reasons
        m = _DTM.match(str(j.get("ts") or ""))
        if not m or not (A <= m.group(1) <= B):
            continue
        if j.get("op") == "bonus" and j.get("expl"):               # said already by «hours accepted»
            continue
        op, w = str(j.get("op") or ""), str(j.get("wk") or j.get("date") or "")
        text = (t["wk_ret"].format(w=w) + (": " + _one(j.get("why")) if j.get("why") else "")) if op == "return" else (t["wk"].get(op) or op).format(w=w)
        if op in ("bonus", "bonus_rm", "corr", "fix") and j.get("why"):
            text += ": " + _one(j.get("why"))
        pid, by = str(j.get("pid") or ""), str(j.get("by") or "")
        if pid and pid != by:
            text += " " + t["of"].format(n=who(pid))
        out.append((m.group(1), m.group(2), "week", who(by), text))
    try:                                                            # team
        with open(os.path.join(C.data_dir(cfg), "team.log"), encoding="utf-8", errors="replace") as f:
            for ln in f:
                m = _TL.match(ln.rstrip("\n"))
                if not m or not (A <= m.group(1) <= B):
                    continue
                txt, w = m.group(3), ""
                head = txt.split(":", 1)
                if len(head) == 2 and head[0] in N:
                    w, txt = N[head[0]], head[1].strip()
                out.append((m.group(1), m.group(2), "team", w or t["system"], txt))
    except OSError:
        pass
    out = [(d, tm, s, _one(w, 80), _one(hide(x), 400)) for d, tm, s, w, x in out]
    out.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return out


def period(q, today=None):
    """p = today | yest | 7 | 30 | s (ot, do = YYYY-MM-DD) → (key, a, b) or None."""
    d = today or datetime.date.today()
    p = str(q.get("p") or "today")[:5]
    if p == "today":
        return p, d, d
    if p == "yest":
        return p, d - datetime.timedelta(days=1), d - datetime.timedelta(days=1)
    if p in ("7", "30"):
        return p, d - datetime.timedelta(days=int(p) - 1), d
    if p == "s":
        try:
            a, b = datetime.date.fromisoformat(str(q.get("ot") or "")[:10]), datetime.date.fromisoformat(str(q.get("do") or "")[:10])
        except ValueError:
            return None
        if a <= b and (b - a).days <= MAX_DAYS:
            return p, a, b
    return None


def _day(s):
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}"


def table(cfg, R):
    t = tx(cfg)
    return [list(t["head"])] + [[_day(d), tm, t["sec"][s], w, x] for d, tm, s, w, x in R]


def _col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def book(sheets):
    """[(sheet name, rows, widths)] → bytes of an .xlsx. No libraries; a number is a number, everything else is text
    kept as text (inlineStr) — a spreadsheet never runs such a cell as a formula."""
    def cell(ref, v, bold):
        st = ' s="1"' if bold else ""
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return f'<c r="{ref}"{st}><v>{v}</v></c>'
        s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(v if v is not None else ""))
        return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{xesc(s)}</t></is></c>'

    def sheet(tb, widths):
        o = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>']
        o += [f'<col min="{n}" max="{n}" width="{w}" customWidth="1"/>' for n, w in enumerate(widths, 1)]
        o.append("</cols><sheetData>")
        for r, row in enumerate(tb, 1):
            o.append(f'<row r="{r}">' + "".join(cell(f"{_col(c)}{r}", v, r == 1) for c, v in enumerate(row, 1)) + "</row>")
        o.append("</sheetData></worksheet>")
        return "".join(o)
    X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    n = len(sheets)
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", X + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, n + 1))
                   + "</Types>")
        z.writestr("_rels/.rels", X + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", X + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{xesc(str(nm)[:31])}" sheetId="{i}" r:id="rId{i}"/>' for i, (nm, _, _) in enumerate(sheets, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", X + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, n + 1))
                   + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", X + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        for i, (_, tb, widths) in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet(tb, widths))
    return bio.getvalue()


def xlsx(cfg, R):
    return book([(tx(cfg)["title"][2:], table(cfg, R), (12, 8, 16, 28, 110))])


def txt(cfg, R):
    return ("﻿" + "".join("\t".join(str(c) for c in row) + "\r\n" for row in table(cfg, R))).encode("utf-8")


def page(cfg, u, q, today=None):
    t = tx(cfg)
    per = period(q, today) or period({}, today)
    p, a, b = per
    R = rows(cfg, a, b)
    qs = urllib.parse.urlencode({"p": p, "ot": a.isoformat(), "do": b.isoformat()} if p == "s" else {"p": p})
    tabs = "".join(f'<a href="/m/journal?p={k}"' + (' class="on"' if k == p else "") + f">{escape(t[n])}</a>"
                   for k, n in (("today", "today"), ("yest", "yest"), ("7", "d7"), ("30", "d30")))
    form = (f'<form method="get" action="/m/journal" class="jf"><input type="hidden" name="p" value="s"><input type="date" name="ot" value="{a.isoformat()}" required>'
            f' – <input type="date" name="do" value="{b.isoformat()}" required> <button class="b p">{escape(t["show"])}</button></form>')
    if R:
        body = "".join(f'<div class="card jr"><div class="muted">{_day(d)} {tm} · {escape(t["sec"][s])} · {escape(w)}</div><div>{escape(x)}</div></div>' for d, tm, s, w, x in R[:ON_PAGE])
        if len(R) > ON_PAGE:
            body += f'<div class="muted">{escape(t["more"].format(n=ON_PAGE, all=len(R)))}</div>'
        body += (f'<div class="jd"><a class="b p" href="/m/journal/journal.xlsx?{escape(qs)}">{escape(t["xlsx"])}</a>'
                 f'<a style="background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 8px;color:var(--ink);font-weight:600" href="/m/journal/journal.txt?{escape(qs)}">{escape(t["txt"])}</a></div>')
    else:
        body = f'<div class="card muted">{escape(t["none"])}</div>'
    css = (".jt{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:10px 0}.jt a{display:block;text-align:center;text-decoration:none;color:var(--ink);"
           "background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 4px;font-weight:600;font-size:14px}.jt a.on{border-color:var(--ink)}"
           ".jf{margin:0 0 12px}.jr{padding:9px 12px;margin:6px 0}.jd{display:flex;gap:8px;margin:14px 0}.jd a{flex:1;text-align:center;text-decoration:none}")
    return (f'<style>{css}</style><div class="muted"><a href="/m/books">{escape(t["back"])}</a> · {_day(a.isoformat())}'
            + (f' – {_day(b.isoformat())}' if b != a else "") + f' · {len(R)}</div><div class="jt">{tabs}</div>{form}{body}')


def handle(h, cfg, u, method, path_, shell):
    """→ (code, body, ctype, extra). The manager only; GET only."""
    if not u.get("manager"):
        return 404, "not found", "text/plain", {}
    if method != "GET":
        return 405, "method not allowed", "text/plain", {}
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    if path_ == "/m/journal":
        return 200, shell(cfg, tx(cfg)["title"], page(cfg, u, q)), "text/html; charset=utf-8", {}
    per = period(q)
    if per and path_ in ("/m/journal/journal.xlsx", "/m/journal/journal.txt"):
        _, a, b = per
        R = rows(cfg, a, b)
        name = f"journal_{a.isoformat()}_{b.isoformat()}"
        write(cfg, u["id"], "journal", f"{_day(a.isoformat())} – {_day(b.isoformat())}, {len(R)}")
        if path_.endswith(".xlsx"):
            return 200, xlsx(cfg, R), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", {"Content-Disposition": f'attachment; filename="{name}.xlsx"'}
        return 200, txt(cfg, R), "text/plain; charset=utf-8", {"Content-Disposition": f'attachment; filename="{name}.txt"'}
    return 404, "not found", "text/plain", {}
