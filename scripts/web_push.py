# -*- coding: utf-8 -*-
"""FLOKTRON · web_push.py — a system notification on a person's own device (Web Push), standard library only.

Used by scripts/team_chat.py (docs/TEAM_CHAT.md, «Notifications on the device»). A person turns it on themselves, on
their own device; nothing is sent to a device that did not ask.

What goes out:   one small signal — the kind (a message / a question / urgent / a test), a number for the app icon and
                 one fixed line such as «New in the team chat». Never the text of a message, never a name.
Who can read it: only the device. The signal is encrypted for that device (RFC 8291, aes128gcm); the delivery service
                 of the device's browser passes on a sealed envelope and sees only that a signal went to the device.
Where it goes:   only to the delivery services listed in HOSTS (https, port 443) — any other address is refused.
Who we are:      the sender signs each request with its own key (VAPID, RFC 8292, ES256); the key is made once on this
                 computer and never leaves it.

    keypair()                              → (private key hex, public key base64url)
    allowed(endpoint)                      → the address belongs to a known delivery service
    build(endpoint, p256dh, auth, payload, priv, sub, urgency, ttl) → (headers, body)
    send(...)                              → the HTTP code of the delivery service (201 accepted; 404 / 410 — the
                                             device unsubscribed)
The curve, the signature and AES-128-GCM are written out here so that FLOKTRON needs no extra package; they are
checked in tests/test_team_chat.py against published test vectors and a fixed known answer."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
_G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
      0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)
HOSTS = ("web.push.apple.com", "fcm.googleapis.com", "updates.push.services.mozilla.com", "push.services.mozilla.com",
         "notify.windows.com")
SUBJECT = "https://floktron.com"          # «who sends» when the page has no public address of its own


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def ub64(s):
    s = str(s).strip().replace("+", "-").replace("/", "_")
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---------------------------------------------------------------- the P-256 curve
def _add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0]:
        if (p[1] + q[1]) % _P == 0:
            return None
        k = (3 * p[0] * p[0] - 3) * pow(2 * p[1], -1, _P) % _P
    else:
        k = (q[1] - p[1]) * pow(q[0] - p[0], -1, _P) % _P
    x = (k * k - p[0] - q[0]) % _P
    return x, (k * (p[0] - x) - p[1]) % _P


def _mul(k, p):
    r = None
    while k:
        if k & 1:
            r = _add(r, p)
        p = _add(p, p)
        k >>= 1
    return r


def _on(p):
    return 0 < p[0] < _P and 0 < p[1] < _P and (p[1] * p[1] - (p[0] ** 3 - 3 * p[0] + _B)) % _P == 0


def _enc(p):
    return b"\x04" + p[0].to_bytes(32, "big") + p[1].to_bytes(32, "big")


def point(b):
    """65 bytes of a device key → a point; anything that is not on the curve is refused."""
    if len(b) != 65 or b[0] != 4:
        raise ValueError("device key: wrong form")
    p = (int.from_bytes(b[1:33], "big"), int.from_bytes(b[33:], "big"))
    if not _on(p):
        raise ValueError("device key: not on the curve")
    return p


def keypair():
    d = secrets.randbelow(_N - 1) + 1
    return "%064x" % d, b64(_enc(_mul(d, _G)))


def pub_of(priv):
    return b64(_enc(_mul(int(priv, 16), _G)))


def sign(priv, msg):
    """ES256: the signature r||s (64 bytes)."""
    d = int(priv, 16)
    z = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    while True:
        k = secrets.randbelow(_N - 1) + 1
        r = _mul(k, _G)[0] % _N
        if not r:
            continue
        s = pow(k, -1, _N) * (z + r * d) % _N
        if s:
            return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def verify(pub, msg, sig):
    """Check a signature (used by the tests)."""
    q = point(ub64(pub))
    r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
    if not (0 < r < _N and 0 < s < _N):
        return False
    z = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    w = pow(s, -1, _N)
    p = _add(_mul(z * w % _N, _G), _mul(r * w % _N, q))
    return p is not None and p[0] % _N == r


# ---------------------------------------------------------------- AES-128-GCM
_SB = []


def _sbox():
    if _SB:
        return
    p = q = 1
    sb = [0] * 256
    while True:
        p = p ^ ((p << 1) & 0xff) ^ (0x1b if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xff
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1 | q >> 7) & 0xff) ^ ((q << 2 | q >> 6) & 0xff) ^ ((q << 3 | q >> 5) & 0xff) ^ ((q << 4 | q >> 4) & 0xff)
        sb[p] = x ^ 0x63
        if p == 1:
            break
    sb[0] = 0x63
    _SB.extend(sb)


def _xt(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else a << 1


def _aes_keys(key):
    _sbox()
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    rc = 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [_SB[t[1]] ^ rc, _SB[t[2]], _SB[t[3]], _SB[t[0]]]
            rc = _xt(rc)
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [sum(w[r * 4:r * 4 + 4], []) for r in range(11)]


def _aes_block(rk, b):
    s = [b[i] ^ rk[0][i] for i in range(16)]
    for r in range(1, 11):
        s = [_SB[x] for x in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]                # ShiftRows (the state is stored by columns)
        if r < 10:
            o = []
            for c in range(0, 16, 4):
                a = s[c:c + 4]
                t = a[0] ^ a[1] ^ a[2] ^ a[3]
                o += [a[j] ^ t ^ _xt(a[j] ^ a[(j + 1) % 4]) for j in range(4)]
            s = o
        s = [s[i] ^ rk[r][i] for i in range(16)]
    return bytes(s)


def _gmul(x, y):
    z = 0
    for i in range(127, -1, -1):
        if (y >> i) & 1:
            z ^= x
        x = (x >> 1) ^ (0xe1 << 120) if x & 1 else x >> 1
    return z


def aes_gcm(key, nonce, pt):
    """AES-128-GCM with no additional data → the ciphertext + the tag (16 bytes)."""
    rk = _aes_keys(key)
    h = int.from_bytes(_aes_block(rk, bytes(16)), "big")
    ct = b""
    for i in range(0, len(pt), 16):
        ks = _aes_block(rk, nonce + (i // 16 + 2).to_bytes(4, "big"))
        ct += bytes(a ^ b for a, b in zip(pt[i:i + 16], ks))
    y = 0
    data = ct + bytes(-len(ct) % 16) + (0).to_bytes(8, "big") + (len(ct) * 8).to_bytes(8, "big")
    for i in range(0, len(data), 16):
        y = _gmul(y ^ int.from_bytes(data[i:i + 16], "big"), h)
    tag = (y ^ int.from_bytes(_aes_block(rk, nonce + b"\x00\x00\x00\x01"), "big")).to_bytes(16, "big")
    return ct + tag


# ---------------------------------------------------------------- RFC 8291: sealed for the device
def _h(k, m):
    return hmac.new(k, m, hashlib.sha256).digest()


def encrypt(payload, p256dh, auth, _eph=None, _salt=None):
    """payload (bytes, up to about 3000) → the aes128gcm request body. _eph / _salt are for the tests only."""
    ua, au = ub64(p256dh), ub64(auth)
    uap = point(ua)
    if len(au) != 16:
        raise ValueError("device secret: wrong size")
    d = int(_eph, 16) if _eph else secrets.randbelow(_N - 1) + 1
    asp = _enc(_mul(d, _G))
    shared = _mul(d, uap)[0].to_bytes(32, "big")
    salt = _salt or os.urandom(16)
    ikm = _h(_h(au, shared), b"WebPush: info\x00" + ua + asp + b"\x01")
    prk = _h(salt, ikm)
    cek = _h(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _h(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    return salt + (4096).to_bytes(4, "big") + bytes([65]) + asp + aes_gcm(cek, nonce, payload + b"\x02")


# ---------------------------------------------------------------- RFC 8292: who sends
def allowed(endpoint):
    try:
        u = urllib.parse.urlsplit(str(endpoint))
        host, port = (u.hostname or "").lower(), u.port
    except ValueError:
        return False
    return (u.scheme == "https" and port in (None, 443) and not u.username and len(str(endpoint)) <= 1000
            and any(host == x or host.endswith("." + x) for x in HOSTS))


def vapid(endpoint, priv, sub, now=None):
    u = urllib.parse.urlsplit(endpoint)

    def j(d):
        return b64(json.dumps(d, separators=(",", ":")).encode())
    t = j({"typ": "JWT", "alg": "ES256"}) + "." + j({"aud": f"{u.scheme}://{u.netloc}", "exp": int(now or time.time()) + 12 * 3600, "sub": sub})
    return f"vapid t={t}.{b64(sign(priv, t.encode()))}, k={pub_of(priv)}"


def build(endpoint, p256dh, auth, payload, priv, sub="", urgency="normal", ttl=3600):
    if not allowed(endpoint):
        raise ValueError("the address does not belong to a notification delivery service")
    if not isinstance(payload, bytes):
        payload = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return {"Authorization": vapid(endpoint, priv, sub or SUBJECT), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
            "TTL": str(int(ttl)), "Urgency": urgency if urgency in ("very-low", "low", "normal", "high") else "normal"}, encrypt(payload, p256dh, auth)


def send(endpoint, p256dh, auth, payload, priv, sub="", urgency="normal", ttl=3600, timeout=10):
    hdr, body = build(endpoint, p256dh, auth, payload, priv, sub, urgency, ttl)
    req = urllib.request.Request(endpoint, data=body, headers=hdr, method="POST")
    try:
        # https only and only the delivery services listed in HOSTS — build() refuses any other address
        with urllib.request.urlopen(req, timeout=timeout) as r:   # nosec B310
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
