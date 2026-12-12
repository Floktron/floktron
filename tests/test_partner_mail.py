# -*- coding: utf-8 -*-
"""0.74 — partner letters between two FICTIONAL companies on one computer (TEST · FICTIONAL).
Invitation 24 hours (0.99.89), acceptance with a signed hello, 6 digits by phone, signed order / confirmation both ways; a changed,
forged, replayed or foreign letter is refused; per-partner kinds, pause and off; the journal finds a changed line or a
changed archived letter; off by default."""
import datetime as dt
import email
import email.policy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import partner_mail as pm  # noqa: E402

A_MAIL, B_MAIL = "birojs@test-buvnieks.example", "info@test-flizes.example"
TODAY = dt.date(2026, 11, 30)


def two(tmp):
    a, b = str(tmp / "A"), str(tmp / "B")
    return (a, {"mail": {"from": A_MAIL}}, pm.Keys(a, "file")), (b, {"mail": {"from": B_MAIL}}, pm.Keys(b, "file"))


def raw(path):
    with open(path, "rb") as f:
        return f.read()


def linked(tmp):
    A, B = two(tmp)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    _, digits, hello = pm.accept(code, "TEST Flīzes SIA", *B, today=TODAY)
    body = email.message_from_bytes(raw(hello), policy=email.policy.default).get_body().get_content()
    assert digits not in body                         # the 6 digits only on the two screens, never in a letter
    res = pm.ingest([raw(hello)], *A, today=TODAY)
    assert res[0][0] == "hello"
    assert pm.load(A[0])[pid]["digits"] == digits
    pm.confirm(pid, digits, A[0])
    pm.confirm(pid, digits, B[0])
    return pid, A, B


def test_invite_accept_confirm_and_letters_both_ways(tmp_path):
    pid, A, B = linked(tmp_path)
    _, _, order = pm.send(pid, "order", "Pasūtījums: flīzes 1000 m²", "Lūdzam piegādāt 1000 m².", (), *A)
    r = pm.ingest([raw(order)], *B)
    assert r[0][0] == "in" and "order" in r[0][2]
    _, _, conf = pm.send(pid, "confirm", "Apstiprinām", "Apstiprinām pasūtījumu.", (), *B)
    assert pm.ingest([raw(conf)], *A)[0][0] == "in"
    for d in (A[0], B[0]):
        ok, msg = pm.verify(d)
        assert ok, msg
        kinds = [x.get("kind") for x in pm.read_journal(d) if x["what"] in ("in", "out")]
        assert kinds == ["order", "confirm"]
    # the same letter kept on both sides, byte for byte
    ja = [x["sha256"] for x in pm.read_journal(A[0]) if x.get("kind") == "order"]
    jb = [x["sha256"] for x in pm.read_journal(B[0]) if x.get("kind") == "order"]
    assert ja == jb


def test_letter_with_attachment_and_lf_line_endings(tmp_path):
    pid, A, B = linked(tmp_path)
    att = tmp_path / "tame.pdf"
    att.write_bytes(b"%PDF-1.4 TEST FICTIONAL")
    _, _, order = pm.send(pid, "order", "Tāme", "Pielikumā tāme.", (str(att),), *A)
    stored_lf = raw(order).replace(b"\r\n", b"\n")      # a mailbox or a file may keep LF only
    assert pm.ingest([stored_lf], *B)[0][0] == "in"


def test_wrong_digits_do_not_confirm(tmp_path):
    A, B = two(tmp_path)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    _, digits, hello = pm.accept(code, "", *B, today=TODAY)
    pm.ingest([raw(hello)], *A, today=TODAY)
    wrong = "000000" if digits != "000000" else "111111"
    with pytest.raises(pm.PartnerError, match="do not match"):
        pm.confirm(pid, wrong, A[0])
    assert pm.load(A[0])[pid]["status"] == "check"
    with pytest.raises(pm.PartnerError, match="not an active partner"):
        pm.send(pid, "order", "x", "x", (), *A)


