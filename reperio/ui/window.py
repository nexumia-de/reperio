"""The main window: one Adw.NavigationView with the setup pages (welcome,
account form) or, once set up, the main page. Which one shows depends
on the saved account (reperio.setup.config) and its keys in the keyring,
which the client reads (reperio.client), and without an account on
whether somebody may send commands by SMS; opening a window asks a
locked keyring again. The window action `win.preferences` opens the
preferences, where Sign Out and Delete Account are."""
import threading
from functools import partial

from gi.repository import Adw, Gio, GLib, Gtk

from phosh_toolkit import closing
from phosh_toolkit.widgets import loading_page

from reperio import APP_NAME
from reperio.client import Client
from reperio.setup import appearance as setup_appearance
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
        self._client = client or getattr(app, "client", None) or Client(
            store, keys)
        self._appearance = appearance or setup_appearance.store()
        preferences = Gio.SimpleAction.new("preferences", None)
        preferences.connect("activate", lambda *_: self.show_preferences())
        self.add_action(preferences)
        self._preferences = None
        self._nav = Adw.NavigationView()
        self._toasts = Adw.ToastOverlay(child=self._nav)
        self.set_content(self._toasts)
        # Frees closed pages and dialogs (docs/architecture.md, "Closed
        # pages"); pages are replaced with _replace_pages().
        self._closer = closing.Closer("reperio")
        self._closer.follow(self, self._nav)
        # The app runs on without a window: free a closed one too. Its
        # late answers ask closing.closed(self).
        self._closer.free_window(self)
        loading = Adw.NavigationPage(title=APP_NAME, child=loading_page())
        self._nav.replace([loading])
        # What the first page is made for: (the account, whether SMS
        # commands are on); None: still loading.
        self._home = None
        # Back from a page above the first one.
        self._nav.connect("popped", lambda *_: GLib.idle_add(
            self._client_changed))
        self._listener = None
        self.connect("realize", self._listen)
        self.connect("unrealize", self._unlisten)
        self._listen()
        self._client.start_saved(self._state_read)

    def _listen(self, *_):
        if self._listener is None:
            self._listener = self._client.connect(self._client_changed)

    def _unlisten(self, *_):
        if self._listener is not None:
            self._client.disconnect(self._listener)
            self._listener = None

    def _menu_button(self):
        menu = Gio.Menu()
        menu.append("Preferences", "win.preferences")
        menu.append("Report a Problem…", "app.report-problem")
        menu.append("What's New", "app.whats-new")
        menu.append("About Find My Device", "app.about")
        return Gtk.MenuButton(icon_name="open-menu-symbolic",
                              menu_model=menu, tooltip_text="Main Menu")

    # State

    def _state_read(self, _config):
        self._show_home()

    def _client_changed(self):
        """SMS commands turned on or off without an account: shows the
        other first page, but never takes a form away."""
        if (not closing.closed(self) and self._home is not None
                and self._client.config is None
                and self._nav.get_navigation_stack().get_n_items() == 1):
            self._show_home()
        return False

    # Pages

    def _show_home(self):
        """The first page for what is set up now."""
        if closing.closed(self):
            return
        config = self._client.config
        home = (config, self._client.sms_config().usable)
        if config is None and home == self._home \
                and self._nav.get_navigation_stack().get_n_items() == 1:
            return
        self._home = home
        if config is not None or home[1]:
            self._show_ready(config)
        else:
            welcome = self._welcome()
            welcome.connect("sms", lambda *_: self.show_preferences())
            self._replace_pages(welcome)

    def _replace_pages(self, page):
        """`page` instead of all pages. GTK 4.14 keeps a page that is
        taken away with the focus in it; the focus in a dialog stays."""
        focus = self.get_focus()
        if focus is not None and focus.is_ancestor(self._nav):
            self.set_focus(None)
        self._closer.replace(self._nav, [page])

    def _welcome(self, adding=False):
        welcome = WelcomePage(self._menu_button(), self._client, adding)
        welcome.connect("toast", self._toast)
        welcome.connect("hosted", lambda *_: self._push_account(True))
        welcome.connect("own-server", lambda *_: self._push_account(False))
        return welcome

    def add_toast(self, toast):
        if not closing.closed(self):
            self._toasts.add_toast(toast)

    def _toast(self, _page, text):
        self.add_toast(Adw.Toast(title=text))

    def _push_account(self, hosted):
        left = threading.Event()
        page = AccountPage(hosted, partial(self._client.sign_in, left))
        page.connect("done", self._account_done)
        # Back, or the window closed: a sign-in that still waits for a
        # Sign Out is given up.
        page.connect("unrealize", lambda *_: left.set())
        self._nav.push(page)

    def _account_done(self, _page, config):
        try:
            self._client.set_up(config)
        except OSError:
            self.add_toast(Adw.Toast(
                title="The account could not be saved on this phone"))
            return
        if self._preferences is not None:
            # Opened without an account: it lacks the account groups.
            self._preferences.force_close()
            self._preferences = None
        self._show_home()

    def _show_ready(self, config):
        ready = ReadyPage(config, self._menu_button(), self._client)
        ready.connect("toast", self._toast)
        ready.connect("no-account", lambda *_: self._show_home())
        ready.connect("add-account", lambda *_: self._nav.push(
            self._welcome(adding=True)))
        self._replace_pages(ready)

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

    def _found_after(self):
        """What the questions say about being found without the account."""
        if self._client.sms_reachable is not False:
            return "This phone can then be found only by SMS."
        return "This phone can then no longer be found."

    def _confirm_sign_out(self, dialog):
        alert = Adw.AlertDialog(
            heading="Sign Out?",
            body=f"{self._found_after()} The account stays on the server.")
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
        self._show_home()

    def _confirm_delete(self, dialog):
        delete_account.confirm(dialog, self._client.config,
                               self.delete_account, self._found_after())

    def delete_account(self):
        # The question can outlive the preferences below it.
        preferences = self._preferences or self.show_preferences()
        preferences.set_deleting(True)

        def finished(error):
            preferences.set_deleting(False)
            if closing.closed(self):
                return
            if error is not None:
                # Closed by force meanwhile: the window says it.
                delete_account.failed(
                    self if closing.closed(preferences) else preferences,
                    error)
                return
            self._account_gone()
            self.add_toast(Adw.Toast(title="Account deleted"))
        self._client.delete_account(finished)
