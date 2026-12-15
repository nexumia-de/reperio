// SPDX-FileCopyrightText: 2026 nexumia-de
// SPDX-License-Identifier: GPL-3.0-or-later

// Calls FMD Android's own protocol v2 code (CryptoV2.kt, LongTermKeys.kt,
// CypherUtils.java) on a plain JVM and prints what it produced as JSON.
// Nothing here implements cryptography; see docs/crypto-test-vectors.md.
//
// Arguments: the fmd-android commit, username (hex of UTF-8), passphrase
// (hex of UTF-8), salt (hex), master key (hex), then one "type=hex" per
// data item.

import de.nulide.findmydevice.crypto.CryptoV2
import de.nulide.findmydevice.crypto.DataBlobType
import de.nulide.findmydevice.crypto.LongTermKeys

@OptIn(ExperimentalStdlibApi::class)
fun main(allArgs: Array<String>) {
    val commit = allArgs[0]
    val args = allArgs.drop(1)
    val username = String(args[0].hexToByteArray(), Charsets.UTF_8)
    val passphrase = String(args[1].hexToByteArray(), Charsets.UTF_8)
    val salt = args[2].hexToByteArray()
    val masterKey = args[3].hexToByteArray()

    val hashed = CryptoV2.hashPassword(username, passphrase, salt)
    check(CryptoV2.deriveAuthKey(username, hashed.passwordKey).contentEquals(hashed.authKey))

    val keys = LongTermKeys.fromMasterKey(username, masterKey)
    val sealedMasterKey = keys.encryptMasterKey(hashed.preMasterKey)
    val reopened = LongTermKeys.decryptMasterKey(username, hashed.preMasterKey, sealedMasterKey)
    check(reopened != null && reopened.masterKey.contentEquals(masterKey))

    val items = args.drop(4).map { arg ->
        val (label, dataHex) = arg.split("=", limit = 2)
        val type = DataBlobType.fromLabel(label) ?: error("unknown type")
        val data = dataHex.hexToByteArray()
        val blob = keys.encryptDataBlob(data, type)
        check(keys.decryptDataBlob(blob).contentEquals(data))
        """    {"type": "${blob.type}", "id": "${blob.uniqueId.toHexString()}", """ +
            """"time_ms": ${blob.unixMillis}, "data": "$dataHex", """ +
            """"ciphertext": "${blob.ciphertext.toHexString()}"}"""
    }

    println(
        """{
  "source": {
    "repository": "https://gitlab.com/fmd-foss/fmd-android",
    "commit": "$commit",
    "files": [
      "app/src/main/java/de/nulide/findmydevice/crypto/CryptoV2.kt",
      "app/src/main/java/de/nulide/findmydevice/crypto/LongTermKeys.kt",
      "app/src/main/java/de/nulide/findmydevice/crypto/DataBlob.kt",
      "app/src/main/java/de/nulide/findmydevice/utils/CypherUtils.java"
    ]
  },
  "username": "${args[0]}",
  "passphrase": "${args[1]}",
  "salt": "${args[2]}",
  "k_pwk": "${hashed.passwordKey.toHexString()}",
  "k_auth": "${hashed.authKey.toHexString()}",
  "k_pmk": "${hashed.preMasterKey.toHexString()}",
  "k_master": "${args[3]}",
  "c_master": "${sealedMasterKey.toHexString()}",
  "fingerprint": "${keys.getFingerprint()}",
  "kek_command": "${keys.commandKey.toHexString()}",
  "kek_location": "${keys.locationKey.toHexString()}",
  "kek_picture": "${keys.pictureKey.toHexString()}",
  "items": [
${items.joinToString(",\n")}
  ]
}"""
    )
}
