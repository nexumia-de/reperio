"""The Push setting and the UnifiedPush registration that goes with it:
which distributor to use ("auto", "off" or a distributor's bus name),
the distributor registered with, the connection token and the endpoint
it gave, and earlier registrations still to end. One JSON file (mode
600) through phosh_toolkit.settings.JsonStore; token and endpoint are
capabilities and never logged. No GTK."""
import threading
from dataclasses import dataclass, field, replace

from phosh_toolkit.settings import JsonStore, app_dir

from reperio import APP_ID

AUTOMATIC = "auto"
OFF = "off"


@dataclass
class PushConfig:
    choice: str = AUTOMATIC
    distributor: str = ""
    token: str = ""
    endpoint: str = ""
    # [distributor, token] of each registration that was given up but
    # whose distributor has not been told yet (unifiedpush/ending.py).
    ending: list = field(default_factory=list)


class PushStore(JsonStore):
    """The push file has two writers: Push, which saves its registration,
    and the ending of earlier ones. So `ending` changes only through
    retire() and ended(), and save() keeps what the file has."""

    _lock = threading.RLock()      # one for all stores of this process

    def load(self):
        config = super().load()
        ending = config.ending if isinstance(config.ending, list) else []
        config.ending = [entry for entry in ending if _is_entry(entry)]
        return config

    def save(self, config):
        with self._lock:
            super().save(replace(config, ending=self.load().ending))

    def retire(self, config):
        """Save `config` without its registration, which goes to
        `ending` in the same write."""
        with self._lock:
            entry = [config.distributor, config.token]
            ending = [e for e in self.load().ending if e != entry]
            super().save(replace(config, distributor="", token="",
                                 endpoint="", ending=ending + [entry]))

    def ended(self, distributor, token):
        """The distributor was told: forget the entry."""
        with self._lock:
            config = self.load()
            entry = [distributor, token]
            if entry in config.ending:
                config.ending.remove(entry)
                super().save(config)


def _is_entry(entry):
    return (isinstance(entry, list) and len(entry) == 2
            and all(isinstance(part, str) and part for part in entry))


def store(path=None):
    """The PushStore of the push file; `path` for tests."""
    return PushStore(path or app_dir("config", APP_ID) / "push.json",
                     PushConfig)
