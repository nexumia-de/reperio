"""The notification shown when the keyring could not be unlocked while no
window is open, usually at login: the phone cannot be found, or only by
SMS, until the user opens the app, which asks for the keyring again
(docs/linux-mapping.md, "Secrets after boot"). Without a default action a
tap activates the application. Main loop only. No GTK."""
from gi.repository import Gio

ID = "keyring"
NOT_AT_ALL = ("This Phone Cannot Be Found",
              "The keyring could not be unlocked. Open Find My Device to "
              "try again.")
BY_SMS = ("Commands Arrive Only by SMS",
          "The keyring could not be unlocked. Open Find My Device to try "
          "again.")


class KeyringNotice:
    def __init__(self, app):
        self._app = app
        self._shown = None    # the (title, body) sent last

    def update(self, locked, window_open, by_sms=False):
        """Show it once per locked keyring, not while a window (with its
        banner) is open, and again only when `by_sms` changed: at login
        the modem is often found later than the keyring is asked. While
        `by_sms` is None (not known yet, a few seconds at most) nothing
        is claimed. Withdraw it when the keyring is open."""
        text = BY_SMS if by_sms else NOT_AT_ALL
        if (locked and not window_open and by_sms is not None
                and self._shown != text):
            title, body = text
            notification = Gio.Notification.new(title)
            notification.set_body(body)
            notification.set_priority(Gio.NotificationPriority.HIGH)
            self._app.send_notification(ID, notification)
            self._shown = text
        elif not locked and self._shown is not None:
            self._app.withdraw_notification(ID)
            self._shown = None
