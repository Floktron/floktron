# -*- coding: utf-8 -*-
"""1.1.27 — one sweep over the phone pages: a person signed in with their own page key never receives another person's
private data, and without a key nothing is given at all. Every page and every link found on those pages is opened as
one member while the private conversation of two other people carries a marker; the marker must never come back.
TEST · FICTIONAL — a fictional company and fictional people; no network."""
import os
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import channels as C  # noqa: E402
import team_chat as TC  # noqa: E402
from test_team_chat import make_cfg, serve  # noqa: E402

MARK = "PRIVATE-MARK-7Q2X-TEST"
PAGES = ["/m", "/m/chat", "/m/chat/prefs", "/m/chat/n", "/m/chat/targets", "/m/chat/keys", "/m/chat/poll", "/m/receipts",
         "/m/site", "/m/week", "/m/work", "/m/team", "/m/nodes", "/m/dbg", "/m/dept", "/m/partners", "/m/books", "/m/journal",
         "/m/invoices", "/m/sig", "/m/manifest.webmanifest"]


def world(tmp_path, monkeypatch):
    c = make_cfg(tmp_path)
    TC.sync(c)
    dm = TC.open_dm(c, "w2", "boss")                     # the private conversation of two OTHER people
    with sqlite3.connect(os.path.join(TC.home(c), "chat.db")) as con:
        con.execute("INSERT INTO msg(conv, uid, ts, text, kind) VALUES(?,?,?,?, 'text')", (dm["id"], "w2", time.time(), MARK))
        mid = con.execute("SELECT MAX(id) FROM msg WHERE conv=?", (dm["id"],)).fetchone()[0]
    srv, req = serve(c, monkeypatch)
    return c, srv, req, dm, mid


def links(body):
    return {x.split("#")[0] for x in re.findall(r'(?:href|action|data-href)="(/m[^"]*)"', body) if "/m/theme" not in x}


def test_every_page_as_another_member_gives_nothing_private(tmp_path, monkeypatch):
    c, srv, req, dm, mid = world(tmp_path, monkeypatch)
    try:
        foreign = {C.people(c)[p]["key"] for p in ("w2", "boss", "head", "lead1")}
        todo, seen = list(PAGES), set()
        while todo and len(seen) < 150:
            p = todo.pop()
            if p in seen:
                continue
            seen.add(p)
            st, raw, _ = req("GET", p, who="w1")
            body = raw.decode("utf-8", "replace")
            body += req("GET", p, who="w1", headers={"X": "1"})[1].decode("utf-8", "replace")     # and the way the page's own script asks
            assert MARK not in body, p                                   # the private text of two other people
            assert not any(k in body for k in foreign), p                # nobody else's page key
            if st == 200 and "<" in body:
                todo += [x for x in links(body) if x not in seen]
        assert len(seen) >= len(PAGES)
    finally:
        srv.shutdown()


def test_someone_elses_conversation_by_its_id(tmp_path, monkeypatch):
    c, srv, req, dm, mid = world(tmp_path, monkeypatch)
    try:
        poll = f"/m/chat/poll?id={dm['id']}&after=0"
        st, raw, _ = req("GET", poll, who="w2", headers={"X": "1"})
        assert st == 200 and MARK in raw.decode("utf-8", "replace")      # the check is alive: its own person does get the text
        for p in (f"/m/chat/c?id={dm['id']}", f"/m/chat/poll?id={dm['id']}", poll):
            for hd in (None, {"X": "1"}):
                st, raw, _ = req("GET", p, who="w1", headers=hd)
                assert st != 200 and MARK not in raw.decode("utf-8", "replace"), p
        assert req("GET", f"/m/chat/c?id={dm['id']}", who="w1")[0] == 404
        assert req("POST", "/m/chat/send", who="w1", body={"id": dm["id"], "text": "TEST intruder"})[0] != 200
        assert req("POST", "/m/chat/del", who="w1", body={"mid": mid})[0] != 200
        assert req("POST", "/m/chat/react", who="w1", body={"mid": mid, "e": "👍"})[0] != 200
        with sqlite3.connect(os.path.join(TC.home(c), "chat.db")) as con:
            rows = [r[0] for r in con.execute("SELECT text FROM msg WHERE conv=?", (dm["id"],))]
        assert rows == [MARK]                                            # nothing added, nothing deleted
        st, raw, _ = req("GET", f"/m/chat/c?id={dm['id']}", who="w2")
        assert st == 200                                                 # its own people still open it
    finally:
        srv.shutdown()


def test_without_a_key_nothing_is_given(tmp_path, monkeypatch):
    c, srv, req, dm, mid = world(tmp_path, monkeypatch)
    try:
        keys = {u["key"] for u in C.people(c).values()}
        for p in PAGES + [f"/m/chat/c?id={dm['id']}"]:
            for outside in (False, True):
                st, raw, _ = req("GET", p, who="", outside=outside)
                body = raw.decode("utf-8", "replace")
                assert MARK not in body and not any(k in body for k in keys), p
                if p not in ("/m/manifest.webmanifest",):
                    assert st != 200 or "<form" in body or len(body) < 4000, (p, st)      # a refusal or a sign-in page, never the data
        assert req("GET", "/m?k=" + "x" * 40, who="")[0] in (401, 403, 404)               # a made-up key
    finally:
        srv.shutdown()
