"""`ring [long|<seconds>]`: ring loudly, also in silent mode, through
feedbackd; 30 s, `long` 3 min, a number of seconds up to 5 min, as FMD
Android (commands/RingCommand.kt at fmd-android 39b8e003). Returns at
once; feedbackd ends the sound. stop() ends it early."""
DEFAULT_SECONDS = 30
LONG_SECONDS = 3 * 60
MAX_SECONDS = 5 * 60


class Ring:
    def __init__(self, feedback):
        self._feedback = feedback
        self._event = None

    def available(self):
        if self._feedback.available():
            return (True, "")
        return (False, "The phone's feedback service (feedbackd) is not "
                       "running.")

    def run(self, args):
        self._event = self._feedback.trigger(seconds(args))
        return None

    def stop(self):
        event, self._event = self._event, None
        if event is not None:
            self._feedback.stop(event)


def seconds(args):
    if not args:
        return DEFAULT_SECONDS
    if args[0] == "long":
        return LONG_SECONDS
    return max(1, min(int(args[0]), MAX_SECONDS))
