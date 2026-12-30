---
type: Design
title: Reperio visual design
description: Reperio's accent colour, the setup pages, the main page (headline state, banners, commands), what is new after an update and the preferences; the rest follows the toolkit's design guideline.
tags: [design, accent, ui]
generated: { by: claude-code/2.1.357, at: 2026-12-23T10:20:00Z }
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

- **Welcome** (`ui/welcome.py`), while there is neither an account nor
  anybody who may send commands by SMS: status page "Find This Phone"; the
  header bar shows no title (the status page says it). Bottom bar with
  **Create Free Account** (suggested-action, caption "on
  server.fmd-foss.org, run by the FMD team") and the flat **Use Own
  Server** ([decision](decisions/hosted-server-suggested.md)) and **Use
  SMS Only**, which opens the preferences; as soon as a number or a
  password is set there, the main page replaces this one behind them.
  The main page without an account opens the same page as "Find It on the
  Web", without the SMS button. Plain
  buttons 48 px high, not `pill` ([adaptive rule 10](../../phosh-toolkit/docs/adaptive-libadwaita.md)).
  After a Sign Out that could not remove the keys from a locked keyring,
  a banner "Old keys left in the keyring" with **Remove**
  (`ui/keys_left.py`): it opens the keyring's password prompt, then a
  toast says "Old keys removed" or "The keyring is still locked". The
  main page without an account has the same banner. Its title fits on one
  line at 360 px: in libadwaita 1.5 a banner whose title wraps covers the
  top of the page.
- **Account** (`ui/account_page.py`), pushed: linked toggle **New
  Account** / **Existing Account**; for the free account a group with
  the host, the policy summary and a **Usage Policy** link row; for an
  own server a **Server Address** row and, when creating, **Registration
  Token (If Required)**. The action button (**Create Account** or
  **Sign In**) sits in the bottom bar. Errors show in a wrapping caption
  under the form with the row marked `error` (phosh-toolkit's
  `FormMessage` is not in toolkit v0.9.1); single-sentence messages
  have no trailing period. The free-account form has no address, so
  its messages never ask to check one (`connect.describe(…, hosted=True)`).
  Texts use typographic quotes and en dashes for ranges (“-”, a–z).

# Main page

`ui/ready.py`, shown with an account or while somebody may send commands
by SMS, after the toolkit's
[page composition](../../phosh-toolkit/docs/design.md) rules. Header
"Find My Device"; the main menu has **Preferences** (Ctrl+,), **Report
a Problem…**, **What's New** ([below](#after-an-update)) and **About Find
My Device**. Top to bottom:

1. **Banners** (`AdwBanner`, only for lasting problems): "The keyring
   could not be unlocked" with **Unlock** (opens the keyring's password
   prompt again; when that fails, a toast "The keyring is still
   locked"); "The keyring did not save the account. This phone can be
   found only until the next restart." without a button; "The server
   could not be reached" with **Try Again** (checks at once), and "This
   phone stops being findable after a restart" with **Turn On** (writes
   the autostart entry again; on failure a toast "Could not turn on
   start at login", the reason in the log) when the entry is missing.
2. **Headline** (`ui/hero.py`, shown by the toolkit's
   [`Headline`](../../phosh-toolkit/docs/shared-connection.md#state-headline-headline)):
   icon, `title-1`, one `dim-label` line, style classes only.

   | State | Icon | Heading | Line |
   |---|---|---|---|
   | connected | location, `accent` | This Phone Can Be Found | Last contact just now / 5 minutes ago / at 14:03 / on 16 Dec |
   | starting | location, `dim-label` | Connecting… | – |
   | failing | warning, `warning` | This Phone Cannot Be Found Right Now | Commands arrive once the server can be reached again |
   | keyring locked | warning, `warning` | This Phone Cannot Be Found Right Now | Commands arrive once the keyring is unlocked |
   | failing or locked, SMS works | location, `accent` | This Phone Can Be Found | Commands arrive only by SMS until the server is back / the keyring is unlocked |
   | no account, SMS works | location, `accent` | This Phone Can Be Found | By SMS, also without internet |
   | no account, modem not known yet | location, `dim-label` | Connecting… | – |
   | no account, no modem | warning, `warning` | This Phone Cannot Be Found Right Now | No modem that can send SMS was found |

   SMS works when the setting is on, a number or password is set and
   ModemManager has a modem for SMS (`Client.sms_reachable`). The banners
   stay: the server or the keyring is still a problem.

3. **When It Is Lost**, described "Open the web address on another
   device and sign in with your username and passphrase": `.property`
   rows **Web Address** (activatable, external-link icon, opens the
   server) and **Username** (selectable); **By SMS** says what to send
   when SMS commands are on and somebody may send them. Without an
   account only that row, described "Send a command such as locate, ring
   or lock from another phone. The answer comes by SMS, too."
4. **Remote Commands** (`ui/commands_group.py`): plain action rows in
   task order Locate, Ring, Lock, Flash, Sound Mode, Location
   Services, Bluetooth, Network Status, Bluetooth Scan, each with an
   icon and what it does (the last two "Answers an SMS with …"); Locate,
   Ring and Flash have **Test** (`ui/test_button.py`), which reads
   **Stop** (destructive style) while the test runs and ends it at
   once; Ring's test keeps **Stop** for its 5 seconds. A command that
   cannot run shows a warning icon and "Not available on this
   system"; the technical reason goes to the log only. Ring has an
   info button left of **Test** ("Ringing in Silent Mode",
   `ui/silent_mode.py`): when the app may not ring in silent mode yet,
   the dialog explains it and offers **Allow Ringing**, which adds the
   running app id to feedbackd's important apps and keeps the entries
   there ([Linux mapping](linux-mapping.md#commands), `ring`); when
   already allowed it says so; when the setting cannot be read it
   names the setting and shows the app id to add, never a command that
   overwrites the list. Until allowed, the Test toast points to the
   info button.
5. **On the Web**, only without an account: **Add Account…** opens the
   setup.
6. **Messages From the Server**, only when there are any: the message
   as title, the time as subtitle.

No bottom bar: the page has no frequent action. Sign Out and Delete
Account are in the preferences.

# After an update

The first window after an update that brought a feature shows the toast
"Updated to 0.5" with the button **What's New** for 10 seconds. It opens
the notes of the missed releases, as does **What's New** in the main menu
above About, which lists the last five when none is new. The rules are the
toolkit's (`whats_new`,
[after an update](../../phosh-toolkit/docs/shared-connection.md#after-an-update-whats_new)).
The start at login (`--service`) opens no window and leaves the toast for
the first window opened later.

# Preferences

`ui/preferences.py`, an `AdwPreferencesDialog` with one page:

- **Appearance**: **Style** (`phosh_toolkit.style.style_row`), kept in
  `appearance.json` (`setup/appearance.py`) and applied at start.
- **Instant Commands**: the description states the effect
  (`device/wakeup/unifiedpush/summary.py`), e.g. "Commands arrive at
  once" or "No push service is installed. Commands arrive within 5
  minutes", followed by "While the phone sleeps, commands may not
  arrive until it wakes up" ([why](linux-mapping.md#suspend));
  **Push Service** combo row without subtitle (Automatic,
  each distributor, Off, [push setting](linux-mapping.md#push-setting));
  **Details** expander with `.property` rows Service in Use, Push
  Server, Registration and Starts at Login.
- **SMS Commands** (`ui/sms_group.py`): the description says what it is
  for and that answers may cost money; instead of that, "Add a number or
  set a password, otherwise no command is accepted" or "This phone has
  no modem that can send SMS" when so. **Allow Commands by SMS** (off at
  first) shows the rest: **Password** (its state as subtitle, opens a
  dialog with Save and Remove), one row per allowed number with a remove
  button (acts at once, toast with **Undo**) and **Add Number…**. The
  dialogs (`ui/sms_dialogs.py`) enable their button only for an entry
  that can be used and say below it what is wrong. For a number with a 0
  right after its country code a switch row **Leave Out the 0 After
  +49** shows, on at first, with the number that will be added as
  subtitle (for +36 it is the 06). A saved number that does not work
  because of a 0 there, or has no country code, says so in its row
  instead of "Allowed number".
- **Account**: one row with an avatar icon, the username as title, the
  server as subtitle and a destructive **Sign Out** button, confirmed in
  an `AdwAlertDialog` (signing out cannot be undone here). It says, as
  the question of Delete Account does, that the phone can then no longer
  be found, or only by SMS: SMS commands go on without the account, and
  the main page stays. It forgets
  the keys and the saved account; the account stays on the server.
- **Delete Account**, a group of its own without a title at the end of
  the page, so that the gap keeps it away from Sign Out: one row, "Also
  deletes its data on the server", with a destructive **Delete…**
  button. An `AdwAlertDialog` names the account and the server and asks
  first, since it cannot be undone (`ui/delete_account.py`). It does not
  ask for the passphrase: whoever holds the unlocked phone can already
  end its being found with Sign Out. While the server works the row says
  "Deleting…", both buttons are off and the dialog and the window stay
  open (each request gives up after 30 seconds). Then the welcome
  page (with SMS commands on, the main page) shows with the toast "Account deleted", or a dialog "Account Not
  Deleted" says why and nothing has changed. With a locked keyring that
  dialog asks to unlock it on the main page first.

Without an account only Appearance and SMS Commands show. The words are **Sign In /
Sign Out** everywhere, as in the other apps.

# Screenshots

Every state checked at 360×720, scale 2, in a headless `cage` with
fake data (user "demo-phone"): welcome, both account forms and an
error, main page connected, connecting, failing (banner, unavailable
commands, messages), missing autostart, the preferences with push
working, no push service, push off and push service stopped, the Sign
Out confirmation, Delete Account (question, running, failed, done),
dark style; without an account: welcome, the main page by SMS and
without a modem, adding an account, the preferences. No value collapses to "…".

# Service mode

`reperio --service` calls `Gio.Application.hold()` and shows no window,
so the device loop can run in the background later. Starting the app
again activates the running instance and opens the window.

When the keyring stays locked at login, a notification says "This Phone
Cannot Be Found" / "The keyring could not be unlocked. Open Find My
Device to try again." (`platform/keyring_notice.py`); while SMS commands
are on, its title is "Commands Arrive Only by SMS". It waits until
ModemManager has said whether there is a modem; when one is found or lost
later, the corrected text replaces it. A tap opens the window, which asks
the keyring again.
