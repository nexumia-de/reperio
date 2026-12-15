import pytest

from reperio.device.parser import Command, ParseError, UnknownCommand, parse


@pytest.mark.parametrize("line,expected", [
    ("locate", Command("locate", ())),
    ("locate gps", Command("locate", ("gps",))),
    ("  LOCATE   fused ", Command("locate", ("fused",))),
    ("ring", Command("ring", ())),
    ("ring long", Command("ring", ("long",))),
    ("ring 30", Command("ring", ("30",))),
    ("lock", Command("lock", ())),
    ("lock Please call  me", Command("lock", ("Please call  me",))),
    ("camera front flash", Command("camera", ("front", "flash"))),
    ("camera", Command("camera", ())),
    ("delete secret dryrun", Command("delete", ("secret", "dryrun"))),
    ("gps on", Command("gps", ("on",))),
    ("ringermode silent", Command("ringermode", ("silent",))),
    ("help", Command("help", ())),
])
def test_valid(line, expected):
    assert parse(line) == expected


@pytest.mark.parametrize("line", ["reboot", "fmd locate", "rm -rf /"])
def test_unknown(line):
    with pytest.raises(UnknownCommand):
        parse(line)


@pytest.mark.parametrize("line", [
    "", "   ", "locate sideways", "locate gps all", "ring soon", "ring long 3",
    "camera front back", "camera flash flash", "camera up", "gps maybe",
    "stats now", "delete a b", "ringermode loud",
])
def test_malformed(line):
    with pytest.raises(ParseError):
        parse(line)
