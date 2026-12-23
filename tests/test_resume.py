"""Waking from suspend: device/wakeup/resume.py without a clock, the
Service's part, and platform/sleep.py against a fake logind on a private
bus. Nothing here suspends a machine: whether and how the phone suspends
is a check on the phone (docs/linux-mapping.md, "Suspend")."""
import threading

import pytest

pytest.importorskip("gi")

from gi.repository import GLib  # noqa: E402

from private_bus import bus_address, connect, own, wait_for  # noqa: E402,F401
from reperio.device import service as service_module  # noqa: E402
from reperio.device.wakeup import CheckFailed  # noqa: E402
from reperio.device.wakeup.resume import RETRY_WAITS, catch_up  # noqa: E402
from reperio.platform import sleep  # noqa: E402
from test_poll import Check, Stop  # noqa: E402
from test_service import Api, Loop, make  # noqa: E402


# The tries after waking

def test_first_check_works():
    check, stop = Check(), Stop(99)
    assert catch_up(check, stop) == 1
    assert check.calls == 1 and stop.waits == [0]


def test_tries_again_until_the_network_is_back():
    check, stop = Check(CheckFailed(), CheckFailed()), Stop(99)
    assert catch_up(check, stop) == 3
    assert stop.waits == [0, 2, 3]


def test_gives_up_after_about_a_minute():
    check, stop = Check(*[CheckFailed()] * 99), Stop(99)
    assert catch_up(check, stop) == 0
    assert stop.waits == [0, *RETRY_WAITS] and sum(RETRY_WAITS) == 60


def test_a_refusal_is_not_tried_again():
    check = Check(CheckFailed(660))
    assert catch_up(check, Stop(99)) == 0
    assert check.calls == 1


def test_an_unexpected_error_ends_it_and_is_logged_by_type(caplog):
    check = Check(ValueError("a secret"))
    assert catch_up(check, Stop(99)) == 0
    assert "ValueError" in caplog.text and "secret" not in caplog.text


def test_stop_ends_the_waiting():
    check = Check(*[CheckFailed()] * 9)
    assert catch_up(check, Stop(2)) == 0
    assert check.calls == 1


# The service

def finish():
    for thread in threading.enumerate():
        if thread.name == "reperio-resume":
            thread.join(5)
            assert not thread.is_alive()


def test_service_checks_when_the_phone_wakes(caplog):
    service, _ = make()
    with caplog.at_level("INFO", logger="reperio"):
        service.resumed(3600.4)
        finish()
    assert service.loop.runs == 1 and service.last_contact == 1000
    assert "awake after 3600 s of suspend" in caplog.text
    assert "(try 1)" in caplog.text


def test_stopped_service_does_not_check():
    service, _ = make()
    service.stop()
    service.resumed(10)
    finish()
    assert service.loop.runs == 0


def test_stop_ends_the_tries_after_waking(monkeypatch):
    waiting = threading.Event()

    def slow(check, stop):
        waiting.set()
        assert stop.wait(5)
        return 0
    monkeypatch.setattr(service_module, "catch_up", slow)
    service, _ = make()
    service.resumed(10)
    assert waiting.wait(5)
    service.stop()
    finish()


def test_another_suspend_replaces_the_running_tries(monkeypatch):
    stops = []

    def slow(check, stop):
        stops.append(stop)
        assert stop.wait(5)
        return 0
    monkeypatch.setattr(service_module, "catch_up", slow)
    service, _ = make()
    service.resumed(10)
    service.resumed(20)
    wait_for(lambda: len(stops) == 2)
    assert sorted(stop.is_set() for stop in stops) == [False, True]
    service.stop()
    finish()


class Refusing(Loop):
    refuse = True

    def check_now(self):
        self.runs += 1
        if self.refuse:
            raise CheckFailed(660)


@pytest.fixture
def boot(monkeypatch):
    """The boot clock, set by hand."""
    now = [5000.0]
    monkeypatch.setattr(service_module, "_boottime", lambda: now[0])
    return now


def wake_at(service, boot, seconds):
    boot[0] = seconds
    service.resumed(10)
    finish()
    return service.loop.runs


