"""A private D-Bus daemon for tests: its own config in tmp_path (no
service directories, so nothing on the real session bus is seen or
started), stopped by its PID. Never dbus-run-session: on the phone that
unmounts the real document portal."""
import shutil
import subprocess

import pytest
from gi.repository import Gio, GLib

CONFIG = """<!DOCTYPE busconfig PUBLIC
 "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:dir={dir}</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""


@pytest.fixture
def bus_address(tmp_path):
    if shutil.which("dbus-daemon") is None:
        pytest.skip("dbus-daemon not installed")
    config = tmp_path / "bus.conf"
    config.write_text(CONFIG.format(dir=tmp_path))
    process = subprocess.Popen(
        ["dbus-daemon", "--nofork", "--print-address=1",
         f"--config-file={config}"], stdout=subprocess.PIPE)
    try:
        address = process.stdout.readline().decode().strip()
        assert address, "dbus-daemon did not start"
        yield address
    finally:
        process.terminate()
        process.wait(timeout=10)


def connect(address):
    return Gio.DBusConnection.new_for_address_sync(
        address,
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None, None)


class NoBus:
    """In place of a connection where a test has no bus: nothing ever
    comes or goes."""

    def signal_subscribe(self, *_args):
        return 1


def own(connection, name):
    reply = connection.call_sync(
        "org.freedesktop.DBus", "/org/freedesktop/DBus",
        "org.freedesktop.DBus", "RequestName",
        GLib.Variant("(su)", (name, 4)), None, Gio.DBusCallFlags.NONE,
        5000, None)
    assert reply.unpack()[0] == 1, f"could not own {name}"


def release(connection, name):
    connection.call_sync(
        "org.freedesktop.DBus", "/org/freedesktop/DBus",
        "org.freedesktop.DBus", "ReleaseName", GLib.Variant("(s)", (name,)),
        None, Gio.DBusCallFlags.NONE, 5000, None)


def wait_for(condition, seconds=5):
    """Run the default main context until `condition()` is true."""
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + seconds * 1_000_000
    while not condition():
        assert GLib.get_monotonic_time() < deadline, "timed out"
        context.iteration(False)


DISTRIBUTOR_XML = """<node>
  <interface name="org.unifiedpush.Distributor2">
    <method name="Register">
      <arg name="args" type="a{sv}" direction="in"/>
      <arg name="res" type="a{sv}" direction="out"/>
    </method>
    <method name="Unregister">
      <arg name="args" type="a{sv}" direction="in"/>
      <arg name="res" type="a{sv}" direction="out"/>
    </method>
  </interface>
  <interface name="org.unifiedpush.Distributor1">
    <method name="Register">
      <arg direction="in" type="s" name="serviceName"/>
      <arg direction="in" type="s" name="token"/>
      <arg direction="in" type="s" name="description"/>
      <arg direction="out" type="s" name="registrationResult"/>
      <arg direction="out" type="s" name="registrationResultReason"/>
    </method>
    <method name="Unregister">
      <arg direction="in" type="s" name="token"/>
      <annotation name="org.freedesktop.DBus.Method.NoReply" value="true"/>
    </method>
  </interface>
</node>"""


class FakeDistributor:
    """A distributor on its own connection: answers Register, then calls
    NewEndpoint on the connector; Unregister, then Unregistered.
    `versions` are the interface versions it offers."""

    def __init__(self, address, name="org.unifiedpush.Distributor.test",
                 versions=(1, 2), endpoint="https://push.example.org/upAbC"
                 "?up=1", refuse=""):
        self.connection = connect(address)
        self.name = name
        self.endpoint = endpoint
        self.refuse = refuse
        self.calls = []
        self.services = {}     # token -> service
        self._held = None      # Unregister calls not answered yet
        node = Gio.DBusNodeInfo.new_for_xml(DISTRIBUTOR_XML)
        self._ids = []
        for info in node.interfaces:
            if int(info.name[-1]) in versions:
                self._ids.append(self.connection.register_object(
                    "/org/unifiedpush/Distributor", info, self._call,
                    None, None))
        own(self.connection, name)

    def _call(self, _conn, _sender, _path, interface, method, params,
              invocation):
        version = int(interface[-1])
        args = params.unpack()
        if version == 2:
            fields = args[0]
            service, token = fields.get("service"), fields.get("token")
        elif method == "Register":
            service, token = args[0], args[1]
        else:
            service, token = None, args[0]
        self.calls.append((version, method, service, token))
        if method == "Unregister" and self._held is not None:
            self._held.append((version, token, invocation))
        elif method == "Register":
            ok = not self.refuse
            if version == 2:
                reply = {"success": GLib.Variant(
                    "s", "REGISTRATION_SUCCEEDED" if ok
                    else "REGISTRATION_FAILED")}
                if not ok:
                    reply["reason"] = GLib.Variant("s", self.refuse)
                invocation.return_value(GLib.Variant("(a{sv})", (reply,)))
            else:
                invocation.return_value(GLib.Variant("(ss)", (
                    "REGISTRATION_SUCCEEDED" if ok else "REGISTRATION_FAILED",
                    self.refuse)))
            if ok:
                self.services[token] = service
                self.send(service, "NewEndpoint", version, token=token,
                          endpoint=self.endpoint)
        else:
            self._unregister(version, token, invocation)

    def _unregister(self, version, token, invocation):
        if version == 2:
            invocation.return_value(GLib.Variant("(a{sv})", ({},)))
        service = self.services.pop(token, None)
        if service:
            self.send(service, "Unregistered", version, token=token)

    def hold(self):
        """Answer no Unregister until let_go()."""
        self._held = []

    def let_go(self):
        held, self._held = self._held or [], None
        for call in held:
            self._unregister(*call)

    def send(self, service, method, version=2, **fields):
        """Call the connector of `service` (no reply awaited)."""
        if version == 2:
            args = GLib.Variant("(a{sv})", ({
                k: GLib.Variant("ay" if k == "message" else "s", v)
                for k, v in fields.items()},))
            interface = "org.unifiedpush.Connector2"
        else:
            interface = "org.unifiedpush.Connector1"
            if method == "NewEndpoint":
                args = GLib.Variant("(ss)", (fields["token"],
                                             fields["endpoint"]))
            elif method == "Message":
                args = GLib.Variant("(says)", (
                    fields["token"], fields.get("message", b""),
                    fields.get("id", "")))
            else:
                args = GLib.Variant("(s)", (fields["token"],))
        self.connection.call(
            service, "/org/unifiedpush/Connector", interface, method, args,
            None, Gio.DBusCallFlags.NO_AUTO_START, 5000, None, None)

    def leave(self):
        release(self.connection, self.name)
