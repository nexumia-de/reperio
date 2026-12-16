"""device/wakeup/unifiedpush/push.py without D-Bus: the distributor
calls are replaced, jobs run at once."""
import pytest

pytest.importorskip("gi")

from reperio.device.wakeup.unifiedpush import distributor  # noqa: E402
from reperio.device.wakeup.unifiedpush.distributor import (  # noqa: E402
    DistributorError, choose, readable_name)
from reperio.device.wakeup.unifiedpush.push import Push  # noqa: E402
from reperio.device.wakeup.unifiedpush.summary import (  # noqa: E402
    AT_ONCE, PushSummary)
from reperio.setup import push_config  # noqa: E402
from reperio.setup.push_config import AUTOMATIC, OFF  # noqa: E402

KDE = "org.unifiedpush.Distributor.kde"
OTHER = "org.unifiedpush.Distributor.gotify"
ENDPOINT = "https://unifiedpush.kde.org/upXyZ?up=1"


class Bus:
    def signal_subscribe(self, *args):
        self.callback = args[-1]
        return 7

    def signal_unsubscribe(self, sid):
        self.callback = None


class Distributors:
    """Stands in for distributor.find/register/unregister."""

    def __init__(self, monkeypatch, names=(KDE,), refuse=""):
        self.names = list(names)
        self.refuse = refuse
        self.calls = []
        self.fail = False
        monkeypatch.setattr(distributor, "find", lambda bus: list(self.names))
        monkeypatch.setattr(distributor, "register", self.register)
        monkeypatch.setattr(distributor, "unregister", self.unregister)

    def register(self, bus, name, service, token, description):
        self.calls.append(("register", name, token))
        if self.fail:
            raise DistributorError("gone")
        return self.refuse

    def unregister(self, bus, name, token):
        self.calls.append(("unregister", name, token))


class Upload:
    def __init__(self):
        self.urls = []
        self.fail = False

    def __call__(self, url):
        if self.fail:
            raise OSError("offline")
        self.urls.append(url)


def make(tmp_path, environ=None):
    upload, wakes = Upload(), []
    store = push_config.store(tmp_path / "push.json")
    push = Push(Bus(), "de.nexumia.Reperio", upload, lambda: wakes.append(1),
                store, environ=environ or {}, spawn=lambda job: job())
    return push, store, upload, wakes


def test_names_and_choice():
    assert readable_name(KDE) == "KUnifiedPush"
    assert readable_name(OTHER) == "Gotify"
    assert choose([OTHER, KDE], {}) == OTHER
    assert choose([OTHER, KDE], {"UNIFIEDPUSH_DISTRIBUTOR": KDE}) == KDE
    assert choose([OTHER], {"UNIFIEDPUSH_DISTRIBUTOR": KDE}) == OTHER
    assert choose([], {}) is None
    assert not distributor.is_distributor("org.unifiedpush.Distributor.")


def test_automatic_registers_and_uploads_the_endpoint(tmp_path, monkeypatch):
    dist = Distributors(monkeypatch)
    push, store, upload, wakes = make(tmp_path)
    assert push.summary().effect == "Looking for a push service…"
    push.start()
    token = store.load().token
    assert dist.calls == [("register", KDE, token)] and upload.urls == []
    assert push.summary() == PushSummary(
        "Setting up instant commands…", "KUnifiedPush", "",
        "Waiting for the push service")
    push.new_endpoint("wrong", ENDPOINT)
    push.new_endpoint(token, ENDPOINT)
    assert upload.urls == [ENDPOINT]
    assert push.summary() == PushSummary(
        AT_ONCE, "KUnifiedPush", "unifiedpush.kde.org", "Registered")
    push.message("wrong")
    push.message(token)
    assert wakes == [1]
    assert push.choices() == [(AUTOMATIC, "Automatic"),
                              (KDE, "KUnifiedPush"), (OFF, "Off")]


def test_the_same_token_after_a_restart(tmp_path, monkeypatch):
    dist = Distributors(monkeypatch)
    push, store, upload, _ = make(tmp_path)
    push.start()
    token = store.load().token
    push.new_endpoint(token, ENDPOINT)
    push.stop()
    again, _, upload2, _ = make(tmp_path)
    again.start()
    assert dist.calls[-1] == ("register", KDE, token)
    # A new process sends the stored endpoint once more.
    assert upload2.urls == [ENDPOINT]


