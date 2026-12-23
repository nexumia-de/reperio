"""platform/network_manager.py and bluez.py against fake services on a
private bus (tests/fake_radios.py)."""
import threading

import pytest

pytest.importorskip("gi")

from gi.repository import Gio  # noqa: E402

from fake_radios import FakeBluez, FakeNetworkManager  # noqa: E402
from private_bus import bus_address, connect, wait_for  # noqa: E402,F401
from reperio.platform.bluez import SCAN_SECONDS, Bluez  # noqa: E402
from reperio.platform.dbus import Bus, DBusUnavailable  # noqa: E402
from reperio.platform.network_manager import NetworkManager  # noqa: E402


@pytest.fixture
def system(bus_address):  # noqa: F811
    return Bus(Gio.BusType.SYSTEM, connect(bus_address))


@pytest.fixture
def manager(bus_address):  # noqa: F811
    return FakeNetworkManager(bus_address)


@pytest.fixture
def bluez(bus_address):  # noqa: F811
    return FakeBluez(bus_address)


def in_worker(function):
    """The result of `function` in a thread, while this one runs the main
    loop the fakes answer from."""
    result = []

    def run():
        try:
            result.append((function(), None))
        except Exception as error:
            result.append((None, error))

    threading.Thread(target=run, daemon=True).start()
    wait_for(lambda: result)
    value, error = result[0]
    if error is not None:
        raise error
    return value


def test_without_the_services(system):
    assert not in_worker(NetworkManager(system).available)
    assert not in_worker(Bluez(system).available)


# NetworkManager

def test_addresses_one_per_connection_the_most_useful_first(system, manager):
    manager.connect_to("loopback", ["127.0.0.1"])
    manager.connect_to("gsm", v6=["fe80::1", "2001:db8::7"])
    manager.connect_to("bridge", ["172.17.0.1"])
    manager.connect_to("wireguard", ["10.8.0.2"])
    manager.connect_to("802-3-ethernet", ["192.0.2.9"], state=1)
    manager.connect_to("802-11-wireless", ["192.168.1.20", "192.168.1.21"],
                       ["2001:db8::8"])
    manager.connect_to("tun")
    nm = NetworkManager(system)
    assert in_worker(nm.available)
    assert in_worker(nm.addresses) == [
        ("wifi", "192.168.1.20"), ("vpn", "10.8.0.2"),
        ("mobile", "2001:db8::7")]


def test_scan_waits_for_the_new_list(system, manager):
    manager.add_device(kind=1)
    wifi = manager.add_device()
    manager.add_point(wifi, b"Home", 40, in_use=True)
    manager.add_point(wifi, b"Cafe", 55)
    manager.add_point(wifi, b"Cafe", 70)
    manager.add_point(wifi, b"", 90)
    manager.scanned = lambda: manager.add_point(wifi, b"Station \xff", 60)
    waits = []
    nm = NetworkManager(system, waits.append)
    assert in_worker(nm.scan) == ("Home", "Cafe", "Station \ufffd")
    assert manager.scans == 1 and len(waits) == 1


def test_a_refused_scan_answers_what_is_known(system, manager):
    wifi = manager.add_device()
    manager.add_point(wifi, b"Home", 40)
    manager.refuse = True
    waits = []
    assert in_worker(NetworkManager(system, waits.append).scan) == ("Home",)
    assert waits == []


def test_wifi_off_or_without_networks(system, manager):
    nm = NetworkManager(system, lambda seconds: None)
    assert in_worker(nm.scan) == ()
    manager.objects["/org/freedesktop/NetworkManager",
                    "org.freedesktop.NetworkManager"][
                        "WirelessEnabled"] = False
    assert in_worker(nm.scan) is None


# BlueZ

def test_devices_heard_or_connected(system, bluez):
    bluez.known = [{"Name": "Paired, not here", "Alias": "x"},
                   {"Name": "Watch", "Connected": True}]
    bluez.near = [{"Alias": "5C-01-02-03-04-05", "RSSI": -50},
                  {"Name": "TV", "RSSI": -80},
                  {"Name": "Headphones", "RSSI": -40}]
    waits = []
    scanner = Bluez(system, waits.append)
    assert in_worker(scanner.available)
    assert in_worker(scanner.scan) == ["Watch", "Headphones", "", "TV"]
    assert waits == [SCAN_SECONDS]
    assert not bluez.scanning and bluez.calls[-1] == "StopDiscovery"


def test_bluetooth_off_is_not_turned_on(system, bluez):
    bluez.powered = False
    assert in_worker(Bluez(system, None).scan) is None
    assert bluez.calls == ["GetManagedObjects"]


def test_a_scan_that_was_not_stopped_does_not_block_the_next(system, bluez):
    bluez.near = [{"Name": "TV", "RSSI": -80}]
    scanner = Bluez(system, lambda seconds: None)
    bluez.fail = {"StopDiscovery": "org.bluez.Error.Failed"}
    assert in_worker(scanner.scan) == ["TV"]
    bluez.fail = {"StartDiscovery": "org.bluez.Error.InProgress"}
    assert in_worker(scanner.scan) == ["TV"]
    bluez.fail = {"StartDiscovery": "org.bluez.Error.Failed"}
    with pytest.raises(DBusUnavailable):
        in_worker(scanner.scan)


def test_a_start_without_an_answer_is_stopped_all_the_same(system, bluez):
    class Impatient(Bus):
        """Gives up on StartDiscovery, which BlueZ carries out."""

        def call(self, name, path, interface, method, *args, **kwargs):
            reply = super().call(name, path, interface, method, *args,
                                 **kwargs)
            if method == "StartDiscovery":
                raise DBusUnavailable("timed out")
            return reply

    bus = Impatient(Gio.BusType.SYSTEM, system._get())
    with pytest.raises(DBusUnavailable):
        in_worker(Bluez(bus, None).scan)
    assert not bluez.scanning and bluez.calls[-1] == "StopDiscovery"
