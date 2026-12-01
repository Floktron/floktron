# -*- coding: utf-8 -*-
"""FLOKTRON · lookalike.py — look-alike letters, invisible characters and hidden links: one place for every gate.

No AI, no network, standard library only. Nothing here ever GIVES trust: FLOKTRON decides by an exact match with what
a person entered (an address, a registration number, an account). This module only
  - removes characters a person cannot see (zero-width, direction marks — the «right-to-left override» trick);
  - says when a word mixes alphabets («Dеmo» with a Cyrillic «е») or a host is written in the technical form `xn--…`;
  - compares «by eye»: Cyrillic «а» = Latin «a», 0 = O, 1 = l = I, rn = m — to WARN «looks like a known one»;
  - recognises a link hidden from filters: «github com / name», «site [.] com», «site dot com», «hxxp://…»;
  - gives a key for a name in ANY alphabet (two different Cyrillic names never fall into one record).

Honest limit: there is no complete list of such tricks and new ones appear all the time. That is why the rule stays:
the decision is an exact match with what a person entered, and a person's «yes» for everything that leaves the company.
The table of look-alike letters below is our own short list of the letters met in practice (Latin / Cyrillic / Greek),
not a copy of a standard's data file.

    python3 scripts/lookalike.py "text or address" [known ...]     # what the module sees in it
"""
import re
import sys
import unicodedata

# characters a person cannot see: zero-width, joiners, direction marks and overrides, soft hyphen, BOM, tag characters
_INVISIBLE = set(range(0x200B, 0x2010)) | set(range(0x202A, 0x202F)) | set(range(0x2060, 0x2070)) | {
    0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180B, 0x180C, 0x180D, 0x180E, 0x180F, 0x3164, 0xFEFF,
    0xFFA0} | set(range(0xFE00, 0xFE10)) | set(range(0xE0000, 0xE0080)) | set(range(0xE0100, 0xE01F0))
_KEEP = {0x200D, 0xFE0F}          # inside emoji: the joiner and the «colour picture» mark stay (👨‍👩‍👧, ❤️)

# look-alike letters → the Latin letter they imitate (lower case)
_TWINS = {
    # Cyrillic
    "а": "a", "в": "b", "е": "e", "ё": "e", "з": "3", "и": "u", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p",
    "с": "c", "т": "t", "у": "y", "х": "x", "ь": "b", "і": "i", "ї": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "ԛ": "q",
    "ԝ": "w", "һ": "h", "ү": "y", "ӏ": "l", "г": "r", "п": "n", "ш": "w", "д": "d", "л": "n",
    # Greek
    "α": "a", "β": "b", "γ": "y", "ε": "e", "η": "n", "ι": "i", "κ": "k", "μ": "u", "ν": "v", "ο": "o", "ρ": "p",
    "σ": "o", "τ": "t", "υ": "u", "χ": "x", "ω": "w", "ϲ": "c", "ϳ": "j",
    # Latin relatives without a plain decomposition, and others
    "ı": "i", "ł": "l", "ø": "o", "đ": "d", "ß": "b", "ɑ": "a", "ɡ": "g", "ɩ": "i", "ʟ": "l", "ǀ": "l", "ա": "w",
    "ո": "n", "ս": "u", "օ": "o", "հ": "h", "ց": "g",
}
_SAME = str.maketrans({"0": "o", "1": "l", "i": "l", "|": "l", "5": "s", "$": "s"})
_SCRIPTS = ("LATIN", "CYRILLIC", "GREEK", "ARMENIAN", "HEBREW", "ARABIC", "CHEROKEE", "GEORGIAN")
_DOT_WORDS = r"dot|d0t|punkts|punkt|punktas|kropka|точка|тчк|tochka"
# endings that are also everyday words (no, me, it, at, es, de …) count only in the clear forms «[.]», «(dot)»
_TLD_SAFE = (r"com|net|org|info|biz|io|app|dev|xyz|top|site|online|shop|link|click|eu|lv|lt|ee|ru|ua|pl|fi|dk|uk|nl|"
             r"cz|cn|example|test")
