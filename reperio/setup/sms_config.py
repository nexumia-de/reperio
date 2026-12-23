"""The SMS commands setting: on or off, the allowed numbers (with
country code, reperio.device.sms.access.normalize_allowed) and the hash
of the password. One JSON file (mode 600) through
phosh_toolkit.settings.JsonStore; numbers are personal data and never
logged. No GTK."""
from dataclasses import dataclass, field

from reperio import APP_ID


@dataclass
class SmsConfig:
    enabled: bool = False
    numbers: list = field(default_factory=list)
    password: str = ""

    @property
    def usable(self):
        """Whether anybody could send a command."""
        return self.enabled and bool(self.numbers or self.password)


def store(path=None):
    """The JsonStore of the SMS file; `path` for tests."""
    from phosh_toolkit.settings import JsonStore, app_dir
    return JsonStore(path or app_dir("config", APP_ID) / "sms.json",
                     SmsConfig)


def load(json_store):
    """The saved config; a field of the wrong type counts as not set, so
    a damaged file never lets anybody in."""
    config = json_store.load()
    numbers = config.numbers if isinstance(config.numbers, list) else []
    return SmsConfig(
        config.enabled is True,
        [n for n in numbers if isinstance(n, str) and n],
        config.password if isinstance(config.password, str) else "")
