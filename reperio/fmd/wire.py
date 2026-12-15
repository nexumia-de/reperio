"""An encrypted item between crypto.SealedItem and the JSON object of
the REST API (docs/fmd-server-api.md, "Bodies": clientItemIdHex,
unixMillis, ciphertext64). Pure functions; no crypto, no network.

Sources named in the comments:
- server:  fmd-foss/fmd-server at 294e4953
- android: fmd-foss/fmd-android at 39b8e003, below
           app/src/main/java/de/nulide/findmydevice/
"""
import base64
import binascii
import re

from reperio.fmd import crypto

ID = "clientItemIdHex"
TIME = "unixMillis"
CIPHERTEXT = "ciphertext64"

# 16 bytes as hex. Both upstream clients write lower case (android
# net/FmdServerApiV2Repository.kt sendData: toHexString(); server
# web/src/lib/cryptov2.ts encryptDataV2: toHex()); the server's
# hex.DecodeString (user/user_repository.go AddDataV2) reads both cases.
_ID_HEX = re.compile(r"[0-9a-fA-F]{%d}" % (2 * crypto.ITEM_ID_SIZE))


class WireError(ValueError):
    """The object from the server is not an encrypted item. The message
    never holds its content."""


def to_wire(item):
    """The JSON object of a crypto.SealedItem for POST /data/{type}."""
    return {
        ID: item.item_id.hex(),
        TIME: item.time_ms,
        # Standard alphabet with padding, no line breaks (android
        # utils/Utils.kt encodeBase64).
        CIPHERTEXT: base64.b64encode(item.ciphertext).decode("ascii"),
    }


def from_wire(item_type, entry):
    """One entry of GET /data/{type} as crypto.SealedItem. Nothing is
    authenticated yet: crypto.open_item() does that."""
    if not isinstance(entry, dict):
        raise WireError("not an object")
    item_id, time_ms, text = entry.get(ID), entry.get(TIME), entry.get(CIPHERTEXT)
    if not isinstance(item_id, str) or not _ID_HEX.fullmatch(item_id):
        raise WireError("bad item id")
    if isinstance(time_ms, bool) or not isinstance(time_ms, int):
        raise WireError("bad time")
    if not isinstance(text, str):
        raise WireError("bad ciphertext")
    try:
        ciphertext = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise WireError("bad ciphertext") from None
    return crypto.SealedItem(item_type, bytes.fromhex(item_id), time_ms,
                             ciphertext)
