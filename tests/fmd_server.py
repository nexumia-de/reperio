"""Fixture that runs a local FMD Server in a container for integration tests.

The image reference (tag and digest) is the FROM line of
tests/fmd-server/Dockerfile. The server needs no configuration: an empty
registration token (the default of config.example.yml) accepts every
registration. Tests never contact a hosted server.
"""

import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

PIN_FILE = Path(__file__).parent / "fmd-server" / "Dockerfile"
CONTAINER_PORT = "8080"
# Route as registered in upstream backend/apiv2.go (GET /version) under /api/v2.
VERSION_PATH = "/api/v2/version"
START_TIMEOUT = 60


def image_reference() -> str:
    match = re.search(r"^FROM\s+(\S+)", PIN_FILE.read_text(), re.MULTILINE)
    assert match, f"no FROM line in {PIN_FILE}"
    return match.group(1)


def _unavailable(reason: str) -> None:
    # A missing server must fail in CI instead of silently skipping.
    if os.environ.get("CI"):
        pytest.fail(reason)
    pytest.skip(reason)


def _docker(*args: str) -> str:
    result = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=300
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker {args[0]} failed: {result.stderr.strip()[-300:]}")
    return result.stdout.strip()


def _wait_for_version(base_url: str) -> None:
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(base_url + VERSION_PATH, timeout=2) as reply:
                if reply.status == 200:
                    return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.5)
    raise RuntimeError(f"FMD Server did not answer {VERSION_PATH} in {START_TIMEOUT} s")


@pytest.fixture(scope="session")
def fmd_server():
    """Base URL (no trailing slash) of a fresh local FMD Server."""
    if shutil.which("docker") is None:
        _unavailable("docker is not installed")
    try:
        _docker("info")
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        _unavailable(f"docker daemon not usable: {error}")
    container = None
    try:
        container = _docker(
            "run", "-d", "--rm",
            # The default MetricsAddrPort is [::1]:9100 and the server exits
            # where the container has no IPv6. Viper maps the key through the
            # prefix "fmd" (fmd-server 294e4953, config/config.go:37,77,94).
            "-e", "FMD_METRICSADDRPORT=127.0.0.1:9100",
            "-p", f"127.0.0.1::{CONTAINER_PORT}", image_reference()
        )
        port = _docker("port", container, f"{CONTAINER_PORT}/tcp").splitlines()[0]
        base_url = f"http://127.0.0.1:{port.rsplit(':', 1)[1]}"
        _wait_for_version(base_url)
        yield base_url
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        _unavailable(f"FMD Server container did not start: {error}")
    finally:
        if container:
            subprocess.run(["docker", "stop", "-t", "2", container], capture_output=True)
