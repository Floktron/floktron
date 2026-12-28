# -*- coding: utf-8 -*-
"""FLOKTRON · passkey.py — sign-in protection of a person's page (/m): Face ID, a fingerprint or the phone's screen-lock
code (a passkey, WebAuthn). Even with the person's link, nobody opens the page from outside without that person's phone.

  • turn on — on the page «🔐 Turn on sign-in protection» → the manager gets «Allow?» in Telegram (a stranger with a
    leaked link cannot add their own face) → «Continue» → the phone asks Face ID / fingerprint / code → saved;
  • from outside (through the tunnel) the page first shows only «Open»; after the check it works like a banking app:
    while it is in use — no questions; the phone put away for channels.web.passkey.idle_min (10) minutes or more —
    it asks again; never longer than passkey.hours (12) after the last check;
  • «➕ Add this device» — a second phone or a computer is added the same way, with «Allow» in Telegram;
    0.99.51: not for a person whose link already has a device (one link — one device, `passkey.one_device`): the
    manager turns the old one off first. At most `passkey.ask_hour` (3) requests an hour; Telegram answers every press
    with the result;
  • 1.1.28: every request has a three-digit code — on the person's screen and in the manager's message. Different devices
    by one link: none replaces the other, the manager picks the code the person sees, the rest are refused;
  • Telegram: «🔐 Close sign-ins now» (every open session stops at once — a phone handed to someone) and
    «🔓 Turn off protection» (the phone was replaced and the page does not open);
  • on this computer (127.0.0.1) and in the office network it never asks;
  • 0.85.4: a device nobody signed in from for channels.web.passkey.idle_days (7) days stops signing in. Its record
    stays, marked, so the page does not become open without a check; it comes back with «➕ Add this device» and
    «Allow» in Telegram. 0 — the rule is off.
The secret of the face / finger stays in the phone (iCloud Keychain / Google Password Manager); only the public P-256 key
comes here. The signature is checked in pure Python (no extra libraries). State: data/passkeys.json (0600).
Docs: docs/CHANNELS.md «Protection from outside»."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from html import escape

import channels as C
from page_guard import idle, idle_days, last_used, member_days, remind_days, safe_id, tunnel

# ---------------------------------------------------------------- P-256 / ECDSA (signature check)
_P = 2**256 - 2**224 + 2**192 + 2**96 - 1
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def on_curve(q):
    x, y = q
    return 0 <= x < _P and 0 <= y < _P and (y * y - (x * x * x - 3 * x + _B)) % _P == 0


def _add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    (x1, y1), (x2, y2) = a, b
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    lam = (3 * x1 * x1 - 3) * pow(2 * y1, -1, _P) % _P if a == b else (y2 - y1) * pow(x2 - x1, -1, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    return x3, (lam * (x1 - x3) - y1) % _P


def _mul(k, q):
    r = None
    while k:
        if k & 1:
            r = _add(r, q)
        q = _add(q, q)
        k >>= 1
    return r


def _der_int(sig, i):
    """One INTEGER of the signature at `i` → (value, where the next part starts). Only the one shortest form is read."""
    n = sig[i + 1]
    v = sig[i + 2:i + 2 + n]
    if sig[i] != 2 or not 1 <= n <= 33 or len(v) != n or v[0] & 0x80 or (n > 1 and v[0] == 0 and not v[1] & 0x80):
        raise ValueError("der")
    return int.from_bytes(v, "big"), i + 2 + n


def _der(sig):
    """ECDSA signature in DER → (r, s). Strict: exact lengths, shortest numbers, nothing after the end."""
    if len(sig) < 8 or sig[0] != 0x30 or sig[1] != len(sig) - 2:
        raise ValueError("der")
    r, i = _der_int(sig, 2)
    s, i = _der_int(sig, i)
    if i != len(sig):
        raise ValueError("der")
    return r, s


def ecdsa_ok(q, data, sig):
    try:
        r, s = _der(sig)
    except (ValueError, IndexError):
        return False
    return _ecdsa(q, data, r, s)


def ecdsa_raw_ok(q, data, sig):
    """1.1.15: the signature as a browser's own key gives it (WebCrypto) — r and s, 32 bytes each."""
    if len(sig) != 64:
        return False
    return _ecdsa(q, data, int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))


def _ecdsa(q, data, r, s):
    if not (0 < r < _N and 0 < s < _N) or not on_curve(q):
        return False
    z = int.from_bytes(hashlib.sha256(data).digest(), "big")
    w = pow(s, -1, _N)
    x = _add(_mul(z * w % _N, _G), _mul(r * w % _N, q))
    return x is not None and x[0] % _N == r


# ---------------------------------------------------------------- 0.72: a «yes» for one action (scripts/action_gate.py)
def act_challenge(aid, fp, ans):
    """What the phone signs: this question, this exact action, this answer. A signature made for one action or for
    «No» can never be used for another action or for «Allow»."""
    return hashlib.sha256(f"floktron-act|{aid}|{fp}|{ans}".encode()).digest()


def act_signed(creds, rp, origin, aid, fp, ans, d):
    """Did one of this person's devices sign exactly this answer, with the face / finger / code checked? → True / False.
    Checked from the stored public key only — nothing in a file can stand in for the phone."""
    try:
        cd = ub64u(d.get("clientDataJSON", ""))
        j = json.loads(cd)
        ad, sig = ub64u(d.get("authenticatorData", "")), ub64u(d.get("signature", ""))
        cr = next((x for x in creds or [] if x["id"] == d.get("id")), None)
        return bool(cr and rp and j.get("type") == "webauthn.get" and j.get("origin") == origin
                    and hmac.compare_digest(ub64u(j.get("challenge", "")), act_challenge(aid, fp, ans))
                    and ad[:32] == hashlib.sha256(rp.encode()).digest() and ad[32] & 0x01 and ad[32] & 0x04
                    and ecdsa_ok((int(cr["x"], 16), int(cr["y"], 16)), ad + hashlib.sha256(cd).digest(), sig))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return False


# ---------------------------------------------------------------- CBOR (only what WebAuthn needs)
def cbor(b, i=0):
    ib = b[i]
    mt, ai = ib >> 5, ib & 31
    i += 1
    if ai < 24:
        v = ai
    elif ai in (24, 25, 26, 27):
        n = 1 << (ai - 24)
        v = int.from_bytes(b[i:i + n], "big")
        i += n
    else:
        raise ValueError("cbor: indefinite length")
    if mt == 0:
        return v, i
    if mt == 1:
        return -1 - v, i
    if mt == 2:
        return bytes(b[i:i + v]), i + v
    if mt == 3:
        return bytes(b[i:i + v]).decode("utf-8"), i + v
    if mt == 4:
        out = []
        for _ in range(v):
            x, i = cbor(b, i)
            out.append(x)
        return out, i
    if mt == 5:
        out = {}
        for _ in range(v):
            k, i = cbor(b, i)
            x, i = cbor(b, i)
            out[k] = x
        return out, i
    if mt == 7:
        return {20: False, 21: True, 22: None}.get(v), i
    raise ValueError("cbor: type")


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def ub64u(s):
    return base64.urlsafe_b64decode(str(s) + "=" * (-len(str(s)) % 4))


