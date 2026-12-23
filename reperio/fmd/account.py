"""One FMD account on one server: register, login, access token,
passphrase change, deletion. Joins crypto.py and api.py
(docs/fmd-server-protocol.md "Subprotocols", docs/fmd-server-api.md).

K_master and K_pwk live in the keyring (keys.py), the access token only
in memory, the passphrase nowhere. Nothing here logs. Errors raised here
never carry a passphrase, key or token, and are raised outside any
`except` block that saw one, so that no traceback chain leads to it.
Methods block (Argon2id, HTTP) and belong in a worker thread. No GTK.

Sources named in the comments:
- server:  fmd-foss/fmd-server at 294e4953
- android: fmd-foss/fmd-android at 39b8e003, below
           app/src/main/java/de/nulide/findmydevice/
"""
import base64
import binascii
import re
import threading

from reperio.fmd import crypto
from reperio.fmd.errors import ApiError, Unauthorized

# server user/user_repository.go, IsUsernameValid.
_USERNAME = re.compile(r"[-_a-zA-Z0-9]{1,64}")

# server backend/apiv2.go registerHandler2: any other value answers 400.
PROTO_VERSION = 2

# The longest session the server gives, one week (server user/access.go,
# MAX_TOKEN_VALID_SECS; CreateNewAccessToken cuts a longer request to
# it). Register and passphrase change always answer a 15-minute token
# (DEFAULT_TOKEN_VALID_SECS in apiv2.go); call() replaces it when it
# expires.
SESSION_SECONDS = 7 * 24 * 60 * 60


class AccountError(Exception):
    """Base class; the message is fit to show to the user."""


class InvalidUsername(AccountError):
    """Not 1 to 64 of the characters a-z, A-Z, 0-9, "-" and "_"."""


class InvalidPassphrase(AccountError):
    """The passphrase is not text that can be encoded (lone surrogate)."""


class IncompatibleAccount(AccountError):
    """The account exists but was not made by a protocol v2 client that
    Reperio can follow: old protocol, or a salt that is not 16 bytes."""


class MasterKeyError(AccountError):
    """The server accepted the login but its sealed master key does not
    open with this passphrase: damaged or replaced on the server."""


class NotLoggedIn(AccountError):
    """No keys in the keyring: never logged in, logged out, or the
    keyring is locked or gone. The passphrase is needed again."""


