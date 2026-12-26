# -*- coding: utf-8 -*-
"""FLOKTRON · mail/sender_check.py — did OUR mail server confirm who sent this letter?

Anybody can type any address into «From». The server that takes a letter in checks it (DMARC, DKIM, SPF) and writes the
result into «Authentication-Results» at the top of the letter. verdict() reads that line:

    "pass"  the server confirmed the domain of «From»: dmarc=pass, or — where it gave no DMARC result — a DKIM signature or
            an SPF pass of the very same domain. A pass of another domain says nothing about «From»
    "fail"  the server says the sender is forged (dmarc / dkim / spf = fail or softfail)
    "none"  no result: the server does not check, or the domain publishes nothing that can be checked

Only the results of the server that wrote the topmost line count: the lines under it can come with the letter itself.
Used by scripts/collect_replies.py. Reads headers only, opens nothing, sends nothing."""
import re

METHOD = re.compile(r"\s*(dmarc|dkim|spf)\s*=\s*([a-z]+)\b(.*)", re.S)


def _plain(value):
    """One header value without comments and quoted strings: text inside them is written by the sender."""
    v = re.sub(r'"(?:[^"\\]|\\.)*"?', " ", " ".join(str(value).split()).lower())
    while True:
        n = re.sub(r"\([^()]*\)", " ", v)
        if n == v:
            return v
        v = n


def _split(value):
    """→ (name of the server, [(method, result, rest)]). Microsoft writes no name — then it is ''."""
    parts = _plain(value).split(";")
    name = "" if "=" in parts[0] else (parts.pop(0).split() or [""])[0]
    return name, [m.groups() for m in map(METHOD.match, parts) if m]


def results(msg):
    """The results of our own server. A server that puts everything in one line — only that line; one that writes a line for
    each check (Proton) — its lines one under another, the first result of each check."""
    lines = [_split(v) for v in msg.get_all("Authentication-Results") or []]
    if not lines:
        return []
    out = list(lines[0][1])
    if len({m for m, _, _ in out}) < 2 and lines[0][0]:
        for name, res in lines[1:]:
            if name != lines[0][0]:
                break
            out += [r for r in res if r[0] not in {m for m, _, _ in out}]
    return out


def _same(domain, other):
    """The same domain, or one is a part of the other (mail.firm.example and firm.example)."""
    return bool(domain and other and "." in domain and "." in other
                and (domain == other or domain.endswith("." + other) or other.endswith("." + domain)))


def _domain(rest, *names):
    """The one domain a check speaks about; '' when it is not named or is named more than once."""
    for n in names:
        found = re.findall(r"(?:^|\s)" + re.escape(n) + r"=(\S+)", rest)
        if found:
            return found[0].rsplit("@", 1)[-1].strip("<>.") if len(found) == 1 else ""
    return ""


def verdict(msg, addr, provider=""):
    """msg — email.message.Message, addr — the one address in «From» (lookalike.one_address), provider — mail.provider."""
    res = results(msg)
    if any(r in ("fail", "softfail") for _, r, _ in res):
        return "fail"
    dom = (addr or "").rsplit("@", 1)[-1] if "@" in (addr or "") else ""
    for method, result, rest in res:
        if result != "pass" or not dom:
            continue
        if method == "dmarc" and _same(dom, _domain(rest, "header.from")):
            return "pass"
        if method == "dkim" and _same(dom, _domain(rest, "header.d", "header.i")):
            return "pass"
        if method == "spf" and _same(dom, _domain(rest, "smtp.mailfrom", "smtp.mail", "envelope-from")):
            return "pass"
    # a letter between two people of one company on Microsoft 365 is not checked: Exchange marks it itself and takes this
    # mark off every letter that comes from outside. On any other server the sender could have written it
    if provider == "outlook" and dom and [str(v).strip().lower() for v in msg.get_all("X-MS-Exchange-Organization-AuthAs") or []] == ["internal"]:
        return "pass"
    return "none"
