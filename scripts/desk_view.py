# -*- coding: utf-8 -*-
"""How the desk looks and keeps itself fresh (0.99.57) — scripts/desk.py serves it as /view.js.

  • 🌓 as the computer → ☀️ light → 🌙 dark: a button at the bottom left; the choice stays in this browser.
    The page's own dark rules are switched on or off — nothing else changes.
  • «▸ Collapse all / ▾ Expand all» and ▾ / ▸ on the title of every block: a collapsed block is only its title, so a
    long block is easy to drag. Long lists show their first lines and «▸ Show all · N».
  • 📌 a pinned line leads to its place: a click opens the block's section, unfolds it and lights the line up.
  • New things appear by themselves: once a minute, when nobody has touched the page for a while, the desk asks for the
    page again; only if a list changed is it shown again, at the same place, with the new lines lit up.
  • «📍 People on sites»: who is on shift on each site, check boxes, «🔴 Urgent», the place request and the report of the
    site — the same block as on the phone (scripts/place_page.py), sent with the desk's token.

Everything works on this computer only (127.0.0.1 and the desk token, like every other press of the desk)."""
import json
import re
import sys
from html import escape

TX = {
    "en": dict(th_auto="🌓 As the computer", th_light="☀️ Light", th_dark="🌙 Dark", th_t="Theme of the desk: as the computer, light or dark",
               c_all="▸ Collapse all", e_all="▾ Expand all", c_one="Collapse or expand the block", more="▸ Show all · {n}", less="▴ Show less",
               jump="Go to its place", p_head="📍 People on sites — where are they?"),
    "ru": dict(th_auto="🌓 Как в системе", th_light="☀️ Светлая", th_dark="🌙 Тёмная", th_t="Тема пульта: как в системе, светлая или тёмная",
               c_all="▸ Свернуть все", e_all="▾ Развернуть все", c_one="Свернуть или развернуть блок", more="▸ Показать все · {n}", less="▴ Свернуть список",
               jump="Перейти к месту", p_head="📍 Люди на объектах — кто где?"),
    "lv": dict(th_auto="🌓 Kā sistēmā", th_light="☀️ Gaišā", th_dark="🌙 Tumšā", th_t="Pults tēma: kā sistēmā, gaišā vai tumšā",
               c_all="▸ Sakļaut visus", e_all="▾ Izvērst visus", c_one="Sakļaut vai izvērst bloku", more="▸ Rādīt visu · {n}", less="▴ Rādīt mazāk",
               jump="Iet uz vietu", p_head="📍 Cilvēki objektos — kur kurš?"),
}

CSS = (".dv-th{position:fixed;left:12px;bottom:12px;z-index:60;border:1px solid var(--line,#ddd);border-radius:999px;padding:8px 14px;"
       "background:var(--card,#fff);color:var(--ink,#1A365D);font:inherit;font-size:14px;cursor:pointer;box-shadow:0 1px 4px rgba(0,0,0,.2)}"
       ".dv-ca{margin-left:12px;cursor:pointer;text-decoration:underline}"
       ".dv-tg{margin-left:8px;border:0;background:none;color:inherit;font:inherit;cursor:pointer;opacity:.7;padding:0 4px}"
       ".grid>.dv-cc>:not(h3){display:none!important}.grid>.dv-cc{padding-bottom:6px}"
       ".dv-long:not(.dv-open)>li:nth-child(n+6){display:none}"
       ".dv-more{border:0;background:none;color:#6d28d9;font:inherit;font-weight:600;cursor:pointer;padding:6px 0}"
       "[data-c=pins] .list>li{cursor:pointer}.pjump{display:block;font-size:12px;color:var(--mut,#717171);margin-top:2px}"
       "@keyframes dvin{from{background:rgba(139,92,246,.28)}to{background:transparent}}.dv-new{animation:dvin 3s ease-out}.desk-btns button{color:inherit}.desk-bar a,.dv-ca{color:#6d28d9}"
       "@media (prefers-color-scheme:dark){.desk-bar a,.dv-ca,.dv-more,.dj-list a{color:#b4a0fb}.nt-b.pri,.nt-b.on,.nt-tag.on{background:#6d28d9;border-color:#6d28d9}}")

