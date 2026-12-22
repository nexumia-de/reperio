"""ModemManager's part for SMS on a private bus, with the interfaces of
its introspection files (1.23.4): the object manager, one modem with
Messaging, SMS objects. delete() is what a messaging app such as Chatty
does with a received SMS. Not a real modem: how long that app takes on
the phone is not in here."""
from gi.repository import Gio, GLib

from private_bus import connect, own, release

NAME = "org.freedesktop.ModemManager1"
ROOT = "/org/freedesktop/ModemManager1"
MODEM = ROOT + "/Modem/0"
MESSAGING = NAME + ".Modem.Messaging"
SMS = NAME + ".Sms"

XML = f"""<node>
  <interface name="org.freedesktop.DBus.ObjectManager">
    <method name="GetManagedObjects">
      <arg type="a{{oa{{sa{{sv}}}}}}" direction="out"/>
    </method>
  </interface>
  <interface name="{MESSAGING}">
    <method name="Create">
      <arg type="a{{sv}}" direction="in"/><arg type="o" direction="out"/>
    </method>
    <method name="Delete"><arg type="o" direction="in"/></method>
  </interface>
  <interface name="{SMS}">
    <method name="Send"/>
    <property name="State" type="u" access="read"/>
    <property name="PduType" type="u" access="read"/>
    <property name="Number" type="s" access="read"/>
    <property name="Text" type="s" access="read"/>
    <property name="Timestamp" type="s" access="read"/>
  </interface>
</node>"""
TYPES = {"State": "u", "PduType": "u"}


class FakeModemManager:
    def __init__(self, address, modem=True):
        self.connection = connect(address)
        self._interfaces = Gio.DBusNodeInfo.new_for_xml(XML).interfaces
        self.sms = {}       # path -> properties
        self._ids = {}
        self._number = 0
        self.modem = modem
        self.sent = []      # (number, text)
        self.calls = []
        self.refuse = ""    # a D-Bus error name for Create
        self._export(ROOT, 0)
        self._export(MODEM, 1)
        own(self.connection, NAME)

    def _export(self, path, index):
        self._ids[path] = self.connection.register_object(
            path, self._interfaces[index], self._call, self._get, None)

    def _messaging(self):
        return {MESSAGING: {"Messages": GLib.Variant("ao", list(self.sms))}}

    def _get(self, _connection, _sender, path, _interface, name):
        return _variant(name, self.sms[path].get(name, _empty(name)))

    def _call(self, _connection, _sender, path, _interface, method, params,
              invocation):
        self.calls.append(method)
        if method == "GetManagedObjects":
            objects = {MODEM: self._messaging()} if self.modem else {}
            invocation.return_value(
                GLib.Variant("(a{oa{sa{sv}}})", (objects,)))
        elif method == "Create" and self.refuse:
            invocation.return_dbus_error(self.refuse, "for +491711234567")
        elif method == "Create":
            fields = params.unpack()[0]
            new = self.add(received=False, State=0, PduType=2,
                           Number=fields["number"], Text=fields["text"])
            invocation.return_value(GLib.Variant("(o)", (new,)))
        elif method == "Send":
            sms = self.sms[path]
            self.sent.append((sms["Number"], sms["Text"]))
            self.change(path, State=5)
            invocation.return_value(None)

    # What the network and other apps do

    def add(self, received=True, announce=True, **properties):
        """A new SMS object; its path."""
        path = f"{ROOT}/SMS/{self._number}"
        self._number += 1
        self.sms[path] = properties
        self._export(path, 2)
        if announce:
            self._emit(MODEM, MESSAGING, "Added",
                       GLib.Variant("(ob)", (path, received)))
        return path

    def change(self, path, **properties):
        self.sms[path].update(properties)
        self._emit(path, "org.freedesktop.DBus.Properties",
                   "PropertiesChanged", GLib.Variant("(sa{sv}as)", (
                       SMS, {k: _variant(k, v)
                             for k, v in properties.items()}, [])))

    def delete(self, path):
        self.connection.unregister_object(self._ids.pop(path))
        del self.sms[path]
        self._emit(MODEM, MESSAGING, "Deleted", GLib.Variant("(o)", (path,)))

    def plug_in(self):
        self.modem = True
        self._emit(ROOT, "org.freedesktop.DBus.ObjectManager",
                   "InterfacesAdded", GLib.Variant(
                       "(oa{sa{sv}})", (MODEM, self._messaging())))

    def pull_out(self):
        self.modem = False
        self._emit(ROOT, "org.freedesktop.DBus.ObjectManager",
                   "InterfacesRemoved",
                   GLib.Variant("(oas)", (MODEM, [MESSAGING])))

    def leave(self):
        release(self.connection, NAME)

    def _emit(self, path, interface, signal, parameters):
        self.connection.emit_signal(None, path, interface, signal, parameters)


def _empty(name):
    return 0 if TYPES.get(name) else ""


def _variant(name, value):
    return GLib.Variant(TYPES.get(name, "s"), value)
