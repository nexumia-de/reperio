"""platform/ring_notice: the notification with Stop Ringing."""
from gi.repository import Gio

from reperio.platform.ring_notice import ACTION, ID, RingNotice


class App:
    def __init__(self):
        self.actions, self.sent, self.withdrawn = {}, [], []

    def add_action(self, action):
        self.actions[action.get_name()] = action

    def send_notification(self, nid, notification):
        self.sent.append((nid, notification))

    def withdraw_notification(self, nid):
        self.withdrawn.append(nid)


def test_shows_while_ringing_and_stop_stops():
    app, stopped = App(), []
    notice = RingNotice(app, lambda: stopped.append(True),
                        idle_add=lambda fn: fn())
    notice.changed(True)
    assert [nid for nid, _ in app.sent] == [ID]
    assert isinstance(app.sent[0][1], Gio.Notification)
    app.actions[ACTION].activate(None)
    assert stopped == [True]
    notice.changed(False)
    assert app.withdrawn == [ID]
