# -*- coding: utf-8 -*-
"""FLOKTRON · desk.py — the dashboard you can act on, on the office computer (docs/DASHBOARD.md, «The desk»).

    python3 scripts/desk.py [--config config/config.yaml] [--port 8765] [--open]
    python3 scripts/desk.py --install     # start with the computer (macOS launchd / Windows Startup / Linux autostart)
    python3 scripts/desk.py --remove      # stop starting with the computer

The dashboard file (data/dashboard.html) stays what it was: read-only, no script, sends nothing. The desk is a tiny
server ONLY on this computer — http://127.0.0.1:8765 (not the network, not the phone) — that shows the same page with:
  • ✅ done / ⛔ not needed on open tasks and on mail that waits for you — the item leaves at once, «undo» for a while;
    0.99.30: it stays gone — every time the desk serves the page it reads the presses again, so a reload of the page or
    a restart of the desk between two dashboard runs no longer brings a decided item back (the sources are not touched);
    the press is the same line in data/task_actions.jsonl as a Telegram button (by «desk»), the sheets follow on the
    next run (tasks_tidy.py → Tasks, mail_watch.py → Mail);
  • your own order of the blocks (drag a block by its title) and 📌 pinned items in a block on top — kept in
    data/desk_layout.json, «↺ as it was» puts it back;
  • 0.61: sections as tabs (scripts/sections.py) — Home, Sites and people, Money and clients, Mail and channels,
    Market and news, System, Everything; 📌 on a block shows it on Home too, ⋯ hides it (a line at the bottom of the
    section brings it back) or moves it to another section. Nothing is switched off;
  • 0.62: the «Notes» block (scripts/notes.py) — paste text, draft letters, #tags, search, archive; the texts are in
    data/notes/, never in the dashboard file, and come only with the token (GET/POST /notes);
  • 0.65: «👥 Team» in the header (scripts/team.py) — the people, «➕ Add a person», change details, a one-time bot
    invite and a ready message with both links, a new link, take a person out (GET/POST /team, only with the token);
  • 0.68.3: «🔄 Restart the bot» (when the bot runs on this computer, data/bot.pid) and «🔄 Restart the desk»;
  • 0.69: the header in groups (scripts/header.py) — pinned buttons on the left, «☰ Sections» and «⚙» on the right;
    the restarts live in «⚙»; kept in data/desk_header.json (POST /header, only with the token);
  • 0.71: your own buttons and groups in the header («⚙ → My buttons and groups») — a button is a name and an https://
    address, nothing else; the desk checks the address before it is written and never runs anything for such a button;
  • the FLOKTRON mark for the browser tab and for «Add to Dock» / «Install app» in the browser.
Protection: listens on 127.0.0.1 only; takes only Host 127.0.0.1 / localhost; a press needs the token that is inside
the page (another web site in your browser cannot read it, data/.desk_token, owner-only); only two kinds of presses
(task, mail) and two small files are written, plus one request file «restart the bot» (0.68.3; the bot decides, the desk
never stops a process); the base is not touched. Texts of tasks and letters are data, not commands.
No AI, no network, nothing leaves the computer."""
import argparse
import datetime
import hmac
import json
import os
import re
import secrets
import sys
import threading
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)
import sections  # noqa: E402  (0.61: tabs over the blocks)
import notes  # noqa: E402  (0.62: the «Notes» block)
import page_guide  # noqa: E402  («📖 Guide» at the bottom of the desk)
import team  # noqa: E402  (0.65: «👥 Team»)
import update_check  # noqa: E402  (only local_version — the desk asks nothing from the network)
import restore_point  # noqa: E402  (0.76: «⚙ → ↩ As it was» — saved points of the settings)
import desk_view  # noqa: E402  (0.99.57: theme, collapsing, live lists, people on sites)
import header  # noqa: E402  (0.69: the header in groups — pinned, «☰ Sections», «⚙»)
import meeting_notes  # noqa: E402  (0.73: «🎙 Meetings» — notes after online meetings)
import debug_desk  # noqa: E402  (0.99.56: «🐞 Debuggers» — what the debuggers sent the bot)
import debugger_terms  # noqa: E402  (1.1.30: a debugger's access ends soon — the strip on top)
import dept_desk  # noqa: E402  (0.99.61: «🗂 Departments» — what the people of departments sent the bot)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
BRAND = os.path.join(ROOT, "assets", "brand")
VERSION = update_check.local_version(ROOT) or "?"      # 0.77: one source — the first entry of CHANGELOG.md
PORT = 8765
KINDS = ("task", "mail", "inv", "upd", "row", "son")   # 0.58: inv — an invoice on hold: ✅ expected / ⛔ not ordered (tasks_tidy.py applies it)
#                                           0.63: upd — the update line on top: ✕ hides «new version», «remind tomorrow» on a security one
#                                           0.99.36: row — any line of a list block (✅ used / ⛔ not needed: it only leaves the page);
#                                           son — «💤 later»: son:<kind>.<key> with «until», the line comes back by itself that day
KEY_RX = re.compile(r"^[\w\-.]{1,60}$")
SON_RX = re.compile(r"^[a-z]{2,6}\.[\w\-.]{1,60}$")
SON_KINDS = ("task", "mail", "inv", "row")
SON_MAX_DAYS = 60
LOCK = threading.Lock()
ICONS = {"favicon.svg": "image/svg+xml", "floktron-512.png": "image/png", "apple-touch-icon.png": "image/png"}
LIVE_CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; connect-src 'self'; img-src 'self' data: blob:; "
            "media-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'")

