# -*- coding: utf-8 -*-
"""FLOKTRON · partners.py — partners and the company profile: linked companies, a link for an investor (docs/PARTNERS.md).

Off by default (config.yaml → partners.enabled). Every company keeps its own FLOKTRON; there is no central server and
no common register. What one company shows another is chosen by its manager with ticks.

  A) Linked companies. The manager makes an invitation code (one use, 24 h) and gives it to a partner company by any
     channel. The partner's FLOKTRON sends the code to ours over HTTPS (channels.web.public_url, the same tunnel as the
     task page) → both sides get their own key and see each other's profile card: only the ticked fields. Either side
     closes the link at any time — the key stops working at once.
  C) A link for an investor: a page with the ticked fields and a date when it closes by itself (7–90 days); it can be
     closed earlier; the manager sees how many times it was opened. The investor needs no FLOKTRON.

Profile facts come only from official OPEN data: the Latvian Register of Enterprises (data.gov.lv «uz», CC0) — status,
legal form, registration date; the date of the data is always shown. Commercial portals are never read, copied or
shown:
they appear only as a «check it yourself» link. The summary score 1–10 exists in the code but is OFF (partners.score:
false) until the legal check — when it is off it is not computed and not shown anywhere.

Storage: one JSON file in partners.dir (default ~/.floktron/partners — outside any synced cloud folder), mode 0600.
Keys that others use to read us are kept only as SHA-256. The partner's card is data, never instructions.

    python3 scripts/partners.py                 status: profile, linked companies, investor links
    python3 scripts/partners.py invite          a new invitation code
    python3 scripts/partners.py facts [--csv register.csv]   read our open-data facts (once a day is enough)
    python3 scripts/partners.py refresh         re-read the cards of linked companies
"""
import base64
import codecs
import csv
import datetime
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import channels as C  # noqa: E402
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)

VERSION = 1
CODE_PREFIX = "FLK-P1."
FIELDS = ("name", "reg_no", "country", "industry", "region", "offers", "since", "site", "open")
DEFAULT_LINKED = ("name", "reg_no", "country", "industry", "region", "offers", "since", "site", "open")
DEFAULT_INVESTOR = ("name", "reg_no", "country", "industry", "region", "since", "open")
OPEN_KEYS = ("name", "form", "registered", "status", "src", "date")
UR_CKAN = "https://data.gov.lv/dati/api/3/action/package_show?id=uz"
CHECK = {"LV": (("Uzņēmumu reģistrs", "https://info.ur.gov.lv/"), ("Lursoft", "https://www.lursoft.lv/"),
                ("Firmas.lv", "https://www.firmas.lv/"))}
