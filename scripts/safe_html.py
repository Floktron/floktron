# -*- coding: utf-8 -*-
"""Text and HTML of a letter from outside, read in a time that grows with its length and no faster.

A letter can hold the same few characters thousands of times («<a <a <a …», thousands of empty lines). An ordinary pattern
like «<a …>…</a>» then looks from every start to the end of the letter again and again. The functions here give the same
result as such a pattern and go through the letter once. Standard library only."""
import bisect
import re

LIMIT = 500_000          # characters of one body that are read; people write a hundred times less
_BLANKS = re.compile(r"[^\S\n]{60,}")
_LINES = re.compile(r"(?:[^\S\n]{0,60}\n){20,}")
_OPEN_HREF = re.compile(r"""(?i)href\s*=\s*["']([^"']*)$""")
_HREF = re.compile(r"""(?is)<a\s[^>]*?href\s*=\s*["']([^"']+)["']""")


def tame(text, limit=LIMIT):
    """The body cut to `limit`, with endless blanks and empty lines made short."""
    return _LINES.sub("\n\n\n", _BLANKS.sub(" ", str(text or "")[:limit]))


def no_tags(h, by=" "):
    """Every <…> → `by`."""
    h = h or ""
    end = h.rfind(">") + 1                       # after the last «>» nothing can be a tag: no search to the end from each «<»
    return re.sub(r"<[^>]+>", by, h[:end]) + h[end:]


def no_blocks(h, names=("style", "script"), by=" "):
    """<style>…</style>, <script>…</script> with what is inside → `by`; one that is never closed stays."""
    h, out, pos, names = h or "", [], 0, [n.lower() for n in names]
    at = 0
    while names:
        m = re.compile(r"(?i)<(" + "|".join(names) + ")").search(h, at)
        if not m:
            break
        name = m.group(1).lower()
        c = re.compile(rf"(?i)</{name}>").search(h, m.end())
        if not c:
            names.remove(name)                   # no closing one to the end — nor for any later start
            at = m.start()
            continue
        out += [h[pos:m.start()], by]
        pos = at = c.end()
    return "".join(out) + h[pos:]


def pairs(h, name, need=None):
    """[(start, tag, inside, end)] of <name …>inside</name>, not nested; need(tag) false — the tag is passed over."""
    h = h or ""
    closes = [m.span() for m in re.finditer(rf"(?i)</{name}>", h)]
    starts = [c[0] for c in closes]
    rx, pos, out = re.compile(rf"(?i)<{name}(?=[\s>])"), 0, []
    while True:
        m = rx.search(h, pos)
        if not m:
            return out
        gt = h.find(">", m.end())
        if gt < 0:
            return out
        q = _OPEN_HREF.search(h[max(m.start(), gt - 2000):gt]) if need else None
        if q:                                    # a «>» inside the quotes of an address
            e = min((x for x in (h.find('"', gt, gt + 2000), h.find("'", gt, gt + 2000)) if x >= 0), default=-1)
            gt = h.find(">", e) if e >= 0 else gt
            if gt < 0:
                return out
        tag = h[m.start():gt + 1]
        if need and not need(tag):
            pos = gt + 1
            continue
        i = bisect.bisect_left(starts, gt + 1)
        if i == len(closes):
            return out
        out.append((m.start(), tag, h[gt + 1:closes[i][0]], closes[i][1]))
        pos = closes[i][1]


def links(h):
    """[(address, label)] of every link with an address."""
    return [(_HREF.match(tag).group(1), label) for _, tag, label, _ in pairs(h, "a", _HREF.match)]


def no_links(h, by=" "):
    """The HTML without its links and their labels."""
    h, out, pos = h or "", [], 0
    for a, _, _, z in pairs(h, "a"):
        out += [h[pos:a], by]
        pos = z
    return "".join(out) + h[pos:]
