# -*- coding: utf-8 -*-
"""Pages, notices and letters carry the matter only: no comparisons, no «go there, tap this», no thanks, no reminders.
What needs an explanation goes to the guide at the bottom of the page (page_guide.py). TEST · no network."""
import ast
import os
import re

import pytest

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
LANGS = ("en", "ru", "lv")
# what never stands on a screen, by language
BAD = {
    "ru": r"как в приложении|та(?:к|кие) же,? как|не забудьте|загляните|зайдите в|спасибо|пожалуйста|это нормально|осталась затирка|подсказка|совет:"
          r"|— «(?:Чеки|Счета|Моя неделя|Команда|Объекты)»\.?$|откройте FLOKTRON на телефоне|чтобы решить",
    "lv": r"kā lietotnē|tāpat kā|neaizmirstiet|paldies|lūdzu|tas ir normāli|padoms:"
          r"|— «(?:Čeki|Rēķini|Mana nedēļa|Komanda|Objekti)»\.?$|atveriet FLOKTRON tālrunī|lai izlemtu",
    "en": r"as in the app|same as in|don't forget|do not forget|thank you|thanks\b|\bplease\b|this is normal|\btip:|\bhint:"
          r"|— «(?:Receipts|Invoices|My week|Team|Sites)»\.?$|open FLOKTRON on your phone|to decide\.$",
}
# file:key — why it stays
KEEP = {
    "documents.py:pay",          # the payment line of an invoice to a customer
}


def _texts(node, path=()):
    """(language, path, text) of every dict of texts by language in a module."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):
            yield path, node.value
    elif isinstance(node, ast.Dict):
        for k, v in zip(node.keys, node.values):
            yield from _texts(v, path + (str(getattr(k, "value", "")),))
    elif isinstance(node, ast.Call) and getattr(node.func, "id", "") == "dict":
        for k in node.keywords:
            yield from _texts(k.value, path + (k.arg or "",))
    elif isinstance(node, (ast.Tuple, ast.List)):
        for i, v in enumerate(node.elts):
            yield from _texts(v, path + (str(i),))


def _lang(path):
    return next((p.lower() for p in path if p.lower() in LANGS), "")


def found(src, name):
    out = []
    for n in ast.parse(src).body:
        if not isinstance(n, (ast.Assign, ast.AugAssign, ast.Expr)):
            continue
        base = getattr((n.targets[0] if isinstance(n, ast.Assign) else None), "id", "")
        for path, text in _texts(n.value, (base,)):
            L = _lang(path)
            m = L and re.search(BAD[L], text, re.I | re.M)
            if m and f"{name}:{path[-1]}" not in KEEP:
                out.append(f"{name}: {'.'.join(path)}: «{m.group(0)}» in «{text[:110]}»")
    return out


def _files():
    for d, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for f in sorted(names):
            if f.endswith(".py"):
                yield os.path.relpath(os.path.join(d, f), ROOT)


def test_no_extra_notes_on_any_screen():
    out = []
    for f in _files():
        with open(os.path.join(ROOT, f), encoding="utf-8") as h:
            out += found(h.read(), f)
    assert not out, "an extra note: remove it or move the meaning to page_guide.py\n" + "\n".join(out)


@pytest.mark.parametrize("lang,text", [("ru", "Кнопки такие же, как в приложении"), ("lv", "pogas un ikonas kā lietotnē FLOKTRON"),
                                       ("en", "Your receipt was declined — «Receipts»."), ("ru", "🧾 Ваш чек отклонён — «Чеки».")])
def test_the_check_sees_a_note(lang, text):
    assert found(f"T = {{{lang!r}: dict(x={text!r})}}", "x.py")
    assert not found("T = {'ru': dict(x='Чек отклонён.'), 'en': dict(x='Declined.'), 'lv': dict(x='Noraidīts.')}", "x.py")