def test_expired_damaged_foreign_and_own_code(tmp_path):
    A, B = two(tmp_path)
    _, code, exp = pm.invite(B_MAIL, 7, *A, today=TODAY)
    assert exp == TODAY + dt.timedelta(days=1)                    # 0.99.89: «7» is not used — the code names the next day
    with pytest.raises(pm.PartnerError, match="expired"):
        pm.accept(code, "", *B, today=TODAY + dt.timedelta(days=2))
    damaged = code[:-6] + ("A" if code[-6] != "A" else "B") + code[-5:]
    with pytest.raises(pm.PartnerError, match="damaged"):
        pm.accept(damaged, "", *B, today=TODAY)
    with pytest.raises(pm.PartnerError, match="FLK1-"):
        pm.accept("HELLO-123", "", *B, today=TODAY)
    with pytest.raises(pm.PartnerError, match="your own"):
        pm.accept(code, "", *A, today=TODAY)
    # the code holds the inviter's address and the secret — nothing else
    c = pm.read_code(code, TODAY)
    assert c["inviter"] == A_MAIL and len(c["secret"]) == 32


def test_code_used_twice_is_refused(tmp_path):
    A, B = two(tmp_path)
    _, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    pm.accept(code, "", *B, today=TODAY)
    with pytest.raises(pm.PartnerError, match="already used"):
        pm.accept(code, "", *B, today=TODAY)


def test_changed_forged_replayed_and_foreign_letters(tmp_path):
    pid, A, B = linked(tmp_path)
    _, _, order = pm.send(pid, "order", "Pasūtījums 1000", "Lūdzam 1000 m².", (), *A)
    good = raw(order)
    msg = email.message_from_bytes(good, policy=email.policy.default)
    # 1) the text changed on the way
    changed = email.message_from_bytes(good, policy=email.policy.default)
    changed.get_body().set_content("Lūdzam 9000 m².")
    assert pm.ingest([changed.as_bytes(policy=email.policy.SMTP)], *B)[0][0] == "refused"
    # 2) the subject changed
    assert pm.ingest([good.replace(b"Pas", b"Xas", 1)], *B)[0][0] == "refused"
    # 3) a signature made with a wrong key
    fake = pm.new_letter(A_MAIL, B_MAIL, "Pasūtījums", "Lūdzam 5000 m².")
    pm.sign(fake, pid, b"\x00" * 32, "order", 7)
    assert pm.ingest([fake.as_bytes(policy=email.policy.SMTP)], *B)[0][0] == "refused"
    # 4) the right letter is taken once; the same letter again is «seen»
    assert pm.ingest([good], *B)[0][0] == "in"
    assert pm.ingest([good], *B)[0][0] == "seen"
    # 5) from another address with the partner's header
    other = good.replace(A_MAIL.encode(), b"birojs@cits.example")
    assert pm.ingest([other], *B)[0][0] == "refused"
    refused = [x for x in pm.read_journal(B[0]) if x["what"] == "refused"]
    assert {x["why"] for x in refused} == {"signature", "address"}
    # an unknown pair is ignored, a letter without the header is not looked at at all
    stranger = pm.new_letter("x@y.example", B_MAIL, "s", "b")
    stranger[pm.HEADER] = "v=1; p=PM-000000000000; k=order; n=1; sig=00"
    assert pm.ingest([stranger.as_bytes()], *B)[0][0] == "unknown"
    assert pm.ingest([pm.new_letter("x@y.example", B_MAIL, "s", "b").as_bytes()], *B) == []


def proton_like(good, body=None):
    """A letter as one mail service delivered it on 01.12.2026: the X-FLOKTRON-Partner header dropped, the Date
    rewritten (another zone, seconds later), the text re-encoded as quoted-printable with one more empty line."""
    m = email.message_from_bytes(good, policy=email.policy.default)
    del m[pm.HEADER]
    del m["Date"]
    m["Date"] = "Tue, 01 Dec 2026 13:53:49 +0000"
    m["X-Pm-Message-ID"] = "abc"
    text = m.get_body()
    text.set_content((body or text.get_content()) + "\r\n", cte="quoted-printable")
    return m.as_bytes(policy=email.policy.SMTP)


