---
type: Reference
title: FMD commands, transports and data formats
description: The text command language of FMD, the channels that carry it, who may send, and the plaintext JSON of locations and pictures before encryption.
tags: [fmd, commands, sms, data-format]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
sources:
  - id: commands
    resource: https://gitlab.com/fmd-foss/fmd-android/-/tree/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/commands
  - id: strings
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/res/values/strings.xml
  - id: userdocs
    resource: https://gitlab.com/fmd-foss/website/-/blob/161a7ff8c620711c2aef8eff4e270603a9a6e31a/docs/02-fmd-android/01-overview.md
  - id: location
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/data/FmdLocation.kt
  - id: picture
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/data/FmdPicture.kt
  - id: downloader
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/net/ServerCommandDownloader.kt
  - id: sms
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/transports/SmsTransport.kt
---

# Summary

A command is a line of text, like a small command line:
`fmd <password> <command> <options>`. `fmd` is the keyword (the user
can change it), the password is only for password-based
access[^userdocs]. The answer goes back over the channel the command
came from.

# Commands

| Usage | Does |
|---|---|
| `locate [last \| all \| cell \| fused \| gps]` | locate with one or more providers; GPS is the most accurate, `fused` is Android's mix of Wi-Fi and cell, `cell` asks a cell-tower database |
| `ring [long]` | ring loudly (the user documentation also names `ring <seconds>`) |
| `lock [msg]` | lock the device, optionally with a message on the lock screen; biometric unlock is off afterwards |
| `camera [front \| back] [flash]` | take a picture and upload it to FMD Server (the only channel that carries pictures) |
| `delete <password> [dryrun]` | factory reset; needs its own password and must be switched on in the settings |
| `stats` | network facts: IP address, Wi-Fi networks around |
| `gps [on \| off]` | location services on or off |
| `bluetooth [on \| off]` | Bluetooth on or off |
| `bluetoothscan` | list Bluetooth devices nearby |
| `flash` | flash the camera light |
| `nodisturb [on \| off]` | Do Not Disturb |
| `ringermode [normal \| vibrate \| silent]` | ringer mode |
| `help` | list the commands |

Usage strings from the command classes[^commands], descriptions from
the app's strings[^strings]. Each command names the Android permissions
it needs and answers "missing permission" otherwise; Reperio needs the
same honesty per command ([Linux mapping](linux-mapping.md)).

# In Reperio

`fmd/items.py` builds and parses the item plaintexts below;
`device/parser.py` turns a command line into a name and arguments. Over
FMD Server the line has no keyword and no password, so the parser takes
`<command> <options>`. The SMS transport will later have to strip
`<keyword> <password>` (and check the sender) before it calls the
parser; that is not built. The parser rejects unknown names and
options outside the usage strings above; the device loop deletes such
commands ([architecture](architecture.md#command-contract)).
`lock` keeps the rest of the line as one message argument. The
location parser ignores unknown extra fields and requires `lat`,
`lon`, `provider`, `bat` and `date`; that `provider`, `bat` and `date`
are required is Reperio's reading of the field table, not verified
against `FmdLocation.kt` nullability.

# Over FMD Server

The encrypted command item holds the command **without the keyword**:
`locate gps`, `ring`, `lock Please call ...`. FMD Android puts its
keyword in front before parsing[^downloader]. Answers are not text but
data items: `locate` produces `location` items, `camera` produces
`picture` items. Other commands give no answer over the server yet
(the planned `text` type, [protocol](fmd-server-protocol.md#key-schedule)).

# Transports

| Transport | How | Who may send |
|---|---|---|
| SMS | SMS with `fmd ...` | numbers on the allowlist; any number that sends the correct password, which puts it on a temporary allowlist that expires[^sms] |
| Notification reply | a messenger's notification with reply action carries command and answer | as SMS, by password |
| FMD Server | encrypted items, woken by push | whoever knows the account passphrase |
| In-app | typed into the app, for testing | the user |

RCS is not supported[^userdocs].

# Location (plaintext of a `location` item)

JSON, UTF-8[^location]:

| Field | Type | Meaning |
|---|---|---|
| `lat`, `lon` | number | degrees |
| `accuracy` | number, optional | horizontal radius in metres |
| `altitude` | number, optional | metres above sea level |
| `heading` | number, optional | direction of travel, 0 to 360 |
| `speed` | number, optional | m/s |
| `provider` | string | where the fix came from (`gps`, `fused`, a cell database, ...) |
| `bat` | integer | battery level in percent |
| `date` | integer | Unix time of the fix in milliseconds |

Field names are the serialised ones (`heading`, `bat`, `date`
differ from the Kotlin property names). The exact `provider` strings
the web interface knows were not collected.

# Picture (plaintext of a `picture` item)

JSON `{ "raw64": <Base64 image>, "mimeType": <string> }`[^picture].

# Background location upload

Apart from commands, FMD Android can upload a location at an interval
the user sets (minutes), skipping a run when the last upload is younger
than half the interval
(`services/ServerLocationUploadService.java`). A battery-low hook
(`FmdBatteryLowService`) uploads a last location before the phone
dies.

# Cell location

For `locate cell` FMD Android asks BeaconDB
(`https://api.beacondb.net/v1/geolocate`) or OpenCelliD (needs the
user's API key) with the cell the modem is on
(`net/BeaconDbRepository.kt`, `net/OpenCelliDRepository.kt`).

[^commands]: `commands/*.kt`: `keyword`, `usage`.
[^strings]: `strings.xml`: `cmd_*_description_*`.
[^userdocs]: FMD Android overview page.
[^location]: `FmdLocation.kt`.
[^picture]: `FmdPicture.kt`.
[^downloader]: `ServerCommandDownloader.kt`: keyword is prepended to the downloaded command.
[^sms]: `SmsTransport.kt`.
