import importlib
import os

import pytest

import reperio


def test_app_id():
    assert reperio.APP_ID == "de.nexumia.Reperio"


@pytest.mark.parametrize("name", ["fmd", "device", "ui"])
def test_subpackages_import(name):
    importlib.import_module(f"reperio.{name}")


def test_application_id_in_gtk():
    # CI installs the GTK stack, so a missing one is a failure there.
    try:
        from reperio.application import Application
    except (ImportError, ValueError) as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"GTK stack not available: {error}")
    assert Application().get_application_id() == reperio.APP_ID