JS = r"""(function(){var b=document.body,t=b.getAttribute('data-desk');if(!t)return;
var X=JSON.parse((document.getElementById('view-tx')||{}).textContent||'{}');
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt)e.textContent=txt;return e}
function A(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s))}
function ls(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}}
/* theme: the page's own «dark» rules — on always, off always, or as the computer */
var TH=['auto','light','dark'],th=ls('fkDeskTheme')||'auto';if(TH.indexOf(th)<0)th='auto';
function rules(f){A('style').forEach(function(s){var sh=s.sheet;if(!sh)return;try{Array.prototype.forEach.call(sh.cssRules,function(r){
 if(r.media&&r.type===4){if(r.__o===undefined)r.__o=r.media.mediaText;if(/prefers-color-scheme:\s*dark/.test(r.__o))f(r)}})}catch(e){}})}
function theme(){rules(function(r){r.media.mediaText=th==='dark'?'all':th==='light'?'not all':r.__o});
 document.documentElement.style.colorScheme=th==='auto'?'':th;tb.textContent=X['th_'+th]||th}
var tb=el('button','dv-th');tb.type='button';tb.title=X.th_t||'';tb.onclick=function(){th=TH[(TH.indexOf(th)+1)%3];ls('fkDeskTheme',th);theme()};
document.body.appendChild(tb);theme();
/* collapse: every block by its title, all at once from the bar */
var grid=document.querySelector('.grid');if(!grid)return;var CC={};try{CC=JSON.parse(ls('fkDeskColl')||'{}')||{}}catch(e){}
function key(c){return c.getAttribute('data-c')}
function setc(c,on){c.classList.toggle('dv-cc',on);var g=c.querySelector(':scope > h3 > .dv-tg');if(g)g.textContent=on?'▸':'▾';if(on)CC[key(c)]=1;else delete CC[key(c)]}
function keep(){ls('fkDeskColl',JSON.stringify(CC))}
A('.grid > [data-c]').forEach(function(c){var h=c.querySelector(':scope > h3');if(!h)return;var g=el('button','dv-tg','▾');g.type='button';g.title=X.c_one||'';
 g.onmousedown=function(e){e.stopPropagation()};g.onclick=function(e){e.stopPropagation();setc(c,!c.classList.contains('dv-cc'));keep()};h.appendChild(g);if(CC[key(c)])setc(c,true)});
var bar=document.querySelector('.desk-bar');if(bar){[[X.c_all,true],[X.e_all,false]].forEach(function(o){var a=el('a','dv-ca',o[0]);a.onclick=function(){
 A('.grid > [data-c]').forEach(function(c){if(c.offsetParent!==null&&c.querySelector(':scope > h3'))setc(c,o[1])});keep()};bar.appendChild(a)})}
/* long lists: the first lines and «Show all» */
var OP={};try{OP=JSON.parse(ls('fkDeskOpen')||'{}')||{}}catch(e){}
function longs(){A('.grid > [data-c]:not([data-c="pins"]):not([data-c="att"]) .list').forEach(function(u){if(u.closest('details'))return;
 var n=A(':scope > li',u).length,c=key(u.closest('[data-c]')),m=u.nextElementSibling&&u.nextElementSibling.classList.contains('dv-more')?u.nextElementSibling:null;
 if(n<=6){u.classList.remove('dv-long');if(m)m.remove();return}u.classList.add('dv-long');u.classList.toggle('dv-open',!!OP[c]);
 if(!m){m=el('button','dv-more');m.type='button';m.onclick=function(){if(OP[c])delete OP[c];else OP[c]=1;ls('fkDeskOpen',JSON.stringify(OP));longs()};u.parentNode.insertBefore(m,u.nextSibling)}
 m.textContent=OP[c]?X.less:(X.more||'').replace('{n}',n)})}
longs();
/* 📌 a pinned line leads to its place */
function unfold(e){var c=e.closest&&e.closest('.grid > [data-c]');if(c&&c.classList.contains('dv-cc')){setc(c,false);keep()}var u=e.closest&&e.closest('.dv-long');if(u)u.classList.add('dv-open');
 for(var d=e.parentNode;d&&d!==document;d=d.parentNode)if(d.tagName==='DETAILS')d.open=true}
window.addEventListener('hashchange',function(){var e=document.getElementById(location.hash.slice(1));if(e)unfold(e)});
function src(li){var k=li.getAttribute('data-src');var hit=null;A('.grid > [data-c]:not([data-c="pins"]) .list > li').forEach(function(x){if(hit)return;
 var xk=x.getAttribute('data-k'),xb=x.querySelector('.t b');if((xk&&xk===k)||(!xk||xk.indexOf('row:')===0)&&xb&&('x:'+xb.textContent.trim().slice(0,90))===k)hit=x});return hit}
function head(c){var h=c&&c.querySelector(':scope > h3');return h&&h.firstChild?String(h.firstChild.textContent).trim().slice(0,40):''}
function marks(){A('[data-c="pins"] .list > li').forEach(function(li){if(li.querySelector('.pjump'))return;var s=src(li);if(!s)return;
 li.appendChild(el('span','pjump','↗ '+head(s.closest('[data-c]'))));li.title=X.jump||''})}
document.addEventListener('click',function(e){var li=e.target.closest&&e.target.closest('[data-c="pins"] .list > li');if(!li||e.target.closest('a,button,input,summary,label,select'))return;
 var s=src(li);if(!s)return;if(!s.id)s.id='pj-'+Math.random().toString(36).slice(2,9);unfold(s);
 if(location.hash==='#'+s.id)history.replaceState(null,'',location.pathname+location.search);location.hash=s.id;
 setTimeout(function(){s.scrollIntoView({behavior:'smooth',block:'center'});s.classList.remove('go-flash');void s.offsetWidth;s.classList.add('go-flash')},280)});
var pu=document.querySelector('[data-c="pins"] .list');if(pu&&window.MutationObserver)new MutationObserver(marks).observe(pu,{childList:true});marks();
/* people on sites — the same block as on the phone */
var pc=document.getElementById('ping');function pbind(){if(pc&&window.fkPing)window.fkPing(pc,'/sites/ask',{'X-Floktron-Desk':t},function(){setTimeout(pfresh,2500)})}
function ptouched(){return pc&&(pc.contains(document.activeElement)||A('.pgc:checked,.pgu:checked,.pgall:checked',pc).length||A('.pgq',pc).some(function(q){return q.value}))}
function pfresh(){if(!pc||ptouched())return;fetch('/sites/ping',{headers:{'X-Floktron-Desk':t},cache:'no-store'}).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){
 if(!d.ok||ptouched())return;var op={};A('.pgo[open]',pc).forEach(function(o){op[o.getAttribute('data-sid')]=1});var box=pc.querySelector('.dvp');if(!box)return;
 var n=new DOMParser().parseFromString('<div>'+d.html+'</div>','text/html').body.firstChild;box.textContent='';while(n.firstChild)box.appendChild(n.firstChild);
 A('.pgo',box).forEach(function(o){if(op[o.getAttribute('data-sid')])o.open=true});pbind()}).catch(function(){})}
pbind();
/* new things appear by themselves: the lists of the page are compared once a minute when the page is quiet */
var last=Date.now();['mousedown','keydown','wheel','touchstart','scroll'].forEach(function(ev){window.addEventListener(ev,function(){last=Date.now()},{passive:true})});
function sig(doc){var o={};A('.grid > [data-c]',doc).forEach(function(c){var k=key(c);if(k==='pins'||k==='ping')return;
 var s=A('.list > li',c).map(function(li){return li.textContent.replace(/\s+/g,' ').trim()}).join('\n');if(s)o[k]=s});return JSON.stringify(o)}
function lines(){var o=[];A('.grid > [data-c]:not([data-c="pins"]) .list > li').forEach(function(li){var b=li.querySelector('.t b');if(b)o.push(b.textContent.trim().slice(0,90))});return o}
try{var was=JSON.parse(sessionStorage.getItem('fkDeskSeen')||'null');sessionStorage.removeItem('fkDeskSeen');if(was){var W={};was.l.forEach(function(x){W[x]=1});
 A('.grid > [data-c]:not([data-c="pins"]) .list > li').forEach(function(li){var b=li.querySelector('.t b');if(b&&!W[b.textContent.trim().slice(0,90)])li.classList.add('dv-new')});
 setTimeout(function(){window.scrollTo(0,was.y||0)},60)}}catch(e){}
var base=null;function get(){return fetch(location.pathname,{cache:'no-store'}).then(function(r){if(!r.ok)throw 0;return r.text()}).then(function(h){return sig(new DOMParser().parseFromString(h,'text/html'))})}
function busy(){var a=document.activeElement;return Date.now()-last<15000||(a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))||a&&a.isContentEditable||
 document.querySelector('.dj-win,.desk-zmenu,.desk-toast,dialog[open],[class$="-win"],[class*="-win "]')||String(window.getSelection?window.getSelection():'').length||ptouched()}
setTimeout(function(){get().then(function(s){base=s}).catch(function(){})},4000);
setInterval(function(){if(document.hidden)return;pfresh();if(base===null||busy())return;get().then(function(s){if(s===base||busy())return;
 try{sessionStorage.setItem('fkDeskSeen',JSON.stringify({y:window.scrollY,l:lines()}))}catch(e){}location.reload()}).catch(function(){})},60000)})();"""


