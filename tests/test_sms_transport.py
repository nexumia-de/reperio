"""Commands by SMS: from the received text to the answers
(device/sms/transport.py). The modem is a list of what was sent; no
network and no ModemManager here (tests/test_sms_modem.py)."""
import logging
import threading
import time

import pytest

from reperio.device import parser
from reperio.device.commands import FollowUp, Registry, State
from reperio.device.commands.bluetoothscan import Devices
from reperio.device.commands.locate import Locate
from reperio.device.commands.stats import Address, Network
from reperio.device.sms import alphabet, replies
from reperio.device.sms.access import Access, hash_password
from reperio.device.sms.handled import MAX_AGE, Handled, store
from reperio.device.sms.transport import SmsTransport, command_line
from reperio.platform.location import Fix
from reperio.platform.sms_reader import Sms

ALLOWED = "+491711234567"
STRANGER = "+491609876543"
SECRET = "Blue-Kite7"
MODEM = "/org/freedesktop/ModemManager1/Modem/3"
NOW = 1_766_400_000.0
GSM = set("@£$¥èéùìòÇ\nØøÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
          "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
          "^{}\\[~]|€")


class Command:
    def __init__(self, reason="", error=None, answers=None):
        self.reason, self.error, self.answers = reason, error, answers
        self.ran = []

    def available(self):
        return (not self.reason, self.reason)

    def run(self, args):
        self.ran.append(args)
        if self.error:
            raise self.error
        return self.answers


class Phone:
    """A transport with an allowed number and a password."""

    def __init__(self, tmp_path, **commands):
        self.commands = Registry()
        for name, command in commands.items():
            self.commands.register(name, command)
        self.sent = []
        self.fail = 0
        self.now = NOW
        self.path = tmp_path / "sms-handled.json"
        self.restart()

    def restart(self):
        self.transport = SmsTransport(
            self.commands, Access([ALLOWED], hash_password(SECRET)),
            Handled(store(self.path)), self._send, clock=lambda: self.now)

    def _send(self, modem, number, text):
        assert modem == MODEM
        if self.fail:
            self.fail -= 1
            raise OSError("refused " + number)
        self.sent.append((number, text))

    def sms(self, text, number=ALLOWED, when=0, live=True):
        self.now += 1
        when = None if when is None else self.now + when
        sms = Sms(number, text, when, MODEM, live)
        self.transport.handle(sms)
        return sms

    def texts(self):
        return [text for _number, text in self.sent]


def wait_for(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.005)


@pytest.mark.parametrize("text, line", [
    ("fmd locate", "locate"), ("FMD  Ring long ", "Ring long"),
    ("\nFmd\nring", "ring"), ("fmd", "help"), (" fmd ", "help"),
    ("fmdlocate", None), ("Hello, send fmd locate", None), ("", None)])
def test_command_line(text, line):
    assert command_line(text) == line


def test_allowed_number_gets_command_and_answer(tmp_path):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    phone.sms("fmd ring long")
    assert ring.ran == [("long",)]
    assert phone.sent == [(ALLOWED, "The phone is ringing.")]


@pytest.mark.parametrize("text", [
    "fmd ring", "fmd", "fmd help", "fmd ring 1 2 3", "fmd wrong1 ring",
    "fmd stats"])
def test_stranger_gets_no_command_and_no_answer(tmp_path, text):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    phone.sms(text, STRANGER)
    assert ring.ran == [] and phone.sent == []


def test_password_from_any_number(tmp_path):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    phone.sms(f"fmd {SECRET} ring", STRANGER)
    phone.sms("fmd ring", STRANGER)
    assert ring.ran == [(), ()]
    assert phone.sent == [(STRANGER, replies.GRANTED),
                          (STRANGER, "The phone is ringing."),
                          (STRANGER, "The phone is ringing.")]


def test_right_password_with_bad_options_is_answered(tmp_path):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    phone.sms(f"fmd {SECRET} ring loudly", STRANGER)
    assert ring.ran == []
    assert phone.texts() == [replies.GRANTED, replies.BAD_OPTIONS]


