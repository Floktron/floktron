# -*- coding: utf-8 -*-
"""Backups that survive ransomware (0.54, docs/RANSOMWARE.md).

Ransomware runs with the rights of the person who is logged in. It damages everything that person can write at that
moment: the disk, the synced cloud folder, a disk that is plugged in. A copy survives only when the computer cannot
change it during the attack. FLOKTRON cannot promise that nothing is lost; what it does here:

1. Before old archives are removed, the data is checked: tables and documents must still open, JSON must still be JSON,
   text must still be text, no file may have gained a strange second extension. If clearly more files fail than last
   week, nothing old is removed, the new archive is marked `backup_suspect`, and the manager gets one message.
2. Longer history: the newest `keep` weekly archives + the newest of each of the last `keep_monthly` months + the newest
   of each of the last `keep_quarterly` quarters (a quiet infection can wait weeks).
3. A disk that is not always connected: a disk named `move.disk_label` (default FLOKTRON-BACKUP) is plugged in → the
   archive is copied, compared byte for byte, opened and checked against its MANIFEST, the disk is ejected, the manager
   is told to unplug it. No fresh copy on the disk for `move.disk_remind_days` days → one reminder.
4. Every backup opens two archives: the new one and the oldest one kept — a copy nobody ever opened is not a copy.

Nothing leaves the computer. Checks read at most 64 KB of each file and never print file contents.

    python3 scripts/backup_guard.py health        # the data check alone, read-only
    python3 scripts/backup_guard.py disk          # where the backup disk is (or that it is not plugged in)
"""
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import durable  # noqa: E402

STATE = "backup_guard.json"            # in data/ — last healthy check and last disk copy (no file contents)
READ = 64 * 1024
MAX_FILES = 20000
DISK_LABEL = "FLOKTRON-BACKUP"
NAME_RE = re.compile(r"^FLOKTRON_backup_(?P<rest>.*)_(?P<d>\d{4}-\d{2}-\d{2})_(?P<t>\d{4})\.zip$")
SUSPECT = "FLOKTRON_backup_suspect_"

