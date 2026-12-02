"""0.81.3 — the chat list on a phone: search on top, conversations a line each with the rest folded,
«Write privately» folded; the dashboard opens every page in a tab of its own name. TEST · FICTIONAL."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
sys.path.insert(0, os.path.dirname(__file__))

import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg  # noqa: E402


def _rows(n, unread=()):
    L = [{"id": "all", "kind": "all", "title": "👥 Whole team", "unread": 0, "mute": False, "ts": 1, "last": ""}]
    for i in range(n):
        L.append({"id": f"t{i}", "kind": "team", "title": f"🛠 Site {i} TEST", "unread": 1 if i in unread else 0,
                  "mute": False, "ts": 100 + i, "last": f"Rab{i}: hello (TEST)"})
    return L


def test_short_list_is_not_folded():
    t = TC.tx({"company": {"language": "en"}})
    h = TC.conv_rows(t, _rows(3))
    assert h.count('class="cvr"') == 4 and "cvm" not in h


def test_long_list_folds_the_rest_and_keeps_new_on_top():
    t = TC.tx({"company": {"language": "en"}})
    h = TC.conv_rows(t, _rows(30, unread={2, 7}))
    top, _, rest = h.partition('<details id="cvm">')
    assert top.count('class="cvr"') == 5                       # the whole team, both with new messages, two freshest
    assert "Whole team" in top and "Site 2 TEST" in top and "Site 7 TEST" in top and "Site 29 TEST" in top
    assert rest.count('class="cvr"') == 26 and "26 more" in rest
    assert all(f"Site {i} TEST" in h for i in range(30))       # nothing lost, the search finds the folded ones


def test_page_list_search_on_top_and_people_folded(tmp_path):
    c = make_cfg(tmp_path)
    TC.sync(c)
    shell = lambda cfg, title, inner, head="": inner  # noqa: E731
    body, _ = TC.page_list(c, {"id": "boss", "key": "k" * 32}, shell)
    assert '<input id="pq"' in body and body.index('id="pq"') < body.index('class="cvr"')
    assert re.search(r'<details class="card" id="ppl">', body)            # folded: no «open»
    assert body.index('class="cvr"') < body.index('id="ppl"')             # conversations before people
    assert 'data-q="' in body.split('id="ppl"')[1]


def test_dashboard_pages_open_in_named_tabs():
    src = open(os.path.join(os.path.dirname(__file__), "..", "scripts", "dashboard.py"), encoding="utf-8").read()
    links = re.findall(r'<a href="(?:http://localhost:\{[^}]+\}/m/local[^"]*|\{url\})"[^>]*>', src)
    assert links and all('target="floktron-' in a for a in links)
