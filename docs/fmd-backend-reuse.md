---
type: Analysis
title: Using the FMD backend
description: Reperio can use FMD Server unchanged as its backend, self-hosted or the hosted instances - what a third-party device client must do, the hosted instances' rules, the licence situation and the risks.
tags: [fmd, backend, licence, hosting, decision-input]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
sources:
  - id: hosted
    resource: https://gitlab.com/fmd-foss/website/-/blob/161a7ff8c620711c2aef8eff4e270603a9a6e31a/docs/03-fmd-server/10-hosted-server.md
  - id: community
    resource: https://gitlab.com/fmd-foss/website/-/blob/161a7ff8c620711c2aef8eff4e270603a9a6e31a/docs/03-fmd-server/04-community.md
  - id: openapi
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/backend/openapi-v2.yaml
  - id: serverreadme
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/README.md
---

# Answer

**Yes.** FMD Server is "just a backend with a database and a REST
API"; it cannot tell FMD Android from another client, checks no user
agent and no app signature, and its API is published as OpenAPI with
the protocol as a paper[^openapi]. A Phosh device client that follows
[the protocol](fmd-server-protocol.md) and [the API](fmd-server-api.md)
appears in the stock web interface like an Android phone: map,
locate and ring buttons work without any change on the server.
Upstream lists third-party clients on its website[^community].

Not tried yet: this is from reading the sources, not from a run.

# What Reperio gets for free

- Accounts, sessions, lockout, storage with pruning.
- The web interface, reachable from any browser when the phone is
  gone. This is the hard part of a find-my-device product and the main
  reason not to build an own server.
- End-to-end encryption designed and documented by someone else.
- Self-hosting: one Go binary or a container image
  (`registry.gitlab.com/fmd-foss/fmd-server`)[^serverreadme].

# What Reperio must do itself

| Need | Note |
|---|---|
| Protocol v2 crypto | Argon2id, HKDF-SHA256, AES-256-GCM ([dependencies](dependencies.md)) |
| Device loop | download, check, decrypt, run, delete, answer ([API flows](fmd-server-api.md#flows)) |
| Wake-up | a push URL the server can POST to, or polling ([Linux mapping](linux-mapping.md#wake-up)) |
| Commands | only those Linux can run; the web interface still shows buttons for the others |
| Answers | locations in FMD's JSON ([format](fmd-commands.md#location-plaintext-of-a-location-item)) |

# Limits of compatibility

- The web interface offers every Android command. For one Reperio does
  not support (`delete`, `camera` at first) nothing happens and the
  user gets no error, because the server has no channel for text
  answers yet. Reperio must say in its own window what it supports.
- One device per account ([overview](overview.md#two-roles)).
- Upstream may change the API; protocol versions are explicit
  (`protoVersion`), and `GET /version` lets Reperio refuse a server
  it does not know.

# Hosted instances

The FMD team runs `server.fmd-foss.org` and
`server-edge.fmd-foss.org`, "publicly accessible and free to
use"[^hosted]. Their policy:

- **Ethical use**: only devices you are the primary user of, or with
  that person's explicit permission.
- **Fair use**: only for locating and controlling your device; several
  accounts are welcome; excessive use may be blocked.
- **Retention**: 300 locations and 10 pictures per account. Data of
  accounts without activity for one year may be deleted, the account
  after two years. Every authenticated request counts as activity.
- The hosted instances are still 0.x; the move to 1.x is announced for
  early 2027, with shorter retention.

The policy does not mention third-party clients, neither allowing nor
forbidding them. Both hosted instances answered `0.17.1` on
`/api/v2/version` on 2026-12-15, so they serve API v2.

# Decided

[Decision](decisions/scope-and-backend.md), changed by
[suggest the hosted server](decisions/hosted-server-suggested.md).

1. Develop and test against a **self-hosted** FMD Server (container on
   the development machine and in CI); never run tests against the
   hosted instances.
2. The welcome page suggests a free account on `server.fmd-foss.org`,
   which Reperio registers itself (both hosted instances have an empty
   registration token); "Use Own Server" takes any other address.
3. Send `User-Agent: reperio/<version>` so a server operator can tell
   the client apart. Telling the FMD team about the client and asking
   to be listed under community clients is polite once it works.

# Licence

FMD Android and FMD Server are GPL-3.0; the API description and the
protocol paper say GPL-3.0-or-later[^openapi].

- Talking to the server over HTTP does not make Reperio a derived work
  of it; any licence would do for a clean implementation.
- Reperio is written from the protocol and the behaviour, **without
  copying upstream code or texts**. If code, strings or icons are ever
  taken over, Reperio must be GPL-3.0-or-later-compatible and name the
  holders in `REUSE.toml`.
- Reperio is **GPL-3.0-or-later**
  ([decision](decisions/scope-and-backend.md)), the same as upstream
  and phosh-toolkit. It keeps the option of reusing upstream material
  and of giving code back.
- The name: "FMD" and its logo belong to upstream. The description may
  say "works with FMD Server"; the app must not look official
  ([name decision](decisions/app-name.md)).

# Risks

| Risk | Handling |
|---|---|
| A crypto mistake locks the user out or leaks | test vectors made with FMD Android's code paths; round trip against the real web interface before any release |
| A phone that sleeps never sees the command | [wake-up](linux-mapping.md#wake-up); say it in the app |
| Hosted instance blocks or changes | "Use Own Server" stays on the welcome page; drop the suggestion |
| False safety: the user believes the phone can be found, but the service stopped | a self-check ("last contact", "push works") like FMD's connectivity check, and a notification when it fails |

[^hosted]: Hosted FMD Server policy page.
[^community]: Community page: packages, servers, clients.
[^openapi]: `openapi-v2.yaml` header: description, licence.
[^serverreadme]: FMD Server README.
