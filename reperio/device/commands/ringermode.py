"""`ringermode [normal|vibrate|silent]`: set the sound profile; normal
is feedbackd's "full", vibrate its "quiet". Without an argument FMD
only answers the current mode as text, which FMD Server cannot carry
yet (docs/fmd-commands.md): nothing to do."""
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
