""""Test" on a command row of the main page. While the test runs the
button reads "Stop" and ends it at once: Ring through Ring.stop(),
Flash and Locate through their stop() (docs/design.md, "Main page").
Ring returns at once and rings for TEST_RING_SECONDS, so Stop stays
that long."""
from gi.repository import GLib, Gtk

from phosh_toolkit import tasks

TEST_RING_SECONDS = 5


class RunTestButton(Gtk.Button):
    def __init__(self, command, name, title, toast, ring_note=None):
        """`toast(text)` shows the result; `ring_note()` answers a
        sentence added to the ring toast, or ""."""
        super().__init__(valign=Gtk.Align.CENTER)
        self._command = command
        self._name = name
        self._title = title
        self._toast = toast
        self._ring_note = ring_note or (lambda: "")
        self._running = False
        self._stopped = False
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
        args = (str(TEST_RING_SECONDS),) if self._name == "ring" else ()
        tasks.run(lambda: list(self._command.run(args) or ()), self._done)

    def _stop(self):
        self._stopped = True
        self._clear_ring_timer()
        self._show_test()
        # Locate and Flash end their run(), which re-enables the button.
        self.set_sensitive(self._name == "ring")
        tasks.run(self._command.stop, self._stop_done)

    def _stop_done(self, _result, error):
        if error is not None:
            self._toast("The test could not be stopped")
        elif self._name == "ring":
            self._toast("Ringing stopped")

    def _done(self, answers, error):
        self.set_sensitive(True)
        if self._stopped:
            if self._name != "ring":
                self._toast("Test stopped")
            return
        if error is not None:
            self._show_test()
            self._toast("The test failed")
        elif self._name == "ring":
            self._ring_timer = GLib.timeout_add_seconds(
                TEST_RING_SECONDS, self._ring_ended)
            note = self._ring_note()
            self._toast(f"Ringing for {TEST_RING_SECONDS} seconds"
                        + (f". {note}" if note else ""))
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
