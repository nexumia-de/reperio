"""platform/volume: raise to full and restore, with a fake pactl."""
import json

from reperio.platform.volume import ALARM_ROLE_SINK, Volume

SPEAKER = "alsa_output.speaker"


class Pactl:
    def __init__(self, sinks):
        self.sinks = sinks  # name -> [mute, [percent]]
        self.calls = []

    def __call__(self, *args):
        if args[:3] == ("-f", "json", "list"):
            return json.dumps([
                {"name": n, "mute": m,
                 "volume": {f"c{i}": {"value_percent": v}
                            for i, v in enumerate(vols)}}
                for n, (m, vols) in self.sinks.items()])
        if args == ("get-default-sink",):
            return SPEAKER + "\n"
        self.calls.append(args)
        if args[0] == "set-sink-volume":
            self.sinks[args[1]][1] = [args[2]] * len(self.sinks[args[1]][1])
        elif args[0] == "set-sink-mute":
            self.sinks[args[1]][0] = args[2] == "1"
        return ""


def test_raise_and_restore():
    pactl = Pactl({SPEAKER: [True, ["47%", "47%"]],
                   ALARM_ROLE_SINK: [False, ["69%", "69%"]],
                   "other": [False, ["10%"]]})
    volume = Volume(pactl)
    volume.raise_full()
    assert pactl.sinks[SPEAKER] == [False, ["100%", "100%"]]
    assert pactl.sinks[ALARM_ROLE_SINK] == [False, ["100%", "100%"]]
    assert pactl.sinks["other"] == [False, ["10%"]]
    volume.restore()
    assert pactl.sinks[SPEAKER] == [True, ["47%", "47%"]]
    assert pactl.sinks[ALARM_ROLE_SINK] == [False, ["69%", "69%"]]


def test_a_volume_the_user_changed_stays():
    pactl = Pactl({SPEAKER: [False, ["47%"]]})
    volume = Volume(pactl)
    volume.raise_full()
    pactl.sinks[SPEAKER] = [False, ["80%"]]
    volume.restore()
    assert pactl.sinks[SPEAKER] == [False, ["80%"]]


def test_without_pactl_nothing_breaks():
    def broken(*args):
        raise OSError("no pactl")
    volume = Volume(broken)
    volume.raise_full()
    volume.restore()
