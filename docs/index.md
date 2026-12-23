---
okf_version: "0.2"
---

# Reperio knowledge bundle

[Open Knowledge Format](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md)
(OKF v0.2) bundle of Reperio, the Find My Device app for Phosh. One file
per concept. Shared knowledge (device, UI rules, CI) is in
[phosh-toolkit's docs](../../phosh-toolkit/docs/index.md). Change
history: [log.d](log.d/), until 2026-12 [log.md](log.md).

# Product

* [Overview](overview.md) - What Reperio is, its two roles (findable device, controller), what is in and out of scope.
* [Roadmap](roadmap.md) - Goals only; work items are issues.

# FMD (the upstream project)

* [FMD project](fmd-project.md) - The Android app, the server, the protocol paper and the website: repositories, licences, versions read.
* [FMD Server Protocol v2](fmd-server-protocol.md) - Threat model, key schedule, encryption of commands, locations and pictures, exact byte layouts.
* [FMD Server REST API v2](fmd-server-api.md) - Endpoints, JSON bodies, status codes, sessions, limits, server messages, push wake-up.
* [FMD commands and data](fmd-commands.md) - The command language, transport channels, access control and the plaintext formats of locations and pictures.
* [Using the FMD backend](fmd-backend-reuse.md) - Yes, Reperio can use FMD Server unchanged: what that needs, the hosted instances' rules, licence, risks.

# Reperio on Phosh

* [Linux mapping](linux-mapping.md) - Each FMD feature and the Linux/Phosh mechanism that could provide it, SMS next to Chatty, the keyring after boot and Argon2id cost in the sandbox; what is verified and what is not.
* [Design](design.md) - Reperio's accent colour, the window and the setup pages.
* [Architecture](architecture.md) - Proposed processes and modules: background service, protocol core, GTK window.
* [Network hosts](network-hosts.md) - Hosts the app and the development environment need.
* [Dependencies](dependencies.md) - Third-party components with version and licence.
* [Crypto test vectors](crypto-test-vectors.md) - Where the protocol v2 vectors come from, what they prove, how to make them again.

# Decisions

* [Decision records](decisions/index.md)