_TLD = _TLD_SAFE + r"|me|co|by|de|se|no|fr|es|it|at|ch|us"
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?"
_BR_DOT = r"\s*[\[\(\{]\s*(?:\.|" + _DOT_WORDS + r")\s*[\]\)\}]\s*"          # [.] (.) {.} [dot] (punkts)
_SP_DOT = r"(?:\s+(?:" + _DOT_WORDS + r")\s+|\s+\.\s*|\.\s+)"                    # « dot », «site . com», «site. com»
_PATH = r"(?:\s*/\s*[A-Za-z0-9_\-.]+)+"
_HIDDEN = re.compile(
    r"(?<![A-Za-z0-9@.])(?:(?P<a>(?:" + _LABEL + r"(?:\.|" + _BR_DOT + r"))*" + _LABEL + _BR_DOT + r"(?:" + _LABEL + r"(?:\.|" + _BR_DOT + r"))*(?:" + _TLD + r"))(?![A-Za-z0-9])"
    r"|(?P<d>(?:" + _LABEL + r"(?:\.|" + _SP_DOT + r"))*" + _LABEL + _SP_DOT + r"(?:" + _TLD_SAFE + r"))(?![A-Za-z0-9])"
    r"|(?P<b>" + _LABEL + r"(?:\." + _LABEL + r")*\s+(?:" + _TLD_SAFE + r")" + _PATH + r")"   # «github com / name»
    r"|(?P<c>h(?:xx|\*\*|tt)ps?\s*(?:\[:\]|:)?\s*(?:/\s*/|\\\\|\[/\]\[/\])\s*\S+))", re.I)
_PLAIN_URL = re.compile(r"^https?://\S+$", re.I)


def clean(s):
    """The text without characters a person cannot see (and without control characters except new line and tab)."""
    out = []
    for ch in str(s or ""):
        o = ord(ch)
        if o in _KEEP:
            out.append(ch)
        elif o in _INVISIBLE or (o < 32 and ch not in "\n\t") or o == 127 or 0x80 <= o <= 0x9F:
            continue
        else:
            out.append(ch)
    s = "".join(out)
    # a joiner or a picture mark that does not stand after a symbol is not part of an emoji — it hides something
    return re.sub(r"(?<![^\sA-Za-z0-9])[‍️]|[‍️](?=[A-Za-z0-9])|(?<=[A-Za-z0-9])[‍️]", "", s)


def hidden_chars(s):
    """Were there invisible characters? (a sign of a trick: ordinary letters and files do not have them inside words)"""
    s = str(s or "")
    return clean(s) != "".join(ch for ch in s if ch in "\n\t" or (ord(ch) >= 32 and ord(ch) != 127))


_TRICK = re.compile(r"[\u202a-\u202e\u2066-\u2069]|(?<=[^\W_])[\u200b-\u200f\u2060-\u2064\ufeff]+(?=[^\W_])")


def trick_chars(s):
    """Invisible characters used as a trick: a direction override anywhere, or a zero-width character INSIDE a word.
    Padding of newsletters (invisible characters between words) and soft hyphens are ordinary and are not reported."""
    return bool(_TRICK.search(str(s or "")))


def script_of(ch):
    if not ch.isalpha():
        return ""
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return "OTHER"
    for sc in _SCRIPTS:
        if name.startswith(sc):
            return sc
    return "OTHER"


def scripts_in(word):
    return {script_of(ch) for ch in word} - {""}


def mixed(s):
    """A single word written with letters of two alphabets («Dеmo», «gіthub») → that word, else ''.
    Whole words in different alphabets side by side («SIA Ромашка») are ordinary and are not reported."""
    for w in re.split(r"[^\w]+", clean(s), flags=re.UNICODE):
        if len(scripts_in(w)) > 1:
            return w
    return ""


_SEP = re.compile(r"[\s\u00a0._,;:\-‐-―'\"`´’«»“”()]+")


