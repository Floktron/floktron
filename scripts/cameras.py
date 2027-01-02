# -*- coding: utf-8 -*-
"""FLOKTRON · cameras.py — site cameras on the dashboard: is each camera online, the latest frame, a link to open it.

What it is for: security and the state of a site (is the site quiet at night, is the gate closed, did the delivery
arrive). It is NOT for watching how people work — that is not allowed in the EU (GDPR, EDPB Guidelines 3/2019);
see docs/CAMERAS.md. No recording, no face recognition, no video through anyone's server: your cameras and your
recorder keep the video, FLOKTRON only keeps ONE latest frame per camera on your computer (overwritten each time).

    python3 scripts/cameras.py [--config config/config.yaml] snap      # take the latest frame of every camera
    python3 scripts/cameras.py [--config config/config.yaml] list      # what the dashboard will show
    python3 scripts/cameras.py [--config config/config.yaml] check [--id gate]   # try each camera, say in plain words what is wrong

Config (config.yaml → cameras:):
    cameras:
      enabled: true
      every_minutes: 15          # scripts/run.py / your scheduler calls «snap» this often; older frame = «no frame»
      items:
        - {id: gate, name: "Gate", place: "Site Park 12", snapshot: "http://192.168.1.20/snapshot.jpg"}
        - {id: yard, name: "Yard", place: "Site Park 12", snapshot: "rtsp://user:pass@192.168.1.21:554/stream2"}
        - {id: demo1, name: "Camera 1", place: "Riga, example", url: "https://…", demo: true,
           source: "public city webcam, …"}   # demo = link only, never fetched, marked «example» on the dashboard
Kinds of address: snapshot http(s)://…jpg (most IP cameras and recorders, ONVIF snapshot URI), rtsp://… (needs
ffmpeg installed; one frame is taken, then the connection closes), url — a page to open in the browser.
Passwords in addresses stay in your config; FLOKTRON never prints them (user:***@).
"""
import argparse
import datetime
import http.client
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import durable  # noqa: E402  (0.53: a power cut never leaves an empty file)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
MAX_BYTES = 5 * 1024 * 1024
JPEG, PNG = b"\xff\xd8\xff", b"\x89PNG"

TEXT = {
    "en": dict(title="Site cameras", online="online", stale="no fresh frame", never="no frame yet", link="link",
               open="View site", open_demo="Open camera", demo="example", demo_note="Example: a public city webcam, not a customer site. Source: {src}",
               none="No cameras yet — add them to config.yaml → cameras (docs/CAMERAS.md)", k_on="online", k_all="cameras",
               k_off="no fresh frame", shot="frame {t}", rule="Security and the state of the site only — not watching people at work.",
               off="Camera without a fresh frame: {n}"),
    "ru": dict(title="Камеры объекта", online="в сети", stale="нет свежего кадра", never="кадра ещё нет", link="ссылка",
               open="Смотреть объект", open_demo="Открыть камеру", demo="пример", demo_note="Пример: публичная городская камера, не объект клиента. Источник: {src}",
               none="Камер пока нет — добавьте их в config.yaml → cameras (docs/CAMERAS.md)", k_on="в сети", k_all="камер",
               k_off="без свежего кадра", shot="кадр {t}", rule="Только охрана и состояние объекта — не наблюдение за работой людей.",
               off="Камера без свежего кадра: {n}"),
    "lv": dict(title="Objekta kameras", online="tīklā", stale="nav svaiga kadra", never="kadra vēl nav", link="saite",
               open="Skatīt objektu", open_demo="Atvērt kameru", demo="piemērs", demo_note="Piemērs: publiska pilsētas kamera, nevis klienta objekts. Avots: {src}",
               none="Kameru vēl nav — pievienojiet tās config.yaml → cameras (docs/CAMERAS.md)", k_on="tīklā", k_all="kameras",
               k_off="bez svaiga kadra", shot="kadrs {t}", rule="Tikai apsardze un objekta stāvoklis — ne darba novērošana.",
               off="Kamera bez svaiga kadra: {n}"),
}


