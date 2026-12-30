"""Who may send commands by SMS, as FMD Android's transports/
SmsTransport.kt isAllowed (fmd-android 39b8e003): the numbers on the
allowlist, and any number that sent the password, for 10 minutes from
then on (database/TempPhoneNumber.kt). That temporary list is in memory
only; after a restart the password is sent again.

Numbers and the password are the user's: nothing here logs them."""
import base64
import hashlib
import hmac
import os
import re
import threading
import time
from dataclasses import dataclass

from reperio.device import parser

TEMPORARY_SECONDS = 10 * 60
MIN_PASSWORD = 6

_NUMBER = re.compile(r"\+?[0-9]{7,15}\Z")
# A national number shorter than this is not compared with an
# international one by its end.
_MIN_NATIONAL = 9
# Country codes of one or two digits; all others have three (ITU-T E.164).
_SHORT_CODE = re.compile(
    r"\+(1|7|2[07]|3[0-469]|4[013-9]|5[1-8]|6[0-6]|8[1246]|9[0-58])")
# Where numbers begin with 0 also after the country code (Italy, San
# Marino, Ivory Coast, Burkina Faso, Benin, Congo, Tajikistan): the
# patterns of libphonenumber 9.0.46, docs/fmd-commands.md.
_ZERO_BELONGS = {"39", "378", "225", "226", "229", "242", "992"}
# Hungary dials 06 within the country, all others that dial a 0 only 0.
_HUNGARY = "36"
# Printable ASCII without the space and the double quote, which split
# and group the words of a command.
_PASSWORD = re.compile(r"[!#-~]*\Z")
_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}


# Numbers

def normalize(number):
    """The number without the ways to write it: "0049 (0)171/234-567"
    becomes "+49171234567". None for what is no phone number, such as
    the names and short codes services send from."""
    text = re.sub(r"[\s\-/.\u2010-\u2015\u2060\u202a-\u202e]", "",
                  number or "")
    if text.startswith(("+", "00")) and not text.startswith(
            ("+(0)", "00(0)")):  # there the country code is missing
        text = text.replace("(0)", "", 1)
    text = text.replace("(", "").replace(")", "")
    if text.startswith("00"):
        text = "+" + text[2:]
    return text if _NUMBER.match(text) else None


def normalize_allowed(number):
    """As normalize(), but None without a country code: only that way a
    number is the same in every network. No country code begins with 0."""
    text = normalize(number)
    return (text if text and text.startswith("+") and not no_country(text)
            else None)


def no_country(number):
    """Whether the normalized `number` has a 0 where its country code
    should begin."""
    return number.startswith("+0")


def trunk_zero(allowed):
    """(country code, 0, number without the 0) when the number `allowed`
    has a 0 after its country code that is only dialed within the
    country, such as +49 0171…: no sender given with its country code
    matches it. The 0 is "06" in Hungary. Otherwise None."""
    short = _SHORT_CODE.match(allowed)
    code = short.group(1) if short else allowed[1:4]
    rest = allowed[1 + len(code):]
    if not rest.startswith("0") or code in _ZERO_BELONGS:
        return None
    zero, rest = "0", rest.lstrip("0")
    if code == _HUNGARY and rest.startswith("6"):
        zero, rest = "06", rest[1:]
    without = normalize_allowed(f"+{code}{rest}")
    return (code, zero, without) if without else None


def same_number(allowed, sender):
    """Whether the normalized `sender` is the number `allowed` (with
    country code). A network may give a domestic sender without the
    country code; its number is then the end of the allowed one."""
    if sender.startswith("+"):
        return sender == allowed
    national = sender.lstrip("0")
    return len(national) >= _MIN_NATIONAL and allowed.endswith(national)


# The password

def password_problem(password):
    """Why `password` cannot be one, a sentence for the user, or ""."""
    if not _PASSWORD.match(password):
        return ("Use only the letters a–z and A–Z, digits and signs, "
                "without spaces and quotes")
    if len(password) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters"
    # The parser would take it for the command.
    if password.lower() in parser.NAMES:
        return "This is the name of a command, use another password"
    return ""


def hash_password(password, salt=None):
    """What is stored: a salted scrypt hash, "scrypt$<salt>$<hash>"."""
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return "$".join(("scrypt", base64.b64encode(salt).decode("ascii"),
                     base64.b64encode(digest).decode("ascii")))


def password_matches(password, stored):
    try:
        kind, salt, _digest = stored.split("$")
        salt = base64.b64decode(salt, validate=True)
        given = hash_password(password, salt)
    except ValueError:  # damaged, or text that has no UTF-8
        return False
    return kind == "scrypt" and bool(salt) and hmac.compare_digest(
        given.encode("ascii"), stored.encode("utf-8"))


# The decision

@dataclass(frozen=True)
class Grant:
    """`recipient` is the number the answers go to; `new` when the
    password was accepted just now."""
    recipient: str
    new: bool = False


def _boottime():
    # Goes on during suspend, unlike time.monotonic().
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class Access:
    """`numbers` as normalize_allowed() gives them, `password` as
    hash_password() does or "". update() may be called from another
    thread than check()."""

    def __init__(self, numbers=(), password="", clock=_boottime):
        self._clock = clock
        self._lock = threading.Lock()
        self._numbers = tuple(numbers)
        self._password = password
        self._temporary = {}  # number -> end of its access

    def update(self, numbers, password):
        """Another password ends the access the old one gave."""
        with self._lock:
            self._numbers = tuple(numbers)
            if password != self._password:
                self._temporary.clear()
            self._password = password

    def check(self, sender, password=None):
        """A Grant, or None: not allowed."""
        number = normalize(sender)
        if number is None:
            return None  # nobody an answer could be sent to
        with self._lock:
            for allowed in self._numbers:
                if same_number(allowed, number):
                    # The entry, not the sender as the network gave it:
                    # an answer never goes to a number nobody entered.
                    return Grant(allowed)
            now = self._clock()
            self._temporary = {n: end for n, end in self._temporary.items()
                               if end > now}
            if number in self._temporary:
                return Grant(number)
            if password and self._password and password_matches(
                    password, self._password):
                self._temporary[number] = now + TEMPORARY_SECONDS
                return Grant(number, new=True)
        return None
