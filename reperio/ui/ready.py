"""The main page once the phone has an account or takes commands by SMS
(docs/design.md, "Main page"): a banner for a lasting problem, the headline whether this phone
can be found, what to do when it is lost, the remote commands and the
server's messages. Without an account the parts about the server are
missing and a row adds one. Settings and Sign Out are in the preferences
(ui/preferences.py)."""
from gi.repository import Adw, GLib, GObject, Gtk

from phosh_toolkit import closing

from reperio.setup.config import server_label
from reperio.ui import hero as hero_module
from reperio.ui.commands_group import CommandsGroup
from reperio.ui.keys_left import STILL_LOCKED, keys_left_banner
from reperio.ui.text import ago, escape, when

SERVER_PROBLEM = "The server could not be reached"
NO_AUTOSTART = "This phone stops being findable after a restart"
AUTOSTART_FAILED = "Could not turn on start at login"
SMS_NUMBER = "Send “fmd help” to this phone from an allowed number"
SMS_PASSWORD = "Send “fmd”, your password and “help” to this phone"
FAILING_LINE = "Commands arrive once the server can be reached again"
SMS_LINE = "By SMS, also without internet"
SMS_FAILING_LINE = "Commands arrive only by SMS until the server is back"
SMS_LOCKED_LINE = "Commands arrive only by SMS until the keyring is unlocked"
NO_MODEM_LINE = "No modem that can send SMS was found"
LOST_WEB = ("Open the web address on another device and sign in with your "
            "username and passphrase")
LOST_SMS = ("Send a command such as locate, ring or lock from another phone. "
            "The answer comes by SMS, too.")
KEYRING_LOCKED = "The keyring could not be unlocked"
LOCKED_LINE = "Commands arrive once the keyring is unlocked"
SESSION_ONLY = ("The keyring did not save the account. This phone can be "
                "found only until the next restart.")


