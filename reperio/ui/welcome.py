"""The first page: what the app needs, and the two ways to get it: a free
account on the FMD team's server (suggested) or the user's own server."""
from gi.repository import Adw, GObject, Gtk

from reperio.setup.config import HOSTED_SERVER, server_label


class WelcomePage(Adw.NavigationPage):
    __gsignals__ = {
        "hosted": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "own-server": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, menu_button):
        super().__init__(title="Welcome", tag="welcome")
        status = Adw.StatusPage(
            icon_name="find-location-symbolic",
            title="Find This Phone",
            description=(
                "Locate, ring and lock this phone from another device "
                "when it is lost. It needs an account on an FMD Server.\n\n"
                "The FMD team runs a free server. Locations and pictures "
                "are encrypted on this phone before they are sent."),
            vexpand=True)

        hosted = _button("Create Free Account", "suggested-action")
        hosted.set_tooltip_text(f"Create an account on "
                                f"{server_label(HOSTED_SERVER)}")
        hosted.connect("clicked", lambda *_: self.emit("hosted"))
        caption = Gtk.Label(label=f"on {server_label(HOSTED_SERVER)}, "
                                  "run by the FMD team",
                            wrap=True, justify=Gtk.Justification.CENTER)
        caption.add_css_class("caption")
        caption.add_css_class("dimmed")
        own = _button("Use Own Server", "flat")
        own.connect("clicked", lambda *_: self.emit("own-server"))

        actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                          margin_start=12, margin_end=12, margin_top=6,
                          margin_bottom=12)
        clamp = Adw.Clamp(maximum_size=400, child=actions)
        for widget in (hosted, caption, own):
            actions.append(widget)

        # The status page says what this is; "Welcome" adds nothing.
        header = Adw.HeaderBar(show_title=False)
        header.pack_end(menu_button)
        view = Adw.ToolbarView(content=status)
        view.add_top_bar(header)
        view.add_bottom_bar(clamp)
        self.set_child(view)


def _button(label, css):
    # Bottom bar buttons: plain, at least 44 px high (phosh-toolkit
    # docs/adaptive-libadwaita.md, rule 10).
    button = Gtk.Button(label=label, height_request=48)
    button.add_css_class(css)
    return button