TX = {
    "en": dict(reset="↺ as it was", pins="Pinned",
               pins_sub="what you keep in sight — always on top", done="done", no="not needed", undo="undo", pin="pin on top",
               unpin="unpin", unpin_all="✕ unpin all?", err="not saved: the desk is not available", j_btn="📅 Day journal", j_none="Nothing was decided that day.", j_y="✅ Done", j_n="⛔ Not needed", j_s="💤 Put off", j_until="until", j_back="↩ bring back", j_err="The desk did not answer.", later="later — it comes back by itself", l1="tomorrow", l3="in 3 days", l7="in a week", t_done="✅ Done — removed from the dashboard.", t_no="⛔ Not needed — removed from the dashboard.", t_later="💤 Put off until", all_done="✅ All decided", u_hide="hide until the next version", u_later="remind tomorrow", bot="🔄 Restart the bot", bot_q="Restart the Telegram bot? It is back in about a minute and reads config.yaml again.", bot_ok="⏳ Restarting ~1 min", desk="🔄 Restart the desk", desk_q="Restart the desk? The page reloads by itself in about 10–30 seconds.", desk_ok="⏳ Desk ~30 s"),
    "ru": dict(reset="↺ как было",
               pins="Закреплено", pins_sub="важное для вас — всегда сверху", done="решено", no="не нужно", undo="отменить",
               pin="закрепить наверху", unpin="открепить", unpin_all="✕ открепить всё?", err="не сохранено: пульт недоступен", j_btn="📅 Журнал дня", j_none="В этот день ничего не решали.", j_y="✅ Решено", j_n="⛔ Не нужно", j_s="💤 Отложено", j_until="до", j_back="↩ вернуть", j_err="Пульт не ответил.", later="отложить — вернётся само", l1="завтра", l3="через 3 дня", l7="через неделю", t_done="✅ Решено — убрано с дашборда.", t_no="⛔ Не нужно — убрано с дашборда.", t_later="💤 Отложено до", all_done="✅ Всё решено", u_hide="скрыть до следующей версии", u_later="напомнить завтра", bot="🔄 Перезапустить бота", bot_q="Перезапустить Telegram-бота? Он вернётся примерно через минуту и заново прочитает настройки.", bot_ok="⏳ Перезапуск ~1 мин", desk="🔄 Перезапустить пульт", desk_q="Перезапустить пульт? Страница обновится сама примерно через 10–30 секунд.", desk_ok="⏳ Пульт ~30 сек"),
    "lv": dict(reset="↺ kā bija",
               pins="Piesprausts", pins_sub="svarīgais — vienmēr augšā", done="izdarīts", no="nav vajadzīgs", undo="atsaukt",
               pin="piespraust augšā", unpin="atspraust", unpin_all="✕ atspraust visu?", err="nav saglabāts: pults nav pieejama", j_btn="📅 Dienas žurnāls", j_none="Šajā dienā nekas netika izlemts.", j_y="✅ Izdarīts", j_n="⛔ Nav vajadzīgs", j_s="💤 Atlikts", j_until="līdz", j_back="↩ atgriezt", j_err="Pults neatbildēja.", later="atlikt — atgriezīsies pats", l1="rīt", l3="pēc 3 dienām", l7="pēc nedēļas", t_done="✅ Izdarīts — noņemts no paneļa.", t_no="⛔ Nav vajadzīgs — noņemts no paneļa.", t_later="💤 Atlikts līdz", all_done="✅ Viss izlemts", u_hide="paslēpt līdz nākamajai versijai", u_later="atgādināt rīt", bot="🔄 Pārstartēt botu", bot_q="Pārstartēt Telegram botu? Tas atgriezīsies apmēram pēc minūtes un no jauna nolasīs iestatījumus.", bot_ok="⏳ Pārstartē ~1 min", desk="🔄 Pārstartēt pulti", desk_q="Pārstartēt pulti? Lapa atjaunosies pati apmēram pēc 10–30 sekundēm.", desk_ok="⏳ Pults ~30 s"),
}