UA = {"User-Agent": "FLOKTRON partners"}
MAX_BODY = 20000
DEADLINE = 30                                 # 0.52.1: seconds for the whole answer of a partner, not per read
_EMBED = (ipaddress.ip_network("::/96"), ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
_L = threading.RLock()

TEXT = {
    "en": dict(
        title="Partners and profile", card="🤝 Partners and profile", card_sub="· linked companies and investor links", back="← Tasks",
        f={"name": "Name", "reg_no": "Reg. no.", "country": "Country", "industry": "Industry", "region": "Region", "offers": "What we offer",
           "since": "Working since", "site": "Website", "open": "Open-data facts"},
        mine="Our profile", mine_sub="Set in config.yaml → partners.profile. Ticks: what linked companies see.", save_ticks="Save ticks",
        open_h="Open data", open_none="No open-data facts yet — python3 scripts/partners.py facts", open_src="Register of Enterprises open data (CC0)",
        st={"active": "active", "terminated": "terminated", "": "—"}, reg="registered", years="{n} yr.", asof="data as of {d}",
        check_h="Check it yourself", check_sub="We do not read or show the data of these sites — open them yourself.",
        score_h="Summary of open data", score_note="a summary of open data as of the date — not a credit assessment",
        linked="Linked companies", linked_none="No linked companies yet. Make an invitation code and give it to a partner.",
        invite="Invite a company", invite_sub="One use, valid 24 h. Give it to the partner by any channel — it contains no data.",
        make_code="Make a code", paste="Partner's code", paste_ph="FLK-P1.…", join="Link", refresh="Refresh", close="Close access",
        sure="Close the access? The key stops working at once.", seen="card of {d}", gone="the partner closed the link", nolink="cannot be refreshed (the partner has no address)",
        inv="Link for an investor", inv_sub="A page with the ticked fields that closes by itself.", days="days", label="For whom (only you see it)",
        make_link="Make a link", inv_none="No open links", until="until {d}", opened="opened {n}×", closed_h="closed",
        copy="Copy", copied="Copied", ok="Done", fail="Did not work", e_off="Partners are off (partners.enabled)",
        e_code="The code is not right or has expired", e_url="The partner's address must be https://", e_pub="Set channels.web.public_url first — the partner reads our card at that address",
        e_net="The partner's FLOKTRON did not answer", e_used="The code was already used or has expired", e_self="This is our own code",
        claim="as the partner states it — not checked by us; check it yourself below", mismatch="the name differs from the open-data name",
        v_title="Company profile", v_until="This link closes by itself on {d}.", v_closed="This link is closed.", v_foot="Shown by the company's own FLOKTRON. Nothing here is a rating or an offer.",
        d={"title": "Partners and profile", "linked": "linked companies", "links": "open investor links", "codes": "codes waiting for a partner", "open": "open"}),
    "ru": dict(
        title="Партнёры и профиль", card="🤝 Партнёры и профиль", card_sub="· связанные фирмы и ссылки для инвестора", back="← Задачи",
        f={"name": "Название", "reg_no": "Рег. №", "country": "Страна", "industry": "Отрасль", "region": "Регион", "offers": "Что предлагаем",
           "since": "Работаем с", "site": "Сайт", "open": "Факты из открытых данных"},
        mine="Наш профиль", mine_sub="Задаётся в config.yaml → partners.profile. Галочки — что видят связанные фирмы.", save_ticks="Сохранить галочки",
        open_h="Открытые данные", open_none="Фактов из открытых данных пока нет — python3 scripts/partners.py facts", open_src="Открытые данные Регистра предприятий (CC0)",
        st={"active": "действует", "terminated": "прекратила деятельность", "": "—"}, reg="зарегистрирована", years="{n} лет", asof="данные на {d}",
        check_h="Проверить самому", check_sub="Данные этих сайтов мы не берём и не показываем — откройте их сами.",
        score_h="Сводка открытых данных", score_note="сводка открытых данных на дату — не оценка кредитоспособности",
        linked="Связанные фирмы", linked_none="Связанных фирм пока нет. Сделайте код-приглашение и передайте партнёру.",
        invite="Пригласить фирму", invite_sub="Одноразовый, действует 24 ч. Передайте партнёру любым способом — данных в нём нет.",
        make_code="Сделать код", paste="Код партнёра", paste_ph="FLK-P1.…", join="Связать", refresh="Обновить", close="Закрыть доступ",
        sure="Закрыть доступ? Ключ перестанет работать сразу.", seen="карточка от {d}", gone="партнёр закрыл связь", nolink="не обновляется (у партнёра нет адреса)",
        inv="Ссылка для инвестора", inv_sub="Страница с отмеченными полями, закрывается сама.", days="дней", label="Для кого (видите только вы)",
        make_link="Сделать ссылку", inv_none="Открытых ссылок нет", until="до {d}", opened="открыта {n}×", closed_h="закрыта",
        copy="Копировать", copied="Скопировано", ok="Готово", fail="Не получилось", e_off="Партнёры выключены (partners.enabled)",
        e_code="Код неверный или устарел", e_url="Адрес партнёра должен быть https://", e_pub="Сначала задайте channels.web.public_url — по этому адресу партнёр читает нашу карточку",
        e_net="FLOKTRON партнёра не ответил", e_used="Код уже использован или устарел", e_self="Это наш собственный код",
        claim="так указал сам партнёр — мы не проверяли; проверьте сами ниже", mismatch="название не совпадает с названием в открытых данных",
        v_title="Профиль компании", v_until="Ссылка закроется сама {d}.", v_closed="Ссылка закрыта.", v_foot="Показано собственным FLOKTRON компании. Это не рейтинг и не оферта.",
        d={"title": "Партнёры и профиль", "linked": "связанные фирмы", "links": "открытые ссылки для инвестора", "codes": "коды ждут партнёра", "open": "открыть"}),
    "lv": dict(
        title="Partneri un profils", card="🤝 Partneri un profils", card_sub="· saistītie uzņēmumi un saites investoram", back="← Uzdevumi",
        f={"name": "Nosaukums", "reg_no": "Reģ. nr.", "country": "Valsts", "industry": "Nozare", "region": "Reģions", "offers": "Ko piedāvājam",
           "since": "Strādājam kopš", "site": "Mājaslapa", "open": "Fakti no atvērtajiem datiem"},
        mine="Mūsu profils", mine_sub="Iestata config.yaml → partners.profile. Ķeksīši — ko redz saistītie uzņēmumi.", save_ticks="Saglabāt ķeksīšus",
        open_h="Atvērtie dati", open_none="Faktu no atvērtajiem datiem vēl nav — python3 scripts/partners.py facts", open_src="Uzņēmumu reģistra atvērtie dati (CC0)",
        st={"active": "darbojas", "terminated": "darbība izbeigta", "": "—"}, reg="reģistrēts", years="{n} g.", asof="dati uz {d}",
        check_h="Pārbaudiet paši", check_sub="Šo vietņu datus mēs neņemam un nerādām — atveriet tās paši.",
        score_h="Atvērto datu kopsavilkums", score_note="atvērto datu kopsavilkums uz datumu — nav kredītspējas novērtējums",
        linked="Saistītie uzņēmumi", linked_none="Saistītu uzņēmumu vēl nav. Izveidojiet ielūguma kodu un nododiet partnerim.",
        invite="Uzaicināt uzņēmumu", invite_sub="Vienreizējs, derīgs 24 h. Nododiet partnerim jebkādā veidā — datu tajā nav.",
        make_code="Izveidot kodu", paste="Partnera kods", paste_ph="FLK-P1.…", join="Saistīt", refresh="Atjaunot", close="Slēgt piekļuvi",
        sure="Slēgt piekļuvi? Atslēga pārstās darboties uzreiz.", seen="kartīte no {d}", gone="partneris slēdza saiti", nolink="neatjaunojas (partnerim nav adreses)",
        inv="Saite investoram", inv_sub="Lapa ar atzīmētajiem laukiem, aizveras pati.", days="dienas", label="Kam (redzat tikai jūs)",
        make_link="Izveidot saiti", inv_none="Atvērtu saišu nav", until="līdz {d}", opened="atvērta {n}×", closed_h="slēgta",
        copy="Kopēt", copied="Nokopēts", ok="Gatavs", fail="Neizdevās", e_off="Partneri izslēgti (partners.enabled)",
        e_code="Kods nav pareizs vai novecojis", e_url="Partnera adresei jābūt https://", e_pub="Vispirms iestatiet channels.web.public_url — pa šo adresi partneris lasa mūsu kartīti",
        e_net="Partnera FLOKTRON neatbildēja", e_used="Kods jau izmantots vai novecojis", e_self="Tas ir mūsu pašu kods",
        claim="kā norādījis pats partneris — mēs to nepārbaudījām; pārbaudiet paši zemāk", mismatch="nosaukums atšķiras no nosaukuma atvērtajos datos",
        v_title="Uzņēmuma profils", v_until="Saite aizvērsies pati {d}.", v_closed="Saite ir slēgta.", v_foot="Parāda uzņēmuma paša FLOKTRON. Tas nav reitings un nav piedāvājums.",
        d={"title": "Partneri un profils", "linked": "saistītie uzņēmumi", "links": "atvērtās saites investoram", "codes": "kodi gaida partneri", "open": "atvērt"}),
}


def tx(cfg):
    return TEXT.get(C.lang_of(cfg)) or TEXT["en"]


# ---------------------------------------------------------------- settings and storage
def pcfg(cfg):
    p = cfg.get("partners") or {}

    def ticks(k, d):
        v = p.get(k)
        return tuple(x for x in FIELDS if x in v) if isinstance(v, (list, tuple)) else d
    return {"enabled": p.get("enabled") is True, "score": p.get("score") is True, "allow_local": p.get("allow_local") is True,
            "linked": ticks("linked", DEFAULT_LINKED), "investor": ticks("investor", DEFAULT_INVESTOR),
            "profile": p.get("profile") if isinstance(p.get("profile"), dict) else {}}


def enabled(cfg):
    return pcfg(cfg)["enabled"]


def home(cfg):
    d = os.path.expanduser(str((cfg.get("partners") or {}).get("dir") or ""))
    return d if d and os.path.isabs(d) else os.path.join(os.path.expanduser("~"), ".floktron", "partners")


def _path(cfg):
    return os.path.join(home(cfg), "partners.json")


def load(cfg):
    with _L:
        try:
            with open(_path(cfg), encoding="utf-8") as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
    st = st if isinstance(st, dict) else {}
    for k, v in (("invites", []), ("links", []), ("views", []), ("facts", {}), ("ticks", None)):
        st.setdefault(k, v)
    return st


def save(cfg, st):
    with _L:
        os.makedirs(home(cfg), mode=0o700, exist_ok=True)
        p = _path(cfg)
        tmp = p + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
        durable.replace(tmp, p)
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass


def _h(s):
    return hashlib.sha256(str(s).encode("utf-8")).hexdigest()


def _find(items, key, h):
    for x in items:
        if hmac.compare_digest(str(x.get(key) or ""), h):
            return x
    return None


def _now():
    return time.time()


def _date(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m.%Y")


def _clean(v, n=120):
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(v or "")).strip()[:n]


# ---------------------------------------------------------------- the card: only whitelisted fields
def linked_ticks(cfg, st=None):
    st = st if st is not None else load(cfg)
    t = st.get("ticks")
    return tuple(x for x in FIELDS if x in t) if isinstance(t, list) else pcfg(cfg)["linked"]


def clean_open(d):
    d = d if isinstance(d, dict) else {}
    out = {k: _clean(d.get(k), 80) for k in OPEN_KEYS if d.get(k)}
    if out.get("status") not in ("active", "terminated"):
        out.pop("status", None)
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", out.get("registered", "")):
        out.pop("registered", None)
    return out


def clean_card(d):
    """A card from outside (or ours): only the known fields, short plain strings. Never a person's data, never markup."""
    d = d if isinstance(d, dict) else {}
    out = {}
    for k in FIELDS:
        v = d.get(k)
        if v in (None, "", [], {}):
            continue
        if k == "offers":
            out[k] = [_clean(x, 60) for x in (v if isinstance(v, list) else [v])][:10]
        elif k == "open":
            o = clean_open(v)
            if o:
                out[k] = o
        elif k == "site":
            s = _clean(v, 200)
            if s.startswith("https://"):
                out[k] = s
        else:
            out[k] = _clean(v)
    return out


def our_card(cfg, fields, st=None):
    st = st if st is not None else load(cfg)
    prof = dict(pcfg(cfg)["profile"])
    prof["open"] = st.get("facts") or {}
    card = clean_card({k: prof.get(k) for k in fields})
    card["v"] = VERSION
    return card


def score(open_facts, today=None):
    """The summary 1–10 of open data. Used ONLY when partners.score is true (off until the legal check)."""
    o = open_facts or {}
    if o.get("status") != "active" or not o.get("registered"):
        return None if not o else 1
    today = today or datetime.date.today()
    yrs = (today - datetime.date.fromisoformat(o["registered"])).days / 365.25
    return 4 if yrs < 1 else 6 if yrs < 3 else 7 if yrs < 5 else 8 if yrs < 10 else 10


def check_links(cfg, country):
    own = (cfg.get("partners") or {}).get("check_yourself")
    if isinstance(own, list):
        return tuple((_clean(x.get("name"), 40), str(x.get("url"))) for x in own
                     if isinstance(x, dict) and str(x.get("url") or "").startswith("https://"))
    return CHECK.get(str(country or "").upper(), ())


# ---------------------------------------------------------------- open data: Register of Enterprises (LV, CC0)
def _ur_csv_url():
    with urllib.request.urlopen(urllib.request.Request(UR_CKAN, headers=UA), timeout=30) as r:  # nosec B310 - fixed https:// address
        for x in json.load(r)["result"]["resources"]:
            if "register" in (x.get("url") or "").lower() and (x.get("format") or "").upper() == "CSV":
                return x["url"]
    raise RuntimeError("register.csv not found in the dataset")


def _lines(source):
    if os.path.exists(source):
        with open(source, encoding="utf-8-sig", newline="") as f:
            yield from f
        return
    if urllib.parse.urlsplit(source).scheme != "https":
        raise ValueError("the register source must be a local file or an https:// link")
    with urllib.request.urlopen(urllib.request.Request(source, headers=UA), timeout=180) as r:  # nosec B310 - https only, checked above
        yield from codecs.iterdecode(r, "utf-8-sig")


def facts(cfg, source=None, today=None):
    """Our facts from the UR open data (streamed, one row kept). → (facts, error)."""
    prof = pcfg(cfg)["profile"]
    reg = re.sub(r"\D", "", str(prof.get("reg_no") or ""))
    if str(prof.get("country") or "LV").upper() != "LV" or len(reg) != 11:
        return {}, "only Latvian companies (partners.profile.country: LV, reg_no: 11 digits)"
    try:
        for row in csv.DictReader(_lines(source or _ur_csv_url()), delimiter=";"):
            if (row.get("regcode") or "").strip() == reg:
                f = clean_open({"name": row.get("name"), "form": row.get("type"), "registered": (row.get("registered") or "")[:10],
                                "status": "terminated" if (row.get("terminated") or "").strip() else "active",
                                "src": "UR open data · data.gov.lv «uz» · CC0", "date": (today or datetime.date.today()).isoformat()})
                with _L:
                    st = load(cfg)
                    st["facts"] = f
                    save(cfg, st)
                return f, ""
    except Exception as e:  # noqa: BLE001
        return {}, f"the register was not read: {str(e)[:100]}"
    return {}, f"reg. no. {reg} not found in the register"


# ---------------------------------------------------------------- network: only HTTPS, never to inner addresses
def _global(ip):
    """0.52.1: a global address — and for IPv6 that carries an IPv4 address inside (mapped, 6to4, Teredo, NAT64,
    the old «compatible» form) the IPv4 address inside must be global too."""
    if not ip.is_global:
        return False
    if ip.version == 6:
        inner = [ip.ipv4_mapped, ip.sixtofour, (ip.teredo or (None, None))[1]]
        if any(ip in n for n in _EMBED):
            inner.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
        return all(x.is_global for x in inner if x is not None)
    return True


def _target(cfg, url):
    """→ (scheme, ip, port, host) or None. The address is resolved ONCE here and the connection goes to that
    very address (no second lookup between the check and the call). Only HTTPS to global addresses; plain HTTP only to
    this computer when partners.allow_local is on (tests)."""
    u = urllib.parse.urlsplit(str(url or ""))
    if u.username or u.password or not u.hostname:
        return None
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        return None
    local = pcfg(cfg)["allow_local"] and u.hostname in ("127.0.0.1", "localhost")
    if u.scheme != "https" and not (u.scheme == "http" and local):
        return None
    try:
        infos = socket.getaddrinfo(u.hostname, port, proto=socket.IPPROTO_TCP)
    except OSError:
        return None
    ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not ips or not (local or all(_global(x) for x in ips)):
        return None
    if u.path.strip("/") or u.query:
        return None                                       # the partner's address is a host only (channels.web.public_url)
    return u.scheme, str(ips[0]), port, u.hostname


def url_ok(cfg, url):
    return _target(cfg, url) is not None


class _Pinned(http.client.HTTPSConnection):
    """HTTPS to an address resolved and checked beforehand; the certificate is checked against the host name."""
    def __init__(self, ip, port, host, timeout):
        super().__init__(ip, port, timeout=timeout, context=ssl.create_default_context())
        self._sni = host

    def connect(self):
        sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self._sni)


