# -*- coding: utf-8 -*-
"""FLOKTRON · private_files.py — the company's files are readable only by the user who runs FLOKTRON (0.6x).

Before, team.json, the team chat, the sign-in keys and the connections were 0600, but the rest of data/ (run.log,
notes, the notes archive, PDF invoices from mail, the base) got the system's default rights: on a Mac or Linux with
more than one user account another account could read them; on Windows no file got a narrowed ACL.

    protect(root)   # called by run.py and by the channels page at start; safe to call every time

macOS / Linux: new files 0600 / folders 0700 from now on (umask 077), data/ → 0700 (nobody else can even list it),
config/config.yaml → 0600.
Windows: once, data\\ and config\\ keep only this user, SYSTEM and Administrators (icacls, no administrator rights
needed for your own folder); a marker data\\.private_acl remembers it was done. Nothing is sent anywhere.
"""
import os
import subprocess  # nosec B404 — only icacls with fixed arguments, on Windows

MARK = ".private_acl"


def _posix(root):
    os.umask(0o077)
    for d in ("data",):
        p = os.path.join(root, d)
        if os.path.isdir(p):
            try:
                os.chmod(p, 0o700)
            except OSError:
                pass
    cfg = os.path.join(root, "config", "config.yaml")
    if os.path.exists(cfg):
        try:
            os.chmod(cfg, 0o600)
        except OSError:
            pass


def icacls_args(path, user):
    """The exact icacls call (pure, tested): no inherited rights; full control for this user, SYSTEM, Administrators."""
    return ["icacls", path, "/inheritance:r", "/grant:r", f"{user}:(OI)(CI)F",
            "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F"]


def _windows(root):
    data = os.path.join(root, "data")
    mark = os.path.join(data, MARK)
    if os.path.exists(mark) or not os.path.isdir(data):
        return ""
    user = os.environ.get("USERNAME") or ""
    if not user:
        return "private files: no USERNAME — rights left as they are"
    dom = os.environ.get("USERDOMAIN")
    who = f"{dom}\\{user}" if dom else user
    for d in ("data", "config"):
        p = os.path.join(root, d)
        if not os.path.isdir(p):
            continue
        try:
            r = subprocess.run(icacls_args(p, who), capture_output=True, timeout=60)  # nosec B603 B607 — fixed program and arguments
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"private files: icacls did not run ({e.__class__.__name__}) — rights left as they are"
        if r.returncode:
            return f"private files: icacls refused {d} (exit {r.returncode}) — rights left as they are"
    with open(mark, "w", encoding="utf-8") as f:
        f.write("data and config: only this user, SYSTEM and Administrators (icacls)\n")
    return f"private files: data and config now only for {who}, SYSTEM and Administrators"


def protect(root):
    """→ a line for the log ('' — nothing to say). Never raises."""
    try:
        if os.name == "nt":
            return _windows(root)
        _posix(root)
    except Exception as e:  # noqa: BLE001 — rights are a help, never a reason for a job to fail
        return f"private files: {e.__class__.__name__}"
    return ""
