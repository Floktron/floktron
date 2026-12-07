# -*- coding: utf-8 -*-
"""FLOKTRON · push_check.py — why a device stays silent (0.99.76). Run on the computer or server that sends the signals:

    python scripts/push_check.py [--config config/config.yaml]            → the signal on/off, the public https address, the
                                                                             title, the sender's key, the devices of each person
    python scripts/push_check.py [--config …] <person>                     → also a test signal to each device of that person now,
                                                                             with the answer of the delivery service (201 — accepted;
                                                                             403 — the sender's key/time refused; 404/410 — gone)

Prints only the name of each delivery service, never a device address or key, never message text. Stores nothing.
A device subscribes to ONE installation: a phone turned on at the office computer's address hears nothing from a rented
server at another address until it is turned on there too (docs/TEAM_CHAT.md)."""
import os
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import team_chat as TC  # noqa: E402


def push_check(cfg, rest=()):
    """`team_chat.py push-check [person]` — why a device stays silent: is the signal on, is there a public https address,
    the sender's key, the devices each person turned on (delivery service only, never the address itself). With a person,
    a test signal goes to each of their devices now and the answer of the delivery service is printed (201 — accepted)."""
    pub = (TC.C.ccfg(cfg)["web"].get("public_url") or "").rstrip("/")
    print(f"device signal: {'on' if TC.push_on(cfg) else 'OFF (channels.chat.device_push: false)'}")
    print(f"public address: {pub or '— (no https public_url: an iPhone shows nothing)'}")
    print(f"title on the device: {TC.push_title(cfg)}")
    print(f"sender key: {os.path.join(TC.home(cfg), 'push_key.json')} · {'present' if os.path.exists(os.path.join(TC.home(cfg), 'push_key.json')) else 'not made yet'}")
    with TC._L:
        con = TC._db(cfg)
        try:
            rows = [dict(r) for r in con.execute("SELECT ep, uid, p, a, ts FROM push ORDER BY uid, ts")]
        finally:
            con.close()
    P = TC.people(cfg)
    for pid in P:
        mine = [r for r in rows if r["uid"] == pid]
        hosts = ", ".join(f"{urllib.parse.urlsplit(r['ep']).hostname} ({time.strftime('%d.%m %H:%M', time.localtime(r['ts']))})" for r in mine)
        print(f"  {pid}: {len(mine)} device(s){' · ' + hosts if hosts else ' — turned on from no device of THIS installation'}")
    who = [x for x in rest if not x.startswith("-")][:1]
    if not who:
        return 0
    pid = who[0]
    if pid not in P:
        print(f"no such person: {pid}")
        return 2
    t, key = TC.tx(cfg), TC._wkey(cfg)
    pl = {"k": "t", "n": 0, "b": t["wp_t"], "to": "/m/chat", "ti": TC.push_title(cfg)}
    if pub.startswith("https:"):
        pl.update({"web_push": 8030, "notification": {"title": pl["ti"], "body": pl["b"], "navigate": pub + "/m/chat", "app_badge": "0",
                                                     "tag": "fk-t", "mutable": True}})
    bad = 0
    for r in [r for r in rows if r["uid"] == pid]:
        host = urllib.parse.urlsplit(r["ep"]).hostname
        try:
            code = TC.WP.send(r["ep"], r["p"], r["a"], pl, key[0], pub if pub.startswith("https:") else "", "high", 120)
        except Exception as e:  # noqa: BLE001 — shown to the person who runs the check, nothing is stored
            code = f"{type(e).__name__}: {e}"[:160]
        print(f"  → {host}: {code}")
        bad += code != 201
    return 1 if bad else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cfg = TC.C.load_cfg(argv[argv.index("--config") + 1] if "--config" in argv else None)
    rest = [x for i, x in enumerate(argv) if x != "--config" and (i == 0 or argv[i - 1] != "--config")]
    return push_check(cfg, rest)


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
