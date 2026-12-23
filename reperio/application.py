"""The Adw.Application: shows the window on activation and, with
--service (the autostart entry), stays alive without a window
(Gio.Application.hold). Once an account is set up or commands by SMS are
on, the device client runs in this process; closing the window does not
stop it. When the
keyring stays locked at login, the process stays and says so. The
UnifiedPush connector is exported while the app registers on the
session bus, before it owns its name, so a distributor that starts the
app by D-Bus activation finds it (data/de.nexumia.Reperio.service).
The first window after an update says what is new."""
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from phosh_toolkit import (  # noqa: E402
    feedback, release_notes, style, whats_new)

from reperio import APP_NAME, REPO, app_id, is_devel, version_label  # noqa: E402
from reperio.client import Client  # noqa: E402
from reperio.device.wakeup.unifiedpush import connector  # noqa: E402
from reperio.platform.keyring_notice import KeyringNotice  # noqa: E402
from reperio.platform.ring_notice import RingNotice  # noqa: E402
from reperio.setup import appearance  # noqa: E402
from reperio.ui.style import load_css  # noqa: E402
from reperio.ui.window import Window  # noqa: E402

SUPPORT_URL = "https://liberapay.com/suitably"
# The release notes for a run from the source tree; the installed app
# reads those of its own id.
SOURCE_METAINFO = (Path(__file__).resolve().parent.parent / "data"
                   / "de.nexumia.Reperio.metainfo.xml")


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=app_id(),
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.add_main_option("service", 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             "Run without a window until stopped", None)
        self._held = False
        self.client = None
        self.whats_new = None
        self._quiet_start = False
        self._bus = None
        self._connector_ids = []

    def do_handle_local_options(self, options):
        if options.contains("service") and not self._held:
            self.hold()
            self._held = True
            self._quiet_start = True
        return -1

    def do_dbus_register(self, connection, object_path):
        if not Adw.Application.do_dbus_register(self, connection,
                                                object_path):
            return False
        self._bus = connection
        self._connector_ids = connector.export(connection, self)
        return True

    def do_dbus_unregister(self, connection, object_path):
        connector.unexport(connection, self._connector_ids)
        self._connector_ids = []
        Adw.Application.do_dbus_unregister(self, connection, object_path)

    # The connector's handler; calls before the client exists are lost,
    # but the client registers and checks at once when it starts.

    def new_endpoint(self, token, endpoint):
        if self.client is not None:
            self.client.new_endpoint(token, endpoint)

    def unregistered(self, token):
        if self.client is not None:
            self.client.unregistered(token)

    def message(self, token):
        if self.client is not None:
            self.client.message(token)

    def do_startup(self):
        Adw.Application.do_startup(self)
        load_css()
        style.apply(appearance.store().load().style)
        self.set_accels_for_action("win.preferences", ["<Control>comma"])
        feedback.install(self, repo=REPO, app_name=APP_NAME,
                         version=version_label())
        self.whats_new = whats_new.install(self, source=SOURCE_METAINFO)
        about = Gio.SimpleAction.new("about", None)
        about.connect("activate", self._show_about)
        self.add_action(about)
        self.client = Client(bus=self._bus,
                             service_name=self.get_application_id())
        notice = RingNotice(self, self.client.stop_ring)
        self.client.ring_changed = notice.changed
        self._keyring_notice = KeyringNotice(self)
        self.client.connect(self._client_changed)
        self.client.start_saved()

    def do_activate(self):
        if self._quiet_start:  # the autostart entry: no window
            self._quiet_start = False
            return
        window = self.props.active_window
        if window is None:
            window = Window(self)
            if is_devel():
                window.add_css_class("devel")
        window.present()
        # Shows its toast once, on the first start after an update.
        self.whats_new.announce(window.add_toast)

    def _client_changed(self):
        # Keep the process (and the device client) alive without a
        # window while the client needs it: an account, also when its
        # keys are in a locked keyring, or commands by SMS. Let it end
        # after log out, or when it was started at login for nothing.
        self._keyring_notice.update(
            self.client.locked, self.props.active_window is not None,
            by_sms=self.client.sms_reachable)
        needed = self.client.needed
        if needed and not self._held:
            self.hold()
            self._held = True
        elif not needed and self._held:
            self._held = False
            self.release()

    def _show_about(self, *_):
        version = version_label()
        dialog = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon=self.get_application_id(),
            developer_name="suitably",
            version=version,
            website=f"https://github.com/{REPO}",
            issue_url=feedback.issue_url(REPO, version),
            license_type=Gtk.License.GPL_3_0,
        )
        dialog.add_link("Support Development", SUPPORT_URL)
        release_notes.add_to(dialog, self.get_application_id(),
                             source=SOURCE_METAINFO)
        dialog.present(self.props.active_window)
