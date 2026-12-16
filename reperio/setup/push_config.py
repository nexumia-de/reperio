"""The Push setting and the UnifiedPush registration that goes with it:
which distributor to use ("auto", "off" or a distributor's bus name),
the distributor registered with, the connection token and the endpoint
it gave. One JSON file (mode 600) through phosh_toolkit.settings.
JsonStore; token and endpoint are capabilities and never logged.
No GTK."""
from dataclasses import dataclass

from reperio import APP_ID

AUTOMATIC = "auto"
OFF = "off"


@dataclass
class PushConfig:
    choice: str = AUTOMATIC
    distributor: str = ""
    token: str = ""
    endpoint: str = ""


def store(path=None):
    """The JsonStore of the push file; `path` for tests."""
    from phosh_toolkit.settings import JsonStore, app_dir
    return JsonStore(path or app_dir("config", APP_ID) / "push.json",
                     PushConfig)
