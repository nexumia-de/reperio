"""REST API v2 of FMD Server (docs/fmd-server-api.md). One method per
endpoint; no crypto: Base64 fields are opaque strings, the caller does
the encryption. The transport is phosh_toolkit.http.Client by default;
anything with the same request() works (tests). No GTK."""
import json
from urllib.parse import quote

from reperio.fmd import errors
from reperio.fmd.errors import ApiError

COMMAND = "command"
LOCATION = "location"
PICTURE = "picture"
DATA_TYPES = (COMMAND, LOCATION, PICTURE)

USER_AGENT = "Reperio (+https://github.com/nexumia-de/reperio)"
TIMEOUT = 30


def default_transport():
    """The toolkit's libsoup client; imported late so that tests and
    tools without GObject can use api.py with their own transport."""
    from phosh_toolkit import http
    return http.Client(USER_AGENT)


class Api:
    """`server` is the address the user entered, e.g.
    "https://fmd.example.org"; /api/v2 is appended. Methods block and
    belong in a worker thread. Authenticated calls take the access token
    as `token`; a 401 raises Unauthorized: the caller logs in again."""

    def __init__(self, server, transport=None):
        self.base = server.rstrip("/") + "/api/v2"
        self.transport = transport or default_transport()

    # Account, no token

    def salt(self, name):
        """GET /account/{name}/salt -> (salt64, protoVersion)."""
        data = self._json("GET", f"/account/{_seg(name)}/salt")
        return data["salt64"], data["protoVersion"]

    def login(self, username, password_hash64, session_seconds):
        """POST /account/login -> (accessToken, encMasterKey64)."""
        data = self._json("POST", "/account/login", body={
            "username": username,
            "passwordHash64": password_hash64,
            "sessionDurationSeconds": session_seconds})
        return data["accessToken"], data["encMasterKey64"]

    def register(self, username, salt64, password_hash64,
                 enc_master_key64, registration_token="",
                 proto_version=2):
        """POST /account/register -> accessToken."""
        data = self._json("POST", "/account/register", body={
            "username": username,
            "salt64": salt64,
            "protoVersion": proto_version,
            "passwordHash64": password_hash64,
            "encMasterKey64": enc_master_key64,
            "registrationToken": registration_token})
        return data["accessToken"]

    # Account, token

    def logout(self, token):
        """POST /account/logout."""
        self._call("POST", "/account/logout", token)

    def delete_account(self, token):
        """DELETE /account."""
        self._call("DELETE", "/account", token)

    def get_push_url(self, token):
        """GET /account/push_url -> url ("" when none)."""
        return self._json("GET", "/account/push_url", token)["url"]

    def set_push_url(self, token, url):
        """POST /account/push_url; "" clears it."""
        self._call("POST", "/account/push_url", token, {"url": url})

    def change_password(self, token, new_salt64, new_password_hash64,
                        new_enc_master_key64):
        """POST /account/password -> new accessToken; all other
        sessions are revoked."""
        data = self._json("POST", "/account/password", token, {
            "newSalt64": new_salt64,
            "newPasswordHash64": new_password_hash64,
            "newEncMasterKey64": new_enc_master_key64})
        return data["accessToken"]

    # Encrypted data

    def get_items(self, token, data_type):
        """GET /data/{type} -> [{clientItemIdHex, unixMillis,
        ciphertext64}], unsorted as the server sends them."""
        data = self._json("GET", f"/data/{_type(data_type)}", token)
        return data.get("items") or []

    def post_items(self, token, data_type, items):
        """POST /data/{type}; `items` as returned by get_items."""
        self._call("POST", f"/data/{_type(data_type)}", token,
                   {"items": [{"clientItemIdHex": i["clientItemIdHex"],
                               "unixMillis": i["unixMillis"],
                               "ciphertext64": i["ciphertext64"]}
                              for i in items]})

    def delete_all(self, token, data_type):
        """DELETE /data/{type}/all."""
        self._call("DELETE", f"/data/{_type(data_type)}/all", token)

    def delete_item(self, token, data_type, item_id_hex):
        """DELETE /data/{type}/{id}; NotFound if already gone."""
        self._call("DELETE",
                   f"/data/{_type(data_type)}/{_seg(item_id_hex)}", token)

    # Server messages

    def get_messages(self, token):
        """GET /messages -> [{uuid, unixMillis, code, text}].

        The server wraps the list as {"messages": [...]}, not "items"
        like the data calls."""
        return self._json("GET", "/messages", token).get("messages") or []

    def delete_message(self, token, uuid):
        """DELETE /messages/{id}."""
        self._call("DELETE", f"/messages/{_seg(uuid)}", token)

    # Other, no token

    def version(self):
        """GET /version -> text such as "v0.17.1" (plain text body)."""
        return self._call("GET", "/version").decode("utf-8").strip()

    def tile_server_url(self):
        """GET /tileServerUrl -> URL template (plain text body)."""
        return self._call("GET", "/tileServerUrl").decode("utf-8").strip()

    # Plumbing

    def _json(self, method, path, token=None, body=None):
        raw = self._call(method, path, token, body)
        try:
            data = json.loads(raw)
        except ValueError:
            raise ApiError("FMD Server answered something that is "
                           "not JSON", 200) from None
        if not isinstance(data, dict):
            raise ApiError("FMD Server answered unexpected JSON", 200)
        return _Fields(data)

    def _call(self, method, path, token=None, body=None):
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
        try:
            response = self.transport.request(
                method, self.base + path, headers=headers, body=payload,
                content_type="application/json", timeout=TIMEOUT)
        except ApiError:
            raise
        except Exception as e:
            # Only the transport's own errors (HttpError: status, kind);
            # anything else is a bug and propagates.
            if not hasattr(e, "kind") and not hasattr(e, "status"):
                raise
            status = getattr(e, "status", 0)
            if status:
                raise errors.for_status(status) from None
            raise errors.NetworkError(
                str(getattr(e, "kind", "") or "No answer from the server")
            ) from None
        if response.status >= 400:
            raise errors.for_status(response.status)
        return response.body


class _Fields(dict):
    """A response object whose required keys raise ApiError, not
    KeyError, when the server leaves one out."""

    def __getitem__(self, key):
        try:
            return super().__getitem__(key)
        except KeyError:
            raise ApiError(f"FMD Server answer lacks '{key}'", 200) from None


def _seg(value):
    """One path segment; nothing in it can add a segment."""
    return quote(str(value), safe="")


def _type(data_type):
    if data_type not in DATA_TYPES:
        raise ValueError(f"unknown data type {data_type!r}")
    return data_type
