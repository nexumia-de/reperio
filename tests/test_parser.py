import pytest

from reperio.device.parser import (
    NAMES,
    Command,
    HelpLoop,
    ParseError,
    parse,
    tokenize,
)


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
    ("locate acc=+50", Command("locate", ("acc=50",))),
    ("locate acc=-5", Command("locate", ("acc=-5",))),
    ("locate acc=2147483647", Command("locate", ("acc=2147483647",))),
    ("locate acc=2147483648 gps", Command("locate", ("gps",))),
    ("locate acc=-2147483648", Command("locate", ("acc=-2147483648",))),
    ("locate acc=-2147483649", Command("locate", ())),
    ("locate acc=" + "9" * 5000, Command("locate", ())),
    ("locate acc=+", Command("locate", ())),
    ("locate acc=x acc=50", Command("locate", ())),
    ('delete "my pass"', Command("delete", ("my pass",))),
    ('delete "my pass" dryrun', Command("delete", ("my pass", "dryrun"))),
    ('lock  a   b', Command("lock", ("a b",))),
    ('lock "Call  me" now', Command("lock", ("Call  me now",))),
])
def test_valid(line, expected):
    assert parse(line) == expected


@pytest.mark.parametrize("line,expected", [
    ("1234 locate gps", Command("locate", ("gps",), "1234")),
    ("MyPin LOCATE", Command("locate", (), "MyPin")),
    ('"my pin" ring long', Command("ring", ("long",), "my pin")),
    ("1234 lock Call  me", Command("lock", ("Call me",), "1234")),
    ("1234 delete secret dryrun",
     Command("delete", ("secret", "dryrun"), "1234")),
    # No or no known command after the PIN: help, without arguments.
    ("1234", Command("help", (), "1234")),
    ("1234 reboot now", Command("help", (), "1234")),
    ("1234 5678 locate", Command("help", (), "1234")),
])
def test_pin(line, expected):
    assert parse(line) == expected


def test_a_command_name_is_never_the_pin():
    assert parse("ring 1234") == Command("ring", ("1234",), None)


def test_the_pin_is_in_no_repr_and_no_error():
    assert "s3cret" not in repr(parse("s3cret locate"))
    with pytest.raises(ParseError) as error:
        parse("s3cret gps maybe")
    assert "s3cret" not in str(error.value)


@pytest.mark.parametrize("line", [
    "locate gps ring",
    "1234 locate gps ring",
    "help: locate, lock, stats",
    "ringermode silent help",               # holds "ring" as well
    "spring locate gps",                    # so does this PIN
    "lock Please ring me or locate it",
    " ".join(sorted(NAMES)),
])
def test_help_loop(line):
    with pytest.raises(HelpLoop):
        parse(line)


@pytest.mark.parametrize("line,name", [
    ("locate gps", "locate"),
    ("bluetoothscan", "bluetoothscan"),
    ("1234 camera flash", "camera"),
    ("lock RING me, LOCATE it", "lock"),    # upstream compares case
])
def test_two_command_names_are_no_help_loop(line, name):
    assert parse(line).name == name


def test_no_help_loop_where_answers_are_not_text():
    line = "lock Please ring me or locate it"
    assert parse(line, text_answers=False) == Command(
        "lock", ("Please ring me or locate it",))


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
