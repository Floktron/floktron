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
The gate guards itself too: once it has worked, `confirm: off`, another list of managers or a weaker way to ask, written
into config.yaml, does not act at once. The managers and the way that were in force go on until the manager says «yes»:
`python3 scripts/action_gate.py --accept` (run again after «Allow»). A new list of managers also comes into force by
itself 24 hours after the earlier managers were told — so a lost phone does not lock the company out; `off` never does.
The page and the bot look at config.yaml every minute (start_watch): the earlier managers are told at once — Telegram,
their page, a signal on the device, e-mail — and again after 6, 12 and 20 hours, and their «No» stops the change at any
moment. What is in force is kept in ~/.floktron/gate_settings.json, for each config file, whatever data_dir the file names.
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

MEMORY = os.path.join(os.path.expanduser("~"), ".floktron", "gate_settings.json")   # never a place config.yaml can choose
CONFIG = os.path.join(ROOT, "config", "config.yaml")
HOLD_H = 24                    # other managers in config.yaml count without a «yes» this long after the earlier ones were told
UNTOLD_H = 72                  # … and this long when no message could be delivered to any of them
REMIND_H = (6, 12, 20)         # hours after the first message: the earlier managers are reminded
RETRY_S = 600                  # nobody could be told: the next try
GAP_S = 600                    # nobody looked for longer than this (computer off, network down): that time does not count
VALID_MIN = 60                 # an answer is good for this long, for one run
KINDS = {                      # the one list of actions that wait for a person
    "gate-settings": "change who confirms actions, or switch the confirmation off",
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
}
T = {"en": dict(page="Open your FLOKTRON page on the phone — the question is at the top. The answer is given with Face ID / fingerprint / the phone's code.", ask="🔐 FLOKTRON asks: {what}\n{text}\n\nAsked on the company computer at {at}. If it was not you — press «No».",
                yes="✅ Allow", no="⛔ No", wait="⏳ Waiting for the manager's answer on the phone ({id}). Run the same command again after «Allow».",
                asked="🔐 Asked the manager on the phone ({id}). Run the same command again after «Allow» — within {m} minutes.",
                denied="⛔ The manager answered «No» ({id}) — nothing done.", ok="✅ Allowed by the manager ({id}).",
                nochan="ℹ️ No channel to ask the manager (telegram.manager_chat_ids is empty) — the command works without a second «yes».",
                held="⚠️ config.yaml changes the confirmation of actions ({what}) without the manager's «yes» — the earlier settings stay. "
                     "Confirm it: python3 scripts/action_gate.py --accept", same="Nothing to accept — the settings are the ones in force.",
                taken="✅ The new settings of the confirmation are in force.",
                lost="⛔ The memory of the confirmation cannot be read ({p}) — nothing is confirmed, nothing done. Bring the file back from a copy; "
                     "without a copy delete it and its .bak yourself: the settings in config.yaml then count, look at them first.",
                unsaved="⛔ The memory of the confirmation cannot be written ({p}) — nothing done. This user needs the right to write there.",
                told="⚠️ FLOKTRON: config.yaml on the company computer changes who confirms actions or how ({what}). The earlier settings stay for now.",
                again="⏰ FLOKTRON, a reminder: the change of who confirms actions ({what}) still waits for your answer.",
                auto="Without your answer new managers or another data_dir come into force by themselves in {h} hours.",
                never="Without your «yes» nothing changes.", stop="If it was not you — press «No»: the change stops. Then put config.yaml back.",
                where="«Allow» and «No» are also on your FLOKTRON page.", came="⚠️ FLOKTRON: the new settings of the confirmation are in force ({what}) — there was no answer from the earlier managers.",
                push="⚠️ A change of who confirms actions waits for your answer",
                fail="⛔ Could not ask the manager ({err}) — nothing done.",
                locked="⛔ Lockdown is on (scripts/lockdown.py) — nothing is confirmed, nothing done. Unlock on this computer: python3 scripts/lockdown.py off",
                nodev="⚠️ No device of a manager can sign the answer now (closed after days without use, or removed). Add the device again: "
                      "«➕ Add this device» on the page, then on the company computer `python3 scripts/passkey.py allow`. There are no Telegram buttons for this question."),
     "ru": dict(page='Откройте свою страницу FLOKTRON на телефоне — вопрос наверху. Ответ даётся через Face ID / отпечаток / код телефона.', ask="🔐 FLOKTRON спрашивает: {what}\n{text}\n\nЗапрошено на компьютере фирмы в {at}. Если это не вы — нажмите «Нет».",
                yes="✅ Разрешить", no="⛔ Нет", wait="⏳ Жду ответа управляющего на телефоне ({id}). Запустите ту же команду ещё раз после «Разрешить».",
                asked="🔐 Вопрос отправлен управляющему на телефон ({id}). Запустите ту же команду ещё раз после «Разрешить» — в течение {m} минут.",
                denied="⛔ Управляющий ответил «Нет» ({id}) — ничего не сделано.", ok="✅ Разрешено управляющим ({id}).",
                nochan="ℹ️ Некого спросить (telegram.manager_chat_ids пуст) — команда работает без второго «да».",
                held="⚠️ В config.yaml изменено подтверждение действий ({what}) без «да» управляющего — действуют прежние настройки. "
                     "Подтвердить: python3 scripts/action_gate.py --accept", same="Подтверждать нечего — действуют настройки из файла.",
                taken="✅ Новые настройки подтверждения действуют.",
                lost="⛔ Не читается память подтверждения ({p}) — ничего не подтверждается, ничего не сделано. Верните файл из копии; если копии нет, "
                     "удалите его и .bak сами: тогда действует config.yaml, сначала проверьте его.",
                unsaved="⛔ Не удаётся записать память подтверждения ({p}) — ничего не сделано. Этому пользователю нужно право записи туда.",
                told="⚠️ FLOKTRON: в config.yaml на компьютере фирмы изменено, кто или как подтверждает действия ({what}). Пока действуют прежние настройки.",
                again="⏰ FLOKTRON, напоминание: изменение того, кто подтверждает действия ({what}), всё ещё ждёт вашего ответа.",
                auto="Без вашего ответа новые управляющие или другая data_dir вступят в силу сами через {h} ч.",
                never="Без вашего «да» ничего не изменится.", stop="Если это не вы — нажмите «Нет»: изменение остановится. Затем верните прежний config.yaml.",
                where="«Разрешить» и «Нет» есть и на вашей странице FLOKTRON.", came="⚠️ FLOKTRON: новые настройки подтверждения вступили в силу ({what}) — прежние управляющие не ответили.",
                push="⚠️ Изменение того, кто подтверждает действия, ждёт вашего ответа",
                fail="⛔ Не удалось спросить управляющего ({err}) — ничего не сделано.",
                locked="⛔ Включена блокировка (scripts/lockdown.py) — ничего не подтверждается, ничего не сделано. Снять на этом компьютере: python3 scripts/lockdown.py off",
                nodev="⚠️ Сейчас ни одно устройство управляющего не может подписать ответ (закрыто после дней без входа или убрано). Добавьте устройство заново: "
                      "«➕ Добавить это устройство» на странице, затем на компьютере фирмы `python3 scripts/passkey.py allow`. Кнопок Telegram для этого вопроса нет."),
     "lv": dict(page='Atveriet savu FLOKTRON lapu tālrunī — jautājums ir augšā. Atbildi dod ar Face ID / pirksta nospiedumu / tālruņa kodu.', ask="🔐 FLOKTRON jautā: {what}\n{text}\n\nPieprasīts uzņēmuma datorā {at}. Ja tas nebijāt jūs — spiediet «Nē».",
                yes="✅ Atļaut", no="⛔ Nē", wait="⏳ Gaidu vadītāja atbildi tālrunī ({id}). Palaidiet to pašu komandu vēlreiz pēc «Atļaut».",
                asked="🔐 Jautājums nosūtīts vadītājam uz tālruni ({id}). Palaidiet to pašu komandu vēlreiz pēc «Atļaut» — {m} minūšu laikā.",
                denied="⛔ Vadītājs atbildēja «Nē» ({id}) — nekas nav izdarīts.", ok="✅ Vadītājs atļāva ({id}).",
                nochan="ℹ️ Nav kam jautāt (telegram.manager_chat_ids ir tukšs) — komanda strādā bez otrā «jā».",
                held="⚠️ config.yaml mainīta darbību apstiprināšana ({what}) bez vadītāja «jā» — spēkā paliek iepriekšējie iestatījumi. "
                     "Apstiprināt: python3 scripts/action_gate.py --accept", same="Nav ko apstiprināt — spēkā ir faila iestatījumi.",
                taken="✅ Jaunie apstiprināšanas iestatījumi ir spēkā.",
                lost="⛔ Apstiprināšanas atmiņu nevar nolasīt ({p}) — nekas netiek apstiprināts, nekas nav izdarīts. Atjaunojiet failu no kopijas; ja "
                     "kopijas nav, izdzēsiet to un .bak paši: tad spēkā ir config.yaml, vispirms to pārbaudiet.",
                unsaved="⛔ Apstiprināšanas atmiņu nevar ierakstīt ({p}) — nekas nav izdarīts. Šim lietotājam vajadzīgas rakstīšanas tiesības tur.",
                told="⚠️ FLOKTRON: uzņēmuma datorā config.yaml mainīts, kas vai kā apstiprina darbības ({what}). Pagaidām spēkā paliek iepriekšējie iestatījumi.",
                again="⏰ FLOKTRON, atgādinājums: izmaiņas par to, kas apstiprina darbības ({what}), joprojām gaida jūsu atbildi.",
                auto="Bez jūsu atbildes jauni vadītāji vai cita data_dir stājas spēkā paši pēc {h} stundām.",
                never="Bez jūsu «jā» nekas nemainās.", stop="Ja tas nebijāt jūs — spiediet «Nē»: izmaiņas apstāsies. Pēc tam atjaunojiet iepriekšējo config.yaml.",
                where="«Atļaut» un «Nē» ir arī jūsu FLOKTRON lapā.", came="⚠️ FLOKTRON: jaunie apstiprināšanas iestatījumi ir spēkā ({what}) — iepriekšējie vadītāji neatbildēja.",
                push="⚠️ Izmaiņas par to, kas apstiprina darbības, gaida jūsu atbildi",
                fail="⛔ Neizdevās pajautāt vadītājam ({err}) — nekas nav izdarīts.",
                locked="⛔ Ieslēgta bloķēšana (scripts/lockdown.py) — nekas netiek apstiprināts, nekas nav izdarīts. Noņemt šajā datorā: python3 scripts/lockdown.py off",
                nodev="⚠️ Pašlaik neviena vadītāja ierīce nevar parakstīt atbildi (slēgta pēc dienām bez ieejas vai noņemta). Pievienojiet ierīci no jauna: "
                      "«➕ Pievienot šo ierīci» lapā, pēc tam uzņēmuma datorā `python3 scripts/passkey.py allow`. Telegram pogu šim jautājumam nav.")}
