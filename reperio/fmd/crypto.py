# SPDX-FileCopyrightText: 2026 suitably
# SPDX-License-Identifier: GPL-3.0-or-later

"""FMD Server Protocol v2: key schedule and encryption of data items.

Pure functions on bytes: no I/O, no clock, no logging. Hex and Base64 for
the wire belong to the API client. The layouts are fixed by upstream and
described in docs/fmd-server-protocol.md; the sources named in the
comments are

- paper:   fmd-foss/server-protocol main.tex at c895a3a8
- android: fmd-foss/fmd-android at 39b8e003, below
           app/src/main/java/de/nulide/findmydevice/
- web:     fmd-foss/fmd-server at 294e4953, below web/src/lib/

Errors raised here never carry keys, passphrases or plaintext. A username
or passphrase that is not valid Unicode (a lone surrogate) makes Python
raise UnicodeEncodeError, whose `object` holds the text: callers must not
log or report that exception.
"""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# android utils/CypherUtils.java (ARGON2_*, AES_GCM_*), web crypto.ts; paper
# section "Passphrase hashing", table "Argon2id parameters for client-side
# hashing".
SALT_SIZE = 16
KEY_SIZE = 32
IV_SIZE = 12
TAG_SIZE = 16
_ARGON2_ITERATIONS = 1
_ARGON2_LANES = 4
_ARGON2_MEMORY_KIB = 131072

# android crypto/CryptoV2.kt (CLIENT_ITEM_ID_SIZE_BYTES), web cryptov2.ts.
ITEM_ID_SIZE = 16

# An AES-GCM output of a key: IV, 32 bytes, tag (android LongTermKeys.kt,
# the offset in decryptDataBlob).
SEALED_KEY_SIZE = IV_SIZE + KEY_SIZE + TAG_SIZE

# Context strings: android crypto/CryptoV2.kt, web cryptov2.ts (CTX_*).
# They are joined to what follows without a separator.
_CTX_PASSWORD = b"fmd_v2_password"
_CTX_AUTH = b"fmd_v2_auth"
_CTX_PREMASTER = b"fmd_v2_premaster"
_CTX_MASTER = b"fmd_v2_master"
_CTX_KEK = b"fmd_v2_kek_"
_CTX_DEK = b"fmd_v2_dek_"
_CTX_DATA = b"fmd_v2_data_"

# android crypto/DataBlob.kt (DataBlobType), web cryptov2.ts (DataBlobType).
ITEM_TYPES = ("command", "location", "picture")

# The time is a signed 64-bit integer upstream (Kotlin Long).
_MAX_TIME_MS = 2**63 - 1

Random = Callable[[int], bytes]


class CryptoError(Exception):
    """A value did not decrypt: wrong key, wrong context or changed bytes."""


@dataclass(frozen=True)
class SealedItem:
    """One encrypted command, location or picture as the server stores it."""

    item_type: str
    item_id: bytes
    time_ms: int
    ciphertext: bytes


def _check_size(name: str, value: bytes, size: int) -> None:
    if len(value) != size:
        raise ValueError(f"{name} must be {size} bytes")


def _username_hash(username: str) -> bytes:
    # hU = SHA-256(U), U as UTF-8 (android CryptoV2.kt, String.toHash).
    return hashlib.sha256(username.encode("utf-8")).digest()


def _hkdf(key: bytes, info: bytes) -> bytes:
    # HKDF-SHA256, no salt, 32 bytes (android CryptoV2.kt hkdfDerive, web
    # cryptov2.ts hkdfDeriveBits).
    _check_size("key", key, KEY_SIZE)
    return HKDF(algorithm=hashes.SHA256(), length=KEY_SIZE, salt=None, info=info).derive(key)


def _seal(key: bytes, plaintext: bytes, ad: bytes, iv: bytes) -> bytes:
    # IV || ciphertext || tag (android CypherUtils.java encryptWithAes).
    _check_size("key", key, KEY_SIZE)
    _check_size("IV", iv, IV_SIZE)
    return iv + AESGCM(key).encrypt(iv, plaintext, ad)


def _open(key: bytes, sealed: bytes, ad: bytes) -> bytes:
    _check_size("key", key, KEY_SIZE)
    if len(sealed) < IV_SIZE + TAG_SIZE:
        raise CryptoError("the value is too short to be decrypted")
    try:
        return AESGCM(key).decrypt(sealed[:IV_SIZE], sealed[IV_SIZE:], ad)
    except InvalidTag:
        raise CryptoError("the value could not be decrypted") from None


def new_salt(rand: Random = secrets.token_bytes) -> bytes:
    """A salt for a new account or a new passphrase."""
    return rand(SALT_SIZE)


