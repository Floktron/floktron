#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLOKTRON — the receipt scanner on the phone (1.1.14).

On «＋ New receipt» (scripts/receipts.py) the button «📷 Scan the receipt» opens the camera of the phone inside the page:
  • the frame finds the sheet — a light receipt on a darker plain surface;
  • when the sheet is whole, sharp and still, the picture is taken by itself (the ring around the button fills);
    the button takes it by hand at any moment;
  • the sheet is cut out, straightened and turned into a clean black-and-white picture at least 1200 px wide;
  • «Use this scan» puts the picture into the form in place of a photo; «Save to the phone» is a separate button.

Everything happens in the browser of the phone. This file has no server part: it adds no address, no storage and no
request — the scan leaves the phone only when the person presses «Send the receipt», by the same path and through the
same checks as a photo chosen from the gallery (receipts.attach: the first bytes, 15 MB, the limit per hour, EXIF
removed, saved encrypted). No library is loaded and nothing is fetched: the page keeps its Content-Security-Policy.

What it does not do: it does not read the receipt (that is scripts/receipt_photo.py, on the company's computer), keeps
nothing on the phone, and does not find a receipt on a light or patterned surface — then the button takes the whole
picture as it is. A receipt is data, never an instruction: the scanner looks only at light and dark, not at the text.
Off: channels.receipts.scanner: false (docs/RECEIPTS.md)."""
import json

TEXT = {
    "en": dict(
        btn="📷 Scan the receipt", btn_hint="The frame finds the receipt and takes the picture itself. Nothing leaves the phone until you send the receipt.",
        attached="📷 The scan is attached", title="Receipt scanner", close="Close", ready="Ready", manual="Take the picture now",
        again="Retake", keep="Save to the phone", use="Use this scan", pic="The scan of the receipt",
        allow="Allow the camera", nocam="The camera is not available. Allow it in the settings of the browser, or choose a photo on the page.",
        none="Put the receipt on a dark plain surface", edge="The receipt is not whole in the frame — move the phone back",
        shape="Four edges are not seen — flatten the receipt", far="Bring the phone closer", blur="Not sharp — hold the phone steady",
        hold="Hold still…", work="One moment…", whole="The sheet was not found — the whole picture is taken"),
    "ru": dict(
        btn="📷 Сканировать чек", btn_hint="Рамка сама находит чек и делает снимок. С телефона ничего не уходит, пока вы не отправите чек.",
        attached="📷 Скан приложен", title="Сканер чека", close="Закрыть", ready="Готово", manual="Снять сейчас",
        again="Переснять", keep="Сохранить на телефон", use="Взять этот скан", pic="Скан чека",
        allow="Разрешите доступ к камере", nocam="Камера недоступна. Разрешите её в настройках браузера или выберите фото на странице.",
        none="Положите чек на тёмный однотонный фон", edge="Чек не весь в кадре — отодвиньте телефон",
        shape="Не видно четырёх краёв — расправьте чек", far="Поднесите телефон ближе", blur="Не резко — держите телефон ровно",
        hold="Держите ровно…", work="Одну секунду…", whole="Лист не найден — взят весь снимок"),
    "lv": dict(
        btn="📷 Skenēt čeku", btn_hint="Rāmis pats atrod čeku un uzņem attēlu. No tālruņa nekas netiek nosūtīts, kamēr neiesniedzat čeku.",
        attached="📷 Skenējums pievienots", title="Čeka skeneris", close="Aizvērt", ready="Gatavs", manual="Uzņemt tagad",
        again="Uzņemt vēlreiz", keep="Saglabāt tālrunī", use="Izmantot šo skenējumu", pic="Čeka skenējums",
        allow="Atļaujiet piekļuvi kamerai", nocam="Kamera nav pieejama. Atļaujiet to pārlūka iestatījumos vai izvēlieties foto lapā.",
        none="Nolieciet čeku uz tumša vienkrāsaina fona", edge="Čeks nav viss kadrā — attāliniet tālruni",
        shape="Nav redzamas četras malas — iztaisnojiet čeku", far="Pietuviniet tālruni", blur="Nav asi — turiet tālruni mierīgi",
        hold="Turiet mierīgi…", work="Vienu mirkli…", whole="Lapa nav atrasta — paņemts viss attēls"),
}
JS_KEYS = ("attached", "allow", "nocam", "none", "edge", "shape", "far", "blur", "hold", "work", "whole", "ready")


def tx(lang):
    return TEXT.get(lang) or TEXT["en"]


def _e(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def button(lang):
    """The button and its hint for step 1 of «＋ New receipt»."""
    t = tx(lang)
    return (f'<div id="rsw"><button type="button" class="b w" id="rsgo" style="width:100%">{_e(t["btn"])}</button>'
            f'<div class="muted" id="rsn" style="margin:6px 0 8px">{_e(t["btn_hint"])}</div></div>')


def overlay(lang):
    """The camera screen and the result screen. Hidden until the button is pressed."""
    t = tx(lang)
    return (f'<div id="rs" class="rs" role="dialog" aria-modal="true" aria-label="{_e(t["title"])}">'
            f'<div class="rs-s" id="rsc"><div class="rs-top"><span>{_e(t["title"])}</span><button type="button" class="rs-x" id="rsx" aria-label="{_e(t["close"])}">✕</button></div>'
            '<div class="rs-view"><video id="rsv" playsinline muted autoplay></video><canvas id="rso"></canvas></div>'
            '<div class="rs-bar"><div id="rsh" role="status" aria-live="polite"></div><div class="rs-ring"><svg viewBox="0 0 76 76" aria-hidden="true">'
            '<circle class="rs-bg" cx="38" cy="38" r="34"/><circle id="rsarc" cx="38" cy="38" r="34" transform="rotate(-90 38 38)"/></svg>'
            f'<button type="button" id="rsb" aria-label="{_e(t["manual"])}"></button></div></div></div>'
            f'<div class="rs-s" id="rsr"><div class="rs-top"><span id="rst">{_e(t["ready"])}</span><button type="button" class="rs-x" id="rsy" aria-label="{_e(t["close"])}">✕</button></div>'
            f'<div class="rs-scroll"><canvas id="rsp" aria-label="{_e(t["pic"])}"></canvas></div>'
            f'<div class="rs-bar"><button type="button" class="rs-b" id="rsa">{_e(t["again"])}</button><button type="button" class="rs-b" id="rsk">{_e(t["keep"])}</button>'
            f'<button type="button" class="rs-b rs-go" id="rsu">{_e(t["use"])}</button></div></div></div>')


def js(lang):
    """The script of the scanner with the texts of one language. It sets window.FLOKTRON_scan.open(callback)."""
    t = tx(lang)
    return JS.replace("__T__", json.dumps({k: t[k] for k in JS_KEYS}, ensure_ascii=False).replace("<", "\\u003c"))


CSS = """.rs{display:none;position:fixed;top:0;right:0;bottom:0;left:0;z-index:9000;background:#0b1524;color:#fff}.rs.on{display:block}
.rs-s{display:none;position:absolute;top:0;right:0;bottom:0;left:0;flex-direction:column}.rs-s.on{display:flex}
.rs-top{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 8px 10px 16px;padding-top:max(10px,env(safe-area-inset-top));background:#1A365D;font-weight:600}
.rs-x{border:0;background:transparent;color:#fff;font-size:22px;min-width:48px;min-height:44px;cursor:pointer}
.rs-view{position:relative;flex:1;min-height:0;overflow:hidden;background:#000}
.rs-view video{position:absolute;top:0;left:0;width:100%;height:100%;object-fit:contain}.rs-view canvas{position:absolute;top:0;left:0;width:100%;height:100%;pointer-events:none}
.rs-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px;padding-bottom:max(12px,env(safe-area-inset-bottom));background:#0b1524}
#rsh{flex:1;font-size:15px;color:#fff}.rs-ring{position:relative;width:76px;height:76px;flex:none}.rs-ring svg{position:absolute;top:0;left:0;width:100%;height:100%}
.rs-ring circle{fill:none;stroke-width:5}.rs-bg{stroke:rgba(255,255,255,.22)}#rsarc{stroke:#6cc644;stroke-linecap:round;stroke-dasharray:213.6;stroke-dashoffset:213.6}
#rsb{position:absolute;left:10px;top:10px;width:56px;height:56px;border-radius:50%;background:#fff;border:3px solid #1A365D;padding:0;cursor:pointer}
.rs-scroll{flex:1;min-height:0;overflow:auto;background:#22262c;-webkit-overflow-scrolling:touch}
#rsp{display:block;margin:12px auto;background:#fff;width:calc(100% - 24px);height:auto}#rsp.big{width:300%}
.rs-b{flex:1;font:inherit;font-size:15px;font-weight:600;color:#fff;background:#1A365D;border:1px solid #3a5d8f;border-radius:10px;padding:10px 8px;min-height:48px;cursor:pointer}
.rs-b.rs-go{background:#3b7d20;border-color:#3b7d20}.rs-b:disabled{background:#5b6472;border-color:#5b6472}
#rsok{display:none;font-weight:600;color:var(--ok);margin:8px 0 0}"""

# Receipt scanner. No libraries and no requests: every step runs in the page.
# Steps: find the light sheet on a darker background → wait until it is sharp and still → take the frame at full
# resolution → straighten the perspective → clean black-and-white picture.
JS = r"""(function(){'use strict';var T=__T__;
var SMALL=320,MINW=1200,MAXS=4200,MAXA=5e6,HOLD=900,STEP=70;
function gray(d,n){var g=new Uint8Array(n);for(var i=0,j=0;i<n;i++,j+=4)g[i]=(d[j]*77+d[j+1]*150+d[j+2]*29)>>8;return g}
function otsu(g){var h=new Float64Array(256),i,sum=0,wb=0,sb=0,best=0,t=127;for(i=0;i<g.length;i++)h[g[i]]++;for(i=0;i<256;i++)sum+=i*h[i];
for(i=0;i<256;i++){wb+=h[i];if(!wb)continue;var wf=g.length-wb;if(!wf)break;sb+=i*h[i];var mb=sb/wb,mf=(sum-sb)/wf,v=wb*wf*(mb-mf)*(mb-mf);if(v>best){best=v;t=i}}return t}
function findQuad(g,w,h){var t=otsu(g),n0=w*h,lab=new Int32Array(n0),st=new Int32Array(n0),bestN=0,bestL=0,L=0,s,p,x,y;
for(s=0;s<n0;s++){if(g[s]<=t||lab[s])continue;var top=0,n=0;st[top++]=s;lab[s]=++L;
while(top){p=st[--top];x=p%w;n++;
if(x>0&&g[p-1]>t&&!lab[p-1]){lab[p-1]=L;st[top++]=p-1}
if(x<w-1&&g[p+1]>t&&!lab[p+1]){lab[p+1]=L;st[top++]=p+1}
if(p>=w&&g[p-w]>t&&!lab[p-w]){lab[p-w]=L;st[top++]=p-w}
if(p<n0-w&&g[p+w]>t&&!lab[p+w]){lab[p+w]=L;st[top++]=p+w}}
if(n>bestN){bestN=n;bestL=L}}
if(bestN<n0*0.06)return {why:'none'};
var a=[0,0,1e9],b=[0,0,-1e9],c=[0,0,-1e9],d=[0,0,1e9],edge=0;
for(y=0,p=0;y<h;y++)for(x=0;x<w;x++,p++){if(lab[p]!==bestL)continue;if(x<2||y<2||x>w-3||y>h-3)edge++;var u=x+y,f=x-y;
if(u<a[2])a=[x,y,u];if(u>c[2])c=[x,y,u];if(f>b[2])b=[x,y,f];if(f<d[2])d=[x,y,f]}
var q=[[a[0],a[1]],[b[0],b[1]],[c[0],c[1]],[d[0],d[1]]],area=0;
for(var i=0;i<4;i++){var k=q[(i+1)%4];area+=q[i][0]*k[1]-k[0]*q[i][1]}area=Math.abs(area)/2;
if(edge>12)return {why:'edge',q:q};
if(bestN/area<0.86||bestN/area>1.12)return {why:'shape',q:q};
if(area<n0*0.12)return {why:'far',q:q};
return {q:q,area:area}}
function sharpness(g,w,h,q){var x0=Math.max(1,Math.min(q[0][0],q[3][0])|0),x1=Math.min(w-2,Math.max(q[1][0],q[2][0])|0),
y0=Math.max(1,Math.min(q[0][1],q[1][1])|0),y1=Math.min(h-2,Math.max(q[2][1],q[3][1])|0),s=0,s2=0,n=0;
for(var y=y0;y<=y1;y++)for(var x=x0;x<=x1;x++){var p=y*w+x,v=4*g[p]-g[p-1]-g[p+1]-g[p-w]-g[p+w];s+=v;s2+=v*v;n++}
return n?s2/n-(s/n)*(s/n):0}
function homography(src,dst){var A=[],i,r,k;for(i=0;i<4;i++){var x=src[i][0],y=src[i][1],u=dst[i][0],v=dst[i][1];
A.push([x,y,1,0,0,0,-u*x,-u*y,u]);A.push([0,0,0,x,y,1,-v*x,-v*y,v])}
for(i=0;i<8;i++){var m=i;for(r=i+1;r<8;r++)if(Math.abs(A[r][i])>Math.abs(A[m][i]))m=r;var z=A[i];A[i]=A[m];A[m]=z;
for(r=0;r<8;r++)if(r!==i){var f=A[r][i]/A[i][i];for(k=i;k<9;k++)A[r][k]-=f*A[i][k]}}
var o=[];for(i=0;i<8;i++)o.push(A[i][8]/A[i][i]);o.push(1);return o}
function dist(p,q){var a=p[0]-q[0],b=p[1]-q[1];return Math.sqrt(a*a+b*b)}
function warp(g,w,h,q){var W=Math.round(Math.max(dist(q[0],q[1]),dist(q[3],q[2]))),H=Math.round(Math.max(dist(q[0],q[3]),dist(q[1],q[2])));
var k=Math.min(MAXS/Math.max(W,H,1),Math.max(1,MINW/Math.max(W,1)));k=Math.min(k,Math.sqrt(MAXA/Math.max(1,W*H*k*k))*k);
W=Math.max(8,Math.round(W*k));H=Math.max(8,Math.round(H*k));
var m=homography([[0,0],[W,0],[W,H],[0,H]],q),o=new Uint8Array(W*H);
for(var y=0,p=0;y<H;y++)for(var x=0;x<W;x++,p++){var z=m[6]*x+m[7]*y+1,sx=(m[0]*x+m[1]*y+m[2])/z,sy=(m[3]*x+m[4]*y+m[5])/z,
x0=Math.max(0,Math.min(w-2,sx|0)),y0=Math.max(0,Math.min(h-2,sy|0)),fx=Math.max(0,Math.min(1,sx-x0)),fy=Math.max(0,Math.min(1,sy-y0)),i=y0*w+x0;
o[p]=(g[i]*(1-fx)+g[i+1]*fx)*(1-fy)+(g[i+w]*(1-fx)+g[i+w+1]*fx)*fy}
return {g:o,w:W,h:H}}
function clean(g,w,h){var I=new Uint32Array((w+1)*(h+1)),r=Math.max(8,Math.round(Math.min(w,h)/12)),o=new Uint8Array(w*h),x,y,p;
for(y=0;y<h;y++){var row=0;for(x=0;x<w;x++){row+=g[y*w+x];I[(y+1)*(w+1)+x+1]=I[y*(w+1)+x+1]+row}}
for(y=0,p=0;y<h;y++){var y0=Math.max(0,y-r),y1=Math.min(h,y+r+1);
for(x=0;x<w;x++,p++){var x0=Math.max(0,x-r),x1=Math.min(w,x+r+1),mean=(I[y1*(w+1)+x1]-I[y0*(w+1)+x1]-I[y1*(w+1)+x0]+I[y0*(w+1)+x0])/((x1-x0)*(y1-y0)),
v=(g[p]/(mean*1.04+1)-0.55)/0.40;o[p]=v<=0?0:v>=1?255:v*255}}
return o}
function inset(q,px){var cx=(q[0][0]+q[1][0]+q[2][0]+q[3][0])/4,cy=(q[0][1]+q[1][1]+q[2][1]+q[3][1])/4,o=[];
for(var i=0;i<4;i++){var x=q[i][0],y=q[i][1],d=Math.sqrt((x-cx)*(x-cx)+(y-cy)*(y-cy))||1;o.push([x+(cx-x)/d*px,y+(cy-y)/d*px])}return o}
function scanFrame(img,q){var W=img.width,H=img.height,g=gray(img.data,W*H);
if(!q){var k=SMALL/W,w=SMALL,h=Math.max(8,Math.round(H*k)),s=new Uint8Array(w*h);
for(var y=0;y<h;y++)for(var x=0;x<w;x++)s[y*w+x]=g[Math.min(H-1,(y/k)|0)*W+Math.min(W-1,(x/k)|0)];
var f=findQuad(s,w,h);if(!f.area)return {why:f.why||'none'};q=[];for(var i=0;i<4;i++)q.push([f.q[i][0]/k,f.q[i][1]/k])}
var flat=warp(g,W,H,inset(q,Math.max(2,W/200)));return {g:clean(flat.g,flat.w,flat.h),w:flat.w,h:flat.h}}
function paint(cv,r){cv.width=r.w;cv.height=r.h;var c=cv.getContext('2d'),im=c.createImageData(r.w,r.h),d=im.data;
for(var i=0,j=0;i<r.g.length;i++,j+=4){d[j]=d[j+1]=d[j+2]=r.g[i];d[j+3]=255}c.putImageData(im,0,0)}
function $(i){return document.getElementById(i)}
var R=$('rs');if(!R||!window.Uint8Array)return;
var V=$('rsv'),O=$('rso'),HN=$('rsh'),P=$('rsp'),work=document.createElement('canvas'),full=document.createElement('canvas'),
stream=null,on=false,busy=false,last=null,since=0,best=0,tick=0,done=null,raf=0;
function say(x){if(HN.textContent!==x)HN.textContent=x}
function screen(cam){$('rsc').className='rs-s'+(cam?' on':'');$('rsr').className='rs-s'+(cam?'':' on')}
function stop(){if(stream){var a=stream.getTracks();for(var i=0;i<a.length;i++)a[i].stop()}stream=null;V.srcObject=null;if(raf)cancelAnimationFrame(raf);raf=0}
function close(){on=false;stop();R.className='rs';document.documentElement.style.overflow=''}
function next(){if(on&&!busy)raf=requestAnimationFrame(loop)}
function start(){busy=false;last=null;best=0;since=performance.now();screen(true);say(T.allow);
if(!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia){say(T.nocam);return}
navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:{ideal:'environment'},width:{ideal:3840},height:{ideal:2160}}}).then(function(s){
if(!on){var a=s.getTracks();for(var i=0;i<a.length;i++)a[i].stop();return}stream=s;V.srcObject=s;var p=V.play();if(p&&p.catch)p.catch(function(){});next()}).catch(function(){say(T.nocam)})}
function loop(now){raf=0;if(!on||busy)return;if(!V.videoWidth||now-tick<STEP)return next();tick=now;
var w=SMALL,h=Math.max(8,Math.round(V.videoHeight*w/V.videoWidth));work.width=w;work.height=h;var c=work.getContext('2d',{willReadFrequently:true});c.drawImage(V,0,0,w,h);
var g=gray(c.getImageData(0,0,w,h).data,w*h),f=findQuad(g,w,h),prog=0,ok=false;
if(f.area){var sh=sharpness(g,w,h,f.q),still=!!last;best=Math.max(best*0.995,sh);
if(last)for(var i=0;i<4;i++)if(dist(f.q[i],last[i])>=w*0.02)still=false;
if(sh<20||sh<best*0.55){say(T.blur);since=now}else if(!still){since=now;say(T.hold)}else{ok=true;prog=Math.min(1,(now-since)/HOLD);say(T.hold)}
last=f.q}else{say(T[f.why]||T.none);last=null;since=now}
draw(f.q,w,h,prog,ok);
if(prog>=1){var rel=[];for(var j=0;j<4;j++)rel.push([f.q[j][0]/w,f.q[j][1]/h]);return shot(rel)}
next()}
function draw(q,w,h,prog,ok){$('rsarc').style.strokeDashoffset=String(213.6*(1-prog));
var r=O.getBoundingClientRect(),dpr=window.devicePixelRatio||1;O.width=Math.round(r.width*dpr);O.height=Math.round(r.height*dpr);if(!q)return;
var c=O.getContext('2d'),k=Math.min(O.width/w,O.height/h),ox=(O.width-w*k)/2,oy=(O.height-h*k)/2,Q=[],i;
for(i=0;i<4;i++)Q.push([ox+q[i][0]*k,oy+q[i][1]*k]);
c.lineJoin=c.lineCap='round';c.lineWidth=2*dpr;c.strokeStyle=ok?'rgba(108,198,68,.95)':'rgba(255,255,255,.7)';c.fillStyle=ok?'rgba(108,198,68,.14)':'rgba(26,54,93,.18)';
c.beginPath();for(i=0;i<4;i++){if(i)c.lineTo(Q[i][0],Q[i][1]);else c.moveTo(Q[i][0],Q[i][1])}c.closePath();c.fill();c.stroke();
c.lineWidth=5*dpr;c.strokeStyle=ok?'#6cc644':'#fff';c.beginPath();
for(i=0;i<4;i++){var p=Q[i],two=[Q[(i+1)%4],Q[(i+3)%4]];for(var j=0;j<2;j++){var o=two[j],d=dist(o,p)||1,t=Math.min(0.5,22*dpr/d);c.moveTo(p[0],p[1]);c.lineTo(p[0]+(o[0]-p[0])*t,p[1]+(o[1]-p[1])*t)}}
c.stroke()}
function shot(rel){busy=true;say(T.work);setTimeout(function(){if(!on)return;
var W=V.videoWidth,H=V.videoHeight,q=null,r=null,note=T.ready;full.width=W;full.height=H;var c=full.getContext('2d',{willReadFrequently:true});c.drawImage(V,0,0,W,H);
try{if(rel){q=[];for(var i=0;i<4;i++)q.push([rel[i][0]*W,rel[i][1]*H])}r=scanFrame(c.getImageData(0,0,W,H),q)}catch(e){r={why:'none'}}
if(r.why&&rel){busy=false;say(T[r.why]||T.none);since=performance.now();return next()}
if(r.why){P.width=W;P.height=H;P.getContext('2d').drawImage(full,0,0);note=T.whole}else paint(P,r);
full.width=full.height=1;$('rst').textContent=note;P.className='';stop();screen(false)},30)}
function blob(cb){if(P.toBlob)P.toBlob(cb,'image/jpeg',0.9);else cb(null)}
function name(){var d=new Date();function z(n){return (n<10?'0':'')+n}
return 'receipt_'+d.getFullYear()+z(d.getMonth()+1)+z(d.getDate())+'_'+z(d.getHours())+z(d.getMinutes())+'.jpg'}
function file(b){var n=name();try{return new File([b],n,{type:'image/jpeg'})}catch(e){b.name=n;return b}}
$('rsb').addEventListener('click',function(){if(on&&!busy&&V.videoWidth)shot(null)});
$('rsx').addEventListener('click',close);$('rsy').addEventListener('click',close);
$('rsa').addEventListener('click',function(){start()});
P.addEventListener('click',function(){P.className=P.className?'':'big'});
$('rsu').addEventListener('click',function(){blob(function(b){if(!b)return;var cb=done;close();if(cb)cb(file(b))})});
$('rsk').addEventListener('click',function(){blob(function(b){if(!b)return;var f=file(b);
if(navigator.canShare&&navigator.share&&f.size&&navigator.canShare({files:[f]})){navigator.share({files:[f]}).catch(function(){});return}
var a=document.createElement('a'),u=URL.createObjectURL(b);a.href=u;a.download=f.name||name();document.body.appendChild(a);a.click();document.body.removeChild(a);
setTimeout(function(){URL.revokeObjectURL(u)},5000)})});
document.addEventListener('visibilitychange',function(){if(!on)return;if(document.hidden)stop();else if(!stream&&$('rsc').className.indexOf('on')>=0)start()});
window.addEventListener('pagehide',stop);
window.FLOKTRON_scan={note:T.attached,open:function(cb){done=cb;on=true;R.className='rs on';document.documentElement.style.overflow='hidden';start()}};
})();"""