WHAT = {"ru": {"gate-settings": "изменить, кто подтверждает действия, или выключить подтверждение", "quarantine-accept": "принять ответ внешнего сервиса в вашу базу", "iban-ok": "подтвердить банковский счёт поставщика",
               "trust": "внести поставщика в белый список", "expected": "выпустить задержанный документ к оплате",
               "grant": "дать внешней программе права на раздел", "export": "выдать пакет внешней программе",
               "core-keep": "оставить изменённые файлы программы как есть", "core-guard-off": "выключить сторож ядра", "rights-keep": "принять файл прав, изменённый мимо FLOKTRON", "addon-on": "включить своё дополнение"},
        "lv": {"gate-settings": "mainīt, kas apstiprina darbības, vai izslēgt apstiprināšanu", "quarantine-accept": "pieņemt ārēja servisa atbildi jūsu bāzē", "iban-ok": "apstiprināt piegādātāja bankas kontu",
               "trust": "iekļaut piegādātāju baltajā sarakstā", "expected": "atlaist aizturēto dokumentu apmaksai",
               "grant": "dot ārējai programmai tiesības uz sadaļu", "export": "izsniegt paketi ārējai programmai",
               "core-keep": "atstāt mainītos programmas failus, kā ir", "core-guard-off": "izslēgt kodola sargu", "rights-keep": "pieņemt tiesību failu, kas mainīts garām FLOKTRON", "addon-on": "ieslēgt savu papildinājumu"}}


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
        memo, C._REQ.memo = getattr(C._REQ, "memo", None), None      # the memo of a page request knows a config by its id():
        try:                                                         # not for the short-lived ones made by _with()
            who = C.people(cfg)
        finally:
            C._REQ.memo = memo
        live = {pid: [x for x in creds.get(pid) or [] if closed_too or not x.get("exp")] for pid, u in who.items() if u.get("manager")}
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


