# -*- coding: utf-8 -*-
"""FLOKTRON · mail/letter.py — open one received letter so that a damaged one never stops the reading of the others.

Every script that reads mail opens a letter here. A normal letter comes back exactly as Python's email package gives
it. A letter that cannot be read whole (parts nested in one another without end, a broken structure) comes back with
its header — sender, subject, date — and one line of text instead of the body: the person sees that it came and opens
it in the mailbox. Nothing is decoded, fetched or sent here. Standard library only."""
import email
import email.parser
import email.policy
import re

MAX_DEPTH = 50        # letters people write stay under ten; a mail program forwards a few levels more
NOTE = "[FLOKTRON: this letter could not be read whole. Open it in the mailbox.]"
_BODY_HEADERS = ("Content-Type", "Content-Transfer-Encoding", "Content-Disposition", "MIME-Version")


def is_pdf(data):
    """An attachment named .pdf is a PDF only by its content. The mark may stand after a few bytes of rubbish: real programs
    write such files and readers open them."""
    return b"%PDF-" in (data or b"")[:1024]


def _too_deep(msg):
    level = [msg]
    for _ in range(MAX_DEPTH):
        level = [p for m in level if m.is_multipart() for p in m.get_payload()]
        if not level:
            return False
    return True


def headers(raw, policy=email.policy.compat32):
    """Only the header of a letter; its body is not parsed at all."""
    head = re.split(rb"\r?\n\r?\n", raw, maxsplit=1)[0]
    return email.parser.BytesHeaderParser(policy=policy).parsebytes(head + b"\r\n\r\n")


def bare(raw, policy=email.policy.compat32):
    """The header and NOTE in place of the body."""
    msg = headers(raw, policy)
    for h in _BODY_HEADERS:
        del msg[h]
    msg["Content-Type"] = 'text/plain; charset="utf-8"'
    msg.set_payload(NOTE)
    msg.floktron_bare = True
    return msg


def parse(raw, policy=email.policy.compat32):
    """raw bytes → a message; a letter that cannot be read whole → bare()."""
    try:
        msg = email.message_from_bytes(raw, policy=policy)
        if not _too_deep(msg):
            return msg
    except Exception:  # noqa: BLE001 — outside data: whatever it breaks, the header is still shown
        pass
    return bare(raw, policy)


def is_bare(msg):
    return bool(getattr(msg, "floktron_bare", False))


def each(raws, read, who, out=print):
    """read(raw) for every letter → its results. A letter on which `read` fails is named and skipped; the rest go on."""
    for raw in raws:
        try:
            got = read(raw)
        except Exception as e:  # noqa: BLE001 — one letter must not stop the others
            skipped(who, raw, e, out)
            continue
        yield got


def skipped(who, raw, e, out=print):
    try:
        h = headers(raw)
        what = " ".join(f"{h.get('From', '')} · {h.get('Subject', '')}".split())
        what = "".join(c for c in what if c.isprintable()).encode("utf-8", "replace").decode("utf-8")[:120]
    except Exception:  # noqa: BLE001
        what = "?"
    out(f"{who}: ⚠ a letter could not be read ({type(e).__name__}) — skipped, open it in the mailbox: {what}")
