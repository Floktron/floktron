"""«← Back»: one on every page of the phone, always the same word; the tasks page never says «all done» while receipts wait."""
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import channels_web as CW  # noqa: E402
import receipts as RC  # noqa: E402
from test_receipts import GOOD, JPEG, cfg  # noqa: E402,F401 — the fixture with fictional people

BAR = ('<header class="fkh"><nav class="fkn" aria-label="x"><a href="{h}" class="">x</a></nav></header>')
RU = {"company": {"language": "ru"}}


def page(inner, first="/m"):
    return "<body>" + BAR.format(h=first) + inner


def test_the_first_back_link_becomes_the_button():
    h = CW.back_button(RU, page('<div class="muted"><a href="/m/books">← Бухгалтерия</a></div>'), "/m/journal")
    assert '<a class="fkb" href="/m/books">← Назад</a>' in h and "← Бухгалтерия" not in h and h.count('class="fkb"') == 1


def test_a_page_without_one_gets_it_one_level_up():
    year = '<div class="nav2"><a href="/m/week/year?y=2025">← 2025</a></div>'
    h = CW.back_button(RU, page(year), "/m/week/year")
    assert '<a class="fkb" href="/m/week">← Назад</a>' in h and "← 2025" in h      # the year before stays what it is
    assert '<a class="fkb" href="/m">← Назад</a>' in CW.back_button(RU, page("<h2>TEST</h2>"), "/m/work")


def test_none_on_the_tasks_page_and_on_the_first_page_of_a_guest():
    assert "fkb" not in CW.back_button(RU, page("TEST"), "/m")
    assert "fkb" not in CW.back_button(RU, page("TEST", "/m/chat"), "/m/chat")
    assert 'href="/m/chat">← Назад' in CW.back_button(RU, page("TEST", "/m/chat"), "/m/site")


def test_waiting_receipt_is_counted_on_the_tasks_page(cfg):  # noqa: F811
    P = CW.C.people(cfg)
    rid, e = RC.add(cfg, "w1", dict(GOOD, date=datetime.date.today().isoformat()) if "date" in GOOD else dict(GOOD))
    assert rid, e
    assert RC.attach(cfg, "w1", rid, JPEG) == ""
    who = next(p for p in P if RC.waiting(cfg, p))
    n, card = CW.rc_wait(cfg, P[who])
    assert n == 1 and "/m/receipts" in card
    h = CW.page(cfg, P[who])
    assert f'<div id="fkrc">{card}</div>' in h and 'data-d="0"' not in h