class _InForce(dict):
    """A config with the settings of the gate already looked at. A file cannot make one: yaml gives a plain dict."""


def _page(cfg):
    """→ (people of the page as written in config.yaml, the settings of the phone check)."""
    ch = (cfg or {}).get("channels")
    ch = ch if isinstance(ch, dict) else {}
    ppl, pk = ch.get("people"), (ch.get("web") or {}).get("passkey")
    return ({str(k): v if isinstance(v, dict) else {} for k, v in ppl.items()} if isinstance(ppl, dict) else {}), pk if isinstance(pk, dict) else {}


def _file():
    """The config file this program runs with: --config of the command, else config/config.yaml."""
    path = CONFIG
    for i, a in enumerate(sys.argv[1:], 1):
        if a == "--config" and i + 1 < len(sys.argv):
            path = sys.argv[i + 1]
        elif a.startswith("--config="):
            path = a[9:]
    return os.path.realpath(os.path.expanduser(path))


def _whole(st):
    """Is this a full record of the settings in force? One of an older release may lack a newer setting."""
    now = st.get("now") if isinstance(st, dict) else None
    return isinstance(now, dict) and all(isinstance(now[k], t) for k, t in KINDS_OF.items() if k in now) and {"mode", "managers"} <= set(now)


def _memory():
    """→ {config file: {"now", "held"}}, or None when it is there and cannot be read — that is not the same as empty.
    The copy next to it (.bak) stands in for a broken or a lost one."""
    there = False
    for path in (MEMORY, MEMORY + ".bak"):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and all(_whole(v) for v in d.values()):
                return d
            there = True
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            there = True
    return None if there else {}


def _recall(new):
    """→ the record of this config file; when it is not seen yet or turns to the data folder of another one — the record of
    that folder (the same folder is the same company). {} — a new installation, None — the memory cannot be read."""
    allm = _memory()
    if allm is None:
        return None
    me, first = _file(), os.path.realpath(CONFIG)
    st, folder = allm.get(me), lambda e: (e["now"].get("data") or [""])[0]
    if st is None or folder(st) != new["data"][0]:                    # not seen yet, or it turns to another folder now
        owner = next((allm[k] for k in sorted(allm, key=lambda k: (k != first, k)) if k != me and folder(allm[k]) == new["data"][0]), None)
        if owner:                                                     # that company is asked, not the managers this file came with
            st = dict({"now": owner["now"]}, **({"held": st["held"]} if st and st.get("held") else {}))
    st = st or {}
    if st:
        st = dict(st, now={k: st["now"].get(k, v) for k, v in new.items()})
    return st


