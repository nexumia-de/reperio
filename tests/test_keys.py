"""reperio.fmd.keys.KeyStore on a keyring in a dict."""
import pytest

from account_fakes import Keyring, b64
from reperio.fmd.keys import MASTER_KEY, TEST_KEYRING, KeyStore


def test_key_store_round_trip_and_clear():
    keyring = Keyring()
    store = KeyStore(keyring)
    assert store.master_key() is None and store.password_key() is None
    store.save(b"m" * 32, b"p" * 32)
    assert (store.master_key(), store.password_key()) == (b"m" * 32, b"p" * 32)
    store.save_password_key(b"q" * 32)
    assert (store.master_key(), store.password_key()) == (b"m" * 32, b"q" * 32)
    store.clear()
    assert keyring.values == {}


@pytest.mark.parametrize("value", ["", "@@", b64(b"k" * 31), b64(b"k" * 33)])
def test_key_store_damaged_entry_reads_as_missing(value):
    keyring = Keyring()
    keyring.values[MASTER_KEY] = value
    assert KeyStore(keyring).master_key() is None


def test_key_store_refuses_a_key_of_the_wrong_size_without_showing_it():
    with pytest.raises(ValueError) as caught:
        KeyStore(Keyring()).save(b"m" * 32, b"secret-key")
    assert "secret" not in str(caught.value)


def test_default_keyring_is_the_toolkit_one(monkeypatch):
    pytest.importorskip("phosh_toolkit.keyring")
    monkeypatch.setenv(TEST_KEYRING, "memory")
    store = KeyStore()
    store.save(b"m" * 32, b"p" * 32)
    assert (store.master_key(), store.password_key()) == (b"m" * 32, b"p" * 32)
    store.clear()
    assert store.master_key() is None and store.password_key() is None
