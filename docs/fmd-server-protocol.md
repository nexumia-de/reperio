---
type: Reference
title: FMD Server Protocol v2
description: The end-to-end encryption between FMD clients through an untrusted server - threat model, key schedule from the passphrase, per-item encryption and the exact byte layouts as FMD Android implements them.
resource: https://gitlab.com/fmd-foss/server-protocol
tags: [fmd, protocol, cryptography, security]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
sources:
  - id: paper
    resource: https://gitlab.com/fmd-foss/server-protocol/-/blob/c895a3a8efdf402527a84000580afddf81917d78/main.tex
  - id: cryptov2
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/crypto/CryptoV2.kt
  - id: ltk
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/crypto/LongTermKeys.kt
  - id: cypher
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/utils/CypherUtils.java
  - id: repo
    resource: https://gitlab.com/fmd-foss/fmd-android/-/blob/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice/net/FmdServerApiV2Repository.kt
  - id: webv2
    resource: https://gitlab.com/fmd-foss/fmd-server/-/blob/294e4953b96835f48092fd0a717b4199fcced07a/web/src/lib/cryptov2.ts
---

# Summary

Commands, locations and pictures pass through FMD Server encrypted with
keys only the clients know. Everything hangs on the account
**passphrase**. The paper gives the design[^paper]; the byte layouts
below are read from FMD Android[^cryptov2][^ltk][^cypher] and are what a
compatible client must produce. How the values travel:
[REST API](fmd-server-api.md).

# Threat model and goals

Assumed[^paper]: the server is malicious (reads and writes database,
requests and its own code), so it is also a full network attacker; the
client is honest. The web interface is served by the same server, which
the paper admits breaks the honest-client assumption for it. A native
controller such as Reperio does not have that weakness.

| Goal | Meaning |
|---|---|
| Confidentiality | the server learns no location, picture or command argument |
| Integrity | a client accepts only data made by a client of the same account; nothing can be injected or moved between accounts |
| No replay | a command is executed at most once |

Not goals: hiding the *type* of data, availability, completeness (the
server may drop or hide items, which also lets it prune old ones).

If the attacker learns the passphrase, nothing holds.

# Primitives

| | |
|---|---|
| `h` | SHA-256 |
| KDF from passphrase | Argon2id v1.3, t = 1, p = 4, m = 131072 KiB (128 MiB), output 32 bytes, salt 16 bytes |
| Key derivation | HKDF-SHA256, no salt, output 32 bytes |
| Encryption | AES-256-GCM, 12-byte random IV, 16-byte tag |
| Strings | UTF-8; integers big endian |

128 MiB was chosen so that low-end phones finish in under two
seconds[^paper]. Algorithms are hard-coded; a change means a new
protocol version.

An encrypted value is always `IV || ciphertext || tag` in one byte
string[^cypher], called `seal(key, plaintext, AD)` below.

# Key schedule

`U` is the username, `P` the passphrase, `S` the 16-byte salt.

```
hU       = SHA-256(U)
K_pwk    = Argon2id(password = "fmd_v2_password" || hU || P, salt = S)
K_auth   = HKDF(K_pwk, info = "fmd_v2_auth"      || hU)
K_pmk    = HKDF(K_pwk, info = "fmd_v2_premaster" || hU)
K_master = 32 random bytes, made once at registration
C_master = seal(K_pmk, K_master, AD = "fmd_v2_master" || hU)     60 bytes
K_type   = HKDF(K_master, info = "fmd_v2_kek_" || type || hU)
```

`type` is `command`, `location` or `picture`[^cryptov2]. The paper
also names `text` (free-text command answers) as planned, not
implemented[^paper]. There is no separator between the parts of a
context string.

- `K_auth` is the only secret sent to the server; it acts as the
  password. The server stores `SHA-512(K_auth)`[^paper].
- `K_master` never changes. A passphrase change makes a new salt, a
  new `K_auth` and re-seals the same `K_master` under the new
  `K_pmk`; stored data stays readable.
- The fingerprint FMD shows to compare clients is
  `hex(SHA-256(K_master))`[^ltk].

# One data item

For each command, location or picture[^ltk]:

```
id     = 16 random bytes
t      = Unix time in milliseconds, 8 bytes big endian
suffix = type || hU || id || t
DEK    = 32 random bytes
encDEK = seal(K_type, DEK,  AD = "fmd_v2_dek_"  || suffix)       60 bytes
encD   = seal(DEK,    data, AD = "fmd_v2_data_" || suffix)
ciphertext = encDEK || encD
```

Sent to the server: `id` as 32 hex digits, `t` as number,
`ciphertext` as Base64. To decrypt, split after 60 bytes
(12 + 32 + 16), rebuild both AD strings from the `type` asked for and
the `id` and `t` the server returned, open the DEK, then the data.
Because `type`, account, `id` and `t` are in the AD, the server
cannot relabel an item, move it to another account or change its time
without the decryption failing.

Base64 is the standard alphabet with padding and without line
breaks[^repo].

# Subprotocols

**Register**: the client picks `S`, derives the keys, makes
`K_master`, sends `U, S, K_auth, C_master`. The server refuses an
existing `U`.

**Login**: the client asks for `S`, derives `K_auth`, sends it; the
server compares hashes and returns an access token and `C_master`; the
client opens `K_master` with `K_pmk`.

**Passphrase change**: the client picks a new `S`, derives the keys
from the new passphrase, seals the unchanged `K_master` under the new
`K_pmk` and sends `S, K_auth, C_master` with its token. FMD Android
does not ask for the old passphrase and replaces its stored `K_pwk`
only when the server accepted[^repo].

