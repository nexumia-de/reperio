"""The step behind the setup form: create an account on an FMD Server or
sign in to an existing one. Blocks (Argon2id, HTTP): run it in a worker
thread. Also says in words what went wrong there and when an account is
deleted. No GTK."""
import logging

from phosh_toolkit.keyring import KeyringUnavailable

from reperio.fmd import errors
from reperio.fmd.account import Account, AccountError
from reperio.fmd.api import Api
from reperio.fmd.keys import KeyStore

log = logging.getLogger(__name__)


def connect(server, username, passphrase, create, registration_token="",
            api=None, keys=None):
    """Register (`create`) or sign in; returns the logged-in Account.
    `api` and `keys` for tests."""
    account = Account(api or Api(server), username, keys or KeyStore())
    if create:
        account.register(passphrase, registration_token)
    else:
        account.login(passphrase)
    return account


def describe(error, create, hosted=False):
    """The message for the form; never carries a passphrase or key
    (neither do the errors it reads). `hosted`: the free-account form,
    which has no address to check."""
    if isinstance(error, AccountError):
        return str(error)
    if isinstance(error, errors.NetworkError):
        if hosted:
            return ("The server could not be reached. Check the network "
                    "connection.")
        return ("The server could not be reached. Check the address and "
                "the network connection.")
    if isinstance(error, errors.SecureConnectionFailed):
        return ("No secure connection to the server. Check the address; "
                "the server's certificate may not be trusted.")
    if isinstance(error, errors.CertificateRequired):
        return ("The server asks for a client certificate, which Find "
                "My Device cannot send")
    if isinstance(error, errors.ProxyLogin):
        return ("A proxy in front of the server asks for its own "
                "sign-in, which Find My Device cannot do. Check the "
                "address.")
    if isinstance(error, errors.Cancelled):
        return "Cancelled"
    if create and isinstance(error, errors.BadRequest):
        return "This username is already taken. Choose another one."
    if create and isinstance(error, errors.Unauthorized):
        return ("This server asks for a registration token, or the one "
                "entered is wrong")
    if not create and isinstance(error, errors.NotFound):
        return "There is no account with this username on this server"
    if not create and isinstance(error, errors.Forbidden):
        return "Wrong passphrase"
    if isinstance(error, errors.Locked):
        return ("This account is locked after too many failed sign-ins. "
                "Try again later.")
    if isinstance(error, errors.ApiError):
        log.warning("the server refused: %s", error)
        return "The server could not do this"
    return "Something went wrong"


def describe_deletion(error):
    """The message when the account could not be deleted. Nobody entered
    a passphrase or an address for it: the saved ones were used."""
    if isinstance(error, KeyringUnavailable):
        return ("The keyring is locked. Unlock it on the main page and "
                "try again.")
    if isinstance(error, errors.NetworkError):
        return ("The server could not be reached. Check the network "
                "connection and try again.")
    if isinstance(error, errors.SecureConnectionFailed):
        return ("No secure connection to the server. Its certificate may "
                "not be trusted.")
    if isinstance(error, errors.ProxyLogin):
        return ("A proxy in front of the server asks for its own "
                "sign-in, which Find My Device cannot do")
    if isinstance(error, errors.Forbidden):
        return ("The passphrase was changed on another device. Sign out, "
                "sign in with the new passphrase and try again.")
    if isinstance(error, errors.NotFound):
        # Not taken as "already deleted": a proxy whose server is down
        # may answer 404 too.
        return ("The server does not know this account. If it was already "
                "deleted, sign out to remove it from this phone.")
    return describe(error, create=False)
