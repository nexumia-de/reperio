---
type: Decision Record
title: Suggest the FMD team's hosted server
description: The welcome page suggests a free account on server.fmd-foss.org, which Reperio creates itself; "Use Own Server" stays one tap away. Replaces "suggests none" of the backend decision.
tags: [decision, backend, hosting, setup]
generated: { by: claude-code/2.1.347, at: 2026-12-16T10:30:00Z }
sources:
  - id: hosted
    resource: https://gitlab.com/fmd-foss/website/-/blob/161a7ff8c620711c2aef8eff4e270603a9a6e31a/docs/03-fmd-server/10-hosted-server.md
  - id: infra
    resource: https://gitlab.com/fmd-foss/infra/-/blob/2fa6bfca/30-hosted-fmd-server.yml
---

# Status

Accepted (2026-12-16) by the owner, who asked for it in a session.
Replaces the sentence "The app has no default server and suggests none"
of [scope, licence and backend](scope-and-backend.md); the rest of that
decision stands.

# Context

Users who want the hosted server were told by the FMD team to create
the account in the FMD app. Reperio already implements registration
([account](../architecture.md#secrets)), so it can create the account
itself. The hosted instances are "publicly accessible and free to
use"[^hosted], and both run with an empty registration token[^infra]:
anyone may register.

# Decision

- The welcome page suggests **Create Free Account** on
  `https://server.fmd-foss.org` (the production instance, not the
  edge one) and offers **Use Own Server** below it.
- The free-account page names the host, sums up the usage policy
  (own devices only, 300 locations, 10 pictures, deletion after two
  years without activity) and links it.
- Both pages offer **New Account** and **Existing Account** (log in,
  e.g. to an account made with FMD Android).
- Own servers must use `https://`; a registration token can be entered.
- Tests still never touch the hosted instances.

# Consequences

- The hosted server's operators see Reperio's `User-Agent`; telling
  the FMD team about the client is now due before the first release.
- If the hosted instance changes its rules or blocks third-party
  clients, the suggestion is removed and "Use Own Server" remains.
- The hosted move to 1.x (early 2027) shortens retention; the policy
  summary on the page must follow it.

[^hosted]: Hosted FMD Server policy page.
[^infra]: Ansible playbook of the hosted servers: `fmd_server_registration_token: ""` for edge and production.