def _remember(st):
    """→ True; False — it could not be written (a home folder a service may only read)."""
    allm = _memory()
    if allm is None:
        return False
    allm = {k: v for k, v in allm.items() if os.path.exists(k) or os.path.isdir((v["now"].get("data") or [""])[0])}   # trial runs, long gone, fall away
    allm[_file()] = st
    try:
        _save(MEMORY, allm)
        _save(MEMORY + ".bak", allm)
    except OSError:
        return False
    return True


def _is_the_file(new):
    """Are these the settings config.yaml has at this moment? A process that started before a change must not write
    down its old ones: it neither brings a removed manager back nor starts the wait again."""
    try:
        import yaml
        with open(_file(), encoding="utf-8") as f:
            return _settings(yaml.safe_load(f) or {}) == new
    except FileNotFoundError:
        return True
    except Exception:  # noqa: BLE001 — half written, not readable: nothing is written down
        return False


KINDS_OF = {"mode": str, "managers": list, "fallback": str, "url": str, "data": list, "page": list, "tg": bool}


def _folder(cfg):
    """[the data folder, the file of the answers] — the full paths they really are, however config.yaml writes them."""
    import task_notice
    c = dict(cfg or {})
    c.setdefault("_path", _file())
    return [os.path.realpath(task_notice.data_dir(c)), os.path.realpath(task_notice.actions_path(c))]


def _settings(cfg):
    """What decides who is asked and how — the part of config.yaml the gate keeps an eye on."""
    try:
        import channels as C
        url = str(C.ccfg(cfg)["web"].get("public_url") or "")
    except Exception:  # noqa: BLE001
        url = ""
    ids = ((cfg or {}).get("telegram") or {}).get("manager_chat_ids") or []
    ppl, pk = _page(cfg)
    return {"mode": mode(cfg), "managers": sorted({str(x) for x in ids}), "fallback": fallback(cfg), "url": url,
            "data": _folder(cfg),
            "page": sorted(k for k, v in ppl.items() if v.get("manager") is True), "tg": pk.get("manager_telegram") is True}


def _with(cfg, s):
    """The same config with the settings `s` of the gate in it."""
    out = _InForce(cfg or {})
    out["actions"] = dict(out.get("actions") or {}, confirm=s["mode"], fallback=s["fallback"])
    out["telegram"] = dict(out.get("telegram") or {}, manager_chat_ids=list(s["managers"]))
    if s["data"] != _settings(cfg)["data"]:
        out["telegram"].update(data_dir=s["data"][0], actions_file=s["data"][1])
    ch = dict(out.get("channels") or {})
    was = _settings(cfg)
    if s["url"] != was["url"]:
        ch["web"] = dict(ch.get("web") or {}, public_url=s["url"])
    if s["page"] != was["page"]:
        ppl = _page(cfg)[0]
        ch["people"] = {k: dict(ppl.get(k) or {}, manager=k in s["page"]) for k in list(ppl) + [x for x in s["page"] if x not in ppl]}
    if s["tg"] != was["tg"]:
        ch["web"] = dict(ch.get("web") or {}, passkey=dict(_page(cfg)[1], manager_telegram=s["tg"]))
    out["channels"] = ch
    return out


def _weaker(cfg, old, new):
    """Which of the new settings need the manager's «yes» → ['confirm', 'managers', 'page managers', …]."""
    out = []
    if old["mode"] == "auto" and new["mode"] == "off":
        out.append("confirm")
    if not new["managers"] or set(new["managers"]) - set(old["managers"]):       # one of two left: fewer people, not weaker
        out.append("managers")
    if old["data"] != new["data"]:                                               # devices, questions and answers are kept there
        out.append("data_dir")
    signers = _signers(_with(cfg, old), closed_too=True)                         # a manager's phone signs the answers
    if set(new["page"]) - set(old["page"]) or (signers and not set(signers) & set(new["page"])):
        out.append("page managers")
    if signers:
        if new["tg"] and not old["tg"]:
            out.append("manager_telegram")
        if old["fallback"] == "wait" and new["fallback"] != "wait":
            out.append("fallback")
        if old["url"].startswith("https://") and not new["url"].startswith("https://"):
            out.append("public_url")
    return out


KEYS = (("mode", "confirm"), ("managers", "managers"), ("page", "page managers"), ("fallback", "fallback"), ("url", "public_url"),
        ("tg", "manager_telegram"), ("data", "data_dir"))


def _mix(old, new, weak):
    return {k: old[k] if w in weak else new[k] for k, w in KEYS}


LOST, UNSAVED = "memory", "memory not saved"      # in the list of what waits: the file MEMORY itself is the trouble


