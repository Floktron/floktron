# -*- coding: utf-8 -*-
"""FLOKTRON · about_me.py — «👤 About me»: every person (the manager too) fills in a few lines about themselves, so the
others know whom they are talking to.

What a person writes on /m/me (only about themselves, only on their own page):
  • their name and surname — the name EVERYONE sees in the app (instead of the one written when the person was added;
    the manager still sees that one in «Team»),
  • how to address them («Sergej», «Mr Bērziņš»),
  • position / what they do («crew leader, tiling»),
  • a phone and an e-mail for work contact (optional — only what the person wants the others to see),
  • a few lines about themselves (up to 300 characters).

Who sees it: the people who may write to them in the team chat (the list «Write privately») and the manager in «👥 Team».
The role in the team stays with the manager. A name already used by another person is refused. Kept in <data>/profiles.json, next to the team chat base;
deleted together with the person (forget). No photos, no addresses, nothing else is asked."""
import json
import os
import re
import threading

import channels as C

FIELDS = {"name": 60, "call": 40, "title": 60, "phone": 30, "email": 80, "about": 300}
LOCK = threading.Lock()
PHONE_RX = re.compile(r"^\+?[\d\s\-()]{5,30}$")
MAIL_RX = re.compile(r"^[^@\s<>\"]{1,64}@[^@\s<>\"]{1,190}\.[A-Za-z]{2,24}$")

TX = {
    "ru": dict(title="👤 О себе", sub="Это видят люди, которые могут вам писать в «Связи», и управляющий в «Команде». Заполните только то, что хотите показать. Роль в команде меняет управляющий.",
               name="Имя и фамилия — так вас видят все", call="Как к вам обращаться", title_f="Должность или чем занимаетесь", phone="Телефон для работы", email="E-mail для работы",
               about="Пара строк о себе", save="Сохранить", saved="✓ Сохранено", back="← Сегодня", role="Роль в команде",
               err={"name": "Имя: от 2 знаков, и такое имя не должно быть у другого человека", "phone": "Телефон: только цифры, пробелы, + - ( )", "email": "E-mail выглядит неверно", "bad": "Не сохранилось — обновите страницу", "locked": "Вход заперт — обновите страницу и подтвердите Face ID"}),
    "en": dict(title="👤 About me", sub="The people who may write to you in the team chat and the manager in «Team» see this. Fill in only what you want to show. The role in the team is changed by the manager.",
               name="Name and surname — everyone sees you so", call="How to address you", title_f="Position or what you do", phone="Work phone", email="Work e-mail",
               about="A few lines about yourself", save="Save", saved="✓ Saved", back="← Today", role="Role in the team",
               err={"name": "Name: 2 characters or more, and not the name of another person", "phone": "Phone: digits, spaces, + - ( ) only", "email": "The e-mail does not look right", "bad": "Not saved — reload the page", "locked": "Sign-in locked — reload the page and confirm"}),
    "lv": dict(title="👤 Par mani", sub="To redz cilvēki, kas var jums rakstīt čatā, un vadītājs «Komandā». Aizpildiet tikai to, ko vēlaties rādīt. Lomu komandā maina vadītājs.",
               name="Vārds un uzvārds — tā jūs redz visi", call="Kā jūs uzrunāt", title_f="Amats vai ar ko nodarbojaties", phone="Darba tālrunis", email="Darba e-pasts",
               about="Pāris rindas par sevi", save="Saglabāt", saved="✓ Saglabāts", back="← Šodien", role="Loma komandā",
               err={"name": "Vārds: no 2 zīmēm, un tas nedrīkst būt cita cilvēka vārds", "phone": "Tālrunis: tikai cipari, atstarpes, + - ( )", "email": "E-pasts neizskatās pareizs", "bad": "Nesaglabājās — atjaunojiet lapu", "locked": "Ieeja slēgta — atjaunojiet lapu un apstipriniet"}),
}


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def path(cfg):
    return os.path.join(C.data_dir(cfg), "profiles.json")


def _read(cfg):
    try:
        with open(path(cfg), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(cfg, d):
    C._write_json(path(cfg), d)                          # durable replace, 600


def _clean(v, n):
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(v or "")).strip()[:n]


_NAMES = {}


def names(cfg):
    """{id: the name the person gave themselves} — read again only when the file changes (channels.ccfg asks often)."""
    p = path(cfg)
    try:
        st = os.stat(p)
        k = (st.st_ino, st.st_mtime_ns, st.st_size)
    except OSError:
        return {}
    hit = _NAMES.get(p)
    if hit and hit[0] == k:
        return hit[1]
    out = {str(i): _clean(v.get("name"), FIELDS["name"]) for i, v in _read(cfg).items() if isinstance(v, dict) and _clean(v.get("name"), FIELDS["name"])}
    _NAMES[p] = (k, out)
    return out


def get(cfg, pid):
    """{call, title, phone, email, about} — empty strings where nothing is written."""
    p = _read(cfg).get(str(pid)) or {}
    return {k: _clean(p.get(k), n) for k, n in FIELDS.items()}


def all_(cfg):
    return {k: get(cfg, k) for k in _read(cfg)}


