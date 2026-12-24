# -*- coding: utf-8 -*-
"""1.1.15: a sign-in is tied to a key of the browser. A cookie copied to another device stops at the first proof.
TEST · FICTIONAL — fictional people, no network; the «browser key» is made here with the cryptography package."""
import hashlib
import os
import re
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import channels as C  # noqa: E402
import passkey as PK  # noqa: E402

ec = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ec")
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature  # noqa: E402


class H:
    def __init__(self, cookie="", outside=True):
        self.headers = {"Cookie": cookie}
        if outside:
            self.headers["Cf-Connecting-Ip"] = "192.0.2.10"


class Browser:
    """The part of a browser that matters here: a P-256 key that signs, and its public half."""
    def __init__(self):
        self.k = ec.generate_private_key(ec.SECP256R1())
        self.pub = PK.b64u(self.k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

    def sign(self, data):
        r, s = decode_dss_signature(self.k.sign(data, ec.ECDSA(hashes.SHA256())))
        return PK.b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))


def mk(tmp_path, **pk):
    cfg = {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
           "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
           "channels": {"enabled": True, "web": {"public_url": "https://tasks.fictional.example", "passkey": pk},
                        "people": {"site1": {"name": "Jānis TEST (fictional)", "channel": "web"}}}}
    p = PK.Passkeys(cfg)
    p.sent = []
    p.say = lambda text, buttons=None: p.sent.append((text, buttons))
    st = p.load()
    st["creds"]["site1"] = [{"id": "k-site1", "x": "0x1", "y": "0x2", "count": 0, "at": "20.12.2026 18:00", "dev": "TEST", "ts": int(time.time())}]
    p.save(st)
    return p, C.people(cfg)["site1"]


def ck(set_cookie):
    return set_cookie.split(";")[0]


def signed_in(p, u, b):
    kid = p.bind_add(u["id"], b.pub, "LV · iPhone · Safari")
    assert re.fullmatch(r"[0-9a-f]{16}", kid)
    return ck(p.cookie(u, kid=kid)), kid


def prove(p, u, b, cookie):
    code, res, _ = p.api(H(cookie), "bind-ch", {}, u)
    assert code == 200 and res["ok"]
    return p.api(H(cookie), "bind", {"s": b.sign(PK.ub64u(res["c"]))}, u)


def test_a_fresh_bound_sign_in_opens(tmp_path):
    p, u = mk(tmp_path)
    c, kid = signed_in(p, u, Browser())
    assert kid in c and not p.locked(H(c), u) and not p.stale(H(c), u)
    assert kid in p.refresh(H(c), u)                    # the cookie goes on, still tied to the same key


def test_after_bind_min_the_cookie_alone_gives_nothing(tmp_path, monkeypatch):
    p, u = mk(tmp_path, idle_min=600)
    b = Browser()
    c, _ = signed_in(p, u, b)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 6 * 60)
    assert not p.locked(H(c), u) and p.stale(H(c), u)   # alive, but the device has to prove itself
    assert p.refresh(H(c), u) == ""                     # and it is not extended meanwhile
    code, res, extra = prove(p, u, b, c)
    assert code == 200 and res["ok"]
    c2 = ck(extra["Set-Cookie"])
    assert c2 != c and not p.stale(H(c2), u)


def test_a_copied_cookie_cannot_prove(tmp_path, monkeypatch):
    p, u = mk(tmp_path, idle_min=600)
    c, _ = signed_in(p, u, Browser())
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 6 * 60)
    code, res, extra = prove(p, u, Browser(), c)        # another device: the cookie is there, the key is not
    assert code == 403 and not res["ok"] and not extra
    assert p.stale(H(c), u)


def test_a_copy_is_reported_to_the_manager_once(tmp_path, monkeypatch):
    p, u = mk(tmp_path, idle_min=600)
    b = Browser()
    c, _ = signed_in(p, u, b)
    assert prove(p, u, b, c)[0] == 200 and not p.sent   # the real device: no line
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 6 * 60)
    code, res, extra = p.api(H(c), "bind-out", {}, u, "LV · Windows · Chrome")
    assert code == 200 and "Max-Age=0" in extra["Set-Cookie"]
    assert len(p.sent) == 1 and "LV · Windows · Chrome" in p.sent[0][0] and p.sent[0][1][0][1] == "fk:pk:now-site1:y"
    prove(p, u, Browser(), c)
    p.api(H(c), "bind-out", {}, u)
    assert len(p.sent) == 1                             # one line a day, not a flood
    assert not p.locked(H(c), u)                        # nothing is closed by itself: the manager decides


