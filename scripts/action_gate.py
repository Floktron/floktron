# -*- coding: utf-8 -*-
"""FLOKTRON · action_gate.py — a person's «yes» through another channel for the actions that matter.

A confirmation command (accept an answer from the quarantine, confirm a supplier's bank account, put a supplier on the
white list, hand out a package, give rights to a connection) is an ordinary command line: the script cannot know
whether a person or an AI assistant typed it. So such a command no longer acts at once:

  1. the first run puts the action in a queue and asks the manager — on the phone, not on this computer;
  2. the manager answers «Allow» or «No» (Telegram button; with sign-in protection of the page — Face ID);
  3. the same command, run again within the hour, acts — once. A different argument is a different action.

Every question, answer and action is one line of data/actions_gate.jsonl with a chain of fingerprints (like the mail
journal): a line removed or changed is found by `python3 scripts/action_gate.py --check`.

0.99.26: once a manager has a device, a question never goes back to Telegram buttons by itself (actions.fallback: wait);
with scripts/lockdown.py on nothing is confirmed at all.
Settings: config.yaml → actions: {confirm: auto | off, fallback: wait | telegram}. «auto» (default): asks when there is a channel to ask through
(telegram.manager_chat_ids); with no channel the command works as before and says so.

Honest limit: this stops a mistake and an assistant that was fooled into running a command. A program with the rights
of your user account can still change files directly — that is found (the chain, `update_check.py --verify`), not
prevented. No AI, no network of its own (the question goes through your Telegram bot).
"""
import datetime
import hashlib
import json
import os
import secrets
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

VALID_MIN = 60                 # an answer is good for this long, for one run
KINDS = {                      # the one list of actions that wait for a person
    "quarantine-accept": "accept an answer of an outside service into your base",
    "iban-ok": "confirm a supplier's bank account",
    "trust": "put a supplier on the white list",
    "expected": "release a held document for payment",
    "grant": "give an outside program rights to an area",
    "export": "hand out a package to an outside program",
    "core-keep": "keep changed files of the program as they are",       # scripts/core_guard.py
    "core-guard-off": "switch the core guard off",
    "addon-on": "switch on an add-on of your own",                       # scripts/addons.py
    "rights-keep": "accept a rights file changed past FLOKTRON",          # scripts/rights_guard.py
    "agent-add": "add an outside agent or give it a new key",           # scripts/agents.py (TEST)
    "agent-grant": "give an outside agent a right",
    "agent-accept": "take a proposal of an outside agent into your base",
}
T = {"en": dict(page="Open your FLOKTRON page on the phone — the question is at the top. The answer is given with Face ID / fingerprint / the phone's code.", ask="🔐 FLOKTRON asks: {what}\n{text}\n\nAsked on the company computer at {at}. If it was not you — press «No».",
                yes="✅ Allow", no="⛔ No", wait="⏳ Waiting for the manager's answer on the phone ({id}). Run the same command again after «Allow».",
                asked="🔐 Asked the manager on the phone ({id}). Run the same command again after «Allow» — within {m} minutes.",
                denied="⛔ The manager answered «No» ({id}) — nothing done.", ok="✅ Allowed by the manager ({id}).",
                nochan="ℹ️ No channel to ask the manager (telegram.manager_chat_ids is empty) — the command works without a second «yes».",
                fail="⛔ Could not ask the manager ({err}) — nothing done.",
                locked="⛔ Lockdown is on (scripts/lockdown.py) — nothing is confirmed, nothing done. Unlock on this computer: python3 scripts/lockdown.py off",
                nodev="⚠️ No device of a manager can sign the answer now (closed after days without use, or removed). Add the device again: "
                      "«➕ Add this device» on the page, then on the company computer `python3 scripts/passkey.py allow`. There are no Telegram buttons for this question."),
     "ru": dict(page='Откройте свою страницу FLOKTRON на телефоне — вопрос наверху. Ответ даётся через Face ID / отпечаток / код телефона.', ask="🔐 FLOKTRON спрашивает: {what}\n{text}\n\nЗапрошено на компьютере фирмы в {at}. Если это не вы — нажмите «Нет».",
                yes="✅ Разрешить", no="⛔ Нет", wait="⏳ Жду ответа управляющего на телефоне ({id}). Запустите ту же команду ещё раз после «Разрешить».",
                asked="🔐 Вопрос отправлен управляющему на телефон ({id}). Запустите ту же команду ещё раз после «Разрешить» — в течение {m} минут.",
                denied="⛔ Управляющий ответил «Нет» ({id}) — ничего не сделано.", ok="✅ Разрешено управляющим ({id}).",
                nochan="ℹ️ Некого спросить (telegram.manager_chat_ids пуст) — команда работает без второго «да».",
                fail="⛔ Не удалось спросить управляющего ({err}) — ничего не сделано.",
                locked="⛔ Включена блокировка (scripts/lockdown.py) — ничего не подтверждается, ничего не сделано. Снять на этом компьютере: python3 scripts/lockdown.py off",
                nodev="⚠️ Сейчас ни одно устройство управляющего не может подписать ответ (закрыто после дней без входа или убрано). Добавьте устройство заново: "
                      "«➕ Добавить это устройство» на странице, затем на компьютере фирмы `python3 scripts/passkey.py allow`. Кнопок Telegram для этого вопроса нет."),
     "lv": dict(page='Atveriet savu FLOKTRON lapu tālrunī — jautājums ir augšā. Atbildi dod ar Face ID / pirksta nospiedumu / tālruņa kodu.', ask="🔐 FLOKTRON jautā: {what}\n{text}\n\nPieprasīts uzņēmuma datorā {at}. Ja tas nebijāt jūs — spiediet «Nē».",
                yes="✅ Atļaut", no="⛔ Nē", wait="⏳ Gaidu vadītāja atbildi tālrunī ({id}). Palaidiet to pašu komandu vēlreiz pēc «Atļaut».",
                asked="🔐 Jautājums nosūtīts vadītājam uz tālruni ({id}). Palaidiet to pašu komandu vēlreiz pēc «Atļaut» — {m} minūšu laikā.",
                denied="⛔ Vadītājs atbildēja «Nē» ({id}) — nekas nav izdarīts.", ok="✅ Vadītājs atļāva ({id}).",
                nochan="ℹ️ Nav kam jautāt (telegram.manager_chat_ids ir tukšs) — komanda strādā bez otrā «jā».",
                fail="⛔ Neizdevās pajautāt vadītājam ({err}) — nekas nav izdarīts.",
                locked="⛔ Ieslēgta bloķēšana (scripts/lockdown.py) — nekas netiek apstiprināts, nekas nav izdarīts. Noņemt šajā datorā: python3 scripts/lockdown.py off",
                nodev="⚠️ Pašlaik neviena vadītāja ierīce nevar parakstīt atbildi (slēgta pēc dienām bez ieejas vai noņemta). Pievienojiet ierīci no jauna: "
                      "«➕ Pievienot šo ierīci» lapā, pēc tam uzņēmuma datorā `python3 scripts/passkey.py allow`. Telegram pogu šim jautājumam nav.")}
