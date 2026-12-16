"""The page once the phone has an account: which one, on which server,
and Log Out."""
from gi.repository import Adw, GLib, GObject, Gtk

from reperio.setup.config import server_label


class ReadyPage(Adw.NavigationPage):
    __gsignals__ = {
        "log-out": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, config, menu_button):
        super().__init__(title="Find My Device", tag="ready")
        status = Adw.StatusPage(
            icon_name="find-location-symbolic",
            title="Set Up",
            description=(f"This phone uses the account "
                         f"<b>{_escape(config.username)}</b> on "
                         f"{_escape(server_label(config.server))}."),
            vexpand=True)
        log_out = Gtk.Button(label="Log Out", halign=Gtk.Align.CENTER,
                             height_request=44)
        log_out.add_css_class("pill")
        log_out.connect("clicked", lambda *_: self.emit("log-out"))
        status.set_child(log_out)
        header = Adw.HeaderBar()
        header.pack_end(menu_button)
        view = Adw.ToolbarView(content=status)
        view.add_top_bar(header)
        self.set_child(view)


def _escape(text):
    return GLib.markup_escape_text(text)
