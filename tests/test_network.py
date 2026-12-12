# -*- coding: utf-8 -*-
"""FLOKTRON network check: network and process code may live only in the files listed in docs/TRANSPARENCY.md.
(urllib.parse only builds text for links and is not network code.)"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(ROOT, "scripts")
NET = re.compile(r"^\s*(import|from)\s+(urllib(?!\.parse)|http|socket|smtplib|imaplib|poplib|ftplib|telnetlib|requests|httpx|aiohttp|websocket|webbrowser)\b", re.M)
PROC = re.compile(r"^\s*(import|from)\s+subprocess\b", re.M)
# site_check: only the https pages of your own sites from site_check.sites + two fixed addresses to check the internet here; off by default
ALLOWED_NET = {"site_check.py", "team_calls.py", "mail/read.py", "mail/send.py", "mail/microsoft.py", "news_slice.py", "registry_lv.py", "bot/telegram_bot.py", "tg_watch.py", "supply_watch.py", "calendar_read.py", "voice.py", "update_check.py", "desktop_icon.py", "cameras.py", "channels.py", "channels_web.py", "web_push.py", "partners.py", "load_test.py", "desk.py", "notes.py", "whatsapp_bridge.py", "bridge_watch.py"}   # bridge_watch: only 127.0.0.1 ports of Proton Mail Bridge (0.99.11); whatsapp_bridge: api.twilio.com only, reads and deletes, never sends, off by default (0.70); desk: 127.0.0.1 only, the dashboard you can act on (0.56); notes: DeepL only if notes.translate: deepl and the manager presses «Translate» (0.62); load_test: only 127.0.0.1, fictional data (0.55.2)
ALLOWED_PROC = {"run.py", "receipt_photo.py", "addons.py", "mail/send.py", "bot/telegram_bot.py", "security_check.py", "voice.py", "capacity_check.py", "desktop_icon.py", "cameras.py", "secret_store.py", "update_check.py", "backup_guard.py", "precheck.py", "load_test.py", "autostart.py", "private_files.py", "bridge_watch.py"}   # bridge_watch: only opens Proton Mail Bridge itself, at most once in 30 min (0.99.11); addons: starts only run.py of an add-on the manager switched on, `python -I`, with a time limit (0.77); private_files: only icacls on Windows, own data/ and config/, once (0.67); autostart: lists FLOKTRON start-up entries, removes them only on --remove (0.64); load_test: starts its own test server only (0.55.2); precheck: only read-only listing commands, its own allowlist (0.55); update_check: only `git rev-parse` / `git status` with --verify (0.53); backup_guard: only ejecting the backup disk (0.54)


def _py():
    for d, _, files in os.walk(S):
        if "__pycache__" in d:
            continue
        for f in files:
            if f.endswith(".py"):
                p = os.path.join(d, f)
                yield os.path.relpath(p, S).replace(os.sep, "/"), open(p, encoding="utf-8").read()


def test_network_only_in_known_files():
    bad = [r for r, s in _py() if NET.search(s) and r not in ALLOWED_NET]
    assert not bad, f"network code outside the allowed files: {bad}"


def test_processes_only_in_known_files():
    bad = [r for r, s in _py() if PROC.search(s) and r not in ALLOWED_PROC]
    assert not bad, f"subprocess outside the allowed files: {bad}"


def test_model_download_is_listed():
    """The voice model is the one thing downloaded later — it must stay listed in TRANSPARENCY and VOICE."""
    for rel in ("docs/TRANSPARENCY.md", "docs/VOICE.md"):
        text = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        assert "huggingface.co" in text, f"{rel} must name huggingface.co (one-time speech model download)"


def test_update_check_is_listed():
    """The release check is a network call — it must stay listed in TRANSPARENCY, with how to switch it off."""
    text = open(os.path.join(ROOT, "docs/TRANSPARENCY.md"), encoding="utf-8").read()
    assert "api.github.com" in text and "update_check.py" in text and "updates.check" in text