# ---------------------------------------------------------------- texts
TEXT = {
    "en": {"h": "Sign-in protection",
           "off": "Even with your link, nobody opens this page without your face, finger or phone code. The phone picks the way: "
                  "Face ID, a fingerprint or the screen-lock code. Turning it on is confirmed in Telegram.",
           "turn_on": "🔐 Turn on sign-in protection",
           "on": "🔐 On: {devs}. From the internet the page opens only after Face ID, a fingerprint or the phone code. While you use it — "
                 "no questions; the phone put away for {m} min or more — it asks again. Close all sign-ins at once or turn it off — buttons in Telegram.",
           "other": "➕ Another device? Add", "lock": "The page is closed. Open it the same way as the phone: Face ID, fingerprint or code.",
           "open": "Open", "help": "Does not work? The manager has «Turn off protection» in Telegram.",
           "new": "A new device (another phone, a computer)? Add it — the confirmation comes to Telegram.", "add": "➕ Add this device",
           "no_api": "This browser cannot sign in by face, fingerprint or phone code", "allowed": "Allowed ✅ Tap «Continue».",
           "cont": "Continue", "said_no": "«No» was tapped in Telegram.", "late": "Time is up — start again.",
           "wait": "Confirm in Telegram (a message from FLOKTRON)…", "done": "Done 🔐",
            
           "https": "Sign-in by face, fingerprint or code works only through your https address (channels.web.public_url)",
           "need_ok": "Permission in Telegram is needed", "retry": "Did not work", "not_on": "Sign-in protection is not on",
           "no_match": "Did not match — try again", "device": "device",
           "tg_ask": "🔐 FLOKTRON: on the page of «{name}» someone wants to turn on sign-in protection (Face ID, fingerprint or phone code).\n"
                     "Device: {dev}.\nYou or your person — «Allow» (valid {m} min). If not — «No».",
           "allow": "✅ Allow", "no": "⛔ No",
           "tg_on": "🔐 FLOKTRON: key created — sign-in protection is on for «{name}» ({dev}). The page opens by Face ID, fingerprint or phone code.\n"
                    "If the page stops opening — «Turn off protection».",
           "idle": "Sign-in from this device is closed: it was not used for {d} days. Tap «➕ Add this device» below — the confirmation comes to the manager in Telegram.",
           "idle_dev": "sign-in closed: not used", "idle_note": " A device nobody signed in from for {d} days stops signing in and is added again.",
           "tg_absent": "👤 FLOKTRON: «{name}» has not signed in for {d} days (last sign-in {last}). Still works with you? If not — «Team» → the person → «⏸ Switch off (to the archive)». If they are on leave or sick, nothing to do: the link stops by itself after {m} days without a sign-in.",
           "tg_burn": "🔐 FLOKTRON: «{name}» has not signed in for {d} days (last sign-in {last}). Sign-in from the device «{dev}» is closed "
                      "and the person's link no longer works.\nIf the person still works with you: «Team» → the person → «new link», and send it to them.",
           "tg_idle": "🔐 FLOKTRON: sign-in to the page of «{name}» from the device «{dev}» is closed — it was not used for {d} days (last sign-in {last}).\n"
                      "To bring it back: «➕ Add this device» on that device, the confirmation comes here.",
           "close_now": "🔐 Close sign-ins now", "turn_off": "🔓 Turn off protection",
           "tg_now": "🔐 FLOKTRON: all open sign-ins to the page of «{name}» are closed. The next one — only by Face ID, fingerprint or phone code.",
           "tg_off": "🔓 FLOKTRON: sign-in protection of «{name}» is off. Turn it on again — on the page.",
           "again": "Did not work. Tap «Continue» once more. No luck — close the app completely and open it again.",
           "have": "This device is already added. Tap «Open» above.", "have2": "This device is already added — no need to add it twice.",
           "fail": "Did not work. Tap «Open» once more. A new device? Tap «Add this device» below.",
           "invite_old": "This link was made more than {h} h ago and no phone was added with it yet. For safety it no longer turns sign-in on. Ask your manager for a new link.",
           "tg_first": "First device of this person: {yn}. The link was made {age} ago.", "yes": "yes", "no_w": "no",
           "busy": "This link is already connected to another device. A new phone — through the manager: they turn the old one off, and the link takes one new device.",
           "hour": "Too many requests from this link. Try again in an hour.",
           "tg_bind": "⚠️ FLOKTRON: an open sign-in of «{name}» came from a browser that does not hold the key of the device it was made on ({dev}). That browser was sent back to the Face ID check.\nIt can be a copy of the sign-in on another device. It also happens when the phone's system clears the browser's storage. If the person did not just see the Face ID check — «🔐 Close sign-ins now»: every device of this person passes the check again.",
           "tg_busy": "ℹ️ FLOKTRON: on the link of «{name}» someone tried to add one more device ({dev}). No request was made: the link is already connected to {devs}.\nThe person changed the phone — «🔓 Turn off the old one», and the link takes one new device. Not them — do nothing; if it repeats, give them a new link.",
           "off_old": "🔓 Turn off the old one",
           "tg_ok": "✅ FLOKTRON: allowed ({dev}). On that device tap «Continue» within {m} min — then «key created» comes here. If it does not come, the device was not added.",
           "tg_no": "⛔ FLOKTRON: refused — the device ({dev}) was NOT added.",
           "tg_late": "⌛ FLOKTRON: the request has expired — the device was NOT added. If it is needed, ask again on the page.",
           "tg_done": "ℹ️ FLOKTRON: this request was already answered.",
           "tg_used": "ℹ️ FLOKTRON: a key was already created by this request.",
           "tg_repl": "ℹ️ FLOKTRON: this request was replaced by a newer one — answer the latest.",
           "num": "Your code: {n}. Tell it to the manager — they allow only the device with this code.",
           "tg_num": "Code: {n}. The person sees the same code on the screen. A different code or no answer — «No».",
           "tg_both": "⚠️ FLOKTRON: DIFFERENT devices ask to sign in by the link of «{name}»:\n{list}\nAsk the person which code is on their screen and tap that code (valid {m} min): the other devices are refused. "
                      "The person did not ask — «Refuse all» and give them a new link.",
           "pick": "✅ Code {n}", "none": "⛔ Refuse all", "code_w": "code",
           "tg_use_pick": "⚠️ FLOKTRON: different devices ask by this link — this button no longer decides. Answer in the last warning, by the code on the person's screen.",
           "tg_none": "⛔ FLOKTRON: every waiting request by the link of «{name}» is refused, no device was added. If the person did not send them, give them a new link.",
           "tg_mgr_no": "⛔ FLOKTRON: a manager's device is not allowed from Telegram — only from a device already added, by a recovery code or on the company computer. The device was NOT added.",
           "tg_off_one": "🔓 FLOKTRON: sign-in protection of «{name}» is off: the old device is removed. The link takes one new device: the person opens it on the new phone and taps «Turn on sign-in protection», the permission comes here.",
           "tg_warn": "⚠️ The link is older than a day. If you did not send it to this person recently — tap «No» and give a new link.",
           "h_": "h", "d_": "d",
           "restart": "Still not open after «Done»? Close the app completely (swipe it away) and open it again — it asks Face ID, fingerprint or code and lets you in."},
    "lv": {"h": "Ieejas aizsardzība",
           "off": "Pat ar jūsu saiti neviens neatvērs šo lapu bez jūsu sejas, pirksta vai tālruņa koda. Tālrunis pats izvēlas veidu: "
                  "Face ID, pirkstu nospiedumu vai ekrāna bloķēšanas kodu. Ieslēgšanu apstiprina Telegram.",
           "turn_on": "🔐 Ieslēgt ieejas aizsardzību",
           "on": "🔐 Ieslēgta: {devs}. No interneta lapa atveras tikai pēc Face ID, pirksta nospieduma vai tālruņa koda. Kamēr lietojat — "
                 "bez jautājumiem; tālrunis nolikts uz {m} min vai ilgāk — jautās atkal. Aizvērt visas ieejas uzreiz vai izslēgt — ar pogām Telegram.",
           "other": "➕ Cita ierīce? Pievienot", "lock": "Lapa ir aizvērta. Atveriet to tāpat kā tālruni: Face ID, nospiedums vai kods.",
           "open": "Atvērt", "help": "Nesanāk? Vadītājam Telegram ir poga «Izslēgt aizsardzību».",
           "new": "Jauna ierīce (cits tālrunis, dators)? Pievienojiet to — apstiprinājums atnāks Telegram.", "add": "➕ Pievienot šo ierīci",
           "no_api": "Šis pārlūks neprot ieeju ar seju, nospiedumu vai tālruņa kodu", "allowed": "Atļauts ✅ Nospiediet «Turpināt».",
           "cont": "Turpināt", "said_no": "Telegram nospieda «Nē».", "late": "Laiks beidzies — sāciet no jauna.",
           "wait": "Apstipriniet Telegram (ziņa no FLOKTRON)…", "done": "Gatavs 🔐",
            
           "https": "Ieeja ar seju, nospiedumu vai kodu darbojas tikai caur jūsu https adresi (channels.web.public_url)",
           "need_ok": "Vajadzīga atļauja Telegram", "retry": "Nesanāca — mēģiniet vēlreiz", "not_on": "Ieejas aizsardzība nav ieslēgta",
           "no_match": "Neder — mēģiniet vēlreiz", "device": "ierīce",
           "tg_ask": "🔐 FLOKTRON: lapā «{name}» grib ieslēgt ieejas aizsardzību (Face ID, nospiedums vai tālruņa kods).\n"
                     "Ierīce: {dev}.\nJūs vai jūsu cilvēks — «Atļaut» (derīgs {m} min). Ja nē — «Nē».",
           "allow": "✅ Atļaut", "no": "⛔ Nē",
           "tg_on": "🔐 FLOKTRON: atslēga izveidota — «{name}» ieejas aizsardzība ieslēgta ({dev}). Lapa atveras ar Face ID, nospiedumu vai tālruņa kodu.\n"
                    "Ja lapa vairs neatveras — «Izslēgt aizsardzību».",
           "idle": "Ieeja no šīs ierīces ir slēgta: tā nav lietota {d} dienas. Nospiediet «➕ Pievienot šo ierīci» zemāk — apstiprinājums atnāks vadītājam Telegram.",
           "idle_dev": "ieeja slēgta: nav lietota", "idle_note": " Ierīce, no kuras neviens nav ienācis {d} dienas, vairs neienāk, un to pievieno no jauna.",
           "tg_absent": "👤 FLOKTRON: «{name}» nav ienācis {d} dienas (pēdējā ieeja {last}). Vēl strādā pie jums? Ja nē — «Komanda» → cilvēks → «⏸ Atslēgt (arhīvā)». Ja atvaļinājumā vai slimo — neko nedarīt: saite pati beigs darboties pēc {m} dienām bez ieejas.",
           "tg_burn": "🔐 FLOKTRON: «{name}» nav ienācis {d} dienas (pēdējā ieeja {last}). Ieeja no ierīces «{dev}» ir slēgta, "
                      "un cilvēka saite vairs nedarbojas.\nJa cilvēks strādā tālāk: «Komanda» → cilvēks → «jauna saite», un nosūtiet to viņam.",
           "tg_idle": "🔐 FLOKTRON: ieeja lapā «{name}» no ierīces «{dev}» ir slēgta — tā nav lietota {d} dienas (pēdējā ieeja {last}).\n"
                      "Lai atgrieztu: šajā ierīcē «➕ Pievienot šo ierīci», apstiprinājums atnāks šeit.",
           "close_now": "🔐 Aizvērt ieejas tagad", "turn_off": "🔓 Izslēgt aizsardzību",
           "tg_now": "🔐 FLOKTRON: visas atvērtās ieejas «{name}» lapā aizvērtas. Nākamā — tikai ar Face ID, nospiedumu vai tālruņa kodu.",
           "tg_off": "🔓 FLOKTRON: «{name}» ieejas aizsardzība izslēgta. Ieslēgt atkal — lapā.",
           "again": "Nesanāca. Nospiediet «Turpināt» vēlreiz. Nepalīdz — pilnībā aizveriet lietotni un atveriet vēlreiz.",
           "have": "Šī ierīce jau ir pievienota. Nospiediet «Atvērt» augstāk.", "have2": "Šī ierīce jau ir pievienota — otrreiz pievienot nevajag.",
           "fail": "Nesanāca. Nospiediet «Atvērt» vēlreiz. Jauna ierīce? Nospiediet «Pievienot šo ierīci» zemāk.",
           "invite_old": "Šī saite izveidota vairāk nekā pirms {h} st. un ar to vēl nav pievienots neviens tālrunis. Drošības dēļ tā vairs neieslēdz ieejas aizsardzību. Palūdziet vadītājam jaunu saiti.",
           "tg_first": "Šī cilvēka pirmā ierīce: {yn}. Saite izveidota pirms {age}.", "yes": "jā", "no_w": "nē",
           "busy": "Šī saite jau ir pievienota citai ierīcei. Jauns tālrunis — caur vadītāju: viņš atslēdz veco, un saite pieņem vienu jaunu ierīci.",
           "hour": "No šīs saites ir pārāk daudz pieprasījumu. Mēģiniet pēc stundas.",
           "tg_bind": "⚠️ FLOKTRON: «{name}» atvērtā ieeja nāca no pārlūka, kuram nav tās ierīces atslēgas, kurā ieeja veikta ({dev}). Šis pārlūks nosūtīts atpakaļ uz Face ID pārbaudi.\nTā var būt ieejas kopija citā ierīcē. Tā notiek arī tad, ja tālruņa sistēma iztīra pārlūka krātuvi. Ja cilvēks tikko neredzēja Face ID pārbaudi — «🔐 Aizvērt ieejas tagad»: katra šī cilvēka ierīce iziet pārbaudi vēlreiz.",
           "tg_busy": "ℹ️ FLOKTRON: ar «{name}» saiti mēģināja pievienot vēl vienu ierīci ({dev}). Pieprasījums nav nosūtīts: saite jau ir pievienota {devs}.\nCilvēks nomainīja tālruni — «🔓 Atslēgt veco», un saite pieņems vienu jaunu ierīci. Ne viņš — nedariet neko; ja atkārtojas, iedodiet viņam jaunu saiti.",
           "off_old": "🔓 Atslēgt veco",
           "tg_ok": "✅ FLOKTRON: atļauts ({dev}). Tajā ierīcē {m} min laikā jāspiež «Turpināt» — tad šeit atnāks «atslēga izveidota». Ja neatnāks, ierīce nav pievienota.",
           "tg_no": "⛔ FLOKTRON: atteikts — ierīce ({dev}) NAV pievienota.",
           "tg_late": "⌛ FLOKTRON: pieprasījumam beidzies laiks — ierīce NAV pievienota. Ja vajag, pieprasiet lapā vēlreiz.",
           "tg_done": "ℹ️ FLOKTRON: uz šo pieprasījumu jau atbildēts.",
           "tg_used": "ℹ️ FLOKTRON: ar šo pieprasījumu atslēga jau izveidota.",
           "tg_repl": "ℹ️ FLOKTRON: šo pieprasījumu aizstāja jaunāks — atbildiet uz pēdējo.",
           "num": "Jūsu kods: {n}. Pasakiet to vadītājam — viņš atļaus tikai ierīci ar šo kodu.",
           "tg_num": "Kods: {n}. Cilvēks redz to pašu kodu savā ekrānā. Cits kods vai nav atbildes — «Nē».",
           "tg_both": "⚠️ FLOKTRON: ar «{name}» saiti ienākt lūdz DAŽĀDAS ierīces:\n{list}\nPajautājiet cilvēkam, kāds kods ir viņa ekrānā, un nospiediet šo kodu (derīgs {m} min): pārējām ierīcēm tiks atteikts. "
                      "Cilvēks neko nav lūdzis — «Atteikt visām» un iedodiet jaunu saiti.",
           "pick": "✅ Kods {n}", "none": "⛔ Atteikt visām", "code_w": "kods",
           "tg_use_pick": "⚠️ FLOKTRON: ar šo saiti lūdz dažādas ierīces — šī poga vairs neizšķir. Atbildiet pēdējā brīdinājumā pēc koda cilvēka ekrānā.",
           "tg_none": "⛔ FLOKTRON: visi gaidošie pieprasījumi ar «{name}» saiti ir noraidīti, neviena ierīce nav pievienota. Ja cilvēks tos nav sūtījis, iedodiet jaunu saiti.",
           "tg_mgr_no": "⛔ FLOKTRON: vadītāja ierīci no Telegram neatļauj — tikai no jau pievienotas ierīces, ar atjaunošanas kodu vai uzņēmuma datorā. Ierīce NAV pievienota.",
           "tg_off_one": "🔓 FLOKTRON: «{name}» vecā ierīce atslēgta, ieejas aizsardzība noņemta. Saite pieņems vienu jaunu ierīci: cilvēks to atver jaunajā tālrunī un spiež «Ieslēgt ieejas aizsardzību», atļauja atnāks šeit.",
           "tg_warn": "⚠️ Saite ir vecāka par dienu. Ja nesen to šim cilvēkam nesūtījāt — spiediet «Nē» un iedodiet jaunu saiti.",
           "h_": "st.", "d_": "d.",
           "restart": "Pēc «Gatavs» neatveras? Pilnībā aizveriet lietotni (pavelciet prom) un atveriet vēlreiz — tā prasīs Face ID, nospiedumu vai kodu un ielaidīs."},
    "ru": {"h": "Защита входа",
           "off": "Даже с вашей ссылкой никто не откроет эту страницу без вашего лица, пальца или кода телефона. Телефон сам выберет способ: "
                  "Face ID, отпечаток или код блокировки экрана. Включение подтверждается в Telegram.",
           "turn_on": "🔐 Включить защиту входа",
           "on": "🔐 Включена: {devs}. Через интернет страница открывается только после Face ID, отпечатка или кода телефона. Пока пользуетесь — "
                 "без вопросов; отложили телефон на {m} мин и дольше — спросит снова. Закрыть все входы сразу или отключить — кнопками в Telegram.",
           "other": "➕ Другое устройство? Добавить", "lock": "Страница закрыта. Откройте так же, как телефон: Face ID, отпечаток или код.",
           "open": "Открыть", "help": "Не получается? У управляющего в Telegram есть кнопка «Отключить защиту».",
           "new": "Это новое устройство (другой телефон, компьютер)? Добавьте его — подтверждение придёт в Telegram.", "add": "➕ Добавить это устройство",
           "no_api": "Этот браузер не умеет вход по лицу, отпечатку или коду телефона", "allowed": "Разрешено ✅ Нажмите «Продолжить».",
           "cont": "Продолжить", "said_no": "В Telegram нажали «Нет».", "late": "Время вышло — начните заново.",
           "wait": "Подтвердите в Telegram (сообщение от FLOKTRON)…", "done": "Готово 🔐",
            
           "https": "Вход по лицу, отпечатку или коду работает только через ваш https-адрес (channels.web.public_url)",
           "need_ok": "Нужно разрешение в Telegram", "retry": "Не получилось", "not_on": "Защита входа не включена",
           "no_match": "Не подошло — попробуйте ещё раз", "device": "устройство",
           "tg_ask": "🔐 FLOKTRON: на странице «{name}» хотят включить защиту входа (Face ID, отпечаток или код телефона).\n"
                     "Устройство: {dev}.\nВы или ваш человек — «Разрешить» (действует {m} мин). Если нет — «Нет».",
           "allow": "✅ Разрешить", "no": "⛔ Нет",
           "tg_on": "🔐 FLOKTRON: ключ создан — защита входа «{name}» включена ({dev}). Страница открывается по Face ID, отпечатку или коду телефона.\n"
                    "Если страница перестанет открываться — «Отключить защиту».",
           "idle": "Вход с этого устройства закрыт: им не пользовались {d} дн. Нажмите «➕ Добавить это устройство» ниже — подтверждение придёт управляющему в Telegram.",
           "idle_dev": "вход закрыт: не пользовались", "idle_note": " Устройство, с которого не входили {d} дн., входить перестаёт, и его добавляют заново.",
           "tg_absent": "👤 FLOKTRON: «{name}» не входил {d} дн. (последний вход {last}). Ещё работает у вас? Если нет — «Команда» → человек → «⏸ Отключить (в архив)». Если в отпуске или на больничном — ничего не делать: ссылка сама перестанет работать через {m} дн. без входа.",
           "tg_burn": "🔐 FLOKTRON: «{name}» не входил {d} дн. (последний вход {last}). Вход с устройства «{dev}» закрыт, "
                      "ссылка человека больше не работает.\nЕсли человек работает дальше: «Команда» → человек → «новая ссылка», и отправьте её ему.",
           "tg_idle": "🔐 FLOKTRON: вход на страницу «{name}» с устройства «{dev}» закрыт — им не пользовались {d} дн. (последний вход {last}).\n"
                      "Вернуть: на этом устройстве «➕ Добавить это устройство», подтверждение придёт сюда.",
           "close_now": "🔐 Закрыть входы сейчас", "turn_off": "🔓 Отключить защиту",
           "tg_now": "🔐 FLOKTRON: все открытые входы на страницу «{name}» закрыты. Следующий — только по Face ID, отпечатку или коду телефона.",
           "tg_off": "🔓 FLOKTRON: защита входа «{name}» отключена. Включить снова — на странице.",
           "again": "Не получилось. Нажмите «Продолжить» ещё раз. Если не помогает, закройте приложение полностью и откройте снова.",
           "have": "Это устройство уже добавлено. Нажмите «Открыть» выше.", "have2": "Это устройство уже добавлено — добавлять второй раз не нужно.",
           "fail": "Не получилось. Нажмите «Открыть» ещё раз. Новое устройство? Нажмите «Добавить это устройство» ниже.",
           "invite_old": "Эта ссылка выдана больше {h} ч назад, и по ней ещё не добавлен ни один телефон. Для безопасности она больше не включает защиту входа. Попросите у управляющего новую ссылку.",
           "tg_first": "Первое устройство этого человека: {yn}. Ссылка выдана {age} назад.", "yes": "да", "no_w": "нет",
           "busy": "Эта ссылка уже подключена к другому устройству. Новый телефон — через управляющего: он отключит старый, и ссылка примет одно новое устройство.",
           "hour": "Слишком много запросов с этой ссылки. Попробуйте через час.",
           "tg_bind": "⚠️ FLOKTRON: открытый вход «{name}» пришёл из браузера, у которого нет ключа того устройства, на котором вход был сделан ({dev}). Этот браузер отправлен обратно на проверку Face ID.\nЭто может быть копия входа на другом устройстве. Так бывает и когда система телефона очищает хранилище браузера. Если человек только что не видел проверку Face ID — «🔐 Закрыть входы сейчас»: каждое устройство этого человека пройдёт проверку заново.",
           "tg_busy": "ℹ️ FLOKTRON: по ссылке «{name}» пытались добавить ещё одно устройство ({dev}). Запрос не отправлен: ссылка уже подключена к {devs}.\nЧеловек сменил телефон — «🔓 Отключить старый», и ссылка примет одно новое устройство. Не он — ничего не делайте; если повторяется — выдайте ему новую ссылку.",
           "off_old": "🔓 Отключить старый",
           "tg_ok": "✅ FLOKTRON: разрешено ({dev}). На том устройстве нужно нажать «Продолжить» в течение {m} мин — тогда сюда придёт «ключ создан». Не придёт — устройство не добавлено.",
           "tg_no": "⛔ FLOKTRON: отказано — устройство ({dev}) НЕ добавлено.",
           "tg_late": "⌛ FLOKTRON: запрос истёк — устройство НЕ добавлено. Если нужно — пусть попросят на странице снова.",
           "tg_done": "ℹ️ FLOKTRON: на этот запрос уже ответили.",
           "tg_used": "ℹ️ FLOKTRON: по этому запросу ключ уже создан.",
           "tg_repl": "ℹ️ FLOKTRON: этот запрос заменён более новым — отвечайте на последний.",
           "num": "Ваш код: {n}. Назовите его управляющему — он разрешит только устройство с этим кодом.",
           "tg_num": "Код: {n}. Человек видит тот же код у себя на экране. Код другой или человек не отвечает — «Нет».",
           "tg_both": "⚠️ FLOKTRON: по ссылке «{name}» просят войти РАЗНЫЕ устройства:\n{list}\nСпросите человека, какой код у него на экране, и нажмите этот код (действует {m} мин): остальным будет отказано. "
                      "Человек ничего не запрашивал — «Отказать всем» и выдайте новую ссылку.",
           "pick": "✅ Код {n}", "none": "⛔ Отказать всем", "code_w": "код",
           "tg_use_pick": "⚠️ FLOKTRON: по этой ссылке просят разные устройства — эта кнопка уже не решает. Ответьте в последнем предупреждении, по коду на экране человека.",
           "tg_none": "⛔ FLOKTRON: все ожидающие запросы по ссылке «{name}» отклонены, ни одно устройство не добавлено. Если человек их не отправлял, выдайте ему новую ссылку.",
           "tg_mgr_no": "⛔ FLOKTRON: устройство управляющего из Telegram не разрешается — только с уже добавленного устройства, кодом восстановления или на компьютере фирмы. Устройство НЕ добавлено.",
           "tg_off_one": "🔓 FLOKTRON: старое устройство «{name}» отключено, защита входа снята. Ссылка примет одно новое устройство: человек открывает её на новом телефоне и нажимает «Включить защиту входа», разрешение придёт сюда.",
           "tg_warn": "⚠️ Ссылке больше суток. Если вы не отправляли её этому человеку недавно — нажмите «Нет» и выдайте новую ссылку.",
           "h_": "ч", "d_": "дн.",
           "restart": "Не открылось после «Готово»? Закройте приложение полностью (смахните вверх) и откройте снова — спросит Face ID, отпечаток или код и пустит."},
}
# 0.99.26: a manager's own sign-in protection is not decided by a Telegram button once a device was added
MGR = {"en": {"ask": "🔐 FLOKTRON: a new device wants to sign in as the manager «{name}».\nDevice: {dev}.\n"
                     "There is no button here: a manager's device is allowed from a device that is already added (open your page — the question "
                     "is at the top, the answer is signed by Face ID / fingerprint / code) or on the company computer:\n"
                     "python3 scripts/passkey.py allow\nNot you? Do nothing — the request ends in {m} min.",
              "off": "🔓 FLOKTRON: sign-in protection of the manager «{name}» is not turned off from Telegram. On the company computer:\n"
                     "python3 scripts/passkey.py off {id}",
              "wait": "Confirm on a device that is already added (the question is at the top of your page) or on the company computer…",
              "what": "let a new device sign in as a manager", "text": "«{name}» — {dev}. Asked from the page at {at}.",
              "note": "Asked from the page, not on the company computer. The answer is signed by this phone (Face ID / fingerprint / code). Not you — «No».",
              "gate": "\nUntil a device of a manager signs in again, questions of the confirmation of actions wait: there are no Telegram buttons for them.",
              "code_hint": "Neither at hand — a recovery code can be typed on the new device.\n",
              "code_ph": "Recovery code", "code_btn": "Use the code", "code_fail": "It did not work",
              "code_locked": "The lockdown is on — recovery codes do not work now", "code_stale": "The request is out of date — start again",
              "code_none": "There are no recovery codes", "code_many": "Too many wrong codes — the field is closed for an hour",
              "code_bad": "Wrong code", "code_bad_last": "Wrong code. The field is closed for an hour.",
              "code_tg_bad": "⚠️ FLOKTRON: a wrong recovery code was typed on the page of the manager «{name}» ({n} of {max} in an hour).\nDevice: {dev}.\n{closed}"
                             "Not you? On the company computer: python3 scripts/lockdown.py on, or python3 scripts/passkey.py codes-off",
              "code_tg_closed": "The field is closed for an hour. ",
              "code_tg_ok": "🔐 FLOKTRON: a new device of the manager «{name}» was allowed by a recovery code.\nDevice: {dev}.\nCodes left: {left}.\n"
                            "Not you? On the company computer at once: python3 scripts/lockdown.py on, then python3 scripts/passkey.py list and codes-off."},
       "lv": {"ask": "🔐 FLOKTRON: jauna ierīce grib ienākt kā vadītājs «{name}».\nIerīce: {dev}.\n"
                     "Pogas šeit nav: vadītāja ierīci atļauj no jau pievienotas ierīces (atveriet savu lapu — jautājums ir augšā, atbildi "
                     "paraksta Face ID / nospiedums / kods) vai uzņēmuma datorā:\n"
                     "python3 scripts/passkey.py allow\nNe jūs? Nedariet neko — pieprasījums beidzas pēc {m} min.",
              "off": "🔓 FLOKTRON: vadītāja «{name}» ieejas aizsardzību no Telegram neizslēdz. Uzņēmuma datorā:\n"
                     "python3 scripts/passkey.py off {id}",
              "wait": "Apstipriniet no jau pievienotas ierīces (jautājums ir jūsu lapas augšā) vai uzņēmuma datorā…",
              "what": "ļaut jaunai ierīcei ienākt kā vadītājam", "text": "«{name}» — {dev}. Pieprasīts no lapas {at}.",
              "note": "Pieprasīts no lapas, nevis uzņēmuma datorā. Atbildi paraksta šis tālrunis (Face ID / nospiedums / kods). Ne jūs — «Nē».",
              "gate": "\nKamēr vadītāja ierīce nav ienākusi no jauna, darbību apstiprināšanas jautājumi gaida: Telegram pogu tiem nav.",
              "code_hint": "Nav ne viena, ne otra — jaunajā ierīcē var ievadīt atjaunošanas kodu.\n",
              "code_ph": "Atjaunošanas kods", "code_btn": "Ievadīt kodu", "code_fail": "Neizdevās",
              "code_locked": "Ieslēgta bloķēšana — atjaunošanas kodi pašlaik nedarbojas", "code_stale": "Pieprasījums ir novecojis — sāciet no jauna",
              "code_none": "Atjaunošanas kodu nav", "code_many": "Pārāk daudz nepareizu kodu — ievade slēgta uz stundu",
              "code_bad": "Nepareizs kods", "code_bad_last": "Nepareizs kods. Ievade slēgta uz stundu.",
              "code_tg_bad": "⚠️ FLOKTRON: vadītāja «{name}» lapā ievadīts nepareizs atjaunošanas kods ({n} no {max} stundā).\nIerīce: {dev}.\n{closed}"
                             "Ne jūs? Uzņēmuma datorā: python3 scripts/lockdown.py on vai python3 scripts/passkey.py codes-off",
              "code_tg_closed": "Ievade slēgta uz stundu. ",
              "code_tg_ok": "🔐 FLOKTRON: vadītāja «{name}» jauna ierīce atļauta ar atjaunošanas kodu.\nIerīce: {dev}.\nAtlikuši kodi: {left}.\n"
                            "Ne jūs? Uzņēmuma datorā uzreiz: python3 scripts/lockdown.py on, pēc tam python3 scripts/passkey.py list un codes-off."},
       "ru": {"ask": "🔐 FLOKTRON: новое устройство хочет входить как управляющий «{name}».\nУстройство: {dev}.\n"
                     "Кнопки здесь нет: устройство управляющего разрешают с уже добавленного устройства (откройте свою страницу — вопрос "
                     "наверху, ответ подписывает Face ID / отпечаток / код) или на компьютере фирмы:\n"
                     "python3 scripts/passkey.py allow\nНе вы? Ничего не делайте — запрос закончится через {m} мин.",
              "off": "🔓 FLOKTRON: защита входа управляющего «{name}» из Telegram не отключается. На компьютере фирмы:\n"
                     "python3 scripts/passkey.py off {id}",
              "wait": "Подтвердите с уже добавленного устройства (вопрос наверху вашей страницы) или на компьютере фирмы…",
              "what": "разрешить новому устройству входить как управляющий", "text": "«{name}» — {dev}. Запрошено со страницы в {at}.",
              "note": "Запрошено со страницы, не на компьютере фирмы. Ответ подписывает этот телефон (Face ID / отпечаток / код). Не вы — «Нет».",
              "gate": "\nПока устройство управляющего не войдёт заново, вопросы подтверждения действий ждут: кнопок Telegram для них нет.",
              "code_hint": "Нет ни того, ни другого — на новом устройстве можно ввести код восстановления.\n",
              "code_ph": "Код восстановления", "code_btn": "Ввести код", "code_fail": "Не получилось",
              "code_locked": "Включена блокировка — коды восстановления сейчас не действуют", "code_stale": "Запрос устарел — начните заново",
              "code_none": "Кодов восстановления нет", "code_many": "Слишком много неверных кодов — ввод закрыт на час",
              "code_bad": "Неверный код", "code_bad_last": "Неверный код. Ввод закрыт на час.",
              "code_tg_bad": "⚠️ FLOKTRON: на странице управляющего «{name}» ввели неверный код восстановления ({n} из {max} за час).\nУстройство: {dev}.\n{closed}"
                             "Не вы? На компьютере фирмы: python3 scripts/lockdown.py on или python3 scripts/passkey.py codes-off",
              "code_tg_closed": "Ввод закрыт на час. ",
              "code_tg_ok": "🔐 FLOKTRON: новое устройство управляющего «{name}» разрешено кодом восстановления.\nУстройство: {dev}.\nОсталось кодов: {left}.\n"
                            "Не вы? На компьютере фирмы сразу: python3 scripts/lockdown.py on, затем python3 scripts/passkey.py list и codes-off."}}

