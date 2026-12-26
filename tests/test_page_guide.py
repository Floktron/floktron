# -*- coding: utf-8 -*-
"""«📖 Guide» at the bottom of every page of /m (scripts/page_guide.py). TEST · FICTIONAL — a fictional company; no network."""
import os
import re
import sys
import threading
import urllib.error
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import channels_web as CW  # noqa: E402
import page_guide as GD  # noqa: E402
import sites as ST  # noqa: E402
import team_chat as TC  # noqa: E402


def make(tmp_path, lang="ru"):
    people = {"boss": {"name": "Anna TEST", "channel": "web", "manager": True, "chat": True, "time": True},
              "lead1": {"name": "Jānis TEST", "channel": "web", "chat": True, "role": "lead", "team": "Crew TEST", "reports_to": "boss"},
              "w1": {"name": "Pēteris TEST", "channel": "web", "chat": True, "team": "Crew TEST", "reports_to": "lead1", "time": True},
              "g1": {"name": "Guest TEST", "channel": "web", "chat": True, "guest": []}}
    (tmp_path / "out").mkdir()
    (tmp_path / "data").mkdir()
    c = {"_path": str(tmp_path / "config.yaml"), "_outbox": str(tmp_path / "out"), "company": {"language": lang, "name": "FICTIONAL SIA TEST"},
         "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
         "worktime": {"enabled": True, "week": True, "file": str(tmp_path / "data" / "worktime.jsonl")},
         "partners": {"enabled": True, "dir": str(tmp_path / "partners")},
         "absences": {"enabled": True},
         "channels": {"enabled": True, "people": people, "web": {"port": 0, "public_url": "https://tasks.fictional.example", "guard": {"per_ip_min": 100000}, "passkey": {"required": False}},
                      "chat": {"enabled": True, "dir": str(tmp_path / "chat"), "keep_days": 21},
                      "receipts": {"enabled": True, "dir": str(tmp_path / "receipts"), "photo_check": False},
                      "sites": {"enabled": True, "dir": str(tmp_path / "sites")}}}
    TC.sync(c)
    return c


@pytest.fixture
def web(tmp_path):
    c = make(tmp_path)
    s = CW.server(c, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def get(who, path):
        k = C.people(c)[who]["key"]
        q = urllib.request.Request(f"http://127.0.0.1:{s.server_address[1]}{path}", headers={"X-Floktron-Key": k, "Cookie": "fk_k=" + k})
        try:
            r = urllib.request.urlopen(q)
            return r.status, r.read().decode(), r.headers.get("Content-Security-Policy") or ""
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), ""
    yield c, get
    s.shutdown()


def name(b):
    m = re.search(r"страница «([^»]+)»", b)
    return m.group(1) if m else ""


def test_every_page_of_the_manager_has_one_guide_at_its_bottom(web):
    c, get = web
    sid, _ = ST.create(c, "boss", "House TEST", "Crew TEST")
    car, _ = ST.create(c, "boss", "Van TEST", "Crew 2 TEST", "vehicle", "TT-0000", "TEST")
    urls = [p for p in GD.PATHS if not p.startswith("/m/site/") and p not in ("/m/nodes", "/m/books/person")] + ["/m/books/person?pid=w1&m=2026-11", f"/m/site/o?id={sid}", f"/m/site/a?id={sid}", f"/m/site/o?id={car}", f"/m/site/cmp?id={car}"]
    for u in urls:
        st, b, csp = get("boss", u)
        assert st == 200 and b.count('id="guide"') == 1, u
        tail = b.split('id="guide"')[1]
        assert tail.rstrip().endswith("</script>" + GD.END + "</body></html>"), u
        n = re.search(r"'nonce-([\w\-]+)'", csp).group(1)      # the copy button works under the policy of this very page
        assert f'<script nonce="{n}">document.addEventListener(\'click\'' in tail, u
        assert "{" not in re.sub(r"(?s)<script.*", "", tail), u  # every term is filled in
        for mod, k in GD.HINTS.get(GD.PATHS.get(u, ""), []):
            t = __import__(mod)
            x = re.split(r"\{|«", (t.L if mod == "channels_web" else t.tx)(c)[k])[0]
            assert len(x) < 12 or x not in b.split('id="guide"')[0], (u, k)
    assert name(get("boss", f"/m/site/o?id={car}")[1]) == "Машина" and name(get("boss", f"/m/site/o?id={sid}")[1]) == "Объект"


