"""The device client's cycle: download the pending commands, check and
decrypt them, run each through the command registry, delete it from the
server and upload its answers; what takes longer goes on beside the
cycle (follow_ups.py) (docs/fmd-server-api.md, "Flows";
docs/fmd-server-protocol.md, "Replay protection for commands").

A command is run at most once: the time of the last accepted command is
stored before the command runs, and every command the cycle has looked
at is deleted from the server, whether it ran or not.

Logs hold item ids, command names FMD defines and exception types;
never arguments, command text, keys, tokens or answers. Methods block
and belong in a worker thread. No GTK.

Sources named in the comments:
- server:  fmd-foss/fmd-server at 294e4953
- android: fmd-foss/fmd-android at 39b8e003, below
           app/src/main/java/de/nulide/findmydevice/
"""
import logging
import re
import threading
import time

from reperio.device import parser
from reperio.device.commands import FollowUp, TextAnswer
from reperio.device.follow_ups import FollowUps
from reperio.device.wakeup import CheckFailed
from reperio.fmd import api as fmd_api
from reperio.fmd import crypto, items, wire
from reperio.fmd.account import AccountError
from reperio.fmd.errors import ApiError, Forbidden, Locked, NotFound

log = logging.getLogger(__name__)

# How long a login stays refused after failed logins (server
# user/access.go DURATION_LOCKED_SECS); every failed login starts the
# time again (IncrementLock). After Locked or Forbidden the next try
# waits longer than that, so the device never keeps an account locked.
LOCK_SECONDS = 10 * 60
RETRY_AFTER_REFUSED = LOCK_SECONDS + 60

# An id the server can have stored and can delete: it hex-decodes the
# id and answers 500 for anything else (server
# user/user_repository.go AddDataV2, DeleteSingleDatumV2).
_HEX = re.compile(r"(?:[0-9a-fA-F]{2})+")

_ANSWER_TYPES = ((items.Location, fmd_api.LOCATION),
                 (items.Picture, fmd_api.PICTURE))


def _now_ms():
    return int(time.time() * 1000)


