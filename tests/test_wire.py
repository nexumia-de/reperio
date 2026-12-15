"""fmd/wire.py: encrypted items as API objects."""
import pytest

from reperio.fmd import crypto, wire

ITEM = crypto.SealedItem("command", bytes(range(16)), 1765800000000,
                         b"\x00\xff\x00" * 30)


def test_round_trip_and_wire_shape():
    entry = wire.to_wire(ITEM)
    assert entry == {
        "clientItemIdHex": "000102030405060708090a0b0c0d0e0f",
        "unixMillis": 1765800000000,
        "ciphertext64": "AP8A" * 30,
    }
    assert wire.from_wire("command", entry) == ITEM
    upper = {**entry, "clientItemIdHex": entry["clientItemIdHex"].upper()}
    assert wire.from_wire("command", upper) == ITEM


@pytest.mark.parametrize("change", [
    {"clientItemIdHex": "00"},
    {"clientItemIdHex": "0g" * 16},
    {"clientItemIdHex": " " + "00" * 15 + " "},
    {"clientItemIdHex": None},
    {"unixMillis": "1"},
    {"unixMillis": 1.5},
    {"unixMillis": True},
    {"ciphertext64": "AP8A\nAP8A"},
    {"ciphertext64": "AP8"},
    {"ciphertext64": 5},
])
def test_rejects(change):
    with pytest.raises(wire.WireError):
        wire.from_wire("command", {**wire.to_wire(ITEM), **change})


def test_rejects_non_objects():
    with pytest.raises(wire.WireError):
        wire.from_wire("command", ["x"])