def texts(lang):
    return TEXT.get(lang) or TEXT["en"]


def ccfg(cfg):
    c = dict(cfg.get("cameras") or {})
    c.setdefault("every_minutes", 15)
    c["items"] = [dict(i) for i in (c.get("items") or []) if isinstance(i, dict)]
    for n, i in enumerate(c["items"], 1):
        i["id"] = re.sub(r"[^a-z0-9_-]", "", str(i.get("id") or f"cam{n}").lower())[:32] or f"cam{n}"
        i.setdefault("name", f"Camera {n}")
    return c


def mask(url):
    """rtsp://user:pass@host → rtsp://user:***@host (never show a password, not even one with a raw «/» or «@» in it)."""
    return re.sub(r"(://[^/:@\s]*):\S*@", r"\1:***@", str(url or ""))


def frame_dir(cfg, data=None):
    c = cfg.get("cameras") or {}
    return os.path.expanduser(c.get("dir") or os.path.join(data or DATA, "cameras"))


def frame_path(cfg, data, cam_id):
    return os.path.join(frame_dir(cfg, data), f"{cam_id}.jpg")


def _write(path, blob):
    if not (blob.startswith(JPEG) or blob.startswith(PNG)):
        raise ValueError("not an image")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(blob)
    durable.replace(tmp, path)      # one latest frame, overwritten — no archive


def _open_net(addr):
    """Is this IP address on the open internet? (Home and office networks and a VPN are not; an IPv6 tunnel is.)"""
    ip = ipaddress.ip_address(addr.split("%")[0])
    return ip.is_global or bool(ip.version == 6 and (ip.sixtofour or ip.teredo))


def _outside(host):
    return any(_open_net(a[4][0]) for a in socket.getaddrinfo(host, None))


class _HomeConnection(http.client.HTTPConnection):
    """Plain http with a password: looks at the address it has really connected to, before anything is sent.

    So a name that answers «home» to the check and «internet» to the request, or a redirect from https to http, gets nothing."""

    def connect(self):
        super().connect()
        if _open_net(self.sock.getpeername()[0]):
            self.close()
            raise ValueError("password over open http")


class _HomeHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HomeConnection, req)


class _Digest(urllib.request.HTTPDigestAuthHandler):
    """One try per frame (urllib makes six): many cameras lock the user after a few wrong passwords."""

    def retry_http_digest_auth(self, req, auth):
        if req.has_header(self.auth_header) and not re.search(r'stale\s*=\s*"?true', auth, re.I):
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
        return super().retry_http_digest_auth(req, auth)


def _http(src):
    """http(s) snapshot address → (address without the password, opener or None).

    The user name and password from the address answer the camera's Basic or Digest question; they go to this one host
    only, never through a proxy. Over plain http Basic is readable on the way, so a password is used on http only inside
    your own network (or VPN), never over the internet."""
    u = urllib.parse.urlsplit(src)
    if "@" not in u.netloc:
        if ":" in u.netloc and "@" in src:          # user:pa/ss@host — the rest of the password would be read as a path
            raise ValueError("raw sign in the address")
        return src, None
    if u.scheme == "http" and _outside(u.hostname):
        raise ValueError("password over open http")
    clean = urllib.parse.urlunsplit((u.scheme, u.netloc.rpartition("@")[2], u.path or "/", u.query, ""))
    m = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    m.add_password(None, urllib.parse.urljoin(clean, "/"), urllib.parse.unquote(u.username or ""), urllib.parse.unquote(u.password or ""))
    return clean, urllib.request.build_opener(urllib.request.ProxyHandler({}), _HomeHTTP(), _Digest(m),
                                              urllib.request.HTTPBasicAuthHandler(m)).open


