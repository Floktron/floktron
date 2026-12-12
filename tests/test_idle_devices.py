# -*- coding: utf-8 -*-
"""0.85.4 — a device nobody used for channels.web.passkey.idle_days (7) stops signing in (scripts/passkey.py) and is
asked about again (scripts/page_guard.py). TEST · FICTIONAL — fictional people; no network: Telegram is a list in
memory, the «phone» is this test (its own P-256 key, an ECDSA signature, CBOR as a real WebAuthn device sends)."""
import hashlib
import json
import os
import secrets
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import action_gate as AG  # noqa: E402
import channels as C  # noqa: E402
import page_guard as PG  # noqa: E402
import passkey as PK  # noqa: E402

HOST = "tasks.fictional.example"
ORIGIN = "https://" + HOST
RPH = hashlib.sha256(HOST.encode()).digest()
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
DAY = 86400


def make_cfg(tmp_path, **pk):
    return {"_path": str(tmp_path / "config.yaml"), "company": {"language": "en"},
            "telegram": {"data_dir": str(tmp_path / "data"), "manager_chat_ids": ["111"]},
            "channels": {"enabled": True, "web": {"port": 0, "public_url": ORIGIN, "guard": {}, "passkey": {"required": False, **pk}},
                         "people": {"manager": {"name": "Anna TEST (fictional)", "channel": "web", "manager": True},
                                    "site1": {"name": "Jānis TEST (fictional)", "channel": "web"}}}}


class H:
    """A request from outside: only the headers and the address matter."""
    def __init__(self, ua=ANDROID, outside=True, cc="LV"):
        self.headers = {"User-Agent": ua}
        if outside:
            self.headers.update({"Cf-Ray": "test", "Cf-Connecting-Ip": "203.0.113.20", "Cf-Ipcountry": cc})
        self.client_address = ("127.0.0.1", 50000)
        self.path = "/m"


def ce(x):
    def hd(mt, n):
        if n < 24:
            return bytes([mt << 5 | n])
        for ai, ln in ((24, 1), (25, 2), (26, 4)):
            if n < 1 << (8 * ln):
                return bytes([mt << 5 | ai]) + n.to_bytes(ln, "big")
    if isinstance(x, int):
        return hd(0, x) if x >= 0 else hd(1, -1 - x)
    if isinstance(x, bytes):
        return hd(2, len(x)) + x
    if isinstance(x, str):
        b = x.encode()
        return hd(3, len(b)) + b
    return hd(5, len(x)) + b"".join(ce(a) + ce(b) for a, b in x.items())


def cdata(typ, ch):
    return json.dumps({"type": typ, "challenge": ch, "origin": ORIGIN}).encode()


