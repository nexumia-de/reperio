"""device/loop.py: check_now() for the wake-ups, and the cycle lock."""
import threading

import pytest

from loop_fakes import FIXED, Rig
from reperio.device.loop import RETRY_AFTER_REFUSED
from reperio.device.wakeup import CheckFailed
from reperio.fmd import account as fmd_account
from reperio.fmd import errors


@pytest.mark.parametrize("error, retry_after", [
    (errors.NetworkError("offline"), 0),
    (errors.ServerFailure("500", 500), 0),
    (fmd_account.NotLoggedIn("no keys"), 0),
    (OSError("disk"), 0),
    (errors.Locked("423", 423), RETRY_AFTER_REFUSED),
    (errors.Forbidden("403", 403), RETRY_AFTER_REFUSED),
])
def test_check_now_turns_failures_into_check_failed(error, retry_after, caplog):
    rig = Rig()
    rig.api.fail["get_items"] = error
    with pytest.raises(CheckFailed) as caught:
        rig.loop.check_now()
    assert caught.value.retry_after == retry_after
    assert caught.value.__cause__ is None
    assert type(error).__name__ in caplog.text
    # Nothing was dropped: the next check works with the same keys.
    rig.send("locate")
    rig.loop.check_now()
    assert rig.locations() == [FIXED]


def test_check_now_lets_bugs_through():
    rig = Rig()
    rig.api.fail["get_items"] = KeyError("bug")
    with pytest.raises(KeyError):
        rig.loop.check_now()


def test_a_cycle_waits_for_the_lock():
    rig = Rig()
    rig.send("locate")
    assert rig.loop.lock.acquire(timeout=1)
    done = threading.Event()
    thread = threading.Thread(
        target=lambda: (rig.loop.run_once(), done.set()))
    thread.start()
    assert not done.wait(0.2)
    assert rig.locate.runs == []
    rig.loop.lock.release()
    thread.join(5)
    assert done.is_set() and len(rig.locate.runs) == 1
