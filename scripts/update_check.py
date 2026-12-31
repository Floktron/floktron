# -*- coding: utf-8 -*-
"""FLOKTRON · update_check.py — is there a newer FLOKTRON? Tell the manager what was fixed.

Once a day (it rides along with the morning run) FLOKTRON asks GitHub for the list of its own releases:
one anonymous HTTPS request to api.github.com — no account, no ID, no data about you or your company.
If a release is newer than the version on this computer, the manager gets ONE short message per new version:
by e-mail (mail.manager_address) and, if the Telegram bot is on, in the bot (data/update_notice.json).
Only release news: what was fixed and added. No advertising, no support links. To update, tell your AI
assistant "update FLOKTRON" (prompts/58_update.md — backup first, your settings and data stay).

0.63: a release that closes a security hole carries one line in its notes:
    Security: important — <what, who is affected, what to do>; affects 0.38.0–0.62.0
(levels: critical / important). Whether THIS copy is affected is worked out here, on this computer — nothing more
is sent. Affected → a reminder by mail and in the bot every 3 days (important) or every day (critical) until the
update, and a banner on the manager's dashboard (scripts/dashboard.py). /later in the bot pauses the reminders for
7 days (data/update_snooze.json). Nothing is ever updated by itself: the person updates.

Switch it off: updates.check: false in config/config.yaml. See docs/UPDATES.md.

Usage:
    python3 scripts/update_check.py             # once a day; mail + bot notice when a new version exists
    python3 scripts/update_check.py --force     # check now, even if checked today
    python3 scripts/update_check.py --dry       # print only, send nothing, change nothing
    python3 scripts/update_check.py --releases tests/fixtures/updates/releases.json   # offline (tests)
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from email.message import EmailMessage
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

REPO = "floktron/floktron"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
UA = "FLOKTRON-update-check"          # the only header sent besides Accept; nothing about the user

T = {
    "en": dict(subject="FLOKTRON {new} is out — you have {cur}", head="A newer FLOKTRON is out",
               intro="This computer runs FLOKTRON {cur}. Newer: {new}. What changed:",
               how='To update, tell your AI assistant: "update FLOKTRON". It makes a backup first; your settings and data stay.',
               off="Only release news, at most one message per version. Switch off: updates.check: false in config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: security update — your {cur} is affected", sec_intro="Security update ({lvl}) in {fix}. Your version {cur} is affected: {text}",
               lvl_important="important", lvl_critical="critical", later="Not now? In the bot: /later — the reminders pause for 7 days. They stop by themselves after the update."),
    "lv": dict(subject="Iznākusi FLOKTRON {new} — jums ir {cur}", head="Iznākusi jaunāka FLOKTRON versija",
               intro="Šajā datorā darbojas FLOKTRON {cur}. Jaunākā: {new}. Kas mainījies:",
               how='Lai atjauninātu, pasakiet savam MI asistentam: "atjaunini FLOKTRON". Vispirms tiek izveidota rezerves kopija; iestatījumi un dati paliek.',
               off="Tikai ziņas par versijām, ne vairāk kā viena ziņa katrai versijai. Izslēgt: updates.check: false failā config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: drošības atjauninājums — jūsu {cur} ir skarta", sec_intro="Drošības atjauninājums ({lvl}) versijā {fix}. Jūsu versija {cur} ir skarta: {text}",
               lvl_important="svarīgs", lvl_critical="kritisks", later="Ne tagad? Botā: /later — atgādinājumi apstājas uz 7 dienām. Pēc atjaunināšanas tie beidzas paši."),
    "ru": dict(subject="Вышла FLOKTRON {new} — у вас {cur}", head="Вышла новая версия FLOKTRON",
               intro="На этом компьютере FLOKTRON {cur}. Новая: {new}. Что изменилось:",
               how="Чтобы обновить, скажите своему ИИ-ассистенту: «обнови FLOKTRON». Сначала он сделает резервную копию; настройки и данные останутся.",
               off="Только новости версий, не больше одного сообщения на версию. Выключить: updates.check: false в config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: обновление безопасности — ваша {cur} затронута", sec_intro="Обновление безопасности ({lvl}) в версии {fix}. Ваша версия {cur} затронута: {text}",
               lvl_important="важное", lvl_critical="критическое", later="Не сейчас? В боте: /later — напоминания замолчат на 7 дней. После обновления они прекратятся сами."),
    "de": dict(subject="FLOKTRON {new} ist da — Sie haben {cur}", head="Eine neuere FLOKTRON-Version ist da",
               intro="Auf diesem Computer läuft FLOKTRON {cur}. Neu: {new}. Was sich geändert hat:",
               how="Zum Aktualisieren sagen Sie Ihrem KI-Assistenten: „FLOKTRON aktualisieren“. Zuerst wird gesichert; Einstellungen und Daten bleiben.",
               off="Nur Versionsnachrichten, höchstens eine pro Version. Abschalten: updates.check: false in config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: Sicherheitsupdate — Ihre {cur} ist betroffen", sec_intro="Sicherheitsupdate ({lvl}) in {fix}. Ihre Version {cur} ist betroffen: {text}",
               lvl_important="wichtig", lvl_critical="kritisch", later="Nicht jetzt? Im Bot: /later — die Erinnerungen pausieren 7 Tage. Nach dem Update enden sie von selbst."),
    "lt": dict(subject="Išleista FLOKTRON {new} — jūs turite {cur}", head="Išleista naujesnė FLOKTRON versija",
               intro="Šiame kompiuteryje veikia FLOKTRON {cur}. Naujesnė: {new}. Kas pasikeitė:",
               how="Norėdami atnaujinti, pasakykite savo DI asistentui: „atnaujink FLOKTRON“. Pirmiausia daroma atsarginė kopija; nustatymai ir duomenys lieka.",
               off="Tik žinios apie versijas, ne daugiau kaip viena žinutė vienai versijai. Išjungti: updates.check: false faile config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: saugumo atnaujinimas — jūsų {cur} paveikta", sec_intro="Saugumo atnaujinimas ({lvl}) versijoje {fix}. Jūsų versija {cur} paveikta: {text}",
               lvl_important="svarbus", lvl_critical="kritinis", later="Ne dabar? Bote: /later — priminimai sustoja 7 dienoms. Po atnaujinimo jie baigiasi patys."),
    "et": dict(subject="FLOKTRON {new} on väljas — teil on {cur}", head="Uuem FLOKTRON on väljas",
               intro="Selles arvutis töötab FLOKTRON {cur}. Uuem: {new}. Mis muutus:",
               how="Uuendamiseks öelge oma tehisintellekti assistendile: „uuenda FLOKTRON“. Kõigepealt tehakse varukoopia; seaded ja andmed jäävad.",
               off="Ainult versiooniuudised, kõige rohkem üks sõnum versiooni kohta. Väljalülitamine: updates.check: false failis config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: turvauuendus — teie {cur} on mõjutatud", sec_intro="Turvauuendus ({lvl}) versioonis {fix}. Teie versioon {cur} on mõjutatud: {text}",
               lvl_important="oluline", lvl_critical="kriitiline", later="Mitte praegu? Botis: /later — meeldetuletused peatuvad 7 päevaks. Pärast uuendamist lõpevad need ise."),
    "es": dict(subject="Ya está FLOKTRON {new} — usted tiene {cur}", head="Hay una versión más nueva de FLOKTRON",
               intro="Este ordenador usa FLOKTRON {cur}. Nueva: {new}. Qué ha cambiado:",
               how="Para actualizar, diga a su asistente de IA: «actualiza FLOKTRON». Primero hace una copia de seguridad; su configuración y sus datos se mantienen.",
               off="Solo noticias de versiones, como máximo un mensaje por versión. Desactivar: updates.check: false en config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: actualización de seguridad — su {cur} está afectada", sec_intro="Actualización de seguridad ({lvl}) en {fix}. Su versión {cur} está afectada: {text}",
               lvl_important="importante", lvl_critical="crítica", later="¿Ahora no? En el bot: /later — los avisos se pausan 7 días. Tras actualizar terminan solos."),
    "it": dict(subject="È uscito FLOKTRON {new} — Lei ha {cur}", head="È uscita una versione più recente di FLOKTRON",
               intro="Su questo computer gira FLOKTRON {cur}. Nuova: {new}. Cosa è cambiato:",
               how="Per aggiornare, dica al Suo assistente IA: «aggiorna FLOKTRON». Prima viene fatto un backup; impostazioni e dati restano.",
               off="Solo notizie sulle versioni, al massimo un messaggio per versione. Disattivare: updates.check: false in config.yaml.",
               sec_subject="🔐 FLOKTRON {new}: aggiornamento di sicurezza — la Sua {cur} è interessata", sec_intro="Aggiornamento di sicurezza ({lvl}) in {fix}. La Sua versione {cur} è interessata: {text}",
               lvl_important="importante", lvl_critical="critico", later="Non ora? Nel bot: /later — i promemoria si fermano per 7 giorni. Dopo l’aggiornamento finiscono da soli."),
    "fr": dict(subject="FLOKTRON {new} est disponible — vous avez {cur}", head="Une version plus récente de FLOKTRON est disponible",
               intro="Cet ordinateur utilise FLOKTRON {cur}. Nouvelle : {new}. Ce qui a changé :",
               how="Pour mettre à jour, dites à votre assistant IA : « mets à jour FLOKTRON ». Une sauvegarde est faite d'abord ; vos réglages et vos données restent.",
               off="Uniquement les nouvelles versions, au plus un message par version. Désactiver : updates.check: false dans config.yaml.",
               sec_subject="🔐 FLOKTRON {new} : mise à jour de sécurité — votre {cur} est concernée", sec_intro="Mise à jour de sécurité ({lvl}) dans {fix}. Votre version {cur} est concernée : {text}",
               lvl_important="importante", lvl_critical="critique", later="Pas maintenant ? Dans le bot : /later — les rappels s’arrêtent 7 jours. Après la mise à jour ils cessent d’eux-mêmes."),
}

# points about donations or partners are not release news — they never go into the message
NOT_NEWS = re.compile(r"support the project|donat|sponsor|funding|stripe|paypal|crypto|wallet|partner link|affiliate", re.I)
MAX_RELEASES = 5        # in one message: the newest five; the rest — one link
MAX_POINTS = 3          # per release: the title + up to three points
MAX_LEN = 220           # characters per point

# 0.63: «Security: important — what, who, what to do; affects 0.38.0–0.62.0» — a plain line of the release notes
SEC_RX = re.compile(r"^[ \t]*(?:[-*][ \t]+)?\**[ \t]*Security[ \t]*:?[ \t]*\**[ \t]*(critical|important)\b[ \t]*[—–:-]?[ \t]*(.*)$",
                    re.I | re.M)
AFF_RX = re.compile(r"[;,.]?\s*affects\s+v?(\d+\.\d+\.\d+)\s*(?:[–—-]|to|\.\.)\s*v?(\d+\.\d+\.\d+)\s*\.?\s*$", re.I)
# 0.99.11: the stable channel — about once in two weeks one release that has run in a real company for a week or more
# carries this plain line in its notes. updates.channel: stable (default) → news only of such releases; latest → every release.
STABLE_RX = re.compile(r"^[ \t]*(?:[-*][ \t]+)?\**[ \t]*Channel[ \t]*:[ \t]*\**[ \t]*stable\b", re.I | re.M)
LEVELS = {"important": 1, "critical": 2}
REMIND_DAYS = {"important": 3, "critical": 1}   # how often the bot and the mail remind while this copy is affected
SNOOZE_DAYS = 7                                 # /later in the bot


def vtuple(v):
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", str(v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def local_version(root=ROOT):
    """The version of this copy — the first '## X.Y.Z' of CHANGELOG.md (same rule as scripts/move.py)."""
    p = os.path.join(root, "CHANGELOG.md")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            m = re.match(r"## (\d+\.\d+\.\d+)", line)
            if m:
                return m.group(1)
    return None


def fetch_releases(timeout=20):
    req = urllib.request.Request(API, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 - fixed https:// address
        return json.loads(r.read().decode("utf-8"))


def fetch_commit(ref, timeout=20):
    """GitHub's own record of a release commit: its SHA and whether GitHub verified its signature."""
    url = f"https://api.github.com/repos/{REPO}/commits/{urllib.parse.quote(str(ref), safe='')}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 - fixed https:// address
        return json.loads(r.read().decode("utf-8"))


