---
type: Analysis
title: FMD features on Phosh and Linux
description: For each FMD command and for wake-up, background running, SMS, secrets after boot and Argon2id - the Linux or Phosh mechanism that could provide it, the sandbox permission it needs and what was checked on the phone.
tags: [linux, phosh, flatpak, commands, push, background]
status: draft
generated: { by: claude-code/2.1.345, at: 2026-12-22T12:00:00Z }
sources:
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
  - id: libsecret
    resource: https://gitlab.gnome.org/GNOME/libsecret/-/blob/0.21.7/libsecret/secret-backend.c
  - id: gkr-portal
    resource: https://gitlab.gnome.org/GNOME/gnome-keyring/-/blob/51.1/daemon/dbus/gkd-secret-portal.c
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
| `locate` | GeoClue through the XDG location portal (`phosh_toolkit.location`)[^toolkit-location], started on the main loop with no parent window (`reperio/platform/location.py`); best fix within 90 s, earlier at 30 m or the `acc=` value; provider `geoclue` | none through the portal | built; the portal (version 1) is on the phone (2026-12-16); a fix without a window after the grant by **Test** is to be confirmed on the phone |
| `locate last` | last fix kept by the service (memory only), provider `geoclue (last)`; also the answer when no new fix comes | none | built |
| `locate cell` | GeoClue's own `3g` source (cell from ModemManager, looked up at its geolocation service) is on in the phone's `/etc/geoclue/geoclue.conf` (2026-12-16), so `locate` already uses cells; no separate lookup | none | covered by `locate` |
| `ring` | feedbackd `TriggerFeedback` with event `alarm-clock-elapsed` (PipeWire role Alarm) and the hint `important` | `--talk-name=org.sigxcpu.Feedback` | built. feedbackd 0.8.11 honours `important` only for app ids in the setting `org.sigxcpu.feedbackd allow-important`; otherwise the global profile (`quiet` on the phone) wins and it only vibrates (`fbd-feedback-manager.c` `fbd_feedback_manager_get_effective_level` at v0.8.11). **Allow Ringing** on the main page adds the running app id to that list (`reperio/platform/important_apps.py`): it reads the list from the user's dconf database (`~/.config/dconf/user`, a GVDB file, `reperio/platform/gvdb.py`, `--filesystem=xdg-config/dconf:ro`; dconf has no D-Bus read method and the schema is not in the Flatpak), keeps every entry, starts from feedbackd 0.8.11's default (`mobi.phosh.Shell`, `mobi.phosh.Stevia`, `org.sigxcpu.FbdAlertSlider`, `org.gnome.clocks`, `sm.puri.OSK0`) when the key was never set, and writes through the dconf writer (`reperio/platform/dconf.py`). Checked with dconf-service 0.40 on a desktop (write through the writer, read back with the GVDB reader); not yet on the phone. When the dconf folder is not visible to the app, the list counts as unreadable and is not written. For the main page's **Stop**, Ring has `stop()`, which ends the feedback event; Flash and Locate take a `threading.Event` in `run(args, done)` that ends only that run, so a command from the server at the same time goes on. While it rings, `reperio/platform/volume.py` unmutes the default output and sets it and the alarm role sink (`input.loopback.sink.role.alarm`) to 100 % with `pactl` (`--socket=pulseaudio`), and restores both afterwards unless the user changed them, like the phone's alarm helper. Checked on the phone: 47 % → 100 % → 47 %. While it rings, `reperio/platform/ring_notice.py` shows an urgent notification (`Gio.Application.send_notification`, in the Flatpak through the notification portal, no extra permission) whose **Stop Ringing** button and default action end the ring early (`EndFeedback`), as FMD Android's ring screen does; it is withdrawn when the ring ends |
| `lock` | `org.gnome.ScreenSaver.Lock` on the session bus | `--talk-name=org.gnome.ScreenSaver` | built; Phosh owns `org.gnome.ScreenSaver` (checked 2026-12-16) |
| `lock <msg>` | no known way to put a text on Phosh's lock screen | - | not available; a notification could carry the text |
| `ringermode` | feedbackd's `Profile` property: `normal` → `full`, `vibrate` → `quiet`, `silent` → `silent` (`reperio/platform/sound_profile.py`); without an argument nothing (FMD only answers the mode as text) | `--talk-name=org.sigxcpu.Feedback` | built; checked on the phone 2026-12-16 (quiet → silent → quiet from the Flatpak) |
| `gps on\|off` | the key `org.gnome.system.location enabled`, which Phosh's GeoClue agent honours; written straight to the user's dconf with `ca.desrt.dconf.Writer.Change` (a serialised `a{smv}`), because GSettings inside the Flatpak writes the app's own keyfile (`reperio/platform/location_setting.py`) | `--talk-name=ca.desrt.dconf` (this lets the app write any of the user's settings; `reperio/platform/dconf.py`) | built; checked on the phone 2026-12-16 (off and on again, read back with `gsettings`) |
| `bluetooth on\|off` | gnome-settings-daemon's `org.gnome.SettingsDaemon.Rfkill` property `BluetoothAirplaneMode` (on = airplane mode off), the switch of Phosh's quick setting; available when `BluetoothHasAirplaneMode` (`reperio/platform/rfkill.py`) | `--talk-name=org.gnome.SettingsDaemon.Rfkill` | built; the property was written from the Flatpak 2026-12-16 (unchanged value, so no device lost its connection) |
| `nodisturb` | Phosh has no Do Not Disturb mode apart from the feedbackd profile, which `ringermode silent` sets; `ring` overrides it anyway | - | not offered |
| `flash` | the torch LED (first `/sys/class/leds/*:flash` or `*:torch`, `white:flash` on the phone, max 255) through logind `Session.SetBrightness("leds", <led>, <value>)` like Phosh's torch tile; the session is the user's `Display` (`/org/freedesktop/login1/user/self`), because the Flatpak's process is in no login session. Ten blinks of 0.5 s on and 0.5 s off at full brightness, then the old brightness (`FlashCommand.kt` at fmd-android 39b8e003) | `--system-talk-name=org.freedesktop.login1` | built; checked on the phone 2026-12-16 (ten blinks from the Flatpak, brightness 0 again afterwards) |
| `stats`, `bluetoothscan`, `help` | NetworkManager (addresses, Wi-Fi scan), BlueZ discovery, the command list; they answer only text, which FMD Server cannot carry yet ([commands](fmd-commands.md#over-fmd-server)) | system bus: NetworkManager, BlueZ | later, with the SMS transport |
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

A phone in suspend holds no connection and runs no timer. On the
owner's Fairphone 6 idle suspend is off (2026-12-16), so the phone does
not suspend by itself, and polling every 5 minutes and push reach it
whenever it has a network. **What the client relies on:** an awake
phone. It does not rely on network traffic waking a suspended phone.
Android wakes for push through the modem. Whether Wi-Fi or mobile data
wake the Fairphone under postmarketOS is not known. This needs a
measurement once suspend is on (#71, roadmap goal 3). An SMS wakes the
modem and through it the phone, which makes the SMS transport (#70)
the most reliable channel for a sleeping phone.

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
(`org.freedesktop.ModemManager1`, Messaging interface). Reperio would
only react to texts that start with the keyword and must not delete
others. Access rules as in FMD: allowlist and password with a
temporary allowlist ([commands](fmd-commands.md#transports)). Built
early, right after the server route ([roadmap](roadmap.md)).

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
  **Not measured**: there is no SMS reader yet. The first SMS through
  Reperio's reader on the phone measures it (#70).
- When Chatty is not running, received SMS stay in the modem; Reperio
  lists them at start. Reperio never calls `Delete`, so it needs no
  polkit action.
- **Inference:** mmsd-tng, which also listens, only takes WAP push SMS
  (MMS notifications), not text messages.
- Flatpak: `--system-talk-name=org.freedesktop.ModemManager1` (talk
  covers method calls and the name's signals); **unverified** from
  inside the sandbox, checked with the reader (#70).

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
  **login** collection.
- **No prompt, ever.** When the login collection is locked, the
  portal tries to unlock it with an empty password, and if that fails,
  it returns an error[^gkr-portal]. libsecret then fails the lookup.
  `phosh_toolkit.keyring` logs it and answers `None`.
- **Without the Secret portal**, libsecret would talk to
  `org.freedesktop.secrets`. The sandbox blocks that, so the toolkit
  would keep the keys in memory only, and they would be lost at the
  next start.

**What the client relies on:** the login keyring is unlocked at the
first login, before autostart (PAM, the journal above), and the Secret
portal reads from it without a prompt. Together these facts give the
whole chain. Nothing in it waits for a person. It fails in one case
only: when the login keyring's password is not the login password (or
the Secret portal is missing). Then the keyring stays locked after
login, the lookup fails without a prompt, `Client.read_config` sees no
keys, and the `--service` process ends without a word. The phone stays
unfindable until the user opens Reperio. #69 makes the client wait
for the keyring and say so, instead of ending.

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
[^gkr-portal]: `ensure_collection` and `unlock_collection` (a transient credential with an empty value) in gnome-keyring 51.1 `daemon/dbus/gkd-secret-portal.c`; `daemon/meson.build` installs `gnome-keyring.portal`.
[^phosh-portals]: `data/phosh-portals.conf` in Phosh v0.58.0.
[^phone]: Read-only checks on the owner's Fairphone 6: `busctl introspect`, the ModemManager D-Bus policy and polkit files, `/usr/lib/pam.d/`, `/etc/phrog/greetd-config.toml`, `journalctl -b`.
[^dbus-spec]: UnifiedPush D-Bus specification DBUS_0.3.0 (Connector2, Distributor2, "Appendix: Implementation practices").
[^sandbox]: UnifiedPush, "Sandbox Linux apps": a Flatpak app owns its own id without `--own-name`.
[^fmd-up]: `UnifiedPushService.kt` in FMD Android: `onNewEndpoint` uploads the endpoint, `onUnregistered` uploads `""`, `onMessage` downloads the commands.
