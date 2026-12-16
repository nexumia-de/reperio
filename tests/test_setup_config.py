import pytest

from reperio.setup.config import (HOSTED_SERVER, AccountConfig,
                                  InvalidServer, normalize_server,
                                  server_label, store)


@pytest.mark.parametrize("text, expected", [
    ("fmd.example.org", "https://fmd.example.org"),
    (" https://fmd.example.org/ ", "https://fmd.example.org"),
    ("https://example.org:8443/fmd/", "https://example.org:8443/fmd"),
    (HOSTED_SERVER, HOSTED_SERVER),
])
def test_normalize_server(text, expected):
    assert normalize_server(text) == expected


@pytest.mark.parametrize("text", [
    "", "  ", "http://fmd.example.org", "ftp://x", "https://",
    "https://example.org:99999", "https://a.org/?x=1",
    "https://user:pw@example.org",
])
def test_normalize_server_refuses(text):
    with pytest.raises(InvalidServer):
        normalize_server(text)


def test_server_label():
    assert server_label(HOSTED_SERVER) == "server.fmd-foss.org"


def test_store_round_trip(tmp_path):
    pytest.importorskip("phosh_toolkit.settings")
    s = store(tmp_path / "account.json")
    assert not s.load().complete
    s.save(AccountConfig(server=HOSTED_SERVER, username="alice"))
    loaded = s.load()
    assert loaded.complete
    assert (loaded.server, loaded.username) == (HOSTED_SERVER, "alice")
