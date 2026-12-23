"""Reading and sending SMS through ModemManager (platform/sms_modem.py,
sms_reader.py) against a fake one on a private bus."""
import logging
import threading

import pytest

pytest.importorskip("gi")

from fake_modem_manager import MODEM, FakeModemManager  # noqa: E402
from private_bus import bus_address, connect, wait_for  # noqa: E402,F401
from reperio.device.commands import Registry  # noqa: E402
from reperio.device.sms.handled import store  # noqa: E402
from reperio.device.sms.service import SmsCommands  # noqa: E402
from reperio.platform.sms_modem import SmsModem, SmsNotSent  # noqa: E402
from reperio.platform.sms_reader import unix_time  # noqa: E402
from reperio.setup.sms_config import SmsConfig  # noqa: E402

NUMBER = "+491711234567"
WHEN = "2026-12-22T14:03:00+01"
UNIX = 1797944580.0
WHOLE = dict(State=3, PduType=1, Number=NUMBER, Text="fmd ring",
             Timestamp=WHEN)


class Rig:
    def __init__(self, address):
        self.address = address
        self.got = []
        self.changes = []
        self.modem = SmsModem(self.got.append,
                              lambda: self.changes.append(self.modem.present),
                              connection=connect(address))
        self.modem.start()

    def texts(self):
        return [sms.text for sms in self.got]


@pytest.fixture
def rig(bus_address):  # noqa: F811
    rig = Rig(bus_address)
    yield rig
    rig.modem.stop()


@pytest.fixture
def manager(rig):
    manager = FakeModemManager(rig.address)
    wait_for(lambda: rig.modem.present)
    return manager


def settle(manager):
    """One more SMS: once it was read, those before it were looked at."""
    manager.add(**{**WHOLE, "Text": "last"})


def test_unix_time():
    assert unix_time(WHEN) == UNIX
    assert unix_time("2026-12-22T14:03:00+01:00") == UNIX
    assert unix_time("2026-12-22T13:03:00Z") == UNIX
    for nothing in ("", None, "yesterday"):
        assert unix_time(nothing) is None


def test_received_sms_is_read_and_not_deleted(rig, manager, caplog):
    caplog.set_level(logging.INFO)
    manager.add(**WHOLE)
    wait_for(lambda: rig.got)
    sms, = rig.got
    assert (sms.number, sms.text, sms.time, sms.modem, sms.live) == (
        NUMBER, "fmd ring", UNIX, MODEM, True)
    assert "after it was announced" in caplog.text
    assert "Delete" not in manager.calls


def test_sms_in_parts_is_followed_until_it_is_whole(rig, manager):
    path = manager.add(State=2, PduType=1, Number=NUMBER, Text="",
                       Timestamp=WHEN)
    settle(manager)
    wait_for(lambda: rig.got)
    assert rig.texts() == ["last"]
    manager.change(path, Text="fmd lock and more", State=3)
    # Chatty takes it at once: what the signal carried is enough.
    manager.delete(path)
    wait_for(lambda: len(rig.got) == 2)
    assert rig.texts() == ["last", "fmd lock and more"]
    assert rig.modem._readers == {}


def test_parts_that_never_come_leave_nothing_behind(rig, manager, caplog):
    caplog.set_level(logging.INFO)
    path = manager.add(State=2, PduType=1, Number=NUMBER, Text="",
                       Timestamp=WHEN)
    # Not only until the reader exists: an SMS deleted before its first
    # look is "gone", which is test_sms_that_is_already_gone.
    wait_for(lambda: "after it was announced" in caplog.text)
    assert path in rig.modem._readers
    manager.delete(path)
    wait_for(lambda: not rig.modem._readers)
    assert rig.got == []
    assert "before all of it was read" in caplog.text


def test_sms_that_is_already_gone(rig, manager, caplog):
    path = manager.add(**WHOLE)
    manager.connection.unregister_object(manager._ids[path])
    wait_for(lambda: "gone after" in caplog.text)
    settle(manager)
    wait_for(lambda: rig.got)
    assert rig.texts() == ["last"] and NUMBER not in caplog.text


