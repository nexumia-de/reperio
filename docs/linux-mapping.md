---
type: Analysis
title: FMD features on Phosh and Linux
description: For each FMD command and for wake-up, background running and SMS - the Linux or Phosh mechanism that could provide it, the sandbox permission it needs and whether it is verified. Nothing here was tried on the phone yet.
tags: [linux, phosh, flatpak, commands, push, background]
status: draft
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
sources:
  - id: push
    resource: https://gitlab.com/fmd-foss/website/-/blob/161a7ff8c620711c2aef8eff4e270603a9a6e31a/docs/02-fmd-android/15-push.md
  - id: userrepo
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/user/user_repository.go
  - id: toolkit-location
    resource: ../../phosh-toolkit/lib/phosh_toolkit/location.py
---

# Summary

FMD Android leans on Android services (device admin, foreground
services, UnifiedPush distributors, SMS receiver). Each needs a
counterpart on the phone ([device](../../phosh-toolkit/docs/device.md):
Fairphone 6, Phosh on postmarketOS). The tables give the **planned**
mechanism. Everything marked "assumed" comes from general knowledge of
the Linux desktop stack, not from a test; verify on the phone before
building on it and replace the mark with the finding. The checks are
done by an agent session with access to the phone, as for the
[device facts](../../phosh-toolkit/docs/device.md).

# Commands

| Command | Mechanism on Phosh | Flatpak permission | State |
|---|---|---|---|
| `locate` | GeoClue through the XDG location portal (`phosh_toolkit.location`)[^toolkit-location], started on the main loop with no parent window (`reperio/platform/location.py`); best fix within 90 s, earlier at 30 m or the `acc=` value; provider `geoclue` | none through the portal | built; the portal (version 1) is on the phone (2026-12-16); a fix without a window after the grant by **Test** is to be confirmed on the phone |
| `locate last` | last fix kept by the service (memory only), provider `geoclue (last)`; also the answer when no new fix comes | none | built |
| `locate cell` | cell id from ModemManager, lookup at a geolocation service | system bus: ModemManager | assumed |
| `ring` | feedbackd `TriggerFeedback` with event `alarm-clock-elapsed` (PipeWire role Alarm) and the hint `important` | `--talk-name=org.sigxcpu.Feedback` | built. feedbackd 0.8.11 honours `important` only for app ids in the setting `org.sigxcpu.feedbackd allow-important`; otherwise the global profile (`quiet` on the phone) wins and it only vibrates (`fbd-feedback-manager.c` `fbd_feedback_manager_get_effective_level` at v0.8.11). While it rings, `reperio/platform/volume.py` unmutes the default output and sets it and the alarm role sink (`input.loopback.sink.role.alarm`) to 100 % with `pactl` (`--socket=pulseaudio`), and restores both afterwards unless the user changed them, like the phone's alarm helper. Checked on the phone: 47 % → 100 % → 47 % |
| `lock` | `org.gnome.ScreenSaver.Lock` on the session bus | `--talk-name=org.gnome.ScreenSaver` | built; Phosh owns `org.gnome.ScreenSaver` (checked 2026-12-16) |
| `lock <msg>` | no known way to put a text on Phosh's lock screen | - | not available; a notification could carry the text |
| `stats` | NetworkManager over D-Bus: addresses, Wi-Fi scan | system bus: NetworkManager | assumed |
| `bluetooth`, `gps`, `nodisturb`, `ringermode` | BlueZ / rfkill, GeoClue or location setting, Phosh/feedbackd profile | system and session bus | assumed, later |
| `bluetoothscan` | BlueZ discovery | system bus: BlueZ | assumed, later |
| `flash` | torch through the LED class device, as Phosh's quick setting does | system bus or sysfs | assumed, later |
| `camera` | camera portal or libcamera through PipeWire | camera portal asks the user | hard without a person tapping "allow"; later |
| `delete` | see below | - | not planned |

## Locate without a window

