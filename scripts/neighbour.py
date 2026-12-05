# -*- coding: utf-8 -*-
"""FLOKTRON · neighbour.py — living next to your antivirus (0.64, docs/ANTIVIRUS.md).

FLOKTRON never switches protection off, never adds an exclusion and never removes the "downloaded" mark from a file.
When protection stops FLOKTRON, it says so in one plain sentence and shows where YOU can decide — in the system's
own window, for one program (Python), never for the whole folder.

    tls_hint(text)            → a sentence when a connection failed on the certificate check ("" otherwise)
    blocked_hint(text, system)→ a sentence when writing was refused (folder protection / macOS privacy) ("" otherwise)
    explain(text, system)     → whichever fits ("" when none)
    protected_place(path, home, system) → name of a protected place the FLOKTRON folder sits in ("" = none)
    log_hint(log_path, system)→ adds one "hint:" line after a failed run in data/run.log (run.py calls it)

Command line:
    python3 scripts/neighbour.py              # where is FLOKTRON, is that a protected place, any hints in the logs
"""
import os
import platform
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TLS_MARKS = ("CERTIFICATE_VERIFY_FAILED", "certificate verify failed", "self-signed certificate in certificate chain",
             "unable to get local issuer certificate")
BLOCKED_MARKS = ("PermissionError", "Permission denied", "Access is denied", "Operation not permitted",
                 "[WinError 5]", "[Errno 1]", "[Errno 13]")

TLS_HINT = ("The secure connection was refused because the certificate could not be checked. Most often an antivirus "
            "that inspects HTTPS / mail traffic stands in the middle. FLOKTRON does not switch the check off. Either "
            "you (or your IT) let Python through the antivirus' HTTPS / mail scanning in the antivirus' own settings, "
            "or ask your IT. On a company network a proxy may do the same — ask IT. See docs/ANTIVIRUS.md.")
WIN_BLOCKED_HINT = ("Windows refused to let Python write here. If Windows Security showed «Unauthorized changes blocked», "
                    "folder protection (Controlled folder access) stopped it. Best: keep the FLOKTRON folder outside "
                    "Documents, Desktop, Pictures and OneDrive (for example C:\\FLOKTRON). Or allow only python.exe / "
                    "pythonw.exe yourself: Windows Security → Virus & threat protection → Ransomware protection → Allow "
                    "an app. Do not switch the protection off. See docs/ANTIVIRUS.md.")
MAC_BLOCKED_HINT = ("macOS refused access. If the FLOKTRON folder is in iCloud Drive, Documents, Desktop or Downloads, "
                    "macOS privacy protection stops background runs. Best: keep the FLOKTRON folder outside them (for "
                    "example ~/FLOKTRON). Or give Full Disk Access to Python yourself: System Settings → Privacy & "
                    "Security → Full Disk Access. See docs/ANTIVIRUS.md.")
OTHER_BLOCKED_HINT = ("The system refused access. Check the owner and rights of the FLOKTRON folder; a security module "
                      "(AppArmor / SELinux) or an antivirus may also stop it — see docs/ANTIVIRUS.md.")


def tls_hint(text):
    t = str(text or "")
    return TLS_HINT if any(m.lower() in t.lower() for m in TLS_MARKS) else ""


def blocked_hint(text, system=None):
    t = str(text or "")
    if not any(m in t for m in BLOCKED_MARKS):
        return ""
    system = system or platform.system()
    return {"Windows": WIN_BLOCKED_HINT, "Darwin": MAC_BLOCKED_HINT}.get(system, OTHER_BLOCKED_HINT)


def explain(text, system=None):
    return tls_hint(text) or blocked_hint(text, system)


def protected_place(path, home=None, system=None):
    """Is this folder inside a place that the system's privacy or folder protection watches? Returns its name or ""."""
    system = system or platform.system()
    home = os.path.normcase(os.path.abspath(home or os.path.expanduser("~")))
    p = os.path.normcase(os.path.abspath(path))
    if system == "Darwin":
        places = {"iCloud Drive": "Library/Mobile Documents", "Documents": "Documents", "Desktop": "Desktop",
                  "Downloads": "Downloads"}
    elif system == "Windows":
        places = {"OneDrive": "OneDrive", "Documents": "Documents", "Desktop": "Desktop", "Pictures": "Pictures",
                  "Videos": "Videos", "Music": "Music", "Favorites": "Favorites"}
    else:
        return ""
    for name, rel in places.items():
        base = os.path.normcase(os.path.join(home, rel))
        if p == base or p.startswith(base + os.sep) or (name == "OneDrive" and os.sep + "onedrive" in p.lower()):
            return name
    return ""


CLOUD_MARKS = (("mobile documents", "iCloud Drive"), ("clouddocs", "iCloud Drive"), ("google drive", "Google Drive"),
               ("googledrive", "Google Drive"), ("my drive", "Google Drive"), ("onedrive", "OneDrive"),
               ("dropbox", "Dropbox"), ("protondrive", "Proton Drive"), ("proton drive", "Proton Drive"),
               ("library/cloudstorage", "a cloud drive"))


def cloud_place(path):
    """0.99.33: is this folder inside a folder that a cloud app syncs while FLOKTRON writes? Returns its name or ""."""
    low = os.path.abspath(str(path or "")).replace("\\", "/").lower()
    return next((name for mark, name in CLOUD_MARKS if mark in low), "")


def log_hint(log_path, system=None, tail=400):
    """After a failed run: read the end of the log; if a known block shows, add ONE line 'hint: …'. Never raises."""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-tail:]
        start = max((i for i, ln in enumerate(lines) if ln.startswith("=== ")), default=0)
        h = explain("".join(lines[start:]), system)
        if h:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"hint: {h}\n")
        return h
    except OSError:
        return ""


def main(argv=None):
    system = platform.system()
    where = protected_place(ROOT, system=system)
    print(f"FLOKTRON folder: {ROOT}")
    if where:
        print(f"⚠️  It is inside {where}. Protection may stop background runs. Best: move the folder outside "
              f"(see docs/ANTIVIRUS.md → «Where the folder lives»).")
    else:
        print("✅ Not inside a protected place — no extra permission is needed for the folder.")
    found = False
    for name in ("run.log", "bot.log"):
        p = os.path.join(ROOT, "data", name)
        if not os.path.exists(p):
            continue
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                text = "".join(f.readlines()[-400:])
        except OSError:
            continue
        h = explain(text, system)
        if h:
            found = True
            print(f"ℹ️  data/{name}: {h}")
    if not found:
        print("✅ No sign in the logs that protection blocked FLOKTRON.")
    print("FLOKTRON never switches protection off and never adds exclusions — every change is yours, in the system's window.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
