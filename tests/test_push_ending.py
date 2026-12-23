"""Sign Out and a changed Push setting while the distributor is away
(issue #102): the registration stays in push.json until the distributor
could be told, at its return or at the next start. The real Client and
Push on a private D-Bus with a fake distributor; the server, the keyring
and the device loop are fakes. What a real KUnifiedPush does is not part
of these tests."""
import json
import os
import subprocess
import sys

import pytest

pytest.importorskip("gi")

from phosh_toolkit import tasks  # noqa: E402
from private_bus import (FakeDistributor, bus_address, connect,  # noqa: E402,F401
                         own, wait_for)
from reperio.client import Client  # noqa: E402
from reperio.device.commands import Registry  # noqa: E402
from reperio.device.wakeup.unifiedpush import (  # noqa: E402
    connector, distributor, ending)
from reperio.fmd.keys import KeyStore  # noqa: E402
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup import push_config, sms_config  # noqa: E402
from reperio.setup.push_config import AUTOMATIC, OFF  # noqa: E402
from test_locked_keyring import (CONFIG, LockedKeyring, Service,  # noqa: E402
                                 Sleep)

APP = "de.nexumia.Reperio"


class Rig:
    """The app's client on its own connection, as after a start."""

    def __init__(self, address, folder):
        self.address, self.folder = address, folder
        self.store = push_config.store(folder / "push.json")
        self.keyring = LockedKeyring()
        self.keyring.locked = False
        self.distributor = FakeDistributor(address)
        self.client = self.connection = None

    def sign_in(self):
        setup_config.store(self.folder / "account.json").save(CONFIG)
        KeyStore(self.keyring).save(b"m" * 32, b"p" * 32)

    def start(self):
        """A start of the app; one that ran before is gone."""
        if self.connection is not None:
            connector.unexport(self.connection, self._ids)
            self.connection.close_sync(None)
        self.connection = connect(self.address)
        self.client = Client(
            setup_config.store(self.folder / "account.json"),
            KeyStore(self.keyring), registry=Registry(),
            state_path=self.folder / "device.json", service_cls=QuietService,
            home=self.folder, bus=self.connection, service_name=APP,
            push_store=push_config.store(self.folder / "push.json"),
            sms_store=sms_config.store(self.folder / "sms.json"),
            sleep_cls=Sleep)
        self._ids = connector.export(self.connection, self.client)
        own(self.connection, APP)
        read = []
        self.client.start_saved(lambda _config: read.append(True))
        wait_for(lambda: read)

    def registered(self):
        """Wait for the endpoint; the token it belongs to."""
        wait_for(lambda: self.store.load().endpoint)
        return self.store.load().token

    def log_out(self):
        done = []
        self.client.log_out(lambda: done.append(True))
        wait_for(lambda: done)

    def leave(self):
        self.distributor.leave()

    def come_back(self):
        own(self.distributor.connection, self.distributor.name)

    def unregistered(self):
        return [token for _version, method, _service, token
                in self.distributor.calls if method == "Unregister"]


class QuietService(Service):
    """The device loop without its server: the push URL is accepted."""

    def __init__(self, account, *args, **kwargs):
        super().__init__(account, *args, **kwargs)
        account.call = lambda *_args: None

    def wake(self):
        pass


@pytest.fixture
def rig(bus_address, tmp_path):  # noqa: F811
    rig = Rig(bus_address, tmp_path)
    rig.sign_in()
    yield rig
    connector.unexport(rig.connection, rig._ids)


def settle():
    """Let a worker and what it queued run."""
    later = []
    tasks.run(lambda: None, lambda *_: later.append(True))
    wait_for(lambda: later)


@pytest.mark.parametrize("locked", [False, True])
def test_sign_out_without_the_distributor_ends_it_at_its_return(rig, locked):
    rig.start()
    token = rig.registered()
    if locked:
        rig.keyring.locked = True
        rig.start()
        assert rig.client.locked and rig.client.push is None
    rig.leave()
    rig.log_out()
    kept = rig.store.load()
    assert (kept.distributor, kept.token, kept.endpoint) == ("", "", "")
    assert kept.ending == [[rig.distributor.name, token]]
    assert rig.unregistered() == []

    rig.come_back()
    wait_for(lambda: rig.store.load().ending == [])
    assert rig.unregistered() == [token]
    assert rig.distributor.services == {}


def test_sign_out_without_the_distributor_ends_it_at_the_next_start(rig):
    rig.start()
    token = rig.registered()
    rig.leave()
    rig.log_out()
    rig.start()                 # the distributor is still away
    wait_for(lambda: not rig.client.needed)
    assert rig.store.load().ending == [[rig.distributor.name, token]]
    rig.connection.close_sync(None)
    rig.connection = None
    rig.come_back()             # while the app does not run

    rig.start()
    wait_for(lambda: rig.store.load().ending == [])
    assert rig.unregistered() == [token]
    # The process may end once this is done.
    wait_for(lambda: not rig.client.needed)


