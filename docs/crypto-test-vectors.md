---
type: Reference
title: Crypto test vectors
description: Where the protocol v2 test vectors in tests/vectors come from - made by running FMD Android's and the FMD web client's own code at the pinned commits - what each file proves and the commands to make them again.
tags: [fmd, protocol, cryptography, tests]
generated: { by: claude-code/2.1.347, at: 2026-12-15T19:00:00Z }
verified: { by: claude-code/2.1.347, at: 2026-12-15T19:00:00Z }
sources:
  - id: android
    resource: https://gitlab.com/fmd-foss/fmd-android/-/tree/39b8e0034484075c11c12914b22c4815152b269e/app/src/main/java/de/nulide/findmydevice
  - id: web
    resource: https://gitlab.com/fmd-foss/fmd-server/-/tree/294e4953b96835f48092fd0a717b4199fcced07a/web/src/lib
---

# Summary

`reperio/fmd/crypto.py` is tested against bytes that upstream's own
code produced, not against bytes Reperio made itself. Two upstream
implementations were run once, on 2026-12-15, and their output is
stored in `tests/vectors/`. Each file names its repository, commit and
source files in its `source` field. No upstream code is in the
repository: the harnesses in `tests/vectors/make/` only call it from a
checkout outside the repository.

# The two files

| File | Made by | Holds |
|---|---|---|
| `fmd-v2-android.json` | FMD Android[^android]: `crypto/CryptoV2.kt`, `crypto/LongTermKeys.kt`, `crypto/DataBlob.kt`, `utils/CypherUtils.java`, on a JVM with Bouncy Castle 1.86 (the version in upstream's `app/build.gradle`) | `K_pwk`, `K_auth`, `K_pmk`, `C_master`, the fingerprint, the three KEKs and five sealed items |
| `fmd-v2-web.json` | the FMD Server web client[^web]: `crypto.ts`, `cryptov2.ts`, under Node 22 with `@noble/hashes` 2.4.0 (the version in upstream's `pnpm-lock.yaml`) | `K_pwk`, `K_auth`, the fingerprint and the same five items sealed again with fixed random values and a fixed time |

Inputs, the same for both and set in `tests/vectors/make/make.sh`:
username `reperio-vector`, a passphrase with non-ASCII characters, salt
`00 01 .. 0f`, master key `a0 a1 .. bf`, and as data two commands, an
invented location, 13 bytes that are not UTF-8 as picture, and an empty
command. All values in the files are hex.

# What is deterministic and what is not

- **Key schedule**: fully deterministic. Both clients give the same
  `K_pwk` and `K_auth`; FMD Android also exposes `K_pmk` and the KEKs
  as bytes. The web client keeps them as non-extractable keys, so they
  are proven there only through the ciphertexts.
- **Web items**: deterministic. The harness replaces
  `crypto.getRandomValues` (block n is `SHA-256("reperio-fmd-v2-vectors" || n)`)
  and `Date.now` (1765800000000 plus one second per item) and records
  the id, data key and both IVs upstream drew. The test seals with the
  same values and compares every byte.
- **Android items and `C_master`**: not deterministic. FMD Android
  takes ids, data keys and IVs from `SecureRandom` and the time from
  the system clock inside `encryptDataBlob`, with no way to pass them
  in. The files keep what one run made. The test decrypts these, and
  then seals again with the IVs read from the ciphertext and the data
  key opened with upstream's KEK, and compares every byte. A new run
  of `make.sh` therefore changes `fmd-v2-android.json` and the
  `c_master` copied into `fmd-v2-web.json`, and nothing else.
- **Sealing the master key** exists only in FMD Android (the web
  client cannot register). The web harness opens Android's `C_master`
  and all Android items with upstream's web code and stops if one
  differs, so the two upstream clients are also checked against each
  other.

# Making them again

Needs `git`, a JDK, Node 22.18 or newer (it runs upstream's TypeScript
directly), and from the network the hosts under
[network hosts](network-hosts.md#for-development). Use empty
directories outside the repository; the checkouts are data, not part
of Reperio.

```sh
git clone https://gitlab.com/fmd-foss/fmd-android.git up/fmd-android
```

```sh
git -C up/fmd-android checkout 39b8e0034484075c11c12914b22c4815152b269e
```

```sh
git clone https://gitlab.com/fmd-foss/fmd-server.git up/fmd-server
```

```sh
git -C up/fmd-server checkout 294e4953b96835f48092fd0a717b4199fcced07a
```

```sh
curl -L -o tools/kotlinc.zip https://github.com/JetBrains/kotlin/releases/download/v2.2.21/kotlin-compiler-2.2.21.zip
```

```sh
unzip -q tools/kotlinc.zip -d tools
```

```sh
curl -L -o tools/bcprov-jdk18on-1.86.jar https://repo1.maven.org/maven2/org/bouncycastle/bcprov-jdk18on/1.86/bcprov-jdk18on-1.86.jar
```

```sh
npm install --prefix tools --no-save --ignore-scripts @noble/hashes@2.4.0
```

```sh
sh tests/vectors/make/make.sh up/fmd-android up/fmd-server tools tests/vectors
```

SHA-256 of the downloads used: `kotlinc.zip`
`a623871f1cd9c938946948b70ef9170879f0758043885bbd30c32f024e511714`,
`bcprov-jdk18on-1.86.jar`
`2af190b300cbb0b35e248ccf5f4a06b6072030aeb3da7a98ec73abe5b4cb371f`.
Upstream builds with Kotlin 2.3.10; the compiler version does not
change what the code computes.

The harness adds three things of its own, none of them cryptography:
`android/util/Base64.java`, a stand-in that lets `CypherUtils.java`
compile off Android and refuses to run (the v2 path never calls it);
a resolve hook for upstream's extension-less imports; and
`Uint8Array.toHex`/`fromHex`, which Node 22 lacks.

Make new vectors only when [FMD project](fmd-project.md) moves to newer
upstream commits, and say so in [log.md](log.md).

# What the tests cover

`tests/test_crypto.py`: the vectors above; round trips with real
randomness; that a change of any single byte of `C_master` or of an
item, a cut or lengthened ciphertext, another type, id, time, account
or key, parts swapped between two items and an authentic data key of
the wrong size all fail; that wrong sizes
are refused; and that no error message contains the key, passphrase or
data that caused it.

[^android]: fmd-android at `39b8e003`.
[^web]: fmd-server at `294e4953`: `web/src/lib/crypto.ts`, `web/src/lib/cryptov2.ts`, `web/pnpm-lock.yaml`.
