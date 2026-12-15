"""An HTTP transport for tests of reperio.fmd.api on urllib. It mimics
the contract of phosh_toolkit.http.Client.request: it raises an error
with `status` for 4xx/5xx and with `kind` and no status when there is no
answer."""
import urllib.error
import urllib.request


class HttpError(Exception):
    def __init__(self, kind, status=0):
        super().__init__(kind)
        self.kind = kind
        self.status = status


class Response:
    def __init__(self, status, body):
        self.status = status
        self.body = body


class Transport:
    def request(self, method, url, headers=None, body=None,
                content_type="application/json", timeout=None):
        req = urllib.request.Request(url, data=body, method=method,
                                     headers=dict(headers or {}))
        if body is not None:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return Response(r.status, r.read())
        except urllib.error.HTTPError as e:
            raise HttpError("server", e.code) from None
        except OSError:
            raise HttpError("network") from None