def password_key(username: str, passphrase: str, salt: bytes) -> bytes:
    """K_pwk, the slow step: Argon2id over context, hU and passphrase.

    Takes 128 MiB of memory. The passphrase is used as its UTF-8 bytes,
    without Unicode normalisation, as upstream does (paper "Passphrase hashing",
    android CryptoV2.kt hashPassword, web crypto.ts hashPasswordForLoginV2).
    """
    _check_size("salt", salt, SALT_SIZE)
    kdf = Argon2id(
        salt=salt,
        length=KEY_SIZE,
        iterations=_ARGON2_ITERATIONS,
        lanes=_ARGON2_LANES,
        memory_cost=_ARGON2_MEMORY_KIB,
    )
    return kdf.derive(_CTX_PASSWORD + _username_hash(username) + passphrase.encode("utf-8"))


def auth_key(username: str, k_pwk: bytes) -> bytes:
    """K_auth, the only secret the server sees; it acts as the password."""
    return _hkdf(k_pwk, _CTX_AUTH + _username_hash(username))


def premaster_key(username: str, k_pwk: bytes) -> bytes:
    """K_pmk, which seals the master key."""
    return _hkdf(k_pwk, _CTX_PREMASTER + _username_hash(username))


def new_master_key(rand: Random = secrets.token_bytes) -> bytes:
    """K_master, made once at registration."""
    return rand(KEY_SIZE)


def seal_master_key(
    username: str, k_pmk: bytes, k_master: bytes, rand: Random = secrets.token_bytes
) -> bytes:
    """C_master, 60 bytes (android LongTermKeys.kt encryptMasterKey)."""
    _check_size("master key", k_master, KEY_SIZE)
    return _seal(k_pmk, k_master, _CTX_MASTER + _username_hash(username), rand(IV_SIZE))


def open_master_key(username: str, k_pmk: bytes, sealed: bytes) -> bytes:
    """K_master from C_master (android LongTermKeys.kt decryptMasterKey)."""
    if len(sealed) != SEALED_KEY_SIZE:
        raise CryptoError("the sealed master key has the wrong size")
    return _open(k_pmk, sealed, _CTX_MASTER + _username_hash(username))


def fingerprint(k_master: bytes) -> str:
    """What users compare between clients (android LongTermKeys.kt getFingerprint)."""
    _check_size("master key", k_master, KEY_SIZE)
    return hashlib.sha256(k_master).hexdigest()


def item_key(username: str, k_master: bytes, item_type: str) -> bytes:
    """K_type, the key encryption key of one item type (LongTermKeys.kt fromMasterKey)."""
    return _hkdf(k_master, _CTX_KEK + _type_label(item_type) + _username_hash(username))


def _type_label(item_type: str) -> bytes:
    if item_type not in ITEM_TYPES:
        raise ValueError("unknown item type")
    return item_type.encode("ascii")


def _ad_suffix(username: str, item_type: str, item_id: bytes, time_ms: int) -> bytes:
    # type || hU || id || t, t as 8 bytes big endian (android LongTermKeys.kt
    # encryptDataBlob, web cryptov2.ts encryptDataV2).
    _check_size("item id", item_id, ITEM_ID_SIZE)
    if not 0 <= time_ms <= _MAX_TIME_MS:
        raise ValueError("the time must fit a signed 64-bit integer and not be negative")
    return _type_label(item_type) + _username_hash(username) + item_id + time_ms.to_bytes(8, "big")


def seal_item(
    username: str,
    kek: bytes,
    item_type: str,
    data: bytes,
    time_ms: int,
    rand: Random = secrets.token_bytes,
) -> SealedItem:
    """Encrypt one item under a fresh id and a fresh data key.

    `kek` is `item_key()` for the same type; `time_ms` is the sender's
    clock in Unix milliseconds. Draws from `rand` in the order id, data
    key, IV of the data key, IV of the data.
    """
    item_id = rand(ITEM_ID_SIZE)
    suffix = _ad_suffix(username, item_type, item_id, time_ms)
    dek = rand(KEY_SIZE)
    sealed_dek = _seal(kek, dek, _CTX_DEK + suffix, rand(IV_SIZE))
    sealed_data = _seal(dek, data, _CTX_DATA + suffix, rand(IV_SIZE))
    return SealedItem(item_type, item_id, time_ms, sealed_dek + sealed_data)


def open_item(username: str, kek: bytes, item: SealedItem) -> bytes:
    """Decrypt one item; `CryptoError` if anything about it was changed.

    Type, account, id and time are authenticated. Whether the time is
    newer than the last accepted command is the caller's check.
    """
    if len(item.item_id) != ITEM_ID_SIZE or not 0 <= item.time_ms <= _MAX_TIME_MS:
        raise CryptoError("the item has an id or a time that cannot be valid")
    if item.item_type not in ITEM_TYPES:
        raise CryptoError("the item has an unknown type")
    suffix = _ad_suffix(username, item.item_type, item.item_id, item.time_ms)
    dek = _open(kek, item.ciphertext[:SEALED_KEY_SIZE], _CTX_DEK + suffix)
    if len(dek) != KEY_SIZE:
        # Authentic but not a key: only a holder of the KEK can make this.
        raise CryptoError("the item holds a data key of the wrong size")
    return _open(dek, item.ciphertext[SEALED_KEY_SIZE:], _CTX_DATA + suffix)
