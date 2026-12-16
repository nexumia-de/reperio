"""Wake-up by UnifiedPush through the distributor on the session bus
(docs/linux-mapping.md, "Wake-up", option A; UnifiedPush D-Bus spec
DBUS_0.3.0, https://unifiedpush.org/developers/spec/dbus/).

- connector.py: the D-Bus object the distributor calls.
- distributor.py: finding distributors, Register and Unregister.
- push.py: the Push setting, the registration and the FMD push URL.

Nothing here reads the payload of a push: any message only means
"check now". Endpoints and tokens are capabilities and never logged.
No GTK; Gio only. Self-contained, so it can move into phosh_toolkit
when a second Python app needs UnifiedPush (phosh-toolkit issue)."""
