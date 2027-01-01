---
type: Reference
title: Dependencies
description: Third-party components of Reperio with version and licence, and the tools used only to make the crypto test vectors.
tags: [dependencies, licence]
generated: { by: claude-code/2.1.358, at: 2027-01-01T21:14:00Z }
---

# Added

| Module | Version | Licence | Use |
|---|---|---|---|
| `phosh-toolkit` | v0.33.0 (`6d8db82`) | GPL-3.0-or-later (its `LICENSE`) | `feedback` (Report a Problem), `release_notes` (About) and `whats_new` (after an update) in the skeleton; more modules as they are used. Pinned by tag and commit in the Flatpak manifest, in `.github/workflows/` (reusable workflows) and in `.pre-commit-config.yaml`; move all of them together (`scripts/check.sh` reads the manifest); its own dependencies (libsoup, libsecret) come with the GNOME runtime. |
| `python3-cryptography` (`cryptography`) | 51.0.1 | Apache-2.0 OR BSD-3-Clause (`LICENSE`, `LICENSE.APACHE`, `LICENSE.BSD` in the sdist) | Argon2id, HKDF-SHA256 and AES-256-GCM in `reperio/fmd/crypto.py` ([protocol](fmd-server-protocol.md#primitives)). Built from the PyPI sdist in the Flatpak ([build from source](#built-from-source)), linked dynamically against the runtime's OpenSSL, which must be 3.2 or newer; its 33 vendored Rust crates (MIT, Apache-2.0, BSD-3-Clause, or a choice between them; `self_cell` is Apache-2.0 OR GPL-2.0-only and Apache-2.0 is used; read from their `Cargo.toml`) are fetched, but only 15 are linked into the binary (`asn1`, `base64`, `bitflags`, `cfg-if`, `foreign-types`, `foreign-types-shared`, `itoa`, `libc`, `once_cell`, `openssl`, `openssl-sys`, `pem`, `pyo3`, `pyo3-ffi`, `self_cell`, from `cargo tree -e normal` minus proc-macro and build crates); the rest run at compile time. All 33 licence texts are installed anyway. Updates through `x-checker-data` (PyPI) and Dependabot (`requirements.txt`; tests use the wheel). |
| `python3-maturin` (`maturin`, build time only, removed from the app) | 1.16.0 | MIT OR Apache-2.0 (`license-mit`, `license-apache`) | PEP 517 build backend `cryptography` requires (`maturin >=1.14.1, <2`). Built from the PyPI sdist with `--no-default-features`; its crates (mostly MIT or Apache-2.0, some Unicode-3.0, MPL-2.0, ISC, Zlib) never reach the app. |
| `org.freedesktop.Sdk.Extension.rust-stable` (build time only) | the runtime's branch | the Rust toolchain: MIT OR Apache-2.0 | `cargo` and `rustc` for the two modules above (`maturin` needs 1.89, `cryptography` 1.85). |
| `python3-cffi` (`cffi`) | 2.1.1 | MIT-0 (wheel metadata; `LICENSE`) | required by `cryptography` on CPython. Built from the PyPI sdist against the runtime's libffi; bundles nothing. |
| `python3-pycparser` (`pycparser`) | 3.12 | BSD-3-Clause (`LICENSE`) | required by `cffi`. Pure-Python wheel from PyPI. |
| `pytest` (development and CI only, not shipped) | 9.2.0, `requirements-dev.txt` | MIT (its `LICENSE` file) | the test runner; installed by pip into a venv by `scripts/check.sh`; updated by Dependabot (`pip`). |
| `registry.gitlab.com/fmd-foss/fmd-server` (CI and tests only, not shipped, not linked) | 0.17.1, digest `sha256:0946db63...` in `tests/fmd-server/Dockerfile` | GPL-3.0-or-later (`README.md:90` at fmd-server `294e4953`: "published under GPLv3-or-later") | the local server of the integration tests; run as a separate process, so its licence does not touch Reperio's code; updated by Dependabot (`docker`). |

Runtime: `org.gnome.Platform` 51 (GTK 4, libadwaita, PyGObject).

# Cryptography

Licences were read from the files in the wheels and sdists on 2026-12-15; all are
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

- The runtime's OpenSSL must be 3.2 or newer (Argon2id). The Flatpak
  build fails if it is not: the `python3-cryptography` module derives
  one Argon2id key after installing. The installed Flatpak 0.2.1 on
  the phone runs it with the runtime's OpenSSL 3.5.9; inside the
  sandbox `K_pwk` takes 0.15 s and about 129 MiB at its peak
  ([measurement](linux-mapping.md#argon2id-in-the-sandbox)).

# Built from source

Flathub accepts only modules built from source (issue #23), so the
manifest has no wheel for `cryptography`: `python3-maturin` and
`python3-cryptography` build from their PyPI sdists with the Rust SDK
extension and offline, from crates listed in two generated files:
`flatpak/maturin-cargo-sources.json` and
`flatpak/cryptography-cargo-sources.json`. Each lists every crate of the
sdist's `Cargo.lock` with its checksum; flatpak-builder downloads them
(`static.crates.io`) into `cargo/vendor`, and `CARGO_HOME` points at the
directory so cargo uses them without network.

Maturin is built with `cargo build --offline --no-default-features`; the
binary and its Python shim (`maturin/` of the sdist, which only runs
`maturin pep517 ...`) go to `/app`, and `cryptography` builds with
`pip --no-build-isolation`, so pip fetches no build requirement. Both
are in the manifest's `cleanup`, but their licence texts stay (CI requires them from every module). The licence texts of the 33 crates linked into
cryptography's `_rust` extension are installed under `python3-cryptography/crates/<crate>/`. `cffi` and `pycparser` (also build
requirements of `cryptography`) are already modules.

Update both when `x-checker-data` bumps an sdist: unpack it and run
`flatpak-cargo-generator.py <sdist>/Cargo.lock -o flatpak/<name>-cargo-sources.json`
from [flatpak-builder-tools](https://github.com/flatpak/flatpak-builder-tools/tree/master/cargo)
(`aiohttp`, `PyYAML`, `tomlkit`; the version used had SHA-256
`0a2db6be87d75910facef28ab46d4d6460802e8419ab850d0caa6a364d26b380` and was not pinned to a commit). A bumped sdist with
stale crates fails the offline build.

Verified on 2026-12-15 in a container (x86_64, Rust 1.97, OpenSSL 3.0):
the vendored directories made from the two files, `cargo build --offline`
of maturin (1 min 53 s), and `pip install --no-build-isolation .` of
`cryptography` 51.0.1 with that maturin (36 s) both succeed and the
installed package imports. Not verified: the Flatpak build itself (no
`flatpak-builder`, no `dl.flathub.org`), aarch64, and Argon2id on the
runtime's OpenSSL.

# Only for making test vectors

Not shipped and not needed to run the tests; used once to run
upstream's code ([crypto test vectors](crypto-test-vectors.md)).

| Tool | Version | Licence |
|---|---|---|
| Kotlin compiler | 2.2.21 | Apache-2.0 |
| Bouncy Castle `bcprov-jdk18on` | 1.86 | MIT (Bouncy Castle Licence) |
| `@noble/hashes` | 2.4.0 | MIT |

# From phosh-toolkit

The manifest installs the package with the toolkit's own
`scripts/install-lib.sh /app`, which knows its files
([toolkit usage](../../phosh-toolkit/docs/toolkit-usage.md#3c-shared-python-package));
the script exists from `v0.29.0` on, so never pin an older tag.

Dependabot proposes new toolkit tags for the two reusable workflows once
a week. `.github/dependabot.yml` exempts the toolkit, and only the
toolkit, from Dependabot's three-day wait for new releases
([why](../../phosh-toolkit/docs/dependency-updates.md#dependabots-waiting-time)).

`http` is used by `reperio/fmd/api.py` (injectable transport,
imported late), `keyring` by `reperio/fmd/keys.py` (injectable,
imported late), `closing` by `reperio/ui/`
([closed pages](architecture.md#closed-pages)), `settings` by the files
in `reperio/setup/` and `reperio/device/sms/handled.py`, `location` by
`reperio/platform/location.py`, and `feedback`, `headline`,
`release_notes`, `style`, `tasks`, `whats_new` and `widgets` by the
application and its pages. Planned: `flatpak/libshumate.yml` for the
controller's map. Reperio is listed in
[Used by](../../phosh-toolkit/docs/shared-connection.md#used-by).
