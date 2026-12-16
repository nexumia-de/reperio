"""The torch: the camera flash LED, switched through logind's
Session.SetBrightness on the system bus as Phosh's torch tile does
(src/torch-manager.c). The LED is the first in /sys/class/leds whose
name ends in ":flash" or ":torch", the names feedbackd's udev rules
know; on the Fairphone 6 it is "white:flash" (max 255). Checked from
the Flatpak on the phone (2026-12-16)."""
import os

from gi.repository import GLib

LEDS = "/sys/class/leds"
NAME = "org.freedesktop.login1"
USER = "/org/freedesktop/login1/user/self"
_SUFFIXES = (":flash", ":torch")


class Torch:
    def __init__(self, bus, leds=LEDS):
        self._bus = bus
        self._leds = leds

    def led(self):
        """The LED's name, or None when the phone has no torch."""
        try:
            names = sorted(os.listdir(self._leds))
        except OSError:
            return None
        return next((n for n in names if n.endswith(_SUFFIXES)), None)

    def available(self):
        return self.led() is not None and self._bus.has_owner(NAME)

    def max_brightness(self):
        return self._read("max_brightness")

    def brightness(self):
        return self._read("brightness")

    def set(self, value):
        # The Flatpak's process is not in the login session, so
        # session/auto may not resolve; the user's display session does.
        _, session = self._bus.get_property(
            NAME, USER, "org.freedesktop.login1.User", "Display")
        self._bus.call(NAME, session, "org.freedesktop.login1.Session",
                       "SetBrightness",
                       GLib.Variant("(ssu)", ("leds", self.led(), int(value))))

    def _read(self, attribute):
        with open(os.path.join(self._leds, self.led(), attribute)) as file:
            return int(file.read().strip())
