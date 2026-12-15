// SPDX-FileCopyrightText: 2026 nexumia-de
// SPDX-License-Identifier: GPL-3.0-or-later

// Calls the FMD Server web client's own protocol v2 code (crypto.ts,
// cryptov2.ts) under Node and prints what it produced as JSON. Random bytes
// and the clock are replaced by fixed values, so the output is the same on
// every run. Nothing here implements cryptography; see
// docs/crypto-test-vectors.md.
//
// Arguments: directory of upstream's web/src/lib, directory holding
// node_modules/@noble/hashes, the JSON printed by the Android run, the
// fmd-server commit.

import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { createRequire, registerHooks } from 'node:module';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [libDir, modulesDir, androidFile, commit] = process.argv.slice(2);
const libUrl = pathToFileURL(resolve(libDir) + '/').href;
const requireFromModules = createRequire(resolve(modulesDir) + '/');

// Upstream imports without file extensions (bundler style) and expects its
// one dependency next to it; point both at the right files.
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier.startsWith('@noble/hashes/')) {
      const url = pathToFileURL(requireFromModules.resolve(specifier)).href;
      return { url, shortCircuit: true };
    }
    if (specifier.startsWith('./') && context.parentURL?.startsWith(libUrl)) {
      return nextResolve(`${specifier}.ts`, context);
    }
    return nextResolve(specifier, context);
  },
});

const toHex = (bytes) => Buffer.from(bytes).toString('hex');
const fromHex = (hex) => new Uint8Array(Buffer.from(hex, 'hex'));
const fromHexText = (hex) => Buffer.from(hex, 'hex').toString('utf8');

// Browser API newer than this Node; upstream uses it for ids and fingerprints.
Uint8Array.prototype.toHex ??= function () {
  return toHex(this);
};
Uint8Array.fromHex ??= fromHex;

// Fixed randomness: block n is SHA-256("reperio-fmd-v2-vectors" || n).
let randomCalls = 0;
const drawn = [];
crypto.getRandomValues = (array) => {
  const block = createHash('sha256')
    .update('reperio-fmd-v2-vectors')
    .update(String(randomCalls++))
    .digest();
  array.set(block.subarray(0, array.length));
  drawn.push(toHex(array));
  return array;
};

const FIRST_TIME_MS = 1765800000000;
let now = FIRST_TIME_MS;
Date.now = () => now;

const { hashPasswordForLogin, CRYPTO_PROTO_V2 } = await import(`${libUrl}crypto.ts`);
const v2 = await import(`${libUrl}cryptov2.ts`);

const android = JSON.parse(readFileSync(androidFile, 'utf8'));
const username = fromHexText(android.username);
const passphrase = fromHexText(android.passphrase);
const salt64 = Buffer.from(android.salt, 'hex').toString('base64');

const passwordKey = await hashPasswordForLogin(CRYPTO_PROTO_V2, username, passphrase, salt64);
const [authKey, preMasterKey] = await v2.deriveAuthKeyAndPreMasterKey(username, passwordKey.buffer);

// The web client cannot register, so it has no code that seals a master
// key; it opens the one FMD Android made.
const masterKey64 = Buffer.from(android.c_master, 'hex').toString('base64');
const [masterKey, fingerprint] = await v2.decryptMasterKey(username, preMasterKey, masterKey64);
const [commandKek, locationKek, pictureKek] = await v2.deriveKeks(username, masterKey);
const keks = { command: commandKek, location: locationKek, picture: pictureKek };

// The web client must open what FMD Android sealed.
for (const item of android.items) {
  const ciphertext64 = Buffer.from(item.ciphertext, 'hex').toString('base64');
  const data = await v2.decryptDataV2(
    username, keks[item.type], item.type, item.id, item.time_ms, ciphertext64);
  if (toHex(data) !== item.data) {
    throw new Error('the web client read different data than FMD Android sealed');
  }
}

const items = [];
for (const [index, source] of android.items.entries()) {
  now = FIRST_TIME_MS + index * 1000;
  drawn.length = 0;
  const [id, timeMs, ciphertext64] = await v2.encryptDataV2(
    username, keks[source.type], source.type, fromHex(source.data));
  // Order of the draws in encryptDataV2: id, DEK, IV for the DEK, IV for the data.
  const [drawnId, dek, ivDek, ivData] = drawn;
  if (drawn.length !== 4 || drawnId !== id) {
    throw new Error('encryptDataV2 drew its random values in an unexpected order');
  }
  items.push({
    type: source.type,
    id,
    time_ms: timeMs,
    data: source.data,
    dek,
    iv_dek: ivDek,
    iv_data: ivData,
    ciphertext: toHex(Buffer.from(ciphertext64, 'base64')),
  });
}

console.log(JSON.stringify({
  source: {
    repository: 'https://gitlab.com/fmd-foss/fmd-server',
    commit,
    files: ['web/src/lib/crypto.ts', 'web/src/lib/cryptov2.ts'],
    opened: 'c_master and every item of fmd-v2-android.json',
  },
  username: android.username,
  passphrase: android.passphrase,
  salt: android.salt,
  k_pwk: toHex(passwordKey),
  k_auth: toHex(authKey),
  c_master: android.c_master,
  fingerprint,
  items,
}, null, 2));
