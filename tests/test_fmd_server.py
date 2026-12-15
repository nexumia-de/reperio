import urllib.request

import pytest

from fmd_server import VERSION_PATH

pytestmark = pytest.mark.server


def test_server_answers_version(fmd_server):
    with urllib.request.urlopen(fmd_server + VERSION_PATH, timeout=5) as reply:
        assert reply.status == 200
        assert reply.headers.get_content_type() == "text/plain"
        assert reply.read().decode().strip()
