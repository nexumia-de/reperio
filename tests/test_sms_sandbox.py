"""SMS through the D-Bus filter of the Flatpak sandbox, with the system
bus names of the manifest: signals, properties and sending all pass."""
import threading

import pytest

pytest.importorskip("gi")

from fake_modem_manager import (  # noqa: E402
    MODEM, NAME, FakeModemManager)
from private_bus import bus_address, connect, wait_for  # noqa: E402,F401
from reperio.platform.dbus import Bus  # noqa: E402
from reperio.platform.sms_modem import SmsModem  # noqa: E402
from sandbox_proxy import sandboxed, system_talk_names  # noqa: E402

NUMBER = "+491711234567"
WHOLE = dict(State=3, PduType=1, Number=NUMBER, Text="fmd ring",
             Timestamp="2026-12-22T14:03:00+01")


@pytest.fixture
def got():
    return []


@pytest.fixture
def modem(bus_address, tmp_path, got):  # noqa: F811
    """Reperio's side, inside the sandbox."""
    with sandboxed(bus_address, tmp_path, system_talk_names()) as address:
        modem = SmsModem(got.append, connection=connect(address))
        modem.start()
        yield modem
        modem.stop()


def test_received_and_waiting_sms_pass(modem, bus_address, got):  # noqa: F811
    manager = FakeModemManager(bus_address, modem=False)
    wait_for(lambda: modem.present is False)
    manager.add(announce=False, **{**WHOLE, "Text": "waiting"})
    manager.plug_in()
    wait_for(lambda: got)
    manager.add(**WHOLE)
    wait_for(lambda: len(got) == 2)
    assert [(sms.text, sms.live) for sms in got] == [
        ("waiting", False), ("fmd ring", True)]
    manager.pull_out()
    wait_for(lambda: modem.present is False)


def test_sms_in_parts_passes(modem, bus_address, got):  # noqa: F811
    manager = FakeModemManager(bus_address)
    wait_for(lambda: modem.present)
    path = manager.add(**{**WHOLE, "State": 2, "Text": ""})
    # Followed only once its type was read; the rest comes by signal.
    wait_for(lambda: path in modem._readers
             and modem._readers[path]._properties)
    manager.change(path, Text="fmd lock and more", State=3)
    manager.delete(path)
    wait_for(lambda: got)
    assert got[0].text == "fmd lock and more"


def test_an_answer_is_sent(modem, bus_address):  # noqa: F811
    manager = FakeModemManager(bus_address)
    wait_for(lambda: modem.present)
    worker = threading.Thread(
        target=modem.send, args=(MODEM, NUMBER, "Ringing."))
    worker.start()
    wait_for(lambda: not worker.is_alive())
    assert manager.sent == [(NUMBER, "Ringing.")]


def test_without_the_permission_nothing_passes(
        bus_address, tmp_path):  # noqa: F811
    """The filter is real: the tests above depend on the manifest."""
    FakeModemManager(bus_address)
    names = [name for name in system_talk_names() if name != NAME]
    assert Bus(None, connect(bus_address)).has_owner(NAME)
    with sandboxed(bus_address, tmp_path, names) as address:
        assert not Bus(None, connect(address)).has_owner(NAME)
