# -*- coding: utf-8 -*-
"""FLOKTRON · header.py — the header of the desk in groups (0.69; docs/DASHBOARD.md, «The header»).

More buttons kept coming into the header («👥 Team», the two restarts, later windows) and began to push each other
around. The header now reads like any program:

    [logo] [pinned ☆ …]  ·····  [☰ Sections ▾] [⚙ ▾]  updated

  • pinned — what you use every day (up to 5): drag one onto another to swap them, drop one on «☰ Sections» to take
    it out of the header;
  • «☰ Sections» — every window («👥 Team» …) and every section tab of the page; ☆ pins it into the header;
  • «⚙» — the system: restart the desk, restart the bot, the state (version, bot, when the dashboard was built),
    «the header as it was»; ⌘, / Ctrl , opens it;
  • a narrow window hides the pinned buttons that do not fit (they stay in «☰ Sections») — the header is one row.

This module adds NO action. It only arranges the buttons that desk.py and team.py have already put into the header:
a row in a menu presses that very button, with its token and its question. A button of your own is not possible here.
Kept in data/desk_header.json — two lists of short button keys, nothing else (POST /header, token required), so the
header is the same in every browser on this computer. No AI, no network, nothing leaves the computer."""
import json
import os
import re

import durable  # noqa: E402  (a power cut never leaves an empty file)

MAX_PINS = 5
KEY_RX = re.compile(r"^[a-z0-9_:\-.]{1,40}$")      # team · bot · desk · sec:money · b:1a2b3c — a key, never an address
DEFAULT_PINS = ["team"]

TX = {
    "en": dict(menu="☰ Sections", menu_t="Every window and section. ☆ pins it into the header", gear="Settings",
               gear_t="Settings of the desk: restart, state (⌘, / Ctrl ,)", sp="Drag the buttons. Double-click here — the header as it was",
               drag="drag to move", sec_t="Open this section of the page", h_win="Windows", h_sec="Sections of the page", h_sys="System",
               h_state="State", h_hdr="Header", no_sys="No system actions", s_bot="Telegram bot", s_on="running", s_off="not running on this computer",
               s_upd="Dashboard built", reset="↺ The header as it was", pin="Pin into the header", unpin="Take out of the header",
               hint="☆ pins into the header (up to {n}). A button from the header can be dropped here.",
               max="The header holds {n} buttons — take ☆ off another one first", moved="«{n}» is now in «Sections»",
               err="not saved — is the desk running?"),
    "ru": dict(menu="☰ Разделы", menu_t="Все окна и разделы. ☆ — закрепить в шапке", gear="Настройки",
               gear_t="Настройки пульта: перезапуск, состояние (⌘, / Ctrl ,)", sp="Кнопки можно перетаскивать. Двойной щелчок здесь — шапка как было",
               drag="можно перетащить", sec_t="Открыть этот раздел страницы", h_win="Окна", h_sec="Разделы страницы", h_sys="Система",
               h_state="Состояние", h_hdr="Шапка", no_sys="Системных действий нет", s_bot="Telegram-бот", s_on="работает", s_off="не запущен на этом компьютере",
               s_upd="Дашборд собран", reset="↺ Шапка — как было", pin="Закрепить в шапке", unpin="Убрать из шапки",
               hint="☆ — закрепить в шапке (до {n}). Кнопку из шапки можно бросить сюда.",
               max="В шапке помещается {n} кнопок — сначала снимите ☆ с другой", moved="«{n}» — теперь в «Разделах»",
               err="не сохранилось — пульт запущен?"),
    "lv": dict(menu="☰ Sadaļas", menu_t="Visi logi un sadaļas. ☆ — piespraust galvenē", gear="Iestatījumi",
               gear_t="Pults iestatījumi: pārstartēšana, stāvoklis (⌘, / Ctrl ,)", sp="Pogas var pārvilkt. Dubultklikšķis šeit — galvene kā bija",
               drag="var pārvilkt", sec_t="Atvērt šo lapas sadaļu", h_win="Logi", h_sec="Lapas sadaļas", h_sys="Sistēma",
               h_state="Stāvoklis", h_hdr="Galvene", no_sys="Sistēmas darbību nav", s_bot="Telegram bots", s_on="strādā", s_off="šajā datorā nav palaists",
               s_upd="Panelis izveidots", reset="↺ Galvene — kā bija", pin="Piespraust galvenē", unpin="Noņemt no galvenes",
               hint="☆ — piespraust galvenē (līdz {n}). Pogu no galvenes var iemest šeit.",
               max="Galvenē ietilpst {n} pogas — vispirms noņemiet ☆ citai", moved="«{n}» tagad ir «Sadaļās»",
               err="nav saglabāts — vai pults strādā?"),
}


def clean(d):
    """Two lists of short keys and nothing else — anything different is a ValueError (the desk answers 400)."""
    if not isinstance(d, dict):
        raise ValueError("not an object")
    out = {}
    for name, limit in (("pins", MAX_PINS), ("order", 40)):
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
    return out


