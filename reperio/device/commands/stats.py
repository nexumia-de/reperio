"""`stats`: the phone's addresses and the Wi-Fi networks nearby. FMD
Android also names each network's BSSID (commands/StatsCommand.kt at
fmd-android 39b8e003); the names alone fit more networks into one SMS
and are what a person recognises."""
from dataclasses import dataclass

from reperio.device.commands import TextAnswer


@dataclass(frozen=True)
class Address:
    link: str     # "wifi", "ethernet", "bluetooth", "vpn", "mobile", "other"
    address: str


@dataclass(frozen=True)
class Network(TextAnswer):
    addresses: tuple = ()      # of Address
    nearby: tuple | None = ()  # names, best first; None: Wi-Fi is off


class Stats:
    text_only = True

    def __init__(self, manager):
        """`manager` is a reperio.platform.network_manager.NetworkManager."""
        self._manager = manager

    def available(self):
        if self._manager.available():
            return (True, "")
        return (False, "NetworkManager is not running.")

    def run(self, args):
        """Blocks for some seconds while the phone scans."""
        return [Network(tuple(Address(link, address) for link, address
                              in self._manager.addresses()),
                        self._manager.scan())]
