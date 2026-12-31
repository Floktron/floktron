# -*- coding: utf-8 -*-
"""FLOKTRON · reply_text.py — what a plain reply to the morning letter says.

The letter itself says «+», «not today», «1 +», so a reply that carries the letter must not be read as a whole.
own_words() returns the words of the person; read_reply() gives them a meaning, and only by plain words:
    OK  the whole answer is made of words of consent («+», «accepted», «ok»)
    NO  a plain refusal          Q  a question
    R   lines «1 +», «2 - busy»: every line that is plain on its own; the others are marked "?"
    N   everything else: not clear, nothing is guessed, a person looks at it
"""
import difflib
import re
import unicodedata
from html.parser import HTMLParser

LIMIT = 20000                                   # characters of a reply that are looked at
HEADER = 1000                                   # a longer line is never «On … wrote:» or «From: …»: it is not searched for one
_TOKEN = re.compile(r"\w+|[+?✅❌⛔👍👎]|(?<=\d)\s*[-−–](?!\d)")
_WROTE = r"(wrote|schrieb|написал[аи]?(\(а\))?|пишет|écrit|a écrit|rakstīja)"
_ADDR_END = re.compile(r"[<\[(]?(mailto:)?[^<>@\s]+@[^<>\s]+[>\])]*\s*" + _WROTE + r"?\s*:\s*$", re.I)
_WROTE_END = re.compile(r"^\W*(?=.*\d).*\b" + _WROTE + r"[^:]{0,60}:\s*$|(rakstīja|написал\(а\)):?\s*$", re.I)
_WROTE_BARE = re.compile(r"\b" + _WROTE + r"[^:]{0,60}:\s*$", re.I)        # counts only right above a quote
_SEPARATOR = re.compile(r"^\W*(original message|исходное сообщение|пересланное сообщение|пересылаемое сообщение|"
                        r"sākotnējā ziņa|sākotnējais ziņojums|oriģinālā ziņa|oriģinālais ziņojums)\W*$|^\s*_{8,}\s*$", re.I)
_FIELD = re.compile(r"^\W*(from|sent|to|cc|date|subject|от|от кого|отправлено|кому|копия|дата|тема|"
                    r"no|nosūtīts|sūtīts|kam|kopija|datums|temats|tēma)\s*:\s*\S", re.I)
_DATED = re.compile(r"\b\d{1,2}[:.]\d\d\b")
_SIGN_OFF = re.compile(r"(?im)^[^\S\n]*(best regards|kind regards|regards,|ar cieņu|с уважением|sent from |отправлено (с|из) |"
                       r"nosūtīts no |sūtīts no |get outlook for |--\s*$)")
_BLOCKS = {"br", "p", "div", "tr", "li", "ul", "ol", "table", "blockquote", "h1", "h2", "h3", "h4", "hr", "body"}
_VOID = {"br", "hr", "img", "input", "meta", "link", "col", "wbr", "area", "base", "embed", "source", "track"}
_HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|mso-hide\s*:\s*all|opacity\s*:\s*0*(?:\.0+)?\s*(?:;|$)|"
                     r"font-size\s*:\s*0[a-z%]*\s*(?:;|$)|(?:max-)?(?:height|width)\s*:\s*0[a-z%]*\s*(?:;|$)", re.I)