WHAT = {"ru": {"quarantine-accept": "принять ответ внешнего сервиса в вашу базу", "iban-ok": "подтвердить банковский счёт поставщика",
               "trust": "внести поставщика в белый список", "expected": "выпустить задержанный документ к оплате",
               "grant": "дать внешней программе права на раздел", "export": "выдать пакет внешней программе",
               "core-keep": "оставить изменённые файлы программы как есть", "core-guard-off": "выключить сторож ядра", "rights-keep": "принять файл прав, изменённый мимо FLOKTRON", "addon-on": "включить своё дополнение",
               "agent-add": "добавить внешнего агента или выдать ему новый ключ", "agent-grant": "дать внешнему агенту право",
               "agent-accept": "принять предложение внешнего агента в вашу базу"},
        "lv": {"quarantine-accept": "pieņemt ārēja servisa atbildi jūsu bāzē", "iban-ok": "apstiprināt piegādātāja bankas kontu",
               "trust": "iekļaut piegādātāju baltajā sarakstā", "expected": "atlaist aizturēto dokumentu apmaksai",
               "grant": "dot ārējai programmai tiesības uz sadaļu", "export": "izsniegt paketi ārējai programmai",
               "core-keep": "atstāt mainītos programmas failus, kā ir", "core-guard-off": "izslēgt kodola sargu", "rights-keep": "pieņemt tiesību failu, kas mainīts garām FLOKTRON", "addon-on": "ieslēgt savu papildinājumu",
               "agent-add": "pievienot ārēju aģentu vai izsniegt tam jaunu atslēgu", "agent-grant": "dot ārējam aģentam tiesības",
               "agent-accept": "pieņemt ārēja aģenta priekšlikumu jūsu bāzē"}}


def _lang(cfg):
    lang = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return lang if lang in T else "en"


def _data(cfg, data=None):
    if data:
        return data
    try:
        import channels as C
        return C.data_dir(cfg)
    except Exception:  # noqa: BLE001
        return os.path.join(ROOT, "data")


def _paths(cfg, data=None):
    d = _data(cfg, data)
    return os.path.join(d, "actions_gate.json"), os.path.join(d, "actions_gate.jsonl")


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path, st):
    import durable
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1, sort_keys=True)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    durable.replace(tmp, path)


def journal(log, **row):
    from mail import send as S           # the same chained journal as the mail gate — one way to check both
    S.journal(log, **row)


def fingerprint(kind, args):
    """One action = its kind and its exact arguments. Another account, another ID — another action, another «yes»."""
    body = json.dumps([kind, args], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:20]


