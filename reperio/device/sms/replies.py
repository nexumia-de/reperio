"""The answers to commands sent by SMS. Short, because each SMS costs
the owner money, and only characters of the SMS alphabet (GSM 03.38),
because any other one cuts an SMS from 160 characters to 70. No answer
begins with the keyword, so none can come back as a command."""
import time

from reperio.device.commands import MISSING, State
from reperio.device.commands.bluetoothscan import Devices
from reperio.device.commands.stats import Network
from reperio.device.sms import alphabet

GRANTED = ("Access granted. For 10 minutes you can send commands from "
           "this number without the password.")
BAD_OPTIONS = 'This command was not understood. Send "fmd help" for a list.'
NO_POSITION = ('No position found. If location services are off, send '
               '"fmd gps on" and try again.')
NO_LAST_POSITION = ('No position is known yet. Send "fmd locate" to look '
                    'for one.')

# Name -> how to send it; the order of the help text.
_USAGE = {
    "locate": "locate [last]",
    "ring": "ring [long]",
    "lock": "lock",
    "flash": "flash",
    "ringermode": "ringermode [normal|vibrate|silent]",
    "gps": "gps [on|off]",
    "bluetooth": "bluetooth [on|off]",
    "stats": "stats",
    "bluetoothscan": "bluetoothscan",
}

_MODES = {"normal": "Sound is on.", "vibrate": "The phone only vibrates.",
          "silent": "The phone is silent."}

_LINKS = {"wifi": "Wi-Fi", "ethernet": "Cable",
          "bluetooth": "Bluetooth", "other": "Network", "vpn": "VPN",
          "mobile": "Mobile data"}
MAX_ADDRESSES = 2  # leaves room for networks also with IPv6 addresses


def help_text(names):
    """`names` are the commands that can run on this phone now."""
    lines = [f"fmd {usage}" for name, usage in _USAGE.items()
             if name in names]
    if not lines:
        return "No command works on this phone right now."
    return "\n".join(["Commands:", *lines])


def unavailable(name):
    return f'"{name}" does not work on this phone.'


def failed(name):
    return f'"{name}" failed on the phone.'


def done(name, args):
    """After a command that has no answer of its own."""
    if name == "ring":
        return "The phone is ringing."
    if name == "lock":
        return ("The screen is locked. This phone cannot show a message."
                if args else "The screen is locked.")
    if name == "flash":
        return "The torch blinked."
    if name == "ringermode":
        return _MODES[args[0]]
    if name == "gps":
        return f"Location services are {args[0]}."
    if name == "bluetooth":
        return f"Bluetooth is {args[0]}."
    return "Done."


def text(name, answer):
    """One SMS for a TextAnswer of the command `name`."""
    if isinstance(answer, State):
        if answer.value == MISSING:  # only Bluetooth can be
            return "The phone finds no Bluetooth adapter."
        if name == "bluetoothscan":
            return 'Bluetooth is off. Send "fmd bluetooth on" first.'
        # The same words as after setting it.
        return done(name, (answer.value,))
    if isinstance(answer, Network):
        return _network(answer)
    if isinstance(answer, Devices):
        return _devices(answer)
    raise TypeError("an SMS cannot carry this answer")


def _network(answer):
    lines = [f"{_LINKS[a.link]}: {a.address}"
             for a in answer.addresses[:MAX_ADDRESSES]]
    if not lines:
        lines.append("Not connected.")
    if answer.nearby is None:
        lines.append("Wi-Fi is off.")
    elif not answer.nearby:
        lines.append("No Wi-Fi network nearby.")
    else:
        lines.append("Wi-Fi nearby: ")
        return alphabet.fit("\n".join(lines), answer.nearby)
    return "\n".join(lines)


def _devices(answer):
    unnamed = answer.unnamed
    if not answer.names:
        return ("No Bluetooth device nearby." if not unnamed else
                f"Bluetooth devices nearby: {unnamed}, none with a name.")
    return alphabet.fit("Bluetooth nearby: ", answer.names,
                        f"\nWithout a name: {unnamed}" if unnamed else "")


def location(fix, last_known=False):
    """`fix` is a reperio.fmd.items.Location. One SMS: the position
    with its accuracy, when it was found, the battery and a map link."""
    lat, lon = f"{fix.lat:.5f}", f"{fix.lon:.5f}"
    where = f"{lat}, {lon}"
    if fix.accuracy is not None:
        where += f" ({_distance(fix.accuracy)})"
    facts = time.strftime("%Y-%m-%d %H:%M", time.localtime(fix.date / 1000))
    if fix.bat >= 0:
        facts += f", battery {fix.bat}%"
    return "\n".join([
        ("Last known: " if last_known else "") + where, facts,
        f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}"])


def _distance(metres):
    return (f"within {metres / 1000:.0f} km" if metres >= 1000
            else f"within {metres:.0f} m")
