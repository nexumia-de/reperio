# SPDX-FileCopyrightText: 2026 suitably
# SPDX-License-Identifier: GPL-3.0-or-later

"""Protocol v2 cryptography against vectors made by upstream's own code.

Where the vectors come from and how to make them again:
docs/crypto-test-vectors.md.
"""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from reperio.fmd import crypto

VECTORS = Path(__file__).parent / "vectors"
ANDROID = json.loads((VECTORS / "fmd-v2-android.json").read_text())
WEB = json.loads((VECTORS / "fmd-v2-web.json").read_text())

USERNAME = bytes.fromhex(ANDROID["username"]).decode()
PASSPHRASE = bytes.fromhex(ANDROID["passphrase"]).decode()
SALT = bytes.fromhex(ANDROID["salt"])
K_PWK = bytes.fromhex(ANDROID["k_pwk"])
K_PMK = bytes.fromhex(ANDROID["k_pmk"])
K_MASTER = bytes.fromhex(ANDROID["k_master"])
C_MASTER = bytes.fromhex(ANDROID["c_master"])


def fixed(*chunks: bytes):
    """A source of randomness that hands out the given values in order."""
    queue = list(chunks)

    def rand(size: int) -> bytes:
        chunk = queue.pop(0)
        assert len(chunk) == size
        return chunk

    return rand


def sealed(vector: dict) -> crypto.SealedItem:
    return crypto.SealedItem(
        vector["type"],
        bytes.fromhex(vector["id"]),
        vector["time_ms"],
        bytes.fromhex(vector["ciphertext"]),
    )


def kek(item_type: str) -> bytes:
    return crypto.item_key(USERNAME, K_MASTER, item_type)


# Key schedule


def test_both_upstream_clients_agree():
    for name in ("username", "passphrase", "salt", "k_pwk", "k_auth", "c_master", "fingerprint"):
        assert WEB[name] == ANDROID[name]


def test_password_key():
    assert crypto.password_key(USERNAME, PASSPHRASE, SALT) == K_PWK


def test_auth_and_premaster_key():
    assert crypto.auth_key(USERNAME, K_PWK).hex() == ANDROID["k_auth"]
    assert crypto.premaster_key(USERNAME, K_PWK) == K_PMK


@pytest.mark.parametrize("item_type", crypto.ITEM_TYPES)
def test_item_keys(item_type):
    assert kek(item_type).hex() == ANDROID[f"kek_{item_type}"]


def test_fingerprint():
    assert crypto.fingerprint(K_MASTER) == ANDROID["fingerprint"]


def test_key_schedule_depends_on_every_input():
    other_salt = bytes(crypto.SALT_SIZE)
    assert crypto.password_key(USERNAME, PASSPHRASE, other_salt) != K_PWK
    assert crypto.password_key(USERNAME + "x", PASSPHRASE, SALT) != K_PWK
    assert crypto.password_key(USERNAME, PASSPHRASE + "x", SALT) != K_PWK
    assert crypto.auth_key(USERNAME + "x", K_PWK).hex() != ANDROID["k_auth"]
    keys = {kek(item_type) for item_type in crypto.ITEM_TYPES}
    keys |= {K_PWK, K_PMK, crypto.auth_key(USERNAME, K_PWK)}
    assert len(keys) == 6


# Master key


def test_open_upstream_master_key():
    assert crypto.open_master_key(USERNAME, K_PMK, C_MASTER) == K_MASTER


def test_seal_master_key_matches_upstream():
    rand = fixed(C_MASTER[: crypto.IV_SIZE])
    assert crypto.seal_master_key(USERNAME, K_PMK, K_MASTER, rand) == C_MASTER


def test_master_key_round_trip():
    k_master = crypto.new_master_key()
    first = crypto.seal_master_key(USERNAME, K_PMK, k_master)
    second = crypto.seal_master_key(USERNAME, K_PMK, k_master)
    assert len(first) == crypto.SEALED_KEY_SIZE == 60
    assert first != second
    assert crypto.open_master_key(USERNAME, K_PMK, first) == k_master


