import pytest

from reperio.device.parser import Command, ParseError, UnknownCommand, parse, tokenize


@pytest.mark.parametrize("line,expected", [
    ("locate", Command("locate", ())),
    ("locate gps", Command("locate", ("gps",))),
    ("  LOCATE   fused ", Command("locate", ("fused",))),
    ("ring", Command("ring", ())),
    ("ring long", Command("ring", ("long",))),
    ("ring 30", Command("ring", ("30",))),
    ("lock", Command("lock", ())),
    ("lock Please call  me", Command("lock", ("Please call me",))),
    ("camera front flash", Command("camera", ("front", "flash"))),
    ("camera", Command("camera", ())),
    ("delete secret dryrun", Command("delete", ("secret", "dryrun"))),
    ("gps on", Command("gps", ("on",))),
    ("ringermode silent", Command("ringermode", ("silent",))),
    ("help", Command("help", ())),
    ("locate gps cell", Command("locate", ("gps", "cell"))),
    ("locate acc=50", Command("locate", ("acc=50",))),
    ("locate gps acc=50 sideways", Command("locate", ("gps", "acc=50"))),
    ("locate sideways", Command("locate", ())),
    ("locate acc=x gps", Command("locate", ("gps",))),
    ('delete "my pass"', Command("delete", ("my pass",))),
    ('delete "my pass" dryrun', Command("delete", ("my pass", "dryrun"))),
    ('lock  a   b', Command("lock", ("a b",))),
    ('lock "Call  me" now', Command("lock", ("Call  me now",))),
])
def test_valid(line, expected):
    assert parse(line) == expected


@pytest.mark.parametrize("line", ["reboot", "fmd locate", "rm -rf /"])
def test_unknown(line):
    with pytest.raises(UnknownCommand):
        parse(line)


@pytest.mark.parametrize("line", [
    "", "   ", "ring soon", "ring long 3",
    "camera front back", "camera flash flash", "camera up", "gps maybe",
    "stats now", "delete a b", "ringermode loud",
])
def test_malformed(line):
    with pytest.raises(ParseError):
        parse(line)


@pytest.mark.parametrize("line,expected", [
    ("a  b   c", ("a", "b", "c")),
    ('"a b" c', ("a b", "c")),
    ('"a b', ("a b",)),
    ('x "" y', ("x", "y")),
    ("   ", ()),
])
def test_tokenize(line, expected):
    assert tokenize(line) == expected
