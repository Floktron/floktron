# -*- coding: utf-8 -*-
"""FLOKTRON · about_me.py — «👤 About me»: every person (the manager too) fills in a few lines about themselves, so the
others know whom they are talking to.

What a person writes on /m/me (only about themselves, only on their own page):
  • their name and surname — the name EVERYONE sees in the app (instead of the one written when the person was added;
    the manager still sees that one in «Team»),
  • how to address them («John», «Mr Doe»),
  • position / what they do («crew leader, tiling»),
  • a phone and an e-mail for work contact (optional — only what the person wants the others to see),
  • a few lines about themselves (up to 300 characters).

Who sees it: the people who may write to them in the team chat (the list «Write privately») and the manager in «👥 Team».
The role in the team stays with the manager. A name already used by another person is refused. Kept in <data>/profiles.json, next to the team chat base;
deleted together with the person (forget). No photos, no addresses, nothing else is asked."""
import json
import os
import re
import threading

import channels as C

FIELDS = {"name": 60, "call": 40, "title": 60, "phone": 30, "email": 80, "about": 300, "skills": 300, "lic": 200, "hobby": 200, "hobby_show": 1}
LONG = ("about", "skills", "lic", "hobby")
PHOTO_MAX = 90000
LOCK = threading.Lock()
PHONE_RX = re.compile(r"^\+?[\d\s\-()]{5,30}$")
MAIL_RX = re.compile(r"^[^@\s<>\"]{1,64}@[^@\s<>\"]{1,190}\.[A-Za-z]{2,24}$")

