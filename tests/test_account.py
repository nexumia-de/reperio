"""reperio.fmd.account against the fake FMD Server (fake_fmd.py):
register, login and what must not travel or leak. Argon2id is replaced
by a fast stand-in (fixture `kdf`) except where a test says "real":
those check the bytes on the wire against crypto.py."""
import base64
import hashlib
import logging

import pytest

from account_fakes import LONE_SURROGATE, NAME, PASSPHRASE, b64, logins, make
from reperio.fmd import account as fmd_account
from reperio.fmd import crypto, errors
from reperio.fmd.keys import MASTER_KEY, PASSWORD_KEY


# Register and login

def test_register_sends_what_the_protocol_says_real(fake_fmd):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE, "invite")
    (method, path, body), = fake_fmd.seen
    assert (method, path) == ("POST", "/api/v2/account/register")
    assert set(body) == {"username", "salt64", "protoVersion",
                         "passwordHash64", "encMasterKey64",
                         "registrationToken"}
    assert body["username"] == NAME
    assert body["protoVersion"] == 2
    assert body["registrationToken"] == "invite"
    salt = base64.b64decode(body["salt64"], validate=True)
    assert len(salt) == 16
    k_pwk = crypto.password_key(NAME, PASSPHRASE, salt)
    assert body["passwordHash64"] == b64(crypto.auth_key(NAME, k_pwk))
    sealed = base64.b64decode(body["encMasterKey64"], validate=True)
    assert len(sealed) == 60
    k_master = crypto.open_master_key(
        NAME, crypto.premaster_key(NAME, k_pwk), sealed)
    assert acc.master_key() == k_master
    assert acc.fingerprint() == hashlib.sha256(k_master).hexdigest()
    # The keyring holds exactly the two keys, as Base64.
    assert acc.keyring.values == {MASTER_KEY: b64(k_master),
                                  PASSWORD_KEY: b64(k_pwk)}
    assert acc.has_keys


def test_register_makes_new_salt_and_master_key_each_time(fake_fmd, kdf):
    a, b = make(fake_fmd, name="a"), make(fake_fmd, name="b")
    a.register(PASSPHRASE)
    b.register(PASSPHRASE)
    assert kdf[0] != kdf[1]
    assert a.master_key() != b.master_key()


def test_register_taken_name_keeps_nothing(fake_fmd, kdf):
    make(fake_fmd).register(PASSPHRASE)
    second = make(fake_fmd)
    with pytest.raises(errors.BadRequest):
        second.register("another passphrase")
    assert second.keyring.values == {}
    assert not second.has_keys


def test_register_wrong_registration_token_does_not_log_in(fake_fmd, kdf):
    fake_fmd.registration_token = "invite"
    acc = make(fake_fmd)
    with pytest.raises(errors.Unauthorized):
        acc.register(PASSPHRASE, "wrong")
    assert fake_fmd.paths() == ["POST /account/register"]
    assert acc.keyring.values == {}


def test_login_from_a_fresh_state_opens_the_same_master_key_real(fake_fmd):
    first = make(fake_fmd)
    first.register(PASSPHRASE)
    fake_fmd.seen.clear()
    second = make(fake_fmd)
    second.login(PASSPHRASE)
    assert second.master_key() == first.master_key()
    assert second.keyring.values == first.keyring.values
    assert fake_fmd.paths() == [f"GET /account/{NAME}/salt",
                                "POST /account/login"]
    body = fake_fmd.seen[1][2]
    k_pwk = base64.b64decode(second.keyring.values[PASSWORD_KEY])
    assert body == {"username": NAME,
                    "passwordHash64": b64(crypto.auth_key(NAME, k_pwk)),
                    "sessionDurationSeconds": 7 * 24 * 60 * 60}
    # The token of the login is used; no further login.
    assert second.call(second.api.get_push_url) == ""
    assert logins(fake_fmd) == 1


def test_login_wrong_passphrase(fake_fmd, kdf):
    make(fake_fmd).register(PASSPHRASE)
    acc = make(fake_fmd)
    with pytest.raises(errors.Forbidden):
        acc.login("wrong")
    assert acc.keyring.values == {}