def mode(cfg):
    m = str(((cfg or {}).get("actions") or {}).get("confirm") or "auto").lower()
    return m if m in ("auto", "off") else "auto"


def _signers(cfg, closed_too=False):
    """{person id: [stored public keys]} — managers of the page (/m) who turned sign-in protection on, when the page
    has an https address. Their phone can sign an answer (Face ID / fingerprint / code).
    closed_too — also the keys closed after idle_days: they sign nothing, but they say «this manager has a phone check»."""
    try:
        import channels as C
        url = C.ccfg(cfg)["web"].get("public_url") or ""
        if not url.startswith("https://"):
            return {}
        creds = (C._read_json(os.path.join(C.data_dir(cfg), "passkeys.json")) or {}).get("creds") or {}
        live = {pid: [x for x in creds.get(pid) or [] if closed_too or not x.get("exp")] for pid, u in C.people(cfg).items() if u.get("manager")}
        return {pid: lst for pid, lst in live.items() if lst}      # 0.85.4: a key closed after idle_days does not sign answers
    except Exception:  # noqa: BLE001
        return {}


def fallback(cfg):
    """actions.fallback: wait (default) | telegram. What happens when a manager has a device but none of them can sign
    now (all closed after days without use). «wait» (0.99.26): the question waits for a device — it never goes back to
    Telegram buttons by itself. «telegram»: buttons, as before 0.99.26."""
    f = str(((cfg or {}).get("actions") or {}).get("fallback") or "wait").lower()
    return f if f in ("wait", "telegram") else "wait"


def _where(cfg):
    """Which FLOKTRON asks — the company's name and the page's address: a manager may have more than one on the phone."""
    try:
        name = str(((cfg or {}).get("company") or {}).get("name") or "").strip()[:60]
        host = _rp(cfg)[0]
        return "\n📍 " + " · ".join(x for x in (name, host and host + "/m") if x) if name or host else ""
    except Exception:  # noqa: BLE001
        return ""


def _rp(cfg):
    import urllib.parse
    import channels as C
    host = urllib.parse.urlsplit(C.ccfg(cfg)["web"].get("public_url") or "").hostname or ""
    return host, f"https://{host}"


def channel(cfg):
    """Through what the manager is asked: 'passkey' (a manager's phone signs the answer on the page /m), else
    'telegram' (a button in the manager's chat), else '' (nobody to ask)."""
    tg = (cfg or {}).get("telegram") or {}
    if not tg.get("manager_chat_ids"):
        return ""
    if _signers(cfg):
        return "passkey"
    if fallback(cfg) == "wait" and _signers(cfg, closed_too=True):   # 0.99.26: a phone check that was on does not turn into a button silently
        return "passkey"
    return "telegram"


def _presses(cfg, since, entry=None, fp=""):
    """{id: 'y' | 'n'} — answers not older than `since`. Asked through Telegram: a press from a MANAGER's chat only.
    Asked through the page: only an answer SIGNED by a manager's phone for exactly this action counts — a line
    written into the file by anything else does not."""
    signed = (entry or {}).get("via") == "passkey"
    signers = _signers(cfg) if signed else {}
    try:
        import channels as C
        path = C.paths(cfg)["actions"]
    except Exception:  # noqa: BLE001
        return {}
    mgr = {str(x) for x in ((cfg.get("telegram") or {}).get("manager_chat_ids") or [])}
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if '"act"' not in line:
                    continue
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if a.get("kind") != "act" or a.get("ans") not in ("y", "n") or str(a.get("ts", "")) < since:
                    continue
                if signed:
                    import passkey
                    rp, origin = _rp(cfg)
                    if not (str(a.get("key")) == entry["id"] and isinstance(a.get("pk"), dict) and passkey.act_signed(
                            signers.get(str(a.get("person"))), rp, origin, entry["id"], fp, a["ans"], a["pk"])):
                        continue
                elif str(a.get("chat")) not in mgr or a.get("pk"):
                    continue
                out.setdefault(str(a.get("key")), a["ans"])              # the FIRST answer stands
    except OSError:
        pass
    return out


def _ask(cfg, text, buttons):
    import page_guard
    return page_guard.notify(cfg, text, buttons)