TX = {
    "ru": dict(take="📤 Забрать карточку", take_h="Забрать карточку с собой", take_s="Файл сохраняется у вас. Вы сами решаете, кому его отдать: в другой фирме на FLOKTRON его заносят кнопкой «📥 Занести из файла» в «О себе». Часы, оплаты, переписка и роль в файл не попадают.", take_what="Что взять в файл, кроме имени, должности, навыков и лицензий", t_contacts="телефон и e-mail", t_photo="фото", t_hobby="хобби", take_json="⬇️ Файл FLOKTRON", take_vcf="⬇️ Визитка (vCard) для телефона и почты", imp="📥 Занести из файла", imp_s="Файл карточки FLOKTRON из другой фирмы. Поля заполнятся — проверьте и нажмите «Сохранить».", imp_ok="✓ Поля заполнены из файла — проверьте и нажмите «Сохранить»", skills="Специальности и навыки — что умеете", lic="Лицензии и допуски", hobby="Хобби и интересы", hobby_show="показывать хобби другим", photo="Фото или аватар", photo_pick="📷 Выбрать фото", photo_del="Убрать фото", photo_ok="✓ Фото сохранено", edit="✏️ Изменить", card_h="Ваша карточка — так её видят другие", card_empty="Карточка пока пустая. Нажмите «✏️ Изменить» и расскажите о себе.", other_h="Карточка участника", f_title="Должность", f_contacts="Контакты", f_about="О себе", f_skills="Специальности и навыки", f_lic="Лицензии и допуски", f_hobby="Хобби", write="✉️ Написать лично", title="👤 О себе", sub="Это видят люди, которые могут вам писать в «Связи», и управляющий в «Команде». Заполните только то, что хотите показать. Роль в команде меняет управляющий.",
               name="Рабочее имя — так вас видят коллеги", name_h="Можно никнейм. Имя и фамилию из договора видят только управляющий и бухгалтер.", nick_warn="Рабочее имя похоже на ваше настоящее — по нему вас легко узнать. Можно оставить или сменить.", call="Как к вам обращаться", title_f="Должность или чем занимаетесь", phone="Телефон для работы", email="E-mail для работы",
               about="Пара строк о себе", save="Сохранить", saved="✓ Сохранено", back="← Сегодня", role="Роль в команде",
               err={"name": "Имя: от 2 знаков, и такое (или похожее на вид) имя не должно быть у другого человека", "reserved": "Такое имя нельзя: оно похоже на должность или систему (управляющий, бухгалтер, FLOKTRON)", "mixed": "В одном слове смешаны латинские и русские буквы — напишите одним алфавитом", "phone": "Телефон: только цифры, пробелы, + - ( )", "email": "E-mail выглядит неверно", "photo": "Фото не подошло — выберите снимок JPG или PNG", "file": "Это не файл карточки FLOKTRON", "bad": "Не сохранилось — обновите страницу", "locked": "Вход заперт — обновите страницу и подтвердите Face ID"}),
    "en": dict(take="📤 Take my card", take_h="Take the card with you", take_s="The file is saved with you. You decide whom to give it to: in another company on FLOKTRON it is put in with «📥 Fill in from a file» in «About me». Hours, pay, messages and the role never go into the file.", take_what="What to put in the file besides the name, position, trades and licences", t_contacts="phone and e-mail", t_photo="photo", t_hobby="hobbies", take_json="⬇️ FLOKTRON file", take_vcf="⬇️ Contact card (vCard) for the phone and mail", imp="📥 Fill in from a file", imp_s="A FLOKTRON card file from another company. The fields are filled in — check them and press «Save».", imp_ok="✓ The fields are filled in from the file — check them and press «Save»", skills="Trades and skills — what you can do", lic="Licences and permits", hobby="Hobbies and interests", hobby_show="show my hobbies to the others", photo="Photo or avatar", photo_pick="📷 Choose a photo", photo_del="Remove the photo", photo_ok="✓ Photo saved", edit="✏️ Change", card_h="Your card — the others see it so", card_empty="The card is empty yet. Press «✏️ Change» and tell about yourself.", other_h="Member card", f_title="Position", f_contacts="Contacts", f_about="About", f_skills="Trades and skills", f_lic="Licences and permits", f_hobby="Hobbies", write="✉️ Write privately", title="👤 About me", sub="The people who may write to you in the team chat and the manager in «Team» see this. Fill in only what you want to show. The role in the team is changed by the manager.",
               name="Work name — your colleagues see you so", name_h="A nickname is fine. The name and surname from the contract are seen only by the manager and the accountant.", nick_warn="The work name looks like your real name — it is easy to recognise you by it. You may keep it or change it.", call="How to address you", title_f="Position or what you do", phone="Work phone", email="Work e-mail",
               about="A few lines about yourself", save="Save", saved="✓ Saved", back="← Today", role="Role in the team",
               err={"name": "Name: 2 characters or more, and not the name (or a look-alike) of another person", "reserved": "This name is not allowed: it looks like a position or the system (manager, accountant, FLOKTRON)", "mixed": "One word mixes Latin and Cyrillic letters — write it in one alphabet", "phone": "Phone: digits, spaces, + - ( ) only", "email": "The e-mail does not look right", "photo": "The photo did not fit — choose a JPG or PNG picture", "file": "This is not a FLOKTRON card file", "bad": "Not saved — reload the page", "locked": "Sign-in locked — reload the page and confirm"}),
    "lv": dict(take="📤 Paņemt kartīti", take_h="Paņemt kartīti līdzi", take_s="Fails tiek saglabāts pie jums. Jūs pats izlemjat, kam to dot: citā uzņēmumā ar FLOKTRON to ievada ar «📥 Ievadīt no faila» sadaļā «Par mani». Stundas, maksājumi, sarakste un loma failā nenonāk.", take_what="Ko ielikt failā bez vārda, amata, prasmēm un licencēm", t_contacts="tālrunis un e-pasts", t_photo="foto", t_hobby="hobiji", take_json="⬇️ FLOKTRON fails", take_vcf="⬇️ Vizītkarte (vCard) tālrunim un pastam", imp="📥 Ievadīt no faila", imp_s="FLOKTRON kartītes fails no cita uzņēmuma. Lauki tiks aizpildīti — pārbaudiet un nospiediet «Saglabāt».", imp_ok="✓ Lauki aizpildīti no faila — pārbaudiet un nospiediet «Saglabāt»", skills="Specialitātes un prasmes — ko protat", lic="Licences un atļaujas", hobby="Hobiji un intereses", hobby_show="rādīt hobijus citiem", photo="Foto vai avatārs", photo_pick="📷 Izvēlēties foto", photo_del="Noņemt foto", photo_ok="✓ Foto saglabāts", edit="✏️ Mainīt", card_h="Jūsu kartīte — tā to redz citi", card_empty="Kartīte vēl tukša. Nospiediet «✏️ Mainīt» un pastāstiet par sevi.", other_h="Dalībnieka kartīte", f_title="Amats", f_contacts="Kontakti", f_about="Par sevi", f_skills="Specialitātes un prasmes", f_lic="Licences un atļaujas", f_hobby="Hobiji", write="✉️ Rakstīt personīgi", title="👤 Par mani", sub="To redz cilvēki, kas var jums rakstīt čatā, un vadītājs «Komandā». Aizpildiet tikai to, ko vēlaties rādīt. Lomu komandā maina vadītājs.",
               name="Darba vārds — tā jūs redz kolēģi", name_h="Var būt segvārds. Vārdu un uzvārdu no līguma redz tikai vadītājs un grāmatvedis.", nick_warn="Darba vārds līdzinās jūsu īstajam — pēc tā jūs viegli atpazīt. Varat atstāt vai mainīt.", call="Kā jūs uzrunāt", title_f="Amats vai ar ko nodarbojaties", phone="Darba tālrunis", email="Darba e-pasts",
               about="Pāris rindas par sevi", save="Saglabāt", saved="✓ Saglabāts", back="← Šodien", role="Loma komandā",
               err={"name": "Vārds: no 2 zīmēm, un tas nedrīkst būt (vai izskatīties pēc) cita cilvēka vārda", "reserved": "Šāds vārds nav atļauts: tas līdzinās amatam vai sistēmai (vadītājs, grāmatvedis, FLOKTRON)", "mixed": "Vienā vārdā sajauktas latīņu un kirilicas burti — rakstiet vienā alfabētā", "phone": "Tālrunis: tikai cipari, atstarpes, + - ( )", "email": "E-pasts neizskatās pareizs", "photo": "Foto neder — izvēlieties JPG vai PNG attēlu", "file": "Tas nav FLOKTRON kartītes fails", "bad": "Nesaglabājās — atjaunojiet lapu", "locked": "Ieeja slēgta — atjaunojiet lapu un apstipriniet"}),
}


