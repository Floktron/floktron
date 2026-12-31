# -*- coding: utf-8 -*-
"""1.1.8: the whole suite runs with data at rest encrypted — one test key, the state in a temporary folder.
Nothing touches this computer's Keychain / Credential Manager / Secret Service.
1.1.35: nor its home folder. Every test has an empty home of its own: the bases in ~/.floktron of whoever runs the tests are
neither read nor written, and what one run leaves there is not found by the next."""
import os
import secrets
import site
import socket
import sys
import tempfile

import pytest

os.environ.setdefault("FLOKTRON_DATA_KEY", secrets.token_bytes(32).hex())
os.environ.setdefault("FLOKTRON_AT_REST_DIR", tempfile.mkdtemp(prefix="floktron-at-rest-"))
os.environ.setdefault("PYTHONUSERBASE", site.getuserbase())            # packages installed with «pip --user» are still found
for _k in ("HOME", "USERPROFILE"):                                     # for what is worked out while the modules load
    os.environ[_k] = tempfile.mkdtemp(prefix="floktron-home-")


@pytest.fixture(autouse=True)
def _own_home(tmp_path_factory, monkeypatch):
    h = str(tmp_path_factory.mktemp("home"))
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, h)


@pytest.fixture(autouse=True)
def _own_gate_memory(tmp_path_factory, monkeypatch):
    """What scripts/action_gate.py remembers and the config file it reads: a new empty place for every test."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
    import action_gate
    d = tmp_path_factory.mktemp("gate")
    monkeypatch.setattr(action_gate, "MEMORY", str(d / "gate_settings.json"))
    monkeypatch.setattr(action_gate, "CONFIG", str(d / "config.yaml"))


_LOOKUP = socket.getaddrinfo


@pytest.fixture(autouse=True)
def _stays_here(monkeypatch):
    """1.1.36: a test reaches this computer only. Any other name (ntfy.sh, a mail server) is «not found», on every machine alike."""
    def lookup(host, *a, **k):
        h = host.decode() if isinstance(host, bytes) else host
        if h and h != "localhost" and not all(c in "0123456789abcdefABCDEF.:%" for c in h):
            raise socket.gaierror(socket.EAI_NONAME, "tests stay on this computer")
        return _LOOKUP(host, *a, **k)
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    for k in ("http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(k, raising=False)
        monkeypatch.delenv(k.upper(), raising=False)
