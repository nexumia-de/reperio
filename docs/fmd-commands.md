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
  - id: splitter
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/commands/StringSplitter.kt
  - id: parser
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/commands/CommandParser.kt
  - id: web
    resource: https://gitlab.com/fmd-foss/fmd-server/-/tree/294e4953b96835f48092fd0a717b4199fcced07a/web/src
  - id: sms
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/transports/SmsTransport.kt
  - id: zero
    resource: https://github.com/google/libphonenumber
    title: libphonenumber 9.0.46 metadata, read through the Python port phonenumbers 9.0.46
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
`device/parser.py` turns a command line `[<PIN>] <command> <options>`
into a name, arguments and the PIN (the access password). The line has
no keyword: over FMD Server there is none, and the
[SMS transport](#over-sms) strips it, then checks sender and PIN. As upstream's
`CommandParser.kt`[^parser]:

- **PIN.** A first word that is no command name, in any case, is the PIN
  and the second word the command. A PIN with no command or an unknown
  one is `help`. So `reboot` is not an error but a PIN with `help`; the
  parser cannot know a PIN from a typing mistake. The PIN is in no error
  text and not in the `repr` of the result.
- **Help-loop guard.** A line that holds three or more command names is
  refused (`HelpLoop`), because it may be Reperio's own `help` answer
  coming back. The names are searched anywhere in the raw line, case
  sensitive: `ringermode` counts for `ring` too, and so does the PIN
  `spring`.

The guard is off for FMD Server (`text_answers=False`), where upstream
applies it too: answers there are data items, so nothing can loop, and a
`lock` message such as "Please ring me or locate it" must still lock the
phone. It is off over SMS too, for the same `lock` messages: no answer
of Reperio begins with the keyword, so none can come back as a command.
A PIN over FMD Server is ignored, since the account passphrase
already gave access. An empty line is an error; the SMS transport makes
`help` of a bare keyword, as upstream.

Tokenising follows upstream's `splitBySpaceWithQuotes`
(`commands/StringSplitter.kt`)[^splitter]: split on spaces, double
quotes group words, each token is stripped of whitespace and of leading
and trailing quotes, blank tokens are dropped. `lock` joins its tokens
with one space (`LockCommand.kt`: `args.joinToString(" ")`)[^commands].
`locate` accepts any combination of `last|all|cell|fused|gps` and
`acc=<int>` and ignores other words. Only the first `acc=` counts; the
number is what Kotlin's `toInt()` accepts (a sign, 32 bits), anything
else counts as absent (`LocateCommand.kt`)[^commands]. The parser hands
it on in plain decimal (`acc=+50` becomes `acc=50`).

Reperio is stricter than upstream in two places: `ring` accepts only
`long` or an integer (upstream falls back to the default duration for
anything else, `RingCommand.kt`), and `delete <password> <x>` accepts
only `dryrun` as `<x>` (upstream treats any second argument containing
`dry` as a dry run, `DeleteCommand.kt`)[^commands]. Bad options raise
errors; the device loop deletes such commands, and `help`, which it has
no way to answer
([architecture](architecture.md#command-contract)).

# Over FMD Server

The encrypted command item holds the command **without the keyword**:
`locate gps`, `ring`, `lock Please call ...`. FMD Android puts its
keyword in front before parsing[^downloader]. Answers are not text but
data items: `locate` produces `location` items (in Reperio several for
one command, [quick fix first](linux-mapping.md#quick-fix-first)), `camera` produces
`picture` items. Other commands give no answer over the server yet
(the planned `text` type, [protocol](fmd-server-protocol.md#key-schedule)):
Reperio drops a state it was asked for and does not run `stats` and
`bluetoothscan`, which do nothing but answer.

# Over SMS

`device/sms/` ([architecture](architecture.md#sms-transport)); on when
the user turns it on in the preferences, with or without an account on
an FMD Server. As upstream's `SmsReceiver.kt`,
`CommandHandler.kt` and `SmsTransport.kt`[^sms]:

- The SMS is `fmd [<password>] <command> <options>`; the keyword in any
  case. `fmd` alone, or with an unknown command, is `help`.
- An allowed number needs no password. Any other number sends the
  password, gets "Access granted" and needs none for 10 minutes
  (`TempPhoneNumber.kt`).
- A stranger gets no answer. Somebody with access is told about bad
  options, a command this phone cannot run and one that failed.

Decided for Reperio, where it differs:

| Reperio | Why |
|---|---|
| The keyword is fixed (`fmd`) | One thing less to forget; it is no secret |
| Allowed numbers need the country code; a domestic sender without one matches by its end (9 digits or more) | There is no libphonenumber in the GNOME runtime to complete a number |
| A country code beginning with 0 is refused; for a 0 right after the country code the dialog offers the number without it (for +36 without the whole 06, which Hungary dials), except for +39, +378, +225, +226, +229, +242 and +992 | No sender matches `+49 0171…`, but numbers of those countries begin with 0 themselves[^zero], so it is not dropped silently |
| Answers to an allowed number go to the entry, not to the sender text | An answer with the location never goes to a number nobody entered |
| Every allowed number may run every command | None destroys data; upstream has a permission per command |
| One password, kept as a salted scrypt hash in `sms.json`; at least 6 printable ASCII characters without space or quote, and no command name | It travels in an SMS and through the parser, which would take a command name for the command |
| No [help-loop guard](#in-reperio) | `fmd lock Please help, ring me` must lock the phone |
| The 10 minutes are kept in memory, and their end is not announced | A restart costs one more password; no SMS spent on it |
| `locate` sends at most the first position and one better one | Each answer costs an SMS ([search](linux-mapping.md#quick-fix-first)) |
| Answers use only the SMS alphabet and at most 160 characters, except `help`, and never begin with `fmd` | One SMS each; no answer can come back as a command |
| `gps`, `bluetooth` and `ringermode` without an argument answer the state in the words used after setting it | One wording to learn |
| `stats` answers up to two addresses, one per connection (Wi-Fi, cable, Bluetooth, VPN, mobile data, and as "Network" any other that has the default route; IPv6 only without IPv4), and network names without the BSSID, the one in use first, then the strongest | A name tells a person where the phone is; three times as many fit |
| `bluetoothscan` answers names, connected devices first, then the nearest, and only counts devices without a name; upstream lists addresses too | The address of a nameless device says nothing and mostly changes all the time |
| As many names as fit into one SMS, then "and 5 more"; a name is cut at 32 characters, and what the SMS alphabet lacks becomes the plain letter or `?` (`sms/alphabet.py`) | Names come from strangers and may hold anything |
| An SMS runs once and only within a day of being sent | Without a messaging app it stays on the modem and is listed at each start |

Limits: a sender number can be forged. A forger can ring or lock the
phone or switch things, but the answer goes to the real number. The
password stays readable in the messaging apps of both phones. Wrong
passwords are not counted; each guess costs an SMS and shows in the
phone's messaging app. As upstream, `bluetoothscan` does not turn
Bluetooth on and says so when it is off or the phone finds no adapter;
`bluetooth` gives the same state. A scan takes about ten seconds,
and the next SMS command waits for it.

# Transports

| Transport | How | Who may send |
|---|---|---|
| SMS | SMS with `fmd ...` | numbers on the allowlist; any number that sends the correct password, which puts it on a temporary allowlist that expires[^sms] ([in Reperio](#over-sms)) |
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
| `time` | string | the same instant as text; Reperio writes Java's `Date.toString()` shape in UTC, `Mon Dec 15 12:00:00 UTC 2025`; ignored when parsing |

Field names are the serialised ones (`heading`, `bat`, `date`
differ from the Kotlin property names). `encodeToJson()` always writes
`provider`, `lat`, `lon`, `bat`, `date` and `time` and leaves out
optional fields that are null[^location]; Reperio requires exactly those
five (not `time`) when parsing. `time` is `Date(timeMillis).toString()`
upstream[^location]; the web interface requires it
(`web/src/lib/api.ts`) and runs `new Date(loc.time)` on export
(`SettingsModal.tsx:52`)[^web], so Reperio writes it. Java's own shape
is used because JavaScript parses it and it matches upstream; the zone
is fixed to UTC so the text does not depend on the phone's locale. The
web client's type and CSV export read `bearing`, not `heading`
(`api.ts`, `SettingsModal.tsx:56`)[^web]: an inconsistency inside
upstream; the field stays `heading`. The exact `provider` strings the
web interface knows were not collected.

# Picture (plaintext of a `picture` item)

JSON `{ "raw64": <Base64 image>, "mimeType": <string> }`[^picture]. The
web interface always renders `data:image/jpeg;base64,...` and ignores
`mimeType` (`web/src/components/modals/PhotosModal.tsx:107`)[^web], so
pictures must be JPEG to show there.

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
[^sms]: `SmsTransport.kt`, `receiver/SmsReceiver.kt`, `commands/CommandHandler.kt`, `database/TempPhoneNumber.kt`, fmd-android `39b8e003`.
[^zero]: `mobile` and `fixed_line` patterns that match a leading 0 in countries without a trunk 0, and the national prefixes: only Hungary has a longer one with 0, 06 (metadata 9.0.46; read 2026-12-30).
[^splitter]: `commands/StringSplitter.kt`, fmd-android `39b8e003`.
[^parser]: `commands/CommandParser.kt`, fmd-android `39b8e003`.
[^web]: fmd-server `294e4953`, `web/src/lib/api.ts`, `components/modals/SettingsModal.tsx`, `components/modals/PhotosModal.tsx`.
