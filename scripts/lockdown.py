# -*- coding: utf-8 -*-
"""FLOKTRON · lockdown.py — «the manager's Telegram may be in other hands»: one command on the company computer.

    python3 scripts/lockdown.py on        # lock
    python3 scripts/lockdown.py off       # unlock (only here, on this computer)
    python3 scripts/lockdown.py           # is it on?

While it is on:
  • the page (/m) is closed for requests from outside, and every open sign-in session ends (page_guard, passkey);
  • presses from Telegram that change protection are not acted on (page_guard: «Open again», «Sign out everywhere»,
    «New link», «Allow» a device, «Turn off protection»);
  • the confirmation of actions (action_gate) refuses: questions that waited fall away, new ones are not asked;
  • the bot does not take commands, pictures or presses from manager chats, and trusted debuggers are paused
    (scripts/bot/telegram_bot.py); the team's own work buttons keep working.
Nothing is deleted: the lists of managers and debuggers, the devices and the links stay as they are. After `off` the page
opens again and each phone is asked for Face ID / fingerprint / code once more.

There is no way to turn it on or off from Telegram or from the page — by design: the lock is for the hour when the
manager's Telegram account cannot be trusted. State: data/lockdown.json. Every on / off is one line in
data/lockdown.jsonl. What it does not do: it does not get the Telegram account back, does not change the bot token
(docs/TELEGRAM.md) and does not stop a program that already runs on this computer under your user account."""
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

T = {"en": dict(on="🚨 Lockdown is ON since {at}. The page is closed from outside, manager chats in Telegram are not listened to, "
                   "actions are not confirmed, debuggers are paused.\nUnlock: python3 scripts/lockdown.py off",
                off="Lockdown is off.", was_on="It is already on (since {at}).", was_off="It is not on.",
                done_on="🚨 Locked. {n} sign-in session(s) of the page ended, {q} waiting question(s) dropped.\n"
                        "Next: get the Telegram account back and check its devices (docs/TELEGRAM.md, «If the manager's "
                        "Telegram account is taken over»). Then: python3 scripts/lockdown.py off",
                done_off="Unlocked. The page opens from outside again; every phone is asked for Face ID / fingerprint / code once more.\n"
                         "Look at: telegram.manager_chat_ids, the debuggers (/debuggers), the devices (python3 scripts/passkey.py list)."),
     "ru": dict(on="🚨 Блокировка ВКЛЮЧЕНА с {at}. Страница снаружи закрыта, чаты управляющих в Telegram не слушаются, "
                   "действия не подтверждаются, отладчики приостановлены.\nСнять: python3 scripts/lockdown.py off",
                off="Блокировка выключена.", was_on="Уже включена (с {at}).", was_off="Она не включена.",
                done_on="🚨 Заблокировано. Сеансов страницы закрыто: {n}, вопросов снято: {q}.\n"
                        "Дальше: верните аккаунт Telegram и проверьте его устройства (docs/TELEGRAM.md, «If the manager's "
                        "Telegram account is taken over»). Потом: python3 scripts/lockdown.py off",
                done_off="Блокировка снята. Страница снаружи снова открывается; каждый телефон ещё раз спросит Face ID / отпечаток / код.\n"
                         "Проверьте: telegram.manager_chat_ids, отладчиков (/debuggers), устройства (python3 scripts/passkey.py list)."),
     "lv": dict(on="🚨 Bloķēšana IESLĒGTA kopš {at}. Lapa no ārpuses aizvērta, vadītāju Telegram čati netiek klausīti, "
                   "darbības netiek apstiprinātas, atkļūdotāji apturēti.\nNoņemt: python3 scripts/lockdown.py off",
                off="Bloķēšana izslēgta.", was_on="Jau ieslēgta (kopš {at}).", was_off="Tā nav ieslēgta.",
                done_on="🚨 Bloķēts. Aizvērtas lapas sesijas: {n}, noņemti jautājumi: {q}.\n"
                        "Tālāk: atgūstiet Telegram kontu un pārbaudiet tā ierīces (docs/TELEGRAM.md, «If the manager's "
                        "Telegram account is taken over»). Pēc tam: python3 scripts/lockdown.py off",
                done_off="Bloķēšana noņemta. Lapa no ārpuses atkal atveras; katrs tālrunis vēlreiz prasīs Face ID / nospiedumu / kodu.\n"
                         "Pārbaudiet: telegram.manager_chat_ids, atkļūdotājus (/debuggers), ierīces (python3 scripts/passkey.py list).")}