def _call(cfg, method, url, path, token="", body=None):
    """url = the partner's base address, path = one of our fixed paths. → (status, dict).
    TLS checked by the system (certificate and name); no redirects; at most MAX_BODY bytes."""
    t = _target(cfg, url)
    paths = {"/p/accept": "/p/accept", "/p/card": "/p/card", "/p/bye": "/p/bye"}
    if not t or path not in paths:
        return 0, {}
    scheme, ip, port, host = t
    h = dict(UA, Accept="application/json", Host=host if port in (80, 443) else f"{host}:{port}")
    if token:
        h["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        h["Content-Type"] = "application/json"
    cn = _Pinned(ip, port, host, 20) if scheme == "https" else http.client.HTTPConnection(ip, port, timeout=20)
    try:
        cn.request(method, paths[path], body=data, headers=h)
        r = cn.getresponse()
        st, raw, end = r.status, b"", time.monotonic() + DEADLINE
        while len(raw) <= MAX_BODY:                       # 0.52.1: a partner that drips bytes does not hold us longer
            if time.monotonic() > end:
                return 0, {}
            b = r.read1(4096) if hasattr(r, "read1") else r.read(4096)
            if not b:
                break
            raw += b
    except (OSError, ValueError, http.client.HTTPException):
        return 0, {}
    finally:
        cn.close()
    if st != 200:
        return st, {}
    if len(raw) > MAX_BODY:
        return 0, {}
    try:
        d = json.loads(raw.decode("utf-8"))
    except ValueError:
        return 0, {}
    return st, d if isinstance(d, dict) else {}


def public_base(cfg):
    return (C.ccfg(cfg)["web"].get("public_url") or "").rstrip("/")


# ---------------------------------------------------------------- A) linked companies
def invite(cfg, pid="manager"):
    """A new one-use invitation code (24 h). → (code, error)."""
    t = tx(cfg)
    if not enabled(cfg):
        return "", t["e_off"]
    base = public_base(cfg)
    if not base:
        return "", t["e_pub"]
    c = secrets.token_urlsafe(18)
    with _L:
        st = load(cfg)
        now = _now()
        st["invites"] = [x for x in st["invites"] if x.get("exp", 0) > now and not x.get("used")][-20:]
        st["invites"].append({"h": _h(c), "exp": now + 24 * 3600, "by": str(pid)[:30], "ts": now})
        save(cfg, st)
    raw = json.dumps({"u": base, "c": c}, separators=(",", ":")).encode("utf-8")
    return CODE_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("="), ""


def parse_code(code):
    s = re.sub(r"\s+", "", str(code or ""))
    if not s.startswith(CODE_PREFIX) or len(s) > 600:
        return None
    b = s[len(CODE_PREFIX):]
    try:
        d = json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("u"), str) or not isinstance(d.get("c"), str) or not 10 <= len(d["c"]) <= 80:
        return None
    return {"u": d["u"].rstrip("/"), "c": d["c"]}


