# -*- coding: utf-8 -*-
"""Small parts that look the same on every page of /m."""
from html import escape

# a section that cannot be opened now (its database is damaged, busy or missing) never takes the others with it
AWAY = {"en": ("Temporarily unavailable", "This section is temporarily unavailable. The other sections open as usual.", "Temporarily unavailable: {s}. The other sections open as usual."),
        "ru": ("Временно недоступно", "Раздел временно недоступен. Остальные разделы открываются как обычно.", "Временно недоступно: {s}. Остальные разделы открываются как обычно."),
        "lv": ("Īslaicīgi nav pieejams", "Sadaļa īslaicīgi nav pieejama. Pārējās sadaļas atveras kā parasti.", "Īslaicīgi nav pieejams: {s}. Pārējās sadaļas atveras kā parasti.")}


def away(lang, names=()):
    """The card «temporarily unavailable»: of this page, or of the sections named."""
    _, one, some = AWAY.get(lang) or AWAY["en"]
    return f'<div class="card" style="border-left:4px solid #e0b422">{escape(some.format(s=", ".join(names)) if names else one)}</div>'
