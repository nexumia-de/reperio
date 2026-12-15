"""What the device client must remember between runs and is not a
secret: the time of the last accepted command, for the replay check
(docs/fmd-server-protocol.md, "Replay protection for commands"). One
small JSON file; the caller chooses the path. No GTK.

Losing the file restarts the counter at 0, which upstream accepts
(android net/FmdServerApiV2Repository.kt handleCommandResponse at
fmd-android 39b8e003 keeps it in its settings).
"""
import json
import os

LAST_COMMAND_TIME = "lastCommandUnixMillis"


class State:
    """Anything with these two methods works for the loop (tests)."""

    def __init__(self, path):
        self._path = str(path)

    def last_command_time(self):
        """Unix milliseconds; 0 when nothing was accepted yet or the
        file is missing or damaged."""
        try:
            with open(self._path, encoding="utf-8") as f:
                value = json.load(f).get(LAST_COMMAND_TIME)
        except (OSError, ValueError, AttributeError):
            return 0
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return 0
        return value

    def set_last_command_time(self, time_ms):
        """Write and sync before returning: the loop runs the command
        only afterwards, so a crash cannot make it run twice. OSError
        when the file cannot be written."""
        directory = os.path.dirname(self._path) or "."
        os.makedirs(directory, exist_ok=True)
        tmp = self._path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({LAST_COMMAND_TIME: int(time_ms)}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self._path)
