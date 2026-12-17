# -*- coding: utf-8 -*-
"""1.1.8: the whole suite runs with data at rest encrypted — one test key, the state in a temporary folder.
Nothing touches this computer's Keychain / Credential Manager / Secret Service."""
import os
import secrets
import tempfile

os.environ.setdefault("FLOKTRON_DATA_KEY", secrets.token_bytes(32).hex())
os.environ.setdefault("FLOKTRON_AT_REST_DIR", tempfile.mkdtemp(prefix="floktron-at-rest-"))
