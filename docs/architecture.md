---
type: Design
title: Proposed architecture
description: How Reperio is cut - a protocol core without GTK, a device service that runs commands, a GTK window for setup and state, later a controller - with module jobs, secrets and tests. A proposal, no code exists.
tags: [architecture, design, modules, testing]
status: draft
generated: { by: claude-code/2.1.358, at: 2027-01-01T19:22:00Z }
---

# Summary

One GTK application (`de.nexumia.Reperio`, Python, GTK4/libadwaita
like the other apps) that can run without a window. The parts that
speak FMD know nothing about GTK, so they are tested against a real FMD
Server without a display.

```
            FMD Server  <---- browser (FMD web interface)
                ^
   HTTP         |         push / poll
                v
  +---------------------------+
  |  fmd/      protocol core  |  crypto, api, items
  +---------------------------+
  |  device/   device client  |  loop, wake-up, commands/
  +---------------------------+
  |  ui/       window         |  setup, main page, prefs
  +---------------------------+
     GeoClue  sound  lock  NetworkManager  keyring
```

# App id and nightly build

The stable app id is `reperio.APP_ID`. At run time the app uses
`reperio.app_id()`: Flatpak's `FLATPAK_ID`, which is
`de.nexumia.Reperio.Devel` in the nightly build, or the stable id
outside a Flatpak. It is the `GApplication` id (the only bus name the
`.Devel` sandbox may own), the UnifiedPush connector's service name, the
icon and release notes in the About dialog and in What's New, the folder
of `whats-new.json` (data dir, the last version the user has had) and the
autostart entry; the nightly window gets the `devel` style class. Settings,
other data and keyring entries keep `APP_ID`; inside a Flatpak they are separate per app id
anyway. The manifest installs the files in `data/`, named after the
stable id, under `${FLATPAK_ID}` and rewrites the id in the desktop
file, metainfo and D-Bus service file when `PROFILE=development`, as in
phosh-toolkit's "Apps without meson"
([Flatpak workflow](../../phosh-toolkit/docs/flatpak-workflow.md)).
In that build it also writes `share/${FLATPAK_ID}/build-label`;
`reperio.version_label()` appends it to the version, e.g.
`0.4.0 (main · 8534d2c)`, for the About dialog and the version in
problem reports. Without the file (stable build, outside a Flatpak) it
is the plain version.

# Modules

One job per file ([code structure](../../phosh-toolkit/docs/code-structure.md)).

