"""platform: battery level, feedbackd and lock calls, the portal fix,
on a fake bus."""
import threading
import time

from reperio.platform import battery
from reperio.platform.dbus import DBusUnavailable
from reperio.platform.feedback import EVENT, Feedback
from reperio.platform.location import PortalLocator
from reperio.platform.screensaver import ScreenSaver


class Bus:
    def __init__(self, props=None, owners=(), fail=False):
        self.props = props or {}
        self.owners = set(owners)
        self.fail = fail
        self.calls = []

    def has_owner(self, name):
        return name in self.owners

    def get_property(self, name, path, interface, prop):
        if self.fail:
            raise DBusUnavailable("no")
        return self.props[prop]

    def call(self, name, path, interface, method, args=None):
        self.calls.append((method, args.unpack() if args else None))
        return (7,)


def test_battery_percent():
    assert battery.percent(Bus({"IsPresent": True, "Percentage": 80.6})) == 81
    assert battery.percent(Bus({"IsPresent": False})) == battery.UNKNOWN
    assert battery.percent(Bus(fail=True)) == battery.UNKNOWN


def test_feedback_rings_in_full_profile():
    bus = Bus(owners={"org.sigxcpu.Feedback"})
    feedback = Feedback(bus, "de.nexumia.Reperio")
    assert feedback.available()
    assert feedback.trigger(30) == 7
    feedback.stop(7)
    (method, (app, event, hints, secs)), stop = bus.calls
    assert method == "TriggerFeedback" and event == EVENT and secs == 30
    assert hints["profile"] == "full" and app == "de.nexumia.Reperio"
    assert stop == ("EndFeedback", (7,))


def test_screensaver_lock():
    bus = Bus()
    screensaver = ScreenSaver(bus)
    assert not screensaver.available()
    screensaver.lock()
    assert bus.calls == [("Lock", None)]


class FakeLocation:
    def __init__(self, fixes, failure=None):
        self.fixes = fixes
        self.failure = failure
        self.handlers = {}
        self.stopped = False

    def connect(self, signal, handler):
        self.handlers[signal] = handler

    def start(self, window):
        assert window is None
        if self.failure:
            self.handlers["failed"](self, self.failure)
        for fix in self.fixes:
            self.handlers["changed"](self, *fix)

    def stop(self):
        self.stopped = True


def _now(fn):
    fn()


def test_locator_takes_a_good_fix_at_once():
    location = FakeLocation([(1.0, 2.0, 500.0), (1.1, 2.1, 8.0)])
    locator = PortalLocator(lambda: location, idle_add=_now)
    fix = locator.locate(timeout=5)
    assert (fix.latitude, fix.accuracy) == (1.1, 8.0)
    assert location.stopped and locator.last is fix


def test_locator_answers_the_best_after_the_timeout():
    location = FakeLocation([(1.0, 2.0, 500.0), (1.1, 2.1, 900.0)])
    locator = PortalLocator(lambda: location, idle_add=_now)
    assert locator.locate(timeout=0.01).accuracy == 500.0


def test_locator_start_reports_only_better_fixes_until_stopped():
    location = FakeLocation([(1.0, 2.0, 500.0), (1.1, 2.1, 900.0),
                             (1.2, 2.2, 500.0), (1.3, 2.3, 40.0)])
    locator = PortalLocator(lambda: location, idle_add=_now)
    fixes = []
    stop = locator.start(fixes.append, None)
    assert [f.accuracy for f in fixes] == [500.0, 40.0]
    assert locator.last is fixes[-1] and not location.stopped
    stop()
    assert location.stopped


def test_locator_failure():
    location = FakeLocation([], failure="refused")
    locator = PortalLocator(lambda: location, idle_add=_now)
    assert locator.locate(timeout=5) is None
    assert locator.error == "refused"
    assert threading.active_count() >= 1


def test_locator_stop_ends_the_wait_at_once():
    location = FakeLocation([(1.0, 2.0, 500.0)])
    locator = PortalLocator(lambda: location, idle_add=_now)
    done = threading.Event()
    threading.Timer(0.05, done.set).start()
    started = time.monotonic()
    assert locator.locate(timeout=30, done=done).accuracy == 500.0
    assert time.monotonic() - started < 5 and location.stopped


def test_locator_stopped_before_it_began_does_not_wait():
    locator = PortalLocator(lambda: FakeLocation([]), idle_add=_now)
    done = threading.Event()
    done.set()
    started = time.monotonic()
    assert locator.locate(timeout=30, done=done) is None
    assert time.monotonic() - started < 5


def test_locator_stop_leaves_another_search_running():
    locator = PortalLocator(lambda: FakeLocation([]), idle_add=_now)
    remote = threading.Thread(target=locator.locate, args=(1,))
    remote.start()
    done = threading.Event()
    done.set()
    locator.locate(timeout=30, done=done)
    assert remote.is_alive()
    remote.join(5)
