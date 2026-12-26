# -*- coding: utf-8 -*-
"""FLOKTRON · sections.py — sections of the manager's dashboard (docs/DASHBOARD.md, «Sections»).

The blocks of the dashboard are grouped into a few sections shown as tabs: Home, Sites and people, Money and clients,
Mail and channels, Market and news, System, and «Everything» (all blocks on one page, as before).
Nothing is switched off: a block lives in one section; on the desk the manager can
  • 📌 a block — it shows on «Home» too and stays in its own section;
  • ⋯ hide a block — it folds into a line «Hidden: …» at the bottom of its section, one click brings it back;
  • ⋯ move a block to another section, or back.
The choice is kept with the desk layout (data/desk_layout.json: wpins, hidden, sec). «↺ as it was» resets it all.
1.1.26: «✏ Section names» under the page — the company's own words for the sections (up to 24 characters, layout: names).
No AI, no network, only the page itself."""


SECS = ["home", "obj", "fin", "mail", "mon", "sys"]
ICONS = {"home": "🏠", "obj": "🏗", "fin": "💶", "mail": "✉️", "mon": "📡", "sys": "⚙"}
NAMES = {
    "ru": {"home": "Главное", "obj": "Объекты и люди", "fin": "Финансы и клиенты", "mail": "Почта и каналы", "mon": "Рынок и новости", "sys": "Система"},
    "lv": {"home": "Galvenais", "obj": "Objekti un cilvēki", "fin": "Finanses un klienti", "mail": "Pasts un kanāli", "mon": "Tirgus un ziņas", "sys": "Sistēma"},
    "en": {"home": "Home", "obj": "Sites and people", "fin": "Money and clients", "mail": "Mail and channels", "mon": "Market and news", "sys": "System"},
}
MAP = {
    # home: what needs you now
    "att": "home", "cal": "home", "next": "home", "kpis": "home",
    # sites and people: production, the crews, their time and talk
    "svyaz": "obj", "chat": "obj", "nedelya": "obj", "sites": "obj", "ping": "obj", "cameras": "obj", "worktime": "obj", "work": "obj",
    "rays": "obj", "tasks": "obj", "answers": "obj", "voice": "obj",
    # money and clients
    "bills": "fin", "offers": "fin", "prosp": "fin", "connections": "fin", "partners": "fin",
    # mail and channels — the means, not one department's
    "inbox": "mail", "notes": "mail", "stars": "mail", "important": "mail", "mail": "mail", "meetings": "mail",
    # market and news
    "radar": "mon", "chain": "mon", "posts": "mon", "opps": "mon",
    "sys": "sys", "addons": "sys", "dbg": "sys",   # 0.99.56: «🐞 Debuggers»
}
TX = {
    "ru": dict(all="Всё", hide="Скрыть блок", show="вернуть на место", hidden="Скрыто", pin="Показывать и на «Главном»",
               unpin="Убрать с «Главного»", move="Перенести в раздел", back="Вернуть в свой раздел", more="Блок: скрыть, перенести",
               empty="В этом разделе сейчас ничего нет.", wait="Ждёт внимания", wait0="Ничего не ждёт внимания",
               names="Названия разделов", names_t="Свои слова вашей фирмы, до 24 знаков. Оставьте пустым, чтобы не менять.", save="Сохранить", cancel="Отмена"),
    "lv": dict(all="Viss", hide="Paslēpt bloku", show="atgriezt", hidden="Paslēpts", pin="Rādīt arī «Galvenajā»",
               unpin="Noņemt no «Galvenā»", move="Pārnest uz sadaļu", back="Atgriezt savā sadaļā", more="Bloks: paslēpt, pārnest",
               empty="Šajā sadaļā pašlaik nekā nav.", wait="Gaida uzmanību", wait0="Nekas negaida uzmanību",
               names="Sadaļu nosaukumi", names_t="Jūsu uzņēmuma vārdi, līdz 24 zīmēm. Tukšs — kā bija.", save="Saglabāt", cancel="Atcelt"),
    "en": dict(all="Everything", hide="Hide the block", show="bring it back", hidden="Hidden", pin="Show on «Home» too",
               unpin="Remove from «Home»", move="Move to section", back="Back to its own section", more="Block: hide, move",
               empty="Nothing in this section right now.", wait="Waiting for you", wait0="Nothing is waiting for you",
               names="Section names", names_t="Your company's own words, up to 24 characters. Empty — as it was.", save="Save", cancel="Cancel"),
}
BLOCK_NAMES = {"ru": {"kpis": "Цифры дня"}, "lv": {"kpis": "Dienas skaitļi"}, "en": {"kpis": "Today in numbers"}}