class Phone:
    def __init__(self, pks, cfg, ua, pid="manager"):
        self.pks, self.cfg, self.ua, self.pid, self.n = pks, cfg, ua, pid, 0
        self.new_key()

    def new_key(self):
        self.d = secrets.randbelow(PK._N - 1) + 1
        self.q = PK._mul(self.d, PK._G)
        self.cid = secrets.token_bytes(16)
        self.n = 0

    def api(self, op, d=None):
        h = H(self.ua)
        return self.pks.api(h, op, d or {}, C.people(self.cfg)[self.pid], " · ".join(PG.device_of(h)))

    def sign(self, data):
        z = int.from_bytes(hashlib.sha256(data).digest(), "big")
        while True:
            kk = secrets.randbelow(PK._N - 1) + 1
            r = PK._mul(kk, PK._G)[0] % PK._N
            s = pow(kk, -1, PK._N) * (z + r * self.d) % PK._N
            if r and s:
                break

        def i2(x):
            b = x.to_bytes((x.bit_length() + 8) // 8, "big")
            return b"\x02" + bytes([len(b)]) + b
        body = i2(r) + i2(s)
        return b"\x30" + bytes([len(body)]) + body

    def register(self):
        aid = self.api("ask")[1]["id"]
        self.pks.on_press("ask-" + aid, True)                     # the manager taps «Allow» in Telegram
        self.pks.decide(aid, True)                                # 0.99.26: a manager's next device — allowed on the company computer
        o = self.api("reg-opts", {"id": aid})[1]
        if not o.get("ok") or PK.b64u(self.cid) in o["exclude"]:
            return False
        cose = ce({1: 2, 3: -7, -1: 1, -2: self.q[0].to_bytes(32, "big"), -3: self.q[1].to_bytes(32, "big")})
        ad = RPH + bytes([0x45]) + (0).to_bytes(4, "big") + b"\0" * 16 + len(self.cid).to_bytes(2, "big") + self.cid + cose
        return self.api("reg", {"ask": aid, "id": PK.b64u(self.cid), "clientDataJSON": PK.b64u(cdata("webauthn.create", o["challenge"])),
                                "attestationObject": PK.b64u(ce({"fmt": "none", "attStmt": {}, "authData": ad}))})[1].get("ok")

    def _check(self, ch):
        self.n += 1
        ad = RPH + bytes([0x05]) + self.n.to_bytes(4, "big")
        cd = cdata("webauthn.get", ch)
        code, r, _ = self.api("check", {"id": PK.b64u(self.cid), "clientDataJSON": PK.b64u(cd), "authenticatorData": PK.b64u(ad),
                                        "signature": PK.b64u(self.sign(ad + hashlib.sha256(cd).digest()))})
        return code, r.get("err", "")

    def login(self):
        code, o, _ = self.api("opts")
        if not o.get("ok"):
            return code, o.get("err", "")
        if PK.b64u(self.cid) not in o["allow"]:
            return 0, "not offered"
        return self._check(o["challenge"])

    def check_raw(self):
        """A right signature with a key that «opts» did not offer (a request made by hand)."""
        ch = secrets.token_bytes(32)
        self.pks.ch[self.pid] = (ch, time.time() + 300, "get")
        return self._check(PK.b64u(ch))


@pytest.fixture
def env(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: sent.append({"text": text, "buttons": buttons or []}) or "")
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    cfg = make_cfg(tmp_path)
    pks = PK.Passkeys(cfg)

    def later(days):
        clock[0] += days * DAY
        pks.swept = 0
    return cfg, pks, sent, later


def creds(pks, pid="manager"):
    return {x["dev"]: x for x in pks.load()["creds"].get(pid, [])}


def test_setting(tmp_path):
    assert PG.idle_days(make_cfg(tmp_path)) == 7                                     # nothing written → 7 days
    assert PG.idle_days(make_cfg(tmp_path, idle_days=0)) == 0                        # 0 → the rule is off
    assert PG.idle_days(make_cfg(tmp_path, idle_days=30)) == 30
    assert PG.idle_days(make_cfg(tmp_path, idle_days="nonsense")) == 7               # unreadable → 7, never «no limit»
    assert PG.idle_days(make_cfg(tmp_path, idle_days=-3)) == 7
    now = time.time()
    old = time.strftime("%d.%m %H:%M", time.localtime(now - 9 * DAY))                # a record of the older kind: text, no year
    assert PG.idle({"last": old}, 7, now, now) and not PG.idle({"last": old}, 0, now, now)
    assert not PG.idle({"last": time.strftime("%d.%m %H:%M", time.localtime(now - 2 * DAY))}, 7, now, now)
    assert not PG.idle({}, 7, now, now - 3 * DAY) and PG.idle({}, 7, now, now - 8 * DAY)   # nothing readable → from the day the rule started


def test_idle_key_stops_signing_in_and_comes_back(env):
    cfg, pks, sent, later = env
    a, i = Phone(pks, cfg, ANDROID), Phone(pks, cfg, IPHONE)
    assert a.register() and i.register() and a.login()[0] == 200 and i.login()[0] == 200
    assert all(x.get("ts") for x in creds(pks).values())
    sent.clear()
    later(6)
    assert a.login()[0] == 200                                                       # 6 days — still signs in
    later(6.5)
    assert a.login()[0] == 200                                                       # used 6.5 days ago
    c = creds(pks)
    assert c["LV · iPhone · Safari"].get("exp") and not c["LV · Android · Chrome"].get("exp")   # 12.5 days without a sign-in
    assert len(sent) == 1 and "iPhone" in sent[0]["text"] and "7 days" in sent[0]["text"] and "Anna TEST" in sent[0]["text"]
    assert i.login() == (0, "not offered")
    code, err = i.check_raw()
    assert code == 403 and "not used for 7 days" in err                              # a right signature with a closed key — refused, the answer names the term
    later(0.01)
    pks.sweep(force=True)
    assert len(sent) == 1                                                            # one message for one key
    u = C.people(cfg)["manager"]
    assert pks.enabled("manager") and pks.locked(H(IPHONE), u) and not pks.locked(H(IPHONE, outside=False), u)
    page = pks.page_block(u)
    assert "iPhone · Safari (sign-in closed: not used)" in page and "for 7 days stops signing in" in page
    assert PK.b64u(i.cid) not in pks.act_opts("manager", "a1", "f", "y")["allow"]    # and it does not sign a «yes» for an action
    i.new_key()
    assert i.register() and i.login()[0] == 200
    c = pks.load()["creds"]["manager"]
    assert len(c) == 2 and not any(x.get("exp") for x in c)                          # the closed record of the same device is gone


def test_every_key_idle_keeps_the_page_closed(env):
    cfg, pks, sent, later = env
    pks.mdays = 0                                                                    # 1.0.1: here everyone follows idle_days; a person's own term — tests/test_member_days.py
    b = Phone(pks, cfg, ANDROID, "site1")
    m = Phone(pks, cfg, IPHONE)
    assert b.register() and b.login()[0] == 200 and m.register()
    sent.clear()
    later(8)
    u = C.people(cfg)["site1"]
    assert pks.locked(H(ANDROID), u) and pks.enabled("site1")                         # not «protection is off»
    code, err = b.login()
    assert code == 403 and "Add this device" in err
    assert any("Jānis TEST" in x["text"] for x in sent)
    assert AG._signers(cfg) == {}                                                    # the manager's only key is closed too → no signer on the page
    b.new_key()
    assert b.register() and b.login()[0] == 200 and len(pks.load()["creds"]["site1"]) == 1


def test_rule_off(tmp_path, monkeypatch):
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: "")
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    cfg = make_cfg(tmp_path, idle_days=0)
    pks = PK.Passkeys(cfg)
    a = Phone(pks, cfg, ANDROID)
    assert a.register()
    clock[0] += 60 * DAY
    assert pks.sweep(force=True) == [] and a.login()[0] == 200 and "stops signing in" not in pks.page_block(C.people(cfg)["manager"])


