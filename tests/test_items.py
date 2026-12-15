import base64
import json

import pytest

from reperio.fmd import items


def test_location_field_names_and_round_trip():
    loc = items.Location(
        lat=52.5, lon=13.4, provider="gps", bat=87, date=1765800000000,
        accuracy=4.5, altitude=34.0, heading=120.0, speed=1.5,
    )
    raw = loc.to_json()
    assert set(json.loads(raw)) == {
        "lat", "lon", "accuracy", "altitude", "heading", "speed",
        "provider", "bat", "date", "time",
    }
    assert items.Location.from_json(raw) == loc


def test_location_optional_fields_omitted():
    loc = items.Location(lat=1.0, lon=2.0, provider="fused", bat=5, date=1)
    assert set(json.loads(loc.to_json())) == {"lat", "lon", "provider", "bat", "date", "time"}
    assert items.Location.from_json(loc.to_json()) == loc


def test_location_parses_upstream_style_json_with_extras():
    raw = b'{"lat":1,"lon":2,"provider":"cell","bat":50,"date":99,"x":1}'
    loc = items.Location.from_json(raw)
    assert (loc.lat, loc.bat, loc.date, loc.accuracy) == (1, 50, 99, None)


@pytest.mark.parametrize("raw", [
    b"not json", b"\xff", b"[]", b'{"lon":1,"provider":"gps","bat":1,"date":1}',
    b'{"lat":"1","lon":1,"provider":"gps","bat":1,"date":1}',
    b'{"lat":true,"lon":1,"provider":"gps","bat":1,"date":1}',
    b'{"lat":1,"lon":1,"provider":3,"bat":1,"date":1}',
    b'{"lat":1,"lon":1,"provider":"gps","bat":1.5,"date":1}',
    b'{"lat":1,"lon":1,"provider":"gps","bat":1,"date":1,"speed":"x"}',
])
def test_location_rejects_malformed(raw):
    with pytest.raises(items.ItemError):
        items.Location.from_json(raw)


def test_picture_field_names_and_round_trip():
    pic = items.Picture(b"\x00\xffJPEG", "image/jpeg")
    data = json.loads(pic.to_json())
    assert data == {"raw64": base64.b64encode(b"\x00\xffJPEG").decode(),
                    "mimeType": "image/jpeg"}
    assert items.Picture.from_json(pic.to_json()) == pic


@pytest.mark.parametrize("raw", [
    b"{}", b'{"raw64":"!!","mimeType":"image/png"}', b'{"raw64":"AA==","mimeType":1}',
])
def test_picture_rejects_malformed(raw):
    with pytest.raises(items.ItemError):
        items.Picture.from_json(raw)


def test_command_round_trip():
    assert items.parse_command(items.build_command("lock Call me ü")) == "lock Call me ü"


@pytest.mark.parametrize("bad", ["", "   "])
def test_command_rejects_empty(bad):
    with pytest.raises(items.ItemError):
        items.build_command(bad)
    with pytest.raises(items.ItemError):
        items.parse_command(bad.encode())


def test_command_rejects_non_utf8():
    with pytest.raises(items.ItemError):
        items.parse_command(b"\xff\xfe")


def test_location_time_string():
    loc = items.Location(lat=1.0, lon=2.0, provider="gps", bat=5,
                         date=1765800000000)
    assert json.loads(loc.to_json())["time"] == "Mon Dec 15 12:00:00 UTC 2025"
    with_time = b'{"lat":1,"lon":2,"provider":"gps","bat":5,"date":1,"time":"x"}'
    assert items.Location.from_json(with_time).date == 1
