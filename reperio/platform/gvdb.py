"""Read one value from a GVDB file, the format of the user's dconf
database (`~/.config/dconf/user`). dconf has no D-Bus method to read,
and GSettings inside the Flatpak reads the app's own keyfile, so the
file is read directly (`--filesystem=xdg-config/dconf:ro`).

Layout after GLib's gvdb-format.h (little-endian, as dconf writes it
on aarch64 and x86_64): a 24-byte header ("GVariant", version, options,
root pointer), then the root hash table: two counts, the bloom filter,
the buckets and 24-byte items. Each item names its parent item, so a
key is the chain of parents' names plus its own; a value of type `v`
points to a serialised GVariant of type `v`. No GTK."""
import struct

from gi.repository import GLib

SIGNATURE = b"GVariant"
_HEADER = struct.Struct("<8sIIII")
_HASH_HEADER = struct.Struct("<II")
_ITEM = struct.Struct("<IIIHccII")
_NO_PARENT = 0xFFFFFFFF
_BLOOM_MASK = (1 << 27) - 1


def read(data, key):
    """The unpacked value of `key` in the GVDB bytes `data`, or None
    when the key is not set. ValueError when the data is no GVDB."""
    if len(data) < _HEADER.size:
        raise ValueError("too short for a GVDB header")
    signature, _version, _options, start, end = _HEADER.unpack_from(data)
    if signature != SIGNATURE or end > len(data) or start > end:
        raise ValueError("not a little-endian GVDB file")
    items = _items(data, start, end)
    for item in items:
        if item[4] == b"v" and _name(data, items, item) == key:
            return _value(data, item)
    return None


def _items(data, start, end):
    if end - start < _HASH_HEADER.size:
        return []
    bloom_words, buckets = _HASH_HEADER.unpack_from(data, start)
    first = start + _HASH_HEADER.size + 4 * ((bloom_words & _BLOOM_MASK)
                                             + buckets)
    count = max(0, (end - first) // _ITEM.size)
    return [_ITEM.unpack_from(data, first + i * _ITEM.size)
            for i in range(count)]


def _name(data, items, item, depth=0):
    _hash, parent, key_start, key_size = item[:4]
    own = data[key_start:key_start + key_size].decode("utf-8", "replace")
    if parent == _NO_PARENT or depth > 64:
        return own
    if parent >= len(items):
        raise ValueError("GVDB item with a parent out of range")
    return _name(data, items, items[parent], depth + 1) + own


def _value(data, item):
    start, end = item[6], item[7]
    if start > end or end > len(data):
        raise ValueError("GVDB value out of range")
    variant = GLib.Variant.new_from_bytes(
        GLib.VariantType.new("v"), GLib.Bytes.new(data[start:end]), False)
    return variant.get_variant().unpack()