def tx(cfg):
    return TX.get(C.lang_of(cfg)) or TX["en"]


def path(cfg):
    return os.path.join(C.data_dir(cfg), "profiles.json")


def _read(cfg):
    try:
        with open(path(cfg), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(cfg, d):
    C._write_json(path(cfg), d)                          # durable replace, 600


def _clean(v, n):
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(v or "")).strip()[:n]


_NAMES = {}


def names(cfg):
    """{id: the name the person gave themselves} — read again only when the file changes (channels.ccfg asks often)."""
    p = path(cfg)
    try:
        st = os.stat(p)
        k = (st.st_ino, st.st_mtime_ns, st.st_size)
    except OSError:
        return {}
    hit = _NAMES.get(p)
    if hit and hit[0] == k:
        return hit[1]
    out = {str(i): _clean(v.get("name"), FIELDS["name"]) for i, v in _read(cfg).items() if isinstance(v, dict) and _clean(v.get("name"), FIELDS["name"])}
    _NAMES[p] = (k, out)
    return out


def get(cfg, pid):
    """{call, title, phone, email, about} — empty strings where nothing is written."""
    p = _read(cfg).get(str(pid)) or {}
    out = {k: _clean(p.get(k), n) for k, n in FIELDS.items()}
    out["hobby_show"] = "1" if p.get("hobby_show") in ("1", 1, True) else ""
    out["photo"] = has_photo(cfg, pid)
    return out


def photo_path(cfg, pid):
    """<data>/profile_photos/<fingerprint of the id>.jpg — the name never comes from the request itself, and the path is
    checked to stay inside the folder."""
    import hashlib
    base = os.path.normpath(os.path.join(C.data_dir(cfg), "profile_photos"))
    full = os.path.normpath(os.path.join(base, hashlib.sha256(str(pid).encode("utf-8")).hexdigest()[:32] + ".jpg"))
    if not full.startswith(base + os.sep):
        raise ValueError("photo path")
    return full


def has_photo(cfg, pid):
    return os.path.isfile(photo_path(cfg, pid))


def save_photo(cfg, pid, b64):
    """A small JPEG the page made from the picture (256 px). Only a JPEG, only small; "" removes it."""
    import base64
    pp = photo_path(cfg, pid)
    if not b64:
        try:
            os.remove(pp)
        except OSError:
            pass
        return 200, {"ok": True}
    try:
        raw = base64.b64decode(str(b64).split(",", 1)[-1], validate=True)
    except (ValueError, TypeError):
        return 400, {"ok": False, "error": "photo"}
    if not raw.startswith(b"\xff\xd8\xff") or len(raw) > PHOTO_MAX or len(raw) < 200:
        return 400, {"ok": False, "error": "photo"}
    os.makedirs(os.path.dirname(pp), exist_ok=True)
    tmp = pp + ".tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    import durable
    durable.replace(tmp, pp)
    try:
        os.chmod(pp, 0o600)
    except OSError:
        pass
    return 200, {"ok": True}


def all_(cfg):
    return {k: get(cfg, k) for k in _read(cfg)}


# 1.1.5: a work name must not pass for a position or the system (in RU / LV / EN, compared «by eye»)
RESERVED = ("admin", "manager", "boss", "floktron", "system", "support", "accountant", "moderator", "owner",
            "управляющ", "админ", "руководител", "начальник", "бухгалтер", "систем", "поддержк", "модератор", "директор",
            "vaditaj", "administr", "gramatved", "sistem", "atbalst", "director", "direktor")


def _plain(s):
    import lookalike
    return lookalike._plain(s)


def _book(cfg, pid):
    """The name in the books — what the manager wrote when the person was added (config.yaml / team.json)."""
    u = (C.ccfg(cfg)["people"] or {}).get(str(pid)) or {}
    return str(u.get("name_book") or u.get("name") or "")


