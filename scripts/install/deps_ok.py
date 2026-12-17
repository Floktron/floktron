"""0.64.1: are the packages on this computer exactly the versions in the lock file(s)? exit 0 = yes, 1 = no.

The installers used to ask only «do the packages import?». An import that works says nothing about WHICH
version is installed — an older or a different copy already on the computer was used as it was. Now the installer
compares the installed version of every pinned package with the lock file; on any difference it installs from the
lock file with `--require-hashes` (the fingerprint check). Standard library only; reads, never installs.

    python3 scripts/install/deps_ok.py requirements-lock.txt [requirements-move-lock.txt]
"""
import re
import sys
from importlib import metadata

PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)\s*(?:;\s*([^\\]+?))?\s*\\?\s*$")


def marker_ok(marker, platform=None, machine=None):
    """The markers the lock files use: sys_platform == "…" / != "…", and (1.1.8) the same joined by «or» with
    platform_machine == "…". Unknown → applies (safer: checked)."""
    if not marker:
        return True
    import platform as _pf
    val = {"sys_platform": platform or sys.platform, "platform_machine": machine or _pf.machine()}
    res = []
    for part in marker.split(" or "):
        m = re.match(r"""(sys_platform|platform_machine)\s*(==|!=)\s*["']([^"']+)["']$""", part.strip())
        if not m:
            return True
        same = val[m.group(1)] == m.group(3)
        res.append(same if m.group(2) == "==" else not same)
    return any(res)


def pins(text, platform=None, machine=None):
    """[(name, version)] of every «name==version» line of a lock file that applies to this platform."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "--")):
            continue
        m = PIN.match(line)
        if m and marker_ok(m.group(3), platform, machine):
            out.append((m.group(1), m.group(2)))
    return out


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def differences(wanted, installed=None):
    """[(name, wanted, found or None)] — empty when every pinned package is installed in exactly its version."""
    bad = []
    for name, ver in wanted:
        try:
            found = installed(name) if installed else metadata.version(name)
        except metadata.PackageNotFoundError:
            found = None
        if found != ver:
            bad.append((norm(name), ver, found))
    return bad


def main(argv=None):
    files = (argv if argv is not None else sys.argv[1:]) or ["requirements-lock.txt"]
    wanted = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            wanted += pins(fh.read())
    bad = differences(wanted)
    for name, ver, found in bad:
        print(f"{name}: need {ver}, found {found or 'none'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