def test_the_next_sign_in_leaves_one_registration(rig):
    rig.start()
    old = rig.registered()
    rig.leave()
    rig.log_out()
    rig.sign_in()
    rig.start()
    rig.come_back()
    new = rig.registered()
    assert new != old
    wait_for(lambda: rig.distributor.services == {new: APP})
    wait_for(lambda: rig.store.load().ending == [])
    assert rig.unregistered() == [old] and rig.store.load().token == new


def test_push_turned_off_without_the_distributor(rig):
    rig.start()
    token = rig.registered()
    rig.leave()
    wait_for(lambda: rig.client.push.distributors == [])
    rig.client.set_push_choice(OFF)
    wait_for(lambda: rig.store.load().ending)
    rig.client.set_push_choice(AUTOMATIC)
    settle()
    assert rig.store.load().ending == [[rig.distributor.name, token]]
    rig.client.set_push_choice(OFF)
    rig.come_back()
    wait_for(lambda: rig.store.load().ending == [])
    assert rig.unregistered() == [token]
    assert rig.distributor.services == {}
    assert rig.store.load() == push_config.PushConfig(OFF)


def test_a_distributor_without_its_object_yet_was_not_told(
        bus_address, tmp_path):  # noqa: F811
    """Its name is on the bus before the object that takes the call."""
    name = "org.unifiedpush.Distributor.test"
    early, app = connect(bus_address), connect(bus_address)
    own(early, name)
    store = push_config.store(tmp_path / "push.json")
    store.retire(push_config.PushConfig(AUTOMATIC, name, "old"))
    ending.end(app, store, name, "old")
    assert store.load().ending == [[name, "old"]]


def test_a_distributor_of_version_1_need_not_reply(
        bus_address, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(distributor, "NO_REPLY_MS", 200)
    fake = FakeDistributor(bus_address, versions=(1,))
    store = push_config.store(tmp_path / "push.json")
    store.retire(push_config.PushConfig(AUTOMATIC, fake.name, "old"))
    app, done = connect(bus_address), []
    tasks.run(lambda: ending.end(app, store, fake.name, "old"),
              lambda *_: done.append(True))
    wait_for(lambda: done)
    assert fake.calls == [(1, "Unregister", None, "old")]
    assert store.load().ending == []


def test_sign_out_with_the_distributor_leaves_nothing(rig):
    rig.start()
    token = rig.registered()
    rig.log_out()
    assert rig.unregistered() == [token]
    assert rig.store.load() == push_config.PushConfig()


def test_started_by_a_push_after_sign_out_ends_it_and_quits(
        bus_address, tmp_path):  # noqa: F811
    """The real application as D-Bus activation starts it, without an
    account."""
    fake = FakeDistributor(bus_address)
    store = push_config.store(tmp_path / APP / "push.json")
    store.retire(push_config.PushConfig(AUTOMATIC, fake.name, "old"))
    env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=bus_address,
               XDG_CONFIG_HOME=str(tmp_path), XDG_DATA_HOME=str(tmp_path),
               GSETTINGS_BACKEND="memory",
               PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    child = subprocess.Popen(
        [sys.executable, "-c",
         "from reperio.application import Application\n"
         "Application().run(['reperio', '--service'])"], env=env)
    try:
        wait_for(lambda: child.poll() is not None, seconds=30)
    finally:
        child.kill()
        child.wait()
    assert child.returncode == 0
    assert fake.calls == [(2, "Unregister", None, "old")]
    assert store.load() == push_config.PushConfig()


def test_the_file_of_a_released_version_opens(tmp_path):
    """push.json as version 0.4.1 writes it, without "ending"."""
    path = tmp_path / "push.json"
    path.write_text(json.dumps({"version": 1, "account": {
        "choice": "auto", "distributor": "org.unifiedpush.Distributor.kde",
        "token": "t", "endpoint": "https://push.example.org/up"}}))
    store = push_config.store(path)
    config = store.load()
    assert config == push_config.PushConfig(
        "auto", "org.unifiedpush.Distributor.kde", "t",
        "https://push.example.org/up", [])
    store.retire(config)
    assert store.load() == push_config.PushConfig(
        ending=[["org.unifiedpush.Distributor.kde", "t"]])


def test_entries_that_are_no_registration_are_dropped(tmp_path):
    path = tmp_path / "push.json"
    good = ["org.unifiedpush.Distributor.kde", "t"]
    for ending, left in (([good, [], ["a"], [1, "t"], "ab", None], [good]),
                         (None, []), ("ab", [])):
        path.write_text(json.dumps({"account": {"ending": ending}}))
        assert push_config.store(path).load().ending == left


def test_a_save_keeps_what_is_still_to_end(tmp_path):
    """Push writes the file from its own copy while Endings changes the
    list."""
    store = push_config.store(tmp_path / "push.json")
    config = push_config.PushConfig("auto", "d", "t", "e")
    store.save(config)
    store.retire(config)
    store.save(push_config.PushConfig("auto", "d", "new"))
    assert store.load() == push_config.PushConfig(
        "auto", "d", "new", "", [["d", "t"]])
    store.ended("d", "t")
    store.ended("d", "t")
    assert store.load() == push_config.PushConfig("auto", "d", "new")
