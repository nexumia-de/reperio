"""device/loop.py against an account and a server in memory."""
import logging

import pytest

from loop_fakes import (FIXED, K_MASTER, NAME, T0, Rig, seal_command,
                        seal_command_bytes)
from reperio.device.commands import State
from reperio.fmd import errors, items, wire

SECRET_ARG = "hunter2-secret-argument"


def test_runs_a_command_and_uploads_its_answer():
    rig = Rig()
    entry = rig.send("locate gps")
    assert rig.loop.run_once() == 1
    assert rig.locate.runs == [("gps",)]
    assert rig.api.data["command"] == []
    assert rig.state.last == T0
    assert rig.locations() == [FIXED]
    uploaded = rig.api.data["location"][0]
    assert uploaded[wire.TIME] == T0 + 5000
    assert uploaded[wire.ID] != entry[wire.ID]
    names = [c[0] for c in rig.api.calls]
    assert names == ["get_items", "delete_item", "post_items"]


def test_nothing_pending():
    rig = Rig()
    assert rig.loop.run_once() == 0
    assert rig.state.writes == []


def test_time_is_stored_before_the_command_runs():
    rig = Rig()
    seen = []
    rig.locate.run = lambda args: seen.append(rig.state.last) or []
    rig.send("locate")
    rig.loop.run_once()
    assert seen == [T0]


def test_commands_run_in_the_order_of_their_time():
    rig = Rig()
    rig.send("locate gps", T0 + 2)
    rig.send("locate cell", T0 + 1)
    assert rig.loop.run_once() == 2
    assert rig.locate.runs == [("cell",), ("gps",)]
    assert rig.state.last == T0 + 2


@pytest.mark.parametrize("time_ms", [T0, T0 - 1])
def test_old_or_replayed_command_is_deleted_not_run(time_ms):
    rig = Rig(last=T0)
    entry = rig.send("locate", time_ms)
    assert rig.loop.run_once() == 0
    assert rig.locate.runs == []
    assert rig.api.deleted() == [entry[wire.ID]]
    assert rig.api.data["location"] == []
    assert rig.state.last == T0


def test_the_same_item_served_again_runs_once():
    rig = Rig()
    entry = rig.send("locate")
    rig.loop.run_once()
    rig.api.data["command"].append(entry)  # the server replays it
    assert rig.loop.run_once() == 0
    assert len(rig.locate.runs) == 1
    assert rig.api.data["command"] == []


def test_two_commands_of_the_same_time_run_once():
    rig = Rig()
    rig.send("locate gps")
    rig.send("locate cell")
    assert rig.loop.run_once() == 1
    assert rig.api.data["command"] == []


def _changed(entry, **fields):
    return {**entry, **fields}


def test_undecryptable_commands_are_deleted_and_do_not_count():
    rig = Rig()
    other_key = rig.send("locate", T0 + 9, k_master=bytes(32))
    other_user = rig.send("locate", T0 + 8, username="bob")
    moved = _changed(seal_command(NAME, K_MASTER, "locate", T0 + 1),
                     **{wire.TIME: T0 + 7})  # the server changed the time
    rig.api.data["command"].append(moved)
    assert rig.loop.run_once() == 0
    assert rig.locate.runs == []
    assert rig.state.writes == []  # a forged time cannot move the counter
    assert sorted(rig.api.deleted()) == sorted(
        e[wire.ID] for e in (other_key, other_user, moved))


def test_malformed_items_are_deleted_where_possible():
    rig = Rig()
    good = seal_command(NAME, K_MASTER, "locate", T0)
    rig.api.data["command"] += [
        _changed(good, **{wire.ID: "abcd"}),             # wrong id length
        _changed(good, **{wire.ID: "zz", wire.TIME: 5}),  # not hex
        _changed(good, **{wire.ID: 7}),
        _changed(good, **{wire.ID: "00" * 16, wire.TIME: "soon"}),
        _changed(good, **{wire.ID: "11" * 16, wire.CIPHERTEXT: "%%%"}),
        _changed(good, **{wire.ID: "22" * 16, wire.TIME: True}),
        "not an object",
    ]
    assert rig.loop.run_once() == 0
    assert rig.locate.runs == []
    assert sorted(rig.api.deleted()) == ["00" * 16, "11" * 16, "22" * 16,
                                         "abcd"]


@pytest.mark.parametrize("text", [
    "selfdestruct " + SECRET_ARG,       # not an FMD command
    SECRET_ARG,                         # read as a PIN
    SECRET_ARG + " selfdestruct",
    SECRET_ARG + " ring soon",
    "ring " + SECRET_ARG,               # bad option
    "lock " + SECRET_ARG,               # known, nothing registered
    "   ",
])
def test_unknown_or_unsupported_commands_are_deleted_once(text, caplog):
    rig = Rig()
    caplog.set_level(logging.DEBUG)
    rig.api.data["command"].append(
        seal_command_bytes(NAME, K_MASTER, text.encode(), T0))
    assert rig.loop.run_once() == 0
    assert rig.api.data["command"] == []
    assert rig.state.last == T0  # authentic: it counts, never comes back
    assert SECRET_ARG not in caplog.text
    assert rig.loop.run_once() == 0


