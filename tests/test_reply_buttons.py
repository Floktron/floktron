# -*- coding: utf-8 -*-
"""TEST · FICTIONAL — 1.1.1: the buttons of the morning message open a page (scripts/reply_buttons.py), not a mail app.
All companies, people and addresses are made up; nothing is sent."""
import datetime
import os
import re
import subprocess
import sys
import urllib.parse

import openpyxl
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")
sys.path.insert(0, S)

import reply_buttons as RB  # noqa: E402

TODAY = datetime.date.today()
D = TODAY.strftime("%Y%m%d")
PUB = "https://tasks.fictional.example"


def run(*args):
    r = subprocess.run([sys.executable] + list(args), cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def fields(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


@pytest.fixture
def cfg(tmp_path):
    RB._last.clear()
    return {"_path": str(tmp_path / "config.yaml"), "telegram": {"data_dir": str(tmp_path / "data")},
            "mail": {"marker": "FLOKTRON#"}, "channels": {"web": {"public_url": PUB}}}


def test_no_https_address_keeps_mailto(cfg):
    assert RB.link({**cfg, "channels": {"web": {"public_url": ""}}}, f"{D}-L1", "OK") is None
    assert RB.link({**cfg, "channels": {"web": {"public_url": "http://tasks.fictional.example"}}}, f"{D}-L1", "OK") is None
    assert RB.link(cfg, f"{D}-L1", "T+") is None                  # a task button needs its task
    assert RB.link(cfg, f"{D}-L1", "OK", "T1") is None            # a letter button carries no task
    assert RB.link(cfg, f"{D}-L1", "T+", "T 1;x") is None          # a task id it cannot carry
    assert RB.link(cfg, "x-L1", "OK") is None


def test_get_shows_a_page_and_changes_nothing(cfg):
    u = RB.link(cfg, f"{D}-L1", "T+", "T002", lang="lv")
    assert u.startswith(PUB + "/m/reply?") and "g=lv" in u
    st, title, inner, why = RB.page(cfg, "GET", fields(u))
    assert st == 200 and why == "" and "Izdevās" in title and 'action="/m/reply"' in inner and "<textarea" in inner
    assert RB.read_recent(cfg) == []                               # a mail scanner opening the link closes nothing


def test_a_changed_link_is_refused(cfg):
    f = fields(RB.link(cfg, f"{D}-L1", "OK"))
    for k, v in (("c", "NO"), ("l", f"{D}-L2"), ("x", "1"), ("s", "0" * 20)):
        st, _, inner, why = RB.page(cfg, "POST", {**f, k: v})
        assert st == 403 and why in ("sig", "format")
    assert RB.read_recent(cfg) == []


def test_an_old_link_is_refused(cfg):
    old = (TODAY - datetime.timedelta(days=RB.DAYS + 1)).strftime("%Y%m%d")
    f = fields(RB.link(cfg, f"{old}-L1", "OK"))
    assert RB.page(cfg, "GET", f)[3] == "old"


def test_post_writes_a_signed_letter_once_a_minute(cfg):
    f = {**fields(RB.link(cfg, f"{D}-L1", "NO", lang="ru")), "m": "заболел <b>x</b>\x00"}
    st, _, inner, why = RB.page(cfg, "POST", f)
    assert st == 200 and why == "ok" and "<b>" not in inner
    assert RB.page(cfg, "POST", f)[3] == "again"
    raws = RB.read_recent(cfg)
    assert len(raws) == 1 and RB.verified(cfg, raws[0])
    text = raws[0].decode("utf-8", "replace")
    assert f"FLOKTRON#{D}-L1 NO" in text and "\x00" not in text


def test_a_planted_file_is_not_verified(cfg):
    RB.page(cfg, "POST", fields(RB.link(cfg, f"{D}-L1", "OK")))
    raw = RB.read_recent(cfg)[0]
    assert not RB.verified(cfg, raw.replace(f"{D}-L1 OK".encode(), f"{D}-L2 OK".encode(), 1))   # another ray, same signature
    assert not RB.verified(cfg, re.sub(rb"(X-Floktron-Web-Reply: [^\r\n]*\|)[0-9a-f]{20}", rb"\g<1>" + b"0" * 20, raw))


def test_the_morning_message_and_the_collector(tmp_path):
    data = tmp_path / "data"
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text('company: {name: "Test SIA"}\nmail: {provider: smtp, user: me@t.lv, reply_to: floktron@t.lv, '
                        f'manager_address: boss@t.lv}}\ntelegram: {{data_dir: "{data.as_posix()}"}}\n'
                        f'channels: {{web: {{public_url: "{PUB}"}}}}\n', encoding="utf-8")
    out = tmp_path / "base.xlsx"
    run(os.path.join(S, "base_create.py"), "--config", str(cfg_file), "--out", str(out))
    wb = openpyxl.load_workbook(out)
    wb["Rays"].cell(2, 4, "sales@t.lv")
    wb["Tasks"].append(["T002", TODAY.isoformat(), "L1", "Call client Alfa", "test", TODAY.isoformat(), "Sent", "", "", f"{D}-L1", ""])
    wb.save(out)
    run(os.path.join(S, "send_morning.py"), "--config", str(cfg_file), "--base", str(out), "--dry", "--force", "--only", "L1")
    html = open(os.path.join(ROOT, "data", "letters", TODAY.isoformat(), f"{D}-L1.html"), encoding="utf-8").read()
    links = re.findall(r'href="(https://tasks\.fictional\.example/m/reply\?[^"]+)"', html)
    assert len(links) == 7 and "mailto:" not in html                # OK, Q, NO and + / − of the two tasks
    import yaml
    cfg = {**yaml.safe_load(cfg_file.read_text(encoding="utf-8")), "_path": str(cfg_file)}
    RB._last.clear()
    plus = next(u.replace("&amp;", "&") for u in links if "c=T%2B" in u and "t=T002" in u)
    assert RB.page(cfg, "POST", {**fields(plus), "m": "order confirmed, 15 pcs"})[3] == "ok"
    empty = tmp_path / "empty"
    empty.mkdir()
    outp = run(os.path.join(S, "collect_replies.py"), "--config", str(cfg_file), "--base", str(out),
               "--from-dir", str(empty), "--no-escalation", "--no-route")
    assert "unknown address" not in outp
    t = {r[0]: r for r in openpyxl.load_workbook(out)["Tasks"].iter_rows(min_row=2, values_only=True)}
    assert t["T002"][6] == "Done" and "order confirmed" in t["T002"][7]
    again = run(os.path.join(S, "collect_replies.py"), "--config", str(cfg_file), "--base", str(out),
                "--from-dir", str(empty), "--no-escalation", "--no-route")
    assert "new replies: 0" in again


def test_the_page_answers_on_the_web_server(cfg):
    import http.client
    import threading
    import channels_web as CW
    cfg["channels"]["enabled"] = True
    srv = CW.server(cfg, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def req(method, path, body=None):
        cn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Host": "127.0.0.1"}
        if body is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        cn.request(method, path, body=body, headers=h)
        r = cn.getresponse()
        return r.status, r.read().decode("utf-8", "replace"), r.getheader("Cache-Control")

    try:
        u = RB.link(cfg, f"{D}-L1", "OK")
        path = u[len(PUB):]
        st, page, cache = req("GET", path)
        assert st == 200 and 'action="/m/reply"' in page and "no-store" in cache
        assert RB.read_recent(cfg) == []
        st, page, _ = req("POST", "/m/reply", urllib.parse.urlencode({**fields(u), "m": "TEST all clear"}))
        assert st == 200 and len(RB.read_recent(cfg)) == 1
        assert req("GET", path.replace("c=OK", "c=NO"))[0] == 403    # another answer, same signature
    finally:
        srv.shutdown()


def test_the_press_is_seen_at_once(cfg):
    """15.12.2026: in the live installation a person pressed, saw nothing change and pressed again. Now the button says
    «Sending…» and cannot be pressed twice, and both the answer and a repeated press end on a green «✅ Received»."""
    f = fields(RB.link(cfg, f"{D}-L1", "OK", lang="ru"))
    inner = RB.page(cfg, "GET", f)[2]
    assert 'data-w="Отправляю…"' in inner and "<script>" in inner and "b.disabled=true" in inner
    ok = RB.page(cfg, "POST", f)
    assert ok[3] == "ok" and "✅ Принято" in ok[2]
    again = RB.page(cfg, "POST", f)
    assert again[3] == "again" and "✅ Ответ уже принят" in again[2] and "минуту" not in again[2]
    assert len(RB.read_recent(cfg)) == 1


def test_the_page_script_gets_a_nonce():
    """The waiting script is our own: the page policy gives it a nonce, so it runs under the strict policy."""
    import channels_web as CW
    b, csp = CW.page_csp(f"<form></form><script>{RB.WAIT_JS}</script>".encode())
    n = re.search(r"nonce-([A-Za-z0-9_\-]+)", csp).group(1)
    assert f'<script nonce="{n}">'.encode() in b