def test_login_unknown_account(fake_fmd, kdf):
    with pytest.raises(errors.NotFound):
        make(fake_fmd).login(PASSPHRASE)
    assert kdf == []


def test_login_old_protocol_is_refused_before_any_secret_is_sent(fake_fmd, kdf):
    make(fake_fmd).register(PASSPHRASE)
    fake_fmd.accounts[NAME]["protoVersion"] = 1
    with pytest.raises(fmd_account.IncompatibleAccount):
        make(fake_fmd).login(PASSPHRASE)
    assert logins(fake_fmd) == 0


@pytest.mark.parametrize("salt64", [
    b64(b"s" * 15), b64(b"s" * 32), "", "not base64!", "c2FsdA"])
def test_login_salt_of_another_client_is_a_user_error(fake_fmd, kdf, salt64):
    make(fake_fmd).register(PASSPHRASE)
    kdf.clear()
    fake_fmd.accounts[NAME]["salt64"] = salt64
    acc = make(fake_fmd)
    with pytest.raises(fmd_account.IncompatibleAccount) as caught:
        acc.login(PASSPHRASE)
    assert "incompatible client" in str(caught.value)
    assert not isinstance(caught.value, ValueError)
    assert kdf == [] and logins(fake_fmd) == 0
    assert acc.keyring.values == {}


@pytest.mark.parametrize("damage", [
    lambda sealed: sealed[:-1] + bytes([sealed[-1] ^ 1]),
    lambda sealed: sealed[:-1],
    lambda sealed: b"",
    lambda sealed: None,
])
def test_login_master_key_that_does_not_open(fake_fmd, kdf, damage):
    make(fake_fmd).register(PASSPHRASE)
    entry = fake_fmd.accounts[NAME]
    damaged = damage(base64.b64decode(entry["encMasterKey64"]))
    entry["encMasterKey64"] = "@@" if damaged is None else b64(damaged)
    acc = make(fake_fmd)
    with pytest.raises(fmd_account.MasterKeyError):
        acc.login(PASSPHRASE)
    assert acc.keyring.values == {}
    assert not acc.has_keys


def test_login_master_key_of_another_account_does_not_open(fake_fmd, kdf):
    make(fake_fmd).register(PASSPHRASE)
    make(fake_fmd, name="bob").register(PASSPHRASE)
    fake_fmd.accounts[NAME]["encMasterKey64"] = \
        fake_fmd.accounts["bob"]["encMasterKey64"]
    with pytest.raises(fmd_account.MasterKeyError):
        make(fake_fmd).login(PASSPHRASE)


# Input that must not travel or leak

@pytest.mark.parametrize("name", [
    "", "a" * 65, "a/b", "a b", "ä", "a\n", "x\udc80", None, b"alice"])
@pytest.mark.parametrize("action", ["register", "login", "change_passphrase"])
def test_invalid_username_sends_nothing(fake_fmd, kdf, name, action):
    acc = make(fake_fmd, name=name)
    with pytest.raises(fmd_account.InvalidUsername):
        getattr(acc, action)(PASSPHRASE)
    assert fake_fmd.seen == [] and kdf == []


@pytest.mark.parametrize("action", ["register", "login", "change_passphrase"])
def test_passphrase_with_lone_surrogate_never_reaches_an_exception(
        fake_fmd, kdf, action, caplog):
    caplog.set_level(logging.DEBUG)
    acc = make(fake_fmd)
    with pytest.raises(fmd_account.InvalidPassphrase) as caught:
        getattr(acc, action)(LONE_SURROGATE)
    error = caught.value
    # No UnicodeEncodeError (whose `object` is the passphrase) anywhere.
    assert error.__context__ is None and error.__cause__ is None
    assert not isinstance(error, UnicodeError)
    assert "secret" not in repr(error) and "secret" not in str(error.args)
    assert caplog.records == []
    assert fake_fmd.seen == [] and kdf == []