class Account:
    """`api` is a reperio.fmd.api.Api, `keys` a reperio.fmd.keys.KeyStore.

    Errors of the server pass through as reperio.fmd.errors (NotFound:
    no such account; Forbidden: wrong passphrase, or at a later call the
    passphrase was changed elsewhere; Locked; BadRequest at register:
    name taken; Unauthorized at register: wrong registration token)."""

    def __init__(self, api, username, keys):
        self.api = api
        self.username = username
        self._keys = keys
        self._token = None
        self._lock = threading.Lock()

    # State

    @property
    def has_keys(self):
        """Whether authenticated calls can work without the passphrase."""
        return (self._keys.password_key() is not None
                and self._keys.master_key() is not None)

    def master_key(self):
        """K_master, for crypto.item_key()."""
        key = self._keys.master_key()
        if key is None:
            raise NotLoggedIn("Sign in again with your passphrase")
        return key

    def fingerprint(self):
        """What the user compares with FMD's other clients."""
        return crypto.fingerprint(self.master_key())

    # Register, login, logout

    def register(self, passphrase, registration_token=""):
        """Create the account; it is logged in afterwards."""
        self._check_input(passphrase)
        salt = crypto.new_salt()
        k_pwk = crypto.password_key(self.username, passphrase, salt)
        k_master = crypto.new_master_key()
        sealed = crypto.seal_master_key(
            self.username, crypto.premaster_key(self.username, k_pwk),
            k_master)
        token = self.api.register(
            self.username, _b64(salt),
            _b64(crypto.auth_key(self.username, k_pwk)), _b64(sealed),
            registration_token, PROTO_VERSION)
        with self._lock:
            self._keys.save(k_master, k_pwk)
            self._token = token

    def login(self, passphrase):
        """Log in to an existing account and fetch its master key."""
        self._check_input(passphrase)
        salt64, proto_version = self.api.salt(self.username)
        if proto_version != PROTO_VERSION:
            raise IncompatibleAccount(
                "This account uses an older FMD protocol that Find My "
                "Device does not support")
        salt = _unb64(salt64)
        if salt is None or len(salt) != crypto.SALT_SIZE:
            # The server takes any Base64 as salt (apiv2.go
            # sanityCheckPasswordData); upstream's clients make 16 bytes.
            raise IncompatibleAccount(
                "This account was made by an incompatible client")
        k_pwk = crypto.password_key(self.username, passphrase, salt)
        token, sealed64 = self.api.login(
            self.username, _b64(crypto.auth_key(self.username, k_pwk)),
            SESSION_SECONDS)
        k_master = self._open_master_key(k_pwk, sealed64)
        if k_master is None:
            raise MasterKeyError(
                "The server's copy of the account key could not be "
                "opened")
        with self._lock:
            self._keys.save(k_master, k_pwk)
            self._token = token

    def logout(self):
        """Forget keys and token; the server's session is revoked when
        it can be reached. Works offline. Waits for a new login of
        another thread, so that its session is revoked too (issue #29).
        Returns whether the keys are gone (KeyStore.clear())."""
        with self._lock:
            token, self._token = self._token, None
            gone = self._keys.clear()
        if token:
            try:
                self.api.logout(token)
            except ApiError:
                pass
        return gone

    # Authenticated calls

    def call(self, request, *args):
        """request(token, *args), e.g. call(api.get_items, "command").
        On Unauthorized (token expired or revoked) logs in again with
        the stored K_pwk and repeats the call once (android
        FmdServerApiV2Repository.kt doRequestWithCachedToken). Any
        other error, Locked included, is not retried."""
        token = self._token
        if token is None:
            return request(self._refresh(None), *args)
        try:
            return request(token, *args)
        except Unauthorized:
            pass
        return request(self._refresh(token), *args)

    def _refresh(self, stale):
        with self._lock:
            if self._token is not None and self._token != stale:
                return self._token  # another thread was faster
            return self._login_locked()

    def _call_locked(self, request, *args):
        # call() for a caller that holds _lock: no other thread can log
        # in or replace the token meanwhile.
        token = self._token
        if token is not None:
            try:
                return request(token, *args)
            except Unauthorized:
                pass
        return request(self._login_locked(), *args)

    def _login_locked(self):
        # A new session with the stored K_pwk; the caller holds _lock.
        k_pwk = self._keys.password_key()
        if k_pwk is None:
            raise NotLoggedIn("Sign in again with your passphrase")
        self._token = None
        token, _sealed64 = self.api.login(
            self.username,
            _b64(crypto.auth_key(self.username, k_pwk)),
            SESSION_SECONDS)
        self._token = token
        return token

    # Passphrase change, deletion

    def change_passphrase(self, new_passphrase):
        """New salt and keys from the new passphrase around the same
        K_master. The server revokes every session and answers a new
        token (apiv2.go postPassword2). K_pwk is replaced only after the
        server accepted (android changePassword); if its answer is
        lost, the next call fails with Forbidden and the user logs in
        with the new passphrase.

        The request runs under the refresh lock: the server revokes
        every session inside it, and a call of another thread that sees
        401 meanwhile waits for the new token instead of logging in with
        the old K_pwk, which would fail with Forbidden and count towards
        the lockout (issue #29)."""
        self._check_input(new_passphrase)
        k_master = self.master_key()
        salt = crypto.new_salt()
        k_pwk = crypto.password_key(self.username, new_passphrase, salt)
        sealed = crypto.seal_master_key(
            self.username, crypto.premaster_key(self.username, k_pwk),
            k_master)
        with self._lock:
            token = self._call_locked(
                self.api.change_password, _b64(salt),
                _b64(crypto.auth_key(self.username, k_pwk)), _b64(sealed))
            self._keys.save_password_key(k_pwk)
            self._token = token

    def delete(self):
        """Delete the account and its data on the server, then the
        keys here. Cannot be undone. Under the refresh lock, so that no
        new login of another thread sets a token afterwards."""
        with self._lock:
            self._call_locked(self.api.delete_account)
            self._token = None
            self._keys.clear()

    # Plumbing

    def _check_input(self, passphrase):
        if not isinstance(self.username, str) \
                or not _USERNAME.fullmatch(self.username):
            raise InvalidUsername(
                "A username has 1 to 64 letters (a–z, A–Z), digits, "
                "“-” or “_”")
        if not isinstance(passphrase, str) or not _encodable(passphrase):
            raise InvalidPassphrase(
                "The passphrase contains characters that cannot be "
                "used")

    def _open_master_key(self, k_pwk, sealed64):
        sealed = _unb64(sealed64)
        if sealed is None:
            return None
        try:
            return crypto.open_master_key(
                self.username, crypto.premaster_key(self.username, k_pwk),
                sealed)
        except crypto.CryptoError:
            return None


def _b64(data):
    # Standard alphabet, padding, no line breaks (android utils/Utils.kt
    # encodeBase64; the server decodes with base64.StdEncoding).
    return base64.b64encode(data).decode("ascii")


def _unb64(text):
    if not isinstance(text, str):
        return None
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None


def _encodable(text):
    # UnicodeEncodeError holds the text in `object`; it ends here.
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True