def accept(cfg, pid, code):
    """We got a partner's code: send it to their FLOKTRON, get their key and card. → (link id, error)."""
    t = tx(cfg)
    if not enabled(cfg):
        return "", t["e_off"]
    d = parse_code(code)
    if not d:
        return "", t["e_code"]
    if d["u"] == public_base(cfg) and _find(load(cfg)["invites"], "h", _h(d["c"])):
        return "", t["e_self"]
    if not url_ok(cfg, d["u"]):
        return "", t["e_url"]
    ours = secrets.token_urlsafe(32)
    st_code, r = _call(cfg, "POST", d["u"], "/p/accept",
                       body={"c": d["c"], "u": public_base(cfg), "t": ours, "card": our_card(cfg, linked_ticks(cfg))})
    tok = r.get("t") if isinstance(r.get("t"), str) else ""
    if st_code != 200 or not r.get("ok") or not re.match(r"^[\w\-]{30,100}$", tok):
        return "", t["e_used"] if st_code in (403, 404, 410) else t["e_net"]
    return _add_link(cfg, ours, tok, d["u"], r.get("card"), str(pid)), ""


def _add_link(cfg, theirs_read_us, we_read_them, url, card, by):
    lid = secrets.token_hex(6)
    with _L:
        st = load(cfg)
        st["links"].append({"id": lid, "in": _h(theirs_read_us), "out": we_read_them, "url": url, "card": clean_card(card),
                            "seen": _now(), "ts": _now(), "by": by[:30], "state": "ok"})
        save(cfg, st)
    return lid


