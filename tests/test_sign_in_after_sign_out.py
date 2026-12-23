"""Signing in again while Sign Out still runs (issue #101): the old
sign-out must not take the new account's keys or push registration. The
real Window, Client and Push on a private D-Bus; the distributor holds
Unregister back. The server, the keyring and the device loop are fakes,
so a slow server and the real password prompt are not part of these
tests."""
import os
import threading

import pytest

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    from reperio.ui import window as window_module
except (ImportError, ValueError) as error:
    if os.environ.get("CI"):
        raise
    pytest.skip(f"GTK stack not available: {error}", allow_module_level=True)

from private_bus import bus_address, wait_for  # noqa: E402,F401
from reperio.fmd.keys import KeyStore  # noqa: E402
from reperio.setup import config as setup_config  # noqa: E402
from reperio.setup import connect  # noqa: E402
from test_push_ending import APP, rig, settle  # noqa: E402,F401

NEW_KEYS = (b"n" * 32, b"q" * 32)


@pytest.fixture
def window(rig, monkeypatch):  # noqa: F811
    """The window of the rig's client, signed in and registered. Signing
    in needs no server; `signed_in` counts it."""
    def fake_connect(_server, _username, _passphrase, _create, _token, keys):
        window.signed_in += 1
        keys.save(*NEW_KEYS)

    monkeypatch.setattr(connect, "connect", fake_connect)
    Adw.init()
    rig.start()
    rig.registered()
    window = window_module.Window(
        None, store=setup_config.store(rig.folder / "account.json"),
        keys=rig.client.keys, client=rig.client)
    # `forms` is also held here: a closed window loses its widgets.
    window.signed_in, window.forms = 0, (forms := [])
    wait_for(lambda: shown(window, "ready"))
    yield window
    rig.distributor.let_go()
    # Before connect.connect is the real one again.
    wait_for(lambda: not any(form._busy for form in forms))
    window.destroy()


def shown(window, tag):
    page = window._nav.get_visible_page()
    return page if page.get_tag() == tag else None


def sign_in(window, username="bob"):
    window._push_account(True)
    page = shown(window, "account")
    page._username.set_text(username)
    page._passphrase.set_text("pass")
    page._repeat.set_text("pass")
    page._submit()
    window.forms.append(page)
    return page


def works_after_a_restart(rig, old):  # noqa: F811
    """The new account has its keys and its own registration, also for
    the next start of the app."""
    wait_for(lambda: rig.store.load().token not in ("", old))
    new = rig.registered()
    wait_for(lambda: rig.distributor.services == {new: APP})
    keys = KeyStore(rig.keyring)
    assert (keys.master_key(), keys.password_key()) == NEW_KEYS
    wait_for(
        lambda: rig.client.push.summary().registration == "Registered")
    rig.start()
    assert rig.client.config.username == "bob"
    assert rig.client.service is not None


@pytest.mark.parametrize("locked", [False, True])
def test_sign_in_while_the_distributor_is_slow(window, rig, locked):  # noqa: F811
    old = rig.store.load().token
    if locked:
        rig.keyring.locked = True
        rig.start()
        window._client = rig.client
        assert rig.client.locked and rig.client.push is None
    rig.distributor.hold()
    window.sign_out()
    wait_for(lambda: rig.unregistered() == [old])
    rig.keyring.locked = False
    sign_in(window)
    settle()
    # Nothing is done on the server or stored while the old one runs.
    assert window.signed_in == 0 and shown(window, "account")

    rig.distributor.let_go()
    wait_for(lambda: shown(window, "ready"))
    works_after_a_restart(rig, old)


def test_sign_in_while_the_password_prompt_is_open(window, rig):  # noqa: F811
    """Removing the keys can wait for the prompt without limit; the main
    loop goes on meanwhile."""
    old = rig.store.load().token
    answer, clear = threading.Event(), rig.keyring.clear
    asked = []

    def prompt(kind):
        asked.append(kind)
        assert answer.wait(10)
        return clear(kind)
    rig.keyring.clear = prompt
    window.sign_out()
    wait_for(lambda: asked)
    sign_in(window)
    settle()
    assert window.signed_in == 0 and shown(window, "account")

    answer.set()
    wait_for(lambda: shown(window, "ready"))
    works_after_a_restart(rig, old)


def test_sign_in_after_a_finished_sign_out(window, rig):  # noqa: F811
    old = rig.store.load().token
    rig.log_out()
    window._account_gone()
    sign_in(window)
    wait_for(lambda: shown(window, "ready"))
    works_after_a_restart(rig, old)


def test_a_form_that_was_left_does_not_sign_in_later(window, rig):  # noqa: F811
    """Back while the sign-in waits gives it up at once: only the form
    submitted last signs in, not both with their keys mixed up."""
    old = rig.store.load().token
    window.present()
    rig.distributor.hold()
    window.sign_out()
    wait_for(lambda: rig.unregistered() == [old])
    # More forms than phosh_toolkit.tasks has workers: a waiting one must
    # not keep its worker.
    for _ in range(8):
        left = sign_in(window, "alice")
        window._nav.pop()
        wait_for(lambda: left.get_root() is None and not left._busy)
    sign_in(window)
    settle()
    assert window.signed_in == 0

    rig.distributor.let_go()
    wait_for(lambda: shown(window, "ready"))
    settle()
    assert window.signed_in == 1
    works_after_a_restart(rig, old)


def test_a_closed_window_does_not_sign_in_later(window, rig):  # noqa: F811
    """Without its window nobody would save the account it created."""
    window.present()
    rig.distributor.hold()
    window.sign_out()
    wait_for(lambda: rig.unregistered())
    form = sign_in(window)
    window.close()
    wait_for(lambda: not form._busy)
    rig.distributor.let_go()
    wait_for(lambda: all(f.done() for f in rig.client._sign_outs))
    settle()
    assert window.signed_in == 0
    assert KeyStore(rig.keyring).master_key() is None
