"""`<name> [on|off]` commands that switch one thing: `gps` (location
services) and `bluetooth`. Without an argument FMD only answers the
current state as text, which FMD Server cannot carry yet
(docs/fmd-commands.md): nothing to do."""


class Switch:
    """`target` has available() -> bool and set(on); `missing` is the
    sentence for the user when it is not available."""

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
