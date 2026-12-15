"""device/commands: the registry."""
import pytest

from reperio.device.commands import AVAILABLE, Registry


class Command:
    def __init__(self, available=AVAILABLE):
        self._available = available

    def available(self):
        return self._available

    def run(self, args):
        return []


def test_register_and_get():
    registry = Registry()
    ring = Command()
    registry.register("ring", ring)
    assert registry.get("ring") is ring
    assert registry.get("locate") is None
    assert registry.names() == ["ring"]


def test_only_fmd_commands_once():
    registry = Registry()
    with pytest.raises(ValueError):
        registry.register("selfdestruct", Command())
    registry.register("ring", Command())
    with pytest.raises(ValueError):
        registry.register("ring", Command())


def test_status_lists_availability_with_reason():
    registry = Registry()
    registry.register("ring", Command())
    registry.register("locate", Command((False, "No location service.")))
    assert registry.status() == {
        "locate": (False, "No location service."),
        "ring": (True, ""),
    }