JS = r"""(function(){var b=document.body,t=b.getAttribute('data-desk');if(!t)return;b.classList.add('live');
var X=JSON.parse((document.getElementById('desk-tx')||{}).textContent||'{}'),L=JSON.parse((document.getElementById('desk-layout')||{}).textContent||'{}');
L.order=L.order||[];L.pins=L.pins||[];var grid=document.querySelector('.grid');if(!grid)return;
/* 0.99.30: what was decided (✅ / ⛔ from any channel) leaves before anything is drawn — a reload never brings it back */
/* 0.99.36: one standard on every tab — a line of a list block gets its own key (row:<block>-<hash of its link or title>),
   so ✅ / ⛔ / 💤 work there too. Only the page changes; the sheets, the mail and the news sources are not touched. */
var STD={att:1,next:1,cal:1,voice:1,cameras:1,offers:1,mail:1,opps:1,radar:1,chain:1,posts:1,prosp:1,partners:1,meetings:1};
function fnv(s,h){for(var i=0;i<s.length;i++){h^=s.charCodeAt(i);h=(h+((h<<1)+(h<<4)+(h<<7)+(h<<8)+(h<<24)))>>>0}return ('0000000'+h.toString(16)).slice(-8)}
document.querySelectorAll('.grid [data-c] .list > li').forEach(function(li){if(li.hasAttribute('data-k')||li.classList.contains('empty'))return;var c=li.closest('[data-c]').getAttribute('data-c');if(!STD[c])return;
 var b=li.querySelector('.t b'),a=b&&b.querySelector('a[href]:not(.atgo)'),sm=li.querySelector('summary'),id=a?a.getAttribute('href'):((c==='next'||c==='cal'?(li.querySelector('.t')||li).textContent:(b?b.textContent:''))+'|'+(sm?sm.textContent:''));
 id=id.replace(/\s+/g,' ').trim();if(!id||id==='|')return;li.setAttribute('data-k','row:'+c+'-'+fnv(id,2166136261)+fnv(id,84696351))});
var DN={};JSON.parse((document.getElementById('desk-done')||{}).textContent||'[]').forEach(function(k){DN[k]=1});
/* 0.99.70: a system line that was marked stays in its list, grey and without buttons — the system is still there */
function sysli(li){return !!(li.closest&&li.closest('[data-c="sys"]'))}
function ack(li){var d=li.querySelector('.dot');if(d)d.className='dot idle';li.removeAttribute('data-k');li.querySelectorAll('.act,.desk-btns button:not(.desk-pin)').forEach(function(x){x.remove()})}
document.querySelectorAll('li[data-k]').forEach(function(li){if(DN[li.getAttribute('data-k')]){if(sysli(li))ack(li);else li.remove()}});
function tidy(){document.querySelectorAll('.grid [data-c] .list').forEach(function(u){var f=u.querySelector(':scope > .desk-empty');if(u.querySelector(':scope > li:not(.desk-empty)')){if(f)f.remove()}else if(!f&&u.getAttribute('data-had')){u.appendChild(el('li','desk-empty empty',X.all_done||'✅')) }})}
document.querySelectorAll('.grid [data-c] .list').forEach(function(u){if(u.querySelector(':scope > li[data-k]')||u.closest('[data-c]').getAttribute('data-c')==='pins')u.setAttribute('data-had','1')});
window.__dashL=L;window.__dashSave=function(){savePins()};   /* 0.61: the sections script (/sections.js) keeps its choice in the same layout */
function post(u,d){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Desk':t},body:JSON.stringify(d)}).then(function(r){if(!r.ok)throw 0;return r})}
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt)e.textContent=txt;return e}
function keyOf(li){var k=li.getAttribute('data-k');if(k&&k.indexOf('row:'))return k;var b=li.querySelector('.t b');return b?'x:'+b.textContent.trim().slice(0,90):''}   /* a pin of a row keeps its old key */
function ttl(li){var b=li.querySelector('.t b');return b?b.textContent.replace(/\s+/g,' ').trim().slice(0,160):''}
/* pinned block on top */
var pc=el('div','card w12');pc.setAttribute('data-c','pins');var h=el('h3',null,'');
/* 1.1.0: the 📌 of the block is a button — the first press asks, a second press within 4 s unpins the whole block */
var pa=el('button','desk-pinall','📌');pa.type='button';pa.title=X.unpin_all||'';var pt=0;pa.onclick=function(){if(!pa.classList.contains('ask')){pa.classList.add('ask');pa.textContent=X.unpin_all||'✕';
 pt=setTimeout(function(){pa.classList.remove('ask');pa.textContent='📌'},4000);return}clearTimeout(pt);pa.classList.remove('ask');pa.textContent='📌';L.pins=[];
 document.querySelectorAll('.desk-pin.on').forEach(function(x){x.classList.remove('on');x.title=X.pin});drawPins();savePins()};
h.appendChild(pa);h.appendChild(document.createTextNode(' '+(X.pins||'Pinned')));var hs=el('span','sub',' · '+(X.pins_sub||''));h.appendChild(hs);
var pu=el('ul','list');pc.appendChild(h);pc.appendChild(pu);grid.insertBefore(pc,grid.firstChild);
function savePins(){post('/layout',L).catch(function(){alert(X.err)})}
function drawPins(){pu.textContent='';var n=0;L.pins.forEach(function(k){var src=null;document.querySelectorAll('.grid [data-c]:not([data-c="pins"]) .list > li').forEach(function(li){if(keyOf(li)===k&&!src)src=li});
 if(src&&!src.classList.contains('gone')){var c=src.cloneNode(true);c.removeAttribute('id');c.setAttribute('data-src',k);c.querySelectorAll('.desk-btns').forEach(function(x){x.remove()});
 var u=el('button','desk-unpin','✕');u.type='button';u.title=X.unpin;u.onclick=function(e){e.stopPropagation();var i=L.pins.indexOf(k);if(i>=0)L.pins.splice(i,1);   /* 1.1.0: ✕ on a pinned line */
  document.querySelectorAll('.desk-pin.on').forEach(function(x){var s_=x.closest('li');if(s_&&keyOf(s_)===k){x.classList.remove('on');x.title=X.pin}});drawPins();savePins()};
 var bs=el('span','desk-btns');bs.appendChild(u);c.appendChild(bs);pu.appendChild(c);n++}});pc.style.display=n?'':'none'}
/* buttons on every item: ✅ ⛔ only where the item has a key the sheets understand, 📌 everywhere */
document.querySelectorAll('.grid [data-c] .list > li').forEach(function(li){if(li.classList.contains('empty'))return;var k=keyOf(li);if(!k)return;
 var s=el('span','desk-btns');var kind=(li.getAttribute('data-k')||'').split(':')[0];
 if(kind==='task'||kind==='mail'||kind==='row'){var z=el('button','desk-z','💤'),y=el('button',null,'✅'),n=el('button',null,'⛔');z.title=X.later;y.title=X.done;n.title=X.no;
  z.onclick=function(e){e.stopPropagation();later(li,s)};y.onclick=function(){act(li,'y')};n.onclick=function(){act(li,'n')};s.appendChild(z);s.appendChild(y);s.appendChild(n)}
 var p=el('button','desk-pin'+(L.pins.indexOf(k)>=0?' on':''),'📌');p.title=L.pins.indexOf(k)>=0?X.unpin:X.pin;
 p.onclick=function(){var i=L.pins.indexOf(k);if(i>=0){L.pins.splice(i,1);p.classList.remove('on');p.title=X.pin}else{L.pins.push(k);p.classList.add('on');p.title=X.unpin}drawPins();savePins()};
 s.appendChild(p);li.appendChild(s)});
/* 0.99.36: a decided line leaves the page whole (no grey trace); a note at the bottom offers «undo» for 8 seconds.
   The decision itself stays in the journal of presses. «💤» puts a line off: it comes back by itself on that day. */
var tn=null,tt=0;function note(msg,undo){if(tn)tn.remove();clearTimeout(tt);tn=el('div','desk-toast',msg);var u=el('a',null,X.undo);u.onclick=function(){if(tn)tn.remove();tn=null;undo()};tn.appendChild(u);
 document.body.appendChild(tn);tt=setTimeout(function(){if(tn)tn.remove();tn=null},8000)}
function gone(li,k,body,msg){if(k.indexOf('row:sys-')===0){post('/act',body).then(function(){document.querySelectorAll('li[data-k]').forEach(function(x){if(x.getAttribute('data-k')===k){if(sysli(x))ack(x);else x.remove()}});tidy();drawPins();
 note(msg,function(){post('/act',{k:body.k,ans:'u'}).then(function(){location.reload()}).catch(function(){alert(X.err)})})}).catch(function(){alert(X.err)});return}
 post('/act',body).then(function(){var par=li.parentNode,nx=li.nextSibling;li.remove();tidy();drawPins();
 note(msg,function(){post('/act',{k:body.k,ans:'u'}).then(function(){par.insertBefore(li,nx&&nx.parentNode===par?nx:null);tidy();drawPins()}).catch(function(){alert(X.err)})})}).catch(function(){alert(X.err)})}
function act(li,ans){var k=li.getAttribute('data-k');gone(li,k,{k:k,ans:ans,title:ttl(li)},ans==='y'?X.t_done:X.t_no)}
function later(li,s){var old=document.querySelector('.desk-zmenu');if(old){var same=old.parentNode===s;old.remove();if(same)return}var m=el('span','desk-zmenu');
 [[1,X.l1],[3,X.l3],[7,X.l7]].forEach(function(o){var b=el('button',null,o[1]);b.type='button';b.onclick=function(e){e.stopPropagation();var d=new Date();d.setDate(d.getDate()+o[0]);
  var iso=d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2),k=li.getAttribute('data-k');m.remove();
  gone(li,k,{k:'son:'+k.replace(':','.'),ans:'y',until:iso,title:ttl(li)},X.t_later+' '+iso.slice(8)+'.'+iso.slice(5,7)+'.')};m.appendChild(b)});s.appendChild(m)}
document.addEventListener('click',function(e){if(!(e.target.closest&&e.target.closest('.desk-zmenu,.desk-z'))){var m=document.querySelector('.desk-zmenu');if(m)m.remove()}});
/* 0.99.36: the day journal — what was decided on each of the last 14 days; «bring back» undoes a decision */
function jdraw(box,J,day){box.textContent='';var st=el('div','dj-days');J.days.forEach(function(d){var b=el('button',d.d===day?'on':null,d.d.slice(8)+'.'+d.d.slice(5,7)+(d.items.length?' · '+d.items.length:''));b.type='button';b.onclick=function(){jdraw(box,J,d.d)};st.appendChild(b)});box.appendChild(st);
 var D=J.days.filter(function(d){return d.d===day})[0];if(!D||!D.items.length){box.appendChild(el('p','dj-none',X.j_none));return}
 [['y',X.j_y],['n',X.j_n],['s',X.j_s]].forEach(function(g){var it=D.items.filter(function(i){return i.ans===g[0]});if(!it.length)return;box.appendChild(el('h4',null,g[1]+' · '+it.length));var ul=el('ul','dj-list');
  it.forEach(function(i){var li=el('li');li.appendChild(el('span','dj-t',i.t));li.appendChild(el('b',null,i.title||i.k));if(i.until)li.appendChild(el('span','dj-u',X.j_until+' '+i.until.slice(8)+'.'+i.until.slice(5,7)));
   var u=el('a',null,X.j_back);u.onclick=function(){post('/act',{k:i.ans==='s'?'son:'+i.k.replace(':','.'):i.k,ans:'u'}).then(function(){location.reload()}).catch(function(){alert(X.err)})};li.appendChild(u);ul.appendChild(li)});box.appendChild(ul)})}
function jopen(){var w=el('div','dj-win'),p=el('div','dj-pane'),x=el('button','dj-x','✕'),box=el('div');x.type='button';x.onclick=function(){w.remove()};w.onclick=function(e){if(e.target===w)w.remove()};
 p.appendChild(x);p.appendChild(el('h3',null,X.j_btn));p.appendChild(box);w.appendChild(p);document.body.appendChild(w);
 fetch('/journal',{headers:{'X-Floktron-Desk':t},cache:'no-store'}).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(J){jdraw(box,J,J.today)}).catch(function(){box.textContent=X.j_err})}
var jh=document.querySelector('.grid [data-c="att"] h3');if(jh){var jb=el('button','dj-btn',X.j_btn);jb.type='button';jb.onclick=jopen;jh.appendChild(jb)}
/* own order of the blocks: drag a block by its title */
var cards=function(){return Array.prototype.slice.call(grid.querySelectorAll(':scope > [data-c]'))};
if(L.order.length){var byc={};cards().forEach(function(c){byc[c.getAttribute('data-c')]=c});L.order.forEach(function(k){if(byc[k])grid.appendChild(byc[k])});
 cards().forEach(function(c){if(L.order.indexOf(c.getAttribute('data-c'))<0)grid.appendChild(c)})}
grid.insertBefore(pc,grid.firstChild);
var drag=null;function reset(){if(drag){drag.classList.remove('dragging');drag.removeAttribute('draggable')}drag=null;cards().forEach(function(c){c.classList.remove('over')})}
cards().forEach(function(c){if(c===pc)return;var hh=c.querySelector('h3')||c;hh.addEventListener('mousedown',function(){c.setAttribute('draggable','true')});
 c.addEventListener('dragstart',function(e){drag=c;c.classList.add('dragging');e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('application/x-floktron',c.getAttribute('data-c'))});
 c.addEventListener('dragover',function(e){if(!drag||drag===c)return;e.preventDefault();c.classList.add('over')});
 c.addEventListener('dragleave',function(){c.classList.remove('over')});
 c.addEventListener('drop',function(e){if(!drag||drag===c)return;e.preventDefault();var r=c.getBoundingClientRect();grid.insertBefore(drag,(e.clientY>r.top+r.height/2)?c.nextSibling:c);
  L.order=cards().filter(function(x){return x!==pc}).map(function(x){return x.getAttribute('data-c')});reset();savePins()});
 c.addEventListener('dragend',reset)});
['mouseup','blur'].forEach(function(ev){window.addEventListener(ev,function(){if(drag)reset();else cards().forEach(function(c){c.removeAttribute('draggable')})})});
var bar=el('p','desk-bar','');var rs=el('a',null,X.reset);rs.onclick=function(){L={order:[],pins:[]};post('/layout',L).then(function(){location.reload()})};bar.appendChild(rs);
/* 0.68.3: «Restart the bot» — a white button in the header next to «updated»: seen at once, not blue on dark blue */
var top=document.querySelector('header .top'),upd=document.querySelector('header .upd');
if(b.getAttribute('data-bot')==='1'&&top){var rb=el('button','desk-bot',X.bot||'🔄');rb.type='button';rb.setAttribute('data-hk','bot');
 rb.style.cssText='margin-left:auto;margin-right:14px;align-self:center;background:#fff;color:#1A365D;border:0;border-radius:8px;padding:9px 16px;font-family:inherit;font-weight:600;font-size:15px;line-height:1.2;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.25)';
 if(upd)upd.style.marginLeft='0';
 rb.onclick=function(){if(!confirm(X.bot_q||''))return;post('/bot',{do:'restart'}).then(function(){rb.textContent=X.bot_ok||'⏳';rb.disabled=true;rb.style.opacity='.8';setTimeout(function(){rb.textContent=X.bot||'🔄';rb.disabled=false;rb.style.opacity='1'},90000)}).catch(function(){alert(X.err)})};
 top.insertBefore(rb,upd||null);rb.style.width=rb.offsetWidth+'px';rb.style.whiteSpace='nowrap'}   /* the label changes, the header does not move */
/* 0.68.3: «Restart the desk» next to it — the desk starts again with the same code and settings; the page waits for /ping and reloads */
if(top){var rd=el('button','desk-bot',X.desk||'🔄');rd.type='button';rd.setAttribute('data-hk','desk');
 rd.style.cssText='margin-left:'+(document.querySelector('header .top .desk-bot')?'0':'auto')+';margin-right:14px;align-self:center;background:#fff;color:#1A365D;border:0;border-radius:8px;padding:9px 16px;font-family:inherit;font-weight:600;font-size:15px;line-height:1.2;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.25)';
 if(upd)upd.style.marginLeft='0';
 rd.onclick=function(){if(!confirm(X.desk_q||''))return;post('/desk',{do:'restart'}).then(function(){rd.textContent=X.desk_ok||'⏳';rd.disabled=true;rd.style.opacity='.8';var n=0;
  setTimeout(function(){(function wait(){n++;fetch('/ping',{cache:'no-store'}).then(function(r){if(r.ok)location.reload();else throw 0}).catch(function(){if(n<90)setTimeout(wait,1000);else{rd.textContent=X.desk||'🔄';rd.disabled=false;rd.style.opacity='1'}})})()},2500)}).catch(function(){alert(X.err)})};
 top.insertBefore(rd,upd||null);rd.style.width=rd.offsetWidth+'px';rd.style.whiteSpace='nowrap'}
grid.parentNode.insertBefore(bar,grid);drawPins();
/* 0.63: the update line — ✕ on «new version», «remind tomorrow» on a security update (it stays until the update) */
document.querySelectorAll('[data-upd]').forEach(function(u){var v=u.getAttribute('data-upd'),sec=u.getAttribute('data-upd-sec')==='1';
 var x=el('button',null,sec?(X.u_later||'remind tomorrow'):'✕');x.title=sec?(X.u_later||''):(X.u_hide||'');
 x.onclick=function(){post('/act',{k:'upd:'+v,ans:'n'}).then(function(){u.style.display='none'}).catch(function(){alert(X.err)})};u.appendChild(x)});
/* 0.99.36: a line of «Needs your attention» leads to its block (the sections open it) and lights up the lines it is about;
   a ray opens its breakdown — who answered, why, the letter's tasks and sites */
function rayOpen(id,on){document.querySelectorAll('.raydet.on').forEach(function(p){if(p.id!=='raydet-'+id)p.classList.remove('on')});
 var p=document.getElementById('raydet-'+id);if(!p)return;if(on===undefined)on=!p.classList.contains('on');p.classList.toggle('on',on);
 if(on)setTimeout(function(){p.scrollIntoView({behavior:'smooth',block:'nearest'})},60)}
function flash(e){e.classList.remove('go-flash');void e.offsetWidth;e.classList.add('go-flash');setTimeout(function(){e.classList.remove('go-flash')},2600)}
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a');if(!a)return;
 if(a.hasAttribute('data-ray')){e.preventDefault();rayOpen(a.getAttribute('data-ray'));return}
 if(a.classList.contains('rdx')){e.preventDefault();var p=a.closest('.raydet');if(p)p.classList.remove('on');return}
 if(a.classList.contains('atgo')){var card=document.getElementById((a.getAttribute('href')||'#').slice(1));if(!card)return;
  var gi=(a.getAttribute('data-gi')||'').split(' ').filter(Boolean);
  setTimeout(function(){var hit=null;gi.forEach(function(g){card.querySelectorAll('[data-gi~="'+g+'"],li[data-k="'+g+'"]').forEach(function(x){flash(x);hit=hit||x;
   if(x.hasAttribute('data-ray'))rayOpen(x.getAttribute('data-ray'),true)})});
   if(hit)hit.scrollIntoView({behavior:'smooth',block:'center'});else flash(card)},250)}})})();"""


