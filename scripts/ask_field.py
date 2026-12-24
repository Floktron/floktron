#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLOKTRON — one short question with a text field, asked on the page itself (1.1.29).

The browser's own prompt() is not shown everywhere: an iPhone may keep it back in an app added to the Home Screen. The
page then gets the same answer as after «Cancel», so the button looks dead. This field is a part of the page.

JS defines fkAsk(label, value, done, opt): done(text) runs only after «Done»; «Cancel» and Esc close the field and do
nothing. opt: {many: true} — several lines, {num: true} — the number keyboard, {hint: "…"} — a line under the question.
All texts go in as text, never as HTML. Used by week.py, sites.py, meeting_notes.py and dept_desk.py. No server part."""
import json

TEXT = {"en": ["Done", "Cancel"], "ru": ["Готово", "Отмена"], "lv": ["Gatavs", "Atcelt"]}

JS = "window.fkAsk=window.fkAsk||function(label,value,done,opt){var T=" + json.dumps(TEXT, ensure_ascii=False) + r""";opt=opt||{};
var t=T[document.documentElement.lang]||T.en,old=document.getElementById('fkask'),was=document.activeElement;if(old)old.remove();
function el(n,s,x){var e=document.createElement(n);e.style.cssText=s;if(x!=null)e.textContent=x;return e}
var o=el('div','position:fixed;inset:0;top:0;right:0;bottom:0;left:0;z-index:2147483000;background:rgba(15,23,42,.55);overflow:auto;padding:12px;box-sizing:border-box'),
f=el('form','max-width:460px;margin:8vh auto 0;padding:16px;border-radius:14px;background:var(--card,#fff);color:var(--ink,#1A365D);box-sizing:border-box'),
l=el('label','display:block;font:600 16px/1.35 -apple-system,Segoe UI,sans-serif;overflow-wrap:anywhere',label),
i=el(opt.many?'textarea':'input','display:block;width:100%;box-sizing:border-box;margin:10px 0 0;padding:10px;font:16px/1.35 -apple-system,Segoe UI,sans-serif;border:1px solid #94a3b8;border-radius:10px;background:transparent;color:inherit'),
r=el('div','display:flex;gap:8px;margin-top:12px'),B='flex:1;min-height:46px;border:0;border-radius:10px;color:#fff;font:600 16px -apple-system,Segoe UI,sans-serif;cursor:pointer;background:',
y=el('button',B+'#3f7f22',t[0]),n=el('button',B+'#717171',t[1]);
o.id='fkask';o.setAttribute('role','dialog');o.setAttribute('aria-modal','true');o.setAttribute('aria-labelledby','fkaskl');l.id='fkaskl';l.htmlFor=i.id='fkaski';
i.value=value||'';if(opt.many)i.rows=6;else{i.type='text';i.autocomplete='off'}if(opt.num)i.inputMode='numeric';y.type='submit';n.type='button';
function shut(){o.remove();document.removeEventListener('keydown',key,true);try{if(was&&was.focus)was.focus({preventScroll:true})}catch(e){}}
function key(e){if(e.key==='Escape'){e.preventDefault();e.stopPropagation();shut()}}
n.onclick=shut;f.onsubmit=function(e){e.preventDefault();var v=i.value;shut();done(v)};document.addEventListener('keydown',key,true);
f.appendChild(l);if(opt.hint)f.appendChild(el('div','margin-top:6px;font:14px/1.4 -apple-system,Segoe UI,sans-serif;opacity:.8',opt.hint));
r.appendChild(y);r.appendChild(n);f.appendChild(i);f.appendChild(r);o.appendChild(f);document.body.appendChild(o);i.focus()};
"""
