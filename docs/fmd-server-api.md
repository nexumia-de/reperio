---
type: Reference
title: FMD Server REST API v2
description: The HTTP API of FMD Server that a device client or controller uses - endpoints, JSON bodies, status codes, sessions, lockout, limits, server messages and the push wake-up.
resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/master/backend/openapi-v2.yaml
tags: [fmd, api, rest]
generated: { by: claude-code/2.1.347, at: 2026-12-15T18:00:00Z }
sources:
  - id: openapi
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/backend/openapi-v2.yaml
  - id: apiv2
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/backend/apiv2.go
  - id: api
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/backend/api.go
  - id: access
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/user/access.go
  - id: userrepo
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/user/user_repository.go
  - id: config
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/config.example.yml
  - id: downloader
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/net/ServerCommandDownloader.kt
---

# Summary

Base path `<server>/api/v2`, JSON bodies, errors as plain text.
Fields ending in `64` are Base64. Authenticated calls send
`Authorization: Bearer <accessToken>`[^openapi]. What is inside the
encrypted fields: [protocol](fmd-server-protocol.md). API v2 carries
only protocol v2. The server also serves a Swagger UI of this
description (`backend/swagger-ui`).

# Endpoints

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /account/{name}/salt` | no | salt and protocol version of an account |
| `POST /account/login` | no | access token and sealed master key |
| `POST /account/register` | no | create the account, logged in at once |
| `POST /account/logout` | yes | revoke this token |
| `DELETE /account` | yes | delete the account and its data |
| `GET /account/push_url` | yes | read the push URL |
| `POST /account/push_url` | yes | set the push URL (`""` clears it) |
| `POST /account/password` | yes | new salt, auth key and re-sealed master key; revokes all sessions, returns a new token |
| `GET /data/{type}` | yes | all items of `command`, `location` or `picture` |
| `POST /data/{type}` | yes | add items |
| `DELETE /data/{type}/all` | yes | delete all items of the type |
| `DELETE /data/{type}/{id}` | yes | delete one item by its 32-hex-digit id |
| `GET /messages` | yes | messages from the server to the account |
| `DELETE /messages/{id}` | yes | delete one message (UUID) |
| `GET /tileServerUrl` | no | map tile URL template the web interface uses (plain text body)[^apiv2] |
| `GET /version` | no | server version, may start with `v` (plain text body, not JSON)[^api] |

Routes as registered in `apiv2.go`[^apiv2].

# Bodies

```
SaltResponse      { salt64, protoVersion }
LoginRequest      { username, passwordHash64, sessionDurationSeconds }
LoginResponse     { accessToken, encMasterKey64 }
RegisterRequest   { username, salt64, protoVersion, passwordHash64,
                    encMasterKey64, registrationToken }
RegisterResponse  { accessToken }
PushUrl           { url }
PasswordRequest   { newSalt64, newPasswordHash64, newEncMasterKey64 }
PasswordResponse  { accessToken }
Data              { items: [ { clientItemIdHex, unixMillis, ciphertext64 } ] }
Messages          { messages: [ { uuid, unixMillis, code, text } ] }
```

- `passwordHash64` is `K_auth`, not a hash of it.
- `encMasterKey64` is `C_master` (IV included).
- `protoVersion` is `2` for new accounts. For an account on the old
  protocol the salt call answers `1` and `encMasterKey64` is empty;
  such an account must use API v1, which Reperio does not implement.
- `registrationToken` must be present; empty when the server asks for
  none (`RegistrationToken` in the server configuration[^config]).
- Usernames match `^[-_a-zA-Z0-9]{1,64}$`[^userrepo].

# Status codes

| Code | Where | Meaning |
|---|---|---|
| 400 | all | invalid JSON, invalid username, username taken, invalid Base64 in a register field, user creation failed, bad Authorization header[^apiv2] |
| 401 | authenticated calls | token invalid or expired: log in again |
| 401 | register | registration token wrong |
| 403 | login | wrong credentials |
| 404 | salt, login, delete item | account or item not found |
| 423 | login | account locked |
| 500 | data, messages, register | server failure |

In Reperio, `fmd/errors.py` has one error class per code above. What
the transport (`phosh_toolkit.http`) reports before or instead of an
answer of FMD Server gets its own class, and its kind wins over a
status (issue #16): a client certificate asked for
(`CertificateRequired`, also when a proxy's certificate page answers
400 or 403, so it is never shown as a wrong passphrase), a proxy that
wants its own login (`ProxyLogin`, with the page to open), a failed
TLS handshake (`SecureConnectionFailed`), a cancelled request
(`Cancelled`) and no answer (`NetworkError`). The setup form says each
in its own words.

# Sessions and lockout

- The client asks for a session length in `sessionDurationSeconds`.
  The server's constants are 15 minutes default and one week
  maximum[^access]: `0` gives the default, anything above the maximum
  is cut to it (`CreateNewAccessToken`). Reperio asks for the maximum.
- Register and the passphrase change answer a token of the default 15
  minutes, whatever the client would like[^apiv2].
- Sessions live in the server's memory: a restart of the server ends
  all of them[^access].
- Logout revokes the one token; the passphrase change and the deletion
  of the account revoke all of the account's tokens[^userrepo].
- After 7 failed logins an account is locked for 10 minutes; each
  further failure extends the lock[^access]. The server then stores a
  message with code 2 for the account.
- Request bodies are limited to 15 MB (`backend/api.go`).

A device client must expect 401 at any time, log in again with the
stored `K_pwk` and repeat the call once. FMD Android retries a failed
command download up to three times, one and two seconds apart, and does
not retry on 423[^downloader].

# Server messages

Plain (not encrypted) notes from the server to the clients. The list
is wrapped as `{"messages": [...]}`, not `items` like the data calls:
`messageResponse` with `json:"messages"` in `apiv2.go`[^apiv2] and
`MessagesResponse(val messages: List<ServerMessage>)` with
`ServerMessage(uuid: String, unixMillis: Long, code: Int, text: String)`
in fmd-android `39b8e003`[^msgmodel].

| `code` | Meaning | `text` |
|---|---|---|
| 1 | other | free text to show |
| 2 | account locked after failed logins | empty; `unixMillis` is the time |

FMD Android fetches them after each command download and shows a
notification[^downloader]. Whether it deletes them afterwards was not
read.

# Data retention

The server keeps the newest `MaxSavedLoc` locations (default 500) and
`MaxSavedPic` pictures (default 10) per account and prunes on every
upload[^config][^userrepo]. Commands stay until the device deletes
them.

# Push wake-up

When a controller posts an item of type `command`, the server calls
the account's push URL[^userrepo]:

```
POST <push url, with "/UP?" replaced by "/message?">
Content-Encoding: aes128gcm
TTL: 86400
Urgency: high
User-Agent: fmd-server/<version>

