# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — the «Notes» block (scripts/notes.py, 0.62): paste, drafts, tags, parts, search, archive, desk."""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import notes  # noqa: E402


def test_add_tags_title_and_parts(tmp_path):
    st = notes.Store(str(tmp_path / "notes"))
    a = st.add("Deadline Parka 12 (TEST) #site #client\nsecond line", "note", "mail")
    assert len(a) == 1 and a[0]["t"] == "Deadline Parka 12 (TEST)" and a[0]["tags"] == ["site", "client"] and a[0]["src"] == "mail"
    long = "A sentence of the fictional draft. " * 400                       # ~14 000 characters
    b = st.add(long, "draft", "site", "demo@example.com")
    assert len(b) == 3 and all(len(n["x"]) <= notes.MAX_CHARS for n in b)
    assert [n["i"] for n in b] == [1, 2, 3] and len({n["grp"] for n in b}) == 1 and b[0]["to"] == "demo@example.com"
    assert "".join(n["x"] for n in b).replace(" ", "") == long.strip().replace(" ", "")   # nothing lost at the cuts
    assert st.add("x", "evil", "evil")[0]["kind"] == "note"
    try:
        st.add("   ")
        assert False
    except ValueError:
        pass


def test_search_archive_restore_forget_and_tidy(tmp_path):
    st = notes.Store(str(tmp_path / "notes"))
    a = st.add("Rebar price Demo Metals (TEST) #purchase")[0]
    b = st.add("Gate 2 unloading 8:00-16:00 (TEST) #warehouse")[0]
    assert [n["id"] for n in st.search("rebar")["notes"]] == [a["id"]]
    assert [n["id"] for n in st.search(tag="warehouse")["notes"]] == [b["id"]]
    st.archive(a["id"])
    r = st.search()
    assert r["active"] == 1 and r["arch_n"] == 1
    assert [n["id"] for n in st.search("rebar")["notes"]] == [a["id"]]                 # search finds the archive too
    st.restore(a["id"])
    assert st.search()["active"] == 2 and st.search()["arch_n"] == 0
    st.archive(a["id"])
    assert st.search()["arch_n"] == 1                                                  # archived again after a restore
    st.forget(a["id"])
    assert st.search()["arch_n"] == 0 and not st.search("rebar")["notes"]
    st.flag(b["id"], pin=True)
    c = st.add("old note (TEST)")[0]
    moved = st.tidy(today=datetime.datetime.now() + datetime.timedelta(days=notes.ARCHIVE_DAYS + 1))
    assert moved == 1 and [n["id"] for n in st.search()["notes"]] == [b["id"]]         # the pinned one stays
    assert c["id"] in [n["id"] for n in st.search(arch=True)["notes"]]


def test_limit_of_notes_in_use(tmp_path):
    st = notes.Store(str(tmp_path / "notes"))
    old = notes.MAX_ACTIVE
    notes.MAX_ACTIVE = 5
    try:
        first = st.add("first (TEST)")[0]
        st.flag(first["id"], pin=True)
        for i in range(7):
            st.add(f"note {i} (TEST)")
        r = st.search()
        assert r["active"] == 5 and first["id"] in [n["id"] for n in r["notes"]] and r["arch_n"] == 3
    finally:
        notes.MAX_ACTIVE = old