# When a manager has a device, every new device is allowed and every old one is turned off on the manager's page, with the
# signature of that device. Telegram only tells. These words stand in for the ones above.
ONPAGE = {
    "en": {"off": "Even with your link, nobody opens this page without your face, finger or phone code. The phone picks the way: "
                  "Face ID, a fingerprint or the screen-lock code. The manager allows the device.",
           "on": "🔐 On: {devs}. From the internet the page opens only after Face ID, a fingerprint or the phone code. While you use it — "
                 "no questions; the phone put away for {m} min or more — it asks again.",
           "help": "Does not work? «Add this device» is below.", "new": "A new device (another phone, a computer)? Add it — the manager allows it.",
           "said_no": "The manager answered «No».", "wait": "Waiting for the manager's answer…", "need_ok": "The manager's permission is needed",
           "idle": "Sign-in from this device is closed: it was not used for {d} days. Tap «➕ Add this device» below — the manager allows it.",
           "tg_ask": "🔐 FLOKTRON: a device asks to sign in to the page of «{name}».\nDevice: {dev}.\nThe question is at the top of your page, valid {m} min.",
           "tg_both": "⚠️ FLOKTRON: DIFFERENT devices ask to sign in by the link of «{name}»:\n{list}\nAsk the person which code is on their screen. "
                      "The questions are at the top of your page, valid {m} min: allow only that code.",
           "tg_on": "🔐 FLOKTRON: key created — sign-in protection is on for «{name}» ({dev}). The page opens by Face ID, fingerprint or phone code.",
           "tg_idle": "🔐 FLOKTRON: sign-in to the page of «{name}» from the device «{dev}» is closed — it was not used for {d} days (last sign-in {last}).\n"
                      "To bring it back: «➕ Add this device» on that device; the question comes to your page.",
           "tg_busy": "ℹ️ FLOKTRON: on the link of «{name}» someone tried to add one more device ({dev}). The link is already connected to {devs}.\n"
                      "The question about the old device is at the top of your page.",
           "tg_moved": "ℹ️ FLOKTRON: this is decided at the top of your page, not in Telegram. Nothing has changed.",
           "p_what": "let a new device sign in", "p_text": "«{name}» — {dev}. Asked from the page at {at}.",
           "p_both": "DIFFERENT devices ask by this link. Allow only the code the person sees on their screen.",
           "p_num": "The person sees the same code on their screen.",
           "o_what": "turn off the old device", "o_text": "«{name}»: a new device asks by the link — {devs}. Connected now: {old}.\n"
                     "«Allow» — the old device no longer signs in, the link takes one new device."},
    "lv": {"off": "Pat ar jūsu saiti neviens neatvērs šo lapu bez jūsu sejas, pirksta vai tālruņa koda. Tālrunis pats izvēlas veidu: "
                  "Face ID, pirkstu nospiedumu vai ekrāna bloķēšanas kodu. Ierīci atļauj vadītājs.",
           "on": "🔐 Ieslēgta: {devs}. No interneta lapa atveras tikai pēc Face ID, pirksta nospieduma vai tālruņa koda. Kamēr lietojat — "
                 "bez jautājumiem; tālrunis nolikts uz {m} min vai ilgāk — jautās atkal.",
           "help": "Neizdodas? «Pievienot šo ierīci» ir zemāk.", "new": "Jauna ierīce (cits tālrunis, dators)? Pievienojiet to — atļauj vadītājs.",
           "said_no": "Vadītājs atbildēja «Nē».", "wait": "Gaida vadītāja atbildi…", "need_ok": "Vajadzīga vadītāja atļauja",
           "idle": "Ieeja no šīs ierīces ir slēgta: tā nav lietota {d} dienas. Nospiediet «➕ Pievienot šo ierīci» zemāk — atļauj vadītājs.",
           "tg_ask": "🔐 FLOKTRON: ierīce lūdz ieeju lapā «{name}».\nIerīce: {dev}.\nJautājums ir jūsu lapas augšā, derīgs {m} min.",
           "tg_both": "⚠️ FLOKTRON: ar «{name}» saiti ienākt lūdz DAŽĀDAS ierīces:\n{list}\nPajautājiet cilvēkam, kāds kods ir viņa ekrānā. "
                      "Jautājumi ir jūsu lapas augšā, derīgi {m} min: atļaujiet tikai šo kodu.",
           "tg_on": "🔐 FLOKTRON: atslēga izveidota — «{name}» ieejas aizsardzība ieslēgta ({dev}). Lapa atveras ar Face ID, nospiedumu vai tālruņa kodu.",
           "tg_idle": "🔐 FLOKTRON: ieeja lapā «{name}» no ierīces «{dev}» ir slēgta — tā nav lietota {d} dienas (pēdējā ieeja {last}).\n"
                      "Lai atgrieztu: šajā ierīcē «➕ Pievienot šo ierīci»; jautājums parādīsies jūsu lapā.",
           "tg_busy": "ℹ️ FLOKTRON: ar «{name}» saiti mēģināja pievienot vēl vienu ierīci ({dev}). Saite jau ir pievienota {devs}.\n"
                      "Jautājums par veco ierīci ir jūsu lapas augšā.",
           "tg_moved": "ℹ️ FLOKTRON: to izlemj jūsu lapas augšā, nevis Telegram. Nekas nav mainīts.",
           "p_what": "ļaut ienākt jaunai ierīcei", "p_text": "«{name}» — {dev}. Pieprasīts no lapas {at}.",
           "p_both": "Ar šo saiti lūdz DAŽĀDAS ierīces. Atļaujiet tikai to kodu, ko cilvēks redz savā ekrānā.",
           "p_num": "Cilvēks redz to pašu kodu savā ekrānā.",
           "o_what": "atslēgt veco ierīci", "o_text": "«{name}»: ar saiti lūdz jauna ierīce — {devs}. Tagad pievienota: {old}.\n"
                     "«Atļaut» — vecā ierīce vairs neienāk, saite pieņem vienu jaunu ierīci."},
    "ru": {"off": "Даже с вашей ссылкой никто не откроет эту страницу без вашего лица, пальца или кода телефона. Телефон сам выберет способ: "
                  "Face ID, отпечаток или код блокировки экрана. Устройство разрешает управляющий.",
           "on": "🔐 Включена: {devs}. Через интернет страница открывается только после Face ID, отпечатка или кода телефона. Пока пользуетесь — "
                 "без вопросов; отложили телефон на {m} мин и дольше — спросит снова.",
           "help": "Не получается? «Добавить это устройство» — ниже.", "new": "Это новое устройство (другой телефон, компьютер)? Добавьте его — разрешает управляющий.",
           "said_no": "Управляющий ответил «Нет».", "wait": "Ждёт ответа управляющего…", "need_ok": "Нужно разрешение управляющего",
           "idle": "Вход с этого устройства закрыт: им не пользовались {d} дн. Нажмите «➕ Добавить это устройство» ниже — разрешает управляющий.",
           "tg_ask": "🔐 FLOKTRON: устройство просит вход на страницу «{name}».\nУстройство: {dev}.\nВопрос — наверху вашей страницы, действует {m} мин.",
           "tg_both": "⚠️ FLOKTRON: по ссылке «{name}» просят вход РАЗНЫЕ устройства:\n{list}\nСпросите человека, какой код у него на экране. "
                      "Вопросы — наверху вашей страницы, действуют {m} мин: разрешите только этот код.",
           "tg_on": "🔐 FLOKTRON: ключ создан — защита входа «{name}» включена ({dev}). Страница открывается по Face ID, отпечатку или коду телефона.",
           "tg_idle": "🔐 FLOKTRON: вход на страницу «{name}» с устройства «{dev}» закрыт — им не пользовались {d} дн. (последний вход {last}).\n"
                      "Вернуть: на этом устройстве «➕ Добавить это устройство»; вопрос появится на вашей странице.",
           "tg_busy": "ℹ️ FLOKTRON: по ссылке «{name}» пытались добавить ещё одно устройство ({dev}). Ссылка уже подключена к {devs}.\n"
                      "Вопрос о старом устройстве — наверху вашей страницы.",
           "tg_moved": "ℹ️ FLOKTRON: это решается наверху вашей страницы, не в Telegram. Ничего не изменилось.",
           "p_what": "разрешить вход новому устройству", "p_text": "«{name}» — {dev}. Запрошено со страницы в {at}.",
           "p_both": "По этой ссылке просят РАЗНЫЕ устройства. Разрешите только тот код, который человек видит на своём экране.",
           "p_num": "Человек видит тот же код на своём экране.",
           "o_what": "отключить старое устройство", "o_text": "«{name}»: по ссылке просит вход новое устройство — {devs}. Сейчас подключено: {old}.\n"
                     "«Разрешить» — старое устройство больше не входит, ссылка примет одно новое."}}

