"""platform/network_manager.py, bluez.py and rfkill.py against fake
services on a private bus (tests/fake_radios.py)."""
import threading

import pytest

pytest.importorskip("gi")

from gi.repository import Gio  # noqa: E402

from fake_radios import (  # noqa: E402
    WIRELESS, FakeBluez, FakeNetworkManager, FakeRfkill)
from private_bus import bus_address, connect, wait_for  # noqa: E402,F401
from reperio.device.commands import State  # noqa: E402
from reperio.device.commands.bluetoothscan import BluetoothScan  # noqa: E402
from reperio.device.commands.switch import Switch  # noqa: E402
from reperio.platform.bluez import SCAN_SECONDS, Bluez  # noqa: E402
from reperio.platform.dbus import (  # noqa: E402
    TIMEOUT_MS, Bus, DBusUnavailable)
from reperio.platform.network_manager import NetworkManager  # noqa: E402
from reperio.platform.rfkill import (  # noqa: E402
    POWER_ON_SECONDS, Bluetooth)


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


def test_bluetooth_tethering_is_a_connection(system, manager):
    manager.connect_to("gsm", ["10.2.3.4"])
    manager.connect_to("bluetooth", ["192.168.44.20"])
    assert in_worker(NetworkManager(system).addresses) == [
        ("bluetooth", "192.168.44.20"), ("mobile", "10.2.3.4")]


def test_any_type_with_the_default_route_is_a_connection(system, manager):
    manager.connect_to("802-3-ethernet")  # a port of the bridge
    manager.connect_to("bridge", ["172.17.0.1"])
    manager.connect_to("bridge", ["192.168.1.5"], default=True)
    manager.connect_to("vlan", v6=["2001:db8::5"], default6=True)
    assert in_worker(NetworkManager(system).addresses) == [
        ("other", "192.168.1.5"), ("other", "2001:db8::5")]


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


def test_the_very_first_scan_is_waited_for(system, manager):
    """NetworkManager sets LastScan when it begins and when it ends."""
    wifi = manager.add_device(last_scan=-1)
    manager.scanned = lambda: manager.add_point(wifi, b"Home", 40)
    waits = []

    def wait(seconds):
        waits.append(seconds)
        if len(waits) == 4:
            manager.finish_scan(wifi)

    assert in_worker(NetworkManager(system, wait).scan) == ("Home",)
    assert len(waits) == 4 and manager.scans == 1
    assert manager.objects[wifi, WIRELESS]["LastScan"] == 1001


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


# The Bluetooth switch and the adapter

class Clock:
    """Time that passes only by waiting."""

    def __init__(self):
        self.now = 0
        self.waits = []

    def __call__(self):
        return self.now

    def wait(self, seconds):
        self.waits.append(seconds)
        self.now += seconds


def switch(system, clock=None):
    clock = clock or Clock()
    return Bluetooth(system, Bluez(system), clock.wait, clock)


def answers(system):
    """What `bluetooth` and `bluetoothscan` answer."""
    bluetooth = switch(system)
    scan = BluetoothScan(Bluez(system, lambda seconds: None), bluetooth)
    return [in_worker(lambda: Switch(bluetooth, "").run(())),
            in_worker(lambda: scan.run(()))]


@pytest.mark.parametrize("blocked, powered, state", [
    (False, False, "off"),    # AutoEnable=false, bluetoothctl power off
    (True, False, "off"),
    (False, None, "missing"),
    (True, None, "off")])     # some adapters vanish in airplane mode
def test_both_commands_give_the_same_state(
        bus_address, system, bluez, blocked, powered, state):  # noqa: F811
    FakeRfkill(bus_address, blocked)
    bluez.powered = powered
    assert answers(system) == [[State(state)], [State(state)]]


def test_bluetooth_is_on_when_the_adapter_is_or_nobody_knows_it(
        bus_address, system):  # noqa: F811
    rfkill = FakeRfkill(bus_address)
    assert in_worker(switch(system).get) is True  # no BlueZ
    rfkill.blocked = True
    assert in_worker(switch(system).get) is False
    rfkill.blocked = False
    FakeBluez(bus_address)
    assert in_worker(switch(system).get) is True


def test_no_switch_and_no_adapter(system, bluez):
    bluez.powered = None
    scan = BluetoothScan(Bluez(system), switch(system))
    assert in_worker(lambda: scan.run(())) == [State("missing")]


def test_bluetooth_on_powers_the_adapter(
        bus_address, system, bluez):  # noqa: F811
    rfkill = FakeRfkill(bus_address, blocked=True)
    bluez.powered = False
    bluez.power_errors = ["BlueZ is still at it"]
    clock = Clock()
    in_worker(lambda: switch(system, clock).set(True))
    assert bluez.powered and not rfkill.blocked and len(clock.waits) == 2


def test_bluetooth_on_leaves_a_powered_adapter_alone(
        bus_address, system, bluez):  # noqa: F811
    def changed(blocked):
        bluez.powered = not blocked

    rfkill = FakeRfkill(bus_address, blocked=True, changed=changed)
    bluez.powered = False
    clock = Clock()
    in_worker(lambda: switch(system, clock).set(True))
    assert not rfkill.blocked and "Powered" not in bluez.calls
    in_worker(lambda: switch(system, clock).set(False))
    assert rfkill.blocked and "Powered" not in bluez.calls
    assert not clock.waits


@pytest.mark.parametrize("powered", [False, None])
def test_bluetooth_that_stays_off_is_a_failure(
        bus_address, system, bluez, powered):  # noqa: F811
    FakeRfkill(bus_address)
    bluez.powered = powered
    bluez.power_errors = ["no"] * 100
    with pytest.raises(DBusUnavailable):
        in_worker(lambda: switch(system).set(True))


def test_an_adapter_that_does_not_answer_is_not_waited_for_much_longer(
        bus_address, system):  # noqa: F811
    """Each try then takes the time limit of a D-Bus call."""
    FakeRfkill(bus_address)
    clock = Clock()

    class Hangs:
        def available(self):
            return True

        def powered(self):
            return False

        def power_on(self):
            clock.now += TIMEOUT_MS / 1000

    with pytest.raises(DBusUnavailable):
        in_worker(lambda: Bluetooth(system, Hangs(), clock.wait,
                                    clock).set(True))
    assert POWER_ON_SECONDS <= clock.now < 2 * POWER_ON_SECONDS
