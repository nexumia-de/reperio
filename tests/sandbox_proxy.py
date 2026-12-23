"""The D-Bus filter a Flatpak gets: xdg-dbus-proxy, the program Flatpak
itself starts, in front of a private bus, with the names the manifest
allows on the system bus. Says nothing about polkit or a real service."""
import re
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path

import pytest

MANIFEST = Path(__file__).parent.parent / "de.nexumia.Reperio.yml"


def system_talk_names():
    return re.findall(r"^\s*- --system-talk-name=(\S+)$",
                      MANIFEST.read_text(), re.MULTILINE)


@contextmanager
def sandboxed(address, directory, names):
    """The address of the bus at `address` as the sandbox sees it."""
    if shutil.which("xdg-dbus-proxy") is None:
        pytest.skip("xdg-dbus-proxy not installed")
    socket = Path(directory) / "proxy"
    process = subprocess.Popen(
        ["xdg-dbus-proxy", "--fd=1", address, str(socket), "--filter",
         *(f"--talk={name}" for name in names)], stdout=subprocess.PIPE)
    try:
        # One byte once it listens.
        assert process.stdout.read(1), "xdg-dbus-proxy did not start"
        yield f"unix:path={socket}"
    finally:
        process.terminate()
        process.wait(timeout=10)
        process.stdout.close()
