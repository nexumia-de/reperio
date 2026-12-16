"""Locking the screen through the shell's org.gnome.ScreenSaver on the
session bus, which Phosh serves (checked on the phone 2026-12-16)."""
NAME = "org.gnome.ScreenSaver"
PATH = "/org/gnome/ScreenSaver"
INTERFACE = "org.gnome.ScreenSaver"


class ScreenSaver:
    def __init__(self, bus):
        self._bus = bus

    def available(self):
        return self._bus.has_owner(NAME)

    def lock(self):
        self._bus.call(NAME, PATH, INTERFACE, "Lock")
