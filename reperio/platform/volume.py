"""Full volume while `ring` sounds: unmute the output and raise it and
the PipeWire role sink of alarms to 100 %, then put back what the user
had, as the phone's own alarm helper does (fp6 docs, audio §3). Uses
`pactl` from the runtime over the PulseAudio socket
(`--socket=pulseaudio`). A sink the user changed meanwhile is left as
it is. No GTK."""
import json
import logging
import subprocess

log = logging.getLogger(__name__)

DEFAULT_SINK = "@DEFAULT_SINK@"
# The role loopback feedbackd's alarm event plays into
# (feedbackd-media-roles, media-role-nodes.conf).
ALARM_ROLE_SINK = "input.loopback.sink.role.alarm"
FULL = "100%"


def _pactl(*args):
    return subprocess.run(("pactl",) + args, capture_output=True,
                          text=True, timeout=5, check=True).stdout


class Volume:
    def __init__(self, run=_pactl):
        self._run = run
        self._saved = None  # {sink name: (mute, [percent strings])}

    def _sinks(self):
        try:
            data = json.loads(self._run("-f", "json", "list", "sinks"))
            default = self._run("get-default-sink").strip()
        except (OSError, ValueError, subprocess.SubprocessError):
            return {}, ""
        sinks = {}
        for sink in data if isinstance(data, list) else ():
            try:
                sinks[sink["name"]] = (
                    bool(sink["mute"]),
                    [v["value_percent"] for v in sink["volume"].values()])
            except (KeyError, TypeError, AttributeError):
                continue
        return sinks, default

    def raise_full(self):
        """Unmute and 100 %; remembers the old state for restore()."""
        sinks, default = self._sinks()
        targets = [n for n in (default, ALARM_ROLE_SINK) if n in sinks]
        if self._saved is None:
            self._saved = {n: sinks[n] for n in targets}
        for name in targets:
            self._set(name, False, [FULL])
        if not targets:
            log.warning("no output sink found to raise")

    def restore(self):
        saved, self._saved = self._saved, None
        if not saved:
            return
        sinks, _default = self._sinks()
        for name, (mute, volumes) in saved.items():
            current = sinks.get(name)
            if current is None or current[0] or any(
                    v != FULL for v in current[1]):
                continue  # changed by the user while ringing
            self._set(name, mute, volumes)

    def _set(self, name, mute, volumes):
        try:
            self._run("set-sink-volume", name, *volumes)
            self._run("set-sink-mute", name, "1" if mute else "0")
        except (OSError, subprocess.SubprocessError) as error:
            log.warning("setting the volume failed: %s",
                        type(error).__name__)
