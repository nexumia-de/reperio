"""The SMS alphabet (GSM 03.38): one other character would cut an SMS
from 160 characters to 70. Names of networks and devices come from
strangers and may hold anything, so they are written with it."""
import unicodedata

LIMIT = 160
_BASIC = frozenset(
    "@£$¥èéùìòÇ\nØøÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà")
_EXTENDED = frozenset("^{}\\[~]|€")  # each counts as two
_ALIKE = str.maketrans("‘’‚`´“”„–—", "'''''\"\"\"--")
_NAME_MAX = 32  # the longest name of a Wi-Fi network


def cost(text):
    """How much of LIMIT `text` takes."""
    return sum(2 if char in _EXTENDED else 1 for char in text)


def name(raw):
    """`raw` on one line, in the alphabet and not too long."""
    chars = []
    plain = unicodedata.normalize("NFC", raw).translate(_ALIKE)
    for char in " ".join(plain.split()):
        if unicodedata.category(char) in ("Cf", "Mn"):
            continue  # invisible, such as the joiners in an emoji
        if char not in _BASIC and char not in _EXTENDED:
            # é stays, ã becomes a, an emoji becomes ?.
            char = unicodedata.normalize("NFKD", char)[0]
        chars.append(char if char in _BASIC or char in _EXTENDED else "?")
    return "".join(chars)[:_NAME_MAX].rstrip()


def fit(head, names, tail=""):
    """`head`, as many of `names` as fit into one SMS, how many more
    there are, and `tail`."""
    names = [name(raw) for raw in names]
    for count in range(len(names), 0, -1):
        left = len(names) - count
        text = (head + ", ".join(names[:count])
                + (f" and {left} more" if left else "") + tail)
        if cost(text) <= LIMIT:
            return text
    return f"{head}{len(names)}{tail}"
