"""The account form: create an account or sign in, on the FMD team's
server or on the user's own. The work runs in a worker thread
(reperio.setup.connect); success emits "done" with the config."""
from gi.repository import Adw, GObject, Gtk, Pango

from phosh_toolkit import closing, tasks
from phosh_toolkit.widgets import spinner

from reperio.setup import connect
from reperio.setup.config import (HOSTED_POLICY, HOSTED_SERVER,
                                  AccountConfig, InvalidServer,
                                  normalize_server, server_label)


class AccountPage(Adw.NavigationPage):
    __gsignals__ = {
        "done": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }

    def __init__(self, hosted, connect_fn=None):
        super().__init__(title=("Free Account" if hosted
                                else "Own Server"), tag="account")
        self._hosted = hosted
        self._connect = connect_fn or connect.connect
        self._busy = False

        create = Gtk.ToggleButton(label="New Account", active=True,
                                  hexpand=True, height_request=44)
        login = Gtk.ToggleButton(label="Existing Account", group=create,
                                 hexpand=True, height_request=44)
        self._create = create
        create.connect("toggled", lambda *_: self._update_mode())
        mode = Gtk.Box(homogeneous=True)
        mode.add_css_class("linked")
        mode.append(create)
        mode.append(login)

        page = Adw.PreferencesPage()
        mode_group = Adw.PreferencesGroup()
        mode_group.add(mode)
        page.add(mode_group)

        self._server = Adw.EntryRow(title="Server Address")
        self._server.set_input_purpose(Gtk.InputPurpose.URL)
        if hosted:
            group = Adw.PreferencesGroup(
                title=server_label(HOSTED_SERVER),
                description=(
                    "Free, run by the FMD team. Use it only for your own "
                    "devices or with their user's permission. It keeps "
                    "the last 300 locations and 10 pictures; accounts "
                    "unused for two years may be deleted."))
            policy = Adw.ActionRow(title="Usage Policy", activatable=True)
            policy.add_suffix(Gtk.Image(icon_name="adw-external-link-symbolic"))
            policy.connect("activated", self._open_policy)
            group.add(policy)
            page.add(group)

        account = Adw.PreferencesGroup(title="Account")
        if not hosted:
            account.add(self._server)
        self._username = Adw.EntryRow(title="Username")
        self._passphrase = Adw.PasswordEntryRow(title="Passphrase")
        self._repeat = Adw.PasswordEntryRow(title="Repeat Passphrase")
        self._token = Adw.PasswordEntryRow(
            title="Registration Token (If Required)")
        for row in (self._username, self._passphrase, self._repeat):
            account.add(row)
        if not hosted:
            account.add(self._token)
        for row in (self._server, self._username, self._passphrase,
                    self._repeat, self._token):
            row.connect("changed", lambda *_: self._clear_message())
            row.connect("entry-activated", lambda *_: self._submit())
        self._note = Gtk.Label(wrap=True, xalign=0, margin_top=12)
        self._note.add_css_class("caption")
        self._note.add_css_class("dimmed")
        account.add(self._note)
        self._message = Gtk.Label(wrap=True, xalign=0, margin_top=6,
                                  visible=False, selectable=True,
                                  wrap_mode=Pango.WrapMode.WORD_CHAR)
        self._message.add_css_class("caption")
        self._message.add_css_class("error")
        account.add(self._message)
        page.add(account)

        # Plain, not pill, in the bottom bar (phosh-toolkit
        # docs/adaptive-libadwaita.md, rule 10).
        self._button = Gtk.Button(height_request=48)
        self._button.add_css_class("suggested-action")
        self._button.connect("clicked", lambda *_: self._submit())
        self._spinner = spinner()
        self._spinner.set_visible(False)
        bottom = Gtk.Box(spacing=12, margin_start=12, margin_end=12,
                         margin_top=6, margin_bottom=12)
        self._button.set_hexpand(True)
        bottom.append(self._button)
        bottom.append(self._spinner)

        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        view.add_bottom_bar(Adw.Clamp(maximum_size=400, child=bottom))
        self.set_child(view)
        self._update_mode()

    # Form

    def _creating(self):
        return self._create.get_active()

    def _update_mode(self):
        create = self._creating()
        self._repeat.set_visible(create)
        self._token.set_visible(create and not self._hosted)
        self._button.set_label("Create Account" if create else "Sign In")
        self._note.set_label(
            "Choose a username of letters, digits, “-” or “_”. The "
            "passphrase encrypts your data and cannot be reset: keep it "
            "safe." if create else
            "Sign in with the username and passphrase of an account made "
            "with FMD or Find My Device. This phone becomes its device.")
        self._clear_message()

    def _submit(self):
        if self._busy:
            return
        create = self._creating()
        server = HOSTED_SERVER
        if not self._hosted:
            try:
                server = normalize_server(self._server.get_text())
            except InvalidServer as e:
                return self._show(str(e), self._server)
        username = self._username.get_text().strip()
        passphrase = self._passphrase.get_text()
        if not username:
            return self._show("Enter a username", self._username)
        if not passphrase:
            return self._show("Enter a passphrase", self._passphrase)
        if create and passphrase != self._repeat.get_text():
            return self._show("The passphrases do not match", self._repeat)
        token = self._token.get_text().strip() if create else ""
        self._set_busy(True)
        config = AccountConfig(server=server, username=username)
        tasks.run(self._connect,
                  lambda result, error: self._finished(config, create, error),
                  server, username, passphrase, create, token)

    def _finished(self, config, create, error):
        self._busy = False
        if closing.closed(self):
            # Left with Back: an account that was made still counts.
            if error is None:
                self.emit("done", config)
            return
        self._set_busy(False)
        if error is not None:
            return self._show(connect.describe(error, create,
                                                hosted=self._hosted))
        self._passphrase.set_text("")
        self._repeat.set_text("")
        self.emit("done", config)

    def _set_busy(self, busy):
        self._busy = busy
        self._button.set_sensitive(not busy)
        self._spinner.set_visible(busy)

    def _show(self, message, row=None):
        self._clear_message()
        self._message.set_label(message)
        self._message.set_visible(True)
        # A label that appears is not read out by itself (GTK 4.14).
        if hasattr(self._message, "announce"):
            self._message.announce(
                message, Gtk.AccessibleAnnouncementPriority.HIGH)
        if row is not None:
            row.add_css_class("error")
            row.grab_focus()

    def _clear_message(self):
        self._message.set_visible(False)
        for row in (self._server, self._username, self._passphrase,
                    self._repeat, self._token):
            row.remove_css_class("error")

    def _open_policy(self, *_):
        Gtk.UriLauncher(uri=HOSTED_POLICY).launch(
            self.get_root(), None, None, None)
