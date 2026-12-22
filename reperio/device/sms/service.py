"""SMS commands as one thing to start and stop: the modem, who may send,
what already ran and the transport between them. For the main loop."""
from reperio.device.sms import handled
from reperio.device.sms.access import Access
from reperio.device.sms.transport import SmsTransport
from reperio.platform.sms_modem import SmsModem


class SmsCommands:
    def __init__(self, commands, config, changed=None, modem_cls=SmsModem,
                 handled_store=None):
        """`config` is a reperio.setup.sms_config.SmsConfig, `changed()`
        is called when `modem_present` changed."""
        self._access = Access(config.numbers, config.password)
        self._modem = modem_cls(self._received, changed)
        self._transport = SmsTransport(
            commands, self._access,
            handled.Handled(handled_store or handled.store()),
            self._modem.send)

    @property
    def modem_present(self):
        """Whether the phone has a modem for SMS; None: not known yet."""
        return self._modem.present

    def start(self):
        self._transport.start()
        self._modem.start()

    def stop(self):
        """For good."""
        self._modem.stop()
        self._transport.stop()

    def update(self, config):
        self._access.update(config.numbers, config.password)

    def _received(self, sms):
        self._transport.received(sms)