def test_no_check_after_waking_while_the_login_is_refused(boot):
    service, _ = make(loop=Refusing())
    service.check_now()
    assert wake_at(service, boot, 5659) == 1
    assert wake_at(service, boot, 5661) == 2


def test_the_pause_grows_with_each_refusal_like_the_pollers(boot):
    service, _ = make(loop=Refusing())
    checked = []
    for minute in range(0, 180, 12):  # wakes every 12 minutes
        before = service.loop.runs
        if wake_at(service, boot, 5000 + minute * 60) > before:
            checked.append(minute)
    assert checked == [0, 12, 36, 72, 108, 144]


def test_the_poller_keeps_the_pause_of_a_check_after_waking(boot):
    service, _ = make(loop=Refusing())
    assert wake_at(service, boot, 5000) == 1
    boot[0] = 5060
    assert service._poller.step() >= 600
    assert service.loop.runs == 1
    boot[0] = 5661
    service._poller.step()
    assert service.loop.runs == 2


def test_the_tries_after_waking_end_when_another_check_is_refused(
        boot, monkeypatch):
    service, _ = make(loop=Refusing())

    def offline_then_refused(check, stop):
        service.check_now()  # a push, while the tries wait
        return catch_up(check, Stop(99))
    monkeypatch.setattr(service_module, "catch_up", offline_then_refused)
    assert wake_at(service, boot, 5000) == 1


def test_a_check_that_worked_ends_the_pause(boot):
    service, _ = make(loop=Refusing())
    service.check_now()
    service.loop.refuse = False
    service.check_now()
    assert wake_at(service, boot, 5060) == 3


def test_checks_side_by_side_keep_a_message_once():
    both = threading.Barrier(2)

    class Slow(Api):
        def get_messages(self, token):
            found = [m for m in self.messages
                     if m["uuid"] not in self.deleted]
            try:
                both.wait(0.3)  # a second reader sees it too
            except threading.BrokenBarrierError:
                pass
            return found
    service, _ = make(Slow([{"uuid": "u1", "unixMillis": 5, "code": 2,
                             "text": ""}]))
    service.resumed(10)
    service.check_now()
    finish()
    assert service.loop.runs == 2 and len(service.messages) == 1


# logind

class Logind:
    def __init__(self, address):
        self.connection = connect(address)
        own(self.connection, sleep.NAME)

    def prepare_for_sleep(self, start):
        self.connection.emit_signal(
            None, sleep.PATH, sleep.MANAGER, "PrepareForSleep",
            GLib.Variant("(b)", (start,)))
        self.connection.flush_sync(None)


def subscribed(connection):
    """A round trip, so that the subscription is on the bus before
    another connection sends the signal."""
    connection.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                         "org.freedesktop.DBus", "GetId", None, None, 0,
                         5000, None)


def test_sleep_watch(bus_address):  # noqa: F811
    logind, connection = Logind(bus_address), connect(bus_address)
    total, slept = [100.0], []
    watch = sleep.SleepWatch(slept.append, connection, lambda: total[0])
    watch.start()
    subscribed(connection)
    logind.prepare_for_sleep(True)
    total[0] = 160.0
    logind.prepare_for_sleep(False)
    wait_for(lambda: slept)
    assert slept == [60.0]
    total[0] = 165.0
    logind.prepare_for_sleep(True)
    logind.prepare_for_sleep(False)
    wait_for(lambda: len(slept) == 2)
    assert slept == [60.0, 5.0]

    watch.stop()
    seen = []
    other = sleep.SleepWatch(seen.append, connection, lambda: total[0])
    other.start()
    subscribed(connection)
    logind.prepare_for_sleep(False)
    wait_for(lambda: seen)
    assert len(slept) == 2


def test_without_a_system_bus_it_only_says_so(monkeypatch, caplog):
    monkeypatch.setenv("DBUS_SYSTEM_BUS_ADDRESS", "unix:path=/nonexistent")
    watch = sleep.SleepWatch(lambda slept: None)
    monkeypatch.setattr(
        sleep.Gio, "bus_get_finish",
        lambda result: (_ for _ in ()).throw(GLib.Error("no bus")))
    watch.start()
    wait_for(lambda: "will not be noticed" in caplog.text)
    watch.stop()


def test_suspended_seconds_is_a_time_since_boot():
    assert sleep.suspended_seconds() >= -0.01
