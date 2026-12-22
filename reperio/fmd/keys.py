"""The two long-term keys of the account, K_master and K_pwk
(docs/fmd-server-protocol.md, "What a client keeps"), in the keyring
(docs/architecture.md, "Secrets"): phosh_toolkit.keyring.Keyring by default;
anything with the same store(), lookup() and clear() works (tests).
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

    def clear(self):
        self._keyring.clear(MASTER_KEY)
        self._keyring.clear(PASSWORD_KEY)

    def _store(self, kind, key):
        if len(key) != crypto.KEY_SIZE:
            raise ValueError(f"{kind} must be {crypto.KEY_SIZE} bytes")
        self._keyring.store(kind, base64.b64encode(key).decode("ascii"))

    def _load(self, kind):
        text = self._keyring.lookup(kind)
        if not text:
            return None
        try:
            key = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError):
            key = b""
        return key if len(key) == crypto.KEY_SIZE else None
