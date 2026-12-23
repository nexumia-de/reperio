"""Commands by SMS for the client (reperio/client.py): the saved setting
and, while it is on, the running SmsCommands. Needs no account and no
keyring. For the main loop. No GTK."""
import logging

from reperio.device.sms.service import SmsCommands
from reperio.setup import sms_config

log = logging.getLogger(__name__)


class SmsRunner:
    def __init__(self, commands, changed, store=None, sms_cls=SmsCommands):
        """`commands()` answers the command registry, `changed()` is
        called when `modem_present` changed."""
        self._commands = commands
        self._changed = changed
        self._store = store
        self._sms_cls = sms_cls
        self._config = None
        self._running = None

    def _file(self):
        if self._store is None:
            self._store = sms_config.store()
        return self._store

    @property
    def config(self):
        """The setting; replaced, never changed in place."""
        if self._config is None:
            self._config = sms_config.load(self._file())
        return self._config

    def save(self, config):
        """Save and apply; False (and a log line) when it cannot be
        saved: then nothing changes."""
        try:
            self._file().save(config)
        except OSError as error:
            log.warning("the SMS setting could not be saved: %s",
                        type(error).__name__)
            return False
        self._config = config
        self.apply()
        return True

    def apply(self):
        """Run what the setting says (idempotent)."""
        config = self.config
        if self._running is not None and config.enabled:
            self._running.update(config)
        elif self._running is not None:
            running, self._running = self._running, None
            running.stop()
        elif config.enabled:
            self._running = self._sms_cls(self._commands(), config,
                                          self._changed)
            self._running.start()

    @property
    def active(self):
        """Whether it runs and somebody may send a command."""
        return self._running is not None and self.config.usable

    @property
    def modem_present(self):
        """Whether there is a modem for SMS; None: not known, also while
        SMS commands are off."""
        return (self._running.modem_present if self._running is not None
                else None)

    @property
    def reachable(self):
        """Whether a command by SMS reaches this phone; None: not known
        yet."""
        return self.modem_present if self.active else False
