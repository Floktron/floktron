# -*- coding: utf-8 -*-
"""The documents say what the program does. An outdated «not yet» in a README misleads people and catalogues longer than an error in
the code, so the texts are compared with the program: every link, file, switch and setting named in them exists, and a text
says «planned» or «not yet» only where it is listed below."""
import os
import re

import pytest

yaml = pytest.importorskip("yaml")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "data", "tests", "node_modules", "__pycache__", "my_addons"}
HISTORY = {"CHANGELOG.md", "llms-full.txt", "START.md", "docs/CODE_REVIEW.md"}          # what was true on its day; or built from the others
MADE_BY_THE_COMPANY = {"config/config.yaml", "config/bot_flow.yaml", "config/autostart/floktron-desk.desktop"}

# «not yet / planned» that is true today. Built it? Correct the text and take the line out of here.
OPEN = {
    "README.md": ("not tested to the same depth yet", "no automatic macOS test yet", "is not done yet"),
    "SECURITY.md": ("Planned: use the `cryptography` package",),
    "agents/README.md": ("| in work |",),
    "docs/CONNECTIONS.md": ("## Not yet",),
    "docs/GATEWAYS.md": ("Not tried on a real receipt yet",),
    "docs/PARTNERS.md": ("partner reviews are planned", "None of this is built yet"),
    "docs/ROADMAP.md": ("offline key is planned", "Two-way sync", "Nothing here is built yet"),
    "docs/RECEIPTS.md": ("on Windows and Linux it was not tried yet",),
    "docs/REQUIREMENTS.md": ("under that load are not tested yet",),
    "docs/TEAM_CHAT.md": ("A way to compare keys in person is planned",),
    "docs/TELEGRAM.md": ("not taken into departments yet",),
    "docs/UPDATES.md": ("offline key is planned",),
}
WAITING = re.compile(r"\bnot yet\b(?! confirmed)|\bnot (?:tested|tried|taken|built|done)\b[^.;]*? yet\b|\b(?:is|are) planned\b(?! around)|\bplanned next\b|"
                     r"\bplanned \||[.:] Planned|\(planned\)|\| planned|None of this is built|no automatic .* yet|\bto clean\b|\bin work \||"
                     r"coming soon|not supported|in later versions|will be added", re.I)
NOT_ABOUT_US = ("⚠️ Not yet",)                                                       # an answer of the computer check


def files(*ext):
    for d, dirs, names in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for n in names:
            if n.endswith(ext):
                yield os.path.relpath(os.path.join(d, n), ROOT).replace(os.sep, "/")


def read(p):
    with open(os.path.join(ROOT, *p.split("/")), encoding="utf-8", errors="replace") as f:
        return f.read()


DOCS = sorted(f for f in files(".md", ".txt") if f not in HISTORY and "requirements" not in f)
CODE = "\n".join(read(f) for f in files(".py", ".sh", ".command", ".ps1", ".bat", ".yml")) + read("config/config.example.yaml")
NAMES = {os.path.basename(f) for f in files("")}


def slug(h):
    h = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h).replace("`", "").replace("*", "").strip().lower()
    return re.sub(r"[^\w\- ]", "", h).replace(" ", "-")


def anchors(path):
    text, out = re.sub(r"```.*?```", "", read(path), flags=re.S), set()
    for h in re.findall(r"^#+ (.+)$", text, re.M):
        s = base = slug(h)
        n = 0
        while s in out:
            n += 1
            s = f"{base}-{n}"
        out.add(s)
    return out | set(re.findall(r'(?:id|name)="([^"]+)"', text))


def test_links_open():
    bad = []
    for f in DOCS:
        for url in re.findall(r"\]\(([^)\s]+)\)", read(f)):
            if re.match(r"\w+:", url):
                continue
            path, _, anchor = url.partition("#")
            to = os.path.normpath(os.path.join(os.path.dirname(f), path)).replace(os.sep, "/") if path else f
            if not os.path.exists(os.path.join(ROOT, *to.split("/"))):
                bad.append(f"{f}: {url}")
            elif anchor and to.endswith(".md") and anchor not in anchors(to):
                bad.append(f"{f}: {url} — no such heading")
    assert not bad, bad


def test_files_named_in_texts_exist():
    bad = []
    for f in DOCS:
        text = read(f)
        for p in re.findall(r"(?<![\w/~.])((?:scripts|docs|prompts|config|agents|assets|tests)/[\w./\-]+\.\w+)", text):
            if p not in MADE_BY_THE_COMPANY and not os.path.exists(os.path.join(ROOT, *p.split("/"))):
                bad.append(f"{f}: {p}")
        for n in re.findall(r"`(\w+\.(?:py|sh|html|xlsx|command))`", text):
            if n not in NAMES and n not in CODE:
                bad.append(f"{f}: {n}")
    assert not bad, bad


def test_switches_named_in_texts_exist():
    bad = []
    for f in DOCS:
        for name, rest in re.findall(r"scripts/([\w/]+\.py)([^\n`|]*)", read(f)):
            if os.path.exists(os.path.join(ROOT, "scripts", *name.split("/"))):
                # «a.py && b.py --x»: the switch belongs to b.py; run.py and security_check.py hand theirs on
                mine = re.split(r" #|&&|;| scripts/|\w+\.py", rest)[0]
                bad += [f"{f}: {name} {s}" for s in re.findall(r"(?<![\w-])--[a-z][\w-]+", mine) if f'"{s}"' not in CODE and s != "--help"]
    assert not bad, bad


def test_settings_named_in_texts_exist():
    bad = []

    def walk(f, node, path=()):
        for k, v in node.items() if isinstance(node, dict) else ():
            if path[-1:] in (("people",), ("numbers",)):          # the company's own names and numbers
                continue
            if isinstance(k, str) and not re.search(rf"\b{re.escape(k)}\b", CODE):
                bad.append(f"{f}: {'.'.join(path + (k,))}")
            walk(f, v, path + (str(k),))
    for f in DOCS:
        for block in re.findall(r"```yaml\n(.*?)```", read(f), re.S):
            if "ingress:" not in block:                          # a file of the tunnel program, not ours
                walk(f, yaml.safe_load(block))
    assert not bad, bad


def test_not_yet_only_where_it_is_true():
    bad, seen = [], set()
    for f in DOCS:
        for i, line in enumerate(read(f).splitlines(), 1):
            known = [w for w in OPEN.get(f, ()) if w in line]
            seen |= {(f, w) for w in known}
            if WAITING.search(line) and not known and not any(x in line for x in NOT_ABOUT_US):
                bad.append(f"{f}:{i}: {line.strip()[:140]}")
    assert not bad, "is it still so? correct the text, or add it to OPEN: " + "\n".join(bad)
    gone = [f"{f}: {w}" for f, ws in OPEN.items() for w in ws if (f, w) not in seen]
    assert not gone, f"no longer in the text — take it out of OPEN: {gone}"
