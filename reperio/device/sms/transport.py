"""Runs the commands that come by SMS and answers by SMS
(docs/fmd-commands.md, "Over SMS"). An SMS that does not begin with the
keyword is none of ours: it is not looked at any further, not logged
and never deleted.

Commands run one after the other in a thread of their own, so the main
loop that reads the next SMS from the modem is never held up; a search
for the position goes on beside them (reperio/device/follow_ups.py).

Logs hold command names FMD defines and exception types; never a
number, a text, a password or an answer. No GTK."""
import logging
import queue
import re
import threading
import time

from reperio.device import parser
from reperio.device.commands import FollowUp, TextAnswer
from reperio.device.commands.locate import PROVIDER_LAST
from reperio.device.follow_ups import FollowUps
from reperio.device.sms import replies
from reperio.device.sms.handled import MAX_AGE
from reperio.fmd.items import Location

log = logging.getLogger(__name__)

KEYWORD = "fmd"
_COMMAND = re.compile(rf"\s*{KEYWORD}(?:\s+(.*))?\Z",
                      re.IGNORECASE | re.DOTALL)


def command_line(text):
    """The line after the keyword, `help` for the keyword alone; None
    for an SMS that is not a command."""
    match = _COMMAND.match(text)
    return None if match is None else (match[1] or "").strip() or "help"


class SmsTransport:
    """`commands` is a reperio.device.commands.Registry, `access` an
    access.Access, `handled` a handled.Handled. `send(modem, number,
    text)` blocks and raises OSError when the SMS was not sent; `modem`
    is the one the command came in on."""

    def __init__(self, commands, access, handled, send, clock=time.time):
        self._commands = commands
        self._access = access
        self._handled = handled
        self._send = send
        self._clock = clock
        self._queue = queue.SimpleQueue()
        self._stopped = threading.Event()
        self._sending = threading.Lock()
        self._follow_ups = {}  # number -> FollowUps

    def start(self):
        threading.Thread(target=self._run, name="reperio-sms",
                         daemon=True).start()

    def stop(self):
        """For good; does not wait. A command in progress ends on its
        own, one that waits does not run."""
        self._stopped.set()
        self._queue.put(None)
        for follow_ups in list(self._follow_ups.values()):
            follow_ups.stop()

    def received(self, sms):
        """`sms` is a reperio.platform.sms_reader.Sms. Any thread, does
        not block."""
        if command_line(sms.text) is not None:
            self._queue.put(sms)

    def _run(self):
        while (sms := self._queue.get()) is not None:
            if self._stopped.is_set():
                return
            try:
                self.handle(sms)
            except Exception as error:  # the next SMS still counts
                log.error("an SMS command ended with %s",
                          type(error).__name__)

    # One SMS

    def handle(self, sms):
        if not self._is_new(sms):
            return
        line = command_line(sms.text)
        words = parser.tokenize(line)
        password = (words[0] if words
                    and words[0].lower() not in parser.NAMES else None)
        try:
            # No help-loop guard: no answer begins with the keyword
            # (replies.py), so none comes back as a command, and "lock
            # Please help, ring me" must lock the phone.
            command = parser.parse(line, text_answers=False)
        except parser.ParseError:
            command = None
        grant = self._access.check(sms.number, password)
        if grant is None:
            # No answer: a stranger learns nothing, not even that the
            # phone listens.
            log.warning("refusing an SMS command: the number is not "
                        "allowed and there is no right password")
            return

        def answer(text):
            try:
                self._send(sms.modem, grant.recipient, text)
            except OSError as error:
                log.warning("an answer by SMS was not sent: %s",
                            type(error).__name__)
        if grant.new:
            answer(replies.GRANTED)
        if command is None:
            answer(replies.BAD_OPTIONS)
        elif command.name == "help":
            log.info("answering 'help' by SMS")
            answer(replies.help_text(
                [name for name, (available, _) in
                 self._commands.status().items() if available]))
        else:
            for follow_up in self._execute(command, answer):
                self._follow(command.name, follow_up, sms.modem,
                             grant.recipient)

    def _is_new(self, sms):
        now = self._clock()
        if sms.time is None:
            # Without a time nobody can say whether it ran before.
            return sms.live
        if sms.time < now - MAX_AGE:
            log.warning("dropping an SMS command: older than a day")
            return False
        return self._handled.add(sms.number, sms.time, now)

    def _execute(self, command, answer):
        """Runs it and answers; the FollowUps among its answers."""
        name = command.name
        handler = self._commands.get(name)
        available, reason = (handler.available() if handler is not None
                             else (False, "not supported on this device"))
        if not available:
            log.warning("dropping SMS command '%s': %s", name, reason)
            answer(replies.unavailable(name))
            return []
        log.info("running SMS command '%s'", name)
        try:
            results = list(handler.run(command.args) or ())
        except Exception as error:
            log.error("command '%s' failed: %s", name, type(error).__name__)
            answer(replies.NO_LAST_POSITION if name == "locate"
                   else replies.failed(name))
            return []
        if not results:
            answer(replies.done(name, command.args))
        follow_ups = [r for r in results if isinstance(r, FollowUp)]
        for result in results:
            if result not in follow_ups:
                answer(_text(name, result))
        return follow_ups

    def _follow(self, name, follow_up, modem, recipient):
        """One search per number: the same command again replaces the
        one still running, another number's goes on."""
        runner = self._follow_ups.setdefault(
            recipient, FollowUps(self._sending, self._send_all))
        if self._stopped.is_set():
            return
        runner.start(name, _BySms(name, follow_up, modem, recipient))

    def _send_all(self, messages):
        for modem, recipient, text in messages:
            self._send(modem, recipient, text)


class _BySms(FollowUp):
    """`inner` with its answers as SMS: few of them, and one that says
    so when it found nothing."""

    def __init__(self, name, inner, modem, recipient):
        self._name = name
        self._inner = inner
        self._to = (modem, recipient)

    def run(self, post):
        try:
            self._inner.run(
                lambda answer: post((*self._to, _text(self._name, answer))),
                few=True)
        except Exception:
            post((*self._to, replies.NO_POSITION))
            raise

    def stop(self):
        self._inner.stop()


def _text(name, answer):
    if isinstance(answer, TextAnswer):
        return replies.text(name, answer)
    if not isinstance(answer, Location):
        raise TypeError("an SMS cannot carry this answer")
    return replies.location(answer, answer.provider == PROVIDER_LAST)