{ "message": "fmd app wakeup", "priority": 5 }
```

The body is not encrypted and carries nothing; the header only makes it
look like WebPush so that push servers accept it. The device reacts to
*any* push by downloading its commands. Timeout 10 s, no retry: a
device that misses the push sees the command only at its next poll.
No push URL means no wake-up at all. The `/UP?` rewrite fits Gotify's
UnifiedPush endpoints (`…/UP?token=…`); ntfy endpoints
(`https://<ntfy>/<topic>?up=1`) pass unchanged. Reperio uploads the
distributor's endpoint as it is, as FMD Android does
([wake-up](linux-mapping.md#wake-up)).

# Flows

**Device, first start**: `GET /version` → `POST /account/register`
→ `POST /account/push_url`.

**Device, on wake-up or poll**: `GET /data/command` → for each item
in `unixMillis` order: check, decrypt, run, `DELETE
/data/command/{id}` → `GET /messages` → answers as `POST
/data/location` or `POST /data/picture`.

**Controller**: `GET /account/{name}/salt` → `POST /account/login`
→ `POST /data/command` → poll `GET /data/location` until an item
newer than the command appears.

FMD Android deletes only the commands it skips; one it ran is deleted
as "old" at the next download. Reperio deletes it right after the run
([protocol](fmd-server-protocol.md#replay-protection-for-commands)).
Reperio's loop does not read `/messages` yet.

`DELETE /data/{type}/{id}` answers 404 when no item has that id and 500
when the id is not hex (`deleteSingleDatum2`[^apiv2],
`DeleteSingleDatumV2`[^userrepo]); `POST /data/{type}` refuses a
non-hex id the same way, so every stored id is hex, of any length. The
server accepts a second item with an id it already has (seen with
0.17.1 in `tests/test_loop_server.py`). Both upstream clients write the
id in lower case.

# API v1

Still served under `/api/v1` for old accounts: RSA key pair per
account, password-wrapped private key, one pending command. Not
described here on purpose ([overview](overview.md#out-of-scope)).

[^openapi]: `openapi-v2.yaml`: paths and schemas.
[^apiv2]: `apiv2.go`: route table, handlers.
[^api]: `api.go`: `getVersion` writes `constants.VERSION` as plain text.
[^access]: `access.go`: `MAX_ALLOWED_ATTEMPTS`, `DURATION_LOCKED_SECS`, `DEFAULT_TOKEN_VALID_SECS`, `MAX_TOKEN_VALID_SECS`, `CreateNewAccessToken`, the `accessTokens` map.
[^userrepo]: `user_repository.go`: `IsUsernameValid`, `AddDataV2`, `PushUser`, `UpdateUserPasswordV2`, `DeleteUser`.
[^config]: `config.example.yml`.
[^downloader]: `ServerCommandDownloader.kt`.
[^msgmodel]: `net/model/MessagesResponse.kt` and `ServerMessage.kt` at fmd-android `39b8e003`; the server side is `apiv2.go:441-443` at fmd-server `294e4953`.
