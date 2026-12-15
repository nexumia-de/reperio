"""End to end against the local FMD Server container: a controller
posts an encrypted `locate`, one cycle of the device loop answers with
the fixed location of a test-only command, the controller decrypts it;
a replayed and an old command are refused. Real Argon2id, real HTTP.

The controller is a second login to the same account, as FMD's web
client is; what it sends and reads is in loop_fakes.py."""
import time
import uuid

import pytest

from account_fakes import Keyring
from loop_fakes import FIXED, FakeLocate, MemoryState, open_locations, seal_command
from reperio.device.commands import Registry
from reperio.device.loop import Loop
from reperio.fmd import api as fmd_api
from reperio.fmd.account import Account
from reperio.fmd.keys import KeyStore
from transport import Transport

pytestmark = pytest.mark.server

PASSPHRASE = "correct horse ä\U0001f511"


def _account(url, name):
    return Account(fmd_api.Api(url, Transport()), name, KeyStore(Keyring()))


def test_controller_locates_the_device(fmd_server):
    name = "reperio-" + uuid.uuid4().hex[:12]
    device = _account(fmd_server, name)
    device.register(PASSPHRASE)
    controller = _account(fmd_server, name)
    controller.login(PASSPHRASE)
    api = controller.api

    def pending():
        return controller.call(api.get_items, fmd_api.COMMAND)

    def locations():
        return open_locations(name, controller.master_key(),
                              controller.call(api.get_items, fmd_api.LOCATION))

    locate = FakeLocate()
    registry = Registry()
    registry.register("locate", locate)
    state = MemoryState()
    loop = Loop(device, registry, state)

    # Nothing to do yet.
    assert loop.run_once() == 0
    assert locations() == []

    # The controller sends `locate` under its own clock.
    sent_at = int(time.time() * 1000)
    command = seal_command(name, controller.master_key(), "locate gps", sent_at)
    controller.call(api.post_items, fmd_api.COMMAND, [command])
    assert [e["clientItemIdHex"] for e in pending()] == [command["clientItemIdHex"]]

    # One cycle: run, delete, upload.
    assert loop.run_once() == 1
    assert locate.runs == [("gps",)]
    assert state.last == sent_at
    assert pending() == []
    assert locations() == [FIXED]
    assert (FIXED.lat, FIXED.lon) == (locations()[0].lat, locations()[0].lon)

    # The same item again (a server replaying it) and a command older
    # than the accepted one: deleted, not run, no new location.
    controller.call(api.post_items, fmd_api.COMMAND, [command])
    old = seal_command(name, controller.master_key(), "locate", sent_at - 1)
    controller.call(api.post_items, fmd_api.COMMAND, [old])
    assert len(pending()) == 2
    assert loop.run_once() == 0
    assert len(locate.runs) == 1
    assert pending() == []
    assert len(locations()) == 1

    # A newer command works again; a command this device has nothing
    # for is deleted without an answer.
    controller.call(api.post_items, fmd_api.COMMAND, [
        seal_command(name, controller.master_key(), "ring", sent_at + 1),
        seal_command(name, controller.master_key(), "locate", sent_at + 2)])
    assert loop.run_once() == 1
    assert pending() == []
    assert len(locations()) == 2

    device.delete()