def config(lang="en"):
    lang = lang if lang in NAMES else "en"
    return {"secs": [{"id": s, "ic": ICONS[s], "name": NAMES[lang][s]} for s in SECS], "map": MAP, "tx": TX[lang],
            "names": BLOCK_NAMES[lang]}


def clean_layout(d, nmax=60):
    """The layout as the desk keeps it: order, pinned items, pinned blocks, hidden blocks, moved blocks, 1.1.26 own
    names of the sections. Anything else is dropped."""
    ok = lambda xs, n, m: isinstance(xs, list) and len(xs) <= n and all(isinstance(x, str) and 0 < len(x) <= m for x in xs)  # noqa: E731
    order, pins = d.get("order", []), d.get("pins", [])
    wpins, hidden, sec = d.get("wpins", []), d.get("hidden", []), d.get("sec", {})
    if not (ok(order, nmax, 40) and ok(pins, 30, 100) and ok(wpins, nmax, 40) and ok(hidden, nmax, 40)):
        raise ValueError("bad layout")
    if not (isinstance(sec, dict) and len(sec) <= nmax and all(isinstance(k, str) and 0 < len(k) <= 40 and v in SECS for k, v in sec.items())):
        raise ValueError("bad layout")
    out = dict(order=order, pins=pins, wpins=wpins, hidden=hidden, sec=sec)
    names = d.get("names", {})
    if names:
        out["names"] = clean_names(names)
    return out


NAME_MAX = 24


def clean_names(names):
    """1.1.26: the company's own names of the sections — {section: name}, up to 24 characters, one line, no control,
    invisible or direction-turning characters. Only known sections; an empty name means «as it comes»."""
    if not isinstance(names, dict) or len(names) > len(SECS):
        raise ValueError("bad layout")
    out = {}
    for k, v in names.items():
        if k not in SECS or not isinstance(v, str):
            raise ValueError("bad layout")
        v = " ".join(v.split())
        if len(v) > NAME_MAX or any(ord(c) < 32 or ord(c) == 127 or 0x200B <= ord(c) <= 0x200F or 0x202A <= ord(c) <= 0x202E
                                    or 0x2066 <= ord(c) <= 0x2069 or c in "<>" for c in v):
            raise ValueError("bad layout")
        if v:
            out[k] = v
    return out


