"""Commands by SMS, `fmd [<password>] <command>`, from allowed numbers
(docs/fmd-commands.md, "Over SMS"): `transport.py` runs them,
`access.py` says who may, `handled.py` remembers what already ran,
`replies.py` has the answers, `service.py` joins them with the phone's
modem (reperio/platform/sms_modem.py). No GTK."""
