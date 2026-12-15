"""What the device loop tests share: an account and its server in
memory, a state store in memory, a command that answers a fixed
location, and the controller's side of the protocol (what the web
client does in web/src/lib/apiv2.ts sendCommand and getLocations of
fmd-server 294e4953: seal the command text as a `command` item under
its own clock, post it, later open the `location` items)."""
from reperio.device.commands import Registry
from reperio.device.loop import Loop
from reperio.fmd import api as fmd_api
from reperio.fmd import crypto, items, wire
from reperio.fmd.errors import NotFound

NAME = "alice_1"
T0 = 1765800000000
K_MASTER = bytes(range(32))
FIXED = items.Location(lat=52.52, lon=13.405, provider="fake", bat=77,
                       date=1765800000000, accuracy=12.5)


class FakeApi:
    """The data endpoints of reperio.fmd.api.Api; `fail` maps a method
    name to an exception to raise once."""

    def __init__(self):
        self.data = {t: [] for t in fmd_api.DATA_TYPES}
        self.calls = []
        self.fail = {}

    def _enter(self, name, *args):
        self.calls.append((name, *args))
        if name in self.fail:
            raise self.fail.pop(name)

    def get_items(self, token, data_type):
        self._enter("get_items", data_type)
        return list(self.data[data_type])

    def post_items(self, token, data_type, entries):
        self._enter("post_items", data_type)
        self.data[data_type].extend(entries)

    def delete_item(self, token, data_type, item_id_hex):
        self._enter("delete_item", data_type, item_id_hex)
        before = len(self.data[data_type])
        self.data[data_type] = [e for e in self.data[data_type]
                                if not isinstance(e, dict)
                                or e.get(wire.ID) != item_id_hex]
        if len(self.data[data_type]) == before:
            raise NotFound("404", 404)

    def deleted(self):
        return [c[2] for c in self.calls if c[0] == "delete_item"]


class FakeAccount:
    """The part of reperio.fmd.account.Account the loop uses."""

    def __init__(self, api=None, username=NAME, k_master=K_MASTER):
        self.api = api or FakeApi()
        self.username = username
        self._k_master = k_master

    def master_key(self):
        return self._k_master

    def call(self, request, *args):
        return request("token", *args)


class MemoryState:
    def __init__(self, last=0):
        self.last = last
        self.writes = []

    def last_command_time(self):
        return self.last

    def set_last_command_time(self, time_ms):
        self.last = time_ms
        self.writes.append(time_ms)


class FakeLocate:
    """A command under the contract that answers FIXED."""

    def __init__(self, available=(True, ""), answers=(FIXED,), error=None):
        self._available = available
        self._answers = answers
        self._error = error
        self.runs = []

    def available(self):
        return self._available

    def run(self, args):
        self.runs.append(args)
        if self._error:
            raise self._error
        return list(self._answers)


# The controller


def seal_command(username, k_master, text, time_ms):
    """The `command` item a controller posts, as API object."""
    return seal_command_bytes(username, k_master,
                              items.build_command(text), time_ms)


def seal_command_bytes(username, k_master, plaintext, time_ms):
    kek = crypto.item_key(username, k_master, fmd_api.COMMAND)
    return wire.to_wire(crypto.seal_item(
        username, kek, fmd_api.COMMAND, plaintext, time_ms))


def open_locations(username, k_master, entries):
    """The locations a controller reads out of GET /data/location."""
    kek = crypto.item_key(username, k_master, fmd_api.LOCATION)
    return [items.Location.from_json(crypto.open_item(
        username, kek, wire.from_wire(fmd_api.LOCATION, entry)))
        for entry in entries]


class Rig:
    """A loop with one command, `locate`, on the fakes above."""

    def __init__(self, last=0, **locate):
        self.account = FakeAccount()
        self.api = self.account.api
        self.state = MemoryState(last)
        self.locate = FakeLocate(**locate)
        self.registry = Registry()
        self.registry.register("locate", self.locate)
        self.loop = Loop(self.account, self.registry, self.state,
                         clock=lambda: T0 + 5000)

    def send(self, text, time_ms=T0, k_master=K_MASTER, username=NAME):
        entry = seal_command(username, k_master, text, time_ms)
        self.api.data["command"].append(entry)
        return entry

    def locations(self):
        return open_locations(NAME, K_MASTER, self.api.data["location"])