def test_signature_survives_a_mail_service_that_drops_headers(tmp_path):
    pid, A, B = linked(tmp_path)
    att = tmp_path / "plans.pdf"
    att.write_bytes(b"%PDF-1.4 plans")
    _, _, order = pm.send(pid, "order", "Pasūtījums: flīzes 1000 m²", "Заказ: плитка 1000 м².\n\n— A", (str(att),), *A)
    good = raw(order)
    sent = email.message_from_bytes(good, policy=email.policy.default)
    assert sent[pm.HEADER].startswith("v=2;") and pm.SIG_FILE in [x.get_filename() for x in sent.iter_attachments()]
    # the same letter with a changed text and no header: the signature in the attachment does not match
    assert pm.ingest([proton_like(good, "Заказ: плитка 9000 м².\n\n— A")], *B)[0][0] == "refused"
    # an attachment slipped in on the way
    extra = email.message_from_bytes(proton_like(good), policy=email.policy.default)
    extra.add_attachment(b"x", maintype="application", subtype="octet-stream", filename="more.bin")
    assert pm.ingest([extra.as_bytes(policy=email.policy.SMTP)], *B)[0][0] == "refused"
    # header dropped, date and encoding rewritten, text and attachments whole → taken
    res = pm.ingest([proton_like(good)], *B)
    assert res[0][0] == "in", res
    assert pm.verify(B[0])[0]


def test_letter_from_a_partner_without_any_signature_is_named(tmp_path):
    pid, A, B = linked(tmp_path)
    _, _, order = pm.send(pid, "order", "Pasūtījums", "1000 m².", (), *A)
    bare = pm.new_letter(A_MAIL, B_MAIL, "Pasūtījums", "1000 m².")
    res = pm.ingest([bare.as_bytes(policy=email.policy.SMTP)], *B)
    assert [r[0] for r in res] == ["plain"] and pid in res[0][2] and "without a FLOKTRON signature" in res[0][2]
    assert not [x for x in pm.read_journal(B[0]) if x["what"] == "in"]
    assert pm.ingest([raw(order)], *B)[0][0] == "in"


def test_own_sent_copy_in_the_mailbox_is_not_a_partner_letter(tmp_path):
    """«All Mail» holds our own sent letters too. Seen in the live test of 02.12.2026: the sender's FLOKTRON read its
    own order back and wrote «refused: address» into the journal."""
    pid, A, B = linked(tmp_path)
    _, _, order = pm.send(pid, "order", "Pasūtījums", "1000 m².", (), *A)
    before = len(pm.read_journal(A[0]))
    assert pm.ingest([raw(order)], *A) == []
    assert len(pm.read_journal(A[0])) == before
    assert pm.ingest([raw(order)], *B)[0][0] == "in"


def test_letters_signed_the_old_way_are_still_read(tmp_path):
    pid, A, B = linked(tmp_path)
    old = pm.new_letter(A_MAIL, B_MAIL, "Pasūtījums", "1000 m².")
    key = pm.pair_key(bytes.fromhex(A[2].get(pid)))
    wire = email.message_from_bytes(old.as_bytes(policy=email.policy.SMTP), policy=email.policy.default)
    sig = pm.hmac.new(key, pm.canonical(wire, pid, "order", 2, "1"), pm.hashlib.sha256).hexdigest()
    old[pm.HEADER] = f"v=1; p={pid}; k=order; n=2; sig={sig}"
    assert pm.ingest([old.as_bytes(policy=email.policy.SMTP)], *B)[0][0] == "in"


def test_kinds_pause_and_off(tmp_path):
    pid, A, B = linked(tmp_path)
    pm.set_partner(pid, B[0], kinds=["order"])
    _, _, offer = pm.send(pid, "offer", "Piedāvājums", "Cena 10 EUR.", (), *A)
    assert pm.ingest([raw(offer)], *B)[0][0] == "skipped"
    pm.set_partner(pid, B[0], state="pause")
    _, _, order = pm.send(pid, "order", "Pasūtījums", "1000 m².", (), *A)
    assert pm.ingest([raw(order)], *B)[0][0] == "held"
    with pytest.raises(pm.PartnerError):
        pm.send(pid, "confirm", "x", "x", (), *B)
    pm.set_partner(pid, B[0], state="resume")
    assert pm.ingest([raw(order)], *B)[0][0] == "in"
    pm.set_partner(pid, B[0], state="off")
    _, _, order2 = pm.send(pid, "order", "Pasūtījums 2", "2000 m².", (), *A)
    assert pm.ingest([raw(order2)], *B)[0][0] == "held"
    with pytest.raises(pm.PartnerError, match="unknown kind"):
        pm.set_partner(pid, B[0], kinds=["invoice"])


