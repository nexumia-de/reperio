---
type: Reference
title: Dependencies
description: Third-party components of Reperio with version and licence, and the tools used only to make the crypto test vectors.
tags: [dependencies, licence]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# Added

None.

# Needed by the protocol

[Protoco# Added

Pinned in `requirements.txt`. Licences read from the files in the
wheels on 2026-12-15.

| Component | Version | Licence | For |
|---|---|---|---|
| `cryptography` | 51.0.1 | Apache-2.0 OR BSD-3-Clause (`LICENSE`, `LICENSE.APACHE`, `LICENSE.BSD`) | Argon2id, HKDF-SHA256 and AES-256-GCM in `reperio/fmd/crypto.py` ([protocol](fmd-server-protocol.md#primitives)) |
| `cffi` | 2.1.1 | MIT-0 | required by `cryptography` on CPython |
| `pycparser` | 3.12 | BSD-3-Clause | required by `cffi` |

All are compatible with GPL-3.0-or-later. The PyPI wheels of
`cryptography` contain OpenSSL (Apache-2.0), linked statically; the
wheel used here reports OpenSSL 4.1.1. Argon2id in `cryptography`
needs OpenSSL 3.2 or newer.

`cryptography` was chosen because it covers all three primitives in
one maintained package, with wheels for x86_64 and aarch64, so the
Flatpak needs no Rust toolchain if it installs the wheels. `argon2-cffi`,
PyNaCl and a GnuTLS binding would each cover only part and were not
looked at further.

Open: the Flatpak module (wheels for both architectures with
`x-checker-data`, licence texts installed) comes with the manifest;
and the time and the 128 MiB of Argon2id inside the sandbox on the
phone are not measured yet. On the development machine `K_pwk` takes
about 0.1 s.

# Only for making test vectors

Not shipped and not needed to run the tests; used once to run
upstream's code ([crypto test vectors](crypto-test-vectors.md)).

| Tool | Version | Licence |
|---|---|---|
| Kotlin compiler | 2.2.21 | Apache-2.0 |
| Bouncy Castle `bcprov-jdk18on` | 1.86 | MIT (Bouncy Castle Licence) |
| `@noble/hashes` | 2.4.0 | MIT |

, `keyring`, `http`, `tasks`,
`feedback`, `release_notes`, and `location` with
`flatpak/libshumate.yml` for the controller's map. Add Reperio to
[Used by](../../phosh-toolkit/docs/shared-connection.md#used-by) with
the first pull request that imports them.
