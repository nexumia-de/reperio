"""Reperio (Find My Device): find a lost Phosh phone through an FMD Server."""
import os

APP_ID = "de.nexumia.Reperio"
APP_NAME = "Find My Device"
REPO = "nexumia-de/reperio"
VERSION = "0.4.0"


def app_id():
    """The installed app id: Flatpak sets FLATPAK_ID, which is
    `<APP_ID>.Devel` in the nightly build; outside a Flatpak the stable
    id. Settings and data paths keep using APP_ID."""
    return os.environ.get("FLATPAK_ID") or APP_ID


def is_devel():
    return app_id().endswith(".Devel")
