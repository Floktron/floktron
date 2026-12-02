# -*- coding: utf-8 -*-
"""FLOKTRON · notes.py — the «Notes» block of the desk (docs/DASHBOARD.md, «Notes»).

Paste text copied from a letter, a web page or a photo (the phone reads the text, you copy it), write a draft of a
letter, put #tags on it, find it later. Only on this computer, apart from the work data:
    data/notes/notes.json            the notes in use (at most 500)
    data/notes/archive/<year>.jsonl  notes not opened for 90 days go here by themselves; search finds them, one click
                                     brings one back
A note holds up to 5 000 characters; a longer paste becomes linked parts «1/2», «2/2». Texts are never in the
dashboard file and are loaded only when the block is opened. Texts are data, never commands; the page shows them as
plain text.

Translation of a note or a draft (also text typed in transliteration → Cyrillic, «translate into Russian»): by default nothing leaves the computer — the page copies the draft together with a request
«translate into …» for your AI assistant. A translation service can be switched on by the manager
(config.yaml → notes.translate: deepl, the key in the system store: `python3 scripts/secret_store.py set FLOKTRON_DEEPL`);
then the text of that note — only that text — goes to that service, and the answer becomes a new note «(LV)» next to it.

    python3 scripts/notes.py tidy      # move notes not opened for 90 days to the archive (the desk does it daily)
    python3 scripts/notes.py stats
"""
import datetime
import json
import os
import re
import secrets
import sys
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import durable  # noqa: E402

MAX_CHARS = 5000          # one note
MAX_PARTS = 10            # one paste: at most 10 linked parts (50 000 characters)
MAX_ACTIVE = 500          # notes in use; more → the oldest not pinned goes to the archive
ARCHIVE_DAYS = 90
MAX_TAGS = 10
KINDS = ("note", "draft")
SOURCES = ("", "mail", "site", "photo", "call", "other")
LANGS = ("lv", "en", "ru", "de", "lt", "et", "es", "it", "fr", "pl")
TAG_RX = re.compile(r"#([\w\-]{1,30})", re.UNICODE)
ID_RX = re.compile(r"^N-[0-9a-f]{10}$")
LOCK = threading.Lock()


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def _short(s, n):
    import lookalike                     # 0.68: no invisible characters (zero-width, direction marks) in a note
    s = lookalike.clean(str(s or "").replace("\r\n", "\n").replace("\r", "\n"))
    return s[:n]


def split_text(text, limit=MAX_CHARS):
    """Cut a long text into parts of at most `limit` characters, at a paragraph, line or sentence end when possible."""
    text = text.strip()
    parts = []
    while len(text) > limit:
        cut = -1
        for sep in ("\n\n", "\n", ". ", " "):
            i = text.rfind(sep, int(limit * 0.6), limit)
            if i > 0:
                cut = i + len(sep)
                break
        if cut <= 0:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


def tags_of(text, extra=()):
    seen = []
    for t in list(extra) + TAG_RX.findall(text or ""):
        t = _short(str(t).lstrip("#").lower(), 30)
        if t and re.match(r"^[\w\-]+$", t, re.UNICODE) and t not in seen:
            seen.append(t)
    return seen[:MAX_TAGS]


