"""connect() against the fake FMD Server and the messages of describe()
and describe_deletion()."""
import pytest

from account_fakes import Keyring
from phosh_toolkit.keyring import KeyringUnavailable
from reperio.fmd import errors
from reperio.fmd.account import InvalidUsername, NotLoggedIn
from reperio.fmd.api import Api
from reperio.fmd.keys import KeyStore
from reperio.setup.connect import connect, describe, describe_deletion
from transport import Transport

PASSPHRASE = "correct horse"


def run(fake_fmd, name, passphrase, create, token=""):
    keys = KeyStore(Keyring())
    account = connect(fake_fmd.url, name, passphrase, create, token,
                      api=Api(fake_fmd.url, Transport()), keys=keys)
    return account, keys


def test_create_then_log_in(fake_fmd, kdf):
    account, keys = run(fake_fmd, "alice", PASSPHRASE, True)
    assert account.has_keys
    other, _ = run(fake_fmd, "alice", PASSPHRASE, False)
    assert other.master_key() == keys.master_key()


def test_create_taken_name(fake_fmd, kdf):
    run(fake_fmd, "alice", PASSPHRASE, True)
    with pytest.raises(errors.BadRequest) as e:
        run(fake_fmd, "alice", PASSPHRASE, True)
    assert "taken" in describe(e.value, True)


def test_registration_token(fake_fmd, kdf):
    fake_fmd.registration_token = "secret"
    with pytest.raises(errors.Unauthorized) as e:
        run(fake_fmd, "bob", PASSPHRASE, True)
    assert "registration token" in describe(e.value, True)
    account, _ = run(fake_fmd, "bob", PASSPHRASE, True, "secret")
    assert account.has_keys


def test_log_in_errors(fake_fmd, kdf):
    with pytest.raises(errors.NotFound) as e:
        run(fake_fmd, "nobody", PASSPHRASE, False)
    assert "no account" in describe(e.value, False)
    run(fake_fmd, "carol", PASSPHRASE, True)
    with pytest.raises(errors.Forbidden) as e:
        run(fake_fmd, "carol", "wrong", False)
    assert describe(e.value, False) == "Wrong passphrase"


def test_invalid_username_before_any_request(fake_fmd):
    with pytest.raises(InvalidUsername) as e:
        run(fake_fmd, "no spaces", PASSPHRASE, True)
    assert describe(e.value, True) == str(e.value)
    assert "(a–z, A–Z), digits, “-” or “_”" in str(e.value)
    assert fake_fmd.paths() == []


@pytest.mark.parametrize("error, create, words", [
    (errors.NetworkError("dns"), True, "could not be reached"),
    (errors.Locked(), False, "locked"),
    (errors.CertificateRequired("", 403), False, "client certificate"),
    (errors.ProxyLogin(), False, "proxy"),
    (errors.SecureConnectionFailed(), True, "secure connection"),
    (errors.ServerFailure("FMD Server answered 500"), True, "could not do this"),
    (RuntimeError("bug"), True, "Something went wrong"),
])
def test_describe(error, create, words):
    assert words in describe(error, create)


def test_free_account_is_not_told_to_check_the_address():
    error = errors.NetworkError("dns")
    assert "address" in describe(error, False)
    assert describe(error, False, hosted=True) == (
        "The server could not be reached. Check the network connection.")


@pytest.mark.parametrize("error, words", [
    (errors.NetworkError("dns"), "network connection and try again"),
    (errors.SecureConnectionFailed(), "secure connection"),
    (errors.ProxyLogin(), "proxy"),
    (errors.CertificateRequired("", 403), "client certificate"),
    (errors.Forbidden(), "changed on another device"),
    (errors.NotFound(), "does not know this account"),
    (errors.Locked(), "locked"),
    (errors.ServerFailure("FMD Server answered 500"), "could not do this"),
    (NotLoggedIn("Sign in again with your passphrase"), "Sign in again"),
    (KeyringUnavailable("prompt dismissed"), "Unlock it on the main page"),
])
def test_describe_deletion_names_nothing_to_enter(error, words):
    message = describe_deletion(error)
    assert words in message
    assert "address" not in message and "Wrong" not in message
