"""Answers that come after a command's run() returned: the loop runs them
beside its cycle (device/follow_ups.py) and never after a logout. On the
in-memory server of loop_fakes.py."""
import dataclasses
import threading
import time

import pytest

from loop_fakes import FIXED, T0, Rig
from reperio.device.commands import FollowUp
from reperio.fmd import errors
from reperio.fmd.account import NotLoggedIn

BETTER = dataclasses.replace(FIXED, accuracy=3.0)


class Steps(FollowUp):
    """Posts an answer whenever the test calls step()."""

    def __init__(self):
        self.stopped = threading.Event()
        self.ended = threading.Event()
        self._ready = threading.Event()
        self._post = None

    def run(self, post):
        self._post = post
        self._ready.set()
        self.stopped.wait(5)
        self.ended.set()

    def stop(self):
        self.stopped.set()

    def step(self, answer):
        assert self._ready.wait(5)
        return self._post(answer)


def rig_with(*follow_ups):
    rig = Rig()
    left = list(follow_ups)
    rig.locate.run = lambda args: [left.pop(0)]
    return rig


def wait_for(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.005)


def test_answers_are_uploaded_after_the_cycle():
    steps = Steps()
    rig = rig_with(steps)
    rig.send("locate")
    assert rig.loop.run_once() == 1
    assert rig.api.data["command"] == [] and rig.locations() == []
    assert steps.step(FIXED) is True
    assert rig.locations() == [FIXED]
    assert steps.step(BETTER) is True
    assert rig.locations() == [FIXED, BETTER]
    rig.loop.stop()


def test_a_running_follow_up_holds_up_no_other_command():
    steps = Steps()
    rig = rig_with(steps)
    rang = []

    class Ring:
        def available(self):
            return (True, "")

        def run(self, args):
            rang.append(args)
    rig.registry.register("ring", Ring())
    rig.send("locate")
    rig.loop.run_once()
    rig.send("ring", T0 + 1)
    assert rig.loop.run_once() == 1
    assert rang == [()] and not steps.ended.is_set()
    rig.loop.stop()


def test_the_same_command_again_replaces_the_running_one():
    first, second = Steps(), Steps()
    rig = rig_with(first, second)
    rig.send("locate")
    rig.loop.run_once()
    rig.send("locate", T0 + 1)
    rig.loop.run_once()
    assert first.stopped.is_set() and not second.stopped.is_set()
    assert first.step(FIXED) is False
    assert second.step(BETTER) is True
    assert rig.locations() == [BETTER]
    rig.loop.stop()


def test_nothing_is_uploaded_or_started_after_stop():
    first, second = Steps(), Steps()
    rig = rig_with(first, second)
    rig.send("locate")
    rig.loop.run_once()
    rig.loop.stop()
    assert first.stopped.is_set()
    assert first.step(FIXED) is False
    rig.send("locate", T0 + 1)
    rig.loop.run_once()
    assert second._post is None and rig.locations() == []


def test_a_post_that_waited_for_the_logout_is_dropped():
    steps = Steps()
    rig = rig_with(steps)
    rig.send("locate")
    rig.loop.run_once()
    results = []
    with rig.loop.lock:  # as Client.log_out does
        thread = threading.Thread(
            target=lambda: results.append(steps.step(FIXED)))
        thread.start()
        thread.join(0.05)
        assert results == []
        rig.loop.stop()
    thread.join(5)
    assert results == [False] and rig.locations() == []


def test_a_failed_upload_is_told_and_the_next_one_works(caplog):
    steps = Steps()
    rig = rig_with(steps)
    rig.send("locate")
    rig.loop.run_once()
    rig.api.fail["post_items"] = errors.NetworkError("offline")
    assert steps.step(FIXED) is False
    assert "NetworkError" in caplog.text and "52.52" not in caplog.text
    assert steps.step(BETTER) is True
    rig.loop.stop()


@pytest.mark.parametrize("error", [
    errors.Locked("423", 423), errors.Forbidden("403", 403),
    NotLoggedIn("no keys")])
def test_a_refused_upload_ends_it(error):
    steps = Steps()
    rig = rig_with(steps)
    rig.send("locate")
    rig.loop.run_once()
    rig.api.fail["post_items"] = error
    assert steps.step(FIXED) is False
    assert steps.stopped.is_set()
    assert steps.step(BETTER) is False
    assert [c[0] for c in rig.api.calls].count("post_items") == 1


def test_a_failure_is_logged_without_its_message(caplog):
    class Broken(Steps):
        def run(self, post):
            raise RuntimeError("at 52.52")
    rig = rig_with(Broken())
    rig.send("locate")
    rig.loop.run_once()
    wait_for(lambda: "RuntimeError" in caplog.text)
    assert "52.52" not in caplog.text
