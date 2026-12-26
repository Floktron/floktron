# -*- coding: utf-8 -*-
"""FLOKTRON · bridge_watch.py — the mail bridge of Proton Mail is open before a mail run (0.99.11).

With `mail.provider: proton_bridge` every letter goes through the Proton Mail Bridge program on this computer. When
Bridge is closed (after an update, a restart of the computer, a crash) the mail runs fail until a person opens it —
in a real company that was almost every failed run. Before each run that reads or sends mail:

1. Is Bridge answering on this computer (127.0.0.1, its IMAP and SMTP ports)? Yes → nothing else happens.
2. No → it is started once (macOS: `open -g -a "Proton Mail Bridge"`; Windows: the program from its usual folder;
   Linux: `protonmail-bridge --noninteractive` if it is installed) and given up to 40 seconds.
3. Still closed → ONE message to the manager in Telegram: since when the mail bridge is closed and what to do. No
   message every half hour: the next one only when it was open again in between.
4. Open again after such a message → one short line «the mail bridge works again».

Never more than one start in 30 minutes. Nothing is read from the mailbox here and nothing leaves the computer except
the Telegram line. Other providers (Gmail, SMTP) → this script does nothing.

    python3 scripts/bridge_watch.py          # check now (and start Bridge if closed)
    python3 scripts/bridge_watch.py --dry    # check only, start and send nothing

Settings: config.yaml → mail.bridge_watch: false — never start Bridge, never message (default: on).
"""
import argparse
import datetime
import json
import os
import shutil
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

HOST = "127.0.0.1"
PORTS = (1143, 1025)          # IMAP, SMTP of Bridge (scripts/mail/read.py, scripts/mail/send.py)
START_GAP = 1800              # at most one start in 30 minutes
WAIT_S = 40                   # Bridge needs a few seconds to open its ports
FILE = "bridge_watch.json"

T = {
    "en": dict(down="📭 FLOKTRON: the mail bridge (Proton Mail Bridge) is closed since {since}. Letters wait and are not lost. "
                    "Starting it by itself did not help. Open Proton Mail Bridge on the office computer and sign in if it asks.",
               up="📬 FLOKTRON: the mail bridge works again — letters go as usual."),
    "lv": dict(down="📭 FLOKTRON: pasta tilts (Proton Mail Bridge) ir aizvērts kopš {since}. Vēstules gaida un nepazūd. "
                    "Automātiska palaišana nepalīdzēja. Atveriet Proton Mail Bridge biroja datorā un pierakstieties, ja tas prasa.",
               up="📬 FLOKTRON: pasta tilts atkal darbojas — vēstules iet kā parasti."),
    "ru": dict(down="📭 FLOKTRON: почтовый мост (Proton Mail Bridge) закрыт с {since}. Письма ждут и не теряются. "
                    "Запустить его автоматически не удалось. Откройте Proton Mail Bridge на офисном компьютере и войдите, если он попросит.",
               up="📬 FLOKTRON: почтовый мост снова работает — письма идут как обычно."),
}


def open_ports(host=HOST, ports=PORTS, timeout=2.0):
    """True when every port answers."""
    for p in ports:
        try:
            with socket.create_connection((host, p), timeout=timeout):
                pass
        except OSError:
            return False
    return True


def start_cmd(platform=sys.platform, env=os.environ, which=shutil.which, exists=os.path.exists):
    """The command that opens Bridge on this system, or None."""
    if platform == "darwin":
        return ["open", "-g", "-a", "Proton Mail Bridge"]
    if platform.startswith("win"):
        for base in (env.get("ProgramFiles"), env.get("ProgramFiles(x86)"), env.get("LOCALAPPDATA")):
            if not base:
                continue
            for rel in (("Proton AG", "Proton Mail Bridge", "bridge-gui.exe"), ("Proton AG", "Proton Mail Bridge", "proton-bridge.exe"),
                        ("Programs", "Proton AG", "Proton Mail Bridge", "bridge-gui.exe")):
                p = os.path.join(base, *rel)
                if exists(p):
                    return [p]
        return None
    for name in ("protonmail-bridge", "proton-bridge"):
        p = which(name)
        if p:
            return [p, "--noninteractive"]
    return None


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path, d):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    import durable
    durable.replace(tmp, path)              # a power cut never leaves an empty file


def check(cfg, data, now=None, probe=open_ports, start=None, send=None, sleep=time.sleep, dry=False):
    """→ «off» (not Proton / switched off), «ok», «started» (was closed, opened now), «down» (still closed)."""
    mail = (cfg or {}).get("mail") or {}
    if str(mail.get("provider") or "").strip().lower() != "proton_bridge" or mail.get("bridge_watch") is False:
        return "off"
    now = now or time.time()
    path = os.path.join(data, FILE)
    st = _load(path)
    lang = str((cfg.get("company") or {}).get("language") or "en").lower()
    t = T.get(lang) or T["en"]
    if probe():
        if st.get("alerted") and not dry and send:
            send(t["up"])
        if st and not dry:
            _save(path, {})
        return "ok"
    if dry:
        return "down"
    st.setdefault("since", now)
    res = "down"
    if not st.get("started") or now - float(st["started"]) >= START_GAP:
        st["started"] = now
        cmd = (start or start_cmd)()
        if cmd:
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # nosec B603 — a fixed program name
            except OSError:
                cmd = None
        if cmd:
            for _ in range(int(WAIT_S / 5)):
                sleep(5)
                if probe():
                    res = "started"
                    break
    if res == "started":
        if st.get("alerted") and send:
            send(t["up"])
        _save(path, {})
        print("bridge_watch: Proton Mail Bridge was closed — started")
        return res
    if not st.get("alerted") and send:
        send(t["down"].format(since=datetime.datetime.fromtimestamp(float(st["since"])).strftime("%d.%m %H:%M")))
        st["alerted"] = now
    _save(path, st)
    print("bridge_watch: Proton Mail Bridge is closed — the manager is told once")
    return res


def _send(text):
    try:
        import channels as C
        import page_guard as PG
        PG.notify(C.load_cfg(), text)
    except Exception:  # noqa: BLE001 — no Telegram: the log line is enough
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="Is Proton Mail Bridge open? Start it once, tell the manager once.")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=os.path.join(ROOT, "data"))
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    cfg = {}
    if os.path.exists(a.config):
        import yaml
        with open(a.config, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    os.makedirs(a.data, exist_ok=True)
    r = check(cfg, a.data, send=_send, dry=a.dry)
    print(f"bridge_watch: {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