def test_help_names_what_works_here(tmp_path):
    phone = Phone(tmp_path, ring=Command(), lock=Command(),
                  flash=Command(reason="no torch"))
    phone.sms("fmd")
    phone.sms("fmd nonsense")   # a password without a command, upstream
    assert phone.texts() == ["Commands:\nfmd ring [long]\nfmd lock"] * 2


@pytest.mark.parametrize("text, number", [
    ("fmd lock Please help, ring me or locate it", ALLOWED),
    (f"fmd {SECRET} lock Please help, ring me", STRANGER)])
def test_a_lock_message_may_name_commands(tmp_path, text, number):
    lock = Command()
    phone = Phone(tmp_path, lock=lock)
    phone.sms(text, number)
    assert lock.ran == [(text.partition("lock ")[2],)]
    assert phone.sent[-1] == (number, replies.done("lock", lock.ran[0]))


def test_unsupported_unavailable_and_failing(tmp_path, caplog):
    broken = Command(error=RuntimeError("secret detail"))
    phone = Phone(tmp_path, lock=broken, flash=Command(reason="no torch"))
    for text in ("fmd camera", "fmd flash", "fmd lock now"):
        phone.sms(text)
    assert phone.texts() == ['"camera" does not work on this phone.',
                             '"flash" does not work on this phone.',
                             '"lock" failed on the phone.']
    assert "secret detail" not in caplog.text


def test_every_answer_is_cheap_and_cannot_be_a_command():
    texts = [replies.GRANTED, replies.BAD_OPTIONS, replies.NO_POSITION,
             replies.NO_LAST_POSITION, replies.unavailable("bluetoothscan"),
             replies.failed("ringermode"), replies.help_text([])]
    # Longer than one SMS, but no command either.
    assert command_line(replies.help_text(parser.NAMES)) is None
    for name, args in (("ring", ()), ("lock", ()), ("lock", ("Hi",)),
                       ("flash", ()), ("gps", ("on",)),
                       ("bluetooth", ("off",)), ("ringermode", ("silent",)),
                       ("ringermode", ("normal",)),
                       ("ringermode", ("vibrate",))):
        texts.append(replies.done(name, args))
    locate = Locate(None, lambda: 81)
    for fix in (Fix(-52.123456, -113.123456, 25123.4, 1766400000000),
                Fix(1.0, 2.0, 7.6, 1766400000000)):
        texts += [replies.location(locate._answer(fix), last)
                  for last in (True, False)]
    long = tuple(f"fmd [{n}] ^^^ \U0001f600 " + "x" * 40 for n in range(30))
    v6 = "2001:db8:1111:2222:3333:4444:5555:6666"
    links = tuple(Address(link, v6)
                  for link in ("ethernet", "bluetooth", "other", "mobile"))
    for addresses in ((), links):
        for nearby in (None, (), long, ("fmd ring",)):
            texts.append(replies.text("stats", Network(addresses, nearby)))
    for names in ((), long, ("fmd ring",)):
        for unnamed in (0, 140):
            texts.append(replies.text("bluetoothscan",
                                      Devices(names, unnamed)))
    texts += [replies.text("bluetoothscan", State(state))
              for state in ("off", "missing")]
    for text in texts:
        assert alphabet.cost(text) <= 160, text
        assert set(text) <= GSM, set(text) - GSM
        assert command_line(text) is None


