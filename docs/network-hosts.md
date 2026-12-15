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
| the user's FMD Server | everything; chosen by the user |
| the user's push server | wake-up, if push is used ([Linux mapping](linux-mapping.md#wake-up)) |
| a geolocation service | only for `locate cell`, if implemented |

Reperio has no host of its own and no default server yet
([backend reuse](fmd-backend-reuse.md#recommendation)).

# For development

Read from GitLab without problems: `gitlab.com` (FMD sources).

Blocked for the cloud agent on 2026-12-15 (proxy 403, each tested with
`curl`):

```
fmd-foss.org
server.fmd-foss.org
api.beacondb.net
unifiedpush.org
ntfy.sh
```

`fmd-foss.org` is the user documentation (its source was read from
GitLab instead). `server.fmd-foss.org` would answer whether the hosted
instance serves API v2. `unifiedpush.org` holds the Linux D-Bus
specification needed for the push design. `ntfy.sh` and
`api.beacondb.net` are only needed for manual tests. Tests in CI need
none of them: they use a local FMD Server.