class ReadyPage(Adw.NavigationPage):
    __gsignals__ = {
        "toast": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        # The keyring opened, but has no keys of the account.
        "no-account": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "add-account": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, config, menu_button, client=None):
        """`config` is the account's, None: only commands by SMS."""
        super().__init__(title="Find My Device", tag="ready")
        self._config = config
        self._client = client
        self._listener = None
        page = Adw.PreferencesPage()

        self.hero = hero_module.Hero()
        top = Adw.PreferencesGroup()
        top.add(self.hero)
        page.add(top)

        lost = Adw.PreferencesGroup(
            title="When It Is Lost",
            description=LOST_WEB if config is not None else LOST_SMS)
        if config is not None:
            self._add_account_rows(lost, config)
        self.sms_row = _property("By SMS", "")
        lost.add(self.sms_row)
        page.add(lost)

        self.commands = CommandsGroup(lambda text: self.emit("toast", text))
        page.add(self.commands)

        if config is None:
            page.add(self._web_group())

        self._messages = Adw.PreferencesGroup(
            title="Messages From the Server", visible=False)
        self._message_rows = []
        page.add(self._messages)

        self.server_banner = Adw.Banner(title=SERVER_PROBLEM,
                                        button_label="Try Again")
        self.server_banner.connect("button-clicked", self._try_again)
        self.keyring_banner = Adw.Banner(title=KEYRING_LOCKED,
                                         button_label="Unlock")
        self.keyring_banner.connect("button-clicked", self._unlock)
        self.session_banner = Adw.Banner(title=SESSION_ONLY)
        self.autostart_banner = Adw.Banner(title=NO_AUTOSTART,
                                           button_label="Turn On")
        self.autostart_banner.connect("button-clicked", self._turn_on)

        header = Adw.HeaderBar()
        header.pack_end(menu_button)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(header)
        view.add_top_bar(self.keyring_banner)
        if config is None:
            view.add_top_bar(keys_left_banner(client, self))
        view.add_top_bar(self.server_banner)
        view.add_top_bar(self.session_banner)
        view.add_top_bar(self.autostart_banner)
        self.set_child(view)

        self._timer = 0
        self.connect("realize", self._on_realize)
        self.connect("unrealize", self._on_unrealize)
        self._on_realize()

    def _add_account_rows(self, group, config):
        web = _property("Web Address", server_label(config.server))
        web.set_activatable(True)
        web.add_suffix(Gtk.Image(
            icon_name="adw-external-link-symbolic",
            accessible_role=Gtk.AccessibleRole.PRESENTATION))
        web.set_tooltip_text("Open in the Browser")
        web.connect("activated", self._open_web)
        group.add(web)
        username = _property("Username", config.username)
        username.set_subtitle_selectable(True)
        group.add(username)

    def _web_group(self):
        group = Adw.PreferencesGroup(title="On the Web")
        self.add_account_row = Adw.ActionRow(
            title="Add Account…", activatable=True,
            subtitle="Find this phone on a map in a web browser")
        self.add_account_row.add_suffix(Gtk.Image(
            icon_name="go-next-symbolic",
            accessible_role=Gtk.AccessibleRole.PRESENTATION))
        self.add_account_row.connect(
            "activated", lambda *_: self.emit("add-account"))
        group.add(self.add_account_row)
        return group

    def _on_realize(self, *_):
        if self._client is not None and self._listener is None:
            self._listener = self._client.connect(self._refresh)
        if not self._timer:
            self._timer = GLib.timeout_add_seconds(30, self._tick)
        self._refresh()

    def _on_unrealize(self, *_):
        if self._listener is not None:
            self._client.disconnect(self._listener)
            self._listener = None
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _tick(self):
        self._refresh()
        return True

    # State

    def _service(self):
        return self._client.service if self._client is not None else None

    def _refresh(self):
        if closing.closed(self):
            return
        service = self._service()
        locked = self._client is not None and self._client.locked
        # True, False or None: not known yet.
        sms = (self._client.sms_reachable if self._client is not None
               else False)
        self.hero.show(*self._headline(service, locked, sms))
        self.keyring_banner.set_revealed(locked)
        self.session_banner.set_revealed(
            service is not None and self._client.session_only)
        self.server_banner.set_revealed(
            service is not None and bool(service.problem))
        self.autostart_banner.set_revealed(
            (service is not None or sms is not False)
            and not self._client.autostart_enabled())
        self._show_sms()
        self.commands.fill(self._client.commands
                           if service is not None or sms is not False
                           else None)
        self._fill_messages(service)

    def _headline(self, service, locked, sms):
        """(state, line) for the headline."""
        found, failing = hero_module.CONNECTED, hero_module.FAILING
        if locked:
            return (found, SMS_LOCKED_LINE) if sms else (failing, LOCKED_LINE)
        if service is not None and service.problem:
            return ((found, SMS_FAILING_LINE) if sms
                    else (failing, FAILING_LINE))
        if service is not None and service.last_contact is not None:
            return found, f"Last contact {ago(service.last_contact)}"
        if self._config is None and sms is not None:
            return (found, SMS_LINE) if sms else (failing, NO_MODEM_LINE)
        return hero_module.STARTING, ""

    def _show_sms(self):
        config = (self._client.sms_config() if self._client is not None
                  else None)
        self.sms_row.set_visible(
            config is not None and config.usable
            and (self._config is None
                 or self._client.sms_modem_present is not False))
        if config is not None:
            self.sms_row.set_subtitle(SMS_NUMBER if config.numbers
                                      else SMS_PASSWORD)

    def _fill_messages(self, service):
        for row in self._message_rows:
            self._messages.remove(row)
        self._message_rows = []
        messages = service.messages if service is not None else []
        for millis, _code, text in reversed(messages[-5:]):
            row = Adw.ActionRow(title=escape(text or "No text"),
                                subtitle=when(millis / 1000) if millis
                                else "")
            self._messages.add(row)
            self._message_rows.append(row)
        self._messages.set_visible(bool(self._message_rows))

    # Actions

    def _try_again(self, *_):
        self.server_banner.set_sensitive(False)
        self._client.check_now(self._checked)

    def _checked(self):
        if not closing.closed(self):
            self.server_banner.set_sensitive(True)

    def _unlock(self, *_):
        # Opens the keyring's password prompt again.
        self.keyring_banner.set_sensitive(False)
        self._client.start_saved(self._unlock_done)

    def _unlock_done(self, config):
        if not closing.closed(self):
            self.keyring_banner.set_sensitive(True)
            self._refresh()
        if config is None:
            self.emit("no-account")
        elif self._client.locked:
            self.emit("toast", STILL_LOCKED)

    def _turn_on(self, *_):
        if not self._client.enable_autostart():
            self.emit("toast", AUTOSTART_FAILED)
        self._refresh()

    def _open_web(self, *_):
        Gtk.UriLauncher(uri=self._config.server).launch(
            self.get_root(), None, None)


def _property(title, value):
    row = Adw.ActionRow(title=escape(title), subtitle=escape(value))
    row.add_css_class("property")
    return row
