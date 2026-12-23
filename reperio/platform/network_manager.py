"""The phone's addresses and the Wi-Fi networks nearby, from
NetworkManager on the system bus (D-Bus API of 1.50,
docs/linux-mapping.md, "Networks and devices nearby"). Reads only,
except that it asks for a new scan. Blocks: for a worker thread. No
GTK."""
import logging
import time

from gi.repository import GLib

from reperio.platform.dbus import DBusUnavailable

log = logging.getLogger(__name__)

NAME = "org.freedesktop.NetworkManager"
PATH = "/org/freedesktop/NetworkManager"
ACTIVE = NAME + ".Connection.Active"
DEVICE = NAME + ".Device"
WIRELESS = DEVICE + ".Wireless"
ACCESS_POINT = NAME + ".AccessPoint"

# Connection type -> link, the most useful one first; loopback, bridges
# and the like are left out.
LINKS = {"802-11-wireless": "wifi", "802-3-ethernet": "ethernet",
         "vpn": "vpn", "wireguard": "vpn", "tun": "vpn",
         "gsm": "mobile", "cdma": "mobile"}
_ORDER = list(dict.fromkeys(LINKS.values()))
_ACTIVATED = 2    # NMActiveConnectionState
_WIFI_DEVICE = 2  # NMDeviceType

SCAN_SECONDS = 10
_STEP = 0.5


class NetworkManager:
    def __init__(self, bus, wait=time.sleep):
        """`bus` is a reperio.platform.dbus.Bus on the system bus."""
        self._bus = bus
        self._wait = wait

    def available(self):
        return self._bus.has_owner(NAME)

    def addresses(self):
        """[(link, address)], one per connection: IPv4, or IPv6 when it
        has no other."""
        found = []
        for path in self._get(PATH, NAME, "ActiveConnections"):
            try:
                link = LINKS.get(self._get(path, ACTIVE, "Type"))
                if link is None or self._get(path, ACTIVE,
                                             "State") != _ACTIVATED:
                    continue
                address = (self._address(path, "4") or
                           self._address(path, "6"))
            except DBusUnavailable:
                continue  # it ended meanwhile
            if address:
                found.append((link, address))
        return sorted(found, key=lambda each: _ORDER.index(each[0]))

    def scan(self):
        """The names of the Wi-Fi networks nearby, the one in use first,
        then the strongest; None when Wi-Fi is off."""
        if not self._get(PATH, NAME, "WirelessEnabled"):
            return None
        strengths = {}
        for device in self._get(PATH, NAME, "Devices"):
            try:
                if self._get(device, DEVICE, "DeviceType") != _WIFI_DEVICE:
                    continue
                self._scan(device)
                in_use = self._get(device, WIRELESS, "ActiveAccessPoint")
                points = self._get(device, WIRELESS, "AccessPoints")
            except DBusUnavailable:
                continue  # unplugged meanwhile
            for point in points:
                try:
                    name = bytes(self._get(point, ACCESS_POINT, "Ssid")
                                 ).decode("utf-8", "replace").strip("\0 ")
                    strength = self._get(point, ACCESS_POINT, "Strength")
                except DBusUnavailable:
                    continue  # out of reach meanwhile
                if name:  # a hidden network has none
                    strengths[name] = max(
                        strengths.get(name, 0),
                        1000 if point == in_use else strength)
        return tuple(sorted(strengths, key=strengths.get, reverse=True))

    def _scan(self, device):
        """A new scan; when NetworkManager refuses it (one has just
        been, or no permission), what it knows already has to do."""
        before = self._get(device, WIRELESS, "LastScan")
        try:
            self._bus.call(NAME, device, WIRELESS, "RequestScan",
                           GLib.Variant("(a{sv})", ({},)))
        except DBusUnavailable as error:
            log.info("no new Wi-Fi scan: %s", error.name or "no answer")
            return
        for _ in range(int(SCAN_SECONDS / _STEP)):
            self._wait(_STEP)
            if self._get(device, WIRELESS, "LastScan") != before:
                return

    def _address(self, connection, version):
        config = self._get(connection, ACTIVE, f"Ip{version}Config")
        if config == "/":
            return None
        data = self._get(config, f"{NAME}.IP{version}Config", "AddressData")
        return next((entry["address"] for entry in data
                     if not entry["address"].lower().startswith("fe80:")),
                    None)

    def _get(self, path, interface, prop):
        return self._bus.get_property(NAME, path, interface, prop)
