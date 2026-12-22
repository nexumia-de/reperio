""""Test" on a command row of the main page. While the test runs the
button reads "Stop" and ends it at once (docs/design.md, "Main page"):
Flash and Locate through the event their run() takes, so that a command
from the server running at the same time goes on; Ring through
Ring.stop(). Ring returns at once and rings for TEST_RING_SECONDS, so
Stop stays that long."""
import threading

from gi.repository import GLib, Gtk

from phosh_toolkit import tasks

TEST_RING_SECONDS = 5


class RunTestButton(Gtk.Button):
    def __init__(self, command, name, title, toast, ring_note=None):
        """`toast(text)` shows the result; `ring_note()` answers what
        the ring toast says instead, or "": both together are cut off
        at 360 px."""
        super().__init__(valign=Gtk.Align.CENTER)
        self._command = command
        self._name = name
        self._title = title
        self._toast = toast
        self._ring_note = ring_note or (lambda: "")
        self._running = False
        self._stopped = False
        self._run = None
        self._end = None
        self._ring_timer = 0
        self._show_test()
        self.connect("clicked", self._clicked)

    def _show_test(self):
        self._running = False
        self.set_label("Test")
        self.remove_css_class("destructive-action")
        self.update_property([Gtk.AccessibleProperty.LABEL],
                             [f"Test {self._title}"])

    def _show_stop(self):
        self._running = True
        self.set_label("Stop")
        self.add_css_class("destructive-action")
        self.update_property([Gtk.AccessibleProperty.LABEL],
                             [f"Stop Testing {self._title}"])

    def _clicked(self, _button):
        if self._running:
            self._stop()
        else:
            self._start()

    def _start(self):
        self._stopped = False
        self._show_stop()
        if self._name == "ring":
            args = ((str(TEST_RING_SECONDS),),)
        else:
            self._end = threading.Event()
            args = ((), self._end)
        self._run = tasks.run(
            lambda: list(self._command.run(*args) or ()), self._done)

    def _stop(self):
        self._stopped = True
        self._clear_ring_timer()
        self._show_test()
        # Sensitive again once the test has really ended.
        self.set_sensitive(False)
        if self._name == "ring":
            tasks.run(self._stop_ring, self._ring_stopped, self._run)
        else:
            self._end.set()

    def _stop_ring(self, run):
        # A stop before the ring has begun would end nothing.
        run.exception()
        self._command.stop()

    def _ring_stopped(self, _result, error):
        self.set_sensitive(True)
        self._toast("Ringing stopped" if error is None
                    else "The test could not be stopped")

    def _done(self, answers, error):
        if self._stopped:
            if self._name != "ring":
                self.set_sensitive(True)
                self._toast("Test stopped")
            return
        if error is not None:
            self._show_test()
            self._toast("The test failed")
        elif self._name == "ring":
            self._ring_timer = GLib.timeout_add_seconds(
                TEST_RING_SECONDS, self._ring_ended)
            self._toast(self._ring_note()
                        or f"Ringing for {TEST_RING_SECONDS} seconds")
        else:
            self._show_test()
            self._toast(_result_text(self._name, answers))

    def _ring_ended(self):
        self._ring_timer = 0
        self._show_test()
        return GLib.SOURCE_REMOVE

    def _clear_ring_timer(self):
        if self._ring_timer:
            GLib.source_remove(self._ring_timer)
            self._ring_timer = 0


def _result_text(name, answers):
    if name == "locate":
        accuracy = answers[0].accuracy if answers else None
        return "Location found" + (
            f", accurate to {accuracy:.0f} m" if accuracy else "")
    if name == "flash":
        return "The torch blinked"
    return "Test finished"
