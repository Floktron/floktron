# -*- coding: utf-8 -*-
"""FLOKTRON · site_check.py — is your own website up?

For each site in config.yaml → site_check.sites it opens the home page and the pages you list (for example the
language versions), and looks at three things:

    pages        each page answers 200 and holds your word (catches an empty page or a parking page)
    speed        the home page opens within 5 seconds
    certificate  the HTTPS certificate is valid for more than 14 days (under 5 days — red)

Before blaming the site it checks the internet of this computer itself (two well-known addresses): no internet here
→ «cannot check — no internet on this computer», not «the site is down», and no alarm.

The result goes to data/site_check.json — the dashboard shows one line per site in «🩺 Systems». When the home page
does not open on two checks in a row, the manager gets ONE line in Telegram, again at most every 6 hours, and one line
«opens again» when it is back. It only reads your pages: nothing is changed, nothing is sent to the FLOKTRON project.

It rides along with the 30-minute collect run (`scripts/run.py collect`), so a check comes about every 30 minutes
while the computer is awake. The computer asleep or off — no check: that is said on the dashboard, not hidden.

Usage:
    python3 scripts/site_check.py            # check now
    python3 scripts/site_check.py --dry      # print, write nothing, send nothing

Settings (docs/SITE_CHECK.md):
    site_check:
      enabled: false
      notify: telegram                 # telegram | none
      sites:
        - url: https://example.com
          word: Example                # optional: a word every page holds (your company name)
          pages: [/en/, /de/]          # optional: more pages of the same site
Standard library only. No AI.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

FILE = "site_check.json"
STATE = "site_check_state.json"
CONTROL = ("https://www.google.com/generate_204", "https://one.one.one.one/")
SLOW_MS = 5000
CERT_WARN, CERT_BAD = 14, 5
DOWN_AFTER = 2              # checks in a row with the home page down → the Telegram line
REPEAT_H = 6
STALE_MIN = 75              # older result → «the check did not run since …»
MAX_PAGES = 30
UA = "floktron-site-check/1.0"

T = {
    "en": dict(name="Site {h}", ok="opens · {ok} of {n} pages · home {s:.1f} s · certificate {d} more days",
               down="does not open — {why}", some="{b} of {n} pages do not open: {list}", slow="home page takes {s:.1f} s",
               cert_soon="certificate ends in {d} days", cert_gone="certificate has expired", no_net="cannot check — no internet on this computer",
               stale="the check did not run since {at} — was the computer asleep?", empty="empty or someone else's page (no «{w}»)",
               code="answer {c}", timeout="no answer in 15 s", dns="address not found (DNS)", refused="connection refused",
               cert_err="certificate error: {e}",
               fix_down="Open the site on a phone over mobile data (Wi-Fi off). Opens there — the problem is the network of this computer. Does not open — look at your hosting and the last publish of the site.",
               fix_cert="Your hosting renews the certificate (Cloudflare and most hosts do it by themselves): look at the SSL settings of the domain there.",
               fix_slow="Once is normal. If it stays slow for hours — look at your hosting.",
               fix_net="Check the Wi-Fi or the router of this computer.", fix_stale="python3 scripts/site_check.py",
               tg_down="🌐 Site {h} does not open (since {since}): {why}.\nDashboard → «🩺 Systems» → «Site {h}».",
               tg_up="✅ Site {h} opens again (was down since {since})."),
    "ru": dict(name="Сайт {h}", ok="открывается · {ok} из {n} страниц · главная {s:.1f} с · сертификат ещё {d} дн.",
               down="не открывается — {why}", some="не открываются {b} из {n}: {list}", slow="главная грузится {s:.1f} с",
               cert_soon="сертификат кончается через {d} дн.", cert_gone="сертификат просрочен", no_net="не проверить — нет интернета у этого компьютера",
               stale="проверка не шла с {at} — компьютер был в спящем режиме?", empty="страница пустая или чужая (нет «{w}»)",
               code="ответ {c}", timeout="не ответил за 15 с", dns="адрес не найден (DNS)", refused="соединение отклонено",
               cert_err="ошибка сертификата: {e}",
               fix_down="Откройте сайт на телефоне через мобильный интернет (Wi-Fi выключить). Открывается — дело в сети этого компьютера. Не открывается — смотрите хостинг и последнюю публикацию сайта.",
               fix_cert="Сертификат продлевает хостинг (Cloudflare и большинство хостингов делают это сами): смотрите настройки SSL домена там.",
               fix_slow="Один раз — бывает. Если держится часами — смотрите хостинг.",
               fix_net="Проверьте Wi-Fi или роутер этого компьютера.", fix_stale="python3 scripts/site_check.py",
               tg_down="🌐 Сайт {h} не открывается (с {since}): {why}.\nПульт → «🩺 Системы» → «Сайт {h}».",
               tg_up="✅ Сайт {h} снова открывается (не работал с {since})."),
    "lv": dict(name="Vietne {h}", ok="atveras · {ok} no {n} lapām · sākumlapa {s:.1f} s · sertifikāts vēl {d} dienas",
               down="neatveras — {why}", some="neatveras {b} no {n}: {list}", slow="sākumlapa ielādējas {s:.1f} s",
               cert_soon="sertifikāts beigsies pēc {d} dienām", cert_gone="sertifikātam beidzies termiņš", no_net="nevar pārbaudīt — šim datoram nav interneta",
               stale="pārbaude nav notikusi kopš {at} — vai dators gulēja?", empty="tukša vai sveša lapa (nav «{w}»)",
               code="atbilde {c}", timeout="nav atbildes 15 s laikā", dns="adrese nav atrasta (DNS)", refused="savienojums atteikts",
               cert_err="sertifikāta kļūda: {e}",
               fix_down="Atveriet vietni telefonā ar mobilo internetu (Wi-Fi izslēgts). Atveras — vaina ir šī datora tīklā. Neatveras — skatiet hostingu un pēdējo vietnes publicēšanu.",
               fix_cert="Sertifikātu atjauno hostings (Cloudflare un vairums hostingu to dara paši): skatiet tur domēna SSL iestatījumus.",
               fix_slow="Vienreiz gadās. Ja tas ilgst stundām — skatiet hostingu.",
               fix_net="Pārbaudiet šī datora Wi-Fi vai maršrutētāju.", fix_stale="python3 scripts/site_check.py",
               tg_down="🌐 Vietne {h} neatveras (kopš {since}): {why}.\nVadības panelis → «🩺 Sistēmas» → «Vietne {h}».",
               tg_up="✅ Vietne {h} atkal atveras (nestrādāja kopš {since})."),
}


def texts(cfg):
    lang = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return T.get(lang, T["en"])


def settings(cfg):
    """→ (enabled, notify, [{url, host, word, pages}]). Only https addresses of real hosts; at most MAX_PAGES pages."""
    sc = (cfg or {}).get("site_check") or {}
    out = []
    for s in sc.get("sites") or []:
        s = {"url": s} if isinstance(s, str) else (s if isinstance(s, dict) else {})
        u = urllib.parse.urlsplit(str(s.get("url") or "").strip())
        if u.scheme != "https" or not u.hostname or "." not in u.hostname or u.username or u.password:
            continue
        base = f"https://{u.netloc}"
        pages = [base + "/"]
        for p in s.get("pages") or []:
            p = str(p).strip()
            full = p if "://" in p else base + "/" + p.lstrip("/")
            pu = urllib.parse.urlsplit(full)
            if pu.scheme == "https" and pu.netloc == u.netloc and full not in pages:   # the same site only
                pages.append(full)
        out.append(dict(url=base, host=u.hostname, word=str(s.get("word") or "").strip(), pages=pages[:MAX_PAGES]))
    return bool(sc.get("enabled")) and bool(out), str(sc.get("notify") or "telegram"), out


# ---------------------------------------------------------------- network (replaced in tests)
def _why(e, t):
    s = str(getattr(e, "reason", e) or e)
    low = s.lower()
    if isinstance(e, ssl.SSLError) or "certificate" in low or "ssl" in low:
        return t["cert_err"].format(e=s[:70])
    if "timed out" in low or isinstance(e, (socket.timeout, TimeoutError)):
        return t["timeout"]
    if "nodename" in low or "name or service" in low or "getaddrinfo" in low or "name resolution" in low:
        return t["dns"]
    if "refused" in low:
        return t["refused"]
    return s[:90] or type(e).__name__


def fetch(url, t, timeout=15):
    """→ {code, ms, body} or {err}. urllib follows redirects by itself."""
    t0 = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 — https only (settings())
            return {"code": r.status, "ms": int((time.monotonic() - t0) * 1000), "body": r.read(400_000).decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        return {"code": e.code, "ms": int((time.monotonic() - t0) * 1000), "body": ""}
    except Exception as e:  # noqa: BLE001
        return {"err": _why(e, t)}


def cert_days(host, t):
    """→ (days until the certificate ends, '') or (None, why)."""
    try:
        ctx = ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2   # no TLS 1.0 / 1.1
        with socket.create_connection((host, 443), timeout=10) as s, ctx.wrap_socket(s, server_hostname=host) as ss:
            na = ss.getpeercert().get("notAfter")
        return int((ssl.cert_time_to_seconds(na) - time.time()) // 86400), ""
    except ssl.SSLCertVerificationError as e:
        return None, t["cert_err"].format(e=str(e.verify_message or e)[:70])
    except Exception as e:  # noqa: BLE001
        return None, _why(e, t)


def net_ok(t):
    return any((fetch(u, t, timeout=8).get("code") or 999) < 500 for u in CONTROL)


# ---------------------------------------------------------------- one site
def evaluate(site, res, days, cerr, t):
    """res: {url: fetch()} in the order of site['pages']. → {host, st, note, fix, down}"""
    pages = []
    for u in site["pages"]:
        r = res.get(u) or {"err": t["timeout"]}
        if r.get("err"):
            why = r["err"]
        elif r.get("code") != 200:
            why = t["code"].format(c=r.get("code"))
        elif site["word"] and site["word"].lower() not in (r.get("body") or "").lower():
            why = t["empty"].format(w=site["word"])
        else:
            why = ""
        pages.append(dict(url=u, why=why, ms=r.get("ms") or 0))
    root, bad, n = pages[0], [p for p in pages if p["why"]], len(pages)
    down = bool(root["why"]) and len(bad) * 2 >= n
    st, notes, fix = "ok", [], ""
    if down:
        st, fix = "bad", t["fix_down"]
        notes.append(t["down"].format(why=root["why"]))
    elif bad:
        st, fix = ("warn" if len(bad) * 2 < n else "bad"), t["fix_down"]
        lst = ", ".join(p["url"].split("//", 1)[1] + " (" + p["why"] + ")" for p in bad[:3]) + (" …" if len(bad) > 3 else "")
        notes.append(t["some"].format(b=len(bad), n=n, list=lst))
    if not root["why"] and root["ms"] > SLOW_MS:
        st = "bad" if st == "bad" else "warn"
        fix = fix or t["fix_slow"]
        notes.append(t["slow"].format(s=root["ms"] / 1000))
    if days is None:
        st, fix = "bad", fix or t["fix_cert"]
        notes.append(cerr)
    elif days < CERT_WARN:
        st = "bad" if days < CERT_BAD or st == "bad" else "warn"
        fix = fix or t["fix_cert"]
        notes.append(t["cert_gone"] if days < 0 else t["cert_soon"].format(d=days))
    note = "; ".join(notes) if notes else t["ok"].format(ok=n - len(bad), n=n, s=root["ms"] / 1000, d=days)
    return dict(host=site["host"], st=st, note=note, fix=fix, down=down)


def check_site(site, t):
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        res = dict(zip(site["pages"], ex.map(lambda u: fetch(u, t), site["pages"])))
    days, cerr = cert_days(site["host"], t)
    return evaluate(site, res, days, cerr, t)


# ---------------------------------------------------------------- Telegram
def _hm(s):
    return f"{s[8:10]}.{s[5:7]} {s[11:16]}" if s else "—"


def alerts(results, state, now, t):
    """Decides what to say. Changes state. → [text]"""
    out, at = [], now.strftime("%Y-%m-%d %H:%M")
    for r in results:
        s = state.setdefault(r["host"], dict(fails=0, since="", told="", up=False))
        if r["down"]:
            s["fails"] += 1
            s["since"] = s["since"] or at
            last = datetime.datetime.strptime(s["told"], "%Y-%m-%d %H:%M") if s["told"] else None
            if s["fails"] >= DOWN_AFTER and (last is None or now - last >= datetime.timedelta(hours=REPEAT_H)):
                why = r["note"].split("; ")[0]
                why = why.split(" — ", 1)[1] if " — " in why else why
                out.append(t["tg_down"].format(h=r["host"], since=_hm(s["since"]), why=why))
                s["told"], s["up"] = at, True
        else:
            if s.get("up"):
                out.append(t["tg_up"].format(h=r["host"], since=_hm(s["since"])))
            s.update(fails=0, since="", told="", up=False)
    return out


def notify(cfg, text):
    try:
        import page_guard as PG
        return PG.notify(cfg, text)
    except Exception as e:  # noqa: BLE001
        return str(e)[:120]


# ---------------------------------------------------------------- run
def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    import durable
    durable.replace(tmp, path)


def run(cfg, data, now=None, dry=False, checker=None, net=None, sender=None):
    """One pass. checker/net/sender are replaced in tests. → the result dict, or None when switched off."""
    on, how, sites = settings(cfg)
    if not on:
        return None
    t = texts(cfg)
    now = now or datetime.datetime.now()
    state = _load(os.path.join(data, STATE))
    if not (net or net_ok)(t):
        res = dict(at=now.strftime("%Y-%m-%d %H:%M"), net=False,
                   sites=[dict(host=s["host"], st="warn", note=t["no_net"], fix=t["fix_net"], down=False) for s in sites], sent=[])
    else:
        results = [(checker or check_site)(s, t) for s in sites]
        msgs = alerts(results, state, now, t)
        send = sender or (lambda x: notify(cfg, x))
        sent = [("dry" if dry else (send(m) or "ok")) for m in msgs] if how == "telegram" else []
        res = dict(at=now.strftime("%Y-%m-%d %H:%M"), net=True, sites=results, sent=sent, texts=msgs if dry else [])
    if not dry:
        os.makedirs(data, exist_ok=True)
        _save(os.path.join(data, STATE), state)
        _save(os.path.join(data, FILE), res)
    return res


def for_dashboard(cfg, data, now=None):
    """The «🩺 Systems» rows from data/site_check.json — nothing is checked here. → [{name, st, note, fix}]"""
    on, _, sites = settings(cfg)
    if not on:
        return []
    t = texts(cfg)
    now = now or datetime.datetime.now()
    r = _load(os.path.join(data, FILE))
    by = {x.get("host"): x for x in r.get("sites") or [] if isinstance(x, dict)}
    try:
        old = (now - datetime.datetime.strptime(str(r.get("at")), "%Y-%m-%d %H:%M")) > datetime.timedelta(minutes=STALE_MIN)
    except ValueError:
        old = True
    rows = []
    for s in sites:
        x = by.get(s["host"])
        name = t["name"].format(h=s["host"])
        if not x or old:
            rows.append(dict(name=name, st="warn", note=t["stale"].format(at=_hm(str(r.get("at") or ""))), fix=t["fix_stale"]))
        else:
            st = x.get("st") if x.get("st") in ("ok", "warn", "bad") else "warn"
            rows.append(dict(name=name, st=st, note=str(x.get("note") or ""), fix="" if st == "ok" else str(x.get("fix") or "")))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON · is your own website up?")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=os.path.join(ROOT, "data"))
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    import core_guard
    r = run(core_guard.load_cfg(a.config), a.data, dry=a.dry)
    if r is None:
        print("site_check: switched off (config.yaml → site_check.enabled)")
        return 0
    print(json.dumps(r, ensure_ascii=False, indent=1) if a.dry else
          " · ".join(f'{x["host"]} {x["st"]}' for x in r["sites"]))
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