def manager(cfg):
    """The manager on the page (channels.people with manager: true) — the place requests go in their name."""
    try:
        import channels as C
        if not C.enabled(cfg):
            return None
        P = C.people(cfg)
        for pid, u in P.items():
            if u.get("manager") and u.get("key"):
                return dict(u, id=pid) if "id" not in u else u
    except Exception as e:  # noqa: BLE001 — without channels the desk has no block
        print(f"desk_view: manager — {str(e)[:80]}", file=sys.stderr)
    return None


def ping_inner(cfg):
    """The sites the manager may ask about: one block per site (closed), one search when there are more than 5 people."""
    try:
        import place_page as PP
        import sites as ST
        import team_chat as TC
        u = manager(cfg)
        if not u or not PP.pcfg(cfg) or not ST.enabled(cfg) or not PP.can_request(cfg, u):
            return ""
        P = TC.people(cfg)
        out, n = [], 0
        for s in ST.sites(cfg):
            if not ST.can_view(cfg, u["id"], s, P):
                continue
            pp = ST.site_people(cfg, s, P)
            h = PP.ping_html(cfg, u, s, pp, card=False, search=False)
            if h:
                out.append(h)
                n += len(pp)
        if not out:
            return ""
        T = PP.TEXT[PP.lang(cfg)]
        q = f'<input class="pgq" type="search" placeholder="{escape(T["sp_q"], True)}" autocomplete="off">' if n > 5 else ""
        return q + "".join(out)
    except Exception as e:  # noqa: BLE001 — the desk is shown without the block
        print(f"desk_view: people on sites — {str(e)[:80]}", file=sys.stderr)
        return ""