def nick_error(name, others=(), book=""):
    """'' or the error key for a work name: a position/system word, two alphabets in one word, a look-alike of another
    person's name. The person's own name in the books is always allowed."""
    import lookalike
    if book and _plain(name) == _plain(book):
        return ""
    if lookalike.mixed(name):
        return "mixed"
    sk = lookalike.skeleton(name)
    if any(lookalike.skeleton(w) in sk for w in RESERVED):
        return "reserved"
    if lookalike.looks_like(name, [o for o in others if o]):
        return "name"
    return ""


def resembles_book(name, book):
    """The work name gives the person away: a word of the real name (3+ letters) is inside it, compared «by eye»."""
    import lookalike
    if not name or not book or _plain(name) == _plain(book):
        return False
    sk = lookalike.skeleton(name)
    return any(len(w) >= 3 and lookalike.skeleton(w) in sk for w in str(book).split())


def save(cfg, pid, d):
    """The person's own lines → (status, dict). Only the fields above; an empty field is removed."""
    if not isinstance(d, dict):
        return 400, {"ok": False, "error": "bad"}
    rec = {k: _clean(d.get(k), n) for k, n in FIELDS.items() if k != "hobby_show"}
    for k in LONG:
        rec[k] = _clean(str(d.get(k) or "").replace("\r\n", "\n"), FIELDS[k])
    rec["hobby_show"] = "1" if d.get("hobby_show") in (True, "1", 1, "on") else ""
    if rec["name"]:
        rec["name"] = re.sub(r"\s+", " ", rec["name"])
        others = set()
        for k, v in (C.ccfg(cfg)["people"] or {}).items():
            if str(k) != str(pid):
                others |= {str((v or {}).get("name") or "").strip().lower(), str((v or {}).get("name_book") or "").strip().lower()}
        if len(rec["name"]) < 2 or rec["name"].lower() in others:
            return 400, {"ok": False, "error": "name"}
        err = nick_error(rec["name"], others, book=_book(cfg, pid))      # 1.1.5: work names — no posts, no mixed alphabets, no twins
        if err:
            return 400, {"ok": False, "error": err}
    if rec["phone"] and not PHONE_RX.match(rec["phone"]):
        return 400, {"ok": False, "error": "phone"}
    if rec["email"] and not MAIL_RX.match(rec["email"]):
        return 400, {"ok": False, "error": "email"}
    with LOCK:
        all_p = _read(cfg)
        rec = {k: v for k, v in rec.items() if v}
        if rec:
            all_p[str(pid)] = rec
        else:
            all_p.pop(str(pid), None)
        _write(cfg, all_p)
    return 200, {"ok": True}


def drop_name(cfg, pid):
    """0.99.90: the manager gave the person another name in «Team» — the own name is removed, the rest of the card stays."""
    d = _read(cfg)
    r = d.get(str(pid))
    if isinstance(r, dict) and r.get("name"):
        r.pop("name", None)
        _write(cfg, d)


def forget(cfg, pid):
    with LOCK:
        all_p = _read(cfg)
        if all_p.pop(str(pid), None) is not None:
            _write(cfg, all_p)
    save_photo(cfg, pid, "")


def line(p):
    """One short line for lists: «title · phone»."""
    return " · ".join(x for x in ((p or {}).get("title"), (p or {}).get("phone")) if x)


CARD_KEYS = ("name", "call", "title", "about", "skills", "lic")


def card_file(cfg, pid, take=()):
    """The card a person takes with them (a FLOKTRON file): only what they wrote about themselves. Contacts, photo and
    hobbies — only when ticked. Hours, pay, messages, the role and the groups never go into it."""
    import base64
    import datetime
    p = get(cfg, pid)
    u = C.people(cfg).get(str(pid)) or {}
    out = {"floktron_card": 1, "made": datetime.date.today().isoformat(), "language": C.lang_of(cfg)}
    out.update({k: p[k] for k in CARD_KEYS if p[k]})
    out.setdefault("name", str(u.get("name") or ""))
    if "contacts" in take:
        out.update({k: p[k] for k in ("phone", "email") if p[k]})
    if "hobby" in take and p["hobby"]:
        out["hobby"] = p["hobby"]
    if "photo" in take and p["photo"]:
        with open(photo_path(cfg, pid), "rb") as f:
            out["photo"] = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")
    return out


def _vesc(v):
    return str(v or "").replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _vfold(line):
    """vCard lines are folded at 75 octets (RFC 6350 3.2): the next piece starts with a space."""
    b, out = line.encode("utf-8"), []
    while len(b) > 75:
        n = 75
        while n > 1 and (b[n] & 0xC0) == 0x80:                # never inside a character
            n -= 1
        out.append(b[:n].decode("utf-8"))
        b = b" " + b[n:]
    out.append(b.decode("utf-8"))
    return "\r\n".join(out)