def test_failed_upload_is_retried_after_a_check(tmp_path, monkeypatch):
    Distributors(monkeypatch)
    push, store, upload, _ = make(tmp_path)
    push.start()
    upload.fail = True
    push.new_endpoint(store.load().token, ENDPOINT)
    assert push.summary().registration == "Not yet sent to the server"
    upload.fail = False
    push.sync()
    assert upload.urls == [ENDPOINT]
    push.sync()
    assert upload.urls == [ENDPOINT]


def test_no_distributor_polls_and_clears_the_url(tmp_path, monkeypatch):
    Distributors(monkeypatch, names=())
    push, store, upload, _ = make(tmp_path)
    push.start()
    assert upload.urls == [""]
    assert push.summary().effect == ("No push service is installed. "
                                     "Commands arrive within 5 minutes")


def test_distributor_leaving_keeps_the_registration(tmp_path, monkeypatch):
    dist = Distributors(monkeypatch)
    push, store, upload, _ = make(tmp_path)
    push.start()
    token = store.load().token
    push.new_endpoint(token, ENDPOINT)
    dist.names = []
    push._bus.callback()
    assert store.load().token == token and upload.urls == [ENDPOINT]
    assert push.summary().effect == ("The push service is not running. "
                                     "Commands arrive within 5 minutes")
    dist.names = [KDE]
    push._bus.callback()
    assert dist.calls[-1] == ("register", KDE, token)


def test_switching_unregisters_the_old_distributor(tmp_path, monkeypatch):
    dist = Distributors(monkeypatch, names=(KDE, OTHER))
    push, store, upload, _ = make(tmp_path, {"UNIFIEDPUSH_DISTRIBUTOR": KDE})
    push.start()
    old = store.load().token
    push.new_endpoint(old, ENDPOINT)
    push.set_choice(OTHER)
    new = store.load().token
    assert new != old
    assert dist.calls[-2:] == [("unregister", KDE, old),
                               ("register", OTHER, new)]
    push.new_endpoint(old, "https://old.example.org/x")
    push.new_endpoint(new, "https://gotify.example.org/UP?token=a")
    assert upload.urls == [ENDPOINT, "https://gotify.example.org/UP?token=a"]
    push.set_choice(OFF)
    assert dist.calls[-1] == ("unregister", OTHER, new)
    assert upload.urls[-1] == "" and store.load().choice == OFF
    with pytest.raises(ValueError):
        push.set_choice("de.example.NotADistributor")


def test_chosen_distributor_not_on_the_bus(tmp_path, monkeypatch):
    Distributors(monkeypatch, names=())
    push, store, _, _ = make(tmp_path)
    push.start()
    push.set_choice(KDE)
    assert push.summary().effect == ("The push service is not running. "
                                     "Commands arrive within 5 minutes")
    assert (KDE, "KUnifiedPush") in push.choices()


def test_refused_and_unanswered_registration(tmp_path, monkeypatch):
    dist = Distributors(monkeypatch, refuse="ACTION_REQUIRED")
    push, _, upload, _ = make(tmp_path)
    push.start()
    assert push.summary().registration == "Refused (ACTION_REQUIRED)"
    dist.refuse, dist.fail = "", True
    push._bus.callback()
    assert "(NO_ANSWER)" in push.summary().registration and upload.urls == []


def test_unregistered_by_the_distributor(tmp_path, monkeypatch):
    dist = Distributors(monkeypatch)
    push, store, upload, _ = make(tmp_path)
    push.start()
    token = store.load().token
    push.new_endpoint(token, ENDPOINT)
    push.unregistered("wrong")
    assert store.load().token == token
    push.unregistered(token)
    assert upload.urls == [ENDPOINT, ""] and store.load().token == ""
    assert push.summary().registration == "Ended by the push service"
    calls = len(dist.calls)
    push._bus.callback()           # no new registration by itself
    assert len(dist.calls) == calls
    push.set_choice(AUTOMATIC)     # choosing again registers again
    assert dist.calls[-1][0] == "register"


def test_forget_at_log_out(tmp_path, monkeypatch):
    dist = Distributors(monkeypatch)
    push, store, upload, _ = make(tmp_path)
    push.start()
    token = store.load().token
    push.new_endpoint(token, ENDPOINT)
    push.set_choice(AUTOMATIC)
    push.forget()
    assert dist.calls[-1] == ("unregister", KDE, token)
    assert upload.urls == [ENDPOINT, ""]
    assert store.load() == push_config.PushConfig()
    push.message(token)
    assert push._bus.callback is None
