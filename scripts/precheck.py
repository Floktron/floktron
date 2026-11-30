# -*- coding: utf-8 -*-
"""FLOKTRON · precheck.py — "step 0, before any password": can something on this computer catch the keys?

    python3 scripts/security_check.py --before-keys     # how it is normally started (step 0 of the setup)

Passwords, app passwords and the bot token are typed during setup. If a program already sits on the computer and
watches the keyboard or the screen, it gets them before any later check can see it. So before the first key we look at
what such a program needs: access to the keyboard / screen / accessibility, a remote-access program, something that
starts by itself without a signature, a fresh program in Downloads, a management profile, browser extensions, and what
the system's own antivirus has found.

READ ONLY, like security_check.py: it only lists and reads, never starts a scan, never deletes or moves anything,
needs no administrator password and NEVER uses the network. Suspicious files are not sent anywhere: the report shows
their fingerprint (SHA-256), and the PERSON looks it up by hand in a public database of known malicious files.
A fingerprint search does not upload the file. "Not found" there means "unknown", not "safe".
No check can prove that a computer is clean — this one finds the known and the clearly suspicious.
"""
import datetime
import hashlib
import json
import os
import plistlib
import re
import sqlite3
import subprocess
import sys

OK, WARN, BAD, UNK, INFO = "✅", "⚠️", "❌", "❔", "ℹ️"
AREA = "0. Before any password"
FLOKTRON_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# A start-up entry that runs one of these starts a SCRIPT: the interpreter's Apple signature says nothing about it.
INTERPRETERS = re.compile(r"^(sh|bash|zsh|dash|ksh|python[0-9.]*|osascript|node|perl|ruby|php|pwsh)$")

# Only these programs may be started, and only to READ. tests/test_precheck.py keeps this list honest.
READ_ONLY_COMMANDS = {"ps", "codesign", "profiles", "powershell", "dsregcmd"}

# Process / app names of remote-access programs. Detection only: the report shows what is found on THIS computer,
# the documentation does not list or recommend any of them. Lower case, matched as a whole word in the name.
REMOTE_ACCESS = (
    "teamviewer", "anydesk", "rustdesk", "splashtop", "logmein", "gotoassist", "screenconnect", "connectwise",
    "remotepc", "supremo", "ammyy", "ultravnc", "tightvnc", "realvnc", "vncserver", "x11vnc", "chrome remote desktop",
    "remoting_host", "parsec", "zohoassist", "dwservice", "meshagent", "netsupport", "radmin", "action1", "atera",
    "nomachine", "nxserver", "jumpdesktop", "getscreen", "aeroadmin", "litemanager", "remoteutilities", "rutserv",
)

# macOS permission names (TCC services) that let a program see what is typed or shown.
TCC_SERVICES = {
    "kTCCServiceListenEvent": "Input Monitoring (sees every key you press)",
    "kTCCServicePostEvent": "can type and click for you",
    "kTCCServiceScreenCapture": "Screen Recording (sees everything on the screen)",
    "kTCCServiceAccessibility": "Accessibility (can read and control other apps)",
}

RISKY_EXT_MAC = (".app", ".pkg", ".dmg", ".command", ".sh", ".tool", ".scpt", ".terminal", ".workflow")
RISKY_EXT_WIN = (".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".scr", ".hta", ".lnk", ".dll")

FINGERPRINT_HOWTO = ("Look each fingerprint up by hand: paste it into the search of a public database of known "
                     "malicious files. Searching a fingerprint does not send the file. Never upload the file itself — "
                     "an uploaded file becomes visible to other users of such a service. Found as malicious → stop "
                     "and remove it. Not found → unknown, not safe: decide by where it came from.")


# 0.64: every command this check starts, word for word — printed at the end of the report (nothing hidden)
COMMANDS_RUN = []


def run(cmd, timeout=20, stdin=None):
    name = os.path.basename(cmd[0]).lower().removesuffix(".exe")
    if name not in READ_ONLY_COMMANDS:
        raise ValueError(f"not a read-only command: {name}")
    COMMANDS_RUN.append(" ".join(cmd) + (f"  <<< {stdin.strip()}" if stdin else ""))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, input=stdin)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return None, ""