def card_vcf(cfg, pid, take=()):
    """The same card as a contact card (vCard 3.0) — phones, mail programs and address books read it."""
    c = card_file(cfg, pid, take)
    name = c.get("name") or str(pid)
    parts = name.split()
    L = ["BEGIN:VCARD", "VERSION:3.0", "FN:" + _vesc(name),
         "N:" + _vesc(" ".join(parts[1:])) + ";" + _vesc(parts[0] if parts else "") + ";;;"]
    if c.get("call"):
        L.append("NICKNAME:" + _vesc(c["call"]))
    if c.get("title"):
        L.append("TITLE:" + _vesc(c["title"]))
    if c.get("phone"):
        L.append("TEL;TYPE=WORK:" + _vesc(c["phone"]))
    if c.get("email"):
        L.append("EMAIL;TYPE=WORK:" + _vesc(c["email"]))
    note = "\n".join(x for x in (c.get("about"), c.get("skills"), c.get("lic"), c.get("hobby")) if x)
    if note:
        L.append("NOTE:" + _vesc(note))
    if c.get("photo"):
        L.append("PHOTO;ENCODING=b;TYPE=JPEG:" + c["photo"].split(",", 1)[1])
    L.append("END:VCARD")
    return "\r\n".join(_vfold(x) for x in L) + "\r\n"


def take_page(cfg, u):
    from html import escape
    t = tx(cfg)

    def ck(v, lab):
        return f'<label class="ck"><input type="checkbox" name="f" value="{v}" checked> {escape(lab)}</label>'
    inner = (f'<div class="top"><a href="/m/me">← {escape(t["title"])}</a></div><h2>{escape(t["take_h"])}</h2>'
             f'<p class="muted">{escape(t["take_s"])}</p>'
             f'<form class="pf card" method="get" action="/m/me/card.json"><label>{escape(t["take_what"])}</label>'
             + ck("contacts", t["t_contacts"]) + ck("photo", t["t_photo"]) + ck("hobby", t["t_hobby"])
             + f'<button class="sv" type="submit">{escape(t["take_json"])}</button> '
             f'<button class="sv" type="submit" formaction="/m/me/card.vcf">{escape(t["take_vcf"])}</button></form>')
    return inner, f"<style>{CSS}</style>"


CSS = (".pf label{display:block;margin:12px 0 4px;font-size:13px;color:var(--mut,#717171)}.pf input[type=text],.pf input[type=tel],.pf input[type=email],.pf textarea{width:100%;box-sizing:border-box;"
       "padding:10px;border:1px solid #ccc;border-radius:8px;font:inherit;font-size:16px;background:#fff;color:#1A365D}.pf textarea{min-height:80px}.pf .ck{display:flex;gap:8px;align-items:center;margin-top:6px;color:var(--ink,#1A365D)}"
       ".pf .sv{margin-top:14px;background:#1A365D;color:#fff;border:0;border-radius:8px;padding:11px 18px;font:inherit;font-weight:600}"
       ".pf .ok{color:var(--ok);font-weight:600;margin-left:10px}.pf .bad{color:var(--bad);margin-left:10px}"
       ".pf .ph{display:flex;gap:12px;align-items:center}.pf .ph button,.pf .imp{background:#f3f3f3;color:#1A365D;border:1px solid #d5d5d5;border-radius:8px;padding:8px 12px;font:inherit}"
       ".av{width:72px;height:72px;border-radius:50%;object-fit:cover;background:#1A365D;color:#fff;display:flex;align-items:center;justify-content:center;font-size:26px;font-weight:600;flex:none}"
       ".avs{width:30px;height:30px;font-size:12px;vertical-align:middle;display:inline-flex;margin-right:6px}"
       ".pc{display:flex;gap:16px;align-items:flex-start}.pc h3{margin:0 0 2px;font-size:20px;color:var(--ink,#1A365D)}.pc .pcs{margin-top:12px}"
       ".pc .pcs b{display:block;font-size:12px;color:var(--mut,#717171);text-transform:uppercase;letter-spacing:.04em;margin-bottom:3px}.pc .pcs div{color:var(--ink,#1A365D);text-transform:none;font-weight:400}.pc .pre{white-space:pre-wrap}"
       ".pc .ed{margin:16px 8px 0 0;background:#1A365D;color:#fff;border-radius:8px;padding:10px 16px;text-decoration:none;display:inline-block;font-weight:600}")

