---
type: Analysis
title: FMD features on Phosh and Linux
description: For each FMD command and for wake-up, background running, SMS, secrets after boot and Argon2id - the Linux or Phosh mechanism that could provide it, the sandbox permission it needs and what was checked on the phone.
tags: [linux, phosh, flatpak, commands, push, background]
status: draft
generated: { by: claude-code/2.1.345, at: 2026-12-22T12:00:00Z }
sources:
  - id: wake-windows
    resource: https://github.com/nexumia-de/android_translation_layer/blob/phosh/docs/decisions/wake-windows.md
  - id: push
    resource: https://gitlab.com/fmd-foss/website/-/blob/161a7ff8c620711c2aef8eff4e270603a9a6e31a/docs/02-fmd-android/15-push.md
  - id: userrepo
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/user/user_repository.go
  - id: toolkit-location
    resource: ../../phosh-toolkit/lib/phosh_toolkit/location.py
  - id: chatty
    resource: https://gitlab.gnome.org/World/Chatty/-/blob/v0.8.9/src/mm/chatty-mm-account.c
  - id: dbus-spec
    resource: https://unifiedpush.org/developers/spec/dbus/
  - id: sandbox
    resource: https://unifiedpush.org/developers/sandbox_linux/
  - id: fmd-up
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/services/UnifiedPushService.kt
  - id: nm
    resource: https://github.com/NetworkManager/NetworkManager/tree/1.50.0
  - id: bluez
    resource: https://github.com/bluez/bluez/tree/5.79
  - id: libsecret
    resource: https://gitlab.gnome.org/GNOME/libsecret/-/blob/0.21.7/libsecret/secret-backend.c
  - id: gkr-portal
    resource: https://gitlab.gnome.org/GNOME/gnome-keyring/-/blob/51.1/daemon/dbus/gkd-secret-portal.c
  - id: xdp-secret
    resource: https://github.com/flatpak/xdg-desktop-portal/blob/1.21.1/src/secret.c
  - id: phosh-portals
    resource: https://gitlab.gnome.org/World/Phosh/phosh/-/blob/v0.58.0/data/phosh-portals.conf
  - id: phone
    resource: "on the phone 2026-12-16, read-only: busctl introspect, /usr/share/dbus-1/system.d/org.freedesktop.ModemManager1.conf, /usr/share/polkit-1/, /usr/lib/pam.d/, /etc/phrog/greetd-config.toml, journalctl -b"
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
| `locate` | GeoClue through the XDG location portal (`phosh_toolkit.location`)[^toolkit-location], started on the main loop with no parent window (`reperio/platform/location.py`); the first fix at once, then better ones for up to 5 minutes ([below](#quick-fix-first)); provider `geoclue` | none through the portal | built; the portal (version 1) is on the phone (2026-12-16); a fix without a window after the grant by **Test** is to be confirmed on the phone |
| `locate last` | last fix kept by the service (memory only), provider `geoclue (last)`; also posted when no new fix came within 90 s | none | built |
| `locate cell` | GeoClue's own `3g` source (cell from ModemManager, looked up at its geolocation service) is on in the phone's `/etc/geoclue/geoclue.conf` (2026-12-16), so `locate` already uses cells; no separate lookup | none | covered by `locate` |
| `ring` | feedbackd `TriggerFeedback` with event `alarm-clock-elapsed` (PipeWire role Alarm) and the hint `important` | `--talk-name=org.sigxcpu.Feedback` | built. feedbackd 0.8.11 honours `important` only for app ids in the setting `org.sigxcpu.feedbackd allow-important`; otherwise the global profile (`quiet` on the phone) wins and it only vibrates (`fbd-feedback-manager.c` `fbd_feedback_manager_get_effective_level` at v0.8.11). **Allow Ringing** on the main page adds the running app id to that list (`reperio/platform/important_apps.py`): it reads the list from the user's dconf database (`~/.config/dconf/user`, a GVDB file, `reperio/platform/gvdb.py`, `--filesystem=xdg-config/dconf:ro`; dconf has no D-Bus read method and the schema is not in the Flatpak), keeps every entry, starts from feedbackd 0.8.11's default (`mobi.phosh.Shell`, `mobi.phosh.Stevia`, `org.sigxcpu.FbdAlertSlider`, `org.gnome.clocks`, `sm.puri.OSK0`) when the key was never set, and writes through the dconf writer (`reperio/platform/dconf.py`). Checked with dconf-service 0.40 on a desktop (write through the writer, read back with the GVDB reader); not yet on the phone. When the dconf folder is not visible to the app, the list counts as unreadable and is not written. For the main page's **Stop**, Ring has `stop()`, which ends the feedback event; Flash and Locate take a `threading.Event` in `run(args, done)` that ends only that run, so a command from the server at the same time goes on. While it rings, `reperio/platform/volume.py` unmutes the default output and sets it and the alarm role sink (`input.loopback.sink.role.alarm`) to 100 % with `pactl` (`--socket=pulseaudio`), and restores both afterwards unless the user changed them, like the phone's alarm helper. Checked on the phone: 47 % → 100 % → 47 %. While it rings, `reperio/platform/ring_notice.py` shows an urgent notification (`Gio.Application.send_notification`, in the Flatpak through the notification portal, no extra permission) whose **Stop Ringing** button and default action end the ring early (`EndFeedback`), as FMD Android's ring screen does; it is withdrawn when the ring ends |
| `lock` | `org.gnome.ScreenSaver.Lock` on the session bus | `--talk-name=org.gnome.ScreenSaver` | built; Phosh owns `org.gnome.ScreenSaver` (checked 2026-12-16) |
| `lock <msg>` | no known way to put a text on Phosh's lock screen | - | not available; a notification could carry the text |
| `ringermode` | feedbackd's `Profile` property: `normal` → `full`, `vibrate` → `quiet`, `silent` → `silent` (`reperio/platform/sound_profile.py`); without an argument the same property is read | `--talk-name=org.sigxcpu.Feedback` | built; checked on the phone 2026-12-16 (quiet → silent → quiet from the Flatpak) |
| `gps on\|off` | the key `org.gnome.system.location enabled`, which Phosh's GeoClue agent honours; written straight to the user's dconf with `ca.desrt.dconf.Writer.Change` (a serialised `a{smv}`), because GSettings inside the Flatpak writes the app's own keyfile (`reperio/platform/location_setting.py`); without an argument the key is read from the user's dconf file; never set counts as off, the schema's default (a distribution's own default is not visible in the Flatpak; the override of postmarketOS' `postmarketos-ui-phosh` 22.4 does not set the key, Phosh's own is **not checked**) | `--talk-name=ca.desrt.dconf` (this lets the app write any of the user's settings; `reperio/platform/dconf.py`), reading: `--filesystem=xdg-config/dconf:ro` | built; checked on the phone 2026-12-16 (off and on again, read back with `gsettings`) |
| `bluetooth on\|off` | gnome-settings-daemon's `org.gnome.SettingsDaemon.Rfkill` property `BluetoothAirplaneMode` (on = airplane mode off), the switch of Phosh's quick setting; available when `BluetoothHasAirplaneMode` (`reperio/platform/rfkill.py`); with BlueZ running, `on` also powers the adapter, and the state asked for is the adapter's ([below](#networks-and-devices-nearby)) | `--talk-name=org.gnome.SettingsDaemon.Rfkill`, `--system-talk-name=org.bluez` | built; the property was written from the Flatpak 2026-12-16 (unchanged value, so no device lost its connection) |
| `nodisturb` | Phosh has no Do Not Disturb mode apart from the feedbackd profile, which `ringermode silent` sets; `ring` overrides it anyway | - | not offered |
| `flash` | the torch LED (first `/sys/class/leds/*:flash` or `*:torch`, `white:flash` on the phone, max 255) through logind `Session.SetBrightness("leds", <led>, <value>)` like Phosh's torch tile; the session is the user's `Display` (`/org/freedesktop/login1/user/self`), because the Flatpak's process is in no login session. Ten blinks of 0.5 s on and 0.5 s off at full brightness, then the old brightness (`FlashCommand.kt` at fmd-android 39b8e003) | `--system-talk-name=org.freedesktop.login1` | built; checked on the phone 2026-12-16 (ten blinks from the Flatpak, brightness 0 again afterwards) |
| `stats` | addresses and Wi-Fi scan from NetworkManager ([below](#networks-and-devices-nearby)); answers only by SMS | `--system-talk-name=org.freedesktop.NetworkManager` | built; not yet checked on the phone (#78) |
| `bluetoothscan` | BlueZ discovery ([below](#networks-and-devices-nearby)); answers only by SMS | `--system-talk-name=org.bluez` | built; not yet checked on the phone (#78) |
| `help` | the commands that work now; answers only by SMS | none | built |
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

## Quick fix first

Indoors GeoClue gives the phone only a coarse fix (about 25 km) within
90 s, and GNSS needs minutes from cold (no A-GPS or XTRA; issue #39).
The web interface shows the newest location, so `locate` from the server
answers several times (`device/commands/locate_search.py`):

- The first fix is posted at once, however coarse.
- For up to 5 minutes a better one is posted as soon as its accuracy
  radius is at most half of the posted one's, or good enough (30 m, or
  the `acc=` value). A smaller gain is posted when the time is over.
  From 25 km to 30 m that is at most about ten uploads.
- A good enough fix ends the search once it is posted.
- Without any fix after 90 s, or when the portal refuses, the last known
  one is posted; in the first case the search goes on, and any new fix
  counts as better, because it says where the phone is now.
- An upload that failed is tried again with the next better fix and at
  the end of the search.

**Test** on the main page keeps to one answer within 90 s. The times
are not yet checked on the phone; the 5 minutes are the issue's
suggestion.

## Networks and devices nearby

Built for `stats` and `bluetoothscan` (#80), run only when an SMS asks.
Tested against fake services on a private bus (`tests/fake_radios.py`),
which say nothing about polkit, the sandbox or real radios.

NetworkManager (`reperio/platform/network_manager.py`; interfaces and
D-Bus policy of 1.50.0)[^nm]:

- Addresses: `AddressData` of the `Ip4Config` (else `Ip6Config`, without
  link-local ones) of each activated connection of type Wi-Fi, cable,
  Bluetooth (tethering), VPN, WireGuard, tun or mobile. Any other type
  (bridge, VLAN, bond, ...) counts only with `Default` or `Default6`,
  that is while it owns the default route (#95): a desktop's bridge
  that holds the address does, loopback and a container's bridge do not.
- Networks: `RequestScan` on each Wi-Fi device, then up to 10 s until
  `LastScan` changes, then `AccessPoints`. `LastScan` is -1 before the
  very first scan of a device, and NetworkManager then sets it when that
  scan begins and again when it ends (`_scan_notify_is_scanning()` in
  `nm-device-wifi.c`), so from -1 the second change counts (#95). When
  the scan is refused,
  the list NetworkManager already has is answered. It refuses a scan
  while the device is unavailable, and polkit decides by the action
  `org.freedesktop.NetworkManager.wifi.scan`: yes for a local session,
  administrator password for a process in none. Which one the
  autostarted Flatpak is, is **not checked**; reading needs no polkit.

BlueZ (`reperio/platform/bluez.py`; documentation, D-Bus policy and
`src/adapter.c` of 5.79)[^bluez]:

- On or off is the adapter's `Powered`, for `bluetooth` and
  `bluetoothscan` alike (#95): airplane mode can be off and the adapter
  too (`AutoEnable=false`, `bluetoothctl power off`). Without an adapter
  Bluetooth is off in airplane mode, which makes some adapters vanish,
  and otherwise there is none, which the answer says. Without BlueZ the
  airplane mode alone decides.
- `bluetooth on` ends airplane mode and sets `Powered`. BlueZ also turns
  the adapter on by itself when the radio is unblocked
  (`btd_adapter_restore_powered()`), and answers `Busy` meanwhile, so
  it is tried for up to 10 s; an adapter still off then is a failure,
  not "Bluetooth is on.".
- `StartDiscovery` on each powered adapter, 12 s, then
  `GetManagedObjects`, then `StopDiscovery`. It is stopped also when
  the start gave no answer in time: BlueZ may carry it out later, and
  this app stays on the bus. No discovery filter: with
  one, BlueZ would also report devices that are not discoverable, which
  rarely have a name.
- Nearby is what has an `RSSI` or is connected. BlueZ drops the `RSSI`
  when the discovery ends, so the list is read before. Paired devices
  that are away have none.
- One discovery per client: `InProgress` means that ours still runs, and
  it is used. BlueZ ends it when the app leaves the bus.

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
| A. UnifiedPush over D-Bus | register with a Linux distributor through the UnifiedPush D-Bus interface, upload the endpoint it gives | the standard; one connection shared by all apps | needs a distributor installed on the phone; KUnifiedPush runs on the owner's phone (Alpine `kunifiedpush`) |
| B. Own ntfy subscription | Reperio makes a random topic on an ntfy server, uploads `https://<ntfy>/<topic>` as push URL and keeps a subscription open itself | no extra app | own long-lived connection; the server rewrites `/UP?` to `/message?` in the URL[^userrepo], so the URL form must be tested against ntfy |
| C. Polling | `GET /data/command` every few minutes | always works, also keeps the account "active" on hosted servers | slow, costs battery and server load |

Built: **option A**, with C underneath
([decision](decisions/push-through-distributor.md), issue #5). Option B
(an own ntfy subscription per app) was planned first and dropped by
the owner: push stays centralised in the distributor, which also
chooses the push server. Polling stays as the safety net because the
server sends each push once with a 10 s timeout.

## UnifiedPush on the phone

| Part | What | Checked |
|---|---|---|
| Distributor | KUnifiedPush 26.08.3 (`kunifiedpush`, user service `kunifiedpush-distributor.service`), bus name `org.unifiedpush.Distributor.kde`, ntfy server `https://unifiedpush.kde.org` (system-wide `/etc/xdg/KDE/kunifiedpush-distributor.conf`); not D-Bus activatable | `busctl --user` on the phone, 2026-12-16 |
| Distributor interfaces | `org.unifiedpush.Distributor1` (`Register(sss)→(ss)`, `Unregister(s)` no reply) and `Distributor2` (`Register(a{sv})→(a{sv})`, `Unregister(a{sv})→(a{sv})`) at `/org/unifiedpush/Distributor`, plus `org.kde.kunifiedpush.Management` (`registeredClients`) | `busctl --user introspect`, 2026-12-16 |
| Connector | Reperio exports `org.unifiedpush.Connector2` and `Connector1` at `/org/unifiedpush/Connector` under its app id while it registers on the bus (`Application.do_dbus_register`), before it owns the name[^dbus-spec] | tests on a private bus |
| Activation | `/app/share/dbus-1/services/de.nexumia.Reperio.service`, `Exec=/app/bin/reperio --service`: the same windowless start as the autostart entry | Flatpak exports it |
| Sandbox | `--talk-name=org.unifiedpush.Distributor.*`; owning the app id needs no permission[^sandbox] | manifest |

Flow (`reperio/device/wakeup/unifiedpush/`, as FMD Android's
`UnifiedPushService`[^fmd-up]):

- `Register` with service = the app's bus name, a UUIDv4 token (kept in
  `push.json` with the endpoint) and a description; version 2, version 1
  when a distributor has no version 2. Again at every start with the
  same token, as the spec asks.
- `NewEndpoint` → the endpoint is uploaded unchanged with
  `POST /account/push_url`. The server's `/UP?` → `/message?`
  rewrite[^userrepo] only touches Gotify-style endpoints; KUnifiedPush's
  ntfy endpoints have no `/UP?`.
- `Message` → a check now (`Service.wake`); the payload is never read
  (FMD Server sends a fixed JSON wake-up).
- `Unregistered` → push URL `""`; no new registration until the setting
  changes or the app starts again.
- A distributor that leaves the bus keeps its registration (the
  NetworkManager dispatcher restarts KUnifiedPush after network
  changes); when it is back, `Register` runs again.
- A registration given up at Sign Out or by a change of the setting goes
  to `ending` in `push.json` (`[distributor, token]`) before `Unregister`
  is called, and leaves it once the call worked. Otherwise `ending.py`
  tries again at every start of the app and when that distributor is
  back on the bus, also without an account. After Sign Out the app does
  not stay alive for this; a push for the old registration starts it, and
  that start ends the registration. Version 1 need not reply, so there a
  call without an error within 2 s counts as ended. A distributor whose
  name is on the bus before its object answers with an error: the entry
  stays until the next of these tries. The entry of a distributor that
  never comes back stays in the file.
- Tokens and endpoints are capabilities: only the endpoint's host is
  logged and shown.

## Push setting

The preferences have a **Push Service** row (`Adw.ComboRow`) in the
group **Instant Commands**: **Automatic** (default: the distributor in
`$UNIFIEDPUSH_DISTRIBUTOR` or the first one found, else polling only),
each distributor found by its readable name (KUnifiedPush for `….kde`),
and **Off** (polling only). Switching unregisters from the old
distributor and replaces the push URL. The group's description says the
effect ("Commands arrive at once", "No push service is installed.
Commands arrive within 5 minutes"); the **Details** expander shows the
distributor in use, the push server's host, whether the app starts at
login and the registration state, e.g. "Refused (ACTION_REQUIRED)"
(`device/wakeup/unifiedpush/summary.py`, [design](design.md#preferences)).

## Suspend

A phone in suspend holds no connection and runs no timer. **What the
client relies on:** an awake phone; polling every 5 minutes and push
reach it whenever it has a network.

| Question | Answer | Known from |
|---|---|---|
| Does the Fairphone 6 suspend by itself? | not while idle suspend is off | phone, 2026-12-16; on 2026-11-03 it had not suspended once in 2 days 7 hours, and gnome-session held a sleep inhibitor[^wake-windows] |
| After how long, once it is on? | **not measured** | #85 |
| Does the poll timer wake it? | no: its wait runs on `CLOCK_MONOTONIC`, which stands still in suspend, and a timer that wakes the phone needs `CAP_WAKE_ALARM`, which an app does not have | clocks; `EPERM` on the phone, 2026-11-03[^wake-windows] |
| Does a push over Wi-Fi or mobile data wake it? | **not measured** | #85 |
| Does an SMS or a call wake it? | expected, through the modem, which would make SMS the most reliable channel for a sleeping phone; **not measured** | #85 |
| How long until a command arrives after waking? | checked at once, then again after 2, 3, 5, 10, 20 and 20 s while the network comes back; how long that takes is **not measured** | tests with a fake logind; #85 |

**After waking.** The poller's wait goes on where it stopped, so by
itself it would check up to 5 minutes after the phone woke (up to 30
after failed checks). `platform/sleep.py` therefore listens to logind's
`PrepareForSleep` signal on the system bus and `Service.resumed()` runs
`device/wakeup/resume.py`. The manifest's
`--system-talk-name=org.freedesktop.login1`, there for the torch, is what
lets the signal into the sandbox: behind `xdg-dbus-proxy` 0.1.5 it
arrived with that rule and not without it (private bus, 2026-12-22). A
suspend that does not go through logind (written to `/sys/power/state`)
is not noticed; then the poller's wait goes on as before. Reperio
neither keeps the phone awake nor wakes it.

Preferences say below **Instant Commands** that commands may not arrive
while the phone sleeps (`ASLEEP` in
`device/wakeup/unifiedpush/summary.py`): "may", because the push rows
above are open.

### Measuring on the phone

Not done yet (#85). It needs an account, a push service and a second
device with the web interface. Reperio logs `awake after N s of suspend`
and `server reached N s after waking (try N)`, and for a push `push
message: checking for commands`; no command, place or number is in them.

1. Is idle suspend on, and has the phone suspended since boot?

   ```sh
   gsettings list-recursively org.gnome.settings-daemon.plugins.power | grep sleep-inactive
   ```

   ```sh
   cat /sys/power/suspend_stats/success
   ```

   ```sh
   systemd-inhibit --list
   ```

2. Unplug the phone, let it suspend by itself (or `systemctl suspend`),
   wait two minutes without touching it, then do **one** thing and note
   the time: send `ring` from the web interface with the phone on Wi-Fi;
   the same on mobile data; an SMS; a call. Wait five minutes before
   waking it with the power button. A phone that rang by itself was
   woken.
3. Compare the times. The kernel's lines say when it slept, Reperio's
   what it did after waking.

   ```sh
   journalctl -b -o short-precise | grep -E 'PM: suspend|reperio'
   ```

4. Repeat each one three times: a phone also wakes for reasons of its
   own. Where the kernel has it, `/sys/power/pm_wakeup_irq` holds the
   interrupt that woke it last; `/proc/interrupts` names it.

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
(`org.freedesktop.ModemManager1`, Messaging interface). Built (#70):
`reperio/platform/sms_modem.py` (modems, signals, sending) and
`sms_reader.py` (one received SMS); what happens with the text is in
[commands](fmd-commands.md#over-sms). Tested against a fake
ModemManager on a private bus (`tests/fake_modem_manager.py`), which
says nothing about Chatty's speed, polkit or the real modem; the check
on the phone is #78, its steps are
[below](#checking-sms-on-the-phone).

- A modem counts when it has the Messaging interface, which comes only
  after the SIM is unlocked; it is followed through the object manager
  (`GetManagedObjects`, `InterfacesAdded`, `InterfacesRemoved`), and
  ModemManager itself through the owner of its name.
- Only an SMS of `PduType` deliver (1, CDMA 32) in state `received` (3)
  counts, `receiving` (2) is followed (`ModemManager-enums.h` 1.23.4).
  `Timestamp` is ISO 8601 with a zone.
- Sending is `Messaging.Create` with `number` and `text`, then
  `Sms.Send`, on the modem the command came in on. ModemManager splits
  a long text itself. The SMS object that was sent stays with
  ModemManager until it restarts, because Reperio never calls `Delete`.
- The journal has the time from `Added` to the answer of `GetAll`, or
  that the SMS was gone or deleted first; never number or text.

Checked on the phone 2026-12-16, read-only (ModemManager 1.25.95 git
snapshot, Chatty 0.8.9, mmsd-tng 2.6.4; no SMS sent or deleted)[^phone]:

- A second client sees every incoming SMS: ModemManager announces it
  with the signal `Added(o path, b received)` on
  `org.freedesktop.ModemManager1.Modem.Messaging`, a broadcast that
  every subscriber on the system bus gets. The SMS is an object
  `/org/freedesktop/ModemManager1/SMS/<n>` (interface
  `org.freedesktop.ModemManager1.Sms`: `State`, `PduType`, `Text`,
  `Number`, `Timestamp`).
- Reading needs no polkit: the D-Bus policy allows `List`,
  `org.freedesktop.DBus.Properties` and `ObjectManager` for everyone.
  `Create`, `Delete`, `Sms.Send` and `Sms.Store` need the polkit action
  `org.freedesktop.ModemManager1.Messaging` (`allow_active` yes; a
  postmarketOS rule also allows the `plugdev` group).
- **The messaging app deletes.** Chatty runs as a background service
  and, on `Added` and at its start, lists the modem's messages, stores
  each received one in its own database and then calls
  `Messaging.Delete` on it (also for delivery reports)[^chatty]. The
  modem's message list on the phone was empty. So an SMS object lives
  only for a few D-Bus round trips: Reperio must read the properties
  with one `GetAll` as soon as `Added` arrives, treat
  `UnknownObject` as "already gone", and for an SMS still in state
  `receiving` (multipart) watch its `PropertiesChanged` until
  `received`. Chatty first does a `List` call and builds proxies
  before it deletes, so a direct `GetAll` should normally come first.
  **Not measured**: the first SMS through Reperio's reader on the
  phone does it (#78).
- When Chatty is not running, received SMS stay in the modem; Reperio
  lists them at start. Reading needs no polkit action; sending an
  answer does (**unverified** from the Flatpak, #78).
- **Inference:** mmsd-tng, which also listens, only takes WAP push SMS
  (MMS notifications), not text messages.
- Flatpak: `--system-talk-name=org.freedesktop.ModemManager1` (talk
  covers method calls and the name's signals). Checked 2026-12-23
  without a phone: behind xdg-dbus-proxy 0.1.5, the filter Flatpak puts
  in front of the bus, with the manifest's names, the fake
  ModemManager's signals and properties arrive and an answer is sent;
  without the permission the name is not visible
  (`tests/test_sms_sandbox.py`). Polkit is not part of that.

### Checking SMS on the phone

Not done yet (#78). It needs the phone with a SIM, Reperio from a build
that has SMS commands, and a second phone. Number and text of an SMS
are never in Reperio's journal.

1. Preferences, **SMS Commands**: turn it on, add the second phone's
   number. Close Reperio's window; Chatty runs as usual.
2. From the second phone, one after the other: `fmd help`,
   `fmd locate`, `fmd lock` with a text that makes the SMS longer than
   160 characters, `fmd gps`, `fmd bluetooth`, `fmd ringermode`,
   `fmd stats`, `fmd bluetoothscan` with Bluetooth on and again with it
   off. Note which got no answer or a wrong one, and what Chatty shows
   of the answers.
3. Reperio's lines about it:

   ```sh
   journalctl --user -b --no-hostname -o short-precise | grep -E 'an SMS (was|could)|did not send an SMS|no new Wi-Fi scan'
   ```

   | Line | Meaning |
   | --- | --- |
   | `an SMS was read N ms after it was announced` | Reperio was faster than Chatty |
   | `an SMS was gone after N ms`, `an SMS was deleted after N ms` | Chatty was faster |
   | `ModemManager did not send an SMS: ...Unauthorized` | polkit refuses the Flatpak (action `org.freedesktop.ModemManager1.Messaging`) |
   | `no new Wi-Fi scan: ...` | NetworkManager or polkit refused the scan |

4. How many sent SMS stay in ModemManager (only the count: the list
   itself is not needed):

   ```sh
   mmcli -m any --messaging-list-sms | grep -c /SMS/
   ```

5. The default of the location switch, which a user's own setting does
   not change:

   ```sh
   GSETTINGS_BACKEND=memory gsettings get org.gnome.system.location enabled
   ```

# Secrets after boot

`K_master` and `K_pwk` are kept through libsecret
([architecture](architecture.md#secrets)). Checked on the phone
2026-12-16, read-only, from the configuration and the journal of the
current boot (no reboot)[^phone]:

- **No autologin.** greetd (`/etc/phrog/greetd-config.toml`) only has
  a `default_session` (the phrog greeter as user `greetd`), no
  `initial_session`. The user session, and with it Reperio's autostart
  entry, starts only after the owner logs in at phrog. Before that
  nothing of Reperio runs, so there is no "running but keyring locked
  before the first unlock" phase as on Android; the phone cannot be
  reached at all until the first login after a reboot.
- **PAM unlocks the login keyring at login.** greetd's PAM service
  (`/usr/lib/pam.d/greetd`) includes `base-auth`
  (`-auth optional pam_gnome_keyring.so`) and `base-session`
  (`-session optional pam_gnome_keyring.so auto_start`). Journal of
  the current boot: at the greeter `gkr-pam: stashed password to try
  later in open session`, then at session start, together with the
  keyring daemon's user unit, `gkr-pam: unlocked login keyring`, about
  0.7 s before gnome-session reads the autostart entries. The
  Secret Service alias `default` is the `login` collection, `Locked`
  false.
- **Lock screen.** Phosh authenticates with the PAM service
  `phosh-auth`; there is no file of that name, so PAM `other` applies,
  which includes `base-auth` with `pam_gnome_keyring`. The journal
  shows `gkr-pam: unlocked login keyring` from the Phosh process at
  each unlock. **Inference:** locking the screen does not lock the
  keyring; the unlock only repeats it.

Inside the Flatpak, read from the sources on 2026-12-22 (not looked at
on the phone):

- **The keys are not in the host's Secret Service.** The manifest has
  no `--talk-name=org.freedesktop.secrets`. In a sandbox, libsecret
  uses its file backend whenever the Secret portal answers: it checks
  `/.flatpak-info` and the portal's `version`[^libsecret]. The file is
  `~/.var/app/de.nexumia.Reperio/data/keyrings/default.keyring`. Its
  key comes from `org.freedesktop.portal.Secret.RetrieveSecret`.
  Phosh's `phosh-portals.conf` routes that portal to gnome-keyring
  (`org.freedesktop.impl.portal.Secret=gnome-keyring`)[^phosh-portals].
  gnome-keyring 51.1 installs `gnome-keyring.portal` (Alpine's package
  as built). gnome-keyring keeps one random key per app id in the
  user's default collection, on the phone **login** (above).
- **A locked keyring prompts.** When that collection is locked, the
  portal unlocks it with a credential without a value, which
  gnome-keyring's PKCS #11 layer turns into its password
  prompt[^gkr-portal]. The lookup waits for the answer; neither
  xdg-desktop-portal[^xdp-secret] nor libsecret sets a time limit. With
  the right password it succeeds. When the prompt is dismissed, the portal
  returns an error, libsecret fails the lookup, and
  `phosh_toolkit.keyring`'s `read()` raises `KeyringUnavailable`. The
  next lookup prompts again. Reproduced 2026-12-22 on a desktop bus with
  gnome-keyring 46.1 and a stand-in for the prompter (locked: "Unlock
  Login Keyring"; unlocked: no prompt); how Phosh shows it was not
  looked at.
- **Without the Secret portal**, libsecret would talk to
  `org.freedesktop.secrets`. The sandbox blocks that, so the toolkit
  would keep the keys in memory only, and they would be lost at the
  next start.

**What the client relies on:** the login keyring is unlocked at the
first login, before autostart (PAM, the journal above), and the Secret
portal then reads from it without a prompt. Nothing in this chain
waits for a person. It breaks in two cases:

- The login keyring's password is not the login password. The keyring
  stays locked after login, and the `--service` start opens the
  keyring's prompt. The client starts once the password is entered.
  When the prompt is dismissed, the process stays, sends the
  notification "This Phone Cannot Be Found" and waits
  (`Client.locked`). It looks the keys up again only when the user opens
  the window or taps **Unlock** in its banner, never on a timer: each
  lookup prompts again.
- The Secret portal is missing: the keys were never saved (above). The
  main page says after signing in that the phone can be found only until
  the next restart (`Client.session_only`). After the restart the process
  stays and notifies as with a dismissed prompt; **Unlock** cannot help
  then, signing out and in again does until the next restart.

Checked 2026-12-22 without a phone: `reperio --service` with libsecret
0.21.4's file backend and a mock Secret portal on a private bus. The
portal refused once: the process stayed and notified, with one
`RetrieveSecret` call. Activated again with the portal answering: a
second call, the client started, the notification was withdrawn. On
2026-12-23 the same with gnome-keyring 46.1 itself behind a stand-in for
xdg-desktop-portal, its prompt failing. Outside a Flatpak, libsecret asks
the Secret Service instead, and a login keyring never unlocked since login
reads as "no account" (nexumia-de/phosh-toolkit#172).

Not run end to end: Reperio had no account on the phone when it was
checked. The first reboot with an account set up confirms the chain in
normal use. Log in at the greeter and do not open Reperio. The web
interface then shows the phone as seen within a few minutes, and
Reperio's main page, opened later, shows a recent contact.

# Argon2id in the sandbox

Measured 2026-12-16 inside the installed Flatpak `de.nexumia.Reperio`
0.2.1 (runtime `org.gnome.Platform` 51, aarch64, `cryptography`
51.0.1, OpenSSL 3.5.9 from the runtime) with the parameters of
`reperio/fmd/crypto.py`: Argon2id, 1 iteration, 4 lanes, 131072 KiB,
32-byte key, random 16-byte salt. One derivation per fresh `python3`
process (`flatpak run --command=python3 de.nexumia.Reperio <script>`),
time from `time.perf_counter`, memory from `ru_maxrss`, 14 runs:

| Value | Median | Range |
|---|---|---|
| wall time | 0.15 s | 0.14 - 0.18 s |
| CPU time (7 runs) | 0.47 s | 0.37 - 0.57 s |
| peak RSS of the process | 152 MiB | 150 - 153 MiB |
| RSS before the derivation | 23 MiB | 21 - 24 MiB |

Argon2id adds about 129 MiB at its peak; OpenSSL runs the 4 lanes on
several cores (CPU time about 3x wall time). 4.8 GiB were available at
the time. `K_pwk` at log in or a passphrase change needs no more than a
spinner; it still belongs in a worker thread.

# Controller

Nothing special: HTTP, the crypto, a libshumate map
(`flatpak/libshumate.yml` from the toolkit). Works on any GNOME
desktop too.

[^push]: FMD Android push page: distributor apps, "push is only a wake-up".
[^userrepo]: `PushUser` in `user_repository.go`.
[^toolkit-location]: `phosh_toolkit.location`: portal session with a parent window.
[^chatty]: `mm_account_add_sms`, `parse_sms` and `sms_state_changed_cb` in Chatty's `chatty-mm-account.c` at v0.8.9.
[^libsecret]: `backend_get_impl_type` in libsecret 0.21.7 `secret-backend.c`; `_secret_file_backend_check_portal_version` and the `keyrings/default.keyring` path in `secret-file-backend.c`.
[^gkr-portal]: gnome-keyring 51.1: `ensure_collection` and `unlock_collection` (a transient credential with a null value) in `daemon/dbus/gkd-secret-portal.c`; `auth_C_CreateObject` in `pkcs11/wrap-layer/gkm-wrap-layer.c` and `gkm_wrap_prompt_for_credential` in `gkm-wrap-prompt.c` (a null value asks the user); the test `portal-retrieve-secret-locked` in `daemon/dbus/test-dbus-portal.c` expects the prompt; `daemon/meson.build` installs `gnome-keyring.portal`.
[^xdp-secret]: `src/secret.c` in xdg-desktop-portal 1.21.1 (the phone has 1.22.1): the backend call has the timeout `G_MAXINT`.
[^phosh-portals]: `data/phosh-portals.conf` in Phosh v0.58.0.
[^phone]: Read-only checks on the owner's Fairphone 6: `busctl introspect`, the ModemManager D-Bus policy and polkit files, `/usr/lib/pam.d/`, `/etc/phrog/greetd-config.toml`, `journalctl -b`.
[^dbus-spec]: UnifiedPush D-Bus specification DBUS_0.3.0 (Connector2, Distributor2, "Appendix: Implementation practices").
[^wake-windows]: Measured on the owner's phone for ATL: `suspend_stats`, the inhibitor and `timerfd_create`.
[^nm]: `introspection/*.xml`, `src/core/org.freedesktop.NetworkManager.conf`, `data/org.freedesktop.NetworkManager.policy.in.in` and `src/core/devices/wifi/nm-device-wifi.c` in NetworkManager 1.50.0.
[^bluez]: `doc/org.bluez.Adapter.rst`, `doc/org.bluez.Device.rst`, `src/bluetooth.conf` and `src/adapter.c` (`start_discovery`, `discovery_cleanup`, `property_set_mode`, `btd_adapter_restore_powered`) and `src/rfkill.c` in BlueZ 5.79.
[^sandbox]: UnifiedPush, "Sandbox Linux apps": a Flatpak app owns its own id without `--own-name`.
[^fmd-up]: `UnifiedPushService.kt` in FMD Android: `onNewEndpoint` uploads the endpoint, `onUnregistered` uploads `""`, `onMessage` downloads the commands.
