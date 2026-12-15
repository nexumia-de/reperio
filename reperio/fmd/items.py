"""Plaintext of FMD data items: location JSON, picture JSON, command text.

Pure functions and dataclasses; no crypto and no network. Formats and
the upstream sources are in docs/fmd-commands.md. Field names are the
serialised ones, not the Kotlin property names.
"""
import base64
import binascii
import json
from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Optional

_OPTIONAL_LOCATION_FIELDS = ("accuracy", "altitude", "heading", "speed")


_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def java_date_string(millis: int) -> str:
    """`time` field: Java's Date.toString() shape, always in UTC."""
    t = datetime.fromtimestamp(millis / 1000, timezone.utc)
    return (f"{_DAYS[t.weekday()]} {_MONTHS[t.month - 1]} {t.day:02d} "
            f"{t:%H:%M:%S} UTC {t.year}")


class ItemError(ValueError):
    """The plaintext is not a valid item."""


def _number(data: dict, key: str, required: bool):
    if key not in data or data[key] is None:
        if required:
            raise ItemError(f"missing field {key!r}")
        return None
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ItemError(f"field {key!r} is not a number")
    return value


def _integer(data: dict, key: str):
    value = _number(data, key, True)
    if isinstance(value, float):
        if not value.is_integer():
            raise ItemError(f"field {key!r} is not an integer")
        value = int(value)
    return value


def _load_object(plaintext: bytes) -> dict:
    try:
        data = json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as err:
        raise ItemError("not UTF-8 JSON") from err
    if not isinstance(data, dict):
        raise ItemError("not a JSON object")
    return data


@dataclass(frozen=True)
class Location:
    """One fix. `bat` is percent, `date` Unix milliseconds. The string
    `time` is derived from `date` on output and ignored on input."""

    lat: float
    lon: float
    provider: str
    bat: int
    date: int
    accuracy: Optional[float] = None  # metres
    altitude: Optional[float] = None  # metres above sea level
    heading: Optional[float] = None  # degrees, 0 to 360
    speed: Optional[float] = None  # m/s

    def to_json(self) -> bytes:
        data = {
            "lat": self.lat,
            "lon": self.lon,
            "provider": self.provider,
            "bat": self.bat,
            "date": self.date,
            "time": java_date_string(self.date),
        }
        for key in _OPTIONAL_LOCATION_FIELDS:
            value = getattr(self, key)
            if value is not None:
                data[key] = value
        return json.dumps(data, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_json(cls, plaintext: bytes) -> "Location":
        data = _load_object(plaintext)
        provider = data.get("provider")
        if not isinstance(provider, str):
            raise ItemError("field 'provider' is not a string")
        return cls(
            lat=_number(data, "lat", True),
            lon=_number(data, "lon", True),
            provider=provider,
            bat=_integer(data, "bat"),
            date=_integer(data, "date"),
            **{k: _number(data, k, False) for k in _OPTIONAL_LOCATION_FIELDS},
        )


@dataclass(frozen=True)
class Picture:
    """An image: raw bytes and its MIME type."""

    image: bytes
    mime_type: str

    def to_json(self) -> bytes:
        data = {
            "raw64": base64.b64encode(self.image).decode("ascii"),
            "mimeType": self.mime_type,
        }
        return json.dumps(data, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_json(cls, plaintext: bytes) -> "Picture":
        data = _load_object(plaintext)
        raw64, mime = data.get("raw64"), data.get("mimeType")
        if not isinstance(raw64, str) or not isinstance(mime, str):
            raise ItemError("'raw64' and 'mimeType' must be strings")
        try:
            image = base64.b64decode(raw64, validate=True)
        except (binascii.Error, ValueError) as err:
            raise ItemError("'raw64' is not Base64") from err
        return cls(image, mime)


def build_command(text: str) -> bytes:
    """Plaintext of a `command` item: the command line without keyword."""
    if not text.strip():
        raise ItemError("empty command")
    return text.encode("utf-8")


def parse_command(plaintext: bytes) -> str:
    """The command line of a downloaded `command` item."""
    try:
        text = plaintext.decode("utf-8")
    except UnicodeDecodeError as err:
        raise ItemError("command is not UTF-8") from err
    if not text.strip():
        raise ItemError("empty command")
    return text
