"""The app's own preferences that are not about the account: the style
(Follow System, Light, Dark; phosh_toolkit.style). One JSON file through
phosh_toolkit.settings.JsonStore. No GTK."""
from dataclasses import dataclass

from reperio import APP_ID


@dataclass
class Appearance:
    style: str = "system"


def store(path=None):
    """The JsonStore of the appearance file; `path` for tests."""
    from phosh_toolkit.settings import JsonStore, app_dir
    return JsonStore(path or app_dir("config", APP_ID) / "appearance.json",
                     Appearance)