def fetch_core_list(ver, timeout=15):
    """0.75: core.sha256 of release `ver` as GitHub serves it — for scripts/core_guard.py, once a day. One anonymous
    request for a public file; nothing about this computer is sent."""
    url = f"https://raw.githubusercontent.com/{REPO}/v{urllib.parse.quote(str(ver), safe='.')}/core.sha256"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 - fixed https:// address
        return r.read(2_000_000)


CODE_TOPS = ("scripts/", "agents/", "prompts/", "templates/", "tests/", ".github/")


def foreign_files(porcelain):
    """0.64.1: paths from `git status --porcelain --untracked-files=all` that make this copy NOT the release:
    any changed tracked file, and any NEW file in a code folder or any new .py / .pth anywhere. Before, new files
    were not looked at — and a stray scripts/yaml.py would be imported instead of the real package.
    Ignored files (data/, config/config.yaml) never appear here; a company's own new file in config/ is fine."""
    out = []
    for line in str(porcelain or "").splitlines():
        if len(line) < 4:
            continue
        code, path = line[:2], line[3:].strip().strip('"')
        if code != "??":
            out.append(path)
        elif path.startswith(CODE_TOPS) or path.lower().endswith((".py", ".pth")) or "/" not in path.rstrip("/"):
            out.append(path)
    return out


