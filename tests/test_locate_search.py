"""`locate` from the server: which fixes are posted and when
(device/commands/locate_search.py). The locator is a fake that reports
its script at once; no portal, no GNSS, and the waits are shortened."""
import threading

import pytest
from gi.repository import GLib

from loop_fakes import Rig
from reperio.device.commands.locate import PROVIDER, PROVIDER_LAST, Locate
from reperio.device.commands.locate_search import LocateSearch
from reperio.platform.location import Fix, PortalLocator

FAILED = "refused"


class Locator:
    """Reports `script` (accuracies in m, or FAILED) when started."""

    def __init__(self, *script, last=None):
        self.script = script
        self.last = last
        self.stops = 0

    def start(self, on_fix, on_failed):
        for number, item in enumerate(self.script):
            if item is FAILED:
                on_failed(item)
            else:
                self.last = Fix(1.0, 2.0, float(item), 1000 + number)
                on_fix(self.last)
        return self._stop

    def _stop(self):
        self.stops += 1


def run(locator, good_enough_m=30, results=(), seconds=0.05,
        last_known_after=0.01):
    """The posted answers; `results` is what post() says, then True."""
    results = list(results)
    posted = []

    def post(answer):
        posted.append(answer)
        return results.pop(0) if results else True

    LocateSearch(locator, Locate(locator, lambda: 81)._answer, good_enough_m,
                 seconds, last_known_after).run(post)
    assert locator.stops == 1
    return posted


@pytest.mark.parametrize("script, posted", [
    ((25000, 12), [25000, 12]),            # coarse at once, then GNSS
    ((12,), [12]),                         # good at once: one answer
    ((25000,), [25000]),                   # nothing better in time
    ((1000, 900, 800), [1000, 800]),       # small gains wait for the end
    ((1000, 900, 500, 20), [1000, 500, 20]),
    ((50, 28), [50, 28]),                  # good enough counts always
    ((25000, 12, 5), [25000, 12]),         # good enough ends the search
])
def test_which_fixes_are_posted(script, posted):
    answers = run(Locator(*script))
    assert [a.accuracy for a in answers] == posted
    assert {(a.provider, a.bat) for a in answers} == {(PROVIDER, 81)}
    dates = [a.date for a in answers]
    assert dates == sorted(dates)


def test_the_wanted_accuracy_ends_the_search():
    assert [a.accuracy for a in run(Locator(900, 90, 12), 100)] == [900, 90]


def test_a_failed_post_is_tried_with_the_next_fix_and_at_the_end():
    # 900 is no big gain, but nothing reached the server yet.
    assert [a.accuracy for a in run(Locator(1000, 900), results=[False])] \
        == [1000, 900]
    assert [a.accuracy for a in run(Locator(12), results=[False])] == [12, 12]


@pytest.mark.parametrize("script", [(), (FAILED,)])
def test_without_a_fix_the_last_known_one_is_posted(script):
    posted = []
    locator = Locator(*script, last=Fix(1.0, 2.0, 40.0, 7))
    search = LocateSearch(locator, Locate(locator, lambda: 81)._answer, 30,
                          0.05, 0.01)
    with pytest.raises(LookupError):
        search.run(lambda answer: posted.append(answer) or True)
    assert [(a.provider, a.date) for a in posted] == [(PROVIDER_LAST, 7)]
    assert locator.stops == 1


def test_a_new_fix_after_the_last_known_one_is_posted():
    locator = Locator(last=Fix(1.0, 2.0, 40.0, 7))
    posted = []
    search = LocateSearch(locator, Locate(locator, lambda: 81)._answer, 30,
                          30, 0.01)

    def post(answer):
        posted.append((answer.provider, answer.accuracy))
        if answer.provider == PROVIDER_LAST:
            # Coarser than the last known one, but where the phone is now.
            search._events.put(Fix(3.0, 4.0, 500.0, 9))
        else:
            search.stop()
        return True
    search.run(post)
    assert posted == [(PROVIDER_LAST, 40.0), (PROVIDER, 500.0)]


def test_without_any_fix_the_search_fails():
    locator = Locator()
    with pytest.raises(LookupError):
        run(locator)
    assert locator.stops == 1


def test_stop_ends_the_search_without_another_answer():
    locator = Locator(1000)
    posted = []
    search = LocateSearch(locator, Locate(locator, lambda: 81)._answer, 30, 30)

    def post(answer):
        posted.append(answer.accuracy)
        search._events.put(Fix(1.0, 2.0, 900.0, 5))  # waits for the end
        search.stop()
        return True
    search.run(post)
    assert posted == [1000] and locator.stops == 1


def test_from_the_command_to_the_server_over_the_main_loop():
    """Loop, Locate and PortalLocator together: the coarse fix is on the
    server while the search goes on, the good one follows and ends it."""
    class Location:
        def __init__(self):
            self.handlers = {}
            self.running = False

        def connect(self, signal, handler):
            self.handlers[signal] = handler

        def start(self, window):
            self.running = True
            self.handlers["changed"](self, 1.0, 2.0, 25000.0)

        def stop(self):
            self.running = False

    context = GLib.MainContext.default()

    def wait_for(condition):
        deadline = GLib.get_monotonic_time() + 5_000_000
        while not condition():
            assert GLib.get_monotonic_time() < deadline, "timed out"
            if not context.iteration(False):
                threading.Event().wait(0.005)

    location = Location()
    rig = Rig()
    rig.locate.run = Locate(PortalLocator(lambda: location), lambda: 81).run
    rig.send("locate")
    assert rig.loop.run_once() == 1
    wait_for(rig.locations)
    assert [a.accuracy for a in rig.locations()] == [25000.0]
    assert location.running
    location.handlers["changed"](location, 1.1, 2.1, 12.0)
    wait_for(lambda: not location.running)
    assert [a.accuracy for a in rig.locations()] == [25000.0, 12.0]


@pytest.mark.parametrize("script, posted", [
    ((25000, 12), [25000, 12]),
    ((25000, 9000, 4000, 800), [25000, 800]),   # nothing in between
    ((1000, 900, 800), [1000]),                 # a small gain is not worth it
    ((12,), [12])])
def test_few_answers_for_a_channel_that_costs_money(script, posted):
    answers = []
    locator = Locator(*script)
    LocateSearch(locator, Locate(locator, lambda: 81)._answer, 30,
                 0.05, 0.01).run(lambda a: answers.append(a) or True,
                                 few=True)
    assert [a.accuracy for a in answers] == posted
