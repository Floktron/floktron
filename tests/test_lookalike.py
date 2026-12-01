# -*- coding: utf-8 -*-
"""0.68: look-alike letters, invisible characters and hidden links (scripts/lookalike.py) — one test per trick.
TEST · FICTIONAL: made-up firms, addresses at example.com / example.org, the made-up account LV00TEST…"""
import email
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import lookalike as LK  # noqa: E402
import invoices as INV  # noqa: E402
import collect_replies as CR  # noqa: E402
import channels_web as CW  # noqa: E402
import mail_watch as MW  # noqa: E402
import notes as NT  # noqa: E402
from mail import send as S  # noqa: E402

CYR_E, CYR_I, RLO, ZW = "е", "і", "‮", "​"


# ------------------------------------------------------------------ the module itself
def test_invisible_characters_are_removed_and_emoji_stay():
    assert LK.clean(f"in{ZW}voice{RLO}fdp.exe") == "invoicefdp.exe"
    assert LK.hidden_chars(f"a{ZW}b") and not LK.hidden_chars("plain text\nsecond line ❤️")
    assert LK.clean("👨‍👩 ❤️") == "👨‍👩 ❤️"            # a family and a red heart are not a trick
    assert LK.clean("x‍y") == "xy"
    assert LK.trick_chars(f"in{ZW}voice") and LK.trick_chars(f"file {RLO}fdp.exe")
    assert not LK.trick_chars(f"TEST news {ZW}{ZW} ͏ {ZW} padding of a newsletter, soft­hyphen")


def test_a_word_in_two_alphabets_is_seen_and_two_words_are_not():
    assert LK.mixed(f"D{CYR_E}mo Druka") == f"D{CYR_E}mo"
    assert LK.mixed("SIA Ромашка TEST") == ""


@pytest.mark.parametrize("fake,real", [
    (f"anna@f{CYR_I}rma.example.com", "anna@firma.example.com"),      # a Cyrillic letter
    ("anna@firrna.example.com", "anna@firma.example.com"),            # rn = m
    ("b0ss@example.com", "boss@example.com"),                         # 0 = o
    ("pau1@example.com", "paul@example.com"),                         # 1 = l
    (f"D{CYR_E}mo Druka", "Demo Druka"),
])
def test_looks_like_a_known_one(fake, real):
    assert LK.looks_like(fake, ["other@example.org", real]) == real


@pytest.mark.parametrize("same", ["DEMO DRUKA", "Demo-Druka", "Dēmo Druka", " demo  druka ", "Demo Druka."])
def test_the_same_text_in_another_spelling_is_not_a_look_alike(same):
    assert LK.looks_like(same, ["Demo Druka"]) == ""


def test_a_look_alike_never_equals_the_real_one_for_the_program():
    assert LK.name_key(f"D{CYR_E}mo Druka") != LK.name_key("Demo Druka")


def test_host_in_another_alphabet_or_in_technical_form():
    assert LK.host_warning(f"g{CYR_I}thub.example.com") == "mixed alphabets"
    assert LK.host_warning("xn--gthub-n2e.example.com").startswith("technical form")
    assert LK.host_warning("github.example.com") == ""
    assert LK.host_ascii(f"g{CYR_I}thub.example.com").startswith("xn--")


@pytest.mark.parametrize("text,link", [
    ("github com / floktron / floktron", "github.com/floktron/floktron"),     # the case that started it
    ("write to demo [.] example [.] com", "demo.example.com"),
    ("demo(dot)example(dot)com/pay", "demo.example.com"),
    ("demo-shop punkts lv", "demo-shop.lv"),
    ("сайт demo-shop точка com", "demo-shop.com"),
    ("demo-shop . com", "demo-shop.com"),
    ("hxxp://demo.example.com/a", "http://demo.example.com/a"),
    ("https : // demo.example.com", "https://demo.example.com"),
])
def test_a_hidden_link_is_recognised(text, link):
    assert LK.hidden_links(text) == [link]


@pytest.mark.parametrize("text", [
    "see https://demo.example.com/x and demo.example.com", "Sveiki. es gribu pasūtīt", "Paldies. no rīta atbildēšu",
    "Darbs pabeigts. Info sekos rīt", "the point it makes", "punkts no saraksta", "cena 5 . 20 EUR", "v. 2.0 test / prod",
    "anna@example.com", "I com / go", "rēķins nr. 12 net summa",
])
def test_ordinary_text_is_not_a_hidden_link(text):
    assert LK.hidden_links(text) == []


