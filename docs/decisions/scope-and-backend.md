---
type: Decision Record
title: Scope, licence and backend
description: Reperio is first a findable phone and later a controller, is GPL-3.0-or-later, has no default server (the user enters an FMD Server), wakes up through ntfy after a polling start, and gets the SMS transport early.
tags: [decision, scope, licence, backend, push, sms]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# Status

Accepted (2026-12-15) by the owner, answering the agent's questions in
the session that wrote the bundle (issues #1, #2, #3).

# Context

The first reading of FMD left open what Reperio is, under which licence,
against which server and how the phone is reached
([overview](../overview.md), [backend reuse](../fmd-backend-reuse.md),
[Linux mapping](../linux-mapping.md)).

# Decision

- **Scope**: the findable phone (device client) first, the controller
  afterwards.
- **Licence**: GPL-3.0-or-later.
- **Backend**: FMD Server, unchanged. The app has no default server
  and suggests none; the user enters the address. *Replaced on
  2026-12-16: the app suggests the hosted server
  ([decision](hosted-server-suggested.md)).* Tests use a local
  FMD Server, never the hosted instances.
- **Wake-up**: polling first; then an own topic on an ntfy server
  (default `ntfy.sh`), with the subscription code Nuntius already has,
  shared through phosh-toolkit
  ([options](../linux-mapping.md#wake-up)). *Replaced on 2026-12-16:
  push through the UnifiedPush distributor on the phone
  ([decision](push-through-distributor.md)).*
- **SMS transport**: early, right after locate and ring work over the
  server.
- **Checks on the phone**: by an agent session with access to the
  phone.

# Consequences

- No conversation with the FMD team is needed before a release; a note
  to them once the client works is still polite.
- Upstream code, texts and icons may be reused with attribution, since
  the licences match.
- ModemManager access (system bus) is part of the first Flatpak
  permissions review, not a later one.
