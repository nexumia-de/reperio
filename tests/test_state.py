"""device/state.py: the last accepted command time in a file."""
import os

from reperio.device.state import State


def test_missing_file_reads_zero(tmp_path):
    assert State(tmp_path / "state.json").last_command_time() == 0


def test_survives_a_restart(tmp_path):
    path = tmp_path / "sub" / "state.json"
    State(path).set_last_command_time(1765800000000)
    assert State(path).last_command_time() == 1765800000000
    assert os.stat(path).st_mode & 0o777 == 0o600
    assert os.listdir(path.parent) == ["state.json"]
    State(path).set_last_command_time(1765800000001)
    assert State(path).last_command_time() == 1765800000001


def test_damaged_file_reads_zero(tmp_path):
    path = tmp_path / "state.json"
    for text in ("", "{", "[]", '{"lastCommandUnixMillis": "x"}',
                 '{"lastCommandUnixMillis": -1}',
                 '{"lastCommandUnixMillis": true}'):
        path.write_text(text)
        assert State(path).last_command_time() == 0
