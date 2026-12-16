"""Times in words on the main page."""
import time

import pytest

try:
    from reperio.ui.text import ago, when
except ImportError as error:  # no PyGObject
    pytest.skip(str(error), allow_module_level=True)

NOW = time.mktime((2026, 12, 16, 15, 0, 0, 0, 0, -1))


def test_ago():
    assert ago(NOW - 5, NOW) == "just now"
    assert ago(NOW - 60, NOW) == "1 minute ago"
    assert ago(NOW - 600, NOW) == "10 minutes ago"
    assert ago(NOW - 2 * 3600, NOW) == "at 13:00"
    assert ago(NOW - 3 * 86400, NOW) == "on 13 Dec"


def test_when():
    assert when(NOW - 5, NOW) == "Just now"
    assert when(NOW - 2 * 3600, NOW) == "Today, 13:00"
    assert when(NOW - 3 * 86400, NOW) == "13 Dec, 15:00"
