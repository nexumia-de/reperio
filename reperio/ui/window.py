"""The main window: one Adw.NavigationView with the setup pages (welcome,
account form) or, once set up, the main page. Which one shows depends
on the saved account (reperio.setup.config) and its keys in the keyring,
which the client reads (reperio.client); opening a window asks a locked
keyring again. The window action `win.preferences` opens the
preferences, where Sign Out and Delete Account are."""
from functools import partial

from gi.repository import Adw, Gio, Gtk

from phosh_toolkit.widgets import loading_page

from reperio import APP_NAME
from reperio.client import Client
from reperio.setup import appearance as setup_appearance
from reperio.setup import config as setup_config
from reperio.setup import connect
from reperio.ui import delete_account
from reperio.ui.account_page import AccountPage
from reperio.ui.preferences import PreferencesDialog
from reperio.ui.ready import ReadyPage
from reperio.ui.welcome import WelcomePage


class Window(Adw.ApplicationWindow):
    def __init__(self, app, store=None, keys=None, client=None,
                 appearance=None):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(360, 720)
        self.set_size_request(360, 294)
        self._store = store or setup_config.store()
        self._client = client or getattr(app, "client", None) or Client(
            self._store, keys)
        self._appearance = appearance or setup_appearance.store()
        preferences = Gio.SimpleAction.new("preferences", None)
        preferences.connect("activate", lambda *_: self.show_preferences())
        self.add_action(preferences)
        self._preferences = None
        self._nav = Adw.NavigationView()
        self._toasts = Adw.ToastOverlay(child=self._nav)
        self.set_content(self._toasts)
        loading = Adw.NavigationPage(title=APP_NAME, child=loading_page())
        self._nav.replace([loading])
        self._client.start_saved(self._state_read)

    def _menu_button(self):
        menu = Gio.Menu()
        menu.append("Preferences", "win.preferences")
        menu.append("Report a Problem…", "app.report-problem")
        menu.append("About Find My Device", "app.about")
        return Gtk.MenuButton(icon_name="open-menu-symbolic",
                              menu_model=menu, tooltip_text="Main Menu")

    # State

    def _state_read(self, config):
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
        # The client's own KeyStore: keys the keyring refuses are only in
        # that object's memory.
        page = AccountPage(hosted, partial(connect.connect,
                                           keys=self._client.keys))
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
        if self._preferences is not None:
            # Opened without an account: it lacks the account groups.
            self._preferences.force_close()
            self._preferences = None
        self._show_ready(config)

    def _show_ready(self, config):
        ready = ReadyPage(config, self._menu_button(), self._client)
        ready.connect("toast", lambda _page, text: self._toasts.add_toast(
            Adw.Toast(title=text)))
        ready.connect("no-account", lambda *_: self._show_welcome())
        self._nav.replace([ready])

    def show_preferences(self):
        if self._preferences is not None:
            self._preferences.present(self)
            return self._preferences
        dialog = PreferencesDialog(self._appearance, self._client)
        dialog.connect("sign-out", self._confirm_sign_out)
        dialog.connect("delete-account", self._confirm_delete)
        dialog.connect("closed", self._preferences_closed)
        self._preferences = dialog
        dialog.present(self)
        return dialog

    def _preferences_closed(self, dialog):
        if self._preferences is dialog:
            self._preferences = None

    def _confirm_sign_out(self, dialog):
        alert = Adw.AlertDialog(
            heading="Sign Out?",
            body=("This phone can then no longer be found. The account "
                  "stays on the server."))
        alert.add_response("cancel", "Cancel")
        alert.add_response("sign-out", "Sign Out")
        alert.set_response_appearance("sign-out",
                                      Adw.ResponseAppearance.DESTRUCTIVE)
        alert.set_close_response("cancel")
        alert.connect("response", self._sign_out_response)
        alert.present(dialog)

    def _sign_out_response(self, _alert, response):
        if response == "sign-out":
            self.sign_out()

    def sign_out(self):
        self._client.log_out()
        self._account_gone()

    def _account_gone(self):
        if self._preferences is not None:
            self._preferences.force_close()
            self._preferences = None
        self._show_welcome()

    def _confirm_delete(self, dialog):
        delete_account.confirm(dialog, self._client.config,
                               self.delete_account)

    def delete_account(self):
        # The question can outlive the preferences below it.
        preferences = self._preferences or self.show_preferences()
        preferences.set_deleting(True)

        def finished(error):
            preferences.set_deleting(False)
            if error is not None:
                delete_account.failed(preferences, error)
                return
            self._account_gone()
            self._toasts.add_toast(Adw.Toast(title="Account deleted"))
        self._client.delete_account(finished)
