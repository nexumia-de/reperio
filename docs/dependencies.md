---
type: Reference
title: Dependencies
description: Third-party components of Reperio with version and licence, and the tools used only to make the crypto test vectors.
tags: [dependencies, licence]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# Added

| Module | Version | Licence | Use |
|---|---|---|---|
| `phosh-toolkit` | v0.9.1 (`7dc37483`) | GPL-3.0-or-later (its `LICENSE`) | `feedback` (Report a Problem) and `release_notes` in the skeleton; more modules as they are used. Pinned by tag and commit in the Flatpak manifest and in `.github/workflows/ci.yml`; its own dependencies (libsoup, libsecret) come with the GNOME runtime. |
| `python3-cryptography` (`cryptography`) | 51.0.1 | Apache-2.0 OR BSD-3-Clause (`LICENSE`, `LICENSE.APACHE`, `LICENSE.BSD` in the wheel) | Argon2id, HKDF-SHA256 and AES-256-GCM in `reperio/fmd/crypto.py` ([protocol](fmd-server-protocol.md#primitives)). Binary `cp311-abi3` `manylinux_2_28` wheel from PyPI, one per architecture; updates through `x-checker-data` (PyPI JSON) and Dependabot (`requirements.txt`). Bundles OpenSSL (Apache-2.0; the wheel reports 4.1.1) and its Rust crates, linked statically; their source is in the sdist `cryptography-51.0.1.tar.gz` on PyPI (`Cargo.lock`) and at openssl.org. |
| `python3-cffi` (`cffi`) | 2.1.1 | MIT-0 (wheel metadata; `LICENSE`) | required by `cryptography` on CPython. Built from the PyPI sdist against the runtime's libffi; bundles nothing. |
| `python3-pycparser` (`pycparser`) | 3.12 | BSD-3-Clause (`LICENSE`) | required by `cffi`. Pure-Python wheel from PyPI. |
| `pytest` (development and CI only, not shipped) | 9.2.0, `requirements-dev.txt` | MIT (its `LICENSE` file) | the test runner; installed by pip into a venv in the CI job `test`; updated by Dependabot (`pip`). |
| `registry.gitlab.com/fmd-foss/fmd-server` (CI and tests only, not shipped, not linked) | 0.17.1, digest `sha256:0946db63...` in `tests/fmd-server/Dockerfile` | GPL-3.0-or-later (`README.md:90` at fmd-server `294e4953`: "published under GPLv3-or-later") | the local server of the integration tests; run as a separate process, so its licence does not touch Reperio's code; updated by Dependabot (`docker`). |

Runtime: `org.gnome.Platform` 51 (GTK 4, libadwaita, PyGObject).

# Cryptography

Licences were read from the files in the wheels on 2026-12-15; all are
compatible with GPL-3.0-or-later. The three versions are pinned in
`requirements.txt` (tests, Dependabot) and in the Flatpak manifest
(`x-checker-data`); keep both in step. Argon2id in `cryptography`
needs OpenSSL 3.2 or newer.

`cryptography` was chosen because it covers all three primitives of
[protocol v2](fmd-server-protocol.md#primitives) in one maintained
package with wheels for x86_64 and aarch64. `argon2-cffi`, PyNaCl and
a GnuTLS binding would each cover only part and were not looked at
further.

Open:

- The wheel is a prebuilt binary, which Flathub does not accept;
  building it from source needs a Rust toolchain and its crates
  (issue #23).
- The time and the 128 MiB of Argon2id inside the sandbox on the phone
  are not measured. On the development machine `K_pwk` takes about
  0.1 s.

# Only for making test vectors

Not shipped and not needed to run the tests; used once to run
upstream's code ([crypto test vectors](crypto-test-vectors.md)).

| Tool | Version | Licence |
|---|---|---|
| Kotlin compiler | 2.2.21 | Apache-2.0 |
| Bouncy Castle `bcprov-jdk18on` | 1.86 | MIT (Bouncy Castle Licence) |
| `@noble/hashes` | 2.4.0 | MIT |

# From phosh-toolkit

`http` is used by `reperio/fmd/api.py` (injectable transport,
imported late), `keyring` by `reperio/fmd/keys.py` (injectable,
imported late). Planned: `settings`, `style`, `tasks`,
`feedback`, `release_notes`, and `location` with
`flatpak/libshumate.yml` for the controller's map. Reperio is listed in
[Used by](../../phosh-toolkit/docs/shared-connection.md#used-by).
