"""A fake FMD Server for the account tests: the account endpoints of API
v2 in memory, behaving as upstream's handlers do (backend/apiv2.go,
user/access.go and user/user_repository.go of fmd-server at 294e4953:
status codes, sessions, lockout). Written from the behaviour, no code
taken. Tests reach into `accounts` and `tokens` to damage or expire
things; `seen` holds (method, path, body) of every request."""
import base64
import binascii
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

USERNAME = re.compile(r"[-_a-zA-Z0-9]{1,64}")
MAX_ALLOWED_ATTEMPTS = 7
PREFIX = "/api/v2"


class FakeFmd:
    def __init__(self):
        self.accounts = {}  # name -> {salt64, auth, encMasterKey64, protoVersion, pushUrl}
        self.tokens = {}    # token -> name
        self.failed = {}    # name -> failed logins
        self.seen = []
        self.registration_token = ""
        self.url = ""

    def paths(self):
        return [f"{method} {path[len(PREFIX):]}" for method, path, _ in self.seen]

    def expire_sessions(self):
        self.tokens.clear()

    # Handlers: return (status, JSON object or None)

    def handle(self, method, path, auth_header, body):
        route = f"{method} {path[len(PREFIX):]}"
        salt = re.fullmatch(r"GET /account/([^/]+)/salt", route)
        if salt:
            account = self.accounts.get(salt.group(1))
            if account is None:
                return 404, None
            return 200, {"salt64": account["salt64"],
                         "protoVersion": account["protoVersion"]}
        if route == "POST /account/login":
            return self._login(body)
        if route == "POST /account/register":
            return self._register(body)
        if not auth_header.startswith("Bearer "):
            return 400, None
        token = auth_header[len("Bearer "):]
        name = self.tokens.get(token)
        if name is None or name not in self.accounts:
            return 401, None
        account = self.accounts[name]
        if route == "POST /account/logout":
            del self.tokens[token]
            return 200, None
        if route == "DELETE /account":
            del self.accounts[name]
            self.failed.pop(name, None)
            self._revoke(name)
            return 200, None
        if route == "GET /account/push_url":
            return 200, {"url": account["pushUrl"]}
        if route == "POST /account/push_url":
            account["pushUrl"] = body["url"]
            return 200, None
        if route == "POST /account/password":
            auth = _decode(body["newPasswordHash64"])
            if None in (auth, _decode(body["newSalt64"]),
                        _decode(body["newEncMasterKey64"])):
                return 400, None
            account.update(salt64=body["newSalt64"], auth=auth,
                           encMasterKey64=body["newEncMasterKey64"],
                           protoVersion=2)
            self._revoke(name)
            return 200, {"accessToken": self._session(name)}
        return 404, None

    def _login(self, body):
        name = body["username"]
        if not USERNAME.fullmatch(name):
            return 400, None
        auth = _decode(body["passwordHash64"])
        if auth is None:
            return 400, None
        account = self.accounts.get(name)
        if account is None:
            return 404, None
        if self.failed.get(name, 0) >= MAX_ALLOWED_ATTEMPTS:
            return 423, None
        if auth != account["auth"]:
            self.failed[name] = self.failed.get(name, 0) + 1
            return 403, None
        self.failed.pop(name, None)
        assert isinstance(body["sessionDurationSeconds"], int)
        return 200, {"accessToken": self._session(name),
                     "encMasterKey64": account["encMasterKey64"]}

    def _register(self, body):
        if self.registration_token \
                and body["registrationToken"] != self.registration_token:
            return 401, None
        if body["protoVersion"] != 2:
            return 400, None
        auth = _decode(body["passwordHash64"])
        if None in (auth, _decode(body["salt64"]),
                    _decode(body["encMasterKey64"])):
            return 400, None
        name = body["username"]
        if not USERNAME.fullmatch(name) or name in self.accounts:
            return 400, None
        self.accounts[name] = {
            "salt64": body["salt64"], "auth": auth,
            "encMasterKey64": body["encMasterKey64"], "protoVersion": 2,
            "pushUrl": ""}
        return 200, {"accessToken": self._session(name)}

    def _session(self, name):
        token = secrets.token_hex(32)
        self.tokens[token] = name
        return token

    def _revoke(self, name):
        for token in [t for t, n in self.tokens.items() if n == name]:
            del self.tokens[token]


def _decode(text):
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None


@pytest.fixture
def fake_fmd():
    state = FakeFmd()

    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw) if raw else None
            state.seen.append((self.command, self.path, body))
            status, answer = state.handle(
                self.command, self.path,
                self.headers.get("Authorization") or "", body)
            data = b"" if answer is None else json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_DELETE = _serve

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever,
                     kwargs={"poll_interval": 0.02}, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_port}"
    yield state
    server.shutdown()
    server.server_close()
