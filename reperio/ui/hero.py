"""The headline of the main page: whether this phone can be found now.
The states with their icons and headings; the toolkit's `Headline` shows
them (phosh-toolkit docs/shared-connection.md, "State headline")."""
from phosh_toolkit.headline import Headline

# State -> icon, its style class, heading.
CONNECTED = "connected"
STARTING = "starting"
FAILING = "failing"
_LOOKS = {
    CONNECTED: ("find-location-symbolic", "accent",
                "This Phone Can Be Found"),
    STARTING: ("find-location-symbolic", "dim-label", "Connecting…"),
    FAILING: ("dialog-warning-symbolic", "warning",
              "This Phone Cannot Be Found Right Now"),
}


class Hero(Headline):
    def __init__(self):
        super().__init__()
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.state = None

    def show(self, state, line=""):
        self.set_state(*_LOOKS[state], line)
        self.state = state