def title_of(text, n=70):
    """The first line without #tags, at most n characters (cut at a word, «…»)."""
    for line in (text or "").splitlines():
        line = re.sub(r"\s+", " ", TAG_RX.sub("", line)).strip()
        if line:
            if len(line) <= n:
                return line
            cut = line.rfind(" ", 0, n)
            return line[:cut if cut > n // 2 else n].rstrip(" ,.;:—-") + "…"
    return ""


class Store:
    def __init__(self, folder):
        self.dir = folder
        self.file = os.path.join(folder, "notes.json")
        self.arch = os.path.join(folder, "archive")

    # ---- files
    def load(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                d = json.load(f)
            return [n for n in d.get("notes", []) if isinstance(n, dict) and ID_RX.match(str(n.get("id", "")))]
        except (OSError, ValueError, AttributeError):
            return []

    def save(self, notes):
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "notes": notes}, f, ensure_ascii=False)
        durable.replace(tmp, self.file)

    def archived(self):
        out = []
        if not os.path.isdir(self.arch):
            return out
        for fn in sorted(os.listdir(self.arch)):
            if not re.match(r"^\d{4}\.jsonl$", fn):
                continue
            with open(os.path.join(self.arch, fn), encoding="utf-8") as f:
                for line in f:
                    try:
                        n = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(n, dict) and ID_RX.match(str(n.get("id", ""))):
                        out.append(n)
        best = {}
        for n in out:             # one file per year of creation, lines in time order: the last line of a note wins
            best[n["id"]] = n
        return [n for n in best.values() if not n.get("gone")]

    def _to_archive(self, notes):
        if not notes:
            return
        os.makedirs(self.arch, exist_ok=True)
        by_year = {}
        for n in notes:
            by_year.setdefault((n.get("ts_c") or now())[:4], []).append(n)
        for y, ns in by_year.items():
            with open(os.path.join(self.arch, f"{y}.jsonl"), "a", encoding="utf-8") as f:
                for n in ns:
                    f.write(json.dumps(dict(n, arch=now()), ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())

    # ---- operations (all under LOCK)
    def add(self, text, kind="note", src="", to="", tags=(), title=""):
        text = _short(text, MAX_CHARS * MAX_PARTS).strip()
        if not text:
            raise ValueError("empty")
        kind = kind if kind in KINDS else "note"
        src = src if src in SOURCES else ""
        parts = split_text(text)[:MAX_PARTS]
        grp = secrets.token_hex(5) if len(parts) > 1 else ""
        tg = tags_of(text, tags)
        t0 = _short(title, 120) or title_of(parts[0])
        made = []
        with LOCK:
            notes = self.load()
            for i, p in enumerate(parts):
                n = {"id": "N-" + secrets.token_hex(5), "kind": kind, "src": src, "to": _short(to, 200) if kind == "draft" else "",
                     "t": t0 if i == 0 else f"{t0} ({i + 1}/{len(parts)})", "x": p, "tags": tg, "pin": False,
                     "ts_c": now(), "ts_u": now(), "ts_o": now()}
                if grp:
                    n.update(grp=grp, i=i + 1, of=len(parts))
                made.append(n)
            notes = made + notes
            notes, out = self._cap(notes)
            self.save(notes)
        self._to_archive(out)
        return made

    def _cap(self, notes):
        if len(notes) <= MAX_ACTIVE:
            return notes, []
        pinned = [n for n in notes if n.get("pin")]
        rest = sorted([n for n in notes if not n.get("pin")], key=lambda n: n.get("ts_o") or "", reverse=True)
        room = max(0, MAX_ACTIVE - len(pinned))
        stay = {n["id"] for n in pinned + rest[:room]}
        return [n for n in notes if n["id"] in stay], [n for n in notes if n["id"] not in stay]

    def edit(self, nid, text=None, to=None, tags=None, title=None, kind=None, src=None):
        with LOCK:
            notes = self.load()
            n = next((x for x in notes if x["id"] == nid), None)
            if not n:
                raise KeyError(nid)
            if text is not None:
                text = str(text).strip()
                if not text or len(text) > MAX_CHARS:
                    raise ValueError("size")
                n["x"] = _short(text, MAX_CHARS)
                n["tags"] = tags_of(text, n.get("tags", []) if tags is None else tags)
                if not title:
                    n["t"] = title_of(text) if not n.get("grp") else n["t"]
            if tags is not None and text is None:
                n["tags"] = tags_of("", tags)
            if title:
                n["t"] = _short(title, 120)
            if to is not None and n.get("kind") == "draft":
                n["to"] = _short(to, 200)
            if kind in KINDS:
                n["kind"] = kind
            if src in SOURCES and src is not None:
                n["src"] = src
            n["ts_u"] = n["ts_o"] = now()
            self.save(notes)
            return n

    def flag(self, nid, **kw):
        with LOCK:
            notes = self.load()
            n = next((x for x in notes if x["id"] == nid), None)
            if not n:
                raise KeyError(nid)
            if "pin" in kw:
                n["pin"] = bool(kw["pin"])
            n["ts_o"] = now()
            self.save(notes)
            return n

    def archive(self, nid):
        with LOCK:
            notes = self.load()
            out = [n for n in notes if n["id"] == nid]
            if not out:
                raise KeyError(nid)
            self.save([n for n in notes if n["id"] != nid])
        self._to_archive(out)

    def restore(self, nid):
        a = next((n for n in self.archived() if n["id"] == nid), None)
        if not a:
            raise KeyError(nid)
        with LOCK:
            notes = self.load()
            if any(n["id"] == nid for n in notes):
                return
            n = {k: v for k, v in a.items() if k != "arch"}
            n["ts_o"] = now()
            notes, out = self._cap([n] + notes)
            self.save(notes)
        self._to_archive(out + [dict(a, gone=True)])          # the archive line is marked «back in use»

    def delete(self, nid):
        """0.65: delete for good — a note in use or in the archive (🗑 on every note, asks first).
        The text is really gone — removed from notes.json and every line of it from the archive files, nothing kept."""
        found = False
        with LOCK:
            notes = self.load()
            if any(n["id"] == nid for n in notes):
                self.save([n for n in notes if n["id"] != nid])
                found = True
            if os.path.isdir(self.arch):
                for fn in sorted(os.listdir(self.arch)):
                    if not re.match(r"^\d{4}\.jsonl$", fn):
                        continue
                    path = os.path.join(self.arch, fn)
                    with open(path, encoding="utf-8") as f:
                        lines = f.readlines()
                    keep = []
                    for line in lines:
                        try:
                            same = json.loads(line).get("id") == nid
                        except (ValueError, AttributeError):
                            same = False
                        if same:
                            found = True
                        else:
                            keep.append(line)
                    if len(keep) != len(lines):
                        tmp = path + ".tmp"
                        with open(tmp, "w", encoding="utf-8") as f:
                            f.writelines(keep)
                        durable.replace(tmp, path)
        if not found:
            raise KeyError(nid)

    def forget(self, nid):
        """Delete for good — a note in the archive (0.65: the text is really removed, see delete)."""
        self.delete(nid)

    def tidy(self, days=ARCHIVE_DAYS, today=None):
        today = today or datetime.datetime.now()
        lim = (today - datetime.timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
        with LOCK:
            notes = self.load()
            out = [n for n in notes if not n.get("pin") and (n.get("ts_o") or "") < lim]
            if out:
                self.save([n for n in notes if n not in out])
        self._to_archive(out)
        return len(out)

    def search(self, q="", tag="", arch=False, limit=200):
        q = (q or "").strip().lower()
        notes = self.load()
        pool = notes + ([dict(n, arch=n.get("arch") or True) for n in self.archived()] if (arch or q) else [])
        out = []
        for n in pool:
            if tag and tag not in n.get("tags", []):
                continue
            if arch and not q and not n.get("arch"):
                continue
            if q and q not in (n.get("t", "") + "\n" + n.get("x", "") + "\n" + n.get("to", "") + "\n" + " ".join(n.get("tags", []))).lower():
                continue
            out.append(n)
        out.sort(key=lambda n: (not n.get("pin"), bool(n.get("arch"))), reverse=False)
        tags = {}
        for n in notes:
            for t in n.get("tags", []):
                tags[t] = tags.get(t, 0) + 1
        return {"notes": out[:limit], "tags": dict(sorted(tags.items(), key=lambda kv: -kv[1])[:30]),
                "active": len(notes), "arch_n": len(self.archived()), "max": MAX_CHARS}


# ---- translation (off by default)
def translator(cfg):
    """None (default) or a function (text, lang) -> text. Only «deepl» is known; its key is in the system store."""
    name = str(((cfg or {}).get("notes") or {}).get("translate") or "").lower()
    if name != "deepl":
        return None
    import secret_store
    key = secret_store.get("FLOKTRON_DEEPL")
    if not key:
        return None

    def run(text, lang):
        import urllib.request
        host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
        body = urllib.parse.urlencode({"text": text, "target_lang": lang.upper() if lang != "en" else "EN-GB"}).encode()
        req = urllib.request.Request(f"https://{host}/v2/translate", data=body,
                                     headers={"Authorization": "DeepL-Auth-Key " + key, "Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=20) as r:  # nosec B310 - fixed https host
            d = json.loads(r.read(200000).decode("utf-8"))
        return str(d["translations"][0]["text"])
    return run


# ---- HTTP: one function for the desk and for any other local page
def http(store, method, path, body=None, tr=None):
    """(status, dict). path is '/notes?...' or '/notes'. The caller has checked host, origin and token already."""
    u = urllib.parse.urlparse(path)
    if u.path != "/notes":
        return 404, {"ok": False}
    if method == "GET":
        q = urllib.parse.parse_qs(u.query)
        g = lambda k: (q.get(k) or [""])[0][:100]  # noqa: E731
        d = store.search(g("q"), g("tag").lstrip("#").lower(), g("arch") == "1")
        d.update(ok=True, translate=bool(tr))
        return 200, d
    if not isinstance(body, dict):
        return 400, {"ok": False}
    op, nid = str(body.get("op", "")), str(body.get("id", ""))
    try:
        if op == "add":
            made = store.add(str(body.get("x", "")), str(body.get("kind", "note")), str(body.get("src", "")), str(body.get("to", "")),
                             [str(t) for t in (body.get("tags") or [])][:MAX_TAGS] if isinstance(body.get("tags"), list) else ())
            return 200, {"ok": True, "ids": [n["id"] for n in made]}
        if not ID_RX.match(nid):
            return 400, {"ok": False}
        if op == "edit":
            n = store.edit(nid, text=body.get("x"), to=body.get("to"), src=body.get("src"))
            return 200, {"ok": True, "note": n}
        if op in ("pin", "unpin", "open"):
            store.flag(nid, **({"pin": op == "pin"} if op != "open" else {}))
            return 200, {"ok": True}
        if op == "arch":
            store.archive(nid)
            return 200, {"ok": True}
        if op == "restore":
            store.restore(nid)
            return 200, {"ok": True}
        if op in ("forget", "del"):
            store.delete(nid)
            return 200, {"ok": True}
        if op == "translate":
            lang = str(body.get("lang", ""))
            if lang not in LANGS:
                return 400, {"ok": False}
            if not tr:
                return 409, {"ok": False, "why": "off"}
            src = next((n for n in store.load() if n["id"] == nid), None)
            if not src:
                return 404, {"ok": False}
            try:
                out = tr(src["x"], lang)
            except Exception:  # noqa: BLE001 - the service did not answer; nothing is changed
                return 502, {"ok": False, "why": "service"}
            made = store.add(out, src.get("kind", "note"), src.get("src", ""), src.get("to", ""), src.get("tags", []), f'{src.get("t", "")} ({lang.upper()})')
            return 200, {"ok": True, "ids": [n["id"] for n in made]}
    except KeyError:
        return 404, {"ok": False}
    except ValueError:
        return 400, {"ok": False}
    return 400, {"ok": False}


TX = {
    "en": dict(title="Notes", ph="Paste copied text or start writing… (⌘/Ctrl Enter — save)", add="＋ Note", draft="✉️ Draft letter",
               to="To (name or e-mail)", search="🔍 Search notes and the archive", arch="🗄 Archive", all="All", copy="📋 Copy",
               edit="✏️ Edit", save="Save", cancel="Cancel", toarch="🗄 To archive", back="↩ Back", forget="Delete for good", delete="🗑 Delete", del_ask="Delete this note for good? It cannot be brought back.",
               mail="✉️ Open in mail", tr="🌐 Translate", tr_ai="copied with a request for your AI assistant — paste it there",
               tr_done="translation added as a new draft", tr_err="the translation service did not answer — nothing changed",
               copied="copied", src={"": "—", "mail": "from a letter", "site": "from a web page", "photo": "text from a photo", "call": "from a call", "other": "other"},
               k_draft="draft letter", parts="will be {n} linked notes", empty="No notes yet — paste text above.",
               only_desk="Notes open on the desk on this computer (scripts/desk.py) — not in the file and not on the phone.",
               foot="Only on this computer, apart from the work data. Not opened for 90 days — to the archive by itself (search finds it). Up to 5 000 characters a note; longer — linked parts.",
               ask="Translate into {lang}. Business tone, keep names, numbers and dates exactly as they are. Only the translation:\n\n",
               err="not saved — is the desk running?", langs={"lv": "Latvian", "en": "English", "ru": "Russian", "de": "German", "lt": "Lithuanian", "et": "Estonian", "es": "Spanish", "it": "Italian", "fr": "French", "pl": "Polish"}),
    "ru": dict(title="Заметки", ph="Вставьте скопированный текст или начните писать… (⌘/Ctrl Enter — сохранить)", add="＋ Заметка", draft="✉️ Черновик письма",
               to="Кому (имя или e-mail)", search="🔍 Поиск по заметкам и архиву", arch="🗄 Архив", all="Все", copy="📋 Копировать",
               edit="✏️ Изменить", save="Сохранить", cancel="Отмена", toarch="🗄 В архив", back="↩ Вернуть", forget="Удалить насовсем", delete="🗑 Удалить", del_ask="Удалить заметку насовсем? Вернуть будет нельзя.",
               mail="✉️ Открыть в почте", tr="🌐 Перевести", tr_ai="скопировано с просьбой для ИИ-помощника — вставьте ему",
               tr_done="перевод добавлен новым черновиком", tr_err="служба перевода не ответила — ничего не изменилось",
               copied="скопировано", src={"": "—", "mail": "из письма", "site": "с сайта", "photo": "текст с фото", "call": "со звонка", "other": "другое"},
               k_draft="черновик письма", parts="будет {n} связанных заметки", empty="Заметок пока нет — вставьте текст выше.",
               only_desk="Заметки открываются в пульте на этом компьютере — не в файле и не на телефоне.",
               foot="Только на этом компьютере, отдельно от рабочих данных. Не открывали 90 дней — уходят в архив сами (поиск находит и там). До 5 000 знаков в заметке, длиннее — связанные части.",
               ask="Переведи на {lang}. Деловой тон, имена, числа и даты оставь как есть. Только перевод:\n\n",
               err="не сохранилось — пульт запущен?", langs={"lv": "латышский", "en": "английский", "ru": "русский", "de": "немецкий", "lt": "литовский", "et": "эстонский", "es": "испанский", "it": "итальянский", "fr": "французский", "pl": "польский"}),
    "lv": dict(title="Piezīmes", ph="Ielīmējiet nokopētu tekstu vai sāciet rakstīt… (⌘/Ctrl Enter — saglabāt)", add="＋ Piezīme", draft="✉️ Vēstules melnraksts",
               to="Kam (vārds vai e-pasts)", search="🔍 Meklēt piezīmēs un arhīvā", arch="🗄 Arhīvs", all="Visas", copy="📋 Kopēt",
               edit="✏️ Labot", save="Saglabāt", cancel="Atcelt", toarch="🗄 Uz arhīvu", back="↩ Atgriezt", forget="Dzēst pavisam", delete="🗑 Dzēst", del_ask="Dzēst piezīmi pavisam? To nevarēs atjaunot.",
               mail="✉️ Atvērt pastā", tr="🌐 Tulkot", tr_ai="nokopēts ar lūgumu AI palīgam — ielīmējiet tam",
               tr_done="tulkojums pievienots kā jauns melnraksts", tr_err="tulkošanas serviss neatbildēja — nekas nav mainīts",
               copied="nokopēts", src={"": "—", "mail": "no vēstules", "site": "no vietnes", "photo": "teksts no foto", "call": "no zvana", "other": "cits"},
               k_draft="vēstules melnraksts", parts="būs {n} saistītas piezīmes", empty="Piezīmju vēl nav — ielīmējiet tekstu augšā.",
               only_desk="Piezīmes atveras pultī šajā datorā — ne failā un ne telefonā.",
               foot="Tikai šajā datorā, atsevišķi no darba datiem. Neatvērtas 90 dienas — arhīvā pašas (meklēšana atrod). Līdz 5 000 zīmēm piezīmē, garāks — saistītas daļas.",
               ask="Pārtulko {lang} valodā. Lietišķs tonis, vārdus, skaitļus un datumus atstāj kā ir. Tikai tulkojumu:\n\n",
               err="nav saglabāts — vai pults strādā?", langs={"lv": "latviešu", "en": "angļu", "ru": "krievu", "de": "vācu", "lt": "lietuviešu", "et": "igauņu", "es": "spāņu", "it": "itāļu", "fr": "franču", "pl": "poļu"}),
}


def card_html(lang="en"):
    """The block in the dashboard file: only a frame. The texts come from the desk when the block is opened."""
    import html
    L = TX.get(lang, TX["en"])
    return (f'<div data-c="notes" id="notes" class="card w12"><h3>🗒 {html.escape(L["title"])}</h3>'
            f'<div id="notes-app"><p class="sub">{html.escape(L["only_desk"])}</p></div></div>')


def page_bits(lang="en"):
    c = json.dumps(TX.get(lang, TX["en"]), ensure_ascii=False).replace("<", "\\u003c")
    return f'<script id="notes-tx" type="application/json">{c}</script>'


JS = r"""(function(){var app=document.getElementById('notes-app');if(!app)return;
var tok=document.body.getAttribute('data-desk')||document.body.getAttribute('data-t');if(!tok)return;
var X={};try{X=JSON.parse(document.getElementById('notes-tx').textContent)}catch(e){return}
var HDR=window.__notesHdr||'X-Floktron-Desk';   /* another local page may name its own token header */
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function api(m,b,q){var o={method:m,headers:{}};o.headers[HDR]=tok;if(b){o.headers['Content-Type']='application/json';o.body=JSON.stringify(b)}
 return fetch('/notes'+(q||''),o).then(function(r){return r.json().then(function(d){d.status=r.status;return d})})}
var S={q:'',tag:'',arch:false,kind:'note',edit:null},D=null,loaded=false;
function toast(t){var x=el('div','nt-toast',t);document.body.appendChild(x);setTimeout(function(){x.remove()},2600)}
function copy(t){(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){toast(X.copied)},function(){var a=el('textarea');a.value=t;document.body.appendChild(a);a.select();try{document.execCommand('copy');toast(X.copied)}catch(e){}a.remove()})}
app.textContent='';
var ta=el('textarea','nt-new');ta.placeholder=X.ph;ta.maxLength=50000;app.appendChild(ta);
var cnt=el('div','nt-cnt','');app.appendChild(cnt);
var bar=el('div','nt-bar');app.appendChild(bar);
var bAdd=el('button','nt-b pri',X.add),bDr=el('button','nt-b',X.draft);bAdd.type=bDr.type='button';
var src=el('select','nt-sel');Object.keys(X.src).forEach(function(k){var o=el('option',null,X.src[k]);o.value=k;src.appendChild(o)});
var to=el('input','nt-to');to.placeholder=X.to;to.maxLength=200;to.style.display='none';
var qi=el('input','nt-q');qi.placeholder=X.search;qi.maxLength=100;var bAr=el('button','nt-b',X.arch);bAr.type='button';
[bAdd,bDr,src,to,qi,bAr].forEach(function(x){bar.appendChild(x)});
var tags=el('div','nt-tags');app.appendChild(tags);var list=el('div','nt-list');app.appendChild(list);app.appendChild(el('p','nt-foot',X.foot));
function cntUpd(){var n=ta.value.length;cnt.textContent=n?(n.toLocaleString()+' / '+(5000).toLocaleString()+(n>5000?' · '+X.parts.replace('{n}',Math.ceil(n/5000)):'')):'';cnt.className='nt-cnt'+(n>5000?' over':'')}
ta.addEventListener('input',cntUpd);
bDr.onclick=function(){S.kind=S.kind==='draft'?'note':'draft';bDr.classList.toggle('on',S.kind==='draft');to.style.display=S.kind==='draft'?'':'none';ta.focus()};
function add(){var x=ta.value.trim();if(!x)return;bAdd.disabled=true;api('POST',{op:'add',x:x,kind:S.kind,src:src.value,to:to.value}).then(function(d){bAdd.disabled=false;if(!d.ok)throw 0;ta.value='';to.value='';cntUpd();if(S.kind==='draft')bDr.click();load()}).catch(function(){bAdd.disabled=false;alert(X.err)})}
bAdd.onclick=add;ta.addEventListener('keydown',function(e){if(e.key==='Enter'&&(e.metaKey||e.ctrlKey)){e.preventDefault();add()}});
var tm=null;qi.addEventListener('input',function(){clearTimeout(tm);tm=setTimeout(function(){S.q=qi.value;load()},250)});
bAr.onclick=function(){S.arch=!S.arch;bAr.classList.toggle('on',S.arch);load()};
function op(b,after){return api('POST',b).then(function(d){if(!d.ok&&d.status!==409)throw d;if(after)after(d);return d}).catch(function(d){if(d&&d.status===502)alert(X.tr_err);else if(d&&d.status!==409)alert(X.err);throw d})}
function trMenu(n,btn){var m=el('div','wmenu');Object.keys(X.langs).forEach(function(k){var b=el('button',null,X.langs[k]);b.type='button';b.onclick=function(){m.remove();
  if(D&&D.translate)op({op:'translate',id:n.id,lang:k},function(){toast(X.tr_done);load()});else{copy(X.ask.replace('{lang}',X.langs[k])+n.x);toast(X.tr_ai)}};m.appendChild(b)});
 document.body.appendChild(m);var r=btn.getBoundingClientRect();m.style.top=(window.scrollY+r.bottom+4)+'px';m.style.left=(window.scrollX+r.left)+'px';
 setTimeout(function(){document.addEventListener('click',function c(e){if(!m.contains(e.target)){m.remove();document.removeEventListener('click',c)}})},0)}
function card(n){var c=el('div','nt'+(n.pin?' pin':'')+(n.arch?' arch':''));var h=el('h4');if(n.pin)h.appendChild(el('span','pi','📌 '));h.appendChild(el('span','tt',n.t||''));
 h.appendChild(el('span','when',(n.ts_u||'').slice(5).replace(/^(\d\d)-(\d\d)/,'$2.$1')));c.appendChild(h);
 var m=el('div','meta');m.appendChild(el('span','kind'+(n.kind==='draft'?' dr':''),n.kind==='draft'?X.k_draft:(X.src[n.src||'']||'—')));
 if(n.to)m.appendChild(el('span',null,'→ '+n.to));(n.tags||[]).forEach(function(t){var a=el('a','nt-t','#'+t);a.onclick=function(){S.tag=t;load()};m.appendChild(a)});
 if(n.of)m.appendChild(el('span',null,n.i+'/'+n.of));m.appendChild(el('span',null,(n.x||'').length.toLocaleString()+' / 5 000'));c.appendChild(m);
 if(S.edit===n.id){var e=el('textarea','nt-new');e.value=n.x;e.maxLength=5000;c.appendChild(e);var a=el('div','acts');var s=el('button','nt-b pri',X.save),k=el('button','nt-b',X.cancel);
  s.onclick=function(){op({op:'edit',id:n.id,x:e.value},function(){S.edit=null;load()})};k.onclick=function(){S.edit=null;draw()};a.appendChild(s);a.appendChild(k);c.appendChild(a);return c}
 var p=el('p','nt-x',n.x||'');p.onclick=function(){p.classList.toggle('open');if(!n.arch)api('POST',{op:'open',id:n.id})};c.appendChild(p);
 var a=el('div','acts');function b(t,f){var x=el('button','nt-b',t);x.type='button';x.onclick=function(){f(x)};a.appendChild(x)}
 if(n.arch){b(X.back,function(){op({op:'restore',id:n.id},load)});b(X.forget,function(){if(confirm(X.del_ask||X.forget+'?'))op({op:'del',id:n.id},load)})}
 else{b(n.pin?'📍':'📌',function(){op({op:n.pin?'unpin':'pin',id:n.id},load)});b(X.copy,function(){copy(n.x)});
  b(X.tr,function(x){trMenu(n,x)});
  if(n.kind==='draft'){b(X.mail,function(){var t=/^[^@\s<>]+@[^@\s<>]+\.[a-z]{2,}$/i.test(n.to||'')?encodeURIComponent(n.to):'';
   location.href='mailto:'+t+'?subject='+encodeURIComponent((n.t||'').slice(0,120))+'&body='+encodeURIComponent((n.x||'').slice(0,1800))})}
  b(X.edit,function(){S.edit=n.id;draw()});b(X.toarch,function(){op({op:'arch',id:n.id},load)});b(X.delete||'🗑',function(){if(confirm(X.del_ask||'?'))op({op:'del',id:n.id},load)})}
 c.appendChild(a);return c}
function draw(){if(!D)return;tags.textContent='';var all=el('a','nt-tag'+(S.tag?'':' on'),X.all+' '+D.active);all.onclick=function(){S.tag='';load()};tags.appendChild(all);
 Object.keys(D.tags||{}).forEach(function(t){var a=el('a','nt-tag'+(S.tag===t?' on':''),'#'+t+' '+D.tags[t]);a.onclick=function(){S.tag=S.tag===t?'':t;load()};tags.appendChild(a)});
 bAr.textContent=X.arch+' ('+D.arch_n+')';list.textContent='';if(!D.notes.length)list.appendChild(el('p','sub',X.empty));D.notes.forEach(function(n){list.appendChild(card(n))})}
function load(){var q='?q='+encodeURIComponent(S.q)+'&tag='+encodeURIComponent(S.tag)+(S.arch?'&arch=1':'');api('GET',null,q).then(function(d){if(!d.ok)throw 0;D=d;draw()}).catch(function(){list.textContent='';list.appendChild(el('p','sub',X.err))})}
function maybe(){if(loaded)return;var r=app.getBoundingClientRect();if(r.width>0){loaded=true;load()}}
if(window.IntersectionObserver){new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting)maybe()})}).observe(app)}else maybe();
document.addEventListener('click',function(){setTimeout(maybe,50)});maybe()})();"""

CSS = """
.nt-new{width:100%;min-height:74px;border:1px dashed #8B5CF6;border-radius:12px;padding:10px 12px;font-family:inherit;font-size:14px;line-height:1.45;background:var(--bg);color:var(--ink);resize:vertical;box-sizing:border-box}
.nt-cnt{font-size:12px;color:var(--mut);text-align:right;min-height:14px}.nt-cnt.over{color:#b7791f;font-weight:600}
.nt-bar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:6px 0 12px}
.nt-q,.nt-to,.nt-sel{border:1px solid var(--line);border-radius:10px;padding:8px 10px;font-family:inherit;font-size:14px;background:var(--card);color:var(--ink)}.nt-q{flex:1;min-width:180px}
.nt-b{border:1px solid var(--line);background:var(--card);border-radius:10px;padding:7px 11px;font:600 13px inherit;font-family:inherit;cursor:pointer;color:var(--ink)}
.nt-b.pri,.nt-b.on{background:#8B5CF6;border-color:#8B5CF6;color:#fff}
.nt-tags{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}.nt-tag{font-size:12.5px;padding:4px 10px;border-radius:999px;background:var(--bg);color:var(--mut);font-weight:600;cursor:pointer}
.nt-tag.on{background:#8B5CF6;color:#fff}
.nt-list{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}
.nt{border:1px solid var(--line);border-radius:14px;padding:11px 12px;display:flex;flex-direction:column;gap:6px;background:var(--card);min-width:0}
.nt.pin{border-color:#8B5CF6;box-shadow:inset 3px 0 0 #8B5CF6}.nt.arch{opacity:.75}
.nt h4{margin:0;font-size:14.5px;display:flex;gap:6px;align-items:baseline}.nt h4 .tt{overflow-wrap:anywhere}.nt h4 .when{margin-left:auto;font-size:12px;color:var(--mut);font-weight:500;white-space:nowrap}
.nt-x{margin:0;font-size:13.5px;line-height:1.45;white-space:pre-wrap;overflow-wrap:anywhere;max-height:84px;overflow:hidden;cursor:pointer}.nt-x.open{max-height:none}
.nt .meta{font-size:12px;color:var(--mut);display:flex;gap:8px;flex-wrap:wrap;align-items:center}.nt-t{color:#8B5CF6;cursor:pointer}
.nt .acts{display:flex;gap:6px;flex-wrap:wrap}.nt .acts .nt-b{padding:5px 9px;font-size:12.5px}
.nt .kind{font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px;background:#e8f0fa;color:#2b6cb0}.nt .kind.dr{background:#fdf3e1;color:#b7791f}
.nt-foot{font-size:12.5px;color:var(--mut);margin:10px 0 0}
.nt-toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#14213a;color:#fff;padding:10px 16px;border-radius:12px;font-size:14px;z-index:99;box-shadow:0 8px 24px rgba(0,0,0,.25)}
"""


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="FLOKTRON notes")
    ap.add_argument("cmd", choices=["tidy", "stats"])
    ap.add_argument("--data", default=os.path.join(os.path.dirname(HERE), "data"))
    a = ap.parse_args(argv)
    st = Store(os.path.join(a.data, "notes"))
    if a.cmd == "tidy":
        print("to the archive:", st.tidy())
    else:
        d = st.search()
        print(f"in use: {d['active']} · archive: {d['arch_n']} · tags: {len(d['tags'])}")
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401
    sys.exit(main())
