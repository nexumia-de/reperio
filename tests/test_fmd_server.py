import urllib.request

import pytest

from fmd_server import VERSION_PATH

pytestmark = pytest.mark.server


def test_server_answers_version(fmd_server):
    with urllib.request.urlopen(fmd_server + VERSION_PATH, timeout=5) as reply:
        assert reply.status == 200
        assert reply.headers.get_content_type() == "text/plain"
        assert reply.read().decode().strip()


def test_lockout_message_is_listed_under_messages(fmd_server):
    # A token obtained before the lock still works while the account is
    # locked, and the server then holds a message with code 2.
    import uuid

    from reperio.fmd import api as fmd_api
    from reperio.fmd import errors
    from transport import Transport

    api = fmd_api.Api(fmd_server, Transport())
    name = "reperio-" + uuid.uuid4().hex[:12]
    token = api.register(name, "AAAAAAAAAAAAAAAAAAAAAA==", "cmlnaHQ=", "AAAA")
    for _ in range(7):
        with pytest.raises((errors.Forbidden, errors.Locked)):
            api.login(name, "d3Jvbmc=", 0)
    messages = api.get_messages(token)
    assert [m["code"] for m in messages] == [2]
    api.delete_message(token, messages[0]["uuid"])
    assert api.get_messages(token) == []
