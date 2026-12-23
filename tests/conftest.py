from account_fakes import kdf  # noqa: F401  (fixture)
from fake_fmd import fake_fmd  # noqa: F401  (fixture)
from fmd_server import fmd_server  # noqa: F401  (fixture)


def pytest_terminal_summary(terminalreporter):
    """Name every test that did not run, so a pass does not hide it."""
    skipped = terminalreporter.stats.get("skipped", [])
    if skipped:
        terminalreporter.section(f"did not run: {len(skipped)}")
    for report in skipped:
        reason = report.longrepr[2] if isinstance(report.longrepr, tuple) else ""
        terminalreporter.write_line(f"{report.nodeid}: {reason.removeprefix('Skipped: ')}")