def test_no_line_without_a_bound_sign_in(tmp_path):
    p, u = mk(tmp_path)
    p.api(H(""), "bind-out", {}, u)
    p.api(H(ck(p.cookie(u))), "bind-out", {}, u)
    assert not p.sent


def test_every_language_has_the_line():
    for lang, t in PK.TEXT.items():
        assert "{name}" in t["tg_bind"] and "{dev}" in t["tg_bind"] and t["close_now"].split(" ", 1)[1] in t["tg_bind"], lang


def test_one_line_is_one_proof(tmp_path):
    p, u = mk(tmp_path)
    b = Browser()
    c, _ = signed_in(p, u, b)
    _, res, _ = p.api(H(c), "bind-ch", {}, u)
    s = b.sign(PK.ub64u(res["c"]))
    assert p.api(H(c), "bind", {"s": s}, u)[0] == 200
    assert p.api(H(c), "bind", {"s": s}, u)[0] == 403   # the same answer a second time


def test_the_key_cannot_be_swapped_in_the_cookie(tmp_path):
    p, u = mk(tmp_path)
    c, kid = signed_in(p, u, Browser())
    other = p.bind_add(u["id"], Browser().pub)
    assert p.locked(H(c.replace(kid, other)), u)        # the key name is under the server's signature
    plain = re.sub(r"\.[0-9a-f]{16}\.\d+\.", ".", c)
    assert p.locked(H(plain), u)                        # and cannot be cut out either


def test_no_key_from_the_browser_is_the_old_sign_in(tmp_path, monkeypatch):
    p, u = mk(tmp_path, idle_min=600)
    assert p.bind_add(u["id"], "") == "" and p.bind_add(u["id"], PK.b64u(b"\x04" + b"\x01" * 64)) == ""
    c = ck(p.cookie(u))
    assert re.fullmatch(r"fk_s=site1\.\d+\.\d+\.[0-9a-f]{32}", c)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 6 * 60)
    assert not p.locked(H(c), u) and not p.stale(H(c), u)
    assert p.api(H(c), "bind-ch", {}, u)[1] == {"ok": False, "skip": True}


def test_bind_min_zero_turns_it_off(tmp_path):
    p, u = mk(tmp_path, bind_min=0)
    assert p.bind_add(u["id"], Browser().pub) == "" and p.bind_js(u) == ""


def test_the_pass_after_the_check_carries_the_key(tmp_path):
    p, u = mk(tmp_path)
    kid = p.bind_add(u["id"], Browser().pub)
    assert p.redeem(u, p.pass_for(u, kid)) == kid
    assert p.redeem(u, p.pass_for(u)) is True
    assert p.redeem(u, "nope") is False


def test_inside_the_office_nothing_changes(tmp_path, monkeypatch):
    p, u = mk(tmp_path, idle_min=600)
    c, _ = signed_in(p, u, Browser())
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 6 * 60)
    assert not p.stale(H(c, outside=False), u)


def test_raw_signature_check():
    b = Browser()
    raw = PK.ub64u(b.pub)
    q = (int.from_bytes(raw[1:33], "big"), int.from_bytes(raw[33:], "big"))
    sig = PK.ub64u(b.sign(b"line"))
    assert PK.ecdsa_raw_ok(q, b"line", sig) and not PK.ecdsa_raw_ok(q, b"other", sig) and not PK.ecdsa_raw_ok(q, b"line", sig[:-1])
    assert hashlib.sha256(raw).hexdigest()[:16]


def test_a_restart_between_the_line_and_the_proof_is_no_alarm(tmp_path):
    p, u = mk(tmp_path)
    b = Browser()
    c, _ = signed_in(p, u, b)
    _, res, _ = p.api(H(c), "bind-ch", {}, u)
    p.ch = {}                                           # the server started again: its open lines are gone
    code, out, extra = p.api(H(c), "bind", {"s": b.sign(PK.ub64u(res["c"]))}, u)
    assert code == 403 and out == {"ok": False, "again": True} and not extra and not p.sent
    assert prove(p, u, b, c)[0] == 200                  # a new line, and the same sign-in goes on


def test_another_key_after_a_restart_is_still_refused_and_reported(tmp_path):
    p, u = mk(tmp_path)
    c, _ = signed_in(p, u, Browser())
    p.ch = {}
    code, res, extra = prove(p, u, Browser(), c)
    assert code == 403 and "again" not in res and not extra and len(p.sent) == 1


def test_the_page_asks_again_while_the_server_is_away(tmp_path):
    p, u = mk(tmp_path)
    page = p.bind_page(u)
    assert "TypeError|SyntaxError|again" in page and "setTimeout(go,3000)" in page
