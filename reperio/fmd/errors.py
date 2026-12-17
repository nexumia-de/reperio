"""Typed errors of the FMD Server REST API client. The meaning of each
status code is in docs/fmd-server-api.md. Messages never carry tokens,
passwords or request bodies."""


class ApiError(Exception):
    """Base class. `status` is the HTTP status, 0 without a response."""

    status = 0

    def __init__(self, message="", status=None):
        super().__init__(message)
        if status is not None:
            self.status = status


class NetworkError(ApiError):
    """No answer: no route, DNS, refused, timeout, invalid address."""


class SecureConnectionFailed(ApiError):
    """TLS handshake failed, e.g. the server's certificate is not
    trusted."""


class CertificateRequired(ApiError):
    """The server, or a proxy in front of it, asks for a client
    certificate. `status` is that of its page (400 or 403), else 0: not
    a wrong passphrase."""


class ProxyLogin(ApiError):
    """A proxy in front of the server wants its own login (SSO, HTTP
    Basic) or answered a web page. `url` is the page to open, without
    user info, query or fragment."""

    def __init__(self, message="", status=None, url=""):
        super().__init__(message, status)
        self.url = url


class Cancelled(ApiError):
    """The request was cancelled."""


class BadRequest(ApiError):
    """400: invalid JSON, invalid or taken username, bad Authorization
    header."""
    status = 400


class Unauthorized(ApiError):
    """401: access token invalid or expired (log in again), or, on
    register, the registration token is wrong."""
    status = 401


class Forbidden(ApiError):
    """403: wrong credentials at login."""
    status = 403


class NotFound(ApiError):
    """404: account, item or message not found."""
    status = 404


class Locked(ApiError):
    """423: account locked after failed logins. Do not retry."""
    status = 423


class ServerFailure(ApiError):
    """500 and any other status the API does not define."""
    status = 500


_BY_STATUS = {400: BadRequest, 401: Unauthorized, 403: Forbidden,
              404: NotFound, 423: Locked}


# The kinds of phosh_toolkit.http.HttpError that are not an HTTP status
# of the FMD Server; any other kind maps by its status, else to
# NetworkError.
_BY_KIND = {"tls": SecureConnectionFailed,
            "certificate-required": CertificateRequired,
            "proxy-login": ProxyLogin,
            "cancelled": Cancelled}

_KIND_MESSAGES = {
    SecureConnectionFailed: "Secure connection to the server failed",
    CertificateRequired: "The server asks for a client certificate",
    ProxyLogin: "A proxy in front of the server asks for its own login",
    Cancelled: "Cancelled",
}


def for_transport(kind, status=0, url=""):
    """The ApiError for an error of the transport (HttpError: `kind`,
    `status`, `url`). The kind wins over the status: a proxy's
    certificate page answers 403, which is no wrong passphrase. Never
    includes the transport's message or the body."""
    cls = _BY_KIND.get(kind)
    if cls is ProxyLogin:
        return ProxyLogin(_KIND_MESSAGES[cls], status or None, url or "")
    if cls is not None:
        return cls(_KIND_MESSAGES[cls], status or None)
    if status:
        return for_status(status)
    return NetworkError(str(kind or "No answer from the server"))


def for_status(status):
    """The ApiError for an HTTP error status. Never includes the body."""
    cls = _BY_STATUS.get(status, ServerFailure)
    return cls(f"FMD Server answered {status}", status)