def save(cfg, pid, d):
    """The person's own lines → (status, dict). Only the fields above; an empty field is removed."""
    if not isinstance(d, dict):
        return 400, {"ok": False, "error": "bad"}
    rec = {k: _clean(d.get(k), n) for k, n in FIELDS.items()}
    rec["about"] = _clean(str(d.get("about") or "").replace("\r\n", "\n"), FIELDS["about"])
    if rec["name"]:
        rec["name"] = re.sub(r"\s+", " ", rec["name"])
        others = set()
        for k, v in (C.ccfg(cfg)["people"] or {}).items():
            if str(k) != str(pid):
                others |= {str((v or {}).get("name") or "").strip().lower(), str((v or {}).get("name_book") or "").strip().lower()}
        if len(rec["name"]) < 2 or rec["name"].lower() in others:
            return 400, {"ok": False, "error": "name"}
    if rec["phone"] and not PHONE_RX.match(rec["phone"]):
        return 400, {"ok": False, "error": "phone"}
    if rec["email"] and not MAIL_RX.match(rec["email"]):
        return 400, {"ok": False, "error": "email"}
    with LOCK:
        all_p = _read(cfg)
        rec = {k: v for k, v in rec.items() if v}
        if rec:
            all_p[str(pid)] = rec
        else:
            all_p.pop(str(pid), None)
        _write(cfg, all_p)
    return 200, {"ok": True}


def forget(cfg, pid):
    with LOCK:
        all_p = _read(cfg)
        if all_p.pop(str(pid), None) is not None:
            _write(cfg, all_p)


def line(p):
    """One short line for lists: «title · phone»."""
    return " · ".join(x for x in ((p or {}).get("title"), (p or {}).get("phone")) if x)


CSS = (".pf label{display:block;margin:12px 0 4px;font-size:13px;color:#717171}.pf input,.pf textarea{width:100%;box-sizing:border-box;"
       "padding:10px;border:1px solid #ccc;border-radius:8px;font:inherit;font-size:16px}.pf textarea{min-height:90px}"
       ".pf button{margin-top:14px;background:#1A365D;color:#fff;border:0;border-radius:8px;padding:11px 18px;font:inherit;font-weight:600}"
       ".pf .ok{color:#4A9928;font-weight:600;margin-left:10px}.pf .bad{color:#b42318;margin-left:10px}")

JS = r"""(function(){var W=window.__pf||{},f=document.getElementById('pf'),st=document.getElementById('pfs');if(!f)return;
f.addEventListener('submit',function(e){e.preventDefault();var d={};['name','call','title','phone','email','about'].forEach(function(k){d[k]=f.elements[k].value});
 var b=f.querySelector('button');b.disabled=true;st.className='';st.textContent='…';
 fetch('/m/me',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':W.tok},body:JSON.stringify(d)}).then(function(r){return r.json().catch(function(){return{}}).then(function(j){
  if(r.status===403&&j.error==='locked'){alert(W.err.locked);location.reload();return}
  b.disabled=false;if(r.ok&&j.ok){st.className='ok';st.textContent=W.saved;if(d.name!==W.name)setTimeout(function(){location.reload()},700)}else{st.className='bad';st.textContent=W.err[j.error]||W.err.bad}})},function(){b.disabled=false;st.className='bad';st.textContent=W.err.bad})})})();"""


def page(cfg, u, role=""):
    """→ (inner html, head html) of /m/me."""
    from html import escape
    t, p = tx(cfg), get(cfg, u["id"])
    p["name"] = p["name"] or str(u.get("name") or "")
    conf = json.dumps({"tok": u["key"], "saved": t["saved"], "err": t["err"], "name": p["name"]}, ensure_ascii=False).replace("<", "\\u003c")

    def inp(k, lab, typ="text", extra=""):
        return (f'<label for="pf_{k}">{escape(lab)}</label><input id="pf_{k}" name="{k}" type="{typ}" maxlength="{FIELDS[k]}" '
                f'value="{escape(p[k], True)}" autocomplete="off"{extra}>')
    inner = (f'<div class="top"><a href="/m">{escape(t["back"])}</a></div><h2>{escape(t["title"])}</h2>'
             f'<p class="muted">{escape(t["sub"])}</p>'
             f'<div class="card"><b>{escape(p["name"] or u.get("name") or u["id"])}</b>' + (f' <span class="muted">· {escape(t["role"])}: {escape(role)}</span>' if role else "") + '</div>'
             f'<form id="pf" class="pf card">' + inp("name", t["name"]) + inp("call", t["call"]) + inp("title", t["title_f"]) + inp("phone", t["phone"], "tel")
             + inp("email", t["email"], "email")
             + f'<label for="pf_about">{escape(t["about"])}</label><textarea id="pf_about" name="about" maxlength="300">{escape(p["about"])}</textarea>'
             f'<button type="submit">{escape(t["save"])}</button><span id="pfs"></span></form>'
             f'<script>window.__pf={conf};</script><script>{JS}</script>')
    return inner, f"<style>{CSS}</style>"


def handle(h, cfg, u, method, pk, shell, tunnel):
    """/m/me — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    import hmac
    import team_chat as TC
    if tunnel and not pk.enabled(u["id"]):                     # from outside — only with sign-in protection
        if method == "GET":
            return h._send(200, TC.lock_page(cfg, shell))
        return TC.locked(h, method)
    if method == "GET":
        try:
            role = TC.role_label(cfg, TC.people(cfg).get(u["id"]) or dict(u, role=u.get("role") or "worker"))
        except Exception:  # noqa: BLE001 — the page opens without the role line
            role = ""
        inner, head = page(cfg, u, role)
        return h._send(200, shell(cfg, tx(cfg)["title"], inner, head))
    hv = h.headers.get("X-Floktron-Key") or ""
    if method != "POST" or not hv or not hmac.compare_digest(hv.encode("utf-8", "replace"), str(u["key"]).encode("utf-8")) or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    try:
        d = json.loads(h._body(4000) or "{}")
    except ValueError:
        return h._send(400, "bad request", "text/plain")
    code, res = save(cfg, u["id"], d)
    return h._send(code, json.dumps(res, ensure_ascii=False), "application/json")
