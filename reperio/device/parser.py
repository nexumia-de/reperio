"""Command line to command name and arguments (docs/fmd-commands.md).

Over FMD Server the line has no keyword and no password, so it is
`<command> <options>`. The SMS transport will later strip
`<keyword> <password>` before calling `parse`; that is not built here.
"""
import re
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
    "gps": (_ON_OFF,),
    "bluetooth": (_ON_OFF,),
    "nodisturb": (_ON_OFF,),
    "ringermode": ({"normal", "vibrate", "silent"},),
    "stats": (),
    "bluetoothscan": (),
    "flash": (),
    "help": (),
}
_KNOWN = set(_CHOICES) | {"locate", "ring", "lock", "camera", "delete"}
# Every command name `parse` accepts.
NAMES = frozenset(_KNOWN)


def tokenize(line: str) -> tuple:
    """Split on spaces; double quotes group words (docs/fmd-commands.md).

    Same behaviour as upstream's `splitBySpaceWithQuotes`: a space inside
    quotes does not split, then each token is stripped of whitespace and
    of leading and trailing quotes, and blank tokens are dropped.
    """
    tokens, current, in_quote = [], [], False
    for char in line:
        if char == '"':
            in_quote = not in_quote
            current.append(char)
        elif char == " " and not in_quote:
            tokens.append("".join(current))
            current = []
        else:
            current.append(char)
    tokens.append("".join(current))
    cleaned = (t.strip().strip('"') for t in tokens)
    return tuple(t for t in cleaned if t.strip())


_PROVIDERS = {"last", "all", "cell", "fused", "gps"}
_ACC = re.compile(r"acc=(-?\d+)\Z")


def _locate_args(words: tuple) -> tuple:
    """Providers and `acc=<int>`; unknown words are ignored as upstream."""
    args = [w for w in words if w in _PROVIDERS]
    for word in words:
        if _ACC.match(word):  # upstream: first acc= word; bad number = none
            args.append(word)
            break
        if word.startswith("acc="):
            break
    return tuple(args)


def _check_choices(name: str, args: tuple) -> None:
    allowed = _CHOICES[name]
    if len(args) > len(allowed):
        raise ParseError(f"{name}: too many arguments")
    for arg, choices in zip(args, allowed):
        if arg not in choices:
            raise ParseError(f"{name}: unexpected option {arg!r}")


def parse(line: str) -> Command:
    """Parse one command line; raise ParseError or UnknownCommand."""
    words = tokenize(line)
    if not words:
        raise ParseError("empty command")
    name = words[0].lower()
    words = words[1:]
    if name not in _KNOWN:
        raise UnknownCommand(name)
    if name == "lock":
        # Upstream joins the tokens with one space.
        return Command(name, (" ".join(words),) if words else ())
    if name == "locate":
        return Command(name, _locate_args(words))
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
