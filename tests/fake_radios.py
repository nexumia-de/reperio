"""The parts of NetworkManager (1.50), BlueZ (5.79) and the rfkill
service of gnome-settings-daemon (47) that
reperio/platform/network_manager.py, bluez.py and rfkill.py use, on a
private bus with the property types of their documentation. Not real
radios: how long a scan takes and what polkit allows is not in here."""
from gi.repository import Gio, GLib

from private_bus import connect, own

NM = "org.freedesktop.NetworkManager"
NM_PATH = "/org/freedesktop/NetworkManager"
WIRELESS = NM + ".Device.Wireless"
BLUEZ = "org.bluez"
HCI = "/org/bluez/hci0"
RFKILL = "org.gnome.SettingsDaemon.Rfkill"

# Interface -> property -> type.
TYPES = {
    NM: {"ActiveConnections": "ao", "Devices": "ao", "WirelessEnabled": "b"},
    NM + ".Connection.Active": {"Type": "s", "State": "u",
                                "Default": "b", "Default6": "b",
                                "Ip4Config": "o", "Ip6Config": "o"},
    NM + ".IP4Config": {"AddressData": "aa{sv}"},
    NM + ".IP6Config": {"AddressData": "aa{sv}"},
    NM + ".Device": {"DeviceType": "u"},
    WIRELESS: {"AccessPoints": "ao", "ActiveAccessPoint": "o",
               "LastScan": "x"},
    NM + ".AccessPoint": {"Ssid": "ay", "Strength": "y"},
}
METHODS = {WIRELESS: '<method name="RequestScan">'
                     '<arg type="a{sv}" direction="in"/></method>'}
BLUEZ_XML = """<node>
  <interface name="org.freedesktop.DBus.ObjectManager">
    <method name="GetManagedObjects">
      <arg type="a{oa{sa{sv}}}" direction="out"/>
    </method>
  </interface>
  <interface name="org.bluez.Adapter1">
    <method name="StartDiscovery"/><method name="StopDiscovery"/>
    <property name="Powered" type="b" access="readwrite"/>
  </interface>
</node>"""
RFKILL_XML = """<node><interface name="org.gnome.SettingsDaemon.Rfkill">
  <property name="BluetoothAirplaneMode" type="b" access="readwrite"/>
  <property name="BluetoothHasAirplaneMode" type="b" access="read"/>
</interface></node>"""


class FakeNetworkManager:
    def __init__(self, address):
        self.connection = connect(address)
        self.objects = {}    # (path, interface) -> properties
        self.scans = 0
        self.refuse = False
        self.scanned = lambda: None  # what a scan changes
        self._points = 0
        self.put(NM_PATH, NM, ActiveConnections=[], Devices=[],
                 WirelessEnabled=True)
        own(self.connection, NM)

    def put(self, path, interface, **properties):
        self.objects[path, interface] = properties
        body = "".join(f'<property name="{name}" type="{kind}" '
                       'access="read"/>'
                       for name, kind in TYPES[interface].items())
        info = Gio.DBusNodeInfo.new_for_xml(
            f'<node><interface name="{interface}">{body}'
            f'{METHODS.get(interface, "")}</interface></node>').interfaces[0]
        self.connection.register_object(path, info, self._call, self._get,
                                        None)
        return path

    def connect_to(self, kind, v4=(), v6=(), state=2,
                   default=False, default6=False):
        """A new active connection; `default`, `default6`: it has the
        default route."""
        active = self.objects[NM_PATH, NM]["ActiveConnections"]
        path = f"{NM_PATH}/ActiveConnection/{len(active)}"
        configs = {}
        for version, addresses in (("4", v4), ("6", v6)):
            configs[f"Ip{version}Config"] = self.put(
                f"{NM_PATH}/IP{version}Config/{len(active)}",
                f"{NM}.IP{version}Config", AddressData=[
                    {"address": GLib.Variant("s", each),
                     "prefix": GLib.Variant("u", 24)} for each in addresses]
            ) if addresses else "/"
        active.append(self.put(path, NM + ".Connection.Active", Type=kind,
                               State=state, Default=default,
                               Default6=default6, **configs))

    def add_device(self, kind=2, last_scan=1000):
        devices = self.objects[NM_PATH, NM]["Devices"]
        path = f"{NM_PATH}/Devices/{len(devices)}"
        self.put(path, NM + ".Device", DeviceType=kind)
        if kind == 2:
            self.put(path, WIRELESS, AccessPoints=[], ActiveAccessPoint="/",
                     LastScan=last_scan)
        devices.append(path)
        return path

    def add_point(self, device, ssid, strength, in_use=False):
        path = f"{NM_PATH}/AccessPoint/{self._points}"
        self._points += 1
        self.put(path, NM + ".AccessPoint", Ssid=ssid, Strength=strength)
        wireless = self.objects[device, WIRELESS]
        wireless["AccessPoints"].append(path)
        if in_use:
            wireless["ActiveAccessPoint"] = path

    def _get(self, _connection, _sender, path, interface, name):
        return GLib.Variant(TYPES[interface][name],
                            self.objects[path, interface][name])

    def _call(self, _connection, _sender, path, _interface, _method, _params,
              invocation):
        self.scans += 1
        if self.refuse:
            invocation.return_dbus_error(NM + ".Device.NotAllowed", "no")
            return
        invocation.return_value(None)
        wireless = self.objects[path, WIRELESS]
        if wireless["LastScan"] < 0:
            # The very first scan sets it when it begins, too
            # (_scan_notify_is_scanning in nm-device-wifi.c).
            wireless["LastScan"] = 1000
        else:
            self.finish_scan(path)

    def finish_scan(self, device):
        self.scanned()
        self.objects[device, WIRELESS]["LastScan"] += 1


