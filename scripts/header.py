# -*- coding: utf-8 -*-
"""FLOKTRON · header.py — the header of the desk in groups (0.69; docs/DASHBOARD.md, «The header»).

More buttons kept coming into the header («👥 Team», the two restarts, later windows) and began to push each other
around. The header now reads like any program:

    [logo] [pinned ☆ …]  ·····  [☰ Sections ▾] [⚙ ▾]  updated

  • pinned — what you use every day (up to 5): drag one onto another to swap them, drop one on «☰ Sections» to take
    it out of the header;
  • «☰ Sections» — every window («👥 Team» …) and every section tab of the page; ☆ pins it into the header;
    1.1.26: in blocks, one per section of the page with its windows (👥 Team under «Sites and people»); a block
    folds with a tap on its heading and stays folded (data/desk_header.json: fold);
  • «⚙» — the system: restart the desk, restart the bot, the state (version, bot, when the dashboard was built),
    «the header as it was»; ⌘, / Ctrl , opens it;
  • a narrow window hides the pinned buttons that do not fit (they stay in «☰ Sections») — the header is one row.

This module adds NO action. It only arranges the buttons that desk.py and team.py have already put into the header:
a row in a menu presses that very button, with its token and its question.

0.71: buttons and groups of your own — «⚙ → ✏️ My buttons and groups…». A button of your own is ONLY an https link
(the bank, a client portal, a spreadsheet): name, icon, address, group. A group is a heading in «☰ Sections»; ☆ pins
the button into the header. No command, no script, no file:, javascript: or http:// — the desk checks the address
(clean_url) before it is written, and the page opens it in a new tab that cannot reach the desk (noopener, noreferrer).

0.88.4: the header stays on top while the page scrolls (sticky): restart, «Team» and «☰ Sections» are one click away
at any scroll; the blue band under it scrolls with the page; a narrow window gets a compact row. Layout only, no action.

Kept in data/desk_header.json — two lists of short button keys and the list of your own buttons, nothing else
(POST /header, token required), so the header is the same in every browser on this computer. No AI, no network, nothing leaves the computer."""
import json
import os
import re

import durable  # noqa: E402  (a power cut never leaves an empty file)

MAX_PINS = 5
KEY_RX = re.compile(r"^[a-z0-9_:\-.]{1,40}$")      # team · bot · desk · sec:money · b:1a2b3c · u:k3f9a2 — a key, never an address
MAX_OWN = 30
OWN_ID_RX = re.compile(r"^[a-z0-9]{4,12}$")
HOST_RX = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$|^xn--[a-z0-9\-.]+$")
DEFAULT_PINS = ["team"]

