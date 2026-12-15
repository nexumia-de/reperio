"""The account's life against a server: once against the fake
(fake_fmd.py, always) and once against the local FMD Server container
(marker `server`), so that the same steps prove the fake and the real
handlers agree. Real Argon2id throughout."""
import uuid

import pytest

from account_fakes import Keyring
from reperio.fmd import account as fmd_account
from reperio.fmd import api as fmd_api
from reperio.fmd import errors
from reperio.fmd.account import Account
from reperio.fmd.keys import KeyStore
from transport import Transport

PASSPHRASE = "correct horse ä\U0001f511"
NEW_PASSPHRASE = "battery staple ö"


@pytest.fixture(params=["fake", pytest.param("container", marks=pytest.mark.server)])
def server_url(request):
    if request.param == "fake":
        return request.getfixturevalue("fake_fmd").url
    return request.getfixturevalue("fmd_server")


def account(url, name, keyring=None):
    return Account(fmd_api.Api(url, Transport()), name,
                   KeyStore(keyring if keyring is not None else Keyring()))


def test_account_life(server_url):
    # The container is shared by the session: a name of its own.
    name = "reperio-" + uuid.uuid4().hex[:12]
    api = fmd_api.Api(server_url, Transport())
    with pytest.raises(errors.NotFound):
        api.salt(name)

    # Register: logged in at once, the token works.
    device = account(server_url, name)
    device.register(PASSPHRASE)
    k_master = device.master_key()
    fingerprint = device.fingerprint()
    assert device.call(api.get_push_url) == ""
    device.call(api.set_push_url, "https://push.invalid/UP?token=x")
    salt64, proto_version = api.salt(name)
    assert proto_version == 2

    # The name is taken now.
    with pytest.raises(errors.BadRequest):
        account(server_url, name).register("another passphrase")

    # Log out: the session is revoked on the server, the keys are gone.
    token = device._token
    device.logout()
    with pytest.raises(errors.Unauthorized):
        api.get_push_url(token)
    with pytest.raises(fmd_account.NotLoggedIn):
        device.call(api.get_push_url)

    # Wrong passphrase, then login from a fresh state: same master key.
    with pytest.raises(errors.Forbidden):
        account(server_url, name).login("wrong passphrase")
    keyring = Keyring()
    fresh = account(server_url, name, keyring)
    fresh.login(PASSPHRASE)
    assert fresh.master_key() == k_master
    assert fresh.fingerprint() == fingerprint
    assert fresh.call(api.get_push_url) == "https://push.invalid/UP?token=x"

    # After a restart only the keyring is left: K_pwk fetches a token.
    restarted = account(server_url, name, keyring)
    assert restarted.call(api.get_push_url) == "https://push.invalid/UP?token=x"

    # A revoked token is replaced once, without the passphrase.
    api.logout(restarted._token)
    stale = restarted._token
    assert restarted.call(api.get_push_url) == "https://push.invalid/UP?token=x"
    assert restarted._token != stale

    # Passphrase change: new salt, every other session revoked, same
    # master key; the old passphrase is refused, the new one logs in.
    other_token = fresh._token
    restarted.change_passphrase(NEW_PASSPHRASE)
    assert api.salt(name)[0] != salt64
    assert restarted.master_key() == k_master
    assert restarted.call(api.get_push_url) == "https://push.invalid/UP?token=x"
    with pytest.raises(errors.Unauthorized):
        api.get_push_url(other_token)
    with pytest.raises(errors.Forbidden):
        account(server_url, name).login(PASSPHRASE)
    again = account(server_url, name)
    again.login(NEW_PASSPHRASE)
    assert again.master_key() == k_master

    # Delete: account and sessions are gone, the keys too.
    token = again._token
    again.delete()
    assert not again.has_keys
    with pytest.raises(errors.NotFound):
        api.salt(name)
    with pytest.raises(errors.Unauthorized):
        api.get_push_url(token)
    with pytest.raises(errors.NotFound):
        account(server_url, name).login(NEW_PASSPHRASE)

