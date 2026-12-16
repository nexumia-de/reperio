---
type: Design
title: Reperio visual design
description: Reperio's accent colour, its contrast, and the window of the skeleton; the rest follows the toolkit's design guideline.
tags: [design, accent, ui]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# Accent colour

Reperio sets one accent in `reperio/style.css` and nothing else of the
palette ([decision](../../phosh-toolkit/docs/decisions/app-accent-colours.md),
[guideline](../../phosh-toolkit/docs/design.md)):

| Variable | Value | Why |
|---|---|---|
| `--accent-bg-color` | `#9141ac` (GNOME purple 3) | A colour that is not blue, green or red: blue is the system default, red reads as an error, and purple is distinct from Ephyra's `#00a4dc`. The other apps' accents were not all visible when it was picked; change it if one collides. |
| `--accent-fg-color` | `#ffffff` | Contrast 5.9:1 on the accent, above the 4.5:1 required. |

`style.css` also defines `accent_bg_color` and `accent_fg_color` with
`@define-color` because libadwaita 1.5 hosts (Ubuntu 24.04) do not parse
the CSS variables; they matter only for host screenshots.

# Window

An `AdwApplicationWindow` with one `AdwNavigationView`. Minimum size
360×294, default 360×720. Checked at 360×720 and 1000×700 with
`scripts/screenshot.sh`.

# Setup

- **Welcome** (`ui/welcome.py`): status page "Find This Phone"; bottom
  bar with the pill **Create Free Account** (suggested-action, caption
  "on server.fmd-foss.org, run by the FMD team") and the flat **Use
  Own Server** ([decision](decisions/hosted-server-suggested.md)).
- **Account** (`ui/account_page.py`), pushed: linked toggle **New
  Account** / **Existing Account**; for the free account a group with
  the host, the policy summary and a **Usage Policy** link row; for an
  own server a **Server Address** row and, when creating, **Registration
  Token (If Required)**. The action button sits in the bottom bar.
  Errors show in a wrapping caption under the form with the row marked
  `error` (phosh-toolkit's `FormMessage` is not in toolkit v0.9.1).
- **Ready** (`ui/ready.py`): account and host, **Push** (combo row:
  Automatic, each UnifiedPush distributor, Off; the subtitle says what
  is used now, [wake-up](linux-mapping.md#push-setting)), **Log Out**. Log out
  forgets the keys and the saved account; the account stays on the
  server.

# Service mode

`reperio --service` calls `Gio.Application.hold()` and shows no window,
so the device loop can run in the background later. Starting the app
again activates the running instance and opens the window.