TX = {
    "en": dict(menu="☰ Sections", menu_t="Every window and section. ☆ pins it into the header", gear="Settings",
               gear_t="Settings of the desk: restart, state (⌘, / Ctrl ,)", sp="Drag the buttons. Double-click here — the header as it was",
               drag="drag to move", sec_t="Open this section of the page", h_win="Windows", h_sys="System",
               h_state="State", h_hdr="Header", no_sys="No system actions", s_bot="Telegram bot", s_on="running", s_off="not running on this computer",
               s_upd="Dashboard built", reset="↺ The header as it was", pin="Pin into the header", unpin="Take out of the header",
               hint="☆ pins into the header (up to {n}). A button from the header can be dropped here.",
               max="The header holds {n} buttons — take ☆ off another one first", moved="«{n}» is now in «Sections»",
               err="not saved — is the desk running?",
               own="✏️ My buttons and groups…",
               own_add="➕ Add a button of your own…",
               own_def="My buttons",
               own_t="Opens in a new tab: ",
               ed_title="My buttons and groups",
               ed_hint="A button of your own opens an https:// link in a new tab — the bank, a client portal, a spreadsheet. Buttons of one group stand together in «☰ Sections»; ☆ there pins a button into the header.",
               ed_none="No buttons of your own yet.",
               ed_new="New button",
               ed_edit="Change the button",
               f_icon="Icon",
               f_label="Name",
               f_url="Address (https:// only)",
               f_group="Group (a new one is fine)",
               ph_label="Bank",
               ph_url="https://…",
               ph_group="Accounting",
               b_add="➕ Add",
               b_save="💾 Save",
               b_cancel="Cancel",
               close="Close",
               edit="Change",
               del_="Delete",
               del_q="Delete the button «{n}»?",
               of="{a} of {b}",
               e_label="Give the button a name.",
               e_https="The address must begin with https:// — other links and commands are not taken.",
               e_url="This does not look like the address of a site. Copy it from the address bar of the browser.",
               e_max="There can be up to {n} buttons of your own.",
               err_url="not saved — check the address: it must be https://…"),
    "ru": dict(menu="☰ Разделы", menu_t="Все окна и разделы. ☆ — закрепить в шапке", gear="Настройки",
               gear_t="Настройки пульта: перезапуск, состояние (⌘, / Ctrl ,)", sp="Кнопки можно перетаскивать. Двойной щелчок здесь — шапка как было",
               drag="можно перетащить", sec_t="Открыть этот раздел страницы", h_win="Окна", h_sys="Система",
               h_state="Состояние", h_hdr="Шапка", no_sys="Системных действий нет", s_bot="Telegram-бот", s_on="работает", s_off="не запущен на этом компьютере",
               s_upd="Дашборд собран", reset="↺ Шапка — как было", pin="Закрепить в шапке", unpin="Убрать из шапки",
               hint="☆ — закрепить в шапке (до {n}). Кнопку из шапки можно бросить сюда.",
               max="В шапке помещается {n} кнопок — сначала снимите ☆ с другой", moved="«{n}» — теперь в «Разделах»",
               err="не сохранилось — пульт запущен?",
               own="✏️ Мои кнопки и группы…",
               own_add="➕ Добавить свою кнопку…",
               own_def="Мои кнопки",
               own_t="Откроется в новой вкладке: ",
               ed_title="Мои кнопки и группы",
               ed_hint="Своя кнопка открывает ссылку https:// в новой вкладке — банк, портал заказчика, таблицу. Кнопки одной группы стоят вместе в «☰ Разделы»; ☆ там же закрепляет кнопку в шапке.",
               ed_none="Своих кнопок пока нет.",
               ed_new="Новая кнопка",
               ed_edit="Изменить кнопку",
               f_icon="Значок",
               f_label="Название",
               f_url="Адрес (только https://)",
               f_group="Группа (можно новую)",
               ph_label="Банк",
               ph_url="https://…",
               ph_group="Бухгалтерия",
               b_add="➕ Добавить",
               b_save="💾 Сохранить",
               b_cancel="Отмена",
               close="Закрыть",
               edit="Изменить",
               del_="Удалить",
               del_q="Удалить кнопку «{n}»?",
               of="{a} из {b}",
               e_label="Напишите название кнопки.",
               e_https="Адрес должен начинаться с https:// — другие ссылки и команды не принимаются.",
               e_url="Адрес не похож на ссылку сайта. Скопируйте его из адресной строки браузера.",
               e_max="Своих кнопок может быть до {n}.",
               err_url="не сохранилось — проверьте адрес: нужен https://…"),
    "lv": dict(menu="☰ Sadaļas", menu_t="Visi logi un sadaļas. ☆ — piespraust galvenē", gear="Iestatījumi",
               gear_t="Pults iestatījumi: pārstartēšana, stāvoklis (⌘, / Ctrl ,)", sp="Pogas var pārvilkt. Dubultklikšķis šeit — galvene kā bija",
               drag="var pārvilkt", sec_t="Atvērt šo lapas sadaļu", h_win="Logi", h_sys="Sistēma",
               h_state="Stāvoklis", h_hdr="Galvene", no_sys="Sistēmas darbību nav", s_bot="Telegram bots", s_on="strādā", s_off="šajā datorā nav palaists",
               s_upd="Panelis izveidots", reset="↺ Galvene — kā bija", pin="Piespraust galvenē", unpin="Noņemt no galvenes",
               hint="☆ — piespraust galvenē (līdz {n}). Pogu no galvenes var iemest šeit.",
               max="Galvenē ietilpst {n} pogas — vispirms noņemiet ☆ citai", moved="«{n}» tagad ir «Sadaļās»",
               err="nav saglabāts — vai pults strādā?",
               own="✏️ Manas pogas un grupas…",
               own_add="➕ Pievienot savu pogu…",
               own_def="Manas pogas",
               own_t="Atvērsies jaunā cilnē: ",
               ed_title="Manas pogas un grupas",
               ed_hint="Sava poga atver https:// saiti jaunā cilnē — banku, pasūtītāja portālu, tabulu. Vienas grupas pogas stāv kopā «☰ Sadaļās»; ☆ turpat piesprauž pogu galvenē.",
               ed_none="Savu pogu vēl nav.",
               ed_new="Jauna poga",
               ed_edit="Mainīt pogu",
               f_icon="Ikona",
               f_label="Nosaukums",
               f_url="Adrese (tikai https://)",
               f_group="Grupa (var jaunu)",
               ph_label="Banka",
               ph_url="https://…",
               ph_group="Grāmatvedība",
               b_add="➕ Pievienot",
               b_save="💾 Saglabāt",
               b_cancel="Atcelt",
               close="Aizvērt",
               edit="Mainīt",
               del_="Dzēst",
               del_q="Dzēst pogu «{n}»?",
               of="{a} no {b}",
               e_label="Ierakstiet pogas nosaukumu.",
               e_https="Adresei jāsākas ar https:// — citas saites un komandas netiek pieņemtas.",
               e_url="Adrese neizskatās pēc vietnes saites. Nokopējiet to no pārlūka adreses joslas.",
               e_max="Savu pogu var būt līdz {n}.",
               err_url="nav saglabāts — pārbaudiet adresi: vajag https://…"),
}


def _text(x, limit):
    """A short line with no control characters and no invisible or direction-turning ones. Data, never markup."""
    if not isinstance(x, str):
        raise ValueError("text")
    x = " ".join(x.split())
    if len(x) > limit or any(ord(c) < 32 or ord(c) == 127 or 0x200B <= ord(c) <= 0x200F or 0x202A <= ord(c) <= 0x202E
                             or 0x2066 <= ord(c) <= 0x2069 for c in x):
        raise ValueError("text")
    return x


