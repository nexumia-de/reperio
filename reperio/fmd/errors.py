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
    """No answer: no route, DNS, TLS or timeout."""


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


def for_status(status):
    """The ApiError for an HTTP error status. Never includes the body."""
    cls = _BY_STATUS.get(status, ServerFailure)
    return cls(f"FMD Server answered {status}", status)