@pytest.mark.parametrize("position", range(60))
def test_changed_master_key_fails(position):
    changed = bytearray(C_MASTER)
    changed[position] ^= 0x01
    with pytest.raises(crypto.CryptoError):
        crypto.open_master_key(USERNAME, K_PMK, bytes(changed))


def test_master_key_wrong_context_fails():
    with pytest.raises(crypto.CryptoError):
        crypto.open_master_key(USERNAME + "x", K_PMK, C_MASTER)
    with pytest.raises(crypto.CryptoError):
        crypto.open_master_key(USERNAME, K_PWK, C_MASTER)
    for wrong in (C_MASTER[:-1], C_MASTER + b"\0", b""):
        with pytest.raises(crypto.CryptoError):
            crypto.open_master_key(USERNAME, K_PMK, wrong)


# Data items


@pytest.mark.parametrize("vector", ANDROID["items"] + WEB["items"])
def test_open_upstream_item(vector):
    item = sealed(vector)
    assert crypto.open_item(USERNAME, kek(item.item_type), item).hex() == vector["data"]


@pytest.mark.parametrize("vector", WEB["items"])
def test_seal_item_matches_web_client(vector):
    rand = fixed(*(bytes.fromhex(vector[name]) for name in ("id", "dek", "iv_dek", "iv_data")))
    item = crypto.seal_item(
        USERNAME,
        kek(vector["type"]),
        vector["type"],
        bytes.fromhex(vector["data"]),
        vector["time_ms"],
        rand,
    )
    assert item == sealed(vector)


@pytest.mark.parametrize("vector", ANDROID["items"])
def test_seal_item_matches_android(vector):
    # FMD Android's random values cannot be fixed. The IVs are in its
    # ciphertext; the data key is taken out with the KEK from upstream's
    # own output, independent of open_item().
    expected = sealed(vector)
    key_part = expected.ciphertext[: crypto.SEALED_KEY_SIZE]
    data_part = expected.ciphertext[crypto.SEALED_KEY_SIZE :]
    suffix = (
        vector["type"].encode()
        + hashlib.sha256(USERNAME.encode()).digest()
        + expected.item_id
        + expected.time_ms.to_bytes(8, "big")
    )
    dek = AESGCM(bytes.fromhex(ANDROID[f"kek_{vector['type']}"])).decrypt(
        key_part[: crypto.IV_SIZE], key_part[crypto.IV_SIZE :], b"fmd_v2_dek_" + suffix
    )
    rand = fixed(expected.item_id, dek, key_part[: crypto.IV_SIZE], data_part[: crypto.IV_SIZE])
    item = crypto.seal_item(
        USERNAME,
        kek(vector["type"]),
        vector["type"],
        bytes.fromhex(vector["data"]),
        vector["time_ms"],
        rand,
    )
    assert item == expected


@pytest.mark.parametrize("item_type", crypto.ITEM_TYPES)
@pytest.mark.parametrize("data", [b"", b"locate", bytes(range(256)) * 40])
def test_item_round_trip(item_type, data):
    first = crypto.seal_item(USERNAME, kek(item_type), item_type, data, 1765800000000)
    second = crypto.seal_item(USERNAME, kek(item_type), item_type, data, 1765800000000)
    assert len(first.item_id) == 16
    assert len(first.ciphertext) == 60 + 12 + len(data) + 16
    assert first.item_id != second.item_id
    assert first.ciphertext != second.ciphertext
    assert crypto.open_item(USERNAME, kek(item_type), first) == data


ITEM = sealed(WEB["items"][0])


@pytest.mark.parametrize("position", range(len(ITEM.ciphertext)))
def test_changed_ciphertext_fails(position):
    changed = bytearray(ITEM.ciphertext)
    changed[position] ^= 0x80
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(USERNAME, kek("command"), replace(ITEM, ciphertext=bytes(changed)))


@pytest.mark.parametrize("length", [0, 1, 59, 60, 87, len(ITEM.ciphertext) - 1])
def test_cut_ciphertext_fails(length):
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(
            USERNAME, kek("command"), replace(ITEM, ciphertext=ITEM.ciphertext[:length])
        )