def clean_url(u):
    """Only https://host[:port]/path. No sign-in inside the address, no spaces, the host is an ordinary site name
    (not an IP address, not localhost, not a name of the local network)."""
    from urllib.parse import urlsplit
    if not isinstance(u, str) or not (10 <= len(u) <= 500) or u != u.strip():
        raise ValueError("url")
    if any(ord(c) <= 32 or ord(c) == 127 or c in '"<>\\^`{|}' for c in u):
        raise ValueError("url")
    if not u.lower().startswith("https://"):
        raise ValueError("url")
    try:
        p = urlsplit(u)
        port = p.port
        host = (p.hostname or "").lower().encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        raise ValueError("url") from None
    if p.username is not None or p.password is not None or "@" in p.netloc:
        raise ValueError("url")
    if not HOST_RX.match(host) or host.endswith((".local", ".localhost", ".internal")) or port not in (None, 443, 8443):
        raise ValueError("url")
    return u


def clean_own(xs):
    """Buttons of your own (0.71): a list of {id, label, icon, url, group}. Anything else in an entry is dropped;
    an address that is not a plain https link is a ValueError."""
    if not isinstance(xs, list) or len(xs) > MAX_OWN:
        raise ValueError("own")
    out, ids = [], set()
    for x in xs:
        if not isinstance(x, dict):
            raise ValueError("own")
        i = x.get("id")
        if not isinstance(i, str) or not OWN_ID_RX.match(i) or i in ids:
            raise ValueError("own id")
        ids.add(i)
        label = _text(x.get("label"), 40)
        if not label:
            raise ValueError("own label")
        out.append({"id": i, "label": label, "icon": _text(x.get("icon", ""), 8), "url": clean_url(x.get("url")),
                    "group": _text(x.get("group", ""), 30)})
    return out


def clean(d):
    """Three lists of short keys (pins, order, 1.1.26 fold) and the buttons of your own (https links only) — anything different is a ValueError
    (the desk answers 400 and the file stays as it was)."""
    if not isinstance(d, dict):
        raise ValueError("not an object")
    out = {}
    for name, limit in (("pins", MAX_PINS), ("order", 40), ("fold", 40)):
        xs = d.get(name, [])
        if not isinstance(xs, list) or len(xs) > limit:
            raise ValueError(name)
        seen = []
        for x in xs:
            if not isinstance(x, str) or not KEY_RX.match(x):
                raise ValueError(name)
            if x not in seen:
                seen.append(x)
        out[name] = seen
    out["own"] = clean_own(d.get("own", []))
    if not out["fold"]:
        del out["fold"]                     # 1.1.26: only when a block is folded — an older file stays as it was
    have = {"u:" + o["id"] for o in out["own"]}
    out["pins"] = [k for k in out["pins"] if not k.startswith("u:") or k in have]      # no pin of a deleted button
    return out


