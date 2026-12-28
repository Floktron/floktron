# -*- coding: utf-8 -*-
"""FLOKTRON · safe_xlsx.py — keeps outside text from turning into Excel formulas.

Text from e-mail replies, news feeds, registries and web pages ends up in the .xlsx bases.
openpyxl stores any string that starts with "=" as a FORMULA, so a reply like
=HYPERLINK("http://bad.example","click") would become a live formula when the base is opened.
FLOKTRON bases have no formulas of their own, so before every save each formula cell is turned
back into plain text (a leading apostrophe is added). Imported by every script that writes a base.
A character that no .xlsx may hold (a control character, half of a character pair) is left out when the cell is
filled: before, one such letter from outside stopped the whole run.
"""
import os
import sys

import openpyxl
from openpyxl.cell.cell import Cell
from openpyxl.workbook.workbook import Workbook

_ORIGINAL_SAVE = Workbook.save
_ORIGINAL_CHECK = Cell.check_string
_BAD = dict.fromkeys([*range(0x09), 0x0B, 0x0C, *range(0x0E, 0x20), *range(0xD800, 0xE000), 0xFFFE, 0xFFFF])
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def text(v):
    """Outside text without the characters a cell cannot hold."""
    return str(v or "").translate(_BAD)


def ident(v):
    """An identifier from outside (the Message-ID of a letter) exactly as the base gives it back after a save: compared
    with the saved ones, the same letter is not taken twice."""
    s = text(v).strip()[:1000]
    return "'" + s if s.startswith("=") and s.strip() != "=" else s


def _check_string(self, value):
    return _ORIGINAL_CHECK(self, value.translate(_BAD) if isinstance(value, str) else value)


def defuse(wb):
    """Turn every formula cell into plain text. Returns how many cells were changed."""
    n = 0
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if not isinstance(v, str) or not v.startswith("=") or v.strip() == "=":
                    continue  # a lone "=" is FLOKTRON's own marker ("same ray" in Routes), not a formula
                c.value = "'" + v
                c.data_type = "s"
                n += 1
    return n


def _safe_save(self, filename):
    """0.99.33: a base is written next to itself first and swapped in whole — a cloud app, an antivirus or a power cut
    never sees a half-written .xlsx. A file object (not a path) is saved as before."""
    defuse(self)
    if not isinstance(filename, (str, os.PathLike)):
        return _ORIGINAL_SAVE(self, filename)
    path = os.fspath(filename)
    folder, name = os.path.split(os.path.abspath(path))
    tmp = os.path.join(folder, f".{name}.{os.getpid()}.part")
    try:
        _ORIGINAL_SAVE(self, tmp)
        import durable
        try:
            durable.replace(tmp, path)
        except PermissionError:
            # Windows refuses to swap over a file that is open or read-only: save in place as before 0.99.33. If that
            # fails too, the error names the file (open in Excel or held by a sync app).
            try:
                _ORIGINAL_SAVE(self, path)
            except PermissionError as e:
                raise PermissionError(e.errno, f"{path} is open in another program (Excel?) or locked by a sync app — "
                                               "close it and run again") from e
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


if getattr(Workbook.save, "__name__", "") != "_safe_save":
    Workbook.save = _safe_save
if getattr(Cell.check_string, "__name__", "") != "_check_string":
    Cell.check_string = _check_string
