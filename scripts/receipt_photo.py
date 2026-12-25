#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLOKTRON — the photo of a receipt is read on this computer and compared with what the person typed (1.0.2).

For the one who confirms or refunds a receipt (scripts/receipts.py) the card gets one line:
  ✓ the amount matches the total of the receipt · ⚠ the amount is on the photo but is not the total · ⚠ the amount is
  not on the photo · handed in as fuel but no fuel is seen · the receipt is older than 30 days · the same receipt is
  already in the system · the receipt is from another country.
It is a hint for a person, never a decision: nothing is blocked and nothing is declined by it.

The text is read by what the computer already has — nothing is installed and nothing leaves the computer:
  macOS   — the system's own text recognition (Vision), called through osascript;
  Windows — the system's own text recognition (Windows.Media.Ocr), called through PowerShell;
  Linux   — the program «tesseract», if it is installed.
No reader on the computer, a PDF, or a photo that cannot be read → the line is simply absent.
What it does not do: it does not read handwriting reliably, does not check the goods on the receipt against the kind
of expense (except fuel), does not check the street or the town, and a wrong reading is possible — the photo is the
truth, the line only says where to look.
The result is kept next to the receipts (table «photo» in receipts.db), read once in the background."""
import datetime
import itertools
import json
import os
import re
import subprocess  # nosec B404 — only the system's own text recognition is started, with a fixed command line
import sys
import tempfile
import threading
import time
import unicodedata

VERSION = 2                            # 2 — the rules of the total of 1.1.34: photos read before are read again
MAX_AGE_DAYS = 30
TIMEOUT = 120
_L = threading.RLock()
_RUN = set()
_ONE = threading.Lock()                # one photo is read at a time: a flood of receipts does not start a flood of readers

RX_SUM = re.compile(r"(?<![\d.,:])(\d{1,5})[.,](\d{2})(?![.,]?\d|\s?%)")
RX_TOTAL = re.compile(r"[KК][OО0][PРp][AĀÃĂÄАaāãăä]\b|kopsumma|summa\s+apmaksai|apmaksai|\btotal\b|итого|к\s+оплате|\bsumme\b|gesamt|"
                      r"\bkokku\b|i[sš]\s+viso|\bviso\b|\brazem\b|do\s+zap[lł]aty|\bsuma\b", re.I)
RX_NOT_TOTAL = re.compile(r"PVN|PVM|\bVAT\b|MwSt|KM\b|НДС|bez\s+atlaid|ietaup|cena|subtotal|zwischensumme", re.I)
RX_TAX_RATE = re.compile(r"(?<![^\W\d_])[A-Za-z]\s?=\s?$")
RX_NR = re.compile(r"(?:[CČcč]eka\s+numurs|Dokuments|Kv[iī]ts|Receipt\s+(?:no|nr|number)|Beleg(?:-?\s?Nr)?|Чек\s*№|Kviitung\s+nr|Kvito\s+nr)\.?\s*:?\s*#?\s*(\d{3,12})", re.I)
RX_FUEL = re.compile(r"EUR\s*/\s*L\b|€\s*/\s*l\b|d[iī]ze[lļ]|diesel|benz[iī]n|petrol|\bmiles\b|futura|\bLPG\b|adblue|\b9[58]\s?E?\b\s*(?:oct)?|дизел|бензин|\bДТ\b", re.I)
RX_PUMP = re.compile(r"(?<![^\W_])(?:s[uoi]kn[il1][s5]|[dpo]?[il1]ze[l1jt\]!|i]{1,2} ?d)(?![^\W_])", re.I)      # «Sūknis 6», «Dīzeļd.» read badly
RX_DATE = re.compile(r"(?<!\d)(\d{2})[./](\d{2})[./](20\d{2})(?!\d)|(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)")
RX_TIME = re.compile(r"(?<!\d)([01]\d|2[0-3]):[0-5]\d(?!\d)")
# a tax number of a company: the letters of the country and its own number of digits
RX_TAXNO = re.compile(r"(?<![A-Z])(?:(LV)\s?\d{11}|(LT)\s?(?:\d{12}|\d{9})|(EE)\s?\d{9}|(PL)\s?\d{10}|(DE)\s?\d{9}|(FI)\s?\d{8}|(SE)\s?\d{12}|"
                      r"(FR)\s?[A-Z0-9]{2}\d{9}|(NL)\s?\d{9}B\d{2}|(AT)\s?U\d{8}|(ES)\s?[A-Z0-9]\d{7}[A-Z0-9]|(IT)\s?\d{11}|(IE)\s?\d{7}[A-Z]{1,2}|(DK)\s?\d{8})(?![A-Z0-9])")

JXA = r"""ObjC.import('Foundation'); ObjC.import('Vision'); ObjC.import('AppKit');
function run(argv) {
  var h = $.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath(argv[0]), $());
  var rq = $.VNRecognizeTextRequest.alloc.init;
  rq.recognitionLevel = 0; rq.usesLanguageCorrection = false;
  if (!h.performRequestsError($.NSArray.arrayWithObject(rq), Ref())) return '';
  var out = [], res = rq.results, n = res.count;
  for (var i = 0; i < n; i++) {
    var o = res.objectAtIndex(i), c = o.topCandidates(1);
    if (!c.count) continue;
    var t = c.objectAtIndex(0), b = o.boundingBox;
    out.push(t.confidence.toFixed(2) + '\t' + (b.origin.y + b.size.height / 2).toFixed(4) + '\t' + ObjC.unwrap(t.string));
  }
  return out.join('\n');
}"""

PS1 = r"""param([string]$Path)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $eng) { exit 3 }
$res = Await ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
$h = [double]$bmp.PixelHeight
foreach ($ln in $res.Lines) {
  $y = 0.0; $n = 0
  foreach ($w in $ln.Words) { $y += $w.BoundingRect.Y + $w.BoundingRect.Height / 2; $n++ }
  if ($n -gt 0 -and $h -gt 0) { $y = 1.0 - ($y / $n) / $h }
  Write-Output ("1.00`t{0:F4}`t{1}" -f $y, $ln.Text)
}"""


# 1.0.7 — the town on the receipt against the place the receipt belongs to. Towns of Latvia (as written · as written in
# Russian) and parts of Riga are built in; a company in another country lists its own in channels.receipts.towns.
TOWNS = [("Rīga", "рига"), ("Jūrmala", "юрмала"), ("Liepāja", "лиепая"), ("Daugavpils", "даугавпилс"), ("Jelgava", "елгава"),
         ("Ventspils", "вентспилс"), ("Rēzekne", "резекне"), ("Valmiera", "валмиера"), ("Jēkabpils", "екабпилс"), ("Ogre", "огре"),
         ("Tukums", "тукумс"), ("Cēsis", "цесис"), ("Salaspils", "саласпилс"), ("Kuldīga", "кулдига"), ("Sigulda", "сигулда"),
         ("Olaine", "олайне"), ("Saldus", "салдус"), ("Talsi", "талси"), ("Dobele", "добеле"), ("Bauska", "бауска"), ("Ādaži", "адажи"),
         ("Mārupe", "марупе"), ("Ķekava", "кекава"), ("Aizkraukle", "айзкраукле"), ("Madona", "мадона"), ("Limbaži", "лимбажи"),
         ("Alūksne", "алуксне"), ("Gulbene", "гулбене"), ("Līvāni", "ливаны"), ("Krāslava", "краслава"), ("Ludza", "лудза"),
         ("Preiļi", "прейли"), ("Balvi", "балви"), ("Smiltene", "смилтене"), ("Valka", "валка"), ("Carnikava", "царникава"),
         ("Ikšķile", "икшкиле"), ("Lielvārde", "лиелварде"), ("Kandava", "кандава"), ("Grobiņa", "гробиня"), ("Aizpute", "айзпуте"),
         ("Saulkrasti", "саулкрасты"), ("Baldone", "балдоне"), ("Iecava", "иецава")]
RIGA_PARTS = ["teika", "тейк", "plavnieki", "плявниек", "purvciems", "пурвциемс", "imanta", "имант", "ziepniekkalns", "kengarags",
              "кенгарагс", "mezciems", "межциемс", "zolitude", "золитуд", "agenskalns", "агенскалнс", "jugla", "югл", "bolderaja",
              "болдера", "mezaparks", "межапарк"]
EXTRA_TOWNS = []                       # set by scripts/receipts.py from channels.receipts.towns before a photo is read
RX_STREET = r"(?!\s+(?:iela|ie\b|gatve|soseja|sos\b|prospekts|bulvaris|laukums|dambis|street|str\b|strasse|tänav|gatvė))"


def _fold(t):
    return "".join(c for c in unicodedata.normalize("NFKD", str(t or "").lower()) if not unicodedata.combining(c))


def _town_names(extra=None):
    ex = [str(x).strip()[:40] for x in (EXTRA_TOWNS if extra is None else extra) if str(x).strip()]
    return [(a, b) for a, b in TOWNS] + [(x, "") for x in ex if _fold(x) not in {_fold(a) for a, _ in TOWNS}]


def towns(L, extra=None):
    """Towns in the head of the receipt (top down, no repeats). A town that is a street name («Rīgas iela», «Riga street»)
    and the line of the legal address with its continuation do not count: the shop stands somewhere else."""
    out, skip = [], False
    rx = [(a, re.compile(r"(?<![^\W\d_])" + re.escape(_fold(a)) + r"(?![^\W\d_])" + RX_STREET)) for a, _ in _town_names(extra)]
    for cf, y, t in L[:14]:
        f = _fold(t)
        legal = bool(re.search(r"jur\.?\s?adr|juridisk|legal address|registered office", f))
        if legal or skip:
            skip = legal and f.rstrip().endswith((",", ":")) and not any(r.search(f) for _, r in rx)
            continue
        for a, r in rx:
            if r.search(f) and a not in out:
                out.append(a)
    return out


def place_towns(place, extra=None):
    """Towns named in the place a receipt belongs to («Teika, house 12», «Rīga–Liepāja», «Kuldīga, Ganību 22»)."""
    f, out = _fold(place), []

    def stem(x):
        return re.escape(x[:-1] if len(x) > 4 and x[-1] in "aeiаеияы" else x)
    for a, b in _town_names(extra):
        alt = "|".join(stem(_fold(x)) for x in (a, b) if x)
        if re.search(r"(?<![^\W\d_])(?:" + alt + r")[^\W\d_]{0,2}(?![^\W\d_])", f):
            out.append(a)
    if "Rīga" not in out and any(x in f for x in RIGA_PARTS):
        out.append("Rīga")
    return out


# 1.0.7 — the total of a crumpled receipt, the kind of the shop, fuel apart from other purchases.
CYR = str.maketrans("АВЕКМНОРСТХаеорсух", "ABEKMHOPCTXaeopcyx")          # look-alike letters a reader mixes up
RX_AMT = re.compile(r"(?<![\d.,])(\d{1,5})[.,] ?(\d{2})(?![\d])")
VAT_RATES = (0.21, 0.12, 0.05, 0.10, 0.04)     # the rates the check was tried on; channels.receipts.vat_rates gives your own
KINDS = ("station", "building", "grocery", "pharmacy", "cafe")           # the order of looking
SHOPS = {"station": ["circle k", "neste", "virsi", "viada", "gotika", "latvijas nafta", "astarte", "kool", "degvielas uzpildes",
                     "fuel station", "petrol station", "tankstelle", "tankla", "degaline"],
         "grocery": ["maxima", "rimi", "lidl", "top!", "minitop", "lpb", "mego", "elvi", "citro", "aibe", "vesko", "narvesen", "stockmann", "partikas veikals",
                     "supermarket", "grocery", "toidupood"],
         "building": ["depo", "k senukai", "ksenukai", "senukai", "kursi", "cenuklubs", "buvniecibas abc", "buvmaterial", "celtniec",
                      "onninen", "wurth", "stokker", "ramirent", "optimera", "krasu", "santehnik", "instrument", "bauhaus", "ehituse abc"],
         "cafe": ["lido", "hesburger", "mcdonald", "kafejnica", "restoran", "picerija", "bistro", "kohvik", "kavine"],
         "pharmacy": ["benu", "apotheka", "meness aptieka", "aptieka", "euroaptieka", "pharmacy", "apteek", "vaistine", "apotheke"]}
EXTRA_SHOPS = {}                       # set by scripts/receipts.py from channels.receipts.shops: {kind: [words]}
NOT_FOR = {"workwear": ("grocery", "cafe", "pharmacy"), "tools": ("grocery", "cafe", "pharmacy"), "materials": ("grocery", "cafe", "pharmacy")}


def _nrm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", str(s or "").translate(CYR)) if not unicodedata.combining(c))


RX_RATE = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?) ?%")
ROW = 0.010                            # pieces of text closer than this (a part of the height of the photo) stand in one row


def _rows(ys):
    """In how many different rows of the receipt an amount stands: «price 2.19 · sum 2.19» in one row is one mention."""
    n, last = 0, None
    for y in sorted(ys):
        if last is None or y - last > ROW:
            n, last = n + 1, y
    return n


def maybe_items(amount, t, ev, L):
    """The «total» t is held only by a repeat or a currency sign, and the typed amount is that number taken two or more
    times, no more often than it stands on the photo: likely the price of equal goods, and the real total was not read."""
    if not t or set(ev) & {"vat", "cash"}:
        return False
    n = sum(1 for cf, y, x in L if cf >= 0.3 for m in RX_AMT.finditer(_nrm(x)) if abs(float(m.group(1) + "." + m.group(2)) - t) < 0.005)
    return any(abs(float(amount) - k * t) <= 0.011 for k in range(2, n + 1))


def total2(L):
    """(the total, [what confirms it]) — from the whole text of the receipt, with no hope for even lines. What confirms:
    repeat (the amount stands in two rows) · eur (it is followed by EUR / €) · vat (net + tax of a known rate give it) ·
    cash (received − change). A total with fewer than two confirmations is a guess — the caller treats it so."""
    T = [(y, _nrm(t)) for cf, y, t in L if cf >= 0.3]
    txt, at, eur, minus = " | ".join(t for _y, t in T), {}, set(), set()
    for y, t in T:
        for m in RX_AMT.finditer(t):
            v, pre, post = float(m.group(1) + "." + m.group(2)), t[:m.start()], t[m.end():]
            if pre.rstrip().endswith("-"):
                minus.add(v)                           # a discount or the change given back
                continue
            if re.match(r" ?(EUR|€)? ?/", post) or re.search(r"[xX*] ?$", pre) or re.match(r" ?%", post):
                continue                               # a price per unit, a multiplier, a rate
            at.setdefault(v, []).append(y)
            if re.match(r" ?(EUR\b|€)", post):
                eur.add(v)
    cnt = {v: _rows(ys) for v, ys in at.items()}
    vals = sorted(v for v in cnt if v > 0)[-60:]
    printed = {round(float(m.group(1).replace(",", ".")) / 100, 4) for m in RX_RATE.finditer(txt)} & set(VAT_RATES)
    rates = printed | {max(VAT_RATES)} if printed else set(VAT_RATES)      # a deposit of 0.10 is not a tax of 5 % on 2.09

    def eq(a, b):
        return abs(a - b) <= 0.011
    grp = set()
    for a in vals:
        for b in vals:
            if b >= a:
                continue
            for k in rates:
                if eq(b, round(a * k, 2)):
                    grp.add(round(a + b, 2))
                if eq(b, round(a * k / (1 + k), 2)):
                    grp.add(a)
    G, vat = sorted(grp)[-12:], set()
    for n in (1, 2, 3):
        for c in itertools.combinations(G, n):
            x = round(sum(c), 2)
            vat.add(x)
            for e in vals:
                if e <= 1.0 and e not in c:
                    vat.add(round(x + e, 2))           # a deposit for a bottle carries no tax
    cash = set()
    if re.search(r"skaidr|sk\.? ?nauda|\bcash\b", txt, re.I):
        got = max(vals, default=0)                     # «received» is the largest amount; the change is not the total itself
        for b in set(vals) | minus:
            if b < got and not eq(got - b, b):
                cash.add(round(got - b, 2))
    best = None
    for v in vals:
        ev = []
        if cnt[v] >= 2:
            ev.append("repeat")
        if v in eur:
            ev.append("eur")
        if any(eq(v, x) for x in vat):
            ev.append("vat")
        if any(eq(v, x) for x in cash):
            ev.append("cash")
        key = (len(ev), "vat" in ev, v)
        if ev and (best is None or key > best[0]):
            best = (key, v, ev)
    return (best[1], best[2]) if best else (None, [])


def shops(extra=None):
    ex = EXTRA_SHOPS if extra is None else extra
    return {k: SHOPS[k] + [_nrm(x).lower()[:40] for x in (ex.get(k) or []) if isinstance(x, str) and len(x.strip()) >= 3] for k in KINDS}


def shop_kind(L, extra=None):
    """(the kind of the shop, the word it was known by) — first by the head of the receipt, then by the whole text;
    ("", "") — the shop is not known. Kinds: station | building | grocery | pharmacy | cafe."""
    M = shops(extra)
    T = [_nrm(t).lower() for cf, y, t in L if cf >= 0.3]
    for part in (" | ".join(T[:12]), " | ".join(T)):
        part = re.sub(r"[-_]", " ", part)
        for k in KINDS:
            for w in M[k]:
                if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", part):
                    return k, w
    return "", ""


def fuel_sum(L):
    """What the fuel cost = litres × price per litre, when that very number stands on the receipt; else None."""
    T = [_nrm(t) for cf, y, t in L if cf >= 0.3]
    txt = " | ".join(T)
    P = [float(m.group(1).replace(",", ".")) for m in re.finditer(r"(?<![\d.,])(\d[.,]\d{3}) ?(?:EUR|€) ?/ ?[lL1]\b", txt)]
    Lt = [float(m.group(1).replace(",", ".")) for m in re.finditer(r"(?<![\d.,])(\d{1,3}[.,]\d{2}) ?[lL1](?![\w.,])(?! ?(?:EUR|€))", txt)]
    A = {float(m.group(1) + "." + m.group(2)) for t in T for m in RX_AMT.finditer(t)}
    for p in P:
        for lt in Lt:
            f = round(p * lt, 2)
            if 1 <= lt <= 400 and any(abs(f - a) <= 0.011 for a in A):
                return f
    return None


def fuel_litres(L):
    """Fuel without its name — the word was not read. Litres × price per litre = an amount of the receipt, both numbers with
    three decimals (10.851 × 1.844 = 20.01), as pumps print them → that amount, else None. Goods sold by weight look alike:
    a receipt with «kg», one of a grocery, building shop or pharmacy, or one where that amount is the smaller part, is no fuel."""
    T = [_nrm(t) for cf, y, t in L if cf >= 0.3]
    txt = " | ".join(T)
    if re.search(r"(?<![^\W\d_])kg(?![^\W\d_])", txt, re.I) or shop_kind(L)[0] in ("grocery", "building", "pharmacy"):
        return None
    N = [float(a + "." + b) for a, b in re.findall(r"(?<![\d.,])(\d{1,3})[.,](\d{3})(?![\d.,])", txt)]
    A = {float(m.group(1) + "." + m.group(2)) for t in T for m in RX_AMT.finditer(t)}
    total = total2(L)[0] or 0
    hit = [a for i, p in enumerate(N) for j, lt in enumerate(N) for a in A
           if i != j and 0.4 <= p <= 3.5 and 1 <= lt <= 400 and abs(p * lt - a) <= 0.0151 and a * 2 >= total]
    return max(hit) if hit else None


def _pump(L):
    """At a filling station the line of the pump is enough, when the name of the fuel was not read."""
    return shop_kind(L)[0] == "station" and bool(RX_PUMP.search(" | ".join(_nrm(t) for cf, y, t in L if cf >= 0.3)))


def sure_total(r):
    """The total two things confirm, or None."""
    return r.get("tot2") if r and len(r.get("ev") or []) >= 2 else None


def _tmp(data, mime, folder):
    d = os.path.join(folder or os.path.join(tempfile.gettempdir(), "floktron-receipt-photo"), "tmp")
    os.makedirs(d, mode=0o700, exist_ok=True)
    p = os.path.join(d, f"q_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}" + (".jpg" if mime == "image/jpeg" else ".png"))
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return p


def read_now(data, mime, folder=None, wait=12):
    """The lines of a picture that is not kept yet — read at once, waiting no longer than `wait` seconds. None — no reader,
    not a picture, or it took too long. The temporary file is removed by the reading itself."""
    if mime not in ("image/jpeg", "image/png") or not reader():
        return None
    box = {}

    def job():
        p = ""
        try:
            p = _tmp(data, mime, folder)
            box["L"] = lines(p, folder)
        except Exception:  # noqa: BLE001 — a hint, never a stop
            pass
        finally:
            try:
                if p:
                    os.remove(p)
            except OSError:
                pass
    th = threading.Thread(target=job, daemon=True)
    th.start()
    th.join(wait)
    return box.get("L")


def over(data, mime, amount, folder=None, wait=12, said=None):
    """At the moment of handing in: the confirmed total of the receipt when the typed amount is ABOVE it; else None
    (all is well, or the photo could not be read with confidence — then nothing is said).
    said — a dict that gets the day read from the same picture, so that it is read once."""
    try:
        L = read_now(data, mime, folder, wait)
        if said is not None and L:
            said["day"] = day_of(L)
        t, ev = total2(L) if L else (None, [])
        return t if t and len(ev) >= 2 and float(amount) > t + 0.004 and not maybe_items(amount, t, ev, L) else None
    except Exception:  # noqa: BLE001
        return None


def _which(name):
    for d in (os.environ.get("PATH") or "").split(os.pathsep):
        for ext in ("", ".exe"):
            p = os.path.join(d, name + ext)
            if d and os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return ""


def reader():
    """Which reader this computer has: "mac" | "win" | "tesseract" | ""."""
    if sys.platform == "darwin":
        return "mac" if os.path.isfile("/usr/bin/osascript") else ""
    if sys.platform.startswith("win"):
        return "win" if _which("powershell") else ""
    return "tesseract" if _which("tesseract") else ""


def _script(folder, name, text):
    os.makedirs(folder, mode=0o700, exist_ok=True)
    p = os.path.join(folder, name)
    try:
        if open(p, encoding="utf-8").read() == text:
            return p
    except OSError:
        pass
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def _parse_lines(out):
    L = []
    for ln in out.splitlines():
        a = ln.split("\t", 2)
        if len(a) == 3:
            try:
                L.append((float(a[0].replace(",", ".")), float(a[1].replace(",", ".")), a[2].strip()))
            except ValueError:
                pass
    return sorted(L, key=lambda x: -x[1])


def lines(path, folder=None):
    """[(confidence 0..1, height on the photo 0..1 — the top is 1, text)] from top to bottom; None — could not be read."""
    kind = reader()
    if not kind or not os.path.isfile(str(path)):
        return None
    folder = folder or os.path.join(tempfile.gettempdir(), "floktron-receipt-photo")
    try:
        if kind == "mac":
            cmd = ["/usr/bin/osascript", "-l", "JavaScript", _script(folder, "read.js", JXA), str(path)]
        elif kind == "win":
            cmd = [_which("powershell"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", _script(folder, "read.ps1", PS1), os.path.abspath(str(path))]
        else:
            cmd = [_which("tesseract"), str(path), "stdout", "--psm", "6"]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)  # nosec B603 — a fixed command, the path is our own file
    except Exception:
        return None
    if p.returncode != 0:
        return None
    if kind == "tesseract":
        rows = [x.strip() for x in p.stdout.splitlines() if x.strip()]
        return [(0.9, 1.0 - i / max(1, len(rows)), x) for i, x in enumerate(rows)]
    return _parse_lines(p.stdout)


def _vals(t):
    out = []
    for m in RX_SUM.finditer(t):
        if RX_TAX_RATE.search(t[:m.start()]):
            continue                                   # «A=21,00%» — a tax rate, not an amount
        v = round(int(m.group(1)) + int(m.group(2)) / 100, 2)
        if 0 < v < 100000:
            out.append(v)
    return out


def country(L):
    """The country of the seller by its tax number or post code: "LV", "LT", … or "" (not seen)."""
    T = " ".join(t for cf, y, t in L).upper()
    if re.search(r"(?<![A-Z])L[VU]\s?-\s?\d{4}(?!\d)", T) or re.search(r"(?<![A-Z])L[VU]\s?\d{11}(?!\d)", T):
        return "LV"                                    # «LU» with 11 digits is a badly read «LV»
    m = RX_TAXNO.search(T)
    if m:
        return next(x for x in m.groups() if x)
    m = re.search(r"(?<![A-Z])(LT|EE)\s?-\s?\d{5}(?!\d)", T)
    return m.group(1) if m else ""


def day_of(L):
    """The day of the receipt, YYYY-MM-DD: the latest date on the photo that is not in the future («valid until …» does not count); "" — not read."""
    last, D = datetime.date.today() + datetime.timedelta(days=1), []
    for cf, y, t in L or []:
        for m in RX_DATE.finditer(t):
            g = m.groups()
            try:
                d = datetime.date(int(g[2]), int(g[1]), int(g[0])) if g[0] else datetime.date(int(g[3]), int(g[4]), int(g[5]))
            except ValueError:
                continue
            if d <= last:
                D.append(d)
    return max(D).isoformat() if D else ""


def parse(L):
    """What the lines of a photo say: the amounts (large first), the total, the date and time, the number, fuel, the country."""
    cnt = {}
    for cf, y, t in L:
        if cf >= 0.5:
            for v in _vals(t):
                cnt[v] = cnt.get(v, 0) + 1
    date = ""
    for cf, y, t in L:
        m = RX_DATE.search(t)
        if m:
            date = f"{m.group(1)}.{m.group(2)}.{m.group(3)}" if m.group(1) else f"{m.group(6)}.{m.group(5)}.{m.group(4)}"
            break
    tot = []
    for i, (cf, y, t) in enumerate(L):
        if not RX_TOTAL.search(t) or RX_NOT_TOTAL.search(t):
            continue
        v = _vals(t)
        if not v:                                      # the amount stands as its own line at the same height
            near = sorted((abs(y2 - y), j) for j, (c2, y2, t2) in enumerate(L) if j != i and abs(y2 - y) <= 0.02 and _vals(t2))
            for _d, j in near[:2]:
                v += _vals(L[j][2])
        for x in v:
            if x not in tot:
                tot.append(x)
    shop = next((t for cf, y, t in L[:6] if cf >= 0.9 and len(re.findall(r"[^\W\d_]", t)) >= 4), "")
    return {"sums": sorted(cnt, reverse=True)[:40], "tot": tot[:6], "date": date, "day": day_of(L),
            "time": next((m.group(0) for cf, y, t in L for m in [RX_TIME.search(t)] if m), ""),
            "nr": next((m.group(1) for cf, y, t in L for m in [RX_NR.search(t)] if m), ""),
            "fuel": any(RX_FUEL.search(t) for cf, y, t in L) or bool(fuel_litres(L)) or _pump(L), "shop": shop[:40], "country": country(L), "towns": towns(L),
            "n": len(L), "v": VERSION, **_more(L)}


def _more(L):
    """1.0.7: the confirmed total, the kind of the shop, the cost of the fuel — never a reason for the reading to fail."""
    try:
        t, ev = total2(L)
        k, w = shop_kind(L)
        return {"tot2": t, "ev": ev, "kind": k, "word": w, "fuel_sum": fuel_sum(L) or fuel_litres(L)}
    except Exception:  # noqa: BLE001
        return {}


def check(path, amount, folder=None):
    """{"st": ok | part | no | unread, …}: ok — the typed amount is the total (or, with no total seen, is on the photo)."""
    if str(path).lower().endswith(".pdf"):
        return {"st": "unread", "v": VERSION}
    L = lines(path, folder)
    if L is None:
        return None                                    # no reader here — say nothing
    r = parse(L)
    if not r["sums"]:
        return dict(r, st="unread")
    v = round(float(amount or 0), 2)
    t2 = sure_total(r)                                 # 1.0.7: the total of a crumpled receipt, confirmed by two things
    if t2 and abs(v - t2) <= 0.004:
        return dict(r, st="ok", tot=[t2])
    if t2 and maybe_items(v, t2, r["ev"], L):
        return dict(r, st="unread", tot=[], tot2=None, ev=[])              # the total was not read: nothing to say to the person
    if t2:
        r = dict(r, tot=[t2])                          # a confirmed total — not everything that stands next to the word «total»
    if r["tot"]:
        return dict(r, st="ok" if v in r["tot"] else ("part" if v in r["sums"] else "no"))
    return dict(r, st="ok" if v in r["sums"] else "no")


def same(a, b):
    """Two readings — one paper receipt? The same number and day; or, when the number was misread, the same day, time and total."""
    if not a or not b or not a.get("date") or a.get("date") != b.get("date"):
        return False
    if a.get("nr") and a.get("nr") == b.get("nr"):
        return True
    if not a.get("time") or a.get("time") != b.get("time"):
        return False
    return bool(set(a.get("tot") or a.get("sums") or []) & set(b.get("tot") or b.get("sums") or []))


def flags(r, cat, day, others=(), home="", place="", amount=None):
    """What else does not fit, as keys: fuel | old:<date> | later:<date> | same:<id> | abroad:<country> |
    town:<towns on the receipt>|<towns of the place> (1.0.7 — only when both are named and none is the same) |
    over:<total> (the amount is above the confirmed total) | kind:<kind>|<word> (workwear, tools or materials from a
    grocery, a café or a pharmacy) | mixed:<fuel>|<the rest>|<1 — more is handed in than the fuel costs>."""
    out = []
    if not r or r.get("st") == "unread":
        return out
    if cat == "fuel" and not r.get("fuel"):
        out.append("fuel")
    try:
        d1 = datetime.date(int(r["date"][6:10]), int(r["date"][3:5]), int(r["date"][:2]))
        d2 = datetime.date.fromisoformat(str(day)[:10])
        if (d2 - d1).days > MAX_AGE_DAYS:
            out.append("old:" + r["date"])
        elif (d1 - d2).days > 1:
            out.append("later:" + r["date"])
    except (ValueError, TypeError, KeyError):
        pass
    dup = sorted(i for i, x in others if same(r, x))
    if dup:
        out.append(f"same:{dup[0]}")
    if home and r.get("country") and r["country"] != home.upper():
        out.append("abroad:" + r["country"])
    t2 = sure_total(r)
    try:
        a = float(amount) if amount is not None else None
    except (TypeError, ValueError):
        a = None
    if t2 and a and a > t2 + 0.004:
        out.append(f"over:{t2:.2f}")
    if r.get("kind") in NOT_FOR.get(cat, ()):
        out.append(f'kind:{r["kind"]}|{r.get("word") or ""}')
    fs = r.get("fuel_sum")
    if cat == "fuel" and fs and t2 and t2 - fs > 0.5:
        out.append(f"mixed:{fs:.2f}|{t2 - fs:.2f}|{1 if a and a > fs + 0.004 else 0}")
    here = r.get("towns") or []
    there = place_towns(place) if here and place else []
    if here and there and not set(here) & set(there):
        out.append("town:" + ", ".join(here) + "|" + ", ".join(there))
    return out


def start(key, job):
    """Run job() once in the background for this key (one receipt is not read twice at the same time)."""
    with _L:
        if key in _RUN:
            return False
        _RUN.add(key)

    def run():
        try:
            with _ONE:
                job()
        except Exception:
            pass
        finally:
            with _L:
                _RUN.discard(key)
    threading.Thread(target=run, daemon=True).start()
    return True


def main(argv=None):
    a = (argv if argv is not None else sys.argv)[1:]
    if not a:
        print("usage: python3 scripts/receipt_photo.py <photo> [amount]   — reader here: " + (reader() or "none"))
        return 0
    r = check(a[0], float(a[1].replace(",", ".")) if len(a) > 1 else 0)
    print(json.dumps(r, ensure_ascii=False, indent=1) if r else "no reader on this computer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
