from pathlib import Path

import pytest

from account_fakes import kdf  # noqa: F401  (fixture)
from fake_fmd import fake_fmd  # noqa: F401  (fixture)
from fmd_server import fmd_server  # noqa: F401  (fixture)


# True inside the built Flatpak, where CI runs the suite a second time
# (docs/architecture.md, "In the shipped runtime").
IN_FLATPAK = Path("/.flatpak-info").is_file()

# What the runtime lacks. Only there: on the host a missing one fails.
HOST_ONLY = {
    "server": "the GNOME runtime has no docker",
    "git": "the GNOME runtime has no git",
}


def pytest_collection_modifyitems(items):
    if not IN_FLATPAK:
        return
    for item in items:
        for marker, reason in HOST_ONLY.items():
            if item.get_closest_marker(marker):
                item.add_marker(pytest.mark.skip(reason=reason))


def pytest_terminal_summary(terminalreporter):
    """Name every test that did not run, so a pass does not hide it."""
    skipped = terminalreporter.stats.get("skipped", [])
    if skipped:
        terminalreporter.section(f"did not run: {len(skipped)}")
    for report in skipped:
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else ""
        terminalreporter.write_line(f"{report.nodeid}: {reason.removeprefix('Skipped: ')}")
