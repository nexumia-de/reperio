"""The main window: for now only the "Not set up" page."""
from gi.repository import Adw, Gio, Gtk

from reperio import APP_NAME


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(360, 720)
        self.set_size_request(360, 294)

        menu = Gio.Menu()
        menu.append("Report a Problem…", "app.report-problem")
        menu.append("About Find My Device", "app.about")

        header = Adw.HeaderBar()
        header.pack_end(Gtk.MenuButton(
            icon_name="open-menu-symbolic", menu_model=menu,
            tooltip_text="Main Menu"))

        status = Adw.StatusPage(
            icon_name="find-location-symbolic",
            title="Not Set Up",
            description="Connect this phone to an FMD Server to find it "
                        "when it is lost.",
        )
        view = Adw.ToolbarView(content=status)
        view.add_top_bar(header)
        self.set_content(view)
