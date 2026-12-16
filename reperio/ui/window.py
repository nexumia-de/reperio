"""The main window: one Adw.NavigationView with the setup pages (welcome,
account form) or, once set up, the ready page. Which one shows depends
on the saved account (reperio.setup.config) and its keys in the keyring,
read in a worker thread."""
from gi.repository import Adw, Gio, Gtk

from phosh_toolkit import tasks
from phosh_toolkit.widgets import loading_page

from reperio import APP_NAME
from reperio.client import Client
from reperio.fmd.keys import KeyStore
from reperio.setup import config as setup_config
from reperio.ui.account_page import AccountPage
from reperio.ui.ready import ReadyPage
from reperio.ui.welcome import WelcomePage


class Window(Adw.ApplicationWindow):
    def __init__(self, app, store=None, keys=None, client=None):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(360, 720)
        self.set_size_request(360, 294)
        self._store = store or setup_config.store()
        self._keys = keys or KeyStore()
        self._client = client or getattr(app, "client", None) or Client(
            self._store, self._keys)
        self._nav = Adw.NavigationView()
        self._toasts = Adw.ToastOverlay(child=self._nav)
        self.set_content(self._toasts)
        loading = Adw.NavigationPage(title=APP_NAME, child=loading_page())
        self._nav.replace([loading])
        tasks.run(self._read_state, self._state_read)

    def _menu_button(self):
        menu = Gio.Menu()
        menu.append("Report a Problem…", "app.report-problem")
        menu.append("About Find My Device", "app.about")
        return Gtk.MenuButton(icon_name="open-menu-symbolic",
                              menu_model=menu, tooltip_text="Main Menu")

    # State

    def _read_state(self):
        return self._client.read_config()

    def _state_read(self, config, error):
        if config is not None:
            self._client.start(config)
            self._show_ready(config)
        else:
            self._show_welcome()

    # Pages

    def _show_welcome(self):
        welcome = WelcomePage(self._menu_button())
        welcome.connect("hosted", lambda *_: self._push_account(True))
        welcome.connect("own-server", lambda *_: self._push_account(False))
        self._nav.replace([welcome])

    def _push_account(self, hosted):
        page = AccountPage(hosted)
        page.connect("done", self._account_done)
        self._nav.push(page)

    def _account_done(self, _page, config):
        try:
            self._store.save(config)
        except OSError:
            self._toasts.add_toast(Adw.Toast(
                title="The account could not be saved on this phone"))
            return
        self._client.start(config)
        self._show_ready(config)

    def _show_ready(self, config):
        ready = ReadyPage(config, self._menu_button(), self._client)
        ready.connect("log-out", self._confirm_log_out)
        ready.connect("toast", lambda _page, text: self._toasts.add_toast(
            Adw.Toast(title=text)))
        self._nav.replace([ready])

    def _confirm_log_out(self, *_):
        dialog = Adw.AlertDialog(
            heading="Log Out?",
            body=("This phone can then no longer be found. The account "
                  "stays on the server."))
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("log-out", "Log Out")
        dialog.set_response_appearance("log-out",
                                       Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.connect("response", self._log_out_response)
        dialog.present(self)

    def _log_out_response(self, _dialog, response):
        if response == "log-out":
            self._log_out()

    def _log_out(self):
        self._client.log_out()
        self._show_welcome()
