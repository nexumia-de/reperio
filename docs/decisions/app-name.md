---
type: Decision Record
title: Code name Reperio, visible name Find My Device
description: The repository and app id use the code name Reperio (de.nexumia.Reperio); users see "Find My Device".
tags: [decision, naming, metadata]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# Status

Accepted (2026-12-15) by the owner in the session that started the app:
"Reperio, Find My Device".

# Context

A new app needs a code name and a visible name
([toolkit decision](../../../phosh-toolkit/docs/decisions/app-names.md)).
The agent suggested Reperio, Indago, Custos and Repertus with the
visible names Find My Device, Locate Device, Device Finder and Find My
Phone. A search of the Flathub organisation on GitHub found no
repository with any of the four code names (2026-12-15).

# Decision

- Code name **Reperio** (Latin "I find"): repository
  `nexumia-de/reperio`, app id `de.nexumia.Reperio`.
- Visible name **Find My Device**.

# Consequences

- "Find My Device" is also the former name of Google's service (now
  Find Hub) and close to "FMD"; the description must say that the app
  is independent of both and works with FMD Server.
- The visible name can change later without migration.
