"""Account methods beside a call of another thread (issue #29): a
passphrase change, logout or deletion while another thread logs in
again. Each test lets the other thread run inside the request of the
first and gives it a moment to finish; with the fix it waits for the
refresh lock instead."""
import threading

import pytest

from account_fakes import NAME, PASSPHRASE, make
from reperio.fmd import account as fmd_account
from reperio.fmd import errors

# How long the first request waits for the other thread. With the fix
# the other thread blocks on the lock, so this is spent in full.
MOMENT = 0.3


def in_thread(target):
    """Start target in a thread; the dict gets its result or error."""
    outcome = {}

    def run():
        try:
            outcome["result"] = target()
        except Exception as error:  # noqa: BLE001  (the test checks it)
            outcome["error"] = error
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    outcome["thread"] = thread
    return outcome


def run_beside(acc, name, target):
    """Wrap acc.api.<name>: after the real request, run target in
    another thread and give it MOMENT to finish."""
    real = getattr(acc.api, name)
    started = []

    def wrapper(*args):
        result = real(*args)
        if not started:
            started.append(in_thread(target))
            started[0]["thread"].join(MOMENT)
        return result
    setattr(acc.api, name, wrapper)
    return started


def test_call_during_a_passphrase_change_uses_the_new_token(fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    other = run_beside(acc, "change_password",
                       lambda: acc.call(acc.api.get_push_url))

    acc.change_passphrase("new passphrase")

    other[0]["thread"].join(10)
    assert other[0].get("error") is None
    assert other[0]["result"] == ""
    # No login with the old K_pwk: nothing counts towards the lockout.
    assert fake_fmd.failed.get(NAME, 0) == 0
    make(fake_fmd).login("new passphrase")


def test_passphrase_change_with_an_expired_token_beside_a_call(
        fake_fmd, kdf):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.expire_sessions()
    other = run_beside(acc, "change_password",
                       lambda: acc.call(acc.api.get_push_url))

    acc.change_passphrase("new passphrase")

    other[0]["thread"].join(10)
    assert other[0].get("error") is None
    assert fake_fmd.failed.get(NAME, 0) == 0


@pytest.mark.parametrize("action", ["logout", "delete"])
def test_no_session_is_left_after_logout_during_a_new_login(
        fake_fmd, kdf, action):
    acc = make(fake_fmd)
    acc.register(PASSPHRASE)
    fake_fmd.expire_sessions()
    other = run_beside(acc, "login", getattr(acc, action))

    try:
        acc.call(acc.api.get_push_url)
    except (errors.ApiError, fmd_account.AccountError):
        pass  # its new token may be revoked before it is used

    other[0]["thread"].join(10)
    assert other[0].get("error") is None
    assert acc._token is None
    assert acc.keyring.values == {} and not acc.has_keys
    assert fake_fmd.tokens == {}
    with pytest.raises(fmd_account.NotLoggedIn):
        acc.call(acc.api.get_push_url)
