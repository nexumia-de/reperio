"""The application exports the UnifiedPush connector when it registers
on the session bus (in a child process on a private bus, so that Gio's
session bus is that one)."""
import os
import subprocess
import sys

import pytest

pytest.importorskip("gi")

from private_bus import bus_address  # noqa: E402,F401

CHILD = r"""
import os
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gio, GLib
from reperio.application import Application
app = Application()
app.register(None)
other = Gio.DBusConnection.new_for_address_sync(
    os.environ["DBUS_SESSION_BUS_ADDRESS"],
    Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
    | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
result = {}
def call():
    result["xml"] = other.call_sync(
        "de.nexumia.Reperio", "/org/unifiedpush/Connector",
        "org.freedesktop.DBus.Introspectable", "Introspect", None, None,
        Gio.DBusCallFlags.NO_AUTO_START, 5000, None).unpack()[0]
import threading
threading.Thread(target=call).start()
ctx = GLib.MainContext.default()
while "xml" not in result:
    ctx.iteration(True)
print(result["xml"])
"""


def test_connector_is_exported_on_register(bus_address, tmp_path):  # noqa: F811
    env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=bus_address,
               XDG_CONFIG_HOME=str(tmp_path), XDG_DATA_HOME=str(tmp_path),
               GSETTINGS_BACKEND="memory",
               PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    out = subprocess.run([sys.executable, "-c", CHILD], env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    assert "org.unifiedpush.Connector2" in out.stdout
    assert "org.unifiedpush.Connector1" in out.stdout
