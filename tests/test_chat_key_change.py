# -*- coding: utf-8 -*-
"""Private conversations: the key of a device changes every 7 days (scripts/team_chat.py: week_key, E2E_JS).
TEST · FICTIONAL — a fictional company and fictional people; no network. The phone's part runs in node, when it is installed."""
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_team_chat import JPEG, TC, X, cfg, db, envelope, key, team_id  # noqa: E402,F401

DEV = "0" * 15 + "1"


def jwk(c="A"):
    return {"kty": "EC", "crv": "P-256", "x": c * 43, "y": X}


def wk(n, t, **k):
    return dict({"dev": DEV, "s": jwk("S"), "id": f"{n:016x}", "k": jwk("K"), "t": t, "g": "G" * 86}, **k)


def sealed(**n):
    e = envelope(*(f"{p}/{DEV}" for p in n))
    for p, i in n.items():
        if i:
            e["k"][f"{p}/{DEV}"]["n"] = f"{i:016x}"
    return e


@pytest.fixture
def dm(cfg):  # noqa: F811
    key(cfg, "w1")
    key(cfg, "lead1")
    return TC.open_dm(cfg, "w1", "lead1")["id"]


def test_the_key_changes_without_a_line(cfg, dm):  # noqa: F811
    lines = len(TC.messages(cfg, "w1", dm))
    r, err = TC.week_key(cfg, "w1", wk(1, 1000))
    assert not err and r["id"] == f"{1:016x}" and r["keep"] == 8
    assert TC.week_key(cfg, "w1", wk(2, 2000))[0] and TC.week_key(cfg, "w1", wk(2, 2000))[0]       # the answer was lost — the same key again
    assert len(TC.messages(cfg, "w1", dm)) == lines
    k = {x["u"]: x for x in TC.keys_for(cfg, "lead1", dm)}
    assert k["w1"]["w"] == {"s": jwk("S"), "id": f"{2:016x}", "k": jwk("K"), "t": 2000, "g": "G" * 86} and "w" not in k["lead1"]


def test_what_is_refused(cfg, dm):  # noqa: F811
    TC.week_key(cfg, "w1", wk(1, 1000))
    TC.week_key(cfg, "w1", wk(2, 2000))
    assert TC.week_key(cfg, "w1", wk(1, 1000))[0] is None                     # the earlier key does not come back
    assert TC.week_key(cfg, "w1", wk(3, 3000, s=jwk("Z")))[0] is None         # another signing key
    assert TC.week_key(cfg, "w1", wk(2, 2000, k=jwk("Z")))[0] is None         # another key under the same number
    assert TC.week_key(cfg, "w2", wk(3, 3000)) == (None, "nodev")             # a device of somebody else
    for bad in ({"t": True}, {"t": "5"}, {"t": -1}, {"id": "x"}, {"g": ""}, {"g": "a" * 200}, {"k": dict(jwk(), d=X)}, {"s": None}, {"dev": None}):
        assert TC.week_key(cfg, "w1", dict(wk(4, 4000), **bad))[0] is None, bad


def test_only_the_key_in_force(cfg, dm):  # noqa: F811
    assert TC.post_e2e(cfg, "lead1", dm, sealed(w1=0, lead1=0))[0]            # devices without a changing key — as before
    TC.week_key(cfg, "w1", wk(1, 1000))
    TC.week_key(cfg, "w1", wk(2, 2000))
    assert TC.post_e2e(cfg, "lead1", dm, sealed(w1=2, lead1=0))[0]
    assert TC.post_e2e(cfg, "lead1", dm, sealed(w1=1, lead1=0))[0] is None
    assert TC.post_e2e(cfg, "lead1", dm, sealed(w1=0, lead1=0))[0] is None
    assert TC.post_e2e(cfg, "lead1", dm, sealed(w1=2, lead1=7))[0] is None


def test_how_long_the_old_key_stays(cfg, dm):  # noqa: F811
    for days, keep in ((30, 31), (1, 2)):
        TC.set_ttl(cfg, "w1", dm, days)
        assert TC.week_key(cfg, "w1", wk(1, 1000))[0]["keep"] == keep
    cfg["channels"]["chat"]["dm_days"] = 90
    assert TC.scfg(cfg)["dm_days"] == 30


def test_a_private_file_goes_with_its_message(cfg, dm):  # noqa: F811
    TC.set_ttl(cfg, "w1", dm, 30)
    m, _ = TC.upload(cfg, "lead1", dm, b"\x01sealed-bytes", "", "", env=envelope(f"w1/{DEV}", f"lead1/{DEV}", fi=True))
    f, _ = TC.upload(cfg, "w1", team_id(cfg), JPEG, "p.jpg", "")
    con = db(cfg)
    con.execute("UPDATE msg SET ts=?", (time.time() - 31 * 86400,))
    con.commit()
    con.close()
    TC.purge(cfg, force=True)
    con = db(cfg)
    left = {r[0] for r in con.execute("SELECT id FROM msg")}
    con.close()
    assert m not in left and f in left                                       # a work file keeps its own 90 days