class _Page(HTMLParser):
    """What is seen on the page: its text, quotes with «>» in front of every line, and the rows of the person's tables."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.rows, self.row, self.cell = [], [], None, None
        self.off, self.quote = [], []            # [tag, how deep] of a hidden part and of a quote

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag not in _VOID:
            for x in (self.off, self.quote):
                if x and x[0] == tag:
                    x[1] += 1
            if not self.off and (tag in ("style", "script", "head", "title") or "hidden" in a or _HIDDEN.search(a.get("style", ""))):
                self.off = [tag, 1]
        if self.off:
            return
        if not self.quote and (tag == "blockquote" or "gmail_quote" in a.get("class", "") and tag not in _VOID):
            self.quote = [tag, 1]
        if tag in _BLOCKS:
            self.out.append("\n> " if self.quote else "\n")
        if self.quote:
            return
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag):
        if self.off:
            if tag == self.off[0]:
                self.off[1] -= 1
                self.off = self.off if self.off[1] else []
            return
        if self.quote and tag == self.quote[0]:
            self.quote[1] -= 1
            self.quote = self.quote if self.quote[1] else []
        if tag in _BLOCKS:
            self.out.append("\n> " if self.quote else "\n")
        elif tag in ("td", "th"):
            self.out.append(" ")
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append([c for c in self.row if c])
            self.row = self.cell = None

    def handle_data(self, data):
        if self.off:
            return
        if self.cell is not None and not self.quote:
            self.cell.append(data)
        self.out.append(re.sub(r"\s+", " ", data) or " ")


def _page(h):
    p = _Page()
    p.feed((h or "")[:LIMIT * 10])
    p.close()
    return p


def html_text(h):
    """HTML → the text that is seen; every block starts on its own line, quoted lines start with «>»."""
    return "".join(_page(h).out)


def _tokens(t):
    """[(word, start, end)]: letters, digits and the signs an answer is made of; everything else is only a gap."""
    out = []
    for m in _TOKEN.finditer(t):
        w = m.group().strip().lower()
        out.append(("-" if w in "−–" else w, m.start(), m.end()))
    return out


def _said(t):
    """True when there is an answer in this text: a word or a sign that is not just the signature."""
    m = _SIGN_OFF.search(t)
    t = t[:m.start()] if m else t
    return bool(_TOKEN.search(t) or re.search(r"(?m)^\s*[-−–]\s*$", t))


def _split(lines):
    """Lines → (above, below, was there a header, were there «>» lines). Header and «>» lines are dropped."""
    drop, quoted, first = set(), False, None
    whole, lines = lines, [ln if len(ln) <= HEADER else "x" for ln in lines]
    for i, ln in enumerate(lines):
        if re.match(r"\s*>", ln):
            quoted = True
            drop.add(i)
        elif _ADDR_END.search(ln) or _WROTE_END.search(ln) or _SEPARATOR.search(ln) or _WROTE_BARE.search(ln) \
                and next((x for x in lines[i + 1:i + 3] if x.strip()), "").lstrip().startswith(">"):
            drop.add(i)
            j = i - 1                            # «On Mon, 21 Dec 2026 at 07:40, Name» / «<a@b> wrote:» in two lines
            if j >= 0 and j not in drop and _DATED.search(lines[j]) and re.search(r"\b\d{4}\b", lines[j]) \
                    and not _SEPARATOR.search(ln):
                drop.add(j)
    run = []
    for i, ln in enumerate(lines + ["."]):       # «From: … / Sent: … / Subject: …» — two or more in a row
        if i < len(lines) and _FIELD.match(ln):
            run.append(i)
        elif ln.strip() or i == len(lines):
            if len(run) > 1:
                drop.update(run)
            run = []
    if drop:
        first = min(drop)
    above = "\n".join(whole[:first]) if drop else "\n".join(whole)
    below = "\n".join("" if i in drop else ln for i, ln in enumerate(whole) if i > first) if drop else ""
    return above, below, bool(drop - {i for i in drop if re.match(r"\s*>", lines[i])}), quoted


def _has(tokens, phrase):
    w = [x[0] for x in phrase]
    a = [x[0] for x in tokens]
    return len(w) > 1 and any(a[i:i + len(w)] == w for i in range(len(a) - len(w) + 1))


def _without_letter(t, letters):
    """((what is left when the letter is taken out, does it stand inside the letter), True) · (None, True) the letter is there but altered ·
    (None, False) the letter is not there."""
    r = _tokens(t)
    rw = [x[0] for x in r]
    best, score = None, 0.0
    for text in letters:
        lw = [x[0] for x in _tokens(text)]
        if len(lw) < 8:
            continue
        bl = [b for b in difflib.SequenceMatcher(None, lw, rw, autojunk=False).get_matching_blocks() if b.size > 2]
        s = sum(b.size for b in bl) / len(lw)
        if s > score:
            best, score = (lw, bl), s
    if not best or score < 0.5:
        return None, False
    lw, bl = best
    parts, la, ra, inside = [], 0, 0, False
    for a, b, n in [(x.a, x.b, x.size) for x in bl] + [(len(lw), len(rw), 0)]:
        if b > ra and rw[ra:b] != lw[la:a]:
            if a > la:
                return None, True                # the letter's words are gone here and others stand in their place
            i, j = ra, b
            while i and rw[i - 1] == rw[j - 1] and "\n" in t[r[j - 1][1]:r[j][1] if j < len(r) else len(t)] \
                    and "\n" not in t[r[i - 1][2]:r[i][1]]:
                i, j = i - 1, j - 1              # «не получится» before a line that starts with «не»: keep whole lines
            inside = inside or bool(ra and b < len(rw))
            at = t.find("\n", r[i - 1][2], r[i][1]) if i else 0            # whole lines: a «-» before the first word stays
            end = r[j - 1][2]
            nl = t.find("\n", end, r[j][1] if j < len(r) else len(t))         # and a «-» after the last one: «+-» is not «+»
            if nl >= 0 or j == len(r):
                end = nl if nl >= 0 else len(t)
            parts.append(t[at if at >= 0 else r[i][1]:end])
        elif b == ra and (not ra or b == len(rw)):
            edge = t[:r[0][1]] if not ra else t[r[-1][2]:]          # a lone «-» above or below the letter
            if re.search(r"(?m)^\s*[-−–]\s*$", edge):
                parts.append("-")
        la, ra = a + n, b + n
    return ("\n".join(parts), inside), True


def own_words(text, letters=(), phrases=()):
    """(the person's own words, were they written inside the letter), or (None, False) when they cannot be told from
    the letter or there are none."""
    t = unicodedata.normalize("NFC", text or "").replace("\xa0", " ").replace("\r\n", "\n")
    lines = [ln if not ln.lstrip().startswith(">") else ">" for ln in t.split("\n")]
    if sum(map(len, lines)) > LIMIT:
        return None, False
    letters = [unicodedata.normalize("NFC", x) for x in letters if x]
    phrases = [_tokens(unicodedata.normalize("NFC", x)) for x in phrases]
    known = [_tokens(x) for x in letters]

    def clear(x):
        """No piece of the letter is left: neither its fixed words nor a whole line of it."""
        tk = _tokens(x)
        long = [ln for ln in map(_tokens, x.split("\n")) if len(ln) > 5]
        return not any(_has(tk, p) for p in phrases) and not any(_has(k, ln) for ln in long for k in known)

    above, below, header, quoted = _split(lines)
    marks = [i for i, ln in enumerate(lines) if ln == ">"]
    inside = bool(marks) and any(_said(ln) for ln in lines[marks[0]:marks[-1]] if ln != ">")
    out = []
    for part, under in ((above, False), (below, True)):
        if not _said(part) or under and header and out and not quoted:
            continue                             # the answer stands above a header: what is under it was written earlier
        rest, there = _without_letter(part, letters)
        if there and rest is not None and clear(rest[0]):
            out.append(rest[0])
            inside = inside or rest[1]
        elif not there and clear(part) and (not under or quoted):
            out.append(part)
        else:
            return None, False
    got = "\n".join(x.strip("\n") for x in out).strip()
    return (got, inside) if _said(got) else (None, False)


# ---- the meaning
_REFUSE = re.compile(
    r"⛔|❌|👎|\bне\s+(?:получ|смо[гж]|мог|успе|выйдет|вышло|вый[тд]|сдела|приним|приму|буду|приду|приед|дозвон|выполн|готов\b|возьм|бер[уё]|в состоянии)|"
    r"(?<!не )\b(?:отказыва|откажусь|отказ\b)|"
    r"\b(?:nesanāk|nevar|nevarē|nepaspē|nepieņem|neizd|nebūšu|nedarīšu|neņem|neizdarī|atsakos|atsaku)|"
    r"\bnot (?:today|accept|able|done|possible|going to)|\bcan(?:not|'t|’t| not)\b|\bwon['’]?t\b|\bunable\b|\brefuse|\bdecline|\b(?:did|could)(?: not|n['’]t)\b", re.I)
_NEGATIVE = re.compile(                          # beside a «+» these make the line not clear
    r"\b(?:не|нет|ни|нельзя|без ответа|отказ\w*|отмен\w*|перен[её]с\w*|перенос\w*|завтра|послезавтра|позже|потом|пока|ещ[её]|будет|будут|буду|"
    r"сделаю|сделаем|частично|почти|половин\w*|надо|нужно|жд[уёе]\w*|ожида\w*|не?удач\w*|"
    r"ne(?!dēļ|tāl|lie|daudz)\w*|nav|nē|rīt|parīt|vēlāk|būs|būšu|atteic\w*|atteik\w*|atcel\w*|pārcel\w*|daļēji|gandrīz|vajag|jāgaida|gaid\w*|"
    r"no|not|never|none|nobody|cancel\w*|refus\w*|declin\w*|tomorrow|later|will|partly|partially|almost|postpon\w*|wait\w*|need\w*|fail\w*|without)\b|"
    r"n['’]t\b|⛔|👎", re.I)
_DONE = re.compile(r"\b(?:сдела[лн]\w*|готов\w*|выполн\w*|договорил\w*|принят\w*|izdar\w*|gatav\w*|norunā\w*|pabeig\w*|done|agreed|finished|completed|ok|ок)\b", re.I)
_ASK = re.compile(r"^\W*(?:вопрос(?!ов нет)|jautājum(?!u nav)|question)", re.I)
_NO = re.compile(r"\W*(нет|неа|nē|ne|no|nope)\b\s*(.*)", re.I | re.S)
_NO_BUT = re.compile(r"(вопрос|проблем|возраж|замечан|jautāj|problēm|iebild|question|problem|objection|worr)", re.I)
_YES_SAID = re.compile(r"(?<!не )\b(?:приним|приня|беру|сдела[юе]|соглас)|\b(?:pieņem|izdarīšu|piekrīt|accept|will do|agree)|✅|👍|(?<!\S)\+(?!\S)", re.I)
_PHRASES = [(re.compile(a, re.I), b) for a, b in (
    (r"\b(?:нет вопросов|вопросов нет|jautājumu nav|nav jautājumu|no questions)\b", " "),
    (r"\b(?:нет проблем|без проблем|будет сделано|все будет сделано|всё будет сделано|nav problēmu|būs izdarīts|no problem|will do)\b", " + "))]
_CONSENT = set("+ ✅ 👍 ок ok окей okay да принимаю принимаем принято принял приняла приняли беру берем берём взял взяла сделаю сделаем "
               "согласен согласна хорошо jā labi pieņemu pieņemam pieņemts pieņemti pieņemta izdarīšu darīšu piekrītu yes accept accepted agreed agree".split())
_POLITE = set("спасибо пожалуйста добрый доброе день утро вечер здравствуйте привет понял поняла понятно все всё задачи задача задания задание в на к "
              "работу сегодня и paldies lūdzu labdien labrīt labvakar sveiki sapratu saprotu visu visus uzdevumus uzdevumi šodien un "
              "thanks thank you hi hello good morning evening understood i all the tasks today and for".split())
_ITEM = re.compile(r"\s*([A-Za-z]{0,3}\d{1,4}(?:-\d+)?)([.)]?)(\s*)([+\-−–*✅❌])(.*)$")
_CELL = re.compile(r"([+\-−–*✅❌])\s*(.*)$", re.S)
_SIGN = {"+": "+", "✅": "+", "*": "+", "-": "-", "−": "-", "–": "-", "❌": "-"}


def _item(sign, comment, glued=False, table=False):
    """The sign of one report line, or "?" when the line does not say it plainly."""
    c = comment.strip().lstrip("—–:-").strip() if sign in "✅❌" else comment.strip()
    if c[:1].isdigit() or "?" in c or re.search(r"[✅❌]|(?:^|\s)[+−](?:\s|$)", c) or re.match(r"[+\-−–*]", c):
        return "?"                               # «1 +371 …», «1 - 5, Main street», «1 ✅❌»
    if _SIGN[sign] == "+":
        if glued and c and sign == "+":          # «1+ clients» is an amount
            return "?"
        return "+" if (table and sign == "*") or not _NEGATIVE.search(c) else "?"
    return "?" if _DONE.search(c) and not _NEGATIVE.search(c) else "-"        # «1 - done»: a dash, not a minus


def _settle(items):
    """The same number twice with different signs → not clear."""
    seen = {}
    for n, s, _ in items:
        seen.setdefault(n, set()).add(s)
    return [(n, s if len(seen[n]) == 1 else "?", c) for n, s, c in items]


def table_items(h):
    """[(number, sign or "?", comment)] from the person's own table: number, …, sign, comment in different cells."""
    out = []
    for cells in _page(h).rows if h else ():
        if not cells or not re.fullmatch(r"[A-Za-z]{0,3}\d{1,4}(-\d+)?", cells[0]):
            continue
        for i, c in enumerate(cells[1:], 1):
            m = _CELL.match(c)
            if m and not m.group(2)[:1].isdigit():
                com = " ".join(x for x in [m.group(2)] + cells[i + 1:i + 2] if x).strip()
                out.append((cells[0], _item(m.group(1), com, table=True), com))
                break
    return _settle(out)


def _items(words):
    """The report lines of a written answer; None — it is not a report. A line that belongs to nobody has the number ""."""
    out, found, near = [], False, False
    for ln in words.split("\n"):
        if not ln.strip():
            near = False
            continue
        m = _ITEM.match(ln)
        if m:
            found = True
            out.append([m.group(1), _item(m.group(4), m.group(5), glued=not m.group(3) and not m.group(2)), m.group(5).strip()])
        elif re.match(r"\s*\d", ln) or re.search(r"[✅❌]|(?:^|\s)[+](?:\s|$)", ln) and found:
            found = found or bool(re.match(r"\s*\d", ln))
            out.append(["", "?", ln.strip()])
        elif "?" in ln or _NEGATIVE.search(ln) or _REFUSE.search(ln):         # «1 +» and on the next line «could not reach them»
            if out and out[-1][1] == "-":
                out[-1][2] = (out[-1][2] + " " + ln.strip()).strip()
            else:
                out.append(["", "?", ln.strip()])
                if len(out) > 1:
                    out[-2][1] = "?"
        elif out and near:
            out[-1][2] = (out[-1][2] + " " + ln.strip()).strip()
        near = True
    return _settle([tuple(x) for x in out]) if found else None


def _signature(words, names):
    """The answer without «-- …», «Best regards …» and without the person's own name and what stands under it."""
    lines = words.split("\n")
    for i, ln in enumerate(lines):
        if _SIGN_OFF.match(ln):
            return "\n".join(lines[:i])
        w = re.findall(r"\w+", ln.lower())
        if i and w and all(x in names for x in w):
            tail = "\n".join(lines[i:])
            if not (_REFUSE.search(tail) or _NEGATIVE.search(tail) or "?" in tail or any(x[1] in "+-" for x in _items(tail) or ())):
                return "\n".join(lines[:i])
    return words


def _short_no(words):
    """«Нет», «nē», «no» or a «-» at the start of the answer → "NO"; beside words of another sense → "N"; else ""."""
    line = next((x.strip() for x in words.split("\n") if x.strip()), "")
    if re.match(r"[-−–](?![-−–])", line):
        return "N" if _YES_SAID.search(words) else "NO"
    m = _NO.match(line)
    if not m:
        return ""
    word, rest = m.group(1).lower(), m.group(2)
    if _NO_BUT.match(rest) or word == "no" and re.match(r"(rīt|plkst|pl\.|\d)", rest, re.I):       # «no questions», «no rīta»
        return ""
    return "N" if _YES_SAID.search(words) or rest and rest[0].isalnum() else "NO"


def _consent(words, names):
    """True only when every word of the answer is a word of consent, a greeting or the person's name."""
    for rx, to in _PHRASES:
        words = rx.sub(to, words)
    got = re.findall(r"\w+|[+✅👍]", words.lower())
    left = re.sub(r"\w+|[+✅👍🙏🙂😊😀👌🤝💪\s.,!;:()\"'«»•·\ufe0f\u200d\U0001F3FB-\U0001F3FF]|(?<=\w)\s*[-–—]\s*(?=\w)", "", words)
    return not left and any(w in _CONSENT for w in got) and all(w in _CONSENT or w in _POLITE or w in names for w in got)


def meaning(words, inside=False, names=()):
    """The person's words → (code, report lines)."""
    if not words:
        return "N", []
    names = {w for x in names for w in re.findall(r"\w+", str(x or "").lower()) if len(w) > 1 and not w.isdigit()} - {"не", "нет", "ne", "nē", "no", "not"}
    a = _signature(words, names)
    items = _items(a)
    if items is not None:
        return ("R" if any(s in "+-" and n for n, s, _ in items) and items[0][0] else "N"), items
    if inside:                                   # words between the tasks of the letter: which task they are about is not clear
        return "N", []
    if _REFUSE.search(a):
        return ("N" if _YES_SAID.search(a) else "NO"), []
    if "?" in a or _ASK.match(a):
        return "Q", []
    return _short_no(a) or ("OK" if _consent(a, names) else "N"), []


def automatic(msg):
    """A letter written by a mail server or a holiday notice, not by the person."""
    h = {k: str(msg.get(k) or "").strip().lower() for k in ("Auto-Submitted", "Precedence", "X-Autoreply", "X-Autorespond")}
    return h["Auto-Submitted"] not in ("", "no") or h["Precedence"] in ("auto_reply", "auto-reply") or bool(h["X-Autoreply"] or h["X-Autorespond"])


def read_reply(text, html="", letters=(), phrases=(), names=()):
    """(code, report lines, the person's words or None). text — the plain part of the reply, or None when there is only html."""
    words, inside = own_words(html_text(html) if text is None else text, letters, phrases)
    items = table_items(html)
    if items:
        return ("R" if any(s in "+-" for _, s, _ in items) else "N"), items, words
    code, items = meaning(words, inside, names)
    return code, items, words