def test_what_is_no_received_text_is_left_alone(rig, manager):
    manager.add(received=False, State=0, PduType=2, Number=NUMBER,
                Text="written here")
    manager.add(**{**WHOLE, "PduType": 3, "Text": "report"})
    manager.add(**{**WHOLE, "Text": ""})   # data
    settle(manager)
    wait_for(lambda: rig.got and not rig.modem._readers)
    assert rig.texts() == ["last"]


def test_sms_waiting_at_the_start(bus_address):  # noqa: F811
    manager = FakeModemManager(bus_address)
    manager.add(announce=False, **WHOLE)
    manager.add(announce=False, State=5, PduType=2, Number=NUMBER,
                Text="sent earlier")
    rig = Rig(bus_address)
    try:
        wait_for(lambda: rig.got and not rig.modem._readers)
        assert rig.texts() == ["fmd ring"] and not rig.got[0].live
    finally:
        rig.modem.stop()


def test_modem_manager_comes_and_goes(rig):
    assert rig.modem.present is None
    wait_for(lambda: rig.modem.present is False)
    manager = FakeModemManager(rig.address, modem=False)
    manager.plug_in()
    wait_for(lambda: rig.modem.present)
    manager.add(**WHOLE)
    wait_for(lambda: len(rig.got) == 1)
    manager.pull_out()
    wait_for(lambda: rig.modem.present is False)
    manager.plug_in()
    wait_for(lambda: rig.modem.present)
    manager.leave()
    wait_for(lambda: rig.modem.present is False)
    # The next ModemManager counts its SMS from 0 again.
    manager = FakeModemManager(rig.address)
    manager.add(**{**WHOLE, "Text": "fmd lock"})
    wait_for(lambda: len(rig.got) == 2)
    assert rig.changes == [False, True, False, True, False, True]


def test_nothing_arrives_after_stop(rig, manager):
    other = Rig(rig.address)
    wait_for(lambda: other.modem.present)
    rig.modem.stop()
    manager.add(**WHOLE)
    wait_for(lambda: other.got)
    assert rig.got == []
    other.modem.stop()


def in_thread(work):
    result = []

    def run():
        try:
            result.append(work())
        except Exception as error:
            result.append(error)
    threading.Thread(target=run, daemon=True).start()
    wait_for(lambda: result)
    return result[0]


def test_send(rig, manager):
    assert in_thread(lambda: rig.modem.send(MODEM, NUMBER, "Hi")) is None
    assert manager.sent == [(NUMBER, "Hi")]
    assert "Delete" not in manager.calls


def test_refused_send_names_no_number(rig, manager, caplog):
    manager.refuse = "org.freedesktop.ModemManager1.Error.Core.Unauthorized"
    error = in_thread(lambda: rig.modem.send(MODEM, NUMBER, "Hi"))
    assert isinstance(error, SmsNotSent) and NUMBER not in str(error)
    assert "Core.Unauthorized" in caplog.text and NUMBER not in caplog.text


def test_send_without_a_bus():
    with pytest.raises(SmsNotSent):
        SmsModem(lambda sms: None).send(MODEM, NUMBER, "Hi")


def test_from_the_sms_to_the_answer(bus_address, tmp_path):  # noqa: F811
    """All parts together: a number that is allowed later gets help."""
    manager = FakeModemManager(bus_address)
    connection = connect(bus_address)
    sms = SmsCommands(
        Registry(), SmsConfig(True, []),
        modem_cls=lambda received, changed: SmsModem(received, changed,
                                                     connection),
        handled_store=store(tmp_path / "handled.json"))
    sms.start()
    try:
        wait_for(lambda: sms.modem_present)
        manager.add(**{**WHOLE, "Text": "fmd help", "Timestamp": ""})
        sms.update(SmsConfig(True, [NUMBER]))
        manager.add(**{**WHOLE, "Text": "fmd help", "Timestamp": ""})
        wait_for(lambda: manager.sent)
        assert manager.sent[0] == (
            NUMBER, "No command works on this phone right now.")
    finally:
        sms.stop()