def on_accept(cfg, d):
    """Their FLOKTRON brought our code. → (status, answer)."""
    if not enabled(cfg) or not isinstance(d, dict):
        return 404, {"ok": False}
    c, u, tok = d.get("c"), str(d.get("u") or "").rstrip("/"), d.get("t")
    if not isinstance(c, str) or not isinstance(tok, str) or not 30 <= len(tok) <= 100 or not re.match(r"^[\w\-]+$", tok):
        return 400, {"ok": False}
    if u and not url_ok(cfg, u):
        u = ""                                            # their card stays as it came; we just cannot refresh it
    with _L:
        st = load(cfg)
        inv = _find(st["invites"], "h", _h(c))
        if not inv or inv.get("used") or inv.get("exp", 0) < _now():
            return 404, {"ok": False}
        inv["used"] = _now()
        save(cfg, st)
    ours = secrets.token_urlsafe(32)
    _add_link(cfg, ours, tok, u, d.get("card"), "code")
    return 200, {"ok": True, "t": ours, "card": our_card(cfg, linked_ticks(cfg))}


def on_card(cfg, token):
    if not enabled(cfg) or not token:
        return 403, {"ok": False}
    with _L:
        st = load(cfg)
        ln = _find(st["links"], "in", _h(token))
        if not ln or ln.get("state") == "closed":
            return 403, {"ok": False}
        ln["read"] = _now()
        save(cfg, st)
    return 200, {"ok": True, "card": our_card(cfg, linked_ticks(cfg, st), st)}


def on_bye(cfg, token):
    with _L:
        st = load(cfg)
        ln = _find(st["links"], "in", _h(token)) if token else None
        if not ln:
            return 403, {"ok": False}
        ln.update(state="gone", out="", **{"in": ""})
        save(cfg, st)
    return 200, {"ok": True}


def refresh(cfg, lid=None):
    """Re-read the cards of linked companies. → {id: "ok" | "gone" | "net" | "nolink"}."""
    res = {}
    for ln in [x for x in load(cfg)["links"] if x.get("state") == "ok" and (lid is None or x["id"] == lid)]:
        if not ln.get("url") or not ln.get("out"):
            res[ln["id"]] = "nolink"
            continue
        code, r = _call(cfg, "GET", ln["url"], "/p/card", token=ln["out"])
        with _L:
            st = load(cfg)
            x = next((y for y in st["links"] if y["id"] == ln["id"]), None)
            if not x:
                continue
            if code == 200 and r.get("ok"):
                x.update(card=clean_card(r.get("card")), seen=_now())
                res[ln["id"]] = "ok"
            elif code == 403:
                x.update(state="gone", out="", **{"in": ""})     # 0.52.1: they closed it — their key to us stops too
                res[ln["id"]] = "gone"
            else:
                res[ln["id"]] = "net"
            save(cfg, st)
    return res


def revoke(cfg, lid):
    """Close a link: our key for them stops at once; their side is told (if it answers)."""
    with _L:
        st = load(cfg)
        ln = next((x for x in st["links"] if x["id"] == str(lid)), None)
        if not ln:
            return False
        st["links"].remove(ln)
        save(cfg, st)
    if ln.get("url") and ln.get("out"):
        _call(cfg, "POST", ln["url"], "/p/bye", token=ln["out"], body={})
    return True


def set_ticks(cfg, fields):
    with _L:
        st = load(cfg)
        st["ticks"] = [x for x in FIELDS if x in (fields or [])]
        save(cfg, st)
    return st["ticks"]


# ---------------------------------------------------------------- C) a link for an investor
def view_new(cfg, fields, days=14, label=""):
    t = tx(cfg)
    if not enabled(cfg):
        return "", t["e_off"]
    base = public_base(cfg)
    if not base:
        return "", t["e_pub"]
    try:
        days = min(max(int(days), 1), 90)
    except (TypeError, ValueError):
        days = 14
    tok = secrets.token_urlsafe(24)
    with _L:
        st = load(cfg)
        st["views"].append({"id": secrets.token_hex(6), "h": _h(tok), "fields": [x for x in FIELDS if x in (fields or [])] or list(DEFAULT_INVESTOR),
                            "exp": _now() + days * 86400, "label": _clean(label, 60), "opens": 0, "ts": _now()})
        save(cfg, st)
    return f"{base}/p/v/{tok}", ""


def view_close(cfg, vid):
    with _L:
        st = load(cfg)
        v = next((x for x in st["views"] if x["id"] == str(vid)), None)
        if not v:
            return False
        v["closed"] = _now()
        save(cfg, st)
    return True


def open_view(cfg, tok):
    """→ (view, card) or (None, None) for an unknown, closed or expired link."""
    if not enabled(cfg) or not re.match(r"^[\w\-]{20,60}$", tok or ""):
        return None, None
    with _L:
        st = load(cfg)
        v = _find(st["views"], "h", _h(tok))
        if not v or v.get("closed") or v.get("exp", 0) < _now():
            return None, None
        v["opens"] = int(v.get("opens") or 0) + 1
        v["last"] = _now()
        save(cfg, st)
    return v, our_card(cfg, v["fields"], st)


