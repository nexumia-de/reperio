"""What the application does when it registers on the session bus: it
exports the UnifiedPush connector and applies the kept style, and what
--service does with a keyring that stays locked at first and without an
account (in a child
process on a private bus, so that Gio's session bus is that one and the
XDG folders are the test's)."""
import os
import subprocess
import sys

import pytest

pytest.importorskip("gi")

from private_bus import bus_address  # noqa: E402,F401
from reperio import APP_ID  # noqa: E402
from reperio.setup import appearance  # noqa: E402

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


STYLE_CHILD = r"""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw
from reperio.application import Application
app = Application()
app.register(None)
print(Adw.StyleManager.get_default().get_color_scheme().value_nick)
"""


# The autostart entry with a locked keyring, then the user taps the
# notification (activate) and unlocks it.
LOCKED_CHILD = r"""
import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib
from phosh_toolkit.keyring import KeyringUnavailable
from reperio import application, client
from reperio.setup import config
config.store().save(config.AccountConfig("https://fmd.example.org", "alice"))
state = {"locked": True}
class Keys:
    def available(self):
        if state["locked"]:
            raise KeyringUnavailable("prompt dismissed")
        return True
    def session_only(self):
        return False
client.KeyStore = Keys
client.Client.start = lambda self, config: (
    setattr(self, "locked", False), setattr(self, "service", None),
    print("started", config.username), GLib.idle_add(sys.exit, 0))
class App(application.Application):
    def send_notification(self, name, notification):
        print("notified", name, self.props.active_window)
        GLib.timeout_add(300, self.tapped)
    def tapped(self):
        print("alive")
        state["locked"] = False
        self.activate()
        print("window", self.props.active_window is not None)
App().run(["reperio", "--service"])
print("ended")
"""


# The autostart entry without an account; ends by itself unless commands
# by SMS are on. The child has no modem.
SMS_CHILD = r"""
import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib
from reperio import application
from reperio.setup import autostart, sms_config
autostart.enabled = lambda home=None: True
class Sms:
    modem_present = None
    def __init__(self, commands, config, changed):
        self.changed = changed
        print("sms", commands.get("ring") is not None)
    def start(self):
        # The modem is found before the keyring was read.
        self.changed()
real = application.Client
application.Client = lambda **kwargs: real(sms_cls=Sms, **kwargs)
sms_config.store().save(sms_config.SmsConfig(True, NUMBERS))
GLib.timeout_add(1500, lambda: (print("alive"), sys.stdout.flush(),
                                sys.exit(0)))
application.Application().run(["reperio", "--service"])
print("ended")
"""


def run_child(code, bus, folder):
    env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=bus,
               XDG_CONFIG_HOME=str(folder), XDG_DATA_HOME=str(folder),
               GSETTINGS_BACKEND="memory",
               PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    out = subprocess.run([sys.executable, "-c", code], env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    return out.stdout


def test_connector_is_exported_on_register(bus_address, tmp_path):  # noqa: F811
    out = run_child(CHILD, bus_address, tmp_path)
    assert "org.unifiedpush.Connector2" in out
    assert "org.unifiedpush.Connector1" in out


@pytest.mark.parametrize("kept, scheme", [
    (None, "default"), ("light", "force-light"), ("dark", "force-dark")])
def test_kept_style_is_applied_at_start(bus_address, tmp_path,  # noqa: F811
                                        kept, scheme):
    if kept is not None:
        appearance.store(tmp_path / APP_ID / "appearance.json").save(
            appearance.Appearance(style=kept))
    assert run_child(STYLE_CHILD, bus_address, tmp_path).strip() == scheme


def test_service_stays_and_says_so_when_the_keyring_is_locked(
        bus_address, tmp_path):  # noqa: F811
    out = run_child(LOCKED_CHILD, bus_address, tmp_path).split("\n")
    assert out[:4] == ["notified keyring None", "alive", "window True",
                       "started alice"]


@pytest.mark.parametrize("numbers, end", [(["+491711234567"], "alive"),
                                          ([], "ended")])
def test_service_without_account_stays_only_for_sms(
        bus_address, tmp_path, numbers, end):  # noqa: F811
    code = SMS_CHILD.replace("NUMBERS", repr(numbers))
    out = run_child(code, bus_address, tmp_path).split("\n")
    assert out[:2] == ["sms True", end]
