"""`ringermode [normal|vibrate|silent]`: set the sound profile; normal
is feedbackd's "full", vibrate its "quiet". Without an argument the
answer is the current mode (docs/fmd-commands.md)."""
from reperio.device.commands import State
from reperio.platform.sound_profile import PROFILES

MODES = {"normal": "full", "vibrate": "quiet", "silent": "silent"}
assert set(MODES.values()) == set(PROFILES)


class RingerMode:
    def __init__(self, profile):
        self._profile = profile

    def available(self):
        if self._profile.available():
            return (True, "")
        return (False, "The phone's feedback service (feedbackd) is not "
                       "running.")

    def run(self, args):
        if args:
            self._profile.set(MODES[args[0]])
            return None
        profile = self._profile.get()
        return [State(next(mode for mode, name in MODES.items()
                           if name == profile))]
