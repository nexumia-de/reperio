"""What an update brought: the toast on the first window after it, not
used up by the start at login, and the menu entry (in a child process, as
in test_application_bus.py; the metainfo is the test's)."""
import os

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from phosh_toolkit.settings import JsonStore  # noqa: E402
from phosh_toolkit.whats_new import Seen  # noqa: E402

from app_child import run_child  # noqa: E402
from private_bus import bus_address  # noqa: E402,F401
from reperio import APP_ID  # noqa: E402

METAINFO = """<component><releases>
<release version="0.5.0" date="2026-12-23"><description><ul>
<li>A new feature.</li></ul></description></release>
<release version="0.4.1" date="2026-12-17"><description><ul>
<li>A repaired thing.</li></ul></description></release>
</releases></component>"""

# Prints each toast, then "end"; with --service in ARGS the window is
# opened later, as from the app grid.
CHILD = r"""
import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib
from reperio import application
class Window(application.Window):
    def add_toast(self, toast):
        print(toast.get_title(), toast.get_action_name())
        super().add_toast(toast)
application.Window = Window
args = ARGS
app = application.Application()
app.hold()
def later():
    if "--service" in args:
        print("window", app.props.active_window is not None)
    app.activate()
    app.activate()
    print("end")
    app.quit()
GLib.timeout_add(500, later)
app.run(["reperio", *args])
"""

MENU_CHILD = r"""
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from reperio import application
app = application.Application()
app.register(None)
print(app.get_action_enabled("whats-new"))
menu = application.Window(app)._menu_button().get_menu_model()
for i in range(menu.get_n_items()):
    print(menu.get_item_attribute_value(i, "action").unpack())
"""

TOAST = "Updated to 0.5 app.whats-new"


@pytest.fixture
def start(bus_address, tmp_path, monkeypatch):  # noqa: F811
    """Starts the app with these arguments; the lines it printed."""
    # As if installed, in front of the system's folders: an installed app's
    # own notes, as inside the Flatpak, would win over SOURCE_METAINFO.
    share = tmp_path / "share"
    (share / "metainfo").mkdir(parents=True)
    (share / "metainfo" / f"{APP_ID}.metainfo.xml").write_text(METAINFO)
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    monkeypatch.setenv("XDG_DATA_DIRS", f"{share}:{system}")

    def run(*args):
        code = CHILD.replace("ARGS", repr(list(args)))
        return run_child(code, bus_address, tmp_path).splitlines()
    return run


@pytest.fixture
def kept(tmp_path):
    """What the user has had, kept by an older version of the app."""
    store = JsonStore(tmp_path / APP_ID / "whats-new.json", Seen)
    store.save(Seen("0.4.1"))
    return store


def test_one_toast_after_an_update(start, kept):
    assert start() == [TOAST, "end"]
    assert kept.load().version == "0.5.0"
    assert start() == ["end"]


def test_start_at_login_leaves_the_toast_for_the_window(start, kept):
    assert start("--service") == ["window False", TOAST, "end"]


def test_no_toast_on_a_fresh_install(start):
    assert start() == ["end"]


def test_menu_entry_above_about(bus_address, tmp_path):  # noqa: F811
    # With the notes of the source tree, so the action is enabled.
    out = run_child(MENU_CHILD, bus_address, tmp_path).splitlines()
    assert out == ["True", "win.preferences", "app.report-problem",
                   "app.whats-new", "app.about"]
