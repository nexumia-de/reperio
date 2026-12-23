"""The phone's sound profile: feedbackd's `Profile` property ("full",
"quiet" for vibration only, "silent"), the setting Phosh's feedback
quick setting switches. Writable over D-Bus from the Flatpak (checked
on the phone 2026-12-16)."""
from gi.repository import GLib

NAME = "org.sigxcpu.Feedback"
PATH = "/org/sigxcpu/Feedback"
INTERFACE = "org.sigxcpu.Feedback"
PROFILES = ("full", "quiet", "silent")


class SoundProfile:
    def __init__(self, bus):
        self._bus = bus

    def available(self):
        return self._bus.has_owner(NAME)

    def get(self):
        profile = self._bus.get_property(NAME, PATH, INTERFACE, "Profile")
        if profile not in PROFILES:
            raise ValueError("unknown sound profile")
        return profile

    def set(self, profile):
        if profile not in PROFILES:
            raise ValueError(profile)
        self._bus.set_property(NAME, PATH, INTERFACE, "Profile",
                               GLib.Variant("s", profile))