class Loop:
    """`account` is a reperio.fmd.account.Account that is logged in,
    `commands` a reperio.device.commands.Registry, `state` a
    reperio.device.state.State.

    One cycle runs at a time, under `lock`. Whoever logs out takes
    `lock` for it, so that no cycle runs beside the logout."""

    def __init__(self, account, commands, state, clock=_now_ms, lock=None):
        self._account = account
        self._commands = commands
        self._state = state
        self._clock = clock
        self.lock = lock or threading.Lock()
        self._follow_ups = FollowUps(self.lock, self._upload)

    def stop(self):
        """Ends what commands still do in the background; a cycle in
        progress ends on its own. For good: a stopped loop starts no
        such work again."""
        self._follow_ups.stop()

    def check_now(self):
        """What a wake-up calls. A cycle that could not be done raises
        CheckFailed and changes nothing here: no key is dropped, also
        not on Forbidden, which means the passphrase was changed on
        another device."""
        try:
            self.run_once()
        except (Locked, Forbidden) as error:
            log.warning("check failed: %s", type(error).__name__)
            raise CheckFailed(RETRY_AFTER_REFUSED) from None
        except (ApiError, AccountError, OSError) as error:
            log.warning("check failed: %s", type(error).__name__)
            raise CheckFailed() from None

    def run_once(self):
        """One cycle; the number of commands that ran. Errors of the
        server (reperio.fmd.errors), NotLoggedIn and OSError (state
        file) end the cycle; what is left is seen by the next one."""
        with self.lock:
            username = self._account.username
            kek = crypto.item_key(username, self._account.master_key(),
                                  fmd_api.COMMAND)
            entries = self._account.call(
                self._account.api.get_items, fmd_api.COMMAND)
            ran = 0
            # In the order of their time (android
            # net/FmdServerApiV2Repository.kt getCommand).
            for entry in sorted(entries, key=_time_of):
                ran += self._handle(username, kek, entry)
            return ran

    # One command

    def _handle(self, username, kek, entry):
        try:
            sealed = wire.from_wire(fmd_api.COMMAND, entry)
        except wire.WireError:
            log.warning("dropping a malformed command item")
            self._delete(entry.get(wire.ID) if isinstance(entry, dict) else None)
            return 0
        item_id = entry[wire.ID]
        # Strictly increasing, not "current"; the time is part of the
        # authenticated data, so a changed one fails below (android
        # handleCommandResponse checks in the same order).
        if sealed.time_ms <= self._state.last_command_time():
            log.warning("dropping command %s: not newer than the last "
                        "accepted one", item_id)
            self._delete(item_id)
            return 0
        try:
            plaintext = crypto.open_item(username, kek, sealed)
        except crypto.CryptoError:
            log.warning("dropping command %s: it does not decrypt", item_id)
            self._delete(item_id)
            return 0
        # Accepted. Stored before anything runs: a crash from here on
        # costs this command, it cannot run it twice.
        self._state.set_last_command_time(sealed.time_ms)
        answers, ran = self._run(item_id, plaintext)
        try:
            self._delete(item_id)
        finally:
            self._upload(answers)
        return ran

    def _run(self, item_id, plaintext):
        """(answers, 1 if the command ran else 0)."""
        try:
            # Answers are data items: no text can come back as a command.
            command = parser.parse(items.parse_command(plaintext),
                                   text_answers=False)
        except (items.ItemError, parser.ParseError) as error:
            # The text may be anything, a mistyped secret included.
            log.warning("dropping command %s: %s", item_id,
                        type(error).__name__)
            return [], 0
        handler = self._commands.get(command.name)
        if handler is None:
            log.warning("dropping command %s: '%s' is not supported on "
                        "this device", item_id, command.name)
            return [], 0
        available, reason = handler.available()
        if not available:
            log.warning("dropping command %s: '%s' is unavailable: %s",
                        item_id, command.name, reason)
            return [], 0
        if getattr(handler, "text_only", False):
            log.info("dropping command %s: '%s' answers only text, which "
                     "FMD Server cannot carry", item_id, command.name)
            return [], 0
        log.info("running command %s: '%s'", item_id, command.name)
        try:
            answers = list(handler.run(command.args) or ())
        except Exception as error:
            log.error("command '%s' failed: %s", command.name,
                      type(error).__name__)
            return [], 1
        now = []
        for answer in answers:
            if isinstance(answer, FollowUp):
                self._follow_ups.start(command.name, answer)
            elif isinstance(answer, TextAnswer):
                log.info("'%s' answered text, which FMD Server cannot "
                         "carry", command.name)
            else:
                now.append(answer)
        return now, 1

    def _delete(self, item_id):
        if not isinstance(item_id, str) or not _HEX.fullmatch(item_id):
            return  # nothing the server could be asked to delete
        try:
            self._account.call(self._account.api.delete_item,
                               fmd_api.COMMAND, item_id)
        except NotFound:
            pass  # already gone

    def _upload(self, answers):
        username = self._account.username
        by_type = {}
        for answer in answers:
            for cls, data_type in _ANSWER_TYPES:
                if isinstance(answer, cls):
                    by_type.setdefault(data_type, []).append(answer)
                    break
            else:
                log.error("a command answered something that cannot be "
                          "uploaded")
        for data_type, group in by_type.items():
            kek = crypto.item_key(username, self._account.master_key(),
                                  data_type)
            # One item per answer under the device's clock, as android
            # sendData does.
            sealed = [wire.to_wire(crypto.seal_item(
                username, kek, data_type, answer.to_json(), self._clock()))
                for answer in group]
            self._account.call(self._account.api.post_items, data_type,
                               sealed)


def _time_of(entry):
    time_ms = entry.get(wire.TIME) if isinstance(entry, dict) else None
    if isinstance(time_ms, bool) or not isinstance(time_ms, int):
        return -1  # malformed ones first; they are only deleted
    return time_ms
