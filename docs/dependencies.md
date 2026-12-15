---
type: Reference
title: Dependencies
description: Third-party components of Reperio with version and licence. None added yet; the candidates for the protocol's cryptography are listed with what must be checked first.
tags: [dependencies, licence]
generated: { by: claude-code/2.1.347, at: 2026-12-15T12:00:00Z }
---

# Added

| Module | Version | Licence | Use |
|---|---|---|---|
| `phosh-toolkit` | v0.9.1 (`7dc37483`) | GPL-3.0-or-later (its `LICENSE`) | `feedback` (Report a Problem) and `release_notes` in the skeleton; more modules as they are used. Pinned by tag and commit in the Flatpak manifest and in `.github/workflows/ci.yml`; its own dependencies (libsoup, libsecret) come with the GNOME runtime. |
| `pytest` (development and CI only, not shipped) | 9.2.0, `requirements-dev.txt` | MIT (its `LICENSE` file) | the test runner; installed by pip into a venv in the CI job `test`; updated by Dependabot (`pip`). |
| `registry.gitlab.com/fmd-foss/fmd-server` (CI and tests only, not shipped, not linked) | 0.17.1, digest `sha256:0946db63...` in `tests/fmd-server/Dockerfile` | GPL-3.0 (`LICENSE` at fmd-server `294e4953`) | the local server of the integration tests; run as a separate process, so its licence does not touch Reperio's code; updated by Dependabot (`docker`). |

Runtime: `org.gnome.Platform` 51 (GTK 4, libadwaita, PyGObject).

# Needed by the protocol

[Protocol v2](fmd-server-protocol.md#primitives) needs Argon2id,
HKDF-SHA256 and AES-256-GCM. SHA-256, SHA-512 and HMAC are in Python's
standard library; HKDF is a few lines on top of `hmac` (RFC 5869).
Argon2id and AES-GCM are not in the standard library.

Candidates, **not checked yet** (licence to be read from their files,
presence in the GNOME runtime, build cost for aarch64):

| Need | Candidate | To check |
|---|---|---|
| AES-256-GCM | `cryptography` (Python) | needs a Rust toolchain to build in the Flatpak; whether the runtime ships it |
| AES-256-GCM | GnuTLS or Nettle through an existing binding | whether a GObject-introspectable API exists in the runtime |
| Argon2id | `argon2-cffi` with `libargon2` | cffi build in the Flatpak |
| Argon2id and AES-GCM | `PyNaCl` / libsodium | AES-256-GCM in libsodium depends on CPU support; check on the Fairphone |

128 MiB of Argon2 memory must be available inside the sandbox on the
phone; measure the time on the device before choosing.

# From phosh-toolkit

`http` is used by `reperio/fmd/api.py` (injectable transport,
imported late). Planned: `settings`, `style`, `keyring`, `tasks`,
`feedback`, `release_notes`, and `location` with
`flatpak/libshumate.yml` for the controller's map. Reperio is listed in
[Used by](../../phosh-toolkit/docs/shared-connection.md#used-by).
