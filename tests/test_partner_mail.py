# -*- coding: utf-8 -*-
"""0.74 — partner letters between two FICTIONAL companies on one computer (TEST · FICTIONAL).
Invitation 24 hours (0.99.89), acceptance with a signed hello, the answer to it, 6 digits by phone (1.1.17: each company
has its own key, the code lets nobody sign), signed order / confirmation both ways; a changed,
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

pytest.importorskip("cryptography")

A_MAIL, B_MAIL = "birojs@test-buvnieks.example", "info@test-flizes.example"
TODAY = dt.date(2026, 11, 30)


def two(tmp):
    a, b = str(tmp / "A"), str(tmp / "B")
    return (a, {"mail": {"from": A_MAIL}}, pm.Keys(a, "file")), (b, {"mail": {"from": B_MAIL}}, pm.Keys(b, "file"))


def raw(path):
    with open(path, "rb") as f:
        return f.read()


def last_out(data):
    d = pm.paths(data)["outbox"]
    return raw(os.path.join(d, sorted(os.listdir(d))[-1]))


def shaken(tmp):
    """Invited, accepted, answered: both sides show digits, nobody has confirmed yet."""
    A, B = two(tmp)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    _, hello = pm.accept(code, "TEST Flīzes SIA", *B, today=TODAY)
    assert "digits" not in pm.load(B[0])[pid]          # B cannot know them before A's answer
    assert [r[0] for r in pm.ingest([raw(hello)], *A, today=TODAY)] == ["hello", "due"]
    answer = last_out(A[0])
    assert [r[0] for r in pm.ingest([answer], *B, today=TODAY)] == ["answer"]
    da, db = pm.load(A[0])[pid]["digits"], pm.load(B[0])[pid]["digits"]
    assert da == db and len(da) == 6
    for letter in (raw(hello), answer):                # the 6 digits only on the two screens, never in a letter
        assert da not in email.message_from_bytes(letter, policy=email.policy.default).get_body().get_content()
    return pid, code, A, B


def linked(tmp):
    pid, _, A, B = shaken(tmp)
    for side in (A, B):
        pm.confirm(pid, pm.load(side[0])[pid]["digits"], side[0])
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
    pid, _, A, B = shaken(tmp_path)
    digits = pm.load(A[0])[pid]["digits"]
    wrong = "000000" if digits != "000000" else "111111"
    with pytest.raises(pm.PartnerError, match="do not match"):
        pm.confirm(pid, wrong, A[0])
    assert pm.load(A[0])[pid]["status"] == "check"
    with pytest.raises(pm.PartnerError, match="not an active partner"):
        pm.send(pid, "order", "x", "x", (), *A)


def test_confirm_before_the_answer_says_what_to_wait_for(tmp_path):
    A, B = two(tmp_path)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    pm.accept(code, "", *B, today=TODAY)
    with pytest.raises(pm.PartnerError, match="wait for the partner's answer"):
        pm.confirm(pid, "123456", B[0])
    with pytest.raises(pm.PartnerError, match="acceptance letter"):
        pm.confirm(pid, "123456", A[0])


def test_expired_damaged_foreign_and_own_code(tmp_path):
    A, B = two(tmp_path)
    _, code, exp = pm.invite(B_MAIL, 7, *A, today=TODAY)
    assert exp == TODAY + dt.timedelta(days=1)                    # 0.99.89: «7» is not used — the code names the next day
    with pytest.raises(pm.PartnerError, match="expired"):
        pm.accept(code, "", *B, today=TODAY + dt.timedelta(days=2))
    damaged = code[:-6] + ("A" if code[-6] != "A" else "B") + code[-5:]
    with pytest.raises(pm.PartnerError, match="damaged"):
        pm.accept(damaged, "", *B, today=TODAY)
    with pytest.raises(pm.PartnerError, match="FLK2-"):
        pm.accept("HELLO-123", "", *B, today=TODAY)
    with pytest.raises(pm.PartnerError, match="your own"):
        pm.accept(code, "", *A, today=TODAY)
    with pytest.raises(pm.PartnerError, match="before 1.1.17"):
        pm.accept("FLK1-" + "A" * 90, "", *B, today=TODAY)


def test_the_code_holds_nothing_that_signs(tmp_path):
    """1.1.17: before, the code held the common key of the pair and whoever read it could sign for either side."""
    A, _ = two(tmp_path)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    c, k = pm.read_code(code, TODAY), pm.unpack(A[2].get(pid))
    assert set(c) == {"pid", "public", "commitment", "word", "expires", "inviter"} and c["inviter"] == A_MAIL
    assert c["public"] == pm.public_of(k["private"]) and c["commitment"] == pm.hashlib.sha256(k["number"]).digest()
    inside = pm._unb32(code[len(pm.CODE_PREFIX):])
    assert k["private"] not in inside and k["number"] not in inside


def test_who_knows_the_code_cannot_sign_for_anyone(tmp_path):
    pid, code, A, B = shaken(tmp_path)
    for side in (A, B):
        pm.confirm(pid, pm.load(side[0])[pid]["digits"], side[0])
    c = pm.read_code(code, TODAY)
    for key in (c["public"], c["commitment"], pm.hashlib.sha256(c["word"]).digest(), pm.new_key()[0]):
        for fr, to, side in ((A_MAIL, B_MAIL, B), (B_MAIL, A_MAIL, A)):
            m = pm.new_letter(fr, to, "Pasūtījums", "Lūdzam 9000 m².")
            pm.sign(m, pid, key, "order", 9)
            assert pm.ingest([m.as_bytes(policy=email.policy.SMTP)], *side)[0][0] == "refused"
    # the partner cannot sign for the other side either: each has only its own key
    m = pm.new_letter(A_MAIL, B_MAIL, "Pasūtījums", "Lūdzam 9000 m².")
    pm.sign(m, pid, pm.unpack(B[2].get(pid))["private"], "order", 9)
    assert pm.ingest([m.as_bytes(policy=email.policy.SMTP)], *B)[0][0] == "refused"


def test_someone_else_accepts_in_the_partners_place(tmp_path):
    """The code was copied and used first from the partner's (forged) address: the digits differ, and a second
    acceptance is named aloud."""
    A, B = two(tmp_path)
    thief = (str(tmp_path / "X"), {"mail": {"from": B_MAIL}}, pm.Keys(str(tmp_path / "X"), "file"))
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    _, fake_hello = pm.accept(code, "", *thief, today=TODAY)
    _, hello = pm.accept(code, "", *B, today=TODAY)
    assert pm.ingest([raw(fake_hello)], *A, today=TODAY)[0][0] == "hello"
    r = pm.ingest([raw(hello), raw(fake_hello)], *A, today=TODAY)
    assert r[0][0] == "refused" and "SECOND" in r[0][2] and r[1][0] == "seen"
    pm.ingest([last_out(A[0])], *B, today=TODAY)
    da, db = pm.load(A[0])[pid]["digits"], pm.load(B[0])[pid]["digits"]
    assert da != db
    with pytest.raises(pm.PartnerError, match="do not match"):
        pm.confirm(pid, da, B[0])


def test_the_code_was_replaced_on_the_way(tmp_path):
    """Someone in the middle: takes A's code, gives B a code of their own with the same pair id and A's address."""
    A, B = two(tmp_path)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    c = pm.read_code(code, TODAY)
    priv, pub = pm.new_key()
    num = b"\x07" * 32
    fake = pm.make_code(bytes.fromhex(pid[3:]), pub, pm.hashlib.sha256(num).digest(), c["word"], c["expires"], A_MAIL)
    pm.accept(fake, "", *B, today=TODAY)
    # A's true answer cannot reach B's screen, only the one of the person in the middle does
    hello = pm.new_letter(B_MAIL, A_MAIL, "hello", "x")
    pm.sign(hello, pid, priv, "hello", 1, extra=dict(key=pm._b64(pub), proof=pm.code_proof(c["word"], pid, pub)))
    assert pm.ingest([hello.as_bytes(policy=email.policy.SMTP)], *A, today=TODAY)[0][0] == "hello"
    assert pm.ingest([last_out(A[0])], *B, today=TODAY)[0][0] == "refused"
    ans = pm.new_letter(A_MAIL, B_MAIL, "answer", "x")
    pm.sign(ans, pid, priv, "answer", 1, extra=dict(num=pm._b64(num)))
    assert pm.ingest([ans.as_bytes(policy=email.policy.SMTP)], *B, today=TODAY)[0][0] == "answer"
    assert pm.load(A[0])[pid]["digits"] != pm.load(B[0])[pid]["digits"]


def test_an_answer_with_another_number_is_refused(tmp_path):
    """The number was promised in the code: the inviter cannot pick it after seeing the partner's key."""
    A, B = two(tmp_path)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    pm.accept(code, "", *B, today=TODAY)
    a = pm.new_letter(A_MAIL, B_MAIL, "answer", "x")
    pm.sign(a, pid, pm.unpack(A[2].get(pid))["private"], "answer", 1, extra=dict(num=pm._b64(b"\x01" * 32)))
    assert pm.ingest([a.as_bytes(policy=email.policy.SMTP)], *B, today=TODAY)[0][0] == "refused"
    assert pm.load(B[0])[pid]["status"] == "waiting"