def words(cfg, weak):
    """The line for a person about what in_force() returned."""
    t = T[_lang(cfg)]
    if LOST in weak or UNSAVED in weak:
        return t["lost" if LOST in weak else "unsaved"].format(p=MEMORY)
    return t["held"].format(what=", ".join(weak))


def may_answer(cfg, pid):
    """Is this person a manager of the page whose signature counts now? One only written into config.yaml waits."""
    now = _page(in_force(cfg, look=True)[0])[0].get(str(pid)) or {}
    return now.get("manager") is True


def _alone(fn, *a):
    """The page, the bot and a command read and write the memory in turn, not over each other."""
    from runlock import RunLock
    lock = RunLock(MEMORY + ".lock")
    try:
        lock.acquire(wait=10, note=False)
    except OSError:                                                   # a home folder that may only be read: _remember says so
        pass
    try:
        return fn(*a)
    finally:
        lock.release()


def in_force(cfg, data=None, now=None, look=False, who=""):
    """→ (config with the settings of the gate that are in force, [what in config.yaml waits for a «yes»]).
    Nothing is remembered before the gate has somebody to ask: a new installation is set up freely.
    look=True — only looks: for the page and the bot, which run for weeks with the config they started with.
    who — «page» or «bot»: the regular look of watch(). Only these looks measure the wait and end it."""
    if isinstance(cfg, _InForce):
        return cfg, []
    now, say = now or time.time(), []
    if look:
        return _in_force(cfg, data, now, True, who, say)
    out = _alone(_in_force, cfg, data, now, False, who, say)
    for send in say:                                                  # messages go when the memory is free again
        send()
    return out


def _in_force(cfg, data, now, look, who, say):
    new = _settings(cfg)
    seen = _recall(new)
    if seen is None:                               # who was in force is not known: nobody new counts, nothing is confirmed
        return _with(cfg, dict(new, mode="auto", managers=[], page=[], tg=False)), [LOST]
    old = seen.get("now")
    if not look and (old != new or seen.get("held")):
        look = not _is_the_file(new)
    if not old:
        if new["mode"] == "auto" and new["managers"] and not look and not _remember({"now": new}):
            return cfg, [UNSAVED]
        return cfg, []
    if old == new:
        if seen.get("held") and not look:
            _remember({"now": new})
        return cfg, []
    weak = _weaker(cfg, old, new)
    if look:
        return (_with(cfg, _mix(old, new, weak)), weak) if weak else (cfg, [])
    if not weak:
        _remember({"now": new})
        return cfg, []
    held = seen.get("held") or {}
    was = _with(cfg, old)
    if held.get("want") != new or not held.get("id") or not 0 < float(held.get("at") or 0) <= now or float(held.get("heard") or 0) > now:
        since = datetime.datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M")       # the id names the change and the minute: the page and
        held = {"want": new, "at": now, "id": fingerprint(since, [new])[:8], "since": since, "what": weak, "seen": now}   # the bot that look together ask one question
        if not _remember({"now": old, "held": held}):
            return _with(cfg, _mix(old, new, weak)), weak + [UNSAVED]
        journal(_paths(was, data)[1], kind="gate-settings", id=held["id"], result="changed in config.yaml without a «yes» — held: " + ", ".join(weak))
    if held.get("no"):
        return _with(cfg, _mix(old, new, weak)), weak
    ans = _held_answer(was, held)
    if ans == "y" and _remember({"now": new}):                        # exactly these settings were allowed
        journal(_paths(cfg, data)[1], kind="gate-settings", id=held["id"], result="allowed — in force")
        return cfg, []
    if ans == "n":
        _refuse(old, held)
        journal(_paths(was, data)[1], kind="gate-settings", id=held["id"], result="refused — stopped")
        return _with(cfg, _mix(old, new, weak)), weak
    held, fresh = _same_bot(was, held, now)
    if fresh:
        if not _remember({"now": old, "held": held}):
            return _with(cfg, _mix(old, new, weak)), weak + [UNSAVED]
        journal(_paths(was, data)[1], kind="gate-settings", id=held["id"], result="another Telegram bot — asked again, the wait starts anew")
    auto = [w for w in AUTO if w in weak] if new["managers"] else []
    if who:
        held, live = _alive(held, channel(was), who, now, _locked(was, data))
        if not _remember({"now": old, "held": held}):
            return _with(cfg, _mix(old, new, weak)), weak + [UNSAVED]
    if auto and who and live and now >= _due(held):
        rest = [w for w in weak if w not in auto]
        old = dict(old, **{k: new[k] for k, w in KEYS if w in auto})
        if not _remember({"now": old}):                                # what is left («confirm: off») is a new question, to the managers in force now
            return _with(cfg, _mix(seen["now"], new, weak)), weak + [UNSAVED]
        journal(_paths(_with(cfg, _mix(old, new, rest)), data)[1], kind="gate-settings",
                result=f"{', '.join(auto)}: in force, no answer for {HOLD_H if held.get('heard') else UNTOLD_H} hours")
        say.append(lambda: _tell(was, T[_lang(cfg)]["came"].format(what=", ".join(auto))))
        return _with(cfg, _mix(old, new, rest)), rest
    _remind(cfg, old, held, weak, auto if who and live else [], bool(auto), data, now, say)
    return _with(cfg, _mix(old, new, weak)), weak