def test_location_text(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    fix = Locate(None, lambda: 81)._answer(Fix(52.52, 13.405, 12.4,
                                               1766412180000))
    assert replies.location(fix) == (
        "52.52000, 13.40500 (within 12 m)\n2025-12-22 14:03, battery 81%\n"
        "https://www.openstreetmap.org/?mlat=52.52000&mlon=13.40500")
    monkeypatch.undo()
    time.tzset()


# Answers in words

@pytest.mark.parametrize("text, state, answer", [
    ("fmd gps", "off", "Location services are off."),
    ("fmd bluetooth", "on", "Bluetooth is on."),
    ("fmd ringermode", "vibrate", "The phone only vibrates."),
    ("fmd bluetoothscan", "off",
     'Bluetooth is off. Send "fmd bluetooth on" first.'),
    ("fmd bluetooth", "missing", "The phone finds no Bluetooth adapter."),
    ("fmd bluetoothscan", "missing",
     "The phone finds no Bluetooth adapter.")])
def test_a_state_is_answered(tmp_path, text, state, answer):
    name = text.split()[1]
    phone = Phone(tmp_path, **{name: Command(answers=[State(state)])})
    phone.sms(text)
    assert phone.texts() == [answer]


def test_stats_text():
    nearby = ("Cafe Central", "eduroam")
    assert replies.text("stats", Network(
        (Address("wifi", "192.168.1.20"), Address("mobile", "10.2.3.4")),
        nearby)) == ("Wi-Fi: 192.168.1.20\nMobile data: 10.2.3.4\n"
                     "Wi-Fi nearby: Cafe Central, eduroam")
    assert replies.text("stats", Network(
        (Address("bluetooth", "192.168.44.20"),
         Address("other", "192.168.1.5")), None)) == (
             "Bluetooth: 192.168.44.20\nNetwork: 192.168.1.5\nWi-Fi is off.")
    assert replies.text("stats", Network((), None)) == (
        "Not connected.\nWi-Fi is off.")
    assert replies.text("stats", Network((), ())) == (
        "Not connected.\nNo Wi-Fi network nearby.")


def test_bluetoothscan_text():
    def text(*args):
        return replies.text("bluetoothscan", Devices(*args))
    assert text(("Headphones", "TV"), 3) == (
        "Bluetooth nearby: Headphones, TV\nWithout a name: 3")
    assert text(("TV",)) == "Bluetooth nearby: TV"
    assert text((), 3) == "Bluetooth devices nearby: 3, none with a name."
    assert text() == "No Bluetooth device nearby."


def test_names_are_written_in_the_sms_alphabet():
    for raw, plain in (("Anna\u2019s iPhone", "Anna's iPhone"),
                       ("Caf\u00e9", "Café"), ("Cafe\u0301", "Café"),
                       ("S\u00e3o", "Sao"), ("a\n b\tc", "a b c"),
                       ("Home \U0001f3e0\ufe0f", "Home ?"),
                       ("x" * 60, "x" * 32)):
        assert alphabet.name(raw) == plain


def test_as_many_names_as_fit():
    text = alphabet.fit("Nearby: ", ["n" * 30] * 9, "\nEnd")
    assert text == ("Nearby: " + ", ".join(["n" * 30] * 4)
                    + " and 5 more\nEnd")
    assert alphabet.cost(text) == 149


# At most once

def test_an_sms_still_on_the_modem_runs_once(tmp_path):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    sms = phone.sms("fmd ring")
    phone.transport.handle(sms)
    phone.restart()
    phone.transport.handle(sms)
    assert len(ring.ran) == 1
    assert ALLOWED not in phone.path.read_text()
    phone.sms("fmd ring")
    assert len(ring.ran) == 2


def test_old_sms_do_not_run_and_are_forgotten(tmp_path):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    phone.sms("fmd ring", when=-MAX_AGE - 1)
    assert ring.ran == []
    phone.sms("fmd ring", when=-MAX_AGE + 1)
    phone.now += MAX_AGE
    phone.sms("fmd ring")
    assert len(ring.ran) == 2
    assert len(store(phone.path).load().ids) == 1


def test_an_sms_without_a_time_runs_only_when_it_arrives(tmp_path):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    phone.sms("fmd ring", when=None, live=False)
    assert ring.ran == []
    phone.sms("fmd ring", when=None)
    assert len(ring.ran) == 1


def test_memory_that_cannot_be_written_stops_no_command(tmp_path):
    ring = Command()
    phone = Phone(tmp_path, ring=ring)
    phone.path.with_suffix(".tmp").mkdir()
    sms = phone.sms("fmd ring")
    phone.transport.handle(sms)
    assert len(ring.ran) == 1


# Locate

class Locator:
    def __init__(self, *accuracies, last=None):
        self.accuracies, self.last = accuracies, last
        self.stopped = threading.Event()

    def start(self, on_fix, on_failed):
        for accuracy in self.accuracies:
            on_fix(Fix(1.0, 2.0, accuracy, 1766412180000))
        if not self.accuracies:
            on_failed("refused")
        return self.stopped.set


def test_locate_sends_few_answers(tmp_path):
    locator = Locator(25000.0, 9000.0, 4000.0, 800.0, 12.0)
    phone = Phone(tmp_path, locate=Locate(locator, lambda: 81))
    phone.sms("fmd locate")
    wait_for(locator.stopped.is_set)
    assert [t.split("\n")[0] for t in phone.texts()] == [
        "1.00000, 2.00000 (within 25 km)", "1.00000, 2.00000 (within 12 m)"]


def test_locate_without_a_position_says_so(tmp_path):
    phone = Phone(tmp_path, locate=Locate(Locator(), lambda: 81))
    phone.sms("fmd locate last")
    phone.sms("fmd locate")
    wait_for(lambda: len(phone.sent) == 2)
    assert phone.texts() == [replies.NO_LAST_POSITION, replies.NO_POSITION]


def test_an_answer_that_was_not_sent_is_tried_again(tmp_path, caplog):
    phone = Phone(tmp_path, locate=Locate(Locator(12.0), lambda: 81))
    phone.fail = 1
    phone.sms("fmd locate")
    # 12 m is good enough, but was not sent; the search would go on for
    # minutes and send it at its end, so only the first try is seen here.
    wait_for(lambda: phone.fail == 0)
    phone.transport.stop()
    assert phone.sent == [] and ALLOWED not in caplog.text


class Waiting(FollowUp):
    def __init__(self):
        self.stopped = threading.Event()

    def run(self, post, few=False):
        assert few
        self.stopped.wait(5)

    def stop(self):
        self.stopped.set()


def test_searches_of_two_numbers_run_side_by_side(tmp_path):
    searches = [Waiting() for _ in range(4)]

    class Many(Command):
        def run(self, args):
            self.ran.append(args)
            return [searches[len(self.ran) - 1]]

    phone = Phone(tmp_path, locate=Many())
    phone.sms("fmd locate")
    phone.sms(f"fmd {SECRET} locate", STRANGER)
    assert not searches[0].stopped.is_set()
    phone.sms("fmd locate")
    assert searches[0].stopped.is_set()
    assert not searches[1].stopped.is_set()
    phone.transport.stop()
    assert searches[1].stopped.is_set() and searches[2].stopped.is_set()


# The thread and the logs

def test_received_runs_in_a_thread_until_stop(tmp_path):
    threads = []

    class Ring(Command):
        def run(self, args):
            super().run(args)
            threads.append(threading.current_thread())
            if len(self.ran) == 1:
                raise RuntimeError

    ring = Ring()
    phone = Phone(tmp_path, ring=ring)
    phone.transport.start()
    for number in range(2):
        phone.transport.received(Sms(ALLOWED, "fmd ring", NOW + number,
                                     MODEM, True))
        phone.transport.received(Sms(ALLOWED, "Hello", NOW, MODEM, True))
    wait_for(lambda: len(phone.sent) == 2)
    assert threading.main_thread() not in threads
    phone.transport.stop()
    phone.transport.received(Sms(ALLOWED, "fmd ring", NOW + 9, MODEM, True))
    wait_for(lambda: not threads[0].is_alive())
    assert len(ring.ran) == 2


def test_logs_hold_no_number_text_or_password(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    phone = Phone(tmp_path, ring=Command(), lock=Command())
    phone.fail = 1
    for text, number in (("fmd ring", ALLOWED), ("fmd lock Call Bob", ALLOWED),
                         (f"fmd {SECRET} ring", STRANGER),
                         ("fmd guess12 ring", "+4917000000"),
                         ("fmd ring loudly", ALLOWED)):
        sms = phone.sms(text, number)
        assert number not in repr(sms) and text not in repr(sms)
    phone.transport.received(Sms(ALLOWED, "private words", NOW, MODEM, True))
    for private in ("1711234567", "1609876543", "17000000", SECRET, "Bob",
                    "guess12", "loudly", "private"):
        assert private not in caplog.text
    assert "running SMS command 'ring'" in caplog.text
