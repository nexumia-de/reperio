"""Battery charge for the `bat` field of a location, from UPower's
display device (system bus, org.freedesktop.UPower)."""
from reperio.platform.dbus import DBusUnavailable

NAME = "org.freedesktop.UPower"
PATH = "/org/freedesktop/UPower/devices/DisplayDevice"
INTERFACE = "org.freedesktop.UPower.Device"
UNKNOWN = -1


def percent(bus):
    """Whole percent, or UNKNOWN (-1) when UPower does not answer or the
    phone has no battery."""
    try:
        if not bus.get_property(NAME, PATH, INTERFACE, "IsPresent"):
            return UNKNOWN
        value = bus.get_property(NAME, PATH, INTERFACE, "Percentage")
    except DBusUnavailable:
        return UNKNOWN
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return UNKNOWN
    return max(0, min(100, round(value)))