# the script (plain ES5, no libraries): reads #dash-sections, shares the layout with the desk script
JS = r"""/* Sections of the manager's dashboard: tabs over the same blocks (.grid > .card[data-c]).
   Nothing is switched off: a block lives in one section, 📌 also shows it on «Home», «hide» folds it into a line
   at the bottom of its section (one click brings it back), «Everything» shows all blocks on one page.
   Config: JSON in the element #dash-sections — {secs:[{id,ic,name}],map:{block:section},names:{},tx:{}}
   Layout (shared with the desk / pult script): window.__dashL = {order,pins,wpins,hidden,sec}, window.__dashSave().
   Without them (plain file) the tabs work read-only with the default layout. */
(function(){
var cfg=document.getElementById('dash-sections');if(!cfg)return;
var C;try{C=JSON.parse(cfg.textContent||'{}')}catch(e){return}
var grid=document.querySelector('.grid');if(!grid||!C.secs)return;
var live=!!window.__dashSave,L=window.__dashL||{};L.wpins=L.wpins||[];L.hidden=L.hidden||[];L.sec=L.sec||{};L.names=L.names||{};
/* 1.1.26: the company's own names of the sections (up to 24 characters); empty — the name as it comes */
function sn(s){return L.names[s.id]||s.name}
var T=C.tx||{},HOME=C.secs[0].id,ALL='all',ids=C.secs.map(function(s){return s.id});
function save(){if(live)window.__dashSave()}
function key(c){return c.getAttribute('data-c')}
function cards(){return Array.prototype.slice.call(grid.querySelectorAll(':scope>.card[data-c]')).filter(function(c){return key(c)!=='pins'})}
function secOf(c){var k=key(c),s=L.sec[k]||C.map[k];return ids.indexOf(s)>=0?s:HOME}
function has(a,k){return a.indexOf(k)>=0}
function drop(a,k){var i=a.indexOf(k);if(i>=0)a.splice(i,1)}
function name(c){var n=(C.names||{})[key(c)];if(n)return n;var h=c.querySelector('h3');if(!h)return key(c);h=h.cloneNode(true);
 Array.prototype.forEach.call(h.querySelectorAll('.n,.grip,.wbtn,.sub'),function(x){x.remove()});return h.textContent.replace(/\s+/g,' ').trim()}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
var cur=HOME;try{var m=(location.hash.match(/^#s=(\w+)/)||[])[1]||localStorage.getItem('dash-sec');if(m&&(m===ALL||has(ids,m)))cur=m}catch(e){}
/* the tab row takes the place of the long menu */
var bar=el('div','sectabs');bar.setAttribute('role','tablist');
C.secs.concat([{id:ALL,ic:'▤',name:T.all||'All'}]).forEach(function(s){var b=el('button','sectab');b.type='button';b.setAttribute('data-s',s.id);b.setAttribute('role','tab');
 b.appendChild(el('span','si',s.ic));b.appendChild(el('span','sn',sn(s)));var bd=el('i','bd','');bd.style.display='none';b.appendChild(bd);b.onclick=function(){go(s.id,true)};bar.appendChild(b)});
var nav=document.querySelector('main>nav')||document.querySelector('nav');if(nav)nav.classList.add('sec-off');
var hero=document.querySelector('section.hero'),pins=grid.querySelector(':scope>[data-c="pins"]'),desk=document.querySelector('.desk-bar,.livebar');
grid.parentNode.insertBefore(bar,(hero&&hero.parentNode===grid.parentNode)?hero:grid);
var foot=el('div','sechid');grid.parentNode.insertBefore(foot,grid.nextSibling);
var empty=el('p','secempty',T.empty||'');grid.parentNode.insertBefore(empty,foot);
function vis(c,t){var k=key(c);if(has(L.hidden,k))return false;return t===ALL||secOf(c)===t||(t===HOME&&has(L.wpins,k))}
/* 0.99.36: one rule for every tab — the number counts the lines with a yellow or red dot, on Home also every line of
   «Needs your attention». Under the tabs: the total, the tabs it is made of, and on a tab the very lines that are counted
   (a click leads to the line). The window title and the app icon show the same total. It all moves at once after ✅ ⛔ 💤. */
function counted(sid){var out=[];cards().forEach(function(c){if(secOf(c)!==sid||has(L.hidden,key(c)))return;
 function add(li){if(li&&!li.classList.contains('gone')&&out.every(function(z){return z[0]!==li}))out.push([li,c])}
 Array.prototype.forEach.call(c.querySelectorAll('.dot.bad,.dot.warn'),function(d){add(d.closest('li'))});
 if(key(c)==='att')Array.prototype.forEach.call(c.querySelectorAll('.list > li:not(.empty)'),add)});return out}
var wait=el('div','secwait'),T0=document.title.replace(/^\(\d+\)\s*/,'');bar.parentNode.insertBefore(wait,bar.nextSibling);
function lead(li){var p=li.parentNode;while(p&&p!==document.body){if(p.tagName==='DETAILS')p.open=true;p=p.parentNode}li.scrollIntoView({behavior:'smooth',block:'center'});
 li.classList.add('go-flash');setTimeout(function(){li.classList.remove('go-flash')},2600)}
function badges(){var per={},tot=0;C.secs.forEach(function(s){per[s.id]=counted(s.id);var n=per[s.id].length;tot+=n;
 var b=bar.querySelector('[data-s="'+s.id+'"] .bd');b.textContent=n?String(n):'';b.style.display=n?'':'none'});
 wait.textContent='';wait.classList.toggle('zero',!tot);var top=el('div','sw-top');top.appendChild(el('b',null,tot?'🔔 '+(T.wait||'Waiting')+': '+tot:'🔔 '+(T.wait0||'')));
 C.secs.forEach(function(s){var n=per[s.id].length;if(!n)return;var b=el('button','sw-chip'+(s.id===cur?' on':''),s.ic+' '+sn(s)+' — '+n);b.type='button';b.onclick=function(){go(s.id,true)};top.appendChild(b)});
 wait.appendChild(top);
 var lst=per[cur]||[];if(cur!==HOME&&lst.length){var ol=el('ol');lst.forEach(function(z){var li=el('li'),tb=z[0].querySelector('.t b'),sm=z[0].querySelector('summary');
  li.appendChild(el('b',null,(tb?tb.textContent:z[0].textContent).replace(/\s+/g,' ').trim().slice(0,120)));
  li.appendChild(el('span',null,(sm?' — '+sm.textContent.replace(/\s+/g,' ').trim().slice(0,90):'')+' · '+name(z[1])));li.onclick=function(){lead(z[0])};ol.appendChild(li)});wait.appendChild(ol)}
 var t=(tot?'('+tot+') ':'')+T0;if(document.title!==t)document.title=t;
 try{if(navigator.setAppBadge){if(tot)navigator.setAppBadge(tot).catch(function(){});else navigator.clearAppBadge().catch(function(){})}}catch(x){}}
function apply(){var shown=0;cards().forEach(function(c){var v=vis(c,cur);c.classList.toggle('sec-off',!v);if(v)shown++;c.classList.toggle('wpinned',has(L.wpins,key(c))&&secOf(c)!==HOME);
  var p=c.querySelector('.wpin');if(p){var on=has(L.wpins,key(c));p.classList.toggle('on',on);p.title=on?(T.unpin||''):(T.pin||'')}});
 if(pins)pins.classList.toggle('sec-off',!(cur===HOME||cur===ALL));if(hero)hero.classList.toggle('sec-off',!(cur===HOME||cur===ALL));
 Array.prototype.forEach.call(bar.querySelectorAll('.sectab'),function(b){var on=b.getAttribute('data-s')===cur;b.classList.toggle('on',on);b.setAttribute('aria-selected',on?'true':'false')});
 empty.style.display=shown?'none':'';
 foot.textContent='';var hid=cards().filter(function(c){return has(L.hidden,key(c))&&(cur===ALL||secOf(c)===cur)});
 if(hid.length){foot.appendChild(el('span',null,(T.hidden||'Hidden')+': '));hid.forEach(function(c,i){var a=el('a',null,name(c));a.title=T.show||'';
  a.onclick=function(){drop(L.hidden,key(c));apply();save()};if(i)foot.appendChild(document.createTextNode(' · '));foot.appendChild(a)})}
 foot.style.display=hid.length?'':'none';badges()}
function go(s,user){cur=s;try{localStorage.setItem('dash-sec',s)}catch(e){}
 if(user&&history.replaceState)history.replaceState(null,'','#s='+s);apply();if(user)bar.scrollIntoView({block:'nearest'})}
/* a link to a block (#bills, #cal …) opens its section first */
function follow(id){var c=document.getElementById(id);if(!c)return false;var card=c.closest?c.closest('.card[data-c]'):null;if(!card||key(card)==='pins')return false;
 if(!vis(card,cur))go(has(L.hidden,key(card))?ALL:(has(L.wpins,key(card))&&cur===HOME?HOME:secOf(card)),false);
 if(has(L.hidden,key(card))){drop(L.hidden,key(card));apply();save()}setTimeout(function(){card.scrollIntoView({behavior:'smooth',block:'start'})},30);return true}
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href^="#"]');if(!a)return;var id=a.getAttribute('href').slice(1);
 if(/^s=/.test(id)){e.preventDefault();go(id.slice(2),true);return}if(follow(id))e.preventDefault()});
/* the block's own buttons — only on the desk (they are saved there) */
var menu=null;function closeMenu(){if(menu){menu.remove();menu=null}}
document.addEventListener('click',function(e){if(menu&&!menu.contains(e.target)&&!(e.target.closest&&e.target.closest('.wmore')))closeMenu()});
document.addEventListener('keydown',function(e){if(e.key==='Escape')closeMenu()});
if(live)cards().forEach(function(c){var h=c.querySelector('h3');var w=el('span','wbtn');var k=key(c);
 if((C.map[k]||HOME)!==HOME||L.sec[k]){var p=el('button','wpin','📌');p.type='button';p.onclick=function(e){e.stopPropagation();if(has(L.wpins,k))drop(L.wpins,k);else L.wpins.push(k);apply();save()};w.appendChild(p)}
 var mo=el('button','wmore','⋯');mo.type='button';mo.title=T.more||'';w.appendChild(mo);
 mo.onclick=function(e){e.stopPropagation();if(menu){var was=menu.k;closeMenu();if(was===k)return}menu=el('div','wmenu');menu.k=k;
  function item(t,f){var b=el('button',null,t);b.type='button';b.onclick=function(){f();closeMenu();apply();save()};menu.appendChild(b)}
  item('🙈 '+(T.hide||'Hide'),function(){L.hidden.push(k);drop(L.wpins,k)});
  if(secOf(c)!==HOME)item((has(L.wpins,k)?'📍 '+(T.unpin||''):'📌 '+(T.pin||'')),function(){if(has(L.wpins,k))drop(L.wpins,k);else L.wpins.push(k)});
  menu.appendChild(el('div','wml',(T.move||'Move to')+':'));
  C.secs.forEach(function(s){if(s.id===secOf(c))return;item(s.ic+' '+sn(s),function(){if(s.id===(C.map[k]||HOME))delete L.sec[k];else L.sec[k]=s.id;drop(L.wpins,k)})});
  if(L.sec[k])item('↩ '+(T.back||'Back'),function(){delete L.sec[k]});
  document.body.appendChild(menu);var r=mo.getBoundingClientRect();menu.style.top=(window.scrollY+r.bottom+4)+'px';
  menu.style.left=Math.max(8,Math.min(window.scrollX+r.right-menu.offsetWidth,window.scrollX+document.documentElement.clientWidth-menu.offsetWidth-8))+'px'};
 if(h)h.appendChild(w);else{w.classList.add('float');c.insertBefore(w,c.firstChild)}});
/* 1.1.26: «✏ Section names» — the manager names the sections in the company's own words; kept with the layout */
if(live){var nb=el('button','secnm','✏ '+(T.names||''));nb.type='button';grid.parentNode.insertBefore(nb,foot.nextSibling);
 nb.onclick=function(){if(document.querySelector('.secnmp'))return;var p=el('div','secnmp'),ins={};p.appendChild(el('b',null,T.names||''));p.appendChild(el('div','sw-sub',T.names_t||''));
  C.secs.forEach(function(s){var r=el('label');r.appendChild(el('span',null,s.ic+' '+s.name));var i=el('input');i.type='text';i.maxLength=24;i.value=L.names[s.id]||'';i.placeholder=s.name;ins[s.id]=i;r.appendChild(i);p.appendChild(r)});
  var ok=el('button',null,T.save||'OK'),no=el('button',null,T.cancel||'✕');ok.type=no.type='button';
  ok.onclick=function(){var n={};C.secs.forEach(function(s){var v=ins[s.id].value.replace(/\s+/g,' ').trim().replace(/[<>]/g,'');if(v&&v!==s.name)n[s.id]=v.slice(0,24)});L.names=n;
   C.secs.forEach(function(s){var x=bar.querySelector('[data-s="'+s.id+'"] .sn');if(x)x.textContent=sn(s)});p.remove();apply();save()};
  no.onclick=function(){p.remove()};var f=el('div','secnmb');f.appendChild(ok);f.appendChild(no);p.appendChild(f);nb.parentNode.insertBefore(p,nb.nextSibling);
  var i0=ins[cur]||ins[HOME];if(i0)i0.focus()}}
/* ✅ / ⛔ change the counts */
var bt=0;new MutationObserver(function(){if(!bt)bt=setTimeout(function(){bt=0;badges()},120)}).observe(grid,{childList:true,subtree:true});
/* 0.99.85: a device signal sets the app icon number at the moment it is sent — the open panel puts the current number back every 30 s */
setInterval(badges,30000);
window.addEventListener('hashchange',function(){var id=location.hash.slice(1);if(/^s=/.test(id))go(id.slice(2),false);else follow(id)});
document.body.classList.add('has-sections');apply();
var h0=location.hash.slice(1);if(h0&&!/^s=/.test(h0))follow(h0);
})();
"""