def paths(data):
    return dict(notes=os.path.join(data, "notes"), page=os.path.join(data, "dashboard.html"), token=os.path.join(data, ".desk_token"),
                layout=os.path.join(data, "desk_layout.json"), actions=os.path.join(data, "task_actions.jsonl"),
                pid=os.path.join(data, "bot.pid"), restart=os.path.join(data, "bot_restart.request"),
                header=os.path.join(data, "desk_header.json"), desk_restart=os.path.join(data, "desk_restart.request"))


def token(path):
    try:
        with open(path, encoding="utf-8") as f:
            t = f.read().strip()
        if len(t) >= 32:
            return t
    except OSError:
        pass
    t = secrets.token_urlsafe(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(t)
    return t


def layout(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        try:
            return sections.clean_layout(d)
        except ValueError:          # a file from before 0.61 or a hand edit: keep what is still good
            return dict(order=[str(x) for x in d.get("order", [])][:60], pins=[str(x) for x in d.get("pins", [])][:30])
    except (OSError, ValueError, AttributeError):
        return dict(order=[], pins=[])


def lang_of(html_text):
    m = re.search(r'<html lang="(\w+)"', html_text)
    return m.group(1) if m and m.group(1) in TX else "en"


DATE_RX = re.compile(r"^\d{4}-\d\d-\d\d$")


def pressed(path, today=None):
    """0.99.30: «kind:key» of every task, letter and invoice whose last press is ✅ or ⛔ («u» undoes) — from any channel
    (desk, Telegram, the person page, the e-mail buttons). The page hides them at once, so a reload between two dashboard
    runs never brings a decided item back. Only the page is changed: the sheets, the mail and the calendar are not."""
    last, until = {}, {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if isinstance(a, dict) and a.get("kind") in SON_KINDS + ("son",) and a.get("ans") in ("y", "n", "u"):
                    last[f'{a["kind"]}:{a.get("key")}'] = a["ans"]
                    until[f'{a["kind"]}:{a.get("key")}'] = str(a.get("until") or "")
    except OSError:
        pass
    out = {k for k, v in last.items() if v in ("y", "n") and not k.startswith("son:")}
    today = (today or datetime.date.today()).isoformat()
    for k, v in last.items():       # 0.99.36: «💤 later» — son:<kind>.<key> hides the line while its date is still ahead
        if k.startswith("son:") and v == "y" and "." in k and DATE_RX.match(until.get(k, "")) and until[k] > today:
            out.add(k[4:].replace(".", ":", 1))
    return sorted(out)


def son_until(key, ans, until, today=None):
    """0.99.36: «💤 later» is accepted only for a known kind, only as y / u, and only with a date from tomorrow to
    SON_MAX_DAYS ahead. Returns the date ("" for undo) or None when the request is refused."""
    inner = key.split(".", 1)[0]
    if inner not in SON_KINDS or ans == "n":
        return None
    if ans == "u":
        return ""
    try:
        dt = datetime.date.fromisoformat(str(until))
    except ValueError:
        return None
    return dt.isoformat() if 0 < (dt - (today or datetime.date.today())).days <= SON_MAX_DAYS else None


def journal(path, days=14, today=None):
    """0.99.36: the day journal — what was decided on each of the last days: ✅ done, ⛔ not needed, 💤 put off (until when).
    Read only, from the journal of presses; the last press of a day on a line wins, «undo» removes it. No new data file.
    Returns {"today", "days": [{"d", "y", "n", "s", "items": [{"k", "ans", "t", "title", "until", "by"}]}]}, newest first."""
    today = today or datetime.date.today()
    first = (today - datetime.timedelta(days=days - 1)).isoformat()
    per = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if len(line) > 4000:
                    continue
                try:
                    a = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(a, dict) or a.get("kind") not in SON_KINDS + ("son",) or a.get("ans") not in ("y", "n", "u"):
                    continue
                ts, key = str(a.get("ts", "")), str(a.get("key", ""))
                if not DATE_RX.match(ts[:10]) or not first <= ts[:10] <= today.isoformat() or not (SON_RX if a["kind"] == "son" else KEY_RX).match(key):
                    continue
                d, k = per.setdefault(ts[:10], {}), f'{a["kind"]}:{key}'
                if a["ans"] == "u":
                    d.pop(k, None)
                    continue
                son = a["kind"] == "son"
                until = str(a.get("until") or "")
                d[k] = {"k": key.replace(".", ":", 1) if son else k, "ans": "s" if son else a["ans"], "t": ts[11:16],
                        "title": re.sub(r"[\x00-\x1f\x7f]+", " ", str(a.get("title") or ""))[:160], "until": until if son and DATE_RX.match(until) else "",
                        "by": str(a.get("by") or "")[:12]}
    except OSError:
        pass
    out = []
    for i in range(days):
        d = (today - datetime.timedelta(days=i)).isoformat()
        items = sorted(per.get(d, {}).values(), key=lambda x: x["t"], reverse=True)
        out.append({"d": d, "items": items, **{a: sum(1 for x in items if x["ans"] == a) for a in ("y", "n", "s")}})
    return {"today": today.isoformat(), "days": out}


def jscript(obj):
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


def dbg_data(P, cfg=None):
    """0.99.56: where the debuggers' journal is — the bot's data folder (telegram.data_dir), else the desk's own."""
    if cfg and (cfg.get("telegram") or {}).get("data_dir"):
        import task_notice
        return task_notice.data_dir(cfg)
    return os.path.dirname(P["layout"])


def dbg_shots(P, cfg=None):
    import triage
    return triage.shots_dir(cfg or {}, dbg_data(P, cfg))


def page(P, tok, cfg=None):
    """The dashboard file with the live layer: token, texts, layout, the desk script, the mark; a CSP that lets only
    our own script talk only to this desk."""
    try:
        with open(P["page"], encoding="utf-8") as f:
            h = f.read()
    except OSError:
        return None
    tx = TX[lang_of(h)]
    if cfg is not None and 'data-cv="' in h:             # 0.99.45: the team chat's conversation names — fresh on every showing
        try:
            import team_chat
            h = team_chat.fresh_titles(cfg, h)
        except Exception:  # noqa: BLE001 — the page is shown as it was made
            pass
    h = re.sub(r'<meta http-equiv="Content-Security-Policy" content="[^"]*">', f'<meta http-equiv="Content-Security-Policy" content="{LIVE_CSP}">', h, count=1)
    h = re.sub(r'<link rel="icon"[^>]*>', '<link rel="icon" type="image/svg+xml" href="/icon/favicon.svg"><link rel="apple-touch-icon" href="/icon/apple-touch-icon.png">'
               '<link rel="manifest" href="/manifest.webmanifest"><meta name="apple-mobile-web-app-title" content="FLOKTRON"><meta name="theme-color" content="#8B5CF6">', h, count=1)
    h = debug_desk.desk_block(h, dbg_data(P, cfg), lang_of(h))           # 0.99.56: «🐞 Debuggers» — fresh on every showing
    h = dept_desk.desk_block(h, cfg, dbg_data(P, cfg), lang_of(h))       # 0.99.61: «🗂 Departments» — fresh on every showing
    h = debugger_terms.desk_bar(h, dbg_data(P, cfg), lang_of(h))        # 1.1.30: «⏳ access ends soon» — fresh on every showing
    h = page_guide.desk(h, lang_of(h))
    bot = ' data-bot="1"' if os.path.exists(P.get("pid", "")) else ""      # 0.68.3: the bot runs on this computer
    h = h.replace("<body>", f'<body data-desk="{tok}"{bot}>', 1)
    h = h.replace("</head>", f"<style>{sections.CSS}header .top .desk-bot+.tm-btn{{margin-left:0}}</style></head>", 1)
    h = h.replace("</main>", f'</main><script id="desk-tx" type="application/json">{jscript(tx)}</script>'
                  f'<script id="desk-layout" type="application/json">{jscript(layout(P["layout"]))}</script>'
                  f'<script id="desk-done" type="application/json">{jscript(pressed(P["actions"]))}</script><script src="/desk.js"></script>'
                  f'{sections.page_bits(lang_of(h))}<script src="/sections.js"></script>'
                  f'{notes.page_bits(lang_of(h))}<script src="/notes.js"></script>'
                  f'{team.page_bits(lang_of(h))}<script src="/team.js"></script>'
                  f'{meeting_notes.page_bits(lang_of(h))}<script src="/meetings.js"></script>'
                  f'{restore_point.page_bits(lang_of(h))}<script src="/restore.js"></script>'
                  f'{header.page_bits(lang_of(h), P["header"], {"version": VERSION, "bot": bool(bot)})}<script src="/header.js"></script>'
                  f'{debug_desk.page_bits(lang_of(h))}<script src="/debug.js"></script>'
                  f'{dept_desk.page_bits(lang_of(h))}<script src="/dept.js"></script><script src="/guide.js"></script>', 1)
    h = h.replace("</head>", f"<style>{notes.CSS}{team.CSS}{meeting_notes.CSS}{debug_desk.CSS}{dept_desk.CSS}{debugger_terms.CSS}</style></head>", 1)
    return desk_view.page_bits(h, cfg, lang_of(h))


def record(P, kind, key, ans, title="", until=""):
    a = {"ts": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "chat": "desk", "by": "desk", "person": "manager",
         "kind": kind, "key": key, "ans": ans}
    title = re.sub(r"[\x00-\x1f\x7f]+", " ", str(title or "")).strip()[:160]   # 0.99.36: what it was — for the day journal
    if title:
        a["title"] = title
    if until:
        a["until"] = until
    with LOCK, open(P["actions"], "a", encoding="utf-8") as f:
        f.write(json.dumps(a, ensure_ascii=False) + "\n")
    return a


def apple_icon():
    """180×180 PNG for «Add to Dock» — made once from the 512 mark (Pillow if present, else the 512 one)."""
    src = os.path.join(BRAND, "floktron-512.png")
    try:
        from PIL import Image
        import io
        b = io.BytesIO()
        Image.open(src).convert("RGBA").resize((180, 180)).save(b, "PNG")
        return b.getvalue()
    except Exception:
        with open(src, "rb") as f:
            return f.read()


MANIFEST = json.dumps({"name": "FLOKTRON", "short_name": "FLOKTRON", "start_url": "/", "display": "standalone",
                       "background_color": "#f3f3f3", "theme_color": "#8B5CF6",
                       "icons": [{"src": "/icon/floktron-512.png", "sizes": "512x512", "type": "image/png"},
                                 {"src": "/icon/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"}]})


def make_handler(P, tok, tr=None, cfg=None):
    cache = {}
    store = notes.Store(P["notes"])
    cfg = cfg if cfg is not None else config()           # 0.99.45: also for the fresh conversation names on the dashboard
    mstore = meeting_notes.Store(cfg)                    # 0.73: off unless meeting_notes.enabled
    last = [None]

    def desk_lang():
        try:
            with open(P["page"], encoding="utf-8") as f:
                return lang_of(f.read(4000))
        except OSError:
            return "en"

    def tidy_due():
        import datetime
        today = datetime.date.today()
        if last[0] != today:
            last[0] = today
            return True
        return False

    class H(BaseHTTPRequestHandler):
        server_version = "FLOKTRON-desk"
        sys_version = ""

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="text/html; charset=utf-8"):
            b = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            for k, v in (("Content-Type", ctype), ("Content-Length", str(len(b))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)

        def _ok(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host not in ("127.0.0.1", "localhost"):
                return False
            org = self.headers.get("Origin")
            return not org or re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?$", org) is not None

        def do_GET(self):
            if not self._ok():
                return self._send(403, "forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                h = page(P, tok, cfg)
                return self._send(200, h) if h else self._send(404, "no dashboard yet — python3 scripts/run.py dashboard", "text/plain")
            if path == "/desk.js":
                return self._send(200, JS, "text/javascript; charset=utf-8")
            if path == "/guide.js":
                return self._send(200, page_guide.JS, "text/javascript; charset=utf-8")
            if path == "/notes.js":
                return self._send(200, notes.JS, "text/javascript; charset=utf-8")
            if path == "/notes":                    # the texts: only with the token, like a press
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                if tidy_due():
                    store.tidy()
                st, d = notes.http(store, "GET", self.path, tr=tr)
                return self._send(st, json.dumps(d, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/team.js":
                return self._send(200, team.JS, "text/javascript; charset=utf-8")
            if path == "/team":                     # 0.65: people and contacts — only with the token
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                st, d = team.http(cfg if cfg is not None else config(), "GET")
                return self._send(st, json.dumps(d, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/meetings.js":
                return self._send(200, meeting_notes.JS, "text/javascript; charset=utf-8")
            if path == "/meetings":                 # 0.73: meeting notes — only with the token
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                st, d = meeting_notes.http(mstore, "GET", self.path, tr=tr, lang=desk_lang())
                return self._send(st, json.dumps(d, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/restore.js":
                return self._send(200, restore_point.JS, "text/javascript; charset=utf-8")
            if path == "/restore":                  # 0.76: saved points of the settings — only with the token
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                st, d = restore_point.http("GET", data=os.path.dirname(P["layout"]), cfg=cfg if cfg is not None else config())
                return self._send(st, json.dumps(d, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/header.js":
                return self._send(200, header.JS, "text/javascript; charset=utf-8")
            if path == "/debug.js":
                return self._send(200, debug_desk.JS, "text/javascript; charset=utf-8")
            if path == "/dept.js":
                return self._send(200, dept_desk.JS, "text/javascript; charset=utf-8")
            dp = re.match(r"^/dept/(?:f/([a-z0-9][a-z0-9_-]{0,30})/([\w\-.]{1,40})|(sites))$", path)   # 0.99.61: «🗂 Departments» — only with the token
            if dp:
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                if dp.group(3):
                    return self._send(200, json.dumps({"items": dept_desk.site_list(cfg)}, ensure_ascii=False), "application/json; charset=utf-8")
                f = dept_desk.file_bytes(cfg, dbg_data(P, cfg), dp.group(1), dp.group(2))
                return self._send(200, f[0], f[1]) if f else self._send(404, "not found", "text/plain")
            m = re.match(r"^/dbg/(img/[\w\-.]{1,40}|item|new)$", path)   # 0.99.56: «🐞 Debuggers» — only with the token
            if m:
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                if m.group(1).startswith("img/"):
                    pic = debug_desk.image(m.group(1)[4:], dbg_data(P, cfg), dbg_shots(P, cfg))
                    return self._send(200, pic[0], pic[1]) if pic else self._send(404, "not found", "text/plain")
                st, out = debug_desk.get(m.group(1), self.path.split("?", 1)[1] if "?" in self.path else "", dbg_data(P, cfg), desk_lang())
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/view.js":
                return self._send(200, desk_view.JS, "text/javascript; charset=utf-8")
            if path == "/ping.js":
                import place_page
                return self._send(200, place_page.PING_JS, "text/javascript; charset=utf-8")
            if path == "/sites/ping":               # 0.99.57: «📍 People on sites» fresh — only with the token
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                st, out = desk_view.get_ping(cfg if cfg is not None else config())
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/sections.js":
                return self._send(200, sections.JS, "text/javascript; charset=utf-8")
            if path == "/journal":                  # 0.99.36: the day journal — only with the token, read only
                if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                    return self._send(403, "bad token", "text/plain")
                return self._send(200, json.dumps(journal(P["actions"]), ensure_ascii=False), "application/json; charset=utf-8")
            if path == "/ping":
                return self._send(200, "floktron-desk", "text/plain")
            if path == "/manifest.webmanifest":
                return self._send(200, MANIFEST, "application/manifest+json")
            if path in ("/favicon.ico", "/apple-touch-icon.png", "/icon/apple-touch-icon.png"):
                if "apple" not in cache:
                    cache["apple"] = apple_icon()
                return self._send(200, cache["apple"], "image/png")
            m = re.match(r"^/icon/([\w\-.]+)$", path)
            if m and m.group(1) in ICONS and os.path.isfile(os.path.join(BRAND, m.group(1))):
                with open(os.path.join(BRAND, m.group(1)), "rb") as f:
                    return self._send(200, f.read(), ICONS[m.group(1)])
            m = re.match(r"^/((?:[\w\-]+/)*pulse_[\w\-.]+\.(m4a|mp3))$", path)       # the audio summary player on the page
            if m:
                f_ = os.path.realpath(os.path.join(os.path.dirname(P["page"]), m.group(1)))
                if f_.startswith(os.path.realpath(os.path.dirname(P["page"])) + os.sep) and os.path.isfile(f_):
                    with open(f_, "rb") as f:
                        return self._send(200, f.read(), "audio/mp4" if m.group(2) == "m4a" else "audio/mpeg")
            return self._send(404, "not found", "text/plain")

        def do_POST(self):
            try:        # 0.77: the body is read before any answer — an answer with the body unread made Windows drop the connection
                size = min(int(self.headers.get("Content-Length") or 0), 220000)
            except ValueError:
                size = 0
            raw = self.rfile.read(size) if size > 0 else b""
            if not self._ok():
                return self._send(403, "forbidden", "text/plain")
            dbg = re.match(r"^/dbg/(state|check|task|ask)$", self.path)   # 0.99.56: «🐞 Debuggers» presses
            dpt = re.match(r"^/dept/(seen|state|task|site)$", self.path)   # 0.99.61: «🗂 Departments» presses
            if self.path not in ("/act", "/layout", "/notes", "/team", "/bot", "/desk", "/header", "/meetings", "/restore", "/sites/ask") and not dbg and not dpt:
                return self._send(404, "not found", "text/plain")
            if not hmac.compare_digest(self.headers.get("X-Floktron-Desk", ""), tok):
                return self._send(403, "bad token", "text/plain")
            if self.path == "/sites/ask":           # 0.99.57: a place request from the desk, in the manager's name
                st, out = desk_view.post_ask(cfg if cfg is not None else config(), raw)
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if dpt:
                d = dept_desk.body(raw)
                if d is None:
                    return self._send(400, "bad request", "text/plain")
                with LOCK:
                    st, out = dept_desk.post(dpt.group(1), d, cfg if cfg is not None else config(), dbg_data(P, cfg), desk_lang())
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if dbg:
                d = debug_desk.body(raw)
                if d is None:
                    return self._send(400, "bad request", "text/plain")
                with LOCK:
                    st, out = debug_desk.post(dbg.group(1), d, dbg_data(P, cfg), desk_lang(), VERSION,
                                              os.path.relpath(dbg_shots(P, cfg), os.path.dirname(dbg_data(P, cfg))))
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            try:
                n = 220000 if self.path == "/notes" else 60000 if self.path == "/meetings" else 40000 if self.path == "/header" else 100000
                d = json.loads(raw[:n].decode("utf-8"))
                if not isinstance(d, dict):
                    raise ValueError
            except (ValueError, UnicodeDecodeError):
                return self._send(400, "bad request", "text/plain")
            if self.path == "/restore":
                with LOCK:
                    st, out = restore_point.http("POST", d, data=os.path.dirname(P["layout"]), cfg=cfg if cfg is not None else config())
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if self.path in ("/header", "/layout"):     # 0.76: the settings of before are saved first (at most one point in 10 minutes)
                try:
                    with LOCK:
                        restore_point.make("desk", data=os.path.dirname(P["layout"]))
                except Exception:  # noqa: BLE001 — a point that could not be written never blocks the desk
                    pass
            if self.path == "/team":
                st, out = team.http(cfg if cfg is not None else config(), "POST", d)
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if self.path == "/meetings":
                st, out = meeting_notes.http(mstore, "POST", "/meetings", d, tr=tr, notes_store=store, lang=desk_lang())
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if self.path == "/notes":
                st, out = notes.http(store, "POST", "/notes", d, tr=tr)
                return self._send(st, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")
            if self.path == "/desk":                # 0.68.3: the desk starts itself again — same code, same settings
                if d.get("do") != "restart":
                    return self._send(400, "bad request", "text/plain")
                self._send(200, '{"ok": true}', "application/json")
                threading.Timer(0.5, restart).start()
                return None
            if self.path == "/bot":                 # 0.68.3: one request file; the bot itself decides (restart_ok)
                if d.get("do") != "restart":
                    return self._send(400, "bad request", "text/plain")
                import datetime
                with LOCK:
                    tmp = P["restart"] + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        f.write(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " desk\n")
                    durable.replace(tmp, P["restart"])
                return self._send(200, '{"ok": true}', "application/json")
            if self.path == "/header":              # 0.69: two lists of button keys; 0.71: + your own https buttons
                try:
                    with LOCK:
                        header.save(P["header"], d)
                except ValueError:
                    return self._send(400, "bad request", "text/plain")
                return self._send(200, '{"ok": true}', "application/json")
            if self.path == "/layout":
                try:
                    lay = sections.clean_layout(d)      # order, pins, blocks on Home, hidden, moved — nothing else
                except ValueError:
                    return self._send(400, "bad request", "text/plain")
                with LOCK:
                    tmp = P["layout"] + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        json.dump(lay, f, ensure_ascii=False)
                    durable.replace(tmp, P["layout"])
                return self._send(200, '{"ok": true}', "application/json")
            kind, _, key = str(d.get("k", "")).partition(":")
            ans = str(d.get("ans", ""))
            if kind not in KINDS or not (SON_RX if kind == "son" else KEY_RX).match(key) or ans not in ("y", "n", "u"):
                return self._send(400, "bad request", "text/plain")
            until = son_until(key, ans, d.get("until")) if kind == "son" else ""
            if until is None:
                return self._send(400, "bad request", "text/plain")
            record(P, kind, key, ans, d.get("title", ""), until)
            return self._send(200, '{"ok": true}', "application/json")

    return H


def alive(port=PORT, timeout=0.7):
    try:                                     # only 127.0.0.1, a fixed path — no URL from outside
        c = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
        c.request("GET", "/ping", headers={"Host": f"127.0.0.1:{int(port)}"})
        ok = c.getresponse().read(20) == b"floktron-desk"
        c.close()
        return ok
    except Exception:
        return False


def config():
    """config.yaml → notes.translate, and for «👥 Team» (0.65) channels, telegram.bot_username, worktime.
    Missing file or no PyYAML → defaults."""
    p = os.path.join(ROOT, "config", "config.yaml")
    try:
        import yaml
        with open(p, encoding="utf-8") as f:
            c = yaml.safe_load(f) or {}
        c["_path"] = p
        return c
    except Exception:  # noqa: BLE001
        return {}


def serve(data=DATA, port=PORT):
    P = paths(data)
    os.makedirs(data, exist_ok=True)
    tok = token(P["token"])
    cfg = config()
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(P, tok, notes.translator(cfg), cfg))
    return srv


ARGV = []


def restart():
    """0.68.3 «Restart the desk»: the same Python runs this file again with the same options (not --open). The port
    is free at once (the socket is not inherited); under a service (launchd KeepAlive) a failed start is started again."""
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except (OSError, ValueError):
        pass
    try:
        os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + [a for a in ARGV if a != "--open"])
    except OSError:
        os._exit(0)


RESTART_MAX_AGE = 600        # seconds: an older request from the bot is dropped, not carried out


def take_restart_request(path, now=None):
    """0.82 «/desk in the bot»: the manager said «Yes» in Telegram and the bot left this file. One file = one restart:
    it is removed first; if it cannot be removed, or it is older than RESTART_MAX_AGE, nothing is restarted."""
    import time
    try:
        if not os.path.exists(path):
            return False
        age = (now or time.time()) - os.path.getmtime(path)
        os.remove(path)
    except OSError:
        return False
    return not os.path.exists(path) and age <= RESTART_MAX_AGE


def restart_watch(path, every=3):
    import time
    while True:
        time.sleep(every)
        if take_restart_request(path):
            print("desk: restart asked from the bot (/desk)", flush=True)
            time.sleep(4)                      # the bot sees the file gone and tells the manager first
            restart()


def autostart(remove=False, home=None, system=None, python=sys.executable):
    """Start the desk with the computer. Returns the file written / removed."""
    import platform
    home = home or os.path.expanduser("~")
    system = system or platform.system()
    me = os.path.join(HERE, "desk.py")
    if system == "Darwin":
        f = os.path.join(home, "Library", "LaunchAgents", "com.floktron.desk.plist")
        body = (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                f'<plist version="1.0"><dict><key>Label</key><string>com.floktron.desk</string><key>ProgramArguments</key><array>'
                f'<string>/bin/zsh</string><string>-lc</string><string>exec "{python}" "{me}"</string></array>'
                f'<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>ThrottleInterval</key><integer>30</integer></dict></plist>\n')
    elif system == "Windows":
        f = os.path.join(home, "AppData", "Roaming", "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "FLOKTRON desk.cmd")
        body = f'@start "" /min "{python}" "{me}"\r\n'
    else:
        f = os.path.join(home, ".config", "autostart", "floktron-desk.desktop")
        body = f'[Desktop Entry]\nType=Application\nName=FLOKTRON desk\nExec="{python}" "{me}"\nX-GNOME-Autostart-enabled=true\n'
    if remove:
        if os.path.exists(f):
            os.remove(f)
        return f
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(body)
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON desk: the dashboard you can act on, only on this computer")
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--open", action="store_true", help="open the desk in the browser")
    ap.add_argument("--install", action="store_true", help="start the desk with the computer")
    ap.add_argument("--remove", action="store_true", help="stop starting it with the computer")
    a = ap.parse_args(argv)
    ARGV[:] = list(sys.argv[1:] if argv is None else argv)
    if a.install or a.remove:
        f = autostart(remove=a.remove)
        print(("removed: " if a.remove else "written: ") + f + ("" if a.remove else "  — starts at the next sign-in; now: python3 scripts/desk.py"))
        if a.install and sys.platform == "darwin":
            print("macOS: launchctl load -w " + f + "   (or sign out and in)")
        return 0
    if alive(a.port):
        print(f"desk already running: http://127.0.0.1:{a.port}")
    else:
        srv = serve(a.data, a.port)
        threading.Thread(target=restart_watch, args=(paths(a.data)["desk_restart"],), daemon=True).start()
        print(f"FLOKTRON desk {VERSION}: http://127.0.0.1:{a.port}  (only this computer; Ctrl+C stops)")
        if a.open:
            import webbrowser
            threading.Timer(0.5, webbrowser.open, (f"http://127.0.0.1:{a.port}/",)).start()
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    if a.open:
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{a.port}/")
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401 — UTF-8 output on any console (Windows code pages)
    sys.exit(main())