AUTO = ("managers", "page managers", "data_dir")      # these come into force without an answer; everything else never does


def _bot_id(cfg):
    """The number of the Telegram bot in use (the part of its token before the colon, not a secret), '' — not known here."""
    try:
        from bot.telegram_bot import token_from
        return str(token_from(cfg.get("telegram") or {}) or "").partition(":")[0]
    except (Exception, SystemExit):  # noqa: BLE001 — no token for this program
        return ""


def _same_bot(was, held, now):
    """1.1.36: a button pressed under the message of another bot never arrives. A bot that has not asked yet asks, and the
    wait starts anew → (held, was it a new bot). Each bot asks once: two programs with different tokens do not take turns."""
    b, asked = _bot_id(was), [str(x) for x in held.get("bots") or []]
    if not b or b in asked:
        return held, False
    if not asked:                                                      # first look, or a record of an older release
        return dict(held, bots=[b]), False
    held = {k: v for k, v in held.items() if k not in ("heard", "told", "try")}
    return dict(held, bots=asked + [b], at=now, seen=now), True


def _due(held):
    """When the change comes into force without an answer. Told — HOLD_H after that; nobody could be told — UNTOLD_H."""
    return float(held["heard"]) + HOLD_H * 3600 if held.get("heard") else float(held["at"]) + UNTOLD_H * 3600


def _alive(held, via, who, now, locked):
    """The wait is time in which a «No» could arrive → (held, may it end at this look). Needed: the bot when the answer is a
    Telegram button; the page when a phone signs it, and the bot too once it was seen. Time without them (computer off,
    network down) or in lockdown moves the wait on by as much."""
    held = dict(held, **{who: now})
    need = ["bot"] if via != "passkey" else ["page"] + (["bot"] if held.get("bot") else [])
    if any(not 0 <= now - float(held.get(w) or 0) <= GAP_S for w in need):
        return held, False
    gap = now - float(held.get("seen") or held["at"])
    if gap > GAP_S or locked and gap > 0:
        held["at"] = float(held["at"]) + gap
        if held.get("heard"):
            held["heard"] = float(held["heard"]) + gap
    held["seen"] = now
    return held, not locked


def _locked(cfg, data=None):
    try:
        import lockdown
        return bool(lockdown.active(_data(cfg, data)))
    except Exception:  # noqa: BLE001
        return False


def _held_fp(held):
    return fingerprint("gate-settings", [held["want"]])


def _held_answer(was, held):
    """The answer of a manager in force to the change that waits → 'y' | 'n' | None. «Allow» — the way every action is
    allowed (signed by the phone when there is one). «No» also from the Telegram chat of a manager, and it always wins."""
    e = {"id": held["id"], "via": channel(was), "no": True}
    try:
        ans = _presses(was, held["since"], e, _held_fp(held)).get(held["id"])
        if ans != "n" and e["via"] == "passkey" and _presses(was, held["since"], dict(e, via="telegram")).get(held["id"]) == "n":
            ans = "n"
        return ans
    except Exception:  # noqa: BLE001 — a fault here is not an answer
        return None


def _refuse(old, held):
    """«No»: this change never comes into force by itself. Another change, or --accept, asks anew."""
    return _remember({"now": old, "held": dict(held, no=True)})


def _heard(hid, now):
    """A message went: the wait starts now — unless the change was answered or replaced meanwhile."""
    st = (_memory() or {}).get(_file()) or {}
    if (st.get("held") or {}).get("id") == hid and not st["held"].get("heard"):
        _remember(dict(st, held=dict(st["held"], heard=now)))


def _remind(cfg, old, held, weak, live, auto, data, now, say):
    """The first message to the earlier managers, the next try when it did not go, and the reminders (at a regular look)."""
    heard, told = float(held.get("heard") or 0), int(held.get("told") or 0)
    due = sum(1 for h in REMIND_H if heard and now - heard >= h * 3600) if live else 0
    if not (due > told if heard else now - float(held.get("try") or 0) >= RETRY_S):
        return
    held = dict(held, told=due) if heard else dict(held, **{"try": now})
    if not _remember({"now": old, "held": held}):                      # written down first: two programs do not send it twice
        return
    t, was = T[_lang(cfg)], _with(cfg, old)
    left = max(1, round((_due(dict(held, heard=heard or now)) - now) / 3600))
    text = "\n\n".join((t["again" if heard else "told"].format(what=", ".join(weak)), t["auto"].format(h=left) if auto else t["never"], t["stop"]))
    face = channel(was) == "passkey"
    no = (t["no"], f"fk:act:{held['id']}:n")

    def send():
        err = _tell(was, text + (" " + t["where"] + _where(was) if face else ""), [no] if face else [(t["yes"], f"fk:act:{held['id']}:y"), no])
        if not err and not heard:
            _alone(_heard, held["id"], now)
        journal(_paths(was, data)[1], kind="gate-settings", id=held["id"],
                result=("the earlier managers were not told: " + str(err)[:100]) if err else "the earlier managers were told" + (" again" if heard else ""))
    say.append(send)