def load(path):
    """No file, or a damaged one → the header as it comes: «👥 Team» pinned."""
    try:
        with open(path, encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return {"pins": list(DEFAULT_PINS), "order": [], "own": []}


def save(path, d):
    lay = clean(d)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(lay, f, ensure_ascii=False)
    durable.replace(tmp, path)
    return lay


def page_bits(lang, path, info):
    """Texts, the kept header and the lines of «State» — data for the page, not code."""
    def esc(o):
        return json.dumps(o, ensure_ascii=False).replace("<", "\\u003c")
    return (f'<script id="header-tx" type="application/json">{esc(TX.get(lang, TX["en"]))}</script>'
            f'<script id="header-layout" type="application/json">{esc(load(path))}</script>'
            f'<script id="header-info" type="application/json">{esc(info)}</script>')


JS = r"""(function(){
var X=J('header-tx',{}),MAXP=5,BTN='align-self:center;background:#fff;color:#1A365D;border:0;border-radius:8px;padding:9px 16px;font-family:inherit;font-weight:600;font-size:15px;line-height:1.2;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.25);white-space:nowrap;margin:0 12px 0 0;flex:none';
function J(id,d){try{return JSON.parse(document.getElementById(id).textContent)}catch(e){return d}}
function el(n,css,txt){var e=document.createElement(n);if(css)e.style.cssText=css;if(txt!=null)e.textContent=txt;return e}
/* 0.88.4: a sticky header. The tall blue band under it stays with the page (a separate strip), only the row of
   buttons stays on top; the section tabs stand right under it; the ☰/⚙ menus open under it at any scroll. */
function stick(top){var H=top.parentNode;if(!H||H.tagName!=='HEADER'||H.getAttribute('data-sticky'))return;H.setAttribute('data-sticky','1');
var cs=getComputedStyle(H),pt=parseFloat(cs.paddingTop)||0,pb=parseFloat(cs.paddingBottom)||0,bw=parseFloat(cs.borderBottomWidth)||0,KEEP=10,UP=Math.max(0,pt-8);
var bl=el('div','height:'+Math.max(0,pb-KEEP)+'px;background:'+cs.backgroundColor+';border-bottom:'+(bw?bw+'px '+cs.borderBottomStyle+' '+cs.borderBottomColor:'0'));bl.setAttribute('data-hdr-bleed','1');
H.parentNode.insertBefore(bl,H.nextSibling);
var tw=top.querySelector('h1');tw=tw&&tw.parentNode!==top?tw.parentNode:null;if(tw)tw.setAttribute('data-hdr-title','1');
var st=el('style');st.textContent='header[data-sticky]{position:sticky;top:-'+UP+'px;z-index:40;padding-bottom:'+KEEP+'px;border-bottom:0;box-shadow:0 2px 10px rgba(0,0,0,.18)}'+
'[data-hdr-title]{min-width:0;overflow:hidden}[data-hdr-title] h1,[data-hdr-title] small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'+
'header[data-sticky] .logo{flex:none}.sectabs,main>nav{top:calc(var(--hdr-h,0px) + 6px)!important}html{scroll-padding-top:calc(var(--hdr-h,0px) + 64px)}'+
'@media (max-width:720px){header[data-sticky]{padding-left:10px;padding-right:10px}header[data-sticky] .upd,[data-hdr-title] small{display:none}header[data-sticky] .top{gap:8px}'+
'[data-hdr-title] h1{font-size:15px!important}header[data-sticky] .top button{padding:7px 10px!important;font-size:14px!important;margin-right:6px!important}[data-hdr-bar]{margin-left:4px!important}}';
document.head.appendChild(st);
function hh(){document.documentElement.style.setProperty('--hdr-h',Math.max(0,H.offsetHeight-UP)+'px')}
hh();window.addEventListener('resize',hh);if(window.ResizeObserver)new ResizeObserver(hh).observe(H)}
function go(){
var b=document.body,t=b.getAttribute('data-desk'),top=document.querySelector('header .top');if(!t||!top||top.getAttribute('data-hdr'))return;
top.setAttribute('data-hdr','1');
/* 0.88.4: the header stays on top while the page scrolls — restart, Team and ☰ are always one click away */
stick(top);
var upd=top.querySelector('.upd'),S=J('header-layout',{pins:['team'],order:[]}),INFO=J('header-info',{});
if(!S||!S.pins)S={pins:['team'],order:[]};if(!S.order)S.order=[];if(!S.own)S.own=[];if(!S.fold)S.fold=[];
/* 1. what already stands in the header: the buttons of the desk, of «Team» and of any later window */
var IT={},WIN=[],SYS=[],NAV=[];
function hash(s){var h=0;for(var i=0;i<s.length;i++)h=(h*31+s.charCodeAt(i))>>>0;return h.toString(16)}
[].slice.call(top.children).forEach(function(x){if(x.tagName!=='BUTTON')return;var tx=x.textContent.trim(),k,sys=false;
var hk=x.getAttribute('data-hk');if(hk==='bot'||hk==='desk'||hk==='restore'){k=hk;sys=true}
else if(x.classList.contains('tm-btn'))k='team';else if(/^[a-z0-9_]{1,20}$/.test(hk||''))k=hk;else k='b:'+hash(tx);
if(IT[k])return;IT[k]={k:k,label:tx,title:x.title||'',orig:x,sys:sys};(sys?SYS:WIN).push(k)});
[].forEach.call(document.querySelectorAll('.sectabs .sectab[data-s]'),function(a){var k='sec:'+a.getAttribute('data-s');if(IT[k]||!/^sec:\w{1,30}$/.test(k))return;
var si=a.querySelector('.si'),sn=a.querySelector('.sn');IT[k]={k:k,label:((si?si.textContent+' ':'')+(sn?sn.textContent:'')).trim(),title:X.sec_t||'',tab:a};NAV.push(k)});
/* 0.71: buttons of your own — https links only; the text is data (textContent), the address opens in a new tab that cannot reach the desk */
function okUrl(u){return typeof u==='string'&&/^https:\/\/[^\s"<>\\^`{|}@]+$/i.test(u.split(/[\/?#]/).slice(0,3).join('/'))&&!/[\s"<>]/.test(u)&&u.length<=500}
function hostOf(u){try{return new URL(u).hostname}catch(e){return ''}}
function ownSync(){Object.keys(IT).forEach(function(k){if(k.indexOf('u:')===0)delete IT[k]});
S.own.forEach(function(o){IT['u:'+o.id]={k:'u:'+o.id,label:((o.icon?o.icon+' ':'')+o.label),title:(X.own_t||'')+hostOf(o.url),url:o.url,own:o}})}
ownSync();
/* own order of the windows in the menu */
WIN.sort(function(a,c){var i=S.order.indexOf(a),j=S.order.indexOf(c);return (i<0?99:i)-(j<0?99:j)});
function run(k){var it=IT[k];if(!it)return;if(it.url){if(okUrl(it.url)){var w=window.open(it.url,'_blank','noopener,noreferrer');if(w)w.opener=null}}else if(it.orig){it.orig.click()}else if(it.tab){it.tab.click();try{it.tab.scrollIntoView({block:'nearest'})}catch(e){}}}
/* 2. the frame: pinned · empty · Sections · ⚙ · updated */
var holder=el('div','display:none');holder.setAttribute('data-hdr-hold','1');
var bar=el('div','display:flex;align-items:center;margin-left:24px;min-width:0;flex:none');bar.setAttribute('data-hdr-bar','1');
var sp=el('div','flex:1;align-self:stretch;min-width:12px');sp.title=X.sp||'';
var mB=el('button',BTN,X.menu||'☰');mB.type='button';mB.title=X.menu_t||'';mB.setAttribute('data-hdr-menu','1');
var gB=el('button',BTN,'⚙');gB.type='button';gB.title=X.gear_t||'';gB.setAttribute('data-hdr-gear','1');gB.setAttribute('aria-label',X.gear||'Settings');
Object.keys(IT).forEach(function(k){if(IT[k].orig)holder.appendChild(IT[k].orig)});
top.insertBefore(bar,upd||null);top.insertBefore(sp,upd||null);top.insertBefore(mB,upd||null);top.insertBefore(gB,upd||null);top.appendChild(holder);
if(upd)upd.style.marginLeft='0';
function post(){return fetch('/header',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Desk':t},body:JSON.stringify({pins:S.pins,order:WIN.slice(),own:S.own,fold:S.fold})}).then(function(r){if(!r.ok)throw r.status;return true}).catch(function(e){note(e===400?(X.err_url||''):(X.err||''));return false})}
function note(m){var n=el('div','position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#1A365D;color:#fff;padding:10px 16px;border-radius:10px;font-size:14px;z-index:3000;box-shadow:0 4px 14px rgba(0,0,0,.3)',m);b.appendChild(n);setTimeout(function(){n.remove()},2600)}
/* 3. the pinned buttons */
var drag=null;
function pinBtn(k){var it=IT[k],x=el('button',BTN,it.label);x.type='button';x.title=(it.title?it.title+' · ':'')+(X.drag||'');x.setAttribute('data-pin',k);x.draggable=true;
x.onclick=function(){run(k)};
if(it.orig){var mo=new MutationObserver(function(){x.textContent=it.orig.textContent;x.disabled=it.orig.disabled;x.style.opacity=it.orig.disabled?'.8':'1'});mo.observe(it.orig,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['disabled']});
x.textContent=it.orig.textContent;x.disabled=it.orig.disabled}
x.addEventListener('dragstart',function(e){drag=k;try{e.dataTransfer.setData('text/plain',k);e.dataTransfer.effectAllowed='move'}catch(_){}x.style.opacity='.5'});
x.addEventListener('dragend',function(){x.style.opacity='';drag=null;mB.style.outline=''});
x.addEventListener('dragover',function(e){if(drag&&drag!==k)e.preventDefault()});
x.addEventListener('drop',function(e){e.preventDefault();if(!drag||drag===k)return;var i=S.pins.indexOf(drag),j=S.pins.indexOf(k);if(i<0||j<0)return;S.pins[i]=k;S.pins[j]=drag;bars();post()});return x}
function bars(){S.pins=S.pins.filter(function(k){return IT[k]}).slice(0,MAXP);bar.textContent='';S.pins.forEach(function(k){bar.appendChild(pinBtn(k))});fit()}
function fit(){var xs=[].slice.call(bar.children);xs.forEach(function(x){x.style.display=''});for(var i=xs.length-1;i>=0&&top.scrollWidth>top.clientWidth+1;i--)xs[i].style.display='none'}
window.addEventListener('resize',fit);
mB.addEventListener('dragover',function(e){if(drag){e.preventDefault();mB.style.outline='2px dashed #8B5CF6'}});
mB.addEventListener('dragleave',function(){mB.style.outline=''});
mB.addEventListener('drop',function(e){e.preventDefault();mB.style.outline='';if(!drag)return;var k=drag;S.pins=S.pins.filter(function(x){return x!==k});bars();post();note((X.moved||'{n}').replace('{n}',IT[k].label))});
sp.addEventListener('dragover',function(e){if(drag)e.preventDefault()});
sp.addEventListener('drop',function(e){e.preventDefault();if(!drag)return;var k=drag;S.pins=S.pins.filter(function(x){return x!==k});S.pins.push(k);bars();post()});
function reset(){S.pins=['team'].filter(function(k){return IT[k]});WIN.sort();WIN.sort(function(a,c){return (a==='team'?0:1)-(c==='team'?0:1)});bars();post();close()}
sp.addEventListener('dblclick',reset);
function toggle(k){var i=S.pins.indexOf(k);if(i>=0)S.pins.splice(i,1);else{if(S.pins.length>=MAXP){note((X.max||'').replace('{n}',MAXP));return false}S.pins.push(k)}bars();post();return true}
/* 4. the two menus */
var panel=null,owner=null;
function close(){if(panel){panel.remove();panel=null;owner=null}}
function open(btn,fill){if(owner===btn){close();return}close();owner=btn;
panel=el('div','position:fixed;z-index:2000;background:#fff;color:#1A365D;border-radius:12px;box-shadow:0 8px 28px rgba(0,0,0,.28);padding:8px;min-width:290px;max-width:360px;max-height:76vh;overflow:auto;font-size:15px');
panel.setAttribute('data-hdr-panel',btn===gB?'gear':'menu');fill(panel);b.appendChild(panel);
var r=btn.getBoundingClientRect(),w=panel.offsetWidth,l=Math.min(Math.max(8,r.right-w),window.innerWidth-w-8);
panel.style.left=l+'px';panel.style.top=(r.bottom+8)+'px'}
document.addEventListener('mousedown',function(e){if(panel&&!panel.contains(e.target)&&e.target!==owner)close()});
document.addEventListener('keydown',function(e){if(e.key==='Escape')close();if((e.metaKey||e.ctrlKey)&&e.key===','){e.preventDefault();open(gB,fillGear)}});
function head(p,txt){p.appendChild(el('div','font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:#717171;padding:8px 10px 4px',txt))}
function row(p,k,opts){opts=opts||{};var it=IT[k],r=el('div','display:flex;align-items:center;border-radius:8px');r.setAttribute('data-row',k);
var a=el('button','flex:1;text-align:left;background:none;border:0;padding:9px 10px;font:inherit;color:inherit;cursor:pointer;border-radius:8px',it.orig?it.orig.textContent:it.label);a.type='button';a.title=it.title;
if(it.orig&&it.orig.disabled){a.disabled=true;a.style.opacity='.6'}
a.onclick=function(){if(!opts.stay)close();run(k);if(opts.stay)setTimeout(function(){if(panel)a.textContent=it.orig.textContent;a.disabled=it.orig.disabled},50)};
var s=el('button','background:none;border:0;padding:9px 10px;font-size:17px;line-height:1;cursor:pointer;color:'+(S.pins.indexOf(k)>=0?'#8B5CF6':'#b5b5b5'),S.pins.indexOf(k)>=0?'★':'☆');s.type='button';
s.title=S.pins.indexOf(k)>=0?(X.unpin||''):(X.pin||'');s.setAttribute('data-star',k);
s.onclick=function(){if(toggle(k)){var on=S.pins.indexOf(k)>=0;s.textContent=on?'★':'☆';s.style.color=on?'#8B5CF6':'#b5b5b5';s.title=on?(X.unpin||''):(X.pin||'')}};
r.onmouseenter=function(){r.style.background='#f3f3f3'};r.onmouseleave=function(){r.style.background=''};
r.appendChild(a);r.appendChild(s);
if(opts.sort){r.draggable=true;var rd=null;r.addEventListener('dragstart',function(e){row.d=k;try{e.dataTransfer.setData('text/plain',k)}catch(_){}});
r.addEventListener('dragover',function(e){if(row.d&&row.d!==k)e.preventDefault()});
r.addEventListener('drop',function(e){e.preventDefault();var d=row.d;row.d=null;if(!d||d===k)return;WIN.splice(WIN.indexOf(d),1);WIN.splice(WIN.indexOf(k),0,d);post();var o=owner;close();open(o,fillMenu)})}
p.appendChild(r);return r}
function fillMenu(p){
/* 1.1.26: «☰ Sections» in blocks — one block per section of the page: the section itself and the windows that
   belong to it (👥 Team → Sites and people, 🎙 Meetings → Mail); a block folds with a tap on its heading and stays
   folded (kept with the header, «fold»); windows of no section and the groups of your own buttons are blocks of their own. */
var FOLD=S.fold;
function block(id,txt){var w=el('div','');w.setAttribute('data-hdr-block',id);
var h=el('button','display:flex;align-items:center;gap:6px;width:100%;background:none;border:0;font:inherit;font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:#717171;padding:8px 10px 4px;cursor:pointer;text-align:left');h.type='button';
var ar=el('span','display:inline-block;width:12px;font-size:11px',''),tx=el('span','flex:1',txt);h.appendChild(ar);h.appendChild(tx);h.setAttribute('aria-expanded','true');
var body=el('div','');function show(){var f=FOLD.indexOf(id)>=0;body.style.display=f?'none':'';ar.textContent=f?'▸':'▾';h.setAttribute('aria-expanded',f?'false':'true')}
h.onclick=function(){var i=FOLD.indexOf(id);if(i>=0)FOLD.splice(i,1);else FOLD.push(id);show();post()};
w.appendChild(h);w.appendChild(body);p.appendChild(w);show();return body}
var WSEC={team:'obj',meet:'mail'},left=WIN.slice();
NAV.forEach(function(k){var s=k.slice(4),ws=WIN.filter(function(w){return WSEC[w]===s}),bd=block(k,IT[k].label);row(bd,k);
ws.forEach(function(w){left.splice(left.indexOf(w),1);row(bd,w,{sort:false})})});
if(left.length){var bw=block('win',X.h_win||'');left.forEach(function(k){row(bw,k,{sort:left.length>1})})}
var gs=[];S.own.forEach(function(o){var g=o.group||(X.own_def||'');if(gs.indexOf(g)<0)gs.push(g)});
gs.forEach(function(g){var bo=block('g:'+hash(g),g);S.own.forEach(function(o){if((o.group||(X.own_def||''))===g)row(bo,'u:'+o.id)})});
var eb=el('button','width:100%;text-align:left;background:none;border:0;padding:9px 10px;font:inherit;color:#8B5CF6;cursor:pointer;border-radius:8px',S.own.length?(X.own||''):(X.own_add||''));eb.type='button';eb.setAttribute('data-hdr-own','1');
eb.onclick=function(){close();editor()};p.appendChild(eb);

p.appendChild(el('div','font-size:12.5px;color:#717171;padding:8px 10px 4px;border-top:1px solid #eee;margin-top:6px',(X.hint||'').replace('{n}',MAXP)))}
function line(p,a,v){var r=el('div','display:flex;justify-content:space-between;gap:12px;padding:5px 10px;font-size:14px');r.appendChild(el('span','color:#717171',a));r.appendChild(el('b','font-weight:600;text-align:right',v));p.appendChild(r)}
function fillGear(p){head(p,X.h_sys||'');
if(!SYS.length)p.appendChild(el('div','padding:6px 10px;color:#717171;font-size:14px',X.no_sys||''));
['desk','bot'].forEach(function(k){if(IT[k])row(p,k,{stay:true})});if(IT.restore)row(p,'restore');
head(p,X.h_state||'');
if(INFO.version)line(p,'FLOKTRON',INFO.version);
line(p,X.s_bot||'Telegram',INFO.bot?(X.s_on||''):(X.s_off||''));
if(upd)line(p,X.s_upd||'',(upd.querySelector('b')||upd).textContent.trim());
head(p,X.h_hdr||'');
var ob=el('button','width:100%;text-align:left;background:none;border:0;padding:9px 10px;font:inherit;color:inherit;cursor:pointer;border-radius:8px',X.own||'');ob.type='button';ob.setAttribute('data-hdr-own','1');
ob.onmouseenter=function(){ob.style.background='#f3f3f3'};ob.onmouseleave=function(){ob.style.background=''};ob.onclick=function(){close();editor()};p.appendChild(ob);

var z=el('button','width:100%;text-align:left;background:none;border:0;padding:9px 10px;font:inherit;color:inherit;cursor:pointer;border-radius:8px',X.reset||'↺');z.type='button';z.setAttribute('data-hdr-reset','1');
z.onmouseenter=function(){z.style.background='#f3f3f3'};z.onmouseleave=function(){z.style.background=''};z.onclick=reset;p.appendChild(z)}
/* 5. 0.71: the window «My buttons and groups» */
var MAXOWN=30,ov=null;
function newId(){var a='abcdefghijklmnopqrstuvwxyz0123456789',r='';for(var i=0;i<8;i++)r+=a.charAt(Math.floor(Math.random()*a.length));return S.own.some(function(o){return o.id===r})?newId():r}
function editor(){if(ov)ov.remove();var cur=null;
ov=el('div','position:fixed;inset:0;background:rgba(26,54,93,.45);z-index:2500;display:flex;align-items:flex-start;justify-content:center;padding:6vh 16px;overflow:auto');ov.setAttribute('data-hdr-editor','1');
var bx=el('div','background:#fff;color:#1A365D;border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,.35);padding:20px 22px;width:100%;max-width:620px;font-size:15px');
ov.appendChild(bx);ov.addEventListener('mousedown',function(e){if(e.target===ov)shut()});
function shut(){if(ov){ov.remove();ov=null}document.removeEventListener('keydown',esc)}
function esc(e){if(e.key==='Escape')shut()}document.addEventListener('keydown',esc);
var hd=el('div','display:flex;align-items:center;gap:10px;margin-bottom:6px');hd.appendChild(el('b','font-size:18px;flex:1',X.ed_title||''));
var xb=el('button','background:none;border:0;font-size:20px;cursor:pointer;color:#717171','✕');xb.type='button';xb.title=X.close||'';xb.onclick=shut;hd.appendChild(xb);bx.appendChild(hd);
bx.appendChild(el('div','color:#717171;font-size:13.5px;margin-bottom:12px',X.ed_hint||''));
var list=el('div','margin-bottom:14px');bx.appendChild(list);
var IN='width:100%;box-sizing:border-box;padding:9px 10px;border:1px solid #d5d9e0;border-radius:8px;font:inherit;color:#1A365D;background:#fff';
function field(lab,ph,w,name,max){var d=el('label','display:block;font-size:13px;color:#717171;'+(w||''),lab);var i=el('input',IN+';margin-top:4px');i.type='text';i.placeholder=ph;i.maxLength=max;i.setAttribute('data-f',name);i.autocomplete='off';d.appendChild(i);return {d:d,i:i}}
var fr=el('div','border-top:1px solid #eee;padding-top:12px');var ft=el('div','font-weight:700;margin-bottom:8px',X.ed_new||'');fr.appendChild(ft);
var r1=el('div','display:flex;gap:10px;margin-bottom:8px'),fi=field(X.f_icon||'','🏦','flex:0 0 84px','icon',8),fl=field(X.f_label||'',X.ph_label||'','flex:1','label',40);r1.appendChild(fi.d);r1.appendChild(fl.d);fr.appendChild(r1);
var fu=field(X.f_url||'',X.ph_url||'','margin-bottom:8px','url',500);fu.i.type='url';fu.i.spellcheck=false;fr.appendChild(fu.d);
var fg=field(X.f_group||'',X.ph_group||'','margin-bottom:10px','group',30);var dl=el('datalist');dl.id='hdr-groups';fg.i.setAttribute('list','hdr-groups');fg.d.appendChild(dl);fr.appendChild(fg.d);
var er=el('div','color:#b3261e;font-size:13.5px;min-height:18px;margin-bottom:6px');er.setAttribute('data-hdr-err','1');fr.appendChild(er);
var br=el('div','display:flex;gap:10px;align-items:center');
var sv=el('button','background:#1A365D;color:#fff;border:0;border-radius:8px;padding:10px 18px;font:inherit;font-weight:600;cursor:pointer',X.b_add||'+');sv.type='button';sv.setAttribute('data-hdr-save','1');
var cn=el('button','background:none;border:0;color:#717171;font:inherit;cursor:pointer;display:none',X.b_cancel||'');cn.type='button';
var cnt=el('span','margin-left:auto;color:#717171;font-size:13px');br.appendChild(sv);br.appendChild(cn);br.appendChild(cnt);fr.appendChild(br);bx.appendChild(fr);
function form(o){cur=o||null;fi.i.value=o?o.icon:'';fl.i.value=o?o.label:'';fu.i.value=o?o.url:'';fg.i.value=o?o.group:'';er.textContent='';
ft.textContent=o?(X.ed_edit||''):(X.ed_new||'');sv.textContent=o?(X.b_save||''):(X.b_add||'+');cn.style.display=o?'':'none'}
cn.onclick=function(){form(null)};
function draw(){list.textContent='';dl.textContent='';var gs=[];S.own.forEach(function(o){if(o.group&&gs.indexOf(o.group)<0)gs.push(o.group)});
gs.forEach(function(g){var op=el('option');op.value=g;dl.appendChild(op)});cnt.textContent=(X.of||'{a}/{b}').replace('{a}',S.own.length).replace('{b}',MAXOWN);
if(!S.own.length){list.appendChild(el('div','color:#717171;padding:6px 0',X.ed_none||''));return}
S.own.forEach(function(o,ix){var r=el('div','display:flex;align-items:center;gap:8px;padding:7px 8px;border-radius:8px;cursor:grab');r.setAttribute('data-own',o.id);r.draggable=true;
var t=el('div','flex:1;min-width:0');t.appendChild(el('div','font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis',(o.icon?o.icon+' ':'')+o.label));
t.appendChild(el('div','font-size:12.5px;color:#717171;white-space:nowrap;overflow:hidden;text-overflow:ellipsis',(o.group?o.group+' · ':'')+hostOf(o.url)));r.appendChild(t);
var e=el('button','background:none;border:0;cursor:pointer;font-size:16px;padding:4px 6px','✏️');e.type='button';e.title=X.edit||'';e.setAttribute('data-own-edit',o.id);e.onclick=function(){form(o);fl.i.focus()};
var d=el('button','background:none;border:0;cursor:pointer;font-size:16px;padding:4px 6px','🗑');d.type='button';d.title=X.del_||'';d.setAttribute('data-own-del',o.id);
d.onclick=function(){if(!confirm((X.del_q||'{n}?').replace('{n}',o.label)))return;var old=S.own.slice(),op=S.pins.slice();S.own=S.own.filter(function(x){return x.id!==o.id});S.pins=S.pins.filter(function(k){return k!=='u:'+o.id});
commit(old,op);if(cur&&cur.id===o.id)form(null)};
r.appendChild(e);r.appendChild(d);
r.onmouseenter=function(){r.style.background='#f3f3f3'};r.onmouseleave=function(){r.style.background=''};
r.addEventListener('dragstart',function(ev){editor.d=o.id;try{ev.dataTransfer.setData('text/plain',o.id)}catch(_){}});
r.addEventListener('dragover',function(ev){if(editor.d&&editor.d!==o.id)ev.preventDefault()});
r.addEventListener('drop',function(ev){ev.preventDefault();var id=editor.d;editor.d=null;if(!id||id===o.id)return;var old=S.own.slice(),a=null;S.own.forEach(function(x){if(x.id===id)a=x});if(!a)return;
S.own=S.own.filter(function(x){return x.id!==id});S.own.splice(S.own.indexOf(o),0,a);commit(old,S.pins.slice())});
list.appendChild(r)})}
function commit(old,oldPins){ownSync();bars();draw();post().then(function(ok){if(!ok){S.own=old;S.pins=oldPins;ownSync();bars();draw()}})}
sv.onclick=function(){var lab=fl.i.value.replace(/\s+/g,' ').trim(),url=fu.i.value.trim(),ic=fi.i.value.trim(),gr=fg.i.value.replace(/\s+/g,' ').trim();
if(!lab){er.textContent=X.e_label||'!';fl.i.focus();return}
if(!/^https:\/\//i.test(url)){er.textContent=X.e_https||'!';fu.i.focus();return}
if(!okUrl(url)||!hostOf(url)){er.textContent=X.e_url||'!';fu.i.focus();return}
if(!cur&&S.own.length>=MAXOWN){er.textContent=(X.e_max||'{n}').replace('{n}',MAXOWN);return}
var old=S.own.map(function(x){return {id:x.id,label:x.label,icon:x.icon,url:x.url,group:x.group}}),op=S.pins.slice();
if(cur){cur.label=lab;cur.url=url;cur.icon=ic;cur.group=gr}else S.own.push({id:newId(),label:lab,icon:ic,url:url,group:gr});
form(null);commit(old,op)};
[fi.i,fl.i,fu.i,fg.i].forEach(function(i){i.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();sv.click()}})});
draw();b.appendChild(ov);fl.i.focus()}
mB.onclick=function(){open(mB,fillMenu)};gB.onclick=function(){open(gB,fillGear)};
bars()}
go();
})();"""