def ps_json(script):
    """Run a read-only PowerShell snippet that ends in ConvertTo-Json; returns a list of dicts ([] on any failure)."""
    # 0.64: the snippet goes to PowerShell as plain text on its standard input ("-Command -"): quotes survive the
    # Windows command line, and anyone (you, your antivirus, your IT) can read exactly what ran. Never -EncodedCommand.
    code, out = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "-"], timeout=60,
                    stdin="$ProgressPreference='SilentlyContinue'; " + script + "\n")
    if code != 0 or not out.strip():
        return []
    try:
        data = json.loads(out.strip())
    except ValueError:
        return []
    return data if isinstance(data, list) else [data]


# ---------- pure helpers (tested) ----------

def home_path(p, home=None):
    """Show a path without the user name: /Users/anna/Downloads/x → ~/Downloads/x."""
    home = home or os.path.expanduser("~")
    if p and home and os.path.normcase(p).startswith(os.path.normcase(home)):
        return "~" + p[len(home):]
    return p


def sha256(path, limit=512 * 1024 * 1024):
    """Fingerprint of a file (or of the main program inside a .app). None if it cannot be read or is huge."""
    if path.endswith(".app") and os.path.isdir(path):
        try:
            info = plistlib.load(open(os.path.join(path, "Contents", "Info.plist"), "rb"))
            path = os.path.join(path, "Contents", "MacOS", info.get("CFBundleExecutable", ""))
        except (OSError, ValueError, plistlib.InvalidFileException):
            return None
    try:
        if not os.path.isfile(path) or os.path.getsize(path) > limit:
            return None
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


# The system's own protected places: nothing there is a remote-access program, even if a name looks alike
# (macOS has its own search-suggestion service called «parsecd» in CoreParsec.framework).
SYSTEM_PLACES = ("/system/", "/usr/libexec/", "/usr/sbin/", "/sbin/", "/usr/bin/", "/bin/", "c:\\windows\\")


def remote_access_names(names):
    """Names (processes or apps) that look like a remote-access program. Returns sorted unique originals.
    Whole names only (no prefix guessing); anything inside the system's protected folders is skipped."""
    found = set()
    for n in names:
        n = n.strip()
        if not n or n.lower().startswith(SYSTEM_PLACES):
            continue
        low = os.path.basename(n).lower().removesuffix(".app").removesuffix(".exe")
        words = re.sub(r"[^a-z0-9]+", " ", low).split()
        flat = "".join(words)
        for r in REMOTE_ACCESS:
            rw = re.sub(r"[^a-z0-9]+", " ", r).split()
            if flat == "".join(rw) or any(words[i:i + len(rw)] == rw for i in range(len(words))):
                found.add(os.path.basename(n))
                break
    return sorted(found, key=str.lower)


def launchd_program(plist_bytes):
    """Program path a LaunchAgent / LaunchDaemon starts (Program or first ProgramArguments), or None."""
    got = launchd_entry(plist_bytes)
    return got[0] if got else None


def launchd_entry(plist_bytes):
    """(program, script) of a LaunchAgent / LaunchDaemon. script: the file an interpreter runs (python3 run.py →
    run.py), "inline" for `sh -c "…"`, or None when the program is not an interpreter. None if unreadable."""
    try:
        d = plistlib.loads(plist_bytes)
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    args = d.get("ProgramArguments") if isinstance(d.get("ProgramArguments"), list) else []
    prog = d.get("Program") or (args[0] if args else None)
    if not isinstance(prog, str):
        return None
    script = None
    if INTERPRETERS.match(os.path.basename(prog)):
        rest = [a for a in args[1:] if isinstance(a, str)]
        if any(a in ("-c", "-e") for a in rest):
            script = "inline"
        else:
            script = next((a for a in rest if not a.startswith("-")), "inline")
    return prog, script


def codesign_state(out, code):
    """Read `codesign -dv --verbose=2` output → ('apple' | 'signed' | 'unsigned' | 'unknown', who)."""
    if code is None:
        return "unknown", ""
    if "not signed" in out or "code object is not signed" in out:
        return "unsigned", ""
    auth = re.findall(r"^Authority=(.+)$", out, re.M)
    team = re.search(r"^TeamIdentifier=(.+)$", out, re.M)
    if auth and auth[0].startswith("Software Signing"):
        return "apple", "Apple"
    if auth and auth[0].startswith("Developer ID Application:"):
        return "signed", auth[0].split(":", 1)[1].strip()
    if auth:
        return "signed", auth[0].strip()
    if "Signature=adhoc" in out or (team and team.group(1).strip() == "not set"):
        return "unsigned", "ad-hoc (no developer)"
    return "unknown", ""