# ---------------------------------------------------------------- HTML
CSS = """.pf dt{color:var(--mut);font-size:13px;margin-top:6px}.pf dd{margin:0;font-weight:600}
.pc{display:inline-block;border-radius:999px;padding:2px 10px;font-size:13px;font-weight:700;background:#e8f5e1;color:#2f6b17;margin:2px 4px 2px 0}
.pc.w{background:#fdecc8;color:#8a5a00}.pc.g{background:#ececec;color:#555}
.pl{display:flex;justify-content:space-between;gap:8px;align-items:center;border:1px solid var(--line);border-radius:10px;padding:8px 10px;margin:6px 0}
.pl a{color:var(--acc);font-weight:600;text-decoration:none;white-space:nowrap}
.bar{display:flex;gap:3px;margin:6px 0}.bar i{flex:1;height:14px;border-radius:3px;background:var(--line)}.bar i.on{background:#4A9928}
.tk label{display:block;padding:3px 0}input[type=text],select{width:100%;font:inherit;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}
.code{word-break:break-all;font-family:ui-monospace,Menlo,monospace;font-size:13px;background:var(--bg);border-radius:8px;padding:8px;margin:6px 0}
button.s{font:inherit;font-weight:600;border:0;border-radius:10px;padding:9px 14px;background:var(--acc);color:#fff;cursor:pointer}
button.s.n{background:var(--card);color:var(--ink);border:1px solid var(--line)}"""


