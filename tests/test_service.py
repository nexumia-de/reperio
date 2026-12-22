"""device/service: one check runs the loop, records contact and keeps
and deletes server messages."""
from reperio.device import service as service_module
from reperio.device.commands import Registry
from reperio.device.service import Service
from reperio.device.wakeup import CheckFailed
from reperio.fmd.errors import NetworkError


class Api:
    def __init__(self, messages=()):
        self.messages = list(messages)
        self.deleted = []

    def get_messages(self, token):
        return list(self.messages)

    def delete_message(self, token, uuid):
        self.deleted.append(uuid)


class Account:
    def __init__(self, api):
        self.api = api

    def call(self, request, *args):
        return request("token", *args)


class Loop:
    def __init__(self, fail=False):
        self.fail = fail
        self.runs = 0
        self.stopped = False

    def stop(self):
        self.stopped = True

    def check_now(self):
        self.runs += 1
        if self.fail:
            raise CheckFailed()


def make(api=None, loop=None):
    changes = []
    service = Service(Account(api or Api()), Registry(), state=None,
                      notify=lambda: changes.append(1), clock=lambda: 1000)
    service.loop = loop or Loop()
    return service, changes


def test_check_records_contact_and_messages():
    api = Api([{"uuid": "u1", "unixMillis": 5, "code": 2,
                "text": "Account locked"}])
    service, changes = make(api)
    service.check_now()
    assert service.last_contact == 1000 and service.problem == ""
    assert service.messages == [(5, 2, "Account locked")]
    assert api.deleted == ["u1"] and changes


def test_failed_check_shows_a_problem_and_raises_for_the_poller():
    service, _ = make(loop=Loop(fail=True))
    service.check_now()
    assert service.problem and service.last_contact is None
    try:
        service._check()
    except CheckFailed:
        pass
    else:
        raise AssertionError("CheckFailed expected")


def test_message_errors_do_not_fail_the_check():
    class Broken(Api):
        def get_messages(self, token):
            raise NetworkError()
    service, _ = make(Broken())
    service.check_now()
    assert service.last_contact == 1000


def test_start_and_stop(monkeypatch):
    service, _ = make()
    monkeypatch.setattr(service_module, "INTERVAL", 1)
    service.start()
    assert service.running
    service.stop()
    assert not service.running and service.loop.stopped


def test_wake_checks_in_a_thread_and_once_more_when_woken_meanwhile():
    import threading
    started, release = threading.Event(), threading.Event()

    class SlowLoop(Loop):
        def check_now(self):
            super().check_now()
            if self.runs == 1:
                started.set()
                release.wait(5)

    loop = SlowLoop()
    service, _ = make(loop=loop)
    after = []
    service.after_check = lambda: after.append(1)
    service.wake()
    assert started.wait(5)
    service.wake()
    service.wake()
    release.set()
    for _ in range(500):
        if loop.runs == 2 and not service._wake_running:
            break
        threading.Event().wait(0.01)
    assert loop.runs == 2 and len(after) == 2
