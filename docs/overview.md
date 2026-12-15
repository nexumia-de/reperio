---
type: Project
title: Reperio overview
description: Reperio (Find My Device) makes a Phosh phone findable and controllable when lost, using the FMD protocol; it can also act as controller for other FMD devices.
tags: [product, scope]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
sources:
  - id: fmd-readme
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/README.md
  - id: protocol
    resource: https://gitlab.com/fmd-foss/server-protocol/-/blob/c895a3a8efdf402527a84000580afddf81917d78/main.tex
---

# Summary

FMD is an open-source alternative to Google's Find My Device for
Android: the owner sends commands such as `locate`, `ring` or
`lock` to a lost phone by SMS, a messenger or the FMD Server web
interface[^fmd-readme]. Nothing comparable exists for Phosh. Reperio
brings the idea to the Phosh phone and stays wire-compatible with FMD
Server, so the existing server and web interface are the backend
([backend reuse](fmd-backend-reuse.md)).

# Two roles

The FMD protocol knows two kinds of client[^protocol]:

| Role | Does | In FMD |
|---|---|---|
| **Device client** | registers the account, receives commands, uploads locations and pictures | FMD Android |
| **Controller** ("web client") | logs in, sends commands, shows locations and pictures | FMD Server's web interface |

Reperio can be either:

- **Findable phone** (device client): the reason for the app. Runs in
  the background on the Phosh phone. The owner finds it from any
  browser through the FMD web interface.
- **Controller**: a GTK window that logs in to an FMD account and shows
  the device on a map. Useful to find an Android phone that runs FMD,
  or a second Phosh phone, without a browser.

One account has exactly one device client; several devices on one
account are undefined behaviour upstream[^protocol]. A phone that is
both findable and a controller therefore uses two accounts: its own,
and the one of the device it looks for.

# In scope

- Device client for FMD Server API v2 / protocol v2
  ([API](fmd-server-api.md), [protocol](fmd-server-protocol.md)).
- The commands a Linux phone can honestly run
  ([Linux mapping](linux-mapping.md)): locate, ring, lock, stats first.
- A window that shows state (registered, last contact, push working,
  what each command needs) and the setup.

# Out of scope

- The old FMD protocol 0.x / API v1: never specified and broken against
  an active attacker[^protocol]. Accounts that are still on it are
  told to upgrade.
- An own server. FMD Server is the server.
- Factory reset (`delete`) until a safe mechanism exists on
  postmarketOS ([Linux mapping](linux-mapping.md#delete)).
- Tracking of other people. The texts say what the hosted server's
  rules say: only your own devices
  ([backend reuse](fmd-backend-reuse.md#hosted-instances)).

# State

The app skeleton exists (roadmap goal 1, issue #6): package `reperio/`
with empty `fmd/`, `device/` and `ui/`, an Adw application that opens a
"Not Set Up" window and, with `reperio --service`, runs without a window
(`Gio.Application.hold()`), Flatpak manifest, metadata, CI and ruleset
([design](design.md)). The FMD client does not exist yet. Scope, licence
and backend are [decided](decisions/scope-and-backend.md). The rest of
this bundle was written from the upstream sources; nothing in it was
tried against a running server or on the phone yet. Each concept says
what is read from source and what is an assumption.

[^fmd-readme]: FMD Android README.
[^protocol]: FMD Server Protocol paper, sections 1, 4.3 and appendix A.