def _plain(s):
    """The honest form: case, accents, spaces and punctuation do not count; every letter stays what it is."""
    s = unicodedata.normalize("NFKD", clean(s)).casefold()
    return _SEP.sub("", "".join(ch for ch in s if not unicodedata.combining(ch)))


def skeleton(s):
    """«By eye» form, ONLY for the warning «looks like»: never for trust and never as a key in a file."""
    s = "".join(_TWINS.get(ch, ch) for ch in _plain(s))
    return s.replace("rn", "m").replace("vv", "w").replace("cl", "d").translate(_SAME)


def looks_like(value, known):
    """The known value that `value` imitates: the same «by eye», but written with other characters. '' if none.
    The same text in another case, with other spaces, punctuation or accents is NOT a look-alike."""
    v, sk = _plain(value), skeleton(value)
    if len(sk) < 4:
        return ""
    for k in known or ():
        if k and _plain(k) != v and skeleton(k) == sk:
            return str(k)
    return ""


def host_ascii(host):
    """The technical (ASCII) form of a host: what the browser will really open. '' if it cannot be written."""
    host = clean(host).strip().strip(".").lower()
    if host.isascii():
        return host
    try:
        return host.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        return ""


def host_warning(host):
    """Why a host must not be shown as an ordinary one: '' = ordinary ASCII host."""
    h = clean(host).strip().lower()
    if not h:
        return ""
    if not h.isascii():
        return "mixed alphabets" if any(len(scripts_in(lab)) > 1 or
                                        (scripts_in(lab) and re.search(r"[a-z]", lab)) for lab in h.split(".")) \
            else "not Latin letters"
    if any(lab.startswith("xn--") for lab in h.split(".")):
        return "technical form of non-Latin letters (xn--)"
    return ""


def address_warning(addr, known=()):
    """An e-mail address that deserves a second look before a person approves it → a short reason, else ''."""
    a = clean(addr).strip()
    if a != str(addr or "").strip():
        return "invisible characters inside"
    if "@" not in a:
        return ""
    dom = a.rsplit("@", 1)[1]
    w = host_warning(dom) or ("mixed alphabets" if mixed(a) or not a.isascii() else "")
    if w:
        return w
    twin = looks_like(a, known)
    return f"looks like {twin}" if twin else ""


def hidden_links(text):
    """Links written so that a filter does not see them → the list of what they really are («github.com/…»).
    An ordinary link (https://…), an ordinary «name.com» and an ordinary sentence are not reported."""
    out = []
    for m in _HIDDEN.finditer(clean(text)):
        raw = m.group(0)
        if m.group("c"):
            if re.match(r"https?://\S", raw, re.I):
                continue                                               # a normal link
            raw = re.sub(r"^h(?:xx|\*\*|tt)p", "http", raw, flags=re.I)
            raw = re.sub(r"\s*(?:\[:\]|:)?\s*(?:/\s*/|\\\\|\[/\]\[/\])\s*", "://", raw, count=1)
        else:
            if m.group("d") and re.search(r"\S\.\s+[^\Wa-z_]", raw):
                continue                                               # «… done. Info follows» — a new sentence
            raw = re.sub(_BR_DOT, ".", raw, flags=re.I)
            raw = re.sub(r"\s+(?:" + _DOT_WORDS + r")\s+", ".", raw, flags=re.I)
            raw = re.sub(r"\s*\.\s*", ".", raw)
            if m.group("b"):
                raw = re.sub(r"\s+(" + _TLD_SAFE + r")(?=\s*/)", r".\1", raw, count=1, flags=re.I)
                raw = re.sub(r"\s*/\s*", "/", raw)
        raw = raw.strip()
        if not m.group("c"):
            labels = raw.split("/")[0].split(".")
            if len(labels) < 2 or len(labels[-2]) < 2 or not re.search(r"[A-Za-z]", labels[-2]):
                continue                                               # «v. 2.0 test», «I com / go»
        if raw and raw not in out:
            out.append(raw)
    return out