@pytest.mark.parametrize("text", [
    "locate gps ring lock",             # no help-loop guard on this route
    "1234 locate",                      # a PIN changes nothing here
])
def test_server_commands_need_no_guard_and_no_pin(text):
    rig = Rig()
    rig.send(text)
    assert rig.loop.run_once() == 1
    assert len(rig.locate.runs) == 1


def test_command_that_is_not_utf8_is_deleted():
    rig = Rig()
    rig.api.data["command"].append(
        seal_command_bytes(NAME, K_MASTER, b"\xff\xfe", T0))
    assert rig.loop.run_once() == 0
    assert rig.api.data["command"] == []


def test_unavailable_command_is_deleted_and_logged(caplog):
    rig = Rig(available=(False, "Location services are switched off."))
    caplog.set_level(logging.DEBUG)
    rig.send("locate " + "acc=31337")
    assert rig.loop.run_once() == 0
    assert rig.locate.runs == []
    assert rig.api.data["command"] == []
    assert "Location services are switched off." in caplog.text
    assert "31337" not in caplog.text


def test_failing_command_is_deleted_and_its_message_not_logged(caplog):
    rig = Rig(error=RuntimeError("lat 52.52 " + SECRET_ARG))
    caplog.set_level(logging.DEBUG)
    rig.send("locate")
    assert rig.loop.run_once() == 1
    assert rig.api.data["command"] == []
    assert rig.api.data["location"] == []
    assert "RuntimeError" in caplog.text
    assert SECRET_ARG not in caplog.text and "52.52" not in caplog.text


def test_logs_hold_no_arguments_and_no_location(caplog):
    rig = Rig()
    caplog.set_level(logging.DEBUG)
    rig.send("locate gps acc=31337")
    rig.loop.run_once()
    assert "locate" in caplog.text
    for secret in ("31337", "gps", "52.52", "13.405"):
        assert secret not in caplog.text


def test_command_without_answer_and_none():
    rig = Rig(answers=())
    rig.send("locate")
    rig.locate.run = lambda args: None
    assert rig.loop.run_once() == 1
    assert rig.api.data["location"] == []
    assert "post_items" not in [c[0] for c in rig.api.calls]


def test_pictures_and_locations_go_to_their_types():
    picture = items.Picture(b"\xff\xd8jpeg", "image/jpeg")
    rig = Rig(answers=(FIXED, picture, FIXED, object()))
    rig.send("locate")
    rig.loop.run_once()
    assert rig.locations() == [FIXED, FIXED]
    assert len(rig.api.data["picture"]) == 1
    ids = [e[wire.ID] for e in rig.api.data["location"]]
    assert len(set(ids)) == 2


def test_answer_is_uploaded_even_if_the_delete_fails():
    rig = Rig()
    rig.send("locate")
    rig.api.fail["delete_item"] = errors.NetworkError("offline")
    with pytest.raises(errors.NetworkError):
        rig.loop.run_once()
    assert rig.locations() == [FIXED]
    # The command is still on the server; the next cycle drops it.
    assert rig.loop.run_once() == 0
    assert rig.api.data["command"] == []
    assert len(rig.locate.runs) == 1


def test_command_already_gone_from_the_server_is_fine():
    rig = Rig()
    rig.send("locate")
    rig.api.fail["delete_item"] = errors.NotFound("404", 404)
    assert rig.loop.run_once() == 1
    assert rig.locations() == [FIXED]


def test_download_error_ends_the_cycle():
    rig = Rig()
    rig.send("locate")
    rig.api.fail["get_items"] = errors.NetworkError("offline")
    with pytest.raises(errors.NetworkError):
        rig.loop.run_once()
    assert rig.locate.runs == []
    assert rig.loop.run_once() == 1


def test_state_that_cannot_be_written_means_no_run():
    rig = Rig()
    rig.send("locate")

    def full(time_ms):
        raise OSError("disk full")
    rig.state.set_last_command_time = full
    with pytest.raises(OSError):
        rig.loop.run_once()
    assert rig.locate.runs == []


def test_text_answers_are_dropped_without_an_error(caplog):
    caplog.set_level(logging.INFO)
    rig = Rig(answers=(State("off"), FIXED))
    rig.send("locate")
    assert rig.loop.run_once() == 1
    assert rig.locations() == [FIXED]
    assert "FMD Server cannot carry" in caplog.text
    assert not [r for r in caplog.records if r.levelno > logging.INFO]


def test_a_command_that_answers_only_text_does_not_run(caplog):
    caplog.set_level(logging.INFO)
    rig = Rig()
    rig.locate.text_only = True
    entry = rig.send("locate")
    assert rig.loop.run_once() == 0
    assert rig.locate.runs == []
    assert rig.api.deleted() == [entry[wire.ID]]
    assert not [r for r in caplog.records if r.levelno > logging.INFO]
