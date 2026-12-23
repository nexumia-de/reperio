"""`<name> [on|off]` commands that switch one thing: `gps` (location
services) and `bluetooth`. Without an argument the answer is the
current state (docs/fmd-commands.md)."""
from reperio.device.commands import State


class Switch:
    """`target` has available() -> bool, set(on) and get() -> bool;
    `missing` is the sentence for the user when it is not available."""

    def __init__(self, target, missing):
        self._target = target
        self._missing = missing

    def available(self):
        if self._target.available():
            return (True, "")
        return (False, self._missing)

    def run(self, args):
        if args:
            self._target.set(args[0] == "on")
            return None
        return [State("on" if self._target.get() else "off")]