def verify(root=ROOT, commit=None, head=None):
    """0.53, after `git pull`: is this folder exactly the release commit, and is that commit signed and verified on
    GitHub? → (ok, line). It checks that the copy here is the published release — not who had the account."""
    ver = local_version(root)
    if not ver:
        return False, "no version in CHANGELOG.md"
    if head is None:
        if not os.path.isdir(os.path.join(root, ".git")):
            return False, "not a git copy — for a checked update use `git clone` / `git pull` (docs/UPDATES.md)"
        import subprocess
        r = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30)
        head = r.stdout.strip()
        d = subprocess.run(["git", "-C", root, "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True, timeout=60)
        bad = foreign_files(d.stdout)
        if bad:
            return False, ("files of FLOKTRON differ from the release here (git status: " + ", ".join(bad[:3])
                           + (" …" if len(bad) > 3 else "") + ") — show them to the person first")
    try:
        c = commit if commit is not None else fetch_commit("v" + ver)
    except Exception as e:  # noqa: BLE001
        return False, f"GitHub did not answer ({str(e)[:60]}) — try again later"
    sha = str(c.get("sha") or "")
    v = (c.get("commit") or {}).get("verification") or {}
    if not sha or sha != head:
        return False, f"this folder ({head[:7]}) is NOT the release v{ver} ({sha[:7] or '?'}) — stop, do not run it"
    if v.get("verified") is not True:
        return False, f"release v{ver} {sha[:7]}: GitHub did not verify its signature ({v.get('reason') or '?'}) — stop and ask"
    return True, f"OK: this folder is release v{ver} ({sha[:7]}), signature verified by GitHub"


def clean(s):
    """Release text is plain information: drop markdown links/markup, keep it short."""
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", str(s or ""))
    s = re.sub(r"https?://\S+", "", s)            # no links in the message besides the releases page
    s = re.sub(r"\*{1,3}|`", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= MAX_LEN else s[:MAX_LEN - 1].rstrip() + "…"


def security(rel):
    """The «Security:» line of a release → {level, text, lo, hi} or None. lo/hi — the affected versions, if given."""
    m = SEC_RX.search(str(rel.get("body") or ""))
    if not m:
        return None
    text, lo, hi = m.group(2), None, None
    a = AFF_RX.search(text)
    if a:
        lo, hi, text = a.group(1), a.group(2), text[:a.start()]
    return dict(level=m.group(1).lower(), text=clean(text.strip(" ;,—–-")), lo=lo, hi=hi)


def affected(sec, current, fixed_in):
    """Is this copy affected? Inside «affects lo–hi» if given; without a range — every version older than the fix."""
    cur = vtuple(current)
    if not sec or not cur:
        return False
    if sec.get("lo") and sec.get("hi") and vtuple(sec["lo"]) and vtuple(sec["hi"]):
        return vtuple(sec["lo"]) <= cur <= vtuple(sec["hi"]) and (not vtuple(fixed_in) or cur < vtuple(fixed_in))
    return bool(vtuple(fixed_in)) and cur < vtuple(fixed_in)


def sec_status(news, current):
    """Of the newer releases: the most serious security fix that concerns THIS copy → {level, version, text, lo, hi}."""
    best = None
    for n in news:
        sec = n.get("security")
        if sec and affected(sec, current, n["version"]):
            if not best or LEVELS[sec["level"]] > LEVELS[best["level"]]:
                best = dict(sec, version=n["version"])
    return best


def summarize(rel):
    """{version, title, points[]} from a GitHub release (its body is the CHANGELOG section)."""
    v = (rel.get("tag_name") or "").lstrip("v")
    title = clean(re.sub(r"^FLOKTRON\s*", "", rel.get("name") or v))
    points, cur = [], None
    for ln in (rel.get("body") or "").splitlines():
        m = re.match(r"\s*[-*]\s+(.*)", ln)
        if m:
            cur = [m.group(1)]
            points.append(cur)
        elif cur is not None and ln.startswith("  ") and ln.strip():
            cur.append(ln.strip())          # a point that goes on in the next line
        else:
            cur = None
    points = [clean(" ".join(p)) for p in points]
    points = [p for p in points if p and not NOT_NEWS.search(p)]
    return dict(version=v, title=title, points=points[:MAX_POINTS], security=security(rel),
                stable=bool(STABLE_RX.search(str(rel.get("body") or ""))))


def channel_of(up):
    """updates.channel: «stable» (default) or «latest»."""
    return "latest" if str((up or {}).get("channel") or "stable").strip().lower() == "latest" else "stable"


def for_channel(news, releases, channel, sec):
    """0.99.11: what this copy is told about. latest — every newer release. stable — only the stable ones; a security fix
    that concerns this copy always comes at once, with everything newer. No release marked stable at all yet (a new
    channel) → like latest, so nobody is left without news."""
    if channel == "latest" or sec:
        return news
    if not any(STABLE_RX.search(str(r.get("body") or "")) for r in releases or [] if not r.get("draft") and not r.get("prerelease")):
        return news
    return [n for n in news if n.get("stable")]


def target(news, channel):
    """The version an update goes to on this channel: the newest stable one (stable), the newest one (latest)."""
    if not news:
        return None
    if channel == "stable":
        st = [n for n in news if n.get("stable")]
        return (st or news)[0]["version"]
    return news[0]["version"]


def newer_releases(releases, current):
    cur = vtuple(current)
    out = []
    for r in releases or []:
        if r.get("draft") or r.get("prerelease"):
            continue
        t = vtuple(r.get("tag_name"))
        if t and cur and t > cur:
            out.append((t, summarize(r)))
    return [s for _, s in sorted(out, key=lambda x: x[0], reverse=True)]


def build(news, current, lang, sec=None):
    L = T.get(lang) or T["en"]
    new = news[0]["version"]
    shown = [n for n in news if not NOT_NEWS.search(n["title"])][:MAX_RELEASES]
    sec_line = (L["sec_intro"].format(lvl=L["lvl_" + sec["level"]], fix=sec["version"], cur=current, text=sec["text"])
                if sec else "")
    lines = ([sec_line, ""] if sec else []) + [L["intro"].format(cur=current, new=new), ""]
    for n in shown:
        lines.append(f"• {n['title']}")
        lines += [f"   – {p}" for p in n["points"]]
    if len(news) > MAX_RELEASES and len(shown) == MAX_RELEASES:
        lines.append(f"• … +{len(news) - len(shown)}: {RELEASES_PAGE}")
    lines += ["", L["how"], RELEASES_PAGE, ""] + ([L["later"]] if sec else []) + [L["off"]]
    text = "\n".join(lines)
    li = "".join(f"<li><b>{html.escape(n['title'])}</b>"
                 + ("<ul>" + "".join(f"<li>{html.escape(p)}</li>" for p in n["points"]) + "</ul>" if n["points"] else "")
                 + "</li>" for n in shown)
    more = (f'<li>… +{len(news) - len(shown)} — <a href="{RELEASES_PAGE}">{RELEASES_PAGE}</a></li>'
            if len(news) > MAX_RELEASES and len(shown) == MAX_RELEASES else "")
    sec_html = (f'<p style="background:{"#c53030" if sec["level"] == "critical" else "#b7791f"};color:#fff;padding:8px 10px;'
                f'border-radius:6px"><b>{html.escape(sec_line)}</b></p>' if sec else "")
    body = f"""<div style="font-family:Arial;max-width:640px;color:#1A365D">
<div style="background:#1A365D;color:#fff;padding:12px 16px;border-radius:8px 8px 0 0"><b>{html.escape(L['head'])}</b><br>
<small>{html.escape(current)} → {html.escape(new)}</small></div>
<div style="background:#f3f3f3;padding:12px 16px">{sec_html}<p>{html.escape(L['intro'].format(cur=current, new=new))}</p><ul>{li}{more}</ul>
<p>{html.escape(L['how'])}<br><a href="{RELEASES_PAGE}">{RELEASES_PAGE}</a></p>
<p style="color:#717171;font-size:12px">{html.escape((L['later'] + ' ') if sec else '')}{html.escape(L['off'])}</p></div></div>"""
    subject = (L["sec_subject"] if sec else L["subject"]).format(cur=current, new=new)
    return subject, text, body


def sec_due(state, sec, data, today):
    """A security reminder is due every REMIND_DAYS[level] days, unless /later paused it for this version."""
    sn = load_json(os.path.join(data, "update_snooze.json"), {}) or {}
    if sn.get("version") == sec["version"] and str(sn.get("until") or "") >= today.isoformat():
        return False
    last = state.get("sec_reminded")
    try:
        return not last or (today - datetime.date.fromisoformat(last)).days >= REMIND_DAYS[sec["level"]]
    except ValueError:
        return True


def snooze(data=None, days=SNOOZE_DAYS, today=None):
    """/later in the bot: pause the security reminders for this version for 7 days. → the version or None."""
    data = data or os.path.join(ROOT, "data")
    st = load_json(os.path.join(data, "update_state.json"), {}) or {}
    sec = st.get("security")
    if not sec:
        return None
    until = (today or datetime.date.today()) + datetime.timedelta(days=days)
    save_json(os.path.join(data, "update_snooze.json"), dict(version=sec["version"], until=until.isoformat()))
    return sec["version"], until.isoformat()


def load_json(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    durable.replace(tmp, p)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Is there a newer FLOKTRON? Tell the manager once per version.")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=os.path.join(ROOT, "data"))
    ap.add_argument("--releases", help="read releases from this JSON file instead of GitHub (offline, tests)")
    ap.add_argument("--current", help="pretend this version runs here (tests)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--verify", action="store_true", help="0.53: after git pull — is this folder the signed release commit?")
    a = ap.parse_args(argv)
    if a.verify:
        ok, line = verify()
        print(line)
        return 0 if ok else 1

    cfg = {}
    if os.path.exists(a.config):
        import yaml
        with open(a.config, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
    up = cfg.get("updates") or {}
    if up.get("check", True) is False:
        print("updates.check is false — no check.")
        return 0
    from task_notice import ui_lang                         # 1.0.2: a language chosen for this letter stays; the company's — as on the pages
    lang = (up.get("language") or ui_lang((cfg.get("company") or {}).get("language"))).lower()
    state_p = os.path.join(a.data, "update_state.json")
    state = load_json(state_p, {})
    today = datetime.date.today().isoformat()
    if state.get("checked") == today and not a.force and not a.releases:
        print("already checked today.")
        return 0

    current = a.current or local_version()
    if not current:
        print("no CHANGELOG.md here — version unknown, no check.")
        return 0
    try:
        releases = load_json(a.releases, []) if a.releases else fetch_releases()
    except Exception as e:      # offline, GitHub down, rate limit — never fails the morning run
        print(f"update check: GitHub not reachable ({type(e).__name__}) — next try tomorrow.")
        return 0
    news = newer_releases(releases, current)
    sec = sec_status(news, current)
    channel = channel_of(up)
    news = for_channel(news, releases, channel, sec)
    if news:
        print(f"channel: {channel} · update to: {target(news, channel)}")
    if not a.dry:
        state.update(checked=today, current=current, latest=(news[0]["version"] if news else current),
                     channel=channel, target=(target(news, channel) if news else current),
                     security=({k: sec[k] for k in ("level", "version", "text", "lo", "hi")} if sec else None))
    if not news:
        print(f"FLOKTRON {current} is the newest version.")
        if not a.dry:
            save_json(state_p, state)
        return 0
    new = news[0]["version"]
    subject, text, body = build(news, current, lang, sec)
    print(subject)
    print(text)
    if a.dry:
        return 0
    send_new = state.get("notified") != new
    send_sec = bool(sec) and sec_due(state, sec, a.data, datetime.date.today())
    if not send_new and not send_sec:
        print(f"the manager already knows about {new}." + (" (security reminder not due yet)" if sec else ""))
        save_json(state_p, state)
        return 0

    # Telegram: the bot sends this file to manager_chat_ids once (scripts/bot/telegram_bot.py)
    delivered = False
    tg = cfg.get("telegram") or {}
    if tg.get("enabled") and up.get("telegram", True) is not False:
        save_json(os.path.join(a.data, "update_notice.json"),
                  dict(version=new, current=current, text=f"🆕 {subject}\n\n{text}", created=today, sent=False))
        print("bot notice saved: data/update_notice.json")
        delivered = True
    # e-mail to the manager
    mail = cfg.get("mail") or {}
    to = mail.get("manager_address")
    if to and up.get("mail", True) is not False:
        try:
            from mail.send import MailError, Sender, SendUnclear
            msg = EmailMessage()
            msg["From"], msg["To"], msg["Subject"] = mail.get("from") or mail.get("user"), to, subject
            msg.set_content(text)
            msg.add_alternative(body, subtype="html")
            try:
                with Sender(mail, cfg) as s:
                    s.send(msg)
                print("sent →", to)
            except SendUnclear as e:             # maybe delivered: not again tomorrow
                print(f"update mail: {e}")
            delivered = True
        except Exception as e:      # mail not set up yet — the bot notice and the log still tell
            print(f"update mail not sent: {e}")
    if delivered:               # nothing reached the manager → try again tomorrow
        state["notified"] = new
        if sec:
            state["sec_reminded"] = today
    save_json(state_p, state)
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