OFF_NO_H = 1       # «No» about the old device — the question does not come back for this long
ASK_MIN = 10       # «Allow» in Telegram is valid 10 minutes
BUSY_NOTE_H = 24   # 0.99.51: a try to add one more device to a connected link — one line to the manager at most this often
CODE_N = 10        # 0.99.27: recovery codes of a manager — how many in a set
CODE_BAD = 5       # wrong codes in an hour before the field closes
CODE_ABC = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O and 1/I — not mixed up on paper


def code_norm(s):
    return "".join(ch for ch in str(s or "").upper() if ch in CODE_ABC)[:40]


def code_hash(salt, code):
    return hashlib.sha256(f"pk-code|{salt}|{code}".encode()).hexdigest()

JS_B64 = ("function b2u(b){b=new Uint8Array(b);var s='';for(var i=0;i<b.length;i++)s+=String.fromCharCode(b[i]);"
          "return btoa(s).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'')}"
          "function u2b(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';var b=atob(s),a=new Uint8Array(b.length);"
          "for(var i=0;i<b.length;i++)a[i]=b.charCodeAt(i);return a.buffer}"
          "function inn(x){try{sessionStorage.setItem('fk-pk',String(Date.now()))}catch(e){}if(!x||!x.go){location.reload();return}"
          "var q=location.search.replace(/([?&])pk=[^&]*&?/,'$1').replace(/[?&]$/,'');location.replace(location.pathname+q+(q?'&':'?')+'pk='+encodeURIComponent(x.go)+location.hash)}"
          "function nt(k,e){try{fp('/m/pk/note',{k:k,e:(e&&e.name)||''})}catch(_){}}"
          "function fp(p,d){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d||{})}).then(function(r){return r.json()})}")


# 1.1.15: a key of this browser. Made once, kept in IndexedDB as a CryptoKey that a script cannot export; the server
# holds the public half. bkey() → {k: the pair, p: the public half}; bprove() → true when the server took the proof; it throws «again» when the server restarted in between.
JS_BIND = ("function bdb(){return new Promise(function(ok,no){var r;try{r=indexedDB.open('fk-dev',1)}catch(e){no(e);return}"
           "r.onupgradeneeded=function(){r.result.createObjectStore('k')};r.onsuccess=function(){ok(r.result)};r.onerror=function(){no(r.error)}})}"
           "function bget(){return bdb().then(function(d){return new Promise(function(ok,no){var q=d.transaction('k').objectStore('k').get('p');"
           "q.onsuccess=function(){ok(q.result||null)};q.onerror=function(){no(q.error)}})})}"
           "function bkey(){return bget().then(function(v){if(v&&v.k&&v.p)return v;"
           "return crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},false,['sign']).then(function(k){"
           "return crypto.subtle.exportKey('raw',k.publicKey).then(function(p){var o={k:k.privateKey,p:b2u(p)};"
           "return bdb().then(function(d){return new Promise(function(ok,no){var t=d.transaction('k','readwrite');t.objectStore('k').put(o,'p');"
           "t.oncomplete=function(){ok(o)};t.onerror=function(){no(t.error)}})})})})})}"
           "function bprove(){return bget().then(function(v){if(!v||!v.k)return false;return fp('/m/pk/bind-ch').then(function(c){"
           "if(!c||!c.ok)return !!(c&&c.skip);return crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},v.k,u2b(c.c)).then(function(s){"
           "return fp('/m/pk/bind',{s:b2u(s)}).then(function(x){if(x&&x.again)throw {name:'again'};return !!(x&&x.ok)})})})})}")


def _js(v):
    return json.dumps(v, ensure_ascii=False).replace("<", "\\u003c")


def dt_hash(v):
    """1.1.28: the mark a browser makes for itself; only its hash is kept. "" — the browser sent none."""
    v = str(v or "")[:100]
    return hashlib.sha256(f"pk-dt|{v}".encode()).hexdigest()[:32] if len(v) >= 16 else ""


def pending(a, now=None):
    """1.1.28: a request that can still become a device: it waits, or it is allowed and not used yet."""
    now = now or time.time()
    if a.get("state") in ("wait", "both"):
        return a.get("at", 0) >= now - ASK_MIN * 60
    return a.get("state") == "ok" and a.get("until", 0) >= now


def live(creds):
    """The keys that still sign in (0.85.4: without the ones closed after idle_days)."""
    return [x for x in creds or [] if not x.get("exp")]


LOCKS = {}