def snap_one(cfg, data, cam, timeout=15, opener=None):
    """Take one frame. Returns (ok, note). Demo / link-only cameras are never fetched."""
    src = str(cam.get("snapshot") or "")
    if cam.get("demo") or not src:
        return False, "link only"
    path = frame_path(cfg, data, cam["id"])
    try:
        if src.startswith(("http://", "https://")):
            addr, login = _http(src)
            req = urllib.request.Request(addr, headers={"User-Agent": "FLOKTRON-cameras"})
            with (opener or login or urllib.request.urlopen)(req, timeout=timeout) as r:
                blob = r.read(MAX_BYTES + 1)
            if len(blob) > MAX_BYTES:
                return False, "frame too large"
            _write(path, blob)
            return True, "ok"
        if src.startswith(("rtsp://", "rtsps://")):
            ff = shutil.which("ffmpeg")
            if not ff:
                return False, "rtsp needs ffmpeg (brew install ffmpeg / winget install ffmpeg / apt install ffmpeg)"
            out = subprocess.run([ff, "-nostdin", "-loglevel", "error", "-rtsp_transport", "tcp", "-i", src, "-frames:v", "1",
                                  "-q:v", "4", "-f", "image2", "-vcodec", "mjpeg", "pipe:1"], capture_output=True, timeout=timeout + 10)
            if out.returncode or not out.stdout:
                return False, "no frame from rtsp"
            _write(path, out.stdout[:MAX_BYTES])
            return True, "ok"
        return False, "unknown address (http(s):// snapshot or rtsp://)"
    except Exception as e:  # network, auth, timeout — the camera is simply «offline»
        return False, mask(str(e))[:160]


def explain(note, src=""):
    """0.47: the technical note of a failed frame → what it means and what to do, in plain words."""
    n, src = str(note or "").lower(), str(src or "")
    if note == "ok":
        return "works — a frame was taken"
    if note == "link only":
        return "a link only (no snapshot address): the dashboard shows a button to open the camera, no frame"
    if "ffmpeg" in n:
        return "the program ffmpeg is missing — it takes the frame from an RTSP camera. Install it (Mac: brew install ffmpeg · Windows: winget install ffmpeg · Linux: apt install ffmpeg) and check again"
    if "password over open http" in n:
        return "this camera is on the open internet and its address starts with http:// — the password would travel unprotected, so it was not sent. Use the camera's address inside your own network, a VPN between the sites, or https://"
    if "raw sign in the address" in n:
        return "the address has a sign that must be written in code: in a password or a path @ is %40, / is %2F, # is %23, ? is %3F, % is %25 (docs/CAMERAS.md)"
    if "unknown address" in n:
        return "the address must start with http://, https:// or rtsp:// — copy it from the camera's or recorder's settings"
    if "401" in n or "unauthorized" in n or "403" in n or "forbidden" in n:
        return "the camera refused the user name or password — check them in the address (user:password@…) and that this user may view the stream"
    if "404" in n or "not found" in n:
        return "the camera answered, but there is no picture at this address — the path after the address is wrong; look up the snapshot / RTSP path for this model"
    if "timed out" in n or "timeout" in n:
        return "no answer in time — the camera is off, on another network (another site, behind a router) or the address is wrong. This computer must be in the same network as the camera, see «A camera on another site» in docs/CAMERAS.md"
    if "refused" in n or "unreachable" in n or "no route" in n or "getaddrinfo" in n or "name or service" in n or "nodename" in n:
        return "this computer cannot reach the address — check the IP address and the port, and that the camera is on and in the same network"
    if "not an image" in n:
        return "the address answers, but not with a picture (often a login page) — use the camera's snapshot address or its RTSP stream"
    if "too large" in n:
        return "the frame is too large — use the camera's second (small) stream"
    if "no frame from rtsp" in n:
        return "the RTSP stream gave no frame — check the user name, the password and the stream path (try the second stream), and that the camera allows RTSP"
    return "no frame: " + str(note)


