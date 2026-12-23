"""Preferences (docs/design.md, "Preferences"), one page: Appearance
(Style), Instant Commands (the Push setting, its effect as the group's
description and the technical state in a "Details" expander), SMS
Commands (reperio/ui/sms_group.py), the Account row with Sign Out and,
apart from it at the end of the page, Delete Account. Without an account
only Appearance and SMS Commands show."""
from gi.repository import Adw, GObject, Gtk

from phosh_toolkit import closing, style

from reperio.device.wakeup.unifiedpush.summary import POLLING, with_sleep
from reperio.setup.config import server_label
from reperio.ui.sms_group import SmsGroup
from reperio.ui.text import escape

DELETE_SUBTITLE = "Also deletes its data on the server"


class PreferencesDialog(Adw.PreferencesDialog):
    __gsignals__ = {
        "sign-out": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "delete-account": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, appearance_store, client=None):
        super().__init__(title="Preferences")
        self._client = client
        self._listener = None
        page = Adw.PreferencesPage()

        self._appearance_store = appearance_store
        looks = Adw.PreferencesGroup(title="Appearance")
        self.style_row = style.style_row(appearance_store.load().style,
                                         self._style_changed)
        looks.add(self.style_row)
        page.add(looks)

        config = client.config if client is not None else None
        if config is not None:
            page.add(self._instant_group())
        if client is not None:
            self.sms = SmsGroup(client, self.add_toast)
            page.add(self.sms)
        if config is not None:
            page.add(self._account_group(config))
            page.add(self._delete_group())
        self.add(page)

        self._has_account = config is not None
        if client is not None:
            self._listener = client.connect(self._refresh)
            self.connect("closed", self._on_closed)
            self._refresh()

    def _on_closed(self, *_):
        if self._listener is not None:
            self._client.disconnect(self._listener)
            self._listener = None

    def _style_changed(self, value):
        appearance = self._appearance_store.load()
        appearance.style = value
        try:
            self._appearance_store.save(appearance)
        except OSError:
            pass

    # Instant Commands

    def _instant_group(self):
        group = Adw.PreferencesGroup(title="Instant Commands")
        self.instant = group
        # Automatic, each UnifiedPush distributor found, Off
        # (device/wakeup/unifiedpush/push.py).
        self._push_keys = []
        self._filling = False
        self._push_model = Gtk.StringList()
        self.push_row = Adw.ComboRow(title="Push Service",
                                     model=self._push_model)
        self.push_row.connect("notify::selected", self._push_selected)
        group.add(self.push_row)

        self.details = Adw.ExpanderRow(title="Details")
        self._service = _property("Service in Use")
        self._server = _property("Push Server")
        self._registration = _property("Registration")
        self._autostart = _property("Starts at Login")
        for row in (self._service, self._server, self._registration,
                    self._autostart):
            self.details.add_row(row)
        group.add(self.details)
        return group

    def _refresh(self):
        self.sms.refresh()
        if not self._has_account:
            return
        push = self._client.push
        self.push_row.set_visible(push is not None)
        for row in (self._service, self._server, self._registration):
            row.set_visible(push is not None)
        self._autostart.set_subtitle(
            "Yes" if self._client.autostart_enabled() else "No")
        if push is None:
            self.instant.set_description(with_sleep(POLLING))
            return
        summary = push.summary()
        self.instant.set_description(
            escape(with_sleep(summary.effect)))
        self._service.set_subtitle(escape(summary.service))
        self._server.set_subtitle(escape(summary.server))
        self._server.set_visible(bool(summary.server))
        self._registration.set_subtitle(escape(summary.registration))
        self._fill_choices(push)

    def _fill_choices(self, push):
        choices = push.choices()
        keys = [key for key, _label in choices]
        self._filling = True
        try:
            if keys != self._push_keys:
                self._push_keys = keys
                self._push_model.splice(0, self._push_model.get_n_items(),
                                        [label for _key, label in choices])
            if push.choice in keys:
                self.push_row.set_selected(keys.index(push.choice))
        finally:
            self._filling = False

    def _push_selected(self, *_):
        if self._filling:
            return
        index = self.push_row.get_selected()
        if 0 <= index < len(self._push_keys):
            self._client.set_push_choice(self._push_keys[index])

    # Account

    def _account_group(self, config):
        group = Adw.PreferencesGroup(title="Account")
        row = Adw.ActionRow(title=escape(config.username),
                            subtitle=escape(server_label(config.server)))
        row.add_prefix(Gtk.Image(
            icon_name="avatar-default-symbolic",
            accessible_role=Gtk.AccessibleRole.PRESENTATION))
        self.sign_out_button = self._account_button("Sign Out", "sign-out")
        row.add_suffix(self.sign_out_button)
        group.add(row)
        return group

    def _delete_group(self):
        # Without a title: the gap keeps it away from Sign Out.
        group = Adw.PreferencesGroup()
        self.delete_row = Adw.ActionRow(title="Delete Account",
                                        subtitle=DELETE_SUBTITLE)
        self.delete_button = self._account_button("Delete…",
                                                  "delete-account")
        self.delete_row.add_suffix(self.delete_button)
        group.add(self.delete_row)
        return group

    def _account_button(self, label, signal):
        button = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
        button.add_css_class("destructive-action")
        button.connect("clicked", lambda *_: self.emit(signal))
        return button

    def set_deleting(self, deleting):
        """While the server deletes the account: says so, and neither the
        dialog nor its window closes, so that the result is seen."""
        if closing.closed(self):
            return
        self.delete_row.set_subtitle(
            "Deleting…" if deleting else DELETE_SUBTITLE)
        self.sign_out_button.set_sensitive(not deleting)
        self.delete_button.set_sensitive(not deleting)
        self.set_can_close(not deleting)


def _property(title):
    row = Adw.ActionRow(title=title)
    row.add_css_class("property")
    return row
