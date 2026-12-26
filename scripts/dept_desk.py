# -*- coding: utf-8 -*-
"""FLOKTRON · dept_desk.py — «🗂 Departments» on the desk and on the manager's phone (0.99.61; docs/TELEGRAM.md
«Departments», docs/DASHBOARD.md).

What the people of a department sent the bot (scripts/departments.py: data/departments/<id>/journal_YYYY-MM.jsonl and
files/) is shown per department: how many are new, how many came today and in 30 days, who sent what and when, the
pictures themselves. Per item the manager has one set of buttons:
  ✅ taken · ⛔ rejected · 💤 later (1–30 days, then it is new again) · 📌 in work · ↩ no mark;
  💬 task — the manager's words go to the crew's conversation of the team chat (scripts/team_chat.py), with the name of
     who sent the item and its number; the item goes to 📌;
  🏗 to a site — an entry of the site's passport (scripts/sites.py, kind «other»), with the picture; the item goes to ✅.
«✓ Seen» marks the whole department as seen. Marks: data/departments_seen.json and data/departments_state.json —
written only here, one writer at a time.

Safety: what was sent is data — html-escaped, never a link, never a command. A file: only a name that is in the
journal of that department, only its files folder, no links (symlinks), at most 25 MB, only with the page's key in a
header. A press: only with the key, the body at most 2000 bytes, an existing department and item. On the phone — only a
manager (people.<id>.manager: true), after the key and, from outside, after the sign-in protection."""
import datetime
import html
import json
import os
import re
import tempfile

import ask_field
import departments as DP
import durable
from debuggers import _turn

SEEN = "departments_seen.json"
RELAY = "departments_relay.json"
RELAY_BACK_DAYS = 2
RELAY_PER_PASS = 5
STATE = "departments_state.json"
FILE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{5}\.(jpg|png|pdf|txt|docx|xlsx|pptx)$")
MIME = {"jpg": "image/jpeg", "png": "image/png", "pdf": "application/pdf", "txt": "text/plain; charset=utf-8",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}
KIND_IC = {"photo": "🖼", "file": "📄", "note": "✏️"}
STATES = ("ok", "rej", "son", "work")
KEEP_DAYS = 30
SHOW = 40
FILE_MAX = 25 * 1024 * 1024
BODY_MAX = 2000
TASK_MAX = 600
WORDS = ("seen", "state", "task", "site")