class Passkeys:
    def __init__(self, cfg, guard=None):
        self.cfg = cfg
        self.guard = guard
        pk = ((cfg.get("channels") or {}).get("web") or {}).get("passkey") or {}
        self.idle = float(pk.get("idle_min") or 10)
        self.hours = float(pk.get("hours") or 12)
        self.required = pk.get("required") is not False   # 0.44: from outside the page opens only with sign-in protection, for everyone
        inv = pk.get("invite_hours", 24)
        self.invite = float(24 if inv is None or inv is True else (inv or 0))   # 0.99.11: a link turns sign-in on only this long (0 — no limit)
        self.path = os.path.join(C.data_dir(cfg), "passkeys.json")
        self.lock = LOCKS.setdefault(self.path, threading.RLock())   # one lock per file, not per object: scripts/team.py makes its own
        self.ch = {}             # pid → [(challenge, until, "create" | "get"), …] — several at once: the page asks ahead of the tap
        self.noted = {}          # pid → the time of the last «the phone refused» line
        import action_gate
        self.mgr_tg = pk.get("manager_telegram") is True and action_gate._settings(action_gate.in_force(cfg, look=True)[0])["tg"]   # 0.99.26: True — a manager's protection is decided by Telegram buttons, as before
        self.days = idle_days(cfg)   # 0.85.4: a device not used for that many days stops signing in (0 — off)
        self.rdays = remind_days(cfg)   # 1.0.3: a person who is not a manager, no sign-in this many days → «still works with you?» to the manager
        self.mdays = member_days(cfg)   # 1.0.1: a person who is not a manager — this many days, then the link is replaced too (0 — as idle_days)
        self.swept = 0
        self.one = pk.get("one_device") is not False   # 0.99.51: a person's link that has a device adds no other one (a manager's — as before)
        self.ask_hour = int(pk.get("ask_hour") or 3)    # 0.99.51: requests from one link in an hour
        bm = pk.get("bind_min", 5)
        self.bind = float(5 if bm is None or bm is True else (bm or 0))   # 1.1.15: a sign-in tied to the device proves the device this often (0 — off)
        self.tk = {}             # 0.99.3: one-time pass after Face ID → (pid, until); the next page load opens by it, not by the cookie of a fetch

    def t(self):
        lang = C.lang_of(self.cfg)
        lang = lang if lang in TEXT else "en"
        return {**TEXT[lang], **ONPAGE[lang]} if self.by_page() else TEXT[lang]

    def by_page(self):
        """A manager has a device (a closed one too) → who may sign in is decided only on the manager's page, with the
        signature of that device, or on the company computer. Telegram only tells about it: whoever holds the manager's
        Telegram account gets nobody's page. No manager with a device yet, or `manager_telegram: true` — buttons."""
        if self.mgr_tg:
            return False
        with self.lock:
            creds = self.load()["creds"]
        return any(u.get("manager") and creds.get(pid) for pid, u in C.people(self.cfg).items())

    def load(self):
        st = C._read_json(self.path)
        for k in ("creds", "asks", "epoch"):
            st.setdefault(k, {})
        return st

    def save(self, st):
        C._write_json(self.path, st)

    def enabled(self, pid):
        """A key exists, a closed one too: the page from outside stays behind the check."""
        with self.lock:
            return bool(self.load()["creds"].get(pid))

    def m(self):
        return MGR.get(C.lang_of(self.cfg)) or MGR["en"]

    def busy(self, pid, creds=None):
        """0.99.51: one link — one device. A person (not a manager) whose link already has a live key gets no «Add»:
        a forwarded link does not ask the manager again and again. To change the phone the manager turns the old one
        off («🔓 Turn off the old one»), then the link takes one new device. A key closed after idle_days does not count."""
        if not self.one or (C.people(self.cfg).get(pid) or {}).get("manager"):
            return False
        if creds is None:
            with self.lock:
                creds = self.load()["creds"].get(pid)
        return bool(live(creds))

    def strict(self, pid):
        """0.99.26: a manager who already has a device (a closed one too). Adding a device for them and turning their
        protection off is no longer decided by a Telegram button: only by a device already added (a signed answer on
        the page) or on the company computer (`passkey.py allow` / `off`). Otherwise whoever holds the manager's
        Telegram account could remove the phone check and put their own phone in its place."""
        if self.mgr_tg:
            return False
        return bool((C.people(self.cfg).get(pid) or {}).get("manager")) and self.enabled(pid)

    @staticmethod
    def dev_fp(aid, a):
        num = f"|{a['num']}" if a.get("num") else ""
        return hashlib.sha256(f"pk-add|{aid}|{a.get('pid')}|{a.get('dev')}{num}".encode()).hexdigest()[:32]

    def dev_waiting(self, now=None):
        """What waits for a manager's signed answer at the top of their page (scripts/channels_web.py) → [(id, fingerprint,
        what, text)]: «d-…» — a device wants to sign in (a manager's; anybody's when by_page()), «o-…» — a link that has a
        device is asked for by another one: turn the old one off?"""
        now, page = now or time.time(), self.by_page()
        m, people, t = self.m(), C.people(self.cfg), self.t()
        with self.lock:
            st = self.load()
        out = []
        for aid, a in sorted(st["asks"].items()):
            if a.get("at", 0) <= now - ASK_MIN * 60 or a.get("state") not in ("wait", "both"):
                continue
            u, at = people.get(a.get("pid")) or {}, time.strftime("%H:%M", time.localtime(a.get("at", 0)))
            if a.get("strict"):
                if a["state"] == "wait":
                    out.append(("d-" + aid, self.dev_fp(aid, a), m["what"],
                                m["text"].format(name=u.get("name") or a.get("pid"), dev=a.get("dev") or t["device"], at=at)))
            elif page and u:
                txt = t["p_text"].format(name=u["name"], dev=self._named(a), at=at) + "\n" + (t["p_both"] if a["state"] == "both" else t["p_num"])
                txt += "\n" + t["tg_first"].format(yn=t["no_w"] if st["creds"].get(a["pid"]) else t["yes"], age=self.age_text(u))
                out.append(("d-" + aid, self.dev_fp(aid, a), t["p_what"], txt))
        for pid, o in sorted((st.get("offs") or {}).items()) if page else ():
            old = live(st["creds"].get(pid))
            if pid in people and old and not o.get("no") and o.get("at", 0) > now - BUSY_NOTE_H * 3600 and self.busy(pid, old):
                out.append(("o-" + o["id"], self._off_fp(pid, o, old), t["o_what"], t["o_text"].format(
                    name=people[pid]["name"], devs="; ".join(o["devs"]), old=", ".join(x.get("dev") or t["device"] for x in old))))
        return out

    @staticmethod
    def _off_fp(pid, o, old):
        """The answer is about this person, these new devices and exactly the devices connected now."""
        return hashlib.sha256(json.dumps(["pk-off", o["id"], pid, o["devs"], [x["id"] for x in old]], ensure_ascii=False).encode()).hexdigest()[:32]

    def _off_note(self, st, pid, dev, now):
        """Another device came by a link that has one: the question for the manager's page (the caller saves). At most three
        devices are named; after «No» it is quiet for OFF_NO_H."""
        lst = st.setdefault("offs", {})
        o = lst.get(pid)
        if o and o.get("no", 0) > now - OFF_NO_H * 3600:
            return
        if not o or o.get("no") or o.get("at", 0) <= now - BUSY_NOTE_H * 3600:
            o = lst[pid] = {"id": secrets.token_hex(4), "at": now, "devs": []}
        if dev not in o["devs"] and len(o["devs"]) < 3:
            o["devs"].append(dev)

    def _drop(self, st, pid):
        """Every device of a person is removed, every open sign-in is closed (the caller saves), notifications stop."""
        st["creds"].pop(pid, None)
        for k in ("offs", "bind"):
            (st.get(k) or {}).pop(pid, None)
        st["epoch"][pid] = int(st["epoch"].get(pid, 0)) + 1
        C.drop_signals(self.cfg, pid)

    def gone(self, pid):
        """The person was switched off or taken out: their devices and waiting requests go. Back from the archive — a new link
        and a new device."""
        with self.lock:
            st = self.load()
            self._drop(st, pid)
            for a in [k for k, v in st["asks"].items() if v.get("pid") == pid]:
                st["asks"].pop(a)
            self.save(st)

    def close(self, pid):
        """Every open sign-in of a person stops: the next one — only by the phone check."""
        with self.lock:
            st = self.load()
            st["epoch"][pid] = int(st["epoch"].get(pid, 0)) + 1
            self.save(st)
        C.drop_signals(self.cfg, pid)                 # signed out — nothing comes to those devices until the next sign-in

    def off_decide(self, oid, yes):
        """The signed answer about the old device."""
        with self.lock:
            st = self.load()
            pid = next((p for p, o in (st.get("offs") or {}).items() if o.get("id") == oid and not o.get("no")), None)
            if not pid:
                return False
            if yes:
                self._drop(st, pid)
            else:
                st["offs"][pid]["no"] = time.time()
            self.save(st)
        return True

    @staticmethod
    def _rivals(st, aid, now=None):
        """1.1.28: the other requests by the same link that can still become a device (a manager's strict ones are apart)."""
        pid = (st["asks"].get(aid) or {}).get("pid")
        return [v for k, v in st["asks"].items() if k != aid and v.get("pid") == pid and not v.get("strict") and pending(v, now)]

    def _named(self, a):
        """The device of a request with its code — the manager sees which of them was answered."""
        t = self.t()
        return (a.get("dev") or t["device"]) + (f", {t['code_w']} {a['num']}" if a.get("num") else "")

    def decide(self, aid, yes):
        """An answer to a waiting device given past Telegram: signed on the page, or typed on the company computer.
        1.1.28: when different devices asked by one link, allowing one refuses the others."""
        with self.lock:
            st = self.load()
            a = st["asks"].get(aid)
            if not a or a.get("state") not in ("wait", "both") or a.get("at", 0) < time.time() - ASK_MIN * 60:
                return False
            if yes and a["state"] == "both":
                for v in self._rivals(st, aid):
                    v["state"] = "no"
            a["state"] = "ok" if yes else "no"
            a["until"] = time.time() + ASK_MIN * 60
            self.save(st)
        return True

    def invite_over(self, u, now=None):
        """0.99.11: a link nobody has added a phone with yet turns sign-in protection on only for `invite_hours` (24) after
        it was made. A link forwarded to a group chat a week later no longer lets a stranger ask for «Allow». A person who
        already has a device (a closed one too) adds the next one as before — the manager's «Allow» in Telegram."""
        if not self.invite or not u.get("key_at"):
            return False
        with self.lock:
            if self.load()["creds"].get(u["id"]):
                return False
        return ((now or time.time()) - float(u["key_at"])) > self.invite * 3600

    def age_text(self, u, now=None):
        t = self.t()
        sec = max(0, (now or time.time()) - float(u.get("key_at") or now or time.time()))
        return f"{int(sec // 86400)} {t['d_']}" if sec >= 86400 else f"{max(1, int(-(-sec // 3600)))} {t['h_']}"

    def sweep(self, force=False, now=None):
        """A key nobody signed in with for idle_days → marked «exp» (not accepted any more) and one line to the manager
        in Telegram. Once in 10 minutes at most, unless force. → [(pid, device, last sign-in)].
        1.0.1: a person who is not a manager is measured by member_days (60) instead; when that passes, the key is
        closed and the person's page link is replaced, so the old link opens nothing. A key of such a person that the
        former 7-day rule had closed is accepted again until member_days pass."""
        if not self.days and not self.mdays and not self.rdays:
            return []
        now = now or time.time()
        if not force and now - self.swept < 600:
            return []
        self.swept, out, burn, warn = now, [], set(), []
        people = C.people(self.cfg)
        with self.lock:
            st = self.load()
            changed = not st.get("idle_since")
            st.setdefault("idle_since", int(now))
            for pid, lst in st["creds"].items():
                if self.rdays and pid in people and not (people.get(pid) or {}).get("manager"):     # 1.0.3: one line per absence
                    lv = [x for x in lst if not x.get("exp")]
                    if lv and all(idle(x, self.rdays, now, st["idle_since"]) for x in lv):
                        if not any(float(x.get("warn") or 0) >= last_used(x, now, st["idle_since"]) for x in lv) and not (self.mdays and all(idle(x, self.mdays, now, st["idle_since"]) for x in lv)):
                            for x in lv:
                                x["warn"] = int(now)
                            changed = True
                            warn.append((pid, max((x.get("last") or x.get("at") or "—") for x in lv)))
                    else:
                        for x in lst:
                            if x.pop("warn", None) is not None:
                                changed = True
                member = bool(self.mdays) and not (people.get(pid) or {}).get("manager")
                days = self.mdays if member else self.days
                for x in lst:
                    if not x.get("exp") and idle(x, days, now, st["idle_since"]):
                        x["exp"] = int(now)
                        changed = True
                        if member:
                            x["burn"] = int(now)
                            burn.add(pid)
                        out.append((pid, x.get("dev") or "", x.get("last") or x.get("at") or "—"))
                    elif member and x.get("exp") and not x.get("burn") and not idle(x, days, now, st["idle_since"]):
                        x.pop("exp", None)              # closed by the former 7-day rule: a person's device holds for member_days
                        changed = True
            if changed:
                self.save(st)
        for pid in sorted(burn):
            try:
                C.new_key(self.cfg, pid)                # the old link opens nothing; the manager gives a new one
            except Exception:
                burn.discard(pid)
        for pid, last in warn:
            t = self.t()
            self.say(t["tg_absent"].format(name=(people.get(pid) or {}).get("name") or pid, d=f"{self.rdays:g}", last=last,
                                         m=f"{(self.mdays or self.days):g}"))
        if out:
            t = self.t()
            for pid, dev, last in out:
                if pid in burn:
                    self.say(t["tg_burn"].format(name=(people.get(pid) or {}).get("name") or pid, dev=dev or t["device"], d=f"{self.mdays:g}", last=last))
                    continue
                gate = ""
                if (people.get(pid) or {}).get("manager") and not self.mgr_tg and not any(
                        live(v) for k, v in st["creds"].items() if (people.get(k) or {}).get("manager")):
                    gate = self.m()["gate"]             # 0.99.26: say it — the confirmation of actions now waits for a device
                self.say(t["tg_idle"].format(name=(people.get(pid) or {}).get("name") or pid, dev=dev or t["device"], d=f"{(self.mdays if self.mdays and not (people.get(pid) or {}).get('manager') else self.days):g}", last=last) + gate)
        return out

    def rp(self):
        url = C.ccfg(self.cfg)["web"].get("public_url") or ""
        host = (urllib.parse.urlsplit(url).hostname or "") if url.startswith("https://") else ""
        return host, f"https://{host}"

    def say(self, text, buttons=None):
        if self.guard:
            return self.guard.say(text, buttons)
        import page_guard
        return page_guard.notify(self.cfg, text, buttons)

    # ------------------------------------------------------------ session (a signed cookie)
    def _sig(self, u, start, exp, kid="", pt=0):
        with self.lock:
            ep = int(self.load()["epoch"].get(u["id"], 0))
        msg = f"pk1|{u['id']}|{start}|{exp}|{u['key']}|{ep}"
        if kid:                                       # 1.1.15: the device key and the time of its last proof are under the signature too
            msg = f"pk2|{u['id']}|{start}|{exp}|{u['key']}|{ep}|{kid}|{pt}"
        return hmac.new(C._secret(self.cfg), msg.encode(), hashlib.sha256).hexdigest()[:32]

    def cookie(self, u, start=None, kid="", pt=0):
        """start — the time of the face / finger / code check; exp — idle_min after the last request, never later than
        start + hours. 1.1.15: kid — the device key this sign-in is tied to ('' — not tied), pt — when the device last
        proved it holds that key."""
        now = int(time.time())
        start = int(start or now)
        exp = int(min(now + self.idle * 60, start + self.hours * 3600))
        mid = f"{kid}.{int(pt or now)}." if kid else ""
        return (f"fk_s={safe_id(u['id'])}.{start}.{exp}.{mid}{self._sig(u, start, exp, kid, int(pt or now) if kid else 0)}; Path=/m; "
                f"Max-Age={max(1, exp - now)}; HttpOnly; SameSite=Strict; Secure")

    def _sess(self, h, u):
        """→ (start, kid, pt) of a live signed sign-in, or None. kid '' — a sign-in not tied to a device."""
        m = re.search(r"(?:^|;\s*)fk_s=(\w+)\.(\d{9,12})\.(\d{9,12})\.(?:([0-9a-f]{16})\.(\d{9,12})\.)?([0-9a-f]{32})(?![\w.])",
                      h.headers.get("Cookie") or "")
        if not m or m.group(1) != safe_id(u["id"]) or int(m.group(3)) < time.time():
            return None
        start, exp, kid, pt = int(m.group(2)), int(m.group(3)), m.group(4) or "", int(m.group(5) or 0)
        if not hmac.compare_digest(self._sig(u, start, exp, kid, pt), m.group(6)):
            return None
        if kid and not self.bind_key(u["id"], kid):   # the device key was removed (protection turned off, every sign-in closed)
            return None
        return start, kid, pt

    def _session(self, h, u):
        s = self._sess(h, u)
        return s[0] if s else None

    def locked(self, h, u):
        """From outside, protection on, no fresh check → only the «Open» page."""
        if not tunnel(h):
            return False
        self.sweep()
        return self.enabled(u["id"]) and self._session(h, u) is None

    def stale(self, h, u):
        """1.1.15: a live sign-in tied to a device whose last proof is older than bind_min → the device proves the key
        again (the page does it by itself) before anything else is given. A copied cookie stops here."""
        if not self.bind or not tunnel(h) or not self.enabled(u["id"]):
            return False
        s = self._sess(h, u)
        return bool(s and s[1] and time.time() - s[2] > self.bind * 60)

    def refresh(self, h, u):
        """A live session from outside → the cookie for idle_min more ('' — nothing to extend)."""
        if not u or not tunnel(h) or not self.enabled(u["id"]):
            return ""
        s = self._sess(h, u)
        if not s or (s[1] and self.bind and time.time() - s[2] > self.bind * 60):
            return ""
        return self.cookie(u, s[0], s[1], s[2])

    # ------------------------------------------------------------ 1.1.15: the sign-in is tied to a key of this browser
    def bind_key(self, pid, kid):
        with self.lock:
            return next((x for x in self.load().get("bind", {}).get(pid, []) if x.get("kid") == kid), None)

    def bind_add(self, pid, raw, device=""):
        """The public half of the browser's key (65 bytes: 04, x, y) → its short name, '' if it is not a P-256 point.
        The private half never leaves the browser: it is made there as a key a script cannot export."""
        try:
            b = ub64u(str(raw or ""))
        except (ValueError, TypeError):
            return ""
        if not self.bind or len(b) != 65 or b[0] != 4:
            return ""
        q = (int.from_bytes(b[1:33], "big"), int.from_bytes(b[33:], "big"))
        if not on_curve(q):
            return ""
        kid = hashlib.sha256(b).hexdigest()[:16]
        with self.lock:
            st = self.load()
            lst = [x for x in st.setdefault("bind", {}).get(pid, []) if x.get("kid") != kid]
            lst.append({"kid": kid, "x": hex(q[0]), "y": hex(q[1]), "ts": int(time.time()), "dev": device[:60]})
            st["bind"][pid] = lst[-5:]
            self.save(st)
        return kid

    def bind_alarm(self, u, device=""):
        """A sign-in tied to a device came without that device's key: one line to the manager, at most once in
        BUSY_NOTE_H, with «Close sign-ins now». Nothing is closed by itself — the manager decides."""
        pid, now = u["id"], time.time()
        with self.lock:
            st = self.load()
            if st.setdefault("bind_note", {}).get(pid, 0) > now - BUSY_NOTE_H * 3600:
                return False
            st["bind_note"][pid] = int(now)
            self.save(st)
        t = self.t()
        self.say(t["tg_bind"].format(name=u["name"], dev=device or t["device"]), [(t["close_now"], f"fk:pk:now-{safe_id(pid)}:y")])
        return True

    def bind_drop(self, pid):
        with self.lock:
            st = self.load()
            if st.get("bind", {}).pop(pid, None) is not None:
                self.save(st)

    def bind_js(self, u):
        """On every page of a person: while the page is open, the browser signs a fresh line from the server with its
        key before bind_min runs out. No window, no tap."""
        if not self.bind or not self.rp()[0]:
            return ""
        return ("<script>(function(){var K=" + _js(u["key"]) + ";" + JS_B64 + JS_BIND +
                "var busy=false;function go(){if(busy||document.hidden)return;busy=true;bprove().then(function(){busy=false},function(){busy=false})}"
                "setInterval(go," + str(int(max(20, self.bind * 60 / 2.5) * 1000)) + ");"
                "document.addEventListener('visibilitychange',go)})();</script>")

    def bind_page(self, u):
        """A sign-in whose proof ran out (the app was in the background): the page proves the key and opens again by
        itself. A browser without the key — a copied cookie, or storage the system cleared — gets the «Open» page.
        The server restarts or the network is away — the page asks again every 3 s for 2 minutes, the sign-in stays."""
        return ('<div class="card" style="text-align:center;padding:28px 16px"><div style="font-size:42px">🔐</div></div>'
                "<script>(function(){var K=" + _js(u["key"]) + ";" + JS_B64 + JS_BIND +
                "function out(){fp('/m/pk/bind-out').then(function(){location.reload()},function(){location.reload()})}"
                "var n=0;function go(){bprove().then(function(ok){if(ok)location.reload();else out()},function(e){"
                "if(!e||!/^(TypeError|SyntaxError|again)$/.test(e.name))out();else if(++n<40)setTimeout(go,3000);else location.reload()})}go()})();</script>")

    def pass_for(self, u, kid=""):
        """0.99.3: a one-time pass for the very next page load (60 s). Old iPhones (iOS 15) do not always send on the reload
        the cookie a fetch has just set — the page stayed closed until the app was restarted."""
        x = secrets.token_urlsafe(16)
        now = time.time()
        with self.lock:
            self.tk = {k: v for k, v in self.tk.items() if v[1] > now}
            self.tk[x] = (u["id"], now + 60, kid)
        return x

    def redeem(self, u, x):
        """The pass from the address → True once, for its own person, within 60 s."""
        with self.lock:
            v = self.tk.pop(str(x or ""), None)
        if not (v and v[0] == u["id"] and v[1] > time.time()):
            return False
        return v[2] or True                           # 1.1.15: the device key of that check, for the cookie of this load

    # ------------------------------------------------------------ presses from Telegram (via page_guard)
    def on_press(self, key, yes):
        """ask-<id> — allow turning on; pick-<id> / none-<id> — different devices asked by one link; now-<pid> — close every open sign-in; off-<pid> — turn protection off.
        → [(text, buttons)] for Telegram."""
        t = self.t()
        people = C.people(self.cfg)
        with self.lock:
            st = self.load()
            if key.startswith(("now-", "off-")):
                pid = next((p for p in people if safe_id(p) == key[4:]), None)
                if not yes or not pid or not st["creds"].get(pid):
                    return []
                if key.startswith("now-"):
                    st["epoch"][pid] = int(st["epoch"].get(pid, 0)) + 1
                    self.save(st)
                    C.drop_signals(self.cfg, pid)
                    return [(t["tg_now"].format(name=people[pid]["name"]), [(t["close_now"], f"fk:pk:now-{safe_id(pid)}:y")])]
                if self.strict(pid):                  # 0.99.26: a manager's phone check is not removed by a Telegram button
                    return [(self.m()["off"].format(name=people[pid]["name"], id=pid), None)]
                if self.by_page():
                    return [(t["tg_moved"], None)]
                self._drop(st, pid)
                self.save(st)
                return [(t["tg_off_one" if self.one and not people[pid].get("manager") else "tg_off"].format(name=people[pid]["name"]), None)]
            kind, _, aid = key.partition("-") if key.startswith(("ask-", "pick-", "none-")) else ("ask", "", key)
            a = st["asks"].get(aid)
            if not a:
                return []
            if kind == "none":                        # 1.1.28: «Refuse all»
                lst = [v for v in [a] + self._rivals(st, aid) if pending(v)]
                if not yes or not lst:
                    return [(t["tg_late"], None)] if yes else []
                for v in lst:
                    v["state"] = "no"
                self.save(st)
                return [(t["tg_none"].format(name=(people.get(a.get("pid")) or {}).get("name") or a.get("pid")), None)]
            if yes and pending(a) and not a.get("strict") and self.by_page():   # «No» may come from Telegram, «Allow» may not
                return [(t["tg_moved"], None)]
            if kind == "ask" and a.get("state") == "both":   # 1.1.28: asked before the second device came — only the code decides now
                return [(t["tg_use_pick"], None)]
            if kind == "pick" and not yes:
                return []
            if a.get("state") != ("both" if kind == "pick" else "wait") or a.get("at", 0) < time.time() - ASK_MIN * 60:   # 0.99.51: an answer, not silence
                return [({"replaced": t["tg_repl"], "used": t["tg_used"], "ok": t["tg_done"], "no": t["tg_done"]}.get(a.get("state"), t["tg_late"]), None)]
            if yes and (a.get("strict") or self.strict(a.get("pid"))):   # 0.99.26: «Allow» for a manager's device — not from Telegram
                return [(t["tg_mgr_no"], None)]
            if kind == "pick":
                for v in self._rivals(st, aid):
                    v["state"] = "no"
            a["state"] = "ok" if yes else "no"
            a["until"] = time.time() + ASK_MIN * 60
            self.save(st)
        return [(t["tg_ok"].format(dev=self._named(a), m=ASK_MIN) if yes else t["tg_no"].format(dev=self._named(a)), None)]

    # ------------------------------------------------------------ the page API: POST /m/pk/<op>
    def _client_data(self, d, typ, pid, origin):
        cd = ub64u(d.get("clientDataJSON", ""))
        j = json.loads(cd)
        got, want, now, hit, keep = ub64u(j.get("challenge", "")), typ.split(".")[1], time.time(), False, []
        with self.lock:
            for ch, until, kind in self._chs(pid):
                if until <= now:
                    continue
                if not hit and kind == want and ch and hmac.compare_digest(got, ch):
                    hit = True                        # one challenge — one use
                    continue
                keep.append((ch, until, kind))
            self.ch[pid] = keep
        return cd, bool(hit and j.get("type") == typ and j.get("origin") == origin)

    def _chs(self, pid):
        v = self.ch.get(pid) or []
        return [v] if isinstance(v, tuple) else list(v)

    def _new_ch(self, pid, kind):
        ch, now = secrets.token_bytes(32), time.time()
        with self.lock:
            self.ch[pid] = [x for x in self._chs(pid) if x[1] > now][-7:] + [(ch, now + 300, kind)]
        return ch

    # ---- 0.99.27: recovery codes of a manager — made only on the company computer, shown once, kept as hashes ----
    def codes_new(self, pid, n=CODE_N):
        """A new set (the old one stops working). Returns the codes to show once; the file keeps only their hashes."""
        codes = ["".join(secrets.choice(CODE_ABC) for _ in range(16)) for _ in range(n)]
        salt = secrets.token_hex(8)
        with self.lock:
            st = self.load()
            st.setdefault("codes", {})[pid] = {"salt": salt, "h": [code_hash(salt, c) for c in codes],
                                               "at": time.strftime("%d.%m.%Y %H:%M"), "bad": []}
            self.save(st)
        return ["-".join(c[i:i + 4] for i in range(0, 16, 4)) for c in codes]

    def codes_left(self, pid):
        with self.lock:
            return len(((self.load().get("codes") or {}).get(pid) or {}).get("h") or [])

    def codes_off(self, pid):
        with self.lock:
            st = self.load()
            was = (st.get("codes") or {}).pop(pid, None)
            if was is not None:
                self.save(st)
        return was is not None

    def code_try(self, pid, aid, code, device="", name=""):
        """A recovery code in place of the answer of a device already added → (True, "") or (False, why).
        One code works once; CODE_BAD wrong ones in an hour close the field; under the lockdown codes do not work."""
        m = self.m()
        try:
            import lockdown
            if lockdown.active_cfg(self.cfg):
                return False, m["code_locked"]
        except ImportError:
            pass
        now, code = time.time(), code_norm(code)
        with self.lock:
            st = self.load()
            a, cd = st["asks"].get(str(aid)), (st.get("codes") or {}).get(pid)
            if not a or a.get("pid") != pid or not a.get("strict") or a.get("state") != "wait" or a.get("at", 0) < now - ASK_MIN * 60:
                return False, m["code_stale"]
            if not cd or not cd.get("h"):
                return False, m["code_none"]
            cd["bad"] = [x for x in cd.get("bad", []) if x > now - 3600]
            if len(cd["bad"]) >= CODE_BAD:
                return False, m["code_many"]
            hh = code_hash(cd.get("salt", ""), code)
            hit = [x for x in cd["h"] if hmac.compare_digest(x, hh)]
            left = nbad = None
            if len(code) == 16 and hit:
                cd["h"].remove(hit[0])
                a["state"], a["until"], a["code"] = "ok", now + ASK_MIN * 60, True
                left = len(cd["h"])
            else:
                cd["bad"].append(now)
                nbad = len(cd["bad"])
            self.save(st)
        dev = device or a.get("dev") or self.t()["device"]
        if left is None:
            print(f"passkey: {pid} — a wrong recovery code ({nbad} of {CODE_BAD} in an hour; {dev[:40]})")
            self.say(m["code_tg_bad"].format(name=name or pid, n=nbad, max=CODE_BAD, dev=dev,
                                             closed=m["code_tg_closed"] if nbad >= CODE_BAD else ""), None)
            return False, m["code_bad_last"] if nbad >= CODE_BAD else m["code_bad"]
        print(f"passkey: {pid} — a new device allowed by a recovery code (codes left: {left}; {dev[:40]})")
        self.say(m["code_tg_ok"].format(name=name or pid, dev=dev, left=left), None)
        return True, ""

    def api(self, h, op, d, u, device=""):
        """→ (code, dict, extra headers)."""
        t = self.t()
        pid = u["id"]
        rp, origin = self.rp()
        if not rp:
            return 400, {"ok": False, "err": t["https"]}, None
        if op == "code":                              # 0.99.27: a recovery code in place of the signed answer
            good, err = self.code_try(pid, d.get("id", ""), d.get("code", ""), device, u.get("name") or pid)
            return (200 if good else 403), {"ok": good, "err": err}, None
        if op == "ask":
            if self.invite_over(u):                   # 0.99.11: an old first link — no request to the manager at all
                return 403, {"ok": False, "err": t["invite_old"].format(h=f"{self.invite:g}")}, None
            aid, now = secrets.token_hex(4), time.time()
            with self.lock:
                st = self.load()
                first = not st["creds"].get(pid)
                st["asks"] = {k: v for k, v in st["asks"].items() if v.get("at", 0) > now - 86400}
                mine = [v for v in st["asks"].values() if v.get("pid") == pid]
                if self.busy(pid, st["creds"].get(pid)):          # 0.99.51: one link — one device
                    note, page = st.setdefault("busy_note", {}).get(pid, 0) < now - BUSY_NOTE_H * 3600, self.by_page()
                    if note:
                        st["busy_note"][pid] = int(now)
                    if page:
                        self._off_note(st, pid, (device or t["device"])[:60], now)
                    if note or page:
                        self.save(st)
                    devs = ", ".join(x.get("dev") or t["device"] for x in live(st["creds"].get(pid)))
                    print(f"passkey: {pid} — one more device refused, the link is connected ({device[:40]})")
                    if note:
                        self.say(t["tg_busy"].format(name=u["name"], dev=device or t["device"], devs=devs),
                                 None if page else [(t["off_old"], f"fk:pk:off-{safe_id(pid)}:y")])
                    return 403, {"ok": False, "err": t["busy"]}, None
                strict, dt = self.strict(pid), dt_hash(d.get("dt"))
                if dt and not strict:                          # 1.1.28: the same device taps again — the same request, no second message
                    for k, v in st["asks"].items():
                        if v.get("pid") == pid and not v.get("strict") and v.get("dt") == dt and pending(v, now):
                            return 200, {"ok": True, "id": k, "num": v.get("num", "")}, None
                if len([v for v in mine if v.get("at", 0) > now - 3600]) >= self.ask_hour:
                    return 403, {"ok": False, "err": t["hour"]}, None
                new = {"pid": pid, "state": "wait", "at": now, "dev": device[:60]}
                rivals = []
                if strict:                                     # 0.99.51: a manager's request — one waits at a time, the older one is replaced
                    new["strict"] = True
                    for v in mine:
                        if v.get("state") == "wait":
                            v["state"] = "replaced"
                else:                                          # 1.1.28: another device by the same link does not replace the first one
                    used = {v.get("num") for v in mine}
                    new["num"] = next(n for n in iter(lambda: f"{secrets.randbelow(1000):03d}", None) if n not in used)
                    new["dt"] = dt
                    rivals = [(k, v) for k, v in st["asks"].items() if v.get("pid") == pid and not v.get("strict") and pending(v, now)]
                    if rivals:                                 # an «Allow» not used yet is taken back too: the manager picks by the code
                        new["state"] = "both"
                        for _, v in rivals:
                            v["state"] = "both"
                            v["at"] = now
                st["asks"][aid] = new
                self.save(st)
            if strict:                                # 0.99.26: no button — a device already added, or the company computer
                has = self.codes_left(pid) > 0
                self.say(self.m()["ask"].format(name=u["name"], dev=device or t["device"], m=ASK_MIN)
                         + ("\n" + self.m()["code_hint"].rstrip() if has else ""), None)
                return 200, {"ok": True, "id": aid, "msg": self.m()["wait"], "code": has}, None
            page = self.by_page()                     # the answer is given on the manager's page — no buttons here
            if rivals:                                # 1.1.28: one warning with a button per code; the earlier «Allow» no longer decides
                both = rivals + [(aid, new)]
                print(f"passkey: {pid} — different devices ask by one link ({len(both)})")
                self.say(t["tg_both"].format(name=u["name"], m=ASK_MIN, list="\n".join("• " + self._named(v) for _, v in both)),
                         None if page else [(t["pick"].format(n=v.get("num") or v.get("dev") or "?"), f"fk:pk:pick-{k}:y") for k, v in both] + [(t["none"], f"fk:pk:none-{aid}:y")])
                return 200, {"ok": True, "id": aid, "num": new["num"]}, None
            more = "\n" + t["tg_num"].format(n=new["num"]) + "\n" + t["tg_first"].format(yn=t["yes"] if first else t["no_w"], age=self.age_text(u))
            if u.get("key_at") and time.time() - float(u["key_at"]) > 86400:
                more += "\n" + t["tg_warn"]
            self.say(t["tg_ask"].format(name=u["name"], dev=device or t["device"], m=ASK_MIN) + more,
                     None if page else [(t["allow"], f"fk:pk:ask-{aid}:y"), (t["no"], f"fk:pk:ask-{aid}:n")])
            return 200, {"ok": True, "id": aid, "num": new["num"]}, None
        if op == "bind-ch":                           # 1.1.15: a fresh line for the browser's key to sign
            s = self._sess(h, u)
            if not s:
                return 403, {"ok": False}, None
            if not s[1] or not self.bind:
                return 200, {"ok": False, "skip": True}, None   # a sign-in not tied to a device: nothing to prove
            return 200, {"ok": True, "c": b64u(self._new_ch(pid, "bind"))}, None
        if op == "bind":
            s = self._sess(h, u)
            key = self.bind_key(pid, s[1]) if s and s[1] else None
            try:
                sig = ub64u(str(d.get("s") or ""))
            except (ValueError, TypeError):
                sig = b""
            good = asked = False
            if key:
                q = (int(key["x"], 16), int(key["y"], 16))
                with self.lock:
                    now = time.time()
                    lst = [c for c in self._chs(pid) if c[1] > now]
                    asked = any(c[2] == "bind" for c in lst)
                    for c in [c for c in lst if c[2] == "bind"]:
                        if ecdsa_raw_ok(q, c[0], sig):
                            good = True
                            lst.remove(c)             # one line — one proof
                            break
                    self.ch[pid] = lst
            if key and not asked:                     # the line was lost in a restart: take a new one, no alarm
                return 403, {"ok": False, "again": True}, None
            if not good:
                print(f"passkey: {pid} — the device key did not prove itself ({device[:40]})")
                if key:
                    self.bind_alarm(u, device)
                return 403, {"ok": False}, None
            return 200, {"ok": True}, {"Set-Cookie": self.cookie(u, s[0], s[1], int(time.time()))}
        if op == "bind-out":                          # the browser has no key for this sign-in → the «Open» page
            s = self._sess(h, u)
            if s and s[1] and self.bind:
                print(f"passkey: {pid} — a sign-in tied to a device came without its key ({device[:40]})")
                self.bind_alarm(u, device)
            return 200, {"ok": True}, {"Set-Cookie": "fk_s=; Path=/m; Max-Age=0; HttpOnly; SameSite=Strict; Secure"}
        if op == "note":                              # the phone refused (no Face ID window / cancelled): one line for the log, at most once in 20 s
            kind = d.get("k") if d.get("k") in ("create", "get", "lock") else "?"
            name = re.sub(r"[^A-Za-z]", "", str(d.get("e") or ""))[:30] or "?"
            if time.time() - self.noted.get(pid, 0) > 20:
                self.noted[pid] = time.time()
                print(f"passkey: {pid} — the device refused: {kind} {name} ({device[:40]})")
            return 200, {"ok": True}, None
        if op in ("opts", "check"):
            self.sweep(force=True)
        with self.lock:
            st = self.load()
        a = st["asks"].get(str(d.get("id") or d.get("ask") or ""))
        a = a if a and a.get("pid") == pid else None
        if op == "status":
            s = (a or {}).get("state", "none")
            if s == "ok" and a.get("until", 0) < time.time():
                s = "late"
            if s == "both":                           # 1.1.28: the phone only waits; the choice is the manager's
                s = "wait"
            return 200, {"ok": True, "state": s}, None
        if op == "reg-opts":
            if not a or a.get("state") != "ok" or a.get("until", 0) < time.time():
                return 403, {"ok": False, "err": t["need_ok"]}, None
            ch = self._new_ch(pid, "create")
            return 200, {"ok": True, "challenge": b64u(ch), "rp": {"id": rp, "name": "FLOKTRON"},
                         "user": {"id": b64u(hashlib.sha256(("floktron|" + pid).encode()).digest()[:16]), "name": f"floktron-{safe_id(pid)}",
                                  "displayName": u["name"]}, "exclude": [x["id"] for x in live(st["creds"].get(pid))]}, None   # a closed key does not stop adding the device again
        if op == "reg":
            try:
                cd, ok = self._client_data(d, "webauthn.create", pid, origin)
                att, _ = cbor(ub64u(d.get("attestationObject", "")))
                ad = att["authData"]
                if not ok:
                    raise ValueError("challenge / origin")
                if ad[:32] != hashlib.sha256(rp.encode()).digest():
                    raise ValueError("rpId")
                fl = ad[32]
                if not (fl & 0x01 and fl & 0x04 and fl & 0x40):
                    raise ValueError("flags")
                cnt = int.from_bytes(ad[33:37], "big")
                ln = int.from_bytes(ad[53:55], "big")
                cid = ad[55:55 + ln]
                key, _ = cbor(ad, 55 + ln)
                if key.get(1) != 2 or key.get(3) != -7 or key.get(-1) != 1:
                    raise ValueError("ES256 / P-256 only")
                q = (int.from_bytes(key[-2], "big"), int.from_bytes(key[-3], "big"))
                if not on_curve(q) or b64u(cid) != d.get("id"):
                    raise ValueError("key")
            except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
                print(f"passkey: {pid} — refused ({str(e)[:50]})")
                return 400, {"ok": False, "err": t["retry"]}, None
            with self.lock:
                st = self.load()
                a = st["asks"].get(str(d.get("ask", "")))
                if not a or a.get("pid") != pid or a.get("state") != "ok":
                    return 403, {"ok": False, "err": t["need_ok"]}, None
                a["state"] = "used"
                lst = [x for x in st["creds"].get(pid, []) if not (x.get("exp") and x.get("dev") == device[:60])]   # the same device came back
                lst.append({"id": b64u(cid), "x": hex(q[0]), "y": hex(q[1]), "count": cnt, "at": time.strftime("%d.%m.%Y %H:%M"), "dev": device[:60],
                            "ts": int(time.time())})
                st["creds"][pid] = live(lst)[-5:] + [x for x in lst if x.get("exp")][-5:]
                self.save(st)
            self.say(t["tg_on"].format(name=u["name"], dev=device or t["device"]),
                     [(t["close_now"], f"fk:pk:now-{safe_id(pid)}:y")] + ([] if self.by_page() else [(t["turn_off"], f"fk:pk:off-{safe_id(pid)}:y")]))
            kid = self.bind_add(pid, d.get("bk"), device)
            return 200, {"ok": True, "go": self.pass_for(u, kid)}, {"Set-Cookie": self.cookie(u, kid=kid)}
        if op == "opts":
            creds = st["creds"].get(pid, [])
            if not creds:
                return 400, {"ok": False, "err": t["not_on"]}, None
            creds = live(creds)
            if not creds:                             # every key of this person is closed after idle_days
                return 403, {"ok": False, "err": t["idle"].format(d=f"{self.days:g}")}, None
            ch = self._new_ch(pid, "get")
            return 200, {"ok": True, "challenge": b64u(ch), "rpId": rp, "allow": [x["id"] for x in creds]}, None
        if op == "check":
            good = False
            if any(x["id"] == d.get("id") and x.get("exp") for x in st["creds"].get(pid, [])):
                return 403, {"ok": False, "err": t["idle"].format(d=f"{self.days:g}")}, None    # the term, not a guessed key
            try:
                cd, ok = self._client_data(d, "webauthn.get", pid, origin)
                ad, sig = ub64u(d.get("authenticatorData", "")), ub64u(d.get("signature", ""))
                cr = next((x for x in st["creds"].get(pid, []) if x["id"] == d.get("id")), None)
                good = bool(ok and cr and ad[:32] == hashlib.sha256(rp.encode()).digest() and ad[32] & 0x01 and ad[32] & 0x04
                            and ecdsa_ok((int(cr["x"], 16), int(cr["y"], 16)), ad + hashlib.sha256(cd).digest(), sig))
                if good:
                    cnt = int.from_bytes(ad[33:37], "big")
                    if cnt and cr["count"] and cnt <= cr["count"]:
                        good = False                  # a copied key: the counter did not grow
                    else:
                        with self.lock:
                            st = self.load()
                            for x in st["creds"].get(pid, []):
                                if x["id"] == cr["id"]:
                                    x["count"], x["last"], x["ts"] = cnt, time.strftime("%d.%m %H:%M"), int(time.time())
                            self.save(st)
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                good = False
            if not good:
                if self.guard:
                    self.guard.bad_key(h)
                return 403, {"ok": False, "err": t["no_match"]}, None
            kid = self.bind_add(pid, d.get("bk"), device)
            return 200, {"ok": True, "go": self.pass_for(u, kid)}, {"Set-Cookie": self.cookie(u, kid=kid)}
        return 404, {"ok": False}, None

    def act_opts(self, pid, aid, fp, ans):
        """What the page needs to ask the phone for a signature under one answer to one action."""
        with self.lock:
            creds = live(self.load()["creds"].get(pid))
        rp = self.rp()[0]
        if not creds or not rp:
            return None
        return {"ok": True, "challenge": b64u(act_challenge(aid, fp, ans)), "rpId": rp, "allow": [x["id"] for x in creds]}

    # ------------------------------------------------------------ HTML
    def _reg_js(self, key, bid, mid, label):
        t = self.t()
        return ('<script>(function(){var K=' + _js(key) + ',T=' + _js({k: t[k] for k in ("no_api", "allowed", "cont", "said_no", "late", "wait", "done", "again", "have", "have2", "num")})
                + ',M=' + _js({k: self.m()[k] for k in ("code_ph", "code_btn", "code_fail")}) + ';' + JS_B64 + JS_BIND +
                "var m=document.getElementById('" + mid + "'),b=document.getElementById('" + bid + "'),A='',L=" + _js(label) + ";"
                "if(!window.PublicKeyCredential){b.disabled=true;m.textContent=T.no_api;return}"
                "var O=null,OT=0,BK='';try{bkey().then(function(v){BK=v.p},function(){})}catch(e){}"
                "function pre(){fp('/m/pk/reg-opts',{id:A}).then(function(o){if(o&&o.ok){O=o;OT=Date.now()}}).catch(function(){})}"
                "function wait(){fp('/m/pk/status',{id:A}).then(function(s){if(s.state==='ok'){m.textContent=T.allowed;"
                "pre();b.disabled=false;b.textContent=T.cont;b.onclick=reg}else if(s.state==='wait'){setTimeout(wait,3000)}"
                "else{m.textContent=s.state==='no'?T.said_no:T.late;b.disabled=false;b.textContent=L;b.onclick=ask}})}"
                "function dt(){var v='';try{v=localStorage.getItem('fk-pk-dt')||''}catch(e){}if(!v){v=b2u(crypto.getRandomValues(new Uint8Array(18)));"   # 1.1.28
                "try{localStorage.setItem('fk-pk-dt',v)}catch(e){}}return v}var DT=dt();"
                "function ask(){b.disabled=true;fp('/m/pk/ask',{dt:DT}).then(function(r){if(!r.ok){m.textContent=r.err;b.disabled=false;return}"
                "A=r.id;m.textContent=(r.msg||T.wait)+(r.num?' '+T.num.replace('{n}',r.num):'');if(r.code)code();try{m.scrollIntoView({block:'center'})}catch(e){}wait()})}"
                "function code(){if(document.getElementById('" + mid + "k'))return;var w=document.createElement('div');w.id='" + mid + "k';w.style.marginTop='10px';"   # 0.99.27
                "var i=document.createElement('input');i.placeholder=M.code_ph;i.autocapitalize='characters';i.autocomplete='off';"
                "i.style.cssText='width:100%;padding:10px;font-size:16px;box-sizing:border-box;margin-bottom:8px';"
                "var k=document.createElement('button');k.className='b';k.style.width='100%';k.textContent=M.code_btn;"
                "k.onclick=function(){k.disabled=true;fp('/m/pk/code',{id:A,code:i.value}).then(function(x){k.disabled=false;"
                "if(x&&x.ok){w.parentNode.removeChild(w)}else{m.textContent=(x&&x.err)||M.code_fail}}).catch(function(){k.disabled=false})};"
                "w.appendChild(i);w.appendChild(k);m.parentNode.insertBefore(w,m.nextSibling)}"
                "function mk(o){return navigator.credentials.create({publicKey:{challenge:u2b(o.challenge),rp:o.rp,user:{id:u2b(o.user.id),name:o.user.name,displayName:o.user.displayName},"
                "pubKeyCredParams:[{type:'public-key',alg:-7}],authenticatorSelection:{userVerification:'required',residentKey:'preferred'},attestation:'none',timeout:60000,"
                "excludeCredentials:o.exclude.map(function(i){return{type:'public-key',id:u2b(i)}})}}).then(function(c){var r=c.response;"
                "return fp('/m/pk/reg',{ask:A,id:c.id,bk:BK,clientDataJSON:b2u(r.clientDataJSON),attestationObject:b2u(r.attestationObject)})})"
                ".then(function(x){if(x&&x.ok){m.textContent=T.done;setTimeout(function(){inn(x)},900)}else if(x){m.textContent=x.err;b.disabled=false}})}"
                "function bad(e){nt('create',e);b.disabled=false;var o=document.getElementById('pko');"
                "if(e&&e.name==='InvalidStateError'){m.textContent=o?T.have:T.have2;b.textContent=L;b.onclick=ask;if(o&&o.scrollIntoView)o.scrollIntoView()}"
                "else{m.textContent=T.again;pre()}}"
                "function reg(){b.disabled=true;var o=O;O=null;"          # 0.99.3: the request to the phone goes straight from the tap
                "if(o&&Date.now()-OT<240000){mk(o).catch(bad);return}"
                "fp('/m/pk/reg-opts',{id:A}).then(function(o){if(!o.ok){m.textContent=o.err;b.disabled=false;b.textContent=L;b.onclick=ask;return}return mk(o)}).catch(bad)}"
                "b.onclick=ask;})();</script>")

    def lock_inner(self, u):
        """The page before the check: not a single task. «Open» — for a device already added; «Add this device» — a new one."""
        t = self.t()
        return ('<div class="card" style="text-align:center;padding:28px 16px"><div style="font-size:42px">🔐</div>'
                f'<p style="margin:10px 0 18px">{escape(t["lock"])}</p>'
                f'<button class="b y" id="pko" style="width:100%">{escape(t["open"])}</button>'
                f'<p class="muted" id="pkm" style="margin-top:12px">{escape(t["help"])}</p></div>'
                f'<div class="card"><div class="muted" style="margin-bottom:10px">{escape(t["new"])}</div>'
                f'<button class="b p" id="pka" style="width:100%">{escape(t["add"])}</button><div class="muted" id="pkam" style="margin-top:8px"></div></div>'
                '<script>(function(){var K=' + _js(u["key"]) + ',F=' + _js(t["fail"]) + ',R=' + _js(t["restart"]) + ';' + JS_B64 + JS_BIND +
                "var m=document.getElementById('pkm'),P=null,PT=0,BK='';try{bkey().then(function(v){BK=v.p},function(){})}catch(e){}"
                "function pre(){fp('/m/pk/opts').then(function(o){if(o&&o.ok){P=o;PT=Date.now()}}).catch(function(){})}"
                "function ask(o){return navigator.credentials.get({publicKey:{challenge:u2b(o.challenge),rpId:o.rpId,userVerification:'required',timeout:60000,"
                "allowCredentials:o.allow.map(function(i){return{type:'public-key',id:u2b(i)}})}}).then(function(c){var r=c.response;"
                "return fp('/m/pk/check',{id:c.id,bk:BK,clientDataJSON:b2u(r.clientDataJSON),authenticatorData:b2u(r.authenticatorData),signature:b2u(r.signature)})})"
                ".then(function(x){if(x&&x.ok)inn(x);else if(x){m.textContent=x.err;pre()}})}"
                "function bad(e){nt('get',e);m.textContent=F;pre()}"
                "function go(){var o=P;P=null;if(o&&Date.now()-PT<240000){ask(o).catch(bad);return}"      # 0.99.3: straight from the tap
                "fp('/m/pk/opts').then(function(o){if(!o.ok){m.textContent=o.err;return}return ask(o)}).catch(bad)}"
                "document.getElementById('pko').onclick=go;if(window.PublicKeyCredential)pre();"
                "try{var w=+sessionStorage.getItem('fk-pk');if(w&&Date.now()-w<180000){sessionStorage.removeItem('fk-pk');nt('lock',{name:'StillLocked'});"
                "m.textContent=R;m.style.color='var(--wrn,#b45309)'}}catch(e){}})();</script>" + self._reg_js(u["key"], "pka", "pkam", t["add"]))

    def page_block(self, u):
        """The card on the page: turn on / on + add another device. Only when the page has an https address."""
        if not self.rp()[0]:
            return ""
        t = self.t()
        with self.lock:
            creds = self.load()["creds"].get(u["id"], [])
        if creds:
            devs = ", ".join(escape(x.get("dev") or t["device"]) + (f' ({escape(t["idle_dev"])})' if x.get("exp") else "") for x in creds)
            note = escape(t["idle_note"].format(d=f"{self.days:g}")) if self.days else ""
            return (f'<h2>{escape(t["h"])}</h2><div class="card"><div class="muted" style="margin-bottom:10px">'
                    + escape(t["on"]).replace("{devs}", devs).replace("{m}", f"{self.idle:g}") + note + '</div>'
                    + (f'<div class="muted">{escape(t["busy"])}</div></div>' if self.busy(u["id"], creds) else
                       f'<button class="b p" id="pkon" style="width:100%">{escape(t["other"])}</button><div class="muted" id="pkonm" style="margin-top:8px"></div></div>'
                       + self._reg_js(u["key"], "pkon", "pkonm", t["other"])) +
                    "<script>(function(){var t=0;document.addEventListener('visibilitychange',function(){if(document.hidden)t=Date.now();"
                    "else if(t&&Date.now()-t>" + str(int(self.idle * 60000)) + ")location.reload()})})();</script>")   # back from the background after a pause → the lock
        if self.invite_over(u):                           # 0.99.11: no button — the link is too old to turn sign-in on
            return (f'<h2>{escape(t["h"])}</h2><div class="card"><div class="muted">'
                    f'{escape(t["invite_old"].format(h=f"{self.invite:g}"))}</div></div>')
        return (f'<h2>{escape(t["h"])}</h2><div class="card"><div class="muted" style="margin-bottom:10px">{escape(t["off"])}</div>'
                f'<button class="b y" id="pkon" style="width:100%">{escape(t["turn_on"])}</button><div class="muted" id="pkonm" style="margin-top:8px"></div></div>'
                + self._reg_js(u["key"], "pkon", "pkonm", t["turn_on"]))


