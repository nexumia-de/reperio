"""Which SMS commands already ran, so that each runs at most once: an
SMS stays on the modem while no messaging app takes it, and Reperio
lists those at every start. Kept is a hash of sender and time, for as
long as an SMS of that age would still run. One JSON file (mode 600).

Losing the file can repeat the commands of the last day that are still
on the modem; a file that cannot be written does not stop a command,
because a phone that does not answer is worse."""
import hashlib
import logging
from dataclasses import dataclass, field

from reperio import APP_ID

log = logging.getLogger(__name__)

# An older SMS is not run: nobody waits for that answer any more.
MAX_AGE = 24 * 60 * 60
_KEEP = 500


@dataclass
class HandledSms:
    ids: dict = field(default_factory=dict)  # hash -> unix seconds


def store(path=None):
    """The JsonStore of the file; `path` for tests."""
    from phosh_toolkit.settings import JsonStore, app_dir
    return JsonStore(path or app_dir("data", APP_ID) / "sms-handled.json",
                     HandledSms)


class Handled:
    def __init__(self, json_store):
        self._store = json_store
        ids = json_store.load().ids
        self._ids = {
            key: when for key, when in ids.items()
            if isinstance(when, (int, float))} if isinstance(
                ids, dict) else {}

    def add(self, number, when, now):
        """False when this SMS (sender, unix seconds) was added before."""
        key = hashlib.sha256(f"{number}|{when}".encode()).hexdigest()
        if key in self._ids:
            return False
        kept = [(k, w) for k, w in self._ids.items() if w >= now - MAX_AGE]
        self._ids = dict(kept[1 - _KEEP:] + [(key, when)])
        try:
            self._store.save(HandledSms(self._ids))
        except OSError as error:
            log.warning("which SMS ran could not be saved: %s",
                        type(error).__name__)
        return True
