"""What the Push setting means for the user, in the words of the
preferences (docs/design.md, "Preferences"): one sentence on the effect
for the group's description, and the details behind it for the
"Details" rows. Technical names (distributor, push server, refusal
code) appear only in the details. No GTK."""
from dataclasses import dataclass
from urllib.parse import urlsplit

from reperio.device.wakeup.poll import INTERVAL
from reperio.device.wakeup.unifiedpush import distributor

AT_ONCE = "Commands arrive at once"
POLLING = f"Commands arrive within {INTERVAL // 60} minutes"
# "may": whether a push can wake the phone is not measured
# (docs/linux-mapping.md, "Suspend").
ASLEEP = "While the phone sleeps, commands may not arrive until it wakes up"


@dataclass(frozen=True)
class PushSummary:
    effect: str          # one sentence, no trailing period
    service: str         # the distributor's name, or "None"
    server: str          # the push server's host, or ""
    registration: str    # a short value for the "Registration" row

    def __str__(self):
        """One line for the log."""
        parts = [self.service, self.server, self.registration]
        return " · ".join(p for p in parts if p)


def with_sleep(effect):
    """`effect` and what to expect while the phone sleeps."""
    return f"{effect}{' ' if effect.endswith('…') else '. '}{ASLEEP}"


def describe(choice_off, name, running, looked, endpoint, refused, dropped,
             uploaded):
    """`choice_off` the setting is Off; `name` the distributor in use (or
    the chosen one), "" for none; `running` it is on the bus; `looked`
    the bus has been searched; `endpoint` the push address it gave;
    `refused` the reason of a failed registration; `dropped` it ended
    the registration; `uploaded` the server has the push address."""
    label = distributor.readable_name(name) if name else "None"
    if choice_off:
        return PushSummary(f"Instant commands are off. {POLLING}", "None",
                           "", "Off")
    if dropped:
        return PushSummary(
            f"The push service ended instant commands. {POLLING}", label,
            "", "Ended by the push service")
    if not looked:
        return PushSummary("Looking for a push service…", label, "",
                           "Not yet checked")
    if not name:
        return PushSummary(f"No push service is installed. {POLLING}",
                           "None", "", "Not registered")
    if not running:
        return PushSummary(f"The push service is not running. {POLLING}",
                           label, "", "Waiting for the push service")
    if refused:
        return PushSummary(f"The push service refused this app. {POLLING}",
                           label, "", f"Refused ({refused})")
    if not endpoint:
        return PushSummary("Setting up instant commands…", label, "",
                           "Waiting for the push service")
    host = urlsplit(endpoint).hostname or ""
    if not uploaded:
        return PushSummary(
            "Instant commands start once the server can be reached",
            label, host, "Not yet sent to the server")
    return PushSummary(AT_ONCE, label, host, "Registered")