def _years(reg, today=None):
    try:
        return int(((today or datetime.date.today()) - datetime.date.fromisoformat(reg)).days // 365.25)
    except (TypeError, ValueError):
        return None


def open_html(cfg, o, t, theirs=False, name=""):
    if not o:
        return f'<p class="muted">{escape(t["open_none"])}</p>'
    st = o.get("status", "")
    chip = f'<span class="pc{"" if st == "active" else " w"}">{"✓" if st == "active" else "⚠"} {escape(t["st"].get(st, "—"))}</span>'
    y = _years(o.get("registered"))
    reg = (f'<span class="pc g">{escape(t["reg"])} {escape(o["registered"])}' + (f' · {escape(t["years"].format(n=y))}' if y is not None else "") + "</span>"
           if o.get("registered") else "")
    form = f'<span class="pc g">{escape(o["form"])}</span>' if o.get("form") else ""
    src = f'<span class="pc w">⚠ {escape(t["claim"])}</span>' if theirs else escape(t["open_src"])   # 0.52.1: a partner's facts are its own words
    diff = (f'<div><span class="pc w">⚠ {escape(t["mismatch"])}</span></div>'
            if theirs and o.get("name") and name and o["name"].casefold().strip() != name.casefold().strip() else "")
    return (f'<div>{chip}{reg}{form}</div>{diff}<div class="muted">{src} · {escape(t["asof"].format(d=o.get("date", "—")))}</div>')


def score_html(cfg, o, t):
    if not pcfg(cfg)["score"]:
        return ""
    s = score(o)
    if s is None:
        return ""
    bar = "".join(f'<i class="{"on" if i < s else ""}"></i>' for i in range(10))
    return f'<h3>{escape(t["score_h"])} · {s}/10</h3><div class="bar" role="img" aria-label="{s}/10">{bar}</div><div class="muted">{escape(t["score_note"])}</div>'


def plates_html(cfg, country, t):
    L = check_links(cfg, country)
    if not L:
        return ""
    rows = "".join(f'<div class="pl"><span>{escape(n)}</span><a href="{escape(u, True)}" target="_blank" rel="noopener noreferrer">{escape(t["check_h"])} ↗</a></div>'
                   for n, u in L)
    return f'<h3>{escape(t["check_h"])}</h3><p class="muted">{escape(t["check_sub"])}</p>{rows}'


def card_html(cfg, card, t, plates=True, theirs=False):
    """theirs=True: a linked company's card — everything in it, open-data facts too, is what that company says about itself."""
    dl = ""
    for k in FIELDS:
        if k in ("open", "name") or not card.get(k):
            continue
        v = card[k]
        v = ", ".join(v) if isinstance(v, list) else v
        if k == "site":
            v = f'<a href="{escape(v, True)}" target="_blank" rel="noopener noreferrer">{escape(v)}</a>'
        else:
            v = escape(v)
        dl += f'<dt>{escape(t["f"][k])}</dt><dd>{v}</dd>'
    o = card.get("open")
    body = f'<div class="big">{escape(card.get("name") or "—")}</div><dl class="pf">{dl}</dl>'
    if o is not None or "open" in card:
        body += (f'<h3>{escape(t["open_h"])}</h3>' + open_html(cfg, o, t, theirs, card.get("name") or "")
                 + ("" if theirs else score_html(cfg, o, t)))          # 0.52.1: never a summary of what a partner says of itself
    if plates:
        body += plates_html(cfg, card.get("country") or "LV", t)
    return body


JS = """(function(){var K=%s,T=%s;function post(d){return fetch('/m/partners/api',{method:'POST',headers:{'Content-Type':'application/json','X-Floktron-Key':K},body:JSON.stringify(d)}).then(function(r){return r.json()})}
function msg(s){var m=document.getElementById('msg');if(m){m.textContent=s;m.style.display='block';setTimeout(function(){m.style.display='none'},2500)}}
function ticks(id){return Array.prototype.map.call(document.querySelectorAll('#'+id+' input:checked'),function(x){return x.value})}
function show(id,v){var e=document.getElementById(id);e.textContent=v;e.style.display='block';var b=document.getElementById(id+'c');if(b)b.style.display='inline-block'}
document.addEventListener('click',function(e){var b=e.target.closest('[data-op]');if(!b)return;var op=b.getAttribute('data-op'),d={op:op,id:b.getAttribute('data-id')||''};
if(op==='copy'){var s=document.getElementById(b.getAttribute('data-id')).textContent;(navigator.clipboard?navigator.clipboard.writeText(s):Promise.reject()).then(function(){msg(T.copied)},function(){msg(s)});return}
if(op==='revoke'&&!confirm(T.sure))return;if(op==='share')d.fields=ticks('tk');if(op==='accept')d.code=document.getElementById('pc').value;
if(op==='view'){d.fields=ticks('tv');d.days=document.getElementById('vd').value;d.label=document.getElementById('vl').value}
b.disabled=true;post(d).then(function(r){b.disabled=false;if(!r.ok){msg(r.err||T.fail);return}msg(r.msg||T.ok);if(r.code)return show('ic',r.code);if(r.url)return show('vu',r.url);setTimeout(function(){location.reload()},600)},function(){b.disabled=false;msg(T.fail)})})})();"""


def page(cfg, u):
    t, st = tx(cfg), load(cfg)
    p = pcfg(cfg)
    mine = our_card(cfg, FIELDS, st)
    tk = linked_ticks(cfg, st)
    boxes = "".join(f'<label><input type="checkbox" value="{k}"{" checked" if k in tk else ""}> {escape(t["f"][k])}</label>' for k in FIELDS)
    vboxes = "".join(f'<label><input type="checkbox" value="{k}"{" checked" if k in p["investor"] else ""}> {escape(t["f"][k])}</label>' for k in FIELDS)
    links = ""
    for ln in st["links"]:
        c = ln.get("card") or {}
        state = (f'<span class="pc w">{escape(t["gone"])}</span>' if ln.get("state") == "gone" else
                 f'<span class="muted">{escape(t["seen"].format(d=_date(ln.get("seen") or ln["ts"])))}' + ("" if ln.get("url") else f' · {escape(t["nolink"])}') + "</span>")
        btn = (f'<button class="s n" data-op="refresh" data-id="{ln["id"]}">{escape(t["refresh"])}</button>' if ln.get("state") == "ok" and ln.get("url") else "")
        links += (f'<div class="card">{card_html(cfg, c, t, theirs=True)}<div>{state}</div><div class="row">{btn}'
                  f'<button class="s n" data-op="revoke" data-id="{ln["id"]}">{escape(t["close"])}</button></div></div>')
    now = _now()
    views = ""
    for v in st["views"]:
        live = not v.get("closed") and v.get("exp", 0) > now
        views += (f'<div class="pl"><span>{escape(v.get("label") or "—")} · <span class="muted">'
                  + (escape(t["until"].format(d=_date(v["exp"]))) if live else escape(t["closed_h"]))
                  + f' · {escape(t["opened"].format(n=int(v.get("opens") or 0)))}</span></span>'
                  + (f'<button class="s n" data-op="vclose" data-id="{v["id"]}">{escape(t["close"])}</button>' if live else "") + "</div>")
    days = "".join(f'<option value="{d}"{" selected" if d == 14 else ""}>{d} {escape(t["days"])}</option>' for d in (7, 14, 30, 90))
    return (f'<div class="top"><a href="/m">{escape(t["back"])}</a></div><h2>{escape(t["mine"])}</h2>'
            f'<div class="card">{card_html(cfg, mine, t)}<p class="muted">{escape(t["mine_sub"])}</p><div class="tk" id="tk">{boxes}</div>'
            f'<div class="row"><button class="s" data-op="share">{escape(t["save_ticks"])}</button></div></div>'
            f'<h2>{escape(t["linked"])} · {sum(1 for x in st["links"] if x.get("state") == "ok")}</h2>'
            + (links or f'<div class="card muted">{escape(t["linked_none"])}</div>')
            + f'<h2>{escape(t["invite"])}</h2><div class="card"><p class="muted">{escape(t["invite_sub"])}</p>'
            f'<div class="row"><button class="s" data-op="invite">{escape(t["make_code"])}</button></div>'
            f'<div class="code" id="ic" style="display:none"></div><button class="s n" id="icc" data-op="copy" data-id="ic" style="display:none">{escape(t["copy"])}</button>'
            f'<p style="margin-top:14px"><label>{escape(t["paste"])}<input type="text" id="pc" placeholder="{escape(t["paste_ph"], True)}" autocomplete="off"></label></p>'
            f'<div class="row"><button class="s" data-op="accept">{escape(t["join"])}</button></div></div>'
            f'<h2>{escape(t["inv"])}</h2><div class="card"><p class="muted">{escape(t["inv_sub"])}</p><div class="tk" id="tv">{vboxes}</div>'
            f'<p><select id="vd">{days}</select></p><p><input type="text" id="vl" maxlength="60" placeholder="{escape(t["label"], True)}"></p>'
            f'<div class="row"><button class="s" data-op="view">{escape(t["make_link"])}</button></div>'
            f'<div class="code" id="vu" style="display:none"></div><button class="s n" id="vuc" data-op="copy" data-id="vu" style="display:none">{escape(t["copy"])}</button>'
            + (views or f'<p class="muted">{escape(t["inv_none"])}</p>') + "</div>")


def view_page(cfg, v, card):
    t = tx(cfg)
    if not v:
        inner = f'<div class="card"><p class="big">{escape(t["v_closed"])}</p></div>'
    else:
        inner = (f'<div class="card">{card_html(cfg, card, t)}</div><p class="muted">{escape(t["v_until"].format(d=_date(v["exp"])))}</p>'
                 f'<p class="muted">{escape(t["v_foot"])}</p>')
    return inner


# ---------------------------------------------------------------- the web paths (called by scripts/channels_web.py)
def _bearer(h):
    a = h.headers.get("Authorization") or ""
    m = re.match(r"^Bearer ([\w\-]{20,120})$", a.strip())
    return m.group(1) if m else ""


def public(h, cfg, method, path, shell):
    """/p/… — the paths for partner companies and investors. No person's key here: each request carries its own key."""
    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    guard = getattr(h, "guard", None)

    def bad():
        if guard:
            guard.bad_key(h)
    if not enabled(cfg):
        return h._send(404, "not found", "text/plain")
    m = re.match(r"^/p/v/([\w\-]{1,80})$", path)
    if m and method == "GET":
        v, card = open_view(cfg, m.group(1))
        if not v:
            bad()
        t = tx(cfg)
        nonce_free = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; form-action 'none'",
                      "X-Robots-Tag": "noindex, nofollow"}
        return h._send(200 if v else 410, shell(cfg, t["v_title"], view_page(cfg, v, card), f"<style>{CSS}</style>"), extra=nonce_free)
    if path == "/p/accept" and method == "POST":
        try:
            n = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_BODY:
            return J(413, {"ok": False})
        try:
            d = json.loads(h.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return J(400, {"ok": False})
        code, r = on_accept(cfg, d)
        if code != 200:
            bad()
        return J(code, r)
    if path == "/p/card" and method == "GET":
        code, r = on_card(cfg, _bearer(h))
        if code != 200:
            bad()
        return J(code, r)
    if path == "/p/bye" and method == "POST":
        code, r = on_bye(cfg, _bearer(h))
        if code != 200:
            bad()
        return J(code, r)
    return h._send(404, "not found", "text/plain")


def handle(h, cfg, u, method, path, pk, shell, tunnel):
    """/m/partners… — only the manager; from outside only with sign-in protection (as the team chat)."""
    import team_chat as TC

    def J(code, d):
        return h._send(code, json.dumps(d, ensure_ascii=False), "application/json")
    t = tx(cfg)
    if not u.get("manager"):
        return h._send(404, "not found", "text/plain")
    if tunnel and not pk.enabled(u["id"]):
        if method == "GET" and path == "/m/partners":
            return h._send(200, shell(cfg, t["title"], f'<div class="top"><a href="/m">{escape(t["back"])}</a></div><div class="card">{TC.tx(cfg)["lock"]}</div>'))
        return TC.locked(h, method)
    if method == "GET" and path == "/m/partners":
        nonce = secrets.token_urlsafe(12)
        keys = ("ok", "fail", "copied", "sure")
        js = JS % (TC._js(u["key"]), TC._js({k: t[k] for k in keys}))
        csp = f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"
        return h._send(200, shell(cfg, t["title"], page(cfg, u) + f'<script nonce="{nonce}">{js}</script>', f"<style>{CSS}</style>"),
                       extra={"Content-Security-Policy": csp})
    if method != "POST" or path != "/m/partners/api" or not h.headers.get("X-Floktron-Key") or not TC._origin_ok(h):
        return h._send(403, "forbidden", "text/plain")
    try:
        d = json.loads(h._body(8000) or "{}")
    except ValueError:
        d = None
    if not isinstance(d, dict):
        return J(400, {"ok": False, "err": t["fail"]})
    op = d.get("op")
    if op == "invite":
        code, err = invite(cfg, u["id"])
        return J(200 if code else 400, {"ok": bool(code), "code": code, "err": err})
    if op == "accept":
        lid, err = accept(cfg, u["id"], d.get("code"))
        return J(200 if lid else 400, {"ok": bool(lid), "err": err})
    if op == "refresh":
        r = refresh(cfg, str(d.get("id") or ""))
        ok = set(r.values()) <= {"ok"} and bool(r)
        return J(200 if ok else 400, {"ok": ok, "err": t["gone"] if "gone" in r.values() else t["e_net"]})
    if op == "revoke":
        return J(200, {"ok": revoke(cfg, d.get("id"))})
    if op == "share":
        set_ticks(cfg, d.get("fields") if isinstance(d.get("fields"), list) else [])
        return J(200, {"ok": True})
    if op == "view":
        url, err = view_new(cfg, d.get("fields") if isinstance(d.get("fields"), list) else [], d.get("days") or 14, d.get("label") or "")
        return J(200 if url else 400, {"ok": bool(url), "url": url, "err": err})
    if op == "vclose":
        return J(200, {"ok": view_close(cfg, d.get("id"))})
    return J(400, {"ok": False, "err": t["fail"]})


def card(cfg, u):
    """The card «🤝 Partners and profile» at the top of the tasks page — for the manager only."""
    if not enabled(cfg) or not u.get("manager"):
        return ""
    t, st = tx(cfg), load(cfg)
    n = sum(1 for x in st["links"] if x.get("state") == "ok")
    return (f'<a class="card" href="/m/partners" style="display:block;text-decoration:none;color:var(--ink);font-weight:600">{t["card"]} · {n}'
            f' <span class="muted">{t["card_sub"]}</span> →</a>')


def dash(cfg):
    """For the dashboard: names of linked companies, the date of their card, counters — never keys."""
    if not enabled(cfg):
        return None
    t, st, now = tx(cfg), load(cfg), _now()
    rows = [{"name": (x.get("card") or {}).get("name") or "—", "industry": (x.get("card") or {}).get("industry") or "",
             "status": ((x.get("card") or {}).get("open") or {}).get("status", ""), "seen": _date(x.get("seen") or x["ts"]),
             "gone": x.get("state") == "gone"} for x in st["links"]]
    views = [{"label": v.get("label") or "—", "until": _date(v["exp"]), "opens": int(v.get("opens") or 0)}
             for v in st["views"] if not v.get("closed") and v.get("exp", 0) > now]
    codes = sum(1 for x in st["invites"] if not x.get("used") and x.get("exp", 0) > now)
    own = st.get("facts") or {}
    return {"rows": rows, "views": views, "codes": codes, "own": own, "name": pcfg(cfg)["profile"].get("name") or own.get("name") or "",
            "score": score(own) if pcfg(cfg)["score"] else None, "port": int(C.ccfg(cfg)["web"]["port"]), "L": t["d"], "T": t}


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    cfg = C.load_cfg()
    print(f"FLOKTRON · partners · {'on' if enabled(cfg) else 'off (partners.enabled)'} · data: {home(cfg)}")
    if a[:1] == ["invite"]:
        code, err = invite(cfg, "cli")
        print(code or err)
        return 0 if code else 1
    if a[:1] == ["facts"]:
        src = a[a.index("--csv") + 1] if "--csv" in a and a.index("--csv") + 1 < len(a) else None
        f, err = facts(cfg, src)
        print(json.dumps(f, ensure_ascii=False) if f else err)
        return 0 if f else 1
    if a[:1] == ["refresh"]:
        print(json.dumps(refresh(cfg)))
        return 0
    st = load(cfg)
    print(f"  profile: {pcfg(cfg)['profile'].get('name') or '—'} · open data: {(st.get('facts') or {}).get('date') or 'none yet'}")
    print(f"  score 1–10: {'ON' if pcfg(cfg)['score'] else 'off (partners.score)'}")
    for x in st["links"]:
        print(f"  linked: {(x.get('card') or {}).get('name') or '—'} · {x.get('state')} · card of {_date(x.get('seen') or x['ts'])}")
    for v in st["views"]:
        print(f"  investor link: {v.get('label') or '—'} · until {_date(v['exp'])} · opened {v.get('opens', 0)}× {'· closed' if v.get('closed') else ''}")
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401
    sys.exit(main())
