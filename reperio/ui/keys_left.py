"""The banner of the pages without an account while keys of the account
that was signed out may still be in the keyring (reperio.setup.saved).
Remove opens the keyring's password prompt."""
from gi.repository import Adw

# One line at 360 px: the toolbar view of libadwaita 1.5 gives a banner
# whose title wraps too little height, and it covers the page's top.
KEYS_LEFT = "Old keys left in the keyring"
REMOVED = "Old keys removed"
STILL_LOCKED = "The keyring is still locked"


def keys_left_banner(client, page):
    """The banner for `page`, which has the signal "toast"."""
    banner = Adw.Banner(title=KEYS_LEFT, button_label="Remove")
    listeners = []

    def refresh():
        banner.set_revealed(client.keys_left)

    def listen(*_):
        if not listeners:
            listeners.append(client.connect(refresh))
        refresh()

    def unlisten(*_):
        while listeners:
            client.disconnect(listeners.pop())

    def removed(gone):
        banner.set_sensitive(True)
        page.emit("toast", REMOVED if gone else STILL_LOCKED)

    def remove(*_):
        banner.set_sensitive(False)
        client.remove_left_keys(removed)

    banner.connect("button-clicked", remove)
    banner.connect("realize", listen)
    banner.connect("unrealize", unlisten)
    listen()
    return banner
