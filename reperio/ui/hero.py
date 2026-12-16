"""The headline of the main page: whether this phone can be found now,
as an icon, a `title-1` heading and one dimmed line (phosh-toolkit
docs/design.md, "Page composition"). Style classes only, no CSS."""
from gi.repository import Gtk

# State -> icon, its style class, heading.
CONNECTED = "connected"
STARTING = "starting"
FAILING = "failing"
_LOOKS = {
    CONNECTED: ("find-location-symbolic", "accent",
                "This Phone Can Be Found"),
    STARTING: ("find-location-symbolic", "dimmed", "Connecting…"),
    FAILING: ("dialog-warning-symbolic", "warning",
              "This Phone Cannot Be Found Right Now"),
}


class Hero(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                         margin_top=12, margin_bottom=12)
        self._icon = Gtk.Image(pixel_size=64, margin_bottom=6,
                               accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self._title = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER,
                                accessible_role=Gtk.AccessibleRole.HEADING)
        self._title.add_css_class("title-1")
        self._line = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self._line.add_css_class("dimmed")
        for widget in (self._icon, self._title, self._line):
            self.append(widget)
        self.state = None

    def show(self, state, line=""):
        icon, css, title = _LOOKS[state]
        for _, other, _ in _LOOKS.values():
            self._icon.remove_css_class(other)
        self._icon.set_from_icon_name(icon)
        self._icon.add_css_class(css)
        self._title.set_label(title)
        self._line.set_label(line)
        self._line.set_visible(bool(line))
        self.state = state

    @property
    def title(self):
        return self._title.get_label()

    @property
    def line(self):
        return self._line.get_label() if self._line.get_visible() else ""
