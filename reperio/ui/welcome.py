"""The first page: the ways to make this phone findable: a free account
on the FMD team's server (suggested), the user's own server, or commands
by SMS without an account. While SMS commands are on, the main page
opens it without the last one, to add an account."""
from gi.repository import Adw, GObject, Gtk

from reperio.setup.config import HOSTED_SERVER, server_label
from reperio.ui.keys_left import keys_left_banner

WELCOME = ("Locate, ring and lock this phone from another device when it is "
           "lost: on the web with an account on an FMD Server, or by SMS "
           "without one.\n\n")
ADDING = ("With an account on an FMD Server you see this phone on a map in "
          "a web browser. Commands by SMS go on.\n\n")
SERVER = ("The FMD team runs a free server. Locations and pictures are "
          "encrypted on this phone before they are sent.")


class WelcomePage(Adw.NavigationPage):
    __gsignals__ = {
        "hosted": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "own-server": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "sms": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "toast": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, menu_button, client, adding=False):
        """`adding`: an account beside the commands by SMS; the main page
        below has the banner then."""
        super().__init__(title="Add Account" if adding else "Welcome",
                         tag="add-account" if adding else "welcome")
        status = Adw.StatusPage(
            icon_name="find-location-symbolic",
            title="Find It on the Web" if adding else "Find This Phone",
            description=(ADDING if adding else WELCOME) + SERVER,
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
        if not adding:
            sms = _button("Use SMS Only", "flat")
            sms.connect("clicked", lambda *_: self.emit("sms"))
            actions.append(sms)

        # The status page says what this is; "Welcome" adds nothing.
        header = Adw.HeaderBar(show_title=False)
        header.pack_end(menu_button)
        view = Adw.ToolbarView(content=status)
        view.add_top_bar(header)
        if not adding:
            view.add_top_bar(keys_left_banner(client, self))
        view.add_bottom_bar(clamp)
        self.set_child(view)


def _button(label, css):
    # Bottom bar buttons: plain, at least 44 px high (phosh-toolkit
    # docs/adaptive-libadwaita.md, rule 10).
    button = Gtk.Button(label=label, height_request=48)
    button.add_css_class(css)
    return button