| Module | Job |
|---|---|
| `fmd/crypto.py` | key schedule, seal/open, item encryption ([protocol](fmd-server-protocol.md)); pure functions on bytes |
| `fmd/api.py` | the REST calls and their errors ([API](fmd-server-api.md)); no crypto |
| `fmd/account.py` | register, login, token refresh, passphrase change, deletion: joins crypto and api; its errors are messages for the user |
| `fmd/keys.py` | `K_master` and `K_pwk` in the keyring, behind `KeyStore`; takes any object with the methods of the toolkit's `Keyring` |
| `fmd/items.py` | location and picture JSON, command text ([formats](fmd-commands.md)) |
| `fmd/wire.py` | an encrypted item between `crypto.SealedItem` and the API's JSON object (hex id, Base64) |
| `device/loop.py` | download, replay check, dispatch, delete, upload answers |
| `device/follow_ups.py` | runs what a command still does after its `run()` returned, beside the cycle |
| `device/state.py` | the last accepted command time in a small JSON file |
| `device/wakeup/` | `poll.py`, `resume.py` (the tries after a suspend) and `unifiedpush/` (`connector.py`, `distributor.py`, `push.py`: the Push setting, registration, FMD push URL; `ending.py`: ends given-up registrations; `summary.py`: its effect and details in words); each only says "check now" ([wake-up](linux-mapping.md#wake-up)) |
| `device/commands/` | the contract and the registry in `__init__.py`; one file per command: `available()` with a reason, `run(args)` |
| `device/sms/` | commands by SMS ([below](#sms-transport)): `transport.py`, `access.py`, `handled.py`, `replies.py`, `alphabet.py`, `service.py` |
| `device/parser.py` | command line to command, arguments and PIN ([rules](fmd-commands.md#in-reperio)) |
| `sms_runner.py` | the SMS setting and its running `SmsCommands`, for `client.py` ([below](#sms-transport)) |
| `setup/` | `config.py`: server address and username in `account.json` (config dir), the hosted server; `saved.py`: that file together with the keys in the keyring ([below](#secrets)); `connect.py`: register or sign in, error texts; `appearance.py`: the style in `appearance.json`; `sms_config.py`: SMS commands in `sms.json`. No GTK |
| `ui/` | setup pages (`welcome.py`, `account_page.py`); the main page `ready.py` with `hero.py` (its states, shown by the toolkit's `Headline`) and `commands_group.py` (rows; `test_button.py` Test/Stop, `silent_mode.py` the silent mode dialog); `keys_left.py`, the banner of both without an account; `preferences.py` with `sms_group.py` and `sms_dialogs.py`; `text.py` (times in words) ([design](design.md)) |
| `controller/` | later: device list, map, send command |

`fmd/` is the candidate for a shared module only if a second app
needs it ([toolkit rule](../../phosh-toolkit/docs/decisions/code-reuse.md)).

# Command contract

Each command reports whether it can run on this phone and why not
(missing permission, missing service, not supported). The main page
shows which commands work, in plain words, and logs the reason, because the web interface cannot show it
([backend reuse](fmd-backend-reuse.md#limits-of-compatibility)). An
unknown or unavailable command is deleted from the server and logged,
never left to be retried forever.

As built (`device/commands/__init__.py`): a command is any object with
`available()` answering `(True, "")` or `(False, reason)`, cheap and
not blocking, and `run(args)` answering a list of `items.Location`,
`items.Picture` or `TextAnswer` (or nothing); `args` is the tuple of
`device/parser.py`. A `TextAnswer` holds what was found, not words: a
`State` (`MISSING` when the thing is not there), the `Network` of `stats`, the `Devices` of `bluetoothscan`.
`sms/replies.py` words it for one SMS. FMD Server carries no text, so the
loop drops it with an info line, and it does not run a command that has
`text_only = True`, because a scan would hold up the cycle for nothing. An answer that takes longer is a `FollowUp` in that
list ([below](#answers-after-the-cycle)). `Registry.register(name, command)` takes only names
the parser knows, `status()` gives the main page its list.
`device/commands/defaults.py` registers `locate`, `ring`, `lock`,
`flash`, `ringermode`, `gps` and `bluetooth` (these two through
`device/commands/switch.py`), `stats` and `bluetoothscan` on the services in `reperio/platform/` (D-Bus calls from the worker
thread, the location portal on the main loop); which mechanism each
uses and what was checked on the phone is in
[Linux mapping](linux-mapping.md#commands).

# Device loop

As built (`device/loop.py`, `device/wakeup/poll.py`); the wire side is
in [protocol](fmd-server-protocol.md#replay-protection-for-commands).
`device/service.py` (`Service`) owns the `Loop` and runs the `Poller` in
a daemon thread; `reperio/client.py` (`Client`) starts it for the saved
account, from the application at start-up and from the window after the
setup, and logs out under `Loop.lock`.

One cycle, `Loop.run_once()`:

1. `GET /data/command`, sorted by time.
2. Per item: a malformed one, one not newer than the last accepted
   time and one that does not decrypt are deleted and not run.
3. An item that decrypts is accepted: its time is written to
   `device/state.py` (synced to disk) **before** anything runs, so a
   crash costs that command and can never run it twice.
4. The text is parsed and handed to the registered command. No command
   of that name, `available()` saying no, a text that does not parse,
   or `run` raising: logged, no answer.
5. The command is deleted from the server, then its answers are
   encrypted (`location`, `picture`) under the device's clock and
   uploaded. The upload is tried even when the delete failed.

Failures:

- An error of the server or the network ends the cycle; the next one
  sees what is left. A command that already ran is then refused by its
  time and deleted. An answer whose upload failed is lost: the
  controller sends the command again (nothing queues answers).
- `Loop.check_now()` is what a wake-up calls. It turns `ApiError`,
  `AccountError` and `OSError` into `wakeup.CheckFailed` and changes
  nothing else: no key is dropped and nothing is deregistered, also not
  on `Forbidden`, which means the passphrase was changed on another
  device. After `Forbidden` or `Locked` it asks for a wait of 11
  minutes, longer than the server's lock (`DURATION_LOCKED_SECS`, 10
  minutes, `user/access.go` at `294e4953`), so that a device with an
  outdated `K_pwk` never keeps the account locked for its owner.
- One cycle runs at a time, under `Loop.lock`. Logging out takes the
  same lock, so no cycle runs beside it. Inside a cycle `Account.call`
  is used from one thread only. `Account` itself is safe beside calls
  of other threads (see [secrets](#secrets)).
- After each good check `Service` reads the server messages
  (`GET /messages`), keeps the last 20 for the main page and deletes
  them on the server, as FMD Android does. An answer whose upload
  failed is lost; the controller repeats the command.

Logs hold item ids, the names of FMD's commands, the reason a command
is unavailable and exception types. A command text that does not parse
is not logged at all (it may be a mistyped secret); arguments, answers
and exception messages never are.

`Poller` (`device/wakeup/poll.py`) checks at once and then every 300
seconds. After a failed check it waits twice the interval, doubling per
failure in a row up to 6 times the interval (30 minutes), and never
less than the failure asked for; the first success returns to the
interval. An unexpected exception is logged by type and waits the
maximum. `Poller.run(stop)` blocks in a thread of its own on a
`threading.Event`; it uses no GLib, and since a cycle blocks (HTTP)
it needs that thread anyway.

A push calls `Service.wake()`: a check in a thread of its own; a wake
during that check runs one more check after it. Checks of the poller
and of wakes are serialised by the loop's lock. After each good check
`Service.after_check` lets the Push setting retry a failed upload of
the push URL.

When the phone wakes from suspend, `platform/sleep.py` calls
`Service.resumed()`: a check in a thread of its own, tried again for
about a minute while the network comes back
([why](linux-mapping.md#suspend)). Another suspend starts the tries anew.
After a refused login (`Forbidden`, `Locked`) the poller and waking check
nothing for one shared pause: 11 minutes, then 20, then 30 per refusal in
a row, on a clock that goes on during suspend. So a phone that wakes often
keeps the account locked no longer than one that stays awake. A check that
worked ends the pause; a push and the user's own check do not wait for it.

## Answers after the cycle

`locate` searches for minutes ([why](linux-mapping.md#quick-fix-first)).
Its `run()` answers a `FollowUp` (`device/commands/__init__.py`) at once,
and `device/follow_ups.py` runs that in a daemon thread of its own, so
the cycle ends and a `ring` sent meanwhile is not held up.

- `post(answer)` uploads one answer under `Loop.lock` and says whether
  it worked. The follow-up decides whether to try again.
- One follow-up per command name: the same command again replaces the
  running one, whose later answers are dropped.
- `Service.stop()` calls `Loop.stop()`, which ends them all. A post that
  waits for the lock during a logout checks this once it has the lock
  and uploads nothing.
- `Locked`, `Forbidden` and `NotLoggedIn` end the follow-up, so that it
  adds at most one failed login to a locked account.
- Follow-ups live in memory only. When the app ends, the search is gone;
  what was posted stays.

# SMS transport

`SmsRunner` (`sms_runner.py`), owned by `Client`, runs `SmsCommands`
(`device/sms/service.py`) while `sms.json` says so. It needs no account
and no keyring: `Client.start_saved()` starts it before the keyring is
asked, so commands by SMS arrive while its password prompt is open, and
signing out leaves it running. The `Service` and SMS share the client's
one command registry (`Client.commands`), so **Stop Ringing** ends a ring
from either.

The process stays without a window, and the autostart entry in place,
for an account or for SMS commands somebody may send (`Client.needed`);
switched on without a number and password they keep nothing alive.
`Client.sms_reachable` also asks for a modem and answers None while that
is not known. A missing modem does not end the process: ModemManager may
find it later.

1. `platform/sms_modem.py` reads each received SMS on the main loop
   ([why at once](linux-mapping.md#sms-transport)).
2. `SmsTransport.received()` drops what does not begin with the keyword,
   without a log line, and queues the rest for one worker thread.
3. An SMS older than a day, or one that `handled.py` knows (a hash of
   sender and time in `sms-handled.json`), does not run. It is
   remembered before it runs. If that file cannot be written, the
   command runs all the same.
4. `access.py` decides ([rules](fmd-commands.md#over-sms)), the command
   runs, `replies.py` words the answer. A `FollowUp` runs in a
   `FollowUps` per number with `few=True`.

A command from the server can run at the same time as one by SMS, as it
always could beside **Test**. An answer that ModemManager refuses is
logged and lost, except that a position search tries again with its next
answer. Logs never hold numbers, texts, passwords or answers; info lines
of `reperio` go to the journal (`main.py`).

# Secrets

| Secret | Where |
|---|---|
| `K_master`, `K_pwk` | `phosh_toolkit.keyring` (libsecret); in the Flatpak libsecret's file in the app's data folder, its key from the Secret portal, which gnome-keyring serves from the login keyring ([secrets after boot](linux-mapping.md#secrets-after-boot)) |
| access token | memory; fetched again with `K_pwk` |
| passphrase | never stored |
| SMS password | salted scrypt hash in `sms.json` (mode 0600), so that commands by SMS need no keyring |
| last accepted command time | settings file (`device/state.py`: JSON, mode 0600, the caller gives the path); losing it weakens replay protection ([protocol](fmd-server-protocol.md#replay-protection-for-commands)) |

After a reboot the device client starts only with the user session,
after the login at the greeter, and PAM has unlocked the login keyring
by then; the lock screen does not lock it again. With a locked login
keyring the lookup opens gnome-keyring's password prompt and waits; when
the prompt is dismissed, the service stays, notifies and asks again only
when the user does
([secrets after boot](linux-mapping.md#secrets-after-boot)). Logs and
problem reports never contain keys, tokens, coordinates or command
arguments.

As built (`fmd/account.py`, `fmd/keys.py`):

- The keyring entries are `master-key` and `password-key` of schema
  `de.nexumia.Reperio`, each 32 bytes as Base64. Server address and
  username are not secrets and are not kept there; the caller passes
  them in. A missing or damaged entry reads as "not logged in"
  (`NotLoggedIn`). At start, `KeyStore.available()` tells that from a
  keyring that could not be asked (`KeyringUnavailable`).
- `Client.start_saved()` is the only reader of the saved account. Calls
  during a read share it, so the application's start and its window open
  one password prompt, not two. `Client.locked` keeps the process alive
  without a service.
- Without a Secret Service or Secret portal the toolkit keeps secrets
  in memory for the session, so the phone stops being findable at the
  next start until the user enters the passphrase again. The main page
  says so (`Client.session_only`, [design](design.md#main-page)). The
  copy is in one `Keyring` object, so the account form signs in with the
  client's `KeyStore`, not one of its own.
- `Account.call(request, *args)` is the only way to an authenticated
  call: it adds the token and, on 401, logs in again with `K_pwk` and
  repeats the call once. A token that was fetched for this very call is
  not replaced again; no other error is retried, 423 included. Several
  threads share one new login.
- Passphrase change, deletion and logout take the lock of that new
  login (issue #29). A call of another thread that gets 401 while the
  server revokes every session for a passphrase change waits for the
  change's new token instead of logging in with the old `K_pwk` (403,
  and one step towards the lockout). Logout and deletion wait for a
  login in flight, so its session is revoked too and no token stays in
  memory.
- A passphrase change stores the new `K_pwk` only after the server
  accepted. If the answer is lost, the old key is refused (403) at the
  next login and the user logs in with the new passphrase; `K_master`
  stays valid either way.
- Whether the current passphrase is asked before a change or a deletion
  is the UI's decision; the server needs only a valid token. Delete
  Account does not ask for it ([design](design.md#preferences)).
- `Client.delete_account()` asks the server first, under the loop's
  lock, and only then does what logging out does; after an error the
  service, the keys and the push registration are as before. A 404 is an
  error too, not "already deleted": a proxy whose server is down may
  answer it, and the account would be called deleted while it exists.
  The message then points to Sign Out. While the keyring is locked no
  service runs and the server cannot be asked: `KeyringUnavailable`.
- `Client.log_out()` while no service runs (locked keyring) ends the push
  registration of the earlier run from `push.json`
  (`Push.forget_here()`), before it touches the keys, whose removal may
  open the password prompt. The server keeps the push URL, which cannot
  be cleared without the keys.
- A keyring that stays locked keeps the keys at Sign Out (issue #99).
  `KeyStore.clear()` reports that and does not try the second key after a
  refusal, so there is one password prompt. `account.json` notes it as
  `keys_left`, set before the keys are touched, so that it is right also
  when the process ends during the prompt, and taken back once both are
  gone. The pages without an account show a banner with **Remove**
  (`Client.keys_left`, `Client.remove_left_keys()`,
  [design](design.md#setup)). Nothing else tries again, not even a start:
  each try can open the prompt. A sign-in whose keys the keyring takes
  replaces the old ones and ends the note; one started during the removal
  waits for it, as for a Sign Out.
- When the keyring refuses the keys of a sign-in, `account.json` notes
  the account as `session_only`, and the next start takes it for no
  account without reading the keyring: keys there belong to an earlier
  account. That covers keys left by versions without the `keys_left` note
  too, though nothing says those are there. Signing out of such an account
  notes `keys_left` only when the keyring took one of its keys or the note
  was there before: without a keyring service the banner would otherwise
  stay for good.
- Sign Out empties the window at once, but its worker can go on: for up
  to 10 s per call to the distributor, for the server's timeouts, and as
  long as the keyring's password prompt is open. `Client.sign_in()`, which
  the account form calls in its own worker, waits for that before it asks
  the server or stores anything; the form shows its spinner meanwhile.
  Otherwise the old sign-out removes the new account's keys (issue #101).
  Leaving the form or closing the window during that wait gives the
  sign-in up; one that already talks to the server goes on.
- A registration whose distributor is not running at Sign Out stays in
  `push.json` as still to end, and `Client` tries again without an
  account ([UnifiedPush](linux-mapping.md#unifiedpush-on-the-phone)).
- Errors for the user are `AccountError` (invalid username, passphrase
  that is not Unicode text, account of an incompatible client, master
  key that does not open, not logged in). They are raised outside the
  `except` block that saw the cause, so no traceback chain leads to a
  `UnicodeEncodeError` holding the passphrase.

# UI

Rules: [adaptive libadwaita](../../phosh-toolkit/docs/adaptive-libadwaita.md),
[design](../../phosh-toolkit/docs/design.md).

- First run: server address, then "Create Account" or "Use Existing
  Account", username and passphrase, with the warning that the
  passphrase cannot be recovered and is needed on another device when
  the phone is lost.
- Main page: state (registered as, last contact, wake-up method), a
  list of commands with "available" or the reason, a "Test" action that
  runs locate and ring locally (FMD's in-app transport).
- No destructive action in easy reach; "Delete Account" lives in
  preferences and asks first, since it cannot be undone.

## Closed pages

GTK and PyGObject would keep every closed page and dialog until the app
quits ([why](../../phosh-toolkit/docs/closed-pages.md)), and Reperio runs
for weeks. The window follows its navigation view and dialogs with one
`phosh_toolkit.closing.Closer`, which empties them once they are closed.
For code in `ui/` that means:

- Pages are replaced with the `Closer`'s `replace()`, never with
  `nav.replace()`. It also moves the focus from the old page to the new
  one; the focus in an open dialog stays there.
- An answer that comes late (`tasks.run`, the client's `done`, a timer)
  asks `closing.closed(self)` before it touches a widget. What it says
  besides still counts: a sign-in that worked after Back sets the account
  up, a test that ended shows its toast.
- A group that its own rows call connects them with `widgets.weakly()`
  (`SmsGroup`; it held the preferences).
- `tests/test_closed_pages.py` opens and closes each page and dialog of
  the app and its window; a new one gets its case there. It watches GTK's
  objects (`widget.weak_ref()`).

The app runs on without its window, so a closed window is freed too
(`Closer.free_window()`): it loses its pages, its actions and `_nav`,
`_toasts` and the like. What the client or a page still tells it asks
`closing.closed(self)` in `Window`; a sign-in that worked still sets the
account up. The window lets go of the client in `unrealize`, not in
`destroy`, which GTK 4 emits only for a window that nothing holds.

Not freed: what libadwaita 1.5 keeps of any closed `Adw.PreferencesDialog`
(its own inner widgets, tried with an empty one).

# Tests

```sh
scripts/check.sh
```

The command of the CI job `test`, to run before every push: installs
missing apt packages, fetches phosh-toolkit at the commit the manifest
pins into `.phosh-toolkit/`, installs `requirements*.txt` into
`.check-venv/`, validates the metadata and runs the tests. Arguments go
to pytest (`scripts/check.sh tests/test_wire.py`). Tests that did not run
are listed at the end with the reason. Runs side by side in one checkout
work: one at a time prepares `.phosh-toolkit/`, installs the apt packages
and prepares `.check-venv/`, under locks on these two folders. Runs in
two checkouts can still meet at apt's own lock. The tests run through the
pinned toolkit's `scripts/test-session.sh`: own session bus, virtual
display and an empty private `XDG_RUNTIME_DIR`, so the command can also
run inside a desktop or Phosh session. Never call `dbus-run-session`
alone there
([why](../../phosh-toolkit/docs/check-command.md#the-session-of-the-tests)).
Shared description:
[check command](../../phosh-toolkit/docs/check-command.md).

| Level | What |
|---|---|
| Crypto vectors | fixed username, passphrase, salt, id and time with expected bytes; made once with upstream's implementation and recorded with the commit they came from |
| Against a real server | CI starts the FMD Server container; register, push URL, post a command as controller, device loop answers, controller decrypts the location |
| Commands | each `run` against a fake of its D-Bus service |
| UI | screenshots at 360×720 and desktop ([screenshot testing](../../phosh-toolkit/docs/screenshot-testing.md)) |
| Manual, before a release | the stock web interface locates and rings the phone |

The server fixture exists: `tests/fmd_server.py` (`fmd_server`, session
scope) starts `registry.gitlab.com/fmd-foss/fmd-server` on a random
localhost port, waits for `GET /api/v2/version` and removes the
container afterwards. Tests using it carry `@pytest.mark.server`
(`tests/test_fmd_server.py` is the first). Without a Docker daemon or the
image they skip locally and fail when `CI` is set. No server configuration is needed:
the empty `RegistrationToken` default accepts any registration
(`config.example.yml` at `294e4953`). The image, tag `0.17.1` pinned by
digest, is the `FROM` line of `tests/fmd-server/Dockerfile`, which the
fixture reads and Dependabot (`docker`) updates
([dependency rule](../../phosh-toolkit/docs/dependency-updates.md)). The
CI job `test` pulls it (in `scripts/check.sh`) and runs every test; no
extra job, so the ruleset is unchanged.

`tests/fake_fmd.py` (`fake_fmd`) is the account part of the server in
memory, written from the behaviour of upstream's handlers: status
codes, sessions, lockout counter. `tests/test_account_server.py` runs
one account life (register, logout, login from a fresh keyring, token
replaced after revocation, passphrase change, delete) against the fake
and, with the marker `server`, against the container, so the same
steps show that fake and server agree. `tests/transport.py` is the
urllib transport both use.

The device loop has unit tests on fakes (`tests/loop_fakes.py`:
account, API, state and a command in memory) and
`tests/test_loop_server.py` against the container: the device
registers, a second login to the same account (what the web client is)
posts an encrypted `locate`, one cycle runs a test-only command that
answers a fixed location, the controller downloads and decrypts it;
the same item posted again and a command with an older time are
deleted and not run. The controller's side exists only in
`loop_fakes.py`, as far as that test needs it.

## In the shipped runtime

`scripts/check.sh` tests on Ubuntu's GTK 4.14, libadwaita 1.5 and Python
3.12; users get the GNOME 51 runtime (GTK 4.24, libadwaita 1.10, Python
3.14). CI therefore runs the suite a second time inside the built Flatpak,
on x86_64 and aarch64: `runtime-tests: require` in
`.github/workflows/ci.yml`; a failure fails *Flatpak OK*. By hand, with the
stable app installed from a build of the same commit:

```sh
../phosh-toolkit/scripts/test-in-runtime.sh de.nexumia.Reperio
```

How it works:
[tests in the shipped runtime](../../phosh-toolkit/docs/runtime-tests.md).
What a test has to observe here:

- The runtime has neither `docker` nor `git`. Tests with the marker
  `server` or `git` are skipped there (`tests/conftest.py`), and only
  there: in the job `test` they still fail when it is missing.
- The app's own metainfo is installed and wins over the source tree's. A
  test with release notes of its own puts them in front through
  `XDG_DATA_DIRS` (`tests/test_whats_new.py`).
- The nightly app (`.Devel`) fails tests that expect the stable app id;
  CI uses the stable one.
- libadwaita moves the focus into a dialog some frames after it is mapped.
  A test that sets the focus in a dialog waits for that first
  (`tests/test_closed_pages.py`); a fixed wait may pass without a frame.
- PyGObject 3.56 on Python 3.14 warns of its own use of `asyncio` on every
  turn of the main loop. `pytest.ini` ignores that one warning: recording it
  stopped the frames for up to 0.65 s.
- A segmentation fault (exit code 139) with `gtk_icon_theme_lookup_icon` at
  the top of the C stack is a race in GTK 4.24.2, not the app or the test:
  GTK loads icons in threads, and when such a thread drops the last
  reference to one, the main thread can still find it in the icon cache
  while it is being freed. Seen once in CI (aarch64) and reproduced without
  Reperio; GTK's `main` had the same code on 2027-01-01. Run the job again.
  Any other crash is not this one.

# Order of work

Follows the [roadmap](roadmap.md): crypto with vectors, API and
account, device loop with polling and `locate`, `ring`, the window,
then wake-up, `lock`, `stats`. Each step is an issue.