def _held(cfg):
    """→ (config with the settings in force, the change that waits for an answer) or (None, None)."""
    if isinstance(cfg, _InForce):
        return None, None
    seen = _recall(_settings(cfg)) or {}
    held = seen.get("held") or {}
    if not seen.get("now") or not held.get("id") or held.get("no"):
        return None, None
    return _with(cfg, seen["now"]), held


def held_id(cfg):
    """The id of the change that waits, or '' — for the page."""
    return (_held(cfg)[1] or {}).get("id") or ""


def asks_no(cfg, chat, aid):
    """Is this the chat of a manager in force, and `aid` the change that waits? For the bot: after a restart with the
    changed config.yaml it no longer knows the earlier manager, but their answer still counts."""
    was, held = _held(cfg)
    return bool(held and held["id"] == aid and str(chat) in {str(x) for x in was["telegram"]["manager_chat_ids"]})


def watch(now=None, who=""):
    """config.yaml as it is at this moment: a change starts to wait, is told, reminded of, stopped by «No» — without any
    command. A new installation is left alone until its first question or the first device of a manager.
    who — whose regular look it is («page», «bot»); '' — it only starts and tells."""
    path = _file()
    try:
        import yaml
        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    except Exception:  # noqa: BLE001 — not there or half written: the next look
        return
    if not isinstance(cfg, dict):
        return
    cfg["_path"] = path
    if (_recall(_settings(cfg)) or {}).get("now") or _signers(cfg, closed_too=True):
        in_force(cfg, now=now, who=who)


def start_watch(who, every=60, reached=lambda: True):
    """In the page and in the bot — whichever looks first writes it down. reached() — did the bot get through to Telegram
    lately? When not, a «No» could not arrive, and the look does not count."""
    import threading

    def loop():
        while True:
            try:
                watch(who=who if reached() else "")
            except Exception as e:  # noqa: BLE001 — never stops the page or the bot
                print(f"action_gate: {type(e).__name__}: {str(e)[:80]}", file=sys.stderr)
            time.sleep(every)
    threading.Thread(target=loop, daemon=True, name="action-gate").start()


def _describe(new):
    text = f"confirm: {new['mode']} · fallback: {new['fallback']} · managers: {', '.join(new['managers']) or '—'} · {new['url'] or '—'}"
    text += f" · page: {', '.join(new['page']) or '—'}" + (" · manager_telegram" if new["tg"] else "")
    return text + f" · data_dir: {new['data'][0]}"


def accept(cfg, data=None, out=print, ask=None, now=None):
    """The settings of the gate as config.yaml has them now — after the manager in force said «yes» to exactly them."""
    t = T[_lang(cfg)]
    weak, new = in_force(cfg, data, now)[1], _settings(cfg)
    if LOST in weak or UNSAVED in weak:
        out(words(cfg, weak))
        return False
    if not weak:
        out(t["same"])
        return True
    if not confirm(cfg, "gate-settings", _describe(new), [new], data=data, out=out, ask=ask, now=now):
        return False
    if not _alone(_remember, {"now": new}):
        out(words(cfg, [UNSAVED]))
        return False
    out(t["taken"])
    return True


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
                if (entry or {}).get("no") and a["ans"] == "n":            # a change that waits: «No» stops it at any moment
                    out[str(a.get("key"))] = "n"
                out.setdefault(str(a.get("key")), a["ans"])              # the FIRST answer stands
    except OSError:
        pass
    return out


def _tell(cfg, text, buttons=None):
    """To every manager in force, through everything they have: Telegram, a signal on the device, ntfy, e-mail (quiet
    hours do not hold it back). → '' when it went to their Telegram chat or their device, else the error. The ntfy server,
    the mail server and the address stand in the same config.yaml that was just changed: they prove nothing."""
    import page_guard
    went, err = False, "nobody to tell"
    cfg = _InForce(cfg)
    cfg.pop("_outbox", None)                                           # a trial setting: signals would go into a file
    tg = cfg.get("telegram") or {}
    for cid in tg.get("manager_chat_ids") or []:                       # one by one: a chat that is gone does not hide that another one got it
        one = _InForce(cfg)
        one["telegram"] = dict(tg, manager_chat_ids=[cid])
        e = page_guard.notify(one, text, buttons)
        went, err = went or not e, e or err
    for send in (_tell_device, _tell_ntfy, _tell_mail):
        try:
            went = bool(send(cfg, text) and send is _tell_device) or went
        except Exception as e:  # noqa: BLE001 — one way that fails does not stop the others
            err = f"{send.__name__[6:]}: {str(e)[:60]}"
    return "" if went else err


def _bosses(cfg):
    """The managers of the page in force. The memo of a page request knows a config by its id(): not for this one."""
    import channels as C
    memo, C._REQ.memo = getattr(C._REQ, "memo", None), None
    try:
        return [u for u in C.people(cfg).values() if u.get("manager")] if C.enabled(cfg) else []
    finally:
        C._REQ.memo = memo


