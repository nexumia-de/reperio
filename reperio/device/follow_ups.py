"""Runs the follow-ups of the commands (reperio.device.commands.FollowUp)
beside the device loop: each in a daemon thread of its own, so a search
of minutes holds up no other command. One per command name: the same
command again replaces the one still running.

Logs hold command names and exception types only. No GTK."""
import logging
import threading

from reperio.fmd.account import AccountError
from reperio.fmd.errors import ApiError, Forbidden, Locked

log = logging.getLogger(__name__)


class FollowUps:
    """`upload(answers)` sends answers to the server; it is called under
    `lock`, the loop's, so never beside a cycle or a logout."""

    def __init__(self, lock, upload):
        self._cycle_lock = lock
        self._upload = upload
        self._mutex = threading.Lock()  # guards the two below
        self._running = {}  # command name -> FollowUp
        self._stopped = False

    def start(self, name, follow_up):
        with self._mutex:
            if self._stopped:
                return
            before = self._running.get(name)
            self._running[name] = follow_up
        if before is not None:
            before.stop()
        threading.Thread(target=self._run, args=(name, follow_up),
                         name=f"reperio-{name}", daemon=True).start()

    def stop(self):
        """End all of them for good; does not wait. Nothing is uploaded
        by one that does not hold the lock yet."""
        with self._mutex:
            self._stopped = True
            running, self._running = self._running, {}
        for follow_up in running.values():
            follow_up.stop()

    def _run(self, name, follow_up):
        try:
            follow_up.run(lambda answer: self._post(name, follow_up, answer))
        except Exception as error:
            log.error("command '%s' failed: %s", name, type(error).__name__)
        finally:
            self._forget(name, follow_up)

    def _post(self, name, follow_up, answer):
        with self._cycle_lock:
            if not self._current(name, follow_up):
                return False
            try:
                self._upload([answer])
                return True
            except (Locked, Forbidden, AccountError) as error:
                # Every further try would be a failed login, which keeps
                # the account locked (device/loop.py, LOCK_SECONDS).
                refused = error
            except (ApiError, OSError) as error:
                log.warning("uploading an answer of '%s' failed: %s", name,
                            type(error).__name__)
                return False
        log.warning("command '%s' ends, its answer was refused: %s", name,
                    type(refused).__name__)
        self._forget(name, follow_up)
        follow_up.stop()
        return False

    def _current(self, name, follow_up):
        with self._mutex:
            return self._running.get(name) is follow_up

    def _forget(self, name, follow_up):
        with self._mutex:
            if self._running.get(name) is follow_up:
                del self._running[name]