def load(path):
    """No file, or a damaged one → the header as it comes: «👥 Team» pinned."""
    try:
        with open(path, encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return {"pins": list(DEFAULT_PINS), "order": []}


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
function go(){
var b=document.body,t=b.getAttribute('data-desk'),top=document.querySelector('header .top');if(!t||!top||top.getAttribute('data-hdr'))return;
top.setAttribute('data-hdr','1');
var upd=top.querySelector('.upd'),S=J('header-layout',{pins:['team'],order:[]}),INFO=J('header-info',{});
if(!S||!S.pins)S={pins:['team'],order:[]};if(!S.order)S.order=[];
/* 1. what already stands in the header: the buttons of the desk, of «Team» and of any later window */
var IT={},WIN=[],SYS=[],NAV=[];
function hash(s){var h=0;for(var i=0;i<s.length;i++)h=(h*31+s.charCodeAt(i))>>>0;return h.toString(16)}
[].slice.call(top.children).forEach(function(x){if(x.tagName!=='BUTTON')return;var tx=x.textContent.trim(),k,sys=false;
var hk=x.getAttribute('data-hk');if(hk==='bot'||hk==='desk'){k=hk;sys=true}
else if(x.classList.contains('tm-btn'))k='team';else if(/^[a-z0-9_]{1,20}$/.test(hk||''))k=hk;else k='b:'+hash(tx);
if(IT[k])return;IT[k]={k:k,label:tx,title:x.title||'',orig:x,sys:sys};(sys?SYS:WIN).push(k)});
[].forEach.call(document.querySelectorAll('.sectabs .sectab[data-s]'),function(a){var k='sec:'+a.getAttribute('data-s');if(IT[k]||!/^sec:\w{1,30}$/.test(k))return;
var si=a.querySelector('.si'),sn=a.querySelector('.sn');IT[k]={k:k,label:((si?si.textContent+' ':'')+(sn?sn.textContent:'')).trim(),title:X.sec_t||'',tab:a};NAV.push(k)});
if(!WIN.length&&!SYS.length)return;
/* own order of the windows in the menu */
WIN.sort(function(a,c){var i=S.order.indexOf(a),j=S.order.indexOf(c);return (i<0?99:i)-(j<0?99:j)});
function run(k){var it=IT[k];if(!it)return;if(it.orig){it.orig.click()}else if(it.tab){it.tab.click();try{it.tab.scrollIntoView({block:'nearest'})}catch(e){}}}
/* 2. the frame: pinned · empty · Sections · ⚙ · updated */
var holder=el('div','display:none');holder.setAttribute('data-hdr-hold','1');
var bar=el('div','display:flex;align-items:center;margin-left:24px;min-width:0;flex:none');bar.setAttribute('data-hdr-bar','1');
var sp=el('div','flex:1;align-self:stretch;min-width:12px');sp.title=X.sp||'';
var mB=el('button',BTN,X.menu||'☰');mB.type='button';mB.title=X.menu_t||'';mB.setAttribute('data-hdr-menu','1');
var gB=el('button',BTN,'⚙');gB.type='button';gB.title=X.gear_t||'';gB.setAttribute('data-hdr-gear','1');gB.setAttribute('aria-label',X.gear||'Settings');
Object.keys(IT).forEach(function(k){if(IT[k].orig)holder.appendChild(IT[k].orig)});
top.insertBefore(bar,upd||null);top.insertBefore(sp,upd||null);top.insertBefore(mB,upd||null);top.insertBefore(gB,upd||null);top.appendChild(holder);
if(upd)upd.style.marginLeft='0';
function post(){fetch('/header',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Desk':t},body:JSON.stringify({pins:S.pins,order:WIN.slice()})}).then(function(r){if(!r.ok)throw 0}).catch(function(){note(X.err||'')})}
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
panel=el('div','position:absolute;z-index:2000;background:#fff;color:#1A365D;border-radius:12px;box-shadow:0 8px 28px rgba(0,0,0,.28);padding:8px;min-width:290px;max-width:360px;max-height:76vh;overflow:auto;font-size:15px');
panel.setAttribute('data-hdr-panel',btn===gB?'gear':'menu');fill(panel);b.appendChild(panel);
var r=btn.getBoundingClientRect(),w=panel.offsetWidth,l=Math.min(Math.max(8,r.right-w),window.innerWidth-w-8);
panel.style.left=(l+window.pageXOffset)+'px';panel.style.top=(r.bottom+8+window.pageYOffset)+'px'}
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
function fillMenu(p){if(WIN.length){head(p,X.h_win||'');WIN.forEach(function(k){row(p,k,{sort:WIN.length>1})})}
if(NAV.length){head(p,X.h_sec||'');NAV.forEach(function(k){row(p,k)})}
p.appendChild(el('div','font-size:12.5px;color:#717171;padding:8px 10px 4px;border-top:1px solid #eee;margin-top:6px',(X.hint||'').replace('{n}',MAXP)))}
function line(p,a,v){var r=el('div','display:flex;justify-content:space-between;gap:12px;padding:5px 10px;font-size:14px');r.appendChild(el('span','color:#717171',a));r.appendChild(el('b','font-weight:600;text-align:right',v));p.appendChild(r)}
function fillGear(p){head(p,X.h_sys||'');
if(!SYS.length)p.appendChild(el('div','padding:6px 10px;color:#717171;font-size:14px',X.no_sys||''));
['desk','bot'].forEach(function(k){if(IT[k])row(p,k,{stay:true})});
head(p,X.h_state||'');
if(INFO.version)line(p,'FLOKTRON',INFO.version);
line(p,X.s_bot||'Telegram',INFO.bot?(X.s_on||''):(X.s_off||''));
if(upd)line(p,X.s_upd||'',(upd.querySelector('b')||upd).textContent.trim());
head(p,X.h_hdr||'');
var z=el('button','width:100%;text-align:left;background:none;border:0;padding:9px 10px;font:inherit;color:inherit;cursor:pointer;border-radius:8px',X.reset||'↺');z.type='button';z.setAttribute('data-hdr-reset','1');
z.onmouseenter=function(){z.style.background='#f3f3f3'};z.onmouseleave=function(){z.style.background=''};z.onclick=reset;p.appendChild(z)}
mB.onclick=function(){open(mB,fillMenu)};gB.onclick=function(){open(gB,fillGear)};
bars()}
go();
})();"""
