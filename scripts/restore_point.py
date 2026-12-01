# -*- coding: utf-8 -*-
"""FLOKTRON · restore_point.py — a saved point of your settings, and «as it was».

A setting is changed — by the manager, or by the company's AI assistant — and something stops working. A restore
point is a copy of the settings as they were at one moment; «as it was» writes that copy back.

What a point holds (level 1 and 2 of docs/CORE_GUARD.md, never the core):
    config/                     config.yaml and the other files there
    my_addons/                  your own scripts
    data/desk_header.json       the header of the desk, your own buttons and groups
    data/desk_layout.json       the order of the blocks on the desk
    data/voice_say_as.json      your own names for the voice

What it does NOT hold: the base, the journals, letters, documents (that is the backup — scripts/move.py backup,
docs/RANSOMWARE.md), passwords (they are not in these files) and the files of the program (the release has them).

When a point is made:
    daily        once a day with the morning run
    desk         before the desk writes the header or the layout (at most one in 10 minutes)
    manual       python3 scripts/restore_point.py make    — an AI assistant runs this BEFORE it changes a setting
    before-restore   always, before «as it was» writes anything — so a return can be returned too
A point with the same content as the newest one is not written twice.

Points live in data/restore_points/ as ZIP files, on this computer only. Kept: everything of the last 14 days and,
whatever the age, the newest 20.

«As it was» writes the files of the point back. It deletes nothing: a file that did not exist at the time of the
point stays where it is, and is named. A letter that was sent stays sent; a run that happened stays in the journals.

Usage:
    python3 scripts/restore_point.py              # the list
    python3 scripts/restore_point.py make
    python3 scripts/restore_point.py show <id>    # what differs from now
    python3 scripts/restore_point.py restore <id>

On the desk: «⚙ → ↩ As it was». No AI, no network. Standard library only.
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import durable  # noqa: E402  (a power cut never leaves half a file)

DIR = "restore_points"
SETTINGS = ("desk_header.json", "desk_layout.json", "voice_say_as.json")     # small settings files in data/
TOPS = ("config", "my_addons")
SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
MAX_FILE = 2_000_000           # a bigger file is not a setting; it is named as skipped
MAX_TOTAL = 60_000_000
MAX_FILES = 2000
KEEP_DAYS = 14
KEEP_LAST = 20
DESK_GAP_MIN = 10
WHYS = ("daily", "desk", "manual", "update", "before-restore")
ID_RX = re.compile(r"^\d{8}-\d{6}-(daily|desk|manual|update|before-restore)$")
ARC_RX = re.compile(r"^(config|my_addons)/[^\0\\:*?\"<>|]{1,300}$|^data/[a-z_]{1,40}\.json$")

TX = {
    "en": dict(btn="↩ As it was", title="As it was — saved points of your settings",
               hint="A point is a copy of your settings (config, your own scripts, the header and layout of the desk) at one moment. «Return» writes that copy back and first saves the settings of now, so a return can be returned too. The base, letters and documents are not touched; a letter that was sent stays sent.",
               none="No point yet. The first one is made with the morning run — or press «Save a point now».",
               make="Save a point now", made="Saved.", same="Nothing changed since the newest point — not saved twice.",
               c_when="When", c_why="Why", c_diff="Differs from now", c_ver="Version", back="Return", show="Show",
               same_now="same as now", files="{n} file(s)", ask="Return the settings to the point of {at}? The settings of now are saved first.",
               done="Returned: {n} file(s). The settings of before are saved as a point too. Changes of config.yaml work from the next run; reload the page for the desk.",
               kept="Not in the point, left where they are: {n}", skipped="Too big, not in the point: {n}", close="Close",
               why=dict(daily="every day", desk="before a change on the desk", manual="by hand", update="before an update", **{"before-restore": "before a return"}),
               ch="changed", gone="not here now", new="not in the point",
               core="Files of the program", core_show="Show the files", core_keep="These changes are mine — ask the manager",
               core_how="Back to the release: docs/CORE_GUARD.md", core_none="The daily check has not run yet.",
               err=dict(bad="Not done — the request was not understood.", net="No answer — is the desk running?", nopoint="This point is not there any more.")),
    "ru": dict(btn="↩ Вернуть как было", title="Вернуть как было — сохранённые точки ваших настроек",
               hint="Точка — это копия ваших настроек (config, свои скрипты, шапка и раскладка пульта) на один момент. «Вернуть» записывает эту копию обратно и сначала сохраняет нынешние настройки, так что возврат тоже можно вернуть. База, письма и документы не затрагиваются; отправленное письмо остаётся отправленным.",
               none="Точек пока нет. Первая появится с утренним прогоном — или нажмите «Сохранить точку сейчас».",
               make="Сохранить точку сейчас", made="Сохранено.", same="С последней точки ничего не изменилось — второй раз не сохранено.",
               c_when="Когда", c_why="Почему", c_diff="Отличается от нынешнего", c_ver="Версия", back="Вернуть", show="Показать",
               same_now="как сейчас", files="файлов: {n}", ask="Вернуть настройки к точке {at}? Нынешние настройки сначала сохраняются.",
               done="Возвращено файлов: {n}. Прежние настройки тоже сохранены точкой. Изменения config.yaml действуют со следующего прогона; для пульта обновите страницу.",
               kept="Нет в точке, оставлены на месте: {n}", skipped="Слишком большие, в точку не вошли: {n}", close="Закрыть",
               why=dict(daily="каждый день", desk="перед изменением на пульте", manual="вручную", update="перед обновлением", **{"before-restore": "перед возвратом"}),
               ch="изменён", gone="сейчас нет", new="нет в точке",
               core="Файлы программы", core_show="Показать файлы", core_keep="Это мои правки — спросить управляющего",
               core_how="Вернуть как в релизе: docs/CORE_GUARD.md", core_none="Ежедневная проверка ещё не запускалась.",
               err=dict(bad="Не сделано — запрос не понят.", net="Нет ответа — пульт запущен?", nopoint="Этой точки уже нет.")),
    "lv": dict(btn="↩ Atgriezt kā bija", title="Atgriezt kā bija — jūsu iestatījumu saglabātie punkti",
               hint="Punkts ir jūsu iestatījumu (config, pašu skripti, pults galvene un izkārtojums) kopija vienā brīdī. «Atgriezt» ieraksta šo kopiju atpakaļ un vispirms saglabā pašreizējos iestatījumus, tāpēc arī atgriešanu var atgriezt. Bāze, vēstules un dokumenti netiek skarti; nosūtīta vēstule paliek nosūtīta.",
               none="Punktu vēl nav. Pirmais tiks izveidots ar rīta palaišanu — vai nospiediet «Saglabāt punktu tagad».",
               make="Saglabāt punktu tagad", made="Saglabāts.", same="Kopš jaunākā punkta nekas nav mainījies — otrreiz nav saglabāts.",
               c_when="Kad", c_why="Kāpēc", c_diff="Atšķiras no pašreizējā", c_ver="Versija", back="Atgriezt", show="Parādīt",
               same_now="kā tagad", files="faili: {n}", ask="Atgriezt iestatījumus uz punktu {at}? Pašreizējie iestatījumi vispirms tiek saglabāti.",
               done="Atgriezti faili: {n}. Iepriekšējie iestatījumi arī ir saglabāti kā punkts. config.yaml izmaiņas darbojas no nākamās palaišanas; pultij pārlādējiet lapu.",
               kept="Nav punktā, atstāti savā vietā: {n}", skipped="Pārāk lieli, punktā nav iekļauti: {n}", close="Aizvērt",
               why=dict(daily="katru dienu", desk="pirms izmaiņas pultī", manual="ar roku", update="pirms atjaunināšanas", **{"before-restore": "pirms atgriešanas"}),
               ch="mainīts", gone="tagad nav", new="nav punktā",
               core="Programmas faili", core_show="Parādīt failus", core_keep="Tās ir manas izmaiņas — pajautāt vadītājam",
               core_how="Atgriezt kā laidienā: docs/CORE_GUARD.md", core_none="Ikdienas pārbaude vēl nav palaista.",
               err=dict(bad="Nav izdarīts — pieprasījums nav saprasts.", net="Nav atbildes — vai pults darbojas?", nopoint="Šī punkta vairs nav.")),
}


def _data(cfg=None, data=None):
    import action_gate
    return action_gate._data(cfg or {}, data)


def _dir(data):
    return os.path.join(data, DIR)


# ---------------------------------------------------------------- what is in a point
def _walk(root, top):
    base = os.path.join(root, top)
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not os.path.islink(os.path.join(d, x)))
        for n in sorted(files):
            p = os.path.join(d, n)
            if n in SKIP_NAMES or n.endswith(".pyc") or os.path.islink(p):
                continue
            yield os.path.relpath(p, root).replace(os.sep, "/"), p


def collect(root=ROOT, data=None):
    """→ ({arc: path on disk}, [arc of files too big to be a setting])"""
    data = _data(None, data)
    out, skipped, total = {}, [], 0
    for top in TOPS:
        for arc, p in _walk(root, top):
            try:
                size = os.path.getsize(p)
            except OSError:
                continue
            if not ARC_RX.match(arc) or size > MAX_FILE or total + size > MAX_TOTAL or len(out) >= MAX_FILES:
                skipped.append(arc)
                continue
            out[arc] = p
            total += size
    for n in SETTINGS:
        p = os.path.join(data, n)
        if os.path.isfile(p) and not os.path.islink(p) and os.path.getsize(p) <= MAX_FILE:
            out["data/" + n] = p
    return out, skipped


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def snapshot(root=ROOT, data=None):
    """→ ({arc: bytes}, {arc: sha}, skipped)"""
    files, skipped = collect(root, data)
    blobs = {}
    for arc, p in files.items():
        try:
            with open(p, "rb") as f:
                blobs[arc] = f.read(MAX_FILE + 1)[:MAX_FILE]
        except OSError:
            continue
    return blobs, {a: _sha(b) for a, b in blobs.items()}, skipped


# ---------------------------------------------------------------- the points
def _read_info(path):
    try:
        with zipfile.ZipFile(path) as z:
            info = json.loads(z.read("point.json").decode("utf-8"))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return None
    if not isinstance(info, dict) or not ID_RX.match(str(info.get("id", ""))) or not isinstance(info.get("files"), dict):
        return None
    return info


def points(data=None):
    """Newest first: [{id, at, why, version, files{arc: sha}, skipped[]}]"""
    d = _dir(_data(None, data))
    out = []
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in names:
        if n.endswith(".zip") and ID_RX.match(n[:-4]):
            info = _read_info(os.path.join(d, n))
            if info and info["id"] == n[:-4]:
                out.append(info)
    return sorted(out, key=lambda i: i["id"][:15], reverse=True)


def prune(data=None, now=None):
    now = now or datetime.datetime.now()
    limit = (now - datetime.timedelta(days=KEEP_DAYS)).strftime("%Y%m%d-%H%M%S")
    gone = []
    for i, p in enumerate(points(data)):
        if i >= KEEP_LAST and p["id"][:15] < limit:
            try:
                os.remove(os.path.join(_dir(_data(None, data)), p["id"] + ".zip"))
                gone.append(p["id"])
            except OSError:
                pass
    return gone


def make(why="manual", root=ROOT, data=None, now=None, force=False):
    """Write a point. → its info, or None when nothing changed since the newest point (and not forced)."""
    import update_check
    if why not in WHYS:
        raise ValueError("why")
    data = _data(None, data)
    now = now or datetime.datetime.now()
    blobs, shas, skipped = snapshot(root, data)
    have = points(data)
    if have and not force:
        if have[0]["files"] == shas:
            return None
        if why == "desk":
            try:
                last = datetime.datetime.strptime(have[0]["id"][:15], "%Y%m%d-%H%M%S")
                if (now - last).total_seconds() < DESK_GAP_MIN * 60:
                    return None
            except ValueError:
                pass
    pid = f"{now:%Y%m%d-%H%M%S}-{why}"
    while any(p["id"][:15] == pid[:15] for p in have):               # two in one second: the next second
        now += datetime.timedelta(seconds=1)
        pid = f"{now:%Y%m%d-%H%M%S}-{why}"
    info = dict(id=pid, at=now.strftime("%Y-%m-%d %H:%M"), why=why, version=update_check.local_version(root) or "?",
                files=shas, skipped=skipped[:200])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("point.json", json.dumps(info, ensure_ascii=False, indent=1))
        for arc in sorted(blobs):
            z.writestr(arc, blobs[arc])
    os.makedirs(_dir(data), exist_ok=True)
    path = os.path.join(_dir(data), pid + ".zip")
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(buf.getvalue())
    durable.replace(tmp, path)
    prune(data, now)
    return info


def find(pid, data=None):
    if not ID_RX.match(str(pid)):
        return None
    return next((p for p in points(data) if p["id"] == pid), None)


def diff(info, root=ROOT, data=None):
    """What differs between the point and now → dict(changed[], gone[] (in the point, not here now), new[] (here now, not in the point))"""
    _, now, _ = snapshot(root, data)
    was = info["files"]
    return dict(changed=sorted(a for a in was if a in now and now[a] != was[a]),
                gone=sorted(a for a in was if a not in now), new=sorted(a for a in now if a not in was))


def _target(arc, root, data):
    """Where a file of a point goes — only config/, my_addons/ and the named settings files of data/."""
    if not ARC_RX.match(arc) or ".." in arc.split("/") or arc.startswith("/"):
        return None
    if arc.startswith("data/"):
        n = arc[5:]
        return os.path.join(data, n) if n in SETTINGS else None
    p = os.path.normpath(os.path.join(root, *arc.split("/")))
    base = os.path.join(os.path.normpath(root), arc.split("/")[0]) + os.sep
    return p if p.startswith(base) else None


def restore(pid, root=ROOT, data=None, now=None):
    """Write the files of the point back. First a point of now. Deletes nothing. → dict(ok, written[], kept[], before) or dict(ok=False, error)"""
    data = _data(None, data)
    info = find(pid, data)
    if not info:
        return dict(ok=False, error="nopoint")
    d = diff(info, root, data)
    before = make("before-restore", root, data, now, force=True)
    written = []
    try:
        with zipfile.ZipFile(os.path.join(_dir(data), pid + ".zip")) as z:
            for arc in d["changed"] + d["gone"]:
                dst = _target(arc, root, data)
                if not dst:
                    continue
                b = z.read(arc)
                if len(b) > MAX_FILE or _sha(b) != info["files"].get(arc):
                    continue                                      # not the file the point says it holds — not written
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(b)
                durable.replace(tmp, dst)
                written.append(arc)
    except (OSError, KeyError, zipfile.BadZipFile):
        return dict(ok=False, error="nopoint", written=written, before=before["id"])
    return dict(ok=True, written=written, kept=d["new"], before=before["id"])


# ---------------------------------------------------------------- the desk
def _core(data, cfg=None):
    """The row of the core guard from the last daily check (data/health.json) — the desk checks nothing itself."""
    try:
        import health
        h = health.load(data)
        r = next((x for x in h.get("rows", []) if isinstance(x, dict) and x.get("key") == "core"), None)
    except Exception:  # noqa: BLE001
        r = None
    if not r:
        return None
    return dict(st=str(r.get("st", "")), text=str(r.get("note", ""))[:400], files=[str(f)[:200] for f in (r.get("files") or [])][:20],
                at=str(h.get("at", "")))


def http(method, body=None, root=ROOT, data=None, cfg=None):
    """The window «As it was» of the desk. → (status, dict)"""
    data = _data(cfg, data)
    if method == "GET":
        rows = []
        for p in points(data)[:60]:
            d = diff(p, root, data)
            rows.append(dict(id=p["id"], at=p["at"], why=p["why"], version=p.get("version", ""), n=len(p["files"]),
                             changed=d["changed"][:50], gone=d["gone"][:50], new=d["new"][:50], skipped=len(p.get("skipped") or [])))
        return 200, dict(ok=True, points=rows, core=_core(data, cfg))
    do = str((body or {}).get("do", ""))
    if do == "make":
        info = make("manual", root, data)
        return 200, dict(ok=True, made=bool(info))
    if do == "restore":
        out = restore(str(body.get("id", "")), root, data)
        return (200 if out["ok"] else 404), out
    if do == "core-keep":
        import core_guard
        said = []
        ok = core_guard.keep(cfg or {}, data, root, out=said.append)
        return 200, dict(ok=True, kept=bool(ok), text="\n".join(str(s) for s in said)[:600])
    return 400, dict(ok=False, error="bad")


def page_bits(lang="en"):
    c = json.dumps(TX.get(lang, TX["en"]), ensure_ascii=False).replace("<", "\\u003c")
    return f'<script id="restore-tx" type="application/json">{c}</script>'


# The window uses the classes of «Team» (tm-ov, tm-bx …). Texts go in as textContent only — a file name is data.
JS = r"""(function(){var b=document.body,tok=b.getAttribute('data-desk'),top=document.querySelector('header .top'),upd=document.querySelector('header .upd');
if(!tok||!top)return;var X={};try{X=JSON.parse(document.getElementById('restore-tx').textContent)}catch(e){return}
function el(n,a,t){var e=document.createElement(n);if(a)for(var k in a)e.setAttribute(k,a[k]);if(t!=null)e.textContent=t;return e}
function api(m,d){return fetch('/restore',{method:m,headers:{'Content-Type':'application/json','X-Floktron-Desk':tok},body:d?JSON.stringify(d):undefined}).then(function(r){return r.json().catch(function(){return{}}).then(function(j){if(!j.ok)throw new Error((X.err||{})[j.error]||(X.err||{}).bad||'error');return j})},function(){throw new Error((X.err||{}).net||'error')})}
var btn=el('button',{type:'button','data-hk':'restore'},X.btn);btn.style.cssText='margin-right:12px;align-self:center;background:#fff;color:#1A365D;border:0;border-radius:8px;padding:9px 16px;font:inherit;font-weight:600;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.25);white-space:nowrap';
if(upd){top.insertBefore(btn,upd)}else top.appendChild(btn);
var ov=el('div',{'class':'tm-ov','data-restore':'1'}),bx=el('div',{'class':'tm-bx'});ov.appendChild(bx);document.body.appendChild(ov);
ov.addEventListener('click',function(e){if(e.target===ov)ov.style.display='none'});document.addEventListener('keydown',function(e){if(e.key==='Escape')ov.style.display='none'});
function names(p){var w=el('div',{'class':'tm-s'});[['changed','ch'],['gone','gone'],['new','new']].forEach(function(g){(p[g[0]]||[]).forEach(function(f){w.appendChild(el('div',null,(X[g[1]]||g[0])+': '+f))})});return w}
function render(d,msg){bx.textContent='';var h=el('div',{'class':'tm-h'});h.appendChild(el('h2',null,X.title));
 var x=el('button',{type:'button','class':'tm-k'},X.close);x.onclick=function(){ov.style.display='none'};h.appendChild(x);bx.appendChild(h);
 bx.appendChild(el('p',{'class':'tm-s'},X.hint));
 if(msg)bx.appendChild(el('p',{'class':'tm-ok','data-restore-msg':'1'},msg));
 var mk=el('button',{type:'button','class':'tm-k'},X.make);mk.onclick=function(){api('POST',{do:'make'}).then(function(j){load(j.made?X.made:X.same)},fail)};bx.appendChild(mk);
 if(!d.points.length){bx.appendChild(el('p',null,X.none))}else{
  var t=el('table',{'class':'tm-t'}),hr=el('tr');[X.c_when,X.c_why,X.c_diff,X.c_ver,''].forEach(function(c){hr.appendChild(el('th',null,c))});t.appendChild(hr);
  d.points.forEach(function(p){var n=(p.changed||[]).length+(p.gone||[]).length,tr=el('tr',{'data-point':p.id});
   tr.appendChild(el('td',null,p.at));tr.appendChild(el('td',null,(X.why||{})[p.why]||p.why));
   var td=el('td',null,n?(X.files||'{n}').replace('{n}',n):X.same_now);
   if(n||(p['new']||[]).length){var sh=el('button',{type:'button','class':'tm-k'},X.show),box=null;sh.style.marginLeft='8px';sh.onclick=function(){if(box){td.removeChild(box);box=null}else{box=names(p);td.appendChild(box)}};td.appendChild(sh)}
   tr.appendChild(td);tr.appendChild(el('td',null,p.version||''));
   var a=el('td');if(n){var bk=el('button',{type:'button','class':'tm-k'},X.back);bk.onclick=function(){if(!window.confirm((X.ask||'').replace('{at}',p.at)))return;
     api('POST',{do:'restore',id:p.id}).then(function(j){var m=(X.done||'').replace('{n}',(j.written||[]).length);if((j.kept||[]).length)m+=' '+(X.kept||'').replace('{n}',j.kept.length);load(m)},fail)};a.appendChild(bk)}
   tr.appendChild(a);t.appendChild(tr)});bx.appendChild(t)}
 var c=el('div',{'data-restore-core':'1'});c.style.marginTop='18px';c.appendChild(el('div',{'class':'tm-b'},X.core));
 if(!d.core){c.appendChild(el('div',{'class':'tm-s'},X.core_none))}else{
  c.appendChild(el('div',{'class':d.core.st==='ok'?'tm-ok':(d.core.st==='idle'?'tm-s':'tm-w')},d.core.text));
  if((d.core.files||[]).length){var fl=el('div',{'class':'tm-s'});fl.style.display='none';d.core.files.forEach(function(f){fl.appendChild(el('div',null,f))});
   var s2=el('button',{type:'button','class':'tm-k'},X.core_show);s2.onclick=function(){fl.style.display=fl.style.display==='none'?'':'none'};c.appendChild(s2);
   var k2=el('button',{type:'button','class':'tm-k'},X.core_keep),out=el('div',{'class':'tm-s'});k2.onclick=function(){api('POST',{do:'core-keep'}).then(function(j){out.textContent=j.text||''},function(e){out.textContent=e.message})};c.appendChild(k2);
   c.appendChild(fl);c.appendChild(out);c.appendChild(el('div',{'class':'tm-s'},X.core_how))}}
 bx.appendChild(c)}
function fail(e){var m=bx.querySelector('[data-restore-msg]');if(!m){m=el('p',{'class':'tm-w','data-restore-msg':'1'});bx.insertBefore(m,bx.children[2]||null)}m.className='tm-w';m.textContent=e.message}
function load(msg){api('GET').then(function(d){render(d,msg)},function(e){bx.textContent='';bx.appendChild(el('p',{'class':'tm-w'},e.message))})}
btn.addEventListener('click',function(){ov.style.display='block';load()});
[].forEach.call(document.querySelectorAll('.updbar[data-core]'),function(u){u.style.cursor='pointer';u.addEventListener('click',function(){btn.click()})});
})();"""


# ---------------------------------------------------------------- command line
def _print_list(data):
    ps = points(data)
    if not ps:
        print("No restore point yet — python3 scripts/restore_point.py make")
        return
    for p in ps:
        d = diff(p, data=data)
        n = len(d["changed"]) + len(d["gone"])
        print(f"{p['id']:34} {p['at']}  {p.get('version', ''):8} {'same as now' if not n else f'{n} file(s) differ'}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON · a saved point of your settings, and «as it was»")
    ap.add_argument("do", nargs="?", default="list", choices=["list", "make", "show", "restore"])
    ap.add_argument("arg", nargs="?", default="")
    ap.add_argument("--data", default=None)
    ap.add_argument("--why", default="manual", choices=list(WHYS))
    a = ap.parse_args(argv)
    import core_guard
    data = _data(core_guard.load_cfg(os.path.join(ROOT, "config", "config.yaml")), a.data)
    if a.do == "list":
        _print_list(data)
        return 0
    if a.do == "make":
        info = make(a.why, data=data)
        print(f"✅ Point saved: {info['id']} ({len(info['files'])} files)" if info else "Nothing changed since the newest point — not saved twice.")
        return 0
    info = find(a.arg, data)
    if not info:
        print("⛔ No such point. The list: python3 scripts/restore_point.py")
        return 2
    if a.do == "show":
        d = diff(info, data=data)
        for tag, key in (("changed", "changed"), ("not here now", "gone"), ("not in the point", "new")):
            for f in d[key]:
                print(f"   {tag:17} {f}")
        if not any(d.values()):
            print("Same as now.")
        return 0
    out = restore(a.arg, data=data)
    if not out["ok"]:
        print("⛔ Not returned — the point could not be read.")
        return 2
    print(f"✅ Returned {len(out['written'])} file(s) to the point of {info['at']}. The settings of before are saved as {out['before']}.")
    for f in out["written"]:
        print(f"   {f}")
    if out["kept"]:
        print(f"Not in the point, left where they are: {len(out['kept'])}")
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