# file starts that a healthy file of this type always has
MAGIC = {
    ".xlsx": (b"PK\x03\x04",), ".xlsm": (b"PK\x03\x04",), ".docx": (b"PK\x03\x04",), ".pptx": (b"PK\x03\x04",),
    ".odt": (b"PK\x03\x04",), ".ods": (b"PK\x03\x04",), ".zip": (b"PK\x03\x04", b"PK\x05\x06"),
    ".pdf": (b"%PDF",), ".png": (b"\x89PNG",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF8",), ".sqlite": (b"SQLite format 3\x00",), ".db": (b"SQLite format 3\x00",),
}
TEXT = (".json", ".jsonl", ".md", ".txt", ".csv", ".yaml", ".yml", ".ics", ".html", ".htm", ".xml", ".log", ".svg")
KNOWN = set(MAGIC) | set(TEXT) | {".m4a", ".mp3", ".mp4", ".mov", ".wav", ".ogg", ".webp", ".heic", ".bak",
                                     ".orig", ".rej", ".patch", ".diff", ".gz", ".tgz", ".tmp", ".part"}   # tools' own second extensions
SKIP_TOP = {"move", "backups"}         # archives live there — they are checked by opening them, not by their bytes

T = {
    "en": dict(
        suspect="⚠️ FLOKTRON backup: {bad} of {checked} data files do not open as their type (last healthy check: {prev}). "
                "Old backups are KEPT, nothing was removed. This can be a broken sync — or ransomware. Look at the files "
                "first (e.g. {ex}); if they are scrambled: unplug the network cable / Wi-Fi, do NOT plug in the backup "
                "disk, do not pay — docs/RANSOMWARE.md.",
        verify_bad="❌ FLOKTRON backup: the archive {name} does not open cleanly ({why}). Make a new backup and check the disk.",
        disk_ok="✅ FLOKTRON backup copied to the disk {label} and checked ({files} files). {eject}",
        ejected="The disk is ejected — unplug it now and keep it away from the computer.",
        not_ejected="Eject the disk yourself and unplug it now — while it is plugged in, ransomware can reach it too.",
        disk_bad="❌ FLOKTRON backup: copy to the disk {label} failed ({why}). The disk was not changed further.",
        remind="💾 FLOKTRON: no fresh backup on the disk {label} for {days} days. Plug it in on the next backup "
               "(Sunday) or press 4 in the move button now — then unplug it again.",
        gap="⚠️ FLOKTRON backup made, but not everything is in it: {what}. Details: python3 scripts/move.py backup, docs/MOVE.md.",
        kept="Records or photos of before are missing. Older copies are kept until you settle it."),
    "ru": dict(
        suspect="⚠️ Резервная копия FLOKTRON: {bad} из {checked} файлов данных не открываются как свои форматы (последняя "
                "чистая проверка: {prev}). Старые копии СОХРАНЕНЫ, ничего не удалено. Это может быть сбой синхронизации "
                "или шифровальщик. Сначала посмотрите файлы (например, {ex}); если они испорчены — отключите сеть "
                "(кабель / Wi-Fi), НЕ подключайте диск с копиями, не платите — docs/RANSOMWARE.md.",
        verify_bad="❌ Резервная копия FLOKTRON: архив {name} не открывается чисто ({why}). Сделайте новую копию и проверьте диск.",
        disk_ok="✅ Копия FLOKTRON записана на диск {label} и проверена ({files} файлов). {eject}",
        ejected="Диск извлечён — выньте его сейчас и держите отдельно от компьютера.",
        not_ejected="Извлеките диск сами и выньте его сейчас — пока он подключён, шифровальщик достанет и его.",
        disk_bad="❌ Резервная копия FLOKTRON: запись на диск {label} не удалась ({why}). Больше диск не трогали.",
        remind="💾 FLOKTRON: на диске {label} нет свежей копии {days} дн. Подключите его к следующей копии "
               "(воскресенье) или сейчас — кнопка переезда → 4, потом снова выньте.",
        gap="⚠️ Копия FLOKTRON сделана, но в ней не всё: {what}. Подробности: python3 scripts/move.py backup, docs/MOVE.md.",
        kept="Не хватает прежних записей или фото. Старые копии не удаляются, пока вы это не решите."),
    "lv": dict(
        suspect="⚠️ FLOKTRON rezerves kopija: {bad} no {checked} datu failiem neatveras kā savs formāts (pēdējā tīrā "
                "pārbaude: {prev}). Vecās kopijas SAGLABĀTAS, nekas nav dzēsts. Tā var būt sinhronizācijas kļūme vai "
                "izspiedējvīruss. Vispirms apskatiet failus (piem., {ex}); ja tie ir sabojāti — atvienojiet tīklu "
                "(kabelis / Wi-Fi), NEPIEVIENOJIET kopiju disku, nemaksājiet — docs/RANSOMWARE.md.",
        verify_bad="❌ FLOKTRON rezerves kopija: arhīvs {name} neatveras tīri ({why}). Izveidojiet jaunu kopiju un pārbaudiet disku.",
        disk_ok="✅ FLOKTRON kopija ierakstīta diskā {label} un pārbaudīta ({files} faili). {eject}",
        ejected="Disks izstumts — atvienojiet to tagad un glabājiet atsevišķi no datora.",
        not_ejected="Izstumiet disku paši un atvienojiet to tagad — kamēr tas pievienots, vīruss var tikt arī pie tā.",
        disk_bad="❌ FLOKTRON rezerves kopija: ierakstīt diskā {label} neizdevās ({why}). Disks vairs netika mainīts.",
        remind="💾 FLOKTRON: diskā {label} nav svaigas kopijas {days} dienas. Pievienojiet to nākamajai kopijai "
               "(svētdien) vai tagad — pārcelšanas poga → 4, pēc tam atkal atvienojiet.",
        gap="⚠️ FLOKTRON kopija izveidota, bet tajā nav visa: {what}. Sīkāk: python3 scripts/move.py backup, docs/MOVE.md.",
        kept="Trūkst iepriekšējo ierakstu vai foto. Vecākās kopijas netiek dzēstas, kamēr tas nav atrisināts."),
}


def texts(cfg):
    lang = str(((cfg or {}).get("company") or {}).get("language") or "en").lower()[:2]
    return T.get(lang, T["en"])


def notify(cfg, text):
    """One message to the managers (Telegram, past the page). No Telegram → the log line is enough."""
    try:
        import page_guard as PG
        return PG.notify(cfg, text)
    except Exception as e:  # noqa: BLE001
        return str(e)[:120]


def log(root, line):
    try:
        with open(os.path.join(root, "data", "run.log"), "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} backup guard: {line}\n")
    except OSError:
        pass


# ---------------------------------------------------------------- 1. the data check
def file_problem(path, name):
    """'' when the file looks like its own type, else a short reason. Reads at most 64 KB."""
    low = name.lower()
    ext = os.path.splitext(low)[1]
    inner = os.path.splitext(os.path.splitext(low)[0])[1]
    if ext not in KNOWN and inner in KNOWN and inner not in (".bak", ".tmp", ".part"):
        return "second extension"                     # report.xlsx.k3x9 — the usual mark of a renamed, scrambled file
    if ext not in MAGIC and ext not in TEXT:
        return ""
    try:
        with open(path, "rb") as f:
            head = f.read(READ)
    except OSError as e:
        return f"cannot read ({e.__class__.__name__})"
    if not head:
        return ""
    if ext in MAGIC:
        return "" if head.startswith(MAGIC[ext]) else "not its format"
    try:
        s = head.decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start < len(head) - 4:                    # a multi-byte letter cut at 64 KB is fine
            return "not text"
        s = head[:e.start].decode("utf-8", "ignore")
    s = s.lstrip("﻿")
    if s:
        bad = sum(1 for c in s if (ord(c) < 32 and c not in "\t\r\n") or 0xFFF0 <= ord(c) <= 0xFFFF)   # 0.99.64: emoji (above U+FFFF) are text
        if bad > max(2, len(s) // 100):
            return "not text"
    if ext == ".json" and len(head) < READ:
        try:
            json.loads(s or "null")
        except ValueError:
            return "not JSON"
    return ""


def health(root=ROOT):
    """Walks data/ and config/ → {checked, bad: [(relative path, reason)], at}. Read-only."""
    out, n = [], 0
    for top in ("data", "config"):
        base = os.path.join(root, top)
        for d, dirs, files in os.walk(base):
            rel = os.path.relpath(d, root).replace(os.sep, "/")
            if rel == "data":
                dirs[:] = [x for x in dirs if x not in SKIP_TOP and not x.startswith("data_before_move")]
            dirs[:] = [x for x in dirs if x not in ("__pycache__", ".git")]
            for f in files:
                if f in (STATE, ".gitkeep", ".DS_Store") or f.startswith((".~lock.", "~$")) or f.endswith(".lock"):
                    continue
                n += 1
                if n > MAX_FILES:
                    break
                why = file_problem(os.path.join(d, f), f)
                if why:
                    out.append((f"{rel}/{f}", why))
    return dict(checked=min(n, MAX_FILES), bad=sorted(out), at=dt.datetime.now().strftime("%Y-%m-%d %H:%M"))


def load_state(root):
    try:
        with open(os.path.join(root, "data", STATE), encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(root, s):
    os.makedirs(os.path.join(root, "data"), exist_ok=True)
    path = os.path.join(root, "data", STATE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    durable.replace(tmp, path)


def suspicious(h, prev):
    """Clearly more broken files than at the last healthy check. A few always-broken files never trigger it."""
    base = int((prev or {}).get("bad") or 0)
    limit = max(3, math.ceil(0.02 * max(h["checked"], 1)))
    return len(h["bad"]) - base >= limit


# ---------------------------------------------------------------- 2. how long archives are kept
def stamp(name):
    m = NAME_RE.match(name)
    if not m:
        return None
    try:
        return dt.datetime.strptime(m["d"] + m["t"], "%Y-%m-%d%H%M")
    except ValueError:
        return None


def keep_set(names, weekly=4, monthly=3, quarterly=1):
    """Names to keep: newest `weekly` + newest of each of the last `monthly` months + of the last `quarterly` quarters.
    Suspect archives and names without a date are never counted and never chosen for removal here."""
    dated = sorted(((stamp(n), n) for n in names if not n.startswith(SUSPECT) and stamp(n)), reverse=True)
    keep = {n for _, n in dated[:max(weekly, 0)]}
    for size, key in ((monthly, lambda t: (t.year, t.month)), (quarterly, lambda t: (t.year, (t.month - 1) // 3))):
        seen = []
        for t, n in dated:
            k = key(t)
            if k not in seen:
                seen.append(k)
                if len(seen) > max(size, 0):
                    break
                keep.add(n)
    keep |= {n for n in names if n.startswith(SUSPECT) or not stamp(n)}
    return keep


def rotate(folder, cfg):
    mv = (cfg or {}).get("move") or {}
    names = [f for f in os.listdir(folder) if f.startswith("FLOKTRON_backup_") and f.endswith(".zip")]
    keep = keep_set(names, int(mv.get("keep") or 4), int(mv.get("keep_monthly", 3) or 0),
                    int(mv.get("keep_quarterly", 1) or 0))
    gone = []
    for f in sorted(set(names) - keep):
        os.remove(os.path.join(folder, f))
        rm = os.path.join(folder, f[:-4] + "_READ_ME.txt")
        if os.path.exists(rm):
            os.remove(rm)
        gone.append(f)
    return gone


# ---------------------------------------------------------------- 3. the disk that is not always connected
def find_disk(label=DISK_LABEL):
    """Mount point of a disk with this name, or ''."""
    if not label:
        return ""
    if os.name == "nt":
        try:
            import ctypes
            import string
            buf = ctypes.create_unicode_buffer(261)
            for L in string.ascii_uppercase:
                root = f"{L}:\\"
                if os.path.exists(root) and ctypes.windll.kernel32.GetVolumeInformationW(
                        ctypes.c_wchar_p(root), buf, 261, None, None, None, None, 0) and buf.value == label:
                    return root
        except Exception:  # noqa: BLE001
            return ""
        return ""
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    for p in (f"/Volumes/{label}", f"/media/{user}/{label}", f"/run/media/{user}/{label}", f"/media/{label}",
              f"/mnt/{label}"):
        if os.path.isdir(p) and os.path.ismount(p):
            return p
    return ""


def eject(path):
    """True when the system says the disk is ejected."""
    try:
        if sys.platform == "darwin":
            cmd = ["diskutil", "eject", path]
        elif os.name == "nt":
            cmd = ["powershell", "-NoProfile", "-Command",
                   f"(New-Object -comObject Shell.Application).Namespace(17).ParseName('{path[:2]}').InvokeVerb('Eject')"]
        else:
            cmd = ["umount", path]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return r.returncode == 0 and (os.name == "nt" or not os.path.ismount(path))
    except Exception:  # noqa: BLE001
        return False


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def copy_to_disk(archive, disk, password, cfg, root=ROOT, keep_old=False):
    """Copy, compare, open and check; rotate the disk folder the same way. → (ok, files or reason)."""
    import move
    dest = os.path.join(disk, "FLOKTRON_backup")
    os.makedirs(dest, exist_ok=True)
    target = os.path.join(dest, os.path.basename(archive))
    tmp = target + ".part"
    shutil.copyfile(archive, tmp)
    if sha_file(tmp) != sha_file(archive):
        os.remove(tmp)
        return False, "the copy differs from the archive"
    durable.replace(tmp, target)                     # on the disk before the swap — the disk is unplugged right after
    rm = archive[:-4] + "_READ_ME.txt"
    if os.path.exists(rm):
        shutil.copyfile(rm, target[:-4] + "_READ_ME.txt")
    c = move.check(target, password, root)
    if not c["ok"]:
        return False, f"{len(c['bad']) + len(c['missing'])} files do not match the MANIFEST"
    if not keep_old:
        rotate(dest, cfg)
    return True, len(c["manifest"]["files"])


def gap(root, cfg, items, kept=False):
    """1.1.35: something was not copied → one message to the managers, a line in the log. → the message
    kept: a base is missing or is another one now — older copies stay until it is settled."""
    import backup_map
    msg = texts(cfg)["gap"].format(what=backup_map.names_of(cfg, items))        # no names of files: the message leaves this computer
    msg += " " + texts(cfg)["kept"] if kept else ""
    log(root, f"incomplete — {len(items)} not in the copy" + (", older copies kept" if kept else ""))
    notify(cfg, msg)
    return msg


# ---------------------------------------------------------------- the whole step, called by move.backup()
def before_pack(root, cfg):
    h = health(root)
    st = load_state(root)
    sus = suspicious(h, st.get("healthy"))
    if not sus:
        st["healthy"] = dict(at=h["at"], checked=h["checked"], bad=len(h["bad"]))
        save_state(root, st)
    return dict(health=h, suspicious=sus, state=st)


def verify(path, password, root):
    import move
    try:
        c = move.check(path, password, root)
        return ("" if c["ok"] else f"{len(c['bad']) + len(c['missing']) + len(c['extra'])} files do not match"), c
    except Exception as e:  # noqa: BLE001
        return str(e)[:120], None


def after_pack(root, cfg, out, path, password, g, now=None, keep_old=False):
    """→ dict(removed, verified, disk, messages). Never removes anything when the data looked damaged, or when a base is
    missing from the new copy (keep_old): the older archives may be the only ones that hold it."""
    now = now or dt.datetime.now()
    L = texts(cfg)
    mv = (cfg or {}).get("move") or {}
    res = dict(removed=[], verified=[], disk="", messages=[])
    if g["suspicious"]:
        h = g["health"]
        prev = (g["state"].get("healthy") or {}).get("at") or "—"
        msg = L["suspect"].format(bad=len(h["bad"]), checked=h["checked"], prev=prev,
                                  ex=", ".join(p for p, _ in h["bad"][:3]))
        log(root, f"suspect — {len(h['bad'])} of {h['checked']} files fail, nothing removed")
        notify(cfg, msg)
        res["messages"].append(msg)
        return res                                     # no rotation, no disk copy: the disk must stay clean
    why, _ = verify(path, password, root)
    if why:
        msg = L["verify_bad"].format(name=os.path.basename(path), why=why)
        notify(cfg, msg)
        res["messages"].append(msg)
        return res                                     # a new archive that does not open never pushes out an old one
    res["verified"].append(os.path.basename(path))
    res["removed"] = [] if keep_old else rotate(out, cfg)
    olds = sorted(f for f in os.listdir(out) if NAME_RE.match(f) and not f.startswith(SUSPECT))
    if len(olds) > 1:
        why, _ = verify(os.path.join(out, olds[0]), password, root)
        if why:
            msg = L["verify_bad"].format(name=olds[0], why=why)
            notify(cfg, msg)
            res["messages"].append(msg)
        else:
            res["verified"].append(olds[0])
    label = mv.get("disk_label", DISK_LABEL)
    if label:
        st = load_state(root)
        disk = find_disk(label)
        if disk:
            try:
                ok, info = copy_to_disk(path, disk, password, cfg, root, keep_old)
            except OSError as e:
                ok, info = False, e.__class__.__name__
            if ok:
                st["disk"] = now.strftime("%Y-%m-%d %H:%M")
                save_state(root, st)
                ej = eject(disk) if mv.get("disk_eject", True) is not False else False
                msg = L["disk_ok"].format(label=label, files=info, eject=L["ejected"] if ej else L["not_ejected"])
                res["disk"] = disk
            else:
                msg = L["disk_bad"].format(label=label, why=info)
            notify(cfg, msg)
            res["messages"].append(msg)
        else:
            days = int(mv.get("disk_remind_days", 7) or 0)
            last = st.get("disk")
            try:
                age = (now - dt.datetime.strptime(last, "%Y-%m-%d %H:%M")).days if last else None
            except ValueError:
                age = None
            if days and mv.get("disk_label") and (age is None or age >= days):
                msg = L["remind"].format(label=label, days=age if age is not None else "∞")
                notify(cfg, msg)
                res["messages"].append(msg)
    return res


def main(argv=None):
    a = (argv if argv is not None else sys.argv[1:]) or ["health"]
    if a[0] == "health":
        h = health(ROOT)
        print(f"{h['checked']} files checked, {len(h['bad'])} do not open as their type")
        for p, why in h["bad"][:30]:
            print(f"  {p} — {why}")
        st = load_state(ROOT).get("healthy")
        if st:
            print(f"last healthy check: {st['at']} ({st['bad']} then)")
        return 0
    if a[0] == "disk":
        import move
        label = (move.load_cfg(ROOT).get("move") or {}).get("disk_label", DISK_LABEL)
        p = find_disk(label)
        print(f"disk {label}: {p or 'not plugged in'}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