def test_the_key_goes_with_the_device(cfg, dm):  # noqa: F811
    TC.week_key(cfg, "w1", wk(1, 1000))
    con = db(cfg)
    con.execute("DELETE FROM dkey WHERE uid='w1'")
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM dwk").fetchone()[0]
    con.close()
    assert n == 0 and TC.week_key(cfg, "w1", wk(1, 1000)) == (None, "nodev")


PHONES = r"""
const assert=require('assert'),SRC=process.argv[2],W=(()=>{let o=0;return{now:()=>RD()+o,go:d=>{o+=d*864e5}}})(),RD=Date.now;Date.now=()=>W.now();
function idb(){const m=new Map();return{m,open(){const r={};setTimeout(()=>{r.result={createObjectStore(){},transaction(){const t={};let n=0;const q=f=>{const x={};n++;setTimeout(()=>{x.result=f();if(x.onsuccess)x.onsuccess();if(!--n)setTimeout(()=>n||t.oncomplete&&t.oncomplete(),0)},0);return x};
t.objectStore=()=>({get:i=>q(()=>m.get(i)),put:(v,i)=>q(()=>{m.set(i,v)})});return t}};r.onsuccess()},0);return r}}}
const D={},P={};                                                    // the server: devices and their changing keys
function phone(uid,name){const store=idb(),api={store};const post=async(p,d)=>{const id=uid+'/'+d.dev;if(p==='/m/chat/key'){D[id]={u:uid,d:d.dev,k:d.pub};return{ok:true}}
if(!D[id])return{ok:false,err:'nodev'};D[id].w={s:d.s,id:d.id,k:d.k,t:d.t,g:d.g};return{ok:true,id:d.id,keep:8,now:Date.now()}};
api.start=()=>{api.E=new Function('UID','post','indexedDB','window','navigator','localStorage','T',SRC+';return E2E')(uid,post,store,{crypto,indexedDB:store},{userAgent:'iPhone'},{},{key_bad:'KEY'});return api.E.ensure()};return P[name]=api}
const ks=()=>JSON.parse(JSON.stringify(Object.values(D))),kid=u=>Object.keys(D).find(x=>x.startsWith(u+'/')),ids=p=>Object.keys(p.store.m.get('wk-'+p.uid).k);
(async()=>{const a=phone('anna','a'),b=phone('boris','b');a.uid='anna';b.uid='boris';await a.start();await b.start();
const say=async t=>(await a.E.seal(ks(),{t},null)).env,read=async e=>(await b.E.open(e)).o.t;
const e1=await say('one');assert.equal(await read(e1),'one');const first=D[kid('boris')].w;assert.equal(e1.k[kid('boris')].n,first.id);
W.go(6);await b.start();assert.equal(D[kid('boris')].w.id,first.id);                                    // not yet a week
W.go(2);await b.start();const second=D[kid('boris')].w;assert.notEqual(second.id,first.id);assert.deepEqual(ids(b).length,2);
assert.equal(await read(e1),'one');const e2=await say('two');assert.equal(e2.k[kid('boris')].n,second.id);assert.equal(await read(e2),'two');
W.go(9);await b.start();assert(!ids(b).includes(first.id));await assert.rejects(read(e1),/nokey/);       // the old key is erased, its messages do not open
assert.equal(await read(e2),'two');const now=D[kid('boris')].w;await say('three');
const no=async(w,why)=>{D[kid('boris')].w=w;await assert.rejects(say('x'),/KEY/,why)};
await no(second,'an older key');await no(undefined,'a hidden key');await no({...now,k:first.k},'a swapped key');await no({...now,t:now.t+1},'a changed time');
const x=phone('boris','x');x.uid='boris';const keep={...D};await x.start();const other=Object.keys(D).find(i=>i.startsWith('boris/')&&!(i in keep));const fake=D[other].w;delete D[other];await no(fake,'a key of another signer');
D[kid('boris')].w=now;assert.equal(await read(await say('four')),'four');
delete D[kid('boris')];W.go(2);await b.start();assert.equal(await read(await say('five')),'five');        // the server forgot the device: it registers again
console.log('ok')})().catch(e=>{console.error(e);process.exit(1)});
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_phone_changes_checks_and_erases(tmp_path):
    p = tmp_path / "phones.js"
    p.write_text(PHONES, encoding="utf-8")
    r = subprocess.run(["node", str(p), TC.E2E_JS], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-1500:]


def test_the_refusal_is_said_in_every_language():
    src = open(TC.__file__, encoding="utf-8").read()
    assert src.count('js=dict(key_bad="') == 3 and "floktron-wk-v1" in TC.E2E_JS and json.dumps(TC.E2E_JS)
