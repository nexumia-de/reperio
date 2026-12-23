"""`bluetoothscan`: the Bluetooth devices nearby. As FMD Android
(commands/BluetoothScanCommand.kt at fmd-android 39b8e003), it does not
turn Bluetooth on: `bluetooth on` does. Devices without a name are only
counted, because their addresses mean nothing to a person and most of
them change all the time."""
from dataclasses import dataclass

from reperio.device.commands import MISSING, State, TextAnswer


@dataclass(frozen=True)
class Devices(TextAnswer):
    names: tuple = ()  # connected ones first, then the nearest
    unnamed: int = 0


class BluetoothScan:
    text_only = True

    def __init__(self, bluez, switch):
        """`bluez` is a reperio.platform.bluez.Bluez, `switch` a
        reperio.platform.rfkill.Bluetooth."""
        self._bluez = bluez
        self._switch = switch

    def available(self):
        if self._bluez.available():
            return (True, "")
        return (False, "The Bluetooth service (BlueZ) is not running.")

    def run(self, args):
        """Blocks for some seconds while the phone scans."""
        found = self._bluez.scan()
        if found is None:
            return [State(MISSING if self._missing() else "off")]
        names = tuple(name for name in found if name)
        return [Devices(tuple(dict.fromkeys(names)),
                        len(found) - len(names))]

    def _missing(self):
        """No adapter, and not only because airplane mode took it away:
        the same answer as `bluetooth` gives."""
        return (self._bluez.powered() is None
                and not (self._switch.available()
                         and self._switch.get() is False))
