"""Ringing through feedbackd (org.sigxcpu.Feedback on the session bus),
the service Phosh uses for ringtones and alarms. The `profile` hint
"full" makes it ring also while the phone is in silent or quiet mode
(libfeedback's lfb_event_set_feedback_profile sends the same hint)."""
from gi.repository import GLib

NAME = "org.sigxcpu.Feedback"
PATH = "/org/sigxcpu/Feedback"
INTERFACE = "org.sigxcpu.Feedback"
# The event of an alarm clock: a loud sound that repeats for the given
# time, vibration and LED where the phone has them; it plays with the
# PipeWire role "Alarm".
EVENT = "alarm-clock-elapsed"


class Feedback:
    def __init__(self, bus, app_id):
        self._bus = bus
        self._app_id = app_id

    def available(self):
        return self._bus.has_owner(NAME)

    def trigger(self, seconds):
        """Start ringing for `seconds`; returns the id for stop()."""
        hints = {"profile": GLib.Variant("s", "full"),
                 "important": GLib.Variant("b", True)}
        reply = self._bus.call(
            NAME, PATH, INTERFACE, "TriggerFeedback",
            GLib.Variant("(ssa{sv}i)", (self._app_id, EVENT, hints,
                                        int(seconds))))
        return reply[0]

    def stop(self, event_id):
        self._bus.call(NAME, PATH, INTERFACE, "EndFeedback",
                       GLib.Variant("(u)", (event_id,)))
