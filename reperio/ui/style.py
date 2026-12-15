"""Loads the app's style.css (accent colour only, docs/design.md)."""
from pathlib import Path

from gi.repository import Gdk, Gtk

CSS = Path(__file__).resolve().parent.parent / "style.css"


def load_css():
    display = Gdk.Display.get_default()
    if display is None or not CSS.is_file():
        return
    provider = Gtk.CssProvider()
    provider.load_from_path(str(CSS))
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
