// SPDX-FileCopyrightText: 2026 nexumia-de
// SPDX-License-Identifier: GPL-3.0-or-later

package android.util;

/**
 * Stand-in for the Android class so that FMD Android's CypherUtils.java
 * compiles on a plain JVM. The protocol v2 path used for the test vectors
 * never calls it, so every method refuses to run.
 */
public final class Base64 {
    public static final int DEFAULT = 0;
    public static final int NO_PADDING = 1;
    public static final int NO_WRAP = 2;

    private Base64() {
    }

    public static String encodeToString(byte[] input, int flags) {
        throw new UnsupportedOperationException("android.util.Base64 is not part of the vector run");
    }

    public static byte[] decode(String input, int flags) {
        throw new UnsupportedOperationException("android.util.Base64 is not part of the vector run");
    }

    public static byte[] decode(byte[] input, int flags) {
        throw new UnsupportedOperationException("android.util.Base64 is not part of the vector run");
    }
}