class FakeBluez:
    def __init__(self, address, powered=True):
        self.connection = connect(address)
        self.calls = []
        self.fail = {}      # method -> D-Bus error name
        self.powered = powered  # None: there is no adapter
        self.power_errors = []  # for the next tries to change Powered
        self.scanning = False
        self.known = []     # properties of devices without a scan
        self.near = []      # and of those only a scan finds
        node = Gio.DBusNodeInfo.new_for_xml(BLUEZ_XML)
        for path, info in zip(("/", HCI), node.interfaces):
            self.connection.register_object(path, info, self._call, None,
                                            self._set)
        own(self.connection, BLUEZ)

    def _call(self, _connection, _sender, _path, _interface, method, _params,
              invocation):
        self.calls.append(method)
        if method in self.fail:
            invocation.return_dbus_error(self.fail[method], "no")
        elif method == "GetManagedObjects":
            invocation.return_value(GLib.Variant(
                "(a{oa{sa{sv}}})", (self._objects(),)))
        else:
            self.scanning = method == "StartDiscovery"
            invocation.return_value(None)

    def _set(self, _connection, _sender, _path, _interface, _name, value):
        self.calls.append("Powered")
        if self.power_errors:
            raise GLib.Error(self.power_errors.pop(0))
        self.powered = value.unpack()
        return True

    def _objects(self):
        if self.powered is None:
            return {}
        objects = {HCI: {"org.bluez.Adapter1": {
            "Powered": GLib.Variant("b", self.powered)}}}
        devices = self.known + (self.near if self.scanning else [])
        kinds = {"Name": "s", "Alias": "s", "Connected": "b", "RSSI": "n"}
        for number, device in enumerate(devices):
            objects[f"{HCI}/dev_{number}"] = {"org.bluez.Device1": {
                key: GLib.Variant(kinds[key], value)
                for key, value in device.items()}}
        return objects


class FakeRfkill:
    """The Bluetooth switch; `changed(blocked)` is what the radio does."""

    def __init__(self, address, blocked=False, changed=lambda blocked: None):
        self.connection = connect(address)
        self.blocked = blocked
        self.changed = changed
        self.connection.register_object(
            "/org/gnome/SettingsDaemon/Rfkill",
            Gio.DBusNodeInfo.new_for_xml(RFKILL_XML).interfaces[0],
            None, self._get, self._set)
        own(self.connection, RFKILL)

    def _get(self, _connection, _sender, _path, _interface, name):
        return GLib.Variant("b", self.blocked
                            if name == "BluetoothAirplaneMode" else True)

    def _set(self, _connection, _sender, _path, _interface, _name, value):
        self.blocked = value.unpack()
        self.changed(self.blocked)
        return True