def _tell_device(cfg, text):
    import team_chat
    codes = [c for u in _bosses(cfg) for c in team_chat._wpush(cfg, u["id"], "d", wait=True, body=T[_lang(cfg)]["push"], to="/m") or []]
    return any(200 <= c < 300 for c in codes)


def _tell_ntfy(cfg, text):
    import channels as C
    return any([u["push"] and not C.push(cfg, u, "", text=T[_lang(cfg)]["push"]) for u in _bosses(cfg)])


def _tell_mail(cfg, text):
    to, mail = [u["email"] for u in _bosses(cfg) if u.get("email")], cfg.get("mail") or {}
    if not to or not mail.get("user"):
        return False
    from email.message import EmailMessage
    from mail.send import Sender
    with Sender(mail, cfg) as s:
        for addr in to:
            msg = EmailMessage()
            msg["From"], msg["To"] = mail.get("from") or mail["user"], addr
            msg["Subject"] = "FLOKTRON · " + T[_lang(cfg)]["push"].lstrip("⚠️ ")
            msg.set_content(text)
            s.send(msg)
    return True


def _ask(cfg, text, buttons):
    import page_guard
    import short_tg
    if not buttons and _signers(cfg) and short_tg.on(cfg):   # 1.1.31: answered on the page, and the text is there too
        text = short_tg.words(cfg)["act"]
    return page_guard.notify(cfg, text, buttons)


def confirm(cfg, kind, text, args, data=None, out=print, ask=None, now=None):
    """May this action run now? → True / False. `text` is what the manager reads on the phone (plain words, no
    secrets: an account is shown shortened by the caller). `args` — the exact arguments of the action."""
    if kind not in KINDS:
        raise ValueError(f"unknown action kind: {kind}")
    t = T[_lang(cfg)]
    cfg, weak = in_force(cfg, data, now)
    if weak and kind != "gate-settings":
        out(words(cfg, weak))
    if LOST in weak or UNSAVED in weak:
        return False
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
            if kind == "gate-settings":                                    # the same change waits for its hour: «No» stops that too
                _alone(_stop_held, args)
            return False
        _save(state_p, st)
        out(t["wait"].format(id=e["id"]))
        return False
    aid = (_same_held(args) if kind == "gate-settings" else "") or secrets.token_hex(4)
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


def _same_held(args):
    """The change waits already: --accept asks the same question, so an answer to either message answers both."""
    held = ((_memory() or {}).get(_file()) or {}).get("held") or {}
    return held.get("id") if held.get("want") == args[0] and not held.get("no") else ""


def _stop_held(args):
    st = (_memory() or {}).get(_file()) or {}
    if (st.get("held") or {}).get("want") == args[0]:
        _refuse(st["now"], st["held"])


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
    was, held = _held(cfg)
    out = [x for x in out if not held or x[0] != held["id"]]
    if held and channel(was) == "passkey" and not _held_answer(was, held):     # a change of the gate's own settings, asked by itself
        t = T[_lang(cfg)]
        auto = held["want"]["managers"] and set(AUTO) & set(held.get("what") or [])
        by = datetime.datetime.fromtimestamp(_due(held))
        out.insert(0, (held["id"], _held_fp(held), (WHAT.get(_lang(cfg)) or {}).get("gate-settings") or KINDS["gate-settings"],
                       _describe(held["want"]) + "\n\n" + (t["auto"].format(h=max(1, round((_due(held) - now) / 3600))) + f" ({by:%d.%m %H:%M})" if auto else t["never"])))
    return out


def check(cfg=None, data=None):
    """Is the gate in place? → (ok, [lines]). Read only."""
    from mail import send as S
    cfg, weak = in_force(cfg or {}, data)
    state_p, log = _paths(cfg, data)
    jok, jmsg = S.verify_journal(log)
    m, ch = mode(cfg), channel(cfg)
    lines = [("✅" if m == "auto" and ch else "⚠️") + f" confirmation of actions: {m}"
             + ("" if m == "off" else (f" · asks through {ch}" if ch else " · nobody to ask — commands act at once")),
             ("✅" if jok else "❌") + f" journal data/actions_gate.jsonl: {jmsg}",
             f"ℹ️ waiting for an answer: {sum(1 for e in _load(state_p).values() if e.get('until', 0) > time.time())}",
             "ℹ️ actions that wait for a person: " + ", ".join(sorted(KINDS))]
    if weak:
        lines.append(words(cfg, weak))
    return bool(jok and not weak and (m == "off" or ch)), lines


if __name__ == "__main__":
    import argparse
    import utf8_console  # noqa: F401
    ap = argparse.ArgumentParser(description="FLOKTRON · confirmation of actions: is it in place? (reads only)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--accept", action="store_true", help="the settings of the gate in config.yaml are right — asks the manager")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    a = ap.parse_args()
    conf = {}
    if os.path.exists(a.config):
        import yaml
        with open(a.config, encoding="utf-8") as fh:
            conf = yaml.safe_load(fh) or {}
    if a.accept:
        sys.exit(0 if accept(conf) else 1)
    good, lines_ = check(conf)
    print("\n".join(lines_))
    sys.exit(0 if good else 1)
