"""setup/autostart: the entry that starts the device client at login."""
from reperio.setup import autostart


def test_enable_disable(tmp_path, monkeypatch):
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    assert not autostart.enabled(tmp_path)
    assert autostart.enable(tmp_path)
    text = autostart.path(tmp_path).read_text()
    assert "Exec=reperio --service" in text
    assert autostart.enabled(tmp_path)
    assert autostart.disable(tmp_path) and autostart.disable(tmp_path)
    assert not autostart.enabled(tmp_path)


def test_flatpak_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("FLATPAK_ID", "de.nexumia.Reperio.Devel")
    assert autostart.path(tmp_path).name == "de.nexumia.Reperio.Devel.desktop"
    assert ("Exec=flatpak run --command=reperio de.nexumia.Reperio.Devel "
            "--service") in autostart.entry()


def test_unwritable_folder(tmp_path):
    (tmp_path / ".config").write_text("a file, not a folder")
    assert not autostart.enable(tmp_path)
