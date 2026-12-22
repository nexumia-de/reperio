"""The command contract of the device and the registry the loop
dispatches through (docs/architecture.md, "Command contract"). The
commands themselves are one file each in this package; none exists yet.

A command is any object with:

    available() -> (bool, reason)
        Whether it can run on this phone now. `reason` is one sentence
        for the user when it cannot (missing permission, missing
        service, not supported), "" when it can. Must be cheap and must
        not block: the state page lists it for every command.

    run(args) -> iterable of answers, or None
        Do it. `args` is the tuple device/parser.py made of the command
        line. Answers are reperio.fmd.items.Location or Picture; the
        loop encrypts and uploads them. Blocks; called from the loop's
        worker thread, only after available() said yes. An exception
        means "failed": the loop logs its type and goes on. Flash and
        Locate also take run(args, done): setting the threading.Event
        `done` ends that run early (the main page's Stop).

No GTK.
"""
from reperio.device import parser

AVAILABLE = (True, "")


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
