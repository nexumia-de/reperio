---
type: Reference
title: FMD project
description: The upstream FMD project - Android app, Go server with React web interface, protocol paper, website - with repositories, licences and the commits this bundle was written from.
resource: https://fmd-foss.org
tags: [fmd, upstream, licence]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
sources:
  - id: android
    resource: https://gitlab.com/fmd-foss/fmd-android/-/tree/39b8e0034484075c11c12914b22c4815152b269e
  - id: server
    resource: https://gitlab.com/fmd-foss/fmd-server/-/tree/294e4953b96835f48092fd0a717b4199fcced07a
  - id: protocol
    resource: https://gitlab.com/fmd-foss/server-protocol/-/tree/c895a3a8efdf402527a84000580afddf81917d78
  - id: website
    resource: https://gitlab.com/fmd-foss/website/-/tree/161a7ff8c620711c2aef8eff4e270603a9a6e31a
---

# Summary

FMD ("Find My Device", formerly by Nulide) lives in the GitLab group
`fmd-foss`. All parts are GPL-3.0 (the API description and the protocol
paper say GPL-3.0-or-later)[^server][^protocol].

# Repositories

| Repository | What | Language | Read at |
|---|---|---|---|
| `fmd-foss/fmd-android`[^android] | the device client, package `de.nulide.findmydevice` | Kotlin, Java | `39b8e003` (2026-11-15) |
| `fmd-foss/fmd-server`[^server] | backend (REST API, SQLite via GORM) and web interface | Go, React | `294e4953` (2026-10-30), README names 0.17.1 |
| `fmd-foss/server-protocol`[^protocol] | the protocol paper (LaTeX, PDF) | - | `c895a3a8` (2026-09-05), protocol 2.0 |
| `fmd-foss/website`[^website] | user documentation, hosted-server policy | Docusaurus | `161a7ff8` (2026-11-14) |

# Where to look upstream

| Question | File |
|---|---|
| REST API v2 | `fmd-server/backend/openapi-v2.yaml`, handlers in `backend/apiv2.go` |
| Old API v1 | `fmd-server/backend/apiv1.go` |
| Sessions, lockout | `fmd-server/user/access.go` |
| Storing, pruning, push | `fmd-server/user/user_repository.go` |
| Server options | `fmd-server/config.example.yml` |
| Key schedule in code | `fmd-android/.../crypto/CryptoV2.kt`, `LongTermKeys.kt` |
| AES and Argon2 parameters | `fmd-android/.../utils/CypherUtils.java` |
| API client | `fmd-android/.../net/FmdServerApiV2Repository.kt` |
| Commands | `fmd-android/.../commands/*.kt` |
| Transports | `fmd-android/.../transports/*.kt` |
| Push | `fmd-android/.../services/UnifiedPushService.kt` |
| Location JSON | `fmd-android/.../data/FmdLocation.kt` |

`...` is `app/src/main/java/de/nulide/findmydevice`.

# Versions

| Protocol | REST API | FMD Server | Note |
|---|---|---|---|
| 0.x (about 2021) | v1 | 0.x | never specified, broken against an active attacker |
| 2.0 (2026-09-05) | v2 | 0.17.0, 1.x | current; 1.0 was skipped to match the API number |

From the protocol paper's version history[^protocol]. FMD Android asks
for server 0.9.0 or newer and sends `User-Agent: fmd-android/<version>`;
the server does not check the user agent[^android][^server].

# Community clients

The website lists unofficial clients that talk to FMD Server
(`fmd-js-api`, `findmydevice_python`, `fmd_api`,
`home-assistant-fmd`) and two alternative servers[^website]. Third-party
clients are therefore known and tolerated upstream; they are "not
audited by the FMD maintainers". None of them was read for this bundle.

# Contact

Matrix space `#fmd:matrix.org`; issues on GitLab[^android].

[^android]: fmd-android at the commit above.
[^server]: fmd-server at the commit above: `LICENSE`, `README.md`, `backend/openapi-v2.yaml`.
[^protocol]: server-protocol at the commit above: `README.md`, `main.tex` appendix A.
[^website]: website at the commit above: `docs/03-fmd-server/04-community.md`.