**Token refresh**: no passphrase; `K_auth` is derived again from the
stored `K_pwk` and sent as a login. The `C_master` of that answer is
not used[^repo].

**Upload / download**: as in "One data item". The list of ids comes
from the server unauthenticated; that is the accepted completeness gap.

# Replay protection for commands

The device client remembers the largest `t` of a command it
accepted. A command is run only if its `t` is strictly larger;
otherwise it is dropped[^paper]. FMD Android sorts the downloaded
commands by `t`, and deletes from the server every command it skipped
(wrong id length, old `t`, failed decryption)[^repo]. The time does
not have to be current, only increasing. If the client loses its
storage, the counter restarts and old commands that are still on the
server could run again; accepted upstream.

A controller must therefore send commands with its real clock. A
controller whose clock is behind the device's last accepted command is
silently ignored. The web client seals the command text as one
`command` item with `Date.now()` as `t` and posts it to
`/data/command`[^webapi].

FMD Android checks in this order: id length, `t` against the stored
time, decryption; it stores the new time as soon as the command
decrypted, before it is parsed or run. It never deletes a command it
accepted: that item stays on the server until the next download, where
it is "not increasing" and deleted[^repo].

Reperio (`reperio/device/loop.py`) does the same checks in the same
order and differs in two places, neither visible to another client: an
accepted command is deleted right after it ran instead of at the next
download, and the time is synced to disk before the command runs.
`t` of an item that does not decrypt is never stored, so the server
cannot move the counter with a made-up time. Two commands with the same
`t` run once. Verified against FMD Server 0.17.1
(`tests/test_loop_server.py`): hex ids and Base64 as sent, a command of
a second login is run once, the same item posted again and an older one
are deleted unrun, and the controller opens the uploaded location.

# What a client keeps

FMD Android stores, in encrypted settings: `K_master`, `K_pwk` and
the access token[^repo]. With `K_pwk` it derives `K_auth` again
whenever the token expired, so the passphrase itself is never stored.
Reperio keeps the same two keys in the keyring
([architecture](architecture.md#secrets)).

# Verified against upstream

Checked on 2026-12-15 by running upstream's own code, FMD Android and
the web client[^webv2], and comparing bytes with `reperio/fmd/crypto.py`
([crypto test vectors](crypto-test-vectors.md)):

| | Verified by |
|---|---|
| `K_pwk` (Argon2id parameters, input order, UTF-8) | both clients, bytes |
| `K_auth` | both clients, bytes |
| `K_pmk`, the three `K_type` | FMD Android, bytes; the web client through its ciphertexts |
| `C_master` layout and AD, fingerprint | FMD Android made it; the web client and Reperio open it |
| item layout, both AD strings, `t` as 8 bytes big endian | Reperio opens items of both clients and makes the same bytes from the same random values |

The two upstream clients agree with each other in all of this. Not
covered by vectors, because it needs a server: hex and Base64 on the
wire, the subprotocols and replay protection; the account tests and
the device loop's test against the container cover those
([replay protection](#replay-protection-for-commands)).

Reperio is stricter than upstream in three places, none of which
changes a byte on the wire: a salt must be 16 bytes, `C_master` exactly
60 bytes, and `t` between 0 and 2^63 - 1 (upstream's signed 64-bit
range). Neither upstream client produces anything else. FMD Server
itself does not check the salt's length, only that it is
Base64[^apiv2]; an account registered by a third-party client with
another salt size is valid for the server and refused by Reperio with
a `ValueError`, which the account code must turn into a message for
the user. `reperio/fmd/account.py` does: it checks the salt before the
key derivation and raises `IncompatibleAccount` ("made by an
incompatible client"), as it does for `protoVersion` 1. It also decodes
Base64 strictly (standard alphabet, padding, no line breaks), where
the server's decoder (Go's `base64.StdEncoding`) skips line breaks;
upstream's clients send none[^repo].

A data key that decrypts correctly but is not 32 bytes long is treated
like any other damaged item (`CryptoError`). A username or passphrase
that is not valid Unicode makes Python raise `UnicodeEncodeError`,
which holds the text; callers must not log or report it.
`account.py` tests both before any derivation or request: the username
against the server's rule (`^[-_a-zA-Z0-9]{1,64}$`), the passphrase for
being encodable, and raises `InvalidUsername` or `InvalidPassphrase`
with no chained exception.

# Not yet in the protocol

An aPAKE (SRP, OPAQUE) instead of sending `K_auth`; several devices
per account; sharing between accounts[^paper].

[^paper]: FMD Server Protocol, `main.tex`: sections 2-5 and appendix A.
[^cryptov2]: `CryptoV2.kt`: context strings, HKDF, password hashing.
[^ltk]: `LongTermKeys.kt`: master key, KEKs, `encryptDataBlob`, `decryptDataBlob`, fingerprint.
[^cypher]: `CypherUtils.java`: Argon2 constants, `encryptWithAes` returns IV followed by the GCM output.
[^webv2]: `web/src/lib/cryptov2.ts` and `crypto.ts` (`hashPasswordForLoginV2`) of fmd-server at `294e4953`: the same context strings, sizes and layouts as FMD Android.
[^webapi]: `web/src/lib/apiv2.ts` (`sendCommand`, `getLocations`) and `cryptov2.ts` (`encryptDataV2`) of fmd-server at `294e4953`.
[^apiv2]: `backend/apiv2.go` of fmd-server at `294e4953`, `sanityCheckPasswordData`.
[^repo]: `FmdServerApiV2Repository.kt`: login, register, token refresh, command handling; `utils/Utils.kt` for Base64 flags.