# ---------------------------------------------------------------- 0.99.26: the company computer (no Telegram needed)
def main(argv=None):
    """python3 scripts/passkey.py list | allow [<id>] | no [<id>] | off <person id> | codes [<person id>] | codes-off [<person id>]
    Only on this computer. `allow` lets in a device that waits (a manager's new phone); `off` removes every device of
    a person — the page is then asked to turn protection on again, and for a manager the confirmation of actions goes
    back to Telegram buttons until a device is added. `codes` (0.99.27) prints a new set of one-time recovery codes of a
    manager who has a device — once; the file keeps only hashes; a code typed on a new device stands in for the answer
    of a device already added. `codes-off` cancels them."""
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="FLOKTRON · sign-in protection of the page, from the company computer")
    ap.add_argument("what", nargs="?", choices=["list", "allow", "no", "off", "codes", "codes-off"], default="list")
    ap.add_argument("id", nargs="?", default="")
    ap.add_argument("--config", default=None)
    a = ap.parse_args(argv)
    cfg = C.load_cfg(a.config)
    pks = Passkeys(cfg)
    people = C.people(cfg)
    st = pks.load()
    now = time.time()
    waiting = {k: v for k, v in st["asks"].items() if v.get("state") in ("wait", "both") and v.get("at", 0) > now - ASK_MIN * 60}

    def num(v):
        return f" · code {v['num']}" + (" · DIFFERENT DEVICES ask, check the code" if v["state"] == "both" else "") if v.get("num") else ""
    if a.what == "list":
        for pid, lst in sorted(st["creds"].items()):
            print(f"{pid} · {(people.get(pid) or {}).get('name', '?')}" + (" · manager" if (people.get(pid) or {}).get("manager") else ""))
            for x in lst:
                print(f"    {x.get('dev') or 'device'} · added {x.get('at', '?')} · last sign-in {x.get('last', '—')}"
                      + (" · CLOSED (not used)" if x.get("exp") else ""))
        if not st["creds"]:
            print("No device is added yet.")
        for pid, cd in sorted((st.get("codes") or {}).items()):
            print(f"RECOVERY CODES: {pid} · {len(cd.get('h') or [])} left · made {cd.get('at', '?')}")
        for k, v in sorted(waiting.items()):
            print(f"WAITS: {k} · {v.get('pid')} · {v.get('dev') or 'device'}{num(v)} · asked {time.strftime('%H:%M', time.localtime(v.get('at', 0)))}"
                  f" → python3 scripts/passkey.py allow {k}")
        return 0
    if a.what in ("allow", "no"):
        key = a.id or (next(iter(waiting)) if len(waiting) == 1 else "")
        if key not in waiting:
            print("Nothing waits." if not waiting else "Several devices wait — give the id:\n" + "\n".join(
                f"  {k} · {v.get('pid')} · {v.get('dev') or 'device'}{num(v)}" for k, v in sorted(waiting.items())))
            return 1
        v = waiting[key]
        pks.decide(key, a.what == "allow")
        print(f"{'Allowed' if a.what == 'allow' else 'Refused'}: {v.get('pid')} · {v.get('dev') or 'device'}."
              + (f" On that device tap «Continue» within {ASK_MIN} minutes." if a.what == "allow" else ""))
        return 0
    if a.what in ("codes", "codes-off"):
        mgrs = [p for p in st["creds"] if pks.strict(p)]
        pid = a.id or (mgrs[0] if len(mgrs) == 1 else "")
        if a.what == "codes-off":
            pid = pid or next(iter(st.get("codes") or {}), "")
            print("Recovery codes are cancelled." if pid and pks.codes_off(pid) else "There are no recovery codes.")
            return 0
        if not pid or not pks.strict(pid):
            print("Recovery codes are only for a manager who already has a device"
                  + (" (and not with manager_telegram: true)." if pks.mgr_tg else ".") + " See: python3 scripts/passkey.py list")
            return 1
        codes = pks.codes_new(pid)
        print(f"Recovery codes of «{(people.get(pid) or {}).get('name', pid)}» — {len(codes)}. An earlier set no longer works.\n"
              "They are shown ONCE: write them on paper or print them, and keep them apart from the phone. "
              "The program keeps only their hashes.\n")
        for i, c in enumerate(codes, 1):
            print(f"  {i:2}.  {c}")
        print("\nEach code works once: on a new device «Add this device» → the «Recovery code» field.\n"
              "Cancel all: python3 scripts/passkey.py codes-off")
        return 0
    if a.id not in st["creds"]:
        print("No such person with a device. See: python3 scripts/passkey.py list")
        return 1
    with pks.lock:
        st = pks.load()
        pks._drop(st, a.id)
        pks.save(st)
    print(f"Sign-in protection of «{(people.get(a.id) or {}).get('name', a.id)}» is off: every device is removed. Turn it on again — on the page.")
    if (people.get(a.id) or {}).get("manager"):
        print("This person is a manager: until a device is added again, the confirmation of actions (docs/ACTION_GATE.md) "
              "asks with Telegram buttons, as for a manager who never had a device.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
