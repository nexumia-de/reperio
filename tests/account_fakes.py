"""What the account tests share: a keyring in a dict, a fast stand-in
for Argon2id and an Account on the fake FMD Server (fake_fmd.py)."""
import base64
import hashlib

import pytest

from reperio.fmd import api as fmd_api
from reperio.fmd import crypto
from reperio.fmd.account import Account
from reperio.fmd.keys import KeyStore
from transport import Transport

NAME = "alice_1"
PASSPHRASE = "correct horse ä\U0001f511"
LONE_SURROGATE = "secret-\udc80-passphrase"


class Keyring:
    """The interface of phosh_toolkit.keyring.Keyring."""

    def __init__(self):
        self.values = {}

    def store(self, kind, value):
        assert isinstance(value, str)
        self.values[kind] = value

    def lookup(self, kind):
        return self.values.get(kind)

    def read(self, kind):
        return self.values.get(kind)

    def session_only(self, kind):
        return False

    def clear(self, kind):
        self.values.pop(kind, None)
        return True

    def forget_memory(self):
        pass


@pytest.fixture
def kdf(monkeypatch):
    """Fast stand-in for Argon2id; the list holds the salts it saw."""
    salts = []

    def password_key(username, passphrase, salt):
        salts.append(salt)
        return hashlib.sha256(
            b"kdf" + username.encode() + passphrase.encode() + salt).digest()

    monkeypatch.setattr(crypto, "password_key", password_key)
    return salts


def make(fake_fmd, keyring=None, name=NAME):
    keyring = keyring if keyring is not None else Keyring()
    acc = Account(fmd_api.Api(fake_fmd.url, Transport()), name,
                  KeyStore(keyring))
    acc.keyring = keyring
    return acc


def b64(data):
    return base64.b64encode(data).decode()


def logins(fake_fmd):
    return fake_fmd.paths().count("POST /account/login")
