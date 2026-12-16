"""The state page once the phone has an account: whether the device
client reaches the server, which commands this phone can run and why
not, the Push setting, server messages, tests for locate and ring, and
Log Out
(docs/architecture.md, "UI")."""
import time

from gi.repository import Adw, GLib, GObject, Gtk

from phosh_toolkit import tasks

from reperio.setup import autostart
from reperio.setup.config import server_label

TEST_RING_SECONDS = 5
_TITLES = {"locate": "Locate", "ring": "Ring", "lock": "Lock"}


class ReadyPage(Adw.NavigationPage):
    __gsignals__ = {
        "log-out": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "toast": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, config, menu_button, client=None):
        super().__init__(title="Find My Device", tag="ready")
        self._config = config
        self._client = client
        self._listener = None
        page = Adw.PreferencesPage()

        account = Adw.PreferencesGroup(
            title="This Phone",
            description=("To find it, log in to "
                         f"{_escape(server_label(config.server))} with "
                         "this account and passphrase from any browser."))
        account.add(_row("Account", config.username))
        self._contact = _row("Last Contact", "")
        self._check = Gtk.Button(icon_name="view-refresh-symbolic",
                                 valign=Gtk.Align.CENTER,
                                 tooltip_text="Check Now")
        self._check.add_css_class("flat")
        self._check.connect("clicked", self._check_now)
        self._contact.add_suffix(self._check)
        account.add(self._contact)
        self._autostart = _row("Starts at Login", "")
        account.add(self._autostart)
        # Push: Automatic, each UnifiedPush distributor found, Off
        # (device/wakeup/unifiedpush/push.py).
        self._push_keys = []
        self._filling = False
        self._push_model = Gtk.StringList()
        self._push = Adw.ComboRow(title="Push", model=self._push_model,
                                  visible=False)
        self._push.connect("notify::selected", self._push_selected)
        account.add(self._push)
        open_web = Adw.ActionRow(title="Open Web Interface", activatable=True)
        open_web.add_suffix(Gtk.Image(icon_name="adw-external-link-symbolic"))
        open_web.connect("activated", self._open_web)
        account.add(open_web)
        page.add(account)

        self._commands = Adw.PreferencesGroup(
            title="Commands",
            description="What the web interface can do with this phone.")
        self._command_rows = []
        page.add(self._commands)

        self._messages = Adw.PreferencesGroup(title="Server Messages",
                                              visible=False)
        self._message_rows = []
        page.add(self._messages)

        log_out = Gtk.Button(label="Log Out", halign=Gtk.Align.CENTER,
                             height_request=44)
        log_out.add_css_class("pill")
        log_out.connect("clicked", lambda *_: self.emit("log-out"))
        bottom = Adw.PreferencesGroup()
        bottom.add(log_out)
        page.add(bottom)

        header = Adw.HeaderBar()
        header.pack_end(menu_button)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(header)
        self.set_child(view)

        if client is not None:
            self._listener = client.connect(self._refresh)
            self.connect("unrealize", self._on_unrealize)
        self._refresh()
        self._timer = GLib.timeout_add_seconds(30, self._tick)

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
        service = self._service()
        if service is None:
            contact = "Not running"
        elif service.problem:
            contact = service.problem
        elif service.last_contact is None:
            contact = "Connecting…"
        else:
            contact = _ago(service.last_contact)
        self._contact.set_subtitle(_escape(contact))
        self._autostart.set_subtitle(
            "Yes, it runs in the background" if self._autostart_enabled()
            else "No, the autostart entry could not be written")
        self._fill_push()
        self._fill_commands(service)
        self._fill_messages(service)

    def _fill_push(self):
        push = getattr(self._client, "push", None)
        self._push.set_visible(push is not None)
        if push is None:
            return
        choices = push.choices()
        keys = [key for key, _label in choices]
        self._filling = True
        try:
            if keys != self._push_keys:
                self._push_keys = keys
                self._push_model.splice(0, self._push_model.get_n_items(),
                                        [label for _key, label in choices])
            if push.choice in keys:
                self._push.set_selected(keys.index(push.choice))
        finally:
            self._filling = False
        self._push.set_subtitle(_escape(push.status()))

    def _push_selected(self, *_):
        if self._filling:
            return
        index = self._push.get_selected()
        if 0 <= index < len(self._push_keys):
            self._client.set_push_choice(self._push_keys[index])

    def _autostart_enabled(self):
        home = getattr(self._client, "_home", None)
        return autostart.enabled(home)

    def _fill_commands(self, service):
        for row in self._command_rows:
            self._commands.remove(row)
        self._command_rows = []
        if service is None:
            return
        for name, (available, reason) in service.commands.status().items():
            row = _row(_TITLES.get(name, name),
                       "Available" if available else reason)
            if available and name in ("locate", "ring"):
                test = Gtk.Button(label="Test", valign=Gtk.Align.CENTER)
                test.connect("clicked", self._test, name)
                row.add_suffix(test)
            self._commands.add(row)
            self._command_rows.append(row)

    def _fill_messages(self, service):
        for row in self._message_rows:
            self._messages.remove(row)
        self._message_rows = []
        messages = service.messages if service is not None else []
        for millis, _code, text in reversed(messages[-5:]):
            row = _row(text or "(no text)",
                       _ago(millis / 1000) if millis else "")
            self._messages.add(row)
            self._message_rows.append(row)
        self._messages.set_visible(bool(self._message_rows))

    # Actions

    def _check_now(self, *_):
        if self._client is None:
            return
        self._check.set_sensitive(False)
        self._client.check_now(lambda: self._check.set_sensitive(True))

    def _open_web(self, *_):
        Gtk.UriLauncher(uri=self._config.server).launch(
            self.get_root(), None, None)

    def _test(self, button, name):
        service = self._service()
        command = service.commands.get(name) if service else None
        if command is None:
            return
        button.set_sensitive(False)
        args = (str(TEST_RING_SECONDS),) if name == "ring" else ()

        def done(answers, error):
            button.set_sensitive(True)
            if error is not None:
                self.emit("toast", "The test failed")
            elif name == "locate":
                accuracy = answers[0].accuracy if answers else None
                self.emit("toast", "Location found" + (
                    f", accurate to {accuracy:.0f} m" if accuracy else ""))
            else:
                self.emit("toast", f"Ringing for {TEST_RING_SECONDS} seconds")
        tasks.run(lambda: list(command.run(args) or ()), done)


def _row(title, subtitle):
    row = Adw.ActionRow(title=_escape(title), subtitle=_escape(subtitle))
    row.add_css_class("property")
    return row


def _ago(seconds):
    delta = max(0, int(time.time() - seconds))
    if delta < 60:
        return "Just now"
    if delta < 3600:
        minutes = delta // 60
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    return time.strftime("%-d %b, %H:%M", time.localtime(seconds))


def _escape(text):
    return GLib.markup_escape_text(text)
