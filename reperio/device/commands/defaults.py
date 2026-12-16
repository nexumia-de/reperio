"""The commands this phone offers, wired to the real services
(docs/linux-mapping.md#commands)."""
from reperio.device.commands import Registry
from reperio.device.commands.flash import Flash
from reperio.device.commands.locate import Locate
from reperio.device.commands.lock import Lock
from reperio.device.commands.ring import Ring
from reperio.device.commands.ringermode import RingerMode
from reperio.device.commands.switch import Switch
from reperio.platform import battery, dbus
from reperio.platform.feedback import Feedback
from reperio.platform.location import PortalLocator
from reperio.platform.location_setting import LocationSetting
from reperio.platform.rfkill import Bluetooth
from reperio.platform.screensaver import ScreenSaver
from reperio.platform.sound_profile import SoundProfile
from reperio.platform.torch import Torch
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
    commands.register("flash", Flash(Torch(system)))
    commands.register("ringermode", RingerMode(SoundProfile(session)))
    commands.register("gps", Switch(
        LocationSetting(session),
        "The settings service (dconf) cannot be reached."))
    commands.register("bluetooth", Switch(
        Bluetooth(session),
        "The phone has no Bluetooth switch (gnome-settings-daemon)."))
    return commands
