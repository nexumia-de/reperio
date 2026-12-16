"""The UnifiedPush connector and distributor calls over a private
D-Bus daemon with a fake distributor (versions 1 and 2)."""
import threading

import pytest

pytest.importorskip("gi")
from gi.repository import GLib  # noqa: E402

from private_bus import (FakeDistributor, bus_address, connect,  # noqa: E402,F401
                         own, wait_for)
from reperio.device.wakeup.unifiedpush import connector, distributor  # noqa: E402
from reperio.device.wakeup.unifiedpush.push import Push  # noqa: E402
from reperio.setup import push_config  # noqa: E402
from reperio.setup.push_config import OFF  # noqa: E402

APP = "de.nexumia.Reperio"
ENDPOINT = "https://push.example.org/upAbC?up=1"


class Handler:
    def __init__(self):
        self.calls = []

    def new_endpoint(self, token, endpoint):
        self.calls.append(("endpoint", token, endpoint))

    def unregistered(self, token):
        self.calls.append(("unregistered", token))

    def message(self, token):
        self.calls.append(("message", token))


def in_thread(job):
    result = {}

    def run():
        try:
            result["value"] = job()
        except Exception as error:  # noqa: BLE001
            result["error"] = error
    threading.Thread(target=run, daemon=True).start()
    wait_for(lambda: result)
    if "error" in result:
        raise result["error"]
    return result["value"]


@pytest.fixture
def app(bus_address):  # noqa: F811
    connection = connect(bus_address)
    handler = Handler()
    ids = connector.export(connection, handler)
    own(connection, APP)
    yield connection, handler
    connector.unexport(connection, ids)


@pytest.mark.parametrize("version", [1, 2])
def test_connector_calls_reach_the_handler(bus_address, app, version):  # noqa: F811
    _connection, handler = app
    fake = FakeDistributor(bus_address)
    fake.send(APP, "NewEndpoint", version, token="t1", endpoint=ENDPOINT)
    fake.send(APP, "Message", version, token="t1", message=b"\x00\xff",
              id="m1")
    fake.send(APP, "Unregistered", version, token="t1")
    wait_for(lambda: len(handler.calls) == 3)
    assert handler.calls == [("endpoint", "t1", ENDPOINT),
                             ("message", "t1"), ("unregistered", "t1")]


def test_connector_ignores_invalid_calls(bus_address, app):  # noqa: F811
    _connection, handler = app
    fake = FakeDistributor(bus_address)
    fake.send(APP, "NewEndpoint", token="t1", endpoint="not_an_url")
    fake.send(APP, "NewEndpoint", token="", endpoint=ENDPOINT)
    fake.send(APP, "NewEndpoint", token="t1",
              endpoint="https://x.org/" + "a" * 1000)
    fake.send(APP, "Message", token="t" * 101)
    fake.send(APP, "Message", token="t2")
    wait_for(lambda: handler.calls)
    assert handler.calls == [("message", "t2")]


@pytest.mark.parametrize("versions", [(1, 2), (1,)])
def test_register_and_unregister(bus_address, app, versions):  # noqa: F811
    connection, handler = app
    fake = FakeDistributor(bus_address, versions=versions)
    assert in_thread(lambda: distributor.find(connection)) == [fake.name]
    reason = in_thread(lambda: distributor.register(
        connection, fake.name, APP, "t1", "test"))
    assert reason == ""
    wait_for(lambda: handler.calls)
    assert handler.calls == [("endpoint", "t1", ENDPOINT)]
    assert fake.calls[0] == (max(versions), "Register", APP, "t1")
    in_thread(lambda: distributor.unregister(connection, fake.name, "t1"))
    wait_for(lambda: len(handler.calls) == 2)
    assert handler.calls[1] == ("unregistered", "t1")


def test_register_refused(bus_address, app):  # noqa: F811
    connection, _handler = app
    fake = FakeDistributor(bus_address, refuse="ACTION_REQUIRED")
    assert in_thread(lambda: distributor.register(
        connection, fake.name, APP, "t1", "test")) == "ACTION_REQUIRED"


def test_register_without_distributor_raises(bus_address, app):  # noqa: F811
    connection, _handler = app
    with pytest.raises(distributor.DistributorError):
        in_thread(lambda: distributor.register(
            connection, "org.unifiedpush.Distributor.none", APP, "t", "d"))


class Client:
    """The connector's handler as the application has it."""

    def __init__(self):
        self.push = None

    def new_endpoint(self, token, endpoint):
        self.push.new_endpoint(token, endpoint)

    def unregistered(self, token):
        self.push.unregistered(token)

    def message(self, token):
        self.push.message(token)


def test_push_end_to_end(bus_address, tmp_path):  # noqa: F811
    """Register through Automatic, upload the endpoint, wake on a push,
    follow the distributor leaving and coming back, Off clears."""
    connection = connect(bus_address)
    client = Client()
    ids = connector.export(connection, client)
    own(connection, APP)
    uploads, wakes = [], []
    store = push_config.store(tmp_path / "push.json")
    push = Push(connection, APP, uploads.append, lambda: wakes.append(1),
                store, environ={})
    client.push = push
    fake = FakeDistributor(bus_address)
    push.start()
    wait_for(lambda: uploads == [ENDPOINT])
    token = store.load().token
    assert store.load().distributor == fake.name and token
    assert str(push.summary()) == "Test · push.example.org · Registered"

    fake.send(APP, "Message", token=token, message=b"{}")
    fake.send(APP, "Message", token="other", message=b"{}")
    wait_for(lambda: wakes)
    GLib.MainContext.default().iteration(False)
    assert wakes == [1]

    # A restart of the distributor keeps the registration and token.
    fake.leave()
    wait_for(lambda: push.distributors == [])
    assert "not running" in push.summary().effect
    calls = len(fake.calls)
    own(fake.connection, fake.name)
    wait_for(lambda: len(fake.calls) > calls)
    assert fake.calls[-1] == (2, "Register", APP, token)
    assert uploads == [ENDPOINT]

    push.set_choice(OFF)
    wait_for(lambda: uploads == [ENDPOINT, ""])
    wait_for(lambda: (2, "Unregister", None, token) in fake.calls)
    wait_for(lambda: store.load().token == "")
    assert store.load().choice == OFF and push.summary().registration == "Off"
    push.stop()
    connector.unexport(connection, ids)


def test_push_without_distributor(bus_address, tmp_path):  # noqa: F811
    connection = connect(bus_address)
    uploads = []
    push = Push(connection, APP, uploads.append, lambda: None,
                push_config.store(tmp_path / "push.json"), environ={})
    push.start()
    wait_for(lambda: push.distributors == [] and uploads == [""])
    assert push.summary().effect.startswith("No push service is installed")
    assert push.choices() == [("auto", "Automatic"), ("off", "Off")]
    push.stop()
