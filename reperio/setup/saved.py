"""The saved account: the account file (config.py) and the keys that go
with it in the keyring (reperio.fmd.keys). A keyring that stays locked
can refuse to take or to give up keys, so the file says whether those in
the keyring are the account's (`session_only`) and whether keys of an
account that was signed out may be left there (`keys_left`,
docs/architecture.md, "Secrets"). No GTK."""
import logging
from dataclasses import replace

from phosh_toolkit.keyring import KeyringUnavailable

from reperio.setup.config import AccountConfig

log = logging.getLogger(__name__)


class SavedAccount:
    def __init__(self, store, keys):
        self._store = store
        self._keys = keys

    def read(self):
        """(the saved account or None, whether the keyring that has its
        keys could not be asked). Blocks (keyring)."""
        config = self._store.load()
        if not config.complete or config.session_only:
            # The keyring never took the keys of a session-only account;
            # any it has are those of an earlier one.
            return None, False
        try:
            return (config if self._keys.available() else None), False
        except KeyringUnavailable as error:
            log.warning("the account's keys cannot be read: %s", error)
            return config, True

    def save(self, config):
        """After a sign-in, which has given the keyring the keys. Raises
        OSError."""
        refused = self._keys.session_only()
        # Keys the keyring took have replaced those left there. One it
        # took without the other is of no use and stays there, too.
        self._store.save(replace(
            config, session_only=refused,
            keys_left=refused and (self.keys_left
                                   or not self._keys.none_taken())))

    @property
    def keys_left(self):
        """Whether keys of an account that was signed out may still be in
        the keyring. Does not ask the keyring."""
        return self._store.load().keys_left

    @property
    def in_keyring(self):
        """Whether the keyring may have keys, the saved account's or
        those left there. Does not ask the keyring."""
        config = self._store.load()
        return config.keys_left or not config.session_only

    def forget(self, keys_left):
        """Empty the account file. Call it before the keys are removed,
        with whether the keyring may have any (`in_keyring`): the process
        can end while that waits for the password prompt."""
        try:
            self._store.save(AccountConfig(keys_left=keys_left))
        except OSError as error:
            # Go on: without its keys the saved account is none.
            log.warning("the account file could not be emptied: %s",
                        type(error).__name__)

    def remove_left(self):
        """Remove the keys left in the keyring; opens the password prompt
        of a locked one, so only when the user asks. Blocks."""
        if self._keys.unlock_and_clear():
            self.forget(keys_left=False)
