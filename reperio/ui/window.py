"""The main window: one Adw.NavigationView with the setup pages (welcome,
account form) or, once set up, the ready page. Which one shows depends
on the saved account (reperio.setup.config) and its keys in the keyring,
read in a worker thread."""
from gi.repository import Adw, Gio, Gtk

from phosh_toolkit import tasks
from phosh_toolkit.widgets import loading_page

from reperio import APP_NAME
from reperio.fmd.account import Account
from reperio.fmd.api import Api
from reperio.fmd.keys import KeyStore
from reperio.setup import config as setup_config
from reperio.setup.config import AccountConfig
from reperio.ui.account_page import AccountPage
from reperio.ui.ready import ReadyPage
from reperio.ui.welcome import WelcomePage


class Window(Adw.ApplicationWindow):
    def __init__(self, app, store=None, keys=None):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(360, 720)
        self.set_size_request(360, 294)
        self._store = store or setup_config.store()
        self._keys = keys or KeyStore()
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
        config = self._store.load()
        if not config.complete:
            return None
        has_keys = (self._keys.master_key() is not None
                    and self._keys.password_key() is not None)
        return config if has_keys else None

    def _state_read(self, config, error):
        if config is not None:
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
        self._show_ready(config)

    def _show_ready(self, config):
        ready = ReadyPage(config, self._menu_button())
        ready.connect("log-out", lambda *_: self._log_out(config))
        self._nav.replace([ready])

    def _log_out(self, config):
        account = Account(Api(config.server), config.username, self._keys)
        tasks.run(account.logout)
        self._store.save(AccountConfig())
        self._show_welcome()