The location portal ties a session to an application and normally to a
parent window for the permission dialog. A device client must get a fix
while no window is open and the screen is locked. To verify: whether a
background process can start a portal location session after the
permission was granted once; if not, talk to GeoClue directly
(`org.freedesktop.GeoClue2` on the system bus, needs
`--system-talk-name` and an entry in GeoClue's application list).
Mirage simulates locations and Vestigia records them; check their docs
for what they found about GeoClue on this phone before testing again.

## Delete

A remote factory reset needs root and a recovery path. postmarketOS has
no device-admin interface an app could call. A wrong implementation
destroys data by mistake or gives a false sense of safety. Out of scope
until there is a system service for it. Full-disk encryption plus
`lock` is the answer Reperio gives instead; say so in the app.

# Wake-up

The server wakes the device by an HTTP POST to the account's push URL
([API](fmd-server-api.md#push-wake-up)); FMD Android gets that URL from
a UnifiedPush distributor app[^push]. Options on Linux:

| Option | How | For | Against |
|---|---|---|---|
| A. UnifiedPush over D-Bus | register with a Linux distributor through the UnifiedPush D-Bus interface, upload the endpoint it gives | the standard; one connection shared by all apps | needs a distributor installed on the phone; the only Linux distributor on unifiedpush.org's list is KUnifiedPush, a KDE service (2026-12-15); whether postmarketOS packages it is not checked |
| B. Own ntfy subscription | Reperio makes a random topic on an ntfy server, uploads `https://<ntfy>/<topic>` as push URL and keeps a subscription open itself | no extra app | own long-lived connection; the server rewrites `/UP?` to `/message?` in the URL[^userrepo], so the URL form must be tested against ntfy |
| C. Polling | `GET /data/command` every few minutes | always works, also keeps the account "active" on hosted servers | slow, costs battery and server load |

Plan: C first (simple, shows the whole chain works), then **option B
with ntfy**. [Nuntius](https://github.com/nexumia-de/nuntius), the
owner's ntfy app, already subscribes to an ntfy server (default
`ntfy.sh`) on the phone; Reperio subscribes to its own random topic on
an ntfy server the same way and uploads that topic's address as push
URL. Nuntius' subscription code is not copied: when Reperio needs it,
it moves into `phosh_toolkit` and both apps use it
([shared code](../../phosh-toolkit/docs/decisions/code-reuse.md)).
The ntfy server is a setting with `ntfy.sh` as default. Polling stays as the safety net because the
server sends each push once with a 10 s timeout.

## Suspend

A phone in suspend holds no connection and runs no timer. On the
owner's Fairphone 6 idle suspend is off (2026-12-16), so polling every
5 minutes reaches it whenever it has a network. Android wakes
for push through the modem; whether the Fairphone under postmarketOS
suspends at all, and whether network traffic wakes it, is **not
known** here. This decides how useful options A to C are and must be
measured first. An SMS wakes the modem and through it the phone, which
makes the SMS transport the most reliable channel for a sleeping phone.

# Background running

The device client must run from login without a window.

- The XDG Background portal is **not offered under Phosh**: the phone
  (2026-12-16, xdg-desktop-portal 1.22.1, xdg-desktop-portal-phosh
  0.58.0) has no `org.freedesktop.portal.Background`, the portals
  config sets `Background=none`. Reperio therefore writes its own XDG
  autostart entry `~/.config/autostart/<app id>.desktop`
  (`reperio/setup/autostart.py`, `--filesystem=xdg-config/autostart:create`)
  when an account is set up and removes it at log out.
- One process: the GTK application with `Gio.Application.hold()`,
  started with `--service` by the autostart entry (no window); the
  window is opened on demand and closing it does not stop the client.
  No separate daemon binary.
- A stop of the service (crash, update, user closed it) must be visible:
  the window shows "last contact", and the server-side "last seen" tells
  the owner in the web interface.

# SMS transport

ModemManager delivers and sends SMS over the system bus
(`org.freedesktop.ModemManager1`, Messaging interface). On Phosh the
messaging app also reads them; Reperio would only react to texts that
start with the keyword and must not delete others. Needs
`--system-talk-name=org.freedesktop.ModemManager1`. Access rules as in
FMD: allowlist and password with a temporary allowlist
([commands](fmd-commands.md#transports)). All assumed. Built early, right after the server route
([roadmap](roadmap.md)).

# Controller

Nothing special: HTTP, the crypto, a libshumate map
(`flatpak/libshumate.yml` from the toolkit). Works on any GNOME
desktop too.

[^push]: FMD Android push page: distributor apps, "push is only a wake-up".
[^userrepo]: `PushUser` in `user_repository.go`.
[^toolkit-location]: `phosh_toolkit.location`: portal session with a parent window.
