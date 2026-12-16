---
type: Decision Record
title: Push through the UnifiedPush distributor
description: Reperio is woken by UnifiedPush through the distributor already on the phone (KUnifiedPush), with a Push setting (Automatic, each distributor, Off) and polling underneath; no own ntfy subscription. Replaces the ntfy topic of the backend decision.
tags: [decision, push, unifiedpush, wake-up]
generated: { by: claude-code/2.1, at: 2026-12-16T18:00:00Z }
sources:
  - id: dbus-spec
    resource: https://unifiedpush.org/developers/spec/dbus/
  - id: implementations
    resource: https://unifiedpush.org/developers/implementations/
  - id: libunifiedpush
    resource: https://codeberg.org/UnifiedPush/unifiedpush-rs/src/branch/main/libunifiedpush
  - id: fmd-up
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/services/UnifiedPushService.kt
  - id: nuntius
    resource: https://github.com/nexumia-de/nuntius/blob/main/docs/push-notifications.md
---

# Status

Accepted (2026-12-16) by the owner, in the session that built issue #5.
Replaces the wake-up line of [scope, licence and backend](scope-and-backend.md)
(an own topic on an ntfy server).

# Context

The FMD web interface warns "No push URL configured" and commands wait
for the next poll (5 minutes). KUnifiedPush already runs on the phone
for Nuntius, which registers through the UnifiedPush D-Bus interface
the same way FMD Android uses a distributor app[^fmd-up][^nuntius].
An own ntfy subscription per app would be a second long-lived
connection next to the distributor's.

# Decision

- Reperio is a UnifiedPush connector: it registers with a distributor
  on the session bus (spec DBUS_0.3.0, version 1 as fallback)[^dbus-spec],
  uploads the endpoint as FMD push URL, clears it on `Unregistered` and
  checks for commands on any push. The push server is chosen in the
  distributor, not in Reperio.
- Setting **Push** on the state page: **Automatic** (default; a
  distributor if one is on the bus, else polling only), each
  distributor found, **Off**. An **Own ntfy Server** option was
  considered and dropped: push stays centralised in the distributor.
  The labels are shared with Nuntius.
- Polling every 5 minutes stays underneath.
- Own Python code (`reperio/device/wakeup/unifiedpush/`, Gio only), not
  libunifiedpush[^libunifiedpush], the GObject-introspection library
  unifiedpush.org lists for Python[^implementations]: it is 0.1.1
  (April 2026), packaged neither in the GNOME runtime nor in Alpine,
  and would add a Rust build with tokio to the Flatpak; it decrypts
  WebPush payloads, which FMD Server does not encrypt and Reperio never
  reads; and it would own the connector next to `Gio.Application`,
  which already owns the app id. To be looked at again when it is in
  the runtime.
- The code stays in Reperio until a second Python app needs
  UnifiedPush; then it moves into phosh-toolkit (toolkit releases are
  tagged by the owner, so Reperio would otherwise wait).

# Consequences

- No push without a distributor; the state page says so and suggests
  one.
- A distributor that restarts keeps the registration; Reperio
  registers again with the same token when it is back.
- The app can be started by D-Bus activation (service file), the same
  windowless start as the autostart entry.