TX = {
    "en": dict(
        title="Departments", sub="what the people sent the bot", new="new", today="today", d30="in 30 days", people="people",
        empty="No departments yet. A department is switched on in telegram.departments (or «👥 Team»).",
        none="Nothing new and nothing in work.", nothing="Nothing was sent in 30 days.", more="The last {a} of {b} are shown.",
        g_son="💤 Later", g_done="✅⛔ Decided", seen="✓ Seen",
        st_ok="✅ taken", st_rej="⛔ rejected", st_son="💤 later", st_work="📌 in work",
        b_ok="Taken", b_rej="Rejected", b_son="Later", b_work="In work", b_new="No mark", b_task="💬 Task", b_site="🏗 To a site",
        h_task="The manager's words go to the crew's conversation of the team chat", h_site="An entry of the site's passport, with the picture",
        open_f="📄 open {e}", gone="the file is gone (kept 30 days)", until="until",
        p_task="What to do about this item — it goes to the crew's conversation", go_task="Send to the crew", go_site="Write to the site",
        cancel="Cancel", loading="loading the sites…", no_sites="no sites — add one in «🏗 Sites»", days="Put off for how many days? (1–30)",
        m_task="✓ Sent to the crew's conversation", m_site="✓ Written to the site, entry №{n}", m_err="⚠️ Did not work",
        card="🗂 Departments", card_sub="· new {a} · today {b}",
        task_text="📌 {to}, about {ref}:\n{text}", ref="«{dept}» №{n} ({kind} {at}, {who})", site_text="From the department {ref}",
        k_photo="picture", k_file="file", k_note="note", k_other="item",
        e_none="No such item.", e_dept="No such department.", e_bad="Bad request.", e_text="The task text is missing.",
        e_site="No site chosen.", e_nosite="No such site.", e_mgr="No manager in the team.", e_conv="The crew's conversation: {e}",
        e_off="The team chat is off.", e_file="the file is gone",
        relay_in="📥 To the department №{n}", relay_by="📥 {who} → department №{n}", relay_file=" · 📄 {f} — open it in «🗂 Departments»"),
    "ru": dict(
        title="Отделы", sub="что участники прислали боту", new="новых", today="сегодня", d30="за 30 дн.", people="людей",
        empty="Отделов пока нет. Отдел включается в telegram.departments (или в «👥 Команде»).",
        none="Новых и в работе нет.", nothing="За 30 дней ничего не присылали.", more="Показаны последние {a} из {b}.",
        g_son="💤 Позже", g_done="✅⛔ Решено", seen="✓ Просмотрено",
        st_ok="✅ принято", st_rej="⛔ отклонено", st_son="💤 позже", st_work="📌 в работе",
        b_ok="Принято", b_rej="Отклонено", b_son="Позже", b_work="В работе", b_new="Снять отметку", b_task="💬 Задание", b_site="🏗 В объект",
        h_task="Слова управляющего — в разговор группы в «Связи»", h_site="Запись в паспорт объекта, с фото",
        open_f="📄 открыть {e}", gone="файла уже нет (хранится 30 дней)", until="до",
        p_task="Что сделать по этой записи — уйдёт в разговор группы", go_task="Отправить в группу", go_site="Записать в объект",
        cancel="Отмена", loading="загружаю объекты…", no_sites="объектов нет — добавьте в «🏗 Объекты»", days="Отложить на сколько дней? (1–30)",
        m_task="✓ Отправлено в разговор группы", m_site="✓ Записано в объект, запись №{n}", m_err="⚠️ Не получилось",
        card="🗂 Отделы", card_sub="· новых {a} · сегодня {b}",
        task_text="📌 {to}, по {ref}:\n{text}", ref="«{dept}» №{n} ({kind} {at}, {who})", site_text="Из отдела {ref}",
        k_photo="фото", k_file="файл", k_note="заметка", k_other="запись",
        e_none="Нет такой записи.", e_dept="Нет такого отдела.", e_bad="Неверный запрос.", e_text="Не указано, что сделать.",
        e_site="Объект не выбран.", e_nosite="Нет такого объекта.", e_mgr="В команде нет управляющего.", e_conv="Разговор группы: {e}",
        e_off="«Связь» выключена.", e_file="файла уже нет",
        relay_in="📥 В отдел №{n}", relay_by="📥 {who} → отдел №{n}", relay_file=" · 📄 {f} — открыть в «🗂 Отделы»"),
    "lv": dict(
        title="Nodaļas", sub="ko dalībnieki nosūtīja botam", new="jauni", today="šodien", d30="30 dienās", people="cilvēki",
        empty="Nodaļu vēl nav. Nodaļu ieslēdz telegram.departments (vai «👥 Komandā»).",
        none="Nav jaunu un nav darbā.", nothing="30 dienās nekas nav sūtīts.", more="Rādīti pēdējie {a} no {b}.",
        g_son="💤 Vēlāk", g_done="✅⛔ Izlemts", seen="✓ Apskatīts",
        st_ok="✅ pieņemts", st_rej="⛔ noraidīts", st_son="💤 vēlāk", st_work="📌 darbā",
        b_ok="Pieņemts", b_rej="Noraidīts", b_son="Vēlāk", b_work="Darbā", b_new="Noņemt atzīmi", b_task="💬 Uzdevums", b_site="🏗 Uz objektu",
        h_task="Vadītāja vārdi — grupas sarunā", h_site="Ieraksts objekta pasē, ar foto",
        open_f="📄 atvērt {e}", gone="faila vairs nav (glabā 30 dienas)", until="līdz",
        p_task="Ko darīt ar šo ierakstu — tas aizies uz grupas sarunu", go_task="Sūtīt grupai", go_site="Ierakstīt objektā",
        cancel="Atcelt", loading="ielādēju objektus…", no_sites="objektu nav — pievienojiet «🏗 Objektos»", days="Atlikt uz cik dienām? (1–30)",
        m_task="✓ Aizgāja uz grupas sarunu", m_site="✓ Ierakstīts objektā, ieraksts №{n}", m_err="⚠️ Neizdevās",
        card="🗂 Nodaļas", card_sub="· jauni {a} · šodien {b}",
        task_text="📌 {to}, par {ref}:\n{text}", ref="«{dept}» №{n} ({kind} {at}, {who})", site_text="No nodaļas {ref}",
        k_photo="foto", k_file="fails", k_note="piezīme", k_other="ieraksts",
        e_none="Tāda ieraksta nav.", e_dept="Tādas nodaļas nav.", e_bad="Nepareizs pieprasījums.", e_text="Nav norādīts, ko darīt.",
        e_site="Objekts nav izvēlēts.", e_nosite="Tāda objekta nav.", e_mgr="Komandā nav vadītāja.", e_conv="Grupas saruna: {e}",
        e_off="Komandas saziņa izslēgta.", e_file="faila vairs nav",
        relay_in="📥 Uz nodaļu №{n}", relay_by="📥 {who} → nodaļa №{n}", relay_file=" · 📄 {f} — atvērt «🗂 Nodaļās»"),
}
esc = lambda s: html.escape(str(s if s is not None else ""), quote=True)  # noqa: E731


def T(lang):
    return TX.get(lang) or TX["en"]


# ---------- data ----------
def depts(cfg, data_dir):
    return DP.items((cfg or {}).get("telegram") or {}, data_dir)


def visible(cfg, data_dir):
    return bool(DP.conf((cfg or {}).get("telegram") or {}).get("enabled")) and bool(depts(cfg, data_dir))


def _dep(cfg, data_dir, dep_id):
    return next((d for d in depts(cfg, data_dir) if d["id"] == dep_id), None)


