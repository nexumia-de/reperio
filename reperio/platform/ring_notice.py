"""The notification shown while the phone rings for a `ring` command:
whoever finds the phone can silence it with **Stop Ringing** (or by
tapping the notification), as FMD Android's ring screen allows
(RingActivity.kt at fmd-android 39b8e003). Sent through
Gio.Application, so inside the Flatpak through the notification portal.
`changed()` may be called from any thread; the notification is sent and
withdrawn on the GLib main loop. No GTK."""
from gi.repository import Gio, GLib

ID = "ring"
ACTION = "stop-ring"


class RingNotice:
    def __init__(self, app, stop, idle_add=GLib.idle_add):
        """`app` is the Gio.Application, `stop` is called on the main
        loop when the user asks to stop ringing."""
        self._app = app
        self._idle_add = idle_add
        action = Gio.SimpleAction.new(ACTION, None)
        action.connect("activate", lambda *_: stop())
        app.add_action(action)

    def changed(self, ringing):
        self._idle_add(self._show if ringing else self._withdraw)

    def _show(self):
        notification = Gio.Notification.new("Phone Is Ringing")
        notification.set_body("Someone is looking for this phone.")
        notification.set_priority(Gio.NotificationPriority.URGENT)
        notification.set_default_action(f"app.{ACTION}")
        notification.add_button("Stop Ringing", f"app.{ACTION}")
        self._app.send_notification(ID, notification)
        return False

    def _withdraw(self):
        self._app.withdraw_notification(ID)
        return False