JS = r"""(function(){var W=window.__pf||{},f=document.getElementById('pf'),st=document.getElementById('pfs');if(!f)return;
function hdr(){return {'Content-Type':'application/json','X-Floktron-Key':W.tok}}
function lock(r,j){if(r.status===403&&j.error==='locked'){alert(W.err.locked);location.reload();return true}return false}
var fi=document.getElementById('pff'),pv=document.getElementById('pfv'),ps=document.getElementById('pfps'),pd=document.getElementById('pfd');
function shot(src){var img=new Image();img.onload=function(){var c=document.createElement('canvas'),z=256,m=Math.min(img.width,img.height);c.width=z;c.height=z;
 c.getContext('2d').drawImage(img,(img.width-m)/2,(img.height-m)/2,m,m,0,0,z,z);var d=c.toDataURL('image/jpeg',0.82);
 ps.className='';ps.textContent='…';fetch('/m/me/photo',{method:'POST',headers:hdr(),body:JSON.stringify({img:d})}).then(function(r){return r.json().catch(function(){return{}}).then(function(j){
  if(lock(r,j))return;if(r.ok&&j.ok){pv.outerHTML='<img id="pfv" class="av" alt="" src="'+d+'">';pv=document.getElementById('pfv');ps.className='ok';ps.textContent=W.photo_ok;if(pd)pd.style.display=''}
  else{ps.className='bad';ps.textContent=W.err[j.error]||W.err.bad}})},function(){ps.className='bad';ps.textContent=W.err.bad})};
 img.onerror=function(){ps.className='bad';ps.textContent=W.err.photo};img.src=src}
if(fi)fi.onchange=function(){var x=fi.files&&fi.files[0];if(!x)return;var u=URL.createObjectURL(x);shot(u)};
var pb=document.getElementById('pfb');if(pb&&fi)pb.onclick=function(){fi.click()};
if(pd)pd.onclick=function(){fetch('/m/me/photo',{method:'POST',headers:hdr(),body:JSON.stringify({img:''})}).then(function(r){if(r.ok){location.reload()}})};
var im=document.getElementById('pfi'),ib=document.getElementById('pfib'),is=document.getElementById('pfis');if(ib&&im){ib.onclick=function(){im.click()};
im.onchange=function(){var x=im.files&&im.files[0];if(!x)return;if(x.size>400000){is.className='bad';is.textContent=W.err.file;return}var rd=new FileReader();rd.onload=function(){var j=null;try{j=JSON.parse(rd.result)}catch(e){}
 if(!j||typeof j!=='object'||j.floktron_card!==1){is.className='bad';is.textContent=W.err.file;return}
 ['name','call','title','phone','email','about','skills','lic','hobby'].forEach(function(k){if(typeof j[k]==='string'&&j[k]){var el=f.elements[k];el.value=j[k].slice(0,+el.getAttribute('maxlength')||300)}});
 if(typeof j.hobby==='string'&&j.hobby)f.elements.hobby_show.checked=true;
 if(typeof j.photo==='string'&&/^data:image\/jpeg;base64,[A-Za-z0-9+\/=]+$/.test(j.photo)&&j.photo.length<200000)shot(j.photo);
 is.className='ok';is.textContent=W.imp_ok};rd.readAsText(x)}}
f.addEventListener('submit',function(e){e.preventDefault();var d={};['name','call','title','phone','email','about','skills','lic','hobby'].forEach(function(k){d[k]=f.elements[k].value});d.hobby_show=f.elements.hobby_show.checked;
 var b=f.querySelector('.sv');b.disabled=true;st.className='';st.textContent='…';
 fetch('/m/me',{method:'POST',headers:hdr(),body:JSON.stringify(d)}).then(function(r){return r.json().catch(function(){return{}}).then(function(j){
  if(lock(r,j))return;if(r.ok&&j.ok){st.className='ok';st.textContent=W.saved;location.replace('/m/me')}else{b.disabled=false;st.className='bad';st.textContent=W.err[j.error]||W.err.bad}})},function(){b.disabled=false;st.className='bad';st.textContent=W.err.bad})})})();"""


def _ini(name):
    w = [x for x in re.sub(r"\(.*?\)", "", str(name or "?")).split() if x]
    return "".join(x[0] for x in w)[:2].upper() or "?"


def avatar(cfg, pid, name, small=False):
    """The round photo, or the initials in a circle — for the card and the lists."""
    from html import escape
    cls = "av avs" if small else "av"
    st = (' style="width:30px;height:30px;border-radius:50%;object-fit:cover;background:#1A365D;color:#fff;display:inline-flex;'
          'align-items:center;justify-content:center;font-size:12px;font-weight:600;vertical-align:middle;margin-right:6px"') if small else ""
    if has_photo(cfg, pid):
        return f'<img class="{cls}"{st} alt="" src="/m/me/photo?id={escape(str(pid), True)}">'
    return f'<span class="{cls}"{st}>{escape(_ini(name))}</span>'


def can_view(cfg, viewer, pid):
    """Whose card one may open: one's own; the manager — everyone; anybody one may write to privately."""
    import team_chat as TC
    if not viewer:
        return False
    if str(pid) == viewer["id"] or viewer.get("manager"):
        return str(pid) in C.people(cfg)
    try:
        return TC.can_dm(cfg, viewer["id"], str(pid))
    except Exception:  # noqa: BLE001
        return False