def rows(data_dir, dep, today=None):
    """The items of a department in the last 30 days, newest first."""
    today = today or datetime.date.today()
    edge = (today - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    out = []
    for r in DP.rows(data_dir, dep, 2):
        if isinstance(r, dict) and str(r.get("at", ""))[:10] >= edge and str(r.get("n", "")).isdigit():
            out.append(dict(r, n=int(r["n"])))
    out.sort(key=lambda r: r["n"], reverse=True)
    return out


def _rjson(data_dir, name):
    try:
        with open(os.path.join(data_dir, name), encoding="utf-8") as f:
            j = json.load(f)
        return j if isinstance(j, dict) else {}
    except (OSError, ValueError):
        return {}


def _wjson(data_dir, name, obj):
    fd, tmp = tempfile.mkstemp(dir=data_dir, prefix=".dept_", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.chmod(tmp, 0o600)
    durable.replace(tmp, os.path.join(data_dir, name))


def seen(data_dir):
    return {k: int(v) for k, v in _rjson(data_dir, SEEN).items() if DP.ID_RX.match(k) and str(v).isdigit()}


def states(data_dir):
    return _rjson(data_dir, STATE)


def _st(x, today):
    if not isinstance(x, dict) or x.get("st") not in STATES:
        return "new", ""
    if x["st"] == "son" and str(x.get("until") or "") <= today.isoformat():
        return "new", "back"
    return x["st"], str(x.get("until") or "")


def model(cfg, data_dir, today=None):
    today = today or datetime.date.today()
    s, S, ds, out = seen(data_dir), states(data_dir), today.isoformat(), []
    for d in depts(cfg, data_dir):
        rs, mark = rows(data_dir, d, today), s.get(d["id"], 0)
        for r in rs:
            r["st"], r["until"] = _st((S.get(d["id"]) or {}).get(str(r["n"])), today)
            r["isnew"] = r["st"] == "new" and (r["n"] > mark or r["until"] == "back")
        out.append({"id": d["id"], "name": d["name"], "people": len(d["people"]), "rows": rs, "top": max([r["n"] for r in rs] or [0]),
                    "new": sum(1 for r in rs if r["isnew"]), "today": sum(1 for r in rs if str(r.get("at", ""))[:10] == ds)})
    return out


def counts(m):
    return sum(d["new"] for d in m), sum(d["today"] for d in m)


def _row(cfg, data_dir, d):
    dep = _dep(cfg, data_dir, str(d.get("d") or ""))
    try:
        n = int(d.get("n"))
    except (TypeError, ValueError):
        return dep, None
    return dep, (next((r for r in rows(data_dir, dep) if r["n"] == n), None) if dep else None)


def file_bytes(cfg, data_dir, dep_id, name):
    """A department's file — only a name in that department's journal. → (bytes, mime) or None."""
    if not DP.ID_RX.match(str(dep_id or "")) or not FILE_RX.match(str(name or "")):
        return None
    dep = _dep(cfg, data_dir, dep_id)
    if not dep or not any(r.get("file") == name for r in rows(data_dir, dep)):
        return None
    try:     # the names used for the path are the folders' own, never the asked ones
        root = os.path.realpath(os.path.join(data_dir, DP.DIR))
        own_d = next((x for x in os.listdir(root) if x == dep["id"] and DP.ID_RX.match(x)), None)
        if own_d is None:
            return None
        base = os.path.realpath(os.path.join(root, own_d, "files"))
        if not base.startswith(root + os.sep):
            return None
        own = next((x for x in os.listdir(base) if x == name and FILE_RX.match(x)), None)
        if own is None:
            return None
        p = os.path.normpath(os.path.join(base, own))
        if not p.startswith(base + os.sep) or os.path.islink(p) or not os.path.isfile(p) or os.path.getsize(p) > FILE_MAX:
            return None
        if os.path.dirname(os.path.realpath(p)) != base:
            return None
        with open(p, "rb") as f:
            return f.read(), MIME[own.rsplit(".", 1)[1]]
    except OSError:
        return None


# ---------- presses ----------
def _mark(data_dir, dep_id, n, x):
    with _turn(data_dir):
        S = states(data_dir)
        dep = S.setdefault(dep_id, {})
        if x is None:
            dep.pop(str(n), None)
        else:
            dep[str(n)] = dict(x, at=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
        _wjson(data_dir, STATE, S)


def mark_seen(cfg, data_dir, d, lang="en"):
    x, dep = T(lang), _dep(cfg, data_dir, str(d.get("d") or ""))
    if not dep:
        return 404, {"error": x["e_dept"]}
    top = max([r["n"] for r in rows(data_dir, dep)] or [0])
    try:
        n = min(int(d.get("n")), top)
    except (TypeError, ValueError):
        n = top
    with _turn(data_dir):
        s = seen(data_dir)
        s[dep["id"]] = max(n, s.get(dep["id"], 0))
        _wjson(data_dir, SEEN, s)
    return 200, {"d": dep["id"], "seen": s[dep["id"]]}


def set_state(cfg, data_dir, d, lang="en", today=None):
    x = T(lang)
    dep, r = _row(cfg, data_dir, d)
    if not r:
        return 404, {"error": x["e_none"]}
    st = str(d.get("st") or "")
    if st not in STATES and st != "new":
        return 400, {"error": x["e_bad"]}
    y = None
    if st != "new":
        y = {"st": st}
        if st == "son":
            try:
                days = max(1, min(30, int(d.get("days") or 1)))
            except (TypeError, ValueError):
                days = 1
            y["until"] = ((today or datetime.date.today()) + datetime.timedelta(days=days)).isoformat()
    _mark(data_dir, dep["id"], r["n"], y)
    return 200, {"d": dep["id"], "n": r["n"], "st": st, "until": (y or {}).get("until", "")}


def _ref(x, dep, r):
    at = str(r.get("at") or "")
    return x["ref"].format(dept=dep["name"], n=r["n"], kind=x.get("k_" + str(r.get("kind")), x["k_other"]),
                           at=f"{at[8:10]}.{at[5:7]} {at[11:16]}", who=str(r.get("who") or "")[:40])


def _manager(cfg):
    """The manager in the team chat (role boss) — tasks and site entries go in their name."""
    import team_chat as TC
    return next((pid for pid, u in TC.people(cfg).items() if u.get("role") == "boss"), None)


def task(cfg, data_dir, d, lang="en"):
    """«💬 Task»: the manager's words → the crew's conversation of the team chat, naming who sent the item."""
    x = T(lang)
    dep, r = _row(cfg, data_dir, d)
    if not r:
        return 404, {"error": x["e_none"]}
    text = re.sub(r"[ \t]+", " ", str(d.get("text") or "")).strip()[:TASK_MAX]
    if len(text) < 2:
        return 400, {"error": x["e_text"]}
    import team_chat as TC
    if not TC.enabled(cfg):
        return 409, {"error": x["e_off"]}
    m = _manager(cfg)
    if not m:
        return 409, {"error": x["e_mgr"]}
    TC.sync(cfg)
    cid = "t-" + TC._h("team|" + dep["name"])
    mid, err = TC.post(cfg, m, cid, x["task_text"].format(to=str(r.get("who") or "")[:40], ref=_ref(x, dep, r), text=text))
    if not mid:
        return 409, {"error": x["e_conv"].format(e=err)}
    _mark(data_dir, dep["id"], r["n"], {"st": "work", "msg": mid})
    return 200, {"d": dep["id"], "n": r["n"], "st": "work"}


# ---------- 0.99.65: what a department got → the crew's conversation of the team chat ----------
def _sender(TC, cfg, chat):
    """The Telegram chat of who sent an item → the person of the team chat (people.<id>.tg_chat or worktime_who)."""
    c = str(chat or "")
    return next((pid for pid, u in TC.people(cfg).items() if c and c in (str(u.get("tg_chat") or ""), str(u.get("worktime_who") or ""))), None) if c else None


def _relay_one(TC, cfg, x, cv, dep, r, m, data_dir):
    w = _sender(TC, cfg, r.get("by"))
    me = bool(w and TC.can_see(cfg, w, cv))
    head = x["relay_in"].format(n=r["n"]) if me else x["relay_by"].format(who=str(r.get("who") or "?")[:40], n=r["n"])
    txt = re.sub(r"\s+", " ", str(r.get("text") or "")).strip()[:300]
    cap = head + (": " + txt if txt else "")
    fb = file_bytes(cfg, data_dir, dep["id"], r["file"]) if r.get("file") else None
    mime = TC.sniff(fb[0]) if fb else None
    if fb and mime and not mime.startswith("audio/"):
        return TC.upload(cfg, w if me else m, cv["id"], fb[0], r["file"], cap)
    return TC.post(cfg, w if me else m, cv["id"], cap + (x["relay_file"].format(f=r["file"]) if r.get("file") else ""))


def relay(cfg, data_dir, now=None, log=None):
    """telegram.departments.to_chat: true → each new item of a department goes to the crew's conversation of the same
    name in the team chat — a picture or a PDF as a file, the rest as a line — in the name of who sent it (when they are
    in that conversation; otherwise the manager's, with the sender's name). The crew gets the team chat's usual «new
    message». A mark per department in data/departments_relay.json; the first pass takes the last 2 days; at most 5 a
    pass; what did not go («too often») goes in the next pass. Returns how many went."""
    tg = (cfg or {}).get("telegram") or {}
    if DP.conf(tg).get("to_chat") is not True:
        return 0
    import team_chat as TC
    if not TC.enabled(cfg):
        return 0
    m = _manager(cfg)
    ds = depts(cfg, data_dir)
    if not m or not ds:
        return 0
    now = now or datetime.datetime.now()
    x = T(TC.C.lang_of(cfg))
    TC.sync(cfg)
    sent = 0
    with _turn(data_dir):
        R = _rjson(data_dir, RELAY)
        changed = False
        for dep in ds:
            if not DP.ID_RX.match(dep["id"]):
                continue
            rs = sorted(rows(data_dir, dep, now.date()), key=lambda r: r["n"])
            if not str(R.get(dep["id"], "")).isdigit():
                edge = (now - datetime.timedelta(days=RELAY_BACK_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
                R[dep["id"]] = max([r["n"] for r in rs if str(r.get("at", "")) < edge] or [0])
                changed = True
            todo = [r for r in rs if r["n"] > int(R[dep["id"]])][:RELAY_PER_PASS]
            cv = TC.conv(cfg, "t-" + TC._h("team|" + dep["name"])) if todo else None
            for r in todo if cv else ():
                mid, err = _relay_one(TC, cfg, x, cv, dep, r, m, data_dir)
                if not mid:
                    if log:
                        log(f"departments → team chat: {dep['id']} №{r['n']} not sent ({str(err)[:60]})")
                    break
                R[dep["id"]] = r["n"]
                sent += 1
                changed = True
        if changed:
            _wjson(data_dir, RELAY, R)
    return sent


def site_list(cfg):
    try:
        import sites as SI
        return [{"id": s["id"], "name": str(s["name"])[:60]} for s in SI.sites(cfg)]
    except Exception:  # noqa: BLE001 — no sites module or no base yet
        return []


def to_site(cfg, data_dir, d, lang="en"):
    """«🏗 To a site»: an entry of the site's passport in the manager's name (kind «other»), with the picture."""
    x = T(lang)
    dep, r = _row(cfg, data_dir, d)
    if not r:
        return 404, {"error": x["e_none"]}
    import sites as SI
    try:
        sid = int(d.get("s"))
    except (TypeError, ValueError):
        return 400, {"error": x["e_site"]}
    if not SI.site(cfg, sid):
        return 404, {"error": x["e_nosite"]}
    m = _manager(cfg)
    if not m:
        return 409, {"error": x["e_mgr"]}
    txt = str(r.get("text") or "").strip()
    eid, err = SI.add_entry(cfg, m, sid, {"tag": "other", "tag_txt": dep["name"][:40], "date": str(r.get("at") or "")[:10],
                                          "text": x["site_text"].format(ref=_ref(x, dep, r)) + (f": {txt}" if txt else "")})
    if not eid:
        return 409, {"error": err}
    warn, f = "", str(r.get("file") or "")
    if f.endswith((".jpg", ".png", ".pdf")):
        b = file_bytes(cfg, data_dir, dep["id"], f)
        warn = (SI.add_file(cfg, m, eid, b[0], f) or "") if b else x["e_file"]
    _mark(data_dir, dep["id"], r["n"], {"st": "ok", "site": sid, "entry": eid})
    return 200, {"d": dep["id"], "n": r["n"], "st": "ok", "entry": eid, "warn": warn}


def post(word, d, cfg, data_dir, lang="en"):
    if not isinstance(d, dict):
        return 400, {"error": T(lang)["e_bad"]}
    if word == "seen":
        return mark_seen(cfg, data_dir, d, lang)
    if word == "state":
        return set_state(cfg, data_dir, d, lang)
    if word == "task":
        return task(cfg, data_dir, d, lang)
    if word == "site":
        return to_site(cfg, data_dir, d, lang)
    return 404, {"error": "not found"}


def body(raw):
    """The body of a press: at most BODY_MAX bytes of JSON → dict, else None."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > BODY_MAX:
        return None
    try:
        d = json.loads(bytes(raw).decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return d if isinstance(d, dict) else None


# ---------- the view ----------
def _btns(x):
    return ('<span class="dpt-b">' + "".join(f'<button type="button" data-st="{k}" title="{esc(x["b_" + k])}">{ic}</button>'
                                             for k, ic in (("ok", "✅"), ("rej", "⛔"), ("son", "💤"), ("work", "📌")))
            + f'<button type="button" class="dpt-undo" data-st="new" title="{esc(x["b_new"])}">↩</button>'
            f'<button type="button" class="dpt-task" title="{esc(x["h_task"])}">{esc(x["b_task"])}</button>'
            f'<button type="button" class="dpt-site" title="{esc(x["h_site"])}">{esc(x["b_site"])}</button></span>')


def li(dep, r, lang="en"):
    x = T(lang)
    f, at, tx = str(r.get("file") or ""), str(r.get("at") or ""), str(r.get("text") or "")
    media = ""
    if f and FILE_RX.match(f):
        if f.endswith((".jpg", ".png")):
            media = f'<img class="dpt-im" alt="" data-d="{esc(dep["id"])}" data-f="{esc(f)}">'
        else:
            media = f'<button type="button" class="dpt-fl" data-d="{esc(dep["id"])}" data-f="{esc(f)}">{esc(x["open_f"].format(e=f.rsplit(".", 1)[1]))}</button>'
    stt = x.get("st_" + r["st"], "")
    if stt and r["st"] == "son" and r["until"]:
        stt += f' {x["until"]} {r["until"][8:10]}.{r["until"][5:7]}'
    dot = "warn" if r["isnew"] else "ok" if r["st"] == "ok" else "wait" if r["st"] in ("work", "son") else "idle"
    return (f'<li class="dpt-li{" dpt-new" if r["isnew"] else ""}" data-n="{r["n"]}" data-st="{r["st"]}"><span class="dot {dot}"></span>'
            f'<span class="t"><b>№{r["n"]} {KIND_IC.get(str(r.get("kind")), "📎")} {esc(r.get("who") or "—")}</b>'
            f'<span class="sub dpt-sub">{esc(at[8:10] + "." + at[5:7] + " " + at[11:16])}{" · 🆕" if r["isnew"] else ""}'
            f'<span class="dpt-stt">{" · " + esc(stt) if stt else ""}</span></span>'
            + (f'<span class="dpt-tx">{esc(tx[:400])}</span>' if tx else "") + f'{media}</span>{_btns(x)}</li>')


def _ul(dep, rs, lang, empty):
    return '<ul class="list">' + ("".join(li(dep, r, lang) for r in rs[:SHOW]) or f'<li class="empty">{esc(empty)}</li>') + "</ul>"


def _block(dep, lang):
    x = T(lang)
    act = sorted((r for r in dep["rows"] if r["st"] in ("new", "work")), key=lambda r: (r["st"] != "work", -r["n"]))
    son = [r for r in dep["rows"] if r["st"] == "son"]
    done = [r for r in dep["rows"] if r["st"] in ("ok", "rej")]
    btn = f'<button type="button" class="dpt-seen" data-n="{dep["top"]}">{esc(x["seen"])}</button>' if dep["new"] else ""
    more = f'<p class="dpt-more">{esc(x["more"].format(a=SHOW, b=len(act)))}</p>' if len(act) > SHOW else ""
    sub = (f'<details class="dpt-sg"><summary>{esc(x["g_son"])} · {len(son)}</summary>{_ul(dep, son, lang, "")}</details>' if son else "") + \
          (f'<details class="dpt-sg"><summary>{esc(x["g_done"])} · {len(done)}</summary>{_ul(dep, done, lang, "")}</details>' if done else "")
    return (f'<details class="dpt-g" data-d="{esc(dep["id"])}"{" open" if dep["new"] else ""}><summary><b>{esc(dep["name"])}</b>'
            f' <span class="dpt-c{" dpt-cn" if dep["new"] else ""}" data-v="{dep["new"]}">{esc(x["new"])} {dep["new"]}</span>'
            f' <span class="dpt-m">· {esc(x["today"])} {dep["today"]} · {esc(x["d30"])} {len(dep["rows"])} · {esc(x["people"])} {dep["people"]}</span></summary>'
            f'{btn}{_ul(dep, act, lang, x["none"] if dep["rows"] else x["nothing"])}{more}{sub}</details>')


def card(m, lang="en", attrs=""):
    x = T(lang)
    a, b = counts(m)
    head = (f'<h3><span class="ic">🗂</span>{esc(x["title"])}<span class="n">{esc(x["sub"])} · {esc(x["new"])}: '
            f'<span class="dpt-sum">{a}</span> · {esc(x["today"])}: {b}</span></h3>')
    inner = "".join(_block(d, lang) for d in m) if m else f'<ul class="list"><li class="empty">{esc(x["empty"])}</li></ul>'
    return f'<div class="card w12" id="dpt" data-c="dpt"{attrs}>{head}{inner}</div>'


def page_bits(lang="en"):
    """The texts of the script, as JSON — the page's CSP lets no inline script run on the desk."""
    x = T(lang)
    keys = ("st_ok", "st_rej", "st_son", "st_work", "until", "new", "gone", "p_task", "go_task", "go_site", "cancel", "loading",
            "no_sites", "days", "m_task", "m_site", "m_err")
    j = json.dumps({k: x[k] for k in keys}, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script id="dpt-tx" type="application/json">{j}</script>'


def desk_block(h, cfg, data_dir, lang="en"):
    """The desk page → with the block at the top of the grid. No departments or no grid — the page as it was."""
    try:
        if 'data-c="dpt"' in h or not visible(cfg, data_dir):
            return h
        m = re.search(r'<div class="grid"[^>]*>', h)
        if not m:
            return h
        return h[:m.end()] + card(model(cfg, data_dir), lang) + h[m.end():]
    except Exception:  # noqa: BLE001 — the dashboard is shown without the block
        return h


def phone_card(cfg, lang, data_dir):
    a, b = counts(model(cfg, data_dir))
    x = T(lang)
    return (f'<a class="card" href="/m/dept" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{esc(x["card"])} '
            f'<span class="muted">{esc(x["card_sub"].format(a=a, b=b))}</span> →</a>')


def phone_inner(key, cfg, lang, data_dir):
    k = key if isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_\-]{1,200}", key) else ""
    attrs = f' data-b="/m/dept/" data-h="X-Floktron-Key" data-t="{esc(k)}"'
    return card(model(cfg, data_dir), lang, attrs) + page_bits(lang) + f"<style>{CSS}{PHONE_CSS}</style><script>{JS}</script>"


CSS = """#dpt .dpt-g{margin:6px 0 2px;border-bottom:1px solid var(--line,#e3e3e3);padding-bottom:4px}#dpt .dpt-g>summary{cursor:pointer;font-size:14px;padding:5px 0}
#dpt .dpt-sg{margin:6px 0 0 8px}#dpt .dpt-sg>summary{cursor:pointer;font-size:13.5px;font-weight:600;padding:4px 0}
#dpt .dpt-c{display:inline-block;padding:0 7px;border-radius:9px;background:rgba(127,127,127,.15);font-size:12px}
#dpt .dpt-cn{background:#8B5CF6;color:#fff;font-weight:600}#dpt .dpt-m{font-size:12.5px;opacity:.75}
#dpt ul.list{list-style:none;margin:0;padding:0}#dpt .dpt-li{display:flex;flex-wrap:wrap;align-items:flex-start;gap:8px;padding:7px 0;border-top:1px solid var(--line,#eee)}
#dpt .dpt-li .t{min-width:0;flex:1}#dpt .dpt-li .t b{display:block;font-size:14px}#dpt .dpt-sub{display:block;font-size:12.5px;opacity:.75}
#dpt .dpt-tx{display:block;white-space:pre-wrap;word-break:break-word;font-size:13.5px;margin:4px 0;padding:6px 9px;border-radius:9px;background:rgba(127,127,127,.08)}
#dpt .dpt-im{display:block;max-width:220px;max-height:260px;margin-top:6px;border-radius:8px;border:1px solid var(--line,#ddd);cursor:zoom-in;background:#eee;min-width:60px;min-height:60px}
#dpt .dpt-fl,#dpt .dpt-seen{margin:6px 0;border:1px solid #8B5CF6;background:transparent;color:inherit;border-radius:9px;padding:5px 12px;cursor:pointer;font-size:13.5px}
#dpt .dpt-more{font-size:12.5px;opacity:.75}
#dpt .dpt-b{display:flex;gap:4px;flex-wrap:wrap;flex:none;max-width:100%}#dpt .dpt-b button{border:1px solid var(--line,#ddd);background:transparent;color:inherit;border-radius:8px;padding:2px 7px;cursor:pointer;font-size:14px;line-height:1.3}
#dpt .dpt-li[data-st="new"] .dpt-undo{display:none}
#dpt .dpt-li[data-st="ok"] [data-st="ok"],#dpt .dpt-li[data-st="rej"] [data-st="rej"],#dpt .dpt-li[data-st="son"] [data-st="son"],#dpt .dpt-li[data-st="work"] [data-st="work"]{background:#8B5CF6;border-color:#8B5CF6;color:#fff}
#dpt .dpt-form{width:100%;margin:4px 0 2px;padding:8px;border-radius:10px;background:rgba(139,92,246,.07)}
#dpt .dpt-form textarea,#dpt .dpt-form select{width:100%;box-sizing:border-box;font:inherit;font-size:14px;border:1px solid var(--line,#ddd);border-radius:8px;padding:6px}
#dpt .dpt-form textarea{min-height:60px}#dpt .dpt-form .r{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}
#dpt .dpt-form button{border:1px solid #8B5CF6;background:transparent;color:inherit;border-radius:8px;padding:5px 12px;cursor:pointer}#dpt .dpt-form button.go{background:#8B5CF6;color:#fff}
#dpt .dpt-msg{font-size:13px;margin-top:4px}
#dpt-big{position:fixed;inset:0;background:rgba(0,0,0,.85);display:flex;align-items:center;justify-content:center;z-index:9999;cursor:zoom-out}#dpt-big img{max-width:94vw;max-height:94vh;border-radius:8px}
"""
PHONE_CSS = """.card#dpt h3{margin:0 0 6px;font-size:17px}.card#dpt h3 .n{display:block;font-size:13px;font-weight:400;opacity:.7;margin-top:2px}
#dpt .dpt-im{max-width:100%}#dpt .dpt-seen,#dpt .dpt-fl{min-height:44px;font-size:15px}#dpt .dpt-g>summary{font-size:15.5px;padding:9px 0}
#dpt .dpt-b{width:100%;margin-left:17px}#dpt .dpt-b button{min-width:44px;min-height:44px;font-size:18px;border-radius:12px}#dpt .dpt-b .dpt-task,#dpt .dpt-b .dpt-site{font-size:15px}
"""

JS = ask_field.JS + r"""(function(){var box=document.getElementById('dpt');if(!box)return;
var t=box.getAttribute('data-t')||document.body.getAttribute('data-desk')||'',B=box.getAttribute('data-b')||'/dept/',H=box.getAttribute('data-h')||'X-Floktron-Desk';
var X={};try{X=JSON.parse((document.getElementById('dpt-tx')||{}).textContent||'{}')}catch(e){}
var IDR=/^[a-z0-9][a-z0-9_-]{0,30}$/,FR=/^\d{4}-\d{2}-\d{2}_\d{5}\.(jpg|png|pdf|txt|docx|xlsx|pptx)$/;
function hd(j){var o={};o[H]=t;if(j)o['Content-Type']='application/json';return o}
function el(n,c,x){var e=document.createElement(n);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
function get(d,f){if(!IDR.test(d)||!FR.test(f))return Promise.reject(0);return fetch(B+'f/'+d+'/'+f,{headers:hd(),cache:'no-store',credentials:'same-origin'}).then(function(r){if(!r.ok)throw 0;return r.blob()})}
function post(w,o){return fetch(B+w,{method:'POST',headers:hd(1),body:JSON.stringify(o),credentials:'same-origin'}).then(function(r){return r.json().catch(function(){return{}}).then(function(j){if(!r.ok)throw new Error(j.error||X.m_err);return j})})}
function imgs(g){Array.prototype.forEach.call(g.querySelectorAll('img.dpt-im'),function(im){if(im.src)return;get(im.getAttribute('data-d'),im.getAttribute('data-f'))
 .then(function(b){if(!/^image\/(jpeg|png)$/.test(b.type))throw 0;im.src=URL.createObjectURL(b)}).catch(function(){im.alt=X.gone||'—'})})}
Array.prototype.forEach.call(box.querySelectorAll('details'),function(g){if(g.open)imgs(g);g.addEventListener('toggle',function(){if(g.open)imgs(g)})});
function dep(li){return li.closest('details.dpt-g')}
function setc(g,v){var c=g.querySelector('.dpt-c');if(!c)return 0;var was=+c.getAttribute('data-v')||0;v=Math.max(0,v);c.setAttribute('data-v',v);c.textContent=(X.new||'new')+' '+v;if(!v)c.classList.remove('dpt-cn');
 var s=box.querySelector('.dpt-sum');if(s)s.textContent=Math.max(0,(parseInt(s.textContent,10)||0)-(was-v));return was}
function unnew(li){if(!li.classList.contains('dpt-new'))return false;li.classList.remove('dpt-new');var s=li.querySelector('.dpt-sub');if(s&&s.firstChild)s.firstChild.textContent=s.firstChild.textContent.replace(' · 🆕','');return true}
function mark(li,st,until){if(st!=='new'&&unnew(li)){var g=dep(li);setc(g,(+g.querySelector('.dpt-c').getAttribute('data-v')||0)-1)}
 li.setAttribute('data-st',st);var s=li.querySelector('.dpt-stt'),w=X['st_'+st];if(s)s.textContent=w?' · '+w+(until?' '+X.until+' '+until.slice(8,10)+'.'+until.slice(5,7):''):'';
 var dt=li.querySelector('.dot');if(dt)dt.className='dot '+(st==='ok'?'ok':st==='work'||st==='son'?'wait':'idle')}
function form(li,kind){var o=li.querySelector('.dpt-form');if(o){o.remove();return}var f=el('div','dpt-form'),m=el('div','dpt-msg'),r=el('div','r'),go=el('button','go',kind==='task'?X.go_task:X.go_site),no=el('button','',X.cancel),inp;
 go.type=no.type='button';no.onclick=function(){f.remove()};var d=dep(li).getAttribute('data-d'),n=+li.getAttribute('data-n');
 if(kind==='task'){inp=el('textarea');inp.maxLength=600;inp.placeholder=X.p_task||'';f.appendChild(inp)}
 else{inp=el('select');inp.appendChild(el('option','',X.loading));f.appendChild(inp);fetch(B+'sites',{headers:hd(),cache:'no-store',credentials:'same-origin'}).then(function(q){return q.json()}).then(function(j){inp.innerHTML='';var L=j.items||[];
  if(!L.length){inp.appendChild(el('option','',X.no_sites));go.disabled=true;return}var gn=(dep(li).querySelector('summary b')||{}).textContent||'';
  L.forEach(function(s){var op=el('option','',s.name);op.value=s.id;if(s.name===gn)op.selected=true;inp.appendChild(op)})}).catch(function(){inp.innerHTML='';inp.appendChild(el('option','',X.m_err));go.disabled=true})}
 r.appendChild(go);r.appendChild(no);f.appendChild(r);f.appendChild(m);li.appendChild(f);if(inp.focus)inp.focus();
 go.onclick=function(){go.disabled=true;m.textContent='…';post(kind==='task'?'task':'site',kind==='task'?{d:d,n:n,text:inp.value}:{d:d,n:n,s:+inp.value})
  .then(function(j){mark(li,j.st);m.textContent=kind==='task'?X.m_task:String(X.m_site||'').replace('{n}',j.entry)+(j.warn?' · '+j.warn:'');setTimeout(function(){f.remove()},2500)})
  .catch(function(e){go.disabled=false;m.textContent=e.message})}}
box.addEventListener('click',function(e){var im=e.target.closest('img.dpt-im');if(im&&im.src){var o=el('div');o.id='dpt-big';var i=el('img');i.src=im.src;o.appendChild(i);o.onclick=function(){o.remove()};document.body.appendChild(o);return}
 var fl=e.target.closest('button.dpt-fl');if(fl){get(fl.getAttribute('data-d'),fl.getAttribute('data-f')).then(function(b){var a=el('a');a.href=URL.createObjectURL(b);a.download=fl.getAttribute('data-f');document.body.appendChild(a);a.click();a.remove()}).catch(function(){fl.textContent=X.gone});return}
 var li=e.target.closest('li.dpt-li'),b=e.target.closest('.dpt-b button');
 if(b&&li){if(b.classList.contains('dpt-task')){form(li,'task');return}if(b.classList.contains('dpt-site')){form(li,'site');return}
  var st=b.getAttribute('data-st'),days=1;function put(){
  b.disabled=true;post('state',{d:dep(li).getAttribute('data-d'),n:+li.getAttribute('data-n'),st:st,days:days}).then(function(j){mark(li,j.st,j.until)}).catch(function(e){alert(e.message)}).then(function(){b.disabled=false})}
  if(st==='son')fkAsk(X.days,'1',function(q){days=parseInt(q,10)||1;put()},{num:true});else put();return}
 var s=e.target.closest('button.dpt-seen');if(!s)return;var g=dep(s);s.disabled=true;
 post('seen',{d:g.getAttribute('data-d'),n:+s.getAttribute('data-n')}).then(function(){Array.prototype.forEach.call(g.querySelectorAll('.dpt-new'),function(li){unnew(li);var dt=li.querySelector('.dot');if(dt&&li.getAttribute('data-st')==='new')dt.className='dot idle'});setc(g,0);s.remove()})
 .catch(function(e){s.disabled=false;s.textContent=e.message})});
document.addEventListener('keydown',function(e){if(e.key==='Escape'){var o=document.getElementById('dpt-big');if(o)o.remove()}});})();"""
