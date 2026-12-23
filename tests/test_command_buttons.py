"""Test turns into Stop while a test runs and Stop ends it at once; the
silent mode dialog offers Allow Ringing only when the setting can be
changed, and the manual way with the app ID otherwise."""
import os
import threading

import pytest

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib
    from reperio.ui import silent_mode
    from reperio.ui.silent_mode import SilentModeButton
    from reperio.ui.test_button import RunTestButton
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)


def wait_for(condition, seconds=5):
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + seconds * 1_000_000
    while not condition():
        assert GLib.get_monotonic_time() < deadline, "timed out"
        context.iteration(False)


class Blocking:
    """A command whose run() waits for `done`, like Flash and Locate."""

    def __init__(self):
        self.ended = None

    def run(self, args, done):
        self.ended = done.wait(5)
        return None


class Ringing:
    """Rings from the end of run(), which waits for `begin`."""

    def __init__(self):
        self.args = None
        self.stops = 0
        self.ringing = False
        self.begin = threading.Event()
        self.begin.set()

    def run(self, args):
        self.begin.wait(5)
        self.args = args
        self.ringing = True
        return None

    def stop(self):
        self.stops += 1
        self.ringing = False


@pytest.fixture(autouse=True)
def adw():
    Adw.init()


def test_stop_ends_a_running_test_at_once():
    toasts = []
    command = Blocking()
    button = RunTestButton(command, "flash", "Flash", toasts.append)
    button.emit("clicked")
    assert button.get_label() == "Stop"
    button.emit("clicked")
    assert button.get_label() == "Test"
    wait_for(lambda: toasts)
    assert command.ended is True and toasts == ["Test stopped"]
    assert button.get_sensitive()


def test_ring_test_shows_stop_while_ringing():
    toasts = []
    command = Ringing()
    button = RunTestButton(command, "ring", "Ring", toasts.append,
                           lambda: "Silent? Tap the info button")
    button.emit("clicked")
    wait_for(lambda: toasts)
    assert command.args == ("5",)
    assert toasts == ["Silent? Tap the info button"]
    assert button.get_label() == "Stop"
    button.emit("clicked")
    wait_for(lambda: len(toasts) == 2)
    assert command.stops == 1 and button.get_label() == "Test"
    assert toasts[-1] == "Ringing stopped"
    assert button.get_sensitive()


def test_stop_before_the_ring_began_still_ends_it():
    toasts = []
    command = Ringing()
    command.begin.clear()
    button = RunTestButton(command, "ring", "Ring", toasts.append)
    button.emit("clicked")
    button.emit("clicked")
    assert not button.get_sensitive()
    threading.Timer(0.2, command.begin.set).start()
    wait_for(lambda: toasts)
    assert command.args == ("5",) and not command.ringing
    assert toasts == ["Ringing stopped"]
    assert button.get_label() == "Test" and button.get_sensitive()


class Apps:
    def __init__(self, allowed, can_allow=True):
        self._allowed = allowed
        self._can_allow = can_allow
        self.allows = 0

    def allowed(self):
        return self._allowed

    def can_allow(self):
        return self._can_allow

    def allow(self):
        self.allows += 1
        self._allowed = True


def dialog_of(button, monkeypatch):
    shown = []
    monkeypatch.setattr(Adw.AlertDialog, "present",
                        lambda dialog, parent: shown.append(dialog))
    # As on the main page: without a window no dialog comes.
    window = Adw.Window(content=button)
    button.emit("clicked")
    wait_for(lambda: shown)
    window.destroy()
    return shown[0]


def test_allow_ringing_adds_the_app(monkeypatch):
    toasts = []
    apps = Apps(False)
    button = SilentModeButton(toasts.append, apps)
    wait_for(lambda: button.note())
    dialog = dialog_of(button, monkeypatch)
    assert dialog.get_body() == silent_mode.ASK
    assert dialog.get_default_response() == "allow"
    dialog.emit("response", "allow")
    wait_for(lambda: toasts)
    assert apps.allows == 1 and button.note() == ""
    assert toasts == ["Can now ring in silent mode"]


def test_already_allowed_only_says_so(monkeypatch):
    button = SilentModeButton(lambda text: None, Apps(True))
    dialog = dialog_of(button, monkeypatch)
    assert dialog.get_body() == silent_mode.ALLOWED
    assert not dialog.has_response("allow")


def test_without_access_shows_the_manual_way(monkeypatch):
    button = SilentModeButton(lambda text: None, Apps(None, False))
    dialog = dialog_of(button, monkeypatch)
    assert dialog.get_body() == silent_mode.MANUAL
    assert not dialog.has_response("allow")
    assert dialog.get_extra_child() is not None