def card(cfg, pid, role="", own=False, viewer=None):
    """The finished card (no form): photo, name, position, contacts, about, trades, licences, hobbies (if shown)."""
    from html import escape
    t, p = tx(cfg), get(cfg, pid)
    u = C.people(cfg).get(str(pid)) or {}
    name = u.get("name") or str(pid)

    def sec(h, v, pre=True):
        return f'<div class="pcs"><b>{escape(h)}</b><div class="{"pre" if pre else ""}">{v if not pre else escape(v)}</div></div>' if v else ""
    cont = " · ".join(x for x in (
        f'<a href="tel:{escape(re.sub(r"[^0-9+]", "", p["phone"]), True)}">📞 {escape(p["phone"])}</a>' if p["phone"] else "",
        f'<!--email_off--><a href="mailto:{escape(p["email"], True)}">✉️ {escape(p["email"])}</a><!--/email_off-->' if p["email"] else "") if x)
    body = (sec(t["f_contacts"], cont, pre=False) + sec(t["f_about"], p["about"]) + sec(t["f_skills"], p["skills"]) + sec(t["f_lic"], p["lic"])
            + (sec(t["f_hobby"], p["hobby"]) if (p["hobby_show"] or own) else ""))
    empty = not any(p[k] for k in ("title", "phone", "email", "about", "skills", "lic", "hobby")) and not p["photo"]
    sub = " · ".join(x for x in (p["title"], role) if x)
    return (f'<div class="card pc">{avatar(cfg, pid, name)}<div style="flex:1;min-width:0"><h3>{escape(name)}</h3>'
            + (f'<div class="muted">{escape(p["call"])}</div>' if p["call"] else "")
            + (f'<div class="muted">{escape(sub)}</div>' if sub else "") + body
            + (f'<p class="muted">{escape(t["card_empty"])}</p>' if own and empty else "")
            + (f'<a class="ed" href="/m/me?edit=1">{escape(t["edit"])}</a><a class="ed" href="/m/me?take=1">{escape(t["take"])}</a>' if own else "")
            + (f'<button type="button" class="ed" style="border:0;font:inherit" data-dm="{escape(str(pid), True)}">{escape(t["write"])}</button>' if not own and viewer and viewer["id"] != str(pid) else "")
            + '</div></div>')


def page(cfg, u, role="", edit=False):
    """→ (inner html, head html) of /m/me: the finished card, or the form with ?edit=1."""
    from html import escape
    t, p = tx(cfg), get(cfg, u["id"])
    if not edit:
        inner = (f'<div class="top"><a href="/m">{escape(t["back"])}</a></div><h2>{escape(t["title"])}</h2>'
                 f'<p class="muted">{escape(t["card_h"])}</p>'
                 + (f'<p class="muted" style="color:var(--wrn,#b45309)">⚠️ {escape(t["nick_warn"])}</p>' if resembles_book(p["name"], _book(cfg, u["id"])) else "")
                 + card(cfg, u["id"], role, own=True))
        return inner, f"<style>{CSS}</style>"
    p["name"] = p["name"] or str(u.get("name") or "")
    conf = json.dumps({"tok": u["key"], "saved": t["saved"], "photo_ok": t["photo_ok"], "imp_ok": t["imp_ok"], "err": t["err"], "name": p["name"]},
                      ensure_ascii=False).replace("<", "\\u003c")

    def inp(k, lab, typ="text"):
        return (f'<label for="pf_{k}">{escape(lab)}</label><input id="pf_{k}" name="{k}" type="{typ}" maxlength="{FIELDS[k]}" '
                f'value="{escape(p[k], True)}" autocomplete="off">')

    def area(k, lab):
        return f'<label for="pf_{k}">{escape(lab)}</label><textarea id="pf_{k}" name="{k}" maxlength="{FIELDS[k]}">{escape(p[k])}</textarea>'
    hide = "" if p["photo"] else ' style="display:none"'
    ph = (f'<label>{escape(t["photo"])}</label><div class="ph">' + avatar(cfg, u["id"], p["name"]).replace('class="av"', 'id="pfv" class="av"', 1)
          + f'<button type="button" id="pfb">{escape(t["photo_pick"])}</button>'
          f'<button type="button" id="pfd"{hide}>{escape(t["photo_del"])}</button>'
          f'<input id="pff" type="file" accept="image/*" style="display:none"><span id="pfps"></span></div>')
    inner = (f'<div class="top"><a href="/m/me">← {escape(t["title"])}</a></div><h2>{escape(t["title"])}</h2>'
             f'<p class="muted">{escape(t["sub"])}</p>'
             f'<form id="pf" class="pf card">'
             f'<div><button type="button" class="imp" id="pfib">{escape(t["imp"])}</button> <span id="pfis"></span>'
             f'<input id="pfi" type="file" accept=".json,application/json" style="display:none">'
             f'<div class="muted" style="font-size:13px;margin-top:4px">{escape(t["imp_s"])}</div></div>'
             + ph + inp("name", t["name"]) + f'<div class="muted" style="font-size:13px">{escape(t["name_h"])}</div>' + inp("call", t["call"]) + inp("title", t["title_f"])
             + inp("phone", t["phone"], "tel") + inp("email", t["email"], "email") + area("about", t["about"]) + area("skills", t["skills"])
             + area("lic", t["lic"]) + area("hobby", t["hobby"])
             + f'<label class="ck"><input type="checkbox" name="hobby_show"{" checked" if p["hobby_show"] else ""}> {escape(t["hobby_show"])}</label>'
             f'<button class="sv" type="submit">{escape(t["save"])}</button><span id="pfs"></span></form>'
             f'<script>window.__pf={conf};</script><script>{JS}</script>')
    return inner, f"<style>{CSS}</style>"


