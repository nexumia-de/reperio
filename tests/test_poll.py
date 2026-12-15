"""device/wakeup/poll.py: intervals and backoff, without a clock."""
import pytest

from reperio.device.wakeup import CheckFailed
from reperio.device.wakeup.poll import Poller


class Check:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        result = self.results.pop(0) if self.results else None
        if result is not None:
            raise result


class Stop:
    """A threading.Event that is set after `rounds` waits."""

    def __init__(self, rounds):
        self.rounds = rounds
        self.waits = []

    def is_set(self):
        return len(self.waits) >= self.rounds

    def wait(self, seconds):
        self.waits.append(seconds)
        return self.is_set()


def test_regular_interval():
    check = Check()
    stop = Stop(3)
    Poller(check, interval=60).run(stop)
    assert check.calls == 3
    assert stop.waits == [60, 60, 60]


def test_backoff_doubles_to_the_maximum_and_resets():
    fail = CheckFailed()
    check = Check(fail, fail, fail, fail, None, fail)
    stop = Stop(7)
    Poller(check, interval=60, max_interval=300).run(stop)
    assert stop.waits == [120, 240, 300, 300, 60, 120, 60]


def test_default_maximum():
    poller = Poller(Check(*[CheckFailed()] * 5), interval=10)
    assert [poller.step() for _ in range(5)] == [20, 40, 60, 60, 60]


def test_retry_after_is_respected():
    poller = Poller(Check(CheckFailed(660), CheckFailed(5)), interval=60)
    assert poller.step() == 660
    assert poller.step() == 240


def test_a_bug_in_the_check_does_not_end_the_polling(caplog):
    check = Check(KeyError("secret detail"))
    stop = Stop(2)
    Poller(check, interval=60, max_interval=300).run(stop)
    assert stop.waits == [300, 60]
    assert "KeyError" in caplog.text and "secret detail" not in caplog.text


def test_stops_at_once_when_already_stopped():
    check = Check()
    Poller(check).run(Stop(0))
    assert check.calls == 0


def test_stop_during_the_wait_ends_without_another_check():
    import threading
    stop = threading.Event()
    check = Check()
    poller = Poller(lambda: (check(), stop.set()), interval=3600)
    thread = threading.Thread(target=poller.run, args=(stop,))
    thread.start()
    thread.join(5)
    assert not thread.is_alive() and check.calls == 1


def test_interval_must_be_positive():
    with pytest.raises(ValueError):
        Poller(Check(), interval=0)
