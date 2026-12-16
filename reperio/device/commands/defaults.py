"""The commands this phone offers, wired to the real services: locate,
ring and lock (roadmap goals 1 and 2)."""
from reperio.device.commands import Registry
from reperio.device.commands.locate import Locate
from reperio.device.commands.lock import Lock
from reperio.device.commands.ring import Ring
from reperio.platform import battery, dbus
from reperio.platform.feedback import Feedback
from reperio.platform.location import PortalLocator
from reperio.platform.screensaver import ScreenSaver
from reperio.platform.volume import Volume


def registry(app_id, ring_changed=None):
    """`ring_changed(ringing)` is Ring's on_change."""
    session, system = dbus.session(), dbus.system()
    commands = Registry()
    commands.register("locate", Locate(PortalLocator(),
                                       lambda: battery.percent(system)))
    commands.register("ring", Ring(Feedback(session, app_id), Volume(),
                                   on_change=ring_changed))
    commands.register("lock", Lock(ScreenSaver(session)))
    return commands