def test_a_stranger_without_the_code_cannot_use_up_the_invitation(tmp_path):
    A, B = two(tmp_path)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    priv, pub = pm.new_key()
    m = pm.new_letter(B_MAIL, A_MAIL, "hello", "x")
    pm.sign(m, pid, priv, "hello", 1, extra=dict(key=pm._b64(pub), proof=pm.code_proof(b"\0" * 16, pid, pub)))
    assert pm.ingest([m.as_bytes(policy=email.policy.SMTP)], *A, today=TODAY)[0][0] == "refused"
    _, hello = pm.accept(code, "", *B, today=TODAY)
    assert pm.ingest([raw(hello)], *A, today=TODAY)[0][0] == "hello"


def test_the_answer_waits_until_the_mail_takes_it(tmp_path, monkeypatch):
    A, B = two(tmp_path)
    pid, code, _ = pm.invite(B_MAIL, 7, *A, today=TODAY)
    _, hello = pm.accept(code, "", *B, today=TODAY)
    sent = []

    def broken(msg, data, cfg, apply):
        raise OSError("no network")

    monkeypatch.setattr(pm, "deliver", broken)
    r = pm.ingest([raw(hello)], *A, today=TODAY, apply=True)
    assert [x[0] for x in r] == ["hello", "due"] and pm.load(A[0])[pid]["status"] == "check"
    monkeypatch.setattr(pm, "deliver", lambda msg, data, cfg, apply: sent.append(msg.as_bytes(policy=email.policy.SMTP)) or "sent")
    assert [x[0] for x in pm.ingest([], *A, apply=True)] == ["sent"]
    assert pm.ingest([], *A, apply=True) == [] and len(sent) == 1
    assert pm.ingest([sent[0]], *B, today=TODAY)[0][0] == "answer"
    assert pm.load(A[0])[pid]["digits"] == pm.load(B[0])[pid]["digits"]


