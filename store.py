"""Single-process encrypted workspace. A checkpoint is one SQLite transaction."""

import hashlib
import json
import os
import secrets
import sqlite3
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SITES = {"orbit": "Orbit", "grove": "Grove"}
STAGES = ("home", "join", "challenge", "verify", "account")
READ = ["Status", "Plan", "Renewal", "Notifications", "Alert", "Workspace", "Region"]
ACTIONS = {
    "join": "Open registration",
    "email": "Use temporary email",
    "password": "Fill from vault",
    "name": "Set workspace name",
    "region": "Choose region",
    "scroll": "Scroll page",
    "submit": "Create test account",
    "code": "Wait for verification code",
    "verify": "Confirm email",
    "read": "Collect account details",
    "report": "Copy result and email",
}


def uid():
    return secrets.token_hex(12)


def template(site):
    return dict(
        id=uid(),
        site=site,
        name=SITES[site] + " signup",
        scenario="normal",
        delay=2,
        timeout=120,
        repeat=1,
        fields=READ[:5],
        labels={},
        steps=[
            {"op": op, "value": "default" if op == "password" else ""}
            for op in ("join", "email", "password", "submit", "code", "verify", "read")
        ],
    )


def initial():
    return {
        "flows": [template(s) for s in SITES],
        "runs": [],
        "accounts": {},
        "vault": {
            "default": {"name": "Test password", "secret": secrets.token_urlsafe(20)}
        },
        "mail": None,
        "github": None,
        "fixtures": {},
    }


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "relay.sqlite")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, salt BLOB, data BLOB)"
        )
        self.key = self.data = None
        self.salt = None

    def unlock(self, phrase, create=False):
        row = self.db.execute("SELECT salt,data FROM state WHERE id=1").fetchone()
        if create == bool(row):
            raise ValueError(
                "Already initialized" if create else "Run python server.py init first"
            )
        salt = row[0] if row else os.urandom(16)
        key = hashlib.scrypt(
            phrase.encode(),
            salt=salt,
            n=2**16,
            r=8,
            p=1,
            maxmem=128 * 1024**2,
            dklen=32,
        )
        if row:
            payload = row[1]
            data = json.loads(
                AESGCM(key).decrypt(payload[:12], payload[12:], b"relay-v1")
            )
        else:
            data = initial()
        self.salt, self.key, self.data = salt, key, data
        if not row:
            self.save()

    def save(self):
        nonce = os.urandom(12)
        payload = AESGCM(self.key).encrypt(
            nonce, json.dumps(self.data).encode(), b"relay-v1"
        )
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO state VALUES(1,?,?)",
                (self.salt, nonce + payload),
            )

    def lock(self):
        self.data = self.key = None
