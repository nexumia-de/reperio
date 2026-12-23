"""The command contract of the device and the registry the loop
dispatches through (docs/architecture.md, "Command contract"). The
commands themselves are one file each in this package.

A command is any object with:

    available() -> (bool, reason)
        Whether it can run on this phone now. `reason` is one sentence
        for the user when it cannot (missing permission, missing
        service, not supported), "" when it can. Must be cheap and must
        not block: the state page lists it for every command.

    run(args) -> iterable of answers, or None
        Do it. `args` is the tuple device/parser.py made of the command
        line. Answers are reperio.fmd.items.Location or Picture, which
        the loop encrypts and uploads, or a TextAnswer, which only the
        SMS transport (reperio/device/sms/) can send; it writes all of
        them as text. Blocks; called from
        the worker thread of either, so also at the same time, only after available() said yes. An exception
        means "failed": the loop logs its type and goes on. Flash and
        Locate also take run(args, done): setting the threading.Event
        `done` ends that run early (the main page's Stop).

        An answer that takes longer than a cycle of the loop should is
        a FollowUp among the answers: the caller runs it in a thread of
        its own (reperio/device/follow_ups.py) and goes on.

    text_only = True (optional)
        Every answer is a TextAnswer, so the loop does not run it.

No GTK.
"""
from dataclasses import dataclass

from reperio.device import parser

AVAILABLE = (True, "")


class TextAnswer:
    """An answer for a person to read. It holds what was found; the
    channel words it (reperio/device/sms/replies.py). FMD Server carries
    no text, so the loop drops it."""


@dataclass(frozen=True)
class State(TextAnswer):
    """How the thing a command switches is set now, in the command's own
    word for it: `on`, `silent`; MISSING when it is not there."""
    value: str


MISSING = "missing"


class FollowUp:
    """The part of a command that goes on after run() returned."""

    def run(self, post, few=False):
        """Blocks until done. `post(answer)` sends one Location or
        Picture and says whether that worked. `few`: every answer costs
        money (an SMS), so only those that matter. An exception means
        "failed", as in a command's run()."""
        raise NotImplementedError

    def stop(self):
        """End run() soon, without another answer. Any thread, must
        not block."""
        raise NotImplementedError


class Registry:
    """Command name -> command. A name FMD does not define cannot be
    registered: the parser would never let it through."""

    def __init__(self):
        self._commands = {}

    def register(self, name, command):
        if name not in parser.NAMES:
            raise ValueError(f"{name!r} is not an FMD command")
        if name in self._commands:
            raise ValueError(f"{name!r} is already registered")
        self._commands[name] = command

    def get(self, name):
        """The command, or None when this device has none of that name."""
        return self._commands.get(name)

    def names(self):
        return sorted(self._commands)

    def status(self):
        """{name: (available, reason)} of every registered command, for
        the state page."""
        return {name: tuple(self._commands[name].available())
                for name in self.names()}