def test_guard_asks_again_about_an_idle_device(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(PG, "notify", lambda cfg, text, buttons=None: sent.append({"text": text, "buttons": buttons or []}) or "")
    clock = [time.time()]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    cfg = make_cfg(tmp_path)
    g = PG.Guard(cfg)
    u = C.people(cfg)["manager"]

    def press(data):
        _, kind, key, ans = data.split(":")
        path = C.paths(cfg)["actions"]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": "TEST", "chat": "111", "by": "TEST", "kind": kind, "key": key, "ans": ans}) + "\n")
        g.process()
    os.makedirs(os.path.dirname(C.paths(cfg)["actions"]), exist_ok=True)
    open(C.paths(cfg)["actions"], "a", encoding="utf-8").close()
    g.process()                                                                      # the guard reads presses from here
    g.seen(H(IPHONE), u)
    assert sent == [] and g.load()["devices"]["manager"]["LV · iPhone · Safari"]["ts"]   # the first device — silently
    g.seen(H(ANDROID), u)
    assert len(sent) == 1 and "new device" in sent[0]["text"]
    press(sent[0]["buttons"][1][1])                                                  # «It's me»
    assert g.load()["devices"]["manager"]["LV · Android · Chrome"]["ts"]
    clock[0] += 5 * DAY
    g.seen(H(IPHONE), u)
    clock[0] += 4 * DAY
    g.seen(H(IPHONE), u)
    assert len(sent) == 1                                                            # opened every few days — silently
    g.seen(H(ANDROID), u)                                                            # 9 days without it
    assert len(sent) == 2 and "7 days or more" in sent[1]["text"] and len(sent[1]["buttons"]) == 2
    assert g.load()["devices"]["manager"]["LV · Android · Chrome"]["exp"]
    press(sent[1]["buttons"][1][1])
    g.seen(H(ANDROID), u)
    assert len(sent) == 2 and not g.load()["devices"]["manager"]["LV · Android · Chrome"].get("exp")
    clock[0] += 10 * DAY
    g.seen(H(ANDROID), u)                                                            # every device of the person is idle
    assert len(sent) == 3 and "7 days or more" in sent[2]["text"]                    # asked about, not «the first device, silently»
    g.seen(H(ANDROID, outside=False), u)
    assert len(sent) == 3                                                            # this computer is not counted
    cfg0 = make_cfg(tmp_path, idle_days=0)
    g0 = PG.Guard(cfg0)
    g0.load()["devices"]["site1"] = {"LV · Android · Chrome": {"first": "x", "by": "first", "ts": int(clock[0] - 40 * DAY)}}
    g0.save()
    g0.seen(H(ANDROID), C.people(cfg0)["site1"])
    assert len(sent) == 3 and not g0.load()["devices"]["site1"]["LV · Android · Chrome"].get("exp")   # the rule off → stays known
