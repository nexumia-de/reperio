"""Command line to command name and arguments (docs/fmd-commands.md).

The line is `[<pin>] <command> <options>`, without FMD's keyword: over
FMD Server there is none, the SMS transport will strip it. Whoever
calls `parse` decides what the PIN allows; it is a secret and appears
in no error and no repr. Mirrors upstream's `commands/CommandParser.kt`
(fmd-android 39b8e003).
"""
import re
from dataclasses import dataclass, field


class ParseError(ValueError):
    """The line is not a valid command."""


class HelpLoop(ParseError):
    """The line names so many commands that it looks like the answer to
    `help` coming back."""


@dataclass(frozen=True)
class Command:
    name: str
    args: tuple = ()
    # The access password in front of the command; None without one.
    pin: str | None = field(default=None, repr=False)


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
_ACC = re.compile(r"acc=([+-]?\d+)\Z")


def _acc(word: str) -> tuple:
    """(`acc=<int>`,) in plain decimal for a number Kotlin's `toInt()`
    accepts (sign, 32 bits), else ()."""
    match = _ACC.match(word)
    try:
        value = int(match[1]) if match else None
    except ValueError:  # more digits than Python converts
        value = None
    if value is None or not -2**31 <= value < 2**31:
        return ()
    return (f"acc={value}",)


def _locate_args(words: tuple) -> tuple:
    """Providers and `acc=<int>`; unknown words are ignored as upstream."""
    providers = tuple(w for w in words if w in _PROVIDERS)
    # Upstream: only the first acc= word counts; a bad number is none.
    acc = next((w for w in words if w.startswith("acc=")), "")
    return providers + _acc(acc)


def _check_choices(name: str, args: tuple) -> None:
    allowed = _CHOICES[name]
    if len(args) > len(allowed):
        raise ParseError(f"{name}: too many arguments")
    for arg, choices in zip(args, allowed):
        if arg not in choices:
            raise ParseError(f"{name}: unexpected option {arg!r}")


# Upstream's limit: this many command names in one line are no command.
_HELP_LOOP = 3


def _is_help_loop(line: str) -> bool:
    """As upstream: names are searched anywhere in the raw line, case
    sensitive, so `ringermode` counts for `ring` too."""
    return sum(name in line for name in NAMES) >= _HELP_LOOP


def parse(line: str, *, text_answers: bool = True) -> Command:
    """Parse one command line; raise ParseError.

    A first word that is no command name is the PIN, the second one is
    the command then. A PIN with no or an unknown command is `help`, as
    upstream.

    `text_answers`: the channel sends answers as text, which could come
    back as a command; a line that looks like one raises HelpLoop."""
    words = tokenize(line)
    if not words:
        raise ParseError("empty command")
    if text_answers and _is_help_loop(line):
        raise HelpLoop("too many command names")
    pin = None
    if words[0].lower() not in _KNOWN:
        pin, words = words[0], words[1:]
        if not words or words[0].lower() not in _KNOWN:
            return Command("help", (), pin)
    name = words[0].lower()
    return Command(name, _args(name, words[1:]), pin)


def _args(name: str, words: tuple) -> tuple:
    """The checked arguments of a known command."""
    if name == "lock":
        # Upstream joins the tokens with one space.
        return (" ".join(words),) if words else ()
    if name == "locate":
        return _locate_args(words)
    if name == "ring":
        if len(words) > 1 or (
            words and words[0] != "long" and not words[0].isdigit()
        ):
            raise ParseError("ring: expected [long] or a number of seconds")
        return words
    if name == "camera":
        sides = [w for w in words if w in ("front", "back")]
        flash = [w for w in words if w == "flash"]
        if len(sides) + len(flash) != len(words) or len(sides) > 1 or len(flash) > 1:
            raise ParseError("camera: expected [front|back] [flash]")
        return words
    if name == "delete":
        if len(words) > 2 or (len(words) == 2 and words[1] != "dryrun"):
            raise ParseError("delete: expected <password> [dryrun]")
        return words
    _check_choices(name, words)
    return words