def confirm(cfg, kind, text, args, data=None, out=print, ask=None, now=None):
    """May this action run now? → True / False. `text` is what the manager reads on the phone (plain words, no
    secrets: an account is shown shortened by the caller). `args` — the exact arguments of the action."""
    if kind not in KINDS:
        raise ValueError(f"unknown action kind: {kind}")
    t = T[_lang(cfg)]
    if mode(cfg) == "off":
        return True
    state_p, log = _paths(cfg, data)
    try:
        import lockdown
        locked = lockdown.active(_data(cfg, data))
    except Exception:  # noqa: BLE001
        locked = False
    if locked:                                                           # 0.99.26: scripts/lockdown.py — nothing is confirmed
        journal(log, kind=kind, fp=fingerprint(kind, args), result="lockdown — not done")
        out(t["locked"])
        return False
    if not channel(cfg):
        out(t["nochan"])
        return True
    now = now or time.time()
    fp = fingerprint(kind, args)
    st = _load(state_p)
    for k in [k for k, e in st.items() if e.get("until", 0) < now]:      # old questions fall away
        st.pop(k)
    e = st.get(fp)
    if e:
        ans = _presses(cfg, e["asked_ts"], e, fp).get(e["id"])
        if ans == "y":
            st.pop(fp)
            _save(state_p, st)
            journal(log, kind=kind, fp=fp, id=e["id"], result="allowed — done")
            out(t["ok"].format(id=e["id"]))
            return True
        if ans == "n":
            st.pop(fp)
            _save(state_p, st)
            journal(log, kind=kind, fp=fp, id=e["id"], result="refused")
            out(t["denied"].format(id=e["id"]))
            return False
        _save(state_p, st)
        out(t["wait"].format(id=e["id"]))
        return False
    aid = secrets.token_hex(4)
    what = (WHAT.get(_lang(cfg)) or {}).get(kind) or KINDS[kind]
    stamp = datetime.datetime.fromtimestamp(now)
    msg = t["ask"].format(what=what, text=str(text)[:600], at=stamp.strftime("%H:%M"))
    via = channel(cfg)
    if via == "passkey":            # no buttons: the answer is given on the page, under Face ID / fingerprint / code
        nodev = "" if _signers(cfg) else "\n\n" + t["nodev"]
        err = (ask or _ask)(cfg, msg + "\n\n" + t["page"] + _where(cfg) + nodev, None)
        if nodev:
            out(t["nodev"])
    else:
        err = (ask or _ask)(cfg, msg, [(t["yes"], f"fk:act:{aid}:y"), (t["no"], f"fk:act:{aid}:n")])
    if err:                                                              # nobody was asked → nothing is done
        journal(log, kind=kind, fp=fp, result="could not ask — not done")
        out(t["fail"].format(err=str(err)[:100]))
        return False
    st[fp] = {"id": aid, "kind": kind, "asked_ts": stamp.strftime("%Y-%m-%d %H:%M"), "until": now + VALID_MIN * 60,
              "via": via, "what": what, "text": str(text)[:600]}
    _save(state_p, st)
    journal(log, kind=kind, fp=fp, id=aid, result=f"asked ({via})")
    out(t["asked"].format(id=aid, m=VALID_MIN))
    return False


def waiting(cfg, data=None, now=None):
    """Questions that wait for a signed answer on the page → [(id, fingerprint, what, text)]. A question that already
    has a signed answer is not shown again: the command that asked picks the answer up on its next run, and until
    then the page would offer the same card a second time."""
    now = now or time.time()
    out = []
    for fp, e in sorted(_load(_paths(cfg, data)[0]).items()):
        if e.get("via") != "passkey" or e.get("until", 0) <= now:
            continue
        try:
            done = _presses(cfg, e["asked_ts"], e, fp).get(e["id"])
        except Exception:  # noqa: BLE001 — a fault here must not hide a question
            done = None
        if not done:
            out.append((e["id"], fp, e.get("what", ""), e.get("text", "")))
    return out


def check(cfg=None, data=None):
    """Is the gate in place? → (ok, [lines]). Read only."""
    from mail import send as S
    state_p, log = _paths(cfg or {}, data)
    jok, jmsg = S.verify_journal(log)
    m, ch = mode(cfg or {}), channel(cfg or {})
    lines = [("✅" if m == "auto" and ch else "⚠️") + f" confirmation of actions: {m}"
             + ("" if m == "off" else (f" · asks through {ch}" if ch else " · nobody to ask — commands act at once")),
             ("✅" if jok else "❌") + f" journal data/actions_gate.jsonl: {jmsg}",
             f"ℹ️ waiting for an answer: {sum(1 for e in _load(state_p).values() if e.get('until', 0) > time.time())}",
             "ℹ️ actions that wait for a person: " + ", ".join(sorted(KINDS))]
    return bool(jok and (m == "off" or ch)), lines


if __name__ == "__main__":
    import argparse
    import utf8_console  # noqa: F401
    ap = argparse.ArgumentParser(description="FLOKTRON · confirmation of actions: is it in place? (reads only)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    a = ap.parse_args()
    conf = {}
    if os.path.exists(a.config):
        import yaml
        with open(a.config, encoding="utf-8") as fh:
            conf = yaml.safe_load(fh) or {}
    good, lines_ = check(conf)
    print("\n".join(lines_))
    sys.exit(0 if good else 1)
