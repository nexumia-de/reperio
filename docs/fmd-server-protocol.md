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
silently ignored.

# What a client keeps

FMD Android stores, in encrypted settings: `K_master`, `K_pwk` and
the access token[^repo]. With `K_pwk` it derives `K_auth` again
whenever the token expired, so the passphrase itself is never stored.
Reperio keeps the same two keys in the keyring
([architecture](architecture.md#secrets)).

# Not yet in the protocol

An aPAKE (SRP, OPAQUE) instead of sending `K_auth`; several devices
per account; sharing between accounts[^paper].

[^paper]: FMD Server Protocol, `main.tex`: sections 2-5 and appendix A.
[^cryptov2]: `CryptoV2.kt`: context strings, HKDF, password hashing.
[^ltk]: `LongTermKeys.kt`: master key, KEKs, `encryptDataBlob`, `decryptDataBlob`, fingerprint.
[^cypher]: `CypherUtils.java`: Argon2 constants, `encryptWithAes` returns IV followed by the GCM output.
[^repo]: `FmdServerApiV2Repository.kt`: login, register, token refresh, command handling; `utils/Utils.kt` for Base64 flags.