def test_journal_finds_a_changed_line_and_a_changed_letter(tmp_path):
    pid, A, B = linked(tmp_path)
    pm.send(pid, "order", "Pasūtījums", "1000 m².", (), *A)
    ok, _ = pm.verify(A[0])
    assert ok
    jp = pm.paths(A[0])["journal"]
    lines = open(jp, encoding="utf-8").read().splitlines()
    rec = json.loads(lines[-1])
    arch = os.path.join(pm.paths(A[0])["dir"], rec["file"])
    with open(arch, "ab") as f:
        f.write(b"x")
    ok, msg = pm.verify(A[0])
    assert not ok and "was changed" in msg
    rec["subject"] = "Pasūtījums 9000"
    lines[-1] = json.dumps(rec, ensure_ascii=False, sort_keys=True)
    open(jp, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    ok, msg = pm.verify(A[0])
    assert not ok and "changed after it was written" in msg
    del lines[1]
    open(jp, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    ok, msg = pm.verify(A[0])
    assert not ok and "removed or changed" in msg


def test_secret_never_in_partners_file_or_journal(tmp_path):
    pid, A, B = linked(tmp_path)
    secret = A[2].get(pid)
    for d in (A[0], B[0]):
        p = pm.paths(d)
        for f in (p["partners"], p["journal"]):
            assert secret not in open(f, encoding="utf-8").read()


def test_off_by_default_and_demo(tmp_path, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("mail:\n  from: %s\n" % A_MAIL, encoding="utf-8")
    base = ["--config", str(cfg), "--data", str(tmp_path)]
    assert pm.main(base + ["invite", "--email", B_MAIL]) == 2
    assert "off" in capsys.readouterr().out
    assert pm.main(base + ["list"]) == 0
    cfg.write_text("mail:\n  from: %s\npartner_mail:\n  enabled: true\n  key_store: file\n" % A_MAIL, encoding="utf-8")
    assert pm.main(base + ["invite", "--email", B_MAIL]) == 0
    out = capsys.readouterr().out
    assert "FLK1-" not in out                                  # the code holds the secret: a file, never the terminal
    inv = tmp_path / "partner_mail" / "invites"
    (f,) = list(inv.iterdir())
    assert f.read_text().startswith("FLK1-") and str(f) in out
    if os.name == "posix":
        assert (f.stat().st_mode & 0o777) == 0o600
    assert pm.main(base + ["verify"]) == 0
    assert pm.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "same ✓" in out and "FLK1-A" not in out and "refused" in out and "FICTIONAL" in out


def test_example_config_has_it_off():
    with open(os.path.join(ROOT, "config", "config.example.yaml"), encoding="utf-8") as f:
        text = f.read()
    assert "partner_mail:" in text
    import yaml
    assert yaml.safe_load(text)["partner_mail"]["enabled"] is False


def test_apply_goes_through_the_mail_gate_with_the_partner_approved(tmp_path, monkeypatch):
    """0.66 mail gate: a partner letter is sent through mail/send.py, with only the partner's address approved."""
    import mail.send as ms
    seen = {}

    class FakeSender:
        def __init__(self, mail_cfg, cfg=None, base=None, log=None):
            seen["cfg"] = cfg

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def send(self, msg, approved=()):
            seen["to"], seen["approved"] = msg["To"], list(approved)

    monkeypatch.setattr(ms, "Sender", FakeSender)
    pid, A, B = linked(tmp_path)
    _, _, where = pm.send(pid, "order", "Pasūtījums", "1000 m².", (), *A, apply=True)
    assert where == "sent" and seen["to"] == B_MAIL and seen["approved"] == [B_MAIL]
    assert seen["cfg"] is A[1]