def tcc_rows(db_path):
    """Programs allowed to watch keys / screen / control, from a macOS TCC database. None if it cannot be read
    (macOS protects it: the terminal needs Full Disk Access, which we do not ask for)."""
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2)
        try:
            rows = con.execute("SELECT service, client, auth_value FROM access").fetchall()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return None
    return sorted({(s, c) for s, c, v in rows if s in TCC_SERVICES and v == 2})


def recent_risky_files(folders, exts, days=30, now=None, limit=40):
    """Programs and scripts that appeared in the given folders in the last `days` (top level + one level down)."""
    now = now or datetime.datetime.now().timestamp()
    out = []
    for folder in folders:
        try:
            entries = [os.path.join(folder, e) for e in os.listdir(folder)]
        except OSError:
            continue
        more = []
        for p in entries:
            if os.path.isdir(p) and not p.lower().endswith(".app"):
                try:
                    more += [os.path.join(p, e) for e in os.listdir(p)]
                except OSError:
                    pass
        for p in entries + more:
            if not p.lower().endswith(exts):
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            if now - max(st.st_mtime, getattr(st, "st_birthtime", 0) or 0) <= days * 86400:
                out.append(p)
    return sorted(set(out))[:limit]


def chromium_extensions(profile_root):
    """Names of browser extensions in a Chromium-type profile folder (…/User Data or …/Application Support/<browser>)."""
    names = set()
    try:
        profiles = [os.path.join(profile_root, d) for d in os.listdir(profile_root)]
    except OSError:
        return []
    for prof in profiles:
        ext = os.path.join(prof, "Extensions")
        try:
            ids = os.listdir(ext)
        except OSError:
            continue
        for i in ids:
            try:
                ver = sorted(os.listdir(os.path.join(ext, i)))[-1]
                base = os.path.join(ext, i, ver)
                m = json.load(open(os.path.join(base, "manifest.json"), encoding="utf-8-sig"))
            except (OSError, ValueError, IndexError):
                continue
            name = m.get("name", i)
            if isinstance(name, str) and name.startswith("__MSG_"):
                key = name[6:-2]
                for loc in (m.get("default_locale", "en"), "en", "en_US"):
                    try:
                        msgs = json.load(open(os.path.join(base, "_locales", loc, "messages.json"), encoding="utf-8-sig"))
                        hit = next((v.get("message") for k, v in msgs.items() if k.lower() == key.lower()), None)
                        if hit:
                            name = hit
                            break
                    except (OSError, ValueError, AttributeError):
                        continue
            if isinstance(name, str) and not name.startswith("__MSG_"):
                names.add(name.strip())
    return sorted(names, key=str.lower)


