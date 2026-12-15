"""Command line to command name and arguments (docs/fmd-commands.md).

Over FMD Server the line has no keyword and no password, so it is
`<command> <options>`. The SMS transport will later strip
`<keyword> <password>` before calling `parse`; that is not built here.
"""
from dataclasses import dataclass


class ParseError(ValueError):
    """The line is not a valid command."""


class UnknownCommand(ParseError):
    """The command name is not one FMD defines."""


@dataclass(frozen=True)
class Command:
    name: str
    args: tuple = ()


_ON_OFF = {"on", "off"}

# name -> allowed words per argument position; all are optional.
_CHOICES = {
    "locate": ({"last", "all", "cell", "fused", "gps"},),
    "gps": (_ON_OFF,),
    "bluetooth": (_ON_OFF,),
    "nodisturb": (_ON_OFF,),
    "ringermode": ({"normal", "vibrate", "silent"},),
    "stats": (),
    "bluetoothscan": (),
    "flash": (),
    "help": (),
}
_KNOWN = set(_CHOICES) | {"ring", "lock", "camera", "delete"}


def _check_choices(name: str, args: tuple) -> None:
    allowed = _CHOICES[name]
    if len(args) > len(allowed):
        raise ParseError(f"{name}: too many arguments")
    for arg, choices in zip(args, allowed):
        if arg not in choices:
            raise ParseError(f"{name}: unexpected option {arg!r}")


def parse(line: str) -> Command:
    """Parse one command line; raise ParseError or UnknownCommand."""
    stripped = line.strip()
    if not stripped:
        raise ParseError("empty command")
    head, _, rest = stripped.partition(" ")
    name = head.lower()
    rest = rest.strip()
    if name not in _KNOWN:
        raise UnknownCommand(name)
    words = tuple(rest.split())
    if name == "lock":
        # The message is free text and may contain spaces.
        return Command(name, (rest,) if rest else ())
    if name == "ring":
        if len(words) > 1 or (
            words and words[0] != "long" and not words[0].isdigit()
        ):
            raise ParseError("ring: expected [long] or a number of seconds")
        return Command(name, words)
    if name == "camera":
        sides = [w for w in words if w in ("front", "back")]
        flash = [w for w in words if w == "flash"]
        if len(sides) + len(flash) != len(words) or len(sides) > 1 or len(flash) > 1:
            raise ParseError("camera: expected [front|back] [flash]")
        return Command(name, words)
    if name == "delete":
        if len(words) > 2 or (len(words) == 2 and words[1] != "dryrun"):
            raise ParseError("delete: expected <password> [dryrun]")
        return Command(name, words)
    _check_choices(name, words)
    return Command(name, words)