def _role(cfg, pid):
    import team_chat as TC
    try:
        P = TC.people(cfg)
        return TC.role_label(cfg, P[pid]) if pid in P else ""
    except Exception:  # noqa: BLE001
        return ""


def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """/m/me, /m/me/photo — called by scripts/channels_web.py after the private key, the guard and the sign-in check."""
    import hmac
    import urllib.parse
    import team_chat as TC
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).items()}
    if tunnel and not pk.enabled(u["id"]):                     # from outside — only with sign-in protection
        if method == "GET" and path == "/m/me":
            return h._send(200, TC.lock_page(cfg, shell))
        return TC.locked(h, method)
    if method == "GET" and path == "/m/me/photo":
        pid = str(q.get("id") or "")
        if not can_view(cfg, u, pid) or not has_photo(cfg, pid):
            return h._send(404, "not found", "text/plain")
        with open(photo_path(cfg, pid), "rb") as f:
            return h._send(200, f.read(), "image/jpeg")
    if method == "GET" and path in ("/m/me/card.json", "/m/me/card.vcf"):
        take = set(urllib.parse.parse_qs(urllib.parse.urlsplit(h.path).query).get("f") or []) & {"contacts", "photo", "hobby"}
        try:
            import team
            team.log(cfg, f"{u['id']}: took their own card")          # the fact only — not what or for whom
        except Exception:  # noqa: BLE001
            pass
        if path.endswith(".vcf"):
            return h._send(200, card_vcf(cfg, u["id"], take), "text/vcard; charset=utf-8",
                           {"Content-Disposition": 'attachment; filename="floktron-card.vcf"'})
        return h._send(200, json.dumps(card_file(cfg, u["id"], take), ensure_ascii=False, indent=1), "application/json; charset=utf-8",
                       {"Content-Disposition": 'attachment; filename="floktron-card.json"'})
    if method == "GET" and path == "/m/me" and q.get("take") == "1":
        inner, head = take_page(cfg, u)
        return h._send(200, shell(cfg, tx(cfg)["take_h"], inner, head))
    if method == "GET" and path == "/m/me":
        other = str(q.get("id") or "")
        if other and other != u["id"]:
            if not can_view(cfg, u, other):
                return h._send(404, "not found", "text/plain")
            t = tx(cfg)
            inner = (f'<div class="top"><a href="/m/chat">← 💬</a></div><h2>{t["other_h"]}</h2>'
                     + card(cfg, other, _role(cfg, other), viewer=u))
            inner += ("<script>(function(){var b=document.querySelector('[data-dm]');if(!b)return;b.onclick=function(){fetch('/m/chat/open',{method:'POST',"
                      "headers:{'Content-Type':'application/json','X-Floktron-Key':" + json.dumps(u["key"]) + "},body:JSON.stringify({to:b.getAttribute('data-dm')})})"
                      ".then(function(r){return r.json()}).then(function(r){if(r.id)location.href='/m/chat/c?id='+r.id})}})();</script>")
            return h._send(200, shell(cfg, t["other_h"], inner, f"<style>{CSS}</style>"))
        inner, head = page(cfg, u, _role(cfg, u["id"]), edit=q.get("edit") == "1")
        return h._send(200, shell(cfg, tx(cfg)["title"], inner, head))
    hv = h.headers.get("X-Floktron-Key") or ""
    if method != "POST" or not hv or not hmac.compare_digest(hv.encode("utf-8", "replace"), str(u["key"]).encode("utf-8")) or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    try:
        d = json.loads(h._body(PHOTO_MAX * 2 if path == "/m/me/photo" else 6000) or "{}")
    except ValueError:
        return h._send(400, "bad request", "text/plain")
    if path == "/m/me/photo":
        code, res = save_photo(cfg, u["id"], (d or {}).get("img") if isinstance(d, dict) else None)
    elif path == "/m/me":
        code, res = save(cfg, u["id"], d)
    else:
        return h._send(404, "not found", "text/plain")
    return h._send(code, json.dumps(res, ensure_ascii=False), "application/json")