def test_the_guide_is_about_this_page_and_this_person(web):
    c, get = web
    assert name(get("w1", "/m/receipts")[1]) == "Мои чеки" and name(get("lead1", "/m/receipts")[1]) == "Чеки"
    assert name(get("w1", "/m/week")[1]) == "Моя неделя" and name(get("lead1", "/m/week/team")[1]) == "Неделя бригады"
    boss, w = get("boss", "/m/chat")[1], get("w1", "/m/chat")[1]
    assert "Для управляющего" in boss.split('id="guide"')[1] and "Для управляющего" not in w.split('id="guide"')[1]
    assert "удаляются через 21 дн." in w                       # the term is of this company, not a word in the text
    assert "Рабочее время" in get("w1", "/m")[1].split('id="guide"')[1] and "Рабочее время" not in get("lead1", "/m")[1].split('id="guide"')[1]
    assert "Во вторник" not in get("w1", "/m/week")[1]
    c["worktime"]["week_auto"] = True
    assert "Во вторник" in get("w1", "/m/week")[1]
    assert "TEST" not in GD.text("ru", "chat", dict(GD.facts(c, C.people(c)["w1"]), car=False))


def test_no_guide_where_it_would_be_in_the_way(web):
    c, get = web
    sid, _ = ST.create(c, "boss", "House TEST", "Crew TEST")
    for who, u in (("boss", f"/m/site/p?id={sid}"), ("g1", "/m/chat"), ("g1", "/m/site"), ("boss", "/m/chat/c?id=all")):
        st, b, _ = get(who, u)
        assert 'id="guide"' not in b, u


def test_three_languages_have_the_same_stages_conditions_and_terms():
    for lang in ("en", "lv"):
        assert list(GD.T[lang]) == list(GD.RU) and set(GD.UI[lang]) == set(GD.UI["ru"])
        for k, (_, S) in GD.T[lang].items():
            R = GD.RU[k][1]
            assert [(s[2:], len(s[1])) for s in S] == [(s[2:], len(s[1])) for s in R], (lang, k)
            for a, b in zip(S, R):
                assert sorted(re.findall(r"\{\w+\}", " ".join(a[1]))) == sorted(re.findall(r"\{\w+\}", " ".join(b[1]))), (lang, k, a[0])


@pytest.mark.parametrize("lang,page,word", [("en", "Accounting", "page"), ("lv", "Grāmatvedība", "lapa")])
def test_the_guide_speaks_the_language_of_the_company(web, lang, page, word):
    c, get = web
    c["company"]["language"] = lang
    b = get("boss", "/m/books")[1]
    assert f"{word} «{page}»" in b and GD.UI[lang]["h"] in b and __import__("books").TX[lang]["rule"] not in b
    assert not re.search("[а-яА-Я]", GD.block(lang, "chat", dict(GD.facts(c, C.people(c)["boss"]), car=False)))


def test_a_language_without_texts_and_a_fault_leave_the_page_as_it_was(web, monkeypatch):
    c, get = web
    c["company"]["language"] = "en"
    monkeypatch.setattr(GD, "T", {"ru": GD.RU})
    b = get("boss", "/m/books")[1]
    assert 'id="guide"' not in b and __import__("books").TX["en"]["rule"] in b    # the explanation stays where there is no guide
    c["company"]["language"] = "ru"
    monkeypatch.setattr(GD, "facts", lambda *a: 1 / 0)
    st, b, _ = get("boss", "/m/books")
    assert st == 200 and 'id="guide"' not in b and "</html>" in b


def test_the_buttons_named_in_the_guide_are_on_the_pages():
    src = ""
    for f in os.listdir(os.path.join(ROOT, "scripts")):
        if f.endswith(".py") and f != "page_guide.py":
            with open(os.path.join(ROOT, "scripts", f), encoding="utf-8") as h:
                src += h.read()
    src = src.lower()
    miss = sorted({(lang, q) for lang, D in GD.T.items() for _, S in D.values() for s in S for x in s[1]
                   for q in re.findall("«([^«»]+)»", x) if q.lower() not in src})
    assert not miss, miss
