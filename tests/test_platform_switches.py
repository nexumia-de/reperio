"""platform: torch, sound profile, Bluetooth and location switches on a
fake bus."""
import pytest
from gi.repository import GLib

from reperio.platform.dbus import DBusUnavailable
from reperio.platform.location_setting import KEY, LocationSetting
from reperio.platform.rfkill import Bluetooth
from reperio.platform.sound_profile import SoundProfile
from reperio.platform.torch import Torch


class Bus:
    def __init__(self, owners=(), props=None, activatable=(), fail=False):
        self.owners = set(owners)
        self.props = props or {}
        self.activatable = set(activatable)
        self.fail = fail
        self.calls = []
        self.set = []

    def has_owner(self, name):
        return name in self.owners

    def can_reach(self, name):
        return name in self.owners or name in self.activatable

    def get_property(self, name, path, interface, prop):
        if self.fail:
            raise DBusUnavailable("no")
        return self.props[prop]

    def set_property(self, name, path, interface, prop, value):
        self.set.append((prop, value.unpack()))

    def call(self, name, path, interface, method, args=None):
        self.calls.append((path, method, args))
        return ()


def _leds(tmp_path, name="white:flash", brightness=0, maximum=255):
    led = tmp_path / name
    led.mkdir()
    (led / "brightness").write_text(f"{brightness}\n")
    (led / "max_brightness").write_text(f"{maximum}\n")
    (tmp_path / "mmc0::").mkdir()
    return tmp_path


def test_torch_switches_the_flash_led_in_the_users_session(tmp_path):
    bus = Bus(owners={"org.freedesktop.login1"},
              props={"Display": ("c4", "/org/freedesktop/login1/session/c4")})
    torch = Torch(bus, str(_leds(tmp_path, brightness=3)))
    assert torch.available() and torch.led() == "white:flash"
    assert (torch.brightness(), torch.max_brightness()) == (3, 255)
    torch.set(255)
    [(path, method, args)] = bus.calls
    assert path == "/org/freedesktop/login1/session/c4"
    assert method == "SetBrightness"
    assert args.unpack() == ("leds", "white:flash", 255)


def test_torch_without_led_or_logind(tmp_path):
    assert not Torch(Bus(owners={"org.freedesktop.login1"}),
                     str(tmp_path / "none")).available()
    assert not Torch(Bus(), str(_leds(tmp_path))).available()


def test_sound_profile_sets_feedbackd_profile():
    bus = Bus(owners={"org.sigxcpu.Feedback"})
    profile = SoundProfile(bus)
    assert profile.available()
    profile.set("quiet")
    assert bus.set == [("Profile", "quiet")]
    bus.props = {"Profile": "silent"}
    assert profile.get() == "silent"
    bus.props = {"Profile": "loud"}
    with pytest.raises(ValueError):
        profile.get()


class NoBluez:
    def available(self):
        return False


def test_bluetooth_on_clears_airplane_mode():
    bus = Bus(owners={"org.gnome.SettingsDaemon.Rfkill"},
              props={"BluetoothHasAirplaneMode": True})
    bluetooth = Bluetooth(bus, NoBluez())
    assert bluetooth.available()
    bluetooth.set(True)
    bluetooth.set(False)
    assert bus.set == [("BluetoothAirplaneMode", False),
                       ("BluetoothAirplaneMode", True)]
    for airplane_mode in (True, False):
        bus.props["BluetoothAirplaneMode"] = airplane_mode
        assert bluetooth.get() is not airplane_mode


def test_bluetooth_unavailable():
    assert not Bluetooth(Bus(), None).available()
    assert not Bluetooth(Bus(owners={"org.gnome.SettingsDaemon.Rfkill"},
                             fail=True), None).available()
    assert not Bluetooth(Bus(owners={"org.gnome.SettingsDaemon.Rfkill"},
                             props={"BluetoothHasAirplaneMode": False}),
                         None).available()


def test_location_setting_writes_dconf_change_set():
    bus = Bus(activatable={"ca.desrt.dconf"})
    setting = LocationSetting(bus)
    assert setting.available()
    setting.set(False)
    [(path, method, args)] = bus.calls
    assert (path, method) == ("/ca/desrt/dconf/Writer/user", "Change")
    data = GLib.Bytes.new(bytes(args.unpack()[0]))
    changes = GLib.Variant.new_from_bytes(GLib.VariantType("a{smv}"),
                                          data, False)
    assert changes.unpack() == {KEY: False}
    assert not LocationSetting(Bus()).available()


def test_location_setting_reads_the_users_choice(tmp_path):
    class Dconf:
        def read(self, key):
            assert key == KEY
            if isinstance(self.value, Exception):
                raise self.value
            return self.value

    dconf = Dconf()
    setting = LocationSetting(Bus(), dconf)
    for dconf.value, on in ((True, True), (False, False), (None, False)):
        assert setting.get() is on
    dconf.value = FileNotFoundError()
    with pytest.raises(OSError):
        setting.get()
