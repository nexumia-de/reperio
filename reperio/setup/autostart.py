"""Start the device client at login: an XDG autostart entry that runs
`reperio --service`. Phosh offers no Background portal (checked on the
phone 2026-12-16: xdg-desktop-portal 1.22 with Background=none), so
the app writes the entry itself; the Flatpak may write only that folder
(`--filesystem=xdg-config/autostart:create`). No GTK."""
import os
from pathlib import Path

from reperio import APP_ID


def _app_id():
    return os.environ.get("FLATPAK_ID") or APP_ID


def path(home=None):
    # Not GLib's user config dir: inside the Flatpak that is the app's
    # own; the permission mounts the host's folder at its usual place.
    base = Path(home) if home else Path.home()
    return base / ".config" / "autostart" / f"{_app_id()}.desktop"


def entry(flatpak_id=None):
    flatpak_id = flatpak_id if flatpak_id is not None else \
        os.environ.get("FLATPAK_ID")
    command = (f"flatpak run --command=reperio {flatpak_id} --service"
               if flatpak_id else "reperio --service")
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Find My Device\n"
            "Comment=Keeps this phone findable\n"
            f"Exec={command}\n"
            f"Icon={flatpak_id or APP_ID}\n"
            "NoDisplay=true\n"
            "X-GNOME-Autostart-enabled=true\n")


def enable(home=None):
    """Write the entry; False when the folder cannot be written."""
    target = path(home)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(entry(), encoding="utf-8")
        tmp.replace(target)
    except OSError:
        return False
    return True


def disable(home=None):
    try:
        path(home).unlink()
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def enabled(home=None):
    return path(home).is_file()
