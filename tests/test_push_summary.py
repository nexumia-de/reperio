"""The words of the Instant Commands group for each push state."""
from reperio.device.wakeup.unifiedpush.summary import (
    ASLEEP, AT_ONCE, POLLING, describe, with_sleep)

KDE = "org.unifiedpush.Distributor.kde"
ENDPOINT = "https://unifiedpush.kde.org/abc"


def make(**kw):
    args = dict(choice_off=False, name=KDE, running=True, looked=True,
                endpoint=ENDPOINT, refused="", dropped=False, uploaded=True)
    args.update(kw)
    return describe(**args)


def test_working():
    s = make()
    assert (s.effect, s.service, s.server, s.registration) == (
        AT_ONCE, "KUnifiedPush", "unifiedpush.kde.org", "Registered")


def test_effects_say_what_happens_without_technical_names():
    cases = {
        "off": make(choice_off=True),
        "none": make(name=""),
        "stopped": make(running=False),
        "refused": make(refused="ACTION_REQUIRED"),
        "dropped": make(dropped=True),
    }
    assert cases["none"].effect == ("No push service is installed. "
                                    + POLLING)
    for summary in cases.values():
        assert summary.effect.endswith(POLLING)
        assert "UnifiedPush" not in summary.effect
        assert not summary.effect.endswith(".")
    assert cases["refused"].registration == "Refused (ACTION_REQUIRED)"


def test_waiting_states():
    assert make(looked=False).effect == "Looking for a push service…"
    assert make(endpoint="").effect == "Setting up instant commands…"
    assert make(uploaded=False).registration == "Not yet sent to the server"


def test_what_to_expect_while_the_phone_sleeps():
    assert with_sleep(AT_ONCE) == f"{AT_ONCE}. {ASLEEP}"
    assert with_sleep("Looking…") == f"Looking… {ASLEEP}"
    assert not ASLEEP.endswith(".")
