"""reperio.fmd.account against the fake FMD Server (fake_fmd.py):
authenticated calls with the token replaced once, passphrase change,
deletion, logout, and that no secret reaches a log or a repr."""
import base64
import logging
import threading

import pytest

from account_fakes import NAME, PASSPHRASE, b64, logins, make
from reperio.fmd import account as fmd_account
from reperio.fmd import api as fmd_api
from reperio.fmd import crypto, errors
from reperio.fmd.keys import MASTER_KEY, PASSWORD_KEY
from transport import Transport


# Authenticated calls

def test_call_logs_in_again_once_when_the_token_expired(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.expire_sessions()
    fake_fmd.seen.clear()
    assert acc.call(acc.api.get_push_url) == ""
    assert fake_fmd.paths() == ["GET /account/push_url",
                                "POST /account/login",
                                "GET /account/push_url"]
    k_pwk = base64.b64decode(acc.keyring.values[PASSWORD_KEY])
    assert fake_fmd.seen[1][2]["passwordHash64"] == \
        b64(crypto.auth_key(NAME, k_pwk))
    assert kdf == kdf[:1]  # no passphrase, no Argon2id
    # The new token is kept.
    acc.call(acc.api.get_push_url)
    assert logins(fake_fmd) == 1


def test_call_passes_arguments_and_result(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    seen = []

    def request(token, a, b):
        seen.append((token, a, b))
        return "result"

    assert acc.call(request, 1, 2) == "result"
    (token, a, b), = seen
    assert (a, b) == (1, 2) and fake_fmd.tokens[token] == NAME


def test_call_gives_up_after_one_new_login(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.seen.clear()
    tokens = []

    def request(token):
        tokens.append(token)
        raise errors.Unauthorized("FMD Server answered 401", 401)

    with pytest.raises(errors.Unauthorized):
        acc.call(request)
    assert len(tokens) == 2 and tokens[0] != tokens[1]
    assert logins(fake_fmd) == 1


def test_call_after_a_restart_logs_in_with_the_stored_key(fake_fmd, kdf):
    first = make(fake_fmd)
    first.register(PASSPHRASE)
    fake_fmd.seen.clear()
    restarted = make(fake_fmd, first.keyring)
    assert restarted.has_keys
    assert restarted.call(restarted.api.get_push_url) == ""
    assert fake_fmd.paths() == ["POST /account/login",
                                "GET /account/push_url"]

    def request(token):
        raise errors.Unauthorized("FMD Server answered 401", 401)

    # A token that was just fetched is not replaced a second time.
    again = make(fake_fmd, first.keyring)
    with pytest.raises(errors.Unauthorized):
        again.call(request)
    assert logins(fake_fmd) == 2


def test_locked_is_never_retried(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.seen.clear()
    calls = []

    def request(token):
        calls.append(token)
        raise errors.Locked("FMD Server answered 423", 423)

    with pytest.raises(errors.Locked):
        acc.call(request)
    assert len(calls) == 1 and logins(fake_fmd) == 0

    # Locked while logging in again: one attempt, the call is not repeated.
    fake_fmd.expire_sessions()
    fake_fmd.failed[NAME] = 7
    with pytest.raises(errors.Locked):
        acc.call(acc.api.get_push_url)
    assert fake_fmd.paths() == ["GET /account/push_url",
                                "POST /account/login"]
    assert acc.has_keys


@pytest.mark.parametrize("error", [
    errors.Forbidden, errors.NotFound, errors.ServerFailure,
    errors.NetworkError, errors.BadRequest])
def test_other_errors_are_not_retried(fake_fmd, kdf, error):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.seen.clear()
    calls = []

    def request(token):
        calls.append(token)
        raise error("x")

    with pytest.raises(error):
        acc.call(request)
    assert len(calls) == 1 and logins(fake_fmd) == 0


def test_passphrase_changed_elsewhere_is_forbidden_and_keeps_the_keys(
        fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    other = make(fake_fmd)
    other.login(PASSPHRASE)
    other.change_passphrase("new passphrase")
    with pytest.raises(errors.Forbidden):
        acc.call(acc.api.get_push_url)
    # K_master is still right: it never changes.
    assert acc.master_key() == other.master_key()


def test_without_keys_nothing_is_sent(fake_fmd, kdf):
    acc = make(fake_fmd)
    assert not acc.has_keys
    for action in (lambda: acc.call(acc.api.get_push_url), acc.master_key,
                   acc.fingerprint, acc.delete,
                   lambda: acc.change_passphrase("new")):
        with pytest.raises(fmd_account.NotLoggedIn):
            action()
    assert fake_fmd.seen == []


def test_concurrent_calls_log_in_once(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.expire_sessions()
    fake_fmd.seen.clear()
    results = []
    threads = [threading.Thread(
        target=lambda: results.append(acc.call(acc.api.get_push_url)))
        for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert results == [""] * 4
    assert logins(fake_fmd) == 1


# Passphrase change, deletion, logout

def test_change_passphrase_real(fake_fmd):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    k_master = acc.master_key()
    old = dict(fake_fmd.accounts[NAME])
    old_pwk = acc.keyring.values[PASSWORD_KEY]
    fake_fmd.seen.clear()

    acc.change_passphrase("new passphrase")

    (method, path, body), = fake_fmd.seen
    assert (method, path) == ("POST", "/api/v2/account/password")
    assert set(body) == {"newSalt64", "newPasswordHash64",
                         "newEncMasterKey64"}
    salt = base64.b64decode(body["newSalt64"], validate=True)
    assert len(salt) == 16 and body["newSalt64"] != old["salt64"]
    k_pwk = crypto.password_key(NAME, "new passphrase", salt)
    assert body["newPasswordHash64"] == b64(crypto.auth_key(NAME, k_pwk))
    assert crypto.open_master_key(
        NAME, crypto.premaster_key(NAME, k_pwk),
        base64.b64decode(body["newEncMasterKey64"], validate=True)) == k_master
    assert acc.keyring.values == {MASTER_KEY: b64(k_master),
                                  PASSWORD_KEY: b64(k_pwk)}
    assert acc.keyring.values[PASSWORD_KEY] != old_pwk
    # The token of the answer works; the new K_pwk logs in after expiry.
    acc.call(acc.api.get_push_url)
    assert logins(fake_fmd) == 0
    fake_fmd.expire_sessions()
    acc.call(acc.api.get_push_url)
    assert logins(fake_fmd) == 1


def test_change_passphrase_then_login(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    acc.change_passphrase("new passphrase")
    with pytest.raises(errors.Forbidden):
        make(fake_fmd).login(PASSPHRASE)
    fresh = make(fake_fmd)
    fresh.login("new passphrase")
    assert fresh.master_key() == acc.master_key()


def test_change_passphrase_with_an_expired_token_uses_the_old_key(
        fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.expire_sessions()
    fake_fmd.seen.clear()
    acc.change_passphrase("new passphrase")
    assert fake_fmd.paths() == ["POST /account/password",
                                "POST /account/login",
                                "POST /account/password"]
    make(fake_fmd).login("new passphrase")


def test_refused_passphrase_change_keeps_the_old_key(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    before = dict(acc.keyring.values)
    fake_fmd.expire_sessions()
    fake_fmd.failed[NAME] = 7
    with pytest.raises(errors.Locked):
        acc.change_passphrase("new passphrase")
    assert acc.keyring.values == before
    fake_fmd.failed.clear()
    make(fake_fmd).login(PASSPHRASE)


def test_delete_removes_account_and_keys(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    acc.delete()
    assert NAME not in fake_fmd.accounts
    assert acc.keyring.values == {} and not acc.has_keys
    with pytest.raises(fmd_account.NotLoggedIn):
        acc.call(acc.api.get_push_url)
    with pytest.raises(errors.NotFound):
        make(fake_fmd).login(PASSPHRASE)


def test_failed_delete_keeps_the_keys(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.expire_sessions()
    fake_fmd.failed[NAME] = 7
    with pytest.raises(errors.Locked):
        acc.delete()
    assert acc.has_keys and NAME in fake_fmd.accounts


def test_logout_revokes_the_session_and_forgets_the_keys(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    assert len(fake_fmd.tokens) == 1
    acc.logout()
    assert fake_fmd.tokens == {} and acc.keyring.values == {}
    with pytest.raises(fmd_account.NotLoggedIn):
        acc.call(acc.api.get_push_url)
    acc.logout()  # nothing to do, no error
    assert fake_fmd.paths().count("POST /account/logout") == 1


def test_logout_works_without_the_server(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    acc.api = fmd_api.Api("http://127.0.0.1:1", Transport())
    acc.logout()
    assert acc.keyring.values == {}


# Secrets stay out of logs and texts

def test_no_secret_in_logs_or_reprs(fake_fmd, kdf, caplog):
    caplog.set_level(logging.DEBUG)
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.expire_sessions()
    acc.call(acc.api.get_push_url)
    acc.change_passphrase("new passphrase")
    with pytest.raises(errors.Forbidden):
        make(fake_fmd).login(PASSPHRASE)
    token, = fake_fmd.tokens
    secrets_ = [PASSPHRASE, "new passphrase", token,
                *acc.keyring.values.values()]
    texts = [record.getMessage() for record in caplog.records]
    texts += [repr(acc), str(acc), repr(acc._keys)]
    for text in texts:
        assert not any(secret in text for secret in secrets_)
    # Neither passphrase nor token is ever put into the keyring.
    assert set(acc.keyring.values) == {MASTER_KEY, PASSWORD_KEY}
