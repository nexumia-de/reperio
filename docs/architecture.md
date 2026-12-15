---
type: Design
title: Proposed architecture
description: How Reperio is cut - a protocol core without GTK, a device service that runs commands, a GTK window for setup and state, later a controller - with module jobs, secrets and tests. A proposal, no code exists.
tags: [architecture, design, modules, testing]
status: draft
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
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
  |  ui/       window         |  setup, state, (controller)
  +---------------------------+
     GeoClue  sound  lock  NetworkManager  keyring
```

# Modules

One job per file ([code structure](../../phosh-toolkit/docs/code-structure.md)).

| Module | Job |
|---|---|
| `fmd/crypto.py` | key schedule, seal/open, item encryption ([protocol](fmd-server-protocol.md)); pure functions on bytes |
| `fmd/api.py` | the REST calls and their errors ([API](fmd-server-api.md)); no crypto |
| `fmd/account.py` | register, login, token refresh, passphrase change, deletion: joins crypto and api; its errors are messages for the user |
| `fmd/keys.py` | `K_master` and `K_pwk` in the keyring, behind `KeyStore`; takes any object with `store`, `lookup`, `clear` |
| `fmd/items.py` | location and picture JSON, command text ([formats](fmd-commands.md)) |
| `device/loop.py` | download, replay check, dispatch, delete, upload answers |
| `device/wakeup/` | `poll.py`, later `unifiedpush.py` or `ntfy.py`; each only says "check now" |
| `device/commands/` | one file per command: `available()` with a reason, `run(args)` |
| `device/parser.py` | command line to command and arguments |
| `ui/` | setup pages, state page, preferences |
| `controller/` | later: device list, map, send command |

`fmd/` is the candidate for a shared module only if a second app
needs it ([toolkit rule](../../phosh-toolkit/docs/decisions/code-reuse.md)).

# Command contract

Each command reports whether it can run on this phone and why not
(missing permission, missing service, not supported). The state page
lists exactly that, because the web interface cannot show it
([backend reuse](fmd-backend-reuse.md#limits-of-compatibility)). An
unknown or unavailable command is deleted from the server and logged,
never left to be retried forever.

# Secrets

| Secret | Where |
|---|---|
| `K_master`, `K_pwk` | Secret Service through `phosh_toolkit.keyring` |
| access token | memory; fetched again with `K_pwk` |
| passphrase | never stored |
| last accepted command time | settings file; losing it weakens replay protection ([protocol](fmd-server-protocol.md#replay-protection-for-commands)) |

A locked keyring after boot would stop the device client before the
first unlock of the phone; to verify how the keyring behaves on Phosh
with a lock screen PIN. Logs and problem reports never contain keys,
tokens, coordinates or command arguments.

As built (`fmd/account.py`, `fmd/keys.py`):

- The keyring entries are `master-key` and `password-key` of schema
  `de.nexumia.Reperio`, each 32 bytes as Base64. Server address and
  username are not secrets and are not kept there; the caller passes
  them in. A missing or damaged entry reads as "not logged in"
  (`NotLoggedIn`), which is also what a locked keyring looks like:
  `phosh_toolkit.keyring` answers `None` for both.
- Without a Secret Service the toolkit keeps secrets in memory for the
  session, so the phone stops being findable at the next start until
  the user enters the passphrase again. The setup page has to say so
  (nexumia-de/phosh-toolkit#97 lets an app ask the keyring).
- `Account.call(request, *args)` is the only way to an authenticated
  call: it adds the token and, on 401, logs in again with `K_pwk` and
  repeats the call once. A token that was fetched for this very call is
  not replaced again; no other error is retried, 423 included. Several
  threads share one new login.
- A passphrase change stores the new `K_pwk` only after the server
  accepted. If the answer is lost, the old key is refused (403) at the
  next login and the user logs in with the new passphrase; `K_master`
  stays valid either way.
- Whether the current passphrase is asked before a change or a deletion
  is the UI's decision; the server needs only a valid token.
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

# Tests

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
(`tests/test_fmd_server.py` is the first). Without docker they skip
locally and fail when `CI` is set. No server configuration is needed:
the empty `RegistrationToken` default accepts any registration
(`config.example.yml` at `294e4953`). The image, tag `0.17.1` pinned by
digest, is the `FROM` line of `tests/fmd-server/Dockerfile`, which the
fixture reads and Dependabot (`docker`) updates
([dependency rule](../../phosh-toolkit/docs/dependency-updates.md)). The
CI job `test` pulls it and runs every test; no extra job, so the
ruleset is unchanged.

`tests/fake_fmd.py` (`fake_fmd`) is the account part of the server in
memory, written from the behaviour of upstream's handlers: status
codes, sessions, lockout counter. `tests/test_account_server.py` runs
one account life (register, logout, login from a fresh keyring, token
replaced after revocation, passphrase change, delete) against the fake
and, with the marker `server`, against the container, so the same
steps show that fake and server agree. `tests/transport.py` is the
urllib transport both use.

# Order of work

Follows the [roadmap](roadmap.md): crypto with vectors, API and
account, device loop with polling and `locate`, `ring`, the window,
then wake-up, `lock`, `stats`. Each step is an issue.