def check(cfg, data=None, only="", opener=None):
    """Try every camera (or one id) once → [{id, name, address (password hidden), ok, note, plain}]."""
    out = []
    for cam in ccfg(cfg)["items"]:
        if only and cam["id"] != only:
            continue
        ok, note = snap_one(cfg, data, cam, opener=opener)
        out.append(dict(id=cam["id"], name=cam.get("name") or cam["id"], address=mask(cam.get("snapshot") or cam.get("url") or ""),
                        ok=ok, note=note, plain=explain(note, cam.get("snapshot"))))
    return out


def snap(cfg, data=None, opener=None):
    res = []
    for cam in ccfg(cfg)["items"]:
        ok, note = snap_one(cfg, data, cam, opener=opener)
        res.append(dict(id=cam["id"], ok=ok, note=note))
    return res


def collect(cfg, data=None, now=None, lang="en"):
    """What the dashboard shows: one card per camera."""
    now = now or datetime.datetime.now()
    c = ccfg(cfg)
    L = texts(lang)
    fresh = datetime.timedelta(minutes=max(1, int(c["every_minutes"])) * 2 + 5)
    cams, att = [], []
    for cam in c["items"]:
        p = frame_path(cfg, data, cam["id"])
        has = os.path.exists(p) and not cam.get("demo")
        when = datetime.datetime.fromtimestamp(os.path.getmtime(p)) if has else None
        if cam.get("demo") or not cam.get("snapshot"):
            st, stx = "idle", L["link"]
        elif when and now - when <= fresh:
            st, stx = "ok", L["online"]
        else:
            st, stx = "warn", L["stale"] if when else L["never"]
        url = str(cam.get("url") or "")
        cams.append(dict(id=cam["id"], name=str(cam.get("name")), place=str(cam.get("place") or ""), st=st, stx=stx,
                         url=url if url.startswith("https://") else "", demo=bool(cam.get("demo")),
                         source=str(cam.get("source") or ""), frame=p if has else "",
                         when=when.strftime("%d.%m %H:%M") if when else ""))
    off = [x["name"] for x in cams if x["st"] == "warn"]
    if off:
        att.append(dict(lvl="warn", text=L["off"].format(n=", ".join(off)), act="scripts/cameras.py snap"))
    return dict(cams=cams, on=sum(1 for x in cams if x["st"] == "ok"), n=len(cams), off=len(off), attention=att)


def load_cfg(path):
    import dashboard
    return dashboard.load_cfg(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="FLOKTRON site cameras (docs/CAMERAS.md)")
    ap.add_argument("--config", default=os.path.join(ROOT, "config", "config.yaml"))
    ap.add_argument("--data", default=DATA)
    ap.add_argument("cmd", nargs="?", default="list", choices=["snap", "list", "check"])
    ap.add_argument("--id", default="", help="check: only this camera")
    a = ap.parse_args(argv)
    cfg = load_cfg(a.config)
    if a.cmd == "check":
        res = check(cfg, a.data, a.id)
        if not res:
            print("no cameras in config.yaml → cameras.items" + (f" with id «{a.id}»" if a.id else ""))
            return 1
        for r in res:
            print(f'{"✅" if r["ok"] else "ℹ️" if r["note"] == "link only" else "❌"} {r["id"]} · {r["name"]} · {r["address"]}\n   {r["plain"]}')
        return 0 if all(r["ok"] or r["note"] == "link only" for r in res) else 2
    if a.cmd == "snap":
        for r in snap(cfg, a.data):
            print(f'{r["id"]}: {"ok" if r["ok"] else r["note"]}')
        return 0
    for x in collect(cfg, a.data)["cams"]:
        print(f'{x["id"]}: {x["name"]} · {x["stx"]}{" · " + x["when"] if x["when"] else ""}{" · example" if x["demo"] else ""}')
    return 0


if __name__ == "__main__":
    import utf8_console  # noqa: F401
    sys.exit(main())
