"""Reperio (Find My Device): find a lost Phosh phone through an FMD Server."""
import os

APP_ID = "de.nexumia.Reperio"
APP_NAME = "Find My Device"
REPO = "nexumia-de/reperio"
VERSION = "0.4.1"


def app_id():
    """The installed app id: Flatpak sets FLATPAK_ID, which is
    `<APP_ID>.Devel` in the nightly build; outside a Flatpak the stable
    id. Settings and data paths keep using APP_ID."""
    return os.environ.get("FLATPAK_ID") or APP_ID


def is_devel():
    return app_id().endswith(".Devel")


def build_label(prefix="/app"):
    """The nightly build's label, e.g. "main · 8534d2c": the manifest
    writes it to share/<app id>/build-label in the development build
    (phosh-toolkit docs/flatpak-workflow.md). "" when there is none:
    stable build, outside a Flatpak, file not readable."""
    path = os.path.join(prefix, "share", app_id(), "build-label")
    try:
        with open(path, encoding="utf-8") as file:
            return file.read().strip()
    except (OSError, UnicodeDecodeError):
        return ""


def version_label():
    """VERSION with the nightly build's label, e.g. "0.4.0 (main ·
    8534d2c)": what the About dialog and problem reports show."""
    label = build_label()
    return f"{VERSION} ({label})" if label else VERSION
