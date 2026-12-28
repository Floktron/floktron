# -*- coding: utf-8 -*-
"""FLOKTRON · safe_xml.py — XML from outside (an e-invoice, a news feed) as the text that is then checked AND read.

A file may be written in a character set in which «<!DOCTYPE» is spelled with other bytes, so a search among the bytes finds nothing
and the reader still sees it. Here the bytes become text once; the caller searches in this text and gives the same text to the reader."""
import codecs
import re


def text(raw):
    """bytes → str. ValueError: UTF-16 or UTF-32, a zero byte, an unknown character set or one that does not keep the Latin letters in place."""
    if b"\0" in raw or raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        raise ValueError("not UTF-8")
    raw = raw[3:] if raw.startswith(codecs.BOM_UTF8) else raw
    m = re.match(rb"\s*<\?xml[^>]{0,200}?encoding\s*=\s*[\"']([\w.:\-]{1,40})[\"']", raw)
    name = m.group(1).decode("ascii", "replace") if m else "utf-8"
    plain = "".join(map(chr, range(32, 127)))
    try:
        if codecs.lookup(name).name == "utf-7" or plain.encode(name) != plain.encode("ascii"):
            raise ValueError("not UTF-8")
        return raw.decode(name, "replace")
    except (LookupError, UnicodeError):
        raise ValueError("not UTF-8") from None
