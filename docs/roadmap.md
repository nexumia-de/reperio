---
type: Roadmap
title: Roadmap
description: Goals of Reperio in the order they give value; work items are GitHub issues.
tags: [planning]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# Goals

1. **Findable phone over FMD Server**: the Phosh phone registers an
   account, receives `locate` and `ring` and answers; the stock FMD
   web interface shows it on the map.
2. **Lock and status**: `lock`, `stats`, and a clear page that says
   which commands this phone can run and why others cannot.
3. **Reliable wake-up**: commands arrive within a minute while the
   phone is awake, and the limits during suspend are known and shown
   (shown since #71; measuring them on the phone is #85).
4. **Controller**: log in to any FMD account from the phone, send
   commands, see locations on a map (finds an Android phone running FMD).

**SMS transport** (commands by SMS from allowed numbers, without a
server) comes early: right after goal 1, because an SMS is the most
reliable way to reach a sleeping phone. It is built, but still needs
an account (#79). Order and scope:
[decision](decisions/scope-and-backend.md).
