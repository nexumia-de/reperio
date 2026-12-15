#!/bin/sh
# SPDX-FileCopyrightText: 2026 nexumia-de
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Makes the protocol v2 test vectors by running upstream's own code.
# How to set up the three directories: docs/crypto-test-vectors.md.
#
# Usage: make.sh <fmd-android checkout> <fmd-server checkout> <tools dir> <output dir>
# The tools directory holds kotlinc/, bcprov-jdk18on-1.86.jar and
# node_modules/@noble/hashes.
set -eu

android=$(realpath "$1")
server=$(realpath "$2")
tools=$(realpath "$3")
out=$(realpath "$4")
here=$(dirname "$(realpath "$0")")

hex() { printf '%s' "$1" | od -An -v -tx1 | tr -d ' \n'; }

# Fixed inputs. The location is invented; the picture is a few bytes that
# are not valid UTF-8; the last item is empty.
username=$(hex 'reperio-vector')
passphrase=$(hex 'correct horse battery staple äß€')
salt=000102030405060708090a0b0c0d0e0f
master_key=a0a1a2a3a4a5a6a7a8a9aaabacadaeafb0b1b2b3b4b5b6b7b8b9babbbcbdbebf
location=$(hex '{"lat":52.520008,"lon":13.404954,"provider":"gps","bat":57,"date":1765800000000}')

src="$android/app/src/main/java/de/nulide/findmydevice"
bc="$tools/bcprov-jdk18on-1.86.jar"
classes=$(mktemp -d)
trap 'rm -rf "$classes"' EXIT

javac -nowarn -cp "$bc" -d "$classes" \
    "$here/android/android/util/Base64.java" \
    "$src/utils/CypherUtils.java" "$src/utils/Argon2EncodingUtils.java"
"$tools/kotlinc/bin/kotlinc" -cp "$bc:$classes" -d "$classes" \
    "$src/crypto/CryptoV2.kt" "$src/crypto/LongTermKeys.kt" "$src/crypto/DataBlob.kt" \
    "$here/android/MakeVectors.kt"

java -cp "$classes:$bc:$tools/kotlinc/lib/kotlin-stdlib.jar" MakeVectorsKt "$(git -C "$android" rev-parse HEAD)" \
    "$username" "$passphrase" "$salt" "$master_key" \
    "command=$(hex 'locate')" "command=$(hex 'ring 30')" "location=$location" \
    "picture=89504e470d0a1a0a00ff80fe7f" "command=" \
    > "$out/fmd-v2-android.json"

node "$here/web/make_vectors.mjs" "$server/web/src/lib" "$tools" "$out/fmd-v2-android.json" \
    "$(git -C "$server" rev-parse HEAD)" > "$out/fmd-v2-web.json"
