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
        self._shown = False

    def update(self, locked, window_open, by_sms=False):
        """Show it once per locked keyring, not while a window (with its
        banner) is open; withdraw it when the keyring is open."""
        if locked and not window_open and not self._shown:
            title, body = BY_SMS if by_sms else NOT_AT_ALL
            notification = Gio.Notification.new(title)
            notification.set_body(body)
            notification.set_priority(Gio.NotificationPriority.HIGH)
            self._app.send_notification(ID, notification)
            self._shown = True
        elif not locked and self._shown:
            self._app.withdraw_notification(ID)
            self._shown = False
