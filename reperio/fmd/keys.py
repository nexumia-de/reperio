"""The two long-term keys of the account, K_master and K_pwk
(docs/fmd-server-protocol.md, "What a client keeps"), in the keyring
(docs/architecture.md, "Secrets"): phosh_toolkit.keyring.Keyring by default;
anything with the same methods works (tests).
Nothing here logs, and no error carries a key. No GTK."""
import base64
import binascii

from reperio import APP_ID
from reperio.fmd import crypto

MASTER_KEY = "master-key"
PASSWORD_KEY = "password-key"
LABELS = {MASTER_KEY: "Find My Device master key",
          PASSWORD_KEY: "Find My Device passphrase key"}

# The switch the toolkit's own keyring users read (feedback.TEST_KEYRING):
# "memory" keeps tests and screenshots away from the real keyring.
TEST_KEYRING = "PHOSH_TOOLKIT_TEST_KEYRING"


def default_keyring():
    """The toolkit's libsecret keyring; imported late so that tests
    without the toolkit can pass their own."""
    from phosh_toolkit.keyring import Keyring
    return Keyring(APP_ID, LABELS, memory_env=TEST_KEYRING)


class KeyStore:
    """A keyring holds text, so the keys are kept as Base64. A missing
    or damaged entry reads as None: the user logs in again."""

    def __init__(self, keyring=None):
        self._keyring = keyring or default_keyring()

    def save(self, k_master, k_pwk):
        self._store(MASTER_KEY, k_master)
        self._store(PASSWORD_KEY, k_pwk)

    def save_password_key(self, k_pwk):
        """After a passphrase change; K_master stays."""
        self._store(PASSWORD_KEY, k_pwk)

    def master_key(self):
        return self._load(MASTER_KEY)

    def password_key(self):
        return self._load(PASSWORD_KEY)

    def available(self):
        """Whether both keys can be read. Raises phosh_toolkit.keyring's
        KeyringUnavailable when the keyring could not be asked. Blocks
        while a locked keyring shows its password prompt; each call on a
        locked keyring prompts again."""
        return all(_decode(self._keyring.read(kind)) is not None
                   for kind in (MASTER_KEY, PASSWORD_KEY))

    def session_only(self):
        """Whether the keyring did not take a key: it is only in memory
        and gone when the process ends."""
        return any(self._keyring.session_only(kind)
                   for kind in (MASTER_KEY, PASSWORD_KEY))

    def none_taken(self):
        """Whether the keyring took neither key: what it has, if
        anything, is not from the last save()."""
        return all(self._keyring.session_only(kind)
                   for kind in (MASTER_KEY, PASSWORD_KEY))

    def clear(self):
        """Remove both keys; whether both are gone from the keyring. A
        locked keyring can refuse, after its password prompt was
        dismissed: then the other key is not tried, which would open a
        second one. The copies in memory go in every case."""
        if all(self._keyring.clear(kind)
               for kind in (MASTER_KEY, PASSWORD_KEY)):
            return True
        self._keyring.forget_memory()
        return False

    def unlock_and_clear(self):
        """clear() for keys left by an earlier one: reads each first,
        because outside a Flatpak only that opens the password prompt.
        Not while an account runs, whose keys may be in memory only."""
        from phosh_toolkit.keyring import KeyringUnavailable
        # A copy in memory would answer the read without a prompt.
        self._keyring.forget_memory()
        for kind in (MASTER_KEY, PASSWORD_KEY):
            try:
                self._keyring.read(kind)
            except KeyringUnavailable:
                return False
            if not self._keyring.clear(kind):
                return False
        return True

    def _store(self, kind, key):
        if len(key) != crypto.KEY_SIZE:
            raise ValueError(f"{kind} must be {crypto.KEY_SIZE} bytes")
        self._keyring.store(kind, base64.b64encode(key).decode("ascii"))

    def _load(self, kind):
        return _decode(self._keyring.lookup(kind))


def _decode(text):
    if not text:
        return None
    try:
        key = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None
    return key if len(key) == crypto.KEY_SIZE else None
