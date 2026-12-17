"""reperio.fmd.api against a fake FMD Server on localhost. The fake
records every request, so the tests assert exact paths, headers and JSON
field names (docs/fmd-server-api.md). The transport mimics the contract
of phosh_toolkit.http.Client.request: it raises an error with `status`
for 4xx/5xx and with `kind` and no status when there is no answer."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from reperio.fmd import api as fmd_api
from reperio.fmd import errors
from transport import Response, Transport


class Fake:
    """Answers are queued per test; `seen` holds (method, path, headers,
    body)."""

    def __init__(self):
        self.seen = []
        self.answers = []

    def answer(self, status=200, body=b""):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.answers.append((status, body))


@pytest.fixture
def fake():
    state = Fake()

    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            state.seen.append((self.command, self.path, self.headers,
                               json.loads(raw) if raw else None))
            status, body = state.answers.pop(0)
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_DELETE = _serve

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    state.api = fmd_api.Api(f"http://127.0.0.1:{server.server_port}/",
                            Transport())
    yield state
    server.shutdown()
    server.server_close()


def last(fake):
    method, path, headers, body = fake.seen[-1]
    return method, path, headers, body


def test_salt(fake):
    fake.answer(body={"salt64": "c2FsdA==", "protoVersion": 2})
    assert fake.api.salt("alice") == ("c2FsdA==", 2)
    assert last(fake)[:2] == ("GET", "/api/v2/account/alice/salt")
    assert last(fake)[2].get("Authorization") is None


def test_name_cannot_add_a_path_segment(fake):
    fake.answer(body={"salt64": "", "protoVersion": 2})
    fake.api.salt("a/../b")
    assert last(fake)[1] == "/api/v2/account/a%2F..%2Fb/salt"


def test_login(fake):
    fake.answer(body={"accessToken": "T", "encMasterKey64": "TUs="})
    assert fake.api.login("alice", "aGFzaA==", 3600) == ("T", "TUs=")
    method, path, _, body = last(fake)
    assert (method, path) == ("POST", "/api/v2/account/login")
    assert body == {"username": "alice", "passwordHash64": "aGFzaA==",
                    "sessionDurationSeconds": 3600}


def test_register(fake):
    fake.answer(body={"accessToken": "T"})
    token = fake.api.register("alice", "c2FsdA==", "aGFzaA==", "TUs=")
    assert token == "T"
    method, path, _, body = last(fake)
    assert (method, path) == ("POST", "/api/v2/account/register")
    assert body == {"username": "alice", "salt64": "c2FsdA==",
                    "protoVersion": 2, "passwordHash64": "aGFzaA==",
                    "encMasterKey64": "TUs=", "registrationToken": ""}


def test_logout_and_delete_account(fake):
    fake.answer()
    fake.answer()
    fake.api.logout("T")
    assert last(fake)[:2] == ("POST", "/api/v2/account/logout")
    assert last(fake)[2]["Authorization"] == "Bearer T"
    fake.api.delete_account("T")
    assert last(fake)[:2] == ("DELETE", "/api/v2/account")


def test_push_url(fake):
    fake.answer(body={"url": "https://ntfy.example/UP?x"})
    fake.answer()
    assert fake.api.get_push_url("T") == "https://ntfy.example/UP?x"
    assert last(fake)[:2] == ("GET", "/api/v2/account/push_url")
    fake.api.set_push_url("T", "")
    assert last(fake)[:2] == ("POST", "/api/v2/account/push_url")
    assert last(fake)[3] == {"url": ""}


def test_change_password(fake):
    fake.answer(body={"accessToken": "T2"})
    assert fake.api.change_password("T", "n", "h", "m") == "T2"
    assert last(fake)[1] == "/api/v2/account/password"
    assert last(fake)[3] == {"newSalt64": "n", "newPasswordHash64": "h",
                             "newEncMasterKey64": "m"}


def test_get_items(fake):
    item = {"clientItemIdHex": "0" * 32, "unixMillis": 5, "ciphertext64": "Yg=="}
    fake.answer(body={"items": [item]})
    fake.answer(body={})
    assert fake.api.get_items("T", "command") == [item]
    assert last(fake)[:2] == ("GET", "/api/v2/data/command")
    assert fake.api.get_items("T", "location") == []


def test_post_items_sends_only_the_three_fields(fake):
    fake.answer()
    item = {"clientItemIdHex": "a" * 32, "unixMillis": 7,
            "ciphertext64": "Yg==", "extra": 1}
    fake.api.post_items("T", "picture", [item])
    assert last(fake)[:2] == ("POST", "/api/v2/data/picture")
    assert last(fake)[3] == {"items": [{"clientItemIdHex": "a" * 32,
                                        "unixMillis": 7,
                                        "ciphertext64": "Yg=="}]}


def test_delete_items(fake):
    fake.answer()
    fake.answer()
    fake.api.delete_all("T", "location")
    assert last(fake)[:2] == ("DELETE", "/api/v2/data/location/all")
    fake.api.delete_item("T", "command", "b" * 32)
    assert last(fake)[:2] == ("DELETE", "/api/v2/data/command/" + "b" * 32)


def test_unknown_data_type_is_refused_before_any_request(fake):
    with pytest.raises(ValueError):
        fake.api.get_items("T", "../account")
    assert fake.seen == []


def test_messages(fake):
    msg = {"uuid": "u-1", "unixMillis": 1, "code": 2, "text": ""}
    fake.answer(body={"messages": [msg]})
    fake.answer()
    assert fake.api.get_messages("T") == [msg]
    assert last(fake)[1] == "/api/v2/messages"
    fake.api.delete_message("T", "u-1")
    assert last(fake)[:2] == ("DELETE", "/api/v2/messages/u-1")


def test_version_and_tile_url_are_plain_text(fake):
    fake.answer(body=b"v0.17.1\n")
    fake.answer(body=b"https://tiles.example/{z}/{x}/{y}.png")
    assert fake.api.version() == "v0.17.1"
    assert last(fake)[1] == "/api/v2/version"
    assert fake.api.tile_server_url().startswith("https://tiles")
    assert last(fake)[1] == "/api/v2/tileServerUrl"


@pytest.mark.parametrize("status,cls", [
    (400, errors.BadRequest), (401, errors.Unauthorized),
    (403, errors.Forbidden), (404, errors.NotFound),
    (423, errors.Locked), (500, errors.ServerFailure),
    (502, errors.ServerFailure)])
def test_status_codes_become_typed_errors(fake, status, cls):
    fake.answer(status, b"secret-token-in-body")
    with pytest.raises(cls) as caught:
        fake.api.login("alice", "h", 60)
    assert caught.value.status == status
    assert "secret" not in str(caught.value)


def test_no_answer_is_a_network_error():
    api = fmd_api.Api("http://127.0.0.1:1", Transport())
    with pytest.raises(errors.NetworkError):
        api.version()


def test_bad_json_and_missing_field(fake):
    fake.answer(body=b"<html>")
    with pytest.raises(errors.ApiError):
        fake.api.salt("a")
    fake.answer(body={"salt64": "x"})
    with pytest.raises(errors.ApiError):
        fake.api.salt("a")


def test_all_errors_share_the_base_class():
    for cls in (errors.NetworkError, errors.BadRequest, errors.Unauthorized,
                errors.Forbidden, errors.NotFound, errors.Locked,
                errors.ServerFailure, errors.SecureConnectionFailed,
                errors.CertificateRequired, errors.ProxyLogin,
                errors.Cancelled):
        assert issubclass(cls, errors.ApiError)


def test_transport_that_returns_an_error_status_instead_of_raising():
    class Plain:
        def request(self, *args, **kwargs):
            return Response(423, b"locked")

    with pytest.raises(errors.Locked):
        fmd_api.Api("http://x", Plain()).version()


def test_a_bug_in_the_transport_is_not_hidden():
    class Broken:
        def request(self, *args, **kwargs):
            raise TypeError("bug")

    with pytest.raises(TypeError):
        fmd_api.Api("http://x", Broken()).version()


class KindError(Exception):
    """phosh_toolkit.http.HttpError: kind, status, url, message."""

    def __init__(self, kind, status=0, url=""):
        super().__init__("transport text with secret-token")
        self.kind = kind
        self.status = status
        self.url = url


def raising(error):
    class Raising:
        def request(self, *args, **kwargs):
            raise error
    return fmd_api.Api("http://x", Raising())


@pytest.mark.parametrize("kind, status, cls", [
    ("certificate-required", 0, errors.CertificateRequired),
    ("certificate-required", 403, errors.CertificateRequired),
    ("certificate-required", 400, errors.CertificateRequired),
    ("proxy-login", 0, errors.ProxyLogin),
    ("tls", 0, errors.SecureConnectionFailed),
    ("cancelled", 0, errors.Cancelled),
    ("network", 0, errors.NetworkError),
    ("auth", 401, errors.Unauthorized),
    ("server", 403, errors.Forbidden),
    ("server", 502, errors.ServerFailure),
])
def test_transport_kinds_become_distinct_errors(kind, status, cls):
    with pytest.raises(cls) as caught:
        raising(KindError(kind, status)).login("alice", "h", 60)
    assert type(caught.value) is cls
    assert caught.value.status == status
    assert "secret" not in str(caught.value)
    assert caught.value.__cause__ is None


def test_proxy_login_keeps_the_page_to_open():
    with pytest.raises(errors.ProxyLogin) as caught:
        raising(KindError("proxy-login", url="https://sso.example/")).version()
    assert caught.value.url == "https://sso.example/"