CSS = """
/* sections: tiles over the blocks */
h3 .n~.wbtn{margin-left:4px}
.sec-off{display:none!important}
.sectabs{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;margin:0 0 14px;padding:2px;position:sticky;top:0;z-index:5}
.sectabs::-webkit-scrollbar{display:none}
.sectab{flex:none;display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:var(--card);color:inherit;border-radius:12px;padding:8px 12px;font:600 14px/1.1 inherit;font-family:inherit;cursor:pointer;white-space:nowrap;box-shadow:0 1px 3px rgba(16,32,64,.12)}
.sectab:hover{border-color:var(--acc,#7c3aed)}.sectab.on{background:#7c3aed;border-color:var(--acc,#7c3aed);color:#fff}
.sectab .bd{font-style:normal;font-size:11.5px;font-weight:700;min-width:18px;padding:2px 6px;border-radius:9px;background:#d69e2e;color:#14213a;text-align:center}
.sectab.on .bd{background:#fff;color:#6d28d9}
@media (prefers-color-scheme:dark){.sectab.on{background:#6d28d9;border-color:#6d28d9}}
.sechid{font-size:12.5px;color:var(--mut);margin:12px 2px 0}.sechid a{color:var(--acc,#7c3aed);cursor:pointer;text-decoration:underline}
.secempty{color:var(--mut);font-size:14px;margin:8px 2px}
.secwait{margin:0 0 14px;padding:10px 14px;border:1px solid var(--line);border-radius:14px;background:var(--card);font-size:14px}.secwait.zero{opacity:.75}
.sw-top{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.sw-top b{font-size:15px}
.sw-chip{border:1px solid var(--line);border-radius:999px;padding:3px 10px;background:transparent;color:inherit;cursor:pointer;font:inherit;font-size:13px}
.sw-chip:hover{border-color:var(--acc,#7c3aed);color:var(--acc,#7c3aed)}.sw-chip.on{background:#7c3aed;border-color:var(--acc,#7c3aed);color:#fff}
.sw-sub{color:var(--mut);font-size:12.5px;margin-top:6px}.secwait ol{margin:8px 0 0;padding:0 0 0 22px}.secwait ol li{padding:3px 0;cursor:pointer}.secwait ol li:hover b{color:var(--acc,#7c3aed)}.secwait ol li span{color:var(--mut);font-size:12.5px}
.wbtn{margin-left:auto;display:inline-flex;gap:2px;flex:none;padding-left:8px}.wbtn.float{float:right;position:relative;z-index:2}
.card>h3{display:flex;align-items:center;gap:6px}
.wbtn button{border:0;background:none;font-size:14px;line-height:1;padding:4px 6px;border-radius:8px;cursor:pointer;color:var(--mut);opacity:.45}
.wbtn button:hover,.wbtn .wpin.on{opacity:1;background:var(--bg)}
.card.wpinned{box-shadow:inset 3px 0 0 #8B5CF6}
.wmenu{position:absolute;z-index:50;background:var(--card);border:1px solid var(--line);border-radius:12px;box-shadow:0 10px 30px rgba(0,0,0,.18);padding:6px;min-width:220px;display:flex;flex-direction:column}
.wmenu button{border:0;background:none;text-align:left;padding:8px 10px;border-radius:8px;font-family:inherit;font-size:14px;color:inherit;cursor:pointer}.wmenu button:hover{background:var(--bg)}
.wml{font-size:11.5px;color:var(--mut);padding:8px 10px 2px;border-top:1px solid var(--line);margin-top:4px}
/* 1.0: the sections are tiles — the mark on top, the name under it, the number that waits in the corner (as on the phone) */
.sectabs{display:grid;grid-template-columns:repeat(auto-fit,minmax(112px,1fr));gap:8px;overflow:visible;background:var(--bg);border-radius:14px}
.sectab{position:relative;flex-direction:column;justify-content:center;gap:5px;min-height:66px;padding:10px 8px;white-space:normal;text-align:center;line-height:1.2}
.sectab .si{font-size:21px;line-height:1}
.sectab .bd{position:absolute;top:6px;right:8px;font-size:13px;min-width:22px;padding:3px 7px;border-radius:11px}
/* 1.1.26: own names of the sections */
.secnm{border:0;background:none;color:var(--mut);font:inherit;font-size:12.5px;cursor:pointer;margin:10px 2px 0;padding:0}.secnm:hover{color:var(--acc,#7c3aed)}
.secnmp{margin:8px 0;padding:12px 14px;border:1px solid var(--line);border-radius:14px;background:var(--card);max-width:520px;display:flex;flex-direction:column;gap:8px;font-size:14px}
.secnmp label{display:flex;align-items:center;gap:10px}.secnmp label span{flex:0 0 46%;color:var(--mut)}.secnmp input{flex:1;padding:7px 9px;border:1px solid var(--line);border-radius:8px;font:inherit;background:var(--bg);color:inherit}
.secnmb{display:flex;gap:8px}.secnmb button{border:1px solid var(--line);border-radius:8px;padding:7px 14px;background:var(--bg);color:inherit;font:inherit;cursor:pointer}.secnmb button:first-child{background:#1A365D;color:#fff;border-color:#1A365D}
@media (max-width:700px){.sectabs{position:static;grid-template-columns:repeat(3,1fr)}.sectab{min-height:58px;font-size:13.5px}}
"""


def page_bits(lang="en"):
    """The config element + the script, to put before </body> (after the desk script)."""
    import json
    c = json.dumps(config(lang), ensure_ascii=False).replace("<", "\\u003c")
    return f'<script id="dash-sections" type="application/json">{c}</script>'
