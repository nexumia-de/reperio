---
type: Reference
title: Network hosts
description: Hosts Reperio contacts at run time and hosts the development environment needs; which were blocked for the agent.
tags: [network, hosts]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# At run time

| Host | For |
|---|---|
| the user's FMD Server | everything; `server.fmd-foss.org` when the user takes the suggested free account |
| `fmd-foss.org` | only in the browser: the hosted server's usage policy, linked from the setup page |
| none for push | the distributor (e.g. KUnifiedPush) holds the push server connection; FMD Server posts to the endpoint's host ([Linux mapping](linux-mapping.md#wake-up)) |
| a geolocation service | only for `locate cell`, if implemented |

Reperio has no host of its own; it suggests the FMD team's server
([decision](decisions/hosted-server-suggested.md)).

# For development

Read from GitLab without problems: `gitlab.com` (FMD sources).

Needed by the cloud agent; blocked at first, allowed by the owner in
the Default environment on 2026-12-15:

```
fmd-foss.org
server.fmd-foss.org
server-edge.fmd-foss.org
api.beacondb.net
unifiedpush.org
ntfy.sh
```

The Flatpak build of `cryptography` ([build from source](dependencies.md#built-from-source))
downloads the sdists from `files.pythonhosted.org` and the Rust crates
from `static.crates.io`; GitHub-hosted CI runners reach both. The cloud
agent reached `static.crates.io` and `raw.githubusercontent.com` (for the
generator) on 2026-12-15; `dl.flathub.org` is blocked there.

To make the [crypto test vectors](crypto-test-vectors.md) again
(reachable from the cloud agent on 2026-12-15 without a change):

```
gitlab.com
github.com
release-assets.githubusercontent.com
repo1.maven.org
registry.npmjs.org
```

`gitlab.com` for the FMD sources, the two GitHub hosts for the Kotlin
compiler, `repo1.maven.org` for Bouncy Castle, `registry.npmjs.org`
for `@noble/hashes`. Running the tests needs none of them.

`fmd-foss.org` is the user documentation (its source was read from
GitLab instead). The two server hosts answer which API the hosted
instances serve (read-only version call only; never test against them). `unifiedpush.org` holds the Linux D-Bus
specification needed for the push design. `ntfy.sh` and
`api.beacondb.net` are only needed for manual tests. Tests in CI need
none of them: they use a local FMD Server.

The local server image comes from `registry.gitlab.com` (manifests) and
its layers from `cdn.registry.gitlab-static.net`. GitHub-hosted CI
runners reach both. The cloud agent could read the manifest (digest
lookup) but the layer host was blocked (403, again on 2026-12-23), so the
integration tests cannot run in the agent's environment until
`cdn.registry.gitlab-static.net` is allowed. `scripts/check.sh` lists
them there as not run.