def test_encoded_text_is_marked_never_decoded():
    assert LK.encoded_blob("aGVsbG8gd29ybGQgdGhpcyBpcyBhIGxvbmcgVEVTVCBzdHJpbmcgMTIzNDU2Nzg5MA==")
    assert not LK.encoded_blob("an ordinary sentence with https://demo.example.com/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
    src = open(os.path.join(ROOT, "scripts", "lookalike.py"), encoding="utf-8").read()
    assert "b64decode" not in src and "import base64" not in src


@pytest.mark.parametrize("header,addr", [
    ("TEST Anna <anna@example.com>", "anna@example.com"),
    ('"Berzina, Anna" <anna@example.com>', "anna@example.com"),
    ('"anna@example.com" <evil@example.org>', "evil@example.org"),       # the name is not the address
    ("anna@example.com, evil@example.org", ""),                          # two addresses: none counts
    ("anna@example.com <evil@example.org>", ""),
    ("TEST Anna <anna@example.com>, ", ""),
    ("", ""),
])
def test_strict_from_is_one_address_on_every_python(header, addr):
    assert LK.one_address(header) == addr


def test_two_from_headers_do_not_count():
    assert LK.one_address(["anna@example.com", "evil@example.org"]) == ""


def test_only_a_clear_fail_of_the_mail_server_counts():
    def m(h):
        return email.message_from_string(f"Authentication-Results: mx.example.com; {h}\nFrom: a@example.com\n\nx")
    assert LK.sender_failed(m("dkim=pass; spf=pass; dmarc=fail (p=NONE)"))
    assert LK.sender_failed(m("spf=fail smtp.mailfrom=example.org"))
    assert not LK.sender_failed(m("dkim=pass; spf=pass; dmarc=pass"))
    assert not LK.sender_failed(m("spf=softfail; dmarc=none"))
    assert not LK.sender_failed(email.message_from_string("From: a@example.com\n\nx"))


# ------------------------------------------------------------------ the supplier white list (the bug of 0.58–0.66)
def test_two_firms_not_in_latin_letters_no_longer_share_one_record(tmp_path):
    a, b = {"supplier": "ООО Ромашка TEST", "reg": ""}, {"supplier": "ЗАО Лютик TEST", "reg": ""}
    assert INV.payee_key(a) != INV.payee_key(b)
    assert INV.payee_key(a) != "NAME:" and INV.payee_key({"supplier": "Δοκιμή ΑΕ", "reg": ""}) != "NAME:"
    assert INV.payee_name("ООО Ромашка TEST") == "РОМАШКАTEST"            # the legal form does not count in any alphabet
    payees = {}
    for x in (a, b):
        k, e = INV.find_payee(payees, x)
        assert e is None
        payees[k] = {"supplier": x["supplier"], "ibans": []}
    assert len(payees) == 2


def test_latin_names_keep_their_old_keys():
    assert INV.payee_key({"supplier": "Demo Druka, SIA", "reg": ""}) == "NAME:DEMODRUKASIA"
    assert INV.payee_key({"supplier": "Dēmo Drūka", "reg": ""}) == "NAME:DEMODRUKA"
    assert INV.payee_key({"supplier": "x", "reg": "LV 4000 0000 000"}) == "LV40000000000"
    assert INV.payee_name('SIA "Demo Druka" LV00TEST0000000000001') == "DEMODRUKA"


def test_an_old_mixed_record_loses_its_trust(tmp_path):
    p = tmp_path / "payees.json"
    p.write_text(json.dumps({"NAME:": {"supplier": "ЗАО Лютик TEST", "ibans": ["LV00TEST0000000000001"], "trusted": True},
                             "LV40000000000": {"supplier": "Demo Druka", "ibans": [], "trusted": True}}), encoding="utf-8")
    d = INV.load_payees(str(p))
    assert "NAME:" not in d and d["LV40000000000"]["trusted"] is True
    e = d[INV.payee_key({"supplier": "ЗАО Лютик TEST", "reg": ""})]
    assert not e.get("trusted") and e["ibans"] == []


def test_a_supplier_name_with_a_letter_of_another_alphabet_is_never_trusted_and_is_said():
    payees = {"LV40000000000": {"supplier": "Demo Druka", "ibans": [], "trusted": True}}
    e, why, hint = INV.trusted_payee(payees, {"supplier": f"D{CYR_E}mo Druka", "reg": "", "iban": ""})
    assert e is None and "look-alike letters" in hint and "Demo Druka" in hint
    e, why, hint = INV.trusted_payee(payees, {"supplier": "Demo Druka", "reg": "LV40000000000", "iban": ""})
    assert e is not None and why == "reg"


def test_document_numbers_in_other_letters_are_different_documents():
    assert INV.doc_key("LV40000000000", "invoice", "СЧ-118") != INV.doc_key("LV40000000000", "invoice", "ТН-118")
    assert INV.doc_key("LV40000000000", "invoice", "PR-2026/118") == INV.doc_key("LV40000000000", "invoice", "pr 2026 118")


def test_the_account_checks_stay_as_they_were():
    good = "LV80BANK0000435195001"
    assert INV.iban_ok(good) and INV.iban_ok("LV80 BANK 0000 4351 9500 1")
    assert not INV.iban_ok(good.replace("B", "В", 1))                     # a Cyrillic «В»
    assert not INV.iban_ok(good[:-3] + "OO1")                             # the letter O for a zero


# ------------------------------------------------------------------ replies to tasks
def _reply(frm, extra=""):
    raw = (f"From: {frm}\nTo: demo@example.com\nSubject: Re: FLOKTRON#20261201-L1 T:T002 + done\n"
           f"Date: Tue, 01 Dec 2026 10:00:00 +0200\nMessage-ID: <t1@example.com>\n{extra}\nok").encode()
    return CR.parse(raw, ["demo@example.com"])


def test_a_reply_with_two_senders_or_a_forged_one_has_no_address():
    assert _reply("TEST Anna <anna@example.com>")["addr"] == "anna@example.com"
    assert _reply("anna@example.com, evil@example.org")["addr"] == ""
    r = _reply("TEST Anna <anna@example.com>", "Authentication-Results: mx.example.com; dmarc=fail\n")
    assert r["forged"] and r["addr"] == ""


# ------------------------------------------------------------------ the page on the phone
def test_a_look_alike_host_is_never_a_button():
    h = CW.rich(f"1. News https://g{CYR_I}thub.example.com/x and https://github.example.com/y", "en")
    assert h.count("<a ") == 1 and "github.example.com ↗" in h
    assert "⚠ xn--" in h and "not a button" in h and f"g{CYR_I}thub" not in h
    assert "<a " not in CW.rich("https://xn--gthub-n2e.example.com/x")


def test_direction_marks_do_not_reach_the_page_and_a_hidden_link_is_marked():
    h = CW.rich(f"file {RLO}fdp.exe\ngo to github com / floktron / floktron", "ru")
    assert RLO not in h and "<a " not in h and "⚠" in h and "не открывайте" in h
    assert "⚠" not in CW.rich("an ordinary line with https://github.example.com/x")


def test_the_name_before_the_at_sign_still_shows_the_real_host():
    assert "evil.example.org ↗" in CW.rich("https://github.example.com@evil.example.org/a")


# ------------------------------------------------------------------ incoming mail and notes
def test_incoming_mail_gets_marks_for_a_person():
    odd = MW.odd_text("TEST offer", f"pay here: demo-shop [.] com\nhid{ZW}den")
    assert any("hidden link" in x for x in odd) and any("invisible" in x for x in odd)
    assert MW.odd_text("TEST offer", "an ordinary letter, see https://demo.example.com") == []
    assert "looks like anna@example.com" in MW.odd_sender("anna@exarnple.com", {"anna@example.com"})
    assert MW.odd_sender("anna@example.com", {"anna@example.com"}) == ""
    assert MW.odd_sender("new@example.org", {"anna@example.com"}) == ""


def test_a_note_keeps_no_invisible_characters():
    assert NT._short(f"call{ZW} Anna{RLO}\r\nsecond", 100) == "call Anna\nsecond"


# ------------------------------------------------------------------ the mail gate
def test_gate_check_warns_about_entered_look_alikes(tmp_path):
    cfg = {"mail": {"user": "demo@example.com", "manager_address": "boss@example.com"},
           "channels": {"people": {"a": {"email": "anna@example.com"}, "b": {"email": "anna@exarnple.com"},
                                   "c": {"email": "kim@xn--exmple-cua.com"}}}}
    lines = "\n".join(S.check(cfg, None, log=str(tmp_path / "j.jsonl"))[1])
    assert "anna@exarnple.com: looks like anna@example.com" in lines and "xn--" in lines
    clean = {"mail": {"user": "demo@example.com", "manager_address": "boss@example.com"}}
    assert "letter by letter" not in "\n".join(S.check(clean, None, log=str(tmp_path / "j.jsonl"))[1])


def test_the_gate_still_refuses_an_address_in_another_alphabet():
    assert not S.valid(f"anna@f{CYR_I}rma.example.com") and S.valid("anna@firma.example.com")


# ------------------------------------------------------------------ the rule for the assistant
def test_the_rule_names_encoded_and_broken_text():
    a = open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8").read()
    assert "base64" in a and "QR" in a and "never decode" in a.lower()
