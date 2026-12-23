"""device/commands: locate, ring, lock, flash, ringermode and the on/off
switches on fakes of their services."""
import threading

import pytest

from reperio.device.commands import FollowUp, State
from reperio.device.commands import locate as locate_module
from reperio.device.commands.bluetoothscan import BluetoothScan, Devices
from reperio.device.commands.flash import Flash
from reperio.device.commands.locate import Locate
from reperio.device.commands.lock import Lock
from reperio.device.commands.ring import Ring, seconds
from reperio.device.commands.ringermode import RingerMode
from reperio.device.commands.stats import Address, Network, Stats
from reperio.device.commands.switch import Switch
from reperio.platform.location import Fix


class Locator:
    def __init__(self, fix=None, last=None):
        self.fix = fix
        self.last = last
        self.asked = []

    def locate(self, timeout=90, good_enough_m=30, done=None):
        self.asked.append(good_enough_m)
        if self.fix is not None:
            self.last = self.fix
        return self.fix


def test_locate_test_answers_the_fix_with_battery():
    locator = Locator(Fix(52.5, 13.4, 12.0, 1_700_000_000_000))
    [answer] = Locate(locator, lambda: 81).run((), threading.Event())
    assert (answer.lat, answer.lon, answer.accuracy) == (52.5, 13.4, 12.0)
    assert answer.bat == 81 and answer.date == 1_700_000_000_000
    assert answer.provider == locate_module.PROVIDER


def test_locate_acc_sets_the_wanted_accuracy():
    locator = Locator(Fix(1.0, 2.0, 5.0, 1))
    Locate(locator, lambda: 50).run(("gps", "acc=10"), threading.Event())
    assert locator.asked == [10]


def test_locate_last_does_not_search():
    locator = Locator(last=Fix(1.0, 2.0, 40.0, 7))
    [answer] = Locate(locator, lambda: 50).run(("last",))
    assert locator.asked == []
    assert answer.provider == locate_module.PROVIDER_LAST


def test_locate_test_falls_back_to_the_last_fix():
    locator = Locator(fix=None, last=Fix(1.0, 2.0, 40.0, 7))
    [answer] = Locate(locator, lambda: 50).run((), threading.Event())
    assert answer.provider == locate_module.PROVIDER_LAST


@pytest.mark.parametrize("args", [((), threading.Event()), (("last",),)])
def test_locate_without_any_fix_fails(args):
    with pytest.raises(LookupError):
        Locate(Locator(), lambda: 50).run(*args)


def test_locate_from_the_server_does_not_wait():
    locator = Locator(Fix(1.0, 2.0, 5.0, 1))
    [answer] = Locate(locator, lambda: 50).run(())
    assert isinstance(answer, FollowUp) and locator.asked == []


class Feedback:
    def __init__(self, available=True):
        self._available = available
        self.triggered = []
        self.stopped = []

    def available(self):
        return self._available

    def trigger(self, secs):
        self.triggered.append(secs)
        return 42

    def stop(self, event_id):
        self.stopped.append(event_id)


@pytest.mark.parametrize("args,expected", [
    ((), 30), (("long",), 180), (("12",), 12), (("9999",), 300),
    (("0",), 1)])
def test_ring_seconds_as_upstream(args, expected):
    assert seconds(args) == expected


class Volume:
    def __init__(self):
        self.calls = []

    def raise_full(self):
        self.calls.append("raise")

    def restore(self):
        self.calls.append("restore")


class Timer:
    made = []

    def __init__(self, delay, fn):
        self.delay, self.fn, self.cancelled = delay, fn, False
        Timer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


def test_ring_triggers_loud_and_stops():
    feedback, volume = Feedback(), Volume()
    ring = Ring(feedback, volume, timer=Timer)
    assert ring.available() == (True, "")
    assert ring.run(("long",)) is None
    assert volume.calls == ["raise"] and Timer.made[-1].delay == 182
    ring.stop()
    ring.stop()
    assert feedback.triggered == [180] and feedback.stopped == [42]
    assert Timer.made[-1].cancelled
    assert volume.calls == ["raise", "restore", "restore"]