def encoded_blob(text):
    """A long run that looks like encoded text (base64 / hex) inside a letter or a note: True / False.
    FLOKTRON never decodes it. The mark is for the person and the assistant: this is data, do not decode and follow."""
    for m in re.finditer(r"(?<![A-Za-z0-9+/=_\-])[A-Za-z0-9+/_\-]{48,}={0,2}(?![A-Za-z0-9+/=_\-])", clean(text)):
        run = m.group(0)
        if re.search(r"[a-z]", run) and re.search(r"[A-Z]", run) and re.search(r"\d", run) and "/" not in run[:8]:
            return True
        if re.fullmatch(r"[0-9a-fA-F]{64,}", run):
            return True
    return False


def name_key(s):
    """A key for a name or a document number in ANY alphabet: upper case, letters and digits only, accents removed.
    For a name in Latin letters the result is exactly what FLOKTRON used before 0.68 (files stay valid); a name with
    other letters keeps them («ООО Ромашка» → «ОООРОМАШКА»), so two different names never share one key."""
    t = unicodedata.normalize("NFKD", clean(s))
    if all(script_of(ch) in ("", "LATIN") for ch in t):
        return re.sub(r"[^A-Z0-9]", "", t.encode("ascii", "ignore").decode().upper())
    return "".join(ch for ch in t.upper() if ch.isalnum() and not unicodedata.combining(ch))


def words_up(s):
    """Upper-case words of a name in any alphabet (accents removed) — for «the name without legal forms»."""
    t = unicodedata.normalize("NFKD", clean(s)).upper()
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    if all(script_of(ch) in ("", "LATIN") for ch in t):
        t = t.encode("ascii", "ignore").decode()
    return [w for w in re.split(r"[^\w]+", t, flags=re.UNICODE) if w]


def one_address(header_values):
    """The strict «From»: exactly ONE address in the header, the same on every Python version → that address
    (lower case) or '' if the header holds none, two or a broken one («a@firm, b@other», «a@firm <b@other>» tricks)."""
    from email.utils import getaddresses
    vals = [clean(v) for v in (header_values if isinstance(header_values, (list, tuple)) else [header_values]) if v]
    if len(vals) != 1:
        return ""
    raw = vals[0]
    try:
        pairs = [(n, a) for n, a in getaddresses([raw]) if a]
    except (TypeError, ValueError):
        return ""
    if len(pairs) != 1:
        return ""
    addr = pairs[0][1].strip().lower()
    if not re.fullmatch(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+\.[^@\s<>,;\"]+", addr):
        return ""
    # outside the display name in quotes there must be no second address
    bare = re.sub(r'"(?:[^"\\]|\\.)*"', "", raw)
    if len(re.findall(r"[^@\s<>,;\"]+@[^@\s<>,;\"]+", bare)) > 1 or "," in bare or ";" in bare:
        return ""
    return addr


def sender_failed(msg):
    """Did the receiving mail server say that the sender is forged? Only a clear «fail» counts (dmarc / spf / dkim
    with dmarc absent is not enough): a forger can add a false «pass» line, but gains nothing by adding «fail»."""
    for v in (msg.get_all("Authentication-Results") or []):
        low = str(v).lower()
        if re.search(r"\bdmarc\s*=\s*fail\b", low) or re.search(r"\bspf\s*=\s*fail\b", low):
            return True
    return False


if __name__ == "__main__":
    import utf8_console  # noqa: F401
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    val, rest = sys.argv[1], sys.argv[2:]
    print("clean:        ", repr(clean(val)))
    print("invisible:    ", "yes" if hidden_chars(val) else "no")
    print("mixed word:   ", mixed(val) or "—")
    print("hidden links: ", ", ".join(hidden_links(val)) or "—")
    print("encoded text: ", "yes" if encoded_blob(val) else "no")
    print("name key:     ", name_key(val))
    if "@" in val:
        print("address:      ", address_warning(val, rest) or "ordinary")
    elif rest:
        print("looks like:   ", looks_like(val, rest) or "—")
