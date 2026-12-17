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


def test_app_id_follows_flatpak_id(monkeypatch):
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    assert reperio.app_id() == reperio.APP_ID
    assert not reperio.is_devel()
    monkeypatch.setenv("FLATPAK_ID", "de.nexumia.Reperio.Devel")
    assert reperio.app_id() == "de.nexumia.Reperio.Devel"
    assert reperio.is_devel()


def test_build_label_of_the_nightly_build(monkeypatch, tmp_path):
    monkeypatch.setenv("FLATPAK_ID", "de.nexumia.Reperio.Devel")
    assert reperio.build_label(str(tmp_path)) == ""
    folder = tmp_path / "share" / "de.nexumia.Reperio.Devel"
    folder.mkdir(parents=True)
    (folder / "build-label").write_text("main · 8534d2c\n", encoding="utf-8")
    assert reperio.build_label(str(tmp_path)) == "main · 8534d2c"
    monkeypatch.setattr(reperio, "build_label", lambda: "main · 8534d2c")
    assert reperio.version_label() == f"{reperio.VERSION} (main · 8534d2c)"


def test_stable_build_shows_the_plain_version(monkeypatch, tmp_path):
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    assert reperio.build_label(str(tmp_path)) == ""
    monkeypatch.setattr(reperio, "build_label", lambda: "")
    assert reperio.version_label() == reperio.VERSION
