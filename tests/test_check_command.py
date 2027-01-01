"""scripts/check.sh started twice at once, and the session it runs the tests in,
with stand-ins for the toolkit's repository, apt, Docker and the test run. What the script shares with the other apps
is tested in phosh-toolkit (tests/test_app_check.py)."""

import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.git

SCRIPT = Path(__file__).parent.parent / "scripts" / "check.sh"


def git(folder, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    return subprocess.run(
        ["git", "-C", str(folder), *identity, *args], check=True, capture_output=True, text=True
    ).stdout.strip()


# Like "apt-get update": a second one at the same time fails.
APT = "mkdir ../apt-lock || exit 100\nsleep 0.5\nrmdir ../apt-lock\n"


def command(path, body="exit 0\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}")
    path.chmod(0o755)


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Starts the script in an app folder that has never run it."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)  # set when a Git hook runs the tests
    toolkit, app, bin_dir = tmp_path / "toolkit", tmp_path / "app", tmp_path / "bin"
    command(toolkit / "scripts/apt-install.sh", APT)
    command(toolkit / "scripts/precheck.sh")
    command(toolkit / "scripts/test-session.sh", 'echo "session: $*"\n')
    git(toolkit, "init", "-q")
    git(toolkit, "add", ".")
    git(toolkit, "commit", "-q", "-m", "toolkit")
    command(bin_dir / "docker")
    command(bin_dir / "dbus-run-session", "echo 'the real runtime directory'\nexit 1\n")
    for name in ("scripts", "tests/fmd-server"):
        (app / name).mkdir(parents=True)
    git(app, "init", "-q")
    (app / "scripts/check.sh").write_text(SCRIPT.read_text())
    (app / "tests/fmd-server/Dockerfile").write_text("FROM none\n")
    (app / "requirements.txt").touch()
    (app / "requirements-dev.txt").touch()
    (app / "de.nexumia.Test.yml").write_text(
        f"  - name: phosh-toolkit\n    url: {toolkit}\n    commit: {git(toolkit, 'rev-parse', 'HEAD')}\n"
    )
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    return lambda: subprocess.Popen(
        ["bash", str(app / "scripts/check.sh")],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def test_first_runs_started_together_all_pass(start):
    runs = [start() for _ in range(3)]
    outputs = [run.communicate()[0] for run in runs]
    assert [run.returncode for run in runs] == [0, 0, 0], "\n".join(outputs)


def test_the_tests_run_in_the_toolkits_private_session(start):
    """dbus-run-session alone keeps the real XDG_RUNTIME_DIR, where a second
    document portal works on the mount of the user's own session."""
    run = start()
    output = run.communicate()[0]
    assert run.returncode == 0, output
    assert "session: .check-venv/bin/python -m pytest -v\n" in output
