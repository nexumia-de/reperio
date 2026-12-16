"""`lock [message]`: lock the screen through Phosh. Phosh's lock screen
cannot show a text, so a message is not shown (docs/linux-mapping.md)."""


class Lock:
    def __init__(self, screensaver):
        self._screensaver = screensaver

    def available(self):
        if self._screensaver.available():
            return (True, "")
        return (False, "The shell offers no way to lock the screen.")

    def run(self, args):
        self._screensaver.lock()
        return None