def firefox_extensions(profiles_root):
    names = set()
    try:
        profiles = [os.path.join(profiles_root, d) for d in os.listdir(profiles_root)]
    except OSError:
        return []
    for prof in profiles:
        try:
            data = json.load(open(os.path.join(prof, "extensions.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for a in data.get("addons", []):
            if a.get("location") == "app-profile" and a.get("type") == "extension":
                n = (a.get("defaultLocale") or {}).get("name")
                if n:
                    names.add(n.strip())
    return sorted(names, key=str.lower)


# 0.64: a computer that belongs to an organisation (management, domain, application control) is not ours to decide on.
# FLOKTRON never works around such rules, even where it would technically run. Only the owner's IT can say yes.
IT_HOWTO = ("FLOKTRON is not installed here without the WRITTEN approval of the computer's owner (their IT) — even if it "
            "would technically run, and even for a private side job. Give IT the page docs/FOR_IT.md (what FLOKTRON does, "
            "what it starts, which addresses it uses, licence, fingerprints of the release). With their approval in "
            "writing: python3 scripts/security_check.py --before-keys --it-approved. Without it: use a computer of your own")


def it_approved(argv=None):
    return "--it-approved" in (sys.argv if argv is None else argv)


def managed(rep, what, explain):
    """One row for a computer under an organisation's control: ❌ STOP, or ℹ️ when the person confirmed IT approval."""
    if it_approved():
        rep.add(INFO, AREA, what + " — IT approval confirmed by the person", explain,
                "keep the written approval; follow the IT rules (docs/FOR_IT.md)")
    else:
        rep.add(BAD, AREA, what, explain + " — its rules come first", IT_HOWTO)


def verdict(rows):
    """One line for the top of the report: may passwords be typed now?"""
    mine = [r for r in rows if r["area"] == AREA]
    if any(r["status"] == BAD for r in mine):
        return ("STOP", "❌ STOP — do not type any password, app password or token on this computer yet. "
                "Fix every ❌ in section 0 first (or set up on another computer), then run this check again.")
    if any(r["status"] in (WARN, UNK) for r in mine):
        return ("ASK", "⚠️ Not yet — go through every ⚠️ and ❔ in section 0 with the person. Continue only when each "
                "program named there is known and wanted. Anything unknown → treat it as ❌.")
    return ("GO", "✅ Nothing known or clearly suspicious found. You may continue — still use app passwords, "
            "never your main password, and type keys only into the system keychain prompts.")


def app_control(dg, al):
    """WDAC (user-mode code integrity enforced = 2) or AppLocker with any rules → True. Pure, tested."""
    for d in dg or []:
        if isinstance(d, dict) and d.get("UsermodeCodeIntegrityPolicyEnforcementStatus") == 2:
            return True
    for a in al or []:
        if isinstance(a, dict) and isinstance(a.get("n"), int) and a["n"] > 0:
            return True
    return False


# ---------- checks ----------

def _fingerprints(rep, files):
    shown = []
    for p in files:
        h = sha256(p)
        if h:
            shown.append(f"{home_path(p)}  SHA-256 {h}")
    if shown:
        rep.add(UNK, AREA, f"{len(shown)} fingerprint(s) to look up by hand", "; ".join(shown), FINGERPRINT_HOWTO)


def check_mac(rep, home=None):
    home = home or os.path.expanduser("~")
    # 1. who may watch the keyboard / the screen
    found, readable = [], False
    for db in (os.path.join(home, "Library/Application Support/com.apple.TCC/TCC.db"),
               "/Library/Application Support/com.apple.TCC/TCC.db"):
        rows = tcc_rows(db)
        if rows is not None:
            readable = True
            found += rows
    if found:
        lines = sorted({f"{c} — {TCC_SERVICES[s]}" for s, c in found})
        rep.add(UNK, AREA, f"{len(lines)} permission(s) to watch keys, screen or other apps",
                "; ".join(lines[:30]) + ". Do you know and want each of them?",
                "unknown or unused: System Settings → Privacy & Security → Input Monitoring / Screen Recording / "
                "Accessibility → switch off or remove (−). Unknown and you cannot tell what it is → STOP")
    elif readable:
        rep.add(OK, AREA, "No program may watch keys or the screen", "nothing in Input Monitoring, Screen Recording, Accessibility")
    if readable:
        rep.add(INFO, AREA, "This terminal has Full Disk Access", "that is why the permission lists could be read; every "
                "script started from this terminal can read the whole disk — run only scripts you know",
                "not needed for this check: System Settings → Privacy & Security → Full Disk Access")
    else:
        rep.add(UNK, AREA, "Who may watch keys and the screen", "macOS protects this list; the check does not ask for "
                "Full Disk Access to read it", "open System Settings → Privacy & Security → Input Monitoring, then "
                "Screen Recording, then Accessibility — together with the person: every name must be known and wanted. "
                "Unknown → STOP")
    # 2. remote access, running or installed
    code, out = run(["ps", "-axo", "comm="])
    running = remote_access_names(out.splitlines()) if code == 0 else []
    apps = []
    for d in ("/Applications", os.path.join(home, "Applications")):
        try:
            apps += [e for e in os.listdir(d) if e.endswith(".app")]
        except OSError:
            pass
    installed = [a for a in remote_access_names(apps) if a.removesuffix(".app").lower() not in
                 {r.lower() for r in running}]
    _remote(rep, running, installed, "quit it, switch it off in System Settings → General → Login Items & "
            "Extensions, then move the app to the Bin if you do not use it", sharing="System Settings → General → Sharing")
    # 3. what starts by itself, and is it signed
    unsigned, unknown, scripts, own = [], [], [], []
    for d in (os.path.join(home, "Library/LaunchAgents"), "/Library/LaunchAgents", "/Library/LaunchDaemons"):
        try:
            files = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".plist") and not f.startswith("com.apple.")]
        except OSError:
            continue
        for f in files:
            try:
                entry = launchd_entry(open(f, "rb").read())
            except OSError:
                entry = None
            if not entry or not os.path.exists(entry[0]):
                continue
            prog, script = entry
            label = os.path.basename(f).removesuffix(".plist")
            if script:
                if script != "inline" and os.path.realpath(script).startswith(os.path.realpath(FLOKTRON_ROOT) + os.sep):
                    own.append(label)
                else:
                    scripts.append((label, script))
                continue
            c, o = run(["codesign", "-dv", "--verbose=2", prog])
            state, who = codesign_state(o, c)
            if state == "unsigned":
                unsigned.append((os.path.basename(f).removesuffix(".plist"), prog))
            elif state == "unknown":
                unknown.append(os.path.basename(f).removesuffix(".plist"))
    if unsigned:
        rep.add(WARN, AREA, f"{len(unsigned)} program(s) start by themselves without a developer signature",
                "; ".join(f"{n} → {home_path(p)}" for n, p in unsigned[:15]) + ". Fine for tools you built or "
                "installed on purpose; unknown → STOP", "look up the fingerprints below; remove what you do not know "
                "(System Settings → General → Login Items & Extensions)")
        _fingerprints(rep, [p for _, p in unsigned[:15]])
    elif not unknown:
        rep.add(OK, AREA, "Every program that starts by itself is signed", "by Apple or by a named developer")
    if scripts:
        by_script = {}
        for n, sc_ in scripts:
            by_script.setdefault(sc_, []).append(n)
        lines = [f"{home_path(sc_) if sc_ != 'inline' else 'a command written inside the entry'} ← "
                 + (", ".join(ns) if len(ns) <= 3 else f"{ns[0]} and {len(ns) - 1} more") for sc_, ns in by_script.items()]
        rep.add(WARN, AREA, f"Start-up entries run {len(by_script)} script(s)", "; ".join(lines[:15])
                + ". A script has no signature — know each one; unknown → STOP",
                "open the entry in ~/Library/LaunchAgents (or /Library/…) and look at what it runs; remove what you do not know")
        _fingerprints(rep, [sc_ for sc_ in list(by_script)[:15] if sc_ != "inline"])
    if own:
        rep.add(INFO, AREA, f"{len(own)} start-up entries run FLOKTRON itself", "scripts inside this FLOKTRON folder")
    # 4. management profile
    code, out = run(["profiles", "status", "-type", "enrollment"])
    if code == 0 and re.search(r"MDM enrollment:\s*Yes", out, re.I):
        managed(rep, "This Mac is managed by an organisation (MDM enrollment)",
                "an organisation installs apps and settings on it")
    elif code == 0 and "MDM enrollment" in out:
        rep.add(OK, AREA, "Not managed by any organisation", "no remote management profile")
    else:
        rep.add(UNK, AREA, "Management profiles", "could not read it",
                "System Settings → General → Device Management (or Profiles): should be empty unless your IT set it up")
    # 5. browser extensions, fresh programs
    _extensions(rep, [os.path.join(home, "Library/Application Support", b) for b in
                      ("Google/Chrome", "Microsoft Edge", "BraveSoftware/Brave-Browser", "Chromium", "Vivaldi", "Arc/User Data")],
                os.path.join(home, "Library/Application Support/Firefox/Profiles"))
    _fresh(rep, [os.path.join(home, d) for d in ("Downloads", "Desktop", "Documents")], RISKY_EXT_MAC)
    rep.add(INFO, AREA, "Built-in malware protection (XProtect) checks programs by itself",
            "it has no list to read here; keep automatic security updates on (section 3)")


def check_windows(rep, home=None):
    home = home or os.path.expanduser("~")
    # 1. what the built-in antivirus found
    det = ps_json("Get-MpThreatDetection | Where-Object {$_.InitialDetectionTime -gt (Get-Date).AddDays(-30)} | "
                  "Select-Object ThreatID,@{n='When';e={$_.InitialDetectionTime.ToString('yyyy-MM-dd')}},"
                  "ActionSuccess | ConvertTo-Json -Compress")
    st = ps_json("Get-MpComputerStatus | Select-Object QuickScanAge,FullScanAge,RealTimeProtectionEnabled | "
                 "ConvertTo-Json -Compress")
    if det:
        bad = [d for d in det if not d.get("ActionSuccess")]
        rep.add(BAD if bad else WARN, AREA, f"Microsoft Defender found {len(det)} threat(s) in the last 30 days",
                ("not all were removed — " if bad else "all marked as handled — ") + "something reached this PC",
                "Windows Security → Virus & threat protection → Protection history; then run Scan options → Microsoft "
                "Defender Offline scan (you start it). Until it is clean → STOP")
    elif st:
        age = st[0].get("QuickScanAge")
        if isinstance(age, int) and age <= 7:
            rep.add(OK, AREA, f"No threats found; last quick scan {age} day(s) ago", "the built-in antivirus is watching")
        else:
            rep.add(WARN, AREA, "No recent virus scan", "the built-in antivirus has not scanned this week",
                    "Windows Security → Virus & threat protection → Quick scan (you press it, 5–15 min), then run this check again")
    else:
        rep.add(UNK, AREA, "Built-in antivirus results", "could not read them (another antivirus may be in charge)",
                "open your antivirus → history of found threats; then run a quick scan yourself")
    # 2. remote access
    procs = ps_json("Get-Process | Select-Object -ExpandProperty ProcessName -Unique | ForEach-Object {@{n=$_}} | "
                    "ConvertTo-Json -Compress")
    running = remote_access_names([p.get("n", "") for p in procs if isinstance(p, dict)])
    progs = ps_json("Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,"
                    "HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,"
                    "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* -ErrorAction SilentlyContinue | "
                    "Where-Object DisplayName | Select-Object @{n='n';e={$_.DisplayName}} | ConvertTo-Json -Compress")
    installed = [a for a in remote_access_names([p.get("n", "") for p in progs if isinstance(p, dict)])
                 if not any(r.lower() in a.lower() or a.lower() in r.lower() for r in running)]
    _remote(rep, running, installed, "quit it, then Settings → Apps → Installed apps → Uninstall what you do not use; "
            "Task Manager → Startup apps → Disable", sharing="Settings → System → Remote Desktop")
    # 3. start-up programs and scheduled tasks, with signature
    items = ps_json(
        "$c=@(); Get-CimInstance Win32_StartupCommand | ForEach-Object {$c+=@{n=$_.Name;p=$_.Command}}; "
        "Get-ScheduledTask | Where-Object {$_.TaskPath -notlike '\\Microsoft\\*' -and $_.State -ne 'Disabled'} | "
        "ForEach-Object {foreach($a in $_.Actions){if($a.Execute){$c+=@{n=$_.TaskName;p=$a.Execute}}}}; "
        "$c | ForEach-Object {$x=[Environment]::ExpandEnvironmentVariables(($_.p -replace '^\"([^\"]+)\".*','$1' "
        "-replace '^(\\S+\\.exe).*','$1')); $s=if(Test-Path -LiteralPath $x){(Get-AuthenticodeSignature -LiteralPath $x).Status.ToString()}"
        "else{'Missing'}; @{n=$_.n;p=$x;s=$s}} | ConvertTo-Json -Compress")
    unsigned = [i for i in items if isinstance(i, dict) and i.get("s") in ("NotSigned", "HashMismatch", "NotTrusted")]
    if unsigned:
        rep.add(WARN, AREA, f"{len(unsigned)} start-up program(s) or task(s) without a valid signature",
                "; ".join(f"{i.get('n')} → {home_path(i.get('p', ''), home)} ({i.get('s')})" for i in unsigned[:15])
                + ". Unknown → STOP", "look up the fingerprints below; Task Manager → Startup apps / Task Scheduler → "
                "Disable what you do not know")
        _fingerprints(rep, [i.get("p", "") for i in unsigned[:15]])
    elif items:
        rep.add(OK, AREA, f"{len(items)} start-up program(s) and task(s), all signed", "each has a valid developer signature")
    else:
        rep.add(UNK, AREA, "Start-up programs and tasks", "could not read them", "Task Manager → Startup apps; Task Scheduler")
    # 4. work or school account / management
    code, out = run(["dsregcmd", "/status"])
    if code == 0 and re.search(r"(AzureAdJoined|DomainJoined|EnterpriseJoined)\s*:\s*YES", out, re.I):
        managed(rep, "This PC is joined to an organisation (domain / work account)",
                "the organisation installs apps and sets rules on it")
    elif code == 0 and re.search(r"WorkplaceJoined\s*:\s*YES", out, re.I):
        rep.add(UNK, AREA, "A work or school account is added to this PC", "the organisation may set rules for it",
                "a private PC with a work e-mail account is fine; if the PC itself belongs to the company → ask its IT "
                "first (Settings → Accounts → Access work or school)")
    elif code == 0:
        rep.add(OK, AREA, "Not joined to any organisation", "no work or school management")
    # 4b. application control: only programs the owner allowed may run (0.64)
    dg = ps_json("Get-CimInstance -Namespace root/Microsoft/Windows/DeviceGuard -ClassName Win32_DeviceGuard "
                 "-ErrorAction SilentlyContinue | Select-Object CodeIntegrityPolicyEnforcementStatus,"
                 "UsermodeCodeIntegrityPolicyEnforcementStatus | ConvertTo-Json -Compress")
    al = ps_json("Get-AppLockerPolicy -Effective -ErrorAction SilentlyContinue | ForEach-Object {@{n=($_.RuleCollections | "
                 "Where-Object {$_.Count -gt 0}).Count}} | ConvertTo-Json -Compress")
    if app_control(dg, al):
        managed(rep, "Application control is on (only programs the owner allowed may run)",
                "this is how a company keeps unknown programs off its computers")
    # 5. browser extensions, fresh programs
    local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    roaming = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
    _extensions(rep, [os.path.join(local, b, "User Data") for b in
                      ("Google\\Chrome", "Microsoft\\Edge", "BraveSoftware\\Brave-Browser", "Chromium", "Vivaldi")],
                os.path.join(roaming, "Mozilla", "Firefox", "Profiles"))
    _fresh(rep, [os.path.join(home, d) for d in ("Downloads", "Desktop", "Documents")] +
           [os.environ.get("TEMP", os.path.join(local, "Temp"))], RISKY_EXT_WIN)


def check_linux(rep, home=None):
    home = home or os.path.expanduser("~")
    code, out = run(["ps", "-eo", "comm="])
    running = remote_access_names(out.splitlines()) if code == 0 else []
    _remote(rep, running, [], "quit it; stop and disable the service (sudo systemctl disable --now <name>) if you do not use it",
            sharing="your desktop's Settings → Sharing")
    _extensions(rep, [os.path.join(home, ".config", b) for b in ("google-chrome", "chromium", "microsoft-edge",
                                                                 "BraveSoftware/Brave-Browser", "vivaldi")],
                os.path.join(home, ".mozilla", "firefox"))
    _fresh(rep, [os.path.join(home, d) for d in ("Downloads", "Desktop")], (".sh", ".run", ".appimage", ".deb", ".rpm", ".py"))


def _remote(rep, running, installed, fix, sharing):
    if running:
        rep.add(BAD, AREA, "Remote-access program running now: " + ", ".join(running),
                "someone with its code or account can watch and use this computer while you type",
                "if YOU use it on purpose (for this setup, too) — say so and continue. Otherwise: " + fix +
                "; then change its password from another device. Unknown → STOP")
    if installed:
        rep.add(WARN, AREA, "Remote-access program installed: " + ", ".join(installed),
                "not running now, but can be started", fix)
    if not running and not installed:
        rep.add(OK, AREA, "No remote-access program found", f"built-in screen sharing: see {sharing} and section 4")


def _extensions(rep, chromium_roots, firefox_root):
    names = set()
    for r in chromium_roots:
        names.update(chromium_extensions(r))
    names.update(firefox_extensions(firefox_root))
    if names:
        rep.add(UNK, AREA, f"{len(names)} browser extension(s)", ", ".join(sorted(names, key=str.lower)[:30]) +
                ". Each one sees the pages you are signed in to — and what you type there",
                "remove the ones you do not use or do not know: browser menu → Extensions")
    else:
        rep.add(OK, AREA, "No browser extensions found", "nothing extra reads your web pages")


def _fresh(rep, folders, exts):
    files = recent_risky_files(folders, exts)
    if files:
        rep.add(UNK, AREA, f"{len(files)} program(s) or script(s) appeared in the last 30 days",
                ", ".join(home_path(p) for p in files[:20]) + ". Do you know where each came from?",
                "delete installers you no longer need; anything you did not download yourself → look up its fingerprint")
        _fingerprints(rep, files[:20])
    else:
        rep.add(OK, AREA, "No new programs or scripts in Downloads, Desktop, Documents", "last 30 days")


def check(rep, system):
    if system == "Darwin":
        check_mac(rep)
    elif system == "Windows":
        check_windows(rep)
    elif system == "Linux":
        check_linux(rep)