def test_http_and_translation_switch(tmp_path):
    st = notes.Store(str(tmp_path / "notes"))
    s, d = notes.http(st, "POST", "/notes", {"op": "add", "x": "Hello <script>alert(1)</script> #client", "kind": "draft", "to": "Demo SIA (TEST)"})
    assert s == 200 and len(d["ids"]) == 1
    nid = d["ids"][0]
    s, d = notes.http(st, "GET", "/notes?q=hello")
    assert s == 200 and d["notes"][0]["x"].startswith("Hello <script>") and d["translate"] is False   # stored as text; the page shows text
    assert notes.http(st, "POST", "/notes", {"op": "translate", "id": nid, "lang": "lv"})[0] == 409      # off by default
    assert notes.http(st, "POST", "/notes", {"op": "translate", "id": nid, "lang": "xx"}, lambda t, l: t)[0] == 400
    s, d = notes.http(st, "POST", "/notes", {"op": "translate", "id": nid, "lang": "lv"}, lambda t, l: "LV: " + t)
    assert s == 200 and st.search("LV: Hello")["notes"][0]["kind"] == "draft"
    plain = notes.http(st, "POST", "/notes", {"op": "add", "x": "Dobryj den (TEST)"})[1]["ids"][0]            # a plain note too
    assert notes.http(st, "POST", "/notes", {"op": "translate", "id": plain, "lang": "ru"}, lambda t, l: "Добрый день (TEST)")[0] == 200
    assert st.search("Добрый день")["notes"][0]["kind"] == "note"

    def broken(t, l):
        raise OSError("no network")
    assert notes.http(st, "POST", "/notes", {"op": "translate", "id": nid, "lang": "lv"}, broken)[0] == 502
    assert notes.http(st, "POST", "/notes", {"op": "edit", "id": "N-../../x", "x": "a"})[0] == 400
    assert notes.http(st, "POST", "/notes", {"op": "edit", "id": nid, "x": "y" * (notes.MAX_CHARS + 1)})[0] == 400
    assert notes.http(st, "POST", "/notes", {"op": "nope", "id": nid})[0] == 400
    assert notes.http(st, "POST", "/other", {})[0] == 404
    assert notes.translator({}) is None and notes.translator({"notes": {"translate": "something"}}) is None


def test_desk_notes_need_the_token_and_stay_out_of_the_file(tmp_path):
    import test_desk
    test_desk.built(tmp_path)
    h = (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert 'data-c="notes"' in h and "<script" not in h
    srv, port = test_desk.start(tmp_path)
    try:
        tok = (tmp_path / ".desk_token").read_text().strip()
        H = {"X-Floktron-Desk": tok}
        assert test_desk.req(port, "GET", "/notes")[0] == 403                                # no token — no texts
        assert test_desk.req(port, "POST", "/notes", {"op": "add", "x": "secret (TEST)"})[0] == 403
        assert test_desk.req(port, "POST", "/notes", {"op": "add", "x": "Call Demo SIA (TEST) #client"}, H)[0] == 200
        st, body = test_desk.req(port, "GET", "/notes?q=demo", headers=H)
        assert st == 200 and json.loads(body)["notes"][0]["tags"] == ["client"]
        page = test_desk.req(port, "GET", "/")[1]
        assert '<script src="/notes.js"></script>' in page and 'id="notes-tx"' in page and "Call Demo SIA" not in page
        assert test_desk.req(port, "GET", "/notes.js")[0] == 200
    finally:
        srv.shutdown()
    assert "Call Demo SIA" not in (tmp_path / "dashboard.html").read_text(encoding="utf-8")
    assert os.path.exists(tmp_path / "notes" / "notes.json")


def test_delete_for_good_in_use_and_archive(tmp_path):
    """0.65: 🗑 — the text is really gone, from use and from the archive files."""
    import notes as N
    st = N.Store(str(tmp_path / "notes"))
    a = st.add("TEST · FICTIONAL secret text one")[0]
    b = st.add("TEST · FICTIONAL secret text two")[0]
    st.delete(a["id"])
    assert all(n["id"] != a["id"] for n in st.load())
    assert "secret text one" not in open(st.file, encoding="utf-8").read()
    st.archive(b["id"])
    assert N.http(st, "POST", "/notes", {"op": "del", "id": b["id"]})[0] == 200
    for fn in os.listdir(st.arch):
        assert "secret text two" not in open(os.path.join(st.arch, fn), encoding="utf-8").read()
    assert st.search(arch=True)["arch_n"] == 0
    assert N.http(st, "POST", "/notes", {"op": "del", "id": b["id"]})[0] == 404
