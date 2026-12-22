"""feedbackd's important apps: the GVDB reader against a database dconf
0.40 wrote (tests/vectors/dconf-user.gvdb: `allow-important` =
['org.example.Custom'] and /org/other/x = 4), and allowing keeps every
entry already there or starts from feedbackd's default."""
from pathlib import Path

import pytest

from reperio.platform import gvdb
from reperio.platform.dconf import Dconf
from reperio.platform.important_apps import DEFAULT, KEY, ImportantApps

VECTOR = Path(__file__).parent / "vectors" / "dconf-user.gvdb"


def test_gvdb_reads_values_and_misses():
    data = VECTOR.read_bytes()
    assert gvdb.read(data, KEY) == ["org.example.Custom"]
    assert gvdb.read(data, "/org/other/x") == 4
    assert gvdb.read(data, "/org/other/y") is None


def test_gvdb_refuses_other_data():
    with pytest.raises(ValueError):
        gvdb.read(b"not a database at all, really", KEY)


class Bus:
    def __init__(self):
        self.calls = []

    def can_reach(self, name):
        return True

    def call(self, *args):
        self.calls.append(args)


def written(bus):
    from gi.repository import GLib
    data = bus.calls[-1][4].unpack()[0]
    changes = GLib.Variant.new_from_bytes(
        GLib.VariantType.new("a{smv}"), GLib.Bytes.new(bytes(data)), False)
    return changes.unpack()


def test_allow_keeps_the_entries_there(tmp_path):
    database = tmp_path / "user"
    database.write_bytes(VECTOR.read_bytes())
    bus = Bus()
    apps = ImportantApps(bus, "de.nexumia.Reperio", Dconf(bus, database))
    assert apps.allowed() is False and apps.can_allow()
    apps.allow()
    assert written(bus) == {KEY: ["org.example.Custom",
                                  "de.nexumia.Reperio"]}


def test_allow_starts_from_the_default_without_a_database(tmp_path):
    bus = Bus()
    apps = ImportantApps(bus, "de.nexumia.Reperio",
                         Dconf(bus, tmp_path / "missing"))
    apps.allow()
    assert written(bus) == {KEY: list(DEFAULT) + ["de.nexumia.Reperio"]}


def test_unreadable_database_cannot_allow(tmp_path):
    database = tmp_path / "user"
    database.write_bytes(b"garbage")
    bus = Bus()
    apps = ImportantApps(bus, "de.nexumia.Reperio", Dconf(bus, database))
    assert apps.allowed() is None and not apps.can_allow()


def test_a_hidden_dconf_folder_cannot_allow(tmp_path):
    """The user may have a list this app cannot see: never replace it."""
    bus = Bus()
    apps = ImportantApps(bus, "de.nexumia.Reperio",
                         Dconf(bus, tmp_path / "hidden" / "user"))
    assert apps.allowed() is None and not apps.can_allow()
    with pytest.raises(OSError):
        apps.allow()
    assert bus.calls == []