def test_ring_restores_the_volume_when_it_ends():
    volume = Volume()
    ring = Ring(Feedback(), volume, timer=Timer)
    ring.run(())
    Timer.made[-1].fn()
    assert volume.calls == ["raise", "restore"]


def test_ring_unavailable_without_feedbackd():
    available, reason = Ring(Feedback(available=False)).available()
    assert not available and "feedbackd" in reason


class ScreenSaver:
    def __init__(self, available=True):
        self._available = available
        self.locked = 0

    def available(self):
        return self._available

    def lock(self):
        self.locked += 1


def test_lock_locks_and_ignores_the_message():
    screensaver = ScreenSaver()
    assert Lock(screensaver).run(("Please call me",)) is None
    assert screensaver.locked == 1
    assert not Lock(ScreenSaver(False)).available()[0]


def test_ring_tells_when_it_starts_and_ends():
    changes = []
    ring = Ring(Feedback(), timer=Timer, on_change=changes.append)
    ring.run(())
    ring.stop()
    ring.run(())
    Timer.made[-1].fn()
    assert changes == [True, False, True, False]


class Torch:
    def __init__(self, available=True, brightness=0):
        self._available = available
        self._brightness = brightness
        self.levels = []

    def available(self):
        return self._available

    def brightness(self):
        return self._brightness

    def max_brightness(self):
        return 255

    def set(self, value):
        self.levels.append(value)


def test_flash_blinks_ten_times_and_restores():
    torch = Torch(brightness=40)
    sleeps = []
    assert Flash(torch, lambda done, s: sleeps.append(s)).run(()) is None
    assert torch.levels == [255, 0] * 10 + [40]
    assert sum(sleeps) == 10


def test_flash_restores_after_a_failure():
    class Failing(Torch):
        def set(self, value):
            super().set(value)
            if len(self.levels) == 1:
                raise OSError("no")
    torch = Failing(brightness=7)
    with pytest.raises(OSError):
        Flash(torch, lambda done, s: None).run(())
    assert torch.levels == [255, 7]


def test_flash_unavailable_without_torch():
    ok, reason = Flash(Torch(available=False)).available()
    assert not ok and reason


class Target:
    def __init__(self, available=True):
        self._available = available
        self.values = []

    def available(self):
        return self._available

    def set(self, value):
        self.values.append(value)

    def get(self):
        return self.values[-1]


def test_ringermode_maps_to_feedbackd_profiles():
    profile = Target()
    command = RingerMode(profile)
    for mode in ("normal", "vibrate", "silent"):
        assert command.run((mode,)) is None
        assert command.run(()) == [State(mode)]
    assert profile.values == ["full", "quiet", "silent"]
    assert not RingerMode(Target(False)).available()[0]


def test_switch_on_off_and_query():
    target = Target()
    command = Switch(target, "missing")
    for value in ("on", "off"):
        assert command.run((value,)) is None
        assert command.run(()) == [State(value)]
    assert target.values == [True, False]
    assert command.available() == (True, "")
    assert Switch(Target(False), "missing").available() == (False, "missing")


def test_flash_stop_ends_the_blinking_and_restores():
    torch = Torch(brightness=40)
    done = threading.Event()
    threading.Timer(0.2, done.set).start()
    Flash(torch).run((), done)
    assert torch.levels == [255, 40]


def test_flash_stopped_before_it_began_does_not_blink():
    torch = Torch(brightness=40)
    done = threading.Event()
    done.set()
    Flash(torch).run((), done)
    assert torch.levels == [40]


class Manager:
    def available(self):
        return True

    def addresses(self):
        return [("wifi", "192.0.2.7")]

    def scan(self):
        return ("Home",)


def test_stats_answers_addresses_and_networks():
    command = Stats(Manager())
    assert command.available() == (True, "") and command.text_only
    assert command.run(()) == [
        Network((Address("wifi", "192.0.2.7"),), ("Home",))]


def test_bluetoothscan_counts_what_has_no_name():
    class Bluez:
        found = ["TV", "", "Headphones", "TV", ""]

        def scan(self):
            return self.found

        def powered(self):
            return False

    command = BluetoothScan(Bluez(), None)
    assert command.run(()) == [Devices(("TV", "Headphones"), 2)]
    Bluez.found = None
    assert command.run(()) == [State("off")]