def page_bits(h, cfg, lang):
    """The dashboard page with the view layer: the texts, the block «📍 People on sites» (before «Sites»), the styles."""
    tx = TX.get(lang, TX["en"])
    inner = ping_inner(cfg) if cfg is not None else ""
    if inner:
        import place_page as PP
        card = f'<div data-c="ping" class="card w12" id="ping"><h3>{escape(tx["p_head"])}</h3><div class="dvp">{inner}</div></div>'
        m = re.search(r'<div data-c="(sites|work|rays)"', h)
        if m:
            h = h[:m.start()] + card + h[m.start():]
        h = h.replace("</head>", PP.PING_CSS + "</head>", 1)
        h = h.replace("</main>", '</main><script src="/ping.js"></script>', 1)
    h = h.replace("</head>", f"<style>{CSS}</style></head>", 1)
    h = h.replace('<meta http-equiv="refresh" content="900">', '<meta http-equiv="refresh" content="3600">', 1)   # the page keeps itself fresh
    tj = json.dumps(tx, ensure_ascii=False).replace("<", "\\u003c")
    tail = f'<script id="view-tx" type="application/json">{tj}</script><script src="/view.js"></script>'
    return h.replace("</body>", tail + "</body>", 1) if "</body>" in h else h + tail


def get_ping(cfg):
    return 200, {"ok": True, "html": ping_inner(cfg)}


def body(raw):
    if len(raw) > 300:
        return None
    try:
        d = json.loads(raw.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(d, dict) or not re.match(r"^[\w\-.@]{1,40}$", str(d.get("who") or "")):
        return None
    sid = d.get("sid")
    if sid is not None and not re.match(r"^\d{1,9}$", str(sid)):
        return None
    return {"who": str(d["who"]), "urgent": bool(d.get("urgent")), "sid": int(sid) if sid is not None else None}


def post_ask(cfg, raw):
    """«📍 Ask» from the desk — the same request as on the phone, in the manager's name."""
    d = body(raw)
    if d is None:
        return 400, {"ok": False, "err": "bad request"}
    u = manager(cfg)
    if not u:
        return 403, {"ok": False, "err": "no manager"}
    import place_page as PP
    return PP.handle(cfg, u, "/m/place/ask", d)
