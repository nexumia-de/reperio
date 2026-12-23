"""Which FMD Server and account this phone uses: server address and
username, no secrets (the keys are in the keyring, reperio.fmd.keys).
One JSON file through phosh_toolkit.settings.JsonStore. No GTK."""
from dataclasses import dataclass
from urllib.parse import urlsplit

from reperio import APP_ID

# The FMD team's production instance; free, open registration (no
# registration token), docs/fmd-backend-reuse.md "Hosted instances".
HOSTED_SERVER = "https://server.fmd-foss.org"
HOSTED_POLICY = "https://fmd-foss.org/docs/fmd-server/hosted-server/"


@dataclass
class AccountConfig:
    server: str = ""
    username: str = ""
    # Both are kept by reperio.setup.saved. session_only: the keyring did
    # not take this account's keys, so it ends with the process.
    # keys_left: the keyring may still have those of an earlier account.
    session_only: bool = False
    keys_left: bool = False

    @property
    def complete(self):
        return bool(self.server and self.username)


def store(path=None):
    """The JsonStore of the account file; `path` for tests."""
    from phosh_toolkit.settings import JsonStore, app_dir
    return JsonStore(path or app_dir("config", APP_ID) / "account.json",
                     AccountConfig)


class InvalidServer(ValueError):
    """The address is not one an FMD Server can have; the message is fit
    to show to the user."""


def normalize_server(text):
    """The address as Api() takes it: scheme and host, an optional port
    and path, no trailing "/". A bare host gets https://. Plain http is
    refused: the access token would travel in clear text."""
    text = (text or "").strip()
    if not text:
        raise InvalidServer("Enter the address of your FMD Server")
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urlsplit(text)
        parts.port  # noqa: B018  raises ValueError for a bad port
    except ValueError:
        raise InvalidServer("This is not a valid address") from None
    if parts.scheme != "https":
        raise InvalidServer("The address must start with https://")
    if not parts.hostname or parts.query or parts.fragment \
            or parts.username or parts.password:
        raise InvalidServer("This is not a valid address")
    return text.rstrip("/")


def server_label(server):
    """The host to show, e.g. "server.fmd-foss.org"."""
    return urlsplit(server).netloc or server