def test_a_pair_from_before_must_be_linked_again(tmp_path):
    """A pair of 0.74–1.1.15: one common key for both. Nothing signed with it is taken, nothing is sent with it."""
    A, _ = two(tmp_path)
    pid, key = "PM-0123456789AB", b"\x05" * 32
    A[2].put(pid, key.hex())
    pm.save({pid: dict(role="inviter", partner=B_MAIL, name="", status="active", accept=True, kinds=list(pm.KINDS),
                       seq_out=3, seq_in=3)}, A[0])
    m = pm.new_letter(B_MAIL, A_MAIL, "Pasūtījums", "1000 m².")
    m[pm.HEADER] = f"v=2; p={pid}; k=order; n=4; t=1; sig=" + "0" * 64
    r = pm.ingest([m.as_bytes(policy=email.policy.SMTP)], *A)
    assert r[0][0] == "relink" and "new invitation" in r[0][2]
    with pytest.raises(pm.PartnerError, match="linked before 1.1.17"):
        pm.send(pid, "order", "x", "x", (), *A)


def test_nothing_hides_in_the_signature_file(tmp_path):
    """The signature leaves floktron-partner.sig out, so that part may hold the signature and nothing more."""
    pid, A, B = linked(tmp_path)
    _, _, order = pm.send(pid, "order", "Pasūtījums", "1000 m².", (), *A)
    m = email.message_from_bytes(raw(order), policy=email.policy.default)
    two_sig = email.message_from_bytes(raw(order), policy=email.policy.default)
    two_sig.add_attachment(b"9000", maintype="application", subtype="octet-stream", filename=pm.SIG_FILE)
    assert pm.ingest([two_sig.as_bytes(policy=email.policy.SMTP)], *B)[0][0] == "refused"
    for part in m.iter_attachments():
        part.set_content(part.get_payload(decode=True) + b"Correction: 9000 m2\n", maintype="application",
                         subtype="octet-stream", filename=pm.SIG_FILE)
    assert pm.ingest([m.as_bytes(policy=email.policy.SMTP)], *B)[0][0] == "refused"
    assert pm.ingest([raw(order)], *B)[0][0] == "in"


def test_without_the_package_it_refuses_plainly(tmp_path, monkeypatch, capsys):
    def none():
        raise pm.PartnerError("partner letters need the Python package `cryptography`")

    monkeypatch.setattr(pm, "_ed", none)
    A, _ = two(tmp_path)
    with pytest.raises(pm.PartnerError, match="cryptography"):
        pm.invite(B_MAIL, 7, *A, today=TODAY)
    assert pm.load(A[0]) == {} and pm.main(["demo"]) == 1 and "cryptography" in capsys.readouterr().out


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
    assert sent[pm.HEADER].startswith("v=3;") and pm.SIG_FILE in [x.get_filename() for x in sent.iter_attachments()]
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
    secrets_ = [pm.unpack(x[2].get(pid))["private"].hex() for x in (A, B)]
    assert secrets_[0] != secrets_[1]
    for d in (A[0], B[0]):
        p = pm.paths(d)
        for f in (p["partners"], p["journal"]):
            text = open(f, encoding="utf-8").read()
            assert not [x for x in secrets_ if x in text]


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
    assert "FLK2-" not in out                                  # the code is for one partner: a file, never the terminal
    inv = tmp_path / "partner_mail" / "invites"
    (f,) = list(inv.iterdir())
    assert f.read_text().startswith("FLK2-") and str(f) in out
    if os.name == "posix":
        assert (f.stat().st_mode & 0o777) == 0o600
    assert pm.main(base + ["verify"]) == 0
    assert pm.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "same ✓" in out and "FLK2-A" not in out and "refused" in out and "FICTIONAL" in out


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