@pytest.mark.parametrize(
    "changed",
    [
        replace(ITEM, item_type="location"),
        replace(ITEM, item_type="text"),
        replace(ITEM, item_id=bytes(16)),
        replace(ITEM, item_id=ITEM.item_id[:15]),
        replace(ITEM, time_ms=ITEM.time_ms + 1),
        replace(ITEM, time_ms=-1),
        replace(ITEM, time_ms=2**63),
        replace(ITEM, ciphertext=ITEM.ciphertext + b"\0"),
    ],
)
def test_relabelled_item_fails(changed):
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(USERNAME, kek("command"), changed)


def test_item_of_another_account_or_key_fails():
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(USERNAME + "x", kek("command"), ITEM)
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(USERNAME, kek("location"), ITEM)
    # A location key must not open a command relabelled as a location.
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(USERNAME, kek("location"), replace(ITEM, item_type="location"))


def test_swapped_parts_fail():
    other = sealed(WEB["items"][1])
    mixed = ITEM.ciphertext[:60] + other.ciphertext[60:]
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(USERNAME, kek("command"), replace(ITEM, ciphertext=mixed))


@pytest.mark.parametrize("size", [0, 16, 31, 33])
def test_authentic_data_key_of_wrong_size_fails(size):
    # Someone with the KEK seals a data key that is not 32 bytes long.
    suffix = (
        b"command"
        + hashlib.sha256(USERNAME.encode()).digest()
        + ITEM.item_id
        + ITEM.time_ms.to_bytes(8, "big")
    )
    iv = bytes(crypto.IV_SIZE)
    key_part = iv + AESGCM(kek("command")).encrypt(iv, bytes(size), b"fmd_v2_dek_" + suffix)
    data_part = ITEM.ciphertext[crypto.SEALED_KEY_SIZE :]
    with pytest.raises(crypto.CryptoError):
        crypto.open_item(USERNAME, kek("command"), replace(ITEM, ciphertext=key_part + data_part))


def test_text_that_is_not_unicode_is_refused():
    with pytest.raises(UnicodeEncodeError):
        crypto.password_key(USERNAME, "\ud800", SALT)


# Wrong use and what errors say


def test_wrong_sizes_are_refused():
    with pytest.raises(ValueError):
        crypto.password_key(USERNAME, PASSPHRASE, SALT[:8])
    with pytest.raises(ValueError):
        crypto.auth_key(USERNAME, K_PWK[:16])
    with pytest.raises(ValueError):
        crypto.item_key(USERNAME, K_MASTER, "text")
    with pytest.raises(ValueError):
        crypto.seal_master_key(USERNAME, K_PMK, K_MASTER[:16])
    with pytest.raises(ValueError):
        crypto.seal_item(USERNAME, kek("command")[:16], "command", b"x", 1)
    with pytest.raises(ValueError):
        crypto.seal_item(USERNAME, kek("command"), "command", b"x", -1)
    with pytest.raises(ValueError):
        crypto.seal_item(USERNAME, kek("command"), "sms", b"x", 1)
    with pytest.raises(ValueError):
        crypto.open_item(USERNAME, kek("command")[:16], ITEM)


def test_errors_carry_no_secrets():
    secret = "0123456789abcdef-secret"
    key = secret.encode().ljust(31, b"k")
    messages = []
    for call in (
        lambda: crypto.password_key(secret, secret, secret.encode()),
        lambda: crypto.auth_key(USERNAME, key),
        lambda: crypto.seal_master_key(USERNAME, K_PMK, key),
        lambda: crypto.fingerprint(key),
        lambda: crypto.item_key(USERNAME, K_MASTER, secret),
        lambda: crypto.seal_item(USERNAME, key, "command", secret.encode(), 1),
        lambda: crypto.open_master_key(USERNAME, K_PMK, key.ljust(60, b"k")),
        lambda: crypto.open_item(USERNAME, kek("command"), replace(ITEM, item_type=secret)),
        lambda: crypto.open_item(USERNAME, K_PMK, ITEM),
    ):
        with pytest.raises((ValueError, crypto.CryptoError)) as caught:
            call()
        assert caught.value.__cause__ is None
        messages.append(str(caught.value))
    for message in messages:
        assert secret not in message
        assert key.hex() not in message
        assert "secret" not in message
