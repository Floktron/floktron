# -*- coding: utf-8 -*-
"""A broken connection never turns one morning letter into several. TEST · FICTIONAL data, a fake mail server."""
import datetime
import os
import smtplib
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import mail.send as S  # noqa: E402
import send_morning  # noqa: E402

RAYS = ("L1", "L2", "L3")


class Server:
    """fail: {ray: [what happens on its 1st, 2nd… letter]} — lost_after, refused, or nothing."""
    got, fail = [], {}

    def __init__(self, *a, **k):
        self.open = True

    def starttls(self, **k):
        pass

    def login(self, *a):
        pass

    def quit(self):
        raise smtplib.SMTPResponseException(421, b"bye")          # a failed goodbye changes nothing

    def send_message(self, msg):
        if not self.open:
            raise smtplib.SMTPServerDisconnected("please run connect() first")
        ray = msg["To"].split("@")[0].upper()
        what = Server.fail.get(ray) or [""]
        now = what.pop(0) if what else ""
        if now == "refused":
            raise smtplib.SMTPDataError(451, b"later")
        if now == "never":
            raise smtplib.SMTPRecipientsRefused({msg["To"]: (550, b"no such user")})
        Server.got.append(ray)
        if now == "lost_after":
            self.open = False
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")


@pytest.fixture
def morning(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOKTRON_MAIL_PASSWORD", "FAKE-test-only")
    monkeypatch.setattr(S.smtplib, "SMTP", Server)
    monkeypatch.setattr(send_morning, "ROOT", str(tmp_path))
    monkeypatch.setattr(send_morning.time, "sleep", lambda *_: None)
    Server.got, Server.fail = [], {}
    base, cfg = tmp_path / "base.xlsx", tmp_path / "config.yaml"
    cfg.write_text("company: {name: Demo}\nmail: {provider: smtp, smtp_host: mail.example.com, user: demo@example.com, "
                   f"mail_log: {tmp_path / 'out.jsonl'}}}\n", encoding="utf-8")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for n in ("Rays", "Tasks", "Run_log"):
        wb.create_sheet(n).append(["h"] * 10)
    today = datetime.date.today().isoformat()
    for r in RAYS:
        wb["Rays"].append([r, r, "Anna", f"{r.lower()}@example.com", "EN", "", "Yes"])
        wb["Tasks"].append([f"T-{r}", today, r, "Call the client", "plan", today, "New", None, None, None])
    wb.save(base)

    def go(**fail):
        Server.fail = fail
        monkeypatch.setattr(sys, "argv", ["send_morning.py", "--config", str(cfg), "--base", str(base), "--force"])
        send_morning.main()
        return {r[2]: r[6] for r in openpyxl.load_workbook(base)["Tasks"].iter_rows(min_row=2, values_only=True)}
    return go


def test_usual_morning(morning):
    assert set(morning().values()) == {"Sent"} and Server.got == list(RAYS)


def test_connection_lost_while_sending_gives_one_letter(morning, capsys):
    st = morning(L2=["lost_after"])
    assert sorted(Server.got) == sorted(RAYS)                       # L3 goes in a new connection, L2 not twice
    assert set(st.values()) == {"Sent"} and "it is not sent again" in capsys.readouterr().out
    morning()
    assert Server.got.count("L2") == 2                              # only a new run by a person sends again


def test_refused_letter_waits_and_the_others_go(morning):
    st = morning(L1=["refused"])
    assert Server.got == ["L2", "L3", "L1"] and set(st.values()) == {"Sent"}


def test_always_refused_letter_stays_new(morning):
    st = morning(L1=["refused"] * 9)
    assert Server.got == ["L2", "L3"] and st == {"L1": "New", "L2": "Sent", "L3": "Sent"}


def test_wrong_address_is_not_waited_for(morning, monkeypatch):
    def no_wait(*_):
        raise AssertionError("waited for an address that does not exist")
    monkeypatch.setattr(send_morning.time, "sleep", no_wait)
    st = morning(L1=["never"])
    assert Server.got == ["L2", "L3"] and st == {"L1": "New", "L2": "Sent", "L3": "Sent"}


def test_queue_of_a_person_does_not_repeat_an_unclear_letter(tmp_path, monkeypatch):
    import channels as C
    monkeypatch.setenv("FLOKTRON_MAIL_PASSWORD", "FAKE-test-only")
    monkeypatch.setattr(S.smtplib, "SMTP", Server)
    q = tmp_path / "queue.jsonl"
    monkeypatch.setattr(C, "paths", lambda cfg: {"queue": str(q)})
    monkeypatch.setattr(C, "people", lambda cfg: {"anna": {"email": "anna@example.com", "name": "Anna"}})
    monkeypatch.setattr(C, "letter_html", lambda *a: "<p>x</p>")
    cfg = {"mail": {"provider": "smtp", "smtp_host": "mail.example.com", "user": "demo@example.com",
                    "mail_log": str(tmp_path / "out.jsonl")}, "manager": "anna@example.com"}
    for what, letters, left in (("lost_after", 1, 0), ("refused", 0, 1)):
        q.write_text('{"person": "anna", "text": "Call the client"}\n', encoding="utf-8")
        Server.got, Server.fail = [], {"ANNA": [what]}
        C.flush_mail(cfg)
        assert len(Server.got) == letters and len(q.read_text(encoding="utf-8").splitlines()) == left


def test_real_smtp_library_tells_before_from_after(tmp_path, monkeypatch):
    """A small real server: it hangs up on MAIL FROM (nothing was delivered) or after the whole text (nobody can tell)."""
    import socketserver
    import threading
    from email.message import EmailMessage
    how, got = [], []

    class H(socketserver.StreamRequestHandler):
        def say(self, t):
            self.wfile.write(t.encode() + b"\r\n")

        def handle(self):
            self.say("220 demo")
            for raw in self.rfile:
                word = raw.decode().strip().upper()
                if word.startswith("MAIL") and how[0] == "early":
                    return
                if word.startswith("MAIL") and how[0] == "busy":      # refuses and hangs up: the second try finds no line
                    self.say("421 too many letters")
                    return
                if word == "DATA":
                    self.say("354 go on")
                    while self.rfile.readline() != b".\r\n":
                        pass
                    got.append(1)
                    if how[0] == "late":
                        return
                    if how[0] == "full":                                # refuses after the whole text and hangs up
                        self.say("421 try later")
                        return
                self.say("250 ok")

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("FLOKTRON_MAIL_PASSWORD", "FAKE-test-only")
    monkeypatch.setattr(S.smtplib.SMTP, "starttls", lambda self, **k: None)
    monkeypatch.setattr(S.smtplib.SMTP, "login", lambda self, *a: None)
    mail = {"provider": "smtp", "smtp_host": "127.0.0.1", "smtp_port": srv.server_address[1], "user": "demo@example.com",
            "mail_log": str(tmp_path / "out.jsonl")}

    def letter():
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = "Demo <alias@example.com>", "anna@example.com", "x"
        m.set_content("text")
        return m
    try:
        for name, error, delivered in (("early", S.LetterRefused, 0), ("busy", S.LetterRefused, 0), ("full", S.LetterRefused, 1), ("late", S.SendUnclear, 1),
                                       ("fine", None, 1)):
            how[:], got[:] = [name], []
            with S.Sender(mail, {"manager": "anna@example.com", "mail": mail}) as s:
                if error:
                    with pytest.raises(error):
                        s.send(letter())
                    with pytest.raises(S.MailError):
                        s.send(letter())
                else:
                    s.send(letter())
                    s.send(letter())
                    delivered = 2
            assert len(got) == delivered, name
    finally:
        srv.shutdown()
        srv.server_close()