def _path(data_dir):
    return os.path.join(data_dir, "lockdown.json")


def state(data_dir):
    """{} — not on; {"on": True, "at": "…"} — on. A file that cannot be read counts as ON: a damaged lock stays shut."""
    p = _path(data_dir)
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("on") else {}
    except (OSError, ValueError):
        return {"on": True, "at": "?"}


def active(data_dir):
    return bool(state(data_dir))


def active_cfg(cfg):
    try:
        import task_notice
        return active(task_notice.data_dir(cfg or {}))
    except Exception:  # noqa: BLE001 — a broken config never opens the lock, and never invents one
        return False


def _log(data_dir, what, **more):
    row = {"ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "what": what}
    row.update(more)
    with open(os.path.join(data_dir, "lockdown.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _write(path, d):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    import durable
    durable.replace(tmp, path)


def _end_sessions(data_dir):
    """Every open sign-in session of the page ends: the epoch of each person with a device grows by one."""
    p = os.path.join(data_dir, "passkeys.json")
    try:
        with open(p, encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return 0
    creds = st.get("creds") or {}
    ep = st.setdefault("epoch", {})
    for pid in creds:
        ep[pid] = int(ep.get(pid, 0)) + 1
    for a in (st.get("asks") or {}).values():           # a device that waited for «Allow» is not let in afterwards
        if a.get("state") in ("wait", "ok"):
            a["state"] = "no"
    _write(p, st)
    return len(creds)


def _drop_questions(data_dir):
    p = os.path.join(data_dir, "actions_gate.json")
    try:
        with open(p, encoding="utf-8") as f:
            n = len(json.load(f) or {})
    except (OSError, ValueError):
        return 0
    _write(p, {})
    return n


def turn_on(data_dir, now=None):
    """→ (changed, sessions ended, questions dropped)."""
    os.makedirs(data_dir, exist_ok=True)
    if active(data_dir):
        return False, 0, 0
    at = (now or datetime.datetime.now()).strftime("%d.%m.%Y %H:%M")
    _write(_path(data_dir), {"on": True, "at": at})      # the lock first, the clean-up after it
    n, q = _end_sessions(data_dir), _drop_questions(data_dir)
    _log(data_dir, "on", sessions=n, questions=q)
    return True, n, q


def turn_off(data_dir):
    if not os.path.exists(_path(data_dir)):
        return False
    _end_sessions(data_dir)                              # whoever signed in at the last second signs in again
    os.remove(_path(data_dir))
    _log(data_dir, "off")
    return True


def _lang(cfg):
    lg = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return lg if lg in T else "en"


def line(cfg):
    """One line for health.py / the desk: '' when it is not on."""
    try:
        import task_notice
        st = state(task_notice.data_dir(cfg or {}))
    except Exception:  # noqa: BLE001
        return ""
    return T[_lang(cfg)]["on"].format(at=st.get("at", "?")) if st else ""


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="FLOKTRON · lockdown: close the page, stop listening to manager chats, refuse confirmations. "
                                             "Only on this computer.")
    ap.add_argument("what", nargs="?", choices=["on", "off", "status"], default="status")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    a = ap.parse_args(argv)
    import task_notice
    try:
        import yaml
        with open(a.config, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        cfg["_path"] = a.config
    except Exception:  # noqa: BLE001 — a config that does not read must not stop the lock: the default data folder is used
        cfg = {}
    d = task_notice.data_dir(cfg)
    t = T[_lang(cfg)]
    st = state(d)
    if a.what == "on":
        ok, n, q = turn_on(d)
        print(t["done_on"].format(n=n, q=q) if ok else t["was_on"].format(at=st.get("at", "?")))
    elif a.what == "off":
        print(t["done_off"] if turn_off(d) else t["was_off"])
    else:
        print(t["on"].format(at=st.get("at", "?")) if st else t["off"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
